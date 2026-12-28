"""Direct-OD growth curves: analytic Jacobian, inflection slope, recovery."""

from __future__ import annotations

import numpy as np
import pytest

from validation.models.growth_curves import (
    PARAMETER_NAMES,
    curve,
    fit_direct_od,
    jacobian,
    maximum_od_slope,
    mean_trajectory_mse,
)
from validation.tests._tol import (
    CLOSED_FORM,
    CROSS_PLATFORM_SERIALIZATION,
    OPTIMIZER,
    OPTIMIZER_TIGHT,
)

BOUNDS = {
    "baselineOd": (0.0, 0.3),
    "amplitudeOd": (0.001, 1.0),
    "ratePerHour": (0.001, 4.0),
    "timingHours": (0.0, 30.0),
}

TRUTH = {
    "baselineOd": 0.08,
    "amplitudeOd": 0.30,
    "ratePerHour": 0.55,
    "timingHours": 9.0,
}


@pytest.mark.parametrize("model", ["logistic", "gompertz"])
def test_jacobian_matches_finite_differences(model):
    times = np.linspace(0.0, 22.0, 45)
    analytic = jacobian(model, times, TRUTH)
    step = 1e-6
    for column, name in enumerate(PARAMETER_NAMES):
        plus = dict(TRUTH)
        minus = dict(TRUTH)
        plus[name] += step
        minus[name] -= step
        numeric = (curve(model, times, plus) - curve(model, times, minus)) / (2 * step)
        assert np.allclose(analytic[:, column], numeric, rtol=OPTIMIZER_TIGHT, atol=CROSS_PLATFORM_SERIALIZATION)


@pytest.mark.parametrize(
    "model,divisor", [("logistic", 4.0), ("gompertz", np.e)]
)
def test_inflection_slope(model, divisor):
    """The maximum OD slope at ``t = ti`` is ``A r / 4`` (logistic) or ``A r / e``."""

    step = 1e-5
    timing = TRUTH["timingHours"]
    upper = curve(model, np.array([timing + step]), TRUTH)[0]
    lower = curve(model, np.array([timing - step]), TRUTH)[0]
    numerical_slope = (upper - lower) / (2 * step)
    expected = TRUTH["amplitudeOd"] * TRUTH["ratePerHour"] / divisor
    assert numerical_slope == pytest.approx(expected, rel=OPTIMIZER)
    assert maximum_od_slope(model, TRUTH) == pytest.approx(expected)

    # The rate derivative vanishes exactly at the inflection, which is why a
    # single time point near ti carries almost no information about r.
    at_inflection = jacobian(model, np.array([timing]), TRUTH)
    assert at_inflection[0, 2] == pytest.approx(0.0, abs=CLOSED_FORM)


@pytest.mark.parametrize("model", ["logistic", "gompertz"])
def test_curve_is_bounded_by_asymptotes(model):
    """Both curves approach b from below and b + A from above."""

    values = curve(model, np.array([-1000.0, 1000.0]), TRUTH)
    assert values[0] == pytest.approx(TRUTH["baselineOd"], abs=CROSS_PLATFORM_SERIALIZATION)
    assert values[1] == pytest.approx(
        TRUTH["baselineOd"] + TRUTH["amplitudeOd"], rel=CROSS_PLATFORM_SERIALIZATION
    )
    # The curve rises monotonically from its start to the inflection time.
    start = curve(model, np.array([0.0]), TRUTH)[0]
    inflection = curve(model, np.array([TRUTH["timingHours"]]), TRUTH)[0]
    assert start >= TRUTH["baselineOd"]
    assert inflection > start


@pytest.mark.parametrize("model", ["logistic", "gompertz"])
def test_recovery_from_synthetic_curves(model):
    rng = np.random.default_rng(7)
    times = np.arange(0.5, 22.5, 0.5)
    trajectories = []
    for _ in range(8):
        values = curve(model, times, TRUTH) + rng.normal(0.0, 0.002, size=times.size)
        trajectories.append((times, values))
    fit = fit_direct_od(model, trajectories, BOUNDS)
    assert fit["converged"]
    for name in PARAMETER_NAMES:
        span = BOUNDS[name][1] - BOUNDS[name][0]
        assert abs(fit["parameters"][name] - TRUTH[name]) <= 0.02 * span


def test_mean_trajectory_mse_weights_curves_equally():
    short_times = np.array([1.0, 2.0])
    long_times = np.array([1.0, 2.0, 3.0, 4.0])
    parameters = dict(TRUTH)
    short = (short_times, curve("logistic", short_times, parameters) + 1.0)
    long = (long_times, curve("logistic", long_times, parameters))
    objective = mean_trajectory_mse("logistic", [short, long], parameters)
    # One curve is perfect, one has residual 1.0 everywhere: mean of (1, 0) = 0.5.
    assert objective == pytest.approx(0.5)


def test_unknown_model_rejected():
    with pytest.raises(ValueError):
        curve("richards", np.array([1.0]), TRUTH)
