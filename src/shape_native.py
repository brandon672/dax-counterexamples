"""Pair a slicer total with a specific row of a native grouped result.

Keep the wider slicer on the grouped query. Applying a filter to the group
key before SUMMARIZECOLUMNS would change the population seen by ALLSELECTED.
"""
from context_axioms import equal, TOLERANCE
from context_external import _cell, _column
from context_native import checked_rows
from matrix_queries import _quote
from request_identity import input_hash
import probe_schema as schema


def fields(model, case):
    refs = [list(axis) for axis in model["axes"]]
    for g in case["groups"]:
        ref = [g["table"], g["column"]]
        if ref not in refs:
            refs.append(ref)
    return refs


def _group_keys(refs, case):
    return [(refs.index([g["table"], g["column"]]), g) for g in case["groups"]]


def _filters(axes, choice):
    entity, day = (_column(*a) for a in axes)
    entities = ", ".join(map(_quote, choice["entities"]))
    dates = ", ".join('dt"' + d + '"' for d in choice["dates"])
    return f"TREATAS({{{entities}}}, {entity}), TREATAS({{{dates}}}, {day})"


def _part(spec, model, case, target, side, *, baseline=False):
    refs = fields(model, case)
    cols = [_column(*ref) for ref in refs]
    entity, day = cols[:2]
    obs = dict(PairSide=_quote(side), ScopeValue=f"10 * ISINSCOPE({entity}) + ISINSCOPE({day})",
               EntityMembers=f'CONCATENATEX(VALUES({entity}), SUBSTITUTE(SUBSTITUTE({entity}, "%", "%25"), '
                             f'"|", "%7C"), "|", {entity}, ASC)',
               DateMembers=f'CONCATENATEX(VALUES({day}), FORMAT({day}, "yyyy-MM-dd"), ",", {day}, ASC)')
    for i, table in enumerate(sorted(spec["keys"])):
        key = _column(table, spec["keys"][table])
        obs[f"FactRows{i}"] = f'CONCATENATEX(VALUES({key}), FORMAT({key}, "0"), ",", {key}, ASC)'
    for i, col in enumerate(cols):
        obs[f"Scope{i}"] = f"ISINSCOPE({col})"
        obs[f"One{i}"] = f"HASONEVALUE({col})"
    # Resolve a measure to separate numeric and error columns *inside* the
    # group, before any intermediate rowset or UNION can coerce the error tag.
    raw = "BLANK()" if baseline else "IFERROR([Candidate], TRUE())"
    obs["CandidateValue"] = f"VAR __v = {raw} RETURN IF(ISNUMBER(__v), __v, BLANK())"
    obs["CandidateError"] = f"VAR __v = {raw} RETURN NOT(ISNUMBER(__v) || ISBLANK(__v))"
    projections = ", ".join(f'"__dl_{name}", {expr}' for name, expr in obs.items())
    output = [f'"{name}", [__dl_{name}]' for name in obs]
    groups = _group_keys(refs, case)
    rollup = side == "right" and any(g["rolled"] for _, g in groups)
    for i in range(len(refs)):
        flag = f"[__dl_roll{i}]" if rollup and any(j == i for j, _ in groups) else "FALSE()"
        output.append(f'"Rolled{i}", {flag}')
    if side == "left":
        source = f"CALCULATETABLE(ROW({projections}), {_filters(model['axes'], target)})"
    else:
        if rollup:
            args = ", ".join(f'{cols[i]}, "__dl_roll{i}"' for i, _ in groups)
            group_by = f"ROLLUPADDISSUBTOTAL({args})"
        else:
            group_by = ", ".join(cols[i] for i, _ in groups)
        conditions = []
        for i, g in groups:
            if rollup:
                conditions.append(f"[__dl_roll{i}]" if g["rolled"] else f"NOT([__dl_roll{i}])")
            if not g["rolled"]:
                literal = _quote(g["value"])
                if model["schema"][g["table"]][g["column"]] == "dateTime":
                    literal = "dt" + literal
                conditions.append(f"{cols[i]} == {literal}")
        filters = _filters(model["axes"], case["selection"])
        grouped = f"SUMMARIZECOLUMNS({group_by}, {filters}, {projections})"
        source = f"FILTER({grouped}, {' && '.join(conditions)})"
    return f"SELECTCOLUMNS({source}, {', '.join(output)})"


def _request(spec, model, expr, case, target):
    sides = ("left", "right")
    parts = [_part(spec, model, case, target, side) for side in sides]
    query = "EVALUATE UNION(\n" + ",\n".join(parts) + "\n) ORDER BY [PairSide]"
    task = {k: model[k] for k in ("schema", "relationships", "measure_table")}
    diagnostics = [dict(isolated="EVALUATE " + part,
                        baseline="EVALUATE " + _part(spec, model, case, target, side, baseline=True))
                   for side, part in zip(sides, parts)]
    return dict(protocol=5, task=dict(task, id="context-external"), formula=expr, reference=None,
                case=dict(tables=case["tables"]), queries=dict(dimension=dict(matrix=[query], scalar=[])),
                context_diagnostics=diagnostics)


def shape_name(model, case):
    active = [g for g in case["groups"] if not g["rolled"]]
    if not active:
        return "Grand total"
    if case["axiom"] == "hierarchy_rollup_consistency":
        return "Hierarchy subtotal" if len(active) < len(case["groups"]) else "Hierarchy detail"
    if len(active) == 2:
        return "Entity and date"
    axis = "Entity" if active[0]["table"] == model["axes"][0][0] else "Date"
    return axis + (" subtotal" if len(active) < len(case["groups"]) else " group")


def _read(spec, model, case, target, row, side, failed):
    refs = fields(model, case)
    flags = _group_keys(refs, case) if side == "right" else []
    active = [i for i, g in flags if not g["rolled"]]
    rolled = [i for i, g in flags if g["rolled"]]
    expected = schema.effective(spec, case["tables"], target)
    result = _cell(spec, dict(tables=case["tables"], **{side: target}), side, row, failed,
                   scope_value=10 * (0 in active) + (1 in active))
    members = {table: expected[axis] for (table, _), axis in zip(model["axes"], ("entities", "dates"))}
    scope, one, rolls = [], [], []
    for i, (table, column) in enumerate(refs):
        key = dict(model["axes"])[table]
        values = {r[column].casefold() for r in case["tables"][table] if r[key] in members[table]}
        if (row[f"Scope{i}"] is not (i in active) or row[f"One{i}"] is not (len(values) == 1)
                or row[f"Rolled{i}"] is not (i in rolled)):
            raise ValueError(f"Unexpected native scope, cardinality or rollup at {side} {table}[{column}].")
        scope.append(row[f"Scope{i}"])
        one.append(row[f"One{i}"])
        rolls.append(row[f"Rolled{i}"])
    return dict(result, fields=refs, scope=scope, one=one, rolled=rolls, members=expected,
                shape="Slicer only" if side == "left" else shape_name(model, case),
                selection=target if side == "left" else case["selection"])


def classify(cells, *, applicable):
    left, right = cells
    if left["error"] or right["error"]:
        return "runtime_error"
    if (not applicable or left["members"] != right["members"]
            or left["visible_by_table"] != right["visible_by_table"]
            or not any(left["visible_by_table"].values())
            or (left["scope"], left["rolled"]) == (right["scope"], right["rolled"])):
        return "inapplicable"
    return "self_consistent" if equal(left["actual"], right["actual"], TOLERANCE) else "metamorphic_violation"


def observe(spec, model, expr, case, evaluate, *, inspect_only=False):
    from shape_cases import validate
    layout = dict(spec, query_axioms=[case["axiom"]]) if inspect_only else spec
    target = validate(layout, model, case)
    request = _request(spec, model, expr, case, target)
    rows, failures = checked_rows(request, evaluate(request), 2)
    try:
        cells = [_read(spec, model, case, target, row, side, i in failures)
                 for i, (side, row) in enumerate(zip(("left", "right"), rows, strict=True))]
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Incomplete matrix observations.") from exc
    state = classify(cells, applicable=not inspect_only and case["axiom"] in spec["query_axioms"])
    return dict(state=state, axiom=case["axiom"], operator="matrix_shape", cells=cells,
                groups=case["groups"], requests=[input_hash(request)])
