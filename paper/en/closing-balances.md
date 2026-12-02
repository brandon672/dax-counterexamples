# When a closing balance uses the wrong date

DAX Counterexample Lab · Paired replication with an external business definition · 2 December 2026

Account A01 last reported 94 on March 25. Account B02 last reported 61 on March 29. The reporting period closed March 31. One Qwen measure returned all six daily balances correctly, then left both account subtotals and the expected company balance of 155 blank. A reviewer checking only the daily balances would have accepted it.

## Which date counts as closing?

The business rule takes each visible account's last reported balance **within the selected period** and then adds the account balances. If an account has no snapshot in the period, its balance is BLANK. A prior-period amount does not carry forward. Zero and negative balances count at face value. Each account has at most one snapshot per date. This is the per-customer last-reporting-date convention described by SQLBI, adapted to accounts. Other closing conventions answer different business questions. [SQLBI, Semi-additive calculations](https://www.daxpatterns.com/semi-additive-calculations/#first-and-last-date-by-customer)

The project constructed three ledgers. Each contains two active accounts, each observed on three days, plus a third account observed only before the period. The two active accounts last reported on different dates in the screening ledger and held-out ledger A. In held-out ledger B they both reported on the last day of the period. Snapshot IDs, expected values, reference measures and screening coordinates were committed before model inference. A Python calculation selected each account's latest snapshot. A separate SQLite window query checked snapshot IDs and amounts. Microsoft Power BI Desktop Tabular 17.0.83.18 ran the grouped DAX queries. There was no independent business sign-off on these synthetic ledgers. [Frozen design and answers](https://github.com/brandon672/dax-counterexamples/tree/0759b954239e8e812c56546690b3957eac97b436/studies/account-balance)

## Two screens, six cells each

The fixed Qwen2.5-Coder-7B-Instruct and Phi-4-mini-instruct models each answered three Chinese versions of the same question using greedy decoding. The prompts contained the schema, relationship and business rule. The snapshot data, expected results and reference code were withheld. The **detail-only screen** checked the six account-days. The **mixed-level screen** checked three designated account-days, both account subtotals and the grand total. Each screen required all six values to pass.

Each held-out ledger supplied nine cells. An incorrect value or a candidate-specific evaluation error on either ledger established a known fault. False acceptances are counted among those known faulty, executable responses. A separate BLANK probe queried the account without an in-period snapshot on each ledger. These three probes are reported outside the 18-cell endpoint.

---

## The calendar end and the last reported balance

The Qwen expression for wording A uses `MAX(D[Date])` and sums balances on that date. In a cell for one account on one snapshot day, the date is unambiguous. At the subtotals and grand total, the date dimension extends to the last calendar day in the period. The screening ledger has no snapshot on March 31. Qwen therefore returns BLANK for the three totals, whose expected values are 94, 61 and 155. The same failure recurs at the end of held-out period A. In B, both accounts reported on September 22. The measure passed all nine cells, including the account whose closing snapshot was zero. [Raw response for Qwen wording A](https://github.com/brandon672/dax-counterexamples/blob/39a9f8c/studies/account-balance/evidence/generations.json)

| Period end | Closing amounts by account | Expected total | Qwen A | Latest-snapshot-date control |
| --- | --- | ---: | ---: | ---: |
| Screening, March 31 | 94 (March 25) + 61 (March 29) | 155 | BLANK | 61 |
| Held-out A, May 8 | −27 (May 7) + 84 (May 3) | 57 | BLANK | −27 |
| Held-out B, September 22 | 0 (Sept. 22) + 35 (Sept. 22) | 35 | 35 | 35 |

The deliberately faulty control in the last column looks up the latest **actual snapshot date** across the company. It passed all account subtotals but missed the grand totals on the two ledgers with staggered reporting dates. It passed the other 25 matrix cells and three BLANK probes. The correct per-account control passed all 27 cells and three probes. Both controls were specified before inference and excluded from the model results. [Calibration results](https://github.com/brandon672/dax-counterexamples/blob/39a9f8c/studies/account-balance/controls.json)

## Six responses, two executable measures

All six responses yielded distinct expressions. Four failed at definition, including all three from Phi and one from Qwen. Held-out data exposed errors in both executable Qwen measures. The detail-only screen falsely accepted one of the two. The mixed-level screen accepted neither. Wording A missed three screening cells. Wording B missed all nine, and both screens rejected it. Among all 84 ways to choose six of the nine cells, the six account-days were the only set that missed A's error. A passed the three BLANK probes. B incorrectly returned 230, −400 and 1,105. [Response-level records](https://github.com/brandon672/dax-counterexamples/blob/39a9f8c/studies/account-balance/REPORT.md)

This task was chosen because reporting dates can differ across accounts. Only two responses entered the false-acceptance denominator. These observations identify a reproducible failure mechanism. Its frequency in enterprise reports remains unknown. The project initiator commissioned Codex to design, implement and document the experiment. Model responses and engine readings were recorded automatically.

From the repository root, use Python 3.11 or later and a fresh output directory.

```console
python studies/account-balance/run_balance.py replay --out runs/balance-replay
```
