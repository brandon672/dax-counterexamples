"""Dry checks for the finite plan. All inputs here are invented in memory."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

if not __package__:
    import _checkout

from context_axioms import ADD, IDLE
import probe_schema

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/external-validation"))
try:
    import finite
finally:
    sys.path.pop(0)


def toy():
    return {
        "schema": {"Branches": {"Branch": "string"}, "Days": {"Stamp": "dateTime"},
                   "Items": {"Ref": "int64", "Site": "string", "On": "dateTime", "Units": "int64"}},
        "axes": {"entity": ["Branches", "Branch"], "date": ["Days", "Stamp"]},
        "keys": {"Items": "Ref"}, "measure_table": "Items",
        "relationships": [
            dict(fromTable="Items", fromColumn="On", toTable="Days", toColumn="Stamp"),
            dict(fromTable="Items", fromColumn="Site", toTable="Branches", toColumn="Branch")],
        "axioms": [ADD, IDLE],
    }


class FinitePlan(unittest.TestCase):
    def test_all_legal_views_and_multisets(self):
        spec = toy()
        cases = finite.plan(spec)
        self.assertEqual(len(cases), 216)
        self.assertEqual(len({json.dumps(c, sort_keys=True) for c in cases}), 216)
        totals = Counter()
        ledgers = set()
        for case in cases:
            law, axis = probe_schema.case_binding(spec, case)
            totals[law.name, axis] += 1
            rows = case["tables"]["Items"]
            self.assertEqual([r["Ref"] for r in rows], list(range(1, len(rows) + 1)))
            ledgers.add(tuple(sorted((r["Site"], r["On"], r["Units"]) for r in rows)))
        self.assertEqual(totals, {(law, axis): n for law, n in ((IDLE, 84), (ADD, 24))
                                  for axis in ("entity", "date")})
        self.assertEqual(Counter(map(len, ledgers)), {1: 8, 2: 36})
        self.assertEqual(sum(len(rows) == 2 and rows[0] == rows[1] for rows in ledgers), 8)

    def test_layout_order_domains_and_isolation(self):
        cases = finite.plan(toy())
        for kind in ("double", "decimal"):
            spec = toy()
            spec["relationships"].reverse()
            spec["schema"]["Items"]["Units"] = kind
            spec.update(axioms=[IDLE, ADD], query_axioms=["grouping_invariance"],
                        domains={"Items": {"Units": [1.0, 2, 0]}})
            before = deepcopy(spec)
            self.assertEqual(finite.plan(spec), cases)
            self.assertEqual(spec, before)
        cases[0]["tables"]["Items"].clear()
        self.assertTrue(cases[1]["tables"]["Items"])

    def test_reject_unregistered_domains_and_roles(self):
        for change in (
            lambda s: s.update(axioms=[IDLE, ADD + "@entity"]),
            lambda s: s["axioms"].append("non_negative_subadditivity"),
            lambda s: s.update(domains={"Items": {"Units": [1, 2]}}),
            lambda s: s["schema"]["Items"].update(Units="string"),
            lambda s: s["schema"]["Items"].update(Tax="decimal"),
            lambda s: s["schema"]["Branches"].update(Region="string"),
            lambda s: s["relationships"][0].update(direction="bothDirections"),
            lambda s: s.update(measures=[dict(table="Items", name="Helper", expression="1")]),
        ):
            spec = toy()
            change(spec)
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                finite.plan(spec)
        spec = toy()
        spec["schema"]["Items"]["On2"] = "dateTime"
        spec["relationships"].append(dict(spec["relationships"][0], fromColumn="On2", active=False))
        with self.assertRaises(ValueError):
            finite.plan(spec)
