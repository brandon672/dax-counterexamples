# Can Store C report zero customers?

On December 1, 2026, the project initiator reviewed task 01. The model counted two buyers at A, one at B and two distinct buyers across both. Store C had no sales rows. DAX returned BLANK there and the frozen reference expected 0. The prompt did not specify how to display an empty store. [Original task](../../src/benchdata/prompts.json) · [DAX DISTINCTCOUNT](https://learn.microsoft.com/en-us/dax/distinctcount-function-dax)

Asked whether an open store with no transactions should show zero, the initiator said the answer depended on the report. When asked whether a manager could enter zero because no transactions had arrived, they first wanted to know whether the store had really made no sales or whether the figures had failed to come through.

<details><summary>Original review remarks in Chinese</summary>

> 我觉得由随机报表决定吧，就是如果直接显示零的话就感觉不太全面这样子

> C店是因为没有真正的没有交易，还是说忘记沟通了这样子？不能没有交易传过来就是写零这样。

The first reply literally used “随机报表”. The reading above follows the clarification in the second reply.
</details>

## What changed in scoring

The original scores remain available. A sensitivity analysis accepts either zero or BLANK on task 01 only if the selected ledger contains zero transaction rows and the independent calculation returns zero. All other values and execution errors keep their original treatment.

| Passed every held-out ledger | Frozen rule | Alternative rule |
| --- | ---: | ---: |
| Initial responses (24) | 1 | 2 |
| Previously generated revisions (37) | 0 | 3 |

The additional passing initial response is Qwen's. Seven development cells and one held-out cell changed classification for that response. All three newly passing revisions descended from it. If the alternative rule had been in place during collection, the first response would already have passed and those repair calls would never have been made. [Cell-level audit](audit/audit.json)

## What changed in the daily report

The original sales table has no reporting-status field. The separate daily-close example adds one and assumes all four stores were open. A store with an unconfirmed submission receives a DAX BLANK and a “Pending confirmation” label in the report. The following values were recorded on the native engine.

| Store | Submission and rows received | Counting rows alone, distinct buyers | Daily report |
| --- | --- | ---: | --- |
| A | Complete. X purchased twice and Y once. | 2 | 2 |
| B | Complete. No rows. | 0 | 0 |
| C | Unconfirmed. No rows. | 0 | Pending confirmation |
| D | Unconfirmed. One purchase received. | 1 | Pending confirmation |

Run `python examples/daily_close.py` to replay the eight observations. Add `--live` on Windows with Power BI Desktop for a new engine run. The initiator supplied the reporting judgment, and Codex implemented the display wording. This was an internal review. [Executable example](../../examples/daily_close.py) · [Native record](../../examples/daily-close-record.json)
