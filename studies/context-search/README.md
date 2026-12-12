# When can a filter change the total?

Customer J bought from Cedar twice. Only the second purchase falls in the reporting period. With Cedar selected, GPT-4.1 mini counts one returning buyer. Add Juniper to the store filter and the count drops to zero. The same transaction is visible in both selections. The formula uses `SELECTEDVALUE(E[Entity])` to select one store even at the grand total.

This follow-up uses lines 2 and 10 from the [published example](../minimization/README.md). The earlier study required two stores with current transactions. The new check requires one added filter member and an unchanged business answer. Both minimality claims depend on their own rules.

## Inspect the evidence

From the repository root, use Python 3.11 or later. The replay runs offline and leaves the evidence untouched.

```console
python lab.py probe
python lab.py probe replay --html runs/filters.html
```

Open the HTML file and switch between **Original selection** and **Expanded selection**. Choose **Returning buyers · GPT-4.1 mini** for a newly generated example and its deletion checks. Each export needs a fresh filename.

## Axiom calibration across ten indicators

Run `python lab.py probe axioms` to replay the [native audit](axioms.zip) offline. This audit holds the search strategy fixed. It checks each declared law once on an example based on the original screening ledger and once on a separate hand-built small ledger. It uses no held-out outcomes to choose examples. A test unit is one law on one ledger, even when two laws share the same three observations.

| Indicator | Bound laws | Reference exact | Control violates law | Control wrong only by comparison |
|---|---|---:|---:|---:|
| 01 · Closing balance | Idle, **Add** | 4/4 | 2 | 2 |
| 02 · Cash received | Idle, Add, **Irrelevant** | 6/6 | 2 | 4 |
| 03 · Paying customers | Idle, Count, **Duplicate**, Irrelevant | 8/8 | 2 | 6 |
| 04 · Daily mean | Idle, Bounds, **Split** | 6/6 | 2 | 4 |
| 05 · Daily peak | Idle, **Peak**, Upper | 6/6 | 2 | 4 |
| 06 · Gross margin | Idle, Bounds, **Weighted** | 6/6 | 2 | 4 |
| 07 · Returning buyers | Idle, Count, **Duplicate**, Irrelevant | 8/8 | 2 | 6 |
| 08 · Comparable year-over-year growth | Idle, Bounds, **Weighted** | 6/6 | 2 | 4 |
| 09 · Open orders | Idle, Count, **Cutoff** | 6/6 | 2 | 4 |
| 10 · Comparable stores | Add, **Irrelevant** | 4/4 | 2 | 2 |
| **Total** | | **60/60** | **20** | **40** |

Bold marks the law that caught each deliberately faulty control on both ledgers. No control triggered a runtime error or passed the differential check. These are targeted calibration examples. Zero false alarms on the 60 reference checks does not prove soundness on arbitrary data or estimate recall on model drafts.

### What each law requires

The [contract layer](../../src/context_axioms.py) checks applicability before dispatch. A pair compares two observations. A partition compares A, B and their union. The two parts must be disjoint on one axis and identical on the other. All three selections must be nonempty. A missing required precondition rejects the case.

| Short name | Contract | Domain and assertion |
|---|---|---|
| Idle | `idle_member_invariance` | Adding one member absent from all associated facts and reports preserves the value, including BLANK. Keep the cohort start or order cutoff fixed. |
| Irrelevant | `irrelevant_row_invariance` | A new row cannot change the result if it hits only the order date, fails the paid filter, falls after the purchase window, or cannot contribute to comparable-store revenue. |
| Duplicate | `duplicate_buyer_invariance` | An extra qualifying purchase by a customer already counted leaves the distinct count unchanged. |
| Split | `line_split_invariance` | Two lines with the same combined amount, store and day preserve the daily mean. |
| Cutoff | `cutoff_invariance` | The closing stock depends on the last selected date. Changing earlier selections preserves it. |
| Count | `non_negative_subadditivity` | For a common date window, counts are nonnegative integers. The union is at least the larger part and at most the sum. BLANK violates the count contract. |
| Add | `additive_partition` | The union equals the sum. Split balances by entity only. Each balance part needs a snapshot and each comparable-store part needs an eligible store. |
| Bounds | `convex_combination_bounds` | The union lies between the parts. Daily means partition trading dates. Ratios require positive revenue or comparable prior sales in each part. |
| Weighted | `weighted_partition_identity` | The union equals the weighted mean of the two candidate results. Weights come from input denominators only. |
| Peak | `peak_partition` | Over disjoint observed date sets the combined peak equals the larger peak, including signed values. |
| Upper | `peak_upper_bound` | Across stores the combined peak is at most the sum of peaks. Require nonnegative rows or identical trading-day support. |

**Why the stronger check matters.** On 08 the control returns 50% and 4.35% for the two parts. Its combined 27.17% lies between them. The prior amounts are 30 and 23. Weighting the two results by those amounts gives 30.19%, exposing the error without consulting an answer.

### Two independent decisions

1. The candidate-only check receives a law, input weights when needed, candidate scalars and cell-error flags. It produces `metamorphic_violation`, `runtime_error` or `self_consistent`. The absolute tolerance is 1e−8 for means and ratios. Other comparisons are exact. BLANK and zero remain distinct.
2. Calibration verifies the native `StudyReference` against the Python business rule at each coordinate. A disagreement or a law failure on the reference aborts verification. A self-consistent result becomes `oracle_only_discrepancy` if any coordinate differs, otherwise `consistent_and_exact`. Errors and direct violations retain their original labels.

The [native adapter](../../src/context_native.py) preserves active and inactive date roles. For 08 it loads the explicit prior-date mapping and unique store-day reports. Unmapped days and incomplete pairs drop out. For 10 it requires exactly one status for each store in each fixed window and restricts selections to Current dates. Physical row changes use two real table imports in the same catalog so a measure that clears filters still sees the correct ledger. Pure filter pairs and triads use one batch each.

Power BI Desktop Tabular 17.0.83.18 ran 172 distinct requests in 184 batches across 32 catalogs in one process (80.08 seconds). The [fixture builder](../../src/axiom_cases.py) and [audit](../../src/axiom_study.py) reconstruct all checks from the archived receipts. All 30 screening checks on controls were also run with no reference installed. Their candidate values and first-layer decisions matched calibration.

A separate GPT-4.1 draft on 07 aborted the combined query despite `IFERROR`. Both modes confirmed a text-to-Boolean conversion failure on A, B and the union. Each isolated candidate failed while its candidate-free twin succeeded. Unknown batch failures and infrastructure errors abort the audit. This regression is outside both control columns.

### Native commands

On Windows with Power BI Desktop, use `python lab.py probe axioms --task 08 --formula growth.dax` for a candidate-only check of a UTF-8 measure expression. All ten indicators are supported. The output makes no claim about exactness. Rebuild the calibration with `python lab.py probe axioms --capture runs/new-axioms.zip` and replay it with `python lab.py probe axioms --archive runs/new-axioms.zip`. Only a fresh output path is accepted.

## Search design

The [generator](../../src/context_scenarios.py) starts with three rules per task and makes three variants of each with seed 1729. It varies dates, customers, fact values and the location of purchase history. These are structured tests designed after inspecting the older study. They are exploratory. They do not estimate how often errors occur in production.

| Task | Changes that should preserve the answer |
|---|---|
| 07 · Returning buyers | Include a store with no current purchases, another purchase by a returning buyer already counted, or a first-time buyer. |
| 03 · Distinct paying customers | Include only unpaid transactions in an empty selection, an already counted buyer, or a payment without a customer ID. |
| 01 · Closing balance | Select a later day without a report, add an account with a later zero balance, or include an earlier superseded snapshot. |

Each pair uses identical tables. One filter gains one member. A single Tabular batch reads both grand totals, their scope, selected members and visible row IDs. The Python business rule and the native DAX reference must agree on both answers. A difference in the candidate's numeric outputs, including a change to or from BLANK, violates the rule. Two identical wrong outputs are tracked separately. A failed evaluation cannot serve as a counterexample.

## What the search found

All 11 executable first drafts for these three tasks in the [frozen comparison](../cross-model/README.md) received nine checks each. No new model responses were collected. New ledgers were generated independently of the historical two-row follow-up.

| Original draft | Changed answer | Same wrong answer | First reduced example |
|---|---:|---:|---|
| 07 · GPT-4.1 mini | 7/9 | 0/9 | Two sales. Add an idle store. 1 → 0. |
| 03 · GPT-4.1 | 3/9 | 0/9 | One void sale. 0 → BLANK. |
| 03 · Qwen2.5-Coder-7B | 0/9 | 3/9 | BLANK on both sides when the answer is 0. |
| Other eight drafts | 0/72 | 0/72 | No discrepancy in this set. |

The paired check alone flags two drafts. The reference catches a third. The Qwen returning-buyer draft has known errors in the older study and passes every pair here. Passing nine pairs does not certify a formula.

Three deliberately faulty controls each produced a violation. Three reference measures passed all 27 checks. A separate older Qwen A balance formula violated six of nine pairs. We mapped `Balances[Amount]` to `Snapshots[Balance]` and `RELATEDTABLE(Balances)` to `RELATEDTABLE(Snapshots)`. Its first reduced example goes from 95 to BLANK when a later date with no snapshot is selected. This adaptation is outside the eleven originals.

### Current static priors

```console
python lab.py probe priors
python lab.py probe priors --all-drafts
```

The first command shows the three-indicator suite, with controls, references and the mapped formula reported separately. The second uses all 35 executable first drafts from the original ten indicators. Neither command runs DAX or calls a model. The eleven originals in the first set are included in the 35.

The [analyzer](../../src/context_risk.py) takes `prioritize(schema_contract, expression, families=None)`. The contract contains a `schema` mapping table names to typed columns, a `measure_table`, the external `axes` as table-column pairs, and `relationships`. Each relationship gives its foreign and primary endpoints, active state and cross-filter direction. The caller projects this information before scoring. Only the [catalog adapter](../../src/context_search.py) knows which business probes are available.

Counts in each column follow **score 0 / 1 / 2 / 3**. A zero means no matching signal. One marks a weak or guarded pattern, two a direct structural signal, and three a high-priority check. Each family takes its strongest signal. A probe takes the maximum of its linked families and keeps the catalog order on ties.

| Family | Example signal | 11 drafts | 35 drafts |
|---|---|---:|---:|
| `idle_dimension_extension` | Reading one selected member or anchoring on the calendar | 6 / 3 / 0 / 2 | 10 / 16 / 0 / 9 |
| `cross_entity_consolidation` | Iterating entity members or anchoring on a fact date | 3 / 2 / 2 / 4 | 19 / 6 / 4 / 6 |
| `cross_date_consolidation` | Iterating selected dates or replacing a date filter | 3 / 2 / 6 / 0 | 8 / 6 / 13 / 8 |
| `empty_or_filtered_out_scope` | Testing a local minimum for BLANK before counting another set | 0 / 3 / 6 / 2 | 0 / 7 / 26 / 2 |
| `out_of_window_or_inactive_relation` | Multiple fact dates, competing keys, or a filter path override | 3 / 3 / 5 / 0 | 6 / 3 / 22 / 4 |
| `superseded_or_duplicate_grain` | Iterating physical facts or aggregating duplicate keys | 3 / 2 / 6 / 0 | 4 / 11 / 18 / 2 |

Scores describe where to look. A correct calculation can receive a high score, for example when it explicitly overrides a filter path. The analyzer follows grouped calls and lexical variable assignments. It does not resolve arbitrary virtual columns or prove correctness. The rules were designed with knowledge of these studies, so these counts alone cannot establish transfer to unseen workloads.

### Historical comparison of search orders

The original capture used task-specific hints. The following comparison belongs to that archived order. Each ordering visits a variant of every rule before the next variant. The fixed baseline follows the table above. Both orderings use the same nine observed pairs per draft.

| Pairs per draft | Drafts flagged by priority | By fixed order | Uniform random order, expected |
|---:|---:|---:|---:|
| 1 | 2 | 2 | 1.11 |
| 3 | 2 | 2 | 1.76 |
| 6 | 2 | 2 | 1.99 |
| 9 | 2 | 2 | 2.00 |

The original order already finds both violations on the first check for the affected formulas. We found **no gain over fixed order**. For a draft with h violating pairs and a budget of k, the uniform expectation is 1 − C(9 − h, k) / C(9, k), summed over the eleven drafts. This comparison counts changes in output only.

### How small is each example?

The [reducer](../../src/context_search.py) takes the first violation per formula. It can remove a fact, a selected entity or a selected date. A shared member is removed on both sides. Physical dimension tables stay intact. The resulting pair must retain the rule, which side is correct, the sign or BLANK status of each value, and the direction of the discrepancy.

Six reductions passed all 32 final single-deletion checks. In this capture every final deletion broke a rule prerequisite. Those checks required no further native query. This is 1-minimality under the stated edits. Other edit operations or another search order may yield smaller examples.

The [archive](evidence.zip) contains the study JSON and its digest. One Power BI Desktop Tabular 17.0.83.18 process ran 162 search batches, 30 additional reduction batches and the separate historical pair in 112.62 seconds. The bundled ZIP digest is pinned in [probe.py](../../src/probe.py). Format 1 replay checks the stored order for valid scores, coverage and tie handling. It uses that historical schedule to reconstruct requests, check the native observations against Python and repeat every reduction and certificate check. New captures use format 2, which recomputes the static ranking at replay. A regression test also verifies the new ordering with the existing receipts. No new measurements are attributed to that test.

## Try a measure locally

Live capture requires Windows x64, Windows PowerShell and Power BI Desktop. Use a UTF-8 file with just the expression. For example, save the following as `balance.dax` to test a measure that assumes the last selected day always has a snapshot.

```dax
VAR LastDay = MAX('D'[Date])
RETURN CALCULATE(SUM('Snapshots'[Balance]), 'D'[Date] = LastDay)
```

```console
python lab.py probe capture --task 01 --formula balance.dax --seed 5983 --budget 3 --out runs/balance.zip
python lab.py probe replay --archive runs/balance.zip --html runs/balance.html
```

A custom search stops at its first violation or after the requested 1–9 pairs. Reduction uses a separate query count. Choose task 01, 03 or 07 to match the corresponding [table schemas](../cross-model/). Each capture stores the expression and native outputs locally. To recapture the full study, run `python lab.py probe capture --out runs/new-study.zip`. The bundled evidence stays in place.
