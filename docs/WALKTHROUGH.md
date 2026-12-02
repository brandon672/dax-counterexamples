# Why January receipts fell from 80 to zero

Task 04 asks how much money arrived during the selected month. Payment 1 was ordered on January 18 and arrived on February 28. January contains an order worth 80 and receipts worth zero. The two example measures below were written as controls and run on the native engine. [Task source](../benchdata/prompts.json) · [Ledger rows](../benchdata/ledgers.py)

| Payment | Order date | Receipt date | Amount |
| --- | --- | --- | ---: |
| 1 | 2025-01-18 | 2025-02-28 | 80 |
| 2 | 2025-02-09 | 2025-02-10 | 20 |
| 3 | 2025-02-27 | 2025-03-01 | 50 |

The first measure sums `P[Amount]` through the active relationship to `P[OrderDate]`. The second uses `USERELATIONSHIP` inside `CALCULATE` to select the existing relationship to `P[ReceiptDate]`. Both use `COALESCE` to display zero for an empty selection. [Order-date measure](../examples/receipt-by-order.dax) · [Receipt-date measure](../examples/receipt-by-deposit.dax)

| Date filter | Expected receipts | Order-date measure | Receipt-date measure |
| --- | ---: | ---: | ---: |
| January | 0 | 80 | 0 |
| February | 100 | 70 | 100 |
| March | 50 | 0 | 50 |
| January–February | 100 | 150 | 100 |
| April | 0 | 0 | 0 |

An April-only check would pass both measures. February distinguishes them because it receives the January order and a second payment of 20.

With Power BI Desktop installed on Windows, run these commands from the repository root.

```powershell
python lab.py bench check --task 04 --formula examples/receipt-by-order.dax
python lab.py bench check --task 04 --formula examples/receipt-by-deposit.dax
```

Each command writes an HTML report, `evaluation.json` and `engine.json`. On Tabular 17.0.83.18 the first measure passed 8 of 30 cells and exited with code 1. The second passed all 30, including ten held-out checks, and exited with code 0.
