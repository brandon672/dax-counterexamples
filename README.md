# DAX Counterexample Lab

Three transactions are enough to make a Power BI report contradict itself. From January 28 to 30, 2026, Cedar has **one returning buyer** and Juniper has **zero**. A measure written by GPT-4.1 mini gets both stores’ daily figures and subtotals right. Across the two stores it reports **zero**.

| Line | Store | Date | Purchase |
|---:|---|---|---|
| 2 | Cedar | Jan 25 | J buys before the reporting period. |
| 3 | Juniper | Jan 28 | A buys during the period. |
| 10 | Cedar | Jan 30 | J buys again during the period. |

The measure filters current purchases to a single selected store. The grand total has two stores in scope. Remove line 2 and J has no earlier purchase. Remove line 3 and only Cedar has a purchase in the period. Its subtotal is still 1 and the company total still reads 0. Remove line 10 instead and both the reference and the measure give 0. [Try the three deletions](https://brandon672.github.io/dax-counterexamples/) · [Read the paper (PDF)](https://brandon672.github.io/dax-counterexamples/dax-counterexample-lab.pdf) · [Paper in Markdown](studies/papers/en/dax-counterexample-lab.md)

**Research branch** · Keep just lines 2 and 10. Selecting Cedar gives 1. Adding Juniper to the filter changes the total to 0, even though the same purchase is visible. [Reproduce this check and search new ledgers](studies/context-search/README.md) with `python lab.py probe`. Replay [684 pairs and partitions across ten indicators](studies/context-search/README.md#unranked-scenario-pool) with `python lab.py probe pool`.

## Six settings, ten business questions

Each first draft was checked against one screening ledger and two held-out ledgers. **Exact** means that all 27 cells agree with the reference. Each screen spends six checks. The detail screen checks six daily cells; the mixed screen checks three daily cells, two subtotals and the grand total.

| Model setting | Executable / 10 | Exact / 10 | Hidden-wrong drafts | Missed by detail | Missed by mixed |
|---|---:|---:|---:|---:|---:|
| GPT-5.5 medium | 10 | 10 | 0 | — | — |
| GPT-5.5 low | 10 | 10 | 0 | — | — |
| GPT-4.1 | 4 | 1 | 3 | 0/3 | 1/3 |
| GPT-4.1 mini | 7 | 3 | 4 | 1/4 | 0/4 |
| Qwen2.5-Coder-7B | 4 | 0 | 4 | 0/4 | 1/4 |
| Phi-4-mini | 0 | 0 | 0 | — | — |

A miss is an executable draft that passes the screen and gives a wrong value on a held-out ledger. A dash means there were no eligible drafts. GPT-5.5 medium combines five first-round completions and five higher-cap follow-ups. On the same returning-buyer question, the detail screen accepted the GPT-4.1 mini formula above, while the mixed screen accepted a different Qwen error. [Per-question results and collection limits](studies/cross-model/README.md#closing-the-model-comparison)

Seven executable GPT-4.1 and GPT-4.1 mini drafts had held-out errors. In one paired repair round, numeric screening feedback fully repaired **1/7**. Adding one to three screening transactions repaired **2/7**. Both revisions of the returning-buyer example still missed both hidden totals. [Paired results in the paper](studies/papers/en/dax-counterexample-lab.md#6-counterexample-guided-repair-on-commercial-models) · [Frozen requests and native evidence](studies/repair)

## Replay the evidence

From the repository root with Python 3.11 or later, run either command offline.

```console
python lab.py minimize
```

Rebuild the deletion trace and verify why each remaining row must stay. The archive also includes a 28-transaction comparison with sequential deletion and the earlier closing-balance case.

```console
python lab.py replay
```

Recompute the six-setting scores, the paired repair results, both single-store deletions and the closing-balance study from the recorded Microsoft Tabular results. Live engine runs use Power BI Desktop on Windows. [Workbench and CLI](docs/README.md) · [Reduction certificates](studies/minimization/README.md) · [v2.1.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0)
