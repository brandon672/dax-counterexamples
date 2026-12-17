"""Synthetic complete traversals with known deciles, QFC and discrete areas."""
from copy import deepcopy
import unittest

if not __package__:
    import _checkout

from search_metrics import BUDGETS, SEEDS, STRATEGIES, per_formula, summarize


def cost(q):
    return {"probes": q, "requests": 2 * q}


def traces():
    rows = []
    for strategy in STRATEGIES:
        for seed in SEEDS:
            def row(group, task, n, law=None, combined=None, runtime=None):
                # Deliberately reuse the label to exercise the group and task keys.
                return dict(group=group, label="example", task=task, strategy=strategy, seed=seed,
                            **cost(n), law=law, combined=combined, runtime=runtime)

            q = cost(seed + 1) if strategy == "random" else cost(5)
            rows.append(row("draft", "A", 20, law=q, combined=q))
            rows.append(row("draft", "B", 10, combined=cost(1)))
            rows.append(row("draft", "C", 10, runtime=cost(1)))
            rows.append(row("control", "A", 20, law=cost(20), combined=cost(19)))
            rows.append(row("reference", "A", 20))
    return rows


def select(reports, group="draft", mode="law", strategy="random"):
    return next(r for r in reports if (r["group"], r["mode"], r["strategy"]) == (group, mode, strategy))


class SearchMetricsTests(unittest.TestCase):
    def test_curves_are_over_matched_seed_totals(self):
        data = traces()
        reports = summarize(data)
        self.assertEqual(reports, summarize(list(reversed(data))))
        self.assertEqual(len(reports), 24)
        row = select(reports)
        self.assertEqual((row["formulas"], row["reachable"], row["runtime"]), (3, 1, 1))
        self.assertEqual(tuple(p["budget"] for p in row["curve"]), BUDGETS)
        # Two seeds out of twenty hit by k=2. The inclusive 90th percentile
        # lies at position 17.1, between the final zero and the first one.
        self.assertEqual(row["curve"][1], {"budget": 2, "mean": .1, "p10": 0, "p90": .1})
        self.assertEqual(row["curve"][-1]["mean"], 1)
        self.assertEqual(row["mean_qfc"], 10.5)
        self.assertEqual(row["median_qfc"], 10.5)
        self.assertAlmostEqual(row["auc"], 10.5 / 20)
        self.assertEqual(select(reports, strategy="adaptive")["mean_qfc"], 5)

    def test_combined_and_law_have_separate_reachable_sets(self):
        reports = summarize(traces())
        row = select(reports, mode="combined")
        self.assertEqual(row["curve"][3]["mean"], 1.25)
        self.assertEqual(row["curve"][-1]["mean"], 2)
        self.assertEqual(row["mean_qfc"], 5.75)
        self.assertEqual(row["median_qfc"], 1)
        self.assertAlmostEqual(row["auc"], (.525 + 1) / 2)
        control = select(reports, group="control")
        self.assertEqual(control["auc"], .05)
        exact = select(reports, group="reference")
        self.assertTrue(all(p["mean"] == 0 for p in exact["curve"]))
        for key in ("auc", "mean_qfc", "median_qfc"):
            self.assertIsNone(exact[key])

    def test_physical_cost_uses_prefix_not_average_request_count(self):
        data = traces()
        for r in data:
            if r["group"] == "draft" and r["task"] == "A":
                r["requests"] = 30
                for endpoint in ("law", "combined"):
                    q = r[endpoint]["probes"]
                    r[endpoint]["requests"] = q + min(10, q)
        row = select(summarize(data, unit="requests"))
        self.assertEqual(row["curve"][3]["mean"], .1)
        self.assertEqual(row["curve"][-1]["mean"], 1)
        self.assertAlmostEqual(row["auc"], (31 - row["mean_qfc"]) / 30)
        detail = per_formula(data, unit="requests")
        self.assertEqual(len(detail), 10)
        first = next(r for r in detail if r["group"] == "draft" and r["task"] == "A" and r["mode"] == "law")
        self.assertEqual(first["strategies"]["random"]["rate5"], .1)
        self.assertEqual(first["strategies"]["adaptive"]["rate5"], 0)
        error = next(r for r in detail if r["task"] == "C")
        self.assertTrue(error["runtime"])
        self.assertFalse(error["reachable"])
        self.assertIsNone(error["strategies"]["random"]["mean_qfc"])

    def test_no_mixed_or_incomplete_denominators(self):
        data = traces()
        for bad in ([], data[1:], data + [data[0]], [r for r in data if r["strategy"] != "random"]):
            with self.assertRaises(ValueError):
                summarize(bad)
        with self.assertRaises(ValueError):
            per_formula(data, unit="seconds")
        for change in [dict(seed=True), dict(seed=len(SEEDS)), dict(group="pooled"),
                       dict(strategy="unknown"), dict(label="changed"), dict(law=None),
                       dict(law=None, combined=None), dict(requests=39), dict(runtime=cost(8))]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize([dict(data[0], **change), *data[1:]])

    def test_impossible_trajectories_rejected_before_aggregation(self):
        data = traces()
        for change in [dict(law=cost(0)), dict(combined=None), dict(combined=cost(2)),
                       dict(runtime=cost(1)), dict(law=cost(21)), dict(requests=41),
                       dict(law={"probes": 1, "requests": 1}),
                       dict(law={"probes": 5, "requests": 4}), dict(combined={"probes": 1})]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                invalid = deepcopy(data)
                for r in invalid:
                    if r["group"] == "draft" and r["task"] == "A":
                        r.update(law=cost(1), combined=cost(1))
                        r.update(change)
                per_formula(invalid)
