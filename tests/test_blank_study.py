import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

if not __package__:
    import _checkout

from blank_study import RECORDS, checked_plan, compare_cells, evaluate, freeze, report
from daxlab import read_json


class BlankStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = evaluate()

    def test_all_archived_candidates_and_reference_controls_are_paired(self):
        rows = self.data["rows"]
        self.assertEqual(Counter(r["group"] for r in rows), {"draft": 24, "repair": 37, "control": 12})
        self.assertEqual(len({r["sample"] for r in rows}), len(rows))
        for row in rows:
            checks = self.data["observations"][row["original"]]
            self.assertEqual({c["split"] for c in checks}, {"challenge"})
            self.assertEqual(len({c["case"] for c in checks}), 2)
            self.assertEqual(row["guarded"], row["all_zero"] if row["decision"]["status"] == "suggest" else row["original"])
            self.assertEqual(row["scores"]["original"]["regressed"], 0)
            self.assertEqual(row["scores"]["original"]["improved"], 0)

    def test_protects_valid_blanks_and_legitimate_zero_margins(self):
        controls = [r for r in self.data["rows"] if r["group"] == "control"]
        self.assertTrue(all(r["scores"]["original"]["pass"] and r["scores"]["guarded"]["pass"] for r in controls))
        margin = next(r for r in controls if r["task"] == "07")
        by_scope = {(c["case"], c["scope"]): c for c in self.data["observations"][margin["all_zero"]]}
        self.assertEqual(by_scope["07-v13-edge", "may-east"]["state"], "mismatch")
        self.assertEqual(by_scope["07-v13-mixed", "may-east"]["state"], "pass")
        self.assertGreater(margin["scores"]["all_zero"]["blank_to_zero_regressions"], 0)

    def test_ablation_recovers_evidence_hidden_by_the_contract_gate(self):
        study = self.data["ablation"]
        drafts = [row for row in study["records"] if row["group"] == "draft"]
        evidence = {row["sample"] for row in drafts if row["selected"]["evidence_only"]}
        guarded = {row["sample"] for row in drafts if row["selected"]["guarded"]}
        self.assertEqual(guarded, {"initial-qwen-coder-7b-05", "initial-phi4-mini-10"})
        self.assertEqual(evidence, guarded | {"initial-qwen-coder-7b-01"})
        summary = study["summary"]["draft"]
        fields = ("selected", "paired_cells", "all_pass", "fixed_cells", "broken_cells")
        expected = {
            "original": (0, 168, 2, 0, 0), "all_zero": (24, 168, 3, 10, 11),
            "contract_only": (12, 168, 3, 7, 0), "evidence_only": (3, 168, 4, 4, 0),
            "guarded": (2, 168, 3, 3, 0),
        }
        self.assertEqual({arm: tuple(stats[k] for k in fields) for arm, stats in summary.items()}, expected)

    def test_ablation_totals_follow_paired_native_observations(self):
        study = self.data["ablation"]
        original_rows = {row["sample"]: row for row in self.data["rows"]}
        self.assertCountEqual((r["sample"] for r in study["records"]), original_rows.keys())
        counts = {}
        for row in study["records"]:
            entry = original_rows[row["sample"]]
            before = self.data["observations"][entry["original"]]
            before_pass = {(c["case"], c["scope"]) for c in before if c["state"] == "pass"}
            for arm, selected in row["selected"].items():
                variant = "all_zero" if selected else "original"
                self.assertEqual(row["variants"][variant]["expression_id"], entry[variant])
                cells = self.data["observations"][entry[variant]]
                after_pass = {(c["case"], c["scope"]) for c in cells if c["state"] == "pass"}
                base_full, revised_full = len(before_pass) == len(before), len(after_pass) == len(cells)
                totals = counts.setdefault((entry["group"], arm), Counter())
                totals.update(records=1, selected=selected, wrapped=entry[variant] != entry["original"],
                              paired_cells=len(cells), correct_cells=len(after_pass), all_pass=revised_full,
                              gained_all_pass=revised_full and not base_full, lost_all_pass=base_full and not revised_full,
                              fixed_cells=len(after_pass - before_pass), broken_cells=len(before_pass - after_pass))
        summary = {(cohort, arm): metrics for cohort, arms in study["summary"].items() for arm, metrics in arms.items()}
        self.assertEqual(summary, {key: dict(totals) for key, totals in counts.items()})

    def test_rejects_missing_duplicate_and_nonpaired_references(self):
        cell = {"case": "ledger", "scope": "may", "expected": 0, "actual": 0, "state": "pass"}
        for revised in ([], [cell, cell], [{**cell, "scope": "june"}], [{**cell, "expected": None}]):
            with self.subTest(revised=revised), self.assertRaises(ValueError):
                compare_cells([cell], revised)

    def test_refuses_changed_frozen_input(self):
        with TemporaryDirectory() as tmp:
            place = Path(tmp)
            self.assertEqual(freeze(place), read_json(RECORDS / "plan.json"))
            (place / "plan.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                checked_plan(place)

    def test_published_markdown_replays(self):
        self.assertEqual(report(self.data), (RECORDS.parent / "REPORT.md").read_text(encoding="utf-8"))
