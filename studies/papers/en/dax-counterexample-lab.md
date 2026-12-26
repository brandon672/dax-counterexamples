# Six Checks for a DAX Measure

Hongyu Wang (brandon672) · DAX Counterexample Lab · Technical report v2.1.0 · 6 December 2026

## Abstract

When a reviewer can check six cells in a Power BI matrix, each total costs a daily observation. We compared two allocations on 60 DAX measures generated under six model settings for ten business questions. Of 35 drafts that ran on all three ledgers in Power BI, 11 gave incorrect results on held-out data. Checking six details missed one of the 11. Substituting two subtotals and a grand total for three details exposed that error, but allowed two others through. Two of the misses arose on the same returning-buyer question. Using delta debugging, we reduced one failure to three transactions and checked that no single deletion preserved the same two-store failure. In one round of repair on seven commercial drafts, numeric feedback yielded one fully correct revision across two held-out ledgers. Adding transactions from the reduced screening ledger yielded two fully correct revisions, although neither treatment corrected the returning-buyer totals.

## 1. One buyer, two stores, one wrong total

In the report for January 28–30, 2026, a returning buyer must have bought during that window and at any store before it began. The ledger below records both visits by J at Cedar, while A’s only recorded purchase is at Juniper.

| Source row | Date | Store | Buyer | Role in the report |
| ---: | --- | --- | --- | --- |
| 2 | January 25 | Cedar | J | Earlier purchase |
| 3 | January 28 | Juniper | A | First purchase |
| 10 | January 30 | Cedar | J | Returning purchase |

The measure from GPT-4.1 mini correctly reports 1 for Cedar and 0 for Juniper, and both occupied store-day cells agree with the ledger. Yet J disappears from the company count, which falls to 0 instead of 1.

Adding the subtotals would give the right answer here, since J appears at just one store during the selection. Power BI, however, evaluates the DAX expression again in the filter context of the grand total [1]. A formula that relies on one store being visible can therefore pass every check made at the store level and still fail for the company. Section 5 explains how we isolated these three transactions. [Interactive ledger](https://brandon672.github.io/dax-counterexamples/)

Given a fixed budget, which daily check should a reviewer give up to inspect the total? We trace the consequences of that choice, then ask whether the transactions behind a failed check help a model revise its formula.

---

## 2. A paired review with a six-cell budget

For each of ten indicators, we specified a schema and business question, implemented a DAX reference and computed answers independently in Python. Before collecting drafts we froze three synthetic ledgers per question, reserving one for screening and two for testing whether an accepted measure would fail on other data. The models received the Chinese question, schema, relationships and matrix layout, but no transaction rows, reference values or earlier drafts.

| Indicator | Business question | Indicator | Business question |
| ---: | --- | ---: | --- |
| 01 | Closing balance by account | 06 | Revenue-weighted gross margin |
| 02 | Cash received by receipt date | 07 | Returning buyers across stores |
| 03 | Distinct paying customers | 08 | Growth on comparable reported days |
| 04 | Mean daily revenue on trading days | 09 | Open orders at period end |
| 05 | Peak consolidated daily revenue | 10 | Revenue of continuously open stores |

Each ledger supplies two entities, A and B in ledger order, and three dates numbered 1–3 chronologically. The nine matrix cells comprise their six intersections, one subtotal per entity over all three dates and a grand total spanning both entities. The mixed review, for instance, checks A’s subtotal but skips A2, the second date for that entity.

| Review | Six cells inspected on the screening ledger |
| --- | --- |
| Detail | A1, A2, A3, B1, B2, B3 |
| Mixed | A1, A3, B2, subtotal A, subtotal B, grand total |

We score each draft twice, accepting it under either screen only if all six cells that screen inspects match the reference. Across all three ledgers, a measure is executable if all 27 cells yield a number or BLANK, and exact if all 27 agree with the reference. To count misses, we restrict the denominator to executable drafts with at least one error among the 18 held-out cells. Within this set, every draft a screen accepts counts as a miss.

We ran the queries in Power BI Desktop Tabular 17.0.83.18, checking coordinates, grouping levels, filter members and agreement between the Python and DAX references. The scorer treats BLANK and numeric zero as distinct values, so a blank count fails wherever the business rule requires zero. For calibration, we also ran ten deliberately incorrect measures on the same ledgers. All ten failed on held-out data, yet the detail review accepted seven and the mixed review accepted none. Because we designed these errors ourselves, we report them separately from model results. [Frozen design and calibration](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/cross-model)

---

## 3. Sixty drafts and their native outcomes

Six settings represent five model identities, since two settings vary the reasoning effort of one GPT-5.5 snapshot. With a formula for each of the 60 slots and three ledgers per formula, the archive contains 180 primary evaluations plus three diagnostic recordings for one runtime failure.

| Setting | Executable | Exact | Hidden-wrong / executable | Detail misses | Mixed misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.5 medium | 10 | 10 | 0/10 | — | — |
| GPT-5.5 low | 10 | 10 | 0/10 | — | — |
| GPT-4.1 | 4 | 1 | 3/4 | 0/3 | 1/3 |
| GPT-4.1 mini | 7 | 3 | 4/7 | 1/4 | 0/4 |
| Qwen2.5-Coder-7B | 4 | 0 | 4/4 | 0/4 | 1/4 |
| Phi-4-mini | 0 | 0 | — | — | — |
| **All settings** | **35/60** | **24/60** | **11/35** | **1/11** | **2/11** |

A dash indicates an empty denominator. Of the 945 numbers or BLANKs returned by executable drafts, 770 matched the references and 175 disagreed. Of the remaining 25 drafts, 24 failed at definition and one compiled but failed in the grouped query on all three ledgers. The latter was GPT-4.1’s returning-buyer measure. When we queried each of its 27 coordinates separately to isolate the failure, every candidate query failed again even though every corresponding reference query succeeded. None of those 27 cells has an observed candidate value.

### Collection conditions

With the original 4,096-token output cap for `gpt-5.5-2026-04-23` at medium effort, four responses (01, 07, 08, 10) exhausted the budget during reasoning. A transport interruption left no receipt for 06. We kept the five delivered answers and collected the five missing formulas with a 16,384-token cap. The medium row thus combines two collection conditions, whereas the low setting used 16,384 tokens throughout. The archive retains the 4,096-token pilot separately.

For the non-reasoning snapshots `gpt-4.1-2025-04-14` and `gpt-4.1-mini-2025-04-14`, we used temperature zero and a 16,384-token cap. The local instruct models used pinned Q4_K_M weights, greedy decoding and a 4,096-token cap. GPT-4.1 solved weighted gross margin, and its mini counterpart solved paying customers, peak daily revenue and continuously open stores. A ranking of model families would require a broader sample, since each setting contributed only one draft per question on ten selected prompts. [Outputs, receipts and ten-by-six matrix](https://github.com/brandon672/dax-counterexamples/blob/v2.1.0/studies/cross-model/six-settings.zip)

---

## 4. The screens disagree in both directions

Of the 11 executable drafts with a held-out error, eight failed both screens and three passed exactly one. Two of those three answered the same returning-buyer question, with each screen catching the defect the other missed.

| Draft | Detail review | Mixed review | Observed held-out disagreement |
| --- | --- | --- | --- |
| GPT-4.1 mini, 07 | Accept | Reject | Grand total expected 2, returned 0 |
| Qwen2.5-Coder-7B, 07 | Reject | Accept | Cedar subtotal expected 2, returned 3 |
| GPT-4.1, 03 | Reject | Accept | Delta on May 5 expected 0, returned BLANK |

### Two failures on returning buyers

On each of the three ledgers, GPT-4.1 mini returned all six details and both subtotals correctly. Its formula restricts current purchases to the store identified by `SELECTEDVALUE(E[Entity])`, which returns BLANK when both stores are visible [2]. No named store matches that filter. Adding zero gives a grand total of 0 on every ledger, even though the reference counts 2. Only the mixed review inspected that total.

Qwen’s draft, in contrast, passed all six mixed checks but returned BLANK instead of 0 at Ash on April 8, 2025, a detail the mixed review skipped. On the first held-out ledger, Qwen gave BLANK for a zero at Cedar and counted 3 buyers instead of 2 in the Cedar subtotal. The cutoff `MIN(Sales[SaleDate])` advanced to Cedar’s first visible sale. Because Cedar had no sales on the opening day, A’s purchase that day at Juniper counted as prior history. Neither screening subtotal revealed this error.

### A third miss with every aggregate correct

At Alder on February 2, 2024, GPT-4.1 found a customer ID on a voided sale. Its test for an empty cell therefore failed to anticipate that the payment filter would remove the only sale, leaving a count of BLANK instead of 0. The mixed review skipped this cell. Every subtotal and grand total was correct across all three ledgers, yet the detail error recurred at Delta on May 5, 2025 and Iris on September 1, 2026.

### Related work

SQLBI’s returning-customer patterns explain why the scope of purchase history matters [5]. DAXBench combines native probes with structural checks [6], while dax-parity compares selected Power BI slices with SQL results [7]. The paired reviews here isolate the effect of choosing which six cells to inspect.

Distilled test suites [4] and SQLDriller [8] use database instances to expose text-to-SQL errors. For a DAX measure, the visual level and reporting window also help define the failure we seek to preserve. Section 6 builds on execution feedback for debugging [9] by varying how much of the ledger a model sees during repair.

---

## 5. Reducing a ledger while retaining its failure

To isolate the rows responsible for a wrong total, we adapted delta debugging [3] to transaction and snapshot ledgers. Under the strict predicate, at least two entities must retain in-period facts, with every occupied detail and represented subtotal matching both references. Against a positive reference total, a candidate that originally returned zero must still return zero, and one that returned BLANK must still return BLANK. An execution error fails this test.

We test partitions and their complements, caching each subset while the formula, relationships, calendar and selection stay fixed. If too few entities remain, a count alone suffices to reject the subset. Otherwise we refresh the physical facts and evaluate the measure, reusing one private Tabular process and catalog connection per strategy. The result is 1-minimal if no further single-row deletion preserves the failure, a condition we check exhaustively.

| Case and method | Rows before / after | Native evaluations | Elapsed | Final total, expected / actual |
| --- | ---: | ---: | ---: | --- |
| A · Frozen buyers, ddmin | 10 / 3 | 17 | 11.74 s | 1 / 0 |
| B · Stress ledger, ddmin | 28 / 3 | 19 | 12.62 s | 1 / 0 |
| B · Sequential deletion | 28 / 3 | 29 | 17.04 s | 1 / 0 |
| C · Balance, historical predicate | 9 / 2 | 3 | 5.78 s | 86 / BLANK |

**Case A.** Without row 2, J has no earlier purchase, so both measures return 0 even though both stores remain active. Deleting row 3 or 10 leaves only one active store, but the two deletions have different consequences for the total. In a separate native run without row 3, Cedar’s subtotal remained 1 but the total was still 0 against a reference of 1 because Juniper remained visible in the dimension. Without row 10, only Juniper had current sales, and both measures returned 0 at its subtotal and the total.

**Case B.** After adding 18 one-visit buyers, we gave both methods the same 28 rows in date and ID order and an empty cache each. They independently certified different three-row witnesses. Of 40 distinct subsets tested by ddmin, 21 failed the entity count, compared with two of 31 under sequential deletion. Thus ddmin examined more subsets yet saved ten native evaluations in this run, whose timings include startup, certification and shutdown.

**Case C.** A01 last reported 94 on March 25 and B02 reported 61 on March 29, giving 155 overall. Qwen A returned BLANK at both subtotals and the total because it selected March 31, when neither account reported. Of 512 subsets, all 392 retaining two accounts fail the strict subtotal test because deleting rows cannot introduce a March 31 snapshot. The historical predicate instead requires correct occupied details but BLANK for both numeric subtotals and for a positive grand total. The reducer retained 94 and −8, with either deletion leaving only one account. [Native traces and deletion certificates](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/minimization)

---

## 6. Counterexample-Guided Repair on Commercial Models

We selected all seven executable commercial drafts with held-out errors, three from GPT-4.1 and four from GPT-4.1 mini. For each draft we sent two independent single-turn requests to the original April 14, 2025 snapshot, setting the temperature to 0 and the output cap to 16,384 tokens.

Both arms included the original task, the draft and the expected and observed values at every failing coordinate in a full nine-cell screening audit. Arm A stopped there. Arm B added the reduced screening transactions for one discrepancy. Since the three rows in Section 1 came from a held-out ledger, we reduced a separate returning-buyer example from the screening data, retaining three transactions at Elm and Ash.

We chose the grand total when it failed, otherwise taking the first failure in entity-major order. Every reduction preserved the direction and value classes of the discrepancy. For returning buyers, we also required two active stores with correct details and subtotals. After checking every single deletion from the final witnesses of one to three facts, we froze all 14 requests before generation.

| Original draft | Initially correct / 18 | A · values | B · values and rows |
| --- | ---: | ---: | ---: |
| GPT-4.1 · 03, distinct customers | 16 | 0* | 18 |
| GPT-4.1 · 05, peak revenue | 0 | 0 | 0 |
| GPT-4.1 · 09, open orders | 0 | 0 | 0 |
| GPT-4.1 mini · 02, receipts | 10 | 12 | 7 |
| GPT-4.1 mini · 04, daily mean | 5 | 18 | 18 |
| GPT-4.1 mini · 07, returning buyers | 16 | 12 | 12 |
| GPT-4.1 mini · 09, open orders | 0 | 0* | 7 |
| **Correct hidden cells / 126** | **47** | **42** | **62** |

We scored all 14 returned formulas at nine coordinates on each held-out ledger. The starred zeros mark a grouped-query failure on 03 and a definition failure on 09, each affecting 18 cells in A. All seven B revisions executed.

Arm A repaired **1/7** drafts in full, gaining **19/79** initially wrong cells but losing **24/47** correct ones, including 16 lost to the grouped-query failure. With the transaction rows, B repaired **2/7**, gaining **22/79** and losing **7/47**. Most of the difference therefore came from retaining correct answers. Both arms solved mini 04, but only B solved 03, leaving five pairs without a fully correct revision. On mini 07, each revision lost four previous passes and still gave 0 for both held-out totals of 2. On mini 02, however, A retained more correct cells overall. One response per condition on seven selected drafts leaves open how other models or repeated attempts would fare. [Requests, responses and native scores](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/repair)

---

## 7. When the business interpretation changes

So far we have held the reporting rules fixed. To see how those rules affect the verdict on a measure, we examine three studies with different formulas or scoring conventions and report their counts separately from the 60 drafts.

### The date field in the visual

In March 2024, four sales at Huai Street generated revenue of 242 at a cost of 120, giving a consolidated margin of 122/242, or 50.41%. The daily margins for March 8, 12 and 19 were 0%, 60% and −25%, yet an archived Qwen measure returned BLANK on all three days. The visual grouped the transactions by the sales table’s date. Because the relationship carried filters only from the calendar to sales, `SELECTEDVALUE(D[Date])` still saw all 31 calendar dates in each daily cell. Grouping by the calendar date instead isolated one date per detail and restored all three margins, though the subtotal and grand total remained BLANK.

Across four ledgers, switching date fields increased Qwen’s correct cell count from 3/28 to 17/28, while an archived Phi draft scored 28/28 on both. When we kept the field fixed and varied the query form instead, scalar and grouped queries agreed at all 56 paired coordinates per field. [Date-axis evidence](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/matrix-context/frozen)

### Missing reports and zero customers

In an earlier distinct-customer task, Store C had no sales rows, either because no customer bought anything or because the store had yet to report. The prompt left the interpretation open, and a daily report would need a separate closing status to distinguish a confirmed zero from a pending count. To measure the sensitivity of the scores, we accepted either zero or BLANK only where the reference expected zero and the selection contained no sales rows. The number of exact answers on held-out data rose from 1/24 to 2/24 among first drafts and from 0/37 to 3/37 among archived revisions. All three successful revisions came from the same draft. [Scoring sensitivity audit](https://github.com/brandon672/dax-counterexamples/blob/v2.1.0/docs/reviews/audit/audit.md)

### Replacing BLANK with zero

For a separate ablation, we evaluated 24 first drafts on 24 challenge ledgers across 12 tasks, each draft on the two ledgers for its task. Replacing every BLANK with zero fixed ten cells and broke eleven. For a more selective edit, we required both explicit instructions to return zero for an empty set and supporting development evidence. A draft had to execute, return at least one correct nonzero value and err only by giving BLANK for a required zero. Together these conditions fixed three cells, compared with seven for wording alone and four for development evidence alone. None of the selective rules broke a cell, so combining them sacrificed useful corrections without reducing observed breakage. Even among 12 correct references, unconditional replacement broke 20 cells and left only seven fully correct. The distinction depends on the quantity being reported. A store can have zero customers, for example, but its margin is undefined when revenue is zero. [Policy ablation and data](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/blank-policy)

---

## 8. Scope and reproducibility

Pairing the screens lets us trace each disagreement to a particular choice of cells, given the same formula and six checks to allocate. The ten indicators, reference calculations and synthetic ledgers all came from one project, with no independent organization contributing validation data. Each setting supplied just one final draft per question. Because the models shared questions, revisions shared an original draft and many cells depended on one formula, treating every observation as independent would overstate the evidence.

### Reproducibility

Python 3.11 or later suffices to replay the released prompts, native observations, repair scores and deletion certificates offline. To evaluate the measures afresh, run the native engine on 64-bit Windows with Windows PowerShell and Power BI Desktop.

```console
python lab.py replay
python lab.py minimize
```

[Versioned artifact and source](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0) · [Interactive case and downloadable paper](https://brandon672.github.io/dax-counterexamples/)

### Acknowledgments

I used OpenAI Codex for assistance with implementation, synthetic ledgers, experimental checks, analysis and editing.

### References

[1] Microsoft. [Data Analysis Expressions overview](https://learn.microsoft.com/en-us/dax/dax-overview). Technical documentation.

[2] Microsoft. [SELECTEDVALUE](https://learn.microsoft.com/en-us/dax/selectedvalue-function-dax). DAX function reference.

[3] A. Zeller and R. Hildebrandt. [Simplifying and Isolating Failure-Inducing Input](https://www.st.cs.uni-saarland.de/papers/tse2002/). IEEE Transactions on Software Engineering 28(2), 183-200, 2002.

[4] R. Zhong, T. Yu and D. Klein. [Semantic Evaluation for Text-to-SQL with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/). EMNLP, 2020.

[5] M. Russo and A. Ferrari. [New and returning customers](https://www.daxpatterns.com/new-and-returning-customers/). DAX Patterns, 2nd ed., pp. 231–276, 2020.

[6] M. Anatsko with SQLBI. [DAXBench methodology](https://www.daxbench.com/methodology). Benchmark v2, accessed December 2026.

[7] N. F. Jiménez Campos. [dax-parity](https://pypi.org/project/dax-parity/). Software and documentation, 2026.

[8] Y. Yang et al. [Automated Validating and Fixing of Text-to-SQL Translation with Execution Consistency](https://doi.org/10.1145/3725271). Proceedings of the ACM on Management of Data 3(3), 2025.

[9] X. Chen, M. Lin, N. Schärli and D. Zhou. [Teaching Large Language Models to Self-Debug](https://openreview.net/forum?id=KuPixIqPiq). ICLR, 2024.
