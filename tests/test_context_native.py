"""Check that an apparent change of result really isolates a change in context."""

from copy import deepcopy
import os
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from context_native import expected_value, make_request, read_contexts, read_pair, validate_case, visible_rows
from daxlab import input_hash
from minimize_cases import ENGINE, study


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


class MultiTableNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = {t["id"]: t for t in study.task_list()}

    def triad(self, tid, index=0):
        ledger = self.tasks[tid]["ledgers"][index]
        def at(stores):
            return {"entities": stores, "dates": list(ledger["dates"])}

        return {"tables": deepcopy(ledger["tables"]), "a": at(ledger["entities"][:1]),
                "b": at(ledger["entities"][1:]), "union": at(list(ledger["entities"]))}

    def receipt(self, tid, case, calibrate):
        request = make_request(tid, "1", case, calibrate=calibrate)
        key = {"01": "SnapshotID", "02": "PaymentID"}.get(tid, "LineID")
        rows = []
        for side in ("a", "b", "union"):
            ids = sorted(r[key] for r in visible_rows(tid, case, side))
            row = {"ScopeValue": 0, "PairSide": side, "CandidateValue": 1, "CandidateError": False,
                   "RowIDs": ",".join(map(str, ids)), "EntityMembers": "|".join(case[side]["entities"]),
                   "DateMembers": ",".join(case[side]["dates"])}
            if calibrate:
                row["ReferenceValue"] = expected_value(tid, case, side)
            rows.append(row)
        axis = {"matrix": {"rows": rows, "errors": []}, "scalar": {"rows": [], "errors": []}}
        return {"input_sha256": input_hash(request), "result": {
            "engine": ENGINE, "version": "fixture", "definition_error": None, "axes": {"dimension": axis}}}

    def test_all_frozen_ledgers_project_independent_totals_before_union(self):
        self.assertEqual(len(self.tasks), 10)
        for tid, task in self.tasks.items():
            for i, ledger in enumerate(task["ledgers"]):
                with self.subTest(task=tid, ledger=ledger["id"]):
                    case = self.triad(tid, i)
                    request = make_request(tid, "1", case)
                    self.assertEqual(request["case"]["tables"], ledger["tables"])
                    self.assertEqual(request["task"]["relationships"], task["relationships"])
                    self.assertEqual(request["reference"], task["reference"])
                    query, = request["queries"]["dimension"]["matrix"]
                    self.assertEqual(query.count("IFERROR([Candidate], TRUE())"), 3)
                    self.assertEqual(query.count("SELECTCOLUMNS("), 3)
                    self.assertEqual(query.count("[StudyReference]"), 3)
                    result = read_contexts(tid, "1", case, self.receipt(tid, case, True))
                    oracle = study.core_tasks.oracle if tid <= "05" else study.advanced_tasks.oracle
                    expected = [oracle(tid, ledger, store, ledger["dates"])
                                for store in (*ledger["entities"], None)]
                    self.assertEqual([r["expected"] for r in result], expected)

    def test_raw_triad_requires_a_genuine_one_axis_partition(self):
        for key in ("b", "union"):
            invalid = self.triad("06")
            invalid[key]["entities"] = invalid["a"]["entities"]
            with self.assertRaises(ValueError):
                make_request("06", "1", invalid)
        case = self.triad("03")
        case["b"]["dates"] = case["b"]["dates"][:1]
        with self.assertRaises(ValueError):
            make_request("03", "1", case, calibrate=False)

    def test_active_order_date_is_distinct_from_receipt_date(self):
        case = self.triad("02")
        self.assertEqual([r["PaymentID"] for r in visible_rows("02", case, "union")], [3, 5])
        self.assertEqual(expected_value("02", case, "union"), 130)
        case["tables"]["Payments"][0]["ReceiptDate"] = "2020-01-01"
        with self.assertRaisesRegex(ValueError, "foreign key"):
            validate_case("02", case)

    def test_native_only_does_not_fetch_an_oracle_or_project_a_reference(self):
        with (patch("context_native._reference", side_effect=AssertionError("loaded DAX reference")),
              patch("context_native.expected_value", side_effect=AssertionError("called Python oracle"))):
            for tid in self.tasks:
                case = self.triad(tid)
                request = make_request(tid, "1", case, calibrate=False)
                self.assertIsNone(request["reference"])
                self.assertNotIn("StudyReference", str(request))
                self.assertNotIn("ReferenceValue", str(request))
                result = read_contexts(tid, "1", case, self.receipt(tid, case, False), calibrate=False)
                self.assertEqual(len(result), 3)
                self.assertTrue(all("expected" not in r for r in result))

    def test_nullable_contract_and_signed_data(self):
        edits = [("03", "Sales", "CustomerID", None), ("09", "Orders", "Delivered", None),
                 ("08", "D", "PriorDate", None), ("04", "Sales", "Revenue", -1234)]
        for tid, table, key, value in edits:
            case = self.triad(tid)
            for row in case["tables"][table]:
                row[key] = value
            validate_case(tid, case)
        for value in (None, True, "123", 2**63, 3.5):
            case = self.triad("04")
            case["tables"]["Sales"][0]["Revenue"] = value
            with self.assertRaisesRegex(ValueError, "integer"):
                validate_case("04", case)
        inconsistent = self.triad("09")
        inconsistent["tables"]["Orders"][0]["Delivered"] = None
        with self.assertRaisesRegex(ValueError, "Order lines"):
            validate_case("09", inconsistent)

    def test_auxiliary_tables_and_fixed_windows_are_not_optional(self):
        invalid = [
            ("08", lambda c: c["tables"].pop("Reports")),
            ("08", lambda c: c["tables"]["Reports"].append(c["tables"]["Reports"][0])),
            ("08", lambda c: c["tables"]["Reports"][0].update(Complete=2)),
            ("08", lambda c: c["tables"]["D"][0].update(PriorDate="2099-01-01")),
            ("10", lambda c: c["tables"]["TradingStatus"].pop()),
            ("10", lambda c: c["tables"]["TradingStatus"][1].update(WindowName="Prior")),
            ("10", lambda c: c["tables"]["D"][0].update(WindowName="Holiday")),
            ("10", lambda c: c["a"].update(dates=[c["tables"]["D"][0]["Date"]])),
        ]
        for tid, edit in invalid:
            case = self.triad(tid)
            edit(case)
            with self.subTest(task=tid), self.assertRaises(ValueError):
                validate_case(tid, case)

    def test_native_agreement_accepts_float_rounding_but_rejects_blank_and_wrong_order(self):
        for tid, shift, allowed in (("04", 1e-10, True), ("04", 5e-8, False),
                                    ("06", 1e-3, False), ("03", 1e-10, False)):
            case = self.triad(tid)
            receipt = self.receipt(tid, case, True)
            rows = receipt["result"]["axes"]["dimension"]["matrix"]["rows"]
            rows[0]["ReferenceValue"] += shift
            if allowed:
                read_contexts(tid, "1", case, receipt)
            else:
                with self.assertRaisesRegex(ValueError, "disagree"):
                    read_contexts(tid, "1", case, receipt)
            rows[0]["ReferenceValue"] = None
            with self.assertRaisesRegex(ValueError, "disagree"):
                read_contexts(tid, "1", case, receipt)
            rows.reverse()
            with self.assertRaisesRegex(ValueError, "filter context"):
                read_contexts(tid, "1", case, receipt)

    def test_batch_error_needs_a_successful_candidate_free_twin_to_be_attributed(self):
        case = self.triad("07")
        receipt = self.receipt("07", case, True)
        matrix = receipt["result"]["axes"]["dimension"]["matrix"]
        rows = matrix["rows"]
        matrix.update(rows=[], errors=[{"batch": 0}])
        with self.assertRaisesRegex(ValueError, "query failed"):
            read_contexts("07", "1", case, receipt)
        matrix["diagnostic"] = {"rows": rows, "reason": "candidate_boolean_conversion", "failures": [1]}
        with self.assertRaisesRegex(ValueError, "candidate-free"):
            read_contexts("07", "1", case, receipt)
        rows[1]["CandidateValue"] = None
        cells = read_contexts("07", "1", case, receipt)
        self.assertEqual([c["error"] for c in cells], [False, True, False])
        for invalid in ([], [False], [1, 1], [2, 0], [-1], [3]):
            matrix["diagnostic"]["failures"] = invalid
            with self.assertRaisesRegex(ValueError, "coordinate"):
                read_contexts("07", "1", case, receipt)

    @unittest.skipUnless(os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
                         "requires Windows Power BI Desktop and DAXLAB_TEST_NATIVE=1")
    def test_no_reference_and_new_physical_rows_share_one_catalog(self):
        from minimize_native import NativeSession
        formula = "SUM(Payments[Amount])"
        triad = self.triad("02")
        with NativeSession() as session:
            for case in (triad, {"tables": deepcopy(triad["tables"]), "right": triad["union"]}):
                single = "right" in case
                if single:
                    case["tables"]["Payments"][2]["Amount"] += 10
                request = make_request("02", formula, case, calibrate=False)
                receipt = session.evaluate(request)
                observed = read_contexts("02", formula, case, receipt, calibrate=False)
                self.assertEqual(len(observed), 1 if single else 3)
                self.assertEqual(observed[-1]["actual"], 83 if single else 73)
                self.assertNotIn("ReferenceValue", str(receipt))
            self.assertEqual(session.metrics["catalog_sessions"], 1)
            self.assertEqual(session.metrics["query_batches"], 2)
