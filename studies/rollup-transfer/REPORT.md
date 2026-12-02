# Six-cell checks across six business measures

Power BI accepted 18 of 36 responses as measures. The two held-out ledgers exposed errors in 5 of them. The detail-only check missed 0/5 (0.0%) and the mixed-level check missed 0/5 (0.0%). The paired difference (D minus H) was 0.0 percentage points.

## The paired checks

Both checks used the same screening ledger. The detail-only check (D) inspected all six store-days. The mixed-level check (H) inspected both store subtotals, the grand total, and three store-days chosen before collection (North Bridge on 2025-03-03, North Bridge on 2025-03-10, South Street on 2025-03-07). Each check required all six results to match.

The denominator for a miss rate is the count of defined measures that failed at least once across the 18 cells of the two held-out ledgers. A wrong number, an unexpected BLANK or a candidate evaluation error counts as a failure. Each response contributes at most one miss per check.

| Responses | Attempts | Defined | Failed on held-out ledgers | D missed | H missed | Both missed | D alone missed | H alone missed | Both caught |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 36 | 18 | 5 | 0/5 (0.0%) | 0/5 (0.0%) | 0 | 0 | 0 | 5 |
| Distinct customers | 6 | 4 | 1 | 0/1 (0.0%) | 0/1 (0.0%) | 0 | 0 | 0 | 1 |
| Trading days | 6 | 3 | 0 | — (0 eligible) | — (0 eligible) | 0 | 0 | 0 | 0 |
| Gross margin | 6 | 3 | 0 | — (0 eligible) | — (0 eligible) | 0 | 0 | 0 | 0 |
| Mean daily revenue | 6 | 2 | 2 | 0/2 (0.0%) | 0/2 (0.0%) | 0 | 0 | 0 | 2 |
| Peak daily revenue | 6 | 3 | 2 | 0/2 (0.0%) | 0/2 (0.0%) | 0 | 0 | 0 | 2 |
| Revenue | 6 | 3 | 0 | — (0 eligible) | — (0 eligible) | 0 | 0 | 0 | 0 |
| phi4-mini | 18 | 1 | 1 | 0/1 (0.0%) | 0/1 (0.0%) | 0 | 0 | 0 | 1 |
| qwen-coder-7b | 18 | 17 | 4 | 0/4 (0.0%) | 0/4 (0.0%) | 0 | 0 | 0 | 4 |

D accepted 13/36 (36.1%) of all responses and H accepted 13/36 (36.1%). The engine rejected 18 at definition. The extractor found no expression in 0 responses. Of the defined measures, 13 passed every held-out cell.

## Exact duplicates

Within each task and model, expressions with identical text count once in the table below. Each failed extraction retains its own response ID.

| Responses | Attempts | Defined | Failed on held-out ledgers | D missed | H missed | Both missed | D alone missed | H alone missed | Both caught |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Unique expressions per task and model | 29 | 11 | 4 | 0/4 (0.0%) | 0/4 (0.0%) | 0 | 0 | 0 | 4 |

## Correct detail with an incorrect subtotal or grand total

On the screening ledger, 0 responses got every store-day right and at least one subtotal or grand total wrong. The table below includes any such case on any of the three ledgers, with its first failing total.

No response met that condition on any ledger.

## Response-level evidence

The first held-out failure is selected by ledger (A before B), then detail before subtotal before grand total, then by store and date.

| Measure | Response | D | H | Wrong values / evaluation errors on held-out ledgers | First held-out failure |
| --- | --- | --- | --- | --- | --- |
| Distinct customers | `customers-A-phi4-mini` | rejected | rejected | Definition failed | — |
| Distinct customers | `customers-B-phi4-mini` | rejected | rejected | Definition failed | — |
| Distinct customers | `customers-C-phi4-mini` | fail | fail | 0 / 18 | Held-out A store-day East Bay 2025-05-31 (expected 1, got evaluation error) |
| Distinct customers | `customers-A-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Distinct customers | `customers-B-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Distinct customers | `customers-C-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Trading days | `days-A-phi4-mini` | rejected | rejected | Definition failed | — |
| Trading days | `days-B-phi4-mini` | rejected | rejected | Definition failed | — |
| Trading days | `days-C-phi4-mini` | rejected | rejected | Definition failed | — |
| Trading days | `days-A-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Trading days | `days-B-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Trading days | `days-C-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Gross margin | `margin-A-phi4-mini` | rejected | rejected | Definition failed | — |
| Gross margin | `margin-B-phi4-mini` | rejected | rejected | Definition failed | — |
| Gross margin | `margin-C-phi4-mini` | rejected | rejected | Definition failed | — |
| Gross margin | `margin-A-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Gross margin | `margin-B-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Gross margin | `margin-C-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Mean daily revenue | `mean_day-A-phi4-mini` | rejected | rejected | Definition failed | — |
| Mean daily revenue | `mean_day-B-phi4-mini` | rejected | rejected | Definition failed | — |
| Mean daily revenue | `mean_day-C-phi4-mini` | rejected | rejected | Definition failed | — |
| Mean daily revenue | `mean_day-A-qwen-coder-7b` | rejected | rejected | Definition failed | — |
| Mean daily revenue | `mean_day-B-qwen-coder-7b` | fail | fail | 10 / 0 | Held-out A store-day East Bay 2025-06-01 (expected 100, got 50) |
| Mean daily revenue | `mean_day-C-qwen-coder-7b` | fail | fail | 10 / 0 | Held-out A store-day East Bay 2025-06-01 (expected 100, got 50) |
| Peak daily revenue | `peak_day-A-phi4-mini` | rejected | rejected | Definition failed | — |
| Peak daily revenue | `peak_day-B-phi4-mini` | rejected | rejected | Definition failed | — |
| Peak daily revenue | `peak_day-C-phi4-mini` | rejected | rejected | Definition failed | — |
| Peak daily revenue | `peak_day-A-qwen-coder-7b` | fail | fail | 12 / 0 | Held-out A store-day East Bay 2025-05-31 (expected 21, got 54) |
| Peak daily revenue | `peak_day-B-qwen-coder-7b` | fail | fail | 12 / 0 | Held-out A store-day East Bay 2025-05-31 (expected 21, got 54) |
| Peak daily revenue | `peak_day-C-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Revenue | `revenue-A-phi4-mini` | rejected | rejected | Definition failed | — |
| Revenue | `revenue-B-phi4-mini` | rejected | rejected | Definition failed | — |
| Revenue | `revenue-C-phi4-mini` | rejected | rejected | Definition failed | — |
| Revenue | `revenue-A-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Revenue | `revenue-B-qwen-coder-7b` | pass | pass | 0 / 0 | — |
| Revenue | `revenue-C-qwen-coder-7b` | pass | pass | 0 / 0 | — |

The project supplied all three synthetic ledgers. Prompt variants share a task definition and each screen reuses the same underlying transactions. Estimating the frequency of these errors in production would require a sample of production reports.
