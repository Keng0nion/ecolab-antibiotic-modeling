"""Bounded grid consistency audit; independent reference implementation."""
import numpy as np, pandas as pd
from scipy.optimize import least_squares
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from formal_coverage import N,SEED,X,L,H,SIGN,predict,model_jac,F_LR
TRUTHS=np.array([[.4,-1.2,1.4,1.],[.25,-.6,.8,1.5],[.65,-2,2.5,.7]])
METHODS=['OLS','WLS_known','WLS_estimated','shrink50','adaptive']
GRID=9; MAX_RESTART=3; TOL=1e-8

def audit(task):
 s,c,i,name=task; truth=TRUTHS[s]; ztrue=np.log(abs(truth)); m=[5,12][c]; t=np.linspace(0,1,m);tc=t-t.mean();sxx=tc@tc
 rng=np.random.default_rng(np.random.SeedSequence([SEED,s,c,i]));rel=np.tile([.5,1.,2.],7)
 raw=2+predict(X,truth)[:,None]*t+rng.normal(size=(N,m))*(.08*rel*np.sqrt(sxx))[:,None]
 y=raw@tc/sxx;v=np.sum((raw-raw.mean(axis=1)[:,None]-y[:,None]*tc)**2,axis=1)/(m-2)/sxx
 lam=np.clip((1-1/N)*2*np.sum(v*v)/m/max(np.sum((v-v.mean())**2),1e-30),0,1)
 w=dict(OLS=np.ones(N),WLS_known=1/rel,WLS_estimated=1/np.sqrt(v),shrink50=1/np.sqrt(.5*v+.5*v.mean()),adaptive=1/np.sqrt((1-lam)*v+lam*v.mean()))[name]
 starts=[(L+H)/2,*rng.uniform(L,H,(2,4))];mid=starts[0]
 def fun(z):return w*(predict(X,np.exp(z)*SIGN)-y)
 def jac(z):return w[:,None]*model_jac(X,z)
 def ss(r):return float(r.fun@r.fun)
 def fit(z):return least_squares(fun,np.clip(z,L,H),jac=jac,bounds=(L,H),max_nfev=1500,ftol=1e-10,xtol=1e-10,gtol=1e-10)
 def choose(rs):
  valid=[r for r in rs if r.success and np.isfinite(ss(r))];return min(valid,key=ss) if valid else None
 r=choose(list(map(fit,starts))); logs=[]; rows=[]
 if r is None:return [dict(scenario=s+1,m=m,replicate=i,method=name,status='UNCONSTRAINED_FAILED')],[]
 initial=ss(r); restart=0; final=[]; failures=0
 for cycle in range(MAX_RESTART+1):
  base=ss(r); seeds=[]; final=[]; failures=0
  for j in range(4):
   mask=np.arange(4)!=j; prev=r.x.copy(); scans=[]
   for q in np.unique(np.r_[np.linspace(L[j],H[j],GRID),r.x[j],ztrue[j]]):
    def full(a):
     z=r.x.copy();z[j]=q;z[mask]=a;return z
    def rf(z):return least_squares(lambda a:fun(full(a)),np.clip(z[mask],L[mask],H[mask]),jac=lambda a:jac(full(a))[:,mask],bounds=(L[mask],H[mask]),max_nfev=1500,ftol=1e-10,xtol=1e-10,gtol=1e-10)
    rr=choose([rf(r.x),rf(mid),rf(prev)])
    if rr is None:failures+=1;scans.append((q,np.nan));continue
    val=ss(rr);prev=full(rr.x);scans.append((q,val))
    if val<base-TOL*max(1,base):seeds.append((val,prev.copy()))
   final.append(scans)
  logs.append(dict(scenario=s+1,m=m,replicate=i,method=name,cycle=cycle,base=base,violations=len(seeds),failed_grid_points=failures,min_constrained=min((v for g in final for q,v in g if np.isfinite(v)),default=np.nan)))
  if not seeds:break
  if cycle==MAX_RESTART:break
  new=choose([r,*[fit(z) for _,z in sorted(seeds,key=lambda x:x[0])[:4]]])
  if new is None or ss(new)>=base-TOL*max(1,base):break
  r=new;restart+=1
 status='GRID_CONSISTENT' if not seeds and failures==0 else 'NOT_ASSESSED'
 for j,g in enumerate(final):
  vals=np.array([v for q,v in g]);q=np.array([q for q,v in g]);lr=N*np.log(np.maximum(vals/ss(r),1));idx=np.argmin(abs(q-ztrue[j]));inside=np.isfinite(lr)&(lr<=F_LR); components=int(np.sum(inside & ~np.r_[False,inside[:-1]]));rows.append(dict(scenario=s+1,m=m,replicate=i,method=name,parameter=j,status=status,initial_sse=initial,final_sse=ss(r),restarts=restart,estimate=(np.exp(r.x)*SIGN)[j],truth=truth[j],lr_truth=lr[idx],covered=bool(status=='GRID_CONSISTENT' and inside[idx]),grid_components=components,grid_points=len(g),boundary=bool(np.any(np.minimum(r.x-L,H-r.x)<1e-5)),failed_grid_points=failures))
 return rows,logs
if __name__=='__main__':
 import sys
 reps=int(sys.argv[1]) if len(sys.argv)>1 else 1
 tasks=[(s,c,i,n) for i in range(reps) for s in range(3) for c in range(2) for n in METHODS];out=Path(__file__).parent
 with ProcessPoolExecutor(max_workers=4) as pool:
  rows=[];logs=[]
  for k,(r,l) in enumerate(pool.map(audit,tasks)):
   rows.extend(r);logs.extend(l);pd.DataFrame(rows).to_csv(out/'audit.csv',index=False);pd.DataFrame(logs).to_csv(out/'cycles.csv',index=False);print(k+1,len(tasks),flush=True)
