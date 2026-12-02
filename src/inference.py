"""Record frozen prompts and raw responses from two pinned local GGUF models."""

import argparse
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

from lab_paths import SOURCE_DIR
from prepare_inference import MANIFEST, file_hash, runtime_root


SYSTEM = (
    "You are writing one Microsoft DAX measure. Return only the DAX expression on the "
    "right-hand side of its equals sign. Do not include Markdown or explanations. "
    "Follow the business rules in the user message."
)
GENERATION = {"temperature": 0.0, "top_k": 1, "top_p": 1.0, "seed": 42,
              "repeat_penalty": 1.0, "max_tokens": 768, "cache_prompt": False}
SERVER_ARGS = ["--ctx-size", "8192", "--parallel", "1", "--n-gpu-layers", "99",
               "--device", "Vulkan0", "--jinja", "--offline"]
HTTP = build_opener(ProxyHandler({}))


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def fingerprint(value):
    packed = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(packed.encode("utf-8")).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def persist(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                    suffix=".tmp", delete=False) as file:
        tmp = Path(file.name)
        try:
            json.dump(records, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            file.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def writer_lock(root, path):
    # The OS releases the lock after interruption, so resumptions never need a lock-file cleanup.
    lockdir = root / "locks"
    lockdir.mkdir(parents=True, exist_ok=True)
    name = fingerprint(os.path.normcase(str(path.resolve())))
    with (lockdir / name).open("a+b") as handle:
        if not handle.tell():
            handle.write(b"x")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError(f"Another generator is writing {path}") from error
        yield


def checked_server(root):
    runtime = MANIFEST["runtime"]
    archive = root / runtime["archive"]
    folder = root / runtime["tag"]
    if not archive.is_file() or file_hash(archive) != runtime["sha256"]:
        raise RuntimeError("Runtime archive is missing or has the wrong hash. Run python src/prepare_inference.py.")
    with ZipFile(archive) as zipped:
        # Check the executable and its sibling libraries against the pinned archive.
        entry = next(item for item in zipped.namelist() if Path(item).name == "llama-server.exe")
        for item in zipped.namelist():
            name = Path(item)
            if name != Path(entry) and name.suffix.lower() != ".dll":
                continue
            local = folder / name
            with zipped.open(item) as contents:
                expected = hashlib.file_digest(contents, "sha256").hexdigest()
            if not local.is_file() or file_hash(local) != expected:
                raise RuntimeError(f"Extracted runtime differs from its release archive: {name}")
    return folder / entry


def json_get(url, timeout=5):
    with HTTP.open(Request(url), timeout=timeout) as response:
        return json.load(response)


@contextmanager
def model_server(root, executable, key):
    model = MANIFEST["models"][key]
    weights = root / model["filename"]
    if not weights.is_file() or file_hash(weights) != model["sha256"]:
        raise RuntimeError(f"Missing or incorrect pinned GGUF: {weights.name}")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    logdir = root / "logs"
    logdir.mkdir(exist_ok=True)
    logfile = logdir / f"{key}-{time.time_ns()}.log"
    url = f"http://127.0.0.1:{port}"
    with logfile.open("wb") as log:
        process = subprocess.Popen(
            # b8500 uses narrow Windows argv for model paths. The cache-relative
            # argument stays ASCII even if its parent directory has a Unicode name.
            [str(executable), "--model", os.path.relpath(weights, executable.parent), "--alias", key, "--host", "127.0.0.1",
             "--port", str(port), *SERVER_ARGS],
            cwd=executable.parent, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            until = time.monotonic() + 180
            while time.monotonic() < until and process.poll() is None:
                try:
                    if json_get(url + "/health")["status"] == "ok":
                        break
                except (OSError, URLError):
                    pass
                time.sleep(0.3)
            else:
                raise RuntimeError(f"Server failed to start. See external runtime log {logfile.name}.")
            info = json_get(url + "/v1/models")
            if not any(item["id"] == key for item in info["data"]):
                raise RuntimeError("Unexpected local model identity")
            yield url
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def sample(url, job):
    request = {"model": job["model"], "messages": [{"role": "system", "content": SYSTEM},
               {"role": "user", "content": job["prompt"]}], "stream": False, **GENERATION}
    body = json.dumps(request, ensure_ascii=False).encode()
    call = Request(url + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json"})
    with HTTP.open(call, timeout=240) as response:
        result = json.load(response)
    choice = result["choices"][0]
    raw = choice["message"]["content"]
    reason = choice["finish_reason"]
    if not isinstance(raw, str):
        raise ValueError("Backend returned a non-text response")
    status = {"stop": "completed", "length": "truncated"}.get(reason, "error")
    record = {"raw": raw, "status": status, "finish_reason": reason, "usage": result.get("usage"),
            "timings": result.get("timings"), "system_fingerprint": result.get("system_fingerprint"),
            "response": result}
    if status == "error":
        record["error"] = f"Unexpected finish_reason: {reason}"
    return record


def metadata(job):
    fields = {k: job[k] for k in ("id", "task", "model", "prompt")}
    fields.update(system_prompt=SYSTEM, generation=GENERATION, server_args=SERVER_ARGS,
                  model_snapshot=MANIFEST["models"][job["model"]], runtime=MANIFEST["runtime"])
    return {**fields, "request_sha256": fingerprint(fields)}


def generate(args):
    root = runtime_root(args.runtime_dir)
    output = Path(args.out)
    jobs = read_json(Path(args.jobs))
    if not isinstance(jobs, list):
        raise ValueError("The jobs file must be a JSON array.")
    grouped = defaultdict(list)
    ids = set()
    for job in jobs:
        if not all(isinstance(job.get(k), str) and job[k].strip() for k in ("id", "task", "model", "prompt")):
            raise ValueError("Each job needs a non-empty text id, task, model and prompt.")
        if job["id"] in ids or job["model"] not in MANIFEST["models"]:
            raise ValueError(f"Duplicate job or unknown model: {job['id']}")
        ids.add(job["id"])
        grouped[job["model"]].append(job)
    with writer_lock(root, output):
        records = read_json(output) if output.exists() else []
        if not jobs and not output.exists():
            persist(output, records)
        by_id = {r["id"]: r for r in records}
        if len(records) != len(by_id):
            raise ValueError("Checkpoint has duplicate IDs")
        for job in jobs:
            old = by_id.get(job["id"])
            if old and old.get("request_sha256") != metadata(job)["request_sha256"]:
                raise ValueError(f"Job ID now points to a different prompt or configuration: {job['id']}")
            if old and hashlib.sha256(old["raw"].encode("utf-8")).hexdigest() != old.get("raw_sha256"):
                raise ValueError(f"Checkpoint response hash differs: {job['id']}")
        server = None
        for key, same_model in grouped.items():
            pending = [j for j in same_model if j["id"] not in by_id or
                       (args.retry_errors and by_id[j["id"]]["status"] == "error")]
            if not pending:
                continue
            if server is None:
                server = checked_server(root)
            with model_server(root, server, key) as url:
                for job in pending:
                    row = {**metadata(job), "started_utc": utc_now()}
                    start = time.monotonic()
                    try:
                        row.update(sample(url, job))
                    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                        details = exc.read(8192).decode("utf-8", "replace") if isinstance(exc, HTTPError) else str(exc)
                        row.update(raw="", status="error", finish_reason="runtime_error", error=details)
                    row.update(finished_utc=utc_now(), elapsed_seconds=round(time.monotonic() - start, 4))
                    row["raw_sha256"] = hashlib.sha256(row["raw"].encode("utf-8")).hexdigest()
                    old = by_id.get(job["id"])
                    if old:
                        row["previous_attempts"] = [*old.get("previous_attempts", []),
                                                    {k: v for k, v in old.items() if k != "previous_attempts"}]
                        records[records.index(old)] = row
                    else:
                        records.append(row)
                    by_id[job["id"]] = row
                    persist(output, records)
                    print(f'{job["id"]} {row["status"]} ({row["elapsed_seconds"]:.1f}s)', flush=True)
    return int(any(by_id[j["id"]]["status"] == "error" for j in jobs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    initial = sub.add_parser("initial-jobs", help="Build a job list using only the frozen public prompts")
    initial.add_argument("--out", required=True)
    gen = sub.add_parser("generate", help="Run or resume a batch from a JSON job list")
    gen.add_argument("--jobs", required=True)
    gen.add_argument("--out", required=True)
    gen.add_argument("--runtime-dir")
    gen.add_argument("--retry-errors", action="store_true", help="Preserve and retry infrastructure errors")
    args = parser.parse_args()
    if args.command == "initial-jobs":
        prompts = read_json(SOURCE_DIR / "benchdata" / "prompts.json")
        jobs = [{"id": f'initial-{key}-{p["id"]}', "task": p["id"], "model": key, "prompt": p["prompt"]}
                for key in MANIFEST["models"] for p in prompts]
        persist(Path(args.out), jobs)
        return 0
    return generate(args)


if __name__ == "__main__":
    raise SystemExit(main())
