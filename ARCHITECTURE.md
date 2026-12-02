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
