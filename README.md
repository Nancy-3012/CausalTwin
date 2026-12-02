# Gearbox causal twin (SNH'26 AI-01), work in progress

A causal digital twin for a wind turbine gearbox that will recommend the smallest safe power derate
when the gearbox is heading towards a thermal limit, say what it costs in lost energy, and say when it
must test first (TEST) or refuse (ABSTAIN). Status: day 1 of 4. Simulator and calibration are done;
discovery, recommender, decision gate, evaluation and dashboard are not built yet.

**Safety:** offline analysis and simulation only. Never connect to a real turbine controller.

## What exists
| Part | Where | Status |
|---|---|---|
| Declared thresholds | `src/cgt/config.py` | done (limits are labelled assumptions) |
| Farm A loader | `src/cgt/data/farma.py` | done |
| Thermal calibration from real Farm A | `scripts/calibrate_from_farma.py`, `scripts/calibrate_dynamics_farma.py` | done |
| Calibrated simulator with ground truth | `src/cgt/sim/gearbox.py` | done |
| Fidelity tests (17) | `tests/test_sim_fidelity.py` | passing |
| Discovery, recommender, gate, evaluation, dashboard | not yet | planned |

## Real data and licence
Real data: CARE to Compare v6, Wind Farm A (EDP open data, 5 turbines, 10-minute SCADA), Zenodo, CC BY-SA 4.0 on the record read.
Raw files are NOT in this repo. Set `CGT_FARMA_DIR` to the `Wind Farm A` folder and run the scripts.
`results/farma_oil_by_power_ambient.csv` holds aggregated statistics only. Cite the dataset authors (Gueck, Roelofs, Faulstich) and EDP.

## What the real data does and does not tell us (measured)
* Farm A contains no derated operation: the data cannot show the effect of reducing power.
* Power is almost determined by wind (R2 0.94), so their effects are hard to separate observationally.
* The oil is held near 53 C by a thermostatic cooler once power passes about 45 percent; it rises further only on hot days at high power. The high-speed bearing rises steadily with power.
* Temperatures are recorded in whole degrees.
* The three labelled gearbox events show no thermal precursor in the weeks before them.

## Simulator (SIMULATED, not validated against a real derate experiment)
Capacity-limited cooler: the cooler removes the oil's excess above its setpoint up to a capacity that a hidden efficiency scales.
So a derate helps the oil a lot only when the cooler is saturated or degraded; with a healthy cooler it does almost nothing.
Parameters are measured from Farm A; the structural form is a modelling choice.

Calibration quality (`results/farma_dynamics_fit.json`, held-out turbine, open-loop 6 h):
RMSE 2.14 C against 3.79 C for a no-change prediction. Simulated vs real mean oil by power and ambient bin: RMSE 1.9 C.
**Known gap:** simulated idle oil runs about 3 C warmer than real; this does not affect the high-load regime where alarms occur.

## Reproduce
    pip install -r requirements-lock.txt && pip install -e . pytest
    pytest                                   # 17 fidelity tests, a few seconds
    CGT_FARMA_DIR="<path>/Wind Farm A" python scripts/calibrate_from_farma.py
    CGT_FARMA_DIR="<path>/Wind Farm A" python scripts/calibrate_dynamics_farma.py
    python scripts/export_ground_truth.py

## Disclosure
Built with AI assistance (Claude). Libraries: numpy, pandas, scipy, scikit-learn, tigramite (GPL-3.0), pytest. Ideas (not code) from public wind-thermal and causal-verification repositories are listed in the project handoff.
