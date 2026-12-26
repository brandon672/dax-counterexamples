"""Exercise import through lab.py, including copyable output and no-clobber paths."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

if not __package__:
    import _checkout
    from test_pbi_import import fixture, pbit
else:
    from .test_pbi_import import fixture, pbit

from dax_input import parse_measure
from lab_paths import ROOT
from probe import probe_plan


class ModelCLI(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.doc = fixture()
        (self.root / "report.pbit").write_bytes(pbit(self.doc))

    def cli(self, *args, error=False):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "lab.py"), "probe", *args],
                                cwd=self.root, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        return result.stderr if error else result.stdout

    def test_export_editable_schema_and_definition(self):
        listing = self.cli("--from-model", "report.pbit", "--list-measures")
        self.assertIn("Sales[Cash Received]", listing)
        self.assertEqual(len(list(self.root.iterdir())), 1)
        self.cli("--init-schema", "model.json", "--from-model", "report.pbit",
                 "--extract-measure", "cash received", "--measure-out", "cash.dax")
        model = (self.root / "model.json").read_text("utf8")
        self.assertNotIn("private-", model)
        definition = (self.root / "cash.dax").read_text("utf8")
        plan = probe_plan(schema=json.loads(model), expression=definition)
        self.assertEqual(plan["measure_name"], "Cash Received")
        self.assertIn("USERELATIONSHIP", plan["expression"])
        self.assertIn("already exists", self.cli("--init-schema", "model.json", "--from-model",
                                                 "report.pbit", error=True))
        self.assertEqual(model, (self.root / "model.json").read_text("utf8"))

    def test_measure_alone_does_not_require_a_star_or_mix_diagnostics_into_dax(self):
        self.doc["model"]["relationships"] = []
        measure = self.doc["model"]["tables"][2]["measures"][0]
        measure.update(name="Revenue ($)", expression="IF ( [Gross] = 0, 0, [Gross] )")
        (self.root / "model.bim").write_text(json.dumps(self.doc), encoding="utf-8-sig")
        result = self.cli("--from-model", "model.bim", "--extract-measure", measure["name"])
        self.assertEqual(parse_measure(result.strip()), (measure["name"], measure["expression"]))

    def test_failed_import_leaves_no_partial_draft(self):
        for args in (["--from-model", "report.pbit", "--extract-measure", "missing", "--measure-out", "x.dax"],
                     ["--from-model", "report.pbit", "--template", "retail"], ["--list-measures"]):
            self.cli("--init-schema", "draft.json", *args, error=True)
            self.assertEqual([p.name for p in self.root.iterdir()], ["report.pbit"])
