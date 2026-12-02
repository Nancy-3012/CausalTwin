import sys, time; sys.path.insert(0, "src")
import numpy as np
from cgt.sim.gearbox import GearboxSim, scenario, oil_trajectory
from cgt.greybox import GreyBoxOil
from cgt.estimator import windows
H = 36; LOOK = 432   # 3 days of past data to estimate current cooler capacity
for name in ["S7_competing_causes", "S2_hidden_cooler"]:
    n = 6 * 24 * 300
    sim = GearboxSim(scenario(name, seed=5, n_steps=n)); df = sim.run(); cal = sim.cal
    ntr = int(0.6 * n); tr, te = df.iloc[:ntr].reset_index(drop=True), df.iloc[ntr:].reset_index(drop=True)
    t0 = time.time(); gb = GreyBoxOil(n_boot=4).fit(tr); fs = time.time() - t0
    g = gb.members[0]; o = cal["oil_steady_state"]
    print(f"\n=== {name}: fit {fs:.0f}s resid sd {gb.resid_sd:.2f}; fitted gamma {g['gamma']:.2f} c0 {g['c0']:.1f} c1 {g['c1']:.1f} S {g['S']:.1f} tau {g['tau_up']:.2f}/{g['tau_down']:.2f}"
          f" (sim: {o['ambient_coupling_gamma']:.2f} {o['c0']:.1f} {o['c1']:.1f} {o['setpoint_S']:.1f} {o['tau_up_hours']:.2f}/{o['tau_down_hours']:.2f})")
    ok = np.where((te["oil"].to_numpy() >= 52) & (te["ambient"].to_numpy() >= 20))[0]
    ok = ok[(ok > LOOK) & (ok < len(te) - H - 2)][::6]
    oil0, P, A = windows(te, ok, H)
    oo, pp, aa = (te[c].to_numpy(float) for c in ("oil", "power", "ambient"))
    cap = np.array([gb.capacity_recent(oo[s - LOOK:s + 1], pp[s - LOOK:s + 1], aa[s - LOOK:s + 1]) for s in ok])
    true_cap = np.array([o["cooler_capacity"] * sim.eff[ntr + s] for s in ok])
    print(f"capacity estimate vs true: corr {np.corrcoef(cap, true_cap)[0,1]:.2f}, mean est {cap.mean():.1f}, mean true {true_cap.mean():.1f}")
    pm = cal["power_curve"]["pmax"]
    def true_peak(d):
        out = []
        for s in ok:
            gi = ntr + s
            pw = np.minimum(df["power_uncapped"].to_numpy()[gi:gi + H + 1], (1 - d) * pm)
            out.append(oil_trajectory(pw, sim.ambient_true[gi:gi + H + 1], sim.eff[gi:gi + H + 1], cal,
                                      sim.proc[gi:gi + H + 1], sim.cfg.process_noise_c, t0=df["oil_true"].to_numpy()[gi])[1:].max())
        return np.array(out)
    base_true = true_peak(0.0)
    base = gb.rollout(oil0, cap, P, A, 0.0, n_noise=8).max(2)
    print(f"windows {len(ok)}; {'d':>5} | true dPeak | grey-box dPeak (mean, MAE, bias, corr, 80% interval covers truth)")
    for d in (0.05, 0.10, 0.20):
        tp = base_true - true_peak(d)
        r = base - gb.rollout(oil0, cap, P, A, d, n_noise=8).max(2)          # (members*noise, W)
        dp = r.mean(0); lo, hi = np.quantile(r, 0.1, 0), np.quantile(r, 0.9, 0)
        c = np.corrcoef(tp, dp)[0, 1] if tp.std() > 1e-9 and dp.std() > 1e-9 else float("nan")
        print(f"{'':>13}{d:>5.2f} | {tp.mean():>9.2f} | mean {dp.mean():5.2f} MAE {np.abs(dp-tp).mean():4.2f} bias {np.mean(dp-tp):+5.2f} corr {c:4.2f} cover {np.mean((tp>=lo)&(tp<=hi)):.0%}")
