# The twelve-task benchmark protocol

The benchmark asks two questions. With at most four cell reads, which test selection rules expose a wrong measure? Given one more model call on the same failed draft, does showing a failing ledger help the revision pass a different ledger?

A draft is one model's first answer to one task. Each repair condition starts from the same draft. The study reports passes on public checks, on held-out checks and on both. Cells from one formula share an implementation and count as repeated observations.

## Ledgers and expected results

The twelve Chinese tasks span four business families. Each specifies tables, column types, relationship directions and supported filters. The models received the frozen prompts in [prompts.json](../../src/benchdata/prompts.json). Each task has a baseline ledger, a development ledger and two separately written held-out ledgers. The same filters apply to all four. This tests transfer to new transactions under familiar filters.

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
| [Initial responses](artifacts/generations.json) and [revisions](artifacts/repairs.json) | Input, raw output, model identity and request measurements |
| [Development observations](artifacts/development.json) | Engine values available when building repair jobs |
| [Final observations](artifacts/final.json) | Engine results and diagnostics used for final scoring |
| [Experiment](../../src/experiment.py) and [analysis](../../src/study.py) | Input checks, feedback selection, scoring and report generation |

The ledgers, task definitions and two references were designed within this project. They can share a mistaken business assumption. The held-out files became public at release. A study that tunes against them needs fresh evaluation ledgers. [Papers and results](../papers/README.md) · [Local inference setup](../../docs/README.md#generate-new-responses)

## Five initial responses

Both models answered twelve tasks and all 24 generations stopped naturally. Nine responses used Markdown fences. The extractor recovered a nonempty expression from all 24. On development data, 16 then failed in the engine, seven ran with a numerical or BLANK discrepancy, and one passed. [Raw responses](artifacts/generations.json) · [Engine observations](artifacts/development.json)

| Model | Drafts | Engine error | Executed with a discrepancy | Passed development |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder-7B | 12 | 6 | 6 | 0 |
| Phi-4-mini | 12 | 10 | 1 | 1 |

The archive records a generic engine diagnostic for these failures. The readings below identify problems visible in the expressions. The records do not establish the parser's first point of failure.

| Response ID | What the expression did | Recorded observation |
| --- | --- | --- |
| `initial-qwen-coder-7b-02` | Placed `FILTER Sales[Status] = "Paid"` directly after `DISTINCTCOUNT(Sales[CustomerID])`. Removing the Markdown fence leaves the malformed expression intact. | January on `02-dev` expected two paying customers. The engine returned an error. |
| `initial-phi4-mini-02` | Passed a filtered table to `DISTINCTCOUNT`, which takes a column, and referred to `Dates[Date]` in a schema that defines `D[Date]`. | The same January cell failed during execution. |
| `initial-phi4-mini-11` | Wrote `Orders[OrderID] IN GROUP BY (Orders[OrderID])`, using SQL-style grouping inside DAX. | Both `11-base` and `11-dev` returned errors. |
| `initial-qwen-coder-7b-11` | Filtered the refunds table and counted order IDs in the parent. The one-way relationship runs from orders to refunds. | Returned 1 for January and February. Expected 1/3 and 0. Two qualifying January refunds belonged to the same order. |
| `initial-qwen-coder-7b-01` | Counted distinct buyers correctly across stores. With no sales at Store C the measure returned BLANK. | Seven development discrepancies came from the empty-set convention. Task 01 had omitted the explicit zero rule used in task 02. |

The last response led to a review of what information a daily report needs before displaying zero. [Store C decision](../../docs/reviews/01-empty-store.md) · [Schema and task wording](../../src/benchdata/prompts.json)

In the [paired feedback study](../feedback/README.md), each model retried task 02 with a hint specific to its draft. The Qwen hint focused on which purchases qualified. The Phi hint asked the model to check the date table and the argument to `DISTINCTCOUNT`. [Original task-design notes in Chinese](https://github.com/brandon672/dax-counterexamples/blob/ad403d0f4bd908d54470c873ac975251632d8015/docs/pilot-task-notes.zh-CN.md)
