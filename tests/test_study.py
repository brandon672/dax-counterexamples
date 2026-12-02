"""Regression checks for the study's scoring and held-out boundary."""
import hashlib
from copy import deepcopy
import unittest

if not __package__:
    import _checkout

from bench import study_summary
from daxlab import input_hash, read_json
from experiment import (ARTIFACTS, assess, checked_generations, dataset, equal, expression,
                        feedback_text, plan_repairs, public_jobs, request_for, split_state)
from inference import metadata


class StudyTests(unittest.TestCase):
    def test_parse_preserves_formula_semantics(self):
        self.assertEqual(expression("Result = VAR n = 2\nRETURN n"), "VAR n = 2\nRETURN n")
        self.assertEqual(expression("VAR n = 2\nRETURN n"), "VAR n = 2\nRETURN n")
        self.assertEqual(expression("text\n```dax\n[M] = COUNTROWS(X)\n```"), "COUNTROWS(X)")
        for raw in ("", "```dax\nSUM(X[Y])", "```dax\n1\n```\n```dax\n2\n```"):
            self.assertEqual(expression(raw), "")

    def test_native_blank_zero_and_numeric_tolerance(self):
        self.assertFalse(equal(None, 0))
        self.assertFalse(equal(0, None))
        self.assertTrue(equal(None, None))
        self.assertFalse(equal(1, True))
        self.assertTrue(equal(1/3, 0.333333334))
        self.assertFalse(equal(1, 1.01))

    def test_reference_gate_and_completeness(self):
        t = dataset()[0]
        case = deepcopy(t["cases"][0])
        case["scopes"] = case["scopes"][:1]
        t["cases"] = [case]
        req = request_for([t], [], {"base"})
        row = {"formula":"gold-01", "case":case["id"], "scope":case["scopes"][0]["id"], "value":-100}
        def record(rows):
            return {"input_sha256":input_hash(req), "result":{"cells":rows, "errors":[]}}
        for bad in ([], [row], [row, row]):
            with self.assertRaises(ValueError):
                assess(req, record(bad), [])
        self.assertEqual(split_state([]), "unobserved")
        self.assertEqual(split_state([{"state":"pass"}, {"state":"unobserved"}]), "unobserved")

    def test_error_does_not_mask_other_scopes_or_become_blank(self):
        t = dataset()[0]
        c = deepcopy(t["cases"][0])
        c["scopes"] = c["scopes"][:2]
        t["cases"] = [c]
        g = {"task":t["id"], "id":"mixed", "expression":"1", "model":"local"}
        req = request_for([t], [g], {"base"}, include_gold=False)
        group = {"formula":g["id"], "case":c["id"]}
        value = group | {"scope":c["scopes"][0]["id"], "value":2}
        error = group | {"scope":c["scopes"][1]["id"], "message":"Engine error"}
        def score(values, errors):
            rec = {"input_sha256":input_hash(req), "result":{"cells":values, "errors":errors}}
            return assess(req, rec, [g])[0]["checks"]
        self.assertEqual([x["state"] for x in score([value], [error])], ["pass","error"])
        for invalid in ([error | {"message":""}], [error, group | {"message":"Duplicate failure"}],
                        [error | {"scope":"invented"}]):
            with self.assertRaises(ValueError):
                score([value], invalid)

    def test_heldout_never_generates_repair(self):
        t = dataset()[0]
        g = public_jobs([t])[0] | {"expression":"1", "raw":"1"}
        cell = {"case":t["cases"][0]["id"], "scope":t["cases"][0]["scopes"][0]["id"],
                "split":"heldout", "expected":3, "actual":1, "state":"mismatch"}
        with self.assertRaises(ValueError):
            feedback_text(cell, t["cases"][0], t["cases"][0]["scopes"][0], True)
        with self.assertRaises(ValueError):
            plan_repairs([t], [g | {"checks":[cell]}], [g])
        cell["split"] = "base"
        arms = plan_repairs([t], [g | {"checks":[cell]}], [g])
        self.assertEqual([arm["arm"] for arm in arms], ["ordinary", "random", "compact"])
        self.assertEqual(arms[0]["scope"], arms[2]["scope"])
        self.assertNotIn("交易", arms[0]["feedback"])
        self.assertIn("交易", arms[2]["feedback"])
        self.assertTrue(all(len(arm["feedback"]) <= 1100 for arm in arms))

    def test_recorded_prompt_and_raw_hash(self):
        job = public_jobs(dataset()[:1])[0]
        row = {**metadata(job), "raw":"1", "status":"completed", "finish_reason":"stop",
               "elapsed_seconds":1, "usage":{"prompt_tokens":50, "completion_tokens":1},
               "raw_sha256":hashlib.sha256(b"1").hexdigest(),
               "response":{"choices":[{"message":{"content":"1"}, "finish_reason":"stop"}]}}
        self.assertEqual(checked_generations([row], [job])[0]["expression"], "1")
        for changed in ({"raw":"2"}, {"prompt":"Changed"}, {"status":"error"}, {"request_sha256":"wrong"}):
            with self.assertRaises(ValueError):
                checked_generations([row | changed], [job])

    def test_published_study_reconstructs_and_pairs(self):
        s = study_summary(ARTIFACTS)
        self.assertEqual((s["overview"]["num_initial"], len(s["models"]), len(s["tasks"])), (24,2,12))
        raw = read_json(ARTIFACTS / "generations.json")
        self.assertEqual(len({g["request_sha256"] for g in raw}), 24)
        parents = {arm:{f["parent"] for f in s["formulas"] if f["arm"]==arm}
                   for arm in ("ordinary","random","compact")}
        self.assertEqual(parents["compact"], parents["random"])
        self.assertEqual(parents["ordinary"], parents["compact"])
        self.assertEqual(s["overview"]["ledgers"]["heldout"], 24)
        self.assertTrue(all(f["states"]["heldout"] != "unobserved" for f in s["formulas"]))
