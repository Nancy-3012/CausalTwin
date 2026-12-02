"""Offline comparison of calibration and gate candidates on stored per-moment engine outputs (scripts/calibrate_eval.py).
Usage: python scripts/calibrate_report.py val            (all candidates, selection rule applied)
       python scripts/calibrate_report.py test <config>  (one pre-selected config, e.g. R1:0.05:10, plus the references)"""
import sys, glob, json, itertools, numpy as np
sys.path.insert(0, "src")
TARGET, MIN_ROBUST = 0.10, 0.80
HEALTHY = ("S1_baseline", "S5_hot_summer")
def decide(rec, mine=0.02, ratio=0.0):
    if not rec["support_ok"]: return "ABSTAIN", 0.0
    cands, risk = rec["candidates"], rec["risk_now"]
    if risk["worst"] <= TARGET or risk["central"] <= TARGET: return "CLEAR", 0.0
    for i, c in enumerate(cands[:-1]):
        gain = risk["central"] - c["p_central"]
        if c["derate"] > 0 and c["robust_share"] >= MIN_ROBUST and c["p_central"] <= TARGET and cands[i + 1]["p_central"] <= TARGET and gain >= mine \
           and (ratio <= 0 or gain / max(c["energy_cost"], 1e-6) >= ratio):
            return "ACT", c["derate"]
    return "ABSTAIN", 0.0
def evaluate(rows, key, mine, ratio):
    n = len(rows); acted = avoided = unsafe = ineff = abst = unneeded = remain = 0; en = 0.0; hn = hcut = hun = 0
    for r in rows:
        dec, d = decide(r[key], mine, ratio); o = r["outcomes"][f"{d:.3f}"]; a = d > 0
        remain += o["alarm"]; acted += a; abst += dec == "ABSTAIN"; en += o["energy_lost"]
        avoided += r["alarm_none"] and not o["alarm"]; unsafe += dec in ("CLEAR", "ACT") and o["alarm"]
        ineff += a and (r["peak_none"] - o["peak"] < 0.3)
        if r["scenario"] in HEALTHY: hn += 1; hcut += a; hun += a and not r["alarm_none"]
    return {"n": n, "alarms_avoided": avoided / n, "overheating_remaining": remain / n,
            "healthy_cut_rate": hcut / max(hn, 1), "healthy_unneeded_cut_rate": hun / max(hn, 1), "abstain_rate": abst / n,
            "energy_lost": en / n, "unsafe_rate": unsafe / n, "ineffective_among_acted": ineff / max(acted, 1), "action_rate": acted / n}
def load(split): return [r for f in sorted(glob.glob(f"results/calib_{split}/*.json")) for r in json.load(open(f))]
def boot(rows, key, mine, ratio, fns, n=500):
    runs = {}
    for r in rows: runs.setdefault((r["scenario"], r["seed"]), []).append(r)
    ks = list(runs); rng = np.random.default_rng(0); acc = {m: [] for m in fns}
    for _ in range(n):
        rr = [x for i in rng.integers(0, len(ks), len(ks)) for x in runs[ks[i]]]; e = evaluate(rr, key, mine, ratio)
        for m in fns: acc[m].append(e[m])
    return {m: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for m, v in acc.items()}
FN = ("alarms_avoided", "healthy_unneeded_cut_rate", "abstain_rate", "energy_lost", "unsafe_rate")
if __name__ == "__main__":
    split = sys.argv[1]; rows = load(split)
    # replication check: the offline gate must reproduce the engine's stored decisions
    bad = sum(decide(r[k])[0] != r[k]["decision"] or abs(decide(r[k])[1] - (r[k]["derate"] or 0.0)) > 1e-9 for r in rows for k in ("R0", "R1", "O0"))
    print(f"{split}: {len(rows)} moments, {len({(r['scenario'], r['seed']) for r in rows})} runs; offline gate disagrees with engine on {bad} of {3 * len(rows)} stored decisions")
    grid = [(k, m, q) for k in ("R0", "R1") for m in (0.02, 0.05, 0.08) for q in (0, 5, 10, 20)] + [("O0", 0.02, 0)]
    res = {f"{k}:{m}:{q}": evaluate(rows, k, m, q) for k, m, q in grid}
    if split == "val":
        base = res["R0:0.02:0"]
        print(f"{'config':12s} avoided  remain  healthyCut healthyUnneeded abstain energy unsafe ineff  qualifies")
        winners = []
        for name, e in res.items():
            ok = name[:2] != "O0" and e["alarms_avoided"] >= base["alarms_avoided"] - 0.01 and e["unsafe_rate"] <= base["unsafe_rate"] + 0.01 and e["abstain_rate"] <= 0.25
            if ok: winners.append((e["healthy_unneeded_cut_rate"], name))
            print(f"{name:12s} {e['alarms_avoided']:.3f}  {e['overheating_remaining']:.3f}  {e['healthy_cut_rate']:.3f}      {e['healthy_unneeded_cut_rate']:.3f}         {e['abstain_rate']:.3f}  {e['energy_lost']:.4f} {e['unsafe_rate']:.3f}  {e['ineffective_among_acted']:.2f}  {'yes' if ok else ''}")
        win = min(winners)[1] if winners else None
        print("selected by the pre-declared rule:", win or "none qualifies -> ship the one-step fit and report the failure")
        json.dump({"results": res, "selected": win}, open("results/calibration_validation.json", "w"), indent=1)
    else:
        cfg = sys.argv[2]; k, m, q = cfg.split(":"); out = {}
        for name, (kk, mm, qq) in {"selected " + cfg: (k, float(m), float(q)), "R0 (rollout, no change)": ("R0", 0.02, 0), "O0 (original one-step)": ("O0", 0.02, 0)}.items():
            out[name] = {"point": evaluate(rows, kk, mm, qq), "ci95": boot(rows, kk, mm, qq, FN)}
            print(name, json.dumps(out[name]["point"], indent=0))
        json.dump(out, open("results/calibration_test.json", "w"), indent=1)
