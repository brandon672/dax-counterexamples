# A date field can change a DAX result

DAX Counterexample Lab · Gross margin, Task 07 · Four frozen ledgers · 2 December 2026

At the Huai Street store, a Qwen measure returned the correct gross margin on each trading day, then returned BLANK for the month. Changing a single field in the matrix explains how the daily figures came to look right. The sale date on the fact table and the corresponding date on the date dimension group the same transactions but can give a measure different filter contexts.

## Two measures, four new ledgers

The study reused one gross-margin draft from Qwen2.5-Coder-7B-Instruct and one from Phi-4-mini-instruct. A preliminary example motivated the comparison. Before native execution, commit `b39d71d` fixed the four new ledgers, generation seed 20261202, candidate hashes and research questions. Commit `476e418` fixed the runner and scoring code. The ledgers cover unequal sales weights, cost without revenue, transactions across stores and dates, and a whole month with no sales. [Frozen protocol](https://github.com/brandon672/dax-counterexamples/tree/cf5436d/studies/matrix-context/frozen) · [Scoring implementation](https://github.com/brandon672/dax-counterexamples/commit/3e2d96c)

The 19 transactions give 16 occupied store-days, eight store subtotals and four grand totals. The continuous calendars contain a further 436 store-days without transactions outside the scoring domain. For each draft and ledger, the engine evaluated both date fields in a grouped matrix and in single-cell queries filtered on the same fields. All 32 configurations returned complete evidence, with 224 scored observations in total. The scorer matched store, day, subtotal flags and transaction IDs.

The expected margin at each coordinate is total gross profit divided by total revenue, with BLANK for zero revenue. Python recomputed each answer from the transactions, and a reference DAX measure ran on Power BI Desktop Tabular 17.0.83.18. Agreement was required, using absolute and relative tolerances of 1e−8 and scoring BLANK separately from zero.

| Matrix result | Group by sales date | Group by date dimension |
| --- | ---: | ---: |
| Qwen draft, correct cells | 3/28 | 17/28 |
| Phi draft, correct cells | 28/28 | 28/28 |
| Draft–ledger pairs with all daily detail correct | 4/8 | 8/8 |
| Pairs with a failing total among those with all detail correct | 0/4 | 4/8 |

All 14 cells that changed from incorrect to correct were Qwen store-days. Across the two drafts, 31 paired coordinates passed under both fields and 11 failed under both. None changed from correct to incorrect. Each Qwen ledger still had at least one failing subtotal or grand total under the date-dimension grouping.

---

## Why the Huai Street total is blank

The protocol designated this ledger, `weights`, as the worked example before execution. The store traded on three days. Both sales on March 8 broke even. March 12 accounted for 210 of the 242 in monthly sales.

| March 2024 | Sale IDs | Revenue | Cost | Expected margin | Qwen, sales date | Qwen, date dimension |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| March 8 | 1001, 1002 | 16 | 16 | 0.00% | BLANK | 0.00% |
| March 12 | 1003 | 210 | 84 | 60.00% | BLANK | 60.00% |
| March 19 | 1004 | 16 | 20 | −25.00% | BLANK | −25.00% |
| Grand total | All four | 242 | 120 | 50.41% | BLANK | BLANK |

Monthly gross profit is 242 − 120 = 122, so the margin is 122/242, or 50.41%. Giving the three daily percentages equal weight would yield 11.67%. The store subtotal covers the same four transactions as the company total in this one-store ledger. Qwen returned BLANK at both levels under both date fields.

Qwen's expression calls `SELECTEDVALUE(D[Date])`. The relationship filters sales from the date dimension in one direction. When the matrix groups by the sales date, the date dimension still exposes all 31 dates of March in each daily cell. Grouping by the dimension's own date narrows that visible set to one date, and the daily results become correct. The grand total exposes all 31 dates under either grouping. With more than one visible value and no alternate result specified, `SELECTEDVALUE` returns BLANK. [Microsoft's function reference](https://learn.microsoft.com/en-us/dax/selectedvalue-function-dax) · [Native observations](https://github.com/brandon672/dax-counterexamples/tree/v1.6.0/studies/matrix-context/frozen/evidence)

## Did grouping itself expose more errors?

Holding the date field fixed, the grouped matrix and the corresponding single-cell queries returned identical numbers and blanks at all 56 paired coordinates for each field. Only the Phi draft had passed the earlier suite in full. It passed all the single-cell and grouped checks here. These runs measure two formulas repeatedly on four designed ledgers. The earlier visual check in Power BI Desktop used a different six-sale ledger.

Replay the eight archived engine runs from the repository root using Python 3.11 or later. The output directory must be new. The original prompts and evidence retain their recorded language. Codex prepared this English edition from the frozen study.

```console
python studies/matrix-context/frozen/study.py replay --out runs/matrix-study-replay
```
