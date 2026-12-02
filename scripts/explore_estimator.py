import sys, time; sys.path.insert(0, "src")
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor as GBR
from cgt.sim.gearbox import GearboxSim, scenario, oil_trajectory
from cgt.estimator import OilDynamics, windows
H = 36
for name in ["S7_competing_causes", "S2_hidden_cooler"]:
    n = 6 * 24 * 300
    sim = GearboxSim(scenario(name, seed=5, n_steps=n)); df = sim.run(); cal = sim.cal
    ntr = int(0.6 * n); tr, te = df.iloc[:ntr].reset_index(drop=True), df.iloc[ntr:].reset_index(drop=True)
    t0 = time.time(); dyn = OilDynamics(n_models=8).fit(tr); fit_s = time.time() - t0
    # evaluation windows: test period, turbine already warm (observed oil >= 52) and ambient >= 20, every 6 steps
    ok = np.where((te["oil"].to_numpy() >= 52) & (te["ambient"].to_numpy() >= 20))[0]
    ok = ok[(ok > 0) & (ok < len(te) - H - 2)][::6]
    oil0, P, A = windows(te, ok, H)
    # truth: roll the TRUE dynamics from the true state with the same noise, under a capped power
    pm = sim.cal["power_curve"]["pmax"]
    def true_peak(d):
        peaks = []
        for s in ok:
            gi = ntr + s
            pw = np.minimum(df["power_uncapped"].to_numpy()[gi:gi + H + 1], (1 - d) * pm)
            tr_ = oil_trajectory(pw, sim.ambient_true[gi:gi + H + 1], sim.eff[gi:gi + H + 1], cal,
                                 sim.proc[gi:gi + H + 1], sim.cfg.process_noise_c, t0=df["oil_true"].to_numpy()[gi])
            peaks.append(tr_[1:].max())
        return np.array(peaks)
    base_true = true_peak(0.0)
    # correlation baseline: static regression oil ~ f(power, ambient, wind), then plug in capped power
    st = GBR(max_iter=150, learning_rate=0.08, random_state=0).fit(tr[["power", "ambient", "wind"]].to_numpy(), tr["oil"].to_numpy())
    wind_te = np.stack([te["wind"].to_numpy()[s + 1:s + 1 + H] for s in ok])
    def static_peak(d):
        Pc = np.minimum(P, (1 - d) * dyn.rated)
        X = np.stack([Pc.ravel(), A.ravel(), wind_te.ravel()], 1)
        return st.predict(X).reshape(P.shape).max(1)
    base_dyn = dyn.rollout(oil0, P, A, 0.0, n_noise=10).max(2)                 # (M, W) peak per path
    print(f"\n=== {name}: fit {fit_s:.0f}s, residual sd {dyn.resid_sd:.2f} C, rated est {dyn.rated:.2f}, windows {len(ok)}, "
          f"true baseline peak mean {base_true.mean():.1f}, windows with true peak >= 57: {(base_true>=57).mean():.0%}")
    print(f"{'d':>5} | {'true dPeak':>10} | {'causal-twin dPeak (MAE, bias, corr)':>38} | {'correlation-baseline dPeak (MAE, bias)':>40}")
    for d in (0.05, 0.10, 0.20):
        tp = base_true - true_peak(d)
        dp = (base_dyn - dyn.rollout(oil0, P, A, d, n_noise=10).max(2)).mean(0)
        sp = static_peak(0.0) - static_peak(d)
        c = np.corrcoef(tp, dp)[0, 1] if tp.std() > 1e-9 and dp.std() > 1e-9 else float("nan")
        print(f"{d:>5.2f} | {tp.mean():>10.2f} | mean {dp.mean():5.2f}  MAE {np.abs(dp-tp).mean():4.2f}  bias {np.mean(dp-tp):+5.2f}  corr {c:4.2f} | mean {sp.mean():5.2f}  MAE {np.abs(sp-tp).mean():4.2f}  bias {np.mean(sp-tp):+5.2f}")
