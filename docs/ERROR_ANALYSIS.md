# Five initial responses under the engine

Both models answered twelve tasks and all 24 generations stopped naturally. Nine responses used Markdown fences. The extractor recovered a nonempty expression from all 24. On development data, 16 then failed in the engine, seven ran with a numerical or BLANK discrepancy, and one passed. [Raw responses](../artifacts/generations.json) · [Engine observations](../artifacts/development.json)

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

The last response led to a review of what information a daily report needs before displaying zero. [Store C decision](reviews/01-empty-store.md) · [Schema and task wording](../benchdata/prompts.json)
