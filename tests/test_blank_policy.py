"""Policy eligibility and the public command's independent release check."""
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import bench
from bench_data import reference
from blank_policy import classify_policy, decide, make_patch
from daxlab import input_hash, read_json
from experiment import dataset


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.task = {"id": "02", "prompt": "按人去重，空集显示 0。", "cases": [
            {"id": "ledger-" + split, "split": split, "scopes": [{"id": "total"}]}
            for split in ("base", "dev", "probe", "heldout")]}
        self.checks = [dict(case="ledger-" + split, split=split, scope="total", expected=v,
                            actual=v if v else None, state="pass" if v else "mismatch")
                       for split, v in [("base", 4), ("dev", 0), ("probe", 0)]]

    def test_classification_is_read_from_the_published_text(self):
        tasks = dataset()
        self.assertEqual([classify_policy(t["prompt"]) for t in tasks],
                         ["unspecified", *["explicit_zero"] * 5, *["preserve_blank"] * 3,
                          "explicit_zero", "preserve_blank", "preserve_blank"])
        self.assertEqual(classify_policy("空集显示 0。另一个筛选返回 BLANK()。"), "unspecified")
        self.assertEqual(classify_policy("空集显示 0.5。"), "unspecified")
        self.assertEqual(classify_policy("不要求空集显示 0。"), "unspecified")
        self.assertEqual(classify_policy(""), "unspecified")

    def test_only_blank_to_zero_failures_with_nonzero_control_qualify(self):
        result = decide(self.task, self.checks)
        self.assertEqual((result["status"], result["evidence_count"], result["nonzero_controls"]),
                         ("suggest", 2, 1))
        for delta, reason in [({"state": "error", "actual": None}, "execution_error"),
                              ({"state": "mismatch", "actual": -1}, "mixed_failure"),
                              ({"state": "pass", "expected": 0, "actual": 0}, "no_nonzero_control")]:
            checks = [{**self.checks[0], **delta}, *self.checks[1:]]
            with self.subTest(delta=delta):
                self.assertEqual(decide(self.task, checks)["reason_code"], reason)
        fixed = [{**c, "state": "pass", "actual": c["expected"]} for c in self.checks]
        self.assertEqual(decide(self.task, fixed)["reason_code"], "no_blank_mismatch")
        for prompt in ("按实际报表决定。", "无法计算时返回 BLANK()。"):
            self.assertEqual(decide({**self.task, "prompt": prompt}, self.checks)["status"], "abstain")

    def test_rejects_partial_duplicate_inconsistent_or_unseen_observations(self):
        base = self.checks[0]
        for bad in ([], self.checks[:-1], [base, base, *self.checks[2:]],
                    [{**base, "state": "mismatch"}, *self.checks[1:]],
                    [{**base, "state": "unobserved"}, *self.checks[1:]],
                    *[[*self.checks, {**base, "split": split}] for split in
                      ("heldout", "transfer", "challenge", "unknown")]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decide(self.task, bad)

    def test_patch_preserves_line_comments(self):
        for comment in ("// business rule", "-- business rule"):
            expr = "[Existing] " + comment
            self.assertEqual(make_patch(expr), "COALESCE((\n" + expr + "\n), 0)")
        with self.assertRaises(ValueError):
            make_patch(" \n")


class SuggestCommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "input.dax"
        self.original = b'[Buyers] = DISTINCTCOUNT(Sales[CustomerID]) -- original\r\n'
        self.path.write_bytes(self.original)
        self.out = self.root / "run"
        self.args = Namespace(task="02", formula=self.path, out=self.out)

    @staticmethod
    def recording(req, fail_challenge=False):
        cells = []
        for task in req["tasks"]:
            for case in task["cases"]:
                for scope in case["scopes"]:
                    expected = reference(task["id"], case, scope)
                    for f in req["formulas"]:
                        value = expected
                        if f["id"].startswith("user-") and expected == 0:
                            value = None
                        if not f["id"].startswith("gold-") and fail_challenge and case["split"] == "challenge":
                            value = 888
                        cells.append(dict(case=case["id"], scope=scope["id"], formula=f["id"], value=value))
        return {"input_sha256": input_hash(req), "result": {"cells": cells, "errors": []}}

    def run_report(self, engine):
        with patch.object(bench, "run_engine", side_effect=engine) as run, redirect_stdout(StringIO()):
            self.assertEqual(bench.suggest_candidate(self.args), 0)
        self.assertEqual(self.path.read_bytes(), self.original)
        return read_json(self.out / "suggestion.json"), run.call_args_list

    def test_verified_after_testing_the_full_pair(self):
        report, calls = self.run_report(self.recording)
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["input_text"], self.original.decode("utf-8"))
        self.assertEqual(len(calls), 2)
        dev, full = [call.args[0] for call in calls]
        self.assertEqual({c["split"] for c in dev["tasks"][0]["cases"]}, {"base", "dev", "probe"})
        self.assertEqual({c["split"] for c in full["tasks"][0]["cases"]},
                         {"base", "dev", "probe", "heldout", "transfer", "challenge"})
        self.assertEqual(len(full["formulas"]), 3)  # gold, original and proposed
        self.assertEqual((self.out / "suggested.dax").read_text(encoding="utf-8").rstrip(),
                         make_patch(report["original_expression"]))
        verification = report["verification"]
        self.assertGreater(verification["improvements"], 0)
        self.assertEqual((verification["proposed_pass"], verification["regressions"]), (verification["cells"], 0))
        self.assertEqual(verification["cells"], len(verification["checks"]))
        with patch.object(bench, "run_engine") as engine, self.assertRaises(ValueError):
            bench.suggest_candidate(self.args)
        engine.assert_not_called()

    def test_withheld_even_if_no_prior_pass_regressed(self):
        report, _ = self.run_report(lambda req: self.recording(req, fail_challenge=True))
        self.assertEqual(report["decision"]["status"], "suggest")
        self.assertEqual(report["status"], "withheld")
        self.assertEqual(report["verification"]["regressions"], 0)
        self.assertGreater(report["verification"]["partitions"]["challenge"]["outside_policy"], 0)
        self.assertFalse((self.out / "suggested.dax").exists())

    def test_abstained_before_loading_any_validation_cells(self):
        self.args.task = "07"
        report, calls = self.run_report(self.recording)
        self.assertEqual(len(calls), 1)
        self.assertEqual(report["status"], "abstained")
        self.assertEqual(report["policy"], "preserve_blank")
        self.assertIsNone(report["verification"])
        self.assertFalse((self.out / "suggested.dax").exists())

    def test_regression_in_challenge_blocks_an_otherwise_good_patch(self):
        def regression(req):
            rec = self.recording(req)
            if len(req["formulas"]) == 3:
                challenge = next(c["id"] for c in req["tasks"][0]["cases"] if c["split"] == "challenge"
                                 and any(reference("02", c, s) for s in c["scopes"]))
                cell = next(row for row in rec["result"]["cells"] if row["formula"] == "proposed-02"
                            and row["case"] == challenge and row["value"])
                cell["value"] = 888
            return rec
        report, _ = self.run_report(regression)
        self.assertEqual(report["status"], "withheld")
        self.assertEqual(report["verification"]["regressions"], 1)
        self.assertFalse((self.out / "suggested.dax").exists())

    def test_validation_error_leaves_no_partial_output(self):
        def broken(req):
            rec = self.recording(req)
            if len(req["formulas"]) == 3:
                rec["result"]["cells"].pop()
            return rec
        with patch.object(bench, "run_engine", side_effect=broken), self.assertRaises(ValueError):
            bench.suggest_candidate(self.args)
        self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_output_error_cleans_staging_files(self):
        self.args.task = "07"
        with (patch.object(bench, "run_engine", side_effect=self.recording),
              patch.object(bench, "suggestion_markdown", side_effect=OSError("write interrupted")),
              self.assertRaises(OSError)):
            bench.suggest_candidate(self.args)
        self.assertEqual(list(self.root.iterdir()), [self.path])


if __name__ == "__main__":
    unittest.main()
