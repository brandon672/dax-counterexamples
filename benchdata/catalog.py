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
