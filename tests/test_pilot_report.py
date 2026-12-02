from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if not __package__:
    import _checkout

from daxlab import read_json
from ledger_model import lock
from pilot_report import read_followups, render
from pilot_score import evaluate


ROOT = Path(__file__).resolve().parents[1]


class Document(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.ids = []
        self.hrefs = []
        self.scripts = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.hrefs.append(attrs["href"])
        if tag == "script" or "src" in attrs:
            self.scripts.append(tag)


class PilotReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prior = read_json(ROOT / "studies/external-pilot/internal-check.json")
        locks = {k: read_json(ROOT / v) for k, v in prior["input_ledgers"].items()}
        evaluation, _ = evaluate(locks, prior["native"])
        cls.author = {**evaluation, "participant": "内部校准", "group": "internal"}

    def test_calibration_shows_native_pairs_and_transaction_evidence(self):
        page = render({"mode": "calibration", "authors": [self.author], "intake": {"rows": []}})
        bucket = page.split('id="group-internal"')[1].split("</article>")[0]
        self.assertIn("Sources 1 · Ledgers 2 · Distinct drafts 4 · Submitted filters 7 · Eligible draft–filter pairs 8", bucket)
        self.assertEqual(bucket.count(">4 / 8<"), 2)
        for text in ("5 / 8", "2 / 4", "1 / 4", "Complete passes gained", "Complete passes lost"):
            self.assertIn(text, bucket)
        for text in (">BLANK<", "0%", "revenue 50, cost 50", "have 2 matching receipts", "PaymentID", "expr-",
                     self.author["ledgers"][0]["digest"], "Author and references disagree", "No reason supplied"):
            self.assertIn(text, page)
        doc = Document(page)
        self.assertIn("The May order brought in 10", page)
        self.assertNotRegex(page, r"[\u4e00-\u9fff]")
        self.assertFalse(doc.scripts)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))
        self.assertTrue(all(href.startswith("#") and href[1:] in doc.ids for href in doc.hrefs))

    def test_empty_intake_has_no_performance_scores(self):
        page = render({"mode": "pilot", "authors": [], "intake": {"rows": []}})
        self.assertIn("Intake contains 0 submissions", page)
        self.assertEqual(page.count("No reviewed ledgers in this group"), 3)
        self.assertNotIn("0 / 0", page)
        self.assertNotIn("0%", page.split("<body>")[1])
        self.assertNotIn('class="fraction"', page)

    def test_private_fields_are_omitted_and_text_is_escaped(self):
        author = deepcopy(self.author)
        author.update(participant="<script>匿名</script>", group="supplement")
        cell = author["ledgers"][0]["cells"][0]
        cell["initial_state"] = "eligible"
        cell["state"] = "duplicate_conflict"
        cell["expect"]["reason"] = "<b>最初的理由 & 更多</b>"
        row = {"participant": "P01", "task": "05", "group": "duplicate", "reason": "<img>重复",
               "organizer_note": "不要列出未选字段"}
        page = render({"mode": "pilot", "authors": [author], "intake": {"rows": [row]}})
        self.assertNotIn("不要列出未选字段", page)
        self.assertIn("Repeat submission", page)
        self.assertIn("&lt;img&gt;", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertFalse(Document(page).scripts)
        self.assertIn("Before deduplication · Eligible", page)
        self.assertIn("&lt;b&gt;最初的理由 &amp; 更多&lt;/b&gt;", page.split('id="exceptions"')[1])

    def test_received_ledger_without_eligible_scopes_has_no_vacuous_pass(self):
        author = deepcopy(self.author)
        author.update(group="supplement", participant="P02")
        author["ledgers"] = [author["ledgers"][1]]
        ledger = author["ledgers"][0]
        ledger["cells"] = [cell for cell in ledger["cells"] if cell["state"] in ("unanswered", "insufficient")]
        page = render({"mode": "pilot", "authors": [author], "intake": {"rows": []}})
        group = page.split('id="group-supplement"')[1].split("</article>")[0]
        self.assertIn("<h3>Supplementary cases</h3>", group)
        self.assertIn("Sources 1 · Ledgers 1 · Distinct drafts 2 · Submitted filters 2 · Eligible draft–filter pairs 0", group)
        self.assertIn("Undefined", group)
        self.assertIn("Not evaluated", group)
        self.assertNotIn('class="fraction"', group)
        author["group"] = "main"
        main = render({"mode": "pilot", "authors": [author], "intake": {"rows": []}})
        self.assertIn("<h3>Independent authors</h3><p>Authors 1", main)

    def test_later_snapshots_show_scope_edits_and_keys_but_preserve_frozen_scores(self):
        original = read_json(ROOT / "examples/ledgers/margin/lock.json")
        original_id = original["history"][-1]["digest"]
        draft = deepcopy(original["history"][-1]["draft"])
        draft["scopes"][0]["expect"].update(kind="number", value=0, reason="<核对后的理由>")
        added = deepcopy(draft["scopes"][1])
        added.update(id="追加筛选", month="2025-06")
        draft["scopes"].append(added)
        draft["tables"]["Sales"][0]["Cost"] += 10
        draft["author"]["name"] = "不能展示的作者字段"
        second = lock(draft, original)
        del draft["scopes"][0]
        third = lock(draft, second)
        ids = [e["digest"] for e in third["history"]]
        row = {"root_digest": ids[0], "digest": original_id, "later_digests": ids[-2:],
               "registered_later_digests": [ids[-1]], "task": "07"}
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / (ids[0] + ".json")).write_text(json.dumps(original), encoding="utf-8")
            (directory / (ids[-1] + ".json")).write_text(json.dumps(third), encoding="utf-8")
            notes = read_followups(row, directory)
            with self.assertRaisesRegex(ValueError, "digests"):
                read_followups({**row, "later_digests": ["a" * 64]}, directory)
        self.assertEqual([item["digest"] for item in notes], ids[-2:])
        self.assertEqual(notes[0]["tables"]["Sales"]["modified"], [1])
        self.assertNotIn("不能展示的作者字段", json.dumps(notes, ensure_ascii=False))
        author = deepcopy(self.author)
        data = {"mode": "pilot", "authors": [author], "intake": {"rows": []}}
        before = render(data)
        author["ledgers"][1]["followups"] = notes
        after = render(data)
        self.assertEqual(before.split('<section id="intake">')[0], after.split('<section id="intake">')[0])
        section = after.split('id="cell-0-1-0"')[1].split('id="cell-0-1-1"')[0]
        self.assertIn("&lt;核对后的理由&gt;", section)
        self.assertIn("Filter absent from this revision", section)
        self.assertIn(">BLANK<", section)
        self.assertIn("0%", section)
        self.assertIn("Filter added after freeze · 追加筛选", after)
        self.assertIn("Sales lines (LineID) · Changed 1", after)
