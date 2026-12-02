# Contributing a ledger or a failing measure

A few rows are usually enough. For a measure that gives the wrong answer, include the task ID, expression, ledger and filter IDs, engine version, expected value and observed value. If the expected result is BLANK or zero, say what that means in the report.

## Write a ledger before revealing the answer

Run `python studio.py` and open the ledger editor. Task 05 follows cash receipts for a cohort of orders. Task 07 calculates a weighted gross margin. Enter synthetic transactions, select the month or store, and write down your expectation and reason. Download the locked JSON before revealing the engine comparison. Drafts and revisions preserve what you knew at each step. [Ledger examples](examples/ledgers/README.md)

If you are taking part in the external pilot, return both locked files privately as arranged with the organizer before looking at either result. Permission to analyze a ledger, publish its rows and show a specific excerpt are separate decisions. To share a public example outside the pilot, use the GitHub issue form. Public issues display your account name. [Participant guide](studies/external-pilot/AUTHOR.md) · [Issue form](.github/ISSUE_TEMPLATE/business-ledger.yml)

## Extend or verify the benchmark

For a new task, specify aggregation grain, relationship direction, filter behavior and the meaning of an empty selection. Supply a schema, an independent Python calculation, a reference DAX measure and a ledger small enough to check by hand. Give a new evaluation set its own version. A change to scoring should come with a regression case and the counts that changed.

```console
python -m unittest discover -s tests -v
python bench.py reproduce --out runs/contribution
```

For native adapter tests on a Windows x64 installation with Power BI Desktop:

```powershell
$env:DAXLAB_TEST_NATIVE = '1'
python -m unittest discover -s tests -p test_native_engine.py -v
```

## Who contributed what

The project initiator set the research and publication goals and challenged the assumption that a missing store submission means zero buyers. Codex assisted with implementation, experiment collection, analysis and writing. The original review remarks are published alongside the scoring decision. For task 02 the initiator delegated the wording of both model reminders to Codex. The two example ledgers in the external pilot were written within the project. [Store C decision](docs/reviews/01-empty-store.md) · [Feedback study](studies/feedback/README.md)
