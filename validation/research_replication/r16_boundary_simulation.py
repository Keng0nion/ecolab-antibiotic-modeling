"""R16 boundary-parameter simulation: one-sided threshold intervals and profile shape classes.

Replicates the R06 stage-one design (21 concentrations, m time points, design noise)
and evaluates the opt-in ``boundary_profile_intervals`` and the R16 profile shape
classes on scenarios where a parameter is at or near a box bound:

* ``psiMin_near0``        -- psiMin at the natural upper bound -0.001;
* ``psiMin_near0_inside`` -- psiMin just inside the upper bound (-0.002);
* ``psiMin_near0_inside5``-- psiMin inside the upper bound (-0.005);
* ``psiMin_shallow``      -- shallow curve (kappa 0.5, psiMin -0.4) kept as a
                             practical non-identifiability example; the 20-replicate
                             pilot had 0/20 boundary hits, so it is not a
                             boundary-coverage scenario;
* ``psiMin_shallow2``     -- second shallow curve (psiMax 0.2, zMIC 2.0) whose
                             psiMin profile hits the natural lower bound -20 in
                             some replicates while the truth is -0.4;
* ``kappa_8``             -- kappa at the natural upper bound 8;
* ``kappa_7``             -- kappa just inside the natural upper bound 8;
* ``kappa_5``             -- kappa inside the natural upper bound 8 (5.0), a
                             control for kappa; with ``_NEAR_BOUND_TOL = 0.5``
                             most replicates are classified ``near_bound``;
* ``interior``            -- interior control (all four parameters away from bounds).

Reported quantities per scenario and parameter:

* ``box_constrained`` hit rate and side, plus ``boundary_status`` counts
  (interior, near_bound, at_bound);
* coverage of the two-sided 95% profile interval and of the one-sided boundary
  interval, conditional on ``box_constrained`` and overall, split by
  ``truth_at_bound`` (coverage 1 by construction) and truth inside the box
  (the calibration group);
* median interval width and one-sided / two-sided width ratio (natural and log
  scale), including the ratio restricted to ``one_sided_boundary`` rows;
* the interior-control ``applicable=False`` rate and the coverage obtained by
  misusing the one-sided threshold as a two-sided interval (delta-NLL at truth
  <= one-sided threshold, expected ~0.90);
* mismatch counts between interval coverage and delta-NLL-at-truth coverage
  (profile continuation local-minimum diagnostics);
* counts of ``shape_class`` (two_sided, one_sided_boundary, one_sided_open,
  flat, multi_root, fit_failed, exact_fit, not_assessed) and
  ``non_identifiability`` (none, practical, structural_candidate, fit_failed,
  exact_fit, not_assessed).

Usage:
    python validation/research_replication/r16_boundary_simulation.py
        [--replicates 100] [--m 8] [--out DIR] [--workers 2] [--seed 20261227]
        [--scenarios ...]
    python validation/research_replication/r16_boundary_simulation.py
        --merge-json DIR1/r16_boundary_simulation.json DIR2/... --out DIR
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

_ROOT = Path(__file__).resolve().parents[2]
_HERE = Path(__file__).resolve().parent
for _p in (str(_ROOT), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
from scipy import __version__ as scipy_version
from scipy.stats import f as f_dist

from validation.models.profile import finite_sample_threshold
from validation.models.two_stage_regoes import (
    H, L, NAMES, SIGN, analyze, predict, profile_f_statistics,
)

SEED = 20261227
M_DEFAULT = 8
X = np.r_[0, np.geomspace(.03, 30, 20)]
REL = np.tile([.5, 1., 2.], 7)

SHAPE_CLASSES = (
    "two_sided", "one_sided_boundary", "one_sided_open", "flat",
    "multi_root", "fit_failed", "exact_fit", "not_assessed",
)
NON_IDENTIFIABILITY = (
    "none", "practical", "structural_candidate", "fit_failed",
    "exact_fit", "not_assessed",
)
SCENARIOS = {
    "psiMin_near0": [0.8, -0.001, 1.5, 1.0],
    "psiMin_near0_inside": [0.8, -0.002, 1.5, 1.0],
    "psiMin_near0_inside5": [0.8, -0.005, 1.5, 1.0],
    "psiMin_shallow": [0.8, -0.4, 0.5, 1.0],
    "psiMin_shallow2": [0.2, -0.4, 0.5, 2.0],
    "kappa_8": [0.8, -1.5, 8.0, 1.0],
    "kappa_7": [0.8, -1.5, 7.0, 1.0],
    "kappa_5": [0.8, -1.5, 5.0, 1.0],
    "interior": [0.8, -1.5, 1.5, 1.0],
}
SCENARIO_NAMES = tuple(SCENARIOS)


def _finite(x):
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _json_safe(obj):
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return _finite(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, float):
        return _finite(obj)
    return obj


def simulate(truth, m, i, scenario_index, seed=SEED):
    """Return rows for one synthetic data set (R06 design noise, 21 concentrations)."""
    truth = np.asarray(truth, float)
    z_true = np.log(np.abs(truth))
    t = np.linspace(0, 1, m)
    tc = t - t.mean()
    sxx = tc @ tc
    rng = np.random.default_rng(np.random.SeedSequence([seed, scenario_index, m, i]))
    mu = predict(X, z_true)
    noise_sd = 0.08 * REL * np.sqrt(sxx)
    eps = rng.normal(size=(len(X), m))
    raw = 2.0 + mu[:, None] * t + eps * noise_sd[:, None]
    rows = []
    for g in range(len(X)):
        for k in range(m):
            rows.append({
                "group": str(g),
                "concentration_mg_l": float(X[g]),
                "time_h": float(t[k]),
                "log10_cfu_ml": float(raw[g, k]),
                "censoring": "none",
            })
    return rows


def _truth_delta_nll(res, truth):
    """Profile delta-NLL at the truth for each parameter (via profile_f_statistics)."""
    groups = res.get("groups") or []
    if not groups:
        return [None] * 4
    c = np.array([g["concentration"] for g in groups], float)
    y = np.array([g["slope"] for g in groups], float)
    w = np.sqrt(np.asarray(res["weights"], float))
    params = res.get("parameters") or {}
    if any(params.get(n) is None for n in NAMES):
        return [None] * 4
    z_best = np.log(np.abs(np.asarray([params[n] for n in NAMES], float)))
    sse_best = float(res["sse"])
    z_true = np.log(np.abs(np.asarray(truth, float)))
    n = len(y)
    df = n - 4
    if df <= 0 or sse_best <= 0:
        return [None] * 4
    F, ok = profile_f_statistics(c, y, w, z_best, sse_best, z_true)
    out = []
    for j in range(4):
        if ok[j] and np.isfinite(F[j]):
            out.append(float(0.5 * n * math.log1p(max(float(F[j]), 0.0) / df)))
        else:
            out.append(None)
    return out


def _log_width(low, high):
    if low is None or high is None:
        return None
    if not (math.isfinite(low) and math.isfinite(high)) or low == 0 or high == 0:
        return None
    return abs(math.log(abs(high)) - math.log(abs(low)))


def _covered(truth, low, high):
    """Interval coverage with a tiny relative tolerance for bound round-off."""
    if low is None or high is None:
        return None
    tol = 1e-9 * max(1.0, abs(truth), abs(low), abs(high))
    return bool(low - tol <= truth <= high + tol)


def _truth_bound_info(truth, j):
    """Natural-box status of the truth for parameter ``j``."""
    z_true = math.log(abs(float(truth)))
    dist = min(z_true - float(L[j]), float(H[j]) - z_true)
    if dist < 1e-5:
        status = "at_bound"
    elif dist <= 0.5:
        status = "near_bound"
    else:
        status = "interior"
    log_side = "lower" if (z_true - float(L[j])) <= (float(H[j]) - z_true) else "upper"
    if SIGN[j] > 0:
        side = log_side
    else:
        side = "upper" if log_side == "lower" else "lower"
    return status, side, float(dist)


def _extract(res, truth, scenario, replicate, m):
    """Flatten one analyze() result into per-parameter rows."""
    n = len(X)
    df = n - 4
    threshold_two = _finite(res.get("delta_nll_threshold"))
    if threshold_two is None:
        threshold_two = finite_sample_threshold(n, 4, 0.95)
    threshold_one_default = float(0.5 * n * math.log1p(f_dist.ppf(0.90, 1, df) / df))
    bpi_all = res.get("boundary_profile_intervals") or {}
    pd_all = (res.get("profile_diagnostics") or {}).get("parameters") or {}
    delta_truth = _truth_delta_nll(res, truth)
    box = res.get("box_constrained") or {}
    status = res.get("status")
    grid_consistent = status == "GRID_CONSISTENT"
    rows = []
    for j, name in enumerate(NAMES):
        truth_j = float(truth[j])
        truth_status, truth_side, truth_dist = _truth_bound_info(truth_j, j)
        est = _finite((res.get("parameters") or {}).get(name))
        two = (res.get("profile_intervals") or {}).get(name) or {}
        two_low, two_high = _finite(two.get("low")), _finite(two.get("high"))
        bpi = bpi_all.get(name) or {}
        pd = pd_all.get(name) or {}
        one_low, one_high = _finite(bpi.get("low")), _finite(bpi.get("high"))
        applicable = bool(bpi.get("applicable", False))
        threshold_one = _finite(bpi.get("threshold"))
        if threshold_one is None:
            threshold_one = threshold_one_default
        covered_two = _covered(truth_j, two_low, two_high)
        covered_one = _covered(truth_j, one_low, one_high)
        covered_procedure = covered_one if applicable else covered_two
        d_truth = delta_truth[j]
        if grid_consistent and d_truth is not None:
            covered_two_F = bool(d_truth <= threshold_two)
            covered_one_F = bool(d_truth <= threshold_one)
        else:
            covered_two_F = None
            covered_one_F = None
        width_two = (two_high - two_low) if (two_low is not None and two_high is not None) else None
        width_one = (one_high - one_low) if (one_low is not None and one_high is not None) else None
        log_width_two = _log_width(two_low, two_high)
        log_width_one = _log_width(one_low, one_high)
        width_ratio = (width_one / width_two) if (width_one is not None and width_two and width_two > 0) else None
        log_width_ratio = (log_width_one / log_width_two) if (log_width_one is not None and log_width_two and log_width_two > 0) else None
        shape_class = pd.get("shape_class")
        if shape_class not in SHAPE_CLASSES:
            shape_class = "not_assessed"
        non_ident = pd.get("non_identifiability")
        if non_ident not in NON_IDENTIFIABILITY:
            non_ident = "not_assessed"
        rows.append({
            "scenario": scenario,
            "replicate": int(replicate),
            "m": int(m),
            "status": status,
            "parameter": name,
            "truth": truth_j,
            "truth_at_bound": truth_status == "at_bound",
            "truth_bound_side": truth_side,
            "truth_log_distance": truth_dist,
            "estimate": est,
            "box_constrained": bool(name in box),
            "box_side": box.get(name),
            "boundary_status": bpi.get("boundary_status"),
            "applicable": applicable,
            "shape_class": shape_class,
            "non_identifiability": non_ident,
            "classification": pd.get("classification"),
            "multi_root": pd.get("multi_root"),
            "flat": pd.get("flat"),
            "one_sided_crossing": pd.get("one_sided_crossing"),
            "two_sided_crossing": pd.get("two_sided_crossing"),
            "boundary_side": pd.get("boundary_side"),
            "one_sided_interval_eligible": pd.get("one_sided_interval_eligible"),
            "one_sided": bpi.get("one_sided"),
            "side": bpi.get("side"),
            "bound_side": bpi.get("bound_side"),
            "low_at_bound": bpi.get("low_at_bound"),
            "high_at_bound": bpi.get("high_at_bound"),
            "open_lower": pd.get("open_lower"),
            "open_upper": pd.get("open_upper"),
            "delta_nll_at_lower_bound": _finite(pd.get("delta_nll_at_lower_bound")),
            "delta_nll_at_upper_bound": _finite(pd.get("delta_nll_at_upper_bound")),
            "two_low": two_low,
            "two_high": two_high,
            "covered_two": covered_two,
            "width_two": width_two,
            "log_width_two": log_width_two,
            "one_low": one_low,
            "one_high": one_high,
            "covered_one": covered_one,
            "width_one": width_one,
            "log_width_one": log_width_one,
            "width_ratio": width_ratio,
            "log_width_ratio": log_width_ratio,
            "covered_procedure": covered_procedure,
            "delta_nll_truth": d_truth,
            "covered_two_F": covered_two_F,
            "covered_one_F": covered_one_F,
            "threshold_two": threshold_two,
            "threshold_one": threshold_one,
            "threshold_lr": _finite(bpi.get("threshold_lr")),
            "threshold_chi2": _finite(bpi.get("threshold_chi2")),
            "threshold_chi2_lr": _finite(bpi.get("threshold_chi2_lr")),
            "threshold_type": bpi.get("threshold_type"),
            "two_sided_threshold": _finite(bpi.get("two_sided_threshold")),
            "two_sided_low": _finite(bpi.get("two_sided_low")),
            "two_sided_high": _finite(bpi.get("two_sided_high")),
            "api_width_ratio": _finite(bpi.get("width_ratio")),
            "method": bpi.get("method"),
        })
    return rows


def _error_rows(scenario, replicate, m, truth, error):
    rows = []
    for j, name in enumerate(NAMES):
        truth_status, truth_side, truth_dist = _truth_bound_info(truth[j], j)
        rows.append({
            "scenario": scenario, "replicate": int(replicate), "m": int(m),
            "status": "error", "parameter": name, "truth": float(truth[j]),
            "truth_at_bound": truth_status == "at_bound",
            "truth_bound_side": truth_side, "truth_log_distance": truth_dist,
            "estimate": None, "box_constrained": False, "box_side": None,
            "boundary_status": None, "applicable": False,
            "shape_class": "not_assessed", "non_identifiability": "not_assessed",
            "classification": "not_assessed", "multi_root": None, "flat": None,
            "one_sided_crossing": None, "two_sided_crossing": None,
            "boundary_side": None, "one_sided_interval_eligible": None,
            "one_sided": None, "side": None, "bound_side": None,
            "low_at_bound": None, "high_at_bound": None,
            "open_lower": None, "open_upper": None,
            "delta_nll_at_lower_bound": None, "delta_nll_at_upper_bound": None,
            "two_low": None, "two_high": None, "covered_two": None,
            "width_two": None, "log_width_two": None,
            "one_low": None, "one_high": None, "covered_one": None,
            "width_one": None, "log_width_one": None,
            "width_ratio": None, "log_width_ratio": None,
            "covered_procedure": None, "delta_nll_truth": None,
            "covered_two_F": None, "covered_one_F": None,
            "threshold_two": None, "threshold_one": None,
            "threshold_lr": None, "threshold_chi2": None, "threshold_chi2_lr": None,
            "threshold_type": None, "two_sided_threshold": None,
            "two_sided_low": None, "two_sided_high": None,
            "api_width_ratio": None, "method": None, "error": str(error),
        })
    return rows


def _trial(task):
    scenario, scenario_index, replicate, m, seed = task
    truth = SCENARIOS[scenario]
    t0 = time.time()
    try:
        rows = simulate(truth, m, replicate, scenario_index, seed)
        res = analyze(rows, "OLS", diagnostics=True, boundary_intervals=True)
        out = _extract(res, truth, scenario, replicate, m)
        return out, time.time() - t0, None
    except Exception as exc:  # noqa: BLE001 - record per-replicate failure
        return _error_rows(scenario, replicate, m, truth, exc), time.time() - t0, str(exc)


def _mean(values):
    vals = [v for v in values if v is not None]
    return float(np.mean(vals)) if vals else None


def _median(values):
    vals = [v for v in values if v is not None]
    return float(np.median(vals)) if vals else None


def _counts(values, categories):
    c = Counter(values)
    return {k: int(c.get(k, 0)) for k in categories}


def _wilson(k, n, z=1.959963984540054):
    """Wilson score 95% interval for a binomial proportion."""
    if n <= 0:
        return None
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return [max(0.0, center - half), min(1.0, center + half)]


def _cov_block(prefix, rows, field):
    vals = [r[field] for r in rows if r.get(field) is not None]
    n = len(vals)
    if n == 0:
        return {prefix: None, prefix + "_k": 0, prefix + "_n": 0, prefix + "_ci95": None}
    k = sum(1 for v in vals if v)
    return {prefix: k / n, prefix + "_k": k, prefix + "_n": n, prefix + "_ci95": _wilson(k, n)}


def _row_truth_at_bound(r):
    if "truth_at_bound" in r:
        return bool(r["truth_at_bound"])
    try:
        j = NAMES.index(r["parameter"])
        return _truth_bound_info(r["truth"], j)[0] == "at_bound"
    except Exception:
        return False


def _summary_fields(grp, include_scope=None):
    n = len(grp)
    valid = [r for r in grp if r.get("status") != "error"]
    n_valid = len(valid)
    bc = [r for r in valid if r.get("box_constrained")]
    app = [r for r in valid if r.get("applicable")]
    eligible = [r for r in bc if r.get("one_sided_interval_eligible")]
    one_sided_boundary_rows = [r for r in bc if r.get("shape_class") == "one_sided_boundary"]
    interior = [r for r in valid if r.get("boundary_status") == "interior"]
    non_applicable = [r for r in valid if not r.get("applicable")]
    truth_at_bound = [r for r in valid if _row_truth_at_bound(r)]
    truth_inside_bc = [r for r in bc if not _row_truth_at_bound(r)]
    truth_inside_bc_eligible = [r for r in truth_inside_bc if r.get("one_sided_interval_eligible")]
    truth_inside_bc_applicable = [r for r in truth_inside_bc if r.get("applicable")]
    truth_inside_not_bc = [r for r in valid if (not _row_truth_at_bound(r)) and (not r.get("box_constrained"))]
    out = {}
    if include_scope is not None:
        out["scope"] = include_scope
    out.update({
        "n": n,
        "n_valid": n_valid,
        "status_counts": dict(Counter(r.get("status") for r in grp)),
        "box_constrained_count": len(bc),
        "n_box_constrained": len(bc),
        "box_constrained_rate": len(bc) / n_valid if n_valid else None,
        "box_constrained_ci95": _wilson(len(bc), n_valid),
        "box_side_counts": dict(Counter(r.get("box_side") for r in bc)),
        "boundary_status_counts": dict(Counter(r.get("boundary_status") for r in valid)),
        "applicable_count": len(app),
        "n_applicable": len(app),
        "applicable_rate": len(app) / n_valid if n_valid else None,
        "applicable_ci95": _wilson(len(app), n_valid),
        "one_sided_interval_eligible_count": len(eligible),
        "one_sided_boundary_count": len(one_sided_boundary_rows),
        "truth_at_bound_count": len(truth_at_bound),
        "truth_inside_box_constrained_count": len(truth_inside_bc),
        "truth_inside_box_constrained_eligible_count": len(truth_inside_bc_eligible),
        "truth_inside_box_constrained_applicable_count": len(truth_inside_bc_applicable),
    })
    out.update(_cov_block("coverage_two_sided_all", valid, "covered_two"))
    out.update(_cov_block("coverage_two_sided_box_constrained", bc, "covered_two"))
    out.update(_cov_block("coverage_two_sided_box_constrained_F", bc, "covered_two_F"))
    out.update(_cov_block("coverage_one_sided_box_constrained", [r for r in bc if r.get("applicable")], "covered_one"))
    out.update(_cov_block("coverage_one_sided_box_constrained_eligible", eligible, "covered_one"))
    out.update(_cov_block("coverage_one_sided_box_constrained_any", bc, "covered_one"))
    out.update(_cov_block("coverage_one_sided_all_applicable", app, "covered_one"))
    out.update(_cov_block("coverage_one_sided_all_any", valid, "covered_one"))
    out.update(_cov_block("coverage_procedure_all", valid, "covered_procedure"))
    out.update(_cov_block("coverage_procedure_box_constrained", bc, "covered_procedure"))
    out.update(_cov_block("coverage_two_sided_truth_at_bound", truth_at_bound, "covered_two"))
    out.update(_cov_block("coverage_one_sided_truth_at_bound", truth_at_bound, "covered_one"))
    out.update(_cov_block("coverage_two_sided_truth_inside_bc", truth_inside_bc, "covered_two"))
    out.update(_cov_block("coverage_one_sided_truth_inside_bc", truth_inside_bc, "covered_one"))
    out.update(_cov_block("coverage_two_sided_truth_inside_bc_eligible", truth_inside_bc_eligible, "covered_two"))
    out.update(_cov_block("coverage_one_sided_truth_inside_bc_eligible", truth_inside_bc_eligible, "covered_one"))
    out.update(_cov_block("coverage_two_sided_truth_inside_bc_applicable", truth_inside_bc_applicable, "covered_two"))
    out.update(_cov_block("coverage_one_sided_truth_inside_bc_applicable", truth_inside_bc_applicable, "covered_one"))
    out.update(_cov_block("coverage_two_sided_truth_inside_not_bc", truth_inside_not_bc, "covered_two"))
    out.update(_cov_block("coverage_two_sided_F_all", valid, "covered_two_F"))
    out.update(_cov_block("coverage_one_sided_F_all", valid, "covered_one_F"))
    out.update(_cov_block("coverage_two_sided_F_interior", interior, "covered_two_F"))
    out.update(_cov_block("coverage_one_sided_F_interior", interior, "covered_one_F"))
    out.update(_cov_block("coverage_one_sided_F_non_applicable", non_applicable, "covered_one_F"))
    out.update(_cov_block("coverage_one_sided_F_box_constrained", bc, "covered_one_F"))
    out.update({
        "mismatch_two_sided": int(sum(1 for r in valid if r.get("covered_two_F") is not None
                                      and r.get("covered_two") is not None
                                      and bool(r["covered_two"]) != bool(r["covered_two_F"]))),
        "mismatch_one_sided": int(sum(1 for r in valid if r.get("covered_one_F") is not None
                                      and r.get("covered_one") is not None
                                      and bool(r["covered_one"]) != bool(r["covered_one_F"]))),
        "median_width_two_sided": _median(r.get("width_two") for r in valid),
        "median_width_one_sided": _median(r.get("width_one") for r in app),
        "median_width_ratio": _median(r.get("width_ratio") for r in app),
        "median_width_ratio_one_sided_boundary": _median(
            r.get("width_ratio") for r in one_sided_boundary_rows),
        "median_width_ratio_eligible": _median(
            r.get("width_ratio") for r in eligible),
        "median_width_ratio_non_multi_root": _median(
            r.get("width_ratio") for r in app if r.get("shape_class") != "multi_root"),
        "median_width_ratio_by_shape": {
            k: _median(r.get("width_ratio") for r in app if r.get("shape_class") == k)
            for k in SHAPE_CLASSES
            if any(r.get("shape_class") == k and r.get("width_ratio") is not None for r in app)
        },
        "median_log_width_two_sided": _median(r.get("log_width_two") for r in valid),
        "median_log_width_one_sided": _median(r.get("log_width_one") for r in app),
        "median_log_width_ratio": _median(r.get("log_width_ratio") for r in app),
        "median_log_width_ratio_one_sided_boundary": _median(
            r.get("log_width_ratio") for r in one_sided_boundary_rows),
        "median_log_width_ratio_eligible": _median(
            r.get("log_width_ratio") for r in eligible),
        "median_delta_nll_truth": _median(r.get("delta_nll_truth") for r in valid),
        "median_estimate": _median(r.get("estimate") for r in valid),
        "bias": _mean((r["estimate"] - r["truth"]) for r in valid if r.get("estimate") is not None),
        "shape_class_counts": _counts((r.get("shape_class") for r in valid), SHAPE_CLASSES),
        "non_identifiability_counts": _counts((r.get("non_identifiability") for r in valid), NON_IDENTIFIABILITY),
        "classification_counts": dict(Counter(r.get("classification") for r in valid)),
        "multi_root_count": int(sum(1 for r in valid if r.get("multi_root"))),
        "flat_count": int(sum(1 for r in valid if r.get("flat"))),
        "one_sided_crossing_count": int(sum(1 for r in valid if r.get("one_sided_crossing"))),
        "two_sided_crossing_count": int(sum(1 for r in valid if r.get("two_sided_crossing"))),
    })
    return out


def _aggregate(rows):
    """Aggregate per-replicate rows by (scenario, parameter)."""
    groups = {}
    for r in rows:
        groups.setdefault((r["scenario"], r["parameter"]), []).append(r)
    out = []
    for (scenario, parameter), grp in sorted(groups.items()):
        entry = {"scenario": scenario, "parameter": parameter}
        entry.update(_summary_fields(grp))
        out.append(entry)
    return out


def _aggregate_scope(rows, key_fn):
    groups = {}
    for r in rows:
        groups.setdefault(key_fn(r), []).append(r)
    out = []
    for key, grp in sorted(groups.items()):
        out.append(_summary_fields(grp, include_scope=key))
    return out


def _write_csv(path, rows, fieldnames=None):
    if not rows:
        return
    if fieldnames is None:
        fieldnames = []
        seen = set()
        for r in rows:
            for k in r:
                if k not in seen:
                    seen.add(k)
                    fieldnames.append(k)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
                        for k, v in r.items()})


def _fmt(x, digits=3):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{digits}f}"
    return str(x)


def _fmt_ci(rate, ci):
    if rate is None:
        return "—"
    if ci is None:
        return f"{rate:.3f}"
    return f"{rate:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"


def _fmt_kn_ci(rate, k, n, ci):
    if rate is None or not n:
        return "—"
    if ci is None:
        return f"{k}/{n} {rate:.3f}"
    return f"{k}/{n} {rate:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"


def _write_markdown(path, payload):
    lines = []
    lines.append("# R16 boundary-parameter simulation")
    lines.append("")
    lines.append(f"- seed: `{payload['seed']}`, m: `{payload['m']}`, replicates: `{payload['replicates']}`, workers: `{payload.get('workers')}`")
    lines.append("- scenarios: " + ", ".join(f"`{s}`" for s in payload.get("scenarios", {})))
    lines.append(f"- elapsed: {payload['elapsed_seconds']} s; errors: {payload.get('n_errors', 0)}")
    if payload.get("command"):
        lines.append(f"- command: `{' '.join(payload['command'])}`")
    if payload.get("git_commit"):
        lines.append(f"- git commit: `{payload['git_commit']}` (dirty: `{payload.get('git_dirty')}`)")
    lines.append(f"- thresholds (n={payload.get('n_concentrations', 21)}, df={payload.get('df', 17)}): two-sided delta-NLL `{payload['thresholds']['two_sided']:.5f}`, "
                 f"one-sided delta-NLL `{payload['thresholds']['one_sided']:.5f}`, "
                 f"one-sided LR `{payload['thresholds']['one_sided_lr']:.5f}`, "
                 f"asymptotic one-sided delta-NLL `{payload['thresholds']['asymptotic_one_sided']:.5f}`")
    lines.append("")
    lines.append("## Overall shape_class counts")
    lines.append("")
    lines.append("| shape_class | count |")
    lines.append("| --- | ---: |")
    for k in SHAPE_CLASSES:
        lines.append(f"| {k} | {payload['summary']['shape_class_counts'].get(k, 0)} |")
    lines.append("")
    lines.append("## Overall non_identifiability counts")
    lines.append("")
    lines.append("| non_identifiability | count |")
    lines.append("| --- | ---: |")
    for k in NON_IDENTIFIABILITY:
        lines.append(f"| {k} | {payload['summary']['non_identifiability_counts'].get(k, 0)} |")
    lines.append("")
    lines.append("## Key caveats")
    lines.append("")
    lines.append("- Truth at the boundary (`psiMin_near0` psiMin, `kappa_8` kappa): the one-sided interval includes the box bound, so coverage conditional on `box_constrained` is 1 by construction; these rows inform width ratio and shape classes, not coverage calibration. Other parameters in those scenarios (for example `psiMin_near0` kappa and zMIC) have truth inside the box and are calibration rows.")
    lines.append("- Coverage calibration is read from rows where the truth is inside the box but the MLE hits or approaches a bound (`psiMin_near0_inside`, `psiMin_near0_inside5`, `psiMin_shallow2`, `kappa_7`, and the non-boundary parameters of `psiMin_near0` and `kappa_8`). The one-sided threshold may under-cover relative to the two-sided 95% interval; the full run reports Wilson CIs and does not claim observed under-coverage from the small pilot.")
    lines.append("- `psiMin_shallow` (0/20 boundary hits in the 20-replicate pilot) is kept as a practical non-identifiability example (`one_sided_open` / `practical`), not as a boundary-coverage scenario; `psiMin_shallow2` is the lower-bound -20 example (20% hit rate in the pilot).")
    lines.append("- `shape_class` is defined on the R10 two-sided profile threshold (2.44202 at n=21); the one-sided boundary interval uses the R16 one-sided threshold (1.72021).")
    lines.append("- `_NEAR_BOUND_TOL = 0.5` in log distance: `kappa_5` (log distance 0.470 to the upper bound 8) is mostly `near_bound`, not `interior`; `interior` is the only interior control.")
    lines.append("- `misuse one` is the delta-NLL-at-truth comparison (`delta_nll_truth <= threshold_one`), not actual one-sided interval coverage; for the interior control it should be ~0.90 rather than 0.95. `cov one (bc)` is actual interval coverage for `applicable` rows; `cov one (bc eligible)` restricts to `shape_class == one_sided_boundary`.")
    lines.append("- `mismatch two` and `mismatch one` count rows where interval coverage differs from delta-NLL-at-truth coverage; mismatches indicate that the profile continuation/endpoint search did not find the same minimum as the multi-start restricted fit at the truth (R10 profile continuation limitation), not a change to the default path.")
    lines.append("- Scope: OLS, m=8, design noise, 21 concentrations; conclusions do not extend to WLS, adaptive-eb, other m, heteroscedasticity, outliers or censoring.")
    lines.append("")
    lines.append("## Scenario x parameter summary")
    lines.append("")
    lines.append("| scenario | parameter | n | bc rate (k/n) [95% CI] | applicable (k/n) [95% CI] | cov two (all) | cov two (bc) k/n [95% CI] | cov one (bc) k/n [95% CI] | cov one (bc eligible) k/n [95% CI] | cov proc (all) | misuse one (all, delta-NLL) | misuse one (interior only, delta-NLL) k/n [95% CI] | width ratio (applicable) | width ratio (one_sided_boundary) | log width ratio | mismatch two | mismatch one |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in payload["summary_by_scenario_parameter"]:
        lines.append("| {scenario} | {parameter} | {n} | {bc} | {app} | {c2} | {c2bc} | {c1bc} | {c1el} | {cp} | {m1} | {m1i} | {wr} | {wrb} | {lwr} | {mm2} | {mm1} |".format(
            scenario=r["scenario"], parameter=r["parameter"], n=r["n"],
            bc=_fmt_kn_ci(r["box_constrained_rate"], r["box_constrained_count"], r["n_valid"], r["box_constrained_ci95"]),
            app=_fmt_kn_ci(r["applicable_rate"], r["applicable_count"], r["n_valid"], r["applicable_ci95"]),
            c2=_fmt(r["coverage_two_sided_all"]),
            c2bc=_fmt_kn_ci(r["coverage_two_sided_box_constrained"], r["coverage_two_sided_box_constrained_k"],
                            r["coverage_two_sided_box_constrained_n"], r["coverage_two_sided_box_constrained_ci95"]),
            c1bc=_fmt_kn_ci(r["coverage_one_sided_box_constrained"], r["coverage_one_sided_box_constrained_k"],
                            r["coverage_one_sided_box_constrained_n"], r["coverage_one_sided_box_constrained_ci95"]),
            c1el=_fmt_kn_ci(r["coverage_one_sided_box_constrained_eligible"], r["coverage_one_sided_box_constrained_eligible_k"],
                            r["coverage_one_sided_box_constrained_eligible_n"], r["coverage_one_sided_box_constrained_eligible_ci95"]),
            cp=_fmt(r["coverage_procedure_all"]),
            m1=_fmt(r["coverage_one_sided_F_all"]),
            m1i=_fmt_kn_ci(r["coverage_one_sided_F_interior"], r["coverage_one_sided_F_interior_k"],
                           r["coverage_one_sided_F_interior_n"], r["coverage_one_sided_F_interior_ci95"]),
            wr=_fmt(r["median_width_ratio"]),
            wrb=_fmt(r["median_width_ratio_one_sided_boundary"]),
            lwr=_fmt(r["median_log_width_ratio"]),
            mm2=r["mismatch_two_sided"], mm1=r["mismatch_one_sided"]))
    lines.append("")
    lines.append("## Truth-at-bound vs truth-inside calibration")
    lines.append("")
    lines.append("| scenario | parameter | truth at bound n | cov two (truth at bound) k/n [95% CI] | cov one (truth at bound) k/n [95% CI] | truth inside & bc n | cov two (inside bc) k/n [95% CI] | cov one (inside bc) k/n [95% CI] | inside bc eligible n | cov one (inside bc eligible) k/n [95% CI] | inside bc applicable n | cov one (inside bc applicable) k/n [95% CI] | truth inside & not bc n | cov two (inside not bc) k/n [95% CI] |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in payload["summary_by_scenario_parameter"]:
        lines.append("| {scenario} | {parameter} | {ntb} | {c2tb} | {c1tb} | {nib} | {c2ib} | {c1ib} | {nibe} | {c1ibe} | {niba} | {c1iba} | {nin} | {c2in} |".format(
            scenario=r["scenario"], parameter=r["parameter"],
            ntb=r["truth_at_bound_count"],
            c2tb=_fmt_kn_ci(r["coverage_two_sided_truth_at_bound"], r["coverage_two_sided_truth_at_bound_k"],
                            r["coverage_two_sided_truth_at_bound_n"], r["coverage_two_sided_truth_at_bound_ci95"]),
            c1tb=_fmt_kn_ci(r["coverage_one_sided_truth_at_bound"], r["coverage_one_sided_truth_at_bound_k"],
                            r["coverage_one_sided_truth_at_bound_n"], r["coverage_one_sided_truth_at_bound_ci95"]),
            nib=r["truth_inside_box_constrained_count"],
            c2ib=_fmt_kn_ci(r["coverage_two_sided_truth_inside_bc"], r["coverage_two_sided_truth_inside_bc_k"],
                            r["coverage_two_sided_truth_inside_bc_n"], r["coverage_two_sided_truth_inside_bc_ci95"]),
            c1ib=_fmt_kn_ci(r["coverage_one_sided_truth_inside_bc"], r["coverage_one_sided_truth_inside_bc_k"],
                            r["coverage_one_sided_truth_inside_bc_n"], r["coverage_one_sided_truth_inside_bc_ci95"]),
            nibe=r["truth_inside_box_constrained_eligible_count"],
            c1ibe=_fmt_kn_ci(r["coverage_one_sided_truth_inside_bc_eligible"], r["coverage_one_sided_truth_inside_bc_eligible_k"],
                             r["coverage_one_sided_truth_inside_bc_eligible_n"], r["coverage_one_sided_truth_inside_bc_eligible_ci95"]),
            niba=r["truth_inside_box_constrained_applicable_count"],
            c1iba=_fmt_kn_ci(r["coverage_one_sided_truth_inside_bc_applicable"], r["coverage_one_sided_truth_inside_bc_applicable_k"],
                             r["coverage_one_sided_truth_inside_bc_applicable_n"], r["coverage_one_sided_truth_inside_bc_applicable_ci95"]),
            nin=r["coverage_two_sided_truth_inside_not_bc_n"],
            c2in=_fmt_kn_ci(r["coverage_two_sided_truth_inside_not_bc"], r["coverage_two_sided_truth_inside_not_bc_k"],
                            r["coverage_two_sided_truth_inside_not_bc_n"], r["coverage_two_sided_truth_inside_not_bc_ci95"])))
    lines.append("")
    lines.append("## Boundary status and box side counts")
    lines.append("")
    lines.append("| scenario | parameter | interior | near_bound | at_bound | box lower | box upper |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for r in payload["summary_by_scenario_parameter"]:
        bsc = r["boundary_status_counts"]
        bxc = r["box_side_counts"]
        lines.append(f"| {r['scenario']} | {r['parameter']} | {bsc.get('interior', 0)} | {bsc.get('near_bound', 0)} | {bsc.get('at_bound', 0)} | {bxc.get('lower', 0)} | {bxc.get('upper', 0)} |")
    lines.append("")
    lines.append("## Scenario x parameter shape_class counts")
    lines.append("")
    lines.append("| scenario | parameter | " + " | ".join(SHAPE_CLASSES) + " |")
    lines.append("| --- | --- | " + " | ".join("---:" for _ in SHAPE_CLASSES) + " |")
    for r in payload["summary_by_scenario_parameter"]:
        counts = r["shape_class_counts"]
        lines.append(f"| {r['scenario']} | {r['parameter']} | " + " | ".join(str(counts.get(k, 0)) for k in SHAPE_CLASSES) + " |")
    lines.append("")
    lines.append("## Scenario x parameter non_identifiability counts")
    lines.append("")
    lines.append("| scenario | parameter | " + " | ".join(NON_IDENTIFIABILITY) + " |")
    lines.append("| --- | --- | " + " | ".join("---:" for _ in NON_IDENTIFIABILITY) + " |")
    for r in payload["summary_by_scenario_parameter"]:
        counts = r["non_identifiability_counts"]
        lines.append(f"| {r['scenario']} | {r['parameter']} | " + " | ".join(str(counts.get(k, 0)) for k in NON_IDENTIFIABILITY) + " |")
    lines.append("")
    lines.append("## Profile-search mismatches")
    lines.append("")
    mismatches = [r for r in payload.get("rows", [])
                  if (r.get("covered_two") is not None and r.get("covered_two_F") is not None
                      and bool(r["covered_two"]) != bool(r["covered_two_F"]))
                  or (r.get("covered_one") is not None and r.get("covered_one_F") is not None
                      and bool(r["covered_one"]) != bool(r["covered_one_F"]))]
    if not mismatches:
        lines.append("None.")
    else:
        lines.append("| scenario | parameter | replicate | truth | estimate | two interval | covered two | covered two F | delta NLL truth | threshold two | one interval | covered one | covered one F | threshold one | shape_class | multi_root |")
        lines.append("| --- | --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | --- | --- | --- | ---: | --- | --- |")
        for r in mismatches:
            two_iv = f"[{_fmt(r.get('two_low'), 4)}, {_fmt(r.get('two_high'), 4)}]"
            one_iv = f"[{_fmt(r.get('one_low'), 4)}, {_fmt(r.get('one_high'), 4)}]"
            lines.append(f"| {r['scenario']} | {r['parameter']} | {r['replicate']} | {_fmt(r['truth'], 4)} | {_fmt(r['estimate'], 4)} | {two_iv} | {r['covered_two']} | {r['covered_two_F']} | {_fmt(r['delta_nll_truth'], 4)} | {_fmt(r['threshold_two'], 4)} | {one_iv} | {r['covered_one']} | {r['covered_one_F']} | {_fmt(r['threshold_one'], 4)} | {r['shape_class']} | {r['multi_root']} |")
    lines.append("")
    Path(path).write_text("\n".join(lines) + "\n")


def _git_commit():
    try:
        proc = subprocess.run(["git", "-C", str(_ROOT), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=10, check=True)
        return proc.stdout.strip() if proc.returncode == 0 else None
    except Exception:
        return None


def _git_dirty():
    try:
        proc = subprocess.run(["git", "-C", str(_ROOT), "status", "--porcelain"],
                              capture_output=True, text=True, timeout=10, check=True)
        return bool(proc.stdout.strip()) if proc.returncode == 0 else None
    except Exception:
        return None


def _write_outputs(out, all_rows, meta):
    all_rows.sort(key=lambda r: (SCENARIO_NAMES.index(r["scenario"]), r["replicate"], NAMES.index(r["parameter"])))
    by_sp = _aggregate(all_rows)
    by_scenario = _aggregate_scope(all_rows, lambda r: r["scenario"])
    by_parameter = _aggregate_scope(all_rows, lambda r: r["parameter"])
    overall = _aggregate_scope(all_rows, lambda r: "all")[0]
    overall.pop("scope", None)

    n = len(X)
    df = n - 4
    thresholds = {
        "two_sided": float(finite_sample_threshold(n, 4, 0.95)),
        "one_sided": float(0.5 * n * math.log1p(f_dist.ppf(0.90, 1, df) / df)),
        "one_sided_lr": float(n * math.log1p(f_dist.ppf(0.90, 1, df) / df)),
        "asymptotic_one_sided": float(0.5 * 1.6448536269514722 ** 2),
        "asymptotic_one_sided_lr": float(1.6448536269514722 ** 2),
        "asymptotic_two_sided": float(0.5 * 1.959963984540054 ** 2),
        "f_1_17_0.90": float(f_dist.ppf(0.90, 1, df)),
        "f_1_17_0.95": float(f_dist.ppf(0.95, 1, df)),
    }
    payload = {
        "kind": "ecolab.research.r16_boundary_simulation",
        "schemaVersion": "1.1.0",
        "seed": meta["seed"],
        "m": meta["m"],
        "replicates": meta["replicates"],
        "workers": meta.get("workers"),
        "command": meta.get("command"),
        "git_commit": meta.get("git_commit"),
        "git_dirty": meta.get("git_dirty"),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "scipy_version": scipy_version,
        "n_concentrations": n,
        "df": df,
        "scenarios": meta["scenarios"],
        "parameters": list(NAMES),
        "shape_classes": list(SHAPE_CLASSES),
        "non_identifiability": list(NON_IDENTIFIABILITY),
        "thresholds": thresholds,
        "elapsed_seconds": round(meta["elapsed"], 1),
        "errors": meta["errors"][:20],
        "n_errors": meta["n_errors"],
        "merged_from": meta.get("merged_from"),
        "summary": overall,
        "summary_by_scenario": by_scenario,
        "summary_by_parameter": by_parameter,
        "summary_by_scenario_parameter": by_sp,
        "rows": all_rows,
        "note": ("R06-consistent stage-one simulation (21 concentrations, m time points, design noise "
                 "sigma_i = 0.08 * rel_i * sqrt(Sxx)); analyze(rows, 'OLS', diagnostics=True, "
                 "boundary_intervals=True). Coverage is evaluated at the truth; 'misuse one' is the "
                 "delta-NLL-at-truth comparison (delta_nll_truth <= one-sided threshold), not actual "
                 "one-sided interval coverage. Conditional coverage on box_constrained includes the box "
                 "bound in the interval, so a truth exactly at the bound (psiMin_near0 psiMin, kappa_8 "
                 "kappa) is covered by construction (coverage 1); coverage information comes mainly from "
                 "rows where the truth is inside the box but the MLE hits or approaches a bound "
                 "(psiMin_near0_inside, psiMin_near0_inside5, psiMin_shallow2, kappa_7, and the "
                 "non-boundary parameters of psiMin_near0 and kappa_8). shape_class uses the R10 "
                 "two-sided profile threshold; the one-sided interval uses the R16 one-sided threshold. "
                 "Wilson 95% CIs are reported for every coverage proportion. Scope: OLS, m=8, design "
                 "noise, 21 concentrations."),
    }
    payload = _json_safe(payload)
    (out / "r16_boundary_simulation.json").write_text(json.dumps(payload, indent=2, allow_nan=False))
    _write_csv(out / "r16_boundary_simulation_rows.csv", all_rows)
    _write_csv(out / "r16_boundary_simulation_summary.csv", by_sp)
    _write_markdown(out / "r16_boundary_simulation.md", payload)
    print(json.dumps({
        "out": str(out), "elapsed_seconds": payload["elapsed_seconds"],
        "n_rows": len(all_rows), "n_errors": payload["n_errors"],
        "shape_class_counts": payload["summary"]["shape_class_counts"],
        "non_identifiability_counts": payload["summary"]["non_identifiability_counts"],
    }, indent=2, allow_nan=False), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=100)
    ap.add_argument("--m", type=int, default=M_DEFAULT)
    ap.add_argument("--out", type=Path, default=Path.home() / ".capy/work/r16/C/full")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--scenarios", nargs="*", default=list(SCENARIO_NAMES))
    ap.add_argument("--merge-json", nargs="+", default=None,
                    help="merge rows from existing r16_boundary_simulation.json files")
    a = ap.parse_args()

    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    if a.merge_json:
        payloads = [json.loads(Path(p).read_text()) for p in a.merge_json]
        all_rows = [row for p in payloads for row in p.get("rows", [])]
        if not all_rows:
            raise SystemExit("no rows in --merge-json inputs")
        seeds = {p.get("seed") for p in payloads}
        ms = {p.get("m") for p in payloads}
        if len(seeds) != 1 or len(ms) != 1:
            raise SystemExit(f"merge inputs disagree on seed/m: seeds={sorted(seeds)} m={sorted(ms)}")
        seen = set()
        truth_by_key = {}
        for row in all_rows:
            key = (row.get("scenario"), row.get("replicate"), row.get("parameter"))
            if key in seen:
                raise SystemExit(f"duplicate row in merge inputs: {key}")
            seen.add(key)
            tkey = (row.get("scenario"), row.get("parameter"))
            truth = row.get("truth")
            if tkey in truth_by_key and truth_by_key[tkey] != truth:
                raise SystemExit(f"truth mismatch for {tkey}: {truth_by_key[tkey]} vs {truth}")
            truth_by_key[tkey] = truth
        scenarios = {}
        for p in payloads:
            scenarios.update(p.get("scenarios", {}))
        ordered = {k: scenarios[k] for k in SCENARIO_NAMES if k in scenarios}
        meta = {
            "seed": payloads[0].get("seed"),
            "m": payloads[0].get("m"),
            "replicates": max(int(p.get("replicates") or 0) for p in payloads),
            "workers": payloads[0].get("workers"),
            "command": [sys.executable, *sys.argv],
            "git_commit": _git_commit(),
            "git_dirty": _git_dirty(),
            "scenarios": ordered,
            "elapsed": sum(float(p.get("elapsed_seconds") or 0.0) for p in payloads),
            "errors": [e for p in payloads for e in (p.get("errors") or [])],
            "n_errors": sum(int(p.get("n_errors") or 0) for p in payloads),
            "merged_from": [str(Path(p)) for p in a.merge_json],
        }
        _write_outputs(out, all_rows, meta)
        return

    import inspect
    if "boundary_intervals" not in inspect.signature(analyze).parameters:
        raise SystemExit("analyze() has no boundary_intervals parameter; R16 implementation is not present")

    tasks = [(name, SCENARIO_NAMES.index(name), i, a.m, a.seed)
             for name in a.scenarios for i in range(a.replicates)]
    t0 = time.time()
    all_rows = []
    errors = []
    if a.workers > 1:
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            for rows, _elapsed, err in ex.map(_trial, tasks, chunksize=1):
                all_rows.extend(rows)
                if err:
                    errors.append(err)
    else:
        for task in tasks:
            rows, _elapsed, err = _trial(task)
            all_rows.extend(rows)
            if err:
                errors.append(err)
    elapsed = time.time() - t0
    if not all_rows:
        raise SystemExit("no simulation rows produced")
    meta = {
        "seed": a.seed,
        "m": a.m,
        "replicates": a.replicates,
        "workers": a.workers,
        "command": [sys.executable, *sys.argv],
        "git_commit": _git_commit(),
        "git_dirty": _git_dirty(),
        "scenarios": {k: SCENARIOS[k] for k in a.scenarios},
        "elapsed": elapsed,
        "errors": errors,
        "n_errors": len(errors),
    }
    _write_outputs(out, all_rows, meta)


if __name__ == "__main__":
    main()
