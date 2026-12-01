"""Constrained version: ambient coupling and load heating must be non-negative (physics prior). Compared with the unconstrained fit."""
import sys, json, numpy as np
from scipy.optimize import lsq_linear
sys.path.insert(0,"src"); sys.path.insert(0,"scripts")
import importlib.util
spec=importlib.util.spec_from_file_location("fit","scripts/fit_thermal_farma.py")
# reuse helpers without re-running the script body
src=open("scripts/fit_thermal_farma.py").read().split("train_files=")[0]
ns={}; exec(src,ns)
design,segments,rollout=ns["design"],ns["segments"],ns["rollout"]
tr=segments([25,69,10]); te=segments([72,51,13])
X,y=design(tr)
# columns: T, A, A*P, P, P^2, 1
lb=[0.90,0.0,0.0,0.0,-np.inf,-np.inf]; ub=[0.999,np.inf,np.inf,np.inf,np.inf,np.inf]
c=lsq_linear(X,y,bounds=(lb,ub)).x
a=c[0]; Xt,yt=design(te); rm=lambda r: float(np.sqrt(np.mean(r**2)))
out={"coef":[round(float(v),4) for v in c],"a":round(float(a),4),"tau_h":round(float(-(10/60)/np.log(a)),2),
 "ambient_coupling_P0":round(float(c[1]/(1-a)),3),"ambient_coupling_P1":round(float((c[1]+c[2])/(1-a)),3),
 "oneStep_RMSE":round(rm(yt-Xt@c),3)}
for H in (6,18,36):
    e=np.concatenate([rollout(c,s,H) for s in te if len(s)>H+2]); out[f"rollout_{H*10}min_RMSE"]=round(rm(e),3); out[f"rollout_{H*10}min_bias"]=round(float(e.mean()),3)
print(json.dumps(out,indent=1)); json.dump(out,open("results/farma_thermal_fit_constrained.json","w"),indent=1)
