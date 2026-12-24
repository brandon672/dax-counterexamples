"""Build filter changes and partitions for user-defined star schemas."""
from datetime import date, timedelta
from math import isfinite
from random import Random
import re

from context_axioms import ADD, BOUNDS, COUNT, IDLE, Law, TOLERANCE, partition_axis


_AXES = ("entities", "dates")
_DEFAULT = {"entity": ["E", "Entity"], "date": ["D", "Date"]}
_IDLE = ("F1_idle_entity", "F2_idle_date")
_SPLITS = ("F3_entity_split_merge", "F4_date_split_merge")
_TYPES = ("string", "int64", "double", "dateTime")
_LAWS = (IDLE, ADD, COUNT, BOUNDS)
_FIELDS = {"fromTable", "fromColumn", "toTable", "toColumn"}


def _require(flag, message):
    if not flag:
        raise ValueError(message)


def _names(obj, cap, label):
    _require(isinstance(obj, dict) and 1 <= len(obj) <= cap, f"Expected 1 to {cap} {label}.")
    # Names become DAX identifiers. In the PowerShell loader, Keys and Count
    # also collide with members of the OrderedDictionary that holds each row.
    for name in obj:
        _require(isinstance(name, str) and re.fullmatch(r"[^\W\d][\w -]{0,63}", name)
                 and name == name.strip()
                 and name.casefold() not in {"candidate", "psobject", "__proto__", "keys", "count"},
                 f"Invalid or reserved name in {label}.")
    _require(len({n.casefold() for n in obj}) == len(obj), f"Duplicate name in {label}.")


def _valid(kind, value):
    if kind == "int64":
        return type(value) is int and -(2**63) < value < 2**63
    if kind == "double":
        return type(value) in (int, float) and abs(value) <= 1.7976931348623157e308 and isfinite(value)
    if not (isinstance(value, str) and 0 < len(value) <= 96 and value.isprintable() and value == value.strip()):
        return False
    if kind == "dateTime":
        try:
            d = date.fromisoformat(value)
            return d.year >= 1900 and d.isoformat() == value
        except ValueError:
            return False
    return True


def _links(spec, axes):
    schema, keys, links = spec["schema"], spec["keys"], spec["relationships"]
    _require(isinstance(links, list) and 2 <= len(links) <= 32, "Expected 2 to 32 relationships.")
    active, used, normalized = set(), set(), []
    reverse = 0
    for link in links:
        _require(isinstance(link, dict) and _FIELDS <= link.keys()
                 and not link.keys() - _FIELDS - {"active", "crossFilteringBehavior", "direction"}
                 and all(isinstance(link[k], str) for k in _FIELDS),
                 "Each relationship needs fromTable, fromColumn, toTable and toColumn.")
        table, col = link["fromTable"], link["fromColumn"]
        target = (link["toTable"], link["toColumn"])
        _require(table in keys and target in axes and col in schema[table]
                 and col != keys[table] and (table, col) not in used
                 and schema[table][col] == schema[target[0]][target[1]],
                 "Each foreign key must point to a matching dimension axis exactly once.")
        used.add((table, col))
        on = link.get("active", True)
        direction = link.get("crossFilteringBehavior", link.get("direction", "oneDirection"))
        _require(type(on) is bool and direction in ("oneDirection", "bothDirections")
                 and not ("direction" in link and "crossFilteringBehavior" in link),
                 "Use boolean active and oneDirection or bothDirections.")
        if on:
            _require((table, target) not in active, "Multiple active paths to the same axis.")
            active.add((table, target))
            reverse += direction == "bothDirections"
        normalized.append({**{k: link[k] for k in sorted(_FIELDS)},
                           "active": on, "crossFilteringBehavior": direction})
    _require(len(active) == 2 * len(keys), "Each fact needs one active relationship to each axis.")
    # A second fact could see filters returned by the first through a shared
    # dimension. Restricting the return path keeps _visibility a single pass.
    _require(not reverse or (len(keys) == 1 and reverse == 1),
             "Use one active bidirectional relationship in a single-fact star to avoid ambiguous paths.")
    return sorted(normalized, key=lambda r: (r["fromTable"], r["fromColumn"]))


def contract(spec):
    """Validate the probe model and return its tables, axes and normalized relationships."""
    required = {"schema", "measure_table", "keys", "relationships", "axioms"}
    _require(isinstance(spec, dict) and required <= spec.keys()
             and not spec.keys() - required - {"axes", "domains"},
             "Supply schema, measure_table, keys, relationships and axioms. Optional fields are axes and domains.")
    schema, keys = spec["schema"], spec["keys"]
    _names(schema, 6, "tables")
    for name, columns in schema.items():
        _names(columns, 24, f"columns of {name}")
        _require(all(t in _TYPES for t in columns.values()), "Types are string, int64, double and dateTime.")
    axes = spec.get("axes", _DEFAULT)
    _require(isinstance(axes, dict) and axes.keys() == _DEFAULT.keys(), "Define entity and date axes.")
    for role, kind in (("entity", "string"), ("date", "dateTime")):
        ref = axes[role]
        _require(isinstance(ref, list) and len(ref) == 2 and all(isinstance(x, str) for x in ref)
                 and schema.get(ref[0], {}).get(ref[1]) == kind,
                 f"The {role} axis must reference a {kind} column as [table, column].")
    axes = [tuple(axes[k]) for k in ("entity", "date")]
    dims = {t for t, _ in axes}
    _require(len(dims) == 2 and isinstance(keys, dict) and keys
             and keys.keys() == schema.keys() - dims and isinstance(spec["measure_table"], str)
             and spec["measure_table"] in keys, "Name a fact as measure_table and supply keys for all facts.")
    for table, key in keys.items():
        _require(isinstance(key, str) and schema[table].get(key) == "int64",
                 f"Expected a unique int64 row key for {table}.")
    links = _links(spec, axes)
    laws = spec["axioms"]
    _require(isinstance(laws, list) and 1 <= len(laws) <= len(_LAWS)
             and all(a in _LAWS for a in laws) and len(set(laws)) == len(laws),
             "Choose distinct supported axioms from " + ", ".join(_LAWS) + ".")
    domains = spec.get("domains", {})
    _require(isinstance(domains, dict) and domains.keys() <= keys.keys(), "Give domains by fact table.")
    for table, hints in domains.items():
        foreign = {r["fromColumn"] for r in links if r["fromTable"] == table}
        _require(isinstance(hints, dict) and hints.keys() <= schema[table].keys() - foreign - {keys[table]},
                 "Only fact columns other than row and foreign keys accept domain hints.")
        for col, values in hints.items():
            _require(isinstance(values, list) and 1 <= len(values) <= 32
                     and all(v is None or _valid(schema[table][col], v) for v in values),
                     f"Expected 1 to 32 typed domain values for {table}[{col}].")
            _require(len({v.casefold() if isinstance(v, str) else v for v in values}) == len(values),
                     f"Duplicate domain value in {table}[{col}].")
    return dict(schema=schema, measure_table=spec["measure_table"], axes=axes, relationships=links)


def _visibility(model, keys, tables, choice):
    """Return the effective slicer members and visible row IDs before measure evaluation.

    With a bidirectional store link, filtering the calendar can hide a selected
    store if it has no transactions on those dates. The slicer selection alone
    would then overstate the set of stores visible to VALUES.
    """
    links = [r for r in model["relationships"] if r["active"]]
    dimensions = {table: choice[axis] for (table, _), axis in zip(model["axes"], _AXES)}
    effective = dict(choice)
    visible = {}
    for fact, key in keys.items():
        paths = [r for r in links if r["fromTable"] == fact]
        rows = [row for row in tables[fact]
                if all(row[r["fromColumn"]] in dimensions[r["toTable"]] for r in paths)]
        visible[fact] = sorted(row[key] for row in rows)
        for r in paths:
            if r["crossFilteringBehavior"] == "bothDirections":
                axis = _AXES[model["axes"].index((r["toTable"], r["toColumn"]))]
                reached = {row[r["fromColumn"]] for row in rows}
                effective[axis] = [v for v in choice[axis] if v in reached]
    return effective, visible


def effective(spec, tables, choice):
    return _visibility(contract(spec), spec["keys"], tables, choice)[0]


def visible(spec, tables, choice):
    return _visibility(contract(spec), spec["keys"], tables, choice)[1]


def _validate_rows(spec, model, tables):
    schema, keys = model["schema"], spec["keys"]
    _require(isinstance(tables, dict) and tables.keys() == schema.keys(), "Incomplete physical schema.")
    for table, columns in schema.items():
        rows = tables[table]
        _require(isinstance(rows, list) and len(rows) <= 64, "Invalid table size.")
        domains = spec.get("domains", {}).get(table, {})
        for row in rows:
            _require(isinstance(row, dict) and row.keys() == columns.keys(), "Incomplete row schema.")
            for col, kind in columns.items():
                value = row[col]
                _require((value is None and None in domains.get(col, []) or _valid(kind, value))
                         and (col not in domains or value in domains[col]), f"Invalid {table}[{col}].")
        key = keys.get(table) or dict(model["axes"])[table]
        ids = [row[key].casefold() if isinstance(row[key], str) else row[key] for row in rows]
        _require(len(set(ids)) == len(ids), f"Duplicate key in {table}.")
    members = {table: {row[field] for row in tables[table]} for table, field in model["axes"]}
    for link in model["relationships"]:
        _require(all(row[link["fromColumn"]] in members[link["toTable"]]
                     for row in tables[link["fromTable"]]), "Orphan foreign key.")
    return {axis: members[name] for axis, (name, _) in zip(_AXES, model["axes"])}


def law(spec, case):
    """Check the law's preconditions, since a deletion can empty one side of a partition."""
    model = contract(spec)
    _require(isinstance(case, dict) and case.get("axiom") in spec["axioms"], "Undeclared axiom.")
    name = case["axiom"]
    sides = ("left", "right") if name == IDLE else ("a", "b", "union")
    _require(case.keys() == {"tables", "axiom", *sides}, "Invalid case shape.")
    tables = case["tables"]
    members = _validate_rows(spec, model, tables)
    for side in sides:
        view = case[side]
        _require(isinstance(view, dict) and view.keys() == members.keys(), "Invalid filter axes.")
        for axis, allowed in members.items():
            values = view[axis]
            _require(isinstance(values, list) and values and all(isinstance(v, str) and v in allowed for v in values)
                     and len(set(values)) == len(values), "Select distinct, nonempty dimension members.")
    if name == IDLE:
        new = [(axis, v) for axis in _AXES for v in set(case["right"][axis]) - set(case["left"][axis])]
        _require(len(new) == 1 and all(set(case["left"][axis]) <= set(case["right"][axis]) for axis in _AXES),
                 "Extend one filter by one idle member.")
        axis, extra = new[0]
        target = model["axes"][_AXES.index(axis)][0]
        # A measure can activate a different date role with USERELATIONSHIP.
        # An idle date must therefore be absent even under inactive links.
        for link in model["relationships"]:
            if link["toTable"] == target:
                _require(all(row[link["fromColumn"]] != extra for row in tables[link["fromTable"]]),
                         "An idle member cannot appear under any relationship.")
    else:
        partition_axis(*(case[s] for s in sides))
        if name != COUNT:
            for side in ("a", "b"):
                _require(all(_visibility(model, spec["keys"], tables, case[side])[1].values()),
                         "Each numeric partition needs visible rows in every fact.")
    return Law(name, tolerance=TOLERANCE)


def _fixture(spec, model, rng, index, variant, name, axis, legacy_calendar):
    """Reserve a row per part in every fact so that both parts survive the outer filters."""
    if legacy_calendar:
        # External v1 receipts identify requests by their exact dates.
        first = date(2031, 1, 1) + timedelta(days=index * 21 + rng.randrange(10))
    else:
        # Independent six-day windows can overlap. The last ends by 31 December.
        first = date(2025, 1, 1) + timedelta(days=index * 5 + rng.randrange(5))
    dates = [(first + timedelta(days=d)).isoformat() for d in range(6)]
    entities = list("ABCDE")
    split = name != IDLE
    e_count = 1 + (split and axis == "entities") + variant % 3
    d_count = 1 + (split and axis == "dates") + (variant // 2) % 3
    selected = dict(entities=entities[:e_count], dates=dates[1:d_count+1])
    extra = "E" if axis == "entities" else dates[-1 if variant % 2 else 0]
    available = {table: [v for v in values if split or v != extra]
                 for (table, _), values in zip(model["axes"], (entities, dates))}
    case = {"axiom": name}
    if split:
        n = rng.randrange(1, len(selected[axis]))
        part = dict(selected, **{axis: selected[axis][:n]})
        other = dict(selected, **{axis: selected[axis][n:]})
        case.update(a=part, b=other, union=selected)
        anchors = [part, other]
    else:
        case.update(left=selected, right=dict(selected, **{axis: [*selected[axis], extra]}))
        anchors = [selected]

    hints = spec.get("domains", {})
    defaults = {"string": ["X", "Y", "Z"], "dateTime": dates,
                "int64": [-1, 0, 1, 2, 5], "double": [-1.5, 0.0, 1.0, 2.5]}

    def record(table, fields):
        for field, kind in sorted(model["schema"][table].items()):
            if field not in fields:
                domain = hints.get(table, {}).get(field, defaults[kind])
                fields[field] = rng.choice(domain)
        return fields

    tables = {table: [record(table, {field: value}) for value in values]
              for (table, field), values in zip(model["axes"], (entities, dates))}
    for table, key in sorted(spec["keys"].items()):
        links = [r for r in model["relationships"] if r["fromTable"] == table]
        rows = []
        for i in range(len(anchors) + variant % 5 + rng.randrange(3)):
            row = {key: i + 1}
            # Rows outside the selection can become visible if DAX clears a filter.
            choice = anchors[i] if i < len(anchors) else rng.choice((selected, selected, None))
            for link in links:
                target = link["toTable"]
                domain = available[target]
                if choice and link["active"]:
                    ref = (target, link["toColumn"])
                    domain = choice[_AXES[model["axes"].index(ref)]]
                row[link["fromColumn"]] = rng.choice(domain)
            rows.append(record(table, row))
        tables[table] = rows
    return dict(case, tables=tables)


def pool(spec, seed, *, legacy_calendar=False):
    """Cycle through each law on both axes, varying the ledger on every pass."""
    model = contract(spec)
    _require(type(seed) is int, "Use an integer pool seed.")
    rng = Random(seed)
    result = []
    schedule = [(name, axis) for name in _LAWS if name in spec["axioms"] for axis in _AXES]
    for i in range(72):
        variant, j = divmod(i, len(schedule))
        name, axis = schedule[j]
        case = _fixture(spec, model, rng, i, variant, name, axis, legacy_calendar)
        law(spec, case)
        operators = _IDLE if name == IDLE else _SPLITS
        result.append((operators[_AXES.index(axis)], case))
    return result
