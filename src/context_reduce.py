"""Reduce ledger rows and filter selections together across pairs and partitions.

Clearing a slicer can expose purchases outside the current selection, so
dropping a selected member leaves the dimension and its history intact.
An edited line shares its key across views, while an appended line can
be removed separately.
"""
from copy import deepcopy

from context_axioms import ADD, BOUNDS, COUNT, PAIRS, PEAK, UPPER, WEIGHTED
from context_native import validate_case
from context_search import evaluate_axiom, value_class
from ddmin import reduce_rows


_AXES = ("entities", "dates")
_DIMENSIONS = ("E", "D")


def _row_id(table, row, keys=None):
    if keys is not None:
        return f"row {table} [{keys[table]}]={row[keys[table]]}"
    for key in ("LineID", "PaymentID", "SnapshotID"):
        if key in row:
            return f"{table} {key}={row[key]}"
    # Reports and TradingStatus have a composite key enforced by validate_case.
    period = "ReportDate" if "ReportDate" in row else "WindowName"
    return f"{table} {row['Store']} {row[period]}"


def _sides(case):
    return ("a", "b", "union") if "union" in case else ("left", "right")


def components(case, *, row_keys=None):
    """Order by table and source row, then by first selection occurrence."""
    keys = []
    for state in ("tables", "right_tables"):
        for table, rows in sorted(case.get(state, {}).items()):
            if (table not in _DIMENSIONS if row_keys is None else table in row_keys):
                keys.extend(_row_id(table, row, row_keys) for row in rows)
    for axis in _AXES:
        keys.extend(f"{axis} {value}" for side in _sides(case) for value in case[side][axis])
    return list(dict.fromkeys(keys))


def size(case):
    """Count shared physical records and selected members only once."""
    keys = components(case)
    sizes = {axis: sum(key.startswith(axis + " ") for key in keys) for axis in _AXES}
    return {"rows": len(keys) - sum(sizes.values()), **sizes}


def restrict(case, keep, *, row_keys=None):
    retained = set(keep)
    facts = set(row_keys) if row_keys is not None else set(case["tables"]) - set(_DIMENSIONS)
    reduced = {"axiom": case["axiom"]}
    for state in ("tables", "right_tables"):
        if state in case:
            reduced[state] = {
                table: [row for row in rows if table not in facts or _row_id(table, row, row_keys) in retained]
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
    """Distinguish, for example, a BLANK part from a union below its lower bound."""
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
    return minimize(case, lambda item: validate_case(tid, item),
                    lambda item: evaluate_axiom(tid, expression, item, evaluate, calibrate=calibrate))


def minimize(case, validate, observe, *, row_keys=None):
    """Keep a deletion when the reduced case still exhibits the original failure subtype."""
    validate(case)
    before = observe(case)
    target = failure_signature(before)
    if target is None:
        raise ValueError("The initial context must exhibit a semantic violation.")
    initial = components(case, row_keys=row_keys)

    def trial(keep):
        reduced = restrict(case, keep, row_keys=row_keys)
        try:
            validate(reduced)
        except ValueError as exc:
            return {"matches": False, "reason": "contract_precondition_lost", "detail": str(exc)}
        # Observation failures propagate. Treating a missing receipt as a
        # failed deletion could certify a row we never actually tested.
        row = before if keep == initial else observe(reduced)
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
    return {"case": deepcopy(restrict(case, trace["minimal"], row_keys=row_keys)), "before": before,
            "after": after, "trace": trace, "signature": target}
