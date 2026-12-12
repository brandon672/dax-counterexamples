"""Checks on the public capture, its search procedure and its deletion certificates."""
from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

if not __package__:
    import _checkout

import probe
from context_search import coverage, minimize, relation, restrict, signature
from context_scenarios import valid_pair


class SearchStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = probe.replay(probe.BUNDLE)
        cls.runs = cls.study["runs"]
        cls.drafts = [r for r in cls.runs if r["formula"]["source"] == "draft"]

    def test_native_roster_and_controls(self):
        self.assertEqual(Counter(r["formula"]["task"] for r in self.drafts), {"01": 2, "03": 5, "07": 4})
        self.assertEqual(len(self.runs), 18)
        self.assertEqual(self.study["engine"]["query_batches"], 193)
        for run in self.runs:
            out, source = run["outcome"], run["formula"]["source"]
            self.assertEqual(sorted(t["index"] for t in out["trials"]), list(range(9)))
            self.assertEqual(out["search_calls"], 9)
            self.assertEqual(out["reduction_calls"] + 9, len(run["receipts"]))
            if source == "control":
                self.assertTrue(out["witness"])
            if source == "reference":
                self.assertEqual({t["state"] for t in out["trials"]}, {"consistent"})

    def test_different_errors_are_kept_separate(self):
        states = Counter((r["formula"]["task"], r["formula"]["label"], t["state"])
                         for r in self.drafts for t in r["outcome"]["trials"] if t["state"] != "consistent")
        self.assertEqual(states, {("07", "GPT-4.1 mini", "violation"): 7,
                                  ("03", "GPT-4.1", "violation"): 3,
                                  ("03", "Qwen2.5-Coder-7B", "same_wrong_value"): 3})
        base = dict(expected=0, actual=0, error=False)
        self.assertEqual(relation([base, dict(base, actual=None, error=True)]), "execution_error")
        self.assertEqual(relation([dict(base, actual=8e-9), dict(base, actual=15e-9)]), "violation")
        self.assertEqual(relation([dict(base, actual=8e-9)] * 2), "same_wrong_value")
        with self.assertRaisesRegex(ValueError, "invariant"):
            relation([base, dict(base, expected=1)])

    def test_historical_check_is_separate_from_generated_pairs(self):
        history = self.study["historical"]
        self.assertEqual([r["LineID"] for r in history["case"]["rows"]], [2, 10])
        self.assertEqual([(x["visible_rows"], x["expected"], x["actual"]) for x in history["pair"]],
                         [([10], 1, 1), ([10], 1, 0)])
        self.assertFalse(any(history["receipt"]["input_sha256"] in r["receipts"] for r in self.runs))

    def test_certificates_are_joint_and_reapply_the_business_rule(self):
        n, checks = 0, 0
        for run in self.runs:
            witness = run["outcome"]["witness"]
            if not witness:
                continue
            n += 1
            trace = witness["trace"]
            self.assertEqual(restrict(witness["initial"], trace["minimal"]), witness["case"])
            self.assertTrue(valid_pair(run["formula"]["task"], witness["rule"], witness["case"]))
            self.assertEqual(signature(witness["result"]["pair"]), witness["signature"])
            self.assertEqual([c["removed"] for c in trace["certificate"]], trace["minimal"])
            self.assertEqual({i.split()[0] for i in trace["minimal"]}, {"dates", "entities", "row"})
            for c in trace["certificate"]:
                checks += 1
                self.assertFalse(c["matches"])
                self.assertEqual(c["remaining"], [i for i in trace["minimal"] if i != c["removed"]])
                candidate = restrict(witness["initial"], c["remaining"])
                verdict = trace["evaluations"][c["evaluation"]]["verdict"]
                self.assertEqual(verdict["reason"], "contract_precondition_lost")
                self.assertFalse(valid_pair(run["formula"]["task"], witness["rule"], candidate))
        self.assertEqual((n, checks), (6, 32))

    def test_reduction_must_reject_a_new_blank_error_or_execution_failure(self):
        sample = next(r["outcome"]["witness"] for r in self.drafts if r["outcome"]["witness"])
        base = sample["initial"]
        original = sample["result"]

        class FakeChecks:
            task_id = "07"

            def run(self, case):
                observation = deepcopy(original)
                if case != base:
                    observation["pair"][1].update(actual=None, error=failed)
                    observation["state"] = relation(observation["pair"])
                return observation

        for failed, why in ((False, "changed_failure_signature"), (True, "execution_error")):
            record = minimize(FakeChecks(), sample["rule"], base, original)
            self.assertEqual(record["case"], base)
            self.assertIn(why, {e["verdict"]["reason"] for e in record["trace"]["evaluations"]})

    def test_comparisons_use_complete_same_pool_and_no_replacement(self):
        for k in (1, 3, 6, 9):
            scores = [coverage(r["outcome"], k) for r in self.drafts]
            self.assertEqual(sum(s["priority"] for s in scores), 2)
            self.assertEqual(sum(s["catalog"] for s in scores), 2)
            if k == 1:
                self.assertAlmostEqual(sum(s["uniform"] for s in scores), 10 / 9)
        partial = {"catalog_size": 9, "trials": self.runs[0]["outcome"]["trials"][:3]}
        with self.assertRaises(ValueError):
            coverage(partial, 1)

    def test_custom_budget_stops_at_first_hit_and_replays_without_desktop(self):
        run = next(r for r in self.drafts if r["outcome"]["witness"])
        formula = dict(run["formula"], source="custom", label="User measure")
        later = {t["request"] for t in run["outcome"]["trials"][1:]}
        recording = {k: v for k, v in run["receipts"].items() if k not in later}
        result = probe.measure(formula, self.study["seed"], 3, recorded=recording)
        self.assertEqual(result["outcome"]["search_calls"], 1)
        self.assertEqual(result["outcome"]["witness"], run["outcome"]["witness"])
        stats = dict(self.study["engine"], catalog_sessions=1, evaluations=len(recording),
                     query_batches=len(recording))
        data = dict(self.study, custom=formula, runs=[result], engine=stats, historical=None, budget=3)
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "study.zip"
            probe.persist(archive, data)
            self.assertEqual(probe.replay(archive), data)
            with self.assertRaises(FileExistsError):
                probe.persist(archive, data)
            self.assertEqual(probe.replay(archive), data)

    def test_modified_certificates_and_missing_receipts_are_rejected(self):
        altered = deepcopy(self.study)
        run = next(r for r in altered["runs"] if r["outcome"]["witness"])
        run["outcome"]["witness"]["trace"]["certificate"].pop()
        with self.assertRaisesRegex(ValueError, "certificate"):
            probe.verify(altered)
        run["receipts"].popitem()
        with self.assertRaisesRegex(ValueError, "missing"):
            probe.verify(altered)
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "bad.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("study.json", json.dumps(self.study))
                z.writestr("sha256.txt", "0" * 64)
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                probe.replay(archive)

    def test_html_contains_only_inert_formula_text(self):
        data = deepcopy(self.study)
        injection = "</script><script>alert(1)</script>"
        data["runs"][0]["formula"]["expression"] = injection
        html = probe.render_report(data)
        self.assertNotIn(injection, html)
        self.assertIn(r"\u003c/script>", html)

    def test_cli_offline_from_another_working_directory(self):
        env = dict(os.environ, PATH="", PYTHONUTF8="1")
        with TemporaryDirectory() as folder:
            cmd = [sys.executable, "-B", str(probe.ROOT / "lab.py"), "probe", "replay", "--html", "demo.html"]
            output = subprocess.check_output(cmd, env=env, cwd=folder, text=True, encoding="utf-8")
            self.assertIn("Recorded 193 paired queries", output)
            report = Path(folder) / "demo.html"
            self.assertEqual(report.read_text("utf-8"), probe.render_report(self.study))
            second = subprocess.run(cmd, env=env, cwd=folder, capture_output=True)
            self.assertEqual(second.returncode, 2)
            self.assertIn(b"new .html file", second.stderr)
