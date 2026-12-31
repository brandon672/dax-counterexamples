# Run the lab

**v3.2.0** · [When a DAX Total Looks Plausible](semantic-audit.pdf) · [Step through a recorded failure](context-search.html#walkthrough) · [Model eligibility example](index.html#eligibility)

Open the HTML files directly from your checkout. In the walkthrough, move from the first failure to the final ledger and inspect the five remaining deletion checks. This idle-store comparison reduces 15 sales to 2. The three-row example on the home page uses a different ledger and preserves a different failure at the grand total.

[Import a model](#import-a-power-bi-model) · [中文上手指南](#中文上手指南) · [Online context lab](https://brandon672.github.io/dax-counterexamples/context-search.html) · [Three research reports](../studies/papers/README.md) · [v3.2.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.2.0) · 2026-12-31

To check the latest report from its archived observations, run `python studies/papers/semantic_audit.py --replay` from the source directory. This works in the extracted ZIP without Git or Power BI.

[Studio](#audit-a-measure-on-your-own-schema) accepts a measure straight from the Power BI formula bar. If you're reviewing a colleague's check on a machine without Power BI, ask for the evidence ZIP and [replay it locally](#inspect-a-recorded-failure) to inspect the same results. You can also open a Power BI template, select a measure and decide which rules apply across stores, dates or both.

For a first look, open [the local context lab](context-search.html) in your browser and select **Witnesses**. On task 07, choose the GPT-4.1 mini draft and add an idle store to the filter. Although the same sale remains visible, the buyer count drops from one to zero because `SELECTEDVALUE` can no longer identify a single store.

Run the commands below from the repository root with Python 3.11 or later, substituting `py -3` for `python` on Windows if you prefer. Offline replay uses the standard library on Windows, macOS and Linux, whereas a fresh evaluation needs Windows x64, Windows PowerShell and Power BI Desktop.

## Audit a measure on your own schema

```console
python lab.py studio
```

Open the local address printed in your terminal and select **Context Probe**. If you want to see the results before setting up a model, [preview the recorded billing check](#inspect-a-recorded-failure). Under **Custom schema**, each template pairs an editable model with a faulty measure, so you can trace a failure back to the expression before substituting your own.

| Template | First check |
|---|---|
| **Retail sales** | Add a store with no sales. Does the revenue disappear? |
| **Support billing** | Combine two teams' work logs and credits. Do their net minutes add up? |
| **Inventory** | Extend the calendar to an idle day, then test whether warehouse balances add up on a single date. |

Try **Retail sales** first. In the default example, `HASONEVALUE` sends the formula down a different branch as soon as a second store enters the filter.

```dax
Store Revenue =
IF ( HASONEVALUE ( Stores[Store] ), SUM ( Sales[Amount] ), 0 )
```

While you edit, the static preview points out which parts of the formula depend on a single store, even on machines without Power BI. When the local engine is available, choose **Run native search** and compare the two results in the report below the editor. With the default seed, store A contributes 60 but adding store E to the selection drops revenue to 0 even though E contributes no transactions. Replace the formula with `Store Revenue = SUM ( Sales[Amount] )` and run the check again. The revised measure passed all five default probes in our run.

Studio accepts a full `Measure = expression`, a bare expression or a single definition such as `DEFINE MEASURE 'Work Logs'[Net Minutes] = SUM('Work Logs'[Minutes])`. Because `[Flag] = 0` looks like a definition at the start of an input, write `([Flag] = 0)` when you mean a comparison.

You can paste your own JSON or choose **Upload model**. While the page stays open, switching between **Imported** and a starter template preserves your edits. Under **Business rules**, pick **Both axes**, **Entity only** or **Date only** for each property your measure should satisfy. Studio keeps the selectors and the [JSON contract](#json-contract) in sync, whichever you edit.

Before closing Studio, use **Save HTML** for a readable report or **Save evidence ZIP** to give a colleague a copy they can replay. Check both files for model details before sharing.

### Import a Power BI model

If you have a `.pbix`, open it in Power BI Desktop and choose **File → Export → [Power BI template](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-templates)**. In Studio, choose **Upload model** and select the resulting `.pbit` or a Tabular Editor `model.bim`. A single measure opens automatically. If the model contains several, choose one under **Imported measure**. Studio reads the definition locally, without running Power Query or connecting to a data source.

For example, if the report contains a measure called `Cash Received`, the following commands list its measures, save an editable draft and check the extracted DAX. Only the last command requires Power BI.

```sh
python lab.py probe --from-model report.pbit --list-measures
python lab.py probe --from-model report.pbit --init-schema cash.json --extract-measure "Cash Received" --measure-out cash.dax
python lab.py probe --schema cash.json --formula cash.dax
```

The importer looks for one to four fact tables that share an entity dimension and a calendar. It keeps inactive roles such as payment date alongside order date, while automatic date tables and unrelated calculations drop out. If the calendar joins on an integer `DateKey`, the lab generates `YYYYMMDD` keys and filters the calendar through its `dateTime` column. You can still extract a measure without `--init-schema` when the model has no suitable star.

The model tells us which tables connect, but it cannot tell us whether the measure should add across stores or dates. An import starts with the idle-member rule on both axes, so review **Business rules** alongside the selected fields, relationship directions and sample values.

Select a target before testing a chain of measures. The targeted export keeps the supporting measures in their original tables, so calling one inside an iterator still triggers context transition. It preserves fixed-point amounts to four decimal places. A generic draft can still approximate these amounts as doubles. Integer entity keys use synthetic labels for joins, and a direct numeric dependency on such a key prevents reconstruction. The file size limit is 16 MiB, with the same limit applied separately to the uncompressed `DataModelSchema` entry.

### Inspect dependencies and measure coverage

Studio shows direct and indirect dependencies, retained relationships and any blockers under the imported measure. An unsupported target is available for inspection only. A count of measures with resolvable names says little about whether their inputs exercise the intended rules, so the [development comparison](../studies/context-generalization/fidelity/README.md) reports these stages separately.

```sh
python lab.py probe --from-model model.bim --model-report runs/graph.json
python lab.py probe --from-model model.bim --audit-model runs/audit.zip --rules rules.json --model-report runs/observed.json
python lab.py probe --replay-model runs/audit.zip
```

Only the second command starts local Tabular. For a measure that should agree across equivalent slicer and matrix views, put `{"Cash Received": "grouping_invariance"}` in `rules.json`. Use exact names. Targets omitted from the file receive execution checks only. Omit `--rules` for an execution census without business verdicts. The ZIP includes DAX bodies and model identifiers for offline reconstruction, so keep it private when working with a confidential model. It excludes source partitions, connection settings and report data.

### Create a model file

To work from a text editor or reuse a measure in a script, save your DAX as `measure.dax` in UTF-8 and choose one of these starting points.

```sh
python lab.py probe --init-schema model.json
python lab.py probe --init-schema stock.json --template inventory
python lab.py probe --init-schema shop.json --from-csv Sales=sales.csv Returns=returns.csv
```

The default template is `retail`. For a service desk or a warehouse, switch to `--template support` or `--template inventory` to get a model and an example measure for that business. Existing model files stay untouched.

Once you've copied the printed example into `measure.dax`, run `python lab.py probe --schema model.json --formula measure.dax` to reproduce the retail check outside Studio. When you omit both output flags on a live `--schema` run, the lab saves a timestamped ZIP and HTML report under `runs/`.

The CSV option reads up to 100 rows from each of one to four comma-separated UTF-8 files, using the first table to host the measure. It retains column names and generates sample values. Check which columns the initializer chose for row keys and entities, since it creates synthetic columns whenever it cannot identify a suitable key or axis. Because the first detected date column becomes active and the others start inactive, a CSV with order date first can put receipts in the wrong month.

Use ISO dates (`YYYY-MM-DD`) and replace placeholder status codes with the values your formula tests. A CSV draft assumes that adding an idle member changes nothing, so [review the rules](#json-contract) before trusting that assumption.

### Inspect a recorded failure

In Studio, choose **Preview recorded run** to inspect a verified example even when **Run native search** is unavailable. The preview always uses the bundled support billing ZIP, so it leaves your current formula and model untouched.

In the [support model](../examples/custom-schema/model.json), an invoice should include every team's logged minutes less its credits. The [measure](../examples/custom-schema/measure.dax) averages team balances. Run the first command anywhere to replay the recording, or the second to check the formula on a local Power BI engine.

```sh
python lab.py probe --replay-custom examples/custom-schema/sample.zip --html runs/support.html
python lab.py probe --schema examples/custom-schema/model.json --formula examples/custom-schema/measure.dax --budget 8 --out runs/support.zip --html runs/support-live.html
```

Open `runs/support.html` and switch between A, B and their union. The first group contains two teams and returns 37 minutes, while the remaining team accounts for 27 minutes on its own. Those figures imply 64 minutes in total. The measure returns 33⅔ instead. Because a billing total must equal the sum of its disjoint parts, you can flag the contradiction before working out which individual numbers are wrong.

Expand **1-minimal certificate** to inspect the four fact rows, three selected teams and one date that remain. All eight single deletions fail before execution because each would empty a required selection or leave a group without rows in one of the two facts.

You can reuse `--out` and `--html` when rerunning a check, since the lab replaces each file atomically and protects the repository's `studies/` directory. Choose new filenames to compare revisions.

The recorded sample uses a 2034 calendar. If you run the live command alongside it, the same example uses synthetic dates in 2025 because replay preserves the calendar in the original ZIP.

### JSON contract

Use `--schema` for your own model or `--task` for a built-in indicator. The [example JSON](../examples/custom-schema/model.json) illustrates how all seven fields fit in one UTF-8 object of up to 32 KiB, including the optional settings for axis names and sample values.

| Field | Contract |
|---|---|
| `schema` | Map table names to column names and types. Use `string`, `dateTime`, `int64` or `double`. Supply two dimension tables and one to four facts, up to 24 columns per table. |
| `axes` | Optional. Map `entity` and `date` to two-element arrays of table and column names. Defaults are `E[Entity]` (string) and `D[Date]` (dateTime). |
| `measure_table`, `keys` | Name the measure's fact table. Map each fact to its unique generated `int64` row ID. |
| `relationships` | Each entry names `fromTable`, `fromColumn` (fact), `toTable`, `toColumn` (dimension key). All calendar links use either the date axis itself or one shared `int64` key. Each fact needs one active link to each axis. Additional roles can set `active` to `false`. The default `direction` is `oneDirection` from dimension to fact. A single-fact model may have one active `bothDirections` link. |
| `domains` | Optional. Give each non-key fact field a list of 1–32 sample values of its type, including `null` if appropriate. Use ISO dates. The generator fills unspecified fields and constructs all keys. |
| `axioms` | List each selected law once. A bare name covers both axes. Append `@entity` or `@date` to limit its scope. |

| Rule | Use it when the business definition requires this property |
|---|---|
| `idle_member_invariance` | Adding a dimension member absent from every related fact column leaves the value unchanged, including BLANK. |
| `additive_partition` | The value over two disjoint parts equals the sum of their values. |
| `non_negative_subadditivity` | Counts are nonnegative integers, empty populations count as zero and the union lies between the larger count and the sum. |
| `convex_combination_bounds` | The combined value lies between the two part values. For ratios or means, check that both weights are positive. |

In **Inventory**, a warehouse with no stock records or an extra day without a count should leave the balance unchanged. The template therefore sets **Idle members** to **Both axes**. Because Monday's units may still be in stock on Tuesday, **Additive totals** applies to **Entity only**, comparing warehouses on the same date. The corresponding `axioms` list is `["idle_member_invariance", "additive_partition@entity"]`.

For sums and means, the generator checks that both parts have visible rows in every fact table before it asks the engine for a result. Check that the rows qualify under your business rules, since a visible row can still carry zero weight and BLANK fails the numeric partition test.

The adaptive search draws from 72 synthetic cases per custom seed, using the formula's structure and earlier observations to choose the next probe. A probe can cover several cells. If a rule fails before the budget runs out, the search stops and the reducer checks how many rows and filter selections the failure actually needs. The final certificate lists each remaining deletion.

Only built-in tasks 01, 03, 04 and 07 support bounded checks. To try a one-row bound, run `python lab.py probe --task 03 --formula examples/empty-paid-set.dax --budget 1 --bounded 1` on Windows with Power BI Desktop. Although the first probe passes, the bounded check finds a ledger where adding one voided sale changes the paying-customer count from zero to BLANK.

## 中文上手指南

**先看两次不同的排错。** 在[三笔交易](index.html#witness)里试删一笔，弄清楚为什么有一家店没顾客，总计仍然算错。再打开[缩减回放](context-search.html#walkthrough)，看同一条公式在另一份账本上如何从 15 笔缩到 2 笔。加选一家没有交易的店，顾客数却变了。点到最后还能查看删掉任意一个剩余条件会发生什么。

如果你想检查自己的模型，先用下方命令导出依赖报告。读到了公式不代表原模型的筛选路径也能重建。[工业计划模型](index.html#eligibility)就有多种合理的分组方式，工具无法代替业务人员决定测哪一组。遇到这种情形，先确认业务维度和关系。手动指定的新模型只能验证这组假设。

```console
python lab.py probe --from-model report.pbit --model-report runs/dependencies.json
```

下载 v3.2.0 源码包后，在解压出的项目根目录运行 `python lab.py studio`，打开终端显示的本机网址，进入 **Context Probe**。这里可以看录制样例，也可以导入自己的模型，分别设置门店和日期上的检查规则。要离线复核最新研究报告，运行 `python studies/papers/semantic_audit.py --replay`。

**先看一次实测。** 即使电脑没装 Power BI，也能点 **Preview recorded run**，对照客服计费案例中的 A 组、B 组和两组合计。两组分别报了 37 分钟和 27 分钟，合计应为 64 分钟，公式却给出了 33⅔ 分钟。展开 **1-minimal certificate**，可以逐项查看为什么不能再删一行记录或一个筛选项。这里回放的是随项目保存的样例，编辑器里的公式不会被执行或覆盖。

**换成自己的报表。** 如果手里只有 `.pbix`，先在 Power BI Desktop 的“文件 → 导出”中选“Power BI 模板”，生成 `.pbit`。在 **Custom schema** 下点 **Upload model**，选这份模板或 Tabular Editor 导出的 `model.bim`。若有多条度量值，从 **Imported measure** 选一条即可。工具只在本机读取模型定义，再用模拟数据试算。检查导入提示时，尤其要看公式引用的字段是否保留，以及日期筛选究竟沿着下单日还是收款日生效。

**按业务口径选规则。** 比如核对期末库存，同一天各仓库的结存应该能加起来，但昨天和今天的库存里可能有同一批货。在 **Business rules** 中把 **Additive totals** 设为 **Entity only**，工具就只按仓库拆分验算。如果增加空仓库或没有盘点记录的日期都不应影响结存，再把 **Idle members** 设为 **Both axes**。这正是 **Inventory** 模板的设置。勾选结果会写进 **Schema JSON**，手改 JSON 后控件也会跟着变。

模型导入和静态检查只需 Python 3.11 或更高版本。要用 **Run native search** 试算自己的公式，电脑还需要 64 位 Windows、Windows PowerShell 和 Power BI Desktop。想在命令行中提取公式，参见[模型导入示例](#import-a-power-bi-model)。同事发来的证据包也能[离线复核](#inspect-a-recorded-failure)，把命令中 `--replay-custom` 后面的样例路径换成收到的 ZIP 文件路径即可。

## Replay the research

For the [new technical report](semantic-audit.pdf), run the [six offline checks](../studies/papers/README.md#when-a-dax-total-looks-plausible). To inspect a single grouped result without installing Tabular, run the command below and open `runs/subtotal.html`. Compare the scope flags, visible rows and outputs, then expand the single-deletion checks.

```console
python lab.py probe --replay-custom studies/context-generalization/matrix/subtotal.zip --html runs/subtotal.html
```

In **Matrix comparisons**, enable grouping equality only if the same effective population should have the same value across views. For intentionally level-dependent ranks or shares, leave it off. A quiet run also deserves a check of the qualifying input counts. Constant output can be correct when the declared domain excludes every qualifying status.

| Command | What you get |
|---|---|
| `python lab.py replay` | The context study, scores for 60 first drafts and 14 revisions, single-store deletions and the original closing-balance report. |
| `python lab.py probe verify` | [Context study](../studies/context-search/README.md) · Rebuild the four search policies and verify bounded checks and deletion proofs. |
| `python studies/context-search/cegis_repair.py replay` | The [two-turn repair study](../studies/context-search/cegis.md), including the public regression guard and held-out scores. |
| `python lab.py minimize` | The recorded ddmin searches, their native results and a single-deletion check for every remaining row. |
| `python lab.py studio` | In **Context Probe**, choose a built-in task, upload a `.pbit`, `.bim` or schema JSON file, or preview the recorded billing example. |
| `python lab.py bench list` | The twelve tasks in the original benchmark, with their identifiers for use with `bench prompt` and `bench check`. |

### Reproduce the v3.0 research report

For [Searching for Counterexamples to DAX Measures](context-search.pdf), `python studies/papers/check_context.py` compares the [manuscript](../studies/papers/en/context-search.md) and printed tables with the archived results. It also matches the two DAX listings to the original model responses. To inspect the numbers behind the figures, rebuild the self-contained report and its five JSON tables.

```console
python lab.py probe replay --html runs/context-search.html --out runs/context-tables
```

Choose a fresh directory for the tables, since only the HTML export can replace an earlier file. You can open `runs/context-search.html` offline or compare it byte for byte with the [checked-in page](context-search.html), as the replay workflow does.

| Question | Offline command |
|---|---|
| Which rules apply to each of the [ten indicators](../studies/context-search/README.md#axiom-calibration-across-ten-indicators)? | `python lab.py probe axioms` |
| Which [684 cases](../studies/context-search/README.md#unranked-scenario-pool) were available before scheduling? | `python lab.py probe pool` |
| Can I reproduce the [four-policy comparison](../studies/context-search/budgets.md)? | `python lab.py probe search --check` |
| Which [bounded checks and deletion proofs](../studies/context-search/README.md#joint-reduction-and-bounded-verification) support a finding? | `python lab.py probe verify` |
| How did the earlier three-indicator pilot work? | `python lab.py probe replay --archive studies/context-search/pilot.zip` |

### Reproduce the v2.1.0 release paper

The two screens in [Six Checks for a DAX Measure](dax-counterexample-lab.pdf) spend the same budget on a matrix, but only one of them examines the grand total. Try removing a row from the [three-transaction demo](index.html#witness), then inspect the [v2.1.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0) if you need the original source.

| Offline command | Result |
|---|---|
| `python lab.py replay --cross-model` | Check the source digest, reconstruct requests and score native results against Python. The [bundle](../studies/cross-model/six-settings.zip) includes the ten-by-six comparison in `six-settings/comparison.md`. |
| `python lab.py minimize replay --case A` | Inspect the deletion certificate. The [reduction report](../studies/minimization/README.md) gives reasons and live timings for A, the larger ledger B and the closing balance C. |
| `python lab.py replay --repair` | Verify the seven paired repairs against frozen requests and held-out observations. |
| `python lab.py replay --single-store` | Rebuild the two one-store results from the [interactive ledger](https://brandon672.github.io/dax-counterexamples/). |
| `python lab.py replay --out runs/balance-review` | Write `REPORT.md`, `summary.json` and `controls.json` to a new directory. The closing-balance study also accepts historical `--native` and `--generations` inputs. |

## Check a new measure

The original benchmark compares a formula with known answers. Use `bench` when you want a cell-by-cell score, for example to decide which date should determine the month of a receipt.

```console
python lab.py bench prompt --task 04
python lab.py bench check --task 04 --formula examples/receipt-by-order.dax
python lab.py bench check --task 04 --formula examples/receipt-by-deposit.dax
```

A customer placed an order worth 80 in January. Payment arrived in February. Because the order date and receipt date fall in different months, the first measure assigns 80 to January while the second assigns zero. Across the [original checks](../examples/ledgers/README.md), the measures passed 8/30 and 30/30 cells respectively. Each live run saves its observed values and an HTML report.

## Generate new responses

Replay needs no model downloads. For fresh local responses on Windows x64 with a Vulkan GPU, set `DAXLAB_LLM_HOME` to a directory outside the repository. Run `python lab.py prepare_inference` to download the [pinned runtime and weights](../src/inference_manifest.json), then follow the generation instructions in the relevant study.

## Earlier studies

| Evidence | Offline reproduction |
|---|---|
| Twelve benchmark tasks, first attempts and repairs | `python lab.py bench reproduce --out runs/benchmark` |
| Six-cell screening transfer | `python studies/rollup-transfer/run_study.py replay --out runs/six-cell` |
| Date-axis study | `python studies/matrix-context/frozen/study.py replay --out runs/date-axis` |

For older collection commands and study-specific options, run `python lab.py tools` from the repository root. Run `python -m unittest discover -s tests -v` for the test suite, or `python -B tests/verify_checkout.py` to include the offline workflow in a clean checkout. Because the latter exports the current Git commit, it excludes uncommitted edits and requires a Git checkout. To include live integration tests, add `--native` on Windows with Power BI Desktop. Even when a check fails, the helper removes its temporary working tree and any reports written inside it.

[Contribution guide](../.github/CONTRIBUTING.md) · [Releases](https://github.com/brandon672/dax-counterexamples/releases)

## Source map

Start at [probe.py](../src/probe.py) for a CLI run. If a custom result surprises you, start by comparing the members computed in `probe_schema.py` with the ones Tabular returned to `context_external.py`.

| Responsibility | Entry points in `src/` | Where to look |
|---|---|---|
| Measure input and model | [dax_input.py](../src/dax_input.py), [pbi_import.py](../src/pbi_import.py), [probe_templates.py](../src/probe_templates.py), [probe_schema.py](../src/probe_schema.py) | Extract measures, project model metadata onto a star, validate axis scopes and compute which members survive filter propagation. |
| Native evaluation | [context_native.py](../src/context_native.py), [context_external.py](../src/context_external.py), [minimize_native.py](../src/minimize_native.py), [engine/](../src/engine/) | Build DAX projections for built-in or external tables, reuse a Tabular session and distinguish BLANK from an execution error. |
| Business rules and test cases | [context_axioms.py](../src/context_axioms.py), [context_scenarios.py](../src/context_scenarios.py), [probe_schema.py](../src/probe_schema.py) | Check relation preconditions, generate built-in pairs and partitions or construct them from a custom contract. |
| Search order | [context_risk.py](../src/context_risk.py), [context_policy.py](../src/context_policy.py), [context_search.py](../src/context_search.py) | Score structural risks, schedule the next probe and classify the observation. |
| Exhaustive checks and reduction | [context_bounded.py](../src/context_bounded.py), [bounded_native.py](../src/bounded_native.py), [context_reduce.py](../src/context_reduce.py), [ddmin.py](../src/ddmin.py) | Enumerate symmetry classes, evaluate small ledgers and verify each remaining deletion. |
| Study replay | [search_study.py](../src/search_study.py), [search_metrics.py](../src/search_metrics.py), [verification_study.py](../src/verification_study.py), [context_evidence.py](../src/context_evidence.py) | Reconstruct search orders, compute budget scores and verify the archived certificates. |
| Studio and offline reports | [studio.py](../src/studio.py), [studio_ui/](../src/studio_ui/), [probe_report.py](../src/probe_report.py), [context_lab.py](../src/context_lab.py) | Follow a local browser job, export one measure's results or rebuild the interactive study. |
