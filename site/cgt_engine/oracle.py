"""Simulator oracle: the TRUE outcome of a decision, used only for verification and scoring, never by the engine."""
from __future__ import annotations
import numpy as np, pandas as pd
from .sim.gearbox import oil_trajectory


def true_future(sim, df, gi, derate, H, oil_limit_c, start_derate_steps=None):
    """True oil path for steps gi+1..gi+H from the true state at gi, with the same noise, under a power cap `derate`
    (applied for the first `start_derate_steps` steps only if given)."""
    pm = sim.cal["power_curve"]["pmax"]
    pu = df["power_uncapped"].to_numpy()[gi:gi + H + 1]
    d = np.full(len(pu), float(derate))
    if start_derate_steps is not None:
        d[start_derate_steps:] = 0.0
    pw = np.minimum(pu, (1 - d) * pm)
    tr = oil_trajectory(pw, sim.ambient_true[gi:gi + H + 1], sim.eff[gi:gi + H + 1], sim.cal, sim.proc[gi:gi + H + 1],
                        sim.cfg.process_noise_c, t0=df["oil_true"].to_numpy()[gi])
    return tr[1:], pw[1:]


def observe_test(sim, df, gi, derate, steps):
    """Observed rows (what the sensors would show) while a step derate is applied for `steps` steps from gi."""
    tr, pw = true_future(sim, df, gi, derate, steps, 1e9)
    sl = slice(gi + 1, gi + 1 + steps)
    oil_obs = tr + sim.cfg.obs_noise_oil_c * sim.noise_oil[sl]
    amb = df["ambient"].to_numpy()[sl]
    if sim.cfg.round_to_whole_degrees:
        oil_obs = np.round(oil_obs)
    return pd.DataFrame({"step": np.arange(gi + 1, gi + 1 + steps), "oil": oil_obs, "power": pw, "ambient": amb})


def verify(sim, df, gi, derate, H, limit):
    base, _ = true_future(sim, df, gi, 0.0, H, limit)
    new, pw = true_future(sim, df, gi, derate, H, limit)
    pu = df["power_uncapped"].to_numpy()[gi + 1:gi + 1 + H]
    return {"alarm_without": bool(base.max() >= limit), "alarm_with": bool(new.max() >= limit),
            "peak_without_c": round(float(base.max()), 2), "peak_with_c": round(float(new.max()), 2),
            "energy_lost": round(float((pu - pw).sum() / max(pu.sum(), 1e-9)), 4)}


def true_with_schedule(sim, df, gi, d_sched):
    """True oil path for steps gi+1..gi+len(d_sched) under a per-step power cap schedule (d_sched[i] applies to step gi+i)."""
    H = len(d_sched); pm = sim.cal["power_curve"]["pmax"]
    pu = df["power_uncapped"].to_numpy()[gi:gi + H + 1]
    d = np.concatenate([np.asarray(d_sched, float), [0.0]])[:len(pu)]
    pw = np.minimum(pu, (1 - d) * pm)
    tr = oil_trajectory(pw, sim.ambient_true[gi:gi + H + 1], sim.eff[gi:gi + H + 1], sim.cal, sim.proc[gi:gi + H + 1],
                        sim.cfg.process_noise_c, t0=df["oil_true"].to_numpy()[gi])
    return tr[1:], pw[1:], pu[1:]
