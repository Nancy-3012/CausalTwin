# CausalTwin: a causal digital twin for wind turbine gearbox oil overheating

SpectoV National Hackathon SNH'26, AI track (Project ID SNH-AI-01). Individual entry by Nancy, Registration ID SNH-MRL7SW8W.

An AI that predicts what a power cut will do to a wind turbine gearbox, recommends the smallest power cut that keeps the oil below its limit, says what the cut costs in lost energy, and **refuses to act when the evidence is thin**.

Safety: offline analysis and simulation only. Never connect this to a real turbine controller.

## At a glance
| | |
|---|---|
| Live demo | https://causaltwin-site.vercel.app |
| Source code | https://github.com/Nancy-3012/CausalTwin |
| Documentation | this README, `ARCHITECTURE.md` (design and API), `JUDGES.md` (evidence per criterion), `CLAIMS.md` (every claim with its proof) |
| Tech stack | Python 3 (numpy, pandas, scipy, scikit-learn), a physics-based grey-box thermal model, a deterministic safety gate, a plain HTML, CSS and JavaScript site, Vercel serverless function for the live API |
| Tests | 74 automated tests (`pytest`) |
| Status | Working prototype on simulated data, checked on real turbine data for the temperature model only |

Headline result (simulated, 200 runs, 2,400 decision moments): with no action 24.3 percent of moments end in an alarm; with CausalTwin 14.2 percent, using 65 percent less energy than always cutting.

## The problem and the idea
Gearbox oil overheats on hot days at high load. The usual response is a fixed rule or a correlation model: "oil is hot when power is high, so reduce power". That fails when the cause is not power (a degraded cooler, a hot day) because cutting power then does little, and it wastes energy when the cooler is healthy.

This project is a causal digital twin: a physics-based thermal model whose cooler capacity is a hidden state estimated from recent data. For a moment in time it:
1. forecasts the oil temperature over the next 6 hours under many plausible futures,
2. asks "what if power were capped by d percent?" for each d from 0 to 30 percent,
3. recommends the smallest d that brings the alarm probability under target in every plausible explanation of the data (ACT), says no action is needed (CLEAR), or declines (ABSTAIN) when no safe, effective cut can be shown. Every decision comes with an evidence receipt.

The pitch in one line: it understands the consequences of its recommendation, quantifies its uncertainty, and knows when it should not act.

## Try it live
The demo page has a "Try a situation of your own" section. It calls the real decision engine (`POST /api/analyze`, `src/cgt/service.py`) on the spot, in two ways: sliders that build a simulated day (ambient temperature, power, cooler health, 6 h outlook), then "Check against the simulator" reveals what would really have happened; or paste 3 days of your own readings (`oil,power,ambient`, power as the share of rated). The twin refuses outside the range it was tested in (oil about 53 to 56.5 C, ambient 20 C or more). The hosted version is at https://causaltwin-site.vercel.app. Run it locally with `python scripts/serve.py` and open http://localhost:8000. Design, API and limits: `ARCHITECTURE.md`, section "Live analysis service".

## Dynamic causal graph
The demo page section "What causes what, and when" shows lagged cause-and-effect graphs found by PCMCI+ in three operating regimes (all weather, mild, hot and windy), for a worn and a healthy cooler, with how often each link appears across 20 rolling 120-day windows, scored against the simulator's true graph. Method, regimes, the stability rule and three expectations were declared before the run (`results/PREREGISTRATION_graph.md`; the results file records its hash and a test fails if it changes). All three expectations were met: power into oil is reliable only with a worn cooler in hot, windy weather. Regenerate: `python scripts/graph_stability.py` (about 9 minutes) then `python scripts/export_graph.py`. Results: `results/graph_stability.json`.

## Results (all SIMULATED unless marked REAL)
The simulator is calibrated on real data but is not a real turbine. No real data contains a derate, so the effect of a power cut can only be checked in the simulator, where the true effect is known (oracle).

Headline evaluation, pre-registered before it ran (`results/PREREGISTRATION.md`, commit 1f048a4). 200 runs, 2,400 decision moments, reference: with no action a true alarm occurs in 24.3 percent of moments.

| Method | Overheating remaining | Energy lost |
|---|---|---|
| Correlation what-if | 24.2% | 0.0% |
| Causal, no gate | 11.0% | 2.7% |
| Causal with gate (the product) | 14.2% | 1.0% |

The correlation model almost never acts (1.9 percent of moments) and avoids nothing. The gated twin gives up 65 percent less energy than the ungated causal model (exact values 0.96 against 2.72 percent) and avoids 76 percent as many alarms (10.1 against 13.2 percent). Full table, failed hypotheses and caveats: `results/evaluation_v1.md`.

Replication on fresh seeds with the same engine (exploratory): gate avoids 9.5 percent of moments' alarms against 10.1 percent in the headline run.

REAL data check (`results/r1_real_heldout.md`): on five held-out real turbines the rollout-fitted thermal model predicts 6 h oil temperature with an error of 2.3 to 3.0 C against 5.1 to 5.9 C for repeating the last reading.

## What did not work (reported, not hidden)
- **Better prediction did not give better decisions.** The model fit that predicts real temperatures best made worse decisions in the simulator (abstains 30.5 vs 15.7 percent, cuts power in 20 to 22 percent of healthy-cooler moments vs 6 to 7 percent). `results/evaluation_v2.md`.
- **Why:** that fit runs about 0.4 C warm at the 6 h peak, which doubles the predicted alarm risk near the limit (`results/cut_investigation_findings.md`). An oracle-free backtest calibration (`src/cgt/calibration.py`) halved the inflation and cut abstentions, but did not meet the pre-declared bar (`results/calibration_validation.md`). So the shipped engine uses the original one-step fit.
- **Open inconsistency:** the real-data check validates the rollout fit, not the shipped one-step fit (3.4 C against 5.1 C for repeating the last reading on turbine 21).
- About 40 percent of recommended cuts lower the true 6 h peak by less than 0.3 C. The simulator evaluation is pre-registered; four of seven hypotheses in the second evaluation failed and are listed as failed.
- **Unsafe calls exist:** 3 to 6 percent of moments end in a true alarm after a CLEAR or ACT decision. This is reported in every table.

## Limits
- The simulator shares its model form with the engine. Results show the method works when the structure is right, not that real gearboxes follow it.
- The causal graph (PCMCI+ with Tigramite, `src/cgt/discovery.py`) is an explanation layer, not an input to the decision engine, which uses a fixed grey-box structure. It was run on simulated data only (one run per cooler, 20 windows of 120 days), uses linear tests that add extra links, and misses ambient into oil in every regime. In the hot, windy regime with a worn cooler only 11 of 20 windows had enough readings. No real-turbine graph has been computed. Tigramite is GPL-3.0 and is used only by offline scripts, not by the website or the API; the licence consequence for this repository is still to be confirmed.
- The oil limit (57 C) is an assumption (`src/cgt/config.py`), not a manufacturer value.
- Farm A has no derated operation, so effects of a derate are never validated on real data.
- Idle simulated oil runs about 3 C warmer than real; this does not affect the high-load regime where alarms occur.
- **Future work (TEST):** a safe test derate to tell a degraded cooler from a healthy one was built and then removed from the product: in this thermal structure a small derate gives both explanations the same oil temperature (`results/watch_investigation_findings.md`). A cooler-return temperature signal (available in Kelmarsh-type SCADA, absent from Farm A) would make the hidden cooler state observable.

## Repository map
| Part | Where |
|---|---|
| Thermal model | `src/cgt/greybox.py` |
| Decision engine (CLEAR, ACT, ABSTAIN) and evidence receipt | `src/cgt/engine.py` |
| Calibration (backtest offset) | `src/cgt/calibration.py` |
| Simulator with hidden ground truth, oracle | `src/cgt/sim/gearbox.py`, `src/cgt/oracle.py` |
| Real data loader | `src/cgt/data/farma.py` |
| Causal graph | `scripts/graph_stability.py`, `scripts/export_graph.py`, `src/cgt/discovery.py` |
| Evaluations | `scripts/evaluate.py`, `scripts/calibrate_eval.py`, `scripts/calibrate_report.py` |
| Demo page and live analysis | `site/index.html`, `site/app.js`, `site/api/analyze.py`, `src/cgt/service.py` |
| Design and decisions | `ARCHITECTURE.md` |
| Every number | `results/` (pre-registrations, per-run files, metrics JSON, findings) |

## Reproduce
    pip install -r requirements-lock.txt && pip install -e . pytest
    pytest                                                      # 74 tests, about 20 seconds, including `tests/test_published.py`, which ties the numbers shown on the site and in this README to the results files and code constants
    python scripts/evaluate.py run 1000 1039 && python scripts/evaluate.py report   # headline evaluation
    python scripts/export_demo.py                               # rebuilds the four precomputed examples from the engine
    python scripts/serve.py                                     # site plus live analysis at http://localhost:8000
    python scripts/build_service_artifacts.py && python scripts/sync_api.py   # only if the engine changes: refit and copy for Vercel

Real-data steps need the dataset (not in this repo): set `CGT_FARMA_DIR` to the `Wind Farm A` folder, then run `scripts/calibrate_from_farma.py`, `scripts/calibrate_dynamics_farma.py`, `scripts/real_r1.py`.

## Data and licence
The code in this repository is MIT licensed (`LICENSE`). Evidence for judges: `JUDGES.md`; every claim with its proof: `CLAIMS.md`.

Real data: CARE to Compare v6, Wind Farm A (EDP open data, 5 turbines, 10-minute SCADA), Zenodo, CC BY-SA 4.0. Cite Gueck, Roelofs and Faulstich, and EDP. Raw files are not in this repo; `results/farma_oil_by_power_ambient.csv` holds aggregated statistics only. Libraries: numpy, pandas, scipy, scikit-learn, pytest; tigramite (GPL-3.0) is used only in the exploratory causal-discovery prototype.

## AI disclosure
Built by Nancy as an individual entry with AI assistance (Claude) for code, analysis and drafting. All reported numbers are produced by the committed scripts; ideas, not code, were taken from public wind-thermal and causal-verification repositories listed in the project notes.
