"""Compare four or six model settings on the frozen DAX study. Makes no model calls."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

import generate
import study
from inference import fingerprint, persist, read_json, writer_lock

LANES = {
    "medium": "GPT-5.5 medium", "low": "GPT-5.5 low",
    "qwen-coder-7b": "Qwen2.5-Coder-7B", "phi4-mini": "Phi-4-mini",
}
STANDARD_MODELS = {"openai-4.1-16384": "gpt-4.1-2025-04-14",
                   "openai-4.1-mini-16384": "gpt-4.1-mini-2025-04-14"}
SIX_LANES = {"medium": LANES["medium"], "low": LANES["low"],
             "openai-4.1-16384": "GPT-4.1", "openai-4.1-mini-16384": "GPT-4.1 mini",
             "qwen-coder-7b": LANES["qwen-coder-7b"], "phi4-mini": LANES["phi4-mini"]}
FOLLOWUP = {"01", "06", "07", "08", "10"}
ARMS = ("detail_screen", "mixed_screen")
ROOT = study.ROOT
FREEZE_ID = "c7bc670abe19b7e88f467cdd21a93608ca30308a"
FREEZE_DIGEST = "9a4db81fbdc596cceeac9bcc7338fd53355ff84358d1ac3d3c004b52f7a75fc3"
BUNDLE_DIGEST = "34c6a88d972f76a84c38ef9c9ff1ed072a367acb8aa7588916f8a6e390b64610"


def source_lane(lane, task):
    if lane == "medium":
        return "openai-medium-16384" if task in FOLLOWUP else "openai"
    return "openai-low-16384" if lane == "low" else lane


def identity(source, task, jobs, profiles, freeze, commit):
    base = "openai" if source.startswith("openai") else source
    request, profile = deepcopy(jobs[base][task]), deepcopy(profiles[base])
    if source in STANDARD_MODELS:
        profile["model"] = request["model"] = STANDARD_MODELS[source]
        for config in (request, profile["parameters"]):
            del config["reasoning"]
            config.update(max_output_tokens=16384, temperature=0)
    elif source.endswith("-16384"):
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
                    or receipt["reasoning_effort"] != expected["request"].get("reasoning", {}).get("effort")):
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


def matrix_diagnostic(request, ledger):
    """Repeat the grouped query and test each coordinate beside a reference-only positive control."""
    test = deepcopy(request)
    views = test["queries"]["dimension"]
    grouped = views["matrix"][0]
    views["scalar"] = [grouped.replace("IFERROR([Candidate], TRUE())", "IFERROR([StudyReference], TRUE())")]
    for entity, day in study.coordinates(ledger):
        entities = [entity] if entity else ledger["entities"]
        dates = [day] if day else ledger["dates"]
        groups = (["'E'[Entity]"] if entity else []) + (["'D'[Date]"] if day else [])
        members = [
            "TREATAS({" + ", ".join(map(study._quote, entities)) + "}, 'E'[Entity])",
            "TREATAS({" + ", ".join(f'dt\"{d}\"' for d in dates) + "}, 'D'[Date])",
        ]
        observations = ['"Keep", 1', '"Ref", IGNORE([StudyReference])',
                        '"Value", IGNORE(IFERROR([Candidate], TRUE()))']
        table = "SUMMARIZECOLUMNS(" + ", ".join(groups + members + observations) + ")"
        e = study._quote(entity) if entity else "BLANK()"
        d = study._quote(day) if day else "BLANK()"
        views["matrix"].append(
            f'EVALUATE SELECTCOLUMNS({table}, "EntityKey", {e}, "DayKey", {d}, "ReferenceValue", [Ref], '
            '"CandidateValue", IF(ISNUMBER([Value]), [Value], BLANK()), '
            '"CandidateError", NOT (ISNUMBER([Value]) || ISBLANK([Value])))')
    return test


def failed_matrix(task, ledger, request, raw, probe, receipt):
    result = raw["result"]
    diagnostics = receipt["result"]
    if (raw["input_sha256"] != fingerprint(request) or receipt["input_sha256"] != fingerprint(probe)
            or result["engine"] != "Microsoft Power BI Desktop Tabular (msmdsrv)"
            or result["engine"] != diagnostics["engine"] or not result["version"]
            or result["version"] != diagnostics["version"] or result["definition_error"]
            or diagnostics["definition_error"]):
        raise ValueError("Unverified native matrix failure.")
    matrix = result["axes"]["dimension"]["matrix"]
    repeated = diagnostics["axes"]["dimension"]["matrix"]
    if matrix["rows"] or [e["batch"] for e in matrix["errors"]] != [0]:
        raise ValueError("Unexpected first matrix error.")
    failed = [error["batch"] for error in repeated["errors"]]
    if not failed or failed[0] != 0:
        raise ValueError("The independent native session did not reproduce the grouped query failure.")
    control = diagnostics["axes"]["dimension"]["scalar"]
    keys = study.coordinates(ledger)
    rows = {(r["EntityKey"], r["DayKey"]): r for r in control["rows"]}
    if control["errors"] or len(control["rows"]) != 9 or set(rows) != set(keys):
        raise ValueError("Same-session reference control failed.")
    oracle = study.core_tasks.oracle if task["id"] <= "05" else study.advanced_tasks.oracle
    for entity, day in keys:
        row = rows[entity, day]
        dates = [day] if day else ledger["dates"]
        expected = oracle(task["id"], ledger, entity, dates)
        if (row["CandidateError"] is not False or row["ScopeValue"] != (11 if day else 10 if entity else 0)
                or row["DateMembers"] != ",".join(dates) or row["EntityCount"] != (1 if entity else 2)
                or not study.equal(expected, row["ReferenceValue"]) or not study.equal(expected, row["CandidateValue"])):
            raise ValueError("The native positive control and Python reference disagree.")
    failed_indices = [i - 1 for i in failed[1:]]
    successful = [key for i, key in enumerate(keys) if i not in failed_indices]
    if (failed_indices != sorted(set(failed_indices)) or not set(failed_indices) <= set(range(9))
            or [(r["EntityKey"], r["DayKey"]) for r in repeated["rows"]] != successful):
        raise ValueError("Incomplete or unexpected coordinate diagnostics.")
    return {"cells": [], "definition_error": None, "matrix_errors": matrix["errors"],
            "request_sha256": raw["input_sha256"], "native_sha256": fingerprint(raw),
            "engine_version": result["version"], "diagnostic": {"request_sha256": receipt["input_sha256"],
            "native_sha256": fingerprint(receipt), "failed_coordinate_indices": failed_indices,
            "reference_cells_verified": 9}}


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
        if source in STANDARD_MODELS and raw["result"]["axes"]["dimension"]["matrix"]["errors"]:
            probe = matrix_diagnostic(request, ledger)
            probe_digest = fingerprint(probe)
            witness = native.get(probe_digest)
            if witness:
                receipt = witness["record"]
                if witness["sha256"] != fingerprint(receipt):
                    raise ValueError("Invalid diagnostic receipt checksum.")
            elif replay:
                raise ValueError("Missing native matrix diagnostic for offline replay.")
            else:
                receipt = study.run_engine(probe)
                added[probe_digest] = {"record": receipt, "sha256": fingerprint(receipt)}
            out["native"][lid] = failed_matrix(task, ledger, request, raw, probe, receipt)
        else:
            out["native"][lid] = classify_split(task, ledger, expr, raw)
        if entry is None:
            added[digest] = {"record": raw, "sha256": fingerprint(raw)}
    if any("matrix_errors" in panel for panel in out["native"].values()):
        return {**out, "classification": "matrix_error"}, added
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
    unreturned = 9 * sum("matrix_errors" in ledger for r in items for ledger in r["native"].values())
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
            **({"matrix_unreturned_slots": unreturned} if unreturned else {}),
            "planned_cells": 270, "numeric_or_blank_cells": counts["pass"] + counts["wrong"]}


def make_report(report):
    counts = report["counts"]
    six = "openai-4.1-16384" in counts
    labels = SIX_LANES if six else LANES
    title = "Six" if six else "Four"
    lines = [f"# {title} model settings on ten DAX indicators", "",
             f"{sum(v['generation_records'] for v in counts.values())}/{len(labels)*10} generation records available. "
             f"Frozen study commit `{report['freeze_commit'][:7]}`. Each indicator has 27 checks across three ledgers.", "",
             "| Lane | Completed formulas / 10 | Executable / 10 | All 27 correct / 10 | "
             "Wrong on hidden / executable | Detail misses / hidden-wrong | Mixed misses / hidden-wrong |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for lane, v in counts.items():
        den = v["screen_miss_denominator"]
        ratios = [f"{v['false_accepts'][arm]}/{den}" if den else "— (0 eligible)" for arm in ARMS]
        hidden = f"{v['wrong_on_hidden']}/{v['executable']}" if v["executable"] else "— (0 executable)"
        lines.append(f"| {labels[lane]} | {v['completed_formulas']}/10 | {v['executable']}/10 | "
                     f"{v['exact']}/10 | {hidden} | {ratios[0]} | {ratios[1]} |")
    lines.extend(["", "A miss is a hidden-wrong executable formula that passed all six checks on the screen. "
                  "The hidden set contains 18 checks per indicator. A zero denominator produces an undefined rate.", "",
                  "## Indicators", "", "| Indicator | " + " | ".join(labels.values()) + " |",
                  "|---" * (1 + len(labels)) + "|"])
    for task in report["indicators"]:
        tid = task["id"]
        values = []
        for lane in labels:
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
                  + ("GPT-5.5 lanes" if six else "OpenAI lanes") + " use the same dated GPT-5.5 snapshot. The five medium follow-up questions "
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
    if six:
        lines.extend(["", "## Non-reasoning models", "",
                      "GPT-4.1 and GPT-4.1 mini use their April 14, 2025 snapshots, a 16,384-token "
                      "output ceiling and temperature zero on all ten questions.", "",
                      "| Setting | Exact | Executable with a wrong value | Definition error | Cell evaluation error | Matrix error |",
                      "|---|---:|---:|---:|---:|---:|"])
        for lane in STANDARD_MODELS:
            classes = counts[lane]["classifications"]
            values = [classes.get(k, 0) for k in ("exact", "wrong", "compile_error", "evaluation_error", "matrix_error")]
            lines.append("| " + " | ".join([labels[lane], *map(str, values)]) + " |")
        for lane in STANDARD_MODELS:
            for row in report["tasks"][lane].values():
                if row["classification"] == "matrix_error":
                    panels = [p for p in row["native"].values() if "diagnostic" in p]
                    failed = sum(len(p["diagnostic"]["failed_coordinate_indices"]) for p in panels)
                    total = 9 * len(panels)
                    lines.extend(["", f"{labels[lane]} indicator {row['task']} compiled, but Tabular failed to return "
                                  f"the grouped query on {len(panels)} ledgers, including a repeat in a separate session. "
                                  f"Single-coordinate queries failed in {failed}/{total} probes. The reference-only "
                                  f"query in the same sessions matched the Python oracle at all {total} coordinates. "
                                  "The missing grouped results have no observed candidate values and contribute "
                                  "zero numeric checks or screen verdicts."])
                    if lane == "openai-4.1-16384" and row["task"] == "07":
                        lines.append("On the screening ledger, the provider reported that a store name could "
                                     "not be converted to a Boolean filter. The draft passed the text column "
                                     "`Sales[Store]` directly to `KEEPFILTERS`. "
                                     "[Native provider diagnostic](diagnostics/07-text-filter/result.json)")
        lines.extend(["", "For each executable draft with a wrong value, the table gives one observed "
                      "disagreement. Selection prefers a held-out ledger and then an aggregate on that "
                      "ledger. The last column counts correct detail cells on the same ledger.", "",
                      "| Setting | Indicator | Ledger | Coordinate | Expected | Actual | Correct details |",
                      "|---|---|---|---|---:|---:|---:|"])
        for lane in STANDARD_MODELS:
            for row in report["tasks"][lane].values():
                if row["classification"] != "wrong":
                    continue
                examples = [ex for ex in report["counterexamples"]
                            if ex["setting"] == lane and ex["task"] == row["task"]]
                example = min(examples, key=lambda ex: (ex["ledger"] == "screen", ex["level"] == "detail"))
                label = " / ".join(x for x in (example["entity"], example["date"]) if x)
                coordinate = (example["level"] + " " + label).strip()
                details = row["native"][example["ledger"]]["cells"][:6]
                correct_details = sum(c["state"] == "pass" for c in details)
                lines.append(f"| {labels[lane]} | {row['task']} | {example['ledger']} | {coordinate} | "
                             f"{display_value(example['expected'])} | {display_value(example['actual'])} | "
                             f"{correct_details}/6 |")
        lines.extend(["", "The counterexamples array in the summary lists every wrong numeric or BLANK value "
                      "from executable drafts, with its source lane, ledger, coordinate and disagreement type. "
                      "Each entry points back to the generation and native recording checksums."])
    for lane in labels:
        for row in report["tasks"][lane].values():
            if six and row["hidden_wrong"] and row["detail_screen"] and not row["mixed_screen"]:
                lines.extend(["", f"## {labels[lane]} on {row['name'].lower()}", "",
                              "The six-detail screen accepted this draft. The mixed screen caught an aggregate error."])
                if lane == "openai-4.1-mini-16384" and row["task"] == "07":
                    lines.append("The formula filters sales to `SELECTEDVALUE(E[Entity])`. Both stores are "
                                 "visible at the grand total, so the expression filters buyers against a blank "
                                 "store value and returns zero. "
                                 "[Submitted formula](../openai-4.1-mini-16384/07.json)")
                for lid, panel in row["native"].items():
                    matched = sum(c["state"] == "pass" for c in panel["cells"][:6])
                    subtotal_matches = sum(c["state"] == "pass" for c in panel["cells"][6:8])
                    total = panel["cells"][8]
                    if total["state"] == "wrong":
                        lines.append(f"On {lid}, {matched}/6 detail cells and {subtotal_matches}/2 subtotals matched. "
                                     f"The grand total was {display_value(total['actual'])}, "
                                     f"with {display_value(total['expected'])} expected.")
            if not (row["hidden_wrong"] and row["mixed_screen"] and not row["detail_screen"]):
                continue
            detail = next(c for c in row["native"]["screen"]["cells"][:6] if c["state"] == "wrong")
            lines += ["", f"## {labels[lane]} on {row['name'].lower()}", "",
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


def counterexamples(results):
    entries = []
    for lane, items in results.items():
        for tid, row in items.items():
            if row["classification"] != "wrong":
                continue
            for split, ledger in row["native"].items():
                for index, c in enumerate(ledger["cells"]):
                    if c["state"] != "wrong":
                        continue
                    level = "detail" if index < 6 else "subtotal" if index < 8 else "grand total"
                    mismatch = ("unexpected_blank" if c["actual"] is None else
                                "unexpected_number" if c["expected"] is None else "unequal_numbers")
                    entries.append({"id": f"{lane}/{tid}/{split}/{index}", "setting": lane, "task": tid,
                                    "ledger": split, "cell_index": index, "level": level, "mismatch": mismatch,
                                    "entity": c["entity"], "date": c["date"],
                                    "expected": c["expected"], "actual": c["actual"],
                                    "draft_sha256": row["draft_sha256"], "native_sha256": ledger["native_sha256"]})
    return entries


def run(root, watch, replay, workers, six=False, progress=True):
    tasks, manifest = study.verified_inputs()
    freeze = fingerprint(manifest)
    # Release archives and shallow checkouts may have no history of the freeze.
    commit = FREEZE_ID if replay and freeze == FREEZE_DIGEST else study.verify_committed()
    profiles = generate.settings()
    jobs = generate.requests_for(study.public_prompts(), study.SYSTEM)
    lanes = SIX_LANES if six else LANES
    original = {} if replay or six else previous_native(root)
    output = root / ("six-settings" if six else "comparison")
    cache_file = output / "native-recordings.json"
    summary_file = output / "summary.json"
    table_file = output / "comparison.md"
    with writer_lock(root, output):
        native = read_json(cache_file) if cache_file.exists() else {}
        seed = root / "comparison" / "native-recordings.json"
        if six and not replay and not native and seed.exists():
            native = read_json(seed)
            if fingerprint(native) != read_json(seed.with_name("summary.json"))["native_sha256"]:
                raise ValueError("Original four-setting native archive checksum mismatch.")
            persist(cache_file, native)
        results = {lane: {} for lane in lanes}
        while True:
            queue = []
            for lane in lanes:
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
                                if panel.get("diagnostic", {}).get("request_sha256") == digest:
                                    panel["diagnostic"]["native_sha256"] = first["sha256"]
                        persist(cache_file, native)
                    if progress:
                        print(f"{lane} {tid}: {result['classification']}", flush=True)
            complete = all(len(r) == len(tasks) for r in results.values())
            if queue or complete:
                # Deterministic order keeps the artifact stable across parallel and offline replay.
                ordered = {lane: dict(sorted(items.items())) for lane, items in results.items()}
                if complete:
                    used_receipts = {panel["request_sha256"] for items in ordered.values() for row in items.values()
                                     for panel in row["native"].values()}
                    used_receipts.update(panel["diagnostic"]["request_sha256"]
                                         for items in ordered.values() for row in items.values()
                                         for panel in row["native"].values() if "diagnostic" in panel)
                    if used_receipts != native.keys():
                        raise ValueError("Native receipt inventory differs from the generation records.")
                report = {"freeze_commit": commit, "freeze_sha256": freeze, "native_sha256": fingerprint(native),
                          "complete": complete, "indicators": [{"id": t["id"], "name": t["name"]} for t in tasks],
                          "counts": {lane: summarize(list(items.values())) for lane, items in ordered.items()},
                          "tasks": ordered}
                if six:
                    report["counterexamples"] = counterexamples(ordered)
                if replay:
                    if not complete or report != read_json(summary_file) or make_report(report) != table_file.read_text(encoding="utf-8"):
                        raise ValueError("Archived comparison does not match the replay.")
                else:
                    persist(summary_file, report)
                    temp = table_file.with_suffix(".tmp")
                    temp.write_text(make_report(report), encoding="utf-8")
                    temp.replace(table_file)
            if complete:
                return report
            if not watch:
                raise SystemExit("Generation records are still missing.")
            time.sleep(5)


def replay_bundle():
    path = Path(__file__).with_name("six-settings.zip")
    if hashlib.sha256(path.read_bytes()).hexdigest() != BUNDLE_DIGEST:
        raise ValueError("Six-setting evidence bundle checksum mismatch.")
    with TemporaryDirectory(prefix="dax-six-settings-") as directory:
        with ZipFile(path) as archive:
            archive.extractall(directory)
        report = run(Path(directory), False, True, 2, six=True, progress=False)
    print("Verified 60 first drafts against their archived Tabular results.")
    for setting, counts in report["counts"].items():
        print(f"  {SIX_LANES[setting]:<18} {counts['executable']:>2}/10 executable, {counts['exact']:>2}/10 exact")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=ROOT / "runs/cross-model")
    cli.add_argument("--six", action="store_true", help="Include the two GPT-4.1 settings in a separate report.")
    cli.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--bundle", action="store_true", help="Replay the bundled six-setting evidence offline.")
    mode.add_argument("--watch", action="store_true", help="Score each lane as its responses arrive.")
    mode.add_argument("--replay", action="store_true", help="Verify all results without starting Tabular.")
    args = cli.parse_args()
    if args.bundle:
        replay_bundle()
    else:
        run(args.root.resolve(), args.watch, args.replay, args.jobs, args.six)
