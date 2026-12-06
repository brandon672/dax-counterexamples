"""Collect one first answer per frozen public prompt. The default check runs offline."""

import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
# Both directories contain a study.py. The experiment's own module takes precedence.
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]
from experiment import expression
from inference import (GENERATION, SERVER_ARGS, checked_server, fingerprint, model_server,
                       persist, read_json, utc_now, writer_lock)
from prepare_inference import MANIFEST, runtime_root

LOCAL = tuple(MANIFEST["models"])
MODELS = ("openai", "groq", *LOCAL)
IDS = tuple(f"{i:02d}" for i in range(1, 11))
CAP = 4096
ENDPOINTS = {"openai": "https://api.openai.com/v1/responses",
             "groq": "https://api.groq.com/openai/v1/chat/completions"}
KEYS = {"openai": "OPENAI_API_KEY", "groq": "GROQ_API_KEY"}
BLOCKED = {"transport_error", "http_error", "invalid_response", "model_mismatch", "provider_error"}


def settings():
    profiles = {
        "openai": {"provider": "OpenAI", "model": "gpt-5.5-2026-04-23",
                   "endpoint": ENDPOINTS["openai"], "pin": "dated API snapshot",
                   "parameters": {"max_output_tokens": CAP, "reasoning": {"effort": "medium"},
                                  "store": False, "stream": False}},
        "groq": {"provider": "Groq", "model": "openai/gpt-oss-120b",
                 "endpoint": ENDPOINTS["groq"],
                 "pin": "direct provider and model ID; hosted weight hash unavailable",
                 "parameters": {"max_completion_tokens": CAP, "reasoning_effort": "medium",
                                "include_reasoning": False, "temperature": 0, "top_p": 1,
                                "seed": 42, "stream": False}},
    }
    for key in LOCAL:
        profiles[key] = {"provider": "llama.cpp", "model": key,
                         "endpoint": "loopback /v1/chat/completions",
                         "weights": MANIFEST["models"][key], "runtime": MANIFEST["runtime"],
                         "server_args": SERVER_ARGS,
                         "parameters": {**GENERATION, "max_tokens": CAP, "stream": False}}
    return profiles


def requests_for(prompts, system):
    if set(prompts) != set(IDS) or any(not isinstance(p, str) or not p.strip() for p in prompts.values()):
        raise ValueError("Expected one public prompt for each frozen task 01 through 10.")
    if not isinstance(system, str) or not system.strip():
        raise ValueError("Missing frozen system instruction.")
    jobs = {}
    for key, profile in settings().items():
        jobs[key] = {}
        for task in IDS:
            prompt = prompts[task]
            if key == "openai":
                content = {"instructions": system, "input": prompt}
            else:
                content = {"messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": prompt}]}
            jobs[key][task] = {"model": profile["model"], **content, **profile["parameters"]}
    return jobs


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A credential belongs only to the frozen provider origin.
        return None


def post(url, payload, api_key):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    req = Request(url, data=data, headers=headers, method="POST")
    with build_opener(NoRedirect()).open(req, timeout=360) as reply:
        return json.load(reply), reply.headers


def received(key, result, headers):
    receipt = {"served_model": result.get("model"), "response_id": result.get("id"),
               "request_id": headers.get("x-request-id") or headers.get("x-groq-request-id"),
               "created_at": result.get("created_at", result.get("created")),
               "system_fingerprint": result.get("system_fingerprint"),
               "service_tier": result.get("service_tier"), "usage": result.get("usage")}
    if key == "groq":
        receipt["groq_id"] = (result.get("x_groq") or {}).get("id")
    if key == "openai":
        finish = result.get("status")
        reason = (result.get("incomplete_details") or {}).get("reason")
        receipt["incomplete_reason"] = reason
        receipt["reasoning_effort"] = (result.get("reasoning") or {}).get("effort")
        text, refusals = [], []
        for item in result.get("output") or []:
            if item.get("type") == "message" and item.get("role") == "assistant":
                for part in item["content"]:
                    if part["type"] == "output_text":
                        text.append(part["text"])
                    elif part["type"] == "refusal":
                        refusals.append(part["refusal"])
        raw = "\n".join(text)
        status = {"completed": "completed", "incomplete": "incomplete"}.get(finish, "provider_error")
        if reason == "max_output_tokens":
            status = "truncated"
        if reason == "content_filter":
            status = "filtered"
    else:
        choice, = result["choices"]
        message = choice["message"]
        if message.get("role") != "assistant":
            raise ValueError("Unexpected completion role")
        finish = choice["finish_reason"]
        raw = message.get("content") or ""
        refusals = [message["refusal"]] if message.get("refusal") else []
        status = {"stop": "completed", "length": "truncated",
                  "content_filter": "filtered"}.get(finish, "provider_error")
    if not isinstance(raw, str):
        raise ValueError("Unexpected response content")
    if refusals:
        status = "refused"
    elif status == "completed" and not raw.strip():
        status = "empty"
    if receipt["served_model"] != settings()[key]["model"]:
        status = "model_mismatch"
    return {"status": status, "finish_reason": finish, "raw": raw,
            "raw_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
            "expression": expression(raw),
            "refusal": "\n".join(refusals) if refusals else None, "receipt": receipt}


def previous(path, identity):
    if not path.exists():
        return None
    record = read_json(path)
    checksum = record.pop("record_sha256", None)
    if checksum != fingerprint(record) or any(record.get(k) != v for k, v in identity.items()):
        raise ValueError(f"Archive conflicts with the frozen input: {path}")
    if record["status"] == "pending" or record["status"] in BLOCKED:
        raise RuntimeError(f"Unresolved attempt ({record['status']}) in {path}; inspect before continuing.")
    return record


def checkpoint(path, record):
    persist(path, {**record, "record_sha256": fingerprint(record)})


def collect_one(path, identity, url, api_key):
    # The durable reservation precedes the POST. A crash never silently triggers a second purchase.
    base = {**identity, "started_at": utc_now()}
    checkpoint(path, {**base, "status": "pending"})
    started = time.monotonic()
    try:
        payload, headers = post(url, identity["request"], api_key)
        answer = received(identity["model"], payload, headers)
    except HTTPError as error:
        # Provider error bodies may quote invalid credentials. Persist only the status and request ID.
        answer = {"status": "http_error", "http_status": error.code,
                  "request_id": error.headers.get("x-request-id") or error.headers.get("x-groq-request-id")}
    except OSError as error:
        answer = {"status": "transport_error", "error_class": type(error).__name__}
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        answer = {"status": "invalid_response", "error_class": type(error).__name__}
    record = {**base, **answer, "finished_at": utc_now(),
              "elapsed_seconds": round(time.monotonic() - started, 3)}
    checkpoint(path, record)
    if record["status"] in BLOCKED:
        raise RuntimeError(f"Collection stopped ({record['status']}); inspect {path}.")
    return record


def collect(args, manifest, jobs, freeze_commit):
    key, out = args.model, args.out.resolve()
    folder = out / key
    folder.mkdir(parents=True, exist_ok=True)
    with writer_lock(out, folder):
        waiting = []
        for task, payload in jobs[key].items():
            path = folder / f"{task}.json"
            identity = {"model": key, "task": task, "request": payload,
                        "request_sha256": fingerprint(payload), "profile": settings()[key],
                        "freeze_sha256": fingerprint(manifest), "freeze_commit": freeze_commit}
            if previous(path, identity) is None:
                waiting.append((path, identity))
        if not waiting:
            print(f"{key}: 10 archived first attempts. No requests sent.")
            return
        if key in ENDPOINTS:
            api_key = os.environ.get(KEYS[key])
            if not api_key:
                raise ValueError(f"Set {KEYS[key]} for this provider.")
            endpoint = nullcontext(ENDPOINTS[key])
        else:
            api_key = None
            root = runtime_root(args.runtime_dir)
            endpoint = model_server(root, checked_server(root), key)
        with endpoint as address:
            url = address if key in ENDPOINTS else address + "/v1/chat/completions"
            for path, identity in waiting:
                record = collect_one(path, identity, url, api_key)
                print(f"{key} / {identity['task']}: {record['status']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("dry-run", help="Build and hash every request offline, without credentials.")
    run = sub.add_parser("run", help="Collect one model's ten first attempts after the freeze.")
    run.add_argument("--model", choices=MODELS, required=True)
    run.add_argument("--out", required=True, type=Path, help="Stable archive directory for this study.")
    run.add_argument("--runtime-dir", help="External llama.cpp cache, or set DAXLAB_LLM_HOME.")
    args = parser.parse_args()
    import study
    _, manifest = study.verified_inputs()
    jobs = requests_for(study.public_prompts(), study.SYSTEM)
    if args.command == "dry-run":
        print(json.dumps({"mode": "offline", "calls_sent": 0, "freeze_sha256": fingerprint(manifest),
                          "requests": {key: {"count": len(reqs), "model": settings()[key]["model"],
                                             "requests_sha256": fingerprint(reqs)}
                                       for key, reqs in jobs.items()}}, indent=2))
    else:
        commit = study.verify_committed()
        collect(args, manifest, jobs, commit)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
