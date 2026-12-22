"""Replay user archives from before the axis split and nullable customer domain.

The CLI only writes v2. Rebuild v1 actions and contracts independently of the
stored steps, then let the ordinary verifier compare the complete transcript.
"""
from math import comb

from bounded_native import _evaluate_layout, _layout
from context_bounded import ledgers
from context_native import schema_contract
from context_policy import OPERATORS, Scheduler, descriptors
from context_risk import DATE, ENTITY, IDLE, prioritize
from context_scenarios import scenarios
from context_search import evaluate_axiom, project_observation


class _BlockOrder(Scheduler):
    def _score(self, op):
        return self.prior[op] if self.strategy == "static_ast" else super()._score(op)


def search_candidate(tid, expression, evaluate, *, strategy, seed, budget, pool_seed):
    pool = scenarios(tid, pool_seed)
    if type(budget) is not int or not 0 <= budget <= len(pool):
        raise ValueError("Invalid probe budget.")
    scores = {r["family"]: r["score"] for r in prioritize(schema_contract(tid), expression)}
    links = dict(OPERATORS, F1_idle_entity=(IDLE, ENTITY), F2_idle_date=(IDLE, DATE))
    prior = {op: max(scores[key] for key in keys) / 3 for op, keys in links.items()}
    policy = _BlockOrder(strategy, descriptors(pool), seed, prior)
    policy.groups = dict(sorted(policy.groups.items()))
    for _ in range(budget):
        index = policy.ask()
        op, case = pool[index]
        row = evaluate_axiom(tid, expression, case, evaluate, calibrate=False)
        yield {"index": index, "operator": op, "case": case, **row}
        if row["state"] == "metamorphic_violation":
            return
        if row["state"] == "self_consistent":
            values, _, rows = project_observation(row["cells"])
            policy.tell(values, rows)
        else:
            policy.skip()


def audit_scope(tid, expression, evaluate, *, m, calibrate):
    bounds, choices, tests, grids = _layout(tid, m)
    if tid == "03":
        # Null is a fixed point of the new symmetry group. Removing every
        # state containing it preserves the old order, including insertions.
        def allowed(tables):
            return all(r["CustomerID"] is not None for r in tables["Sales"])

        tests = [c for c in tests if allowed(c["tables"]) and allowed(c.get("right_tables", c["tables"]))]
        grids = {k: v for k, v in grids.items() if allowed(v[0])}
        bounds["canonical_ledgers"] = sum(allowed(t) for t in ledgers(tid, m))
    for key in ("amounts", "group_order", "nullable_customer"):
        del bounds[key]
    bounds.update(row_types=8, raw_ledgers=comb(8 + m, m),
                  symmetry="Independent store and buyer permutations. Fixed dates and statuses.",
                  line_ids="Multiset of 0 to max_rows facts. Assign LineID from 1 in canonical order.",
                  assumption="Labeled coverage requires invariance to store, buyer and LineID renaming.")
    layout = bounds, choices, tests, grids
    result = _evaluate_layout(tid, expression, evaluate, layout, calibrate)
    del result["violations"]
    return result
