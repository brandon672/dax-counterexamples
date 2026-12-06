"""One paired, independent repair attempt per feedback condition and commercial draft."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import UUID, uuid4
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "studies/cross-model"))
import study
import compare
import generate
import standard
import witness
from inference import fingerprint, persist, read_json, utc_now, writer_lock
from minimize_native import NativeSession


SOURCE = ROOT / "studies/cross-model/six-settings.zip"
WITNESSES = HERE / "screen-feedback.json"
FREEZE = HERE / "requests.json"
RESULTS = HERE / "repairs.zip"
FREEZE_COMMIT = "c9fdda4c13f217b61d2761b2191533a90502db88"
REQUEST_DIGEST = "67f634ea738790889fd7227ee776f4c1efc2da232d49fcd6d91b30ba1ee95521"
RUN = ROOT / "runs/commercial-repair"
TASKS = {"openai-4.1-16384": ("03", "05", "09"),
         "openai-4.1-mini-16384": ("02", "04", "07", "09")}
ARMS = ("A", "B")
SPLITS = ("holdout-a", "holdout-b")
PROTOCOL = {
    "endpoint": "https://api.openai.com/v1/responses",
    "eligibility": "All executable first drafts with at least one wrong hidden cell in the two archived commercial standard lanes. Seven independent draft pairs.",
    "feedback": "Both arms see the original prompt, first expression, selected screening dates and entities, and all wrong coordinates of the original nine-cell screen audit with expected and actual values. B appends only a minimized subset of screening facts for one of those coordinates. The two six-cell screen designs are not pooled as separate outcomes.",
    "generation": "One independent API request per draft and arm. Dated original commercial model, temperature 0, 16384 output tokens, no tools, conversation history, reasoning option or automatic resampling.",
    "endpoints": "Primary: number of revisions with all 18 hidden cells correct. Also report previously wrong cells corrected, previously correct cells lost (including execution failures, reported separately), remaining correct cells, and A/B paired counts. Each arm has 7 drafts and 126 cells.",
    "errors": "A definition or cell execution error earns zero credit for the affected cell. If the grouped matrix fails, all nine cells in that audit grid receive no credit, even if individual diagnostic probes run. A missing revision earns zero across its two grids. Numeric zero and BLANK remain distinct.",
    "reduction": "Witnesses use only screen transactions. The archived holdout-A witness is ineligible for feedback. The supplied coordinate is held fixed while transaction removal can alter numeric magnitudes."
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def originals():
    check(sha256(SOURCE.read_bytes()).hexdigest() == compare.BUNDLE_DIGEST, "Original archive checksum mismatch.")
    with ZipFile(SOURCE) as z:
        summary = json.loads(z.read("six-settings/summary.json"))
        drafts = {}
        for lane, tids in TASKS.items():
            eligible = {tid for tid, row in summary["tasks"][lane].items() if row["executable"] and row["hidden_wrong"]}
            check(eligible == set(tids), "Selected drafts differ from the archived eligibility rule.")
            for tid in tids:
                draft = json.loads(z.read(f"{lane}/{tid}.json"))
                record = summary["tasks"][lane][tid]
                check(draft["record_sha256"] == record["draft_sha256"] and draft["request_sha256"] == fingerprint(draft["request"]), "Original draft or request mismatch.")
                drafts[lane, tid] = draft
    return drafts, summary["tasks"]


def screen_inputs(task, record, witness):
    screen = next(ledger for ledger in task["ledgers"] if ledger["id"] == "screen")
    cells = record["native"]["screen"]["cells"]
    check(len(cells) == 9 and all(c["state"] in {"wrong", "pass"} for c in cells), "Expected an executable nine-cell screen.")
    errors = [{k: cell[k] for k in ("entity", "date", "expected", "actual")}
              for cell in cells if cell["state"] == "wrong"]
    check(set(witness) == {"coordinate", "rows"} and set(witness["coordinate"]) == {"entity", "date"}, "Unknown witness fields.")
    check(any(all(e[k] == val for k, val in witness["coordinate"].items()) for e in errors), "Witness has no matching screening error.")
    rows = witness["rows"]
    table = task["measure_table"]
    check(set(rows) == {table}, "The witness must contain only the task's fact table.")
    encoded = [fingerprint(row) for row in rows[table]]
    original = [fingerprint(row) for row in screen["tables"][table]]
    check(len(set(encoded)) == len(encoded) and all(v in original for v in encoded), "Witness rows must be distinct, unmodified screening facts.")
    return {"selected_entities": screen["entities"], "selected_dates": screen["dates"], "errors": errors}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def manifest():
    drafts, scores = originals()
    tasks, archive = study.verified_inputs()
    by_id = {t["id"]: t for t in tasks}
    witnesses = read_json(WITNESSES)
    check(set(witnesses) == {f"{l}/{t}" for l, t in drafts}, "Incomplete witness collection.")
    jobs = {}
    for (lane, tid), draft in drafts.items():
        original = draft["request"]
        base = {"model": standard.MODELS[lane], "instructions": archive["system_prompt"],
                "input": archive["prompts"][tid], "max_output_tokens": 16384, "store": False,
                "stream": False, "temperature": 0}
        check(original == base, "Unexpected original prompt, model snapshot or decoding settings.")
        check(generate.expression(draft["raw"]) == draft["expression"], "Original expression mismatch.")
        witness = witnesses[f"{lane}/{tid}"]
        feedback = screen_inputs(by_id[tid], scores[lane][tid], witness)
        text = (base["input"] + "\n\nRevise your previous expression once. Return one DAX measure expression.\n"
                "Previous expression:\n" + draft["expression"] +
                "\n\nScreening observations (null is BLANK in value fields and an ungrouped level in coordinate fields):\n"
                + compact(feedback))
        suffix = ("\n\nReduced screening facts for the indicated coordinate. Keep the same selected entities and dates. "
                  "These rows reproduce the discrepancy; the counts or amounts can change when rows are removed.\n"
                  + compact(witness))
        for arm in ARMS:
            payload = {**base, "input": text if arm == "A" else text + suffix}
            jobs[f"{lane}/{tid}/{arm}"] = {"request": payload, "request_sha256": fingerprint(payload)}
    return {"schema": 1, "protocol": PROTOCOL, "source_archive_sha256": compare.BUNDLE_DIGEST,
            "witnesses_sha256": fingerprint(witnesses), "jobs": jobs}


def frozen():
    planned = manifest()
    check(fingerprint(planned) == REQUEST_DIGEST, "Request set differs from the pre-generation freeze.")
    check(planned == read_json(FREEZE), "Request freeze differs from the screen-only independent reconstruction.")
    return planned


def committed_freeze():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args])
    rel = FREEZE.relative_to(ROOT).as_posix()
    check(json.loads(git("show", f"HEAD:{rel}")) == frozen(), "Freeze requests before generation.")
    return git("log", "-1", "--format=%H", "--", rel).decode("ascii").strip()


def archive_path(job_id, name):
    return RUN.joinpath(*job_id.split("/"), name + ".json")


def collect_one(item, key, commit):
    jid, job = item
    path = archive_path(jid, "response")
    if path.exists():
        record = read_json(path)
        check(record["request_sha256"] == job["request_sha256"] and record["freeze_commit"] == commit,
              "Existing generation record belongs to another request.")
        check(record["status"] != "pending", f"Unconfirmed earlier attempt for {jid}. Inspect the receipt before proceeding.")
        return
    identity = {"request_sha256": job["request_sha256"], "freeze_commit": commit,
                "client_request_id": str(uuid4()), "started_at": utc_now()}
    persist(path, {**identity, "status": "pending"})
    response = standard.send(job["request"], key, identity["client_request_id"])
    persist(path, {**identity, **response, "finished_at": utc_now()})
    print(jid, response["status"], flush=True)


def collect():
    jobs = frozen()["jobs"]
    commit = committed_freeze()
    check(standard.followup.ENDPOINT == PROTOCOL["endpoint"], "Unexpected service endpoint.")
    key = os.environ.get("OPENAI_API_KEY")
    check(bool(key), "Set the authorized project's OPENAI_API_KEY.")
    with writer_lock(RUN, RUN / "responses"), ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda item: collect_one(item, key, commit), jobs.items()))


def cells_after(task, ledger, expression, evidence):
    request = study.native_request(task, ledger, expression)
    raw = evidence["matrix"]
    if raw["result"]["axes"]["dimension"]["matrix"]["errors"]:
        diagnostic = compare.matrix_diagnostic(request, ledger)
        compare.failed_matrix(task, ledger, request, raw, diagnostic, evidence["diagnostic"])
        return None
    check(set(evidence) == {"matrix"}, "Unexpected diagnostic for a successful matrix evaluation.")
    return compare.classify_split(task, ledger, expression, raw)["cells"]


def record_results():
    jobs = frozen()["jobs"]
    tasks = {t["id"]: t for t in study.task_list()}
    responses = {jid: read_json(archive_path(jid, "response")) for jid in jobs}
    native = {}
    with NativeSession() as engine:
        for jid, response in responses.items():
            check(response["status"] != "pending", f"Unconfirmed API call for {jid}.")
            native[jid] = {}
            if response["status"] != "completed" or not response.get("expression"):
                continue
            tid = jid.split("/")[1]
            task = tasks[tid]
            for ledger in task["ledgers"]:
                split = ledger["id"]
                if split not in SPLITS:
                    continue
                path = archive_path(jid, split)
                expr = response["expression"]
                request = study.native_request(task, ledger, expr)
                if path.exists():
                    evidence = read_json(path)
                else:
                    raw = engine.evaluate(request)
                    evidence = {"matrix": raw}
                    if raw["result"]["axes"]["dimension"]["matrix"]["errors"]:
                        evidence["diagnostic"] = engine.evaluate(compare.matrix_diagnostic(request, ledger))
                    persist(path, evidence)
                cells_after(task, ledger, expr, evidence)
                native[jid][split] = evidence
    return {"schema": 1, "frozen_sha256": fingerprint(read_json(FREEZE)), "responses": responses, "native": native}


def analyze(evidence):
    freeze = frozen()
    jobs = freeze["jobs"]
    check(evidence["frozen_sha256"] == fingerprint(freeze), "Receipts belong to another freeze.")
    check(set(evidence["responses"]) == set(evidence["native"]) == set(jobs), "Incomplete paired evidence.")
    _, original = originals()
    tasks = {t["id"]: t for t in study.task_list()}
    seen_receipts, seen_requests, seen_clients = set(), set(), set()
    results = {}
    for jid, job in jobs.items():
        lane, tid, arm = jid.split("/")
        response = evidence["responses"][jid]
        check(response["request_sha256"] == job["request_sha256"], "Wrong parent request.")
        check(UUID(response["client_request_id"]).version == 4 and response["client_request_id"] not in seen_clients,
              "Invalid or duplicate client request ID.")
        seen_clients.add(response["client_request_id"])
        commit = response["freeze_commit"]
        check(commit == FREEZE_COMMIT, "Response is not bound to the historical prompt freeze commit.")
        check(response["status"] in {"completed", "model_mismatch", "refused", "empty", "truncated",
                                     "filtered", "incomplete", "provider_error", "http_error",
                                     "transport_error", "invalid_response"}, "Unknown or pending response status.")
        receipt = response.get("receipt")
        if receipt:
            check(receipt["response_id"].startswith("resp_") and receipt["request_id"]
                  and receipt["response_id"] not in seen_receipts and receipt["request_id"] not in seen_requests,
                  "Invalid or duplicated model receipt.")
            seen_receipts.add(receipt["response_id"])
            seen_requests.add(receipt["request_id"])
            check(response["raw_sha256"] == sha256(response["raw"].encode()).hexdigest()
                  and generate.expression(response["raw"]) == response["expression"], "Edited model output.")
        completed = response["status"] == "completed" and bool(response.get("expression"))
        if response["status"] == "completed":
            check(receipt and receipt["served_model"] == job["request"]["model"] and
                  response["finish_reason"] == "completed" and receipt["incomplete_reason"] is None and
                  receipt["reasoning_effort"] is None and response["refusal"] is None,
                  "Completed revision lacks a matching successful provider receipt.")
        observed = evidence["native"][jid]
        check(set(observed) == (set(SPLITS) if completed else set()), "Missing or unexpected native evaluation.")
        transitions = []
        for ledger in tasks[tid]["ledgers"]:
            split = ledger["id"]
            if split not in SPLITS:
                continue
            baseline = original[lane][tid]["native"][split]["cells"]
            after = cells_after(tasks[tid], ledger, response["expression"], observed[split]) if completed else None
            for i, cell in enumerate(baseline):
                coord = {k: cell[k] for k in ("entity", "date", "expected")}
                if after is None:
                    state, actual = ("matrix_error" if completed else "no_revision"), None
                else:
                    revised = after[i]
                    check(all(revised[k] == v for k, v in coord.items()), "Repaired matrix coordinates or oracle shifted.")
                    state, actual = revised["state"], revised["actual"]
                transitions.append({**coord, "split": split, "before": cell["state"], "original_value": cell["actual"],
                                    "after": state, "revised_value": actual})
        check(len(transitions) == 18 and all(c["before"] in {"wrong", "pass"} for c in transitions),
              "Incomplete original hidden grid or non-executable original.")
        baseline_pass = sum(c["before"] == "pass" for c in transitions)
        correct = sum(c["after"] == "pass" for c in transitions)
        fixed = sum(c["before"] == "wrong" and c["after"] == "pass" for c in transitions)
        lost = sum(c["before"] == "pass" and c["after"] != "pass" for c in transitions)
        errors = sum(c["after"] in {"error", "matrix_error"} for c in transitions)
        lost_error = sum(c["before"] == "pass" and c["after"] in {"error", "matrix_error"} for c in transitions)
        check(correct == baseline_pass + fixed - lost, "Nonconserving cell transitions.")
        results[jid] = {"original_correct": baseline_pass, "correct": correct, "fixed": fixed, "lost": lost,
                        "lost_to_execution_error": lost_error, "execution_errors": errors,
                        "missing": sum(c["after"] == "no_revision" for c in transitions),
                        "all_correct": correct == 18, "native_executable": completed and not errors,
                        "cells": transitions}
    totals = {}
    for arm in ARMS:
        selected = [r for jid, r in results.items() if jid.endswith("/" + arm)]
        totals[arm] = {k: sum(r[k] for r in selected) for k in
                       ("all_correct", "original_correct", "correct", "fixed", "lost", "lost_to_execution_error",
                        "execution_errors", "missing", "native_executable")}
    paired = {"both": 0, "A_only": 0, "B_only": 0, "neither": 0}
    for lane, tids in TASKS.items():
        for tid in tids:
            a, b = (results[f"{lane}/{tid}/{arm}"]["all_correct"] for arm in ARMS)
            paired[("neither", "B_only", "A_only", "both")[2 * int(a) + int(b)]] += 1
    return {"freeze_commit": FREEZE_COMMIT, "by_arm": totals, "paired": paired, "drafts": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "collect", "score", "replay"))
    cmd = parser.parse_args().command
    if cmd == "freeze":
        planned = manifest()
        if FREEZE.exists():
            check(read_json(FREEZE) == planned, "Refusing to overwrite a different request freeze.")
        else:
            persist(FREEZE, planned)
        print("14 screen-only requests:", fingerprint(planned))
    elif cmd == "collect":
        collect()
    else:
        if cmd == "score":
            evidence = record_results()
            results = analyze(evidence)
            with ZipFile(RESULTS.with_suffix(".partial"), "w", ZIP_DEFLATED) as z:
                for name, obj in (("evidence.json", evidence), ("results.json", results)):
                    z.writestr(name, compact(obj).encode())
            RESULTS.with_suffix(".partial").replace(RESULTS)
        else:
            with ZipFile(witness.RECORDING) as z:
                witness.replay(json.loads(z.read("traces.json")), read_json(WITNESSES))
            with ZipFile(RESULTS) as z:
                evidence = json.loads(z.read("evidence.json"))
                results = analyze(evidence)
                check(results == json.loads(z.read("results.json")), "Published scores differ from offline rescoring.")
        print(json.dumps({"by_arm": results["by_arm"], "paired": results["paired"]}, indent=2))


if __name__ == "__main__":
    main()

