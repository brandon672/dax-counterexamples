# Finding counterexamples to DAX measures under a query budget

An empty store has zero paying customers. Record one voided sale and the number of paying customers should stay at zero. A GPT-4.1 draft instead changes its answer from 0 to BLANK. All 72 ordinary probes for this indicator missed the contradiction. A check over tiny ledgers exposed it with one row.

We asked two questions. How quickly can a search find contradictions without a reference answer? Which failures remain invisible even after it exhausts the available probes?

## Reproduce the study

Use Python 3.11 or later from the repository root. The commands below need only the checkout and the standard library. Choose fresh output paths.

```console
python lab.py probe verify
python lab.py probe replay --html runs/context-search.html --out runs/context-tables
```

Open the HTML file locally. In **Witnesses**, select a task and a draft. Switch between the two ledger states or between A, B and their union. The highlighted rows show filter visibility. A formula can change this scope internally. Inspect the expression and static signals alongside the deletion checks. Tasks 01 and 06 have no reduced witnesses in this panel. **Budgets**, **Outcomes** and **Bounded checks** report different units of analysis.

The [sealed archive](evidence.zip) contains the three native runs and five derived tables. Its SHA-256 is `68df19b4a3e98f11a2d0417462055468a2f7bbd2129f7e99def02258a45ff126`. The [replayer](../../src/context_evidence.py) checks the digest and file inventory, regenerates the requests from the fixed task definitions and [original expressions](../cross-model/six-settings.zip), and consumes exactly the recorded receipts. It recomputes all five UTF-8 JSON files before comparing their bytes with the archive.

| Export | What to check |
|---|---|
| `budgets.json` | Probe and physical request budgets, paired deciles, queries to first counterexample (QFC) and normalized area |
| `trajectories.json` | All 4,400 orderings, costs and first hits |
| `quadrants.json` | Four mutually exclusive outcomes for each formula |
| `minimal.json` | Initial and final ledgers, failure signatures, ddmin trials and single deletions |
| `bounded.json` | Scope, representative counts, law checks and certificate digests |

The final capture used Power BI Desktop Tabular 17.0.83.18 in three private sessions. Search used 4,512 native requests (619.63 s), bounded checks used 857 (499.10 s) and reductions used 263 (128.37 s). Search and verification overlapped. These timings include model loading and are descriptive. The recapture reproduced the earlier search observation digest and all policy orders. Receipt times change on a fresh run. The byte comparison concerns results rebuilt from a fixed recording.

To repeat the native work on Windows with Power BI Desktop, use `python lab.py probe seal --out runs/recapture.zip` and then `python lab.py probe verify --archive runs/recapture.zip`. The original [search](search.zip), [bounded](bounded.zip) and [reduction](minimal.zip) recordings remain available for independent checks.

## Outcomes on the frozen panel

The [six-setting study](../cross-model/README.md) contained 60 drafts across ten indicators. This study includes the 35 executable drafts. Eleven failed at least one coordinate in the earlier 27-cell evaluation. The other 24 passed that grid, including all 20 GPT-5.5 drafts. We kept the ten official references and ten deliberately faulty controls separate.

We generated 684 contexts (468 pairs and 216 triads) before scheduling. Each formula received only the probes for its indicator. The 3,768 formula–probe evaluations produced 8,724 cell observations. A law violation uses only candidate outputs and declared preconditions. A differential-only error satisfies that law but disagrees with the calibrated reference. Execution failures have their own category. Each entry below counts a probe once, even if several of its cells are wrong.

| Panel | Formulas | Law violation | Differential only | Runtime error | Consistent and exact | Total |
|---|---:|---:|---:|---:|---:|---:|
| Original drafts | 35 | 118 | 410 | 0 | 1,872 | 2,400 |
| Deliberate controls | 10 | 123 | 257 | 0 | 304 | 684 |
| Official references | 10 | 0 | 0 | 0 | 684 | 684 |

At the **draft** level, the ordinary laws detected 8 of 11 known failures. Adding the reference comparison detected all 11. Neither endpoint flagged any of the 24 previously exact drafts. Both endpoints detected all ten controls. Zero observed false alarms on this panel cannot establish soundness beyond the tested contexts.

## Search under a fixed budget

Each policy traversed the same pool without replacement for 20 paired scheduling seeds. One logical probe evaluates one pair or triad. A change to the ledger requires two physical requests. The scheduler sees the schema, structural signals and past candidate observations. Reference labels enter after the order is fixed. The [protocol](protocol.md) gives the update rule and the [complete tables](budgets.md) include deciles and physical request costs.

| Endpoint | Policy | Mean drafts at 5 | At 12 | All | Mean QFC | Median QFC | Normalized area |
|---|---|---:|---:|---:|---:|---:|---:|
| Laws | Random | 6.30 | 7.35 | 8 | 5.17 | 3 | 0.9407 |
| Laws | Round robin | 5.80 | 7.35 | 8 | 5.42 | 3 | 0.9361 |
| Laws | Static AST | 1.80 | 2.00 | 8 | 24.44 | 25 | 0.6447 |
| Laws | Adaptive | 6.05 | 8.00 | 8 | 4.43 | 3 | 0.9478 |
| Laws and reference | Random | 10.25 | 10.85 | 11 | 1.98 | 1 | 0.9864 |
| Laws and reference | Round robin | 10.75 | 11.00 | 11 | 1.69 | 1 | 0.9904 |
| Laws and reference | Static AST | 9.90 | 10.00 | 11 | 3.45 | 1 | 0.9660 |
| Laws and reference | Adaptive | 9.45 | 9.75 | 11 | 3.58 | 1 | 0.9642 |

At five probes, random search found more law violations per panel than adaptive search. By twelve probes, adaptive search reached all eight detectable drafts in every replicate. With a reference, round robin had the lowest mean QFC. No policy led at every budget. QFC and area condition on drafts reachable at the stated endpoint. The seeds vary order only. The cases share ledgers, and some failure patterns were known before the protocol was fixed. These comparisons cannot estimate performance on unseen business tasks.

## Joint reduction and bounded verification

The finite check covered tasks 03 and 07. It caught both task 03 drafts missed by the ordinary laws, taking law-based coverage from **8/11 to 10/11** across the original panel. The remaining discrepancy, GPT-4.1 mini on the daily mean (04), lies outside this finite domain. Reference-assisted coverage stayed at 11/11.

### Try a local measure

On Windows with Power BI Desktop installed, start with the [frozen GPT-4.1 draft for 03](../../examples/empty-paid-set.dax). Choose a fresh output path.

```console
python lab.py probe --task 03 --formula examples/empty-paid-set.dax --budget 1 --bounded 1 --out runs/paid.zip
python lab.py probe --replay-custom runs/paid.zip
```

The custom path takes a DAX expression without a measure name. It scores structural risks, asks for one probe at a time and reduces the first law violation. It installs no reference measure and reads no Python answers. The ZIP stores the expression, observations and deletion trace locally. The second command works offline. For all options, use `python lab.py probe search --help`.

With an empty ledger the draft returns 0. Adding one voided sale should leave the paid-customer count unchanged. Instead the result becomes BLANK. The draft checks for a customer ID before it filters for paid sales. One voided line suffices to expose the contradiction. The live command above and its offline replay both reproduced the failure.

### What the bound covers

The [enumerator](../../src/context_bounded.py) covers multisets of 0–3 sales lines, including repetitions, with two stores and two non-null buyers. Task 03 uses one date and two statuses (Paid and Void). Task 07 uses two ordered dates, so an earlier purchase may precede a later singleton selection. Null customer IDs, other dates and larger domains lie outside this bound.

Each schema has eight possible row types. Independent store and buyer permutations produce **45 representatives from 165 labeled multisets**. For exactly 0, 1, 2 and 3 lines the orbit counts are 1, 2, 12 and 30. The engine evaluates every nonempty combination of entity and date filters in a batch per ledger. For an insertion, both endpoints use the same renaming. The audit imports extra right-hand states when the appended ledger differs from a canonical representative.

| Task | Canonical selections | Idle | Count partitions | Irrelevant rows | Repeat buyers | Total law checks | Physical imports per formula |
|---|---:|---:|---:|---:|---:|---:|---:|
| 03 | 135 | 20 | 45 | 135 | 26 | 226 | 71 |
| 07 | 405 | 93 | 237 | 135 | 6 | 471 | 60 |

A pass certifies only the stated representatives and admissible transitions. Extending it to every labeling assumes the formula is invariant to renaming stores, buyers and surrogate line IDs. Literal names, lexical ordering and dependencies on line numbers can invalidate this assumption. Self-consistency alone cannot establish accuracy. The recorded benchmark also checks each cell against Python and the official native measure.

The 13 formulas produced 4,106 observed cells including the extra transition states. The 4,408 law checks reuse these cells. Seven formulas earned pass certificates, including both official references. Each certificate binds the scope, formula digest, contract inventory, engine version and receipt digest. No runtime errors occurred.

| Draft | Task | Law violations in 72 ordinary probes | Law violations in bounded scope | Example |
|---|---|---:|---:|---|
| GPT-4.1 | 03 | 0 | 38 | Excluded row changed the result |
| Qwen2.5-Coder-7B | 03 | 0 | 36 | A required count was BLANK |
| GPT-4.1 mini | 07 | 15 | 21 | Adding an idle store changed the count |
| Qwen2.5-Coder-7B | 07 | 3 | 236 | A required count was BLANK |

Both drafts missed by the ordinary laws in this panel now violate a law. The reference-assisted endpoint already detected all four faulty drafts. The other five executable drafts passed. This comparison covers two count tasks. In the separate artificial controls, the store-sum error on 03 violated eight laws. On 07 the daily-sum control was wrong on 33 observed cells but violated no law inside this bound. Its larger revisit probe remains useful.

### What a deletion proves

The [joint reducer](../../src/context_reduce.py) starts from the first law violation in the adaptive seed-0 order for each detected draft. Only when the full pool has no such violation does it take the first differential discrepancy. Separate proofs cover four bounded witnesses and the multi-table controls for 08 and 10.

The deletion domain contains each fact or reporting row, each selected entity and each selected date. A member is removed wherever it occurs, including the union. Both sides of a physical edit share existing row IDs. The appended row has its own ID. Physical E and D stay intact, preserving key relationships and history. Surviving views must satisfy the schema and law preconditions. A law witness retains the axiom and failure subtype, including blank positions or the direction of a bound violation. A differential witness retains each coordinate's error direction. Runtime errors never qualify.

| Mean size per faulty draft | Initial | 1-minimal |
|---|---:|---:|
| Rows | 11.09 | 1.09 |
| Selected entities | 2.45 | 1.73 |
| Selected dates | 2.91 | 1.27 |
| All selected members | 5.36 | 3.00 |

These means use one witness per draft across all 11 faulty originals. Three witnesses require no fact rows because the measure already fails on an empty scope. The independent multi-table controls shrank from 45 to 7 rows for 08 and from 21 to 12 for 10.

The 11 primary proofs contain 45 final deletion checks. Of these, 32 would break the input contract, eight change the failure subtype and five remove the required failure. Across all 17 certificates, 84 single deletions were checked. This establishes 1-minimality for the stated predicate, with no claim of global minimum size.

To repeat verification locally, run `python lab.py probe verify --capture runs/proofs.zip`. This writes `runs/proofs-bounded.zip` and `runs/proofs.zip`. Replay the pair with `python lab.py probe verify --archive runs/proofs.zip`.

## Proposed repair experiment

In the [earlier paired repair study](../repair/README.md), numeric feedback gained 19 held-out cells and lost 24. A single failed matrix evaluation accounted for 16 losses. The [offline protocol](cegis.md) compares two rounds of numeric feedback, full ledgers and reduced counterexamples with a regression guard. It freezes all final expressions before opening either held-out ledger. Run `python studies/context-search/cegis_repair.py dry-run` for the planned budget. No new model responses or held-out repair scores enter this report.

## Supporting audits

The following audits retain their earlier evidence and timings. Their probes overlap with the final evaluation and should not be added to its denominators.

## Unranked scenario pool

Run `python lab.py probe pool` to verify the [native observations](pool.zip) offline. The [generator](../../src/context_scenarios.py) takes only an indicator and an integer seed. It builds the entire pool before the audit loads a formula. No ranking, stopping rule or reduction is applied.

The default seed, 1729, produces **468 pairs and 216 triads**. A pair compares two filter selections or two physical ledgers. A triad compares two disjoint selections and their union. We reuse the same physical ledger across several selections, so these cases are related probes. They are not independent draws from a production workload.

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

All ten deliberately faulty measures violated a law at least once. The controls also returned correct results on 304 cases. No control failed at runtime. Across 1,584 reference observations, including 156 blanks, Tabular and Python agreed exactly. The audit allows an absolute tolerance of 1e-8 for 04, 06 and 08. These results establish coverage on the recorded inputs only.

### What varies

- **F1 and F2** extend a selection by one idle entity or date. We check all facts, inactive keys and reporting tables. A returning-buyer window keeps its first day. An open-order window keeps its cutoff. Indicator 10 requires two status rows per store, so no store can be entirely idle.
- **F3** splits stores or accounts. We vary customer overlap and transaction signs. For a daily mean, the two parts must trade on disjoint days. Signed peak comparisons require identical trading-day support.
- **F4** splits the selected dates. The two halves of a period cannot be added to recover the closing stock in 01 or 09. In 07, the guard checks company-wide history, including unselected stores and gap days, to rule out a buyer changing cohort at the split.
- **F5** compares boundary selections under an idle extension or irrelevant row insertion. These include booked zeros, reversals, no activity, invalid statuses, zero denominators and orders already delivered. A pair of identical wrong blanks can pass an invariance law.
- **F6** exercises competing dates, cutoff changes, superseded snapshots, revisits, split lines and irrelevant facts. For 08, a sale outside the current dates can still affect a mapped prior day. The guard excludes both windows.

The [core](../../src/scenario_core.py) and [advanced](../../src/scenario_advanced.py) builders use three ledgers per indicator. The seed varies window width or spacing, history, row multiplicity, overlap and amounts. Every probe passes schema and law checks before inclusion. One digest ignores labels, row order, ordering of selected members and exchange of partition sides. A second also abstracts stores and buyers by role, dates by position and amounts by sign. Both physical states are part of the input. The generator rejects duplicates within an indicator. These checks distinguish ledger structure without claiming that every probe exposes a different error.

### A missed draft on returning buyers

The frozen Qwen2.5-Coder-7B draft passed all nine original pairs. Here it fails on **24 of 72** cases. Three entity partitions produce a direct violation. For example, on June 27, 2031, stores A, C and their union yield `1, BLANK, 1`. The count contract requires a number even for a store without a sale.

The other 21 failures need a reference. On June 27 a new buyer visits A, then visits C on June 29. With only C selected over both dates, the draft uses the first visible transaction as its history boundary and counts that buyer as returning. Both the original selection and an idle-date extension return 1 instead of 0.

The daily-sum **control** has a different failure. One returning buyer visits A on both days. Its two daily counts and combined count are `1, 1, 2`. This satisfies the subadditivity bound even though the correct combined count is 1. A separate revisit probe catches it without a reference when adding another purchase by the same buyer changes the count from 2 to 3.

### Reproduce the capture

The [audit](../../src/pool_study.py) regenerates each case, reconstructs the native request, verifies the selected members and visible row IDs, and recomputes both verdicts. One private Power BI Desktop Tabular 17.0.83.18 process evaluated the 20 references and controls plus the original Qwen draft in 21 catalogs. It ran 1,716 native requests in 183.46 seconds. Requests sharing one physical state are grouped to avoid repeated imports.

For a new local run on Windows with Power BI Desktop, choose an unused archive path.

```console
python lab.py probe pool --capture runs/pool-1729.zip --seed 1729
python lab.py probe pool --archive runs/pool-1729.zip
```

The earlier calibration and nine-pair search below retain their original fixtures and replay commands.

## Axiom calibration across ten indicators

Run `python lab.py probe axioms` to replay the [native audit](axioms.zip) offline. This audit holds the search strategy fixed. It checks each declared law once on an example based on the original screening ledger and once on a separate hand-built small ledger. It uses no held-out outcomes to choose examples. A test unit is one law on one ledger, even when two laws share the same three observations.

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

Bold marks the law that caught each deliberately faulty control on both ledgers. No control triggered a runtime error or passed the differential check. These are targeted calibration examples. Zero false alarms on the 60 reference checks does not prove soundness on arbitrary data or estimate recall on model drafts.

### What each law requires

The [contract layer](../../src/context_axioms.py) checks applicability before dispatch. A pair compares two observations. A partition compares A, B and their union. The two parts must be disjoint on one axis and identical on the other. All three selections must be nonempty. A missing required precondition rejects the case.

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

**Why the stronger check matters.** On 08 the control returns 50% and 4.35% for the two parts. Its combined 27.17% lies between them. The prior amounts are 30 and 23. Weighting the two results by those amounts gives 30.19%, exposing the error without consulting an answer.

### Two independent decisions

1. The candidate-only check receives a law, input weights when needed, candidate scalars and cell-error flags. It produces `metamorphic_violation`, `runtime_error` or `self_consistent`. The absolute tolerance is 1e−8 for means and ratios. Other comparisons are exact. BLANK and zero remain distinct.
2. Calibration verifies the native `StudyReference` against the Python business rule at each coordinate. A disagreement or a law failure on the reference aborts verification. A self-consistent result becomes `oracle_only_discrepancy` if any coordinate differs, otherwise `consistent_and_exact`. Errors and direct violations retain their original labels.

The [native adapter](../../src/context_native.py) preserves active and inactive date roles. For 08 it loads the explicit prior-date mapping and unique store-day reports. Unmapped days and incomplete pairs drop out. For 10 it requires exactly one status for each store in each fixed window and restricts selections to Current dates. Physical row changes use two real table imports in the same catalog so a measure that clears filters still sees the correct ledger. Pure filter pairs and triads use one batch each.

Power BI Desktop Tabular 17.0.83.18 ran 172 distinct requests in 184 batches across 32 catalogs in one process (80.08 seconds). The [fixture builder](../../src/axiom_cases.py) and [audit](../../src/axiom_study.py) reconstruct all checks from the archived receipts. All 30 screening checks on controls were also run with no reference installed. Their candidate values and first-layer decisions matched calibration.

A separate GPT-4.1 draft on 07 aborted the combined query despite `IFERROR`. Both modes confirmed a text-to-Boolean conversion failure on A, B and the union. Each isolated candidate failed while its candidate-free twin succeeded. Unknown batch failures and infrastructure errors abort the audit. This regression is outside both control columns.

### Native commands

On Windows with Power BI Desktop, use `python lab.py probe axioms --task 08 --formula growth.dax` for a candidate-only check of a UTF-8 measure expression. All ten indicators are supported. The output makes no claim about exactness. Rebuild the calibration with `python lab.py probe axioms --capture runs/new-axioms.zip` and replay it with `python lab.py probe axioms --archive runs/new-axioms.zip`. Only a fresh output path is accepted.

## Historical nine-pair pilot

Run `python lab.py probe replay --archive studies/context-search/pilot.zip --html runs/pilot.html` to inspect the pilot. Its counts and schedule are separate from the four-policy comparison above.

Customer J bought from Cedar twice. Only the second purchase falls in the reporting period. With Cedar selected, GPT-4.1 mini counts one returning buyer. Add Juniper to the store filter and the count drops to zero. The same transaction is visible in both selections. The formula uses `SELECTEDVALUE(E[Entity])` to select one store even at the grand total.

This follow-up uses lines 2 and 10 from the [published example](../minimization/README.md). The earlier study required two stores with current transactions. The paired check requires one added filter member and an unchanged business answer. Both minimality claims depend on their own rules.

The [generator](../../src/context_scenarios.py) starts with three rules per task and makes three variants of each with seed 1729. It varies dates, customers, fact values and the location of purchase history. These are structured tests designed after inspecting the older study. They are exploratory. They do not estimate how often errors occur in production.

| Task | Changes that should preserve the answer |
|---|---|
| 07 · Returning buyers | Include a store with no current purchases, another purchase by a returning buyer already counted, or a first-time buyer. |
| 03 · Distinct paying customers | Include only unpaid transactions in an empty selection, an already counted buyer, or a payment without a customer ID. |
| 01 · Closing balance | Select a later day without a report, add an account with a later zero balance, or include an earlier superseded snapshot. |

Each pair uses identical tables. One filter gains one member. A single Tabular batch reads both grand totals, their scope, selected members and visible row IDs. The Python business rule and the native DAX reference must agree on both answers. A difference in the candidate's numeric outputs, including a change to or from BLANK, violates the rule. Two identical wrong outputs are tracked separately. A failed evaluation cannot serve as a counterexample.

### What the pilot found

All 11 executable first drafts for these three tasks in the [frozen comparison](../cross-model/README.md) received nine checks each. No new model responses were collected. New ledgers were generated independently of the historical two-row follow-up.

| Original draft | Changed answer | Same wrong answer | First reduced example |
|---|---:|---:|---|
| 07 · GPT-4.1 mini | 7/9 | 0/9 | Two sales. Add an idle store. 1 → 0. |
| 03 · GPT-4.1 | 3/9 | 0/9 | One void sale. 0 → BLANK. |
| 03 · Qwen2.5-Coder-7B | 0/9 | 3/9 | BLANK on both sides when the answer is 0. |
| Other eight drafts | 0/72 | 0/72 | No discrepancy in this set. |

The paired check alone flags two drafts. The reference catches a third. The Qwen returning-buyer draft has known errors in the older study and passes every pair here. Passing nine pairs does not certify a formula.

Three deliberately faulty controls each produced a violation. Three reference measures passed all 27 checks. A separate older Qwen A balance formula violated six of nine pairs. We mapped `Balances[Amount]` to `Snapshots[Balance]` and `RELATEDTABLE(Balances)` to `RELATEDTABLE(Snapshots)`. Its first reduced example goes from 95 to BLANK when a later date with no snapshot is selected. This adaptation is outside the eleven originals.

### Current static priors

```console
python lab.py probe priors
python lab.py probe priors --all-drafts
```

The first command shows the three-indicator suite, with controls, references and the mapped formula reported separately. The second uses all 35 executable first drafts from the original ten indicators. Neither command runs DAX or calls a model. The eleven originals in the first set are included in the 35.

The [analyzer](../../src/context_risk.py) takes `prioritize(schema_contract, expression, families=None)`. The contract contains a `schema` mapping table names to typed columns, a `measure_table`, the external `axes` as table-column pairs, and `relationships`. Each relationship gives its foreign and primary endpoints, active state and cross-filter direction. The caller projects this information before scoring. Only the [catalog adapter](../../src/context_search.py) knows which business probes are available.

Counts in each column follow **score 0 / 1 / 2 / 3**. A zero means no matching signal. One marks a weak or guarded pattern, two a direct structural signal, and three a high-priority check. Each family takes its strongest signal. A probe takes the maximum of its linked families and keeps the catalog order on ties.

| Family | Example signal | 11 drafts | 35 drafts |
|---|---|---:|---:|
| `idle_dimension_extension` | Reading one selected member or anchoring on the calendar | 6 / 3 / 0 / 2 | 10 / 16 / 0 / 9 |
| `cross_entity_consolidation` | Iterating entity members or anchoring on a fact date | 3 / 2 / 2 / 4 | 19 / 6 / 4 / 6 |
| `cross_date_consolidation` | Iterating selected dates or replacing a date filter | 3 / 2 / 6 / 0 | 8 / 6 / 13 / 8 |
| `empty_or_filtered_out_scope` | Testing a local minimum for BLANK before counting another set | 0 / 3 / 6 / 2 | 0 / 7 / 26 / 2 |
| `out_of_window_or_inactive_relation` | Multiple fact dates, competing keys, or a filter path override | 3 / 3 / 5 / 0 | 6 / 3 / 22 / 4 |
| `superseded_or_duplicate_grain` | Iterating physical facts or aggregating duplicate keys | 3 / 2 / 6 / 0 | 4 / 11 / 18 / 2 |

Scores describe where to look. A correct calculation can receive a high score, for example when it explicitly overrides a filter path. The analyzer follows grouped calls and lexical variable assignments. It does not resolve arbitrary virtual columns or prove correctness. The rules were designed with knowledge of these studies, so these counts alone cannot establish transfer to unseen workloads.

### Historical comparison of search orders

The original capture used task-specific hints. The following comparison belongs to that archived order. Each ordering visits a variant of every rule before the next variant. The fixed baseline follows the table above. Both orderings use the same nine observed pairs per draft.

| Pairs per draft | Drafts flagged by priority | By fixed order | Uniform random order, expected |
|---:|---:|---:|---:|
| 1 | 2 | 2 | 1.11 |
| 3 | 2 | 2 | 1.76 |
| 6 | 2 | 2 | 1.99 |
| 9 | 2 | 2 | 2.00 |

The original order already finds both violations on the first check for the affected formulas. We found **no gain over fixed order**. For a draft with h violating pairs and a budget of k, the uniform expectation is 1 − C(9 − h, k) / C(9, k), summed over the eleven drafts. This comparison counts changes in output only.

### How small is each example?

The [reducer](../../src/context_search.py) takes the first violation per formula. It can remove a fact, a selected entity or a selected date. A shared member is removed on both sides. Physical dimension tables stay intact. The resulting pair must retain the rule, which side is correct, the sign or BLANK status of each value, and the direction of the discrepancy.

Six reductions passed all 32 final single-deletion checks. In this capture every final deletion broke a rule prerequisite. Those checks required no further native query. This is 1-minimality under the stated edits. Other edit operations or another search order may yield smaller examples.

The [pilot archive](pilot.zip) contains the original study JSON and its digest. One Power BI Desktop Tabular 17.0.83.18 process ran 162 search batches, 30 additional reduction batches and the separate historical pair in 112.62 seconds. The bundled ZIP digest is pinned in [probe.py](../../src/probe.py). Format 1 replay checks the stored order for valid scores, coverage and tie handling. It uses that historical schedule to reconstruct requests, check the native observations against Python and repeat every reduction and certificate check. New pilot captures use format 2, which recomputes the static ranking at replay.

### Reproduce a pilot search locally

Live capture requires Windows x64, Windows PowerShell and Power BI Desktop. Use a UTF-8 file with just the expression. For example, save the following as `balance.dax` to test a measure that assumes the last selected day always has a snapshot.

```dax
VAR LastDay = MAX('D'[Date])
RETURN CALCULATE(SUM('Snapshots'[Balance]), 'D'[Date] = LastDay)
```

```console
python lab.py probe capture --task 01 --formula balance.dax --seed 5983 --budget 3 --out runs/balance.zip
python lab.py probe replay --archive runs/balance.zip --html runs/balance.html
```

A custom search stops at its first violation or after the requested 1–9 pairs. Reduction uses a separate query count. Choose task 01, 03 or 07 to match the corresponding [table schemas](../cross-model/). Each capture stores the expression and native outputs locally. To recapture the full study, run `python lab.py probe capture --out runs/new-study.zip`. The bundled evidence stays in place.
