# A store filter and a store row can disagree

**Exploratory development study · Power BI Desktop Tabular 17.0.83.18.** The [panel](matrix_panel.py) contains purpose-built controls. It shares no evaluation units with the archived 684 probes. The experiment changes the query shape and keeps the search order fixed.

In the [reduced example](scope-double.html), store A sold 60 on 2 June 2025. With the store selected in a slicer, the measure reports 60. When a matrix places A on its rows, the very same sale contributes 120.

```dax
Revenue =
IF(ISINSCOPE(Store[StoreName]), SUM(Sales[Amount]) * 2, SUM(Sales[Amount]))
```

| Native observation | Slicer | Store row |
|---|---|---|
| Outer and effective store | A | A |
| Outer and effective date | 2025-06-02 | 2025-06-02 |
| Visible Sales IDs | 2 | 2 |
| HASONEVALUE(Store[StoreName]) | True | True |
| ISINSCOPE(Store[StoreName]) | False | True |
| Revenue | 60 | 120 |

No choice of stores in a filter-only probe puts the column in scope. Even a single-member slicer therefore leaves the multiplication untested. In the unreduced ledger, A accounts for 100 of 230 selected revenue. Grouping initially changes 100 to 200, and the discrepancy survives removal of six of the seven sales, including all sales outside A.

## When two views should agree

In Studio, choose a custom schema under Context Probe and open **Matrix comparisons**. The following optional fields can also be added to a model that already declares its filter rules in `axioms`.

```json
{
  "query_axioms": [
    "grouping_invariance",
    "subtotal_consistency",
    "hierarchy_rollup_consistency"
  ],
  "hierarchy": [["Store", "Region"], ["Store", "StoreName"]]
}
```

| Declaration | Comparison with a slicer restricted to the target members |
|---|---|
| `grouping_invariance` | A row grouped by entity, date or both has the same value. |
| `subtotal_consistency` | Rolling up date within entity, entity within date, or both fields preserves the value. |
| `hierarchy_rollup_consistency` | A parent subtotal includes all selected descendants. A leaf can also be reached through its ancestor path. Both agree with the corresponding leaf selection. |

These equality contracts require a measure whose value depends only on the effective population in the compared views. Treat the outer selection as relevant whenever the denominator, rank or label is defined relative to a displayed group. Omit any such law or leave `query_axioms` empty. A share of selected sales legitimately changes from 1 to 100/230 in this example. The same operation is a defect for a measure that promises revenue for A.

One hierarchy may contain two to four fields from one dimension, with text parents followed by the declared entity or date axis. With query contracts enabled, live probes alternate between a scheduled matrix pair and an ordinary filter probe, beginning with the matrix. The search stops on the first violation. The development comparison below instead uses fixed inputs and exhausts both budgets so every formula reaches every layout.

## Native measurements and replay

[The builder](../../../src/shape_native.py) puts the slicer filters inside `SUMMARIZECOLUMNS` and uses `ROLLUPADDISSUBTOTAL` for subtotals. It picks the target row **after** computing the grouped expressions. Applying a single-store filter too early would also constrain `ALLSELECTED`. Each receipt records the outer selection through its request identity, plus native members, visible IDs by fact table, cardinality, scope and rollup flags. The scalar query uses the intersection of the selected leaves with the active group. Thus the effective members must match even when the outer slicers differ.

The checker validates observed keys, members and grouping flags against the reconstructed model and requires a nonempty comparable population. It projects a separate error flag and a numeric-or-blank value inside each side before `UNION`. A thrown error and an out-of-contract text value both fail the numeric check. A genuine BLANK remains a value. No Python measure or reference DAX enters the comparison.

### Equal request budgets

Each of 17 formulas receives 12 distinct requests per arm. Both arms start with four shared controls, including entity and date partitions when additivity is declared. For the remaining eight slots, A adds an idle member to a scalar selection. B pairs the same scalar anchor with one of eight grouped targets, including the parent subtotal and hierarchy leaf. The arms alternate execution order within one engine session. The [results](matrix.csv) count a formula once if any applicable check detects it.

| Outcome | A · Filters | B · Filters and matrix |
|---|---:|---:|
| Native requests / query batches | 204 / 204 | 204 / 204 |
| Returned measure cells | 432 | 432 |
| Deliberate semantic faults detected | 2/9 | 9/9 |
| Detected by this arm alone | 0 | 7 |
| False alarms on invariant controls | 0/4 | 0/4 |
| Alarms on intentional scope-dependent controls | 0/2 | 0/2 |
| Diagnostic formulas exposing an evaluation or type failure | 0/2 | 2/2 |
| Error cells on those diagnostics | 0 | 8 |
| Time inside native calls | 17.869 s | 16.083 s |

For the two opt-outs, B collected 16 grouped comparisons for inspection and excluded them all from the equality verdict. The 432 cells per arm include diagnostics and inspection rows. They count returned values, since Tabular does not expose a count of internal measure executions here. Native call times include model loading where incurred. The shared session, catalog reuse and single timing pass preclude a speed ranking. The comparison phase took 39.71 s through the final request including startup and orchestration.

* **Both arms** caught the lost total from `SELECTEDVALUE` and the repeated sum inside an iterator missing context transition. On the lost total, both grand-total views returned zero. Only the additional partition check exposed the inconsistency. The positive iterator wraps its sum in `CALCULATE` to convert the current store to a filter.
* **B alone** caught store and day multipliers, a BLANK confined to joint detail, two single-axis errors also seen at subtotals, a region subtotal error and a measure that reused the selected population for a single store. In the last case the original pair returned 100 and 230. The 1-minimal pair needs two stores and returns 60 and 130.
* **Neither arm** flagged the valid sum, the two correct iterator variants or the conditional BLANK control. The examples deliberately target known grouping semantics. They cannot estimate fault prevalence in independently authored reports or a gain from adaptive scheduling.

### Deletion certificates

For each newly detected fault, the first failing grouped comparison is [reduced](../../../src/shape_reduce.py) under its declared law. The proof preserves the direction of the mismatch or the side that goes blank, nonempty matching visible facts and effective members, and the presence of active and rolled levels where required. Each legal deletion reruns the paired queries. Invalid trials record which precondition failed. Removing a selected member preserves the dimension table so that unfiltered lookups retain their original meaning.

The seven proofs cover 32 single deletions of fact rows, selected members and grouping fields. They use 92 additional native requests including witness rechecks, bringing the session to 500 requests in 71.27 s through the last evaluation. A certificate establishes 1-minimality for these edits. In the one-sale case, deleting the sale removes the last visible fact, deleting either member empties an axis, and deleting the group removes the comparison itself.

The two single-axis subtotal faults first fail at ordinary group rows. A [separate CLI recording](subtotal.zip) enables only the subtotal query law to verify that reduction keeps the rolled date. It returns 60 and 0, with five single-deletion checks and four native requests outside the comparison.

## Reproduce from the repository root

```sh
python studies/context-generalization/matrix/compare_shapes.py --check
python lab.py probe --replay-custom studies/context-generalization/matrix/subtotal.zip --html runs/subtotal.html
```

The first command pins [the recording](matrix.zip) by SHA-256, rebuilds native requests and all deletion decisions, and compares the CSV and example HTML byte for byte. The second replays the separate subtotal proof. Both work offline. To collect fresh data on a machine with Power BI Desktop, use new destinations.

```sh
python studies/context-generalization/matrix/compare_shapes.py --capture runs/new-matrix.zip
python lab.py probe --schema studies/context-generalization/matrix/subtotal.json --formula studies/context-generalization/matrix/subtotal.dax --budget 3 --out runs/new-subtotal.zip --html runs/new-subtotal.html
```
