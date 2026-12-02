import sys; sys.path.insert(0, "src")
import numpy as np
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil, steady_state


def _df():
    return GearboxSim(scenario("S7_competing_causes", seed=3, n_steps=6 * 24 * 90)).run()


def test_fit_recovers_setpoint_and_rollout_is_monotone_in_derate():
    df = _df(); gb = GreyBoxOil(n_boot=1).fit(df)
    g = gb.members[0]
    assert abs(g["S"] - 53.3) < 3.0 and 0.3 < g["gamma"] < 0.8
    oil0 = np.array([55.0]); cap = np.array([40.0]); P = np.full((1, 36), 0.9); A = np.full((1, 36), 28.0)
    peaks = [gb.rollout(oil0, cap, P, A, d, n_noise=20, seed=1).max(2).mean() for d in (0.0, 0.1, 0.3)]
    assert peaks[0] >= peaks[1] >= peaks[2]


def test_steady_state_monotone_in_power_and_capacity():
    g = dict(gamma=0.56, c0=16.5, c1=68.8, S=53.3, tau_up=0.7, tau_down=4.5)
    p = np.linspace(0, 0.93, 20)
    assert np.all(np.diff(steady_state(p, 28.0, 40.0, g)) >= -1e-9)
    assert steady_state(0.9, 28.0, 20.0, g) > steady_state(0.9, 28.0, 60.0, g)


def test_rollout_fit_recovers_noise_and_cooling_time():
    df = _df(); gb = GreyBoxOil(n_boot=1).fit_rollout(df)
    g = gb.members[0]
    assert 3.5 < g["tau_down"] < 6.5 and 0.3 < gb.proc_sd < 0.7 and 30 < gb.cap_global < 70
