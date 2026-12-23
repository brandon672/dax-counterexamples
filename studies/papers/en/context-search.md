# Searching for Counterexamples to DAX Measures

DAX Counterexample Lab contributors · Technical report · Research series 3.0

## Abstract

A report can show the correct number of returning buyers at every store and lose them all at the grand total. We ask how a reviewer could find such errors without knowing each correct value. We replayed four search policies over native Microsoft Tabular observations for 35 executable DAX drafts. Eleven failed a prior held-out evaluation. Candidate-only relations exposed eight. A bounded check over small ledgers exposed the other three. Adaptive scheduling reached the eight detectable drafts within twelve logical probes per draft in every scheduling replicate. With reference answers available, static ordering was faster. Joint reduction removed 88.52% of the fact rows from the primary witnesses. Two rounds of local model repair gained no held-out cells. A guard prevented losses on one supplemental draft.

## 1. What should a reviewer inspect?

A DAX measure is evaluated in the filter context of the requested cell. At a grand total the engine evaluates the expression again. The component cells need not determine that expression's result. Consider a count of buyers with purchases both before and during a reporting window. History is company-wide. Current purchases are restricted to the selected stores.

In the original study [1], a reviewer could inspect six cells on one public ledger. A detail review used both entities on each of three dates. A mixed review took the first and last dates for entity A, the middle date for B, both entity subtotals and the grand total. Two further ledgers supplied eighteen hidden cells. We reuse those outcomes to define the evaluation panel.

**Table 1. Screening outcomes.** Ran counts executable drafts. Exact requires all 27 cells. Wrong counts executable drafts with a hidden error. The final columns count wrong drafts accepted by each screen. A zero in either column is uninformative if there are no wrong executable drafts.

| Setting | Slots | Ran | Exact | Wrong | Detail | Mixed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-5.5 medium | 10 | 10 | 10 | 0 | 0 | 0 |
| GPT-5.5 low | 10 | 10 | 10 | 0 | 0 | 0 |
| GPT-4.1 | 10 | 4 | 1 | 3 | 0 | 1 |
| GPT-4.1 mini | 10 | 7 | 3 | 4 | 1 | 0 |
| Qwen2.5-Coder-7B | 10 | 4 | 0 | 4 | 0 | 1 |
| Phi-4-mini | 10 | 0 | 0 | 0 | 0 | 0 |
| All | 60 | 35 | 24 | 11 | 1 | 2 |

On task 07, GPT-4.1 mini matched every detail and subtotal but returned 0 instead of 2 at the grand total. Its `SELECTEDVALUE` call lost the store identity [2]. The mixed review caught this error but skipped a detail where Qwen returned BLANK for zero. On a hidden ledger Qwen counted three returning buyers for Cedar instead of two. The mixed review also missed a BLANK on task 03 from GPT-4.1. Neither choice of six cells subsumed the other.

---

## 2. Which changes should preserve an answer?

Metamorphic testing relates the output on one input to the output on a follow-up input [3]. In our setting an input includes both the physical tables and the selected dimension members. A probe changes the selection, edits a ledger, or partitions a selection along one axis. Every probe carries a relation and a predicate stating when that relation applies.

The ten indicators cover closing balances (01), cash receipts (02), paying customers (03), mean and peak daily revenue (04–05), gross margin (06), returning buyers (07), growth on comparable reporting days (08), open orders (09) and comparable stores (10). A deterministic generator uses the indicator contract and seed 1729. It has no access to the candidate. The same pool serves every formula for an indicator.

**Table 2. The ordinary pool.** The 38 task–relation bindings generate 468 pairs and 216 triads. A case can exercise a different law from another case in the same operator family.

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

### Pairs

Both outputs must agree, including BLANK status. A new member must be idle on the relevant paths. An irrelevant row must leave eligibility and history intact. A repeat purchase must preserve buyer membership. A line split preserves revenue and the trading day. For open orders, the dates may change while the cutoff stays fixed.

### Triads

Let a and b be outputs on disjoint nonempty selections and u the output on their union. The other axis stays fixed. Addition requires u = a + b. Distinct counts require nonnegative integers with max(a, b) ≤ u ≤ a + b and zero on empty sets. A weighted mean must lie between a and b. When the inputs identify positive weights x and y, we also test u = (xa + yb)/(x + y). A date partition preserves the larger peak. Consolidating stores gives u ≤ a + b under common support or nonnegative contributions.

An unexpected BLANK fails a numeric triad. Tasks 04, 06 and 08 allow absolute error up to `1e-8`. Other comparisons use exact equality. The generator checks each law's preconditions before evaluation.

---

## 3. Search with a fixed query budget

### Native observations and two endpoints

We evaluated each measure on its indicator's pool in Power BI Desktop Tabular 17.0.83.18. We checked grouping level, filter members and visible row identifiers. An error flag distinguishes a failed evaluation from BLANK. Across both calibration sets and the drafts, 4,512 native requests yielded 8,724 scalar observations in 3,768 formula–case evaluations. One ledger edit can require two requests.

**Table 3. Mutually exclusive outcomes per formula–case evaluation.** A runtime error takes precedence. A law violation needs only the candidate. If the law holds, comparison with a native reference checked against Python separates differential errors from exact results.

| Panel | Formulas | Law | Diff. only | Error | Exact | Cases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drafts | 35 | 118 | 410 | 0 | 1872 | 2400 |
| Controls | 10 | 123 | 257 | 0 | 304 | 684 |
| References | 10 | 0 | 0 | 0 | 684 | 684 |

We score the same order twice. L counts any broken law. L+R also counts a reference discrepancy. Execution errors are separate. In the ordinary pool all ten faulty controls triggered a law. Neither endpoint flagged a previously exact draft. A formula can be consistently wrong. On a reduced paying-customer pair the GPT-4.1 draft returned BLANK twice where both correct answers were zero.

### What the scheduler can see

The analyzer reads the public schema and DAX expression. It groups calls, resolves local aliases and scores structural cues from zero to three. A calendar anchor raises the idle-date prior. A single-value assumption on a store column raises the idle-entity prior. Filter removal, iteration grain, BLANK handling and inactive relationships provide additional cues. The scheduler receives no indicator ID, model identity, reference or previous benchmark score.

The six operator families extend entities or dates, split entities or dates, test empty and zero boundaries, or insert relationship and window decoys. A family's prior p is its largest linked cue divided by three. Random samples without replacement. Rotation visits the least visited available family. Static prefers larger p, then fewer visits. A seeded permutation breaks family ties. Adaptive uses the following score after t probes, with n visits and accumulated reward R for the family.

> score = (p + R)/(1 + n) + transfer + √(2 log(1 + t)/(1 + n))

After a consistent probe, reward is the largest of three signals in [0, 1]. These measure zero or BLANK outputs, sensitivity to visible row changes and proximity to an inequality boundary. The last observation transfers the first signal to idle and empty-set families and the second to partition and decoy families. For the last family visited, transfer is at least the third signal. Within a family the signals favor narrow selections, different support or extreme overlap.

Errors and violations receive no reward. The exploration term follows upper confidence bounds [4]. Rewards depend on earlier probes, so a bandit regret guarantee would be unwarranted. The full update rule and tie handling appear in the archived protocol.

---

## 4. What changes when a reference is available?

We replayed the native observations in the order each policy requested them. The policy could see only the current and earlier candidate observations. We charged a probe before testing either endpoint. Twenty paired seeds vary the scheduling order while holding formulas and inputs fixed. The 4,400 trajectories include the control and reference runs. Only drafts appear below.

**Table 4. Mean distinct drafts detected by logical budget.** All exhausts each indicator's pool. Mean and median give queries to first counterexample (QFC). Area averages (N − QFC + 1)/N across reachable draft–seed pairs for pool size N. Both summaries condition on 160 pairs for L and 220 for L+R.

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

**Figure 1. Discovery by budget (PDF).** Horizontal positions give probes per draft. Vertical positions give mean drafts detected at the seven finite budgets in Table 4.

### Early discovery and eventual coverage

At one probe, rotation led on laws alone. Random led at two and three. At five, rotation identified 6.45 drafts on average and adaptive identified 6.40. The adaptive 10th and 90th percentiles were 6.0 and 7.1. At twelve probes, adaptive found all eight reachable drafts in every seed. Static could exhaust a higher tier before trying a useful family with a lower prior.

With reference comparisons, static reached all eleven by five probes and had the lowest mean QFC. Adaptive still gave a self-consistent but incorrect result a sensitivity reward. A reference discrepancy can therefore count as a hit for the evaluator without informing the next choice.

### Accounting for engine work

Charging individual requests changes the comparison. Under L, adaptive needed 4.60 requests on average to first detection and reached 7.40 drafts at twelve requests. An edit costing two requests earns no partial credit if only one remains. Reduction and bounded checking have separate costs.

---

## 5. Bounded checking on the native engine

Exhausting a generated pool leaves open the question of which small ledgers it omitted. Following the small-scope hypothesis [5] and bounded exhaustive testing [6], we enumerated finite domains and executed their representatives in Tabular. No translation of DAX to a solver was needed. We added the daily-mean domain after examining a miss, so this is a retrospective coverage check.

### Equivalence classes and scope

Each domain admits zero to three rows and two entities. We canonicalize under entity permutations and, for counts, renamings of nonblank customers. BLANK is fixed. Dates are exchangeable only for task 04. We keep account–day keys unique on 01 and allow repeated facts elsewhere. Each transition uses a common renaming at both ends. We test all nonempty entity and date selections on each retained ledger and the changes admitted by the contract.

**Table 5. Finite domains.** Reps counts canonical ledgers. Filters and law checks are per formula. Runs counts formulas, including one reference and one control per task. Pass requires a calibrated certificate.

| Task | Labeled | Reps | Filters | Laws | Runs | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 65 | 35 | 315 | 154 | 4 | 3 |
| 03 | 455 | 131 | 393 | 823 | 7 | 4 |
| 04 | 1330 | 147 | 3087 | 6681 | 5 | 3 |
| 07 | 165 | 45 | 405 | 471 | 6 | 3 |

Snapshots (01) use two days and balances of zero or one. Paid buyers (03) use one day, two named buyers or BLANK, and Paid or Void status. Daily revenue (04) uses three days and amounts −1, 0 and 1. Returning buyers (07) use two ordered days and two buyers. Together the 358 representatives yield 4,200 base selections. With transitions and repeated evaluations across formulas, the engine checked 34,141 cells and 42,608 relations. Nine drafts and four references earned certificates.

### Two failures outside the ordinary laws' reach

**A voided sale.** On task 03 the GPT-4.1 draft returned 0 on an empty ledger. Adding one voided sale changed the result to BLANK. Its emptiness test examined a customer identifier before the paid-sale filter applied. Both this draft and the Qwen count draft also violated count partitions on the bounded inputs.

**A third day at a different store.** On task 04 store A records −1 on each of days one and two. B records zero on day three. Select only A and split after day one. GPT-4.1 mini clears the store filter with `ALL(E)`. Its part means are −1 and −1/2, and its union is −2/3. This lies between the part means. A has one trading day in each part, so the candidate's own part values imply −3/4. The weighted relation fails.

These checks recovered all three ordinary law misses, giving 11 of 11 known failures across both stages. Only 14 drafts entered the bounded stage. The task 07 control disagreed with the reference on 33 cells while satisfying every bounded law. A larger ordinary case exposed it.

---

## 6. What does a minimal witness establish?

An observed contradiction can involve several tables, overlapping filters and a historical purchase outside the visible period. Delta debugging [7] gives a way to ask which inputs are necessary to reproduce it. We used the same reduction procedure for pairs, triads and physical ledger changes.

### Predicate and deletion domain

For each faulty draft, we selected the first law violation in the adaptive seed-zero trajectory. If no ordinary case violated a law, we selected the first reference discrepancy. This yields eight candidate-only and three differential proofs. Five bounded law witnesses and two deliberately faulty multi-table controls have separate certificates. A draft may appear in both sources.

Each component represents one fact or reporting row, one selected entity or one selected date. An existing row has a shared identity across the two states of a physical edit. Removing a selected member deletes it from every view where it occurs, including the union. Physical dimension tables remain intact. This preserves foreign keys and lets a formula recover unselected history.

We run `ddmin` over component subsets and complements. Each trial first checks schema validity and the law's input conditions. A legal trial then has to reproduce the original failure class, relation and subtype, such as the positions of BLANK outputs or the direction of a violated bound. A differential witness must retain its coordinate error directions. An execution failure cannot substitute for a semantic failure.

**Table 6. Pooled size before and after joint reduction.** Members counts selected entities and dates once across the views. The percentage is the share of all input rows removed within a panel.

| Source | Proofs | Fact rows | Removed | Members | Checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary drafts | 11 | 122 to 14 | 88.52% | 54 to 32 | 46 |
| Bounded drafts | 5 | 6 to 6 | 0.00% | 15 to 15 | 21 |
| Multi-table controls | 2 | 71 to 19 | 73.24% | 7 to 5 | 24 |

### A returning buyer in two rows

The ordinary GPT-4.1 mini witness for 07 retains one earlier purchase at H and one current purchase by the same buyer at A. Selecting A returns 1. Extending the filter to include an idle store returns 0. Only the selected members changed. The historical purchase remains available to establish that the buyer is returning.

### A multi-table check

For the task 08 growth control, the reducer kept four reporting records and three sales. The report rows establish which days can be compared. The two partition weights were 9 and 60. The control averaged its two growth rates equally. Removing a report can destroy eligibility even if no sale changes. This is why the reducer must revalidate the input before checking the failure.

For the main panel, rows and members together fell from 176 to 46. Of the 46 final deletion attempts, 35 broke a precondition, seven changed the failure subtype and four removed the failure. Across all 18 proofs we checked 91 single deletions. The result is 1-minimal under the chosen predicate. Other deletion orders or allowing changes to amounts could yield a smaller witness.

---

## 7. Do smaller examples lead to safer repairs?

We used a counterexample-guided inductive synthesis (CEGIS) protocol [8] with a fixed public bank and two turns. The model proposes DAX. The native evaluator checks each proposal against the public screen and both sizes of every applicable synthetic example. Public targets are available during repair. Only the law-based detection stage is oracle-free.

### Four paired conditions

All arms receive the original business specification, incumbent and current public errors. Numeric supplies failed coordinates, filters and values. Unreduced adds the full failing ledger and relation. Reduced substitutes the 1-minimal views. These arms accept the latest proposal. Guarded starts with the same evidence as reduced and rejects execution errors or loss of a previously passed cell or relation. Accepted improvements add obligations. After a veto the next turn also receives the rejected formula and regression evidence.

The repairer was Qwen2.5-Coder-7B-Instruct Q4_K_M with llama.cpp b8500, greedy decoding, seed 42 and a 1,024-token output cap. All 44 trials completed both turns. A public replay locked the final selections before a separate process opened the two held-out ledgers. Scoring compared each draft's final and original results at the same 18 coordinates.

The GPT panel kept its nine public synthetic examples from the earlier schedule. The Qwen supplement used six from the revised search. Within each panel every arm started from the same drafts and bank. We compare conditions within panels.

**Table 7. Held-out transitions.** The first column identifies the origin of the draft. Solved means all hidden cells pass. Errors count final cells affected by execution failures and can overlap losses. Vetoes count rejected public proposals.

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

The repairer repeated the incumbent on 46 of 56 turns in the GPT panel. All four arms retained the same 47 correct cells. On Qwen 07, the first reduced and guarded proposals matched. They broke eight public screen cells and four synthetic values. The guard rejected both turns. The unguarded final formula returned BLANK everywhere and lost twelve hidden passes. The full ledger preserved those passes as well.

No proposal sequence gained a hidden pass. The sole observed advantage of the guard over reduced feedback was avoiding losses on one draft. The numeric condition's 18 error cells came from failed grouped queries on the two ledgers for Qwen 03.

---

## 8. Interpretation and threats to validity

### When a plausible relation fails

**Daily means.** Suppose two stores each earn one unit on the same day. Their individual daily means are both one, but the consolidated mean is two. A convex bound over stores would flag a correct measure. Task 04 therefore requires disjoint trading-day support for the relevant store partitions. A positive denominator alone would be insufficient.

**Signed peaks.** Store A trades only on day one and B only on day two. Each records −1. The consolidated peak is −1, which exceeds the sum of the two individual peaks, −2. With signed amounts and unmatched dates the proposed upper bound need not hold.

**Cohorts and dates.** A buyer who first purchases in the earlier part of a window can be returning in the later part yet new over the full window. Our returning-buyer date splits exclude changes of cohort. Snapshot balances can add across accounts while failing to add across dates. A custom schema requires the user to justify a relation on both axes where it will be tested.

### Internal and external validity

The indicator contracts, operators and later revisions were informed by this benchmark. We separated date and entity priors and changed tie breaking together after seeing early results. The comparison reuses the same receipts. It cannot identify the contribution of either change alone. Scheduling seeds measure order sensitivity on fixed inputs. They do not resample tasks, users or models.

The 24 previously exact drafts and ten references raised no ordinary false alarms. They provide finite calibration. A shared misunderstanding of the business rule could affect a generator and both references. A constant measure can obey invariance while missing the intended quantity. Excluding non-executable drafts also changes the population being evaluated.

A bounded certificate binds the expression, scope, contracts, engine version and receipt digest. Lifting a result to all labelings assumes invariance to permitted permutations and surrogate identifiers. A formula that explicitly tests for store A, row order or the first calendar date may distinguish retained and discarded representatives. The certificates cover the tested representatives and admitted transitions only.

### Limits of the repair comparison

Reduced versus unreduced changes witness representation. Guarded versus reduced changes acceptance and the feedback that follows a veto. Without a guarded full-ledger condition these contrasts cannot estimate an interaction. The earlier one-turn commercial study [1] also changed the repairer and output budget. The held-out ledgers were isolated during these repair trials but had already informed the choice of faulty drafts. Their cells are dependent observations. We draw no population-level repair claim.

### Conclusion

On this panel, a reviewer with a trusted reference found discrepancies fastest with static ordering. Without that reference, the choice depended on the budget. More importantly, no ordering of the ordinary pool exposed the last three contradictions. Changing which ledgers the verifier could construct did. Smaller examples helped explain those failures, but we observed no improvement in hidden-cell accuracy from passing them to the local repairer.

---

## 9. Reproducibility and related work

Metamorphic testing [3] supplies a check when no exact answer is available. Test suites for text-to-SQL also distinguish programs by changing the database [9]. Here the selected members can change while the underlying ledger stays fixed. The bounded pass combines small-scope analysis [5] with symmetry reduction [6]. Delta debugging [7] then reduces a failing input. Our repair loop uses execution feedback [10] and a CEGIS-style guard [8]. The verifier checks a fixed bank with an expanding set of passed obligations.

### Reproduce the evidence

From the repository root, use Python 3.11 or later. The workflow first verifies the native archives, regenerates the search trajectories and checks the repair lock. The paper checker separately recomputes the seven tables and verifies the Markdown and PDF against the reviewed pair. A replay needs neither Power BI nor model credentials.

```console
python lab.py replay --cross-model
python lab.py probe verify
python studies/context-search/cegis_repair.py replay
python studies/papers/check_context.py
```

The standalone laboratory is `docs/context-search.html`. The external schema in `examples/custom-schema/` illustrates how to test a contract without a benchmark reference. It is separate from the research panel. For typesetting instructions see `studies/papers/README.md`.

**Acknowledgments and AI assistance.** The project initiator set the research questions and review priorities. OpenAI Codex assisted with implementation, experimental checks, analysis and manuscript preparation. Archived model outputs are identified separately by their study roles.

### References

[1] DAX Counterexample Lab contributors. [DAX Counterexample Lab, version 2.1.0](https://github.com/brandon672/dax-counterexamples/tree/v2.1.0). Software, manuscript and archived experiments.

[2] Microsoft. [SELECTEDVALUE](https://learn.microsoft.com/en-us/dax/selectedvalue-function). Data Analysis Expressions function reference.

[3] T. Y. Chen, S. C. Cheung and S. M. Yiu. [Metamorphic Testing: A New Approach for Generating Next Test Cases](https://cse.hkust.edu.hk/faculty/scc/publ/CS98-01-metamorphictesting.pdf). Technical Report HKUST-CS98-01, 1998.

[4] P. Auer, N. Cesa-Bianchi and P. Fischer. [Finite-time Analysis of the Multiarmed Bandit Problem](https://doi.org/10.1023/A:1013689704352). Machine Learning 47, 235–256, 2002.

[5] D. Jackson. [Software Abstractions: Logic, Language, and Analysis](https://mitpress.mit.edu/9780262101141/software-abstractions/). MIT Press, 2006.

[6] C. Boyapati, S. Khurshid and D. Marinov. [Korat: Automated Testing Based on Java Predicates](https://mir.cs.illinois.edu/marinov/publications/BoyapatiETAL02Korat.pdf). ISSTA, 123–133, 2002.

[7] A. Zeller and R. Hildebrandt. [Simplifying and Isolating Failure-Inducing Input](https://www.cs.columbia.edu/`junfeng/08fa-e6998/sched/readings/delta-debug-input.pdf). IEEE Transactions on Software Engineering 28(2), 183–200, 2002.

[8] A. Solar-Lezama, L. Tancau, R. Bodík, S. A. Seshia and V. A. Saraswat. [Combinatorial Sketching for Finite Programs](https://people.eecs.berkeley.edu/`sseshia/pubdir/asplos06-final.pdf). ASPLOS, 404–415, 2006.

[9] R. Zhong, T. Yu and D. Klein. [Semantic Evaluation for Text-to-SQL with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/). EMNLP, 2020.

[10] X. Chen, M. Lin, N. Schärli and D. Zhou. [Teaching Large Language Models to Self-Debug](https://openreview.net/forum?id=KuPixIqPiq). ICLR, 2024.
