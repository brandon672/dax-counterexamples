"""Optional integration checks on an installed Windows Power BI Desktop engine."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def execute(request, timeout):
    with tempfile.TemporaryDirectory() as local:
        src, dst = (Path(local) / name for name in ("in.json", "out.json"))
        src.write_text(json.dumps(request), encoding="utf-8")
        subprocess.run([
            shutil.which("powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(ROOT / "engine.ps1"), "-RequestPath", str(src), "-ResultPath", str(dst),
        ], check=True, timeout=timeout)
        return json.loads(dst.read_text(encoding="utf-8"))


@unittest.skipUnless(
    os.name == "nt" and os.environ.get("DAXLAB_TEST_NATIVE") == "1",
    "set DAXLAB_TEST_NATIVE=1 on a Windows machine with Power BI Desktop",
)
class NativeProtocolTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
