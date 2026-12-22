# Two rounds of DAX repair with a public regression guard

We asked whether a smaller counterexample helps a model revise a faulty measure, and whether a public guard prevents regressions. We used the same repairer in every arm. The seven frozen commercial drafts form the main comparison with the [one-turn study](../repair/README.md). A separate panel tests the four executable faulty Qwen drafts. Each panel keeps its own denominators.

## Results on the two hidden ledgers

On the seven commercial drafts, all four local conditions preserved every original pass and left every original failure unresolved. The Qwen supplement provides one paired example of a guard preventing a regression. Neither panel shows a new held-out pass under local repair.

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

In 46 of 56 turns the extracted formula matched the current expression exactly. Numeric, reduced and guarded each repeated it 12 times, unreduced 10 times. No proposal triggered the guard. This leaves no observed difference between acceptance policies on the main panel. Preserving 47 correct cells while gaining none is also what leaving the original expressions untouched would achieve.

The [earlier experiment](../repair/README.md) supplies the two one-turn rows. Its models revised their own work with a 16,384-token cap. The local run changes the repairer, output cap, evidence and number of turns. The drafts and test coordinates match, but the difference between studies cannot be attributed to the number of rounds. The 36 earlier numeric errors came from two drafts with failed execution across both test ledgers.

### Supplemental comparison · 4 Qwen drafts, 72 cells per arm

| Feedback | Exact solved | Gained | Lost | Correct | Execution error cells |
|---|---:|---:|---:|---:|---:|
| Original drafts | 0/4 | — | — | 29 | 0 |
| Numeric | 0/4 | 0 | 25 | 4 | 18 |
| Unreduced | 0/4 | 0 | 0 | 29 | 0 |
| Reduced | 0/4 | 0 | 12 | 17 | 0 |
| Guarded | 0/4 | 0 | 0 | 29 | 0 |

On 03 the numeric revision failed the grouped query on each test ledger. Both nine-cell batches receive error status under the scoring rule. Thirteen of those cells had been correct. The number 18 counts affected cells, without implying 18 independently diagnosed engine faults. Another twelve losses came from 07.

On 07 the first reduced and guarded prompts and proposals matched. The proposed formula broke eight public screening cells and four synthetic values. The guard rejected it, supplied all twelve regressions on the second turn and rejected the repeated proposal. The unguarded revision returned BLANK on all 18 test coordinates, losing all 12 previous passes. The guard retained the starting expression. The twelve public obligations and twelve hidden passes belong to different datasets.

Relative to full ledgers, reduction alone lost twelve additional passes. The guard recovered that difference relative to the unguarded reduced arm. Both contrasts come from one draft. Twenty of the 32 supplemental turns repeated the incumbent. These results give no evidence of a general repair advantage for minimal examples or repeated feedback. The sample consists of selected failures, and coordinates within each draft are dependent.

## Protocol

Each trial gets two fresh contexts at temperature zero. Each request contains the business specification, current expression and public evidence. Every arm gets the same nine-cell screening scope and the coordinates, filters, expected values and actual values of its current screen errors. The synthetic witnesses supplement that grid. A solved trial still receives its second request. We never select among multiple samples.

| Arm | Synthetic feedback | What becomes the next incumbent |
|---|---|---|
| `numeric` | Failed coordinates and values from the original witness, without rows | Latest proposal |
| `unreduced` | Whole original synthetic ledger, views, values and law | Latest proposal |
| `reduced` | The corresponding 1-minimal pair or triad with the same fields | Latest proposal |
| `guarded` | Identical to reduced until a rejection, then also the rejected expression and regression evidence | Last accepted proposal |

The contrast of reduced with unreduced isolates the change in witness representation at fixed acceptance policy. Both present the same law, with filters and values appropriate to the ledger shown. Guarded versus reduced changes only the acceptance rule and subsequent feedback about rejections. This is a sequence of matched contrasts. There is no guarded full-ledger arm to estimate an interaction.

The main panel includes GPT-4.1 tasks 03, 05 and 09, and GPT-4.1 mini tasks 02, 04, 07 and 09. The [frozen public inputs](cegis-screens.json) preserve the nine synthetic witnesses used to design the earlier protocol, including the extra bounded cases on 03 and 07. We kept their original selection fixed across scheduler revisions. The [Qwen supplement](cegis-qwen.json) uses tasks 02, 03, 07 and 09 and six public synthetic witnesses from the revised search. It includes each original screen receipt. Both sets use their own drafts as the starting point for all four arms.

### Public guard

Every proposal is evaluated on the grouped screening grid and both versions of every relevant synthetic witness, even in the three unguarded arms. Each correct cell and each satisfied relation is a separate obligation. In particular, two equally wrong outputs can preserve an invariance. The guard starts with the original draft's passed obligations, adds each newly passed obligation after an acceptance and never discards one. A regression or an execution error leaves the incumbent intact. A rejection at the second turn is final.

An empty or truncated response yields no usable expression. A measure definition failure or a failed query marks its affected cells as errors. A transport failure, missing native row, malformed receipt or budget violation stops the run. We count a lost cell even when it became an error. The number of rejected proposals includes rejections at both turns. The held-out execution error count concerns the final selected expressions only.

### Separation and replay

The collection and locking commands use a fresh process that blocks task factories and non-public data files. The public evaluator uses only a candidate measure. A checkpoint stores the request and raw model reply before the native decision. The lock process replays each model extraction, native request, obligation and decision from the completed checkpoints, then commits both panels to one selection record. Only a separate scoring process can load the benchmark and evaluate the two nine-cell test ledgers. Recorded times provide a consistency check. The hashes bind the recorded data, without independently attesting to the host clock.

An exact solve requires all 18 held-out passes. Gains and losses compare the final expression with its own original draft at the same coordinate. The main panel has 28 trials and 126 coordinates per arm, the supplement 16 trials and 72 coordinates per arm. The commercial drafts were written by GPT-4.1 or GPT-4.1 mini. **All revisions here were generated locally** with Qwen2.5-Coder-7B-Instruct Q4_K_M and llama.cpp b8500, using the [pinned weights and runtime](../../src/inference_manifest.json), seed 42, top-k 1, temperature 0 and at most 1,024 generated tokens. The server accepted only loopback connections. There were no paid calls.

## Evidence inventory

| Panel | Trials | Model replies | Prompt tokens | Completion tokens | Public native requests | Terminal native requests |
|---|---:|---:|---:|---:|---:|---:|
| Commercial drafts | 28 | 56 | 49,313 | 5,446 | 376 | 70 |
| Qwen drafts | 16 | 32 | 27,040 | 1,856 | 304 | 40 |

All 88 local calls produced distinct response IDs and stopped without truncation. The actual tokenizer counts differ from the commercial length proxy. Terminal evaluation used Power BI Desktop Tabular 17.0.83.18. Each original was scored once per test ledger and compared with four selected revisions. Each transition row in `report.json` includes the ledger, entity and day coordinates alongside the original and four final state vectors.

The lock was written at 07:55:13.750 UTC on 22 December 2026. The first terminal receipt is stamped 07:55:50 UTC. The public lock SHA-256 is `657157b3032fb8ad404e72b3d51f5114b023d4ff02240db19d3474f8eca818e5`. The ZIP SHA-256 is `e9abe3490f17bfb0fb6c6e9649836cb8d530a6b93cc9382a3cfab8c0f2805694`.

## Reproduction

Run from the repository root using Python 3.11 or later.

```console
python studies/context-search/cegis_repair.py replay
python studies/context-search/cegis_repair.py dry-run --model original
python studies/context-search/cegis_repair.py dry-run --model local:qwen2.5-coder-7b --panel qwen
```

[The evidence archive](cegis-results.zip) contains both public transcripts, the selection lock, terminal native receipts and a derived report. Replay checks the pinned ZIP digest, rebuilds the payloads and all decision histories, verifies the lock and recomputes the report. No model, network access or Power BI installation is needed for replay.

For an independent local capture, use Windows, Power BI Desktop and the pinned runtime in `DAXLAB_LLM_HOME` or the sibling directory `本地推理环境`. Use an unused workspace and a fresh archive name. Complete both collection commands before locking. A completed local response is reused if the engine stage was interrupted. A locked workspace cannot be extended.

```console
python studies/context-search/cegis_repair.py collect --model local:qwen2.5-coder-7b --panel commercial --workspace runs/new-cegis
python studies/context-search/cegis_repair.py collect --model local:qwen2.5-coder-7b --panel qwen --workspace runs/new-cegis
python studies/context-search/cegis_repair.py lock --workspace runs/new-cegis
python studies/context-search/cegis_repair.py score --workspace runs/new-cegis --archive runs/new-cegis.zip
python studies/context-search/cegis_repair.py replay --archive runs/new-cegis.zip
```

## Budget before sampling

The tariff assumptions come from the repository's fixed rate card. They are offline scenarios. The collector has no commercial transport. It checks the full reservation against $0.80 before opening an engine, and permits only the zero-API-cost local runner. The projection uses the prior commercial token-to-byte ratio and an unchanged expression as the second-turn placeholder. A reservation counts each known first prompt by UTF-8 bytes plus 1,024 framing tokens. Unknown second prompts reserve 16,384 tokens each.

| Main panel, 56 requests | Projected API cost | Conservative reservation |
|---|---:|---:|
| Original commercial snapshots | $0.0660672 | $0.8519376 (blocked) |
| GPT-4.1 mini | $0.0240256 | $0.3132928 |
| Local Qwen | $0 | $0 |

The main quote projected 36,320 input and 5,936 output tokens and reserved 553,856 and 57,344 respectively. The separate local panel added 32 requests at zero API cost. Hardware and energy costs are excluded.
