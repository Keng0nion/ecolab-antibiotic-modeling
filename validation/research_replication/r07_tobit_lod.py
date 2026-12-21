"""R07 D5: re-run the R06 detection-limit (lod) simulation with the optional Tobit stage one.

Uses the exact R06 simulate() seed scheme (seed 20261226, regime index of 'lod') but
keeps the pre-clamp value to mark left-censored rows (censoring='left'); then runs the
production stage_one(..., censoring='tobit', on_unbounded='drop'), the five production
weighting methods, production fit_two_stage / profile_f_statistics / HC3 / mHK.
Compared with R06's naive LOD substitution (clamped observations treated as uncensored).

Usage:
    python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 8 --out <dir>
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
    NAMES, SIGN, _adaptive_eb_full, _hc3_factors, _hksj_factor, fit_two_stage,
    profile_f_statistics, stage_one, weights,
)
from validation.research_replication.r06_validation import (
    AR1_RHO, CONTAM_SHIFT, LOD_LOG10, M_LIST, OUTLIER_FACTOR, REGIMES, REGIME_SD, SEED,
    TAU_SLOPE_SD, TREND_SD, TRUTHS, X, _TREND_Z, predict,
)

METHODS = ("OLS", "WLS", "adaptive", "adaptive-eb", "eb-r04")


def simulate_lod(scenario: int, m: int, i: int):
    truth = TRUTHS[scenario]
    z_true = np.log(np.abs(truth))
    t = np.linspace(0, 1, m)
    tc = t - t.mean(); sxx = tc @ tc
    rng = np.random.default_rng(np.random.SeedSequence([SEED, scenario, m, REGIMES.index("lod"), i]))
    rel = np.tile([.5, 1., 2.], 7)
    mu = predict(X, z_true)
    noise_sd = 0.08 * rel * np.sqrt(sxx)
    eps = rng.normal(size=(len(X), m))
    raw = 2.0 + mu[:, None] * t + eps * noise_sd[:, None]
    censored = raw <= LOD_LOG10
    raw_clamped = np.maximum(raw, LOD_LOG10)
    rows = []
    for g in range(len(X)):
        for k in range(m):
            rows.append({"group": str(g), "concentration_mg_l": float(X[g]), "time_h": float(t[k]),
                         "log10_cfu_ml": float(raw_clamped[g, k]),
                         "censoring": ("left" if censored[g, k] else "none"),
                         "censored": (1 if censored[g, k] else 0)})
    return rows, truth, z_true


def trial(task):
    scenario, m, i = task
    rows, truth, z_true = simulate_lod(scenario, m, i)
    n_groups_total = len({r["group"] for r in rows})
    groups = stage_one(rows, censoring="tobit", on_unbounded="drop")
    dropped = n_groups_total - len(groups)
    c = np.array([g["concentration"] for g in groups]) if groups else np.array([])
    y = np.array([g["slope"] for g in groups]) if groups else np.array([])
    n = len(y)
    out = []
    if n <= 4:
        for method in METHODS:
            out.append(dict(scenario=scenario + 1, m=m, replicate=i, method=method, valid=False,
                            reason="too_few_groups", dropped_groups=dropped, n_groups=n,
                            coverage_f=np.nan, coverage_mhk=np.nan, joint_f=np.nan, boundary=np.nan,
                            rel_rmse=np.nan))
        return out
    fcrit = float(f_dist.ppf(0.95, 1, n - 4))
    for method in METHODS:
        try:
            if method == "eb-r04":
                w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=False)
            elif method == "adaptive-eb":
                w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=True)
            else:
                w, lam = weights(groups, method)
        except ValueError as exc:
            out.append(dict(scenario=scenario + 1, m=m, replicate=i, method=method, valid=False,
                            reason="zero_variance", dropped_groups=dropped, n_groups=n,
                            coverage_f=np.nan, coverage_mhk=np.nan, joint_f=np.nan, boundary=np.nan,
                            rel_rmse=np.nan))
            continue
        fit = fit_two_stage(c, y, w)
        if fit is None:
            out.append(dict(scenario=scenario + 1, m=m, replicate=i, method=method, valid=False,
                            reason="fit_failed", dropped_groups=dropped, n_groups=n,
                            coverage_f=np.nan, coverage_mhk=np.nan, joint_f=np.nan, boundary=np.nan,
                            rel_rmse=np.nan))
            continue
        F, ok = profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
        hk = _hksj_factor(c, y, w, fit["z"], fit["sse"])
        est = np.exp(fit["z"]) * SIGN
        cov_f = ok & (F <= fcrit)
        cov_mhk = ok & (F <= max(1.0, hk if np.isfinite(hk) else 1.0) * fcrit)
        boundary = bool(np.any(np.minimum(fit["z"] - np.log([.001, .001, .1, .0001]),
                                          np.log([5, 20, 8, 100]) - fit["z"]) < 1e-5))
        out.append(dict(scenario=scenario + 1, m=m, replicate=i, method=method,
                        valid=bool(ok.all()), reason="", dropped_groups=dropped, n_groups=n,
                        coverage_f=float(cov_f.mean()), coverage_mhk=float(cov_mhk.mean()),
                        joint_f=float(cov_f.all()), boundary=float(boundary),
                        rel_rmse=float(np.sqrt(np.mean(((est - truth) / np.abs(truth)) ** 2)))))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=20)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tasks = [(s, m, i) for s in range(len(TRUTHS)) for m in M_LIST for i in range(a.replicates)]
    rows = []
    if a.workers <= 1:
        for task in tasks:
            rows.extend(trial(task))
    else:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            for k, res in enumerate(pool.map(trial, tasks, chunksize=2), 1):
                rows.extend(res)
                if k % 100 == 0:
                    print(f"lod progress {k}/{len(tasks)} in {time.time()-t0:.0f}s", flush=True)
    d = pd.DataFrame(rows)
    d.to_csv(a.out / "r07_tobit_lod_trials.csv.gz", index=False, compression="gzip")
    summary = []
    for (m, method), grp in d.groupby(["m", "method"], sort=True):
        val = grp[grp.valid]
        summary.append(dict(m=int(m), method=method, n_total=int(len(grp)), n_valid=int(len(val)),
                            valid_rate=float(len(val) / len(grp)),
                            coverage_f=float(val.coverage_f.mean()) if len(val) else None,
                            coverage_mhk=float(val.coverage_mhk.mean()) if len(val) else None,
                            joint_f=float(val.joint_f.mean()) if len(val) else None,
                            boundary_rate=float(grp.boundary.mean()) if len(grp) else None,
                            rel_rmse=float(val.rel_rmse.mean()) if len(val) else None,
                            mean_dropped_groups=float(grp.dropped_groups.mean())))
    pd.DataFrame(summary).to_csv(a.out / "r07_tobit_lod_summary.csv", index=False)
    payload = dict(kind="ecolab.research.r07_tobit_lod", schemaVersion="1.0.0", seed=SEED,
                   replicates=a.replicates, mList=list(M_LIST), truths=TRUTHS.tolist(),
                   methods=list(METHODS),
                   note=("Same simulate() seed scheme as r06_validation.py lod regime, but censored rows "
                         "are marked censoring='left' (raw <= LOD 2.0 log10) and stage_one uses the "
                         "optional Tobit likelihood; groups with no finite MLE are dropped via "
                         "on_unbounded='drop'."),
                   summary=summary, elapsed_seconds=round(time.time() - t0, 1))
    (a.out / "r07_tobit_lod.json").write_text(json.dumps(payload, indent=2))
    print(pd.DataFrame(summary).to_string(index=False), flush=True)
    print("elapsed", payload["elapsed_seconds"], "s", flush=True)


if __name__ == "__main__":
    main()
