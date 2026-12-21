"""Independent synthetic regression pilot, not original software integration."""
import numpy as np,pandas as pd
from scipy.optimize import least_squares,brentq
from scipy.stats import f,chi2
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from recovery import model_jac,L,H,SIGN,predict
N=21; SEED=20261211; B=99
X=np.r_[0,np.geomspace(.03,30,20)]
TRUTHS=np.array([[.4,-1.2,1.4,1.],[.25,-.6,.8,1.5],[.65,-2,2.5,.7]])
CUT=N*np.log1p(f.ppf(.95,1,17)/17); LR=chi2.ppf(.95,1)
def stats(raw,t):
 tc=t-t.mean(); sxx=tc@tc;y=raw@tc/sxx;a=raw.mean(axis=1)-y*t.mean();v=np.sum((raw-a[:,None]-y[:,None]*t)**2,axis=1)/(len(t)-2)/sxx
 D=np.sum((v-v.mean())**2); A=2*np.sum(v*v)/len(t);lam=np.clip((1-1/N)*A/D,0,1) if D>0 else 1.
 return y,a,v,lam

def weight(v,lam,name):
 if np.any(v<=0):raise ValueError('nonpositive variance')
 if name=='OLS':return np.ones(N)
 if name=='WLS':return 1/np.sqrt(v)
 if name=='fixed':lam=.5
 return 1/np.sqrt((1-lam)*v+lam*v.mean())

def fit(y,w,starts):
 def fun(z):return w*(predict(X,np.exp(z)*SIGN)-y)
 def jac(z):return w[:,None]*model_jac(X,z)
 rs=[least_squares(fun,np.clip(z,L,H),jac=jac,bounds=(L,H),max_nfev=600) for z in starts]
 r=min(rs,key=lambda r:r.fun@r.fun)
 if not r.success:
  rr=least_squares(fun,r.x,jac=jac,bounds=(L,H),max_nfev=5000)
  if rr.fun@rr.fun<=r.fun@r.fun+1e-9:r=rr
 return r,fun,jac

def profile(r,fun,jac,j,cut,robust=False):
 # Search both sides on a finite log-coordinate grid: connected component only.
 mask=np.arange(4)!=j; base=float(r.fun@r.fun); cache={}; errors=[]
 extra=np.random.default_rng(7771).uniform(L[mask],H[mask],(12,3)) if robust else []
 if not r.success or base<=0:raise ValueError('invalid optimum')
 def g(v):
  if v in cache:return cache[v]
  def full(q):
   z=r.x.copy();z[j]=v;z[mask]=q;return z
  def rf(start):return least_squares(lambda q:fun(full(q)),start,jac=lambda q:jac(full(q))[:,mask],bounds=(L[mask],H[mask]),max_nfev=5000 if robust else 1000,ftol=1e-11 if robust else 1e-8,xtol=1e-11 if robust else 1e-8,gtol=1e-11 if robust else 1e-8)
  best=min([rf(x) for x in [r.x[mask],((L+H)/2)[mask],*extra]],key=lambda x:x.fun@x.fun); ss=float(best.fun@best.fun)
  if not best.success or ss<base-1e-8*max(1,base):raise ValueError('profile optimization/inconsistency')
  val=N*np.log(max(ss/base,1))-cut;cache[v]=val;return val
 ends=[];states=[]
 for edge in [L[j],H[j]]:
  prev=float(r.x[j])
  for v in np.linspace(prev,edge,25 if robust else 13)[1:]:
   vg=g(float(v))
   if vg>=0:
    root=brentq(g,*sorted([prev,float(v)]),xtol=1e-10 if robust else 1e-7);error=abs(g(root))
    if error>2e-5:
     if not robust:return profile(r,fun,jac,j,cut,robust=True)
     raise ValueError('endpoint residual exceeds tolerance')
    errors.append(error);ends.append(root);states.append('ROOT');break
   prev=float(v)
  else:ends.append(float(edge));states.append('BOUNDARY_TRUNCATED')
 lo,hi=sorted(np.exp(ends)*SIGN[j]);return lo,hi,'FINITE' if all(s=='ROOT' for s in states) else 'BOUNDARY_TRUNCATED',max(errors,default=0.),robust

def trial(task):
 s,c,i=task;truth=TRUTHS[s];m=[5,12][c];t=np.linspace(0,1,m);tc=t-t.mean();sxx=tc@tc
 rng=np.random.default_rng(np.random.SeedSequence([SEED,s,c,i]));rel=np.tile([.5,1.,2.],7)
 raw=2+predict(X,truth)[:,None]*t+rng.normal(size=(N,m))*(.08*rel*np.sqrt(sxx))[:,None]
 y,a,v,lam=stats(raw,t); starts=[(L+H)/2,*rng.uniform(L,H,(2,4))];rows=[]
 def record(method,j,lo,hi,status,res=np.nan,fail=0,retried=False):
  valid=np.isfinite(lo) and np.isfinite(hi) and lo<=hi;rows.append(dict(scenario=s+1,m=m,replicate=i,parameter=j,method=method,truth=truth[j],lower=lo,upper=hi,width=hi-lo,valid=valid,covered=bool(valid and lo<=truth[j]<=hi),status=status,endpoint_residual=res,bootstrap_failed=fail,lambda_original=lam,retried=retried))
 for name in ['OLS','WLS','fixed','adaptive']:
  r,fun,jac=fit(y,weight(v,lam,name),starts)
  for method,cut in [(name+'-F',CUT)]+([('OLS-LR',LR)] if name=='OLS' else []):
   for j in range(4):
    try:lo,hi,status,res,retried=profile(r,fun,jac,j,cut);record(method,j,lo,hi,status,res,retried=retried)
    except (ValueError,RuntimeError) as e:record(method,j,np.nan,np.nan,str(e))
  if name=='adaptive':
   mu=predict(X,np.exp(r.x)*SIGN);brng=np.random.default_rng(np.random.SeedSequence([SEED,999,s,c,i]));zs=[];failed=0
   for b in range(B):
    rawb=a[:,None]+mu[:,None]*t+brng.normal(size=(N,m))*np.sqrt(v*sxx)[:,None]
    yb,ab,vb,lb=stats(rawb,t);rb,_,_=fit(yb,weight(vb,lb,'adaptive'),[r.x,(L+H)/2]);
    if rb.success:zs.append(rb.x)
    else:failed+=1
   for method in ['adaptive-percentile','adaptive-basic-log']:
    if len(zs)>=.95*B and r.success:
     lo,hi=np.quantile(zs,[.025,.975],axis=0)
     if method.endswith('basic-log'):lo,hi=2*r.x-hi,2*r.x-lo
     for j in range(4):
      low,high=sorted(np.exp([lo[j],hi[j]])*SIGN[j]);record(method,j,low,high,'BOOTSTRAP',fail=failed)
    else:
     for j in range(4):record(method,j,np.nan,np.nan,'BOOTSTRAP_FAILED',fail=failed)
 return rows
if __name__=='__main__':
 import sys
 reps=int(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True);rows=[]
 with ProcessPoolExecutor(max_workers=5) as pool:
  for k,block in enumerate(pool.map(trial,[(s,c,i) for s in range(3) for c in range(2) for i in range(reps)])):
   rows+=block;print('completed',k+1,flush=True)
 d=pd.DataFrame(rows);d.to_csv(out/'trials.csv',index=False)
 g=d.groupby(['scenario','m','method','parameter']).agg(total=('valid','size'),valid=('valid','sum'),covered=('covered','sum'),median_width=('width','median'),boundary=('status',lambda x:(x=='BOUNDARY_TRUNCATED').sum())).reset_index();g['coverage']=g.covered/g.valid;g.to_csv(out/'summary.csv',index=False)
 print(d.groupby(['m','method']).agg(valid=('valid','sum'),covered=('covered','sum'),total=('valid','size'),boundary=('status',lambda x:(x=='BOUNDARY_TRUNCATED').sum())).to_string());print('max root residual',d.endpoint_residual.max());print('bootstrap failures',d[d.method=='adaptive-percentile'].drop_duplicates(['scenario','m','replicate']).bootstrap_failed.sum())
