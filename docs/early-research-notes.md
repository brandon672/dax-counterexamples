# The two-task prototype

Version 0.1.0 checked distinct buyers and receipt dates. Each task had a reference measure, an equivalent expression and a seeded mistake. A single Codex conversation also supplied two candidate expressions. The prototype did not pin the model snapshot. It verified that an observed discrepancy could be replayed and explained on a small ledger.

The search changed transactions, filters or both. For a failing case, it rolled back each change in turn and recorded whether the discrepancy survived. Both prototype task contracts specify zero for an empty selection. A cell that passes on these prepared inputs can still fail on another ledger. [Prototype report](prototype-report.html)

Two questions carried into the twelve-task benchmark. How many wrong measures can a four-cell screen detect? Can showing the transactions behind a wrong cell help a model fix its answer on a new ledger? The larger benchmark pinned the models, saved their responses and used distinct development and held-out ledgers. [Implemented protocol](PROTOCOL.md) · [Original pilot task notes in Chinese](pilot-task-notes.zh-CN.md)

The prototype uses `Payments` and `Calendar`; benchmark task 04 uses `P` and `D`. Use `python lab.py daxlab prompt --task receipts` to inspect the prototype contract.
