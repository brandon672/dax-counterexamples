# Two-round repair with a regression guard

**Prospective protocol.** No revised formulas have been sampled or scored. The sole command constructs the prompts locally and quotes the plan. It has no network client, model runner or credential lookup.

```console
python studies/context-search/cegis_repair.py dry-run
python studies/context-search/cegis_repair.py dry-run --model original --json
python studies/context-search/cegis_repair.py dry-run --model local:qwen2.5-coder-7b
```

## Paired comparison

In the [single-round study](../repair/README.md), numeric feedback gained 19 held-out cells and lost 24. One failed GPT-4.1 matrix accounted for 16 losses. A public regression check could prevent some losses. Its ability to protect other ledgers is unknown.

Use the same seven previously selected commercial drafts. GPT-4.1 contributes tasks 03, 05 and 09. GPT-4.1 mini contributes 02, 04, 07 and 09. This is a conditional comparison on known failures. The list was fixed before this protocol. No selection by current held-out performance is allowed.

Each draft starts three independent trials. Use one repairer setting across the panel, temperature 0, two request slots per trial, 1,024 output tokens per slot and no retries. Send the original task, current expression and that arm’s evidence in a fresh context. A solved candidate receives an instruction to return it unchanged. All arms retain both turns. No selection among multiple responses is allowed.

| Arm | Public feedback | Incumbent after each turn |
|---|---|---|
| Numeric | Failed screening and original synthetic coordinates, selected filters and expected versus observed values | The latest proposal |
| Unreduced | The corresponding full failing ledgers, filters and values | The latest proposal |
| Guarded | Screening errors, the 1-minimal pair or triad for each witness, plus any rejected proposal and regression evidence | The latest proposal that passes the guard |

The guarded condition changes both example size and acceptance policy. The three arms can estimate the effect of that combination. They cannot isolate the individual contribution of either change.

## What the guard protects

[The script](cegis_repair.py) reads the original expression, task prompt and screening discrepancies from the [earlier request freeze](../repair/requests.json). The [public fixtures](cegis-screens.json) freeze the screening model, nine-cell grid and nine synthetic witnesses with their targets. They preserve the original and reduced contexts for all seven drafts, including two additional bounded witnesses on 03 and 07. Each witness records the SHA-256 of the corresponding full proof from commit `014574e`. The [tests](../../tests/test_cegis_repair.py) check that the planned prompts remain identical after changes to search and verification. The dry-run opens only these two JSON files. It never constructs the benchmark task factory or opens a held-out ledger.

The bank is finite. It starts with the nine screening coordinates and both forms of each relevant synthetic witness. It accumulates **passing obligations** across accepted revisions. Each obligation covers a correct individual value or a satisfied relationship between values. An invariant can hold even when both values are wrong. Keep these checks separate.

For a supplied expression, `Trial.advance_native` takes a local Tabular session. It re-evaluates the grouped nine-cell screen and all synthetic views, including the physical right-hand table of an insertion. No reference measure is installed. The judge compares results with the frozen public targets and evaluates each axiom. BLANK and zero differ. Screening uses the original tolerance. Synthetic values use the relevant law’s tolerance.

Reject a guarded proposal if it breaks any previously protected obligation or has an execution error. Retain the incumbent and include the rejected expression, affected coordinates, values and failed laws in the next turn. Otherwise add all newly passing obligations to the protected set. Rejected proposals never replace the incumbent. An empty response receives error status. A failed query invalidates the entire affected batch. Connection failures, malformed receipts, missing coordinates and invalid value types abort the run. They receive no semantic score.

## Final scoring boundary

Only after all 21 trials have two recorded decisions may `final_scores` instantiate the private evaluator. It first replays every acceptance decision, checks the paired repairer setting and freezes the original and final expressions. Score only those expressions on both original nine-cell holdouts. Never pass these results back to a repair trial.

Report exact solves out of seven per arm, gained cells, lost cells and execution errors across 126 coordinates. An exact solve requires 18 passes. A gain is wrong to correct. A loss is correct to wrong or error. A missing final expression receives zero passes. Keep paired draft-level counts because cells from one ledger are dependent.

## Offline budget

The default repairer is `gpt-4.1-mini-2025-04-14`. The [repository rate card](../cross-model/standard.py) supplies the uncached assumptions of $0.40 per million input tokens and $1.60 per million output tokens. The full snapshot uses $2 and $8 respectively. No live price or account check is performed.

| Arm | Requests | Projected in / out | Reserved in / out | Projected USD | Reserved USD |
|---|---:|---:|---:|---:|---:|
| Numeric | 14 | 7,264 / 1,484 | 135,141 / 14,336 | 0.0052800 | 0.0769940 |
| Unreduced | 14 | 12,678 / 1,484 | 145,052 / 14,336 | 0.0074456 | 0.0809584 |
| Guarded | 14 | 9,244 / 1,484 | 138,763 / 14,336 | 0.0060720 | 0.0784428 |
| **Total** | **42** | **29,186 / 4,452** | **418,956 / 43,008** | **0.0187976** | **0.2363952** |

The projection uses the original expression as a placeholder for the second turn. For each request, multiply the prompt’s UTF-8 byte count by 7,694 / 28,169 and round up. Reserve a projected 106 output tokens from the prior 1,476 tokens across 14 responses. Actual second-turn prompts depend on proposed formulas and regressions.

For the conservative reservation, count one token per content byte plus 1,024 framing tokens for each known first prompt. Reserve the full 16,384 input tokens for each unknown second prompt. A prompt over that limit stops the trial before dispatch. Framing is an allowance. This is a planning ceiling under the stated rate and tokenizer assumptions, not a provider-enforced spending limit.

| Repairer setting | Projected USD | Reserved USD |
|---|---:|---:|
| `gpt-4.1-mini-2025-04-14` | 0.0187976 | 0.2363952 |
| `original` (each model revises its own drafts) | 0.0516168 | 0.6427312 |
| `gpt-4.1-2025-04-14` | 0.0939880 | 1.1819760 |
| `local:qwen2.5-coder-7b` | 0 | 0 |

Local figures cover API charges only. The same token proxy is shown for comparison. A local tokenizer and hardware cost would need separate measurement. The [protocol tests](../../tests/test_cegis_repair.py) use fixture proposals and simulated native receipts. They measure no model performance.
