# DAX Counterexample Lab

A local workbench and reproducible study of errors in LLM-generated Power BI measures. Paste a DAX expression, run it on Microsoft's native Tabular engine, and inspect a failing ledger, its filter context, the expected value, and the observed value.

[中文说明](README.md) · [Short walkthrough](docs/media/studio-demo.gif) · [Downloadable offline report](docs/index.html) · [Research report (Chinese, PDF)](paper/STUDY.pdf)

![Native DAX workbench](docs/media/studio.png)

## Can a localized hint repair a failing measure?

The v1.2 paired study revisits 16 failing drafts. A generic notification produced one revision executable across all tested contexts. The rule-based strategy produced none; neither strategy solved a complete new ledger. Rules localized five of the original faults. Two additional prompts were written by Codex at the project initiator's request. [Interactive comparison](studies/feedback/compare.html) · [Results and protocol](studies/feedback/README.md)

## A scoring decision under review

Task 01 asks for a distinct customer count but leaves the empty-store display unspecified. The project initiator questioned a blanket zero requirement. Replaying the same 24 drafts under a rule that accepts BLANK for a genuinely empty transaction set changes held-out passes from 1 to 2. Three archived revisions also change classification; all three share the draft that would already pass. [Interactive case](docs/reviews/empty-store.html) · [Decision and evidence](docs/reviews/01-empty-store.md)

## Quick start

The project initiator also distinguished a confirmed zero-sales day from a store that has yet to report. A separate synthetic example tests both cases, including an incomplete store with some transactions already present. Run `python examples/daily_close.py` to replay its native DAX observations.

Open `docs/index.html` directly in a browser. To rebuild the report and all manuscript tables from recorded responses and real engine observations, run the following with Python 3.11 or newer. These operations use only the standard library.

```console
python bench.py reproduce --out runs/rebuilt
python -m unittest discover -s tests -v
```

With 64-bit Windows PowerShell 5.1 and Power BI Desktop installed:

```powershell
python studio.py
python bench.py check --task 01 --formula examples/store-sum.dax
python bench.py verify
```

The studio prints its local URL. Exit 1 from `check` indicates a detected discrepancy or formula error. `verify` reruns every archived formula against the engine. Set `PBI_DESKTOP_BIN` if the Desktop installation is in a custom location.

## Experiment

The benchmark covers 12 Chinese-language contracts across distinct customers, receipts, margins and refunds. Two pinned Q4_K_M instruction models produced 24 drafts. Development cases determine repair eligibility. For executable numerical discrepancies we compare plain expected/actual feedback, a random failing ledger, and a compact failing ledger. Each arm gets one fresh generation. Candidates with only compilation, execution or extraction errors get a separate diagnostic arm. Two held-out ledgers per task reuse the task's filter templates; their transactions and results are withheld during generation and repair.

One of the 24 drafts passed all held-out checks. Seven drafts with numerical discrepancies received the three feedback variants, and 16 received execution-failure notifications. None of the 37 revisions passed every held-out check. Cell-level changes and the paired outcomes are reported separately in the manuscript.

Every reference cell must agree across two independently written implementations: a Python calculation over the business transactions and a gold DAX expression executed by the native engine. The raw inputs, responses, hashes, decoding settings, engine records and paired results ship with the release. The small task suite and one sample per model/task support descriptive study results. The paper includes an exclusion analysis for an ambiguous empty-store display requirement.

To run from weights, select an external cache directory, prepare the pinned assets, then run `python bench.py experiment --work-dir runs/new-records --out runs/new-report`. The documented sampler uses a Windows Vulkan build of llama.cpp. Runtime and model licenses are supplied by their respective publishers. [Model and runtime manifest](inference_manifest.json) · [Experiment protocol](docs/PROTOCOL.md) · [Contribution guide](CONTRIBUTING.md) · [MIT license for project code and synthetic fixtures](LICENSE)
