"""Fidelity tests: the simulator must obey its intended equations, lags and interventions, and resemble Farm A.
Real-data comparisons use only aggregated statistics stored in results/ (no raw Farm A rows)."""
import json, os
import numpy as np, pandas as pd, pytest
from cgt.sim.gearbox import (GearboxSim, SimConfig, scenario, load_cal, steady_state_oil, oil_trajectory,
                             observed_columns, ground_truth, energy_lost, DT_H)

ROOT = os.path.join(os.path.dirname(__file__), "..")
CAL = load_cal()


def sim(name="S1_baseline", seed=0, n=6 * 24 * 60, **kw):
    return GearboxSim(scenario(name, seed=seed, n_steps=n, **kw), CAL)


def test_determinism_same_seed_same_data():
    a = sim(seed=3).run(0.1); b = sim(seed=3).run(0.1)
    pd.testing.assert_frame_equal(a, b)
    assert not sim(seed=4).run(0.1)["oil"].equals(a["oil"])


def test_power_cap_respected_and_exogenous_unchanged():
    s = sim("S5_hot_summer", seed=1)
    base, cap = s.run(0.0), s.run(0.15)
    pmax = CAL["power_curve"]["pmax"]
    assert cap["power"].max() <= (1 - 0.15) * pmax + 1e-9
    assert (cap["power"] <= base["power"] + 1e-12).all()
    # common random numbers: weather and noise identical with and without the intervention
    for col in ["wind", "ambient", "power_uncapped", "ambient_true", "cooler_eff_hidden"]:
        np.testing.assert_array_equal(base[col].values, cap[col].values)


@pytest.mark.parametrize("d", [0.05, 0.10, 0.20])
def test_derate_never_raises_true_oil_temperature(d):
    s = sim("S7_competing_causes", seed=2)
    base, cap = s.run(0.0), s.run(d)
    assert (cap["oil_true"] <= base["oil_true"] + 1e-9).all()
    assert cap["alarm_true"].sum() <= base["alarm_true"].sum()


def test_energy_cost_increases_with_derate():
    s = sim("S5_hot_summer", seed=5)
    base = s.run(0.0)
    costs = [energy_lost(base, s.run(d)) for d in (0.0, 0.05, 0.10, 0.20, 0.30)]
    assert costs[0] == 0.0 and all(b > a for a, b in zip(costs, costs[1:]))
    assert costs[-1] < 0.3  # cost cannot exceed the derate itself


def test_heating_time_constant():
    o = CAL["oil_steady_state"]; n = 200
    power = np.full(n, 0.55); amb = 20.0
    start = steady_state_oil(0.0, amb, 1.0, CAL)
    traj = oil_trajectory(power, amb, 1.0, CAL, t0=start)
    final = steady_state_oil(0.55, amb, 1.0, CAL)
    t63 = np.argmax(traj >= start + 0.632 * (final - start)) * DT_H
    assert abs(t63 - o["tau_up_hours"]) < 0.2


def test_cooling_time_constant():
    o = CAL["oil_steady_state"]; n = 400
    hot = steady_state_oil(0.55, 20.0, 1.0, CAL)
    traj = oil_trajectory(np.zeros(n), 20.0, 1.0, CAL, t0=hot)
    final = steady_state_oil(0.0, 20.0, 1.0, CAL)
    t63 = np.argmax(traj <= hot - 0.632 * (hot - final)) * DT_H
    assert abs(t63 - o["tau_down_hours"]) < 0.4


def test_healthy_cooler_regulates_degraded_cooler_does_not():
    """The causal effect of a derate on oil depends on the HIDDEN cooler state (the source of ambiguity)."""
    for amb in (20.0, 22.0):
        healthy = steady_state_oil(0.85, amb, 1.0, CAL) - steady_state_oil(0.75, amb, 1.0, CAL)
        degraded = steady_state_oil(0.85, amb, 0.7, CAL) - steady_state_oil(0.75, amb, 0.7, CAL)
        assert abs(healthy) < 0.5
        assert degraded > 3.0
    # monotone in power and antitone in efficiency everywhere
    p = np.linspace(0, 0.93, 40)
    for a in (10, 20, 30):
        for e in (0.5, 1.0):
            assert (np.diff(steady_state_oil(p, a, e, CAL)) >= -1e-9).all()
        assert (steady_state_oil(p, a, 0.6, CAL) >= steady_state_oil(p, a, 1.0, CAL) - 1e-9).all()


def test_rounding_to_whole_degrees():
    df = sim().run()
    for c in ("oil", "bearing", "ambient"):
        assert (df[c] == df[c].round()).all()
    assert (df["oil_true"] != df["oil_true"].round()).any()  # the true value is continuous


def test_hidden_state_is_not_observable():
    df = sim().run()
    obs = observed_columns(df)
    gt = ground_truth()
    for h in gt["hidden"]:
        assert h not in obs and h not in df.columns.drop("cooler_eff_hidden")
    assert not any(c.endswith("_true") or c in ("power_uncapped", "cooler_eff_hidden") for c in obs)


def test_bearing_is_a_child_not_a_cause_of_oil():
    """do(bearing) cannot change oil: changing the bearing equation leaves the oil trajectory identical."""
    s1 = sim(seed=7).run(0.1)
    cal2 = json.loads(json.dumps(CAL)); cal2["bearing_minus_oil"]["b0"] += 15.0
    s2 = GearboxSim(scenario("S1_baseline", seed=7, n_steps=6 * 24 * 60), cal2).run(0.1)
    np.testing.assert_array_equal(s1["oil_true"].values, s2["oil_true"].values)
    assert (s2["bearing"] > s1["bearing"]).all()


def test_ground_truth_edges_are_consistent():
    gt = ground_truth(); df = sim().run()
    nodes = set(observed_columns(df)) | set(gt["hidden"])
    for e in gt["edges"]:
        assert e["source"] in nodes and e["target"] in nodes and e["lag"] >= 0
    # no edge into wind or ambient, no edge from bearing
    assert not any(e["target"] in ("wind", "ambient") for e in gt["edges"])
    assert not any(e["source"] == "bearing" for e in gt["edges"])
    assert ("wind", "ambient") not in [(e["source"], e["target"]) for e in gt["edges"]]


def test_marginals_match_farma_measurements():
    s = sim(seed=11, n=6 * 24 * 365); df = s.run()
    lw = np.log(df["wind"].clip(lower=0.3))
    assert abs(np.corrcoef(lw[:-1], lw[1:])[0, 1] - CAL["wind"]["lag1_autocorr"]) < 0.03
    assert df["wind"].max() <= CAL["wind"]["max_observed"] + 1e-9
    assert abs(df["ambient"].mean() - CAL["ambient"]["mean"]) < 1.5
    assert abs(df["wind"].corr(df["ambient"]) - CAL["corr_wind_ambient"]) < 0.08
    pc = CAL["power_curve"]
    cur = np.where(df["wind"] < 3, 0, pc["pmax"] / (1 + np.exp(-(df["wind"] - pc["w0"]) / pc["s"])))
    r2 = 1 - ((df["power"] - cur) ** 2).sum() / ((df["power"] - df["power"].mean()) ** 2).sum()
    assert 0.90 < r2 < 0.97   # Farm A: 0.938


def test_oil_by_power_and_ambient_matches_real_table():
    real = pd.read_csv(os.path.join(ROOT, "results", "farma_oil_by_power_ambient.csv"))
    df = sim(seed=2, n=6 * 24 * 365 * 2).run()
    df["pb"] = pd.cut(df["power"], [-.01, .05, .15, .3, .45, .6, .75, .9, 1.01]).astype(str)
    df["ab"] = pd.cut(df["ambient"], [0, 12, 18, 24, 30, 45]).astype(str)
    g = df.groupby(["pb", "ab"]).agg(sim=("oil", "mean")).reset_index()
    m = real.merge(g, left_on=["power_bin", "ambient_bin"], right_on=["pb", "ab"])
    assert len(m) >= 30
    rmse = float(np.sqrt(np.average((m["sim"] - m["oil_mean"]) ** 2, weights=m["n"])))
    assert rmse < 2.5          # measured 1.91 at the time of writing; idle oil runs about 3 C too warm (documented limitation)
    hot_full = m[(m.power_bin == "(0.9, 1.01]") & (m.ambient_bin == "(30, 45]")]
    assert abs(float(hot_full["sim"].iloc[0] - hot_full["oil_mean"].iloc[0])) < 4.0


def test_scenarios_order_overheating_risk():
    def risk(name):
        return float((sim(name, seed=1, n=6 * 24 * 365).run()["oil_true"] >= 57).mean())
    r1, r5, r7 = risk("S1_baseline"), risk("S5_hot_summer"), risk("S7_competing_causes")
    assert r1 < r5 and r1 < r7


def test_cold_start_scenario_is_short():
    assert scenario("S6_cold_start", seed=0).n_steps <= 6 * 24 * 7
