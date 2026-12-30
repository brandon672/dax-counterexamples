"""Recognize simple row conditions for synthetic inputs, without evaluating DAX.

The risk scanner supplies the same call boundaries and lexical VAR bindings.
An atom describes one physical column. A predicate describes one row, so we
cannot conjoin independent filters found in different parts of a measure.
"""
from datetime import date
from math import isfinite
import re

from context_risk import _Call, _LEXER, _Model, _bind, _parse, _single, _token, _unwrap


_REVERSE = {"=": "=", "==": "==", "<>": "<>", "<": ">", ">": "<", "<=": ">=", ">=": "<="}
_BOOLEAN = {"AND", "OR", "NOT", "ISBLANK"}
_GATES = {"HASONEVALUE", "HASONEFILTER", "ISFILTERED", "ISCROSSFILTERED", "ISINSCOPE"}


def test(atom, value):
    """Input-level match. Unknowns include loose BLANK coercion and type mismatches."""
    op, options = atom["op"], atom["values"]
    if op == "ISBLANK":
        return value is None
    if value is None:
        return False if op in ("IN", "==") else None
    if not options or isinstance(value, str) != isinstance(options[0], str):
        return None
    if isinstance(value, str):
        value, options = value.casefold(), [v.casefold() for v in options]
    if op == "IN":
        return value in options
    target = options[0]
    return {"=": value == target, "==": value == target, "<>": value != target,
            "<": value < target, "<=": value <= target, ">": value > target,
            ">=": value >= target}.get(op)


def evaluate(tree, truth_list):
    """Three-valued matching keeps an unknown operand distinct from a failed match."""
    if tree is None:
        return None
    if isinstance(tree, int):
        return truth_list[tree]
    if "not" in tree:
        truth = evaluate(tree["not"], truth_list)
        return None if truth is None else not truth
    op, nodes = next(iter(tree.items()))
    results = [evaluate(child, truth_list) for child in nodes]
    decisive = op == "or"
    return decisive if decisive in results else None if None in results else not decisive


def _bound(text):
    # VAR expressions share subtrees. Bound the expanded walk as well as the
    # source, since even a short chain of doubled references can be expensive.
    for i, match in enumerate(_LEXER.finditer(text)):
        raw = match.group()
        if i > 16384:
            raise ValueError("Condition scan exceeded the token limit.")
        if match.lastgroup in {"string", "column", "table"} and (
                len(raw) < 2 or not raw.endswith({"[": "]"}.get(raw[0], raw[0])) or
                raw[1:-1].count(raw[-1]) % 2):
            raise ValueError("Unterminated string or identifier.")
        if raw.startswith("/*") and not raw.endswith("*/"):
            raise ValueError("Unterminated comment.")
    root = _bind(_parse(text))
    if not root:
        raise ValueError("Unbalanced delimiters or unsupported VAR binding.")
    stack, count = [(root, 0)], 0
    while stack:
        expr, depth = stack.pop()
        count += len(expr) + 1
        if count > 8192 or depth > 48:
            raise ValueError("Condition scan exceeded the expansion or nesting limit.")
        for item in expr:
            if isinstance(item, _Call):
                stack.extend((arg, depth + 1) for arg in item.args)
    return root


def _literal(expr):
    expr = _unwrap(expr)
    call = _single(expr)
    if call and call.name == "DATE" and len(call.args) == 3:
        y, m, d = map(_literal, call.args)
        if all(type(v) is int for v in (y, m, d)) and y >= 1900:
            return date(y, m, d)
    if len(expr) == 2 and expr[0] == ("word", "DT"):
        day = _literal(expr[1:])
        if isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[T ]00:00:00)?", day):
            return date.fromisoformat(day[:10])
    if len(expr) == 1 and _token(expr[0], "string"):
        return expr[0][1][1:-1].replace('""', '"')
    if len(expr) == 2 and expr[0] in (("symbol", "-"), ("symbol", "+")):
        value = _literal(expr[1:])
        if type(value) in (float, int):
            return -value if expr[0][1] == "-" else value
    if len(expr) == 1 and _token(expr[0], "number"):
        raw = expr[0][1]
        number = int(raw) if raw.isdigit() else float(raw)
        if isfinite(number) and -(2**63) < number < 2**63:
            return number
    raise ValueError("Use literal numbers, strings, calendar dates or constant variables.")


def _label(value):
    if isinstance(value, str):
        return '"' + value.replace('"', '""') + '"'
    if isinstance(value, date):
        return 'dt"' + value.isoformat() + '"'
    return str(value)


def _combine(op, nodes):
    return None if not nodes or None in nodes else nodes[0] if len(nodes) == 1 else {op: nodes}


def _split(expr, symbol):
    start = i = 0
    while i < len(expr) - 1:
        if expr[i:i+2] == (("symbol", symbol),) * 2:
            yield expr[start:i]
            start = i = i + 2
        else:
            i += 1
    if start:
        yield expr[start:]


class _Scan:
    def __init__(self, model):
        self.model = _Model(model)
        self.atoms, self.groups, self.issues = [], [], []
        self.incomplete = False

    def issue(self, reason):
        if reason not in self.issues:
            self.issues.append(reason)

    def column(self, expr):
        ref = self.model.ref(expr)
        return ref if ref and ref[1] else None

    def atom(self, ref, op, values):
        if ref is None:
            return self.issue("Expected a qualified physical column.")
        table, column = ref
        kind = self.model.schema[table][column]
        expected = {"dateTime": (date,), "string": (str,), "double": (int, float),
                    "decimal": (int, float), "int64": (int, float)}
        if any(type(v) not in expected.get(kind, ()) for v in values):
            return self.issue(f"Literal type does not match {table}[{column}] ({kind}).")
        if kind == "string" and op in ("<", "<=", ">", ">="):
            return self.issue("String ordering depends on model collation.")
        name = table if table.isidentifier() else "'" + table.replace("'", "''") + "'"
        key = name + "[" + column.replace("]", "]]") + "]"
        rhs = ", ".join(map(_label, values))
        if op == "IN":
            rhs = "{" + rhs + "}"
        atom = dict(table=table, column=column, op=op,
                    values=[v.isoformat() if isinstance(v, date) else v for v in values],
                    text=f"ISBLANK({key})" if op == "ISBLANK" else f"{key} {op} {rhs}")
        if atom not in self.atoms:
            self.atoms.append(atom)
        return self.atoms.index(atom)

    def compare(self, expr):
        for i, token in enumerate(expr):
            if token == ("word", "IN"):
                items = _single(expr[i+1:])
                if not items or items.name != "{}" or not 1 <= len(items.args) <= 64:
                    return self.issue("IN requires a set of 1 to 64 scalar literals.")
                return self.atom(self.column(expr[:i]), "IN", [_literal(x) for x in items.args])
            if _token(token, "symbol") and token[1] in "<>=":
                op = token[1]
                if i + 1 < len(expr) and _token(expr[i+1], "symbol") and op + expr[i+1][1] in _REVERSE:
                    op += expr[i+1][1]
                left, right = expr[:i], expr[i+len(op):]
                ref = self.column(left)
                if not ref:
                    ref, right, op = self.column(right), left, _REVERSE[op]
                if not ref:
                    return self.issue("Comparison requires one qualified physical column.")
                call = _single(right)
                if call and call.name == "BLANK" and not call.args and op == "==":
                    return self.atom(ref, "ISBLANK", [])
                return self.atom(ref, op, [_literal(right)])
        return self.issue("Unsupported row predicate or filter argument.")

    def predicate(self, expr):
        expr = _unwrap(expr)
        for symbol, op in (("|", "or"), ("&", "and")):
            parts = list(_split(expr, symbol))
            if parts:
                return _combine(op, [self.predicate(part) for part in parts])
        call = _single(expr)
        if expr[:1] == (("word", "NOT"),) or call and call.name == "NOT" and len(call.args) == 1:
            child = self.predicate(call.args[0] if call else expr[1:])
            return {"not": child} if child is not None else None
        if call:
            name, args = call.name, call.args
            if name in {"AND", "OR"} and len(args) == 2:
                return _combine(name.lower(), [self.predicate(arg) for arg in args])
            if name == "ISBLANK" and len(args) == 1:
                return self.atom(self.column(args[0]), "ISBLANK", [])
            if name == "KEEPFILTERS" and len(args) == 1:
                return self.predicate(args[0])
            if name == "FILTER" and len(args) == 2:
                inner = _single(args[0])
                if inner and inner.name == "FILTER":
                    return _combine("and", [self.predicate(arg) for arg in args])
                if not self.model.ref(args[0]):
                    self.issue("FILTER source may change row visibility.")
                return self.predicate(args[1])
            self.issue(f"{name} is outside the supported row predicates.")
            if name not in _BOOLEAN and name not in {"KEEPFILTERS", "FILTER"}:
                self.visit_calls(expr)
            return None
        try:
            result = self.compare(expr)
        except (ValueError, OverflowError):
            result = self.issue("Unsupported or invalid literal. Dynamic values and implicit casts are unknown.")
        if result is None:
            # The outer comparison may use an aggregate, yet still contain a
            # direct FILTER condition whose row matches can be sampled.
            self.visit_calls(expr)
        return result

    def group(self, exprs):
        tree = _combine("and", [self.predicate(arg) for arg in exprs])
        # A complete filter elsewhere in the formula cannot stand in for a
        # partially resolved group. A context modifier has no row test of its
        # own, though it still warrants a warning about the outer selection.
        if tree is None and not all((call := _single(arg)) and call.name in {
                "REMOVEFILTERS", "ALL", "ALLEXCEPT", "ALLSELECTED", "USERELATIONSHIP", "CROSSFILTER"
        } for arg in exprs):
            self.incomplete = True
        if tree is not None and tree not in self.groups:
            self.groups.append(tree)

    def visit(self, expr):
        expr = _unwrap(expr)
        call = _single(expr)
        if (expr[:1] == (("word", "NOT"),) or call and call.name in _BOOLEAN
                or any(_token(t, "symbol") and t[1] in "<>=|&" or t == ("word", "IN") for t in expr)):
            self.group([expr])
            return
        self.visit_calls(expr)

    def visit_calls(self, expr):
        for item in expr:
            if not isinstance(item, _Call):
                continue
            name, args = item.name, item.args
            if name in ("CALCULATE", "CALCULATETABLE") and len(args) >= 2:
                self.visit(args[0])
                self.group(args[1:])
            elif name in ("FILTER", "KEEPFILTERS") or name in _BOOLEAN:
                self.group([(item,)])
            elif name == "IF" and args:
                guard = _single(args[0])
                if not guard or guard.name not in _GATES:
                    self.group(args[:1])
                for arg in args[1:]:
                    self.visit(arg)
            else:
                for arg in args:
                    self.visit(arg)


def analyze(model, expression):
    """Return JSON-safe atoms, one row predicate when identifiable, and diagnostics."""
    scan = _Scan(model)
    try:
        scan.visit(_bound(expression))
    except (ValueError, OverflowError, RecursionError) as exc:
        return dict(atoms=[], predicate=None, unsupported=[str(exc)])
    if len(scan.atoms) > 32:
        return dict(atoms=[], predicate=None, unsupported=["More than 32 conditions."])
    if len(scan.groups) > 1:
        scan.issue("Independent predicates have no single joint row condition.")
    if len({a["table"] for a in scan.atoms}) > 1:
        scan.issue("Conditions on different tables have no single joint row condition.")
    joint = (scan.groups[0] if not scan.incomplete and len(scan.groups) == 1
             and len({a["table"] for a in scan.atoms}) == 1 else None)
    return dict(atoms=scan.atoms, predicate=joint, unsupported=scan.issues)
