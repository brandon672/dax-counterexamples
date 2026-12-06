# Can a six-cell screen catch an incorrect DAX measure?

A retailer can count paying customers correctly in every store and still double-count a customer who shopped at two stores. This study asks whether spending three of six checks on subtotals and the grand total helps catch errors that survive a detail-only screen. The unit of comparison is one first-draft measure per model and business question. Both screens score the same expression.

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

Write the two entities as A and B in the ledger’s declared order and the three selected dates as 1, 2 and 3 in chronological order. The native matrix contains six detail cells, two entity subtotals and one grand total. Every subtotal retains all three selected dates. The grand total retains both entities.

| Screen | Detail cells checked | Aggregate cells checked | Total checks |
|---|---|---|---:|
| Detail only | A1, A2, A3, B1, B2, B3 | None | 6 |
| Mixed | A1, A3, B2 | A subtotal, B subtotal, grand total | 6 |

Each question has one screening ledger and two distinct held-out ledgers. Both arms use the same screening ledger. Cross-month receipts retain their receipt-date relationship at all nine coordinates. Open orders use the last visible date at each coordinate. Comparable-store eligibility always uses the full operating windows, even when a detail cell shows one day. These rules allow all ten tasks to share the same nine coordinates and six-check budget.

A screen passes only if every checked value matches. Report how many of each model’s ten first drafts compile and return a number or BLANK at all 27 coordinates. Among these executable drafts, count those with any wrong value on the 18 held-out coordinates. For each screen, report how many of those hidden-wrong drafts it accepted. The miss rate is undefined when there are no hidden-wrong drafts. Report the paired disagreements by indicator. Record provider failures and execution errors separately so they cannot enter the denominator for silent mistakes. The calibration measures are excluded from model results.

## Reproduce the calibration

Power BI Desktop Tabular 17.0.83.18 returned all nine coordinates for each of the 30 ledgers. Python and DAX agreed at all 270 coordinates. All ten authored control measures ran successfully and produced an incorrect result on at least one held-out ledger. The detail-only screen accepted seven of those controls (01, 03, 05–09). The mixed screen accepted zero. These counts describe the ten authored mistakes. Model estimates require the first-draft collection.

From the repository root, run

```console
python studies/cross-model/study.py replay
python studies/cross-model/generate.py dry-run
python studies/cross-model/generate.py --help
```

`replay` checks the frozen prompts, ledgers and source digests, then recomputes the independent Python answers against the archived native Tabular outputs at all 270 coordinates. It also checks the executable wrong expression for each indicator. Every control must yield a wrong value on at least one held-out ledger. The calibration contains designed errors; a model’s behavior must be measured with its own drafts.

Generation sends only the common instruction, Chinese business question, schema, relationship directions and matrix context. Model calls receive no transaction rows, calibration formulas, reference answers or prior responses. The two held-out ledgers are withheld from generation and screening. The source and freeze archive contain both ledgers for independent replay, so anyone with the study files can inspect them.

## Model runs

The offline dry run builds all 40 request payloads without credentials or network calls. Each model gets ten fresh first attempts with a 4,096-token output cap. A single draft supplies both screening arms and both held-out evaluations.

| CLI model | Backend and pinned target | Decoding |
|---|---|---|
| `openai` | OpenAI Responses API, `gpt-5.5-2026-04-23` | Medium reasoning effort, temperature omitted, streaming and response storage disabled. |
| `groq` | Groq API, `openai/gpt-oss-120b` | Medium reasoning effort, requested temperature 0, top-p 1 and seed 42. Groq treats temperature 0 as 10⁻⁸. |
| `qwen-coder-7b` | Local llama.cpp b8500, Qwen2.5-Coder-7B-Instruct Q4_K_M | Temperature 0, top-k 1, top-p 1, repeat penalty 1 and seed 42. |
| `phi4-mini` | Local llama.cpp b8500, Phi-4-mini-instruct Q4_K_M | Same local decoding settings and 8,192-token context window as Qwen. |

The hosted runs need `OPENAI_API_KEY` and `GROQ_API_KEY` respectively. The open-weight run pins the Groq endpoint and model ID. Its response receipt records the served ID and fingerprint when returned. The provider supplies no verified weight digest. The local runs use the project’s locked GGUF files under `DAXLAB_LLM_HOME` or the directory supplied with `--runtime-dir`. The provider references cover the [OpenAI model](https://developers.openai.com/api/docs/models/gpt-5.5), [Groq model](https://console.groq.com/docs/model/openai/gpt-oss-120b) and [Groq temperature handling](https://console.groq.com/docs/openai#temperature).

After the freeze has been committed and credentials are available, this command collects the ten OpenAI drafts. Select another CLI model from the table for its ten drafts. Keep the output directory when resuming so the runner can recognize previously recorded attempts.

```console
python studies/cross-model/generate.py run --model openai --out runs/cross-model
```

## December 6 protocol amendment

Four medium-effort responses (01, 07, 08, 10) used all 4,096 output tokens for reasoning and returned no measure. The provider returned no receipt for 06 after a connection error. The original ten attempts, their native checks and their hashes are preserved in `runs/cross-model/archives/openai-4096-first-pass.zip`. Output limits in the Responses API cover reasoning as well as visible tokens. [OpenAI reasoning guide](https://developers.openai.com/api/docs/guides/reasoning)

The amended comparison uses the same prompts, ledgers, references and screen coordinates. Each new request starts a fresh conversation. Its model receives only the frozen public instructions and task. The medium arm carries forward the five original delivered formulas (02–05 and 09) and requests fresh drafts for 01, 06, 07, 08 and 10 with a 16,384-token ceiling. The low arm runs all ten at 16,384 tokens on the same dated GPT-5.5 snapshot. The two local GGUF baselines use their original 4,096-token ceiling and frozen greedy decoding. The open-weight 120B run and counterexample reduction are deferred.

The ten-task medium result therefore describes a two-stage collection policy. Report it alongside the original collection yield. Only the five newly requested medium tasks share the same ceiling with their low-effort counterparts, and those five were selected by their original delivery outcome. The comparison supports descriptive counts by indicator. Every accepted first response is scored as received, including responses with an incorrect formula. Transport retries, output truncation, definition errors and wrong values are recorded separately.

| Model setting | Returned a formula | Executable on all ledgers | All 27 checks correct | Wrong on held-out ledgers among executable formulas |
|---|---:|---:|---:|---:|
| GPT-5.5 medium, two-stage | 10/10 | 10/10 | 10/10 | 0/10 |
| GPT-5.5 low, 16,384 tokens | 10/10 | 10/10 | 10/10 | 0/10 |
| Qwen2.5-Coder-7B | 10/10 | 4/10 | 0/10 | 4/4 |
| Phi-4-mini | 10/10 | 0/10 | 0/10 | Undefined |

Among Qwen's four executable formulas with a hidden error, the detail-only screen accepted none and the mixed screen accepted one. On task 07, Qwen returned BLANK for Ash on April 8, 2025, where the required returning-buyer count was zero. The mixed screen omitted this detail. The GPT settings had no hidden-wrong formulas, and Phi had no executable formulas from which to estimate a screen miss rate. Both GPT settings passed all 135 coordinates on the five indicators collected at the same 16,384-token cap.

### Replaying the four settings

[Download the recorded runs](recordings.zip). The bundle includes the 4,096-token pilot, the 15 follow-up requests, both local runs, the full native responses and the indicator-by-indicator comparison. Its manifest lists the SHA-256 digest of each file. To reproduce the comparison offline from the repository root, extract it into a fresh directory:

```console
python -m zipfile -e studies/cross-model/recordings.zip runs/cross-model-replay
python studies/cross-model/compare.py --root runs/cross-model-replay --replay
```

Open `runs/cross-model-replay/comparison/comparison.md` for the results. For a new collection, `python studies/cross-model/followup.py dry-run` constructs the 15 amended OpenAI requests offline. Its `run` command resumes collection from the original study directory and records individual attempts and their retry counts.

## Planned counterexample reduction

Reduction starts with a model draft for which all six detail cells are correct and at least one aggregate value is wrong. Record the exact failing aggregate coordinates and the mismatch kind at each one, distinguishing an unexpected blank, an unexpected number and two unequal numbers. Keep the candidate expression, relationship roles, date selection and entity order fixed. The Python reference and native DAX reference must continue to agree.

Run `ddmin` on declared removable units, testing partitions and their complements. A deletion is legal only when the remaining ledger satisfies the task contract, preserves the six named detail coordinates and retains valid dimension keys and relationships. Accept a smaller case only when all six details still pass, the same subtotals or grand total fail with the same mismatch kinds, the other aggregates still pass, and the native engine raises no errors. Finally test each remaining legal single-unit deletion and save its verdict. Report **1-minimal** only if every such deletion loses the signature. Record the allowed removal units with the witness so the minimality claim has a reproducible scope.
