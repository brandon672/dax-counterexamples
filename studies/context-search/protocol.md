# Four scheduling policies on a fixed context pool

A reviewer with a small query budget has to decide which filters to change first. We gave four policies the same probes and compared the cost of finding a first counterexample. Because every policy eventually visits the entire pool, any difference in detection at a smaller budget comes from the order of the probes.

## Sampling and blindness

The [six-setting study](../cross-model/README.md) supplied all 35 executable drafts, which we analyzed separately from ten deliberately faulty controls and ten official references. Each of the 55 formulas received every case for its indicator.

We fixed the original scheduling and scoring rules before recording the full panel, although the [pool audit](README.md#unranked-scenario-pool) had already established results for the references, controls and Qwen’s returning-buyer draft (07). Reusing the 684 contexts generated with seed 1729 meant that the scheduling comparison required no new model calls or test cases.

We collected native observations once, then replayed them under each policy. Only the reference catalogs contained `StudyReference`, whose results we checked against Python. Because the other catalogs contained only the candidate under test, a draft could not consult the reference during evaluation.

Each replicate covers the entire panel under an independent scheduling seed from 0 through 19. The seed changes only the order of probes, which all policies draw without replacement. Within a replicate, `Random(seed)` shuffles the pool once for all four policies. Restricting that permutation to a family gives the order for ties within it.

During replay, a policy sees the recorded result of a probe only after selecting it. The scheduler receives no task IDs, model labels, benchmark scores or reference values. We finish all traversals before comparing candidates with the verified references, so the same order supports both detection criteria.

## Policies

Both comparisons use the same four policies, although the revised analysis separates the two idle axes and changes how families break ties.

- **random** follows the full uniform permutation, ignoring family membership.
- **round_robin** chooses the available family with the fewest visits, giving each family a turn before returning to any of them.
- **static_ast** ranks each family by its strongest linked structural signal. Dividing that score by 3, the maximum on the analyzer’s ordinal scale, gives the prior p.
- **adaptive** starts with the same prior but updates the ranking after each observation. After t completed probes, it chooses the available family with the highest score under the following rule.

`(p + sum of its past rewards) / (1 + visits) + transfer + sqrt(2 log(1 + t) / (1 + visits))`

Here `visits` counts the probes already drawn from that family. Since the prior contributes one observation, the first choice matches the static policy’s. As the prior loses influence, the square-root term favors families with fewer visits. We used the usual exploration scale from upper confidence bound (UCB) methods without fitting parameters or selecting a configuration by its results. Because rewards depend on the sequence of observations, we claim no regret bound.

## Original block protocol

Breaking family ties in canonical order from F1 through F6 gave **round_robin** the same starting family across seeds. For **static_ast**, the first family in a tie kept winning until it ran out of probes, so equally ranked families ran in consecutive blocks. The links between structural signals and probe families came from the earlier pool audit, which grouped idle dates and idle entities under a shared cue.

## Axis and tie revision

After examining the original results, we revised the [scheduler](../../src/context_policy.py) and fixed the changes before recomputing the curves. This exploratory reanalysis uses the same formulas, contexts, costs, endpoints and seeds. Since both changes entered the comparison together, the paired results cannot isolate their separate effects.

**Axis routing.** Single-member reads on a non-date external axis now raise the prior for idle entities (F1), while calendar anchors raise the prior for idle dates (F2). We removed the generic consolidation signal from F1 but retained the ordinal scale and the links for F3–F6.

**Family ties.** A separate `Random(f"families:{seed}")` stream shuffles the canonical six-family ring before unavailable families drop out, leaving the original within-family permutation intact. Round robin still chooses a least-visited family, while Static AST now maximizes (prior, negative visits) so that families tied on the prior take turns. Adaptive retains the original reward, transfer and exploration terms. All three policies resolve remaining ties by taking the first eligible family on the seeded ring.

**Witness selection and finite checks.** We selected witnesses again in the revised seed-zero order, recording fresh native requests wherever the earlier receipts could not support the new reduction. The separate bounded check added null customer IDs to 03 and unique account-day snapshots with balances 0 and 1 to 01. For daily mean revenue (04), we added three exchangeable days with signed unit or zero revenue.

With two entities and at most three rows in each domain, we tested every nonempty selection on every representative under the original law preconditions. Only the trading-day mean admits date permutations. We designed that domain after seeing the missed draft because three days allow unequal numbers of trading days in a two-part partition.

## Adaptive feedback

A self-consistent result can still reveal that a measure is sensitive to a filter. The scheduler summarizes that sensitivity with three signals in [0, 1], each computed from the latest probe.

1. **Boundary b.** The signal is one if any output is zero or BLANK, and zero otherwise.
2. **Sensitivity s.** We take the largest score across all pairs of observed sides. If the visible row sets agree, a pair scores one when either value is zero or BLANK and zero otherwise. For different sets, equal outputs or a transition to or from BLANK score one. In the remaining cases, we divide the absolute change by the larger absolute value and cap the ratio at one.
3. **Tightness h.** For a numeric triad with part values a and b and union value u, the count interval is [max(a,b), a+b] and the convex interval is [min(a,b), max(a,b)]. Unless the interval collapses, h is one minus twice the distance from u to the nearer boundary divided by the interval width. A collapsed interval scores one. For a peak upper bound, h is one minus the slack a+b-u divided by max(|a|+|b|,|u|), with a score of one at zero scale. We clip h to [0,1] and assign zero to other laws and triads containing BLANK.

While the visited family accumulates max(b,s,h) as its reward, only the latest observation contributes to transfer. The next step transfers b to F1/F2/F5 and s to F3/F4/F6. For the family that produced the observation, transfer is the larger of that value and h.

Within the chosen family, Adaptive maximizes `max(b*narrow, s*contrast, h*extreme)`, using the seeded order to break ties. These descriptors depend only on the two input sides. The width of a selection is its entity count times its date count, so narrow is the reciprocal of the smaller width.

For each side we profile rows containing both a selected entity and a selected date in any role, since a measure can switch date relationships. J is the Jaccard overlap of field-tagged text and identifier tokens, excluding the selected entities and taking zero for an empty union. M records whether numeric fields other than IDs contain both positive and negative values across the two sides. With these inputs, contrast is max(M,1-J) and extreme is max(M,J,absolute width difference divided by total width).

## Endpoints and costs

A **Law** hit requires a contradiction in the candidate’s outputs, while **Combined** also counts disagreements with the reference when the relation holds. Runtime failures consume budget but count separately from semantic failures. Both an execution error and a law violation earn zero reward and clear the transfer signal. After a hit, traversal continues to complete the inventory without letting a retrospective label influence later choices.

We count distinct formulas detected at per-formula budgets of 1, 2, 3, 5, 8, 12, 20 and All, where All exhausts each formula’s pool. The [budget tables](budgets.md) report means and inclusive, interpolated 10th–90th percentiles across the 20 paired seeds, separating drafts, controls and references throughout.

Although either a pair or a triad costs one logical probe, changing the physical ledger costs two native requests instead of one. The cold request budget covers only the longest complete prefix of the schedule, with no partial credit or caching across cases. A policy therefore cannot skip an expensive probe to reach a cheaper one. We record diagnostic batches separately.

Mean and median queries to first counterexample (QFC) include only formula–seed pairs for which the endpoint is reachable. A first hit at QFC persists through every integer budget up to the full cost N, contributing (N−QFC+1)/N to the normalized area. We average this fraction over the same reachable pairs and report full reachability alongside it. If a group has no reachable pair, QFC and area are undefined. The per-formula comparison retains ties in hit rates at k=5 and in mean QFC.

The audit covers all 24 previously exact drafts, including the 20 GPT-5.5 drafts, and the ten references. A new discrepancy triggers a review of the raw observations and contract, with any change in prior exact status recorded in the results. If a law flags an observation that matches the reference, calibration fails. Even when all checks pass, variation across seeds describes sensitivity to order on this fixed panel alone.
