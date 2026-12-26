# Six cells to audit a DAX measure

DAX Counterexample Lab · Paired screening experiment · 2 December 2026

Suppose a reviewer can check six figures in a store report. Does replacing three daily figures with two store subtotals and a grand total catch more errors? Two screens examined the same 36 model responses on the same screening ledger. Separate ledgers exposed errors in five executable responses. Both screens caught all five. A deliberately faulty customer count shows the kind of mistake that could have separated the screens.

## What counted as a miss

Each of two locally run, quantized models, Qwen2.5-Coder-7B-Instruct and Phi-4-mini-instruct, answered six business questions in three Chinese wordings. The measures were revenue, gross margin, distinct customers, number of trading days, mean daily revenue and peak daily revenue. The prompts supplied the schema and relationships. The models received no transaction values or feedback. Greedy decoding was fixed across responses. The prompts, ledgers, coordinates and primary endpoint were committed before inference. [Frozen design](https://github.com/brandon672/dax-counterexamples/tree/4422558/studies/rollup-transfer)

The three synthetic ledgers contain 27 transactions. Each ledger has two stores with three trading days each. The **detail-only screen** checks all six store-days. The **mixed-level screen** checks three designated store-days, both store subtotals and the company grand total. Both read the same native matrix and accept a response only if all six selected cells pass. The budget counts figures a reviewer must verify.

The two held-out ledgers each supply nine cells. A wrong value or an evaluation error attributable to the measure establishes that a response is faulty. A **false acceptance** occurs when a screen accepts one of these known faulty, executable responses. Responses that failed at measure definition are reported separately.

Power BI Desktop Tabular 17.0.83.18 evaluated the grouped queries. Python independently recomputed the business values. The scorer checked the native reference, transaction IDs and hierarchy level at every cell, with absolute and relative tolerances of 1e−8. BLANK and numeric zero are distinct. Execution probes also appear in DAXBench. Comparing execution on separate data instances follows a line of work in text-to-SQL evaluation. [DAXBench methodology](https://www.daxbench.com/methodology) · [Zhong, Yu and Klein, EMNLP 2020](https://aclanthology.org/2020.emnlp-main.29/)

## Responses reaching the comparison

All 36 responses yielded an expression. Tabular accepted 18 at definition time. Of those, 13 passed every held-out cell. The five known faulty responses comprised one distinct customer count, two mean daily revenue measures and two peak daily revenue measures. Qwen supplied 17 executable responses out of 18, four of which failed on the held-out ledgers. Only one of Phi's 18 responses passed definition, and that response failed at evaluation.

---

## Paired screening results

| Counting rule | Responses | Executable | Known faulty | Caught by both |
| --- | ---: | ---: | ---: | ---: |
| Count every response | 36 | 18 | 5 | 5 |
| Count identical text once per task and model | 29 | 11 | 4 | 4 |

Both screens accepted 13/36 responses overall and falsely accepted 0/5 known faulty responses. No executable response got all six daily figures right while failing a subtotal or grand total on the screening ledger. Neither held-out ledger exhibited that pattern for any model response. Five known faults give little information about the relative frequency of misses in a wider population.

## A real failure and a calibration control

The mean daily revenue prompt requires summing all transactions for each trading date and then averaging those daily sums. Qwen response `mean_day-B-qwen-coder-7b` used `AVERAGEX` over individual sales rows. On a single trading day with two sales, it returned half the day's revenue. Both screens include the North Bridge cell below. Store labels are translated for this table. The sale IDs identify the original rows. [Raw responses](https://github.com/brandon672/dax-counterexamples/blob/def989e/studies/rollup-transfer/evidence/generations.json) · [Ledger rows](https://github.com/brandon672/dax-counterexamples/blob/def989e/studies/rollup-transfer/ledgers.csv)

| Ledger and store-day | Sale IDs | Revenue by sale | Expected daily mean | Qwen |
| --- | --- | --- | ---: | ---: |
| Screening, North Bridge, March 3 | 101, 102 | 18 + 12 | 30 | 15 |
| Held-out A, East Bay, June 1 | 207, 208 | 54 + 46 | 100 | 50 |

Two hand-specified controls tested the measurement procedure. Counting distinct customers directly passed all 27 matrix cells. Summing the daily distinct counts passed every one of the 18 store-days but failed all nine totals. For the screening ledger it counted seven customers where there were five. The detail-only screen accepted the faulty control and the mixed-level screen rejected it. The controls are excluded from the 36 model responses. [Control observations](https://github.com/brandon672/dax-counterexamples/blob/def989e/studies/rollup-transfer/controls.json)

## Scope and reproduction

Each prompt stated the aggregation rule, and only store-days with transactions entered the matrix. We chose the measures and models and prepared all three synthetic ledgers, so the comparison covers a single study design. The runner recorded the model responses and native results automatically.

OpenAI Codex assisted with the study design, implementation and writing.

The replay uses Python 3.11 or later and writes to a new directory relative to the repository root.

```console
python studies/rollup-transfer/run_study.py replay --out runs/rollup-check
```
