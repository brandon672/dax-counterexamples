"""Task contracts, single-transaction variations and Python reference calculations.

Run python src/cases.py to check the hand-calculated examples.
"""

from collections.abc import Mapping
from copy import deepcopy
from datetime import date
from itertools import product
from math import isfinite


TASKS = {
    "customers": {
        "title": "Distinct buyers across stores",
        "contract": (
            "Sales has one row per order and three nonblank fields: OrderID, Store and CustomerID. "
            "OrderID is unique. Count distinct customers in the selected store or across the company. "
            "A customer buying twice or visiting two stores counts once in the company total. "
            "There is no date filter. An empty selection returns zero."
        ),
    },
    "receipts": {
        "title": "Cash receipts by receipt date",
        "contract": (
            "Payments has one row per receipt. PaymentID is unique. Both dates are populated, "
            "ReceiptDate falls on or after OrderDate, and Amount is a positive integer. Calendar "
            "contains every day in the data. It filters Payments through an active OrderDate and "
            "an inactive ReceiptDate relationship. Sum the amounts received during the selected "
            "calendar month or across all dates. There is no store field. An empty selection returns zero."
        ),
    },
}


_SEEDS = {
    "customers": [
        {"OrderID": 1, "Store": "A", "CustomerID": "X"},
        {"OrderID": 2, "Store": "A", "CustomerID": "Y"},
        {"OrderID": 3, "Store": "B", "CustomerID": "Z"},
    ],
    "receipts": [
        {"PaymentID": 1, "OrderDate": "2026-03-03", "ReceiptDate": "2026-03-06", "Amount": 80},
        {"PaymentID": 2, "OrderDate": "2026-03-29", "ReceiptDate": "2026-03-31", "Amount": 20},
        {"PaymentID": 3, "OrderDate": "2026-04-02", "ReceiptDate": "2026-04-05", "Amount": 50},
    ],
}

_FORMULAS = [
    {
        "id": "customers-distinctcount", "task": "customers", "kind": "correct",
        "expression": "COALESCE ( DISTINCTCOUNT ( 'Sales'[CustomerID] ), 0 )",
    },
    {
        "id": "customers-values", "task": "customers", "kind": "equivalent",
        "expression": "COALESCE ( COUNTROWS ( VALUES ( 'Sales'[CustomerID] ) ), 0 )",
    },
    {
        "id": "customers-sum-stores", "task": "customers", "kind": "mutant",
        "expression": (
            "COALESCE ( SUMX ( VALUES ( 'Sales'[Store] ), "
            "CALCULATE ( DISTINCTCOUNT ( 'Sales'[CustomerID] ) ) ), 0 )"
        ),
    },
    {
        "id": "receipts-relationship", "task": "receipts", "kind": "correct",
        "expression": (
            "COALESCE ( CALCULATE ( SUM ( 'Payments'[Amount] ), "
            "USERELATIONSHIP ( 'Calendar'[Date], 'Payments'[ReceiptDate] ) ), 0 )"
        ),
    },
    {
        "id": "receipts-treatas", "task": "receipts", "kind": "equivalent",
        "expression": (
            "VAR ChosenDates = VALUES ( 'Calendar'[Date] ) "
            "RETURN COALESCE ( CALCULATE ( SUM ( 'Payments'[Amount] ), "
            "REMOVEFILTERS ( 'Calendar' ), TREATAS ( ChosenDates, 'Payments'[ReceiptDate] ) ), 0 )"
        ),
    },
    {
        "id": "receipts-order-date", "task": "receipts", "kind": "mutant",
        "expression": "COALESCE ( SUM ( 'Payments'[Amount] ), 0 )",
    },
]


def _scopes(task):
    scopes = [{"id": "total", "store": None, "month": None}]
    if task == "customers":
        scopes.extend({"id": f"store-{store}", "store": store, "month": None} for store in ("A", "B"))
    else:
        for month in ("2026-03", "2026-04"):
            scopes.append({"id": f"month-{month}", "store": None, "month": f"{month}-01"})
    return scopes


def _single_changes(task, base):
    """穷举预先公开的有限候选，各候选均独立地从同一基准改一笔交易。"""
    if task == "customers":
        next_order = max(row["OrderID"] for row in base) + 1
        for store, customer in product(("A", "B"), ("X", "Y", "Z", "W")):
            extra = {"OrderID": next_order, "Store": store, "CustomerID": customer}
            yield f"add-{store}-{customer}", [*base, extra], f"新增订单 {next_order}：门店 {store}、客户 {customer}"
        return

    target_dates = ("2026-03-31", "2026-04-01", "2026-04-30")
    for index, row in enumerate(base):
        for new_date in target_dates:
            old_date = row["ReceiptDate"]
            if new_date == old_date or new_date < row["OrderDate"]:
                continue
            changed = list(base)
            changed[index] = {**row, "ReceiptDate": new_date}
            payment = row["PaymentID"]
            yield f"move-{payment}-{new_date}", changed, f"回款 {payment} 的到账日由 {old_date} 改为 {new_date}"


def build_request():
    """构造 JSON 可序列化请求。每次调用和各数据变体都拥有独立的可写记录。"""
    cases = []
    for task, base in _SEEDS.items():
        variants = [("base", base, "基准交易记录"), *_single_changes(task, base)]
        for key, rows, change in variants:
            cases.append({
                "id": f"{task}-{key}", "task": task, "rows": deepcopy(rows),
                "scopes": _scopes(task), "change": change,
            })
    return {"protocol": 1, "cases": cases, "formulas": deepcopy(_FORMULAS)}


def reference(task, rows, scope):
    """独立于 DAX 的业务参考值，只接受本任务定义的筛选维度。"""
    store = scope["store"]
    month = scope["month"]
    if task == "customers":
        if month is not None:
            raise ValueError("The customer task has no month filter.")
        return len({r["CustomerID"] for r in rows if store is None or r["Store"] == store})
    if task == "receipts":
        if store is not None:
            raise ValueError("The receipts task has no store filter.")
        if month is None:
            return sum(r["Amount"] for r in rows)
        first_day = date.fromisoformat(month)
        if first_day.day != 1:
            raise ValueError("Choose the first day of the month for a month filter.")
        return sum(r["Amount"] for r in rows if date.fromisoformat(r["ReceiptDate"]).replace(day=1) == first_day)
    raise ValueError(f"Unknown task: {task}")


def probe_axis(case, scope):
    """以基准表、无筛选作为原点，描述当前输入改变了什么。"""
    is_base = case["id"] == f"{case['task']}-base"
    if scope["id"] == "total":
        return "baseline" if is_base else "data_only"
    return "scope_only" if is_base else "joint"


def find_witnesses(request, formula_id, observed: Mapping):
    """从该公式的完整引擎观测 {(case_id, scope_id): number} 中检出错误。

    requires_both 仅指与本次具体插入/改动和切片配对的三个对照均通过，
    不能推广为该公式的任何错误都需要两种变化。缺测或非数值中止归因。
    """
    formula = next((item for item in request["formulas"] if item["id"] == formula_id), None)
    if formula is None:
        raise ValueError(f"Unknown measure: {formula_id}")
    task = formula["task"]
    base_id = f"{task}-base"
    comparisons = {}
    for case in request["cases"]:
        if case["task"] != task:
            continue
        for scope in case["scopes"]:
            key = (case["id"], scope["id"])
            actual = observed[key]
            if actual is not None and (isinstance(actual, bool) or not isinstance(actual, (int, float)) or not isfinite(actual)):
                raise ValueError(f"Expected a finite engine value or BLANK at {key}, got {actual!r}.")
            expected = reference(task, case["rows"], scope)
            comparisons[key] = (probe_axis(case, scope), expected, actual)
    witnesses = []
    for (case_id, scope_id), (axis, expected, actual) in comparisons.items():
        if expected == actual:
            continue
        controls = ((base_id, "total"), (base_id, scope_id), (case_id, "total"))
        requires_both = axis == "joint" and all(comparisons[k][1] == comparisons[k][2] for k in controls)
        witnesses.append({
            "case_id": case_id, "scope_id": scope_id, "axis": axis,
            "expected": expected, "actual": actual, "requires_both": requires_both,
        })
    return witnesses


def self_test():
    """以手算预期检查业务参考函数、候选空间和四格对照。此处不执行 DAX。"""
    request = build_request()
    cases = {case["id"]: case for case in request["cases"]}
    assert len(cases) == len(request["cases"]) == 16
    assert len(request["formulas"]) == 6
    for task in TASKS:
        base = cases[f"{task}-base"]
        for scope in base["scopes"]:
            assert reference(task, [], scope) == 0
        for case in request["cases"]:
            if case["task"] != task or case["id"] == base["id"]:
                continue
            if task == "customers":
                assert case["rows"][:-1] == base["rows"]
                assert case["rows"][-1]["OrderID"] not in {r["OrderID"] for r in base["rows"]}
            else:
                differences = [set(k for k in row if row[k] != original[k]) for row, original in zip(case["rows"], base["rows"])]
                assert len(case["rows"]) == len(base["rows"])
                assert [keys for keys in differences if keys] == [{"ReceiptDate"}]
                assert all(row["ReceiptDate"] >= row["OrderDate"] for row in case["rows"])

    expected_examples = {
        "customers-base": (3, 2, 1),
        "customers-add-B-X": (3, 2, 2),
        "customers-add-B-W": (4, 2, 2),
        "customers-add-A-X": (3, 2, 1),
        "receipts-base": (150, 100, 50),
        "receipts-move-1-2026-04-01": (150, 20, 130),
        "receipts-move-2-2026-04-30": (150, 80, 70),
        "receipts-move-3-2026-04-30": (150, 100, 50),
    }
    for case_id, expected in expected_examples.items():
        case = cases[case_id]
        assert tuple(reference(case["task"], case["rows"], scope) for scope in case["scopes"]) == expected

    # 人工插入一条观测误差来测试归因，不能把它当成模型或 DAX 引擎结果。
    simulated = {
        (case["id"], scope["id"]): reference("receipts", case["rows"], scope)
        for case in request["cases"] if case["task"] == "receipts" for scope in case["scopes"]
    }
    case_id, scope_id = "receipts-move-1-2026-04-01", "month-2026-03"
    assert not find_witnesses(request, "receipts-order-date", simulated)
    simulated[(case_id, scope_id)] = 100
    assert find_witnesses(request, "receipts-order-date", simulated) == [{
        "case_id": case_id, "scope_id": scope_id, "axis": "joint",
        "expected": 20, "actual": 100, "requires_both": True,
    }]
    simulated[(case_id, "total")] = 151
    assert not any(w["requires_both"] for w in find_witnesses(request, "receipts-order-date", simulated))


if __name__ == "__main__":
    self_test()
    print("Python checks passed for the reference values, single-transaction changes and four-cell comparisons.")
