# Reducing an incorrect DAX total to its source rows

The returning-buyer measure from GPT-4.1 mini counts one buyer correctly in Cedar and zero in Juniper, then returns zero across the two stores. Three transactions suffice to reproduce the error. The closing-balance measure from Qwen fails differently. Its two account subtotals already return BLANK on the original ledger. The same reducer can preserve that failure when asked to keep the recorded subtotal errors.

## Native results

All four runs used Power BI Desktop Tabular 17.0.83.18. Each row in the table represents a fresh engine process and one persistent catalog connection. Elapsed time includes engine startup, refreshes, search, single-deletion certification and shutdown. Native evaluations count distinct candidate ledgers actually sent to Tabular. Each evaluation ran one grouped matrix query.

| Case and method | Source rows | Final rows | Original total, expected → returned | Final total, expected → returned | Native evaluations | Elapsed |
|---|---:|---:|---|---|---:|---:|
| A · frozen held-out returning buyers, ddmin | 10 | 3 | 2 → 0 | 1 → 0 | 17 | 11.741 s |
| B · constructed returning buyers, ddmin | 28 | 3 | 2 → 0 | 1 → 0 | 19 | 12.619 s |
| B · same input and order, sequential deletion | 28 | 3 | 2 → 0 | 1 → 0 | 29 | 17.040 s |
| C · Qwen A closing balance, historical signature | 9 | 2 | 155 → BLANK | 86 → BLANK | 3 | 5.778 s |

### A · Which three transactions are necessary?

The starting ledger is `holdout-a` for task 07. The measure comes from the recorded first answer of `gpt-4.1-mini-2025-04-14`. It uses `SELECTEDVALUE(E[Entity])` to filter current purchases to one store. At the grand total two stores are in scope, the single-store expression returns BLANK, and no purchase matches that filter. [Source study](../cross-model/README.md#closing-the-model-comparison)

| Line ID | Store | Date | Buyer | What it establishes |
|---:|---|---|---|---|
| 2 | Cedar | 2026-01-25 | J | J purchased before the selected period. |
| 3 | Juniper | 2026-01-28 | A | A second store has an in-period purchase. A has no earlier purchase. |
| 10 | Cedar | 2026-01-30 | J | J purchased again in the selected period. |

Cedar’s subtotal is 1 and Juniper’s is 0. The candidate returns both correctly, as well as both occupied daily cells. At the grand total it returns 0 where the reference counts J once.

| Single row removed from the three-row witness | What remains | Why the predicate fails |
|---|---|---|
| 2 | Juniper 3 and Cedar 10 | Both stores remain represented. Native reference and candidate now both return 0. |
| 3 | Cedar 2 and 10 | Only Cedar has an in-period purchase. |
| 10 | Cedar 2 and Juniper 3 | Only Juniper has an in-period purchase. Cedar 2 predates the period. |

An entity counts as represented when it has at least one surviving fact in the selected period. A history row alone cannot supply the second store. The date dimension and chosen period stay fixed, so deleting an early purchase cannot move the definition of “returning.” For each surviving in-period entity-day we verify its fact IDs, row count, date scope, native reference and candidate. We also verify every represented subtotal, including zero, and the overall total. This allows the number of checked details to fall as rows are removed.

### B · Cost of finding the witness

We added 18 one-visit buyers to the original ten transactions, cycled them across the two stores and the five existing calendar dates, and sorted by date and line ID. This is a constructed stress ledger for the frozen formula. Each strategy started with the same input, row order and empty cache. Sequential deletion revisits retained rows until a full pass makes no change.

| Method | Candidate visits including cache hits | Distinct row subsets | Rejected for entity count before Tabular | Native evaluations | Final line IDs |
|---|---:|---:|---:|---:|---|
| ddmin | 66 | 40 | 21 | 19 | 1, 4, 18 |
| Sequential deletion | 35 | 31 | 2 | 29 | 2, 10, 25 |

Here ddmin examined more distinct subsets. Many small partitions could be rejected by counting represented stores. It needed ten fewer native evaluations and about 4.42 fewer seconds in this paired run. Both results are 1-minimal for the same predicate. The different line IDs show that a ledger can contain multiple witnesses. The timing describes one paired run, with no estimate of run-to-run variation.

### C · Why the strict predicate rejects the original closing balance

Qwen A chose the last date on the calendar, March 31, 2025. The ledger contains no snapshot on that date. It returned BLANK for the A01 and B02 subtotals, whose references are 94 and 61, and for the grand total, whose reference is 155. Deleting rows cannot introduce a March 31 snapshot. Every represented account still has a numeric reference for its latest surviving snapshot. As a result, no subset of this ledger with two represented accounts can have all subtotals correct. We enumerated all 512 row subsets in Python. The same argument applies to all 392 that still represent two accounts. [Original ledger and formula](../account-balance/README.md)

The archive records the strict starting verdict as `subtotal_mismatch`. A separately labeled run requires every occupied detail to agree, each represented account’s numeric subtotal to come back BLANK, and the positive grand total to come back BLANK. Under that historical predicate, ddmin retained snapshot 103 (A01, 94) and snapshot 104 (B02, −8). The reference total is now 86. Deleting 103 leaves only B02 and deleting 104 leaves only A01. Both deletions fail the two-account requirement. The strict and historical decisions use the same candidate measure, period and native observations.

## Run and audit

From the repository root, replay the [archived experiment](evidence.zip) with Python. Replay needs the checkout's source studies and Python standard library. It recomputes each independent Python reference, the failure predicate, the subset search, cache decisions and the single-deletion certificate from the recorded native results.

```console
python lab.py minimize
python lab.py minimize replay --case A
```

To run the experiment again, use 64-bit Windows PowerShell and an installed Power BI Desktop. The default output goes to `runs/minimize/<case>/evidence.zip`. Each strategy opens its own local Tabular process. Within that process the runner updates the physical fact rows and refreshes the model, which also removes deleted rows from expressions that clear filters.

```console
python lab.py minimize run --case B
python lab.py minimize replay --case B --archive runs/minimize/B/evidence.zip
```

The ZIP has one JSON record per run and a checksum manifest. Each run contains its source input, untouched formula and reference, native receipts, every round's candidate sets and their verdicts, timing, and each final one-row deletion. A structural rejection records the reason and represented entities. A matching ledger must execute successfully, have two represented entities and retain the requested total mismatch. **1-minimal** means that removing any single remaining fact row loses the signature. The certificate applies to fact rows with the formula, dimensions and reporting period fixed.

The row-search function accepts an ordered sequence of row IDs and a batch verdict callback. Cases supply their request matrix, reference calculation and requested output class. A new adapter can use the same partition search and final certificate. [Search algorithm](../../src/ddmin.py) · [Case adapters and predicates](../../src/minimize_cases.py) · [Native session](../../src/minimize_native.py)

### Single-store deletions in the interactive witness

The reduction skipped two subsets because only one store had transactions in the reporting period. A supplementary Tabular session evaluated both subsets with the original store and date filters. Removing line 3 leaves Cedar's returning buyer and yields a grand total of 1 in the reference and 0 in the model. Removing line 10 leaves Juniper's new buyer and yields 0 in both. The unoccupied store has no subtotal row in the native matrix. Both deletions still fail the original two-store requirement. [Requests and engine results](single-store.json)

```console
python studies/minimization/single_store.py replay
python studies/minimization/single_store.py capture --out runs/minimize/A/single-store.json
```
