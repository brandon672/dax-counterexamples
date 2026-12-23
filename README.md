# DAX Counterexample Lab

Test a Power BI measure by changing its filter context. The lab generates synthetic ledgers, checks how the outputs relate and reduces a contradiction to a small example you can inspect. You can supply a model schema and a DAX expression without writing a reference measure.

[Open the context lab](https://brandon672.github.io/dax-counterexamples/context-search.html) · [Read the v3.0 paper (PDF)](https://brandon672.github.io/dax-counterexamples/context-search.pdf) · [Download v3.0.0](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.0.0)

| Study | Paper files | Explore |
|---|---|---|
| **v3.0.0 release** · Searching for Counterexamples to DAX Measures | [PDF](studies/papers/en/context-search.pdf) · [Markdown](studies/papers/en/context-search.md) | [Offline context lab](docs/context-search.html) · [Audit your own measure](docs/README.md#audit-a-measure-on-your-own-schema) |
| **v2.1.0 release** · Six Checks for a DAX Measure | [PDF](studies/papers/en/dax-counterexample-lab.pdf) · [Markdown](studies/papers/en/dax-counterexample-lab.md) | [Three transactions](docs/index.html) · [Release archive](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0) |

## Try the lab

From the repository root with Python 3.11 or later, run `python lab.py probe verify` to replay the sealed search offline. Open [the context lab](docs/context-search.html) in a browser to switch between filters, inspect highlighted rows and compare four search policies.

Run `python lab.py studio` and choose **Context Probe** for a local risk scan. On Windows with Power BI Desktop, try the [support team example](examples/custom-schema/model.json) with separate facts for work logs and credits. The command saves a replayable ZIP and an interactive HTML report under `runs/`.

```console
python lab.py probe --schema examples/custom-schema/model.json --formula examples/custom-schema/measure.dax --budget 8
```

## What can a contradiction tell us?

An empty store has zero paying customers. Adding a voided sale changes one draft's answer from **0 to BLANK**. An ordinary search missed this case. A bounded check found it on a one-row ledger.

Across 35 executable drafts, the ordinary search detected 8 of 11 known failures using candidate outputs and declared laws alone. Checking four small, finite domains exposed the remaining three. These results apply to the tested tasks and inputs. A measure can satisfy a law and still return the wrong number. [Search evidence](studies/context-search/README.md) · [Bounded checks](studies/context-search/README.md#what-the-bound-covers)

The [four-arm repair study](studies/context-search/cegis.md) tested two rounds of local feedback. No arm gained a held-out pass on either panel. On one supplemental Qwen draft, rejecting a regression preserved 12 passes that the unguarded revision lost.

## How a six-cell review misses a wrong total

Three transactions are enough to make a Power BI report contradict itself. From January 28 to 30, 2026, Cedar has **one returning buyer** and Juniper has **zero**. A measure written by GPT-4.1 mini gets both stores’ daily figures and subtotals right. Across the two stores it reports **zero**.

| Line | Store | Date | Purchase |
|---:|---|---|---|
| 2 | Cedar | Jan 25 | J buys before the reporting period. |
| 3 | Juniper | Jan 28 | A buys during the period. |
| 10 | Cedar | Jan 30 | J buys again during the period. |

The measure filters current purchases to a single selected store. The grand total has two stores in scope. Remove line 2 and J has no earlier purchase. Remove line 3 and only Cedar has a purchase in the period. Its subtotal is still 1 and the company total still reads 0. Remove line 10 instead and both the reference and the measure give 0. [Try the three deletions online](https://brandon672.github.io/dax-counterexamples/)

## Six settings, ten business questions

Each first draft was checked against one screening ledger and two held-out ledgers. **Exact** means that all 27 cells agree with the reference. Each screen spends six checks. The detail screen checks six daily cells. The mixed screen checks three daily cells, two subtotals and the grand total.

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

| Offline command | What it verifies |
|---|---|
| `python lab.py replay` | Context search, six model settings, one-turn repairs, single-store deletions and closing balances |
| `python studies/context-search/cegis_repair.py replay` | Both two-turn repair panels, the public lock and held-out cell transitions |
| `python lab.py minimize` | [Three original deletion certificates](studies/minimization/README.md), including a 28-transaction comparison with sequential deletion |

See [the command guide](docs/README.md) to rebuild the interactive lab, replay the custom example without Power BI or check a clean copy of the repository.
