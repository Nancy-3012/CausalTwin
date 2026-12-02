"""Vertical slice: simulate, fit on observed data, assess a few hard moments, verify against the simulator oracle."""
import sys, json, time; sys.path.insert(0, "src")
import numpy as np, pandas as pd
from cgt.sim.gearbox import GearboxSim, scenario
from cgt.greybox import GreyBoxOil
from cgt.engine import assess, LOOKBACK
from cgt.oracle import verify, observe_test
from cgt.config import POLICY
name = sys.argv[1] if len(sys.argv) > 1 else "S7_competing_causes"
n = 6 * 24 * 300
sim = GearboxSim(scenario(name, seed=11, n_steps=n)); df = sim.run(); ntr = int(0.6 * n)
tr = df.iloc[:ntr].reset_index(drop=True)
model = GreyBoxOil(n_boot=4).fit(tr)
H = POLICY.horizon_steps
cand = np.where((df["oil"].to_numpy() >= 54) & (df["ambient"].to_numpy() >= 24))[0]
cand = cand[(cand > ntr + LOOKBACK) & (cand < n - H - 2)][::400][:6]
for gi in cand:
    recent = df.iloc[gi - LOOKBACK:gi + 1][["step", "oil", "power", "ambient"]]
    hist = df.iloc[:ntr]
    t0 = time.time(); r = assess(model, recent, hist, seed=1); dt = time.time() - t0
    line = f"step {gi}: oil {df['oil'].iloc[gi]:.0f} C ({dt:.1f}s) -> {r.decision} {r.derate}  {r.headline}"
    if r.decision == "ACT":
        r.verification = verify(sim, df, gi, r.derate, H, POLICY.oil_limit_c); line += f"  | truth: {r.verification}"
    if r.decision == "TEST":
        extra = observe_test(sim, df, gi, r.derate, 12)
        recent2 = pd.concat([recent, extra], ignore_index=True)
        r2 = assess(model, recent2, hist, seed=1, allow_test=False)
        line += f"\n    after test: {r2.decision} {r2.derate} cap {r2.capacity}  {r2.headline}"
    print(line, "| cap", r.capacity)
