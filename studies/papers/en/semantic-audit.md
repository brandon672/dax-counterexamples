# When a DAX Total Looks Plausible

Hongyu Wang (brandon672)

**Technical report / Semantic checks, matrix queries and the limits of model reconstruction**

### Abstract

An analyst reviewing a buyer count can often say which filters should leave it unchanged long before anyone can supply the correct count. That observation motivates testing across contexts. It also raises a simpler question. How often could the analyst have rejected a single value without comparing contexts at all?

We replay archived model drafts under a stronger scalar baseline, then study the effect of changing the generated rows and the query shape in separate, purpose-built experiments. A prospective intake study tests whether the same procedure can be applied to public model metadata.

Scalar checks flagged 10 of 11 faulty drafts. Relations added 1, yet the union missed 190 of 528 discrepant probes. Matrix queries exposed 7 additional planted faults in a separate development panel. Of 493 definitions in the registered external queue, 0 met the reconstruction requirements.

The evidence supports combining partial checks and reducing concrete matrix disagreements on controlled inputs. The external study establishes a limit on model reconstruction and leaves the primary detection hypothesis open.

## 1. The unit of review

Cedar sold to a customer who had bought before the reporting window. Juniper sold to a new customer. A draft measure reported the right count for each store and for every displayed day, yet its grand total lost Cedar's returning buyer. The expression relied on `SELECTEDVALUE` to identify a store. Once the matrix removed the store grouping, that name became BLANK.

A fixed set of expected cells is valuable when those answers are known. Its selection also determines which mistakes are visible. In an earlier equal-budget comparison, replacing some details with totals exposed the lost buyer but skipped a detail on which another draft failed.

| Generation | Slots | Executable | Exact | Faulty | Detail escapes | Mixed escapes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Archived | 60 | 35 | 24 | 11 | 1 | 2 |

**Archived screening.** Escapes count faulty drafts accepted by each screen. Exact denotes agreement on the original cells. Only executable drafts enter the audit.

A reference implementation can settle a dispute over the total, provided it encodes the same business policy. In early report development that policy may be the only specification available. We ask how far an analyst can get with fragments of it, and what evidence is lost when the report itself cannot be rebuilt.

---

## 2. What the checks can establish

### Partial specifications

Let a context consist of a ledger, a selection and a grouping. A candidate produces a number, BLANK or a typed failure. A pointwise contract P inspects that outcome and the admissible inputs for one context. A count required to return a number fails P on BLANK. An empty trading window can instead require a daily mean to be BLANK. A real trade at zero still qualifies as a trade.

An absence claim needs a business justification. A sale ordered outside the selection can have a receipt inside it. Similarly, an earlier purchase may determine whether a current buyer qualifies. When the declared inputs cannot establish absence, the empty-set check abstains. The count checks also reject negative or fractional counts. Bounds require an explicit declaration.

A filter relation F compares a pair or partition. For a count of distinct buyers over disjoint stores, the union must lie between the larger count and the sum, provided the populations and blank policy permit the comparison. A grouping relation G instead holds the effective population fixed while changing the query. These rules are partial oracles in the sense of [1] and [2]. They require no complete reference measure.

### Questions and evidence

We ask what F adds to P in archived drafts, which failures require actual group rows in controlled tests, and which source models permit such tests. The first comparison is post hoc. We knew the prior errors before formulating P. The development panels deliberately exercise known mechanisms. Only the external study had a prospective eligibility rule and primary hypothesis.

In each development panel the unit of detection is a formula. A pair or triad triggers an alarm if it violates an applicable law. Input coverage instead counts contexts, so a store can contribute to both a partition and its union. We keep these denominators separate throughout.

| Archive | Indicators | Probes | Orders | Seeds | Tested inputs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Replay | 10 | 684 | 4400 | 20 | 1452 |

**Replay design.** Orders span the drafts, planted controls and official references. Tested inputs count individual faulty-draft observations on which P checked a predicate. Seeds vary the schedule within a formula.

| Development | Tabular | Formulas | Calls per arm per formula | Seed |
| --- | ---: | ---: | ---: | ---: |
| Conditioned rows | 17.0.83.18 | 20 | 12 | 1729 |
| Matrix views | 17.0.83.18 | 17 | 12 | Fixed |

**Native development design.** Each panel holds its visit order fixed. The arms alternate within a shared session, and all scheduled requests run even after an alarm.

For scoring the archive, D denotes any disagreement with the calibrated answer on any side of a probe. Reference values and historical labels enter the audit after the scalar checks. The complete archived execution also included reference evaluation, so this is a comparison of verdicts on common observations.

---

## 3. What remains after a scalar check?

### A post-hoc comparison of archived drafts

We matched the executable drafts to their original held-out classifications and reconstructed candidate observations by request digest. A formula counts once if a check fires anywhere in its ordinary pool. Both checks may flag the same formula on entirely different inputs.

| Panel | N | P | F | Both | P only | F only | Union | D |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Faulty drafts | 11 | 10 | 8 | 7 | 3 | 1 | 11 | 11 |
| Planted controls | 10 | 1 | 10 | 1 | 0 | 9 | 10 | 10 |
| Previously exact | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| References | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**Formula counts.** P tests individual results, F tests relationships across filters, and D uses the reference. The union combines P and F. The lower rows are alarm checks on negative controls.

The nullability rules alone reached the same faulty drafts as the full scalar profile. For a paid-customer count, adding an idle day could leave the answer BLANK on both sides. The relation held exactly. A contract promising a numeric count rejected either value without knowing the number of customers.

The sole relational addition was the GPT-4.1 mini returning-buyer draft. Selecting an idle store removed a buyer even though the purchases remained visible. Either count was admissible on its own. The contradiction arose because this measure promises that an idle store cannot change the population.

Planted controls give a different impression of the same techniques. They were designed to break aggregation rules, and most returned admissible scalars. Pooling them with generated drafts would give relational checks much more credit. Task mix and construction also differ, which prevents attributing this contrast to fault origin alone.

### Finding a formula and finding its bad contexts

| Unit | Total | Both | Union | D | D only | Union only |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Draft-probe pairs | 756 | 75 | 338 | 528 | 190 | 0 |

**Probe counts within faulty drafts.** Each pair or triad counts once. A disagreement on any side suffices for D. Both means P and F fired on that very probe.

The union found every faulty draft somewhere, yet many discrepant probes satisfied both partial specifications. A measure that consistently omits a qualifying population can preserve additivity and return an admissible number throughout. In a financial reconciliation with an independent reference, those disagreements remain worth pursuing.

Previously exact drafts produced no alarms here. Their label comes from a finite screen, and the reference measures helped calibrate the laws. Neither panel supplies an independent estimate of false alarms in deployment.

---

## 4. Order and input quality

### Sensitivity to the verdict

We rescored the recorded orders without changing the feedback that selected them. Each column gives mean cost to the first hit among reachable draft and seed pairs. A logical probe charges the complete pair or triad. A ledger edit can require a second native request.

| Order | F | F less Qwen | Union | Union requests |
| --- | ---: | ---: | ---: | ---: |
| Random | 5.17 | 3.06 | 2.85 | 3.39 |
| Round robin | 4.91 | 2.74 | 2.72 | 3.34 |
| Static AST | 10.04 | 10.93 | 2.76 | 3.05 |
| Adaptive | 3.59 | 3.31 | 5.00 | 6.32 |

**Archived schedule replay.** F less Qwen omits the returning-buyer draft from Qwen2.5-Coder-7B. The last column charges native requests. The other columns count logical probes.

Adaptive search reached a relational violation earliest on average. Removing the Qwen draft reverses its ordering against round robin, and adding P changes which mistakes are reachable at all. Under the union, round robin leads in logical probes and static ordering leads in requests. A policy trained on new feedback could behave differently. The replay estimates no such effect.

### Changing the generated ledger

A filter for paid transactions tells us little when the ledger contains only arbitrary status labels. In a separate development experiment we held the filters, request positions and verdict fixed. The conditioned generator tries legal values on either side of recognized boundaries, at equality and in combinations that satisfy or break individual clauses.

| Inputs | Calls | Matches | Bins | Constant | Faults | False alarms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 240 | 112/600 | 16/36 | 16 | 2/9 | 0/11 |
| Conditioned | 240 | 364/600 | 36/36 | 2 | 9/9 | 0/11 |

**Development inputs.** Matches count contexts with a visible row satisfying the entire extracted predicate. Bins count occupied boundary positions. Constant counts formulas with a single observed output.

| Variant | Matches A | Matches B | Alarms A | Alarms B |
| --- | ---: | ---: | ---: | ---: |
| High amount | 0 | 20 | 0 | 3 |
| Paid | 0 | 20 | 0 | 2 |
| Positive | 26 | 20 | 3 | 3 |
| Paid excluded by domain | 0 | 0 | 0 | 0 |

**Selected variants.** A uses the original inputs and B the conditioned inputs. Alarms count violating probes. The high amount, paid and positive rows refer to separate predicates.

Changing the values brought the high-amount and paid variants into play. The simpler positive predicate actually matched fewer contexts after conditioning, without losing a detection. When the domain excluded paid status, constant zero was legitimate. These results concern input exposure, which cannot establish that Tabular executed a particular branch.

---

## 5. Why a slicer cannot exercise a matrix row

We constructed a revenue measure that doubles sales when the store column participates in grouping. An analyst who tries every subset in a store slicer still never enters that branch. The following expression comes from the recorded development panel.

```dax
IF(ISINSCOPE(Store[StoreName]),
   SUM(Sales[Amount]) * 2,
   SUM(Sales[Amount]))
```

The filters arm adds idle members to scalar views. The mixed arm replaces those slots with paired matrix views after the same shared controls. It evaluates a grouped query using `SUMMARIZECOLUMNS` with outer filters and, where appropriate, `ROLLUPADDISSUBTOTAL` [3]. Selecting the comparison row after evaluation preserves the selected population seen by `ALLSELECTED`.

We pair a grouped cell with a scalar selection restricted to its effective members. G requires equal values only for a measure declared invariant to that change. The checker compares observed membership and fact identifiers before evaluating the equality.

| Views | Calls | Cells | Faults | False alarms | Opt-outs | Error cells |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Filters | 204 | 432 | 2/9 | 0/4 | 0 | 0 |
| With groups | 204 | 432 | 9/9 | 0/4 | 16 | 8 |

**Development comparison.** Faults and false alarms count formulas. Opt-outs count comparisons excluded by design. Error cells come from separate diagnostic formulas that throw or return an invalid type.

Both arms exposed a lost total and an iterator that repeated the full sum for each store. The additional mixed-arm hits included scope-sensitive multipliers, a BLANK at joint detail, a regional subtotal error and a denominator that retained the outer selection. Each query projects the value and a separate error indicator before combining rows, so a failure cannot pass as an ordinary BLANK.

### The smallest store example

| View | Store | Day | Sale ID | Single | In scope | Sales |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Slicer only | A | 2025-06-02 | 2 | True | False | 60 |
| Entity group | A | 2025-06-02 | 2 | True | True | 120 |

**Recorded after reduction.** Single reports `HASONEVALUE` on the store column. In scope reports `ISINSCOPE` on that column. The selected and effective populations match.

Grouping changes the result even when the visible sale, selected store and date remain fixed. The difference between a singleton and a grouping level is established DAX behavior [4]. The defect lies in using the latter to change a revenue amount that should depend only on the underlying sales.

For share of selected revenue, the denominator can legitimately depend on which stores were selected before grouping. We recorded such comparisons but withheld the equality verdict. Counting those opt-outs as successful tests would overstate the specificity of the method.

---

## 6. Reducing the report context

A debugging example needs enough structure to preserve the disputed calculation. Removing the final group from a matrix turns its row into a scalar query. Removing an idle store from a selection can return the measure to a single value. Both edits can leave the transaction rows untouched.

### A constrained failure predicate

We apply delta debugging [5] to fact rows, selected dimension members and grouping fields. Each candidate deletion must preserve the declared law, the mismatch direction or blank side, and the required active and rolled levels. The native receipts must still describe equal effective populations, including the visible facts by table. Empty comparisons and execution errors cannot replace a numerical disagreement.

The reducer tries subsets and complements, then checks every remaining single deletion. An edit that breaks a precondition is recorded separately from a legal rerun that loses the failure. A 1-minimal certificate concerns only these edits. A different deletion order might still produce a smaller example.

| Witness | Rows before | Rows after | Deletions | Proof calls |
| --- | ---: | ---: | ---: | ---: |
| scope double | 7 | 1 | 4 | 10 |
| day double | 7 | 1 | 4 | 9 |
| joint blank | 7 | 1 | 5 | 27 |
| entity subtotal | 7 | 1 | 4 | 10 |
| date subtotal | 7 | 1 | 4 | 9 |
| region subtotal | 7 | 1 | 5 | 12 |
| selected leak | 7 | 2 | 6 | 15 |
| All | 49 | 8 | 32 | 92 |

**Mixed-arm additions.** Counts include only failures unique to grouped probing. Deletions are final single-edit checks. Proof calls include the reduction search and witness rechecks. A structurally inadmissible edit needs no engine call.

### Reading a certificate

For the store multiplier, deleting the sale empties the comparison. Dropping the store or date empties a required selection, and dropping the group destroys the contrast in scope. The dimension tables stay in place throughout, since a formula can remove a filter and inspect members outside the selection.

The selected-population leak needs another store. Its contribution explains why a formula using the full selection can still disagree with a filter restricted to the displayed row. This dependence would be easy to hide by forcing every counterexample into the same minimal layout.

Reduction also changes the interpretation of cost. A discovery run can stop at the first contradiction. A certificate needs further queries, and some rejected edits cost as much as successful ones. We account for them separately so a short witness cannot be mistaken for inexpensive discovery.

---

## 7. The boundary of external validation

### Development fixtures

Importing a measure begins with its dependencies. Evaluating a supporting measure inside an iterator can turn the row into a filter. Substituting its expression as text can therefore change the result. The importer retains model measures and requires a supported projection of the necessary tables and relationships.

| Development version | Defined | Rebuilt | Executed | Tested |
| --- | ---: | ---: | ---: | ---: |
| AdvWorks1465.pbit | 28 | 4 | 4 | 4 |
| AdvWorks1520v3.pbit | 3 | 0 | 0 | 0 |
| AdventureWorks.bim | 67 | 24 | 24 | 15 |

**Related AdventureWorks fixtures.** Executed means that a synthetic native evaluation succeeded. Tested also requires applicable rules and inputs. These development versions share a lineage.

### Registered intake

EXT-1 fixed the queue, reserves, importer and budgets before intake. The primary hypothesis required a confirmed relational discovery after scalar screening in each of at least two unrelated families of local drafts. Targets needed a supported projection, documented requirements and independent review.

| Source | Domain | Tables | Links | Defined | Scanned | Rebuilt |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| S01 | Consumer credit | 3 | 1 | 36 | 36 | 0 |
| S02 | Industrial planning | 5 | 4 | 5 | 5 | 0 |
| S03 | Public health | 4 | 1 | 10 | 10 | 0 |
| S04 | Financial reporting | 37 | 43 | 347 | 347 | 0 |
| S05 | Database performance | 35 | 28 | 80 | 80 | 0 |
| S06 | Cloud chargeback | 10 | 6 | 9 | 9 | 0 |
| S07 | Network operations | 19 | 36 | 6 | 6 | 0 |
| S08 | Task management | 1 | 0 | 0 | 0 | 0 |

**Pinned public sources.** Counts exclude automatic calendars and their incident links. Scanning reads the definitions. Projection asks whether the importer can preserve the required context.

| Files | Nonempty | Definitions | Rebuilt | Outside S04 | Enrolled |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 7 | 493 | 0 | 146 | 0 |

**Structural stopping point.** Outside S04 counts definitions left after omitting financial reporting. No target survived that sensitivity check either.

In industrial planning, S02-0001 has no measure dependencies but several plausible dimension choices. For S04 the presence of role filters and calculation groups blocks the model as a whole. Such a refusal documents a conservative policy. It cannot show whether a particular result depends on the rejected feature.

The reserves were exhausted before independent task review. No detector saw an external task. Fault recall, false alarms and the preregistered family estimate are undefined.

---

## 8. Interpretation and prior work

### What the evidence changes

The audit suggests a practical order of work. Begin by writing the smallest credible rule for an isolated cell. Then look for outcomes that each satisfy that rule but cannot coexist under the metric definition. Where report layout carries meaning, describe which grouping changes should preserve a value before constructing the queries.

Our strongest result about generated formulas is narrow. Simple checks account for most detected drafts in the archive. The additional returning-buyer failure demonstrates what a relation can contribute even when the values look ordinary. The matrix experiment then shows a separate mechanism on constructed examples. Its incremental yield is relative to filter-only probing, and the panel did not test the incremental effect of adding groups after a scalar screen.

### Related work

The test oracle literature discusses the cost of judging outputs [1]. Metamorphic testing replaces some expected answers with necessary relations [2]. Query partitioning exploits equivalent computations to test database engines [6]. Here we trust the engine within the recorded version and examine a business measure. Distilled test suites for text-to-SQL use a gold query to choose informative databases [7]. Our conditioned inputs use recognized predicates from the candidate, which leaves omitted requirements especially difficult to expose.

DAXBench evaluates generation against benchmark tasks [8]. The open-source dax-parity tool compares DAX with independently written SQL across selected slices [9], and PQL.Assert examples include explicit assertions and SQL cross-checks [10]. A reference is valuable whenever the cost of maintaining it is justified. Our contribution is the measured comparison of partial checks and the preservation of native grouping evidence during reduction. We claim no new general search or minimization algorithm.

### Threats to validity

Several faulty drafts share an indicator. A repeated seed tests scheduling sensitivity on that indicator and contributes no new business requirement. The archival rules were informed by known outcomes. The constructed panels favor faults their respective interventions can expose. A generator that follows an incorrect predicate may test the wrong population thoroughly.

The registered queue was purposive, with many definitions concentrated in a single report. The empty roster prevented any comparison with historical production fixes. We cannot infer field prevalence, a general ranking of search policies or a benefit to developers from shorter witnesses. Each requires new evidence.

### Implications for tool design

The industrial example suggests asking an analyst to name the business axes when several joins qualify. The harder question is whether an omitted path or calculated field can change the tested population. Validating a projection against the original context must precede interpretation of any alarm it produces.

---

## 9. Reproduction and references

Run the following commands from the root of the extracted release or a checkout of the tagged source. The replays use recorded observations and need neither Power BI nor a model service.

```console
python studies/context-generalization/reassess.py --check
python studies/context-generalization/conditions/compare_inputs.py --check
python studies/context-generalization/matrix/compare_shapes.py --check
python studies/context-generalization/fidelity/verify_models.py --check
python studies/external-validation/census.py --check
python studies/papers/semantic_audit.py
```

The census reconstructs exclusions from ordinal metadata. Source-level replication requires access to the pinned public revisions under their respective licenses. The registered intake never opened a scoring set. Future importer development on this queue would require a different blind sample for confirmation.

The local registration, source list and receipt chain are available in `studies/external-validation`. Related development models remain under `studies/context-generalization`. The proposed developer pilot in `studies/developer-study` contains design materials only. No participant data contributed to this report.

### References

[1] E. T. Barr, M. Harman, P. McMinn, M. Shahbaz and S. Yoo (2015). [The Oracle Problem in Software Testing: A Survey](https://pure.kaist.ac.kr/en/publications/the-oracle-problem-in-software-testing-a-survey/). IEEE Transactions on Software Engineering, 41(5).

[2] T. Y. Chen et al. (2018). [Metamorphic Testing: A Review of Challenges and Opportunities](https://doi.org/10.1145/3143561). ACM Computing Surveys, 51(1).

[3] Microsoft. [SUMMARIZECOLUMNS](https://learn.microsoft.com/en-us/dax/summarizecolumns-function-dax). DAX function reference, Microsoft Learn.

[4] A. Ferrari (2020). [Distinguishing HASONEVALUE from ISINSCOPE](https://www.sqlbi.com/articles/distinguishing-hasonevalue-from-isinscope/). SQLBI.

[5] A. Zeller and R. Hildebrandt (2002). [Simplifying and Isolating Failure-Inducing Input](https://www.st.cs.uni-saarland.de/papers/tse2002/). IEEE Transactions on Software Engineering, 28(2).

[6] M. Rigger and Z. Su (2020). [Finding Bugs in Database Systems via Query Partitioning](https://www.manuelrigger.at/preprints/TLP.pdf). OOPSLA.

[7] R. Zhong, T. Yu and D. Klein (2020). [Semantic Evaluation for Text-to-SQL with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/). EMNLP.

[8] M. Anatsko and SQLBI. [DAXBench](https://www.daxbench.com/). Language model benchmark.

[9] jmnzcn. [dax-parity](https://github.com/jmnzcn/dax-parity). Differential testing for Power BI.

[10] javendia. [Power BI semantic model testing](https://github.com/javendia/powerbi-semantic-model-testing). PQL.Assert examples and measure cross-validation.

### Acknowledgments

OpenAI Codex assisted with implementation, evidence checks, analysis and manuscript preparation.
