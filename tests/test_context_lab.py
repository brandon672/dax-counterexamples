"""Exercise the offline renderer against the actual sealed tabular results."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

import context_evidence as evidence
import context_lab as lab


class LabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The independent evidence tests enforce byte-for-byte replay. Read those
        # same tables without charging a second full simulation to the renderer.
        with ZipFile(evidence.BUNDLE) as z:
            def derived(key):
                return json.loads(z.read(f"derived/{key}.json"))

            cls.source = {"quadrants": derived("quadrants"), "report": derived("budgets"),
                          "verification": {
                              "minimal": {"results": derived("minimal")},
                              "bounded": {"results": derived("bounded"),
                                          "engine": json.loads(z.read("native/bounded.json"))["engine"]}}}
        with patch("socket.socket.connect", side_effect=AssertionError("Report went online")):
            cls.html = lab.render(cls.source)
        body = cls.html.split('<script id="evidence" type="application/json">')[1].split("</script>")[0]
        cls.data = json.loads(body)
        cls.tasks = cls.data["tasks"]

    def test_all_study_groups_and_proofs_are_available(self):
        self.assertEqual(len(self.tasks), 10)
        self.assertEqual(len(self.data["quadrants"]), 55)
        self.assertEqual(len(self.data["bounds"]), 13)
        self.assertEqual(sum(bool(r["certificate"]) for r in self.data["bounds"]), 7)
        self.assertEqual(self.data["curves"], self.source["report"]["summary"])
        self.assertEqual(len(self.data["curves"]), 3 * 2 * 2 * 4)
        self.assertEqual(self.data["seeds"], 20)
        self.assertEqual({tid for tid, t in self.tasks.items() if not t["witnesses"]}, {"01", "06"})
        witnesses = [w for t in self.tasks.values() for w in t["witnesses"]]
        self.assertEqual((len(witnesses), sum(len(w["checks"]) for w in witnesses)), (17, 84))

    def test_physical_edit_and_blank_are_distinct_from_zero(self):
        w = next(w for w in self.tasks["03"]["witnesses"]
                 if w["label"] == "GPT-4.1" and w["source"] == "bounded")
        left, right = w["views"]
        self.assertEqual((left["actual"], right["actual"]), (0, None))
        self.assertEqual(left["grids"][0]["rows"], [])
        self.assertEqual(right["grids"][0]["visible"], [True])
        self.assertIn("Void", right["grids"][0]["rows"][0])
        self.assertTrue(self.tasks["03"]["formulas"]["GPT-4.1"]["risks"])

    def test_partition_and_auxiliary_table_visibility(self):
        triad = next(w for w in self.tasks["07"]["witnesses"]
                     if w["source"] == "pool" and len(w["views"]) == 3)
        self.assertEqual([v["side"] for v in triad["views"]], ["a", "b", "union"])
        self.assertEqual([v["grids"][0]["visible"] for v in triad["views"]],
                         [[False, True], [False, False], [False, True]])
        for view in self.tasks["10"]["witnesses"][0]["views"]:
            status = next(g for g in view["grids"] if not g["primary"])
            store = status["columns"].index("Store")
            self.assertEqual(status["visible"], [r[store] in view["entities"] for r in status["rows"]])

    def test_digest_and_deletion_checks_are_enforced_before_rendering(self):
        source = deepcopy(self.source)
        row = source["verification"]["minimal"]["results"][0]
        row["trace"]["certificate"][0]["matches"] = True
        with self.assertRaisesRegex(ValueError, "single deletion"):
            lab.render(source)
        row["formula_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "formula"):
            lab.render(source)

    def test_document_cannot_execute_injected_data(self):
        injection = "</script><script>alert(1)</script>"
        data = dict(self.data, extra=injection)
        with patch.object(lab, "_payload", return_value=data):
            html = lab.render({})
        self.assertNotIn(injection, html)
        self.assertIn(r"\u003c/script>", html)
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("__LAB_DATA__", html)
        self.assertNotIn("https://", html)
