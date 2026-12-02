# Inspecting a gross-margin matrix

The example contains six sales, three stores and five store-days with transactions. Total revenue is 600 and cost is 378, so the company margin is 37%. One store breaks even. Another incurs 18 of cost with no revenue and has a BLANK margin. The matrix keeps that store visible by counting transactions. [Example ledger and engine output](example/) · [Power BI Desktop comparison](desktop/README.md)

The archived Qwen measure matched 2/9 cells grouped by the sales date and 6/9 grouped by the date dimension. Four store-day results changed to the expected value. The company total and two store subtotals still differed. At a fixed date field, the corresponding single-cell and matrix results agreed. For the four-ledger research comparison, see the [frozen study](frozen/README.md).

## Replay or supply a measure

```console
python lab.py matrix replay studies/matrix-context/example --out runs/matrix-review
```

For fresh execution, use Windows x64 with Windows PowerShell and Power BI Desktop. Each output directory must be new. The first command accepts a UTF-8 DAX expression or measure assignment. The second selects one of the archived task 07 responses by model name.

```console
python lab.py matrix run studies/matrix-context/example/lock.json --formula studies/matrix-context/reference-margin.dax --axis both --out runs/reference-matrix
python lab.py matrix run studies/matrix-context/example/lock.json --model qwen --out runs/qwen-matrix
```

To use your own transactions, select task 07 in the workbench ledger editor, lock the ledger and download its JSON. The CLI equivalent is `python lab.py ledger lock draft.json --out lock.json`. The `--axis` option accepts `fact` for `Sales[SaleDate]`, `dimension` for `D[Date]` or `both` (default). [Ledger guide](../../examples/ledgers/README.md)

The scorer checks sale IDs, the Python calculation and the native reference DAX at each store-day, store subtotal and grand total with transactions. A measure definition error, a query failure and a missing cell have separate records. The manifest binds the ledger, candidate, request and native observation files.

## Three-sale preflight

Before the six-sale Desktop example, three sales tested whether the engine could distinguish grouping from a single-cell filter. The east store's two daily margins were 10% and 50%, giving a 40% subtotal. The west store's zero revenue and cost of 20 gave a BLANK margin. Company revenue was 400, cost was 260 and gross margin was 35%. The Qwen draft matched 2/6 cells on the sales-date axis and 4/6 on the date-dimension axis. Phi matched all six on both axes. With the grouping field fixed, each measure gave the same results in a scalar query and in the matrix. A grouping diagnostic distinguished store-days (11), subtotals (10) and the grand total (0) in the matrix; it returned zero in the scalar queries. [Preflight fixtures and captures](preflight/) · [Original development plan](https://github.com/brandon672/dax-counterexamples/blob/ad403d0f4bd908d54470c873ac975251632d8015/studies/matrix-context/PLAN.md)

Run these commands from the repository root to check the original six coordinates and the candidate identities:

```console
python studies/matrix-context/preflight/verify.py --repo . studies/matrix-context/preflight/native-fact.json
python studies/matrix-context/preflight/verify.py --repo . studies/matrix-context/preflight/native-dimension.json
```

For a new native capture on Windows, run the following commands from `studies/matrix-context/preflight` with fresh output paths:

```powershell
$repo = (Resolve-Path -LiteralPath '../../..').Path
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./probe.ps1 -Repository "$repo" -DateAxis fact -ResultPath ./new-fact.json
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./probe.ps1 -Repository "$repo" -DateAxis dimension -ResultPath ./new-dimension.json
python verify.py --repo "$repo" new-fact.json
python verify.py --repo "$repo" new-dimension.json
```
