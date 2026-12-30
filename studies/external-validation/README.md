# EXT-1 · External model eligibility

**30 December 2026 · Closed at structural intake.** We recovered all eight files in the [registered queue](sources.csv). Seven contained explicit measures. The frozen importer extracted and scanned all 493 definitions, but could not reconstruct the required evaluation context for any of them. The sample available for semantic testing was therefore empty.

This result locates a limit on the use of the tool. A reader can recover the expression of a measure from a template and still have no defensible way to choose its grouping axes, generate its inputs or reproduce the filters that reach it. Running the expression on a convenient substitute model would change the question posed by [EXT-1](protocol.md).

## Source census

The first five files contributed 478 definitions. Since each yielded zero projections, the three reserves entered in order and contributed another 15. The [source notes](sources.md) and [registry](sources.csv) identify the publishers, revision IDs, paths and license objects. Seven repositories carried MIT licenses and S07 carried Apache-2.0. We read schema metadata in memory, without refreshing data sources. The evidence contains ordinal schema graphs and counts, excluding the original files, expressions, connection details and business data.

| ID | Business domain | Tables | Links (active) | Extracted and scanned | Projected | Observed constraint |
|---|---|---:|---:|---:|---:|---|
| S01 | Consumer credit | 3 | 1 (1) | 36 | 0 | 31 calculated-column flags and 5 missing shared axes |
| S02 | Industrial planning | 5 | 4 (4) | 5 | 0 | 4 ambiguous axis choices, 1 unresolved identifier and path |
| S03 | Public health | 4 | 1 (1) | 10 | 0 | 7 missing shared axes and 3 calculated-column flags |
| S04 | Financial reporting | 37 | 43 (34) | 347 | 0 | Model-wide calculation group and role filters |
| S05 | Database performance | 35 | 28 (28) | 80 | 0 | 37 missing shared axes, 21 omitted relationships, 22 other exclusions |
| S06 | Cloud chargeback | 10 | 6 (6) | 9 | 0 | Calculation group on all 9, calculated columns on 7 |
| S07 | Network operations | 19 | 36 (35) | 6 | 0 | 3 unresolved references with unsupported functions, 2 axis issues, 1 calculated table |
| S08 | Task management | 1 | 0 (0) | 0 | — | No explicit measures in the catalog |

Table and link counts exclude automatic calendars and their incident edges. We retained those objects in the archived schema graphs. S08 contributes to the file count only, since a visual may aggregate a column without declaring a measure. A successful structural scan records an attempt to resolve dependencies. It gives no assurance that the expression compiles.

Of the 493 definitions, 276 referenced another measure through the dependency graph. The importer reported 1,037 flags across 13 categories. Exactly 100 definitions had one flag and 393 had several. The counts overlap, and an early rejection can prevent later checks. For example, removing a single flag does not establish that a target would become eligible.

## Five examples of exclusion

We selected these cases after intake to illustrate distinct failure modes, one from each priority source. Their IDs map to `excluded.csv` in the [archive](intake.zip). None constitutes evidence of a faulty source formula.

| Target | What the metadata established | Why the projection stopped |
|---|---|---|
| S01-0002 | One measure dependency, with both a calculated column and a calculated table flagged | Generating those fields independently would discard the constraints that relate them to their inputs. |
| S02-0001 | Table 4 links to tables 0 through 3 by four active, one-way many-to-one joins. The measure has no measure dependencies. | Several choices of axes fit the structure. Selecting one by column order would impose a business grain. |
| S03-0001 | One dependency and only one nonautomatic link in the model | The importer could not establish a common fact with both required dimensions. A second synthetic dimension would change the test. |
| S04-0001 | The measure has no measure dependencies, yet the model declares calculation groups and role filters. | The frozen policy rejects such environments at model level. The flags do not prove that this individual expression uses either feature. |
| S05-0028 | The target has no measure dependencies, but its proposed projection omits a protected relationship. | The retained tables alone cannot establish that filters propagate as they do in the source. |

**Sensitivity to source size.** S04 alone accounts for 347 definitions. Omitting it leaves 0 of 146 reconstructable. Omitting both files with calculation groups leaves 0 of 137. Across all eight single-source omissions, 146 to 493 definitions remain and the structural yield stays at zero. These descriptive checks address concentration in the queue. Repeated definitions in one report share model-wide restrictions, so a binomial confidence interval over 493 independent trials would be misleading. The study cannot estimate the prevalence of these limitations across Power BI installations.

## Consequences for the registered comparisons

The target was 40 tasks, with a multi-source pilot requiring 30 tasks in at least three families. No task reached business review. The chain records an empty sampling frame, with no claim of independent lineage adjudication, no signed requirements, no gold labels and no comparison against hidden answers. A (correct controls), B (historical faults), C (local first drafts) and D (mutations) each have **zero enrolled versions**. Source definitions cannot substitute for independently reviewed controls.

| Question | Denominator or comparison that is absent | Reportable outcome |
|---|---|---|
| RQ1 · Scalar and relational detection | No confirmed faults, no C drafts passing the scalar panel and no A controls | Scalar recall, incremental discoveries, false alarms and the family mean are undefined. The primary replication hypothesis remains untested. |
| RQ2 · Conditioned generation | No matched ordinary and conditioned inputs | Effective coverage and paired gain are unavailable. |
| RQ3 · Matrix grouping | No matched scalar and grouped requests | Neither direction of disagreement can be measured. |
| RQ4 · Scheduling | No eligible 72-request pool | No first-hit costs, areas, rankings or task-level sensitivity estimates. |
| RQ5 · Fault origin | No adjudicated B, C or D pairs | No origin-specific distribution or matched comparison. |

The structural yield is 0/493 definitions and 0/7 nonempty files. Execution and semantic coverage rates have empty denominators. There were no attempts to classify as misses, timeouts or runtime errors. The 96 rows of `budget-grid.csv` preserve all four policies, three scoring rules and eight budgets with explicit NA values. No finite-domain cases or witnesses entered the pipeline. Reduction rates and deletion-proof costs are undefined. EXT-1 budgets witness confirmation separately and does not allocate a general minimization run.

### Integrity and cost

The [registration](freeze.json) was sealed at `716fea06fb9dac8664966bffc0aa20e6106fee04`. The acquisition wrapper and worker limits were fixed at `47a620570c006d8106d3902525858683466baeb1` before opening the candidates. The preflight used invented inputs on CPython 3.14.7 and Tabular 17.0.83.18. The first two preflight requests returned before a Windows handle blocked temporary-directory cleanup. We corrected worker shutdown and repeated the two requests before intake. These four infrastructure checks contribute no observations to EXT-1.

Formal native requests, retries, local generations and hosted calls were all zero. API spend was USD 0. No detector, eligibility rule, source revision or budget changed after exposure. No additional sources were admitted. All eight files are now exposed and must be excluded from future blind draws, including after any importer changes.

### Reproduction

From the repository root, the default check verifies the frozen code and protocol, receipt chain, ordinal schema endpoints, definition counts, flags, dispositions and all derived tables.

```sh
python -B studies/external-validation/census.py --check
```

The [sealed ZIP](intake.zip) and [SHA-256](intake.sha256) also support an offline check in an empty directory. After checking the archive digest and extracting the files, run `python -I -B census.py --check` there. This path recomputes the census from the structural records. Raw model parsing requires the original public files.

For an independent recount from those files, the optional command below requires network access, the full pinned checkout and CPython 3.14.7. It reads just the registered public models and license files. We performed this second pass and reproduced all eight profiles, including per-table counts from a separate JSON reader.

```sh
python -B studies/external-validation/census.py --refetch
```

Each source record includes model and license hashes, a typed schema and one exclusion record per explicit measure. `chain.json` locks the census, empty roster and unstarted discovery. `sources-summary.csv`, `excluded.csv`, `blockers.csv` and `results.json` provide the audit tables. Model responses, native receipts, trajectories, witnesses and deletion proofs each carry an explicit `not_reached` state, so replay cannot silently turn missing experiments into zero-error runs.
