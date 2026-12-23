# Searching for Counterexamples to DAX Measures

Hongyu Wang (brandon672) · Technical report · Research series 3.0

## Abstract

Adding a store with no transactions should leave a retailer’s count of returning buyers unchanged. One Power BI measure lost its only buyer. To test whether such contradictions could be found without a reference answer, we applied a fixed pool of filter changes and ledger edits to 35 executable DAX drafts across ten indicators. Of 11 drafts known to fail on held-out ledgers, eight violated at least one relation between their outputs. Adaptive search found all eight within twelve probes per draft in every replicate, whereas static ordering had the lowest mean cost to first detection with a trusted reference. Exhaustive checks over four small domains exposed the three failures that no ordering of the original probes could reveal without a reference. Reducing rows and selections together removed 88.52% of the fact rows across the primary counterexamples. Although a public regression guard preserved twelve correct cells on one draft, two rounds of local model repair gained no held-out cells.

## 1. Filter-Context Errors Beyond Six-Cell Screens

A retailer wants to count people who bought from a selected store during the reporting window and had bought anywhere in the chain before the window began. For a matrix with two stores, Power BI evaluates the measure once per store subtotal and again in the combined filter context of the grand total.

On task 07, the GPT-4.1 mini draft passed every detail and subtotal. The grand total was 0 instead of 2. Because `SELECTEDVALUE(E[Entity])` returned BLANK with both stores in scope [2], the draft filtered current sales to a blank store identifier and found no buyers to match against earlier purchases.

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

At a budget of six inspections, a reviewer can check each store on all three dates or exchange three detail cells for two subtotals and the grand total. The mixed screen kept the first and last dates for A and the middle date for B. It caught the missing buyers but skipped two zeros reported as BLANK, one by Qwen at Ash and one by GPT-4.1 at Alder on task 03. Among the eighteen additional cells per draft on two held-out ledgers, the Cedar subtotal exposed a second error in Qwen’s measure. It counted three returning buyers instead of two.

---

## 2. Metamorphic Relations over Filter Contexts

Cedar had no opening-day sales, so `MIN(Sales[SaleDate])` moved Qwen’s cutoff forward to the store’s first transaction. A first purchase at another store on day one now qualified as history when the buyer reached Cedar.

Changing a filter can move this inferred boundary even when the calendar selection stays fixed. A metamorphic test [3] checks a relation between results, given a change to the ledger or selection that meets the relation’s preconditions.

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

Paired results must agree, including BLANK status. For cash receipts (02), an order placed this month but paid next month should leave this month’s receipts unchanged. Both exact GPT-5.5 drafts use `USERELATIONSHIP` for the normally inactive receipt date and disable the order-date filter.

An idle member has no relevant facts, whereas an irrelevant row must preserve eligibility and history. A repeat purchase preserves buyer membership (03, 07), a line split preserves daily revenue (04), and a date edit for open orders (09) preserves the cutoff.

### Partitions and their union

In a triad, a and b are outputs on disjoint nonempty selections and u is the output on their union, with the other axis fixed. We require u = a + b for eligible partitions of balances (01), receipts (02) and comparable-store sales (10). For distinct counts, max(a, b) ≤ u ≤ a + b. The counts must be nonnegative integers, with zero for an empty population.

For daily means, gross margins and comparable growth (04, 06, 08), positive input weights x and y imply both a convex bound and u = (xa + yb)/(x + y). An unexpected BLANK fails a numeric triad, and comparisons are exact except for an absolute tolerance of `1e-8` on these three indicators. For peaks (05), a date split preserves the larger peak, whereas the store bound u ≤ a + b requires common support or nonnegative contributions.

---

## 3. Structural Priors and Adaptive Scheduling

### Native evaluation and two detection criteria

We ran the drafts, deliberately faulty controls and references in Power BI Desktop Tabular 17.0.83.18 on the same pool within each indicator. Because a single ledger edit can require two separate requests, evaluating 3,768 formula–case combinations took 4,512 native requests and produced 8,724 scalar observations. Each request recorded the grouping level, selected members and visible row identifiers, with a separate flag for execution errors.

**Table 3. Outcomes per formula–case evaluation.** Execution errors take precedence, followed by law violations. Where the law holds, a native reference checked against Python separates differential errors from exact matches.

| Panel | Formulas | Law | Diff. only | Error | Exact | Cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drafts | 35 | 118 | 410 | 0 | 1872 | 2400 |
| Controls | 10 | 123 | 257 | 0 | 304 | 684 |
| References | 10 | 0 | 0 | 0 | 684 | 684 |

We scored every order twice, counting law violations alone under the oracle-free criterion (L) and adding reference discrepancies under L+R. Execution errors formed a separate category. Although all ten controls violated a law in the ordinary pool, GPT-4.1 returned BLANK on both sides of a reduced pair for task 03 where both answers should have been zero. The two wrong answers agreed exactly.

### Choosing the next probe

From the schema and DAX expression alone, the analyzer resolves local aliases and scores structural cues on a scale from zero to three. For example, `MAX('D'[Date])` raises the prior for adding idle dates, whereas `SELECTEDVALUE(E[Entity])` raises it for idle stores. Other cues concern filter removal, iteration grain, BLANK handling and inactive relationships.

The six families extend or split either axis, test empty sets and zeros, or insert rows that distinguish date windows and relationship paths. Each prior p is the family’s largest associated score divided by three. Random draws probes uniformly without replacement. Rotation chooses a least visited family, whereas Static sorts by p before considering visit counts, so equally ranked families take turns according to a seeded permutation.

After t probes, Adaptive scores each family using its visit count n and accumulated reward R.

> score = (p + R)/(1 + n) + transfer + √(2 log(1 + t)/(1 + n))

A consistent result earns the maximum of three signals in [0, 1], measuring zero or BLANK outputs, sensitivity to visible rows and proximity to an inequality boundary. At the next step, the first signal transfers to idle and empty cases, the second to partitions and decoys, and the third sets a floor for the last family visited. Within a family, the corresponding signals favor narrow selections, contrasting support or extreme overlap. Errors and violations earn no reward.

The exploration term [4] favors infrequently visited families, so a low initial score need not postpone a probe until every higher tier is exhausted. No policy sees indicator IDs, model names, reference values or benchmark scores.

---

## 4. Budgeted Search across Ten Business Indicators

For each of twenty paired seeds, we held the drafts and ledgers fixed and revealed a candidate result only after the policy had spent a probe. Although the 4,400 trajectories include both controls and references, Table 4 reports only the model drafts.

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

**Figure 1. Mean drafts detected at the seven finite budgets in Table 4.** Both panels show probes per draft on a log scale, with different vertical scales to separate closely spaced curves.

### The first probe and the cost of waiting

With laws alone, Rotation found the most failures at the first probe, whereas Random led at two and three. At five probes, Rotation averaged 6.45 detections and Adaptive 6.40, with 10th and 90th percentiles of 6.0 and 7.1 for Adaptive. Later discoveries changed the ranking. Adaptive averaged 3.59 probes to first detection and reached all eight detectable failures by twelve probes in every replicate, whereas Static averaged four detections at that budget.

With a reference, Static led on mean QFC at 1.44 probes and detected all eleven failures by five probes. The two BLANKs on task 03 illustrate the distinction. Under L+R the evaluator can credit that probe immediately, although the adaptive policy sees a consistent pair and may reward it.

Charging for native requests changes the comparison because an edit requiring two requests earns no credit when only one remains. Under L, Adaptive averaged 4.60 requests to first detection and reached 7.40 drafts at twelve requests, excluding reduction and bounded checking.

---

## 5. Small-Scope Exhaustive Checking in Tabular

Three failures survived every ordinary law check. On task 03, adding an idle date to a ledger containing one voided sale left the GPT-4.1 count of paying customers at BLANK. Starting with an empty ledger and inserting the same sale instead changed the result from 0 to BLANK. Neither ledger contained a paying customer. Because the draft tested for customer identifiers before applying the paid-sale filter, a voided row was enough to bypass its empty-ledger branch. On small ledgers, both this draft and Qwen’s count also violated partition laws.

### Enumeration under symmetry

Following the small-scope hypothesis [5] and bounded exhaustive testing [6], we enumerated ledgers with two entities and zero to three rows. We retained one ledger per equivalence class under entity permutations, also allowing customer identifiers to be renamed in the count domains provided BLANK remained fixed. Only the daily mean permits date permutations, since reversing two dates can change which account balance is current or whether a buyer has an earlier purchase.

**Table 5. Finite domains.** Filters and Laws count selections and checks per formula over canonical ledgers (Reps). The runs include one reference and one control per indicator, with calibrated certificates counted under Pass.

| Task | Labeled | Reps | Filters | Laws | Runs | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 65 | 35 | 315 | 154 | 4 | 3 |
| 03 | 455 | 131 | 393 | 823 | 7 | 4 |
| 04 | 1330 | 147 | 3087 | 6681 | 5 | 3 |
| 07 | 165 | 45 | 405 | 471 | 6 | 3 |

We allowed repeated facts except for balances (01), which have unique account–day keys, two days and values of zero or one. Paying customers (03) use one day, two named buyers or BLANK, and Paid or Void status. Returning buyers (07) use two ordered days and two buyers, whereas daily revenue (04) uses three days and amounts −1, 0 and 1.

We applied the same renaming to both ends of each transition, testing every nonempty selection on the 358 representatives. Repeating the 4,200 base selections across formulas and adding the transitions permitted by each contract yielded 34,141 cell evaluations and 42,608 law checks. All four reference measures earned calibrated certificates, as did nine of the 14 drafts evaluated in these domains.

### A zero-amount transaction changes the denominator

Store A records −1 on each of the first two days, while B records zero on the third. Select A and split after day one. Each part now contains one trading day at A, but the GPT-4.1 mini draft uses `ALL(E)` when it identifies trading days and computes revenue. B’s zero sale changes only the denominator.

The resulting mean of −2/3 lies between the reported part means of −1 and −1/2, so a range check accepts it. Since A traded on one day in each part, the weighted identity gives the two reported means equal weight and requires a combined mean of −3/4. This contradiction and the two count failures brought detection by laws alone to 11 of 11 known failures.

---

## 6. Joint Reduction of Rows and Filter Selections

Two purchases suffice to reproduce the missing buyer. In the reduced GPT-4.1 mini example for task 07, one customer buys at H before the reporting window and at A during it. With A selected, the measure returns 1. Adding an idle store reduces that count to 0, although both views expose exactly the same current transaction.

Here `ALL(E)` serves a legitimate purpose. By clearing both the date and store filters with `ALL(D)` and `ALL(E)`, the draft can recover the earlier purchase at H and establish prior membership. A reducer that began with visible sales alone would erase the very transaction that qualifies the buyer.

### Failure predicate and deletion units

For each faulty draft, we took the first law violation in the adaptive trajectory at seed zero or, if none occurred, the first reference discrepancy. Alongside these eight law violations and three differential witnesses, we reduced five bounded witnesses and two multi-table controls separately, allowing a draft to contribute to both sets.

Our adaptation of delta debugging [7] treats each fact row, reporting row and selected dimension member as a unit that can be deleted across views. Shared rows retain their identity across edits, and a selected member leaves every view in which it occurs, including the union. Physical dimensions stay intact to preserve foreign keys.

Before running a subset or complement proposed by `ddmin`, we checked the schema and the original law’s preconditions. A reduction had to preserve the failure class, relation and subtype, including BLANK positions or the direction of a violated bound. We rejected execution errors and required every reference discrepancy to keep its direction at the affected coordinate.

In the returning-buyer example, deleting either purchase made both views return zero. Removing A or the sole date emptied a required selection, whereas removing the idle store eliminated the change of context itself.

**Table 6. Pooled sizes before and after reduction.** Each selected entity and date counts once across views (Members), and the percentage gives the share of input rows discarded within each panel.

| Source | Proofs | Fact rows | Removed | Members | Checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary drafts | 11 | 122 to 14 | 88.52% | 54 to 32 | 46 |
| Bounded drafts | 5 | 6 to 6 | 0.00% | 15 to 15 | 21 |
| Multi-table controls | 2 | 71 to 19 | 73.24% | 7 to 5 | 24 |

### Eligibility across tables

The growth control (08) averaged two growth rates equally, even though their eligible prior sales gave the parts weights of 9 and 60. The reducer retained four reporting records alongside three sales because removing a report can disqualify a day even when every sale on that day remains in the ledger.

In the primary set, reduction left 14 of 122 fact rows and cut the combined count of rows and selected members from 176 to 46. Of the 46 remaining single deletions, 35 broke a precondition, seven changed the subtype and four eliminated the discrepancy. Together, the 91 single deletions across 18 proofs establish 1-minimality under each recorded predicate.

---

## 7. Two-Turn Repair under a Public Regression Guard

A smaller witness isolates a failing filter, but the rows it discards may illustrate behavior that a revision should preserve. We therefore varied the evidence shown to the repairer and the rule for accepting its proposals in a two-turn experiment based on counterexample-guided inductive synthesis (CEGIS) [8].

### Feedback and acceptance

Alongside the business specification, current formula and public screen errors, Numeric supplied the coordinates, filters and values of synthetic failures. Unreduced added the full ledger and relation, whereas Reduced supplied the corresponding 1-minimal views. All three accepted the latest proposal.

For every draft, Guarded and Reduced began with identical prompts. The guard rejected a revision if it failed to execute or lost a previously satisfied obligation on the public screen or either size of an applicable example. After a veto, the next prompt included the rejected formula and regression evidence. Accepted revisions added newly satisfied obligations, all drawn from public targets.

A single local repairer, Qwen2.5-Coder-7B-Instruct Q4_K_M, ran under llama.cpp b8500 with greedy decoding, seed 42 and a 1,024-token output cap. All arms shared the same drafts and example bank within each panel, with nine synthetic examples from the earlier schedule for GPT and six from the revised search for Qwen.

All 44 trials completed both turns. Once a public replay locked the final selections, a separate process opened both held-out ledgers and compared the same 18 coordinates per draft before and after repair.

**Table 7. Held-out cell transitions by draft origin.** A draft is solved only if all its hidden cells pass. Errors can overlap losses, whereas vetoes occur during public evaluation.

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

No arm gained a held-out cell in either panel. For the seven GPT drafts, the repairer repeated its current formula on 46 of 56 turns, and all four arms retained the same 47 correct cells.

On Qwen 07, Reduced and Guarded initially proposed the same formula, which broke eight public cells and four synthetic values. While the guard vetoed both proposals, the unguarded revision returned BLANK on all 18 hidden cells, losing twelve passes that Unreduced also preserved.

For Qwen 03, two failed grouped queries under Numeric accounted for 18 error cells, thirteen of which had previously passed. Task 07 accounts for the remaining twelve of Numeric’s 25 regressions.

---

## 8. Limitations and Threats to Validity

### Validity of the business relation

Suppose two stores each earn one unit on the same day. A convex bound would reject the correct result because the consolidated mean is two, even though each store averages one unit per trading day. To rule out this false alarm on task 04, the generator requires disjoint trading days for the relevant store partitions, even when both denominators are positive.

Signed peaks pose the reverse problem. If A records −1 on the first day and B records −1 on the second, with no other sales, the consolidated peak is −1. This exceeds the sum of the individual peaks, −2, because neither store contributes on the other’s trading day.

For a returning-buyer count, even the meaning of membership can depend on the partition. A buyer new to the chain in the first period can return in the second yet remain new over the full window, a change our date splits exclude. Since a closing balance can likewise add across accounts but count stock twice across dates, a custom contract needs a justification for each axis.

### Coverage and selection

Although the ordinary pool raised no false alarms on the 24 previously exact drafts or ten references, calibration cannot detect a business misunderstanding shared by the generator and both references. Our panel excludes drafts that could not execute. Even a constant measure satisfies idle-member invariance, regardless of the quantity a report is meant to show.

Each certificate binds the formula, finite domain, contracts, engine version and receipt digest, but its interpretation depends on the assumed symmetries. A formula that tests for store A, a surrogate identifier, row order or the earliest calendar date can distinguish inputs the enumeration treats as equivalent. On task 07 the control disagreed with the reference on 33 cells while satisfying every bounded law. A larger ordinary case exposed the error.

### Dependence on the benchmark

The benchmark informed the contracts and operators, including the daily-mean domain added after we inspected a miss. We revised axis routing and tie breaking together, so replaying the same observations cannot isolate their individual effects. The paired seeds vary probe order alone. Because the rewards depend on earlier observations, importing a regret guarantee from a standard bandit model would require additional assumptions.

A different deletion order or a change in amounts may yield a smaller witness even after every single deletion has failed. Because a veto changes the next prompt, comparing Guarded with Reduced measures feedback and acceptance together. Estimating their interaction with witness size would require a guarded full-ledger arm.

The earlier single-turn study [1] used different repairers and output budgets. Although the held-out ledgers remained closed during repair, their earlier scores determined which drafts entered the trial. Since the twelve preserved cells belong to a single draft, they represent one instance of protection.

Static ordering led when a reference was available. Without one, changing the ledger could expose a contradiction that no further inspection of the same cases would reveal.

---

## 9. Related Work and Reproducibility

Distilled test suites for text-to-SQL [9] distinguish queries by varying the database. In a Power BI matrix, a reviewer can also vary the selection on a fixed ledger, as the returning-buyer example demonstrates. Two formulas can agree at every store, for example, yet disagree as soon as the filter ceases to identify a single store.

Metamorphic testing [3] supplies the relation between results, while small-scope analysis [5] and symmetry reduction [6] determine which ledgers the engine visits. Delta debugging [7] reduces the ledger and its selections together. Our repair loop combines execution feedback [10] with a CEGIS-style acceptance test [8], in which obligations accumulate as the formula passes more checks on a fixed bank.

### Reproducing the evidence

Run these commands from the repository root with Python 3.11 or later. Using archived observations, they reproduce the screens, search and deletion proofs, verify the repair lock and check all seven tables and both PDF copies. Replay requires neither Power BI nor model credentials.

```console
python lab.py replay --cross-model
python lab.py probe verify
python studies/context-search/cegis_repair.py replay
python studies/papers/check_context.py
```

The offline lab at `docs/context-search.html` displays individual witnesses, while `examples/custom-schema/` provides a two-fact contract outside the study. For typesetting instructions, see `studies/papers/README.md`.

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
