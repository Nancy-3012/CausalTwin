"""Read-only diagnostic 2: where does the rollout fit's excess alarm risk come from? Swaps one ingredient at a time
(future inputs, capacity, noise) and compares predicted peak / alarm probability with the oracle outcome."""
import sys, json, copy, numpy as np
from multiprocessing import Pool
sys.path.insert(0, "src"); sys.path.insert(0, "scripts")
import evaluate as ev
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import capacity_interval, analog_futures, LOOKBACK
from cgt.config import POLICY
N, H, LIM = ev.N_STEPS, ev.H, POLICY.oil_limit_c
def variants(m, oil_now, cap_hat, cap_true, P_an, A_an, P_tr, A_tr, seed):
    def run(P, A, cap, noise):
        mm = copy.copy(m)
        if not noise: mm.obs_sd = 0.0; mm.proc_sd = 0.0
        w = P.shape[0]
        paths = mm.rollout(np.full(w, oil_now), np.full(w, cap), P, A, 0.0, n_noise=4 if noise else 1, seed=seed)
        pk = paths.max(2)
        return float(pk.mean()), float((pk >= LIM).mean())
    return {"A engine (analog futures, estimated cap, noise)": run(P_an, A_an, cap_hat, True),
            "B true future inputs, estimated cap, noise": run(P_tr, A_tr, cap_hat, True),
            "C true future inputs, true cap, noise": run(P_tr, A_tr, cap_true, True),
            "D true future inputs, true cap, no noise": run(P_tr, A_tr, cap_true, False)}
def one(args):
    name, seed, fit = args
    sim = GearboxSim(scenario(name, seed=seed, n_steps=N)); df = sim.run(); ntr = int(0.6 * N); tr = df.iloc[:ntr].reset_index(drop=True); hist = df.iloc[:ntr]
    m = GreyBoxOil(n_boot=4); m = m.fit_rollout(tr) if fit == "rollout" else m.fit(tr)
    o, a = df["oil"].to_numpy(), df["ambient"].to_numpy()
    elig = np.where((o >= 53) & (o <= 56.5) & (a >= 20))[0]; elig = elig[(elig > ntr + LOOKBACK) & (elig < N - H - 2)]
    rng = np.random.default_rng(seed); mom = np.sort(rng.choice(elig, size=min(ev.MAX_MOMENTS, len(elig)), replace=False))
    rows = []
    for gi in map(int, mom):
        rec = df.iloc[gi - LOOKBACK:gi + 1]
        oil, power, amb = (rec[c].to_numpy(float) for c in ("oil", "power", "ambient"))
        hat, lo, hi = capacity_interval(m, oil, power, amb)
        P_an, A_an = analog_futures(hist, power[-1], amb[-1], gi, H, 24, np.random.default_rng(seed + gi))
        P_tr = df["power"].to_numpy()[gi + 1:gi + 1 + H][None, :]; A_tr = df["ambient"].to_numpy()[gi + 1:gi + 1 + H][None, :]
        tp = ev.outcome(sim, df, gi, np.zeros(H))
        v = variants(m, float(np.median(oil[-3:])), hat, float(sim.cal["oil_steady_state"]["cooler_capacity"] * sim.eff[gi]), P_an, A_an, P_tr, A_tr, seed + gi)
        rows.append({"fit": fit, "true_peak": tp["peak"], "true_alarm": tp["alarm"], "v": v, "proc_sd": m.proc_sd, "obs_sd": m.obs_sd})
    return rows
if __name__ == "__main__":
    jobs = [("S1_baseline", s, f) for s in range(2000, 2020) for f in ("onestep", "rollout")]
    with Pool(2) as p: out = [r for rs in p.imap_unordered(one, jobs) for r in rs]
    json.dump(out, open("results/cut_investigation2_S1.json", "w")); print(len(out))
