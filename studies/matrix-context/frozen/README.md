# Date fields and gross margin

Using the date from the sales table, one Qwen draft calculated **3 of 28** matrix cells correctly. Grouping the same sales by the date dimension raised that count to **17 of 28**. All four ledgers still had an incorrect subtotal or grand total. The archived Phi response passed 28/28 with either field. These observations describe one response from each model. [Paper](../../papers/archive/en/date-axis-study.pdf) · [Results by ledger and level](REPORT.md) · [Interactive Huai Street example](https://brandon672.github.io/dax-counterexamples/huai-street/)

![Switching the date field adds three, two, six and three correct Qwen cells on the four ledgers.](matrix-results.png)

## Replay

From the repository root, run these commands with Python 3.11 or later. Use a new output directory.

```console
python studies/matrix-context/frozen/generate.py --check
python studies/matrix-context/frozen/study.py replay --out runs/date-axis-replay
```

The replay reconstructs 32 configurations from eight native recordings. Read `REPORT.md` for the paired counts or `evaluations/weights-qwen.json` for the sales, date visibility, subtotal flags, reference values and candidate result behind each Huai Street cell. [Recording manifest](evidence/manifest.json)

## Methods

The experiment reused two archived task 07 expressions whose earlier performance was known. The four new ledgers and response hashes were frozen before their first native evaluation. A second commit fixed the runner, scoring rules and treatment of missing observations. [Input freeze](https://github.com/brandon672/dax-counterexamples/blob/cf5436df50c608186c7d79811f3432bdab594ebe/studies/matrix-context/frozen/PROTOCOL.md) · [Scoring freeze](https://github.com/brandon672/dax-counterexamples/commit/3e2d96c4e6f74f454cb0cfe65411767ca14929d4)

| Ledger | Sales | Store-days with sales | Store subtotals | Grand totals | Store-days without sales |
| --- | ---: | ---: | ---: | ---: | ---: |
| Unequal daily revenue (`weights`) | 4 | 3 | 1 | 1 | 28 |
| Zero revenue and break-even (`zero-cost`) | 5 | 4 | 2 | 1 | 56 |
| Shared trading dates (`cross-store`) | 7 | 6 | 3 | 1 | 177 |
| Gaps between trading months (`sparse`) | 3 | 3 | 2 | 1 | 175 |

The [generator](generate.py) used seed 20261202 to shift each template's dates and rescale revenue and cost together on each row. Nineteen sales produced 28 distinct coordinates. Two measures, two date fields and two query types yielded 224 possible judgments. The 436 store-days without sales were outside coverage. [Inputs and hashes](protocol.json)

The native engine grouped by `Sales[SaleDate]` or `D[Date]` in a matrix query using `SUMMARIZECOLUMNS` and `ROLLUPADDISSUBTOTAL`. For each field it also evaluated scalar queries over the same members. Comparisons matched ledger, response, store, date, subtotal flags and transaction IDs. The reference margin is total revenue less total cost, divided by total revenue. A zero denominator returns BLANK. Independent Python and native DAX references had to agree within absolute and relative tolerances of 1e−8.

Three comparisons were fixed before observing these runs. First, change the date field within each query type and count which cells gained or lost a match. Second, inspect the totals of each measure–ledger pair whose scheduled store-days all passed. Third, hold the field fixed and check whether a grouped query revealed a failure absent from its matched scalar query. A candidate evaluation error counts as a failure. A missing or duplicate row, incompatible engine, query or definition failure, or mismatched reference or transaction set prevents a paired judgment. The report identifies exclusions and unresolved totals.

The three Huai Street trading days and their total were selected as a worked example before the run. The separate [Power BI Desktop capture](../desktop/README.md) covers a six-transaction engineering ledger.

<details><summary>Run on a fresh native engine</summary>

Use Windows with Power BI Desktop Tabular 17.0.83.18. The scorer treats an engine version mismatch as an invalid observation. Use separate output directories to collect results and to replay them.

```console
python studies/matrix-context/frozen/study.py run --out runs/date-axis-live
python studies/matrix-context/frozen/study.py replay --evidence runs/date-axis-live/evidence --out runs/date-axis-live-replay
```

To redraw the figure, run `python studies/matrix-context/frozen/plot.py` with Matplotlib installed.

</details>
