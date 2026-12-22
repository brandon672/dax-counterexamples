"""The pool is an input contract. Native calibration is a separate audit."""
from collections import Counter
from copy import deepcopy
import inspect
import json
import random
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

import context_native as native
from context_axioms import POOL_CONTRACTS, check, prepare
from context_risk import AXIS_FAMILIES
from context_scenarios import OPERATORS, scenario_hash, scenarios
from daxlab import input_hash
import pool_study


class ScenarioPoolTests(unittest.TestCase):
    def test_generation_is_answer_blind_and_local_to_seed(self):
        self.assertEqual(list(inspect.signature(scenarios).parameters), ["task_id", "seed"])
        def shapes(pool):
            return {scenario_hash(c, structural=True) for _, c in pool}

        state = random.getstate()
        deny = AssertionError("Generation attempted to read an answer or formula.")
        with patch.object(native, "expected_value", side_effect=deny), \
                patch.object(native, "_reference", side_effect=deny), \
                patch.object(native.study, "task_list", side_effect=deny), \
                patch("context_risk.prioritize", side_effect=deny):
            for tid in POOL_CONTRACTS:
                first = scenarios(tid, 1729)
                self.assertEqual(first, scenarios(tid, 1729))
                self.assertNotEqual(shapes(first), shapes(scenarios(tid, 18)))
        self.assertEqual(state, random.getstate())

    def test_schema_laws_size_and_uniqueness_across_seeds(self):
        self.assertEqual(set().union(*OPERATORS.values()), set(AXIS_FAMILIES))
        for seed in (-37, 0, 1, 1729, 2**80):
            for tid in POOL_CONTRACTS:
                with self.subTest(tid=tid, seed=seed):
                    pool = scenarios(tid, seed)
                    enabled = set(range(1, 7))
                    if tid in ("01", "09"):
                        enabled.remove(4)
                    if tid == "10":
                        enabled.remove(1)
                    self.assertEqual(Counter(op for op, _ in pool),
                                     {tuple(OPERATORS)[i-1]: 12 for i in enabled})
                    for structural in (True, False):
                        self.assertEqual(len(pool), len({scenario_hash(case, structural=structural)
                                                         for _, case in pool}))
                    for operator, case in pool:
                        native.validate_case(tid, case)
                        if operator[:2] in {"F1", "F2"}:
                            fixed = "dates" if operator.startswith("F1") else "entities"
                            self.assertEqual(case["left"][fixed], case["right"][fixed])
                        if operator.startswith("F4"):
                            self.assertLess(max(case["a"]["dates"]), min(case["b"]["dates"]))
                        # Only after generation, exercise the independent Python oracle.
                        values = [native.expected_value(tid, view, side) for view in native.axiom_views(tid, case)
                                  for side in view if side != "tables"]
                        self.assertEqual(check(prepare(tid, case), values, [False] * len(values)),
                                         "self_consistent")

    def test_normalization_removes_cosmetic_changes_and_keeps_buyer_overlap(self):
        base = next(c for f, c in scenarios("07", 1729) if f.startswith("F3"))
        changed = deepcopy(base)
        changed["a"], changed["b"] = changed["b"], changed["a"]
        changed["union"]["entities"].reverse()
        for rows in changed["tables"].values():
            rows.reverse()
        changed["axiom"] = "a renamed label"
        self.assertEqual(scenario_hash(base), scenario_hash(changed))
        for row in changed["tables"]["Sales"]:
            row["Buyer"] = "renamed-" + row["Buyer"]
        self.assertNotEqual(scenario_hash(base), scenario_hash(changed))
        self.assertEqual(scenario_hash(base, structural=True), scenario_hash(changed, structural=True))
        changed["tables"]["Sales"][0]["Buyer"] = "new"
        self.assertNotEqual(scenario_hash(base, structural=True), scenario_hash(changed, structural=True))
        zero = scenarios("06", 1729)[0][1]
        amount = deepcopy(zero)
        amount["tables"]["Sales"][1]["Revenue"] += 100
        self.assertEqual(scenario_hash(zero, structural=True), scenario_hash(amount, structural=True))
        amount["tables"]["Sales"][1]["Revenue"] = 0
        self.assertNotEqual(scenario_hash(zero, structural=True), scenario_hash(amount, structural=True))

    def test_independent_cases_and_both_physical_states_validated(self):
        pool = scenarios("02", 1729)
        others = input_hash(pool[1:])
        pool[0][1]["tables"]["Payments"].clear()
        self.assertEqual(others, input_hash(pool[1:]))
        case = next(c for f, c in pool if f.startswith("F6"))
        case["right_tables"]["Payments"][-1]["ReceiptDate"] = "1999-02-01"
        with self.assertRaisesRegex(ValueError, "foreign key"):
            native.validate_case("02", case)
        for task, seed in [("99", 10), ("01", True), ("02", "5")]:
            with self.assertRaises(ValueError):
                scenarios(task, seed)

    def test_nontrivial_boundary_and_relation_examples(self):
        def boundaries(tid):
            return [native.expected_value(tid, c, "left") for name, c in scenarios(tid, 1729)
                    if name.startswith("F5")]
        for tid in ("01", "04", "05", "06", "10"):
            self.assertIn(None, boundaries(tid))
            self.assertIn(0, boundaries(tid))
        self.assertEqual(set(boundaries("03")), {0})
        for name, case in scenarios("02", 1729):
            if name.startswith("F6"):
                days = case["left"]["dates"]
                extra = case["right_tables"]["Payments"][-1]
                self.assertIn(extra["OrderDate"], days)
                self.assertNotIn(extra["ReceiptDate"], days)
                self.assertTrue(any(r["OrderDate"] not in days and r["ReceiptDate"] in days
                                    for r in case["tables"]["Payments"]))


class RecordedPoolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = pool_study.replay()

    def test_delta_reconstructs_full_original_calibration_including_timestamps(self):
        import context_evidence
        with ZipFile(pool_study.BUNDLE) as z:
            delta = json.loads(z.read("pool.json"))
        with ZipFile(context_evidence.BUNDLE) as z:
            search = json.loads(z.read("native/search.json"))["receipts"]
        self.assertEqual(input_hash(self.data), "80f5b15e180818627aa29b784593185c67b19eac4344ba8d1f5574c33c9fc096")
        self.assertEqual(delta, pool_study._delta(self.data, search))
        self.assertEqual((len(delta["receipts"]), len(delta["search_clocks"])), (900, 816))
        self.assertTrue(delta["receipts"].keys().isdisjoint(search))
        self.assertNotIn("results", delta)
        key = next(iter(delta["search_clocks"]))
        del search[key]
        with self.assertRaisesRegex(ValueError, "shared pool receipt"):
            pool_study._restore(delta, search)

    def test_same_input_different_result_keeps_the_independent_recording(self):
        sample = {"seed": 1, "engine": {}, "receipts": {"x": {"recorded_utc": "t", "result": 0}}}
        unchanged = {"x": {"recorded_utc": "later", "result": 0}}
        changed = {"x": {"recorded_utc": "later", "result": False}}
        self.assertEqual(pool_study._delta(sample, unchanged)["search_clocks"], {"x": "t"})
        self.assertEqual(pool_study._delta(sample, changed)["receipts"], sample["receipts"])

    def test_reference_and_control_inventory(self):
        data = self.data
        self.assertEqual(data["seed"], 1729)
        self.assertEqual(data["engine"]["engine_starts"], 1)
        self.assertEqual(len(data["receipts"]), 1716)
        rows = [entry for group in data["results"].values() for entry in group]
        self.assertEqual(Counter(len(e["reference"]["cells"]) for e in rows), {2: 468, 3: 216})
        self.assertEqual({e["reference"]["state"] for e in rows}, {"consistent_and_exact"})
        self.assertEqual(Counter(e["control"]["state"] for e in rows),
                         {"metamorphic_violation": 123, "oracle_only_discrepancy": 257,
                          "consistent_and_exact": 304})
        for group in data["results"].values():
            self.assertIn("metamorphic_violation", {e["control"]["state"] for e in group})

    def test_original_draft_blank_and_period_start_are_distinct_from_daily_sum(self):
        rows = self.data["results"]["07"]
        self.assertEqual(Counter(e["qwen"]["state"] for e in rows),
                         {"metamorphic_violation": 3, "oracle_only_discrepancy": 21,
                          "consistent_and_exact": 48})

        def observation(index, kind):
            return [(c["expected"], c["actual"]) for c in rows[index][kind]["cells"]]

        # The three contexts at index 10 are A, empty C and their union.
        self.assertEqual(observation(10, "qwen"), [(1, 1), (0, None), (1, 1)])
        self.assertEqual(rows[10]["qwen"]["state"], "metamorphic_violation")
        # Extending the window includes C's first sale to a new buyer.
        self.assertEqual(observation(11, "qwen"), [(1, 1), (0, 1), (1, 1)])
        self.assertEqual(rows[11]["qwen"]["state"], "oracle_only_discrepancy")
        self.assertEqual(observation(12, "control"), [(1, 1), (1, 1), (1, 2)])
        self.assertEqual(rows[12]["qwen"]["different"], [])
        self.assertEqual(observation(16, "qwen"), [(0, None), (0, None)])
        self.assertEqual(rows[16]["qwen"]["state"], "oracle_only_discrepancy")
        self.assertEqual(rows[20]["control"]["state"], "metamorphic_violation")

    def test_missing_receipt_or_changed_native_reference_stops_replay(self):
        key = self.data["results"]["01"][0]["reference"]["requests"][0]
        receipts = self.data["receipts"].copy()
        original = receipts.pop(key)
        altered = dict(self.data, receipts=receipts)
        with self.assertRaisesRegex(ValueError, "Missing observation"):
            pool_study.verify(altered)
        receipts[key] = deepcopy(original)
        matrix = receipts[key]["result"]["axes"]["dimension"]["matrix"]
        matrix["rows"][0]["ReferenceValue"] += 1
        with self.assertRaisesRegex(ValueError, "references disagree"):
            pool_study.verify(altered)
