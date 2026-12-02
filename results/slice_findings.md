# Vertical slice, decision engine (exploratory, development seed 11, SIMULATED, 300 simulated days, fit on first 60 percent)

Command: see scripts/demo_slice.py and the inline development run recorded in the handoff (E14). Windows: observed oil 53 to 56 C, ambient at least 24 C, every 40th step.
Truth: simulator oracle, same noise, 6 h horizon, alarm limit 57 C.

| Scenario | Windows | CLEAR | ACT | TEST | ABSTAIN | ACT verified: alarm without derate -> with derate | Mean derate | Mean energy lost |
|---|---|---|---|---|---|---|---|---|
| S7 competing causes | 28 | 8 | 17 | 0 | 3 | 24% -> 6% | 11.2% | 1.1% |
| S5 hot summer, healthy cooler | 79 | 33 | 3 | 0 | 4 (plus others) | 33% -> 33% (no benefit, 3 windows) | 5.8% | 0.6% |
| S2 hidden cooler | 1 | 1 | 0 | 0 | 0 | n/a | n/a | n/a |

Reading: in S7 the derates the engine picked cut the true alarm rate by three quarters at about 1 percent of energy. In S5 the three ACT decisions were false: a healthy cooler
absorbs the derate. Tiny sample, development seed, not an evaluation. Fixed so far (before this table): noise split into process and measurement noise (process sd recovered 0.457 against true 0.45),
ACT now requires central risk above target and a material effect. No threshold was tuned to these numbers; the 200-scenario evaluation uses fresh seeds.
TEST was not triggered in any window yet; the TEST path (information gain ranking, observe a test, re-assess) exists in scripts/demo_slice.py and still needs a scenario where it fires.
