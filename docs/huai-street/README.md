# Huai Street's March margin

On the date-dimension axis, Qwen returned the correct margin on March 8, 12 and 19. The monthly total was BLANK. The four sales below are enough to reproduce the discrepancy. [Open the live case](https://brandon672.github.io/dax-counterexamples/) · [Open the offline HTML file](index.html)

| Sale ID | Trading day | Revenue | Cost | Gross profit |
| --- | --- | ---: | ---: | ---: |
| 1001 | 2024-03-08 | 4 | 4 | 0 |
| 1002 | 2024-03-08 | 12 | 12 | 0 |
| 1003 | 2024-03-12 | 210 | 84 | 126 |
| 1004 | 2024-03-19 | 16 | 20 | −4 |
| **Total** | | **242** | **120** | **122** |

## Which date does the measure see?

| Matrix row | Expected margin | Qwen grouped by `Sales[SaleDate]` | Qwen grouped by `D[Date]` |
| --- | ---: | ---: | ---: |
| March 8 · sales 1001 and 1002 | 0% | BLANK | 0% |
| March 12 · sale 1003 | 60% | BLANK | 60% |
| March 19 · sale 1004 | −25% | BLANK | −25% |
| Huai Street subtotal | 50.41% | BLANK | BLANK |
| Grand total | 50.41% | BLANK | BLANK |

The date dimension filters the sales table in one direction. Grouping the March 8 row by the sale date left all 31 dates visible to `SELECTEDVALUE(D[Date])`. Grouping it by the date dimension left a single date. At the grand total all 31 dates were visible under either layout. The ledger gives a gross margin of 122 ÷ 242, or 50.41%. [Source ledger](../../studies/matrix-context/frozen/inputs/weights.json) · [Recorded Tabular response](../../studies/matrix-context/frozen/evidence/weights-qwen.json)

## Replay the case

To browse without a server, download the HTML with GitHub's **Download raw file** command and open it in a browser. To rebuild the cell evidence, run this command from the root of the repository with Python 3.11 or later.

```console
python studies/matrix-context/frozen/study.py replay --out runs/huai-street-replay
```

The five coordinates and their sale IDs appear in `evaluations/weights-qwen.json` under the output directory. [English date-axis study](../../paper/en/date-axis-study.md) · [Project overview](../../README.md)
