"""R33 branch-gap tests for validation.models.profile."""

from __future__ import annotations

import math

import numpy as np
import pytest

import validation.models.profile as profile
from validation.models.registry import load_growth_model_parameters
from validation.tests._tol import CLOSED_FORM, CROSS_PLATFORM_SERIALIZATION, NUMERICAL

PARAMETERS = load_growth_model_parameters()
PSI_MAX = profile.PSI_MAX
LOG10_N0 = profile.LOG10_N0
BOUNDS = {PSI_MAX: (0.0, 1.0), LOG10_N0: (0.0, 10.0)}
MLE = {PSI_MAX: 0.4, LOG10_N0: 5.0}


def _quadratic(vector):
    return 10.0 * (vector[0] - 0.4) ** 2 + (vector[1] - 5.0) ** 2 + 0.5


def test_r33_fit_latent_growth_objective_exception_is_handled(monkeypatch):
    """A ValueError from the first objective evaluation is caught as inf."""

    times = np.array([0.0, 1.0, 2.0, 3.0])
    fractions = profile.latent_fractions_at(
        times, 0.4, 5.0, PARAMETERS.carrying_capacity_log10
    )
    observed = 0.08 + 0.25 * fractions
    units = ["u"] * 4
    original = profile.profile_od_layer
    calls = {"count": 0}

    def wrapper(fractions_value, observed_value):
        calls["count"] += 1
        if calls["count"] == 1:
            raise ValueError("first call fails")
        return original(fractions_value, observed_value)

    monkeypatch.setattr(profile, "profile_od_layer", wrapper)
    fit = profile.fit_latent_growth(times, observed, units, PARAMETERS)
    assert calls["count"] > 1
    assert fit["status"] == "FIT_COMPLETED"
    assert fit["converged"] is True
    for name in (PSI_MAX, LOG10_N0):
        value = fit["parameters"][name]
        lower, upper = profile.DEFAULT_LATENT_BOUNDS[name]
        assert math.isfinite(value)
        assert lower <= value <= upper


def test_r33_optimize_free_starts_and_exception_fallback():
    """_optimize_free accepts explicit starts and maps objective errors to inf."""

    def raising(vector):
        raise ValueError("objective fails")

    best_value, best_full, evaluations = profile._optimize_free(
        raising, MLE, PSI_MAX, BOUNDS, starts=[{LOG10_N0: 5.0}]
    )
    assert math.isinf(best_value)
    assert best_full[PSI_MAX] == 0.4
    assert best_full[LOG10_N0] == 5.0
    assert evaluations > 0

    best_value, best_full, _evaluations = profile._optimize_free(
        _quadratic, MLE, PSI_MAX, BOUNDS, starts=[{LOG10_N0: 5.0}]
    )
    assert best_value == pytest.approx(0.5)
    assert best_full[PSI_MAX] == pytest.approx(0.4)
    assert best_full[LOG10_N0] == pytest.approx(5.0)


def test_r33_profile_parameter_brentq_fallback_on_nan_gap():
    """A zero-SSE platform inside the bracket makes brentq raise and fall back."""

    def objective(vector):
        if 0.24 <= vector[0] <= 0.249:
            return 0.0
        return _quadratic(vector)

    result = profile.profile_parameter(
        objective, MLE, PSI_MAX, BOUNDS, 10, point_count=5, refine=True
    )
    assert result["status"] == "ASSESSED"
    assert result["identifiability"]["status"] == "identified"
    lower = result["rootRefinement"]["sides"]["lower"]
    upper = result["rootRefinement"]["sides"]["upper"]
    assert lower["method"] == "linear_interpolation_fallback"
    assert lower["converged"] is True
    assert lower["value"] == pytest.approx(0.2470423, abs=NUMERICAL)
    assert upper["method"] == "brentq_bisection_interpolation"
    assert upper["converged"] is True


def test_r33_profile_parameter_relative_tolerance_zero_falls_back():
    """relative_tolerance=0 makes brentq reject xtol and use grid interpolation."""

    result = profile.profile_parameter(
        _quadratic,
        MLE,
        PSI_MAX,
        BOUNDS,
        10,
        relative_tolerance=0.0,
        point_count=5,
        refine=True,
    )
    assert result["status"] == "ASSESSED"
    sides = result["rootRefinement"]["sides"]
    assert sides["lower"]["method"] == "linear_interpolation_fallback"
    assert sides["upper"]["method"] == "linear_interpolation_fallback"
    assert sides["lower"]["converged"] is True
    assert sides["upper"]["converged"] is True
    assert result["profileCompatibleRange95"]["lower"] == pytest.approx(
        result["gridOnlyRange95"]["lower"], abs=CROSS_PLATFORM_SERIALIZATION
    )
    assert result["profileCompatibleRange95"]["upper"] == pytest.approx(
        result["gridOnlyRange95"]["upper"], abs=CROSS_PLATFORM_SERIALIZATION
    )


def test_r33_profile_parameter_raising_objective_not_assessed():
    """A raising objective with an explicit mle_objective yields NOT_ASSESSED."""

    def raising(vector):
        raise ValueError("objective fails")

    result = profile.profile_parameter(
        raising, MLE, PSI_MAX, BOUNDS, 10, point_count=5, mle_objective=1.0
    )
    assert result["status"] == "NOT_ASSESSED"
    assert result["convergedPointCount"] == 1
    assert result["nonConvergedPointCount"] == 4
    assert result["profileCompatibleRange95"] == {"lower": None, "upper": None}
    assert result["identifiability"]["status"] == "NOT_ASSESSED"


def test_r33_profile_parameter_crossing_not_in_first_grid_interval():
    """With seven points the crossing sits in a later interval than the first."""

    result = profile.profile_parameter(
        _quadratic, MLE, PSI_MAX, BOUNDS, 10, point_count=7, refine=True
    )
    assert result["status"] == "ASSESSED"
    assert result["identifiability"]["status"] == "identified"
    assert result["profileCompatibleRange95"]["lower"] == pytest.approx(
        0.2469708, abs=NUMERICAL
    )
    assert result["profileCompatibleRange95"]["upper"] == pytest.approx(
        0.5530293, abs=NUMERICAL
    )
    lower_bracket = result["rootRefinement"]["sides"]["lower"]["bracket"]
    assert lower_bracket[0] == pytest.approx(0.4)
    assert lower_bracket[1] == pytest.approx(1.0 / 6.0)


def test_r33_profile_latent_model_not_assessed_when_fit_sse_zero():
    """A zero fit SSE makes the estimate point invalid and the model NOT_ASSESSED."""

    times = np.array([0.0, 1.0, 2.0, 3.0])
    fractions = profile.latent_fractions_at(
        times, 0.4, 5.0, PARAMETERS.carrying_capacity_log10
    )
    observed = 0.08 + 0.25 * fractions
    fit = {
        "parameters": {PSI_MAX: 0.4, LOG10_N0: 5.0},
        "sumSquaredError": 0.0,
    }
    result = profile.profile_latent_model(
        times, observed, PARAMETERS, fit, point_count=3, refine=False
    )
    assert result["status"] == "NOT_ASSESSED"
    for name in (PSI_MAX, LOG10_N0):
        assert result["parameters"][name]["status"] == "NOT_ASSESSED"


def test_r33_thresholds_filter_none_and_nonfinite_scale():
    """None entries are filtered and an overflowing mean returns None."""

    values = [None] * 20 + [1.0] * 20
    assert profile.calibrated_threshold(values) == pytest.approx(0.5)
    assert profile.bartlett_threshold(values) == pytest.approx(
        1.920729410347062, rel=CLOSED_FORM
    )
    with np.errstate(over="ignore"):
        assert profile.bartlett_threshold([1e308] * 20) is None


def test_r33_latent_fractions_extreme_negative_time_stays_bounded():
    """Extreme negative time saturates to a bounded finite fraction."""

    values = profile.latent_fractions_at([-100.0], 0.8, 9.0, 9.0)
    assert np.isfinite(values).all()
    assert ((values >= 0) & (values <= 1)).all()
