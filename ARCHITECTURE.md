# Architecture (v0.3, status as of 2 Dec 2026, 15:00 IST)

Purpose: a causal digital twin of a wind-turbine gearbox that decides, when oil temperature heads for a limit, whether to ACT (smallest safe power
derate) or ABSTAIN (cause or effect too uncertain, schedule an inspection). TEST is future work. All simulated results are labelled SIMULATED; real data is Wind Farm A
of CARE to Compare (CC BY-SA 4.0) and is used for calibration and held-out checks only.

## Data flow
```
Farm A SCADA (real, not committed) --calibrate--> results/calibration.json --> SIMULATOR (src/cgt/sim) --> observed columns + hidden truth
observed columns ----------------------------> DISCOVERY (src/cgt/discovery.py, PCMCI+ with priors, regime masks)  -> regime graph
observed columns ----------------------------> GREY-BOX MODEL (src/cgt/greybox.py) -> what-if rollouts under do(derate)
recent 3 days + history ---> ENGINE (src/cgt/engine.py) -> Receipt {CLEAR | ACT | TEST | ABSTAIN, bounds, candidates, safety checks}
Receipt + truth -----------> ORACLE (src/cgt/oracle.py, verification and scoring only) -> verified outcome
```
The engine never reads columns named `*_true`, `*_hidden`, `power_uncapped` or `alarm_true` (see `observed_columns`). The oracle is the only module that does.

## Components and contracts
| Module | Responsibility | Input | Output |
|---|---|---|---|
| `sim/gearbox.py` | Calibrated simulator, do(derate), ground truth | `SimConfig` | DataFrame (observed plus truth columns), `ground_truth()` JSON |
| `discovery.py` | Lagged causal discovery with physical priors, regime masks | observed DataFrame | edge list with lags, signs, p-values |
| `greybox.py` | Smooth capacity-limited cooler model; latent cooler capacity; rollouts | observed oil, power, ambient | `members` (parameter sets), `capacity_recent`, `rollout` |
| `engine.py` | Candidate derates, alarm probability and bounds, safety envelope, gate, test ranking | `recent` (3 days), `hist`, `Policy` | `Receipt` (dict-serialisable) |
| `oracle.py` | True outcome of a decision under the same noise | sim, df, index, derate | verification dict, observed rows for a test |
| `config.py` | Declared thresholds (`Policy`) and Farm A column map | n/a | `POLICY` |

Planned, not built yet: `evaluate.py` (200-scenario four-method run writing `results/metrics.json`), `api.py` (FastAPI) and `dashboard/` (Streamlit), evidence-receipt
rendering, regime detection, R1/R2/R3 real-data scripts.

## Decision gate (engine.assess)
1. Support check: oil and ambient inside the training range plus 3 C, else ABSTAIN.
2. Hidden cooler capacity: point estimate and profile-likelihood interval (widened by a declared factor of 8 for autocorrelated residuals) from the last 3 days.
3. For each derate on a 2.5 percent grid up to the 30 percent cap: alarm probability over (analog future power and ambient paths) x (process noise) x (bootstrap parameter sets) x (capacity low, estimate, high).
4. CLEAR if the worst plausible alarm probability is within target; CLEAR with a watch note if only the central estimate is within target.
5. ACT: smallest derate whose central probability meets the target, whose robust share (fraction of hypotheses meeting the target) is at least 80 percent, which lowers the central
   probability by at least 2 percentage points, and whose next grid step also meets the target.
6. (TEST is future work, see handoff C5: in evaluation v1 it fired in 3 of 2,400 moments and a passive-watch alternative did not narrow the capacity interval. The ranking code remains but is not a shipped feature.) Otherwise, if even the central estimate cannot reach the target under the cap: ABSTAIN (inspection). If it can, rank diagnostics by expected information gain (bits, equal prior over low and high
   capacity, Gaussian outcome); TEST when the best test reaches the declared 0.10 bits and the capacity interval is wider than 1 C; else ABSTAIN.
7. Cost never relaxes safety: energy cost is reported for every candidate but only ranks candidates that already pass.

## Justification of heavier components (build skill 2.1)
- Grey-box model over gradient boosting: size of the derate effect recovered rose from about 55 to 60 percent (S7) and about 25 percent (S2) to about 75 and 80 percent (results/greybox_findings.md, one seed, simulator).
- Capacity-limited cooler form: a proportional-regulation form could not reproduce the hot, high-power corner of Farm A (handoff E9).
- Bootstrap parameter ensemble and capacity hypotheses: they produce the bounds the gate needs; effect of removing them on false-ACT rate is to be measured in the 200-scenario run.

## Known weaknesses (honest)
- Model form is shared with the simulator; misspecification is tested only on real data (R1, planned) and in bent scenarios (planned).
- Capacity is weakly identified from observational data (correlation with truth 0.35 to 0.61); the gate's TEST path exists because of this.
- First vertical slice (results/slice_findings.md): 3 of 3 ACT decisions in the healthy-cooler hot-summer scenario (S5) were verified as no benefit. This is the false-ACT rate the 200-scenario run must measure.

## Safety
Offline analysis and simulation only. No connection to a real turbine controller. The oil limit (57 C), target alarm probability (10 percent) and derate cap (30 percent) are operator-style assumptions, labelled as such.

## Which fit ships (evaluations 1 and 2)
The decision engine uses `GreyBoxOil.fit` (one-step error). `GreyBoxOil.fit_rollout` (6 h rollout error) predicts real Farm A temperatures far better (R1) but made decisions worse in the simulator
(results/evaluation_v2.md: abstains twice as often, derates 20 to 22 percent of healthy-cooler moments). Measured, not assumed: both fits were evaluated on identical moments. The real-data check R1 therefore validates the rollout model;
the one-step model's real-data fit is weaker (turbine 21: 3.4 C error at 6 h against 5.1 C for persistence). Stated in the limits.

## Future work: TEST (diagnostic) and the cooler-return signal
TEST is not a shipped feature (handoff C5). A stepped derate cannot separate a healthy from a degraded cooler in this thermal structure, and watching natural operation did not narrow the capacity interval.
The concrete path forward: a cooler-return temperature signal (gear oil inlet temperature) makes the hidden cooler state observable. Kelmarsh-type SCADA has it; Farm A does not (exploratory look at Kelmarsh turbine 1,
2019: inlet temperature falls from about 55 C at low power to about 37 C at full power while the oil temperature stays at about 51 to 52 C, so it tracks cooler duty). Using it would need a second data source and a changed simulator, and a real degraded-cooler event to validate against.

## Live analysis service (handoff C8, 3 Dec 2026)
Purpose: a person can enter a new situation and the real engine analyses it on the spot (the static demo only replays four precomputed moments).

Components and data flow
1. Browser (`site/app.js`, section "Try a situation of your own") posts JSON to `POST /api/analyze`.
2. Adapter: `site/api/analyze.py` (Vercel function, `BaseHTTPRequestHandler`) or `scripts/serve.py` (local, one command). Both call `cgt.service.handle_request(bytes) -> (status, json)`, which never raises and never returns a stack trace.
3. `cgt.service.analyze` validates the request, builds the 3-day input (modes below), runs `assess()` exactly as the evaluations do, and returns the same moment object the page already renders (receipt, forecast bands for all 13 cuts, correlation-model choice, and for simulated situations the oracle truth).
4. The page adds it as a fifth tab ("Your situation") and reuses the existing chart, slider, verdict and receipt code.

API contract
- Request, mode `situation`: `ambient_c` 10..40, `power_pct` 20..100, `cooler_pct` 50..100, `outlook` steady|rising|falling, `hour` 0..23, `seed` 0..9999. Builds 3 days of SIMULATED history plus the next 6 h with the calibrated simulator equations; the engine sees only the history. The 6 h that follow are used afterwards by the oracle for "Check against the simulator".
- Request, mode `data`: `csv` (header `oil,power,ambient`, 10 minute rows, power as share of rated 0..1, at least 433 rows, last 433 used), `hour` of the last row. No ground truth, so no simulator check.
- Response 200: `{ok, mode, decision, moment|null, oil_now, ambient_now, power_now_share, in_envelope, seconds, source, support, situation}`. Errors: 400 with a short message, 413 for bodies over 450 KB, 500 with a generic message.

Safety envelope (added for the service, declared before use)
- The headline evaluations only used moments with oil 53 to 56.5 C and ambient at least 20 C. In a development sweep of 240 random situations, 18 of 21 ACT decisions outside that range were ineffective, including a 27.5 percent cut on a cool night with a healthy cooler. So the service refuses (ABSTAIN, no forecast) when oil is outside 52 to 58 C or ambient is below 19 C. The engine's own data-support check still applies inside that range.
- Both checks are shown to the person; the refusal text states the tested range.

Model used by the service: fitted ahead of time on one simulated training run (`scripts/build_service_artifacts.py`: S7, seed 7001, 240 days, one-step fit, 4 bootstrap members). Artifacts in `src/cgt/service_data/`: `model.json`, `hist.npz` (training history for analog futures and the support check), `static_grid.npz` (the correlation model tabulated on a grid so scikit-learn is not needed at request time). Nothing is fitted at request time.

Deployment
- Vercel project root directory is `site`. The engine is copied into `site/cgt_engine` by `python scripts/sync_api.py` because the project root cannot see `src/`; `tests/test_service.py` fails if the copy is stale. The copy sits outside `api/` because every `.py` file in `api/` becomes its own function.
- Dependencies: `site/requirements.txt` (numpy, pandas, scipy; scipy is needed because capacity estimation uses a bounded least-squares). Measured unzipped size of these packages about 250 MB against Vercel's documented 500 MB limit for Python functions. Measured latency 0.2 to 0.4 s per analysis locally.
- Fallback: if the function is unreachable the page says so and the four precomputed examples still work. Local use: `python scripts/serve.py`.

Security boundaries (build skill 2.6)
- Public endpoint, no authentication, no database, no secrets, nothing written to disk, request bodies not stored by the application. Input is data, never instructions: every field is parsed and range-checked, free text is rejected, CSV cells must be numeric. Tested malformed inputs return a clean 400 (tests/test_service.py).
- Abuse limits: 450 KB body cap, at most 433 rows analysed, single request about 0.3 s of CPU. No rate limiting beyond what the host provides.

Known weaknesses
- Situations are generated by the same simulator family the engine was tested on, so the "build a situation" path shows the method working when the model form is right, not that real gearboxes follow it.
- Own-data mode applies a model fitted on simulated Farm A-like dynamics to arbitrary turbines; the support and envelope checks are the only guard. Power must be given as a share of rated.

## Dynamic causal graph panel (handoff C9, 3 Dec 2026)
- Offline: `scripts/graph_stability.py` simulates one 365-day run per cooler (S7 seed 5001, S5 seed 5002), cuts 20 rolling 120-day windows (fixed starts), runs PCMCI+ (ParCorr, tau_max 3, alpha 0.01, physical priors, prior-based orientation) per window and per regime, and records how often each directed link appears, its median partial correlation and sign agreement. A link is stable at frequency 0.80 or more. Regimes use exogenous variables only (all, ambient under 26 C, ambient at least 26 C with wind at least 8 m/s); a regime-window with under 1,500 samples is skipped and counted.
- `results/graph_stability.json` also holds the score against the simulator's observed true links (found, missed, extra) and the three pre-declared expectations; `scripts/export_graph.py` writes `site/data/graph_data.js` (links seen in 15 percent of windows or more). The browser draws it (`site/app.js`, section "causal graph panel"); there is no runtime discovery and nothing on the server.
- Why precomputed: Tigramite is GPL-3.0 and large, discovery takes seconds per window, and the live service has only oil, power and ambient (no wind). The graph is therefore a fixed analysis of simulated runs, not a function of the situation a judge enters.
- Relation to the engine: none at decision time. The engine uses the grey-box structure; the graph shows where data back it (power into oil in the hot, windy worn-cooler regime) and where they do not (ambient into oil is missed; extra links such as power into generator speed appear).
- Tests: `tests/test_graph.py` (pre-registration unchanged since the run, scored links equal the simulator's, site data equals the results file, stability arithmetic, physical priors hold).
