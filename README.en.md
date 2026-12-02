# DAX Counterexample Lab

Audit an LLM-generated Power BI measure against the transactions behind each report cell. The lab compares the business calculation with the value returned by Microsoft's native Tabular engine. [中文说明](README.md)

## Three daily margins are correct. Would you sign off on the month?

Huai Street traded on three days in this synthetic ledger. Grouped by the date dimension, a Qwen-generated formula returned **0%, 60% and −25%**. Each daily margin was correct. What else would you need before approving the monthly figure?

<details>
<summary><strong>Inspect the four sales and the grand total</strong></summary>

| Trading day | Sale IDs | Revenue | Cost | Business margin | Qwen with date dimension |
| --- | --- | ---: | ---: | ---: | ---: |
| March 8 | 1001, 1002 | 4 + 12 | 4 + 12 | 0% | 0% |
| March 12 | 1003 | 210 | 84 | 60% | 60% |
| March 19 | 1004 | 16 | 20 | −25% | −25% |
| **Grand total** | **All four** | **242** | **120** | **50.41%** | **BLANK** |

March 12 accounted for 210 of the 242 in revenue. Gross profit was 122, giving a monthly margin of **122 ÷ 242 = 50.41%**. The ledger contains one store. At the grand total, the date dimension has 31 visible dates. The formula uses `SELECTEDVALUE(D[Date])` to pick a single date and returns BLANK for the total.

</details>

**[Explore the four sales online](https://brandon672.github.io/dax-counterexamples/) · [Replay the four frozen ledgers](studies/matrix-context/frozen/README.md) · [Read the two-page paper appendix (Chinese)](paper/MATRIX-STUDY.pdf)**

This example was selected before the engine run. Across 28 business coordinates in four new ledgers, switching the matrix from the sales date to the date dimension took the same Qwen draft from **3/28** correct to **17/28**. Every ledger still had a failing subtotal or grand total. The Phi draft passed **28/28** under either grouping. Matched scalar queries reproduced the matrix values and blanks for each date field. [Results for every configuration](studies/matrix-context/frozen/REPORT.md)

## Reproduce the result

A follow-up compares two ways to spend a six-cell audit budget across six business measures. Both screens caught all five responses that failed on separate ledgers. Only the screen with totals caught a hand-built formula that double-counted customers across days. Of the 36 new model responses, 18 failed at measure definition. [Two-page supplement (Chinese)](paper/ROLLUP-TRANSFER.pdf) · [Results and replay instructions](studies/rollup-transfer/README.md)

Download the source from the release and run the following command from the repository root with Python 3.11 or later. It scores the archived engine records offline using the standard library and writes `REPORT.md` to a new output directory. [v1.6.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.6.0) · [Offline Huai Street case](docs/huai-street/README.md)

```console
python studies/matrix-context/frozen/study.py replay --out runs/matrix-study-replay
```

To audit your own measure on Windows with Power BI Desktop installed, run `python studio.py`, open the local address printed by the server and choose **自带账本**. A separate Power BI report with **six transactions across three stores**, including Jiangwan, shows both layouts on the actual Desktop canvas. [Desktop evidence](studies/matrix-context/desktop/README.md) · [Other experiments and commands](docs/GUIDE.md)

A follow-up on per-account closing balances found a case the two six-cell screens treat differently. One Qwen response got all six account-days right but returned blank for balances of 94 and 61 and a total of 155 when neither account reported on the calendar month-end. The same expression passed all nine cells on a ledger where both accounts reported on the period end. [Replication and evidence](studies/account-balance/README.md) · [Two-page supplement (Chinese)](paper/ACCOUNT-BALANCE.pdf)

## A decision from a report review

In a simulated review of task 01, Store C had sent no transactions. The project initiator asked whether nobody had bought anything or the store had yet to finish reporting. The example daily report now shows **0 customers** for a confirmed, complete day with no sales and **pending confirmation** when the feed is incomplete. The review note keeps the original exchange, benchmark score and separate native DAX check together. [Decision record (Chinese)](docs/reviews/01-empty-store.md)

[Original 12-task study (Chinese)](paper/STUDY.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Citation](CITATION.cff) · [MIT license](LICENSE)
