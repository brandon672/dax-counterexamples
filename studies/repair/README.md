# Paired commercial-model repair

Seven executable commercial drafts missed at least one held-out cell in the original study. Each model revised its own draft once per arm. A received the failing screening coordinates and their expected and actual values. B received the same feedback plus one to three screening transactions. Both arms used temperature 0 and a 16,384-token output cap. Each revision was scored on all nine coordinates of each of the two held-out ledgers.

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

A repaired 19 previously wrong cells and lost 24 previously correct cells. Its revision for GPT-4.1 task 03 failed each native matrix query and each individual-coordinate probe on both ledgers. This accounted for 16 lost cells. Its GPT-4.1 mini revision for task 09 failed to compile. B repaired 22 previously wrong cells and lost seven previously correct cells. All seven B revisions ran on both ledgers. Only mini task 04 reached 18/18 in both arms. Full-size task 03 also reached 18/18 in B.

Run the following command from the checkout root to verify the screen-only transaction witnesses, reconstruct the frozen requests and rescore the native recordings against the Python reference.

```sh
python studies/repair/repair.py replay
```

[requests.json](requests.json) contains the prospective protocol and the exact 14 payloads. [screen-feedback.json](screen-feedback.json) contains only the additional transaction examples sent to B. Task 07 uses screening rows 1, 4 and 5. The public three-transaction demonstration is from a different ledger. [screen-witnesses.zip](screen-witnesses.zip) records the corresponding screening reductions and single-deletion checks. [repairs.zip](repairs.zip) contains the original API response text and receipts, all 28 native hidden-grid recordings, grouped-failure diagnostics and the 252 scored cell transitions.
