"""Prioritize paired checks using the candidate expression alone.

Scores are ordinal hints, never verdicts. We inspect complete calls and simple
outer VAR bindings. Tabular still owns syntax, name resolution and evaluation.
"""
from dataclasses import dataclass

from feedback_rules import LEXEMES, _name


@dataclass(frozen=True)
class _Call:
    name: str
    start: int
    stop: int
    args: tuple[tuple[int, int], ...]


def _calls(tokens):
    """Yield inside-out call spans in token coordinates, skipping incomplete calls."""
    stack = []
    for index, (kind, text) in enumerate(tokens):
        if kind != "symbol":
            continue
        if text in ("(", "{"):
            stack.append((index, [index + 1]))
        elif stack and text in (",", ";"):
            stack[-1][1].append(index + 1)
        elif stack and text in (")", "}"):
            opening, starts = stack.pop()
            if tokens[opening][1] != ("(" if text == ")" else "{"):
                stack.clear()
                continue
            if text == ")" and opening and tokens[opening - 1][0] == "word":
                ends = [s - 1 for s in starts[1:]] + [index]
                args = tuple(zip(starts, ends)) if opening + 1 != index else ()
                yield _Call(tokens[opening - 1][1], opening - 1, index + 1, args)


def _features(expression):
    tokens = [(m.lastgroup, _name((m.lastgroup, m.group())).upper())
              for m in LEXEMES.finditer(expression) if m.lastgroup not in {"space", "comment"}]
    # Only a direct assignment of a complete call is a usable alias. Do not
    # attribute a later arithmetic expression or an iterator's VAR to this name.
    aliases = {}
    bound = {}
    depth = 0
    for i, token in enumerate(tokens):
        if token in (("symbol", "("), ("symbol", "{")):
            depth += 1
        elif token in (("symbol", ")"), ("symbol", "}")):
            depth -= 1
        elif (depth == 0 and token == ("word", "VAR") and i + 3 < len(tokens)
              and tokens[i + 1][0] == "word" and tokens[i + 2] == ("symbol", "=")):
            bound[i + 3] = tokens[i + 1][1]

    calls = {}
    for call in _calls(tokens):
        first = ""
        if call.args:
            start, stop = call.args[0]
            if stop == start + 2 and tokens[start][0] in {"word", "table"} and tokens[start + 1][0] == "column":
                first = tokens[start][1] + "[" + tokens[start + 1][1] + "]"
            elif stop == start + 1 and tokens[start][0] in {"word", "table"}:
                first = tokens[start][1]
                if tokens[start][0] == "word":
                    first = aliases.get(first, first)
            elif (start, stop) in calls:
                nested, field = calls[start, stop]
                first = f"{nested}({field})" if nested in {"MIN", "VALUES"} else ""
        calls[call.start, call.stop] = (call.name, first)
        if (call.start in bound and call.stop < len(tokens)
                and tokens[call.stop] in (("word", "VAR"), ("word", "RETURN"))):
            aliases[bound[call.start]] = f"{call.name}({first})"
    return set(calls.values())


def prioritize(task_id: str, expression: str, rules: list[str]) -> list[dict]:
    """Return each available rule once, preserving input order for equal scores."""
    calls = _features(expression)
    names = {name for name, _ in calls}
    results = {rule: {"rule": rule, "score": 0, "reasons": []} for rule in rules}

    def hint(rule, strength, reason):
        if rule in results:
            item = results[rule]
            item["score"] = max(item["score"], strength)
            item["reasons"].append(reason)

    if task_id in {"03", "07"}:
        if ("SUMX", "VALUES(E[ENTITY])") in calls:
            hint("repeat_buyer", 3, "SUMX iterates VALUES(E[Entity]). Check buyers shared across stores.")
        if ("COUNTROWS", "SALES") in calls:
            hint("repeat_buyer", 2, "COUNTROWS reads Sales. Check repeated purchases by one buyer.")
    if task_id == "07":
        for fn in ("SELECTEDVALUE", "HASONEVALUE"):
            if (fn, "E[ENTITY]") in calls:
                hint("empty_entity", 3, f"{fn} reads E[Entity]. Add an idle store to the selection.")
        if ("MIN", "SALES[SALEDATE]") in calls:
            hint("first_time_buyer", 2, "MIN reads Sales[SaleDate]. Check a first purchase inside the window.")
        if ("ALL", "SALES") in calls:
            hint("first_time_buyer", 1, "ALL(Sales) changes the purchase history visible to the measure.")
    elif task_id == "03":
        if ("ISBLANK", "MIN(SALES[CUSTOMERID])") in calls and "COUNTROWS" in names:
            hint("unpaid_only", 3, "ISBLANK tests MIN(Sales[CustomerID]) before a row count. Check unpaid IDs.")
        if "COUNTROWS" in names and "COALESCE" not in names:
            hint("unpaid_only", 1, "COUNTROWS appears without COALESCE. Check empty paid sets.")
        if ("DISTINCTCOUNT", "SALES[CUSTOMERID]") in calls:
            hint("blank_customer", 2, "DISTINCTCOUNT reads Sales[CustomerID]. Check a paid row with a blank ID.")
    elif task_id == "01":
        for fn in ("MAX", "LASTDATE"):
            if (fn, "D[DATE]") in calls:
                hint("idle_date", 3, f"{fn} reads D[Date]. Extend the selection past the last report.")
            if (fn, "SNAPSHOTS[SNAPSHOTDATE]") in calls:
                hint("staggered_balance", 3, f"{fn} reads Snapshots[SnapshotDate]. Vary the last date by account.")
        if ("SUM", "SNAPSHOTS[BALANCE]") in calls:
            hint("earlier_snapshot", 1, "SUM reads Snapshots[Balance]. Include a superseded snapshot.")
    return sorted(results.values(), key=lambda item: -item["score"])
