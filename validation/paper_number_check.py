"""Check numbers quoted in the manuscript against code and evidence.

The full check verifies the manuscript against the evidence package: pass
``--root`` pointing at a workspace that holds ``evidence/`` and ``paper/``
(for example the extracted ``inspection/`` directory of the R07 evidence
package plus the 6.2.3 evidence tree under ``evidence/r6.2.3/``, with
``paper/`` holding the final manuscript source).  Missing evidence or
manuscript files are errors, not skips.  The script exits non-zero on any
mismatch so that a stale table or formula cannot survive a rebuild.

``--self-check`` runs only the repository-side checks (thresholds, archive
layout, paper hygiene) and does not read the evidence packages.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2, f as f_dist

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from validation.models.profile import finite_sample_threshold

_MHK_REFERENCE = {1.0: 2.442015665390634, 1.5: 3.4785453814993392,
                  2.0: 4.4218827115345345, 3.0: 6.086995087710494}


def _check(name, got, want, tol=1e-9):
    ok = abs(got - want) <= tol * max(1.0, abs(want))
    print(f"{'OK ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        raise SystemExit(1)


def _check_rel(name, got, want, rel_tol=0.01):
    ok = abs(got - want) <= rel_tol * abs(want)
    print(f"{'OK ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        raise SystemExit(1)


def _check_round(name, got, want, digits):
    rounded = round(got, digits)
    ok = rounded == want
    print(f"{'OK ' if ok else 'FAIL'} {name}: got {got!r} (round {digits} -> {rounded!r}), want {want!r}")
    if not ok:
        raise SystemExit(1)


def _check_eq(name, got, want):
    ok = got == want
    print(f"{'OK ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        raise SystemExit(1)


def _mhk_threshold(q, n=21):
    f17 = f_dist.ppf(0.95, 1, n - 4)
    return 0.5 * n * math.log1p(max(1.0, q) * f17 / (n - 4))


def _thresholds():
    n, p = 21, 4
    c_f = finite_sample_threshold(n, p)
    _check("c_F(21,4)", c_f, 2.442015665390631, 1e-12)
    _check("2*c_F(21,4)", 2 * c_f, 4.884031330781262, 1e-12)
    c_od = finite_sample_threshold(352, 4)
    _check("c_F(352,4)", c_od, 1.9455975724981027, 1e-12)
    _check("2*c_F(352,4)", 2 * c_od, 3.8911951449962054, 1e-12)
    _check("0.5*chi2_1(0.95)", 0.5 * chi2.ppf(0.95, 1), 1.920729410347062, 1e-12)
    # mHK factor sits inside the logarithm (code: 0.5*n*log1p(mult*F/(n-4))).
    for q, want in _MHK_REFERENCE.items():
        _check(f"mHK(q={q})", _mhk_threshold(q), want, 1e-12)


def _bound_counts(evidence: Path):
    path = _require(evidence / "formal-coverage" / "formal_trials.csv")
    counts = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            key = (int(row["m"]), row["method"])
            counts[key] = counts.get(key, 0) + (1 if row["boundary"].strip().lower() == "true" else 0)
    expected = {
        (5, "OLS"): 136, (12, "OLS"): 84,
        (5, "WLS_known"): 16, (12, "WLS_known"): 20,
        (5, "WLS_estimated"): 44, (12, "WLS_estimated"): 24,
        (5, "shrink50"): 84, (12, "shrink50"): 56,
        (5, "adaptive"): 84, (12, "adaptive"): 48,
    }
    for key, want in expected.items():
        _check(f"boundary {key}", counts.get(key, -1), want, 0.0)
    _check("boundary total", sum(counts.values()), 596, 0.0)


def _interval_log_widths(evidence: Path):
    path = _require(evidence / "interval-full" / "trials.csv")
    widths = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            lo, hi, par = float(row["lower"]), float(row["upper"]), int(row["parameter"])
            lw = abs(math.log(lo / hi) if par == 1 else math.log(hi / lo))
            widths.setdefault(row["method"], []).append(lw)
    expected = {"OLS-F": 0.444, "OLS-LR": 0.388, "WLS-F": 0.291, "fixed-F": 0.393,
                "adaptive-F": 0.385, "adaptive-percentile": 0.316, "adaptive-basic-log": 0.316}
    for method, want in expected.items():
        if method not in widths:
            raise SystemExit(f"FAIL interval log-width: missing method {method!r}")
        _check(f"median log-width {method}", statistics.median(widths[method]), want, 5e-4)


EXPECTED = {
    "production_m_f": [0.9488, 0.9510, 0.9484, 0.9462, 0.9423],
    "production_m_joint_f": [0.8461, 0.8539, 0.8479, 0.8427, 0.8344],
    "production_m_joint_scheffe": [0.9867, 0.9867, 0.9878, 0.9852, 0.9812],
    "production_structure": {
        "design": [0.9559, 0.9722, 0.8708, 0.9887],
        "hetero": [0.9568, 0.9725, 0.8683, 0.9913],
        "hetero+": [0.9569, 0.9718, 0.8746, 0.9896],
        "outlier": [0.9514, 0.9722, 0.8496, 0.9900],
        "tau": [0.9199, 0.9487, 0.7758, 0.9758],
        "ar1": [0.9533, 0.9706, 0.8667, 0.9904],
        "contam": [0.9360, 0.9615, 0.8129, 0.9700],
        "trend": [0.9484, 0.9679, 0.8412, 0.9883],
    },
    "production_method_f": {"OLS": 0.9413, "WLS": 0.9108, "adaptive": 0.9659,
                            "adaptive-eb": 0.9473, "eb-r04": 0.9472},
    "parity": {"rows": 257, "compared": 246, "unbounded_python": 3, "r_returned_na": 8,
               "max_slope_abs_diff": 1.2420048e-7, "max_se_rel_diff": 1.2609981e-7},
    "tobit_lod": {"f_by_m": [0.8875, 0.875, 0.834375, 0.8296875, 0.834375],
                  "mhk_by_m": [0.95625, 0.95, 0.9046875, 0.8859375, 0.8828125],
                  "joint_by_m": [0.7125, 0.7, 0.575, 0.53125, 0.54375],
                  "boundary_by_m": [0.625, 0.44375, 0.3375, 0.125, 0.125],
                  "dropped_by_m": [8.55625, 7.50625, 6.24375, 4.2625, 1.5125]},
    "width": {"m5_mean_log_width": 0.79, "m40_mean_log_width": 0.73,
              "m5_mean_box_fraction": 0.107, "m40_mean_box_fraction": 0.099,
              "m5_touch_bound_rate": 0.062, "m40_touch_bound_rate": 0.066},
    "m1": {
        "stage1": {
            "rows": 257, "finite": 254, "unbounded": 3, "r_se_finite": 246, "r_se_missing": 8,
            "scipy_slope_max": 6.9e-9, "scipy_se_max": 4.8e-8,
            "r_slope_max_log10": 5.4e-8, "r_slope_max_ln": 1.24e-7, "r_se_max": 1.3e-7,
            "r_stored_max": 0.0,
        },
        "stage2": {
            "cells": 46,
            "scipy": {"cells": 45, "param_max": 6.2e-6, "sse_max": 2.3e-11, "interval_max": 2.5e-7},
            "r_nls": {"cells": 44, "param_max": 5.7e-6, "sse_max": 1.5e-11,
                      "median_max": 1.5e-4, "psiMin_high_max": 0.034, "zMIC_high_max": 0.048,
                      "outlier": 71.9, "outlier_file": "22_3_2015_WT_Spec.txt",
                      "outlier_method": "OLS", "outlier_ecolab": 2.3088, "outlier_r": 0.0317,
                      "local_opt_sse": 75026.8, "ecolab_sse": 0.6535},
            "pypesto_f": {"cells": 45, "param_max": 5.7e-6, "sse_max": 2.3e-11,
                          "interval_max": 0.012},
            "pypesto_chi2": {"cells": 45, "interval_max": 4.0},
            "scipy_vs_pypesto": {"cells": 46, "param_max": 5.4e-7, "sse_max": 2.2e-13,
                                 "interval_max": 0.012},
            "not_assessed_file": "19_3_2015_WT_Spec.txt", "not_assessed_method": "WLS",
            "not_assessed_sse_ecolab": 0.6534970627323, "not_assessed_sse_scipy": 0.6534970627322,
            "r_fail_file": "22_3_2015_WT_Gen.txt", "r_fail_method": "WLS",
        },
        "functional": {
            "drc": {"cells": 23, "median_min": 2e-6, "median_max": 6e-6,
                    "cx_zmic": 0.023, "cx_zmic_drc": 9.78e-5,
                    "gen_psimin": 0.775, "gen_psimin_drc": -204.8,
                    "gen_kappa": 0.080, "gen_psimax": 0.023},
            "physiofit": {"curves": 12, "growth_min": 0.0651, "growth_max": 0.0664,
                          "ecolab_psimax_min": 0.9427, "ecolab_psimax_max": 1.0043,
                          "growth_rel_median": 0.933, "rmse_min": 0.0525, "rmse_max": 0.0559,
                          "ecolab_rmse_min": 0.0069, "ecolab_rmse_max": 0.0080,
                          "rmse_ratio_median": 7.29},
        },
    },
    "m2": {
        "validation": {
            "baseline": {"n": 800, "valid": 800, "marginal": 0.8463, "joint": 0.6038,
                         "boundary_marginal": 0.8531, "boundary_joint": 0.6857,
                         "boundary_rate": 0.3063, "dropped": 5.52, "retained": 15.48,
                         "per_param": [0.9300, 0.6888, 0.8675, 0.8988]},
            "selected": {"n": 800, "valid": 800, "marginal": 0.9603, "joint": 0.8950,
                         "boundary_marginal": 0.9586, "boundary_joint": 0.8973,
                         "boundary_rate": 0.5963, "dropped": 8.67, "retained": 12.33,
                         "per_param": [0.9563, 0.9613, 0.9613, 0.9625],
                         "by_m": {5: 0.9188, 8: 0.9750, 12: 0.9641, 20: 0.9719, 40: 0.9719},
                         "by_m_ci": {5: [0.8875, 0.9484]},
                         "marginal_ci": [0.9509, 0.9694], "joint_ci": [0.8738, 0.9150],
                         "boundary_marginal_ci": [0.9450, 0.9707],
                         "boundary_joint_ci": [0.8700, 0.9224]},
            "paired_delta": 0.1141, "paired_ci": [0.1000, 0.1284], "extra_dropped": 3.15,
        },
        "calibration": {
            "baseline": {"n": 800, "valid": 799, "marginal": 0.8508, "joint": 0.6095,
                         "boundary_marginal": 0.8379, "boundary_joint": 0.6737,
                         "dropped": 5.59, "retained": 15.41},
            "selected": {"n": 800, "valid": 800, "marginal": 0.9556, "joint": 0.8875,
                         "boundary_marginal": 0.9621, "boundary_joint": 0.9046,
                         "dropped": 8.67, "retained": 12.33,
                         "by_m": {5: 0.9500, 8: 0.9625, 12: 0.9563, 20: 0.9516, 40: 0.9578}},
        },
        "candidates": 11, "block_datasets": 800, "replicates": 20,
        "calibration_ids": [500, 519], "validation_ids": [600, 619],
        "bootstrap_B": 5000, "bootstrap_seed": 20261232,
        "selected": "drop_high_cens_0.75",
    },
    "m4": {
        "seed": 20261228, "replicates": 200, "datasets": 7200, "records": 144000,
        "cells": 60, "scenarios": 6, "methods": 5, "truths": 3, "m_values": [5, 12],
        "table14": [
            ("isomorphic", "OLS", 0.954, 0.858, 0.042, 0.975, 1.960),
            ("isomorphic", "WLS", 0.928, 0.795, 0.007, 0.952, 0.783),
            ("isomorphic", "fixed", 0.975, 0.927, 0.017, 0.983, 1.300),
            ("isomorphic", "adaptive", 0.972, 0.920, 0.015, 0.983, 1.227),
            ("isomorphic", "adaptive-eb", 0.952, 0.865, 0.010, 0.968, 0.927),
            ("variance_trend_0.45", "OLS", 0.917, 0.733, 0.092, 0.947, 2.808),
            ("variance_trend_0.45", "WLS", 0.940, 0.805, 0.010, 0.965, 0.996),
            ("variance_trend_0.45", "fixed", 0.971, 0.907, 0.037, 0.983, 1.851),
            ("variance_trend_0.45", "adaptive", 0.974, 0.908, 0.022, 0.987, 1.462),
            ("variance_trend_0.45", "adaptive-eb", 0.960, 0.863, 0.007, 0.978, 1.005),
            ("variance_trend_0.90", "OLS", 0.866, 0.623, 0.180, 0.917, 3.853),
            ("variance_trend_0.90", "WLS", 0.930, 0.782, 0.020, 0.952, 1.422),
            ("variance_trend_0.90", "fixed", 0.948, 0.837, 0.083, 0.967, 2.652),
            ("variance_trend_0.90", "adaptive", 0.957, 0.862, 0.060, 0.970, 2.346),
            ("variance_trend_0.90", "adaptive-eb", 0.942, 0.818, 0.020, 0.960, 1.514),
            ("shape_5pl_nu2", "OLS", 0.905, 0.703, 0.035, 0.932, 1.779),
            ("shape_5pl_nu2", "WLS", 0.838, 0.488, 0.003, 0.876, 0.645),
            ("shape_5pl_nu2", "fixed", 0.906, 0.685, 0.015, 0.933, 1.282),
            ("shape_5pl_nu2", "adaptive", 0.892, 0.633, 0.012, 0.924, 1.114),
            ("shape_5pl_nu2", "adaptive-eb", 0.875, 0.582, 0.008, 0.895, 0.926),
            ("shape_5pl_nu0.5", "OLS", 0.869, 0.565, 0.042, 0.899, 1.850),
            ("shape_5pl_nu0.5", "WLS", 0.799, 0.430, 0.012, 0.840, 1.154),
            ("shape_5pl_nu0.5", "fixed", 0.870, 0.560, 0.020, 0.894, 1.373),
            ("shape_5pl_nu0.5", "adaptive", 0.860, 0.535, 0.017, 0.883, 1.246),
            ("shape_5pl_nu0.5", "adaptive-eb", 0.832, 0.472, 0.007, 0.860, 0.872),
            ("shape_biphasic_mix", "OLS", 0.723, 0.353, 0.055, 0.762, 2.343),
            ("shape_biphasic_mix", "WLS", 0.635, 0.273, 0.020, 0.675, 1.536),
            ("shape_biphasic_mix", "fixed", 0.705, 0.338, 0.038, 0.739, 2.031),
            ("shape_biphasic_mix", "adaptive", 0.687, 0.328, 0.027, 0.724, 1.753),
            ("shape_biphasic_mix", "adaptive-eb", 0.656, 0.302, 0.018, 0.696, 1.512),
        ],
        "text": {
            "iso_eb": (0.952, 0.865, 0.010), "iso_ols": (0.954, 0.858, 0.042),
            "trend045_ols": (0.917, 0.733, 0.092), "trend045_eb": (0.960, 0.863, 0.007),
            "trend090_ols": (0.866, 0.623, 0.180), "trend090_wls": (0.930, 0.782, 0.020),
            "trend090_fixed": (0.948, 0.837, 0.083), "trend090_adaptive": (0.957, 0.862, 0.060),
            "trend090_eb": (0.942, 0.818, 0.020), "trend090_m5_eb": (0.908, 0.732, 0.032),
            "nu2_eb": (0.875, 0.582, 0.008), "nu05_eb": (0.832, 0.472, 0.007),
            "biphasic_eb": (0.656, 0.302, 0.018),
            "nu2_range": (0.838, 0.906, 0.488, 0.703),
            "nu05_range": (0.799, 0.870, 0.430, 0.565),
            "biphasic_range": (0.635, 0.723, 0.273, 0.353),
            "kappa": (0.655, 0.608, 0.322), "psimin": (0.925, 0.783, 0.612),
            "psimax_range": (0.958, 0.973), "zmic": (0.960, 0.968, 0.718),
            "mhk_lr_nu2": (0.875, 0.895, 0.830), "mhk_lr_biphasic": (0.656, 0.696, 0.621),
            "mhk_trend090_ols": (0.917, 0.866), "mhk_trend090_eb": (0.960, 0.942),
            "shape_boundary_range": (0.003, 0.055),
            "nu2_eb_vs_ols": (0.875, 0.905), "biphasic_eb_vs_ols": (0.656, 0.723),
        },
        "per_param": {
            "isomorphic": [0.961667, 0.941667, 0.950000, 0.953333],
            "variance_trend_0.45": [0.981667, 0.940000, 0.963333, 0.956667],
            "variance_trend_0.90": [0.985000, 0.910000, 0.940000, 0.931667],
            "shape_5pl_nu2": [0.958333, 0.925000, 0.655000, 0.960000],
            "shape_5pl_nu0.5": [0.966667, 0.783333, 0.608333, 0.968333],
            "shape_biphasic_mix": [0.973333, 0.611667, 0.321667, 0.718333],
        },
        "deviations": {
            "trend045_noise_ratio": 4.41, "trend045_var_ratio": 19.4,
            "trend090_noise_ratio": 19.40, "trend090_var_ratio": 376.5,
            "nu2_raw_max": (0.063, 0.196), "nu2_rel_max": (25, 30),
            "nu2_fit_rmse": (0.002, 0.018), "nu2_kappa_bias": (7.5, 19.1),
            "nu05_raw_max": (0.092, 0.307), "nu05_rel_max": (37, 47),
            "nu05_fit_rmse": (0.002, 0.025), "nu05_kappa_bias": (-23.3, -9.4),
            "biphasic_raw_max": (0.078, 1.279), "biphasic_rel_max": (31, 197),
            "biphasic_fit_rmse": (0.003, 0.107), "biphasic_kappa_bias": (-61.3, -21.4),
        },
    },
    "m3": {"usable_candidates": 3,
           "usable_ids": ["zhao-2024", "muetter-2026", "jepson-2016-pexiganan"],
           "unresolved_candidates": 2,
           "unresolved_ids": ["a-groups-16", "bw25113-aida-ying"]},
    "m5": {
        "seed": 20261226, "replicates": 20, "block_datasets": 800,
        "block_ids": [700, 719], "bootstrap_B": 5000, "bootstrap_seed": 20261232,
        "preregistration_sha256": "fe72d7bd54e567c044917ec163a341dc49c76f0cc8667bb63cfd07bda3e7be8c",
        "frozen_utc": "2026-12-28T03:01:06Z",
        "candidate_method": "drop_high_cens_0.75",
        "materiality_bound": 1.5,
        "classification": "M2 conclusion replicated and supported as informative improvement",
        "criteria": ["candidate_marginal_ge_0_95", "paired_delta_marginal_ci_low_gt_0",
                     "candidate_joint_ge_baseline", "candidate_valid_rate_ge_0_99",
                     "candidate_nonboundary_coverage_ge_0_95",
                     "median_width_ratio_le_material"],
        "baseline": {
            "n": 800, "valid": 800, "marginal": 0.8416, "joint": 0.5787,
            "boundary_rate": 0.3163, "boundary_marginal": 0.8261, "boundary_joint": 0.6443,
            "interior_marginal": 0.8487, "interior_joint": 0.5484,
            "dropped": 5.53, "retained": 15.47,
            "interval_boundary_rate": 0.3694, "interval_any_boundary_rate": 0.7987,
            "nonboundary_coverage": 0.8389, "boundary_interval_coverage": 0.8460,
            "median_log_width": 1.5389,
            "n_nonboundary_intervals": 2018, "n_boundary_intervals": 1182,
            "n_nonboundary_datasets": 161, "n_boundary_datasets": 639,
            "nonboundary_dataset_coverage": 0.7842, "psiMin_full_box": 261,
            "per_param": {
                "psiMax": {"coverage": 0.9350, "boundary_rate": 0.0262,
                           "nonboundary_coverage": 0.9422, "n_nonboundary": 779,
                           "n_boundary": 21, "median_log_width": 0.3402},
                "psiMin": {"coverage": 0.6550, "boundary_rate": 0.6637,
                           "nonboundary_coverage": 0.3717, "n_nonboundary": 269,
                           "n_boundary": 531, "median_log_width": 5.4177},
                "kappa": {"coverage": 0.8700, "boundary_rate": 0.5687,
                          "nonboundary_coverage": 0.8783, "n_nonboundary": 345,
                          "n_boundary": 455, "median_log_width": 1.8989},
                "zMIC": {"coverage": 0.9062, "boundary_rate": 0.2188,
                         "nonboundary_coverage": 0.8896, "n_nonboundary": 625,
                         "n_boundary": 175, "median_log_width": 1.4369},
            },
        },
        "candidate": {
            "n": 800, "valid": 800, "marginal": 0.9653, "joint": 0.9038,
            "boundary_rate": 0.5613, "boundary_marginal": 0.9660, "boundary_joint": 0.9131,
            "interior_marginal": 0.9644, "interior_joint": 0.8917,
            "dropped": 8.68, "retained": 12.32,
            "interval_boundary_rate": 0.5372, "interval_any_boundary_rate": 0.9912,
            "nonboundary_coverage": 0.9568, "boundary_interval_coverage": 0.9727,
            "median_log_width": 2.9880,
            "n_nonboundary_intervals": 1481, "n_boundary_intervals": 1719,
            "n_nonboundary_datasets": 7, "n_boundary_datasets": 793,
            "nonboundary_dataset_coverage": 0.7143, "psiMin_full_box": 621,
            "per_param": {
                "psiMax": {"coverage": 0.9663, "boundary_rate": 0.0012,
                           "nonboundary_coverage": 0.9662, "n_nonboundary": 799,
                           "n_boundary": 1, "median_log_width": 0.3514},
                "psiMin": {"coverage": 0.9637, "boundary_rate": 0.9663,
                           "nonboundary_coverage": 0.5926, "n_nonboundary": 27,
                           "n_boundary": 773, "median_log_width": 9.9035},
                "kappa": {"coverage": 0.9650, "boundary_rate": 0.6925,
                          "nonboundary_coverage": 0.9797, "n_nonboundary": 246,
                          "n_boundary": 554, "median_log_width": 2.5366},
                "zMIC": {"coverage": 0.9663, "boundary_rate": 0.4888,
                         "nonboundary_coverage": 0.9487, "n_nonboundary": 409,
                         "n_boundary": 391, "median_log_width": 4.6445},
            },
        },
        "paired": {
            "n_pairs": 800, "delta_marginal": 0.1237,
            "delta_marginal_ci": [0.1091, 0.1391],
            "delta_joint": 0.3250, "delta_joint_ci": [0.2900, 0.3600],
            "extra_dropped": 3.15,
            "median_width_ratio": 1.1365, "median_width_ratio_ci": [1.1109, 1.1664],
            "median_width_ratio_log": 0.1280,
            "delta_interval_boundary_rate": 0.1678,
            "delta_nonboundary_coverage": 0.0464,
            "by_param_width_ratio": {"psiMax": 1.0565, "psiMin": 1.4310,
                                     "kappa": 1.1686, "zMIC": 1.3171},
        },
        "by_m": {
            5: {"marginal": 0.9688, "joint": 0.9250, "width_ratio": 1.0000, "dropped": 9.106},
            8: {"marginal": 0.9656, "joint": 0.9125, "width_ratio": 1.0556, "dropped": 9.031},
            12: {"marginal": 0.9703, "joint": 0.9125, "width_ratio": 1.2303, "dropped": 8.800},
            20: {"marginal": 0.9609, "joint": 0.8812, "width_ratio": 1.4175, "dropped": 8.450},
            40: {"marginal": 0.9609, "joint": 0.8875, "width_ratio": 1.5330, "dropped": 8.006},
        },
        "by_m_range": [0.9609, 0.9703],
    },
}


def _require(path: Path, kind: str = "evidence file"):
    if not path.is_file():
        raise FileNotFoundError(f"missing required {kind}: {path}")
    return path


def _require_m_values(values, expected, label):
    got = [int(v) for v in values]
    if got != list(expected):
        raise SystemExit(f"FAIL {label} m values: got {got!r}, want {list(expected)!r}")


def _bools(values):
    return values.astype(str).str.strip().str.lower().isin(("true", "1", "1.0", "yes"))


def _production_aligned(evidence: Path, expected=EXPECTED):
    base = evidence / "r07" / "production-aligned"
    trials_path = _require(base / "r06_trials.csv.gz")
    joint_path = _require(base / "r06_joint.csv.gz")
    summary_path = _require(base / "r06_summary.json")
    trials = pd.read_csv(trials_path)
    joint = pd.read_csv(joint_path)
    meta = json.loads(summary_path.read_text(encoding="utf-8"))
    _check("production seed", meta["seed"], 20261226, 0)
    _check("production replicates", meta["replicates"], 60, 0)
    _check("production dataset count", int(meta["nDataSets"]), 21600, 0)
    _check("production parameter rows", int(meta["nRows"]), 432000, 0)
    _check("production trial row count", len(trials), 432000, 0)
    _check("production unique datasets", trials[["scenario", "m", "regime", "replicate"]].drop_duplicates().shape[0], 21600, 0)
    fcrit = float(f_dist.ppf(0.95, 1, 17))
    _check("production F threshold", float(trials["fcrit"].max()), fcrit, 1e-14)
    _check("production threshold range", float(trials["fcrit"].max() - trials["fcrit"].min()), 0.0, 1e-14)

    ae = trials[(trials.method == "adaptive-eb") & (trials.regime != "lod")].copy()
    valid = _bools(ae["valid"])
    f_by_m = ae[valid].groupby("m")["covered_f"].apply(lambda x: _bools(x).mean()).sort_index()
    joint_ae = joint[(joint.method == "adaptive-eb") & (joint.regime != "lod")].copy()
    joint_valid = _bools(joint_ae["valid"])
    joint_f_by_m = joint_ae[joint_valid].groupby("m")["joint_f"].apply(lambda x: _bools(x).mean()).sort_index()
    joint_s_by_m = joint_ae[joint_valid].groupby("m")["joint_scheffe"].apply(lambda x: _bools(x).mean()).sort_index()
    for label, got, key in (("F", f_by_m, "production_m_f"), ("joint F", joint_f_by_m, "production_m_joint_f"),
                            ("joint Scheffe", joint_s_by_m, "production_m_joint_scheffe")):
        _require_m_values(got.index, (5, 8, 12, 20, 40), f"production {label}")
        for m, value, want in zip((5, 8, 12, 20, 40), got.to_numpy(), expected[key]):
            _check(f"production {label} m={m}", float(value), want, 8e-4)

    all_methods = trials[trials.regime != "lod"].copy()
    all_valid = _bools(all_methods["valid"])
    means = all_methods[all_valid].groupby("method")["covered_f"].apply(lambda x: _bools(x).mean())
    for method, want in expected["production_method_f"].items():
        _check(f"production method mean {method}", float(means[method]), want, 8e-4)
    regimes = sorted(trials[trials.regime != "lod"].regime.unique())
    _check("production non-LOD structures", len(regimes), 8, 0)
    reg_means = ae[valid].groupby("regime")["covered_f"].apply(lambda x: _bools(x).mean())
    _check("production structure minimum", float(reg_means.min()), 0.9199, 8e-4)
    _check("production structure maximum", float(reg_means.max()), 0.9569, 8e-4)
    for regime, wants in expected["production_structure"].items():
        cell = ae[valid & (ae.regime == regime)]
        joint_cell = joint_ae[joint_valid & (joint_ae.regime == regime)]
        got = (_bools(cell.covered_f).mean(), _bools(cell.covered_hksj).mean(),
               _bools(joint_cell.joint_f).mean(), _bools(joint_cell.joint_scheffe).mean())
        for label, value, want in zip(("F", "mHK", "joint F", "joint Scheffe"), got, wants):
            _check(f"production structure {regime} {label}", float(value), want, 8e-4)

    lod = trials[(trials.regime == "lod") & (trials.method == "adaptive-eb")].copy()
    lod_valid = _bools(lod["valid"])
    lod8 = lod[(lod.m >= 8) & lod_valid]
    _check("naive LOD F coverage m>=8", float(_bools(lod8["covered_f"]).mean()), 0.213, 0.003)
    _check("naive LOD mHK coverage m>=8", float(_bools(lod8["covered_hksj"]).mean()), 0.786, 0.01)
    _check("naive LOD boundary rate m>=8", float(_bools(lod8["boundary"]).mean()), 0.6875, 0.01)
    lod_joint = joint[(joint.regime == "lod") & (joint.method == "adaptive-eb") & (joint.m >= 8)].copy()
    lod_joint = lod_joint[_bools(lod_joint["valid"])]
    _check("naive LOD joint F coverage m>=8", float(_bools(lod_joint["joint_f"]).mean()), 0.050, 0.003)
    _check("naive LOD joint Scheffe coverage m>=8", float(_bools(lod_joint["joint_scheffe"]).mean()), 0.096, 0.003)
    summary = pd.read_csv(_require(base / "r06_summary.csv"))
    lod_summary = summary[(summary.regime == "lod") & (summary.method == "adaptive-eb") & (summary.m >= 8)]
    _check("naive LOD valid-rate minimum", float(lod_summary.valid_rate.min()), 1.0, 0.0)
    _check("naive LOD valid-rate maximum", float(lod_summary.valid_rate.max()), 1.0, 0.0)
    _check("naive LOD F coverage minimum", float(lod_summary.coverage_f.min()), 0.0865, 0.003)
    _check("naive LOD F coverage maximum", float(lod_summary.coverage_f.max()), 0.3995, 0.003)


def _tobit_lod(evidence: Path, expected=EXPECTED):
    base = evidence / "r07" / "tobit-lod"
    trials = pd.read_csv(_require(base / "r07_tobit_lod_trials.csv.gz"))
    summary = pd.read_csv(_require(base / "r07_tobit_lod_summary.csv"))
    payload = json.loads(_require(base / "r07_tobit_lod.json").read_text(encoding="utf-8"))
    _check("Tobit LOD trials", len(trials), 4000, 0)
    _check("Tobit LOD seed", payload["seed"], 20261226, 0)
    _check("Tobit LOD replicates", payload["replicates"], 20, 0)
    ae = summary[summary.method == "adaptive-eb"].sort_values("m")
    _require_m_values(ae["m"], (5, 8, 12, 20, 40), "Tobit LOD")
    x = expected["tobit_lod"]
    for m, row, fval, hval, jval, bval, dval in zip((5, 8, 12, 20, 40), ae.to_dict("records"),
                                                     x["f_by_m"], x["mhk_by_m"], x["joint_by_m"],
                                                     x["boundary_by_m"], x["dropped_by_m"]):
        _check(f"Tobit LOD m={m} F coverage", float(row["coverage_f"]), fval, 0.006)
        _check(f"Tobit LOD m={m} mHK coverage", float(row["coverage_mhk"]), hval, 0.006)
        _check(f"Tobit LOD m={m} joint F coverage", float(row["joint_f"]), jval, 0.006)
        _check(f"Tobit LOD m={m} boundary rate", float(row["boundary_rate"]), bval, 0.015)
        _check(f"Tobit LOD m={m} dropped groups", float(row["mean_dropped_groups"]), dval, 0.15)


def _width_mechanism_box_boot(evidence: Path, expected=EXPECTED):
    base = evidence / "r07" / "width"
    trials = pd.read_csv(_require(base / "r07_width_trials.csv.gz"))
    width_json = json.loads(_require(base / "r07_width.json").read_text(encoding="utf-8"))
    adaptive = trials[(trials.method == "adaptive-eb") & (trials.parameter != "__all__")
                      & (trials.regime != "lod") & _bools(trials.valid)]
    for m in (5, 40):
        cell = adaptive[adaptive.m == m]
        got = {"mean_log_width": float(cell.log_width.mean()), "mean_box_fraction": float(cell.box_fraction.mean()),
               "touch_bound_rate": float(_bools(cell.touch_bound).mean())}
        stored = width_json["checkpoints"][str(m)]
        for k, digits in (("mean_log_width", 2), ("mean_box_fraction", 3), ("touch_bound_rate", 3)):
            _check(f"width JSON matches trial {k} m={m}", float(stored[k]), round(got[k], digits), 0)
        for k, suffix in (("mean_log_width", "mean_log_width"), ("mean_box_fraction", "mean_box_fraction"),
                          ("touch_bound_rate", "touch_bound_rate")):
            _check(f"width {k} m={m}", got[k], expected["width"][f"m{m}_{suffix}"], 0.006)
    _check("width replicates", width_json["replicates"], 5, 0)

    mechanism = json.loads(_require(evidence / "r07" / "mechanism" / "r07_mechanism.json").read_text(encoding="utf-8"))
    refit = mechanism["refit_summary"]
    _check("mechanism representative refits", refit["n_checked"], 17, 0)
    improved = refit.get("n_improved_gt_1e-6", refit.get("n_improved_gt_1e6"))
    if improved is None:
        raise SystemExit("FAIL mechanism refit summary has no improved-count key")
    _check("mechanism refit improvements > 1e-6", improved, 0, 0)
    _check("mechanism fully covered refits", refit["n_truth_covered_all"], 15, 0)
    _check("mechanism all refits covered flag", refit["all_truth_covered"], False, 0)
    if float(refit["max_relative_sse_improvement"]) > 1.1e-12:
        raise SystemExit(f"FAIL mechanism maximum refit improvement exceeds 1.1e-12: {refit['max_relative_sse_improvement']}")
    print(f"OK mechanism maximum refit improvement: {refit['max_relative_sse_improvement']!r} <= 1.1e-12")
    psi = mechanism["psiMin"]
    boundary = psi["boundary_lower_rate_by_truth"].get("-0.4")
    _check("mechanism psiMin boundary rate at -0.4", float(boundary), 0.209, 0.02)
    shallow = list(psi["rel_rmse_by_m_excluding_shallow"].values())
    _check("mechanism non-shallow psiMin minimum RMSE", min(shallow), 0.063, 0.01)
    _check("mechanism non-shallow psiMin maximum RMSE", max(shallow), 0.075, 0.01)
    kappa = mechanism["kappa"]
    _check("mechanism kappa high estimates", kappa["design_sc7_m40_high_est_n"], 2, 0)
    interval = kappa["design_sc7_m40_profile_interval"]
    _check("mechanism kappa profile lower", interval["low"], 0.234, 0.03)
    _check("mechanism kappa profile upper", interval["high"], 8.0, 0.02)

    box_base = evidence / "r07" / "box-relaxation"
    box = json.loads(_require(box_base / "r07_box_relaxation.json").read_text(encoding="utf-8"))
    stress = json.loads(_require(box_base / "r07_box_stress.json").read_text(encoding="utf-8"))
    coverage = pd.read_csv(_require(box_base / "r07_box_coverage_summary.csv"))
    real = pd.read_csv(_require(box_base / "r07_box_real.csv"))
    _check("box stress problems", stress["problems"], 240, 0)
    _check("box stress seed", stress["seed"], 20261229, 0)
    _check("box default stress failure rate", stress["summary"]["default"]["gap_gt_1e6"], 0.0, 1e-12)
    _check("box relaxed stress failure rate", stress["summary"]["relaxed"]["gap_gt_1e6"], 0.0542, 0.005)
    for box_name in ("default", "relaxed"):
        row_times = [row[f"{box_name}_ms"] for row in stress["rows"]]
        _check(f"box {box_name} mean time agrees with 240 trial records",
               statistics.mean(row_times), stress["summary"][box_name]["mean_ms"], 1e-12)
    _check("box coverage rows", len(coverage), 12, 0)
    _check("box default lower RMSE", float(coverage[coverage.box == "default"].rel_rmse.min()), 0.63, 0.15)
    _check("box default upper RMSE", float(coverage[coverage.box == "default"].rel_rmse.max()), 1.43, 0.25)
    _check("box relaxed lower RMSE", float(coverage[coverage.box == "relaxed"].rel_rmse.min()), 5.92, 1.0)
    _check("box relaxed upper RMSE", float(coverage[coverage.box == "relaxed"].rel_rmse.max()), 31.34, 4.0)
    _check("box real default near drc", box["real"]["default_OLS"]["n_within_1e3"], 21, 0)
    _check("box real relaxed near drc", box["real"]["relaxed_OLS"]["n_within_1e3"], 22, 0)
    _check("box real default max relative difference", box["real"]["default_OLS"]["max_rel_vs_drc"], 0.775, 0.02)
    _check("box real relaxed max relative difference", box["real"]["relaxed_OLS"]["max_rel_vs_drc"], 4.62, 0.2)
    _check("box relaxed minimum psiMin", float(real[real.box == "relaxed"].psiMin.min()), -500.0, 1e-6)
    paired = coverage.pivot(index=["m", "regime"], columns="box", values=["coverage_f", "joint_f"])
    for metric, target in (("coverage_f", 0.0015625), ("joint_f", 0.0)):
        delta = (paired[(metric, "default")] - paired[(metric, "relaxed")]).abs().max()
        _check(f"box maximum absolute change {metric}", float(delta), target, 1e-9)

    wild_base = evidence / "r07" / "wild-bootstrap"
    wild = json.loads(_require(wild_base / "r07_wild_bootstrap.json").read_text(encoding="utf-8"))
    wild_trials = pd.read_csv(_require(wild_base / "r07_wild_bootstrap_trials.csv"))
    wild_summary = pd.read_csv(_require(wild_base / "r07_wild_bootstrap_summary.csv"))
    _check("wild-bootstrap trial count", len(wild_trials), 320, 0)
    _check("wild-bootstrap simulation seed", wild["seed"], 20261226, 0)
    _check("wild-bootstrap resampling seed", wild["boot_seed"], 20261231, 0)
    _check("wild-bootstrap B", wild["B"], 19, 0)
    _check("wild-bootstrap replicates", wild["replicates"], 10, 0)
    _check("wild-bootstrap standard joint min", float(wild_summary.std_joint.min()), 0.738, 0.03)
    _check("wild-bootstrap standard joint max", float(wild_summary.std_joint.max()), 0.825, 0.03)
    _check("wild-bootstrap calibrated joint min", float(wild_summary.cal_joint.min()), 0.475, 0.03)
    _check("wild-bootstrap calibrated joint max", float(wild_summary.cal_joint.max()), 0.638, 0.03)
    _check("wild-bootstrap cost ratio min", float(wild_summary.cost_ratio.min()), 1.156, 0.003)
    _check("wild-bootstrap cost ratio max", float(wild_summary.cost_ratio.max()), 1.204, 0.003)


def _tobit_parity(evidence: Path, expected=EXPECTED):
    parity_path = _require(evidence / "real-r06" / "r06_real_parity.csv")
    summary_path = _require(evidence / "real-r06" / "r06_real_data.json")
    r07_csv = _require(evidence / "r07" / "tobit-parity" / "r07_tobit_parity.csv")
    r07_json = _require(evidence / "r07" / "tobit-parity" / "r07_tobit.json")
    d = pd.read_csv(parity_path)
    j = json.loads(summary_path.read_text(encoding="utf-8"))["summary"]["stage1_parity"]
    r07 = pd.read_csv(r07_csv)
    r07_summary = json.loads(r07_json.read_text(encoding="utf-8"))["summary"]
    x = expected["parity"]
    _check("real parity rows", len(d), x["rows"], 0)
    _check("R07 parity rows", len(r07), x["rows"], 0)
    _check("real parity comparable", _bools(d.comparable_new).sum(), x["compared"], 0)
    _check("real parity Python unbounded", (d.py_status == "unbounded").sum(), x["unbounded_python"], 0)
    _check("real parity R SE missing", ((~np.isfinite(d.r_se)) & (d.py_status != "unbounded")).sum(), x["r_returned_na"], 0)
    _check("real parity slope maximum", float(d.loc[_bools(d.comparable_new), "slope_abs_diff"].max()), x["max_slope_abs_diff"], 1e-9)
    _check("real parity SE maximum", float(d.loc[_bools(d.comparable_new), "se_rel_diff"].max()), x["max_se_rel_diff"], 1e-9)
    for key in ("compared", "unbounded_python", "max_slope_abs_diff", "max_se_rel_diff"):
        _check(f"r06/r07 parity {key}", float(j[key]), float(r07_summary[key]), 1e-9)
    _check("R07 parity exclusion count", r07_summary["skipped_r_na"], 8, 0)


def _box_constrained(evidence: Path):
    path = _require(evidence / "r07" / "box-relaxation" / "r07_box_real.csv")
    with path.open(newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["box"] == "default" and r["method"] == "OLS"]
    triggered = {r["file"]: json.loads(r["box_constrained"]) for r in rows if json.loads(r["box_constrained"])}
    expected = {"19_3_2015_WT_CX.txt": {"zMIC": "lower"},
                "19_3_2015_WT_Gen.txt": {"psiMin": "lower"}}
    if triggered != expected:
        raise SystemExit(f"FAIL box_constrained default OLS: got {triggered!r}, want {expected!r}")
    print("OK  box_constrained default OLS: 2 files (CX zMIC lower, Gen psiMin lower)")


def _archive_layout(source: Path):
    base = source / "validation" / "research_replication"
    for name in ("expanded_coverage.py", "expanded_coverage_v2.py",
                 "expanded_coverage_v3.py", "expanded_coverage_v4.py"):
        if not (base / "archive" / name).is_file():
            raise SystemExit(f"FAIL archive layout missing archive/{name}")
    if not (base / "expanded_coverage_v5.py").is_file() or not (base / "archive" / "README.md").is_file():
        raise SystemExit("FAIL archive layout missing v5 or archive/README.md")
    print("OK  archive layout: v1-v4 under archive/, v5 at top level")


def _documented_production_values(source: Path, evidence: Path):
    doc_path = _require(source / "docs" / "R07-optimization.md", "documentation file")
    doc = doc_path.read_text(encoding="utf-8")
    box = json.loads(_require(evidence / "r07" / "box-relaxation" / "r07_box_stress.json").read_text(encoding="utf-8"))
    wild = json.loads(_require(evidence / "r07" / "wild-bootstrap" / "r07_wild_bootstrap.json").read_text(encoding="utf-8"))
    box_runtime = (f"{box['summary']['default']['mean_ms']:.1f}",
                   f"{box['summary']['relaxed']['mean_ms']:.1f}")
    wild_ratio = (f"{min(row['cost_ratio'] for row in wild['summary']):.2f}–"
                  f"{max(row['cost_ratio'] for row in wild['summary']):.2f}")
    for needle in ("0.9488", "0.9510", "0.9484", "0.9462", "0.9423", "0.213", "0.841–0.897",
                   *box_runtime, wild_ratio):
        if needle not in doc:
            raise SystemExit(f"FAIL [doc-only] R07 record missing {needle}")
        print(f"OK [doc-only] R07 record contains {needle}")


def _paper_hygiene(paper: Path):
    main_typ = _require(paper / "main.typ", "manuscript file")
    src = paper / "src"
    if not src.is_dir():
        raise FileNotFoundError(f"missing required manuscript source directory: {src}")
    sources = sorted(src.glob("*.typ"))
    if not sources:
        raise FileNotFoundError(f"missing required manuscript source files: {src}/*.typ")
    banned = ["The analyses were preregistered", "acceptance ledger", "Antunes-derived", "independent Python validation program",
              "After correcting a degrees-of-freedom error", "All 988 Node and 229 Python tests",
              "public ledger", "27-row acceptance ledger", "1.349e-7", "2.982e-7", "TO BE ADDED"]
    for path in sources + [main_typ]:
        text = path.read_text(encoding="utf-8")
        for needle in banned:
            if needle in text:
                print(f"FAIL {path.name} contains banned text: {needle}")
                raise SystemExit(1)
    print("OK  paper source has no retired claims or submission placeholders")


def _m1_benchmarks(evidence: Path, expected=EXPECTED):
    base = evidence / "r6.2.3" / "m1"
    x = expected["m1"]
    s1 = pd.read_csv(_require(base / "stage1_comparison.csv"))
    _check("M1 stage1 rows", len(s1), x["stage1"]["rows"], 0)
    finite = s1[s1.ecolab_status != "unbounded"]
    _check("M1 stage1 finite slopes", len(finite), x["stage1"]["finite"], 0)
    _check("M1 stage1 unbounded groups", int((s1.ecolab_status == "unbounded").sum()),
           x["stage1"]["unbounded"], 0)
    _check("M1 stage1 SciPy unbounded groups", int((s1.scipy_status == "unbounded").sum()),
           x["stage1"]["unbounded"], 0)
    unbounded = s1[s1.ecolab_status == "unbounded"]
    _check("M1 stage1 unbounded R finite slopes", int(unbounded.r_slope_ln.notna().sum()),
           x["stage1"]["unbounded"], 0)
    _check("M1 stage1 unbounded R missing SE", int(unbounded.r_se_ln.isna().sum()),
           x["stage1"]["unbounded"], 0)
    r_se_finite = finite[finite.r_se_ln.notna()]
    _check("M1 stage1 R finite SE groups", len(r_se_finite), x["stage1"]["r_se_finite"], 0)
    _check("M1 stage1 R missing SE non-unbounded", int(finite.r_se_ln.isna().sum()),
           x["stage1"]["r_se_missing"], 0)
    slope_scipy = float((finite.ecolab_slope_log10 - finite.scipy_slope_log10).abs().max())
    se_scipy = float(((finite.ecolab_se_log10 - finite.scipy_se_log10).abs()
                      / finite.scipy_se_log10.abs()).max())
    _check_rel("M1 stage1 SciPy slope max log10", slope_scipy, x["stage1"]["scipy_slope_max"], 0.01)
    _check_rel("M1 stage1 SciPy SE max relative", se_scipy, x["stage1"]["scipy_se_max"], 0.01)
    r_finite = finite[finite.r_slope_ln.notna()]
    slope_r_ln = float((r_finite.ecolab_slope_log10 * math.log(10) - r_finite.r_slope_ln).abs().max())
    slope_r_log10 = float((r_finite.ecolab_slope_log10 - r_finite.r_slope_ln / math.log(10)).abs().max())
    _check_rel("M1 stage1 R slope max log10", slope_r_log10, x["stage1"]["r_slope_max_log10"], 0.01)
    _check_rel("M1 stage1 R slope max ln", slope_r_ln, x["stage1"]["r_slope_max_ln"], 0.01)
    se_r = float(((r_se_finite.ecolab_se_log10 * math.log(10) - r_se_finite.r_se_ln).abs()
                  / r_se_finite.r_se_ln.abs()).max())
    _check_rel("M1 stage1 R SE max relative", se_r, x["stage1"]["r_se_max"], 0.04)
    stored = max(float((s1.r_slope_ln - s1.r_stored_slope_ln).abs().max()),
                 float((s1.r_se_ln - s1.r_stored_se_ln).abs().max()))
    _check("M1 stage1 R rerun matches stored table", stored, x["stage1"]["r_stored_max"], 0.0)

    scipy_csv = pd.read_csv(_require(base / "stage2_ecolab_vs_scipy.csv"))
    r_csv = pd.read_csv(_require(base / "stage2_ecolab_vs_r_nls.csv"))
    pp_f_csv = pd.read_csv(_require(base / "stage2_ecolab_vs_pypesto_f.csv"))
    pp_chi2_csv = pd.read_csv(_require(base / "stage2_ecolab_vs_pypesto_chi2.csv"))
    ecolab_res = json.loads(_require(base / "results" / "stage2_ecolab.json").read_text(encoding="utf-8"))
    scipy_res = json.loads(_require(base / "results" / "stage2_scipy.json").read_text(encoding="utf-8"))
    pypesto_res = json.loads(_require(base / "results" / "stage2_pypesto.json").read_text(encoding="utf-8"))
    r_nls = pd.read_csv(_require(base / "inputs" / "r_nls_results.csv"))
    _check("M1 stage2 files", len(ecolab_res), 23, 0)
    _check("M1 stage2 cells", sum(len(v) for v in ecolab_res.values()), x["stage2"]["cells"], 0)
    _check("M1 stage2 SciPy comparable cells", len(scipy_csv), x["stage2"]["scipy"]["cells"], 0)
    _check("M1 stage2 R nls comparable cells", len(r_csv), x["stage2"]["r_nls"]["cells"], 0)
    _check("M1 stage2 pyPESTO F comparable cells", len(pp_f_csv), x["stage2"]["pypesto_f"]["cells"], 0)
    _check("M1 stage2 pyPESTO chi2 comparable cells", len(pp_chi2_csv),
           x["stage2"]["pypesto_chi2"]["cells"], 0)

    def _stage2_maxima(df):
        params = ("psiMax", "psiMin", "kappa", "zMIC")
        pmax = max(float(df[f"rel_{p}"].max()) for p in params)
        smax = float(df["rel_sse"].max())
        ci_cols = [c for c in df.columns if c.startswith("rel_ci_")]
        imax = float(df[ci_cols].max().max())
        return pmax, smax, imax, ci_cols

    pmax, smax, imax, _ = _stage2_maxima(scipy_csv)
    _check_rel("M1 stage2 SciPy parameter max", pmax, x["stage2"]["scipy"]["param_max"], 0.01)
    _check_rel("M1 stage2 SciPy SSE max", smax, x["stage2"]["scipy"]["sse_max"], 0.01)
    _check_rel("M1 stage2 SciPy interval max", imax, x["stage2"]["scipy"]["interval_max"], 0.02)

    pmax, smax, imax, ci_cols = _stage2_maxima(r_csv)
    _check_rel("M1 stage2 R nls parameter max", pmax, x["stage2"]["r_nls"]["param_max"], 0.01)
    _check_rel("M1 stage2 R nls SSE max", smax, x["stage2"]["r_nls"]["sse_max"], 0.02)
    medians = r_csv[ci_cols].median()
    _check_round("M1 stage2 R nls interval median min", float(medians.min()), 1e-5, 5)
    _check_rel("M1 stage2 R nls interval median max", float(medians.max()),
               x["stage2"]["r_nls"]["median_max"], 0.01)
    _check_rel("M1 stage2 R nls psiMin upper max", float(r_csv["rel_ci_psiMin_high"].max()),
               x["stage2"]["r_nls"]["psiMin_high_max"], 0.02)
    _check_rel("M1 stage2 R nls zMIC upper max", float(r_csv["rel_ci_zMIC_high"].max()),
               x["stage2"]["r_nls"]["zMIC_high_max"], 0.01)
    outlier = r_csv[(r_csv.file == x["stage2"]["r_nls"]["outlier_file"])
                    & (r_csv.method == x["stage2"]["r_nls"]["outlier_method"])]
    if len(outlier) != 1:
        raise SystemExit("FAIL M1 stage2 R nls outlier cell missing")
    outlier = outlier.iloc[0]
    _check_rel("M1 stage2 R nls outlier ratio", float(outlier["rel_ci_zMIC_low"]),
               x["stage2"]["r_nls"]["outlier"], 0.01)
    _check_rel("M1 stage2 R nls outlier EcoLab bound", float(outlier["a_ci_zMIC_low"]),
               x["stage2"]["r_nls"]["outlier_ecolab"], 0.001)
    _check_rel("M1 stage2 R nls outlier R bound", float(outlier["b_ci_zMIC_low"]),
               x["stage2"]["r_nls"]["outlier_r"], 0.01)
    r_fail = r_nls[(r_nls.file == x["stage2"]["r_fail_file"])
                   & (r_nls.method == x["stage2"]["r_fail_method"])]
    if len(r_fail) != 1 or r_fail.iloc[0]["status"] != "NOT_ASSESSED":
        raise SystemExit("FAIL M1 stage2 R nls non-convergence cell")
    print("OK  M1 stage2 R nls non-convergence cell: 22_3_2015_WT_Gen.txt WLS NOT_ASSESSED")
    local = r_nls[(r_nls.file == x["stage2"]["not_assessed_file"])
                  & (r_nls.method == x["stage2"]["not_assessed_method"])]
    if len(local) != 1:
        raise SystemExit("FAIL M1 stage2 R nls local-optimum cell missing")
    _check_rel("M1 stage2 R nls local-optimum SSE", float(local.iloc[0]["sse"]),
               x["stage2"]["r_nls"]["local_opt_sse"], 0.001)
    ecolab_cell = ecolab_res[x["stage2"]["not_assessed_file"]][x["stage2"]["not_assessed_method"]]
    scipy_cell = scipy_res[x["stage2"]["not_assessed_file"]][x["stage2"]["not_assessed_method"]]
    pypesto_cell = pypesto_res[x["stage2"]["not_assessed_file"]][x["stage2"]["not_assessed_method"]]
    if ecolab_cell["status"] != "NOT_ASSESSED":
        raise SystemExit("FAIL M1 stage2 EcoLab NOT_ASSESSED cell status")
    print("OK  M1 stage2 EcoLab NOT_ASSESSED cell: 19_3_2015_WT_Spec.txt WLS")
    _check_rel("M1 stage2 EcoLab NOT_ASSESSED SSE", float(ecolab_cell["sse"]),
               x["stage2"]["not_assessed_sse_ecolab"], 0.001)
    _check_rel("M1 stage2 SciPy NOT_ASSESSED-cell SSE", float(scipy_cell["sse"]),
               x["stage2"]["not_assessed_sse_scipy"], 0.001)
    _check_rel("M1 stage2 pyPESTO NOT_ASSESSED-cell SSE", float(pypesto_cell["sse"]),
               x["stage2"]["not_assessed_sse_scipy"], 0.001)
    _check_rel("M1 stage2 EcoLab NOT_ASSESSED SSE vs R local optimum", float(ecolab_cell["sse"]),
               x["stage2"]["r_nls"]["ecolab_sse"], 0.001)

    pmax, smax, imax, ci_cols = _stage2_maxima(pp_f_csv)
    _check_rel("M1 stage2 pyPESTO F parameter max", pmax, x["stage2"]["pypesto_f"]["param_max"], 0.01)
    _check_rel("M1 stage2 pyPESTO F SSE max", smax, x["stage2"]["pypesto_f"]["sse_max"], 0.01)
    _check_rel("M1 stage2 pyPESTO F interval max", imax, x["stage2"]["pypesto_f"]["interval_max"], 0.01)
    medians_pct = pp_f_csv[ci_cols].median() * 100.0
    _check_round("M1 stage2 pyPESTO F interval median min percent", float(medians_pct.min()), 0.2, 1)
    _check_round("M1 stage2 pyPESTO F interval median max percent", float(medians_pct.max()), 0.5, 1)

    pmax, smax, imax, _ = _stage2_maxima(pp_chi2_csv)
    _check_rel("M1 stage2 pyPESTO chi2 interval max", imax,
               x["stage2"]["pypesto_chi2"]["interval_max"], 0.01)

    params = ("psiMax", "psiMin", "kappa", "zMIC")
    n_cells = 0
    pmax = smax = imax = 0.0
    for fname, methods in scipy_res.items():
        for method, a in methods.items():
            b = pypesto_res[fname][method]
            if a["status"] != "OK" or b["status"] != "OK":
                continue
            n_cells += 1
            for p in params:
                pmax = max(pmax, abs(a["parameters"][p] - b["parameters"][p]) / abs(b["parameters"][p]))
            smax = max(smax, abs(a["sse"] - b["sse"]) / abs(b["sse"]))
            for p in params:
                for side in ("low", "high"):
                    av = a["profile_intervals"][p][side]
                    bv = b["profile_intervals_f"][p][side]
                    imax = max(imax, abs(av - bv) / abs(bv))
    _check("M1 stage2 SciPy vs pyPESTO cells", n_cells, x["stage2"]["scipy_vs_pypesto"]["cells"], 0)
    _check_rel("M1 stage2 SciPy vs pyPESTO parameter max", pmax,
               x["stage2"]["scipy_vs_pypesto"]["param_max"], 0.01)
    _check_rel("M1 stage2 SciPy vs pyPESTO SSE max", smax,
               x["stage2"]["scipy_vs_pypesto"]["sse_max"], 0.01)
    _check_rel("M1 stage2 SciPy vs pyPESTO interval max", imax,
               x["stage2"]["scipy_vs_pypesto"]["interval_max"], 0.01)

    drc = pd.read_csv(_require(base / "functional_drc_vs_ecolab.csv"))
    _check("M1 functional drc cells", len(drc), x["functional"]["drc"]["cells"], 0)
    drc_medians = {p: float(drc[f"rel_{p}"].median()) for p in params}
    _check_round("M1 functional drc median min", min(drc_medians.values()),
                 x["functional"]["drc"]["median_min"], 6)
    _check_round("M1 functional drc median max", max(drc_medians.values()),
                 x["functional"]["drc"]["median_max"], 6)
    cx = drc[(drc.file == "19_3_2015_WT_CX.txt") & (drc.method == "OLS")]
    gen = drc[(drc.file == "19_3_2015_WT_Gen.txt") & (drc.method == "OLS")]
    if len(cx) != 1 or len(gen) != 1:
        raise SystemExit("FAIL M1 functional drc boundary rows missing")
    _check_rel("M1 functional drc CX zMIC", float(cx.iloc[0]["rel_zMIC"]),
               x["functional"]["drc"]["cx_zmic"], 0.02)
    _check_rel("M1 functional drc CX zMIC stored", float(cx.iloc[0]["b_zMIC"]),
               x["functional"]["drc"]["cx_zmic_drc"], 0.01)
    _check_rel("M1 functional drc Gen psiMin", float(gen.iloc[0]["rel_psiMin"]),
               x["functional"]["drc"]["gen_psimin"], 0.01)
    _check_rel("M1 functional drc Gen psiMin stored", float(gen.iloc[0]["b_psiMin"]),
               x["functional"]["drc"]["gen_psimin_drc"], 0.01)
    _check_rel("M1 functional drc Gen kappa", float(gen.iloc[0]["rel_kappa"]),
               x["functional"]["drc"]["gen_kappa"], 0.01)
    _check_rel("M1 functional drc Gen psiMax", float(gen.iloc[0]["rel_psiMax"]),
               x["functional"]["drc"]["gen_psimax"], 0.02)

    od = pd.read_csv(_require(base / "functional_od_comparison.csv"))
    _check("M1 functional PhysioFit curves", len(od), x["functional"]["physiofit"]["curves"], 0)
    _check("M1 functional PhysioFit OK", int((od.physiofit_status == "OK").sum()),
           x["functional"]["physiofit"]["curves"], 0)
    _check("M1 functional EcoLab OD OK", int((od.ecolab_status == "FIT_COMPLETED").sum()),
           x["functional"]["physiofit"]["curves"], 0)
    _check_rel("M1 functional PhysioFit growth min", float(od.physiofit_growth_rate_per_h.min()),
               x["functional"]["physiofit"]["growth_min"], 0.01)
    _check_rel("M1 functional PhysioFit growth max", float(od.physiofit_growth_rate_per_h.max()),
               x["functional"]["physiofit"]["growth_max"], 0.01)
    _check_rel("M1 functional EcoLab psiMax min", float(od.ecolab_psiMax_ln_per_h.min()),
               x["functional"]["physiofit"]["ecolab_psimax_min"], 0.01)
    _check_rel("M1 functional EcoLab psiMax max", float(od.ecolab_psiMax_ln_per_h.max()),
               x["functional"]["physiofit"]["ecolab_psimax_max"], 0.01)
    _check_rel("M1 functional growth rel diff median", float(od.growth_rate_rel_diff.median()),
               x["functional"]["physiofit"]["growth_rel_median"], 0.01)
    _check_rel("M1 functional PhysioFit RMSE min", float(od.physiofit_rmse.min()),
               x["functional"]["physiofit"]["rmse_min"], 0.01)
    _check_rel("M1 functional PhysioFit RMSE max", float(od.physiofit_rmse.max()),
               x["functional"]["physiofit"]["rmse_max"], 0.01)
    _check_rel("M1 functional EcoLab RMSE min", float(od.ecolab_rmse.min()),
               x["functional"]["physiofit"]["ecolab_rmse_min"], 0.01)
    _check_rel("M1 functional EcoLab RMSE max", float(od.ecolab_rmse.max()),
               x["functional"]["physiofit"]["ecolab_rmse_max"], 0.01)
    _check_rel("M1 functional RMSE ratio median", float(od.rmse_ratio.median()),
               x["functional"]["physiofit"]["rmse_ratio_median"], 0.01)


def _m2_metrics(trials: pd.DataFrame):
    valid = _bools(trials["valid"])
    tv = trials[valid]
    boundary = _bools(tv["boundary"])
    bm = tv[boundary]
    return {
        "n": len(trials),
        "valid": int(valid.sum()),
        "valid_rate": float(valid.mean()),
        "marginal": float(tv["coverage_f"].mean()),
        "joint": float(tv["joint_f"].mean()),
        "boundary_rate": float(boundary.mean()),
        "boundary_marginal": float(bm["coverage_f"].mean()),
        "boundary_joint": float(bm["joint_f"].mean()),
        "dropped": float(trials["dropped_groups"].mean()),
        "retained": float(trials["n_groups"].mean()),
        "per_param": [float(_bools(tv[f"covered_f_{p}"]).mean())
                      for p in ("psiMax", "psiMin", "kappa", "zMIC")],
        "by_m": {int(m): float(g["coverage_f"].mean()) for m, g in tv.groupby("m")},
    }


def _m2_calibration(evidence: Path, expected=EXPECTED):
    base = evidence / "r6.2.3" / "m2"
    x = expected["m2"]
    manifest = json.loads(_require(base / "manifest.json").read_text(encoding="utf-8"))
    validation_metrics = json.loads(_require(base / "validation_metrics.json").read_text(encoding="utf-8"))
    calibration_metrics = json.loads(_require(base / "calibration_metrics.json").read_text(encoding="utf-8"))
    paired = pd.read_csv(_require(base / "validation_paired.csv"))
    selection = json.loads(_require(base / "selection.json").read_text(encoding="utf-8"))
    decision = json.loads(_require(base / "validation_decision.json").read_text(encoding="utf-8"))
    seed_blocks = manifest["seed_blocks"]
    _check("M2 bootstrap seed", validation_metrics["bootstrap"]["seed"], x["bootstrap_seed"], 0)
    _check("M2 calibration bootstrap seed", calibration_metrics["bootstrap"]["seed"],
           x["bootstrap_seed"], 0)
    _check("M2 bootstrap B", validation_metrics["bootstrap"]["B"], x["bootstrap_B"], 0)
    _check("M2 replicates per block", seed_blocks["replicates_per_block"], x["replicates"], 0)
    _check("M2 calibration replicate start", seed_blocks["calibration"]["replicate_start"],
           x["calibration_ids"][0], 0)
    _check("M2 calibration replicate end", seed_blocks["calibration"]["replicate_end"],
           x["calibration_ids"][1], 0)
    _check("M2 validation replicate start", seed_blocks["validation"]["replicate_start"],
           x["validation_ids"][0], 0)
    _check("M2 validation replicate end", seed_blocks["validation"]["replicate_end"],
           x["validation_ids"][1], 0)
    _check("M2 calibration datasets", seed_blocks["calibration"]["n_datasets"],
           x["block_datasets"], 0)
    _check("M2 validation datasets", seed_blocks["validation"]["n_datasets"],
           x["block_datasets"], 0)
    _check_eq("M2 selected method", selection["selected"], x["selected"])
    _check_eq("M2 decision selected method", decision["selected"], x["selected"])
    _check_eq("M2 decision success", decision["success"], True)
    _check("M2 calibration candidate variants", len(calibration_metrics["candidates"]) - 1,
           x["candidates"], 0)
    _check("M2 validation candidates", len(validation_metrics["candidates"]), 2, 0)
    spec = selection["selected_spec"]
    _check_eq("M2 selected guard", spec["guard"], "drop_high_cens")
    _check_eq("M2 selected SE method", spec["se_method"], "observed")
    _check("M2 selected max censored fraction", spec["max_censored_fraction"], 0.75, 0)
    _check("M2 selected sigma floor", spec["sigma_floor"], 1e-4, 0)

    val_base = pd.read_csv(_require(base / "validation" / "baseline" / "r07_tobit_lod_trials.csv.gz"))
    val_sel = pd.read_csv(_require(base / "validation" / "drop_high_cens_0.75" / "r07_tobit_lod_trials.csv.gz"))
    cal_base = pd.read_csv(_require(base / "calibration" / "baseline" / "r07_tobit_lod_trials.csv.gz"))
    cal_sel = pd.read_csv(_require(base / "calibration" / "drop_high_cens_0.75" / "r07_tobit_lod_trials.csv.gz"))
    for label, df, start in (("validation baseline", val_base, 600),
                             ("validation selected", val_sel, 600),
                             ("calibration baseline", cal_base, 500),
                             ("calibration selected", cal_sel, 500)):
        _check(f"M2 {label} rows", len(df), x["block_datasets"], 0)
        _check(f"M2 {label} truths", df["scenario"].nunique(), 8, 0)
        _check_eq(f"M2 {label} m values", sorted(int(v) for v in df["m"].unique()),
                  [5, 8, 12, 20, 40])
        _check(f"M2 {label} replicates per m",
               int(df.groupby("m")["replicate"].nunique().min()), x["replicates"], 0)
        _check(f"M2 {label} replicate start", int(df["replicate"].min()), start, 0)
        _check(f"M2 {label} replicate end", int(df["replicate"].max()), start + 19, 0)

    vb = _m2_metrics(val_base)
    vs = _m2_metrics(val_sel)
    cb = _m2_metrics(cal_base)
    cs = _m2_metrics(cal_sel)
    for label, got, want in (("validation baseline", vb, x["validation"]["baseline"]),
                             ("validation selected", vs, x["validation"]["selected"]),
                             ("calibration baseline", cb, x["calibration"]["baseline"]),
                             ("calibration selected", cs, x["calibration"]["selected"])):
        _check(f"M2 {label} n", got["n"], want["n"], 0)
        _check(f"M2 {label} valid", got["valid"], want["valid"], 0)
        _check(f"M2 {label} marginal", got["marginal"], want["marginal"], 6e-5)
        _check(f"M2 {label} joint", got["joint"], want["joint"], 6e-5)
        _check(f"M2 {label} boundary marginal", got["boundary_marginal"],
               want["boundary_marginal"], 6e-5)
        _check(f"M2 {label} boundary joint", got["boundary_joint"], want["boundary_joint"], 6e-5)
        if "boundary_rate" in want:
            _check(f"M2 {label} boundary rate", got["boundary_rate"], want["boundary_rate"], 6e-5)
        _check(f"M2 {label} dropped", got["dropped"], want["dropped"], 0.005)
        _check(f"M2 {label} retained", got["retained"], want["retained"], 0.005)
        if "per_param" in want:
            for p, g, w in zip(("psiMax", "psiMin", "kappa", "zMIC"), got["per_param"],
                               want["per_param"]):
                _check(f"M2 {label} {p} coverage", g, w, 6e-5)
        if "by_m" in want:
            for m, w in want["by_m"].items():
                _check(f"M2 {label} m={m} marginal", got["by_m"][m], w, 6e-5)
    _check("M2 validation baseline valid rate", vb["valid_rate"], 1.0, 1e-12)
    _check("M2 validation selected valid rate", vs["valid_rate"], 1.0, 1e-12)

    overall = paired[paired.subset == "overall"]
    if len(overall) != 1:
        raise SystemExit("FAIL M2 paired overall row missing")
    overall = overall.iloc[0]
    _check("M2 paired n", int(overall["n_pairs"]), 800, 0)
    _check("M2 paired delta marginal", float(overall["diff_marginal"]),
           x["validation"]["paired_delta"], 6e-5)
    _check("M2 paired delta CI low", float(overall["diff_marginal_ci_low"]),
           x["validation"]["paired_ci"][0], 6e-5)
    _check("M2 paired delta CI high", float(overall["diff_marginal_ci_high"]),
           x["validation"]["paired_ci"][1], 6e-5)
    _check("M2 extra dropped groups", vs["dropped"] - vb["dropped"],
           x["validation"]["extra_dropped"], 0.005)

    vm = {row["candidate"]: row for row in validation_metrics["overall"]}
    cm = {row["candidate"]: row for row in calibration_metrics["overall"]}
    sel = vm["drop_high_cens_0.75"]
    base_row = vm["baseline"]
    _check("M2 validation JSON baseline marginal", base_row["marginal"], vb["marginal"], 1e-9)
    _check("M2 validation JSON baseline joint", base_row["joint"], vb["joint"], 1e-9)
    _check("M2 validation JSON baseline boundary rate", base_row["boundary_rate"],
           vb["boundary_rate"], 1e-9)
    _check("M2 validation JSON baseline dropped", base_row["mean_dropped_groups"],
           vb["dropped"], 1e-9)
    _check("M2 validation JSON baseline retained", base_row["mean_retained_groups"],
           vb["retained"], 1e-9)
    _check("M2 validation JSON selected marginal", sel["marginal"], vs["marginal"], 1e-9)
    _check("M2 validation JSON selected joint", sel["joint"], vs["joint"], 1e-9)
    _check("M2 validation JSON selected boundary rate", sel["boundary_rate"],
           vs["boundary_rate"], 1e-9)
    _check("M2 validation JSON selected dropped", sel["mean_dropped_groups"], vs["dropped"], 1e-9)
    _check("M2 validation JSON selected retained", sel["mean_retained_groups"], vs["retained"], 1e-9)
    for p, g, key in zip(("psiMax", "psiMin", "kappa", "zMIC"), vs["per_param"],
                         ("cov_psiMax", "cov_psiMin", "cov_kappa", "cov_zMIC")):
        _check(f"M2 validation JSON selected {p}", sel[key], g, 1e-9)
    for p, g, key in zip(("psiMax", "psiMin", "kappa", "zMIC"), vb["per_param"],
                         ("cov_psiMax", "cov_psiMin", "cov_kappa", "cov_zMIC")):
        _check(f"M2 validation JSON baseline {p}", base_row[key], g, 1e-9)
    cal_base_row = cm["baseline"]
    cal_sel_row = cm["drop_high_cens_0.75"]
    _check("M2 calibration JSON baseline marginal", cal_base_row["marginal"], cb["marginal"], 1e-9)
    _check("M2 calibration JSON baseline joint", cal_base_row["joint"], cb["joint"], 1e-9)
    _check("M2 calibration JSON baseline dropped", cal_base_row["mean_dropped_groups"],
           cb["dropped"], 1e-9)
    _check("M2 calibration JSON baseline retained", cal_base_row["mean_retained_groups"],
           cb["retained"], 1e-9)
    _check("M2 calibration JSON selected marginal", cal_sel_row["marginal"], cs["marginal"], 1e-9)
    _check("M2 calibration JSON selected joint", cal_sel_row["joint"], cs["joint"], 1e-9)
    _check("M2 calibration JSON selected dropped", cal_sel_row["mean_dropped_groups"],
           cs["dropped"], 1e-9)
    _check("M2 calibration JSON selected retained", cal_sel_row["mean_retained_groups"],
           cs["retained"], 1e-9)
    val_by_m = {(row["candidate"], int(row["m"])): row for row in validation_metrics["by_m"]}
    m5 = val_by_m[("drop_high_cens_0.75", 5)]
    _check("M2 validation JSON selected m=5 marginal", m5["marginal"], vs["by_m"][5], 1e-9)
    _check("M2 validation selected m=5 marginal CI low", m5["marginal_ci_low"],
           x["validation"]["selected"]["by_m_ci"][5][0], 6e-5)
    _check("M2 validation selected m=5 marginal CI high", m5["marginal_ci_high"],
           x["validation"]["selected"]["by_m_ci"][5][1], 6e-5)
    _check("M2 validation selected marginal CI low", sel["marginal_ci_low"],
           x["validation"]["selected"]["marginal_ci"][0], 6e-5)
    _check("M2 validation selected marginal CI high", sel["marginal_ci_high"],
           x["validation"]["selected"]["marginal_ci"][1], 6e-5)
    _check("M2 validation selected joint CI low", sel["joint_ci_low"],
           x["validation"]["selected"]["joint_ci"][0], 6e-5)
    _check("M2 validation selected joint CI high", sel["joint_ci_high"],
           x["validation"]["selected"]["joint_ci"][1], 6e-5)
    _check("M2 validation selected boundary marginal CI low", sel["boundary_marginal_ci_low"],
           x["validation"]["selected"]["boundary_marginal_ci"][0], 6e-5)
    _check("M2 validation selected boundary marginal CI high", sel["boundary_marginal_ci_high"],
           x["validation"]["selected"]["boundary_marginal_ci"][1], 6e-5)
    _check("M2 validation selected boundary joint CI low", sel["boundary_joint_ci_low"],
           x["validation"]["selected"]["boundary_joint_ci"][0], 6e-5)
    _check("M2 validation selected boundary joint CI high", sel["boundary_joint_ci_high"],
           x["validation"]["selected"]["boundary_joint_ci"][1], 6e-5)


def _m4_misspecification(evidence: Path, expected=EXPECTED):
    base = evidence / "r6.2.3" / "m4"
    x = expected["m4"]
    summary_json = json.loads(_require(base / "m4_summary.json").read_text(encoding="utf-8"))
    trials = pd.read_csv(_require(base / "m4_trials.csv.gz"))
    joint = pd.read_csv(_require(base / "m4_joint.csv.gz"))
    summary = pd.read_csv(_require(base / "m4_summary.csv"))
    per_param = pd.read_csv(_require(base / "m4_per_parameter.csv"))
    deviations = pd.read_csv(_require(base / "m4_scenario_deviations.csv"))
    _check("M4 seed", summary_json["seed"], x["seed"], 0)
    _check("M4 replicates", summary_json["replicates"], x["replicates"], 0)
    _check_eq("M4 m values", summary_json["mList"], x["m_values"])
    _check("M4 scenarios", len(summary_json["scenarios"]), x["scenarios"], 0)
    _check("M4 methods", len(summary_json["methods"]), x["methods"], 0)
    _check("M4 truths", len(summary_json["truths"]), x["truths"], 0)
    datasets = trials[["scenario", "truth_index", "m", "replicate"]].drop_duplicates()
    _check("M4 unique datasets", len(datasets), x["datasets"], 0)
    _check("M4 parameter records", len(trials), x["records"], 0)
    _check("M4 cells", len(summary), x["cells"], 0)
    _check("M4 scenarios in trials", trials["scenario"].nunique(), x["scenarios"], 0)
    _check("M4 methods in trials", trials["method"].nunique(), x["methods"], 0)
    _check("M4 truths in trials", trials["truth_index"].nunique(), x["truths"], 0)
    _check_eq("M4 m values in trials", sorted(int(v) for v in trials["m"].unique()), x["m_values"])
    _check("M4 replicates in trials", trials["replicate"].nunique(), x["replicates"], 0)
    _check("M4 valid rate minimum", float(trials["valid"].astype(bool).mean()), 1.0, 1e-12)
    _check("M4 all cells valid rate", float(summary["valid_rate"].min()), 1.0, 1e-12)
    _check("M4 all cells valid dataset rate", float(summary["valid_dataset_rate"].min()),
           1.0, 1e-12)
    _check("M4 all cells valid datasets", int(summary["valid_datasets"].min()), 600, 0)
    _check("M4 all cells datasets", int(summary["datasets"].max()), 600, 0)
    _check("M4 all cells parameter records", int(summary["parameter_records"].max()), 2400, 0)
    _check("M4 joint valid rate", float(joint["valid_all"].astype(bool).mean()), 1.0, 1e-12)

    def _cell(scenario, m, method):
        t = trials[(trials.scenario == scenario) & (trials.m == m) & (trials.method == method)]
        j = joint[(joint.scenario == scenario) & (joint.m == m) & (joint.method == method)]
        if len(t) == 0 or len(j) == 0:
            raise SystemExit(f"FAIL M4 cell missing: {scenario} m={m} {method}")
        return t, j

    def _cell_metrics(scenario, m, method):
        t, j = _cell(scenario, m, method)
        return {
            "marginal": float(t["covered_f"].astype(bool).mean()),
            "joint": float(j["joint_f"].astype(bool).mean()),
            "boundary": float(j["boundary"].astype(bool).mean()),
            "mhk": float(t["covered_hksj"].astype(bool).mean()),
            "lr": float(t["covered_lr"].astype(bool).mean()),
            "rmse": float(np.sqrt(np.mean((t["estimate"] - t["truth"]) ** 2))),
        }

    for scenario, method, marginal, joint_c, boundary, mhk, rmse in x["table14"]:
        got = _cell_metrics(scenario, 12, method)
        _check(f"M4 table14 {scenario} {method} marginal", got["marginal"], marginal, 5e-4)
        _check(f"M4 table14 {scenario} {method} joint", got["joint"], joint_c, 5e-4)
        _check(f"M4 table14 {scenario} {method} boundary", got["boundary"], boundary, 5e-4)
        _check(f"M4 table14 {scenario} {method} mHK", got["mhk"], mhk, 5e-4)
        _check(f"M4 table14 {scenario} {method} RMSE", got["rmse"], rmse, 5e-4)
        row = summary[(summary.scenario == scenario) & (summary.m == 12)
                      & (summary.method == method)]
        if len(row) != 1:
            raise SystemExit(f"FAIL M4 summary row missing: {scenario} {method}")
        row = row.iloc[0]
        _check(f"M4 summary {scenario} {method} marginal", float(row["marginal_f_coverage"]),
               marginal, 5e-4)
        _check(f"M4 summary {scenario} {method} joint", float(row["joint_f_coverage"]),
               joint_c, 5e-4)
        _check(f"M4 summary {scenario} {method} boundary", float(row["boundary_rate"]),
               boundary, 5e-4)
        _check(f"M4 summary {scenario} {method} mHK", float(row["marginal_hksj_coverage"]),
               mhk, 5e-4)
        _check(f"M4 summary {scenario} {method} RMSE", float(row["rmse"]), rmse, 5e-4)

    text = x["text"]
    for label, scenario, m, method, key in (
        ("iso eb", "isomorphic", 12, "adaptive-eb", "iso_eb"),
        ("iso ols", "isomorphic", 12, "OLS", "iso_ols"),
        ("trend045 ols", "variance_trend_0.45", 12, "OLS", "trend045_ols"),
        ("trend045 eb", "variance_trend_0.45", 12, "adaptive-eb", "trend045_eb"),
        ("trend090 ols", "variance_trend_0.90", 12, "OLS", "trend090_ols"),
        ("trend090 wls", "variance_trend_0.90", 12, "WLS", "trend090_wls"),
        ("trend090 fixed", "variance_trend_0.90", 12, "fixed", "trend090_fixed"),
        ("trend090 adaptive", "variance_trend_0.90", 12, "adaptive", "trend090_adaptive"),
        ("trend090 eb", "variance_trend_0.90", 12, "adaptive-eb", "trend090_eb"),
        ("trend090 m5 eb", "variance_trend_0.90", 5, "adaptive-eb", "trend090_m5_eb"),
        ("nu2 eb", "shape_5pl_nu2", 12, "adaptive-eb", "nu2_eb"),
        ("nu05 eb", "shape_5pl_nu0.5", 12, "adaptive-eb", "nu05_eb"),
        ("biphasic eb", "shape_biphasic_mix", 12, "adaptive-eb", "biphasic_eb"),
    ):
        got = _cell_metrics(scenario, m, method)
        _check(f"M4 text {label} marginal", got["marginal"], text[key][0], 5e-4)
        _check(f"M4 text {label} joint", got["joint"], text[key][1], 5e-4)
        _check(f"M4 text {label} boundary", got["boundary"], text[key][2], 5e-4)

    for label, scenario, key in (("nu2", "shape_5pl_nu2", "nu2_range"),
                                 ("nu05", "shape_5pl_nu0.5", "nu05_range"),
                                 ("biphasic", "shape_biphasic_mix", "biphasic_range")):
        cells = [_cell_metrics(scenario, 12, m)
                 for m in ("OLS", "WLS", "fixed", "adaptive", "adaptive-eb")]
        marg = [c["marginal"] for c in cells]
        jnt = [c["joint"] for c in cells]
        _check(f"M4 text {label} marginal min", min(marg), text[key][0], 5e-4)
        _check(f"M4 text {label} marginal max", max(marg), text[key][1], 5e-4)
        _check(f"M4 text {label} joint min", min(jnt), text[key][2], 5e-4)
        _check(f"M4 text {label} joint max", max(jnt), text[key][3], 5e-4)

    for scenario, wants in x["per_param"].items():
        t, _ = _cell(scenario, 12, "adaptive-eb")
        for p, want in zip(("psiMax", "psiMin", "kappa", "zMIC"), wants):
            got = float(t[t.parameter == p]["covered_f"].astype(bool).mean())
            _check(f"M4 per-param {scenario} {p}", got, want, 5e-4)
            row = per_param[(per_param.scenario == scenario) & (per_param.m == 12)
                            & (per_param.method == "adaptive-eb") & (per_param.parameter == p)]
            if len(row) != 1:
                raise SystemExit(f"FAIL M4 per-parameter row missing: {scenario} {p}")
            _check(f"M4 per-parameter CSV {scenario} {p}", float(row.iloc[0]["coverage_f"]),
                   want, 5e-4)

    for label, scenario, key in (("nu2", "shape_5pl_nu2", "mhk_lr_nu2"),
                                 ("biphasic", "shape_biphasic_mix", "mhk_lr_biphasic")):
        got = _cell_metrics(scenario, 12, "adaptive-eb")
        _check(f"M4 text {label} F", got["marginal"], text[key][0], 5e-4)
        _check(f"M4 text {label} mHK", got["mhk"], text[key][1], 5e-4)
        _check(f"M4 text {label} LR", got["lr"], text[key][2], 5e-4)

    for method, key in (("OLS", "mhk_trend090_ols"), ("adaptive-eb", "mhk_trend090_eb")):
        got = _cell_metrics("variance_trend_0.90", 12, method)
        _check(f"M4 text mHK trend0.90 {method} mHK", got["mhk"], text[key][0], 5e-4)
        _check(f"M4 text mHK trend0.90 {method} F", got["marginal"], text[key][1], 5e-4)

    shape_cells = [_cell_metrics(sc, 12, m)
                   for sc in ("shape_5pl_nu2", "shape_5pl_nu0.5", "shape_biphasic_mix")
                   for m in ("OLS", "WLS", "fixed", "adaptive", "adaptive-eb")]
    _check("M4 shape boundary min", min(c["boundary"] for c in shape_cells),
           text["shape_boundary_range"][0], 5e-4)
    _check("M4 shape boundary max", max(c["boundary"] for c in shape_cells),
           text["shape_boundary_range"][1], 5e-4)

    for label, scenario, key in (("nu2", "shape_5pl_nu2", "nu2_eb_vs_ols"),
                                 ("biphasic", "shape_biphasic_mix", "biphasic_eb_vs_ols")):
        _check(f"M4 text {label} adaptive-eb vs OLS eb",
               _cell_metrics(scenario, 12, "adaptive-eb")["marginal"], text[key][0], 5e-4)
        _check(f"M4 text {label} adaptive-eb vs OLS ols",
               _cell_metrics(scenario, 12, "OLS")["marginal"], text[key][1], 5e-4)

    dev = x["deviations"]

    def _dev(scenario, col):
        return deviations[deviations.scenario == scenario][col]

    _check("M4 deviation trend0.45 noise ratio",
           float(_dev("variance_trend_0.45", "noise_scale_ratio").iloc[0]),
           dev["trend045_noise_ratio"], 0.005)
    _check("M4 deviation trend0.45 variance ratio",
           float(_dev("variance_trend_0.45", "noise_variance_ratio").iloc[0]),
           dev["trend045_var_ratio"], 0.05)
    _check("M4 deviation trend0.90 noise ratio",
           float(_dev("variance_trend_0.90", "noise_scale_ratio").iloc[0]),
           dev["trend090_noise_ratio"], 0.005)
    _check("M4 deviation trend0.90 variance ratio",
           float(_dev("variance_trend_0.90", "noise_variance_ratio").iloc[0]),
           dev["trend090_var_ratio"], 0.05)
    for label, scenario, key in (("nu2", "shape_5pl_nu2", "nu2"),
                                 ("nu05", "shape_5pl_nu0.5", "nu05"),
                                 ("biphasic", "shape_biphasic_mix", "biphasic")):
        _check_round(f"M4 deviation {label} raw max min",
                     float(_dev(scenario, "raw_max_abs").min()), dev[f"{key}_raw_max"][0], 3)
        _check_round(f"M4 deviation {label} raw max max",
                     float(_dev(scenario, "raw_max_abs").max()), dev[f"{key}_raw_max"][1], 3)
        _check_round(f"M4 deviation {label} rel max min percent",
                     float(_dev(scenario, "raw_max_rel_psimax").min()) * 100,
                     dev[f"{key}_rel_max"][0], 0)
        _check_round(f"M4 deviation {label} rel max max percent",
                     float(_dev(scenario, "raw_max_rel_psimax").max()) * 100,
                     dev[f"{key}_rel_max"][1], 0)
        _check_round(f"M4 deviation {label} fit RMSE min",
                     float(_dev(scenario, "fit_rmse").min()), dev[f"{key}_fit_rmse"][0], 3)
        _check_round(f"M4 deviation {label} fit RMSE max",
                     float(_dev(scenario, "fit_rmse").max()), dev[f"{key}_fit_rmse"][1], 3)
        _check_round(f"M4 deviation {label} kappa bias min percent",
                     float(_dev(scenario, "rel_bias_kappa").min()) * 100,
                     dev[f"{key}_kappa_bias"][0], 1)
        _check_round(f"M4 deviation {label} kappa bias max percent",
                     float(_dev(scenario, "rel_bias_kappa").max()) * 100,
                     dev[f"{key}_kappa_bias"][1], 1)


def _m3_external_search(evidence: Path, expected=EXPECTED):
    base = evidence / "r6.2.3" / "m3"
    x = expected["m3"]
    payload = json.loads(_require(base / "candidates.json").read_text(encoding="utf-8"))
    candidates = payload["candidates"]
    usable = [c for c in candidates if c.get("status") in
              ("admitted_to_usable_list", "usable_but_large_archive",
               "admitted_to_usable_list_with_caveats")]
    _check("M3 usable candidates", len(usable), x["usable_candidates"], 0)
    _check_eq("M3 usable candidate ids", sorted(c["id"] for c in usable),
              sorted(x["usable_ids"]))
    unresolved = [c for c in candidates if c.get("status") == "source_unresolved_kept"]
    _check("M3 unresolved candidates", len(unresolved), x["unresolved_candidates"], 0)
    _check_eq("M3 unresolved ids", sorted(c["id"] for c in unresolved),
              sorted(x["unresolved_ids"]))
    print("OK  M3 external data search: 3 usable candidates, 16 A: groups and BW25113 unresolved")


_M5_NAMES = ("psiMax", "psiMin", "kappa", "zMIC")
_M5_FULL_BOX_WIDTH = math.log(20.0 / 0.001)


def _m5_metrics(trials: pd.DataFrame):
    valid = _bools(trials["valid"])
    tv = trials[valid].reset_index(drop=True)
    boundary = _bools(tv["boundary"])
    covered = np.column_stack([_bools(tv[f"covered_f_{p}"]) for p in _M5_NAMES])
    ci_ok = np.column_stack([_bools(tv[f"ci_ok_{p}"]) for p in _M5_NAMES])
    ci_bound = np.column_stack([_bools(tv[f"ci_at_bound_{p}"]) for p in _M5_NAMES]) & ci_ok
    ok_flat = ci_ok.ravel()
    bound_flat = ci_bound.ravel()
    covered_flat = covered.ravel()
    any_bound = _bools(tv["ci_any_at_bound"])
    nb_ds = _bools(tv["ci_all_ok"]) & ~any_bound
    out = {
        "n": len(trials),
        "valid": int(valid.sum()),
        "valid_rate": float(valid.mean()),
        "marginal": float(tv["coverage_f"].mean()),
        "joint": float(tv["joint_f"].mean()),
        "boundary_rate": float(boundary.mean()),
        "boundary_marginal": float(tv.loc[boundary, "coverage_f"].mean()),
        "boundary_joint": float(tv.loc[boundary, "joint_f"].mean()),
        "interior_marginal": float(tv.loc[~boundary, "coverage_f"].mean()),
        "interior_joint": float(tv.loc[~boundary, "joint_f"].mean()),
        "dropped": float(trials["dropped_groups"].mean()),
        "retained": float(trials["n_groups"].mean()),
        "interval_boundary_rate": float(bound_flat[ok_flat].mean()),
        "interval_any_boundary_rate": float(any_bound.mean()),
        "nonboundary_coverage": float(covered_flat[ok_flat & ~bound_flat].mean()),
        "boundary_interval_coverage": float(covered_flat[ok_flat & bound_flat].mean()),
        "n_nonboundary_intervals": int((ok_flat & ~bound_flat).sum()),
        "n_boundary_intervals": int((ok_flat & bound_flat).sum()),
        "n_nonboundary_datasets": int(nb_ds.sum()),
        "n_boundary_datasets": int(any_bound.sum()),
        "nonboundary_dataset_coverage": float(tv.loc[nb_ds, "coverage_f"].mean()),
        "psiMin_full_box": int((tv["ci_width_log_psiMin"].to_numpy(float)
                                >= 0.999 * _M5_FULL_BOX_WIDTH).sum()),
        "per_param": {},
    }
    for j, p in enumerate(_M5_NAMES):
        ok_j = ci_ok[:, j]
        bound_j = ci_bound[:, j]
        out["per_param"][p] = {
            "coverage": float(covered[:, j].mean()),
            "boundary_rate": float(bound_j[ok_j].mean()),
            "nonboundary_coverage": float(covered[ok_j & ~bound_j, j].mean()),
            "n_nonboundary": int((ok_j & ~bound_j).sum()),
            "n_boundary": int((ok_j & bound_j).sum()),
        }
    return out


def _m5_interval_width(evidence: Path, expected=EXPECTED):
    base = evidence / "r6.2.3" / "m5"
    x = expected["m5"]
    manifest = json.loads(_require(base / "manifest.json").read_text(encoding="utf-8"))
    prereg = _require(base / "preregistration.sha256", "evidence file").read_text(encoding="utf-8")
    metrics = json.loads(_require(base / "m5_metrics.json").read_text(encoding="utf-8"))
    decision = json.loads(_require(base / "m5_decision.json").read_text(encoding="utf-8"))
    by_m_csv = pd.read_csv(_require(base / "m5_by_m.csv"))
    by_param_csv = pd.read_csv(_require(base / "m5_by_parameter.csv"))
    paired_csv = pd.read_csv(_require(base / "m5_paired.csv"))
    metrics_csv = pd.read_csv(_require(base / "m5_metrics.csv"))
    _check_eq("M5 preregistration sha256", manifest["preregistration"]["sha256"],
              x["preregistration_sha256"])
    _check_eq("M5 preregistration file sha256", prereg.split()[0], x["preregistration_sha256"])
    _check_eq("M5 frozen utc", manifest["preregistration"]["frozen_utc"], x["frozen_utc"])
    sb = manifest["seed_blocks"]
    _check("M5 simulation seed", int(sb["simulation_seed"]), x["seed"], 0)
    _check("M5 replicates per block", int(sb["replicates_per_block"]), x["replicates"], 0)
    _check("M5 replicate start", int(sb["new_block"]["replicate_start"]), x["block_ids"][0], 0)
    _check("M5 replicate end", int(sb["new_block"]["replicate_end"]), x["block_ids"][1], 0)
    _check("M5 block datasets", int(sb["new_block"]["n_datasets_per_method"]),
           x["block_datasets"], 0)
    _check("M5 bootstrap B", int(metrics["bootstrap"]["B"]), x["bootstrap_B"], 0)
    _check("M5 bootstrap seed", int(metrics["bootstrap"]["seed"]), x["bootstrap_seed"], 0)
    _check_eq("M5 decision candidate", decision["candidate"], x["candidate_method"])
    _check_eq("M5 decision classification", decision["classification"], x["classification"])
    _check("M5 decision median width ratio", decision["median_width_ratio"],
           x["paired"]["median_width_ratio"], 6e-5)
    _check("M5 decision materiality bound", decision["materiality_bound_width_ratio"],
           x["materiality_bound"], 0)
    for key in x["criteria"]:
        _check_eq(f"M5 criterion {key}", decision["criteria"][key], True)
    _check_eq("M5 replication criteria pass", decision["replication_criteria_pass"], True)
    _check_eq("M5 informativeness criteria pass", decision["informativeness_criteria_pass"], True)

    base_df = pd.read_csv(_require(base / "block_700_719" / "baseline" /
                                   "r07_tobit_lod_trials.csv.gz"))
    cand_df = pd.read_csv(_require(base / "block_700_719" / x["candidate_method"] /
                                   "r07_tobit_lod_trials.csv.gz"))
    for label, df in (("baseline", base_df), ("candidate", cand_df)):
        _check(f"M5 {label} rows", len(df), x["block_datasets"], 0)
        _check(f"M5 {label} truths", df["scenario"].nunique(), 8, 0)
        _check_eq(f"M5 {label} m values", sorted(int(v) for v in df["m"].unique()),
                  [5, 8, 12, 20, 40])
        _check(f"M5 {label} replicates per m",
               int(df.groupby("m")["replicate"].nunique().min()), x["replicates"], 0)
        _check(f"M5 {label} replicate start", int(df["replicate"].min()), x["block_ids"][0], 0)
        _check(f"M5 {label} replicate end", int(df["replicate"].max()), x["block_ids"][1], 0)

    mb = _m5_metrics(base_df)
    mc = _m5_metrics(cand_df)
    for label, got, want in (("baseline", mb, x["baseline"]), ("candidate", mc, x["candidate"])):
        _check(f"M5 {label} n", got["n"], want["n"], 0)
        _check(f"M5 {label} valid", got["valid"], want["valid"], 0)
        for key in ("marginal", "joint", "boundary_rate", "boundary_marginal",
                    "boundary_joint", "interior_marginal", "interior_joint",
                    "interval_boundary_rate", "interval_any_boundary_rate",
                    "nonboundary_coverage", "boundary_interval_coverage",
                    "nonboundary_dataset_coverage"):
            _check(f"M5 {label} {key}", got[key], want[key], 6e-5)
        for key in ("dropped", "retained"):
            _check(f"M5 {label} {key}", got[key], want[key], 0.005)
        for key in ("n_nonboundary_intervals", "n_boundary_intervals",
                    "n_nonboundary_datasets", "n_boundary_datasets", "psiMin_full_box"):
            _check(f"M5 {label} {key}", got[key], want[key], 0)
        for p, want_p in want["per_param"].items():
            got_p = got["per_param"][p]
            for key in ("coverage", "boundary_rate", "nonboundary_coverage"):
                _check(f"M5 {label} {p} {key}", got_p[key], want_p[key], 6e-5)
            for key in ("n_nonboundary", "n_boundary"):
                _check(f"M5 {label} {p} {key}", got_p[key], want_p[key], 0)

    overall = {row["method"]: row for row in metrics["overall"]}
    for label, key in (("baseline", "baseline"), ("candidate", x["candidate_method"])):
        row = overall[key]
        want = x[label]
        _check(f"M5 JSON {label} marginal", row["marginal"], want["marginal"], 6e-5)
        _check(f"M5 JSON {label} joint", row["joint"], want["joint"], 6e-5)
        _check(f"M5 JSON {label} boundary rate", row["boundary_rate"],
               want["boundary_rate"], 6e-5)
        _check(f"M5 JSON {label} dropped", row["mean_dropped_groups"], want["dropped"], 0.005)
        _check(f"M5 JSON {label} retained", row["mean_retained_groups"], want["retained"], 0.005)
        _check(f"M5 JSON {label} interval boundary rate", row["interval_boundary_rate"],
               want["interval_boundary_rate"], 6e-5)
        _check(f"M5 JSON {label} nonboundary coverage", row["nonboundary_coverage"],
               want["nonboundary_coverage"], 6e-5)
        _check(f"M5 JSON {label} median log width", row["median_log_width"],
               want["median_log_width"], 6e-5)
        _check(f"M5 JSON {label} nonboundary dataset coverage",
               row["nonboundary_dataset_coverage"], want["nonboundary_dataset_coverage"], 6e-5)
        _check(f"M5 JSON {label} n nonboundary datasets", row["n_nonboundary_datasets"],
               want["n_nonboundary_datasets"], 0)
        _check(f"M5 JSON {label} n boundary datasets", row["n_boundary_datasets"],
               want["n_boundary_datasets"], 0)
    by_m_json = {(row["method"], int(row["m"])): row for row in metrics["by_m"]}
    for m_val, want in x["by_m"].items():
        row = by_m_json[(x["candidate_method"], m_val)]
        _check(f"M5 JSON m={m_val} marginal", row["marginal"], want["marginal"], 6e-5)
        _check(f"M5 JSON m={m_val} joint", row["joint"], want["joint"], 6e-5)
        _check(f"M5 JSON m={m_val} dropped", row["mean_dropped_groups"], want["dropped"], 0.005)
    by_param_json = {(row["method"], row["parameter"]): row for row in metrics["by_parameter"]}
    for label, key in (("baseline", "baseline"), ("candidate", x["candidate_method"])):
        for p, want_p in x[label]["per_param"].items():
            row = by_param_json[(key, p)]
            _check(f"M5 JSON {label} {p} coverage", row["coverage"], want_p["coverage"], 6e-5)
            _check(f"M5 JSON {label} {p} boundary rate", row["interval_boundary_rate"],
                   want_p["boundary_rate"], 6e-5)
            _check(f"M5 JSON {label} {p} nonboundary coverage",
                   row["nonboundary_coverage"], want_p["nonboundary_coverage"], 6e-5)
            _check(f"M5 JSON {label} {p} median log width", row["median_log_width"],
                   want_p["median_log_width"], 6e-5)
            _check(f"M5 JSON {label} {p} n nonboundary", row["n_nonboundary"],
                   want_p["n_nonboundary"], 0)
            _check(f"M5 JSON {label} {p} n boundary", row["n_boundary"],
                   want_p["n_boundary"], 0)
    paired_json = {row["subset"]: row for row in metrics["paired"]}
    overall_p = paired_json["overall"]
    _check("M5 JSON paired n", int(overall_p["n_pairs"]), x["paired"]["n_pairs"], 0)
    _check("M5 JSON paired delta marginal", overall_p["diff_marginal"],
           x["paired"]["delta_marginal"], 6e-5)
    _check("M5 JSON paired delta marginal CI low", overall_p["diff_marginal_ci_low"],
           x["paired"]["delta_marginal_ci"][0], 6e-5)
    _check("M5 JSON paired delta marginal CI high", overall_p["diff_marginal_ci_high"],
           x["paired"]["delta_marginal_ci"][1], 6e-5)
    _check("M5 JSON paired delta joint", overall_p["diff_joint"],
           x["paired"]["delta_joint"], 6e-5)
    _check("M5 JSON paired delta joint CI low", overall_p["diff_joint_ci_low"],
           x["paired"]["delta_joint_ci"][0], 6e-5)
    _check("M5 JSON paired delta joint CI high", overall_p["diff_joint_ci_high"],
           x["paired"]["delta_joint_ci"][1], 6e-5)
    _check("M5 JSON paired extra dropped", overall_p["diff_dropped_groups"],
           x["paired"]["extra_dropped"], 0.005)
    _check("M5 JSON paired median width ratio", overall_p["median_width_ratio"],
           x["paired"]["median_width_ratio"], 6e-5)
    _check("M5 JSON paired median width ratio CI low", overall_p["median_width_ratio_ci_low"],
           x["paired"]["median_width_ratio_ci"][0], 6e-5)
    _check("M5 JSON paired median width ratio CI high", overall_p["median_width_ratio_ci_high"],
           x["paired"]["median_width_ratio_ci"][1], 6e-5)
    _check("M5 JSON paired median log width ratio", overall_p["median_log_width_ratio_log"],
           x["paired"]["median_width_ratio_log"], 6e-5)
    _check("M5 JSON paired delta interval boundary rate",
           overall_p["diff_interval_boundary_rate"],
           x["paired"]["delta_interval_boundary_rate"], 6e-5)
    _check("M5 JSON paired delta nonboundary coverage",
           overall_p["diff_nonboundary_coverage"],
           x["paired"]["delta_nonboundary_coverage"], 6e-5)
    for p, want in x["paired"]["by_param_width_ratio"].items():
        _check(f"M5 JSON paired width ratio {p}", overall_p[f"median_width_ratio_{p}"],
               want, 6e-5)
    for m_val, want in x["by_m"].items():
        row = paired_json[f"m={m_val}"]
        _check(f"M5 JSON paired width ratio m={m_val}", row["median_width_ratio"],
               want["width_ratio"], 6e-5)

    for label, key in (("baseline", "baseline"), ("candidate", x["candidate_method"])):
        row = metrics_csv[metrics_csv["method"] == key].iloc[0]
        _check(f"M5 metrics.csv {label} marginal", row["marginal"],
               x[label]["marginal"], 6e-5)
        _check(f"M5 metrics.csv {label} joint", row["joint"], x[label]["joint"], 6e-5)
    for m_val, want in x["by_m"].items():
        row = by_m_csv[(by_m_csv["method"] == x["candidate_method"]) &
                       (by_m_csv["m"] == m_val)].iloc[0]
        _check(f"M5 by_m.csv m={m_val} marginal", row["marginal"], want["marginal"], 6e-5)
        _check(f"M5 by_m.csv m={m_val} joint", row["joint"], want["joint"], 6e-5)
        _check(f"M5 by_m.csv m={m_val} dropped", row["mean_dropped_groups"],
               want["dropped"], 0.005)
    for label, key in (("baseline", "baseline"), ("candidate", x["candidate_method"])):
        for p, want_p in x[label]["per_param"].items():
            row = by_param_csv[(by_param_csv["method"] == key) &
                               (by_param_csv["parameter"] == p)].iloc[0]
            _check(f"M5 by_parameter.csv {label} {p} coverage", row["coverage"],
                   want_p["coverage"], 6e-5)
            _check(f"M5 by_parameter.csv {label} {p} boundary rate",
                   row["interval_boundary_rate"], want_p["boundary_rate"], 6e-5)
            _check(f"M5 by_parameter.csv {label} {p} nonboundary coverage",
                   row["nonboundary_coverage"], want_p["nonboundary_coverage"], 6e-5)
            _check(f"M5 by_parameter.csv {label} {p} median log width",
                   row["median_log_width"], want_p["median_log_width"], 6e-5)
    for m_val, want in x["by_m"].items():
        row = paired_csv[paired_csv["subset"] == f"m={m_val}"].iloc[0]
        _check(f"M5 paired.csv m={m_val} width ratio", row["median_width_ratio"],
               want["width_ratio"], 6e-5)
    row = paired_csv[paired_csv["subset"] == "overall"].iloc[0]
    _check("M5 paired.csv overall width ratio", row["median_width_ratio"],
           x["paired"]["median_width_ratio"], 6e-5)
    print("OK  M5 interval-width experiment: block 700-719, 800 datasets per method, "
          "coverage, boundary and width-ratio evidence verified")


def _m5_paper(paper: Path, expected=EXPECTED):
    x = expected["m5"]
    sec4a = _require(paper / "src" / "sec4a.typ", "manuscript file").read_text(encoding="utf-8")
    sec6 = _require(paper / "src" / "sec6.typ", "manuscript file").read_text(encoding="utf-8")
    main_typ = _require(paper / "main.typ", "manuscript file").read_text(encoding="utf-8")
    for needle in (
        "Five limits must be read with this result.",
        "Table 10. Pre-specified interval-width experiment",
        "Table 11. Per-parameter interval-width results",
        "0.8416 to 0.9653", "0.5787 to 0.9038", "1.14 (1.11–1.17)",
        "53.7%", "0.9568 (0.9444–0.9680)", "96.6%", "77.6%",
        "0.5926 (16/27", "0.7143, 5/7", "1.53 (1.40–1.72)",
        "0.9609–0.9703", x["preregistration_sha256"], x["frozen_utc"],
        "0.3717 (100/269)", "5.53 / 15.47", "8.68 / 12.32",
        "0.9350 → 0.9663", "0.0262 → 0.0012", "1.0565", "0.9422 → 0.9662",
        "0.6550 → 0.9637", "0.6637 → 0.9663", "1.4310", "0.3717 → 0.5926",
        "0.8700 → 0.9650", "0.5687 → 0.6925", "1.1686", "0.8783 → 0.9797",
        "0.9062 → 0.9663", "0.2188 → 0.4888", "1.3171", "0.8896 → 0.9487",
    ):
        if needle not in sec4a:
            raise SystemExit(f"FAIL M5 paper text missing: {needle!r}")
    for needle in ("0.8416 to 0.9653", "53.7%", "96.6% for $psi_min$"):
        if needle not in main_typ:
            raise SystemExit(f"FAIL M5 abstract missing: {needle!r}")
    for needle in ("0.8416 to 0.9653", "96.6% for $psi_min$"):
        if needle not in sec6:
            raise SystemExit(f"FAIL M5 conclusion missing: {needle!r}")
    m = re.search(
        r'#text\(weight: "bold", font: "PT Sans", size: 11pt\)\[Abstract\]\s*\n'
        r'\s*#v\(0\.2em\)\s*\n\s*(.*?)\n\s*#v\(0\.35em\)', main_typ, re.S)
    if not m:
        raise SystemExit("FAIL abstract block not found in paper/main.typ")
    words = len(m.group(1).split())
    if words > 250:
        raise SystemExit(f"FAIL abstract word count {words} exceeds 250")
    if "26 optimisation starts" in sec4a:
        raise SystemExit("FAIL Table 12 still reports 26 optimisation starts")
    if "All 16 optimisation starts converged" not in sec4a:
        raise SystemExit("FAIL Table 12 missing 16 optimisation starts")
    print(f"OK  M5 paper text, abstract length ({words} words) and Table 12 starts match evidence")


def _paper_table_numbering(paper: Path):
    main_typ = _require(paper / "main.typ", "manuscript file").read_text(encoding="utf-8")
    includes = re.findall(r'#include\s+"([^"]+)"', main_typ)
    if not includes:
        raise SystemExit("FAIL paper/main.typ has no #include entries")
    text = ""
    for rel in includes:
        text += _require(paper / rel, "manuscript file").read_text(encoding="utf-8") + "\n"
    captions = [int(n) for n in re.findall(r"caption:\s*\[Table (\d+)\.", text)]
    if captions != list(range(1, len(captions) + 1)):
        raise SystemExit(f"FAIL paper table captions are not consecutive: {captions}")
    appendix = [int(n) for n in re.findall(r"caption:\s*\[Table A(\d+)\.", text)]
    if appendix != list(range(1, len(appendix) + 1)):
        raise SystemExit(f"FAIL appendix table captions are not consecutive: {appendix}")
    refs = {int(n) for n in re.findall(r"Table (\d+)", text)}
    extra = refs - set(range(1, len(captions) + 1))
    if extra:
        raise SystemExit(f"FAIL paper references undefined tables: {sorted(extra)}")
    refs_a = {int(n) for n in re.findall(r"Table A(\d+)", text)}
    extra_a = refs_a - set(range(1, len(appendix) + 1))
    if extra_a:
        raise SystemExit(f"FAIL paper references undefined appendix tables: {sorted(extra_a)}")
    print(f"OK  paper tables numbered 1-{len(captions)} plus A1-A{len(appendix)}")


def _test_counts(evidence: Path, paper: Path):
    sec4a = _require(paper / "src" / "sec4a.typ", "manuscript file").read_text(encoding="utf-8")
    sec4c = _require(paper / "src" / "sec4c.typ", "manuscript file").read_text(encoding="utf-8")
    node_row = re.search(
        r"\[Node full suite\],\s*\[(\d+)\],\s*\[(\d+) passed, (\d+) failed, (\d+) skipped on Node\.js ([0-9.]+);",
        sec4a)
    py_row = re.search(
        r"\[Python full suite\],\s*\[(\d+)\],\s*\[(\d+) passed on Python ([0-9.]+);", sec4a)
    if not node_row or not py_row:
        raise SystemExit("FAIL Table 1 test-count rows not found in paper/src/sec4a.typ")
    node_total, node_pass, node_fail, node_skip, node_version = node_row.groups()
    py_total, py_pass, py_version = py_row.groups()
    node_text = re.search(
        r"JavaScript suite ran (\d+) tests on Node\.js ([0-9.]+), with (\d+) passed, (\d+) failed and (\d+) skipped",
        sec4c)
    py_text = re.search(r"full Python suite passed (\d+) tests on Python ([0-9.]+)", sec4c)
    if not node_text or not py_text:
        raise SystemExit("FAIL test-count sentences not found in paper/src/sec4c.typ")
    npm_log = _require(evidence / "r6.2.3" / "r52" / "npm-test-final.log",
                       "test log").read_text(encoding="utf-8")
    pytest_log = _require(evidence / "r6.2.3" / "r52" / "pytest-final.log",
                          "test log").read_text(encoding="utf-8")
    m_tests = re.search(r"^# tests (\d+)$", npm_log, re.M)
    m_pass = re.search(r"^# pass (\d+)$", npm_log, re.M)
    m_fail = re.search(r"^# fail (\d+)$", npm_log, re.M)
    m_skip = re.search(r"^# skipped (\d+)$", npm_log, re.M)
    m_line = re.search(r"Node tests: (\d+) passed, (\d+) failed, (\d+) cancelled, (\d+) skipped",
                       npm_log)
    if not all((m_tests, m_pass, m_fail, m_skip, m_line)):
        raise SystemExit("FAIL Node test summary not found in npm-test-final.log")
    last_line = [line for line in pytest_log.splitlines() if line.strip()][-1]
    m_py = re.search(r"(\d+) passed", last_line)
    if not m_py:
        raise SystemExit("FAIL pytest summary not found in pytest-final.log")
    if "failed" in last_line:
        raise SystemExit(f"FAIL pytest summary reports failures: {last_line}")
    env = json.loads(_require(evidence / "r6.2.3" / "baseline" / "environment.json")
                     .read_text(encoding="utf-8"))
    _check_eq("Table 1 Node version matches environment", node_version, env["node"]["version"])
    _check_eq("Table 1 Python version matches environment", py_version, env["python"]["version"])
    _check_eq("sec4c Node version matches Table 1", node_text.group(2), node_version)
    _check_eq("sec4c Python version matches Table 1", py_text.group(2), py_version)
    _check("Node tests log vs Table 1", int(m_tests.group(1)), int(node_total), 0)
    _check("Node passed log vs Table 1", int(m_pass.group(1)), int(node_pass), 0)
    _check("Node failed log vs Table 1", int(m_fail.group(1)), int(node_fail), 0)
    _check("Node skipped log vs Table 1", int(m_skip.group(1)), int(node_skip), 0)
    _check("Node summary line passed vs Table 1", int(m_line.group(1)), int(node_pass), 0)
    _check("Node summary line skipped vs Table 1", int(m_line.group(4)), int(node_skip), 0)
    _check("Python passed log vs Table 1", int(m_py.group(1)), int(py_pass), 0)
    _check("Python total log vs Table 1", int(m_py.group(1)), int(py_total), 0)
    _check("sec4c Node total vs Table 1", int(node_text.group(1)), int(node_total), 0)
    _check("sec4c Node passed vs Table 1", int(node_text.group(3)), int(node_pass), 0)
    _check("sec4c Node skipped vs Table 1", int(node_text.group(5)), int(node_skip), 0)
    _check("sec4c Python total vs Table 1", int(py_text.group(1)), int(py_total), 0)
    print("OK  test counts read from R52 logs and matched to Table 1")


def _seeds(evidence: Path, paper: Path):
    sec3 = _require(paper / "src" / "sec3.typ", "manuscript file").read_text(encoding="utf-8")
    sec4a = _require(paper / "src" / "sec4a.typ", "manuscript file").read_text(encoding="utf-8")
    base = evidence / "r6.2.3"
    m1_scipy = json.loads(_require(base / "m1" / "results" / "independent_scipy_summary.json")
                          .read_text(encoding="utf-8"))
    m1_pypesto = json.loads(_require(base / "m1" / "results" / "pypesto_summary.json")
                            .read_text(encoding="utf-8"))
    m1_physiofit = json.loads(_require(base / "m1" / "results" / "physiofit_od.json")
                              .read_text(encoding="utf-8"))
    m2_manifest = json.loads(_require(base / "m2" / "manifest.json").read_text(encoding="utf-8"))
    m2_val_metrics = json.loads(_require(base / "m2" / "validation_metrics.json")
                                .read_text(encoding="utf-8"))
    m2_cal_metrics = json.loads(_require(base / "m2" / "calibration_metrics.json")
                                .read_text(encoding="utf-8"))
    m2_val_base = json.loads(_require(base / "m2" / "validation" / "baseline" / "r07_tobit_lod.json")
                             .read_text(encoding="utf-8"))
    m2_val_sel = json.loads(_require(base / "m2" / "validation" / "drop_high_cens_0.75" / "r07_tobit_lod.json")
                            .read_text(encoding="utf-8"))
    m2_cal_base = json.loads(_require(base / "m2" / "calibration" / "baseline" / "r07_tobit_lod.json")
                             .read_text(encoding="utf-8"))
    m2_cal_sel = json.loads(_require(base / "m2" / "calibration" / "drop_high_cens_0.75" / "r07_tobit_lod.json")
                            .read_text(encoding="utf-8"))
    m4_summary = json.loads(_require(base / "m4" / "m4_summary.json").read_text(encoding="utf-8"))
    e1_configs = {}
    for name in ("production-aligned", "tobit-lod", "tobit-confirmatory", "real-r06", "tobit-parity"):
        e1_configs[name] = json.loads(_require(base / "e1" / name / "config.json")
                                      .read_text(encoding="utf-8"))
    m1_seed = int(m1_scipy["seed"])
    _check("M1 pyPESTO seed", int(m1_pypesto["seed"]), m1_seed, 0)
    _check("M1 PhysioFit seed", int(m1_physiofit["seed"]), m1_seed, 0)
    m2_seed = int(m2_manifest["seed_blocks"]["simulation_seed"])
    for label, payload in (("validation baseline", m2_val_base),
                           ("validation selected", m2_val_sel),
                           ("calibration baseline", m2_cal_base),
                           ("calibration selected", m2_cal_sel)):
        _check(f"M2 {label} seed", int(payload["seed"]), m2_seed, 0)
    m2_boot = int(m2_val_metrics["bootstrap"]["seed"])
    _check("M2 calibration bootstrap seed", int(m2_cal_metrics["bootstrap"]["seed"]),
           m2_boot, 0)
    m4_seed = int(m4_summary["seed"])
    e1_seed = int(e1_configs["production-aligned"]["seed"])
    _check("E1 production-aligned seed vs M2 manifest", e1_seed, m2_seed, 0)
    _check("E1 production-aligned replicates",
           int(e1_configs["production-aligned"]["replicates"]), 60, 0)
    _check("E1 production-aligned workers",
           int(e1_configs["production-aligned"]["workers"]), 8, 0)
    for name in ("tobit-lod", "tobit-confirmatory", "real-r06"):
        _check(f"E1 {name} seed", int(e1_configs[name]["seed"]), e1_seed, 0)
    _check("E1 tobit-lod replicates", int(e1_configs["tobit-lod"]["replicates"]), 20, 0)
    _check("E1 tobit-confirmatory replicates",
           int(e1_configs["tobit-confirmatory"]["replicates"]), 100, 0)

    m = re.search(r"same-data benchmarks used seed (\d+)", sec4a)
    if not m:
        raise SystemExit("FAIL paper sec4a missing same-data benchmark seed sentence")
    _check("paper same-data benchmark seed vs M1", int(m.group(1)), m1_seed, 0)
    m = re.search(r"Tobit calibration experiment used seed (\d+) with dataset-cluster bootstrap seed (\d+)",
                  sec4a)
    if not m:
        raise SystemExit("FAIL paper sec4a missing Tobit calibration seed sentence")
    _check("paper Tobit calibration seed vs M2", int(m.group(1)), m2_seed, 0)
    _check("paper calibration bootstrap seed vs M2", int(m.group(2)), m2_boot, 0)
    m = re.search(r"misspecification study used seed (\d+)", sec4a)
    if not m:
        raise SystemExit("FAIL paper sec4a missing misspecification seed sentence")
    _check("paper misspecification seed vs M4", int(m.group(1)), m4_seed, 0)
    m = re.search(r"matching run configuration records seed (\d+), (\d+) replicates and (\w+) workers",
                  sec4a)
    if not m:
        raise SystemExit("FAIL paper sec4a missing E1 run configuration sentence")
    _check("paper E1 seed vs config", int(m.group(1)), e1_seed, 0)
    _check("paper E1 replicates vs config", int(m.group(2)),
           int(e1_configs["production-aligned"]["replicates"]), 0)
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    if m.group(3) not in words:
        raise SystemExit(f"FAIL paper E1 workers word not recognised: {m.group(3)!r}")
    _check("paper E1 workers vs config", words[m.group(3)],
           int(e1_configs["production-aligned"]["workers"]), 0)
    m = re.search(r"Seeds include (.+?)\.", sec3)
    if not m:
        raise SystemExit("FAIL paper sec3 missing seed list sentence")
    seed_list = {}
    for item in re.split(r",\s*|\s+and\s+(?=\d)", m.group(1)):
        mm = re.match(r"(\d+) for (.+)", item.strip())
        if mm:
            seed_list[mm.group(2).strip()] = int(mm.group(1))
    for label, want in (("production-aligned and detection-limit simulations", e1_seed),
                        ("the same-data benchmarks", m1_seed),
                        ("the misspecification study", m4_seed),
                        ("the calibration bootstrap", m2_boot)):
        if label not in seed_list:
            raise SystemExit(f"FAIL paper sec3 seed list missing {label!r}")
        _check(f"paper sec3 seed {label}", seed_list[label], want, 0)
    print("OK  seeds read from evidence manifests and matched to paper")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2],
                    help="workspace containing evidence/ and paper/ (default: parent of the repository)")
    ap.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1],
                    help="repository root holding docs/ and validation/ (default: this repository)")
    ap.add_argument(
        "--self-check",
        action="store_true",
        help="run repository-side checks (thresholds, archive layout, paper hygiene) without the R07 evidence package",
    )
    args = ap.parse_args(argv)
    root = args.root.resolve()
    evidence = root / "evidence"
    paper = root / "paper"
    source = args.source_root.resolve()
    if args.self_check:
        try:
            _thresholds()
            _archive_layout(source)
            if (source / "paper").is_dir():
                _paper_hygiene(source / "paper")
                paper_status = "paper hygiene"
            else:
                print("SKIP paper hygiene: paper/ is not present in this checkout")
                paper_status = "paper hygiene skipped (paper/ absent)"
        except FileNotFoundError as exc:
            print(f"ERROR {exc}", file=sys.stderr)
            return 1
        print(f"paper_number_check self-check passed: thresholds, archive layout, {paper_status}")
        return 0
    try:
        _thresholds()
        _bound_counts(evidence)
        _interval_log_widths(evidence)
        _production_aligned(evidence)
        _tobit_lod(evidence)
        _width_mechanism_box_boot(evidence)
        _tobit_parity(evidence)
        _box_constrained(evidence)
        _m1_benchmarks(evidence)
        _m2_calibration(evidence)
        _m4_misspecification(evidence)
        _m3_external_search(evidence)
        _m5_interval_width(evidence)
        _test_counts(evidence, paper)
        _seeds(evidence, paper)
        _m5_paper(paper)
        _paper_table_numbering(paper)
        _archive_layout(source)
        _documented_production_values(source, evidence)
        _paper_hygiene(paper)
    except FileNotFoundError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1
    print("all manuscript number checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
