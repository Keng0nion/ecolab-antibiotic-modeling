"""Tests for the independent recomputation route (analysis plan section F)."""
import math

import numpy as np
import pytest
from scipy.stats import f as f_dist

from validation.models.two_stage_regoes import stage_one
from validation.research_replication.independent_recompute import (
    coverage_counts, f_threshold, joint_coverage, mcse, ols_slope_variance,
    r06_wrong_threshold, threshold_df, wilson_interval,
)
from validation.tests._tol import CLOSED_FORM, EXACT, TIGHT


def test_threshold_df_is_groups_minus_four_not_timepoints_minus_four():
    # 21 groups (one concentration each), m=5 time points: df must be 17, never 1.
    assert threshold_df(21) == 17
    assert f_threshold(21) == pytest.approx(4.451321772468127, rel=CLOSED_FORM)
    assert r06_wrong_threshold(5) == pytest.approx(161.4476387975882, rel=CLOSED_FORM)
    assert r06_wrong_threshold(5) != pytest.approx(f_threshold(21))
    # Reproduce the R06 failure mode explicitly for every m in the R06 design.
    for m in (5, 8, 12, 20, 40):
        assert r06_wrong_threshold(m) == pytest.approx(f_dist.ppf(0.95, 1, m - 4))
        assert f_threshold(21) == pytest.approx(f_dist.ppf(0.95, 1, 17))


def test_wilson_and_mcse_match_closed_form():
    lo, hi, c, h = wilson_interval(950, 1000)
    z = 1.959964
    p = 0.95
    den = 1 + z * z / 1000
    centre = (p + z * z / 2000) / den
    half = z * math.sqrt(p * (1 - p) / 1000 + z * z / (4 * 1000 ** 2)) / den
    assert c == pytest.approx(centre) and h == pytest.approx(half)
    assert lo == pytest.approx(centre - half) and hi == pytest.approx(centre + half)
    assert lo < 0.95 < hi
    assert mcse(0.95, 1000) == pytest.approx(math.sqrt(0.95 * 0.05 / 1000))


def test_coverage_counts_separate_V_and_N():
    covered = [True, True, False, False, True]
    valid = [True, True, True, False, True]
    out = coverage_counts(covered, valid)
    assert out == {"N": 5, "V": 4, "C": 3, "C_over_V": 0.75, "C_over_N": 0.6}
    empty = coverage_counts([False, False], [False, False])
    assert empty["V"] == 0 and math.isnan(empty["C_over_V"])


def test_joint_coverage_requires_all_four_parameters():
    mat = np.array([[True, True, True, True],
                    [True, True, False, True],
                    [True, True, True, True],
                    [False, False, False, False]])
    out = joint_coverage(mat, valid_by_dataset=[True, True, False, True])
    # dataset 3 invalid; dataset 4 valid but misses all; datasets 1-2 -> only 1 joint
    assert out["N"] == 4 and out["V"] == 3 and out["C"] == 1
    assert out["C_over_V"] == pytest.approx(1 / 3)


def test_stage_one_slope_and_variance_match_independent_ols():
    rng = np.random.default_rng(12345)
    rows = []
    for g, conc in enumerate([0.0, 0.5, 1.0, 2.0, 4.0, 8.0]):
        t = np.array([0.0, 0.5, 1.0, 1.5, 2.0])
        y = 5.0 - 0.8 * t + rng.normal(0, 0.1, len(t))
        for tk, yk in zip(t, y):
            rows.append({"group": str(g), "concentration_mg_l": str(conc), "time_h": str(tk),
                         "log10_cfu_ml": repr(float(yk)), "censoring": "none"})
    table = stage_one(rows)
    for g in table:
        t = np.array([float(r["time_h"]) for r in rows if r["group"] == g["group"]])
        y = np.array([float(r["log10_cfu_ml"]) for r in rows if r["group"] == g["group"]])
        slope, var = ols_slope_variance(t, y)
        assert g["slope"] == pytest.approx(slope, rel=TIGHT, abs=CLOSED_FORM)
        assert g["variance"] == pytest.approx(var, rel=TIGHT, abs=EXACT)
        assert g["df"] == len(t) - 2
