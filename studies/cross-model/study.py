"""Freeze and replay the paired cross-model Tabular study."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

import advanced_tasks
import core_tasks
from daxlab import input_hash, read_json, run_engine, write_json
from experiment import equal
from matrix_queries import _quote, _result_columns

SYSTEM = "Return exactly one DAX measure expression. No explanation, name assignment, code fences or tools."
FREEZE = HERE / "freeze.json"
SPLITS = ["screen", "holdout-a", "holdout-b"]
FILES = [HERE / name for name in ("study.py", "generate.py", "core_tasks.py", "advanced_tasks.py")]
FILES += [ROOT / "src" / name for name in ("daxlab.py", "lab_paths.py", "experiment.py", "matrix_queries.py",
          "inference.py", "prepare_inference.py", "inference_manifest.json",
          "engine/run.ps1", "engine/matrix.ps1", "engine/protocol2.ps1", "engine/model.ps1")]
POLICY = {"detail_screen": [0, 1, 2, 3, 4, 5], "mixed_screen": [0, 2, 4, 6, 7, 8],
          "order": "entity-major details, both entity subtotals, grand total",
          "holdout_cells": "all nine coordinates per holdout, both holdouts",
          "unit": "one first draft per model and indicator; same draft for both screening arms",
          "adjudication": "one executable draft requires numeric/BLANK results at all 27 cells; then hidden-wrong if any of 18 holdout values disagree; false acceptance is a passing screen among these hidden-wrong drafts",
          "reporting": "per model report executable/all 10, hidden-wrong/executable and both screen miss counts/hidden-wrong; zero denominator is undefined. Report paired discordances by task. Controls never enter model denominators.",
          "reduction": "preserve six correct detail members and identical failing subtotal/grand identifiers and mismatch kinds; exclude execution errors; verify every legal single deletion"}


def task_list():
    return core_tasks.tasks() + advanced_tasks.tasks()


def public_prompts():
    prompts = {}
    for task in task_list():
        schema = "\n".join(f"{table}: " + ", ".join(f"{k} ({v})" for k, v in columns.items())
                           for table, columns in task["schema"].items())
        relationships = "\n".join(
            f"{r['toTable']}[{r['toColumn']}] (1) -> {r['fromTable']}[{r['fromColumn']}] (*) "
            f"({'active' if r['active'] else 'inactive'})" for r in task["relationships"])
        prompts[task["id"]] = (
            f"{task['prompt']}\n\nMatrix hierarchy: E[Entity] > D[Date]. "
            "Evaluate in the current filter context at detail, entity subtotal and grand total. "
            "The date dimension can contain dates outside the selection. "
            f"No predefined measures.\nTables and types:\n{schema}\nRelationships (single direction):\n{relationships}")
    return prompts


def validate(task, ledger):
    entities, dates, tables = (ledger[k] for k in ("entities", "dates", "tables"))
    if (len(set(entities)) != 2 or len(entities) != 2 or any(not isinstance(e, str) or not e for e in entities)
            or sorted(set(dates)) != dates or len(dates) != 3
            or any(date.fromisoformat(d).isoformat() != d for d in dates)):
        raise ValueError("Expected two named entities and three ordered dates.")
    if set(tables) != set(task["schema"]):
        raise ValueError("Table schema and ledger differ.")
    for name, columns in task["schema"].items():
        for row in tables[name]:
            if row.keys() != columns.keys():
                raise ValueError(f"Unexpected columns in {name}.")
    if not set(entities) <= {r["Entity"] for r in tables["E"]} or not set(dates) <= {r["Date"] for r in tables["D"]}:
        raise ValueError("Missing selected dimension members.")
    for rel in task["relationships"]:
        keys = [r[rel["toColumn"]] for r in tables[rel["toTable"]]]
        fk = {r[rel["fromColumn"]] for r in tables[rel["fromTable"]]} - {None}
        if len(set(keys)) != len(keys) or not fk <= set(keys):
            raise ValueError(f"Invalid dimension keys for {rel}.")


def native_request(task, ledger, expression):
    validate(task, ledger)
    entities = ", ".join(map(_quote, ledger["entities"]))
    dates = ", ".join(f'dt"{d}"' for d in ledger["dates"])
    obs = {"ScopeValue": "10 * ISINSCOPE('E'[Entity]) + ISINSCOPE('D'[Date])",
           "DateMembers": """CONCATENATEX(VALUES('D'[Date]), FORMAT('D'[Date], "yyyy-MM-dd"), ",", 'D'[Date], ASC)""",
           "EntityCount": "COUNTROWS(VALUES('E'[Entity]))", "ReferenceValue": "[StudyReference]",
           "RawCandidate": "IFERROR([Candidate], TRUE())"}
    measured = ",\n".join(f'"{name}", IGNORE({expr})' for name, expr in obs.items())
    matrix = f"""EVALUATE SELECTCOLUMNS(
       SUMMARIZECOLUMNS(
         ROLLUPADDISSUBTOTAL('E'[Entity], "EntityRolled", 'D'[Date], "DateRolled"),
         TREATAS({{{entities}}}, 'E'[Entity]), TREATAS({{{dates}}}, 'D'[Date]),
         "Keep", 1, {measured}),
       "EntityKey", 'E'[Entity], "DayKey", IF(ISBLANK('D'[Date]), BLANK(), FORMAT('D'[Date], "yyyy-MM-dd")),
       "EntityRolled", [EntityRolled], "DateRolled", [DateRolled], {_result_columns(obs)})
       ORDER BY [EntityRolled], [EntityKey], [DateRolled], [DayKey]"""
    spec = {k: task[k] for k in ("schema", "measure_table", "relationships")}
    return {"protocol": 5, "task": dict(spec, id="cross-model-" + task["id"]),
            "case": {"tables": ledger["tables"]}, "formula": expression, "reference": task["reference"],
            "queries": {"dimension": {"matrix": [matrix], "scalar": []}}}


def coordinates(ledger):
    entities, days = ledger["entities"], ledger["dates"]
    return [(e, d) for e in entities for d in days] + [(e, None) for e in entities] + [(None, None)]


def score(task, ledger, formula, recording):
    if recording["input_sha256"] != input_hash(native_request(task, ledger, formula)):
        raise ValueError("Native request digest mismatch.")
    native = recording["result"]
    if native["engine"] != "Microsoft Power BI Desktop Tabular (msmdsrv)" or not native["version"]:
        raise ValueError("Missing native engine provenance.")
    matrix = native["axes"]["dimension"]["matrix"]
    if matrix["errors"] or len(matrix["rows"]) != 9:
        raise ValueError(f"Native matrix query failed or omitted coordinates: {matrix['errors']}")
    by_key = {(r["EntityKey"], r["DayKey"]): r for r in matrix["rows"]}
    keys = coordinates(ledger)
    if set(by_key) != set(keys):
        raise ValueError(f"Unexpected rollup inventory: {by_key.keys() ^ set(keys)}")
    oracle = core_tasks.oracle if task["id"] <= "05" else advanced_tasks.oracle
    states = []
    for entity, day in keys:
        r = by_key[entity, day]
        days = [day] if day else ledger["dates"]
        if (r["EntityRolled"] is not (entity is None) or r["DateRolled"] is not (day is None)
                or r["ScopeValue"] != (11 if day else 10 if entity else 0)
                or r["EntityCount"] != (1 if entity else 2) or r["DateMembers"] != ",".join(days)):
            raise ValueError(f"Native scope or members disagree at {(entity, day)}.")
        expected = oracle(task["id"], ledger, entity, days)
        if not equal(expected, r["ReferenceValue"]):
            raise ValueError(f"Python/native disagreement: {task['id']} {ledger['id']} {(entity, day)}: "
                             f"{expected} vs {r['ReferenceValue']}")
        val, err = r["CandidateValue"], r["CandidateError"]
        if type(err) is not bool or (val is not None and (type(val) not in (float, int) or not math.isfinite(val))):
            raise ValueError("Invalid candidate evidence.")
        states.append("error" if native["definition_error"] or err else "pass" if equal(expected, val) else "wrong")
    return states


def audit(tasks, records):
    if [t["id"] for t in tasks] != [f"{i:02d}" for i in range(1, 11)] or set(records) != {t["id"] for t in tasks}:
        raise ValueError("Invalid indicator inventory.")
    summary = {}
    for t in tasks:
        ledgers = t["ledgers"]
        if ([l["id"] for l in ledgers] != SPLITS or set(records[t["id"]]) != set(SPLITS)
                or len({input_hash(l["tables"]) for l in ledgers}) != 3):
            raise ValueError("Invalid split inventory.")
        wrong = {}
        for l in ledgers:
            states = score(t, l, t["control"], records[t["id"]][l["id"]])
            if "error" in states:
                raise ValueError(f"Control must execute: {t['id']}/{l['id']}")
            wrong[l["id"]] = [i for i, s in enumerate(states) if s == "wrong"]
        if not (wrong["holdout-a"] or wrong["holdout-b"]):
            raise ValueError(f"No hidden counterexample for task {t['id']}.")
        summary[t["id"]] = wrong
    return summary


def paired_result(states):
    """Classify one draft on both six-check screens and both independent nine-cell holdouts."""
    if (set(states) != set(SPLITS) or any(len(row) != 9 or not set(row) <= {"pass", "wrong", "error"}
                                         for row in states.values())):
        raise ValueError("Expected all 27 adjudicated cells.")
    executable = all("error" not in row for row in states.values())
    hidden_wrong = any("wrong" in states[key] for key in SPLITS[1:]) if executable else None
    return {"executable": executable, "hidden_wrong": hidden_wrong,
            **{arm: all(states["screen"][i] == "pass" for i in POLICY[arm])
               for arm in ("detail_screen", "mixed_screen")}}


def source_hashes():
    # Git autocrlf may change checkout line endings without changing source content.
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in FILES}


def build(tasks, records):
    from generate import settings
    wrong = audit(tasks, records)
    controls = {tid: paired_result({split: ["wrong" if i in hits else "pass" for i in range(9)]
                                    for split, hits in by_split.items()}) for tid, by_split in wrong.items()}
    payload = {"format": 1, "policy": POLICY, "source_sha256": source_hashes(), "system_prompt": SYSTEM,
            "model_profiles": settings(), "paired_controls": controls,
            "prompts": public_prompts(), "tasks": tasks, "records": records, "control_wrong_indices": wrong}
    return {**payload, "payload_sha256": input_hash(payload)}


def verified_inputs():
    archive = read_json(FREEZE)
    tasks = task_list()
    if archive != build(tasks, archive["records"]):
        raise ValueError("Freeze does not match sources, prompts, ledgers, controls or recorded adjudications.")
    return tasks, archive


def verify_committed():
    paths = [p.relative_to(ROOT).as_posix() for p in [*FILES, FREEZE]]
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()
    git("ls-files", "--error-unmatch", "--", *paths)
    if git("status", "--porcelain", "--", *paths):
        raise ValueError("Study materials must match the committed freeze.")
    return git("log", "-1", "--format=%H", "--", FREEZE.relative_to(ROOT).as_posix())


def capture(t, ledger, cache):
    req = native_request(t, ledger, t["control"])
    key = cache / (input_hash(req) + ".json")
    raw = read_json(key) if key.is_file() else run_engine(req)
    states = score(t, ledger, t["control"], raw)
    if "error" in states:
        raise ValueError(f"Control execution error: {raw['result']['definition_error']}")
    if not key.is_file():
        write_json(key, raw)
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("capture", "freeze", "replay"))
    parser.add_argument("--cache", type=Path, default=ROOT / "runs/cross-model-preflight")
    parser.add_argument("--task", action="append", help="Capture only the specified task(s)")
    parser.add_argument("--jobs", type=int, default=2, choices=(1, 2, 3))
    args = parser.parse_args()
    if args.action == "replay":
        tasks, archive = verified_inputs()
        for t in tasks:
            print(t["id"], t["name"], {k: len(v) for k, v in archive["control_wrong_indices"][t["id"]].items()})
        print("Verified 30 ledgers, 270 native/Python comparisons and 270 executable control values.")
        return
    tasks = task_list()
    if args.task and (args.action != "capture" or not set(args.task) <= {t["id"] for t in tasks}):
        parser.error("Only capture accepts a partial task inventory.")
    args.cache.mkdir(parents=True, exist_ok=True)
    records = {t["id"]: {} for t in tasks}
    with ThreadPoolExecutor(args.jobs) as pool:
        work = {pool.submit(capture, t, l, args.cache): (t["id"], l["id"])
                for t in tasks if not args.task or t["id"] in args.task for l in t["ledgers"]}
        failures = []
        for future in as_completed(work):
            tid, lid = work[future]
            try:
                records[tid][lid] = future.result()
                print(f"{tid}/{lid} verified", flush=True)
            except Exception as exc:
                failures.append(f"{tid}/{lid}: {exc}")
                print(failures[-1], file=sys.stderr, flush=True)
        if failures:
            raise SystemExit(f"{len(failures)} native preflight failure(s).")
    if args.action == "freeze":
        archive = build(tasks, records)
        if FREEZE.exists() and read_json(FREEZE) != archive:
            raise SystemExit("Different freeze already exists; create a separately reviewed study.")
        if not FREEZE.exists():
            temporary = FREEZE.with_suffix(".partial")
            write_json(temporary, archive)
            temporary.replace(FREEZE)
        verified_inputs()
        print("Freeze digest (canonical SHA-256):", input_hash(archive))


if __name__ == "__main__":
    main()
