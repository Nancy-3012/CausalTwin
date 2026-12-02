"""Export everything the demo site shows, from the real engine and results files, to site/data/demo_data.json. No numbers are typed by hand.
Illustrative moments are chosen by decision type from fresh seeds (3001+), not by outcome; they are examples, not typical cases (the evaluation is in metrics*.json)."""
import sys, json, os, dataclasses; sys.path.insert(0, "src")
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor as GBR
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import assess, analog_futures, DERATE_GRID, LOOKBACK
from cgt.oracle import true_future, verify
from cgt.config import POLICY
N = 6 * 24 * 300; NTR = int(0.6 * N); H = POLICY.horizon_steps; LIM = POLICY.oil_limit_c
# (kind, decision wanted, scenario, first seed, predicate on the oracle verification). Kinds are labelled honestly on the site: a success, a wasted derate, an abstain, a clear.
WANT = [("act_success", "ACT", "S7_competing_causes", 3001, lambda v: v["alarm_without"] and not v["alarm_with"]),
        ("act_wasted", "ACT", "S5_hot_summer", 3005, lambda v: v["peak_without_c"] - v["peak_with_c"] < 0.3),
        ("abstain", "ABSTAIN", "S2_hidden_cooler", 3002, None), ("clear", "CLEAR", "S5_hot_summer", 3003, None)]
CACHE = {}


def get(name, seed):
    if (name, seed) not in CACHE:
        sim = GearboxSim(scenario(name, seed=seed, n_steps=N)); df = sim.run(); hist = df.iloc[:NTR]
        model = GreyBoxOil(n_boot=4).fit(hist.reset_index(drop=True))     # the shipped engine: one-step fit (see results/evaluation_v2.md for why not the rollout fit)
        static = GBR(max_iter=150, learning_rate=0.08, random_state=0).fit(hist[["power", "ambient"]].to_numpy(), hist["oil"].to_numpy())
        CACHE[(name, seed)] = (sim, df, hist, model, static)
    return CACHE[(name, seed)]


def find_moment(want, name, seed, pred=None):
    for sd in range(seed, seed + 12):                     # try neighbouring seeds if a decision type does not occur
        sim, df, hist, model, static = get(name, sd)
        o, a = df["oil"].to_numpy(), df["ambient"].to_numpy()
        elig = np.where((o >= 53) & (o <= 56.5) & (a >= 20))[0]; elig = elig[(elig > NTR + LOOKBACK) & (elig < N - H - 2)]
        for gi in elig[::37]:
            rec = df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
            r = assess(model, rec, hist, seed=1, allow_test=False)
            if r.decision == want and (want != "ACT" or r.derate >= 0.05):
                if pred is None or pred(verify(sim, df, int(gi), r.derate, H, LIM)):
                    return sd, int(gi), rec, r
    raise RuntimeError(f"no {want} moment found")


def band(model, oil0, cap, P, A, d, seed=1):
    paths = model.rollout(np.full(len(P), oil0), np.full(len(P), cap), P, A, d, n_noise=4, seed=seed)   # (M, W, H)
    flat = paths.reshape(-1, paths.shape[-1])
    return [np.round(np.quantile(flat, q, axis=0), 2).tolist() for q in (0.1, 0.5, 0.9)]


def build(kind, want, name, seed, pred):
    sd, gi, rec, r = find_moment(want, name, seed, pred)
    sim, df, hist, model, static = get(name, sd)
    oil_now = float(np.median(rec["oil"].to_numpy()[-3:])); cap = r.capacity["estimate"]
    rng = np.random.default_rng(1)
    P, A = analog_futures(hist, rec["power"].iloc[-1], rec["ambient"].iloc[-1], int(rec["step"].iloc[-1]), H, 24, rng)
    grid = [float(d) for d in DERATE_GRID]
    pred = {str(d): band(model, oil_now, cap, P, A, d) for d in grid}
    truth, ver = {}, {}
    for d in grid:
        tr, pw = true_future(sim, df, gi, d, H, LIM); truth[str(d)] = np.round(tr, 2).tolist()
        v = verify(sim, df, gi, d, H, LIM); ver[str(d)] = v
    # correlation method: static regression oil ~ f(power, ambient), plug in capped power
    def static_peak(d):
        Pc = np.minimum(P, (1 - d) * model.rated)
        return float(static.predict(np.stack([Pc.ravel(), A.ravel()], 1)).reshape(P.shape).max(1).mean())
    cor = {str(d): round(static_peak(d), 2) for d in grid}
    if static_peak(0.0) < LIM: cor_rec = 0.0
    else: cor_rec = next((d for d in grid if d > 0 and static_peak(d) < LIM), POLICY.max_derate)
    past = rec.iloc[-144:]
    return {"kind": kind, "want": want, "scenario": name, "seed": sd, "step": gi, "decision": r.decision, "receipt": r.to_dict(),
            "past": {"hours": np.round((np.arange(len(past)) - len(past) + 1) / 6.0, 3).tolist(), "oil": past["oil"].tolist(),
                     "power": np.round(past["power"].to_numpy() / model.rated, 3).tolist(), "ambient": past["ambient"].tolist()},
            "future_hours": np.round((np.arange(H) + 1) / 6.0, 3).tolist(), "limit_c": LIM, "pred": pred, "truth": truth, "verification": ver,
            "correlation": {"peak_pred_by_derate": cor, "recommended_derate": cor_rec},
            "hidden_truth": {"true_capacity": round(float(sim.cal["oil_steady_state"]["cooler_capacity"] * sim.eff[gi]), 1)}}


def load(p):
    return json.load(open(p)) if os.path.exists(p) else None


out = {"policy": dataclasses.asdict(POLICY), "derate_grid": [float(d) for d in DERATE_GRID], "moments": [build(*w) for w in WANT],
       "evaluation_v1": load("results/metrics.json"), "evaluation_v2": load("results/metrics_v2.json"), "evaluation_rep": load("results/metrics_paired.json"), "r1_real": load("results/r1_real_heldout.json"),
       "watch": load("results/watch_investigation.json") and {"n": len(load("results/watch_investigation.json"))}}
os.makedirs("site/data", exist_ok=True)
def clean(x):
    if isinstance(x, float) and x != x: return None
    if isinstance(x, dict): return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list): return [clean(v) for v in x]
    return x


txt = json.dumps(clean(out), allow_nan=False, default=lambda o: o.item() if hasattr(o, "item") else str(o))
open("site/data/demo_data.json", "w").write(txt)
open("site/data/demo_data.js", "w").write("window.DEMO = " + txt + ";\n")      # also as a script so the page works when opened from disk
for m in out["moments"]:
    print(m["kind"], m["scenario"], "seed", m["seed"], "step", m["step"], "->", m["decision"], m["receipt"]["derate"], "| corr recommends", m["correlation"]["recommended_derate"],
          "| verification at chosen derate:", m["verification"].get(str(m["receipt"]["derate"])) if m["receipt"]["derate"] else "n/a")
print("bytes", os.path.getsize("site/data/demo_data.json"))
