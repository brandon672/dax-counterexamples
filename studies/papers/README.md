# Research papers

Start with [When a DAX Total Looks Plausible](https://brandon672.github.io/dax-counterexamples/semantic-audit.pdf). The first report measures what a reviewer can miss with six cells. The second searches across related contexts and reduces a failure to its essential inputs. The third asks how much of that work a simpler check could have done, and where a real matrix adds information.

| Version | English paper | Files |
|---|---|---|
| [v3.2.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.2.0) · 2026-12-31 | **When a DAX Total Looks Plausible** | [PDF](en/semantic-audit.pdf) · [Markdown](en/semantic-audit.md) |
| [v3.1.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.1.0) · 2026-12-24 | Searching for Counterexamples to DAX Measures | [PDF](en/context-search.pdf) · [Markdown](en/context-search.md) |
| v2.1.0 release | Six Checks for a DAX Measure | [PDF](en/dax-counterexample-lab.pdf) · [Markdown](en/dax-counterexample-lab.md) |

## When a DAX Total Looks Plausible

The new report compares scalar contracts with cross-filter relations on archived drafts. It separately studies generated inputs and real matrix queries on constructed controls. The [registered external census](../external-validation/README.md) stopped before detection. No estimates of field accuracy or developer productivity follow from these results.

Run `python studies/papers/semantic_audit.py --replay` from the source root to verify the evidence and manuscript offline. For individual checks, use the commands below.

```console
python -B studies/context-generalization/reassess.py --check
python -B studies/context-generalization/conditions/compare_inputs.py --check
python -B studies/context-generalization/matrix/compare_shapes.py --check
python -B studies/context-generalization/fidelity/verify_models.py --check
python -B studies/external-validation/census.py --check
python -B studies/papers/semantic_audit.py
```

The last check rebuilds the empirical tables and abstract, matches the DAX listing to the native recording, and compares all nine pages of printed text and links with the manuscript. Use `--tables` to inspect the computed rows. To typeset the paper and its Pages copy, use `python studies/papers/render_audit.py` with the same fonts and ReportLab described below.

[Developer pilot design](../developer-study/README.md) · [Recorded matrix example](../context-generalization/matrix/scope-double.html)

## Searching for Counterexamples to DAX Measures

An analyst who asks a model to write a measure may already know that adding an idle store should leave a customer count unchanged. That expectation gives the reviewer a test even when nobody can supply the correct count. The [v3.0 paper (PDF)](https://brandon672.github.io/dax-counterexamples/context-search.pdf) compares four ways to schedule such tests on the same synthetic inputs. When every schedule misses a fault, the paper examines whether exhaustive checks on smaller ledgers expose it. A four-arm, two-turn repair experiment then tests what happens when a model sees the reduced examples.

The [online context lab](https://brandon672.github.io/dax-counterexamples/context-search.html) and its [offline copy](../../docs/context-search.html) let you switch between filter selections and inspect the effect of each deletion.

With Python 3.11 or later, the following commands verify the paper, replay the search and reconstruct both repair panels offline from the repository root.

```console
python studies/papers/check_context.py
python lab.py probe verify
python studies/context-search/cegis_repair.py replay
```

The [search protocol](../context-search/README.md) describes how the probes were chosen, and the [repair protocol](../context-search/cegis.md) explains which failures the model could see. For a measure of your own, the [custom schema example](../../docs/README.md#audit-a-measure-on-your-own-schema) shows how to specify the relevant rules.

Because the checker pins hashes only for the evidence archives, the prose can change without a new checksum. The checker reconstructs all seven tables and checks the figures cited in the surrounding text. It compares both DAX listings in the manuscript and the nine-page PDF with the archived GPT-4.1 mini responses, then verifies the printed title, author, tables, figures and citation URLs. The Pages copy must match the paper PDF byte for byte. To inspect the derived rows, use `python studies/papers/check_context.py --tables`.

Only typesetting requires ReportLab 4.4.9 and the Georgia, Segoe UI and Consolas fonts. The renderer looks in the Windows fonts directory by default, with `--fonts` available for another installation.

After editing, run `python studies/papers/render_context.py --out studies/papers/en/context-search.pdf` and review the changed passages and page layout. Because the checker verifies selected claims and code listings, an outdated sentence elsewhere in the PDF could still pass. Once the PDF reads correctly, copy it to `docs/context-search.pdf` and rerun the checker.

## Six Checks for a DAX Measure

The [v2.1.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0) asks which daily observations a reviewer can afford to trade for totals when only six cells can be checked against known answers. We evaluated sixty draft measures under both allocations in Power BI, then reduced one incorrect company total to three transactions. [Interactive example](https://brandon672.github.io/dax-counterexamples/)

For seven drafts, we compared two forms of feedback by scoring each model’s single revision per condition on held-out ledgers. Studies of closing balances, date axes, missing reports and zero replacement illustrate how the business interpretation can change a verdict.

The [six-setting study](../cross-model/README.md) documents the inputs and outcomes, while the [row-deletion certificates](../minimization/README.md) explain why each remaining transaction matters. With a local Chromium-based browser installed, you can rebuild the PDF from the repository root using `python src/paper_render.py studies/papers/en/dax-counterexample-lab.md`.

## Earlier reports

For readers tracing a result back to its original study, the archive pairs four earlier English reports with their Chinese editions.

| Study | English report | Chinese report |
| --- | --- | --- |
| Closing balances | [PDF](archive/en/closing-balances.pdf) · [Markdown](archive/en/closing-balances.md) | [PDF](archive/zh-CN/ACCOUNT-BALANCE.pdf) · [Markdown](archive/zh-CN/ACCOUNT-BALANCE.md) |
| Six-cell audit | [PDF](archive/en/six-cell-audit.pdf) · [Markdown](archive/en/six-cell-audit.md) | [PDF](archive/zh-CN/ROLLUP-TRANSFER.pdf) · [Markdown](archive/zh-CN/ROLLUP-TRANSFER.md) |
| Date-axis study | [PDF](archive/en/date-axis-study.pdf) · [Markdown](archive/en/date-axis-study.md) | [PDF](archive/zh-CN/MATRIX-STUDY.pdf) · [Markdown](archive/zh-CN/MATRIX-STUDY.md) |
| Twelve-task benchmark | [PDF](archive/en/benchmark-study.pdf) · [Markdown](archive/en/benchmark-study.md) | [PDF](archive/zh-CN/STUDY.pdf) · [Markdown](archive/zh-CN/STUDY.md) |
