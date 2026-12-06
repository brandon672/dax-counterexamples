"""End-to-end checks against the shipped native reduction archive."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import minimize


class MinimizeReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = minimize.load_cases()
        cls.arms = minimize.load(minimize.BUNDLE)

    def test_public_replay_with_network_and_native_execution_disabled(self):
        output = StringIO()
        with (patch.object(sys, "argv", ["lab.py", "minimize", "replay"]),
              patch.object(sys, "path", list(sys.path)),
              patch.dict(sys.modules, {"minimize_native": None}),
              patch.object(subprocess, "Popen", side_effect=AssertionError("offline replay spawned a process")),
              patch.object(socket, "getaddrinfo", side_effect=AssertionError("offline replay queried DNS")),
              patch.object(socket.socket, "connect", side_effect=AssertionError("offline replay opened a socket")),
              redirect_stdout(output)):
            runpy.run_path(str(minimize.ROOT / "lab.py"), run_name="__main__")
        self.assertEqual(set(self.arms), {"A-ddmin", "B-ddmin", "B-linear", "C-ddmin"})
        for name in self.arms:
            self.assertIn(name, output.getvalue())
        self.assertIn(str(minimize.BUNDLE), output.getvalue())

    def test_native_evidence_and_certificate_counts(self):
        for name, arm in self.arms.items():
            with self.subTest(name=name):
                case = self.cases[arm["case"]]
                trace, native, metrics = arm["trace"], arm["native"], arm["engine_metrics"]
                self.assertEqual(metrics["engine_starts"], 1)
                self.assertEqual(metrics["catalog_sessions"], 1)
                self.assertEqual(metrics["query_batches"], len(native))
                self.assertEqual(metrics["evaluations"], len(native))
                self.assertLess(len(trace["minimal"]), len(trace["initial"]))
                self.assertEqual(len(trace["minimal"]), len(trace["certificate"]))
                expected_native_count = 0
                for index, item in enumerate(trace["evaluations"]):
                    self.assertEqual(item["id"], index)
                    ids = item["remaining"]
                    in_scope = [r for r in case.rows if r[case.id_column] in ids and r[case.day_column] in case.dates]
                    entities = {r[case.entity_column] for r in in_scope}
                    if len(entities) >= 2:
                        expected_native_count += 1
                        request_hash = minimize.input_hash(case.request(ids))
                        self.assertIn(request_hash, native)
                        self.assertEqual(native[request_hash]["input_sha256"], request_hash)
                    else:
                        self.assertEqual(item["verdict"]["reason"], "fewer_than_two_represented_entities")
                        self.assertFalse(item["verdict"]["matches"])
                self.assertEqual(expected_native_count, len(native))
                for row_id, deletion in zip(trace["minimal"], trace["certificate"]):
                    receipt = trace["evaluations"][deletion["evaluation"]]
                    self.assertEqual(deletion["removed"], row_id)
                    self.assertEqual(receipt["remaining"], [i for i in trace["minimal"] if i != row_id])
                    self.assertFalse(receipt["verdict"]["matches"])

    def test_initial_frozen_values_and_historical_balance_exception(self):
        for key in ("A", "C"):
            arm = self.arms[f"{key}-ddmin"]
            cells = arm["initial_strict_verdict"]["cells"]
            original = self.cases[key].provenance["original_cells"]
            entity, day = ("entity", "date") if key == "A" else ("account", "day")
            expected = {(r[entity], r[day]): (r["expected"], r["actual"], r["state"]) for r in original}
            for r in cells:
                self.assertEqual((r["expected"], r["actual"], r["state"]), expected[r["entity"], r["date"]])
        self.assertEqual(self.arms["A-ddmin"]["initial_strict_verdict"]["total"], {"expected": 2, "actual": 0})
        arm = self.arms["C-ddmin"]
        strict = arm["initial_strict_verdict"]
        self.assertFalse(strict["matches"])
        self.assertEqual(strict["reason"], "subtotal_mismatch")
        self.assertEqual(strict["total"], {"expected": 155, "actual": None})
        self.assertEqual({r["expected"] for r in strict["cells"] if r["level"] == "subtotal"}, {94, 61})
        self.assertTrue(all(r["actual"] is None for r in strict["cells"] if r["level"] == "subtotal"))
        self.assertEqual(arm["predicate"], "historical")
        final = next(e for e in arm["trace"]["evaluations"] if e["remaining"] == arm["trace"]["minimal"])
        self.assertTrue(final["verdict"]["matches"])
        self.assertGreater(final["verdict"]["total"]["expected"], 0)
        self.assertIsNone(final["verdict"]["total"]["actual"])

    def test_rehashed_archive_still_rejects_inconsistent_receipts_or_proof(self):
        case = self.cases["A"]
        digest = minimize.input_hash(case.request(case.ids))
        for kind in ("reference", "candidate", "witness_rows", "query_failure", "certificate_verdict"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as folder:
                bad = deepcopy(self.arms["A-ddmin"])
                matrix = bad["native"][digest]["result"]["axes"]["dimension"]["matrix"]
                grand = next(r for r in matrix["rows"] if r["EntityKey"] is None and r["DayKey"] is None)
                if kind == "reference":
                    grand["ReferenceValue"] += 1
                elif kind == "candidate":
                    grand["CandidateValue"] = grand["ReferenceValue"]
                elif kind == "witness_rows":
                    grand["RowIDs"] += ",99999"
                elif kind == "query_failure":
                    matrix["errors"] = [{"batch": 0, "message": "unavailable"}]
                else:
                    i = bad["trace"]["certificate"][0]["evaluation"]
                    bad["trace"]["evaluations"][i]["verdict"]["reason"] = "unsupported explanation"
                path = Path(folder) / "rehashed.zip"
                minimize.save(path, {"A-ddmin": bad})
                rehashed = minimize.load(path)["A-ddmin"]
                with self.assertRaises(ValueError):
                    minimize.verify_arm(case, "ddmin", rehashed)
