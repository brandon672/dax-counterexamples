# Check a measure against your own ledger

If a customer orders in May and pays in June, which month should get the receipt? In this workbench you record the transactions and lock your prediction before comparing it with a Python calculation, a reference DAX measure and two archived model drafts. The two exercises cover receipts by order cohort (Task 05) and weighted gross margin (Task 07).

## Write and lock a ledger

1. For the authoring steps, you need only Python 3.11 or later and a browser. Run `python lab.py studio` from the repository root and open `/ledgers` at the local address printed in the terminal. For receipts, enter orders first so that each payment can refer to its order ID. For margin, each line needs a sales date, store, revenue and cost.
2. When you select a month, receipts follow the order date, while margin follows the sales date and also accepts a store filter. You can predict a number or an explicit BLANK, mark the information as insufficient or leave the question unanswered. Enter ratios as decimals and currency in whole units, then add your working or the question you still need answered.
3. Choose **Lock and check**, **Lock revision**, then **Download locked ledger**. If you change a transaction or an expectation, the next lock links the revised ledger to its predecessor. [Blank receipts template](template-05.json) · [Blank margin template](template-07.json)
4. To evaluate your ledger in the native engine, run the check on 64-bit Windows with Power BI Desktop and Windows PowerShell 5.1. The offline report identifies the relevant rows, engine values and original formulas. Download the lock and native recording together so that you can replay the result elsewhere.

## Two recorded examples

The public calibration uses two synthetic ledgers with seven filters, including deliberately disputed and unanswered expectations. Because a disagreement with either reference calls the prediction itself into question, we score the archived Qwen and Phi drafts only where both references agree with the recorded expectation. Once a filter qualifies, an execution error counts as a failure.

| Ledger and filter | Recorded expectation | Reference | Qwen | Phi | Scoring |
| --- | --- | ---: | ---: | ---: | --- |
| Receipts · May orders | 60 | 60 | 60 | Error | Eligible |
| Receipts · June orders | 10 | 0 | BLANK | Error | Expectation disagrees |
| Receipts · July orders | 0 | 0 | BLANK | Error | Eligible |
| Margin · May, East | BLANK | BLANK | BLANK | BLANK | Eligible |
| Margin · May, West | 0% | 0% | BLANK | 0% | Eligible |
| Margin · May, all stores | Insufficient information | −100% | BLANK | −100% | Unscored |
| Margin · June, East | Unanswered | BLANK | BLANK | BLANK | Unscored |

**Receipts.** A May order received 10 in June and 50 in July, so both payments belong to the May order cohort. Although the June order received nothing, we deliberately assigned the June payment to June orders in the recorded expectation. Because both references returned 0, the evaluator excluded that disputed cell from model scoring.

[Cell report with original ledger entries](receipts/report.html) · [Locked history](receipts/lock.json) · [Native recording](receipts/native.json)

**Margin.** East had no May revenue, which leaves its margin undefined. West, with revenue and cost of 50 each, had a margin of exactly 0%. Qwen returned BLANK for both stores, while Phi distinguished a zero margin from an undefined one.

[Cell report with original ledger entries](margin/report.html) · [Locked history](margin/lock.json) · [Native recording](margin/native.json)

Predicting BLANK means you expect the measure to return an empty value. Leaving the question unanswered, by contrast, gives the evaluator no prediction to score. If either reference fails or the two disagree, the report likewise shows the available observations without assigning a score.

## Run from the command line

The first command creates a blank JSON template. Once you have filled it in, substitute the completed file for `path/to/completed-draft.json` in the second command to lock your prediction. When recording a revision, pass the existing lock with `--previous` and choose a fresh path for each output.

```console
python lab.py ledger template --task 07 --out runs/my-margin.json
python lab.py ledger lock path/to/completed-draft.json --out runs/my-lock.json
python lab.py ledger review runs/my-lock.json --out runs/my-live-review
python lab.py ledger replay examples/ledgers/margin/lock.json --recording examples/ledgers/margin/native.json --out runs/my-replay
```

Only `review` starts the native engine, so a machine with the Python standard library can replay an existing recording. If Power BI Desktop is installed in a custom location, set `PBI_DESKTOP_BIN` before running the review.

Each review folder contains `report.html`, `evaluation.json`, `lock.json` and `native.json`. A digest binds the recording to the locked transactions and expectations. Since a revision can carry earlier entries forward, check every version for names, transactions and private notes before sharing.
