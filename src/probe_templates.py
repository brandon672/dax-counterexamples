"""Starter schemas for Context Probe, built from examples or sampled CSV columns."""
import csv
from datetime import date
from itertools import islice
import json
from math import isfinite
from pathlib import Path
import re

from context_axioms import ADD, IDLE
from probe_schema import contract


def _link(table, column, target, key, active=True):
    link = dict(fromTable=table, fromColumn=column, toTable=target, toColumn=key)
    if not active:
        link["active"] = False
    return link


def templates():
    """Return fresh objects so edits to one draft cannot affect a later session."""
    support = Path(__file__).resolve().parents[1] / "examples" / "custom-schema"
    retail = {
        "schema": {"Stores": {"Store": "string"}, "Calendar": {"Date": "dateTime"},
                   "Sales": {"LineID": "int64", "Store": "string", "SoldOn": "dateTime", "Amount": "double"}},
        "measure_table": "Sales",
        "axes": {"entity": ["Stores", "Store"], "date": ["Calendar", "Date"]},
        "keys": {"Sales": "LineID"},
        "domains": {"Sales": {"Amount": [12.5, 25.0, 40.0, 60.0]}},
        "relationships": [_link("Sales", "Store", "Stores", "Store"),
                          _link("Sales", "SoldOn", "Calendar", "Date")],
        "axioms": [IDLE, ADD],
    }
    # Closing units follow the last recorded snapshot in the selection.
    # Splitting dates and adding both balances would double count stock.
    inventory = {
        "schema": {"Warehouses": {"Site": "string"}, "Calendar": {"Date": "dateTime"},
                   "Stock": {"RowID": "int64", "Site": "string", "AsOf": "dateTime", "Units": "int64"}},
        "measure_table": "Stock",
        "axes": {"entity": ["Warehouses", "Site"], "date": ["Calendar", "Date"]},
        "keys": {"Stock": "RowID"},
        "domains": {"Stock": {"Units": [0, 7, 12, 35]}},
        "relationships": [_link("Stock", "Site", "Warehouses", "Site"),
                          _link("Stock", "AsOf", "Calendar", "Date")],
        "axioms": [IDLE, ADD + "@entity"],
    }
    return [
        dict(id="support", title="Support billing",
             schema=json.loads((support / "model.json").read_text(encoding="utf-8")),
             formula="Net Minutes =\n" + (support / "measure.dax").read_text(encoding="utf-8").strip()),
        dict(id="retail", title="Retail sales", schema=retail,
             formula="Store Revenue =\nIF ( HASONEVALUE ( Stores[Store] ), SUM ( Sales[Amount] ), 0 )"),
        dict(id="inventory", title="Inventory", schema=inventory,
             formula="Closing Units =\nVAR LastDay = MAX ( 'Calendar'[Date] )\n"
                     "RETURN CALCULATE ( SUM ( Stock[Units] ), 'Calendar'[Date] = LastDay )"),
    ]


def _sample(path):
    if not path.is_file():
        raise ValueError(f"Expected a local CSV file at {path}.")
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, strict=True)
            headers = [s.strip() for s in next(rows, [])]
            if not headers or not all(headers) or len({s.casefold() for s in headers}) != len(headers):
                raise ValueError(f"{path.name} needs a header with distinct, nonempty column names.")
            if len(headers) > 24:
                raise ValueError(f"Select at most 24 columns from {path.name}.")
            columns = {name: [] for name in headers}
            for row in islice((row for row in rows if row), 100):
                if len(row) != len(headers):
                    raise ValueError(f"Check the field count in {path.name} at line {rows.line_num}.")
                for name, cell in zip(headers, row):
                    columns[name].append(cell.strip())
            return columns
    except (csv.Error, UnicodeDecodeError) as exc:
        raise ValueError(f"Use a UTF-8, comma-separated CSV for {path.name}.") from exc


def _label(name):
    return re.sub(r"[\s_-]", "", name.casefold())


def _kind(value):
    # Converting a store code such as 004 to an integer would merge it with 4.
    if re.fullmatch(r"[+-]?[0-9]+", value):
        if len(value) <= 20 and not re.match(r"[+-]?0[0-9]", value) and abs(int(value)) < 2**63:
            return "int64"
    elif re.fullmatch(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value):
        if isfinite(float(value)):
            return "double"
    elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            if date.fromisoformat(value).year >= 1900:
                return "dateTime"
        except ValueError:
            pass
    return "string"


def _infer(name, values):
    kinds = {_kind(v) for v in values if v}
    if not kinds and _label(name).endswith(("date", "日期")):
        return "dateTime"
    if len(kinds) == 1:
        return kinds.pop()
    return "double" if kinds == {"double", "int64"} else "string"


def _domain(kind, values):
    # Synthetic values preserve signs and missingness without copying
    # customer names or invoice amounts into a shareable schema.
    if kind == "string":
        hints = ["X", "Y", "Z"][:max(1, len(set(values) - {""}))]
    else:
        scale = 1.5 if kind == "double" else 1
        hints = sorted({(-scale if float(v) < 0 else scale if float(v) > 0 else 0)
                        for v in values if v})
        if len(hints) == 1 and hints[0]:
            hints.append(2 * hints[0])
    return hints + ([None] if "" in values else [])


def _fresh(name, used):
    occupied = {s.casefold() for s in used}
    while name.casefold() in occupied:
        name = "_" + name
    return name


def _entity(fields):
    # Prefer a store over a customer identifier when a sales line has both.
    roles = ("entity", "store", "site", "team", "branch", "warehouse", "shop", "region", "location",
             "门店", "店铺", "团队", "仓库", "account", "customer", "账户", "客户")
    for role in roles:
        for column in fields:
            if re.fullmatch(role + r"(id|key|code|编号)?", _label(column)):
                return column
    return _fresh("Entity", fields)


def from_csv(specs: list[str]) -> dict:
    """Infer a star schema from up to four fact files, using the first date as the active role."""
    if not 1 <= len(specs) <= 4:
        raise ValueError("Supply 1 to 4 fact tables as Table=path.csv.")
    schema, keys, domains, links = {}, {}, {}, []
    for spec in specs:
        table, sep, path = spec.partition("=")
        table = table.strip()
        if not (table and sep and path.strip()) or table.casefold() in {s.casefold() for s in schema}:
            raise ValueError("Use a distinct Table=path.csv for each fact.")
        columns = _sample(Path(path.strip()))
        fields = schema[table] = {name: _infer(name, values) for name, values in columns.items()}
        entity = _entity(fields)
        fields[entity] = "string"
        dates = [c for c, kind in fields.items() if kind == "dateTime"]
        if not dates:
            dates = [_fresh("Date", fields)]
            fields[dates[0]] = "dateTime"
        primary = {"id", "rowid", "lineid", "recordid", "transactionid", _label(table).removesuffix("s") + "id"}
        key = next((c for c, values in columns.items() if _label(c) in primary and fields[c] == "int64"
                    and "" not in values and len(set(map(int, values))) == len(values)), None)
        if key is None:
            key = _fresh("RowID", fields)
            fields[key] = "int64"
        keys[table] = key
        domains[table] = {c: _domain(fields[c], values) for c, values in columns.items()
                          if c not in (key, entity, *dates)}
        links.append((table, entity, "entity", True))
        links.extend((table, c, "date", i == 0) for i, c in enumerate(dates))

    entity_dim, date_dim = _fresh("E", schema), _fresh("D", schema)
    schema[entity_dim], schema[date_dim] = {"Entity": "string"}, {"Date": "dateTime"}
    axes = {"entity": [entity_dim, "Entity"], "date": [date_dim, "Date"]}
    model = dict(schema=schema, measure_table=next(iter(keys)), axes=axes, keys=keys, domains=domains,
                 relationships=[_link(t, c, *axes[axis], active) for t, c, axis, active in links],
                 axioms=[IDLE])
    contract(model)
    return model
