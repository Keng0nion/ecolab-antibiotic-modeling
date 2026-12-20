"""R03.5 validation of the R04 engine: 6 truths x 6 sample sizes x 4 noise regimes x 150 replicates = 21 600 data sets.

Adds a calibration/validation split inside every cell (first half calibration, second half
validation). A per-(regime, m, method) 95th percentile of the F statistic at truth is estimated
on the calibration half (truths pooled) and applied out-of-sample to the validation half, so
``coverage_cal`` is an honest out-of-sample coverage of the calibrated threshold.

Extends the delivered formal coverage design (3 truths x 2 sample sizes x 300 replicates,
1800 data sets, 5 methods) to a larger factorial design:

* truths        : 6 dose-response parameter vectors (the R03.3 set)
* sample sizes  : m in {5, 8, 12, 20, 30, 40} time points per independent trajectory
* noise regimes : "design", "hetero" (sd 0.35), "hetero+" (sd 0.70), "hetero++" (sd 1.00)
* replicates    : 150 per cell (144 cells -> 21 600 data sets); 75 calibration + 75 validation
* methods       : OLS, WLS_known (oracle), WLS_estimated, shrink50, adaptive,
                  adaptive-eb (R04: limma-style empirical Bayes, Smyth 2004) and
                  adaptive-eb-v1 (R03.1 moment-lambda formula, kept for comparison)
* thresholds    : finite-sample F(1,17) 95% (coverage_f), calibrated q95 (coverage_cal95) and
                  calibrated q99 (coverage_cal99, the high-coverage mode) evaluated out of sample
* comparison    : the production weights() for adaptive-eb (R04) versus the R03.1 formula

Weights for OLS / fixed / adaptive / adaptive-eb are taken from the production module
``validation.models.two_stage_regoes.weights`` so the simulation cannot drift from the
shipped implementation. The F reference uses the same finite-sample threshold as the
delivered study: LR = N log(1 + F/df) with F ~ F(1, N-4).

Each cell is checkpointed to ``expanded5_cells/expanded5_s{S}_m{M}_g{G}.csv`` so the study
can be resumed. Merged outputs: expanded5_trials.csv, expanded5_summary.csv,
expanded5_summary.json.

Usage:
    python validation/research_replication/expanded_coverage_v5.py [--replicates 150]
        [--out DIR] [--only-truth S] [--merge-only] [--workers 6]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_HERE = Path(__file__).resolve().parent
for _p in (str(_ROOT), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import chi2, f

from recovery import model_jac, L, H, SIGN, predict

from validation.models.two_stage_regoes import weights as production_weights, _adaptive_eb

N = 21
P = 4
DF = N - P
SEED = 20261225
TRUTHS = np.array([
    [.4, -1.2, 1.4, 1.],
    [.25, -.6, .8, 1.5],
    [.65, -2, 2.5, .7],
    [.55, -1.6, 1.2, .85],
    [.35, -1.8, 2.0, .75],
    [.60, -1.4, 1.0, 1.2],
])
M_LIST = (5, 8, 12, 20, 30, 40)
REGIMES = ("design", "hetero", "hetero+", "hetero++")
REGIME_SD = {"design": 0.0, "hetero": 0.35, "hetero+": 0.70, "hetero++": 1.00}
METHODS = ("OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive", "adaptive-eb", "adaptive-eb-v1")
PROD_NAME = {"OLS": "OLS", "shrink50": "fixed", "adaptive": "adaptive", "adaptive-eb": "adaptive-eb"}
LR = chi2.ppf(.95, 1)
FC = f.ppf(.95, 1, DF)
F_LR = N * np.log1p(FC / DF)
X = np.r_[0, np.geomspace(.03, 30, 20)]


def weights_for(v, m, sxx, name):
    v = np.asarray(v, float)
    n = len(v)
    if name == "OLS":
        return np.ones(n), 0.0
    if name == "WLS_known":
        return 1 / np.tile([.5, 1., 2.], int(np.ceil(n / 3)))[:n], 0.0
    if name == "WLS_estimated":
        return 1 / np.sqrt(v), 0.0
    if name == "shrink50":
        return 1 / np.sqrt(.5 * v + .5 * v.mean()), 0.5
    groups = [{"variance": float(v[i]), "df": m - 2, "sxx": float(sxx)} for i in range(n)]
    if name == "adaptive":
        w, lam = production_weights(groups, "adaptive")
        return w, float(lam)
    if name == "adaptive-eb":
        w, lam = production_weights(groups, "adaptive-eb")
        return w, float(lam)
    if name == "adaptive-eb-v1":
        # R03.1 formula kept only for the comparison (moment lambda, df-spread shrinkage)
        df = np.full(n, float(m - 2)); sxxa = np.full(n, float(sxx))
        s2 = v * sxxa; total_df = float(np.sum(df))
        s2_pool = float(np.sum(df * s2) / total_df)
        prior = s2_pool / sxxa; r = v / prior
        noise = float(np.sum(2. / df)); disp = float(np.sum((r - 1.) ** 2))
        lam = float(np.clip(noise / disp, 0., 1.)) if disp > 0 else 1.
        if lam >= 1.:
            lam_i = np.ones(n)
        else:
            nu0 = float(np.mean(df)) * lam / max(1. - lam, 1e-12)
            lam_i = nu0 / (df + nu0)
        return 1 / np.sqrt((1 - lam_i) * v + lam_i * prior), lam
    raise ValueError(name)


def trial(task):
    scenario, m, regime, i, replicates = task
    truth = TRUTHS[scenario]
    t = np.linspace(0, 1, m)
    tc = t - t.mean()
    sxx = tc @ tc
    rng = np.random.default_rng(np.random.SeedSequence([SEED, scenario, m, REGIMES.index(regime), i]))
    rel = np.tile([.5, 1., 2.], 7)
    sd = REGIME_SD[regime]
    scale = np.ones(N) if sd == 0.0 else np.exp(rng.normal(0, sd, N))
    raw = 2 + predict(X, truth)[:, None] * t + rng.normal(size=(N, m)) * (.08 * rel * scale * np.sqrt(sxx))[:, None]
    y = raw @ tc / sxx
    resid = raw - raw.mean(axis=1)[:, None] - y[:, None] * tc
    v = (resid ** 2).sum(axis=1) / (m - 2) / sxx
    starts = [(L + H) / 2, *rng.uniform(L, H, (2, 4))]
    rows = []
    for name in METHODS:
        w, lam = weights_for(v, m, sxx, name)
        if name == "adaptive-eb":
            gs = [{"variance": float(v[k]), "df": m - 2, "sxx": float(sxx)} for k in range(len(v))]
            _, _, d0, _ = _adaptive_eb(gs)
            prior_df = np.inf if d0 is None else float(d0)
        else:
            prior_df = np.nan

        def fun(z):
            return w * (predict(X, np.exp(z) * SIGN) - y)

        def jac(z):
            return w[:, None] * model_jac(X, z)

        def fit(start):
            return least_squares(fun, np.clip(start, L, H), jac=jac, bounds=(L, H), max_nfev=1500, ftol=1e-10, xtol=1e-10, gtol=1e-10)

        def ss(r):
            return float(r.fun @ r.fun)

        best = min(map(fit, starts), key=ss)
        z_true = np.log(abs(truth))
        restricted = []
        for j in range(P):
            mask = np.arange(P) != j

            def full(x):
                z = z_true.copy()
                z[mask] = x
                return z

            def rf(start):
                return least_squares(lambda x: fun(full(x)), np.clip(start[mask], L[mask], H[mask]),
                                     jac=lambda x: jac(full(x))[:, mask], bounds=(L[mask], H[mask]), max_nfev=1500,
                                     ftol=1e-10, xtol=1e-10, gtol=1e-10)

            restricted.append(min([rf(best.x), rf(starts[0])], key=ss))
        for j, r in enumerate(restricted):
            u, vv = ss(best), ss(r)
            valid = bool(best.success and r.success and u > 0 and vv >= u - 1e-9)
            fs = DF * max(vv / u - 1, 0)
            lr = N * np.log(max(vv / u, 1))
            rows.append(dict(scenario=scenario + 1, truth=float(truth[j]), m=m, regime=regime, replicate=i,
                             method=name, parameter=j, estimate=float((np.exp(best.x) * SIGN)[j]),
                             valid=valid, lr=float(lr), f=float(fs), asymptotic=bool(lr <= LR),
                             finite_sample=bool(fs <= FC), boundary=bool(np.any(np.minimum(best.x - L, H - best.x) < 1e-5)),
                             shrinkage=lam, prior_df=prior_df))
    return rows


def cell_path(out: Path, s: int, m: int, g: str) -> Path:
    return out / "expanded5_cells" / f"expanded5_s{s}_m{m}_g{g}.csv"


def flush_cells(out: Path, buffers: dict):
    for (s, m, g), rows in list(buffers.items()):
        path = cell_path(out, s, m, g)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        pd.DataFrame(rows).to_csv(tmp, index=False)
        tmp.replace(path)
        print(f"cell s{s} m{m} {g}: {len(rows)} rows saved", flush=True)


def run_pending(out: Path, truths, replicates: int, workers: int):
    tasks = []
    for s in truths:
        for m in M_LIST:
            for g in REGIMES:
                if cell_path(out, s, m, g).exists():
                    continue
                tasks.extend((s, m, g, i, replicates) for i in range(replicates))
    if not tasks:
        print("no pending tasks", flush=True)
        return
    t0 = time.time()
    buffers = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for k, ((s, m, g, i, _), rows) in enumerate(zip(tasks, pool.map(trial, tasks, chunksize=2)), 1):
            buffers.setdefault((s, m, g), []).extend(rows)
            if k % 300 == 0:
                flush_cells(out, buffers)
                print(f"progress {k}/{len(tasks)} tasks in {time.time() - t0:.0f}s", flush=True)
    flush_cells(out, buffers)
    print(f"compute done: {len(tasks)} tasks in {time.time() - t0:.0f}s", flush=True)


def merge(out: Path, replicates: int):
    frames = []
    for s in range(len(TRUTHS)):
        for m in M_LIST:
            for g in REGIMES:
                p = cell_path(out, s, m, g)
                if not p.exists():
                    raise SystemExit(f"missing cell {p}; run the remaining cells first")
                frames.append(pd.read_csv(p))
    d = pd.concat(frames, ignore_index=True)
    half = replicates // 2
    d["calibration"] = d["replicate"] < half
    q95, q99 = {}, {}
    for (regime, m, method), grp in d[d.calibration & d.valid].groupby(["regime", "m", "method"]):
        fvals = grp.f.values
        q95[(regime, m, method)] = float(np.quantile(fvals, 0.95))
        q99[(regime, m, method)] = float(np.quantile(fvals, 0.99))
    d["cal95"] = [bool(ok and f <= q95[(reg, mm, meth)]) for ok, f, reg, mm, meth in zip(d.valid, d.f, d.regime, d.m, d.method)]
    d["cal99"] = [bool(ok and f <= q99[(reg, mm, meth)]) for ok, f, reg, mm, meth in zip(d.valid, d.f, d.regime, d.m, d.method)]
    d.to_csv(out / "expanded5_trials.csv", index=False)
    rows = []
    for (regime, m, method), grp in d.groupby(["regime", "m", "method"], sort=True):
        val = grp[grp.valid]
        vcal = val[~val.calibration]
        n = len(val)
        q95v, q99v = q95[(regime, m, method)], q99[(regime, m, method)]
        pd_ = grp.prior_df.replace([np.inf], np.nan).dropna()
        rows.append(dict(regime=regime, m=m, method=method, total=len(grp), valid=n,
                         covered_f=int(val.finite_sample.sum()), coverage_f=float(val.finite_sample.mean()) if n else float("nan"),
                         covered_cal95=int(vcal.cal95.sum()), coverage_cal95=float(vcal.cal95.mean()) if len(vcal) else float("nan"),
                         covered_cal99=int(vcal.cal99.sum()), coverage_cal99=float(vcal.cal99.mean()) if len(vcal) else float("nan"),
                         q95_f=q95v, q99_f=q99v, width_factor_99_vs_95=float(np.sqrt(q99v / q95v)),
                         bias=float((val.estimate - val.truth).mean()) if n else float("nan"),
                         rmse=float(np.sqrt(((val.estimate - val.truth) ** 2).mean())) if n else float("nan"),
                         boundary=int(grp.boundary.sum()),
                         median_prior_df=float(pd_.median()) if len(pd_) else float("nan"),
                         pooled_share=float((grp.prior_df == np.inf).mean()) if method == "adaptive-eb" else float("nan")))
    summary = pd.DataFrame(rows)
    summary.to_csv(out / "expanded5_summary.csv", index=False)
    payload = dict(
        kind="ecolab.research.expanded_coverage_v5", schemaVersion="1.0.0", seed=SEED, replicates=replicates,
        calibrationHalf=int(half), truths=TRUTHS.tolist(), mList=list(M_LIST), regimes=list(REGIMES),
        regimeSd=REGIME_SD, methods=list(METHODS),
        nDataSets=int(len(d) // (len(METHODS) * P)), nRows=int(len(d)),
        note="R04 validation: adaptive-eb uses the limma-style empirical-Bayes weights (Smyth 2004); adaptive-eb-v1 is the R03.1 moment-lambda formula kept for comparison",
        summary=rows,
    )
    (out / "expanded5_summary.json").write_text(json.dumps(payload, indent=2))
    print("merged", len(d), "rows;", summary.to_string(index=False), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=150)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument("--only-truth", type=int, default=None)
    ap.add_argument("--merge-only", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    out = a.out
    if not a.merge_only:
        truths = [a.only_truth] if a.only_truth is not None else list(range(len(TRUTHS)))
        run_pending(out, truths, a.replicates, a.workers)
    all_exist = all(cell_path(out, s, m, g).exists() for s in range(len(TRUTHS)) for m in M_LIST for g in REGIMES)
    if all_exist:
        merge(out, a.replicates)
    else:
        print("not all cells present yet; merged outputs not written", flush=True)


if __name__ == "__main__":
    main()
