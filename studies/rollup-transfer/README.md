# Checking six cells across six business measures

Suppose a reviewer can verify six cells per measure. Should all six be store-days, or should three go to store subtotals and the grand total? Across 36 new model responses, 18 measures could run. Two held-out ledgers exposed errors in five. Both six-cell checks caught all five. After exact duplicates within a task and model were collapsed, both caught all four faulty expressions. [Paper (PDF)](../../paper/en/six-cell-audit.pdf) · [Paired results](REPORT.md)

On June 1, East Bay had two transactions with revenue of 54 and 46. Its mean daily revenue for that one day is **100**. A Qwen response averaged transaction amounts and returned **50**. Errors of that kind are already visible at the store-day level. A separate hand-written control counted a returning customer again on each new day. It passed every store-day and failed the check that included totals. The control is excluded from the model counts. [Transactions](ledgers.csv) · [Control results](controls.json)

## Study design

Each of two models answered six tasks in three Chinese wordings. Both checks used the same native matrix on the screening ledger. The two held-out ledgers contributed nine cells each to the final assessment. The main denominator counts defined responses with a confirmed held-out failure. [Methods and business definitions](METHODS.md) · [Inputs and scoring frozen before generation](https://github.com/brandon672/dax-counterexamples/commit/4422558cf0ce132c40b0e41106c16f5062446e7e)

The English report uses English labels for the synthetic stores. The transaction file, prompts and native responses retain the original identifiers. Join records by line ID, date and response ID to trace the example. For East Bay on June 1, the line IDs are 207 and 208. [Model responses](evidence/generations.json) · [Native archive](evidence/native.json) · [Scored responses](summary.json)

## Replay with Python

From the repository root, run the following commands with Python 3.11 or later. The replay checks the inputs, recalculates business expectations from the transactions, and writes to a new directory. The last line compares the three output files with the published versions.

```console
python studies/rollup-transfer/run_study.py replay --out runs/rollup-replay
python -c "from pathlib import Path as P; files=('REPORT.md','summary.json','controls.json'); assert all(P('runs/rollup-replay', n).read_bytes() == P('studies/rollup-transfer', n).read_bytes() for n in files); print('OK')"
```

## Collect new results on Windows

To evaluate the archived responses again, start with a fresh cache on a machine running the study's Power BI Desktop engine.

```console
python studies/rollup-transfer/run_study.py record --cache runs/rollup-new-cache --out runs/rollup-native
```

To regenerate the responses as well, use the directory containing the pinned local models and runtime. The example assumes `../dax-llm-cache`. Keep the new generations and the corresponding native archive together for offline replay. [Local inference setup](../../docs/local-inference.md) · [Model versions](../../inference_manifest.json)

```console
python studies/rollup-transfer/generate.py generate --runtime-dir "../dax-llm-cache" --out runs/rollup-new/generations.json
python studies/rollup-transfer/run_study.py record --generations runs/rollup-new/generations.json --cache runs/rollup-new/cache --out runs/rollup-new/record
python studies/rollup-transfer/run_study.py replay --generations runs/rollup-new/generations.json --native runs/rollup-new/record/native.json --out runs/rollup-new/replay
```
