# Can a diagnostic rescue a failed DAX draft?

Sixteen archived first drafts had failed extraction or execution in the original benchmark. Each model got one more attempt after a generic engine message. For drafts that matched a diagnostic rule, the same model also got a separate attempt with a more specific message. On Task 02, the project owner asked Codex to write a third message for each model. [Compare the formulas and engine results](compare.html)

| Feedback condition | Drafts | Executed on every cell | Passed every development cell | Passed every published held-out cell | Passed every new ledger cell |
| --- | ---: | ---: | ---: | ---: | ---: |
| Generic engine message | 16 | 1 | 0 | 0 | 0 |
| Rule-based diagnostic | 16 | 0 | 0 | 0 | 0 |

The rules matched five drafts. The other eleven reused the generic revision and its engine observations in both conditions. Together with the two Codex messages, this produced **23 model generations and 34 strategy outcomes**. The drafts cover eleven tasks. Task 07 had no eligible failed draft. The rules were written after the initial errors were available. These counts therefore describe their coverage on a known set of errors. [Frozen requests](recordings/plan.json) · [Raw responses](recordings/responses.json) · [Engine observations](recordings/native.json)

## A revision that ran but returned the wrong blank

Task 02 asks for the distinct customers with a paid order, a recorded customer ID and an order date inside the selection. A customer who buys twice counts once. An empty selection should show 0. The comparison opens on Qwen's draft. Select a ledger and a filter to follow the three revisions on the same transactions. The original Chinese task and the messages sent to the models are available alongside the English task description. [Open the comparison](compare.html) · [Commissioned feedback in the source language](reviewer_notes.json)

After the Codex message, Qwen's revision ran on every cell. All 19 disagreements had the same shape. The expected count was zero and the engine returned BLANK. After seeing those results, Codex wrapped the extracted expression in `COALESCE((...), 0)` and reran the same 40 checks.

| Cells passing | Qwen revision | Post hoc Codex edit |
| --- | ---: | ---: |
| Development | 13/25 | 25/25 |
| Previously published held-out ledgers | 4/10 | 10/10 |
| New transfer ledger | 4/5 | 5/5 |
| Total | **21/40** | **40/40** |

The model keeps its recorded score of 21/40. The edited formula isolates the source of the observed discrepancies on these ledgers. Phi's three revisions all failed to execute. [Post hoc edit and replay](blank_probe.py) · [Recorded comparison](blank-probe-record.json)

## Reproduce the comparison

From the repository root, use Python 3.11 or later. Offline replay reads the frozen inputs and recorded native outputs. Supply a new output directory for each run.

```console
python lab.py feedback_study replay --out runs/feedback-rebuilt
python studies/feedback/blank_probe.py
```

A fresh inference run uses Windows, Power BI Desktop, a Vulkan GPU and the weights specified in the manifest. Replace the runtime path below with the directory containing the prepared inference binaries and models. [Local inference setup](../../docs/README.md#generate-new-responses) · [Runtime manifest](../../src/inference_manifest.json)

```powershell
python lab.py feedback_study freeze --work-dir runs/feedback-new
python lab.py feedback_study run --work-dir runs/feedback-new --runtime-dir ../dax-llm-cache
python lab.py feedback_study replay --work-dir runs/feedback-new --out runs/feedback-new-report
```

The archived Chinese supplement includes the paired transitions, feedback lengths and verbatim messages. [Original report](REPORT.md) · [Original PDF](REPORT.pdf) · [Original protocol](PROTOCOL.md)
