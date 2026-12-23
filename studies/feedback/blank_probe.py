"""Post-hoc task 02 mechanism check, outside the model feedback experiment."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from daxlab import read_json, run_engine
from experiment import SPLITS, assess, checked_generations, request_for
from feedback_report import TARGETED_ARM
from feedback_study import ARCHIVE, PARTITIONS, verified_inputs


RECORD = Path(__file__).with_name("blank-probe-record.json")
SOURCE = f"{TARGETED_ARM}-initial-qwen-coder-7b-02"
WRAPPED = "posthoc-task02-coalesce"


def inputs():
    tasks, plan = verified_inputs(ARCHIVE)
    candidates = checked_generations(read_json(ARCHIVE / "responses.json"), plan["jobs"])
    source = next(c for c in candidates if c["id"] == SOURCE)
    if not source["expression"] or source["task"] != "02":
        raise ValueError("Archived task 02 source formula is missing")
    wrapped = {"id": WRAPPED, "task": "02", "model": "Post hoc COALESCE edit",
               "expression": "COALESCE((" + source["expression"] + "), 0)"}
    formulas = [source, wrapped]
    task = next(t for t in tasks if t["id"] == "02")
    return request_for([task], formulas, set(SPLITS) | {"transfer"}), formulas


def compare(req, formulas, record):
    reports = {r["id"]: r["checks"] for r in assess(req, record, formulas)}
    prior = {(c["case"], c["scope"]): c for c in reports[SOURCE]}
    after = {(c["case"], c["scope"]): c for c in reports[WRAPPED]}
    if prior.keys() != after.keys():
        raise ValueError("Unpaired native cells")
    partitions = {"All": set(SPLITS) | {"transfer"}, "Development": PARTITIONS["development"],
                  "Original held-out": PARTITIONS["heldout"], "Transfer": PARTITIONS["transfer"]}
    result = {}
    for label, splits in partitions.items():
        counts = Counter()
        for key, old in prior.items():
            if old["split"] not in splits:
                continue
            new = after[key]
            counts["n"] += 1
            counts["original_pass"] += old["state"] == "pass"
            counts["wrapped_pass"] += new["state"] == "pass"
            counts["original_error"] += old["state"] == "error"
            counts["wrapped_error"] += new["state"] == "error"
            counts["corrected_blank"] += (old["state"] == "mismatch" and old["actual"] is None
                                          and old["expected"] == 0 and new["state"] == "pass")
            counts["regressions"] += old["state"] == "pass" and new["state"] != "pass"
        if not counts["n"]:
            raise ValueError(f"Missing cells for {label}")
        result[label] = dict(counts)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Rerun the original, wrapped and gold DAX on native Tabular")
    parser.add_argument("--save-record", type=Path, help="With --live, write verified native results to a new path")
    args = parser.parse_args(argv)
    if args.save_record and (not args.live or args.save_record.exists()):
        parser.error("--save-record requires --live and a new file path")
    req, formulas = inputs()
    try:
        record = run_engine(req) if args.live else read_json(RECORD)
        stats = compare(req, formulas, record)
        if args.save_record:
            with args.save_record.open("x", encoding="utf-8", newline="\n") as file:
                json.dump(record, file, ensure_ascii=False, indent=2, allow_nan=False)
                file.write("\n")
        print("Task 02 · Qwen revision after a task-specific hint. The post hoc check wraps the measure in COALESCE((expression), 0).")
        print("Split | Cells | Original passes | Edited passes | Original errors | Edited errors | "
              "BLANK discrepancies corrected | Regressions")
        for name, c in stats.items():
            print(f"{name} | {c['n']} | {c['original_pass']} | {c['wrapped_pass']} | {c['original_error']} | "
                  f"{c['wrapped_error']} | {c['corrected_blank']} | {c['regressions']}")
        print("The edit tests the zero rule after observing the discrepancies. "
              "The model keeps its original score. Other tasks may require BLANK.")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Blank probe failed: {error}\n")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    main()
