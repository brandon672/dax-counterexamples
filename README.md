# DAX Counterexample Lab

In a Power BI matrix of returning buyers, every daily count for every store agrees with the sales ledger. Even the store subtotals are correct. Cedar has one returning buyer, Juniper none. **The grand total says zero.**

A syntax error would have stopped the review, but this DAX measure compiled and passed all six daily checks. Because Power BI evaluates the measure again at the total, selecting a second store can change the result even when that store has no sales.

Paste a definition such as `Store Revenue = SUM ( Sales[Amount] )` into **Context Probe** and choose a rule your measure should obey. For example, adding an idle store should leave revenue unchanged. The lab tests that relationship on synthetic data in Power BI, so you can check your own DAX or a model's first draft without writing a reference measure.

If the measure breaks a rule, the lab reduces the failure to a **1-minimal counterexample** you can inspect. For four built-in tasks, you can also run an exhaustive check on small ledgers in Power BI, grouping equivalent cases such as those that differ only in store names.

[Try the three-row demo](https://brandon672.github.io/dax-counterexamples/) · [Open the context lab](https://brandon672.github.io/dax-counterexamples/context-search.html) · [Read the v3.0 paper (PDF)](https://brandon672.github.io/dax-counterexamples/context-search.pdf) · [Download v3.0.1](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.0.1) (2026-12-23)

## Check your own measure

Run Studio from the repository root with Python 3.11 or later.

```console
python lab.py studio
```

Open the local URL printed in the terminal, choose **Context Probe** and load **Retail sales** to try a measure that returns zero whenever two stores are selected. The static preview works offline. On Windows with Power BI Desktop, choose **Run native search** to see which filters make the example fail, then try the same check on your own formula.

On this branch, **Upload model** accepts a [Power BI template or Tabular model](docs/README.md#import-a-power-bi-model) alongside a schema JSON file. Pick a measure, then choose where each rule applies. Closing inventory, for example, adds across warehouses on the same day even though adding the two days' balances would count stock twice.

If you don't have Power BI installed, **Preview recorded run** opens the support billing example with its original filters and deletion certificate. To try the same measure from a terminal, use the command below on a Windows machine with Power BI Desktop.

```console
python lab.py probe --schema examples/custom-schema/model.json --formula examples/custom-schema/measure.dax --budget 8
```

Open the HTML report in `runs/`. Expand the deletion certificate to see why each row and filter selection survived. In a 1-minimal example, deleting any one of them either removes the contradiction or breaks a condition that the test depends on. If a colleague wants to reproduce your result, they can [replay the saved ZIP](docs/README.md#inspect-a-recorded-failure) on another machine without installing Power BI or connecting to your data source.

For the published v3.0.1 release, start with a Studio template or [create a model](docs/README.md#create-a-model-file) using `python lab.py probe --init-schema model.json`. Model import and axis selection are available in the development checkout.

## Why the total stays at zero

For the [three-row example](docs/index.html#witness), count anyone who bought between January 28 and 30, 2026 and had already made a purchase before that window opened.

| Line | Store | Date | Purchase |
|---:|---|---|---|
| 2 | Cedar | Jan 25 | J buys before the reporting period. |
| 3 | Juniper | Jan 28 | A buys during the period. |
| 10 | Cedar | Jan 30 | J buys again during the period. |

Cedar has one returning buyer, whereas Juniper has none. The GPT-4.1 mini draft gets both subtotals right because `SELECTEDVALUE(E[Entity])` identifies a single store in each row. At the total it returns BLANK, so the formula looks for current purchases with a blank store identifier.

[Remove line 3](https://brandon672.github.io/dax-counterexamples/) and watch the total. Although Juniper now has no sales, its name remains in the store dimension and the total still reads zero. Removing line 2 or line 10 instead breaks J's purchase history, so zero becomes correct.

## Six settings, ten business questions

With a budget of six cells, one screen checked every daily value whereas the other traded three daily checks for two subtotals and a grand total. On the same question, the mixed screen caught the missing buyer but skipped a daily cell where Qwen returned BLANK for zero.

| Model setting | Executable / 10 | Exact / 10 | Hidden-wrong drafts | Missed by detail | Missed by mixed |
|---|---:|---:|---:|---:|---:|
| GPT-5.5 medium | 10 | 10 | 0 | — | — |
| GPT-5.5 low | 10 | 10 | 0 | — | — |
| GPT-4.1 | 4 | 1 | 3 | 0/3 | 1/3 |
| GPT-4.1 mini | 7 | 3 | 4 | 1/4 | 0/4 |
| Qwen2.5-Coder-7B | 4 | 0 | 4 | 0/4 | 1/4 |
| Phi-4-mini | 0 | 0 | 0 | — | — |

**Exact** means all 27 cells matched across the screening ledger and two held-out ledgers. We counted a miss whenever an executable draft passed its screen but failed on a held-out ledger, and used a dash where no draft qualified. For GPT-5.5 medium, five first-round completions and five higher-cap follow-ups make up the ten results. [Per-question results and collection limits](studies/cross-model/README.md#closing-the-model-comparison)

## Search and repair

Of the 35 executable drafts, 11 failed the original evaluation and [metamorphic tests](studies/context-search/README.md) caught eight of those failures using only the drafts' own outputs. The remaining three passed every applicable rule in the pool. When we [enumerated small ledgers](studies/context-search/README.md#what-the-bound-covers) for tasks 01, 03, 04 and 07, all three failed. Even a constant measure can pass the idle-store check, which is why the choice of business rule matters.

In the [one-turn study](studies/papers/en/dax-counterexample-lab.md#6-counterexample-guided-repair-on-commercial-models), numeric feedback repaired **1/7** faulty commercial drafts, while including one to three screening transactions repaired **2/7**. Neither revision fixed the returning-buyer totals on the two hidden ledgers. [Archived requests and native results](studies/repair)

In the [two-turn study](studies/context-search/cegis.md), a local model gained no held-out passes in any of the four arms on either panel. On one Qwen draft, the regression guard rejected both proposals because they broke public checks, preserving 12 hidden cells that the unguarded revision lost.

## Replay the evidence

With Python alone, run `python lab.py probe verify` to reconstruct the search results and deletion proofs from recorded Power BI responses.

| Offline command | What it verifies |
|---|---|
| `python lab.py replay` | Context search, six model settings, one-turn repairs, single-store deletions and closing balances |
| `python studies/context-search/cegis_repair.py replay` | Both two-turn repair panels, the public lock and held-out cell transitions |
| `python lab.py minimize` | [Three original deletion certificates](studies/minimization/README.md), including a 28-transaction comparison with sequential deletion |

| Study | Paper files | Explore |
|---|---|---|
| **v3.0.1 release** · Searching for Counterexamples to DAX Measures | [PDF](studies/papers/en/context-search.pdf) · [Markdown](studies/papers/en/context-search.md) | [Offline context lab](docs/context-search.html) · [Audit your own measure](docs/README.md#audit-a-measure-on-your-own-schema) |
| **v2.1.0 release** · Six Checks for a DAX Measure | [PDF](studies/papers/en/dax-counterexample-lab.pdf) · [Markdown](studies/papers/en/dax-counterexample-lab.md) | [Three transactions](docs/index.html) · [Release archive](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0) |

For a walkthrough of the recorded failure and a guide to the [source layout](docs/README.md#source-map), see the [command guide](docs/README.md).
