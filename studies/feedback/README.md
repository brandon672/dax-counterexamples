# Can a diagnostic rescue a failed DAX draft?

Sixteen first drafts failed extraction or execution in the original benchmark. Each model tried again after a generic engine message. Where a diagnostic rule matched, the same model also tried a separate revision with a more specific message. The two Task 02 drafts received a third revision request, each with a hint tailored to that draft. [Compare the formulas and engine results](compare.html)

| Feedback condition | Drafts | Executed on every cell | Passed every development cell | Passed every published held-out cell | Passed every new ledger cell |
| --- | ---: | ---: | ---: | ---: | ---: |
| Generic engine message | 16 | 1 | 0 | 0 | 0 |
| Rule-based diagnostic | 16 | 0 | 0 | 0 | 0 |

The rules matched five drafts. For the other eleven, both conditions share the same generic revision and engine observations. Including the two task-specific hints gives **23 model generations and 34 strategy outcomes**. The drafts cover eleven tasks. Task 07 had no eligible failed draft. The rules were written after the initial errors were available, so the counts describe coverage on a known set of failures. [Frozen requests](recordings/plan.json) · [Raw responses](recordings/responses.json) · [Engine observations](recordings/native.json)

## A revision that ran but returned the wrong blank

Task 02 counts distinct customers with a paid order, a recorded customer ID and an order date inside the selection. A customer who buys twice counts once. An empty selection should show 0. The [comparison](compare.html) opens on Qwen's draft. Select a ledger and a filter to compare the three revisions on the same transactions. The original Chinese task and feedback appear alongside the English task description.

After the task-specific hint, Qwen's revision ran on every cell. In all 19 disagreements, the expected count was zero and the engine returned BLANK. A post hoc check wrapped the extracted expression in `COALESCE((...), 0)` and reran the same 40 cells.

| Cells passing | Qwen revision | Post hoc COALESCE edit |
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

The supplement gives the paired transitions, message lengths and exact feedback sent to each model on Task 02. [Report](REPORT.md) · [PDF](REPORT.pdf) · [Protocol](PROTOCOL.md)
