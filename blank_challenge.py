"""Fixed v1.3 challenge ledgers. These scenarios use only the public task contracts."""
from benchdata.catalog import public_specs
from benchdata.ledgers import _date, _days, _scope


# Source rows omit the generated primary key. Foreign order IDs are explicit.
# Each task has an edge-case ledger followed by a mixed ledger.
LEDGERS = {
    "01": [
        ("一位客户在东店重复购买，西店无记录", {"Sales": [("East", "Juno"), ("East", "Juno")]}),
        ("跨店复购，东店和西店还各有一名独有客户", {"Sales": [
            ("East", "Tern"), ("West", "Tern"), ("West", "Lark"), ("East", "Zen"), ("West", "Lark")]}),
    ],
    "02": [
        ("五月已付匿名订单与已取消记名订单，六月有合格购买", {"Sales": [
            ("05-04", None, "Paid"), ("05-10", "Cedar", "Cancelled"), ("06-03", "Yew", "Paid")]}),
        ("同一客户同月复购且跨月付款，排除匿名客户与取消单", {"Sales": [
            ("05-02", "Iris", "Paid"), ("05-14", "Iris", "Paid"), ("05-29", "Echo", "Cancelled"),
            ("06-01", "Iris", "Paid"), ("06-19", "Elm", "Paid"),
            ("07-04", None, "Paid"), ("07-06", "Teal", "Paid")]}),
    ],
    "03": [
        ("五月和六月有销售但买家都在四月已首购", {"Sales": [
            ("04-26", "West", "Sage"), ("05-09", "East", "Sage"), ("06-01", "West", "Sage")]}),
        ("老客换店，另有两位客户在首日跨两店购物", {"Sales": [
            ("04-22", "East", "Moss"), ("05-08", "West", "Moss"), ("05-11", "East", "Maru"),
            ("05-11", "West", "Maru"), ("05-28", "West", "Vale"), ("06-10", "West", "Maru"),
            ("06-21", "West", "Ibis"), ("06-21", "East", "Ibis")]}),
    ],
    "04": [
        ("五月和六月分别有下单，两笔款项均于七月到账", {"P": [
            ("05-13", "07-03", 26), ("06-16", "07-04", 21)]}),
        ("跨月、月内和跨季到账都有发生", {"P": [
            ("04-12", "05-05", 12), ("05-29", "06-12", 31), ("05-11", "05-17", 9),
            ("06-02", "06-19", 4), ("06-30", "07-04", 40)]}),
    ],
    "05": [
        ("五月订单尚未回款，六月到账的一笔属于四月订单", {
            "Orders": [("05-14", 47), ("04-29", 31)], "P": [(2, "06-14", 20)]}),
        ("五月的两单中一单未回款，一单分六月和七月收款", {
            "Orders": [("05-03", 75), ("05-26", 65), ("06-12", 95), ("07-02", 20)],
            "P": [(1, "06-04", 10), (1, "07-03", 50), (3, "06-18", 35),
                  (3, "07-12", 10), (4, "07-11", 13)]}),
    ],
    "06": [
        ("全部到账均晚于所选的最后一天", {"P": [("07-03", "East", 12), ("07-09", "West", 27)]}),
        ("四月已有回款，间断筛选的中间日、截止日和次日均有交易", {"P": [
            ("04-30", "West", 4), ("05-04", "East", 8), ("05-17", "East", 12),
            ("06-09", "West", 18), ("06-10", "East", 3), ("06-11", "West", 41)]}),
    ],
    "07": [
        ("五月有成本、收入为零，六月没有明细", {"Sales": [
            ("05-04", "East", 0, 5), ("05-14", "West", 0, 0)]}),
        ("东店五月毛利恰为零，六月两店盈亏相抵，西店亏损", {"Sales": [
            ("05-09", "East", 50, 50), ("05-17", "West", 50, 10),
            ("06-13", "West", 40, 60), ("06-20", "East", 60, 40)]}),
    ],
    "08": [
        ("销售与退货收入抵消但成本没有抵消", {"L": [
            ("05-05", "Sale", 35, 12), ("05-19", "Return", 35, 8)]}),
        ("五月净毛利为零，六月只有退货，七月另有销售", {"L": [
            ("05-04", "Sale", 50, 40), ("05-21", "Return", 20, 10),
            ("06-16", "Return", 40, 12), ("07-07", "Sale", 10, 0)]}),
    ],
    "09": [
        ("五月零收入，六月虽有销售但上月无有效毛利率", {"Sales": [
            ("05-09", "East", 0, 8), ("06-14", "West", 20, 10)]}),
        ("东店五月、西店六月毛利率持平；公司销售权重发生变化", {"Sales": [
            ("04-03", "East", 80, 40), ("04-18", "West", 20, 15), ("05-02", "East", 20, 10),
            ("05-24", "West", 80, 20), ("06-04", "West", 40, 10), ("06-09", "East", 60, 50)]}),
    ],
    "10": [
        ("退款有申请、有获批，均未完成", {"R": [
            (23, "05-23", "Approved", 39), (24, "05-30", "Cancelled", 30), (25, "06-16", "Approved", 7)]}),
        ("一单分三次完成退款，另有已取消申请及七月完成退款", {"R": [
            (31, "05-03", "Completed", 14), (31, "05-11", "Completed", 8),
            (31, "06-05", "Completed", 11), (32, "06-16", "Cancelled", 10),
            (33, "07-02", "Completed", 19)]}),
    ],
    "11": [
        ("只存在四月订单，虽在五月退款却没有五月订单批次", {
            "Orders": [("04-21",)], "R": [(1, "05-17", "Completed", 5)]}),
        ("重复完成退款按订单去重；另有获批、零金额和无退款订单", {
            "Orders": [("05-01",), ("05-15",), ("05-23",), ("06-08",), ("07-02",)],
            "R": [(1, "05-15", "Completed", 5), (1, "06-02", "Completed", 6),
                  (2, "07-05", "Approved", 8), (3, "06-01", "Completed", 0),
                  (5, "07-10", "Completed", 4)]}),
    ],
    "12": [
        ("月末订单均未到观察期，即使已退款也没有合格分母", {
            "Orders": [("05-31",), ("06-30",)], "R": [(1, "06-01", "Completed", 3)]}),
        ("成熟日逐笔到达，区分第30天、第31天和零金额", {
            "Orders": [("05-01",), ("05-02",), ("05-03",), ("06-01",), ("06-02",)],
            "R": [(1, "05-31", "Completed", 9), (2, "06-02", "Completed", 8),
                  (3, "06-02", "Completed", 0), (3, "06-03", "Completed", 3),
                  (4, "06-14", "Approved", 9), (5, "07-02", "Completed", 6)]}),
    ],
}


def challenge_scopes(task_id):
    if task_id == "01":
        return [_scope("company"), _scope("east", store=("Sales", "East")), _scope("west", store=("Sales", "West"))]
    if task_id in {"03", "07", "09"}:
        return [_scope("may-east", (5,), store=("Sales", "East")), _scope("may-company", (5,)),
                _scope("june-west", (6,), store=("Sales", "West")), _scope("june-company", (6,))]
    if task_id == "06":
        gap = ("05-04", "06-10")
        return [_scope("may-12", days=("05-12",)), _scope("two-days", days=gap),
                _scope("two-days-east", days=gap, store=("P", "East")),
                _scope("two-days-west", days=gap, store=("P", "West"))]
    if task_id == "12":
        return [_scope("may-asof-may30", (5,), cutoff="05-30"), _scope("may-asof-may31", (5,), cutoff="05-31"),
                _scope("may-asof-jun02", (5,), cutoff="06-02"), _scope("jun-asof-jul01", (6,), cutoff="07-01"),
                _scope("jun-asof-jul02", (6,), cutoff="07-02")]
    return [_scope("may", (5,)), _scope("june", (6,)), _scope("may-and-july", (5, 7))]


def challenge_cases():
    """Return two fresh cases per task, with new transactions and contract-valid filters."""
    all_cases = {}
    for task in public_specs():
        key = task["id"]
        cases = []
        for kind, (change, transactions) in zip(("edge", "mixed"), LEDGERS[key], strict=True):
            tables = {}
            scopes = challenge_scopes(key)
            for table, tuples in transactions.items():
                schema = task["schema"][table]
                records = [dict(zip(schema, (i, *values), strict=True)) for i, values in enumerate(tuples, 1)]
                tables[table] = [{c: _date(v) if schema[c] == "dateTime" else v for c, v in r.items()} for r in records]
            if "D" in task["schema"]:
                tables["D"] = [{"Date": day} for day in _days("2025-04-01", "2025-07-31")]
            if "Cutoff" in task["schema"]:
                days = {day for s in scopes for f in s["filters"] if f["table"] == "Cutoff" for day in f["values"]}
                tables["Cutoff"] = [{"Date": day} for day in sorted(days)]
            cases.append({"id": f"{key}-v13-{kind}", "split": "challenge", "change": change,
                          "tables": tables, "scopes": scopes})
        all_cases[key] = cases
    return all_cases
