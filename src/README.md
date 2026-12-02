# Source guide

The root launcher exposes the commonly used commands. To follow a run through the code, start with the command you ran and its scoring module.

| Topic | Entry point | Where to look next |
| --- | --- | --- |
| Twelve-task benchmark | [bench.py](bench.py) | [Experiment runner and scoring](experiment.py), [task definitions](../benchdata/) |
| Local workbench | [studio.py](studio.py) | [Browser interface](../studio/) |
| Custom ledgers | [ledger.py](ledger.py) | [Input and revision model](ledger_model.py), [native review](ledger_review.py) |
| Matrix evaluations | [matrix.py](matrix.py) | [DAX queries](matrix_queries.py), [coordinate scoring](matrix_score.py) |
| Experimental repairs | [Feedback study](feedback_study.py), [BLANK study](blank_study.py) | [Feedback rules](feedback_rules.py), [BLANK policy](blank_policy.py) |
| Independent ledger pilot | [pilot.py](pilot.py) | [Intake](pilot_intake.py), [paired scores](pilot_score.py) |

The closing-balance replay has its own [study runner](../studies/account-balance/run_balance.py) and [frozen observations](../studies/account-balance/evidence/). Run `python lab.py tools` for the available commands.
