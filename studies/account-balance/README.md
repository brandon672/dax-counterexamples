# Closing balances when accounts report on different days

Account A01 last reported 94 on March 25. B02 last reported 61 on March 29. Their March closing balance is **155**. One Qwen response looked up the last calendar day in the filter, March 31, and returned BLANK for each account subtotal and the grand total. The same measure passed all six account-days. When both accounts happened to report on the last calendar day of a held-out period, it passed all nine cells on that ledger. [Paper (PDF)](../../paper/en/closing-balances.pdf) · [Results by response](REPORT.md)

Two models each answered three Chinese wordings of the same task. Four responses failed at measure definition. The two that ran both failed on the held-out ledgers. Checking all six account-days missed one faulty measure. Checking three account-days, both account subtotals and the grand total caught both. The project selected this task to investigate a specific failure mechanism. Two eligible responses give a count for this panel, with little basis for estimating its frequency in other reports. [Methods](METHODS.md) · [Frozen study plan](https://github.com/brandon672/dax-counterexamples/tree/0759b954239e8e812c56546690b3957eac97b436/studies/account-balance)

## Trace a result

Look up `balance-A-qwen-coder-7b` in the model archive and read its `raw` field. In the native archive, `assignments` identifies its request for each ledger. Look up that request in `observations` to see the snapshot IDs, date context, reference balances, candidate values and error flags. The answer key records the last eligible snapshot ID for each account. [Model responses](evidence/generations.json) · [Native matrix results](evidence/native.json) · [Expected balances](anchors.json) · [Snapshots](inputs.json)

The hand-written control for a different mistake takes the latest **observed** date across all accounts. It gives 61 instead of 155. The control and the model response have separate identifiers and separate counts. [Control results](controls.json) · [Model results](summary.json)

## Replay with Python

From the repository root, run these commands with Python 3.11 or later. The first recalculates the answer key from the snapshots in SQLite. The second scores the model responses against the archived native results and writes `REPORT.md`, `summary.json` and `controls.json` to a new directory.

```console
python studies/account-balance/independent.py
python studies/account-balance/run_balance.py replay --out runs/balance-replay
```

This command compares all three outputs with the checked-in files.

```console
python -c "from pathlib import Path as P; files=('REPORT.md','summary.json','controls.json'); assert all(P('runs/balance-replay', n).read_bytes() == P('studies/account-balance', n).read_bytes() for n in files); print('OK')"
```

## Run the original measures on Windows

With the specified Power BI Desktop engine installed, start with a fresh cache to collect new native results. The same cache can resume an interrupted run.

```console
python studies/account-balance/run_balance.py record --cache runs/balance-new-cache --out runs/balance-rerun
```

To generate new responses too, put the pinned local inference runtime and model weights in a directory such as `../dax-llm-cache`. Keep each new generation file with the native results produced from it. [Local inference setup](../../docs/local-inference.md) · [Original Chinese prompts](prompts.json)

```console
python studies/account-balance/generate_balance.py generate --runtime-dir "../dax-llm-cache" --out runs/balance-new/generations.json
python studies/account-balance/run_balance.py record --generations runs/balance-new/generations.json --cache runs/balance-new/cache --out runs/balance-new/record
python studies/account-balance/run_balance.py replay --generations runs/balance-new/generations.json --native runs/balance-new/record/native.json --out runs/balance-new/replay
```
