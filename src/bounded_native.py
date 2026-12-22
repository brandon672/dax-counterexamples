"""Exhaustive native checks on explicitly bounded multiset representatives."""
from collections import Counter

from context_axioms import TOLERANCE, equal, prepare
from context_bounded import cases, ledgers, scope, selections
from context_native import ENGINE, _read_total, make_request, read_contexts
from context_search import classify
from daxlab import input_hash


def _key(choice):
    return tuple(sorted(choice["entities"])), tuple(sorted(choice["dates"]))


def _coordinates(case):
    sides = ("a", "b", "union") if "union" in case else ("left", "right")
    for side in sides:
        tables = case.get("right_tables", case["tables"]) if side == "right" else case["tables"]
        yield input_hash(tables), _key(case[side])


def _layout(tid, m):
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

    return bounds, choices, tests, grids


def audit_scope(tid, expression, evaluate, *, m=2, calibrate=False):
    return _evaluate_layout(tid, expression, evaluate, _layout(tid, m), calibrate)


def _evaluate_layout(tid, expression, evaluate, layout, calibrate):
    """Apply the same native receipt checks to current and historical grids."""
    cells, digests, versions = {}, [], set()
    grids = layout[-1]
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

    return _summarize(tid, expression, layout, cells, digests, raw, calibrate)


def _panel_request(tid, formulas, view):
    """One physical import, one independent query-scoped measure per frozen formula."""
    req = make_request(tid, "BLANK()", view, calibrate=True)
    req.pop("context_diagnostics")
    table = req["task"]["measure_table"]
    base, = req["queries"]["dimension"]["matrix"]
    body = base.removeprefix("EVALUATE ").removesuffix(" ORDER BY [PairSide]")
    body = body.replace("[Candidate]", "[BoundedCandidate]")
    req["queries"]["dimension"]["matrix"] = [
        f"DEFINE MEASURE '{table}'[BoundedCandidate] = {f['expression']}\n"
        f'EVALUATE ADDCOLUMNS({body}, "FormulaIndex", {i}) ORDER BY [PairSide]'
        for i, f in enumerate(formulas)]
    return req


def audit_panel(tid, formulas, evaluate, *, m=3):
    """Audit the complete panel. Any missing or reordered batch invalidates the run."""
    layout = _layout(tid, m)
    grids = layout[-1]
    maps = [{} for _ in formulas]
    digests, versions = [], set()
    for number, (key, (tables, subset)) in enumerate(grids.items(), 1):
        choices = {f"v{i:03d}": c for i, c in enumerate(subset.values())}
        view = {"tables": tables, **choices}
        request = _panel_request(tid, formulas, view)
        raw = evaluate(request)
        result = raw["result"]
        matrix = result["axes"]["dimension"]["matrix"]
        if (raw["input_sha256"] != input_hash(request) or result["engine"] != ENGINE
                or not result["version"] or result["definition_error"] is not None
                or matrix["errors"] or len(matrix["rows"]) != len(choices) * len(formulas)
                or result["axes"]["dimension"]["scalar"] != {"rows": [], "errors": []}):
            raise ValueError(f"Invalid native panel {tid}, state {number}: {matrix['errors']}")
        versions.add(result["version"])
        digests.append(input_hash(raw))
        rows = iter(matrix["rows"])
        for index, cells in enumerate(maps):
            for side, choice in choices.items():
                row = next(rows)
                if type(row["FormulaIndex"]) is not int or row["FormulaIndex"] != index:
                    raise ValueError("Reordered bounded formula batch.")
                cells[key, _key(choice)] = _read_total(tid, view, side, row, True, False)
        if getattr(evaluate, "session", None) and (number == 1 or number % 40 == 0 or number == len(grids)):
            print(f"Bounded {tid}: {number}/{len(grids)} ledgers", flush=True)
    if len(versions) != 1:
        raise ValueError("Mixed engine versions in bounded panel.")
    return [_summarize(tid, f["expression"], layout, cells, digests, raw, True)
            for f, cells in zip(formulas, maps, strict=True)]


def _summarize(tid, expression, layout, cells, digests, raw, calibrate):
    bounds, choices, tests, grids = layout
    failures, frequencies, totals = {}, Counter(), Counter()
    violated = Counter()
    for case in tests:
        law = prepare(tid, case)
        observations = [cells[coord] for coord in _coordinates(case)]
        verdict = classify(law, observations, calibrate=calibrate)
        state = verdict["state"]
        frequencies[law.name] += 1
        totals[state] += 1
        if state == "metamorphic_violation":
            violated[law.name] += 1
        if state in ("metamorphic_violation", "oracle_only_discrepancy"):
            failures.setdefault(state, case)

    errors = sum(row["error"] for row in cells.values())
    eps = TOLERANCE if tid == "04" else 0
    wrong = sum(not row["error"] and not equal(row["actual"], row["expected"], eps)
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
            "verdicts": dict(totals), "violations": dict(violated), "scope": bounds}
