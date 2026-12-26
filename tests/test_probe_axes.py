"""Scope the same business law independently of the physical model."""
from collections import Counter
import os
import unittest

if not __package__:
    import _checkout

from axiom_study import Receipts
from context_axioms import ADD, BOUNDS, COUNT, IDLE, check
from context_external import observe
from context_reduce import minimize
from lab_paths import ROOT
from probe import replay_custom
from probe_report import render
import probe_schema as schema
from probe_templates import templates


class ScopedLawTests(unittest.TestCase):
    def setUp(self):
        self.inventory = next(t["schema"] for t in templates() if t["id"] == "inventory")

    def test_laws_have_one_unambiguous_scope(self):
        self.assertEqual(schema.bindings([ADD + "@entity", IDLE, COUNT + "@date"]),
                         {IDLE: ("entity", "date"), ADD: ("entity",), COUNT: ("date",)})
        for rules in ([ADD + suffix] for suffix in ("@", "@Date", "@day", "@entities",
                                                     "@entity@date", "@date ", " @entity")):
            with self.subTest(rules=rules), self.assertRaises(ValueError):
                schema.contract(dict(self.inventory, axioms=rules))
        for rules in ([], [None], [{"law": ADD}], [ADD, ADD + "@date"],
                      [ADD + "@entity", ADD + "@date"], [IDLE, IDLE]):
            with self.subTest(rules=rules), self.assertRaises(ValueError):
                schema.contract(dict(self.inventory, axioms=rules))

    def test_each_law_respects_both_kinds_of_axis_restriction(self):
        for axis in ("date", "entity"):
            laws = [law + "@" + axis for law in (IDLE, COUNT, ADD, BOUNDS)]
            spec = dict(self.inventory, axioms=laws)
            cases = schema.pool(spec, 73)
            self.assertEqual(cases, schema.pool(dict(spec, axioms=laws[::-1]), 73))
            observed = Counter()
            for op, case in cases:
                rule, changed = schema.case_binding(spec, case)
                self.assertEqual(changed, axis)
                self.assertIn("_" + axis, op)
                observed[rule.name] += 1
            self.assertEqual(observed, {IDLE: 18, COUNT: 18, ADD: 18, BOUNDS: 18})

    def test_unpermitted_partition_or_extension_rejected_before_evaluation(self):
        both = dict(self.inventory, axioms=[IDLE, ADD])
        restricted = dict(self.inventory, axioms=[IDLE + "@date", ADD + "@entity"])
        model = schema.contract(restricted)
        self.assertEqual(model, schema.contract(both))
        cases = dict(schema.pool(both, 7))
        for op in ("F1_idle_entity", "F4_date_split_merge"):
            with self.subTest(op=op), self.assertRaisesRegex(ValueError, "axis"):
                observe(restricted, model, "SUM(Stock[Units])", cases[op], self.fail)

    def test_inventory_closes_on_the_same_day_across_warehouses(self):
        for seed in (0, 42, -7):
            pool = schema.pool(self.inventory, seed)
            self.assertEqual(Counter(op for op, _ in pool), {
                "F1_idle_entity": 24, "F2_idle_date": 24, "F3_entity_split_merge": 24})
            failures = set()
            for _, case in pool:
                rule = schema.law(self.inventory, case)
                tables = case["tables"]
                if rule.name == ADD:
                    self.assertEqual(len(case["union"]["dates"]), 1)
                closing, calendar, averages, single = [], [], [], []
                for side in (("left", "right") if rule.name == IDLE else ("a", "b", "union")):
                    view = case[side]
                    ids = schema.visible(self.inventory, tables, view)["Stock"]
                    rows = [r for r in tables["Stock"] if r["RowID"] in ids]
                    last = max(r["AsOf"] for r in rows)
                    closing.append(sum(r["Units"] for r in rows if r["AsOf"] == last))
                    calendar.append(closing[-1] if last == max(view["dates"]) else None)
                    averages.append(sum(r["Units"] for r in rows) / len(rows))
                    single.append(closing[-1] if len(view["entities"]) == 1 else 0)
                self.assertEqual(check(rule, closing, [False] * len(closing)), "self_consistent")
                candidates = {"calendar": calendar} if rule.name == IDLE else {"mean": averages, "one": single}
                for kind, results in candidates.items():
                    if check(rule, results, [False] * len(results)) == "metamorphic_violation":
                        failures.add(kind)
            self.assertEqual(failures, {"calendar", "mean", "one"})

    @unittest.skipUnless(os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
                         "requires Windows Power BI Desktop and DAXLAB_TEST_NATIVE=1")
    def test_native_inventory_witnesses_and_imported_payment_date(self):
        from dax_input import format_measure
        from minimize_native import NativeSession
        from pbi_import import import_model
        import probe
        if __package__:
            from .test_pbi_import import fixture, pbit
        else:
            from test_pbi_import import fixture, pbit

        template = next(t for t in templates() if t["id"] == "inventory")
        source = fixture()
        dates, _, fact = source["model"]["tables"]
        dates["columns"].append({"name": "DateKey", "dataType": "int64"})
        for link in source["model"]["relationships"][1:]:
            link["toColumn"] = "DateKey"
        for column in fact["columns"]:
            if column["name"] in ("Ordered", "PaidOn"):
                column["dataType"] = "int64"
        fact["measures"][1]["expression"][-1] = "    USERELATIONSHIP ( Sales[PaidOn], 'Date'[DateKey] ) )"
        sales = import_model(pbit(source), "report.pbit")
        payment = sales["measures"][1]
        cases = [
            (self.inventory, template["formula"], "date"),
            (self.inventory, "Mean stock = AVERAGEX ( VALUES ( Warehouses[Site] ), "
                             "CALCULATE ( SUM ( Stock[Units] ) ) )", "entity"),
            (self.inventory, "Single = IF ( HASONEVALUE ( Warehouses[Site] ), SUM ( Stock[Units] ), 0 )", "entity"),
            (self.inventory, template["formula"].replace("MAX ( 'Calendar'[Date] )", "MAX ( Stock[AsOf] )"), None),
            (sales["schema"], format_measure(payment["name"], payment["expression"]), None),
        ]
        with NativeSession() as session:
            for spec, definition, axis in cases:
                with self.subTest(definition=definition):
                    plan = probe.probe_plan(schema=spec, expression=definition)
                    result = probe._custom(plan, Receipts(session=session), version=probe.EXTERNAL_FORMAT)
                    probe._verify_custom(result)
                    witness = result["reduction"]
                    if axis is None:
                        self.assertIsNone(witness)
                        self.assertTrue(all(step["state"] == "self_consistent" for step in result["steps"]))
                    else:
                        self.assertIsNotNone(witness)
                        self.assertEqual(witness["after"]["axis"], axis)
                        self.assertTrue(witness["trace"]["one_minimal"])

    def test_recorded_entity_witness_still_reduces_under_narrower_contract(self):
        data = replay_custom(ROOT / "examples/custom-schema/sample.zip")
        self.assertNotIn("Recorded run", render(data))
        self.assertIn("Recorded run · Support billing", render(data, recorded=True))
        plan = data["plan"]
        spec = dict(plan["schema"], axioms=[IDLE, ADD + "@entity", COUNT + "@date"])
        model = schema.contract(spec)
        recorded = Receipts(recorded=data["receipts"])
        reduced = minimize(data["reduction"]["initial"], lambda c: schema.law(spec, c),
                           lambda c: observe(spec, model, plan["expression"], c, recorded),
                           row_keys=spec["keys"])
        self.assertEqual(reduced["after"]["axis"], "entity")
        self.assertEqual(reduced["case"], data["reduction"]["case"])
        self.assertTrue(reduced["trace"]["one_minimal"])
        self.assertEqual(recorded.used, data["receipts"])
        html = render(dict(data, plan=dict(plan, schema=spec), reduction=reduced))
        for label in ("Law violation · Entity axis", "Both axes", "Entity only", "Date only",
                      "1-minimal certificate · 8 checks"):
            self.assertIn(label, html)
