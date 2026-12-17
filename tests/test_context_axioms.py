"""Soundness and independence checks for the fixed metamorphic contracts."""
import ast
from collections import Counter
from copy import deepcopy
import inspect
import os
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

if not __package__:
    import _checkout

import axiom_study as audit
from axiom_cases import cases
import context_axioms as laws
import context_native
from context_search import classify, evaluate_axiom
from context_scenarios import legacy_pairs
from daxlab import input_hash


def example(tid, name, source="screen"):
    return next(row for row in cases(tid, source) if row["axiom"] == name)


def decision(name, *values, weights=(), tolerance=0):
    return laws.check(laws.Law(name, weights, tolerance), values, [False] * len(values))


class LawTests(unittest.TestCase):
    def test_candidate_layer_is_structurally_isolated(self):
        tree = ast.parse(inspect.getsource(laws))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.assertEqual(node.module, "dataclasses")
            if isinstance(node, ast.Import):
                self.assertEqual([n.name for n in node.names], ["math"])
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn(node.value, {"expected", "reference", "StudyReference", "ReferenceValue"})
        self.assertEqual(list(inspect.signature(laws.check).parameters), ["law", "values", "errors"])
        class Candidate(dict):
            def __getitem__(self, key):
                if key != "actual" and key != "error":
                    raise AssertionError("Calibration output was read")
                return super().__getitem__(key)
        pair = [Candidate(actual=x, error=False) for x in (0, None)]
        self.assertEqual(classify(laws.Law(laws.IDLE), pair, calibrate=False)["state"],
                         "metamorphic_violation")

    def test_explicit_blank_runtime_and_same_wrong_value(self):
        self.assertEqual(decision(laws.IDLE, None, None), "self_consistent")
        self.assertEqual(decision(laws.IDLE, None, 0), "metamorphic_violation")
        for tag in (laws.COUNT, laws.ADD, laws.BOUNDS, laws.PEAK, laws.UPPER):
            for i in range(3):
                values = [0] * 3
                values[i] = None
                self.assertEqual(decision(tag, *values), "metamorphic_violation")
        law = laws.Law(laws.IDLE)
        cells = [dict(actual=None, expected=0, error=False) for _ in range(2)]
        self.assertEqual(classify(law, cells, calibrate=False)["state"], "self_consistent")
        result = classify(law, cells, calibrate=True)
        self.assertEqual((result["state"], result["different"]), ("oracle_only_discrepancy", [0, 1]))
        cells[0]["error"] = True
        self.assertEqual(classify(law, cells, calibrate=True)["state"], "runtime_error")
        cells[1]["expected"] = 1
        with self.assertRaisesRegex(ValueError, "reference"):
            classify(law, cells, calibrate=True)

    def test_algebraic_bounds_and_signed_peaks(self):
        for counts in ((1, 2, 2), (1, 2, 3), (0, 0, 0)):
            self.assertEqual(decision(laws.COUNT, *counts), "self_consistent")
        for counts in ((1, 2, 1), (1, 2, 4), (-1, 2, 1), (0.5, 1, 1)):
            self.assertEqual(decision(laws.COUNT, *counts), "metamorphic_violation")
        self.assertEqual(decision(laws.PEAK, -3, -5, -3), "self_consistent")
        self.assertEqual(decision(laws.PEAK, -3, -5, 0), "metamorphic_violation")
        self.assertEqual(decision(laws.UPPER, 6, 2, 9), "metamorphic_violation")
        self.assertEqual(decision(laws.ADD, -10, 2, -8), "self_consistent")
        self.assertEqual(decision(laws.ADD, -10, 2, 0), "metamorphic_violation")
        for bad in (True, float("nan"), float("inf"), "0"):
            with self.assertRaises(ValueError):
                decision(laws.IDLE, bad, 1)

    def test_tolerance_and_weighted_identity_are_distinct(self):
        self.assertEqual(decision(laws.BOUNDS, -2, 1, 1 + 1e-9, tolerance=1e-8), "self_consistent")
        self.assertEqual(decision(laws.BOUNDS, -2, 1, 1 + 2e-8, tolerance=1e-8), "metamorphic_violation")
        self.assertEqual(decision(laws.BOUNDS, 1, 3, 2), "self_consistent")
        self.assertEqual(decision(laws.WEIGHTED, 1, 3, 2, weights=(1, 3)), "metamorphic_violation")
        self.assertEqual(decision(laws.WEIGHTED, 1, 3, 2.5, weights=(1, 3)), "self_consistent")
        with self.assertRaisesRegex(ValueError, "positive|Positive"):
            decision(laws.WEIGHTED, 1, 3, 2.5, weights=(-1, 3))

    def reject(self, tid, case):
        engine = Mock(side_effect=AssertionError("Invalid contract reached Tabular"))
        with self.assertRaises(ValueError):
            evaluate_axiom(tid, "1", case, engine)
        engine.assert_not_called()

    def test_invalid_partitions_or_support_never_reach_engine(self):
        case = example("03", laws.COUNT)
        case["b"]["entities"] = case["a"]["entities"]
        self.reject("03", case)
        case = example("03", laws.COUNT)
        case["b"]["dates"] = case["b"]["dates"][:1]
        self.reject("03", case)
        case = example("04", laws.BOUNDS)
        case["union"]["dates"] = case["a"]["dates"]
        self.reject("04", case)
        case = example("06", laws.BOUNDS)
        for row in case["tables"]["Sales"]:
            row["Revenue"] = 0
        self.reject("06", case)
        case = example("08", laws.WEIGHTED)
        for report in case["tables"]["Reports"]:
            report["Complete"] = 0
        self.reject("08", case)
        case = example("10", laws.ADD)
        for row in case["tables"]["TradingStatus"]:
            row["OpenFull"] = 0
        self.reject("10", case)
        signed = example("05", laws.UPPER)
        signed["tables"]["Sales"][0]["Revenue"] = -1
        self.reject("05", signed)
        signed["axiom"] = laws.PEAK
        self.reject("05", signed)

    def test_idle_members_must_have_no_records_and_no_boundary_effects(self):
        case = example("08", laws.IDLE)
        case["tables"]["Reports"][0]["Store"] = "Dormant"
        self.reject("08", case)
        case = example("02", laws.IDLE)
        case["tables"]["Payments"][0]["Entity"] = "Dormant"
        self.reject("02", case)
        for tid, before in (("07", True), ("09", False)):
            case = example(tid, laws.IDLE)
            day = "2000-01-01" if before else "2050-01-01"
            case["tables"]["D"].append({"Date": day})
            case["right"] = deepcopy(case["left"])
            case["right"]["dates"].append(day)
            self.reject(tid, case)
        case = example("01", laws.IDLE)
        case["right"] = deepcopy(case["left"])
        case["right"]["dates"].append("2024-02-01")
        self.assertEqual(laws.prepare("01", case).name, laws.IDLE)

    def test_injections_must_preserve_all_non_target_facts(self):
        for tid in ("02", "03", "07", "10"):
            case = example(tid, laws.IRRELEVANT)
            table = "Payments" if tid == "02" else "Sales"
            row = case["right_tables"][table][-1]
            if tid == "02":
                row["ReceiptDate"] = case["left"]["dates"][0]
            elif tid == "03":
                row["Status"] = "Paid"
            elif tid == "07":
                row["SaleDate"] = min(r["Date"] for r in case["tables"]["D"])
            else:
                row["Store"] = case["left"]["entities"][0]
            self.reject(tid, case)
        for tid in ("03", "07"):
            case = example(tid, laws.DUPLICATE)
            case["right_tables"]["Sales"][-1]["CustomerID" if tid == "03" else "Buyer"] = "Unseen"
            self.reject(tid, case)
        case = example("04", laws.SPLIT)
        case["right_tables"]["Sales"][-1]["Revenue"] += 1
        self.reject("04", case)
        case = example("10", laws.IRRELEVANT)
        case["right_tables"]["TradingStatus"][0]["OpenFull"] = 0
        self.reject("10", case)
        case = example("09", laws.CUTOFF)
        case["left"]["dates"] = case["right"]["dates"][:1]
        self.reject("09", case)

    def test_legacy_generation_and_all_contract_guards_are_answer_free(self):
        deny = AssertionError("A business oracle was accessed")
        with patch.object(context_native.study.core_tasks, "oracle", side_effect=deny), \
                patch.object(context_native.study.advanced_tasks, "oracle", side_effect=deny), \
                patch.object(context_native, "_reference", side_effect=deny):
            for tid in ("01", "03", "07"):
                self.assertEqual(len(legacy_pairs(tid, 1729)), 9)
            for tid, tags in laws.CONTRACTS.items():
                for source in audit.SOURCES:
                    guards = [laws.prepare(tid, case).name for case in cases(tid, source)]
                    self.assertEqual(Counter(guards), Counter(tags))


class RecordedLawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit.replay()

    def test_truth_table_and_full_inventory(self):
        results = self.data["results"]
        for tid, laws_for_task in laws.CONTRACTS.items():
            for source in audit.SOURCES:
                with self.subTest(tid=tid, source=source):
                    rows = {r["kind"]: r["checks"] for r in results
                            if r["task"] == tid and r["source"] == source}
                    refs, controls = rows["reference"], rows["control"]
                    for group in (refs, controls):
                        self.assertEqual(Counter(c["axiom"] for c in group), Counter(laws_for_task))
                    self.assertEqual({c["state"] for c in refs}, {"consistent_and_exact"})
                    self.assertEqual(Counter(c["state"] for c in controls),
                                     {"metamorphic_violation": 1, "oracle_only_discrepancy": len(controls) - 1})
                    for c in refs + controls:
                        self.assertEqual(len(c["cells"]), 2 if c["axiom"] in laws.PAIRS else 3)
                        self.assertEqual(len(c["requests"]), 2 if c["axiom"] in {
                            laws.DUPLICATE, laws.SPLIT, laws.IRRELEVANT} else 1)
        self.assertEqual(self.data["engine"]["engine_starts"], 1)
        self.assertEqual(self.data["engine"]["query_batches"], 184)
        self.assertEqual(len(self.data["receipts"]), 172)

    def test_replay_candidate_only_with_both_reference_paths_disabled(self):
        evaluator = audit.Receipts(recorded=self.data["receipts"])
        tasks = {t["id"]: t for t in audit.study.task_list()}
        deny = AssertionError("Uncalibrated mode used a reference")
        with patch.object(context_native, "expected_value", side_effect=deny), \
                patch.object(context_native, "_reference", side_effect=deny):
            for tid in laws.CONTRACTS:
                for case in cases(tid, "screen"):
                    item = evaluate_axiom(tid, tasks[tid]["control"], case, evaluator)
                    self.assertNotIn("different", item)
                    self.assertNotIn("expected", str(item))
                    self.assertNotIn("ReferenceValue", str(evaluator.used))
                    self.assertIn(item["state"], {"self_consistent", "metamorphic_violation"})

    def test_native_reference_values_pass_each_law_directly(self):
        # Use the native reference column itself here, independently of the Python audit.
        for group in self.data["results"]:
            if group["kind"] != "reference":
                continue
            tid = group["task"]
            for result in group["checks"]:
                case = example(tid, result["axiom"], group["source"])
                records = [self.data["receipts"][key]["result"] for key in result["requests"]]
                targets = [row["ReferenceValue"] for r in records
                           for row in r["axes"]["dimension"]["matrix"]["rows"]]
                self.assertEqual(laws.check(laws.prepare(tid, case), targets, [False] * len(targets)),
                                 "self_consistent")

    def test_real_conversion_has_individual_successful_baselines_in_both_modes(self):
        for kind in ("conversion", "conversion_only"):
            row, = (r for r in self.data["results"] if r["kind"] == kind)
            item, = row["checks"]
            self.assertEqual(item["state"], "runtime_error")
            self.assertEqual([c["error"] for c in item["cells"]], [True] * 3)
            request, = item["requests"]
            matrix = self.data["receipts"][request]["result"]["axes"]["dimension"]["matrix"]
            self.assertEqual(matrix["diagnostic"]["failures"], [0, 1, 2])
            self.assertTrue(all(not r["CandidateError"] and r["CandidateValue"] is None
                                for r in matrix["diagnostic"]["rows"]))
            self.assertEqual("ReferenceValue" in matrix["diagnostic"]["rows"][0], kind == "conversion")

    def test_altered_scores_source_values_and_diagnostics_are_rejected(self):
        bad = deepcopy(self.data)
        bad["results"][0]["checks"][0]["state"] = "metamorphic_violation"
        with self.assertRaisesRegex(ValueError, "decisions"):
            audit.verify(bad)
        bad = deepcopy(self.data)
        first = next(iter(bad["receipts"].values()))
        first["result"]["axes"]["dimension"]["matrix"]["rows"][0]["ReferenceValue"] = -999
        with self.assertRaisesRegex(ValueError, "disagree"):
            audit.verify(bad)
        bad = deepcopy(self.data)
        expr = audit._conversion_draft()
        fixture = example("07", laws.COUNT)
        req = context_native.make_request("07", expr, {k: v for k, v in fixture.items() if k != "axiom"})
        matrix = bad["receipts"][input_hash(req)]["result"]["axes"]["dimension"]["matrix"]
        matrix.pop("diagnostic")
        with self.assertRaisesRegex(ValueError, "query failed"):
            evaluate_axiom("07", expr, fixture, audit.Receipts(recorded=bad["receipts"]), calibrate=True)

    def test_offline_cli_does_not_require_a_native_engine(self):
        command = [sys.executable, "-B", str(audit.ROOT / "lab.py"), "probe", "axioms"]
        output = subprocess.check_output(command, env=dict(os.environ, PATH="", PYTHONUTF8="1"), text=True)
        self.assertIn("172 requests, 184 batches", output)
        self.assertIn("07   8/8", output)
