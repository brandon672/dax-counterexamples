# Research questions still open

**Can a mixed-level check catch failures on ledgers written outside the project?** On a closing-balance ledger, a Qwen response passed six account-day checks and returned BLANK for an expected total of 155. A mixed-level screen caught it. On the preceding study of 36 responses, both six-cell screens caught all five confirmed executable errors. The contrast is worth testing on independently authored tasks and ledgers. [Closing balances](paper/en/closing-balances.pdf) · [Six-cell audit](paper/en/six-cell-audit.pdf)

The external-ledger workflow already accepts two tasks. On task 05 a participant chooses an order month and follows the orders' receipts across later months. On task 07 a store breaking even has 0% margin, while a store with zero revenue has undefined margin. Locking the participant's expected result before revealing either reference makes disagreements inspectable. The published calibration uses two internally written ledgers. Independent participant results are still pending. [Participant guide](studies/external-pilot/AUTHOR.md) · [Organizer guide](studies/external-pilot/README.md)

A future evaluation should report its denominators at each step: independent authors, ledgers, distinct executable expressions, scorable cells, original passes lost and original failures corrected. These counts address different questions. The two published closing-balance responses that executed already illustrate how strongly a ledger's reporting dates can affect the outcome.

Completed studies, including the original use of feedback and blank-handling rules, are catalogued in the [research guide](docs/GUIDE.md) and [release history](CHANGELOG.md).
