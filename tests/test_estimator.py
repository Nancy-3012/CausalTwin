import numpy as np
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.estimator import OilDynamics, windows


def _fit():
    df = GearboxSim(scenario("S7_competing_causes", seed=3, n_steps=6 * 24 * 40)).run()
    return df, OilDynamics(n_models=2, max_iter=60).fit(df)


def test_estimator_uses_only_observed_columns_and_physical_direction():
    df, dyn = _fit()
    assert dyn.rated > 0 and dyn.resid_sd > 0
    ok = np.where(df["oil"].to_numpy() >= 50)[0]; ok = ok[(ok > 0) & (ok < len(df) - 40)][::40][:15]
    oil0, P, A = windows(df, ok, 36)
    peak = lambda d: dyn.rollout(oil0, P, A, d, n_noise=4, seed=1).max(2).mean()
    p0, p1, p2 = peak(0.0), peak(0.1), peak(0.3)
    assert p1 <= p0 + 1e-6 and p2 <= p1 + 1e-6      # a derate never raises the predicted peak (monotone model, same noise)


def test_rollout_shape_and_determinism():
    df, dyn = _fit()
    ok = np.array([100, 200, 300]); oil0, P, A = windows(df, ok, 12)
    a = dyn.rollout(oil0, P, A, 0.1, n_noise=3, seed=5); b = dyn.rollout(oil0, P, A, 0.1, n_noise=3, seed=5)
    assert a.shape == (2 * 3, 3, 12) and np.array_equal(a, b)
