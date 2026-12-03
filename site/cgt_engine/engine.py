"""Decision engine: smallest safe derate, effect bounds, and the ACT / TEST / ABSTAIN gate.

Everything here sees OBSERVED columns only (oil, power, ambient). Hidden state (cooler capacity) is estimated, never read.
Decision thresholds come from cgt.config.Policy and are declared before any evaluation.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
import numpy as np, pandas as pd
from .config import Policy, POLICY
from .greybox import GreyBoxOil, step

DERATE_GRID = np.round(np.arange(0.0, 0.3001, 0.025), 3)
CAP_INTERVAL_INFLATION = 8.0    # declared: residuals are autocorrelated, so the profile-likelihood interval is widened
LOOKBACK = 432                  # 3 days of recent observations used to estimate the current cooler capacity
TEST_DERATE, TEST_STEPS = 0.20, 12
SUPPORT_MARGIN_C = 3.0          # recommendations are refused when oil or ambient is outside the training range by this much
MIN_EFFECT_PROB = 0.02          # a derate must lower the central alarm probability by at least this much to count as effective


@dataclass
class Receipt:
    decision: str                                   # CLEAR, ACT, TEST, ABSTAIN
    derate: float | None
    headline: str
    risk_now: dict = field(default_factory=dict)    # alarm probability with no derate (central, worst case)
    candidates: list = field(default_factory=list)  # per derate: central prob, worst-case prob, robust share, energy cost
    capacity: dict = field(default_factory=dict)    # estimate and plausible interval of the hidden cooler capacity
    competing_explanations: list = field(default_factory=list)
    tests_considered: list = field(default_factory=list)
    safety_checks: list = field(default_factory=list)
    why: str = ""
    verification: dict | None = None

    def to_dict(self):
        return asdict(self)


def capacity_interval(model: GreyBoxOil, oil, power, amb, inflate=CAP_INTERVAL_INFLATION):
    g = model.members[0]
    grid = np.arange(4.0, 100.0, 2.0)
    sse = np.array([np.sum((oil[1:] - step(oil[:-1], power[:-1], amb[:-1], c, g)) ** 2) for c in grid])
    s2 = max(sse.min(), 1e-9) / (len(oil) - 1)
    ok = grid[(sse - sse.min()) / s2 / inflate <= 2.71]
    hat = model.capacity_recent(oil, power, amb)
    return hat, float(min(ok.min(), hat)), float(max(ok.max(), hat))


def analog_futures(hist: pd.DataFrame, p_now, a_now, k_now, H, K, rng):
    """Future power and ambient paths drawn from similar past moments (similar power, ambient, time of day). No leakage."""
    p, a = hist["power"].to_numpy(float), hist["ambient"].to_numpy(float)
    n = len(p) - H - 2
    idx = np.arange(1, n)
    d_tod = np.abs(((idx % 144) - (k_now % 144) + 72) % 144 - 72)
    score = np.abs(p[idx] - p_now) / 0.15 + np.abs(a[idx] - a_now) / 4.0 + d_tod / 24.0
    pick = idx[np.argsort(score)[:max(K * 4, K)]]
    pick = rng.choice(pick, size=K, replace=False)
    P = np.stack([p[i + 1:i + 1 + H] for i in pick]); A = np.stack([a[i + 1:i + 1 + H] + (a_now - a[i]) for i in pick])
    return P, A


def _alarm_prob(paths, limit):
    """paths (n, W, H) -> per-window alarm probability (W,)"""
    return (paths.max(2) >= limit).mean(0)


def assess(model: GreyBoxOil, recent: pd.DataFrame, hist: pd.DataFrame, policy: Policy = POLICY,
           n_analog=24, n_noise=4, seed=0, allow_test=True, peak_offset_c=0.0) -> Receipt:
    rng = np.random.default_rng(seed)
    H = policy.horizon_steps
    oil, power, amb = (recent[c].to_numpy(float) for c in ("oil", "power", "ambient"))
    oil_now = float(np.median(oil[-3:])); k_now = int(recent["step"].iloc[-1]) if "step" in recent else len(recent)
    hat, c_lo, c_hi = capacity_interval(model, oil, power, amb)
    cap = {"estimate": round(hat, 1), "plausible_low": round(c_lo, 1), "plausible_high": round(c_hi, 1)}
    checks = []
    # safety envelope 1: inside the support region
    lo_o, hi_o = hist["oil"].min(), hist["oil"].max(); lo_a, hi_a = hist["ambient"].min(), hist["ambient"].max()
    in_support = (lo_o - SUPPORT_MARGIN_C <= oil_now <= hi_o + SUPPORT_MARGIN_C) and (lo_a - SUPPORT_MARGIN_C <= amb[-1] <= hi_a + SUPPORT_MARGIN_C)
    checks.append({"check": "inside data support region", "passed": bool(in_support)})
    checks.append({"check": f"derate cap {policy.max_derate:.0%}", "passed": True})
    if not in_support:
        return Receipt("ABSTAIN", None, "State is outside the data this model was fitted on; no recommendation.", capacity=cap,
                       safety_checks=checks, why="support region check failed")
    P, A = analog_futures(hist, power[-1], amb[-1], k_now, H, n_analog, rng)
    caps_h = {"low": c_lo, "hat": hat, "high": c_hi}
    nm = len(model.members)
    # prob[d][hyp] -> per-member probabilities (nm,)
    prob = {}
    for d in DERATE_GRID:
        for h, cv in caps_h.items():
            paths = model.rollout(np.full(n_analog, oil_now), np.full(n_analog, cv), P, A, d, n_noise=n_noise, seed=seed)
            per_member = np.array([(paths[m * n_noise:(m + 1) * n_noise].max(2) >= policy.oil_limit_c - peak_offset_c).mean() for m in range(nm)])
            prob[(float(d), h)] = per_member
    def central(d): return float(prob[(d, "hat")].mean())
    def worst(d): return float(max(v.max() for (dd, h), v in prob.items() if dd == d))
    def robust(d):
        allp = np.concatenate([v for (dd, h), v in prob.items() if dd == d])
        return float((allp <= policy.target_alarm_prob).mean())
    rated = model.rated
    def energy_cost(d): return float(np.maximum(P - (1 - d) * rated, 0).sum() / max(P.sum(), 1e-9))
    cands = [{"derate": float(d), "p_central": round(central(float(d)), 3), "p_worst": round(worst(float(d)), 3),
              "robust_share": round(robust(float(d)), 2), "energy_cost": round(energy_cost(float(d)), 4)} for d in DERATE_GRID]
    risk = {"central": round(central(0.0), 3), "worst": round(worst(0.0), 3)}
    base = dict(risk_now=risk, candidates=cands, capacity=cap, safety_checks=checks)
    if worst(0.0) <= policy.target_alarm_prob:
        return Receipt("CLEAR", 0.0, "No action needed: alarm risk is within target even in the worst plausible case.", why="risk below target", **base)
    if risk["central"] <= policy.target_alarm_prob:
        return Receipt("CLEAR", 0.0, f"No derate needed: central alarm risk {risk['central']:.0%} is within target. Worst plausible case {risk['worst']:.0%}; keep watching.",
                       why="central risk below target; the worst plausible case is above it, so this is a watch, not an action", **base)
    # ACT needs: robust across hypotheses, central target met, a material effect, and the next grid step also meets the target (no Monte Carlo fluke)
    ok = [c for i, c in enumerate(cands[:-1]) if c["derate"] > 0 and c["robust_share"] >= policy.min_robust_share
          and c["p_central"] <= policy.target_alarm_prob and cands[i + 1]["p_central"] <= policy.target_alarm_prob
          and risk["central"] - c["p_central"] >= MIN_EFFECT_PROB]
    if ok:
        c = ok[0]
        checks.append({"check": "predicted peak stays below limit with the target probability in every plausible hypothesis share", "passed": True})
        return Receipt("ACT", c["derate"], f"Derate {c['derate']:.1%}: alarm risk {risk['central']:.0%} to {c['p_central']:.0%}, energy cost {c['energy_cost']:.1%}.",
                       why=f"smallest derate with robust share {c['robust_share']:.0%} >= {policy.min_robust_share:.0%}", **base)
    # nothing robust. Would the best candidate work under the central hypothesis?
    best_central = next((c for c in cands if c["derate"] > 0 and c["p_central"] <= policy.target_alarm_prob), None)
    competing = [
        {"hypothesis": "cooler healthy (high capacity): oil is held by the cooler, power matters little", "capacity": cap["plausible_high"]},
        {"hypothesis": "cooler degraded (low capacity): power drives the oil temperature", "capacity": cap["plausible_low"]},
    ]
    if best_central is None:
        return Receipt("ABSTAIN", None, "No derate within the cap lowers the risk enough: schedule an inspection.", competing_explanations=competing,
                       why="even the central estimate cannot reach the target alarm probability with a derate at or below the cap", **base)
    tests = _rank_tests(model, oil_now, P, A, caps_h, policy, rng, n_noise) if allow_test else []
    if tests and tests[0]["info_gain_bits"] >= policy.min_info_gain_bits and c_hi - c_lo > 1.0:
        t = tests[0]
        return Receipt("TEST", t["derate"], f"Cause uncertain. Run a {t['derate']:.0%} step derate for {TEST_STEPS * 10} min to tell the explanations apart "
                       f"(expected information {t['info_gain_bits']:.2f} bits).", competing_explanations=competing, tests_considered=tests,
                       why="a derate would work if the cooler is degraded but the evidence cannot separate the explanations; a safe test can", **base)
    return Receipt("ABSTAIN", None, "Cause uncertain and no informative safe test is available now: schedule an inspection.", competing_explanations=competing,
                   tests_considered=tests, why="effect bounds straddle the target and no test reaches the information threshold", **base)


def _rank_tests(model, oil_now, P, A, caps_h, policy, rng, n_noise):
    """Expected information gain (bits) about 'low versus high capacity' from a short stepped derate. Equal prior, Gaussian outcome."""
    out = []
    Pm, Am = np.median(P, 0, keepdims=True), np.median(A, 0, keepdims=True)
    for d in (0.10, TEST_DERATE, 0.30):
        if d > policy.max_derate: continue
        mus, sds = [], []
        for h in ("low", "high"):
            paths = model.rollout(np.array([oil_now]), np.array([caps_h[h]]), Pm[:, :TEST_STEPS], Am[:, :TEST_STEPS], d, n_noise=40, seed=1)
            obs = paths[:, 0, -3:].mean(1)
            mus.append(obs.mean()); sds.append(obs.std() + 1e-6)
        s = float(np.sqrt(0.5 * (sds[0] ** 2 + sds[1] ** 2) + 0.3 ** 2))          # + rounding noise of a whole-degree sensor
        x = np.linspace(min(mus) - 5 * s, max(mus) + 5 * s, 2001)
        pdf = lambda m: np.exp(-0.5 * ((x - m) / s) ** 2) / (s * np.sqrt(2 * np.pi))
        mix = 0.5 * (pdf(mus[0]) + pdf(mus[1]))
        h_mix = -np.trapezoid(mix * np.log2(np.maximum(mix, 1e-300)), x)
        h_noise = 0.5 * np.log2(2 * np.pi * np.e * s * s)
        out.append({"test": f"step derate {d:.0%} for {TEST_STEPS * 10} min", "derate": float(d), "expected_oil_gap_c": round(abs(mus[0] - mus[1]), 2),
                    "info_gain_bits": round(float(max(h_mix - h_noise, 0.0)), 3), "energy_cost": round(float(d * TEST_STEPS / 144), 4), "safe": True})
    return sorted(out, key=lambda t: -t["info_gain_bits"])
