"""Exploratory post-hoc scoring of sealed traversals, without a scheduler."""
from statistics import fmean, median, quantiles

from search_metrics import BUDGETS, SEEDS, STRATEGIES


ENDPOINTS = ("A", "B", "C", "D")
UNITS = ("probes", "requests")
FAMILIES = {
    "GPT-4.1": "GPT-4.1", "GPT-4.1 mini": "GPT-4.1",
    "GPT-5.5 medium": "GPT-5.5", "GPT-5.5 low": "GPT-5.5",
    "Qwen2.5-Coder-7B": "Qwen2.5-Coder",
}


def first_hits(order, cases):
    """Each case is one indivisible probe, including both sides of a physical edit."""
    if any(type(i) is not int for i in order) or sorted(order) != list(range(len(cases))):
        raise ValueError("Expected one full permutation of this formula's pool.")
    hits = dict.fromkeys((*ENDPOINTS, "runtime"))
    spent = 0
    for k, index in enumerate(order, 1):
        cost, alarms = cases[index]
        if cost not in (1, 2):
            raise ValueError("Expected one or two native requests.")
        spent += cost
        for key in alarms:
            if hits[key] is None:
                hits[key] = dict(probes=k, requests=spent)
    return dict(hits, probes=len(cases), requests=spent)


def fixed_grid(traces, outcomes):
    """Historical endpoints are integrity checks only, never inputs to a verdict."""
    grid = {key: {} for key in outcomes}
    slots = {(policy, seed) for policy in STRATEGIES for seed in SEEDS}
    for t in traces:
        key = t["group"], t["task"], t["label"]
        slot = t["strategy"], t["seed"]
        if (key not in grid or slot not in slots or type(t["seed"]) is not int
                or slot in grid[key]):
            raise ValueError("Unrecognized or duplicate traversal.")
        row = first_hits(t["order"], outcomes[key])
        for old, new in (("law", "B"), ("combined", "D"), ("runtime", "runtime"),
                         ("probes", "probes"), ("requests", "requests")):
            if t[old] != row[new]:
                raise ValueError(f"Archived {old} disagrees at {key}, {slot}.")
        grid[key][slot] = row
    if not grid or any(set(rows) != slots for rows in grid.values()):
        raise ValueError("Incomplete formula, policy or seed inventory.")
    return grid


def performance(grid, keys, mode, unit, strategy, *, curve=False):
    """The archived QFC and area are conditional. Full area assigns misses zero."""
    costs = []
    areas = []
    counts = {k: [0] * len(SEEDS) for k in BUDGETS} if curve else {}
    for key in keys:
        for j, seed in enumerate(SEEDS):
            row = grid[key][strategy, seed]
            if row[mode] is None:
                continue
            q = row[mode][unit]
            costs.append(q)
            areas.append((row[unit] - q + 1) / row[unit])
            for k, by_seed in counts.items():
                by_seed[j] += int(k == "All" or q <= k)
    result = dict(n=len(keys), reachable=len(costs) // len(SEEDS),
                  mean=fmean(costs) if costs else None,
                  median=median(costs) if costs else None,
                  area=fmean(areas) if costs else None,
                  full_area=fmean(areas + [0] * (len(keys) * len(SEEDS) - len(areas))) if keys else None)
    for k, by_seed in counts.items():
        cuts = quantiles(by_seed, n=10, method="inclusive")
        result.update({f"k{k}": fmean(by_seed), f"k{k}_p10": cuts[0], f"k{k}_p90": cuts[-1]})
    return result


def exclusions(wrong, drafts):
    """All ten tasks are represented, including omissions that remove no errors."""
    yield "none", "all", wrong
    for k in wrong:
        yield "draft", " ".join(k[1:]), [row for row in wrong if row != k]
    for task in sorted({k[1] for k in drafts}):
        yield "task", task, [k for k in wrong if k[1] != task]
    for family in sorted({FAMILIES[k[2]] for k in drafts}):
        yield "family", family, [k for k in wrong if FAMILIES[k[2]] != family]
    for setting in sorted({k[2] for k in drafts}):
        yield "setting", setting, [k for k in wrong if k[2] != setting]


def by_subset(grid, wrong, drafts, unit, mode):
    for kind, omitted, keys in exclusions(wrong, drafts):
        row = dict(unit=unit, detector=mode, omit=kind, excluded=omitted)
        for policy in STRATEGIES:
            p = performance(grid, keys, mode, unit, policy, curve=True)
            row.update(n=p["n"], reachable=p["reachable"])
            row[policy] = p["mean"]
            row[policy + "_k12"] = p["k12"]
            row[policy + "_full_area"] = p["full_area"]
        yield row


def contributions(grid, wrong, unit, mode):
    """Positive differences favor Adaptive. Unreachable drafts have no QFC term."""
    n = sum(grid[k]["adaptive", SEEDS[0]][mode] is not None for k in wrong)
    for key in wrong:
        row = dict(unit=unit, detector=mode, task=key[1], setting=key[2])
        for policy in STRATEGIES:
            row[policy] = performance(grid, [key], mode, unit, policy)["mean"]
        for baseline in STRATEGIES:
            if baseline != "adaptive":
                row["vs_" + baseline] = (None if row["adaptive"] is None else
                                         (row[baseline] - row["adaptive"]) / n)
        yield row
