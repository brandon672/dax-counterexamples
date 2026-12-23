# Can a diagnostic rescue a failed DAX draft?

Paired feedback study · 16 failed drafts from the v1.0 benchmark

The rules matched 5 drafts. The share of revisions that ran on every cell was 1/16 with generic feedback and 0/16 with rule-based feedback.

## Outcomes by draft

Execution allows any number or valid BLANK. Each split requires a match on every cell. The final column gives mean feedback length and range.

| Drafts and feedback | N | Ran | Dev | Held-out | Transfer | Characters |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All · Generic | 16 | 1 | 0 | 0 | 0 | 74.0 (74–74) |
| All · Rule-based | 16 | 0 | 0 | 0 | 0 | 98.3 (74–202) |
| Matched · Generic | 5 | 1 | 0 | 0 | 0 | 74.0 (74–74) |
| Matched · Rule-based | 5 | 0 | 0 | 0 | 0 | 151.8 (117–202) |
| Unmatched · Generic | 11 | 0 | 0 | 0 | 0 | 74.0 (74–74) |
| Unmatched · Rule-based | 11 | 0 | 0 | 0 | 0 | 74.0 (74–74) |

Both conditions reused the same generic result for each of the 11 unmatched drafts.

## Changes on the same draft

A gain means only the rule-based revision passed. A loss means only the generic one passed.

| Drafts | Outcome | Gained | Lost | Both passed | Both failed |
| --- | --- | ---: | ---: | ---: | ---: |
| All | Execution | 0 | 1 | 0 | 15 |
| All | Development | 0 | 0 | 0 | 16 |
| All | Held-out | 0 | 0 | 0 | 16 |
| All | Transfer | 0 | 0 | 0 | 16 |
| Matched | Execution | 0 | 1 | 0 | 4 |
| Matched | Development | 0 | 0 | 0 | 5 |
| Matched | Held-out | 0 | 0 | 0 | 5 |
| Matched | Transfer | 0 | 0 | 0 | 5 |

---

## Additional task-specific hints

Only 2 selected drafts received a third revision request. Each included a separately generated hint about that draft. The table compares all three conditions on those drafts alone.

| Task | Model | Feedback | Ran | Dev | Held-out | Transfer | Chars |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| 02 | phi4-mini | Generic | Fail | Fail | Fail | Fail | 74 |
| 02 | phi4-mini | Rule-based | Fail | Fail | Fail | Fail | 202 |
| 02 | phi4-mini | Task-specific | Fail | Fail | Fail | Fail | 131 |
| 02 | qwen-coder-7b | Generic | Pass | Fail | Fail | Fail | 74 |
| 02 | qwen-coder-7b | Rule-based | Fail | Fail | Fail | Fail | 137 |
| 02 | qwen-coder-7b | Task-specific | Pass | Fail | Fail | Fail | 118 |

Feedback appears below in the original language. Each example uses the same ledger and filter across revisions. Selection favors cells where outputs differ, then transfer cells.

### Task 02 · phi4-mini

Generic

```text
The Tabular engine could not compile or evaluate the supplied DAX measure.
```

Rule-based

```text
The Tabular engine could not compile or evaluate the supplied DAX measure.
DISTINCTCOUNT 要求参数是一列；FILTER 返回整张表。请分别处理筛选条件与需要去重的列。
题面没有名为 Dates 的表，引用 Dates[Date] 无法在给定表结构中找到。题面中同名列仅见于 'D'[Date]，请核对是否意在引用它。
```

Task-specific

```text
The Tabular engine could not compile or evaluate the supplied DAX measure.
请按题面核对日期表 D；去重函数要统计 Sales[CustomerID] 这一列，付款和非空条件用于筛选记录。
```

Ledger `02-transfer-v12`, filter `apr` (transfer). The expected value was 0.

- Generic · execution failed.
- Rule-based · execution failed.
- Task-specific · execution failed.

---

### Task 02 · qwen-coder-7b

Generic

```text
The Tabular engine could not compile or evaluate the supplied DAX measure.
```

Rule-based

```text
The Tabular engine could not compile or evaluate the supplied DAX measure.
DISTINCTCOUNT 调用结束后直接接了 FILTER，且 FILTER 后没有函数括号。请检查筛选条件如何进入计算。
```

Task-specific

```text
The Tabular engine could not compile or evaluate the supplied DAX measure.
在当前选定日期的订单里，先保留已付款且客户编号非空的记录，再对留下的客户编号去重计数。
```

Ledger `02-transfer-v12`, filter `apr` (transfer). The expected value was 0.

- Generic · returned BLANK (mismatch).
- Rule-based · execution failed.
- Task-specific · returned BLANK (mismatch).

## Interpretation

The rules were written after inspecting the failed drafts. Their coverage depends on the selected tasks. The original held-out ledgers are public. The new synthetic ledgers test different transactions under the same contracts and filters. Performance on independent business data remains unknown.

The two models shared task descriptions, and each model attempted multiple tasks. Message length, wording and source varied together. These paired observations cannot separate the effects of those changes.
