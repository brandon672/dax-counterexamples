"""Audit one task-07 matrix run against the transactions and the paired scalar queries."""
from collections import defaultdict
from decimal import Decimal
from html import escape
import math
import re

from bench_data import reference
from daxlab import input_hash
from experiment import equal
from matrix_queries import coordinate_batches


COORDINATE = ("Store", "Day", "StoreRolled", "DayRolled")
VIEWS = ("scalar", "matrix")
STATES = {
    "passed": "Pass", "mismatch": "Mismatch", "candidate_error": "Evaluation error",
    "missing": "Missing row", "duplicate": "Duplicate cell", "query_error": "Batch query failed",
    "definition_error": "Definition error", "reference_disagreement": "Reference disagreement",
    "evidence_disagreement": "Transaction or context mismatch",
}
AXES = {"fact": "Fact date", "dimension": "Date dimension"}
LABELS = {"matrix": "Matrix", "scalar": "Single cell"}
SCORED = {"passed", "mismatch", "candidate_error"}

# Display names are keyed to the shipped locked ledger. Other ledgers keep their submitted labels.
EXAMPLE_DIGEST = "5ed0cab8fdb0018e363f73e4a0b3e0039228bb1dbc6a4eb993a21a424fe28c1b"
EXAMPLE_STORES = {"江湾店": "Jiangwan", "北站店": "North Station", '南岸"二店"': "South Bank (Store 2)"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _numeric(value):
    if value is None:
        return True
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _expected(case):
    groups = defaultdict(list)
    for row in case["tables"]["Sales"]:
        store, day = row["Store"], row["SaleDate"]
        groups[store, day, False, False].append(row)
        groups[store, None, False, True].append(row)
        groups[None, None, True, True].append(row)
    result = {}
    for key, rows in groups.items():
        store, day, store_rolled, day_rolled = key
        filters = []
        if not store_rolled:
            filters.append({"table": "Sales", "column": "Store", "values": [store]})
        if not day_rolled:
            filters.append({"table": "D", "column": "Date", "values": [day]})
        result[key] = {
            "store": store, "day": day, "store_rolled": store_rolled, "day_rolled": day_rolled,
            "level": "total" if store_rolled else "subtotal" if day_rolled else "detail",
            "line_ids": sorted(r["LineID"] for r in rows), "revenue": sum(r["Revenue"] for r in rows),
            "cost": sum(r["Cost"] for r in rows), "expected": reference("07", case, {"filters": filters}),
        }
    return result


def _key(row):
    if not isinstance(row, dict) or not all(k in row for k in COORDINATE):
        raise ValueError("The native matrix record is missing a coordinate.")
    store, day, store_rolled, day_rolled = (row[k] for k in COORDINATE)
    if (store is not None and not isinstance(store, str) or day is not None and not isinstance(day, str)
            or type(store_rolled) is not bool or type(day_rolled) is not bool):
        raise ValueError("A matrix member or subtotal flag has an invalid type.")
    return store, day, store_rolled, day_rolled


def _validate_row(row):
    if (any(type(row.get(k)) is not int for k in ("RowsPresent", "VisibleDimensionDates", "ScopeValue"))
            or not isinstance(row.get("LineIDs"), str) or type(row.get("CandidateError")) is not bool
            or any(k not in row or not _numeric(row[k]) for k in ("MarginValue", "CandidateValue"))
            or row["CandidateError"] and row["CandidateValue"] is not None):
        raise ValueError("The native matrix row contains an invalid count, numeric value, transaction ID, or evaluation error flag.")


def _score_cell(cell, row, definition_error):
    ids = ",".join(str(i) for i in cell["line_ids"])
    evidence = {"LineIDs": ids, "RowsPresent": len(cell["line_ids"]),
                "VisibleDimensionDates": cell["expected_visible_dates"], "ScopeValue": cell["expected_scope"]}
    cell["native"] = {k: row[k] for k in (*evidence, "MarginValue", "CandidateValue", "CandidateError")}
    cell["evidence_mismatches"] = [k for k, v in evidence.items() if row[k] != v]
    if cell["evidence_mismatches"]:
        return "evidence_disagreement"
    if not equal(cell["expected"], row["MarginValue"]):
        return "reference_disagreement"
    if definition_error is not None:
        return "definition_error"
    if row["CandidateError"]:
        return "candidate_error"
    return "passed" if equal(cell["expected"], row["CandidateValue"]) else "mismatch"


def _view(raw, batches, expected, axis, view, days, definition_error):
    if not isinstance(raw, dict) or not all(isinstance(raw.get(k), list) for k in ("rows", "errors")):
        raise ValueError("The native matrix response must include rows and batch errors.")
    grouped = defaultdict(list)
    for row in raw["rows"]:
        key = _key(row)
        _validate_row(row)
        if definition_error is not None and (row["CandidateValue"] is not None or row["CandidateError"]):
            raise ValueError("The native record reports a definition error but contains candidate values.")
        grouped[key].append(row)
    failures = {}
    for issue in raw["errors"]:
        if (not isinstance(issue, dict) or type(issue.get("batch")) is not int
                or not 0 <= issue["batch"] < len(batches) or issue["batch"] in failures
                or not _text(issue.get("message"))):
            raise ValueError("Each batch error must have a unique batch ID and a message.")
        failures[issue["batch"]] = issue["message"]

    cells = []
    counts = dict.fromkeys(STATES, 0)
    for batch_id, keys in enumerate(batches):
        for key in keys:
            cell = dict(expected[key])
            cell["expected_visible_dates"] = 1 if axis == "dimension" and not cell["day_rolled"] else days
            cell["expected_scope"] = (10 * (not cell["store_rolled"]) + (not cell["day_rolled"])
                                      if view == "matrix" else 0)
            rows = grouped.pop(key, [])
            if batch_id in failures:
                if rows:
                    raise ValueError("The same batch reports both a failure and result rows.")
                state = "query_error"
                cell["batch"] = batch_id
            elif not rows:
                state = "missing"
            elif len(rows) > 1:
                state = "duplicate"
                cell["row_count"] = len(rows)
            else:
                state = _score_cell(cell, rows[0], definition_error)
            cell["state"] = state
            counts[state] += 1
            cells.append(cell)
    unexpected = [{**dict(zip(COORDINATE, key)), "row_count": len(rows)} for key, rows in grouped.items()]
    scored = sum(counts[s] for s in SCORED)
    summary = {**counts, "expected_cells": len(cells), "scored": scored,
               "unexpected": sum(r["row_count"] for r in unexpected)}
    details = [c["state"] for c in cells if c["level"] == "detail"]
    rollups = [c["state"] for c in cells if c["level"] != "detail"]
    summary["details_pass_rollup_fails"] = None
    if details and rollups and scored == len(cells) and not unexpected:
        summary["details_pass_rollup_fails"] = (all(s == "passed" for s in details)
                                                and any(s != "passed" for s in rollups))
    return {"summary": summary, "cells": cells, "unexpected_rows": unexpected, "query_errors": raw["errors"]}


def _compare(left, right):
    counts = dict.fromkeys(("comparable", "excluded", "left_correct_only", "right_correct_only",
                            "both_correct", "both_failed", "value_pairs", "different_values"), 0)
    # Both lists follow the same canonical coordinate order after indexing by semantic keys.
    for a, b in zip(left["cells"], right["cells"], strict=True):
        if a["state"] not in SCORED or b["state"] not in SCORED:
            counts["excluded"] += 1
            continue
        counts["comparable"] += 1
        good_a, good_b = a["state"] == "passed", b["state"] == "passed"
        if good_a and good_b:
            counts["both_correct"] += 1
        elif good_a or good_b:
            counts["left_correct_only" if good_a else "right_correct_only"] += 1
        else:
            counts["both_failed"] += 1
        if a["state"] != "candidate_error" and b["state"] != "candidate_error":
            counts["value_pairs"] += 1
            if not equal(a["native"]["CandidateValue"], b["native"]["CandidateValue"]):
                counts["different_values"] += 1
    return counts


def evaluate(request, recording):
    """Score a verified request without running Power BI or using an author's monthly expectations."""
    if not isinstance(recording, dict) or recording.get("input_sha256") != input_hash(request):
        raise ValueError("The native record digest does not match the ledger, measure, queries, and date axes.")
    raw = recording.get("result")
    if (not isinstance(raw, dict) or not _text(recording.get("recorded_utc"))
            or not _text(raw.get("engine")) or not _text(raw.get("version"))
            or "definition_error" not in raw or raw["definition_error"] is not None and not _text(raw["definition_error"])
            or not isinstance(raw.get("axes"), dict) or raw["axes"].keys() != request["queries"].keys()):
        raise ValueError("The native record is missing date axes, engine metadata, the recording time, or the definition status.")
    case = request["case"]
    sales, dates = case["tables"]["Sales"], case["tables"]["D"]
    batches = coordinate_batches(sales)
    keys = [k for batch in batches for k in batch]
    expected = _expected(case)
    if len(keys) != len(expected) or set(keys) != expected.keys():
        raise ValueError("The query coordinates differ from the independent transaction-based coordinates.")
    detail = sum(c["level"] == "detail" for c in expected.values())
    stores = len({r["Store"] for r in sales})
    domain = {"transactions": len(sales), "stores": stores, "calendar_days": len(dates),
              "occupied_store_days": detail, "no_transaction_store_days": stores * len(dates) - detail,
              "expected_cells": len(keys)}
    axes = {}
    for axis, queries in request["queries"].items():
        views = raw["axes"][axis]
        if axis not in AXES or not isinstance(views, dict) or set(views) != set(VIEWS):
            raise ValueError("The native record has a missing or unknown query layout.")
        axes[axis] = {}
        for view in VIEWS:
            chunks = batches if view == "scalar" else [keys] if keys else []
            if len(queries[view]) != len(chunks):
                raise ValueError("The query batch count does not match the expected matrix coordinates.")
            axes[axis][view] = _view(views[view], chunks, expected, axis, view, len(dates), raw["definition_error"])
    comparisons = {"matrix_vs_scalar": {axis: _compare(views["scalar"], views["matrix"])
                                        for axis, views in axes.items()}, "fact_vs_dimension": {}}
    if "fact" in axes and "dimension" in axes:
        comparisons["fact_vs_dimension"] = {v: _compare(axes["fact"][v], axes["dimension"][v]) for v in VIEWS}
    return {"engine": raw["engine"], "version": raw["version"], "recorded_utc": recording["recorded_utc"],
            "input_sha256": recording["input_sha256"], "ledger_lock_sha256": request["ledger_lock_sha256"],
            "definition_error": raw["definition_error"], "domain": domain, "axes": axes, "comparisons": comparisons}


def _label(value):
    # Native diagnostics and store labels may contain Markdown syntax or table separators.
    text = escape(str(value), quote=False)
    return re.sub(r"([\\\x60|*_\[\]~])", r"\\\1", " ".join(text.splitlines()))


def _number(value):
    if value is None:
        return "BLANK"
    # Decimal avoids overflowing a finite measure when scaling it for display.
    if value == 0:
        return "0%"
    percent = Decimal(f"{value:.12g}").scaleb(2).normalize()
    return format(percent, "f" if -5 <= percent.adjusted() <= 9 else "e") + "%"


def render_markdown(evaluation):
    d = evaluation["domain"]
    stores = EXAMPLE_STORES if evaluation.get("ledger_lock_sha256") == EXAMPLE_DIGEST else {}
    lines = ["# Gross margin by date axis", "",
             f"{_label(evaluation['engine'])} {_label(evaluation['version'])}. "
             f"The ledger contains {d['transactions']} transactions across {d['stores']} stores. Each layout has {d['expected_cells']} expected cells.",
             f"The calendar spans {d['calendar_days']} days. Sales occurred on {d['occupied_store_days']} store-days. "
             f"The scoring domain excludes the other {d['no_transaction_store_days']} store-days without transactions.",
             "Store-day rows, store subtotals, and the grand total use the full ledger. Scores compare a transaction-based calculation with a native reference measure. The author's monthly filters and hand-calculated expectations are archived separately in lock.json."]
    if "source" in evaluation:
        label = "Submitted measure" if evaluation["source"] == "user" else _label(evaluation["source"])
        lines.extend(["", f"Candidate: {label}. [Original measure](candidate.json) · [Queries](request.json) · [Native response](native.json)"])
    if "expression_sha256" in evaluation:
        lines.append("Candidate expression SHA-256: " + _label(evaluation["expression_sha256"]) + ".")
    lines.extend(["", "## Scores", "", "A cell enters the numeric comparison when the transactions, context, and both references agree. "
                  "A candidate evaluation error counts as a failure. Definition and batch errors are recorded separately.",
                  "", "| Date field | Layout | Passed / scorable | Mismatch | Evaluation error | Excluded | Unexpected rows |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: |"])
    for axis, views in evaluation["axes"].items():
        for view, info in views.items():
            s = info["summary"]
            ratio = f"{s['passed']}/{s['scored']}" if s["scored"] else "No scorable cells"
            lines.append(f"| {AXES[axis]} | {LABELS[view]} | {ratio} | {s['mismatch']} | {s['candidate_error']} | "
                         f"{s['expected_cells'] - s['scored']} | {s['unexpected']} |")
    if evaluation["definition_error"] is not None:
        lines.extend(["", "Measure definition failed. " + _label(evaluation["definition_error"])])
    lines.extend(["", "## Paired cell comparisons", "", "| Left → right | Comparable | Left only | Right only | Both correct | Both failed | Excluded |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    pairings = [(AXES[a] + " · Single cell → Matrix", c) for a, c in evaluation["comparisons"]["matrix_vs_scalar"].items()]
    pairings.extend((LABELS[v] + " · Fact date → Date dimension", c)
                    for v, c in evaluation["comparisons"]["fact_vs_dimension"].items())
    for title, c in pairings:
        lines.append(f"| {title} | {c['comparable']} | {c['left_correct_only']} | {c['right_correct_only']} | "
                     f"{c['both_correct']} | {c['both_failed']} | {c['excluded']} |")
    lines.extend(["", "## Cell results", "", "Gross margins are displayed as percentages. The raw ratios are in evaluation.json. BLANK and 0% are distinct results. A dash marks a missing observation."])
    for axis, views in evaluation["axes"].items():
        for view, info in views.items():
            lines.extend(["", f"### {AXES[axis]} · {LABELS[view]}", ""])
            for e in info["query_errors"]:
                lines.append(f"Batch {e['batch'] + 1} failed. {_label(e['message'])}")
            for extra in info["unexpected_rows"]:
                parts = [extra[k] for k in COORDINATE]
                lines.append(f"Unexpected coordinate {_label(parts)} returned {extra['row_count']} rows.")
            if not info["cells"]:
                lines.append("The ledger has no coordinates with transactions.")
                continue
            lines.extend(["", "| Store | Date or level | Transaction IDs | Revenue | Cost | Python reference | Native reference | Candidate value | Visible dates | Result |",
                          "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"])
            for cell in info["cells"]:
                native = cell.get("native")
                ids = ", ".join(map(str, cell["line_ids"]))
                candidate = "—"
                if native and not native["CandidateError"] and evaluation["definition_error"] is None:
                    candidate = _number(native["CandidateValue"])
                day = cell["day"] or ("Grand total" if cell["store_rolled"] else "Store subtotal")
                state = STATES[cell["state"]]
                if cell["state"] == "evidence_disagreement":
                    state += " (" + ", ".join(cell["evidence_mismatches"]) + ")"
                lines.append(f"| {_label(stores.get(cell['store'], cell['store']) or 'Company')} | {_label(day)} | {ids} | {cell['revenue']} | "
                             f"{cell['cost']} | {_number(cell['expected'])} | {_number(native['MarginValue']) if native else '—'} | "
                             f"{candidate} | {native['VisibleDimensionDates'] if native else '—'} | {state} |")
    return "\n".join(lines) + "\n"
