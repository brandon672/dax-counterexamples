"""Exploratory post-hoc analysis of v3.1.0. No engine, scheduler or model calls."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

import context_evidence as evidence
import search_study
from pointwise import AllWindows, Contract, MatchedPeriods, SelectedRows, check
import rescore


# The bindings encode statements from the original questions. The same
# eligibility check applies to every draft, control and reference of a task.
NUMBER = Contract(required_numeric=True)
COUNT = Contract(required_numeric=True, non_negative_integer=True)
TRADING = Contract(blank_on_empty=SelectedRows("Sales", "Entity", "SaleDate"))
SIX = {"02": NUMBER, "03": NUMBER, "04": TRADING, "05": TRADING, "07": NUMBER, "09": NUMBER}
RULES = {
    "01": Contract(blank_on_empty=SelectedRows("Snapshots", "Entity", "SnapshotDate")),
    "02": NUMBER, "03": COUNT, "04": TRADING, "05": TRADING,
    "06": Contract(blank_on_empty=SelectedRows("Sales", "Store", "SaleDate")),
    "07": COUNT,
    "08": Contract(blank_on_empty=MatchedPeriods(
        "Reports", "Store", "ReportDate", "Complete", "D", "Date", "PriorDate")),
    "09": COUNT,
    "10": Contract(blank_on_empty=AllWindows(
        "TradingStatus", "Store", "WindowName", "OpenFull", ("Prior", "Current"))),
}
PANELS = ("wrong", "control", "exact", "reference")
SNAPSHOT = "646de4d4aef07239194df671a85639fb7e45286e1df1022c08ca02b72a6b360b"


def decisions(contract, case, cells):
    """Project only the selection, its own physical ledger, scalar and error flag."""
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    results = []
    for side, cell in zip(sides, cells, strict=True):
        source = "right_tables" if side == "right" and "right_tables" in case else "tables"
        results.append(check(contract, case[source], case[side], cell["actual"], error=cell["error"]))
    return tuple(results)


def pointwise_pass(pools, records):
    # Complete both contract profiles before differential calibration or cohort assignment.
    full, simple = [], []
    for f in records:
        tid = f["task"]
        pairs = list(zip(pools[tid], f["rows"], strict=True))
        for profile, output in ((RULES, full), (SIX, simple)):
            output.append([decisions(profile[tid], case, row["cells"]) for (_, case), row in pairs]
                          if tid in profile else [()] * len(pairs))
    return full, simple


def alarms(decisions_for_case, row):
    if row["metamorphic"] == "runtime_error":
        return {"runtime"}
    hits = set()
    if any(d.violations for d in decisions_for_case):
        hits.add("A")
    if row["metamorphic"] == "metamorphic_violation":
        hits.add("B")
    if hits:
        hits.add("C")
    if row["different"]:
        hits.add("D")
    return hits


def summarize_formula(f, full, simple, cases, panel):
    counts = Counter()
    for checks, basic, (_, hits) in zip(full, simple, cases, strict=True):
        if "runtime" in hits:
            counts["runtime"] += 1
            continue
        counts.update(hits)
        counts["six"] += any(d.violations for d in basic)
        counts["both"] += "A" in hits and "B" in hits
        counts["D_only"] += "D" in hits and "C" not in hits
        counts["C_only"] += "C" in hits and "D" not in hits
        for d in checks:
            counts["cells"] += 1
            counts["checked"] += bool(d.checked)
            counts.update(d.violations)
    return dict(panel=panel, task=f["task"], setting=f["label"], probes=len(cases),
                **{k: counts[k] for k in ("cells", "checked", "required_numeric", "blank_on_empty",
                                         "non_negative_integer", "numeric_range")},
                six=counts["six"] if f["task"] in SIX else None,
                **{k: counts[k] for k in ("A", "B", "C", "D", "both", "D_only", "C_only", "runtime")})


def score(pools, records, traces):
    full, simple = pointwise_pass(pools, records)
    search_study.calibrate(pools, records)
    groups = search_study.frozen_status()
    panels = {panel: [] for panel in PANELS}
    outcomes, inventory = {}, []
    for f, checks, basic in zip(records, full, simple, strict=True):
        key = f["group"], f["task"], f["label"]
        panel = f["group"]
        if panel == "draft":
            panel = "exact" if groups[f["digest"]] else "wrong"
        if key in outcomes:
            raise ValueError("Duplicate formula.")
        panels[panel].append(key)
        outcomes[key] = [(len(row["requests"]), alarms(ds, row))
                         for ds, row in zip(checks, f["rows"], strict=True)]
        inventory.append(summarize_formula(f, checks, basic, outcomes[key], panel))
    grid = rescore.fixed_grid(traces, outcomes)
    curves, sensitivity, contributions = [], [], []
    for unit in rescore.UNITS:
        for mode in rescore.ENDPOINTS:
            for panel, keys in panels.items():
                for policy in rescore.STRATEGIES:
                    curves.append(dict(panel=panel, unit=unit, detector=mode, policy=policy,
                                       **rescore.performance(grid, keys, mode, unit, policy, curve=True)))
            wrong = panels["wrong"]
            sensitivity.extend(rescore.by_subset(grid, wrong, wrong + panels["exact"], unit, mode))
            contributions.extend(rescore.contributions(grid, wrong, unit, mode))
    return dict(inventory=inventory, curves=curves, sensitivity=sensitivity, contributions=contributions)


def analyze():
    if evidence.DIGEST != SNAPSHOT:
        raise ValueError("This analysis targets the original v3.1.0 evidence.")
    members = evidence._read(evidence.BUNDLE)
    native = json.loads(members["native/search.json"])
    pools, records, engine = search_study.reconstruct(native)
    orders = members["derived/trajectories.json"]
    traces = json.loads(orders)
    result = score(pools, records, traces)
    print("Exploratory / post-hoc. Frozen pool", native["seed"], "requests", engine["evaluations"])
    print(len(traces), "fixed traversals. Archived trajectory SHA-256", sha256(orders).hexdigest())
    return result


def serialize(rows):
    # Explicit line endings and precision make the checked artifacts portable.
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: format(v, ".12g") if isinstance(v, float) else v for k, v in row.items()})
    return stream.getvalue().encode("utf-8")


def budget_table(curves, unit):
    budgets = rescore.BUDGETS
    columns = ["Test", "Order", *map(str, budgets), "Mean", "Median", "Area", "Full area"]
    body = [columns, ["---", "---"] + ["---:"] * (len(columns) - 2)]
    for row in curves:
        if row["panel"] == "wrong" and row["unit"] == unit:
            counts = [format(row[f"k{k}"], ".2f") for k in budgets]
            costs = []
            for key in ("mean", "median", "area", "full_area"):
                spec = ".4f" if key.endswith("area") else ".2f"
                costs.append("n/a" if row[key] is None else format(row[key], spec))
            body.append([row["detector"], row["policy"], *counts, *costs])
    return "\n".join("| " + " | ".join(line) + " |" for line in body)


def artifacts(result):
    return {f"posthoc-{name}.csv": serialize(rows) for name, rows in result.items()}


def check_tables(result):
    prose = (HERE / "README.md").read_text("utf-8")
    for unit in rescore.UNITS:
        if budget_table(result["curves"], unit) not in prose:
            raise ValueError(f"The {unit} table does not match the post-hoc replay.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="compare the four post-hoc CSVs (default)")
    group.add_argument("--write", action="store_true", help="refresh only the four study CSVs")
    args = parser.parse_args()
    results = analyze()
    for name, data in artifacts(results).items():
        path = HERE / name
        if args.write:
            path.write_bytes(data)
        if path.read_bytes() != data:
            raise SystemExit(f"Reproduction mismatch: {name}")
    check_tables(results)
    print("Verified all four post-hoc exports. Fixed order, no policy updates.")
    for row in results["curves"]:
        if row["panel"] == "wrong":
            print(row["unit"], row["detector"], row["policy"], row["reachable"], row["mean"])


if __name__ == "__main__":
    main()
