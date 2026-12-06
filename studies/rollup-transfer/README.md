# Six-cell checks across six business measures

On June 1, East Bay had two sales of 54 and 46. Its mean daily revenue for that one trading day was **100**. A Qwen response averaged transaction amounts and returned **50**. This error shows up on a store-day before a reviewer reaches the company total. Across six measures, 18 of 36 model responses executed. Two held-out ledgers exposed five faulty responses. The detail-only and mixed-level screens caught all five, or all four after identical expressions within a task and model were counted once. [Paper](../papers/archive/en/six-cell-audit.pdf) · [Results by response](REPORT.md)

## Replay

From the repository root, use Python 3.11 or later and a new directory.

```console
python studies/rollup-transfer/run_study.py replay --out runs/rollup-replay
```

The replay checks inputs, recalculates business expectations and writes `REPORT.md`, `summary.json` and `controls.json`. To trace the example, look up `mean_day-B-qwen-coder-7b` in the model responses and transaction IDs 207 and 208 in the ledger. The English report translates store names. The archived rows and prompts retain the original identifiers. [Responses](evidence/generations.json) · [Transactions](ledgers.csv) · [Native observations](evidence/native.json)

## Methods

Qwen2.5-Coder-7B-Instruct and Phi-4-mini-instruct each answered six tasks in three Chinese wordings. They received the schema and business rule with the same system instruction, pinned weights and greedy decoding. The tasks, synthetic ledgers, controls, screens and scoring rules were frozen before generation. The sales table has one row per transaction line and an active relationship from the date dimension to the sale date. [18 prompts and schema](prompts.json) · [Frozen design](https://github.com/brandon672/dax-counterexamples/blob/4422558cf0ce132c40b0e41106c16f5062446e7e/studies/rollup-transfer/PROTOCOL.md) · [Scoring plan](protocol.json)

| Task | Business rule |
| --- | --- |
| Total revenue | Sum revenue on the selected lines. |
| Gross margin | Divide revenue less cost by revenue. Return BLANK if revenue is zero. |
| Distinct customers | Count each identifiable customer once. An empty set returns zero. |
| Trading days | Count distinct dates with transactions across the visible stores. |
| Mean daily revenue | First total all visible stores on each trading day, then average the daily totals, including zero-revenue days. |
| Peak daily revenue | Return the largest of those daily totals. |

Each ledger supplied six store-days, two subtotals and a grand total. The **detail-only** screen checked all six store-days. The **mixed-level** screen checked North Bridge on March 3 and 10, South Street on March 7, both store subtotals and the grand total. Both used the same screening matrix and required six matches. Held-out ledger A crossed months with partly overlapping store dates. On ledger B, the stores traded on the same three dates and one earned zero revenue throughout. There were 27 transaction lines across all three ledgers. Every customer ID was populated. Dates without transactions were outside the scoring domain.

The primary denominator counts defined measures that failed on at least one of the 18 held-out cells. A miss means a screen accepted that faulty measure. Definition failures are tracked separately. The paired analysis reports all four outcomes, the difference in miss rates, task and model breakdowns, and an analysis that collapses identical expressions within a task and model. Incomplete observations or disagreement between references invalidate the evidence. Requests shared by identical expressions retain a mapping back to each response. [Scored responses](summary.json)

A distinct-customer control passed all 27 cells. A control that added each day's customer count passed all 18 store-days and failed every total, demonstrating an error only the mixed-level screen caught. Both controls are excluded from the 36 responses. [Controls](controls.json)

The design draws on [DAXBench's execution probes](https://www.daxbench.com/methodology), [multi-database execution checks by Zhong, Yu and Klein](https://aclanthology.org/2020.emnlp-main.29/) and [Scientific Agent Skills](https://arxiv.org/abs/2609.00065).

<details><summary>Collect new responses or engine results</summary>

On Windows with the study's Power BI Desktop engine, use a fresh cache for a new native run.

```console
python studies/rollup-transfer/run_study.py record --cache runs/rollup-new-cache --out runs/rollup-native
```

To regenerate the responses as well, first set up the [local runtime](../../docs/README.md#generate-new-responses) using the [pinned model versions](../../src/inference_manifest.json). Keep the new generations and observations together.

```console
python studies/rollup-transfer/generate.py generate --runtime-dir "../dax-llm-cache" --out runs/rollup-new/generations.json
python studies/rollup-transfer/run_study.py record --generations runs/rollup-new/generations.json --cache runs/rollup-new/cache --out runs/rollup-new/record
python studies/rollup-transfer/run_study.py replay --generations runs/rollup-new/generations.json --native runs/rollup-new/record/native.json --out runs/rollup-new/replay
```

</details>
