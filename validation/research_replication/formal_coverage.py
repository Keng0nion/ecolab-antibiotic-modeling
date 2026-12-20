"""Independent synthetic regression coverage test; not validation of UI or original CFU data."""
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import chi2, f
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from recovery import model_jac, L, H, SIGN, predict
N=21; P=4; DF=N-P; SEED=20261219
TRUTH=np.array([.4,-1.2,1.4,1.]); Z=np.log(abs(TRUTH))
X=np.r_[0,np.geomspace(.03,30,20)]
LR=chi2.ppf(.95,1); FC=f.ppf(.95,1,DF)
F_LR=N*np.log1p(FC/DF)
def trial(task):
    scenario,condition,i=task
    TRUTH=np.array([[.4,-1.2,1.4,1.],[.25,-.6,.8,1.5],[.65,-2,2.5,.7]])[scenario]; Z=np.log(abs(TRUTH))
    m=[5,12][condition]; t=np.linspace(0,1,m); tc=t-t.mean(); sxx=tc@tc
    rng=np.random.default_rng(np.random.SeedSequence([SEED,scenario,condition,i]))
    rel=np.tile([.5,1.,2.],7)
    raw=2+predict(X,TRUTH)[:,None]*t+rng.normal(size=(N,m))*(.08*rel*np.sqrt(sxx))[:,None]
    y=raw@tc/sxx
    resid=raw-raw.mean(axis=1)[:,None]-y[:,None]*tc
    v=(resid**2).sum(axis=1)/(m-2)/sxx
    starts=[(L+H)/2,*rng.uniform(L,H,(2,4))]
    # Estimate shrinkage intensity from variance-estimation noise.
    df1=m-2
    noise_hat=2*np.sum(v*v)/(df1+2)
    dispersion=np.sum((v-v.mean())**2)
    lam=float(np.clip((1-1/N)*noise_hat/max(dispersion,1e-30),0,1))
    rows=[]
    for name,w in [('OLS',np.ones(N)),('WLS_known',1/rel),('WLS_estimated',1/np.sqrt(v)),('shrink50',1/np.sqrt(.5*v+.5*v.mean())),('adaptive',1/np.sqrt((1-lam)*v+lam*v.mean()))]:
        def fun(z):return w*(predict(X,np.exp(z)*SIGN)-y)
        def jac(z):return w[:,None]*model_jac(X,z)
        def fit(start):return least_squares(fun,np.clip(start,L,H),jac=jac,bounds=(L,H),max_nfev=1500)
        def ss(r):return float(r.fun@r.fun)
        best=min(map(fit,starts),key=ss)
        restricted=[]
        for j in range(4):
            mask=np.arange(4)!=j
            def full(x):
                z=Z.copy();z[mask]=x;return z
            def rf(start):return least_squares(lambda x:fun(full(x)),np.clip(start[mask],L[mask],H[mask]),jac=lambda x:jac(full(x))[:,mask],bounds=(L[mask],H[mask]),max_nfev=1500)
            r=min([rf(best.x),rf(starts[0])],key=ss);restricted.append((r,full(r.x)))
        if any(ss(r)<ss(best)-1e-9 for r,z in restricted):best=min([best,*[fit(z) for r,z in restricted]],key=ss)
        for j,(r,z) in enumerate(restricted):
            u,v=ss(best),ss(r); valid=best.success and r.success and u>0 and v>=u-1e-9
            lr=N*np.log(max(v/u,1)); fs=DF*max(v/u-1,0)
            assert abs(lr-N*np.log1p(fs/DF))<1e-10
            rows.append(dict(shrinkage=lam,scenario=scenario+1,truth=TRUTH[j],m=m,condition=condition,replicate=i,method=name,parameter=j,estimate=(np.exp(best.x)*SIGN)[j],valid=valid,lr=lr,f=fs,asymptotic=lr<=LR,finite_sample=lr<=F_LR,raw_f=fs<=FC,boundary=bool(np.any(np.minimum(best.x-L,H-best.x)<1e-5))))
    return rows
if __name__=='__main__':
    import sys
    repeats=int(sys.argv[1]) if len(sys.argv)>1 else 300
    out=Path(__file__).parent
    with ProcessPoolExecutor(max_workers=4) as pool:
        # Interleave conditions and checkpoint each complete independent data set.
        rows=[]
        for k, block in enumerate(pool.map(trial,[(s,c,i) for i in range(repeats) for s in range(3) for c in range(2)],chunksize=3)):
            rows.extend(block)
            pd.DataFrame(block).to_csv(out/'checkpoint.csv',mode='a',header=(k==0),index=False)
            if (k+1)%60==0: print('completed',k+1,flush=True)
    d=pd.DataFrame(rows);d.to_csv(out/'trials.csv',index=False)
    assert (d.finite_sample==d.raw_f).all()
    d['sq_error']=(d.estimate-d.truth)**2; g=d.groupby(['scenario','m','method','parameter']).agg(total=('valid','size'),valid=('valid','sum'),covered=('finite_sample',lambda x: int((x & d.loc[x.index,'valid']).sum())),rmse=('sq_error',lambda x:np.sqrt(x.mean())),boundary=('boundary','sum')).reset_index();g['coverage']=g.covered/g.valid;g.to_csv(out/'summary.csv',index=False);print(g.groupby(['m','method']).coverage.mean());print('valid',d.valid.sum(),'total',len(d),'critical',FC,F_LR)
