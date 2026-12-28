"""Development fixtures. The row checks are independent scoring instruments."""
from context_axioms import IDLE, ADD


def model(name):
    def link(column, dimension, key):
        return dict(fromTable="Sales", fromColumn=column, toTable=dimension, toColumn=key)

    # Sparse, but legal, nulls. Unlisted non-key fields use the sampler's defaults.
    domains = {"Buyer": [None, *(f"B{i}" for i in range(1, 32))]}
    if name == "restricted":
        domains["Status"] = ["Pending", "Void"]
    return dict(schema={"E": {"Entity": "string"}, "D": {"Date": "dateTime"},
                        "Sales": {"ID": "int64", "Store": "string", "SaleDate": "dateTime",
                                  "Status": "string", "Amount": "int64", "Buyer": "string"}},
                measure_table="Sales", keys={"Sales": "ID"}, domains={"Sales": domains},
                relationships=[link("Store", "E", "Entity"), link("SaleDate", "D", "Date")],
                axioms=[IDLE, ADD])


# Distinct failure mechanisms keep the panel from rewarding a single context trap.
# In the last fixture neither generator can make a row qualify.
CASES = {
    "amount": ("Sales[Amount] > 10000", "single", lambda r: r["Amount"] > 10000),
    "status": ('Sales[Status] = "Paid"', "clear", lambda r: r["Status"] == "Paid"),
    "set": ('Sales[Status] IN {"Paid", "Settled"}', "max", lambda r: r["Status"] in ("Paid", "Settled")),
    "date": ("Sales[SaleDate] >= DATE(2026, 7, 1)", "single", lambda r: r["SaleDate"] >= "2026-07-01"),
    "blank": ("ISBLANK(Sales[Buyer])", "clear", lambda r: r["Buyer"] is None),
    "interval": ("Sales[Amount] >= 100 && Sales[Amount] < 500", "max", lambda r: 100 <= r["Amount"] < 500),
    "joint": ('Sales[Amount] > Cutoff && Sales[Status] = "Paid" && NOT ISBLANK(Sales[Buyer])',
              "single", lambda r: r["Amount"] > 10000 and r["Status"] == "Paid" and r["Buyer"] is not None),
    "positive": ("Sales[Amount] > 0", "single", lambda r: r["Amount"] > 0),
    "identified": ("NOT ISBLANK(Sales[Buyer])", "max", lambda r: r["Buyer"] is not None),
    "restricted": ('Sales[Status] = "Paid"', "single", lambda r: r["Status"] == "Paid"),
}


def expression(name, fault):
    where, kind, _ = CASES[name]
    body = (f"CALCULATE(COUNTROWS(Sales), {where}) + 0" if name == "status"
            else f"COUNTROWS(FILTER(Sales, {where})) + 0")
    if fault:
        body = {"single": f"IF(HASONEVALUE(E[Entity]), {body}, 0)",
                "clear": f"CALCULATE({body}, REMOVEFILTERS(E))",
                "max": f"MAXX(VALUES(E[Entity]), CALCULATE({body}))"}[kind]
    if name == "joint":
        return "VAR Cutoff = 10000 RETURN " + body
    return body


def counts(name, case):
    """Count eligible rows by raw store and day, outside the generator and analyzer."""
    match = CASES[name][2]
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    return [sum(match(r) for r in case["tables"]["Sales"]
                if r["Store"] in case[s]["entities"] and r["SaleDate"] in case[s]["dates"]) for s in sides]
