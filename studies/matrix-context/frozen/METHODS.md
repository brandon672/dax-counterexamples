# Matching report cells across two date fields

A gross-margin measure can return a different number when the report author switches the date field on the matrix, even for the same store-day and the same sales. This study crossed two date fields with two query types and tracked each cell back to its transaction IDs. The experiment reused the Qwen and Phi responses to task 07 from the original benchmark. Their earlier performance was known. The four new ledgers, the response IDs and their hashes were frozen before the first native run on these ledgers. A second commit fixed the runner and scoring rules. [Original protocol in Chinese](https://github.com/brandon672/dax-counterexamples/blob/b39d71de37705b29e7b66da0a10f8b55bda0ab99/studies/matrix-context/frozen/PROTOCOL.md) · [Scoring freeze](https://github.com/brandon672/dax-counterexamples/commit/476e4184433d6b6d735f0d7d0fbffec016fcb80b)

## Matched transactions

For each cell, gross margin equals total revenue less total cost, divided by total revenue. If revenue sums to zero, the result is BLANK. An independent Python calculation and a native reference measure must agree. Numeric checks use relative and absolute tolerances of 1e-8 and distinguish BLANK from zero.

The sales table and the continuous date table use an active relationship that filters sales in one direction. The study grouped first by `Sales[SaleDate]` and then by `D[Date]`. For each field it ran a native matrix query with `SUMMARIZECOLUMNS` and `ROLLUPADDISSUBTOTAL`, plus scalar queries filtered to the same members. The engine was Power BI Desktop Tabular 17.0.83.18. Each comparison matched the ledger, response, store, date, subtotal flags and transaction ID set. The evidence retains visible date counts and hierarchy scope as well as the values. [Native observations](evidence/manifest.json) · [Baseline implementation](https://github.com/brandon672/dax-counterexamples/tree/c5651b753d1a89ed456286da5cc7a56595be0b2e)

## The four ledgers

| Ledger | Sales pattern | Transactions | Store-days with sales | Store subtotals | Grand totals | Store-days without sales |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `weights` | One store with unequal revenue on break-even, profitable and loss-making days | 4 | 3 | 1 | 1 | 28 |
| `zero-cost` | One store incurred costs with zero revenue. A second broke even on one day and earned a profit on another. | 5 | 4 | 2 | 1 | 56 |
| `cross-store` | Three stores with shared trading dates on either side of a month boundary | 7 | 6 | 3 | 1 | 177 |
| `sparse` | Two stores traded across months, with no transactions in the intervening month | 3 | 3 | 2 | 1 | 175 |

The generator uses master seed 20261202, shifts the dates and multiplies each row's revenue and cost by the same randomly selected integer. The templates fix the spacing between dates, store membership and profit or loss patterns. In total, 19 transactions produce 28 distinct ledger coordinates. Scoring each under two measures, two date fields and two query types gives 224 possible cell judgments in 32 configurations. The 436 store-days without sales are recorded as outside coverage. There is no expected zero attached to them. [Generator](generate.py) · [Ledger inputs and hashes](protocol.json)

## Three prespecified comparisons

1. **Change the date field.** Within each query type, pair the result on the transaction date with the result on the date dimension. Count a pass on both, a fail on both and changes in either direction. Also count actual value changes among pairs with comparable numeric or BLANK results. The earlier example suggested some Qwen store-days might improve and Phi's results might stay stable.
2. **Check totals after store-days pass.** For each date field and query type, admit a measure–ledger pair when every scheduled store-day passes and at least one subtotal or grand total can be scored. A wrong total establishes a failure. If the observed totals all pass but some totals are missing, the pair remains unresolved.
3. **Change query type while holding the field fixed.** Pair scalar and grouped results and count changes in each direction. The Phi measure had passed the original suite. It would count as newly failing in the matrix only if it passed all new scalar cells and failed a matched cell under grouping. A change caused by selecting a different date field belongs to the first comparison.

The project selected the three Huai Street trading days and their grand total for the worked example before looking at the results. Earlier three- and six-transaction engineering examples have their own records. The new study's denominator uses only the four frozen ledgers. [Huai Street example](../../../docs/huai-street/README.md)

## Failure and scope

A cell with an attributable candidate evaluation error fails. A missing or duplicate row, a missing observation, a query or definition failure, a mismatched reference value, or a transaction mismatch prevents a paired judgment. The report gives the expected and observed denominators, exclusions and out-of-domain rows. The protocol called for all scheduled configurations to be run or logged as missing. An infrastructure retry required a distinct run directory and a record of the reason and adopted run.

The study uses one archived response per model. Its comparisons describe those two expressions across the same four ledgers. Multiple cell judgments from the same formula cannot support a model ranking or a population significance test. [Paired results](REPORT.md)
