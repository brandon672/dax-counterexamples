# Paired feedback after a failed DAX draft

## Cohort and revision requests

Reconstruct the v1.0.0 repair plan from the frozen development records. Include all 16 first drafts that qualified for the generic execution failure message. The original model revises each draft in a fresh session. Keep the task, draft, system prompt and decoding settings fixed across conditions. Use greedy decoding, temperature 0, seed 42 and a limit of 768 output tokens. Retain malformed, truncated and non-executable responses under the original extraction and scoring rules.

1. **Generic message.** Repeat the exact failure message from the original experiment and collect a new response.
2. **Rule-based diagnostic.** Append the diagnostic to the generic message. Five rules check for an unknown qualified table, an unknown qualified column, a `FILTER` table passed to `DISTINCTCOUNT`, SQL-style `GROUP BY`, and a distinct count followed by `FILTER` without parentheses. When no rule matches, reuse the generic request, response and engine observations. This fallback adds no model call.
3. **Task-specific hint.** For the two selected Task 02 drafts, append one model-generated hint to the generic message. The hint for Qwen describes the sequence of business filters and the distinct count. The hint for Phi identifies the date table and the column argument. This comparison covers only these two drafts. The [request plan](recordings/plan.json) preserves the exact messages and their assignment.

The rules were developed after reviewing the original failures. At evaluation time they inspect only the expression and the public schema. They recognize a limited set of patterns and cannot validate arbitrary DAX. The three conditions differ in length as well as content.

## Collection and scoring

Freeze the [plan](recordings/plan.json) before generating revisions. It records the jobs, their assignment to feedback conditions, the transfer ledger digest, the model weights and the inference settings. Add one synthetic ledger per included task, retaining its original filters. The feedback step has no access to the transfer transactions or answers. The original held-out results are public, and the new ledgers have had no independent external review.

Use two primary outcomes per draft. First, does the extracted measure return a number or valid BLANK for every development, held-out and transfer cell? Second, does every transfer cell match the business reference? Also report exact agreement on the development and previously published held-out splits. The engine records compilation and evaluation together, so the results cannot establish a separate compilation rate.

For each cell, verify agreement between the reference DAX and the independent Python calculation before scoring the candidate. Apply the v1.0 extraction rules, numeric tolerance and BLANK policy. Any failed cell disqualifies that revision from a complete pass on its split.

## Paired analysis

Compare the generic and rule-based conditions across all 16 drafts and then across the subset where a rule matched. For each outcome, count gains, losses, joint passes and joint failures. Compare the three conditions only on the two Task 02 drafts. Each draft is one paired observation. Repeated cells, shared task descriptions and repeated use of the same model limit how far these results generalize.
