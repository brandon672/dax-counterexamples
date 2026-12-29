"""Minimize a slicer/matrix discrepancy across facts, selections and group levels."""
from copy import deepcopy

from context_reduce import _row_id
from ddmin import reduce_rows


_AXES = ("entities", "dates")


def _group(level):
    return f"group {level['table']}[{level['column']}]"


def components(spec, case):
    """A group column and the same column's slicer members are independent edits."""
    keys = spec["keys"]
    parts = [_row_id(t, r, keys) for t in sorted(keys) for r in case["tables"][t]]
    parts += [f"{axis} {v}" for axis in _AXES for v in case["selection"][axis]]
    return parts + [_group(level) for level in case["groups"]]


def restrict(spec, case, keep):
    # Reconstruct both queries from the surviving outer selection. Removing
    # a dimension row physically would also change ALL and inactive joins.
    keys, retained = spec["keys"], set(keep)
    tables = {t: [r for r in rows if t not in keys or _row_id(t, r, keys) in retained]
              for t, rows in case["tables"].items()}
    selection = {axis: [v for v in case["selection"][axis] if f"{axis} {v}" in retained]
                 for axis in _AXES}
    groups = [g for g in case["groups"] if _group(g) in retained]
    return dict(tables=tables, axiom=case["axiom"], selection=selection, groups=groups)


def _sets(observed):
    return {k: frozenset(values) for k, values in observed.items()}


def _marked(cell, flag):
    return [f"{table}[{column}]" for (table, column), marked in
            zip(cell["fields"], cell[flag], strict=True) if marked]


def failure_signature(result):
    """Record the direction and the fields that can witness a scope or rollup change."""
    if result["state"] != "metamorphic_violation":
        return None
    left, right = result["cells"]
    if left["error"] or right["error"]:
        return None
    rows = _sets(left["visible_by_table"])
    members = _sets(left["members"])
    if (not any(rows.values()) or rows != _sets(right["visible_by_table"])
            or not all(members.get(k) for k in _AXES) or members != _sets(right["members"])):
        return None
    scoped = _marked(right, "scope")
    rolled = _marked(right, "rolled")
    if _marked(left, "scope") or _marked(left, "rolled") or not (scoped or rolled):
        return None
    x, y = left["actual"], right["actual"]
    if x == y:
        return None
    if x is None or y is None:
        kind = "blank_left" if x is None else "blank_right"
    else:
        kind = "increase" if y > x else "decrease"
    return dict(axiom=result["axiom"], kind=kind, scoped=scoped, rolled=rolled)


def _preserves(original, candidate):
    if not candidate or any(candidate[k] != original[k] for k in ("axiom", "kind")):
        return False
    # Removing a redundant grouping field is legal. Collapsing a subtotal
    # into a leaf or a grand total changes the question being asked.
    for key in ("scoped", "rolled"):
        old, new = set(original[key]), set(candidate[key])
        if not new <= old or bool(new) != bool(old):
            return False
    return True


def minimize(spec, case, validate, observe):
    """Rerun the paired native comparison after each legal deletion."""
    validate(case)
    before = observe(case)
    target = failure_signature(before)
    if not target or target["axiom"] != case["axiom"]:
        raise ValueError("Expected a comparable query-shape violation.")
    initial = components(spec, case)

    def trial(keep):
        item = restrict(spec, case, keep)
        try:
            validate(item)
        except ValueError as exc:
            return dict(matches=False, reason="contract_precondition_lost", detail=str(exc))
        # Missing or mismatched receipts must abort the proof. They provide
        # no evidence about whether a particular deletion preserved a failure.
        result = before if keep == initial else observe(item)
        hit = _preserves(target, failure_signature(result))
        reason = "preserved" if hit else result["state"]
        if not hit and reason == before["state"]:
            reason = "changed_failure_signature"
        return dict(matches=hit, reason=reason, result=result)

    trace = reduce_rows(initial, lambda batch: [trial(keep) for keep in batch])
    for field in ("elapsed_seconds", "batch_seconds"):
        del trace["metrics"][field]
    after = next(v["verdict"]["result"] for v in trace["evaluations"] if v["remaining"] == trace["minimal"])
    return dict(initial=deepcopy(case), case=deepcopy(restrict(spec, case, trace["minimal"])),
                before=before, after=after, trace=trace, signature=target)
