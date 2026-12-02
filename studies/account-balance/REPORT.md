# Which closing-balance errors can six cells catch?

Power BI accepted 2 of 6 responses as measures. The engine rejected 4 at definition and the extractor found no expression in 0. Across 18 cells on two held-out ledgers, 2 defined measures failed.

The detail-only check (D) inspects all six account-days. The mixed-level check (H) inspects three account-days, both account subtotals and the grand total. A response clears a check only if all six values match. A miss in the table means that a check accepted a measure the held-out ledgers showed was wrong.

| Responses | Attempts | Defined | Failed on held-out ledgers | D missed | H missed | Both missed | D alone missed | H alone missed | Both caught |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 6 | 2 | 2 | 1 | 0 | 0 | 1 | 0 | 1 |
| phi4-mini | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| qwen-coder-7b | 3 | 2 | 2 | 1 | 0 | 0 | 1 | 0 | 1 |
| Unique expressions within each model | 6 | 2 | 2 | 1 | 0 | 0 | 1 | 0 | 1 |

The detail-only check missed 1/2 failed measures. The mixed-level check missed 0/2. The paired difference (D minus H) was 50.0 percentage points.
Across all 6 responses, D accepted 1 and H accepted 0.

## Where the failures occurred

Of the nine cells in the screening ledger, a faulty measure must fail between one and three for a choice of six cells to make a difference. If it fails four or more, every six-cell selection catches it. Zero means the screening ledger exposed no failure.

| Wrong screening cells | Responses | Response IDs |
| --- | ---: | --- |
| 0 | 0 | — |
| 1-3 | 1 | `balance-A-qwen-coder-7b` |
| 4-9 | 1 | `balance-B-qwen-coder-7b` |

| Faulty measures missed | Selections out of 84 |
| ---: | ---: |
| 0 | 83 |
| 1 | 1 |

All 84 selections reuse the same nine cells and responses.

## First held-out failure and missing-account checks

Each ledger also contains an account whose only snapshot predates the reporting period. Its expected closing balance is BLANK. These three separate checks do not count toward either screen or the held-out failure total. The last column lists their results in screening ledger, A, B order.

| Response | D / H | Wrong screening cells | A wrong values / evaluation errors | B wrong values / evaluation errors | First held-out failure | Missing-account results |
| --- | --- | ---: | --- | --- | --- | --- |
| `balance-A-phi4-mini` | Definition failed | — | — | — | — | — |
| `balance-B-phi4-mini` | Definition failed | — | — | — | — | — |
| `balance-C-phi4-mini` | Definition failed | — | — | — | — | — |
| `balance-A-qwen-coder-7b` | pass / fail | 3 | 3 / 0 | 0 / 0 | Held-out A, A11 subtotal (expected -27, got BLANK) | pass / pass / pass |
| `balance-B-qwen-coder-7b` | fail / fail | 9 | 9 / 0 | 9 / 0 | Held-out A, A11 on 2025-04-29 (expected 55, got 971) | 230 / -400 / 1105 |
| `balance-C-qwen-coder-7b` | Definition failed | — | — | — | — | — |

Match each response to its nine screening cells, expected balances and actual values in [the machine-readable results](summary.json).
