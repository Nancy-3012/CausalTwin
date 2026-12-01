"""Estimate simulator parameters from real Farm A normal-operation data. Writes results/calibration.json.
Everything here is measured from the data; the structural form (regulated cooler) is a modelling choice, see README.
"""
import sys, json, numpy as np, pandas as pd
from scipy.optimize import least_squares
sys.path.insert(0,"src")
from cgt.config import COL
from cgt.data import farma

files=[25,69,10,72,51,13]
D=pd.concat([farma.normal_operation(farma.load_dataset(e)) for e in files]).reset_index(drop=True)
P=D[COL["power"]].clip(0,None).values; A=D[COL["ambient"]].values; T=D[COL["oil"]].values
B=D[COL["hs_bearing"]].values; W=D[COL["wind"]].values
cal={}

# 1. power curve: Pmax*sigmoid((w-w0)/s), cut-in 3 m/s
wb=np.arange(3,20,1.0); mp=[P[(W>=a)&(W<a+1)].mean() for a in wb]
f=lambda x,w: x[0]/(1+np.exp(-(w-x[1])/x[2]))
r=least_squares(lambda x: f(x,wb+0.5)-mp,[0.97,8,1.5]); cal["power_curve"]={"pmax":float(r.x[0]),"w0":float(r.x[1]),"s":float(r.x[2])}

# 2. turbulence-like scatter: choose sigma so that R2(P ~ wind) is about the observed value
def r2_for(sig,rng=np.random.default_rng(0)):
    x=cal["power_curve"]; Wn=W*(1+sig*rng.standard_normal(len(W)))
    Ps=f([x["pmax"],x["w0"],x["s"]],Wn); Ps=np.where(W<3,0,Ps)
    # compare nonparametric R2 against the clean curve of W (same recipe as the real-data R2)
    cur=np.where(W<3,0,f([x["pmax"],x["w0"],x["s"]],W))
    return 1-((Ps-cur)**2).sum()/((Ps-Ps.mean())**2).sum()
real_r2=1-((P-np.where(W<3,0,f([cal["power_curve"]["pmax"],cal["power_curve"]["w0"],cal["power_curve"]["s"]],W)))**2).sum()/((P-P.mean())**2).sum()
sigs=np.linspace(0.02,0.4,20); best=min(sigs,key=lambda s: abs(r2_for(s)-real_r2))
cal["power_scatter_sigma_rel"]=float(best); cal["real_R2_power_vs_wind_curve"]=float(real_r2)

# 3. wind process: lag-1 autocorrelation of log wind on contiguous segments, marginal moments
lw=[];ac=[]
for e in files:
    for s in farma.contiguous_segments(farma.normal_operation(farma.load_dataset(e)),min_len=200):
        w=np.log(np.clip(s[COL["wind"]].values,0.3,None)); ac.append(np.corrcoef(w[:-1],w[1:])[0,1]); lw.append(w)
lw=np.concatenate(lw); cal["wind"]={"log_mean":float(lw.mean()),"log_sd":float(lw.std()),"lag1_autocorr":float(np.mean(ac))}

# 4. ambient: annual and diurnal harmonics + AR(1) residual
t=D[COL["time"]]; doy=t.dt.dayofyear.values; hr=t.dt.hour.values+t.dt.minute.values/60
Xh=np.c_[np.ones(len(A)),np.sin(2*np.pi*doy/365.25),np.cos(2*np.pi*doy/365.25),np.sin(2*np.pi*hr/24),np.cos(2*np.pi*hr/24)]
cf,*_=np.linalg.lstsq(Xh,A,rcond=None); res=A-Xh@cf
cal["ambient"]={"mean":float(cf[0]),"annual_amp":float(np.hypot(cf[1],cf[2])),"annual_phase":float(np.arctan2(cf[2],cf[1])),
   "diurnal_amp":float(np.hypot(cf[3],cf[4])),"diurnal_phase":float(np.arctan2(cf[4],cf[3])),
   "resid_sd":float(res.std()),"resid_lag1":float(np.corrcoef(res[:-1],res[1:])[0,1]),"min":float(A.min()),"max":float(A.max())}

# 4b. wind-ambient correlation and ambient/wind linkage left as measured number for the report
cal["corr_wind_ambient"]=float(np.corrcoef(W,A)[0,1])

# 5. regulated-cooler steady state fitted to the binned mean table of oil T by (power bin, ambient bin)
pb=[-.01,.05,.15,.3,.45,.6,.75,.9,1.01]; ab=[0,12,18,24,30,45]
rows=[]
for i in range(len(pb)-1):
    for j in range(len(ab)-1):
        m=(P>pb[i])&(P<=pb[i+1])&(A>ab[j])&(A<=ab[j+1])
        if m.sum()>=80: rows.append((P[m].mean(),A[m].mean(),T[m].mean(),m.sum(),B[m].mean()))
R=np.array(rows)
def tss(x,p,a,eff=1.0):
    g,c0,c1,S,rho=x; aenv=20+g*(a-20); free=aenv+c0+c1*p
    w=0.7; over=w*np.logaddexp(0,(free-S)/w)          # smooth max(0, free-S)
    return free-over+over/(1+eff*rho)
fit=least_squares(lambda x:(tss(x,R[:,0],R[:,1])-R[:,2])*np.sqrt(R[:,3])/100,[0.4,16,40,53,8],
                  bounds=([0.05,0,0,45,0],[1.0,40,120,58,60]))
g,c0,c1,S,rho=fit.x
rmse=float(np.sqrt(np.average((tss(fit.x,R[:,0],R[:,1])-R[:,2])**2,weights=R[:,3])))
cal["oil_steady_state"]={"ambient_coupling_gamma":float(g),"c0":float(c0),"c1":float(c1),"setpoint_S":float(S),"cooler_gain_rho":float(rho),"table_fit_RMSE_C":rmse,"tau_hours":3.0,
   "note":"tau_hours is the time constant measured in fit_thermal_farma.py (about 2.9 to 3.2 h)"}
# 6. bearing minus oil as function of power
dB=R[:,4]-R[:,2]
fb=least_squares(lambda x:(x[0]+x[1]*(1-np.exp(-R[:,0]/x[2]))-dB)*np.sqrt(R[:,3])/100,[1.4,8,0.3],bounds=([-5,0,0.05],[10,30,2]))
cal["bearing_minus_oil"]={"b0":float(fb.x[0]),"b1":float(fb.x[1]),"scale":float(fb.x[2])}
# 7. one-step noise floors: oil and bearing residual sd around steady state with 1 C rounding
cal["oil_obs_resid_sd_vs_static_table"]=float(np.sqrt(np.average((T-np.interp(0,[0],[0])-np.array([tss(fit.x,p,a) for p,a in zip(P[::50],A[::50])]).repeat(50)[:len(T)])**2)))  if False else None
# observed percentiles to anchor ASSUMED limits
cal["percentiles"]={"oil_p95":float(np.percentile(T,95)),"oil_p97":float(np.percentile(T,97)),"oil_p99":float(np.percentile(T,99)),
                    "bearing_p95":float(np.percentile(B,95)),"bearing_p99":float(np.percentile(B,99))}
cal["n_rows"]=int(len(D))
print(json.dumps(cal,indent=1)); json.dump(cal,open("results/calibration.json","w"),indent=1)
