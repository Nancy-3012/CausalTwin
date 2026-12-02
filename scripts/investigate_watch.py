import sys, json; sys.path.insert(0, "src")
import numpy as np
from math import erf
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil, step
from cgt.engine import assess, capacity_interval, LOOKBACK
from cgt.oracle import verify
from cgt.config import POLICY
N = 6 * 24 * 300; NTR = int(0.6 * N); H = POLICY.horizon_steps


def info_bits(d2):
    """MI (bits) of a binary equal-prior hypothesis observed through Gaussian evidence with squared separation d2 = sum(delta^2)/sigma^2."""
    s = np.sqrt(d2); x = np.linspace(-8, 8 + s, 4001)
    pdf = lambda m: np.exp(-0.5 * (x - m) ** 2) / np.sqrt(2 * np.pi)
    mix = 0.5 * (pdf(0) + pdf(s))
    return float(max(-np.trapezoid(mix * np.log2(np.maximum(mix, 1e-300)), x) - 0.5 * np.log2(2 * np.pi * np.e), 0))


rows = []
for name in ["S2_hidden_cooler", "S4_regime_change", "S7_competing_causes"]:
    for seed in range(21, 29):
        sim = GearboxSim(scenario(name, seed=seed, n_steps=N)); df = sim.run(); hist = df.iloc[:NTR]
        model = GreyBoxOil(n_boot=4).fit(hist.reset_index(drop=True)); g = model.members[0]
        o, a = df["oil"].to_numpy(), df["ambient"].to_numpy()
        elig = np.where((o >= 53) & (o <= 56.5) & (a >= 20))[0]; elig = elig[(elig > NTR + LOOKBACK) & (elig < N - 80)]
        rng = np.random.default_rng(seed); mom = np.sort(rng.choice(elig, size=min(12, len(elig)), replace=False))
        for gi in mom:
            rec = df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
            r = assess(model, rec, hist, seed=1, allow_test=False)
            if not (r.decision == "ABSTAIN" and r.why.startswith("effect bounds")): continue
            c_lo, c_hat, c_hi = r.capacity["plausible_low"], r.capacity["estimate"], r.capacity["plausible_high"]
            row = {"scenario": name, "seed": seed, "step": int(gi), "width_before": c_hi - c_lo}
            for W in (6, 12, 24, 36):
                sl = slice(gi, gi + W + 1)
                ob, pw, am = o[sl].astype(float), df["power"].to_numpy()[sl], a[sl].astype(float)
                dlt = step(ob[:-1], pw[:-1], am[:-1], c_lo, g) - step(ob[:-1], pw[:-1], am[:-1], c_hi, g)
                d2 = float(np.sum(dlt ** 2) / model.proc_sd ** 2)
                rec2 = df.iloc[gi + W - LOOKBACK:gi + W + 1][["step", "oil", "power", "ambient"]]
                _, l2, h2 = capacity_interval(model, rec2["oil"].to_numpy(float), rec2["power"].to_numpy(float), rec2["ambient"].to_numpy(float))
                r2 = assess(model, rec2, hist, seed=1, allow_test=False)
                row[f"W{W}"] = {"info_bits": info_bits(d2), "width_after": h2 - l2, "decision_after": r2.decision, "derate_after": r2.derate}
                if r2.decision == "ACT":
                    row[f"W{W}"]["verify"] = verify(sim, df, gi + W, r2.derate, H, POLICY.oil_limit_c)
            rows.append(row)
        print(name, seed, len(rows), flush=True)
json.dump(rows, open("results/watch_investigation.json", "w"), indent=1)
n = len(rows); print("ambiguous moments:", n)
for W, h in ((6, 1), (12, 2), (24, 4), (36, 6)):
    k = f"W{W}"
    ig = np.array([r[k]["info_bits"] for r in rows]); wb = np.array([r["width_before"] for r in rows]); wa = np.array([r[k]["width_after"] for r in rows])
    good = ig >= 0.10; shrink = (wb - wa) / np.maximum(wb, 1e-9)
    dec = [r[k]["decision_after"] for r in rows]
    print(f"{h} h: info>=0.10 bits in {good.mean():.0%}; median info {np.median(ig):.3f}; median width before {np.median(wb):.0f} after {np.median(wa):.0f}; "
          f"median shrink where info>=0.10: {np.median(shrink[good]) if good.any() else float('nan'):.0%}; decisions after {dict(zip(*np.unique(dec, return_counts=True)))}")
