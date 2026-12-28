"""Seeded property/fuzz tests for the remaining Python model modules (R19).

Covers profile likelihood, the OD observation layer, logistic dynamics, direct
OD growth curves, curve meta-analysis and registry resolution.  All random
draws use fixed seeds; assertions are invariants (bounds, monotonicity,
consistency, finite values, strict JSON, determinism).  Known defects on main
are recorded in docs/R19-optimization.md rather than asserted as expected.
"""

from __future__ import annotations

import json
import math
import shutil
import warnings

import numpy as np
import pytest
from scipy.stats import chi2 as chi2_dist
from scipy.stats import f as f_dist

from validation.models.curve_meta import (
    _curve_information,
    _dl_tau_squared,
    _reml_tau_squared,
    per_curve_estimates,
    pool_curves,
    random_effects,
)
from validation.models.growth_curves import (
    MODEL_IDS,
    PARAMETER_NAMES,
    curve,
    fit_direct_od,
    jacobian,
    maximum_od_slope,
    mean_trajectory_mse,
)
from validation.models.observation import (
    MINIMUM_SCALE_OD,
    apply_od_layer,
    latent_fraction,
    profile_od_layer,
    profile_od_layer_scipy,
)
from validation.models.profile import (
    DEFAULT_LATENT_BOUNDS,
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PSI_MAX,
    bartlett_threshold,
    calibrated_threshold,
    finite_sample_threshold,
    fit_latent_growth,
    gaussian_profile_nll,
    latent_fractions_at,
    profile_grid,
    profile_latent_model,
    profile_parameter,
)
from validation.models.regoes_logistic import (
    LN10,
    Segment,
    advance_population,
    advance_population_log_odds,
    net_growth_rate,
    net_growth_rate_log_space,
    no_drug_growth_curve,
    ode_derivative,
    simulate_piecewise,
)
from validation.models.registry import (
    REGISTRY_DIR,
    DrugParameters,
    GrowthModelParameters,
    load_growth_model_parameters,
)
from validation.tests._tol import (
    BOUNDARY_ABS,
    CLOSED_FORM,
    CROSS_PLATFORM_SERIALIZATION,
    NUMERICAL,
    OPTIMIZER,
    OPTIMIZER_STRICT,
    STATISTICAL,
    TIGHT,
)

PARAMETERS = load_growth_model_parameters()
DRUG = PARAMETERS.drug("ciprofloxacin")


def _json_ok(value) -> str:
    text = json.dumps(value, allow_nan=False, sort_keys=True)
    json.loads(text)
    return text


# --------------------------------------------------------------------------- #
# Profile thresholds, grid and parameter profiling
# --------------------------------------------------------------------------- #


def test_r19_profile_thresholds_and_nll_properties():
    thresholds = [finite_sample_threshold(n, 4) for n in range(5, 40)]
    assert all(v is not None and math.isfinite(v) and v > 0 for v in thresholds)
    assert all(thresholds[i] >= thresholds[i + 1] - 1e-12 for i in range(len(thresholds) - 1))
    assert finite_sample_threshold(4, 4) is None
    assert finite_sample_threshold(3, 4) is None
    low = finite_sample_threshold(10, 4, 0.90)
    mid = finite_sample_threshold(10, 4, 0.95)
    high = finite_sample_threshold(10, 4, 0.99)
    assert low < mid < high

    values = [float(v) for v in np.linspace(0.5, 4.0, 25)]
    assert calibrated_threshold(values[:19]) is None
    calibrated = calibrated_threshold(values)
    assert calibrated == pytest.approx(0.5 * float(np.quantile(values, 0.95)), rel=CLOSED_FORM)
    assert calibrated_threshold([1.0] * 20) == pytest.approx(0.5, rel=CLOSED_FORM)
    assert calibrated_threshold([float("nan")] * 20) is None
    assert calibrated_threshold(values, 0.90) <= calibrated <= calibrated_threshold(values, 0.99)

    assert bartlett_threshold(values[:19]) is None
    assert bartlett_threshold([0.0] * 20) is None
    bartlett = bartlett_threshold([2.0] * 20)
    assert bartlett == pytest.approx(0.5 * 2.0 * float(chi2_dist.ppf(0.95, 1)), rel=CLOSED_FORM)
    assert bartlett_threshold(values, 0.90) <= bartlett <= bartlett_threshold(values, 0.99)
    assert bartlett_threshold([float("inf")] * 20) is None

    for sse in (1e-6, 0.1, 1.0, 100.0):
        nll = gaussian_profile_nll(sse, 20)
        assert nll == pytest.approx(0.5 * 20 * math.log(sse / 20.0), rel=CLOSED_FORM)
    assert gaussian_profile_nll(0.0, 20) is None
    assert gaussian_profile_nll(-1.0, 20) is None
    assert gaussian_profile_nll(float("nan"), 20) is None
    assert gaussian_profile_nll(1.0, 0) is None
    assert gaussian_profile_nll(1.0, 10) < gaussian_profile_nll(2.0, 10)


def test_r19_latent_fractions_monotone_and_bounded():
    rng = np.random.default_rng(101)
    times = np.array([0.0, 0.5, 1.0, 2.0, 4.0, 8.0, 12.0])
    for _ in range(8):
        psi = float(rng.uniform(0.05, 0.8))
        initial = float(rng.uniform(3.0, 8.5))
        carrying = 9.0
        values = latent_fractions_at(times, psi, initial, carrying)
        assert values.shape == times.shape
        assert np.isfinite(values).all()
        assert np.all(values >= 0.0) and np.all(values <= 1.0 + 1e-12)
        assert np.all(np.diff(values) >= -1e-12)
        assert values[0] == pytest.approx(10.0 ** (initial - carrying), rel=CLOSED_FORM)
        negative = latent_fractions_at([-1.0], psi, initial, carrying)
        assert negative[0] <= values[0] + 1e-12
        _json_ok(values.tolist())
    above = latent_fractions_at([0.0, 1.0], 0.4, 10.0, 9.0)
    assert np.allclose(above, 1.0)


def test_r19_profile_grid_and_parameter_properties():
    rng = np.random.default_rng(103)
    for _ in range(10):
        lo, hi = sorted(rng.uniform(-5.0, 5.0, 2))
        if hi - lo < 1e-3:
            hi = lo + 1.0
        estimate = float(rng.uniform(lo, hi))
        count = int(rng.integers(3, 10))
        grid = profile_grid(lo, hi, estimate, count)
        assert len(grid) == count
        assert grid[0] == pytest.approx(lo, rel=CLOSED_FORM, abs=CLOSED_FORM)
        assert grid[-1] == pytest.approx(hi, rel=CLOSED_FORM, abs=CLOSED_FORM)
        assert all(grid[i] < grid[i + 1] for i in range(count - 1))
        assert any(abs(v - estimate) < 1e-12 for v in grid)
    outside = profile_grid(0.0, 1.0, 2.0, 5)
    assert outside[0] == 0.0 and outside[-1] == 1.0
    assert all(0.0 <= v <= 1.0 for v in outside)
    with pytest.raises(ValueError):
        profile_grid(0.0, 1.0, 0.5, 2)

    def objective(vector):
        return 1.0 + 100.0 * (vector[0] - 0.4) ** 2 + 10.0 * (vector[1] - 5.0) ** 2

    mle = {PSI_MAX: 0.4, LOG10_N0: 5.0}
    bounds = {PSI_MAX: (0.05, 0.8), LOG10_N0: (3.0, 8.5)}
    result = profile_parameter(objective, mle, PSI_MAX, bounds, 20, point_count=5)
    assert result["status"] == "ASSESSED"
    assert result["identifiability"]["status"] == "identified"
    assert result["openLower"] is False and result["openUpper"] is False
    interval = result["profileCompatibleRange95"]
    assert interval["lower"] is not None and interval["upper"] is not None
    assert 0.05 <= interval["lower"] <= 0.4 <= interval["upper"] <= 0.8
    assert len(result["points"]) == 5
    for point in result["points"]:
        assert 0.05 <= point["value"] <= 0.8
        assert point["deltaNegativeLogLikelihood"] is None or point["deltaNegativeLogLikelihood"] >= 0
    _json_ok(result)
    again = profile_parameter(objective, mle, PSI_MAX, bounds, 20, point_count=5)
    assert _json_ok(again) == _json_ok(result)
    unrefined = profile_parameter(objective, mle, PSI_MAX, bounds, 20, point_count=5, refine=False)
    assert unrefined["rootRefinement"]["enabled"] is False
    assert unrefined["status"] == "ASSESSED"
    narrow = profile_parameter(objective, mle, PSI_MAX, bounds, 20, point_count=5, threshold=0.5)
    wide = profile_parameter(objective, mle, PSI_MAX, bounds, 20, point_count=5, threshold=5.0)
    assert narrow["status"] == "ASSESSED" and wide["status"] == "ASSESSED"
    assert narrow["profileCompatibleRange95"]["lower"] >= interval["lower"] - 1e-9
    assert narrow["profileCompatibleRange95"]["upper"] <= interval["upper"] + 1e-9
    assert wide["profileCompatibleRange95"]["lower"] <= interval["lower"] + 1e-9
    assert wide["profileCompatibleRange95"]["upper"] >= interval["upper"] - 1e-9
    with pytest.raises(ValueError):
        profile_parameter(objective, mle, "unknown", bounds, 20)
    with pytest.raises(ValueError):
        profile_parameter(objective, mle, PSI_MAX, bounds, 20, point_count=2)


# --------------------------------------------------------------------------- #
# Latent growth fit and profile
# --------------------------------------------------------------------------- #


def test_r19_fit_latent_growth_and_profile_latent_model():
    rng = np.random.default_rng(107)
    times = np.linspace(0.0, 12.0, 13)
    carrying = PARAMETERS.carrying_capacity_log10
    fractions = latent_fractions_at(times, 0.4, 5.0, carrying)
    observed = 0.05 + 0.8 * fractions + rng.normal(0.0, 0.005, times.size)
    units = ["u1"] * times.size
    fit = fit_latent_growth(times, observed, units, PARAMETERS)
    assert fit["status"] == "FIT_COMPLETED"
    assert fit["converged"] is True
    assert fit["evaluations"] > 0
    assert math.isfinite(fit["sumSquaredError"]) and fit["sumSquaredError"] >= 0
    assert fit["negativeLogLikelihood"] is None or math.isfinite(fit["negativeLogLikelihood"])
    for name in LATENT_PARAMETER_NAMES:
        lo, hi = DEFAULT_LATENT_BOUNDS[name]
        assert lo <= fit["parameters"][name] <= hi
    assert fit["metrics"]["observationCount"] == times.size
    assert fit["metrics"]["independentUnitCount"] == 1
    assert math.isfinite(fit["metrics"]["pooledRmse"])
    assert len(fit["perUnit"]) == 1
    assert len(fit["runs"]) >= 1
    _json_ok(fit)
    again = fit_latent_growth(times, observed, units, PARAMETERS)
    assert _json_ok(again) == _json_ok(fit)

    constant = fit_latent_growth(times, np.full(times.size, 0.5), units, PARAMETERS)
    assert constant["status"] == "FIT_COMPLETED"
    assert math.isfinite(constant["sumSquaredError"])
    _json_ok(constant)

    profile = profile_latent_model(times, observed, PARAMETERS, fit, point_count=3)
    assert profile["status"] in {"ASSESSED", "NOT_ASSESSED"}
    assert set(profile["parameters"]) == set(LATENT_PARAMETER_NAMES)
    for name in LATENT_PARAMETER_NAMES:
        entry = profile["parameters"][name]
        assert entry["status"] in {"ASSESSED", "NOT_ASSESSED"}
        assert entry["parameter"] == name
    _json_ok(profile)


# --------------------------------------------------------------------------- #
# Observation layer
# --------------------------------------------------------------------------- #


def test_r19_observation_layer_properties():
    rng = np.random.default_rng(109)
    carrying = 9.0
    for _ in range(6):
        x = rng.uniform(-5.0, carrying, 8)
        fraction = latent_fraction(x, carrying)
        assert fraction.shape == x.shape
        assert np.isfinite(fraction).all()
        assert np.all(fraction >= 0.0) and np.all(fraction <= 1.0)
        assert np.allclose(fraction, np.minimum(1.0, 10.0 ** (x - carrying)), rtol=CLOSED_FORM)
        ordered = np.sort(x)
        assert np.all(np.diff(latent_fraction(ordered, carrying)) >= -1e-12)
        assert latent_fraction(carrying, carrying) == pytest.approx(1.0)
        with pytest.raises(ValueError):
            latent_fraction(carrying + 1e-6, carrying)

    for _ in range(6):
        fraction = rng.uniform(0.0, 1.0, 10)
        baseline = float(rng.uniform(0.0, 0.5))
        scale = float(rng.uniform(0.05, 2.0))
        od = apply_od_layer(fraction, baseline, scale)
        assert np.allclose(od, baseline + scale * fraction, rtol=CLOSED_FORM)
        assert np.all(np.diff(od[np.argsort(fraction)]) >= -1e-12)
    with pytest.raises(ValueError):
        apply_od_layer([0.5], -0.1, 1.0)
    with pytest.raises(ValueError):
        apply_od_layer([0.5], 0.1, 0.0)

    for _ in range(6):
        n = int(rng.integers(4, 15))
        fraction = np.sort(rng.uniform(0.0, 1.0, n))
        baseline = float(rng.uniform(0.0, 0.3))
        scale = float(rng.uniform(0.1, 1.5))
        observed = np.maximum(0.0, baseline + scale * fraction + rng.normal(0.0, 0.01, n))
        layer = profile_od_layer(fraction, observed)
        assert layer.baseline_od >= 0.0
        assert layer.scale_od >= MINIMUM_SCALE_OD
        assert layer.sum_squared_error >= 0.0
        assert layer.root_mean_squared_error == pytest.approx(
            math.sqrt(layer.sum_squared_error / n), rel=CLOSED_FORM
        )
        assert layer.observation_count == n
        assert layer.active_constraint in {"none", "baselineOd_lower_bound", "scaleOd_lower_limit"}
        _json_ok(layer.as_dict())
        assert profile_od_layer(fraction, observed) == layer
        scipy_layer = profile_od_layer_scipy(fraction, observed)
        assert scipy_layer.sum_squared_error == pytest.approx(layer.sum_squared_error, rel=NUMERICAL, abs=BOUNDARY_ABS)
        assert scipy_layer.baseline_od == pytest.approx(layer.baseline_od, rel=STATISTICAL, abs=OPTIMIZER)
        assert scipy_layer.scale_od == pytest.approx(layer.scale_od, rel=STATISTICAL, abs=OPTIMIZER)
        _json_ok(scipy_layer.as_dict())

    for fraction, observed in (
        ([0.0, 0.0, 0.0], [0.1, 0.2, 0.3]),
        ([1.0, 1.0, 1.0], [0.1, 0.2, 0.3]),
        ([0.1, 0.5, 0.9], [0.0, 0.0, 0.0]),
    ):
        layer = profile_od_layer(fraction, observed)
        scipy_layer = profile_od_layer_scipy(fraction, observed)
        assert layer.sum_squared_error == pytest.approx(scipy_layer.sum_squared_error, rel=NUMERICAL, abs=CROSS_PLATFORM_SERIALIZATION)
        assert layer.baseline_od >= 0.0 and layer.scale_od >= MINIMUM_SCALE_OD

    with pytest.raises(ValueError):
        profile_od_layer([], [])
    with pytest.raises(ValueError):
        profile_od_layer([0.1, 0.2], [0.1])
    with pytest.raises(ValueError):
        profile_od_layer([-0.1, 0.2], [0.1, 0.2])
    with pytest.raises(ValueError):
        profile_od_layer([0.1, 1.2], [0.1, 0.2])
    with pytest.raises(ValueError):
        profile_od_layer([0.1, float("nan")], [0.1, 0.2])
    with pytest.raises(ValueError):
        profile_od_layer([0.1, 0.2], [0.1, -0.2])


# --------------------------------------------------------------------------- #
# Logistic dynamics
# --------------------------------------------------------------------------- #


def test_r19_regoes_logistic_rate_and_population_properties():
    rng = np.random.default_rng(113)
    for _ in range(8):
        drug = DrugParameters(
            drug_id="fuzz",
            z_mic_mg_per_l=float(10.0 ** rng.uniform(-3.0, 1.0)),
            hill_kappa=float(rng.uniform(0.5, 8.0)),
            psi_min_log10_per_h=float(rng.uniform(-8.0, -0.05)),
        )
        psi_max = float(rng.uniform(0.05, 0.8))
        concentrations = np.array([0.0, 1e-4, 1e-3, 0.01, 0.1, 1.0, 10.0, 100.0])
        rates = np.array([net_growth_rate_log_space(float(c), drug, psi_max) for c in concentrations])
        assert np.isfinite(rates).all()
        assert np.all(rates <= psi_max + 1e-12)
        assert np.all(rates >= drug.psi_min_log10_per_h - 1e-12)
        assert np.all(np.diff(rates) <= 1e-12)
        assert rates[0] == pytest.approx(psi_max, rel=CLOSED_FORM)
        at_mic = net_growth_rate_log_space(drug.z_mic_mg_per_l, drug, psi_max)
        assert at_mic == pytest.approx(0.0, abs=CLOSED_FORM)
        for c, rate in zip(concentrations, rates):
            if c == 0.0:
                continue
            textbook = net_growth_rate(float(c), drug, psi_max)
            assert textbook == pytest.approx(float(rate), rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        with pytest.raises(ValueError):
            net_growth_rate_log_space(-1.0, drug, psi_max)
        with pytest.raises(ValueError):
            net_growth_rate(-1.0, drug, psi_max)

    for _ in range(8):
        x = float(rng.uniform(0.0, 9.0))
        rate = float(rng.uniform(-2.0, 0.8))
        duration = float(rng.uniform(0.0, 10.0))
        a = advance_population(x, rate, duration, 9.0)
        b = advance_population_log_odds(x, rate, duration, 9.0)
        assert math.isfinite(a) and math.isfinite(b)
        assert a == pytest.approx(b, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION)
        if rate <= 0.0:
            assert a == pytest.approx(x + rate * duration, rel=CLOSED_FORM, abs=CLOSED_FORM)
        else:
            assert x - 1e-12 <= a <= 9.0 + 1e-12
        assert advance_population(x, rate, 0.0, 9.0) == x
        assert advance_population(x, 0.0, duration, 9.0) == x
        derivative = ode_derivative(x, rate, 9.0)
        assert math.isfinite(derivative)
        if rate <= 0.0:
            assert derivative == rate
        else:
            assert derivative == pytest.approx(rate * (1.0 - 10.0 ** (x - 9.0)), rel=CLOSED_FORM)
            h = 1e-6
            numeric = (advance_population(x, rate, h, 9.0) - x) / h
            assert numeric == pytest.approx(derivative, rel=STATISTICAL, abs=OPTIMIZER)
    with pytest.raises(ValueError):
        advance_population(5.0, 0.4, -1.0, 9.0)
    with pytest.raises(ValueError):
        advance_population(10.0, 0.4, 1.0, 9.0)


def test_r19_regoes_logistic_piecewise_and_no_drug():
    segments = [Segment(0.0, 2.0, 0.0), Segment(2.0, 4.0, 1.0)]
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    rows = simulate_piecewise(segments, times, 5.0, PARAMETERS, DRUG)
    assert [row["timeHours"] for row in rows] == times
    assert rows[0]["log10PopulationDensity"] == pytest.approx(5.0, rel=CLOSED_FORM)
    assert rows[2]["concentrationMgPerL"] == 1.0
    assert rows[1]["concentrationMgPerL"] == 0.0
    assert all(math.isfinite(row["log10PopulationDensity"]) for row in rows)
    assert all(math.isfinite(row["netGrowthLog10PerHour"]) for row in rows)
    expected_at_two = advance_population(
        5.0, PARAMETERS.psi_max_log10_per_h, 2.0, PARAMETERS.carrying_capacity_log10
    )
    assert rows[2]["log10PopulationDensity"] == pytest.approx(expected_at_two, rel=CROSS_PLATFORM_SERIALIZATION)
    _json_ok(rows)
    assert simulate_piecewise(segments, times, 5.0, PARAMETERS, DRUG) == rows

    no_drug = simulate_piecewise([Segment(0.0, 4.0, 0.0)], times, 5.0, PARAMETERS, None)
    states = [row["log10PopulationDensity"] for row in no_drug]
    assert all(states[i] <= states[i + 1] + 1e-12 for i in range(len(states) - 1))
    assert all(5.0 - 1e-12 <= state <= PARAMETERS.carrying_capacity_log10 + 1e-12 for state in states)

    with pytest.raises(ValueError):
        simulate_piecewise([], times, 5.0, PARAMETERS, DRUG)
    with pytest.raises(ValueError):
        simulate_piecewise([Segment(0.0, 2.0, 0.0), Segment(3.0, 4.0, 1.0)], times, 5.0, PARAMETERS, DRUG)
    with pytest.raises(ValueError):
        simulate_piecewise(segments, [-1.0], 5.0, PARAMETERS, DRUG)
    with pytest.raises(ValueError):
        Segment(2.0, 2.0, 0.0)
    with pytest.raises(ValueError):
        Segment(float("nan"), 2.0, 0.0)

    curve_times = np.linspace(0.0, 12.0, 13)
    values = no_drug_growth_curve(curve_times, 5.0, PARAMETERS)
    assert len(values) == len(curve_times)
    assert all(math.isfinite(v) for v in values)
    assert all(values[i] <= values[i + 1] + 1e-12 for i in range(len(values) - 1))
    assert values[0] == pytest.approx(5.0, rel=CLOSED_FORM)
    assert all(5.0 - 1e-12 <= v <= PARAMETERS.carrying_capacity_log10 + 1e-12 for v in values)
    for t, value in zip(curve_times, values):
        expected = advance_population(
            5.0, PARAMETERS.psi_max_log10_per_h, float(t), PARAMETERS.carrying_capacity_log10
        )
        assert value == pytest.approx(expected, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION)
    _json_ok(values)


# --------------------------------------------------------------------------- #
# Direct OD growth curves
# --------------------------------------------------------------------------- #


def test_r19_growth_curves_and_jacobian_properties():
    rng = np.random.default_rng(127)
    for model in MODEL_IDS:
        for _ in range(4):
            parameters = {
                "baselineOd": float(rng.uniform(0.0, 0.5)),
                "amplitudeOd": float(rng.uniform(0.1, 2.0)),
                "ratePerHour": float(rng.uniform(0.05, 2.0)),
                "timingHours": float(rng.uniform(0.0, 10.0)),
            }
            times = np.linspace(0.0, 24.0, 13)
            values = curve(model, times, parameters)
            assert values.shape == times.shape
            assert np.isfinite(values).all()
            assert np.all(values >= parameters["baselineOd"] - 1e-9)
            assert np.all(values <= parameters["baselineOd"] + parameters["amplitudeOd"] + 1e-9)
            assert np.all(np.diff(values) >= -1e-9)
            at_timing = float(curve(model, parameters["timingHours"], parameters))
            expected = (
                parameters["baselineOd"] + parameters["amplitudeOd"] / 2.0
                if model == "logistic"
                else parameters["baselineOd"] + parameters["amplitudeOd"] / math.e
            )
            assert at_timing == pytest.approx(expected, rel=CROSS_PLATFORM_SERIALIZATION)
            analytic = jacobian(model, times, parameters)
            assert analytic.shape == (times.size, len(PARAMETER_NAMES))
            assert np.isfinite(analytic).all()
            eps = 1e-6
            numeric = np.column_stack(
                [
                    (
                        curve(model, times, {**parameters, name: parameters[name] + eps})
                        - curve(model, times, {**parameters, name: parameters[name] - eps})
                    )
                    / (2.0 * eps)
                    for name in PARAMETER_NAMES
                ]
            )
            assert np.max(np.abs(analytic - numeric)) < 1e-5
            slope = maximum_od_slope(model, parameters)
            expected_slope = parameters["amplitudeOd"] * parameters["ratePerHour"] / (
                4.0 if model == "logistic" else math.e
            )
            assert slope == pytest.approx(expected_slope, rel=CLOSED_FORM)
            assert slope > 0

    parameters = {"baselineOd": 0.05, "amplitudeOd": 0.8, "ratePerHour": 0.5, "timingHours": 4.0}
    times = np.linspace(0.0, 12.0, 13)
    with pytest.raises(ValueError):
        curve("bogus", times, parameters)
    with pytest.raises(ValueError):
        curve("logistic", times, {**parameters, "amplitudeOd": 0.0})
    with pytest.raises(ValueError):
        curve("logistic", times, {**parameters, "ratePerHour": -1.0})
    with pytest.raises(ValueError):
        jacobian("bogus", times, parameters)

    perfect = curve("logistic", times, parameters)
    assert mean_trajectory_mse("logistic", [(times, perfect)], parameters) == pytest.approx(0.0, abs=1e-20)
    noisy = perfect + rng.normal(0.0, 0.01, times.size)
    mse = mean_trajectory_mse("logistic", [(times, noisy)], parameters)
    assert mse == pytest.approx(float(np.mean((noisy - perfect) ** 2)), rel=CLOSED_FORM)
    assert mean_trajectory_mse("logistic", [(times, noisy), (times, perfect)], parameters) == pytest.approx(
        mse / 2.0, rel=CLOSED_FORM
    )
    with pytest.raises(ValueError):
        mean_trajectory_mse("logistic", [], parameters)


def test_r19_fit_direct_od_properties():
    rng = np.random.default_rng(131)
    times = np.linspace(0.0, 12.0, 13)
    bounds = {
        "baselineOd": (0.0, 1.0),
        "amplitudeOd": (0.0, 2.0),
        "ratePerHour": (0.0, 2.0),
        "timingHours": (0.0, 10.0),
    }
    for model in MODEL_IDS:
        truth = {"baselineOd": 0.05, "amplitudeOd": 0.8, "ratePerHour": 0.5, "timingHours": 4.0}
        values = curve(model, times, truth)
        fit = fit_direct_od(model, [(times, values)], bounds)
        assert fit["model"] == model
        assert fit["converged"] is True
        assert fit["evaluations"] > 0
        assert math.isfinite(fit["objective"]) and fit["objective"] >= 0
        assert fit["objective"] <= 1e-6
        assert math.isfinite(fit["sumSquaredError"]) and fit["sumSquaredError"] >= 0
        assert math.isfinite(fit["optimality"])
        for name in PARAMETER_NAMES:
            assert bounds[name][0] <= fit["parameters"][name] <= bounds[name][1]
        _json_ok(fit)
        again = fit_direct_od(model, [(times, values)], bounds)
        assert _json_ok(again) == _json_ok(fit)

        noisy = values + rng.normal(0.0, 0.01, times.size)
        noisy_fit = fit_direct_od(model, [(times, noisy)], bounds)
        assert noisy_fit["objective"] >= 0
        assert noisy_fit["objective"] <= mean_trajectory_mse(model, [(times, noisy)], truth) + 1e-9
        _json_ok(noisy_fit)

        times2 = np.linspace(0.0, 12.0, 9)
        values2 = curve(model, times2, truth)
        multi = fit_direct_od(model, [(times, values), (times2, values2)], bounds)
        assert multi["objective"] <= 1e-6
        assert multi["converged"] is True
        _json_ok(multi)


# --------------------------------------------------------------------------- #
# Curve meta-analysis
# --------------------------------------------------------------------------- #


def test_r19_curve_meta_random_effects_properties():
    rng = np.random.default_rng(137)
    for _ in range(8):
        k = int(rng.integers(2, 9))
        values = rng.normal(0.4, 0.1, k)
        variances = 10.0 ** rng.uniform(-4.0, -1.0, k)
        result = random_effects(values.tolist(), variances.tolist())
        assert result["count"] == k
        assert result["degreesOfFreedom"] == k - 1
        assert math.isfinite(result["estimate"])
        assert result["standardError"] > 0
        assert result["fixedEffectEstimate"] == pytest.approx(
            float(np.sum(values / variances) / np.sum(1.0 / variances)), rel=TIGHT
        )
        assert result["betweenCurveVariance"] >= 0
        assert result["betweenCurveStandardDeviation"] == pytest.approx(
            math.sqrt(result["betweenCurveVariance"]), rel=CLOSED_FORM
        )
        assert 0.0 <= result["iSquared"] <= 1.0
        assert result["q"] >= 0
        assert min(values) - 1e-9 <= result["estimate"] <= max(values) + 1e-9
        assert result["dl"]["estimate"] == pytest.approx(result["estimate"], rel=CLOSED_FORM)
        assert result["remlHksj"]["estimate"] >= min(values) - 1e-9
        assert result["remlHksj"]["estimate"] <= max(values) + 1e-9
        assert result["remlHksj"]["standardError"] > 0
        assert result["remlHksj"]["betweenCurveVariance"] >= 0
        assert result["remlHksj"]["dispersion"] >= 0
        assert isinstance(result["remlHksj"]["variancesCalibrated"], bool)
        _json_ok(result)
        assert random_effects(values.tolist(), variances.tolist()) == result

        scale, offset = 3.0, 2.0
        affine = random_effects(
            (scale * values + offset).tolist(), (scale * scale * variances).tolist()
        )
        assert affine["estimate"] == pytest.approx(scale * result["estimate"] + offset, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION)
        assert affine["betweenCurveVariance"] == pytest.approx(
            scale * scale * result["betweenCurveVariance"], rel=OPTIMIZER_STRICT, abs=TIGHT
        )
        order = rng.permutation(k)
        permuted = random_effects(values[order].tolist(), variances[order].tolist())
        assert permuted["estimate"] == pytest.approx(result["estimate"], rel=TIGHT, abs=CLOSED_FORM)
        assert permuted["betweenCurveVariance"] == pytest.approx(
            result["betweenCurveVariance"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM
        )

    single = random_effects([0.3], [0.01])
    assert single["count"] == 1 and single["method"] == "insufficient_curves"
    assert single["estimate"] == 0.3 and single["standardError"] == pytest.approx(0.1)
    empty = random_effects([], [])
    assert empty["count"] == 0 and empty["estimate"] is None and empty["standardError"] is None
    filtered = random_effects([0.3, float("nan"), 0.5, 0.4], [0.01, 0.02, -0.01, 0.03])
    assert filtered["count"] == 2
    _json_ok(filtered)

    for _ in range(6):
        k = int(rng.integers(2, 8))
        y = rng.normal(0.0, 1.0, k)
        v = 10.0 ** rng.uniform(-3.0, 0.0, k)
        dl = _dl_tau_squared(y, v)
        reml = _reml_tau_squared(y, v)
        assert dl >= 0 and reml >= 0
        weights_fixed = 1.0 / v
        fixed = float(np.sum(weights_fixed * y) / np.sum(weights_fixed))
        q = float(np.sum(weights_fixed * (y - fixed) ** 2))
        denominator = float(np.sum(weights_fixed) - np.sum(weights_fixed**2) / np.sum(weights_fixed))
        expected_dl = max(0.0, (q - (k - 1)) / denominator) if denominator > 0 else 0.0
        assert dl == pytest.approx(expected_dl, rel=TIGHT, abs=CLOSED_FORM)
        ceiling = max(float(np.var(y, ddof=1)), dl)
        assert reml <= ceiling + 1e-9
        assert _reml_tau_squared(y, v) == reml


def test_r19_curve_meta_pool_curves_properties():
    rng = np.random.default_rng(139)
    times = np.linspace(0.0, 12.0, 13)
    carrying = PARAMETERS.carrying_capacity_log10
    fractions = latent_fractions_at(times, 0.4, 5.0, carrying)
    grouped = {}
    for unit in ("u1", "u2"):
        observed = 0.05 + 0.8 * fractions + rng.normal(0.0, 0.005, times.size)
        grouped[unit] = [
            {"timeHours": float(t), "value": float(v), "independentUnitId": unit}
            for t, v in zip(times, observed)
        ]
    pooled = pool_curves(grouped, PARAMETERS)
    assert pooled["curveCount"] == 2
    assert len(pooled["curves"]) == 2
    assert set(pooled["parameters"]) == set(LATENT_PARAMETER_NAMES)
    assert math.isfinite(pooled["perCurveMacroRmse"])
    assert len(pooled["perCurveRmse"]) == 2
    assert isinstance(pooled["heterogeneous"], bool)
    for entry in pooled["curves"]:
        assert entry["observationCount"] == times.size
        assert set(entry["parameters"]) == set(LATENT_PARAMETER_NAMES)
        assert math.isfinite(entry["macroRmse"]) and math.isfinite(entry["pooledRmse"])
    for name in LATENT_PARAMETER_NAMES:
        summary = pooled["parameters"][name]
        assert summary["count"] == 2
        assert summary["estimate"] is None or math.isfinite(summary["estimate"])
    _json_ok(pooled)
    assert _json_ok(pool_curves(grouped, PARAMETERS)) == _json_ok(pooled)

    empty = pool_curves({}, PARAMETERS)
    assert empty["curveCount"] == 0
    assert empty["curves"] == []
    assert empty["perCurveMacroRmse"] is None
    assert empty["perCurveRmse"] == []
    assert empty["heterogeneous"] is False
    for name in LATENT_PARAMETER_NAMES:
        assert empty["parameters"][name]["count"] == 0
    _json_ok(empty)
    assert per_curve_estimates({}, PARAMETERS) == []


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #


def test_r19_registry_properties():
    first = load_growth_model_parameters()
    second = load_growth_model_parameters()
    assert first == second
    assert first.psi_max_log10_per_h == pytest.approx(
        math.log10(2.0) / (first.doubling_time_minutes / 60.0), rel=CLOSED_FORM
    )
    assert first.carrying_capacity_log10 == pytest.approx(
        math.log10(first.carrying_capacity_cfu_per_ml), rel=CLOSED_FORM
    )
    assert first.drugs
    for drug_id in first.drugs:
        drug = first.drug(drug_id)
        assert isinstance(drug, DrugParameters)
        assert drug.drug_id == drug_id
        assert drug.z_mic_mg_per_l > 0
        assert drug.hill_kappa > 0
        assert drug.psi_min_log10_per_h < 0
        payload = drug.as_dict()
        assert payload["drugId"] == drug_id
        _json_ok(payload)
        assert first.drug(drug_id) == drug
    with pytest.raises(KeyError):
        first.drug("not-a-drug")
    with pytest.raises(KeyError):
        load_growth_model_parameters(parameter_set_id="not-a-set")
    with pytest.raises(KeyError):
        load_growth_model_parameters(model_id="not-a-model")
    from pathlib import Path

    with pytest.raises(FileNotFoundError):
        load_growth_model_parameters(registry_dir=Path("/nonexistent/ecolab-registry"))


# --------------------------------------------------------------------------- #
# Seeded property/fuzz extensions (R19)
# --------------------------------------------------------------------------- #


def test_r19_profile_thresholds_seeded_fuzz():
    rng = np.random.default_rng(211)
    for _ in range(20):
        n = int(rng.integers(5, 80))
        p = int(rng.integers(1, min(4, n - 1) + 1))
        confidence = float(rng.uniform(0.5, 0.999))
        value = finite_sample_threshold(n, p, confidence)
        assert value is not None and math.isfinite(value) and value > 0
        expected = 0.5 * n * math.log1p(
            f_dist.ppf(confidence, 1, n - p) / (n - p)
        )
        assert value == pytest.approx(expected, rel=CLOSED_FORM)
        if n + 1 > p:
            assert finite_sample_threshold(n + 1, p, confidence) <= value + 1e-12
        assert finite_sample_threshold(n, p, min(0.999, confidence + 0.01)) >= value - 1e-12

    for _ in range(12):
        count = int(rng.integers(20, 60))
        values = rng.uniform(0.01, 5.0, count).tolist()
        confidence = float(rng.uniform(0.5, 0.999))
        calibrated = calibrated_threshold(values, confidence)
        bartlett = bartlett_threshold(values, confidence)
        assert calibrated == pytest.approx(
            0.5 * float(np.quantile(values, confidence)), rel=CLOSED_FORM
        )
        assert bartlett == pytest.approx(
            0.5 * float(np.mean(values)) * float(chi2_dist.ppf(confidence, 1)),
            rel=CLOSED_FORM,
        )
        assert calibrated > 0 and bartlett > 0
        assert calibrated_threshold(values, min(0.999, confidence + 0.01)) >= calibrated - 1e-12
        assert bartlett_threshold(values, min(0.999, confidence + 0.01)) >= bartlett - 1e-12

    for _ in range(20):
        sse = float(10.0 ** rng.uniform(-6.0, 6.0))
        n = int(rng.integers(1, 100))
        nll = gaussian_profile_nll(sse, n)
        assert nll == pytest.approx(0.5 * n * math.log(sse / n), rel=CLOSED_FORM)
        assert gaussian_profile_nll(sse * 2.0, n) > nll
    for bad_sse in (0.0, -1.0, float("nan"), float("inf"), float("-inf")):
        assert gaussian_profile_nll(bad_sse, 10) is None
    for bad_n in (0, -1, -100):
        assert gaussian_profile_nll(1.0, bad_n) is None
    assert calibrated_threshold([1.0] * 19) is None
    assert bartlett_threshold([1.0] * 19) is None
    assert calibrated_threshold([float("nan")] * 25) is None
    assert bartlett_threshold([float("inf")] * 25) is None


def test_r19_latent_fractions_seeded_fuzz():
    rng = np.random.default_rng(223)
    for _ in range(20):
        psi = float(rng.uniform(0.01, 1.5))
        initial = float(rng.uniform(-2.0, 12.0))
        carrying = float(rng.uniform(5.0, 12.0))
        times = np.concatenate(
            ([0.0], np.sort(rng.uniform(0.0, 150.0, 8)))
        )
        values = latent_fractions_at(times, psi, initial, carrying)
        assert values.shape == times.shape
        assert np.isfinite(values).all()
        assert np.all(values >= 0.0) and np.all(values <= 1.0 + 1e-12)
        assert np.all(np.diff(values) >= -1e-12)
        assert values[0] == pytest.approx(
            min(1.0, 10.0 ** (initial - carrying)), rel=CLOSED_FORM
        )
        _json_ok(values.tolist())
        if initial <= carrying:
            for t, fraction in zip(times, values):
                advanced = advance_population(initial, psi, float(t), carrying)
                assert 10.0 ** (advanced - carrying) == pytest.approx(
                    float(fraction), rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM
                )
            negative = latent_fractions_at([-5.0, 0.0], psi, initial, carrying)
            assert 0.0 <= negative[0] <= negative[1] + 1e-12
        else:
            assert np.allclose(values, 1.0)
        constant = latent_fractions_at(times, 0.0, initial, carrying)
        assert np.allclose(
            constant, min(1.0, 10.0 ** (initial - carrying)), rtol=CLOSED_FORM
        )
        saturated = latent_fractions_at([0.0, 200.0], 1.5, 8.0, 9.0)
        assert saturated[1] == pytest.approx(1.0, rel=CLOSED_FORM)
    above = latent_fractions_at([0.0, 1.0, 100.0], 0.4, 10.0, 9.0)
    assert np.allclose(above, 1.0)
    assert latent_fractions_at([], 0.4, 5.0, 9.0).size == 0


def test_r19_profile_grid_seeded_fuzz():
    rng = np.random.default_rng(227)
    for _ in range(30):
        lower = float(rng.uniform(-10.0, 10.0))
        upper = lower + float(rng.uniform(1e-3, 10.0))
        estimate = float(rng.uniform(lower - 2.0, upper + 2.0))
        count = int(rng.integers(3, 13))
        grid = profile_grid(lower, upper, estimate, count)
        assert len(grid) == count
        assert grid[0] == pytest.approx(lower, rel=CLOSED_FORM, abs=CLOSED_FORM)
        assert grid[-1] == pytest.approx(upper, rel=CLOSED_FORM, abs=CLOSED_FORM)
        assert all(grid[i] < grid[i + 1] for i in range(count - 1))
        assert all(lower - 1e-12 <= value <= upper + 1e-12 for value in grid)
        clamped = min(upper, max(lower, estimate))
        assert any(abs(value - clamped) < 1e-12 for value in grid)
        _json_ok(grid)
    for estimate in (0.0, 0.5, 1.0, -5.0, 5.0):
        grid = profile_grid(0.0, 1.0, estimate, 5)
        assert len(grid) == 5 and grid[0] == 0.0 and grid[-1] == 1.0
        assert all(grid[i] < grid[i + 1] for i in range(4))
    with pytest.raises(ValueError):
        profile_grid(0.0, 1.0, 0.5, 0)
    with pytest.raises(ValueError):
        profile_grid(0.0, 1.0, 0.5, 2)


def test_r19_profile_parameter_seeded_fuzz():
    rng = np.random.default_rng(229)
    bounds = {PSI_MAX: (0.05, 0.8), LOG10_N0: (3.0, 8.5)}
    for target in LATENT_PARAMETER_NAMES:
        center = {
            PSI_MAX: float(rng.uniform(0.25, 0.6)),
            LOG10_N0: float(rng.uniform(4.5, 7.0)),
        }
        weight = {
            PSI_MAX: float(rng.uniform(50.0, 200.0)),
            LOG10_N0: float(rng.uniform(10.0, 50.0)),
        }
        offset = float(rng.uniform(0.1, 0.5))
        observation_count = int(rng.integers(10, 51))
        point_count = 3
        threshold = float(rng.uniform(0.5, 2.5))

        def objective(vector, center=center, weight=weight, offset=offset):
            return (
                offset
                + weight[PSI_MAX] * (vector[0] - center[PSI_MAX]) ** 2
                + weight[LOG10_N0] * (vector[1] - center[LOG10_N0]) ** 2
            )

        mle = dict(center)
        result = profile_parameter(
            objective,
            mle,
            target,
            bounds,
            observation_count,
            point_count=point_count,
            threshold=threshold,
        )
        assert result["status"] == "ASSESSED"
        assert result["identifiability"]["status"] == "identified"
        assert result["openLower"] is False and result["openUpper"] is False
        interval = result["profileCompatibleRange95"]
        lower, upper = bounds[target]
        assert lower <= interval["lower"] <= center[target] <= interval["upper"] <= upper
        assert len(result["points"]) == point_count
        assert all(
            point["deltaNegativeLogLikelihood"] is None
            or point["deltaNegativeLogLikelihood"] >= 0
            for point in result["points"]
        )
        _json_ok(result)
        if target == PSI_MAX:
            again = profile_parameter(
                objective,
                mle,
                target,
                bounds,
                observation_count,
                point_count=point_count,
                threshold=threshold,
            )
            assert _json_ok(again) == _json_ok(result)
            explicit = profile_parameter(
                objective,
                mle,
                target,
                bounds,
                observation_count,
                point_count=point_count,
                threshold=threshold,
                mle_objective=objective(
                    np.array([mle[PSI_MAX], mle[LOG10_N0]], dtype=float)
                ),
            )
            assert _json_ok(explicit) == _json_ok(result)
            unrefined = profile_parameter(
                objective,
                mle,
                target,
                bounds,
                observation_count,
                point_count=point_count,
                threshold=threshold,
                refine=False,
            )
            assert unrefined["profileCompatibleRange95"] == unrefined["gridOnlyRange95"]
            narrow = profile_parameter(
                objective,
                mle,
                target,
                bounds,
                observation_count,
                point_count=point_count,
                threshold=threshold / 2.0,
            )
            wide = profile_parameter(
                objective,
                mle,
                target,
                bounds,
                observation_count,
                point_count=point_count,
                threshold=threshold * 2.0,
            )
            assert narrow["status"] == "ASSESSED" and wide["status"] == "ASSESSED"
            assert narrow["profileCompatibleRange95"]["lower"] >= interval["lower"] - 1e-9
            assert narrow["profileCompatibleRange95"]["upper"] <= interval["upper"] + 1e-9
            assert wide["profileCompatibleRange95"]["lower"] <= interval["lower"] + 1e-9
            assert wide["profileCompatibleRange95"]["upper"] >= interval["upper"] - 1e-9

    center = {PSI_MAX: 0.4, LOG10_N0: 5.0}

    def objective(vector):
        return 1.0 + 100.0 * (vector[0] - 0.4) ** 2 + 10.0 * (vector[1] - 5.0) ** 2

    def truncated(vector):
        if abs(vector[0] - 0.4) > 0.15:
            return float("inf")
        return objective(vector)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        failed = profile_parameter(truncated, center, PSI_MAX, bounds, 20, point_count=3)
    assert failed["status"] == "NOT_ASSESSED"
    assert failed["convergedPointCount"] < failed["profilePointCount"]
    assert failed["profileCompatibleRange95"] == {"lower": None, "upper": None}
    zero = profile_parameter(lambda vector: 0.0, center, PSI_MAX, bounds, 20, point_count=3)
    assert zero["status"] == "NOT_ASSESSED"
    assert zero["profileMinimumNegativeLogLikelihood"] is None
    with pytest.raises(KeyError):
        profile_parameter(objective, {PSI_MAX: 0.4}, PSI_MAX, bounds, 20)
    with pytest.raises(KeyError):
        profile_parameter(objective, center, PSI_MAX, {PSI_MAX: (0.05, 0.8)}, 20)
    with pytest.raises(ValueError):
        profile_parameter(objective, center, "unknown", bounds, 20)
    with pytest.raises(ValueError):
        profile_parameter(objective, center, PSI_MAX, bounds, 20, point_count=2)


def test_r19_fit_latent_growth_seeded_fuzz():
    rng = np.random.default_rng(233)
    carrying = PARAMETERS.carrying_capacity_log10
    psi = float(rng.uniform(0.15, 0.7))
    initial = float(rng.uniform(3.5, 7.5))
    baseline = float(rng.uniform(0.0, 0.2))
    scale = float(rng.uniform(0.2, 1.5))
    sigma = float(rng.uniform(0.0, 0.01))
    count = int(rng.integers(8, 17))
    times = np.sort(rng.uniform(0.0, 12.0, count))
    times[0] = 0.0
    fractions = latent_fractions_at(times, psi, initial, carrying)
    observed = baseline + scale * fractions + rng.normal(0.0, sigma, count)
    observed = np.maximum(0.0, observed)
    units = ["u1" if index < count // 2 else "u2" for index in range(count)]
    fit = fit_latent_growth(times, observed, units, PARAMETERS)
    assert fit["status"] == "FIT_COMPLETED"
    assert fit["converged"] is True
    assert fit["evaluations"] > 0
    assert math.isfinite(fit["sumSquaredError"]) and fit["sumSquaredError"] >= 0
    if fit["sumSquaredError"] > 0:
        assert fit["negativeLogLikelihood"] == pytest.approx(
            gaussian_profile_nll(fit["sumSquaredError"], count), rel=CLOSED_FORM
        )
    else:
        assert fit["negativeLogLikelihood"] is None
    for name in LATENT_PARAMETER_NAMES:
        lo, hi = DEFAULT_LATENT_BOUNDS[name]
        assert lo <= fit["parameters"][name] <= hi
    truth_sse = profile_od_layer(
        latent_fractions_at(times, psi, initial, carrying), observed
    ).sum_squared_error
    assert fit["sumSquaredError"] <= truth_sse + 1e-6
    fitted_fractions = latent_fractions_at(
        times,
        fit["parameters"][PSI_MAX],
        fit["parameters"][LOG10_N0],
        carrying,
    )
    nuisance = fit["nuisance"]
    predictions = nuisance["baselineOd"] + nuisance["scaleOd"] * fitted_fractions
    residual = observed - predictions
    assert fit["metrics"]["observationCount"] == count
    assert fit["metrics"]["independentUnitCount"] == 2
    assert fit["metrics"]["pooledRmse"] == pytest.approx(
        float(np.sqrt(np.mean(residual**2))), rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM
    )
    assert fit["metrics"]["macroRmse"] == pytest.approx(
        float(np.mean([row["rmse"] for row in fit["perUnit"]])), rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM
    )
    assert len(fit["perUnit"]) == 2
    assert len(fit["runs"]) == 4
    for run in fit["runs"]:
        assert math.isfinite(run["objective"])
        assert run["evaluations"] > 0
        assert isinstance(run["converged"], bool)
        assert isinstance(run["message"], str)
    _json_ok(fit)

    times = np.linspace(0.0, 12.0, 13)
    observed = 0.05 + 0.8 * latent_fractions_at(times, 0.4, 5.0, carrying)
    custom_bounds = {PSI_MAX: (0.1, 0.7), LOG10_N0: (4.0, 8.0)}
    bounded = fit_latent_growth(
        times, observed, ["u"] * times.size, PARAMETERS, bounds=custom_bounds
    )
    assert bounded["status"] == "FIT_COMPLETED"
    for name in LATENT_PARAMETER_NAMES:
        lo, hi = custom_bounds[name]
        assert lo <= bounded["parameters"][name] <= hi
    custom_starts = [
        {PSI_MAX: 0.3, LOG10_N0: 5.0},
        {PSI_MAX: 0.5, LOG10_N0: 6.0},
    ]
    started = fit_latent_growth(
        times, observed, ["u"] * times.size, PARAMETERS, starts=custom_starts
    )
    assert started["status"] == "FIT_COMPLETED"
    assert len(started["runs"]) == 2
    _json_ok(started)
    single = fit_latent_growth([0.0], [0.5], ["u"], PARAMETERS)
    assert single["status"] == "FIT_COMPLETED"
    assert math.isfinite(single["sumSquaredError"])
    _json_ok(single)
    with pytest.raises(ValueError):
        fit_latent_growth(
            times,
            observed,
            ["u"] * times.size,
            PARAMETERS,
            bounds={PSI_MAX: (0.8, 0.05), LOG10_N0: (3.0, 8.5)},
        )
    with pytest.raises(KeyError):
        fit_latent_growth(
            times, observed, ["u"] * times.size, PARAMETERS, starts=[{PSI_MAX: 0.4}]
        )


def test_r19_profile_latent_model_seeded_fuzz():
    rng = np.random.default_rng(239)
    carrying = PARAMETERS.carrying_capacity_log10
    times = np.linspace(0.0, 12.0, 11)
    psi = float(rng.uniform(0.2, 0.6))
    initial = float(rng.uniform(4.0, 7.0))
    baseline = float(rng.uniform(0.0, 0.15))
    scale = float(rng.uniform(0.3, 1.2))
    observed = baseline + scale * latent_fractions_at(times, psi, initial, carrying)
    observed = observed + rng.normal(0.0, 0.003, times.size)
    observed = np.maximum(0.0, observed)
    fit = fit_latent_growth(times, observed, ["u"] * times.size, PARAMETERS)
    unrefined = profile_latent_model(
        times, observed, PARAMETERS, fit, point_count=3, refine=False
    )
    assert unrefined["status"] in {"ASSESSED", "NOT_ASSESSED"}
    assert unrefined["rootRefinementEnabled"] is False
    assert unrefined["pointCount"] == 3
    assert set(unrefined["parameters"]) == set(LATENT_PARAMETER_NAMES)
    for name in LATENT_PARAMETER_NAMES:
        entry = unrefined["parameters"][name]
        assert entry["parameter"] == name
        assert entry["status"] in {"ASSESSED", "NOT_ASSESSED"}
        assert entry["rootRefinement"]["enabled"] is False
        assert len(entry["points"]) == 3
        assert entry["profileCompatibleRange95"] == entry["gridOnlyRange95"]
        assert all(
            point["deltaNegativeLogLikelihood"] is None
            or point["deltaNegativeLogLikelihood"] >= 0
            for point in entry["points"]
        )
    _json_ok(unrefined)

    custom_bounds = {PSI_MAX: (0.1, 0.7), LOG10_N0: (4.0, 8.0)}
    observed = 0.05 + 0.8 * latent_fractions_at(times, 0.4, 5.0, carrying)
    fit = fit_latent_growth(
        times, observed, ["u"] * times.size, PARAMETERS, bounds=custom_bounds
    )
    bounded = profile_latent_model(
        times, observed, PARAMETERS, fit, bounds=custom_bounds, point_count=3, refine=False
    )
    for name in LATENT_PARAMETER_NAMES:
        lo, hi = custom_bounds[name]
        assert all(lo - 1e-12 <= point["value"] <= hi + 1e-12 for point in bounded["parameters"][name]["points"])
    _json_ok(bounded)
    with pytest.raises(ValueError):
        profile_latent_model(times, observed, PARAMETERS, fit, point_count=2)
    with pytest.raises(KeyError):
        profile_latent_model(times, observed, PARAMETERS, {"parameters": fit["parameters"]})
    with pytest.raises(KeyError):
        profile_latent_model(
            times, observed, PARAMETERS, fit, bounds={PSI_MAX: (0.1, 0.7)}, point_count=3
        )


def test_r19_observation_layer_seeded_fuzz():
    rng = np.random.default_rng(241)
    for _ in range(10):
        count = int(rng.integers(3, 13))
        fractions = np.sort(rng.uniform(0.0, 1.0, count))
        baseline = float(rng.uniform(0.05, 0.5))
        scale = float(rng.uniform(0.1, 2.0))
        observed = apply_od_layer(fractions, baseline, scale)
        layer = profile_od_layer(fractions, observed)
        assert layer.baseline_od == pytest.approx(baseline, rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert layer.scale_od == pytest.approx(scale, rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert layer.sum_squared_error <= 1e-24
        assert layer.active_constraint == "none"
        _json_ok(layer.as_dict())

    for _ in range(10):
        count = int(rng.integers(3, 13))
        fractions = rng.uniform(0.0, 1.0, count)
        baseline = float(rng.uniform(0.0, 0.3))
        scale = float(rng.uniform(0.1, 1.5))
        observed = np.maximum(
            0.0, baseline + scale * fractions + rng.normal(0.0, 0.02, count)
        )
        layer = profile_od_layer(fractions, observed)
        for _ in range(20):
            candidate_baseline = float(rng.uniform(0.0, 1.0))
            candidate_scale = float(rng.uniform(MINIMUM_SCALE_OD, 2.0))
            residual = observed - (candidate_baseline + candidate_scale * fractions)
            assert layer.sum_squared_error <= float(residual @ residual) + 1e-12
        if layer.active_constraint == "baselineOd_lower_bound":
            assert layer.baseline_od == 0.0
        elif layer.active_constraint == "scaleOd_lower_limit":
            assert layer.scale_od == pytest.approx(MINIMUM_SCALE_OD, rel=CLOSED_FORM)
        else:
            assert layer.baseline_od >= 0.0 and layer.scale_od >= MINIMUM_SCALE_OD
        _json_ok(layer.as_dict())

    for _ in range(8):
        count = int(rng.integers(3, 10))
        fractions = np.sort(rng.uniform(0.0, 1.0, count))
        observed = np.maximum(
            0.0, 0.1 + 0.5 * fractions + rng.normal(0.0, 0.01, count)
        )
        minimum_scale = float(rng.uniform(1e-6, 0.05))
        constrained = profile_od_layer(fractions, observed, minimum_scale_od=minimum_scale)
        unconstrained = profile_od_layer(fractions, observed)
        assert constrained.scale_od >= minimum_scale - 1e-15
        assert constrained.sum_squared_error >= unconstrained.sum_squared_error - 1e-12
        if constrained.active_constraint == "scaleOd_lower_limit":
            assert constrained.scale_od == pytest.approx(minimum_scale, rel=CLOSED_FORM)
        _json_ok(constrained.as_dict())

    for fractions, observed in (
        ([0.5], [0.3]),
        ([0.2, 0.8], [0.1, 0.4]),
        ([0.4, 0.4, 0.4], [0.1, 0.2, 0.3]),
        ([0.0, 0.5, 1.0], [0.2, 0.2, 0.2]),
        ([0.0, 0.5, 1.0], [0.0, 0.0, 0.0]),
    ):
        layer = profile_od_layer(fractions, observed)
        scipy_layer = profile_od_layer_scipy(fractions, observed)
        assert layer.sum_squared_error == pytest.approx(
            scipy_layer.sum_squared_error, rel=NUMERICAL, abs=BOUNDARY_ABS
        )
        if len(set(fractions)) > 1:
            assert layer.baseline_od == pytest.approx(
                scipy_layer.baseline_od, rel=STATISTICAL, abs=OPTIMIZER
            )
            assert layer.scale_od == pytest.approx(
                scipy_layer.scale_od, rel=STATISTICAL, abs=OPTIMIZER
            )
        _json_ok(scipy_layer.as_dict())

    for _ in range(10):
        carrying = float(rng.uniform(5.0, 12.0))
        fraction = float(rng.uniform(1e-12, 1.0))
        x = carrying + math.log10(fraction)
        assert latent_fraction(x, carrying) == pytest.approx(fraction, rel=CLOSED_FORM)
    assert latent_fraction(9.0, 9.0) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        latent_fraction(9.0 + math.log10(1.0 + 1e-8), 9.0)
    with pytest.raises(ValueError):
        apply_od_layer([0.5], 0.1, -1.0)
    with pytest.raises(ValueError):
        apply_od_layer([0.5], -0.1, 1.0)


def test_r19_regoes_logistic_seeded_fuzz():
    rng = np.random.default_rng(251)
    for _ in range(10):
        drug = DrugParameters(
            drug_id="fuzz",
            z_mic_mg_per_l=float(10.0 ** rng.uniform(-4.0, 2.0)),
            hill_kappa=float(rng.uniform(0.2, 10.0)),
            psi_min_log10_per_h=float(rng.uniform(-10.0, -0.01)),
        )
        psi_max = float(rng.uniform(0.05, 1.0))
        concentrations = [0.0, 1e-300, 1e-12, 1e-6, 1e-3, 1.0, 1e3, 1e6, 1e12, 1e300]
        rates = np.array(
            [net_growth_rate_log_space(c, drug, psi_max) for c in concentrations]
        )
        assert np.isfinite(rates).all()
        assert np.all(rates <= psi_max + 1e-12)
        assert np.all(rates >= drug.psi_min_log10_per_h - 1e-12)
        assert np.all(np.diff(rates) <= 1e-12)
        assert rates[0] == pytest.approx(psi_max, rel=CLOSED_FORM)
        assert net_growth_rate_log_space(drug.z_mic_mg_per_l, drug, psi_max) == pytest.approx(
            0.0, abs=CLOSED_FORM
        )
        assert rates[-1] == pytest.approx(drug.psi_min_log10_per_h, rel=CLOSED_FORM)
        for c in (0.0, 1e-6, 1e-3, 1.0, 1e3, 1e6):
            textbook = net_growth_rate(c, drug, psi_max)
            assert textbook == pytest.approx(
                net_growth_rate_log_space(c, drug, psi_max), rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM
            )
        _json_ok(rates.tolist())

    for _ in range(12):
        x = float(rng.uniform(-300.0, 9.0))
        rate = float(rng.uniform(-2.0, 1.0))
        t1 = float(rng.uniform(0.0, 10.0))
        t2 = float(rng.uniform(0.0, 10.0))
        carrying = 9.0
        a = advance_population(x, rate, t1, carrying)
        b = advance_population(a, rate, t2, carrying)
        c = advance_population(x, rate, t1 + t2, carrying)
        assert math.isfinite(a) and math.isfinite(b) and math.isfinite(c)
        assert b == pytest.approx(c, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION)
        assert advance_population_log_odds(x, rate, t1, carrying) == pytest.approx(
            a, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION
        )
        assert advance_population(x, rate, 0.0, carrying) == x
        assert advance_population(x, 0.0, t1, carrying) == x
        low_t, high_t = min(t1, t2), max(t1, t2)
        low_state = advance_population(x, rate, low_t, carrying)
        high_state = advance_population(x, rate, high_t, carrying)
        if rate <= 0.0:
            assert a == pytest.approx(x + rate * t1, rel=CLOSED_FORM, abs=CLOSED_FORM)
            assert high_state <= low_state + 1e-12
        else:
            assert x - 1e-12 <= a <= carrying + 1e-12
            assert high_state >= low_state - 1e-12
        derivative = ode_derivative(x, rate, carrying)
        assert math.isfinite(derivative)
        if rate <= 0.0:
            assert derivative == rate
        else:
            h = 1e-6
            numeric = (advance_population(x, rate, h, carrying) - x) / h
            assert numeric == pytest.approx(derivative, rel=STATISTICAL, abs=OPTIMIZER)

    for _ in range(6):
        start = float(rng.uniform(0.0, 5.0))
        segment_count = int(rng.integers(1, 5))
        segments = []
        cursor = start
        for _ in range(segment_count):
            duration = float(rng.uniform(0.5, 5.0))
            concentration = float(rng.choice([0.0, 0.01, 0.1, 1.0, 10.0]))
            segments.append(Segment(cursor, cursor + duration, concentration))
            cursor += duration
        end = cursor
        boundaries = [segment.start_hours for segment in segments] + [end]
        interior = np.sort(rng.uniform(start, end, 6))
        sample_times = sorted(set([start, end] + boundaries + interior.tolist()))
        initial = float(rng.uniform(3.0, 8.5))
        rows = simulate_piecewise(segments, sample_times, initial, PARAMETERS, DRUG)
        assert [row["timeHours"] for row in rows] == sample_times
        assert rows[0]["log10PopulationDensity"] == pytest.approx(initial, rel=CLOSED_FORM)
        assert all(math.isfinite(row["log10PopulationDensity"]) for row in rows)
        assert all(math.isfinite(row["netGrowthLog10PerHour"]) for row in rows)
        state = initial
        position = 0
        for segment in segments:
            rate = (
                PARAMETERS.psi_max_log10_per_h
                if segment.concentration_mg_per_l == 0.0
                else net_growth_rate_log_space(
                    segment.concentration_mg_per_l,
                    DRUG,
                    PARAMETERS.psi_max_log10_per_h,
                )
            )
            while position < len(sample_times) and sample_times[position] < segment.end_hours - 1e-12:
                target = sample_times[position]
                if target >= segment.start_hours - 1e-12:
                    expected = advance_population(
                        state,
                        rate,
                        max(0.0, target - max(segment.start_hours, start)),
                        PARAMETERS.carrying_capacity_log10,
                    )
                    assert rows[position]["log10PopulationDensity"] == pytest.approx(
                        expected, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION
                    )
                    assert rows[position]["concentrationMgPerL"] == segment.concentration_mg_per_l
                    assert rows[position]["netGrowthLog10PerHour"] == pytest.approx(
                        rate, rel=CLOSED_FORM, abs=CLOSED_FORM
                    )
                position += 1
            state = advance_population(
                state,
                rate,
                segment.end_hours - segment.start_hours,
                PARAMETERS.carrying_capacity_log10,
            )
        while position < len(sample_times):
            assert rows[position]["log10PopulationDensity"] == pytest.approx(
                state, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION
            )
            position += 1
        _json_ok(rows)
        assert simulate_piecewise(segments, sample_times, initial, PARAMETERS, DRUG) == rows
        zero_drug = [
            Segment(segment.start_hours, segment.end_hours, 0.0) for segment in segments
        ]
        assert simulate_piecewise(zero_drug, sample_times, initial, PARAMETERS, DRUG) == simulate_piecewise(
            zero_drug, sample_times, initial, PARAMETERS, None
        )

    assert simulate_piecewise([Segment(0.0, 2.0, 0.0)], [], 5.0, PARAMETERS, DRUG) == []
    with pytest.raises(ValueError):
        simulate_piecewise(
            [Segment(2.0, 4.0, 0.0)], [1.0], 5.0, PARAMETERS, DRUG
        )
    with pytest.raises(ValueError):
        simulate_piecewise(
            [Segment(0.0, 2.0, 0.0), Segment(1.0, 3.0, 0.0)],
            [1.0],
            5.0,
            PARAMETERS,
            DRUG,
        )
    with pytest.raises(ValueError):
        Segment(0.0, float("nan"), 0.0)
    with pytest.raises(ValueError):
        Segment(float("nan"), 1.0, 0.0)

    for _ in range(10):
        initial = float(rng.uniform(-300.0, 9.0))
        times = np.sort(rng.uniform(0.0, 500.0, 6))
        values = no_drug_growth_curve(times, initial, PARAMETERS)
        assert len(values) == times.size
        assert all(math.isfinite(value) for value in values)
        assert all(values[i] <= values[i + 1] + 1e-12 for i in range(len(values) - 1))
        assert all(initial - 1e-12 <= value <= PARAMETERS.carrying_capacity_log10 + 1e-12 for value in values)
        for t, value in zip(times, values):
            expected = advance_population(
                initial,
                PARAMETERS.psi_max_log10_per_h,
                float(t),
                PARAMETERS.carrying_capacity_log10,
            )
            assert value == pytest.approx(expected, rel=CROSS_PLATFORM_SERIALIZATION, abs=CROSS_PLATFORM_SERIALIZATION)
        _json_ok(values)
    assert no_drug_growth_curve([], 5.0, PARAMETERS) == []
    assert no_drug_growth_curve([0.0], 5.0, PARAMETERS)[0] == pytest.approx(5.0, rel=CLOSED_FORM)


def test_r19_growth_curves_seeded_fuzz():
    rng = np.random.default_rng(257)
    times = np.linspace(-10.0, 30.0, 17)
    for model in MODEL_IDS:
        for _ in range(6):
            parameters = {
                "baselineOd": float(rng.uniform(0.0, 1.0)),
                "amplitudeOd": float(rng.uniform(0.05, 3.0)),
                "ratePerHour": float(rng.uniform(0.01, 3.0)),
                "timingHours": float(rng.uniform(-5.0, 15.0)),
            }
            values = curve(model, times, parameters)
            assert values.shape == times.shape
            assert np.isfinite(values).all()
            assert np.all(values >= parameters["baselineOd"] - 1e-9)
            assert np.all(
                values <= parameters["baselineOd"] + parameters["amplitudeOd"] + 1e-9
            )
            assert np.all(np.diff(values) >= -1e-9)
            at_timing = float(curve(model, parameters["timingHours"], parameters))
            expected = (
                parameters["baselineOd"] + parameters["amplitudeOd"] / 2.0
                if model == "logistic"
                else parameters["baselineOd"] + parameters["amplitudeOd"] / math.e
            )
            assert at_timing == pytest.approx(expected, rel=CROSS_PLATFORM_SERIALIZATION)
            analytic = jacobian(model, times, parameters)
            assert analytic.shape == (times.size, len(PARAMETER_NAMES))
            assert np.isfinite(analytic).all()
            eps = 1e-6
            numeric = np.column_stack(
                [
                    (
                        curve(model, times, {**parameters, name: parameters[name] + eps})
                        - curve(model, times, {**parameters, name: parameters[name] - eps})
                    )
                    / (2.0 * eps)
                    for name in PARAMETER_NAMES
                ]
            )
            assert np.max(np.abs(analytic - numeric)) < 1e-4
            slope = maximum_od_slope(model, parameters)
            assert slope == pytest.approx(
                parameters["amplitudeOd"]
                * parameters["ratePerHour"]
                / (4.0 if model == "logistic" else math.e),
                rel=CLOSED_FORM,
            )
            assert slope > 0
            _json_ok(values.tolist())

    for _ in range(6):
        trajectory_count = int(rng.integers(1, 4))
        trajectories = []
        for _ in range(trajectory_count):
            count = int(rng.integers(5, 16))
            t = np.sort(rng.uniform(0.0, 20.0, count))
            parameters = {
                "baselineOd": float(rng.uniform(0.0, 0.5)),
                "amplitudeOd": float(rng.uniform(0.1, 2.0)),
                "ratePerHour": float(rng.uniform(0.05, 2.0)),
                "timingHours": float(rng.uniform(0.0, 10.0)),
            }
            values = curve("logistic", t, parameters) + rng.normal(0.0, 0.02, count)
            trajectories.append((t, values))
        parameters = {
            "baselineOd": 0.1,
            "amplitudeOd": 0.8,
            "ratePerHour": 0.5,
            "timingHours": 4.0,
        }
        manual = float(
            np.mean(
                [
                    np.mean((values - curve("logistic", t, parameters)) ** 2)
                    for t, values in trajectories
                ]
            )
        )
        assert mean_trajectory_mse("logistic", trajectories, parameters) == pytest.approx(
            manual, rel=CLOSED_FORM
        )

    bounds = {
        "baselineOd": (0.0, 1.0),
        "amplitudeOd": (0.0, 2.0),
        "ratePerHour": (0.0, 2.0),
        "timingHours": (0.0, 10.0),
    }
    fit_times = np.linspace(0.0, 12.0, 11)
    for model in MODEL_IDS:
        truth = {
            "baselineOd": float(rng.uniform(0.02, 0.3)),
            "amplitudeOd": float(rng.uniform(0.3, 1.5)),
            "ratePerHour": float(rng.uniform(0.2, 1.0)),
            "timingHours": float(rng.uniform(2.0, 8.0)),
        }
        values = curve(model, fit_times, truth)
        fit = fit_direct_od(model, [(fit_times, values)], bounds)
        assert fit["model"] == model
        assert fit["converged"] is True
        assert fit["objective"] <= 1e-6
        assert fit["objective"] == pytest.approx(
            fit["sumSquaredError"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM
        )
        assert fit["objective"] == pytest.approx(
            mean_trajectory_mse(model, [(fit_times, values)], fit["parameters"]),
            rel=CROSS_PLATFORM_SERIALIZATION,
            abs=CLOSED_FORM,
        )
        for name in PARAMETER_NAMES:
            assert bounds[name][0] <= fit["parameters"][name] <= bounds[name][1]
        _json_ok(fit)
        noisy = values + rng.normal(0.0, 0.01, fit_times.size)
        noisy_fit = fit_direct_od(model, [(fit_times, noisy)], bounds)
        assert noisy_fit["objective"] <= mean_trajectory_mse(
            model, [(fit_times, noisy)], truth
        ) + 1e-9
        _json_ok(noisy_fit)

    parameters = {
        "baselineOd": 0.05,
        "amplitudeOd": 0.8,
        "ratePerHour": 0.5,
        "timingHours": 4.0,
    }
    with pytest.raises(ValueError):
        curve("bogus", fit_times, parameters)
    with pytest.raises(ValueError):
        curve("logistic", fit_times, {**parameters, "amplitudeOd": 0.0})
    with pytest.raises(ValueError):
        curve("logistic", fit_times, {**parameters, "ratePerHour": -1.0})
    with pytest.raises(ValueError):
        jacobian("bogus", fit_times, parameters)
    with pytest.raises(ValueError):
        mean_trajectory_mse("logistic", [], parameters)
    with pytest.raises(ValueError):
        fit_direct_od("bogus", [(fit_times, curve("logistic", fit_times, parameters))], bounds)
    with pytest.raises(ValueError):
        fit_direct_od(
            "logistic",
            [(fit_times, curve("logistic", fit_times, parameters))],
            {**bounds, "amplitudeOd": (2.0, 0.0)},
        )
    with pytest.raises(KeyError):
        fit_direct_od(
            "logistic",
            [(fit_times, curve("logistic", fit_times, parameters))],
            {"baselineOd": (0.0, 1.0)},
        )
    with pytest.raises(ValueError):
        fit_direct_od(
            "logistic",
            [(fit_times, np.where(fit_times == 0.0, np.nan, curve("logistic", fit_times, parameters)))],
            bounds,
        )
    with pytest.raises(ValueError):
        fit_direct_od(
            "logistic",
            [(fit_times, curve("logistic", fit_times, parameters))],
            bounds,
            max_evaluations=0,
        )
    with pytest.raises(ValueError):
        fit_direct_od(
            "logistic",
            [(fit_times, curve("logistic", fit_times, parameters))],
            bounds,
            starts=[{name: float("nan") for name in PARAMETER_NAMES}],
        )


def test_r19_curve_meta_seeded_fuzz():
    rng = np.random.default_rng(263)
    for _ in range(10):
        k = int(rng.integers(2, 11))
        y = rng.normal(0.4, 0.1, k)
        v = 10.0 ** rng.uniform(-4.0, -1.0, k)
        dl = _dl_tau_squared(y, v)
        reml = _reml_tau_squared(y, v)
        assert dl >= 0.0 and reml >= 0.0
        assert reml == _reml_tau_squared(y, v)
        assert _reml_tau_squared(y, v, max_iterations=0) == dl
        ceiling = max(float(np.var(y, ddof=1)), dl)
        assert reml <= ceiling + 1e-9
        assert _dl_tau_squared(np.full(k, 0.4), v) == 0.0

    equal = random_effects([0.4, 0.4], [0.01, 0.02])
    assert equal["count"] == 2
    assert equal["estimate"] == pytest.approx(0.4, rel=CLOSED_FORM)
    assert equal["q"] == 0.0
    assert equal["iSquared"] == 0.0
    assert equal["betweenCurveVariance"] == 0.0
    assert equal["remlHksj"]["dispersion"] == 0.0
    assert equal["remlHksj"]["variancesCalibrated"] is False
    assert equal["remlHksj"]["standardError"] > 0
    _json_ok(equal)

    spread = random_effects([0.0, 100.0], [0.01, 0.01])
    assert spread["count"] == 2
    assert 0.0 <= spread["estimate"] <= 100.0
    assert spread["standardError"] > 0
    assert spread["iSquared"] > 0.99
    assert spread["remlHksj"]["dispersion"] > 0
    assert spread["remlHksj"]["standardError"] > 0
    assert isinstance(spread["remlHksj"]["variancesCalibrated"], bool)
    _json_ok(spread)

    mixed = random_effects(
        [0.3, None, 0.5, float("nan"), 0.4],
        [0.01, 0.02, 0.03, 0.04, -0.01],
    )
    assert mixed["count"] == 2
    assert mixed["estimate"] == pytest.approx(
        random_effects([0.3, 0.5], [0.01, 0.03])["estimate"], rel=CLOSED_FORM
    )
    _json_ok(mixed)

    carrying = PARAMETERS.carrying_capacity_log10
    times = np.linspace(0.0, 12.0, 11)
    fractions = latent_fractions_at(times, 0.4, 5.0, carrying)
    grouped = {}
    for unit in ("u2", "u1"):
        observed = 0.05 + 0.8 * fractions + rng.normal(0.0, 0.005, times.size)
        grouped[unit] = [
            {"timeHours": float(t), "value": float(v), "independentUnitId": unit}
            for t, v in zip(times, observed)
        ]
    estimates = per_curve_estimates(grouped, PARAMETERS)
    assert [entry["independentUnitId"] for entry in estimates] == ["u1", "u2"]
    for entry in estimates:
        assert entry["observationCount"] == times.size
        assert set(entry["parameters"]) == set(LATENT_PARAMETER_NAMES)
        assert set(entry["standardErrors"]) == set(LATENT_PARAMETER_NAMES)
        assert math.isfinite(entry["macroRmse"]) and math.isfinite(entry["pooledRmse"])
        assert entry["carryingCapacityLog10"] == pytest.approx(carrying, rel=CLOSED_FORM)
        for value in entry["standardErrors"].values():
            assert value is None or (math.isfinite(value) and value >= 0.0)
        _json_ok(entry)
    single_grouped = {"only": grouped["u1"]}
    single_pool = pool_curves(single_grouped, PARAMETERS)
    assert single_pool["curveCount"] == 1
    assert single_pool["heterogeneous"] is False
    for name in LATENT_PARAMETER_NAMES:
        summary = single_pool["parameters"][name]
        assert summary["count"] == 1
        assert summary["method"] == "insufficient_curves"
        assert summary["estimate"] == pytest.approx(
            single_pool["curves"][0]["parameters"][name], rel=CLOSED_FORM
        )
    _json_ok(single_pool)

    theta = np.array(
        [
            single_pool["curves"][0]["parameters"][PSI_MAX],
            single_pool["curves"][0]["parameters"][LOG10_N0],
        ],
        dtype=float,
    )
    information = _curve_information(
        times,
        np.asarray([row["value"] for row in grouped["u1"]], dtype=float),
        PARAMETERS,
        theta,
        single_pool["curves"][0]["macroRmse"] ** 2,
    )
    if information["covariance"] is not None:
        covariance = information["covariance"]
        assert covariance.shape == (2, 2)
        assert np.allclose(covariance, covariance.T, rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
    for value in information["standardErrors"].values():
        assert value is None or (math.isfinite(value) and value >= 0.0)
    _json_ok(information["standardErrors"])


def test_r19_registry_seeded_fuzz(tmp_path):
    rng = np.random.default_rng(269)
    for _ in range(5):
        doubling = float(rng.uniform(10.0, 120.0))
        carrying = float(10.0 ** rng.uniform(6.0, 10.0))
        z_mic = float(rng.uniform(0.1, 10.0))
        hill = float(rng.uniform(0.5, 5.0))
        psi_min = float(rng.uniform(-5.0, -0.1))
        model = {"records": [{"id": "test.model", "version": "1.0.0"}]}
        parameter_sets = {
            "records": [
                {
                    "id": "test.set",
                    "version": "1.0.0",
                    "parameters": {
                        "growth": {"doublingTime": {"value": doubling, "unit": "min"}},
                        "population": {
                            "carryingCapacity": {"value": carrying, "unit": "CFU/mL"}
                        },
                        "drugs": {
                            "drugA": {
                                "zMic": {"value": z_mic},
                                "hillKappa": {"value": hill},
                                "psiMin": {"value": psi_min},
                            }
                        },
                    },
                }
            ]
        }
        (tmp_path / "model-definitions.json").write_text(json.dumps(model), encoding="utf-8")
        (tmp_path / "parameter-sets.json").write_text(
            json.dumps(parameter_sets), encoding="utf-8"
        )
        loaded = load_growth_model_parameters(
            parameter_set_id="test.set",
            model_id="test.model",
            registry_dir=tmp_path,
        )
        assert loaded.psi_max_log10_per_h == pytest.approx(
            math.log10(2.0) / (doubling / 60.0), rel=CLOSED_FORM
        )
        assert loaded.carrying_capacity_log10 == pytest.approx(
            math.log10(carrying), rel=CLOSED_FORM
        )
        assert loaded.doubling_time_minutes == pytest.approx(doubling, rel=CLOSED_FORM)
        assert loaded.carrying_capacity_cfu_per_ml == pytest.approx(carrying, rel=CLOSED_FORM)
        assert set(loaded.drugs) == {"drugA"}
        drug = loaded.drug("drugA")
        assert drug.z_mic_mg_per_l == pytest.approx(z_mic, rel=CLOSED_FORM)
        assert drug.hill_kappa == pytest.approx(hill, rel=CLOSED_FORM)
        assert drug.psi_min_log10_per_h == pytest.approx(psi_min, rel=CLOSED_FORM)
        _json_ok(drug.as_dict())
        assert load_growth_model_parameters(
            parameter_set_id="test.set",
            model_id="test.model",
            registry_dir=tmp_path,
        ) == loaded

    bad_doubling = {
        "records": [
            {
                "id": "test.set",
                "version": "1.0.0",
                "parameters": {
                    "growth": {"doublingTime": {"value": 42.0, "unit": "s"}},
                    "population": {"carryingCapacity": {"value": 1e9, "unit": "CFU/mL"}},
                    "drugs": {},
                },
            }
        ]
    }
    (tmp_path / "model-definitions.json").write_text(
        json.dumps({"records": [{"id": "test.model", "version": "1.0.0"}]}),
        encoding="utf-8",
    )
    (tmp_path / "parameter-sets.json").write_text(
        json.dumps(bad_doubling), encoding="utf-8"
    )
    with pytest.raises(ValueError):
        load_growth_model_parameters(
            parameter_set_id="test.set", model_id="test.model", registry_dir=tmp_path
        )
    bad_carrying = json.loads(json.dumps(bad_doubling))
    bad_carrying["records"][0]["parameters"]["growth"]["doublingTime"]["unit"] = "min"
    bad_carrying["records"][0]["parameters"]["population"]["carryingCapacity"]["unit"] = "cells/mL"
    (tmp_path / "parameter-sets.json").write_text(
        json.dumps(bad_carrying), encoding="utf-8"
    )
    with pytest.raises(ValueError):
        load_growth_model_parameters(
            parameter_set_id="test.set", model_id="test.model", registry_dir=tmp_path
        )
    (tmp_path / "parameter-sets.json").write_text(
        json.dumps(bad_doubling), encoding="utf-8"
    )
    with pytest.raises(KeyError):
        load_growth_model_parameters(
            parameter_set_id="nope", model_id="test.model", registry_dir=tmp_path
        )
    with pytest.raises(KeyError):
        load_growth_model_parameters(
            parameter_set_id="test.set", model_id="nope", registry_dir=tmp_path
        )
    (tmp_path / "parameter-sets.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        load_growth_model_parameters(
            parameter_set_id="test.set", model_id="test.model", registry_dir=tmp_path
        )

    for name in ("model-definitions.json", "parameter-sets.json"):
        shutil.copy(REGISTRY_DIR / name, tmp_path / name)
    copied = load_growth_model_parameters(registry_dir=tmp_path)
    assert copied == PARAMETERS
    assert copied.psi_max_log10_per_h == pytest.approx(
        PARAMETERS.psi_max_log10_per_h, rel=CLOSED_FORM
    )

    carrying = float(10.0 ** rng.uniform(6.0, 10.0))
    custom = GrowthModelParameters(
        model_id="m",
        model_version="1.0.0",
        parameter_set_id="p",
        parameter_set_version="1.0.0",
        doubling_time_minutes=42.0,
        psi_max_log10_per_h=math.log10(2.0) / (42.0 / 60.0),
        carrying_capacity_cfu_per_ml=carrying,
        drugs={"a": DrugParameters("a", 1.0, 1.0, -2.0)},
    )
    assert custom.carrying_capacity_log10 == pytest.approx(math.log10(carrying), rel=CLOSED_FORM)
    with pytest.raises(KeyError) as error:
        custom.drug("missing")
    assert "a" in str(error.value)
