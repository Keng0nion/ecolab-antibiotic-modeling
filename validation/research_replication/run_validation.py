import numpy as np
import csv, json, pathlib
from scipy.optimize import least_squares
from scipy.special import expit
from collections import defaultdict
P=pathlib.Path(__file__).resolve().parent

def predict(c,p):
    a,b,k,m=p
    # stable evaluation of Regoes curve, including zero concentration
    with np.errstate(divide='ignore'):
        q=expit(k*(np.log(c)-np.log(m))-np.log(-b/a))
    return a-(a-b)*q

def fit(c,y,lo,hi,seed=2001):
    rng=np.random.default_rng(seed)
    l=np.log([lo[0],-hi[1],lo[2],lo[3]])
    h=np.log([hi[0],-lo[1],hi[2],hi[3]])
    def unpack(z): return np.exp(z)*[1,-1,1,1]
    def residual(z): return predict(c,unpack(z))-y
    fits=[least_squares(residual,z,bounds=(l,h),ftol=1e-12,xtol=1e-12,gtol=1e-12,max_nfev=3000) for z in [(l+h)/2,*rng.uniform(l,h,(15,4))]]
    r=min(fits,key=lambda v:np.dot(v.fun,v.fun)); s=np.linalg.svd(r.jac,compute_uv=False)
    return dict(parameters=unpack(r.x).tolist(),sse=float(r.fun@r.fun),success=bool(r.success),starts=len(fits),successful_starts=sum(bool(v.success) for v in fits),rank=int(np.linalg.matrix_rank(r.jac)),condition=float(s[0]/s[-1]) if s[-1]>0 else None,boundary=bool(np.any(np.minimum(r.x-l,h-r.x)<1e-5)))

def main():
    groups=defaultdict(list)
    with (P/'inputs.csv').open() as f:
        for r in csv.DictReader(f): groups[r['group']].append(r)
    out=[]
    for group,rows in groups.items():
        selected=[r for r in rows if not(group=='F:WT' and np.isclose(float(r['concentration']),.15625,rtol=1e-8,atol=0))]
        c=np.array([float(r['concentration']) for r in selected]); y=np.array([float(r['rate']) for r in selected]); r=rows[0]
        lo=np.array([float(r[f'lo{i}']) for i in range(4)]); hi=np.array([float(r[f'hi{i}']) for i in range(4)])
        out.append(dict(group=group,n=len(selected),excluded=len(rows)-len(selected),**fit(c,y,lo,hi)))
    (P/'results.json').write_text(json.dumps(out,indent=2,allow_nan=False)); print(len(out),'groups;',sum(r['success'] for r in out),'successful')
if __name__=='__main__': main()
