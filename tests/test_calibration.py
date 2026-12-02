import numpy as np
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import assess, LOOKBACK
from cgt.calibration import peak_offset, MAX_ABS_OFFSET_C


def _setup():
    n = 6 * 24 * 150
    sim = GearboxSim(scenario("S1_baseline", seed=11, n_steps=n)); df = sim.run()
    tr = df.iloc[:int(0.6 * n)].reset_index(drop=True)
    return df, tr, GreyBoxOil(n_boot=2).fit(tr), n


def test_offset_is_bounded_and_uses_only_observed_columns():
    df, tr, model, n = _setup()
    obs = tr[["oil", "power", "ambient"]].copy()          # no hidden or oracle columns at all
    off, k = peak_offset(model, obs, n=20)
    assert abs(off) <= MAX_ABS_OFFSET_C and k > 0


def test_too_few_moments_gives_zero_offset():
    df, tr, model, n = _setup()
    cold = tr[["oil", "power", "ambient"]].copy(); cold["oil"] = 30.0
    assert peak_offset(model, cold, n=20) == (0.0, 0)


def test_positive_offset_never_lowers_alarm_risk():
    df, tr, model, n = _setup()
    o, a = df["oil"].to_numpy(), df["ambient"].to_numpy(); lo = int(0.6 * n) + LOOKBACK
    idx = np.where((o >= 53) & (o <= 56.5) & (a >= 20))[0]; idx = idx[(idx > lo) & (idx < n - 40)]
    gi = int(idx[len(idx) // 2]); rec = df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
    r0 = assess(model, rec, tr, seed=1, allow_test=False)
    r1 = assess(model, rec, tr, seed=1, allow_test=False, peak_offset_c=1.0)
    assert r1.risk_now["central"] >= r0.risk_now["central"]
