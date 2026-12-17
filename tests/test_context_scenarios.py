"""Validate paired business conditions independently of any candidate formula."""
from collections import Counter
from copy import deepcopy
import unittest

if not __package__:
    import _checkout

from context_native import expected_value, visible_rows
from context_scenarios import RULES, legacy_pairs, valid_pair


class ContextScenarioTests(unittest.TestCase):
    def test_seeded_catalog_is_reproducible_and_invariant(self):
        for task, rules in RULES.items():
            cases = legacy_pairs(task, 17)
            self.assertEqual(cases, legacy_pairs(task, 17))
            self.assertNotEqual(cases, legacy_pairs(task, 18))
            self.assertEqual(Counter(rule for rule, _ in cases), Counter({r: 3 for r in rules}))
            for rule, case in cases:
                with self.subTest(task=task, rule=rule):
                    self.assertTrue(valid_pair(task, rule, case))
                    self.assertEqual(expected_value(task, case, "left"), expected_value(task, case, "right"))
                    self.assertGreater(len(case["rows"]), 2)
                    self.assertNotEqual(case["left"], case["right"])

    def test_invalid_filters_and_broken_fact_keys_are_rejected(self):
        for task in RULES:
            rule, case = legacy_pairs(task, 2)[0]
            invalid = deepcopy(case)
            invalid["right"] = deepcopy(invalid["left"])
            self.assertFalse(valid_pair(task, rule, invalid))
            invalid = deepcopy(case)
            invalid["left"]["dates"].clear()
            self.assertFalse(valid_pair(task, rule, invalid))
            invalid = deepcopy(case)
            invalid["right"]["entities"].append(case["entities"][-1])
            self.assertFalse(valid_pair(task, rule, invalid))
            invalid = deepcopy(case)
            invalid["rows"].append(invalid["rows"][0])
            self.assertFalse(valid_pair(task, rule, invalid))
            invalid = deepcopy(case)
            invalid["rows"][0]["Store" if task == "07" else "Entity"] = "Unlisted"
            self.assertFalse(valid_pair(task, rule, invalid))

    def test_company_history_survives_a_single_store_filter(self):
        # In the final variant, the prior purchase is in the newly selected shop.
        rule, case = legacy_pairs("07", 25)[6]
        case["rows"] = case["rows"][:2]
        self.assertNotIn(case["rows"][0]["Store"], case["left"]["entities"])
        for side in ("left", "right"):
            case[side]["dates"] = [case["rows"][1]["SaleDate"]]
            self.assertEqual(visible_rows("07", case, side), [case["rows"][1]])
            self.assertEqual(expected_value("07", case, side), 1)
        self.assertTrue(valid_pair("07", rule, case))
        case["rows"].pop(0)
        self.assertFalse(valid_pair("07", rule, case))

    def test_paid_customer_rules_distinguish_identical_numeric_results(self):
        (rule, case), (_, repeated), (_, blank) = legacy_pairs("03", 25)[:3]
        case["rows"] = [case["rows"][-1]]
        self.assertTrue(valid_pair("03", rule, case))
        self.assertFalse(valid_pair("03", "blank_customer", case))
        case["rows"][0]["Status"] = "Paid"
        self.assertFalse(valid_pair("03", rule, case))
        repeated["rows"][-1]["CustomerID"] = "Previously unseen"
        self.assertFalse(valid_pair("03", "repeat_buyer", repeated))
        blank["rows"][-1]["CustomerID"] = blank["rows"][2]["CustomerID"]
        self.assertEqual(expected_value("03", blank, "left"), expected_value("03", blank, "right"))
        self.assertFalse(valid_pair("03", "blank_customer", blank))

    def test_balance_rules_require_appropriate_snapshot_order(self):
        (_, idle), (_, staggered), (_, earlier) = legacy_pairs("01", 25)[:3]
        idle["rows"] = [idle["rows"][-1]]
        self.assertTrue(valid_pair("01", "idle_date", idle))
        staggered["rows"][-1]["Balance"] = 1
        self.assertFalse(valid_pair("01", "staggered_balance", staggered))
        staggered["rows"][-1]["Balance"] = 0
        staggered["rows"][-1]["SnapshotDate"] = staggered["rows"][1]["SnapshotDate"]
        self.assertFalse(valid_pair("01", "staggered_balance", staggered))
        earlier["rows"] = [earlier["rows"][-1]]
        self.assertFalse(valid_pair("01", "earlier_snapshot", earlier))


if __name__ == "__main__":
    unittest.main()
