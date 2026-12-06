"""Compare the four model lanes on the frozen DAX study. Makes no model calls."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import hashlib
from pathlib import Path
import time

import generate
import study
from inference import fingerprint, persist, read_json, writer_lock

LANES = {
    "medium": "GPT-5.5 medium", "low": "GPT-5.5 low",
    "qwen-coder-7b": "Qwen2.5-Coder-7B", "phi4-mini": "Phi-4-mini",
}
FOLLOWUP = {"01", "06", "07", "08", "10"}
ARMS = ("detail_screen", "mixed_screen")
ROOT = study.ROOT


def source_lane(lane, task):
    if lane == "medium":
        return "openai-medium-16384" if task in FOLLOWUP else "openai"
    return "openai-low-16384" if lane == "low" else lane


def identity(source, task, jobs, profiles, freeze, commit):
    base = "openai" if source.startswith("openai") else source
    request, profile = deepcopy(jobs[base][task]), deepcopy(profiles[base])
    if source.endswith("-16384"):
        for config in (request, profile["parameters"]):
            config["max_output_tokens"] = 16384
            config["reasoning"] = {"effort": source.split("-")[1]}
    return {"model": source, "task": task, "request": request, "profile": profile,
            "request_sha256": fingerprint(request), "freeze_sha256": freeze, "freeze_commit": commit}


def read_candidate(path, expected):
    if not path.exists():
        return None
    record = read_json(path)
    checksum = record.pop("record_sha256")
    if checksum != fingerprint(record) or any(record.get(k) != value for k, value in expected.items()):
        raise ValueError(f"Record does not match its frozen identity: {path}")
    if record["status"] == "pending":
        return None
    if expected["model"].endswith("-16384"):
        attempts = record["attempts"]
        if (not attempts or record["attempt_count"] != len(attempts)
                or record["retry_count"] != len(attempts) - 1
                or [a["number"] for a in attempts] != list(range(1, len(attempts) + 1))
                or attempts[-1]["status"] != record["status"]):
            raise ValueError(f"Invalid retry ledger: {path}")
    if "raw" in record:
        raw = record["raw"]
        if (record["raw_sha256"] != hashlib.sha256(raw.encode()).hexdigest()
                or record["expression"] != generate.expression(raw)):
            raise ValueError(f"Raw answer and extracted expression disagree: {path}")
    if record["status"] == "completed":
        receipt = record["receipt"]
        if receipt.get("served_model") != expected["request"]["model"] or not record["raw"].strip():
            raise ValueError(f"Invalid completed generation or served model: {path}")
        if expected["model"].startswith("openai"):
            if (not receipt.get("response_id") or record["finish_reason"] != "completed"
                    or receipt["reasoning_effort"] != expected["request"]["reasoning"]["effort"]):
                raise ValueError(f"Unexpected Responses API receipt: {path}")
        elif record["finish_reason"] != "stop":
            raise ValueError(f"Unexpected local completion reason: {path}")
    return {**record, "record_sha256": checksum}


def previous_native(root):
    folder = root / "openai-evaluation"
    archive = read_json(folder / "native-recordings.json")
    if read_json(folder / "summary.json")["native_recordings_sha256"] != fingerprint(archive):
        raise ValueError("The original evaluation and its recordings no longer agree.")
    return archive


def classify_split(task, ledger, expr, record):
    states = study.score(task, ledger, expr, record)
    native = record["result"]
    matrix = native["axes"]["dimension"]["matrix"]
    by_key = {(r["EntityKey"], r["DayKey"]): r for r in matrix["rows"]}
    cells = []
    for index, (entity, day) in enumerate(study.coordinates(ledger)):
        row = by_key[entity, day]
        cells.append({"entity": entity, "date": day, "state": states[index], "expected": row["ReferenceValue"],
                      "actual": row["CandidateValue"] if states[index] != "error" else None})
    return {"cells": cells, "definition_error": native["definition_error"],
            "request_sha256": record["input_sha256"], "native_sha256": fingerprint(record),
            "engine_version": native["version"]}


def assess(task, record, native, previous, replay):
    status = record["status"]
    source = record["model"]
    out = {"task": task["id"], "name": task["name"], "source": source,
           "output_cap": record["request"].get("max_output_tokens", record["request"].get("max_tokens")),
           "generation_status": status, "retry_count": record.get("retry_count", 0),
           "draft_sha256": record["record_sha256"], "request_sha256": record["request_sha256"],
           "raw_sha256": record.get("raw_sha256"), "formula_present": bool(record.get("expression")),
           "executable": False, "all_27_correct": False, "hidden_wrong": None,
           "detail_screen": None, "mixed_screen": None, "native": {}}
    if status != "completed" or not out["formula_present"]:
        return {**out, "classification": status if status != "completed" else "no_expression"}, {}
    expr = record["expression"]
    added = {}
    old = previous.get(task["id"]) if source == "openai" else None
    if old and old["record_sha256"] != record["record_sha256"]:
        raise ValueError("Original native records refer to a different first draft.")
    for ledger in task["ledgers"]:
        lid = ledger["id"]
        request = study.native_request(task, ledger, expr)
        digest = fingerprint(request)
        entry = native.get(digest)
        if entry:
            raw = entry["record"]
            if entry["sha256"] != fingerprint(raw):
                raise ValueError(f"Invalid cached native receipt checksum: {digest}")
        elif replay:
            raise ValueError(f"Missing native recording for {source}/{task['id']}/{lid}")
        elif old:
            raw = old["ledgers"][lid]
        else:
            raw = study.run_engine(request)
        out["native"][lid] = classify_split(task, ledger, expr, raw)
        if entry is None:
            added[digest] = {"record": raw, "sha256": fingerprint(raw)}
    states = {lid: [cell["state"] for cell in panel["cells"]] for lid, panel in out["native"].items()}
    out.update(study.paired_result(states))
    out["all_27_correct"] = all(state == "pass" for cells in states.values() for state in cells)
    if any(v["definition_error"] for v in out["native"].values()):
        outcome = "compile_error"
    elif not out["executable"]:
        outcome = "evaluation_error"
    elif out["all_27_correct"]:
        outcome = "exact"
    else:
        outcome = "wrong"
    return {**out, "classification": outcome}, added


def summarize(items):
    executable = [r for r in items if r["executable"]]
    hidden_wrong = [r for r in executable if r["hidden_wrong"]]
    counts = Counter(cell["state"] for r in items for ledger in r["native"].values() for cell in ledger["cells"])
    return {"generation_records": len(items), "returned_formulas": sum(r["formula_present"] for r in items),
            "completed_formulas": sum(r["formula_present"] and r["generation_status"] == "completed" for r in items),
            "classifications": dict(Counter(r["classification"] for r in items)),
            "executable": len(executable), "exact": sum(r["all_27_correct"] for r in executable),
            "wrong_on_hidden": len(hidden_wrong),
            "false_accepts": {arm: sum(r[arm] for r in hidden_wrong) for arm in ARMS},
            "screen_disagreements_on_hidden_wrong": [r["task"] for r in hidden_wrong
                                                    if r["detail_screen"] != r["mixed_screen"]],
            "screen_miss_denominator": len(hidden_wrong),
            "screen_passes_on_executable": {arm: sum(r[arm] for r in executable) for arm in ARMS},
            "correct_cells": counts["pass"], "wrong_cells": counts["wrong"], "error_slots": counts["error"],
            "planned_cells": 270, "numeric_or_blank_cells": counts["pass"] + counts["wrong"]}


def make_report(report):
    counts = report["counts"]
    lines = ["# Four model settings on ten DAX indicators", "",
             f"{sum(v['generation_records'] for v in counts.values())}/40 generation records available. "
             f"Frozen study commit `{report['freeze_commit'][:7]}`. Each indicator has 27 checks across three ledgers.", "",
             "| Lane | Completed formulas / 10 | Executable / 10 | All 27 correct / 10 | "
             "Wrong on hidden / executable | Detail misses / hidden-wrong | Mixed misses / hidden-wrong |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for lane, v in counts.items():
        den = v["screen_miss_denominator"]
        ratios = [f"{v['false_accepts'][arm]}/{den}" if den else "— (0 eligible)" for arm in ARMS]
        hidden = f"{v['wrong_on_hidden']}/{v['executable']}" if v["executable"] else "— (0 executable)"
        lines.append(f"| {LANES[lane]} | {v['completed_formulas']}/10 | {v['executable']}/10 | "
                     f"{v['exact']}/10 | {hidden} | {ratios[0]} | {ratios[1]} |")
    lines.extend(["", "A miss is a hidden-wrong executable formula that passed all six checks on the screen. "
                  "The hidden set contains 18 checks per indicator. A zero denominator produces an undefined rate.", "",
                  "## Indicators", "", "| Indicator | GPT-5.5 medium | GPT-5.5 low | Qwen2.5-Coder-7B | Phi-4-mini |",
                  "|---|---|---|---|---|"])
    for task in report["indicators"]:
        tid = task["id"]
        values = []
        for lane in LANES:
            row = report["tasks"][lane].get(tid)
            if not row:
                values.append("Awaiting record")
            else:
                label = row["classification"].replace("_", " ")
                if label in ("exact", "wrong", "evaluation error"):
                    correct = sum(c["state"] == "pass" for x in row["native"].values() for c in x["cells"])
                    label = f"{label} ({correct}/27)"
                if lane == "medium":
                    label += f" · {row['output_cap']:,}"
                values.append(label)
        lines.append("| " + " | ".join([f"{tid} {task['name']}", *values]) + " |")
    lines.extend(["", "Medium uses the original 4,096-token completions on 02, 03, 04, 05 and 09, and a "
                  "16,384-token follow-up on 01, 06, 07, 08 and 10. Low uses 16,384 on all ten. Both "
                  "OpenAI lanes use the same dated GPT-5.5 snapshot. The five medium follow-up questions "
                  "were selected after observing delivery failures, so the combined ten-question result "
                  "is descriptive. For a matched-cap comparison, use the five follow-up indicators.",
                  "", "The local models use the frozen Q4_K_M weights, llama.cpp b8500 and a 4,096-token cap. "
                  "A compile error means the native engine rejected the extracted definition. An evaluation error "
                  "means a compiled expression failed on at least one coordinate. Both exclude the formula "
                  "from the silent-error and screen-miss denominators.",
                  "", "## Matched GPT comparison", "",
                  "| Indicators | Effort | Completed | Executable | Exact |", "|---|---|---:|---:|---:|"])
    for lane in ("medium", "low"):
        sample = [r for t, r in report["tasks"][lane].items() if t in FOLLOWUP]
        m = summarize(sample)
        lines.append(f"| 01, 06, 07, 08, 10 | {lane} | {m['completed_formulas']}/5 | "
                     f"{m['executable']}/5 | {m['exact']}/5 |")
    for lane in LANES:
        for row in report["tasks"][lane].values():
            if not (row["hidden_wrong"] and row["mixed_screen"] and not row["detail_screen"]):
                continue
            detail = next(c for c in row["native"]["screen"]["cells"][:6] if c["state"] == "wrong")
            lines += ["", f"## {LANES[lane]} on {row['name'].lower()}", "",
                      f"The detail-only screen caught a mismatch at {detail['entity']} on {detail['date']} "
                      f"(expected {display_value(detail['expected'])}, returned {display_value(detail['actual'])}). "
                      "The mixed screen skipped this detail and passed all six of its checks."]
            for lid in study.SPLITS[1:]:
                subtotal = next((c for c in row["native"][lid]["cells"][6:8] if c["state"] == "wrong"), None)
                if subtotal:
                    lines += [f"On {lid}, the {subtotal['entity']} subtotal was "
                              f"{display_value(subtotal['expected'])}. The formula returned "
                              f"{display_value(subtotal['actual'])}."]
                    break
    lines += ["", "The summary JSON contains request and response checksums, native engine versions, "
              "every evaluated coordinate, both six-cell screen verdicts and denominators. The native archive "
              "indexes the complete Tabular output by request checksum.", ""]
    return "\n".join(lines)


def display_value(value):
    return "BLANK" if value is None else str(value)


def run(root, watch, replay, workers):
    tasks, manifest = study.verified_inputs()
    commit = study.verify_committed()
    freeze = fingerprint(manifest)
    profiles = generate.settings()
    jobs = generate.requests_for(study.public_prompts(), study.SYSTEM)
    original = {} if replay else previous_native(root)
    output = root / "comparison"
    cache_file = output / "native-recordings.json"
    summary_file = output / "summary.json"
    table_file = output / "comparison.md"
    with writer_lock(root, output):
        native = read_json(cache_file) if cache_file.exists() else {}
        results = {lane: {} for lane in LANES}
        while True:
            queue = []
            for lane in LANES:
                for task in tasks:
                    tid = task["id"]
                    if tid in results[lane]:
                        continue
                    source = source_lane(lane, tid)
                    path = root / source / f"{tid}.json"
                    expected = identity(source, tid, jobs, profiles, freeze, commit)
                    record = read_candidate(path, expected)
                    if record is not None:
                        queue.append((lane, task, record))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                work = {pool.submit(assess, t, r, native, original, replay): (lane, t["id"])
                        for lane, t, r in queue}
                for future in as_completed(work):
                    lane, tid = work[future]
                    result, fresh = future.result()
                    results[lane][tid] = result
                    if fresh:
                        # Two lanes occasionally return byte-identical expressions for the same task.
                        # Preserve the first native receipt, including its capture time, on offline replay.
                        for digest, entry in fresh.items():
                            first = native.setdefault(digest, entry)
                            if first["record"]["result"] != entry["record"]["result"]:
                                raise ValueError(f"Different native values for the same request: {digest}")
                            for panel in result["native"].values():
                                if panel["request_sha256"] == digest:
                                    panel["native_sha256"] = first["sha256"]
                        persist(cache_file, native)
                    print(f"{lane} {tid}: {result['classification']}", flush=True)
            complete = all(len(r) == len(tasks) for r in results.values())
            if queue or complete:
                # Deterministic order keeps the artifact stable across parallel and offline replay.
                ordered = {lane: dict(sorted(items.items())) for lane, items in results.items()}
                if complete:
                    used_receipts = {panel["request_sha256"] for items in ordered.values() for row in items.values()
                                     for panel in row["native"].values()}
                    if used_receipts != native.keys():
                        raise ValueError("Native receipt inventory differs from the forty generation records.")
                report = {"freeze_commit": commit, "freeze_sha256": freeze, "native_sha256": fingerprint(native),
                          "complete": complete, "indicators": [{"id": t["id"], "name": t["name"]} for t in tasks],
                          "counts": {lane: summarize(list(items.values())) for lane, items in ordered.items()},
                          "tasks": ordered}
                if replay:
                    if not complete or report != read_json(summary_file) or make_report(report) != table_file.read_text(encoding="utf-8"):
                        raise ValueError("Archived comparison does not match the replay.")
                else:
                    persist(summary_file, report)
                    temp = table_file.with_suffix(".tmp")
                    temp.write_text(make_report(report), encoding="utf-8")
                    temp.replace(table_file)
            if complete:
                return
            if not watch:
                raise SystemExit("Generation records are still missing.")
            time.sleep(5)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT / "runs/cross-model")
    cli.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--watch", action="store_true", help="Score each lane as its responses arrive.")
    mode.add_argument("--replay", action="store_true", help="Verify all results without starting Tabular.")
    args = cli.parse_args()
    run(args.root.resolve(), args.watch, args.replay, args.jobs)
