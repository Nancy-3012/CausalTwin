import sys, time; sys.path.insert(0, "src")
import numpy as np, pandas as pd
from cgt.sim.gearbox import GearboxSim, scenario, ground_truth
from cgt.discovery import run_pcmci_plus, edges_from_result, NODES_DEFAULT

truth = {(e["source"], e["target"], e["lag"]) for e in ground_truth()["edges"] if e["source"] in NODES_DEFAULT and e["target"] in NODES_DEFAULT}
print("true observed edges:", sorted(truth))
for name, days, seed in [("S2_hidden_cooler", 90, 1), ("S2_hidden_cooler", 365, 1)]:
    sim = GearboxSim(scenario(name, seed=seed, n_steps=6 * 24 * days)); df = sim.run()
    for pri in (False, True):
        t0 = time.time()
        res, nodes = run_pcmci_plus(df, use_priors=pri)
        E = edges_from_result(res, nodes)
        found = {(s, t, l) for (s, t, l), (m, v, p) in E.items()}
        # count a link as found if the pair and lag match in either direction for contemporaneous links
        def hit(e):
            s, t, l = e
            return e in found or (l == 0 and (t, s, 0) in found)
        tp = [e for e in truth if hit(e)]
        fn = [e for e in truth if not hit(e)]
        fp = [e for e in found if e not in truth and not (e[2] == 0 and (e[1], e[0], 0) in truth)]
        print(f"\n{name} {days}d priors={pri} ({time.time()-t0:.1f}s): found {len(tp)}/{len(truth)} true links, {len(fp)} extra links")
        print("  missed:", sorted(fn)); print("  extra :", sorted(fp))
        k = ("power", "oil", 1); print("  power->oil lag1:", E.get(k, "not found"))
