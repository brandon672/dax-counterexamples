# Closing balances by account

One account can stop reporting before another. At the end of the period, the measure must find each visible account's latest snapshot **within that period**, then add those balances. A zero or negative balance counts. An account with no eligible snapshot contributes nothing. If no visible account has an eligible snapshot, the result is BLANK. The task follows the by-customer definition of a semi-additive balance described by SQLBI. The study supplied its own prompts and ledgers. Whether the models encountered the published pattern during training is unknown. [Business definition](https://www.daxpatterns.com/semi-additive-calculations/#first-and-last-date-by-customer)

The preceding six-measure study found five faulty responses that each failed at least six of nine screening cells. Any six-cell check would have caught those errors. Closing balances offer a different case. Every account-day can be right while the grand total is wrong. The project chose this task to test that possibility and froze the design before requesting new model responses. [Earlier study](../rollup-transfer/README.md) · [Frozen protocol in Chinese](https://github.com/brandon672/dax-counterexamples/blob/ba246389cdc9643044e197530576ce550ad914e3/studies/account-balance/PROTOCOL.md)

## What each model saw

The schema has at most one balance snapshot per account per day. Each snapshot records a unique integer ID, account ID, date and integer amount. A continuous date table, `D`, filters `Balances[SnapshotDate]` through an active one-to-many relationship. Three Chinese prompt wordings requested the same measure. One asked for the period's closing balance, another asked what the selected accounts' last reported balances added up to, and the third asked how to fill the closing figure in an account report. Each specified how to handle missing snapshots and earlier periods. [Original prompts](prompts.json)

Qwen2.5-Coder-7B-Instruct and Phi-4-mini-instruct each answered all three wordings once, giving six scheduled responses. Both used pinned local weights, greedy decoding and the same system instruction. The models saw the schema and task only. Examples, test amounts, selected cells, reference DAX and repair feedback were withheld. Each response retains its raw text and the expression the extractor passed to Power BI. [Generation records](evidence/generations.json) · [Inference setup](../../docs/local-inference.md)

## Ledgers and scoring

Each synthetic ledger contains two active accounts with three observed account-days apiece and one account with only a pre-period snapshot. Out-of-period records test the date filter. The first two ledgers have different last reporting dates across the active accounts. The active accounts on ledger B both report on the last calendar day.

| Ledger | Last balances of the two active accounts | Expected grand total |
| --- | --- | ---: |
| Screening | 94 and 61 | 155 |
| Held-out A | −27 and 84 | 57 |
| Held-out B | 0 and 35 | 35 |

SQLite ranks snapshots by date within each account and checks both the expected balances and their source snapshot IDs. A separate Python calculation and a native DAX reference check the same business rule. The project supplied the ledgers and reference implementations. No external reviewer signed off on the balances. [Snapshots](inputs.json) · [Expected amounts and IDs](anchors.json) · [SQLite calculation](independent.py)

Power BI Desktop Tabular 17.0.83.18 groups by account and the date dimension. Both screening checks read the same nine-cell matrix. The **detail-only check (D)** uses all six account-days. The **mixed-level check (H)** uses the first and last snapshot days of the first account, the middle snapshot day of the second, both account subtotals and the grand total. A measure passes a check only if every selected cell matches. The six-cell budget counts business expectations a reviewer needs to verify.

The two held-out ledgers supply 18 further cells. A wrong value or a candidate evaluation error in any of them establishes that a measure failed. BLANK differs from zero. Absolute and relative tolerances are both 1e-8. A response with no extractable expression or a formula rejected at definition has no held-out score. Evidence checks require complete, unique coordinates, matching references and the pinned engine version. Three additional probes ask for the account with only a pre-period snapshot. Each expects BLANK. Their results are reported separately from the 18 held-out cells. [Frozen settings](protocol.json)

## How to read the comparison

The main denominator is the number of defined responses with a confirmed held-out failure. Each check can miss a given response once. The paired table counts both checks missing it, D alone missing it, H alone missing it, or both catching it. The report also counts accepted responses among all six attempts and repeats the comparison after collapsing identical expressions within each model.

A measure wrong in four or more of the nine screening cells will fail any six-cell check. A measure wrong in none will pass them all. Only one to three wrong cells leave room for the choice of cells to matter. The report groups failures accordingly and enumerates all 84 ways to choose six of nine cells. These selections reuse the same responses and matrix.

Two hand-written controls check the setup. Taking each account's own last balance must pass every cell and missing-account probe. Taking one last observed date for the entire company should instead give 61 on the screening ledger and −27 on ledger A, while passing the remaining 25 matrix cells and all three probes. The controls have their own results file. This one-task, two-model panel can demonstrate a failure mechanism. Its counts cannot establish how often analysts encounter it in production. [Control results](controls.json) · [Observed model results](REPORT.md)
