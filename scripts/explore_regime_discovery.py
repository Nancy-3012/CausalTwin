import sys, time; sys.path.insert(0, "src")
import numpy as np, pandas as pd
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.discovery import run_pcmci_plus, edges_from_result
def report(tag, E):
    for k in [("power","oil",1),("ambient","oil",1),("oil","oil",1),("oil","bearing",0),("power","bearing",0),("wind","power",0)]:
        m = E.get(k) or (E.get((k[1],k[0],0)) if k[2]==0 else None)
        print(f"   {tag:<22} {k[0]:>8}->{k[1]:<8} lag{k[2]}: {('mark=%s val=%+.3f p=%.1e'%m) if m else 'not found'}")
for name, seed in [("S5_hot_summer",3),("S7_competing_causes",3)]:
    df = GearboxSim(scenario(name, seed=seed, n_steps=6*24*365)).run()
    hot = (df["ambient"] >= 26) & (df["wind"] >= 8)
    print(f"\n{name}: regime hot&windy covers {hot.mean():.1%} of samples ({int(hot.sum())})")
    for tag, mask in [("all samples", None), ("regime hot&windy", hot.values)]:
        t0=time.time(); res,nodes = run_pcmci_plus(df, use_priors=True, regime_mask=mask)
        E = edges_from_result(res, nodes); report(tag, E); print(f"   ({time.time()-t0:.0f}s)")
