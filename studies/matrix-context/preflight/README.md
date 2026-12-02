# Three sales and two ways to group by date

Two archived task 07 measures were evaluated on a three-sale ledger with Tabular 17.0.83.18. The east store's daily margins were 10% and 50%, giving a weighted subtotal of 40%. The west store incurred cost of 20 with zero revenue and had a BLANK margin. Company revenue of 400 and cost of 260 give 35%.

| Date field | Qwen single-cell / matrix matches | Phi single-cell / matrix matches |
| --- | --- | --- |
| `Sales[SaleDate]` | 2/6 and 2/6 | 6/6 and 6/6 |
| `D[Date]` | 4/6 and 4/6 | 6/6 and 6/6 |

The six coordinates are three store-days, two subtotals and the grand total. Qwen used `SELECTEDVALUE(D[Date])`. Grouping a sale row by the fact-table date left two dates visible in the dimension, while grouping by the dimension date left one. The two east-store daily results changed from BLANK to the expected margins. A separate grouping diagnostic returned 11 at the store-day level, 10 at a store subtotal and 0 at the grand total. A single-cell query returned 0 throughout. The archived measures gave identical results between the two query shapes when the date field was held fixed.

Run the following commands in this directory to verify the captured rows, sales IDs, date visibility, grouping state, model identity and input digests.

```powershell
$repo = (Resolve-Path -LiteralPath '../../..').Path
python verify.py --repo "$repo" native-fact.json
python verify.py --repo "$repo" native-dimension.json
```

For fresh engine output on Windows with Power BI Desktop, use a new output file for each axis.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./probe.ps1 -Repository "$repo" -DateAxis fact -ResultPath ./new-fact.json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./probe.ps1 -Repository "$repo" -DateAxis dimension -ResultPath ./new-dimension.json
python verify.py --repo "$repo" new-fact.json
python verify.py --repo "$repo" new-dimension.json
```

The preflight exercised grouped queries directly on the engine. A separate capture examined the rendered Power BI matrices. [Desktop capture](../desktop/README.md)
