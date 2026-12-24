# Two rounds of DAX repair with a public regression guard

A smaller example can help a model see why a DAX measure fails while hiding cases it already handles correctly. To separate these effects, we varied the size of the example and then gave the public evaluator a veto over revisions that broke a previously satisfied check. We used the same local model for both panels, reporting the seven commercial drafts from the [one-turn study](../repair/README.md) separately from the model’s four faulty but executable drafts.

## Results on the two hidden ledgers

Neither panel gained a single held-out pass. On the commercial drafts, all four local arms preserved the original passes and left every failure unresolved. On one Qwen draft, however, the guard preserved every cell the unguarded reduced revision lost, matching the result of the full-ledger arm.

### Main comparison · 7 drafts, 126 cells per arm

| Repairer and feedback | Exact solved | Gained | Lost | Correct | Execution error cells |
|---|---:|---:|---:|---:|---:|
| Original drafts | 0/7 | — | — | 47 | 0 |
| One turn, original model, numeric | 1/7 | 19 | 24 | 42 | 36 |
| One turn, original model, transaction examples | 2/7 | 22 | 7 | 62 | 0 |
| Two turns, Qwen, numeric | 0/7 | 0 | 0 | 47 | 0 |
| Two turns, Qwen, unreduced | 0/7 | 0 | 0 | 47 | 0 |
| Two turns, Qwen, reduced | 0/7 | 0 | 0 | 47 | 0 |
| Two turns, Qwen, guarded | 0/7 | 0 | 0 | 47 | 0 |

In 46 of 56 turns, the model returned the very formula it had been asked to revise. Numeric, Reduced and Guarded each repeated the current expression 12 times, whereas Unreduced repeated it 10 times. The guard never had to intervene. Doing nothing would have preserved the same 47 cells.

The models in the [earlier experiment](../repair/README.md) revised their own work with a 16,384-token cap. Although the two studies used identical drafts and test coordinates, the repairer, output limit and evidence all changed along with the number of turns. The earlier numeric arm recorded 36 error cells because two drafts failed to execute on either test ledger.

### Supplemental comparison · 4 Qwen drafts, 72 cells per arm

| Feedback | Exact solved | Gained | Lost | Correct | Execution error cells |
|---|---:|---:|---:|---:|---:|
| Original drafts | 0/4 | — | — | 29 | 0 |
| Numeric | 0/4 | 0 | 25 | 4 | 18 |
| Unreduced | 0/4 | 0 | 0 | 29 | 0 |
| Reduced | 0/4 | 0 | 12 | 17 | 0 |
| Guarded | 0/4 | 0 | 0 | 29 | 0 |

On task 03, the numeric revision failed both grouped queries, one for each test ledger. Each failed query leaves nine cells without results. The table therefore records 18 errors, yet treating them as 18 independent engine failures would count the same fault repeatedly. Thirteen of those cells had previously passed. Task 07 accounts for the other twelve losses.

On task 07, Reduced and Guarded began with identical prompts and proposed the same revision, which broke eight public screening cells and four synthetic values. The guard returned all twelve regressions as feedback, then vetoed the identical second proposal and kept the original measure. Without that veto, the revised measure returned BLANK on all 18 hidden coordinates and lost all 12 previous passes. Although the counts coincide, the repairer saw only the public failures.

Reduced lost twelve passes relative to Unreduced, while Guarded preserved all twelve. One draft explains both differences. Twenty of the 32 supplemental turns repeated the current formula. Since we selected known failures and the cells within a draft share one formula, neither comparison supports a general advantage for smaller examples or repeated feedback.

## Protocol

Each trial ran for two turns at temperature zero, with a fresh context and one proposal per turn even when the first proposal passed every public check. Alongside the business specification and current expression, each request supplied the coordinates, filter selections, expected values and observed values for every error on the same nine-cell public grid. The arms differed in how they presented synthetic failures and which proposal carried forward.

| Arm | Synthetic feedback | What becomes the next incumbent |
|---|---|---|
| `numeric` | Failed coordinates and values from the original witness, without rows | Latest proposal |
| `unreduced` | Whole original synthetic ledger, views, values and law | Latest proposal |
| `reduced` | The corresponding 1-minimal pair or triad with the same fields | Latest proposal |
| `guarded` | Identical to reduced until a rejection, then also the rejected expression and regression evidence | Last accepted proposal |

Reduced and Unreduced vary how a witness is presented. Both accept the latest proposal and present the same law, although the filters and results reflect the ledger shown. Guarded starts with the same evidence as Reduced but changes the acceptance rule and reports rejections to the model. To estimate how much the effect of a veto depends on witness size, we would also need an arm that applies the guard to full ledgers.

The commercial panel covers GPT-4.1 tasks 03, 05 and 09 and GPT-4.1 mini tasks 02, 04, 07 and 09. We retained the nine [frozen public inputs](cegis-screens.json) across scheduling revisions, including the extra bounded examples for 03 and 07. The [Qwen supplement](cegis-qwen.json) pairs the original screen results for tasks 02, 03, 07 and 09 with six synthetic examples from the revised search. Within each panel, all four arms start from the same drafts.

### Public guard

The engine checks every proposal against the grouped screening grid and both versions of each applicable synthetic example, including proposals in the three unguarded arms. An invariant can hold for two wrong values. For example, the same erroneous BLANK before and after adding an idle store will satisfy the relation even if both cells should contain zero. We therefore track each cell and each relation separately. The guard protects every check the original draft passed, then adds newly passed checks after each acceptance. If a revision fails to execute or breaks any protected check, the previous expression stays in place. A second veto ends the trial.

Empty or truncated replies yield no usable expression, while a failed measure definition or query marks the affected cells as errors. A transport failure, missing native row, malformed receipt or budget violation stops the run. We count rejections on both turns, whereas the held-out error column describes only the final expression. If the original measure returned a correct value at a coordinate where its replacement fails to execute, that cell appears in both the loss and error columns.

### Separation and replay

Neither collection nor locking can open hidden ledgers. Both run in fresh processes that block task factories and private data files, and the public Tabular catalog evaluates each candidate without a reference measure. A checkpoint records the request and raw reply before each native decision. The lock process then reconstructs each extracted formula, native request, obligation and decision before committing both panels to a single selection record. Only then can scoring begin. A separate process loads the benchmark and evaluates the two nine-cell test ledgers. The hashes bind the recorded data, although the timing check still depends on the host clock.

We count a draft as solved only if all 18 held-out cells pass, and measure gains and losses against the original formula at the same coordinates. The main panel comprises 28 trials with 126 coordinates per arm, while the supplement comprises 16 trials with 72 coordinates per arm.

Although GPT-4.1 and GPT-4.1 mini wrote the commercial drafts, **all revisions here were generated locally**. We ran Qwen2.5-Coder-7B-Instruct Q4_K_M under llama.cpp b8500 with the [pinned weights and runtime](../../src/inference_manifest.json), seed 42, top-k 1, temperature 0 and a 1,024-token output limit. The server accepted only loopback connections, and the entire run incurred no API charges.

## Evidence inventory

| Panel | Trials | Model replies | Prompt tokens | Completion tokens | Public native requests | Terminal native requests |
|---|---:|---:|---:|---:|---:|---:|
| Commercial drafts | 28 | 56 | 49,313 | 5,446 | 376 | 70 |
| Qwen drafts | 16 | 32 | 27,040 | 1,856 | 304 | 40 |

Each of the 88 replies had a unique ID. No reply was truncated. Since the local tokenizer and the commercial length estimate give different counts, the inventory reports the actual tokens consumed and generated during collection. On each hidden ledger, Power BI Desktop Tabular 17.0.83.18 scored every original once for comparison with its four selected revisions. Each transition in `report.json` records the ledger, entity and day alongside the five corresponding state vectors.

The public selection was locked at 07:55:13.750 UTC on 22 December 2026, before the first terminal receipt appeared at 07:55:50 UTC. The public lock has SHA-256 `657157b3032fb8ad404e72b3d51f5114b023d4ff02240db19d3474f8eca818e5`, while the ZIP has SHA-256 `e9abe3490f17bfb0fb6c6e9649836cb8d530a6b93cc9382a3cfab8c0f2805694`.

## Reproduction

From the repository root, use Python 3.11 or later to replay the study and inspect the two cost estimates.

```console
python studies/context-search/cegis_repair.py replay
python studies/context-search/cegis_repair.py dry-run --model original
python studies/context-search/cegis_repair.py dry-run --model local:qwen2.5-coder-7b --panel qwen
```

[The evidence archive](cegis-results.zip) contains both public transcripts, the selection lock, terminal native receipts and the report derived from them. After checking the ZIP digest, replay reconstructs each request and the sequence of decisions it led to, verifies the selection lock and recomputes the report. It runs offline without a model or Power BI.

For a fresh capture on Windows, install Power BI Desktop and put the pinned runtime in `DAXLAB_LLM_HOME` or the sibling directory `本地推理环境`. Choose an unused workspace and archive name. If engine evaluation stops midway, rerun the interrupted collection command in that workspace so it can reuse model replies already written to disk. Complete both panels before locking because a locked workspace accepts no further proposals.

```console
python studies/context-search/cegis_repair.py collect --model local:qwen2.5-coder-7b --panel commercial --workspace runs/new-cegis
python studies/context-search/cegis_repair.py collect --model local:qwen2.5-coder-7b --panel qwen --workspace runs/new-cegis
python studies/context-search/cegis_repair.py lock --workspace runs/new-cegis
python studies/context-search/cegis_repair.py score --workspace runs/new-cegis --archive runs/new-cegis.zip
python studies/context-search/cegis_repair.py replay --archive runs/new-cegis.zip
```

## Budget before sampling

Although the collector can use only the local runner and incurs no API fees, it still checks the full reservation against the $0.80 ceiling before starting the engine. The commercial estimates below use the repository’s fixed rate card.

For the projection we used the earlier commercial token-to-byte ratio and assumed the first revision left the expression unchanged. The reservation instead counts each known first prompt by UTF-8 bytes plus 1,024 framing tokens. Because the second prompts depend on the first replies, each reserves 16,384 tokens.

| Main panel, 56 requests | Projected API cost | Conservative reservation |
|---|---:|---:|
| Original commercial snapshots | $0.0660672 | $0.8519376 (blocked) |
| GPT-4.1 mini | $0.0240256 | $0.3132928 |
| Local Qwen | $0 | $0 |

For the main panel, we projected 36,320 input and 5,936 output tokens, while reserving 553,856 and 57,344 respectively. The supplemental panel added 32 local requests at zero API cost, with hardware and electricity excluded from both estimates.
