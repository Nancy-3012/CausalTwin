# Claims and how to check each one

Every number shown on the site, in the README, the deck or the video is listed here with its source file and the command that regenerates it. `tests/test_published.py` fails if a published number drifts from these sources.

| Claim | Value | Data | Source | Regenerate |
|---|---|---|---|---|
| No action leaves a true alarm in | 24.3 percent of moments | SIMULATED, 200 runs, 2,400 moments, seeds 1000 to 1039, scenarios S1, S2, S4, S5, S7 | `results/metrics.json` | `python scripts/evaluate.py run 1000 1039 && python scripts/evaluate.py report` |
| Correlation what-if leaves / energy given up | 24.2 percent / 0.02 percent | same | `results/metrics.json` | same |
| Causal without gate leaves / energy | 11.0 percent / 2.72 percent | same | `results/metrics.json` | same |
| Causal with gate (the product) leaves / energy | 14.2 percent / 0.96 percent | same | `results/metrics.json` | same |
| Energy saved by the gate versus always acting | 65 percent (0.96 against 2.72) | same | `results/metrics.json` | same |
| Gate abstains in | 16.5 percent of moments | same | `results/metrics.json` | same |
| Real 6 h oil error, 5 held-out turbines | 2.3 to 3.0 C, against 5.1 to 5.9 C for repeating the last reading | REAL, CARE to Compare Wind Farm A (CC BY-SA 4.0) | `results/r1_real_heldout.md` | `python scripts/real_r1.py` (needs the raw Farm A files, not in the repo) |
| Real 6 h error near the limit | 2.2 to 2.9 C against 3.7 to 5.3 C | same | `results/r1_real_heldout.md` | same |
| Real 80 percent interval coverage | 65 to 82 percent | same | `results/r1_real_heldout.md` | same |
| Power reaches oil only in hot, windy weather with a worn cooler | seen in 11 of 11 windows | SIMULATED, PCMCI+, 20 rolling 120-day windows | `results/graph_stability.json`, declared in `results/PREREGISTRATION_graph.md` | `python scripts/graph_stability.py` then `python scripts/export_graph.py` |
| Fit time, engine time, memory | 2.4 s, about 0.3 s, 168 MB peak | measured 3 Dec 2026, 2 vCPU, 8 GB, no GPU | `ARCHITECTURE.md` | `python scripts/serve.py` and time a request |
| No LLM, no GPU, no tokens | 0 | by construction | `ARCHITECTURE.md` | search the code: no model calls exist |
| Tests | 74 pass | | `tests/` | `pytest` |

## What these numbers do not establish

- They do not show that real gearboxes follow the simulator's structure. The simulator shares its model form with the engine.
- The real-data result validates temperature prediction only, and the fit tested is the rollout fit, not the one-step fit that ships.
- The 57 C limit is an assumption, not a manufacturer value.
- No real record contains a power cut, so the effect of a cut is not validated on real data.
