# Contributing

A useful DAX bug report can be three rows and one number. Include the measure, the rows selected by the report filter, the value you expected and the value the engine returned. If the result is zero or `BLANK`, tell us what that display means to the person reading the report. Include the task ID and Power BI Desktop version if available. [Open a synthetic ledger issue](https://github.com/brandon672/dax-counterexamples/issues/new?template=business-ledger.yml)

## Submit a ledger

Run `python lab.py studio` and open the ledger editor. Task 05 follows payments for orders selected by month. Task 07 calculates weighted gross margin. Enter invented transactions, choose the filters, write down your expectation and download the locked JSON before revealing the engine result. [Example ledgers](examples/ledgers/README.md)

If you are participating in the independent pilot, send both locked files privately to the organizer before revealing either result. You choose separately whether the project may analyze the ledger, publish its rows or show an excerpt. [Participant instructions](studies/external-pilot/AUTHOR.md)

## Change the code

The launcher is `lab.py`. The Python implementation lives in `src/`, tests in `tests/`, and each research experiment has its own directory in `studies/`. A scoring change should include a concrete ledger and the expected cell values. [Source guide](src/README.md)

```console
python -m unittest discover -s tests -v
python lab.py bench reproduce --out runs/contribution
```

For native tests, set `DAXLAB_TEST_NATIVE=1` on Windows with Power BI Desktop installed. [Test workflow](.github/workflows/replay.yml)

## Project contributions

The GitHub maintainer for this repository is [@brandon672](https://github.com/brandon672).

The project initiator set the research goals and identified the distinction between zero customers and a store that has not finished reporting. Codex assisted with development, experiments and writing. The Store C record preserves the initiator's original words and the check that changed as a result. [Store C decision](docs/reviews/01-empty-store.md)
