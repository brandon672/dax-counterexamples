# Run the lab

Use Python 3.11 or later from the repository root. The replay commands use the Python standard library and the recorded Power BI results. They work offline on Windows, macOS and Linux.

| Command | What you get |
|---|---|
| `python lab.py replay` | The context study, scores for 60 first drafts and 14 revisions, single-store deletions and the original closing-balance report. |
| `python lab.py probe` | [Context study](../studies/context-search/README.md) · Rebuild four search policies, classify native outcomes and verify the deletion proofs and bounded checks. |
| `python lab.py minimize` | The recorded ddmin searches, their native results and a single-deletion check for every remaining row. |
| `python lab.py studio` | A local browser workbench for writing and evaluating DAX measures. |
| `python lab.py bench list` | The twelve tasks in the original benchmark, with their identifiers for use with `bench prompt` and `bench check`. |

The [interactive case](https://brandon672.github.io/dax-counterexamples/) opens on the three transactions that expose the returning-buyer error. The [paper](../studies/papers/en/dax-counterexample-lab.pdf) describes the experiments and the boundaries of each result.

Run `python lab.py probe replay --html runs/context-search.html` to create the interactive lab in a fresh file. Add `--out runs/context-tables` to export the five verified JSON tables. Run `python studies/context-search/cegis_repair.py replay` to verify the [four-arm repair study](../studies/context-search/cegis.md) offline.

Run `python lab.py probe pool` to replay [684 unranked pairs and partitions](../studies/context-search/README.md#unranked-scenario-pool) across ten indicators. Run `python lab.py probe axioms` for the [ten-indicator axiom audit](../studies/context-search/README.md#axiom-calibration-across-ten-indicators). The older three-indicator search remains available as `python lab.py probe replay --archive studies/context-search/pilot.zip`.

Run `python lab.py probe search --check` to reconstruct the [four-policy comparison](../studies/context-search/budgets.md). Run `python lab.py probe verify` to replay the [bounded checks and joint deletion certificates](../studies/context-search/README.md#joint-reduction-and-bounded-verification). Both work offline.

For a live check on Windows with Power BI Desktop, try `python lab.py probe --task 03 --formula examples/empty-paid-set.dax --budget 1 --bounded 1`. The input is a measure expression without the measure name. The custom path needs no reference formula or API key.

## Reproduce the paper

Run `python lab.py replay --cross-model` to verify the six settings alone. The command checks the source digest, reconstructs each request, and scores each archived native result against the Python reference. The ten-by-six table is included in the [cross-model evidence bundle](../studies/cross-model/six-settings.zip) under `six-settings/comparison.md`.

Run `python lab.py minimize replay --case A` to see the certificate for the three-transaction ledger. Cases B and C cover the larger returning-buyer ledger and the original closing-balance error. The [reduction report](../studies/minimization/README.md) lists the exact deletion reasons and the timing of the original live runs.

Run `python lab.py replay --repair` to verify the seven paired repairs from the frozen requests and held-out observations. Run `python lab.py replay --single-store` to verify both one-store outcomes shown by the [interactive ledger](https://brandon672.github.io/dax-counterexamples/).

In the closing-balance study, `python lab.py replay --out runs/balance-review` writes `REPORT.md`, `summary.json` and `controls.json` to a new directory. The command also accepts the historical `--native` and `--generations` inputs.

## Check a new measure

Live scoring needs Windows x64, Windows PowerShell and Power BI Desktop. Start `python lab.py studio` and open the local URL printed in the terminal. To inspect the receipt-date example from the command line, run

```console
python lab.py bench prompt --task 04
python lab.py bench check --task 04 --formula examples/receipt-by-order.dax
python lab.py bench check --task 04 --formula examples/receipt-by-deposit.dax
```

An order worth 80 was placed in January and paid in February. Counting cash on the order date puts 80 into January. Counting it on the receipt date puts zero there. Across the original native checks, these two measures passed 8/30 and 30/30 cells respectively. Each run saves its HTML report and observed values. [Ledger examples](../examples/ledgers/README.md)

## Earlier studies

| Evidence | Offline reproduction |
|---|---|
| Twelve benchmark tasks, first attempts and repairs | `python lab.py bench reproduce --out runs/benchmark` |
| Six-cell screening transfer | `python studies/rollup-transfer/run_study.py replay --out runs/six-cell` |
| Date-axis study | `python studies/matrix-context/frozen/study.py replay --out runs/date-axis` |

To check a fresh copy of committed HEAD, run `python -B tests/verify_checkout.py`. Add `--native` on Windows with Power BI Desktop installed. The helper exports tracked files, runs the tests and the offline checks in the replay workflow, then removes its checkout and temporary outputs even on failure. Uncommitted changes are excluded.

The historical study and collection commands remain available through `python lab.py tools`. The repository tests run with `python -m unittest discover -s tests -v`. [Contribution guide](../.github/CONTRIBUTING.md) · [Releases](https://github.com/brandon672/dax-counterexamples/releases)
