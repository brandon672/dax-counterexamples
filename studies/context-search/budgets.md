# Budgeted counterexample search

The four policies eventually visit every probe, so the practical difference is how many failures a reviewer can find before the budget runs out. After inspecting the first comparison, we revised how the scheduler assigns risk to each axis and breaks ties between families. We fixed the [revised protocol](protocol.md) at commit `7fc09b4` and replayed the same observations, leaving performance on unseen tasks untested.

In 619.63 seconds, one Power BI Desktop Tabular session opened 55 catalogs and served 4,512 requests in 4,512 batches. Because the 3,768 formula–probe combinations already contain all 8,724 observations, replay across 20 paired seeds per policy yields 4,400 trajectories without further engine calls.

The command `python lab.py probe search` verifies [the native recording](evidence.zip) and replays all four policies. With `--traces runs/orders.json`, it also exports the zero-based indices of the selected probes and the one-based costs of first detection. Each index refers to the pool returned by `scenarios(task_id, 1729)` for that indicator.

## Previously exact formulas

Each of the last three columns counts a formula once if any probe flags it. The GPT-5.5 drafts also appear in the larger group of drafts that passed the original 27-cell grid, so the two rows overlap. For the official references, a pass requires agreement with the Python oracle as well as compliance with every applicable law.

| Panel | Formulas | Probes | Cells | Law | Combined | Runtime |
| --- | --- | --- | --- | --- | --- | --- |
| GPT-5.5 medium and low | 20 | 1368 | 3168 | 0 | 0 | 0 |
| All previously exact drafts | 24 | 1644 | 3816 | 0 | 0 | 0 |
| Official references | 10 | 684 | 1584 | 0 | 0 | 0 |

## Budget curves

Under **Law**, the candidate’s own outputs must contradict a business rule. **Combined** also credits a discrepancy with the reference, even when two wrong answers agree. An execution failure consumes budget without counting as a detection.

At each finite budget, the tables give the mean number of distinct formulas detected across scheduling seeds, with interpolated 10th–90th percentiles in brackets. **All** counts the formulas reachable when each pool is exhausted.

Only reachable formula–seed pairs contribute to the mean and median queries to first counterexample (QFC) and the normalized area (nAUC). A first hit at QFC counts toward every integer budget through the full cost N, so nAUC averages (N − QFC + 1) / N over those pairs. A dash marks a group with no reachable formula.

### Logical probes

A pair and a triad each cost one probe, even though a triad evaluates the measure on both parts and their union.

**Frozen drafts (35)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 2.10 [0–4] | 3.85 [1.9–5.1] | 5.15 [3–7] | 6.30 [5–7] | 6.95 [6–8] | 7.35 [7–8] | 7.55 [7–8] | 8.00 | 5.17 | 3.00 | 0.9407 |
| Law | round_robin | 2.75 [1–6] | 3.70 [1–6] | 4.65 [2–7] | 6.45 [5.9–7] | 7.15 [7–8] | 7.35 [7–8] | 7.65 [7–8] | 8.00 | 4.91 | 3.00 | 0.9439 |
| Law | static_ast | 1.25 [0–3] | 2.45 [0.9–4] | 3.35 [2–4] | 3.75 [3–4] | 3.95 [4–4] | 4.00 [4–4] | 6.90 [6.9–7] | 8.00 | 10.04 | 11.00 | 0.8600 |
| Law | adaptive | 1.25 [0–3] | 3.45 [2–5] | 4.95 [3–6] | 6.40 [6–7.1] | 7.30 [7–8] | 8.00 [8–8] | 8.00 [8–8] | 8.00 | 3.59 | 3.00 | 0.9601 |
| Combined | random | 8.00 [7–9.1] | 9.10 [8–10] | 9.65 [8–11] | 10.25 [9–11] | 10.55 [9.9–11] | 10.85 [10–11] | 11.00 [11–11] | 11.00 | 1.98 | 1.00 | 0.9864 |
| Combined | round_robin | 7.45 [7–9] | 8.60 [7–10] | 9.40 [8–11] | 10.65 [10–11] | 10.85 [10–11] | 11.00 [11–11] | 11.00 [11–11] | 11.00 | 1.88 | 1.00 | 0.9878 |
| Combined | static_ast | 7.75 [5.9–9] | 9.80 [9–11] | 10.70 [10–11] | 11.00 [11–11] | 11.00 [11–11] | 11.00 [11–11] | 11.00 [11–11] | 11.00 | 1.44 | 1.00 | 0.9938 |
| Combined | adaptive | 7.75 [5.9–9] | 8.85 [8–10] | 9.15 [8–10] | 9.75 [9–10.1] | 9.75 [9–10.1] | 9.75 [9–10.1] | 10.60 [10–11] | 11.00 | 3.80 | 1.00 | 0.9609 |

**Faulty controls (10)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 1.50 [0–3.1] | 2.95 [1–5.1] | 4.15 [1.9–6.1] | 6.40 [4–9] | 7.50 [4.9–9.1] | 8.65 [8–10] | 9.20 [9–10] | 10.00 | 7.58 | 4.00 | 0.9057 |
| Law | round_robin | 2.95 [0–5] | 3.95 [0.9–6.1] | 5.30 [2.9–8.1] | 7.05 [5–9] | 8.70 [8–10] | 9.05 [8–10] | 9.35 [9–10] | 10.00 | 6.39 | 3.00 | 0.9232 |
| Law | static_ast | 3.60 [2–5] | 5.20 [3–7] | 6.15 [5–7] | 6.60 [6–7] | 6.90 [6.9–7] | 7.00 [7–7] | 9.00 [9–9] | 10.00 | 7.66 | 2.00 | 0.9038 |
| Law | adaptive | 3.60 [2–5] | 6.10 [4.9–8] | 6.90 [5.9–8] | 7.80 [7–9] | 8.30 [7–9] | 8.55 [8–9.1] | 9.05 [8.9–10] | 10.00 | 7.37 | 2.00 | 0.9092 |
| Combined | random | 4.65 [1.9–8] | 6.95 [3.9–10] | 8.60 [5.9–10] | 9.75 [9.9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.08 | 2.00 | 0.9843 |
| Combined | round_robin | 7.05 [3.8–9.1] | 8.45 [5–10] | 9.35 [8–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 1.53 | 1.00 | 0.9922 |
| Combined | static_ast | 6.90 [5–9] | 9.10 [8–10] | 9.45 [9–10] | 9.70 [9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 1.55 | 1.00 | 0.9917 |
| Combined | adaptive | 6.90 [5–9] | 9.55 [8.9–10] | 9.70 [9–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 1.40 | 1.00 | 0.9942 |

**Official references (10)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Law | round_robin | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Law | static_ast | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Law | adaptive | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | random | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | round_robin | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | static_ast | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | adaptive | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |

### Cold native requests

A pair or triad on one ledger costs a single request, but a physical edit costs two because the engine must evaluate both versions. If the next probe exceeds the remaining budget, it earns no credit and the scheduler cannot skip ahead to a cheaper probe.

**Frozen drafts (35)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 2.00 [0–4] | 3.25 [0.9–5] | 4.35 [2.9–6.1] | 5.70 [4–7] | 6.70 [5.9–7.1] | 7.15 [6–8] | 7.45 [7–8] | 8.00 | 6.12 | 3.00 | 0.9385 |
| Law | round_robin | 2.40 [0–6] | 3.05 [1–6] | 3.90 [1–6] | 5.65 [3.9–7] | 7.00 [6.9–8] | 7.20 [7–8] | 7.55 [7–8] | 8.00 | 5.92 | 4.00 | 0.9406 |
| Law | static_ast | 1.25 [0–3] | 2.00 [0–3.1] | 2.85 [1.9–4] | 3.70 [3–4] | 3.95 [4–4] | 4.00 [4–4] | 6.55 [6–7] | 8.00 | 10.88 | 11.00 | 0.8771 |
| Law | adaptive | 1.25 [0–3] | 2.65 [1–5] | 3.60 [2–5] | 6.05 [5.8–7.1] | 6.95 [6–7.1] | 7.40 [7–8] | 8.00 [8–8] | 8.00 | 4.60 | 4.00 | 0.9553 |
| Combined | random | 6.45 [3.9–9] | 9.00 [7.9–10] | 9.30 [8–11] | 10.00 [8.9–11] | 10.50 [9.9–11] | 10.65 [10–11] | 11.00 [11–11] | 11.00 | 2.35 | 1.00 | 0.9845 |
| Combined | round_robin | 5.15 [0–8.1] | 8.20 [7–10] | 8.80 [7–11] | 9.85 [8–11] | 10.75 [10–11] | 10.95 [11–11] | 11.00 [11–11] | 11.00 | 2.36 | 2.00 | 0.9843 |
| Combined | static_ast | 6.10 [4.9–8] | 9.50 [8.9–10] | 10.15 [9–11] | 10.90 [10.9–11] | 11.00 [11–11] | 11.00 [11–11] | 11.00 [11–11] | 11.00 | 1.71 | 1.00 | 0.9918 |
| Combined | adaptive | 6.10 [4.9–8] | 8.10 [6–9.1] | 8.85 [8–10] | 9.65 [9–10] | 9.75 [9–10.1] | 9.75 [9–10.1] | 10.60 [10–11] | 11.00 | 4.86 | 1.00 | 0.9565 |

**Faulty controls (10)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 1.25 [0–3] | 2.30 [1–4] | 3.30 [1–5.1] | 5.15 [3.8–7.1] | 7.00 [4–9.1] | 8.20 [6.9–10] | 8.95 [8–10] | 10.00 | 9.16 | 5.00 | 0.9016 |
| Law | round_robin | 1.65 [0–5] | 3.25 [0–6] | 4.05 [0.9–6.1] | 6.40 [4–9] | 8.20 [6.8–10] | 8.95 [8–10] | 9.30 [9–10] | 10.00 | 7.82 | 4.00 | 0.9178 |
| Law | static_ast | 2.10 [1–4] | 4.75 [3–6.1] | 5.60 [5–7] | 6.40 [5–7] | 6.70 [6–7] | 6.95 [7–7] | 9.00 [9–9] | 10.00 | 8.74 | 3.00 | 0.9074 |
| Law | adaptive | 2.10 [1–4] | 5.40 [4–7.1] | 6.10 [4.9–8] | 7.45 [6–9] | 8.15 [7–9] | 8.40 [7–9.1] | 9.00 [8.9–9.1] | 10.00 | 8.59 | 2.00 | 0.9087 |
| Combined | random | 3.90 [1–6.2] | 6.30 [3–10] | 7.50 [3.9–10] | 9.45 [8.9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.46 | 2.00 | 0.9823 |
| Combined | round_robin | 4.20 [0–9.1] | 7.80 [4.9–10] | 8.65 [6.8–10] | 9.80 [9–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.03 | 2.00 | 0.9873 |
| Combined | static_ast | 4.95 [2.9–7] | 8.70 [7.9–10] | 9.30 [8–10] | 9.70 [9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 1.81 | 2.00 | 0.9900 |
| Combined | adaptive | 4.95 [2.9–7] | 8.65 [7.9–10] | 9.55 [8.9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 1.72 | 2.00 | 0.9912 |

**Official references (10)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Law | round_robin | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Law | static_ast | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Law | adaptive | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | random | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | round_robin | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | static_ast | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |
| Combined | adaptive | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 [0–0] | 0.00 | — | — | — |

## Individual formulas

For every originally faulty draft, any newly flagged draft and all faulty controls, each policy column pairs the detection rate at five logical probes with mean QFC. A zero rate can still accompany a later hit, while a dash means the full pool contains no hit at that endpoint.

### Frozen drafts

| Task | Formula | Endpoint | random | round_robin | static_ast | adaptive |
| --- | --- | --- | --- | --- | --- | --- |
| 02 | GPT-4.1 mini | Law | 90% / 2.95 | 95% / 2.85 | 100% / 1.90 | 95% / 1.95 |
| 02 | GPT-4.1 mini | Combined | 100% / 1.30 | 100% / 1.05 | 100% / 1.00 | 100% / 1.00 |
| 02 | Qwen2.5-Coder-7B | Law | 95% / 2.30 | 100% / 2.00 | 100% / 2.45 | 100% / 2.45 |
| 02 | Qwen2.5-Coder-7B | Combined | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |
| 03 | GPT-4.1 | Law | — | — | — | — |
| 03 | GPT-4.1 | Combined | 50% / 6.15 | 70% / 4.75 | 100% / 1.65 | 60% / 17.20 |
| 03 | Qwen2.5-Coder-7B | Law | — | — | — | — |
| 03 | Qwen2.5-Coder-7B | Combined | 85% / 3.05 | 100% / 3.00 | 100% / 2.70 | 15% / 12.05 |
| 04 | GPT-4.1 mini | Law | — | — | — | — |
| 04 | GPT-4.1 mini | Combined | 100% / 1.25 | 100% / 1.50 | 100% / 1.40 | 100% / 1.50 |
| 05 | GPT-4.1 | Law | 70% / 4.35 | 80% / 3.05 | 0% / 25.85 | 100% / 2.85 |
| 05 | GPT-4.1 | Combined | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |
| 07 | GPT-4.1 mini | Law | 70% / 4.85 | 85% / 3.00 | 100% / 1.65 | 100% / 1.60 |
| 07 | GPT-4.1 mini | Combined | 100% / 2.00 | 100% / 1.65 | 100% / 1.25 | 100% / 1.25 |
| 07 | Qwen2.5-Coder-7B | Law | 15% / 19.95 | 5% / 20.10 | 75% / 3.80 | 35% / 5.60 |
| 07 | Qwen2.5-Coder-7B | Combined | 90% / 2.85 | 95% / 3.55 | 100% / 2.20 | 100% / 3.25 |
| 09 | GPT-4.1 | Law | 95% / 2.25 | 90% / 2.70 | 0% / 16.60 | 10% / 8.35 |
| 09 | GPT-4.1 | Combined | 100% / 1.05 | 100% / 1.05 | 100% / 1.20 | 100% / 1.20 |
| 09 | GPT-4.1 mini | Law | 100% / 2.45 | 100% / 2.85 | 0% / 14.05 | 100% / 3.05 |
| 09 | GPT-4.1 mini | Combined | 100% / 1.05 | 100% / 1.05 | 100% / 1.20 | 100% / 1.20 |
| 09 | Qwen2.5-Coder-7B | Law | 95% / 2.25 | 90% / 2.70 | 0% / 14.00 | 100% / 2.90 |
| 09 | Qwen2.5-Coder-7B | Combined | 100% / 1.05 | 100% / 1.05 | 100% / 1.20 | 100% / 1.20 |

### Faulty controls

| Task | Formula | Endpoint | random | round_robin | static_ast | adaptive |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | control | Law | 100% / 2.45 | 100% / 2.85 | 100% / 1.00 | 100% / 1.00 |
| 01 | control | Combined | 100% / 1.90 | 100% / 2.00 | 100% / 1.00 | 100% / 1.00 |
| 02 | control | Law | 70% / 4.35 | 80% / 3.05 | 100% / 1.00 | 100% / 1.00 |
| 02 | control | Combined | 100% / 1.30 | 100% / 1.10 | 100% / 1.00 | 100% / 1.00 |
| 03 | control | Law | 70% / 4.35 | 80% / 3.05 | 0% / 13.45 | 100% / 3.50 |
| 03 | control | Combined | 100% / 2.20 | 100% / 1.40 | 100% / 1.10 | 100% / 1.05 |
| 04 | control | Law | 70% / 4.75 | 60% / 4.35 | 60% / 4.35 | 65% / 5.55 |
| 04 | control | Combined | 95% / 3.10 | 95% / 2.05 | 95% / 2.05 | 100% / 2.10 |
| 05 | control | Law | 45% / 9.25 | 55% / 4.90 | 100% / 2.85 | 90% / 3.05 |
| 05 | control | Combined | 100% / 2.10 | 100% / 1.90 | 100% / 1.40 | 100% / 1.40 |
| 06 | control | Law | 75% / 4.50 | 75% / 3.75 | 100% / 2.00 | 85% / 2.40 |
| 06 | control | Combined | 95% / 2.25 | 100% / 1.35 | 100% / 1.45 | 100% / 1.45 |
| 07 | control | Law | 15% / 30.10 | 15% / 31.25 | 0% / 34.75 | 5% / 43.95 |
| 07 | control | Combined | 90% / 2.45 | 100% / 1.50 | 100% / 1.50 | 100% / 1.55 |
| 08 | control | Law | 70% / 5.00 | 75% / 3.75 | 100% / 2.00 | 80% / 2.90 |
| 08 | control | Combined | 95% / 2.25 | 100% / 1.35 | 100% / 1.45 | 100% / 1.45 |
| 09 | control | Law | 35% / 8.40 | 65% / 5.35 | 0% / 13.55 | 55% / 8.80 |
| 09 | control | Combined | 100% / 2.10 | 100% / 1.50 | 75% / 3.40 | 100% / 1.75 |
| 10 | control | Law | 90% / 2.65 | 100% / 1.65 | 100% / 1.65 | 100% / 1.55 |
| 10 | control | Combined | 100% / 1.20 | 100% / 1.15 | 100% / 1.15 | 100% / 1.20 |

## Case inventory

Here each row counts probes for one formula, so several failures can reflect the same defect. The last three columns separate law violations, discrepancies found only by comparison and runtime errors. Every remaining probe satisfies its law and agrees with the reference.

**Frozen drafts**

| Task | Formula | Original 27 | Cases | Law | Oracle only | Runtime |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | GPT-5.5 medium | Exact | 60 | 0 | 0 | 0 |
| 01 | GPT-5.5 low | Exact | 60 | 0 | 0 | 0 |
| 02 | GPT-5.5 medium | Exact | 72 | 0 | 0 | 0 |
| 02 | GPT-5.5 low | Exact | 72 | 0 | 0 | 0 |
| 02 | GPT-4.1 mini | Wrong | 72 | 21 | 42 | 0 |
| 02 | Qwen2.5-Coder-7B | Wrong | 72 | 27 | 45 | 0 |
| 03 | GPT-5.5 medium | Exact | 72 | 0 | 0 | 0 |
| 03 | GPT-5.5 low | Exact | 72 | 0 | 0 | 0 |
| 03 | GPT-4.1 | Wrong | 72 | 0 | 9 | 0 |
| 03 | GPT-4.1 mini | Exact | 72 | 0 | 0 | 0 |
| 03 | Qwen2.5-Coder-7B | Wrong | 72 | 0 | 21 | 0 |
| 04 | GPT-5.5 medium | Exact | 72 | 0 | 0 | 0 |
| 04 | GPT-5.5 low | Exact | 72 | 0 | 0 | 0 |
| 04 | GPT-4.1 mini | Wrong | 72 | 0 | 54 | 0 |
| 05 | GPT-5.5 medium | Exact | 72 | 0 | 0 | 0 |
| 05 | GPT-5.5 low | Exact | 72 | 0 | 0 | 0 |
| 05 | GPT-4.1 | Wrong | 72 | 12 | 60 | 0 |
| 05 | GPT-4.1 mini | Exact | 72 | 0 | 0 | 0 |
| 06 | GPT-5.5 medium | Exact | 72 | 0 | 0 | 0 |
| 06 | GPT-5.5 low | Exact | 72 | 0 | 0 | 0 |
| 06 | GPT-4.1 | Exact | 72 | 0 | 0 | 0 |
| 07 | GPT-5.5 medium | Exact | 72 | 0 | 0 | 0 |
| 07 | GPT-5.5 low | Exact | 72 | 0 | 0 | 0 |
| 07 | GPT-4.1 mini | Wrong | 72 | 15 | 27 | 0 |
| 07 | Qwen2.5-Coder-7B | Wrong | 72 | 3 | 21 | 0 |
| 08 | GPT-5.5 medium | Exact | 72 | 0 | 0 | 0 |
| 08 | GPT-5.5 low | Exact | 72 | 0 | 0 | 0 |
| 09 | GPT-5.5 medium | Exact | 60 | 0 | 0 | 0 |
| 09 | GPT-5.5 low | Exact | 60 | 0 | 0 | 0 |
| 09 | GPT-4.1 | Wrong | 60 | 14 | 43 | 0 |
| 09 | GPT-4.1 mini | Wrong | 60 | 12 | 45 | 0 |
| 09 | Qwen2.5-Coder-7B | Wrong | 60 | 14 | 43 | 0 |
| 10 | GPT-5.5 medium | Exact | 60 | 0 | 0 | 0 |
| 10 | GPT-5.5 low | Exact | 60 | 0 | 0 | 0 |
| 10 | GPT-4.1 mini | Exact | 60 | 0 | 0 | 0 |

**Faulty controls**

| Task | Formula | Original 27 | Cases | Law | Oracle only | Runtime |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | control | — | 60 | 12 | 12 | 0 |
| 02 | control | — | 72 | 12 | 45 | 0 |
| 03 | control | — | 72 | 12 | 24 | 0 |
| 04 | control | — | 72 | 14 | 10 | 0 |
| 05 | control | — | 72 | 9 | 28 | 0 |
| 06 | control | — | 72 | 17 | 25 | 0 |
| 07 | control | — | 72 | 2 | 38 | 0 |
| 08 | control | — | 72 | 15 | 27 | 0 |
| 09 | control | — | 60 | 6 | 24 | 0 |
| 10 | control | — | 60 | 24 | 24 | 0 |

**Official references**

| Task | Formula | Original 27 | Cases | Law | Oracle only | Runtime |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | reference | — | 60 | 0 | 0 | 0 |
| 02 | reference | — | 72 | 0 | 0 | 0 |
| 03 | reference | — | 72 | 0 | 0 | 0 |
| 04 | reference | — | 72 | 0 | 0 | 0 |
| 05 | reference | — | 72 | 0 | 0 | 0 |
| 06 | reference | — | 72 | 0 | 0 | 0 |
| 07 | reference | — | 72 | 0 | 0 | 0 |
| 08 | reference | — | 72 | 0 | 0 | 0 |
| 09 | reference | — | 60 | 0 | 0 | 0 |
| 10 | reference | — | 60 | 0 | 0 | 0 |
