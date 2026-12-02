"""Learned structural model of oil temperature and the do(derate) what-if. Uses OBSERVED columns only.

Structure (physics prior): oil[t+1] = g(oil[t], power[t], ambient[t]) + noise, with g monotone increasing in all three.
do(derate d): power is replaced by min(power, (1 - d) * rated); wind and ambient are not touched.
Uncertainty: block-bootstrap ensemble of g, plus residual noise (which also absorbs the 1 C rounding of the readings).
"""
from __future__ import annotations
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor as GBR

FEATURES = ["oil", "power", "ambient"]


class OilDynamics:
    def __init__(self, n_models: int = 8, block_steps: int = 144, seed: int = 0, max_iter: int = 150):
        self.n_models, self.block, self.seed, self.max_iter = n_models, block_steps, seed, max_iter
        self.models: list[GBR] = []
        self.resid_sd = 1.0
        self.rated = 1.0

    def fit(self, df: pd.DataFrame):
        X = df[FEATURES].to_numpy(float)[:-1]; y = df["oil"].to_numpy(float)[1:]
        self.rated = float(np.quantile(df["power"], 0.999))           # estimated rated power (scaled units)
        n = len(X); nb = max(1, n // self.block); rng = np.random.default_rng(self.seed)
        resid = []
        for b in range(self.n_models):
            picks = rng.integers(0, nb, nb)
            idx = np.concatenate([np.arange(k * self.block, min((k + 1) * self.block, n)) for k in picks])
            m = GBR(max_iter=self.max_iter, learning_rate=0.08, max_leaf_nodes=15, min_samples_leaf=40,
                    monotonic_cst=[1, 1, 1], random_state=self.seed + b)
            m.fit(X[idx], y[idx]); self.models.append(m)
            oob = np.setdiff1d(np.arange(n), idx)
            if len(oob) > 100:
                resid.append(y[oob] - m.predict(X[oob]))
        self.resid_sd = float(np.concatenate(resid).std()) if resid else 1.0
        return self

    def rollout(self, oil0, power_path, ambient_path, derate=0.0, n_noise=20, seed=0):
        """oil0: (W,) starting observed oil. power_path, ambient_path: (W, H) future exogenous values (observed, no derate).
        Returns oil paths with shape (n_models * n_noise, W, H)."""
        rng = np.random.default_rng(seed)
        W, H = power_path.shape
        cap = (1.0 - derate) * self.rated
        P = np.minimum(power_path, cap)
        out = np.empty((self.n_models * n_noise, W, H))
        for m_i, m in enumerate(self.models):
            T = np.repeat(oil0[None, :], n_noise, axis=0)                       # (n_noise, W)
            for h in range(H):
                X = np.stack([T.ravel(), np.tile(P[:, h], n_noise), np.tile(ambient_path[:, h], n_noise)], axis=1)
                T = m.predict(X).reshape(n_noise, W) + self.resid_sd * rng.standard_normal((n_noise, W))
                out[m_i * n_noise:(m_i + 1) * n_noise, :, h] = T
        return out


def windows(df: pd.DataFrame, starts: np.ndarray, H: int):
    p = np.stack([df["power"].to_numpy()[s + 1:s + 1 + H] for s in starts])
    a = np.stack([df["ambient"].to_numpy()[s + 1:s + 1 + H] for s in starts])
    return df["oil"].to_numpy()[starts].astype(float), p, a
