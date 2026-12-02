"""发布给模型的题面、表列和关系，不包含账本或参考答案。"""

import json
from pathlib import Path


def _table(spec):
    result = {}
    for name in spec.split():
        if name.endswith("Date") or name == "Date":
            column_type = "dateTime"
        elif name in {"Store", "CustomerID", "Status", "Kind"}:
            column_type = "string"
        else:
            column_type = "int64"
        result[name] = column_type
    return result


MODELS = [
    ({"Sales": "OrderID Store CustomerID"}, []),
    ({"Sales": "OrderID OrderDate CustomerID Status"}, ["Sales.OrderDate>D.Date"]),
    ({"Sales": "OrderID OrderDate Store CustomerID"}, ["Sales.OrderDate>D.Date"]),
    ({"P": "PaymentID OrderDate ReceiptDate Amount"}, ["P.OrderDate>D.Date", "!P.ReceiptDate>D.Date"]),
    ({"Orders": "OrderID OrderDate OrderAmount", "P": "PaymentID OrderID ReceiptDate Amount"},
     ["Orders.OrderDate>D.Date", "P.OrderID>Orders.OrderID"]),
    ({"P": "PaymentID ReceiptDate Store Amount"}, ["P.ReceiptDate>D.Date"]),
    ({"Sales": "LineID SaleDate Store Revenue Cost"}, ["Sales.SaleDate>D.Date"]),
    ({"L": "LineID PostedDate Kind RevenueAbs CostAbs"}, ["L.PostedDate>D.Date"]),
    ({"Sales": "LineID SaleDate Store Revenue Cost"}, ["Sales.SaleDate>D.Date"]),
    ({"R": "RefundID OrderID RefundDate Status Amount"}, ["R.RefundDate>D.Date"]),
    ({"Orders": "OrderID OrderDate", "R": "RefundID OrderID RefundDate Status Amount"},
     ["Orders.OrderDate>D.Date", "R.OrderID>Orders.OrderID"]),
    ({"Orders": "OrderID OrderDate", "R": "RefundID OrderID RefundDate Status Amount"},
     ["Orders.OrderDate>D.Date", "R.OrderID>Orders.OrderID"]),
]


def public_specs():
    public = json.loads(Path(__file__).with_name("prompts.json").read_text(encoding="utf-8"))
    for item, (tables, rules) in zip(public, MODELS, strict=True):
        schema = {table: _table(cols) for table, cols in tables.items()}
        if rules:
            schema["D"] = {"Date": "dateTime"}
        if item["id"] == "12":
            schema["Cutoff"] = {"Date": "dateTime"}
        relationships = []
        for rule in rules:
            src, dst = rule.lstrip("!").split(">")
            table, col = src.split(".")
            dim, key = dst.split(".")
            relationships.append({"fromTable": table, "fromColumn": col, "toTable": dim, "toColumn": key,
                                  "active": not rule.startswith("!")})
        item.update(schema=schema, relationships=relationships, measure_table=next(iter(tables)))
    return public


def english_specs():
    """English task descriptions for readers. Model runs use the original public_specs()."""
    display = json.loads(Path(__file__).with_name("prompts.en.json").read_text(encoding="utf-8"))
    labels = {item["id"]: item for item in display}
    specs = []
    for task in public_specs():
        label = labels[task["id"]]
        description = label["prompt"]
        lines = [f"Write one DAX measure named [{label['title']}].", description]
        tables = [f"`{name}({', '.join(cols)})`" for name, cols in task["schema"].items()]
        lines.append("Tables: " + ", ".join(tables) + ".")
        if "D" in task["schema"]:
            lines.append("Dates have no time component. The date table D contains every calendar day. All amounts use one currency.")
        for rel in task["relationships"]:
            dimension = f"{rel['toTable']}[{rel['toColumn']}]"
            fact = f"{rel['fromTable']}[{rel['fromColumn']}]"
            state = "Active" if rel["active"] else "Inactive"
            lines.append(f"{state} one-to-many relationship, single-direction: `{dimension} → {fact}`.")
        specs.append({**task, **label, "description": description, "prompt": "\n".join(lines)})
    return specs
