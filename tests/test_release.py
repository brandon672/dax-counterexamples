"""Regression checks on recorded engine observations, with no Power BI dependency."""

import copy
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

if not __package__:
    import _checkout

import cases
import daxlab


class DisplayedMatrix(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.rows = []
        self.cell_text = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.active = "matrix" in attrs.get("class", "").split()
        if self.active and tag == "tr":
            self.rows.append((attrs.get("data-task"), []))
        if self.active and tag in ("th", "td"):
            self.cell_text = []
            self.rows[-1][1].append((attrs, self.cell_text))

    def handle_data(self, data):
        if self.cell_text is not None and data.strip():
            self.cell_text.append(data.strip())

    def handle_endtag(self, tag):
        if tag in ("th", "td"):
            self.cell_text = None
        elif tag == "table":
            self.active = False


class ReleaseCommandTests(unittest.TestCase):
    def command(self, *args, **kwargs):
        return subprocess.check_output([sys.executable, str(daxlab.ROOT / "lab.py"), *args],
                                       text=True, encoding="utf-8", **kwargs)

    def test_core_help_and_historical_discovery(self):
        help_text = self.command("--help")
        for command in ("replay", "minimize", "studio", "bench"):
            self.assertIn(command, help_text)
        self.assertNotIn("pilot", help_text)
        self.assertIn("pilot", self.command("tools"))

    def test_both_help_screens_lead_with_three_workflows(self):
        for text in (self.command("--help"), self.command("probe", "--help")):
            commands = [line.strip() for line in text.splitlines() if line.strip().startswith("python lab.py")]
            self.assertIn("--formula", commands[0])
            self.assertEqual(commands[1:3], ["python lab.py studio", "python lab.py replay"])
        archive = self.command("probe", "--help").split("Research archives")[1]
        for tool in ("seal", "pool", "axioms", "priors"):
            self.assertIn(tool, archive)

    def test_cli_starters_and_csv_never_clobber_a_model(self):
        from probe_schema import contract
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "sales.csv").write_text("LineID,Store,Date,Revenue\n1,A,2025-02-02,12.50\n", "utf-8")
            for name, args in (("retail", []), ("stock", ["--template", "inventory"]),
                               ("csv", ["--from-csv", "Sales=sales.csv"])):
                model = path / (name + ".json")
                self.command("probe", "--init-schema", model.name, *args, cwd=folder)
                data = json.loads(model.read_text("utf-8"))
                self.assertEqual(contract(data)["measure_table"], "Stock" if name == "stock" else "Sales")
            self.assertEqual(data["schema"]["Sales"]["Revenue"], "double")
            model.write_text("my draft", encoding="utf-8")
            with self.assertRaises(subprocess.CalledProcessError):
                self.command("probe", "--init-schema", model.name, cwd=folder, stderr=subprocess.PIPE)
            self.assertEqual(model.read_text("utf-8"), "my draft")

    def test_public_matrix_matches_every_archived_draft(self):
        page = DisplayedMatrix()
        page.feed((daxlab.ROOT / "docs/index.html").read_text(encoding="utf-8"))
        with ZipFile(daxlab.ROOT / "studies/cross-model/six-settings.zip") as archive:
            study = json.loads(archive.read("six-settings/summary.json"))
        columns = {"GPT-5.5 medium": "medium", "GPT-5.5 low": "low",
                   "GPT-4.1": "openai-4.1-16384", "GPT-4.1 mini": "openai-4.1-mini-16384",
                   "Qwen2.5 Coder-7B": "qwen-coder-7b", "Phi-4 mini": "phi4-mini"}
        header, *rows = page.rows
        self.assertEqual([" ".join(label) for attrs, label in header[1]], ["Indicator", *columns])
        self.assertEqual([tid for tid, _ in rows], [i["id"] for i in study["indicators"]])
        for tid, (label, *cells) in rows:
            self.assertEqual(len(cells), len(columns))
            self.assertEqual(" ".join(label[1]), f"{tid} {study['tasks']['medium'][tid]['name']}")
            for lane, (attrs, displayed) in zip(columns.values(), cells):
                with self.subTest(task=tid, setting=lane):
                    result = study["tasks"][lane][tid]
                    correct = sum(c["state"] == "pass" for ledger in result["native"].values()
                                  for c in ledger["cells"])
                    outcome = result["classification"]
                    expected = {"compile_error": "Compile", "matrix_error": "Query"}.get(outcome, f"{correct}/27")
                    self.assertEqual((attrs["data-outcome"], attrs["data-correct"], " ".join(displayed)),
                                     (outcome, str(correct), expected))

    def test_bundled_replay_runs_without_git_and_legacy_output_stays_reproducible(self):
        env = dict(os.environ, PATH="", PYTHONUTF8="1")
        output = self.command("replay", "--cross-model", env=env)
        self.assertIn("Verified 60 first drafts", output)
        self.assertIn("GPT-4.1 mini", output)
        with TemporaryDirectory() as temp:
            out = Path(temp) / "balance"
            self.command("replay", "--out", str(out), env=env)
            self.assertEqual((out / "REPORT.md").read_bytes(),
                             (daxlab.ROOT / "studies/account-balance/REPORT.md").read_bytes())


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = daxlab.demo_request()
        cls.record = daxlab.read_json(daxlab.RECORDING)
        cls.report = daxlab.evaluate(cls.request, cls.record, "replay")
        cls.items = {item["formula_id"]: item for item in cls.report["evaluations"]}

    def test_hand_calculated_cases(self):
        cases.self_test()

    def test_control_and_candidate_provenance(self):
        daxlab.check_controls(self.report)
        self.assertEqual(len(self.report["evaluations"]), 8)
        generated = [item for item in self.report["evaluations"] if item["kind"] == "candidate"]
        self.assertEqual({item["task"] for item in generated}, {"customers", "receipts"})
        self.assertTrue(all(item["source"] for item in generated))
        self.assertEqual(sum(len(item["cells"]) for item in self.items.values()), 192)

    def test_demo_display_preserves_recorded_sources_and_user_labels(self):
        original = copy.deepcopy(self.report)
        html = daxlab.render_report(self.report)
        self.assertEqual(self.report, original)
        self.assertIn("The model version was not pinned.", html)
        self.assertIn("evaluation.json", html)
        for item in original["evaluations"]:
            if item["kind"] == "candidate":
                self.assertIn(f'{item["task"]}-draft', html)
                self.assertNotIn(item["formula_id"], html)
                self.assertNotIn(item["source"], html)
                supplied = dict(item, formula_id="candidate", source="Analyst <review>")
                self.assertIn("Analyst &lt;review&gt;", daxlab.render_report(dict(original, evaluations=[supplied])))

    def test_cross_store_needs_only_data(self):
        failure = self.items["customers-sum-stores"]["witness"]
        self.assertEqual((failure["expected"], failure["actual"]), (3, 4))
        self.assertEqual(failure["scope_id"], "total")
        self.assertTrue(failure["minimal"])
        self.assertFalse(failure["requires_both"])

    def test_cross_month_needs_data_and_filter(self):
        failure = self.items["receipts-order-date"]["witness"]
        self.assertEqual((failure["expected"], failure["actual"]), (20, 100))
        self.assertTrue(failure["requires_both"])
        self.assertEqual(len(failure["removal_checks"]), 2)
        self.assertTrue(all(c["actual"] == c["expected"] for c in failure["removal_checks"]))

    def test_stale_or_incomplete_run_rejected(self):
        stale = copy.deepcopy(self.request)
        stale["cases"][0]["rows"][0]["CustomerID"] = "different"
        with self.assertRaises(ValueError):
            daxlab.index_results(stale, self.record)
        for repeat in (True, False):
            broken = copy.deepcopy(self.record)
            cells = broken["result"]["cells"]
            if repeat:
                cells.append(cells[0])
            else:
                cells.pop()
            with self.assertRaises(ValueError):
                daxlab.index_results(self.request, broken)

    def test_blank_is_retained_and_reported(self):
        changed = copy.deepcopy(self.record)
        cell = next(c for c in changed["result"]["cells"] if c["formula"] == "customers-codex")
        cell["value"] = None
        report = daxlab.evaluate(self.request, changed, "replay")
        candidate = next(e for e in report["evaluations"] if e["formula_id"] == "customers-codex")
        self.assertTrue(candidate["witness"])
        self.assertIn("BLANK", daxlab.render_report(report))


if __name__ == "__main__":
    unittest.main()
