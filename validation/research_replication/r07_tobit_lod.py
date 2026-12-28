"""R07 D5: re-run the R06 detection-limit (lod) simulation with the optional Tobit stage one.

Uses the exact R06 simulate() seed scheme (seed 20261226, regime index of 'lod') but
keeps the pre-clamp value to mark left-censored rows (censoring='left'); then runs the
production stage_one(..., censoring='tobit', on_unbounded='drop'), the five production
weighting methods, production fit_two_stage / profile_f_statistics / HC3 / mHK.
Compared with R06's naive LOD substitution (clamped observations treated as uncensored).

The default output is the R07 baseline (profile-F and mHK coverage).  ``--include-hc3``
adds the optional HC3 / HC3+mHK / Bonferroni / Scheffe coverage diagnostics (the R09
calibration study); ``--replicate-start`` and ``--methods`` allow disjoint replicate
blocks and single-method runs without changing the default.

Usage:
    python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 8 --out <dir>
    python validation/research_replication/r07_tobit_lod.py --replicates 100 --replicate-start 100 \
        --include-hc3 --workers 8 --out <dir>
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
    H, L, NAMES, SIGN, _Profile, _adaptive_eb_full, _covariance, _find_endpoint,
    _hc3_factors, _hksj_factor, finite_sample_threshold, fit_two_stage,
    profile_f_statistics, stage_one, weights,
)
from validation.research_replication.r06_validation import (
    LOD_LOG10, M_LIST, REGIMES, SEED, TRUTHS, X, predict,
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


_INTERVAL_BOUND_TOL = 1e-8


def _empty_interval_fields():
    fields = {}
    for name in NAMES:
        fields[f"ci_low_log_{name}"] = np.nan
        fields[f"ci_high_log_{name}"] = np.nan
        fields[f"ci_width_log_{name}"] = np.nan
        fields[f"ci_low_{name}"] = np.nan
        fields[f"ci_high_{name}"] = np.nan
        fields[f"ci_low_at_bound_{name}"] = False
        fields[f"ci_high_at_bound_{name}"] = False
        fields[f"ci_at_bound_{name}"] = False
        fields[f"ci_ok_{name}"] = False
    fields.update({
        "ci_any_at_bound": False,
        "ci_n_at_bound": 0,
        "ci_n_failed": len(NAMES),
        "ci_all_ok": False,
    })
    return fields


def _profile_interval_fields(c, y, w, fit, n):
    """Profile-F 95% intervals per parameter on the log-parameter scale.

    Endpoints are the connected profile component at the finite-sample
    F(1, n-4; 0.95) threshold (the same production machinery used by
    ``analyze``), clipped to the parameter box [L, H].  ``ci_at_bound`` is
    true when either endpoint reaches the box bound without the profile
    crossing the threshold.
    """
    fields = _empty_interval_fields()
    z_best = np.asarray(fit["z"], float)
    sse = float(fit["sse"])
    threshold = finite_sample_threshold(n, 4)
    if threshold is None or not np.isfinite(sse) or sse <= 0:
        return fields
    try:
        cov = _covariance(c, y, w, z_best, sse)
        se_z = np.asarray(cov["se_z"], float)
        h0 = np.where(np.isfinite(se_z), np.maximum(0.5 * se_z, 0.01), 0.01)
    except Exception:
        h0 = np.full(4, 0.01)
    n_ok = 0
    n_at_bound = 0
    for j, name in enumerate(NAMES):
        try:
            rec_lo, rec_hi = {}, {}
            prof = _Profile(c, y, w, j, z_best, sse, n)
            q_lo, lo_bound, _ = _find_endpoint(prof, threshold, -1, float(h0[j]), record=rec_lo)
            q_hi, hi_bound, _ = _find_endpoint(prof, threshold, +1, float(h0[j]), record=rec_hi)
        except Exception:
            continue
        if rec_lo.get("fit_failed") or rec_hi.get("fit_failed"):
            continue
        if not (np.isfinite(q_lo) and np.isfinite(q_hi)):
            continue
        if q_lo <= q_hi:
            lo_log, hi_log = float(q_lo), float(q_hi)
            lo_b, hi_b = bool(lo_bound), bool(hi_bound)
        else:
            lo_log, hi_log = float(q_hi), float(q_lo)
            lo_b, hi_b = bool(hi_bound), bool(lo_bound)
        lo_b = bool(lo_b or abs(lo_log - L[j]) <= _INTERVAL_BOUND_TOL)
        hi_b = bool(hi_b or abs(hi_log - H[j]) <= _INTERVAL_BOUND_TOL)
        width = hi_log - lo_log
        if not (np.isfinite(width) and width >= 0):
            continue
        theta_a = float(np.exp(lo_log) * SIGN[j])
        theta_b = float(np.exp(hi_log) * SIGN[j])
        fields[f"ci_low_log_{name}"] = lo_log
        fields[f"ci_high_log_{name}"] = hi_log
        fields[f"ci_width_log_{name}"] = width
        fields[f"ci_low_{name}"] = min(theta_a, theta_b)
        fields[f"ci_high_{name}"] = max(theta_a, theta_b)
        fields[f"ci_low_at_bound_{name}"] = lo_b
        fields[f"ci_high_at_bound_{name}"] = hi_b
        fields[f"ci_at_bound_{name}"] = bool(lo_b or hi_b)
        fields[f"ci_ok_{name}"] = True
        n_ok += 1
        if lo_b or hi_b:
            n_at_bound += 1
    fields["ci_n_at_bound"] = n_at_bound
    fields["ci_any_at_bound"] = bool(n_at_bound > 0)
    fields["ci_n_failed"] = len(NAMES) - n_ok
    fields["ci_all_ok"] = bool(n_ok == len(NAMES))
    return fields


def _empty_coverage_fields(include_hc3=False):
    fields = {key: np.nan for key in ("coverage_f", "coverage_mhk", "joint_f")}
    if include_hc3:
        fields.update({key: np.nan for key in (
            "coverage_hc3", "coverage_hc3_mhk", "coverage_bonferroni", "coverage_scheffe",
            "joint_mhk", "joint_hc3", "joint_hc3_mhk", "joint_bonferroni", "joint_scheffe",
            "mean_hc3_width_factor", "mean_hc3_mhk_width_factor",
            "bonferroni_width_factor", "scheffe_width_factor",
        )})
        fields.update({f"covered_{kind}_{name}": np.nan
                       for kind in ("f", "hc3", "hc3_mhk") for name in NAMES})
        fields.update({f"F_{name}": np.nan for name in NAMES})
        fields.update({f"hc3_q_{name}": np.nan for name in NAMES})
    return fields


def _invalid_row(scenario, m, i, method, reason, dropped, n, include_hc3,
                 include_intervals=False):
    row = dict(scenario=scenario + 1, m=m, replicate=i, method=method, valid=False,
               reason=reason, dropped_groups=dropped, n_groups=n,
               **_empty_coverage_fields(include_hc3), boundary=np.nan, rel_rmse=np.nan)
    if include_intervals:
        row.update(_empty_interval_fields())
    return row


def trial(task, include_hc3=False):
    scenario, m, i = task[:3]
    methods = task[3] if len(task) > 3 else METHODS
    if len(task) > 4:
        include_hc3 = bool(task[4])
    tobit_se = task[5] if len(task) > 5 else "observed"
    tobit_guard = task[6] if len(task) > 6 else "none"
    sigma_floor = task[7] if len(task) > 7 else 1e-4
    max_censored_fraction = task[8] if len(task) > 8 else 0.8
    rv_threshold = task[9] if len(task) > 9 else 1e-4
    include_intervals = bool(task[10]) if len(task) > 10 else False
    rows, truth, z_true = simulate_lod(scenario, m, i)
    n_groups_total = len({r["group"] for r in rows})
    tobit_opts = {}
    if (tobit_se != "observed" or tobit_guard != "none" or sigma_floor != 1e-4
            or max_censored_fraction != 0.8 or rv_threshold != 1e-4):
        tobit_opts = dict(tobit_se=tobit_se, tobit_guard=tobit_guard, sigma_floor=sigma_floor,
                          max_censored_fraction=max_censored_fraction, rv_threshold=rv_threshold)
    try:
        groups = stage_one(rows, censoring="tobit", on_unbounded="drop", **tobit_opts)
    except ValueError as exc:
        if "at least five" not in str(exc):
            raise
        return [_invalid_row(scenario, m, i, method, "too_few_groups", n_groups_total, 0,
                             include_hc3, include_intervals)
                for method in methods]
    dropped = n_groups_total - len(groups)
    c = np.array([g["concentration"] for g in groups]) if groups else np.array([])
    y = np.array([g["slope"] for g in groups]) if groups else np.array([])
    n = len(y)
    out = []
    if n <= 4:
        for method in methods:
            out.append(_invalid_row(scenario, m, i, method, "too_few_groups", dropped, n,
                                    include_hc3, include_intervals))
        return out
    fcrit = float(f_dist.ppf(0.95, 1, n - 4))
    fcrit_bonferroni = float(f_dist.ppf(1.0 - 0.05 / 4.0, 1, n - 4))
    fcrit_scheffe = float(4.0 * f_dist.ppf(0.95, 4, n - 4))
    for method in methods:
        try:
            if method == "eb-r04":
                w, *_ = _adaptive_eb_full(groups, robust=False)
            elif method == "adaptive-eb":
                w, *_ = _adaptive_eb_full(groups, robust=True)
            else:
                w, _ = weights(groups, method)
        except ValueError:
            out.append(_invalid_row(scenario, m, i, method, "zero_variance", dropped, n,
                                    include_hc3, include_intervals))
            continue
        fit = fit_two_stage(c, y, w)
        if fit is None:
            out.append(_invalid_row(scenario, m, i, method, "fit_failed", dropped, n,
                                    include_hc3, include_intervals))
            continue
        F, ok = profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
        hk = _hksj_factor(c, y, w, fit["z"], fit["sse"])
        est = np.exp(fit["z"]) * SIGN
        cov_f = ok & (F <= fcrit)
        cov_mhk = ok & (F <= max(1.0, hk if np.isfinite(hk) else 1.0) * fcrit)
        boundary = bool(np.any(np.minimum(fit["z"] - L, H - fit["z"]) < 1e-5))
        rec = dict(scenario=scenario + 1, m=m, replicate=i, method=method,
                   valid=bool(ok.all()), reason="", dropped_groups=dropped, n_groups=n,
                   coverage_f=float(cov_f.mean()), coverage_mhk=float(cov_mhk.mean()),
                   joint_f=float(cov_f.all()), boundary=float(boundary),
                   rel_rmse=float(np.sqrt(np.mean(((est - truth) / np.abs(truth)) ** 2))))
        if include_intervals:
            rec.update(_profile_interval_fields(c, y, w, fit, n))
        if include_hc3:
            q_hc3_raw = _hc3_factors(c, y, w, fit["z"], fit["sse"])
            q_hc3 = np.where(np.isfinite(q_hc3_raw), np.maximum(1.0, q_hc3_raw), 1e9)
            mhk_mult = max(1.0, hk if np.isfinite(hk) else 1.0)
            cov_hc3 = ok & (F <= q_hc3 * fcrit)
            cov_hc3_mhk = ok & (F <= np.maximum(q_hc3, mhk_mult) * fcrit)
            cov_bonferroni = ok & (F <= fcrit_bonferroni)
            cov_scheffe = ok & (F <= fcrit_scheffe)
            rec.update(dict(
                coverage_hc3=float(cov_hc3.mean()), coverage_hc3_mhk=float(cov_hc3_mhk.mean()),
                coverage_bonferroni=float(cov_bonferroni.mean()), coverage_scheffe=float(cov_scheffe.mean()),
                joint_mhk=float(cov_mhk.all()), joint_hc3=float(cov_hc3.all()),
                joint_hc3_mhk=float(cov_hc3_mhk.all()), joint_bonferroni=float(cov_bonferroni.all()),
                joint_scheffe=float(cov_scheffe.all()),
                mean_hc3_width_factor=float(np.sqrt(q_hc3).mean()),
                mean_hc3_mhk_width_factor=float(np.sqrt(np.maximum(q_hc3, mhk_mult)).mean()),
                bonferroni_width_factor=float(np.sqrt(fcrit_bonferroni / fcrit)),
                scheffe_width_factor=float(np.sqrt(fcrit_scheffe / fcrit)),
                **{f"covered_f_{name}": bool(cov_f[j]) for j, name in enumerate(NAMES)},
                **{f"covered_hc3_{name}": bool(cov_hc3[j]) for j, name in enumerate(NAMES)},
                **{f"covered_hc3_mhk_{name}": bool(cov_hc3_mhk[j]) for j, name in enumerate(NAMES)},
                **{f"F_{name}": float(F[j]) for j, name in enumerate(NAMES)},
                **{f"hc3_q_{name}": float(q_hc3_raw[j]) for j, name in enumerate(NAMES)},
            ))
        out.append(rec)
    return out


def _tasks(replicates, replicate_start=0, methods=METHODS, include_hc3=False,
           tobit_se="observed", tobit_guard="none", sigma_floor=1e-4,
           max_censored_fraction=0.8, rv_threshold=1e-4, include_intervals=False):
    default = (tobit_se == "observed" and tobit_guard == "none" and sigma_floor == 1e-4
               and max_censored_fraction == 0.8 and rv_threshold == 1e-4)
    if default and not include_intervals:
        return [(s, m, i, tuple(methods), bool(include_hc3))
                for s in range(len(TRUTHS)) for m in M_LIST
                for i in range(replicate_start, replicate_start + replicates)]
    if default:
        return [(s, m, i, tuple(methods), bool(include_hc3), "observed", "none",
                 1e-4, 0.8, 1e-4, True)
                for s in range(len(TRUTHS)) for m in M_LIST
                for i in range(replicate_start, replicate_start + replicates)]
    if include_intervals:
        return [(s, m, i, tuple(methods), bool(include_hc3), tobit_se, tobit_guard,
                 sigma_floor, max_censored_fraction, rv_threshold, True)
                for s in range(len(TRUTHS)) for m in M_LIST
                for i in range(replicate_start, replicate_start + replicates)]
    return [(s, m, i, tuple(methods), bool(include_hc3), tobit_se, tobit_guard,
             sigma_floor, max_censored_fraction, rv_threshold)
            for s in range(len(TRUTHS)) for m in M_LIST
            for i in range(replicate_start, replicate_start + replicates)]


def _bool_matrix(df, cols):
    out = []
    for col in cols:
        s = df[col]
        if s.dtype == bool:
            out.append(s.to_numpy(bool))
        else:
            out.append(s.astype(str).str.strip().str.lower().isin(
                ["true", "1", "1.0", "yes"]).to_numpy(bool))
    return np.column_stack(out)


def _interval_summary(val):
    if len(val) == 0 or "ci_ok_psiMax" not in val.columns:
        return {}
    ok_cols = [f"ci_ok_{name}" for name in NAMES]
    bound_cols = [f"ci_at_bound_{name}" for name in NAMES]
    width_cols = [f"ci_width_log_{name}" for name in NAMES]
    cov_cols = [f"covered_f_{name}" for name in NAMES]
    ok = _bool_matrix(val, ok_cols)
    at_bound = _bool_matrix(val, bound_cols) & ok
    widths = val[width_cols].to_numpy(float)
    n_param = int(ok.sum())
    n_total_param = int(ok.size)
    out = dict(
        n_param_intervals=n_param,
        interval_ok_rate=float(n_param / n_total_param) if n_total_param else None,
        interval_boundary_rate=float(at_bound.sum() / n_param) if n_param else None,
        interval_any_boundary_rate=(float(val["ci_any_at_bound"].astype(bool).mean())
                                    if "ci_any_at_bound" in val.columns else None),
        mean_n_boundary_params=(float(val["ci_n_at_bound"].mean())
                                if "ci_n_at_bound" in val.columns else None),
        median_log_width=float(np.median(widths[ok])) if n_param else None,
        mean_log_width=float(np.mean(widths[ok])) if n_param else None,
    )
    if all(c in val.columns for c in cov_cols):
        covered = _bool_matrix(val, cov_cols)
        out["nonboundary_coverage"] = (float(covered[ok & ~at_bound].mean())
                                       if (ok & ~at_bound).any() else None)
        out["boundary_interval_coverage"] = (float(covered[ok & at_bound].mean())
                                             if (ok & at_bound).any() else None)
    else:
        out["nonboundary_coverage"] = None
        out["boundary_interval_coverage"] = None
    if "ci_all_ok" in val.columns and "ci_any_at_bound" in val.columns:
        ci_all_ok = _bool_matrix(val, ["ci_all_ok"])[:, 0]
        ci_any = _bool_matrix(val, ["ci_any_at_bound"])[:, 0]
        nb_ds = ci_all_ok & ~ci_any
        b_ds = ci_any
        out["nonboundary_dataset_coverage"] = (float(val.loc[nb_ds, "coverage_f"].mean())
                                               if nb_ds.any() else None)
        out["boundary_dataset_coverage"] = (float(val.loc[b_ds, "coverage_f"].mean())
                                            if b_ds.any() else None)
    else:
        out["nonboundary_dataset_coverage"] = None
        out["boundary_dataset_coverage"] = None
    return out


def _summary_rows(d, include_hc3, include_intervals=False):
    summary = []
    for (m, method), grp in d.groupby(["m", "method"], sort=True):
        val = grp[grp.valid]
        row = dict(m=int(m), method=method, n_total=int(len(grp)), n_valid=int(len(val)),
                   valid_rate=float(len(val) / len(grp)),
                   coverage_f=float(val.coverage_f.mean()) if len(val) else None,
                   coverage_mhk=float(val.coverage_mhk.mean()) if len(val) else None)
        if include_hc3:
            row.update(dict(
                coverage_hc3=float(val.coverage_hc3.mean()) if len(val) else None,
                coverage_hc3_mhk=float(val.coverage_hc3_mhk.mean()) if len(val) else None,
                coverage_bonferroni=float(val.coverage_bonferroni.mean()) if len(val) else None,
                coverage_scheffe=float(val.coverage_scheffe.mean()) if len(val) else None,
            ))
        row.update(dict(
            joint_f=float(val.joint_f.mean()) if len(val) else None,
        ))
        if include_hc3:
            row.update(dict(
                joint_mhk=float(val.joint_mhk.mean()) if len(val) else None,
                joint_hc3=float(val.joint_hc3.mean()) if len(val) else None,
                joint_hc3_mhk=float(val.joint_hc3_mhk.mean()) if len(val) else None,
                joint_bonferroni=float(val.joint_bonferroni.mean()) if len(val) else None,
                joint_scheffe=float(val.joint_scheffe.mean()) if len(val) else None,
                mean_hc3_width_factor=float(val.mean_hc3_width_factor.mean()) if len(val) else None,
                mean_hc3_mhk_width_factor=float(val.mean_hc3_mhk_width_factor.mean()) if len(val) else None,
                bonferroni_width_factor=float(val.bonferroni_width_factor.mean()) if len(val) else None,
                scheffe_width_factor=float(val.scheffe_width_factor.mean()) if len(val) else None,
            ))
        row.update(dict(
            boundary_rate=float(grp.boundary.mean()) if len(grp) else None,
            rel_rmse=float(val.rel_rmse.mean()) if len(val) else None,
            mean_dropped_groups=float(grp.dropped_groups.mean()),
        ))
        if include_intervals:
            row.update(_interval_summary(val))
        summary.append(row)
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=20)
    ap.add_argument("--replicate-start", type=int, default=0)
    ap.add_argument("--methods", nargs="+", choices=METHODS, default=list(METHODS))
    ap.add_argument("--include-hc3", action="store_true",
                    help="add HC3 / HC3+mHK / Bonferroni / Scheffe coverage diagnostics")
    ap.add_argument("--include-intervals", action="store_true",
                    help="add per-parameter profile-F 95%% interval endpoints, log widths and "
                         "box-boundary flags (opt-in; default output unchanged)")
    ap.add_argument("--tobit-se", choices=("observed", "sandwich", "hc1", "hc2", "hc3",
                                           "bhhh", "bhhh_hc1", "bhhh_hc3"), default="observed",
                    help="stage-one Tobit standard error (opt-in; default observed)")
    ap.add_argument("--tobit-guard", choices=("none", "drop_sigma_bound", "drop_high_cens",
                                              "drop_maxiter", "drop_degenerate",
                                              "drop_sigma_bound_or_high_cens", "drop_rv",
                                              "drop_rv_or_maxiter", "drop_rv_or_high_cens"),
                    default="none", help="stage-one Tobit degenerate-fit guard (opt-in; default none)")
    ap.add_argument("--sigma-floor", type=float, default=1e-4)
    ap.add_argument("--max-censored-fraction", type=float, default=0.8)
    ap.add_argument("--rv-threshold", type=float, default=1e-4)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tasks = _tasks(a.replicates, a.replicate_start, tuple(a.methods), a.include_hc3,
                   a.tobit_se, a.tobit_guard, a.sigma_floor, a.max_censored_fraction,
                   a.rv_threshold, a.include_intervals)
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
    summary = _summary_rows(d, a.include_hc3, a.include_intervals)
    pd.DataFrame(summary).to_csv(a.out / "r07_tobit_lod_summary.csv", index=False)
    note = ("Same simulate() seed scheme as r06_validation.py lod regime, but censored rows "
            "are marked censoring='left' (raw <= LOD 2.0 log10) and stage_one uses the "
            "optional Tobit likelihood; groups with no finite MLE are dropped via "
            "on_unbounded='drop'.")
    if a.include_hc3:
        note += (" The output evaluates existing profile-F, mHK, HC3, Bonferroni and Scheffe "
                 "thresholds; this is a simulation diagnostic.")
    if a.include_intervals:
        note += (" Per-parameter profile-F 95% interval endpoints (log and natural scale), "
                 "log widths and parameter-box boundary flags are recorded (opt-in).")
    opt_in = (a.tobit_se != "observed" or a.tobit_guard != "none" or a.sigma_floor != 1e-4
              or a.max_censored_fraction != 0.8 or a.rv_threshold != 1e-4)
    if opt_in:
        note += (f" Stage-one Tobit opt-in: se_method={a.tobit_se}, guard={a.tobit_guard}, "
                 f"sigma_floor={a.sigma_floor}, max_censored_fraction={a.max_censored_fraction}, "
                 f"rv_threshold={a.rv_threshold}.")
    payload = dict(kind="ecolab.research.r07_tobit_lod", schemaVersion="1.0.0", seed=SEED,
                   replicates=a.replicates, mList=list(M_LIST), truths=TRUTHS.tolist(),
                   methods=list(a.methods), note=note, summary=summary,
                   elapsed_seconds=round(time.time() - t0, 1))
    if a.replicate_start != 0:
        payload["replicate_start"] = a.replicate_start
    if opt_in:
        payload["tobit_se"] = a.tobit_se
        payload["tobit_guard"] = a.tobit_guard
        payload["sigma_floor"] = a.sigma_floor
        payload["max_censored_fraction"] = a.max_censored_fraction
        payload["rv_threshold"] = a.rv_threshold
    if a.include_intervals:
        payload["include_intervals"] = True
    (a.out / "r07_tobit_lod.json").write_text(json.dumps(payload, indent=2))
    print(pd.DataFrame(summary).to_string(index=False), flush=True)
    print("elapsed", payload["elapsed_seconds"], "s", flush=True)


if __name__ == "__main__":
    main()
