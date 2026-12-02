# Pre-registration of the headline evaluation (written 2 Dec 2026, before any evaluation run)

Everything below is fixed before the first evaluation run. The pipeline code, thresholds and seeds listed here are not changed after the run starts;
if code changes after the SHA-256 recorded in results/metrics.json, the run is repeated in full and both hashes are reported. Results, misses included, are reported against these expectations.
All data in this evaluation are SIMULATED (oracle truth from the calibrated simulator). Nothing here is evidence about real turbines.

## Design
- Runs: 5 scenarios x 40 seeds = 200 runs. Scenarios: S1_baseline, S2_hidden_cooler, S4_regime_change, S5_hot_summer, S7_competing_causes. Seeds 1000 to 1039 (never used in development, which used seeds 3, 4, 5, 11).
- Each run: 300 simulated days (43,200 steps of 10 min). Models are fitted on the first 60 percent. Decision moments come from the last 40 percent.
- Decision moments: steps with observed oil between 53 and 56.5 C and ambient at least 20 C and at least 3 days of history; up to 12 per run, chosen by a seeded random draw (seed = run seed). Runs with fewer eligible moments contribute what they have.
- Oracle outcome: true alarm = true oil at or above 57 C at any step within the 36-step (6 h) horizon, same noise, same exogenous inputs, applying the method's action from the decision moment.
- Thresholds (cgt.config.Policy and cgt.engine constants, unchanged): oil limit 57 C, target alarm probability 0.10, horizon 36, max derate 0.30, min robust share 0.80, min information gain 0.10 bits, capacity interval inflation 8, minimum effect 0.02, derate grid 0 to 0.30 step 0.025.

## Methods, applied to the same moments
1. Correlation what-if: gradient-boosting regression of oil on power and ambient fitted on the training part. Recommends the smallest derate on the grid whose predicted peak oil over the horizon (analog future power) is below 57 C; no action if the prediction is already below 57 C; the maximum derate if none works.
2. Causal, no gate: the grey-box model at the estimated capacity, averaged over the bootstrap parameter sets (the engine's "central" probability). Smallest derate whose central alarm probability is at most 0.10; no action if already at most 0.10; the maximum derate if none works. Never tests, never abstains.
3. Causal with gate: engine.assess without TEST (a TEST outcome counts as no action).
4. Full system: engine.assess with TEST. A TEST applies a 20 percent derate for 12 steps, then re-assesses on the extended observations with a 24-step horizon, without a second TEST.
Reference: no action.

## Metrics (per method, over all moments, with 95 percent bootstrap intervals resampling runs)
- Overheating remaining: share of moments with a true alarm after the action (reference: no action).
- Overheating avoided: share of moments with a true alarm without action and none with the action.
- Energy lost: mean fraction of the horizon's energy given up.
- Ineffective-recommendation rate: among moments where the method derates (above 0), the share where the true peak oil falls by less than 0.3 C.
- Unsafe rate: share of moments where the method says CLEAR or ACT and a true alarm occurs after its action.
- Abstain rate and TEST rate.
- Preventable moments: true alarm without action and a derate of at most 0.30 would have prevented it (oracle). Action rate and effective-action rate among them.

## Expected outcomes (hypotheses, written before the run)
- H1: Method 3 has a lower ineffective-recommendation rate than methods 1 and 2, and the bootstrap interval of each difference excludes zero.
- H2: Method 3 avoids at least 60 percent as many overheating events as method 2.
- H3: Method 4 avoids at least as many overheating events as method 3, and its ineffective rate is not more than 2 percentage points higher.
- H4 (negative controls): in S1 and S5 (healthy cooler), method 3 derates in at most 10 percent of moments.
- H5 (positive control): in S7 among preventable moments, method 3 acts effectively in at least 40 percent.
- H6: Method 1 is not better than method 3 on overheating remaining.
Predictions about size of effects are deliberately not made. Any hypothesis that fails is reported as failed.

## Not claimed
No claim about real turbines, real derate effects, or real alarm limits. Graph SHD, precision and recall of discovery are evaluated in a separate script with its own pre-registration.
