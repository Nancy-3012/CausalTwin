# Pre-registration: dynamic causal graph (handoff change C9)

Written 3 Dec 2026, before any graph stability number was computed. The script `scripts/graph_stability.py` records the SHA-256 of this file in its results file.
All data are SIMULATED (the calibrated simulator, handoff E3). Raw real Farm A files are not in the workspace, so no real-data graph is claimed.

## What is computed
- Method: Tigramite PCMCI+ with ParCorr, tau_max 3, alpha 0.01, physical priors (`src/cgt/discovery.py`: nothing causes wind or ambient, bearing and gen_rpm are effects only), then `orient_with_priors`. Linear ParCorr is known to add links because power is a nonlinear function of wind (results/discovery_findings.md); this is reported, not hidden.
- Observed variables: wind, ambient, power, gen_rpm, oil, bearing. The cooler efficiency is hidden and never given to discovery.
- Data: one 365-day run per scenario, S7_competing_causes (degraded cooler, hot) seed 5001 and S5_hot_summer (healthy cooler, hot) seed 5002. These seeds have not been used for any other purpose.
- Stability: 20 rolling windows of 120 days, start days drawn with numpy default_rng(5100), uniform over the days that leave room for a full window (overlap allowed), same starts for every regime and scenario. Edge frequency = share of windows in which the edge is significant and survives orientation. An edge is STABLE when frequency is at least 0.80 (declared now; not tuned).
- Reported per edge: frequency, median partial correlation over the windows in which it appears, share of those windows with the same sign.
- Self links (oil to oil, power to power and so on) are persistence, not mechanism: computed, not drawn, not scored.

## Regimes (exogenous variables only, so conditioning adds no selection bias; declared before computing)
- ALL: every sample.
- MILD: ambient below 26 C.
- HOT_WINDY: ambient at least 26 C and wind at least 8 m/s (the threshold pair already declared in results/discovery_findings.md, not changed).
A regime-window with fewer than 1,500 usable samples is skipped and counted.

## Scoring against the simulator's true graph (`GROUND_TRUTH_EDGES`, observed links only)
True observed links: wind to power (lag 0), wind to gen_rpm (0), power to oil (1), ambient to oil (1), oil to bearing (0), power to bearing (0). A stable edge is TRUE if the pair and lag match exactly; otherwise EXTRA (including right pair at another lag). Reported: true links found stable, true links missed, EXTRA stable links, for every regime and scenario.

## Expectations declared now (from exploratory results E12; the run may contradict them)
- H1: S7, HOT_WINDY: power to oil (lag 1) is STABLE with positive sign.
- H2: S7, ALL: power to oil (lag 1) is NOT stable.
- H3: S5 (healthy cooler), HOT_WINDY: power to oil is NOT stable.
Each is reported as met or not met. If H1 is not met the panel says so and the claim "the graph depends on the regime" is withdrawn from the site.

## What the panel may claim
Only what this run shows, labelled SIMULATED, with the extra links and misses visible. It does not claim the discovered graph drives the decision engine: the engine uses the fixed grey-box structure (power and ambient into oil through a capacity-limited cooler). The graph is the explanation layer and a check that the structure the engine assumes is what the data supports.
