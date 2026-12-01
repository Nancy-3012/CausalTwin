# First discovery experiments (simulated data, PCMCI+ with ParCorr, tau_max 3, alpha 0.01, physical priors)

Scripts: scripts/explore_discovery.py, scripts/explore_regime_discovery.py. One seed per case; exploratory, NOT the final evaluation.

1. All samples, scenario S2 (slowly degrading cooler), 90 and 365 days: 6 of 7 true observed links found, but the power -> oil link (lag 1)
   is weak (partial correlation about 0.03) and its sign was wrong once; ambient -> oil is missed; linear ParCorr adds extra links
   (lagged wind -> power, power -> power) because power is a nonlinear function of wind.
2. Reason: with a healthy cooler the oil is pinned near its setpoint, so power barely moves it. The power effect exists only where the cooler saturates (hot weather, high load).
3. Regime-conditioned discovery, regime = hot and windy (ambient >= 26 C and wind >= 8 m/s, exogenous variables only, so no selection bias):
   * S7 (hot, degraded cooler), 365 days, regime = 13.6 percent of samples: power -> oil lag 1 found, partial correlation +0.091, p 1.8e-14. All samples: not found.
   * S5 (hot, healthy cooler), regime = 17.8 percent: power -> oil NOT found, ambient -> oil found (+0.029). Consistent with a healthy cooler absorbing the power change.
4. Contemporaneous orientation inside the regime was unreliable (wind -o-o power, oil <-- bearing in one run); fixed by prior-based orientation (orient_with_priors).
Design consequence: the causal graph is regime dependent. The dynamic causal graph is a set of graphs indexed by exogenous operating regime (cool, hot, hot and windy ...).
Open: regime thresholds were chosen by me before looking at ground truth but not tuned; the final evaluation must declare them first. One seed only.
