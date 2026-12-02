"""Regression tests for equal-budget decisions on fictional balance observations."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


MODULE = Path(__file__).resolve().parents[1] / "studies/account-balance/paired_balance.py"
SPEC = importlib.util.spec_from_file_location("balance_panel", MODULE)
panel = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(panel)

KEYS = [(a, d, "detail") for a in ("A", "B") for d in ("01", "02", "03")]
KEYS += [("A", None, "subtotal"), ("B", None, "subtotal"), (None, None, "total")]
SELECTED = [("A","01"), ("A","03"), ("B","02")]


def record(name, screen, audit=(8,), model="example", formula=None):
    results = {}
    for ledger, positions in [("screen", screen), ("audit_a", audit), ("audit_b", [])]:
        cells = []
        for i, (a,d,level) in enumerate(KEYS):
            cells.append({"account": a, "day": d, "level": level, "expected": 1,
                          "actual": 8 if i in positions else 1, "state": "wrong" if i in positions else "pass"})
        probe = {"account": "X", "day":None, "level":"boundary","expected":None,"actual":None,"state":"pass"}
        results[ledger] = {"cells":cells, "boundary":probe}
    return {"id": name, "model": model, "variant": name, "expression":formula or name, "results":results}


class BalancePairTests(unittest.TestCase):
    def test_quick_replay_creates_a_fresh_report_each_time(self):
        root = Path(__file__).resolve().parents[1]
        expected = (MODULE.parent / "REPORT.md").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            reports = set()
            for _ in range(2):
                run = subprocess.run([sys.executable, str(root / "lab.py"), "replay"],
                                     cwd=directory, check=True, capture_output=True, text=True)
                path_line = next(line for line in run.stdout.splitlines() if line.startswith("Report: "))
                report = Path(path_line.removeprefix("Report: "))
                self.assertEqual(report.parent.parent, Path(directory).resolve() / "runs")
                self.assertEqual(report.read_bytes(), expected)
                reports.add(report)
            self.assertEqual(len(reports), 2)

    def test_pairing_and_error_density(self):
        rows = [record("none", []), record("rollup", [8]), record("detail", [1]),
                record("shared", [0,1,2,3]), record("clean", [], ())]
        data = panel.summarize(rows, SELECTED)
        self.assertEqual(data["overall"]["paired_false_admissions"],
                         {"both":1, "detail_only":1, "hierarchy_only":1, "neither":1})
        self.assertEqual(data["overall"]["sparsity_bins"],
                         {"0":["none"],"1-3":["detail","rollup"],"4-9":["shared"]})
        self.assertEqual(sum(data["six_cell_distributions"]["attempts"].values()),84)
        self.assertEqual(data["overall"]["detail_admitted"],3)
        self.assertIn("4 defined measures failed", panel.markdown(data))

    def test_enumeration_uses_same_mask_and_exact_text_sensitivity(self):
        rows = [record("1", [8], formula="same"), record("2", [8], formula="same"),
                record("3", [8], model="other", formula="same")]
        data = panel.summarize(rows, SELECTED)
        self.assertEqual(data["six_cell_distributions"]["attempts"], {"0":56,"3":28})
        self.assertEqual(data["six_cell_distributions"]["unique_expression"], {"0":56,"2":28})
        self.assertEqual(data["unique_expression"]["detail_false_admitted"],2)

    def test_probes_and_definition_failures_never_enter_adjudication(self):
        clean = record("clean", [], ())
        clean["results"]["audit_b"]["boundary"].update(state="wrong",actual=0)
        broken = record("broken", [])
        for view in broken["results"].values():
            for c in [*view["cells"],view["boundary"]]:
                c.update(state="definition_error",actual=None)
        absent = {"id":"absent","model":"example","variant":"Z","expression":"","results":{}}
        data=panel.summarize([clean,broken,absent],SELECTED)
        self.assertEqual((data["overall"]["attempts"],data["overall"]["defined"],data["overall"]["audit_fails"]),
                         (3,1,0))
        self.assertIsNone(data["overall"]["false_admission_difference_pp"])
        self.assertIn("no denominator",panel.markdown(data))
        broken["results"]["screen"]["boundary"]["state"] = "pass"
        with self.assertRaises(ValueError):
            panel.summarize([broken],SELECTED)

    def test_evaluation_error_and_bad_geometry(self):
        row=record("x",[],())
        row["results"]["audit_a"]["cells"][0].update(state="candidate_error",actual=None)
        data=panel.summarize([row], SELECTED)
        self.assertEqual(data["candidates"][0]["first_audit_failure"]["state"],"candidate_error")
        self.assertEqual(data["candidates"][0]["audit_counts"]["audit_a"]["candidate_error"],1)
        with self.assertRaises(ValueError):
            panel.summarize([row], [*SELECTED[:2], ("X","03")])
        row["results"]["audit_a"]["cells"].pop()
        with self.assertRaises(ValueError):
            panel.summarize([row],SELECTED)
