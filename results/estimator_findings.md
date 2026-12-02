# First estimator test (simulated data, exploratory, ONE seed per scenario; not the final evaluation)

Model: oil[t+1] = g(oil[t], power[t], ambient[t]) + noise, g a monotone gradient-boosting ensemble (8 block-bootstrap models), learned from OBSERVED columns only
(first 60 percent of 300 simulated days); what-if = rollout of 6 h under do(derate d), power replaced by min(power, (1 - d) * rated).
Test windows: last 40 percent, oil already >= 52 C and ambient >= 20 C. Truth: the true dynamics rolled from the true state with the same noise and a capped power.

| scenario | derate d | true reduction of 6 h peak oil (C) | causal twin: mean, MAE, bias, corr | correlation what-if: mean, MAE, bias |
|---|---|---|---|---|
| S7 hot, degraded cooler (875 windows) | 0.05 | 0.72 | 0.44, 0.32, -0.28, 0.90 | 0.00, 0.72, -0.72 |
| S7 | 0.10 | 1.20 | 0.66, 0.60, -0.54, 0.91 | 0.01, 1.20, -1.19 |
| S7 | 0.20 | 1.38 | 0.77, 0.70, -0.61, 0.92 | 0.02, 1.37, -1.37 |
| S2 slowly degrading cooler (124 windows) | 0.05 | 0.49 | 0.12, 0.39, -0.37, 0.71 | 0.04, 0.45, -0.44 |
| S2 | 0.10 | 0.59 | 0.16, 0.47, -0.43, 0.65 | 0.06, 0.54, -0.53 |
| S2 | 0.20 | 0.59 | 0.19, 0.46, -0.41, 0.62 | 0.06, 0.54, -0.54 |

Reading: the learned what-if captures direction and ranking of windows (correlation 0.9 in S7) and clearly beats the correlation what-if, which says a derate does almost nothing.
It UNDERESTIMATES the size of the effect (about 55 to 60 percent of the truth in S7, about 25 percent in S2). The bootstrap ensemble does not capture this bias.
True effects are small: a 20 percent cap lowers the 6 h peak by about 1.4 C in S7, so with a 57 C limit and a 30 percent cap the gate will often return TEST or ABSTAIN.
Possible causes (untested): piecewise-constant trees cannot resolve small power changes; attenuation from the 1 C rounding of oil[t]; observational confounding of power and cooler state.
Next: try a smooth grey-box model with a latent cooler-efficiency parameter (this is also the competing-cause variable for TEST), then re-measure.
