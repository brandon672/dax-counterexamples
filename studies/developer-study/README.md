# How much of a failing ledger helps a DAX developer?

**Proposed pilot · design materials only.** Nobody has been recruited, assigned, timed or scored. The schedules below describe design slots. The cards use recorded outputs on synthetic inputs. Neither the model revisions from the [repair experiment](../repair/README.md) nor the excluded [external models](../external-validation/README.md) supply human outcomes.

A developer who sees a wrong number knows where to look. A ledger can explain why the value changed, but its unrelated transactions also take time to inspect. We want to measure that trade-off directly, keeping the failing cell and its two numbers fixed.

## Question and material

The primary comparison is a **1-minimal ledger versus the full ledger** on time to a correct diagnosis. Repair success is the key secondary endpoint. We will also report both ledger formats against numeric feedback and retain effects in either direction. The study concerns debugging *after* someone has established an expected value. It does not measure how well a tester discovers faults without a reference.

All displays include the requirement, column types, relationship directions, original DAX, selected members, expected value and observed value. N ends there. F adds every fact row in the failing input. M adds just the surviving rows of a certified reduction, with identical headers and ordering. Show a single card at a time in the same local viewer, with the same font and window size. No colored clues, author labels, tooltips, proof, condition names or test results appear while a participant works.

| Task | Discrepancy on both ledgers | Full → minimal fact rows | Source |
|---|---|---:|---|
| P · Paying customers | Alder on 2 Feb 2024, expected 0, observed BLANK | 6 → 1 | GPT-4.1, 03, screening coordinate |
| R · Returning customers | A and I on 7 Sep 2032, expected 1, observed 0 | 15 → 2 | GPT-4.1 mini, 07, ordinary idle-store pair |
| O · Outstanding orders | Elm on 8 Apr 2025, expected 2, observed 1 | 12 → 2 | GPT-4.1, 09, screening coordinate |

We chose these development examples after inspecting the recorded discrepancies. The [screen reductions](../repair/screen-witnesses.zip) preserve an error class, so we additionally require identical numbers at the target on both versions. The screening example for returning customers would fail this stricter check. We instead use the expanded selection from the [ordinary pool](../context-search/evidence.zip), where a separate count of buyers with prior purchases supplies the expected value. The reduction certificate belongs to the original pair, even though the card shows only the failing coordinate. None of these three cases establishes that reduction improves developer performance.

From the checkout root, these commands check the layout, print the allocation plan and preview a single card. They read local evidence only and write no observations.

```sh
python -B studies/developer-study/design.py --check
python -B studies/developer-study/design.py --schedule
python -B studies/developer-study/design.py --card R M
```

## Authorization and allocation

Before inviting anyone, obtain the host's required ethics and data-handling approvals, permission to use the materials and a named study contact. Finalize the [participant sheet](participant.md), document compensation, and lock the protocol, software versions, nine rendered cards, rubric, evaluator and answer checksums. An independent DAX reviewer must reproduce the target cells on both inputs, test a valid correction and validate the grading fixtures. If any comparison fails, pause and revise the design before enrollment.

Plan for 18 consenting adults who can read the English instructions and have written DAX measures using CALCULATE within the past year. Exclude project contributors, people familiar with these tasks or answers and anyone assessed by the recruiting team for employment or grades. Check eligibility with yes/no questions before assignment. Recruit for a fixed four-week window or until 18 allocations, whichever comes first. Record shortfalls without filling withdrawn slots. This sample balances a feasibility study and offers limited precision for estimating effects.

Every person receives each task once and each format once. For each of the six display orders, the [builder](design.py) pairs three cyclic task orders. Across the complete plan every task order and every display order occurs three times, and each task × display combination occurs twice in every period. Consecutive display pairs are balanced in both directions. This fraction of the full crossing does not identify all interactions or eliminate learning.

An independent coordinator shuffles the 18 numbered schedule slips without replacement, seals the order before recruitment and releases the next slip after consent. Keep the allocation list away from graders. Participants can see how much evidence they have, so masking them to the display is infeasible.

## Session and scoring

Allow 50 minutes on a standardized offline workstation. Use five minutes for consent and instructions, three for an unrelated practice item on summing invoice lines, three twelve-minute periods, two one-minute resets and four minutes for debriefing. Offer breaks outside timed periods. Participants may stop at any time.

1. The facilitator reveals the entire card and starts a monotonic timer. Allow **300 seconds** for one submitted diagnosis. Ask for the faulty expression and a causal explanation specific to the shown output. Save the first submission and its elapsed seconds. Lock the response on submission or timeout, without telling the developer whether it was right.
2. Open the same plain-text editor for everyone. The card stays visible. Allow **420 seconds** for a single revised DAX expression, including after a missed diagnosis. No internet, AI, assistance, execution feedback, alternative ledgers or repository access. Clear the screen and clipboard between tasks. Give no hints or correctness feedback until all three periods end.
3. Two independent raters review shuffled diagnosis texts with the business brief and rubric, without the display labels, timing or repair outcomes. Redact incidental clues about the format where possible. Score 1 only when both the offending operation and its causal effect are identified. A third masked reviewer resolves disagreements. Keep both initial ratings and report disagreement. A correct repair never substitutes for a diagnosis.

| Task | Minimum causal explanation accepted by graders |
|---|---|
| P | The minimum customer ID is tested on a different population from the qualifying paid set. A populated raw ID can bypass the zero branch even when counting qualifying customers yields BLANK. |
| R | The single-store lookup becomes BLANK under a multiple-store selection. Filtering the current purchases to that single value removes the returning buyer. |
| O | Filtering the date dimension restricts opening dates before the status test runs. An order opened earlier can still be outstanding and has already disappeared from the input. |

For repair grading, two reviewers first reject hard-coded answers or edits outside the expression. Run the remaining submissions locally in an isolated, synthetic-only Tabular model using the task schema and evaluator from the [frozen comparison](../cross-model/README.md). Restrict evaluation to a single safe measure, without data sources or external functions. Keep the original dimensions and evaluate the target on the full and reduced facts. For P and O use the recorded matrix detail coordinate, and for R use the scalar right-hand selection of the original pair. Separately evaluate both archived nine-cell held-out matrices. Require all 20 checks to pass, distinguishing zero from BLANK, with no parse or engine errors and no lost previously correct cells. The archived checks are hidden from the session, though publicly available to prior readers. This operational success criterion cannot establish unrestricted correctness.

## Analysis and records

- For each participant, assign the diagnosis time in seconds if the first response is correct. Assign 300 to a wrong, missing or timed-out diagnosis after a fully delivered period. Compare M minus F within participants and report the mean paired difference, median, number of pairs, and the fraction correctly diagnosed within the cap. A negative time difference favors M. Label this a capped loss, since a quick incorrect answer receives the cap.
- For repair, a timeout, invalid expression, missing submission after a full period or incorrect result counts as failure. Report paired success-rate differences in percentage points and both discordant counts. Show all three contrasts, results by task and period, raw denominators, and the first-period-only comparison as a learning check.
- Use percentile intervals from 10,000 resamples of whole participant records with replacement, seed 1701, retaining each person's three periods together. Recompute each contrast on complete pairs only. Mark an interval unavailable for fewer than two pairs. Treat the intervals as descriptive for these fixed tasks. Never count individual cells, repeated evaluations or two raters as independent participants.
- A voluntary skip, failed display, interrupted clock or unresolved grader infrastructure error makes the affected endpoint unavailable. Do not count a reported skip as a failed submission. Do not retest an exposed task. Retain reasons and report incomplete pairs, including a sensitivity range assigning missing nonwithdrawn observations their best and worst possible scores. Remove withdrawn records in full. Report any imbalance or departure before interpreting outcomes.

The [blank CSV](observations.csv) contains only headers. Use a random study code unrelated to identity and the assigned design slot. Keep one row per period in a restricted, encrypted location **outside the repository**. Record elapsed seconds, binary ratings, correct and regressed checks (0–20), and binary exact repair. Use `complete`, `skipped` or `interrupted` for period status, `submitted`, `timeout`, `invalid` or `missing` for repair status, and `none`, `display`, `clock` or `grader` for incidents. Leave unavailable fields empty. The diagnosis timer reaches 300 on timeout. Keep free text and patches separate and code-linked only until grading.

Keep consent records separate from coded measurements. Give each person a private withdrawal code and remove their records on request up to 14 days after the last session. Destroy raw text, patches, withdrawal keys and any contact linkage after that deadline and completed grading, within 30 days of the final session. Retain only approved de-identified data for up to 12 months. Publish aggregate results only, suppressing groups smaller than five and any complementary counts that would reveal them. Obtain separate clearance for any public release. If the host requires a different retention policy, revise both documents before recruitment.
