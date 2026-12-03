"""Live analysis: run the real decision engine on a situation a person supplies, and return what the demo page shows for a precomputed moment.

Two inputs:
  mode "situation": a few sliders (ambient, power, cooler health, 6 h outlook, hour, seed) build 3 days of SIMULATED history plus the 6 h that follow.
                    The engine sees only the history. The 6 h that follow are used afterwards by the simulator oracle to reveal what would really happen.
  mode "data":      3 days of the person's own oil, power (share of rated) and ambient temperature at 10 minute spacing. There is no ground truth then.
The model is fitted ahead of time on a simulated training run (scripts/build_service_artifacts.py); nothing is fitted at request time.
"""
from __future__ import annotations
import io, json, os, time
from types import SimpleNamespace
import numpy as np
import pandas as pd
from .config import POLICY
from .greybox import GreyBoxOil
from .engine import assess, analog_futures, DERATE_GRID, LOOKBACK
from .oracle import true_future, verify
from .sim.gearbox import oil_trajectory, load_cal

H = POLICY.horizon_steps
LIM = POLICY.oil_limit_c
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "service_data")
MAX_CSV_CHARS = 400_000
N_HIST = LOOKBACK + 1
# Scope of the live service: the headline evaluations only used moments with oil 53 to 56.5 C and ambient >= 20 C (scripts/evaluate.py).
# Outside that range the engine has not been tested (a 27.5 percent cut was recommended in a cool, healthy case in a development sweep), so it refuses.
ENVELOPE = {"oil_c": (52.0, 58.0), "ambient_min_c": 19.0}
_CACHE: dict = {}


class InputError(ValueError):
    """The request is malformed or out of range. The message is safe to show to the person."""


def artifacts():
    if not _CACHE:
        j = json.load(open(os.path.join(DATA, "model.json")))
        m = GreyBoxOil(n_boot=len(j["members"]) - 1)
        m.members = j["members"]; m.rated = j["rated"]; m.resid_sd = j["resid_sd"]; m.obs_sd = j["obs_sd"]; m.proc_sd = j["proc_sd"]
        m.cap_global = j["cap_global"]; m.cap_members = j["cap_members"]
        z = np.load(os.path.join(DATA, "hist.npz"))
        hist = pd.DataFrame({"step": z["step"], "oil": z["oil"].astype(float), "power": z["power"].astype(float), "ambient": z["ambient"].astype(float)})
        g = np.load(os.path.join(DATA, "static_grid.npz"))
        _CACHE.update(model=m, hist=hist, grid=(g["power"], g["ambient"], g["oil"].astype(float)), source=j["source"])
    return _CACHE["model"], _CACHE["hist"], _CACHE["grid"]


def _static_predict(grid, power, ambient):
    """Bilinear lookup in the tabulated correlation model (oil as a function of power and ambient only)."""
    pg, ag, Z = grid
    p = np.clip(power, pg[0], pg[-1]); a = np.clip(ambient, ag[0], ag[-1])
    i = np.clip(np.searchsorted(pg, p) - 1, 0, len(pg) - 2); j = np.clip(np.searchsorted(ag, a) - 1, 0, len(ag) - 2)
    u = (p - pg[i]) / (pg[i + 1] - pg[i]); v = (a - ag[j]) / (ag[j + 1] - ag[j])
    return Z[i, j] * (1 - u) * (1 - v) + Z[i + 1, j] * u * (1 - v) + Z[i, j + 1] * (1 - u) * v + Z[i + 1, j + 1] * u * v


def _num(d, key, lo, hi, default=None):
    v = d.get(key, default)
    try:
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and bool(np.isfinite(float(v)))
    except (OverflowError, ValueError):
        ok = False
    if not ok:
        raise InputError(f"{key} must be a number")
    if not lo <= v <= hi:
        raise InputError(f"{key} must be between {lo} and {hi}")
    return float(v)


def build_situation(p: dict):
    """SIMULATED situation from sliders. Returns (history frame for the engine, oracle context, index of 'now')."""
    a_now = _num(p, "ambient_c", 10, 40); share = _num(p, "power_pct", 20, 100) / 100.0; eff = _num(p, "cooler_pct", 50, 100) / 100.0
    hour = int(_num(p, "hour", 0, 23, 14)); seed = int(_num(p, "seed", 0, 9999, 1))
    outlook = p.get("outlook", "steady")
    if outlook not in ("steady", "rising", "falling"):
        raise InputError("outlook must be steady, rising or falling")
    cal = load_cal(); pm = cal["power_curve"]["pmax"]; T = N_HIST + H + 1; gi = LOOKBACK
    rng = np.random.default_rng(seed)
    step = 144 * 100 + hour * 6 + np.arange(T) - gi
    hod = (step % 144) / 6.0
    ar = np.zeros(T); e = rng.standard_normal(T)
    for t in range(1, T): ar[t] = 0.98 * ar[t - 1] + 0.3 * np.sqrt(1 - 0.98 ** 2) * e[t]
    amb = np.clip(a_now + 2.4 * (np.cos(2 * np.pi * (hod - 15) / 24) - np.cos(2 * np.pi * (hod[gi] - 15) / 24)) + (ar - ar[gi]), 8.0, 42.0)
    ar2 = np.zeros(T); e2 = rng.standard_normal(T)
    for t in range(1, T): ar2[t] = 0.985 * ar2[t - 1] + 0.10 * np.sqrt(1 - 0.985 ** 2) * e2[t]
    s = share * (1 + ar2) / (1 + ar2[gi])
    trend = {"steady": 0.0, "rising": 0.15, "falling": -0.15}[outlook]
    s[gi + 1:] += trend * np.minimum(np.arange(1, T - gi) / H, 1.0)
    pu = np.clip(s, 0.02, 1.0) * pm
    proc = rng.standard_normal(T); noise_oil = rng.standard_normal(T)
    eff_arr = np.full(T, eff)
    cfg = SimpleNamespace(process_noise_c=0.45, obs_noise_oil_c=0.30, round_to_whole_degrees=True)
    oil_true = oil_trajectory(pu, amb, eff_arr, cal, proc, cfg.process_noise_c)
    oil_obs = np.round(oil_true + cfg.obs_noise_oil_c * noise_oil)
    df = pd.DataFrame({"step": step, "oil": oil_obs, "power": pu, "ambient": amb, "power_uncapped": pu, "oil_true": oil_true})
    oracle = SimpleNamespace(cal=cal, ambient_true=amb, eff=eff_arr, proc=proc, cfg=cfg, noise_oil=noise_oil)
    return df, oracle, gi, {"cooler_capacity_true": round(float(cal["oil_steady_state"]["cooler_capacity"] * eff), 1)}


def parse_user_data(p: dict, rated: float):
    csv = p.get("csv")
    if not isinstance(csv, str) or not csv.strip():
        raise InputError("csv is required: paste columns oil, power, ambient")
    if len(csv) > MAX_CSV_CHARS:
        raise InputError("the data is too large; send the last 3 days only (433 rows of 10 minute data)")
    hour = int(_num(p, "hour", 0, 23, 12))
    try:
        df = pd.read_csv(io.StringIO(csv.strip()), sep=None, engine="python")
    except Exception:
        raise InputError("could not read the data as a table; use comma separated columns with a header row: oil,power,ambient")
    df.columns = [str(c).strip().lower() for c in df.columns]
    for c in ("oil", "power", "ambient"):
        if c not in df.columns:
            raise InputError(f"column '{c}' is missing; the header must contain oil, power and ambient")
    d = df[["oil", "power", "ambient"]].apply(pd.to_numeric, errors="coerce")
    if len(d) < N_HIST:
        raise InputError(f"need at least {N_HIST} rows (3 days of 10 minute data), got {len(d)}")
    d = d.iloc[-N_HIST:].reset_index(drop=True)
    if not np.isfinite(d.to_numpy()).all():
        raise InputError("the last 433 rows contain empty or non-numeric values")
    if not d["oil"].between(0, 150).all() or not d["ambient"].between(-40, 60).all():
        raise InputError("oil must be 0 to 150 and ambient -40 to 60 degrees C")
    if not d["power"].between(0, 1.5).all():
        raise InputError("power must be the share of rated power, from 0 to 1 (1 is rated power), not kW or percent")
    d["step"] = 144 * 100 + hour * 6 + np.arange(N_HIST) - LOOKBACK
    d["power"] = d["power"] * rated
    return d[["step", "oil", "power", "ambient"]]


def _band(model, oil0, cap, P, A, d, seed=1):
    paths = model.rollout(np.full(len(P), oil0), np.full(len(P), cap), P, A, d, n_noise=4, seed=seed)
    flat = paths.reshape(-1, paths.shape[-1])
    return [np.round(np.quantile(flat, q, axis=0), 2).tolist() for q in (0.1, 0.5, 0.9)]


def analyze(payload: dict) -> dict:
    t0 = time.time()
    if not isinstance(payload, dict):
        raise InputError("request body must be a JSON object")
    model, hist, grid = artifacts()
    mode = payload.get("mode")
    oracle = df_full = None; extra = {}
    if mode == "situation":
        df_full, oracle, gi, extra = build_situation(payload)
        rec = df_full.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
    elif mode == "data":
        rec = parse_user_data(payload, model.rated); gi = LOOKBACK
    else:
        raise InputError("mode must be 'situation' or 'data'")
    oil_now = float(np.median(rec["oil"].to_numpy()[-3:]))
    in_env = ENVELOPE["oil_c"][0] <= oil_now <= ENVELOPE["oil_c"][1] and float(rec["ambient"].iloc[-1]) >= ENVELOPE["ambient_min_c"]
    r = assess(model, rec, hist, seed=1, allow_test=False) if in_env else None
    lo_o, hi_o = float(hist["oil"].min()), float(hist["oil"].max()); lo_a, hi_a = float(hist["ambient"].min()), float(hist["ambient"].max())
    base = {"ok": True, "mode": mode, "oil_now": oil_now, "ambient_now": float(rec["ambient"].iloc[-1]), "power_now_share": round(float(rec["power"].iloc[-1] / model.rated), 3),
            "support": {"oil": [lo_o, hi_o], "ambient": [lo_a, hi_a]}, "source": _CACHE["source"], "situation": extra}
    if r is None:            # outside the situations the twin was tested in: refuse without forecasting
        base.update(moment=None, decision="ABSTAIN", in_envelope=False, why="outside the tested range",
                    headline=f"No recommendation: oil {oil_now:.0f} C and ambient {base['ambient_now']:.0f} C are outside the situations this twin was tested in "
                             "(oil about 53 to 56.5 C with ambient 20 C or more).", seconds=round(time.time() - t0, 2))
        return base
    base["in_envelope"] = True
    if not r.candidates:     # outside the data the model was fitted on: the engine refuses before forecasting
        base.update(moment=None, decision=r.decision, headline=r.headline, why=r.why, seconds=round(time.time() - t0, 2))
        return base
    cap = r.capacity["estimate"]
    P, A = analog_futures(hist, rec["power"].iloc[-1], rec["ambient"].iloc[-1], int(rec["step"].iloc[-1]), H, 24, np.random.default_rng(1))
    grid_d = [float(d) for d in DERATE_GRID]
    pred = {str(d): _band(model, oil_now, cap, P, A, d) for d in grid_d}
    def static_peak(d):
        Pc = np.minimum(P, (1 - d) * model.rated)
        return float(_static_predict(grid, Pc, A).max(1).mean())
    cor = {str(d): round(static_peak(d), 2) for d in grid_d}
    cor_rec = 0.0 if static_peak(0.0) < LIM else next((d for d in grid_d if d > 0 and static_peak(d) < LIM), POLICY.max_derate)
    past = rec.iloc[-144:]
    m = {"kind": "live", "want": r.decision, "scenario": "LIVE_" + mode, "decision": r.decision, "receipt": r.to_dict(),
         "past": {"hours": np.round((np.arange(len(past)) - len(past) + 1) / 6.0, 3).tolist(), "oil": past["oil"].tolist(),
                  "power": np.round(past["power"].to_numpy() / model.rated, 3).tolist(), "ambient": past["ambient"].tolist()},
         "future_hours": np.round((np.arange(H) + 1) / 6.0, 3).tolist(), "limit_c": LIM, "pred": pred,
         "correlation": {"peak_pred_by_derate": cor, "recommended_derate": cor_rec}}
    if oracle is not None:     # reveal only: computed after the decision, from the 6 h the engine never saw
        truth, ver = {}, {}
        for d in grid_d:
            tr, _ = true_future(oracle, df_full, gi, d, H, LIM); truth[str(d)] = np.round(tr, 2).tolist()
            ver[str(d)] = verify(oracle, df_full, gi, d, H, LIM)
        m["truth"] = truth; m["verification"] = ver
    base.update(moment=m, decision=r.decision, seconds=round(time.time() - t0, 2))
    return base


MAX_BODY_BYTES = 450_000


def _jsonable(o):
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def handle_request(body: bytes) -> tuple[int, str]:
    """Shared by the Vercel function and the local server. Returns (HTTP status, JSON text). Never raises, never shows a stack trace."""
    try:
        if len(body) > MAX_BODY_BYTES:
            return 413, json.dumps({"ok": False, "error": "the request is too large"})
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            return 400, json.dumps({"ok": False, "error": "the request is not valid JSON"})
        out = analyze(payload)
        return 200, json.dumps(out, allow_nan=False, default=_jsonable)
    except InputError as e:
        return 400, json.dumps({"ok": False, "error": str(e)})
    except Exception:
        import sys, traceback
        traceback.print_exc(file=sys.stderr)
        return 500, json.dumps({"ok": False, "error": "The analysis failed. Try again, or use the precomputed examples."})
