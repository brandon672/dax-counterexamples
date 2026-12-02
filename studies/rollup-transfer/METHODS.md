# A paired six-cell check across six business measures

A reviewer has time to check six cells of a sales matrix. Does spending three checks on store subtotals and the grand total catch faulty measures that slip through six store-day checks? Each response faced both checks on the same screening ledger. Two other ledgers supplied the evidence for deciding which responses were faulty. The tasks, prompt wordings, ledgers, controls and scoring rules were frozen before model generation. [Original protocol in Chinese](https://github.com/brandon672/dax-counterexamples/blob/4422558cf0ce132c40b0e41106c16f5062446e7e/studies/rollup-transfer/PROTOCOL.md) · [Machine-readable plan](protocol.json)

## What the models were asked to calculate

The sales table has one row per transaction line, with a line ID, sale date, store, customer ID, revenue and cost. The customer ID may be missing. A continuous date dimension filters the sales date through an active one-to-many relationship. Each task had three Chinese wordings that kept the same business definition. [Original schema and 18 prompts](prompts.json)

| Measure | Expected result within the cell's current filters |
| --- | --- |
| Total revenue | Sum revenue across the transaction lines. |
| Gross margin | Divide total revenue less total cost by total revenue. Return BLANK if total revenue is zero. |
| Distinct customers | Count each identifiable customer once. Return zero when there are no valid customer IDs. |
| Trading days | Count distinct dates with at least one transaction. Several stores trading on the same day contribute one date. |
| Mean daily revenue | First sum revenue across all visible stores on each trading day. Give each trading day equal weight, including days with zero revenue. |
| Peak daily revenue | Return the largest of those daily totals. |

Qwen2.5-Coder-7B-Instruct and Phi-4-mini-instruct each answered all 18 prompts once. Both used pinned local weights, the same system instruction and greedy decoding. The models received the task and schema. Examples, feedback, reference measures, ledgers and screening coordinates were withheld. The 36 scheduled responses retain their original text and extracted expressions, including duplicates and failed definitions. [Archived responses](evidence/generations.json) · [Local inference](../../docs/local-inference.md)

## What the reviewer checked

Each ledger has two stores with three trading days apiece. It yields six store-days, two store subtotals and a grand total when grouped by store and date dimension. The screening ledger contains returning customers and unequal daily revenues. Held-out ledger A straddles a month boundary and the two stores trade on partly overlapping dates. On held-out ledger B, the stores trade on the same three dates and one store earns zero revenue throughout. Together the three ledgers contain 27 project-authored transaction lines. All customer IDs are present, so the test cannot distinguish formulas that disagree only on missing IDs. [Transactions](ledgers.csv)

| Check | Cells read on the screening ledger |
| --- | --- |
| Detail-only (D) | All six store-days |
| Mixed-level (H) | North Bridge on March 3 and 10, South Street on March 7, both store subtotals and the grand total |

Both checks used the full matrix from the same native query. Six is the number of business results inspected per check. Only six matching results earned a pass. Months and dates with no transactions lie outside this study's scoring domain. The English reports translate the synthetic store names for display. The original ledgers and native archives keep the source identifiers. [Screening coordinates and controls](protocol.json)

The two held-out ledgers contribute 18 cells per defined measure. A discrepancy on any cell, including an attributable evaluation error, establishes a held-out failure. A measure that passes all 18 may still fail elsewhere. Python independently computes the business answer from the transaction lines. It must agree with the native reference on the pinned Power BI Desktop Tabular engine (17.0.83.18). Scoring also checks transaction IDs, members, level flags and row counts. Numeric comparisons use absolute and relative tolerances of 1e-8. BLANK and zero count as different values.

## Which responses enter the comparison

The main table includes defined responses with at least one held-out failure. A miss means the six-cell check accepted that faulty response. The table counts paired outcomes for D and H and reports the difference in miss rates as D minus H. If the held-out ledgers establish no failures, this rate has no denominator. Response counts for each check also use all 36 attempts to show how many formulas would have cleared screening.

The report breaks down outcomes by task and model, repeats the analysis with identical expressions counted once within a task and model, and lists any case where all six store-days passed but a subtotal or grand total failed. An extractability or definition failure has its own status. Missing or duplicate observations, incompatible engines, or discrepancies between reference methods invalidate the evidence for scoring. Identical native requests may share a recording. The mapping from each response to its native observation remains in the archive. [Native archive](evidence/native.json) · [Response-level results](REPORT.md)

Two hand-written distinct-customer controls calibrate the checks. Counting a customer once across the current filter should pass all three ledgers. Adding counts already taken separately for each day double-counts returning customers and should fail at least one total on every ledger. Neither control contributes to the 36 responses. The tasks were chosen to cover addition, ratios, distinct counts and two-stage aggregation. With two models and synthetic ledgers from one project, these observations describe this panel. [Control results](controls.json)

## Design sources

DAXBench evaluates generated measures by executing multiple probes in Power BI. Zhong, Yu and Klein used execution on multiple databases to test the meaning of a SQL query. This study drew on both approaches when it assigned screening and final checks to different ledgers. The project also used Scientific Agent Skills during design to work through the controls, unit of analysis and limits of the comparison. The generation and engine archives above document the resulting observations. [DAXBench methodology](https://www.daxbench.com/methodology) · [Zhong et al., EMNLP 2020](https://aclanthology.org/2020.emnlp-main.29/) · [Kassis et al., Scientific Agent Skills](https://arxiv.org/abs/2609.00065)
