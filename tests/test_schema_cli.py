"""Exercise the public schema entry point against a real, candidate-only recording."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout
    from test_probe_schema import sample
else:
    from .test_probe_schema import sample

from axiom_study import Receipts
from context_axioms import ADD, BOUNDS, COUNT, IDLE
from context_external import observe
from context_native import ENGINE
from context_reduce import components, failure_signature
from request_identity import input_hash
import probe
import probe_schema as schema

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/custom-schema"
SAMPLE = DEMO / "sample.zip"


class SchemaCLI(unittest.TestCase):
    def setUp(self):
        deny = AssertionError("External model read a benchmark answer.")
        for name in ("_reference", "expected_value"):
            self.enterContext(patch("context_native." + name, side_effect=deny))

    def test_replay_reconstructs_queries_and_every_single_deletion(self):
        data = probe._read_zip(SAMPLE)
        spec = json.loads((DEMO / "model.json").read_text("utf8"))
        plan = probe.probe_plan(schema=spec, budget=8, expression=(DEMO / "measure.dax").read_text("utf8").strip())
        self.assertEqual(data["format"], probe.EXTERNAL_V1)
        self.assertEqual(data["plan"], plan)
        for key in ("pool_sha256", "ranking", "steps", "reduction", "receipts"):
            self.assertTrue(data[key])
        calls = []
        recorded = Receipts(recorded=data["receipts"])

        def offline(request):
            self.assertIsNone(request["reference"])
            self.assertNotIn("StudyReference", str(request))
            self.assertIn("IFERROR([Candidate], TRUE())", str(request["queries"]))
            calls.append(request)
            return recorded(request)

        with patch("minimize_native.NativeSession", side_effect=AssertionError("Offline only")):
            probe._verify_custom(data)
            rebuilt = probe._custom(plan, recorded, version=data["format"])
            self.assertEqual(rebuilt, data)
            from context_external import run
            self.assertEqual(run(plan, offline, legacy_calendar=True)["steps"], data["steps"])
            self.assertNotEqual(input_hash(schema.pool(spec, plan["seed"])), data["pool_sha256"])
        self.assertGreaterEqual(len(calls), len(data["receipts"]))
        reduced = data["reduction"]
        self.assertEqual(failure_signature(reduced["before"]), failure_signature(reduced["after"]))
        self.assertEqual(reduced["after"]["axiom"], ADD)
        cells = reduced["after"]["cells"]
        self.assertAlmostEqual(cells[2]["actual"], 101 / 3)
        self.assertEqual([c["actual"] for c in cells[:2]], [37, 27])
        self.assertEqual(cells[-1]["visible_by_table"], {"Credits": [4, 5], "Work Logs": [1, 2]})
        self.assertEqual(len(set(cells[-1]["visible_rows"])), 4)
        self.assertTrue(all(type(k) is int for k in cells[-1]["visible_rows"]))
        trace = reduced["trace"]
        self.assertTrue(trace["one_minimal"])
        labels = components(reduced["case"], row_keys=spec["keys"])
        self.assertEqual(len(labels), 8)
        self.assertCountEqual(labels, [d["removed"] for d in trace["certificate"]])
        for entry in trace["certificate"]:
            self.assertFalse(entry["matches"])
            self.assertEqual(set(entry["remaining"]), set(labels) - {entry["removed"]})

    def support_fixture(self):
        spec = json.loads((DEMO / "model.json").read_text("utf8"))
        expr = "SUM('Work Logs'[Minutes]) - SUM(Credits[Minutes])"
        plan = probe.probe_plan(schema=spec, expression=expr, budget=72)
        cases = {input_hash(case["tables"]): case for _, case in schema.pool(spec, plan["seed"])}

        def fixture(request):
            self.assertEqual(request["formula"], expr)
            self.assertIsNone(request["reference"])
            tables = request["case"]["tables"]
            case = cases[input_hash(tables)]
            rows = []
            for side in (("a", "b", "union") if "union" in case else ("left", "right")):
                view = case[side]
                seen = schema.visible(spec, tables, view)
                total = sum(row["Minutes"] * (1 if table == "Work Logs" else -1)
                            for table, key in spec["keys"].items() for row in tables[table]
                            if row[key] in seen[table])
                rows.append(dict(PairSide=side, ScopeValue=0, CandidateError=False, CandidateValue=total,
                                 EntityMembers="|".join(sorted(view["entities"])),
                                 DateMembers=",".join(sorted(view["dates"])),
                                 FactRows0=",".join(map(str, seen["Credits"])),
                                 FactRows1=",".join(map(str, seen["Work Logs"]))))
            axis = dict(matrix=dict(rows=rows, errors=[]), scalar=dict(rows=[], errors=[]))
            result = dict(engine=ENGINE, version="fixture", definition_error=None, axes={"dimension": axis})
            return dict(input_sha256=input_hash(request), result=result)

        return plan, fixture

    def test_adaptive_feedback_runs_to_budget_with_colliding_keys_across_facts(self):
        # A first-query hit never reaches Scheduler.tell. Exercise every
        # feedback step with a consistent measure over two independent keys.
        plan, fixture = self.support_fixture()
        data = probe._custom(plan, Receipts(session=SimpleNamespace(evaluate=fixture)), version=probe.EXTERNAL_FORMAT)
        self.assertEqual(len(data["receipts"]), 72)
        self.assertIsNone(data["reduction"])
        self.assertEqual({s["state"] for s in data["steps"]}, {"self_consistent"})
        for step in data["steps"]:
            for cell in step["cells"]:
                ids = cell["visible_rows"]
                self.assertEqual(len(set(ids)), sum(map(len, cell["visible_by_table"].values())))
        probe._verify_custom(data)

    def test_schema_command_rebuilds_a_replayable_archive(self):
        plan, fixture = self.support_fixture()
        with TemporaryDirectory() as tmp, patch("minimize_native.NativeSession") as native:
            dest = Path(tmp) / "support.zip"
            html = Path(tmp) / "audit.html"
            formula = Path(tmp) / "minutes.dax"
            formula.write_text("Net Minutes = " + plan["expression"], encoding="utf8")
            native.return_value.__enter__.return_value.evaluate.side_effect = fixture
            argv = ["probe", "--schema", DEMO / "model.json", "--formula", formula,
                    "--budget", "8", "--out", dest, "--html", html]
            dest.write_bytes(b"old")
            html.write_bytes(b"old")
            with patch.object(sys, "argv", list(map(str, argv))), redirect_stdout(StringIO()):
                probe.main()
            data = probe._read_zip(dest)
            self.assertEqual(data["format"], "dax-schema-probe-v2")
            self.assertEqual(data["plan"]["measure_name"], "Net Minutes")
            self.assertEqual(data["pool_sha256"], input_hash(schema.pool(plan["schema"], plan["seed"])))
            report = Path(tmp) / "replayed.html"
            cmd = [sys.executable, "-B", "lab.py", "probe", "--replay-custom", dest, "--html", report]
            out = subprocess.check_output(cmd, cwd=ROOT, encoding="utf8", env=dict(os.environ, PYTHONUTF8="1"))
            self.assertIn("Completed search probes = 8", out)
            self.assertEqual(html.read_bytes(), report.read_bytes())
            base = Path(tmp) / "auto"
            with patch.object(sys, "argv", list(map(str, argv[:-4]))), redirect_stdout(StringIO()), \
                    patch.object(probe, "fresh_name", return_value=base):
                probe.main()
            self.assertEqual(probe._read_zip(base.with_suffix(".zip")), data)
            self.assertEqual(base.with_suffix(".html").read_bytes(), report.read_bytes())

    def test_reject_modified_projections_or_proof(self):
        for key, value in [("EntityMembers", "fake"), ("DateMembers", 0), ("PairSide", "b"),
                           ("FactRows0", "5"), ("FactRows1", "1,5"), ("ScopeValue", False)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                data = probe._read_zip(SAMPLE)
                receipt = data["receipts"][data["steps"][0]["requests"][0]]
                receipt["result"]["axes"]["dimension"]["matrix"]["rows"][0][key] = value
                probe._verify_custom(data)
        for field in ("pool_sha256", "ranking", "receipts", "reduction"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                data = probe._read_zip(SAMPLE)
                data[field] = {}
                probe._verify_custom(data)

    def test_reject_ambiguous_or_invalid_inputs_before_opening_an_engine(self):
        with TemporaryDirectory() as tmp, patch("minimize_native.NativeSession") as session:
            bad = Path(tmp) / "bad.json"
            good = DEMO / "model.json"
            for options, body in [
                    (["--schema", good, "--task", "03"], ""),
                    (["--schema", good, "--bounded", "1"], ""),
                    (["--schema", bad], '{"schema":{},"schema":{}}'),
                    (["--schema", bad], " " * (32768 + 1)),
                    (["--schema", bad], '{"schema": NaN}'),
                    (["--schema", bad], "[" * 3000 + "]" * 3000)]:
                bad.write_text(body, encoding="utf8")
                argv = ["probe", "--formula", DEMO / "measure.dax", *options]
                with patch.object(sys, "argv", list(map(str, argv))), redirect_stderr(StringIO()), \
                        self.assertRaises(SystemExit) as stopped:
                    probe.main()
                self.assertEqual(stopped.exception.code, 2)
            session.assert_not_called()

    @unittest.skipUnless(os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
                         "requires Windows Power BI Desktop and DAXLAB_TEST_NATIVE=1")
    def test_native_direction_default_axes_and_empty_fact(self):
        from minimize_native import NativeSession
        spec = sample()
        spec["relationships"][0]["direction"] = "bothDirections"
        model = schema.contract(spec)
        pool = schema.pool(spec, 47)
        expressions = {IDLE: "SUM('Support Logs'[Fee])", ADD: "SUM('Support Logs'[Fee])",
                       COUNT: "COUNTROWS('Support Logs') + 0", BOUNDS: "AVERAGE('Support Logs'[Fee])"}
        with NativeSession() as session:
            evaluate = Receipts(session=session)
            for _, case in pool[:8]:
                result = observe(spec, model, expressions[case["axiom"]], case, evaluate)
                self.assertEqual(result["state"], "self_consistent")
            case = pool[0][1]
            case["tables"]["Support Logs"] = []
            result = observe(spec, model, expressions[IDLE], case, evaluate)
            self.assertEqual([cell["actual"] for cell in result["cells"]], [None, None])
            self.assertEqual(result["state"], "self_consistent")
