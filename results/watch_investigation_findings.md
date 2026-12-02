# Passive observation as a diagnostic: findings (SIMULATED, development seeds 21 to 28; plan fixed in watch_investigation_plan.md before the run)

Command: `python scripts/investigate_watch.py` (raw rows: results/watch_investigation.json). Only 7 ambiguous moments occurred in 24 runs (S2, S4, S7), so every number below is from 7 cases.

| Watch window | Info gain at least 0.10 bits | Median info gain | Median capacity-interval width before | after | Decisions after watching (ABSTAIN / ACT / CLEAR) |
|---|---|---|---|---|---|
| 1 h | 71% | 0.80 bits | 60 C | 60 C | 1 / 3 / 3 |
| 2 h | 71% | 0.94 bits | 60 C | 58 C | 2 / 1 / 4 |
| 4 h | 71% | 0.97 bits | 60 C | 56 C | 2 / 0 / 5 |
| 6 h | 71% | 0.97 bits | 60 C | 56 C | 2 / 1 / 4 |

Rule fixed in advance: build WATCH only if at 2 h at least 30 percent of moments reach 0.10 bits AND the interval narrows by at least 50 percent in those. Part one holds; part two does not (median narrowing about 3 percent). Verdict: not built.

Why: the low and high ends of the interval (about 38 and 98 C of cooler capacity) predict very different oil temperatures whenever the cooler works hard, so evidence accrues quickly, but the interval's upper end is flat in the likelihood: any capacity above what the cooler ever needed fits the data equally well, and watching a few hours does not change that unless the cooler saturates. The decisions after watching changed mostly because the situation changed (oil cooled, risk fell), not because the ambiguity was resolved.

Consequence: the shipped product is ACT / ABSTAIN with effect bounds. TEST (and any WATCH-style diagnostic) is future work. The information-gain ranking code stays in src/cgt/engine.py and is not claimed as a feature.
Limit: 7 moments is a small sample. A larger investigation could change the verdict; it is not worth the time before the 5 Dec submission.
