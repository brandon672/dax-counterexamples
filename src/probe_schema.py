"""Build filter changes and partitions for user-defined star schemas."""
from datetime import date, timedelta
from decimal import Decimal
from math import isfinite
from random import Random
import re

from context_axioms import ADD, BOUNDS, COUNT, IDLE, Law, TOLERANCE, partition_axis


_ROLE = {"entities": "entity", "dates": "date"}
_AXES = tuple(_ROLE)
_DEFAULT = {"entity": ["E", "Entity"], "date": ["D", "Date"]}
_IDLE = ("F1_idle_entity", "F2_idle_date")
_SPLITS = ("F3_entity_split_merge", "F4_date_split_merge")
_TYPES = ("string", "int64", "double", "decimal", "dateTime")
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
    if kind == "decimal":
        if type(value) not in (int, float) or abs(value) >= 922337203685478 or not isfinite(value):
            return False
        amount = Decimal(str(value)).normalize()
        return len(amount.as_tuple().digits) <= 15 and amount.as_tuple().exponent >= -4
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
    targets = {}
    reverse = 0
    for link in links:
        _require(isinstance(link, dict) and _FIELDS <= link.keys()
                 and not link.keys() - _FIELDS - {"active", "crossFilteringBehavior", "direction"}
                 and all(isinstance(link[k], str) for k in _FIELDS),
                 "Each relationship needs fromTable, fromColumn, toTable and toColumn.")
        table, col = link["fromTable"], link["fromColumn"]
        target = (link["toTable"], link["toColumn"])
        # A report filters Calendar[Date] even when the physical relationship
        # joins two integer DateKey columns. All roles must share one lookup key.
        dim, primary = target
        date_key = dim == axes[1][0] and schema[dim].get(primary) == "int64"
        _require(table in keys and (target in axes or date_key) and col in schema[table]
                 and col != keys[table] and (table, col) not in used
                 and schema[table][col] == schema[dim][primary],
                 "Each foreign key must point to a matching dimension axis exactly once.")
        _require(targets.setdefault(dim, primary) == primary, "Use one lookup key per dimension.")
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


def bindings(axioms):
    """Map each law to its public axis names, preserving the original two-axis shorthand."""
    _require(isinstance(axioms, list) and 1 <= len(axioms) <= len(_LAWS),
             "Choose at least one axiom and list each law once.")
    result = {}
    for entry in axioms:
        _require(isinstance(entry, str), "Use an axiom name, optionally followed by @entity or @date.")
        name, separator, role = entry.partition("@")
        _require(name in _LAWS, "Choose a supported axiom from " + ", ".join(_LAWS) + ".")
        _require(not separator or role in _ROLE.values(), "The axis suffix must be @entity or @date.")
        _require(name not in result, f"List {name} once. Omit the suffix to test both axes.")
        result[name] = (role,) if separator else tuple(_ROLE.values())
    return result


def _validated(spec):
    required = {"schema", "measure_table", "keys", "relationships", "axioms"}
    _require(isinstance(spec, dict) and required <= spec.keys()
             and not spec.keys() - required - {"axes", "domains", "query_axioms", "hierarchy", "measures"},
             "Supply schema, measure_table, keys, relationships and axioms. "
             "Optional fields are axes, domains, query_axioms, hierarchy and measures.")
    schema, keys = spec["schema"], spec["keys"]
    _names(schema, 6, "tables")
    for name, columns in schema.items():
        _names(columns, 24, f"columns of {name}")
        _require(all(t in _TYPES for t in columns.values()), "Types are string, int64, double, decimal and dateTime.")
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
    scopes = bindings(spec["axioms"])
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
    model = dict(schema=schema, measure_table=spec["measure_table"], axes=axes, relationships=links)
    if "query_axioms" in spec or "hierarchy" in spec:
        from shape_cases import validate_options
        validate_options(spec, model)
    if "measures" in spec:
        from model_fidelity import validate_measures
        validate_measures(spec)
    return model, scopes


def contract(spec):
    """Project only physical model fields into Tabular and the structural risk scanner."""
    return _validated(spec)[0]


def _dimension_keys(model):
    return {r["toTable"]: r["toColumn"] for r in model["relationships"]}


def _join_value(member, axis, key):
    """Synthesize YYYYMMDD only when a calendar has a separate integer key."""
    return member if axis == key else int(member.replace("-", ""))


def _visibility(model, keys, tables, choice):
    """Return the effective slicer members and visible row IDs before measure evaluation.

    With a bidirectional store link, filtering the calendar can hide a selected
    store if it has no transactions on those dates. The slicer selection alone
    would then overstate the set of stores visible to VALUES.
    """
    links = [r for r in model["relationships"] if r["active"]]
    lookup = _dimension_keys(model)
    roles = {t: role for (t, _), role in zip(model["axes"], _AXES)}
    dimensions = {table: {_join_value(v, field, lookup[table]): v for v in choice[axis]}
                  for (table, field), axis in zip(model["axes"], _AXES)}
    effective = dict(choice)
    visible = {}
    for fact, key in keys.items():
        paths = [r for r in links if r["fromTable"] == fact]
        rows = [row for row in tables[fact]
                if all(row[r["fromColumn"]] in dimensions[r["toTable"]] for r in paths)]
        visible[fact] = sorted(row[key] for row in rows)
        for r in paths:
            if r["crossFilteringBehavior"] == "bothDirections":
                target = r["toTable"]
                reached = {row[r["fromColumn"]] for row in rows}
                effective[roles[target]] = [v for k, v in dimensions[target].items() if k in reached]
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
    lookup = _dimension_keys(model)
    for table, field in model["axes"]:
        key = lookup[table]
        if field != key:
            _require(all(r[key] == _join_value(r[field], field, key) for r in tables[table]),
                     "Calendar keys must match their dates as YYYYMMDD.")
    primary = {t: {row[k] for row in tables[t]} for t, k in lookup.items()}
    for link in model["relationships"]:
        _require(all(row[link["fromColumn"]] in primary[link["toTable"]]
                     for row in tables[link["fromTable"]]), "Orphan foreign key.")
    return {axis: members[name] for axis, (name, _) in zip(_AXES, model["axes"])}


def law(spec, case):
    """Check the law's preconditions, since a deletion can empty one side of a partition."""
    return case_binding(spec, case)[0]


def case_binding(spec, case):
    """Derive the actual axis from the filters, including during reduction and replay."""
    model, scopes = _validated(spec)
    _require(isinstance(case, dict) and isinstance(case.get("axiom"), str)
             and case["axiom"] in scopes, "Undeclared axiom.")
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
        target, field = model["axes"][_AXES.index(axis)]
        idle_key = _join_value(extra, field, _dimension_keys(model)[target])
        # A measure can activate a different date role with USERELATIONSHIP.
        # An idle date must therefore be absent even under inactive links.
        for link in model["relationships"]:
            if link["toTable"] == target:
                _require(all(row[link["fromColumn"]] != idle_key for row in tables[link["fromTable"]]),
                         "An idle member cannot appear under any relationship.")
    else:
        axis = partition_axis(*(case[s] for s in sides))
        if name != COUNT:
            for side in ("a", "b"):
                _require(all(_visibility(model, spec["keys"], tables, case[side])[1].values()),
                         "Each numeric partition needs visible rows in every fact.")
    role = _ROLE[axis]
    _require(role in scopes[name], f"{name} is not declared for the {role} axis.")
    return Law(name, tolerance=TOLERANCE), role


def _fixture(spec, model, rng, index, variant, name, axis, legacy_calendar, *, snapshot):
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
    d_count = 1 if snapshot and name == ADD else 1 + (split and axis == "dates") + (variant // 2) % 3
    selected = dict(entities=entities[:e_count], dates=dates[1:d_count+1])
    # For closing balances, extend beyond the last report first, then before
    # the first report. Unscoped recordings retain their original alternation.
    extend_end = (variant % 2 == 0) if snapshot else (variant % 2 == 1)
    extra = "E" if axis == "entities" else dates[-1 if extend_end else 0]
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
                "int64": [-1, 0, 1, 2, 5], "double": [-1.5, 0.0, 1.0, 2.5],
                "decimal": [-1.25, 0, 1.75, 2.5]}

    def record(table, fields):
        for field, kind in sorted(model["schema"][table].items()):
            if field not in fields:
                domain = hints.get(table, {}).get(field, defaults[kind])
                fields[field] = rng.choice(domain)
        return fields

    lookup = _dimension_keys(model)
    axis_fields = dict(model["axes"])
    roles = {t: role for (t, _), role in zip(model["axes"], _AXES)}
    tables = {}
    for (table, field), values in zip(model["axes"], (entities, dates)):
        key = lookup[table]
        tables[table] = [record(table, {field: v, key: _join_value(v, field, key)}) for v in values]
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
                    domain = choice[roles[target]]
                row[link["fromColumn"]] = _join_value(rng.choice(domain), axis_fields[target], lookup[target])
            rows.append(record(table, row))
        tables[table] = rows
    return dict(case, tables=tables)


def pool(spec, seed, *, legacy_calendar=False):
    """Cycle through declared bindings in the same order used by older recordings."""
    model, scopes = _validated(spec)
    _require(type(seed) is int, "Use an integer pool seed.")
    rng = Random(seed)
    result = []
    schedule = [(name, axis) for name in _LAWS for axis in _AXES if _ROLE[axis] in scopes.get(name, ())]
    # Snapshot balances can add across warehouses on a common day even if
    # the last recorded dates differ in a longer reporting window.
    snapshot = scopes.get(ADD) == ("entity",)
    for i in range(72):
        variant, j = divmod(i, len(schedule))
        name, axis = schedule[j]
        case = _fixture(spec, model, rng, i, variant, name, axis, legacy_calendar, snapshot=snapshot)
        law(spec, case)
        operators = _IDLE if name == IDLE else _SPLITS
        result.append((operators[_AXES.index(axis)], case))
    return result
