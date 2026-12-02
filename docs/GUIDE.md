# Running the lab

Run `python lab.py --help` from the repository root to see the available commands. The replays below need Python 3.11 or later and a **new output directory**. A fresh engine run requires Windows x64, Windows PowerShell and a local Power BI Desktop installation.

| Experiment | Command from the repository root |
| --- | --- |
| Per-account closing balances | `python lab.py replay --out runs/balance-review` |
| Equal-budget six-cell audit | `python studies/rollup-transfer/run_study.py replay --out runs/six-cell-review` |
| Date-axis comparison | `python studies/matrix-context/frozen/study.py replay --out runs/date-axis-review` |

Each writes a readable report and machine-readable scores. To reproduce the original 12-task benchmark, run `python lab.py bench reproduce --out runs/benchmark-review`. The initial two-task prototype is available through `python lab.py daxlab demo`. [Benchmark paper](../paper/en/benchmark-study.pdf) · [Benchmark protocol](PROTOCOL.md)

## Read a result

| Question | Evidence |
| --- | --- |
| Which date did a closing balance use? | [Closing balances](../studies/account-balance/README.md) |
| Do subtotals catch errors that daily checks miss? | [Six-cell audit](../studies/rollup-transfer/README.md) |
| Can grouping by the fact-table date change a measure? | [Frozen date-axis study](../studies/matrix-context/frozen/README.md) · [Huai Street margin case](huai-street/README.md) |
| Why did January receipts change from 80 to zero? | [Order date and receipt date](WALKTHROUGH.md) |
| What should the report do when Store C has sent no data? | [Decision record and original wording](reviews/01-empty-store.md) |
| What changed when models were given feedback? | [Paired feedback experiment](../studies/feedback/README.md) |
| When does replacing BLANK with zero introduce an error? | [Blank handling](../studies/blank-policy/README.md) |

## Check your own measure

```console
python lab.py studio
python lab.py bench check --task 01 --formula examples/store-sum.dax
```

The workbench prints its local URL. In the terminal example, exit code 0 means the measure passed, 1 indicates a mismatch or a DAX error, and 2 indicates an input or platform problem. Tasks 05 and 07 also accept user-supplied ledgers. [Ledger format and examples](../examples/ledgers/README.md)

To rerun native validation, use `python lab.py bench verify`. To generate new responses, set up the weights and Vulkan backend first. To run the test suite, use `python -m unittest discover -s tests -v`. [Local inference](local-inference.md) · [Pinned model files](../inference_manifest.json) · [CI workflow](../.github/workflows/replay.yml)

Use `python lab.py bench list` for the English task catalog. `python lab.py bench prompt --task 04` prints the English reading edition, and `--language original` prints the exact Chinese task text used during generation. [English task catalog](../benchdata/prompts.en.json) · [Original prompts](../benchdata/prompts.json)
