"""Check that an apparent change of result really isolates a change in context."""

from copy import deepcopy
import os
import unittest

if not __package__:
    import _checkout

from context_native import expected_value, make_request, read_pair
from daxlab import input_hash
from minimize_cases import ENGINE


class ContextNativeTests(unittest.TestCase):
    def setUp(self):
        # The historical purchase is outside both the current date and the left store.
        self.case = {
            "rows": [
                {"LineID": 1, "Store": "West", "SaleDate": "2025-03-01", "Buyer": "J"},
                {"LineID": 4, "Store": "East", "SaleDate": "2025-03-03", "Buyer": "J"},
            ],
            "entities": ["West", "East"],
            "calendar": ["2025-03-01", "2025-03-02", "2025-03-03"],
            "left": {"entities": ["East"], "dates": ["2025-03-03"]},
            "right": {"entities": ["East", "West"], "dates": ["2025-03-03"]},
        }
        self.formula = "IF(HASONEVALUE(E[Entity]), 1, 0)"
        self.request = make_request("07", self.formula, self.case)
        first = {"PairSide": "left", "ScopeValue": 0, "EntityMembers": "East",
                 "DateMembers": "2025-03-03", "RowIDs": "4", "ReferenceValue": 1,
                 "CandidateValue": 1, "CandidateError": False}
        second = dict(first, PairSide="right", EntityMembers="East|West", CandidateValue=0)
        axis = {"matrix": {"rows": [first, second], "errors": []},
                "scalar": {"rows": [], "errors": []}}
        self.receipt = {
            "input_sha256": input_hash(self.request),
            "result": {"engine": ENGINE, "version": "fixture", "definition_error": None,
                       "axes": {"dimension": axis}},
        }

    def test_both_totals_share_facts_and_use_all_stores_for_history(self):
        self.assertEqual(self.request["case"]["tables"]["Sales"], self.case["rows"])
        self.assertEqual(len(self.request["queries"]["dimension"]["matrix"]), 1)
        self.assertEqual(read_pair("07", self.formula, self.case, self.receipt), [
            {"expected": 1, "actual": 1, "visible_rows": [4], "error": False},
            {"expected": 1, "actual": 0, "visible_rows": [4], "error": False},
        ])
        self.case["rows"][0]["Buyer"] = "K"
        self.assertEqual(expected_value("07", self.case, "left"), 0)
        with self.assertRaisesRegex(ValueError, "request digest"):
            read_pair("07", self.formula, self.case, self.receipt)

    def test_scope_member_or_oracle_drift_never_becomes_a_difference(self):
        edits = {"PairSide": "left", "ScopeValue": False, "DateMembers": "2025-03-02",
                 "EntityMembers": "East", "RowIDs": "1,4", "ReferenceValue": 0,
                 "CandidateError": 1, "CandidateValue": True}
        for key, value in edits.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                receipt = deepcopy(self.receipt)
                receipt["result"]["axes"]["dimension"]["matrix"]["rows"][1][key] = value
                read_pair("07", self.formula, self.case, receipt)

    def test_native_failures_distinguish_invalid_batch_and_cell_error(self):
        result = self.receipt["result"]
        matrix = result["axes"]["dimension"]["matrix"]
        result["definition_error"] = "invalid DAX"
        with self.assertRaisesRegex(ValueError, "define"):
            read_pair("07", self.formula, self.case, self.receipt)
        result["definition_error"] = None
        matrix["errors"] = [{"batch": 0}]
        with self.assertRaisesRegex(ValueError, "query failed"):
            read_pair("07", self.formula, self.case, self.receipt)
        matrix["errors"] = []
        matrix["rows"][1].update(CandidateError=True, CandidateValue=None)
        self.assertTrue(read_pair("07", self.formula, self.case, self.receipt)[1]["error"])
        matrix["rows"].pop()
        with self.assertRaisesRegex(ValueError, "two native"):
            read_pair("07", self.formula, self.case, self.receipt)

    def test_only_selected_accounts_contribute_and_duplicate_snapshots_are_invalid(self):
        snapshot = {"SnapshotID": 1, "Entity": "West", "SnapshotDate": "2025-03-03", "Balance": 0}
        self.case["rows"] = [snapshot]
        self.assertIsNone(expected_value("01", self.case, "left"))
        self.assertEqual(expected_value("01", self.case, "right"), 0)
        self.case["rows"].append(dict(snapshot, SnapshotID=2))
        with self.assertRaisesRegex(ValueError, "one snapshot"):
            make_request("01", "1", self.case)

    def test_empty_id_and_void_status_do_not_count_as_paying_customers(self):
        sale = {"LineID": 1, "Entity": "East", "SaleDate": "2025-03-03",
                "CustomerID": None, "Status": "Paid"}
        self.case["rows"] = [sale, dict(sale, LineID=2, CustomerID="J", Status="Void"),
                             dict(sale, LineID=3, CustomerID="J", Entity="West")]
        self.assertEqual(expected_value("03", self.case, "left"), 0)
        self.assertEqual(expected_value("03", self.case, "right"), 1)
        self.case["right"]["entities"].append("Phantom")
        with self.assertRaisesRegex(ValueError, "selection"):
            make_request("03", "1", self.case)

    @unittest.skipUnless(os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
                         "requires Windows Power BI Desktop and DAXLAB_TEST_NATIVE=1")
    def test_desktop_returns_one_batch_even_if_a_context_has_no_rows(self):
        from minimize_native import NativeSession
        with NativeSession() as session:
            first = read_pair("07", self.formula, self.case, session.evaluate(self.request))
            self.assertEqual([r["actual"] for r in first], [1, 0])
            self.case["right"]["dates"] = ["2025-03-02"]
            request = make_request("07", self.formula, self.case)
            second = read_pair("07", self.formula, self.case, session.evaluate(request))
            self.assertEqual(second[1], {"expected": 0, "actual": 0, "error": False, "visible_rows": []})
            self.assertEqual(session.metrics["query_batches"], 2)
            self.assertEqual(session.metrics["catalog_sessions"], 1)
