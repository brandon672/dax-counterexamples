"""Evaluate two independent grand totals over the same imported facts."""

from copy import deepcopy
from datetime import date

from daxlab import input_hash
from matrix_queries import _quote, _result_columns
from minimize_cases import ENGINE, _numeric, study


# The static projection excludes ledgers and answers, including the native reference.
_MODELS = {
    task["id"]: {k: task[k] for k in ("schema", "relationships", "measure_table", "reference")}
    for task in study.task_list()
}
_TASKS = {key: _MODELS[key] for key in ("01", "03", "07")}
_COLUMNS = {
    "01": ("SnapshotID", "Entity", "SnapshotDate"),
    "03": ("LineID", "Entity", "SaleDate"),
    "07": ("LineID", "Store", "SaleDate"),
}
_SIDES = ("left", "right")


def schema_contract(task_id):
    """Expose only the same physical metadata and filter axes used by _total."""
    spec = _MODELS[task_id]
    links = deepcopy(spec["relationships"])
    for link in links:
        if "direction" not in link:
            link.setdefault("crossFilteringBehavior", "oneDirection")
    return {"schema": deepcopy(spec["schema"]), "measure_table": spec["measure_table"],
            "relationships": links,
            "axes": [("E", "Entity"), ("D", "Date")]}


def _members(values):
    return (isinstance(values, list) and bool(values)
            and all(isinstance(v, str) and v.strip() for v in values)
            and len({v.casefold() for v in values}) == len(values))


def validate_case(task_id, case):
    if task_id not in _TASKS:
        raise ValueError("The paired context study supports tasks 01, 03 and 07.")
    if not isinstance(case, dict) or set(case) != {"rows", "entities", "calendar", *_SIDES}:
        raise ValueError("Expected rows, dimensions and two context selections.")
    if not _members(case["entities"]) or not _members(case["calendar"]):
        raise ValueError("Dimensions must have distinct, nonempty members.")
    if any(date.fromisoformat(day).isoformat() != day for day in case["calendar"]):
        raise ValueError("Use ISO dates in the calendar.")
    for side in _SIDES:
        choice = case[side]
        if (not isinstance(choice, dict) or set(choice) != {"entities", "dates"}
                or not _members(choice["entities"]) or not _members(choice["dates"])
                or not set(choice["entities"]) <= set(case["entities"])
                or not set(choice["dates"]) <= set(case["calendar"])):
            raise ValueError(f"Invalid {side} selection.")
    task = _TASKS[task_id]
    schema = task["schema"][task["measure_table"]]
    row_id, entity, day = _COLUMNS[task_id]
    if not isinstance(case["rows"], list):
        raise ValueError("Expected a list of fact rows.")
    ids, snapshots = set(), set()
    for row in case["rows"]:
        if not isinstance(row, dict) or row.keys() != schema.keys():
            raise ValueError("Unexpected fact schema.")
        for field, kind in schema.items():
            value = row[field]
            if field == "CustomerID" and value is None:
                continue
            if kind == "int64":
                if type(value) is not int or not -(2**63) <= value < 2**63:
                    raise ValueError(f"Invalid integer in {field}.")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid text or date in {field}.")
        if row[row_id] in ids or row[entity] not in case["entities"] or row[day] not in case["calendar"]:
            raise ValueError("Duplicate fact ID or missing dimension member.")
        ids.add(row[row_id])
        if task_id == "01":
            key = row[entity], row[day]
            if key in snapshots:
                raise ValueError("An account may have only one snapshot per day.")
            snapshots.add(key)


def visible_rows(task_id, case, side):
    """Apply only the two external filters, before the measure can override either."""
    _, entity, day = _COLUMNS[task_id]
    choice = case[side]
    return [row for row in case["rows"]
            if row[entity] in choice["entities"] and row[day] in choice["dates"]]


def expected_value(task_id, case, side):
    """The cohort boundary uses all stores' history, even for a single-store total."""
    choice = case[side]
    table = _TASKS[task_id]["measure_table"]
    if task_id == "07":
        ledger = {"entities": choice["entities"], "tables": {table: case["rows"]}}
        return study.advanced_tasks.oracle(task_id, ledger, None, choice["dates"])
    ledger = {"tables": {table: visible_rows(task_id, case, side)}}
    return study.core_tasks.oracle(task_id, ledger, None, choice["dates"])


def _total(task_id, side, choice):
    table = _TASKS[task_id]["measure_table"]
    row_id = f"'{table}'[{_COLUMNS[task_id][0]}]"
    entities = ", ".join(map(_quote, choice["entities"]))
    dates = ", ".join(f'dt"{day}"' for day in choice["dates"])
    observations = {
        "PairSide": _quote(side),
        "ScopeValue": "10 * ISINSCOPE('E'[Entity]) + ISINSCOPE('D'[Date])",
        "EntityMembers": """CONCATENATEX(VALUES('E'[Entity]),
            SUBSTITUTE(SUBSTITUTE('E'[Entity], "%", "%25"), "|", "%7C"), "|", 'E'[Entity], ASC)""",
        "DateMembers": """CONCATENATEX(VALUES('D'[Date]), FORMAT('D'[Date], "yyyy-MM-dd"), ",", 'D'[Date], ASC)""",
        "RowIDs": f"""CONCATENATEX(VALUES({row_id}), FORMAT({row_id}, "0"), ",", {row_id}, ASC)""",
        "ReferenceValue": "[StudyReference]",
        "RawCandidate": "IFERROR([Candidate], TRUE())",
    }
    fields = ",\n        ".join(f'"{name}", {value}' for name, value in observations.items())
    # Project errors before UNION so the other side's numeric type cannot coerce them.
    return f"""SELECTCOLUMNS(
    CALCULATETABLE(
        ROW({fields}),
        TREATAS({{{entities}}}, 'E'[Entity]),
        TREATAS({{{dates}}}, 'D'[Date])),
    {_result_columns(observations)})"""


def make_request(task_id, expression, case):
    """Build a single query containing the two grand-total observations."""
    validate_case(task_id, case)
    if (not isinstance(expression, str) or not expression.strip()
            or len(expression.encode("utf-16-le")) > 2 * 65536):
        raise ValueError("Enter a DAX expression of 1 to 65536 UTF-16 code units.")
    spec = deepcopy(_TASKS[task_id])
    reference = spec.pop("reference")
    tables = {"E": [{"Entity": v} for v in case["entities"]],
              "D": [{"Date": v} for v in case["calendar"]],
              spec["measure_table"]: deepcopy(case["rows"])}
    rows = ",\n".join(_total(task_id, side, case[side]) for side in _SIDES)
    query = f"EVALUATE UNION(\n{rows}\n) ORDER BY [PairSide]"
    return {"protocol": 5, "task": dict(spec, id="context-" + task_id),
            "case": {"tables": tables}, "formula": expression, "reference": reference,
            "queries": {"dimension": {"matrix": [query], "scalar": []}}}


def _read_total(task_id, case, side, row):
    choice = case[side]
    row_id = _COLUMNS[task_id][0]
    visible = sorted(r[row_id] for r in visible_rows(task_id, case, side))
    entities = sorted(e.replace("%", "%25").replace("|", "%7C") for e in choice["entities"])
    ids = row["RowIDs"]
    if (row["PairSide"] != side or type(row["ScopeValue"]) is not int or row["ScopeValue"] != 0
            or not isinstance(row["EntityMembers"], str)
            or sorted(row["EntityMembers"].split("|")) != entities
            or row["DateMembers"] != ",".join(sorted(choice["dates"]))
            or (ids is None and visible)
            or (ids is not None and ids != ",".join(map(str, visible)))):
        raise ValueError(f"Wrong filter context or visible rows for {side} total.")
    expected = expected_value(task_id, case, side)
    if not _numeric(row["ReferenceValue"]) or row["ReferenceValue"] != expected:
        raise ValueError(f"Python and Tabular references disagree on {side} total.")
    actual, error = row["CandidateValue"], row["CandidateError"]
    if not _numeric(actual) or type(error) is not bool or (error and actual is not None):
        raise ValueError(f"Invalid candidate value on {side} total.")
    return {"expected": expected, "actual": actual, "error": error, "visible_rows": visible}


def read_pair(task_id, expression, case, receipt):
    """Replay without a server. Missing or failed queries cannot establish a violation."""
    digest = input_hash(make_request(task_id, expression, case))
    try:
        result = receipt["result"]
        if (receipt["input_sha256"] != digest or result["engine"] != ENGINE
                or not isinstance(result["version"], str) or not result["version"].strip()):
            raise ValueError("Receipt has a different request digest or native engine.")
        if result["definition_error"] is not None:
            raise ValueError("The native engine could not define the candidate measure.")
        if set(result["axes"]) != {"dimension"}:
            raise ValueError("Unexpected native axes.")
        axis = result["axes"]["dimension"]
        if set(axis) != {"matrix", "scalar"} or axis["scalar"] != {"rows": [], "errors": []}:
            raise ValueError("Unexpected native views.")
        matrix = axis["matrix"]
        if matrix["errors"] != []:
            raise ValueError("The native paired query failed.")
        rows = matrix["rows"]
        if not isinstance(rows, list) or len(rows) != 2:
            raise ValueError("Expected two native total rows.")
        return [_read_total(task_id, case, side, row) for side, row in zip(_SIDES, rows)]
    except (KeyError, TypeError) as exc:
        raise ValueError("Incomplete native context receipt.") from exc
