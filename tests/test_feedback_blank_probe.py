"""Checks for the single post-hoc transformation and its archived 40 paired cells."""
from copy import deepcopy
import unittest

if not __package__:
    import _checkout

from daxlab import read_json
from studies.feedback import blank_probe


class BlankProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.req, cls.formulas = blank_probe.inputs()
        cls.record = read_json(blank_probe.RECORD)

    def test_the_only_change_is_the_outer_coalesce(self):
        source, wrapped = self.formulas
        self.assertEqual(source["id"], "codex-initial-qwen-coder-7b-02")
        self.assertEqual(wrapped["expression"], "COALESCE((" + source["expression"] + "), 0)")
        self.assertEqual(set(t["id"] for t in self.req["tasks"]), {"02"})

    def test_observed_outcomes_and_partitions(self):
        rows = blank_probe.compare(self.req, self.formulas, self.record)
        self.assertEqual({p: (r["n"],r["original_pass"],r["wrapped_pass"]) for p,r in rows.items()},
                         {"All": (40,21,40), "Development": (25,13,25), "Original held-out": (10,4,10), "Transfer": (5,4,5)})
        self.assertEqual(rows["All"]["corrected_blank"], 19)
        self.assertEqual(rows["All"]["regressions"], 0)

    def test_blank_values_are_not_errors_and_missing_cells_fail_replay(self):
        rec = deepcopy(self.record)
        cells = rec["result"]["cells"]
        index, row = next((i, r) for i, r in enumerate(cells)
                          if r["formula"] == blank_probe.SOURCE and r["value"] is None)
        cells.pop(index)
        with self.assertRaises(ValueError):
            blank_probe.compare(self.req, self.formulas, rec)
        rec["result"]["errors"].append({"formula": row["formula"], "case": row["case"],
                                       "scope": row["scope"], "message": "Unavailable cell."})
        all_rows = blank_probe.compare(self.req, self.formulas, rec)["All"]
        self.assertEqual(all_rows["original_error"], 1)
        self.assertEqual(all_rows["corrected_blank"], 18)
