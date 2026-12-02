# Gross margin by date axis

Microsoft Power BI Desktop Tabular (msmdsrv) 17.0.83.18. The ledger contains 6 transactions across 3 stores. Each layout has 9 expected cells.
The calendar spans 61 days. Sales occurred on 5 store-days. The scoring domain excludes the other 178 store-days without transactions.
Store-day rows, store subtotals, and the grand total use the full ledger. Scores compare a transaction-based calculation with a native reference measure. The author's monthly filters and hand-calculated expectations are archived separately in lock.json.

Candidate: initial-qwen-coder-7b-07. [Original measure](candidate.json) · [Queries](request.json) · [Native response](native.json)
Candidate expression SHA-256: 3770b720ee51998d4fde30e0ec1ff0f213bbf3ea29564b39ea6ad71a2b3b08d6.

## Scores

A cell enters the numeric comparison when the transactions, context, and both references agree. A candidate evaluation error counts as a failure. Definition and batch errors are recorded separately.

| Date field | Layout | Passed / scorable | Mismatch | Evaluation error | Excluded | Unexpected rows |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Fact date | Single cell | 2/9 | 7 | 0 | 0 | 0 |
| Fact date | Matrix | 2/9 | 7 | 0 | 0 | 0 |
| Date dimension | Single cell | 6/9 | 3 | 0 | 0 | 0 |
| Date dimension | Matrix | 6/9 | 3 | 0 | 0 | 0 |

## Paired cell comparisons

| Left → right | Comparable | Left only | Right only | Both correct | Both failed | Excluded |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fact date · Single cell → Matrix | 9 | 0 | 0 | 2 | 7 | 0 |
| Date dimension · Single cell → Matrix | 9 | 0 | 0 | 6 | 3 | 0 |
| Single cell · Fact date → Date dimension | 9 | 0 | 4 | 2 | 3 | 0 |
| Matrix · Fact date → Date dimension | 9 | 0 | 4 | 2 | 3 | 0 |

## Cell results

Gross margins are displayed as percentages. The raw ratios are in evaluation.json. BLANK and 0% are distinct results. A dash marks a missing observation.

### Fact date · Single cell


| Store | Date or level | Transaction IDs | Revenue | Cost | Python reference | Native reference | Candidate value | Visible dates | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| North Station | 2026-11-05 | 310 | 0 | 18 | BLANK | BLANK | BLANK | 61 | Pass |
| North Station | Store subtotal | 310 | 0 | 18 | BLANK | BLANK | BLANK | 61 | Pass |
| South Bank (Store 2) | 2026-10-30 | 222 | 60 | 60 | 0% | 0% | BLANK | 61 | Mismatch |
| South Bank (Store 2) | 2026-11-05 | 242 | 40 | 20 | 50% | 50% | BLANK | 61 | Mismatch |
| South Bank (Store 2) | Store subtotal | 222, 242 | 100 | 80 | 20% | 20% | BLANK | 61 | Mismatch |
| Jiangwan | 2026-10-30 | 101, 102 | 200 | 160 | 20% | 20% | BLANK | 61 | Mismatch |
| Jiangwan | 2026-11-02 | 113 | 300 | 120 | 60% | 60% | BLANK | 61 | Mismatch |
| Jiangwan | Store subtotal | 101, 102, 113 | 500 | 280 | 44% | 44% | BLANK | 61 | Mismatch |
| Company | Grand total | 101, 102, 113, 222, 242, 310 | 600 | 378 | 37% | 37% | BLANK | 61 | Mismatch |

### Fact date · Matrix


| Store | Date or level | Transaction IDs | Revenue | Cost | Python reference | Native reference | Candidate value | Visible dates | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| North Station | 2026-11-05 | 310 | 0 | 18 | BLANK | BLANK | BLANK | 61 | Pass |
| North Station | Store subtotal | 310 | 0 | 18 | BLANK | BLANK | BLANK | 61 | Pass |
| South Bank (Store 2) | 2026-10-30 | 222 | 60 | 60 | 0% | 0% | BLANK | 61 | Mismatch |
| South Bank (Store 2) | 2026-11-05 | 242 | 40 | 20 | 50% | 50% | BLANK | 61 | Mismatch |
| South Bank (Store 2) | Store subtotal | 222, 242 | 100 | 80 | 20% | 20% | BLANK | 61 | Mismatch |
| Jiangwan | 2026-10-30 | 101, 102 | 200 | 160 | 20% | 20% | BLANK | 61 | Mismatch |
| Jiangwan | 2026-11-02 | 113 | 300 | 120 | 60% | 60% | BLANK | 61 | Mismatch |
| Jiangwan | Store subtotal | 101, 102, 113 | 500 | 280 | 44% | 44% | BLANK | 61 | Mismatch |
| Company | Grand total | 101, 102, 113, 222, 242, 310 | 600 | 378 | 37% | 37% | BLANK | 61 | Mismatch |

### Date dimension · Single cell


| Store | Date or level | Transaction IDs | Revenue | Cost | Python reference | Native reference | Candidate value | Visible dates | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| North Station | 2026-11-05 | 310 | 0 | 18 | BLANK | BLANK | BLANK | 1 | Pass |
| North Station | Store subtotal | 310 | 0 | 18 | BLANK | BLANK | BLANK | 61 | Pass |
| South Bank (Store 2) | 2026-10-30 | 222 | 60 | 60 | 0% | 0% | 0% | 1 | Pass |
| South Bank (Store 2) | 2026-11-05 | 242 | 40 | 20 | 50% | 50% | 50% | 1 | Pass |
| South Bank (Store 2) | Store subtotal | 222, 242 | 100 | 80 | 20% | 20% | BLANK | 61 | Mismatch |
| Jiangwan | 2026-10-30 | 101, 102 | 200 | 160 | 20% | 20% | 20% | 1 | Pass |
| Jiangwan | 2026-11-02 | 113 | 300 | 120 | 60% | 60% | 60% | 1 | Pass |
| Jiangwan | Store subtotal | 101, 102, 113 | 500 | 280 | 44% | 44% | BLANK | 61 | Mismatch |
| Company | Grand total | 101, 102, 113, 222, 242, 310 | 600 | 378 | 37% | 37% | BLANK | 61 | Mismatch |

### Date dimension · Matrix


| Store | Date or level | Transaction IDs | Revenue | Cost | Python reference | Native reference | Candidate value | Visible dates | Result |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| North Station | 2026-11-05 | 310 | 0 | 18 | BLANK | BLANK | BLANK | 1 | Pass |
| North Station | Store subtotal | 310 | 0 | 18 | BLANK | BLANK | BLANK | 61 | Pass |
| South Bank (Store 2) | 2026-10-30 | 222 | 60 | 60 | 0% | 0% | 0% | 1 | Pass |
| South Bank (Store 2) | 2026-11-05 | 242 | 40 | 20 | 50% | 50% | 50% | 1 | Pass |
| South Bank (Store 2) | Store subtotal | 222, 242 | 100 | 80 | 20% | 20% | BLANK | 61 | Mismatch |
| Jiangwan | 2026-10-30 | 101, 102 | 200 | 160 | 20% | 20% | 20% | 1 | Pass |
| Jiangwan | 2026-11-02 | 113 | 300 | 120 | 60% | 60% | 60% | 1 | Pass |
| Jiangwan | Store subtotal | 101, 102, 113 | 500 | 280 | 44% | 44% | BLANK | 61 | Mismatch |
| Company | Grand total | 101, 102, 113, 222, 242, 310 | 600 | 378 | 37% | 37% | BLANK | 61 | Mismatch |
