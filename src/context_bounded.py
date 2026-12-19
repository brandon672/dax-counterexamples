"""Finite count ledgers modulo store and buyer bijections.

A scope contains multisets, including empty and repeated lines. Dates and status
are colors, never renamed. Only formulas invariant under both name permutations
and surrogate LineID reassignment inherit a result for the full labeled space.
A name-sensitive expression has been tested on the representatives only.
"""
from copy import deepcopy
from itertools import combinations, combinations_with_replacement, permutations, product
from math import comb

from context_axioms import COUNT, DUPLICATE, IDLE, IRRELEVANT, POOL_CONTRACTS, prepare
from context_native import validate_case
from scenario_common import facts, idle, mutate, pick, triad


ENTITIES = ("A", "B")
BUYERS = ("X", "Y")
DATES = {"03": ("2031-01-01",), "07": ("2031-01-01", "2031-01-02")}
STATUS = ("Paid", "Void")
FIELDS = {"03": "LineID Entity SaleDate CustomerID Status",
          "07": "LineID Store SaleDate Buyer"}


def _bounds(tid, m):
    if tid not in DATES or type(m) is not int or m not in range(1, 4):
        raise ValueError("Use 03 or 07 and an integer row bound from 1 to 3.")


def _atoms(tid):
    axes = [ENTITIES, DATES[tid], BUYERS]
    if tid == "03":
        axes.append(STATUS)
    return tuple(product(*axes))


def _orbit(rows):
    """Enumerate all four bijections on whole ledgers, retaining multiplicity."""
    for stores, buyers in product(permutations(ENTITIES), permutations(BUYERS)):
        entity = dict(zip(ENTITIES, stores))
        buyer = dict(zip(BUYERS, buyers))
        images = tuple(sorted((entity[s], d, buyer[b], *rest) for s, d, b, *rest in rows))
        yield images, entity, buyer


def _representatives(tid, m):
    _bounds(tid, m)
    atoms = _atoms(tid)
    for n in range(m + 1):
        for rows in combinations_with_replacement(atoms, n):
            if rows == min(image for image, _, _ in _orbit(rows)):
                yield rows


def _tables(tid, rows):
    return {"E": [{"Entity": s} for s in ENTITIES],
            "D": [{"Date": d} for d in DATES[tid]],
            "Sales": facts(FIELDS[tid], rows)}


def canonical(tid, tables):
    """Normalize arbitrary labels within the declared dimension and row bounds."""
    _bounds(tid, 3)
    entities = [r["Entity"] for r in tables["E"]]
    dates = [r["Date"] for r in tables["D"]]
    validate_case(tid, {"tables": tables, "left": pick(entities, dates)})
    if len(entities) != len(ENTITIES) or sorted(dates) != list(DATES[tid]) or len(tables["Sales"]) > 3:
        raise ValueError("Ledger dimensions or row count outside the bounded domain.")
    fields = FIELDS[tid].split()[1:]
    rows = [tuple(r[k] for k in fields) for r in tables["Sales"]]
    buyers = {r[2] for r in rows}
    if None in buyers or len(buyers) > len(BUYERS) or any(r[3] not in STATUS for r in rows if tid == "03"):
        raise ValueError("Customer or status outside the bounded domain.")
    store_map = dict(zip(sorted(entities), ENTITIES))
    buyer_map = dict(zip(sorted(buyers), BUYERS))
    normalized = [(store_map[s], d, buyer_map[b], *rest) for s, d, b, *rest in rows]
    return _tables(tid, min(image for image, _, _ in _orbit(normalized)))


def ledgers(tid, m=2):
    """Exactly one sorted physical ledger per multiset orbit."""
    return tuple(_tables(tid, rows) for rows in _representatives(tid, m))


def _subsets(axis):
    return [subset for size in range(1, len(axis) + 1) for subset in combinations(axis, size)]


def selections(tid):
    _bounds(tid, 1)
    return tuple(pick(e, d) for e in _subsets(ENTITIES) for d in _subsets(DATES[tid]))


def scope(tid, m=2):
    _bounds(tid, m)
    atoms = len(_atoms(tid))
    return {"task": tid, "max_rows": m, "entities": list(ENTITIES), "dates": list(DATES[tid]),
            "buyers": list(BUYERS), "statuses": list(STATUS) if tid == "03" else [],
            "row_types": atoms, "raw_ledgers": comb(atoms + m, m),
            "canonical_ledgers": sum(1 for _ in _representatives(tid, m)),
            "selections_per_ledger": len(selections(tid)),
            "symmetry": "Independent store and buyer permutations. Fixed dates and statuses.",
            "line_ids": "Multiset of 0 to max_rows facts. Assign LineID from 1 in canonical order.",
            "assumption": "Labeled coverage requires invariance to store, buyer and LineID renaming."}


def _extensions(tid, rows):
    # Parent and child must share one relabeling. Independently canonicalizing
    # the child could turn an existing buyer into an unrelated new buyer.
    stabilizer = [(entities, buyers) for image, entities, buyers in _orbit(rows) if image == rows]
    for atom in _atoms(tid):
        s, day, b, *rest = atom
        if atom == min((e[s], day, c[b], *rest) for e, c in stabilizer):
            yield dict(zip(FIELDS[tid].split(), (len(rows) + 1, *atom), strict=True))


def _proposals(tid, rows, m):
    tables = _tables(tid, rows)
    choices = selections(tid)
    for axis, members in (("entities", ENTITIES), ("dates", DATES[tid])):
        if len(members) < 2:
            continue
        for choice in choices:
            if len(choice[axis]) == 1:
                extra, = set(members) - set(choice[axis])
                yield idle(tables, choice, axis, extra)
            else:
                # Every axis has at most two members. Orient dates chronologically.
                fixed = choice["dates" if axis == "entities" else "entities"]
                yield triad(tables, COUNT, axis, members[:1], members[1:], fixed)
    if len(rows) < m:
        for extra in _extensions(tid, rows):
            for choice in choices:
                for law in (DUPLICATE, IRRELEVANT):
                    yield mutate(tables, law, choice, "Sales", extra)


def cases(tid, m=2):
    """Every admissible law instance on each ledger and one-line extension orbit."""
    _bounds(tid, m)
    if set(POOL_CONTRACTS[tid]) != {IDLE, COUNT, DUPLICATE, IRRELEVANT}:
        raise ValueError("The bounded enumerator needs to account for the new contract.")
    for rows in _representatives(tid, m):
        for case in _proposals(tid, rows, m):
            try:
                prepare(tid, case)
            except ValueError:
                # For example, the split could change the returning-buyer cohort.
                continue
            validate_case(tid, case)
            yield deepcopy(case)
