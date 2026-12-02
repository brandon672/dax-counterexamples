"""Build a period-filtered Tabular balance matrix and verify the underlying snapshots."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from daxlab import input_hash
from experiment import equal
from matrix_queries import _quote, _result_columns
from matrix_score import _numeric


SCHEMA = {"SnapshotID": "int64", "Account": "string", "SnapshotDate": "dateTime", "Amount": "int64"}
ENGINE = "Microsoft Power BI Desktop Tabular (msmdsrv)"
REFERENCE = """SUMX(
    VALUES('Balances'[Account]),
    CALCULATE(MAXX(TOPN(1, 'Balances', 'Balances'[SnapshotDate], DESC), 'Balances'[Amount]))
)"""


def _day(text):
    d = date.fromisoformat(text)
    if d.isoformat() != text:
        raise ValueError("Expected yyyy-mm-dd.")
    return d


def _layout(ledger):
    rows = ledger["rows"]
    start, end = _day(ledger["start"]), _day(ledger["end"])
    if start > end or not rows:
        raise ValueError("Empty balance ledger or invalid window.")
    dates, ids, observations, prior = {start, end}, set(), set(), set()
    members = defaultdict(list)
    for row in rows:
        if row.keys() != SCHEMA.keys() or any(type(row[k]) is not int or not -(2**63) <= row[k] < 2**63
                                               for k in ("Amount", "SnapshotID")):
            raise ValueError("Invalid balance row schema.")
        account, day, id_ = row["Account"], row["SnapshotDate"], row["SnapshotID"]
        if not isinstance(account, str) or not account.strip() or id_ in ids or (account, day) in observations:
            raise ValueError("Require a named account, unique snapshot IDs and one snapshot per account-day.")
        current = _day(day)
        dates.add(current)
        ids.add(id_)
        observations.add((account, day))
        if current < start:
            prior.add(account)
        if start <= current <= end:
            members[account, day].append(row)
            members[account, None].append(row)
            members[None, None].append(row)
    occupied = Counter(a for a, d in members if a and d)
    if sorted(occupied.values()) != [3, 3] or len(prior - set(occupied)) != 1:
        raise ValueError("Expected two active accounts with three days each and one prior-only account.")
    return min(dates), max(dates), members, (prior - set(occupied)).pop()


def _queries(ledger, dormant):
    window = f"""DATESBETWEEN('D'[Date], dt"{ledger['start']}", dt"{ledger['end']}")"""
    observations = {
        "RowsPresent": "COUNTROWS('Balances')",
        "SnapshotIDs": """CONCATENATEX(VALUES('Balances'[SnapshotID]), FORMAT('Balances'[SnapshotID], "0"), ",", 'Balances'[SnapshotID], ASC)""",
        "VisibleDays": "COUNTROWS(VALUES('D'[Date]))",
        "FirstVisible": """FORMAT(MIN('D'[Date]), "yyyy-MM-dd")""",
        "LastVisible": """FORMAT(MAX('D'[Date]), "yyyy-MM-dd")""",
        "ScopeValue": "10 * ISINSCOPE('Balances'[Account]) + ISINSCOPE('D'[Date])",
        "ReferenceValue": "[BalanceReference]", "RawCandidate": "IFERROR([Candidate], TRUE())",
    }
    measured = ",\n".join(f'"{k}", {v}' if k == "RowsPresent" else f'"{k}", IGNORE({v})'
                           for k, v in observations.items())
    columns = _result_columns(observations)
    matrix = f"""EVALUATE
SELECTCOLUMNS(
    SUMMARIZECOLUMNS(
        ROLLUPADDISSUBTOTAL('Balances'[Account], "AccountRolled", 'D'[Date], "DayRolled"),
        {window},
        {measured}
    ),
    "Account", 'Balances'[Account], "Day", IF(ISBLANK('D'[Date]), BLANK(), FORMAT('D'[Date], "yyyy-MM-dd")),
    "AccountRolled", [AccountRolled], "DayRolled", [DayRolled], {columns}
)
ORDER BY [AccountRolled], [Account], [DayRolled], [Day]"""
    # A scalar row keeps the absent account visible, independent of the matrix nonempty rule.
    values = ",\n".join(f'"{k}", {v}' for k, v in observations.items())
    scalar = f"""EVALUATE
SELECTCOLUMNS(
    CALCULATETABLE(
        ROW("RequestedAccount", CONCATENATEX(FILTERS('Balances'[Account]), 'Balances'[Account]), {values}),
        {window}, KEEPFILTERS('Balances'[Account] IN {{{_quote(dormant)}}})
    ),
    "Account", [RequestedAccount], {columns}
)"""
    return {"dimension": {"matrix": [matrix], "scalar": [scalar]}}


def build_request(ledger, formula):
    if not isinstance(formula, str) or not formula.strip() or len(formula.encode("utf-16-le")) > 2*65536:
        raise ValueError("Expected a nonempty DAX measure of at most 65,536 UTF-16 units.")
    first, last, _, dormant = _layout(ledger)
    calendar = [{"Date": (first + timedelta(days=i)).isoformat()} for i in range((last-first).days+1)]
    return {"protocol": 4,
            "task": {"id": "account-balance", "measure_table": "Balances",
                     "schema": {"Balances": SCHEMA, "D": {"Date": "dateTime"}},
                     "relationships": [{"fromTable": "Balances", "fromColumn": "SnapshotDate",
                                        "toTable": "D", "toColumn": "Date", "active": True}]},
            "case": {"tables": {"Balances": ledger["rows"], "D": calendar}},
            "formula": formula, "reference": REFERENCE, "queries": _queries(ledger, dormant)}


def _check_cell(row, account, day, source, level, ledger, definition_error):
    scope = {"detail": 11, "subtotal": 10, "total": 0, "boundary": 0}[level]
    days = 1 if day else (_day(ledger["end"]) - _day(ledger["start"])).days + 1
    ids = ",".join(str(i) for i in sorted(r["SnapshotID"] for r in source))
    if ((ids and row["SnapshotIDs"] != ids) or (not ids and row["SnapshotIDs"] not in ("", None))
            or (source and (type(row["RowsPresent"]) is not int or row["RowsPresent"] != len(source)))
            or (not source and row["RowsPresent"] is not None)
            or type(row["ScopeValue"]) is not int or row["ScopeValue"] != scope
            or type(row["VisibleDays"]) is not int or row["VisibleDays"] != days
            or row["FirstVisible"] != (day or ledger["start"]) or row["LastVisible"] != (day or ledger["end"])):
        raise ValueError(f"Snapshot identity, date window or scope mismatch at {(account,day,level)}.")
    latest = {}
    for record in sorted(source, key=lambda r: r["SnapshotDate"]):
        latest[record["Account"]] = record["Amount"]
    expected = sum(latest.values()) if latest else None
    if not _numeric(row["ReferenceValue"]) or not equal(expected, row["ReferenceValue"]):
        raise ValueError(f"Native DAX and independent transaction calculation disagree at {(account,day,level)}.")
    actual, error = row["CandidateValue"], row["CandidateError"]
    if (type(error) is not bool or not _numeric(actual) or (error and actual is not None)
            or (definition_error is not None and (error or actual is not None))):
        raise ValueError("Invalid candidate evidence.")
    if definition_error is not None:
        state = "definition_error"
    elif error:
        state = "candidate_error"
    else:
        state = "pass" if equal(expected, actual) else "wrong"
    return {"account": account, "day": day, "level": level, "expected": expected, "actual": actual, "state": state}


def score(ledger, formula, native):
    if native["input_sha256"] != input_hash(build_request(ledger, formula)):
        raise ValueError("Native request digest mismatch.")
    result = native["result"]
    if (result["engine"] != ENGINE or not result["version"] or not native["recorded_utc"]
            or set(result["axes"]) != {"dimension"}):
        raise ValueError("Invalid native engine, version, time or axes.")
    issue = result["definition_error"]
    if issue is not None and (not isinstance(issue, str) or not issue.strip()):
        raise ValueError("Invalid native definition status.")
    views = result["axes"]["dimension"]
    if (set(views) != {"matrix", "scalar"} or any(v["errors"] != [] or not isinstance(v["rows"], list)
                                                  for v in views.values())):
        raise ValueError("Incomplete balance matrix or boundary query.")
    _, _, expected, dormant = _layout(ledger)
    cells = {}
    for row in views["matrix"]["rows"]:
        account, day = row["Account"], row["Day"]
        key = (account, day)
        if (key not in expected or key in cells or row["AccountRolled"] is not (account is None)
                or row["DayRolled"] is not (day is None)):
            raise ValueError(f"Invalid, duplicate or unexpected matrix coordinate: {key}")
        level = "detail" if day else "subtotal" if account else "total"
        cells[key] = _check_cell(row, account, day, expected[key], level, ledger, issue)
    if cells.keys() != expected.keys():
        raise ValueError("Missing matrix coordinate.")
    boundary = views["scalar"]["rows"]
    if len(boundary) != 1 or boundary[0]["Account"] != dormant:
        raise ValueError("Missing or wrong dormant-account probe.")
    return {"cells": sorted(cells.values(), key=lambda c: (c["account"] is None, c["account"] or "",
                                                            c["day"] is None, c["day"] or "")),
            "boundary": _check_cell(boundary[0], dormant, None, [], "boundary", ledger, issue)}
