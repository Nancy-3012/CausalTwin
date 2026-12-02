"""Read-only diagnostic (no engine changes): why does the rollout fit cut power on healthy-cooler moments?
Re-runs assess() on the same moments as evaluation v2 (S1_baseline, seeds 2000-2019) with BOTH fits and records the risk
numbers behind each decision next to the oracle outcome. Output: results/cut_investigation.json"""
import sys, json, os, numpy as np
from multiprocessing import Pool
sys.path.insert(0, "src"); sys.path.insert(0, "scripts")
import evaluate as ev
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import assess, LOOKBACK
from cgt.config import POLICY
N, H = ev.N_STEPS, ev.H
def one(args):
    name, seed, fit = args
    sim = GearboxSim(scenario(name, seed=seed, n_steps=N)); df = sim.run(); ntr = int(0.6 * N); tr = df.iloc[:ntr].reset_index(drop=True); hist = df.iloc[:ntr]
    m = GreyBoxOil(n_boot=4); m = m.fit_rollout(tr) if fit == "rollout" else m.fit(tr)
    o, a = df["oil"].to_numpy(), df["ambient"].to_numpy()
    elig = np.where((o >= 53) & (o <= 56.5) & (a >= 20))[0]; elig = elig[(elig > ntr + LOOKBACK) & (elig < N - H - 2)]
    rng = np.random.default_rng(seed); mom = np.sort(rng.choice(elig, size=min(ev.MAX_MOMENTS, len(elig)), replace=False))
    rows = []
    for gi in map(int, mom):
        recent = df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
        base = ev.outcome(sim, df, gi, np.zeros(H))
        r = assess(m, recent, hist, seed=seed + gi, allow_test=False)
        c = {x["derate"]: x for x in r.candidates}
        rows.append({"scenario": name, "seed": seed, "fit": fit, "step": gi, "oil_now": float(recent["oil"].iloc[-3:].median()),
                     "true_alarm": base["alarm"], "true_peak": base["peak"], "decision": r.decision, "derate": r.derate,
                     "risk_central": r.risk_now["central"], "risk_worst": r.risk_now["worst"], "cap_hat": r.capacity["estimate"],
                     "cap_lo": r.capacity["plausible_low"], "cap_hi": r.capacity["plausible_high"], "true_cap": float(sim.cal["oil_steady_state"]["cooler_capacity"] * sim.eff[gi]),
                     "p_central_at": {str(d): c[d]["p_central"] for d in (0.05, 0.1, 0.2, 0.3)}, "robust_at": {str(d): c[d]["robust_share"] for d in (0.05, 0.1, 0.2, 0.3)}})
    return rows
if __name__ == "__main__":
    scen, lo, hi = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    jobs = [(scen, s, f) for s in range(lo, hi + 1) for f in ("onestep", "rollout")]
    with Pool(2) as p: out = [r for rs in p.imap_unordered(one, jobs) for r in rs]
    json.dump(out, open(f"results/cut_investigation_{scen}.json", "w"))
    print(len(out), "moments")
