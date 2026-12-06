"""Collect the two GPT-5.5 follow-up conditions against the original frozen prompts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.client import HTTPException
import json
import os
from pathlib import Path
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from uuid import uuid4

import generate
import study
from inference import fingerprint, read_json, utc_now, writer_lock

CAP = 16_384
LANES = {
    "openai-medium-16384": ("medium", ("01", "06", "07", "08", "10")),
    "openai-low-16384": ("low", generate.IDS),
}
OUT = study.ROOT / "runs" / "cross-model"
INPUT_BOUND = 4096
MAX_MICRODOLLARS = 15_000_000
MAX_ATTEMPTS = 3
RETRY_DELAYS = (2, 8)
ENDPOINT = generate.ENDPOINTS["openai"]


def inputs():
    _, archive = study.verified_inputs()
    commit = study.verify_committed()
    frozen = generate.requests_for(study.public_prompts(), study.SYSTEM)["openai"]
    base = archive["model_profiles"]["openai"]
    records = {}
    for lane, (effort, tasks) in LANES.items():
        profile = deepcopy(base)
        profile["parameters"].update(max_output_tokens=CAP, reasoning={"effort": effort})
        for task in tasks:
            request = {**frozen[task], **profile["parameters"]}
            prompt_bytes = len((request["input"] + request["instructions"]).encode("utf-8"))
            if prompt_bytes + 1024 > INPUT_BOUND:
                raise ValueError("Recalculate the input-token reservation for these prompts.")
            records[lane, task] = {
                "model": lane, "task": task, "profile": profile, "request": request,
                "request_sha256": fingerprint(request), "freeze_commit": commit,
                "freeze_sha256": fingerprint(archive),
            }
    return records


def checked_record(path):
    record = read_json(path)
    digest = record.pop("record_sha256")
    if fingerprint(record) != digest:
        raise ValueError(f"Archive checksum mismatch: {path}")
    return record


def exposure(receipt, cap):
    """Microdollars at the standard $5/M input and $30/M output rates; ignore cache discounts."""
    usage = (receipt or {}).get("usage") or {}
    counts = [usage.get(key) for key in ("input_tokens", "output_tokens")]
    if all(type(count) is int and count >= 0 for count in counts):
        return counts[0] * 5 + counts[1] * 30
    return INPUT_BOUND * 5 + cap * 30


class Budget:
    def __init__(self, spent):
        self.spent = spent
        self.lock = threading.Lock()

    def reserve(self):
        with self.lock:
            if self.spent + exposure(None, CAP) > MAX_MICRODOLLARS:
                raise RuntimeError("A further request could exceed the $15 key limit.")
            self.spent += exposure(None, CAP)

    def settle(self, receipt):
        with self.lock:
            self.spent += exposure(receipt, CAP) - exposure(None, CAP)


def restored_budget(out, jobs):
    total = 0
    for task in generate.IDS:
        record = checked_record(out / "openai" / f"{task}.json")
        if record["model"] != "openai" or record["task"] != task or record["request"]["max_output_tokens"] != 4096:
            raise ValueError("Expected the original ten 4,096-token attempts for budget accounting.")
        total += exposure(record.get("receipt"), 4096)
    for lane, task in jobs:
        path = out / lane / f"{task}.json"
        if path.exists():
            total += sum(exposure(a.get("receipt"), CAP) for a in checked_record(path)["attempts"])
    return Budget(total)


def transport_info(exc):
    reason = getattr(exc, "reason", exc)
    info = {"error_class": type(exc).__name__, "reason_class": type(reason).__name__}
    for field in ("errno", "winerror"):
        value = getattr(reason, field, None)
        if isinstance(value, int):
            info[field] = value
    return info


def send(payload, key, client_id):
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    request = Request(ENDPOINT, data=data, method="POST",
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + key,
                               "X-Client-Request-Id": client_id})
    try:
        response = build_opener(generate.NoRedirect()).open(request, timeout=900)
    except HTTPError as exc:
        try:
            return {"status": "http_error", "http_status": exc.code, "request_id": exc.headers.get("x-request-id")}
        finally:
            exc.close()
    except (HTTPException, OSError) as exc:
        return {"status": "transport_error", **transport_info(exc)}
    with response:
        # Once response headers arrive, a body-read or decoding failure is recorded, never auto-resampled.
        request_id = response.headers.get("x-request-id")
        try:
            result = json.load(response)
            return generate.received("openai", result, response.headers)
        except (HTTPException, OSError, AttributeError, KeyError, ValueError, TypeError) as exc:
            return {"status": "invalid_response", "http_status": response.status, "request_id": request_id,
                    **transport_info(exc)}


def collect(path, identity, key, budget, *, sender=send, sleep=time.sleep, resume_unknown=False):
    attempts = []
    started_at = utc_now()
    if path.exists():
        record = checked_record(path)
        if any(record.get(k) != v for k, v in identity.items()):
            raise ValueError(f"Archived request conflicts with follow-up design: {path}")
        if record["status"] != "pending":
            return record
        attempts, started_at = record["attempts"], record["started_at"]
        if attempts[-1]["status"] == "pending":
            if not resume_unknown:
                raise RuntimeError(f"A prior process stopped with a request in flight: {path}. "
                                   "Inspect first, then use --resume-unknown to reserve another attempt.")
            attempts[-1].update(status="interrupted_no_receipt", finished_at=utc_now())

    def checkpoint(status, answer=None):
        record = {**identity, **(answer or {}), "status": status, "started_at": started_at,
                  "attempts": attempts, "attempt_count": len(attempts), "retry_count": len(attempts) - 1}
        if status != "pending":
            record["finished_at"] = utc_now()
        generate.checkpoint(path, record)
        return record

    while len(attempts) < MAX_ATTEMPTS:
        if attempts:
            sleep(RETRY_DELAYS[len(attempts) - 1])
        budget.reserve()
        client_id = str(uuid4())
        attempt = {"number": len(attempts) + 1, "client_request_id": client_id,
                   "status": "pending", "started_at": utc_now()}
        attempts.append(attempt)
        checkpoint("pending")
        start = time.monotonic()
        answer = sender(identity["request"], key, client_id)
        attempt.update({k: v for k, v in answer.items() if k not in ("raw", "expression", "refusal")})
        attempt.update(finished_at=utc_now(), elapsed_seconds=round(time.monotonic() - start, 3))
        budget.settle(answer.get("receipt"))
        if answer["status"] != "transport_error" or len(attempts) == MAX_ATTEMPTS:
            return checkpoint(answer["status"], answer)
        checkpoint("pending")
    return checkpoint("transport_error")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("dry-run", "run"))
    parser.add_argument("--resume-unknown", action="store_true",
                        help="Allow a logged retry after the previous process died with a request pending.")
    args = parser.parse_args()
    jobs = inputs()
    if args.command == "dry-run":
        print(json.dumps({"mode": "offline", "calls_sent": 0, "max_attempts": MAX_ATTEMPTS,
                          "conditions": {lane: {"tasks": ids, "effort": effort, "max_output_tokens": CAP,
                                                 "requests_sha256": fingerprint([jobs[lane, t]["request"] for t in ids])}
                                         for lane, (effort, ids) in LANES.items()}}, indent=2))
        return
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Set OPENAI_API_KEY for the authorized project.")
    with writer_lock(OUT, OUT / "openai-followup"), ThreadPoolExecutor(max_workers=2) as workers:
        budget = restored_budget(OUT, jobs)

        def run_lane(lane):
            for task in LANES[lane][1]:
                path = OUT / lane / f"{task}.json"
                record = collect(path, jobs[lane, task], key, budget, resume_unknown=args.resume_unknown)
                print(f"{lane} / {task}: {record['status']} ({record['retry_count']} retries)", flush=True)
                if record["status"] in ("http_error", "provider_error", "model_mismatch"):
                    raise RuntimeError(f"Inspect the provider response at {path} before further calls in this lane.")
        for future in [workers.submit(run_lane, lane) for lane in LANES]:
            future.result()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError) as exc:
        raise SystemExit(str(exc))
