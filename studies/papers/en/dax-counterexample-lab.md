# Six Checks for a DAX Measure

brandon672 · DAX Counterexample Lab · Technical report v2.1.0 · 6 December 2026

## Abstract

A Power BI measure can give the right answer for every store and still give the wrong answer for the company. We study how a reviewer might detect such errors with six cells to inspect. Six model settings produced 60 DAX measures for ten business questions. Each draft was tested on three ledgers in the native Power BI engine. Of 35 executable drafts, 11 gave a wrong value on a held-out ledger. Checking six detail cells missed one of the 11. Checking three details, two subtotals and one grand total missed two others. Two of the disagreements occurred on the same returning-buyer question. We used delta debugging to reduce one of these errors to three transactions, then checked every possible single-row deletion. In a single repair round, numeric feedback fully repaired one of seven commercial drafts on two held-out ledgers. Adding reduced screening transactions fully repaired two. Both revisions of the returning-buyer measure still failed at the grand total.

## 1. One buyer, two stores, one wrong total

A retailer wants to count people who bought during the selected dates and had bought at any store before the selection began. In the ledger below, buyer J returns to Cedar. Buyer A has no recorded history. The report selects January 28-30, 2026.

| Source row | Date | Store | Buyer | Role in the report |
| ---: | --- | --- | --- | --- |
| 2 | January 25 | Cedar | J | Earlier purchase |
| 3 | January 28 | Juniper | A | First purchase |
| 10 | January 30 | Cedar | J | Returning purchase |

The GPT-4.1 mini measure reports 1 for Cedar and 0 for Juniper. Both subtotals and both occupied store-day cells agree with the business rule. Across the two stores the measure returns 0. J is still a returning buyer, so the company total should be 1.

DAX evaluates a measure in each cell's filter context. A total can invoke an expression with different visible dates, stores or accounts from any detail cell [1]. This report asks which errors a fixed review budget can expose, and how small a ledger can be while preserving an observed error. The table above is the computed result of the reduction in Section 5. [Interactive ledger](https://brandon672.github.io/dax-counterexamples/)

One further question concerns the developer who receives a failed check. Does a small ledger help a model repair its own formula when the numeric discrepancy is already known? We returned to seven executable commercial drafts and compared those two forms of feedback on the same held-out cells.

---

## 2. A paired review with a six-cell budget

Each of ten indicators defines a business question, a schema, a reference DAX measure and an independent Python calculation. For each question we froze three synthetic ledgers before collecting drafts. The screening ledger is available to both review procedures. Two held-out ledgers test whether a formula that clears a review can still give a wrong answer elsewhere. The models received the Chinese question, schema, relationships and matrix layout. The transaction rows, reference answers and earlier drafts were withheld.

| Indicator | Business question | Indicator | Business question |
| ---: | --- | ---: | --- |
| 01 | Closing balance by account | 06 | Revenue-weighted gross margin |
| 02 | Cash received by receipt date | 07 | Returning buyers across stores |
| 03 | Distinct paying customers | 08 | Growth on comparable reported days |
| 04 | Mean daily revenue on trading days | 09 | Open orders at period end |
| 05 | Peak consolidated daily revenue | 10 | Revenue of continuously open stores |

Each ledger has two entities and three selected dates. The nine scheduled cells are the six entity-date combinations, both entity subtotals and the grand total. We use A and B for the entities in ledger order and 1-3 for the selected dates in time order. Each subtotal covers all three dates. The grand total covers both entities.

| Review | Six cells inspected on the screening ledger |
| --- | --- |
| Detail | A1, A2, A3, B1, B2, B3 |
| Mixed | A1, A3, B2, subtotal A, subtotal B, grand total |

A review accepts a draft if all six inspected cells match the reference. A draft is executable if it returns a number or BLANK at all 27 scheduled cells. Exactness requires agreement at all 27. The miss denominator is the set of executable drafts with at least one wrong held-out value among the 18 held-out coordinates. A review misses such a draft when it accepts it on the screening ledger. Both reviews inspect the same draft.

Power BI Desktop Tabular 17.0.83.18 executed the queries. The scorer verifies the row coordinates, grouping level, filter members and agreement of Python and native DAX references. BLANK and numeric zero have distinct scores. As a calibration, ten deliberately incorrect control measures ran on the same ledgers. All ten failed a held-out check. The detail review accepted seven on the screening ledger and the mixed review accepted none. The model results below exclude these authored controls. [Frozen design and calibration](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/cross-model)

---

## 3. Sixty drafts and their native outcomes

The study has six settings and five model identities. The top two settings use the same GPT-5.5 snapshot with different reasoning efforts. All 60 study slots have a returned formula. The archive contains 180 primary measure-ledger evaluations and three additional diagnostic recordings for one runtime failure.

| Setting | Executable | Exact | Hidden-wrong / executable | Detail misses | Mixed misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-5.5 medium | 10 | 10 | 0/10 | — | — |
| GPT-5.5 low | 10 | 10 | 0/10 | — | — |
| GPT-4.1 | 4 | 1 | 3/4 | 0/3 | 1/3 |
| GPT-4.1 mini | 7 | 3 | 4/7 | 1/4 | 0/4 |
| Qwen2.5-Coder-7B | 4 | 0 | 4/4 | 0/4 | 1/4 |
| Phi-4-mini | 0 | 0 | — | — | — |
| **All settings** | **35/60** | **24/60** | **11/35** | **1/11** | **2/11** |

A dash denotes an empty denominator. Across the executable drafts, 770 of 945 numeric or BLANK results matched the reference, and 175 disagreed. Of the remaining 25 drafts, 24 failed at definition. GPT-4.1's returning-buyer draft compiled, but the grouped query failed on all three ledgers. The error recurred in 27 isolated coordinate queries. The corresponding reference-only queries all succeeded. Those 27 cells have no observed candidate value.

### Collection conditions

For the medium setting of `gpt-5.5-2026-04-23`, the original cap was 4,096 output tokens. Four responses exhausted that budget in reasoning and returned no formula (01, 07, 08, 10). A transport interruption left no receipt for 06. We retained the five delivered answers and collected those five missing answers at 16,384 tokens. The medium row therefore measures amended collection. The low setting used 16,384 tokens throughout. The 4,096-token pilot remains separately archived.

The non-reasoning snapshots `gpt-4.1-2025-04-14` and `gpt-4.1-mini-2025-04-14` used temperature zero and a 16,384-token cap. The local instruct models used pinned Q4_K_M weights, greedy decoding and a 4,096-token cap. GPT-4.1 solved weighted gross margin. Its mini counterpart solved paying customers, peak daily revenue and continuously open stores. Ten selected prompts per setting support that description of the observed drafts. Ranking model families would require a broader and differently sampled study. [Outputs, receipts and ten-by-six matrix](https://github.com/brandon672/dax-counterexamples/blob/v2.1.0/studies/cross-model/six-settings.zip)

---

## 4. The screens disagree in both directions

Eight of the 11 executable drafts with a held-out error failed both screens. Three passed exactly one. Two of those answered the same returning-buyer question.

| Draft | Detail review | Mixed review | Observed held-out disagreement |
| --- | --- | --- | --- |
| GPT-4.1 mini, 07 | Accept | Reject | Grand total expected 2, returned 0 |
| Qwen2.5-Coder-7B, 07 | Reject | Accept | Cedar subtotal expected 2, returned 3 |
| GPT-4.1, 03 | Reject | Accept | Delta on May 5 expected 0, returned BLANK |

### Two failures on returning buyers

On each of the three ledgers, the GPT-4.1 mini draft matched six detail values and both subtotals. Its only error was the grand total, which was 2 on every ledger. The formula sets the store to `SELECTEDVALUE(E[Entity])`, then filters current buyers to that store. With both stores visible this expression returns BLANK [2]. No named store matches, and the final addition of zero yields 0. The mixed screen included precisely the level at which this assumption broke.

The Qwen draft failed on a different cell of the screening ledger. At Ash on April 8, 2025 it returned BLANK where no returning buyer should give a count of 0. The detail review found it. The mixed review omitted that detail and all six of its inspected values matched. On the first held-out ledger Qwen both returned BLANK for a zero at Cedar and overcounted its subtotal, returning 3 for 2. Checking both subtotals on the first ledger had given the reviewer no indication of this later subtotal error.

### A third miss with every aggregate correct

For distinct paying customers, the GPT-4.1 draft agreed with every subtotal and grand total on all three ledgers. Each ledger nevertheless had one zero-count detail returned as BLANK. The mixed review skipped the failing screening detail at Alder on February 2, 2024. The held-out errors occurred at Delta on May 5, 2025 and Iris on September 1, 2026.

### Related work

SQLBI's returning-customer patterns make the scope of purchase history an explicit business choice [5]. DAXBench tests generated measures with native probes and structural checks [6]. The dax-parity tool compares Power BI values with an independent SQL calculation across selected slices [7]. Our paired screens ask which errors remain visible when a reviewer has time for six cells.

Distilled test suites [4] and SQLDriller [8] expose text-to-SQL errors through database instances. Our witnesses also fix the visual level and date window. Chen et al. use execution feedback to debug generated code [9]. Section 6 tests what a few transaction rows add to a numeric discrepancy.

---

## 5. Reducing a ledger while retaining its failure

We adapt delta debugging [3] to delete transaction or snapshot rows. The strict predicate requires at least two entities with surviving in-period facts. Every occupied detail and every represented entity subtotal must agree with both references. The target grand total must keep its error class, here a positive reference and a returned zero or BLANK. The expression, relationships, full calendar and report window stay fixed. An execution failure cannot satisfy the predicate.

The reducer tests partitions and their complements, caches each tested row set, then checks every possible single-row deletion from the final ledger. A structural rejection can be decided by counting represented entities. All other decisions require a native evaluation. Each strategy opens one private Tabular process and reuses its catalog connection, refreshing the physical facts for each distinct subset. The certificate establishes 1-minimality for fact-row deletion under the stated predicate.

| Case and method | Rows before / after | Native evaluations | Elapsed | Final total, expected / actual |
| --- | ---: | ---: | ---: | --- |
| A · Frozen buyers, ddmin | 10 / 3 | 17 | 11.74 s | 1 / 0 |
| B · Stress ledger, ddmin | 28 / 3 | 19 | 12.62 s | 1 / 0 |
| B · Sequential deletion | 28 / 3 | 29 | 17.04 s | 1 / 0 |
| C · Balance, historical predicate | 9 / 2 | 3 | 5.78 s | 86 / BLANK |

**Case A.** Removing row 2 from the three-row ledger in Section 1 eliminates J's earlier purchase. Both stores remain and the reference and candidate both return 0. A separate native run after removing row 3 gave Cedar a subtotal of 1 and the company a total of 0 against a reference of 1. The Juniper dimension member remains visible at the total even though only Cedar has current sales. Removing row 10 instead leaves only Juniper active, with subtotal and total both 0 in both measures. Both single-store subsets fall outside the two-store predicate.

**Case B.** We added 18 one-visit buyers, giving 28 rows in fixed date and ID order. Both strategies began with an empty cache and independently certified their results. Ddmin tested 40 distinct row sets and discarded 21 structurally. Sequential deletion tested 31 sets and discarded two structurally. Ddmin saved ten native evaluations in this paired run, and the two methods found different three-row witnesses. The times include process startup, certification and shutdown.

**Case C.** Qwen A originally returned BLANK for both account subtotals and the total of 155. A01 last reported 94 on March 25, and B02 reported 61 on March 29. Qwen selects March 31, when neither account reported. Deleting rows cannot create a March 31 snapshot. Of all 512 subsets, 392 retain two active accounts, and each still fails the strict subtotal requirement. Under the recorded historical predicate, all occupied details must agree, both numeric subtotals must return BLANK and a positive grand total must return BLANK. The reducer retained 94 and −8. Deleting either row leaves one account. [Native traces and deletion certificates](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/minimization)

---

## 6. Counterexample-Guided Repair on Commercial Models

The eligible cohort comprised all executable GPT-4.1 and GPT-4.1 mini drafts with at least one incorrect held-out cell. Three came from GPT-4.1 and four from GPT-4.1 mini. Each draft went back to its original April 14, 2025 snapshot in two independent, single-turn requests at temperature 0 with a 16,384-token output cap.

Both requests supplied the original task and draft. Arm A identified the failing coordinates of the screening ledger with their expected and observed values. Arm B supplied those same discrepancies and the surviving screening transactions for one failing coordinate. The dates and stores in the published three-row example belong to a held-out ledger. For the returning-buyer repair we reduced the screening ledger separately, retaining three transactions from Elm and Ash.

For each draft we preferred a failing grand total, otherwise taking the first failing coordinate in entity-major order. Reduction preserved the direction and value classes of the discrepancy. The returning-buyer witness also required two active stores and correct details and subtotals. Each final subset contained one to three facts and passed every single-row deletion check. Feedback used the full nine-cell screening audit. All 14 requests were frozen before generation.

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

Each revision was scored at nine coordinates on each held-out ledger. All 14 responses contained a formula. The starred zeros denote grouped-query failure (03) and definition failure (09), each affecting 18 cells. All seven B revisions executed.

A fully repaired **1/7** drafts, corrected **19/79** initially wrong cells and lost **24/47** initially correct cells. Sixteen losses followed the grouped-query failure. B fully repaired **2/7**, corrected **22/79** and lost **7/47**. Both arms repaired mini 04. Only B repaired 03. Five pairs had no fully correct revision. On mini 07, both revisions still returned 0 for both hidden totals of 2 and each lost four former passes. On mini 02, A retained more correct cells overall. These seven selected drafts and one response per condition support a paired description, with limited evidence about how other models or repeated attempts would behave. [Requests, responses and native scores](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/repair)

---

## 7. When the business interpretation changes

The following studies use different formulas or scoring rules. They explain three other ways in which a plausible DAX result can depend on a reporting choice. Their counts are separate from the 60-draft comparison.

### The date field in the visual

At the Huai Street store in March 2024, four sales generated revenue of 242 and cost of 120. The consolidated margin is 122/242, or 50.41%. On March 8, 12 and 19 the daily margins were 0%, 60% and −25%. Grouping by the sales table's date, an archived Qwen draft returned BLANK on all three days. Grouping the same transactions by the date dimension made all three daily answers correct. The subtotal and grand total still returned BLANK. The draft called `SELECTEDVALUE(D[Date])`. A sale-date grouping left all 31 dimension dates visible under the one-way relationship. A dimension-date grouping selected one date at detail level.

Across four ledgers the change lifted this draft from 3/28 to 17/28 correct matrix cells. An archived Phi draft scored 28/28 under both axes. Matching scalar and grouped queries on the same field gave identical results at all 56 paired coordinates per field. [Date-axis evidence](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/matrix-context/frozen)

### Missing reports and zero customers

In an earlier distinct-customer task, Store C had no sales rows. The prompt left the display for an empty store unspecified. During review, the project initiator asked whether the store had actually had no customers or whether transactions had failed to arrive. The ledger alone could not resolve that question. Rescoring the same observations under a rule allowing either BLANK or zero when no sales rows were selected and the reference expected zero raised exact held-out first drafts from 1/24 to 2/24 and archived revisions from 0/37 to 3/37. All three revisions descend from the same initial draft. [Scoring sensitivity audit](https://github.com/brandon672/dax-counterexamples/blob/v2.1.0/docs/reviews/audit/audit.md)

### Replacing BLANK with zero

A separate ablation scored 24 first drafts on 24 challenge ledgers across 12 tasks. Each draft was evaluated on its own two ledgers. On this set, unconditional zero replacement fixed ten cells and broke eleven. Requiring an explicit empty-set-zero clause and development evidence fixed three and broke none. The development checks required successful execution, at least one correct nonzero result, and only discrepancies of BLANK returned for a required zero. Wording alone fixed seven with no breaks. Development evidence alone fixed four with no breaks. The combined rule therefore gave up useful edits without demonstrating a reduction in breakage relative to either simpler selective rule. Applying unconditional replacement to 12 correct references broke 20 cells and left only seven references fully correct. A zero-revenue margin and a zero-customer count require different business decisions. [Policy ablation and data](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0/studies/blank-policy)

---

## 8. Scope and reproducibility

The ten indicators and synthetic ledgers come from one project. Their authors also specified the contracts and reference calculations. No independent organization supplied validation ledgers. Each setting contributed one final draft per question. Shared questions, related revisions and multiple cells of one measure create dependent observations. The results support the observed paired disagreements under this particular budget.

### Reproducibility

Python 3.11 or later can replay the released prompts, native observations, repair scores and deletion certificates offline. Fresh native runs require 64-bit Windows, Windows PowerShell and Power BI Desktop.

```console
python lab.py replay
python lab.py minimize
```

[Versioned artifact and source](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0) · [Interactive case and downloadable paper](https://brandon672.github.io/dax-counterexamples/)

### Acknowledgments and AI assistance

The project initiator set the research priorities and contributed the Store C interpretation. OpenAI Codex assisted with implementation, fixtures, execution, analysis and manuscript preparation. The archive preserves the model responses and native receipts.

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
