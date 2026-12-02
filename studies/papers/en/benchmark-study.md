# Can transaction counterexamples help repair a DAX measure?

DAX Counterexample Lab · Benchmark data v1.0.0 · Follow-up analysis of the v1.3.0 challenge

A Qwen measure for the share of January orders that received a refund returned 1. The ledger contained three orders, only one of which qualified. A model trying to repair this measure could be given the expected and observed results alone, or it could also be shown the transactions that produced them. This study compares those forms of feedback on fresh ledgers.

Two locally run instruction models each answered 12 tasks. Of the 24 first drafts, one passed every held-out check. Seven drafts produced a numerical discrepancy on the public checks. Each received three separate repair attempts, one per feedback condition. None of the 21 revisions passed every held-out check. A further 16 drafts received an execution or format diagnostic, with no complete held-out repairs. The results describe one generation per model and task.

## Benchmark and execution

The 12 tasks cover distinct customers, cash receipts, gross margin and refunds, with three tasks in each family. Every task has a baseline ledger, specified boundary cases and two separately written held-out ledgers. For the first development layout, a predetermined sequence removes rows from leaf fact tables to create up to three further ledgers. The filters stay fixed during these deletions. Held-out ledgers use the task's existing filters and different transactions.

Qwen2.5-Coder-7B-Instruct and Phi-4-mini-instruct received the same Chinese task descriptions. Both ran locally with pinned quantized weights. The extractor accepts a single measure expression, optionally in one code block or prefixed with a measure name. It retains the raw text and records truncation and errors. Microsoft Power BI Desktop Tabular 17.0.83.18 executed the measures. The evaluator checked the reference DAX against a Python calculation for all 479 reference cells, distinguished BLANK from zero, and used absolute and relative numerical tolerances of 1e−8. [Model and runtime manifest](https://github.com/brandon672/dax-counterexamples/blob/v1.0.0/inference_manifest.json)

## First drafts

| Model | Drafts | Passed all public checks | Passed all held-out checks | Passed all checks |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder-7B | 12 | 0 | 0 | 0 |
| Phi-4-mini | 12 | 1 | 1 | 1 |

The public checks determined which feedback an answer could receive. One draft passed, seven yielded a numerical mismatch, and 16 had execution or format errors. Trying different feedback on the same seven drafts permits paired comparisons. The diagnostic group has a different starting population. [Archived first drafts](https://github.com/brandon672/dax-counterexamples/blob/v1.0.0/artifacts/generations.json)

---

## One repair attempt per feedback condition

For a numerical failure, ordinary feedback reports the filter context, expected value and observed value used in the compact example. Random feedback adds transaction rows from a randomly selected valid counterexample. Compact feedback adds rows from the observed failure with the fewest transactions, breaking ties first by filter count and then by serialized length. All three conditions share the same executed pool of candidate examples and a 1,100-character feedback limit. Held-out records and results were withheld from feedback.

The remaining 16 drafts received a short diagnostic after an execution or format error. The diagnostic omits machine and input details. It generally lacks the specific column or function that caused the failure.

| Feedback | Revisions | Passed all public checks | Passed all held-out checks | Passed all checks |
| --- | ---: | ---: | ---: | ---: |
| Ordinary numerical | 7 | 0 | 0 | 0 |
| Random counterexample | 7 | 0 | 0 | 0 |
| Compact counterexample | 7 | 0 | 0 | 0 |
| Execution or format diagnostic | 16 | 0 | 0 | 0 |

Compact versus ordinary feedback yielded seven ties on full held-out success. Counting individual correct held-out cells reveals changes hidden by this binary endpoint. A revision can pass the same number of cells as its draft while failing different cells.

| Feedback | More cells correct | Same count | Fewer cells correct |
| --- | ---: | ---: | ---: |
| Ordinary numerical | 0 | 5 | 2 |
| Random counterexample | 0 | 5 | 2 |
| Compact counterexample | 0 | 7 | 0 |
| Execution or format diagnostic | 1 | 15 | 0 |

## A business rule that affected scoring

Task 01 asks for a distinct customer count. The frozen prompt leaves open how an empty store should display. The reference returns zero. In the baseline ledger, Qwen returned BLANK for Store C. On Task 11, its refund-rate answer for the January order cohort was 1 against an expected 1/3. All three numerical feedback conditions left held-out value discrepancies for both drafts. [Archived revisions](https://github.com/brandon672/dax-counterexamples/blob/v1.0.0/artifacts/repairs.json)

A post hoc sensitivity check removed Task 01 in full. One of the 22 remaining first drafts passed all held-out checks. No revision did, with six revisions in each numerical condition and 15 in the diagnostic condition. The original result retains Task 01 and its frozen scoring rule.

---

## Model calls and test budgets

The local server recorded the tokens and inference time below. The timings exclude downloads, model loading and DAX execution. No call reached its output limit.

| Phase | Calls | Input tokens | Output tokens | Seconds | Mean feedback characters |
| --- | ---: | ---: | ---: | ---: | ---: |
| First draft | 24 | 5,158 | 2,158 | 75.8 | 0.0 |
| Ordinary numerical | 7 | 2,472 | 479 | 6.5 | 67.4 |
| Random counterexample | 7 | 3,072 | 498 | 10.1 | 228.9 |
| Compact counterexample | 7 | 2,869 | 473 | 6.4 | 188.3 |
| Execution or format diagnostic | 16 | 5,768 | 1,624 | 18.1 | 74.0 |

A separate replay inspected four development cells per strategy. Eight drafts executed on the development cases. Each draft counted once if a chosen cell exposed an error. The random result averages 31 fixed seeds.

| Four-cell strategy | What varied | Drafts with an error detected (of 8) |
| --- | --- | ---: |
| Fixed | Preselected baseline and boundary coordinates | 6 |
| Data | Ledger, using its default view | 6 |
| Filter context | Filters on the baseline ledger | 7 |
| Joint | Ledger and filter context | 7 |
| Random | Four sampled checks | 6.48 |

## Interpretation and replay

DAXBench evaluates DAX with execution probes. In text-to-SQL, test suites compare predictions across databases. Here the comparison concerns feedback for a single repair. Cells share ledgers, the two references share a business specification, and the compact example comes from a bounded row-deletion search. The synthetic tasks received no independent business review. Matrix grouping, drillthrough and row-level security were outside the benchmark. [DAXBench](https://www.daxbench.com/methodology) · [Zhong, Yu and Klein, EMNLP 2020](https://aclanthology.org/2020.emnlp-main.29/) · [dax-parity](https://github.com/jmnzcn/dax-parity) · [SQLDriller](https://github.com/SJTU-IPADS/SQLDriller)

Codex prepared this English edition from the archived Chinese study. Replay the original records from the repository root with Python 3.11 or later and a new output directory.

```console
python lab.py bench reproduce --out runs/rebuilt
```

---

## Which part of the zero-replacement rule matters?

**Retrospective analysis, 2 December 2026.** A later study tested whether replacing a BLANK result with 0 could repair a model's DAX expression. Its frozen rule required both an explicit instruction to display zero and supporting development results. We removed each requirement in turn to see which repairs it admitted. The two simpler rules were evaluated after the challenge results were known. [Archived study design](https://github.com/brandon672/dax-counterexamples/tree/v1.3.0/studies/blank-policy)

All five rules used the same 24 first drafts, two per task. The wording rule looked for an explicit empty-set zero clause. The development rule required all checks to execute, at least one discrepancy and at least one correct nonzero result. Every discrepancy had to be a BLANK where zero was expected. For each draft we selected the archived native result for its original or wrapped expression, then scored it on the same two project-written challenge ledgers. Each edit was compared with its own original. [DAX COALESCE semantics](https://learn.microsoft.com/en-us/dax/coalesce-function-dax)

| When to replace BLANK with zero | Drafts selected | All cells correct (of 24 drafts) | Correct cells (of 168) | Cells fixed | Cells broken |
| --- | ---: | ---: | ---: | ---: | ---: |
| Keep the original | 0 | 2 | 31 | 0 | 0 |
| Always | 24 | 3 | 30 | 10 | 11 |
| Wording alone | 12 | 3 | 38 | 7 | 0 |
| Development checks alone | 3 | 4 | 35 | 4 | 0 |
| Both requirements | 2 | 3 | 34 | 3 | 0 |

The wording rule fixed four more cells than the combined rule. All four came from one Qwen cumulative-receipts draft on one ledger, where every payment arrived after the selected cutoff. On the other ledger the same edit still gave 23 for a two-date selection that required 45. The development checks had detected errors beyond the display of zero and vetoed the edit. Both rules therefore ended with three completely correct drafts.

Development checks alone also admitted Qwen's distinct-customer count for Task 01. For a store with no sales rows, changing BLANK to 0 earned the extra complete pass under the frozen reference. The prompt had left that display decision open. All three selective rules recorded zero broken cells here. These ledgers show what the stricter rule gave up. They provide no observed reduction in breakage over either simpler rule.

The 168 cells reuse 84 reference values across two drafts per task. Execution errors counted as failures (112 cells in each arm). The replay reports 37 related revisions and 12 reference controls separately. It writes each selection and its paired outcome to `ablation.json`. Transfer to ledgers written by independent authors remains unmeasured.

```console
python lab.py blank_study replay --out runs/blank-ablation
```
