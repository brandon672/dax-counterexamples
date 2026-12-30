"""EXT-1 local worker isolation and write-ahead accounting. Use a private scratch directory."""
from concurrent.futures import ThreadPoolExecutor, wait
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

VERSION = "17.0.83.18"
ENGINE = "Microsoft Power BI Desktop Tabular (msmdsrv)"
LIMIT = {"native": 60, "draft": 600}
HOURS, SPACE = 12 * 3600, 4 * 1024**3


class IntegrityError(ValueError):
    pass


class SlotError(RuntimeError):
    """Terminal slot. The caller retains the failed observation in the assigned arm."""


class TransportError(IOError):
    """The isolated worker stopped before acknowledging the request."""


def _bytes(obj):
    return json.dumps(obj, allow_nan=False, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode()


def digest(obj):
    return hashlib.sha256(_bytes(obj)).hexdigest()


def _space(root, addition=0):
    size = 0
    for path in root.rglob("*"):
        try:
            if path.is_file():
                size += path.stat().st_size
        except FileNotFoundError:
            continue  # Engine scratch files can disappear between discovery and stat.
    return size + addition < SPACE and shutil.disk_usage(root).free >= SPACE - size


def _windows_job(child):
    """KILL_ON_JOB_CLOSE lets Windows reap just this worker tree on a parent crash."""
    import ctypes as c
    from ctypes import wintypes as w

    class Basic(c.Structure):
        _fields_ = [("times", c.c_int64 * 2), ("flags", w.DWORD), ("min_max", c.c_size_t * 2),
                    ("count", w.DWORD), ("mask", c.c_size_t), ("priority", w.DWORD * 2)]

    class Limits(c.Structure):
        _fields_ = [("basic", Basic), ("io", c.c_uint64 * 6), ("memory", c.c_size_t * 4)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = w.HANDLE
    handle = w.HANDLE(kernel.CreateJobObjectW(None, None))
    if not handle:
        raise c.WinError(c.get_last_error())
    limits = Limits()
    limits.basic.flags = 0x2000
    if (not kernel.SetInformationJobObject(handle, 9, c.byref(limits), c.sizeof(limits))
            or not kernel.AssignProcessToJobObject(handle, w.HANDLE(int(child._handle)))):
        error = c.WinError(c.get_last_error())
        kernel.CloseHandle(handle)
        raise error
    return lambda: kernel.CloseHandle(handle)


def _kill_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


# A one-byte gate keeps even fast grandchildren inside the Windows job.
_GATE = ("import os,sys,subprocess; "
         "sys.exit(subprocess.call(sys.argv[1:]) if os.read(0,1)==b'!' else 1)")


class Worker:
    """A private JSON-lines adapter. Workers reply with receipt + batches or a typed error."""
    def __init__(self, argv, scratch=None):
        self.argv = argv
        self.scratch = scratch
        self.child = None

    def _start(self):
        self.temp = TemporaryDirectory(prefix="ext-worker-", dir=self.scratch)
        env = dict(os.environ, TEMP=self.temp.name, TMP=self.temp.name, TMPDIR=self.temp.name,
                   PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        win = os.name == "nt"
        try:
            proc = subprocess.Popen([sys.executable, "-B", "-c", _GATE, *self.argv],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    env=env, start_new_session=not win,
                                    creationflags=subprocess.CREATE_NO_WINDOW if win else 0)
            try:
                self.kill_tree = _windows_job(proc) if win else lambda: _kill_group(proc.pid)
                self.child = proc
                proc.stdin.write(b"!")
            except BaseException:
                proc.kill()
                proc.wait()
                proc.stdin.close()
                proc.stdout.close()
                raise
        except BaseException:
            self.temp.cleanup()
            raise

    def close(self, *, force=False):
        if self.child:
            proc, self.child = self.child, None
            try:
                if not force:
                    # EOF lets NativeSession close its catalog before Windows
                    # releases the metadata database and log file handles.
                    try:
                        proc.stdin.close()
                        proc.wait(timeout=50)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
            finally:
                self.kill_tree()
                proc.wait(timeout=5)
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
                proc.stdout.close()
                for attempt in range(31):
                    try:
                        self.temp.cleanup()
                        break
                    except OSError:
                        if os.name != "nt" or attempt == 30:
                            raise
                        sleep(0.2)

    def call(self, request, timeout):
        start = monotonic()
        if not self.child:
            self._start()
        proc = self.child

        def send():
            try:
                proc.stdin.write(_bytes(request) + b"\n")
                proc.stdin.flush()
                data = proc.stdout.readline()
            except (BrokenPipeError, OSError) as exc:
                raise TransportError from exc
            if not data:
                raise TransportError
            if not data.endswith(b"\n"):
                raise IntegrityError("Truncated reply.")
            return json.loads(data)

        with ThreadPoolExecutor(max_workers=1) as thread:
            pending = thread.submit(send)
            try:
                while not pending.done():
                    left = timeout - (monotonic() - start)
                    if left <= 0:
                        raise TimeoutError
                    wait([pending], timeout=min(left, 0.25))
                    if self.scratch and not _space(self.scratch):
                        raise IntegrityError("Scratch capacity reached.")
                reply = pending.result()
            except BaseException:
                self.close(force=True)
                raise
        if reply.get("error") == "transport":
            raise TransportError
        if reply.get("error") == "runtime":
            raise SlotError("runtime")
        if "error" in reply:
            raise IntegrityError("Worker integrity error.")
        return reply["receipt"], reply["batches"]


def _native_server():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from minimize_native import NativeSession
    try:
        with NativeSession() as session:
            if session.version != VERSION:
                raise IntegrityError("Native version mismatch.")
            for line in sys.stdin.buffer:
                before = session.metrics["query_batches"]
                try:
                    receipt = session.evaluate(json.loads(line))
                except RuntimeError as exc:
                    if "Unexpected private Tabular receipt" in str(exc):
                        raise IntegrityError from exc
                    status = "transport" if session._worker.poll() is not None else "runtime"
                    print(json.dumps(dict(error=status)), flush=True)
                    return
                print(json.dumps(dict(receipt=receipt, batches=session.metrics["query_batches"] - before)),
                      flush=True)
    except (OSError, BrokenPipeError):
        print('{"error":"transport"}', flush=True)
    except Exception:
        print('{"error":"integrity"}', flush=True)


def _check(ok):
    if not ok:
        raise IntegrityError("Inconsistent EXT-1 journal or receipt. Quarantine before resuming.")


def _utc():
    return datetime.now(timezone.utc).isoformat()


class Journal:
    """Single writer. Bind lock to the protocol, roster and signed request manifests."""
    def __init__(self, path, planned, *, drafts=0, lock):
        _check(type(planned) is int and 0 <= planned <= 26720 and
               type(drafts) is int and 0 <= drafts <= 40 and isinstance(lock, str) and lock)
        self.path = Path(path)
        self.header = dict(format="EXT-1", planned=planned, drafts=drafts, version=VERSION, lock=lock)
        self.remaining = {"native": planned, "draft": drafts}
        self.retries = planned // 20
        self.attempts = self.batches = self.unknown_batches = self.seconds = 0
        self.latest = {}
        self.pending = None
        self.tail = digest(self.header)
        self.worker = Worker([sys.executable, "-B", str(Path(__file__).resolve())], self.path.parent)
        self.halted = False

    def _load(self):
        if not self.path.exists():
            return
        with self.path.open("rb") as file:
            _check(file.readline() == _bytes(self.header) + b"\n")
            for line in file:
                event = json.loads(line)
                _check(line == _bytes(event) + b"\n")
                self._apply(event)

    def _apply(self, event):
        _check(not self.halted and event["previous"] == self.tail)
        _check(event["digest"] == digest({k: v for k, v in event.items() if k != "digest"}))
        slot, action = event["slot"], event["status"]
        if action == "halt":
            self.halted = True
            self.tail = event["digest"]
            return
        kind, identity = event["kind"], event["input_sha256"]
        prior = self.latest.get(slot)
        if prior:
            _check(prior["input_sha256"] == identity and prior["kind"] == kind)
        if action == "pending":
            _check(self.pending is None and 0 < event["limit"] <= min(LIMIT[kind], HOURS - self.seconds))
            if prior:
                _check(kind == "native" and self.retries > 0 and prior["status"] == "transport"
                       and prior["attempt"] == 1 and event["attempt"] == 2)
                self.retries -= 1
            else:
                _check(self.remaining[kind] > 0 and event["attempt"] == 1)
                self.remaining[kind] -= 1
            self.pending = slot
            self.attempts += 1
        else:
            _check(self.pending == slot and prior["attempt"] == event["attempt"])
            _check(action in ("success", "timeout", "transport", "runtime"))
            _check(0 <= event["seconds"] <= prior["limit"])
            self.seconds += event["seconds"]
            if action == "success":
                receipt, batches = event["receipt"], event["batches"]
                _check(receipt["input_sha256"] == identity and type(batches) is int)
                if kind == "native":
                    result = receipt["result"]
                    _check(result["version"] == VERSION and result["engine"] == ENGINE and 0 <= batches <= 7)
                else:
                    _check(batches == 0)
                self.batches += batches
            elif kind == "native":
                self.unknown_batches += 1
            self.pending = None
        self.tail = event["digest"]
        self.latest[slot] = event

    def _append(self, row):
        raw = _bytes(row) + b"\n"
        if (self.path.stat().st_size + len(raw) > SPACE
                or row.get("status") == "success" and not _space(self.path.parent, len(raw))):
            raise IntegrityError("Journal space exhausted.")
        self.file.write(raw)
        self.file.flush()
        os.fsync(self.file.fileno())

    def _event(self, status, slot, **fields):
        row = dict(status=status, slot=slot, utc=_utc(), previous=self.tail, **fields)
        row["digest"] = digest(row)
        original = self.tail
        try:
            self._apply(row)
            self._append(row)
        except Exception:
            self.tail = original
            raise

    def __enter__(self):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        self.file = self.path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.file.seek(SPACE + 1)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            if not self.path.stat().st_size:
                self._append(self.header)
            self._load()
            _check(not self.halted)
            if self.pending:
                last = self.latest[self.pending]
                self._event("transport", self.pending, **{k: last[k] for k in ("kind", "attempt", "input_sha256")},
                            seconds=last["limit"], reason="uncertain_completion")
            return self
        except BaseException:
            self.file.close()
            raise

    def __exit__(self, *args):
        try:
            self.worker.close()
        finally:
            self.file.close()

    def native(self, slot, request):
        return self.run(slot, request, self.worker)

    def run(self, slot, request, worker, kind="native"):
        _check(not self.halted and self.pending is None and bool(slot) and kind in LIMIT)
        identity = digest(request)
        prior = self.latest.get(slot)
        if prior:
            if prior["input_sha256"] != identity or prior["kind"] != kind:
                self._event("halt", slot, reason="identity_mismatch", input_sha256=identity)
                raise IntegrityError("Conflicting slot.")
            if prior["status"] == "success":
                return deepcopy(prior["receipt"])
            if (kind != "native" or not self.retries or prior["status"] != "transport"
                    or prior["attempt"] != 1):
                raise SlotError(prior["status"])
        elif not self.remaining[kind]:
            raise IntegrityError("No unallocated slots.")
        attempt = 2 if prior else 1
        while True:
            ttl = min(LIMIT[kind], HOURS - self.seconds)
            root = self.path.parent
            if isinstance(worker, Worker) and worker.scratch is None:
                worker.scratch = root
            if ttl <= 0 or not _space(root):
                self._event("halt", slot, reason="resource_cap")
                raise IntegrityError("Scratch reservation or machine time exhausted.")
            key = dict(input_sha256=identity, kind=kind, attempt=attempt)
            self._event("pending", slot, **key, limit=ttl)
            start = monotonic()
            try:
                receipt, batches = worker.call(request, ttl)
                elapsed = monotonic() - start
                if elapsed >= ttl:
                    raise TimeoutError
                _check(identity == digest(request))
                self._event("success", slot, **key, receipt=deepcopy(receipt),
                            batches=batches, seconds=elapsed)
                return receipt
            except (TransportError, TimeoutError, SlotError) as exc:
                status = ("timeout" if isinstance(exc, TimeoutError)
                          else "transport" if isinstance(exc, TransportError) else "runtime")
                self._event(status, slot, **key, seconds=ttl if status == "timeout"
                            else min(ttl, monotonic() - start))
                worker.close()
                if status != "transport" or kind != "native" or attempt == 2 or not self.retries:
                    raise SlotError(status) from exc
                attempt += 1
            except Exception as exc:
                self._event("halt", slot, reason=type(exc).__name__)
                worker.close()
                raise IntegrityError("Worker integrity failure.") from exc


def verify(path, planned, *, drafts=0, lock):
    journal = Journal(path, planned, drafts=drafts, lock=lock)
    _check(journal.path.is_file())
    journal._load()
    _check(not journal.halted and journal.pending is None)
    return dict(attempts=journal.attempts, retries=planned // 20 - journal.retries,
                query_batches=journal.batches, unknown_batch_attempts=journal.unknown_batches,
                seconds=journal.seconds, tail=journal.tail, remaining=journal.remaining,
                slots={s: row["status"] for s, row in journal.latest.items()})


if __name__ == "__main__":
    _native_server()
