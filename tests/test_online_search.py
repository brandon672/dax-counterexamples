"""Causal scheduling, independent post hoc labels and replay of the paired study."""
from collections import Counter
import inspect
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

from axiom_study import Receipts
from context_axioms import IDLE, Law
import context_native
from context_policy import Descriptor, OPERATORS, STRATEGIES
from context_search import online_search, project_observation, search_candidate
from search_metrics import SEEDS
import search_report
import search_study as study


class OnlineTests(unittest.TestCase):
    def test_only_queried_results_can_influence_the_next_action(self):
        self.assertEqual(list(inspect.signature(online_search).parameters),
                         ["strategy", "descriptors", "laws", "observe", "seed", "priors", "budget"])
        items = tuple(Descriptor(op, IDLE, 1, 0, 0) for op in OPERATORS)
        calls = []

        def observe(i):
            calls.append(i)
            return (3, 4), (False, False), ((1,), (1,))

        for name in STRATEGIES:
            calls.clear()
            sequence = online_search(name, items, [Law(IDLE)] * len(items), observe, 9,
                                     dict.fromkeys(OPERATORS, 1), budget=2)
            self.assertFalse(calls)
            index, state = next(sequence)
            self.assertEqual(state, "metamorphic_violation")
            self.assertEqual(calls, [index])
            sequence.close()
            self.assertEqual(calls, [index])

    def test_projection_removes_targets_and_does_not_alias_the_source(self):
        cells = [dict(actual=None, error=False, visible_rows=[1, 2], expected=10, task="secret")]
        sample = project_observation(cells)
        cells[0]["visible_rows"].clear()
        self.assertEqual(sample, ((None,), (False,), ((1, 2),)))

    def test_runtime_is_charged_separately_and_does_not_stop_search(self):
        op = next(iter(OPERATORS))
        items = [Descriptor(op, IDLE, 1, 0, 0)] * 3
        values = iter([((None, 3), (True, False), ((), ())),
                       ((3, 4), (False, False), ((), ()))])
        result = list(online_search("adaptive", items, [Law(IDLE)] * 3, lambda _: next(values),
                                    2, {op: 0.5}, budget=2))
        self.assertEqual([s for _, s in result], ["runtime_error", "metamorphic_violation"])
        with self.assertRaises(ValueError):
            list(online_search("random", items, [Law(IDLE)] * 3, lambda _: None, 0, budget=4))

    def test_differential_labels_never_change_the_candidate_order(self):
        from context_axioms import prepare
        from context_scenarios import scenarios
        pool = scenarios("07", 1729)[:4]
        cells = [dict(actual=2, error=False, visible_rows=[1], expected=2) for _ in range(2)]
        schema = context_native.schema_contract("07")

        def schedules():
            observed = [(prepare("07", case), project_observation(cells)) for _, case in pool]
            return list(study._orders(pool, schema, "COUNTROWS(Sales)", observed))

        before = schedules()
        for cell in cells:
            cell.update(expected=12345, state="oracle_only_discrepancy")
        self.assertEqual(before, schedules())


class RecordedSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pools, cls.records, engine = study.replay()
        with ZipFile(study.BUNDLE) as archive:
            cls.receipts = json.loads(archive.read("search.json"))["receipts"]
        # The simulation and post hoc grading operate on checked observations only.
        deny = AssertionError("Native or reference call during schedule replay")
        with patch.object(context_native, "expected_value", side_effect=deny), \
                patch.object(context_native, "_reference", side_effect=deny), \
                patch("minimize_native.NativeSession.__enter__", side_effect=deny):
            cls.result = study.experiment(pools, cls.records, engine)

    def test_complete_native_manifest_and_reference_isolation(self):
        stats = self.result["engine"]
        self.assertEqual((stats["engine_starts"], stats["catalog_sessions"], stats["evaluations"]),
                         (1, 55, 4512))
        self.assertEqual(Counter(f["group"] for f in self.records),
                         {"draft": 35, "control": 10, "reference": 10})
        self.assertEqual(sum(len(f["rows"]) for f in self.records), 3768)
        self.assertEqual(sum(r["cells"] for r in self.result["inventory"]), 8724)
        for record in self.records:
            gold = record["group"] == "reference"
            for row in record["rows"]:
                for key in row["requests"]:
                    matrix = self.receipts[key]["result"]["axes"]["dimension"]["matrix"]
                    for cell in matrix.get("diagnostic", matrix)["rows"]:
                        self.assertEqual("ReferenceValue" in cell, gold)
                self.assertTrue(all(("expected" in c) == gold for c in row["cells"]))

    def test_full_budget_strategy_equivalence_and_shared_first_choice(self):
        traces = self.result["traces"]
        self.assertEqual(len(traces), 55 * len(SEEDS) * len(STRATEGIES))
        seen = {}
        for r in traces:
            key = r["group"], r["task"], r["label"], r["seed"]
            self.assertEqual(sorted(r["order"]), list(range(r["probes"])))
            if r["strategy"] in ("adaptive", "static_ast"):
                self.assertEqual(seen.setdefault(key, r["order"][0]), r["order"][0])
        for row in self.result["summary"]:
            self.assertEqual(row["curve"][-1]["mean"], row["reachable"])
            if row["group"] == "reference":
                self.assertEqual(row["reachable"], 0)
            if row["group"] == "control":
                self.assertEqual(row["reachable"], 10)

    def test_archived_candidate_only_requests_match_live_stop_and_order(self):
        record = next(r for r in self.records if r["task"] == "07" and "Qwen" in r["label"])
        deny = AssertionError("A reference was requested")
        with patch.object(context_native, "expected_value", side_effect=deny), \
                patch.object(context_native, "_reference", side_effect=deny):
            for strategy in STRATEGIES:
                trace = next(t for t in self.result["traces"] if t["label"] == record["label"]
                             and t["task"] == "07" and t["strategy"] == strategy and t["seed"] == 0)
                evaluate = Receipts(recorded=self.receipts)
                events = list(search_candidate("07", record["expression"], evaluate,
                                               strategy=strategy, seed=0, budget=72, pool_seed=1729))
                q = trace["law"]
                self.assertEqual([r["index"] for r in events], trace["order"][:q["probes"]])
                self.assertEqual(len(evaluate.used), q["requests"])
                self.assertEqual(events[-1]["state"], "metamorphic_violation")
                self.assertFalse(any("expected" in c for r in events for c in r["cells"]))

    def test_checked_in_report_matches_native_replay(self):
        self.assertEqual(search_report.render(self.result), search_report.REPORT.read_text("utf-8"))
