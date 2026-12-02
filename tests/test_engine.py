import numpy as np
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import assess, LOOKBACK, DERATE_GRID
from cgt.config import POLICY


def _setup():
    n = 6 * 24 * 120
    sim = GearboxSim(scenario("S7_competing_causes", seed=4, n_steps=n)); df = sim.run()
    return sim, df, GreyBoxOil(n_boot=2).fit(df.iloc[:n // 2].reset_index(drop=True)), n


def test_cool_state_gives_clear_and_receipt_has_required_fields():
    sim, df, model, n = _setup()
    o = df["oil"].to_numpy(); lo = n // 2 + LOOKBACK
    gi = lo + int(np.argmin(o[lo:n - 40]))
    r = assess(model, df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]], df.iloc[:n // 2], seed=0)
    assert r.decision == "CLEAR" and r.derate == 0.0
    d = r.to_dict()
    for k in ("decision", "candidates", "capacity", "safety_checks", "risk_now", "why"):
        assert k in d


def test_decisions_respect_cap_and_never_invent_derate_outside_grid():
    sim, df, model, n = _setup()
    o, a = df["oil"].to_numpy(), df["ambient"].to_numpy()
    idx = np.where((o >= 53) & (o <= 56) & (a >= 22))[0]; idx = idx[(idx > n // 2 + LOOKBACK) & (idx < n - 40)][::50][:6]
    for gi in idx:
        r = assess(model, df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]], df.iloc[:n // 2], seed=0)
        assert r.decision in ("CLEAR", "ACT", "TEST", "ABSTAIN")
        if r.decision == "ACT":
            assert 0 < r.derate <= POLICY.max_derate and r.derate in DERATE_GRID
        if r.decision in ("ABSTAIN",):
            assert r.derate is None


def test_out_of_support_state_abstains():
    sim, df, model, n = _setup()
    rec = df.iloc[n // 2:n // 2 + LOOKBACK + 1][["step", "oil", "power", "ambient"]].copy()
    rec["oil"] = rec["oil"] + 30.0
    r = assess(model, rec, df.iloc[:n // 2], seed=0)
    assert r.decision == "ABSTAIN" and not r.safety_checks[0]["passed"]
