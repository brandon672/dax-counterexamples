"""Enumerate one ledger per orbit of the permitted label permutations.

Trading-day means are invariant to the order of the days, whereas balances
and buyer histories depend on chronology. Customer permutations fix BLANK
because assigning it a buyer ID could change who qualifies for a count.
"""
from functools import lru_cache
from itertools import combinations, combinations_with_replacement, permutations, product

from context_axioms import (ADD, BOUNDS, COUNT, DUPLICATE, IDLE, IRRELEVANT,
                            POOL_CONTRACTS, SPLIT, WEIGHTED, prepare)
from context_native import validate_case
from scenario_common import facts, idle, mutate, pick, triad


ENTITIES = ("A", "B")
BUYERS = ("X", "Y")
DAYS = ("2031-01-01", "2031-01-02", "2031-01-03")
DATES = {"01": DAYS[:2], "03": DAYS[:1], "04": DAYS, "07": DAYS[:2]}
STATUS = ("Paid", "Void")
VALUES = {"01": (0, 1), "03": (*BUYERS, None), "04": (-1, 0, 1), "07": BUYERS}
FIELDS = {"01": "SnapshotID Entity SnapshotDate Balance",
          "03": "LineID Entity SaleDate CustomerID Status",
          "04": "LineID Entity SaleDate Revenue",
          "07": "LineID Store SaleDate Buyer"}
PARTITIONS = {"01": (ADD,), "03": (COUNT,), "04": (BOUNDS, WEIGHTED), "07": (COUNT,)}


def _bounds(tid, m):
    if tid not in DATES or type(m) is not int or m not in range(1, 4):
        raise ValueError("Use 01, 03, 04 or 07 and an integer row bound from 1 to 3.")


def _table(tid):
    return "Snapshots" if tid == "01" else "Sales"


@lru_cache(maxsize=None)
def _atoms(tid):
    axes = [ENTITIES, DATES[tid], VALUES[tid]]
    if tid == "03":
        axes.append(STATUS)
    return tuple(product(*axes))


@lru_cache(maxsize=None)
def _actions(tid):
    """Encode each relabeling as an index map so BLANK and text keys sort together."""
    atoms = _atoms(tid)
    rank = {row: i for i, row in enumerate(atoms)}
    days = permutations(DAYS) if tid == "04" else (DATES[tid],)
    buyers = permutations(BUYERS) if tid in ("03", "07") else (BUYERS,)
    actions = []
    for e, d, b in product(permutations(ENTITIES), days, buyers):
        stores, dates, ids = dict(zip(ENTITIES, e)), dict(zip(DATES[tid], d)), dict(zip(BUYERS, b))
        actions.append(tuple(rank[stores[s], dates[t], ids.get(v, v), *rest]
                             for s, t, v, *rest in atoms))
    return tuple(actions)


def _image(indices, action):
    return tuple(sorted(action[i] for i in indices))


def _normal(tid, indices):
    # The least sorted image identifies the orbit. Sorting preserves duplicate
    # sales, which a set of rows would collapse into one transaction.
    return min(_image(indices, p) for p in _actions(tid))


def _valid(tid, indices):
    return tid != "01" or len({_atoms(tid)[i][:2] for i in indices}) == len(indices)


def _states(tid, m):
    for n in range(m + 1):
        for indices in combinations_with_replacement(range(len(_atoms(tid))), n):
            if _valid(tid, indices):
                yield indices


def _tables(tid, indices):
    return {"E": [{"Entity": s} for s in ENTITIES],
            "D": [{"Date": d} for d in DATES[tid]],
            _table(tid): facts(FIELDS[tid], (_atoms(tid)[i] for i in indices))}


def canonical(tid, tables):
    """Normalize arbitrary labels within the declared dimension and row bounds."""
    _bounds(tid, 3)
    entities = [r["Entity"] for r in tables["E"]]
    dates = [r["Date"] for r in tables["D"]]
    validate_case(tid, {"tables": tables, "left": pick(entities, dates)})
    records = tables[_table(tid)]
    if len(entities) != 2 or sorted(dates) != list(DATES[tid]) or len(records) > 3:
        raise ValueError("Ledger dimensions or row count outside the bounded domain.")
    fields = FIELDS[tid].split()[1:]
    rows = [tuple(r[k] for k in fields) for r in records]
    buyers = {}
    if tid in ("03", "07"):
        labels = {r[2] for r in rows if r[2] is not None}
        if len(labels) > len(BUYERS):
            raise ValueError("Too many customer labels.")
        buyers = dict(zip(sorted(labels), BUYERS))
    stores = dict(zip(sorted(entities), ENTITIES))
    normalized = [(stores[s], d, buyers.get(v, v), *rest) for s, d, v, *rest in rows]
    return _tables(tid, _normal(tid, [_atoms(tid).index(row) for row in normalized]))


def _representatives(tid, m):
    _bounds(tid, m)
    return (state for state in _states(tid, m) if state == _normal(tid, state))


def ledgers(tid, m=2):
    return tuple(_tables(tid, indices) for indices in _representatives(tid, m))


def _subsets(axis):
    for size in range(1, len(axis) + 1):
        yield from combinations(axis, size)


def selections(tid):
    _bounds(tid, 1)
    return tuple(pick(e, d) for e in _subsets(ENTITIES) for d in _subsets(DATES[tid]))


def scope(tid, m=2):
    _bounds(tid, m)
    axes = ["entities", "row IDs"]
    if tid in ("03", "07"):
        axes.append("nonblank customer IDs")
    if tid == "04":
        axes.append("trading dates")
    return {"task": tid, "max_rows": m, "entities": list(ENTITIES), "dates": list(DATES[tid]),
            "buyers": list(BUYERS) if tid in ("03", "07") else [], "nullable_customer": tid == "03",
            "amounts": list(VALUES[tid]) if tid in ("01", "04") else [],
            "statuses": list(STATUS) if tid == "03" else [], "row_types": len(_atoms(tid)),
            "raw_ledgers": sum(1 for _ in _states(tid, m)),
            "canonical_ledgers": sum(1 for _ in _representatives(tid, m)),
            "selections_per_ledger": len(selections(tid)),
            "symmetry": axes, "group_order": len(_actions(tid)),
            "line_ids": "One snapshot per account-day." if tid == "01" else "Repeated facts allowed.",
            "assumption": "Labeled coverage requires invariance to renaming " + ", ".join(axes) + "."}


def _extensions(tid, indices):
    # Canonicalizing the child separately could move an existing sale to
    # another store. Only permutations fixing the parent ledger (its stabilizer)
    # can identify equivalent additions while preserving the before/after link.
    stable = [p for p in _actions(tid) if _image(indices, p) == indices]
    for i, row in enumerate(_atoms(tid)):
        if _valid(tid, (*indices, i)) and i == min(p[i] for p in stable):
            yield dict(zip(FIELDS[tid].split(), (len(indices) + 1, *row), strict=True))


def _splits(tables):
    """Retain the source ID on one half so the reducer can follow the edited row."""
    rows = tables["Sales"]
    for i, row in enumerate(rows):
        for amount in VALUES["04"]:
            second = row["Revenue"] - amount
            if not amount or not second or second not in VALUES["04"]:
                continue
            parts = rows.copy()
            parts[i] = dict(row, Revenue=amount)
            parts.append(dict(row, Revenue=second, LineID=len(rows) + 1))
            yield dict(tables, Sales=parts)


def _proposals(tid, indices, m):
    tables = _tables(tid, indices)
    choices = selections(tid)
    for axis, domain in (("entities", ENTITIES), ("dates", DATES[tid])):
        for choice in choices:
            members = choice[axis]
            for extra in domain:
                if extra not in members:
                    yield idle(tables, choice, axis, extra)
            fixed = choice["dates" if axis == "entities" else "entities"]
            for a in _subsets(members):
                # One orientation per unordered bipartition.
                if members[0] in a and len(a) < len(members):
                    b = [v for v in members if v not in a]
                    for law in PARTITIONS[tid]:
                        yield triad(tables, law, axis, a, b, fixed)
    if len(indices) == m:
        return
    for extra in _extensions(tid, indices):
        for choice in choices:
            if tid in ("03", "07"):
                yield mutate(tables, DUPLICATE, choice, "Sales", extra)
            yield mutate(tables, IRRELEVANT, choice, _table(tid), extra)
    if tid == "04":
        for after in _splits(tables):
            for choice in choices:
                yield {"axiom": SPLIT, "tables": tables, "right_tables": after,
                       "left": choice, "right": choice}


def cases(tid, m=2):
    """Apply the same business preconditions used by the larger search pool."""
    _bounds(tid, m)
    laws = {IDLE, IRRELEVANT, *PARTITIONS[tid]}
    if tid != "01":
        laws.add(SPLIT if tid == "04" else DUPLICATE)
    if set(POOL_CONTRACTS[tid]) != laws:
        raise ValueError("Unaccounted law in bounded scope.")
    for indices in _representatives(tid, m):
        for case in _proposals(tid, indices, m):
            try:
                prepare(tid, case)
            except ValueError:
                continue
            validate_case(tid, case)
            yield case
