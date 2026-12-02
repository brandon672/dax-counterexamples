# DAX Counterexample Lab

A local workbench and reproducible study of errors in LLM-generated Power BI measures. Paste a DAX expression, run it on Microsoft's native Tabular engine, and inspect a failing ledger, its filter context, the expected value, and the observed value.

[中文说明](README.md) · [Short walkthrough](docs/media/studio-demo.gif) · [Downloadable offline report](docs/index.html) · [Research report (Chinese, PDF)](paper/STUDY.pdf)

## Does zero filling still help on someone else's ledger?

Version 1.5.0 accepts paired, locked submissions for order-cohort receipts (task 05) and weighted gross margin (task 07). For each eligible filter context, the pilot compares the original model draft, unconditional zero filling and a rule fixed on earlier development data. The offline report shows which changes corrected a result and which broke a previously correct result.

Two project-authored calibration ledgers contained seven filter contexts. Four qualified for scoring, giving eight observations across the two model drafts per task. The original drafts passed 4/8. Unconditional zero filling also passed 4/8, with two gains and two losses. The frozen rule passed 5/8, with one gain and no losses. The pilot has received **zero external ledgers** so far. Run `python pilot.py calibrate --out runs/pilot-calibration` to rebuild the example with Python 3.11+ and the recorded engine observations. [Offline calibration report](studies/external-pilot/calibration.html) · [Batch commands and intake guide (Chinese)](studies/external-pilot/README.md)

## Bring your own ledger

For task 07, open the nine-cell margin audit and select a store-day to inspect its receipts, the measure and the dates visible under each grouping. The local ledger workbench can run the same comparison for a locked ledger and a custom measure. To rebuild both the interactive and text reports offline, run `python matrix.py replay studies/matrix-context/example --out runs/matrix-replay`. [Interactive example (download and open)](studies/matrix-context/example/report.html) · [Workbench and CLI guide (Chinese)](studies/matrix-context/README.md)

The same six transactions are included in a Power BI Desktop report. Its two Matrix visuals use different date columns and include the transaction count, so a store with zero revenue still appears. The captured visual queries, their returned rows and a Python comparison are published alongside the report. [Desktop evidence and reproduction steps](studies/matrix-context/desktop/README.md)

We then froze four new synthetic ledgers, two existing formulas and three endpoints before native execution. Across 28 business coordinates, the Qwen draft passed 3 with the sales date and 17 with the date dimension. All its date-dimension detail cells passed, yet each ledger still had a failing subtotal or grand total. The Phi draft passed all 28 with either date field. Matched grouped and scalar queries returned identical candidate values on both axes. [Study appendix (Chinese)](paper/MATRIX-STUDY.pdf) · [Frozen protocol and offline replay](studies/matrix-context/frozen/README.md)

Run `python studio.py` and open **自带账本** to enter fictional transactions, select a month or store, and lock your expected answers. The order-cohort receipts and gross-margin tasks support this workflow. Python and a browser are enough to author a ledger. A Windows machine with Power BI Desktop can compare it with a Python business calculation, a native DAX reference and two archived model drafts. The standalone report reopens in a browser and records earlier revisions. [Example margin report](examples/ledgers/margin/report.html) · [Receipts report](examples/ledgers/receipts/report.html) · [Instructions and templates (Chinese)](examples/ledgers/README.md)

![Local ledger workbench for entering transactions and locking expected values](docs/media/studio-ledgers.png)

## When should a blank become zero?

A cash total for an unpaid order can legitimately be zero. A margin calculated on zero revenue is undefined. The studio now checks the written contract and observed development failures, then runs the proposed change on the native engine before offering a revised DAX file. To try it, run `python studio.py`, select task 02, paste the example and choose **检查空值修正**. The archived Qwen expression passed 25 of 46 checks as written and 46 after the change. [Example expression](examples/paid-customers.dax) · [Offline ledger explorer](studies/blank-policy/explore.html)

On 24 additional ledgers, two of 24 original model drafts passed every check for their task. Both unconditional zero filling and the contract-based rule raised the total to three. Unconditional filling corrected ten cells and broke eleven. The contract-based rule corrected three cells and broke none on these ledgers. Unconditional filling also broke five of twelve correct reference measures. The appendix reports the 37 related historical revisions separately. [Protocol](studies/blank-policy/PROTOCOL.md) · [Study results](studies/blank-policy/REPORT.md)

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
