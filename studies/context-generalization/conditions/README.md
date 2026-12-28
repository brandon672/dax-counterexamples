# When the test never reaches a paid sale

**Exploratory development validation, on synthetic fixtures only.** A measure can return zero for every store and every total simply because none of the generated transactions has status `Paid`. Such a result passes the partition law. It tells us very little about what happens when a payment arrives.

## Running a check

For a new external model, the CLI and Studio use `conditioned-v1` by default. In Studio, open **Context Probe**, choose a custom model, review the recognized row conditions, then select either generator. The static preview works without Power BI. To compare a measure locally on Windows, run these commands from the repository root with your own model and measure files.

```sh
python lab.py probe --schema model.json --formula measure.dax --generator baseline --budget 12 --out runs/base.zip --html runs/base.html
python lab.py probe --schema model.json --formula measure.dax --generator conditioned --budget 12 --out runs/target.zip --html runs/target.html
python lab.py probe --replay-custom runs/target.zip --html runs/replay.html
```

The two live searches above can stop early or adapt to different observations. The controlled experiment below instead fixes the visit order and always spends the full budget. Older ZIPs with no generator identifier retain their original pool and result format. New runs on the ten built-in indicators report diagnostics on their existing inputs. Only external schemas can change generators.

## Interpreting a quiet result

The [condition scan](../../../src/dax_conditions.py) reuses the risk analyzer's tokenization, nested calls and lexical bindings. It recognizes typed comparisons against constants, literal sets, simple date constructors and ISO date literals, blank tests, negation and Boolean combinations. It keeps atomic observations when a joint interpretation is unsafe, for example with a dynamic threshold, separate filters or unrelated tables. Loose comparisons with BLANK can be indeterminate. Text matching uses case folding, which cannot reproduce every Tabular collation.

The [sampler](../../../src/condition_pool.py) starts with the same 72 external scenarios as `baseline-v2`. It groups candidate values by their truth patterns and inspects at most 512 combinations for a useful anchor. The other rows vary individual fields and several fields together. A declared domain is a hard constraint. Nulls require explicit permission, row IDs stay fixed, and a calendar move updates the full set of dimension labels and join keys, including inactive roles. Every changed case must pass the same schema and business-law checks. Interdependent keys, narrow domains and the finite budget can leave gaps.

[Evidence diagnostics](../../../src/probe_quality.py) cover the executed search prefix only. A pair contributes two contexts and a partition contributes three. They exclude deletion trials and bounded follow-ups.

- A visible row appearance counts once per context. A row can therefore contribute to both a store and the union. For each atomic condition the report counts true, false and indeterminate matches. For each numeric or date boundary it counts values below, at and above the boundary.
- A context qualifies if one visible row satisfies the complete extracted predicate. Different rows meeting different conjuncts do not qualify. An unresolved joint predicate has unknown coverage. A scalar BLANK and a numeric zero count as distinct outputs. Errors are reported separately.
- Filter selections count distinct outer member sets. Grouping shapes count combinations of operator, side, effective entity width and effective date width. The native query evaluates scalar totals under explicit filters. This statistic cannot establish matrix grouping or DAX branch coverage.
- A constant output, missing joint matches, no visible facts, execution failures or unresolved filters warrant a **Low** label. **Moderate** denotes partial sampling of atomic alternatives or boundaries. **Informative** means none of these checks found a gap. These labels describe evidence quality. Only the business laws and engine errors determine the verdict.

A row match concerns the inputs before the measure runs. For instance, `REMOVEFILTERS(E)` can change which stores contribute. The analyzer warns about the modifier and can still count matches for the inner status predicate under the outer filters.

## Matched native comparison

The [development panel](development.py) contains ten row filters, each paired with a count measure and a variant. Nine variants introduce a fault by returning zero for multiple stores, clearing the store filter, or taking the largest store count. For the tenth filter the declared domain permits only Pending and Void. Both versions must return zero, so this pair contributes two of the eleven negative controls. No independent test data, model services or reference measures enter generation.

At seed 1729 each formula receives pool positions 0–3, 28–31 and 56–59. Each block visits an idle store, an idle date, an entity partition and a date partition. These three blocks span increasing entity widths. Both arms run all twelve requests per formula, even after a contradiction. They alternate which arm runs first, keep duplicates and share one Tabular session. No search scheduler intervenes. The separate hand-written row checks run after collection to verify the eligibility counts and assess the outputs.

| Observed quantity | Original randomized inputs | Conditioned inputs |
| --- | ---: | ---: |
| Native requests | 240 | 240 |
| Contexts with a qualifying row | 112/600 (18.67%) | 364/600 (60.67%) |
| Occupied below/equal/above bins | 16/36 | 36/36 |
| Formulas with one constant output | 16/20 | 2/20 |
| Faulty variants detected | 2/9 | 9/9 |
| Unique detections | 0 | 7 |
| False alarms | 0/11 | 0/11 |
| Failed cells | 0 | 0 |
| Probes violating a law | 8 | 25 |
| Pool construction for 20 formulas | 0.452 s | 0.754 s |
| Time inside the native calls | 111.015 s | 107.306 s |

Tabular 17.0.83.18 opened 20 catalogs and processed 480 batches in one session lasting 225.63 seconds. Timing includes catalog changes in the calls that incurred them. A single interleaved run cannot establish a speed advantage. The 600 contexts per arm include both versions of each filter. They are repeated measurements of ten constructed cases.

| Row filter | Matched contexts out of 30, original → conditioned | Violating probes out of 12, original → conditioned | First conditioned contradiction |
| --- | ---: | ---: | --- |
| Amount above 10,000 | 0 → 20 | 0 → 3 | Adding an idle store changes 1 to 0 |
| Paid | 0 → 20 | 0 → 2 | Parts 2 and 2, union 2 |
| Paid or Settled | 0 → 20 | 0 → 3 | Parts 1 and 1, union 1 |
| From 1 July 2026 | 0 → 22 | 0 → 3 | Adding an idle store changes 1 to 0 |
| Missing buyer | 0 → 20 | 0 → 2 | Parts 2 and 2, union 2 |
| Amount in [100, 500) | 0 → 20 | 0 → 3 | Parts 1 and 1, union 1 |
| Paid, above 10,000 and buyer present | 0 → 20 | 0 → 3 | Adding an idle store changes 1 to 0 |
| Any positive amount | 26 → 20 | 3 → 3 | Adding an idle store changes 1 to 0 |
| Buyer present | 30 → 20 | 5 → 3 | Parts 1 and 1, union 1 |
| Paid excluded by domain | 0 → 0 | 0 → 0 | Both outputs stay at zero |

Each row describes the variant. Matched counts also agree with its companion. For the high amount filter, the original generator supplied only small integers. The conditioned inputs produced 44 visible row appearances below 10,000, 28 at the threshold and 24 above it. For the Paid case, the independent row check gives part counts of 1 and 1. Clearing the store filter makes each part count both payments, even though the total remains correct.

The last three rows qualify the result. Deliberately trying failed conditions reduces the density of matches when ordinary values already qualify. The buyer-present variant even lost two violating probes. All formulas saw 29 grouping shapes, but targeting the date boundary reduced distinct date-case selections from 30 to 26. The gain on this development panel is attributable to different inputs under the same schedule. It cannot establish scheduler superiority, a general detection rate, or coverage of internal execution paths.

## Reproduction

```sh
python -B studies/context-generalization/conditions/compare_inputs.py --check
```

The [offline check](compare_inputs.py) verifies the [recording](development.zip), rebuilds the schema, expression and pool for each arm, matches all request hashes, validates native observations, and regenerates the [CSV](development.csv) byte for byte. Times come from the recording. A fresh collection requires Windows and Power BI Desktop and an unused path via `--capture runs/new-development.zip`. The released v3.1.0 evidence and the [fixed-order analysis](../README.md) remain separate.
