# What changes if an empty store may return BLANK?

Benchmark v1.0.0 · Audit format 1

Task 01 asks how many distinct customers bought something. It leaves open what a report should display when the store has no transactions. The frozen reference expects zero. This audit also accepts BLANK when the filter selects no sales rows and the reference returns zero. It verifies the row count against the sales ledger and applies the same engine observations under both rules. An execution error still fails.

Each arrow compares the number of formulas passing under the frozen and alternative rules. A formula must pass every cell in the column's partition. Development includes the base, development and probe ledgers.

| Responses | Formulas | Passed development | Passed held-out | Passed all cells |
| --- | ---: | ---: | ---: | ---: |
| Initial responses, all tasks | 24 | 1 → 2 | 1 → 2 | 1 → 2 |
| Archived revisions, all tasks | 37 | 0 → 3 | 0 → 3 | 0 → 3 |
| Task 01 · Initial responses | 2 | 0 → 1 | 0 → 1 | 0 → 1 |
| Task 01 · Ordinary numerical feedback | 1 | 0 → 1 | 0 → 1 | 0 → 1 |
| Task 01 · Random counterexample | 1 | 0 → 1 | 0 → 1 | 0 → 1 |
| Task 01 · Compact counterexample | 1 | 0 → 1 | 0 → 1 | 0 → 1 |
| Task 01 · Execution or format diagnostic | 1 | 0 → 0 | 0 → 0 | 0 → 0 |

## Results for each task 01 formula

| Formula | Development | Held-out | All cells |
| --- | --- | --- | --- |
| `initial-qwen-coder-7b-01` | Value mismatch → Pass | Value mismatch → Pass | Value mismatch → Pass |
| `initial-phi4-mini-01` | Execution or format error | Execution or format error | Execution or format error |
| `ordinary-qwen-coder-7b-01` | Value mismatch → Pass | Value mismatch → Pass | Value mismatch → Pass |
| `random-qwen-coder-7b-01` | Value mismatch → Pass | Value mismatch → Pass | Value mismatch → Pass |
| `compact-qwen-coder-7b-01` | Value mismatch → Pass | Value mismatch → Pass | Value mismatch → Pass |
| `compiler-phi4-mini-01` | Execution or format error | Execution or format error | Execution or format error |

The verdict changed in 32 formula–ledger–filter combinations (28 in development and 4 held out). These changes cover 8 distinct ledger–filter combinations. The cell-level audit gives each transaction count, observed value and verdict. [Cell-level audit](audit.json)

## Why the revision count changes

Only drafts that failed development under the frozen rule received feedback. Under the alternative rule, 3 archived revision calls would have been skipped because their initial response already passed. The table gives the scores those existing revisions would receive. Estimating the effect of feedback under a different eligibility rule would require new model calls.
