# Grey-box estimator, first test (exploratory, one seed per scenario, simulator oracle)

Command: `python scripts/explore_greybox.py`. Model: src/cgt/greybox.py (observed columns only, latent cooler capacity re-estimated from the
last 3 days before each window). Truth: the simulator's own do(derate) with the same noise. Windows: oil >= 52 C and ambient >= 20 C.
All numbers are SIMULATED data. Target quantity: reduction of the 6 h peak oil temperature (degrees C).

| Scenario | Derate | True reduction | Grey-box mean | Bias | Correlation with truth | 80% interval covers truth |
|---|---|---|---|---|---|---|
| S7 (871 windows) | 5% | 0.73 | 0.54 | -0.19 | 0.94 | 74% |
| S7 | 10% | 1.20 | 0.89 | -0.31 | 0.95 | 77% |
| S7 | 20% | 1.39 | 1.04 | -0.35 | 0.95 | 78% |
| S2 (123 windows) | 5% | 0.50 | 0.37 | -0.14 | 0.89 | 81% |
| S2 | 10% | 0.60 | 0.48 | -0.12 | 0.82 | 83% |
| S2 | 20% | 0.60 | 0.49 | -0.11 | 0.81 | 81% |

Versus the tree model (results/estimator_findings.md): size recovered rises from about 55 to 60 percent to about 75 percent in S7, and from
about 25 percent to about 80 percent in S2.

Limits, stated plainly:
- The model form equals the simulator's form (it was taken from the Farm A analysis, but the simulator was built from the same analysis). This test shows
  the parameters and the hidden capacity can be recovered from observed data when the form is right. It does not test misspecification; that is
  what the Farm A held-out fit (R1) and a deliberately bent scenario are for.
- Heating/cooling time constants come out low-biased (cooling 3.9 h against 4.8 h), a known errors-in-variables effect of noisy observed oil.
- Capacity estimate correlation with truth is only 0.35 to 0.61: the capacity is weakly identified over 3 days. The effect estimate is still good
  because the effect depends on whether the cooler is saturated, which is well identified.
- The interval is slightly under-covering (74 to 83 percent for a nominal 80 percent). The gate must use a widened interval; calibrate this on
  training scenarios, not on the evaluation scenarios.
- One seed per scenario. The 200-scenario run is the real test.
