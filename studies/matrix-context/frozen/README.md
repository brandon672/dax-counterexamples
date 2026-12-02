# How the date field changes a gross-margin measure

One Qwen draft passed **3 of 28** matrix cells when the report grouped by the sales table's transaction date. With the same transactions grouped by the date dimension, it passed **17 of 28**. The four ledgers still each had an incorrect subtotal or grand total. The Phi draft passed all 28 cells under either grouping. These counts describe one archived response per model. [Paper (PDF)](../../../paper/en/date-axis-study.pdf) · [Results by ledger, field and level](REPORT.md)

![Correct matrix cells for each of four ledgers. Switching from the transaction date to the date dimension adds three, two, six and three correct Qwen cells.](matrix-results.png)

Before the first native run, the project froze the four ledgers and two archived responses in one commit and the scoring and missing-observation rules in a second. [Study design](METHODS.md) · [Input freeze](https://github.com/brandon672/dax-counterexamples/commit/b39d71de37705b29e7b66da0a10f8b55bda0ab99) · [Scoring freeze](https://github.com/brandon672/dax-counterexamples/commit/476e4184433d6b6d735f0d7d0fbffec016fcb80b)

## Replay with Python

Run from the repository root with Python 3.11 or later. First check the ledger generator against the committed fixtures. Then rebuild the 32 configurations from eight native recordings. The destination must be a new directory.

```console
python studies/matrix-context/frozen/generate.py --check
python studies/matrix-context/frozen/study.py replay --out runs/date-axis-replay
```

Open `runs/date-axis-replay/REPORT.md` for the paired counts. Inspect `evaluations/weights-qwen.json` inside that directory for Huai Street's individual cells. Each cell includes transaction IDs, revenue, cost, business and DAX reference values, the model's result, the visible date count and subtotal flags. The plot above can be regenerated from `summary.json` with `python studies/matrix-context/frozen/plot.py` if Matplotlib is installed. [Native recording manifest](evidence/manifest.json) · [Huai Street, transaction by transaction](../../../docs/huai-street/README.md)

## Capture a new run on Windows

The original engine was Power BI Desktop Tabular 17.0.83.18. A version mismatch is recorded as an invalid observation. These commands capture new observations and replay them.

```console
python studies/matrix-context/frozen/study.py run --out runs/date-axis-live
python studies/matrix-context/frozen/study.py replay --evidence runs/date-axis-live/evidence --out runs/date-axis-live-replay
```

The frozen study uses native grouped queries. The separate six-transaction desktop example also includes the Power BI report canvas and its Performance Analyzer queries. [Desktop example](../desktop/README.md)
