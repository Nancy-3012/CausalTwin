"""Build the small files the live analysis service needs, from a SIMULATED training run (never real data):
model.json (fitted thermal model), hist.npz (training history, for analog futures and the support check), static_grid.npz (the correlation model,
a gradient-boosting regression of oil on power and ambient, tabulated on a grid so the service does not need scikit-learn).
Command: python scripts/build_service_artifacts.py   (deterministic, seed fixed)"""
import sys, json, os; sys.path.insert(0, "src")
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor as GBR
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
SCEN, SEED, N = "S7_competing_causes", 7001, 6 * 24 * 240
OUT = "src/cgt/service_data"; os.makedirs(OUT, exist_ok=True)
sim = GearboxSim(scenario(SCEN, seed=SEED, n_steps=N)); df = sim.run()
tr = df[["step", "oil", "power", "ambient"]].reset_index(drop=True)
m = GreyBoxOil(n_boot=4).fit(tr)                     # the shipped engine: one-step fit (results/evaluation_v2.md)
json.dump({"members": m.members, "rated": m.rated, "resid_sd": m.resid_sd, "obs_sd": m.obs_sd, "proc_sd": m.proc_sd, "cap_global": m.cap_global,
           "cap_members": [float(c) for c in m.cap_members], "knot_steps": m.knot_steps, "source": f"{SCEN} seed {SEED}, {N} steps, SIMULATED"},
          open(f"{OUT}/model.json", "w"), default=float, indent=1)
np.savez_compressed(f"{OUT}/hist.npz", step=tr["step"].to_numpy(np.int64), oil=tr["oil"].to_numpy(np.float32), power=tr["power"].to_numpy(np.float32), ambient=tr["ambient"].to_numpy(np.float32))
g = GBR(max_iter=150, learning_rate=0.08, random_state=0).fit(tr[["power", "ambient"]].to_numpy(), tr["oil"].to_numpy())
pg = np.linspace(0, 1.05 * m.rated, 106); ag = np.linspace(0, 45, 91)
Z = g.predict(np.stack(np.meshgrid(pg, ag, indexing="ij"), -1).reshape(-1, 2)).reshape(len(pg), len(ag))
np.savez_compressed(f"{OUT}/static_grid.npz", power=pg, ambient=ag, oil=Z.astype(np.float32))
print("rated", m.rated, "members", len(m.members), "oil range", tr["oil"].min(), tr["oil"].max(), "ambient range", tr["ambient"].min(), tr["ambient"].max())
for f in os.listdir(OUT): print(f, os.path.getsize(f"{OUT}/{f}"))
