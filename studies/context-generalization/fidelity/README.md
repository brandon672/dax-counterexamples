# What survives a measure import?

**Exploratory development study.** A measure can compile after a rewrite and still lose its meaning. On the [retail model](retail.bim), one store booked 70 on 1 June. Adding an idle store to the selection should leave that amount alone.

```dax
Booked = SUM(Sales[Amount])
By Shop = SUMX(VALUES(Store[Shop]), [Booked])
```

Calling `[Booked]` inside the iterator turns the current store into a filter. In both selections, the native measure returns 70. Our negative control places `SUM(Sales[Amount])` directly inside the iterator. This version repeats the full amount for each member, returning 140 for two stores and 210 for three. Each formula ran in the same version of Power BI Desktop Tabular (17.0.83.18). The importer installs the original supporting measures in the model.

## Reconstruction boundary

The [reference scanner](../../../src/measure_graph.py) walks nested calls and variable scopes, keeping quoted identifiers separate from strings and comments. It resolves names against the source catalog before dropping any tables. A bare column may depend on its home table or on the iterator's row context. A native binding test supports the narrow case of a direct `SUM([Amount])` on the home table. Ambiguous iterator bindings remain unsupported. The closure orders shared dependencies before callers and reports cycles and missing references even if a different measure could run on the same star.

The [projection](../../../src/model_fidelity.py) retains the two probe axes, physical row keys, required columns, original measure homes and relevant relationships. The selected target runs as the candidate with its original expression. The graph below contains four supporting measures for one target.

```mermaid
flowchart LR
    Net["Sales · Collections after Refunds"] --> Stores["Sales · Collected by Shop"]
    Net --> Refunds["Credits · Refunds"]
    Stores --> Cash["Sales · Received"]
    Cash --> Booked["Sales · Booked"]
    Cash -. USERELATIONSHIP .-> Date["Sales.PaymentDay → Calendar.Day"]
    Booked --> Amount["Sales.Amount"]
    Refunds --> Value["Credits.Value"]
```

The active calendar link uses order day. Calling `Received` activates payment day within the calculation. A cached catalog is reusable only for the same physical model, candidate and supporting definitions. The native worker checks measure states after compilation. Missing or invalid definitions and cell errors cannot earn successful execution credit through a BLANK placeholder.

### Complete model against its projection

We built the complete development catalog directly from all four tables, five relationships and eight measures in the source fixture. This arm reads each named measure through a proxy. In the second arm, the importer independently derives the closure for each target. The [runner](verify_models.py) projects the same physical ledger onto the retained columns in both arms. It compares visible IDs for every retained fact, effective entity and date members, scalar outputs including blanks, and the native scope, single-value and rollup flags for grouped rows.

| Target | Day 1 | Day 2 | Both days |
|---|---:|---:|---:|
| Booked | 70 | 30 | 100 |
| Received | 80 | 20 | 100 |
| By Shop | 70 | 30 | 100 |
| Collected by Shop | 80 | 20 | 100 |
| Nested Collections | 80 | 20 | 100 |
| Collections after Refunds | 75 | 12 | 87 |
| Volume | 3 | 3 | 6 |
| Refunds | 5 | 8 | 13 |

All eight targets matched in **128/128 paired cells**. Each target had two idle-store pairs and six slicer/matrix pairs covering store, day, joint detail, two subtotals and grand total. The table shows the two daily totals and the grand total. The 128 paired comparisons required 128 native requests across both arms, since each request returns two cells. The deliberately inlined control added eight requests. This is a finite agreement check under shared inputs. It establishes no universal equivalence.

## Public import census

We reused three previously inspected Tabular Editor test files at [commit 4e050d23b5b2](https://github.com/TabularEditor/TabularEditor/tree/4e050d23b5b203aa7805ca9a06c4a2823af6968f/TOMWrapperTest/TestData). No source partition ran. Each file contributes its own measure definitions, even if another file contains similar formulas. These are development fixtures and cannot support a claim about unseen enterprise models.

| Source | Measures | Text | Scanned | Reconstructed | Executed | Rule + input | Tested |
|---|---:|---:|---:|---:|---:|---:|---:|
| [AdvWorks1465.pbit](https://github.com/TabularEditor/TabularEditor/blob/4e050d23b5b203aa7805ca9a06c4a2823af6968f/TOMWrapperTest/TestData/AdvWorks1465.pbit) | 28 | 28 | 28 | 4 | 4 | 4 | 4 |
| [AdvWorks1520v3.pbit](https://github.com/TabularEditor/TabularEditor/blob/4e050d23b5b203aa7805ca9a06c4a2823af6968f/TOMWrapperTest/TestData/AdvWorks1520v3.pbit) | 3 | 3 | 3 | 0 | 0 | 0 | 0 |
| [AdventureWorks.bim](https://github.com/TabularEditor/TabularEditor/blob/4e050d23b5b203aa7805ca9a06c4a2823af6968f/TOMWrapperTest/TestData/AdventureWorks.bim) | 67 | 67 | 67 | 24 | 24 | 15 | 15 |
| Total | 98 | 98 | 98 | 28 | 28 | 19 | 19 |

* **Scanned** means that the reference scanner could tokenize and traverse the expression. This count includes unresolved references. Only 28 of 98 definitions (28.6%) have a supported dependency closure in the synthetic star. Nine of these 28 call other measures.
* **Executed** requires two native requests per target, one grouping by entity and one by day, with neither definition nor runtime errors. A legitimate BLANK counts as an execution. Six prior-quarter or dependent performance measures returned BLANK in all four cells because the short calendar supplies no preceding quarter. Their behavior on historical data remains untested.
* **Rule + input** requires an explicit grouping-invariance declaration and a comparable population with visible facts in every retained table. We chose 18 direct sums and the difference between units in and units out. Each target received both declared comparisons. The other nine received execution checks only. All 19 declared targets agreed, and each produced two distinct outputs across the two layouts. Changing the synthetic ledger between layouts means output variation alone says nothing about grouping effects.

The initial smoke run assigned zero to several monetary inputs. We revised the development fixture to supply distinct positive numeric values for unhinted non-key fact fields, then repeated the census using both axes. The recordings contain this final exploratory protocol. Execution on synthetic data establishes neither agreement with the original AdventureWorks databases nor business correctness. Those databases were never connected.

### Unsupported targets

The [per-measure inventory](inventory.csv) includes direct edges, ordered dependencies, fields, retained relationships, warnings and reasons. A target can inherit multiple blockers. In these files the 70 excluded targets each have one recorded reason category.

| Recorded reason | Targets | Example or boundary |
|---|---:|---|
| Missing table | 24 | Expressions refer to `'Date'[Date]` in a model whose calendar is named `DimDate`. No alias was inferred. |
| Calculated column | 22 | Gross profit and inventory value depend on calculated columns outside the physical projection. |
| Unsupported target home | 12 | Targets are stored on dimension tables. The live candidate requires a fact home. |
| Ambiguous reference | 6 | An unqualified field occurs in multiple physical tables outside the tested binding case. |
| Calculation group | 3 | The model contains a calculation group. The importer declines to assume its effect is absent. |
| Unsupported star | 2 | Multiple possible axis pairs remain. |
| Outside the selected star | 1 | A required table cannot be represented in the projected two-axis model. |

The projection assumes no external slicers on omitted one-way lookup dimensions. Integer entity keys used only for joins receive synthetic text labels. Direct numeric use of such keys, model security filters, unsupported relationship paths and calculated table dependencies block reconstruction. Fixed-point inputs use Tabular currency with at most four fractional digits. The generic schema draft remains available for manual exploration and has no fidelity guarantee.

## Offline verification

```sh
python studies/context-generalization/fidelity/verify_models.py --check
python lab.py probe --replay-model studies/context-generalization/fidelity/AdventureWorks.bim.zip
```

The [digests](digests.json) pin four archives. Public recordings include the DAX catalog and metadata needed to reconstruct the graph, synthetic input recipe, opted-in target names, source file hash, native receipts and verdicts. They exclude original files, connection strings, M expressions and role filter text. The verifier rebuilds dependency edges and native requests, checks every receipt against its request digest and reproduces the CSV. The [retail archive](retail.zip) also preserves the paired model check and the negative control.

For a new local run, see the [model audit commands](../../../docs/README.md#inspect-dependencies-and-measure-coverage). To rerun the complete retail comparison, use `python studies/context-generalization/fidelity/verify_models.py --capture-retail runs/new-retail.zip` with local Power BI Desktop and a fresh destination.
