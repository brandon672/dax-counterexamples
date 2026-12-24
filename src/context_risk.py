"""Rank filter changes from DAX call structure and model relationships.

A repeated VAR can expose the same dependency through several branches.
Taking the strongest hint per family keeps such repetition from inflating
its score. Tabular resolves the expression when the probe runs.
"""
from collections import Counter
from dataclasses import dataclass
import re

from feedback_rules import LEXEMES, _name, _ref


IDLE = "idle_dimension_extension"
IDLE_ENTITY = "idle_entity_extension"
IDLE_DATE = "idle_date_extension"
ENTITY = "cross_entity_consolidation"
DATE = "cross_date_consolidation"
EMPTY = "empty_or_filtered_out_scope"
WINDOW = "out_of_window_or_inactive_relation"
GRAIN = "superseded_or_duplicate_grain"
# The pilot combined both axes. Separate scores keep a calendar anchor
# from sending the scheduler after idle stores.
FAMILIES = (IDLE, ENTITY, DATE, EMPTY, WINDOW, GRAIN)
AXIS_FAMILIES = (IDLE_ENTITY, IDLE_DATE, ENTITY, DATE, EMPTY, WINDOW, GRAIN)

_AGGREGATES = {"COUNTROWS", "DISTINCTCOUNT", "SUM", "AVERAGEX", "MAXX"}
_ITERATORS = {"SUMX", "AVERAGEX", "MAXX"}
_MODIFIERS = {"ALL", "ALLEXCEPT", "ALLSELECTED", "REMOVEFILTERS", "KEEPFILTERS"}
_CALCULATIONS = {"CALCULATE", "CALCULATETABLE"}
_ANCHORS = {"MAX", "MIN", "LASTDATE", "FIRSTDATE"}
_LEXER = re.compile(r"(?P<number>\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)|" + LEXEMES.pattern)


@dataclass(frozen=True)
class _Call:
    name: str
    args: tuple


def _parse(text):
    """Group complete calls and parentheses. Strings are opaque, including separators."""
    stack, items = [], []
    for match in _LEXER.finditer(text):
        kind, raw = match.lastgroup, match.group()
        if kind in {"space", "comment"}:
            continue
        if kind == "symbol" and raw in "({":
            name = "{}" if raw == "{" else ""
            if raw == "(" and items and isinstance(items[-1], tuple) and items[-1][0] == "word":
                if items[-1][1] not in {"RETURN", "IN", "VAR"}:
                    name = items.pop()[1]
            stack.append((raw, items, name, []))
            items = []
        elif stack and kind == "symbol" and raw in ",;":
            stack[-1][3].append(tuple(items))
            items = []
        elif kind == "symbol" and raw in ")}":
            if not stack or stack[-1][0] != ("(" if raw == ")" else "{"):
                return ()
            _, parent, name, args = stack.pop()
            if items or args:
                args.append(tuple(items))
            parent.append(_Call(name, tuple(args)))
            items = parent
        else:
            value = _name((kind, raw))
            items.append((kind, value.upper() if kind == "word" else value))
    return tuple(items) if not stack else ()


def _bind(root):
    """Resolve lexical VAR scopes in postorder without expanding repeated subtrees."""
    work, values = [("visit", root, {})], []
    while work:
        step, items, scope = work.pop()
        if step == "assign":
            scope[items] = _Call("", (values.pop(),))
        elif step == "assemble":
            bound = []
            for i, item in enumerate(items):
                if isinstance(item, _Call):
                    item = _Call(item.name, tuple(values.pop() for _ in item.args))
                elif item[0] == "word" and item[1] in scope:
                    if i + 1 == len(items) or not _token(items[i + 1], "column"):
                        item = scope[item[1]]
                bound.append(item)
            values.append(tuple(bound))
        elif items[:1] == (("word", "VAR"),):
            local, bindings = scope.copy(), []
            pos = 0
            while pos < len(items) and items[pos] == ("word", "VAR"):
                if (pos + 3 >= len(items) or not _token(items[pos + 1], "word")
                        or items[pos + 2] != ("symbol", "=")):
                    return ()
                end = next((i for i in range(pos + 3, len(items))
                            if items[i] in (("word", "RETURN"), ("word", "VAR"))), len(items))
                bindings.append((items[pos + 1][1], items[pos + 3:end]))
                pos = end
            if pos == len(items) or items[pos] != ("word", "RETURN"):
                return ()
            work.append(("visit", items[pos + 1:], local))
            for name, value in reversed(bindings):
                work.append(("assign", name, local))
                work.append(("visit", value, local))
        else:
            work.append(("assemble", items, scope))
            # Processing arguments in reverse leaves the first argument on top.
            for item in items:
                if isinstance(item, _Call):
                    work.extend(("visit", arg, scope) for arg in item.args)
    return values.pop()


def _token(item, *kinds):
    return isinstance(item, tuple) and item[0] in kinds


def _unwrap(expr):
    while len(expr) == 1 and isinstance(expr[0], _Call) and expr[0].name == "" and len(expr[0].args) == 1:
        expr = expr[0].args[0]
    return expr


def _same_value(left, right):
    """Testing one aggregate for BLANK offers no protection for a different aggregate."""
    pending, seen = [(left, right)], set()
    while pending:
        a, b = map(_unwrap, pending.pop())
        if a is b or (id(a), id(b)) in seen:
            continue
        seen.add((id(a), id(b)))
        if len(a) != len(b):
            return False
        for x, y in zip(a, b):
            if isinstance(x, _Call) and isinstance(y, _Call):
                if x.name != y.name or len(x.args) != len(y.args):
                    return False
                pending.extend(zip(x.args, y.args))
            elif ((_token(x, "table", "word") and _token(y, "table", "word"))
                  or (_token(x, "column") and _token(y, "column"))):
                if x[1].upper() != y[1].upper():
                    return False
            elif x != y:
                return False
    return True


def _single(expr):
    expr = _unwrap(expr)
    return expr[0] if len(expr) == 1 and isinstance(expr[0], _Call) else None


def _zero(expr):
    expr = _unwrap(expr)
    return len(expr) == 1 and _token(expr[0], "number") and not expr[0][1].strip("0.")


class _Model:
    """Resolve case-insensitive DAX references to the spelling used in the schema."""

    def __init__(self, contract):
        if not isinstance(contract, dict) or set(contract) != {"schema", "measure_table", "axes", "relationships"}:
            raise ValueError("Supply only schema, measure_table, axes and relationships.")
        self.schema = contract["schema"]
        self.tables = {name.upper(): name for name in self.schema}
        self.columns = {(table.upper(), col.upper()): (table, col)
                        for table, columns in self.schema.items() for col in columns}
        self.measure = self.tables[contract["measure_table"].upper()]
        self.axes = {self.column(*axis) for axis in contract["axes"]}
        self.links = []
        for link in contract["relationships"]:
            foreign = self.column(link["fromTable"], link["fromColumn"])
            primary = self.column(link["toTable"], link["toColumn"])
            active = link["active"] if "active" in link else link["isActive"]
            direction = link.get("crossFilteringBehavior", link.get("direction", "oneDirection"))
            self.links.append((foreign, primary, active, direction))
        self.dimensions = {t for t, _ in self.axes} | {to[0] for _, to, _, _ in self.links}
        self.facts = {self.measure} | {fk[0] for fk, _, _, _ in self.links}

    def column(self, table, field):
        return self.columns[table.upper(), field.upper()]

    def dated(self, ref):
        return ref[1] is not None and self.schema[ref[0]][ref[1]].lower() in {
            "date", "datetime", "datetime2", "datetimeoffset"}

    def ref(self, expr):
        expr = _unwrap(expr)
        if not expr or not _token(expr[0], "word", "table"):
            return None
        table = expr[0][1].upper()
        if len(expr) == 2 and _token(expr[1], "column"):
            return self.columns.get((table, expr[1][1].upper()))
        if len(expr) == 1 and table in self.tables:
            return self.tables[table], None
        return None

    def references(self, expr):
        """Collect affected physical tables and columns, including nested predicates."""
        pending, visited, refs = [expr], set(), {}
        while pending:
            part = pending.pop()
            if id(part) in visited:
                continue
            visited.add(id(part))
            for i, item in enumerate(part):
                if isinstance(item, _Call):
                    pending.extend(reversed(item.args))
                elif _token(item, "word", "table"):
                    column = i + 1 < len(part) and _token(part[i + 1], "column")
                    ref = self.ref(part[i:i + (2 if column else 1)])
                    if ref:
                        refs[ref] = None
        return list(refs)

    def grain(self, arg):
        """Follow table-preserving wrappers back to a dimension set or physical fact."""
        while (call := _single(arg)) and call.args:
            if call.name not in {"FILTER", "ADDCOLUMNS", "CALCULATETABLE", "RELATEDTABLE",
                                  "VALUES", "DISTINCT", "ALL", "ALLSELECTED"}:
                return None
            arg = call.args[0]
        return self.ref(arg)


def _label(ref):
    return _ref(*ref) if ref[1] is not None else "'" + ref[0].replace("'", "''") + "'"


def _relationship_hints(model, hint, activations):
    endpoints = Counter((fk[0], target[0]) for fk, target, _, _ in model.links)
    for fk, target, active, direction in model.links:
        path = f"{_label(fk)} to {_label(target)}"
        if not active:
            if frozenset((fk, target)) in activations:
                hint(WINDOW, 2, f"USERELATIONSHIP names the inactive path from {path}.")
            else:
                hint(WINDOW, 3, f"Inactive relationship from {path} has no matching USERELATIONSHIP call.")
        if endpoints[fk[0], target[0]] > 1:
            hint(WINDOW, 2, f"Competing foreign keys connect {path}.")
        if direction.lower() not in {"onedirection", "single", "oneway"}:
            hint(WINDOW, 2, f"Filter direction for {path} is {direction}.")
    for table in sorted(model.facts):
        dates = [col for col in model.schema[table] if model.dated((table, col))]
        if len(dates) > 1:
            hint(WINDOW, 2, "Multiple fact dates can define different windows across " +
                 ", ".join(_ref(table, col) for col in dates) + ".")


def _axis_hints(model, call, hint):
    name, args = call.name, call.args
    ref = model.ref(args[0])
    if ref in model.axes and name in {"SELECTEDVALUE", "HASONEVALUE", "VALUES"}:
        level = 1 if name == "VALUES" else 3
        reason = f"{name} reads external axis {_label(ref)}. Check changes in member count."
        dated = model.dated(ref)
        hint(IDLE_DATE if dated else IDLE_ENTITY, level, reason)
        hint(DATE if dated else ENTITY, level, reason)
    if ref and name in _ANCHORS and len(args) == 1 and model.dated(ref):
        if ref[0] in model.dimensions:
            reason = f"{name} anchors on calendar {_label(ref)}. A selected day may have no facts."
            hint(IDLE_DATE, 3, reason)
            hint(DATE, 2, reason)
        elif ref[0] in model.facts:
            reason = f"{name} anchors on fact date {_label(ref)}. Reporting days can differ across entities."
            hint(ENTITY, 3, reason)
            hint(DATE, 2, reason)
            hint(WINDOW, 1, reason)
    if name in _ITERATORS and (grain := model.grain(args[0])):
        if grain[0] in model.dimensions:
            date_axis = model.dated(grain) or (grain[1] is None and any(
                t == grain[0] and model.dated((t, col)) for t, col in model.axes))
            hint(DATE if date_axis else ENTITY, 3,
                 f"{name} iterates dimension members of {_label(grain)}. Check overlap and weighting.")
        elif grain[0] in model.facts:
            mode = "fact rows" if grain[1] is None else "distinct fact values"
            hint(GRAIN, 3, f"{name} iterates {mode} of {_label(grain)}. Check duplicates and weighting.")
    if name == "COUNTROWS" and ref and ref[0] in model.facts and ref[1] is None:
        hint(GRAIN, 2, f"COUNTROWS counts physical rows of {_label(ref)}.")
    if name in {"SUM", "DISTINCTCOUNT"} and ref:
        hint(GRAIN, 1 if name == "SUM" else 2, f"{name} reads {_label(ref)}. Check repeated keys or observations.")


def _filter_hints(model, call, filtering, hint, activations):
    name, args = call.name, call.args
    if filtering and name in _MODIFIERS:
        refs = model.references((call,))
        scope = ", ".join(map(_label, refs)) or ("all filters" if not args else "a table expression")
        level = 1 if name in {"KEEPFILTERS", "ALLSELECTED"} else 2
        reason = f"{name} modifies {scope} in a calculation filter."
        hint(WINDOW, level, reason)
        if name == "KEEPFILTERS":
            hint(EMPTY, 1, reason)
        for axis in sorted(model.axes):
            if axis in refs or (axis[0], None) in refs or not args:
                hint(DATE if model.dated(axis) else ENTITY, level, reason)
    if name in _CALCULATIONS or name == "FILTER":
        grain = model.grain(args[0]) if name == "FILTER" and args else None
        origin = grain[0] if grain else model.measure
        for arg in args[1:]:
            top = _single(arg)
            while top and top.name == "KEEPFILTERS" and len(top.args) == 1:
                arg = top.args[0]
                top = _single(arg)
            if top and top.name in _MODIFIERS | {"USERELATIONSHIP", "CROSSFILTER"}:
                continue
            refs = model.references(arg)
            tables = {ref[0] for ref in refs}
            if tables - {origin}:
                hint(WINDOW, 2, f"{name} uses a cross-table filter on " + ", ".join(map(_label, refs)) + ".")
    if name in {"USERELATIONSHIP", "CROSSFILTER", "RELATED", "RELATEDTABLE"}:
        refs = [model.ref(arg) for arg in args[:2]]
        scope = ", ".join(_label(r) for r in refs if r) or "an unresolved target"
        detail = ""
        if name in {"USERELATIONSHIP", "CROSSFILTER"} and len(refs) == 2:
            detail = " No matching relationship in the contract."
            for fk, to, active, direction in model.links:
                if set(refs) == {fk, to}:
                    if name == "USERELATIONSHIP":
                        activations.add(frozenset(refs))
                    state = "active" if active else "inactive"
                    detail = f" The contract marks this relationship {state} ({direction})."
                    break
        if name == "CROSSFILTER" and len(args) > 2 and len(args[2]) == 1 and _token(args[2][0], "word"):
            detail += f" Requested direction is {args[2][0][1]}."
        hint(WINDOW, 3 if name == "CROSSFILTER" else 2,
             f"{name} uses {scope}." + detail)


def _inspect(model, root, hint):
    """Follow return paths, keeping BLANK guards local to the value they wrap."""
    pending, seen = [(root, "", False)], set()
    activations = set()
    while pending:
        expr, guard, filtering = pending.pop()
        expr = _unwrap(expr)
        if len(expr) >= 3 and expr[-2] == ("symbol", "+") and _zero(expr[-1:]):
            expr, guard = _unwrap(expr[:-2]), "+ 0"
        for call in expr:
            if not isinstance(call, _Call):
                continue
            name, args = call.name, call.args
            wrapper = guard if len(expr) == 1 else ""
            key = id(call), wrapper, filtering
            if key in seen:
                continue
            seen.add(key)
            if args:
                _axis_hints(model, call, hint)
            _filter_hints(model, call, filtering, hint, activations)
            if name in _AGGREGATES and args:
                if wrapper:
                    hint(EMPTY, 1, f"{name} is wrapped by {wrapper}. Check the empty-set result.")
                else:
                    hint(EMPTY, 2, f"{name} has no local BLANK guard. Check an empty filtered set.")

            guards = [""] * len(args)
            if args and name in {"", "CALCULATE"}:
                guards[0] = wrapper
            if name == "COALESCE" and len(args) > 1:
                guards[0] = "COALESCE to zero" if _zero(args[1]) else "COALESCE"
            if name == "IF" and len(args) >= 2:
                guards[1:] = [wrapper] * (len(args) - 1)
                check = _single(args[0])
                if check and check.name == "ISBLANK" and len(check.args) == 1:
                    tested = _unwrap(check.args[0])
                    local = _single(tested)
                    if local and local.name in {"MIN", "MAX"}:
                        hint(EMPTY, 3, f"IF tests ISBLANK({local.name}(...)) on a local aggregate. "
                             "The filtered result can be empty independently.")
                    if len(args) == 3 and _same_value(args[2], tested):
                        guards[2] = "IF(ISBLANK(...))"
                        # The identical tested expression is visited through its return branch.
                        pending.extend([(args[2], guards[2], filtering), (args[1], wrapper, filtering)])
                        continue
            for i in reversed(range(len(args))):
                inside = i > 0 if name in _CALCULATIONS else filtering
                pending.append((args[i], guards[i], inside))
    return activations


def prioritize(schema_contract, expression, families=None):
    """Rank families by their strongest hint, retaining distinct reasons for inspection."""
    model = _Model(schema_contract)
    results = {family: {"family": family, "score": 0, "reasons": []}
               for family in (FAMILIES if families is None else families)}

    def hint(family, strength, reason):
        if family in (IDLE_ENTITY, IDLE_DATE) and IDLE in results:
            hint(IDLE, strength, reason)
        if family in results:
            item = results[family]
            item["score"] = max(item["score"], strength)
            if reason not in item["reasons"]:
                item["reasons"].append(reason)

    activations = _inspect(model, _bind(_parse(expression)), hint)
    _relationship_hints(model, hint, activations)
    return sorted(results.values(), key=lambda item: -item["score"])
