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

The scorer checks sale IDs, the Python calculation and the native reference DAX at each store-day, store subtotal and grand total with transactions. A measure definition error, a query failure and a missing cell have separate records. The manifest binds the ledger, candidate, request and native observation files. [Three-sale engineering preflight](preflight/README.md) · [Development plan, original Chinese](PLAN.md)
