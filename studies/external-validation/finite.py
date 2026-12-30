"""Preregistered finite supplement for a directly joined, single-fact star.

Before use, reviewers must establish that row IDs are invisible to the
measure and that these labels, dates, amounts and repeated rows are legal.
Only permutations of physical rows are removed. Both entity labels and
both dates retain their identities throughout the enumeration.
"""
from copy import deepcopy
from itertools import combinations_with_replacement, product

from context_axioms import ADD, IDLE
import probe_schema


_MEMBERS = (("A", "B"), ("2025-01-01", "2025-01-02"))
_AXES = ("entities", "dates")


def _layout(spec):
    model = probe_schema.contract(spec)
    fact = model["measure_table"]
    schema, links = model["schema"], model["relationships"]
    if (len(spec["keys"]) != 1 or spec.get("measures") or "hierarchy" in spec
            or set(spec["axioms"]) != {IDLE, ADD} or len(links) != 2
            or any(len(schema[t]) != 1 for t, _ in model["axes"])
            or any(not r["active"] or r["crossFilteringBehavior"] != "oneDirection" for r in links)):
        raise ValueError("Finite checks require a direct star with both idle and additive laws on both axes.")
    columns = {r["toTable"]: r["fromColumn"] for r in links}
    joins = [columns[t] for t, _ in model["axes"]]
    key = spec["keys"][fact]
    payload = schema[fact].keys() - {key, *joins}
    if len(payload) != 1:
        raise ValueError("Expected exactly one non-key field.")
    amount, = payload
    domain = spec.get("domains", {}).get(fact, {}).get(amount, (0, 1))
    if schema[fact][amount] not in ("int64", "double", "decimal") or not {0, 1}.issubset(domain):
        raise ValueError("The numeric field must admit both zero and one.")
    return model["axes"], fact, key, joins, amount


def _cases(atoms, tables):
    for i, axis in enumerate(_AXES):
        other = _MEMBERS[1 - i]
        occupied = sorted({row[i] for row in atoms})
        for selected in (other[:1], other[1:], other):
            def view(values):
                return {axis: list(values), _AXES[1 - i]: list(selected)}

            if len(occupied) == 1:
                # Even an empty selection of facts can be extended by an idle member.
                yield dict(axiom=IDLE, tables=deepcopy(tables),
                           left=view(occupied), right=view(_MEMBERS[i]))
            elif all(row[1 - i] in selected for row in atoms):
                # Two occupied members imply one row in each part at this bound.
                yield dict(axiom=ADD, tables=deepcopy(tables), a=view(occupied[:1]),
                           b=view(occupied[1:]), union=view(occupied))


def plan(spec):
    """Return 168 idle pairs and 48 unordered additive triads over 44 ledgers."""
    axes, fact, key, joins, amount = _layout(spec)
    atoms = tuple(product(*_MEMBERS, (0, 1)))
    planned = []
    for count in (1, 2):
        for rows in combinations_with_replacement(atoms, count):
            tables = {table: [{col: v} for v in labels]
                      for (table, col), labels in zip(axes, _MEMBERS, strict=True)}
            tables[fact] = [{key: n, joins[0]: e, joins[1]: d, amount: v}
                            for n, (e, d, v) in enumerate(rows, 1)]
            for case in _cases(rows, tables):
                probe_schema.case_binding(spec, case)
                planned.append(case)
    return planned
