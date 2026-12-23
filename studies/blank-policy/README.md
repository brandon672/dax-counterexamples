# When should a DAX measure return zero?

A May order with no receipts contributes zero to the amount collected. A store with no revenue has an undefined gross margin. DAX can return BLANK in both cases. This study asks what happens when every BLANK becomes zero and when the task wording and development checks decide the edit instead. [Explore the recorded cells](explore.html)

The experiment uses 24 new synthetic ledgers across 12 tasks. Each formula is evaluated on the two ledgers for its own task. The three samples are reported separately. The 37 archived revisions include records with identical expressions or shared first drafts. [Frozen formulas and decisions](recordings/plan.json) · [Native observations](recordings/native.json)

| Sample | Treatment | Passed every new cell | Cells fixed | Cells broken |
| --- | --- | ---: | ---: | ---: |
| First drafts | Original | 2/24 | — | — |
| First drafts | Always replace BLANK with 0 | 3/24 | 10 | 11 |
| First drafts | Require task and development evidence | 3/24 | 3 | 0 |
| Archived revisions | Original | 3/37 | — | — |
| Archived revisions | Always replace BLANK with 0 | 10/37 | 24 | 21 |
| Archived revisions | Require task and development evidence | 7/37 | 11 | 0 |
| Reference measures | Original | 12/12 | — | — |
| Reference measures | Always replace BLANK with 0 | 7/12 | 0 | 20 |
| Reference measures | Require task and development evidence | 12/12 | 0 | 0 |

A fix changes a previously wrong formula-cell result to a correct one. A break changes a correct result to a wrong one. Among first drafts, always replacing BLANK gained two complete passes and lost one. Requiring evidence gained one and lost none. The rule selected nine model records, representing four distinct task-expression pairs. The 84 reference cells on the new ledgers include 20 BLANKs, 26 zeros and 38 nonzero values. Python and native reference DAX agreed on every one. The project created the ledgers and ran the experiment using archived responses.

In a retrospective comparison, wording alone fixed 7 first-draft cells and broke 0. Development checks alone fixed 4 and broke 0. Requiring both fixed 3 and broke 0. The four additional wording-only fixes all came from one cumulative-receipts expression that still failed on a second ledger. The replay command below also writes `ablation.json`, with a decision for every draft, revision and reference control. [Comparison and worked example in the English paper](../papers/archive/en/benchmark-study.md#which-part-of-the-zero-replacement-rule-matters)

## Try two cells

Open **Task 05** in the explorer. In the first ledger, the Qwen draft returns BLANK for May orders with no receipts. Both treatments restore the required 0. In the second ledger, a May order receives 10 in June and 50 in July. All three treatments return 60 for May. For **Task 07**, replacing BLANK with 0 breaks the reference measure when the selected store has costs and no revenue. A later ledger gives the store equal revenue and cost, so the margin in that cell really is 0%. [Open the explorer](explore.html)

## Check a measure locally

The sample uses Qwen's revision after a task-specific hint on task 02 in the [feedback study](../feedback/README.md). It sits outside the main cohort above. It passed 25/46 checks before the edit and 46/46 after native verification. A live check requires 64-bit Windows, Power BI Desktop, Windows PowerShell 5.1 and Python 3.11 or later. Run from the repository root with a fresh output directory. [Sample DAX](../../examples/paid-customers.dax) · [Source response](../feedback/recordings/responses.json)

```console
python lab.py bench suggest --task 02 --formula examples/paid-customers.dax --out runs/paid-customers
```

Read `report.md` for the decision and `suggestion.json` for the observations. The checker returns `abstained` when the task or development data do not support a zero replacement. A candidate that still has discrepancies on verification is `withheld`. A verified candidate also produces `suggested.dax`.

## Replay or rerun the study

Offline replay needs only the Python standard library. The generated HTML contains all transactions and observations. Each command below writes to a fresh output or recording directory.

```console
python lab.py blank_study replay --out runs/blank-report
```

To record a new native run on a Windows machine with Power BI Desktop, execute the three steps in order.

```powershell
python lab.py blank_study freeze --work-dir runs/blank-native
python lab.py blank_study run --work-dir runs/blank-native
python lab.py blank_study replay --work-dir runs/blank-native --out runs/blank-rerun
```

The Chinese archive contains the original protocol and report, including the candidate-by-candidate table. [Original protocol](PROTOCOL.md) · [Original report](REPORT.md) · [Original PDF](REPORT.pdf) · [Challenge ledgers](../../src/blank_challenge.py)
