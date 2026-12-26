# Paired commercial-model repair

When a model revises a faulty DAX measure, correcting one total can undo a calculation that already worked. We therefore tracked which cells changed in each direction for all seven commercial drafts that ran successfully but failed at least one held-out check.

Each model revised its own draft once in each of two independent arms, with temperature 0 and a 16,384-token output cap. Arm A identified the failing screening coordinates and supplied their expected and observed values. Arm B added one to three transactions from the screening ledger, so both prompts described the same numerical errors. Each score below counts correct answers across all nine coordinates on each of two held-out ledgers.

| Original model | Task | Original | Numeric feedback (A) | With transactions (B) |
| --- | --- | ---: | ---: | ---: |
| GPT-4.1 | 03 | 16 | 0 | 18 |
| GPT-4.1 | 05 | 0 | 0 | 0 |
| GPT-4.1 | 09 | 0 | 0 | 0 |
| GPT-4.1 mini | 02 | 10 | 12 | 7 |
| GPT-4.1 mini | 04 | 5 | 18 | 18 |
| GPT-4.1 mini | 07 | 16 | 12 | 12 |
| GPT-4.1 mini | 09 | 0 | 0 | 7 |
| **Correct cells out of 126** | | **47** | **42** | **62** |

The largest difference between arms came from preserving correct answers. With numeric feedback alone, A repaired 19 cells but lost 24 previously correct ones. Of those losses, 16 came from the GPT-4.1 revision on task 03, which failed every native matrix query and every individual-coordinate probe on both ledgers. The GPT-4.1 mini revision on task 09 failed to compile.

With the extra transactions, B gained 22 cells and lost seven. All seven revisions in B ran on both ledgers, but the result depended on the draft. Both arms reached 18/18 on mini task 04, while only B reached 18/18 on the full-size model’s task 03. On the mini model’s receipts measure, however, numeric feedback alone yielded more correct answers.

From the checkout root, one offline command verifies the screening witnesses, reconstructs the frozen requests and rescores the native recordings against the Python reference.

```sh
python studies/repair/repair.py replay
```

The protocol and all 14 payloads were fixed before collection in [requests.json](requests.json). To isolate what B received beyond the numeric feedback, [screen-feedback.json](screen-feedback.json) records just the additional transaction examples. For task 07, those were screening rows 1, 4 and 5. The public three-transaction demonstration uses a different ledger, so its rows never entered the repair prompt.

The reductions and single-deletion checks in [screen-witnesses.zip](screen-witnesses.zip) establish how those examples were selected. For each revision, [repairs.zip](repairs.zip) links the original API text and receipts to the engine evidence, covering all 28 native held-out recordings, grouped-query failure diagnostics and 252 scored cell transitions.
