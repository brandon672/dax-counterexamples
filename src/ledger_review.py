"""Compare a locked ledger against the reference implementations and archived model drafts."""
from collections import Counter
from copy import deepcopy

from bench_data import reference
from benchdata.catalog import public_specs
from benchdata.gold import GOLD
from daxlab import read_json, run_engine
from experiment import ARTIFACTS, checked_generations, equal, index_recording, public_jobs, request_for
from ledger_model import make_case, validate_lock


def inputs(draft, digest):
    definitions = public_specs()
    spec = next(item for item in definitions if item["id"] == draft["task"])
    raw = read_json(ARTIFACTS / "generations.json")
    archived = {g["id"]: g for g in raw}
    candidates = [g for g in checked_generations(raw, public_jobs(definitions)) if g["task"] == draft["task"]]
    case = make_case(draft)
    task = {**spec, "gold": GOLD[draft["task"]], "cases": [case]}
    request = request_for([task], candidates, {"submitted"})
    # Bind the native request to the complete revision, including reasons and earlier answers.
    request["ledger_lock_sha256"] = digest
    sources = []
    for g in candidates:
        rec = archived[g["id"]]
        sources.append({"id": g["id"], "model": g["model"], "expression": g["expression"],
                        "source": "studies/benchmark/artifacts/generations.json", "raw_sha256": rec["raw_sha256"],
                        "model_revision": rec["model_snapshot"]["revision"]})
    return task, case, request, sources


def observed(ident, case, scope, values, errors):
    key = (ident, case, scope)
    message = errors.get(key, errors.get(key[:2]))
    if message is not None:
        return {"state": "error", "error": message}
    return {"state": "value", "value": values[key]}


def matches(task, expected, actual):
    # Task 05 is a sum of integer payments. A one-unit difference matters at any scale.
    return expected == actual if task == "05" else equal(expected, actual)


def decision(task, python_value, native, expected):
    if native["state"] == "error":
        return "reference_error"
    if not matches(task, python_value, native["value"]):
        return "reference_disagreement"
    if expected["kind"] in {"insufficient", "unanswered"}:
        return expected["kind"]
    if not matches(task, python_value, expected["value"]):
        return "human_disagreement"
    return "eligible"


def contributing_rows(task, tables, scope):
    """Business keys that the independent reference actually includes in this filter."""
    if task == "05":
        orders = [r["OrderID"] for r in tables["Orders"] if r["OrderDate"][:7] == scope["month"]]
        keys = set(orders)
        return {"Orders": orders, "P": [r["PaymentID"] for r in tables["P"] if r["OrderID"] in keys]}
    return {"Sales": [r["LineID"] for r in tables["Sales"] if r["SaleDate"][:7] == scope["month"]
                      and (scope["store"] is None or r["Store"] == scope["store"])]}


def review(envelope, recording=None):
    """Run or replay exactly one immutable submission. An unscored scope keeps all engine evidence."""
    draft = validate_lock(envelope)
    digest = envelope["history"][-1]["digest"]
    task, case, request, sources = inputs(draft, digest)
    if recording is None:
        recording = {**run_engine(request), "lock_sha256": digest}
    if not isinstance(recording, dict) or recording.get("lock_sha256") != digest:
        raise ValueError("The native record digest does not match this ledger revision.")
    result = recording.get("result")
    if (not isinstance(result, dict) or not isinstance(result.get("cells"), list)
            or not isinstance(result.get("errors", []), list)
            or not all(isinstance(v, str) and v.strip() for v in
                       (recording.get("recorded_utc"), result.get("engine"), result.get("version")))):
        raise ValueError("The native record must include the engine version, recording time, and observations.")
    try:
        values, errors = index_recording(request, recording)
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError("The native record contains an invalid field or observation.") from error
    scores = {g["id"]: dict.fromkeys(("pass", "mismatch", "error", "excluded"), 0) for g in sources}
    cells = []
    scopes = {s["id"]: s for s in case["scopes"]}
    for scope in draft["scopes"]:
        sid = scope["id"]
        py = reference(task["id"], case, scopes[sid])
        native = observed("gold-" + task["id"], case["id"], sid, values, errors)
        state = decision(task["id"], py, native, scope["expect"])
        candidates = {}
        for source in sources:
            ident = source["id"]
            obs = (observed(ident, case["id"], sid, values, errors) if source["expression"]
                   else {"state": "error", "error": "无法从归档回答提取唯一表达式。"})
            if state != "eligible":
                score = "excluded"
            elif obs["state"] == "error":
                score = "error"
            else:
                score = "pass" if matches(task["id"], py, obs["value"]) else "mismatch"
            scores[ident][score] += 1
            candidates[ident] = {**obs, "score": score}
        cells.append({"scope": {k: scope[k] for k in ("id", "month", "store")}, "expect": scope["expect"],
                      "python": py, "native": native, "state": state, "candidates": candidates,
                      "rows": contributing_rows(task["id"], draft["tables"], scope)})
    counts = Counter(c["state"] for c in cells)
    report = {"format": "dax-ledger-review/1", "task": task["id"], "contract": task["prompt"],
              "title": draft["title"], "lock_sha256": digest, "history": deepcopy(envelope["history"]),
              "input_sha256": recording["input_sha256"], "recorded_utc": recording["recorded_utc"],
              "engine": recording["result"]["engine"], "engine_version": recording["result"]["version"],
              "reference_formula": task["gold"], "formulas": sources, "cells": cells,
              "summary": {"scopes": len(cells), "eligible": counts["eligible"], "excluded": len(cells) - counts["eligible"],
                          "states": dict(counts), "candidates": scores}}
    return report, recording
