"""Prepare the ledgers, filter selections and certificates for the offline lab."""
import json
from pathlib import Path

from context_axioms import (ADD, BOUNDS, COUNT, CUTOFF, DUPLICATE, IDLE, IRRELEVANT,
                            PEAK, SPLIT, UPPER, WEIGHTED)
from context_native import schema_contract
from context_policy import priors
from context_reduce import size
from context_risk import AXIS_FAMILIES, prioritize
from daxlab import input_hash
from minimize_cases import study
from search_study import formulas
from search_metrics import SEEDS


def _ledgers(spec, case, result):
    """Only the measure table has recorded row IDs, so auxiliary highlights follow active links."""
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    for side, cell in zip(sides, result["cells"], strict=True):
        tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
        choice = case[side]
        entities, dates = choice["entities"], choice["dates"]
        selected = {"E": entities, "D": dates}
        grids = []
        # Sorting auxiliary tables first gives identical HTML for the replay
        # and the archive, whose JSON keys are stored in alphabetical order.
        for name in sorted(tables, key=lambda t: (t == spec["measure_table"], t)):
            if name in selected:
                continue
            rows = tables[name]
            columns = list(spec["schema"][name])
            primary = name == spec["measure_table"]
            if primary:
                key, = [c for c in columns if c in ("SnapshotID", "PaymentID", "LineID")]
                visible = [r[key] in cell["visible_rows"] for r in rows]
            else:
                links = [r for r in spec["relationships"] if r["fromTable"] == name and r["active"]]
                visible = [all(row[r["fromColumn"]] in selected[r["toTable"]] for r in links)
                           for row in rows]
            grids.append({"name": name, "primary": primary, "columns": columns,
                          "visible": visible, "rows": [[row[c] for c in columns] for row in rows]})
        yield {"side": side, **choice, **cell, "grids": grids}


def _value(n):
    return "BLANK" if n is None else f"{n:.12g}"


def _explain(result, case):
    """A violated law identifies conflicting values but cannot assign blame to a cell."""
    law = result["axiom"]
    values = [cell["actual"] for cell in result["cells"]]
    labels = ("Left", "Right") if len(values) == 2 else ("Part A", "Part B", "Union")
    if result["state"] == "oracle_only_discrepancy":
        mismatches = [f'{labels[i]} returned {_value(values[i])} instead of '
                      f'{_value(result["cells"][i]["expected"])}.' for i in result["different"]]
        return "The law holds. Only the reference reveals the error. " + " ".join(mismatches)
    if len(values) == 2:
        changes = {IDLE: "Adding an idle filter member", CUTOFF: "Preserving the cutoff",
                   DUPLICATE: "Repeating an already counted buyer",
                   SPLIT: "Splitting one transaction without changing store, date or amount",
                   IRRELEVANT: "Adding a record excluded by the contract"}
        change = changes[law]
        if law == IRRELEVANT and case["right_tables"].get("Sales"):
            extra = case["right_tables"]["Sales"][-1]
            if extra.get("Status") == "Void":
                change = "Adding a voided sale"
            elif "CustomerID" in extra and extra["CustomerID"] is None:
                change = "Adding a sale with a blank customer ID"
        return (f"{change} should preserve the answer. The result changed from "
                f"{_value(values[0])} to {_value(values[1])}.")
    if None in values:
        missing = ", ".join(label for label, v in zip(labels, values) if v is None)
        rule = ("An empty count must be zero." if law == COUNT else
                "This partition requires three numeric outputs.")
        return f"{rule} BLANK appeared in {missing}."
    a, b, u = values
    if law == BOUNDS:
        return (f"The union {_value(u)} is outside the interval "
                f"[{_value(min(a, b))}, {_value(max(a, b))}] set by the two parts.")
    if law == WEIGHTED:
        x, y = result["weights"]
        target = (a * x + b * y) / (x + y)
        return (f"With weights {_value(x)} and {_value(y)}, the weighted mean of the parts is "
                f"{_value(target)}. The union returned {_value(u)}.")
    if law == COUNT:
        invalid = [f"{label} returned {_value(v)}." for label, v in zip(labels, values)
                   if v < 0 or int(v) != v]
        if invalid:
            return "Every count must be a nonnegative integer. " + " ".join(invalid)
        return (f"The union must be a nonnegative integer between {_value(max(a, b))} and "
                f"{_value(a + b)}. It returned {_value(u)}.")
    if law == UPPER:
        return f"The combined peak {_value(u)} exceeds the sum of the two peaks, {_value(a + b)}."
    target = {ADD: a + b, PEAK: max(a, b)}[law]
    return f"The parts imply a union of {_value(target)}. The measure returned {_value(u)}."


def _witness(row, formula, spec):
    if input_hash(formula["expression"]) != row["formula_sha256"]:
        raise ValueError("Witness formula does not match the frozen DAX expression.")
    trace, checks = row["trace"], []
    for entry in trace["certificate"]:
        verdict = trace["evaluations"][entry["evaluation"]]["verdict"]
        if entry["matches"] or verdict["matches"]:
            raise ValueError("The witness still admits a single deletion.")
        checks.append({"removed": entry["removed"], "reason": verdict["reason"],
                       "detail": verdict.get("detail"),
                       "outputs": [c["actual"] for c in verdict.get("result", {}).get("cells", [])]})
    return {"source": row["source"], "label": row["label"], "group": row["group"],
            "signature": row["signature"], "weights": row["after"]["weights"],
            "explanation": _explain(row["after"], row["case"]),
            "before": size(row["initial"]), "after": size(row["case"]), "checks": checks,
            "views": list(_ledgers(spec, row["case"], row["after"]))}


def _walkthrough(row):
    """Show accepted reductions only. Other successful candidates may be siblings."""
    trace = row["trace"]
    path = []
    for step in trace["rounds"]:
        if step["accepted"] is None:
            continue
        trial = trace["evaluations"][step["accepted"]]
        cells = trial["verdict"]["result"]["cells"]
        kept = [r["LineID"] for r in row["initial"]["tables"]["Sales"]
                if f"Sales LineID={r['LineID']}" in trial["remaining"]]
        if (not trial["verdict"]["matches"] or len(cells) != 2
                or cells[0]["visible_rows"] != cells[1]["visible_rows"]):
            raise ValueError("The guided idle-store replay lost its matched filter pair.")
        path.append({"id": trial["id"], "rows": kept, "visible": cells[0]["visible_rows"],
                     "outputs": [c["actual"] for c in cells]})
    return {"rows": row["initial"]["tables"]["Sales"], "path": path}


def _payload(data):
    tasks = {task["id"]: {"name": task["name"], "formulas": {}, "witnesses": []}
             for task in study.task_list()}
    contracts = {tid: schema_contract(tid) for tid in tasks}
    for entry in formulas():
        tid, expression = entry["task"], entry["expression"]
        signals = prioritize(contracts[tid], expression, AXIS_FAMILIES)
        tasks[tid]["formulas"][entry["label"]] = {
            "expression": expression, "risks": [signal for signal in signals if signal["score"]],
            "priors": priors(contracts[tid], expression)}
    verification = data["verification"]
    for row in verification["minimal"]["results"]:
        tid = row["task"]
        formula = tasks[tid]["formulas"][row["label"]]
        witness = _witness(row, formula, contracts[tid])
        if tid == "07" and row["label"] == "GPT-4.1 mini" and row["source"] == "pool":
            witness["walkthrough"] = _walkthrough(row)
        tasks[tid]["witnesses"].append(witness)
    bounded = verification["bounded"]
    checks = [{key: value for key, value in row.items() if key != "case"} for row in bounded["results"]]
    return {"tasks": tasks, "quadrants": data["quadrants"], "seeds": len(SEEDS),
            "curves": data["report"]["summary"], "bounds": checks, "engine": bounded["engine"]}


def render(data):
    """Embed the replay in a single HTML document that also works offline."""
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    payload = json.dumps(_payload(data), ensure_ascii=True, allow_nan=False,
                         sort_keys=True, separators=(",", ":"))
    return template.replace("__LAB_DATA__", payload.replace("<", r"\u003c"))
