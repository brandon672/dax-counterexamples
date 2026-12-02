"""Paired, formula-level evaluation of two six-cell screens on account balances."""
from collections import Counter
from itertools import combinations


LEDGERS = ("screen", "audit_a", "audit_b")
LEDGER_LABELS = {"screen": "screening ledger", "audit_a": "Held-out A", "audit_b": "Held-out B"}
STATES = {"pass", "wrong", "candidate_error", "definition_error"}
PAIR_KEYS = ("both", "detail_only", "hierarchy_only", "neither")
BINS = ("0", "1-3", "4-9")


def _coords(cells):
    details = [(c["account"], c["day"]) for c in cells if c["level"] == "detail"]
    stores = Counter(a for a, day in details)
    subtotals = {(c["account"], c["day"]) for c in cells if c["level"] == "subtotal"}
    total = [(c["account"], c["day"]) for c in cells if c["level"] == "total"]
    if (len(cells) != 9 or len(set(details)) != 6 or sorted(stores.values()) != [3, 3]
            or any(not a or not day for a, day in details) or subtotals != {(a, None) for a in stores}
            or total != [(None, None)] or any(c["state"] not in STATES for c in cells)):
        raise ValueError("Expected 6 distinct account-days, 2 subtotals and 1 total per ledger.")
    return sorted(cells, key=lambda c: (("detail", "subtotal", "total").index(c["level"]),
                                        c["account"] or "", c["day"] or ""))


def _candidate(record, selected):
    row = {k: record[k] for k in ("id", "model", "variant")}
    row.update(status="unextractable", detail_pass=None, hierarchy_pass=None, audit_fails=None,
               screen_cells=[], screen_errors=[], audit_counts={}, boundary={}, first_audit_failure=None)
    if not record["results"]:
        if record["expression"]:
            raise ValueError("Missing native records for extracted expression.")
        return row
    if not record["expression"] or set(record["results"]) != set(LEDGERS):
        raise ValueError("Extracted expressions require three ledger records.")
    ledgers = {name: _coords(record["results"][name]["cells"]) for name in LEDGERS}
    probes = {name: record["results"][name]["boundary"] for name in LEDGERS}
    if any(c["level"] != "boundary" or c["state"] not in STATES or c["expected"] is not None
           for c in probes.values()):
        raise ValueError("Invalid dormant-account probe.")
    screen = ledgers["screen"]
    details = [c for c in screen if c["level"] == "detail"]
    if not selected <= {(c["account"], c["day"]) for c in details}:
        raise ValueError("Frozen mixed-screen coordinate not present.")
    row.update(boundary=probes, screen_cells=screen)
    states = {c["state"] for cells in ledgers.values() for c in cells} | {c["state"] for c in probes.values()}
    if "definition_error" in states:
        if len(states) != 1:
            raise ValueError("Formula definition status differs between cells or ledgers.")
        row["status"] = "definition_error"
        return row
    row["status"] = "defined"
    row["screen_errors"] = [c for c in screen if c["state"] != "pass"]
    mixed = [c for c in screen if c["level"] != "detail" or (c["account"], c["day"]) in selected]
    row["detail_pass"] = all(c["state"] == "pass" for c in details)
    row["hierarchy_pass"] = all(c["state"] == "pass" for c in mixed)
    failures = []
    for name in LEDGERS[1:]:
        failed = [c for c in ledgers[name] if c["state"] != "pass"]
        row["audit_counts"][name] = {state: sum(c["state"] == state for c in failed)
                                     for state in ("wrong", "candidate_error")}
        failures.extend({"ledger":name, **c} for c in failed)
    row["audit_fails"] = bool(failures)
    row["first_audit_failure"] = next(iter(failures), None)
    return row


def _counts(rows):
    defined = [r for r in rows if r["status"] == "defined"]
    faulty = [r for r in defined if r["audit_fails"]]
    pairs = Counter((r["detail_pass"], r["hierarchy_pass"]) for r in faulty)
    bins = {key: [] for key in BINS}
    for r in faulty:
        n = len(r["screen_errors"])
        bins["0" if n == 0 else "1-3" if n <= 3 else "4-9"].append(r["id"])
    d = sum(r["detail_pass"] for r in faulty)
    h = sum(r["hierarchy_pass"] for r in faulty)
    return {"attempts": len(rows), "defined": len(defined), "audit_fails": len(faulty),
            "audit_passes": len(defined) - len(faulty),
            "unextractable": sum(r["status"] == "unextractable" for r in rows),
            "definition_error": sum(r["status"] == "definition_error" for r in rows),
            "detail_admitted": sum(r["detail_pass"] for r in defined),
            "hierarchy_admitted": sum(r["hierarchy_pass"] for r in defined),
            "detail_false_admitted": d, "hierarchy_false_admitted": h,
            "false_admission_difference_pp": 100*(d-h)/len(faulty) if faulty else None,
            "paired_false_admissions": dict(zip(PAIR_KEYS, [pairs[True,True], pairs[True,False],
                                                           pairs[False,True], pairs[False,False]], strict=True)),
            "sparsity_bins": bins}


def _enumerate(rows):
    # All rows were ordered by coordinate before evaluation. Share exactly one mask across all candidates.
    defined = [r for r in rows if r["status"] == "defined"]
    shapes = {tuple((c["level"], c["account"], c["day"]) for c in r["screen_cells"]) for r in defined}
    if len(shapes) > 1:
        raise ValueError("Candidates do not share identical screening coordinates.")
    failed = [{i for i,c in enumerate(r["screen_cells"]) if c["state"] != "pass"}
              for r in defined if r["audit_fails"]]
    dist = Counter(sum(bad.isdisjoint(mask) for bad in failed) for mask in combinations(range(9), 6))
    return {str(misses): dist[misses] for misses in sorted(dist)}


def summarize(records, selected):
    chosen = {tuple(p) for p in selected}
    if len(chosen) != 3 or len(selected) != 3:
        raise ValueError("Require three preselected account-days.")
    ordered = sorted(records, key=lambda r:(r["model"], r["variant"], r["id"]))
    if len({r["id"] for r in ordered}) != len(ordered):
        raise ValueError("Duplicate response IDs.")
    rows = [_candidate(r, chosen) for r in ordered]
    unique = {}
    for record, row in zip(ordered, rows, strict=True):
        key = (row["model"], record["expression"]) if record["expression"] else (row["id"],)
        unique.setdefault(key, row)
    representatives = list(unique.values())
    return {"selected_detail": [list(p) for p in sorted(chosen)], "overall": _counts(rows),
            "by_model": {m:_counts([r for r in rows if r["model"] == m]) for m in sorted({r["model"] for r in rows})},
            "unique_expression": _counts(representatives), "representative_ids": [r["id"] for r in representatives],
            "six_cell_distributions": {"attempts": _enumerate(rows), "unique_expression": _enumerate(representatives)},
            "candidates": rows}


def _value(x):
    return "BLANK" if x is None else f"{x:.9g}"


def _witness(cell):
    if cell is None:
        return "—"
    actual = "evaluation error" if cell["state"] == "candidate_error" else _value(cell["actual"])
    if cell["day"]:
        where = f"{cell['account']} on {cell['day']}"
    elif cell["account"]:
        where = f"{cell['account']} subtotal"
    else:
        where = "grand total"
    return f"{LEDGER_LABELS[cell['ledger']]}, {where} (expected {_value(cell['expected'])}, got {actual})"


def _result_row(name, counts):
    pairs = counts["paired_false_admissions"]
    values = [name, counts["attempts"], counts["defined"], counts["audit_fails"], counts["detail_false_admitted"],
              counts["hierarchy_false_admitted"], *(pairs[k] for k in PAIR_KEYS)]
    return "| " + " | ".join(map(str, values)) + " |"


def markdown(summary):
    c = summary["overall"]
    n = c["audit_fails"]
    lines = [
        "# Which closing-balance errors can six cells catch?", "",
        f"Power BI accepted {c['defined']} of {c['attempts']} responses as measures. "
        f"The engine rejected {c['definition_error']} at definition and the extractor found no expression in {c['unextractable']}. "
        f"Across 18 cells on two held-out ledgers, {n} defined measures failed.", "",
        "The detail-only check (D) inspects all six account-days. The mixed-level check (H) inspects three "
        "account-days, both account subtotals and the grand total. A response clears a check only if all six values match. "
        "A miss in the table means that a check accepted a measure the held-out ledgers showed was wrong.", "",
        "| Responses | Attempts | Defined | Failed on held-out ledgers | D missed | H missed | Both missed | D alone missed | H alone missed | Both caught |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        _result_row("All", c), *(_result_row(k, v) for k, v in summary["by_model"].items()),
        _result_row("Unique expressions within each model", summary["unique_expression"]), "",
    ]
    if n:
        lines.append(f"The detail-only check missed {c['detail_false_admitted']}/{n} failed measures. "
                     f"The mixed-level check missed {c['hierarchy_false_admitted']}/{n}. "
                     f"The paired difference (D minus H) was {c['false_admission_difference_pp']:.1f} percentage points.")
    else:
        lines.append("Neither held-out ledger identified a faulty measure. The miss rates have no denominator.")
    lines += [
        f"Across all {c['attempts']} responses, D accepted {c['detail_admitted']} and H accepted {c['hierarchy_admitted']}.",
        "", "## Where the failures occurred", "",
        "Of the nine cells in the screening ledger, a faulty measure must fail between one and three for a choice "
        "of six cells to make a difference. If it fails four or more, every six-cell selection catches it. "
        "Zero means the screening ledger exposed no failure.", "",
        "| Wrong screening cells | Responses | Response IDs |", "| --- | ---: | --- |",
    ]
    for key, ids in c["sparsity_bins"].items():
        lines.append(f"| {key} | {len(ids)} | " + (", ".join(f"`{i}`" for i in ids) or "—") + " |")
    lines += ["", "| Faulty measures missed | Selections out of 84 |", "| ---: | ---: |"]
    for misses, frequency in summary["six_cell_distributions"]["attempts"].items():
        lines.append(f"| {misses} | {frequency} |")
    lines += [
        "", "All 84 selections reuse the same nine cells and responses.", "",
        "## First held-out failure and missing-account checks", "",
        "Each ledger also contains an account whose only snapshot predates the reporting period. "
        "Its expected closing balance is BLANK. These three separate checks do not count toward either screen "
        "or the held-out failure total. The last column lists their results in screening ledger, A, B order.", "",
        "| Response | D / H | Wrong screening cells | A wrong values / evaluation errors | B wrong values / evaluation errors | First held-out failure | Missing-account results |",
        "| --- | --- | ---: | --- | --- | --- | --- |",
    ]
    for row in summary["candidates"]:
        if row["status"] != "defined":
            label = "Definition failed" if row["status"] == "definition_error" else "No expression"
            lines.append(f"| `{row['id']}` | {label} | — | — | — | — | — |")
            continue
        verdict = " / ".join("pass" if row[k] else "fail" for k in ("detail_pass", "hierarchy_pass"))
        audit = [f"{row['audit_counts'][name]['wrong']} / {row['audit_counts'][name]['candidate_error']}"
                 for name in LEDGERS[1:]]
        probes = " / ".join("pass" if row["boundary"][k]["state"] == "pass" else
                            "evaluation error" if row["boundary"][k]["state"] == "candidate_error" else
                            _value(row["boundary"][k]["actual"]) for k in LEDGERS)
        lines.append(f"| `{row['id']}` | {verdict} | {len(row['screen_errors'])} | {audit[0]} | {audit[1]} | "
                     f"{_witness(row['first_audit_failure'])} | {probes} |")
    lines += ["", "Match each response to its nine screening cells, expected balances and actual values "
              "in [the machine-readable results](summary.json).", ""]
    return "\n".join(lines)
