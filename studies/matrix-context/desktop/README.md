# Two date axes in Power BI Desktop

Open [Matrix.pbix](Matrix.pbix) to compare two matrices built from the same six sales and 61-day calendar. Both group by store. The left matrix expands by `Sales[SaleDate]` and the right by `D[Date]`. Each shows the weighted reference margin, Qwen's measure and the number of transactions. The saved report, store names and screenshot preserve the original capture language.

![Two captured Power BI matrices. Both grand totals show a reference margin of 37% and a blank Qwen result.](visuals.png)

One store's October 30 sale had revenue and cost of 60. Qwen returned BLANK on the sales-date axis and the correct 0% on the date-dimension axis. Another store had a sale with zero revenue. The transaction count kept its row visible even though both margins were BLANK. “Show items with no data” was off.

| Date axis | Store-day rows | Store subtotals | Grand totals | Qwen matches |
| --- | ---: | ---: | ---: | ---: |
| Sales date | 5 | 3 | 1 | 2/9 |
| Date dimension | 5 | 3 | 1 | 6/9 |

## Verify the capture

On December 2, 2026, Power BI Desktop 2.157.1354.0 loaded the project and refreshed both tables. Performance Analyzer exported the two native visual queries. Each used `TOPN(502, …)` and returned nine rows. After saving the PBIX, a second Desktop process opened a standalone copy. The capture contains both ADOMD query values and the reopened report's accessible display cells. JSON `null` means DAX BLANK. An empty display string is a visual observation. [Performance events](performance.json) · [Observations](observations.json) · [Sales-date query](fact.dax) · [Date-dimension query](dimension.dax)

From the repository root, run `python studies/matrix-context/desktop/verify.py`. It checks visual fields, queries, coordinates, subtotal flags, sale counts, both measure values and the displayed cells against the engineering ledger.

To execute the queries again, open the PBIX and run these commands from the repository root. If several reports named Matrix are open, pass `-DesktopProcessId` to select one. Choose a new output directory.

```powershell
$out = Join-Path ([IO.Path]::GetTempPath()) ("matrix-replay-" + [guid]::NewGuid())
powershell -NoProfile -ExecutionPolicy Bypass -File studies/matrix-context/desktop/replay.ps1 -OutputDirectory $out
python studies/matrix-context/desktop/verify.py --replay-dir $out
```

For editing, open [Matrix.pbip](Matrix.pbip), then refresh the calculated tables when prompted. The single-file PBIX already contains the data. [Visual configuration](Matrix.Report/definition/pages) · [Model](Matrix.SemanticModel/model.bim)
