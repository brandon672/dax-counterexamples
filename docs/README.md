# Running the lab

From the repository root, run `python lab.py replay` with Python 3.11 or later. It reads the six archived closing-balance responses and the native engine observations, then writes a fresh report. To choose the destination, use `python lab.py replay --out runs/balance-review` and open `runs/balance-review/REPORT.md`. Choose a new directory for each run. [Papers and experimental results](../studies/papers/README.md)

## Check a new measure

On Windows x64 with Power BI Desktop and Windows PowerShell installed, run `python lab.py studio`. Open the local URL printed in the terminal. Choose a task, enter a DAX expression and compare its output with the expected values on each ledger. For a command-line example, compare these two measures on task 04.

```console
python lab.py bench check --task 04 --formula examples/receipt-by-order.dax
python lab.py bench check --task 04 --formula examples/receipt-by-deposit.dax
```

An order worth 80 was placed in January and paid in February. The first measure follows the active order-date relationship. It returns 80 for January, although no payment arrived that month. The second follows the receipt date and returns zero. With the archived ledgers, the measures passed 8/30 and 30/30 cells respectively on Tabular 17.0.83.18. Each run saves an HTML report and the cell values. Exit code 0 means every check passed, 1 indicates a discrepancy or DAX error, and 2 indicates an input or platform problem.

Use `python lab.py bench list` for the twelve task IDs and `python lab.py bench prompt --task 04` for the English contract. Add `--language original` to see the Chinese prompt used in the study. Tasks 05 and 07 also accept a ledger you supply. [Ledger examples](../examples/ledgers/README.md)

## Replay another study

| Study | Command |
| --- | --- |
| Twelve tasks, initial answers and repairs | `python lab.py bench reproduce --out runs/benchmark` |
| Six-cell screens across six measures | `python studies/rollup-transfer/run_study.py replay --out runs/six-cell` |
| Gross margin with two date axes | `python studies/matrix-context/frozen/study.py replay --out runs/date-axis` |

The [Huai Street example](https://brandon672.github.io/dax-counterexamples/) lets you inspect four sales and switch the date axis in your browser. For offline use, open [its HTML file](huai-street/index.html). The [Store C review](reviews/01-empty-store.md) traces how one missing reporting rule changed both a daily report and a sensitivity analysis.

## Generate new responses

The original models ran on Windows x64 with a Vulkan-capable GPU. Set aside about 15 GB for the pinned runtime and weights. The following PowerShell commands prepare the files and run the original benchmark jobs. [Versions and SHA-256 digests](../src/inference_manifest.json)

```powershell
$env:DAXLAB_LLM_HOME = Join-Path (Split-Path -Parent $PWD.Path) 'dax-llm-cache'
python lab.py prepare_inference
python lab.py inference initial-jobs --out runs/initial-jobs.json
python lab.py inference generate --jobs runs/initial-jobs.json --out runs/generations.json
```

The collector checks file hashes and saves each raw response before DAX extraction. Rerunning the command resumes unfinished jobs. Add `--retry-errors` to retry an infrastructure failure and retain the earlier attempt. Generation uses a fresh chat per job, temperature zero, a seed of 42, an 8,192-token context and a 768-token output limit. A different GPU or driver can produce a different answer. [Archived requests and responses](../studies/benchmark/artifacts/) · [Benchmark protocol](../studies/benchmark/README.md)

## Source and tests

The [benchmark runner](../src/bench.py) calls the [experiment scorer](../src/experiment.py). The [workbench](../src/studio.py) serves the browser interface. Each study keeps its own runner and observations under [studies](../studies/). To run the test suite, use `python -m unittest discover -s tests -v`. For native checks, set `DAXLAB_TEST_NATIVE=1` on a Windows machine with Power BI Desktop. [Contribution guide](../.github/CONTRIBUTING.md) · [Published releases](https://github.com/brandon672/dax-counterexamples/releases)
