import copy
import json
import unittest

if not __package__:
    import _checkout

from bench_data import reference
from ledger_model import MAX_EXACT_INTEGER, loads, lock, make_case, template, validate_draft, validate_lock


class LedgerInputTests(unittest.TestCase):
    def test_four_expectations_survive_export_with_their_own_meaning(self):
        doc = template("07")
        doc["scopes"] = [
            {"id": kind, "month": "2024-02", "store": '东"店' if i % 2 else None,
             "expect": {"kind": kind, "value": 0 if kind == "number" else None,
                        "reason": "未收到完整成本。" if kind == "insufficient" else ""}}
            for i, kind in enumerate(("number", "blank", "insufficient", "unanswered"))]
        self.assertEqual(validate_draft(loads(json.dumps(doc, ensure_ascii=False))), doc)
        self.assertEqual(validate_lock(loads(json.dumps(lock(doc)))), doc)
        case = make_case(doc)
        self.assertEqual(len(case["tables"]["D"]), 29)
        self.assertEqual(case["tables"]["D"][-1]["Date"], "2024-02-29")
        self.assertEqual(case["scopes"][1]["filters"][1]["values"], ['东"店'])
        self.assertEqual(case["tables"]["Sales"], [])

    def test_reference_projects_date_and_store_filters_and_zero_revenue(self):
        doc = template("07")
        doc["tables"]["Sales"] = [
            {"LineID": 1, "SaleDate": "2025-05-16", "Store": "A", "Revenue": 0, "Cost": 50},
            {"LineID": 2, "SaleDate": "2025-05-16", "Store": "B", "Revenue": 50, "Cost": 50},
            {"LineID": 3, "SaleDate": "2025-06-01", "Store": "B", "Revenue": 200, "Cost": 50}]
        doc["scopes"] = [dict(doc["scopes"][0], id=store, store=store) for store in ("A", "B")]
        case = make_case(doc)
        self.assertEqual([reference("07", case, s) for s in case["scopes"]], [None, 0])
        self.assertEqual([c["Date"] for c in (case["tables"]["D"][0], case["tables"]["D"][-1])],
                         ["2025-05-01", "2025-06-01"])

    def test_order_month_includes_future_payments_and_excludes_other_orders(self):
        doc = template("05")
        doc["tables"] = {
            "Orders": [{"OrderID": 1, "OrderDate": "2025-05-09", "OrderAmount": 60},
                       {"OrderID": 2, "OrderDate": "2025-04-20", "OrderAmount": 8}],
            "P": [{"PaymentID": 1, "OrderID": 1, "ReceiptDate": "2025-06-01", "Amount": 10},
                  {"PaymentID": 2, "OrderID": 1, "ReceiptDate": "2025-07-01", "Amount": 50},
                  {"PaymentID": 3, "OrderID": 2, "ReceiptDate": "2025-05-02", "Amount": 8}]}
        case = make_case(doc)
        self.assertEqual(reference("05", case, case["scopes"][0]), 60)
        self.assertEqual((case["tables"]["D"][0]["Date"], case["tables"]["D"][-1]["Date"]),
                         ("2025-04-20", "2025-07-01"))
        other = copy.deepcopy(doc)
        other["title"] = "另一本账"
        other["author"]["name"] = "另一位作者"
        other["scopes"][0]["expect"].update(kind="number", value=20, reason="另一种业务假设。")
        self.assertEqual(make_case(other), case)
        other["tables"]["P"][0]["Amount"] = 11
        self.assertNotEqual(make_case(other)["id"], case["id"])

    def test_errors_identify_rows_and_unsupported_filters(self):
        doc = template("05")
        doc["tables"]["P"] = [{"PaymentID": 1, "OrderID": 7, "ReceiptDate": "2025-05-03", "Amount": 10}]
        with self.assertRaisesRegex(ValueError, "P row 1.OrderID"):
            validate_draft(doc)
        doc["tables"]["Orders"] = [{"OrderID": 7, "OrderDate": "2025-05-02", "OrderAmount": 25}]
        for field, value in (("Amount", 0), ("ReceiptDate", "2025-02-30"),
                             ("PaymentID", MAX_EXACT_INTEGER + 1), ("OrderID", True)):
            with self.subTest(field=field):
                invalid = copy.deepcopy(doc)
                invalid["tables"]["P"][0][field] = value
                with self.assertRaisesRegex(ValueError, f"P row 1.{field}"):
                    validate_draft(invalid)
        doc["tables"]["Orders"].append(doc["tables"]["Orders"][0])
        with self.assertRaisesRegex(ValueError, "Orders row 2.OrderID"):
            make_case(doc)
        for task, field in (("05", "store"), ("07", "Sales.Cost")):
            invalid = template(task)
            invalid["scopes"][0][field] = "A"
            with self.assertRaisesRegex(ValueError, field):
                validate_draft(invalid)

    def test_incomplete_answers_and_invalid_dates_do_not_become_blanks(self):
        for kind, value, reason in (("number", None, ""), ("number", True, ""), ("number", float("nan"), ""),
                                    ("insufficient", None, ""), ("blank", 0, ""), ("unanswered", 0, "")):
            with self.subTest(kind=kind, value=value):
                doc = template("07")
                doc["scopes"][0]["expect"] = {"kind": kind, "value": value, "reason": reason}
                with self.assertRaisesRegex(ValueError, "expect"):
                    validate_draft(doc)
        doc = template("07")
        for val in ("2025-2", "2025-14", "1900-02", None):
            doc["scopes"][0]["month"] = val
            with self.assertRaisesRegex(ValueError, "month"):
                validate_draft(doc)
        doc = template("07")
        doc["scopes"].append(dict(doc["scopes"][0], id="other", month="2050-12"))
        with self.assertRaisesRegex(ValueError, "date table"):
            make_case(doc)

    def test_content_and_revision_hashes_survive_numeric_json_roundtrip(self):
        a = template("07")
        a["scopes"][0]["expect"].update(kind="number", value=0.0)
        first = lock(a)
        a["scopes"][0]["expect"]["value"] = 0
        restored = copy.deepcopy(first)
        restored["history"][0]["draft"]["scopes"][0]["expect"]["value"] = 0
        self.assertEqual(validate_lock(restored), a)
        self.assertEqual(lock(a, previous=restored), first)
        a["scopes"][0]["expect"]["value"] = 0.25
        second = lock(a, previous=restored)
        self.assertEqual(second["history"][1]["parent"], first["history"][0]["digest"])
        self.assertEqual(validate_lock(second), a)
        a["scopes"][0]["expect"]["value"] = 0.75
        self.assertEqual(validate_lock(second)["scopes"][0]["expect"]["value"], 0.25)
        self.assertEqual(validate_lock(first)["scopes"][0]["expect"]["value"], 0)
        for field in ("parent", "digest", "draft"):
            bad = copy.deepcopy(second)
            if field == "draft":
                bad["history"][0]["draft"]["author"]["share"] = True
            else:
                bad["history"][1][field] = "different"
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_lock(bad)
        with self.assertRaisesRegex(ValueError, "task ID"):
            lock(template("05"), previous=first)

    def test_json_import_rejects_duplicate_keys_and_nonstandard_numbers(self):
        for text in ('{"scopes":[{"kind":"blank","kind":"unanswered"}]}', 'NaN', 'Infinity', '{}{'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                loads(text)
