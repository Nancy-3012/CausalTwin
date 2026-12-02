# Calibration and gate candidates on the validation seeds (2 Dec 2026)

SIMULATED data. Validation split = seeds 2000 to 2039 x five scenarios = 200 runs, 2,400 moments (the same moments as evaluation 2). These seeds were seen before, so this is a tuning set: no confidence claims, and nothing here is a final result. The test seeds (4000 to 4039) have not been run.

Commands: `python scripts/calibrate_eval.py val 2000 2039` then `python scripts/calibrate_report.py val`. Full 25-row table: `results/calibration_validation.json`. The offline gate reproduces the engine's stored decisions exactly (0 disagreements in 7,200).

Candidates: R0 = rollout fit as evaluated before. R1 = rollout fit plus oracle-free backtest peak offset (`cgt.calibration.peak_offset`, mean estimated offset -0.54 C, sd 0.23). Gate variants: minimum risk reduction (0.02, 0.05, 0.08) and a minimum risk-reduction-per-energy ratio (0, 5, 10, 20). O0 = original one-step fit, as shipped.

| Config | Alarms avoided | Healthy-cooler moments with a cut | Unneeded healthy cuts | Abstain | Energy lost | Unsafe | Qualifies |
|---|---|---|---|---|---|---|---|
| R0 (rollout, no change) | 7.5% | 20.6% | 19.7% | 30.5% | 1.27% | 3.1% | reference |
| R1 (offset only) | 11.2% | 18.6% | 17.4% | 13.8% | 1.49% | 4.9% | no (unsafe) |
| R1, min gain 0.08 | 11.3% | 16.4% | 15.2% | 15.6% | 1.48% | 4.7% | no (unsafe) |
| R1, min gain 0.02, ratio 5 | 9.2% | 8.9% | 8.3% | 28.1% | 1.00% | 4.1% | no (unsafe) |
| R0, ratio 5 | 5.2% | 7.5% | 7.4% | 46.3% | 0.65% | 2.4% | no (avoided, abstain) |
| Ratio 10 or 20, any fit | 0 to 1% | 0 to 1% | 0 to 1% | 56 to 68% | 0 to 0.07% | 1.8 to 2.8% | no |
| O0 (original one-step) | 9.5% | 6.6% | 6.5% | 15.7% | 0.86% | 5.8% | reference only |

Qualifying rule (fixed before running): alarms avoided within 1 point of R0 or better, unsafe rate at most 1 point above R0 (R0: 3.1%), abstain at most 25%, then lowest unneeded healthy-cut rate. Result: **no candidate qualifies, so by the pre-declared rule the one-step fit stays.** The test seeds were not run.

## What the numbers show
1. The backtest offset works as a calibration: mean predicted risk on healthy-cooler moments fell from 0.129 to 0.082 against a true 0.062, abstentions fell from 30.5% to 13.8%, and alarms avoided rose from 7.5% to 11.2% (above the one-step fit's 9.5%).
2. It does not fix the cuts. Healthy-cooler cuts only fell from 20.6% to 18.6%. A shift alone leaves the risk too spread out: 25% of healthy moments still get a predicted risk above 0.10 (one-step: 15%), and at the top of the range the rollout fit is still overconfident (predicted 0.30 and above, actual 18%; one-step: actual 29%).
3. The price of fewer abstentions is more unsafe calls (3.1% to 4.9%): moments that used to be ABSTAIN become CLEAR, and some of those see a true alarm.
4. The benefit-versus-energy ratio, on this scale, is a blunt tool. At ratio 5 it halves cuts but turns many ACT decisions into ABSTAIN; at 10 and above it stops the system from acting at all. The energy cost of a small derate is tiny next to the risk it removes, so the ratio is not what separates useful from useless cuts.
5. Raising the minimum risk reduction from 0.02 to 0.08 changes cuts by only 2 to 4 points.

## Limits
Tuning set only. One simulator. Offset estimated on a single backtest per run with a 6-run prototype check beforehand. "Unneeded" is a hindsight label from the oracle. The unsafe rate counts CLEAR or ACT followed by a true alarm and includes cases no action could have prevented.
