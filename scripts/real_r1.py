"""R1: held-out fit of the grey-box thermal model on REAL Farm A data (leave one turbine out). Usage: CGT_FARMA_DIR=... python scripts/real_r1.py [asset ...]
Fit on normal-operation 'train' rows (status 0) of four turbines; test on the fifth by open-loop 6 h rollouts from the observed oil temperature using the real power and
ambient, with the cooler capacity re-estimated from the previous 3 days of the held-out turbine (as the engine would). Real data, no derating present."""
import sys, os, json, time; sys.path.insert(0, "src")
import numpy as np, pandas as pd
from cgt.data.farma import event_info, load_dataset
from cgt.config import COL
from cgt.greybox import GreyBoxOil
H, LOOK, STRIDE = 36, 432, 72


def asset_frame(asset, ev):
    parts = []
    for eid in ev[ev["asset"] == asset]["event_id"]:
        d = load_dataset(int(eid)); d = d[(d[COL["status"]] == 0) & (d["train_test"] == "train")]
        parts.append(d[[COL["time"], COL["oil"], COL["power"], COL["ambient"]]])
    d = pd.concat(parts).drop_duplicates(COL["time"]).sort_values(COL["time"]).reset_index(drop=True)
    d.columns = ["time", "oil", "power", "ambient"]
    d = d.dropna()
    seg = (d["time"].diff() != pd.Timedelta(minutes=10)).cumsum()
    d["seg"] = seg.values
    return d


def pairs_valid(d):
    return (d["seg"].to_numpy()[1:] == d["seg"].to_numpy()[:-1])


def evaluate(asset):
    ev = event_info(); assets = sorted(ev["asset"].unique())
    train = pd.concat([asset_frame(a, ev) for a in assets if a != asset], ignore_index=True)
    # make seg ids unique across assets
    train["seg"] = (train["seg"] != train["seg"].shift()).cumsum()
    # joins between assets break adjacency via seg change; verify pairs
    t0 = time.time(); model = GreyBoxOil(n_boot=4).fit_rollout(train, valid=pairs_valid(train)); fit_s = time.time() - t0
    test = asset_frame(asset, ev)
    rows = []
    for sg, g in test.groupby("seg"):
        g = g.reset_index(drop=True)
        if len(g) < LOOK + H + 2: continue
        oil, pw, am = g["oil"].to_numpy(float), g["power"].to_numpy(float), g["ambient"].to_numpy(float)
        starts = np.arange(LOOK, len(g) - H - 1, STRIDE)
        caps = np.full(len(starts), model.cap_global)              # healthy-fleet capacity (the fit has one capacity for all training turbines)
        caps_recent = np.array([model.capacity_recent(oil[s - LOOK:s + 1], pw[s - LOOK:s + 1], am[s - LOOK:s + 1], cap_init=model.cap_global) for s in starts])
        P = np.stack([pw[s + 1:s + 1 + H] for s in starts]); A = np.stack([am[s + 1:s + 1 + H] for s in starts])
        paths = model.rollout(oil[starts], caps, P, A, 0.0, n_noise=6, seed=0)          # (M, W, H)
        obs = np.stack([oil[s + 1:s + 1 + H] for s in starts])
        paths_r = model.rollout(oil[starts], caps_recent, P, A, 0.0, n_noise=6, seed=0)
        rows.append(dict(o0=oil[starts], a0=am[starts], cap=caps, pred_r=paths_r.mean(0), cap_r=caps_recent, pred=paths.mean(0), lo=np.quantile(paths, 0.1, 0), hi=np.quantile(paths, 0.9, 0),
                         obs=obs, pk_pred=paths.max(2).mean(0), pk_obs=obs.max(1)))
    cat = lambda k: np.concatenate([r[k] for r in rows])
    o0, a0, cap, pred, lo, hi, obs, pkp, pko, pred_r, cap_r = (cat(k) for k in ("o0", "a0", "cap", "pred", "lo", "hi", "obs", "pk_pred", "pk_obs", "pred_r", "cap_r"))
    out = {"held_out_asset": int(asset), "fit_seconds": round(fit_s), "n_train_rows": int(len(train)), "n_windows": int(len(o0)), "params": {k: round(float(v), 3) for k, v in model.members[0].items()},
           "proc_sd": round(model.proc_sd, 3), "obs_sd": round(model.obs_sd, 3), "capacity_fleet": round(float(model.cap_global), 1), "capacity_recent_median": round(float(np.median(cap_r)), 1),
           "rmse_6h_with_recent_capacity": round(float(np.sqrt(np.mean((pred_r[:, 35] - obs[:, 35]) ** 2))), 2)}
    for name, m in (("all", np.ones(len(o0), bool)), ("near_limit", (o0 >= 53) & (a0 >= 20))):
        if m.sum() < 10: continue
        d = {"windows": int(m.sum())}
        for h in (5, 17, 35):       # 1 h, 3 h, 6 h ahead
            d[f"rmse_{(h + 1) * 10}min"] = round(float(np.sqrt(np.mean((pred[m, h] - obs[m, h]) ** 2))), 2)
            d[f"persistence_rmse_{(h + 1) * 10}min"] = round(float(np.sqrt(np.mean((o0[m] - obs[m, h]) ** 2))), 2)
            d[f"bias_{(h + 1) * 10}min"] = round(float(np.mean(pred[m, h] - obs[m, h])), 2)
        d["interval80_coverage_6h"] = round(float(np.mean((obs[m, 35] >= lo[m, 35]) & (obs[m, 35] <= hi[m, 35]))), 2)
        d["peak_mae_6h"] = round(float(np.mean(np.abs(pkp[m] - pko[m]))), 2); d["peak_bias_6h"] = round(float(np.mean(pkp[m] - pko[m])), 2)
        out[name] = d
    return out


if __name__ == "__main__":
    ev = event_info(); assets = [int(a) for a in sys.argv[1:]] or [int(a) for a in sorted(ev["asset"].unique())]
    res = []
    for a in assets:
        r = evaluate(a); res.append(r); print(json.dumps(r), flush=True)
        json.dump(res, open("results/r1_real_heldout.json", "w"), indent=1)
