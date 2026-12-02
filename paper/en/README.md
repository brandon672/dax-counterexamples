# Research papers

What does a passing DAX measure tell us about cells that were never checked? These papers trace that question from transaction examples to matrix totals.

| Study | What was tested | Read |
| --- | --- | --- |
| Benchmark | Two local models answered 12 tasks. Paired repair attempts tested whether showing the transactions behind a failed cell helped. | [Paper](benchmark-study.md) · [PDF](benchmark-study.pdf) |
| Date-axis study | Grouping by the date dimension moved Qwen from 3 to 17 correct cells out of 28. Subtotals and grand totals still failed. | [Paper](date-axis-study.md) · [PDF](date-axis-study.pdf) |
| Six-cell audit | Both six-cell screens used the same store ledger. Two held-out ledgers exposed five faulty responses. | [Paper](six-cell-audit.md) · [PDF](six-cell-audit.pdf) |
| Closing balances | A paired screen was transferred to an account-day matrix where each account's own latest balance contributes to the total. | [Paper](closing-balances.md) · [PDF](closing-balances.pdf) |

The intermediate experiments examined failed-draft diagnostics, BLANK-to-zero editing and the process for collecting independent ledgers. Each study guide includes the archived evidence and offline replay commands. [Feedback study](../../studies/feedback/README.md) · [BLANK policy](../../studies/blank-policy/README.md) · [Independent pilot](../../studies/external-pilot/README.md)

The PDFs use commands from the [v1.7.0 release](https://github.com/brandon672/dax-counterexamples/releases/tag/v1.7.0). For a checkout of the current branch, use the [command guide](../../docs/GUIDE.md).
