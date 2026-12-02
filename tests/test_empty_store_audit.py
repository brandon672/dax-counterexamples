"""Boundaries and observed transitions for the task 01 display-rule sensitivity audit."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if not __package__:
    import _checkout

from audit_empty_store import alternate_state, audit, context_inventory, write_report
from experiment import dataset


class EmptyStoreAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = audit()

    def test_rule_requires_observed_blank_on_an_empty_task01_ledger(self):
        cell = {"state": "mismatch", "expected": 0, "actual": None}
        self.assertEqual(alternate_state("01", cell, 0), "pass")
        self.assertEqual(alternate_state("01", cell, 1), "mismatch")
        self.assertEqual(alternate_state("02", cell, 0), "mismatch")
        self.assertEqual(alternate_state("01", cell | {"state": "error"}, 0), "error")
        self.assertEqual(alternate_state("01", cell | {"expected": 1}, 0), "mismatch")
        self.assertEqual(alternate_state("01", cell | {"actual": 2}, 0), "mismatch")
        self.assertEqual(alternate_state("01", cell | {"state": "pass", "actual": 0}, 0), "pass")

    def test_scope_counts_rows_and_accepts_only_the_frozen_filters(self):
        t = dataset()[0]
        counts = context_inventory(t)
        self.assertEqual(counts["01-base", "store-C"]["transactions"], 0)
        self.assertEqual(counts["01-base", "all"]["transactions"], 3)
        t["cases"][0]["scopes"][0]["filters"] = [{"table": "D", "column": "Day", "values": []}]
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            context_inventory(t)

    def test_fixed_sample_transitions_are_paired_and_other_tasks_stay_fixed(self):
        r = self.result
        self.assertEqual((r["whole_study"]["initial"]["n"], r["whole_study"]["repairs"]["n"]), (24, 37))
        for part in ("development", "heldout", "all"):
            self.assertEqual(r["whole_study"]["initial"][part], {"strict": 1, "alternate": 2})
            self.assertEqual(r["whole_study"]["repairs"][part], {"strict": 0, "alternate": 3})
        self.assertEqual({arm: row["n"] for arm, row in r["task01_by_arm"].items()},
                         {"initial": 2, "ordinary": 1, "random": 1, "compact": 1, "compiler": 1})
        changed = r["changed_cells"]
        self.assertEqual(len(changed), 32)
        self.assertEqual(sum(c["split"] == "heldout" for c in changed), 4)
        self.assertTrue(all(c["case"].startswith("01-") and c["transactions"] == 0
                            and c["actual"] is None and c["state"] == "mismatch" for c in changed))
        self.assertEqual(set(r["repairs_with_already_passing_parent"]),
                         {f"{arm}-qwen-coder-7b-01" for arm in ("ordinary", "random", "compact")})
        phi = [f for f in r["task01_formulas"] if f["model"] == "phi4-mini"]
        self.assertEqual(len(phi), 2)
        self.assertTrue(all(f["strict"]["all"] == f["alternate"]["all"] == "error" for f in phi))

    def test_report_is_reproducible_and_rejects_existing_output(self):
        with TemporaryDirectory() as tmp:
            first = Path(tmp) / "first"
            second = Path(tmp) / "second"
            write_report(first, self.result)
            write_report(second, self.result)
            self.assertEqual(json.loads((first / "audit.json").read_text(encoding="utf-8")), self.result)
            for file in ("audit.md", "audit.json"):
                self.assertEqual((first / file).read_bytes(), (second / file).read_bytes())
            (first / "audit.md").write_text("reviewer note", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                write_report(first, self.result)
            self.assertEqual((first / "audit.md").read_text(encoding="utf-8"), "reviewer note")
