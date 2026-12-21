"""Batch checkpoints for the archived independent reference calculations."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import argparse, json, os
import pandas as pd
import numpy as np
from scipy.stats import norm
from formal_coverage import trial
from restart_audit import audit, METHODS

def atomic_csv(rows, target):
    tmp = target.with_suffix('.tmp')
    pd.DataFrame(rows).to_csv(tmp, index=False)
    tmp.replace(target)

def tasks_for(kind, repeats):
    base = [(s,c,i) for i in range(repeats) for s in range(3) for c in range(2)]
    return base if kind == 'formal' else [(*t,m) for t in base for m in METHODS]

def merge(out, kind, repeats):
    tasks = tasks_for(kind, repeats)
    files = [out/f'{kind}_{i:05d}.csv' for i in range(len(tasks))]
    if not all(f.exists() for f in files):
        raise RuntimeError('Incomplete run; resume before summarizing')
    d = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    key = ['scenario','m','replicate','method','parameter']
    if kind == 'formal':
        assert len(d) == 120*repeats and not d.duplicated(key).any()
        assert (d.groupby(['scenario','m']).replicate.nunique() == repeats).all()
        assert (d.finite_sample == d.raw_f).all()
        d.to_csv(out/'formal_trials.csv', index=False)
        d['error'] = d.estimate - d.truth
        rows = []
        for k,g in d.groupby(['scenario','m','method','parameter']):
            v = g[g.valid]; n = len(v); total = len(g)
            c = int(v.finite_sample.sum()); lr = int(v.asymptotic.sum())
            ph = c/n if n else np.nan; z = norm.ppf(.975)
            den = 1+z*z/n if n else np.nan
            center = (ph+z*z/(2*n))/den if n else np.nan
            half = z*np.sqrt(ph*(1-ph)/n+z*z/(4*n*n))/den if n else np.nan
            rows.append(dict(zip(['scenario','m','method','parameter'],k)) | dict(
                total=total, valid=n, covered_f=c, covered_lr=lr,
                coverage_f=ph, coverage_lr=lr/n if n else np.nan,
                conservative_f=c/total, wilson_low=center-half,
                wilson_high=center+half, bias=v.error.mean(),
                rmse=np.sqrt((v.error**2).mean()), boundary=int(g.boundary.sum())))
        pd.DataFrame(rows).to_csv(out/'formal_summary.csv',index=False)
        print('rows',len(d),'valid',int(d.valid.sum()),flush=True)
    else:
        # Preserve failure-only records (no parameter index on those rows).
        d.to_csv(out/'audit.csv',index=False)
        logs = [out/f'cycles_{i:05d}.csv' for i in range(len(tasks))]
        frames = []
        for f in logs:
            if f.exists() and f.stat().st_size > 1:
                frames.append(pd.read_csv(f))
        if frames: pd.concat(frames,ignore_index=True).to_csv(out/'cycles.csv',index=False)
        print('models',len(tasks),'parameter/failure rows',len(d),flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['formal','audit','summarize'])
    p.add_argument('repeats',type=int)
    p.add_argument('--out',required=True)
    p.add_argument('--workers',type=int,default=2)
    p.add_argument('--kind',dest='kind_override',choices=['formal','audit'],default=None,
                   help='data kind to summarize; inferred from config.json when omitted')
    a=p.parse_args(); out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    path=out/'config.json'
    if a.kind=='summarize':
        # summarize must know which data kind lives in --out; read it back instead of
        # assuming formal, otherwise an audit directory trips the config assert below.
        kind=a.kind_override or (json.loads(path.read_text())['kind'] if path.exists() else 'formal')
    else:
        kind=a.kind
    config={'kind':kind,'repeats':a.repeats,'seed':20261219}
    if path.exists(): assert json.loads(path.read_text())==config, 'Output configuration mismatch'
    else: path.write_text(json.dumps(config,indent=2))
    if a.kind=='summarize': merge(out,kind,a.repeats); return
    tasks=tasks_for(kind,a.repeats)
    pending=[]
    for i,t in enumerate(tasks):
        f=out/f'{kind}_{i:05d}.csv'
        if f.exists():
            if kind=='audit' and not (out/f'cycles_{i:05d}.csv').exists():
                raise RuntimeError('Missing audit cycle checkpoint; inspect before resuming')
            continue
        pending.append((i,t))
    print('total',len(tasks),'pending',len(pending),flush=True)
    fn=trial if kind=='formal' else audit
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for (i,t),result in zip(pending,pool.map(fn,[t for _,t in pending],chunksize=1)):
            if kind=='audit':
                rows,logs=result
                atomic_csv(logs,out/f'cycles_{i:05d}.csv')
            else: rows=result
            atomic_csv(rows,out/f'{kind}_{i:05d}.csv')
            print('saved',i,flush=True)
    merge(out,kind,a.repeats)
if __name__=='__main__': main()
