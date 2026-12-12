"""Small, deterministic contract checks. No model outputs enter fixture construction."""
from copy import deepcopy
from datetime import date, timedelta

from minimize_cases import study


# The first date is one partition. For a store split, take the first store.
_PARTITIONS = {
    "01": (("additive_partition", "entities"),),
    "02": (("additive_partition", "dates"),),
    "03": (("non_negative_subadditivity", "entities"),),
    "04": (("convex_combination_bounds", "dates"),),
    "05": (("peak_partition", "dates"), ("peak_upper_bound", "entities")),
    "06": (("convex_combination_bounds", "dates"), ("weighted_partition_identity", "dates")),
    "07": (("non_negative_subadditivity", "entities"),),
    "08": (("convex_combination_bounds", "dates"), ("weighted_partition_identity", "dates")),
    "09": (("non_negative_subadditivity", "entities"),),
    "10": (("additive_partition", "dates"),),
}


def _synthetic(task_id):
    """Hand-authored inputs. Reuse the original ledger constructors for complex schemas."""
    stores = ["Flint", "Harbor"]
    start = "2031-06-10"
    layout = ("synthetic", stores, start)
    advanced = study.advanced_tasks
    if task_id == "06":
        return advanced._sales_ledger(layout, ("Revenue", "Cost"),
                                      [(0, 0, 40, 5), (0, 1, 0, 7), (1, 2, 30, 30)])
    if task_id == "07":
        return advanced._sales_ledger(layout, ("Buyer",),
                                      [(0, -2, "R"), (1, 0, "R"), (0, 1, "R"), (1, 2, "N")])
    if task_id == "08":
        # A complete day with no current sales, a missing prior report and an incomplete day.
        return advanced._year_ledger("synthetic", stores, start, [
            (0, 0, 1, 37, 1, 11), (0, 1, 1, None, 1, 9),
            (1, 1, 1, 12, None, None), (1, 2, 0, 71, 1, 14)])
    if task_id == "09":
        return advanced._orders_ledger(layout, [(0, -1, None, 2), (1, 0, 2, 1), (1, 1, 1, 1)])
    if task_id == "10":
        return advanced._same_store_ledger(layout, [(1, 1), (1, 1)],
                                          [(0, 0, 70), (0, 2, -13), (1, -7, 5), (1, 1, 19)])

    calendar = [(date.fromisoformat(start) + timedelta(days=i)).isoformat() for i in range(4)]
    a, b = stores
    x, y, z, later = calendar
    table, fields, values = {
        "01": ("Snapshots", "SnapshotID Entity SnapshotDate Balance",
               [(a, x, 60), (a, y, -12), (b, z, 0)]),
        "02": ("Payments", "PaymentID Entity OrderID OrderDate ReceiptDate Amount",
               [(a, 70, x, x, 13), (a, 70, x, z, 31), (b, 71, y, later, 8)]),
        "03": ("Sales", "LineID Entity SaleDate CustomerID Status",
               [(a, x, "L", "Paid"), (b, x, "L", "Paid"), (a, y, "M", "Paid"), (b, z, None, "Paid")]),
        "04": ("Sales", "LineID Entity SaleDate Revenue",
               [(a, x, 8), (a, y, -5), (b, z, 0), (b, z, 13)]),
        "05": ("Sales", "LineID Entity SaleDate Revenue",
               [(a, x, 40), (b, x, 5), (b, y, 90), (a, z, 0)]),
    }[task_id]
    rows = [dict(zip(fields.split(), (i, *row), strict=True)) for i, row in enumerate(values, 1)]
    return {"entities": stores, "dates": [x, y, z],
            "tables": {"E": [{"Entity": s} for s in stores],
                       "D": [{"Date": d} for d in calendar], table: rows}}


def _repeat(task_id, rows, entities, dates):
    """Add a second purchase on a new store or day, keeping the counted buyer set fixed."""
    current = [r for r in rows if r["SaleDate"] in dates]
    if task_id == "03":
        paid = [r for r in current if r["Status"] == "Paid" and r["CustomerID"] is not None]
        seen = {(r["CustomerID"], r["Entity"]) for r in paid}
        return next(dict(r, Entity=store) for r in paid for store in entities
                    if (r["CustomerID"], store) not in seen)
    prior = {r["Buyer"] for r in rows if r["SaleDate"] < min(dates)}
    seen = {(r["Buyer"], r["SaleDate"]) for r in current}
    return next(dict(r, SaleDate=day) for r in current if r["Buyer"] in prior
                for day in dates if (r["Buyer"], day) not in seen)


def _irrelevant(task_id, tables, entities, dates):
    """Return a single new fact. Any required dimension member exists in both views."""
    if task_id == "02":
        payments = tables["Payments"]
        return {"PaymentID": max(r["PaymentID"] for r in payments) + 1,
                "OrderID": max(r["OrderID"] for r in payments) + 1,
                "Entity": entities[0], "OrderDate": dates[0],
                "ReceiptDate": max(r["Date"] for r in tables["D"]), "Amount": 17}
    if task_id == "03":
        return {"Entity": entities[0], "SaleDate": dates[0], "CustomerID": "Unpaid", "Status": "Void"}
    if task_id == "07":
        future = (date.fromisoformat(max(dates)) + timedelta(days=1)).isoformat()
        if future not in {r["Date"] for r in tables["D"]}:
            tables["D"].append({"Date": future})
        return {"Store": entities[0], "SaleDate": future, "Buyer": "Future"}
    # In the screen both stores already have prior sales, but one was not open
    # throughout both windows. The synthetic ledger has an idle prior window.
    ineligible = [r["Store"] for r in tables["TradingStatus"] if not r["OpenFull"]]
    if ineligible:
        return {"Store": ineligible[0], "SaleDate": dates[0], "Revenue": 25}
    prior = [r["Date"] for r in tables["D"] if r["WindowName"] == "Prior"]
    active = {r["Store"] for r in tables["Sales"] if r["SaleDate"] in prior}
    store = next(s for s in entities if s not in active)
    return {"Store": store, "SaleDate": prior[0], "Revenue": 25}


def cases(task_id, source):
    """Return independent fixtures in a stable order, each with a named input transformation."""
    if task_id not in _PARTITIONS:
        raise ValueError("Unknown indicator.")
    if source == "screen":
        task = next(t for t in study.task_list() if t["id"] == task_id)
        ledger = next(s for s in task["ledgers"] if s["id"] == source)
    elif source == "synthetic":
        ledger = _synthetic(task_id)
    else:
        raise ValueError("Expected screen or synthetic.")
    entities, dates, tables = ledger["entities"], ledger["dates"], ledger["tables"]
    full = {"entities": entities, "dates": dates}
    result = []
    for law, axis in _PARTITIONS[task_id]:
        result.append({"axiom": law, "tables": tables, "union": full,
                       "a": {**full, axis: full[axis][:1]}, "b": {**full, axis: full[axis][1:]}})

    if task_id == "09":
        result.append({"axiom": "cutoff_invariance", "tables": tables,
                       "left": {**full, "dates": [max(dates)]}, "right": full})
    if task_id != "10":
        idle = "Dormant"
        expanded = {**tables, "E": [*tables["E"], {"Entity": idle}]}
        result.append({"axiom": "idle_member_invariance", "tables": expanded,
                       "left": full, "right": {**full, "entities": [*entities, idle]}})

    def append_fact(law, before, new):
        after = deepcopy(before)
        if task_id == "02":
            after["Payments"].append(new)
        else:
            sales = after["Sales"]
            if law == "line_split_invariance":
                sales[0]["Revenue"] -= new["Revenue"]
            sales.append(dict(new, LineID=max(r["LineID"] for r in sales) + 1))
        result.append({"axiom": law, "tables": before, "right_tables": after,
                       "left": full, "right": deepcopy(full)})

    if task_id in {"03", "07"}:
        append_fact("duplicate_buyer_invariance", tables, _repeat(task_id, tables["Sales"], entities, dates))
    if task_id == "04":
        first = tables["Sales"][0]
        append_fact("line_split_invariance", tables, dict(first, Revenue=first["Revenue"] // 2))
    if task_id in {"02", "03", "07", "10"}:
        before = deepcopy(tables)
        append_fact("irrelevant_row_invariance", before, _irrelevant(task_id, before, entities, dates))
    return [deepcopy(case) for case in result]
