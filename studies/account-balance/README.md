# Closing balances by account

A01 last reported 94 on March 25 and B02 last reported 61 on March 29. Their closing balance was **155**. A Qwen response selected March 31 for both accounts and returned BLANK. It passed all six account-days on that ledger. On a different ledger where both accounts reported on the last calendar day, it passed all nine cells. [Paper](../papers/archive/en/closing-balances.pdf) · [Results by response](REPORT.md)

## Replay

From the repository root, use Python 3.11 or later and a new output directory.

```console
python lab.py replay --out runs/balance-replay
```

The replay produces `REPORT.md`, `summary.json` and `controls.json`. To trace the missing total, find `balance-A-qwen-coder-7b` in the [raw responses](evidence/generations.json). The [native archive](evidence/native.json) maps that response to a request for each ledger in `assignments`. Its `observations` list the snapshot IDs, date context, reference balances, candidate values and error flags.

## Methods

For each visible account, select its latest snapshot **within the selected period**, then add the balances. Negative and zero balances count. An account with no eligible snapshot contributes nothing; an entirely empty selection returns BLANK. The project used SQLBI's by-customer balance definition and wrote its own prompts and data. [Business definition](https://www.daxpatterns.com/semi-additive-calculations/#first-and-last-date-by-customer) · [Frozen protocol](https://github.com/brandon672/dax-counterexamples/blob/ba246389cdc9643044e197530576ce550ad914e3/studies/account-balance/PROTOCOL.md)

Qwen2.5-Coder-7B-Instruct and Phi-4-mini-instruct each answered three Chinese wordings once, using pinned local weights and greedy decoding. They saw the schema and task. The schema allows one snapshot per account-day and an active one-way date relationship. Each ledger includes two accounts with three in-period snapshots and a third account observed only before the period. The project froze the ledgers and screen before requesting responses. [Prompts](prompts.json) · [Snapshots](inputs.json) · [Frozen scoring rules](protocol.json)

| Ledger | Closing balances | Grand total |
| --- | --- | ---: |
| Screening | 94 and 61 | 155 |
| Held-out A | −27 and 84 | 57 |
| Held-out B | 0 and 35 | 35 |

SQLite ranks snapshots by account and date. The independent Python calculation and native DAX reference verify the same rule. Run `python studies/account-balance/independent.py` to check the expected values and source snapshot IDs. [Answer key](anchors.json) · [SQLite calculation](independent.py)

Power BI Desktop Tabular 17.0.83.18 grouped the same nine screening cells by account and date. The detail-only screen used all six account-days. The mixed-level screen used the first and last days of the first account, the middle day of the second, both account subtotals and the grand total. Each screen required all six selected cells to match. Eighteen held-out cells identified faulty measures. A wrong value or candidate evaluation error counted as a failure. BLANK differed from zero. Absolute and relative numeric tolerances were 1e−8. Three additional missing-account probes were scored separately.

Four of six responses failed during measure definition. Both remaining responses failed on a held-out ledger. The detail-only screen missed one and the mixed-level screen caught both. The paired analysis counts each eligible response once per screen. It also collapses identical expressions within each model and enumerates the 84 ways to select six of nine screening cells. The panel demonstrates one failure mechanism on synthetic data. [Model scores](summary.json)

A control that selected each account's own last snapshot passed every cell. A deliberately faulty control selected the company's last **observed** date and returned 61 on the screening ledger and −27 on held-out A. It passed the other 25 matrix cells and all three missing-account probes. Both controls are excluded from the model counts. [Control results](controls.json)

<details><summary>Capture fresh results on Windows</summary>

Use the specified Power BI Desktop engine. A new cache can resume an interrupted run. To evaluate the archived measures, run:

```console
python studies/account-balance/run_balance.py record --cache runs/balance-new-cache --out runs/balance-rerun
```

To regenerate responses as well, set up the [local model runtime](../../docs/README.md#generate-new-responses) and keep the new generations and their native results together.

```console
python studies/account-balance/generate_balance.py generate --runtime-dir "../dax-llm-cache" --out runs/balance-new/generations.json
python studies/account-balance/run_balance.py record --generations runs/balance-new/generations.json --cache runs/balance-new/cache --out runs/balance-new/record
python lab.py replay --generations runs/balance-new/generations.json --native runs/balance-new/record/native.json --out runs/balance-new/replay
```

</details>
