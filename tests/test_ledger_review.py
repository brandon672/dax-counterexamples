from copy import deepcopy
from html.parser import HTMLParser
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from daxlab import input_hash
from ledger_model import lock, template
from ledger_report import render_report
from ledger_review import matches, review


def sample():
    draft = template("07")
    draft["title"] = "独立样本 <交易>"
    draft["tables"]["Sales"] = [
        {"LineID": 1, "Store": "A", "SaleDate": "2025-05-12", "Revenue": 0, "Cost": 50},
        {"LineID": 2, "Store": "B", "SaleDate": "2025-05-10", "Revenue": 50, "Cost": 50}]
    observations = [("a", "A", "blank", None), ("b", "B", "number", 0),
                    ("c", "B", "number", 0.25), ("d", "A", "insufficient", None),
                    ("e", "A", "unanswered", None)]
    draft["scopes"] = [{"id": sid, "store": store, "month": "2025-05",
                        "expect": {"kind": kind, "value": value, "reason": "我的计算 <b>说明</b>"}}
                       for sid, store, kind, value in observations]
    return draft


def engine_fixture(request):
    case = request["tasks"][0]["cases"][0]
    values = []
    for formula in request["formulas"]:
        for scope in case["scopes"]:
            sid = scope["id"]
            value = 0 if sid in {"b", "c"} else None
            if formula["id"].startswith("initial-qwen") and sid == "b":
                value = None
            values.append({"formula": formula["id"], "case": case["id"], "scope": sid, "value": value})
    return {"input_sha256": input_hash(request), "recorded_utc": "test",
            "result": {"engine": "unit-test-fixture", "version": "test", "cells": values, "errors": []}}


class LedgerReviewTests(unittest.TestCase):
    def setUp(self):
        self.draft = sample()
        self.locked = lock(self.draft)
        with patch("ledger_review.run_engine", side_effect=engine_fixture):
            self.evaluation, self.recording = review(self.locked)

    def test_all_four_kinds_and_candidate_denominators(self):
        ev = self.evaluation
        self.assertEqual([c["state"] for c in ev["cells"]],
                         ["eligible", "eligible", "human_disagreement", "insufficient", "unanswered"])
        self.assertEqual([c["rows"]["Sales"] for c in ev["cells"]], [[1], [2], [2], [1], [1]])
        self.assertEqual(ev["summary"]["eligible"], 2)
        self.assertEqual(ev["summary"]["candidates"]["initial-qwen-coder-7b-07"],
                         {"pass": 1, "mismatch": 1, "error": 0, "excluded": 3})
        with patch("ledger_review.run_engine", side_effect=AssertionError("Offline playback invoked native engine")):
            self.assertEqual(review(self.locked, self.recording), (ev, self.recording))

    def test_rejects_cross_revision_record_even_when_only_reason_changes(self):
        self.draft["scopes"][0]["expect"]["reason"] = "修改理由"
        latest = lock(self.draft, self.locked)
        with self.assertRaisesRegex(ValueError, "digest"):
            review(latest, self.recording)
        # Changing only the visible digest on the native record still leaves a different native request.
        relabeled = {**self.recording, "lock_sha256": latest["history"][-1]["digest"]}
        with self.assertRaisesRegex(ValueError, "inputs"):
            review(latest, relabeled)
        with patch("ledger_review.run_engine", side_effect=engine_fixture):
            revised, _ = review(latest)
        self.assertEqual(revised["history"][0], self.locked["history"][0])
        self.assertIn("修改理由", render_report(revised))
        self.assertIn("Revision 1", render_report(revised))

    def test_reference_and_candidate_errors_are_distinct(self):
        altered = deepcopy(self.recording)
        result = altered["result"]
        case_id = result["cells"][0]["case"]
        for formula, scope in [("gold-07", "a"), ("initial-phi4-mini-07", "b")]:
            result["cells"] = [c for c in result["cells"] if (c["formula"], c["scope"]) != (formula, scope)]
            result["errors"].append({"formula": formula, "case": case_id, "scope": scope, "message": "诊断文字"})
        next(c for c in result["cells"] if c["formula"] == "gold-07" and c["scope"] == "c")["value"] = 9
        ev, _ = review(self.locked, altered)
        self.assertEqual([c["state"] for c in ev["cells"][:3]], ["reference_error", "eligible", "reference_disagreement"])
        self.assertEqual(ev["cells"][2]["expect"]["value"], 0.25)
        self.assertEqual(ev["summary"]["candidates"]["initial-phi4-mini-07"],
                         {"pass": 0, "mismatch": 0, "error": 1, "excluded": 4})
        self.assertIn("诊断文字", render_report(ev))
        result["cells"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            review(self.locked, altered)

    def test_report_displays_source_and_keeps_user_text_literal(self):
        seen = []
        class Tags(HTMLParser):
            def handle_starttag(self, tag, attrs):
                seen.append(tag)
        html = render_report(self.evaluation)
        Tags().feed(html)
        self.assertNotIn("script", seen)
        self.assertNotIn("交易", seen)
        self.assertIn("&lt;b&gt;说明&lt;/b&gt;", html)
        for txt in ["0%", "BLANK", "Insufficient information", "Unanswered", "studies/benchmark/artifacts/generations.json",
                    "Native DAX reference", "Python reference", "Qwen2.5-Coder", "Phi-4-mini", "LineID", "Locked revisions"]:
            self.assertIn(txt, html)

    def test_damaged_record_fails_as_an_input_error(self):
        for delta in ({"result": []}, {"recorded_utc": None}):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                review(self.locked, {**self.recording, **delta})
        altered = deepcopy(self.recording)
        altered["result"]["cells"][0] = "missing observation fields"
        with self.assertRaises(ValueError):
            review(self.locked, altered)

    def test_order_trace_groups_post_month_receipts_with_original_order(self):
        self.assertFalse(matches("05", 100000000, 100000001))
        self.assertFalse(matches("05", None, 0))
        draft = template("05")
        draft["tables"] = {
            "Orders": [{"OrderID": 1, "OrderDate": "2025-05-11", "OrderAmount": 60}],
            "P": [{"OrderID": 1, "PaymentID": 1, "ReceiptDate": "2025-06-01", "Amount": 10},
                  {"OrderID": 1, "PaymentID": 2, "ReceiptDate": "2025-07-01", "Amount": 50}]}
        draft["scopes"][0]["expect"] = {"kind": "number", "value": 60, "reason": "十加五十"}
        with patch("ledger_review.run_engine", side_effect=engine_fixture):
            ev, _ = review(lock(draft))
        result = ev["cells"][0]
        self.assertEqual(result["python"], 60)
        self.assertEqual(result["rows"], {"Orders": [1], "P": [1, 2]})
        self.assertEqual(result["state"], "reference_disagreement")
