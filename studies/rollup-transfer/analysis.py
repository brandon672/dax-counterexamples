"""Candidate-level, paired analysis for two six-cell screening strategies."""
from collections import Counter
from itertools import groupby


LEDGERS = ("screen", "audit_a", "audit_b")
LEDGER_NAMES = {"screen": "Screening", "audit_a": "Held-out A", "audit_b": "Held-out B"}
STATES = {"pass", "wrong", "candidate_error", "definition_error"}
PAIR_KEYS = ("both", "detail_only", "hierarchy_only", "neither")
LEVELS = {"detail": "store-day", "subtotal": "store subtotal", "total": "grand total"}
STORE_NAMES = {"北桥": "North Bridge", "南街": "South Street", "湖西": "West Lake",
               "海东": "East Bay", "青石": "Bluestone", "长巷": "Long Lane"}
TASK_NAMES = {"revenue": "Revenue", "margin": "Gross margin", "customers": "Distinct customers",
              "days": "Trading days", "mean_day": "Mean daily revenue", "peak_day": "Peak daily revenue"}


def _ordered_cells(cells):
    """Require complete ledgers before calling an all-pass screen or adjudication."""
    details = [(c["store"], c["day"]) for c in cells if c["level"] == "detail"]
    totals = [(c["store"], c["day"]) for c in cells if c["level"] == "total"]
    subtotals = [(c["store"], c["day"]) for c in cells if c["level"] == "subtotal"]
    stores = Counter(store for store, day in details)
    if (len(cells) != 9 or len(set(details)) != 6 or sorted(stores.values()) != [3, 3]
            or any(not store or not day for store, day in details)
            or len(subtotals) != 2 or set(subtotals) != {(s, None) for s in stores}
            or totals != [(None, None)] or any(c["state"] not in STATES for c in cells)):
        raise ValueError("Expected distinct 6 detail, 2 subtotal and 1 total cells on each ledger")
    return sorted(cells, key=lambda c: (("detail", "subtotal", "total").index(c["level"]),
                                        c["store"] or "", c["day"] or ""))


def _witness(ledger, cell):
    return {"ledger": ledger, **{k: cell[k] for k in ("level", "store", "day", "state", "expected", "actual")}}


def _candidate(record, selected):
    row = {k: record[k] for k in ("id", "task", "model", "variant")}
    row.update(status=record["status"], detail_pass=None, hierarchy_pass=None,
               audit_fails=None, audit_wrong_cells=None, audit_error_cells=None,
               audit_first_failure=None, detail_pass_rollup_fails={})
    if row["status"] == "unextractable":
        return row
    if row["status"] != "extracted" or not record.get("expression"):
        raise ValueError("Unknown generation status or empty extracted expression")
    if set(record["ledgers"]) != set(LEDGERS):
        raise ValueError("Expected one screen and two separate adjudication ledgers")
    ledgers = {name: _ordered_cells(record["ledgers"][name]) for name in LEDGERS}
    screen = ledgers["screen"]
    details = [c for c in screen if c["level"] == "detail"]
    if not selected.issubset({(c["store"], c["day"]) for c in details}):
        raise ValueError("Frozen detail coordinate absent from screening ledger")
    if any(c["state"] == "definition_error" for cells in ledgers.values() for c in cells):
        row["status"] = "definition_error"
        return row

    row["status"] = "defined"
    row["detail_pass"] = all(c["state"] == "pass" for c in details)
    hierarchy = [c for c in screen if c["level"] != "detail" or (c["store"], c["day"]) in selected]
    row["hierarchy_pass"] = all(c["state"] == "pass" for c in hierarchy)
    audit_failures = [_witness(name, c) for name in LEDGERS[1:] for c in ledgers[name]
                      if c["state"] != "pass"]
    row["audit_fails"] = bool(audit_failures)
    row["audit_wrong_cells"] = sum(c["state"] == "wrong" for c in audit_failures)
    row["audit_error_cells"] = len(audit_failures) - row["audit_wrong_cells"]
    row["audit_first_failure"] = next(iter(audit_failures), None)
    for name, cells in ledgers.items():
        if all(c["state"] == "pass" for c in cells if c["level"] == "detail"):
            failure = next((c for c in cells if c["level"] != "detail" and c["state"] != "pass"), None)
            if failure is not None:
                row["detail_pass_rollup_fails"][name] = _witness(name, failure)
    return row


def _counts(rows):
    defined = [r for r in rows if r["status"] == "defined"]
    faulty = [r for r in defined if r["audit_fails"]]
    pairs = Counter((r["detail_pass"], r["hierarchy_pass"]) for r in faulty)
    detail_misses = sum(r["detail_pass"] for r in faulty)
    hierarchy_misses = sum(r["hierarchy_pass"] for r in faulty)
    return {
        "attempts": len(rows), "defined": len(defined),
        "unextractable": sum(r["status"] == "unextractable" for r in rows),
        "definition_error": sum(r["status"] == "definition_error" for r in rows),
        "audit_fails": len(faulty), "audit_passes": len(defined) - len(faulty),
        "detail_admitted": sum(r["detail_pass"] for r in defined),
        "hierarchy_admitted": sum(r["hierarchy_pass"] for r in defined),
        "detail_false_admitted": detail_misses, "hierarchy_false_admitted": hierarchy_misses,
        "false_admission_difference_pp": (
            100 * (detail_misses - hierarchy_misses) / len(faulty) if faulty else None),
        "screen_all_detail_pass_rollup_fails": sum("screen" in r["detail_pass_rollup_fails"] for r in defined),
        "paired_false_admissions": dict(zip(PAIR_KEYS, (pairs[True, True], pairs[True, False],
                                                      pairs[False, True], pairs[False, False]), strict=True)),
    }


def analyze(records, selected_detail):
    """Analyze each scheduled generation; exact-text sensitivity keeps the first variant by ID."""
    selected = {tuple(pair) for pair in selected_detail}
    if len(selected) != 3 or len(selected_detail) != 3:
        raise ValueError("Three distinct screen details must be frozen before analysis")
    ordered = sorted(records, key=lambda r: (r["task"], r["model"], str(r["variant"]), r["id"]))
    if len({r["id"] for r in ordered}) != len(ordered):
        raise ValueError("Duplicate candidate identifiers")
    rows = [_candidate(r, selected) for r in ordered]
    groups = {}
    for key in ("task", "model"):
        groups[key] = {value: _counts(list(group)) for value, group in
                       groupby(sorted(rows, key=lambda r: r[key]), key=lambda r: r[key])}
    # An unextractable response has no expression to match; retain its scheduled slot.
    representatives = {}
    for generation, row in zip(ordered, rows, strict=True):
        key = (row["task"], row["model"], generation.get("expression")) if (
            generation["status"] == "extracted") else (row["id"],)
        representatives.setdefault(key, row)
    return {"selected_detail": [list(pair) for pair in sorted(selected)], "overall": _counts(rows),
            "by_task": groups["task"], "by_model": groups["model"], "candidates": rows,
            "unique_expression": _counts(list(representatives.values())),
            "representative_ids": [r["id"] for r in representatives.values()]}


def _ratio(numerator, denominator):
    if not denominator:
        return "— (0 eligible)"
    return f"{numerator}/{denominator} ({100 * numerator / denominator:.1f}%)"


def _pair_row(name, counts):
    pairs = counts["paired_false_admissions"]
    columns = [name, counts["attempts"], counts["defined"], counts["audit_fails"],
               _ratio(counts["detail_false_admitted"], counts["audit_fails"]),
               _ratio(counts["hierarchy_false_admitted"], counts["audit_fails"]),
               *(pairs[key] for key in PAIR_KEYS)]
    return "| " + " | ".join(map(str, columns)) + " |"


def _value(value):
    return "BLANK" if value is None else format(value, ".8g")


def _describe(witness):
    if witness is None:
        return "—"
    store = STORE_NAMES.get(witness["store"], witness["store"])
    coordinate = " ".join(v for v in (store, witness["day"]) if v)
    location = " ".join(v for v in (LEDGER_NAMES[witness["ledger"]], LEVELS[witness["level"]], coordinate) if v)
    actual = "evaluation error" if witness["state"] == "candidate_error" else _value(witness["actual"])
    return f"{location} (expected {_value(witness['expected'])}, got {actual})"


def markdown(summary):
    c = summary["overall"]
    d = _ratio(c["detail_false_admitted"], c["audit_fails"])
    h = _ratio(c["hierarchy_false_admitted"], c["audit_fails"])
    delta = c["false_admission_difference_pp"]
    difference = ("No held-out failures supplied a denominator." if delta is None else
                  f"The paired difference (D minus H) was {delta:.1f} percentage points.")
    positions = ", ".join(f"{STORE_NAMES.get(s, s)} on {day}" for s, day in summary["selected_detail"])
    header = ("| Responses | Attempts | Defined | Failed on held-out ledgers | D missed | H missed | "
              "Both missed | D alone missed | H alone missed | Both caught |")
    divider = "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    lines = [
        "# Six-cell checks across six business measures", "",
        f"Power BI accepted {c['defined']} of {c['attempts']} responses as measures. The two held-out ledgers "
        f"exposed errors in {c['audit_fails']} of them. The detail-only check missed {d} and the mixed-level "
        f"check missed {h}. {difference}", "",
        "## The paired checks", "",
        "Both checks used the same screening ledger. The detail-only check (D) inspected all six store-days. "
        "The mixed-level check (H) inspected both store subtotals, the grand total, and three store-days chosen "
        f"before collection ({positions}). Each check required all six results to match.", "",
        "The denominator for a miss rate is the count of defined measures that failed at least once across the "
        "18 cells of the two held-out ledgers. A wrong number, an unexpected BLANK or a candidate evaluation error "
        "counts as a failure. Each response contributes at most one miss per check.", "", header, divider,
        _pair_row("All", c),
    ]
    lines.extend(_pair_row(TASK_NAMES.get(k, k), n) for k, n in summary["by_task"].items())
    lines.extend(_pair_row(k, n) for k, n in summary["by_model"].items())
    lines += [
        "", f"D accepted {_ratio(c['detail_admitted'], c['attempts'])} of all responses and H accepted "
        f"{_ratio(c['hierarchy_admitted'], c['attempts'])}. The engine rejected {c['definition_error']} at definition. "
        f"The extractor found no expression in {c['unextractable']} responses. "
        f"Of the defined measures, {c['audit_passes']} passed every held-out cell.", "",
        "## Exact duplicates", "",
        "Within each task and model, expressions with identical text count once in the table below. Each failed "
        "extraction retains its own response ID.", "", header, divider,
        _pair_row("Unique expressions per task and model", summary["unique_expression"]), "",
        "## Correct detail with an incorrect subtotal or grand total", "",
        f"On the screening ledger, {c['screen_all_detail_pass_rollup_fails']} responses got every store-day right "
        "and at least one subtotal or grand total wrong. The table below includes any such case on any of the "
        "three ledgers, with its first failing total.", "",
    ]
    witnesses = [(r["id"], w) for r in summary["candidates"] for w in r["detail_pass_rollup_fails"].values()]
    if witnesses:
        lines.extend(["| Response | First failing subtotal or grand total |", "| --- | --- |"])
        lines.extend(f"| `{candidate}` | {_describe(w)} |" for candidate, w in witnesses)
    else:
        lines.append("No response met that condition on any ledger.")
    lines += [
        "", "## Response-level evidence", "",
        "The first held-out failure is selected by ledger (A before B), then detail before subtotal before "
        "grand total, then by store and date.", "",
        "| Measure | Response | D | H | Wrong values / evaluation errors on held-out ledgers | First held-out failure |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in summary["candidates"]:
        if row["status"] == "defined":
            d_label, h_label = ("pass" if row[key] else "fail" for key in ("detail_pass", "hierarchy_pass"))
            result = f"{row['audit_wrong_cells']} / {row['audit_error_cells']}"
        else:
            d_label = h_label = "rejected"
            result = "No expression" if row["status"] == "unextractable" else "Definition failed"
        lines.append(f"| {TASK_NAMES.get(row['task'], row['task'])} | `{row['id']}` | {d_label} | {h_label} | "
                     f"{result} | {_describe(row['audit_first_failure'])} |")
    lines += ["", "The project supplied all three synthetic ledgers. Prompt variants share a task definition "
              "and each screen reuses the same underlying transactions. Estimating the frequency of these errors in "
              "production would require a sample of production reports.", ""]
    return "\n".join(lines)
