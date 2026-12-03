"""Export results/graph_stability.json to site/data/graph_data.js for the causal graph panel. No numbers are typed by hand.
Edges seen in fewer than 15 percent of windows are dropped from the panel (the full list stays in the results file)."""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_FREQ = 0.15
r = json.load(open(os.path.join(ROOT, "results", "graph_stability.json")))
out = {"preregistration_sha256": r["preregistration_sha256"], "stable_threshold": r["stable_threshold"], "window_days": r["window_days"],
       "n_windows": len(r["window_starts_day"]), "true_observed_links": r["true_observed_links"], "hypotheses": {k: v for k, v in r["hypotheses"].items() if k != "detail"},
       "scenarios": {}}
for sc, s in r["scenarios"].items():
    out["scenarios"][sc] = {"seed": s["seed"], "regimes": {}}
    for rg, v in s["regimes"].items():
        out["scenarios"][sc]["regimes"][rg] = {"windows_used": v["windows_used"], "windows_skipped": v["windows_skipped"], "regime_share_mean": v["regime_share_mean"],
            "edges": [e for e in v["edges"] if e["freq"] >= MIN_FREQ], "true_found": v["true_found"], "true_missed": v["true_missed"], "extra_stable": v["extra_stable"]}
path = os.path.join(ROOT, "site", "data", "graph_data.js")
open(path, "w").write("window.GRAPH = " + json.dumps(out, separators=(",", ":")) + ";\n")
print("wrote", path, os.path.getsize(path), "bytes")
