"""Input coverage, evidence diagnostics, and the exploratory development panel."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import dax_conditions
import probe
import probe_quality
import probe_schema

STUDY = Path(__file__).resolve().parents[1] / "studies/context-generalization/conditions"
sys.path.insert(0, str(STUDY))
try:
    import compare_inputs as experiment
    import development as dev
finally:
    sys.path.remove(str(STUDY))


def sample(expr, values, output=(0, 0)):
    spec = dev.model("joint")
    model = probe_schema.contract(spec)
    analysis = dax_conditions.analyze(model, expr)
    pair = probe_schema.pool(spec, 0)[0]
    case = pair[1]
    first = case["tables"]["Sales"][0]
    case["tables"]["Sales"] = [dict(first, ID=i + 1, **row) for i, row in enumerate(values)]
    probe_schema.law(spec, case)
    cells = [dict(actual=x, error=False,
                  visible_by_table=probe_schema.visible(spec, case["tables"], case[s]))
             for x, s in zip(output, ("left", "right"))]
    # The unused pool member is deliberately malformed.
    return probe_quality.diagnose(spec, analysis, [pair, None],
                                  [dict(index=0, cells=cells)], "conditioned-v1")


class EvidenceQuality(unittest.TestCase):
    def test_same_row_required_and_only_executed_inputs_count(self):
        formula = 'FILTER(Sales, Sales[Status]="Paid" && Sales[Amount]>=10000)'
        rows = [dict(Status="Paid", Amount=50), dict(Status="Void", Amount=10000)]
        q = sample(formula, rows)
        self.assertEqual([c["yes"] for c in q["conditions"]], [2, 2])
        self.assertEqual((q["eligible"], q["nonempty"], q["level"]), (0, 2, "Low"))
        self.assertTrue(any("complete" in reason for reason in q["reasons"]))
        rows.append(dict(Status="Paid", Amount=10100))
        q = sample(formula, rows, (None, 0))
        self.assertEqual(q["eligible"], 2)
        self.assertEqual([q["boundaries"][0][b] for b in ("below", "equal", "above")], [2]*3)
        self.assertEqual((q["distinct_outputs"], q["states"], q["selections"]), (2, 2, 2))

    def test_constant_or_unknown_never_creates_a_violation(self):
        q = sample("42", [{}], (42, 42))
        self.assertEqual((q["eligible"], q["level"]), (None, "Low"))
        self.assertTrue(any("intentional" in r for r in q["reasons"]))
        q = sample("FILTER(Sales, Sales[Amount] > [Target])", [{}], (1, 2))
        self.assertIsNone(q["eligible"])
        self.assertTrue(q["unsupported"])
        q = sample("FILTER(Sales, NOT ISBLANK(Sales[Buyer]))", [dict(Buyer="B1")], (1, 2))
        self.assertEqual(q["eligible"], 2)
        self.assertNotEqual(q["level"], "Low")
        q = sample('FILTER(Sales, Sales[Buyer] = "B1")', [dict(Buyer=None)])
        self.assertEqual((q["conditions"][0]["unknown"], q["unknown_contexts"]), (2, 2))

    def test_plan_selects_only_external_generators(self):
        for bad in ("v999", False):
            with self.assertRaises(ValueError):
                probe.probe_plan(schema=dev.model("amount"), expression="0", generator=bad)
        with self.assertRaises(ValueError):
            probe.probe_plan(task="03", expression="0", generator="baseline-v2")
        q = probe.probe_plan(schema=dev.model("status"), expression="0")
        self.assertNotIn("generator", q)  # Unversioned historical plan.

    def test_fixed_pool_uses_the_actual_ledger_on_each_side(self):
        from context_scenarios import scenarios
        from context_native import visible_rows, axiom_views
        case_pool = scenarios("03", 1729)
        steps = []
        for i, (_, case) in enumerate(case_pool):
            cells = []
            for view in axiom_views("03", case):
                for key in ("left", "right", "a", "b", "union"):
                    if key in view:
                        ids = [r["LineID"] for r in visible_rows("03", view, key)]
                        cells.append(dict(visible_rows=ids, error=False, actual=0))
            steps.append(dict(index=i, cells=cells))
        q = probe_quality.fixed_inputs("03", 'FILTER(Sales, Sales[Status] = "Paid")', case_pool, steps)
        self.assertGreater(q["eligible"], 0)
        self.assertEqual(q["conditions"][0]["yes"] + q["conditions"][0]["no"],
                         sum(len(c["visible_rows"]) for step in steps for c in step["cells"]))

    def test_offline_development_comparison(self):
        with patch("minimize_native.NativeSession", side_effect=AssertionError("no engine")):
            data = experiment.verify()
        self.assertEqual(len(data), 4 * len(dev.CASES))
        for arm in experiment.ARMS:
            group = [row for row in data if row["generator"] == arm]
            self.assertEqual(sum(row["requests"] for row in group), 240)
            self.assertFalse(any(row["errors"] for row in group))
            negatives = [row for row in group if row["role"] in ("correct", "equivalent")]
            self.assertEqual(len(negatives), 11)
            self.assertFalse(any(row["wrong_cells"] or row["violations"] for row in negatives))
            self.assertFalse(any(row["eligible"] for row in group if row["case"] == "restricted"))
            self.assertTrue(all(row["wrong_cells"] for row in group if row["violations"]))
            self.assertEqual({(r["requests"], r["contexts"]) for r in group}, {(12, 30)})
        metrics = [(sum(r["eligible"] for r in data if r["generator"] == arm),
                    sum(bool(r["violations"]) for r in data if r["generator"] == arm),
                    sum(r["boundary_bins"] for r in data if r["generator"] == arm))
                   for arm in experiment.ARMS]
        self.assertEqual(metrics, [(112, 2, 16), (364, 9, 36)])

    @unittest.skipUnless(os.name == "nt" and os.getenv("DAXLAB_TEST_NATIVE") == "1",
                         "requires Windows Power BI Desktop and DAXLAB_TEST_NATIVE=1")
    def test_live_cli_default_and_baseline_replay(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            schema = dev.model("status")
            schema["axioms"] = ["additive_partition@entity"]
            model, formula = folder / "model.json", folder / "measure.dax"
            model.write_text(json.dumps(schema), encoding="utf-8")
            formula.write_text("Paid sales = " + dev.expression("status", True), encoding="utf-8")
            for baseline in (True, False):
                z, html = folder / "proof.zip", folder / "proof.html"
                command = ["probe", "--schema", str(model), "--formula", str(formula), "--budget", "4",
                           "--html", str(html), "--out", str(z)]
                if baseline:
                    command += ["--generator", "baseline"]
                with patch.object(sys, "argv", command), redirect_stdout(StringIO()) as output:
                    probe.main()
                result = probe.replay_custom(z)
                self.assertEqual(result["reduction"] is None, baseline)
                self.assertIn("Evidence quality", html.read_text("utf-8"))
                if baseline:
                    self.assertEqual(result["quality"]["eligible"], 0)
                    self.assertIn("Evidence quality: Low", output.getvalue())
                else:
                    self.assertEqual(result["quality"]["generator"], "conditioned-v1")
                    self.assertTrue(result["reduction"]["trace"]["one_minimal"])
                    self.assertGreater(result["quality"]["eligible"], 0)
                modified = deepcopy(result)
                modified["quality"]["eligible"] = 999
                with self.assertRaises(ValueError):
                    probe._verify_custom(modified)
