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
