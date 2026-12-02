# Evaluation 2 (pre-registered, commit 4c6ca9b) and the paired replication. SIMULATED data, 200 runs and 2,400 decision moments each.

Commands: `python scripts/evaluate.py v2 run 2000 2039 && python scripts/evaluate.py v2 report` (alternative model fit, results/metrics_v2.json) and
`python scripts/evaluate.py paired run 2000 2039 && python scripts/evaluate.py paired report` (the Evaluation 1 engine on the same seeds and the same 2,400 moments, results/metrics_paired.json).
Evaluation 2 was pre-registered in results/PREREGISTRATION_v2.md before it ran. The paired run was decided after seeing Evaluation 2's result, so it is exploratory.

| Gate (method 3) | Evaluation 1 (seeds 1000 to 1039, one-step fit) | Paired replication (seeds 2000 to 2039, one-step fit) | Evaluation 2 (seeds 2000 to 2039, rollout fit) |
|---|---|---|---|
| Moments still overheating (no action: 24.2 / 22.8 / 22.8%) | 14.2% | 13.4% | 15.4% |
| Alarms avoided | 10.1% | 9.5% | 7.5% |
| Energy given up | 1.0% | 0.9% | 1.3% |
| Ineffective cuts | 40.5% | 44.6% | 57.2% |
| Abstains | 16.5% | 15.7% | 30.5% |
| Derates in healthy-cooler runs (S1 and S5) | 7% | 6 to 7% | 20 to 22% |
| Effective among preventable moments | 56% | 59% | 46% |

Paired differences on identical moments, one-step fit minus rollout fit, 95% bootstrap over runs: alarms avoided +2.0 points (1.0 to 3.0), abstains -14.8 points (-16.5 to -13.3), energy given up -0.4 points (-0.5 to -0.3), derates in healthy-cooler moments -14.1 points (-17.5 to -10.5).

## Pre-registered hypotheses for Evaluation 2
Held: H5 (positive control), H6, H7 (energy at most 60% of the always-acting model's). Not met: H1 (ineffective rate below the always-acting model), H2 (at least 60% of its avoided alarms: 51%), H4 (negative control: 20 to 22% derates in healthy-cooler runs against a 10% bar), H8 (avoided alarms within 2 points of Evaluation 1).

## What this means
- The one-step-fit engine reproduces Evaluation 1 on fresh seeds, so Evaluation 1 was not a lucky draw.
- The rollout fit predicts real turbine temperatures much better (results/r1_real_heldout.md) but makes the decisions worse in the simulator: it abstains twice as often and cuts power in a fifth of healthy-cooler moments, where cutting can only waste energy. Better temperature prediction did not give better decisions. The decisions depend on the effect of a power cut, which the two fits size differently; the one-step fit's effect sizes are the better calibrated against the simulator's truth, and the simulator is the only place where the effect of a cut is known.
- Decision: the shipped engine and the demo use the one-step fit. The rollout fit stays in the repository (GreyBoxOil.fit_rollout) as the real-data validation of the thermal model and as a reported alternative.
- Open inconsistency, stated plainly: the real-data check (R1) used the rollout fit, while the decision engine uses the one-step fit. On real turbine 21 the one-step fit predicted 6 h temperatures with an error of 3.4 C against 5.1 C for persistence (4.3 against 4.5 C near the limit). So the engine's thermal model is validated on real data less strongly than the rollout model is. This was not tuned away and is listed in the limits.
