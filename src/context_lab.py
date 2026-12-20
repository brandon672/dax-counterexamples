"""Project verified replay results into a portable, network-free context laboratory."""
import json
from pathlib import Path

from context_native import schema_contract
from context_reduce import size
from context_risk import prioritize
from daxlab import input_hash
from minimize_cases import study
from search_study import formulas
from search_metrics import SEEDS


def _ledgers(spec, case, result):
    """Use captured IDs for the measure table and active links for auxiliary rows."""
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    for side, cell in zip(sides, result["cells"], strict=True):
        tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
        choice = case[side]
        entities, dates = choice["entities"], choice["dates"]
        selected = {"E": entities, "D": dates}
        grids = []
        for name, rows in tables.items():
            if name in selected:
                continue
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
            "before": size(row["initial"]), "after": size(row["case"]), "checks": checks,
            "views": list(_ledgers(spec, row["case"], row["after"]))}


def _payload(data):
    tasks = {task["id"]: {"name": task["name"], "formulas": {}, "witnesses": []}
             for task in study.task_list()}
    contracts = {tid: schema_contract(tid) for tid in tasks}
    for entry in formulas():
        tid, expression = entry["task"], entry["expression"]
        signals = prioritize(contracts[tid], expression)
        tasks[tid]["formulas"][entry["label"]] = {
            "expression": expression, "risks": [signal for signal in signals if signal["score"]]}
    verification = data["verification"]
    for row in verification["minimal"]["results"]:
        tid = row["task"]
        formula = tasks[tid]["formulas"][row["label"]]
        tasks[tid]["witnesses"].append(_witness(row, formula, contracts[tid]))
    bounded = verification["bounded"]
    checks = [{key: value for key, value in row.items() if key != "case"} for row in bounded["results"]]
    return {"tasks": tasks, "quadrants": data["quadrants"], "seeds": len(SEEDS),
            "curves": data["report"]["summary"], "bounds": checks, "engine": bounded["engine"]}


def render(data):
    """Return one UTF-8 HTML document. No native engine or build step is needed."""
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    payload = json.dumps(_payload(data), ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    return template.replace("__LAB_DATA__", payload.replace("<", r"\u003c"))
