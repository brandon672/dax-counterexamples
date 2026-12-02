# Gross margin by date field and query type

Each archived measure ran on four synthetic ledgers, grouped by either the sales date or the date dimension. A grouped matrix and a scalar query used the same members in each layout. The archive covers 32 of 32 configurations. The ledgers used seed 20261202 and the measures ran on Tabular 17.0.83.18.

## Ledger coverage

| Ledger | Design | Transactions | Stores | Calendar days | Store-days with sales | Store-days outside scoring | Expected cells per configuration |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| weights | Unequal daily revenue | 4 | 1 | 31 | 3 | 28 | 5 |
| zero-cost | Zero revenue with costs | 5 | 2 | 30 | 4 | 56 | 7 |
| cross-store | Overlapping stores across months | 7 | 3 | 61 | 6 | 177 | 10 |
| sparse | An intervening month with no sales | 3 | 2 | 89 | 3 | 175 | 6 |

## Changing the date field

Each row compares `Sales[SaleDate]` (left) with `D[Date]` (right). A pair must match on store, date, both subtotal flags and the set of transaction IDs. Scoring also requires agreement between the business calculation and the native reference measure. A candidate evaluation error is a failed cell with no comparable numeric value. BLANK and zero are distinct.

| Comparison | Both passed | Left only passed | Right only passed | Both failed | Paired / expected | Excluded | Different results / comparable values | Measures that changed status / measures compared |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Scalar | 31 | 0 | 14 | 11 | 56/56 | 0 | 14/56 | 1/2 (qwen) |
| Grouped matrix | 31 | 0 | 14 | 11 | 56/56 | 0 | 14/56 | 1/2 (qwen) |

## When every store-day passes

The unit here is one measure on one ledger. A pair is eligible when all scheduled store-days pass and at least one subtotal or grand total can be scored. One failing total establishes a failure. A pair with only passing totals and at least one unscored total remains unresolved.

| Date field | Query | Pairs | Eligible | At least one wrong total | All totals passed | Eligible, unresolved | Detail failed | Detail unverified | No scored totals |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Sales[SaleDate] | Scalar | 8 | 4 | 0 | 4 | 0 | 4 | 0 | 0 |
| Sales[SaleDate] | Grouped matrix | 8 | 4 | 0 | 4 | 0 | 4 | 0 | 0 |
| D[Date] | Scalar | 8 | 8 | 4 | 4 | 0 | 0 | 0 | 0 |
| D[Date] | Grouped matrix | 8 | 8 | 4 | 4 | 0 | 0 | 0 | 0 |

## Scalar vs. grouped matrix with the same date field

Each row compares scalar queries (left) with the grouped matrix (right). A left-only pass identifies a cell whose scalar result was correct and whose matrix result failed.

| Comparison | Both passed | Left only passed | Right only passed | Both failed | Paired / expected | Excluded | Different results / comparable values | Measures that changed status / measures compared |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Sales[SaleDate] | 31 | 0 | 0 | 25 | 56/56 | 0 | 0/56 | 0/2 (none) |
| D[Date] | 45 | 0 | 0 | 11 | 56/56 | 0 | 0/56 | 0/2 (none) |

The table tracks measures that passed the original benchmark. A new matrix failure requires a pass on every new scalar cell and a failure on at least one matched matrix cell.

| Previously passed | With comparable cells | Newly failing in matrix | Unresolved |
| ---: | ---: | ---: | ---: |
| 1 | 1 | 0 | 0 |

For `phi`, the finding was **no additional failure in the grouped matrix**.

## Counts by ledger, measure and level

Fractions give correct cells over scored cells. A store-day with no sales is outside the scoring domain. Missing rows, extra rows, query failures and reference discrepancies are listed separately.

| Ledger | Measure | Date field | Query | Store-day | Store subtotal | Grand total | Correct / scored | Expected | Unscored or extra rows |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| weights | qwen | Sales[SaleDate] | Scalar | 0/3 | 0/1 | 0/1 | 0/5 | 5 | none |
| weights | qwen | Sales[SaleDate] | Grouped matrix | 0/3 | 0/1 | 0/1 | 0/5 | 5 | none |
| weights | qwen | D[Date] | Scalar | 3/3 | 0/1 | 0/1 | 3/5 | 5 | none |
| weights | qwen | D[Date] | Grouped matrix | 3/3 | 0/1 | 0/1 | 3/5 | 5 | none |
| weights | phi | Sales[SaleDate] | Scalar | 3/3 | 1/1 | 1/1 | 5/5 | 5 | none |
| weights | phi | Sales[SaleDate] | Grouped matrix | 3/3 | 1/1 | 1/1 | 5/5 | 5 | none |
| weights | phi | D[Date] | Scalar | 3/3 | 1/1 | 1/1 | 5/5 | 5 | none |
| weights | phi | D[Date] | Grouped matrix | 3/3 | 1/1 | 1/1 | 5/5 | 5 | none |
| zero-cost | qwen | Sales[SaleDate] | Scalar | 2/4 | 1/2 | 0/1 | 3/7 | 7 | none |
| zero-cost | qwen | Sales[SaleDate] | Grouped matrix | 2/4 | 1/2 | 0/1 | 3/7 | 7 | none |
| zero-cost | qwen | D[Date] | Scalar | 4/4 | 1/2 | 0/1 | 5/7 | 7 | none |
| zero-cost | qwen | D[Date] | Grouped matrix | 4/4 | 1/2 | 0/1 | 5/7 | 7 | none |
| zero-cost | phi | Sales[SaleDate] | Scalar | 4/4 | 2/2 | 1/1 | 7/7 | 7 | none |
| zero-cost | phi | Sales[SaleDate] | Grouped matrix | 4/4 | 2/2 | 1/1 | 7/7 | 7 | none |
| zero-cost | phi | D[Date] | Scalar | 4/4 | 2/2 | 1/1 | 7/7 | 7 | none |
| zero-cost | phi | D[Date] | Grouped matrix | 4/4 | 2/2 | 1/1 | 7/7 | 7 | none |
| cross-store | qwen | Sales[SaleDate] | Scalar | 0/6 | 0/3 | 0/1 | 0/10 | 10 | none |
| cross-store | qwen | Sales[SaleDate] | Grouped matrix | 0/6 | 0/3 | 0/1 | 0/10 | 10 | none |
| cross-store | qwen | D[Date] | Scalar | 6/6 | 0/3 | 0/1 | 6/10 | 10 | none |
| cross-store | qwen | D[Date] | Grouped matrix | 6/6 | 0/3 | 0/1 | 6/10 | 10 | none |
| cross-store | phi | Sales[SaleDate] | Scalar | 6/6 | 3/3 | 1/1 | 10/10 | 10 | none |
| cross-store | phi | Sales[SaleDate] | Grouped matrix | 6/6 | 3/3 | 1/1 | 10/10 | 10 | none |
| cross-store | phi | D[Date] | Scalar | 6/6 | 3/3 | 1/1 | 10/10 | 10 | none |
| cross-store | phi | D[Date] | Grouped matrix | 6/6 | 3/3 | 1/1 | 10/10 | 10 | none |
| sparse | qwen | Sales[SaleDate] | Scalar | 0/3 | 0/2 | 0/1 | 0/6 | 6 | none |
| sparse | qwen | Sales[SaleDate] | Grouped matrix | 0/3 | 0/2 | 0/1 | 0/6 | 6 | none |
| sparse | qwen | D[Date] | Scalar | 3/3 | 0/2 | 0/1 | 3/6 | 6 | none |
| sparse | qwen | D[Date] | Grouped matrix | 3/3 | 0/2 | 0/1 | 3/6 | 6 | none |
| sparse | phi | Sales[SaleDate] | Scalar | 3/3 | 2/2 | 1/1 | 6/6 | 6 | none |
| sparse | phi | Sales[SaleDate] | Grouped matrix | 3/3 | 2/2 | 1/1 | 6/6 | 6 | none |
| sparse | phi | D[Date] | Scalar | 3/3 | 2/2 | 1/1 | 6/6 | 6 | none |
| sparse | phi | D[Date] | Grouped matrix | 3/3 | 2/2 | 1/1 | 6/6 | 6 | none |

A measure appears in many cells of these four ledgers. The cell counts describe two archived expressions on one engine version. [Native records and input hashes](evidence/manifest.json)
