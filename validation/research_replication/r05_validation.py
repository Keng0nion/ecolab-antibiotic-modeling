"""R05 validation: robust empirical Bayes, HC3-inflated profile inference and
production-aligned simulation (no re-implemented fitting code).

Design (seed 20261226):

* truths        : 8 dose-response parameter vectors (R03.4 set)
* sample sizes  : m in {5, 8, 12, 20, 40} time points per independent trajectory
* noise regimes : "design" (sigma_i = 0.08 * rel_i), "hetero" (lognormal sd 0.35),
                  "hetero+" (sd 0.70), "outlier" (one random group's residual scale
                  multiplied by 20; exercises the robust empirical-Bayes guard),
                  "tau" (group-level slope perturbation N(0, 0.04) on top of the
                  four-parameter curve; exercises the HC3-inflated intervals)
* replicates    : 100 per cell -> 8 x 5 x 5 x 100 = 20 000 data sets
* methods       : OLS, WLS, adaptive, adaptive-eb (R05 robust guard), eb-r04
                  (R04 non-robust limma EB, kept as a comparison)

Every dataset is built as raw log10 CFU trajectories and reduced by the production
``stage_one``; weights come from ``weights`` / ``_adaptive_eb_full``; the full fit
comes from ``fit_two_stage``; the four restricted fits at the truth come from
``profile_f_statistics``; the HC3 factors come from ``_hc3_factors``.  Coverage is
evaluated as ``F_j <= c_j * F(1, n-4)`` with ``c_j = 1`` (profile_F) and
``c_j = max(1, q_j)`` (profile_F_hc3), which is exactly the interval threshold
comparison used by ``analyze``.

Usage:
    python validation/research_replication/r05_validation.py [--replicates 100]
        [--out DIR] [--only-truth S] [--merge-only] [--workers 4]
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
from scipy.stats import f as f_dist

from validation.models.two_stage_regoes import (
    L, H, NAMES, SIGN, _adaptive_eb_full, _hc3_factors, _hksj_factor, _restricted_fit_weights,
    fit_two_stage, model_jac, predict, profile_f_statistics, stage_one, weights,
)

SEED = 20261226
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
M_LIST = (5, 8, 12, 20, 40)
REGIMES = ("design", "hetero", "hetero+", "outlier", "tau")
REGIME_SD = {"design": 0.0, "hetero": 0.35, "hetero+": 0.70, "outlier": 0.35, "tau": 0.35}
METHODS = ("OLS", "WLS", "adaptive", "adaptive-eb", "eb-r04")
OUTLIER_FACTOR = 20.0
TAU_SLOPE_SD = 0.04
X = np.r_[0, np.geomspace(.03, 30, 20)]


def _fcrit():
    """Finite-sample F(1, n_groups - 4) threshold; n_groups = len(X) = 21."""
    return float(f_dist.ppf(0.95, 1, len(X) - 4))


def _dl_denominator(c, y, w, z):
    """Regression-form DerSimonian-Laird denominator sum_i a_i (1 - h_ii)."""
    a = w * w
    J = w[:, None] * model_jac(c, z)
    A = J.T @ J
    try:
        Ainv = np.linalg.inv(A)
    except np.linalg.LinAlgError:
        Ainv = np.linalg.pinv(A)
    h = np.einsum('ij,jk,ik->i', J, Ainv, J)
    return float(np.sum(a * (1.0 - h)))


def simulate(scenario: int, m: int, regime: str, i: int):
    """Return (rows, truth, z_true, meta) for one synthetic data set."""
    truth = TRUTHS[scenario]
    z_true = np.log(np.abs(truth))
    t = np.linspace(0, 1, m)
    tc = t - t.mean()
    sxx = tc @ tc
    rng = np.random.default_rng(np.random.SeedSequence([SEED, scenario, m, REGIMES.index(regime), i]))
    rel = np.tile([.5, 1., 2.], 7)
    sd = REGIME_SD[regime]
    scale = np.ones(len(X)) if sd == 0 else np.exp(rng.normal(0, sd, len(X)))
    outlier_index = -1
    if regime == "outlier":
        outlier_index = int(rng.integers(len(X)))
        scale[outlier_index] *= OUTLIER_FACTOR
    mu = predict(X, z_true)
    if regime == "tau":
        mu = mu + rng.normal(0, TAU_SLOPE_SD, len(X))
    noise_sd = 0.08 * rel * scale * np.sqrt(sxx)
    raw = 2.0 + mu[:, None] * t + rng.normal(size=(len(X), m)) * noise_sd[:, None]
    rows = []
    for g in range(len(X)):
        for k in range(m):
            rows.append({"group": str(g), "concentration_mg_l": float(X[g]), "time_h": float(t[k]),
                         "log10_cfu_ml": float(raw[g, k]), "censoring": "none"})
    meta = dict(outlier_index=outlier_index)
    return rows, truth, z_true, meta


def trial(task):
    scenario, m, regime, i = task
    rows, truth, z_true, meta = simulate(scenario, m, regime, i)
    groups = stage_one(rows)
    c = np.array([g['concentration'] for g in groups])
    y = np.array([g['slope'] for g in groups])
    n = len(y)
    df = n - 4
    out = []
    for method in METHODS:
        if method == 'adaptive-eb':
            w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=True)
            robust_eb = bool(extras['robust_used'])
            prior_df = np.nan if d0 is None else float(d0)
        elif method == 'eb-r04':
            w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=False)
            robust_eb = False
            prior_df = np.nan if d0 is None else float(d0)
        else:
            w, lam = weights(groups, method)
            robust_eb = False
            prior_df = np.nan
        starts = [(L + H) / 2, *np.random.default_rng(np.random.SeedSequence([SEED, scenario, m, REGIMES.index(regime), i, METHODS.index(method)])).uniform(L, H, (4, 4))]
        fit = fit_two_stage(c, y, w, starts=starts)
        if fit is None:
            for j in range(4):
                out.append(dict(scenario=scenario + 1, truth=float(truth[j]), m=m, regime=regime, replicate=i, method=method,
                                parameter=NAMES[j], estimate=np.nan, valid=False, F=np.inf, hc3=np.nan, hksj=np.nan, boundary=True,
                                robust_eb=robust_eb, prior_df=prior_df, tau2_dl=np.nan, i2=np.nan))
            continue
        z_best, sse = fit['z'], fit['sse']
        F, ok = profile_f_statistics(c, y, w, z_best, sse, z_true)
        q = _hc3_factors(c, y, w, z_best, sse)
        hk = _hksj_factor(c, y, w, z_best, sse)
        est = np.exp(z_best) * SIGN
        boundary = bool(np.any(np.minimum(z_best - L, H - z_best) < 1e-5))
        # heterogeneity diagnostics (cheap versions)
        qstat = float(sse)
        i2 = max(0.0, (qstat - df) / qstat) if qstat > 0 else 0.0
        denom = _dl_denominator(c, y, w, z_best)
        tau2_dl = max(0.0, (qstat - df) / denom) if denom > 0 else 0.0
        for j in range(4):
            out.append(dict(scenario=scenario + 1, truth=float(truth[j]), m=m, regime=regime, replicate=i, method=method,
                            parameter=NAMES[j], estimate=float(est[j]), valid=bool(ok[j] and fit['success']),
                            F=float(F[j]), hc3=float(q[j]) if np.isfinite(q[j]) else 1e9,
                            hksj=float(hk) if np.isfinite(hk) else 1e9, boundary=boundary,
                            robust_eb=robust_eb, prior_df=prior_df, tau2_dl=tau2_dl, i2=i2))
    return out


def cell_path(out: Path, s: int, m: int, g: str) -> Path:
    return out / "r05_cells" / f"r05_s{s}_m{m}_g{g}.csv"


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
                tasks.extend((s, m, g, i) for i in range(replicates))
    if not tasks:
        print("no pending tasks", flush=True)
        return
    t0 = time.time()
    buffers = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for k, (task, rows) in enumerate(zip(tasks, pool.map(trial, tasks, chunksize=2)), 1):
            buffers.setdefault(task[:3], []).extend(rows)
            if k % 100 == 0:
                # Rewrite each cell with all rows accumulated so far; never drop a
                # partial cell buffer at a flush boundary (cells span flush windows).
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
                    raise SystemExit(f"missing cell {p}")
                frames.append(pd.read_csv(p))
    d = pd.concat(frames, ignore_index=True)
    d["fcrit"] = _fcrit()
    d["covered_f"] = d.valid & (d.F <= d.fcrit)
    d["covered_hc3"] = d.valid & (d.F <= np.maximum(1.0, d.hc3) * d.fcrit)
    d["covered_hksj"] = d.valid & (d.F <= np.maximum(1.0, d.hksj) * d.fcrit)
    d["width_factor"] = np.sqrt(np.maximum(1.0, d.hc3))
    d["width_factor_hksj"] = np.sqrt(np.maximum(1.0, d.hksj))
    d.to_csv(out / "r05_trials.csv.gz", index=False, compression="gzip")
    rows = []
    for (regime, m, method), grp in d.groupby(["regime", "m", "method"], sort=True):
        val = grp[grp.valid]
        n = len(val)
        est = val.estimate.to_numpy(float)
        truth = val.truth.to_numpy(float)
        rows.append(dict(regime=regime, m=int(m), method=method, total=int(len(grp)), valid=int(n),
                         coverage_f=float(val.covered_f.mean()) if n else float("nan"),
                         coverage_hc3=float(val.covered_hc3.mean()) if n else float("nan"),
                         coverage_hksj=float(val.covered_hksj.mean()) if n else float("nan"),
                         rmse=float(np.sqrt(np.mean((est - truth) ** 2))) if n else float("nan"),
                         bias=float(np.mean(est - truth)) if n else float("nan"),
                         mean_hc3=float(val.hc3.mean()) if n else float("nan"),
                         width_factor_hc3=float(val.width_factor.mean()) if n else float("nan"),
                         mean_hksj=float(val.hksj.mean()) if n else float("nan"),
                         width_factor_hksj=float(val.width_factor_hksj.mean()) if n else float("nan"),
                         boundary=float(grp.boundary.mean()),
                         robust_eb_rate=float(grp.robust_eb.mean()) if method == "adaptive-eb" else 0.0,
                         median_prior_df=float(grp.prior_df.median()) if method in ("adaptive-eb", "eb-r04") else float("nan"),
                         mean_i2=float(grp.i2.mean()), mean_tau2_dl=float(grp.tau2_dl.mean())))
    summary = pd.DataFrame(rows)
    summary.to_csv(out / "r05_summary.csv", index=False)
    payload = dict(kind="ecolab.research.r05_validation", schemaVersion="1.0.0", seed=SEED,
                   replicates=replicates, truths=TRUTHS.tolist(), mList=list(M_LIST), regimes=list(REGIMES),
                   methods=list(METHODS), outlierFactor=OUTLIER_FACTOR, tauSlopeSd=TAU_SLOPE_SD,
                   nDataSets=int(len(d) // (len(METHODS) * 4)), nRows=int(len(d)),
                   note="Production-aligned simulation: stage_one/weights/_adaptive_eb_full/fit_two_stage/profile_f_statistics/_hc3_factors imported from validation.models.two_stage_regoes.",
                   summary=rows)
    (out / "r05_summary.json").write_text(json.dumps(payload, indent=2))
    print("merged", len(d), "rows;", summary.round(4).to_string(index=False), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=100)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "r05_out")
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
