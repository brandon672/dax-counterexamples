"""Joint 1-minimal witnesses for full-schema context pairs and partitions.

The deletion domain contains non-dimension records and selected members.
Physical E and D stay intact. The two states of an edited line share one
identity, and an appended line has its own identity. Neither history nor
unselected facts disappear as a side effect of removing a filter member.
"""
from copy import deepcopy

from context_axioms import ADD, BOUNDS, COUNT, PAIRS, PEAK, UPPER, WEIGHTED
from context_native import validate_case
from context_search import evaluate_axiom, value_class
from ddmin import reduce_rows


_AXES = ("entities", "dates")
_DIMENSIONS = ("E", "D")


def _row_id(table, row):
    for key in ("LineID", "PaymentID", "SnapshotID"):
        if key in row:
            return f"{table} {key}={row[key]}"
    # Reports and TradingStatus have a composite key enforced by validate_case.
    period = "ReportDate" if "ReportDate" in row else "WindowName"
    return f"{table} {row['Store']} {row[period]}"


def _sides(case):
    return ("a", "b", "union") if "union" in case else ("left", "right")


def components(case):
    """Order by table and source row, then by first selection occurrence."""
    keys = []
    for state in ("tables", "right_tables"):
        for table, rows in sorted(case.get(state, {}).items()):
            if table not in _DIMENSIONS:
                keys.extend(_row_id(table, row) for row in rows)
    for axis in _AXES:
        keys.extend(f"{axis} {value}" for side in _sides(case) for value in case[side][axis])
    return list(dict.fromkeys(keys))


def size(case):
    """Count shared physical records and selected members only once."""
    keys = components(case)
    sizes = {axis: sum(key.startswith(axis + " ") for key in keys) for axis in _AXES}
    return {"rows": len(keys) - sum(sizes.values()), **sizes}


def restrict(case, keep):
    retained = set(keep)
    reduced = {"axiom": case["axiom"]}
    for state in ("tables", "right_tables"):
        if state in case:
            reduced[state] = {
                table: [row for row in rows if table in _DIMENSIONS or _row_id(table, row) in retained]
                for table, rows in case[state].items()
            }
    for side in _sides(case):
        reduced[side] = {axis: [v for v in case[side][axis] if f"{axis} {v}" in retained]
                         for axis in _AXES}
    return reduced


def _direction(cell):
    actual, expected = cell["actual"], cell["expected"]
    if None in (actual, expected):
        return f"{value_class(expected)}_to_{value_class(actual)}"
    return "under" if actual < expected else "over"


def failure_signature(result):
    """Identify the failed relation without consulting truth for a law violation."""
    state, name = result["state"], result["axiom"]
    if state not in ("metamorphic_violation", "oracle_only_discrepancy"):
        return None
    cells = result["cells"]
    if any(c["error"] for c in cells):
        return None
    signature = {"state": state, "axiom": name}
    if state == "oracle_only_discrepancy":
        return dict(signature, kind="coordinate_error",
                    directions=[_direction(c) if i in result["different"] else "correct"
                                for i, c in enumerate(cells)])
    values = [c["actual"] for c in cells]
    if None in values:
        return dict(signature, kind="blank", sides=[i for i, v in enumerate(values) if v is None])
    if name in PAIRS:
        return dict(signature, kind="increase" if values[1] > values[0] else "decrease")
    a, b, u = values
    if name == COUNT:
        if min(values) < 0:
            return dict(signature, kind="negative", sides=[i for i, v in enumerate(values) if v < 0])
        if any(int(v) != v for v in values):
            return dict(signature, kind="fractional", sides=[i for i, v in enumerate(values) if int(v) != v])
        return dict(signature, kind="below_partition" if u < max(a, b) else "above_sum")
    if name == BOUNDS:
        return dict(signature, kind="below_bound" if u < min(a, b) else "above_bound")
    if name == UPPER:
        return dict(signature, kind="above_sum")
    if name == WEIGHTED:
        x, y = result["weights"]
        target = (a * x + b * y) / (x + y)
    elif name in (ADD, PEAK):
        target = a + b if name == ADD else max(a, b)
    else:
        raise ValueError("Unknown partition law.")
    return dict(signature, kind="below" if u < target else "above")


def minimize_context(tid, expression, case, evaluate, *, calibrate=False):
    """Run ddmin with live or archived receipts, including every final deletion."""
    validate_case(tid, case)
    before = evaluate_axiom(tid, expression, case, evaluate, calibrate=calibrate)
    target = failure_signature(before)
    if target is None:
        raise ValueError("The initial context must exhibit a semantic violation.")
    initial = components(case)

    def trial(keep):
        reduced = restrict(case, keep)
        try:
            validate_case(tid, reduced)
        except ValueError as exc:
            return {"matches": False, "reason": "contract_precondition_lost", "detail": str(exc)}
        # Missing evidence, engine failures and oracle disagreement must abort.
        row = before if keep == initial else evaluate_axiom(
            tid, expression, reduced, evaluate, calibrate=calibrate)
        signature = failure_signature(row)
        if signature == target:
            reason = "preserved"
        elif row["state"] != target["state"]:
            reason = row["state"]
        else:
            reason = "changed_failure_signature"
        return {"matches": signature == target, "reason": reason, "result": row}

    trace = reduce_rows(initial, lambda batch: [trial(keep) for keep in batch])
    for field in ("elapsed_seconds", "batch_seconds"):
        del trace["metrics"][field]
    after = next(item["verdict"]["result"] for item in trace["evaluations"]
                 if item["remaining"] == trace["minimal"])
    return {"case": deepcopy(restrict(case, trace["minimal"])), "before": before,
            "after": after, "trace": trace, "signature": target}
