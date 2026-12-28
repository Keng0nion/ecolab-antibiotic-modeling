"""R33 branch-gap regression tests for regoes_logistic and curve_meta."""

from __future__ import annotations

import math

import numpy as np
import pytest

from validation.models import curve_meta
from validation.models.curve_meta import pool_curves, random_effects
from validation.models.profile import LOG10_N0, PSI_MAX
from validation.models.regoes_logistic import (
    Segment,
    advance_population,
    advance_population_log_odds,
    no_drug_growth_curve,
    ode_derivative,
    simulate_piecewise,
)
from validation.models.registry import load_growth_model_parameters
from validation.tests._tol import CLOSED_FORM, CROSS_PLATFORM_SERIALIZATION, TIGHT

PARAMETERS = load_growth_model_parameters()


def test_r33_advance_population_log_odds_zero_duration_and_rate():
    """Zero duration or zero rate returns the initial log10 population unchanged."""
    assert advance_population_log_odds(5.0, 0.4, 0.0, 9.0) == 5.0
    assert advance_population_log_odds(5.0, 0.0, 1.0, 9.0) == 5.0


def test_r33_advance_population_log_odds_large_negative_argument():
    """A large positive softplus argument stays finite and matches the fraction form."""
    value = advance_population_log_odds(-10.0, 0.1, 1.0, 9.0)
    assert math.isfinite(value)
    assert value <= 9.0
    assert value == pytest.approx(advance_population(-10.0, 0.1, 1.0, 9.0), abs=TIGHT)


def test_r33_simulate_piecewise_single_sample_across_multiple_segments():
    """One sample past three segments advances the state through each segment."""
    segments = [Segment(0.0, 1.0, 0.0), Segment(1.0, 2.0, 0.0), Segment(2.0, 3.0, 0.0)]
    rows = simulate_piecewise(segments, [3.0], 5.0, PARAMETERS)
    assert len(rows) == 1
    assert rows[0]["timeHours"] == 3.0
    assert rows[0]["concentrationMgPerL"] == 0.0
    expected = no_drug_growth_curve([3.0], 5.0, PARAMETERS)
    assert rows[0]["log10PopulationDensity"] == pytest.approx(
        float(np.asarray(expected)[0]), abs=TIGHT
    )


def test_r33_ode_derivative_zero_rate():
    """Zero net growth rate yields a zero derivative."""
    assert ode_derivative(5.0, 0.0, 9.0) == 0.0


def test_r33_random_effects_filters_none_zero_and_nonfinite():
    """None, zero, and non-finite entries are excluded from the usable set."""
    summary = random_effects([0.3, 0.5, float("inf")], [0.01, None, 0.01])
    assert summary["count"] == 1
    assert summary["estimate"] == pytest.approx(0.3)
    assert summary["standardError"] == pytest.approx(0.1)
    assert summary["method"] == "insufficient_curves"
    assert summary["betweenCurveVariance"] is None
    assert summary["iSquared"] is None
    summary2 = random_effects([0.3, 0.5], [0.01, 0.0])
    assert summary2["count"] == 1
    assert summary2["estimate"] == pytest.approx(0.3)
    assert summary2["standardError"] == pytest.approx(0.1)


def test_r33_random_effects_hksj_dispersion_above_two():
    """HKSJ dispersion above 2.0 marks the per-curve variances as uncalibrated."""
    summary = random_effects([0.0, 10.0, 10.0], [23.0, 1.0, 1.0])
    assert summary["remlHksj"]["betweenCurveVariance"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert summary["remlHksj"]["dispersion"] == pytest.approx(2.127659574468085, rel=CROSS_PLATFORM_SERIALIZATION)
    assert summary["remlHksj"]["variancesCalibrated"] is False
    assert summary["remlHksj"]["estimate"] == pytest.approx(9.787234042553191, rel=CROSS_PLATFORM_SERIALIZATION)
    assert summary["remlHksj"]["standardError"] == pytest.approx(1.020389685811217, rel=CROSS_PLATFORM_SERIALIZATION)


def test_r33_random_effects_i_squared_half_boundary():
    """I-squared exactly 0.5 stays on the non-heterogeneous side of the boundary."""
    summary = random_effects([0.0, 2.0], [1.0, 1.0])
    assert summary["iSquared"] == pytest.approx(0.5)
    assert summary["q"] == pytest.approx(2.0)
    assert summary["degreesOfFreedom"] == 1
    assert summary["betweenCurveVariance"] == pytest.approx(1.0, abs=CLOSED_FORM)


def test_r33_pool_curves_handles_none_standard_errors(monkeypatch):
    """A curve with missing standard errors pools with a None variance."""
    estimate = {
        "independentUnitId": "u1",
        "observationCount": 4,
        "parameters": {PSI_MAX: 0.4, LOG10_N0: 5.0},
        "standardErrors": {PSI_MAX: None, LOG10_N0: None},
        "macroRmse": 0.01,
        "pooledRmse": 0.02,
        "carryingCapacityLog10": 9.0,
    }
    monkeypatch.setattr(
        curve_meta, "per_curve_estimates", lambda grouped, parameters: [estimate]
    )
    pooled = pool_curves({}, PARAMETERS)
    assert pooled["curveCount"] == 1
    assert pooled["perCurveMacroRmse"] == pytest.approx(0.01)
    assert pooled["parameters"][PSI_MAX]["count"] == 0
    assert pooled["parameters"][PSI_MAX]["estimate"] is None
    assert pooled["parameters"][PSI_MAX]["standardError"] is None
    assert pooled["parameters"][PSI_MAX]["method"] == "insufficient_curves"
    assert pooled["heterogeneous"] is False


def test_r33_pool_curves_heterogeneous_boundary(monkeypatch):
    """I-squared exactly 0.5 is not flagged as heterogeneous."""
    estimates = [
        {
            "independentUnitId": "u1",
            "observationCount": 4,
            "parameters": {PSI_MAX: 0.0, LOG10_N0: 5.0},
            "standardErrors": {PSI_MAX: 1.0, LOG10_N0: 1.0},
            "macroRmse": 0.01,
            "pooledRmse": 0.02,
            "carryingCapacityLog10": 9.0,
        },
        {
            "independentUnitId": "u2",
            "observationCount": 4,
            "parameters": {PSI_MAX: 2.0, LOG10_N0: 5.0},
            "standardErrors": {PSI_MAX: 1.0, LOG10_N0: 1.0},
            "macroRmse": 0.01,
            "pooledRmse": 0.02,
            "carryingCapacityLog10": 9.0,
        },
    ]
    monkeypatch.setattr(
        curve_meta, "per_curve_estimates", lambda grouped, parameters: estimates
    )
    pooled = pool_curves({}, PARAMETERS)
    assert pooled["parameters"][PSI_MAX]["iSquared"] == pytest.approx(0.5)
    assert pooled["heterogeneous"] is False
