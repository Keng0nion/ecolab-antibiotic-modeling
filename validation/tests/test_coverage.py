"""Coverage calibration: thresholds, Wilson intervals, and one-sided handling."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import chi2, f as f_distribution

from validation.models.profile import (
    PROFILE_THRESHOLD_95,
    bartlett_threshold,
    calibrated_threshold,
    finite_sample_threshold,
)
from validation.parameter_recovery.coverage import (
    COVERAGE_NOISES,
    COVERAGE_TRUTHS,
    CoverageCell,
    _coverage_record,
    _covered,
    wilson_interval,
)
from validation.tests._tol import CLOSED_FORM


@pytest.mark.parametrize("n,p", [(21,4), (352,4), (50,3)])
def test_finite_sample_threshold_matches_profiled_sse(n,p):
    s0 = 2.5
    s1 = s0 * (1 + f_distribution.ppf(0.95, 1, n-p)/(n-p))
    assert finite_sample_threshold(n,p) == pytest.approx(n/2 * np.log(s1/s0), rel=CLOSED_FORM)


def test_default_mean_parameter_count():
    assert finite_sample_threshold(352) == finite_sample_threshold(352,4)


def test_finite_sample_threshold_is_larger_than_the_asymptotic_one():
    threshold = finite_sample_threshold(352, 4, 0.95)
    assert threshold > PROFILE_THRESHOLD_95
    # The gap is small: this is a one-percentage-point effect, not a rescaling.
    assert threshold < 1.03 * PROFILE_THRESHOLD_95


def test_finite_sample_threshold_needs_positive_residual_dof():
    assert finite_sample_threshold(5, 5, 0.95) is None
    assert finite_sample_threshold(4, 5, 0.95) is None


def test_calibrated_threshold_is_half_the_empirical_quantile():
    values = [float(value) for value in chi2.rvs(1, size=500, random_state=7)]
    threshold = calibrated_threshold(values, 0.95)
    assert threshold == pytest.approx(0.5 * float(np.quantile(values, 0.95)), rel=CLOSED_FORM)


def test_calibrated_threshold_requires_enough_values():
    assert calibrated_threshold([1.0] * 19, 0.95) is None
    assert calibrated_threshold([1.0] * 20, 0.95) is not None


def test_bartlett_threshold_scales_the_mean():
    values = [1.0] * 100
    assert bartlett_threshold(values, 0.95) == pytest.approx(0.5 * chi2.ppf(0.95, 1), rel=CLOSED_FORM)
    inflated = bartlett_threshold([1.05] * 100, 0.95)
    assert inflated == pytest.approx(1.05 * 0.5 * chi2.ppf(0.95, 1), rel=CLOSED_FORM)


def test_bartlett_threshold_requires_enough_values():
    assert bartlett_threshold([1.0] * 19, 0.95) is None


def test_wilson_interval_brackets_the_proportion():
    lower, upper = wilson_interval(500, 540)
    assert lower < 500 / 540 < upper
    assert 0.0 <= lower and upper <= 1.0
    assert wilson_interval(0, 0) == (None, None)


def test_open_interval_is_unbounded_not_empty():
    open_lower = {"lower": None, "upper": 3.69, "openLower": True, "openUpper": False, "assessed": True}
    assert _covered(open_lower, 3.55) is True
    assert _covered(open_lower, 3.90) is False

    open_upper = {"lower": 4.10, "upper": None, "openLower": False, "openUpper": True, "assessed": True}
    assert _covered(open_upper, 4.40) is True
    assert _covered(open_upper, 3.90) is False


def test_unassessed_or_truncated_interval_is_not_counted():
    unassessed = {"lower": None, "upper": None, "openLower": False, "openUpper": False, "assessed": False}
    assert _covered(unassessed, 4.6) is None
    truncated = {"lower": None, "upper": 4.7, "openLower": False, "openUpper": False, "assessed": True}
    assert _covered(truncated, 4.6) is None


def test_coverage_record_reports_every_threshold_mode():
    cell = CoverageCell(truth_index=2, noise_index=0, replicate=0, seed=20261202)
    thresholds = {
        "asymptotic": PROFILE_THRESHOLD_95,
        "finiteSample": finite_sample_threshold(352, 4, 0.95),
        "bartlett": 2.05,
    }
    record = _coverage_record(cell, thresholds, point_count=5)
    assert set(record["parameters"]) == set(thresholds)
    for entry in record["parameters"].values():
        for name in ("psiMaxLog10PerHour", "initialStates.pooled.log10PopulationDensity"):
            assert "assessed" in entry[name]
            assert "openLower" in entry[name]
            assert "openUpper" in entry[name]
    # A wider threshold can only widen the interval.
    narrow = record["parameters"]["asymptotic"]["psiMaxLog10PerHour"]
    wide = record["parameters"]["bartlett"]["psiMaxLog10PerHour"]
    assert wide["width"] >= narrow["width"] - 1e-12


def test_design_grid_matches_the_documented_cells():
    assert len(COVERAGE_TRUTHS) == 6
    assert len(COVERAGE_NOISES) == 3
    assert len(COVERAGE_TRUTHS) * len(COVERAGE_NOISES) == 18
