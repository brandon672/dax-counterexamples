"""Paired budget comparisons from completed first-event traces.

A seed is one replicate of a whole group. Keep the two semantic endpoints
separate from runtime errors. QFC and area condition on reachability in the
full pool. Every curve, including its All endpoint, counts formulas.
"""
from collections import defaultdict
from statistics import fmean, median, quantiles

from context_policy import STRATEGIES


SEEDS = tuple(range(20))
BUDGETS = (1, 2, 3, 5, 8, 12, 20, "All")
GROUPS = ("draft", "reference", "control")
MODES = ("law", "combined")


def _position(event):
    if not isinstance(event, dict) or any(type(event.get(k)) is not int or event[k] <= 0
                                         for k in ("probes", "requests")):
        raise ValueError("Expected positive integer probe and request counts.")
    return event["probes"], event["requests"]


def _validate(row):
    """Check that the first events can belong to one common traversal."""
    end = _position(row)
    law, combined, runtime = (None if row[k] is None else _position(row[k])
                              for k in (*MODES, "runtime"))
    if law and (not combined or combined[0] > law[0]):
        raise ValueError("The combined endpoint must include every law hit.")
    if runtime and any(hit and hit[0] == runtime[0] for hit in (law, combined)):
        raise ValueError("A runtime failure cannot also be a semantic hit.")
    # A probe reads one or two physical states. Equal probe positions must
    # also agree on cumulative cost, even at the last element of the pool.
    a = b = 0
    for x, y in sorted(pos for pos in (law, combined, runtime) if pos) + [end]:
        if not x - a <= y - b <= 2 * (x - a):
            raise ValueError("First events and total costs do not form a feasible prefix.")
        a, b = x, y
    return end, bool(law), bool(combined), bool(runtime)


def _inventory(traces, unit):
    if unit not in ("probes", "requests"):
        raise ValueError("Expected probes or requests.")
    grid = defaultdict(dict)
    signatures = {}
    slots = {(strategy, seed) for strategy in STRATEGIES for seed in SEEDS}
    required = {"group", "task", "label", "strategy", "seed", *MODES, "runtime"}
    for row in traces:
        if not isinstance(row, dict) or not required.issubset(row):
            raise ValueError("Incomplete trace.")
        key = row["group"], row["task"], row["label"]
        if key[0] not in GROUPS or not all(isinstance(s, str) and s.strip() for s in key):
            raise ValueError("Unknown group or invalid formula identity.")
        slot = row["strategy"], row["seed"]
        if type(row["seed"]) is not int or slot not in slots or slot in grid[key]:
            raise ValueError("Unknown or duplicate strategy and seed.")
        signature = _validate(row)
        if signatures.setdefault(key, signature) != signature:
            raise ValueError("Full-pool costs or reachability changed across strategies or seeds.")
        grid[key][slot] = row
    if not grid or any(rows.keys() != slots for rows in grid.values()):
        raise ValueError("Missing formula, strategy or seed traces.")
    return grid


def _timing(hits):
    return {"mean_qfc": fmean(hits) if hits else None,
            "median_qfc": median(hits) if hits else None}


def _point(budget, counts):
    # Inclusive deciles interpolate at positions 0.1*(n-1) and 0.9*(n-1).
    cuts = quantiles(counts, n=10, method="inclusive")
    return {"budget": budget, "mean": fmean(counts), "p10": cuts[0], "p90": cuts[-1]}


def summarize(traces, unit="probes"):
    """Compute one budget curve per group, semantic endpoint and strategy."""
    grid = _inventory(traces, unit)
    reports = []
    for group in GROUPS:
        members = [grid[key] for key in sorted(grid) if key[0] == group]
        if not members:
            continue
        for mode in MODES:
            for strategy in STRATEGIES:
                samples = [[member[strategy, seed] for member in members] for seed in SEEDS]
                hits = [(r[mode][unit], r[unit]) for sample in samples for r in sample if r[mode]]
                curve = [_point(k, [sum(1 for r in sample if r[mode] and
                                        (k == "All" or r[mode][unit] <= k)) for sample in samples])
                         for k in BUDGETS]
                # A first hit at q contributes at every integer budget q..N.
                auc = fmean((n - q + 1) / n for q, n in hits) if hits else None
                reports.append({
                    "group": group, "mode": mode, "strategy": strategy, "unit": unit,
                    "formulas": len(members), "reachable": len(hits) // len(SEEDS),
                    "runtime": sum(r["runtime"] is not None for r in samples[0]),
                    "curve": curve, "auc": auc, **_timing([q for q, _ in hits])})
    return reports


def per_formula(traces, unit="probes"):
    """Report paired k=5 hit rates and first-hit costs for each formula."""
    grid = _inventory(traces, unit)
    reports = []
    for group, task, label in sorted(grid):
        members = grid[group, task, label]
        first = next(iter(members.values()))
        for mode in MODES:
            strategies = {}
            for strategy in STRATEGIES:
                events = [members[strategy, seed][mode] for seed in SEEDS]
                hits = [event[unit] for event in events if event]
                strategies[strategy] = {"rate5": sum(q <= 5 for q in hits) / len(SEEDS), **_timing(hits)}
            reports.append({"group": group, "task": task, "label": label, "mode": mode, "unit": unit,
                            "reachable": first[mode] is not None, "runtime": first["runtime"] is not None,
                            "strategies": strategies})
    return reports
