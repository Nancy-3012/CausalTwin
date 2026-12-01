"""Fit a first-order thermal (RC energy balance) model of gearbox oil temperature on Farm A and test it on a held-out turbine.

T[t+1] = a*T[t] + (1-a)*Tss(A[t], P[t]),  Tss = b0 + (c0 + c1*P)*A + h1*P + h2*P^2
Linear in the products of parameters, so fitted by least squares on [T, A, A*P, P, P^2, 1].
The measurement is rounded to whole degrees, so one-step error has a floor of about 0.29 degrees (1/sqrt(12)).
"""
import sys, json, numpy as np
sys.path.insert(0, "src")
from cgt.config import COL
from cgt.data import farma

def feats(seg):
    A=seg[COL["ambient"]].values; P=seg[COL["power"]].values.clip(0,None); T=seg[COL["oil"]].values
    return T,A,P

def design(segs):
    X=[];y=[]
    for s in segs:
        T,A,P=feats(s)
        X.append(np.c_[T[:-1],A[:-1],A[:-1]*P[:-1],P[:-1],P[:-1]**2,np.ones(len(T)-1)]); y.append(T[1:])
    return np.vstack(X),np.concatenate(y)

def segments(files):
    out=[]
    for e in files:
        d=farma.normal_operation(farma.load_dataset(e))
        out+=list(farma.contiguous_segments(d,min_len=36))
    return out

def rollout(coef,seg,H):
    T,A,P=feats(seg); a=coef[0]; errs=[]
    for s in range(0,len(T)-H-1,H):
        t=T[s]
        for k in range(H):
            tss=(coef[5]+coef[1]*A[s+k]+coef[2]*A[s+k]*P[s+k]+coef[3]*P[s+k]+coef[4]*P[s+k]**2)/(1-a) if False else None
            t=a*t+(coef[1]*A[s+k]+coef[2]*A[s+k]*P[s+k]+coef[3]*P[s+k]+coef[4]*P[s+k]**2+coef[5])
        errs.append(t-T[s+H])
    return np.array(errs)

train_files=[25,69,10]; test_files=[72,51,13]   # asset 11 and 10 train; asset 21 held out
tr=segments(train_files); te=segments(test_files)
X,y=design(tr); coef,*_=np.linalg.lstsq(X,y,rcond=None)
a=coef[0]; tau_h=-(10/60)/np.log(a)
Xt,yt=design(te)
pred=Xt@coef; pers=Xt[:,0]
rm=lambda r: float(np.sqrt(np.mean(r**2)))
res={"train_files":train_files,"test_files(held-out turbine asset 21)":test_files,
 "n_train":int(len(y)),"n_test":int(len(yt)),
 "a":round(float(a),4),"time_constant_hours":round(float(tau_h),2),
 "coef_T_A_AP_P_P2_1":[round(float(c),4) for c in coef],
 "oneStep_RMSE_model":round(rm(yt-pred),3),"oneStep_RMSE_persistence":round(rm(yt-pers),3),
 "ambient_coupling_at_P=0":round(float(coef[1]/(1-a)),3),"ambient_coupling_at_P=1":round(float((coef[1]+coef[2])/(1-a)),3)}
for H in (6,18,36):
    e=np.concatenate([rollout(coef,s,H) for s in te if len(s)>H+2]); res[f"rollout_{H*10}min_RMSE"]=round(rm(e),3); res[f"rollout_{H*10}min_bias"]=round(float(e.mean()),3)
# residual noise (training), for simulator calibration
r_tr=y-X@coef; res["train_resid_sd"]=round(float(r_tr.std()),3)
print(json.dumps(res,indent=1))
json.dump(res,open("results/farma_thermal_fit.json","w"),indent=1)
