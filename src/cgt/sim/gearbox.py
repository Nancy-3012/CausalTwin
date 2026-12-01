"""Calibrated wind turbine gearbox thermal simulator with saved ground truth.

SIMULATED. Structural form is a modelling choice (regulated cooler), parameters are measured from
real Farm A (CARE to Compare) by scripts/calibrate_from_farma.py. It has NOT been validated against a
real derate experiment: Farm A contains no derated operation (handoff E3).

Causal structure (ground truth):
  wind -> power -> oil (lag 1) -> bearing ; power -> bearing ; ambient -> oil (lag 1)
  derate (actuator) -> power ;  cooler efficiency (hidden) -> oil (lag 1)
  wind -> gen_rpm
  oil(t-1) -> oil(t)
Wind and ambient are weakly associated (shared weather), not causally linked.

Exogenous noise streams are drawn from the seed before any intervention is applied, so a run with a
derate schedule and a run without share the same wind, ambient and noise (common random numbers).
"""
from __future__ import annotations
import json, os
from dataclasses import dataclass, field, asdict
import numpy as np
import pandas as pd

HERE = os.path.dirname(__file__)
CAL_PATH = os.path.join(HERE, "..", "..", "..", "results", "calibration.json")

DT_H = 10 / 60  # step length, hours

# Defaults are the measured values (results/calibration.json); kept inline so the package works without the file.
DEFAULT_CAL = {
    "power_curve": {"pmax": 0.9318, "w0": 8.2117, "s": 1.3293},
    "power_scatter_sigma_rel": 0.12,
    "wind": {"log_mean": 1.6133, "log_sd": 0.6757, "lag1_autocorr": 0.9658, "max_observed": 26.6},
    "ambient": {"mean": 19.9005, "annual_amp": 6.3343, "annual_phase": -2.0419, "diurnal_amp": 2.4181,
                "diurnal_phase": -2.7540, "resid_sd": 2.6273, "resid_lag1": 0.9892, "min": 5.0, "max": 41.0},
    "corr_wind_ambient": 0.1644,
    "oil_steady_state": {"ambient_coupling_gamma": 0.563, "c0": 16.546, "c1": 68.815, "setpoint_S": 53.286,
                         "cooler_capacity": 51.765, "tau_up_hours": 0.719, "tau_down_hours": 4.78},
    "bearing_minus_oil": {"b0": 0.5222, "b1": 7.5916, "scale": 0.2312},
}


def load_cal(path: str | None = None) -> dict:
    p = path or CAL_PATH
    if os.path.exists(p):
        with open(p) as f:
            c = json.load(f)
        out = json.loads(json.dumps(DEFAULT_CAL))
        for k, v in c.items():
            if k in out and isinstance(v, dict):
                out[k].update(v)
            elif k in out:
                out[k] = v
        return out
    return json.loads(json.dumps(DEFAULT_CAL))


@dataclass
class SimConfig:
    n_steps: int = 6 * 24 * 90          # 90 days of 10-minute steps
    seed: int = 0
    ambient_offset_c: float = 0.0       # shifts ambient, for hot-summer scenarios
    eff_start: float = 1.0              # cooler efficiency at start (1 healthy, 0 failed); HIDDEN
    eff_end: float = 1.0                # cooler efficiency at end (linear ramp) unless eff_step is set
    eff_step_at: float | None = None    # fraction of the run at which efficiency steps to eff_end
    process_noise_c: float = 0.45       # unmodelled thermal disturbance per step (degrees C)
    obs_noise_oil_c: float = 0.30       # sensor noise before rounding
    obs_noise_bearing_c: float = 0.8
    start_day_of_year: int = 150
    round_to_whole_degrees: bool = True # Farm A records whole degrees (handoff E6)


# Scenario presets (handoff section 10). Values are modelling choices, not measurements.
SCENARIOS = {
    "S1_baseline":        dict(eff_start=1.0, eff_end=1.0),
    "S2_hidden_cooler":   dict(eff_start=1.0, eff_end=0.85),
    "S4_regime_change":   dict(eff_start=1.0, eff_end=0.80, eff_step_at=0.5),
    "S5_hot_summer":      dict(eff_start=1.0, eff_end=1.0, ambient_offset_c=8.0, start_day_of_year=200),
    "S6_cold_start":      dict(eff_start=0.9, eff_end=0.9, n_steps=6 * 24 * 5),
    "S7_competing_causes": dict(eff_start=0.92, eff_end=0.82, ambient_offset_c=5.0, start_day_of_year=200),
}


def scenario(name: str, seed: int = 0, **over) -> SimConfig:
    kw = dict(SCENARIOS[name]); kw.update(over); kw["seed"] = seed
    return SimConfig(**kw)


GROUND_TRUTH_EDGES = [
    # source, target, lag in steps, sign, note
    ("wind", "power", 0, "+", "power curve with turbulence scatter"),
    ("wind", "gen_rpm", 0, "+", ""),
    ("derate", "power", 0, "-", "actuator: power cap at (1 - derate) of rated"),
    ("power", "oil", 1, "+", "heating; held near the cooler setpoint until the cooler capacity is exceeded"),
    ("ambient", "oil", 1, "+", "ambient coupling gamma"),
    ("cooler_eff", "oil", 1, "-", "HIDDEN cooler efficiency scales cooler capacity; lower efficiency means hotter oil"),
    ("oil", "oil", 1, "+", "first-order lag, heats in about 0.7 h and cools in about 4.8 h (fitted)"),
    ("oil", "bearing", 0, "+", "bearing is cooled by the oil"),
    ("power", "bearing", 0, "+", "load heating of the bearing"),
]
ASSOCIATIONS_NOT_CAUSAL = [("wind", "ambient", "weak shared-weather association, no causal link")]
HIDDEN = ["cooler_eff"]


def ground_truth() -> dict:
    return {"edges": [dict(source=s, target=t, lag=l, sign=g, note=n) for s, t, l, g, n in GROUND_TRUTH_EDGES],
            "associations_not_causal": [dict(a=a, b=b, note=n) for a, b, n in ASSOCIATIONS_NOT_CAUSAL],
            "hidden": HIDDEN,
            "levers": {"actionable": ["derate"], "correlated_but_ineffective": ["bearing", "gen_rpm"]}}


def _curve(w, pc):
    return pc["pmax"] / (1.0 + np.exp(-(w - pc["w0"]) / pc["s"]))


def steady_state_oil(power, ambient, eff, cal):
    """Capacity-limited cooler. 'free' is the oil temperature without regulation. The cooler removes the excess above its
    setpoint S, but no more than capacity*eff. Monotone in power, antitone in efficiency (handoff section 10)."""
    o = cal["oil_steady_state"]
    aenv = 20.0 + o["ambient_coupling_gamma"] * (ambient - 20.0)
    free = aenv + o["c0"] + o["c1"] * power
    w = 0.7
    over = w * np.logaddexp(0.0, (free - o["setpoint_S"]) / w)
    removed = -w * np.logaddexp(-over / w, -(o["cooler_capacity"] * eff) / w)   # smooth min(over, capacity*eff)
    return free - removed


def oil_trajectory(power, ambient, eff, cal, proc=None, proc_sd=0.0, t0=None):
    """Integrate the oil temperature (degrees C, true value). Heats with tau_up, cools with tau_down."""
    o = cal["oil_steady_state"]; n = len(power)
    eff = np.broadcast_to(np.asarray(eff, dtype=float), (n,)); ambient = np.broadcast_to(np.asarray(ambient, dtype=float), (n,))
    proc = np.zeros(n) if proc is None else proc
    oil = np.empty(n)
    oil[0] = steady_state_oil(power[0], ambient[0], eff[0], cal) if t0 is None else t0
    for t in range(n - 1):
        tss = steady_state_oil(power[t], ambient[t], eff[t], cal)
        k = DT_H / (o["tau_up_hours"] if tss > oil[t] else o["tau_down_hours"])   # heats fast, cools slowly
        oil[t + 1] = oil[t] + k * (tss - oil[t]) + proc_sd * proc[t]
    return oil


class GearboxSim:
    def __init__(self, cfg: SimConfig, cal: dict | None = None):
        self.cfg = cfg
        self.cal = cal or load_cal()
        self._draw_exogenous()

    # ---- exogenous variables and noise: independent of any intervention ----
    def _draw_exogenous(self):
        c, cal, n = self.cfg, self.cal, self.cfg.n_steps
        rng = np.random.default_rng(c.seed)
        w = cal["wind"]; phi = w["lag1_autocorr"]
        eps = rng.standard_normal(n)
        lw = np.empty(n); lw[0] = w["log_mean"] + w["log_sd"] * rng.standard_normal()
        for t in range(1, n):
            lw[t] = w["log_mean"] + phi * (lw[t - 1] - w["log_mean"]) + w["log_sd"] * np.sqrt(1 - phi ** 2) * eps[t]
        self.wind = np.minimum(np.exp(lw), w.get("max_observed", 27.0))
        a = cal["ambient"]
        tt = np.arange(n) * DT_H
        doy = c.start_day_of_year + tt / 24.0
        hr = (tt % 24.0)
        seas = a["mean"] + a["annual_amp"] * np.sin(2 * np.pi * doy / 365.25 + a["annual_phase"]) \
            + a["diurnal_amp"] * np.sin(2 * np.pi * hr / 24.0 + a["diurnal_phase"])
        ar = np.empty(n); r1 = a["resid_lag1"]; ar[0] = a["resid_sd"] * rng.standard_normal()
        z = rng.standard_normal(n)
        for t in range(1, n):
            ar[t] = r1 * ar[t - 1] + a["resid_sd"] * np.sqrt(1 - r1 ** 2) * z[t]
        kappa = cal["corr_wind_ambient"] * (a["resid_sd"] + a["annual_amp"] / np.sqrt(2)) / w["log_sd"]
        self.ambient_true = np.clip(seas + ar + kappa * (lw - w["log_mean"]) + c.ambient_offset_c, a["min"] - 2, a["max"] + 5)
        self.turb = rng.standard_normal(n)
        self.proc = rng.standard_normal(n)
        self.noise_oil = rng.standard_normal(n)
        self.noise_bear = rng.standard_normal(n)
        self.noise_rpm = rng.standard_normal(n)
        self.noise_amb = rng.standard_normal(n)
        # hidden cooler efficiency path
        if c.eff_step_at is None:
            self.eff = np.linspace(c.eff_start, c.eff_end, n)
        else:
            k = int(c.eff_step_at * n); self.eff = np.where(np.arange(n) < k, c.eff_start, c.eff_end).astype(float)

    # ---- run, optionally under an intervention ----
    def run(self, derate: float | np.ndarray = 0.0, oil_limit_c: float = 57.0) -> pd.DataFrame:
        """derate: fraction of rated power removed by a power cap (scalar or per-step array). do(derate)."""
        c, cal, n = self.cfg, self.cal, self.cfg.n_steps
        d = np.broadcast_to(np.asarray(derate, dtype=float), (n,)).copy()
        pc = cal["power_curve"]
        weff = self.wind * (1.0 + cal["power_scatter_sigma_rel"] * self.turb)
        p_free = np.where(self.wind < 3.0, 0.0, _curve(weff, pc)).clip(0, None)
        cap = (1.0 - d) * pc["pmax"]
        power = np.minimum(p_free, cap)
        oil = oil_trajectory(power, self.ambient_true, self.eff, cal, self.proc, c.process_noise_c)
        b = cal["bearing_minus_oil"]
        bearing = oil + b["b0"] + b["b1"] * (1 - np.exp(-power / b["scale"]))
        rpm = np.where(self.wind < 3.0, 0.0, 650 + 1033 * np.clip((weff - 3.0) / 6.0, 0, 1))
        oil_obs = oil + c.obs_noise_oil_c * self.noise_oil
        bear_obs = bearing + c.obs_noise_bearing_c * self.noise_bear
        amb_obs = self.ambient_true
        if c.round_to_whole_degrees:
            oil_obs, bear_obs, amb_obs = np.round(oil_obs), np.round(bear_obs), np.round(amb_obs)
        return pd.DataFrame({
            "step": np.arange(n), "wind": self.wind, "ambient": amb_obs, "power": power, "power_uncapped": p_free,
            "gen_rpm": rpm + 12 * self.noise_rpm, "oil": oil_obs, "bearing": bear_obs,
            "derate": d, "oil_true": oil, "ambient_true": self.ambient_true, "cooler_eff_hidden": self.eff,
            "alarm_true": (oil >= oil_limit_c).astype(int), "alarm_obs": (oil_obs >= oil_limit_c).astype(int),
        })


def observed_columns(df: pd.DataFrame) -> list[str]:
    """Columns a discovery algorithm may see. Excludes hidden state and *_true / uncapped / alarm_true ground truth."""
    return ["wind", "ambient", "power", "gen_rpm", "oil", "bearing", "derate"]


def energy_lost(df_base: pd.DataFrame, df_int: pd.DataFrame) -> float:
    """Energy given up by an intervention, as a fraction of the baseline energy (both on the scaled power axis)."""
    return float((df_base["power"] - df_int["power"]).sum() / max(df_base["power"].sum(), 1e-9))


def save_ground_truth(path: str):
    with open(path, "w") as f:
        json.dump(ground_truth(), f, indent=1)
