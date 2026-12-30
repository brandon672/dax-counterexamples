"""Conditioned inputs for external stars. The ordinary pool supplies all filter shapes."""
from collections import Counter
from datetime import date
from itertools import cycle, islice, product, zip_longest
from math import floor, ulp

from dax_conditions import evaluate, test
import probe_schema as schema


VERSION = "conditioned-v1"


def _choices(kind, literals, domain, date_key):
    """An explicit domain is exhaustive, even if it excludes every literal."""
    if domain is not None:
        return domain
    if date_key:
        # 20250331 + 1 would leave the valid calendar key space.
        days = []
        for key in literals:
            try:
                days.append(date.fromisoformat(str(key)).isoformat())
            except ValueError:
                continue
        return [int(v.replace("-", "")) for v in _choices("dateTime", days, None, False)]
    values = []
    for v in literals:
        if v is None:
            continue
        if kind == "dateTime" and schema._valid(kind, v):
            d = date.fromisoformat(v)
            values.extend(date.fromordinal(d.toordinal() + delta).isoformat()
                          for delta in (0, -1, 1) if d.toordinal() + delta <= date.max.toordinal())
        elif kind == "int64" and type(v) in (int, float):
            n = floor(v)
            values.extend((n, n - 1, n + 1))
        elif kind == "decimal" and type(v) in (int, float):
            values.extend(round(v + step, 4) for step in (0, -0.0001, 0.0001))
        elif kind == "double" and type(v) in (int, float):
            step = max(1, ulp(v))
            values.extend((v, v - step, v + step))
        else:
            values.append(v)
    if kind == "double":
        # Two strict thresholds can lie less than one unit apart.
        numbers = sorted(set(v for v in literals if type(v) in (int, float)))
        values.extend(a / 2 + b / 2 for a, b in zip(numbers, numbers[1:]))
    values.extend({"string": ["X", "Y", "Z", "Other"], "dateTime": ["2025-06-01"],
                   "double": [1, 0, -1], "int64": [1, 0, -1], "decimal": [1, 0, -1]}[kind])
    return list(dict.fromkeys(v for v in values if schema._valid(kind, v)))


def _patterns(spec, analysis, linked):
    """Factor the row search by column, retaining multiple values per truth vector."""
    atoms = analysis["atoms"]
    fields = {}
    for i, atom in enumerate(atoms):
        table, col = atom["table"], atom["column"]
        if spec["keys"].get(table) != col:
            fields.setdefault((table, col), []).append(i)
    groups = []
    for (table, col), ids in fields.items():
        literals = [v for i in ids for v in atoms[i]["values"]]
        domain = spec.get("domains", {}).get(table, {}).get(col)
        kind = spec["schema"][table][col]
        choices = _choices(kind, literals, domain, linked.get((table, col)) == 1 and kind == "int64")
        patterns = {}
        for v in choices:
            flags = tuple(test(atoms[i], v) for i in ids)
            patterns.setdefault(flags, []).append(v)
        groups.append(dict(sorted(patterns.items(), key=lambda p: -p[0].count(True))))

    def rank(pattern):
        flags = [None] * len(atoms)
        for ids, values in zip(fields.values(), pattern):
            for i, v in zip(ids, values):
                flags[i] = v
        return evaluate(analysis["predicate"], flags) is True, flags.count(True), -flags.count(None)

    # Bounded search for a useful starting row. Only actual generated rows
    # count towards coverage, even if a candidate assignment looked feasible.
    best = max(islice(product(*groups), 512), key=rank)
    positive, opposite, variations = {}, {}, []
    for ref, options, wanted in zip(fields, groups, best):
        positive[ref] = options[wanted]
        alternatives = [flags for flags in options if flags != wanted]
        if alternatives:
            # An ambiguous BLANK comparison is weaker than a known mismatch.
            alternatives.sort(key=lambda f: (f.count(None), -sum(a != b for a, b in zip(f, wanted))))
            opposite[ref] = options[alternatives[0]][0]
            variations.append([{ref: v} for flags in alternatives for v in options[flags]])
    # Rotate the failing field before trying further values on the same field.
    changes = [opposite] + [entry for row in zip_longest(*variations) for entry in row if entry]
    return positive, changes


def _relabel(case, model, dimension, ref, value):
    """Move an entire dimension and every join, including inactive date roles."""
    table, field = model["axes"][dimension]
    axis = ("entities", "dates")[dimension]
    primary = schema._dimension_keys(model)[table]
    source, col = ref
    rows = case["tables"][table]
    old = [r[field] for r in rows]
    first = case["a"] if "a" in case else case["left"]
    pivot = case["tables"][source][0][col] if source != table else first[axis][0]
    if axis == "dates":
        days = list(map(date.fromisoformat, old))
        offset = date.fromisoformat(str(value)) - date.fromisoformat(str(pivot))
        # Keep the six-day window valid at the extrema of the date type.
        offset = max(date(1900, 1, 1) - days[0], min(offset, date.max - days[-1]))
        new = [(v + offset).isoformat() for v in days]
    else:
        # Swapping an existing member prevents duplicates under case folding.
        new = [value if v == pivot else pivot if v.casefold() == value.casefold() else v for v in old]
    labels = dict(zip(old, new))
    joins = {}
    for row, v in zip(rows, new):
        key = schema._join_value(v, field, primary)
        joins[row[primary]] = key
        row[field], row[primary] = v, key
    for link in model["relationships"]:
        if link["toTable"] == table:
            fk = link["fromColumn"]
            for row in case["tables"][link["fromTable"]]:
                row[fk] = joins[row[fk]]
    for side in ("a", "b", "union") if "union" in case else ("left", "right"):
        case[side][axis] = [labels[v] for v in case[side][axis]]


def pool(spec, seed, analysis):
    """Keep the baseline's operator order, filter partitions and fact-row counts."""
    model = schema.contract(spec)
    cases = schema.pool(spec, seed)
    linked = {}
    for dimension, (table, field) in enumerate(model["axes"]):
        linked[table, field] = dimension
        for link in model["relationships"]:
            if link["toTable"] == table:
                linked[table, link["toColumn"]] = dimension
                linked[link["fromTable"], link["fromColumn"]] = dimension
    targets, changes = _patterns(spec, analysis, linked)
    if not targets:
        return cases
    anchors = [[ref for ref in targets if linked.get(ref) == dim] for dim in (0, 1)]
    free = [ref for ref in targets if ref not in linked]
    visits = Counter()
    exceptions = cycle(changes)
    mutations = cycle(changes)
    for i, (op, case) in enumerate(cases):
        token = op, case["axiom"]
        occurrence = visits[token]
        visits[token] += 1
        # The ordinary pool reserves the first row for each arm. Keep these
        # aligned on most probes, then vary the remaining rows independently.
        reserved = 2 if "union" in case else 1
        main = next(exceptions) if occurrence % 4 == 3 else {}
        for dimension, refs in enumerate(anchors):
            if refs:
                ref = refs[i % len(refs)]
                choices = targets[ref]
                _relabel(case, model, dimension, ref, main.get(ref, choices[i % len(choices)]))
        for table, rows in case["tables"].items():
            cols = [ref for ref in free if ref[0] == table]
            if cols:
                for j, row in enumerate(rows):
                    change = main if j < reserved else next(mutations)
                    for ref in cols:
                        values = targets[ref]
                        row[ref[1]] = change.get(ref, values[(i + j) % len(values)])
        schema.law(spec, case)
    return cases
