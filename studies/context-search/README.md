# Finding counterexamples to DAX measures under a query budget

On an empty ledger, a GPT-4.1 measure correctly reported 0 paying customers. As soon as we added a voided sale, the count became BLANK. Nobody had paid in either case. All 72 ordinary probes for this indicator missed the contradiction, which surfaced when we checked every ledger in a small, explicitly bounded set.

No change of search order could have exposed that failure in the original pool. We therefore studied two questions separately. How quickly can a reviewer find a contradiction among the available probes, and which failures come to light only when the ledgers change? In both comparisons, we first asked what the measure’s outputs could establish on their own, then scored the same observations against a reference.

## Reproduce the study

Both commands run offline from the repository root with Python 3.11 or later and its standard library. The HTML export can replace an earlier report, but the tables need a fresh output directory.

```console
python lab.py probe verify
python lab.py probe replay --html runs/context-search.html --out runs/context-tables
```

In the generated HTML file, **Witnesses** lets you choose a task and draft, then compare two ledger states or switch among A, B and their union. Highlighting shows which rows pass the external filters. Because DAX can change those filters internally, the view also includes the expression, structural risk signals and the outcome of each attempted deletion. Tasks 01 and 06 have no reduced witnesses here.

For a comparison across drafts, **Budgets** shows how many each policy reached at a given cost. **Outcomes** counts individual evaluations, while **Bounded checks** describes the finite domains in which we examined every permitted selection.

The [sealed archive](evidence.zip) holds the native observations for search, bounded checking and reduction, along with five derived tables. Its SHA-256 digest is `646de4d4aef07239194df671a85639fb7e45286e1df1022c08ca02b72a6b360b`. After checking that digest and the file inventory, the [replayer](../../src/context_evidence.py) reconstructs the requests from the fixed task definitions and [original expressions](../cross-model/six-settings.zip). Every recorded response must have a matching request, and each of the five rebuilt UTF-8 JSON files must match its archived counterpart byte for byte.

| Export | What to check |
|---|---|
| `budgets.json` | Probe and physical request budgets, paired deciles, queries to first counterexample (QFC) and normalized area |
| `trajectories.json` | All 4,400 orderings, costs and first hits |
| `quadrants.json` | Four mutually exclusive outcomes for each formula |
| `minimal.json` | Initial and final ledgers, failure signatures, ddmin trials and single deletions |
| `bounded.json` | Scope, representative counts, law checks and certificate digests |

We reused all 4,512 search requests from the original Power BI Desktop Tabular 17.0.83.18 run (619.63 s), verifying that the recording and four-way outcomes matched the previous release byte for byte. A new private session of the same engine handled all four bounded domains (700 imports, 3,979 query batches, 650.97 s) and the subsequent reductions (255 requests, 100.27 s). All timings include loading. Because a fresh run produces new timestamps, byte comparisons apply only to reconstructions from a fixed recording.

Older commands still accept the small [search](search.zip), [bounded](bounded.zip) and [minimal](minimal.zip) archives, each of which identifies one component and pins the digest of `evidence.zip`. The [earlier pool audit](pool.zip) retains 900 independent receipts plus the original timings for 816 observations shared with the search recording. Replay combines those timings with the shared observations to reconstruct and check the original payload, while the pilot and axiom audits use separate inputs.

To repeat the native work on Windows with Power BI Desktop, use `python lab.py probe seal --out runs/recapture.zip` and then `python lab.py probe verify --archive runs/recapture.zip`.

## Outcomes on the frozen panel

Of the 60 drafts generated across ten indicators in the [six-setting study](../cross-model/README.md), 35 ran on the native engine. Eleven failed at least one cell on the earlier 27-cell grid, while the other 24 drafts, including all 20 from GPT-5.5, passed every cell. We report the ten official references and ten deliberately faulty controls separately.

Before scheduling a single query, we generated 684 contexts (468 pairs and 216 triads) and assigned each formula the probes for its indicator. The 3,768 formula–probe evaluations produced 8,724 cell observations, but an evaluation counts once even if several cells are wrong.

When the inputs meet a law’s preconditions, the candidate’s outputs alone can establish a violation. Agreement is harder to interpret because a measure can give the same wrong answer twice. If the law holds but any coordinate differs from the calibrated reference, we count a differential-only error. An execution failure takes precedence over either verdict.

| Panel | Formulas | Law violation | Differential only | Runtime error | Consistent and exact | Total |
|---|---:|---:|---:|---:|---:|---:|
| Original drafts | 35 | 118 | 410 | 0 | 1,872 | 2,400 |
| Deliberate controls | 10 | 123 | 257 | 0 | 304 | 684 |
| Official references | 10 | 0 | 0 | 0 | 684 | 684 |

At the **draft** level, the ordinary laws caught 8 of the 11 known failures, while the reference comparison brought that count to 11. On these same inputs, both criteria caught all ten controls without flagging any of the 24 previously exact drafts.

## Search under a fixed budget

For each of 20 paired seeds, the four policies traversed the same pool without replacement. A pair and a triad each cost one logical probe, although editing a ledger costs two physical requests because the engine must evaluate both versions. Scheduling can depend on the schema, structural signals and previous candidate outputs. We introduce the reference only after the order is fixed, so both endpoints measure the same sequence of decisions. The [protocol](protocol.md) gives the update rule, and the [complete tables](budgets.md) include deciles and physical request costs.

A calendar anchor such as `MAX('D'[Date])` gives us a reason to try an idle date, but it tells us little about how the measure handles another store. We raise the priority of an idle store only when a read on the external entity axis suggests that the formula expects a single selected member.

Each seed shuffles the six families into a ring, which sets the rotation for round robin and breaks ties for Adaptive without changing its update rule. Static AST visits equally ranked families in turn before spending a second probe on any of them. Since the ring uses a separate random stream, random search retains all 1,100 original orders.

| Endpoint | Policy | Mean drafts at 5 | At 12 | All | Mean QFC | Median QFC | Normalized area |
|---|---|---:|---:|---:|---:|---:|---:|
| Laws | Random | 6.30 | 7.35 | 8 | 5.17 | 3 | 0.9407 |
| Laws | Round robin | 6.45 | 7.35 | 8 | 4.91 | 3 | 0.9439 |
| Laws | Static AST | 3.75 | 4.00 | 8 | 10.04 | 11 | 0.8600 |
| Laws | Adaptive | 6.40 | 8.00 | 8 | 3.59 | 3 | 0.9601 |
| Laws and reference | Random | 10.25 | 10.85 | 11 | 1.98 | 1 | 0.9864 |
| Laws and reference | Round robin | 10.65 | 11.00 | 11 | 1.88 | 1 | 0.9878 |
| Laws and reference | Static AST | 11.00 | 11.00 | 11 | 1.44 | 1 | 0.9938 |
| Laws and reference | Adaptive | 9.75 | 9.75 | 11 | 3.80 | 1 | 0.9609 |

With laws alone, round robin led at one and five probes, while random search led at two and three. By twelve probes, Adaptive had reached all eight detectable drafts in every replicate.

With the original block order, Static AST could exhaust one family before trying another with exactly the same prior. After the revision, its mean QFC fell from 24.44 to 10.04 and the median from 25 to 11, although a lower-ranked family can still wait for an entire higher tier. Adaptive’s mean fell from 4.43 to 3.59 with laws alone but rose from 3.58 to 3.80 when the reference counted, leaving Static AST ahead on that criterion.

QFC and area include only drafts that the corresponding criterion can detect, and the seeds vary only probe order. We fixed the [revision](protocol.md) at `7fc09b4` after reviewing this panel. Because axis routing and tie handling changed together, this comparison cannot separate their effects or predict the gains on unseen tasks.

## Joint reduction and bounded verification

Two faulty counts on 03 and one daily mean on 04 escaped every ordinary law check, even though the reference had already exposed all eleven faults. Among the 35 original drafts, laws alone found 8 failures in the ordinary pool, 10 with the two earlier count domains and **11 of 11 known failures** with all four bounded domains. We account for these finite checks separately because they fall outside the search budgets above.

### Try a local measure

On Windows with Power BI Desktop, the first command checks the [frozen GPT-4.1 draft for 03](../../examples/empty-paid-set.dax) and replaces the local ZIP each time you run it.

```console
python lab.py probe --task 03 --formula examples/empty-paid-set.dax --budget 1 --bounded 1 --out runs/paid.zip
python lab.py probe --replay-custom runs/paid.zip
```

The formula file can contain a full `Name = expression` definition or a bare expression. Structural risks guide the first probe, after which the search reads one pair or triad at a time and reduces the first law violation it finds. You can run this check without installing a reference measure or writing Python answers.

The second command replays the local ZIP offline, using the recorded expression, observations and deletion trace. New custom captures use v2, while the [v1 reader](../../src/custom_v1.py) reconstructs the original order and non-null count domains for older captures. For search options, run `python lab.py probe search --help` or [create a model file](../../docs/README.md#create-a-model-file) to check your own tables.

The saved run illustrates why the payment filter matters. The draft returns 0 when it sees no customer ID, but it looks for IDs across all visible sales before applying that filter. A voided sale with an ID bypasses the empty-ledger branch even though nobody paid. Counting rows in the remaining empty set returned BLANK in both the live run and the replay.

### What the bound covers

The [enumerator](../../src/context_bounded.py) considers zero to three rows, two entities and every nonempty combination of entity and date selections. A repeated row is legal except on 01, where it would put two balances on the same account and day. Renaming an entity or a nonblank buyer preserves the ledger’s structure, while a blank buyer must remain blank. Only the daily mean permits date permutations because the snapshot and returning-buyer rules depend on chronology.

| Task | Row values | Labeled ledgers | Representatives | Selections | Laws per formula | Imports | Formulas |
|---|---|---:|---:|---:|---:|---:|---:|
| 01 · Closing balance | Two days, balance 0 or 1 | 65 | 35 | 315 | 154 | 55 | 4 |
| 03 · Paying customers | One day, X, Y or BLANK, Paid or Void | 455 | 131 | 393 | 823 | 237 | 7 |
| 04 · Daily mean | Three days, revenue −1, 0 or 1 | 1,330 | 147 | 3,087 | 6,681 | 348 | 5 |
| 07 · Returning buyers | Two days, X or Y | 165 | 45 | 405 | 471 | 60 | 6 |

The 358 representatives yield 4,200 base selections before we multiply by the number of formulas. When comparing a ledger before and after an insertion, the enumerator uses the same renaming at both ends so that existing rows still match. On task 04, for example, a zero line can split into −1 and +1 at the same store on the same day, in either order. We import the resulting ledgers separately, querying every formula for that task against the same import.

Across 14 drafts, four controls and four references, the engine evaluated 34,141 cells without a query failure. Those results supported 42,608 law checks. Thirteen formulas earned pass certificates, including all four references, which matched Python and satisfied every law.

| Draft | Task | Violations in ordinary probes | Violations in bounded scope | Bounded law |
|---|---|---:|---:|---|
| GPT-4.1 | 03 | 0 | 116 | Irrelevant row, count partition |
| Qwen2.5-Coder-7B | 03 | 0 | 118 | Count partition |
| GPT-4.1 mini | 04 | 0 | 28 | Weighted partition |
| GPT-4.1 mini | 07 | 15 | 21 | Idle member, count partition |
| Qwen2.5-Coder-7B | 07 | 3 | 236 | Count partition |

**Why three days matter.** In the reduced example for 04, store A records −1 on each of the first two days and B records zero on the third. We selected A alone and split the window after day one. Because the draft clears the store filter with `ALL(E)` when finding trading days and summing revenue, B contributes a day without changing the amount.

The draft reports −1 for the first part and −1/2 for the second. Its combined mean of −2/3 falls between those values, so a range check alone would accept it. Yet A traded on one day in each part, giving the two reported values equal weight. Their implied mean of −3/4 contradicts the combined result without requiring an independent calculation of revenue.

On 03, all formulas passed the 165 irrelevant-row checks that inserted a paid line with a blank buyer, even though both faulty counts had already failed in the earlier domain. The deliberate controls produced six violations on 01, twelve on 03 and 292 on 04 (72 splits and 220 weighted partitions). The 07 control, however, satisfied every bounded law despite disagreeing with the reference on 33 cells. A larger revisit probe in the ordinary pool caught it.

Each certificate identifies the scope, formula, contracts, engine version and receipt digest for the representatives and transitions examined. A pass extends to other labelings only if the formula respects the assumed permutations and ignores surrogate row IDs. A test for a specific store name, line order or calendar order on 04 can break that equivalence. Since we extended the domain after seeing the missed draft, the recovery rate describes this panel.

### What a deletion proves

For each faulty draft, the [joint reducer](../../src/context_reduce.py) starts with the first law violation in Adaptive’s seed-0 order, using the first reference discrepancy only if no probe violates a law. Separate proofs cover five bounded examples and the multi-table controls for 08 and 10.

One edit removes a fact row, a reporting row, a selected entity or a selected date from every view where it appears, including the union. Existing rows keep their IDs on both sides of a ledger edit, while the appended row receives its own ID. The underlying E and D tables stay intact to preserve foreign keys and history.

After each edit, we recheck the schema and law preconditions before asking the engine to evaluate the smaller ledger. For a law violation, we preserve the law and failure subtype, including BLANK positions or the direction of a violated bound. For a reference discrepancy, each affected coordinate must keep its error direction. A runtime error cannot substitute for either failure.

| Mean size per faulty draft | Initial | 1-minimal |
|---|---:|---:|
| Rows | 11.09 | 1.27 |
| Selected entities | 2.27 | 1.73 |
| Selected dates | 2.64 | 1.18 |
| All selected members | 4.91 | 2.91 |

The means cover one ordinary example from each of the 11 faulty drafts, including two whose failures require no fact rows at all. We report the multi-table controls separately, since rows in a second table can establish eligibility even when they contribute nothing to revenue. Those ledgers shrank from 45 to 7 rows on 08 and from 26 to 12 on 10.

Of the 46 remaining single deletions in the 11 primary proofs, 35 break the contract, seven change the failure subtype and four eliminate the discrepancy. Across the 18 certificates, we recorded 91 final checks, including all seven deletions for the daily mean above. Each proof establishes 1-minimality under its stated predicate, although another sequence of edits may yield a smaller ledger.

To repeat verification locally, run `python lab.py probe verify --capture runs/proofs.zip`. Once it has written `runs/proofs-bounded.zip` and `runs/proofs.zip`, replay both with `python lab.py probe verify --archive runs/proofs.zip`.

## Two-round repair with a public guard

Qwen2.5-Coder-7B revised seven commercial drafts and four of its own, with two turns per draft in each of four conditions. Although Reduced and Guarded began with identical prompts, only Guarded could veto a proposal that failed to execute or broke a previously satisfied public check. We locked all 44 final selections before opening either of the two hidden ledgers.

| Drafts | Feedback | Exact solved | Gained | Lost | Correct | Execution error cells |
|---|---|---:|---:|---:|---:|---:|
| Commercial | Numeric | 0/7 | 0 | 0 | 47/126 | 0 |
| Commercial | Unreduced | 0/7 | 0 | 0 | 47/126 | 0 |
| Commercial | Reduced | 0/7 | 0 | 0 | 47/126 | 0 |
| Commercial | Guarded | 0/7 | 0 | 0 | 47/126 | 0 |
| Qwen | Numeric | 0/4 | 0 | 25 | 4/72 | 18 |
| Qwen | Unreduced | 0/4 | 0 | 0 | 29/72 | 0 |
| Qwen | Reduced | 0/4 | 0 | 12 | 17/72 | 0 |
| Qwen | Guarded | 0/4 | 0 | 0 | 29/72 | 0 |

Although no local arm gained a hidden cell, the choice of feedback affected which correct answers survived. On a single Qwen draft (07), the guard preserved the twelve passes lost under reduced feedback alone, matching the result with the full ledger. On the commercial drafts, 46 of 56 replies repeated the current expression and the guard never intervened.

In the [one-turn study](../repair/README.md), the original models gained 19 cells and lost 24 with numeric feedback. Adding transaction examples yielded 22 gains and seven losses. Since the repairer, evidence and output limits also changed between studies, these figures cannot isolate the effect of another turn.

Run `python studies/context-search/cegis_repair.py replay` to verify the [recording](cegis-results.zip), or consult the [study report](cegis.md) for the paired comparisons, error accounting and public selection process.

## Supporting audits

The audits below retain their original evidence and timings, but their probes overlap with the final evaluation and would inflate the totals if counted again.

## Unranked scenario pool

The [generator](../../src/context_scenarios.py) takes only an indicator and an integer seed, so it can build the full pool before the audit loads a formula. The offline command `python lab.py probe pool` verifies the [native observations](pool.zip) for every case, without ranking, early stopping or reduction.

With the default seed of 1729, the generator produces **468 pairs and 216 triads**. A pair compares two filter selections or physical ledgers. A triad adds a third view, the union of two disjoint selections. Because several selections may share a ledger, the number of probes overstates the number of independent examples.

| Indicator | F1 | F2 | F3 | F4 | F5 | F6 | Reference exact | Control violates law | Control wrong only by comparison |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 01 · Closing balance | 12 | 12 | 12 | — | 12 | 12 | 60/60 | 12 | 12 |
| 02 · Cash received | 12 | 12 | 12 | 12 | 12 | 12 | 72/72 | 12 | 45 |
| 03 · Paying customers | 12 | 12 | 12 | 12 | 12 | 12 | 72/72 | 12 | 24 |
| 04 · Daily mean | 12 | 12 | 12 | 12 | 12 | 12 | 72/72 | 14 | 10 |
| 05 · Daily peak | 12 | 12 | 12 | 12 | 12 | 12 | 72/72 | 9 | 28 |
| 06 · Gross margin | 12 | 12 | 12 | 12 | 12 | 12 | 72/72 | 17 | 25 |
| 07 · Returning buyers | 12 | 12 | 12 | 12 | 12 | 12 | 72/72 | 2 | 38 |
| 08 · Comparable growth | 12 | 12 | 12 | 12 | 12 | 12 | 72/72 | 15 | 27 |
| 09 · Open orders | 12 | 12 | 12 | — | 12 | 12 | 60/60 | 6 | 24 |
| 10 · Comparable stores | — | 12 | 12 | 12 | 12 | 12 | 60/60 | 24 | 24 |
| **Total** | **108** | **120** | **120** | **96** | **120** | **120** | **684/684** | **123** | **257** |

All ten faulty controls violated a law at least once, yet they returned the correct answer on 304 cases and never failed at runtime. Tabular and Python agreed exactly across 1,584 reference observations, including 156 blanks, even though the audit permits an absolute tolerance of 1e-8 on 04, 06 and 08.

### What varies

- **F1 and F2** add an idle entity or date after checking all facts, inactive keys and reporting tables. Returning buyers keep their original window start, while open orders keep their cutoff. Indicator 10 requires two status rows per store, so no store qualifies as idle.
- **F3** splits stores or accounts, varying the overlap in customers and the signs of transactions. For daily means, the two parts must have disjoint trading days. Signed peaks require identical trading days because a negative contribution on a day when the other store is idle can invalidate the upper bound.
- **F4** splits dates except on 01 and 09, where summing successive closing balances or open-order counts can count the same stock twice. For 07, the eligibility check includes unselected stores and gap days in the company history to exclude buyers who would change cohort at the split.
- **F5** adds an idle member or irrelevant row to a boundary case, such as an empty ledger, a booked zero or a reversal. We also test invalid statuses, zero denominators and orders already delivered, since a measure can satisfy the law by returning the same incorrect BLANK in both views.
- **F6** tests competing dates, changed cutoffs, superseded snapshots, revisits, split lines and irrelevant facts. A sale outside the current window can still affect growth on 08, for example, if it falls on a mapped prior day. We exclude both windows for that insertion.

The [core](../../src/scenario_core.py) and [advanced](../../src/scenario_advanced.py) builders use three ledgers per indicator, varying window width or spacing, history, row multiplicity, overlap and amounts with the seed. Every probe must pass the schema and law checks.

To remove duplicates within each indicator, the generator computes two digests covering both physical states. The first ignores labels, row order, selected-member order and which side of a partition comes first. The second also replaces stores and buyers by roles, dates by positions and amounts by signs. Structurally distinct probes can still reveal the same defect.

### A missed draft on returning buyers

The frozen Qwen2.5-Coder-7B draft passed all nine original pairs, yet failed **24 of 72** cases here. Three partitions expose a contradiction directly. On June 27, 2031, for example, stores A, C and their union return `1, BLANK, 1`, even though the count contract requires a number when a store makes no sale.

The other 21 failures require a reference, as the following buyer history illustrates. A new buyer visits A on June 27 and C on June 29, both inside the selected window. When the reviewer selects only C, the draft moves the boundary between current sales and purchase history to the first sale visible at that store. The earlier purchase at A now qualifies as history, so the original selection and its idle-date extension both return 1 instead of 0.

The daily-sum **control** fails for a different reason. When one returning buyer visits A on both days, the daily counts and their union are `1, 1, 2`. The combined count should be 1, but the sum still satisfies subadditivity. A repeat purchase provides a stronger test because one more sale to a buyer already counted changes the result from 2 to 3.

### Reproduce the capture

For each case, the [audit](../../src/pool_study.py) regenerates the inputs and native request, verifies the selections and visible row IDs, then recomputes both verdicts. One private Power BI Desktop Tabular 17.0.83.18 process evaluated the 20 references and controls plus the original Qwen draft in 21 catalogs. Grouping requests by physical ledger avoided repeated imports, bringing the run to 1,716 native requests in 183.46 seconds.

For a new local run on Windows with Power BI Desktop, choose an unused archive path.

```console
python lab.py probe pool --capture runs/pool-1729.zip --seed 1729
python lab.py probe pool --archive runs/pool-1729.zip
```

The calibration and nine-pair search below use their own original fixtures and replay commands.

## Axiom calibration across ten indicators

The offline command `python lab.py probe axioms` replays the [native audit](axioms.zip) of the business rules themselves. We held the search strategy fixed and chose two ledgers without consulting held-out outcomes, adapting one from the original screening ledger and building the other by hand. Each law on each ledger counts once, even when two laws share three observations.

| Indicator | Bound laws | Reference exact | Control violates law | Control wrong only by comparison |
|---|---|---:|---:|---:|
| 01 · Closing balance | Idle, **Add** | 4/4 | 2 | 2 |
| 02 · Cash received | Idle, Add, **Irrelevant** | 6/6 | 2 | 4 |
| 03 · Paying customers | Idle, Count, **Duplicate**, Irrelevant | 8/8 | 2 | 6 |
| 04 · Daily mean | Idle, Bounds, **Split** | 6/6 | 2 | 4 |
| 05 · Daily peak | Idle, **Peak**, Upper | 6/6 | 2 | 4 |
| 06 · Gross margin | Idle, Bounds, **Weighted** | 6/6 | 2 | 4 |
| 07 · Returning buyers | Idle, Count, **Duplicate**, Irrelevant | 8/8 | 2 | 6 |
| 08 · Comparable year-over-year growth | Idle, Bounds, **Weighted** | 6/6 | 2 | 4 |
| 09 · Open orders | Idle, Count, **Cutoff** | 6/6 | 2 | 4 |
| 10 · Comparable stores | Add, **Irrelevant** | 4/4 | 2 | 2 |
| **Total** | | **60/60** | **20** | **40** |

The law in bold caught the deliberately faulty control on both ledgers, and every control failed the reference comparison without a runtime error. Because these cases target specific faults, zero false alarms across the 60 reference checks tells us little about recall on model drafts.

### What each law requires

Before comparing any outputs, the [contract layer](../../src/context_axioms.py) checks that the case meets the law’s preconditions. A pair needs two observations, but a partition requires three nonempty selections covering A, B and their union. The parts must be disjoint on one axis and identical on the other.

| Short name | Contract | Domain and assertion |
|---|---|---|
| Idle | `idle_member_invariance` | Adding one member absent from all associated facts and reports preserves the value, including BLANK. Keep the cohort start or order cutoff fixed. |
| Irrelevant | `irrelevant_row_invariance` | A new row cannot change the result if it hits only the order date, fails the paid filter, falls after the purchase window, or cannot contribute to comparable-store revenue. |
| Duplicate | `duplicate_buyer_invariance` | An extra qualifying purchase by a customer already counted leaves the distinct count unchanged. |
| Split | `line_split_invariance` | Two lines with the same combined amount, store and day preserve the daily mean. |
| Cutoff | `cutoff_invariance` | The closing stock depends on the last selected date. Changing earlier selections preserves it. |
| Count | `non_negative_subadditivity` | For a common date window, counts are nonnegative integers. The union is at least the larger part and at most the sum. BLANK violates the count contract. |
| Add | `additive_partition` | The union equals the sum. Split balances by entity only. Each balance part needs a snapshot and each comparable-store part needs an eligible store. |
| Bounds | `convex_combination_bounds` | The union lies between the parts. Daily means partition trading dates. Ratios require positive revenue or comparable prior sales in each part. |
| Weighted | `weighted_partition_identity` | The union equals the weighted mean of the two candidate results. Weights come from input denominators only. |
| Peak | `peak_partition` | Over disjoint observed date sets the combined peak equals the larger peak, including signed values. |
| Upper | `peak_upper_bound` | Across stores the combined peak is at most the sum of peaks. Require nonnegative rows or identical trading-day support. |

**Why the stronger check matters.** On 08, the control reports growth of 50% and 4.35% in the two parts, so a range check accepts its combined rate of 27.17%. The prior amounts, however, were 30 and 23. Applying those weights to the reported rates gives 30.19%, exposing the discrepancy without a reference.

### Two independent decisions

1. Given the law, any required input weights, candidate outputs and cell-error flags, the first check returns `metamorphic_violation`, `runtime_error` or `self_consistent`. We allow an absolute tolerance of 1e−8 for means and ratios and require exact agreement elsewhere, always distinguishing BLANK from zero.
2. Calibration stops if the native `StudyReference` disagrees with the Python rule at any coordinate or violates a law. A self-consistent candidate becomes `oracle_only_discrepancy` if any value differs from the reference, or `consistent_and_exact` if every value agrees. Errors and direct violations keep their original labels.

The [native adapter](../../src/context_native.py) preserves active and inactive date roles. For 08 it loads the explicit prior-date mapping and unique store-day reports to exclude unmapped days and incomplete pairs. For 10, each store needs exactly one status per fixed window and selections must use Current dates. A pair or triad on one ledger fits in one batch, but a physical edit requires two imports in the same catalog because a measure that clears filters could otherwise recover rows meant to be absent.

Power BI Desktop Tabular 17.0.83.18 ran 172 distinct requests in 184 batches across 32 catalogs within one process (80.08 seconds). The [fixture builder](../../src/axiom_cases.py) and [audit](../../src/axiom_study.py) reconstruct each check from the receipts. When we reran all 30 screening checks on controls without installing a reference, the candidate values and first-layer decisions matched calibration.

A separate GPT-4.1 draft on 07 aborted the combined query despite `IFERROR`. In both modes, isolating A, B and the union exposed the same text-to-Boolean conversion failure, while the corresponding queries without the candidate succeeded. We report this regression outside both control columns. Any batch failure we cannot explain, including an infrastructure error, stops the audit.

### Native commands

On Windows with Power BI Desktop, use `python lab.py probe axioms --task 08 --formula growth.dax` to check a UTF-8 expression against the applicable laws. All ten indicators support this candidate-only check, which leaves exactness undecided. To rebuild the calibration, choose a fresh archive path for `python lab.py probe axioms --capture runs/new-axioms.zip` and replay it with `python lab.py probe axioms --archive runs/new-axioms.zip`.

## Historical nine-pair pilot

Run `python lab.py probe replay --archive studies/context-search/pilot.zip --html runs/pilot.html` to inspect the pilot, which has its own schedule and counts outside the four-policy comparison.

Customer J bought twice from Cedar, with only the second purchase inside the reporting period. GPT-4.1 mini counts one returning buyer with Cedar selected, but adding Juniper drops the count to zero even though the same purchase remains visible. The draft filters current purchases to the store identified by `SELECTEDVALUE(E[Entity])`, which returns BLANK at the grand total when both stores are in scope.

This follow-up uses lines 2 and 10 from the [published example](../minimization/README.md). The earlier reduction had to preserve current transactions at two stores. Here the pair needs only an added filter member and an unchanged business answer, so both examples qualify as minimal under their respective criteria.

With seed 1729, the [generator](../../src/context_scenarios.py) makes three variants of each of three rules per task by varying dates, customers, fact values and purchase history locations. We designed these probes after inspecting the older study, so their hit rates cannot estimate how often production measures fail.

| Task | Changes that should preserve the answer |
|---|---|
| 07 · Returning buyers | Include a store with no current purchases, another purchase by a returning buyer already counted, or a first-time buyer. |
| 03 · Distinct paying customers | Include only unpaid transactions in an empty selection, an already counted buyer, or a payment without a customer ID. |
| 01 · Closing balance | Select a later day without a report, add an account with a later zero balance, or include an earlier superseded snapshot. |

Each pair keeps the tables fixed while adding a single member to one filter. In a single batch, Tabular reads the grand totals, their scope, selected members and visible row IDs for both views. The native DAX reference and Python business rule must agree on both answers. Any change in the candidate’s result violates the rule, including a change to or from BLANK. We track identical wrong values separately and exclude failed evaluations from the counterexamples.

### What the pilot found

We ran nine checks on each of the 11 executable first drafts for these tasks in the [frozen comparison](../cross-model/README.md). Only the ledgers were new, and we generated them independently of the historical two-row follow-up.

| Original draft | Changed answer | Same wrong answer | First reduced example |
|---|---:|---:|---|
| 07 · GPT-4.1 mini | 7/9 | 0/9 | Two sales. Add an idle store. 1 → 0. |
| 03 · GPT-4.1 | 3/9 | 0/9 | One void sale. 0 → BLANK. |
| 03 · Qwen2.5-Coder-7B | 0/9 | 3/9 | BLANK on both sides when the answer is 0. |
| Other eight drafts | 0/72 | 0/72 | No discrepancy in this set. |

The pairs alone flag two drafts, while the reference identifies a third. The Qwen returning-buyer measure passed all nine pairs despite its known errors in the older study.

All three deliberately faulty controls violated a law, and the three reference measures passed all 27 checks. Alongside the eleven originals, we tested an older Qwen A balance formula after mapping `Balances[Amount]` to `Snapshots[Balance]` and `RELATEDTABLE(Balances)` to `RELATEDTABLE(Snapshots)`. It failed six of nine pairs. In the first reduced example, the balance changes from 95 to BLANK as soon as the selection includes a later date for which the account has no snapshot.

### Static priors in the historical pilot

```console
python lab.py probe priors
python lab.py probe priors --all-drafts
```

The first command reports the three-indicator suite, listing controls, references and the mapped formula separately. The second covers all 35 executable first drafts from the ten indicators. The eleven pilot drafts are already among those 35, and neither command needs to run DAX or call a model.

The [analyzer](../../src/context_risk.py) accepts `prioritize(schema_contract, expression, families=None)`, where the contract provides a `schema` mapping tables to typed columns, a `measure_table`, external `axes` as table-column pairs and `relationships`. For each relationship, the caller supplies the foreign and primary endpoints, active state and cross-filter direction. Only the [catalog adapter](../../src/context_search.py) knows which business probes are available.

Each column lists the number of drafts at **score 0 / 1 / 2 / 3**, from no signal through a weak or guarded pattern to a direct cue and a high-priority check. Each family takes its strongest signal, and the pilot ranks probes by the highest linked family score, breaking ties in catalog order.

For compatibility with the six-family pilot, these counts group both idle axes together. The [current scheduler](../../src/context_policy.py) requests `idle_entity_extension` and `idle_date_extension` separately and resolves ties with the seeded ring.

| Family | Example signal | 11 drafts | 35 drafts |
|---|---|---:|---:|
| `idle_dimension_extension` | Reading one selected member or anchoring on the calendar | 6 / 3 / 0 / 2 | 10 / 16 / 0 / 9 |
| `cross_entity_consolidation` | Iterating entity members or anchoring on a fact date | 3 / 2 / 2 / 4 | 19 / 6 / 4 / 6 |
| `cross_date_consolidation` | Iterating selected dates or replacing a date filter | 3 / 2 / 6 / 0 | 8 / 6 / 13 / 8 |
| `empty_or_filtered_out_scope` | Testing a local minimum for BLANK before counting another set | 0 / 3 / 6 / 2 | 0 / 7 / 26 / 2 |
| `out_of_window_or_inactive_relation` | Multiple fact dates, competing keys, or a filter path override | 3 / 3 / 5 / 0 | 6 / 3 / 22 / 4 |
| `superseded_or_duplicate_grain` | Iterating physical facts or aggregating duplicate keys | 3 / 2 / 6 / 0 | 4 / 11 / 18 / 2 |

A correct calculation may deliberately override a filter path, for example, so a high score can warrant an early check even when the formula is sound. The analyzer follows grouped calls and lexical variable assignments, although it cannot resolve arbitrary virtual columns. Since these studies informed the rules, measuring predictive value would require testing them on new workloads.

### Historical comparison of search orders

The original priority order used task-specific hints, while the fixed baseline followed the order of the pilot rules above. Both schedules used the same nine pairs per draft, trying one variant of every rule before moving to the next variant.

| Pairs per draft | Drafts flagged by priority | By fixed order | Uniform random order, expected |
|---:|---:|---:|---:|
| 1 | 2 | 2 | 1.11 |
| 3 | 2 | 2 | 1.76 |
| 6 | 2 | 2 | 1.99 |
| 9 | 2 | 2 | 2.00 |

Both schedules found each affected draft on its first check, so priority offered **no gain over fixed order**. For a draft with h violating pairs and a budget of k, the uniform probability of detection is 1 − C(9 − h, k) / C(9, k). Summing those probabilities across the eleven drafts gives the expected count of formulas whose outputs change.

### How small is each example?

For the first violation per formula, the [reducer](../../src/context_search.py) tries deleting a fact, a selected entity or a date. Shared members leave both selections together, while the physical dimensions remain intact. A smaller pair must preserve the rule, which side is correct, each value’s sign or BLANK status and the direction of the discrepancy.

Across six reductions, all 32 final single deletions broke a rule prerequisite, so the engine needed no further queries. Each example is therefore 1-minimal under the stated edits, although another deletion order or set of operations could yield a smaller example.

The [pilot archive](pilot.zip) contains the original study JSON and its digest, with the ZIP digest pinned in [probe.py](../../src/probe.py). One Power BI Desktop Tabular 17.0.83.18 process ran 162 search batches, 30 additional reduction batches and the separate historical pair in 112.62 seconds.

For format 1, replay validates the stored schedule’s scores, coverage and tie handling before reconstructing requests in that order. After comparing the recorded native observations with Python, it reproduces every reduction and checks the resulting certificates. New pilot captures use format 2, which recomputes the static ranking from the schema and expression so that we can verify how the ordering arose.

### Reproduce a pilot search locally

Live capture requires Windows x64, Windows PowerShell and Power BI Desktop. To test the assumption that the last selected date always has a snapshot, for example, save this expression as a UTF-8 file named `balance.dax`.

```dax
VAR LastDay = MAX('D'[Date])
RETURN CALCULATE(SUM('Snapshots'[Balance]), 'D'[Date] = LastDay)
```

```console
python lab.py probe capture --task 01 --formula balance.dax --seed 5983 --budget 3 --out runs/balance.zip
python lab.py probe replay --archive runs/balance.zip --html runs/balance.html
```

The pilot stores the expression and native results locally, stopping at the first violation or after the requested 1–9 pairs. Because reduction follows the search, its queries have a separate count. A custom measure must match the [table schemas](../cross-model/) for task 01, 03 or 07. To recapture the full pilot without replacing the bundled evidence, use `python lab.py probe capture --out runs/new-study.zip`.
