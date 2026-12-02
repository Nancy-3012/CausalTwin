"""Oracle-free calibration of the predicted 6 h peak.

The model is back-tested on its own training window, in the same region where decisions are made (oil 53 to 56.5 C, ambient >= 20 C):
for each sampled moment it predicts the next-6 h peak from the true future power and ambient and the capacity estimated from the
preceding 3 days, and compares it with the observed peak (3-point median of the observed oil). The mean difference (observed minus
predicted) is the offset applied by `assess(peak_offset_c=...)`. Uses only the columns oil, power, ambient, so it also runs on real SCADA.
"""
import numpy as np
import pandas as pd
from .greybox import GreyBoxOil
from .engine import capacity_interval, LOOKBACK

MIN_MOMENTS = 15
MAX_ABS_OFFSET_C = 1.5


def peak_offset(model: GreyBoxOil, train: pd.DataFrame, horizon: int = 36, n: int = 60, seed: int = 0, lo_oil=53.0, hi_oil=56.5, min_amb=20.0):
    """Returns (offset_c, n_moments_used). offset = mean(observed peak - predicted peak); 0.0 if too few moments."""
    o, p, a = (train[c].to_numpy(float) for c in ("oil", "power", "ambient"))
    el = np.where((o >= lo_oil) & (o <= hi_oil) & (a >= min_amb))[0]
    el = el[(el > LOOKBACK) & (el < len(train) - horizon - 3)]
    if len(el) < MIN_MOMENTS:
        return 0.0, int(len(el))
    rng = np.random.default_rng(seed)
    d = []
    for gi in rng.choice(el, min(n, len(el)), replace=False):
        hat, _, _ = capacity_interval(model, o[gi - LOOKBACK:gi + 1], p[gi - LOOKBACK:gi + 1], a[gi - LOOKBACK:gi + 1])
        P, A = p[gi + 1:gi + 1 + horizon][None, :], a[gi + 1:gi + 1 + horizon][None, :]
        paths = model.rollout(np.array([np.median(o[gi - 2:gi + 1])]), np.array([hat]), P, A, 0.0, n_noise=4, seed=int(gi))
        seg = o[gi + 1:gi + 1 + horizon]
        obs_peak = np.median(np.stack([seg[:-2], seg[1:-1], seg[2:]]), 0).max()
        d.append(obs_peak - paths.max(2).mean())
    return float(np.clip(np.mean(d), -MAX_ABS_OFFSET_C, MAX_ABS_OFFSET_C)), len(d)
