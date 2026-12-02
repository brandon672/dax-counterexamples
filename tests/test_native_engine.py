"""Optional integration checks on an installed Windows Power BI Desktop engine."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

if not __package__:
    import _checkout


ROOT = Path(__file__).resolve().parents[1]


def execute(request, timeout):
    with tempfile.TemporaryDirectory() as local:
        src, dst = (Path(local) / name for name in ("in.json", "out.json"))
        src.write_text(json.dumps(request), encoding="utf-8")
        subprocess.run([
            shutil.which("powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(ROOT / "src" / "engine" / "run.ps1"), "-RequestPath", str(src), "-ResultPath", str(dst),
        ], check=True, timeout=timeout)
        return json.loads(dst.read_text(encoding="utf-8"))


@unittest.skipUnless(
    os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
    "set DAXLAB_TEST_NATIVE=1 on a Windows machine with Power BI Desktop",
)
class NativeProtocolTests(unittest.TestCase):
    def matrix_request(self, expression):
        from matrix_queries import build_request

        ledger = json.loads((ROOT / "examples/ledgers/margin/lock.json").read_text(encoding="utf-8"))
        return build_request(ledger, expression, ["fact"])

    def test_matrix_internal_reference_is_unavailable_to_submitted_formula(self):
        result = execute(self.matrix_request("[Margin]"), timeout=100)
        self.assertTrue(result["definition_error"])
        for view in result["axes"]["fact"].values():
            self.assertEqual(view["errors"], [])
            self.assertEqual(len(view["rows"]), 5)
            self.assertEqual({row["MarginValue"] for row in view["rows"]}, {None, 0, -1})
            self.assertTrue(all(row["CandidateValue"] is None and not row["CandidateError"]
                                for row in view["rows"]))

    def test_matrix_keeps_invalid_cell_types_separate_from_failed_batches(self):
        request = self.matrix_request('IF(ISINSCOPE(Sales[Store]), "not a number", BLANK())')
        request["queries"]["fact"]["scalar"].insert(0, "EVALUATE ROW(]")
        result = execute(request, timeout=100)
        self.assertIsNone(result["definition_error"])
        matrix = result["axes"]["fact"]["matrix"]
        self.assertEqual(matrix["errors"], [])
        self.assertEqual(len(matrix["rows"]), 5)
        for row in matrix["rows"]:
            self.assertEqual(row["CandidateError"], not row["StoreRolled"])
            self.assertIsNone(row["CandidateValue"])
        scalar = result["axes"]["fact"]["scalar"]
        self.assertEqual([err["batch"] for err in scalar["errors"]], [0])
        self.assertEqual(len(scalar["rows"]), 5)
        self.assertTrue(all(row["CandidateValue"] is None and not row["CandidateError"]
                            for row in scalar["rows"]))

    def test_matrix_keeps_an_explicit_runtime_error_local_in_both_views(self):
        expr = 'IF(SELECTEDVALUE(Sales[Store]) = "东店", ERROR("local failure"), 7)'
        result = execute(self.matrix_request(expr), timeout=100)
        self.assertIsNone(result["definition_error"])
        for view in result["axes"]["fact"].values():
            self.assertEqual(view["errors"], [])
            self.assertEqual(len(view["rows"]), 5)
            for row in view["rows"]:
                fails = row["Store"] == "东店"
                self.assertEqual(row["CandidateError"], fails)
                self.assertEqual(row["CandidateValue"], None if fails else 7)

    def test_every_gold_against_independent_reference(self):
        from bench_data import reference, tasks

        suite = tasks()
        formulas = [{"task": t["id"], "id": "gold-" + t["id"], "expression": t["gold"]} for t in suite]
        result = execute({"protocol": 2, "tasks": suite, "formulas": formulas}, timeout=420)
        self.assertEqual(result["errors"], [])
        cells = {(v["case"], v["formula"], v["scope"]): v["value"] for v in result["cells"]}
        checked = 0
        for task in suite:
            for case in task["cases"]:
                for scope in case["scopes"]:
                    key = (case["id"], "gold-" + task["id"], scope["id"])
                    expected = reference(task["id"], case, scope)
                    with self.subTest(key=key):
                        if expected is None:
                            self.assertIsNone(cells[key])
                        else:
                            self.assertAlmostEqual(cells[key], expected, delta=1e-9 * max(1, abs(expected)))
                    checked += 1
        self.assertEqual(len(result["cells"]), checked)

    def test_typed_filters_and_independent_measure_errors(self):
        def field(column, *values):
            return {"table": "T", "column": column, "values": list(values)}

        schema = {"T": {"Id": "int64", "Code": "string", "X": "double", "Day": "dateTime"}}
        rows = [
            {"Id": 1, "Code": None, "X": None, "Day": "2026-03-01"},
            {"Id": 2, "Code": 'a"b', "X": 0, "Day": "2026-03-01"},
            {"Id": 3, "Code": "b", "X": 3.5, "Day": "2026-03-02"},
        ]
        selections = {
            "all": [], "blank": [field("X", None)], "zero": [field("X", 0)],
            "escaped": [field("Code", 'a"b')], "date": [field("Day", "2026-03-02")],
            "intersect": [field("X", 0, 3.5), field("X", 3.5)], "none": [field("Id")],
            "combined": [field("Id", 1, 3), field("Day", "2026-03-01")],
        }
        scopes = [{"id": k, "filters": v} for k, v in selections.items()]
        cases = [{"id": key, "tables": {"T": source}, "scopes": scopes} for key, source in (("full", rows), ("empty", []))]
        expressions = {
            "before": "999", "bad": "NO_SUCH_FUNCTION()", "statement": '1 EVALUATE ROW("x",123)',
            "text": '"C:\\private\\test-user\\example.txt"', "count": "COALESCE(COUNTROWS(T),0)",
            "blank": "BLANK()",
        }
        request = {
            "protocol": 2,
            "tasks": [{"id": "x", "schema": schema, "measure_table": "T", "relationships": [], "cases": cases}],
            "formulas": [{"id": key, "task": "x", "expression": val} for key, val in expressions.items()],
        }
        result = execute(request, timeout=140)
        errors = {(item["case"], item["formula"]): item["message"] for item in result["errors"]}
        self.assertEqual(set(errors), {(case["id"], key) for case in cases for key in ("bad", "statement", "text")})
        self.assertTrue(all("private" not in msg and "test-user" not in msg and "Fixture" not in msg for msg in errors.values()))
        cells = {(item["case"], item["formula"], item["scope"]): item["value"] for item in result["cells"]}
        self.assertEqual(len(cells), len(cases) * 3 * len(scopes))
        expected = {"all": 3, "blank": 1, "zero": 1, "escaped": 1, "date": 1, "intersect": 1, "none": 0, "combined": 1}
        for scope, n in expected.items():
            self.assertEqual(cells["full", "count", scope], n)
            self.assertEqual(cells["empty", "count", scope], 0)
            self.assertIsNone(cells["full", "blank", scope])
            self.assertEqual(cells["full", "before", scope], 999)

    def test_runtime_error_is_local_to_its_scope(self):
        from bench_data import tasks

        task = tasks()[0]
        task["cases"] = task["cases"][:1]
        result = execute({
            "protocol": 2, "tasks": [task],
            "formulas": [
                {"task":"01", "id":"runtime", "expression":
                 """IF(ISFILTERED('Sales'[Store]), ERROR("selected store"), DISTINCTCOUNT('Sales'[CustomerID]))"""},
                {"task":"01", "id":"invalid", "expression":"1 + )"},
                {"task":"01", "id":"valid", "expression":task["gold"]},
            ],
        }, timeout=100)
        values = {(r["formula"],r["scope"]):r["value"] for r in result["cells"]}
        self.assertEqual(values, {
            ("runtime","all"):2, ("valid","all"):2, ("valid","store-A"):2,
            ("valid","store-B"):1, ("valid","store-C"):0,
        })
        runtime_errors = [e for e in result["errors"] if e["formula"]=="runtime"]
        self.assertEqual({e["scope"] for e in runtime_errors}, {"store-A","store-B","store-C"})
        install_errors = [e for e in result["errors"] if e["formula"]=="invalid"]
        self.assertEqual(len(install_errors), 1)
        self.assertNotIn("scope",install_errors[0])


if __name__ == "__main__":
    unittest.main()
