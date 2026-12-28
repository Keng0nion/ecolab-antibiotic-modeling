"""Analyze the pre-registered R57 P0-2 M5 Tobit interval-width block (700-719).

Reads the baseline and drop_high_cens_0.75 trial tables produced by
``validation/research_replication/r07_tobit_lod.py --include-intervals`` and
computes the pre-registered primary and secondary endpoints with
dataset-cluster bootstrap 95% intervals (B=5000, seed 20261232).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
for _p in (str(_ROOT), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from m5_common import (  # noqa: E402
    BLOCK_NAME, BOOTSTRAP_B, BOOTSTRAP_SEED, CANDIDATES, M_LIST, NAMES,
    WIDTH_RATIO_MATERIAL, WILSON_Z,
)

PRIMARY_METHOD = "dataset_cluster_bootstrap_5000_seed_20261232"
MEDIAN_CHUNK = 500


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def wilson_ci(k: float, n: int, z: float = WILSON_Z) -> tuple[float, float]:
    if n <= 0:
        return (float("nan"), float("nan"))
    p = float(k) / float(n)
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(max(p * (1.0 - p) / n + z * z / (4.0 * n * n), 0.0)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def _to_bool(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series
    return series.astype(str).str.strip().str.lower().isin(["true", "1", "1.0", "yes"])


def load_trials(block_dir: Path, candidate: str) -> pd.DataFrame:
    path = block_dir / candidate / "r07_tobit_lod_trials.csv.gz"
    if not path.exists():
        raise FileNotFoundError(path)
    df = pd.read_csv(path)
    df["valid"] = _to_bool(df["valid"])
    return df


def _rng(scope_id: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence([BOOTSTRAP_SEED, int(scope_id)]))


def _idx(n: int, scope_id: int, b: int) -> np.ndarray:
    return _rng(scope_id).integers(0, n, size=(b, n))


def _ci(values: np.ndarray) -> tuple[float, float]:
    vals = np.asarray(values, float)
    vals = vals[np.isfinite(vals)]
    if vals.size == 0:
        return (float("nan"), float("nan"))
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(lo), float(hi)


def _boot_mean(arr: np.ndarray, idx: np.ndarray) -> np.ndarray:
    return arr[idx].mean(axis=1)


def _boot_ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> np.ndarray:
    n = num[idx].sum(axis=1)
    d = den[idx].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(d > 0, n / d, np.nan)
    return out


def _boot_matrix_mean(mat: np.ndarray, idx: np.ndarray) -> np.ndarray:
    out = np.empty(idx.shape[0], float)
    for s in range(0, idx.shape[0], MEDIAN_CHUNK):
        sub = idx[s:s + MEDIAN_CHUNK]
        block = mat[sub].reshape(len(sub), -1)
        with np.errstate(invalid="ignore"):
            out[s:s + len(sub)] = np.nanmean(block, axis=1)
    return out


def _boot_matrix_median(mat: np.ndarray, idx: np.ndarray) -> np.ndarray:
    out = np.empty(idx.shape[0], float)
    for s in range(0, idx.shape[0], MEDIAN_CHUNK):
        sub = idx[s:s + MEDIAN_CHUNK]
        block = mat[sub].reshape(len(sub), -1)
        with np.errstate(invalid="ignore"):
            out[s:s + len(sub)] = np.nanmedian(block, axis=1)
    return out


def _triple(est: float, boot: np.ndarray) -> tuple[float, float, float]:
    lo, hi = _ci(boot)
    return (float(est), lo, hi)


def _safe_mean(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    return float(np.nanmean(x)) if np.isfinite(x).any() else float("nan")


def _safe_median(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    return float(np.nanmedian(x)) if np.isfinite(x).any() else float("nan")


def _safe_ratio(num: np.ndarray, den: np.ndarray) -> float:
    d = float(np.sum(den))
    return float(np.sum(num) / d) if d > 0 else float("nan")


def _prepare_method(df: pd.DataFrame):
    """Extract arrays and point estimates for one method."""
    valid = df["valid"].to_numpy(bool)
    valid_df = df[valid].reset_index(drop=True)
    n_total = int(len(df))
    n_valid = int(len(valid_df))
    cov = valid_df["coverage_f"].to_numpy(float)
    joint = valid_df["joint_f"].to_numpy(float)
    boundary = valid_df["boundary"].to_numpy(float) > 0.5
    covered = np.column_stack([
        _to_bool(valid_df[f"covered_f_{name}"]).to_numpy(bool) for name in NAMES
    ]) if all(f"covered_f_{name}" in valid_df.columns for name in NAMES) else None
    ci_ok = np.column_stack([
        _to_bool(valid_df[f"ci_ok_{name}"]).to_numpy(bool) for name in NAMES
    ])
    ci_bound = np.column_stack([
        _to_bool(valid_df[f"ci_at_bound_{name}"]).to_numpy(bool) for name in NAMES
    ]) & ci_ok
    ci_width = np.column_stack([
        valid_df[f"ci_width_log_{name}"].to_numpy(float) for name in NAMES
    ])
    ci_low = np.column_stack([
        valid_df[f"ci_low_{name}"].to_numpy(float) for name in NAMES
    ])
    ci_high = np.column_stack([
        valid_df[f"ci_high_{name}"].to_numpy(float) for name in NAMES
    ])
    ci_any_bound = _to_bool(valid_df["ci_any_at_bound"]).to_numpy(bool)
    ci_n_bound = valid_df["ci_n_at_bound"].to_numpy(float)
    ci_all_ok = _to_bool(valid_df["ci_all_ok"]).to_numpy(bool)
    # Truth matrix (scenario is 1-based in the trial table).
    from validation.research_replication.r06_validation import TRUTHS
    if n_valid:
        truth = np.array([TRUTHS[int(s) - 1] for s in valid_df["scenario"]], float)
        truth_in = (truth >= ci_low) & (truth <= ci_high)
    else:
        truth = np.zeros((0, len(NAMES)), float)
        truth_in = np.zeros((0, len(NAMES)), bool)
    return dict(
        df=df, valid_df=valid_df, n_total=n_total, n_valid=n_valid,
        valid_rate=float(n_valid / n_total) if n_total else float("nan"),
        cov=cov, joint=joint, boundary=boundary, covered=covered,
        ci_ok=ci_ok, ci_bound=ci_bound, ci_width=ci_width,
        ci_low=ci_low, ci_high=ci_high, ci_any_bound=ci_any_bound,
        ci_n_bound=ci_n_bound, ci_all_ok=ci_all_ok,
        truth_in=truth_in,
        dropped_all=df["dropped_groups"].to_numpy(float),
        retained_all=df["n_groups"].to_numpy(float),
        dropped_valid=valid_df["dropped_groups"].to_numpy(float),
        retained_valid=valid_df["n_groups"].to_numpy(float),
    )


def _method_point_metrics(p) -> dict:
    cov, joint, boundary = p["cov"], p["joint"], p["boundary"]
    covered = p["covered"]
    ci_ok, ci_bound, ci_width = p["ci_ok"], p["ci_bound"], p["ci_width"]
    ok_flat = ci_ok.ravel()
    bound_flat = ci_bound.ravel()
    width_flat = ci_width.ravel()
    covered_flat = covered.ravel() if covered is not None else None
    truth_flat = p["truth_in"].ravel()
    nb_ds = p["ci_all_ok"] & ~p["ci_any_bound"]
    b_ds = p["ci_any_bound"]
    out = dict(
        n_total=p["n_total"], n_valid=p["n_valid"], valid_rate=p["valid_rate"],
        marginal=_safe_mean(cov), joint=_safe_mean(joint),
        boundary_rate=_safe_mean(boundary.astype(float)),
        boundary_marginal=_safe_mean(cov[boundary]) if boundary.any() else float("nan"),
        boundary_joint=_safe_mean(joint[boundary]) if boundary.any() else float("nan"),
        interior_marginal=_safe_mean(cov[~boundary]) if (~boundary).any() else float("nan"),
        interior_joint=_safe_mean(joint[~boundary]) if (~boundary).any() else float("nan"),
        mean_dropped_groups=_safe_mean(p["dropped_all"]),
        mean_retained_groups=_safe_mean(p["retained_all"]),
        n_param_intervals=int(ok_flat.sum()),
        interval_ok_rate=float(ok_flat.mean()) if ok_flat.size else float("nan"),
        interval_boundary_rate=_safe_ratio(bound_flat.astype(float), ok_flat.astype(float)),
        interval_any_boundary_rate=_safe_mean(p["ci_any_bound"].astype(float)),
        mean_n_boundary_params=_safe_mean(p["ci_n_bound"]),
        median_log_width=_safe_median(width_flat[ok_flat]),
        mean_log_width=_safe_mean(width_flat[ok_flat]),
        n_nonboundary_intervals=int((ok_flat & ~bound_flat).sum()),
        n_boundary_intervals=int((ok_flat & bound_flat).sum()),
        n_nonboundary_datasets=int(nb_ds.sum()),
        n_boundary_datasets=int(b_ds.sum()),
        nonboundary_dataset_coverage=_safe_mean(cov[nb_ds]) if nb_ds.any() else float("nan"),
        boundary_dataset_coverage=_safe_mean(cov[b_ds]) if b_ds.any() else float("nan"),
        interval_truth_consistency=(float((truth_flat[ok_flat] == covered_flat[ok_flat]).mean())
                                    if covered_flat is not None and ok_flat.any() else float("nan")),
    )
    if covered_flat is not None:
        out["nonboundary_coverage"] = _safe_mean(covered_flat[ok_flat & ~bound_flat])
        out["boundary_interval_coverage"] = _safe_mean(covered_flat[ok_flat & bound_flat])
    else:
        out["nonboundary_coverage"] = float("nan")
        out["boundary_interval_coverage"] = float("nan")
    for j, name in enumerate(NAMES):
        out[f"cov_{name}"] = _safe_mean(covered[:, j]) if covered is not None else float("nan")
        ok_j = ci_ok[:, j]
        bound_j = ci_bound[:, j]
        out[f"interval_ok_rate_{name}"] = float(ok_j.mean()) if ok_j.size else float("nan")
        out[f"interval_boundary_rate_{name}"] = _safe_ratio(bound_j.astype(float), ok_j.astype(float))
        out[f"median_log_width_{name}"] = _safe_median(ci_width[ok_j, j])
        out[f"mean_log_width_{name}"] = _safe_mean(ci_width[ok_j, j])
        out[f"n_nonboundary_{name}"] = int((ok_j & ~bound_j).sum())
        out[f"n_boundary_{name}"] = int((ok_j & bound_j).sum())
        if covered is not None:
            out[f"nonboundary_coverage_{name}"] = _safe_mean(covered[ok_j & ~bound_j, j])
            out[f"boundary_interval_coverage_{name}"] = _safe_mean(covered[ok_j & bound_j, j])
        else:
            out[f"nonboundary_coverage_{name}"] = float("nan")
            out[f"boundary_interval_coverage_{name}"] = float("nan")
    return out


def _method_bootstrap(p, scope_base: int, b: int):
    """Bootstrap all method-level metrics; return dict metric -> triple."""
    n = p["n_valid"]
    out = {}
    if n == 0:
        return out
    idx = _idx(n, scope_base, b)
    cov, joint, boundary = p["cov"], p["joint"], p["boundary"]
    covered = p["covered"]
    ci_ok, ci_bound, ci_width = p["ci_ok"], p["ci_bound"], p["ci_width"]
    ok_flat = ci_ok.ravel()
    bound_flat = ci_bound.ravel()
    width_flat = ci_width.ravel()
    covered_flat = covered.ravel() if covered is not None else None
    truth_flat = p["truth_in"].ravel()
    nb_ds = p["ci_all_ok"] & ~p["ci_any_bound"]
    b_ds = p["ci_any_bound"]
    # dataset-level means
    for key, arr in (("marginal", cov), ("joint", joint),
                     ("boundary_rate", boundary.astype(float)),
                     ("interval_any_boundary_rate", p["ci_any_bound"].astype(float)),
                     ("mean_n_boundary_params", p["ci_n_bound"])):
        out[key] = _triple(_safe_mean(arr), _boot_mean(arr, idx))
    # boundary / interior conditional
    for key, mask in (("boundary", boundary), ("interior", ~boundary)):
        sub_cov = cov[mask]
        sub_joint = joint[mask]
        if len(sub_cov) == 0:
            out[f"{key}_marginal"] = (float("nan"), float("nan"), float("nan"))
            out[f"{key}_joint"] = (float("nan"), float("nan"), float("nan"))
            continue
        sub_idx = _idx(len(sub_cov), scope_base + 1 + (0 if key == "boundary" else 1), b)
        out[f"{key}_marginal"] = _triple(_safe_mean(sub_cov), _boot_mean(sub_cov, sub_idx))
        out[f"{key}_joint"] = _triple(_safe_mean(sub_joint), _boot_mean(sub_joint, sub_idx))
    # all-row dropped / retained
    n_all = len(p["dropped_all"])
    idx_all = _idx(n_all, scope_base + 3, b)
    out["mean_dropped_groups"] = _triple(_safe_mean(p["dropped_all"]),
                                         _boot_mean(p["dropped_all"], idx_all))
    out["mean_retained_groups"] = _triple(_safe_mean(p["retained_all"]),
                                          _boot_mean(p["retained_all"], idx_all))
    # parameter-level interval metrics (cluster bootstrap over datasets)
    n_ok_ds = ci_ok.sum(axis=1).astype(float)
    n_bound_ds = ci_bound.sum(axis=1).astype(float)
    out["interval_ok_rate"] = _triple(float(ok_flat.mean()),
                                      _boot_ratio(n_ok_ds, np.full(n, 4.0), idx))
    out["interval_boundary_rate"] = _triple(_safe_ratio(n_bound_ds, n_ok_ds),
                                            _boot_ratio(n_bound_ds, n_ok_ds, idx))
    width_mat = np.where(ci_ok, ci_width, np.nan)
    out["median_log_width"] = _triple(_safe_median(width_flat[ok_flat]),
                                      _boot_matrix_median(width_mat, idx))
    out["mean_log_width"] = _triple(_safe_mean(width_flat[ok_flat]),
                                    _boot_matrix_mean(width_mat, idx))
    if covered is not None:
        nb_mask = ci_ok & ~ci_bound
        b_mask = ci_ok & ci_bound
        n_nb_ds = nb_mask.sum(axis=1).astype(float)
        cov_nb_ds = (covered * nb_mask).sum(axis=1).astype(float)
        n_b_ds = b_mask.sum(axis=1).astype(float)
        cov_b_ds = (covered * b_mask).sum(axis=1).astype(float)
        out["nonboundary_coverage"] = _triple(_safe_ratio(cov_nb_ds, n_nb_ds),
                                              _boot_ratio(cov_nb_ds, n_nb_ds, idx))
        out["boundary_interval_coverage"] = _triple(_safe_ratio(cov_b_ds, n_b_ds),
                                                    _boot_ratio(cov_b_ds, n_b_ds, idx))
        for j, name in enumerate(NAMES):
            out[f"cov_{name}"] = _triple(_safe_mean(covered[:, j]),
                                         _boot_mean(covered[:, j].astype(float), idx))
            ok_j = ci_ok[:, j]
            bound_j = ci_bound[:, j]
            nb_j = ok_j & ~bound_j
            b_j = ok_j & bound_j
            out[f"interval_boundary_rate_{name}"] = _triple(
                _safe_ratio(bound_j.astype(float), ok_j.astype(float)),
                _boot_ratio(bound_j.astype(float), ok_j.astype(float), idx))
            out[f"median_log_width_{name}"] = _triple(
                _safe_median(ci_width[ok_j, j]),
                _boot_matrix_median(np.where(ok_j, ci_width[:, j], np.nan)[:, None], idx))
            out[f"nonboundary_coverage_{name}"] = _triple(
                _safe_mean(covered[nb_j, j]),
                _boot_ratio((covered[:, j] * nb_j).astype(float), nb_j.astype(float), idx))
            out[f"boundary_interval_coverage_{name}"] = _triple(
                _safe_mean(covered[b_j, j]),
                _boot_ratio((covered[:, j] * b_j).astype(float), b_j.astype(float), idx))
    # dataset-level nonboundary / boundary coverage
    out["nonboundary_dataset_coverage"] = _triple(
        _safe_mean(cov[nb_ds]) if nb_ds.any() else float("nan"),
        _boot_ratio((cov * nb_ds).astype(float), nb_ds.astype(float), idx))
    out["boundary_dataset_coverage"] = _triple(
        _safe_mean(cov[b_ds]) if b_ds.any() else float("nan"),
        _boot_ratio((cov * b_ds).astype(float), b_ds.astype(float), idx))
    # truth-in-interval consistency
    if covered_flat is not None:
        cons_ds = (truth_flat == covered_flat).reshape(n, 4).sum(axis=1).astype(float)
        out["interval_truth_consistency"] = _triple(
            float((truth_flat[ok_flat] == covered_flat[ok_flat]).mean()) if ok_flat.any() else float("nan"),
            _boot_ratio(cons_ds, n_ok_ds, idx))
    return out


def _paired_arrays(base_p, cand_p):
    keys = ["scenario", "m", "replicate"]
    b = base_p["valid_df"][keys].copy()
    c = cand_p["valid_df"][keys].copy()
    b["_i"] = np.arange(len(b))
    c["_i"] = np.arange(len(c))
    m = b.merge(c, on=keys, suffixes=("_b", "_c"))
    ib = m["_i_b"].to_numpy(int)
    ic = m["_i_c"].to_numpy(int)
    return m, ib, ic


def _paired_point_metrics(base_p, cand_p):
    m, ib, ic = _paired_arrays(base_p, cand_p)
    out = dict(n_pairs=int(len(m)))
    if len(m) == 0:
        return out, None
    cov_b, cov_c = base_p["cov"][ib], cand_p["cov"][ic]
    joint_b, joint_c = base_p["joint"][ib], cand_p["joint"][ic]
    bound_b, bound_c = base_p["boundary"][ib], cand_p["boundary"][ic]
    out.update(
        base_marginal=_safe_mean(cov_b), cand_marginal=_safe_mean(cov_c),
        diff_marginal=_safe_mean(cov_c - cov_b),
        base_joint=_safe_mean(joint_b), cand_joint=_safe_mean(joint_c),
        diff_joint=_safe_mean(joint_c - joint_b),
        base_boundary_rate=_safe_mean(bound_b.astype(float)),
        cand_boundary_rate=_safe_mean(bound_c.astype(float)),
        diff_boundary_rate=_safe_mean(bound_c.astype(float) - bound_b.astype(float)),
        base_dropped=_safe_mean(base_p["dropped_valid"][ib]),
        cand_dropped=_safe_mean(cand_p["dropped_valid"][ic]),
        diff_dropped_groups=_safe_mean(cand_p["dropped_valid"][ic] - base_p["dropped_valid"][ib]),
        base_retained=_safe_mean(base_p["retained_valid"][ib]),
        cand_retained=_safe_mean(cand_p["retained_valid"][ic]),
        diff_retained_groups=_safe_mean(cand_p["retained_valid"][ic] - base_p["retained_valid"][ib]),
    )
    for label, mask in (("boundary_both", bound_b & bound_c),
                        ("interior_both", ~bound_b & ~bound_c)):
        if mask.any():
            out[f"{label}_n"] = int(mask.sum())
            out[f"{label}_base_marginal"] = _safe_mean(cov_b[mask])
            out[f"{label}_cand_marginal"] = _safe_mean(cov_c[mask])
            out[f"{label}_diff_marginal"] = _safe_mean(cov_c[mask] - cov_b[mask])
            out[f"{label}_base_joint"] = _safe_mean(joint_b[mask])
            out[f"{label}_cand_joint"] = _safe_mean(joint_c[mask])
            out[f"{label}_diff_joint"] = _safe_mean(joint_c[mask] - joint_b[mask])
        else:
            out[f"{label}_n"] = 0
            for k in ("base_marginal", "cand_marginal", "diff_marginal",
                      "base_joint", "cand_joint", "diff_joint"):
                out[f"{label}_{k}"] = float("nan")
    # interval paired metrics
    ok_b, ok_c = base_p["ci_ok"][ib], cand_p["ci_ok"][ic]
    bound_ib, bound_ic = base_p["ci_bound"][ib], cand_p["ci_bound"][ic]
    width_b, width_c = base_p["ci_width"][ib], cand_p["ci_width"][ic]
    covered_b, covered_c = base_p["covered"][ib], cand_p["covered"][ic]
    common = ok_b & ok_c
    with np.errstate(divide="ignore", invalid="ignore"):
        d_width = np.where(common & (width_b > 0) & (width_c > 0),
                           np.log(width_c) - np.log(width_b), np.nan)
    out["n_common_param_intervals"] = int(common.sum())
    out["median_log_width_ratio_log"] = _safe_median(d_width)
    out["median_width_ratio"] = (float(np.exp(out["median_log_width_ratio_log"]))
                                 if np.isfinite(out["median_log_width_ratio_log"]) else float("nan"))
    out["mean_log_width_ratio_log"] = _safe_mean(d_width)
    out["diff_interval_boundary_rate"] = _safe_mean(
        (bound_ic & common).astype(float) - (bound_ib & common).astype(float))
    nb_both = common & ~bound_ib & ~bound_ic
    b_both = common & bound_ib & bound_ic
    out["n_common_nonboundary_intervals"] = int(nb_both.sum())
    out["diff_nonboundary_coverage"] = (
        _safe_mean(covered_c[nb_both].astype(float) - covered_b[nb_both].astype(float))
        if nb_both.any() else float("nan"))
    out["n_common_boundary_intervals"] = int(b_both.sum())
    out["diff_boundary_interval_coverage"] = (
        _safe_mean(covered_c[b_both].astype(float) - covered_b[b_both].astype(float))
        if b_both.any() else float("nan"))
    out["diff_interval_any_boundary_rate"] = _safe_mean(
        cand_p["ci_any_bound"][ic].astype(float) - base_p["ci_any_bound"][ib].astype(float))
    out["diff_interval_ok_rate"] = _safe_mean(
        cand_p["ci_ok"][ic].mean(axis=1) - base_p["ci_ok"][ib].mean(axis=1))
    for j, name in enumerate(NAMES):
        out[f"diff_cov_{name}"] = _safe_mean(
            covered_c[:, j].astype(float) - covered_b[:, j].astype(float))
        out[f"median_log_width_ratio_log_{name}"] = _safe_median(d_width[:, j])
        out[f"median_width_ratio_{name}"] = (
            float(np.exp(out[f"median_log_width_ratio_log_{name}"]))
            if np.isfinite(out[f"median_log_width_ratio_log_{name}"]) else float("nan"))
        out[f"diff_interval_boundary_rate_{name}"] = _safe_mean(
            (bound_ic[:, j] & common[:, j]).astype(float)
            - (bound_ib[:, j] & common[:, j]).astype(float))
        out[f"diff_nonboundary_coverage_{name}"] = (
            _safe_mean(covered_c[nb_both[:, j], j].astype(float)
                       - covered_b[nb_both[:, j], j].astype(float))
            if nb_both[:, j].any() else float("nan"))
    return out, dict(m=m, ib=ib, ic=ic, common=common, d_width=d_width,
                     bound_ib=bound_ib, bound_ic=bound_ic,
                     covered_b=covered_b, covered_c=covered_c,
                     cov_b=cov_b, cov_c=cov_c, joint_b=joint_b, joint_c=joint_c,
                     bound_b=bound_b, bound_c=bound_c,
                     dropped_b=base_p["dropped_valid"][ib],
                     dropped_c=cand_p["dropped_valid"][ic],
                     retained_b=base_p["retained_valid"][ib],
                     retained_c=cand_p["retained_valid"][ic],
                     ci_any_b=base_p["ci_any_bound"][ib],
                     ci_any_c=cand_p["ci_any_bound"][ic],
                     ci_ok_b=ok_b, ci_ok_c=ok_c)


def _paired_bootstrap(arrays, scope_base: int, b: int):
    out = {}
    if arrays is None:
        return out
    n = len(arrays["ib"])
    if n == 0:
        return out
    idx = _idx(n, scope_base, b)
    for key, arr in (
        ("diff_marginal", arrays["cov_c"] - arrays["cov_b"]),
        ("diff_joint", arrays["joint_c"] - arrays["joint_b"]),
        ("diff_boundary_rate", arrays["bound_c"].astype(float) - arrays["bound_b"].astype(float)),
        ("diff_dropped_groups", arrays["dropped_c"] - arrays["dropped_b"]),
        ("diff_retained_groups", arrays["retained_c"] - arrays["retained_b"]),
        ("diff_interval_any_boundary_rate",
         arrays["ci_any_c"].astype(float) - arrays["ci_any_b"].astype(float)),
        ("diff_interval_ok_rate",
         arrays["ci_ok_c"].mean(axis=1) - arrays["ci_ok_b"].mean(axis=1)),
    ):
        out[key] = _triple(_safe_mean(arr), _boot_mean(arr, idx))
    # boundary / interior paired subsets
    for label, mask in (("boundary_both", arrays["bound_b"] & arrays["bound_c"]),
                        ("interior_both", ~arrays["bound_b"] & ~arrays["bound_c"])):
        if mask.any():
            sub_idx = _idx(int(mask.sum()), scope_base + 1 + (0 if label == "boundary_both" else 1), b)
            d_cov = (arrays["cov_c"] - arrays["cov_b"])[mask]
            d_joint = (arrays["joint_c"] - arrays["joint_b"])[mask]
            out[f"{label}_diff_marginal"] = _triple(_safe_mean(d_cov), _boot_mean(d_cov, sub_idx))
            out[f"{label}_diff_joint"] = _triple(_safe_mean(d_joint), _boot_mean(d_joint, sub_idx))
        else:
            out[f"{label}_diff_marginal"] = (float("nan"), float("nan"), float("nan"))
            out[f"{label}_diff_joint"] = (float("nan"), float("nan"), float("nan"))
    # interval paired metrics
    common = arrays["common"]
    d_width = arrays["d_width"]
    out["median_log_width_ratio_log"] = _triple(
        _safe_median(d_width), _boot_matrix_median(d_width, idx))
    med = out["median_log_width_ratio_log"][0]
    out["median_width_ratio"] = (
        float(np.exp(med)) if np.isfinite(med) else float("nan"),
        float(np.exp(out["median_log_width_ratio_log"][1]))
        if np.isfinite(out["median_log_width_ratio_log"][1]) else float("nan"),
        float(np.exp(out["median_log_width_ratio_log"][2]))
        if np.isfinite(out["median_log_width_ratio_log"][2]) else float("nan"),
    )
    out["mean_log_width_ratio_log"] = _triple(
        _safe_mean(d_width), _boot_matrix_mean(d_width, idx))
    # boundary rate difference on common intervals
    n_common_ds = common.sum(axis=1).astype(float)
    n_bound_b_ds = (common & arrays["bound_ib"]).sum(axis=1).astype(float)
    n_bound_c_ds = (common & arrays["bound_ic"]).sum(axis=1).astype(float)
    out["diff_interval_boundary_rate"] = _triple(
        _safe_ratio(n_bound_c_ds - n_bound_b_ds, n_common_ds),
        _boot_ratio(n_bound_c_ds - n_bound_b_ds, n_common_ds, idx))
    nb_both = common & ~arrays["bound_ib"] & ~arrays["bound_ic"]
    n_nb_ds = nb_both.sum(axis=1).astype(float)
    cov_nb_b_ds = (arrays["covered_b"] * nb_both).sum(axis=1).astype(float)
    cov_nb_c_ds = (arrays["covered_c"] * nb_both).sum(axis=1).astype(float)
    out["diff_nonboundary_coverage"] = _triple(
        _safe_ratio(cov_nb_c_ds - cov_nb_b_ds, n_nb_ds),
        _boot_ratio(cov_nb_c_ds - cov_nb_b_ds, n_nb_ds, idx))
    b_both = common & arrays["bound_ib"] & arrays["bound_ic"]
    n_b_ds = b_both.sum(axis=1).astype(float)
    cov_b_b_ds = (arrays["covered_b"] * b_both).sum(axis=1).astype(float)
    cov_b_c_ds = (arrays["covered_c"] * b_both).sum(axis=1).astype(float)
    out["diff_boundary_interval_coverage"] = _triple(
        _safe_ratio(cov_b_c_ds - cov_b_b_ds, n_b_ds),
        _boot_ratio(cov_b_c_ds - cov_b_b_ds, n_b_ds, idx))
    for j, name in enumerate(NAMES):
        out[f"diff_cov_{name}"] = _triple(
            _safe_mean(arrays["covered_c"][:, j].astype(float)
                       - arrays["covered_b"][:, j].astype(float)),
            _boot_mean(arrays["covered_c"][:, j].astype(float)
                       - arrays["covered_b"][:, j].astype(float), idx))
        out[f"median_log_width_ratio_log_{name}"] = _triple(
            _safe_median(d_width[:, j]),
            _boot_matrix_median(d_width[:, j][:, None], idx))
        med_j = out[f"median_log_width_ratio_log_{name}"][0]
        out[f"median_width_ratio_{name}"] = (
            float(np.exp(med_j)) if np.isfinite(med_j) else float("nan"),
            float(np.exp(out[f"median_log_width_ratio_log_{name}"][1]))
            if np.isfinite(out[f"median_log_width_ratio_log_{name}"][1]) else float("nan"),
            float(np.exp(out[f"median_log_width_ratio_log_{name}"][2]))
            if np.isfinite(out[f"median_log_width_ratio_log_{name}"][2]) else float("nan"),
        )
        out[f"diff_interval_boundary_rate_{name}"] = _triple(
            _safe_mean((arrays["bound_ic"][:, j] & common[:, j]).astype(float)
                       - (arrays["bound_ib"][:, j] & common[:, j]).astype(float)),
            _boot_mean((arrays["bound_ic"][:, j] & common[:, j]).astype(float)
                       - (arrays["bound_ib"][:, j] & common[:, j]).astype(float), idx))
        nb_j = nb_both[:, j]
        out[f"diff_nonboundary_coverage_{name}"] = _triple(
            _safe_mean(arrays["covered_c"][nb_j, j].astype(float)
                       - arrays["covered_b"][nb_j, j].astype(float)) if nb_j.any() else float("nan"),
            _boot_ratio((arrays["covered_c"][:, j] * nb_j).astype(float)
                        - (arrays["covered_b"][:, j] * nb_j).astype(float),
                        nb_j.astype(float), idx))
    return out


def _add_mc_rows(mc_rows, block, method, scope, stats, n_datasets, n_units):
    for metric, triple in stats.items():
        if triple is None or len(triple) != 3:
            continue
        mc_rows.append(dict(
            block=block, method=method, scope=scope, metric=metric,
            estimate=float(triple[0]), ci_low=float(triple[1]), ci_high=float(triple[2]),
            n_datasets=int(n_datasets), n_units=int(n_units), method_boot=PRIMARY_METHOD,
        ))


def analyze(out_dir: Path, block: str, candidates: list[str], b: int):
    block_dir = out_dir / block
    prepared = {}
    for name in candidates:
        df = load_trials(block_dir, name)
        prepared[name] = _prepare_method(df)
    baseline = prepared["baseline"]
    cand_name = next(n for n in candidates if n != "baseline")
    cand = prepared[cand_name]

    overall_rows = []
    mc_rows = []
    by_m_rows = []
    by_param_rows = []
    for mi, name in enumerate(candidates):
        p = prepared[name]
        point = _method_point_metrics(p)
        boot = _method_bootstrap(p, mi * 100, b)
        row = dict(block=block, method=name)
        row.update(point)
        for key, triple in boot.items():
            row[f"{key}_ci_low"] = triple[1]
            row[f"{key}_ci_high"] = triple[2]
        overall_rows.append(row)
        _add_mc_rows(mc_rows, block, name, "overall", boot, p["n_valid"], p["n_valid"] * 4)
        # Wilson auxiliary intervals for marginal and joint
        if p["n_valid"]:
            k_marg = int(round(float(p["cov"].sum()) * 4.0))
            w_marg = wilson_ci(k_marg, 4 * p["n_valid"])
            k_joint = int(round(float(p["joint"].sum())))
            w_joint = wilson_ci(k_joint, p["n_valid"])
            mc_rows.append(dict(
                block=block, method=name, scope="overall", metric="marginal",
                estimate=float(point["marginal"]), ci_low=w_marg[0], ci_high=w_marg[1],
                n_datasets=p["n_valid"], n_units=4 * p["n_valid"],
                method_boot="wilson_95_parameter_level_ignores_clustering"))
            mc_rows.append(dict(
                block=block, method=name, scope="overall", metric="joint",
                estimate=float(point["joint"]), ci_low=w_joint[0], ci_high=w_joint[1],
                n_datasets=p["n_valid"], n_units=p["n_valid"],
                method_boot="wilson_95_dataset_level"))
        # per-m
        for mj, m in enumerate(M_LIST):
            sub_df = p["df"][p["df"]["m"] == m]
            if len(sub_df) == 0:
                continue
            sub_p = _prepare_method(sub_df)
            sub_point = _method_point_metrics(sub_p)
            sub_boot = _method_bootstrap(sub_p, 1000 + mi * 100 + mj * 10, b)
            mrow = dict(block=block, method=name, m=int(m))
            mrow.update(sub_point)
            for key, triple in sub_boot.items():
                mrow[f"{key}_ci_low"] = triple[1]
                mrow[f"{key}_ci_high"] = triple[2]
            by_m_rows.append(mrow)
            _add_mc_rows(mc_rows, block, name, f"m={m}", sub_boot,
                         sub_p["n_valid"], sub_p["n_valid"] * 4)
        # per-parameter
        for j, pname in enumerate(NAMES):
            ok_j = p["ci_ok"][:, j]
            bound_j = p["ci_bound"][:, j]
            covered_j = p["covered"][:, j] if p["covered"] is not None else None
            prow = dict(
                block=block, method=name, parameter=pname,
                n_valid=p["n_valid"],
                coverage=float(covered_j.mean()) if covered_j is not None else float("nan"),
                interval_ok_rate=float(ok_j.mean()) if ok_j.size else float("nan"),
                interval_boundary_rate=_safe_ratio(bound_j.astype(float), ok_j.astype(float)),
                median_log_width=_safe_median(p["ci_width"][ok_j, j]),
                mean_log_width=_safe_mean(p["ci_width"][ok_j, j]),
                n_nonboundary=int((ok_j & ~bound_j).sum()),
                n_boundary=int((ok_j & bound_j).sum()),
                nonboundary_coverage=(_safe_mean(covered_j[ok_j & ~bound_j])
                                      if covered_j is not None else float("nan")),
                boundary_interval_coverage=(_safe_mean(covered_j[ok_j & bound_j])
                                            if covered_j is not None else float("nan")),
            )
            # bootstrap for per-parameter metrics
            n = p["n_valid"]
            if n:
                idx = _idx(n, 2000 + mi * 100 + j * 10, b)
                if covered_j is not None:
                    prow["coverage_ci_low"], prow["coverage_ci_high"] = _ci(
                        _boot_mean(covered_j.astype(float), idx))
                    nb_j = ok_j & ~bound_j
                    b_j = ok_j & bound_j
                    prow["nonboundary_coverage_ci_low"], prow["nonboundary_coverage_ci_high"] = _ci(
                        _boot_ratio((covered_j * nb_j).astype(float), nb_j.astype(float), idx))
                    prow["boundary_interval_coverage_ci_low"], prow["boundary_interval_coverage_ci_high"] = _ci(
                        _boot_ratio((covered_j * b_j).astype(float), b_j.astype(float), idx))
                prow["interval_boundary_rate_ci_low"], prow["interval_boundary_rate_ci_high"] = _ci(
                    _boot_ratio(bound_j.astype(float), ok_j.astype(float), idx))
                prow["median_log_width_ci_low"], prow["median_log_width_ci_high"] = _ci(
                    _boot_matrix_median(np.where(ok_j, p["ci_width"][:, j], np.nan)[:, None], idx))
            by_param_rows.append(prow)

    # paired analysis
    paired_point, paired_arrays = _paired_point_metrics(baseline, cand)
    paired_boot = _paired_bootstrap(paired_arrays, 3000, b)
    paired_row = dict(block=block, subset="overall", candidate=cand_name)
    paired_row.update(paired_point)
    for key, triple in paired_boot.items():
        paired_row[f"{key}_ci_low"] = triple[1]
        paired_row[f"{key}_ci_high"] = triple[2]
    paired_rows = [paired_row]
    _add_mc_rows(mc_rows, block, f"{cand_name}_minus_baseline", "overall",
                 paired_boot, paired_point.get("n_pairs", 0), paired_point.get("n_common_param_intervals", 0))
    # paired by m
    for mj, m in enumerate(M_LIST):
        bsub = baseline["df"][baseline["df"]["m"] == m]
        csub = cand["df"][cand["df"]["m"] == m]
        if len(bsub) == 0 or len(csub) == 0:
            continue
        bp = _prepare_method(bsub)
        cp = _prepare_method(csub)
        pp, pa = _paired_point_metrics(bp, cp)
        pb = _paired_bootstrap(pa, 3100 + mj * 10, b)
        prow = dict(block=block, subset=f"m={m}", candidate=cand_name)
        prow.update(pp)
        for key, triple in pb.items():
            prow[f"{key}_ci_low"] = triple[1]
            prow[f"{key}_ci_high"] = triple[2]
        paired_rows.append(prow)
        _add_mc_rows(mc_rows, block, f"{cand_name}_minus_baseline", f"m={m}", pb,
                     pp.get("n_pairs", 0), pp.get("n_common_param_intervals", 0))
    # paired by parameter
    for j, pname in enumerate(NAMES):
        pp, pa = _paired_point_metrics(baseline, cand)
        if pa is None:
            continue
        # per-parameter bootstrap uses the same paired dataset index but column j
        n = len(pa["ib"])
        idx = _idx(n, 3200 + j * 10, b)
        d_cov = (pa["covered_c"][:, j].astype(float) - pa["covered_b"][:, j].astype(float))
        d_width = pa["d_width"][:, j][:, None]
        common_j = pa["common"][:, j]
        nb_j = common_j & ~pa["bound_ib"][:, j] & ~pa["bound_ic"][:, j]
        b_j = common_j & pa["bound_ib"][:, j] & pa["bound_ic"][:, j]
        stats = {
            "diff_cov": _triple(_safe_mean(d_cov), _boot_mean(d_cov, idx)),
            "median_log_width_ratio_log": _triple(_safe_median(d_width), _boot_matrix_median(d_width, idx)),
            "diff_interval_boundary_rate": _triple(
                _safe_mean((pa["bound_ic"][:, j] & common_j).astype(float)
                           - (pa["bound_ib"][:, j] & common_j).astype(float)),
                _boot_mean((pa["bound_ic"][:, j] & common_j).astype(float)
                           - (pa["bound_ib"][:, j] & common_j).astype(float), idx)),
            "diff_nonboundary_coverage": _triple(
                _safe_mean(pa["covered_c"][nb_j, j].astype(float)
                           - pa["covered_b"][nb_j, j].astype(float)) if nb_j.any() else float("nan"),
                _boot_ratio((pa["covered_c"][:, j] * nb_j).astype(float)
                            - (pa["covered_b"][:, j] * nb_j).astype(float),
                            nb_j.astype(float), idx)),
        }
        med = stats["median_log_width_ratio_log"][0]
        stats["median_width_ratio"] = (
            float(np.exp(med)) if np.isfinite(med) else float("nan"),
            float(np.exp(stats["median_log_width_ratio_log"][1]))
            if np.isfinite(stats["median_log_width_ratio_log"][1]) else float("nan"),
            float(np.exp(stats["median_log_width_ratio_log"][2]))
            if np.isfinite(stats["median_log_width_ratio_log"][2]) else float("nan"),
        )
        prow = dict(block=block, subset=f"parameter={pname}", candidate=cand_name,
                    parameter=pname, n_pairs=n,
                    diff_cov=stats["diff_cov"][0],
                    diff_cov_ci_low=stats["diff_cov"][1], diff_cov_ci_high=stats["diff_cov"][2],
                    median_log_width_ratio_log=stats["median_log_width_ratio_log"][0],
                    median_log_width_ratio_log_ci_low=stats["median_log_width_ratio_log"][1],
                    median_log_width_ratio_log_ci_high=stats["median_log_width_ratio_log"][2],
                    median_width_ratio=stats["median_width_ratio"][0],
                    median_width_ratio_ci_low=stats["median_width_ratio"][1],
                    median_width_ratio_ci_high=stats["median_width_ratio"][2],
                    diff_interval_boundary_rate=stats["diff_interval_boundary_rate"][0],
                    diff_interval_boundary_rate_ci_low=stats["diff_interval_boundary_rate"][1],
                    diff_interval_boundary_rate_ci_high=stats["diff_interval_boundary_rate"][2],
                    diff_nonboundary_coverage=stats["diff_nonboundary_coverage"][0],
                    diff_nonboundary_coverage_ci_low=stats["diff_nonboundary_coverage"][1],
                    diff_nonboundary_coverage_ci_high=stats["diff_nonboundary_coverage"][2],
                    )
        paired_rows.append(prow)
        _add_mc_rows(mc_rows, block, f"{cand_name}_minus_baseline",
                     f"parameter={pname}", stats, n, int(common_j.sum()))

    # write outputs
    overall_df = pd.DataFrame(overall_rows)
    by_m_df = pd.DataFrame(by_m_rows)
    by_param_df = pd.DataFrame(by_param_rows)
    paired_df = pd.DataFrame(paired_rows)
    mc_df = pd.DataFrame(mc_rows)
    overall_df.to_csv(out_dir / "m5_metrics.csv", index=False)
    by_m_df.to_csv(out_dir / "m5_by_m.csv", index=False)
    by_param_df.to_csv(out_dir / "m5_by_parameter.csv", index=False)
    paired_df.to_csv(out_dir / "m5_paired.csv", index=False)
    mc_df.to_csv(out_dir / "m5_mc_intervals.csv", index=False)

    # decision
    base_row = next(r for r in overall_rows if r["method"] == "baseline")
    cand_row = next(r for r in overall_rows if r["method"] == cand_name)
    median_width_ratio = paired_row.get("median_width_ratio", float("nan"))
    crit = dict(
        candidate_marginal_ge_0_95=bool(cand_row["marginal"] >= 0.95),
        paired_delta_marginal_ci_low_gt_0=bool(paired_row.get("diff_marginal_ci_low", float("nan")) > 0.0),
        candidate_joint_ge_baseline=bool(cand_row["joint"] >= base_row["joint"] - 1e-12),
        candidate_valid_rate_ge_0_99=bool(cand_row["valid_rate"] >= 0.99),
        candidate_nonboundary_coverage_ge_0_95=bool(cand_row["nonboundary_coverage"] >= 0.95),
        median_width_ratio_le_material=bool(
            np.isfinite(median_width_ratio) and median_width_ratio <= WIDTH_RATIO_MATERIAL),
    )
    replication = all(crit[k] for k in (
        "candidate_marginal_ge_0_95", "paired_delta_marginal_ci_low_gt_0",
        "candidate_joint_ge_baseline", "candidate_valid_rate_ge_0_99"))
    informativeness = bool(crit["candidate_nonboundary_coverage_ge_0_95"]
                           and crit["median_width_ratio_le_material"])
    if not replication:
        classification = "M2 conclusion not replicated on block 700-719"
    elif informativeness:
        classification = "M2 conclusion replicated and supported as informative improvement"
    else:
        classification = "M2 coverage replicated but informativeness qualification required"
    decision = dict(
        block=block, generated_utc=now_utc(), candidate=cand_name,
        baseline=base_row, candidate_metrics=cand_row,
        paired=paired_row,
        criteria=crit,
        replication_criteria_pass=replication,
        informativeness_criteria_pass=informativeness,
        classification=classification,
        median_width_ratio=median_width_ratio,
        materiality_bound_width_ratio=WIDTH_RATIO_MATERIAL,
        bootstrap=dict(B=b, seed=BOOTSTRAP_SEED, method=PRIMARY_METHOD),
    )
    (out_dir / "m5_decision.json").write_text(
        json.dumps(decision, indent=2, ensure_ascii=False, default=float) + "\n")
    payload = dict(
        block=block, generated_utc=now_utc(),
        bootstrap=dict(B=b, seed=BOOTSTRAP_SEED, method=PRIMARY_METHOD),
        candidates=candidates,
        overall=overall_rows,
        by_m=by_m_rows,
        by_parameter=by_param_rows,
        paired=paired_rows,
        decision=decision,
    )
    (out_dir / "m5_metrics.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=float) + "\n")
    print(f"[{now_utc()}] wrote M5 metrics for {candidates}; classification={classification}",
          flush=True)
    return payload


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--block", type=str, default=BLOCK_NAME)
    ap.add_argument("--candidates", type=str, default="baseline,drop_high_cens_0.75")
    ap.add_argument("--bootstrap-b", type=int, default=BOOTSTRAP_B)
    a = ap.parse_args()
    out_dir = a.out_dir.resolve()
    names = [x.strip() for x in a.candidates.split(",") if x.strip()]
    for name in names:
        if name not in CANDIDATES:
            raise SystemExit(f"unknown candidate: {name}")
    if "baseline" not in names or len(names) < 2:
        raise SystemExit("need baseline and one candidate")
    analyze(out_dir, a.block, names, a.bootstrap_b)


if __name__ == "__main__":
    main()
