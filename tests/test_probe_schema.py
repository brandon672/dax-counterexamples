"""Contracts for synthetic star models. No Power BI or benchmark fixtures required."""
from collections import Counter
from copy import deepcopy
import json
import unittest

if not __package__:
    import _checkout

from context_axioms import ADD, BOUNDS, COUNT, IDLE, check
from probe_schema import contract, effective, law, pool, visible


def sample():
    return {
        "schema": {"E": {"Entity": "string"}, "D": {"Date": "dateTime"},
                   "Support Logs": {"ID": "int64", "Area": "string", "On": "dateTime",
                                    "Due": "dateTime", "Account": "string", "Fee": "double"}},
        "measure_table": "Support Logs",
        "keys": {"Support Logs": "ID"},
        "relationships": [
            dict(fromTable="Support Logs", fromColumn="Area", toTable="E", toColumn="Entity"),
            dict(fromTable="Support Logs", fromColumn="On", toTable="D", toColumn="Date"),
            dict(fromTable="Support Logs", fromColumn="Due", toTable="D", toColumn="Date", active=False)],
        "domains": {"Support Logs": {"Account": ["X", "Y", None], "Fee": [1.5, 3.0, -1.5, 0]}},
        "axioms": [IDLE, COUNT, ADD, BOUNDS],
    }


class ExternalSchemaTests(unittest.TestCase):
    def test_projection_axis_defaults_and_explicit_overrides(self):
        spec = sample()
        physical = contract(spec)
        self.assertEqual(set(physical), {"schema", "measure_table", "axes", "relationships"})
        self.assertEqual(physical["axes"], [("E", "Entity"), ("D", "Date")])
        self.assertEqual(sum(r["active"] for r in physical["relationships"]), 2)
        self.assertTrue(all(r["crossFilteringBehavior"] == "oneDirection" for r in physical["relationships"]))
        spec["axes"] = {"entity": ["门店", "Entity"], "date": ["Fiscal days", "Date"]}
        spec["schema"]["门店"] = spec["schema"].pop("E")
        spec["schema"]["Fiscal days"] = spec["schema"].pop("D")
        for link in spec["relationships"]:
            link["toTable"] = "门店" if link["toTable"] == "E" else "Fiscal days"
        self.assertEqual(contract(spec)["axes"], [("门店", "Entity"), ("Fiscal days", "Date")])
        self.assertTrue(all("门店" in case["tables"] for _, case in pool(spec, 2)))

    def test_determinism_domains_and_legal_shapes(self):
        spec = sample()
        cases = pool(spec, 42)
        self.assertEqual(cases, pool(json.loads(json.dumps(spec, sort_keys=True)), 42))
        self.assertEqual(len({json.dumps(c, sort_keys=True) for _, c in cases}), 72)
        for seed in (0, 42, -5, 1729):
            days = [row["Date"] for _, c in pool(spec, seed) for row in c["tables"]["D"]]
            self.assertTrue(all(day.startswith("2025-") for day in days))
        self.assertEqual(Counter(op for op, _ in cases),
                         {"F1_idle_entity": 9, "F2_idle_date": 9,
                          "F3_entity_split_merge": 27, "F4_date_split_merge": 27})
        rows = [row for _, c in cases for row in c["tables"]["Support Logs"]]
        self.assertEqual({r["Account"] for r in rows}, {"X", "Y", None})
        self.assertEqual({r["Fee"] for r in rows}, {1.5, 3.0, -1.5, 0})
        self.assertTrue(any(row["Due"] != row["On"] for row in rows))
        for seed in (-7, 0, 83, 937):
            self.assertNotEqual(cases, pool(spec, seed))
        for names in [[IDLE], [COUNT], [ADD, BOUNDS]]:
            sub = pool(dict(spec, axioms=names), 0)
            self.assertEqual(len(sub), 72)
            self.assertEqual({c["axiom"] for _, c in sub}, set(names))

    def test_finite_observations_for_declared_measures_pass(self):
        spec = sample()
        for _, case in pool(spec, 9):
            rule = law(spec, case)
            self.assertEqual(rule.tolerance, 1e-8)
            values = []
            tables = case["tables"]
            for side in (("left", "right") if rule.name == IDLE else ("a", "b", "union")):
                ids = visible(spec, tables, case[side])["Support Logs"]
                rows = [r for r in tables["Support Logs"] if r["ID"] in ids]
                fees = sum(r["Fee"] for r in rows)
                if rule.name == BOUNDS:
                    values.append(fees / len(rows))
                elif rule.name == COUNT:
                    values.append(len({r["Account"] for r in rows if r["Account"]}))
                else:
                    values.append(fees)
            self.assertEqual(check(rule, values, [False] * len(values)), "self_consistent")

    def test_inactive_foreign_key_and_reverse_filtering(self):
        spec = sample()
        spec["relationships"][0]["direction"] = "bothDirections"
        case = pool(spec, 2)[0][1]
        self.assertEqual(effective(spec, case["tables"], case["right"])["entities"], ["A"])
        self.assertEqual(visible(spec, case["tables"], case["right"]),
                         visible(spec, case["tables"], case["left"]))
        case = pool(spec, 2)[1][1]
        case["tables"]["Support Logs"][0]["Due"] = case["right"]["dates"][-1]
        with self.assertRaisesRegex(ValueError, "idle member"):
            law(spec, case)
        case["tables"]["Support Logs"][0]["Due"] = "2020-04-15"
        with self.assertRaisesRegex(ValueError, "Orphan"):
            law(spec, case)

    def test_calendar_surrogate_preserves_filters_and_inactive_role_checks(self):
        direct = sample()
        direct["relationships"][1]["direction"] = "bothDirections"
        keyed = deepcopy(direct)
        keyed["schema"]["D"]["DateKey"] = "int64"
        for link in keyed["relationships"][1:]:
            link["toColumn"] = "DateKey"
            keyed["schema"]["Support Logs"][link["fromColumn"]] = "int64"
        integer_pool = pool(keyed, 42)
        for (_, case), (_, original) in zip(integer_pool, pool(direct, 42), strict=True):
            sides = ("a", "b", "union") if "union" in case else ("left", "right")
            for side in sides:
                for fn in (visible, effective):
                    self.assertEqual(fn(keyed, case["tables"], case[side]),
                                     fn(direct, original["tables"], original[side]))
        case = next(case for op, case in integer_pool if op == "F2_idle_date")
        idle = case["right"]["dates"][-1]
        case["tables"]["Support Logs"][0]["Due"] = int(idle.replace("-", ""))
        with self.assertRaisesRegex(ValueError, "idle member"):
            law(keyed, case)
        case["tables"]["D"][0]["DateKey"] += 1
        with self.assertRaisesRegex(ValueError, "YYYYMMDD"):
            law(keyed, case)

    def test_multiple_facts_revalidate_joint_deletions(self):
        spec = sample()
        spec["schema"]["Credits"] = {"Reference": "int64", "Area": "string", "On": "dateTime"}
        spec["keys"]["Credits"] = "Reference"
        spec["relationships"].extend(dict(link, fromTable="Credits") for link in spec["relationships"][:2])
        _, triad = pool(dict(spec, axioms=[ADD]), 321)[0]
        self.assertEqual(set(visible(spec, triad["tables"], triad["a"])), set(spec["keys"]))
        missing = deepcopy(triad)
        missing["tables"]["Credits"] = []
        with self.assertRaisesRegex(ValueError, "visible rows"):
            law(spec, missing)
        triad["union"]["entities"] = triad["b"]["entities"]
        with self.assertRaisesRegex(ValueError, "union"):
            law(spec, triad)
        spec["relationships"][0]["crossFilteringBehavior"] = "bothDirections"
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            contract(spec)

    def test_reject_malformed_specs_before_native_dispatch(self):
        original = sample()
        bad = [None, {}, dict(original, formula="0"), dict(original, keys={}),
               dict(original, measure_table="E"), dict(original, relationships=[]),
               dict(original, axes={"entity": ["E", "Entity"], "date": ["D", "Bad"]})]
        for names in [[], [COUNT, COUNT], [True], ["unsupported"]]:
            bad.append(dict(original, axioms=names))
        for name in ["../data", "Unclosed]", "unsafe'[,", "Keys", "fee", "A" * 65]:
            spec = sample()
            spec["schema"]["Support Logs"][name] = "string"
            bad.append(spec)
        for column, domain in [("ID", [1]), ("Area", ["A"]), ("Fee", [True]), ("Fee", [float("nan")]),
                               ("Account", ["X", "x"]), ("Account", ["bad\ntext"]), ("Account", [])]:
            bad.append(dict(original, domains={"Support Logs": {column: domain}}))
        for patch in [{"active": True}, {"active": 1}, {"fromColumn": "On"},
                      {"toTable": "E"}, {"direction": "wrong"}]:
            spec = sample()
            spec["relationships"][-1].update(patch)
            bad.append(spec)
        for i, spec in enumerate(bad):
            with self.subTest(index=i), self.assertRaises(ValueError):
                contract(spec)
