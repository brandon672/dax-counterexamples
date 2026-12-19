# Budgeted counterexample search

The [protocol](protocol.md) fixes the policies, signals, budgets and estimands before the new capture (commit `a5f2264`). The pool and some of its outcomes were already known from [the preceding audit](README.md#unranked-scenario-pool). The comparison measures ordering on these inputs. It does not estimate performance on unseen tasks.

Run `python lab.py probe search` to verify [the native recording](search.zip) and replay the four policies. Add `--traces runs/orders.json` to export zero-based pool indices and one-based first-hit costs. Each formula uses its own pool in the order returned by `scenarios(task_id, 1729)`.

One Power BI Desktop Tabular session opened 55 catalogs, served 4,512 requests in 4,512 batches and took 491.59 seconds. The 3,768 formula–probe combinations contain 8,724 observations. Replaying 20 paired order seeds per policy yields 4,400 trajectories without new engine calls.

## Previously exact formulas

Panel counts are distinct formulas flagged anywhere in the pool. The GPT-5.5 panel is included in the 27-cell exact panel. Original correctness applies only to that frozen grid. Each official reference must agree with the Python oracle and satisfy every applicable law.

| Panel | Formulas | Probes | Cells | Law | Combined | Runtime |
| --- | --- | --- | --- | --- | --- | --- |
| GPT-5.5 medium and low | 20 | 1368 | 3168 | 0 | 0 | 0 |
| All previously exact drafts | 24 | 1644 | 3816 | 0 | 0 | 0 |
| Official references | 10 | 684 | 1584 | 0 | 0 | 0 |

## Budget curves

Each cell gives the mean number of distinct formulas detected and the interpolated 10th–90th percentile range across scheduling seeds. All exhausts each pool. Law uses only candidate outputs. Combined also counts reference discrepancies. Runtime failures count toward cost only. Mean and median QFC and normalized area condition on reachable formula–seed pairs. For full cost N, area averages (N − QFC + 1) / N over every reachable pair. A dash indicates no reachable formula.

### Logical probes

**Frozen drafts (35)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 2.10 [0–4] | 3.85 [1.9–5.1] | 5.15 [3–7] | 6.30 [5–7] | 6.95 [6–8] | 7.35 [7–8] | 7.55 [7–8] | 8.00 | 5.17 | 3.00 | 0.9407 |
| Law | round_robin | 0.80 [0–2] | 0.80 [0–2] | 5.80 [4.9–6] | 5.80 [4.9–6] | 7.05 [7–7] | 7.35 [7–8] | 7.60 [7–8] | 8.00 | 5.42 | 3.00 | 0.9361 |
| Law | static_ast | 0.80 [0–2] | 1.30 [0–2] | 1.45 [0.9–2] | 1.80 [1–2] | 2.00 [2–2] | 2.00 [2–2] | 2.95 [3–3] | 8.00 | 24.44 | 25.00 | 0.6447 |
| Law | adaptive | 0.80 [0–2] | 0.90 [0–2] | 5.00 [4.9–5.1] | 6.05 [6–6.1] | 6.50 [6–7] | 8.00 [8–8] | 8.00 [8–8] | 8.00 | 4.43 | 3.00 | 0.9478 |
| Combined | random | 8.00 [7–9.1] | 9.10 [8–10] | 9.65 [8–11] | 10.25 [9–11] | 10.55 [9.9–11] | 10.85 [10–11] | 11.00 [11–11] | 11.00 | 1.98 | 1.00 | 0.9864 |
| Combined | round_robin | 8.05 [7–9] | 9.55 [8–11] | 10.00 [8.9–11] | 10.75 [10–11] | 10.85 [10–11] | 11.00 [11–11] | 11.00 [11–11] | 11.00 | 1.69 | 1.00 | 0.9904 |
| Combined | static_ast | 8.45 [8–9] | 9.40 [8.9–10] | 9.75 [9–10] | 9.90 [9.9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 11.00 | 3.45 | 1.00 | 0.9660 |
| Combined | adaptive | 8.45 [8–9] | 8.75 [8–9.1] | 9.15 [8–10] | 9.45 [9–10] | 9.70 [9–10] | 9.75 [9–10] | 10.75 [10–11] | 11.00 | 3.58 | 1.00 | 0.9642 |

**Faulty controls (10)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 1.50 [0–3.1] | 2.95 [1–5.1] | 4.15 [1.9–6.1] | 6.40 [4–9] | 7.50 [4.9–9.1] | 8.65 [8–10] | 9.20 [9–10] | 10.00 | 7.58 | 4.00 | 0.9057 |
| Law | round_robin | 0.00 [0–0] | 0.75 [0–1] | 3.30 [1.9–5] | 5.45 [3–7] | 7.85 [5–9.1] | 9.00 [8–10] | 9.30 [9–10] | 10.00 | 8.00 | 5.00 | 0.8999 |
| Law | static_ast | 1.00 [1–1] | 1.00 [1–1] | 1.00 [1–1] | 1.00 [1–1] | 1.00 [1–1] | 1.00 [1–1] | 4.00 [4–4] | 10.00 | 23.30 | 25.00 | 0.6767 |
| Law | adaptive | 1.00 [1–1] | 3.50 [2.9–4] | 5.90 [4.9–7] | 7.40 [6–9] | 7.90 [7–9] | 8.40 [8–9] | 8.95 [9–9] | 10.00 | 8.51 | 3.00 | 0.8927 |
| Combined | random | 4.65 [1.9–8] | 6.95 [3.9–10] | 8.60 [5.9–10] | 9.75 [9.9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.08 | 2.00 | 0.9843 |
| Combined | round_robin | 3.85 [1–6] | 5.50 [3–8.1] | 8.70 [5.9–10] | 9.65 [9–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.28 | 2.00 | 0.9816 |
| Combined | static_ast | 3.95 [1–6.1] | 5.20 [2.8–8] | 6.75 [6–8] | 8.05 [6.9–9] | 8.90 [8.9–9] | 9.00 [9–9] | 9.00 [9–9] | 10.00 | 4.92 | 2.00 | 0.9447 |
| Combined | adaptive | 3.95 [1–6.1] | 7.25 [6–8.1] | 8.95 [8–10] | 9.80 [9–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.07 | 2.00 | 0.9847 |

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

A physical edit costs two requests, a shared-ledger pair or triad one. An incomplete next probe earns no credit and cannot be skipped.

**Frozen drafts (35)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 2.00 [0–4] | 3.25 [0.9–5] | 4.35 [2.9–6.1] | 5.70 [4–7] | 6.70 [5.9–7.1] | 7.15 [6–8] | 7.45 [7–8] | 8.00 | 6.12 | 3.00 | 0.9385 |
| Law | round_robin | 0.80 [0–2] | 0.80 [0–2] | 5.80 [4.9–6] | 5.80 [4.9–6] | 6.85 [6.8–7] | 7.35 [7–8] | 7.60 [7–8] | 8.00 | 5.93 | 3.00 | 0.9405 |
| Law | static_ast | 0.80 [0–2] | 1.30 [0–2] | 1.45 [0.9–2] | 1.80 [1–2] | 2.00 [2–2] | 2.00 [2–2] | 2.95 [3–3] | 8.00 | 26.21 | 25.00 | 0.6886 |
| Law | adaptive | 0.80 [0–2] | 0.90 [0–2] | 5.00 [4.9–5.1] | 6.05 [6–6.1] | 6.45 [6–7] | 7.10 [7–7.1] | 8.00 [8–8] | 8.00 | 5.10 | 3.00 | 0.9493 |
| Combined | random | 6.45 [3.9–9] | 9.00 [7.9–10] | 9.30 [8–11] | 10.00 [8.9–11] | 10.50 [9.9–11] | 10.65 [10–11] | 11.00 [11–11] | 11.00 | 2.35 | 1.00 | 0.9845 |
| Combined | round_robin | 8.05 [7–9] | 9.55 [8–11] | 10.00 [8.9–11] | 10.20 [9–11] | 10.75 [10–11] | 10.85 [10–11] | 11.00 [11–11] | 11.00 | 1.78 | 1.00 | 0.9912 |
| Combined | static_ast | 7.85 [7–8] | 9.20 [8–10] | 9.60 [8.9–10] | 9.90 [9.9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 11.00 | 3.59 | 1.00 | 0.9710 |
| Combined | adaptive | 7.85 [7–8] | 8.75 [8–9.1] | 9.15 [8–10] | 9.15 [8–10] | 9.70 [9–10] | 9.75 [9–10] | 10.75 [10–11] | 11.00 | 4.33 | 1.00 | 0.9627 |

**Faulty controls (10)**

| Endpoint | Policy | 1 | 2 | 3 | 5 | 8 | 12 | 20 | All | Mean QFC | Median QFC | nAUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Law | random | 1.25 [0–3] | 2.30 [1–4] | 3.30 [1–5.1] | 5.15 [3.8–7.1] | 7.00 [4–9.1] | 8.20 [6.9–10] | 8.95 [8–10] | 10.00 | 9.16 | 5.00 | 0.9016 |
| Law | round_robin | 0.00 [0–0] | 0.75 [0–1] | 3.30 [1.9–5] | 4.65 [2–6] | 7.85 [5–9.1] | 8.80 [8–10] | 9.20 [9–10] | 10.00 | 9.18 | 6.00 | 0.9016 |
| Law | static_ast | 0.00 [0–0] | 1.00 [1–1] | 1.00 [1–1] | 1.00 [1–1] | 1.00 [1–1] | 1.00 [1–1] | 4.00 [4–4] | 10.00 | 24.12 | 25.00 | 0.7205 |
| Law | adaptive | 0.00 [0–0] | 3.50 [2.9–4] | 5.90 [4.9–7] | 6.30 [4.9–8] | 7.85 [7–9] | 8.35 [7.9–9] | 8.90 [8.9–9] | 10.00 | 9.57 | 3.00 | 0.8969 |
| Combined | random | 3.90 [1–6.2] | 6.30 [3–10] | 7.50 [3.9–10] | 9.45 [8.9–10] | 9.95 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.46 | 2.00 | 0.9823 |
| Combined | round_robin | 3.85 [1–6] | 5.50 [3–8.1] | 8.70 [5.9–10] | 9.50 [8.9–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.33 | 2.00 | 0.9839 |
| Combined | static_ast | 2.95 [0–5.1] | 5.20 [2.8–8] | 6.75 [6–8] | 8.05 [6.9–9] | 8.90 [8.9–9] | 9.00 [9–9] | 9.00 [9–9] | 10.00 | 5.03 | 2.00 | 0.9518 |
| Combined | adaptive | 2.95 [0–5.1] | 7.25 [6–8.1] | 8.80 [8–9.1] | 9.45 [8.9–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 [10–10] | 10.00 | 2.24 | 2.00 | 0.9851 |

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

Each policy cell gives the detection rate at five logical probes and mean QFC. The table includes every originally faulty draft, any newly flagged draft and all faulty controls. A dash means that even the full pool has no hit at that endpoint.

### Frozen drafts

| Task | Formula | Endpoint | random | round_robin | static_ast | adaptive |
| --- | --- | --- | --- | --- | --- | --- |
| 02 | GPT-4.1 mini | Law | 90% / 2.95 | 95% / 2.10 | 100% / 1.75 | 95% / 2.05 |
| 02 | GPT-4.1 mini | Combined | 100% / 1.30 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |
| 02 | Qwen2.5-Coder-7B | Law | 95% / 2.30 | 100% / 3.00 | 0% / 25.00 | 100% / 3.00 |
| 02 | Qwen2.5-Coder-7B | Combined | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |
| 03 | GPT-4.1 | Law | — | — | — | — |
| 03 | GPT-4.1 | Combined | 50% / 6.15 | 80% / 4.85 | 100% / 1.65 | 60% / 13.15 |
| 03 | Qwen2.5-Coder-7B | Law | — | — | — | — |
| 03 | Qwen2.5-Coder-7B | Combined | 85% / 3.05 | 100% / 2.45 | 0% / 25.00 | 0% / 14.00 |
| 04 | GPT-4.1 mini | Law | — | — | — | — |
| 04 | GPT-4.1 mini | Combined | 100% / 1.25 | 100% / 1.30 | 100% / 1.15 | 100% / 1.20 |
| 05 | GPT-4.1 | Law | 70% / 4.35 | 0% / 6.00 | 0% / 61.00 | 100% / 4.00 |
| 05 | GPT-4.1 | Combined | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |
| 07 | GPT-4.1 mini | Law | 70% / 4.85 | 100% / 2.50 | 80% / 3.35 | 100% / 2.50 |
| 07 | GPT-4.1 mini | Combined | 100% / 2.00 | 100% / 1.65 | 100% / 1.35 | 100% / 1.70 |
| 07 | Qwen2.5-Coder-7B | Law | 15% / 19.95 | 5% / 19.80 | 0% / 15.80 | 10% / 7.80 |
| 07 | Qwen2.5-Coder-7B | Combined | 90% / 2.85 | 95% / 2.35 | 90% / 2.75 | 85% / 3.30 |
| 09 | GPT-4.1 | Law | 95% / 2.25 | 90% / 3.50 | 0% / 38.55 | 0% / 10.05 |
| 09 | GPT-4.1 | Combined | 100% / 1.05 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |
| 09 | GPT-4.1 mini | Law | 100% / 2.45 | 100% / 3.00 | 0% / 25.00 | 100% / 3.00 |
| 09 | GPT-4.1 mini | Combined | 100% / 1.05 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |
| 09 | Qwen2.5-Coder-7B | Law | 95% / 2.25 | 90% / 3.50 | 0% / 25.10 | 100% / 3.05 |
| 09 | Qwen2.5-Coder-7B | Combined | 100% / 1.05 | 100% / 1.00 | 100% / 1.00 | 100% / 1.00 |

### Faulty controls

| Task | Formula | Endpoint | random | round_robin | static_ast | adaptive |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | control | Law | 100% / 2.45 | 100% / 3.00 | 0% / 13.00 | 100% / 2.00 |
| 01 | control | Combined | 100% / 1.90 | 100% / 2.15 | 95% / 2.95 | 100% / 1.65 |
| 02 | control | Law | 70% / 4.35 | 0% / 6.00 | 100% / 1.00 | 100% / 1.00 |
| 02 | control | Combined | 100% / 1.30 | 100% / 1.35 | 100% / 1.00 | 100% / 1.00 |
| 03 | control | Law | 70% / 4.35 | 0% / 6.00 | 0% / 37.00 | 100% / 5.00 |
| 03 | control | Combined | 100% / 2.20 | 100% / 2.75 | 80% / 4.00 | 100% / 2.20 |
| 04 | control | Law | 70% / 4.75 | 45% / 5.85 | 0% / 25.65 | 50% / 7.10 |
| 04 | control | Combined | 95% / 3.10 | 70% / 4.05 | 0% / 25.55 | 80% / 4.45 |
| 05 | control | Law | 45% / 9.25 | 75% / 5.50 | 0% / 25.25 | 75% / 4.40 |
| 05 | control | Combined | 100% / 2.10 | 100% / 2.45 | 55% / 5.10 | 100% / 2.20 |
| 06 | control | Law | 75% / 4.50 | 80% / 4.55 | 0% / 13.25 | 85% / 2.90 |
| 06 | control | Combined | 95% / 2.25 | 100% / 2.35 | 75% / 3.80 | 100% / 1.80 |
| 07 | control | Law | 15% / 30.10 | 0% / 34.20 | 0% / 53.70 | 0% / 46.95 |
| 07 | control | Combined | 90% / 2.45 | 95% / 2.25 | 100% / 1.90 | 100% / 2.50 |
| 08 | control | Law | 70% / 5.00 | 80% / 4.60 | 0% / 25.25 | 75% / 4.10 |
| 08 | control | Combined | 95% / 2.25 | 100% / 2.35 | 100% / 1.90 | 100% / 2.10 |
| 09 | control | Law | 35% / 8.40 | 65% / 7.75 | 0% / 25.55 | 55% / 9.20 |
| 09 | control | Combined | 100% / 2.10 | 100% / 1.90 | 100% / 1.70 | 100% / 1.60 |
| 10 | control | Law | 90% / 2.65 | 100% / 2.55 | 0% / 13.35 | 100% / 2.45 |
| 10 | control | Combined | 100% / 1.20 | 100% / 1.20 | 100% / 1.35 | 100% / 1.20 |

## Case inventory

The last three columns count disjoint outcomes per formula. Remaining probes are consistent and exact. Runtime errors are reported independently.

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
