# DAX Counterexample Lab

This lab checks DAX measures written by language models against small Power BI ledgers. One Qwen measure got all six daily account balances right and still missed the month-end total. The accounts last reported **94** on March 25 and **61** on March 29. The measure looked for both balances on March 31 and returned **BLANK** instead of **155**.

[Try the four-sale margin demo](https://brandon672.github.io/dax-counterexamples/) · [Read the closing-balance paper (PDF)](https://brandon672.github.io/dax-counterexamples/papers/closing-balances.pdf)

## Reproduce the closing balance

From the repository root, run this with Python 3.11 or later.

```console
python lab.py replay
```

The command replays archived Microsoft Tabular results and prints the path to the report. You can run it offline. To check your own measure, see the [workbench guide](docs/README.md).
