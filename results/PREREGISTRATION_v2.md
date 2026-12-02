# Pre-registration of evaluation v2 (written 2 Dec 2026, before any v2 run)

What changed since v1 (results/PREREGISTRATION.md, commit 1f048a4, results in results/evaluation_v1.md, which stays the first headline):
1. The model's global parameters are fitted on open-loop 6 h rollout error (GreyBoxOil.fit_rollout) instead of one-step error. Reason: on real Farm A data (results/r1_real_heldout.md) the one-step fit gave a 6 h held-out error of 3.4 C against 5.1 C for persistence, while the rollout fit gave 2.3 to 3.0 C against 5.1 to 5.9 C across five held-out turbines. On the simulator the rollout fit recovers the cooling time constant better (4.58 h against 3.94 h one-step, true 4.78 h).
2. TEST is removed from the product (handoff C5). Method 4 is dropped. All remaining decisions are CLEAR, ACT or ABSTAIN.
Everything else is unchanged from v1: the thresholds (cgt.config.Policy and cgt.engine constants), the decision rule, the oracle, the moment selection, the metric definitions, the methods 1 to 3 (method 2 and 3 now use the rollout-fitted model; method 1 is unchanged).

## Design
- 200 runs: S1_baseline, S2_hidden_cooler, S4_regime_change, S5_hot_summer, S7_competing_causes x seeds 2000 to 2039 (never used before). Same simulator, 300 days, fit on the first 60 percent, up to 12 decision moments per run in the last 40 percent.
- Command: `python scripts/evaluate.py v2 run 2000 2039 && python scripts/evaluate.py v2 report` writes results/runs_v2/ and results/metrics_v2.json.

## Expected outcomes (written before the run)
- H1 (revised): method 3 has a lower ineffective-recommendation rate than method 2, bootstrap interval of the difference excludes zero. (The comparison with method 1 is dropped: method 1 acts too rarely for the rate to be estimated, see v1.)
- H2: method 3 avoids at least 60 percent as many overheating events as method 2.
- H4: in S1 and S5 method 3 derates in at most 10 percent of moments.
- H5: in S7 among preventable moments method 3 acts effectively in at least 40 percent.
- H6: method 1 is not better than method 3 on overheating remaining.
- H7 (new): method 3 energy lost is at most 60 percent of method 2's.
- H8 (new): the v2 model does not do worse than v1 on overheating avoided by method 3 by more than 2 percentage points (v1: 10.1 percent).
Hypotheses that fail are reported as failed. No claim about real turbines.
