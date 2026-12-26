# Searching for Counterexamples to DAX Measures

Hongyu Wang (brandon672) · Technical report · Research series 3.0

## Abstract

An analyst may know how a filter should affect a measure long before they can compute the right answer. We use this asymmetry to test 35 executable DAX drafts across ten business indicators. Of the 11 drafts that failed on held-out ledgers, eight contradicted a business rule in our initial pool. An adaptive schedule found all eight within twelve probes per draft in every replicate, while static ordering gave the lowest mean cost to first detection with a reference. Exhaustive checks in four small domains exposed the remaining three failures through output relations alone. Joint reduction removed 88.52% of fact rows from the primary witnesses. In a two-turn repair study, a public regression guard protected twelve correct cells on one draft, but no arm gained a held-out cell.

## 1. Filter-Context Errors Beyond Six-Cell Screens

In self-service business intelligence, an analyst can [ask a large language model](https://learn.microsoft.com/en-us/dax/dax-copilot) to translate a business rule into Data Analysis Expressions (DAX) directly in Power BI. How should the analyst check the result? The very reason for requesting a measure may be the lack of a working formula to serve as a reference oracle for differential testing.

A reviewer can inspect the result set of a SQL query for a given execution. In Power BI and Analysis Services Tabular, however, the engine evaluates a measure afresh under each combination of slicers, matrix rows and columns. A grand total drops grouping filters that held at the detail level, while context transition inside an iterator can introduce filters from the current row. Every detail can be right and the total silently wrong.

**Table 1. Screening outcomes [1].** Among executable drafts (Ran), Exact counts those correct on all 27 cells and Wrong those with a held-out error. Detail and Mixed count wrong drafts accepted by each screen.

| Setting | Slots | Ran | Exact | Wrong | Detail | Mixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-5.5 medium | 10 | 10 | 10 | 0 | 0 | 0 |
| GPT-5.5 low | 10 | 10 | 10 | 0 | 0 | 0 |
| GPT-4.1 | 10 | 4 | 1 | 3 | 0 | 1 |
| GPT-4.1 mini | 10 | 7 | 3 | 4 | 1 | 0 |
| Qwen2.5-Coder-7B | 10 | 4 | 0 | 4 | 0 | 1 |
| Phi-4-mini | 10 | 0 | 0 | 0 | 0 | 0 |
| All | 60 | 35 | 24 | 11 | 1 | 2 |

In the six-cell study [1], two stores over three dates exhausted the budget on detail alone. The mixed screen kept the first and last dates for A and the middle date for B, trading the other three details for both subtotals and the total. On returning buyers (07), this caught a GPT-4.1 mini draft that passed every detail and subtotal yet reported 0 buyers instead of 2. The exchange also hid two errors, since Qwen at Ash (07) and GPT-4.1 at Alder (03) each returned BLANK for an omitted zero.

Both screens require a correct value for each cell, yet an analyst may know only that adding an idle store should leave the count unchanged. We turn such expectations into tests, search small ledgers exhaustively in the native engine and isolate the rows and filters responsible for a contradiction.

---

## 2. Metamorphic Relations over Filter Contexts

A returning buyer must have bought at a selected store during the reporting window and anywhere in the chain before it began. Among the eighteen additional cells per draft on two held-out ledgers, one subtotal illustrates how easily a formula can blur those boundaries.

Qwen counted three returning buyers at Cedar instead of two. Because Cedar had no opening-day sales, `MIN(Sales[SaleDate])` shifted the cutoff to the first day that store traded. A purchase elsewhere on opening day now qualified as history, even though the reviewer had left the calendar selection untouched.

**Table 2. The ordinary probe pool.** From 38 indicator–relation bindings and seed 1729, the generator creates 684 probes across 11 laws, yielding 468 pairs and 216 triads shared by drafts of the same indicator.

| Shape | Relation | Indicators | Cases |
| --- | --- | --- | ---: |
| Pair | Idle member | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10 | 330 |
| Pair | Irrelevant row | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10 | 108 |
| Pair | Repeat buyer | 03, 07 | 18 |
| Pair | Split a line | 04 | 6 |
| Pair | Fixed cutoff | 09 | 6 |
| Triad | Addition | 01, 02, 10 | 60 |
| Triad | Distinct count | 03, 07, 09 | 60 |
| Triad | Convex bounds | 04, 06, 08 | 24 |
| Triad | Weighted identity | 04, 06, 08 | 48 |
| Triad | Date peak | 05 | 12 |
| Triad | Entity peak bound | 05 | 12 |

### Paired contexts and relationship paths

In a paired metamorphic test [3], the output must survive a prescribed input change with its BLANK status intact. For example, an order placed this month but paid next month (02) should leave this month’s receipts unchanged, although the active relationship follows the order date. Both exact GPT-5.5 drafts use `USERELATIONSHIP` for the inactive receipt date and disable the order-date filter.

An idle member lacks relevant facts, while an irrelevant row must preserve eligibility and history. Other edits preserve buyer membership after a repeat purchase (03, 07), daily revenue after splitting a line (04) or the closing date for open orders (09).

### Partitions and their union

In a triad, a and b are results on disjoint nonempty selections and u is the result on their union, with the other axis fixed. Balances (01), receipts (02) and comparable-store sales (10) require u = a + b on eligible partitions. For distinct counts, max(a, b) ≤ u ≤ a + b because a buyer can appear in both parts. Counts are nonnegative integers, with zero for an empty population.

Positive weights x and y imply u = (xa + yb)/(x + y) for daily means, margins and growth (04, 06, 08), placing u between a and b. Only these three indicators allow an absolute tolerance of `1e-8`, and an unexpected BLANK fails a numeric triad. Splitting dates preserves the larger peak (05), but the store bound u ≤ a + b needs common support or nonnegative contributions.

---

## 3. Structural Priors and Adaptive Scheduling

### Native evaluation and two detection criteria

A partition needs three scalar evaluations, and changing the ledger can require two separate requests. We count each pair or triad as one probe, retaining request counts so that we can examine the cost of that convention.

For each indicator, Power BI Desktop Tabular 17.0.83.18 evaluated every executable draft, a deliberately faulty control and a reference on the same pool. Across 3,768 formula–case combinations, we recorded 4,512 native requests and 8,724 scalar observations, including grouping levels, selected members, visible row identifiers and a separate execution error flag.

**Table 3. Outcomes per formula–case evaluation.** Execution errors take precedence, followed by law violations. Where the law holds, a native reference checked against Python separates differential errors from exact matches.

| Panel | Formulas | Law | Diff. only | Error | Exact | Cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drafts | 35 | 118 | 410 | 0 | 1872 | 2400 |
| Controls | 10 | 123 | 257 | 0 | 304 | 684 |
| References | 10 | 0 | 0 | 0 | 684 | 684 |

All ten controls violated a law somewhere in the pool, but a faulty measure can make the same mistake twice. In a reduced pair for paying customers (03), GPT-4.1 returned BLANK on both sides. The pair passes the oracle-free test (L) because the two results agree, even though a reviewer with a reference (L+R) can see that both should be zero.

### Choosing the next probe

Six families extend or partition either axis, test empty sets and zeros, or insert rows that distinguish date windows and relationship paths. From the schema and expression alone, the analyzer resolves local aliases and scores structural cues from zero to three. A calendar anchor such as `MAX('D'[Date])` favors idle dates, while `SELECTEDVALUE(E[Entity])` suggests idle stores. Other cues include filter removal, iteration grain, BLANK handling and inactive relationships.

Each family receives a prior p equal to its highest associated score divided by three. Random samples uniformly without replacement, Rotation visits a least-used family and Static ranks by p before rotating within ties. A seeded permutation resolves any remaining family ties.

Adaptive treats p as one initial observation, combining it after t probes with a family’s visit count n and cumulative reward R.

> score = (p + R)/(1 + n) + transfer + √(2 log(1 + t)/(1 + n))

The exploration term [4] keeps rarely visited families competitive. After a consistent result, the reward is the largest of three signals in [0, 1]. A zero or BLANK favors idle and empty cases on the next step, sensitivity to visible rows favors partitions and decoys, and proximity to a bound sets a floor for the last family visited. Within families these signals favor narrow selections, contrasting support or extreme overlap. Errors and violations earn no reward.

Because no policy sees indicator IDs, model names, reference values or benchmark scores, we can score the same order under both criteria.

---

## 4. Budgeted Search across Ten Business Indicators

For each of twenty paired seeds, we fixed the formulas and ledgers and revealed a result only after the policy spent a probe. Of the 4,400 trajectories, Table 4 includes only those for model drafts, excluding controls and references.

**Table 4. Mean distinct drafts detected at each budget and at exhaustion (All).** Mean and median give queries to first counterexample (QFC), and Area averages (N − QFC + 1)/N for pool size N. Both summaries use the 160 reachable draft–seed pairs for L and 220 for L+R.

| Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean | Med. | Area |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| L Random | 2.10 | 3.85 | 5.15 | 6.30 | 6.95 | 7.35 | 7.55 | 8 | 5.17 | 3 | 0.9407 |
| L Rotation | 2.75 | 3.70 | 4.65 | 6.45 | 7.15 | 7.35 | 7.65 | 8 | 4.91 | 3 | 0.9439 |
| L Static | 1.25 | 2.45 | 3.35 | 3.75 | 3.95 | 4.00 | 6.90 | 8 | 10.04 | 11 | 0.8600 |
| L Adaptive | 1.25 | 3.45 | 4.95 | 6.40 | 7.30 | 8.00 | 8.00 | 8 | 3.59 | 3 | 0.9601 |
| L+R Random | 8.00 | 9.10 | 9.65 | 10.25 | 10.55 | 10.85 | 11.00 | 11 | 1.98 | 1 | 0.9864 |
| L+R Rotation | 7.45 | 8.60 | 9.40 | 10.65 | 10.85 | 11.00 | 11.00 | 11 | 1.88 | 1 | 0.9878 |
| L+R Static | 7.75 | 9.80 | 10.70 | 11.00 | 11.00 | 11.00 | 11.00 | 11 | 1.44 | 1 | 0.9938 |
| L+R Adaptive | 7.75 | 8.85 | 9.15 | 9.75 | 9.75 | 9.75 | 10.60 | 11 | 3.80 | 1 | 0.9609 |

**Figure 1. Mean drafts detected at the seven finite budgets in Table 4.** The panels share a logarithmic probe axis but use different vertical ranges to separate the curves near saturation.

### The first probe and the cost of waiting

With laws alone, Rotation led on the first probe and Random at two and three. At five, Rotation averaged 6.45 detections and Adaptive 6.40, with 10th and 90th percentiles of 6.0 and 7.1 for Adaptive.

The advantage of feedback emerged later. By twelve probes Adaptive had found all eight reachable failures in every replicate, whereas Static still averaged four detections. Adaptive took 3.59 probes on average to find a first counterexample, or 4.60 native requests excluding reduction and bounded checks. Since a two-request edit earns no credit with one request left, a budget of twelve requests yielded 7.40 detections under L.

With a reference, Static found all eleven failures by five probes and led on mean QFC at 1.44. The BLANKs on task 03 help explain the reversal. Although L+R credits that discrepancy, Adaptive sees a consistent pair and can reward it.

Three faults escaped L even at exhaustion. No reordering could expose them, so we changed which ledgers the engine evaluated.

---

## 5. Small-Scope Exhaustive Checking in Tabular

On a ledger with one voided sale, GPT-4.1 reported BLANK for paying customers (03) both before and after an idle date was added. We then started with an empty ledger and inserted the same sale instead. The count changed from 0 to BLANK because the draft checked for customer identifiers before filtering for payment. Neither ledger contained a paying customer.

### Enumeration under symmetry

Following the small-scope hypothesis [5], we enumerated ledgers with two entities and zero to three rows. Each representative stands for all permutations of the entities [6], with the same renaming applied at both ends of a transition. Counts also permit renaming buyers, keeping BLANK fixed. Only daily revenue permits permuting dates, since balances and buyer histories depend on chronology.

**Table 5. Finite domains.** Filters and Laws count selections and checks per formula over canonical ledgers (Reps). The runs include one reference and one control per indicator, with calibrated certificates counted under Pass.

| Task | Labeled | Reps | Filters | Laws | Runs | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 65 | 35 | 315 | 154 | 4 | 3 |
| 03 | 455 | 131 | 393 | 823 | 7 | 4 |
| 04 | 1330 | 147 | 3087 | 6681 | 5 | 3 |
| 07 | 165 | 45 | 405 | 471 | 6 | 3 |

For balances (01), each account can report zero or one at most once per day over two days. The remaining domains allow repeated rows. Paying customers (03) span one day with Paid or Void status and two buyers or BLANK. Returning buyers (07) use two buyers over two ordered days, while revenue (04) spans three days with amounts −1, 0 and 1.

Over 358 representatives, we tested all 4,200 nonempty selections with each applicable formula, recording 34,141 cells and 42,608 law checks. All four references and nine of 14 drafts earned calibrated certificates.

### A zero sale outside the selection

In its draft for daily mean revenue (04), GPT-4.1 mini removes the store filter twice.

```dax
AVERAGEX(
    FILTER(
        VALUES(D[Date]),
        CALCULATE(COUNTROWS(Sales), ALL(E)) > 0
    ),
    CALCULATE(SUM(Sales[Revenue]), ALL(E))
)
```

Through [context transition](https://learn.microsoft.com/en-us/dax/calculate-function-dax), each `CALCULATE` filters the current date, but `ALL(E)` clears the store selection. If A records −1 on each of the first two days and B records zero on the third, selecting A still counts B’s trading day in the denominator.

Split the window after day one. The reported −2/3 lies between −1 and −1/2, yet A traded once in each part, so the two outputs imply −3/4 under equal weighting. This contradiction is visible without knowing A’s true mean of −1. Together with partition violations by GPT-4.1 and Qwen on task 03, it brought detection by laws alone to 11 of 11.

---

## 6. Joint Reduction of Rows and Filter Selections

The daily-mean example fits on three lines of a ledger. Failures found in a larger search can be harder to interpret, particularly when a measure reaches beyond the rows shown in the visual. On task 07, for instance, the GPT-4.1 mini draft begins by fixing three values in the incoming filter context.

```dax
VAR CurrentStartDate = MIN(D[Date])
VAR CurrentEntity = SELECTEDVALUE(E[Entity])
VAR SelectedDates = VALUES(D[Date])
```

In the reduced example, a customer buys at H before the window opens and at A during it. Selecting A gives one returning buyer, but adding idle store I drops the count to zero even though the same sale remains visible.

With two stores selected, `SELECTEDVALUE` returns BLANK [2]. Neither store satisfies the predicate `Sales[Store] = CurrentEntity`, and the final `+ 0` turns the empty count into a plausible number. Restricting the ledger to visible rows would destroy this failure because `ALL(D)` and `ALL(E)` legitimately reach beyond the selection to recover the earlier purchase.

### Failure predicate and deletion units

At seed zero, we took each faulty draft’s first Adaptive law violation or, failing that, its first reference discrepancy. These eight violations and three differential witnesses form the primary set. We separately reduced five bounded witnesses and two multi-table controls, allowing drafts to recur.

Our adaptation of `ddmin` [7] deletes fact rows, reporting rows and selected members jointly across views. Shared rows keep their identity across edits, and a member leaves every selection containing it, including the union. Physical dimensions remain intact for foreign keys.

Before evaluating a subset or complement, we checked the schema and the law’s preconditions. We rejected execution errors and preserved the failure class, relation and subtype, including BLANK positions, the direction of a violated bound or the direction of a discrepancy at its coordinate.

Deleting either purchase makes both counts zero. Removing A or the sole date empties a required selection, while removing I eliminates the filter change itself.

**Table 6. Pooled sizes before and after reduction.** Each selected entity and date counts once across views (Members), and the percentage gives the share of input rows discarded within each panel.

| Source | Proofs | Fact rows | Removed | Members | Checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary drafts | 11 | 122 to 14 | 88.52% | 54 to 32 | 46 |
| Bounded drafts | 5 | 6 to 6 | 0.00% | 15 to 15 | 21 |
| Multi-table controls | 2 | 71 to 19 | 73.24% | 7 to 5 | 24 |

### Eligibility across tables

The growth control (08) averaged rates with equal weights despite eligible prior sales of 9 and 60. Its witness retained four reporting records alongside three sales because removing a report can disqualify a day without removing any sale.

Across primary witnesses, 14 of 122 fact rows survived and the combined size fell from 176 to 46. Of the 46 single deletions, 35 broke a precondition, seven changed the subtype and four eliminated the discrepancy. The 91 checks across 18 proofs establish 1-minimality under the recorded predicates.

---

## 7. Two-Turn Repair under a Public Regression Guard

A row can be dispensable for reproducing a failure yet indispensable for testing a proposed fix. In the earlier commercial study [1], numeric feedback repaired 19 held-out cells and broke 24. We therefore varied the size of the example shown to the model and the acceptance rule for revisions in a two-turn study informed by counterexample-guided inductive synthesis (CEGIS) [8].

### Feedback and acceptance

Each prompt supplied the specification, current formula and public screen errors. For synthetic failures, Numeric reported coordinates, filters and values. Unreduced added the full ledger and the relation under test, while Reduced supplied the corresponding 1-minimal views instead. All three accepted the latest proposal.

Although Guarded began with the same prompt as Reduced, it vetoed a proposal if execution failed or a previously correct public cell or synthetic obligation regressed. The guard checked both sizes of each applicable example. After a veto the incumbent remained in place, and the next prompt included the rejected formula and regression evidence. Each accepted revision added newly satisfied obligations to the protected set.

One local repairer, Qwen2.5-Coder-7B-Instruct Q4_K_M on llama.cpp b8500, ran throughout with greedy decoding, seed 42 and a 1,024-token cap. All arms shared drafts and examples within each panel, using nine synthetic examples from the earlier schedule for GPT and six from the revised search for Qwen.

After both turns of all 44 trials, a replay of the public checks locked the final selections. A separate process then opened the two held-out ledgers and compared the same 18 cells per draft before and after repair.

**Table 7. Held-out cell transitions by draft origin.** A draft is solved only if all its hidden cells pass. Error cells may also count as losses. Vetoes refer to public checks.

| Drafts | Arm | Solved | Gain | Loss | Correct | Errors | Vetoes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT | numeric | 0/7 | 0 | 0 | 47/126 | 0 | 0 |
| GPT | unreduced | 0/7 | 0 | 0 | 47/126 | 0 | 0 |
| GPT | reduced | 0/7 | 0 | 0 | 47/126 | 0 | 0 |
| GPT | guarded | 0/7 | 0 | 0 | 47/126 | 0 | 0 |
| Qwen | numeric | 0/4 | 0 | 25 | 4/72 | 18 | 0 |
| Qwen | unreduced | 0/4 | 0 | 0 | 29/72 | 0 | 0 |
| Qwen | reduced | 0/4 | 0 | 12 | 17/72 | 0 | 0 |
| Qwen | guarded | 0/4 | 0 | 0 | 29/72 | 0 | 2 |

No arm gained a held-out cell. For the seven GPT drafts, the model repeated its current formula on 46 of 56 turns and every arm retained the same 47 passes.

On Qwen 07, Reduced and Guarded first proposed the same edit, breaking eight public cells and four synthetic values. The guard vetoed both turns. Without that protection, Reduced ended with BLANK on all 18 hidden cells, losing twelve passes that Unreduced also preserved.

Of Numeric’s 25 losses, twelve came from task 07 and thirteen from two failed grouped queries on Qwen 03, which left 18 cells in error.

---

## 8. Limitations and Threats to Validity

### When the business rule fails

A rule that holds for one store may fail when a report combines several stores. Suppose two stores each earn one unit on the same day. Both average one unit per trading day, so a convex bound would flag the correct chain-wide mean of two. The denominator explains the discrepancy. Because the stores share a trading day, the sum of their day counts exceeds the number of days the chain traded. On task 04 we therefore require disjoint trading days in the relevant store partitions, even when both denominators are positive.

Signed peaks illustrate a different problem. If A records −1 on the first day and B records −1 on the second, with no other sales, the consolidated peak is −1. That exceeds the sum of the two individual peaks, −2, because neither store contributes on the other’s trading day.

For returning buyers, the window itself determines membership. A customer new to the chain in the first period can return in the second yet remain new over the full window, a transition excluded from our date splits. Closing balances likewise add across accounts on a common date, but adding successive balances can count the same stock twice. Each axis needs its own business justification.

### Agreement, coverage and symmetry

The ordinary pool raised no false alarms on the 24 previously exact drafts or ten references. A misunderstanding shared by the generator and both references would escape that calibration, however, and our panel excludes drafts that could not execute. At the other extreme, even a constant measure passes every idle-member check.

A certificate identifies the formula, finite domain, contracts, engine version and receipt digest. Its coverage depends on which inputs the measure can distinguish, since a test for store A, a particular surrogate key, row order or the earliest calendar date can invalidate an assumed symmetry.

Even if every renaming is sound, the choice of domain still matters. On task 07, the control satisfied every bounded law despite disagreeing with the reference on 33 cells. A larger case in the ordinary pool exposed the fault, reversing the pattern we saw for the three model drafts in Section 5.

### Dependence on the benchmark

We designed the contracts and operators with access to the benchmark, adding the daily-mean domain after inspecting a miss. Because we changed axis routing and tie breaking together, replay cannot isolate the effects of those changes. The paired seeds vary probe order alone, and the history dependence of the rewards precludes a direct appeal to standard bandit regret guarantees.

A different deletion order or a change in amounts may yield a smaller witness even after every single deletion fails. In repair, a veto changes the next prompt, so the comparison of Guarded with Reduced includes subsequent feedback. Estimating the interaction with witness size would require a guarded full-ledger arm.

The single-turn study [1] used different repairers and output budgets. Although the hidden ledgers stayed closed during repair, earlier scores determined which drafts entered the trial. All twelve protected cells came from one draft, so treating them as independent successes would overstate the evidence for the guard.

---

## 9. Related Work and Reproducibility

Distilled test suites for text-to-SQL [9] separate queries by varying the database. A Power BI reviewer can also distinguish measures on a fixed ledger, for example by adding a store that changes the selection without bringing any new transactions into view.

Metamorphic testing [3] lets us judge that change without a reference. Small-scope analysis [5] and symmetry reduction [6] determine which ledgers to visit, and delta debugging [7] shrinks each ledger together with its filters. Our repair loop combines execution feedback [10] with a CEGIS-style guard [8] that accumulates obligations from a fixed public bank.

The choice of search depends on what the reviewer knows. With a reference, static ordering gave the quickest first detection on average. Without one, three drafts required a change of ledger before their own answers exposed a contradiction.

### Reproducing the evidence

From the repository root, use Python 3.11 or later to replay the screens, search and deletion proofs, verify the repair lock and check the seven tables and both PDF copies. Replay needs neither Power BI nor model credentials.

```console
python lab.py replay --cross-model
python lab.py probe verify
python studies/context-search/cegis_repair.py replay
python studies/papers/check_context.py
```

The offline viewer `docs/context-search.html` displays individual witnesses. See `studies/papers/README.md` for build instructions. The two-fact model in `examples/custom-schema/` falls outside the study.

**Acknowledgments.** I used OpenAI Codex for assistance with implementation, experimental checks, analysis and editing.

### References

[1] H. Wang (brandon672). [DAX Counterexample Lab, version 2.1.0](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0). Software, manuscript and archived experiments.

[2] Microsoft. [SELECTEDVALUE](https://learn.microsoft.com/en-us/dax/selectedvalue-function-dax). Data Analysis Expressions function reference.

[3] T. Y. Chen, S. C. Cheung and S. M. Yiu. [Metamorphic Testing: A New Approach for Generating Next Test Cases](https://cse.hkust.edu.hk/faculty/scc/publ/CS98-01-metamorphictesting.pdf). Technical Report HKUST-CS98-01, 1998.

[4] P. Auer, N. Cesa-Bianchi and P. Fischer. [Finite-time Analysis of the Multiarmed Bandit Problem](https://doi.org/10.1023/A:1013689704352). Machine Learning 47, 235–256, 2002.

[5] D. Jackson. [Software Abstractions: Logic, Language, and Analysis](https://books.google.com/books?vid=ISBN9780262101141). MIT Press, 2006.

[6] C. Boyapati, S. Khurshid and D. Marinov. [Korat: Automated Testing Based on Java Predicates](https://mir.cs.illinois.edu/marinov/publications/BoyapatiETAL02Korat.pdf). ISSTA, 123–133, 2002.

[7] A. Zeller and R. Hildebrandt. [Simplifying and Isolating Failure-Inducing Input](https://www.st.cs.uni-saarland.de/papers/tse2002/). IEEE Transactions on Software Engineering 28(2), 183–200, 2002.

[8] A. Solar-Lezama, L. Tancau, R. Bodík, S. A. Seshia and V. A. Saraswat. [Combinatorial Sketching for Finite Programs](https://people.eecs.berkeley.edu/~sseshia/pubdir/asplos06-final.pdf). ASPLOS, 404–415, 2006.

[9] R. Zhong, T. Yu and D. Klein. [Semantic Evaluation for Text-to-SQL with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/). EMNLP, 2020.

[10] X. Chen, M. Lin, N. Schärli and D. Zhou. [Teaching Large Language Models to Self-Debug](https://proceedings.iclr.cc/paper_files/paper/2024/hash/2460396f2d0d421885997dd1612ac56b-Abstract-Conference.html). ICLR, 2024.
