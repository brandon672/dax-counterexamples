"""Drive live and recorded probes through one decision loop.

The original paired study also replays its own catalog and deletion rules here.
New pairs and partitions share the reducer in context_reduce."""
from collections import defaultdict
from math import comb

from context_axioms import Law, check, equal, prepare
from context_native import axiom_views, make_request, read_contexts, read_pair, schema_contract
from context_policy import Scheduler, descriptors, priors as structural_priors
from context_risk import DATE, EMPTY, ENTITY, GRAIN, IDLE, WINDOW, prioritize
from context_scenarios import legacy_pairs, scenarios, valid_pair
from daxlab import input_hash
from ddmin import reduce_rows


def online_search(strategy, descriptors, laws, observe, seed, priors=None, *, budget=None):
    """Yield before scheduling the next probe so live callers can stop at the first hit.

    Exhaustive replay continues past that point. Failed queries and violations
    consume budget, but neither provides a near miss for the next decision.
    """
    n = len(descriptors)
    if len(laws) != n or any(law.name != item.law for law, item in zip(laws, descriptors)):
        raise ValueError("Each case needs a matching contract.")
    if budget is not None and (type(budget) is not int or not 0 <= budget <= n):
        raise ValueError("Invalid probe budget.")
    policy = Scheduler(strategy, descriptors, seed, priors)
    for _ in range(n if budget is None else budget):
        index = policy.ask()
        values, errors, visible = observe(index)
        decision = check(laws[index], values, errors)
        yield index, decision
        if decision == "self_consistent":
            policy.tell(values, visible)
        else:
            policy.skip()


def project_observation(cells):
    """Use the live observation format even when a recording includes targets."""
    return (tuple(c["actual"] for c in cells), tuple(c["error"] for c in cells),
            tuple(tuple(c["visible_rows"]) for c in cells))


def search_candidate(task_id, expression, evaluate, *, strategy, seed, budget, pool_seed):
    """Stop live evaluation at the first contradiction in the measure's outputs."""
    pool = scenarios(task_id, pool_seed)
    laws = [prepare(task_id, case) for _, case in pool]
    prior = (structural_priors(schema_contract(task_id), expression)
             if strategy in ("static_ast", "adaptive") else None)
    queried = {}

    def observe(index):
        _, case = pool[index]
        result = evaluate_axiom(task_id, expression, case, evaluate, calibrate=False)
        queried[index] = result
        return project_observation(result["cells"])

    for index, decision in online_search(strategy, descriptors(pool), laws, observe, seed, prior,
                                         budget=budget):
        op, case = pool[index]
        yield {"index": index, "operator": op, "case": case, **queried.pop(index)}
        if decision == "metamorphic_violation":
            return


def components(case):
    """A shared filter member is one deletion, applied to both contexts."""
    ids = [f"row {i + 1}" for i in range(len(case["rows"]))]
    for axis in ("entities", "dates"):
        for member in dict.fromkeys(case["left"][axis] + case["right"][axis]):
            ids.append(f"{axis} {member}")
    return ids


def restrict(case, keep):
    # Physical E and D stay fixed. Removing a selection cannot delete history.
    retained = set(keep)
    result = {**case, "rows": [r for i, r in enumerate(case["rows"]) if f"row {i+1}" in retained]}
    for side in ("left", "right"):
        result[side] = {
            axis: [x for x in case[side][axis] if f"{axis} {x}" in retained]
            for axis in ("entities", "dates")
        }
    return result


def value_class(value):
    if value is None:
        return "blank"
    if value == 0:
        return "zero"
    return "negative" if value < 0 else "positive"


def classify(law, cells, *, calibrate):
    """A reference that breaks the law invalidates the comparison for every draft."""
    values = [cell["actual"] for cell in cells]
    errors = [cell["error"] for cell in cells]
    decision = check(law, values, errors)
    if not calibrate:
        return {"state": decision, "metamorphic": decision}
    targets = [cell["expected"] for cell in cells]
    if check(law, targets, [False] * len(cells)) != "self_consistent":
        raise ValueError("The reference does not preserve this business invariant.")
    wrong = [i for i, (v, expected) in enumerate(zip(values, targets))
             if not errors[i] and not equal(v, expected, law.tolerance)]
    state = decision
    if state == "self_consistent":
        state = "oracle_only_discrepancy" if wrong else "consistent_and_exact"
    return {"state": state, "metamorphic": decision, "different": wrong}


def relation(pair):
    """Keep the four historical labels and the original integral comparison."""
    state = classify(Law("pair_invariance"), pair, calibrate=True)["state"]
    return {"runtime_error": "execution_error", "metamorphic_violation": "violation",
            "oracle_only_discrepancy": "same_wrong_value", "consistent_and_exact": "consistent"}[state]


def evaluate_axiom(task_id, expression, case, evaluate, *, calibrate=False):
    """Evaluate one legal transformation, using the same session for both physical states."""
    views = axiom_views(task_id, case)
    # Reject mismatched unions, unsupported weights and invalid row edits before dispatch.
    requests = [make_request(task_id, expression, view, calibrate=calibrate) for view in views]
    law = prepare(task_id, case)
    cells = []
    for view, request in zip(views, requests):
        receipt = evaluate(request)
        cells.extend(read_contexts(task_id, expression, view, receipt, calibrate=calibrate))
    return {**classify(law, cells, calibrate=calibrate), "axiom": law.name, "weights": list(law.weights),
            "cells": cells, "requests": [input_hash(r) for r in requests]}


def signature(pair):
    """Keep both the mismatch class and which side(s) were already correct."""
    def side(cell):
        expected, actual = cell["expected"], cell["actual"]
        if actual == expected:
            status = "correct"
        elif expected is None or actual is None:
            status = "blank_mismatch"
        else:
            status = "under" if actual < expected else "over"
        return [value_class(expected), value_class(actual), status]

    left, right = pair
    a, b = left["actual"], right["actual"]
    direction = "blank_transition" if a is None or b is None else ("increase" if b > a else "decrease")
    return [side(left), side(right), direction]


class PairedChecks:
    """Cache by the complete Tabular request, with identical validation during offline replay."""

    def __init__(self, task_id, expression, *, session=None, recordings=None):
        if (session is None) == (recordings is None):
            raise ValueError("Choose a native session or an offline recording.")
        self.task_id = task_id
        self.expression = expression
        self.session = session
        self.recordings = recordings
        self.used = {}

    def run(self, case):
        request = make_request(self.task_id, self.expression, case)
        key = input_hash(request)
        if key not in self.used:
            if self.session is not None:
                receipt = self.session.evaluate(request)
            else:
                if key not in self.recordings:
                    raise ValueError("An expected native context pair is missing.")
                receipt = self.recordings[key]
            self.used[key] = receipt
        pair = read_pair(self.task_id, self.expression, case, self.used[key])
        return {"request": key, "pair": pair, "state": relation(pair)}


def minimize(checks, rule, original, failure):
    target = signature(failure["pair"])

    def decide(keep):
        reduced = restrict(original, keep)
        if not valid_pair(checks.task_id, rule, reduced):
            return {"matches": False, "reason": "contract_precondition_lost"}
        observation = checks.run(reduced)
        if observation["state"] != "violation":
            reason = observation["state"]
        elif signature(observation["pair"]) != target:
            reason = "changed_failure_signature"
        else:
            reason = "preserved"
        return {"matches": reason == "preserved", "reason": reason, **observation}

    trace = reduce_rows(components(original), lambda candidates: [decide(k) for k in candidates])
    # Replay compares deletion decisions byte for byte across machines.
    for field in ("elapsed_seconds", "batch_seconds"):
        del trace["metrics"][field]
    final = restrict(original, trace["minimal"])
    return {"case": final, "result": checks.run(final), "signature": target, "trace": trace}


# Several pilot operators exercise the same structural risk. Mapping them
# here lets the analyzer rank formulas independently of the pilot vocabulary.
_PROBE_FAMILIES = {
    "empty_entity": (IDLE,),
    "idle_date": (IDLE, DATE),
    "repeat_buyer": (ENTITY, DATE, GRAIN),
    "first_time_buyer": (WINDOW,),
    "unpaid_only": (EMPTY,),
    "blank_customer": (EMPTY,),
    "staggered_balance": (ENTITY, DATE),
    "earlier_snapshot": (GRAIN,),
}


def rank_probes(priors, rules):
    """Project a family score onto every relevant probe. Ties keep catalog order."""
    scores = {item["family"]: item for item in priors}
    ranking = []
    for rule in rules:
        matches = [scores[family] for family in _PROBE_FAMILIES[rule]]
        peak = max(item["score"] for item in matches)
        reasons = dict.fromkeys(reason for item in matches if item["score"] == peak
                                for reason in item["reasons"])
        ranking.append({"rule": rule, "score": peak, "reasons": list(reasons)})
    return sorted(ranking, key=lambda item: -item["score"])


def _recorded_order(rows, rules):
    """Rescoring a format-1 recording would change which probes consumed its budget."""
    if not isinstance(rows, list) or len(rows) != len(rules):
        raise ValueError("Incomplete archived priority order.")
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"rule", "score", "reasons"}
                or not isinstance(row["rule"], str) or row["rule"] not in rules
                or type(row["score"]) is not int or row["score"] not in range(4)
                or not isinstance(row["reasons"], list) or bool(row["score"]) != bool(row["reasons"])
                or not all(isinstance(x, str) and x for x in row["reasons"])):
            raise ValueError("Invalid archived priority entry.")
    scores = {row["rule"]: row["score"] for row in rows}
    if len(scores) != len(rules) or list(scores) != sorted(rules, key=lambda r: -scores[r]):
        raise ValueError("Invalid archived priority order.")
    return rows


def ordered_catalog(task_id, expression, seed, *, archived=None):
    catalog = legacy_pairs(task_id, seed)
    if not catalog or len({input_hash(c) for _, c in catalog}) != len(catalog):
        raise ValueError("Generated pairs are missing or duplicated.")
    groups = defaultdict(list)
    for index, (rule, case) in enumerate(catalog):
        if not valid_pair(task_id, rule, case):
            raise ValueError(f"Generator violated its own contract for {task_id}/{rule}.")
        groups[rule].append(index)
    if archived is None:
        ranking = rank_probes(prioritize(schema_contract(task_id), expression), groups)
    else:
        ranking = _recorded_order(archived, groups)
    # Diversify across relations before spending a second check on a variant.
    order = [groups[r["rule"]][turn] for turn in range(max(map(len, groups.values())))
             for r in ranking if turn < len(groups[r["rule"]])]
    if sorted(order) != list(range(len(catalog))):
        raise ValueError("The priority order must include every pair exactly once.")
    return catalog, ranking, order


def search(checks, seed, *, budget=None, archived=None):
    """Suite mode exhausts the catalog. A bounded custom search stops at the first hit."""
    if archived is not None and checks.recordings is None:
        raise ValueError("An archived order is only valid during replay.")
    catalog, ranking, order = ordered_catalog(checks.task_id, checks.expression, seed, archived=archived)
    trials = []
    first = None
    for index in order[:budget]:
        rule, case = catalog[index]
        observation = checks.run(case)
        trials.append({"index": index, "rule": rule, **observation})
        if observation["state"] == "violation" and first is None:
            first = trials[-1]
            if budget is not None:
                break

    witnesses = None
    calls = len(checks.used)
    if first is not None:
        rule, case = catalog[first["index"]]
        witnesses = minimize(checks, rule, case, first)
        witnesses.update(rule=rule, initial=case)
    if checks.recordings is not None and checks.used.keys() != checks.recordings.keys():
        raise ValueError("Unexpected recordings outside the replayed search and reduction.")
    return {"catalog_digest": input_hash(catalog), "catalog_size": len(catalog),
            "ranking": ranking, "trials": trials, "witness": witnesses,
            "search_calls": calls, "reduction_calls": len(checks.used) - calls}


def coverage(result, budget):
    """Compare permutations of the same fully evaluated catalog at a fixed pair budget."""
    trials = result["trials"]
    n = result["catalog_size"]
    if len(trials) != n or not 0 < budget <= n:
        raise ValueError("Coverage requires the complete catalog and an in-range budget.")
    hits = [i for i, item in enumerate(trials) if item["state"] == "violation"]
    # Uniform sampling without replacement. The expectation needs no random seeds.
    return {"priority": int(any(i < budget for i in hits)),
            "catalog": int(any(trials[i]["index"] < budget for i in hits)),
            "uniform": 1 - comb(n - len(hits), budget) / comb(n, budget)}
