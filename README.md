# DAX Counterexample Lab

Can a Power BI measure get every daily balance right and still miss the month-end total? Two accounts last reported **94** and **61**. A Qwen-generated DAX measure passed all six account-day checks, then returned `BLANK` for the expected total of **155**. It selected March 31 for both accounts. Their last reports came on March 25 and March 29.

[Try the interactive example](https://brandon672.github.io/dax-counterexamples/) · [Read the closing-balance paper](paper/en/closing-balances.pdf) · [See the original response and scores](studies/account-balance/README.md)

## Replay the result

From the repository root, run this command with Python 3.11 or later. It uses the standard library and the recorded Microsoft Tabular results.

```console
python lab.py replay --out runs/balance-review
```

Open `runs/balance-review/REPORT.md`. The report lists the six model responses, which measures executed, and which cells exposed the errors. On a second ledger where both accounts reported on the last calendar day, the same Qwen measure passed all nine cells.

## Find your way around

| If you want to… | Start here |
| --- | --- |
| Follow one wrong cell back to four sales | [Huai Street's March margin](https://brandon672.github.io/dax-counterexamples/) |
| Read the four research papers or check a study's sample size | [Papers and results](paper/en/README.md) |
| Test a DAX measure locally | Run `python lab.py studio` on Windows with Power BI Desktop. [Workbench guide](docs/GUIDE.md) |
| See how the engine runs and scores a measure | [Source guide](src/README.md) |
| Report a discrepancy or share a synthetic ledger | [Contributing](CONTRIBUTING.md) |

The research uses synthetic ledgers. The prompts and responses are archived in the language used during collection. [Study protocols](docs/PROTOCOL.md) · [Tagged research release](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.7.0) · [MIT license](LICENSE)
