"""Tests for the observation boundary and the fixed online decision rule."""
import ast
from dataclasses import FrozenInstanceError
import inspect
from random import Random
import unittest

if not __package__:
    import _checkout

import context_policy as policy
from context_axioms import BOUNDS, COUNT, IDLE, UPPER
from context_native import schema_contract
from context_policy import Descriptor, OPERATORS, STRATEGIES, Scheduler, descriptors, priors
from context_scenarios import scenarios


F1, F2, F3, F4, F5, F6 = OPERATORS


def ring(seed, active):
    ops = list(OPERATORS)
    Random(f"families:{seed}").shuffle(ops)
    return [op for op in ops if op in active]


def item(op, law=IDLE, extreme=0):
    return Descriptor(op, law, 0, 0, extreme)


def consume(policy, n, values, ids):
    order = []
    for _ in range(n):
        order.append(policy.ask())
        policy.tell(values, ids)
    return order


class BoundaryTests(unittest.TestCase):
    def test_observation_signature_and_imports(self):
        self.assertEqual(list(inspect.signature(Scheduler).parameters),
                         ["strategy", "descriptors", "seed", "priors"])
        self.assertEqual(list(inspect.signature(Scheduler.tell).parameters), ["self", "values", "row_ids"])
        self.assertEqual(list(inspect.signature(priors).parameters), ["schema_contract", "expression"])
        tree = ast.parse(inspect.getsource(policy))
        banned = {"task", "task_id", "title", "reference", "studyreference", "expected", "expected_value",
                  "oracle", "control", "receipts", "open", "__import__", "eval", "exec"}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.assertIn(node.module, {"dataclasses", "itertools", "math", "random",
                                            "context_risk", "context_axioms"})
                if node.module == "context_axioms":
                    self.assertEqual({a.name for a in node.names}, {"BOUNDS", "COUNT", "UPPER"})
            self.assertNotIsInstance(node, ast.Import)
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotRegex(node.value, r"(?<!\w)(?:0[1-9]|10)(?!\w)")
                self.assertNotIn(node.value.casefold(), banned)
            if isinstance(node, (ast.Name, ast.arg, ast.Attribute)):
                name = getattr(node, "id", getattr(node, "arg", getattr(node, "attr", "")))
                self.assertNotIn(name.casefold(), banned)

    def test_input_projection_contains_no_ledger_or_answer(self):
        pool = scenarios("07", -42)
        projected = descriptors(pool)
        self.assertIsInstance(projected, tuple)
        for record, (op, case) in zip(projected, pool, strict=True):
            self.assertEqual((record.operator, record.law), (op, case["axiom"]))
            self.assertEqual(set(vars(record)), {"operator", "law", "narrow", "contrast", "extreme"})
            for feature in (record.narrow, record.contrast, record.extreme):
                self.assertTrue(0 <= feature <= 1)
            case["expected"] = 999
        self.assertEqual(projected, descriptors(pool))
        with self.assertRaises(FrozenInstanceError):
            projected[0].law = "other"
        self.assertEqual(set(priors(schema_contract("07"), "1")), set(OPERATORS))
        with self.assertRaises(ValueError):
            priors(dict(schema_contract("07"), task_id="07"), "1")

    def test_single_outstanding_query_and_explicit_error_handling(self):
        run = Scheduler("adaptive", [item(F1), item(F1)], 3, {F1: 1})
        with self.assertRaises(RuntimeError):
            run.skip()
        with self.assertRaises(RuntimeError):
            run.tell((0, 0), ((), ()))
        run.ask()
        with self.assertRaises(RuntimeError):
            run.ask()
        for values in ((True, 0), (float("inf"), 2), (1,), ({"expected": 1}, 1)):
            with self.assertRaises(ValueError):
                run.tell(values, ((), ()))
        run.tell((0, 0), ((), ()))
        run.ask()
        run.skip()
        self.assertEqual(run.t, 2)
        self.assertEqual(run.visits[F1], 2)
        self.assertEqual(run.reward[F1], 1)
        self.assertEqual(run.signals, (0, 0, 0))
        with self.assertRaises(StopIteration):
            run.ask()


class SchedulingTests(unittest.TestCase):
    def test_axis_priors_exclude_cross_axis_and_partition_only_signals(self):
        schema = schema_contract("09")
        for expr, expected in (
            ("MAX('D'[Date])", (0, 1)),
            ("SELECTEDVALUE(E[Entity])", (1, 0)),
            ("VAR cutoff=MAX(D[Date]) RETURN IF(HASONEVALUE(E[Entity]),cutoff)", (1, 1)),
            ("SUMX(VALUES(E[Entity]),1)", (1 / 3, 0)),
            ("MAX(Orders[Opened])", (0, 2 / 3)),
            ("CALCULATE(1, ALL(E))", (0, 0)),
        ):
            with self.subTest(expr=expr):
                scores = priors(schema, expr)
                self.assertEqual((scores[F1], scores[F2]), expected)
        self.assertEqual(priors(schema, "MAX(Orders[Opened])")[F3], 1)
        self.assertEqual(priors(schema, "SUMX(VALUES(E[Entity]),1)")[F3], 1)

    def test_matched_shuffles_and_seeded_family_order(self):
        entries = [item(op) for op in (F1, F3, F5) * 4]
        prior = {F1: 0, F3: 1, F5: 1}
        for seed in range(20):
            order = list(range(len(entries)))
            Random(seed).shuffle(order)
            for strategy in STRATEGIES[:-1]:
                first = Scheduler(strategy, entries, seed, prior)
                second = Scheduler(strategy, entries, seed, prior)
                indexes = consume(first, len(entries), (0, 0), ((), ()))
                self.assertEqual(indexes, consume(second, len(entries), (1, 1), ((9,), (3,))))
                if strategy == "random":
                    self.assertEqual(indexes, order)
                else:
                    expected = (ring(seed, prior) * 4 if strategy == "round_robin"
                                else ring(seed, (F3, F5)) * 4 + [F1] * 4)
                    self.assertEqual([entries[i].operator for i in indexes], expected)
                    for op in prior:
                        self.assertEqual([i for i in indexes if entries[i].operator == op],
                                         [i for i in order if entries[i].operator == op])

    def test_tied_static_and_adaptive_starts_stride_without_blocking(self):
        entries = [item(op) for op in OPERATORS for _ in range(12)]
        top = (F1, F2, F3)
        prior = {op: int(op in top) for op in OPERATORS}
        starts = set()
        for seed in range(20):
            first = ring(seed, top)
            starts.add(first[0])
            static = Scheduler("static_ast", entries, seed, prior)
            adaptive = Scheduler("adaptive", entries, seed, prior)
            order = consume(static, 36, (0, 0), ((), ()))
            self.assertEqual([entries[i].operator for i in order], first * 12)
            # Constant nonzero outputs and unchanged row IDs yield zero reward.
            self.assertEqual(consume(adaptive, 3, (2, 2), ((1,), (1,))), order[:3])
        self.assertEqual(starts, set(top))

    def test_ring_skips_exhausted_families_and_ignores_pool_length(self):
        entries = [item(F2)] + [item(F4)] * 2 + [item(F6)] * 5
        prior = {op: 0.5 for op in (F2, F4, F6)}
        starts = set()
        for seed in range(20):
            expected = [op for turn in range(5) for op in ring(seed, prior)
                        if turn < {F2: 1, F4: 2, F6: 5}[op]]
            starts.add(expected[0])
            for strategy in ("round_robin", "static_ast"):
                policy = Scheduler(strategy, entries, seed, prior)
                indexes = consume(policy, len(entries), (1, 1), ((1,), (1,)))
                self.assertEqual([entries[i].operator for i in indexes], expected)
        self.assertEqual(starts, set(prior))

    def test_ucb_leaves_a_wrong_high_prior_and_exhausts_each_probe_once(self):
        entries = [item(F1)] * 12 + [item(F2)] + [item(F5)] * 3
        prior = {F1: 1, F2: 0, F5: 0}
        for seed in range(20):
            run = Scheduler("adaptive", entries, seed, prior)
            order = consume(run, len(entries), (2, 2), ((1,), (1,)))
            self.assertEqual(order[0], Scheduler("static_ast", entries, seed, prior).ask())
            self.assertEqual(sorted(order), list(range(len(entries))))
            self.assertEqual([entries[i].operator for i in order[:3]], [F1, F1, ring(seed, (F2, F5))[0]])

    def test_candidate_feedback_changes_both_family_and_within_family_choice(self):
        entries = [item(F6), item(F1), item(F3, COUNT)]
        for ids, next_choice in [(((1,), (1,)), 1), (((1,), (1, 2)), 2)]:
            run = Scheduler("adaptive", entries, 8, {F6: 1, F1: 0.5, F3: 0})
            self.assertEqual(run.ask(), 0)
            run.tell((4, 4), ids)
            self.assertEqual(run.ask(), next_choice)
        # Ensure the only tie-breaking difference is the last observed margin.
        entries = [item(F3, COUNT, i / 2) for i in range(3)]
        order = list(range(3))
        Random(5).shuffle(order)
        self.assertLess(order[1], order[2])
        for merged, target in [(6, order[1]), (8, order[2])]:
            run = Scheduler("adaptive", entries, 5, {F3: 0})
            self.assertEqual(run.ask(), order[0])
            run.tell((4, 4, merged), ((1,),) * 3)
            self.assertEqual(run.ask(), target)

    def test_signal_scales_and_degenerate_margins(self):
        self.assertEqual(policy._signals(IDLE, (None, None), ((), ())), (1, 1, 0))
        self.assertEqual(policy._signals(IDLE, (2, 2), ((1, 2), (2, 1))), (0, 0, 0))
        self.assertEqual(policy._signals(IDLE, (5, 5), ((1,), (1, 2))), (0, 1, 0))
        self.assertEqual(policy._signals(COUNT, (2, 2, 3), ((1,), (2,), (1, 2))), (0, 1, 0))
        self.assertEqual(policy._tightness(COUNT, (0, 4, 4)), 1)
        self.assertEqual(policy._tightness(BOUNDS, (-2, 2, 0)), 0)
        self.assertEqual(policy._tightness(BOUNDS, (-2, 2, -1)), 0.5)
        self.assertEqual(policy._tightness(UPPER, (4, 6, 10)), 1)
        self.assertEqual(policy._tightness(UPPER, (0, 0, 0)), 1)
        self.assertEqual(policy._tightness(UPPER, (-2, -3, -10)), 0.5)
