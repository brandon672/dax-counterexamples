"""Run the two non-reasoning GPT-4.1 conditions with a shared incremental $2 ceiling."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
from http.client import HTTPException
import json
import os
from threading import Lock
from urllib.error import HTTPError
from urllib.request import Request, build_opener

import followup
import generate
import study
from inference import fingerprint, writer_lock

MODELS = {"openai-4.1-16384": "gpt-4.1-2025-04-14",
          "openai-4.1-mini-16384": "gpt-4.1-mini-2025-04-14"}
# Nanodollars per input/output token, using uncached standard pricing for reservations.
RATES = {"openai-4.1-16384": (2000, 8000), "openai-4.1-mini-16384": (400, 1600)}
LIMIT = 2_000_000_000


def inputs():
    _, archive = study.verified_inputs()
    freeze, commit = fingerprint(archive), study.verify_committed()
    jobs = {}
    for lane, model in MODELS.items():
        profile = deepcopy(archive["model_profiles"]["openai"])
        profile["model"] = model
        params = profile["parameters"]
        del params["reasoning"]
        params.update(temperature=0, max_output_tokens=followup.CAP)
        for task, prompt in archive["prompts"].items():
            instructions = archive["system_prompt"]
            if len((instructions + prompt).encode("utf-8")) + 1024 > followup.INPUT_BOUND:
                raise ValueError("Input-token reservation is insufficient for this prompt.")
            request = {"model": model, "instructions": instructions, "input": prompt, **params}
            jobs[lane, task] = {"model": lane, "task": task, "request": request, "profile": profile,
                                "request_sha256": fingerprint(request), "freeze_sha256": freeze,
                                "freeze_commit": commit}
    return jobs


def decode(result, headers, expected_model):
    """Keep the Responses API receipt and mechanically extract only assistant message parts."""
    status = result["status"]
    parts = [part for message in result.get("output", [])
             if message.get("type") == "message" and message.get("role") == "assistant"
             for part in message["content"]]
    raw = "\n".join(p["text"] for p in parts if p["type"] == "output_text")
    refusals = "\n".join(p["refusal"] for p in parts if p["type"] == "refusal")
    reason = (result.get("incomplete_details") or {}).get("reason")
    receipt = {"served_model": result.get("model"), "response_id": result.get("id"),
               "request_id": headers.get("x-request-id"), "created_at": result.get("created_at"),
               "service_tier": result.get("service_tier"), "usage": result.get("usage"),
               "system_fingerprint": result.get("system_fingerprint"), "incomplete_reason": reason,
               "reasoning_effort": (result.get("reasoning") or {}).get("effort")}
    if receipt["served_model"] != expected_model:
        state = "model_mismatch"
    elif refusals:
        state = "refused"
    elif status == "completed":
        state = "completed" if raw.strip() else "empty"
    elif status == "incomplete":
        state = {"max_output_tokens": "truncated", "content_filter": "filtered"}.get(reason, "incomplete")
    else:
        state = "provider_error"
    return {"status": state, "finish_reason": status, "raw": raw,
            "raw_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            "expression": generate.expression(raw), "refusal": refusals or None, "receipt": receipt}


def exposure(lane, receipt=None):
    usage = (receipt or {}).get("usage") or {}
    n_in, n_out = usage.get("input_tokens"), usage.get("output_tokens")
    if any(type(n) is not int or n < 0 for n in (n_in, n_out)):
        n_in, n_out = followup.INPUT_BOUND, followup.CAP
    a, b = RATES[lane]
    return a * n_in + b * n_out


def send(payload, key, client_id):
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key,
               "X-Client-Request-Id": client_id}
    request = Request(followup.ENDPOINT, data=data, headers=headers, method="POST")
    try:
        response = build_opener(generate.NoRedirect()).open(request, timeout=900)
    except HTTPError as exc:
        with exc:
            return {"status": "http_error", "http_status": exc.code,
                    "request_id": exc.headers.get("x-request-id")}
    except (HTTPException, OSError) as exc:
        return {"status": "transport_error", **followup.transport_info(exc)}
    with response:
        try:
            return decode(json.load(response), response.headers, payload["model"])
        except (HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            return {"status": "invalid_response", "http_status": response.status,
                    "request_id": response.headers.get("x-request-id"), **followup.transport_info(exc)}


class Budget:
    def __init__(self, spent):
        self.spent = spent
        self.lock = Lock()

    def adjust(self, delta):
        with self.lock:
            if self.spent + delta > LIMIT:
                raise RuntimeError("This attempt would exceed the shared $2 incremental budget.")
            self.spent += delta


class LaneBudget:
    def __init__(self, budget, lane):
        self.budget, self.lane = budget, lane

    def reserve(self):
        self.budget.adjust(exposure(self.lane))

    def settle(self, receipt):
        self.budget.adjust(exposure(self.lane, receipt) - exposure(self.lane))


def restore(out, jobs):
    spent = 0
    for (lane, task), identity in jobs.items():
        path = out / lane / f"{task}.json"
        if path.is_file():
            record = followup.checked_record(path)
            if any(record.get(k) != v for k, v in identity.items()):
                raise ValueError(f"Archive does not match the standard request: {path}")
            spent += sum(exposure(lane, a.get("receipt")) for a in record["attempts"])
    return Budget(spent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("dry-run", "run"))
    parser.add_argument("--resume-unknown", action="store_true",
                        help="Retry an interrupted pending request after inspection.")
    args = parser.parse_args()
    jobs = inputs()
    if args.command == "dry-run":
        print(json.dumps({"mode": "offline", "calls_sent": 0, "conditions": MODELS,
                          "requests": len(jobs), "request_manifest_sha256": fingerprint(list(jobs.values())),
                          "maximum_first_attempts_usd": sum(exposure(lane) for lane, _ in jobs) / 1e9,
                          "incremental_limit_usd": LIMIT / 1e9}, indent=2))
        return
    out = followup.OUT
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Set OPENAI_API_KEY for the study's authorized project.")
    with writer_lock(out, out / "openai-standard"), ThreadPoolExecutor(max_workers=2) as workers:
        shared = restore(out, jobs)

        def run_lane(lane):
            budget = LaneBudget(shared, lane)
            for task in generate.IDS:
                path = out / lane / f"{task}.json"
                record = followup.collect(path, jobs[lane, task], key, budget,
                                          sender=send,
                                          resume_unknown=args.resume_unknown)
                print(f"{lane}/{task}: {record['status']} ({record['retry_count']} retries)", flush=True)
                if record["status"] in generate.BLOCKED:
                    raise RuntimeError(f"Inspect the blocked request in {path}.")

        for future in [workers.submit(run_lane, lane) for lane in MODELS]:
            future.result()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError) as exc:
        raise SystemExit(str(exc))
