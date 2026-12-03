# Headline evaluation v1 (pre-registered, commit 1f048a4; SIMULATED data; 200 runs, 2,400 decision moments)

Command: `python scripts/evaluate.py run 1000 1039 && python scripts/evaluate.py report`. Numbers: results/metrics.json (per-run files in results/runs/).
Definitions and hypotheses are in results/PREREGISTRATION.md (unchanged since commit 1f048a4). Reference: with no action, a true alarm occurs in 24.3 percent of moments (95% CI 21.3 to 27.4).

| Method | Overheating remaining | Overheating avoided | Energy lost | Ineffective rate | Unsafe rate | Action rate | Abstain rate |
|---|---|---|---|---|---|---|---|
| 1 Correlation what-if | 24.2% | 0.0% | 0.0% | 34.8% (few actions, CI 19.5 to 47.1) | 24.2% | 1.9% | 0% |
| 2 Causal, no gate | 11.0% | 13.2% | 2.7% | 44.4% | 11.0% | 49.8% | 0% |
| 3 Causal with gate | 14.2% | 10.1% | 1.0% | 40.5% | 6.8% | 33.3% | 16.5% |
| 4 Full system (TEST) | 14.1% | 10.1% | 1.0% | 40.5% | 6.8% | 33.3% | 16.5% (TEST 0.1%) |

Among 431 preventable moments (a derate within the cap would have prevented a true alarm): effective action 0.2% (method 1), 73.5% (method 2), 56.1% (method 3), 56.4% (method 4).

## Pre-registered hypotheses
- H1 FAILED. Method 3 is below method 2 on ineffective rate (difference -3.9 points, CI -6.3 to -1.8) but not demonstrably below method 1 (difference +5.7, CI -7.2 to +20.4), because method 1 almost never acts (1.9 percent), so its rate rests on about 45 moments.
- H2 passed (10.1 vs 13.2 percent avoided: 76 percent from the exact values).
- H3 passed, but only because TEST fired in 3 of 2,400 moments, so method 4 equals method 3.
- H4 passed (method 3 derates in 7 percent of S1 and S5 moments).
- H5 passed (positive control: 56 percent effective among preventable S7 moments; the pre-registered bar was 40).
- H6 passed (method 3 leaves 14.2 percent against 24.2 percent for the correlation method; difference -10.0 points, CI -12.1 to -8.2).

## What the numbers say, and what they do not
- The correlation what-if is useless here: it recommends a derate in 1.9 percent of moments and avoids no overheating. The causal twin avoids 10 to 13 percent of all moments' alarms (about 40 to 54 percent of the alarms that would otherwise occur).
- The gate buys efficiency, not coverage: method 3 gives up 65 percent less energy (0.96 vs 2.72 percent, exact values) and avoids 76 percent as many alarms as method 2. (Corrected 3 Dec 2026 from 63 and 77, which were computed from rounded figures; the page computes it from the exact values.) Method 2 is better at preventing alarms (11.0 vs 14.2 percent remaining). The gate's lower unsafe rate (6.8 vs 11.0) is partly because ABSTAIN (16.5 percent) does not count as unsafe; those moments are flagged for inspection but still overheat.
- The ineffective rate is high for every causal method (about 40 percent). In S1 and S5 (healthy cooler) the few derates the gate recommends are ineffective (100 and 71 percent). The 0.3 C threshold is also strict for a 6 h peak that can occur before a derate has had time to act, which inflates the rate. Not tuned.
- TEST is inert: it fired 3 times in 2,400 moments. Diagnosis (development check on seed 1003, not part of the evaluation): the expected gap in oil between the low-capacity and high-capacity explanations after a stepped derate is 0.00 to 0.02 C. In this thermal structure a derate that leaves the cooler unsaturated makes both explanations predict the same oil temperature, so a derate step cannot tell them apart. The information-gain ranking correctly reports about 0 bits, so the engine ABSTAINs instead. This is a finding about the design, not a threshold to tune.
- All of this is simulator-oracle evidence with a model form shared with the simulator. Nothing here is evidence about real turbines or real derate effects.

Note (2 Dec, later): scripts/evaluate.py and src/cgt/greybox.py gained additive code after this run (fit_rollout, a v2 flag). Re-running `python scripts/evaluate.py report` reproduces the numbers above exactly (method 3 avoided 10.08 percent); metrics.json records the later code hashes.
