"""Static hints rank the permitted checks before any test data is examined."""
import unittest

if not __package__:
    import _checkout

from context_risk import prioritize


class ContextRiskTests(unittest.TestCase):
    def test_store_cardinality_is_visible_through_comments_and_fallback_arguments(self):
        expression = """VAR StoreKey =
            SeLeCtEdVaLuE ( /* context */ 'e' [Entity], IF(TRUE(), "unknown", "N/A") )
            RETURN COUNTROWS(FILTER(ALL(Sales), Sales[Store] = StoreKey))"""
        rules = ["first_time_buyer", "repeat_buyer", "empty_entity", "repeat_buyer"]
        ranking = prioritize("07", expression, rules)
        self.assertEqual([item["rule"] for item in ranking],
                         ["empty_entity", "first_time_buyer", "repeat_buyer"])
        self.assertIn("SELECTEDVALUE", ranking[0]["reasons"][0])
        self.assertEqual(ranking, prioritize("07", expression, rules))
        self.assertEqual(len(rules), 4)

    def test_nested_calls_and_outer_aliases_preserve_the_customer_check(self):
        direct = "IF(ISBLANK(MIN('Sales'[CustomerID])), 0, COUNTROWS(Customers))"
        indirect = "VAR FirstId = MIN(Sales[CustomerID]) RETURN IF(ISBLANK(FirstId), 0, COUNTROWS(Customers))"
        rules = ["repeat_buyer", "unpaid_only"]
        direct_risk = prioritize("03", direct, rules)
        self.assertEqual(direct_risk, prioritize("03", indirect, rules))
        self.assertEqual(direct_risk[0]["rule"], "unpaid_only")
        self.assertIn("ISBLANK", direct_risk[0]["reasons"][0])
        partial = indirect.replace(" RETURN", " & \"test\" RETURN")
        self.assertLess(prioritize("03", partial, rules)[0]["score"], direct_risk[0]["score"])

    def test_distinguishes_calendar_end_and_observed_dates(self):
        rules = ["earlier_snapshot", "staggered_balance", "idle_date"]
        for column, rule in [("D[Date]", "idle_date"), ("Snapshots[SnapshotDate]", "staggered_balance")]:
            for fn in ["MAX", "LASTDATE"]:
                expression = f"VAR d0 = {fn}({column}) RETURN CALCULATE(SUM(Snapshots[Balance]), d0)"
                ranking = prioritize("01", expression, rules)
                self.assertEqual(ranking[0]["rule"], rule)
                self.assertIn(column, ranking[0]["reasons"][0])

    def test_only_complete_matching_calls_are_signals(self):
        decoys = [
            'VAR note = "A ""SELECTEDVALUE(E[Entity])"" call" RETURN 1',
            "// SELECTEDVALUE(E[Entity])\n-- HASONEVALUE(E[Entity])\n1",
            "/* SELECTEDVALUE(E[Entity]) */ [SELECTEDVALUE(E[Entity]])]",
            "SELECTEDVALUE('E''x'[Entity])",
            "SELECTEDVALUE('E'[Entity]]x])",
            "SELECTEDVALUE('Else'[Entity], E[Entity])",
            "SELECTEDVALUE(E[Entity]",
            "VAR SELECTEDVALUE = 1 RETURN SELECTEDVALUE",
            "HASONEVALUE(E[Entity] + 1)",
            "NOTSELECTEDVALUE(E[Entity])",
        ]
        for expression in decoys:
            with self.subTest(expression=expression):
                self.assertEqual(prioritize("07", expression, ["empty_entity"]),
                                 [{"rule": "empty_entity", "score": 0, "reasons": []}])

    def test_preserves_rule_inventory_and_stable_ties(self):
        rules = ["unknown", "repeat_buyer", "blank_customer", "unpaid_only", "unknown"]
        expr = "SUMX(VALUES(E[Entity]); DISTINCTCOUNT(Sales[CustomerID]))"
        ranking = prioritize("03", expr, rules)
        self.assertEqual([item["rule"] for item in ranking],
                         ["repeat_buyer", "blank_customer", "unknown", "unpaid_only"])
        self.assertEqual(prioritize("03", expr, []), [])
        self.assertEqual([item["rule"] for item in prioritize("01", expr, rules)],
                         list(dict.fromkeys(rules)))
        self.assertEqual(prioritize("07", "SELECTEDVALUE(E[Entity])", ["repeat_buyer"])[0]["score"], 0)


if __name__ == "__main__":
    unittest.main()
