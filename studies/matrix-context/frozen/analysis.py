"""Frozen descriptive analysis of the task-07 paired matrix experiment."""
from collections import Counter

from experiment import equal
from matrix_score import SCORED, STATES


LEVELS = ("detail", "subtotal", "total")
AXIS_ORDER = ("fact", "dimension")
VIEW_ORDER = ("scalar", "matrix")
MODEL_ORDER = ("qwen", "phi")
BASELINE_ALL_PASS = ("phi",)
PAIR_COUNTS = ("expected", "comparable", "excluded", "left_only", "right_only", "both_pass",
               "both_fail", "value_pairs", "different_values", "unavailable", "unmatched_coordinate",
               "different_transactions", "unscored")


def _inspect(record, ledger, model, axis, view):
    domain = ledger["domain"]
    expected = dict(detail=domain["occupied_store_days"], subtotal=domain["stores"],
                    total=int(domain["transactions"] > 0))
    levels = {level: dict(expected=n, scored=0, passed=0) for level, n in expected.items()}
    counts = Counter()
    cells = {}
    unexpected = 0
    if record is None:
        counts["unavailable"] = domain["expected_cells"]
    else:
        result = record["axes"][axis][view]
        for cell in result["cells"]:
            key = tuple(cell[k] for k in ("store", "day", "store_rolled", "day_rolled"))
            state = cell["state"]
            if key in cells or state not in STATES:
                raise ValueError("Invalid or duplicate scored coordinate")
            counts[state] += 1
            cells[key] = cell
            level = levels[cell["level"]]
            level["scored"] += state in SCORED
            level["passed"] += state == "passed"
        if Counter(c["level"] for c in cells.values()) != Counter(expected):
            raise ValueError("Scored coordinate levels differ from the frozen domain")
        unexpected = sum(row["row_count"] for row in result["unexpected_rows"])
    row = dict(ledger=ledger["id"], model=model, axis=axis, view=view, acquired=record is not None,
               expected=domain["expected_cells"], passed=counts["passed"],
               scored=sum(counts[k] for k in SCORED), states=dict(counts),
               levels=levels, unexpected=unexpected)
    return row, cells


def _pair(n, left, right):
    counts = dict.fromkeys(PAIR_COUNTS, 0)
    counts["expected"] = n
    if not left or not right:
        counts["unavailable"] = n
    else:
        common = left.keys() & right.keys()
        counts["unmatched_coordinate"] = n - len(common)
        for key in common:
            a, b = left[key], right[key]
            if sorted(a["line_ids"]) != sorted(b["line_ids"]):
                counts["different_transactions"] += 1
                continue
            if a["state"] not in SCORED or b["state"] not in SCORED:
                counts["unscored"] += 1
                continue
            counts["comparable"] += 1
            good_a, good_b = a["state"] == "passed", b["state"] == "passed"
            bucket = {(True, True): "both_pass", (False, False): "both_fail",
                      (True, False): "left_only", (False, True): "right_only"}[good_a, good_b]
            counts[bucket] += 1
            if a["state"] != "candidate_error" and b["state"] != "candidate_error":
                counts["value_pairs"] += 1
                if not equal(a["native"]["CandidateValue"], b["native"]["CandidateValue"]):
                    counts["different_values"] += 1
    counts["excluded"] = n - counts["comparable"]
    return counts


def _pool(components):
    counts = {k: sum(c[k] for c in components) for k in PAIR_COUNTS}
    for key, condition in (("comparable_models", lambda c: c["comparable"]),
                           ("changed_models", lambda c: c["left_only"] + c["right_only"])):
        counts[key] = sorted({c["model"] for c in components if condition(c)})
    return {**counts, "by_ledger_model": components}


def _rollups(rows):
    counts = dict(groups=len(rows), eligible=0, with_rollup_error=0, all_rollups_passed=0,
                  unresolved_rollups=0, partial_rollups=0, detail_failed=0,
                  detail_unverified=0, no_scored_rollup=0)
    for row in rows:
        detail = row["levels"]["detail"]
        if detail["scored"] > detail["passed"]:
            counts["detail_failed"] += 1
            continue
        if not detail["expected"] or detail["scored"] != detail["expected"]:
            counts["detail_unverified"] += 1
            continue
        rollups = [row["levels"][kind] for kind in ("subtotal", "total")]
        expected, scored, passed = (sum(r[k] for r in rollups) for k in ("expected", "scored", "passed"))
        if not scored:
            counts["no_scored_rollup"] += 1
            continue
        counts["eligible"] += 1
        counts["partial_rollups"] += scored < expected
        if passed < scored:
            counts["with_rollup_error"] += 1
        elif scored == expected:
            counts["all_rollups_passed"] += 1
        else:
            counts["unresolved_rollups"] += 1
    return counts


def _historical(rows, grouping):
    cohorts = []
    for model in BASELINE_ALL_PASS:
        counts = {"model": model}
        for view in VIEW_ORDER:
            cohort = [r for r in rows if r["model"] == model and r["view"] == view]
            counts[view + "_failed"] = any(r["scored"] > r["passed"] for r in cohort)
            counts[view + "_complete"] = all(r["scored"] == r["expected"] and r["unexpected"] == 0
                                              for r in cohort)
        pairs = [c for g in grouping.values() for c in g["by_ledger_model"] if c["model"] == model]
        counts["covered"] = any(c["comparable"] for c in pairs)
        counts["paired_regressions"] = sum(c["left_only"] for c in pairs)
        if counts["scalar_failed"]:
            status = "already_failed_scalar"
        elif counts["scalar_complete"] and counts["paired_regressions"]:
            status = "new_matrix_failure"
        elif counts["scalar_complete"] and counts["matrix_complete"] and all(not c["excluded"] for c in pairs):
            status = "no_new_failure"
        else:
            status = "undetermined"
        counts["status"] = status
        cohorts.append(counts)
    return {"formulas": cohorts, "baseline_all_pass": len(cohorts),
            "covered": sum(c["covered"] for c in cohorts),
            "new_matrix_failure": sum(c["status"] == "new_matrix_failure" for c in cohorts),
            "undetermined": sum(c["status"] == "undetermined" for c in cohorts)}


def summarize(protocol, records):
    """Consume verified evaluations. Failed acquisition is an explicit None in the grid."""
    ledgers = protocol["ledgers"]
    if ([x["id"] for x in ledgers] != ["weights", "zero-cost", "cross-store", "sparse"]
            or set(protocol["models"]) != set(MODEL_ORDER)
            or tuple(protocol["axes"]) != AXIS_ORDER or tuple(protocol["views"]) != VIEW_ORDER):
        raise ValueError("Unexpected study grid")
    if set(records) != {(l["id"], m) for l in ledgers for m in MODEL_ORDER}:
        raise ValueError("Expected one record or acquisition failure for every scheduled ledger/model")
    configurations = []
    axis_pairs = {view: [] for view in VIEW_ORDER}
    group_pairs = {axis: [] for axis in AXIS_ORDER}
    for ledger in ledgers:
        for model in MODEL_ORDER:
            record = records[ledger["id"], model]
            spec = protocol["models"][model]
            if record is not None and (record["ledger_lock_sha256"] != ledger["lock_sha256"]
                    or record["source"] != spec["source"] or record["expression_sha256"] != spec["expression_sha256"]
                    or record["version"] != protocol["engine_version"] or record["domain"] != ledger["domain"]):
                raise ValueError("Evaluation differs from the frozen inputs or engine")
            grid = {}
            for axis in AXIS_ORDER:
                for view in VIEW_ORDER:
                    row, grid[axis, view] = _inspect(record, ledger, model, axis, view)
                    configurations.append(row)
            n = ledger["domain"]["expected_cells"]
            label = {"ledger": ledger["id"], "model": model}
            for view in VIEW_ORDER:
                axis_pairs[view].append({**label, **_pair(n, grid["fact", view], grid["dimension", view])})
            for axis in AXIS_ORDER:
                group_pairs[axis].append({**label, **_pair(n, grid[axis, "scalar"], grid[axis, "matrix"])})
    grouping = {axis: _pool(pairs) for axis, pairs in group_pairs.items()}
    rollup = {axis: {view: _rollups([r for r in configurations if r["axis"] == axis and r["view"] == view])
                     for view in VIEW_ORDER} for axis in AXIS_ORDER}
    return {"format": "dax-matrix-frozen-analysis/1", "seed": protocol["seed"], "version": protocol["engine_version"],
            "ledgers": [{"id": l["id"], "title": l["title"], "domain": l["domain"]} for l in ledgers],
            "configurations": configurations, "axis_effect": {v: _pool(p) for v, p in axis_pairs.items()},
            "rollup_effect": rollup, "grouping_effect": grouping, "historical": _historical(configurations, grouping)}


DATE_FIELDS = {"fact": "Sales[SaleDate]", "dimension": "D[Date]"}
QUERY_NAMES = {"matrix": "Grouped matrix", "scalar": "Scalar"}
LEDGER_TITLES = {"weights": "Unequal daily revenue", "zero-cost": "Zero revenue with costs",
                 "cross-store": "Overlapping stores across months", "sparse": "An intervening month with no sales"}


def _pair_table(groups, labels):
    lines = ["| Comparison | Both passed | Left only passed | Right only passed | Both failed | Paired / expected | Excluded | Different results / comparable values | Measures that changed status / measures compared |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for key, c in groups.items():
        changed = ", ".join(c["changed_models"]) or "none"
        lines.append(f"| {labels[key]} | {c['both_pass']} | {c['left_only']} | {c['right_only']} | {c['both_fail']} | "
                     f"{c['comparable']}/{c['expected']} | {c['excluded']} | {c['different_values']}/{c['value_pairs']} | "
                     f"{len(c['changed_models'])}/{len(c['comparable_models'])} ({changed}) |")
    return lines


def render_markdown(summary):
    rows = summary["configurations"]
    lines = [
        "# Gross margin by date field and query type", "",
        f"Each archived measure ran on four synthetic ledgers, grouped by either the sales date or the date "
        f"dimension. A grouped matrix and a scalar query used the same members in each layout. "
        f"The archive covers {sum(r['acquired'] for r in rows)} of {len(rows)} configurations. "
        f"The ledgers used seed {summary['seed']} and the measures ran on Tabular {summary['version']}.", "",
        "## Ledger coverage", "",
        "| Ledger | Design | Transactions | Stores | Calendar days | Store-days with sales | Store-days outside scoring | Expected cells per configuration |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for ledger in summary["ledgers"]:
        d = ledger["domain"]
        lines.append(f"| {ledger['id']} | {LEDGER_TITLES[ledger['id']]} | {d['transactions']} | {d['stores']} | "
                     f"{d['calendar_days']} | {d['occupied_store_days']} | {d['no_transaction_store_days']} | "
                     f"{d['expected_cells']} |")
    lines += [
        "", "## Changing the date field", "",
        "Each row compares `Sales[SaleDate]` (left) with `D[Date]` (right). A pair must match on store, date, "
        "both subtotal flags and the set of transaction IDs. Scoring also requires agreement between the "
        "business calculation and the native reference measure. A candidate evaluation error is a failed "
        "cell with no comparable numeric value. BLANK and zero are distinct.", "",
        *_pair_table(summary["axis_effect"], QUERY_NAMES), "",
        "## When every store-day passes", "",
        "The unit here is one measure on one ledger. A pair is eligible when all scheduled store-days pass "
        "and at least one subtotal or grand total can be scored. One failing total establishes a failure. "
        "A pair with only passing totals and at least one unscored total remains unresolved.", "",
        "| Date field | Query | Pairs | Eligible | At least one wrong total | All totals passed | Eligible, unresolved | Detail failed | Detail unverified | No scored totals |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for axis, views in summary["rollup_effect"].items():
        for view, c in views.items():
            lines.append(f"| {DATE_FIELDS[axis]} | {QUERY_NAMES[view]} | {c['groups']} | {c['eligible']} | {c['with_rollup_error']} | "
                         f"{c['all_rollups_passed']} | {c['unresolved_rollups']} | {c['detail_failed']} | "
                         f"{c['detail_unverified']} | {c['no_scored_rollup']} |")
    lines += ["", "## Scalar vs. grouped matrix with the same date field", "",
              "Each row compares scalar queries (left) with the grouped matrix (right). A left-only pass identifies "
              "a cell whose scalar result was correct and whose matrix result failed.", "",
              *_pair_table(summary["grouping_effect"], DATE_FIELDS), ""]
    hist = summary["historical"]
    labels = {"new_matrix_failure": "first failure in the grouped matrix",
              "no_new_failure": "no additional failure in the grouped matrix",
              "already_failed_scalar": "already failed a scalar query on the new ledgers",
              "undetermined": "insufficient evidence"}
    lines.append("The table tracks measures that passed the original benchmark. A new matrix failure requires a pass "
                 "on every new scalar cell and a failure on at least one matched matrix cell.")
    lines += ["", "| Previously passed | With comparable cells | Newly failing in matrix | Unresolved |",
              "| ---: | ---: | ---: | ---: |",
              f"| {hist['baseline_all_pass']} | {hist['covered']} | {hist['new_matrix_failure']} | {hist['undetermined']} |"]
    for c in hist["formulas"]:
        lines.append(f"\nFor `{c['model']}`, the finding was **{labels[c['status']]}**.")
    lines += ["", "## Counts by ledger, measure and level", "",
              "Fractions give correct cells over scored cells. A store-day with no sales is outside the scoring "
              "domain. Missing rows, extra rows, query failures and reference discrepancies are listed separately.", "",
              "| Ledger | Measure | Date field | Query | Store-day | Store subtotal | Grand total | Correct / scored | Expected | Unscored or extra rows |",
              "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for r in rows:
        levels = [f"{r['levels'][k]['passed']}/{r['levels'][k]['scored']}" for k in LEVELS]
        causes = [f"{k.replace('_', ' ')}: {n}" for k, n in r["states"].items() if k not in SCORED and n]
        if r["unexpected"]:
            causes.append(f"extra rows: {r['unexpected']}")
        lines.append("| " + " | ".join([r["ledger"], r["model"], DATE_FIELDS[r["axis"]], QUERY_NAMES[r["view"]], *levels,
                                        f"{r['passed']}/{r['scored']}", str(r["expected"]), ", ".join(causes) or "none"]) + " |")
    lines += ["", "A measure appears in many cells of these four ledgers. The cell counts describe two archived "
              "expressions on one engine version. [Native records and input hashes](evidence/manifest.json)", ""]
    return "\n".join(lines)
