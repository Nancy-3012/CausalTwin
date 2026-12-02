"""Headline evaluation (see results/PREREGISTRATION.md). Usage: python scripts/evaluate.py run <seed_start> <seed_end>  |  python scripts/evaluate.py report
Writes one JSON per (scenario, seed) to results/runs/ so batches can be run separately; `report` aggregates into results/metrics.json."""
import sys, os, json, glob, hashlib, time, dataclasses; sys.path.insert(0, "src")
import numpy as np, pandas as pd
from multiprocessing import Pool
from sklearn.ensemble import HistGradientBoostingRegressor as GBR
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import assess, analog_futures, DERATE_GRID, LOOKBACK, TEST_DERATE, TEST_STEPS
from cgt.oracle import true_with_schedule, observe_test
from cgt.config import POLICY
SCEN = ["S1_baseline", "S2_hidden_cooler", "S4_regime_change", "S5_hot_summer", "S7_competing_causes"]
N_STEPS = 6 * 24 * 300; MAX_MOMENTS = 12; H = POLICY.horizon_steps; LIM = POLICY.oil_limit_c
RUNDIR = "results/runs"; OUT = "results/metrics.json"; FIT = "onestep"   # v2 (see results/PREREGISTRATION_v2.md): FIT="rollout", RUNDIR/OUT switched by the "v2" flag


def outcome(sim, df, gi, sched):
    tr, pw, pu = true_with_schedule(sim, df, gi, sched)
    return {"alarm": bool(tr.max() >= LIM), "peak": float(tr.max()), "energy_lost": float((pu - pw).sum() / max(pu.sum(), 1e-9))}


def run_one(args):
    name, seed = args
    out_path = f"{RUNDIR}/{name}_{seed}.json"
    if os.path.exists(out_path): return out_path
    sim = GearboxSim(scenario(name, seed=seed, n_steps=N_STEPS)); df = sim.run(); ntr = int(0.6 * N_STEPS)
    tr = df.iloc[:ntr].reset_index(drop=True); hist = df.iloc[:ntr]
    model = GreyBoxOil(n_boot=4).fit_rollout(tr) if FIT == "rollout" else GreyBoxOil(n_boot=4).fit(tr)
    static = GBR(max_iter=150, learning_rate=0.08, random_state=0).fit(tr[["power", "ambient"]].to_numpy(), tr["oil"].to_numpy())
    o, a = df["oil"].to_numpy(), df["ambient"].to_numpy()
    elig = np.where((o >= 53) & (o <= 56.5) & (a >= 20))[0]; elig = elig[(elig > ntr + LOOKBACK) & (elig < N_STEPS - H - 2)]
    rng = np.random.default_rng(seed)
    moments = np.sort(rng.choice(elig, size=min(MAX_MOMENTS, len(elig)), replace=False)) if len(elig) else []
    rows = []
    for gi in moments:
        gi = int(gi)
        recent = df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
        base = outcome(sim, df, gi, np.zeros(H))
        row = {"scenario": name, "seed": seed, "step": gi, "alarm_none": base["alarm"], "peak_none": base["peak"]}
        # preventable: a derate within the cap would have prevented a true alarm
        row["preventable"] = bool(base["alarm"] and not outcome(sim, df, gi, np.full(H, POLICY.max_derate))["alarm"])
        # method 1: correlation what-if
        P, A = analog_futures(hist, recent["power"].iloc[-1], recent["ambient"].iloc[-1], gi, H, 24, np.random.default_rng(seed + gi))
        def static_peak(d):
            Pc = np.minimum(P, (1 - d) * model.rated)
            return static.predict(np.stack([Pc.ravel(), A.ravel()], 1)).reshape(P.shape).max(1).mean()
        if static_peak(0.0) < LIM: d1 = 0.0
        else: d1 = next((float(d) for d in DERATE_GRID if d > 0 and static_peak(d) < LIM), POLICY.max_derate)
        # method 2: causal, no gate (central estimate, first parameter set only)
        r_full = assess(model, recent, hist, seed=seed + gi, allow_test=(FIT != "rollout"))
        cands = r_full.candidates
        if r_full.risk_now["central"] <= POLICY.target_alarm_prob: d2 = 0.0
        else: d2 = next((c["derate"] for c in cands if c["derate"] > 0 and c["p_central"] <= POLICY.target_alarm_prob), POLICY.max_derate)
        # method 3: gate without TEST
        r3 = assess(model, recent, hist, seed=seed + gi, allow_test=False)
        d3 = r3.derate if r3.decision == "ACT" else 0.0
        # method 4: full system
        r4 = r_full; sched4 = np.zeros(H)
        if r4.decision == "TEST":
            extra = observe_test(sim, df, gi, TEST_DERATE, TEST_STEPS)
            rec2 = pd.concat([recent, extra], ignore_index=True)
            pol2 = dataclasses.replace(POLICY, horizon_steps=H - TEST_STEPS)
            r4b = assess(model, rec2, hist, policy=pol2, seed=seed + gi, allow_test=False)
            sched4[:TEST_STEPS] = TEST_DERATE
            if r4b.decision == "ACT": sched4[TEST_STEPS:] = r4b.derate
            row["m4_after_test"] = r4b.decision
            final4 = r4b.decision
        else:
            if r4.decision == "ACT": sched4[:] = r4.derate
            final4 = r4.decision
        for key, sched, dec in (("m1", np.full(H, d1), "ACT" if d1 > 0 else "CLEAR"), ("m2", np.full(H, d2), "ACT" if d2 > 0 else "CLEAR"),
                                 ("m3", np.full(H, d3), r3.decision), ("m4", sched4, final4)):
            res = outcome(sim, df, gi, sched)
            row[key] = {"decision": dec if key != "m4" else r4.decision, "final": dec, "derate_max": float(np.max(sched)), "acted": bool(np.max(sched) > 0),
                        "alarm": res["alarm"], "peak": res["peak"], "energy_lost": res["energy_lost"], "peak_drop": base["peak"] - res["peak"]}
        row["true_cap"] = float(sim.cal["oil_steady_state"]["cooler_capacity"] * sim.eff[gi])
        row["est_cap"] = r_full.capacity.get("estimate")
        rows.append(row)
    os.makedirs(RUNDIR, exist_ok=True)
    json.dump(rows, open(out_path, "w"))
    return out_path


def clean(x):
    """NaN (an undefined rate, e.g. no actions taken) becomes null so the file is valid JSON."""
    if isinstance(x, float) and x != x: return None
    if isinstance(x, dict): return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list): return [clean(v) for v in x]
    return x


def report():
    rows = [r for f in sorted(glob.glob(f"{RUNDIR}/*.json")) for r in json.load(open(f))]
    runs = sorted({(r["scenario"], r["seed"]) for r in rows})
    n_runs = len(glob.glob(f"{RUNDIR}/*.json"))
    rng = np.random.default_rng(0)
    keys = sorted({(r["scenario"], r["seed"]) for r in rows})
    by_run = {k: [r for r in rows if (r["scenario"], r["seed"]) == k] for k in keys}

    def stat(sel_rows, fn):
        return fn(sel_rows)

    def boot(fn, rows_by_run, n=1000):
        ks = list(rows_by_run); vals = []
        for _ in range(n):
            pick = rng.integers(0, len(ks), len(ks)); rr = [r for i in pick for r in rows_by_run[ks[i]]]
            v = fn(rr); vals.append(v)
        vals = np.array(vals, float)
        return [float(np.nanquantile(vals, 0.025)), float(np.nanquantile(vals, 0.975))]

    M = {"m1": "correlation what-if", "m2": "causal, no gate", "m3": "causal with gate", "m4": "full system (with TEST)"}
    def remaining(m): return lambda rr: np.mean([r["alarm_none"] if m == "none" else r[m]["alarm"] for r in rr]) if rr else np.nan
    def avoided(m): return lambda rr: np.mean([r["alarm_none"] and not r[m]["alarm"] for r in rr]) if rr else np.nan
    def energy(m): return lambda rr: np.mean([r[m]["energy_lost"] for r in rr]) if rr else np.nan
    def ineffective(m):
        def f(rr):
            a = [r for r in rr if r[m]["acted"]]
            return np.mean([r[m]["peak_drop"] < 0.3 for r in a]) if a else np.nan
        return f
    def unsafe(m): return lambda rr: np.mean([r[m]["final"] in ("CLEAR", "ACT") and r[m]["alarm"] for r in rr]) if rr else np.nan
    def act_rate(m): return lambda rr: np.mean([r[m]["acted"] for r in rr]) if rr else np.nan
    def abstain(m): return lambda rr: np.mean([r[m]["decision"] == "ABSTAIN" for r in rr]) if rr else np.nan
    def test_rate(m): return lambda rr: np.mean([r[m]["decision"] == "TEST" for r in rr]) if rr else np.nan
    def eff_prev(m):
        def f(rr):
            p = [r for r in rr if r["preventable"]]
            return np.mean([r[m]["acted"] and not r[m]["alarm"] for r in p]) if p else np.nan
        return f
    out = {"n_runs": n_runs, "n_moments": len(rows), "reference_no_action_alarm_rate": [remaining("none")(rows), boot(remaining("none"), by_run)],
           "preventable_moments": int(sum(r["preventable"] for r in rows)), "methods": {}}
    for m in M:
        out["methods"][m] = {"name": M[m]}
        for label, fn in (("overheating_remaining", remaining(m)), ("overheating_avoided", avoided(m)), ("energy_lost", energy(m)), ("ineffective_rate", ineffective(m)),
                          ("unsafe_rate", unsafe(m)), ("action_rate", act_rate(m)), ("abstain_rate", abstain(m)), ("test_rate", test_rate(m)), ("effective_among_preventable", eff_prev(m))):
            out["methods"][m][label] = {"value": float(fn(rows)), "ci95": boot(fn, by_run)}
    # paired differences
    def diff(fa, fb): return lambda rr: fa(rr) - fb(rr)
    out["differences"] = {
        "ineffective m3 minus m1": {"value": float(diff(ineffective("m3"), ineffective("m1"))(rows)), "ci95": boot(diff(ineffective("m3"), ineffective("m1")), by_run)},
        "ineffective m3 minus m2": {"value": float(diff(ineffective("m3"), ineffective("m2"))(rows)), "ci95": boot(diff(ineffective("m3"), ineffective("m2")), by_run)},
        "remaining m3 minus m1": {"value": float(diff(remaining("m3"), remaining("m1"))(rows)), "ci95": boot(diff(remaining("m3"), remaining("m1")), by_run)},
    }
    out["by_scenario"] = {}
    for sc in SCEN:
        rr = [r for r in rows if r["scenario"] == sc]
        if not rr: continue
        out["by_scenario"][sc] = {"moments": len(rr), "no_action_alarm_rate": remaining("none")(rr), **{m: {"remaining": remaining(m)(rr), "action_rate": act_rate(m)(rr),
                                  "ineffective": ineffective(m)(rr), "unsafe": unsafe(m)(rr), "energy": energy(m)(rr)} for m in M}}
    # hypotheses
    mm = out["methods"]; d = out["differences"]
    h = {}
    if FIT == "rollout":
        v1 = json.load(open("results/metrics.json"))["methods"]["m3"]["overheating_avoided"]["value"]
        h["H1 ineffective m3 < m2 (CI excludes 0)"] = bool(d["ineffective m3 minus m2"]["ci95"][1] < 0)
        h["H2 m3 avoids >= 60% of m2's avoided"] = bool(mm["m3"]["overheating_avoided"]["value"] >= 0.6 * mm["m2"]["overheating_avoided"]["value"])
        h["H4 m3 derates in <= 10% of S1 and S5 moments"] = bool(all(out["by_scenario"].get(s_, {}).get("m3", {}).get("action_rate", 0) <= 0.10 for s_ in ("S1_baseline", "S5_hot_summer")))
        h["H5 m3 effective among preventable in S7 >= 40%"] = bool(eff_prev("m3")([r for r in rows if r["scenario"] == "S7_competing_causes"]) >= 0.40)
        h["H6 m1 not better than m3 on overheating remaining"] = bool(mm["m1"]["overheating_remaining"]["value"] >= mm["m3"]["overheating_remaining"]["value"])
        h["H7 m3 energy lost <= 60% of m2's"] = bool(mm["m3"]["energy_lost"]["value"] <= 0.6 * mm["m2"]["energy_lost"]["value"])
        h["H8 v2 m3 avoided >= v1 m3 avoided - 2pp (v1 %.3f)" % v1] = bool(mm["m3"]["overheating_avoided"]["value"] >= v1 - 0.02)
    else:
        h["H1 ineffective m3 < m1 and m3 < m2 (CI excludes 0)"] = bool(d["ineffective m3 minus m1"]["ci95"][1] < 0 and d["ineffective m3 minus m2"]["ci95"][1] < 0)
        h["H2 m3 avoids >= 60% of m2's avoided"] = bool(mm["m3"]["overheating_avoided"]["value"] >= 0.6 * mm["m2"]["overheating_avoided"]["value"])
        h["H3 m4 avoids >= m3 and ineffective <= m3 + 2pp"] = bool(mm["m4"]["overheating_avoided"]["value"] >= mm["m3"]["overheating_avoided"]["value"]
                                                                      and mm["m4"]["ineffective_rate"]["value"] <= mm["m3"]["ineffective_rate"]["value"] + 0.02)
        h["H4 m3 derates in <= 10% of S1 and S5 moments"] = bool(all(out["by_scenario"].get(s_, {}).get("m3", {}).get("action_rate", 0) <= 0.10 for s_ in ("S1_baseline", "S5_hot_summer")))
        h["H5 m3 effective among preventable in S7 >= 40%"] = bool(eff_prev("m3")([r for r in rows if r["scenario"] == "S7_competing_causes"]) >= 0.40)
        h["H6 m1 not better than m3 on overheating remaining"] = bool(mm["m1"]["overheating_remaining"]["value"] >= mm["m3"]["overheating_remaining"]["value"])
    out["hypotheses_pass"] = h
    out["provenance"] = {"preregistration_sha256": hashlib.sha256(open("results/PREREGISTRATION_v2.md" if FIT == "rollout" else "results/PREREGISTRATION.md", "rb").read()).hexdigest(),
                          "code_sha256": {f: hashlib.sha256(open(f, "rb").read()).hexdigest() for f in ("src/cgt/engine.py", "src/cgt/greybox.py", "src/cgt/oracle.py", "scripts/evaluate.py")},
                          "command": ("python scripts/evaluate.py v2 run 2000 2039 && python scripts/evaluate.py v2 report" if FIT == "rollout" else "python scripts/evaluate.py run 1000 1039 && python scripts/evaluate.py report"), "fit": FIT, "data": "SIMULATED, 5 scenarios x 40 seeds, 300 days each",
                          "limits": "model form shared with the simulator; limit 57 C and target 10% are assumptions; one horizon; moments chosen near the limit"}
    json.dump(clean(out), open(OUT, "w"), indent=1, allow_nan=False)
    print(json.dumps({k: out[k] for k in ("n_runs", "n_moments", "preventable_moments", "hypotheses_pass")}, indent=1))


if __name__ == "__main__":
    if "paired" in sys.argv:     # exploratory: the one-step-fit engine on the v2 seeds (decided after seeing v2, so labelled exploratory)
        FIT, RUNDIR, OUT = "onestep", "results/runs_paired", "results/metrics_paired.json"; sys.argv.remove("paired")
    if "v2" in sys.argv:
        FIT, RUNDIR, OUT = "rollout", "results/runs_v2", "results/metrics_v2.json"; sys.argv.remove("v2")
    if sys.argv[1] == "run":
        a, b = int(sys.argv[2]), int(sys.argv[3])
        jobs = [(s, k) for k in range(a, b + 1) for s in SCEN]
        t0 = time.time()
        with Pool(2) as p:
            for i, path in enumerate(p.imap_unordered(run_one, jobs)):
                print(f"{i + 1}/{len(jobs)} {path} {time.time() - t0:.0f}s", flush=True)
    else:
        report()
