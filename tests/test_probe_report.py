"""The hosted study and native single-run witnesses must work from a checkout."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

import context_evidence
import context_lab
import probe
import probe_report

ROOT = Path(__file__).resolve().parents[1]


class ProbeReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(context_evidence.BUNDLE) as z:
            def read(key):
                return json.loads(z.read(f"derived/{key}.json"))

            cls.examples = read("minimal")
            cls.study = {"quadrants": read("quadrants"), "report": read("budgets"),
                         "verification": {
                             "minimal": {"results": cls.examples},
                             "bounded": {"results": read("bounded"),
                                         "engine": json.loads(z.read("native/bounded.json"))["engine"]}}}

    def test_pages_lab_matches_study_and_both_pages_have_local_links(self):
        docs = ROOT / "docs"
        hosted = (docs / "context-search.html").read_bytes()
        self.assertEqual(context_lab.render(self.study).encode("utf-8"), hosted)
        self.assertIn(b'href="./index.html#witness" data-site', hosted)
        self.assertIn(b'href="./context-search.pdf" data-site', hosted)
        self.assertTrue((docs / "context-search.pdf").is_file())
        self.assertIn(b'href="https://github.com/brandon672/dax-counterexamples">GitHub</a>', hosted)
        classic = (docs / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="witness"', classic)
        self.assertIn('href="./context-search.html"', classic)

    def test_sealed_example_has_three_switchable_views_and_complete_proof(self):
        with patch("socket.socket.connect", side_effect=AssertionError("Report went online")):
            data = probe._read_zip(ROOT / "examples/custom-schema/sample.zip")
            probe._verify_custom(data)
            html = probe_report.render(data)
        self.assertEqual(html, probe_report.render(data))
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("<script", html)
        self.assertIn("Additive partition", html)
        self.assertIn("sum to 64", html)
        self.assertIn("Service Teams[Team]", html)
        self.assertIn("Calendar[WorkDay]", html)
        self.assertEqual(html.count('name="pick" checked'), 1)
        for side, n in (("a", 2), ("b", 2), ("union", 4)):
            self.assertIn(f'id="pick-{side}" aria-controls="view-{side}"', html)
            self.assertIn(f'data-side="{side}" for="pick-{side}"', html)
            self.assertIn(f'#pick-{side}:checked~#view-{side}', html)
            grid = html.split(f'id="view-{side}"')[1].split('class="context">', 2)[1]
            self.assertIn("Work Logs", grid)
            self.assertIn("Credits", grid)
            self.assertEqual(grid.count('class="visible"'), n)
        for check in data["reduction"]["trace"]["certificate"]:
            self.assertIn(check["removed"], html)
        for key in ("proof", "history", "signals", "formula"):
            self.assertIn(f'<details id="{key}">', html)
        data["reduction"]["trace"]["certificate"][0]["matches"] = True
        with self.assertRaisesRegex(ValueError, "deletion"):
            probe_report.render(data)

    def test_custom_ledger_values_are_escaped_in_every_filter_view(self):
        data = probe._read_zip(ROOT / "examples/custom-schema/sample.zip")
        row = data["reduction"]["case"]["tables"]["Work Logs"][0]
        row["Channel"] = '<img src=x onerror="alert(1)">'
        html = probe_report.render(data)
        self.assertNotIn("<img", html)
        self.assertEqual(html.count("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;"), 3)

    def test_builtin_pair_and_triad_keep_blank_separate_from_zero(self):
        for task, model, sides in (("03", "GPT-4.1", ["left", "right"]),
                                   ("04", "GPT-4.1 mini", ["a", "b", "union"])):
            row = next(r for r in self.examples if r["task"] == task
                       and r["label"] == model and r["source"] == "bounded")
            plan = dict(task=task, strategy="adaptive", budget=1, expression="Test")
            html = probe_report.render(dict(plan=plan, ranking=[], steps=[], receipts={},
                                            scope=None, reduction=row))
            for side in sides:
                self.assertIn(f'data-side="{side}"', html)
            self.assertIn("1-minimal certificate", html)
            if len(sides) == 2:
                self.assertIn("<strong>0</strong>", html)
                self.assertIn("<strong>BLANK</strong>", html)

    def test_no_hit_and_execution_error_are_distinct_and_text_is_escaped(self):
        data = probe._read_zip(ROOT / "examples/custom-schema/sample.zip")
        data["reduction"] = None
        value = "</pre><script>alert(1)</script><img src=x>"
        data["plan"]["expression"] = value
        data["ranking"][0]["reasons"] = [value]
        for state, title in (("consistent", "No violation observed"), ("runtime_error", "Execution errors")):
            data["steps"][0]["state"] = state
            html = probe_report.render(data)
            self.assertIn(f"<h1>{title}</h1>", html)
            self.assertNotIn("<script", html)
            self.assertNotIn("<img", html)
            self.assertEqual(html.count("&lt;script&gt;"), 2)
