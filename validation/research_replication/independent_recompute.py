"""Independent recomputation helpers for key quantities in the two-stage analysis.

This module intentionally does not import the fitting or inference code of
``validation.models.two_stage_regoes``.  It recomputes thresholds, Wilson intervals,
Monte Carlo standard errors, coverage counts, joint coverage and OLS stage-one
slopes/variances through separate code paths (SciPy distributions and NumPy linear
algebra), so that summary tables can be cross-checked against an independent route.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.stats import f as f_dist
from scipy.stats import linregress

Z95 = 1.959964


def threshold_df(n_groups: int) -> int:
    """Residual degrees of freedom of the four-parameter stage-two fit: G - 4."""
    if n_groups <= 4:
        raise ValueError("at least five groups are required")
    return int(n_groups) - 4


def f_threshold(n_groups: int, alpha: float = 0.05) -> float:
    """Two-sided F(1, G-4) critical value at level 1-alpha."""
    return float(f_dist.ppf(1.0 - alpha, 1, threshold_df(n_groups)))


def r06_wrong_threshold(m_timepoints: int, alpha: float = 0.05) -> float:
    """The R06 defect: F(1, m-4) using time points per trajectory as df2."""
    return float(f_dist.ppf(1.0 - alpha, 1, int(m_timepoints) - 4))


def wilson_interval(c: int, v: int, z: float = Z95):
    """Wilson score interval for c successes out of v; returns (low, high, centre, half)."""
    if v <= 0:
        return (float("nan"), float("nan"), float("nan"), float("nan"))
    p = c / v
    den = 1.0 + z * z / v
    centre = (p + z * z / (2 * v)) / den
    half = z * math.sqrt(p * (1 - p) / v + z * z / (4 * v * v)) / den
    return (centre - half, centre + half, centre, half)


def mcse(p: float, n: int) -> float:
    """Monte Carlo standard error of a proportion."""
    if n <= 0:
        return float("nan")
    return math.sqrt(p * (1.0 - p) / n)


def coverage_counts(covered, valid=None):
    """Return dict with N, V, C, C/V, C/N; invalid fits count in N but not V."""
    cov = np.asarray(covered, dtype=bool)
    if valid is None:
        val = np.ones_like(cov, dtype=bool)
    else:
        val = np.asarray(valid, dtype=bool)
    if cov.shape != val.shape:
        raise ValueError("covered and valid must have the same shape")
    n = int(cov.size)
    v = int(val.sum())
    c = int((cov & val).sum())
    return {"N": n, "V": v, "C": c, "C_over_V": (c / v if v else float("nan")),
            "C_over_N": (c / n if n else float("nan"))}


def joint_coverage(covered_by_parameter, valid_by_dataset=None):
    """Dataset-level joint coverage: all four parameters covered in a valid dataset.

    ``covered_by_parameter`` has shape (n_datasets, n_parameters).  A dataset is valid
    only when every parameter fit is valid; the joint indicator is the AND across
    parameters.  Returns the same count dictionary as :func:`coverage_counts`.
    """
    arr = np.asarray(covered_by_parameter, dtype=bool)
    if arr.ndim != 2:
        raise ValueError("expected a 2-D dataset x parameter matrix")
    if valid_by_dataset is None:
        valid = np.ones(arr.shape[0], dtype=bool)
    else:
        valid = np.asarray(valid_by_dataset, dtype=bool)
    return coverage_counts(arr.all(axis=1), valid)


def ols_slope_variance(t, y):
    """Independent OLS slope and its variance for a single trajectory.

    Uses ``scipy.stats.linregress`` for the slope and a separate residual sum of
    squares for the variance; agrees with the engine's closed-form stage one.
    """
    t = np.asarray(t, float)
    y = np.asarray(y, float)
    if t.shape != y.shape or t.ndim != 1 or len(t) < 3:
        raise ValueError("need two 1-D arrays with at least three points")
    if len(set(t.tolist())) != len(t):
        raise ValueError("time points must be distinct")
    lr = linregress(t, y)
    slope = float(lr.slope)
    resid = y - (lr.intercept + slope * t)
    sxx = float(np.sum((t - t.mean()) ** 2))
    variance = float(np.sum(resid ** 2) / (len(t) - 2) / sxx)
    return slope, variance
