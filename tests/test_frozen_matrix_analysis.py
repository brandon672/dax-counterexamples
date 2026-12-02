from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest

if not __package__:
    import _checkout


STUDY = Path(__file__).resolve().parents[1] / "studies" / "matrix-context"
SPEC = importlib.util.spec_from_file_location("frozen_matrix_analysis", STUDY / "frozen" / "analysis.py")
analysis = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(analysis)


def fixture():
    # Only the previously released engineering example is used to exercise the analysis.
    example = json.loads((STUDY / "example" / "evaluation.json").read_bytes())
    names = ("weights", "zero-cost", "cross-store", "sparse")
    protocol = {
        "axes": ["fact", "dimension"], "views": ["scalar", "matrix"], "seed": 7,
        "engine_version": example["version"],
        "models": {m: {"source": m, "expression_sha256": m} for m in analysis.MODEL_ORDER},
        "ledgers": [{"id": n, "title": n, "domain": example["domain"], "lock_sha256": n} for n in names],
    }
    records = {}
    for name in names:
        for model in analysis.MODEL_ORDER:
            record = deepcopy(example)
            record.update(source=model, expression_sha256=model, ledger_lock_sha256=name)
            if model == "phi":
                for views in record["axes"].values():
                    for layout in views.values():
                        for cell in layout["cells"]:
                            cell["native"]["CandidateValue"] = cell["expected"]
                            cell["state"] = "passed"
            records[name, model] = record
    return protocol, records


class FrozenMatrixAnalysisTests(unittest.TestCase):
    def test_pair_keys_model_denominators_and_rollup_domains(self):
        protocol, records = fixture()
        records["weights", "qwen"]["axes"]["dimension"]["matrix"]["cells"].reverse()
        summary = analysis.summarize(protocol, records)
        self.assertEqual(len(summary["configurations"]), 32)
        a = summary["axis_effect"]["matrix"]
        self.assertEqual((a["comparable"], a["right_only"], a["left_only"], a["different_values"]), (72, 16, 0, 16))
        self.assertEqual(a["changed_models"], ["qwen"])
        self.assertEqual(a["comparable_models"], ["phi", "qwen"])
        rollup = summary["rollup_effect"]["dimension"]["matrix"]
        self.assertEqual((rollup["eligible"], rollup["with_rollup_error"], rollup["all_rollups_passed"]), (8, 4, 4))
        self.assertEqual(summary["historical"]["formulas"][0]["status"], "no_new_failure")
        self.assertIn("Both failed", analysis.render_markdown(summary))

    def test_missing_archive_and_transaction_mismatch_are_excluded_and_reported(self):
        protocol, records = fixture()
        records["weights", "phi"] = None
        cell = records["zero-cost", "qwen"]["axes"]["dimension"]["matrix"]["cells"][0]
        cell["line_ids"] = [99999]
        summary = analysis.summarize(protocol, records)
        pair = summary["axis_effect"]["matrix"]
        self.assertEqual((pair["expected"], pair["excluded"], pair["different_transactions"], pair["unavailable"]),
                         (72, 10, 1, 9))
        self.assertEqual(summary["historical"]["undetermined"], 1)
        empty = summary["configurations"][4]
        self.assertFalse(empty["acquired"])
        self.assertEqual((empty["expected"], empty["scored"], empty["states"]["unavailable"]), (9, 0, 9))

    def test_partial_rollup_errors_are_decisive_but_partial_success_is_unresolved(self):
        protocol, records = fixture()
        for model in ("qwen", "phi"):
            cells = records["weights", model]["axes"]["dimension"]["matrix"]["cells"]
            next(c for c in cells if c["level"] == "total")["state"] = "query_error"
        report = analysis.summarize(protocol, records)
        r = report["rollup_effect"]["dimension"]["matrix"]
        self.assertEqual((r["eligible"], r["with_rollup_error"], r["unresolved_rollups"], r["partial_rollups"]),
                         (8, 4, 1, 2))

    def test_candidate_error_and_new_whole_formula_failure(self):
        protocol, records = fixture()
        views = records["weights", "phi"]["axes"]["fact"]
        cell = views["matrix"]["cells"][0]
        cell.update(state="candidate_error")
        cell["native"].update(CandidateError=True, CandidateValue=None)
        report = analysis.summarize(protocol, records)
        g = report["grouping_effect"]["fact"]
        self.assertEqual((g["left_only"], g["comparable"], g["value_pairs"]), (1, 72, 71))
        self.assertEqual(report["historical"]["new_matrix_failure"], 1)
        # A new scalar error elsewhere rules out a matrix-only whole-formula regression.
        other = views["scalar"]["cells"][-1]
        other["state"] = "mismatch"
        other["native"]["CandidateValue"] = 0.123
        report = analysis.summarize(protocol, records)
        self.assertEqual(report["historical"]["formulas"][0]["status"], "already_failed_scalar")

    def test_different_wrong_values_and_blank_zero(self):
        protocol, records = fixture()
        views = records["weights", "qwen"]["axes"]["fact"]
        a, b = (layout["cells"][0] for layout in (views["scalar"], views["matrix"]))
        # The engineering example's first expected value is BLANK.
        self.assertIsNone(a["expected"])
        a["native"]["CandidateValue"] = 0
        a["state"] = "mismatch"
        report = analysis.summarize(protocol, records)
        self.assertEqual(report["grouping_effect"]["fact"]["right_only"], 1)
        b["native"]["CandidateValue"] = 0.45
        b["state"] = "mismatch"
        report = analysis.summarize(protocol, records)
        pair = report["grouping_effect"]["fact"]
        self.assertEqual((pair["right_only"], pair["left_only"], pair["different_values"]), (0, 0, 1))

    def test_incomplete_grid_wrong_engine_and_duplicate_coordinate_are_rejected(self):
        protocol, records = fixture()
        with self.assertRaisesRegex(ValueError, "scheduled"):
            analysis.summarize(protocol, {})
        entry = records["weights", "phi"]
        entry["version"] = "wrong"
        with self.assertRaisesRegex(ValueError, "engine"):
            analysis.summarize(protocol, records)
        entry["version"] = protocol["engine_version"]
        cells = entry["axes"]["dimension"]["matrix"]["cells"]
        cells[0] = cells[1]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            analysis.summarize(protocol, records)
