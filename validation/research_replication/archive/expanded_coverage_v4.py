"""R03.4 further expanded study: 8 truths x 7 sample sizes x 4 noise regimes x 200 replicates = 44 800 data sets.

Adds a calibration/validation split inside every cell (first half calibration, second half
validation). A per-(regime, m, method) 95th percentile of the F statistic at truth is estimated
on the calibration half (truths pooled) and applied out-of-sample to the validation half, so
``coverage_cal`` is an honest out-of-sample coverage of the calibrated threshold.

Extends the delivered formal coverage design (3 truths x 2 sample sizes x 300 replicates,
1800 data sets, 5 methods) to a larger factorial design:

* truths        : 8 dose-response parameter vectors (6 from R03.3 + 2 new in R03.4)
* sample sizes  : m in {5, 8, 12, 20, 30, 40, 60} time points per independent trajectory
* noise regimes : "design" (sigma_i = 0.08 * rel_i), "hetero" (lognormal sd 0.35),
                  "hetero+" (sd 0.70) and "hetero++" (sd 1.00 on the group scale)
* replicates    : 200 per cell (224 cells -> 44 800 data sets); 100 calibration + 100 validation
* methods       : OLS, WLS_known (oracle), WLS_estimated, shrink50, adaptive, adaptive-eb
* thresholds    : finite-sample F(1,17) 95% (coverage_f), calibrated q95 (coverage_cal95) and
                  calibrated q99 (coverage_cal99, the high-coverage mode) evaluated out of sample
* cost audit    : per-cell median profile-CI width under F / cal95 / cal99 (se approximated from
                  the profile F at truth) and the share of psi_min intervals that exclude zero

Weights for OLS / fixed / adaptive / adaptive-eb are taken from the production module
``validation.models.two_stage_regoes.weights`` so the simulation cannot drift from the
shipped implementation. The F reference uses the same finite-sample threshold as the
delivered study: LR = N log(1 + F/df) with F ~ F(1, N-4).

Each cell is checkpointed to ``expanded4_cells/expanded4_s{S}_m{M}_g{G}.csv`` so the study
can be resumed. Merged outputs: expanded4_trials.csv, expanded4_summary.csv,
expanded4_summary.json, expanded4_widths.csv.

Usage:
    python validation/research_replication/expanded_coverage_v4.py [--replicates 200]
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
for _p in (str(_ROOT), str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.stats import chi2, f

from recovery import model_jac, L, H, SIGN, predict

from validation.models.two_stage_regoes import weights as production_weights

N = 21
P = 4
DF = N - P
SEED = 20261224
TRUTHS = np.array([
    [.4, -1.2, 1.4, 1.],
    [.25, -.6, .8, 1.5],
    [.65, -2, 2.5, .7],
    [.55, -1.6, 1.2, .85],
    [.35, -1.8, 2.0, .75],
    [.60, -1.4, 1.0, 1.2],
    [.20, -.40, .50, 2.0],
    [.80, -2.5, 4.0, .50],
])
M_LIST = (5, 8, 12, 20, 30, 40, 60)
REGIMES = ("design", "hetero", "hetero+", "hetero++")
REGIME_SD = {"design": 0.0, "hetero": 0.35, "hetero+": 0.70, "hetero++": 1.00}
METHODS = ("OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive", "adaptive-eb")
PROD_NAME = {"OLS": "OLS", "shrink50": "fixed", "adaptive": "adaptive", "adaptive-eb": "adaptive-eb"}
LR = chi2.ppf(.95, 1)
FC = f.ppf(.95, 1, DF)
F_LR = N * np.log1p(FC / DF)
X = np.r_[0, np.geomspace(.03, 30, 20)]


def weights_for(v, m, sxx, name):
    v = np.asarray(v, float)
    n = len(v)
    if name == "WLS_known":
        return 1 / np.tile([.5, 1., 2.], int(np.ceil(n / 3)))[:n], 0.0
    if name == "WLS_estimated":
        return 1 / np.sqrt(v), 0.0
    if name == "shrink50":
        return 1 / np.sqrt(.5 * v + .5 * v.mean()), 0.5
    groups = [{"variance": float(v[i]), "df": m - 2, "sxx": float(sxx)} for i in range(n)]
    w, lam = production_weights(groups, PROD_NAME[name])
    return w, float(lam)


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
                             shrinkage=lam))
    return rows


def cell_path(out: Path, s: int, m: int, g: str) -> Path:
    return out / "expanded4_cells" / f"expanded4_s{s}_m{m}_g{g}.csv"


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

    d.to_csv(out / "expanded4_trials.csv", index=False)

    # Approximate profile-CI widths: f = (est - truth)^2 / se^2  =>  se = |est - truth| / sqrt(f)
    w = d[d.valid & (d.f > 0)].copy()
    w["se"] = (w.estimate - w.truth).abs() / np.sqrt(w.f)
    w["q95_f"] = [q95[(r, mm, meth)] for r, mm, meth in zip(w.regime, w.m, w.method)]
    w["q99_f"] = [q99[(r, mm, meth)] for r, mm, meth in zip(w.regime, w.m, w.method)]
    w["sig_f"] = (w.parameter == 1) & (w.estimate + np.sqrt(FC) * w.se < 0)
    w["sig_cal95"] = (w.parameter == 1) & (w.estimate + np.sqrt(w.q95_f) * w.se < 0)
    w["sig_cal99"] = (w.parameter == 1) & (w.estimate + np.sqrt(w.q99_f) * w.se < 0)
    w["width_f"] = 2 * np.sqrt(FC) * w.se
    w["width_cal95"] = 2 * np.sqrt(w.q95_f) * w.se
    w["width_cal99"] = 2 * np.sqrt(w.q99_f) * w.se

    widths = []
    for (regime, m, method, parameter), grp in w.groupby(["regime", "m", "method", "parameter"], sort=True):
        widths.append(dict(regime=regime, m=m, method=method, parameter=int(parameter), n=len(grp),
                           width_f=float(grp.width_f.median()), width_cal95=float(grp.width_cal95.median()),
                           width_cal99=float(grp.width_cal99.median()),
                           ratio_cal95_vs_f=float(grp.width_cal95.median() / grp.width_f.median()),
                           ratio_cal99_vs_f=float(grp.width_cal99.median() / grp.width_f.median())))
    pd.DataFrame(widths).to_csv(out / "expanded4_widths.csv", index=False)

    rows = []
    for (regime, m, method), grp in d.groupby(["regime", "m", "method"], sort=True):
        val = grp[grp.valid]
        vcal = val[~val.calibration]
        n = len(val)
        q95v, q99v = q95[(regime, m, method)], q99[(regime, m, method)]
        wg = w[(w.regime == regime) & (w.m == m) & (w.method == method)]
        ps = wg[wg.parameter == 1]
        rows.append(dict(regime=regime, m=m, method=method, total=len(grp), valid=n,
                         covered_f=int(val.finite_sample.sum()), coverage_f=float(val.finite_sample.mean()) if n else float("nan"),
                         covered_cal95=int(vcal.cal95.sum()), coverage_cal95=float(vcal.cal95.mean()) if len(vcal) else float("nan"),
                         covered_cal99=int(vcal.cal99.sum()), coverage_cal99=float(vcal.cal99.mean()) if len(vcal) else float("nan"),
                         q95_f=q95v, q99_f=q99v, width_factor_99_vs_95=float(np.sqrt(q99v / q95v)),
                         median_width_f=float(wg.width_f.median()) if len(wg) else float("nan"),
                         median_width_cal99=float(wg.width_cal99.median()) if len(wg) else float("nan"),
                         median_width_ratio_cal99_vs_f=float(wg.width_cal99.median() / wg.width_f.median()) if len(wg) else float("nan"),
                         psi_min_significant_f=float(ps.sig_f.mean()) if len(ps) else float("nan"),
                         psi_min_significant_cal95=float(ps.sig_cal95.mean()) if len(ps) else float("nan"),
                         psi_min_significant_cal99=float(ps.sig_cal99.mean()) if len(ps) else float("nan"),
                         bias=float((val.estimate - val.truth).mean()) if n else float("nan"),
                         rmse=float(np.sqrt(((val.estimate - val.truth) ** 2).mean())) if n else float("nan"),
                         boundary=int(grp.boundary.sum())))
    summary = pd.DataFrame(rows)
    summary.to_csv(out / "expanded4_summary.csv", index=False)
    payload = dict(
        kind="ecolab.research.expanded_coverage_v4", schemaVersion="1.0.0", seed=SEED, replicates=replicates,
        calibrationHalf=int(half), truths=TRUTHS.tolist(), mList=list(M_LIST), regimes=list(REGIMES),
        regimeSd=REGIME_SD, methods=list(METHODS),
        nDataSets=int(len(d) // (len(METHODS) * P)), nRows=int(len(d)),
        note="coverage_f: finite-sample F(1,17) 95%; coverage_cal95 / coverage_cal99: calibrated q95 / q99 of F at truth estimated on the calibration half (truths pooled) and evaluated on the independent validation half; median_width_* and psi_min_significant_* use se = |estimate-truth|/sqrt(f) from the profile F at truth; psi_min significant = upper CI bound < 0",
        summary=rows,
    )
    (out / "expanded4_summary.json").write_text(json.dumps(payload, indent=2))
    print("merged", len(d), "rows;", summary.to_string(index=False), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=200)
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
