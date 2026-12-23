"""R06 validation: expanded production-aligned simulation of the two-stage engine.

Design (seed 20261226):

* truths        : 8 dose-response parameter vectors (R03.4 set, unchanged from R05)
* sample sizes  : m in {5, 8, 12, 20, 40} time points per independent trajectory
* noise regimes : 9 structures
    - ``design``   : sigma_i = 0.08 * rel_i (correctly specified)
    - ``hetero``   : lognormal group scale sd 0.35
    - ``hetero+``  : lognormal group scale sd 0.70
    - ``outlier``  : one random group's residual scale multiplied by 20
    - ``tau``      : group-level slope perturbation N(0, 0.04) on top of the curve
    - ``ar1``      : AR(1) within-trajectory residuals, rho = 0.6 (serial correlation)
    - ``lod``      : left-censoring at the detection limit 100 CFU/mL (2.0 log10),
                     values below the limit clamped to it (naive LOD substitution)
    - ``contam``   : one random group's true slope shifted by +0.30 log10 CFU/mL/h
    - ``trend``    : group noise scale grows with concentration, exp(0.45 * z(log c))
* replicates    : 60 per cell -> 8 x 5 x 9 x 60 = 21 600 data sets
* methods       : OLS, WLS, adaptive, adaptive-eb (R05 robust guard), eb-r04
                  (R04 non-robust limma EB, comparison)

Every dataset is built as raw log10 CFU trajectories and reduced by the production
``stage_one``; weights come from ``weights`` / ``_adaptive_eb_full``; the full fit is
the production ``fit_two_stage(c, y, w)`` (default seed, production start design:
midpoint + 15 scrambled-Sobol + 2 uniform + 8 algebraic starts, R06); the four
restricted fits at the truth come from ``profile_f_statistics``; the HC3 / HKSJ factors
come from ``_hc3_factors`` / ``_hksj_factor``.  No fitting code is re-implemented.

Coverage is evaluated at the truth exactly as ``analyze`` compares thresholds:
``F_j <= c_j * F(1, n-4)`` with ``c_j = 1`` (profile_F), ``c_j = max(1, q_HK)``
(profile_F_hksj), ``F(1, n-4; 0.9875)`` (Bonferroni) and ``4 * F(4, n-4; 0.95)``
(Scheffe simultaneous region).  Dataset-level joint coverage requires all four
parameters to be covered.

Usage:
    python validation/research_replication/r06_validation.py [--replicates 60]
        [--out DIR] [--only-truth S] [--merge-only] [--workers 8] [--e2e 120]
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
from scipy.stats import spearmanr

from validation.models.two_stage_regoes import (
    L, H, NAMES, SIGN, _adaptive_eb_full, _hc3_factors, _hksj_factor,
    _stage_one_summary, _variance_trend, fit_two_stage, model_jac, predict,
    profile_f_statistics, stage_one, weights,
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
REGIMES = ("design", "hetero", "hetero+", "outlier", "tau", "ar1", "lod", "contam", "trend")
REGIME_SD = {"design": 0.0, "hetero": 0.35, "hetero+": 0.70, "outlier": 0.35, "tau": 0.35,
             "ar1": 0.0, "lod": 0.0, "contam": 0.0, "trend": 0.0}
METHODS = ("OLS", "WLS", "adaptive", "adaptive-eb", "eb-r04")
OUTLIER_FACTOR = 20.0
TAU_SLOPE_SD = 0.04
AR1_RHO = 0.6
LOD_LOG10 = 2.0
CONTAM_SHIFT = 0.30
TREND_SD = 0.45
X = np.r_[0, np.geomspace(.03, 30, 20)]
_ZLOG = np.log(np.maximum(X, 1e-12))
_ZLOG_POS = (_ZLOG[1:] - _ZLOG[1:].mean()) / _ZLOG[1:].std()
_TREND_Z = np.r_[_ZLOG_POS.min(), _ZLOG_POS]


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
    contam_index = -1
    if regime == "outlier":
        outlier_index = int(rng.integers(len(X)))
        scale[outlier_index] *= OUTLIER_FACTOR
    if regime == "trend":
        scale = np.exp(TREND_SD * _TREND_Z)
    mu = predict(X, z_true)
    if regime == "tau":
        mu = mu + rng.normal(0, TAU_SLOPE_SD, len(X))
    if regime == "contam":
        contam_index = int(rng.integers(1, len(X) - 1))
        mu = mu.copy()
        mu[contam_index] += CONTAM_SHIFT
    noise_sd = 0.08 * rel * scale * np.sqrt(sxx)
    eps = rng.normal(size=(len(X), m))
    if regime == "ar1":
        e = np.empty_like(eps)
        e[:, 0] = eps[:, 0]
        for k in range(1, m):
            e[:, k] = AR1_RHO * e[:, k - 1] + np.sqrt(1.0 - AR1_RHO ** 2) * eps[:, k]
        eps = e
    raw = 2.0 + mu[:, None] * t + eps * noise_sd[:, None]
    if regime == "lod":
        raw = np.maximum(raw, LOD_LOG10)
    rows = []
    for g in range(len(X)):
        for k in range(m):
            rows.append({"group": str(g), "concentration_mg_l": float(X[g]), "time_h": float(t[k]),
                         "log10_cfu_ml": float(raw[g, k]), "censoring": "none"})
    meta = dict(outlier_index=outlier_index, contam_index=contam_index)
    return rows, truth, z_true, meta


def _stage_one_meta(groups, fitted):
    s1 = _stage_one_summary(groups)
    vt = _variance_trend(groups, fitted).get("log_concentration", {})
    return dict(
        s1_median_lag1=s1["median_lag1_autocorrelation"],
        s1_median_durbin_watson=s1["median_durbin_watson"],
        s1_curvature_flags=s1["n_curvature_flags"],
        s1_median_hc3_ratio=s1["median_hc3_ratio"],
        s1_n_repeated_minimum=s1["n_repeated_minimum"],
        s1_variance_trend_rho=vt.get("spearman_rho"),
    )


def trial(task):
    scenario, m, regime, i = task
    rows, truth, z_true, meta = simulate(scenario, m, regime, i)
    groups = stage_one(rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    n = len(y)
    df = n - 4
    fcrit = float(f_dist.ppf(0.95, 1, df))
    out = []
    s1_meta = _stage_one_meta(groups, np.zeros(n))
    for method in METHODS:
        try:
            if method == "adaptive-eb":
                w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=True)
                robust_eb = bool(extras["robust_used"])
                prior_df = np.nan if d0 is None else float(d0)
            elif method == "eb-r04":
                w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=False)
                robust_eb = False
                prior_df = np.nan if d0 is None else float(d0)
            else:
                w, lam = weights(groups, method)
                robust_eb = False
                prior_df = np.nan
        except ValueError as exc:
            # weighted methods refuse zero-variance trajectories (e.g. all observations at the LOD)
            for j in range(4):
                out.append(dict(scenario=scenario + 1, truth=float(truth[j]), m=m, regime=regime, replicate=i,
                                method=method, parameter=NAMES[j], estimate=np.nan, valid=False, F=np.inf,
                                hc3=np.nan, hksj=np.nan, boundary=True, robust_eb=False, prior_df=np.nan,
                                tau2_dl=np.nan, i2=np.nan, invalid_reason="zero_variance", **s1_meta))
            continue
        # production fit: default seed and production start design (R06: + algebraic starts)
        fit = fit_two_stage(c, y, w)
        if fit is None:
            for j in range(4):
                out.append(dict(scenario=scenario + 1, truth=float(truth[j]), m=m, regime=regime, replicate=i, method=method,
                                parameter=NAMES[j], estimate=np.nan, valid=False, F=np.inf, hc3=np.nan, hksj=np.nan,
                                boundary=True, robust_eb=robust_eb, prior_df=prior_df, tau2_dl=np.nan, i2=np.nan,
                                invalid_reason="fit_failed", **s1_meta))
            continue
        z_best, sse = fit["z"], fit["sse"]
        F, ok = profile_f_statistics(c, y, w, z_best, sse, z_true)
        q = _hc3_factors(c, y, w, z_best, sse)
        hk = _hksj_factor(c, y, w, z_best, sse)
        est = np.exp(z_best) * SIGN
        boundary = bool(np.any(np.minimum(z_best - L, H - z_best) < 1e-5))
        qstat = float(sse)
        i2 = max(0.0, (qstat - df) / qstat) if qstat > 0 else 0.0
        a = w * w
        Jw = w[:, None] * model_jac(c, z_best)
        A = Jw.T @ Jw
        try:
            h = np.einsum("ij,jk,ik->i", Jw, np.linalg.inv(A), Jw)
        except np.linalg.LinAlgError:
            h = np.einsum("ij,jk,ik->i", Jw, np.linalg.pinv(A), Jw)
        denom = float(np.sum(a * (1.0 - h)))
        tau2_dl = max(0.0, (qstat - df) / denom) if denom > 0 else 0.0
        s1 = _stage_one_meta(groups, predict(c, z_best))
        for j in range(4):
            out.append(dict(scenario=scenario + 1, truth=float(truth[j]), m=m, regime=regime, replicate=i, method=method,
                            parameter=NAMES[j], estimate=float(est[j]), valid=bool(ok[j] and fit["success"]),
                            F=float(F[j]), hc3=float(q[j]) if np.isfinite(q[j]) else 1e9,
                            hksj=float(hk) if np.isfinite(hk) else 1e9, boundary=boundary,
                            robust_eb=robust_eb, prior_df=prior_df, tau2_dl=tau2_dl, i2=i2,
                            invalid_reason="", **s1))
    return out


def cell_path(out: Path, s: int, m: int, g: str) -> Path:
    return out / "r06_cells" / f"r06_s{s}_m{m}_g{g}.csv"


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
            if k % 120 == 0:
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
    # Residual df is n_groups - 4 (n_groups = len(X) = 21 concentration groups), NOT the
    # number of time points m.  R06 originally used int(mm) - 4 here, which made m=5 use
    # F(1, 1) = 161.45 instead of F(1, 17) = 4.45 and inflated coverage; corrected in R07.
    df_resid = len(X) - 4
    d["fcrit"] = d["m"].map(profile_f_critical_value)
    d["fcrit_bonf"] = float(f_dist.ppf(1.0 - 0.05 / 4, 1, df_resid))
    d["fcrit_scheffe"] = float(4.0 * f_dist.ppf(0.95, 4, df_resid))
    d["covered_f"] = d.valid & (d.F <= d.fcrit)
    d["covered_hc3"] = d.valid & (d.F <= np.maximum(1.0, d.hc3) * d.fcrit)
    d["covered_hksj"] = d.valid & (d.F <= np.maximum(1.0, d.hksj) * d.fcrit)
    d["covered_bonf"] = d.valid & (d.F <= d.fcrit_bonf)
    d["covered_scheffe"] = d.valid & (d.F <= d.fcrit_scheffe)
    d["width_factor"] = np.sqrt(np.maximum(1.0, d.hc3))
    d["width_factor_hksj"] = np.sqrt(np.maximum(1.0, d.hksj))
    d.to_csv(out / "r06_trials.csv.gz", index=False, compression="gzip")

    # dataset-level joint coverage (all four parameters)
    keys = ["scenario", "m", "regime", "replicate", "method"]
    joint = d.groupby(keys, sort=False).agg(
        joint_f=("covered_f", "min"), joint_hksj=("covered_hksj", "min"),
        joint_bonf=("covered_bonf", "min"), joint_scheffe=("covered_scheffe", "min"),
        valid=("valid", "all"), boundary=("boundary", "first"),
    ).reset_index()
    joint.to_csv(out / "r06_joint.csv.gz", index=False, compression="gzip")

    rows = []
    for (regime, m, method), grp in d.groupby(["regime", "m", "method"], sort=True):
        val = grp[grp.valid]
        n = len(val)
        est = val.estimate.to_numpy(float)
        truth = val.truth.to_numpy(float)
        jg = joint[(joint.regime == regime) & (joint.m == m) & (joint.method == method)]
        rows.append(dict(regime=regime, m=int(m), method=method, total=int(len(grp)), valid=int(n),
                         valid_rate=float(n) / max(len(grp), 1),
                         coverage_f=float(val.covered_f.mean()) if n else float("nan"),
                         coverage_hc3=float(val.covered_hc3.mean()) if n else float("nan"),
                         coverage_hksj=float(val.covered_hksj.mean()) if n else float("nan"),
                         coverage_bonf=float(val.covered_bonf.mean()) if n else float("nan"),
                         coverage_scheffe=float(val.covered_scheffe.mean()) if n else float("nan"),
                         joint_f=float(jg.joint_f.mean()) if len(jg) else float("nan"),
                         joint_hksj=float(jg.joint_hksj.mean()) if len(jg) else float("nan"),
                         joint_bonf=float(jg.joint_bonf.mean()) if len(jg) else float("nan"),
                         joint_scheffe=float(jg.joint_scheffe.mean()) if len(jg) else float("nan"),
                         mc_se_f=float(np.sqrt(max(val.covered_f.mean() * (1 - val.covered_f.mean()), 0.0) / n)) if n else float("nan"),
                         rmse=float(np.sqrt(np.mean((est - truth) ** 2))) if n else float("nan"),
                         rel_rmse=float(np.sqrt(np.mean(((est - truth) / np.abs(truth)) ** 2))) if n else float("nan"),
                         bias=float(np.mean(est - truth)) if n else float("nan"),
                         mean_hc3=float(val.hc3.mean()) if n else float("nan"),
                         width_factor_hc3=float(val.width_factor.mean()) if n else float("nan"),
                         mean_hksj=float(val.hksj.mean()) if n else float("nan"),
                         width_factor_hksj=float(val.width_factor_hksj.mean()) if n else float("nan"),
                         boundary=float(grp.boundary.mean()),
                         robust_eb_rate=float(grp.robust_eb.mean()) if method == "adaptive-eb" else 0.0,
                         median_prior_df=float(grp.prior_df.median()) if method in ("adaptive-eb", "eb-r04") else float("nan"),
                         mean_i2=float(grp.i2.mean()), mean_tau2_dl=float(grp.tau2_dl.mean()),
                         s1_median_lag1=float(grp.s1_median_lag1.mean()),
                         s1_median_hc3_ratio=float(grp.s1_median_hc3_ratio.mean()),
                         s1_n_repeated_minimum=float(grp.s1_n_repeated_minimum.mean()),
                         s1_curvature_flags=float(grp.s1_curvature_flags.mean()),
                         s1_variance_trend_rho=float(grp.s1_variance_trend_rho.mean()),
                         ))
    summary = pd.DataFrame(rows)
    summary.to_csv(out / "r06_summary.csv", index=False)

    # per-parameter coverage (adaptive-eb and all methods)
    per_param = []
    for (regime, m, method, parameter), grp in d.groupby(["regime", "m", "method", "parameter"], sort=True):
        val = grp[grp.valid]
        per_param.append(dict(regime=regime, m=int(m), method=method, parameter=parameter, n=len(val),
                              coverage_f=float(val.covered_f.mean()), coverage_hksj=float(val.covered_hksj.mean()),
                              coverage_bonf=float(val.covered_bonf.mean()), coverage_scheffe=float(val.covered_scheffe.mean()),
                              rel_rmse=float(np.sqrt(np.mean(((val.estimate - val.truth) / np.abs(val.truth)) ** 2))),
                              bias=float(np.mean(val.estimate - val.truth))))
    pd.DataFrame(per_param).to_csv(out / "r06_per_parameter.csv", index=False)

    payload = dict(kind="ecolab.research.r06_validation", schemaVersion="1.0.0", seed=SEED,
                   replicates=replicates, truths=TRUTHS.tolist(), mList=list(M_LIST), regimes=list(REGIMES),
                   methods=list(METHODS), outlierFactor=OUTLIER_FACTOR, tauSlopeSd=TAU_SLOPE_SD,
                   ar1Rho=AR1_RHO, lodLog10=LOD_LOG10, contamShift=CONTAM_SHIFT, trendSd=TREND_SD,
                   nDataSets=int(len(d) // (len(METHODS) * 4)), nRows=int(len(d)),
                   note=("Production-aligned simulation: stage_one/weights/_adaptive_eb_full/fit_two_stage "
                         "(production start design, default seed)/profile_f_statistics/_hc3_factors imported from "
                         "validation.models.two_stage_regoes."),
                   summary=rows)
    (out / "r06_summary.json").write_text(json.dumps(payload, indent=2))
    print("merged", len(d), "rows;", summary[summary.method == "adaptive-eb"][
        ["regime", "m", "coverage_f", "coverage_hksj", "joint_f", "joint_scheffe", "rel_rmse"]].round(4).to_string(index=False), flush=True)


def profile_f_critical_value(_m: int):
    """95% F threshold from the group-level residual df, independent of time points m."""
    return float(f_dist.ppf(0.95, 1, len(X) - 4))


def e2e(out: Path, n: int):
    """End-to-end check: analyze() profile intervals vs the F-at-truth fast path."""
    from validation.models.two_stage_regoes import analyze
    tasks = []
    combos = [(m, g) for m in M_LIST for g in REGIMES]
    k = 0
    while len(tasks) < n:
        m, g = combos[k % len(combos)]
        tasks.append((k % len(TRUTHS), m, g, 9000 + k))
        k += 1
    mismatches = 0
    total = 0
    refused = 0
    not_assessed = 0
    cov_int = []
    cov_f = []
    t0 = time.time()
    for scenario, m, regime, i in tasks:
        rows, truth, z_true, meta = simulate(scenario, m, regime, i)
        try:
            r = analyze(rows, "adaptive-eb")
        except ValueError:
            refused += 1  # zero-variance trajectory (LOD-clamped data at m=5): engine refuses weighted fit
            continue
        if r["status"] != "GRID_CONSISTENT":
            not_assessed += 1
            continue
        groups = stage_one(rows)
        c = np.array([g["concentration"] for g in groups]); y = np.array([g["slope"] for g in groups])
        w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=True)
        fit = fit_two_stage(c, y, w)
        F, ok = profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
        fc = float(f_dist.ppf(0.95, 1, len(y) - 4))
        for j, name in enumerate(NAMES):
            iv = r["profile_intervals"][name]
            inside = bool(iv["low"] <= truth[j] <= iv["high"])
            in_f = bool(F[j] <= fc)
            cov_int.append(inside); cov_f.append(in_f); total += 1
            if inside != in_f:
                mismatches += 1
    payload = dict(kind="ecolab.research.r06_e2e", datasets=len(tasks), refused=refused,
                   not_assessed=not_assessed, parameter_intervals=total,
                   interval_coverage=float(np.mean(cov_int)), f_coverage=float(np.mean(cov_f)),
                   mismatches=int(mismatches), elapsed_seconds=round(time.time() - t0, 1),
                   note="analyze() profile-interval coverage vs F_j <= F(1,n-4) at the truth on the same data sets.")
    (out / "r06_e2e_consistency.json").write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload, indent=2), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=60)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "r06_out")
    ap.add_argument("--only-truth", type=int, default=None)
    ap.add_argument("--merge-only", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--e2e", type=int, default=0)
    a = ap.parse_args()
    out = a.out
    if a.e2e:
        e2e(out, a.e2e)
        return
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
