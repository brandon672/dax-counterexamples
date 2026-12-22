"""Run an adaptive sequence of matrix evaluations in one private Power BI process."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from request_identity import input_hash


WORKER = Path(__file__).resolve().parent / "engine" / "minimize.ps1"


class NativeSession:
    """Reuse the open catalog and measures while the fixture rows change."""

    def __init__(self):
        self.metrics = {"engine_starts": 0, "catalog_sessions": 0, "evaluations": 0,
                        "query_batches": 0, "elapsed_seconds": 0.0}
        self._worker = None
        self._directory = None
        self._errors = None
        self._start = None

    def __enter__(self):
        shell = shutil.which("powershell.exe")
        if os.name != "nt" or not shell:
            raise RuntimeError("Native minimization requires Windows PowerShell and Power BI Desktop.")
        self._start = time.perf_counter()
        self._directory = tempfile.TemporaryDirectory(prefix="daxlab-minimize-")
        try:
            self._errors = tempfile.TemporaryFile(mode="w+b")
            self._worker = subprocess.Popen(
                [shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(WORKER), "-RunRoot", self._directory.name],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self._errors,
                text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
            hello = self._receive()
            if hello.get("event") != "ready" or not hello.get("version"):
                raise RuntimeError("The private Tabular session did not report its version.")
            self.version = hello["version"]
            self.metrics["engine_starts"] = 1
            return self
        except BaseException:
            self.close()
            raise

    def _receive(self):
        line = self._worker.stdout.readline()
        if line:
            response = json.loads(line)
            if "error" in response:
                raise RuntimeError(response["error"])
            return response
        self._errors.seek(0)
        error = self._errors.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(error or "The private Tabular worker stopped without a receipt.")

    def evaluate(self, request):
        if not self._worker or self._worker.poll() is not None:
            raise RuntimeError("No open private Tabular session.")
        if request["protocol"] not in (4, 5):
            raise ValueError("Use a native account-balance or cross-model matrix request.")
        request_id = input_hash(request)
        model_id = input_hash({k: request[k] for k in ("protocol", "task", "formula", "reference")})
        message = {"identity": model_id, "request_id": request_id, "request": request}
        self._worker.stdin.write(json.dumps(message, allow_nan=False) + "\n")
        self._worker.stdin.flush()
        response = self._receive()
        if response["request_id"] != request_id or response["result"]["version"] != self.version:
            raise RuntimeError("Unexpected private Tabular receipt.")
        self.metrics["catalog_sessions"] += int(response["catalog_opened"])
        self.metrics["evaluations"] += 1
        self.metrics["query_batches"] += response["query_batches"]
        self.metrics["elapsed_seconds"] = time.perf_counter() - self._start
        return {"input_sha256": request_id,
                "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "result": response["result"]}

    def evaluate_many(self, requests):
        return [self.evaluate(request) for request in requests]

    def close(self):
        if self._worker:
            try:
                try:
                    self._worker.stdin.close()
                except OSError:
                    pass
                try:
                    self._worker.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    self._worker.kill()
                    self._worker.wait()
            finally:
                self._worker.stdout.close()
                self._worker = None
        if self._errors:
            self._errors.close()
            self._errors = None
        if self._directory:
            self._directory.cleanup()
            self._directory = None
        if self._start is not None:
            self.metrics["elapsed_seconds"] = time.perf_counter() - self._start

    def __exit__(self, *exc):
        self.close()
