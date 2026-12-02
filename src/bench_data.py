"""Business reference calculations from the benchmark's orders and events."""

from datetime import date, timedelta

from benchdata.catalog import public_specs
from benchdata.gold import GOLD
from benchdata.ledgers import materialize


def tasks():
    result = public_specs()
    for spec in result:
        spec["gold"] = GOLD[spec["id"]]
        spec["cases"] = materialize(spec)
    return result


def _divide(numerator, denominator):
    return numerator / denominator if denominator else None


def _margin(rows):
    revenue = sum(r["Revenue"] for r in rows)
    return _divide(revenue - sum(r["Cost"] for r in rows), revenue)


def reference(task_id, case, scope):
    tables = case["tables"]
    filters = {(item["table"],item["column"]): set(item["values"]) for item in scope["filters"]}
    days = filters.get(("D","Date"), {r["Date"] for r in tables.get("D", [])})

    def selected_store(table, rows):
        accepted = filters.get((table,"Store"))
        return [r for r in rows if accepted is None or r["Store"] in accepted]

    if task_id == "01":
        return len({r["CustomerID"] for r in selected_store("Sales", tables["Sales"])})
    if task_id == "02":
        return len({r["CustomerID"] for r in tables["Sales"] if r["OrderDate"] in days
                    and r["Status"]=="Paid" and r["CustomerID"] not in (None,"")})
    if task_id == "03":
        first_day = {}
        for r in tables["Sales"]:
            customer, ordered = r["CustomerID"], r["OrderDate"]
            first_day[customer] = min(first_day.get(customer, ordered), ordered)
        return len({r["CustomerID"] for r in selected_store("Sales",tables["Sales"])
                    if r["OrderDate"] in days and r["OrderDate"]==first_day[r["CustomerID"]]})
    if task_id == "04":
        return sum(r["Amount"] for r in tables["P"] if r["ReceiptDate"] in days)
    if task_id == "05":
        order_ids = {r["OrderID"] for r in tables["Orders"] if r["OrderDate"] in days}
        return sum(r["Amount"] for r in tables["P"] if r["OrderID"] in order_ids)
    if task_id == "06":
        last = max(days)
        return sum(r["Amount"] for r in selected_store("P", tables["P"]) if r["ReceiptDate"] <= last)
    if task_id == "07":
        return _margin([r for r in selected_store("Sales",tables["Sales"]) if r["SaleDate"] in days])
    if task_id == "08":
        totals = {"Sale": [0,0], "Return":[0,0]}
        for r in tables["L"]:
            if r["PostedDate"] in days:
                amounts = totals[r["Kind"]]
                amounts[0] += r["RevenueAbs"]
                amounts[1] += r["CostAbs"]
        revenue, cost = [a-b for a,b in zip(totals["Sale"],totals["Return"])]
        return _divide(revenue-cost, revenue)
    if task_id == "09":
        month_start = date.fromisoformat(min(days)).replace(day=1)
        prior_prefix = (month_start-timedelta(days=1)).isoformat()[:7]
        sales = selected_store("Sales",tables["Sales"])
        current = _margin([r for r in sales if r["SaleDate"] in days])
        prior = _margin([r for r in sales if r["SaleDate"].startswith(prior_prefix)])
        return None if current is None or prior is None else 100*(current-prior)
    if task_id == "10":
        return sum(r["Amount"] for r in tables["R"] if r["Status"]=="Completed" and r["RefundDate"] in days)
    if task_id in ("11","12"):
        orders = {r["OrderID"]:date.fromisoformat(r["OrderDate"]) for r in tables["Orders"] if r["OrderDate"] in days}
        refunded = [r for r in tables["R"] if r["Status"]=="Completed" and r["Amount"]>0 and r["OrderID"] in orders]
        if task_id == "12":
            cutoff, = filters[("Cutoff","Date")]
            end = date.fromisoformat(cutoff)
            orders = {i:d for i,d in orders.items() if (end-d).days >= 30}
            refunded = [r for r in refunded if r["OrderID"] in orders and
                        0 <= (date.fromisoformat(r["RefundDate"]) - orders[r["OrderID"]]).days <= 30]
        return _divide(len({r["OrderID"] for r in refunded}), len(orders))
    raise ValueError(f"Unknown task ID: {task_id}")
