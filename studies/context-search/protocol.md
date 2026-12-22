# Four scheduling policies on a fixed context pool

## Axis and tie revision

The first comparison below is archived. Its results informed a design review. This revision is a paired reanalysis on the same 684 contexts and 55 formulas, with unchanged cost units, endpoints and seeds. It is exploratory. We freeze the following changes before recomputing the curves.

* Route non-date external single-member reads to F1 and calendar anchors to F2. F1 no longer inherits generic consolidation signals. Keep the previous ordinal scale and the F3–F6 links.
* Shuffle the canonical six-family ring with a separate `Random(f"families:{seed}")` and omit unavailable families. Keep the original within-family `Random(seed)` permutation. Round robin selects the least visited family. Static AST maximizes (prior, negative visits). Adaptive retains its reward, transfer and exploration terms. All three take the first tied family on the seeded ring.
* Recompute witness selection in the new seed-zero order. Record fresh native requests where the previous receipts cannot support the new reduction.

The finite check adds null customer IDs to 03, unique account-day snapshots with balances 0 and 1 to 01, and three exchangeable days with signed unit or zero revenue to 04. All use two entities and up to three rows. Test every nonempty selection on each representative. The date permutation applies only to the trading-day mean. Three days permit unequal trading-day support even within a two-part partition. Keep the original law preconditions and separately report that this domain was designed after seeing the missed draft.

## Original block protocol

This protocol fixes the policy and analysis before the new native capture. The stage 3 reference, control and Qwen 07 results were already known. This is an internal comparison on a reused benchmark. No model calls or new cases enter the study.

## Sampling and blindness

Use the unchanged stage 3 pools (seed 1729), all 35 executable originals in the frozen six-setting archive, and separate groups of ten controls and ten official references. Each formula sees every case for its indicator. Collect the native observations once. Only the reference catalogs install StudyReference. Check them against Python. All other catalogs run candidate-only. Compare observations with the verified reference after scheduling.

One replicate is a full run over the same formulas with an independent scheduling seed from 0 through 19. Use the same seeded shuffle across policies, restricted to each family for within-family ties. No replacement. Canonical F1 through F6 break family ties. Seeds change scheduling only. A run observes a case only after choosing it. Neither task IDs, model labels, benchmark results nor reference values are scheduler inputs.

## Policies

- **random** follows the full uniform permutation.
- **round_robin** chooses the least visited available family in canonical order.
- **static_ast** exhausts families by decreasing prior. The prior p is the maximum linked structural score divided by 3, the full scale of the frozen analyzer. The family links are unchanged from stage 3.
- **adaptive** chooses the available family maximizing

  `(p + sum of its past rewards) / (1 + visits) + transfer + sqrt(2 log(1 + t) / (1 + visits))`.

Here t counts completed probes. One prior observation makes the first choice identical to the static policy. The square-root term favors unvisited families. This is a UCB-inspired heuristic, with no claim of a regret bound. A reward measures sensitivity, not correctness. The constants set a single prior observation and the usual square-root exploration scale. There is no fitted parameter or outcome-based selection of a configuration.

After a self-consistent observation compute three signals in [0, 1].

1. Boundary b is one if any value is zero or blank.
2. Sensitivity s is the maximum across pairs of observed sides. For identical visible row sets it is one if either value is zero or blank and zero otherwise. For different sets it is one for equal outputs or a blank transition. Otherwise use the absolute change divided by the larger absolute value, capped at one.
3. Tightness h uses the count interval [max(a,b), a+b] or the convex interval [min(a,b), max(a,b)]. Subtract twice the nearest boundary distance divided by interval width from one. A collapsed interval scores one. For a peak upper bound subtract the slack a+b-u divided by max(|a|+|b|,|u|) from one, scoring one for zero scale. Clip to [0,1]. Other laws get zero.

Credit max(b,s,h) to the visited family. Only the last observation transfers b to F1/F2/F5 and s to F3/F4/F6. Take the maximum with h for the source family. Within the chosen family maximize `max(b*narrow, s*contrast, h*extreme)` with seeded ties. Narrow is the reciprocal of the smaller selection width (entity count times date count). For the two input sides, profile rows containing a selected entity and a selected date in any role. J is Jaccard overlap of field-tagged text and identifier tokens excluding the selected entities, zero for an empty union. M indicates mixed signs among non-ID numeric fields. Contrast is max(M,1-J). Extreme is max(M,J,absolute width difference divided by total width). These descriptors use only raw input geometry.

## Endpoints and costs

A law hit is a candidate-only metamorphic violation. Combined detection also counts reference-only differences. Report runtime failures separately. Charge failed probes and give no feedback reward. Continue the traversal after a hit for inventory only, using zero reward and resetting the transfer on a violation. Evaluate both endpoints on the same order. No retrospective label affects later choices.

Report counts of distinct formulas reached by budgets 1, 2, 3, 5, 8, 12, 20 and All, as means and inclusive interpolated 10th–90th percentiles across the 20 paired seeds. All exhausts each formula's pool. One logical probe is a pair or triad. Also score strict cold request prefixes, charging two requests for a physical mutation and one otherwise. No partial credit, skipping an expensive next probe or inter-case caching. Report diagnostic batches separately.

Mean and median queries to first counterexample (QFC) condition on reachable formula–seed pairs. Normalized area is the average of (N−QFC+1)/N on the same pairs over all integer budgets through each formula's full cost N. Report full reachability alongside it. Unreachable groups have undefined QFC and area. Compare per-formula hit rates at k=5 and mean QFC, retaining ties. Separate original drafts, controls and references throughout.

Audit the 24 previously exact drafts (including all 20 GPT-5.5 drafts) and ten references explicitly. A new discrepancy requires inspecting the raw observations and contract. Report any change in prior exact status. Reject a law violation on an exact observation. The calibration panel is finite. Seed variation quantifies order sensitivity on these fixed inputs only.
