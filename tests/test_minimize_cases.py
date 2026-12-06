"""Check the reduction predicate with hand-counted, occupied coordinates."""
from dataclasses import replace
import unittest

if not __package__:
    import _checkout

from daxlab import input_hash
from minimize_cases import ENGINE, load_cases


def recording(case, selected, answers):
    rows = []
    for (entity, day), (ids, expected, actual) in answers.items():
        rows.append({"EntityKey": entity, "DayKey": day, "EntityRolled": entity is None,
                     "DateRolled": day is None, "ScopeValue": 11 if day else 10 if entity else 0,
                     "DateMembers": day or ",".join(case.dates), "RowsPresent": len(ids),
                     "RowIDs": ",".join(map(str, ids)), "ReferenceValue": expected,
                     "CandidateValue": actual, "CandidateError": False})
    return {"input_sha256": input_hash(case.request(selected)),
            "result": {"engine": ENGINE, "version": "engineering fixture", "definition_error": None,
                       "axes": {"dimension": {"matrix": {"errors": [], "rows": rows}}}}}


class MinimizeCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases()

    def setUp(self):
        self.a = self.cases["A"]
        self.buyer_ids = [1, 4, 6]  # one historical H, then H in each of two visible stores
        self.buyer_answers = {
            ("Juniper", "2026-01-28"): ([4], 1, 1), ("Cedar", "2026-01-29"): ([6], 1, 1),
            ("Juniper", None): ([4], 1, 1), ("Cedar", None): ([6], 1, 1),
            (None, None): ([4, 6], 1, 0)}

    def test_dynamic_support_and_period_representation(self):
        self.assertEqual(self.a.precheck([1, 4])["represented_entities"], ["Juniper"])
        self.assertEqual(self.a.precheck([1, 2])["entity_count"], 0)
        receipt = recording(self.a, self.buyer_ids, self.buyer_answers)
        result = self.a.adjudicate(self.buyer_ids, receipt)
        self.assertTrue(result["matches"])
        self.assertEqual(len(result["cells"]), 5)
        self.assertEqual(len(self.cases["B"].ids), 28)
        self.assertEqual(self.cases["B"].template["formula"], self.a.template["formula"])

    def test_new_metric_can_supply_its_own_oracle_and_target_class(self):
        def distinct_days(case, source, rows, entity, day):
            return len({r[case.day_column] for r in source})

        case = replace(self.a, id="another-metric", oracle=distinct_days, target_output="blank")
        answers = dict(self.buyer_answers)
        answers[None, None] = ([4, 6], 2, None)
        raw = recording(case, self.buyer_ids, answers)
        self.assertTrue(case.adjudicate(self.buyer_ids, raw)["matches"])
        zero_case = replace(case, target_output="zero")
        self.assertEqual(zero_case.adjudicate(self.buyer_ids, raw)["reason"],
                         "grand_total_output_class_changed")

    def test_syntax_blanks_point_errors_and_source_damage_cannot_pass(self):
        for edit, reason in [
            ({"CandidateValue": None}, "grand_total_output_class_changed"),
            ({"CandidateValue": None, "CandidateError": True}, "candidate_evaluation_error")]:
            with self.subTest(reason=reason):
                raw = recording(self.a, self.buyer_ids, self.buyer_answers)
                raw["result"]["axes"]["dimension"]["matrix"]["rows"][-1].update(edit)
                self.assertEqual(self.a.adjudicate(self.buyer_ids, raw)["reason"], reason)
        raw = recording(self.a, self.buyer_ids, self.buyer_answers)
        raw["result"]["definition_error"] = "rejected"
        self.assertFalse(self.a.adjudicate(self.buyer_ids, raw)["matches"])
        raw = recording(self.a, self.buyer_ids, self.buyer_answers)
        raw["result"]["axes"]["dimension"]["matrix"]["rows"].pop(0)
        with self.assertRaisesRegex(ValueError, "occupied coordinates"):
            self.a.adjudicate(self.buyer_ids, raw)
        with self.assertRaisesRegex(ValueError, "distinct source"):
            self.a.request([1, 4, 4])
        with self.assertRaisesRegex(ValueError, "requested subset"):
            self.a.adjudicate([1, 4, 6, 7], raw)

    def test_original_balance_subtotal_errors_exclude_the_strict_predicate(self):
        c = self.cases["C"]
        selected = [103, 106]
        answers = {("A01", "2025-03-25"): ([103],94,94), ("B02","2025-03-29"): ([106],61,61),
                   ("A01",None): ([103],94,None), ("B02",None): ([106],61,None),
                   (None,None): ([103,106],155,None)}
        raw = recording(c, selected, answers)
        self.assertEqual(c.adjudicate(selected, raw)["reason"], "subtotal_mismatch")
        self.assertTrue(c.adjudicate(selected, raw, "historical")["matches"])
        with self.assertRaisesRegex(ValueError, "Unknown predicate"):
            self.a.adjudicate(self.buyer_ids, {}, "historical")
