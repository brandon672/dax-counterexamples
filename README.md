# DAX Counterexample Lab

A DAX measure can get every daily balance right and still leave the month-end total blank. This repository pairs model-generated Power BI measures with small ledgers, the original model responses, and results from the Microsoft Tabular engine. You can trace a wrong cell down to the rows it should have counted.

[Interactive margin example](https://brandon672.github.io/dax-counterexamples/) · [English research papers](paper/en/) · [Download the release](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.7.0) · [Chinese edition](README.zh-CN.md)

## The missing 155

One account last reported a balance of 94 on March 25. Another last reported 61 on March 29. The March closing balance was **155**. Asked for the last reported balance of each account, a Qwen response used `MAX(D[Date])`. On an account-day row that expression picked the right day. On the grand total it picked March 31, when neither account had reported.

| Screen on the same ledger | Cells checked | What happened to that response |
| --- | --- | --- |
| Detail-only | Six account-days | Passed all six |
| Mixed-level | Three account-days, two account subtotals, one grand total | Returned BLANK on all three totals |

On a separate ledger where both accounts reported on the last calendar day, the same measure passed all nine cells. Four of the six responses in this study failed at measure definition. Both remaining responses failed on held-out data. The table describes one of those two. [Closing balance paper](paper/en/closing-balances.pdf) · [Individual results](studies/account-balance/REPORT.md) · [Model responses](studies/account-balance/evidence/generations.json)

## Replay the experiment

With Python 3.11 or later, run this from the repository root. It uses the standard library and the archived engine output. Open `runs/balance-review/REPORT.md` to see what each response returned.

```console
python studies/account-balance/run_balance.py replay --out runs/balance-review
```

To evaluate a new measure, run `python studio.py` on a Windows machine with Power BI Desktop installed, then open the local address printed in the terminal. [Workbench and command guide](docs/GUIDE.md)

## What else was tested?

| Study | Observed result |
| --- | --- |
| [Twelve DAX tasks](paper/en/benchmark-study.pdf) | One of 24 initial responses passed all held-out checks. None of the 37 revisions did. |
| [Date fields and gross margin](paper/en/date-axis-study.pdf) | Changing the date grouping took one Qwen response from 3/28 correct cells to 17/28. The Phi response passed 28/28 under both groupings. |
| [Two ways to check six cells](paper/en/six-cell-audit.pdf) | Both screens caught all five responses shown to be wrong on held-out ledgers. In that sample, each error was already visible at the detail level. |

The studies use synthetic records. English editions describe the runs made with the original Chinese prompts. You can inspect the verbatim prompts, formula text and engine records alongside each result. The account-balance task has a public business definition and project-authored data. [Research guide](docs/GUIDE.md) · [Project contributions](CONTRIBUTING.md) · [Store C design decision](docs/reviews/01-empty-store.md) · [Citation](CITATION.cff) · [MIT license](LICENSE)
