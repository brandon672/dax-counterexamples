"""Exhaustive native checks on explicitly bounded multiset representatives."""
from collections import Counter

from context_axioms import equal, prepare
from context_bounded import cases, ledgers, scope, selections
from context_native import make_request, read_contexts
from context_search import classify
from daxlab import input_hash


def _key(choice):
    return tuple(sorted(choice["entities"])), tuple(sorted(choice["dates"]))


def _coordinates(case):
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    for side in sides:
        tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
        yield input_hash(tables), _key(case[side])


def audit_scope(tid, expression, evaluate, *, m=2, calibrate=False):
    """Batch all selections of one physical state in a single native request.

    Keep the actual appended state. Re-canonicalizing it independently could
    rename the buyer or store on just one side of the transition.
    """
    bounds = scope(tid, m)
    choices = selections(tid)
    tests = list(cases(tid, m))
    grids = {input_hash(t): (t, {_key(c): c for c in choices}) for t in ledgers(tid, m)}
    for case in tests:
        if "right_tables" in case:
            after = case["right_tables"]
            _, subset = grids.setdefault(input_hash(after), (after, {}))
            subset[_key(case["right"])] = case["right"]

    cells, digests, versions = {}, [], set()
    for key, (tables, subset) in grids.items():
        view = {"tables": tables, **{f"v{i:03d}": c for i, c in enumerate(subset.values())}}
        request = make_request(tid, expression, view, calibrate=calibrate)
        raw = evaluate(request)
        batch = read_contexts(tid, expression, view, raw, calibrate=calibrate)
        versions.add(raw["result"]["version"])
        digests.append(input_hash(raw))
        for choice, cell in zip(subset, batch, strict=True):
            cells[key, choice] = cell
    if len(versions) != 1:
        raise ValueError("Mixed native engine versions.")

    failures, frequencies, totals = {}, Counter(), Counter()
    for case in tests:
        law = prepare(tid, case)
        observations = [cells[coord] for coord in _coordinates(case)]
        verdict = classify(law, observations, calibrate=calibrate)
        state = verdict["state"]
        frequencies[law.name] += 1
        totals[state] += 1
        if state in ("metamorphic_violation", "oracle_only_discrepancy"):
            failures.setdefault(state, case)

    errors = sum(row["error"] for row in cells.values())
    wrong = sum(not row["error"] and not equal(row["actual"], row["expected"], 0)
                for row in cells.values()) if calibrate else None
    witness = failures.get("metamorphic_violation") or failures.get("oracle_only_discrepancy")
    if "metamorphic_violation" in failures:
        status = "violation"
    elif wrong:
        status = "oracle_only_discrepancy"
    elif errors:
        status = "runtime_error"
    else:
        status = "verified"
    n = bounds["canonical_ledgers"]
    counts = {"ledgers": n, "selections": n * len(choices), "laws": len(tests),
              "law_counts": dict(frequencies), "physical_states": len(grids),
              "native_cells": len(cells), "errors": errors, "different": wrong}
    certificate = None
    if status == "verified":
        certificate = {"format": "bounded-certificate-v1", "scope": bounds, "counts": counts,
                       "coverage": "canonical representatives and admissible one-line transitions",
                       "calibrated": calibrate, "formula_sha256": input_hash(expression),
                       "contracts_sha256": input_hash(tests), "engine": raw["result"]["engine"],
                       "version": raw["result"]["version"], "receipts_sha256": input_hash(digests)}
    return {"status": status, "case": witness, "certificate": certificate, "counts": counts,
            "verdicts": dict(totals), "scope": bounds}
