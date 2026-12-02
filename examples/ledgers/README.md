# Check a measure against your own ledger

Write down a few transactions and the value you expect a report to show. Lock your prediction, then compare it with a Python calculation, a reference DAX measure and two archived model drafts. The workbench accepts receipts by order cohort (Task 05) and weighted gross margin (Task 07).

If you are taking part in the independent pilot, start with the blind participant guide and return **both** locked files before opening any example results on this page. [Participant guide](../../studies/external-pilot/AUTHOR.md)

## Write and lock a ledger

1. Run `python lab.py studio` from the repository root and open `/ledgers` at the local address printed in the terminal. For receipts, enter the orders first, then record each payment against its order ID. For margin, enter the sales date, store, revenue and cost for each line.
2. Choose a month. It selects orders by order date for receipts and sales lines by sales date for margin. Margin also accepts a store filter. Record a number, an explicit BLANK, insufficient information or an unanswered expectation. Enter ratios as decimals and currency in whole units. Add your working or the question you still need answered.
3. Choose **Lock and check**, **Lock revision**, then **Download locked ledger**. Changes to the transactions or expectations produce a linked revision when you lock again. Authoring requires only Python 3.11 or later and a browser. [Blank receipts template](template-05.json) · [Blank margin template](template-07.json)
4. On a 64-bit Windows machine with Power BI Desktop and Windows PowerShell 5.1, run the native check. The offline report gives the relevant row IDs, engine values and original formulas. Download the lock and native recording together to replay them elsewhere.

## Two recorded examples

Codex wrote both sets of transactions and expected values for software testing. Qwen and Phi supplied the archived first drafts. These are the seven example filters in the public calibration. An execution error counts as a failure on an eligible filter.

| Ledger and filter | Recorded expectation | Reference | Qwen | Phi | Scoring |
| --- | --- | ---: | ---: | ---: | --- |
| Receipts · May orders | 60 | 60 | 60 | Error | Eligible |
| Receipts · June orders | 10 | 0 | BLANK | Error | Expectation disagrees |
| Receipts · July orders | 0 | 0 | BLANK | Error | Eligible |
| Margin · May, East | BLANK | BLANK | BLANK | BLANK | Eligible |
| Margin · May, West | 0% | 0% | BLANK | 0% | Eligible |
| Margin · May, all stores | Insufficient information | −100% | BLANK | −100% | Unscored |
| Margin · June, East | Unanswered | BLANK | BLANK | BLANK | Unscored |

**Receipts.** One May order received 10 in June and 50 in July. Both belong to the May order cohort. The June order received nothing. The example expectation deliberately assigned the June receipt to June orders. Both references returned 0, and the evaluator excluded that disputed cell from model scoring. [Cell report with original ledger entries](receipts/report.html) · [Locked history](receipts/lock.json) · [Native recording](receipts/native.json)

**Margin.** The East store had no May revenue, so its margin is undefined. The West store recorded revenue and cost of 50 each, giving a margin of exactly 0%. Qwen returned BLANK for both stores. Phi distinguished the two. [Cell report with original ledger entries](margin/report.html) · [Locked history](margin/lock.json) · [Native recording](margin/native.json)

The scorer admits a cell when the author provides a number or an explicit BLANK and both references agree with it. If a reference fails, the references disagree, or the author records an unresolved expectation, the report shows the available observations and leaves the cell unscored.

## Run from the command line

The first two commands create a blank JSON template and lock a completed draft. Replace `path/to/completed-draft.json` with the file you filled in. Use `--previous` with an existing lock when recording a revision. Each output path must be new.

```console
python lab.py ledger template --task 07 --out runs/my-margin.json
python lab.py ledger lock path/to/completed-draft.json --out runs/my-lock.json
python lab.py ledger review runs/my-lock.json --out runs/my-live-review
python lab.py ledger replay examples/ledgers/margin/lock.json --recording examples/ledgers/margin/native.json --out runs/my-replay
```

Only `review` calls the native engine. Set `PBI_DESKTOP_BIN` if Power BI Desktop is installed in a custom location. Offline replay uses the Python standard library. A review folder contains `report.html`, `evaluation.json`, `lock.json` and `native.json`. The digest binds the recording to the locked data and expectations. Check all revisions for names, transactions and private notes before sharing.
