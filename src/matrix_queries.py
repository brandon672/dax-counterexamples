"""Build paired grouped and scalar native queries for a locked task 07 ledger."""
from collections import defaultdict

from benchdata.catalog import public_specs
from benchdata.gold import GOLD
from ledger_model import make_case, validate_lock


DATE_COLUMNS = {"fact": "'Sales'[SaleDate]", "dimension": "'D'[Date]"}
# Bound the size and arity of each UNION while keeping a whole matrix in one query.
SCALAR_BATCH_SIZE = 24


def coordinate_batches(sales):
    """Return the semantic keys in each scalar batch; the empty ledger has no scored members."""
    days_by_store = defaultdict(set)
    for row in sales:
        days_by_store[row["Store"]].add(row["SaleDate"])
    coordinates = []
    for store, days in sorted(days_by_store.items()):
        coordinates.extend((store, day, False, False) for day in sorted(days))
        coordinates.append((store, None, False, True))
    if coordinates:
        coordinates.append((None, None, True, True))
    return [coordinates[i:i + SCALAR_BATCH_SIZE] for i in range(0, len(coordinates), SCALAR_BATCH_SIZE)]


def _quote(value):
    return '"' + value.replace('"', '""') + '"'


def _observations(date_column):
    # Convert an evaluation error to a nonnumeric tag. A valid task 07 result is a number
    # or BLANK. Reading one observation avoids evaluating a throwing measure a second time.
    return {
        "RowsPresent": "IF(COUNTROWS('Sales') > 0, COUNTROWS('Sales'), BLANK())",
        "LineIDs": """CONCATENATEX(VALUES('Sales'[LineID]), FORMAT('Sales'[LineID], "0"), ",", 'Sales'[LineID], ASC)""",
        "VisibleDimensionDates": "COUNTROWS(VALUES('D'[Date]))",
        "ScopeValue": f"IF(ISINSCOPE('Sales'[Store]), 10, 0) + IF(ISINSCOPE({date_column}), 1, 0)",
        "MarginValue": "[Margin]",
        "RawCandidate": "IFERROR([Candidate], TRUE())",
    }


def _result_columns(observations):
    columns = [f'"{name}", [{name}]' for name in observations if name != "RawCandidate"]
    columns += ['"CandidateValue", IF(ISNUMBER([RawCandidate]), [RawCandidate], BLANK())',
                '"CandidateError", NOT (ISNUMBER([RawCandidate]) || ISBLANK([RawCandidate]))']
    return ",\n    ".join(columns)


def _matrix_query(date_column, observations):
    # The only expression used by SUMMARIZECOLUMNS to retain a row is its fact-row count.
    # All other measures must leave that membership unchanged, including a zero-valued candidate.
    measured = ",\n        ".join(
        f'"{name}", {expr}' if name == "RowsPresent" else f'"{name}", IGNORE({expr})'
        for name, expr in observations.items()
    )
    return f"""EVALUATE
SELECTCOLUMNS(
    SUMMARIZECOLUMNS(
        ROLLUPADDISSUBTOTAL('Sales'[Store], "StoreRolled", {date_column}, "DayRolled"),
        {measured}
    ),
    "Store", 'Sales'[Store],
    "Day", IF(ISBLANK({date_column}), BLANK(), FORMAT({date_column}, "yyyy-MM-dd")),
    "StoreRolled", [StoreRolled], "DayRolled", [DayRolled],
    {_result_columns(observations)}
)
ORDER BY [StoreRolled], [Store], [DayRolled], [Day]"""


def _scalar_row(key, date_column, measures, projection):
    store, day, store_rolled, day_rolled = key
    labels = [f'"Store", {"BLANK()" if store_rolled else _quote(store)}',
              f'"Day", {"BLANK()" if day_rolled else _quote(day)}',
              f'"StoreRolled", {"TRUE()" if store_rolled else "FALSE()"}',
              f'"DayRolled", {"TRUE()" if day_rolled else "FALSE()"}']
    row = "ROW(" + ", ".join([*labels, measures]) + ")"
    filters = []
    if not store_rolled:
        filters.append("KEEPFILTERS('Sales'[Store] IN {" + _quote(store) + "})")
    if not day_rolled:
        filters.append(f'KEEPFILTERS({date_column} IN {{dt"{day}"}})')
    filtered = "CALCULATETABLE(" + ", ".join([row, *filters]) + ")" if filters else row
    return f'SELECTCOLUMNS({filtered}, "Store", [Store], "Day", [Day], "StoreRolled", [StoreRolled], "DayRolled", [DayRolled], {projection})'


def _layout(axis, batches):
    if not batches:
        return {"matrix": [], "scalar": []}
    column = DATE_COLUMNS[axis]
    observations = _observations(column)
    measures = ", ".join(f'"{name}", {expr}' for name, expr in observations.items())
    projection = _result_columns(observations)
    scalar = []
    for batch in batches:
        rows = [_scalar_row(key, column, measures, projection) for key in batch]
        table = "UNION(\n    " + ",\n    ".join(rows) + "\n)" if len(rows) > 1 else rows[0]
        scalar.append("EVALUATE\n" + table + "\nORDER BY [StoreRolled], [Store], [DayRolled], [Day]")
    return {"matrix": [_matrix_query(column, observations)], "scalar": scalar}


def build_request(envelope, expression, axes):
    """Build protocol 3 over all ledger transactions. Only the measure receives user DAX."""
    draft = validate_lock(envelope)
    if draft["task"] != "07":
        raise ValueError("Matrix review requires a locked ledger for task 07.")
    if (not isinstance(axes, (list, tuple)) or not axes
            or any(not isinstance(axis, str) or axis not in DATE_COLUMNS for axis in axes)
            or len(set(axes)) != len(axes)):
        raise ValueError("Choose fact, dimension, or both date axes without duplicates.")
    if (not isinstance(expression, str) or not expression.strip()
            or len(expression.encode("utf-16-le")) > 2 * 65536):
        raise ValueError("Enter a candidate expression of 1 to 65536 UTF-16 code units.")
    spec = next(item for item in public_specs() if item["id"] == "07")
    case = make_case(draft)
    batches = coordinate_batches(case["tables"]["Sales"])
    return {"protocol": 3, "task": {k: spec[k] for k in ("id", "schema", "relationships", "measure_table")},
            "case": case, "ledger_lock_sha256": envelope["history"][-1]["digest"],
            "formula": expression, "reference": GOLD["07"], "queries": {axis: _layout(axis, batches) for axis in axes}}
