"""Answer-independent constructors for full-schema context probes."""
from datetime import date, timedelta
from random import Random

from context_axioms import IDLE


def rng_for(tid, seed):
    return Random(f"context-pool-v1/{tid}/{seed}")


def calendar(start, offsets):
    origin = date.fromisoformat(start)
    return [(origin + timedelta(days=i)).isoformat() for i in offsets]


def facts(fields, rows):
    columns = fields.split()
    return [dict(zip(columns, (i, *row), strict=True)) for i, row in enumerate(rows, 1)]


def pick(entities, dates):
    return {"entities": list(entities), "dates": list(dates)}


def idle(tables, choice, axis, member):
    return {"axiom": IDLE, "tables": tables, "left": choice,
            "right": {**choice, axis: [*choice[axis], member]}}


def triad(tables, law, axis, a, b, fixed):
    other = {"entities": "dates", "dates": "entities"}[axis]
    left, right, shared = list(a), list(b), list(fixed)
    return {"axiom": law, "tables": tables,
            "a": {axis: left, other: shared}, "b": {axis: right, other: shared},
            "union": {axis: left + right, other: shared}}


def mutate(tables, law, choice, table, extra):
    return {"axiom": law, "tables": tables, "left": choice, "right": choice,
            "right_tables": {**tables, table: [*tables[table], extra]}}
