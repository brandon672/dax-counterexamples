# Can a six-cell screen catch an incorrect DAX measure?

A retailer can count paying customers correctly at each store and still count someone twice across the chain. If a reviewer has time to check six cells, is it worth giving up three daily observations to inspect the subtotals and grand total? We applied both screens to the same first draft for each model setting and business question. The [six-setting results](#closing-the-model-comparison) trace each disagreement to the cell that one screen omitted.

## Ten business questions

| ID | Measure | Rule at subtotal and grand total | Fault in the calibration measure |
|---|---|---|---|
| 01 | Closing balance by account | Sum each account’s last reported balance within the selected dates. A zero balance counts. An account with no selected snapshot contributes blank. | Uses a single latest reporting date across accounts. |
| 02 | Cash received by receipt date | Attribute each installment to its actual receipt date, including payments collected in a different month from the order. An empty selection of receipts gives zero. | Follows the active order-date relationship. |
| 03 | Distinct paying customers | Count each nonblank customer with a paid sale once across all visible stores and selected dates. An empty set gives zero. | Adds each store’s distinct count. |
| 04 | Mean daily revenue on trading days | Sum visible stores’ revenue for each selected day with a sales row, then average those daily sums. Signed and zero sales count. | Averages transaction lines. |
| 05 | Peak consolidated daily revenue | Combine visible stores’ sales by day and take the highest observed daily sum. A loss can be the peak. With no sales the result is blank. | Adds each store’s individual peak. |
| 06 | Weighted gross margin | Divide total gross profit by total revenue, including costs on zero-revenue lines. A zero denominator gives blank. | Gives every day’s margin equal weight. |
| 07 | Returning buyers across stores | Count current buyers who bought at any store before the first date in this cell’s selection. Count each person once. | Resets the cohort boundary each day and sums the counts. |
| 08 | Year-over-year growth on comparable reported days | Match each store-day to its prior-year date. Include pairs with both reports complete, treating reported days without sales as zero. Compute growth from paired totals. | Averages daily growth rates and drops zero-base days. |
| 09 | Open orders at period end | Count orders open at the end of the last selected date. Include orders already open when the period began. Exclude orders delivered on the cutoff date. | Sums daily open-order counts, so one order can contribute several times. |
| 10 | Current revenue of continuously open comparable stores | Keep stores open throughout both fixed windows, then sum their current revenue on the selected dates. An eligible store with no sales contributes zero. An empty cohort gives blank. | Uses sales activity in both windows to infer continuous operation. |

## The paired screens

Each ledger lists two entities, A and B in the declared order, and three dates numbered 1, 2 and 3 in chronological order. Their six intersections form the detail cells of a nine-cell matrix. Each entity subtotal spans all three dates, and the grand total includes both entities.

| Screen | Detail cells checked | Aggregate cells checked | Total checks |
|---|---|---|---:|
| Detail only | A1, A2, A3, B1, B2, B3 | None | 6 |
| Mixed | A1, A3, B2 | A subtotal, B subtotal, grand total | 6 |

For each question, both screens inspect the same ledger before we evaluate the draft on two distinct held-out ledgers. The layout stays fixed across all ten tasks, although the dates have different roles. For example, receipts follow the receipt-date relationship at all nine coordinates, even if the order falls in another month. Open orders use the last date visible in each cell, while comparable stores must qualify over the full operating windows even for a single-day detail.

A screen accepts a draft only if all six inspected values match the reference. Of the ten first drafts per setting, we count a draft as executable if it compiles and returns a number or BLANK at all 27 coordinates. Provider failures and execution errors are recorded separately because neither gives a full set of values to inspect for silent mistakes.

Among executable drafts, the denominator for both screens is the number with at least one error on the 18 held-out coordinates. A miss occurs when a screen accepts one of those drafts. If none qualify, the miss rate is undefined. To see which errors the screens caught differently, we compare their verdicts by indicator and keep the calibration measures separate from model results.

## Reproduce the calibration

Power BI Desktop Tabular 17.0.83.18 returned nine values for each of the 30 ledgers, with Python and DAX agreeing at all 270 coordinates. Each of the ten deliberately faulty controls ran successfully and failed on at least one held-out ledger. The detail-only screen accepted seven of them (01, 03, 05–09), while the mixed screen accepted zero. Because we chose the errors in these controls, their rejection rates tell us how the screens behave on those particular mistakes. The model comparison below uses the collected first drafts.

From the repository root, you can replay the calibration and inspect the proposed model requests offline.

```console
python studies/cross-model/study.py replay
python studies/cross-model/generate.py dry-run
python studies/cross-model/generate.py --help
```

After checking the frozen prompts, ledgers and source digests, `replay` independently recomputes the Python answers and compares them with the archived Tabular outputs at all 270 coordinates. It also verifies that each calibration expression executes and yields a wrong value on at least one held-out ledger.

Each model saw only the common instruction, the Chinese business question, the schema, relationship directions and matrix context. We withheld transaction rows, calibration formulas, reference answers and prior responses. The two held-out ledgers were unavailable during generation and screening, although both appear in the source and freeze archive for independent replay.

## Original collection plan

The original offline dry run builds 40 request payloads without using credentials or contacting a provider. Each planned model has ten first attempts with a 4,096-token output cap, and one draft supplies both screening verdicts and both held-out evaluations. The final collection included the two local models and OpenAI snapshots. Groq remained an option in the plan, but we never sampled it.

| CLI model | Backend and pinned target | Decoding |
|---|---|---|
| `openai` | OpenAI Responses API, `gpt-5.5-2026-04-23` | Medium reasoning effort, temperature omitted, streaming and response storage disabled. |
| `groq` | Groq API, `openai/gpt-oss-120b` | Medium reasoning effort, requested temperature 0, top-p 1 and seed 42. Groq treats temperature 0 as 10⁻⁸. |
| `qwen-coder-7b` | Local llama.cpp b8500, Qwen2.5-Coder-7B-Instruct Q4_K_M | Temperature 0, top-k 1, top-p 1, repeat penalty 1 and seed 42. |
| `phi4-mini` | Local llama.cpp b8500, Phi-4-mini-instruct Q4_K_M | Same local decoding settings and 8,192-token context window as Qwen. |

The hosted options require `OPENAI_API_KEY` or `GROQ_API_KEY`, respectively. For Groq, the runner pins the endpoint and model ID and records the served ID and fingerprint when available. The provider supplies no verified weight digest. Local runs use the locked GGUF files under `DAXLAB_LLM_HOME` or the directory specified with `--runtime-dir`. The provider references cover the [OpenAI model](https://developers.openai.com/api/docs/models/gpt-5.5), [Groq model](https://console.groq.com/docs/model/openai/gpt-oss-120b) and [Groq temperature handling](https://console.groq.com/docs/openai#temperature).

With the freeze committed and credentials available, the following command requests ten new OpenAI drafts. Choosing another CLI model from the table requests its ten drafts instead. When resuming a collection, the runner looks in the same output directory for recorded attempts.

```console
python studies/cross-model/generate.py run --model openai --out runs/cross-model
```

## December 6 protocol amendment

The first medium-effort collection yielded only five formulas. As the [OpenAI reasoning guide](https://developers.openai.com/api/docs/guides/reasoning) explains, the Responses API counts reasoning and visible text against the same output limit. Four responses (01, 07, 08, 10) spent all 4,096 output tokens on reasoning and returned no DAX. A connection error on 06 left no receipt. The pilot archive at `runs/cross-model/archives/openai-4096-first-pass.zip` preserves the original ten attempts, native checks and hashes.

We kept the prompts, ledgers, references and screen coordinates fixed, starting a fresh conversation with only the frozen public instructions and task for each new request. The medium arm retained the five delivered formulas (02–05 and 09) and requested fresh drafts for 01, 06, 07, 08 and 10 with a 16,384-token ceiling. On the same dated GPT-5.5 snapshot, the low arm used 16,384 tokens throughout. Both local GGUF models kept their original 4,096-token cap and frozen greedy decoding. At this point we deferred the open-weight 120B run and counterexample reduction.

The ten-task medium result therefore describes a two-stage collection policy. Only five medium drafts share the low arm’s ceiling, and their original delivery outcomes determined which five received it. We report the original yield alongside the amended counts so that readers can interpret the indicator-level comparison in light of that selection. We scored each delivered first response as received, keeping wrong values distinct from transport retries, output truncation and definition errors.

| Model setting | Returned a formula | Executable on all ledgers | All 27 checks correct | Wrong on held-out ledgers among executable formulas |
|---|---:|---:|---:|---:|
| GPT-5.5 medium, two-stage | 10/10 | 10/10 | 10/10 | 0/10 |
| GPT-5.5 low, 16,384 tokens | 10/10 | 10/10 | 10/10 | 0/10 |
| Qwen2.5-Coder-7B | 10/10 | 4/10 | 0/10 | 4/4 |
| Phi-4-mini | 10/10 | 0/10 | 0/10 | Undefined |

The detail-only screen rejected all four executable Qwen formulas with held-out errors, but the mixed screen accepted one. On task 07, Qwen returned BLANK at Ash on April 8, 2025, where the required returning-buyer count was zero. The mixed screen skipped that detail.

Neither GPT setting produced a draft with a held-out error, and Phi produced no executable formula, so none of those settings has an estimable miss rate. On the five indicators collected at the same 16,384-token cap, both GPT settings passed all 135 coordinates.

### Replaying the four settings

[Download the recorded runs](recordings.zip) to reproduce the four-setting comparison offline. The bundle includes the 4,096-token pilot, the 15 follow-up requests, both local runs, full native responses and results by indicator. Its manifest lists a SHA-256 digest for each file. From the repository root, these commands extract the recordings into a fresh directory and replay them.

```console
python -m zipfile -e studies/cross-model/recordings.zip runs/cross-model-replay
python studies/cross-model/compare.py --root runs/cross-model-replay --replay
```

The comparison appears in `runs/cross-model-replay/comparison/comparison.md`. If you are planning a new collection, `python studies/cross-model/followup.py dry-run` constructs the 15 amended OpenAI requests offline. Its `run` command resumes collection from the original study directory, recording each attempt and its retry count.

## Closing the model comparison

To compare two non-reasoning models from the same family, we selected the standard and mini snapshots before collecting another answer. GPT-4.1 (`gpt-4.1-2025-04-14`) and GPT-4.1 mini (`gpt-4.1-mini-2025-04-14`) each received the ten frozen prompts through the direct Responses API, with temperature 0 and a 16,384-token output ceiling. Their shared USD 2 budget included reservations for transport retries when usage was unknown.

The collection plan used legacy API snapshots, for which OpenAI listed January 14, 2027 as the scheduled shutdown date. [GPT-4.1](https://developers.openai.com/api/docs/models/gpt-4.1) · [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini) · [Deprecation schedule](https://developers.openai.com/api/docs/deprecations)

Both snapshots returned ten formulas on the first attempt, closing the six-setting comparison with twenty additional requests. At the published standard rates, the receipts imply USD 0.015808 for GPT-4.1 (2,452 input and 1,363 output tokens) and USD 0.0035632 for mini (2,452 input and 1,614 output tokens). Neither used cached input tokens.

We scored the first returned measure at the same 27 native coordinates per indicator. As in the four-setting comparison, GPT-5.5 medium combines five original 4,096-token drafts with five 16,384-token follow-ups, and both local models retain their frozen 4,096-token cap.

| Model setting | Completed formulas / 10 | Executable / 10 | All 27 correct / 10 | Wrong on hidden / executable | Detail misses / hidden-wrong | Mixed misses / hidden-wrong |
|---|---:|---:|---:|---:|---:|---:|
| GPT-5.5 medium | 10/10 | 10/10 | 10/10 | 0/10 | — (0 eligible) | — (0 eligible) |
| GPT-5.5 low | 10/10 | 10/10 | 10/10 | 0/10 | — (0 eligible) | — (0 eligible) |
| GPT-4.1 | 10/10 | 4/10 | 1/10 | 3/4 | 0/3 | 1/3 |
| GPT-4.1 mini | 10/10 | 7/10 | 3/10 | 4/7 | 1/4 | 0/4 |
| Qwen2.5-Coder-7B | 10/10 | 4/10 | 0/10 | 4/4 | 0/4 | 1/4 |
| Phi-4-mini | 10/10 | 0/10 | 0/10 | — (0 executable) | — (0 eligible) | — (0 eligible) |

Among the 11 executable drafts with a held-out error, the detail screen accepted one and the mixed screen accepted two. Each miss involved a different draft, with one draft per setting on each of ten selected business questions.

Two of the misses arose on **the same returning-buyer question (07)**. GPT-4.1 mini got all six details and both subtotals right on every ledger, yet it returned 0 for a grand total of 2 on all three. Only the mixed screen inspected that total. Qwen failed the Ash detail that the mixed screen skipped, then returned 3 instead of 2 for Cedar’s held-out subtotal. Only the detail screen caught that draft.

The third disagreement involved GPT-4.1 on distinct paying customers (03). Every aggregate was correct, but one detail on each ledger showed BLANK where the count should have been zero.

GPT-4.1 solved weighted gross margin (06), while the mini snapshot solved distinct paying customers (03), peak consolidated daily revenue (05) and comparable-store revenue (10). On question 07, GPT-4.1 produced a measure that compiled but failed during evaluation because the engine tried to convert the store name `Elm` to a Boolean. Although its reference returned all 27 expected values across the three ledgers, the draft supplied neither numeric answers nor a screening verdict.

### Replaying all six settings

[Download the six-setting evidence bundle](six-settings.zip) for the complete comparison. From the repository root, the commands below extract the bundle and replay both the native recordings and frozen references offline.

```console
python -m zipfile -e studies/cross-model/six-settings.zip runs/six-setting-replay
python studies/cross-model/compare.py --six --root runs/six-setting-replay --replay
```

The ten-by-six table appears in `runs/six-setting-replay/six-settings/comparison.md`, with the expected and observed values for every numeric or BLANK discrepancy in `summary.json`. To inspect the twenty API payloads and shared budget without credentials, use `python studies/cross-model/standard.py dry-run`.

## Counterexample reduction

The [row-reduction experiment](../minimization/README.md) asks which transactions are necessary for the GPT-4.1 mini answer on task 07 to fail at the grand total. With the calendar and filters held fixed, ddmin allows a store-day to disappear if the remaining transactions still reproduce the failure. We also applied it to a 28-transaction stress ledger and to the earlier Qwen A closing-balance measure.

Since that balance measure already had incorrect subtotals, the reduction report defines a separate historical predicate to preserve its observed failure. Row deletion affects only the later diagnostic study, leaving the original six-cell grid and scores intact.
