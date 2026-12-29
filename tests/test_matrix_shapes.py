"""Replay the paired native development panel without starting Tabular."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

if not __package__:
    import _checkout

import probe
import probe_report
import probe_schema
import shape_cases
import shape_native

HERE = Path(__file__).resolve().parents[1] / "studies/context-generalization/matrix"
sys.path.insert(0, str(HERE))
try:
    import compare_shapes as study
    import matrix_panel as panel
finally:
    sys.path.pop(0)


class RecordedShapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.rows = study.verify()

    def comparison(self, name, index, edit=None):
        entry = self.data["runs"][name]
        spec = entry["spec"]
        model = probe_schema.contract(spec)
        case = panel.arms(spec, model)["mixed"][index]
        receipt = deepcopy(entry["mixed"][index]["receipt"])
        if edit:
            edit(receipt)
        return study.observe(spec, model, entry["expression"], case, lambda request: receipt)

    def test_equal_cost_disjoint_diagnostics_and_faults(self):
        common = {"lost_total", "missing_transition"}
        for arm in study.ARMS:
            rows = [r for r in self.rows if r["arm"] == arm]
            self.assertEqual(len(rows), 17)
            self.assertTrue(all(r["requests"] == 12 for r in rows))
            self.assertEqual(sum(r["cells"] for r in rows), 432)
            self.assertEqual({r["name"] for r in rows if r["filter_hits"]}, common)
            self.assertEqual({r["name"] for r in rows if r["matrix_hits"]},
                             set(self.data["proofs"]) if arm == "mixed" else set())
            self.assertTrue(all(not r["failed_cells"] for r in rows if r["role"] != "diagnostic"))
            self.assertTrue(all(not r["matrix_hits"] and not r["filter_hits"]
                                for r in rows if r["role"] != "fault"))
        self.assertEqual(set(self.data["proofs"]) | common, {n for n, (r, _) in panel.PANEL.items() if r == "fault"})
        self.assertEqual(self.data["total"]["evaluations"], 500)

    def test_grouping_is_distinct_from_cardinality(self):
        proof = self.data["proofs"]["scope_double"]["trace"]
        a, b = proof["after"]["cells"]
        self.assertEqual(a["members"], b["members"])
        self.assertEqual(a["visible_by_table"], b["visible_by_table"])
        self.assertEqual(a["visible_by_table"], {"Sales": [2]})
        self.assertEqual([a["actual"], b["actual"]], [60, 120])
        self.assertEqual([a["scope"][0], b["scope"][0]], [False, True])
        self.assertEqual([a["one"][0], b["one"][0]], [True, True])
        self.assertEqual(len(proof["trace"]["certificate"]), 4)
        self.assertEqual(study.report(self.data), (HERE / "scope-double.html").read_bytes())

    def test_all_native_levels_and_unobservable_total_error(self):
        shapes = [self.comparison("revenue", i) for i in range(4, 12)]
        self.assertTrue(all(s["state"] == "self_consistent" for s in shapes))
        cells = [s["cells"][1] for s in shapes]
        self.assertEqual([c["actual"] for c in cells], [100, 81, 40, 100, 81, 230, 200, 100])
        self.assertEqual([c["scope"] for c in cells], [[True, False], [False, True], [True, True],
                         [True, False], [False, True], [False, False], [False, False, True], [True, False, True]])
        self.assertEqual([c["rolled"] for c in cells[3:7]],
                         [[False, True], [True, False], [True, True], [True, False, False]])
        self.assertEqual(self.comparison("lost_total", 9)["state"], "self_consistent")
        self.assertEqual(self.comparison("lost_total", 2)["state"], "metamorphic_violation")

    def test_selected_population_and_intentional_opt_out(self):
        left, right = self.comparison("selected_leak", 4)["cells"]
        self.assertNotEqual(left["selection"], right["selection"])
        self.assertEqual(left["members"], right["members"])
        self.assertEqual([left["actual"], right["actual"]], [100, 230])
        for name in ("share", "level"):
            steps = [self.comparison(name, i) for i in range(4, 12)]
            self.assertTrue(all(s["state"] == "inapplicable" for s in steps))
            self.assertNotEqual(*[c["actual"] for c in steps[0]["cells"]])

    def test_no_coercion_of_error_or_nonnumeric_into_blank(self):
        for name in ("throws", "text"):
            step = self.comparison(name, 4)
            self.assertEqual(step["state"], "runtime_error")
            self.assertEqual([c["error"] for c in step["cells"]], [False, True])
        blank = self.comparison("blank", 4)
        self.assertEqual(blank["state"], "self_consistent")
        self.assertTrue(all(c["actual"] is None and not c["error"] for c in blank["cells"]))
        self.assertEqual(self.data["proofs"]["joint_blank"]["trace"]["signature"]["kind"], "blank_right")

    def test_corrupt_native_scope_keys_and_digest_fail_closed(self):
        for col, value in (("Scope0", False), ("Rolled0", True), ("One0", False),
                           ("EntityMembers", "B"), ("FactRows0", "2")):
            def edit(r):
                r["result"]["axes"]["dimension"]["matrix"]["rows"][1][col] = value
            with self.subTest(column=col), self.assertRaises(ValueError):
                self.comparison("revenue", 4, edit)
        with self.assertRaisesRegex(ValueError, "digest"):
            self.comparison("revenue", 4, lambda r: r.update(input_sha256="invalid"))

    def test_standalone_cli_proof_keeps_rolled_date(self):
        path = HERE / "subtotal.zip"
        self.assertEqual(sha256(path.read_bytes()).hexdigest(),
                         "0fde576fc2896703a0ab45b01bc388da4b04cbc8440fbcdd5f0e610ee26b507a")
        run = probe.replay_custom(path)
        self.assertEqual(run["plan"]["schema"], json.loads((HERE / "subtotal.json").read_text()))
        self.assertEqual(run["plan"]["expression"], (HERE / "subtotal.dax").read_text().split("=", 1)[1].strip())
        reduced = run["reduction"]
        self.assertEqual(reduced["after"]["axiom"], "subtotal_consistency")
        self.assertEqual([c["actual"] for c in reduced["after"]["cells"]], [60, 0])
        self.assertEqual(reduced["after"]["cells"][1]["rolled"], [False, True])
        self.assertEqual(len(reduced["trace"]["certificate"]), 5)
        run["steps"][0]["groups"][1]["rolled"] = False
        with self.assertRaises(ValueError):
            probe._verify_custom(run)


@unittest.skipUnless(os.environ.get("DAXLAB_TEST_NATIVE") == "1", "Local Power BI integration")
class LiveMatrix(unittest.TestCase):
    def test_two_fact_tables_and_three_level_hierarchy(self):
        from minimize_native import NativeSession

        spec = panel.model()
        spec["schema"]["Store"]["Country"] = "string"
        spec["hierarchy"].insert(0, ["Store", "Country"])
        spec["schema"]["Credits"] = dict(spec["schema"]["Sales"])
        spec["keys"]["Credits"] = "ID"
        spec["relationships"] += [dict(r, fromTable="Credits") for r in spec["relationships"]]
        tables = panel.ledger()
        tables["Credits"] = [dict(tables["Sales"][0], Amount=5)]
        for row in tables["Store"]:
            row["Country"] = "Home"
        model = probe_schema.contract(spec)
        expr = "SUM(Sales[Amount]) - SUM(Credits[Amount])"
        with NativeSession() as session:
            for layout, total in zip(shape_cases.patterns(spec, model)[-3:], [225, 195, 95], strict=True):
                case = shape_cases.build(spec, model, tables, panel.OUTER, layout)
                row = shape_native.observe(spec, model, expr, case, session.evaluate)
                self.assertEqual(row["state"], "self_consistent")
                self.assertEqual([c["actual"] for c in row["cells"]], [total, total])
                self.assertEqual(row["cells"][1]["visible_by_table"]["Credits"], [1])

    def test_live_studio_export_and_cli_replay(self):
        spec = panel.model()
        spec["domains"] = {"Sales": {"Amount": [40, 60]}}
        for expr, expected in ((panel.BASE, "no_violation"), (panel.DOUBLE, "violation")):
            with self.subTest(expr=expr), TemporaryDirectory() as scratch:
                dest = Path(scratch) / "run"
                plan = probe.probe_plan(schema=spec, expression="Revenue = " + expr, budget=16)
                self.assertEqual(probe.execute_plan(plan, dest)["status"], expected)
                run = probe.replay_custom(dest / "evidence.zip")
                self.assertEqual(run["shape_version"], "matrix-v1")
                self.assertEqual((dest / "report.html").read_bytes(), probe_report.render(run).encode())
                if expr == panel.BASE:
                    self.assertEqual(sum("groups" in s for s in run["steps"]), 8)
                    self.assertEqual({s["axiom"] for s in run["steps"] if "groups" in s}, set(shape_cases.LAWS))
                else:
                    self.assertTrue(run["reduction"]["trace"]["one_minimal"])
                    self.assertIn("ISINSCOPE", probe_report.render(run))


if __name__ == "__main__":
    unittest.main()
