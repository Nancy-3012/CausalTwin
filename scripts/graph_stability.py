"""Dynamic causal graph: regime-indexed PCMCI+ graphs with rolling-window stability, scored against the simulator truth.
Pre-registered in results/PREREGISTRATION_graph.md (SHA-256 recorded in the output). SIMULATED data only.
Run: python scripts/graph_stability.py   (about 10 minutes)  ->  results/graph_stability.json"""
import sys, json, hashlib, time; sys.path.insert(0, "src")
import numpy as np
from cgt.sim.gearbox import GearboxSim, scenario, GROUND_TRUTH_EDGES
from cgt.discovery import run_pcmci_plus, edges_from_result, orient_with_priors

SCEN = {"S7_competing_causes": 5001, "S5_hot_summer": 5002}
DAYS, WIN_DAYS, NWIN, STABLE, MIN_N = 365, 120, 20, 0.80, 1500
STEPS_DAY = 144
REGIMES = {"ALL": lambda w: np.ones(len(w), bool),
           "MILD": lambda w: (w["ambient"] < 26).to_numpy(),
           "HOT_WINDY": lambda w: ((w["ambient"] >= 26) & (w["wind"] >= 8)).to_numpy()}
TRUE = {(s, t, l) for s, t, l, g, n in GROUND_TRUTH_EDGES if s in ("wind", "ambient", "power", "oil") and t in ("power", "gen_rpm", "oil", "bearing") and s != t}
TRUE -= {("derate", "power", 0)}


def main():
    pre = hashlib.sha256(open("results/PREREGISTRATION_graph.md", "rb").read()).hexdigest()
    rng = np.random.default_rng(5100)
    starts = sorted(int(x) for x in rng.integers(0, DAYS - WIN_DAYS + 1, NWIN))
    out = {"preregistration_sha256": pre, "window_starts_day": starts, "window_days": WIN_DAYS, "stable_threshold": STABLE,
           "method": "PCMCI+ ParCorr tau_max 3 alpha 0.01 with physical priors and prior-based orientation", "true_observed_links": sorted(map(list, TRUE)), "scenarios": {}}
    for name, seed in SCEN.items():
        df = GearboxSim(scenario(name, seed=seed, n_steps=DAYS * STEPS_DAY)).run()
        res_s = {}
        for rname, rf in REGIMES.items():
            found, vals, used, skipped = {}, {}, 0, 0
            share = []
            for d0 in starts:
                w = df.iloc[d0 * STEPS_DAY:(d0 + WIN_DAYS) * STEPS_DAY].reset_index(drop=True)
                m = rf(w); share.append(float(m.mean()))
                if m.sum() < MIN_N: skipped += 1; continue
                r, nodes = run_pcmci_plus(w, tau_max=3, alpha=0.01, regime_mask=None if rname == "ALL" else m)
                d = orient_with_priors(edges_from_result(r, nodes, 0.01)); used += 1
                for k, v in d.items():
                    if k == "_violations" or k[0] == k[1]: continue
                    found[k] = found.get(k, 0) + 1; vals.setdefault(k, []).append(v)
            edges = []
            for k, c in sorted(found.items(), key=lambda kv: -kv[1]):
                v = np.array(vals[k]); med = float(np.median(v)); same = float(np.mean(np.sign(v) == np.sign(med)))
                edges.append({"source": k[0], "target": k[1], "lag": k[2], "freq": round(c / used, 3) if used else 0.0, "median_partial_corr": round(med, 3),
                              "sign_agree": round(same, 3), "stable": bool(used and c / used >= STABLE), "true": k in TRUE})
            stable = {(e["source"], e["target"], e["lag"]) for e in edges if e["stable"]}
            res_s[rname] = {"windows_used": used, "windows_skipped": skipped, "regime_share_mean": round(float(np.mean(share)), 3), "edges": edges,
                            "true_found": sorted(map(list, stable & TRUE)), "true_missed": sorted(map(list, TRUE - stable)), "extra_stable": sorted(map(list, stable - TRUE))}
            print(name, rname, used, "stable", len(stable), "true found", len(stable & TRUE), "extra", len(stable - TRUE), flush=True)
        out["scenarios"][name] = {"seed": seed, "regimes": res_s}

    def edge(sc, rg, k):
        for e in out["scenarios"][sc]["regimes"][rg]["edges"]:
            if (e["source"], e["target"], e["lag"]) == k: return e
        return None
    po = ("power", "oil", 1)
    e1, e2, e3 = edge("S7_competing_causes", "HOT_WINDY", po), edge("S7_competing_causes", "ALL", po), edge("S5_hot_summer", "HOT_WINDY", po)
    out["hypotheses"] = {"H1_S7_hot_windy_power_to_oil_stable_positive": bool(e1 and e1["stable"] and e1["median_partial_corr"] > 0),
                         "H2_S7_all_power_to_oil_not_stable": not (e2 and e2["stable"]),
                         "H3_S5_hot_windy_power_to_oil_not_stable": not (e3 and e3["stable"]),
                         "detail": {"H1": e1, "H2": e2, "H3": e3}}
    json.dump(out, open("results/graph_stability.json", "w"), indent=1)
    print(json.dumps(out["hypotheses"], indent=1))


if __name__ == "__main__":
    t = time.time(); main(); print("seconds", round(time.time() - t))
