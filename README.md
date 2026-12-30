# DAX Counterexample Lab

In a Power BI report, Cedar has one returning buyer and Juniper has none. A measure written by GPT-4.1 mini gets every daily count and both store subtotals right. **The grand total says zero.** [Try removing one of the three transactions](https://brandon672.github.io/dax-counterexamples/) and see which changes make zero the right answer.

## Why check a measure across filters?

When a large language model (LLM) writes DAX for a single store, the formula can appear to work because each row in the matrix supplies the store name. As soon as a slicer adds a second store or the matrix requests a total, Power BI evaluates the expression again, and that assumption can fail silently.

Even without a trusted formula to compare against, the analyst may know that selecting an idle store should leave the buyer count unchanged. **Metamorphic testing** turns that expectation into a check by comparing the same measure under two related filters, without a reference answer.

[Context Search Lab](https://brandon672.github.io/dax-counterexamples/context-search.html) · [v3.0 paper (PDF)](https://brandon672.github.io/dax-counterexamples/context-search.pdf) · [Download v3.1.0](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.1.0) (2026-12-24) · [中文上手指南](docs/README.md#中文上手指南)

## Check your own measure

From the repository root, start the local workbench with Python 3.11 or later.

```console
python lab.py studio
```

Open the printed address and choose **Context Probe**. If you don't have Power BI Desktop, **Preview recorded run** lets you inspect a support billing example, switch filters and see why each surviving row matters. You can also try **Retail sales** and edit the DAX to see the static diagnosis change.

### Import a Power BI model

1. In **Context Probe**, choose **Custom schema** and then **Upload model** to open a Power BI template (`.pbit`), Tabular Editor's `model.bim` or a schema JSON file. If you have a `.pbix`, [export a template first](docs/README.md#import-a-power-bi-model).
2. Select an imported measure or paste a definition such as `Store Revenue = SUM ( Sales[Amount] )`. Review the inferred relationships and sample values, since Studio tests a synthetic ledger without querying your data source.
3. Under **Business rules**, choose where each rule holds. Closing inventory, for example, adds across warehouses on a given day, but summing successive balances can count the same stock twice. The **Inventory** template limits **Additive totals** to **Entity only** (`additive_partition@entity`), while a rule without a suffix applies to both axes.
4. On Windows with Power BI Desktop, choose **Run native search**. If the measure violates a rule, the report shows the filters and values side by side, with a ledger reduced to the rows needed to reproduce the failure.

For a terminal workflow, suppose your report contains a measure called `Cash Received`. Replace the file and measure names as needed, then review `model.json` before the last command. Only that last step needs Power BI.

```console
python lab.py probe --from-model report.pbit --list-measures
python lab.py probe --from-model report.pbit --model-report runs/dependencies.json
python lab.py probe --from-model report.pbit --init-schema model.json --extract-measure "Cash Received" --measure-out cash.dax
python lab.py probe --schema model.json --formula cash.dax
```

If you don’t have a template, start with [CSV or JSON](docs/README.md#create-a-model-file) or generate a sample schema with `python lab.py probe --init-schema model.json`. To try a complete example without preparing a model, run the support billing check on Windows.

```console
python lab.py probe --schema examples/custom-schema/model.json --formula examples/custom-schema/measure.dax --budget 8
```

## From a measure to a counterexample

The analyzer uses the structure of the DAX expression and the model relationships to decide which filters to try first. As Tabular returns values, the scheduler adjusts the next choice. If the regular probes find no violation, four built-in tasks also offer exhaustive checks over small ledgers, grouping cases that differ only by an allowed renaming.

```mermaid
flowchart LR
    accTitle: DAX filter context search
    accDescr: A model, a measure and rules scoped by axis guide adaptive probes. Four built-in tasks also support bounded enumeration. A violation is reduced and saved for offline replay.
    schema[".pbit / .bim<br/>CSV / JSON schema"] --> prior["Task-agnostic<br/>AST risk priors"]
    dax["DAX measure"] --> prior
    rules["Axis-scoped<br/>business rules"] --> probe["Online adaptive<br/>Tabular probes"]
    prior --> probe
    probe --> reduce["Joint multi-axis<br/>ddmin"]
    probe -.->|Optional| bounded["Small-scope<br/>symmetry enumeration"]
    bounded --> reduce
    reduce --> proof["1-minimal witness<br/>Offline replay ZIP"]
```

Open the HTML report in `runs/` and expand the deletion certificate. A witness is **1-minimal** when removing any one remaining row or filter member either eliminates the contradiction or breaks a precondition of the test. A colleague can [replay the ZIP](docs/README.md#inspect-a-recorded-failure) without Power BI or access to your original report.

## Why the total stays at zero

For the [three-row example](docs/index.html#witness), count anyone who bought between January 28 and 30, 2026 and had already made a purchase before that window opened.

| Line | Store | Date | Purchase |
|---:|---|---|---|
| 2 | Cedar | Jan 25 | J buys before the reporting period. |
| 3 | Juniper | Jan 28 | A buys during the period. |
| 10 | Cedar | Jan 30 | J buys again during the period. |

At Cedar, J qualifies as a returning buyer. At Juniper, A has no earlier purchase. The GPT-4.1 mini draft gets both subtotals right because `SELECTEDVALUE(E[Entity])` identifies a single store in each row. At the total it returns BLANK, so the formula looks for current purchases with a blank store identifier.

[Remove line 3](https://brandon672.github.io/dax-counterexamples/) and watch the total. Although Juniper now has no sales, its name remains in the store dimension and the total still reads zero. Removing line 2 or line 10 instead breaks J's purchase history, so zero becomes correct.

## Six settings, ten business questions

A reviewer who can check six cells has a choice. Spending the entire budget on daily values covers every store-day, while trading three of those checks for two subtotals and a grand total tests how the measure behaves at a different level. On the returning-buyer question, the mixed screen caught the missing buyer but skipped a daily cell where Qwen returned BLANK for zero.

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
| **v3.1.0 release** · Searching for Counterexamples to DAX Measures | [PDF](studies/papers/en/context-search.pdf) · [Markdown](studies/papers/en/context-search.md) | [Offline context lab](docs/context-search.html) · [Audit your own measure](docs/README.md#audit-a-measure-on-your-own-schema) |
| **v2.1.0 release** · Six Checks for a DAX Measure | [PDF](studies/papers/en/dax-counterexample-lab.pdf) · [Markdown](studies/papers/en/dax-counterexample-lab.md) | [Three transactions](docs/index.html) · [Release archive](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0) |

For a walkthrough of the recorded failure and a guide to the [source layout](docs/README.md#source-map), see the [command guide](docs/README.md).
