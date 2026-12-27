"""Regression tests for the exploratory v3.1.0 fixed-order reanalysis."""
import ast
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
import inspect
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if not __package__:
    import _checkout

import context_evidence
import pointwise as pw

STUDY = Path(__file__).resolve().parents[1] / "studies/context-generalization"
sys.path.insert(0, str(STUDY))
try:
    import reassess as audit
    import rescore
finally:
    sys.path.remove(str(STUDY))


class ContractTests(unittest.TestCase):
    def test_checker_is_task_and_oracle_independent(self):
        tree = ast.parse(inspect.getsource(pw))
        self.assertEqual(list(inspect.signature(pw.check).parameters),
                         ["contract", "tables", "selection", "value", "error"])
        imports = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(imports, {"math", "dataclasses"})
        self.assertFalse(any(isinstance(n, ast.Import) for n in ast.walk(tree)))
        forbidden = set(audit.RULES) | {"task", "task_id", "oracle", "StudyReference",
                                        "expected", "label", "visible_rows", "original_exact"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn(node.value, forbidden)
            if isinstance(node, (ast.Name, ast.Attribute)):
                self.assertNotIn(getattr(node, "id", getattr(node, "attr", "")), forbidden)

    def test_counts_and_signed_receipts(self):
        for v in (None, True, False, "7", float("nan"), float("inf")):
            self.assertIn("required_numeric", pw.check(audit.NUMBER, {}, {}, v).violations)
        for v in (-1, 2.01):
            self.assertEqual(pw.check(audit.COUNT, {}, {}, v).violations, ("non_negative_integer",))
            self.assertFalse(pw.check(audit.NUMBER, {}, {}, v).violations)
        for v in (0, 1, 9.0):
            self.assertFalse(pw.check(audit.COUNT, {}, {}, v).violations)

    def test_range_requires_explicit_declaration(self):
        self.assertTrue(all(c.numeric_range is None for c in audit.RULES.values()))
        bounded = pw.Contract(numeric_range=(-2, 1))
        for v in (None, -2, 1):
            self.assertFalse(pw.check(bounded, {}, {}, v).violations)
        for v in (1.1, -5):
            self.assertEqual(pw.check(bounded, {}, {}, v).violations, ("numeric_range",))
            self.assertFalse(pw.check(pw.Contract(), {}, {}, v).checked)
        for limits in ((3, 2), (False, 1), (0, float("inf"))):
            with self.assertRaises(ValueError):
                pw.Contract(numeric_range=limits)
        with self.assertRaises(ValueError):
            pw.Contract(required_numeric=True, blank_on_empty=audit.TRADING.blank_on_empty)

    def test_selected_dates_and_separate_physical_states(self):
        choice = dict(entities=["A"], dates=["day1", "day3"])
        outside = [dict(Entity="A", SaleDate="day2"), dict(Entity="B", SaleDate="day1")]
        for amount in (0, -1):
            sale = dict(Entity="A", SaleDate="day1", Revenue=amount)
            case = dict(left=choice, right=choice, tables={"Sales": outside},
                        right_tables={"Sales": outside + [sale]})
            pair = [dict(actual=0, error=False, visible_rows=[], expected=77)] * 2
            l, r = audit.decisions(audit.TRADING, case, pair)
            self.assertEqual(l.violations, ("blank_on_empty",))
            self.assertFalse(r.checked)
            self.assertFalse(pw.check(audit.TRADING, case["tables"], choice, None).violations)

    def test_history_inactive_dates_and_unreported_members(self):
        choice = dict(entities=["A"], dates=["day2"])
        data = {"Payments": [dict(Entity="A", OrderDate="day1", ReceiptDate="day2")],
                "Orders": [dict(Store="A", Opened="day1", Delivered=None)],
                "Sales": [dict(Store="A", SaleDate="day1", Buyer="X")]}
        for tid, value in (("02", -5), ("07", 0), ("09", 1)):
            self.assertFalse(pw.check(audit.RULES[tid], data, choice, value).violations)
        data["Snapshots"] = [dict(Entity="A", SnapshotDate="day1", Balance=1)]
        self.assertTrue(pw.check(audit.RULES["01"], data, choice, 1).violations)
        data["Sales"] = [dict(Store="A", SaleDate="day2", Revenue=x) for x in (5, -5)]
        self.assertFalse(pw.check(audit.RULES["06"], data, choice, None).checked)

    def test_prior_pairs_and_fixed_windows_use_eligibility_not_sales(self):
        choice = dict(entities=["A"], dates=["now"])
        table = {"Sales": [], "D": [dict(Date="now", PriorDate="then")],
                 "Reports": [dict(Store="A", ReportDate="now", Complete=1),
                             dict(Store="B", ReportDate="then", Complete=1)],
                 "TradingStatus": [dict(Store="A", WindowName="Current", OpenFull=1),
                                   dict(Store="A", WindowName="Prior", OpenFull=0)]}
        def check(tid):
            return pw.check(audit.RULES[tid], table, choice, 0)
        for tid in ("08", "10"):
            self.assertTrue(check(tid).violations)
        table["Reports"][1]["Store"] = "A"
        table["TradingStatus"][1]["OpenFull"] = 1
        for tid in ("08", "10"):
            self.assertFalse(check(tid).checked)
        table["D"][0]["PriorDate"] = None
        self.assertTrue(check("08").violations)

    def test_projection_ignores_labels_reference_and_active_row_ids(self):
        class ObservedOnly(dict):
            def __getitem__(self, key):
                if key not in {"actual", "error"}:
                    raise AssertionError(key)
                return super().__getitem__(key)
            get = __getitem__
        cells = [ObservedOnly(actual=None, error=False, expected=42, label="exact")] * 2
        case = dict(tables={}, left={}, right={})
        checks = audit.decisions(audit.NUMBER, case, cells)
        row = dict(metamorphic="self_consistent", different=[])
        self.assertEqual(audit.alarms(checks, row), {"A", "C"})
        row["different"] = [0]
        self.assertEqual(audit.alarms(checks, row), {"A", "C", "D"})
        row["metamorphic"] = "runtime_error"
        self.assertIsNone(pw.check(audit.NUMBER, {}, {}, None, error=True))
        self.assertEqual(audit.alarms((None, checks[1]), row), {"runtime"})

    def test_candidate_pass_does_not_need_reference_or_cohort_metadata(self):
        case = dict(tables={"Sales": []}, a=dict(entities=["Z"], dates=["d"]),
                    b=dict(entities=["Y"], dates=["d"]),
                    union=dict(entities=["Y", "Z"], dates=["d"]))
        # Only the three candidate outputs and the selections enter this adapter.
        cells = [dict(actual=x, error=False) for x in (None, 0, 1)]
        data = [dict(task="04", rows=[dict(cells=cells)])]
        deny = AssertionError("Calibration leaked into the candidate pass")
        with patch("search_study.calibrate", side_effect=deny), \
                patch("search_study.frozen_status", side_effect=deny), \
                patch("context_native.expected_value", side_effect=deny), \
                patch("context_native._reference", side_effect=deny):
            full, simple = audit.pointwise_pass({"04": [("fixture", case)]}, data)
        self.assertEqual(full, simple)
        self.assertEqual([bool(d.violations) for d in full[0][0]], [False, True, True])


class TraversalTests(unittest.TestCase):
    def test_costs_use_full_probe_even_when_first_side_fails(self):
        cases = [(2, {"A", "C"}), (1, {"B", "C"})]
        snapshot = deepcopy(cases)
        row = rescore.first_hits([1, 0], cases)
        self.assertEqual(row["A"], {"probes": 2, "requests": 3})
        self.assertEqual(row["C"], {"probes": 1, "requests": 1})
        self.assertIsNone(row["D"])
        self.assertEqual(cases, snapshot)
        for order in ([1, 1], [0], [False, 1], [0, 2]):
            with self.assertRaises(ValueError):
                rescore.first_hits(order, cases)

    def test_misses_zero_out_full_area_without_inventing_qfc(self):
        grid = {k: {("adaptive", s): rescore.first_hits([0], [(2, flags)])
                    for s in rescore.SEEDS} for k, flags in [(0, {"A"}), (1, set())]}
        p = rescore.performance(grid, [0, 1], "A", "requests", "adaptive", curve=True)
        self.assertEqual((p["k1"], p["k2"], p["kAll"]), (0, 1, 1))
        self.assertEqual((p["mean"], p["median"], p["area"], p["full_area"]), (2, 2, .5, .25))
        p = rescore.performance(grid, [1], "A", "requests", "adaptive")
        self.assertIsNone(p["mean"])
        self.assertIsNone(p["area"])
        self.assertEqual(p["full_area"], 0)

    def test_corrupt_or_duplicate_schedule_fails_closed(self):
        row = dict(group="draft", task="07", label="x", strategy="adaptive", seed=0,
                   order=[0], law=None, combined=None, runtime=None, probes=1, requests=1)
        cases = {("draft", "07", "x"): [(1, set())]}
        for traces, pattern in (([row], "Incomplete"), ([row, row], "duplicate"),
                                ([dict(row, requests=2)], "Archived requests"),
                                ([dict(row, law={"probes": 1, "requests": 1})], "Archived law")):
            with self.assertRaisesRegex(ValueError, pattern):
                rescore.fixed_grid(traces, cases)


class PostHocReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ExitStack() as stack:
            for target in ("socket.socket.connect", "minimize_native.NativeSession.__enter__",
                           "search_study.online_search", "search_study._orders"):
                stack.enter_context(patch(target, side_effect=AssertionError(target)))
            cls.result = audit.analyze()

    def test_all_exports_rebuild_byte_for_byte(self):
        audit.check_tables(self.result)
        for name, data in audit.artifacts(self.result).items():
            self.assertEqual(data, (STUDY / name).read_bytes(), name)

    def test_six_task_replication_and_eligibility_extension(self):
        rows = self.result["inventory"]
        six = [r for r in rows if r["six"] is not None]
        self.assertEqual(Counter(r["panel"] for r in six),
                         dict(wrong=11, control=6, reference=6, exact=14))
        self.assertTrue(all(r["six"] == r["A"] for r in six))
        self.assertEqual(sum(r["B"] > 0 for r in six if r["panel"] == "control"), 6)
        for data, point in ((six, "six"), (rows, "A")):
            flagged = Counter(r["panel"] for r in data if r[point])
            self.assertEqual(flagged["wrong"], 10)
            self.assertEqual(flagged["control"], int(point == "A"))
        self.assertEqual([r["task"] for r in rows if r["panel"] == "control" and r["A"]], ["10"])
        wrong = [r for r in rows if r["panel"] == "wrong"]
        self.assertEqual([sum(bool(r[k]) for r in wrong) for k in "ABCD"], [10, 8, 11, 11])
        self.assertEqual(sum(bool(r["A"] and r["B"]) for r in wrong), 7)
        self.assertEqual([sum(r[k] for r in wrong) for k in ("A", "B", "both", "C", "D", "D_only")],
                         [295, 118, 75, 338, 528, 190])
        self.assertFalse(any(r["C_only"] or r["runtime"] for r in rows))
        self.assertFalse(any(r["C"] or r["D"] for r in rows if r["panel"] in ("exact", "reference")))

    def test_old_endpoints_match_archived_curves_in_both_units(self):
        with ZipFile(context_evidence.BUNDLE) as z:
            old = json.loads(z.read("derived/budgets.json"))["summary"]
        curves = self.result["curves"]
        self.assertEqual(len(curves), 128)
        for historical in old:
            panel = {"draft": "wrong"}.get(historical["group"], historical["group"])
            mode = {"law": "B", "combined": "D"}[historical["mode"]]
            row = next(x for x in curves if (x["unit"], x["panel"], x["detector"], x["policy"]) ==
                       (historical["unit"], panel, mode, historical["strategy"]))
            for col, source in (("area", "auc"), ("mean", "mean_qfc"), ("median", "median_qfc")):
                self.assertEqual(row[col], historical[source])
            for value in historical["curve"]:
                for suffix, field in (("", "mean"), ("_p10", "p10"), ("_p90", "p90")):
                    self.assertEqual(row[f"k{value['budget']}{suffix}"], value[field])

    def test_leave_out_and_signed_influence(self):
        data = self.result["sensitivity"]
        self.assertEqual(Counter(r["omit"] for r in data),
                         dict(none=8, draft=88, task=80, family=24, setting=40))
        for row in data:
            if row["omit"] != "none":
                continue
            selected = [r for r in self.result["contributions"]
                        if (r["unit"], r["detector"]) == (row["unit"], row["detector"])]
            for policy in ("random", "round_robin", "static_ast"):
                share = sum(r["vs_" + policy] or 0 for r in selected)
                self.assertAlmostEqual(share, row[policy] - row["adaptive"])

        def gap(omit, excluded):
            r = next(r for r in data if (r["detector"], r["unit"], r["omit"], r["excluded"]) ==
                     ("B", "probes", omit, excluded))
            return r["round_robin"] - r["adaptive"]

        self.assertGreater(gap("none", "all"), 0)
        for kind, value in (("draft", "07 Qwen2.5-Coder-7B"), ("task", "07"), ("family", "Qwen2.5-Coder")):
            self.assertLess(gap(kind, value), 0)
        omitted = next(r for r in data if (r["detector"], r["unit"], r["omit"], r["excluded"]) ==
                       ("B", "probes", "draft", "07 Qwen2.5-Coder-7B"))
        self.assertEqual((omitted["n"], omitted["reachable"]), (10, 7))
        self.assertEqual((omitted["adaptive_k12"], omitted["round_robin_k12"]), (7, 7))
        self.assertEqual(round(140 * (omitted["round_robin"] - omitted["adaptive"])), -80)

    def test_union_is_scored_on_identical_orders_with_two_cost_units(self):
        def means(unit):
            return [r["mean"] for r in self.result["curves"]
                    if (r["panel"], r["unit"], r["detector"]) == ("wrong", unit, "C")]

        # Sums over 11 drafts and 20 seeds. The lowest-cost order switches
        # when a physical ledger change is charged for both imports.
        self.assertEqual([round(cost * 220) for cost in means("probes")], [626, 599, 607, 1100])
        self.assertEqual([round(cost * 220) for cost in means("requests")], [745, 735, 670, 1390])
