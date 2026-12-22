"""Compare DAX measures with independent business calculations."""

import argparse
import hashlib
import json
import math
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from lab_paths import ENGINE, ROOT
from cases import TASKS, build_request, find_witnesses, probe_axis, reference
from report import render_report


RECORDING = ROOT / "studies" / "prototype" / "recordings" / "verified.json"
VERSION = "0.1.0"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def input_hash(request):
    encoded = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def demo_request():
    request = build_request()
    sample = read_json(ROOT / "examples" / "codex-generation.json")
    response = json.loads(sample["raw_response"])
    for task in TASKS:
        request["formulas"].append({"id": f"{task}-codex", "kind": "candidate",
            "task": task, "expression": response[task], "source": sample["provenance"]})
    return request


def run_engine(request):
    shell = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
    if os.name != "nt" or not shell:
        raise ValueError("Live calculation requires Windows, PowerShell and a local Power BI Desktop installation. Use 'demo' for recorded runs.")
    with tempfile.TemporaryDirectory(prefix="daxlab-") as directory:
        input_path = Path(directory) / "request.json"
        result_path = Path(directory) / "results.json"
        write_json(input_path, request)
        subprocess.run([
            shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(ENGINE), "-RequestPath", str(input_path),
            "-ResultPath", str(result_path),
        ], check=True)
        result = read_json(result_path)
    return {
        "input_sha256": input_hash(request),
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "result": result,
    }


def index_results(request, recording):
    if recording["input_sha256"] != input_hash(request):
        raise ValueError("Inputs differ from the engine recording; record a fresh run.")
    expected_keys = {
        (case["id"], formula["id"], scope["id"])
        for case in request["cases"] for formula in request["formulas"]
        if formula["task"] == case["task"] for scope in case["scopes"]
    }
    values = {}
    for cell in recording["result"]["cells"]:
        key = (cell["case"], cell["formula"], cell["scope"])
        if key in values:
            raise ValueError(f"Duplicate result: {key}")
        value = cell["value"]
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ValueError(f"Expected a finite number or DAX BLANK at {key}")
        values[key] = value
    if values.keys() != expected_keys:
        raise ValueError(f"Unexpected or missing engine cells: {values.keys() ^ expected_keys}")
    return values


def build_witness(failed, cells, scenarios, base):
    # Every generated variant differs from its baseline by a single business edit.
    # Prefer the failure requiring the fewest active edits and filters.
    edit_count = {"baseline": 0, "scope_only": 1, "data_only": 1, "joint": 2}
    chosen = min(failed, key=lambda w: (edit_count[w["axis"]], w["case_id"], w["scope_id"]))
    by_key = {(c["case_id"], c["scope_id"]): c for c in cells}
    failure = by_key[(chosen["case_id"], chosen["scope_id"])]
    before = by_key[(base["id"], failure["scope_id"])]
    no_filter = by_key[(failure["case_id"], "total")]
    checks = []
    if not failure["baseline"]:
        checks.append({"action": "Restore the baseline rows and keep the filter", "expected": before["expected"], "actual": before["actual"]})
    if not failure["default_scope"]:
        checks.append({"action": "Keep the rows and clear the filter", "expected": no_filter["expected"], "actual": no_filter["actual"]})
    return {
        **failure,
        "base_expected": before["expected"], "base_actual": before["actual"],
        "rows_before": base["rows"], "rows_after": scenarios[failure["case_id"]]["rows"],
        "minimal": bool(checks) and all(c["expected"] == c["actual"] for c in checks),
        "requires_both": chosen["requires_both"],
        "removal_checks": checks,
    }


def evaluate(request, recording, mode):
    values = index_results(request, recording)
    scenarios = {case["id"]: case for case in request["cases"]}
    evaluations = []
    for formula in request["formulas"]:
        task = formula["task"]
        base = scenarios[task + "-base"]
        cells = []
        for case in scenarios.values():
            if case["task"] != task:
                continue
            for scope in case["scopes"]:
                cells.append({
                    "case_id": case["id"], "change": case["change"], "scope_id": scope["id"],
                    "baseline": case["id"] == base["id"], "default_scope": scope["id"] == "total",
                    "axis": probe_axis(case, scope),
                    "expected": reference(task, case["rows"], scope),
                    "actual": values[(case["id"], formula["id"], scope["id"])],
                })
        observed = {(c["case_id"], c["scope_id"]): c["actual"] for c in cells}
        failed = find_witnesses(request, formula["id"], observed)
        evaluations.append({
            "task": task, "formula_id": formula["id"], "kind": formula["kind"],
            "expression": formula["expression"], "source": formula.get("source", ""),
            "cells": cells, "witness": build_witness(failed, cells, scenarios, base) if failed else None,
        })
    metadata = recording["result"]
    return {
        "version": VERSION, "engine": metadata["engine"], "engine_version": metadata["version"],
        "recorded_utc": recording["recorded_utc"], "mode": mode,
        "input_sha256": recording["input_sha256"], "tasks": {
            key: {"title": TASKS[key]["title"], "contract": TASKS[key]["contract"]}
            for key in dict.fromkeys(f["task"] for f in request["formulas"])
        }, "evaluations": evaluations,
    }


def check_controls(report):
    controls = [item for item in report["evaluations"] if item["kind"] != "candidate"]
    for item in controls:
        if bool(item["witness"]) != (item["kind"] == "mutant"):
            raise ValueError(f"Calibration failed: {item['formula_id']}")
    if Counter(x["kind"] for x in controls) != {"correct": 2, "equivalent": 2, "mutant": 2}:
        raise ValueError("Expected one correct, one equivalent and one erroneous control for each task")


def publish_run(out, report, recording):
    # Publish a complete run together; a previous experiment remains independently replayable.
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        raise ValueError(f"Output directory already exists. Choose a new --out: {out}")
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".daxlab-") as temp:
        stage = Path(temp) / "run"
        stage.mkdir()
        (stage / "report.html").write_text(render_report(report), encoding="utf-8")
        write_json(stage / "evaluation.json", report)
        write_json(stage / "engine-record.json", recording)
        stage.rename(out)
    print(f"Report: {out.resolve() / 'report.html'}")
    for item in report["evaluations"]:
        bad = sum(c["expected"] != c["actual"] for c in item["cells"])
        print(f"{item['formula_id']}: {len(item['cells'])} cells, {bad} differences")


def task_prompt(task):
    schema = {
        "customers": "Sales[OrderID] is unique. Store and CustomerID are text. Customer identifiers are shared across stores.",
        "receipts": "Payments(PaymentID, OrderDate, ReceiptDate, Amount); Calendar[Date] is a contiguous daily calendar. Both relationships are one-to-many, from Calendar to Payments. Calendar[Date] -> Payments[OrderDate] is active; Calendar[Date] -> Payments[ReceiptDate] is inactive. Amount is an integer in a single currency.",
    }
    return f"{TASKS[task]['contract']}\n\n{schema[task]}\n\nReturn a single DAX expression for the right-hand side of a measure assignment."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="Recheck recorded controls and write the offline report")
    controls = commands.add_parser("verify", help="Run six calibration formulas and two saved model outputs on a local engine")
    candidate = commands.add_parser("check", help="Run a supplied measure expression on one task")
    prompt = commands.add_parser("prompt", help="Export a task without fixtures or reference formulas")
    for command in (demo, controls, candidate):
        command.add_argument("--out", type=Path, help="New run directory; defaults to a timestamp under runs/")
    for command in (candidate, prompt):
        command.add_argument("--task", choices=tuple(TASKS), required=True)
    candidate.add_argument("--formula", type=Path, required=True)
    candidate.add_argument("--source", default="User-supplied measure, source unspecified", help="User-supplied provenance label")
    prompt.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.command == "prompt":
        content = task_prompt(args.task)
        if args.out:
            args.out.write_text(content + "\n", encoding="utf-8")
        else:
            print(content)
        return 0

    request = build_request() if args.command == "check" else demo_request()
    if args.command == "check":
        expression = args.formula.read_text(encoding="utf-8-sig").strip()
        if not expression:
            raise ValueError("The measure expression is empty")
        request = {**request, "cases": [c for c in request["cases"] if c["task"] == args.task],
                   "formulas": [{"id": "candidate", "task": args.task, "kind": "candidate",
                                 "expression": expression, "source": args.source}]}
    output = args.out or Path("runs") / f"{args.command}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}"
    if output.exists():
        raise ValueError(f"Output directory already exists. Choose a new --out: {output}")
    recording = read_json(RECORDING) if args.command == "demo" else run_engine(request)
    report = evaluate(request, recording, "replay" if args.command == "demo" else "live")
    if args.command != "check":
        check_controls(report)
    publish_run(output, report, recording)
    return int(args.command == "check" and report["evaluations"][0]["witness"] is not None)


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(2)
