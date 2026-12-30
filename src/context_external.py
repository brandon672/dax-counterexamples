"""Run the same search and reduction on a user-supplied star schema."""
from context_native import checked_rows
from context_policy import descriptors, priors
from context_reduce import minimize
from context_search import classify, online_search, project_observation
from matrix_queries import _quote, _result_columns
from minimize_cases import _numeric
from request_identity import input_hash
import probe_schema as schema


def _column(table, name):
    return "'" + table.replace("'", "''") + "'[" + name.replace("]", "]]") + "]"


def _total(spec, axes, side, choice, *, baseline=False):
    entity, day = (_column(*pair) for pair in axes)
    entities = ", ".join(map(_quote, choice["entities"]))
    dates = ", ".join('dt"' + d + '"' for d in choice["dates"])
    obs = {
        "PairSide": _quote(side),
        "ScopeValue": f"10 * ISINSCOPE({entity}) + ISINSCOPE({day})",
        "EntityMembers": (f'CONCATENATEX(VALUES({entity}), '
                          f'SUBSTITUTE(SUBSTITUTE({entity}, "%", "%25"), "|", "%7C"), "|", {entity}, ASC)'),
        "DateMembers": f'CONCATENATEX(VALUES({day}), FORMAT({day}, "yyyy-MM-dd"), ",", {day}, ASC)',
    }
    for i, table in enumerate(sorted(spec["keys"])):
        key = _column(table, spec["keys"][table])
        obs[f"FactRows{i}"] = f'CONCATENATEX(VALUES({key}), FORMAT({key}, "0"), ",", {key}, ASC)'
    obs["RawCandidate"] = "BLANK()" if baseline else "IFERROR([Candidate], TRUE())"
    fields = ", ".join(f'"{name}", {value}' for name, value in obs.items())
    return f"""SELECTCOLUMNS(
    CALCULATETABLE(ROW({fields}),
        TREATAS({{{entities}}}, {entity}),
        TREATAS({{{dates}}}, {day})),
    {_result_columns(obs)})"""


def _external_task(spec, model):
    task = {k: model[k] for k in ("schema", "relationships", "measure_table")}
    # The task participates in both the receipt digest and the catalog cache
    # key. A changed dependency must invalidate both, even for the same target.
    if spec.get("measures"):
        task["measures"] = spec["measures"]
    return dict(task, id="context-external")


def _request(spec, model, expression, case, sides):
    parts = [_total(spec, model["axes"], s, case[s]) for s in sides]
    query = "EVALUATE UNION(\n" + ",\n".join(parts) + "\n) ORDER BY [PairSide]"
    return {"protocol": 5, "task": _external_task(spec, model),
            "formula": expression, "reference": None, "case": {"tables": case["tables"]},
            "queries": {"dimension": {"matrix": [query], "scalar": []}},
            "context_diagnostics": [
                {"isolated": "EVALUATE " + part,
                 "baseline": "EVALUATE " + _total(spec, model["axes"], s, case[s], baseline=True)}
                for s, part in zip(sides, parts, strict=True)]}


def _cell(spec, case, side, row, failed, *, scope_value=0):
    choice = case[side]
    # A bidirectional link lets the filtered fact table narrow its dimension.
    # VALUES can therefore omit a selected member with no surviving facts.
    effective = schema.effective(spec, case["tables"], choice)
    expected = schema.visible(spec, case["tables"], choice)
    entities = sorted(e.replace("%", "%25").replace("|", "%7C") for e in effective["entities"])
    members = row["EntityMembers"]
    dates = row["DateMembers"]
    if (row["PairSide"] != side or type(row["ScopeValue"]) is not int or row["ScopeValue"] != scope_value
            or any(x is not None and not isinstance(x, str) for x in (members, dates))
            or (sorted(members.split("|")) if members else []) != entities
            or (dates or "") != ",".join(sorted(effective["dates"]))):
        raise ValueError(f"Unexpected members on the {side} axis.")
    visible = []
    for i, table in enumerate(sorted(expected)):
        ids = row[f"FactRows{i}"]
        if (ids is not None and not isinstance(ids, str)) or (ids or "") != ",".join(map(str, expected[table])):
            raise ValueError(f"Unexpected visible keys in {table} on {side}.")
        # The scheduler accepts integer IDs only. Give each table its own
        # residue class so equal row keys in different facts stay distinct.
        visible.extend(n * len(expected) + i for n in expected[table])
    value, error = row["CandidateValue"], row["CandidateError"]
    if (type(error) is not bool or not _numeric(value) or error and value is not None
            or failed and (value is not None or error)):
        raise ValueError("Malformed candidate observation.")
    return dict(actual=value, error=error or failed, visible_rows=visible, visible_by_table=expected)


def observe(spec, model, expression, case, evaluate):
    law, axis = schema.case_binding(spec, case)
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    request = _request(spec, model, expression, case, sides)
    rows, failures = checked_rows(request, evaluate(request), len(sides))
    try:
        cells = [_cell(spec, case, side, rows[i], i in failures) for i, side in enumerate(sides)]
    except (KeyError, AttributeError, TypeError) as exc:
        raise ValueError("Incomplete external context observations.") from exc
    row = dict(classify(law, cells, calibrate=False), axiom=law.name, weights=[], cells=cells,
               requests=[input_hash(request)])
    # Unscoped archives predate the axis field. Their entire traces are hashed.
    if any("@" in entry for entry in spec["axioms"]):
        row["axis"] = axis
    return row


def inputs(spec, expr, seed, generator):
    """Keep the sampler version independent of the search strategy."""
    import condition_pool
    import dax_conditions
    analysis = dax_conditions.analyze(schema.contract(spec), expr)
    if generator == "baseline-v2":
        pool = schema.pool(spec, seed)
    elif generator == condition_pool.VERSION:
        pool = condition_pool.pool(spec, seed, analysis)
    else:
        raise ValueError("Unknown input generator.")
    return pool, analysis


def run(plan, evaluate, *, legacy_calendar=False):
    spec, expr = plan["schema"], plan["expression"]
    model = schema.contract(spec)
    if "generator" in plan:
        if legacy_calendar:
            raise ValueError("External v1 uses only the archived calendar.")
        pool, analysis = inputs(spec, expr, plan["seed"], plan["generator"])
    else:
        pool = schema.pool(spec, plan["seed"], legacy_calendar=legacy_calendar)
    laws = [schema.law(spec, case) for _, case in pool]
    steps, reduction = [], None

    def measure(case):
        return observe(spec, model, expr, case, evaluate)

    def query(index):
        op, case = pool[index]
        result = measure(case)
        steps.append(dict(result, operator=op, index=index))
        return project_observation(result["cells"])

    # A declared matrix comparison takes the first slot, then alternates with
    # the existing policy. Matrix observations never enter its feedback loop.
    shapes = []
    if spec.get("query_axioms"):
        import shape_cases
        import shape_native
        import shape_reduce
        shapes = shape_cases.pool(spec, model, pool)
    ordinary = online_search(plan["strategy"], descriptors(pool), laws, query,
                             plan["seed"], priors(model, expr), budget=plan["budget"])
    diagnostic_pool = list(pool)
    for slot in range(plan["budget"]):
        if shapes and slot % 2 == 0:
            case = shapes[slot // 2]
            target = shape_cases.validate(spec, model, case)
            row = shape_native.observe(spec, model, expr, case, evaluate)
            # Diagnostics count the same native row in each view. The right
            # view has a wider outer slicer, narrowed by its grouping keys.
            operator = row["cells"][1]["shape"]
            steps.append(dict(row, index=len(diagnostic_pool)))
            diagnostic_pool.append((operator, dict(tables=case["tables"], left=target, right=target)))
            if row["state"] == "metamorphic_violation":
                reduction = shape_reduce.minimize(
                    spec, case, lambda c: shape_cases.validate(spec, model, c),
                    lambda c: shape_native.observe(spec, model, expr, c, evaluate))
                break
            continue
        index, decision = next(ordinary)
        if decision == "metamorphic_violation":
            case = pool[index][1]
            reduction = minimize(case, lambda c: schema.law(spec, c), measure, row_keys=spec["keys"])
            reduction["initial"] = case
            break
    result = dict(steps=steps, reduction=reduction, scope=None, pool_sha256=input_hash(pool))
    if shapes:
        result.update(shape_version="matrix-v1", shape_pool_sha256=input_hash(shapes))
    if "generator" in plan:
        from probe_quality import diagnose
        result["quality"] = diagnose(spec, analysis, diagnostic_pool, steps, plan["generator"])
    return result
