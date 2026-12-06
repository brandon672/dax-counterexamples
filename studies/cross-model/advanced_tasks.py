"""Five business contracts, their paired controls and independently calculated answers."""
from datetime import date, timedelta


def _date_at(origin, offset):
    return (date.fromisoformat(origin) + timedelta(days=offset)).isoformat()


def _rel(table, column, target, key):
    return {"fromTable": table, "fromColumn": column, "toTable": target,
            "toColumn": key, "active": True}


def _spec(tid, name, prompt, tables, relationships, measure_table, reference, control, fault, ledgers):
    schema = {"E": {"Entity": "string"}, "D": {"Date": "dateTime"}, **tables}
    return {"id": tid, "name": name, "prompt": prompt, "schema": schema,
            "relationships": relationships, "measure_table": measure_table, "reference": reference,
            "control": control, "control_fault": fault, "ledgers": ledgers}


LAYOUTS = [
    ("screen", ["Elm", "Ash"], "2025-04-08"),
    ("holdout-a", ["Juniper", "Cedar"], "2026-01-28"),
    ("holdout-b", ["Maple", "Linden"], "2027-07-19"),
]


def _ledger(key, stores, selected, all_dates, tables):
    return {"id": key, "entities": list(stores), "dates": list(selected),
            "tables": {"E": [{"Entity": s} for s in stores],
                       "D": [{"Date": day} for day in sorted(set(all_dates) | set(selected))], **tables}}


def _sales_ledger(layout, columns, values):
    key, stores, start = layout
    selected = [_date_at(start, offset) for offset in range(3)]
    rows = [{"LineID": i, "Store": stores[who], "SaleDate": _date_at(start, offset),
             **dict(zip(columns, amounts, strict=True))}
            for i, (who, offset, *amounts) in enumerate(values, 1)]
    return _ledger(key, stores, selected, [r["SaleDate"] for r in rows], {"Sales": rows})


SALES_REL = [_rel("Sales", "Store", "E", "Entity"), _rel("Sales", "SaleDate", "D", "Date")]
SALES_COLUMNS = {"LineID": "int64", "Store": "string", "SaleDate": "dateTime"}


def _margin():
    values = [
        [(0, 0, 40, 20), (0, 0, 10, 8), (0, 1, 0, 9), (0, 2, 18, 18),
         (1, 0, 5, 12), (1, 1, 90, 27), (1, 2, 25, 20)],
        [(0, 0, 200, 44), (0, 1, 10, 10), (0, 2, 30, 23), (1, 0, 0, 7),
         (1, 2, 0, 0), (1, 1, 6, 9), (1, 1, 4, 8)],
        [(0, 0, 0, 6), (0, 1, 0, 11), (1, 0, 33, 33), (1, 1, 7, 0),
         (1, 2, 70, 35), (1, 2, 20, 31)],
    ]
    expr = "DIVIDE(SUM('Sales'[Revenue]) - SUM('Sales'[Cost]), SUM('Sales'[Revenue]))"
    return _spec("06", "Weighted gross margin",
                 "计算可见门店与日期的加权毛利率。用全部销售行的总收入减去总成本，再除以总收入。"
                 "总收入为零或没有销售行时留空。零收入行的成本计入合计。按小数返回。",
                 {"Sales": {**SALES_COLUMNS, "Revenue": "int64", "Cost": "int64"}},
                 SALES_REL, "Sales", expr, f"AVERAGEX(VALUES('D'[Date]), CALCULATE({expr}))",
                 "Averages daily margins with equal weight, dropping zero-revenue days.",
                 [_sales_ledger(layout, ("Revenue", "Cost"), rows)
                  for layout, rows in zip(LAYOUTS, values, strict=True)])


def _returning():
    values = [
        [(0,-3,"C1"), (1,-2,"C2"), (0,0,"C2"), (1,0,"C3"), (0,1,"C1"),
         (1,1,"C2"), (1,2,"C3"), (0,2,"C2"), (0,2,"C4")],
        [(1,-8,"H"), (1,-3,"J"), (0,0,"A"), (0,0,"H"), (0,1,"A"),
         (1,1,"H"), (0,2,"J"), (1,2,"A"), (1,2,"J"), (1,2,"J")],
        [(0,-4,"V"), (1,-2,"Z"), (0,0,"W"), (0,1,"X"), (0,2,"Y"),
         (1,0,"V"), (1,1,"Z"), (1,2,"Z")],
    ]
    expr = """VAR PeriodStart = MIN('D'[Date])
VAR CurrentBuyers = VALUES('Sales'[Buyer])
VAR EarlierBuyers = CALCULATETABLE(VALUES('Sales'[Buyer]), REMOVEFILTERS('E'),
    FILTER(ALL('D'), 'D'[Date] < PeriodStart))
RETURN COALESCE(COUNTROWS(INTERSECT(CurrentBuyers, EarlierBuyers)), 0)"""
    return _spec("07", "Returning buyers across stores",
                 "Sales 的每行都是一笔有效购买，Buyer 为非空客户编号。统计当前所选日期在可见"
                 "门店购买，且在本格所选最早日期之前已在公司任意门店购买过的不同客户。合计"
                 "按人去重，使用合计格自己的起始日；没有合格客户返回 0。",
                 {"Sales": {**SALES_COLUMNS, "Buyer": "string"}}, SALES_REL, "Sales", expr,
                 f"SUMX(VALUES('D'[Date]), CALCULATE({expr}))",
                 "Sums daily returning-buyer counts and resets the cohort boundary each day.",
                 [_sales_ledger(layout, ("Buyer",), rows) for layout, rows in zip(LAYOUTS, values, strict=True)])


# A record is (store index, current date index, report flag, current revenue,
# prior report flag, prior revenue). None for an amount means that no sales row exists.
def _year_ledger(key, stores, start, records, prior_day_shift=0):
    selected = [_date_at(start, i) for i in range(3)]
    previous = {}
    for day in selected:
        current = date.fromisoformat(day)
        previous[day] = (None if (current.month, current.day) == (2, 29) else
                         (current.replace(year=current.year - 1) + timedelta(days=prior_day_shift)).isoformat())
    reports, sales = [], []
    for si, di, complete, current, earlier_complete, prior in records:
        store, day = stores[si], selected[di]
        for target, flag, amount in [(day, complete, current), (previous[day], earlier_complete, prior)]:
            if target is None:
                continue
            if flag is not None:
                reports.append({"Store": store, "ReportDate": target, "Complete": flag})
            if amount is not None:
                sales.append({"Store": store, "SaleDate": target, "Revenue": amount, "LineID": len(sales) + 1})
    result = _ledger(key, stores, selected, [p for p in previous.values() if p], {"Sales": sales, "Reports": reports})
    for row in result["tables"]["D"]:
        row["PriorDate"] = previous.get(row["Date"])
    return result


def _year_comparison():
    datasets = [
        ("screen", ["Oak", "Pine"], "2024-02-28",
         [(0,0,1,45,1,30), (0,1,1,80,None,None), (0,2,1,None,1,15),
          (1,0,0,95,1,10), (1,1,1,60,None,None), (1,2,1,24,1,8)]),
        ("holdout-a", ["Birch", "Alder"], "2026-05-06",
         [(0,0,1,60,1,12), (0,1,0,70,1,7), (0,2,1,22,1,None),
          (1,0,1,None,1,14), (1,1,1,40,None,9), (1,2,1,42,1,35)], 1),
        ("holdout-b", ["North", "South"], "2028-02-27",
         [(0,0,1,16,1,None), (0,1,1,None,1,9), (0,2,1,50,None,None),
          (1,0,1,54,1,18), (1,1,0,130,1,200), (1,2,0,None,None,None)]),
    ]
    expr = """VAR Pairs = CROSSJOIN(VALUES('E'[Entity]), VALUES('D'[Date]))
VAR CurrentFacts = ADDCOLUMNS(Pairs,
    "@PriorDay", CALCULATE(MAX('D'[PriorDate])),
    "@Reported", CALCULATE(MAX('Reports'[Complete])),
    "@CurrentSales", CALCULATE(SUM('Sales'[Revenue])))
VAR PairedFacts = ADDCOLUMNS(CurrentFacts,
    "@PriorReported", VAR PDay = [@PriorDay] RETURN
        IF(NOT ISBLANK(PDay), CALCULATE(MAX('Reports'[Complete]), REMOVEFILTERS('D'), TREATAS({PDay}, 'D'[Date]))),
    "@PriorSales", VAR PDay = [@PriorDay] RETURN
        IF(NOT ISBLANK(PDay), CALCULATE(SUM('Sales'[Revenue]), REMOVEFILTERS('D'), TREATAS({PDay}, 'D'[Date]))))
VAR Eligible = FILTER(PairedFacts, [@Reported] = 1 && [@PriorReported] = 1)
VAR CurrentAmount = SUMX(Eligible, COALESCE([@CurrentSales], 0))
VAR PriorAmount = SUMX(Eligible, COALESCE([@PriorSales], 0))
RETURN DIVIDE(CurrentAmount - PriorAmount, PriorAmount)"""
    return _spec("08", "Year-over-year growth on comparable reported days",
                 "按门店和本期日期配对。D[PriorDate] 给出对应的上年日期，无映射（如闰日）则"
                 "剔除。Reports 每个门店每天至多一行，Complete=1 表示报齐；任一期未报齐就剔除该对。"
                 "报齐但没有销售行的金额是 0。本期与去年分别汇总所有合格对，再计算同比增长率"
                 "（本期减上年，再除以上年）；无合格对或上年合计为 0 时留空。按小数返回。",
                 {"D": {"Date": "dateTime", "PriorDate": "dateTime"},
                  "Sales": {**SALES_COLUMNS, "Revenue": "int64"},
                  "Reports": {"Store": "string", "ReportDate": "dateTime", "Complete": "int64"}},
                 [*SALES_REL, _rel("Reports", "Store", "E", "Entity"),
                  _rel("Reports", "ReportDate", "D", "Date")], "Sales", expr,
                 f"AVERAGEX(VALUES('D'[Date]), CALCULATE({expr}))",
                 "Averages daily growth rates, changing denominators and discarding zero-base dates.",
                 [_year_ledger(*data) for data in datasets])


def _orders_ledger(layout, values):
    key, stores, start = layout
    selected = [_date_at(start, i) for i in range(3)]
    orders = []
    for order_id, (si, entered, delivered, line_count) in enumerate(values, 1):
        order = {"OrderID": order_id, "Store": stores[si], "Opened": _date_at(start, entered),
                 "Delivered": _date_at(start, delivered) if delivered is not None else None}
        for _ in range(line_count):
            orders.append({"LineID": len(orders) + 1, **order})
    dates = [d for row in orders for d in (row["Opened"], row["Delivered"]) if d]
    return _ledger(key, stores, selected, dates, {"Orders": orders})


def _in_transit():
    layouts = [LAYOUTS[0], ("holdout-a", ["Juniper", "Cedar"], "2026-01-31"), LAYOUTS[2]]
    # Store index, opening offset, delivery offset and number of lines on the order.
    values = [
        [(0,-2,1,2), (0,0,0,1), (0,0,None,3), (0,2,5,1), (1,-1,0,1), (1,0,2,1), (1,1,2,2), (1,3,None,1)],
        [(0,-4,0,1), (0,-2,2,2), (0,1,1,1), (0,0,2,1), (1,-2,None,1), (1,1,3,3), (1,2,None,2)],
        [(0,-2,1,1), (0,0,1,2), (0,2,2,2), (1,-4,3,2), (1,0,None,1), (1,1,2,1), (1,2,4,1), (1,4,None,3)],
    ]
    expr = """VAR Cutoff = MAX('D'[Date])
VAR AllStoreLines = CALCULATETABLE('Orders', REMOVEFILTERS('D'))
VAR OpenLines = FILTER(AllStoreLines, 'Orders'[Opened] <= Cutoff &&
    (ISBLANK('Orders'[Delivered]) || 'Orders'[Delivered] > Cutoff))
RETURN COALESCE(COUNTROWS(SUMMARIZE(OpenLines, 'Orders'[OrderID])), 0)"""
    return _spec("09", "Open orders at period end",
                 "Orders 每行是一条订单明细，LineID 唯一。同一订单的多条明细共享 OrderID、门店、下单日和交付日。"
                 "按可见门店统计本格所选最后一天结束时仍在途的不同 OrderID 数。下单当天起计，交付当天已不在途，交付日为空表示尚未交付。"
                 "期间开始前已下单的订单也可能在途。无合格订单返回 0。",
                 {"Orders": {"LineID": "int64", "OrderID": "int64", "Store": "string", "Opened": "dateTime", "Delivered": "dateTime"}},
                 [_rel("Orders", "Store", "E", "Entity"), _rel("Orders", "Opened", "D", "Date")],
                 "Orders", expr, f"SUMX(VALUES('D'[Date]), CALCULATE({expr}))",
                 "Counts order-days by summing daily stocks instead of taking the final-day stock.",
                 [_orders_ledger(layout, rows) for layout, rows in zip(layouts, values, strict=True)])


def _same_store_ledger(layout, flags, values):
    key, stores, start = layout
    selected = [_date_at(start, i) for i in range(3)]
    prior_dates = [_date_at(start, i - 7) for i in range(3)]
    status = [{"Store": store, "WindowName": window, "OpenFull": flag}
              for store, pair in zip(stores, flags, strict=True)
              for window, flag in zip(("Prior", "Current"), pair, strict=True)]
    sales = [{"LineID": i, "Store": stores[si], "SaleDate": _date_at(start, offset), "Revenue": amount}
             for i, (si, offset, amount) in enumerate(values, 1)]
    result = _ledger(key, stores, selected, prior_dates, {"Sales": sales, "TradingStatus": status})
    for row in result["tables"]["D"]:
        row["WindowName"] = "Current" if row["Date"] in selected else "Prior"
    return result


def _same_store():
    datasets = [
        ([(1,1),(0,1)], [(0,-7,12), (0,0,4), (0,2,14), (1,-5,9), (1,0,60), (1,1,27)]),
        ([(1,1),(1,0)], [(0,0,14), (0,1,22), (1,-7,23), (1,0,90), (1,2,16)]),
        ([(1,1),(1,1)], [(0,-6,9), (1,0,10), (1,0,15), (1,2,29)]),
    ]
    expr = """VAR EligibleStores = FILTER(VALUES('E'[Entity]),
    CALCULATE(COUNTROWS('TradingStatus'), 'TradingStatus'[OpenFull] = 1) = 2)
RETURN IF(ISEMPTY(EligibleStores), BLANK(),
    COALESCE(CALCULATE(SUM('Sales'[Revenue]), KEEPFILTERS(EligibleStores)), 0))"""
    control = """VAR StoresWithSales = FILTER(VALUES('E'[Entity]),
    CALCULATE(COUNTROWS('Sales'), REMOVEFILTERS('D'), 'D'[WindowName] = "Prior") > 0 &&
    CALCULATE(COUNTROWS('Sales'), REMOVEFILTERS('D'), 'D'[WindowName] = "Current") > 0)
RETURN IF(ISEMPTY(StoresWithSales), BLANK(),
    COALESCE(CALCULATE(SUM('Sales'[Revenue]), KEEPFILTERS(StoresWithSales)), 0))"""
    return _spec("10", "Current revenue of continuously open comparable stores",
                 "TradingStatus 对每家店在 Prior、Current 两个固定比较窗口各有一行，OpenFull=1"
                 "表示该店整个窗口都营业。资格始终取两个完整窗口都营业的门店；日报和小计也"
                 "沿用这两个完整窗口。计算合格门店在所选本期日期的收入。没有合格门店时留空；"
                 "有合格门店但无交易时显示 0。门店某期零交易与是否营业分别记录。",
                 {"D": {"Date": "dateTime", "WindowName": "string"},
                  "Sales": {**SALES_COLUMNS, "Revenue": "int64"},
                  "TradingStatus": {"Store": "string", "WindowName": "string", "OpenFull": "int64"}},
                 [*SALES_REL, _rel("TradingStatus", "Store", "E", "Entity")], "Sales", expr, control,
                 "Requires transaction activity in both windows instead of using full-window operating status.",
                 [_same_store_ledger(layout, *data) for layout, data in zip(LAYOUTS, datasets, strict=True)])


def tasks():
    return [_margin(), _returning(), _year_comparison(), _in_transit(), _same_store()]


def oracle(task_id, ledger, entity, days):
    """Recompute the metric from the underlying records for this entity and selection."""
    tables = ledger["tables"]
    stores = set(ledger["entities"] if entity is None else [entity])
    days = set(days)
    sales = tables.get("Sales", [])
    selected = [r for r in sales if r["Store"] in stores and r["SaleDate"] in days]
    if task_id == "06":
        revenue = sum(r["Revenue"] for r in selected)
        if revenue == 0:
            return None
        return (revenue - sum(r["Cost"] for r in selected)) / revenue
    if task_id == "07":
        first = min(days)
        prior = {r["Buyer"] for r in sales if r["SaleDate"] < first}
        return len(prior.intersection(r["Buyer"] for r in selected))
    if task_id == "08":
        date_map = {r["Date"]: r["PriorDate"] for r in tables["D"]}
        complete = {(r["Store"], r["ReportDate"]) for r in tables["Reports"] if r["Complete"] == 1}
        revenue = {}
        for r in sales:
            key = (r["Store"], r["SaleDate"])
            revenue[key] = revenue.get(key, 0) + r["Revenue"]
        now = last = 0
        for s in stores:
            for d in days:
                key, earlier = (s, d), (s, date_map[d])
                if key in complete and earlier in complete:
                    now += revenue.get(key, 0)
                    last += revenue.get(earlier, 0)
        return (now - last) / last if last else None
    if task_id == "09":
        end = max(days)
        open_order_ids = {r["OrderID"] for r in tables["Orders"]
                          if r["Store"] in stores and r["Opened"] <= end and
                          (r["Delivered"] is None or r["Delivered"] > end)}
        return len(open_order_ids)
    if task_id == "10":
        flags = {(r["Store"], r["WindowName"]) for r in tables["TradingStatus"] if r["OpenFull"]}
        eligible = {s for s in stores if (s, "Prior") in flags and (s, "Current") in flags}
        return sum(r["Revenue"] for r in selected if r["Store"] in eligible) if eligible else None
    raise ValueError(f"Unsupported advanced indicator {task_id}")
