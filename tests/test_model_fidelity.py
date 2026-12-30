"""A structural support decision, a native cell and an applicable test are separate claims."""
from copy import deepcopy
from io import StringIO
from contextlib import redirect_stdout, redirect_stderr
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout
    from test_pbi_import import pbit
else:
    from .test_pbi_import import pbit

import probe
import model_audit
import model_fidelity
import probe_schema
from lab_paths import ROOT

HERE = ROOT / "studies/context-generalization/fidelity"
sys.path.insert(0, str(HERE))
try:
    import verify_models as study
finally:
    sys.path.pop(0)


def fixture():
    return json.loads(study.DEV.read_bytes())["model"]


def load(doc):
    return model_fidelity.import_model(json.dumps(doc).encode(), "fixture.bim")


def node(data, name):
    return next(x for x in data["measures"] if x["name"] == name)


def cli(args):
    with patch.object(sys, "argv", ["probe", *args]):
        probe.main()


class ModelFidelity(unittest.TestCase):
    def test_template_and_bim_identical_minimal_closure(self):
        doc = fixture()
        data = load(doc)
        self.assertEqual(data, model_fidelity.import_model(pbit({"model": doc}), "report.pbit"))
        self.assertEqual(data["fidelity"]["total"], 8)
        self.assertIsNone(data["fidelity"]["executed"])
        target = node(data, "Nested Collections")
        spec = target["schema"]
        self.assertEqual([m["name"] for m in spec["measures"]], ["Booked", "Received"])
        self.assertEqual(target["direct"], ["Received"])
        self.assertEqual(set(spec["schema"]), {"Sales", "Calendar", "Store"})
        self.assertNotIn("Note", spec["schema"]["Sales"])
        self.assertEqual(spec["schema"]["Sales"]["Amount"], "decimal")
        self.assertEqual([r["fromColumn"] for r in spec["relationships"] if not r["active"]], ["PaymentDay"])
        self.assertNotIn("PaymentDay", node(data, "Volume")["schema"]["schema"]["Sales"])
        net = node(data, "Collections after Refunds")["schema"]
        self.assertEqual(net["measures"][-1]["table"], "Credits")
        self.assertEqual(set(net["keys"]), {"Sales", "Credits"})
        self.assertNotIn("Volume", [m["name"] for m in net["measures"]])

    def test_missing_dependency_and_cycle_do_not_poison_independent_targets(self):
        doc = fixture()
        measures = doc["tables"][2]["measures"]
        measures.extend([dict(name="Missing", expression="[Lost]"), dict(name="A", expression="[B]"),
                         dict(name="B", expression="[A]"), dict(name="Broken", expression="[Missing]"),
                         dict(name="Empty", expression=[])])
        result = load(doc)
        self.assertEqual(result["fidelity"]["reconstructable"], 8)
        self.assertEqual(result["fidelity"]["extracted"], 12)
        self.assertEqual(result["fidelity"]["unsupported"]["cycle"], 2)
        self.assertIsNone(node(result, "Broken")["schema"])
        self.assertTrue(node(result, "Broken")["issues"][0].startswith("missing_reference:"))

    def test_explicit_unsupported_models_and_sensitive_metadata(self):
        for reason in ("role_filters", "calculation_group", "calculated_table", "complex_relationship"):
            doc = fixture()
            if reason == "role_filters":
                doc["roles"] = [dict(tablePermissions=[dict(filterExpression="private-expression")])]
            elif reason == "calculation_group":
                doc["tables"].append(dict(name="Time calc", calculationGroup={}))
            elif reason == "calculated_table":
                doc["tables"][2]["partitions"] = [dict(source=dict(type="calculated", expression="private-expression"))]
            else:
                doc["relationships"][0]["fromCardinality"] = "one"
            doc["dataSources"] = [dict(connectionString="private-source")]
            doc["tables"][1]["partitions"] = [dict(source=dict(type="m", expression="private-query"))]
            catalog = model_audit.catalog(json.dumps(doc).encode(), "store.bim")
            data = load(doc)
            self.assertEqual(model_audit.reconstruct(catalog), data)
            self.assertNotIn("private-", json.dumps([catalog, data]))
            with self.subTest(reason=reason):
                self.assertIsNone(node(data, "Booked")["schema"])
                self.assertIn(reason, data["fidelity"]["unsupported"])

    def test_measure_properties_and_fixed_point_input_bounds(self):
        spec = node(load(fixture()), "By Shop")["schema"]
        base = spec["measures"][0]
        for items in ([dict(base, table="Absent")], [dict(base, name="Candidate")],
                      [base, dict(base, name="BOOKED")], [dict(base, expression=" ")],
                      [dict(base, partitions=[])], [dict(base, name="Amount")], {}):
            with self.assertRaises(ValueError):
                probe_schema.contract(dict(spec, measures=items))
        with self.assertRaises(ValueError):
            probe_schema.contract(dict(spec, domains={"Sales": {"Amount": [1.00001]}}))
        probe_schema.contract(dict(spec, domains={"Sales": {"Amount": [1.1234, -0.25]}}))

    def test_cli_target_specific_exports_and_inventory(self):
        with TemporaryDirectory() as folder:
            schema, dax, graph = (Path(folder) / f for f in ("model.json", "test.dax", "graph.json"))
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
                cli(["--from-model", str(study.DEV), "--extract-measure", "collected by shop",
                            "--init-schema", str(schema), "--measure-out", str(dax), "--model-report", str(graph)])
            self.assertIn("inactive", err.getvalue())
            self.assertIn("dependencies  Booked, Received", err.getvalue())
            self.assertEqual(len(json.loads(schema.read_bytes())["measures"]), 2)
            self.assertEqual(json.loads(graph.read_bytes())["fidelity"]["parsed"], 8)
            self.assertIn("Sales[Received]", dax.read_text(encoding="utf-8"))

    def test_failing_target_is_not_exported_as_working_schema(self):
        doc = fixture()
        doc["tables"][2]["measures"][0]["expression"] = "[Unknown]"
        with TemporaryDirectory() as folder:
            model, out = Path(folder) / "broken.bim", Path(folder) / "star.json"
            model.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()) as err:
                cli(["--from-model", str(model), "--extract-measure", "Received", "--init-schema", str(out)])
            self.assertIn("missing_reference", err.getvalue())
            self.assertFalse(out.exists())


class ReplayFidelity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("minimize_native.NativeSession.__enter__", side_effect=AssertionError("Must be offline")):
            cls.reports, cls.retail = study.verify()

    def test_public_funnel_and_declared_rules_only(self):
        self.assertEqual(study.inventory(self.reports), (HERE / "inventory.csv").read_bytes())
        total = lambda key: sum(r["fidelity"][key] for r in self.reports.values())
        self.assertEqual([total(k) for k in ("total", "extracted", "parsed", "reconstructable",
                                             "executed", "eligible", "tested")], [98, 98, 98, 28, 28, 19, 19])
        items = [m for r in self.reports.values() for m in r["measures"]]
        self.assertEqual(sum(m.get("all_blank", False) for m in items), 6)
        self.assertEqual(sum(m["executed"] and bool(m["dependencies"]) for m in items), 9)
        for m in items:
            if m["tested"]:
                self.assertGreater(m["distinct_outputs"], 1)
                self.assertEqual(m["status"], "self_consistent")
            elif m["executed"]:
                self.assertTrue(all(s["state"] == "inapplicable" for s in m["observations"]))

    def test_all_cells_and_negative_inlining_control(self):
        rows = self.retail["rows"]
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum(len(v["values"]) for v in rows.values()), 128)
        self.assertEqual(rows["By Shop"]["values"][:2], [70, 70])
        self.assertEqual(rows["Nested Collections"]["values"][:4], [80, 80, 20, 20])
        self.assertEqual(rows["Collections after Refunds"]["values"][:4], [75, 75, 12, 12])
        self.assertEqual([x["actual"] for x in self.retail["inline_control"][0]["cells"]], [140, 210])
        sample = rows["Booked"]
        bad = deepcopy(sample["reduced"])
        bad[0]["cells"][0]["members"]["entities"] = []
        with self.assertRaises(ValueError):
            study.compare(sample["complete"], bad)

    def test_tampered_graph_or_native_receipts_cannot_replay(self):
        archive = probe._read_zip(HERE / "AdventureWorks.bim.zip")
        for mode in ("rule", "source", "summary", "missing"):
            case = deepcopy(archive)
            if mode == "rule":
                case["rules"].pop("Internet Total Sales")
            elif mode == "source":
                t = next(t for t in case["catalog"]["tables"] if t["name"] == "Internet Sales")
                next(m for m in t["measures"] if m["name"] == "Internet Total Sales")["expression"] = "0"
            elif mode == "summary":
                case["report"]["fidelity"]["tested"] += 1
            else:
                case["receipts"].popitem()
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                model_audit.replay(case)

    def test_model_census_is_opt_in(self):
        spec = model_audit.reconstruct(probe._read_zip(HERE / "AdvWorks1465.pbit.zip")["catalog"])
        with self.assertRaises(ValueError):
            model_audit.check_rules(spec, {"Typo": "grouping_invariance"})
        with self.assertRaises(ValueError):
            model_audit.check_rules(spec, {"Sales Amount": "additive_partition"})


if __name__ == "__main__":
    unittest.main()
