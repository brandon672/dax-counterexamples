"""Score one participant's locked ledgers against the frozen external-pilot cohort."""
from collections import defaultdict
from hashlib import sha256

from bench_data import reference
from blank_study import RECORDS, STRATEGIES, checked_plan
from daxlab import input_hash, read_json, run_engine
from experiment import ARTIFACTS, ROOT, index_recording, request_for
from ledger_model import validate_lock
from ledger_review import contributing_rows, decision, inputs, matches, observed


TASKS = ("05", "07")
COHORT = ROOT / "studies" / "external-pilot" / "cohort.json"
COHORT_SHA256 = "0b210934c84f22589a7ba49ac8dd1d817b53104c4dbe087eacb251649db5335e"


def frozen_cohort():
    """Verify the registered cohort against both source archives before opening any ledgers."""
    cohort = read_json(COHORT)
    if input_hash(cohort) != COHORT_SHA256:
        raise ValueError("The frozen pilot cohort digest has changed.")
    plan, _, formulas = checked_plan(RECORDS)
    raw = {row["id"]: row for row in read_json(ARTIFACTS / "generations.json")}
    entries = [{**e, "raw_response_sha256": raw[e["sample"]]["raw_sha256"]}
               for e in plan["entries"] if e["group"] == "draft" and e["task"] in TASKS]
    if (cohort["source_plan_canonical_sha256"] != input_hash(plan)
            or cohort["entries"] != entries or cohort["strategies"] != STRATEGIES):
        raise ValueError("The pilot candidates disagree with the archived drafts or strategy plan.")
    ids = {e[arm] for e in entries for arm in STRATEGIES}
    pool = [f for f in formulas if f["id"] in ids]
    evidence = {f["id"]: {"expression": f["expression"],
                          "utf8_text_sha256": sha256(f["expression"].encode("utf-8")).hexdigest()}
                for f in pool}
    if cohort["formulas"] != evidence or evidence.keys() != ids:
        raise ValueError("The pilot formula texts or their digests disagree with the archive.")
    return cohort["entries"], pool


def _duplicate_states(scopes):
    groups = defaultdict(list)
    for scope in scopes:
        groups[scope["month"], scope["store"]].append(scope)
    overrides = {}
    for members in groups.values():
        first = members[0]["id"]
        if len({(s["expect"]["kind"], s["expect"]["value"]) for s in members}) > 1:
            overrides[first] = ("duplicate_conflict", None)
        for repeat in members[1:]:
            overrides[repeat["id"]] = ("duplicate", first)
    return overrides


def _score(task, state, py, obs):
    if state != "eligible":
        return "excluded"
    if obs["state"] == "error":
        return "error"
    return "pass" if matches(task, py, obs["value"]) else "mismatch"


def _ledger(draft, case, digest, entries, values, errors):
    task = draft["task"]
    duplicates = _duplicate_states(draft["scopes"])
    cells = []
    for scope, filters in zip(draft["scopes"], case["scopes"], strict=True):
        sid = scope["id"]
        gold = observed("gold-" + task, case["id"], sid, values, errors)
        py = reference(task, case, filters)
        initial = decision(task, py, gold, scope["expect"])
        state, first = duplicates.get(sid, (initial, None))
        candidates = {}
        for entry in entries:
            arms = {}
            for arm in STRATEGIES:
                obs = observed(entry[arm], case["id"], sid, values, errors)
                arms[arm] = {**obs, "score": _score(task, state, py, obs)}
            candidates[entry["sample"]] = arms
        cells.append({**scope, "initial_state": initial, "state": state, "duplicate_of": first,
                      "python": py, "gold": gold, "candidates": candidates,
                      "rows": contributing_rows(task, draft["tables"], scope)})
    return {"task": task, "title": draft["title"], "digest": digest, "tables": draft["tables"],
            "samples": [e["sample"] for e in entries],
            "formulas": {e["sample"]: {arm: e[arm] for arm in STRATEGIES} for e in entries},
            "cells": cells}


def evaluate(locks, recording=None):
    """Run a native request or verify a previous run bound to these exact lock revisions."""
    if not isinstance(locks, dict) or not locks or not locks.keys() <= set(TASKS):
        raise ValueError("Pilot evaluation requires one or both of the locked tasks 05 and 07.")
    entries, pool = frozen_cohort()
    contexts = {}
    tasks = []
    digests = {}
    for tid in TASKS:
        if tid not in locks:
            continue
        envelope = locks[tid]
        draft = validate_lock(envelope)
        if draft["task"] != tid:
            raise ValueError("The ledger task disagrees with its assigned pilot task.")
        digests[tid] = envelope["history"][-1]["digest"]
        task, case, _, sources = inputs(draft, digests[tid])
        selected = [e for e in entries if e["task"] == tid]
        if {s["id"]: s["raw_sha256"] for s in sources} != {
                e["sample"]: e["raw_response_sha256"] for e in selected}:
            raise ValueError("Pilot candidates do not match the archived raw responses.")
        tasks.append(task)
        contexts[tid] = (draft, case, digests[tid], selected)
    req = request_for(tasks, [f for f in pool if f["task"] in locks], {"submitted"})
    req["ledger_lock_sha256_by_task"] = digests
    if recording is None:
        recording = run_engine(req)
    result = recording.get("result") if isinstance(recording, dict) else None
    if (not isinstance(result, dict) or not isinstance(result.get("cells"), list)
            or not isinstance(result.get("errors", []), list)
            or not all(isinstance(v, str) and v.strip() for v in
                       (recording.get("recorded_utc"), result.get("engine"), result.get("version")))):
        raise ValueError("Expected a native observation inventory, engine version and recording time.")
    try:
        values, errors = index_recording(req, recording)
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError("Invalid native observation fields.") from error
    return {"ledgers": [_ledger(*context, values, errors) for context in contexts.values()],
            "engine": result["engine"], "engine_version": result["version"],
            "recorded_utc": recording["recorded_utc"], "input_sha256": recording["input_sha256"],
            "cohort_sha256": COHORT_SHA256}, recording


def aggregate(ledgers, sample=None):
    """Compute paired cell changes and ledger-wide passes, optionally for one draft."""
    fields = ("eligible", "pass", "error", "mismatch", "newly_pass", "newly_fail",
              "original_pass", "original_fail", "all_pass", "gained_all", "lost_all", "evaluable_pairs")
    totals = {arm: dict.fromkeys(fields, 0) for arm in STRATEGIES}
    for ledger in ledgers:
        eligible = [c for c in ledger["cells"] if c["state"] == "eligible"]
        if not eligible:
            continue
        for ident in eligible[0]["candidates"]:
            if sample is not None and ident != sample:
                continue
            paired = [c["candidates"][ident] for c in eligible]
            old_pass = sum(row["original"]["score"] == "pass" for row in paired)
            old_all = old_pass == len(paired)
            for arm, stats in totals.items():
                stats["eligible"] += len(paired)
                stats["original_pass"] += old_pass
                stats["original_fail"] += len(paired) - old_pass
                stats["evaluable_pairs"] += 1
                for row in paired:
                    before, after = row["original"]["score"], row[arm]["score"]
                    stats[after] += 1
                    stats["newly_pass"] += before != "pass" and after == "pass"
                    stats["newly_fail"] += before == "pass" and after != "pass"
                new_all = all(row[arm]["score"] == "pass" for row in paired)
                stats["all_pass"] += new_all
                stats["gained_all"] += new_all and not old_all
                stats["lost_all"] += old_all and not new_all
    for stats in totals.values():
        for name, numerator, denominator in (("pass_rate", "pass", "eligible"),
                                             ("gain_rate_on_previously_failed", "newly_pass", "original_fail"),
                                             ("harm_rate_on_previously_passed", "newly_fail", "original_pass")):
            stats[name] = stats[numerator] / stats[denominator] if stats[denominator] else None
    return totals
