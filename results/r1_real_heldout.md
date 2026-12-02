# R1: held-out fit of the thermal model on REAL Farm A data (leave one turbine out)

Command: `CGT_FARMA_DIR=<Wind Farm A folder> python scripts/real_r1.py` (data not in the repo: CARE to Compare v6, CC BY-SA 4.0, EDP open data). REAL data, normal operation (status 0, training rows), no derating exists in these data.
Method: GreyBoxOil.fit_rollout on four turbines, test on the fifth. Open-loop 6 h rollouts from the observed oil temperature using the REAL power and ambient (no peeking at later oil), windows every 12 h of contiguous data, fleet cooler capacity.

| Held-out turbine | Windows | 6 h RMSE (C) | Persistence 6 h RMSE | Near-limit windows (oil >= 53, ambient >= 20) | RMSE | Persistence | 80% interval coverage (all / near-limit) |
|---|---|---|---|---|---|---|---|
| 0 | 1003 | 2.69 | 5.6 | 141 | 2.15 | 4.55 | 75% / 82% |
| 10 | 1026 | 2.96 | 5.8 | 178 | 2.87 | 5.3 | 65% / 68% |
| 11 | 854 | 2.34 | 5.92 | 168 | 2.55 | 4.37 | 78% / 74% |
| 13 | 905 | 2.44 | 5.15 | 207 | 2.18 | 3.68 | 80% / 86% |
| 21 | 742 | 2.39 | 5.12 | 137 | 2.26 | 4.54 | 78% / 80% |

1 h and 3 h errors and peak errors are in results/r1_real_heldout.json.

Reading: on every held-out turbine the model's 6 h error is about half of persistence (2.3 to 3.0 C against 5.1 to 5.9 C), and near the limit 2.2 to 2.9 C against 3.7 to 5.3 C. The 80 percent intervals cover 65 to 82 percent of outcomes, slightly narrow.
Fitted fleet parameters are stable across folds (setpoint about 53 to 54 C, heating time about 0.8 h, cooling time about 5 h, capacity 52 to 60 C).
Peak oil over 6 h is predicted with a mean absolute error of 1.3 to 1.8 C near the limit (ensemble peak, slightly high on average).

Method note (kept because it matters): a first version fitted one-step-ahead (results of that run were discarded in favour of this one) gave a 6 h held-out error of 3.4 C on turbine 21 against 5.1 C for persistence, and 4.3 C near the limit against 4.5 C. One-step fitting is biased by the whole-degree rounding and sensor noise; fitting on 6 h rollout error is not. The simulator evaluation v1 used the one-step fit; v2 (results/PREREGISTRATION_v2.md) uses the rollout fit.

Limits: real data contains no derating and no confirmed degraded cooler, so this checks the thermal prediction only. It does not show the effect of a derate. Capacity is a fleet value; per-turbine capacity re-estimation (3 days) gave a similar 6 h error (2.5 to 3.0 C) and is what the engine uses on the simulator.

Update: Evaluation 2 (results/evaluation_v2.md) showed that decisions made with the rollout fit are worse in the simulator, so the shipped decision engine uses the one-step fit. This R1 table therefore validates the rollout model, not the shipped engine's fit.
