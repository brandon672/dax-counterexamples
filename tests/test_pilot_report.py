from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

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
        self.assertIn("1 个来源代号 · 2 份账本 · 4 条不同初稿 · 7 个收到的筛选 · 8 个", bucket)
        self.assertEqual(bucket.count(">4 / 8<"), 2)
        for text in ("5 / 8", "2 / 4", "1 / 4", "获得全过", "失去全过"):
            self.assertIn(text, bucket)
        for text in ("BLANK（空白）", "0%", "收入合计 50，成本合计 50", "关联到 2 笔回款", "PaymentID", "expr-",
                     self.author["ledgers"][0]["digest"], "手算与参考有分歧", "未填写理由"):
            self.assertIn(text, page)
        doc = Document(page)
        self.assertFalse(doc.scripts)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))
        self.assertTrue(all(href.startswith("#") and href[1:] in doc.ids for href in doc.hrefs))

    def test_empty_intake_has_no_performance_scores(self):
        page = render({"mode": "pilot", "authors": [], "intake": {"rows": []}})
        self.assertIn("登记表有 0 条收件记录", page)
        self.assertEqual(page.count("本组没有已复核账本"), 3)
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
        self.assertIn("重复收件", page)
        self.assertIn("&lt;img&gt;", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertFalse(Document(page).scripts)
        self.assertIn("去重前　可计分", page)
        self.assertIn("&lt;b&gt;最初的理由 &amp; 更多&lt;/b&gt;", page.split('id="exceptions"')[1])

    def test_received_ledger_without_eligible_scopes_has_no_vacuous_pass(self):
        author = deepcopy(self.author)
        author.update(group="supplement", participant="P02")
        author["ledgers"] = [author["ledgers"][1]]
        ledger = author["ledgers"][0]
        ledger["cells"] = [cell for cell in ledger["cells"] if cell["state"] in ("unanswered", "insufficient")]
        page = render({"mode": "pilot", "authors": [author], "intake": {"rows": []}})
        group = page.split('id="group-supplement"')[1].split("</article>")[0]
        self.assertIn("<h3>补充个案</h3>", group)
        self.assertIn("1 个来源代号 · 1 份账本 · 2 条不同初稿 · 2 个收到的筛选 · 0 个", group)
        self.assertIn("无法估计", group)
        self.assertIn("无法评估", group)
        self.assertNotIn('class="fraction"', group)
        author["group"] = "main"
        main = render({"mode": "pilot", "authors": [author], "intake": {"rows": []}})
        self.assertIn("<h3>外部主分析</h3><p>1 位作者", main)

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
            with self.assertRaisesRegex(ValueError, "摘要"):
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
        self.assertIn("该版本无此筛选", section)
        self.assertIn("BLANK（空白）", section)
        self.assertIn("0%", section)
        self.assertIn("冻结后新增筛选　追加筛选", after)
        self.assertIn("销售明细（LineID）　更改 1", after)
