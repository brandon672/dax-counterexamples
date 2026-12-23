"""Exercise the offline renderer against the actual sealed tabular results."""
from copy import deepcopy
from collections import Counter
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

import context_evidence as evidence
import context_lab as lab
from context_axioms import BOUNDS, COUNT, IRRELEVANT, SPLIT, WEIGHTED
from context_bounded import DATES
from context_risk import AXIS_FAMILIES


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
        raw = self.source["verification"]
        self.assertEqual(self.data["bounds"], [{k: v for k, v in r.items() if k != "case"}
                                               for r in raw["bounded"]["results"]])
        self.assertEqual(self.data["curves"], self.source["report"]["summary"])
        self.assertEqual(len(self.data["curves"]), 3 * 2 * 2 * 4)
        self.assertEqual(self.data["seeds"], 20)
        witnesses = [w for t in self.tasks.values() for w in t["witnesses"]]
        self.assertEqual(Counter((tid, w["label"], w["source"], len(w["checks"]))
                                 for tid, t in self.tasks.items() for w in t["witnesses"]),
                         Counter((r["task"], r["label"], r["source"], len(r["trace"]["certificate"]))
                                 for r in raw["minimal"]["results"]))
        self.assertTrue(all(w["checks"] and w["explanation"] for w in witnesses))
        self.assertEqual({len(w["views"]) for w in witnesses}, {2, 3})

    def test_bounded_summaries_match_their_own_scope(self):
        rows = self.data["bounds"]
        ids = {r["task"] for r in rows}
        if any("group_order" in r["scope"] for r in rows):
            self.assertEqual(ids, set(DATES))
        self.assertEqual(Counter((r["task"], r["label"]) for r in rows),
                         Counter((r["task"], r["label"]) for r in self.data["quadrants"]
                                 if r["task"] in ids))
        for r in rows:
            scope, counts = r["scope"], r["counts"]
            self.assertEqual(scope["task"], r["task"])
            self.assertEqual(scope["canonical_ledgers"] * scope["selections_per_ledger"], counts["selections"])
            self.assertEqual(sum(counts["law_counts"].values()), counts["laws"])
            if "violations" in r:
                self.assertEqual(sum(r["violations"].values()), r["verdicts"].get("metamorphic_violation", 0))
                self.assertEqual(scope["nullable_customer"], r["task"] == "03")
                self.assertEqual("trading dates" in scope["symmetry"], r["task"] == "04")
            self.assertEqual(bool(r["certificate"]), r["status"] == "verified")
            if r["group"] == "reference":
                self.assertTrue(r["certificate"])

    def test_axis_specific_risks_and_operator_priors_are_visible(self):
        for tid, task in self.tasks.items():
            for f in task["formulas"].values():
                self.assertTrue(all(r["family"] in AXIS_FAMILIES for r in f["risks"]))
                self.assertEqual(f["priors"], lab.priors(lab.schema_contract(tid), f["expression"]))
        self.assertIn("Idle entity", self.html)
        self.assertIn("Idle date", self.html)

    def test_physical_edit_and_blank_are_distinct_from_zero(self):
        result = {"axiom": IRRELEVANT, "state": "metamorphic_violation",
                  "cells": [{"actual": 0}, {"actual": None}]}
        for extra, message in (({"CustomerID": "X", "Status": "Void"}, "voided sale"),
                               ({"CustomerID": None, "Status": "Paid"}, "blank customer ID")):
            text = lab._explain(result, {"right_tables": {"Sales": [extra]}})
            self.assertIn(message, text)
            self.assertIn("from 0 to BLANK", text)

    def test_mean_and_count_explanations_follow_the_observed_law(self):
        def explain(law, values, **fields):
            return lab._explain(dict(axiom=law, cells=[dict(actual=v) for v in values],
                                     state="metamorphic_violation", **fields), {})
        self.assertIn("weighted mean of the parts is 3", explain(WEIGHTED, [1, 4, 2.5], weights=[1, 2]))
        self.assertIn("outside the interval [-1, 0]", explain(BOUNDS, [-1, 0, 1]))
        self.assertIn("Splitting", explain(SPLIT, [0, 1]))
        self.assertIn("BLANK appeared in Part B", explain(COUNT, [2, None, 2]))
        self.assertIn("Part A returned -1", explain(COUNT, [-1, 2, 2]))
        self.assertIn("numeric outputs", explain(WEIGHTED, [1, None, 0], weights=[1, 2]))
        diff = {"state": "oracle_only_discrepancy", "axiom": BOUNDS, "different": [2],
                "cells": [{"actual": 1}, {"actual": 5}, {"actual": 2, "expected": 3}]}
        self.assertIn("Union returned 2 instead of 3", lab._explain(diff, {}))

    def test_partition_and_auxiliary_table_visibility(self):
        seen = set()
        for t in self.tasks.values():
            for w in t["witnesses"]:
                sides = ["a", "b", "union"] if len(w["views"]) == 3 else ["left", "right"]
                self.assertEqual([v["side"] for v in w["views"]], sides)
                for view in w["views"]:
                    for g in view["grids"]:
                        seen.add(g["name"])
                        if g["primary"]:
                            key, = [i for i, k in enumerate(g["columns"]) if k in ("LineID", "PaymentID", "SnapshotID")]
                            self.assertEqual(g["visible"], [row[key] in view["visible_rows"] for row in g["rows"]])
                        elif g["name"] == "TradingStatus":
                            store = g["columns"].index("Store")
                            self.assertEqual(g["visible"], [r[store] in view["entities"] for r in g["rows"]])
        self.assertTrue({"TradingStatus", "Sales"}.issubset(seen))

    def test_reordering_json_keys_preserves_view_order_and_html_bytes(self):
        # Reconstructed dicts and canonical JSON exports use different insertion orders.
        reversed_objects = json.loads(json.dumps(self.source), object_pairs_hook=lambda p: dict(reversed(p)))
        self.assertEqual(lab.render(reversed_objects), self.html)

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
        # The only external URL is a user-initiated link. No resource may load it.
        repository = '<a href="https://github.com/brandon672/dax-counterexamples">GitHub</a>'
        self.assertIn(repository, html)
        self.assertNotIn("https://", html.replace(repository, "", 1))
        self.assertNotIn("http://", html)
