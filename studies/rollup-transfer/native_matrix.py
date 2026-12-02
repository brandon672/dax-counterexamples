"""Evaluate six measures in one native store/date matrix using the protocol-3 adapter."""
from calendar import monthrange
from collections import defaultdict
from copy import deepcopy
from datetime import date, timedelta
import re

from daxlab import input_hash
from matrix_queries import DATE_COLUMNS, _matrix_query, _observations, coordinate_batches
from matrix_score import _view


SALES_SCHEMA = {
    "LineID": "int64", "SaleDate": "dateTime", "Store": "string",
    "CustomerID": "string", "Revenue": "int64", "Cost": "int64",
}
REFERENCES = {
    "revenue": "SUM('Sales'[Revenue])",
    "margin": "DIVIDE(SUM('Sales'[Revenue]) - SUM('Sales'[Cost]), SUM('Sales'[Revenue]))",
    "customers": "DISTINCTCOUNT('Sales'[CustomerID])",
    "days": "DISTINCTCOUNT('Sales'[SaleDate])",
    "mean_day": "AVERAGEX(VALUES('Sales'[SaleDate]), CALCULATE(SUM('Sales'[Revenue])))",
    "peak_day": "MAXX(VALUES('Sales'[SaleDate]), CALCULATE(SUM('Sales'[Revenue])))",
}
STATES = {"passed": "pass", "mismatch": "wrong", "candidate_error": "candidate_error",
          "definition_error": "definition_error"}
ENGINE = "Microsoft Power BI Desktop Tabular (msmdsrv)"


def _calendar_bounds(sales):
    if not isinstance(sales, list) or not sales:
        raise ValueError("A rollup ledger requires transactions.")
    line_ids = set()
    dates = []
    for row in sales:
        if not isinstance(row, dict) or row.keys() != SALES_SCHEMA.keys():
            raise ValueError("Invalid Sales columns.")
        if any(type(row[k]) is not int or not -(2**63) <= row[k] < 2**63
               for k in ("LineID", "Revenue", "Cost")):
            raise ValueError("LineID and amounts must be integers representable in the source schema.")
        if row["LineID"] in line_ids or min(row["Revenue"], row["Cost"]) < 0:
            raise ValueError("LineIDs must be distinct and amounts nonnegative.")
        if not all(isinstance(row[k], str) and row[k].strip() for k in ("Store", "CustomerID")):
            raise ValueError("Store and CustomerID must be nonempty strings.")
        day = row["SaleDate"]
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError("SaleDate must be an ISO calendar date.")
        dates.append(date.fromisoformat(day))
        line_ids.add(row["LineID"])
    first, last = min(dates), max(dates)
    return first.replace(day=1), last.replace(day=monthrange(last.year, last.month)[1])


def build_request(task, sales, formula):
    """Build one grouped query. Protocol 3 names its internal reference measure Margin."""
    if task not in REFERENCES:
        raise ValueError(f"Unknown business task {task!r}")
    if (not isinstance(formula, str) or not formula.strip()
            or len(formula.encode("utf-16-le")) > 2 * 65536):
        raise ValueError("Candidate is empty or exceeds the native measure length limit.")
    first, last = _calendar_bounds(sales)
    calendar = [{"Date": (first + timedelta(days=i)).isoformat()} for i in range((last-first).days+1)]
    column = DATE_COLUMNS["dimension"]
    query = _matrix_query(column, _observations(column))
    return {
        "protocol": 3,
        # This adapter accepts the 07 Sales table layout. study_task identifies the actual measure.
        "study_task": task,
        "task": {"id": "07", "schema": {"Sales": dict(SALES_SCHEMA), "D": {"Date": "dateTime"}},
                 "relationships": [{"fromTable": "Sales", "fromColumn": "SaleDate", "toTable": "D",
                                    "toColumn": "Date", "active": True}], "measure_table": "Sales"},
        "case": {"tables": {"Sales": deepcopy(sales), "D": calendar}},
        "formula": formula, "reference": REFERENCES[task],
        "queries": {"dimension": {"matrix": [query], "scalar": []}},
    }


def _business_value(task, rows):
    if task == "revenue":
        return sum(r["Revenue"] for r in rows)
    if task == "margin":
        revenue = sum(r["Revenue"] for r in rows)
        return (revenue - sum(r["Cost"] for r in rows)) / revenue if revenue else None
    if task == "customers":
        return len({r["CustomerID"] for r in rows})
    by_day = defaultdict(int)
    for row in rows:
        by_day[row["SaleDate"]] += row["Revenue"]
    if task == "days":
        return len(by_day)
    if task == "mean_day":
        return sum(by_day.values()) / len(by_day)
    if task == "peak_day":
        return max(by_day.values())
    raise ValueError(f"Unknown business task {task!r}")


def score(task, sales, native, *, formula=None):
    """Score verified rows; supply the formula to also bind the recording to the exact request."""
    if task not in REFERENCES:
        raise ValueError(f"Unknown business task {task!r}")
    first, last = _calendar_bounds(sales)
    if not isinstance(native, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(native.get("input_sha256"))):
        raise ValueError("Missing native request digest.")
    if formula is not None and input_hash(build_request(task, sales, formula)) != native["input_sha256"]:
        raise ValueError("The recording belongs to another request.")
    raw = native.get("result")
    if (not isinstance(raw, dict) or raw.get("engine") != ENGINE or not isinstance(raw.get("version"), str)
            or not raw["version"].strip() or not isinstance(native.get("recorded_utc"), str)
            or not native["recorded_utc"].strip() or "definition_error" not in raw):
        raise ValueError("Incomplete native recording or unexpected engine.")
    definition_error = raw["definition_error"]
    if definition_error is not None and not (isinstance(definition_error, str) and definition_error.strip()):
        raise ValueError("Invalid candidate definition status.")
    axes = raw.get("axes")
    if not isinstance(axes, dict) or set(axes) != {"dimension"}:
        raise ValueError("Unexpected native axes.")
    views = axes["dimension"]
    if (not isinstance(views, dict) or set(views) != {"matrix", "scalar"}
            or views["scalar"] != {"rows": [], "errors": []}):
        raise ValueError("Unexpected queries in the recording.")

    groups = defaultdict(list)
    for row in sales:
        store, day = row["Store"], row["SaleDate"]
        groups[store, day, False, False].append(row)
        groups[store, None, False, True].append(row)
        groups[None, None, True, True].append(row)
    expected = {}
    for key, rows in groups.items():
        store, day, store_rolled, day_rolled = key
        expected[key] = {"store": store, "day": day, "store_rolled": store_rolled, "day_rolled": day_rolled,
                         "level": "total" if store_rolled else "subtotal" if day_rolled else "detail",
                         "line_ids": sorted(r["LineID"] for r in rows), "expected": _business_value(task, rows)}
    keys = [key for batch in coordinate_batches(sales) for key in batch]
    if len(keys) != len(expected) or set(keys) != expected.keys():
        raise ValueError("Query coordinates and the transaction groups disagree.")
    observed = _view(views["matrix"], [keys], expected, "dimension", "matrix", (last-first).days+1, definition_error)
    if observed["unexpected_rows"] or observed["query_errors"]:
        raise ValueError("Unexpected matrix coordinates or failed query batch.")
    cells = []
    for cell in observed["cells"]:
        if cell["state"] not in STATES:
            raise ValueError(f"Unverified {cell['level']} cell at {(cell['store'], cell['day'])}: {cell['state']}")
        cells.append({"store": cell["store"], "day": cell["day"], "level": cell["level"],
                      "expected": cell["expected"], "actual": cell["native"]["CandidateValue"],
                      "state": STATES[cell["state"]]})
    return cells
