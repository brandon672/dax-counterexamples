"""Frozen v1.2 transfer fixtures for the twelve public business contracts.

Each task has one new synthetic transaction ledger. Filter templates and calendar
coverage match v1.0 so this transfer test varies transaction data only. The raw
tuples use public schema order and omit only the sequential primary key.
"""
from benchdata.catalog import public_specs
from benchdata.ledgers import _date, _days, _scopes


TRANSACTIONS = {
    "01": ("三店共享客户，同店也有重复购买", {
        "Sales": [("A", "K11"), ("A", "K11"), ("B", "K11"), ("C", "K12"),
                  ("B", "K13"), ("C", "K13"), ("C", "K14")],
    }),
    "02": ("先取消后付款、跨月复购与匿名已付订单", {
        "Sales": [("01-03", "Copper", "Cancelled"), ("01-12", "Ice", "Paid"),
                  ("01-28", None, "Paid"), ("02-03", "Copper", "Paid"),
                  ("02-04", "Ice", "Paid"), ("02-28", "Ice", "Cancelled"),
                  ("03-01", "Copper", "Paid"), ("03-08", "Plum", "Cancelled")],
    }),
    "03": ("跨年老客换店，二月出现首日跨店新客", {
        "Sales": [("2024-12-17", "A", "Lake"), ("01-10", "A", "Dune"),
                  ("02-02", "B", "Lake"), ("02-09", "B", "Dune"),
                  ("02-12", "A", "Fog"), ("02-12", "B", "Fog"),
                  ("02-19", "B", "Pine"), ("02-21", "A", "Pine"),
                  ("03-07", "C", "Ash")],
    }),
    "04": ("跨年度与跨季度到账，三月收到两笔不同下单月的款", {
        "P": [("2024-12-11", "01-02", 9), ("01-06", "01-06", 3),
              ("01-22", "02-02", 9), ("02-11", "04-12", 26),
              ("02-23", "03-02", 12), ("03-02", "03-02", 8)],
    }),
    "05": ("同一批次含未回款订单和分三次到账的订单", {
        "Orders": [("01-02", 48), ("01-24", 57), ("02-12", 36), ("03-16", 17)],
        "P": [(1, "01-12", 7), (1, "02-10", 11), (1, "04-11", 20),
              (3, "03-01", 5), (3, "04-18", 25), (4, "04-01", 17)],
    }),
    "06": ("两店跨年到账，间断选择的最后一天与次日都有款项", {
        "P": [("2024-12-29", "B", 9), ("01-15", "A", 31), ("01-31", "B", 12),
              ("02-01", "A", 3), ("03-05", "B", 17), ("03-06", "A", 2)],
    }),
    "07": ("负毛利门店、零收入有成本、单店收支相抵", {
        "Sales": [("01-15", "A", 40, 52), ("01-16", "B", 80, 32),
                  ("02-01", "A", 0, 9), ("02-14", "B", 60, 60),
                  ("02-22", "C", 20, 1), ("03-30", "A", 0, 0),
                  ("04-12", "B", 8, 4)],
    }),
    "08": ("先净销售，再净退货；三月退货使净收入恰好为零", {
        "L": [("01-02", "Sale", 60, 45), ("01-21", "Return", 12, 3),
              ("02-03", "Return", 70, 35), ("02-24", "Sale", 10, 12),
              ("03-11", "Sale", 24, 11), ("03-27", "Return", 24, 9),
              ("04-02", "Sale", 9, 9)],
    }),
    "09": ("两店一月环比方向相反，三月无销售中断连续比较", {
        "Sales": [("2024-12-03", "A", 30, 24), ("2024-12-28", "B", 70, 35),
                  ("01-07", "A", 20, 6), ("01-18", "B", 100, 100),
                  ("02-21", "A", 30, 15), ("02-22", "B", 20, 5),
                  ("04-15", "A", 80, 0)],
    }),
    "10": ("同一订单跨月分次完成，获批与取消申请另列", {
        "R": [(14, "01-12", "Approved", 16), (14, "01-31", "Completed", 6),
              (14, "02-01", "Completed", 10), (15, "02-01", "Cancelled", 4),
              (18, "03-16", "Completed", 3), (18, "03-16", "Completed", 3),
              (19, "04-02", "Approved", 21)],
    }),
    "11": ("不同订单批次出现重复完成退款、零金额与仅获批退款", {
        "Orders": [("01-01",), ("01-11",), ("01-28",), ("02-07",), ("02-26",), ("03-16",)],
        "R": [(1, "01-24", "Completed", 2), (1, "02-06", "Completed", 2),
              (2, "02-03", "Completed", 0), (3, "04-01", "Completed", 4),
              (4, "02-08", "Approved", 3), (5, "03-16", "Completed", 6),
              (6, "03-30", "Cancelled", 23)],
    }),
    "12": ("同日、第30天与第31天退款并存，观察日截断部分订单", {
        "Orders": [("01-01",), ("01-02",), ("01-02",), ("02-01",), ("02-03",), ("03-31",)],
        "R": [(1, "01-01", "Completed", 7), (1, "01-30", "Completed", 8),
              (2, "02-02", "Completed", 11), (3, "02-01", "Approved", 4),
              (4, "03-03", "Completed", 6), (5, "03-06", "Completed", 9),
              (6, "04-30", "Completed", 10)],
    }),
}


def transfer_cases():
    """Return a fresh case per task; no candidate or repair is an input."""
    result = {}
    for task in public_specs():
        key = task["id"]
        change, transactions = TRANSACTIONS[key]
        scopes = _scopes(key)
        tables = {}
        for table, rows in transactions.items():
            columns = task["schema"][table]
            tables[table] = []
            for row_id, values in enumerate(rows, 1):
                row = dict(zip(columns, (row_id, *values), strict=True))
                tables[table].append({
                    name: _date(value) if columns[name] == "dateTime" else value
                    for name, value in row.items()
                })
        if "D" in task["schema"]:
            tables["D"] = [{"Date": d} for d in _days("2024-12-01", "2025-04-30")]
        if "Cutoff" in task["schema"]:
            cutoffs = {d for s in scopes for f in s["filters"] if f["table"] == "Cutoff" for d in f["values"]}
            tables["Cutoff"] = [{"Date": d} for d in sorted(cutoffs)]
        result[key] = {"id": key + "-transfer-v12", "split": "transfer",
                       "change": change, "tables": tables, "scopes": scopes}
    return result
