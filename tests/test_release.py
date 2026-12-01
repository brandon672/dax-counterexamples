"""Regression checks on recorded engine observations, with no Power BI dependency."""

import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cases
import daxlab


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = daxlab.demo_request()
        cls.record = daxlab.read_json(daxlab.RECORDING)
        cls.report = daxlab.evaluate(cls.request, cls.record, "replay")
        cls.items = {item["formula_id"]: item for item in cls.report["evaluations"]}

    def test_hand_calculated_cases(self):
        cases.self_test()

    def test_control_and_candidate_provenance(self):
        daxlab.check_controls(self.report)
        self.assertEqual(len(self.report["evaluations"]), 8)
        generated = [item for item in self.report["evaluations"] if item["kind"] == "candidate"]
        self.assertEqual({item["task"] for item in generated}, {"customers", "receipts"})
        self.assertTrue(all(item["source"] for item in generated))
        self.assertEqual(sum(len(item["cells"]) for item in self.items.values()), 192)

    def test_cross_store_needs_only_data(self):
        failure = self.items["customers-sum-stores"]["witness"]
        self.assertEqual((failure["expected"], failure["actual"]), (3, 4))
        self.assertEqual(failure["scope_id"], "total")
        self.assertTrue(failure["minimal"])
        self.assertFalse(failure["requires_both"])

    def test_cross_month_needs_data_and_filter(self):
        failure = self.items["receipts-order-date"]["witness"]
        self.assertEqual((failure["expected"], failure["actual"]), (20, 100))
        self.assertTrue(failure["requires_both"])
        self.assertEqual(len(failure["removal_checks"]), 2)
        self.assertTrue(all(c["actual"] == c["expected"] for c in failure["removal_checks"]))

    def test_stale_or_incomplete_run_rejected(self):
        stale = copy.deepcopy(self.request)
        stale["cases"][0]["rows"][0]["CustomerID"] = "different"
        with self.assertRaises(ValueError):
            daxlab.index_results(stale, self.record)
        for repeat in (True, False):
            broken = copy.deepcopy(self.record)
            cells = broken["result"]["cells"]
            if repeat:
                cells.append(cells[0])
            else:
                cells.pop()
            with self.assertRaises(ValueError):
                daxlab.index_results(self.request, broken)

    def test_blank_is_retained_and_reported(self):
        changed = copy.deepcopy(self.record)
        cell = next(c for c in changed["result"]["cells"] if c["formula"] == "customers-codex")
        cell["value"] = None
        report = daxlab.evaluate(self.request, changed, "replay")
        candidate = next(e for e in report["evaluations"] if e["formula_id"] == "customers-codex")
        self.assertTrue(candidate["witness"])
        self.assertIn("BLANK", daxlab.render_report(report))


if __name__ == "__main__":
    unittest.main()
