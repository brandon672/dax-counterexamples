# What does a relation catch after a single value has been checked?

**Exploratory, post-hoc analysis of the v3.1.0 recordings.** We knew the original outcomes and the proposed simple baseline before this audit. The analysis reuses the ordinary pool and every recorded visit order. It adds no formulas, model calls or engine runs.

Two examples separate the questions. A paying-customer count returns BLANK twice when an idle date is added. These answers agree, yet the question requires a number even when no customer qualifies. For returning buyers, another draft gives one buyer before an idle store is selected and zero afterwards. Both numbers are plausible in isolation. The second answer becomes suspect only when we see that selecting the store left the purchases unchanged.

Of eleven drafts with held-out errors, single-cell checks found ten and relations found eight. Each missed something the other caught. Their union flagged every draft, **including the three that previously required a separate bounded search under the original relations**. At the level of individual probes, the union still missed 190 of 528 discrepancies.

## Design and separation of evidence

The [original study](../context-search/README.md) evaluated 35 executable drafts from six generation settings. A digest join to the [six-setting archive](../cross-model/six-settings.zip) separates the 11 drafts with held-out errors from the 24 that passed the original 27 cells. All eleven errors came from just six indicators. We keep the ten deliberately faulty controls and ten official reference measures separate. The other 25 generation slots provide no executable draft for this comparison.

The [replay](reassess.py) verifies the archive and member digests, reconstructs each request from the pool at seed 1729 and matches its receipt by input hash. It also checks the original pool and observation digests. In total, 684 distinct pairs or triads yield 3,768 formula–probe evaluations, 4,512 requests and 8,724 scalar observations. The original reference audit checks native and Python agreement. Only the resulting candidate scalar, its error flag, one selection and that side's physical input tables enter the [single-cell checker](../../src/pointwise.py). Schema field bindings come from the contract. A physical mutation can give the right side its own ledger.

| Test | Decision on a completed probe |
| --- | --- |
| A · Pointwise | At least one side violates a declared single-cell rule. |
| B · Relational | The original pair or triad violates its business relation. |
| C · Union | A or B fires, including cases where only one fires. |
| D · Differential | Any candidate value differs from the calibrated reference at the original tolerance, including a BLANK mismatch. |

A and B can be evaluated without knowing the correct result. We finish the pointwise checks before computing differential labels or looking up historical correctness for reporting. D compares each side independently and includes discrepancies on probes that also failed B. The archive calls this first-hit endpoint `combined`. D is an empirical ceiling on these observations because all A and B hits also differ from the reference. The native cost column charges the recorded candidate prefix in every comparison, assuming reference answers for D are already available. No runtime errors occurred. An execution failure would consume its full cost without earning a semantic hit.

### Contracts drawn from the original questions

The [core](../cross-model/core_tasks.py) and [advanced](../cross-model/advanced_tasks.py) specifications determine the following bindings. We compare two profiles. The restricted profile applies two nullability rules to six indicators (02, 03, 04, 05, 07, 09). The full profile A covers all ten indicators and includes the count and eligibility checks.

| Tasks | Single-cell checks and evidence required |
| --- | --- |
| 02 | A receipt amount must be numeric, including zero for an empty population. Signed receipts are legal. The active order-date filter cannot establish the absence of receipts. |
| 03, 07, 09 | Counts must be numeric. A also checks that present counts are nonnegative integers. A prior purchase can qualify a buyer, and an order opened before the selection can still be open at its end. |
| 04, 05 | If no sale belongs to a selected entity on a selected date, the daily mean and peak must be BLANK. Zero and negative lines still count as trades. |
| 01, 06 | No selected account-day snapshot implies BLANK for closing balance. No selected sale implies BLANK for margin. A nonempty selection can still have a zero denominator. |
| 08 | BLANK is mandatory if no selected store-day maps to a prior day with both reports complete for that same store. An empty current sales table alone proves nothing about reporting. |
| 10 | BLANK is mandatory if no selected store was open throughout both fixed windows. A qualified store with no sales can legitimately report zero. |

`required_numeric` rejects an unexpected BLANK. It does not force zero simply because the active relationship exposes no rows. `blank_on_empty` is one-way. When support exists, this rule abstains, leaving the value unconstrained. In particular, it never computes a denominator, growth rate, receipt amount or the set of returning customers. The full profile checks at least one predicate on 1,452 of the 1,740 scalar observations for erroneous drafts. The remaining 288 yield no pointwise evidence. The checker also supports an explicitly declared inclusive `numeric_range`. None of these questions specifies a finite interval, so no interval is applied, even to ratios.

## Detection sets

An intersection at the formula level means both tests flagged a draft somewhere in the pool. Their first hits can occur on different probes. A miss counts a known faulty formula for which neither test raised an alarm. For the two negative panels we report alarms rather than misses.

| Scope and panel | n | A | B | Both | A alone | B alone | C | D | Missed by C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Six tasks, two nullability rules, wrong drafts | 11 | 10 | 8 | 7 | 3 | 1 | 11 | 11 | 0 |
| Six tasks, faulty controls | 6 | 0 | 6 | 0 | 0 | 6 | 6 | 6 | 0 |
| Six tasks, previously exact drafts | 14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | n/a |
| Six tasks, references | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | n/a |
| Full contracts, wrong drafts | 11 | 10 | 8 | 7 | 3 | 1 | 11 | 11 | 0 |
| Full contracts, faulty controls | 10 | 1 | 10 | 1 | 0 | 9 | 10 | 10 | 0 |
| Full contracts, previously exact drafts | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | n/a |
| Full contracts, references | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | n/a |

The six-task profile reproduces the suggested counts. Adding the integer check catches no additional draft. Among controls the expanded profile detects only the control for task 10 (comparable stores), on six probes, since the formula returns a number without an eligible store. The six restricted controls exclude that indicator. The absence of alarms on previously exact drafts is conditional on the selected contracts and ledgers. References also helped calibrate the original relations, so they serve as a consistency check.

| A and B on the 11 faulty drafts | Members |
| --- | --- |
| Both | 02 mini, 02 Qwen, 05 GPT-4.1, 07 Qwen, 09 GPT-4.1, 09 mini, 09 Qwen |
| A alone, missed by B | 03 GPT-4.1, 03 Qwen, 04 mini |
| B alone, missed by A | 07 mini |
| Neither | None |

Here mini denotes GPT-4.1 mini and Qwen denotes Qwen2.5-Coder-7B. Across the wrong drafts, mandatory numbers were missing on 529 scalar observations. Another 48 values were present on empty trading selections. These counts include multiple observations of the same fault.

| Probe-level counts | Total | A only | Both | B only | C | D | D beyond C | C beyond D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wrong drafts | 756 | 220 | 75 | 43 | 338 | 528 | 190 | 0 |
| Faulty controls | 684 | 6 | 0 | 123 | 129 | 380 | 251 | 0 |
| Previously exact drafts | 1,644 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| References | 684 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Task 05 illustrates the difference between these tables. Each test flags the GPT-4.1 draft twelve times, yet the two sets of twelve probes are disjoint. Finding a faulty draft once tells us little about how many of its bad contexts we can explain.

## Fixed-order budget comparison

The 4,400 archived orders cover 55 formulas, four policies and 20 paired scheduling seeds. Each order must be a complete permutation, and every historical B and D first hit, execution error and total cost must match in both units. The replay reads the orders directly. No policy receives a new reward, sees a new label or chooses a new probe.

Each entry through All is the mean number of distinct erroneous drafts detected per seed at that per-formula budget. All exhausts the pool. A pair or triad costs one logical probe. A physical edit costs two native requests, otherwise one. Even if the first side would have failed A, every test pays for the whole probe. A two-request probe cannot be skipped to fit a cheaper one. This convention compares verdicts on equal observations and leaves the cost of a dedicated single-cell query plan unmeasured.

Mean and median queries to first counterexample (QFC) include only reachable draft–seed pairs. For a first hit at cost q in a traversal of cost N, the normalized area is (N − q + 1) / N over integer budgets. Area averages over reachable pairs. Full area also includes each unreachable pair with area zero. A reaches ten drafts, B eight and C and D eleven, so the conditional means answer different questions across tests. All four policies share the same reachable set within each test.

### Logical probes

| Test | Order | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean | Median | Area | Full area |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | random | 4.80 | 6.60 | 7.30 | 8.25 | 9.05 | 9.85 | 10.00 | 10.00 | 3.08 | 2.00 | 0.9710 | 0.8827 |
| A | round_robin | 3.60 | 5.60 | 6.30 | 8.35 | 9.35 | 10.00 | 10.00 | 10.00 | 3.28 | 2.00 | 0.9680 | 0.8800 |
| A | static_ast | 3.90 | 5.65 | 7.25 | 8.05 | 8.85 | 9.60 | 10.00 | 10.00 | 3.46 | 2.00 | 0.9653 | 0.8776 |
| A | adaptive | 3.90 | 5.15 | 5.65 | 7.10 | 7.60 | 7.90 | 9.50 | 10.00 | 6.39 | 2.00 | 0.9248 | 0.8407 |
| B | random | 2.10 | 3.85 | 5.15 | 6.30 | 6.95 | 7.35 | 7.55 | 8.00 | 5.17 | 3.00 | 0.9407 | 0.6842 |
| B | round_robin | 2.75 | 3.70 | 4.65 | 6.45 | 7.15 | 7.35 | 7.65 | 8.00 | 4.91 | 3.00 | 0.9439 | 0.6865 |
| B | static_ast | 1.25 | 2.45 | 3.35 | 3.75 | 3.95 | 4.00 | 6.90 | 8.00 | 10.04 | 11.00 | 0.8600 | 0.6255 |
| B | adaptive | 1.25 | 3.45 | 4.95 | 6.40 | 7.30 | 8.00 | 8.00 | 8.00 | 3.59 | 3.00 | 0.9601 | 0.6982 |
| C | random | 5.40 | 7.45 | 8.40 | 9.55 | 10.10 | 10.80 | 11.00 | 11.00 | 2.85 | 2.00 | 0.9742 | 0.9742 |
| C | round_robin | 4.80 | 6.95 | 7.75 | 9.90 | 10.60 | 11.00 | 11.00 | 11.00 | 2.72 | 2.00 | 0.9759 | 0.9759 |
| C | static_ast | 4.75 | 7.15 | 8.90 | 9.65 | 10.25 | 10.80 | 11.00 | 11.00 | 2.76 | 2.00 | 0.9751 | 0.9751 |
| C | adaptive | 4.75 | 7.15 | 7.95 | 8.90 | 9.15 | 9.40 | 10.55 | 11.00 | 5.00 | 2.00 | 0.9441 | 0.9441 |
| D | random | 8.00 | 9.10 | 9.65 | 10.25 | 10.55 | 10.85 | 11.00 | 11.00 | 1.98 | 1.00 | 0.9864 | 0.9864 |
| D | round_robin | 7.45 | 8.60 | 9.40 | 10.65 | 10.85 | 11.00 | 11.00 | 11.00 | 1.88 | 1.00 | 0.9878 | 0.9878 |
| D | static_ast | 7.75 | 9.80 | 10.70 | 11.00 | 11.00 | 11.00 | 11.00 | 11.00 | 1.44 | 1.00 | 0.9938 | 0.9938 |
| D | adaptive | 7.75 | 8.85 | 9.15 | 9.75 | 9.75 | 9.75 | 10.60 | 11.00 | 3.80 | 1.00 | 0.9609 | 0.9609 |

### Cold native requests

| Test | Order | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean | Median | Area | Full area |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | random | 3.55 | 6.60 | 6.95 | 7.90 | 8.70 | 9.45 | 10.00 | 10.00 | 3.66 | 2.00 | 0.9689 | 0.8808 |
| A | round_robin | 2.40 | 4.95 | 5.85 | 7.05 | 8.90 | 9.65 | 10.00 | 10.00 | 3.94 | 3.00 | 0.9654 | 0.8776 |
| A | static_ast | 2.75 | 5.30 | 6.55 | 7.95 | 8.80 | 9.50 | 9.85 | 10.00 | 3.96 | 2.00 | 0.9649 | 0.8772 |
| A | adaptive | 2.75 | 4.20 | 5.15 | 6.70 | 7.35 | 7.80 | 9.50 | 10.00 | 7.97 | 3.00 | 0.9197 | 0.8361 |
| B | random | 2.00 | 3.25 | 4.35 | 5.70 | 6.70 | 7.15 | 7.45 | 8.00 | 6.12 | 3.00 | 0.9385 | 0.6825 |
| B | round_robin | 2.40 | 3.05 | 3.90 | 5.65 | 7.00 | 7.20 | 7.55 | 8.00 | 5.92 | 4.00 | 0.9406 | 0.6841 |
| B | static_ast | 1.25 | 2.00 | 2.85 | 3.70 | 3.95 | 4.00 | 6.55 | 8.00 | 10.88 | 11.00 | 0.8771 | 0.6379 |
| B | adaptive | 1.25 | 2.65 | 3.60 | 6.05 | 6.95 | 7.40 | 8.00 | 8.00 | 4.60 | 4.00 | 0.9553 | 0.6948 |
| C | random | 4.05 | 7.25 | 7.85 | 9.15 | 9.95 | 10.40 | 11.00 | 11.00 | 3.39 | 2.00 | 0.9721 | 0.9721 |
| C | round_robin | 3.25 | 6.05 | 7.20 | 8.70 | 10.35 | 10.80 | 11.00 | 11.00 | 3.34 | 2.00 | 0.9725 | 0.9725 |
| C | static_ast | 3.60 | 6.50 | 8.20 | 9.50 | 10.25 | 10.80 | 11.00 | 11.00 | 3.05 | 2.00 | 0.9758 | 0.9758 |
| C | adaptive | 3.60 | 5.55 | 7.25 | 8.70 | 9.05 | 9.30 | 10.55 | 11.00 | 6.32 | 2.00 | 0.9391 | 0.9391 |
| D | random | 6.45 | 9.00 | 9.30 | 10.00 | 10.50 | 10.65 | 11.00 | 11.00 | 2.35 | 1.00 | 0.9845 | 0.9845 |
| D | round_robin | 5.15 | 8.20 | 8.80 | 9.85 | 10.75 | 10.95 | 11.00 | 11.00 | 2.36 | 2.00 | 0.9843 | 0.9843 |
| D | static_ast | 6.10 | 9.50 | 10.15 | 10.90 | 11.00 | 11.00 | 11.00 | 11.00 | 1.71 | 1.00 | 0.9918 | 0.9918 |
| D | adaptive | 6.10 | 8.10 | 8.85 | 9.65 | 9.75 | 9.75 | 10.60 | 11.00 | 4.86 | 1.00 | 0.9565 | 0.9565 |

Under C, round robin reaches all eleven drafts by twelve probes in every seed. At five probes it finds 9.90 drafts on average, compared with 8.90 for Adaptive. Counting native requests changes the mean QFC leader to Static AST. Random leads the first probe under C, and at five native requests Static leads. These comparisons describe costs on the fixed pool. They provide no timing estimate for a different engine or a policy that learns from pointwise feedback.

## Sensitivity to the composition of the panel

For B, Adaptive saves 210 logical probes relative to round robin across 160 reachable draft–seed pairs. On Qwen 07 alone it saves 290 (20.10 versus 5.60 probes on average). Over the remaining seven reachable drafts it spends 80 more. Removing that draft reverses the ranking, even though deleting any of the other ten drafts leaves Adaptive ahead. After omitting Qwen 07, both policies reach all seven remaining B-detectable drafts by twelve probes in every seed.

| Omission | B reachable / remaining | B round robin | B Adaptive | C round robin | C Adaptive |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | 8/11 | 4.91 | 3.59 | 2.72 | 5.00 |
| Qwen 07 draft | 7/10 | 2.74 | 3.31 | 2.59 | 5.09 |
| All of task 07 | 6/9 | 2.69 | 3.59 | 2.54 | 5.48 |
| Qwen family | 5/7 | 2.89 | 3.56 | 2.94 | 5.20 |
| GPT-4.1 family | 3/4 | 8.27 | 3.65 | 2.34 | 4.65 |

Means are in logical probes. The Qwen 07 reversal also holds for native requests under B, from 5.92 versus 4.60 to 3.40 versus 4.32. Under C the ordering of the two policies already favors round robin and stays that way across every single-draft, task and family omission. The lead over Static is less stable. Across the eleven single-draft omissions, round robin has the lowest C mean in five, Static in four and Random in two.

Why does Adaptive fall behind under C? On the eight drafts B already reaches, C costs Adaptive 1.925 probes on average and round robin 2.1125. The three newly reachable drafts cost them 13.20 and 4.35 respectively. Two are paying-customer counts that return BLANK on both sides. The original policy can reward a consistent pair of BLANKs and continue to explore. Its order was never optimized for identifying an illegal value in a single cell.

The deletion analysis exhausts eleven erroneous drafts, ten indicators and three model families with executable drafts. GPT-4.1 includes mini, GPT-5.5 includes both reasoning settings, and Qwen2.5-Coder contributes the 7B setting. The export also separates all five executable settings. Phi had no executable draft. Removing GPT-5.5 or a task with no erroneous draft leaves the positive panel unchanged. The twenty seeds vary order on one set of ledgers. Neither the seeds nor the overlapping omissions constitute independent samples of tasks.

## Interpretation

The clearest remaining example for relational testing is the disappearing buyer. The GPT-4.1 mini draft on task 07 respects the single-cell rules on every probe, yet violates a relation on fifteen. The controls show that deliberately planted faults can be far more favorable to relational detection than the observed model mistakes. Pooling the two populations would obscure this difference.

Finite enumeration still supplies small witnesses and certificates within its declared domain. Once we accept the additional contracts, the ordinary pool already exposes every known faulty draft. The previous three recoveries therefore quantify a gain under B alone. They cannot establish that exhaustive search is necessary to detect these drafts. Similarly, a row-deletion certificate establishes local minimality under a chosen predicate. This audit neither reduces the new pointwise hits nor evaluates their usefulness for repair.

A prospective comparison would freeze eligibility rules, budgets and a new set of independently specified indicators before observing failures. The most informative outcome would be the number of independently confirmed defects revealed by a relation after all applicable single-cell checks pass, alongside false alarms and abstentions. This post-hoc result cannot estimate that quantity for unseen models.

## Offline reproduction

The [input coverage study](conditions/README.md) uses a separate synthetic development panel to test whether generated rows reach formula filters. Its recordings are excluded from the fixed-order analysis above.

The [matrix study](matrix/README.md) holds visible keys and effective members fixed while changing the grouping in a native query. Its [one-sale example](matrix/scope-double.html) shows why a store filter and a store row can give different answers even when both select exactly one store.

The [model fidelity study](fidelity/README.md) follows a target through its supporting measures and filter paths. It separates what the importer can read from what Tabular can execute, then checks matched cells on a complete development model and its smaller projections.

From the repository root with Python 3.11 or later, run

```sh
python -B studies/context-generalization/reassess.py --check
python -B -m unittest tests.test_generalization
```

The first command rebuilds the results in memory, checks all four CSV files byte for byte and verifies the two budget tables above. `--write` refreshes only those four CSVs. All outputs in this directory are exploratory and post-hoc.

| Artifact | Contents |
| --- | --- |
| [Inventory](posthoc-inventory.csv) | One row per formula. The four rule columns count failing scalar observations. `checked` counts cells with an applicable check. `six` counts probes flagged by the restricted profile, with empty fields outside its scope. A–D, both and unique counts are probes. |
| [Curves](posthoc-curves.csv) | All four panels, tests, policies and cost units. Each budget includes the seed mean and inclusive interpolated 10th and 90th percentiles. Blank conditional summaries indicate no reachable hit. |
| [Sensitivity](posthoc-sensitivity.csv) | Panel size, reachability, mean QFC, mean detections at budget 12 and full area for each omission, including an unmodified baseline. |
| [Contributions](posthoc-contributions.csv) | Per-draft means. Each `vs_*` term is (baseline mean − Adaptive mean) divided by the reachable draft count. Positive terms favor Adaptive. They sum to its mean advantage over that baseline. Unreachable drafts have blank entries. |

[Original archive](../context-search/evidence.zip) SHA-256 `646de4d4aef07239194df671a85639fb7e45286e1df1022c08ca02b72a6b360b`

Archived trajectories SHA-256 `b8a593ffc2df044944eca540f2e7f22ed2a01fa8a5a5054b022d81474f89fce7`
