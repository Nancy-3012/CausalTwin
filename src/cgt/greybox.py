"""Grey-box structural model of gearbox oil temperature with a latent cooler capacity. Uses OBSERVED columns only.

Model form (physics prior, taken from the Farm A analysis in handoff E8 and E9, NOT from simulator parameter values):
    free   = 20 + gamma * (ambient - 20) + c0 + c1 * power            oil temperature without regulation
    over   = softplus(free - S)                                       excess the cooler has to remove
    ss     = free - smoothmin(over, cap(t))                           steady state, cap(t) = latent removal capacity
    oil[t+1] = oil[t] + k * (ss - oil[t]) + noise,  k = dt / tau_up if heating else dt / tau_down

Global parameters (gamma, c0, c1, S, tau_up, tau_down) are fitted once. cap(t) is a latent, slowly varying quantity
(piecewise-linear knots every `knot_days`), so a cooler that degrades shows up as a falling capacity, not as a changed
power effect. do(derate d) replaces power by min(power, (1 - d) * rated) and rolls the model forward.

Known limitation: the model form is shared with the simulator, so a simulator test shows parameter recovery under a
correct form. Misspecification is tested on real data (handoff R1) and in the scenarios that bend the form.
"""
from __future__ import annotations
import numpy as np, pandas as pd
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix

DT_H = 1.0 / 6.0
W = 0.7
GLOBAL = ["gamma", "c0", "c1", "S", "tau_up", "tau_down"]


def _softplus(x, w=W):
    return w * np.logaddexp(0.0, x / w)


def steady_state(power, ambient, cap, g):
    free = 20.0 + g["gamma"] * (ambient - 20.0) + g["c0"] + g["c1"] * power
    over = _softplus(free - g["S"])
    removed = -W * np.logaddexp(-over / W, -cap / W)
    return free - removed


def step(oil, power, ambient, cap, g):
    ss = steady_state(power, ambient, cap, g)
    sig = 1.0 / (1.0 + np.exp(-np.clip((ss - oil) / 0.3, -30, 30)))
    k = DT_H * (sig / g["tau_up"] + (1.0 - sig) / g["tau_down"])
    return oil + k * (ss - oil)


def _unpack(theta, nk):
    g = dict(gamma=theta[0], c0=theta[1], c1=theta[2], S=theta[3], tau_up=np.exp(theta[4]), tau_down=np.exp(theta[5]))
    return g, theta[6:6 + nk]


class GreyBoxOil:
    def __init__(self, knot_days: float = 5.0, n_boot: int = 6, block_steps: int = 144, seed: int = 0, smooth_pen: float = 1.0):
        self.knot_steps = int(knot_days * 144); self.n_boot, self.block, self.seed, self.pen = n_boot, block_steps, seed, smooth_pen
        self.members: list[dict] = []     # each: global params dict
        self.rated = 1.0
        self.resid_sd = 1.0; self.obs_sd = 0.3; self.proc_sd = 0.5; self.cap_global = 45.0; self.cap_members = []

    # ---------------- fitting ----------------
    def _fit_core(self, oil, power, amb, theta0=None, fit_global=True, g_fixed=None, cap_init=40.0, valid=None):
        n = len(oil) - 1
        nk = max(2, int(np.ceil(n / self.knot_steps)) + 1)
        kx = np.linspace(0, n, nk)
        t = np.arange(n)
        lo = np.minimum(np.searchsorted(kx, t, side="right") - 1, nk - 2); w1 = (t - kx[lo]) / (kx[lo + 1] - kx[lo])
        ng = 6 if fit_global else 0

        def unpack(th):
            if fit_global:
                g, caps = _unpack(th, nk)
            else:
                g, caps = g_fixed, th
            return g, caps

        def resid(th):
            g, caps = unpack(th)
            cap_t = caps[lo] * (1 - w1) + caps[lo + 1] * w1
            pred = step(oil[:-1], power[:-1], amb[:-1], cap_t, g)
            r = oil[1:] - pred
            if valid is not None: r = r * valid
            return np.concatenate([r, self.pen * np.diff(caps)])

        sp = lil_matrix((n + nk - 1, ng + nk), dtype=int)
        sp[:n, :ng] = 1
        rows = np.arange(n)
        for j in range(2):
            sp[rows, ng + lo + j] = 1
        for k in range(nk - 1):
            sp[n + k, ng + k] = 1; sp[n + k, ng + k + 1] = 1
        if theta0 is None:
            theta0 = np.concatenate(([0.5, 16.0, 70.0, 53.0, np.log(0.7), np.log(4.0)] if fit_global else [], np.full(nk, cap_init)))
        lb = np.concatenate(([0.0, 5.0, 10.0, 40.0, np.log(0.2), np.log(1.0)] if fit_global else [], np.full(nk, 0.0)))
        ub = np.concatenate(([1.5, 30.0, 150.0, 65.0, np.log(3.0), np.log(20.0)] if fit_global else [], np.full(nk, 120.0)))
        res = least_squares(resid, theta0, bounds=(lb, ub), jac_sparsity=sp.tocsr(), x_scale="jac", max_nfev=60)
        g, caps = unpack(res.x)
        return g, caps, res, (kx, nk)

    def fit(self, df: pd.DataFrame, valid=None):
        """valid: optional bool array (len(df)-1) marking consecutive pairs that are truly adjacent in time (use when df joins separate segments)."""
        oil, power, amb = (df[c].to_numpy(float) for c in ("oil", "power", "ambient"))
        self.rated = float(np.quantile(power, 0.999))
        vm = None if valid is None else np.asarray(valid, float)
        g, caps, res, _ = self._fit_core(oil, power, amb, valid=vm)
        self.members = [g]
        n = len(oil) - 1
        pred = step(oil[:-1], power[:-1], amb[:-1], np.interp(np.arange(n), np.linspace(0, n, len(caps)), caps), g)
        r = oil[1:] - pred
        if vm is not None: r = r[vm > 0]
        self.resid_sd = float(r.std())
        # Split the one-step residual into process noise and measurement noise (sensor noise plus whole-degree rounding).
        # With r_t = e_t + eta_{t+1} - (1 - k) eta_t, cov(r_t, r_t+1) = -(1 - k) var(eta), so var(eta) can be read off the lag-1 autocovariance.
        kbar = DT_H / g["tau_down"]
        c1 = float(np.mean((r[:-1] - r.mean()) * (r[1:] - r.mean())))
        self.obs_sd = float(np.sqrt(max(-c1 / (1.0 - kbar), 1e-4)))
        self.proc_sd = float(np.sqrt(max(r.var() - self.obs_sd ** 2 * (1 + (1 - kbar) ** 2), 1e-4)))
        rng = np.random.default_rng(self.seed)
        nb = len(oil) // self.block
        for b in range(self.n_boot):
            picks = rng.integers(0, nb, nb)
            # block bootstrap of contiguous days: refit global params on resampled concatenation (cap knots re-estimated)
            idx = np.concatenate([np.arange(k * self.block, (k + 1) * self.block) for k in picks])
            vb = None if vm is None else (vm[idx[:-1]] * (np.diff(idx) == 1)).astype(float)
            gb, _, _, _ = self._fit_core(oil[idx], power[idx], amb[idx], theta0=None, valid=vb)
            self.members.append(gb)
        return self


    # ---------------- multi-step (rollout) fit ----------------
    @staticmethod
    def _segments(df: pd.DataFrame, valid=None):
        o, p, a = (df[c].to_numpy(float) for c in ("oil", "power", "ambient"))
        if valid is None:
            return [(o, p, a)]
        cuts = np.where(~np.asarray(valid, bool))[0] + 1
        edges = np.concatenate([[0], cuts, [len(o)]])
        return [(o[x:y], p[x:y], a[x:y]) for x, y in zip(edges[:-1], edges[1:]) if y - x > 60]

    @staticmethod
    def _windows(segs, H=36, stride=36):
        O, P, A, Y = [], [], [], []
        for o, p, a in segs:
            for s0 in range(0, len(o) - H - 1, stride):
                O.append(o[s0]); P.append(p[s0 + 1:s0 + 1 + H]); A.append(a[s0 + 1:s0 + 1 + H]); Y.append(o[s0 + 1:s0 + 1 + H])
        return np.array(O), np.stack(P), np.stack(A), np.stack(Y)

    @staticmethod
    def _roll_det(o0, P, A, cap, g):
        T = o0.copy(); out = []
        for h in range(P.shape[1]):
            T = step(T, P[:, h], A[:, h], cap, g); out.append(T)
        return np.stack(out, 1)

    def _fit_windows(self, O, P, A, Y, th0=None):
        th0 = np.array([0.56, 16.5, 68.8, 53.3, np.log(0.72), np.log(4.8), 50.0]) if th0 is None else th0
        def res(th):
            g = dict(gamma=th[0], c0=th[1], c1=th[2], S=th[3], tau_up=np.exp(th[4]), tau_down=np.exp(th[5]))
            return (self._roll_det(O, P, A, th[6], g) - Y).ravel()
        lb = [0, 5, 10, 40, np.log(.2), np.log(1), 5]; ub = [1.5, 30, 150, 65, np.log(3), np.log(20), 120]
        r = least_squares(res, th0, bounds=(lb, ub), x_scale=[.1, 2, 10, 2, .3, .3, 10], max_nfev=80)
        th = r.x
        return dict(gamma=th[0], c0=th[1], c1=th[2], S=th[3], tau_up=float(np.exp(th[4])), tau_down=float(np.exp(th[5]))), float(th[6]), th

    def fit_rollout(self, df: pd.DataFrame, valid=None, max_windows=4000):
        """Fit the global parameters and one capacity by minimising open-loop 6 h rollout error (robust to whole-degree rounding and sensor noise,
        unlike the one-step fit). df may join separate segments; `valid` marks truly adjacent consecutive pairs. Bootstrap = resampling windows."""
        segs = self._segments(df, valid)
        O, P, A, Y = self._windows(segs)
        self.rated = float(np.quantile(df["power"].to_numpy(float), 0.999))
        rng = np.random.default_rng(self.seed)
        keep = rng.choice(len(O), min(len(O), max_windows), replace=False)
        g, cap, th = self._fit_windows(O[keep], P[keep], A[keep], Y[keep])
        self.members = [g]; self.cap_global = cap; self.cap_members = [cap]
        for b in range(self.n_boot):
            pick = rng.choice(len(O), min(len(O), max_windows), replace=True)
            gb, cb, _ = self._fit_windows(O[pick], P[pick], A[pick], Y[pick], th0=th)
            self.members.append(gb); self.cap_members.append(cb)
        # noise split from one-step residuals with the refined parameters
        r_all = []
        for o, p, a in segs:
            r_all.append(o[1:] - step(o[:-1], p[:-1], a[:-1], cap, g))
        r = np.concatenate(r_all); self.resid_sd = float(r.std())
        kbar = DT_H / g["tau_down"]
        c1 = float(np.mean((r[:-1] - r.mean()) * (r[1:] - r.mean())))
        self.obs_sd = float(np.sqrt(max(-c1 / (1.0 - kbar), 1e-4)))
        self.proc_sd = float(np.sqrt(max(r.var() - self.obs_sd ** 2 * (1 + (1 - kbar) ** 2), 1e-4)))
        return self

    def capacity_recent(self, oil, power, amb, g=None, cap_init=40.0):
        """Latent cooler capacity (degrees C removable) estimated from a recent stretch of observations, params fixed."""
        g = g or self.members[0]
        def r(c):
            return oil[1:] - step(oil[:-1], power[:-1], amb[:-1], c[0], g)
        res = least_squares(r, [cap_init], bounds=([0.0], [120.0]))
        return float(res.x[0])

    # ---------------- what-if ----------------
    def rollout(self, oil0, cap, power_path, ambient_path, derate=0.0, n_noise=20, seed=0, members=None):
        """oil0, cap: (W,). power_path, ambient_path: (W, H). Returns paths (n_members*n_noise, W, H)."""
        rng = np.random.default_rng(seed)
        Wn, H = power_path.shape
        P = np.minimum(power_path, (1.0 - derate) * self.rated)
        ms = self.members if members is None else members
        out = np.empty((len(ms) * n_noise, Wn, H))
        for mi, g in enumerate(ms):
            T = np.repeat(np.asarray(oil0, float)[None, :], n_noise, 0) + self.obs_sd * rng.standard_normal((n_noise, Wn))
            for h in range(H):
                T = step(T, P[:, h][None, :], ambient_path[:, h][None, :], np.asarray(cap)[None, :], g) \
                    + self.proc_sd * rng.standard_normal((n_noise, Wn))
                out[mi * n_noise:(mi + 1) * n_noise, :, h] = T
        return out
