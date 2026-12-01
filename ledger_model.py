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
                raise ValueError(f"JSON 字段 {key} 重复。")
            result[key] = value
        return result

    def invalid_number(token):
        raise ValueError(f"JSON 数值 {token} 无效。")

    try:
        return json.loads(text, object_pairs_hook=object_from_pairs, parse_constant=invalid_number)
    except json.JSONDecodeError as error:
        raise ValueError(f"JSON 第 {error.lineno} 行、第 {error.colno} 列格式错误。") from error
    except RecursionError as error:
        raise ValueError("JSON 嵌套层数过多。") from error


def _fields(item, names, where):
    if not isinstance(item, dict):
        raise ValueError(f"{where} 应为对象。")
    for key in item:
        if key not in names:
            raise ValueError(f"{where}.{key} 是不支持的字段。")
    for name in names:
        if name not in item:
            raise ValueError(f"{where} 缺少字段 {name}。")


def _text(value, where, limit, *, allow_empty=False):
    if not isinstance(value, str) or len(value) > limit or (not allow_empty and not value.strip()):
        raise ValueError(f"{where} 应为{'可留空的' if allow_empty else '非空'}文字，最多 {limit} 个字符。")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError(f"{where} 含无效 Unicode 字符。") from error
    if any(ord(c) < 32 and c not in "\t\n\r" for c in value):
        raise ValueError(f"{where} 含不支持的控制字符。")


def _task(value):
    if not isinstance(value, str) or value not in SCHEMAS:
        raise ValueError("task 目前支持 05（订单回款）和 07（毛利率）。")
    return value


def template(task):
    _task(task)
    return {"format": DRAFT, "task": task, "title": "我的回款账本" if task == "05" else "我的毛利率账本",
            "author": {"name": "", "origin": "unspecified", "seen": "unknown", "share": False},
            "tables": {table: [] for table in SCHEMAS[task]},
            "scopes": [{"id": "scope-1", "month": "2025-05", "store": None,
                        "expect": {"kind": "unanswered", "value": None, "reason": ""}}]}


def _day(value, where):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"{where} 应使用 YYYY-MM-DD 日期。")
    try:
        result = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{where} 不是有效日期。") from error
    if result < MIN_DATE:
        raise ValueError(f"{where} 超出日期支持范围，请填写 {MIN_DATE} 及以后的日期。")
    return result


def _month(value, where):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        raise ValueError(f"{where} 应使用 YYYY-MM 月份。")
    first = _day(value + "-01", where)
    return first, first.replace(day=monthrange(first.year, first.month)[1])


def _expect(item, where):
    _fields(item, ("kind", "value", "reason"), where)
    kind = item["kind"]
    if kind not in ("number", "blank", "insufficient", "unanswered"):
        raise ValueError(f"{where}.kind 应明确选择数值、空白、信息不足或未填。")
    value = item["value"]
    if kind == "number":
        if type(value) not in (int, float) or abs(value) > MAX_EXACT_INTEGER or not math.isfinite(value):
            raise ValueError(f"{where}.value 应为有限数值，绝对值最多 {MAX_EXACT_INTEGER}。")
    elif value is not None:
        raise ValueError(f"{where}.value 只有数值预期可以填数，其余状态请填 null。")
    _text(item["reason"], f"{where}.reason", 2000, allow_empty=kind != "insufficient")


def _check_tables(task, tables, bounds):
    schemas = SCHEMAS[task]
    _fields(tables, schemas, "tables")
    for table, schema in schemas.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError(f"tables.{table} 应为数组，每表最多 {MAX_ROWS} 行。")
        ids = set()
        for index, row in enumerate(rows, 1):
            where = f"tables.{table} 第 {index} 行"
            _fields(row, schema, where)
            for field, column_type in schema.items():
                location = f"{where}.{field}"
                value = row[field]
                if column_type == "int64":
                    if type(value) is not int or abs(value) > MAX_EXACT_INTEGER:
                        raise ValueError(f"{location} 应为可精确传递的整数，绝对值最多 {MAX_EXACT_INTEGER}。")
                elif column_type == "dateTime":
                    bounds.append(_day(value, location))
                else:
                    _text(value, location, 100)
            key = KEYS[table]
            if row[key] in ids:
                raise ValueError(f"{where}.{key} 的编号 {row[key]} 重复。")
            ids.add(row[key])
            if table == "P" and row["Amount"] <= 0:
                raise ValueError(f"{where}.Amount 应为已到账的正额回款。")
    if task == "05":
        order_ids = {row["OrderID"] for row in tables["Orders"]}
        for index, payment in enumerate(tables["P"], 1):
            if payment["OrderID"] not in order_ids:
                raise ValueError(f"tables.P 第 {index} 行.OrderID 未在 Orders 中找到对应订单。")


def _validate(draft):
    _fields(draft, ("format", "task", "title", "author", "tables", "scopes"), "账本")
    if draft["format"] != DRAFT:
        raise ValueError(f"账本 format 应为 {DRAFT}。")
    task = _task(draft["task"])
    _text(draft["title"], "title", 180)
    author = draft["author"]
    _fields(author, ("name", "origin", "seen", "share"), "author")
    _text(author["name"], "author.name", 100, allow_empty=True)
    if author["origin"] not in ("unspecified", "project", "external", "tool"):
        raise ValueError("author.origin 的来源类型无效。")
    if author["seen"] not in ("unknown", "yes", "no"):
        raise ValueError("author.seen 应标明是否看过示例或系统答案。")
    if type(author["share"]) is not bool:
        raise ValueError("author.share 应为明确的布尔值。")
    bounds = []
    _check_tables(task, draft["tables"], bounds)
    scopes = draft["scopes"]
    if not isinstance(scopes, list) or not 1 <= len(scopes) <= MAX_SCOPES:
        raise ValueError(f"scopes 应有 1 至 {MAX_SCOPES} 个筛选。")
    ids = set()
    for index, scope in enumerate(scopes, 1):
        where = f"scopes 第 {index} 项"
        _fields(scope, ("id", "month", "store", "expect"), where)
        sid = scope["id"]
        _text(sid, f"{where}.id", 100)
        if sid in ids:
            raise ValueError(f"{where}.id 与其他筛选重复。")
        ids.add(sid)
        bounds.extend(_month(scope["month"], f"{where}.month"))
        if scope["store"] is not None:
            if task == "05":
                raise ValueError(f"{where}.store 在题 05 不受支持，须填 null。")
            _text(scope["store"], f"{where}.store", 100)
        _expect(scope["expect"], f"{where}.expect")
    first, last = min(bounds), max(bounds)
    if (last - first).days + 1 > MAX_DAYS:
        raise ValueError(f"交易和筛选构成的连续日期表最多 {MAX_DAYS} 天，请核对日期范围。")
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
    _fields(envelope, ("format", "history"), "锁定文件")
    if envelope["format"] != LOCK:
        raise ValueError(f"锁定文件 format 应为 {LOCK}。")
    history = envelope["history"]
    if not isinstance(history, list) or not 1 <= len(history) <= MAX_HISTORY:
        raise ValueError(f"锁定文件 history 应有 1 至 {MAX_HISTORY} 个修订。")
    parent = None
    task = None
    for index, revision in enumerate(history, 1):
        where = f"history 第 {index} 版"
        _fields(revision, ("digest", "parent", "draft"), where)
        if revision["parent"] != parent:
            raise ValueError(f"{where}.parent 与上一版摘要不一致。")
        draft = validate_draft(revision["draft"])
        if task is not None and draft["task"] != task:
            raise ValueError(f"{where}.task 与初版题号不一致。")
        parent = _digest(parent, draft)
        if revision["digest"] != parent:
            raise ValueError(f"{where}.digest 与原始内容不一致。")
        task = draft["task"]
    return history[-1]["draft"]


def lock(draft, previous=None):
    validate_draft(draft)
    if previous is None:
        history = []
    else:
        latest = validate_lock(previous)
        if latest["task"] != draft["task"]:
            raise ValueError("修订须与初版题号一致。")
        if latest == draft:
            return deepcopy(previous)
        history = previous["history"]
        if len(history) >= MAX_HISTORY:
            raise ValueError(f"同一份账本最多保存 {MAX_HISTORY} 个修订。")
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
