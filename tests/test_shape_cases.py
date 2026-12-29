"""Matrix case generation, hierarchy membership and reducer preconditions."""
from copy import deepcopy
import json
import unittest

if not __package__:
    import _checkout
    from test_probe_schema import sample
else:
    from .test_probe_schema import sample

import probe_schema as schema
import shape_cases as shapes


def retail():
    spec = sample()
    spec["schema"]["E"].update(Region="string", District="string")
    spec.update(query_axioms=list(shapes.LAWS),
                hierarchy=[["E", "Region"], ["E", "District"], ["E", "Entity"]])
    selection = dict(entities=["A", "B", "C", "D"], dates=["2025-03-01", "2025-03-02"])
    tables = {
        "E": [dict(Entity=site, Region=region, District=district)
              for site, region, district in zip("ABCD", ["West"] * 3 + ["East"], ["W1", "W1", "W2", "E1"])],
        "D": [{"Date": d} for d in selection["dates"]],
        "Support Logs": [
            dict(ID=i, Area=site, On=day, Due="2025-03-01", Account=None, Fee=3.0)
            for i, (site, day) in enumerate([("A", "2025-03-02"), ("B", "2025-03-01"), ("D", "2025-03-01")], 1)
        ],
    }
    return spec, tables, selection


class ShapeCases(unittest.TestCase):
    def test_no_query_law_is_inferred(self):
        spec, _, _ = retail()
        original = schema.pool(spec, 617)
        del spec["query_axioms"]
        for s in (spec, dict(spec, query_axioms=[])):
            model = schema.contract(s)
            self.assertFalse(shapes.patterns(s, model))
            self.assertFalse(shapes.pool(s, model, original))
            self.assertEqual(original, schema.pool(s, 617))

    def test_invalid_declarations_fail_before_native_loading(self):
        spec, _, _ = retail()
        for laws in (None, shapes.GROUPING, ["unknown"], [True], [{}], [shapes.SUBTOTAL] * 2):
            with self.subTest(laws=laws), self.assertRaises(ValueError):
                schema.contract(dict(spec, query_axioms=laws))
        for refs in (None, [], "Store", [["E", "Region"]], [["E", "Region"], ["D", "Date"]],
                     [["E", "Region"], ["E", "Region"], ["E", "Entity"]],
                     [["E", "Region"], ["E", "District"]], [["E", "Missing"], ["E", "Entity"]]):
            with self.subTest(levels=refs), self.assertRaises(ValueError):
                schema.contract(dict(spec, hierarchy=refs))
        del spec["hierarchy"]
        with self.assertRaises(ValueError):
            schema.contract(spec)

    def test_all_shapes_target_the_visible_group_not_an_arbitrary_leaf(self):
        spec, tables, outer = retail()
        tables["E"][1]["Region"] = "WEST"
        model = schema.contract(spec)
        patterns = shapes.patterns(spec, model)
        narrowed = []
        for pattern in patterns:
            case = shapes.build(spec, model, tables, outer, pattern)
            scope = shapes.validate(spec, model, case)
            self.assertEqual(outer, case["selection"])
            narrowed.append((scope["entities"], scope["dates"]))
        all_stores, all_days = outer["entities"], outer["dates"]
        day = ["2025-03-02"]
        self.assertEqual(narrowed, [
            (["A"], all_days), (all_stores, day), (["A"], day),
            (["A"], all_days), (all_stores, day), (all_stores, all_days),
            (["A", "B", "C"], all_days), (["A", "B"], all_days), (["A"], all_days),
        ])

    def test_scope_structure_and_single_deletions(self):
        spec, tables, outer = retail()
        model = schema.contract(spec)
        patterns = shapes.patterns(spec, model)
        subtotal = shapes.build(spec, model, tables, outer, patterns[3])
        grand = shapes.build(spec, model, tables, outer, patterns[5])
        parent = shapes.build(spec, model, tables, outer, patterns[6])
        for case in (dict(grand, groups=[]), dict(subtotal, groups=subtotal["groups"][:1]),
                     dict(subtotal, groups=subtotal["groups"][::-1]),
                     dict(subtotal, axiom=shapes.GROUPING), dict(subtotal, axiom="unknown"),
                     dict(parent, groups=parent["groups"][:1]), dict(parent, groups=parent["groups"][1:])):
            with self.subTest(groups=case["groups"]), self.assertRaises(ValueError):
                shapes.validate(spec, model, case)
        self.assertEqual(shapes.validate(spec, model, dict(grand, groups=grand["groups"][1:])), outer)
        shorter = dict(parent, groups=parent["groups"][::2])
        self.assertEqual(shapes.validate(spec, model, shorter), shapes.validate(spec, model, parent))

    def test_selection_and_input_tampering(self):
        spec, tables, outer = retail()
        model = schema.contract(spec)
        case = shapes.build(spec, model, tables, outer, shapes.patterns(spec, model)[0])
        for members in ([], ["B"], ["Z"], ["A", "A"]):
            with self.subTest(members=members), self.assertRaises(ValueError):
                shapes.validate(spec, model, dict(case, selection=dict(outer, entities=members)))
        for bad in ({**tables, "Support Logs": []}, {**tables, "E": tables["E"][1:]}):
            with self.assertRaises(ValueError):
                shapes.validate(spec, model, dict(case, tables=bad))
        case["groups"][0]["value"] = "C"  # Existing but idle store.
        with self.assertRaises(ValueError):
            shapes.validate(spec, model, case)

    def test_bidirectional_and_integer_date_relationships(self):
        spec, tables, outer = retail()
        spec["relationships"][0]["direction"] = "bothDirections"
        spec["schema"]["D"].update(KeyDate="int64", Month="string")
        spec["hierarchy"] = [["D", "Month"], ["D", "Date"]]
        for row in tables["D"]:
            row.update(KeyDate=int(row["Date"].replace("-", "")), Month="March")
        for r in spec["relationships"][1:]:
            r["toColumn"] = "KeyDate"
            field = r["fromColumn"]
            spec["schema"]["Support Logs"][field] = "int64"
            for fact in tables["Support Logs"]:
                fact[field] = int(fact[field].replace("-", ""))
        model = schema.contract(spec)
        pattern = shapes.patterns(spec, model)[1]
        case = shapes.build(spec, model, tables, outer, pattern)
        target = shapes.validate(spec, model, case)
        self.assertEqual(target["dates"], ["2025-03-02"])
        self.assertEqual(schema.effective(spec, tables, target)["entities"], ["A"])
        self.assertEqual(shapes.validate(spec, model, shapes.build(
            spec, model, tables, outer, shapes.patterns(spec, model)[6])), outer)

    def test_pool_determinism_and_schema_compliance(self):
        spec, _, _ = retail()
        model = schema.contract(spec)
        for seed in (-1, 0, 1729):
            ordinary = schema.pool(spec, seed)
            prior = deepcopy(ordinary)
            cases = shapes.pool(spec, model, ordinary)
            self.assertEqual(len(cases), 72)
            self.assertEqual({case["axiom"] for case in cases}, set(shapes.LAWS))
            self.assertEqual(cases, shapes.pool(json.loads(json.dumps(spec)), model, ordinary))
            for case in cases:
                shapes.validate(spec, model, case)
            cases[0]["tables"]["E"].pop()
            cases[0]["selection"]["entities"].clear()
            self.assertEqual(ordinary, prior)
