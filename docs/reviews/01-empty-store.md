# Can Store C report zero customers?

Store C was open today, but no transactions have arrived. The daily report can show **0** buyers only after the store confirms that its submission is complete. Until then, the sales ledger alone cannot distinguish a day without customers from a late submission.

## Check the daily close before counting buyers

In this single-day example, all four stores were open. Each has one row in `StoreClose`, even if it has no rows in `Sales`. The reporting process sets `StoreClose[IsComplete]` independently of the transaction count.

| Store | Submission | Transactions received | Distinct buyers in received rows | Daily report |
| --- | --- | --- | ---: | --- |
| A | Complete | X bought twice and Y once | 2 | 2 |
| B | Complete | None | 0 | 0 |
| C | Unconfirmed | None | 0 | Pending confirmation |
| D | Unconfirmed | One purchase | 1 | Pending confirmation |

Stores B and C have identical sales records for the day. B can report zero buyers because it has closed the day. C cannot. Store D shows why the first transaction to arrive is no substitute for a completed submission. For both C and D, the measure returns DAX BLANK and the report displays “Pending confirmation”.

Run `python examples/daily_close.py` to replay both measures for all four stores. Add `--live` on Windows with Power BI Desktop for a new engine run. [Executable example](../../examples/daily_close.py) · [Native record](../../examples/daily-close-record.json)

## How the scoring rule affects the benchmark

The earlier benchmark had no `StoreClose` table. In task 01, Qwen counted two buyers at A, one at B and two distinct buyers across both. At C, [DISTINCTCOUNT](https://learn.microsoft.com/en-us/dax/distinctcount-function-dax) returned BLANK. The [prompt](../../src/benchdata/prompts.json) left the empty-store convention unspecified, while the frozen reference required 0.

The original scores stand. To measure sensitivity to that convention, the alternative rule accepts either 0 or BLANK on task 01 only when the filter selects no transactions and the reference expects 0. All other results, including execution errors, retain their original scores.

| Passed every held-out ledger | Frozen rule | Alternative rule |
| --- | ---: | ---: |
| Initial responses (24) | 1 | 2 |
| Previously generated revisions (37) | 0 | 3 |

For Qwen's initial response, seven development cells and one held-out cell changed from a mismatch to a pass. All three newly passing revisions descended from this draft. Under the alternative rule the draft would already have passed development, so none of those repair calls would have run. [Cell-level audit](audit/audit.json)
