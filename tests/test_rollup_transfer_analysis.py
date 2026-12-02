"""Synthetic data only: regression tests for paired release and exclusion counts."""
import importlib.util
from pathlib import Path
import unittest


PATH = Path(__file__).resolve().parents[1] / "studies" / "rollup-transfer" / "analysis.py"
SPEC = importlib.util.spec_from_file_location("rollup_transfer_analysis", PATH)
analysis = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(analysis)
SELECTED = [("A", "2024-01-01"), ("A", "2024-01-02"), ("B", "2024-01-01")]


def cell(level, store=None, day=None):
    return dict(level=level, store=store, day=day, state="pass", actual=1, expected=1)


def example(variant, breaks=(), *, audit_wrong=True, task="t", model="m", expression=None):
    ledgers = {}
    for name in ("screen", "audit_a", "audit_b"):
        rows = [cell("detail", store, f"2024-01-0{i}") for store in ("A", "B") for i in (1, 2, 3)]
        ledgers[name] = rows + [cell("subtotal", "A"), cell("subtotal", "B"), cell("total")]
    for index in breaks:
        ledgers["screen"][index].update(state="wrong", actual=0)
    if audit_wrong:
        ledgers["audit_b"][8].update(state="wrong", actual=None)
    return dict(id=f"{task}-{model}-{variant}", task=task, model=model, variant=variant, status="extracted",
                expression=expression or f"formula-{variant}", ledgers=ledgers)


class RollupTransferAnalysisTests(unittest.TestCase):
    def test_paired_misses_exclusions_and_adjudication_are_candidate_level(self):
        rows = [example("both"), example("D", [7]), example("H", [2]), example("none", [0]),
                example("passes", audit_wrong=False), example("bad-syntax")]
        rows[-1]["ledgers"]["audit_b"][0].update(state="definition_error")
        rows.append(dict(id="absent", model="m", task="t", variant="absent", status="unextractable"))
        rows[0]["ledgers"]["audit_a"][0].update(state="candidate_error", actual=None)
        result = analysis.analyze(reversed(rows), SELECTED)
        c = result["overall"]
        self.assertEqual((c["attempts"], c["defined"], c["audit_fails"]), (7, 5, 4))
        self.assertEqual((c["unextractable"], c["definition_error"]), (1, 1))
        self.assertEqual((c["detail_admitted"], c["hierarchy_admitted"]), (3, 3))
        self.assertEqual((c["detail_false_admitted"], c["hierarchy_false_admitted"]), (2, 2))
        self.assertEqual((c["false_admission_difference_pp"], c["screen_all_detail_pass_rollup_fails"]), (0, 1))
        self.assertEqual(list(c["paired_false_admissions"].values()), [1, 1, 1, 1])
        item = next(r for r in result["candidates"] if r["variant"] == "both")
        self.assertEqual((item["audit_wrong_cells"], item["audit_error_cells"]), (1, 1))
        self.assertEqual(item["audit_first_failure"]["state"], "candidate_error")
        self.assertEqual(item["detail_pass_rollup_fails"]["audit_b"]["actual"], None)
        self.assertIn("2/4 (50.0%)", analysis.markdown(result))
        self.assertIn("evaluation error", analysis.markdown(result))

    def test_sensitivity_deduplicates_within_task_and_model_only(self):
        rows = [example("b", expression="SUM(X)"), example("a", expression="SUM(X)"),
                example("a", expression="SUM(X)", task="t2"), example("a", expression="SUM(X)", model="m2")]
        summary = analysis.analyze(rows, SELECTED)
        self.assertEqual(summary["overall"]["attempts"], 4)
        self.assertEqual(summary["unique_expression"]["attempts"], 3)
        self.assertEqual(set(summary["representative_ids"]), {"t-m-a", "t2-m-a", "t-m2-a"})
        self.assertEqual(summary["by_task"]["t"]["attempts"], 3)
        self.assertEqual(summary["by_model"]["m"]["attempts"], 3)

    def test_rejects_missing_and_duplicate_coordinates_and_missing_selected(self):
        row = example("x")
        row["ledgers"]["audit_a"].pop()
        with self.assertRaises(ValueError):
            analysis.analyze([row], SELECTED)
        row = example("x")
        row["ledgers"]["screen"][0] = row["ledgers"]["screen"][1].copy()
        with self.assertRaises(ValueError):
            analysis.analyze([row], SELECTED)
        with self.assertRaises(ValueError):
            analysis.analyze([example("x")], [*SELECTED[:2], ("missing", "2024-01-01")])

    def test_no_confirmed_errors_has_no_empirical_rate(self):
        summary = analysis.analyze([example("ok", audit_wrong=False)], SELECTED)
        self.assertIsNone(summary["overall"]["false_admission_difference_pp"])
        report = analysis.markdown(summary)
        self.assertIn("— (0 eligible)", report)
        self.assertIn("No response met that condition", report)
