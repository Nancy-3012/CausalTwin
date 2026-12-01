"""Fit the regulated-cooler thermal model by simulating it forward under the REAL power and ambient sequences of Farm A
and matching the real oil trajectory (open loop, 6 h windows started from the observed oil temperature).
Updates results/calibration.json: oil_steady_state (gamma, c0, c1, S, cooler_capacity) and tau_up_hours / tau_down_hours (heating, cooling)."""
import sys, json, numpy as np
from scipy.optimize import least_squares
sys.path.insert(0,"src")
from cgt.config import COL
from cgt.data import farma
H=36; DT=10/60
def windows(files, stride=12):
    Ps=[];As=[];Ts=[]
    for e in files:
        for s in farma.contiguous_segments(farma.normal_operation(farma.load_dataset(e)),min_len=H+1):
            P=s[COL["power"]].clip(0,None).values; A=s[COL["ambient"]].values; T=s[COL["oil"]].values
            for i in range(0,len(P)-H,stride):
                Ps.append(P[i:i+H]);As.append(A[i:i+H]);Ts.append(T[i:i+H+1])
    return np.array(Ps),np.array(As),np.array(Ts)
def tss(g,c0,c1,S,kap,p,a,eff=1.0):
    """Capacity-limited cooler: it removes the excess above the setpoint S, but no more than kap*eff."""
    aenv=20+g*(a-20); free=aenv+c0+c1*p; w=0.7; over=w*np.logaddexp(0,(free-S)/w)
    removed=-w*np.logaddexp(-over/w,-(kap*eff)/w)       # smooth minimum of (over, kap*eff)
    return free-removed
def rollout(x,P,A,T0):
    g,c0,c1,S,kap,tu,td=x; T=T0.copy(); out=[]
    for k in range(P.shape[1]):
        ts=tss(g,c0,c1,S,kap,P[:,k],A[:,k]); tau=np.where(ts>T,tu,td); T=T+DT/tau*(ts-T); out.append(T.copy())
    return np.stack(out,1)
train=[25,69,10]; test=[72,51,13]            # held-out turbine: asset 21
Pt,At,Tt=windows(train); Pv,Av,Tv=windows(test)
rng=np.random.default_rng(0); sel=rng.choice(len(Pt),min(6000,len(Pt)),replace=False)
f=lambda x: (rollout(x,Pt[sel],At[sel],Tt[sel,0])-Tt[sel,1:]).ravel()
x0=[0.4,21,60,53,45,1.0,4.0]
r=least_squares(f,x0,bounds=([0.05,0,0,45,5,0.3,0.3],[1.0,40,150,58,150,12,12]))
rm=lambda e: float(np.sqrt(np.mean(e**2)))
test_err=(rollout(r.x,Pv,Av,Tv[:,0])-Tv[:,1:]); base_err=(Tv[:,[0]]-Tv[:,1:])
res={"params(gamma,c0,c1,S,cooler_capacity,tau_up_h,tau_down_h)":[round(float(v),3) for v in r.x],
     "train_RMSE_6h_open_loop":round(rm(f(r.x)),3),"heldout_turbine_RMSE_6h":round(rm(test_err),3),
     "heldout_persistence_RMSE_6h":round(rm(base_err),3),
     "heldout_RMSE_by_horizon_min":{str((k+1)*10):round(rm(test_err[:,k]),2) for k in (5,17,35)}}
print(json.dumps(res,indent=1))
cal=json.load(open("results/calibration.json")); g,c0,c1,S,kap,tu,td=[float(v) for v in r.x]
cal["oil_steady_state"].update({"ambient_coupling_gamma":g,"c0":c0,"c1":c1,"setpoint_S":S,"cooler_capacity":kap,"cooler_gain_rho":None,"tau_up_hours":tu,"tau_down_hours":td,"tau_hours":tu,
  "note":"fitted by open-loop simulation under real Farm A inputs (calibrate_dynamics_farma.py); healthy cooler assumed"})
cal["wind"]["max_observed"]=26.6
json.dump(cal,open("results/calibration.json","w"),indent=1); json.dump(res,open("results/farma_dynamics_fit.json","w"),indent=1)
