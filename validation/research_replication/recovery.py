"""Synthetic dimensionless regression benchmark, not raw experimental data."""
import csv,json,pathlib,platform
import numpy as np
import scipy
from scipy.optimize import least_squares
from scipy.special import expit
from validation.research_replication.run_validation import predict
P=pathlib.Path(__file__).parent
TRUE=np.array([.4,-1.2,1.4,1.]); LO=np.array([.001,-20,.1,.001]); HI=np.array([5,-.001,8,100.]); SIGN=np.array([1,-1,1,1]); L=np.log([LO[0],-HI[1],LO[2],LO[3]]); H=np.log([HI[0],-LO[1],HI[2],HI[3]])
N=300; SEED=20261202

def model_jac(c,z):
 a,b,k,m=np.exp(z)*SIGN
 with np.errstate(divide='ignore'):
  x=np.log(c/m); q=expit(k*x-np.log(-b/a))
 v=q*(1-q); vx=np.zeros_like(x); np.multiply(v,x,out=vx,where=np.isfinite(x))
 return np.column_stack([a*(1-q)-(a-b)*v,b*q+(a-b)*v,-(a-b)*k*vx,(a-b)*k*v])

def estimate(c,y,rng):
 def fun(z): return predict(c,np.exp(z)*SIGN)-y
 fits=[least_squares(fun,z,jac=lambda z:model_jac(c,z),bounds=(L,H),max_nfev=600,ftol=1e-9,xtol=1e-9,gtol=1e-9) for z in [(L+H)/2,*rng.uniform(L,H,(3,4))]]
 r=min(fits,key=lambda r:r.fun@r.fun); s=np.linalg.svd(r.jac,compute_uv=False)
 return np.exp(r.x)*SIGN,bool(r.success),bool(np.any(np.minimum(r.x-L,H-r.x)<1e-5)),int(np.linalg.matrix_rank(r.jac)),float(s[0]/s[-1]) if s[-1]>0 else float('inf'),float(r.fun@r.fun)

def main():
 rng=np.random.default_rng(SEED); rows=[]; summary=[]
 designs={'broad':np.r_[0,np.geomspace(.03,30,11)],'narrow':np.r_[0,np.geomspace(.3,3,11)]}
 for name,c in designs.items():
  for noise in [.03,.15]:
   subset=[]
   for i in range(N):
    y=predict(c,TRUE)+rng.normal(0,noise,len(c)); p,ok,edge,rank,cond,sse=estimate(c,y,rng)
    row=dict(design=name,noise=noise,replicate=i,success=ok,boundary=edge,rank=rank,condition=cond,sse=sse,**dict(zip(['a','b','k','m'],p)))
    rows.append(row); subset.append(row)
   good=[r for r in subset if r['success']]; vals=np.array([[r[k] for k in ['a','b','k','m']] for r in good]); rel=np.abs((vals-TRUE)/TRUE)
   for j,k in enumerate(['a','b','k','m']):
    summary.append(dict(design=name,noise=noise,parameter=k,truth=TRUE[j],n=N,success=len(good),boundary=sum(r['boundary'] for r in subset),median_condition=float(np.median([r['condition'] for r in good])),bias=float(np.mean(vals[:,j]-TRUE[j])),rmse=float(np.sqrt(np.mean((vals[:,j]-TRUE[j])**2))),median_abs_relative_error=float(np.median(rel[:,j])),within_20pct=float(np.mean(rel[:,j]<=.2))))
   print(name,noise,len(good),sum(r['boundary'] for r in subset),flush=True)
 for filename,data in [('recovery_trials.csv',rows),('recovery_summary.csv',summary)]:
  with (P/filename).open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
 (P/'recovery_config.json').write_text(json.dumps(dict(seed=SEED,repetitions=N,truth=TRUE.tolist(),lower=LO.tolist(),upper=HI.tolist(),numpy=np.__version__,scipy=scipy.__version__,python=platform.python_version(),starts=4,noise=[.03,.15],designs={k:v.tolist() for k,v in designs.items()}),indent=2))
if __name__=='__main__': main()
