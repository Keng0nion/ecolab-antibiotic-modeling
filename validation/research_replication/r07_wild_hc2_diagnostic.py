"""Exploratory HC2 wild-bootstrap comparison; not a production interval method.

Fixed diagnostic: R06 seed 20261226, bootstrap seed 20261231, 10 replicates per
scenario/m/regime cell, B=99, m in {12,40}. Runs HC2-adjusted Rademacher and
Mammen residual multipliers on the same 80 datasets.
Run from source root: python validation/research_replication/r07_wild_hc2_diagnostic.py
"""
import sys,time
from pathlib import Path
import numpy as np
from scipy.stats import f as f_dist
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from validation.research_replication.r06_validation import SEED,TRUTHS,simulate
from validation.models.two_stage_regoes import _adaptive_eb_full,fit_two_stage,profile_f_statistics,predict,_fit_full,_restricted_fit,stage_one

BOOT_SEED=20261231

def boot(c,y,w,z,sse,rng,kind):
 n=len(y); mu=predict(c,z); resid=y-mu
 # Weighted nonlinear leverage, HC2 correction for the fitted four-parameter mean.
 from validation.models.two_stage_regoes import model_jac
 J=model_jac(c,z); A=J.T@(w[:,None]*J)
 # diag(W^.5 J (J'WJ)^-1 J' W^.5), equivalent below
 Hdiag=w*np.einsum('ij,jk,ik->i',J,np.linalg.pinv(A),J)
 e=resid/np.sqrt(np.maximum(1-Hdiag,1e-6))
 if kind=='rademacher-hc2': v=rng.choice([-1.,1.],n)
 else:
  r=np.sqrt(2); v=np.where(rng.random(n)<(r+1)/(2*r),(1-r)/2,(1+r)/2)
 yb=mu+e*v
 best=_fit_full(c,yb,w,[z])
 if best is None or best[0]<=1e-25:return None
 sse_b,rp=best; F=np.full(4,np.inf)
 for j in range(4):
  sj,_,ok=_restricted_fit(c,yb,w,j,float(z[j]),rp.x)
  if not ok or not np.isfinite(sj): continue
  F[j]=(n-4)*max(sj/sse_b-1,0)
 return F

rows=[]; t0=time.time(); B=99
for s in range(2):
 for m in (12,40):
  for regime in ('tau','contam'):
   for rep in range(10):
    rr,truth,ztrue,_=simulate(s,m,regime,rep); groups=stage_one(rr); c=np.array([g['concentration'] for g in groups]); y=np.array([g['slope'] for g in groups]); w,*_=_adaptive_eb_full(groups,robust=True); fit=fit_two_stage(c,y,w); F,ok=profile_f_statistics(c,y,w,fit['z'],fit['sse'],ztrue)
    fc=f_dist.ppf(.95,1,len(y)-4); rng0=np.random.SeedSequence([BOOT_SEED,s,m,('tau','contam').index(regime),rep])
    for kind in ('rademacher-hc2','mammen-hc2'):
     rng=np.random.default_rng(rng0.spawn(2)[0]); fs=[boot(c,y,w,fit['z'],fit['sse'],rng,kind) for _ in range(B)]; fs=np.array([x for x in fs if x is not None]); q=np.quantile(fs,.95,axis=0); qm=np.quantile(fs.max(axis=1),.95)
     rows.append((s,m,regime,rep,kind,float((F<=q).mean()),float(F.max()<=qm),float(np.mean(q/fc)),float(qm/fc),float((F<=fc).mean())))
print('elapsed',round(time.time()-t0,1)); print('scenario,m,regime,rep,method,marginal,joint,qmean_ratio,qmax_ratio,std_marginal'); [print(*x,sep=',') for x in rows]
