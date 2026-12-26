# Can Store C report zero customers?

Store C was open today, yet its sales ledger is empty. Perhaps nobody bought anything, or perhaps the store has yet to send its transactions. Until someone confirms that the submission is complete, the daily report has no basis for recording **0** buyers.

## Check the daily close before counting buyers

All four stores in this example were open on the same day. Since the transaction count cannot establish whether a submission is complete, the reporting process records `StoreClose[IsComplete]` separately. Every store has one row in `StoreClose`, even if it has no rows in `Sales`.

| Store | Submission | Transactions received | Distinct buyers in received rows | Daily report |
| --- | --- | --- | ---: | --- |
| A | Complete | X bought twice and Y once | 2 | 2 |
| B | Complete | None | 0 | 0 |
| C | Unconfirmed | None | 0 | Pending confirmation |
| D | Unconfirmed | One purchase | 1 | Pending confirmation |

Stores B and C look identical in the sales ledger, but only B has confirmed the close and can report zero buyers. Store D illustrates why the first transaction to arrive cannot settle the question either. Although a customer has already made a purchase, more transactions could follow before the store finishes reporting. For both C and D, the measure returns DAX BLANK and the report displays “Pending confirmation”.

The command `python examples/daily_close.py` replays both measures for all four stores. On Windows with Power BI Desktop installed, adding `--live` runs the same checks afresh. [Executable example](../../examples/daily_close.py) · [Native record](../../examples/daily-close-record.json)

## How the scoring rule affects the benchmark

The earlier benchmark had no `StoreClose` table, so the measure could see only the transactions that had arrived. On task 01, Qwen counted two buyers at A, one at B and two distinct buyers across both. At C, [DISTINCTCOUNT](https://learn.microsoft.com/en-us/dax/distinctcount-function-dax) returned BLANK where the frozen reference required 0, even though the [prompt](../../src/benchdata/prompts.json) left the empty-store convention open.

To isolate the effect of that choice, we rescored the archived answers under one narrow exception. On task 01, the alternative rule accepts either 0 or BLANK when the filter selects no transactions and the reference expects 0. Every other verdict stays the same, including each execution error, and the original benchmark retains its published scores.

| Passed every held-out ledger | Frozen rule | Alternative rule |
| --- | ---: | ---: |
| Initial responses (24) | 1 | 2 |
| Previously generated revisions (37) | 0 | 3 |

Under the alternative rule, seven development cells and one held-out cell in Qwen’s initial response changed from a mismatch to a pass. All three newly passing revisions came from that same draft. Since it would already have passed development, none of those repair calls would have run under the alternative rule. [Cell-level audit](audit/audit.json)
