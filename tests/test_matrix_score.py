from copy import deepcopy
from pathlib import Path
import unittest

if not __package__:
    import _checkout

from daxlab import input_hash, read_json
from ledger_model import template, lock
from matrix_queries import build_request, SCALAR_BATCH_SIZE
from matrix_score import evaluate, render_markdown


PREFLIGHT = Path(__file__).resolve().parents[1] / "studies" / "matrix-context" / "preflight"


def demo():
    # The preflight is archived engine data. Adapt column names only, retaining its two-day model.
    case = read_json(PREFLIGHT / "fixture.json")["case"]
    request = {"case": case, "queries": {}, "ledger_lock_sha256": "test ledger"}
    axes = {}
    for axis in ("fact", "dimension"):
        native = read_json(PREFLIGHT / f"native-{axis}.json")
        request["queries"][axis] = {v: [(PREFLIGHT / f"{v}-{axis}.dax").read_text(encoding="utf-8")]
                                    for v in ("matrix", "scalar")}
        axes[axis] = {}
        for view in ("matrix", "scalar"):
            rows = native[view]
            for row in rows:
                row["CandidateValue"] = row.pop("QwenValue")
                row["CandidateError"] = False
            axes[axis][view] = {"rows": list(reversed(rows)), "errors": []}
    return request, {"input_sha256": input_hash(request), "recorded_utc": "2026-12-02", "result": {
        "engine": "Tabular", "version": "17.0.83.18", "definition_error": None, "axes": axes}}


class MatrixScoreTests(unittest.TestCase):
    def test_preflight_rows_are_paired_by_key_and_match_new_and_old_dates(self):
        q, r = demo()
        result = evaluate(q, r)
        self.assertEqual(result["domain"]["no_transaction_store_days"], 1)
        for view in ("matrix", "scalar"):
            a = result["axes"]["fact"][view]
            b = result["axes"]["dimension"][view]
            self.assertEqual((a["summary"]["passed"], b["summary"]["passed"]), (2, 4))
            self.assertTrue(b["summary"]["details_pass_rollup_fails"])
            self.assertFalse(a["summary"]["details_pass_rollup_fails"])
            totals = [c for c in a["cells"] if c["level"] == "total"]
            self.assertEqual((totals[0]["expected"], totals[0]["line_ids"]), (.35, [1, 2, 3]))
            moves = result["comparisons"]["fact_vs_dimension"][view]
            self.assertEqual((moves["right_correct_only"], moves["different_values"], moves["comparable"]),
                             (2, 2, 6))
        self.assertTrue(all(p["different_values"] == 0 for p in result["comparisons"]["matrix_vs_scalar"].values()))
        self.assertIn("2/6", render_markdown(result))
        result.update(source="user", expression_sha256="1234abcdef")
        report = render_markdown(result)
        for token in ("40%", "35%", "BLANK", "Submitted measure", "1234abcdef", "hand-calculated expectations"):
            self.assertIn(token, report)

    def test_unpaired_row_reference_disagreement_and_zero_are_distinct(self):
        q, r = demo()
        data = r["result"]["axes"]["fact"]["matrix"]["rows"]
        by_key = {(row["Store"], row["Day"]): row for row in data}
        # A zero is a numerical mismatch for the West day; a failed evaluation is a separate cause.
        by_key["West", "2025-05-01"]["CandidateValue"] = 0
        by_key["West", None]["CandidateError"] = True
        by_key["East", "2025-05-01"]["VisibleDimensionDates"] = 1
        by_key["East", None]["MarginValue"] = .99
        data.append(deepcopy(by_key[None, None]))
        data.remove(by_key["East", "2025-05-02"])
        data.append({**by_key[None, None], "Store": "extra", "StoreRolled": False})
        result = evaluate(q, r)
        s = result["axes"]["fact"]["matrix"]["summary"]
        self.assertEqual([s[k] for k in ("passed", "mismatch", "candidate_error", "duplicate", "missing",
                                         "reference_disagreement", "evidence_disagreement", "unexpected", "scored")],
                         [0, 1, 1, 1, 1, 1, 1, 1, 2])
        self.assertIsNone(s["details_pass_rollup_fails"])
        comparison = result["comparisons"]["matrix_vs_scalar"]["fact"]
        self.assertEqual((comparison["comparable"], comparison["value_pairs"], comparison["left_correct_only"]),
                         (2, 1, 2))
        self.assertIn("| 0% |", render_markdown(result))

    def test_definition_failure_and_failed_query_are_not_numerical_blanks(self):
        q, r = demo()
        r["result"]["definition_error"] = "Could not compile the supplied measure."
        for views in r["result"]["axes"].values():
            for info in views.values():
                for row in info["rows"]:
                    row["CandidateValue"] = None
        r["result"]["axes"]["fact"]["matrix"] = {"rows": [], "errors": [{"batch": 0, "message": "timeout"}]}
        result = evaluate(q, r)
        matrix = result["axes"]["fact"]["matrix"]
        self.assertEqual(matrix["summary"]["query_error"], 6)
        self.assertEqual(result["axes"]["fact"]["scalar"]["summary"]["definition_error"], 6)
        self.assertEqual(result["comparisons"]["fact_vs_dimension"]["scalar"]["comparable"], 0)
        self.assertIn("No scorable cells", render_markdown(result))

    def test_batch_error_leaves_other_batches_diagnosable(self):
        draft = template("07")
        draft["tables"]["Sales"] = [{"Store": f"S{i}", "SaleDate": "2025-05-03", "LineID": i, "Revenue": 1, "Cost": 0}
                                    for i in range(SCALAR_BATCH_SIZE)]
        q = build_request(lock(draft), "0", ["fact"])
        self.assertGreater(len(q["queries"]["fact"]["scalar"]), 1)
        r = {"input_sha256": input_hash(q), "recorded_utc": "now", "result": {"engine": "mock", "version": "1",
             "definition_error": None, "axes": {"fact": {"matrix": {"rows": [], "errors": []},
             "scalar": {"rows": [], "errors": [{"batch": 0, "message": "unavailable"}]}}}}}
        result = evaluate(q, r)
        summary = result["axes"]["fact"]["scalar"]["summary"]
        self.assertEqual((summary["query_error"], summary["missing"]), (SCALAR_BATCH_SIZE, SCALAR_BATCH_SIZE + 1))
        self.assertFalse(result["comparisons"]["fact_vs_dimension"])

    def test_empty_ledger_and_invalid_recording(self):
        q = build_request(lock(template("07")), "0", ["dimension"])
        r = {"input_sha256": input_hash(q), "recorded_utc": "now", "result": {"engine": "mock", "version": "1",
             "definition_error": None, "axes": {"dimension": {v: {"rows": [], "errors": []} for v in ("scalar", "matrix")}}}}
        result = evaluate(q, r)
        self.assertEqual(result["axes"]["dimension"]["scalar"]["summary"]["scored"], 0)
        self.assertIn("No scorable cells", render_markdown(result))
        r["input_sha256"] = "different"
        with self.assertRaisesRegex(ValueError, "digest"):
            evaluate(q, r)
        q, r = demo()
        row = r["result"]["axes"]["dimension"]["scalar"]["rows"][0]
        for field, bad in (("CandidateValue", True), ("MarginValue", float("inf")), ("StoreRolled", 1),
                           ("ScopeValue", False), ("CandidateValue", 10 ** 1000)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                current = dict(row)
                try:
                    row[field] = bad
                    evaluate(q, r)
                finally:
                    row.update(current)

    def test_duplicate_error_batch_and_simultaneous_results_fail(self):
        q, r = demo()
        view = r["result"]["axes"]["dimension"]["scalar"]
        issue = {"batch": 0, "message": "failed"}
        view["errors"].append(issue)
        with self.assertRaisesRegex(ValueError, "both"):
            evaluate(q, r)
        view["errors"].append(issue)
        with self.assertRaisesRegex(ValueError, "unique"):
            evaluate(q, r)
