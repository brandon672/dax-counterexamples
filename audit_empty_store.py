"""Rescore the frozen study with an alternate display rule for task 01 only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from experiment import ARTIFACTS, replay, split_state
from study import VERSION as STUDY_VERSION


PARTITIONS = ("development", "heldout", "all")
ARM_NAMES = {"initial": "Initial responses", "ordinary": "Ordinary numerical feedback",
             "random": "Random counterexample", "compact": "Compact counterexample",
             "compiler": "Execution or format diagnostic"}
STATE_NAMES = {"pass": "Pass", "mismatch": "Value mismatch", "error": "Execution or format error",
               "unobserved": "Unobserved"}


def context_inventory(task):
    """Count transactions from each ledger independently of expected and observed counts."""
    if task["id"] != "01":
        raise ValueError("The alternate rule is specified only for task 01")
    inventory = {}
    for case in task["cases"]:
        rows = case["tables"]["Sales"]
        for scope in case["scopes"]:
            filters = scope["filters"]
            if any((f["table"], f["column"]) != ("Sales", "Store") for f in filters):
                raise ValueError("Unsupported filter in the task 01 public contract")
            count = sum(all(row["Store"] in f["values"] for f in filters) for row in rows)
            inventory[case["id"], scope["id"]] = {"transactions": count, "filters": filters}
    return inventory


def alternate_state(task_id, cell, transaction_count):
    """An error has no observed scalar, even when its serialized actual value is null."""
    qualifies = (task_id == "01" and cell["state"] == "mismatch" and cell["expected"] == 0
                 and cell["actual"] is None and transaction_count == 0)
    return "pass" if qualifies else cell["state"]


def partition_states(checks):
    return {"development": split_state([c for c in checks if c["split"] != "heldout"]),
            "heldout": split_state([c for c in checks if c["split"] == "heldout"]),
            "all": split_state(checks)}


def count_formulas(items):
    return {"n": len(items), **{
        partition: {policy: sum(row[policy][partition] == "pass" for row in items)
                    for policy in ("strict", "alternate")}
        for partition in PARTITIONS}}


def audit(artifacts=ARTIFACTS):
    tasks, drafts, _, repairs, results, development, final = replay(artifacts)
    metadata = {g["id"]: g for g in drafts + repairs}
    contexts = context_inventory(next(t for t in tasks if t["id"] == "01"))
    transitions, changes = [], []
    for formula in results:
        checks = formula["checks"]
        strict = partition_states(checks)
        alternate = strict
        if formula["task"] == "01":
            rescored = []
            for cell in checks:
                ctx = contexts[cell["case"], cell["scope"]]
                state = alternate_state("01", cell, ctx["transactions"])
                rescored.append({**cell, "state": state})
                if state != cell["state"]:
                    changes.append({"formula_id": formula["id"], **cell, **ctx, "alternate_state": state})
            alternate = partition_states(rescored)
        gen = metadata[formula["id"]]
        transitions.append({"id": gen["id"], "model": gen["model"], "task": gen["task"],
                            "arm": gen.get("arm", "initial"), "parent": gen.get("parent"),
                            "strict": strict, "alternate": alternate})

    focused = [r for r in transitions if r["task"] == "01"]
    # Repair generation is frozen. Under the alternate rule some parents need no feedback.
    now_pass = {r["id"] for r in focused if r["arm"] == "initial"
                and r["strict"]["development"] != "pass" and r["alternate"]["development"] == "pass"}
    return {
        "audit_schema_version": 1, "study_version": STUDY_VERSION,
        "development_input_sha256": development["input_sha256"], "final_input_sha256": final["input_sha256"],
        "whole_study": {
            "initial": count_formulas([r for r in transitions if r["arm"] == "initial"]),
            "repairs": count_formulas([r for r in transitions if r["arm"] != "initial"])},
        "task01_by_arm": {arm: count_formulas([r for r in focused if r["arm"] == arm]) for arm in ARM_NAMES},
        "task01_formulas": focused,
        "changed_cells": changes,
        "changed_cells_by_split": dict(Counter(row["split"] for row in changes)),
        "repairs_with_already_passing_parent": [r["id"] for r in focused if r["parent"] in now_pass],
    }


def markdown(data):
    def counts_line(label, counts):
        cells = [f"{counts[k]['strict']} → {counts[k]['alternate']}" for k in PARTITIONS]
        return "| " + " | ".join([label, str(counts["n"]), *cells]) + " |"

    lines = [
        "# What changes if an empty store may return BLANK?", "",
        f"Benchmark v{data['study_version']} · Audit format {data['audit_schema_version']}", "",
        "Task 01 asks how many distinct customers bought something. It leaves open what a report should "
        "display when the store has no transactions. The frozen reference expects zero. This audit also "
        "accepts BLANK when the filter selects no sales rows and the reference returns zero. It verifies "
        "the row count against the sales ledger and applies the same engine observations under both rules. "
        "An execution error still fails.", "",
        "Each arrow compares the number of formulas passing under the frozen and alternative rules. "
        "A formula must pass every cell in the column's partition. Development includes the base, "
        "development and probe ledgers.", "",
        "| Responses | Formulas | Passed development | Passed held-out | Passed all cells |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for stage, title in (("initial", "Initial responses, all tasks"), ("repairs", "Archived revisions, all tasks")):
        lines.append(counts_line(title, data["whole_study"][stage]))
    for arm, counts in data["task01_by_arm"].items():
        lines.append(counts_line("Task 01 · " + ARM_NAMES[arm], counts))

    lines += ["", "## Results for each task 01 formula", "",
              "| Formula | Development | Held-out | All cells |", "| --- | --- | --- | --- |"]
    for row in data["task01_formulas"]:
        cells = []
        for key in PARTITIONS:
            old = STATE_NAMES[row["strict"][key]]
            new = STATE_NAMES[row["alternate"][key]]
            cells.append(old if old == new else f"{old} → {new}")
        lines.append("| " + " | ".join([f"`{row['id']}`", *cells]) + " |")

    changes = data["changed_cells"]
    development = sum(c["split"] != "heldout" for c in changes)
    distinct = len({(c["case"], c["scope"]) for c in changes})
    lines += [
        "", f"The verdict changed in {len(changes)} formula–ledger–filter combinations "
        f"({development} in development and {len(changes) - development} held out). "
        f"These changes cover {distinct} distinct ledger–filter combinations. The cell-level audit gives "
        "each transaction count, observed value and verdict. [Cell-level audit](audit.json)", "",
        "## Why the revision count changes", "",
        "Only drafts that failed development under the frozen rule received feedback. Under the alternative rule, "
        f"{len(data['repairs_with_already_passing_parent'])} archived revision calls would have been skipped because "
        "their initial response already passed. The table gives the scores those existing revisions would receive. "
        "Estimating the effect of feedback under a different eligibility rule would require new model calls.", "",
    ]
    return "\n".join(lines)


def write_report(out, data):
    # Render both files before reserving the new directory. A second caller cannot
    # claim the same directory, even if both finish their replay at the same time.
    files = {"audit.json": json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
             "audit.md": markdown(data)}
    out.mkdir(parents=True, exist_ok=False)
    created = []
    try:
        for name, body in files.items():
            path = out / name
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                created.append(path)
                handle.write(body)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        if not any(out.iterdir()):
            out.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="A new directory for audit.json and audit.md")
    parser.add_argument("--artifacts", default=ARTIFACTS, type=Path, help="Frozen study recordings")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists. Choose a new directory.")
    try:
        write_report(args.out, audit(args.artifacts))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"Audit failed: {error}\n")
    print(args.out / "audit.md")


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    main()
