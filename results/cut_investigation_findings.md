# Why the rollout fit cuts power on healthy-cooler moments (diagnosis only, written 2 Dec 2026)

No engine, threshold or policy code was changed. Two read-only scripts were added: `scripts/investigate_cuts.py` and `scripts/investigate_cuts2.py`. All numbers are SIMULATED (Gearbox simulator, S1_baseline and S5_hot_summer, seeds 2000 to 2039, 960 moments per fit). Seeds 2000 to 2039 have now been seen several times, so they can serve as a tuning set only, never as a test set.

Commands: `python scripts/investigate_cuts.py S1_baseline 2000 2039`, same for `S5_hot_summer`, and `python scripts/investigate_cuts2.py` (S1, seeds 2000 to 2019, 240 moments per fit).

## What "healthy and cool" means here
Moments are chosen with oil temperature between 53 and 56.5 C and ambient at least 20 C, so they are never cool. The limit is 57 C, so the margin is 0.5 to 4 C. The cooler is healthy (full capacity), the turbine is not far from the limit. The mean true 6 h peak is 55.0 C.

## Finding 1: the cuts are not caused by a wrong capacity estimate
Across S1 and S5 the rollout fit estimates cooler capacity at 1.06 times the truth (median), and in the saved evaluation runs it was never below 0.8 times the truth. It is not mistaking a healthy cooler for a degraded one. Its capacity interval is narrower than the one-step interval (median width 50 against 54) and covers the truth in 73 percent of moments (one-step: 100 percent).

## Finding 2: the predicted risk is about twice the real risk
Pooled S1 and S5, 960 moments per fit, true alarm rate 6.2 percent:

| | One-step fit | Rollout fit |
|---|---|---|
| Mean predicted alarm risk (no derate) | 0.059 | 0.129 |
| Share of moments with predicted risk above the 0.10 target | 15% | 40% |
| Ability to rank risky moments (AUC for the true alarm) | 0.70 | 0.69 |
| Decisions CLEAR / ABSTAIN / ACT | 818 / 79 / 63 | 577 / 185 / 198 |
| Actual alarm rate when predicted risk is 0.30 to 0.60 | 28% | 16% |

The two fits rank moments equally well. The rollout fit is shifted upward, so more moments cross the 0.10 line. This is a calibration problem, not a ranking problem.

## Finding 3: the shift comes from the fitted dynamics, not from capacity, inputs or noise
S1, seeds 2000 to 2019, 240 moments per fit. Predicted 6 h peak minus true peak, with one ingredient swapped at a time:

| Variant | One-step bias (C) | Rollout bias (C) | Rollout alarm prob |
|---|---|---|---|
| Engine as shipped | -0.04 | +0.36 | 0.124 |
| True future power and ambient instead of analog futures | 0.00 | +0.40 | 0.118 |
| Also the true cooler capacity | -0.06 | +0.41 | 0.113 |

Real alarm rate in this sample: 5.4 percent. The 95 percent interval for the rollout bias with true inputs and true capacity is +0.26 to +0.55 C (moment-level bootstrap, so slightly narrow); for the one-step fit it is -0.18 to +0.06 C. Process and measurement noise levels are the same for both fits (about 0.46 and 0.40 C). So giving the engine the true future and the true capacity does not remove the problem. The fitted global parameters of the rollout fit make the model run about 0.4 C warm at the peak, and because moments sit 0.5 to 4 C below the limit, 0.4 C roughly doubles the alarm probability.

## Finding 4: "unnecessary" is a hindsight label and applies to both fits
Among ACT moments the true alarm rate without action was 2 percent (one-step) and 5 percent (rollout). So 95 to 98 percent of cuts from either fit were not needed in hindsight. This is expected when the policy acts at a predicted risk above 10 percent. The useful question is whether the predicted risk is honest. For the one-step fit it is close to honest in the 0.10 to 0.30 band (predicted 10 to 30, actual 12 percent). For the rollout fit it is not (actual 7 percent).

## What this means for the plan
1. The main fix is risk calibration, not a stricter gate. A stricter gate on top of a risk that is inflated by two would remove cuts at random, including useful ones.
2. The calibration must use only information the engine has in deployment: a backtest on held-out recent history, no simulator oracle. That also works on real Farm A data, so the rollout fit keeps its real-turbine accuracy (R1: 2.3 to 3.0 C against 5.1 to 5.9 C for persistence).
3. Gate additions are still worth testing on validation seeds: a larger minimum benefit, and a benefit-versus-energy rule.
4. Limits of this diagnosis: simulated data only; 13 true alarms in the S1 diagnostic sample; the bias is shown for S1 only in Finding 3 (S5 appears in Findings 1, 2 and 4 pooled).

## Pre-declared plan before any change (so the fix cannot be tuned after the fact)
Splits. Training: first 60 percent of each run (as now). Validation (tuning allowed): seeds 2000 to 2039. Test (never run, one run only): seeds 4000 to 4039, all five scenarios.

Candidates, evaluated on validation seeds only:
- C0: rollout fit as is.
- C1: rollout fit plus backtest calibration of the predicted peak distribution (offset and noise scale estimated on a held-out block of the training window).
- C2: C0 plus gate changes (minimum risk reduction raised above 0.02, and risk reduction per energy lost must exceed a ratio chosen on validation).
- C3: C1 plus C2.
- Reference: the one-step fit as shipped.

Selection rule, fixed now: choose the candidate with the lowest cut rate in S1 and S5 among those that (a) keep overheating avoided within 1 percentage point of C0 or better, (b) keep the unsafe rate (CLEAR or ACT followed by a true alarm) no higher than C0's by more than 1 percentage point (see amendment below), (c) abstain in no more than 25 percent of moments overall, and (d) keep real-turbine R1 6 h error no worse than 3.0 C. If none qualifies, ship the one-step fit and report the failure.

Metrics reported for every candidate on both splits: alarms avoided, unnecessary healthy-turbine cuts, abstentions, energy lost, unsafe recommendations, ineffective cuts (peak drop below 0.3 C), R1 error.

## Amendment A1 (2 Dec 2026, before any candidate was run)
Criterion (b) originally said "zero unsafe recommendations". That cannot hold for any version of this system: the existing evaluations already show unsafe rates of 3.1 percent (rollout fit, evaluation 2) and 5.8 percent (original fit, replication), because CLEAR and ACT decisions are sometimes followed by a true alarm. Promising zero would be a claim the data cannot support, so the rule is replaced by "no worse than C0 by more than 1 percentage point", and the unsafe rate is reported for every candidate.

Implementation notes (also before any run): C1 is implemented as `cgt.calibration.peak_offset` (oracle-free back-test on the training window, 60 moments in the decision region) applied through `assess(peak_offset_c=...)`. In a 6-run prototype the estimated offset was -0.31 to -0.69 C for the rollout fit and about 0 for the one-step fit, matching the bias found in Finding 3. Per-moment engine outputs and oracle outcomes for every derate are stored by `scripts/calibrate_eval.py` so gate variants (C2, C3) are evaluated offline on identical moments.
