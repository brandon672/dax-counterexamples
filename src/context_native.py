"""Build Tabular queries and verify the filter context of each returned cell.

A single import serves all selections on one ledger, including bounded grids
of up to 21 totals. A fact edit requires a second request because a measure
can use ALL to recover a row even when the slicer hides it.
"""

from copy import deepcopy
from datetime import date
from functools import lru_cache

from context_axioms import DUPLICATE, IRRELEVANT, PAIRS, POOL_CONTRACTS, SPLIT, partition_axis, prepare
from daxlab import input_hash
from matrix_queries import _quote, _result_columns
from minimize_cases import ENGINE, _numeric, study


_MODELS = {
    task["id"]: {k: task[k] for k in ("schema", "relationships", "measure_table")}
    for task in study.task_list()
}
_COLUMNS = {
    "01": ("SnapshotID", "Entity", "SnapshotDate"),
    # External filters reach OrderDate before any USERELATIONSHIP override.
    "02": ("PaymentID", "Entity", "OrderDate"),
    **dict.fromkeys(("03", "04", "05"), ("LineID", "Entity", "SaleDate")),
    **dict.fromkeys(("06", "07", "08", "10"), ("LineID", "Store", "SaleDate")),
    "09": ("LineID", "Store", "Opened"),
}
_NULLABLE = {("Sales", "CustomerID"), ("Orders", "Delivered"), ("D", "PriorDate")}
_PAIR = ("left", "right")
_TRIAD = ("a", "b", "union")


@lru_cache(maxsize=None)
def _reference(task_id):
    return next(t["reference"] for t in study.task_list() if t["id"] == task_id)


def schema_contract(task_id):
    """Give the risk analyzer the same relationship defaults and axes as the query."""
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


def _sides(case):
    if not isinstance(case, dict):
        raise ValueError("Expected a native case.")
    if "tables" in case:
        for sides in (_PAIR, _TRIAD, ("left",), ("right",)):
            if set(case) == {"tables", *sides}:
                return sides
        # A bounded ledger is imported once for all its nonempty selections.
        # Fixed-width labels keep DAX ORDER BY consistent with positional replay.
        grid = tuple(f"v{i:03d}" for i in range(len(case) - 1))
        if 1 <= len(grid) <= 21 and set(case) == {"tables", *grid}:
            return grid
    elif set(case) == {"rows", "entities", "calendar", *_PAIR}:
        return _PAIR
    raise ValueError("Expected a left/right selection, a pair or an a/b/union triad.")


def _tables(task_id, case):
    if "tables" in case:
        return case["tables"]
    if task_id in {"08", "10"}:
        raise ValueError("This contract needs complete dimension and auxiliary tables.")
    if not _members(case["entities"]) or not _members(case["calendar"]):
        raise ValueError("Dimensions must have distinct, nonempty members.")
    return {"E": [{"Entity": v} for v in case["entities"]],
            "D": [{"Date": v} for v in case["calendar"]],
            _MODELS[task_id]["measure_table"]: case["rows"]}


def _validate_table(name, columns, rows):
    if not isinstance(rows, list):
        raise ValueError(f"Expected a row list in {name}.")
    spelling = {}
    for row in rows:
        if not isinstance(row, dict) or row.keys() != columns.keys():
            raise ValueError(f"Unexpected schema in {name}.")
        for field, kind in columns.items():
            value = row[field]
            if value is None and (name, field) in _NULLABLE:
                continue
            if kind == "int64":
                if type(value) is not int or not -(2**63) <= value < 2**63:
                    raise ValueError(f"Invalid integer in {field}.")
                if field in {"Complete", "OpenFull"} and value not in (0, 1):
                    raise ValueError(f"Expected a binary flag in {field}.")
            elif not isinstance(value, str) or not value or value != value.strip():
                raise ValueError(f"Invalid text or date in {field}.")
            elif kind == "dateTime":
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError(f"Use ISO dates in {field}.")
            elif (spelling.setdefault((field, value.casefold()), value) != value
                  or field == "Status" and value.casefold() == "paid" and value != "Paid"):
                raise ValueError(f"Use consistent spelling for case-insensitive field {field}.")


def _validate_grain(task_id, tables, calendar, entities):
    rows = tables[_MODELS[task_id]["measure_table"]]
    row_id, entity, day = _COLUMNS[task_id]
    if len({r[row_id] for r in rows}) != len(rows):
        raise ValueError("Duplicate fact ID.")
    if task_id == "01" and len({(r[entity], r[day]) for r in rows}) != len(rows):
        raise ValueError("An account may have only one snapshot per day.")
    if task_id == "08":
        for r in tables["D"]:
            prior = r["PriorDate"]
            if prior is not None and (prior not in calendar or prior >= r["Date"]):
                raise ValueError("PriorDate must be BLANK or map to an earlier calendar member.")
        reports = tables["Reports"]
        if len({(r["Store"], r["ReportDate"]) for r in reports}) != len(reports):
            raise ValueError("A store may report only once per day.")
    if task_id == "09":
        headers = {}
        for r in rows:
            key = r["OrderID"]
            header = (r["Store"], r["Opened"], r["Delivered"])
            if headers.setdefault(key, header) != header:
                raise ValueError("Order lines must share the same store, opening and delivery dates.")
            if r["Delivered"] is not None and r["Delivered"] < r["Opened"]:
                raise ValueError("Delivery cannot precede opening.")
    if task_id == "10":
        windows = {"Current", "Prior"}
        if {r["WindowName"] for r in tables["D"]} != windows:
            raise ValueError("Both fixed calendar windows are required.")
        statuses = tables["TradingStatus"]
        keys = {(r["Store"], r["WindowName"]) for r in statuses}
        if len(statuses) != len(keys) or keys != {(store, w) for store in entities for w in windows}:
            raise ValueError("Each store requires exactly one status for each fixed window.")


def axiom_views(task_id, case):
    """Separate physical mutations before checking the schema of each state."""
    name = case["axiom"]
    if name not in POOL_CONTRACTS.get(task_id, ()):
        raise ValueError("Unsupported measure and axiom combination.")
    sides = _PAIR if name in PAIRS else _TRIAD
    physical = name in (DUPLICATE, IRRELEVANT, SPLIT)
    keys = {"axiom", "tables", *sides}
    if physical:
        keys.add("right_tables")
    if set(case) != keys:
        raise ValueError("The observation shape does not match its axiom.")
    if physical:
        return [{"tables": case["tables"], "left": case["left"]},
                {"tables": case["right_tables"], "right": case["right"]}]
    return [{"tables": case["tables"], **{s: case[s] for s in sides}}]


def validate_case(task_id, case):
    if isinstance(case, dict) and "axiom" in case:
        for view in axiom_views(task_id, case):
            validate_case(task_id, view)
        prepare(task_id, case)
        return
    if task_id not in _MODELS:
        raise ValueError("Unknown native contract.")
    sides = _sides(case)
    spec, tables = _MODELS[task_id], _tables(task_id, case)
    if not isinstance(tables, dict) or tables.keys() != spec["schema"].keys():
        raise ValueError("Physical tables do not match the model contract.")
    for name, columns in spec["schema"].items():
        _validate_table(name, columns, tables[name])
    entities = [r["Entity"] for r in tables["E"]]
    calendar = [r["Date"] for r in tables["D"]]
    if not _members(entities) or not _members(calendar):
        raise ValueError("Dimensions must have distinct, nonempty members.")
    # Include inactive keys. A missing date can create Tabular's implicit blank member.
    for link in spec["relationships"]:
        keys = {r[link["toColumn"]] for r in tables[link["toTable"]]}
        if any(r[link["fromColumn"]] not in keys for r in tables[link["fromTable"]]):
            raise ValueError("Missing dimension member for a declared foreign key.")
    _validate_grain(task_id, tables, set(calendar), entities)
    allowed = set(calendar)
    if task_id == "10":
        allowed = {r["Date"] for r in tables["D"] if r["WindowName"] == "Current"}
    for side in sides:
        choice = case[side]
        if (not isinstance(choice, dict) or set(choice) != {"entities", "dates"}
                or not _members(choice["entities"]) or not _members(choice["dates"])
                or not set(choice["entities"]) <= set(entities)
                or not set(choice["dates"]) <= allowed):
            raise ValueError(f"Invalid {side} selection.")
    if sides == _TRIAD:
        partition_axis(case["a"], case["b"], case["union"])


def visible_rows(task_id, case, side):
    """Report the active relationship's rows before any measure changes the filters."""
    _, entity, day = _COLUMNS[task_id]
    choice = case[side]
    rows = _tables(task_id, case)[_MODELS[task_id]["measure_table"]]
    return [row for row in rows if row[entity] in choice["entities"] and row[day] in choice["dates"]]


def expected_value(task_id, case, side):
    """Recompute the calibration target using the indicator's own date semantics."""
    choice = case[side]
    tables = _tables(task_id, case)
    if task_id <= "05":
        table = _MODELS[task_id]["measure_table"]
        # Let the oracle choose its date role, particularly receipt vs order date.
        rows = [row for row in tables[table] if row["Entity"] in choice["entities"]]
        return study.core_tasks.oracle(task_id, {"tables": {table: rows}}, None, choice["dates"])
    # Retain all physical history for cohorts, prior-day mappings and open orders.
    ledger = {"entities": choice["entities"], "tables": tables}
    return study.advanced_tasks.oracle(task_id, ledger, None, choice["dates"])


def _total(task_id, side, choice, calibrate, *, baseline=False):
    table = _MODELS[task_id]["measure_table"]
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
    }
    if calibrate:
        observations["ReferenceValue"] = "[StudyReference]"
    # IFERROR uses TRUE as a marker outside the numeric/BLANK result domain.
    # _result_columns splits it into a flag and a nullable number here, before
    # UNION can coerce the marker to the numeric type of a neighboring total.
    observations["RawCandidate"] = "BLANK()" if baseline else "IFERROR([Candidate], TRUE())"
    fields = ",\n        ".join(f'"{name}", {value}' for name, value in observations.items())
    return f"""SELECTCOLUMNS(
    CALCULATETABLE(
        ROW({fields}),
        TREATAS({{{entities}}}, 'E'[Entity]),
        TREATAS({{{dates}}}, 'D'[Date])),
    {_result_columns(observations)})"""


def make_request(task_id, expression, case, *, calibrate=True):
    """Batch the totals for one ledger in the order expected by read_contexts."""
    validate_case(task_id, case)
    if type(calibrate) is not bool:
        raise ValueError("Calibration mode must be Boolean.")
    if (not isinstance(expression, str) or not expression.strip()
            or len(expression.encode("utf-16-le")) > 2 * 65536):
        raise ValueError("Enter a DAX expression of 1 to 65536 UTF-16 code units.")
    sides = _sides(case)
    parts = [_total(task_id, s, case[s], calibrate) for s in sides]
    union = "UNION(\n" + ",\n".join(parts) + "\n)" if len(parts) > 1 else parts[0]
    query = f"EVALUATE {union} ORDER BY [PairSide]"
    request = {"protocol": 5, "task": dict(deepcopy(_MODELS[task_id]), id="context-" + task_id),
               "case": {"tables": deepcopy(_tables(task_id, case))}, "formula": expression,
               "reference": _reference(task_id) if calibrate else None,
               "queries": {"dimension": {"matrix": [query], "scalar": []}}}
    if "tables" in case:
        # Some text-to-Boolean conversions abort the batch before IFERROR runs.
        # The engine retries that total alone and checks a candidate-free twin
        # to distinguish a measure failure from a broken filter or model.
        request["context_diagnostics"] = [
            {"isolated": "EVALUATE " + part,
             "baseline": "EVALUATE " + _total(task_id, s, case[s], calibrate, baseline=True)}
            for s, part in zip(sides, parts)]
    return request


def _read_total(task_id, case, side, row, calibrate, failed):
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
    actual, error = row["CandidateValue"], row["CandidateError"]
    if not _numeric(actual) or type(error) is not bool or (error and actual is not None):
        raise ValueError(f"Invalid candidate value on {side} total.")
    if failed and (actual is not None or error):
        raise ValueError("Expected a successful candidate-free diagnostic twin.")
    result = {"actual": actual, "error": error or failed, "visible_rows": visible}
    if calibrate:
        expected = expected_value(task_id, case, side)
        native = row["ReferenceValue"]
        approximate = (task_id in {"04", "06", "08"} and expected is not None and native is not None)
        if not _numeric(native) or (native != expected and not (approximate and abs(native - expected) <= 1e-8)):
            raise ValueError(f"Python and Tabular references disagree on {side} total.")
        result["expected"] = expected
    return result


def _rows(matrix, count, diagnostics):
    if matrix["errors"] == []:
        if "diagnostic" in matrix:
            raise ValueError("Unexpected diagnostics for a successful native batch.")
        return matrix["rows"], []
    info = matrix.get("diagnostic")
    if (not diagnostics or matrix["rows"] != [] or not isinstance(info, dict)
            or not isinstance(matrix["errors"], list) or len(matrix["errors"]) != 1
            or type(matrix["errors"][0]["batch"]) is not int or matrix["errors"][0]["batch"] != 0
            or info["reason"] != "candidate_boolean_conversion"):
        raise ValueError("The native paired query failed.")
    failures = info["failures"]
    if (not isinstance(failures, list) or not failures
            or any(type(i) is not int or i not in range(count) for i in failures)
            or sorted(set(failures)) != failures):
        raise ValueError("Invalid failed coordinate inventory.")
    return info["rows"], failures


def read_contexts(task_id, expression, case, receipt, *, calibrate=True):
    """Validate the native inventory and bind each observation to its selection."""
    request = make_request(task_id, expression, case, calibrate=calibrate)
    sides = _sides(case)
    rows, failures = checked_rows(request, receipt, len(sides))
    try:
        return [_read_total(task_id, case, side, rows[i], calibrate, i in failures)
                for i, side in enumerate(sides)]
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("Incomplete native context receipt.") from exc


def checked_rows(request, receipt, count):
    """Shared envelope and diagnostic checks, independent of the business schema."""
    digest = input_hash(request)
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
        rows, failures = _rows(matrix, count, "context_diagnostics" in request)
        if not isinstance(rows, list) or len(rows) != count:
            label = {1: "one", 2: "two", 3: "three"}.get(count, str(count))
            raise ValueError(f"Expected {label} native total rows.")
        return rows, failures
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("Incomplete native context receipt.") from exc


def read_pair(task_id, expression, case, receipt):
    """Replay the original paired study without changing its record format."""
    if _sides(case) != _PAIR:
        raise ValueError("Expected a left/right pair.")
    return read_contexts(task_id, expression, case, receipt)
