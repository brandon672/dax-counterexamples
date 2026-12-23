"""Acceptance checks for the two dated example submissions included with the release."""
from contextlib import redirect_stdout
from html import unescape
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import ledger
from ledger_model import validate_draft


EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "ledgers"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class ReleasedLedgers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.workspace = Path(temp.name)
        for name in ("receipts", "margin"):
            source = EXAMPLES / name
            command = ["replay", str(source / "lock.json"), "--recording", str(source / "native.json"),
                       "--out", str(cls.workspace / name)]
            with patch("ledger_review.run_engine", side_effect=AssertionError("replay must stay offline")):
                with redirect_stdout(StringIO()):
                    ledger.main(command)

    def test_archives_rebuild_exact_html_and_keep_both_original_inputs(self):
        for name in ("receipts", "margin"):
            with self.subTest(name=name):
                source, output = EXAMPLES / name, self.workspace / name
                html = (output / "report.html").read_text(encoding="utf-8")
                self.assertEqual(html, (source / "report.html").read_text(encoding="utf-8"))
                original = read(source / "lock.json")
                native = read(source / "native.json")
                self.assertEqual(original, read(output / "lock.json"))
                self.assertEqual(native, read(output / "native.json"))
                self.assertEqual(original["history"][-1]["draft"], read(source / "draft.json"))
                data = read(output / "evaluation.json")
                self.assertEqual(data["history"], original["history"])
                self.assertEqual(data["lock_sha256"], native["lock_sha256"])
                self.assertIn(native["input_sha256"], html)
                self.assertIn(data["engine_version"], html)
                visible = unescape(html)
                self.assertIn("Synthetic example · Tool-generated", visible)
                self.assertIn("lock.json", visible)
                for revision in original["history"]:
                    self.assertIn(revision["digest"], html)
                    self.assertNotIn(revision["draft"]["author"]["name"], visible)
                for src in data["formulas"]:
                    self.assertIn(src["expression"], visible)
                    self.assertIn(src["raw_sha256"], html)
                self.assertEqual({src["model"] for src in data["formulas"]}, {"qwen-coder-7b", "phi4-mini"})
                for cell in data["cells"]:
                    self.assertIn(cell["scope"]["id"], visible)
                    if cell["expect"]["reason"]:
                        self.assertIn(cell["expect"]["reason"], visible)

    def test_unfilled_templates_have_no_consent_or_embedded_answers(self):
        for task in ("05", "07"):
            with self.subTest(task=task):
                doc = validate_draft(read(EXAMPLES / f"template-{task}.json"))
                self.assertEqual(doc["task"], task)
                self.assertEqual(doc["author"], {"name": "", "share": False, "origin": "unspecified", "seen": "unknown"})
                self.assertTrue(all(not rows for rows in doc["tables"].values()))
                for scope in doc["scopes"]:
                    self.assertEqual(scope["expect"], {"kind": "unanswered", "value": None, "reason": ""})

    def test_month_of_order_controls_receipts_and_keeps_original_disagreement(self):
        data = read(self.workspace / "receipts" / "evaluation.json")
        first, current = data["history"]
        self.assertIsNone(first["parent"])
        self.assertEqual(first["digest"], current["parent"])
        self.assertNotEqual(first["digest"], current["digest"])
        self.assertEqual(first["draft"]["scopes"][0]["expect"]["kind"], "unanswered")
        self.assertEqual(current["draft"]["scopes"][0]["expect"]["value"], 60)
        self.assertEqual(current["draft"]["author"]["origin"], "tool")
        cells = {cell["scope"]["month"]: cell for cell in data["cells"]}
        # The same May order was paid in June and July, even with the May filter active.
        may = cells["2025-05"]
        self.assertEqual(may["rows"], {"Orders": [1], "P": [1, 2]})
        self.assertEqual((may["expect"]["value"], may["python"], may["native"]["value"]), (60, 60, 60))
        june = cells["2025-06"]
        self.assertEqual((june["expect"]["value"], june["python"], june["native"]["value"]), (10, 0, 0))
        self.assertEqual(june["state"], "human_disagreement")
        self.assertEqual({item["score"] for item in june["candidates"].values()}, {"excluded"})
        july = cells["2025-07"]
        self.assertEqual((july["state"], july["python"], july["native"]["value"]), ("eligible", 0, 0))
        self.assertEqual((data["summary"]["eligible"], data["summary"]["scopes"]), (2, 3))

    def test_margins_distinguish_real_zero_undefined_and_missing_answers(self):
        data = read(self.workspace / "margin" / "evaluation.json")
        cells = {cell["expect"]["kind"]: cell for cell in data["cells"]}
        self.assertEqual(set(cells), {"number", "blank", "insufficient", "unanswered"})
        zero, blank = cells["number"], cells["blank"]
        self.assertEqual((zero["state"], zero["python"], zero["native"]["value"]), ("eligible", 0, 0))
        self.assertEqual((blank["state"], blank["python"], blank["native"]["value"]), ("eligible", None, None))
        self.assertEqual((zero["rows"]["Sales"], blank["rows"]["Sales"]), ([2], [1]))
        self.assertEqual(cells["insufficient"]["python"], -1)
        for kind in ("insufficient", "unanswered"):
            self.assertEqual(cells[kind]["state"], kind)
            self.assertEqual({item["score"] for item in cells[kind]["candidates"].values()}, {"excluded"})
        self.assertEqual(data["summary"]["eligible"], 2)
        self.assertEqual(data["history"][-1]["draft"]["author"]["origin"], "tool")
