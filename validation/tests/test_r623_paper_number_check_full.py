"""R623 C3: full paper_number_check verification tests.

The full check (without ``--self-check``) must verify the final manuscript and
the R07 evidence package.  These tests build a self-contained synthetic
evidence package that satisfies every full-check assertion, then exercise the
positive and negative paths: a complete package passes; missing evidence files
or manuscript sources fail instead of being skipped; changing an expected value
or an evidence value fails.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import f as f_dist

from validation import paper_number_check as pnc

REPO_ROOT = Path(__file__).resolve().parents[2]

SCENARIOS = list(range(1, 9))
MS = [5, 8, 12, 20, 40]
REGIMES = ["design", "hetero", "hetero+", "outlier", "tau", "ar1", "contam", "trend"]
METHODS = ["OLS", "WLS", "adaptive", "adaptive-eb", "eb-r04"]
PARAMS = ["psiMax", "psiMin", "kappa", "zMIC"]
REPLICATES = list(range(60))

PRODUCTION_M_F = [0.9488, 0.9510, 0.9484, 0.9462, 0.9423]
PRODUCTION_M_JOINT_F = [0.8461, 0.8539, 0.8479, 0.8427, 0.8344]
PRODUCTION_M_JOINT_S = [0.9867, 0.9867, 0.9878, 0.9852, 0.9812]
PRODUCTION_STRUCTURE = {
    "design": [0.9559, 0.9722, 0.8708, 0.9887],
    "hetero": [0.9568, 0.9725, 0.8683, 0.9913],
    "hetero+": [0.9569, 0.9718, 0.8746, 0.9896],
    "outlier": [0.9514, 0.9722, 0.8496, 0.9900],
    "tau": [0.9199, 0.9487, 0.7758, 0.9758],
    "ar1": [0.9533, 0.9706, 0.8667, 0.9904],
    "contam": [0.9360, 0.9615, 0.8129, 0.9700],
    "trend": [0.9484, 0.9679, 0.8412, 0.9883],
}
PRODUCTION_METHOD_F = {"OLS": 0.9413, "WLS": 0.9108, "adaptive": 0.9659,
                       "adaptive-eb": 0.9473, "eb-r04": 0.9472}


def _balanced_counts(row_targets, row_sizes, col_targets, col_sizes, cap):
    """Integer cell counts with the requested row/column totals and a cell cap."""
    rows = [round(t * s) for t, s in zip(row_targets, row_sizes)]
    cols = [round(t * s) for t, s in zip(col_targets, col_sizes)]
    diff = sum(rows) - sum(cols)
    if diff > 0:
        i = max(range(len(rows)), key=lambda k: rows[k])
        rows[i] -= diff
    elif diff < 0:
        i = max(range(len(cols)), key=lambda k: cols[k])
        cols[i] += diff
    total = sum(rows)
    assert total == sum(cols)
    nrows, ncols = len(rows), len(cols)
    counts = [[int(rows[i] * cols[j] // total) for j in range(ncols)] for i in range(nrows)]
    row_def = [rows[i] - sum(counts[i]) for i in range(nrows)]
    col_def = [cols[j] - sum(counts[i][j] for i in range(nrows)) for j in range(ncols)]
    for i in range(nrows):
        for j in range(ncols):
            add = min(row_def[i], col_def[j], cap - counts[i][j])
            counts[i][j] += add
            row_def[i] -= add
            col_def[j] -= add
    assert all(v == 0 for v in row_def), row_def
    assert all(v == 0 for v in col_def), col_def
    return counts


def _spread(total, cells):
    base, rem = divmod(total, cells)
    return [base + (1 if i < rem else 0) for i in range(cells)]


def _write_gz_csv(frame: pd.DataFrame, path: Path):
    with gzip.open(path, "wt", compresslevel=1, newline="") as fh:
        frame.to_csv(fh, index=False)


def _write_m1_fixture(ev: Path):
    base = ev / "r6.2.3" / "m1"
    (base / "results").mkdir(parents=True, exist_ok=True)
    (base / "inputs").mkdir(parents=True, exist_ok=True)
    ln10 = math.log(10)
    rows = []
    for i in range(254):
        ecolab_slope, scipy_slope = 0.3, 0.3
        ecolab_se, scipy_se = 0.05, 0.05
        r_slope_ln = 0.3 * ln10
        r_se_ln = 0.05 * ln10
        if i == 0:
            ecolab_slope = scipy_slope + 6.924237294647639e-09
            ecolab_se = scipy_se * (1.0 + 4.8269453866418986e-08)
            r_slope_ln = ecolab_slope * ln10 - 1.242004805668273e-07
            r_se_ln = ecolab_se * ln10 * (1.0 + 1.2609980843617182e-07)
        elif i < 9:
            r_se_ln = float("nan")
        rows.append({
            "file": f"f{i:03d}.txt", "dose": 1.0,
            "ecolab_status": "ols" if i % 2 == 0 else "tobit",
            "scipy_status": "ols" if i % 2 == 0 else "tobit",
            "r_status": "ols" if i % 2 == 0 else "censReg",
            "ecolab_slope_log10": ecolab_slope, "ecolab_se_log10": ecolab_se,
            "scipy_slope_log10": scipy_slope, "scipy_se_log10": scipy_se,
            "r_slope_ln": r_slope_ln, "r_se_ln": r_se_ln,
            "r_stored_slope_ln": r_slope_ln, "r_stored_se_ln": r_se_ln,
        })
    for i in range(3):
        rows.append({
            "file": f"u{i}.txt", "dose": 1.0,
            "ecolab_status": "unbounded", "scipy_status": "unbounded",
            "r_status": "censReg",
            "ecolab_slope_log10": float("nan"), "ecolab_se_log10": float("nan"),
            "scipy_slope_log10": float("nan"), "scipy_se_log10": float("nan"),
            "r_slope_ln": -7.6 - i, "r_se_ln": float("nan"),
            "r_stored_slope_ln": -7.6 - i, "r_stored_se_ln": float("nan"),
        })
    pd.DataFrame(rows).to_csv(base / "stage1_comparison.csv", index=False)

    ci_cols = [f"rel_ci_{p}_{side}" for p in ("psiMax", "psiMin", "kappa", "zMIC")
               for side in ("low", "high")]

    def _stage2_frame(n, max_param, max_sse):
        out = []
        for i in range(n):
            row = {"file": f"f{i:03d}.txt", "method": "OLS" if i % 2 == 0 else "WLS",
                   "a_status": "GRID_CONSISTENT", "b_status": "OK",
                   "rel_psiMax": 1e-9, "rel_psiMin": 1e-9, "rel_kappa": 1e-9,
                   "rel_zMIC": 1e-9, "rel_sse": 1e-13}
            for c in ci_cols:
                row[c] = 1e-6
            if i == 0:
                row["rel_kappa"] = max_param
                row["rel_sse"] = max_sse
            out.append(row)
        return pd.DataFrame(out)

    scipy_df = _stage2_frame(45, 6.217201157727394e-06, 2.300360090032817e-11)
    for c in ci_cols:
        scipy_df[c] = 2.4563044363994666e-07
    scipy_df.to_csv(base / "stage2_ecolab_vs_scipy.csv", index=False)

    r_df = _stage2_frame(44, 5.694907352064067e-06, 1.5254761978980954e-11)
    for c in ci_cols:
        r_df[c] = 5e-5
    r_df["rel_ci_psiMax_low"] = 6.02954815650495e-06
    r_df["rel_ci_psiMin_low"] = 0.00014969812010704999
    r_df.loc[0, "rel_ci_psiMin_high"] = 0.0344747103463502
    r_df.loc[0, "rel_ci_zMIC_high"] = 0.0475681537087596
    r_df.loc[0, "rel_ci_zMIC_low"] = 71.87778111736465
    r_df.loc[0, "file"] = "22_3_2015_WT_Spec.txt"
    r_df.loc[0, "method"] = "OLS"
    r_df.loc[0, "a_ci_zMIC_low"] = 2.308806
    r_df.loc[0, "b_ci_zMIC_low"] = 0.031681
    r_df.to_csv(base / "stage2_ecolab_vs_r_nls.csv", index=False)

    pp_f = _stage2_frame(45, 5.67778332438192e-06, 2.322188712221614e-11)
    for c in ci_cols:
        pp_f[c] = 0.0025
    pp_f["rel_ci_psiMin_low"] = 0.0015731212994054245
    pp_f["rel_ci_zMIC_low"] = 0.004686022557501022
    pp_f.loc[0, "rel_ci_zMIC_low"] = 0.011984346045140752
    pp_f.to_csv(base / "stage2_ecolab_vs_pypesto_f.csv", index=False)

    pp_chi2 = _stage2_frame(45, 5.67778332438192e-06, 2.322188712221614e-11)
    for c in ci_cols:
        pp_chi2[c] = 0.1
    pp_chi2.loc[0, "rel_ci_psiMax_high"] = 4.014555726428884
    pp_chi2.to_csv(base / "stage2_ecolab_vs_pypesto_chi2.csv", index=False)

    files = [
        "19_3_2015_WT_CIP.txt", "19_3_2015_WT_CT.txt", "19_3_2015_WT_CX.txt",
        "19_3_2015_WT_Chlor.txt", "19_3_2015_WT_Gen.txt", "19_3_2015_WT_Pen.txt",
        "19_3_2015_WT_Spec.txt", "19_3_2015_WT_Tet.txt", "22_3_2015_WT_AZ.txt",
        "22_3_2015_WT_CIP.txt", "22_3_2015_WT_CT.txt", "22_3_2015_WT_CX.txt",
        "22_3_2015_WT_Chlor.txt", "22_3_2015_WT_Gen.txt", "22_3_2015_WT_Pen.txt",
        "22_3_2015_WT_Spec.txt", "22_3_2015_WT_Tet.txt", "22_5_2015_WHOG_CIP.txt",
        "22_5_2015_WHOK_CIP.txt", "22_5_2015_WHOL_CIP.txt", "22_5_2015_WHOM_CIP.txt",
        "22_5_2015_WHON_CIP.txt", "23_3_2015_WT_AZ.txt",
    ]

    def _cell(status="OK", sse=0.5):
        params = {"psiMax": 1.0, "psiMin": -1.0, "kappa": 1.0, "zMIC": 1.0}
        intervals = {p: {"low": 0.9, "high": 1.1} for p in params}
        return {"status": status, "parameters": params, "sse": sse,
                "profile_intervals": intervals}

    ecolab_res, scipy_res, pypesto_res = {}, {}, {}
    for fname in files:
        ecolab_res[fname], scipy_res[fname], pypesto_res[fname] = {}, {}, {}
        for method in ("OLS", "WLS"):
            ecolab_res[fname][method] = _cell("GRID_CONSISTENT", 0.5)
            scipy_res[fname][method] = _cell("OK", 0.5)
            cell = _cell("OK", 0.5)
            cell["profile_intervals_f"] = cell["profile_intervals"]
            pypesto_res[fname][method] = cell
    ecolab_res["19_3_2015_WT_Spec.txt"]["WLS"] = {
        "status": "NOT_ASSESSED",
        "parameters": {"psiMax": 1.0, "psiMin": -1.0, "kappa": 1.0, "zMIC": 1.0},
        "sse": 0.6534970627323493, "profile_intervals": {}}
    scipy_res["19_3_2015_WT_Spec.txt"]["WLS"] = _cell("OK", 0.6534970627321549)
    pypesto_res["19_3_2015_WT_Spec.txt"]["WLS"] = _cell("OK", 0.65349706273216)
    pypesto_res["19_3_2015_WT_Spec.txt"]["WLS"]["profile_intervals_f"] = \
        pypesto_res["19_3_2015_WT_Spec.txt"]["WLS"]["profile_intervals"]
    scipy_res[files[0]]["OLS"]["parameters"]["kappa"] = 1.0
    pypesto_res[files[0]]["OLS"]["parameters"]["kappa"] = 1.0 + 5.394211870355033e-07
    scipy_res[files[0]]["OLS"]["sse"] = 1.0
    pypesto_res[files[0]]["OLS"]["sse"] = 1.0 + 2.1828622188295095e-13
    scipy_res[files[0]]["OLS"]["profile_intervals"]["zMIC"]["low"] = \
        1.0 + 0.011984345013595533
    pypesto_res[files[0]]["OLS"]["profile_intervals_f"]["zMIC"]["low"] = 1.0
    (base / "results" / "stage2_ecolab.json").write_text(json.dumps(ecolab_res), encoding="utf-8")
    (base / "results" / "stage2_scipy.json").write_text(json.dumps(scipy_res), encoding="utf-8")
    (base / "results" / "stage2_pypesto.json").write_text(json.dumps(pypesto_res), encoding="utf-8")
    for name in ("independent_scipy_summary.json", "pypesto_summary.json", "physiofit_od.json"):
        (base / "results" / name).write_text(json.dumps({"seed": 20261227}), encoding="utf-8")

    r_rows = []
    for fname in files:
        for method in ("OLS", "WLS"):
            status, sse = "OK", 0.5
            if fname == "19_3_2015_WT_Spec.txt" and method == "WLS":
                sse = 75026.842308
            if fname == "22_3_2015_WT_Gen.txt" and method == "WLS":
                status, sse = "NOT_ASSESSED", float("nan")
            r_rows.append({"file": fname, "method": method, "status": status, "sse": sse})
    pd.DataFrame(r_rows).to_csv(base / "inputs" / "r_nls_results.csv", index=False)

    drc_rows = []
    for i in range(23):
        drc_rows.append({
            "file": f"f{i:03d}.txt", "method": "OLS",
            "rel_psiMax": 3.9722256636757615e-06, "rel_psiMin": 1.902094515120471e-06,
            "rel_kappa": 6.428716882146103e-06, "rel_zMIC": 2.3157231119013834e-06,
            "b_psiMin": -1.0, "b_zMIC": 0.1})
    drc_rows[0].update({"file": "19_3_2015_WT_CX.txt", "rel_psiMax": 0.003417,
                        "rel_psiMin": 0.003791, "rel_kappa": 0.007255,
                        "rel_zMIC": 0.022694, "b_zMIC": 9.77810009620703e-05})
    drc_rows[1].update({"file": "19_3_2015_WT_Gen.txt", "rel_psiMax": 0.023426,
                        "rel_psiMin": 0.775089, "rel_kappa": 0.080476,
                        "rel_zMIC": 0.038518, "b_psiMin": -204.755457, "b_zMIC": 0.152707})
    pd.DataFrame(drc_rows).to_csv(base / "functional_drc_vs_ecolab.csv", index=False)

    od_rows = []
    for i in range(12):
        frac = i / 11.0
        od_rows.append({
            "unit": f"u{i}", "physiofit_status": "OK", "ecolab_status": "FIT_COMPLETED",
            "physiofit_growth_rate_per_h": 0.065125636480606
            + frac * (0.0663948976842715 - 0.065125636480606),
            "ecolab_psiMax_ln_per_h": 0.9426901359871492
            + frac * (1.004341442999177 - 0.9426901359871492),
            "physiofit_rmse": 0.0524776980890673
            + frac * (0.0558896532687068 - 0.0524776980890673),
            "ecolab_rmse": 0.0069271028135653
            + frac * (0.0080219716710696 - 0.0069271028135653),
            "growth_rate_rel_diff": 0.9327007502245428,
            "rmse_ratio": 7.292044178835944})
    pd.DataFrame(od_rows).to_csv(base / "functional_od_comparison.csv", index=False)


def _write_m2_fixture(ev: Path):
    base = ev / "r6.2.3" / "m2"
    for sub in ("validation/baseline", "validation/drop_high_cens_0.75",
                "calibration/baseline", "calibration/drop_high_cens_0.75"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    ms = [5, 8, 12, 20, 40]

    def _trials(path, m_sums, joint_total, boundary_total, boundary_cov_sum,
                boundary_joint_sum, dropped_total, n_groups_total,
                per_param_counts=None, valid_count=800, replicate_start=600,
                invalid_m=40):
        b_counts = [boundary_total // 5 + (1 if i < boundary_total % 5 else 0)
                    for i in range(5)]
        j_sums = [joint_total // 5 + (1 if i < joint_total % 5 else 0) for i in range(5)]
        valid_per_m = [160 if not (valid_count < 800 and m == invalid_m) else 159 for m in ms]
        bc_min = [max(0.0, m_sums[i] - (valid_per_m[i] - b_counts[i])) for i in range(5)]
        bj_min = [max(0, j_sums[i] - (valid_per_m[i] - b_counts[i])) for i in range(5)]
        bc = list(bc_min)
        steps = int(round((boundary_cov_sum - sum(bc)) * 4))
        if steps < 0:
            raise ValueError("boundary coverage target too small")
        for i in range(5):
            cap = int(round((min(b_counts[i], m_sums[i]) - bc[i]) * 4))
            take = min(steps, cap)
            bc[i] += take / 4.0
            steps -= take
        if steps != 0:
            raise ValueError("could not distribute boundary coverage")
        bj = list(bj_min)
        rem = boundary_joint_sum - sum(bj)
        if rem < 0:
            raise ValueError("boundary joint target too small")
        for i in range(5):
            cap = min(b_counts[i], j_sums[i]) - bj[i]
            take = min(rem, cap)
            bj[i] += take
            rem -= take
        if rem != 0:
            raise ValueError("could not distribute boundary joint")

        def _fill(vals, start, count, total):
            full = int(math.floor(total + 1e-9))
            frac = round(total - full, 2)
            for k in range(count):
                if k < full:
                    vals[start + k] = 1.0
                elif k == full and frac > 0:
                    vals[start + k] = frac

        rows = []
        for gi, m in enumerate(ms):
            n_valid = valid_per_m[gi]
            cov_vals = [0.0] * 160
            joint_vals = [0] * 160
            b = b_counts[gi]
            _fill(cov_vals, 0, b, bc[gi])
            _fill(joint_vals, 0, b, bj[gi])
            _fill(cov_vals, b, n_valid - b, m_sums[gi] - bc[gi])
            _fill(joint_vals, b, n_valid - b, j_sums[gi] - bj[gi])
            for k in range(160):
                valid = k < n_valid
                rows.append({
                    "scenario": (k % 8) + 1, "m": m,
                    "replicate": replicate_start + (k % 20),
                    "method": "adaptive-eb", "valid": valid,
                    "coverage_f": cov_vals[k] if valid else 0.0,
                    "joint_f": joint_vals[k] if valid else 0,
                    "boundary": 1 if (valid and k < b) else 0,
                })
        dropped_vals = []
        base_drop, extra = (5, dropped_total - 5 * 800) if dropped_total < 6000 else (8, dropped_total - 8 * 800)
        for i in range(800):
            dropped_vals.append(base_drop + (1 if i < extra else 0))
        for i, row in enumerate(rows):
            row["dropped_groups"] = dropped_vals[i]
            row["n_groups"] = 21 - dropped_vals[i]
        df = pd.DataFrame(rows)
        if per_param_counts is None:
            per_param_counts = [round(df["coverage_f"].mean() * valid_count)] * 4
        valid_idx = df.index[df["valid"]]
        for p, count in zip(("psiMax", "psiMin", "kappa", "zMIC"), per_param_counts):
            df[f"covered_f_{p}"] = False
            df.loc[valid_idx[:count], f"covered_f_{p}"] = True
        df.to_csv(path, index=False, compression="gzip")

    _trials(base / "validation" / "baseline" / "r07_tobit_lod_trials.csv.gz",
            [141.25, 141.75, 129.25, 132.75, 132.0], 483, 245, 209.0, 168, 4417, 12383,
            per_param_counts=[744, 551, 694, 719], valid_count=800, replicate_start=600)
    _trials(base / "validation" / "drop_high_cens_0.75" / "r07_tobit_lod_trials.csv.gz",
            [147.0, 156.0, 154.25, 155.5, 155.5], 716, 477, 457.25, 428, 6933, 9867,
            per_param_counts=[765, 769, 769, 770], valid_count=800, replicate_start=600)
    _trials(base / "calibration" / "baseline" / "r07_tobit_lod_trials.csv.gz",
            [136.0, 136.0, 136.0, 136.0, 135.75], 487, 236, 197.75, 159, 4476, 12324,
            valid_count=799, replicate_start=500, invalid_m=40)
    _trials(base / "calibration" / "drop_high_cens_0.75" / "r07_tobit_lod_trials.csv.gz",
            [152.0, 154.0, 153.0, 152.25, 153.25], 710, 482, 463.75, 436, 6939, 9861,
            valid_count=800, replicate_start=500)

    for sub in ("validation/baseline", "validation/drop_high_cens_0.75",
                "calibration/baseline", "calibration/drop_high_cens_0.75"):
        (base / sub / "r07_tobit_lod.json").write_text(
            json.dumps({"seed": 20261226}), encoding="utf-8")

    (base / "manifest.json").write_text(json.dumps({
        "seed_blocks": {
            "simulation_seed": 20261226, "replicates_per_block": 20,
            "calibration": {"replicate_start": 500, "replicate_end": 519, "n_datasets": 800},
            "validation": {"replicate_start": 600, "replicate_end": 619, "n_datasets": 800},
        },
    }), encoding="utf-8")
    (base / "validation_metrics.json").write_text(json.dumps({
        "bootstrap": {"B": 5000, "seed": 20261232},
        "candidates": ["baseline", "drop_high_cens_0.75"],
        "by_m": [
            {"candidate": "drop_high_cens_0.75", "m": 5, "marginal": 0.91875,
             "marginal_ci_low": 0.8875, "marginal_ci_high": 0.9484375},
        ],
        "overall": [
            {"candidate": "baseline", "marginal": 0.84625, "joint": 0.60375,
             "boundary_rate": 0.30625, "mean_dropped_groups": 5.52125,
             "mean_retained_groups": 15.47875, "cov_psiMax": 0.93, "cov_psiMin": 0.68875,
             "cov_kappa": 0.8675, "cov_zMIC": 0.89875},
            {"candidate": "drop_high_cens_0.75", "marginal": 0.9603125, "joint": 0.895,
             "boundary_rate": 0.59625, "mean_dropped_groups": 8.66625,
             "mean_retained_groups": 12.33375, "cov_psiMax": 0.95625,
             "cov_psiMin": 0.96125, "cov_kappa": 0.96125, "cov_zMIC": 0.9625,
             "marginal_ci_low": 0.9509296875, "marginal_ci_high": 0.969375,
             "joint_ci_low": 0.87375, "joint_ci_high": 0.915,
             "boundary_marginal_ci_low": 0.9449685534591195,
             "boundary_marginal_ci_high": 0.9706498951781971,
             "boundary_joint_ci_low": 0.870020964360587,
             "boundary_joint_ci_high": 0.9224318658280922},
        ],
    }), encoding="utf-8")
    cal_candidates = ["baseline", "hc3", "bhhh", "hc1", "sigma_floor_0.02",
                      "drop_high_cens_0.75", "drop_high_cens_0.80",
                      "drop_sigma_bound_or_high_cens_0.80", "drop_rv_or_maxiter",
                      "hc3_drop_sigma_bound_or_high_cens_0.80",
                      "hc1_drop_high_cens_0.80",
                      "hc3_drop_sigma_bound_or_high_cens_0.80_sigma_floor_0.02"]
    (base / "calibration_metrics.json").write_text(json.dumps({
        "bootstrap": {"B": 5000, "seed": 20261232},
        "candidates": cal_candidates,
        "overall": [
            {"candidate": "baseline", "marginal": 0.8507509386733417,
             "joint": 0.609511889862328, "mean_dropped_groups": 5.595,
             "mean_retained_groups": 15.405},
            {"candidate": "drop_high_cens_0.75", "marginal": 0.955625, "joint": 0.8875,
             "mean_dropped_groups": 8.67375, "mean_retained_groups": 12.32625},
        ],
    }), encoding="utf-8")
    with (base / "validation_paired.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["subset", "n_pairs", "diff_marginal", "diff_marginal_ci_low",
                    "diff_marginal_ci_high"])
        w.writerow(["overall", 800, 0.1140625, 0.1, 0.1284375])
    (base / "selection.json").write_text(json.dumps({
        "selected": "drop_high_cens_0.75",
        "selected_spec": {"guard": "drop_high_cens", "se_method": "observed",
                          "max_censored_fraction": 0.75, "sigma_floor": 0.0001},
    }), encoding="utf-8")
    (base / "validation_decision.json").write_text(json.dumps({
        "selected": "drop_high_cens_0.75", "success": True,
    }), encoding="utf-8")


M4_TABLE14 = [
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
]
M4_PER_PARAM = {
    "isomorphic": {"psiMax": 0.961667, "psiMin": 0.941667, "kappa": 0.950000, "zMIC": 0.953333},
    "variance_trend_0.45": {"psiMax": 0.981667, "psiMin": 0.940000, "kappa": 0.963333, "zMIC": 0.956667},
    "variance_trend_0.90": {"psiMax": 0.985000, "psiMin": 0.910000, "kappa": 0.940000, "zMIC": 0.931667},
    "shape_5pl_nu2": {"psiMax": 0.958333, "psiMin": 0.925000, "kappa": 0.655000, "zMIC": 0.960000},
    "shape_5pl_nu0.5": {"psiMax": 0.966667, "psiMin": 0.783333, "kappa": 0.608333, "zMIC": 0.968333},
    "shape_biphasic_mix": {"psiMax": 0.973333, "psiMin": 0.611667, "kappa": 0.321667, "zMIC": 0.718333},
}
M4_SCENARIOS = ["isomorphic", "variance_trend_0.45", "variance_trend_0.90",
                "shape_5pl_nu2", "shape_5pl_nu0.5", "shape_biphasic_mix"]
M4_METHODS = ["OLS", "WLS", "fixed", "adaptive", "adaptive-eb"]
M4_TRUTHS = [[0.4, -1.2, 1.4, 1.0], [0.25, -0.6, 0.8, 1.5], [0.65, -2.0, 2.5, 0.7]]
M4_PARAMS = ["psiMax", "psiMin", "kappa", "zMIC"]


def _write_m4_fixture(ev: Path):
    base = ev / "r6.2.3" / "m4"
    base.mkdir(parents=True, exist_ok=True)
    targets = {}
    for scenario, method, marginal, joint_c, boundary, mhk, rmse in M4_TABLE14:
        targets[(scenario, 12, method)] = {
            "marginal": marginal, "joint": joint_c, "boundary": boundary,
            "mhk": mhk, "lr": marginal, "rmse": rmse}
    for scenario in M4_SCENARIOS:
        for method in M4_METHODS:
            targets.setdefault((scenario, 5, method), {
                "marginal": 0.95, "joint": 0.90, "boundary": 0.01,
                "mhk": 0.97, "lr": 0.95, "rmse": 1.0})
    targets[("variance_trend_0.90", 5, "adaptive-eb")] = {
        "marginal": 0.908, "joint": 0.732, "boundary": 0.032,
        "mhk": 0.96, "lr": 0.908, "rmse": 1.0}
    targets[("shape_5pl_nu2", 12, "adaptive-eb")]["lr"] = 0.830
    targets[("shape_biphasic_mix", 12, "adaptive-eb")]["lr"] = 0.621

    trial_parts = []
    joint_parts = []
    summary_rows = []
    per_param_rows = []
    for scenario in M4_SCENARIOS:
        for m in (5, 12):
            for method in M4_METHODS:
                tgt = targets[(scenario, m, method)]
                marginal_count = round(tgt["marginal"] * 2400)
                joint_count = round(tgt["joint"] * 600)
                boundary_count = round(tgt["boundary"] * 600)
                mhk_count = round(tgt["mhk"] * 2400)
                lr_count = round(tgt["lr"] * 2400)
                if m == 12 and method == "adaptive-eb":
                    counts = [round(M4_PER_PARAM[scenario][p] * 600) for p in M4_PARAMS]
                else:
                    base_c, rem = divmod(marginal_count, 4)
                    counts = [base_c + (1 if i < rem else 0) for i in range(4)]
                mhk_counts = [mhk_count // 4 + (1 if i < mhk_count % 4 else 0) for i in range(4)]
                lr_counts = [lr_count // 4 + (1 if i < lr_count % 4 else 0) for i in range(4)]
                truth_vals = {"psiMax": [0.4, 0.25, 0.65], "psiMin": [-1.2, -0.6, -2.0],
                              "kappa": [1.4, 0.8, 2.5], "zMIC": [1.0, 1.5, 0.7]}
                covered_f = np.zeros((3, 200, 4), dtype=bool)
                covered_h = np.zeros((3, 200, 4), dtype=bool)
                covered_l = np.zeros((3, 200, 4), dtype=bool)
                for pi in range(4):
                    flat = covered_f[:, :, pi].reshape(-1)
                    flat[:counts[pi]] = True
                    flat = covered_h[:, :, pi].reshape(-1)
                    flat[:mhk_counts[pi]] = True
                    flat = covered_l[:, :, pi].reshape(-1)
                    flat[:lr_counts[pi]] = True
                ti = np.repeat(np.arange(3), 200 * 4)
                ri = np.tile(np.repeat(np.arange(200), 4), 3)
                pi_arr = np.tile(np.arange(4), 3 * 200)
                truth_arr = np.array([truth_vals[M4_PARAMS[p]][t] for t, p in zip(ti, pi_arr)])
                trial_parts.append(pd.DataFrame({
                    "scenario": scenario, "truth_index": ti, "m": m, "replicate": ri,
                    "method": method, "parameter": [M4_PARAMS[p] for p in pi_arr],
                    "truth": truth_arr, "estimate": truth_arr + tgt["rmse"],
                    "valid": True, "F": 0.5, "hksj": 1.0, "boundary": False,
                    "bound_side": np.nan, "reason": np.nan,
                    "covered_f": covered_f.reshape(-1),
                    "covered_hksj": covered_h.reshape(-1),
                    "covered_lr": covered_l.reshape(-1)}))
                j_ti = np.repeat(np.arange(3), 200)
                j_ri = np.tile(np.arange(200), 3)
                jf = np.zeros(600, dtype=bool)
                jf[:joint_count] = True
                jb = np.zeros(600, dtype=bool)
                jb[:boundary_count] = True
                joint_parts.append(pd.DataFrame({
                    "scenario": scenario, "truth_index": j_ti, "m": m, "replicate": j_ri,
                    "method": method, "joint_f": jf, "joint_hksj": jf, "joint_lr": jf,
                    "valid_all": True, "boundary": jb, "invalid": False}))
                summary_rows.append({
                    "scenario": scenario, "m": m, "method": method,
                    "datasets": 600, "parameter_records": 2400, "valid_records": 2400,
                    "valid_rate": 1.0, "valid_datasets": 600, "valid_dataset_rate": 1.0,
                    "marginal_f_coverage": marginal_count / 2400,
                    "joint_f_coverage": joint_count / 600,
                    "boundary_rate": boundary_count / 600,
                    "marginal_hksj_coverage": mhk_count / 2400,
                    "marginal_lr_coverage": lr_count / 2400,
                    "rmse": tgt["rmse"]})
                for pi, p in enumerate(M4_PARAMS):
                    per_param_rows.append({
                        "scenario": scenario, "m": m, "method": method, "parameter": p,
                        "assessed": 600, "covered_f": counts[pi],
                        "coverage_f": counts[pi] / 600})
    _write_gz_csv(pd.concat(trial_parts, ignore_index=True), base / "m4_trials.csv.gz")
    _write_gz_csv(pd.concat(joint_parts, ignore_index=True), base / "m4_joint.csv.gz")
    pd.DataFrame(summary_rows).to_csv(base / "m4_summary.csv", index=False)
    pd.DataFrame(per_param_rows).to_csv(base / "m4_per_parameter.csv", index=False)
    dev_rows = []
    for scenario in M4_SCENARIOS:
        for ti in range(3):
            row = {"scenario": scenario, "truth_index": ti,
                   "raw_max_abs": 0.0, "raw_max_rel_psimax": 0.0,
                   "fit_rmse": 0.0, "rel_bias_kappa": 0.0,
                   "noise_scale_ratio": 1.0, "noise_variance_ratio": 1.0}
            if scenario == "variance_trend_0.45":
                row["noise_scale_ratio"] = 4.4050783590310845
                row["noise_variance_ratio"] = 19.404715349203993
            elif scenario == "variance_trend_0.90":
                row["noise_scale_ratio"] = 19.404715349203983
                row["noise_variance_ratio"] = 376.5429777836327
            elif scenario == "shape_5pl_nu2":
                row.update({"raw_max_abs": [0.063, 0.12, 0.196][ti],
                            "raw_max_rel_psimax": [0.25, 0.28, 0.30][ti],
                            "fit_rmse": [0.002, 0.01, 0.018][ti],
                            "rel_bias_kappa": [0.075, 0.13, 0.191][ti]})
            elif scenario == "shape_5pl_nu0.5":
                row.update({"raw_max_abs": [0.092, 0.2, 0.307][ti],
                            "raw_max_rel_psimax": [0.37, 0.42, 0.47][ti],
                            "fit_rmse": [0.002, 0.01, 0.025][ti],
                            "rel_bias_kappa": [-0.233, -0.15, -0.094][ti]})
            elif scenario == "shape_biphasic_mix":
                row.update({"raw_max_abs": [0.078, 0.5, 1.279][ti],
                            "raw_max_rel_psimax": [0.31, 1.0, 1.97][ti],
                            "fit_rmse": [0.003, 0.05, 0.107][ti],
                            "rel_bias_kappa": [-0.613, -0.4, -0.214][ti]})
            dev_rows.append(row)
    pd.DataFrame(dev_rows).to_csv(base / "m4_scenario_deviations.csv", index=False)
    (base / "m4_summary.json").write_text(json.dumps({
        "seed": 20261228, "replicates": 200, "mList": [5, 12],
        "scenarios": M4_SCENARIOS, "methods": M4_METHODS, "truths": M4_TRUTHS,
    }), encoding="utf-8")


def _write_m3_fixture(ev: Path):
    base = ev / "r6.2.3" / "m3"
    base.mkdir(parents=True, exist_ok=True)
    candidates = [
        {"id": "zhao-2024", "status": "admitted_to_usable_list"},
        {"id": "muetter-2026", "status": "usable_but_large_archive"},
        {"id": "jepson-2016-pexiganan", "status": "admitted_to_usable_list_with_caveats"},
        {"id": "a-groups-16", "status": "source_unresolved_kept"},
        {"id": "bw25113-aida-ying", "status": "source_unresolved_kept"},
    ]
    (base / "candidates.json").write_text(json.dumps({"candidates": candidates}),
                                          encoding="utf-8")


M5_PARA1 = 'To check whether the coverage gain reflected informative intervals rather than intervals pushed to the parameter box, we ran a follow-up pre-specified interval-width experiment on a new disjoint replicate block (IDs 700–719; 800 datasets per method) with the same LOD design, recording the 95% profile-F interval endpoints, log widths and box-boundary flags for each parameter. The protocol was frozen before any run: its SHA-256 is `fe72d7bd54e567c044917ec163a341dc49c76f0cc8667bb63cfd07bda3e7be8c`, with freeze time 2026-12-28T03:01:06Z; the protocol file is in the evidence package as `m5/preregistration.md`, with its checksum in `m5/preregistration.sha256`. It was not externally registered and is not in the public repository. In this block, `drop_high_cens_0.75` again raised marginal coverage from 0.8416 to 0.9653 (95% Monte Carlo interval 0.9566–0.9731; paired difference +0.1237, 95% interval +0.1091 to +0.1391) and joint coverage from 0.5787 to 0.9038 (0.8825–0.9225). The median paired log-width ratio was 1.14 (1.11–1.17), and 53.7% of parameter intervals touched a parameter-box boundary (99.1% of datasets had at least one boundary-touching interval), compared with 36.9% and 79.9% for the baseline. Non-boundary-touching intervals covered 0.9568 (0.9444–0.9680) under the guard versus 0.8389 (0.8218–0.8557) under the baseline, so the aggregate coverage gain was not solely due to boundary-touching intervals. However, the width and boundary costs were concentrated in $psi_min$: 96.6% of its intervals touched a boundary, 77.6% spanned the full parameter box, its median log-width ratio was 1.43 (1.28–1.60), and its non-boundary intervals covered only 0.5926 (16/27; 0.407–0.778). At the dataset level only 7 of 800 guard datasets had no boundary-touching interval (coverage 0.7143, 5/7), and the median width ratio rose with $m$ from 1.00 at $m=5$ to 1.53 (1.40–1.72) at $m=40$. All $m$ cells reached at least 0.95 marginal coverage in this block (0.9609–0.9703), but joint coverage remained below 0.95 (0.9038). Table 10 summarises the block and Table 11 gives the per-parameter breakdown.'
M5_PARA2 = 'Five limits must be read with this result. First, $m=5$ validation marginal coverage was 0.9188 (0.8875–0.9484), below 0.95; $m=8$, 12, 20 and 40 were 0.9750, 0.9641, 0.9719 and 0.9719, so the overall result is driven by $m >= 8$. Second, joint coverage was 0.8950, still below 0.95. Third, the estimand changed: `drop_high_cens_0.75` discards groups with a censored fraction of at least 0.75, dropping a mean of 8.67 groups and retaining 12.33, compared with 5.52 dropped and 15.48 retained for the baseline (about 3.15 more groups dropped); the boundary rate rose from 0.3063 to 0.5963. The improvement is therefore conditional on the retained groups, not lossless. Fourth, the option is opt-in and the default Tobit behaviour is unchanged. The experiment measured coverage under the LOD simulation design only; it did not measure real-data performance, other noise structures (heteroscedasticity, outliers, autocorrelation), or the validation-block performance of the other candidates. The calibration block selected among 11 candidates, so the validation block is the estimate without selection bias; the result should not be read as all $m$, all parameters or joint coverage reaching 0.95. Fifth, the follow-up interval-width experiment on replicate IDs 700–719 reproduced the marginal gain (0.8416 to 0.9653) with a median log-width ratio of 1.14 and non-boundary coverage of 0.9568, but 53.7% of parameter intervals touched a box boundary (99.1% of datasets had at least one), and $psi_min$ intervals were 96.6% boundary-touching with non-boundary coverage 0.5926; the width ratio rose to 1.53 at $m=40$. The aggregate improvement is therefore not solely an artifact of boundary-touching intervals, but $psi_min$ intervals are often uninformative and the width cost is not uniform across parameters or $m$.'


M5_NAMES = ["psiMax", "psiMin", "kappa", "zMIC"]
M5_FULL_BOX = math.log(20.0 / 0.001)
M5_HASH = "fe72d7bd54e567c044917ec163a341dc49c76f0cc8667bb63cfd07bda3e7be8c"
M5_FROZEN = "2026-12-28T03:01:06Z"
M5_TARGETS = {
    "baseline": dict(
        method="baseline", n=800, boundary=253, any_bound=639, no_bound=161,
        ci_bound=[21, 531, 455, 175], cov=[748, 524, 696, 725],
        nb_cov=[734, 100, 303, 556], b_cov=[14, 424, 393, 169],
        joint=463, no_bound_cov_sum=126.25, core_no_bound=30,
        dropped_sum=4421, psiMin_full=261,
    ),
    "candidate": dict(
        method="drop_high_cens_0.75", n=800, boundary=449, any_bound=793, no_bound=7,
        ci_bound=[1, 773, 554, 391], cov=[773, 771, 772, 773],
        nb_cov=[772, 16, 241, 388], b_cov=[1, 755, 531, 385],
        joint=723, no_bound_cov_sum=5.0, core_no_bound=0,
        dropped_sum=6943, psiMin_full=621,
    ),
}
M5_BASE = dict(
    n=800, valid=800, marginal=0.8416, joint=0.5787, boundary_rate=0.3163,
    boundary_marginal=0.8261, boundary_joint=0.6443, interior_marginal=0.8487,
    interior_joint=0.5484, dropped=5.53, retained=15.47,
    interval_boundary_rate=0.3694, interval_any_boundary_rate=0.7987,
    nonboundary_coverage=0.8389, boundary_interval_coverage=0.8460,
    median_log_width=1.5389, n_nonboundary_intervals=2018, n_boundary_intervals=1182,
    n_nonboundary_datasets=161, n_boundary_datasets=639,
    nonboundary_dataset_coverage=0.7842, psiMin_full_box=261,
    per_param={
        "psiMax": dict(coverage=0.9350, boundary_rate=0.0262, nonboundary_coverage=0.9422, n_nonboundary=779, n_boundary=21, median_log_width=0.3402),
        "psiMin": dict(coverage=0.6550, boundary_rate=0.6637, nonboundary_coverage=0.3717, n_nonboundary=269, n_boundary=531, median_log_width=5.4177),
        "kappa": dict(coverage=0.8700, boundary_rate=0.5687, nonboundary_coverage=0.8783, n_nonboundary=345, n_boundary=455, median_log_width=1.8989),
        "zMIC": dict(coverage=0.9062, boundary_rate=0.2188, nonboundary_coverage=0.8896, n_nonboundary=625, n_boundary=175, median_log_width=1.4369),
    },
)
M5_CAND = dict(
    n=800, valid=800, marginal=0.9653, joint=0.9038, boundary_rate=0.5613,
    boundary_marginal=0.9660, boundary_joint=0.9131, interior_marginal=0.9644,
    interior_joint=0.8917, dropped=8.68, retained=12.32,
    interval_boundary_rate=0.5372, interval_any_boundary_rate=0.9912,
    nonboundary_coverage=0.9568, boundary_interval_coverage=0.9727,
    median_log_width=2.9880, n_nonboundary_intervals=1481, n_boundary_intervals=1719,
    n_nonboundary_datasets=7, n_boundary_datasets=793,
    nonboundary_dataset_coverage=0.7143, psiMin_full_box=621,
    per_param={
        "psiMax": dict(coverage=0.9663, boundary_rate=0.0012, nonboundary_coverage=0.9662, n_nonboundary=799, n_boundary=1, median_log_width=0.3514),
        "psiMin": dict(coverage=0.9637, boundary_rate=0.9663, nonboundary_coverage=0.5926, n_nonboundary=27, n_boundary=773, median_log_width=9.9035),
        "kappa": dict(coverage=0.9650, boundary_rate=0.6925, nonboundary_coverage=0.9797, n_nonboundary=246, n_boundary=554, median_log_width=2.5366),
        "zMIC": dict(coverage=0.9663, boundary_rate=0.4888, nonboundary_coverage=0.9487, n_nonboundary=409, n_boundary=391, median_log_width=4.6445),
    },
)
M5_BY_M = {
    5: dict(marginal=0.9688, joint=0.9250, width_ratio=1.0000, dropped=9.106),
    8: dict(marginal=0.9656, joint=0.9125, width_ratio=1.0556, dropped=9.031),
    12: dict(marginal=0.9703, joint=0.9125, width_ratio=1.2303, dropped=8.800),
    20: dict(marginal=0.9609, joint=0.8812, width_ratio=1.4175, dropped=8.450),
    40: dict(marginal=0.9609, joint=0.8875, width_ratio=1.5330, dropped=8.006),
}
M5_PAIRED = dict(
    n_pairs=800, delta_marginal=0.1237, delta_marginal_ci=[0.1091, 0.1391],
    delta_joint=0.3250, delta_joint_ci=[0.2900, 0.3600], extra_dropped=3.15,
    median_width_ratio=1.1365, median_width_ratio_ci=[1.1109, 1.1664],
    median_width_ratio_log=0.1280, delta_interval_boundary_rate=0.1678,
    delta_nonboundary_coverage=0.0464,
    by_param_width_ratio={"psiMax": 1.0565, "psiMin": 1.4310, "kappa": 1.1686, "zMIC": 1.3171},
)


def _m5_build_matrices(t, seed=0):
    rng = np.random.default_rng(seed)
    n = t["n"]
    boundary = np.zeros(n, dtype=bool)
    boundary[:t["boundary"]] = True
    any_bound = np.zeros(n, dtype=bool)
    any_bound[:t["any_bound"]] = True
    ci_bound = np.zeros((n, 4), dtype=bool)
    prim = [0, 0, 0, 0]
    remaining = t["any_bound"]
    for p in range(4):
        prim[p] = min(t["ci_bound"][p], remaining)
        remaining -= prim[p]
    assert remaining == 0
    start = 0
    for p in range(4):
        ci_bound[start:start + prim[p], p] = True
        start += prim[p]
    for p in range(4):
        extra = t["ci_bound"][p] - prim[p]
        if extra <= 0:
            continue
        cand = [r for r in range(t["any_bound"]) if not ci_bound[r, p]]
        cand.sort(key=lambda r: (ci_bound[r].sum(), rng.random()))
        for r in cand[:extra]:
            ci_bound[r, p] = True
    nb = ~ci_bound
    J = t["joint"]
    nb_cov = t["nb_cov"]
    b_cov = t["b_cov"]
    no_bound_rows = np.where(~any_bound)[0]
    x0 = t["core_no_bound"]
    C = np.ones(n, dtype=bool)
    for r in no_bound_rows[x0:]:
        C[r] = False
    bound_rows = np.where(any_bound)[0]
    rng.shuffle(bound_rows)
    for r in bound_rows:
        if C.sum() <= J:
            break
        C[r] = False
    assert C.sum() == J

    def counts(mask):
        return [int((mask & nb[:, p]).sum()) for p in range(4)]

    def violation(cur):
        return sum(max(0, cur[p] - nb_cov[p]) + max(0, (J - b_cov[p]) - cur[p]) for p in range(4))

    for _ in range(5000):
        cur = counts(C)
        v = violation(cur)
        if v == 0:
            break
        improved = False
        in_idx = np.where(C)[0]
        out_idx = np.where(~C)[0]
        rng.shuffle(in_idx)
        rng.shuffle(out_idx)
        for r in in_idx:
            if not any_bound[r] and (C & ~any_bound).sum() <= x0:
                continue
            for a in out_idx:
                if not any_bound[a] and (C & ~any_bound).sum() >= x0:
                    continue
                newC = C.copy()
                newC[r] = False
                newC[a] = True
                if violation(counts(newC)) < v:
                    C = newC
                    improved = True
                    break
            if improved:
                break
        if not improved:
            raise RuntimeError("cannot repair core")
    covered = np.zeros((n, 4), dtype=bool)
    covered[C, :] = True
    rem_nb = [nb_cov[p] - int((C & nb[:, p]).sum()) for p in range(4)]
    rem_b = [b_cov[p] - int((C & ~nb[:, p]).sum()) for p in range(4)]
    outside = np.where(~C)[0]
    order = sorted(range(4), key=lambda p: -(rem_nb[p] + rem_b[p]))
    for p in order:
        for want, mask in ((rem_nb[p], nb[:, p]), (rem_b[p], ~nb[:, p])):
            if want == 0:
                continue
            cand = [r for r in outside if mask[r] and not covered[r, p] and covered[r].sum() < 3]
            if len(cand) < want:
                raise RuntimeError("not enough candidates")
            cand.sort(key=lambda r: (covered[r].sum(), rng.random()))
            for r in cand[:want]:
                covered[r, p] = True
    assert covered.all(axis=1).sum() == J
    no_bound_set = set(no_bound_rows.tolist())
    target_sum = t["no_bound_cov_sum"]

    def nb_sum():
        return covered[no_bound_rows].sum() / 4.0

    guard = 0
    while abs(nb_sum() - target_sum) > 1e-9 and guard < 20000:
        guard += 1
        diff = target_sum - nb_sum()
        if diff > 0:
            done = False
            for r in no_bound_rows:
                if C[r] or covered[r].sum() >= 3:
                    continue
                for p in range(4):
                    if covered[r, p] or not nb[r, p]:
                        continue
                    donors = [d for d in outside if d not in no_bound_set and covered[d, p] and nb[d, p]]
                    if donors:
                        d = donors[0]
                        covered[d, p] = False
                        covered[r, p] = True
                        done = True
                        break
                if done:
                    break
            if not done:
                raise RuntimeError("cannot increase")
        else:
            done = False
            for r in no_bound_rows:
                if C[r] or covered[r].sum() == 0:
                    continue
                for p in range(4):
                    if not covered[r, p]:
                        continue
                    receivers = [d for d in outside if d not in no_bound_set and not covered[d, p] and nb[d, p] and covered[d].sum() <= 2]
                    if receivers:
                        d = receivers[0]
                        covered[r, p] = False
                        covered[d, p] = True
                        done = True
                        break
                if done:
                    break
            if not done:
                raise RuntimeError("cannot decrease")
    assert covered.all(axis=1).sum() == J
    assert [int(covered[:, p].sum()) for p in range(4)] == t["cov"]
    assert [int((covered[:, p] & nb[:, p]).sum()) for p in range(4)] == nb_cov
    assert [int((covered[:, p] & ~nb[:, p]).sum()) for p in range(4)] == b_cov
    assert abs(nb_sum() - target_sum) < 1e-9
    return boundary, any_bound, ci_bound, covered


def _m5_select_boundary(cov, joint, any_bound, target_b, target_bm, target_bj):
    target_bj = int(round(target_bj))
    n = len(cov)
    boundary = np.zeros(n, dtype=bool)
    ab = np.where(any_bound)[0]
    joint_rows = [r for r in ab if joint[r]]
    assert len(joint_rows) >= target_bj
    chosen = joint_rows[:target_bj]
    boundary[chosen] = True
    rem_rows = [r for r in ab if not joint[r]]
    n_rem = target_b - target_bj
    need4 = int(round(4 * (target_bm - target_bj)))
    avail = {
        0.75: [r for r in rem_rows if abs(cov[r] - 0.75) < 1e-9],
        0.5: [r for r in rem_rows if abs(cov[r] - 0.5) < 1e-9],
        0.25: [r for r in rem_rows if abs(cov[r] - 0.25) < 1e-9],
        0.0: [r for r in rem_rows if abs(cov[r]) < 1e-9],
    }
    sol = None
    for x75 in range(0, min(len(avail[0.75]), n_rem) + 1):
        for x50 in range(0, min(len(avail[0.5]), n_rem - x75) + 1):
            for x25 in range(0, min(len(avail[0.25]), n_rem - x75 - x50) + 1):
                x0 = n_rem - x75 - x50 - x25
                if x0 < 0 or x0 > len(avail[0.0]):
                    continue
                if 3 * x75 + 2 * x50 + x25 == need4:
                    sol = (x75, x50, x25, x0)
                    break
            if sol:
                break
        if sol:
            break
    if sol is None:
        raise RuntimeError(f"no boundary solution n_rem={n_rem} need4={need4}")
    x75, x50, x25, x0 = sol
    for val, cnt in ((0.75, x75), (0.5, x50), (0.25, x25), (0.0, x0)):
        for r in avail[val][:cnt]:
            boundary[r] = True
    assert boundary.sum() == target_b
    return boundary


def _write_m5_fixture(ev: Path):
    base = ev / "r6.2.3" / "m5"
    (base / "block_700_719" / "baseline").mkdir(parents=True, exist_ok=True)
    (base / "block_700_719" / "drop_high_cens_0.75").mkdir(parents=True, exist_ok=True)
    (base / "manifest.json").write_text(json.dumps({
        "preregistration": {"sha256": M5_HASH, "frozen_utc": M5_FROZEN},
        "seed_blocks": {
            "simulation_seed": 20261226, "replicates_per_block": 20,
            "new_block": {"replicate_start": 700, "replicate_end": 719,
                          "n_datasets_per_method": 800},
        },
    }), encoding="utf-8")
    (base / "preregistration.sha256").write_text(f"{M5_HASH}  preregistration.md\n", encoding="utf-8")
    for name, t in M5_TARGETS.items():
        boundary, any_bound, ci_bound, covered = _m5_build_matrices(t)
        cov = covered.mean(axis=1)
        joint = covered.all(axis=1)
        bm = M5_BASE["boundary_marginal"] if name == "baseline" else M5_CAND["boundary_marginal"]
        bj = M5_BASE["boundary_joint"] if name == "baseline" else M5_CAND["boundary_joint"]
        boundary = _m5_select_boundary(cov, joint, any_bound, t["boundary"], bm * t["boundary"], bj * t["boundary"])
        n = t["n"]
        ms = [5, 8, 12, 20, 40]
        if t["method"] == "baseline":
            dropped = [5] * 400 + [6] * 400
            for i in range(400, 421):
                dropped[i] = 7
        else:
            dropped = [8] * 257 + [9] * 543
        rows = []
        for k in range(n):
            row = {"scenario": (k % 8) + 1, "m": ms[k // 160], "replicate": 700 + (k % 20),
                   "method": t["method"], "valid": True,
                   "dropped_groups": dropped[k], "n_groups": 21 - dropped[k],
                   "coverage_f": float(cov[k]), "joint_f": int(joint[k]),
                   "boundary": int(boundary[k]),
                   "ci_any_at_bound": bool(any_bound[k]), "ci_all_ok": True}
            for j, p in enumerate(M5_NAMES):
                row[f"covered_f_{p}"] = bool(covered[k, j])
                row[f"ci_ok_{p}"] = True
                row[f"ci_at_bound_{p}"] = bool(ci_bound[k, j])
                row[f"ci_width_log_{p}"] = M5_FULL_BOX if (p == "psiMin" and k < t["psiMin_full"]) else 1.0
            rows.append(row)
        pd.DataFrame(rows).to_csv(base / "block_700_719" / t["method"] / "r07_tobit_lod_trials.csv.gz",
                                  index=False, compression="gzip")

    def overall_row(method, d):
        row = {"block": "block_700_719", "method": method, "n_total": d["n"], "n_valid": d["valid"],
               "valid_rate": 1.0, "marginal": d["marginal"], "joint": d["joint"],
               "boundary_rate": d["boundary_rate"], "boundary_marginal": d["boundary_marginal"],
               "boundary_joint": d["boundary_joint"], "interior_marginal": d["interior_marginal"],
               "interior_joint": d["interior_joint"], "mean_dropped_groups": d["dropped"],
               "mean_retained_groups": d["retained"], "n_param_intervals": 3200,
               "interval_ok_rate": 1.0, "interval_boundary_rate": d["interval_boundary_rate"],
               "interval_any_boundary_rate": d["interval_any_boundary_rate"],
               "median_log_width": d["median_log_width"],
               "n_nonboundary_intervals": d["n_nonboundary_intervals"],
               "n_boundary_intervals": d["n_boundary_intervals"],
               "n_nonboundary_datasets": d["n_nonboundary_datasets"],
               "n_boundary_datasets": d["n_boundary_datasets"],
               "nonboundary_dataset_coverage": d["nonboundary_dataset_coverage"],
               "nonboundary_coverage": d["nonboundary_coverage"],
               "boundary_interval_coverage": d["boundary_interval_coverage"]}
        for p, pp in d["per_param"].items():
            row[f"cov_{p}"] = pp["coverage"]
            row[f"interval_boundary_rate_{p}"] = pp["boundary_rate"]
            row[f"nonboundary_coverage_{p}"] = pp["nonboundary_coverage"]
            row[f"median_log_width_{p}"] = pp["median_log_width"]
            row[f"n_nonboundary_{p}"] = pp["n_nonboundary"]
            row[f"n_boundary_{p}"] = pp["n_boundary"]
        return row

    by_m = []
    for method, d in (("baseline", M5_BASE), ("drop_high_cens_0.75", M5_CAND)):
        for m_val, w in M5_BY_M.items():
            by_m.append({"block": "block_700_719", "method": method, "m": m_val,
                         "marginal": w["marginal"] if method == "drop_high_cens_0.75" else 0.0,
                         "joint": w["joint"] if method == "drop_high_cens_0.75" else 0.0,
                         "mean_dropped_groups": w["dropped"] if method == "drop_high_cens_0.75" else 0.0})
    by_param = []
    for method, d in (("baseline", M5_BASE), ("drop_high_cens_0.75", M5_CAND)):
        for p, pp in d["per_param"].items():
            by_param.append({"block": "block_700_719", "method": method, "parameter": p,
                             "n_valid": 800, "coverage": pp["coverage"],
                             "interval_boundary_rate": pp["boundary_rate"],
                             "median_log_width": pp["median_log_width"],
                             "n_nonboundary": pp["n_nonboundary"], "n_boundary": pp["n_boundary"],
                             "nonboundary_coverage": pp["nonboundary_coverage"]})
    paired = []
    overall_p = {"subset": "overall", "n_pairs": 800,
                 "diff_marginal": M5_PAIRED["delta_marginal"],
                 "diff_marginal_ci_low": M5_PAIRED["delta_marginal_ci"][0],
                 "diff_marginal_ci_high": M5_PAIRED["delta_marginal_ci"][1],
                 "diff_joint": M5_PAIRED["delta_joint"],
                 "diff_joint_ci_low": M5_PAIRED["delta_joint_ci"][0],
                 "diff_joint_ci_high": M5_PAIRED["delta_joint_ci"][1],
                 "diff_dropped_groups": M5_PAIRED["extra_dropped"],
                 "median_width_ratio": M5_PAIRED["median_width_ratio"],
                 "median_width_ratio_ci_low": M5_PAIRED["median_width_ratio_ci"][0],
                 "median_width_ratio_ci_high": M5_PAIRED["median_width_ratio_ci"][1],
                 "median_log_width_ratio_log": M5_PAIRED["median_width_ratio_log"],
                 "diff_interval_boundary_rate": M5_PAIRED["delta_interval_boundary_rate"],
                 "diff_nonboundary_coverage": M5_PAIRED["delta_nonboundary_coverage"]}
    for p, r in M5_PAIRED["by_param_width_ratio"].items():
        overall_p[f"median_width_ratio_{p}"] = r
    paired.append(overall_p)
    for m_val, w in M5_BY_M.items():
        paired.append({"subset": f"m={m_val}", "median_width_ratio": w["width_ratio"]})
    for p, r in M5_PAIRED["by_param_width_ratio"].items():
        paired.append({"subset": f"parameter={p}", "median_width_ratio": r})
    metrics = {"bootstrap": {"B": 5000, "seed": 20261232},
               "overall": [overall_row("baseline", M5_BASE), overall_row("drop_high_cens_0.75", M5_CAND)],
               "by_m": by_m, "by_parameter": by_param, "paired": paired}
    (base / "m5_metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    criteria = {k: True for k in ["candidate_marginal_ge_0_95", "paired_delta_marginal_ci_low_gt_0",
                                  "candidate_joint_ge_baseline", "candidate_valid_rate_ge_0_99",
                                  "candidate_nonboundary_coverage_ge_0_95",
                                  "median_width_ratio_le_material"]}
    (base / "m5_decision.json").write_text(json.dumps({
        "candidate": "drop_high_cens_0.75",
        "classification": "M2 conclusion replicated and supported as informative improvement",
        "criteria": criteria, "replication_criteria_pass": True,
        "informativeness_criteria_pass": True,
        "median_width_ratio": M5_PAIRED["median_width_ratio"],
        "materiality_bound_width_ratio": 1.5,
    }), encoding="utf-8")
    pd.DataFrame([{"method": "baseline", "marginal": M5_BASE["marginal"], "joint": M5_BASE["joint"]},
                  {"method": "drop_high_cens_0.75", "marginal": M5_CAND["marginal"], "joint": M5_CAND["joint"]}]
                 ).to_csv(base / "m5_metrics.csv", index=False)
    pd.DataFrame(by_m).to_csv(base / "m5_by_m.csv", index=False)
    pd.DataFrame(by_param).to_csv(base / "m5_by_parameter.csv", index=False)
    pd.DataFrame(paired).to_csv(base / "m5_paired.csv", index=False)


def _write_paper_fixture(root: Path):
    src = root / "paper" / "src"
    abstract = (
        "EcoLab 6.2.4 validation combined analytic checks, same-data benchmarks and "
        "pre-specified coverage studies. A calibration-to-validation experiment raised "
        "marginal coverage from 0.8463 to 0.9603. An interval-width experiment reproduced "
        "the marginal gain (0.8416 to 0.9653) but 53.7% of intervals touched a boundary "
        "(96.6% for $psi_min$). Results support auditable small-sample analysis."
    )
    (root / "paper" / "main.typ").write_text(
        "= Synthetic manuscript\n\n"
        "#block(inset: (x: 1.0em, y: 0.2em), width: 100%)[\n"
        "  #set par(first-line-indent: 0em, leading: 0.76em, spacing: 0.75em)\n"
        "  #text(weight: \"bold\", font: \"PT Sans\", size: 11pt)[Abstract]\n"
        "  #v(0.2em)\n"
        f"  {abstract}\n"
        "  #v(0.35em)\n"
        "]\n\n"
        "#include \"src/sec1.typ\"\n"
        "#include \"src/sec2.typ\"\n"
        "#include \"src/sec3.typ\"\n"
        "#include \"src/sec4a.typ\"\n"
        "#include \"src/sec4b.typ\"\n"
        "#include \"src/sec4e.typ\"\n"
        "#include \"src/sec4c.typ\"\n"
        "#include \"src/sec4d.typ\"\n"
        "#include \"src/sec5.typ\"\n"
        "#include \"src/sec6.typ\"\n"
        "#include \"src/appendix.typ\"\n"
        "#include \"src/refs.typ\"\n",
        encoding="utf-8")
    (src / "sec1.typ").write_text("Synthetic section.\n", encoding="utf-8")
    (src / "sec2.typ").write_text("Synthetic section.\n", encoding="utf-8")
    (src / "sec3.typ").write_text(
        "Seeds include 20261219 for the primary coverage study, 20261226 for "
        "production-aligned and detection-limit simulations, 20261202 for parameter "
        "recovery, 20261211 for the interval pilot, 20261227 for the same-data "
        "benchmarks, 20261228 for the misspecification study and 20261232 for the "
        "calibration bootstrap.\n", encoding="utf-8")
    sec4a = (
        "The same-data benchmarks used seed 20261227; the Tobit calibration experiment "
        "used seed 20261226 with dataset-cluster bootstrap seed 20261232; the "
        "misspecification study used seed 20261228. The production-aligned results in "
        "Table 7 were rerun in the Python 3.12.7 environment; the matching run "
        "configuration records seed 20261226, 60 replicates and eight workers.\n"
        "  [Node full suite], [1548], [1545 passed, 0 failed, 3 skipped on Node.js 20.19.0; 743.9 s],\n"
        "  [Python full suite], [799], [799 passed on Python 3.12.7; 107.9 s],\n"
        + M5_PARA1 + "\n"
        + M5_PARA2 + "\n"
        "All 16 optimisation starts converged and each Jacobian had rank 4 (Table 12).\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 1. Software tests.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 2. Numerical accuracy.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 3. Parameter recovery.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 4. Pooled coverage.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 5. Per-parameter coverage.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 6. Joint coverage.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 7. Production-aligned simulation.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 8. Small-sample check.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 9. Pre-specified Tobit calibration.])\n"
        "#figure(table(columns: 2, [Block 700–719], [Marginal], [Joint], [Median log-width ratio], [Boundary-touching intervals], [Any-boundary datasets], [Non-boundary coverage], [$psi_min$ non-boundary coverage], [Dropped / retained], [baseline], [0.8416], [0.5787], [—], [0.3694], [0.7987], [0.8389], [0.3717 (100/269)], [5.53 / 15.47], [`drop_high_cens_0.75`], [0.9653], [0.9038], [1.1365], [0.5372], [0.9912], [0.9568], [0.5926 (16/27)], [8.68 / 12.32]), caption: [Table 10. Pre-specified interval-width experiment on replicate IDs 700–719 (800 datasets per method). Median log-width ratio is the paired median of $ln(\"width\"_\"guard\" \\/ \"width\"_\"baseline\")$ over dataset-parameter intervals; boundary-touching intervals are parameter-level profile-F 95% intervals whose endpoint reaches the parameter box; non-boundary coverage is coverage among intervals not touching the box. 95% Monte Carlo intervals for the guard: marginal 0.9566–0.9731, non-boundary coverage 0.9444–0.9680, median width ratio 1.1109–1.1664. Under the guard, 96.6% of $psi_min$ intervals touched a boundary and 77.6% spanned the full box.])\n"
        "#figure(table(columns: 2, [$psi_max$], [0.9350 → 0.9663], [0.0262 → 0.0012], [1.0565], [0.9422 → 0.9662], [$psi_min$], [0.6550 → 0.9637], [0.6637 → 0.9663], [1.4310], [0.3717 → 0.5926], [$kappa$], [0.8700 → 0.9650], [0.5687 → 0.6925], [1.1686], [0.8783 → 0.9797], [$z_\"MIC\"$], [0.9062 → 0.9663], [0.2188 → 0.4888], [1.3171], [0.8896 → 0.9487]), caption: [Table 11. Per-parameter interval-width results on replicate IDs 700–719 (800 datasets per method; 3,200 parameter intervals). Coverage and boundary-touching rates are parameter-level; the median log-width ratio is paired within dataset-parameter intervals.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 12. Six growth-rate groups derived from Foerster data; all 16 optimisation starts converged.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 13. Summary of the real time-kill validation.])\n"
    )
    (src / "sec4a.typ").write_text(sec4a, encoding="utf-8")
    (src / "sec4b.typ").write_text(
        "#figure(table(columns: 2, [x], [y]), caption: [Table 14. Same-data numerical benchmarks.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 15. Functional scope comparison.])\n",
        encoding="utf-8")
    (src / "sec4e.typ").write_text(
        "#figure(table(columns: 2, [x], [y]), caption: [Table 16. Model-misspecification study.])\n",
        encoding="utf-8")
    (src / "sec4c.typ").write_text(
        "The full Python suite passed 799 tests on Python 3.12.7; the JavaScript suite "
        "ran 1548 tests on Node.js 20.19.0, with 1545 passed, 0 failed and 3 skipped "
        "(Table 1).\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table 17. Optimisation-consistency audit.])\n",
        encoding="utf-8")
    (src / "sec4d.typ").write_text(
        "#figure(table(columns: 2, [x], [y]), caption: [Table 18. Summary of numerical, statistical and software validation results.])\n",
        encoding="utf-8")
    (src / "sec5.typ").write_text("Synthetic section.\n", encoding="utf-8")
    (src / "sec6.typ").write_text(
        "The interval-width experiment reproduced the marginal gain (0.8416 to 0.9653), "
        "but 53.7% of intervals touched a boundary (96.6% for $psi_min$).\n",
        encoding="utf-8")
    (src / "appendix.typ").write_text(
        "#figure(table(columns: 2, [x], [y]), caption: [Table A1. Failure modes and refusal contracts.])\n"
        "#figure(table(columns: 2, [x], [y]), caption: [Table A2. Fits to the 16 A: groups.])\n",
        encoding="utf-8")
    (src / "refs.typ").write_text("Synthetic references.\n", encoding="utf-8")


def _write_counts_and_seeds_fixture(ev: Path, root: Path):
    base = ev / "r6.2.3"
    (base / "r52").mkdir(parents=True, exist_ok=True)
    (base / "baseline").mkdir(parents=True, exist_ok=True)
    (base / "r52" / "npm-test-final.log").write_text(
        "> ecolab-antibiotic-sandbox@6.2.4 test\n"
        "# tests 1548\n# pass 1545\n# fail 0\n# cancelled 0\n# skipped 3\n# todo 0\n"
        "Node tests: 1545 passed, 0 failed, 0 cancelled, 3 skipped, 0 todo in 410.40s\n",
        encoding="utf-8")
    (base / "r52" / "pytest-final.log").write_text(
        "799 passed, 5 warnings in 107.89s (0:01:47)\n", encoding="utf-8")
    (base / "baseline" / "environment.json").write_text(json.dumps({
        "python": {"version": "3.12.7"}, "node": {"version": "20.19.0"},
    }), encoding="utf-8")
    e1 = {
        "production-aligned": {"seed": 20261226, "replicates": 60, "workers": 8},
        "tobit-lod": {"seed": 20261226, "replicates": 20, "workers": 8},
        "tobit-confirmatory": {"seed": 20261226, "replicates": 100, "workers": 8},
        "real-r06": {"seed": 20261226, "replicates": 0, "workers": 1},
        "tobit-parity": {"seed": 0, "replicates": 0, "workers": 1},
    }
    for name, payload in e1.items():
        (base / "e1" / name).mkdir(parents=True, exist_ok=True)
        (base / "e1" / name / "config.json").write_text(json.dumps(payload),
                                                        encoding="utf-8")
    _write_paper_fixture(root)


def _write_fixture(root: Path, source_root: Path):
    root = Path(root)
    source_root = Path(source_root)
    ev = root / "evidence"
    for sub in ("formal-coverage", "interval-full", "r07/production-aligned", "r07/tobit-lod",
                "r07/width", "r07/mechanism", "r07/box-relaxation", "r07/wild-bootstrap",
                "r07/tobit-parity", "real-r06"):
        (ev / sub).mkdir(parents=True, exist_ok=True)
    (root / "paper" / "src").mkdir(parents=True, exist_ok=True)
    (source_root / "docs").mkdir(parents=True, exist_ok=True)
    (source_root / "validation" / "research_replication" / "archive").mkdir(parents=True, exist_ok=True)

    bound = {(5, "OLS"): 136, (12, "OLS"): 84, (5, "WLS_known"): 16, (12, "WLS_known"): 20,
             (5, "WLS_estimated"): 44, (12, "WLS_estimated"): 24, (5, "shrink50"): 84,
             (12, "shrink50"): 56, (5, "adaptive"): 84, (12, "adaptive"): 48}
    with (ev / "formal-coverage" / "formal_trials.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["m", "method", "boundary"])
        for (m, method), n in bound.items():
            for _ in range(n):
                w.writerow([m, method, "true"])

    widths = {"OLS-F": 0.444, "OLS-LR": 0.388, "WLS-F": 0.291, "fixed-F": 0.393,
              "adaptive-F": 0.385, "adaptive-percentile": 0.316, "adaptive-basic-log": 0.316}
    with (ev / "interval-full" / "trials.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "parameter", "lower", "upper"])
        for method, lw in widths.items():
            w.writerow([method, 2, 1.0, math.exp(lw)])

    base = ev / "r07" / "production-aligned"
    fcrit = float(f_dist.ppf(0.95, 1, 17))
    n_scen, n_rep, n_param = len(SCENARIOS), len(REPLICATES), len(PARAMS)
    cell_trials = n_scen * n_rep * n_param
    cell_joint = n_scen * n_rep

    k_cf = _balanced_counts(PRODUCTION_M_F, [cell_trials * len(REGIMES)] * len(MS),
                            [PRODUCTION_STRUCTURE[r][0] for r in REGIMES],
                            [cell_trials * len(MS)] * len(REGIMES), cell_trials)
    k_jf = _balanced_counts(PRODUCTION_M_JOINT_F, [cell_joint * len(REGIMES)] * len(MS),
                            [PRODUCTION_STRUCTURE[r][2] for r in REGIMES],
                            [cell_joint * len(MS)] * len(REGIMES), cell_joint)
    k_js = _balanced_counts(PRODUCTION_M_JOINT_S, [cell_joint * len(REGIMES)] * len(MS),
                            [PRODUCTION_STRUCTURE[r][3] for r in REGIMES],
                            [cell_joint * len(MS)] * len(REGIMES), cell_joint)
    k_hksj = {r: round(PRODUCTION_STRUCTURE[r][1] * cell_trials * len(MS)) for r in REGIMES}
    k_method = {m: round(t * cell_trials * len(REGIMES) * len(MS)) for m, t in PRODUCTION_METHOD_F.items()}
    lod_cf = round(0.213 * cell_trials * 4)
    lod_hksj = round(0.786 * cell_trials * 4)
    lod_bound = round(0.6875 * cell_trials * 4)
    lod_jf = round(0.050 * cell_joint * 4)
    lod_js = round(0.096 * cell_joint * 4)

    hksj_cells = {r: _spread(k_hksj[r], len(MS)) for r in REGIMES}
    method_cells = {m: _spread(k_method[m], len(MS) * len(REGIMES)) for m in METHODS}
    lod_cf_cells = _spread(lod_cf, 4)
    lod_hksj_cells = _spread(lod_hksj, 4)
    lod_bound_cells = _spread(lod_bound, 4)
    lod_jf_cells = _spread(lod_jf, 4)
    lod_js_cells = _spread(lod_js, 4)

    base_scen = np.repeat(np.array(SCENARIOS, dtype=np.int16), n_rep * n_param)
    base_rep = np.tile(np.repeat(np.array(REPLICATES, dtype=np.int16), n_param), n_scen)
    base_j_scen = np.repeat(np.array(SCENARIOS, dtype=np.int16), n_rep)
    base_j_rep = np.tile(np.array(REPLICATES, dtype=np.int16), n_scen)

    t_cols = {k: [] for k in ("scenario", "m", "regime", "replicate", "method", "valid",
                              "covered_f", "covered_hksj", "boundary", "fcrit")}
    j_cols = {k: [] for k in ("scenario", "m", "regime", "replicate", "method", "valid",
                              "joint_f", "joint_scheffe", "boundary")}

    for method in METHODS:
        for regime in REGIMES + ["lod"]:
            for mi, m in enumerate(MS):
                n = cell_trials
                cf = np.zeros(n, dtype=bool)
                hk = np.zeros(n, dtype=bool)
                bd = np.zeros(n, dtype=bool)
                if method == "adaptive-eb" and regime != "lod":
                    ri = REGIMES.index(regime)
                    cf[:k_cf[mi][ri]] = True
                    hk[:hksj_cells[regime][mi]] = True
                elif method == "adaptive-eb" and regime == "lod" and m >= 8:
                    li = MS.index(m) - 1
                    cf[:lod_cf_cells[li]] = True
                    hk[:lod_hksj_cells[li]] = True
                    bd[:lod_bound_cells[li]] = True
                elif method != "adaptive-eb" and regime != "lod":
                    ri = REGIMES.index(regime)
                    cf[:method_cells[method][mi * len(REGIMES) + ri]] = True
                t_cols["scenario"].append(base_scen)
                t_cols["m"].append(np.full(n, m, dtype=np.int16))
                t_cols["regime"].append(np.full(n, regime, dtype=object))
                t_cols["replicate"].append(base_rep)
                t_cols["method"].append(np.full(n, method, dtype=object))
                t_cols["valid"].append(np.ones(n, dtype=bool))
                t_cols["covered_f"].append(cf)
                t_cols["covered_hksj"].append(hk)
                t_cols["boundary"].append(bd)
                t_cols["fcrit"].append(np.full(n, fcrit, dtype=float))

                jn = cell_joint
                jf = np.zeros(jn, dtype=bool)
                js = np.zeros(jn, dtype=bool)
                if method == "adaptive-eb" and regime != "lod":
                    ri = REGIMES.index(regime)
                    jf[:k_jf[mi][ri]] = True
                    js[:k_js[mi][ri]] = True
                elif method == "adaptive-eb" and regime == "lod" and m >= 8:
                    li = MS.index(m) - 1
                    jf[:lod_jf_cells[li]] = True
                    js[:lod_js_cells[li]] = True
                j_cols["scenario"].append(base_j_scen)
                j_cols["m"].append(np.full(jn, m, dtype=np.int16))
                j_cols["regime"].append(np.full(jn, regime, dtype=object))
                j_cols["replicate"].append(base_j_rep)
                j_cols["method"].append(np.full(jn, method, dtype=object))
                j_cols["valid"].append(np.ones(jn, dtype=bool))
                j_cols["joint_f"].append(jf)
                j_cols["joint_scheffe"].append(js)
                j_cols["boundary"].append(np.zeros(jn, dtype=bool))

    trials = pd.DataFrame({k: np.concatenate(v) for k, v in t_cols.items()})
    joint = pd.DataFrame({k: np.concatenate(v) for k, v in j_cols.items()})
    _write_gz_csv(trials, base / "r06_trials.csv.gz")
    _write_gz_csv(joint, base / "r06_joint.csv.gz")
    (base / "r06_summary.json").write_text(json.dumps(
        {"seed": 20261226, "replicates": 60, "nDataSets": 21600, "nRows": 432000}), encoding="utf-8")
    with (base / "r06_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["regime", "method", "m", "valid_rate", "coverage_f"])
        for m, cov in ((8, 0.0865), (12, 0.3995), (20, 0.2), (40, 0.3)):
            w.writerow(["lod", "adaptive-eb", m, 1.0, cov])

    base = ev / "r07" / "tobit-lod"
    _write_gz_csv(pd.DataFrame({"x": np.arange(4000)}), base / "r07_tobit_lod_trials.csv.gz")
    with (base / "r07_tobit_lod_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "m", "coverage_f", "coverage_mhk", "joint_f", "boundary_rate", "mean_dropped_groups"])
        for m, cf, cm, jf, br, dg in (
            (5, 0.8875, 0.95625, 0.7125, 0.625, 8.55625),
            (8, 0.875, 0.95, 0.7, 0.44375, 7.50625),
            (12, 0.834375, 0.9046875, 0.575, 0.3375, 6.24375),
            (20, 0.8296875, 0.8859375, 0.53125, 0.125, 4.2625),
            (40, 0.834375, 0.8828125, 0.54375, 0.125, 1.5125),
        ):
            w.writerow(["adaptive-eb", m, cf, cm, jf, br, dg])
    (base / "r07_tobit_lod.json").write_text(json.dumps({"seed": 20261226, "replicates": 20}), encoding="utf-8")

    base = ev / "r07" / "width"
    wrows = []
    for m, lw, bf, tb in ((5, 0.79, 0.107, 31), (40, 0.73, 0.099, 33)):
        for i in range(500):
            wrows.append({"method": "adaptive-eb", "parameter": "psiMax", "regime": "design",
                          "valid": True, "m": m, "log_width": lw, "box_fraction": bf,
                          "touch_bound": i < tb})
    wrows.append({"method": "adaptive-eb", "parameter": "__all__", "regime": "design",
                  "valid": True, "m": 5, "log_width": 99.0, "box_fraction": 99.0, "touch_bound": True})
    wrows.append({"method": "adaptive-eb", "parameter": "psiMax", "regime": "lod",
                  "valid": True, "m": 5, "log_width": 99.0, "box_fraction": 99.0, "touch_bound": True})
    wrows.append({"method": "adaptive-eb", "parameter": "psiMax", "regime": "design",
                  "valid": False, "m": 5, "log_width": 99.0, "box_fraction": 99.0, "touch_bound": True})
    _write_gz_csv(pd.DataFrame(wrows), base / "r07_width_trials.csv.gz")
    (base / "r07_width.json").write_text(json.dumps({
        "replicates": 5,
        "checkpoints": {
            "5": {"mean_log_width": 0.79, "mean_box_fraction": 0.107, "touch_bound_rate": 0.062},
            "40": {"mean_log_width": 0.73, "mean_box_fraction": 0.099, "touch_bound_rate": 0.066},
        },
    }), encoding="utf-8")

    (ev / "r07" / "mechanism" / "r07_mechanism.json").write_text(json.dumps({
        "refit_summary": {"n_checked": 17, "n_improved_gt_1e-6": 0, "n_truth_covered_all": 15,
                          "all_truth_covered": False, "max_relative_sse_improvement": 0.0},
        "psiMin": {"boundary_lower_rate_by_truth": {"-0.4": 0.209},
                   "rel_rmse_by_m_excluding_shallow": {"5": 0.063, "8": 0.070, "12": 0.075}},
        "kappa": {"design_sc7_m40_high_est_n": 2,
                  "design_sc7_m40_profile_interval": {"low": 0.234, "high": 8.0}},
    }), encoding="utf-8")

    base = ev / "r07" / "box-relaxation"
    (base / "r07_box_relaxation.json").write_text(json.dumps({
        "real": {"default_OLS": {"n_within_1e3": 21, "max_rel_vs_drc": 0.775},
                 "relaxed_OLS": {"n_within_1e3": 22, "max_rel_vs_drc": 4.62}},
    }), encoding="utf-8")
    (base / "r07_box_stress.json").write_text(json.dumps({
        "problems": 240, "seed": 20261229,
        "summary": {"default": {"gap_gt_1e6": 0.0, "mean_ms": 1.0},
                    "relaxed": {"gap_gt_1e6": 0.0542, "mean_ms": 2.0}},
        "rows": [{"default_ms": 1.0, "relaxed_ms": 2.0} for _ in range(240)],
    }), encoding="utf-8")
    with (base / "r07_box_coverage_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["box", "m", "regime", "coverage_f", "joint_f", "rel_rmse"])
        pairs = [(5, "design"), (5, "hetero"), (5, "tau"), (12, "design"), (12, "hetero"), (12, "tau")]
        for i, (m, regime) in enumerate(pairs):
            delta = 0.0015625 if i == 0 else 0.0
            w.writerow(["default", m, regime, 0.95 + delta, 0.90, 0.63 if i == 0 else (1.43 if i == 1 else 1.0)])
            w.writerow(["relaxed", m, regime, 0.95, 0.90, 5.92 if i == 0 else (31.34 if i == 1 else 10.0)])
    with (base / "r07_box_real.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["box", "method", "file", "box_constrained", "psiMin"])
        w.writerow(["default", "OLS", "19_3_2015_WT_CX.txt", json.dumps({"zMIC": "lower"}), -1.0])
        w.writerow(["default", "OLS", "19_3_2015_WT_Gen.txt", json.dumps({"psiMin": "lower"}), -1.0])
        w.writerow(["default", "OLS", "other.txt", "false", -1.0])
        w.writerow(["relaxed", "OLS", "19_3_2015_WT_CX.txt", "false", -500.0])
        w.writerow(["relaxed", "OLS", "other.txt", "false", -1.0])

    base = ev / "r07" / "wild-bootstrap"
    (base / "r07_wild_bootstrap.json").write_text(json.dumps({
        "seed": 20261226, "boot_seed": 20261231, "B": 19, "replicates": 10,
        "summary": [{"cost_ratio": 1.156}, {"cost_ratio": 1.204}],
    }), encoding="utf-8")
    pd.DataFrame({"x": np.arange(320)}).to_csv(base / "r07_wild_bootstrap_trials.csv", index=False)
    with (base / "r07_wild_bootstrap_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["std_joint", "cal_joint", "cost_ratio"])
        w.writerow([0.738, 0.475, 1.156])
        w.writerow([0.825, 0.638, 1.204])

    base = ev / "r07" / "tobit-parity"
    pd.DataFrame({"file": ["f"] * 257, "dose": [1.0] * 257}).to_csv(base / "r07_tobit_parity.csv", index=False)
    (base / "r07_tobit.json").write_text(json.dumps({"summary": {
        "compared": 246, "unbounded_python": 3, "max_slope_abs_diff": 1.2420048e-7,
        "max_se_rel_diff": 1.2609981e-7, "skipped_r_na": 8,
    }}), encoding="utf-8")

    base = ev / "real-r06"
    with (base / "r06_real_parity.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["comparable_new", "py_status", "r_se", "slope_abs_diff", "se_rel_diff"])
        for i in range(246):
            w.writerow(["True", "ok", 0.1, 1.2420048e-7 if i == 0 else 0.0, 1.2609981e-7 if i == 1 else 0.0])
        for _ in range(3):
            w.writerow(["False", "unbounded", "", 0.0, 0.0])
        for _ in range(8):
            w.writerow(["False", "ok", "", 0.0, 0.0])
    (base / "r06_real_data.json").write_text(json.dumps({"summary": {"stage1_parity": {
        "compared": 246, "unbounded_python": 3, "max_slope_abs_diff": 1.2420048e-7,
        "max_se_rel_diff": 1.2609981e-7,
    }}}), encoding="utf-8")

    _write_m1_fixture(ev)
    _write_m2_fixture(ev)
    _write_m4_fixture(ev)
    _write_m3_fixture(ev)
    _write_m5_fixture(ev)
    _write_counts_and_seeds_fixture(ev, root)
    (source_root / "docs" / "R07-optimization.md").write_text(
        "0.9488 0.9510 0.9484 0.9462 0.9423 0.213 0.841–0.897 1.0 2.0 1.16–1.20\n", encoding="utf-8")
    for name in ("expanded_coverage.py", "expanded_coverage_v2.py", "expanded_coverage_v3.py",
                 "expanded_coverage_v4.py", "README.md"):
        (source_root / "validation" / "research_replication" / "archive" / name).write_text("", encoding="utf-8")
    (source_root / "validation" / "research_replication" / "expanded_coverage_v5.py").write_text("", encoding="utf-8")


@pytest.fixture(scope="module")
def fixture_roots(tmp_path_factory):
    base = tmp_path_factory.mktemp("paper-number-fixture")
    root = base / "root"
    source = base / "source"
    _write_fixture(root, source)
    return root, source


@pytest.fixture
def fixture_copy(fixture_roots, tmp_path):
    root, source = fixture_roots
    root_copy = tmp_path / "root"
    source_copy = tmp_path / "source"
    shutil.copytree(root, root_copy)
    shutil.copytree(source, source_copy)
    return root_copy, source_copy


def test_full_check_passes_on_complete_fixture(fixture_roots, capsys):
    root, source = fixture_roots
    rc = pnc.main(["--root", str(root), "--source-root", str(source)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "all manuscript number checks passed" in captured.out
    assert "FAIL" not in captured.out


def test_full_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED["parity"], "compared", 245)
    with pytest.raises(SystemExit) as exc:
        pnc._tobit_parity(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL real parity comparable" in capsys.readouterr().out


def test_production_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED, "production_m_f", [0.95, 0.9510, 0.9484, 0.9462, 0.9423])
    with pytest.raises(SystemExit) as exc:
        pnc._production_aligned(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL production F m=5" in capsys.readouterr().out


def test_full_check_fails_when_evidence_file_is_missing(fixture_copy, capsys):
    root, source = fixture_copy
    (root / "evidence" / "formal-coverage" / "formal_trials.csv").unlink()
    rc = pnc.main(["--root", str(root), "--source-root", str(source)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "missing required evidence file" in captured.err
    assert "formal_trials.csv" in captured.err


def test_full_check_fails_when_evidence_value_is_tampered(fixture_copy, capsys):
    root, source = fixture_copy
    path = root / "evidence" / "formal-coverage" / "formal_trials.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[1] = lines[1].replace("true", "false")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc.main(["--root", str(root), "--source-root", str(source)])
    assert exc.value.code == 1
    assert "FAIL boundary" in capsys.readouterr().out


def test_full_check_requires_evidence_root(tmp_path, capsys):
    rc = pnc.main(["--root", str(tmp_path), "--source-root", str(REPO_ROOT)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "missing required evidence file" in captured.err
    assert "formal_trials.csv" in captured.err


def test_full_check_fails_when_manuscript_source_is_missing(fixture_copy):
    root, _ = fixture_copy
    paper = root / "paper"
    shutil.rmtree(paper / "src")
    with pytest.raises(FileNotFoundError, match="missing required manuscript source directory"):
        pnc._paper_hygiene(paper)
    (paper / "src").mkdir()
    with pytest.raises(FileNotFoundError, match="missing required manuscript source files"):
        pnc._paper_hygiene(paper)
    (paper / "src" / "sec1.typ").write_text("Synthetic section.\n", encoding="utf-8")
    (paper / "main.typ").unlink()
    with pytest.raises(FileNotFoundError, match="missing required manuscript file"):
        pnc._paper_hygiene(paper)


def test_paper_hygiene_rejects_banned_text(fixture_copy):
    root, _ = fixture_copy
    (root / "paper" / "src" / "sec1.typ").write_text("TO BE ADDED\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._paper_hygiene(root / "paper")
    assert exc.value.code == 1


def test_full_check_fails_when_tobit_lod_missing_m40(fixture_copy):
    root, _ = fixture_copy
    path = root / "evidence" / "r07" / "tobit-lod" / "r07_tobit_lod_summary.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if ",40," not in line]
    assert len(kept) == len(lines) - 1
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._tobit_lod(root / "evidence")
    assert "FAIL Tobit LOD m values" in str(exc.value)


def test_full_check_fails_when_interval_method_is_missing(fixture_copy):
    root, _ = fixture_copy
    path = root / "evidence" / "interval-full" / "trials.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if not line.startswith("adaptive-basic-log,")]
    assert len(kept) == len(lines) - 1
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._interval_log_widths(root / "evidence")
    assert "missing method 'adaptive-basic-log'" in str(exc.value)


def test_full_check_fails_when_width_json_is_missing(fixture_copy):
    root, _ = fixture_copy
    (root / "evidence" / "r07" / "width" / "r07_width.json").unlink()
    with pytest.raises(FileNotFoundError, match="missing required evidence file"):
        pnc._width_mechanism_box_boot(root / "evidence")


def test_self_check_does_not_require_evidence(tmp_path, capsys):
    rc = pnc.main(["--self-check", "--root", str(tmp_path / "missing-root"), "--source-root", str(REPO_ROOT)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "self-check passed" in captured.out


def test_require_m_values_rejects_missing_or_extra_m():
    pnc._require_m_values([5, 8, 12, 20, 40], (5, 8, 12, 20, 40), "grid")
    with pytest.raises(SystemExit, match="FAIL grid m values"):
        pnc._require_m_values([5, 8, 12, 20], (5, 8, 12, 20, 40), "grid")
    with pytest.raises(SystemExit, match="FAIL grid m values"):
        pnc._require_m_values([5, 8, 12, 20, 99], (5, 8, 12, 20, 40), "grid")


def test_m1_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED["m1"]["stage1"], "rows", 256)
    with pytest.raises(SystemExit) as exc:
        pnc._m1_benchmarks(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M1 stage1 rows" in capsys.readouterr().out


def test_m1_stage2_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED["m1"]["stage2"]["scipy"], "param_max", 6.3e-6)
    with pytest.raises(SystemExit) as exc:
        pnc._m1_benchmarks(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M1 stage2 SciPy parameter max" in capsys.readouterr().out


def test_m2_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED["m2"]["validation"]["baseline"], "marginal", 0.85)
    with pytest.raises(SystemExit) as exc:
        pnc._m2_calibration(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M2 validation baseline marginal" in capsys.readouterr().out


def test_m4_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    row = list(pnc.EXPECTED["m4"]["table14"][0])
    row[2] = 0.96
    monkeypatch.setitem(pnc.EXPECTED["m4"], "table14",
                        [tuple(row)] + pnc.EXPECTED["m4"]["table14"][1:])
    with pytest.raises(SystemExit) as exc:
        pnc._m4_misspecification(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M4 table14 isomorphic OLS marginal" in capsys.readouterr().out


def test_m3_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED["m3"], "usable_candidates", 4)
    with pytest.raises(SystemExit) as exc:
        pnc._m3_external_search(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M3 usable candidates" in capsys.readouterr().out


@pytest.mark.parametrize("rel,func,needs_paper", [
    ("r6.2.3/m1/stage1_comparison.csv", "_m1_benchmarks", False),
    ("r6.2.3/m2/validation/baseline/r07_tobit_lod_trials.csv.gz", "_m2_calibration", False),
    ("r6.2.3/m4/m4_trials.csv.gz", "_m4_misspecification", False),
    ("r6.2.3/m3/candidates.json", "_m3_external_search", False),
    ("r6.2.3/r52/npm-test-final.log", "_test_counts", True),
    ("r6.2.3/r52/pytest-final.log", "_test_counts", True),
    ("r6.2.3/baseline/environment.json", "_test_counts", True),
    ("r6.2.3/m1/results/independent_scipy_summary.json", "_seeds", True),
    ("r6.2.3/m2/manifest.json", "_seeds", True),
    ("r6.2.3/m4/m4_summary.json", "_seeds", True),
    ("r6.2.3/e1/production-aligned/config.json", "_seeds", True),
    ("r6.2.3/m5/manifest.json", "_m5_interval_width", False),
    ("r6.2.3/m5/m5_metrics.json", "_m5_interval_width", False),
    ("r6.2.3/m5/m5_paired.csv", "_m5_interval_width", False),
    ("r6.2.3/m5/block_700_719/drop_high_cens_0.75/r07_tobit_lod_trials.csv.gz",
     "_m5_interval_width", False),
])
def test_new_evidence_file_missing_fails(fixture_copy, rel, func, needs_paper):
    root, _ = fixture_copy
    (root / "evidence" / rel).unlink()
    args = [root / "evidence"]
    if needs_paper:
        args.append(root / "paper")
    with pytest.raises(FileNotFoundError, match="missing required"):
        getattr(pnc, func)(*args)


def test_m1_check_fails_when_evidence_value_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m1" / "stage1_comparison.csv"
    df = pd.read_csv(path)
    df.loc[0, "ecolab_slope_log10"] = df.loc[0, "scipy_slope_log10"] + 0.01
    df.to_csv(path, index=False)
    with pytest.raises(SystemExit) as exc:
        pnc._m1_benchmarks(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M1 stage1 SciPy slope max log10" in capsys.readouterr().out


def test_m2_check_fails_when_evidence_value_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m2" / "validation" / "baseline" / "r07_tobit_lod_trials.csv.gz"
    df = pd.read_csv(path)
    df["coverage_f"] = 0.0
    df.to_csv(path, index=False, compression="gzip")
    with pytest.raises(SystemExit) as exc:
        pnc._m2_calibration(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M2 validation baseline marginal" in capsys.readouterr().out


def test_m4_check_fails_when_evidence_value_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m4" / "m4_trials.csv.gz"
    df = pd.read_csv(path)
    mask = (df.scenario == "isomorphic") & (df.m == 12) & (df.method == "OLS")
    df.loc[mask, "covered_f"] = False
    df.to_csv(path, index=False, compression="gzip")
    with pytest.raises(SystemExit) as exc:
        pnc._m4_misspecification(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M4 table14 isomorphic OLS marginal" in capsys.readouterr().out


def test_m3_check_fails_when_evidence_value_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m3" / "candidates.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    for candidate in payload["candidates"]:
        if candidate["id"] == "zhao-2024":
            candidate["status"] = "source_unresolved_kept"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._m3_external_search(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M3 usable candidates" in capsys.readouterr().out


def test_test_counts_fail_when_log_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "r52" / "npm-test-final.log"
    text = path.read_text(encoding="utf-8").replace("# tests 1548", "# tests 1549")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._test_counts(root / "evidence", root / "paper")
    assert exc.value.code == 1
    assert "FAIL Node tests log vs Table 1" in capsys.readouterr().out


def test_test_counts_fail_when_paper_table1_count_is_changed(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "paper" / "src" / "sec4a.typ"
    text = path.read_text(encoding="utf-8").replace("[1548]", "[1549]")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._test_counts(root / "evidence", root / "paper")
    assert exc.value.code == 1
    assert "FAIL Node tests log vs Table 1" in capsys.readouterr().out


def test_test_counts_are_recomputed_from_logs_not_hardcoded(fixture_copy):
    root, _ = fixture_copy
    npm = root / "evidence" / "r6.2.3" / "r52" / "npm-test-final.log"
    text = npm.read_text(encoding="utf-8")
    text = text.replace("# tests 1548", "# tests 1600").replace("# pass 1545", "# pass 1597")
    text = text.replace("Node tests: 1545 passed", "Node tests: 1597 passed")
    npm.write_text(text, encoding="utf-8")
    pytest_log = root / "evidence" / "r6.2.3" / "r52" / "pytest-final.log"
    pytest_log.write_text("800 passed, 5 warnings in 115.28s (0:01:55)\n", encoding="utf-8")
    sec4a = root / "paper" / "src" / "sec4a.typ"
    text = sec4a.read_text(encoding="utf-8")
    text = text.replace("[1548]", "[1600]").replace("[1545 passed", "[1597 passed")
    text = text.replace("[799]", "[800]").replace("[799 passed", "[800 passed")
    sec4a.write_text(text, encoding="utf-8")
    sec4c = root / "paper" / "src" / "sec4c.typ"
    text = sec4c.read_text(encoding="utf-8")
    text = text.replace("ran 1548 tests", "ran 1600 tests")
    text = text.replace("with 1545 passed", "with 1597 passed")
    text = text.replace("passed 799 tests", "passed 800 tests")
    sec4c.write_text(text, encoding="utf-8")
    pnc._test_counts(root / "evidence", root / "paper")


def test_seeds_fail_when_manifest_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m4" / "m4_summary.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["seed"] = 20261229
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._seeds(root / "evidence", root / "paper")
    assert exc.value.code == 1
    assert "FAIL paper misspecification seed vs M4" in capsys.readouterr().out


def test_seeds_fail_when_paper_seed_is_changed(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "paper" / "src" / "sec4a.typ"
    text = path.read_text(encoding="utf-8").replace(
        "misspecification study used seed 20261228",
        "misspecification study used seed 20261229")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._seeds(root / "evidence", root / "paper")
    assert exc.value.code == 1
    assert "FAIL paper misspecification seed vs M4" in capsys.readouterr().out


def test_seeds_are_recomputed_from_manifests_not_hardcoded(fixture_copy):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m4" / "m4_summary.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["seed"] = 20261229
    path.write_text(json.dumps(payload), encoding="utf-8")
    sec4a = root / "paper" / "src" / "sec4a.typ"
    text = sec4a.read_text(encoding="utf-8").replace(
        "misspecification study used seed 20261228",
        "misspecification study used seed 20261229")
    sec4a.write_text(text, encoding="utf-8")
    sec3 = root / "paper" / "src" / "sec3.typ"
    text = sec3.read_text(encoding="utf-8").replace(
        "20261228 for the misspecification study",
        "20261229 for the misspecification study")
    sec3.write_text(text, encoding="utf-8")
    pnc._seeds(root / "evidence", root / "paper")


def test_m5_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED["m5"]["baseline"], "marginal", 0.85)
    with pytest.raises(SystemExit) as exc:
        pnc._m5_interval_width(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M5 baseline marginal" in capsys.readouterr().out


def test_m5_check_fails_when_evidence_value_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = (root / "evidence" / "r6.2.3" / "m5" / "block_700_719" / "baseline" /
            "r07_tobit_lod_trials.csv.gz")
    df = pd.read_csv(path)
    df["coverage_f"] = 0.0
    df.to_csv(path, index=False, compression="gzip")
    with pytest.raises(SystemExit) as exc:
        pnc._m5_interval_width(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M5 baseline marginal" in capsys.readouterr().out


def test_m5_check_fails_when_json_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m5" / "m5_metrics.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    for row in payload["overall"]:
        if row["method"] == "baseline":
            row["marginal"] = 0.85
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._m5_interval_width(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M5 JSON baseline marginal" in capsys.readouterr().out


def test_m5_check_fails_when_decision_is_tampered(fixture_copy, capsys):
    root, _ = fixture_copy
    path = root / "evidence" / "r6.2.3" / "m5" / "m5_decision.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["criteria"]["candidate_marginal_ge_0_95"] = False
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._m5_interval_width(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL M5 criterion candidate_marginal_ge_0_95" in capsys.readouterr().out


def test_m5_paper_fails_when_text_is_missing(fixture_copy):
    root, _ = fixture_copy
    path = root / "paper" / "src" / "sec4a.typ"
    text = path.read_text(encoding="utf-8").replace(
        "Five limits must be read with this result.", "Limits apply.")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._m5_paper(root / "paper")
    assert "FAIL M5 paper text missing" in str(exc.value)


def test_m5_paper_fails_when_abstract_is_too_long(fixture_copy):
    root, _ = fixture_copy
    path = root / "paper" / "main.typ"
    text = path.read_text(encoding="utf-8").replace(
        "Results support auditable small-sample analysis.",
        "Results support auditable small-sample analysis. " + " ".join(["word"] * 260) + ".")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._m5_paper(root / "paper")
    assert "FAIL abstract word count" in str(exc.value)


def test_m5_paper_fails_when_table12_reports_26_starts(fixture_copy):
    root, _ = fixture_copy
    path = root / "paper" / "src" / "sec4a.typ"
    text = path.read_text(encoding="utf-8").replace(
        "All 16 optimisation starts converged", "All 26 optimisation starts converged")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._m5_paper(root / "paper")
    assert "FAIL Table 12 still reports 26 optimisation starts" in str(exc.value)


def test_paper_table_numbering_fails_when_caption_is_missing(fixture_copy):
    root, _ = fixture_copy
    path = root / "paper" / "src" / "sec4b.typ"
    text = path.read_text(encoding="utf-8").replace(
        "Table 14. Same-data numerical benchmarks.", "Same-data numerical benchmarks.")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._paper_table_numbering(root / "paper")
    assert "FAIL paper table captions are not consecutive" in str(exc.value)


def test_paper_table_numbering_fails_when_reference_is_undefined(fixture_copy):
    root, _ = fixture_copy
    path = root / "paper" / "src" / "sec4d.typ"
    text = path.read_text(encoding="utf-8") + "See Table 19 for details.\n"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._paper_table_numbering(root / "paper")
    assert "FAIL paper references undefined tables" in str(exc.value)
