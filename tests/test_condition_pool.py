"""External-schema data generation tests. These check inputs, not DAX execution."""
from copy import deepcopy
import unittest

if not __package__:
    import _checkout
    from test_probe_schema import sample
else:
    from .test_probe_schema import sample

import condition_pool
import dax_conditions
import probe_schema


TABLE = "Support Logs"


def analysis(spec, where):
    return dax_conditions.analyze(probe_schema.contract(spec), f"COUNTROWS(FILTER('{TABLE}', {where}))")


def generated(spec, where, seed=42):
    parsed = analysis(spec, where)
    if not parsed["atoms"]:
        raise AssertionError(parsed)
    return condition_pool.pool(spec, seed, parsed)


def selected(spec, cases):
    """Use only rows visible in the broadest outer context of each probe."""
    for _, case in cases:
        choice = case["union"] if "union" in case else case["right"]
        ids = probe_schema.visible(spec, case["tables"], choice)[TABLE]
        yield [row for row in case["tables"][TABLE] if row["ID"] in ids]


class ConditionPoolTests(unittest.TestCase):
    def setUp(self):
        self.spec = sample()
        self.spec["schema"][TABLE].update(Status="string", Amount="int64")
        del self.spec["domains"][TABLE]["Fee"]

    def test_same_schedule_row_counts_and_keys_across_samplers(self):
        where = """'Support Logs'[Status] = "Paid" && 'Support Logs'[Amount] > 10000"""
        spec = self.spec
        original = deepcopy(spec)
        for seed in (0, 1729, -7):
            baseline = probe_schema.pool(spec, seed)
            targeted = generated(spec, where, seed)
            self.assertEqual(targeted, generated(spec, where, seed))
            self.assertNotEqual(targeted, baseline)
            for (op, old), (new_op, new) in zip(baseline, targeted, strict=True):
                self.assertEqual(op, new_op)
                self.assertEqual(probe_schema.case_binding(spec, old), probe_schema.case_binding(spec, new))
                self.assertEqual([r["ID"] for r in old["tables"][TABLE]],
                                 [r["ID"] for r in new["tables"][TABLE]])
                for side in old.keys() - {"tables", "axiom"}:
                    self.assertEqual(old[side], new[side])
            self.assertEqual(baseline, probe_schema.pool(spec, seed))
        self.assertEqual(original, spec)

    def test_interval_boundaries_and_narrow_fractional_gap(self):
        cases = generated(self.spec, """'Support Logs'[Amount] > 10000 &&
            'Support Logs'[Fee] > 0.125 && 'Support Logs'[Fee] < 0.25""")
        rows = [r for group in selected(self.spec, cases) for r in group]
        self.assertTrue({9999, 10000, 10001} <= {r["Amount"] for r in rows})
        fees = {r["Fee"] for r in rows}
        self.assertTrue({0.125, 0.25} <= fees)
        self.assertTrue(any(0.125 < x < 0.25 for x in fees))
        self.assertTrue(all(type(r["Amount"]) is int for r in rows))

    def test_each_single_failure_and_multiple_failures_on_visible_rows(self):
        cases = generated(self.spec, """'Support Logs'[Status] = "Paid" &&
            'Support Logs'[Amount] > 10000 && NOT ISBLANK('Support Logs'[Account]) &&
            'Support Logs'[Fee] < 0""")
        outcomes = {(r["Status"] == "Paid", r["Amount"] > 10000, r["Account"] is not None, r["Fee"] < 0)
                    for group in selected(self.spec, cases) for r in group}
        self.assertIn((True,) * 4, outcomes)
        for column in range(4):
            self.assertIn(tuple(i != column for i in range(4)), outcomes)
        self.assertTrue(any(flags.count(False) >= 2 for flags in outcomes))

    def test_in_combines_matching_and_other_legal_states(self):
        self.spec["domains"][TABLE]["Status"] = ["Paid", "Settled", "Pending"]
        cases = generated(self.spec, """'Support Logs'[Status] IN {"Paid", "Settled", "Invalid"}""")
        states = [{r["Status"] for r in group} for group in selected(self.spec, cases)]
        self.assertEqual(set.union(*states), {"Paid", "Settled", "Pending"})
        self.assertTrue(any("Pending" in s and len(s) > 1 for s in states))

    def test_unreachable_literal_and_nullability_do_not_expand_domain(self):
        self.spec["domains"][TABLE].update(Status=["Pending", "Void"], Amount=[-2, 0, 10])
        cases = generated(self.spec, """'Support Logs'[Status] = "Paid" &&
            'Support Logs'[Amount] > 10000 && ISBLANK('Support Logs'[Fee])""")
        for _, case in cases:
            for r in case["tables"][TABLE]:
                self.assertIn(r["Status"], ("Pending", "Void"))
                self.assertIn(r["Amount"], (-2, 0, 10))
                self.assertIsNotNone(r["Fee"])
        nullable = generated(self.spec, "ISBLANK('Support Logs'[Account])")
        values = {r["Account"] is None for rows in selected(self.spec, nullable) for r in rows}
        self.assertEqual(values, {True, False})

    def test_calendar_translation_keeps_inactive_links_and_filter_membership(self):
        self.spec["relationships"][0]["direction"] = "bothDirections"
        for where in ("'Support Logs'[On] >= DATE(2028, 2, 29)", "D[Date] >= DATE(2028, 2, 29)"):
            cases = generated(self.spec, where)
            dates = {r["On"] for rows in selected(self.spec, cases) for r in rows}
            self.assertTrue({"2028-02-28", "2028-02-29", "2028-03-01"} <= dates)
            for (_, old), (_, new) in zip(probe_schema.pool(self.spec, 42), cases, strict=True):
                probe_schema.law(self.spec, new)
                for side in old.keys() - {"tables", "axiom"}:
                    self.assertEqual(probe_schema.visible(self.spec, old["tables"], old[side]),
                                     probe_schema.visible(self.spec, new["tables"], new[side]))
                allowed = {r["Date"] for r in new["tables"]["D"]}
                self.assertTrue(all(r["Due"] in allowed for r in new["tables"][TABLE]))

    def test_datekey_rollover_under_inactive_and_active_predicates(self):
        self.spec["schema"]["D"]["DateKey"] = "int64"
        for link in self.spec["relationships"][1:]:
            link["toColumn"] = "DateKey"
            self.spec["schema"][TABLE][link["fromColumn"]] = "int64"
        # A separate fact has no predicate but shares both calendar roles.
        self.spec["schema"]["Credits"] = self.spec["schema"][TABLE].copy()
        self.spec["keys"]["Credits"] = "ID"
        self.spec["relationships"] += [dict(link, fromTable="Credits") for link in self.spec["relationships"]]
        for col in ("On", "Due"):
            cases = generated(self.spec, f"'Support Logs'[{col}] > 20250331")
            dates = {r[col] for rows in selected(self.spec, cases) for r in rows}
            self.assertTrue({20250330, 20250331, 20250401} <= dates)
            for _, case in cases:
                calendar = case["tables"]["D"]
                self.assertTrue(all(int(r["Date"].replace("-", "")) == r["DateKey"] for r in calendar))
                keys = {r["DateKey"] for r in calendar}
                for fact in self.spec["keys"]:
                    self.assertTrue(all({r["On"], r["Due"]} <= keys for r in case["tables"][fact]))

    def test_entity_key_renaming_handles_case_insensitive_collisions(self):
        cases = generated(self.spec, """'Support Logs'[Area] = "b" """)
        self.assertIn("b", {r["Area"] for rows in selected(self.spec, cases) for r in rows})
        for _, case in cases:
            probe_schema.law(self.spec, case)
            names = [r["Entity"].casefold() for r in case["tables"]["E"]]
            self.assertEqual(len(names), len(set(names)))

    def test_unknown_only_and_primary_key_predicates_preserve_baseline(self):
        baseline = probe_schema.pool(self.spec, 42)
        dynamic = analysis(self.spec, "'Support Logs'[Amount] > [Threshold]")
        self.assertTrue(dynamic["unsupported"])
        self.assertFalse(dynamic["atoms"])
        self.assertEqual(baseline, condition_pool.pool(self.spec, 42, dynamic))
        self.assertEqual(baseline, generated(self.spec, "'Support Logs'[ID] > 10000"))
