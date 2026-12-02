"""Collect everything needed to compare calibration and gate candidates offline (see results/cut_investigation_findings.md).
Per decision moment it stores, for three engine configurations (R0 rollout fit, R1 rollout fit + backtest peak offset, O0 original one-step fit),
the engine's decision and full candidate table, plus the oracle outcome of EVERY grid derate. Gate variants are then evaluated offline
(scripts/calibrate_report.py) without re-running the engine.  Usage: python scripts/calibrate_eval.py <split val|test> <seed_lo> <seed_hi>"""
import sys, os, json, numpy as np
from multiprocessing import Pool
sys.path.insert(0, "src"); sys.path.insert(0, "scripts")
import evaluate as ev
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import assess, LOOKBACK, DERATE_GRID
from cgt.calibration import peak_offset
N, H = ev.N_STEPS, ev.H
SCEN = ev.SCEN
def one(args):
    split, name, seed = args
    path = f"results/calib_{split}/{name}_{seed}.json"
    if os.path.exists(path): return path
    sim = GearboxSim(scenario(name, seed=seed, n_steps=N)); df = sim.run(); ntr = int(0.6 * N); tr = df.iloc[:ntr].reset_index(drop=True); hist = df.iloc[:ntr]
    mr = GreyBoxOil(n_boot=4).fit_rollout(tr); mo = GreyBoxOil(n_boot=4).fit(tr)
    off, n_off = peak_offset(mr, tr, seed=seed)
    o, a = df["oil"].to_numpy(), df["ambient"].to_numpy()
    elig = np.where((o >= 53) & (o <= 56.5) & (a >= 20))[0]; elig = elig[(elig > ntr + LOOKBACK) & (elig < N - H - 2)]
    rng = np.random.default_rng(seed); mom = np.sort(rng.choice(elig, size=min(ev.MAX_MOMENTS, len(elig)), replace=False)) if len(elig) else []
    rows = []
    for gi in map(int, mom):
        recent = df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
        base = ev.outcome(sim, df, gi, np.zeros(H))
        outs = {f"{d:.3f}": ev.outcome(sim, df, gi, np.full(H, float(d))) for d in DERATE_GRID}
        row = {"scenario": name, "seed": seed, "step": gi, "alarm_none": base["alarm"], "peak_none": base["peak"], "offset_c": off, "n_offset": n_off, "outcomes": outs,
               "true_cap": float(sim.cal["oil_steady_state"]["cooler_capacity"] * sim.eff[gi])}
        for key, model, offs in (("R0", mr, 0.0), ("R1", mr, off), ("O0", mo, 0.0)):
            r = assess(model, recent, hist, seed=seed + gi, allow_test=False, peak_offset_c=offs)
            row[key] = {"decision": r.decision, "derate": r.derate, "risk_now": r.risk_now, "candidates": r.candidates, "cap": r.capacity,
                        "support_ok": bool(r.safety_checks[0]["passed"])}
        rows.append(row)
    os.makedirs(os.path.dirname(path), exist_ok=True); json.dump(rows, open(path, "w")); return path
if __name__ == "__main__":
    split, lo, hi = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    jobs = [(split, s_, sd) for s_ in SCEN for sd in range(lo, hi + 1)]
    with Pool(2) as p:
        for i, _ in enumerate(p.imap_unordered(one, jobs)):
            if i % 20 == 0: print(i, len(jobs), flush=True)
