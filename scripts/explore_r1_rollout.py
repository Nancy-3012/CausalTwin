import sys, os, json, time; sys.path.insert(0, "src"); sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
from scipy.optimize import least_squares
import real_r1 as R
from cgt.data.farma import event_info
from cgt.greybox import step, GreyBoxOil
H = 36
ev = event_info(); assets = sorted(int(a) for a in ev["asset"].unique())
frames = {a: R.asset_frame(a, ev) for a in assets}

def windows_of(d, stride=36):
    X = []
    for sg, g in d.groupby("seg"):
        o, p, a = g["oil"].to_numpy(float), g["power"].to_numpy(float), g["ambient"].to_numpy(float)
        for s in range(0, len(g) - H - 1, stride):
            X.append((o[s], p[s:s + H], a[s:s + H], o[s + 1:s + 1 + H]))
    return (np.array([x[0] for x in X]), np.stack([x[1] for x in X]), np.stack([x[2] for x in X]), np.stack([x[3] for x in X]))

def roll(o0, P, A, cap, g):
    T = o0.copy(); out = []
    for h in range(P.shape[1]):
        T = step(T, P[:, h], A[:, h], cap, g); out.append(T)
    return np.stack(out, 1)

def fit_roll(train_assets):
    W = [windows_of(frames[a]) for a in train_assets]
    o0, P, A, Y = (np.concatenate([w[i] for w in W]) for i in range(4))
    keep = np.random.default_rng(0).choice(len(o0), min(len(o0), 4000), replace=False); o0, P, A, Y = o0[keep], P[keep], A[keep], Y[keep]
    th0 = np.array([0.56, 16.5, 68.8, 53.3, np.log(0.72), np.log(4.8), 51.8])
    def res(th):
        g = dict(gamma=th[0], c0=th[1], c1=th[2], S=th[3], tau_up=np.exp(th[4]), tau_down=np.exp(th[5]))
        return (roll(o0, P, A, th[6], g) - Y).ravel()
    lb = [0, 5, 10, 40, np.log(.2), np.log(1), 5]; ub = [1.5, 30, 150, 65, np.log(3), np.log(20), 120]
    r = least_squares(res, th0, bounds=(lb, ub), x_scale=[.1, 2, 10, 2, .3, .3, 10], max_nfev=80)
    th = r.x; return dict(gamma=th[0], c0=th[1], c1=th[2], S=th[3], tau_up=float(np.exp(th[4])), tau_down=float(np.exp(th[5]))), float(th[6]), float(np.sqrt(np.mean(r.fun ** 2)))

out = []
for held in assets:
    t0 = time.time(); g, cap0, trmse = fit_roll([a for a in assets if a != held])
    o0, P, A, Y = windows_of(frames[held], stride=72)
    rated = float(np.quantile(frames[held]["power"], 0.999))
    for tag, capv in (("global capacity", np.full(len(o0), cap0)),):
        pred = roll(o0, P, A, capv, g)
        near = (o0 >= 53) & (A[:, 0] >= 20)
        d = dict(held_out_asset=held, variant=tag, fit_s=round(time.time() - t0), train_rmse_6h=round(trmse, 2), params={k: round(float(v), 3) for k, v in g.items()}, capacity=round(cap0, 1), windows=len(o0))
        for nm, m in (("all", np.ones(len(o0), bool)), ("near_limit", near)):
            d[nm] = {"n": int(m.sum()), **{f"rmse_{(h + 1) * 10}": round(float(np.sqrt(np.mean((pred[m, h] - Y[m, h]) ** 2))), 2) for h in (5, 17, 35)},
                     **{f"persist_{(h + 1) * 10}": round(float(np.sqrt(np.mean((o0[m] - Y[m, h]) ** 2))), 2) for h in (5, 17, 35)},
                     "bias_360": round(float(np.mean(pred[m, 35] - Y[m, 35])), 2), "peak_mae": round(float(np.mean(np.abs(pred[m].max(1) - Y[m].max(1)))), 2), "peak_bias": round(float(np.mean(pred[m].max(1) - Y[m].max(1))), 2)}
        out.append(d); print(json.dumps(d), flush=True)
json.dump(out, open("results/r1_rollout_fit.json", "w"), indent=1)
