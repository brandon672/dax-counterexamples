"""Five business measures and the private fixture inputs for their calibration."""
from collections import defaultdict
from datetime import date, timedelta


# The three dates are deliberately noncontiguous. Offsets in source rows are
# actual days relative to the first selection, including dates outside the grid.
WINDOWS = {
    "screen": ("2024-01-31", (0, 2, 5), ("Alder", "Birch")),
    "holdout-a": ("2025-04-29", (0, 3, 6), ("Delta", "Elm")),
    "holdout-b": ("2026-08-30", (0, 2, 7), ("Iris", "Linden")),
}

# (entity index, snapshot day, signed balance). Zero is an observed balance.
SNAPSHOTS = [
    [(0, -4, 150), (0, 0, 16), (1, 0, 28), (0, 2, 42), (1, 5, 65)],
    [(1, -3, 190), (0, 0, 71), (1, 3, -37), (0, 6, 0), (1, 5, 88)],
    [(0, -1, 100), (0, 0, 21), (1, 2, 46), (0, 7, 32), (1, 7, -5)],
]

# (entity, order ID, order day, receipt day, amount). Each row is one receipt.
PAYMENTS = [
    [(0, 30, -6, 0, 13), (0, 30, -6, 2, 29), (0, 31, 0, 5, 51),
     (1, 32, 1, 2, 37), (1, 33, 5, 9, 22)],
    [(0, 41, 0, 0, 26), (1, 42, 0, 3, 33), (1, 42, 0, 6, 17),
     (0, 43, -8, 6, 76), (1, 44, 2, 4, 61)],
    [(0, 54, -2, 7, 15), (0, 54, -2, 10, 40), (1, 55, 2, 2, 56),
     (1, 56, 0, 8, 95), (0, 57, 7, 7, 12)],
]

# (entity, sale day, customer, status). None is a true native BLANK ID.
CUSTOMERS = [
    [(0, 0, "C1", "Paid"), (0, 0, "C1", "Paid"), (1, 2, "C1", "Paid"),
     (1, 5, "C2", "Paid"), (0, 5, None, "Paid"), (0, 2, "C3", "Void")],
    [(0, 0, "P1", "Paid"), (1, 0, "P1", "Paid"), (0, 3, "P2", "Paid"),
     (1, 6, "P2", "Paid"), (0, 6, "P3", "Pending"), (1, 3, None, "Paid"),
     (1, 4, "P4", "Paid")],
    [(1, 0, "K1", "Paid"), (0, 7, "K2", "Paid"), (1, 7, "K1", "Paid"),
     (0, 2, "K1", "Void"), (0, 7, None, "Paid"), (1, -1, "K2", "Paid")],
]

# (entity, sale day, signed revenue). Separate source populations for mean and peak.
DAILY_MEAN = [
    [(0, 0, 4), (0, 0, 8), (1, 0, 42), (0, 2, 21), (1, 5, 0)],
    [(0, 0, 15), (1, 0, 25), (0, 3, -5), (1, 6, 31), (1, 4, 80)],
    [(0, 0, 7), (0, 2, 33), (1, 2, -4), (1, 2, 15), (0, 7, 5),
     (1, 7, 20), (1, -3, 130)],
]
DAILY_PEAK = [
    [(0, 0, 70), (0, 2, 19), (1, 0, 12), (1, 5, 63), (1, 5, 11)],
    [(0, 0, -8), (0, 0, -3), (1, 0, -1), (1, 3, -6), (0, 6, -4),
     (0, 4, 95)],
    [(0, 0, 22), (1, 0, -9), (0, 2, 55), (1, 2, 30), (0, 7, 0),
     (1, 7, 25), (1, 1, 94)],
]


def _ledger(split, table, columns, values):
    first, offsets, entities = WINDOWS[split]
    first = date.fromisoformat(first)
    def day(offset):
        return (first + timedelta(days=offset)).isoformat()

    rows = []
    day_offsets = list(offsets)
    for row_id, values_row in enumerate(values, start=1):
        row = {columns[0]: row_id}
        for col, val in zip(columns[1:], values_row, strict=True):
            if col == "Entity":
                row[col] = entities[val]
            elif col.endswith("Date"):
                day_offsets.append(val)
                row[col] = day(val)
            else:
                row[col] = val
        rows.append(row)
    return {
        "id": split, "entities": list(entities), "dates": [day(x) for x in offsets],
        "tables": {"E": [{"Entity": e} for e in entities],
                   "D": [{"Date": day(x)} for x in range(min(day_offsets), max(day_offsets) + 1)],
                   table: rows},
    }


def _task(tid, name, prompt, table, columns, active_date, fixture, ref, wrong, fault):
    schema = {"E": {"Entity": "string"}, "D": {"Date": "dateTime"}, table: {}}
    for col in columns.split():
        if col in {"Entity", "CustomerID", "Status"}:
            kind = "string"
        elif col.endswith("Date"):
            kind = "dateTime"
        else:
            kind = "int64"
        schema[table][col] = kind
    relationships = [{"fromTable": table, "fromColumn": "Entity", "toTable": "E",
                      "toColumn": "Entity", "active": True}]
    for col in schema[table]:
        if col.endswith("Date"):
            relationships.append({"fromTable": table, "fromColumn": col, "toTable": "D",
                                  "toColumn": "Date", "active": col == active_date})
    return {"id": tid, "name": name, "prompt": prompt, "schema": schema, "relationships": relationships,
            "measure_table": table, "reference": ref, "control": wrong, "control_fault": fault,
            "ledgers": [_ledger(split, table, columns.split(), values)
                        for split, values in zip(WINDOWS, fixture, strict=True)]}


def tasks():
    distinct_paid = """COALESCE(
    CALCULATE(DISTINCTCOUNT('Sales'[CustomerID]), 'Sales'[Status] = "Paid",
              NOT ISBLANK('Sales'[CustomerID])), 0)"""
    peak = "MAXX(VALUES('Sales'[SaleDate]), CALCULATE(SUM('Sales'[Revenue])))"
    return [
        _task("01", "Closing balance by account",
              "E 中每个实体是账户。对每个可见账户，取它在当前所选日期集合内最后一次上报的余额，再将各账户金额相加。"
              "日期选择可以不连续。每个账户每天最多一笔快照；零和负数均是有效上报。本期没有快照的账户为空白，"
              "全部可见账户都没有快照时返回 BLANK，不结转选期之前的余额。",
              "Snapshots", "SnapshotID Entity SnapshotDate Balance", "SnapshotDate", SNAPSHOTS,
              """SUMX(VALUES('E'[Entity]),
    CALCULATE(MAXX(TOPN(1, 'Snapshots', 'Snapshots'[SnapshotDate], DESC), 'Snapshots'[Balance])))""",
              """VAR LastObserved = MAX('Snapshots'[SnapshotDate])
RETURN CALCULATE(SUM('Snapshots'[Balance]), KEEPFILTERS('Snapshots'[SnapshotDate] = LastObserved))""",
              "Uses the latest observation date across accounts at the grand total."),
        _task("02", "Cash received by receipt date",
              "E 是门店。Payments 每行是一笔实际到账，OrderID 可以重复，PaymentID 唯一。按实际到账日期计算当前门店和所选"
              "日期集合的到账金额。不同日期到账的分期款分别归入实际到账日；没有到账返回 0。汇总也按到账日期归属。",
              "Payments", "PaymentID Entity OrderID OrderDate ReceiptDate Amount", "OrderDate", PAYMENTS,
              "COALESCE(CALCULATE(SUM('Payments'[Amount]), USERELATIONSHIP('Payments'[ReceiptDate], 'D'[Date])), 0)",
              "COALESCE(SUM('Payments'[Amount]), 0)",
              "Assigns receipts to the active order date instead of the receipt date."),
        _task("03", "Distinct paying customers",
              "E 是门店。仅计算当前可见门店和日期中 Status 为 Paid 且客户编号非空的购买客户人数。"
              "同一客户无论交易几次，公司合计只算一人；空集显示 0。",
              "Sales", "LineID Entity SaleDate CustomerID Status", "SaleDate", CUSTOMERS, distinct_paid,
              f"SUMX(VALUES('E'[Entity]), {distinct_paid})",
              "Adds per-store distinct counts, counting shared customers twice."),
        _task("04", "Mean daily revenue on trading days",
              "E 是门店。交易日定义为当前可见门店中至少有一笔销售明细的所选日期。先在每个交易日合计所有可见门店的收入，"
              "再对这些日合计取算术平均。零金额或负金额明细有效，无交易日期不进分母；没有任何交易日返回 BLANK。",
              "Sales", "LineID Entity SaleDate Revenue", "SaleDate", DAILY_MEAN,
              "AVERAGEX(VALUES('Sales'[SaleDate]), CALCULATE(SUM('Sales'[Revenue])))",
              "AVERAGE('Sales'[Revenue])", "Averages transaction lines rather than daily totals."),
        _task("05", "Peak consolidated daily revenue",
              "E 是门店。对每个所选且有明细的日期，先合并可见门店当天的所有收入，再返回日合计中的最大值。"
              "零与负收入是真实交易，没有明细的日期不参与比较；没有任何交易日返回 BLANK。",
              "Sales", "LineID Entity SaleDate Revenue", "SaleDate", DAILY_PEAK, peak,
              f"SUMX(VALUES('E'[Entity]), CALCULATE({peak}))",
              "Adds individual store peaks even when they fall on different dates."),
    ]


def oracle(task_id, ledger, entity, days):
    """Compute the value from transaction rows within the specified matrix coordinate."""
    table = {"01": "Snapshots", "02": "Payments", "03": "Sales", "04": "Sales", "05": "Sales"}[task_id]
    key = {"01": "SnapshotDate", "02": "ReceiptDate"}.get(task_id, "SaleDate")
    selected = [r for r in ledger["tables"][table]
                if (entity is None or r["Entity"] == entity) and r[key] in days]
    if task_id == "01":
        latest = {}
        for r in selected:
            account = r["Entity"]
            if account not in latest or latest[account][key] < r[key]:
                latest[account] = r
        return sum(r["Balance"] for r in latest.values()) if latest else None
    if task_id == "02":
        return sum(r["Amount"] for r in selected)
    if task_id == "03":
        return len({r["CustomerID"] for r in selected if r["Status"] == "Paid" and r["CustomerID"] is not None})
    daily = defaultdict(int)
    for r in selected:
        daily[r[key]] += r["Revenue"]
    if not daily:
        return None
    if task_id == "04":
        return sum(daily.values()) / len(daily)
    return max(daily.values())
