# Reducing an incorrect DAX total to its source rows

A reduction is useful only if the smaller ledger still explains the original error. For GPT-4.1 mini, three transactions suffice to show how a measure can count one returning buyer in Cedar and zero in Juniper, yet return zero across both stores. Requiring correct subtotals isolates that particular failure. Qwen’s closing-balance measure, however, already returns BLANK for both accounts, so the same reducer needs a different condition to preserve what went wrong.

## Native results

For each of the four runs, we started a fresh Power BI Desktop Tabular 17.0.83.18 process and kept one catalog connection open throughout the search. Native evaluations count the distinct candidate ledgers that reached Tabular, each requiring one grouped matrix query. Elapsed time includes engine startup, refreshes, search, single-deletion certification and shutdown.

| Case and method | Source rows | Final rows | Original total, expected → returned | Final total, expected → returned | Native evaluations | Elapsed |
|---|---:|---:|---|---|---:|---:|
| A · frozen held-out returning buyers, ddmin | 10 | 3 | 2 → 0 | 1 → 0 | 17 | 11.741 s |
| B · constructed returning buyers, ddmin | 28 | 3 | 2 → 0 | 1 → 0 | 19 | 12.619 s |
| B · same input and order, sequential deletion | 28 | 3 | 2 → 0 | 1 → 0 | 29 | 17.040 s |
| C · Qwen A closing balance, historical signature | 9 | 2 | 155 → BLANK | 86 → BLANK | 3 | 5.778 s |

### A · Which three transactions are necessary?

On task 07, the first answer from `gpt-4.1-mini-2025-04-14` filters current purchases to the store identified by `SELECTEDVALUE(E[Entity])`. That works within a single store. At the grand total, however, the expression returns BLANK because two stores are in scope, leaving no purchases that match the filter. Starting from `holdout-a`, we looked for the transactions needed to reproduce this discrepancy. [Source study](../cross-model/README.md#closing-the-model-comparison)

| Line ID | Store | Date | Buyer | What it establishes |
|---:|---|---|---|---|
| 2 | Cedar | 2026-01-25 | J | J purchased before the selected period. |
| 3 | Juniper | 2026-01-28 | A | A second store has an in-period purchase. A has no earlier purchase. |
| 10 | Cedar | 2026-01-30 | J | J purchased again in the selected period. |

Cedar’s subtotal is 1 and Juniper’s is 0, and the draft gets both subtotals and both occupied daily cells right. At the grand total the reference counts J once, but the draft returns 0. Each row plays a different role in sustaining that contrast.

| Single row removed from the three-row witness | What remains | Why the predicate fails |
|---|---|---|
| 2 | Juniper 3 and Cedar 10 | Both stores remain represented. Native reference and candidate now both return 0. |
| 3 | Cedar 2 and 10 | Only Cedar has an in-period purchase. |
| 10 | Cedar 2 and Juniper 3 | Only Juniper has an in-period purchase. Cedar 2 predates the period. |

A store counts as represented only if it retains a fact in the reporting period, so an earlier purchase alone cannot supply the second store. The date dimension and selection stay fixed throughout the search. Otherwise, deleting an early purchase could also change what it means to be a returning buyer.

As rows disappear, fewer store-days need checking. For every surviving in-period store-day, we verify the fact IDs, row count, date scope and values from the native reference and candidate. The check extends to every represented subtotal, including zero, and to the grand total.

### B · Cost of finding the witness

To see how the search cost changed on a larger ledger, we added 18 one-visit buyers to the original ten transactions. We cycled them across the two stores and five existing calendar dates, then sorted the result by date and line ID. Both strategies received the same ordered rows and frozen formula, each starting with an empty cache. Sequential deletion revisited retained rows until a full pass made no change.

| Method | Candidate visits including cache hits | Distinct row subsets | Rejected for entity count before Tabular | Native evaluations | Final line IDs |
|---|---:|---:|---:|---:|---|
| ddmin | 66 | 40 | 21 | 19 | 1, 4, 18 |
| Sequential deletion | 35 | 31 | 2 | 29 | 2, 10, 25 |

Although ddmin examined more distinct subsets, a simple count of represented stores ruled out many small partitions before the engine had to run. This saved ten native evaluations and about 4.42 seconds in the paired run. The two strategies retained different line IDs, yet each result was 1-minimal for the same failure condition. A single paired run gives no estimate of timing variation across runs.

### C · Why the strict predicate rejects the original closing balance

Qwen A took the last calendar date, March 31, 2025, as the reporting date for both accounts. Since neither account reported that day, the measure returned BLANK at both subtotals and at the grand total. The reference used each account’s last available snapshot, giving 94 for A01 and 61 for B02, or 155 overall.

Deleting rows cannot introduce a March 31 snapshot. As long as an account remains represented, its latest surviving snapshot still gives a numeric subtotal in the reference. We enumerated all 512 row subsets in Python and found 392 with both accounts represented, each of which fails the strict subtotal check for this reason. [Original ledger and formula](../account-balance/README.md)

The archive therefore records `subtotal_mismatch` at the start of the strict run. A separate historical predicate requires correct occupied details but preserves BLANK at each numeric account subtotal and at the positive grand total. Both verdicts use the same candidate, reporting period and native observations.

Under the historical predicate, ddmin retained snapshot 103 (A01, 94) and snapshot 104 (B02, −8), leaving a reference total of 86. Deleting 103 leaves only B02, while deleting 104 leaves only A01. Either deletion breaks the two-account requirement.

## Run and audit

With the checkout’s source studies and the Python standard library, you can replay the entire [archived experiment](evidence.zip) or inspect one case. Both commands run from the repository root and reconstruct the independent Python references, failure predicates, subset searches, cache decisions and single-deletion certificates from recorded engine results.

```console
python lab.py minimize
python lab.py minimize replay --case A
```

A fresh run requires 64-bit Windows PowerShell and Power BI Desktop, with results written by default to `runs/minimize/<case>/evidence.zip`. Each strategy opens its own local Tabular process. Because a DAX measure can clear filters, the runner changes the physical fact rows and refreshes the model so that a deleted row really is absent.

```console
python lab.py minimize run --case B
python lab.py minimize replay --case B --archive runs/minimize/B/evidence.zip
```

The ZIP pairs a checksum manifest with one JSON record per run. Each record includes the input, unchanged formula and reference, native receipts, timing, every round’s candidate sets and verdicts, and each final one-row deletion. When a structural check rules out a subset, the record identifies the represented entities and explains the rejection.

To qualify as a witness, a ledger must execute successfully, represent two entities and preserve the requested total mismatch under the case predicate. A witness is **1-minimal** if deleting any single remaining fact row loses that failure, with the formula, dimensions and reporting period fixed.

The search takes an ordered list of row IDs and a callback that evaluates candidate subsets in batches. A new case can reuse the same partition search and final certificate by supplying its own request matrix, reference calculation and required output class.

[Search algorithm](../../src/ddmin.py) · [Case adapters and predicates](../../src/minimize_cases.py) · [Native session](../../src/minimize_native.py)

### Single-store deletions in the interactive witness

The reducer skipped two subsets because each left only one store with a purchase in the reporting period. To see what the measure would display anyway, we evaluated both in a supplementary Tabular session with the original store and date filters.

Removing line 3 leaves Cedar’s returning buyer, yet Juniper remains visible in the dimension. The grand total is 1 in the reference and 0 in the model. Removing line 10 leaves only Juniper’s new buyer in the period, so both measures return 0. In each case the native matrix omits the unoccupied store’s subtotal, and neither deletion meets the original two-store requirement. [Requests and engine results](single-store.json)

```console
python studies/minimization/single_store.py replay
python studies/minimization/single_store.py capture --out runs/minimize/A/single-store.json
```
