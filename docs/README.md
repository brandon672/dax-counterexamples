# Run the lab

[v3.0.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.0.0) · [Online context lab](https://brandon672.github.io/dax-counterexamples/context-search.html) · [v3.0 paper (PDF)](https://brandon672.github.io/dax-counterexamples/context-search.pdf)

For offline use, open the [local context lab](context-search.html) directly in a browser. In **Witnesses**, switch between the original and modified filters or between A, B and their union. Open the certificate to see why each row or selected member stayed. To explore the [v2.1.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0), try deleting a row in the [three-transaction demo](index.html#witness).

Use Python 3.11 or later from the repository root. The replay commands use the Python standard library and recorded Power BI results. They work offline on Windows, macOS and Linux. On Windows you can substitute `py -3` for `python`.

| Command | What you get |
|---|---|
| `python lab.py replay` | The context study, scores for 60 first drafts and 14 revisions, single-store deletions and the original closing-balance report. |
| `python lab.py probe verify` | [Context study](../studies/context-search/README.md) · Rebuild the four search policies and verify bounded checks and deletion proofs. |
| `python studies/context-search/cegis_repair.py replay` | The [two-turn repair study](../studies/context-search/cegis.md), including the public regression guard and held-out scores. |
| `python lab.py minimize` | The recorded ddmin searches, their native results and a single-deletion check for every remaining row. |
| `python lab.py studio` | A local workbench. Select **Context Probe** to inspect a formula against a built-in task or an uploaded JSON schema. |
| `python lab.py bench list` | The twelve tasks in the original benchmark, with their identifiers for use with `bench prompt` and `bench check`. |

Read [Searching for Counterexamples to DAX Measures](context-search.pdf) for the v3.0 research methods and [Six Checks for a DAX Measure](dax-counterexample-lab.pdf) for the original screening study.

## Audit a measure on your own schema

Run `python lab.py studio`, open the local URL and select **Context Probe**. Choose **Support billing**, **Retail sales** or **Inventory**. Each template includes a deliberately flawed measure. You can edit its tables and formula, switch templates and come back to your edits while the page stays open.

Paste a complete definition such as `Net Minutes = SUM('Work Logs'[Minutes])` or just the expression. A single `DEFINE MEASURE 'Work Logs'[Net Minutes] = …` works too. For the CLI, save the same text in a UTF-8 file and pass its path to `--formula`. A leading `[Flag] = 0` is read as a definition. To test that comparison as an expression, write `([Flag] = 0)`.

### Create a model file

Start with the retail template or infer a draft from your own CSV fact tables. Review the new JSON before running a measure. The initializer keeps any existing file intact.

```sh
python lab.py probe --init-schema model.json
python lab.py probe --init-schema stock.json --template inventory
python lab.py probe --init-schema shop.json --from-csv Sales=sales.csv Returns=returns.csv
```

The template choices are `retail`, `support` and `inventory`. The command prints a matching example to save as `measure.dax`. Try `python lab.py probe --schema model.json --formula measure.dax` on Windows with Power BI Desktop.

CSV inference reads up to 100 rows per file from one to four UTF-8, comma-separated files. The first table hosts the measure. Check the inferred row keys and entity columns, the first active ISO date (`YYYY-MM-DD`) and any inactive dates. Missing keys and axes get synthetic columns. The model retains column names and synthetic domains. Replace placeholder status values with the categories your expression tests. The draft assumes idle members leave the result unchanged. Review that assumption and select the laws that apply to your measure.

### Inspect a recorded failure

The first command replays the [support team model](../examples/custom-schema/model.json) offline. The second tests its [net minutes measure](../examples/custom-schema/measure.dax) in Power BI.

```sh
python lab.py probe --replay-custom examples/custom-schema/sample.zip --html runs/support.html
python lab.py probe --schema examples/custom-schema/model.json --formula examples/custom-schema/measure.dax --budget 8 --out runs/support.zip --html runs/support-live.html
```

Open `runs/support.html` and switch between A, B and their union. The measure averages team balances. The two parts return 37 and 27 minutes, yet the union returns 33⅔. Additivity would require 64 given those two outputs. That comparison alone cannot tell us which outputs are right.

Expand **1-minimal certificate** to inspect the four remaining fact rows, three selected teams and one date. Every further deletion either empties a required selection or leaves a part without a row in one of the two facts. All eight deletions therefore fail the contract check before engine execution. Minimality holds for these deletion operations and this contract.

### JSON contract

Use a UTF-8 object up to 32 KiB. The [example](../examples/custom-schema/model.json) shows all seven fields. Choose either `--schema` or a built-in `--task`. If you omit both output flags, a live `--schema` run writes a timestamped ZIP and HTML under `runs/`.

You can reuse `--out` and `--html` paths while editing a measure. Each file is replaced atomically. Choose distinct filenames to keep earlier results. Local exports cannot write into the repository's `studies/` directory. New external models use synthetic calendars in 2025. Older ZIPs replay with their original dates.

| Field | Contract |
|---|---|
| `schema` | Map table names to column names and types. Use `string`, `dateTime`, `int64` or `double`. Supply two dimension tables and one to four facts, up to 24 columns per table. |
| `axes` | Optional. Map `entity` and `date` to two-element arrays of table and column names. Defaults are `E[Entity]` (string) and `D[Date]` (dateTime). |
| `measure_table`, `keys` | Name the measure's fact table. Map each fact to its unique generated `int64` row ID. |
| `relationships` | Each entry names `fromTable`, `fromColumn` (fact), `toTable`, `toColumn` (axis). Each fact needs one active link to each axis. Additional roles can set `active` to `false`. The default `direction` is `oneDirection` from dimension to fact. A single-fact model may have one active `bothDirections` link. |
| `domains` | Optional. Give each non-key fact field a list of 1–32 sample values of its type, including `null` if appropriate. Use ISO dates. The generator fills unspecified fields and constructs all keys. |
| `axioms` | Select one or more of the laws below. Each applies to **both** entity and date partitions or extensions. |

* `idle_member_invariance` requires an unchanged value, including BLANK, after adding a member missing from every related fact column.
* `additive_partition` requires the union to equal the sum of disjoint parts.
* `non_negative_subadditivity` requires integer counts, zero on empty sets, and a union between the larger part and the sum.
* `convex_combination_bounds` requires a union between the two part values. Use it for means or ratios only when both weights are positive.

For sums and means the generator requires visible rows in every fact in both parts. The user must ensure these rows yield numeric results and meet any business eligibility or weight conditions. A BLANK in a partition violates that contract. Choose laws carefully. A balance that adds across accounts can still be nonadditive over time. Use the [built-in laboratory](context-search.html) for task-specific assumptions.

Each seed produces 72 synthetic cases. The adaptive policy uses structural signals and previous candidate outputs. It stops at the first violation or the query budget. Reduction preserves the failure and validates every single deletion. A miss leaves other inputs untested. Bounded checks are available for built-in tasks 01, 03, 04 and 07 only. Studio's risk preview works without Power BI. Its native runs use the local engine. Download the ZIP or HTML before stopping Studio. Both can contain the expression and model details.

## Reproduce the v3.0 research report

Run `python studies/papers/check_context.py` to check the [manuscript](../studies/papers/en/context-search.md) against the archived evidence. To rebuild the self-contained lab and its five verified JSON tables, choose a new directory for `--out`. The HTML report can reuse an existing path.

```console
python lab.py probe replay --html runs/context-search.html --out runs/context-tables
```

Open `runs/context-search.html` offline. The replay workflow compares the rebuilt HTML with [the checked-in page](context-search.html) byte for byte.

Run `python lab.py probe pool` to replay [684 unranked pairs and partitions](../studies/context-search/README.md#unranked-scenario-pool) across ten indicators. Run `python lab.py probe axioms` for the [ten-indicator axiom audit](../studies/context-search/README.md#axiom-calibration-across-ten-indicators). The older three-indicator search remains available as `python lab.py probe replay --archive studies/context-search/pilot.zip`.

Run `python lab.py probe search --check` to reconstruct the [four-policy comparison](../studies/context-search/budgets.md). Run `python lab.py probe verify` to replay the [bounded checks and joint deletion certificates](../studies/context-search/README.md#joint-reduction-and-bounded-verification). Both work offline.

For a live check on Windows with Power BI Desktop, try `python lab.py probe --task 03 --formula examples/empty-paid-set.dax --budget 1 --bounded 1`. The custom path needs no reference formula or API key.

## Reproduce the v2.1.0 release paper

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

## Generate new responses

For a fresh local run on Windows x64 with a Vulkan GPU, set `DAXLAB_LLM_HOME` to a directory outside the repository. Run `python lab.py prepare_inference` to download the [pinned runtime and model weights](../src/inference_manifest.json), then follow the generation commands in the relevant study. Offline replay needs no downloads.

## Earlier studies

| Evidence | Offline reproduction |
|---|---|
| Twelve benchmark tasks, first attempts and repairs | `python lab.py bench reproduce --out runs/benchmark` |
| Six-cell screening transfer | `python studies/rollup-transfer/run_study.py replay --out runs/six-cell` |
| Date-axis study | `python studies/matrix-context/frozen/study.py replay --out runs/date-axis` |

To check a fresh copy of committed HEAD, run `python -B tests/verify_checkout.py`. Add `--native` on Windows with Power BI Desktop installed. The helper exports tracked files, runs the tests and the offline checks in the replay workflow, then removes its checkout and temporary outputs even on failure. Uncommitted changes are excluded.

The historical study and collection commands remain available through `python lab.py tools`. The repository tests run with `python -m unittest discover -s tests -v`. [Contribution guide](../.github/CONTRIBUTING.md) · [Releases](https://github.com/brandon672/dax-counterexamples/releases)
