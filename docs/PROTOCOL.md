# The twelve-task benchmark protocol

The benchmark asks two questions. With at most four cell reads, which test selection rules expose a wrong measure? Given one more model call on the same failed draft, does showing a failing ledger help the revision pass a different ledger?

A draft is one model's first answer to one task. Each repair condition starts from the same draft. The study reports passes on public checks, on held-out checks and on both. Cells from one formula share an implementation and count as repeated observations.

## Ledgers and expected results

The twelve Chinese tasks span four business families. Each specifies tables, column types, relationship directions and supported filters. The models received the frozen prompts in [prompts.json](../benchdata/prompts.json). Each task has a baseline ledger, a development ledger and two separately written held-out ledgers. The same filters apply to all four. This tests transfer to new transactions under familiar filters.

The development ledger supplies up to three extra probes. In the largest leaf fact table, keep the last n−1 rows, the last floor(n/2) rows or the last row. Duplicate lengths are evaluated once. Parent tables, dimension tables and filters stay in place.

An independent Python function computes the business result from rows and filters. The Tabular engine evaluates both a separately written reference measure and each candidate on the same input. Scoring first requires the Python and DAX references to agree. The dataset also includes hand-calculated anchors. BLANK is a distinct value. The absolute and relative numeric tolerances are both 1e−8.

## Generation and feedback

Two fixed Q4_K_M models each answered all twelve tasks once. The archive preserves the prompts, raw responses, model hashes, settings and stopping reasons. Extraction accepts a single code fence or a measure assignment. Infrastructure failure stops collection. Extraction, DAX and numerical errors remain in the results.

For an executable draft with a public discrepancy, the pool consists of failing cells whose full feedback fits in 1,100 characters. The compact case ranks them by transaction-row count, number of filters, serialized length, then ledger and filter IDs.

| Repair arm | What the model sees |
| --- | --- |
| Ordinary | The compact case's filter, expected value and actual value |
| Compact | The same information plus the chosen ledger's transaction rows |
| Random | A uniformly sampled eligible failing cell and its rows, using a seed derived from the draft ID |
| Compiler | One diagnostic when execution or extraction failed and there was no public numerical discrepancy |

Each revision used a fresh conversation with the same model and one generation attempt. No prompt contained the reference measure, the Python answer function or held-out observations. A draft passing the public checks received no repair. The three numerical arms share a character ceiling and can produce identical prompts or revisions.

The screening comparison reuses recorded development values. Fixed selection uses prescribed baseline and development positions. Data-only selection uses the default view of each ledger. Filter-only selection stays on the baseline ledger. Joint selection walks a fixed order across development, reduced and baseline ledgers. Random selection shuffles with seeds 0 through 30. All have a four-read ceiling. The average reads are reported separately. These are cell-read counts; the experiment did not time an engine speedup.

## Evidence and limits

| Archive | Contents |
| --- | --- |
| [Initial responses](../artifacts/generations.json) and [revisions](../artifacts/repairs.json) | Input, raw output, model identity and request measurements |
| [Development observations](../artifacts/development.json) | Engine values available when building repair jobs |
| [Final observations](../artifacts/final.json) | Engine results and diagnostics used for final scoring |
| [Experiment](../src/experiment.py) and [analysis](../src/study.py) | Input checks, feedback selection, scoring and report generation |

The ledgers, task definitions and two references were designed within this project. They can share a mistaken business assumption. The held-out files became public at release. A study that tunes against them needs fresh evaluation ledgers. [English paper](../paper/en/benchmark-study.pdf) · [Local inference setup](local-inference.md)
