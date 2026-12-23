# Research papers

| Version | English paper | Files |
|---|---|---|
| [v3.0.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v3.0.0) | Searching for Counterexamples to DAX Measures | [PDF](en/context-search.pdf) · [Markdown](en/context-search.md) |
| v2.1.0 release | Six Checks for a DAX Measure | [PDF](en/dax-counterexample-lab.pdf) · [Markdown](en/dax-counterexample-lab.md) |

## Searching for Counterexamples to DAX Measures

The [v3.0 paper (PDF)](https://brandon672.github.io/dax-counterexamples/context-search.pdf) asks how far a reviewer can get without a trusted answer. It compares four schedules on the same synthetic probes, examines the failures exposed only by a bounded search and follows reduced counterexamples into a four-arm, two-turn repair study. Inspect the recorded violations and deletion checks in the [online context lab](https://brandon672.github.io/dax-counterexamples/context-search.html) or open the [offline copy](../../docs/context-search.html).

Run these commands from the repository root with Python 3.11 or later to verify the paper, replay the search and reconstruct both repair panels offline.

```console
python studies/papers/check_context.py
python lab.py probe verify
python studies/context-search/cegis_repair.py replay
```

See the [search protocol](../context-search/README.md), [repair protocol](../context-search/cegis.md) and [custom schema example](../../docs/README.md#audit-a-measure-on-your-own-schema) for the scope of each result.

The checker reads the pinned six-setting, search and repair archives. It reconstructs all seven Markdown tables, checks the examples and verifies a digest of the reviewed source and PDF together. The Pages PDF must match byte for byte. Use `python studies/papers/check_context.py --tables` to inspect the derived rows.

To typeset a separate copy, run `python studies/papers/render_context.py --out context-preview.pdf` with ReportLab 4.4.9 and the Georgia, Segoe UI and Consolas fonts. The renderer defaults to the Windows fonts directory and accepts `--fonts` for another installation. The PDF plots the values in Table 4. Rendering is optional for replay. A new edition requires a fresh layout review before updating the paired digest.

## Six Checks for a DAX Measure

The [v2.1.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v2.1.0) follows sixty draft measures through native evaluation, two six-cell screens and the reduction of a wrong company total to three transactions. The paired repair study follows seven drafts through one round of feedback and a fresh held-out evaluation. The paper also covers closing balances, date axes, missing reports and zero replacement. [Interactive example](https://brandon672.github.io/dax-counterexamples/)

To rebuild the PDF from the repository root, use `python src/paper_render.py studies/papers/en/dax-counterexample-lab.md` with a local Chromium-based browser. The [six-setting study](../cross-model/README.md) and [row-deletion certificates](../minimization/README.md) document the inputs and recorded outcomes.

## Earlier reports

The four earlier English reports and their original Chinese editions are retained as historical reading copies.

| Study | English report | Chinese report |
| --- | --- | --- |
| Closing balances | [PDF](archive/en/closing-balances.pdf) · [Markdown](archive/en/closing-balances.md) | [PDF](archive/zh-CN/ACCOUNT-BALANCE.pdf) · [Markdown](archive/zh-CN/ACCOUNT-BALANCE.md) |
| Six-cell audit | [PDF](archive/en/six-cell-audit.pdf) · [Markdown](archive/en/six-cell-audit.md) | [PDF](archive/zh-CN/ROLLUP-TRANSFER.pdf) · [Markdown](archive/zh-CN/ROLLUP-TRANSFER.md) |
| Date-axis study | [PDF](archive/en/date-axis-study.pdf) · [Markdown](archive/en/date-axis-study.md) | [PDF](archive/zh-CN/MATRIX-STUDY.pdf) · [Markdown](archive/zh-CN/MATRIX-STUDY.md) |
| Twelve-task benchmark | [PDF](archive/en/benchmark-study.pdf) · [Markdown](archive/en/benchmark-study.md) | [PDF](archive/zh-CN/STUDY.pdf) · [Markdown](archive/zh-CN/STUDY.md) |
