"""Portable v1.4 ledger submissions, revision history, and native case construction."""
from calendar import monthrange
from copy import deepcopy
from datetime import date, timedelta
import json
import math
import re

from benchdata.catalog import public_specs
from daxlab import input_hash


DRAFT = "dax-ledger/1"
LOCK = "dax-ledger-lock/1"
SCHEMAS = {task["id"]: {table: cols for table, cols in task["schema"].items() if table != "D"}
           for task in public_specs() if task["id"] in {"05", "07"}}
KEYS = {"Orders": "OrderID", "P": "PaymentID", "Sales": "LineID"}
# All business columns use TOM Int64. The ledger also needs a lossless browser JSON round trip.
MAX_EXACT_INTEGER = 2**53 - 1
MAX_ROWS = 200
MAX_SCOPES = 32
MAX_DAYS = 3660
MAX_HISTORY = 32
MIN_DATE = date(1900, 3, 1)


def loads(text):
    """Reject ambiguous JSON before converting submission data to Python dictionaries."""
    def object_from_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON field {key}.")
            result[key] = value
        return result

    def invalid_number(token):
        raise ValueError(f"Invalid JSON number {token}.")

    try:
        return json.loads(text, object_pairs_hook=object_from_pairs, parse_constant=invalid_number)
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON at line {error.lineno}, column {error.colno}.") from error
    except RecursionError as error:
        raise ValueError("JSON nesting exceeds the limit.") from error


def _fields(item, names, where):
    if not isinstance(item, dict):
        raise ValueError(f"{where} must be an object.")
    for key in item:
        if key not in names:
            raise ValueError(f"Unknown field {where}.{key}.")
    for name in names:
        if name not in item:
            raise ValueError(f"{where} is missing the field {name}.")


def _text(value, where, limit, *, allow_empty=False):
    if not isinstance(value, str) or len(value) > limit or (not allow_empty and not value.strip()):
        raise ValueError(f"{where} must be {'text' if allow_empty else 'nonempty text'} of at most {limit} characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError(f"{where} contains an invalid Unicode character.") from error
    if any(ord(c) < 32 and c not in "\t\n\r" for c in value):
        raise ValueError(f"{where} contains an unsupported control character.")


def _task(value):
    if not isinstance(value, str) or value not in SCHEMAS:
        raise ValueError("Choose task 05 (order cohort receipts) or 07 (weighted gross margin).")
    return value


def template(task):
    _task(task)
    return {"format": DRAFT, "task": task, "title": "Order cohort receipts" if task == "05" else "Weighted gross margin",
            "author": {"name": "", "origin": "unspecified", "seen": "unknown", "share": False},
            "tables": {table: [] for table in SCHEMAS[task]},
            "scopes": [{"id": "scope-1", "month": "2025-05", "store": None,
                        "expect": {"kind": "unanswered", "value": None, "reason": ""}}]}


def _day(value, where):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"Use YYYY-MM-DD for {where}.")
    try:
        result = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{where} is not a valid date.") from error
    if result < MIN_DATE:
        raise ValueError(f"{where} must be on or after {MIN_DATE}.")
    return result


def _month(value, where):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        raise ValueError(f"Use YYYY-MM for {where}.")
    first = _day(value + "-01", where)
    return first, first.replace(day=monthrange(first.year, first.month)[1])


def _expect(item, where):
    _fields(item, ("kind", "value", "reason"), where)
    kind = item["kind"]
    if kind not in ("number", "blank", "insufficient", "unanswered"):
        raise ValueError(f"Choose number, blank, insufficient, or unanswered for {where}.kind.")
    value = item["value"]
    if kind == "number":
        if type(value) not in (int, float) or abs(value) > MAX_EXACT_INTEGER or not math.isfinite(value):
            raise ValueError(f"{where}.value must be finite and have an absolute value of at most {MAX_EXACT_INTEGER}.")
    elif value is not None:
        raise ValueError(f"Set {where}.value to null unless the expected result is numeric.")
    _text(item["reason"], f"{where}.reason", 2000, allow_empty=kind != "insufficient")


def _check_tables(task, tables, bounds):
    schemas = SCHEMAS[task]
    _fields(tables, schemas, "tables")
    for table, schema in schemas.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError(f"tables.{table} must be an array with at most {MAX_ROWS} rows.")
        ids = set()
        for index, row in enumerate(rows, 1):
            where = f"tables.{table} row {index}"
            _fields(row, schema, where)
            for field, column_type in schema.items():
                location = f"{where}.{field}"
                value = row[field]
                if column_type == "int64":
                    if type(value) is not int or abs(value) > MAX_EXACT_INTEGER:
                        raise ValueError(f"{location} must be an exact integer with an absolute value of at most {MAX_EXACT_INTEGER}.")
                elif column_type == "dateTime":
                    bounds.append(_day(value, location))
                else:
                    _text(value, location, 100)
            key = KEYS[table]
            if row[key] in ids:
                raise ValueError(f"Duplicate ID {row[key]} at {where}.{key}.")
            ids.add(row[key])
            if table == "P" and row["Amount"] <= 0:
                raise ValueError(f"{where}.Amount must be a positive payment received.")
    if task == "05":
        order_ids = {row["OrderID"] for row in tables["Orders"]}
        for index, payment in enumerate(tables["P"], 1):
            if payment["OrderID"] not in order_ids:
                raise ValueError(f"tables.P row {index}.OrderID has no matching order in Orders.")


def _validate(draft):
    _fields(draft, ("format", "task", "title", "author", "tables", "scopes"), "ledger")
    if draft["format"] != DRAFT:
        raise ValueError(f"Ledger format must be {DRAFT}.")
    task = _task(draft["task"])
    _text(draft["title"], "title", 180)
    author = draft["author"]
    _fields(author, ("name", "origin", "seen", "share"), "author")
    _text(author["name"], "author.name", 100, allow_empty=True)
    if author["origin"] not in ("unspecified", "project", "external", "tool"):
        raise ValueError("Unknown author.origin.")
    if author["seen"] not in ("unknown", "yes", "no"):
        raise ValueError("Set author.seen to indicate whether the author saw an example or system answer.")
    if type(author["share"]) is not bool:
        raise ValueError("author.share must be a boolean.")
    bounds = []
    _check_tables(task, draft["tables"], bounds)
    scopes = draft["scopes"]
    if not isinstance(scopes, list) or not 1 <= len(scopes) <= MAX_SCOPES:
        raise ValueError(f"scopes must contain between 1 and {MAX_SCOPES} filter contexts.")
    ids = set()
    for index, scope in enumerate(scopes, 1):
        where = f"scopes item {index}"
        _fields(scope, ("id", "month", "store", "expect"), where)
        sid = scope["id"]
        _text(sid, f"{where}.id", 100)
        if sid in ids:
            raise ValueError(f"{where}.id duplicates another filter context.")
        ids.add(sid)
        bounds.extend(_month(scope["month"], f"{where}.month"))
        if scope["store"] is not None:
            if task == "05":
                raise ValueError(f"Set {where}.store to null for task 05.")
            _text(scope["store"], f"{where}.store", 100)
        _expect(scope["expect"], f"{where}.expect")
    first, last = min(bounds), max(bounds)
    if (last - first).days + 1 > MAX_DAYS:
        raise ValueError(f"The date table for these transactions and filters may span at most {MAX_DAYS} days.")
    return first, last


def validate_draft(draft):
    _validate(draft)
    return draft


def _digest(parent, draft):
    # JSON.parse/JSON.stringify may turn 0.0 into 0. Keep equal JSON numbers portable.
    normalized = deepcopy(draft)
    for scope in normalized["scopes"]:
        value = scope["expect"]["value"]
        if isinstance(value, float) and value.is_integer():
            scope["expect"]["value"] = int(value)
    return input_hash({"format": LOCK, "parent": parent, "draft": normalized})


def validate_lock(envelope):
    _fields(envelope, ("format", "history"), "locked ledger")
    if envelope["format"] != LOCK:
        raise ValueError(f"Locked ledger format must be {LOCK}.")
    history = envelope["history"]
    if not isinstance(history, list) or not 1 <= len(history) <= MAX_HISTORY:
        raise ValueError(f"Locked history must contain between 1 and {MAX_HISTORY} revisions.")
    parent = None
    task = None
    for index, revision in enumerate(history, 1):
        where = f"history revision {index}"
        _fields(revision, ("digest", "parent", "draft"), where)
        if revision["parent"] != parent:
            raise ValueError(f"{where}.parent does not match the preceding digest.")
        draft = validate_draft(revision["draft"])
        if task is not None and draft["task"] != task:
            raise ValueError(f"{where}.task differs from the original task ID.")
        parent = _digest(parent, draft)
        if revision["digest"] != parent:
            raise ValueError(f"{where}.digest does not match the original content.")
        task = draft["task"]
    return history[-1]["draft"]


def lock(draft, previous=None):
    validate_draft(draft)
    if previous is None:
        history = []
    else:
        latest = validate_lock(previous)
        if latest["task"] != draft["task"]:
            raise ValueError("Revisions must keep the original task ID.")
        if latest == draft:
            return deepcopy(previous)
        history = previous["history"]
        if len(history) >= MAX_HISTORY:
            raise ValueError(f"A ledger may contain at most {MAX_HISTORY} revisions.")
    parent = history[-1]["digest"] if history else None
    entry = {"digest": _digest(parent, draft), "parent": parent, "draft": deepcopy(draft)}
    return {"format": LOCK, "history": [*deepcopy(history), entry]}


def _dates(first, last):
    return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def make_case(draft):
    """Build the native fixture from transactions and scopes alone, without author's answers."""
    first, last = _validate(draft)
    tables = deepcopy(draft["tables"])
    tables["D"] = [{"Date": day} for day in _dates(first, last)]
    scopes = []
    for item in draft["scopes"]:
        dates = _dates(*_month(item["month"], "month"))
        filters = [{"table": "D", "column": "Date", "values": dates}]
        if item["store"] is not None:
            filters.append({"table": "Sales", "column": "Store", "values": [item["store"]]})
        scopes.append({"id": item["id"], "filters": filters})
    digest = input_hash({"task": draft["task"], "tables": tables, "scopes": scopes})
    return {"id": f"submitted-{draft['task']}-{digest}", "split": "submitted", "tables": tables, "scopes": scopes}
