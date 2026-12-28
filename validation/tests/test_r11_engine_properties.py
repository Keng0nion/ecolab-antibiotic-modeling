"""Engine property tests for the Python models (R11 file A).

Degenerate inputs, boundary branches, and analytic invariants of the
two-stage Regoes fit, profile likelihood, OD observation layer, growth
curves, logistic dynamics, curve meta-analysis, and registry resolution.
All inputs are deterministic; no random draws are needed.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from scipy.special import polygamma
from scipy.stats import f as f_dist

from validation.models.curve_meta import (
    _curve_information,
    _dl_tau_squared,
    _reml_tau_squared,
    pool_curves,
    random_effects,
)
from validation.models.growth_curves import curve, jacobian, mean_trajectory_mse
from validation.models.observation import (
    MINIMUM_SCALE_OD,
    apply_od_layer,
    latent_fraction,
    profile_od_layer,
    profile_od_layer_scipy,
)
from validation.models.profile import (
    LOG10_N0,
    PSI_MAX,
    bartlett_threshold,
    calibrated_threshold,
    gaussian_profile_nll,
    profile_grid,
    profile_parameter,
)
from validation.models.regoes_logistic import (
    Segment,
    advance_population,
    advance_population_log_odds,
    net_growth_rate,
    net_growth_rate_log_space,
    no_drug_growth_curve,
    ode_derivative,
    simulate_piecewise,
)
from validation.models.registry import DrugParameters, load_growth_model_parameters
from validation.models.two_stage_regoes import (
    _algebraic_starts,
    _covariance,
    _diagnostics,
    _f_ppf,
    _heterogeneity,
    _is_left_censored,
    _stage_one_summary,
    _trigamma_inverse,
    _variance_trend,
    _winsorized_moments,
    analyze,
    fit_f_dist,
    fit_f_dist_robustly,
    fit_two_stage,
    predict,
    predict_params,
    profile_f_statistics,
    tobit_slope,
)
from validation.tests._tol import (
    BOUNDARY_ABS,
    CLOSED_FORM,
    CROSS_PLATFORM_SERIALIZATION,
    OPTIMIZER,
    STATISTICAL,
)

ROOT = Path(__file__).parents[2]
PARAMETERS = load_growth_model_parameters()
_MLE = {PSI_MAX: 0.4, LOG10_N0: 5.0}
_BOUNDS = {PSI_MAX: (0.0, 1.0), LOG10_N0: (0.0, 10.0)}


def _exact_rows(truth, concentrations, times):
    rows = []
    for group, concentration in enumerate(concentrations):
        for time_h in times:
            slope = float(predict_params(np.array([concentration]), truth)[0])
            rows.append(
                {
                    "group": str(group),
                    "concentration_mg_l": repr(float(concentration)),
                    "time_h": repr(float(time_h)),
                    "log10_cfu_ml": repr(float(2.0 + slope * time_h)),
                    "censoring": "none",
                }
            )
    return rows


# --------------------------------------------------------------------------- #
# A1-A11: two-stage Regoes engine internals
# --------------------------------------------------------------------------- #


def test_predict_exact_zmic_zero_and_scale_invariance():
    z = np.log([5.0, 0.02, 8.0, 1.0])
    c = np.array([1.0, 0.0, 1e-6, 1e6])
    assert predict(np.array([1.0]), z)[0] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert predict(np.array([0.0]), z)[0] == pytest.approx(5.0, abs=CLOSED_FORM)
    # Rescaling concentration units shifts zMIC only; the curve is invariant.
    z_scaled = z + np.array([0.0, 0.0, 0.0, math.log(10.0)])
    assert np.max(np.abs(predict(10.0 * c, z_scaled) - predict(c, z))) < 1e-12


def test_tobit_all_censored_and_constant_y():
    t = np.array([0.0, 1.0, 2.0, 3.0])
    all_censored = tobit_slope(t, np.full(4, math.log(100.0)), [True] * 4)
    assert all_censored["status"] == "unbounded"
    assert all_censored["slope"] is None
    assert all_censored["se"] is None
    assert all_censored["log_sigma"] is None
    assert all_censored["n_censored"] == 4
    constant = tobit_slope(t, np.full(4, 5.0), [False] * 4)
    assert constant["status"] == "ols"
    assert constant["slope"] == 0.0
    assert constant["se"] == 0.0
    assert constant["residual_variance"] == 0.0
    assert constant["log_sigma"] is None


def test_is_left_censored_flag_precedence_and_invalid():
    assert _is_left_censored({"censoring": "none", "censored": 1}) is True
    assert _is_left_censored({"censoring": "left", "censored": 0}) is True
    assert _is_left_censored({"censoring": "none", "censored": 0}) is False
    with pytest.raises(ValueError, match="Invalid censoring flag"):
        _is_left_censored({"censoring": "none", "censored": "bad"})


def test_trigamma_inverse_and_f_ppf_limits():
    x = float(polygamma(1, 0.5))
    assert abs(_trigamma_inverse(x) - 0.5) < 1e-12
    assert _f_ppf(0.95, 1, np.inf) == pytest.approx(3.8414588206941205, rel=CLOSED_FORM)
    assert _f_ppf(0.95, 1, 3) == pytest.approx(float(f_dist.ppf(0.95, 1, 3)), rel=CLOSED_FORM)


def test_fit_f_dist_short_and_robustly_n3():
    scale, df2 = fit_f_dist([1.0, 2.0], 3)
    assert scale == 1.5
    assert math.isinf(df2)
    robust = fit_f_dist_robustly([1.0, 2.0, 3.0], 3)
    assert robust["scale"] == 2.0
    assert math.isinf(robust["df2"])
    assert np.array_equal(robust["prob_outlier"], np.zeros(3))
    assert math.isinf(robust["df2_outlier"])


def test_winsorized_moments_match_analytic_log_f():
    mean, variance = _winsorized_moments(3, 3, (1e-6, 1e-6))
    assert abs(mean) < 1e-6
    assert variance == pytest.approx(2.0 * float(polygamma(1, 1.5)), abs=STATISTICAL)


def test_algebraic_starts_degenerate_and_empty_starts_fit():
    assert _algebraic_starts([0.0, 0.0], [1.0, 2.0], [1.0, 1.0]) == []
    assert _algebraic_starts([1.0, 2.0], [1.0, 2.0], [1.0, 1.0]) == []
    c = np.array([0.03, 0.1, 0.3, 1.0, 3.0])
    y = np.array([0.4, 0.3, 0.2, 0.1, 0.05])
    assert fit_two_stage(c, y, np.ones(5), starts=[]) is None


def test_profile_f_statistics_zero_sse():
    c = np.array([0.1, 0.3, 1.0, 3.0, 10.0])
    y = np.array([0.4, 0.3, 0.2, 0.1, 0.05])
    z = np.log([0.4, 1.2, 1.4, 1.0])
    statistics, ok = profile_f_statistics(c, y, np.ones(5), z, 0.0, z)
    assert np.all(np.isinf(statistics))
    assert not np.any(ok)


def test_covariance_rank_deficient_and_heterogeneity_tiny_sse():
    z = np.log([0.4, 1.2, 1.4, 1.0])
    covariance = _covariance(np.ones(5), np.arange(1.0, 6.0), np.ones(5), z, 1.0)
    assert covariance["rank"] == 1
    assert math.isinf(covariance["condition_number"])
    assert len(covariance["se_z"]) == 4
    assert np.isfinite(covariance["se_z"]).all()
    # A near-exact fit keeps the diagnostic finite; sse == 0 itself is outside
    # the domain guarded by _analyze_groups (status == GRID_CONSISTENT).
    heterogeneity = _heterogeneity(
        np.array([0.1, 0.3, 1.0, 3.0, 10.0]),
        np.array([0.4, 0.3, 0.2, 0.1, 0.05]),
        np.ones(5),
        z,
        1e-12,
        1,
    )
    assert heterogeneity["q_statistic"] == 1e-12
    assert heterogeneity["df"] == 1
    assert heterogeneity["i_squared"] == 0.0
    assert heterogeneity["tau2_dl"] == 0.0
    assert heterogeneity["tau2_dl_denominator"] > 0.0
    assert math.isfinite(heterogeneity["tau2_reml"]) and heterogeneity["tau2_reml"] >= 0.0
    assert 0.0 <= heterogeneity["p_value"] <= 1.0


def test_variance_trend_short_and_stage_one_summary_empty():
    groups = [
        {"concentration": concentration, "variance": 0.01, "df": 3}
        for concentration in (0.1, 0.3, 1.0, 3.0)
    ]
    assert _variance_trend(groups, np.zeros(4)) == {"n": 4}
    summary = _stage_one_summary([])
    assert summary["groups"] == 0
    assert summary["median_lag1_autocorrelation"] is None
    assert summary["max_abs_lag1_autocorrelation"] is None
    assert summary["median_durbin_watson"] is None
    assert summary["min_curvature_p_value"] is None
    assert summary["median_hc3_ratio"] is None
    assert summary["max_hc3_ratio"] is None
    assert summary["n_curvature_flags"] == 0
    assert summary["n_repeated_minimum"] == 0
    assert summary["repeated_minimum_groups"] == []
    assert summary["note"]


def test_diagnostics_zero_response_r_squared_none():
    c = np.array([0.1, 0.3, 1.0, 3.0, 10.0])
    z = np.log([0.4, 1.2, 1.4, 1.0])
    diagnostics = _diagnostics(c, np.zeros(5), np.ones(5), z, 1.0, np.ones(4))
    assert diagnostics["r_squared"] is None
    assert diagnostics["adjusted_r_squared"] is None


# --------------------------------------------------------------------------- #
# A12-A13: analyze validation and exact boundary fit
# --------------------------------------------------------------------------- #


def test_analyze_invalid_method_and_censoring():
    rows = _exact_rows(
        [0.4, 1.2, 1.4, 1.0],
        [0.03, 0.1, 0.3, 1.0, 3.0, 10.0],
        [0.0, 1.0, 2.0, 3.0],
    )
    with pytest.raises(ValueError, match="Unknown method"):
        analyze(rows, method="nope")
    with pytest.raises(ValueError, match="censoring must be 'ols' or 'tobit'"):
        analyze(rows, censoring="nope")


def test_analyze_exact_boundary_box_constrained():
    rows = _exact_rows(
        [5.0, 0.02, 8.0, 1.0],
        [0.03, 0.1, 0.5, 1.0, 3.0, 10.0],
        [0.0, 1.0, 2.0, 3.0],
    )
    result = analyze(rows, "OLS")
    assert result["status"] == "EXACT_FIT"
    assert result["box_constrained"] == {"psiMax": "upper", "kappa": "upper"}
    assert result["sse"] < 1e-20


# --------------------------------------------------------------------------- #
# A14-A18: profile likelihood
# --------------------------------------------------------------------------- #


def test_profile_parameter_identified_and_refinement():
    objective = lambda x: 10.0 * (x[0] - 0.4) ** 2 + (x[1] - 5.0) ** 2 + 0.5
    result = profile_parameter(objective, _MLE, PSI_MAX, _BOUNDS, 10)
    assert result["status"] == "ASSESSED"
    assert result["identifiability"]["status"] == "identified"
    assert result["profileCompatibleRange95"]["lower"] == pytest.approx(0.2469704, abs=OPTIMIZER)
    assert result["profileCompatibleRange95"]["upper"] == pytest.approx(0.5530294, abs=OPTIMIZER)
    assert result["gridOnlyRange95"]["lower"] == pytest.approx(0.2470423, abs=OPTIMIZER)
    assert result["gridOnlyRange95"]["upper"] == pytest.approx(0.5085706, abs=OPTIMIZER)
    assert result["rootRefinement"]["enabled"] is True
    unrefined = profile_parameter(objective, _MLE, PSI_MAX, _BOUNDS, 10, refine=False)
    assert unrefined["profileCompatibleRange95"] == unrefined["gridOnlyRange95"]
    assert unrefined["rootRefinement"]["enabled"] is False


def test_profile_parameter_unidentified_and_boundary_mle():
    objective = lambda x: 10.0 * (x[0] - 0.4) ** 2 + (x[1] - 5.0) ** 2 + 0.5
    wide = profile_parameter(objective, _MLE, PSI_MAX, _BOUNDS, 10, threshold=1e9)
    assert wide["status"] == "ASSESSED"
    assert wide["identifiability"]["status"] == "NOT_IDENTIFIABLE"
    assert wide["openLower"] is True and wide["openUpper"] is True
    assert wide["profileCompatibleRange95"] == {"lower": None, "upper": None}
    lower = profile_parameter(
        lambda x: x[0] ** 2 + (x[1] - 5.0) ** 2 + 0.5,
        {PSI_MAX: 0.0, LOG10_N0: 5.0},
        PSI_MAX,
        _BOUNDS,
        10,
    )
    assert lower["status"] == "ASSESSED"
    assert lower["identifiability"]["status"] == "lower-unidentified"
    assert lower["openLower"] is True and lower["openUpper"] is False
    assert lower["profileCompatibleRange95"]["lower"] is None
    assert lower["profileCompatibleRange95"]["upper"] is not None
    upper = profile_parameter(
        lambda x: (x[0] - 1.0) ** 2 + (x[1] - 5.0) ** 2 + 0.5,
        {PSI_MAX: 1.0, LOG10_N0: 5.0},
        PSI_MAX,
        _BOUNDS,
        10,
    )
    assert upper["status"] == "ASSESSED"
    assert upper["identifiability"]["status"] == "upper-unidentified"
    assert upper["openLower"] is False and upper["openUpper"] is True
    assert upper["profileCompatibleRange95"]["lower"] is not None
    assert upper["profileCompatibleRange95"]["upper"] is None


def test_profile_parameter_not_assessed_and_tiny_threshold():
    failed = profile_parameter(lambda x: float("inf"), _MLE, PSI_MAX, _BOUNDS, 10)
    assert failed["status"] == "NOT_ASSESSED"
    assert failed["convergedPointCount"] == 0
    assert failed["nonConvergedPointCount"] == 5
    assert failed["profileCompatibleRange95"] == {"lower": None, "upper": None}
    objective = lambda x: (x[0] - 0.4) ** 2 + (x[1] - 5.0) ** 2 + 0.5
    tiny = profile_parameter(objective, _MLE, PSI_MAX, _BOUNDS, 10, threshold=1e-9)
    assert tiny["status"] == "ASSESSED"
    assert tiny["profileCompatibleRange95"]["lower"] == pytest.approx(0.3999899, abs=OPTIMIZER)
    assert tiny["profileCompatibleRange95"]["upper"] == pytest.approx(0.4000101, abs=OPTIMIZER)


def test_profile_grid_clamp_equal_bounds_and_three_points():
    assert profile_grid(0.0, 1.0, 2.0, 5) == [0.0, 0.25, 0.5, 0.75, 1.0]
    with pytest.raises(ValueError):
        profile_grid(0.5, 0.5, 0.5, 5)
    assert profile_grid(0.0, 1.0, 0.5, 3) == [0.0, 0.5, 1.0]


def test_profile_threshold_short_and_invalid_inputs():
    assert gaussian_profile_nll(1.0, 0) is None
    assert calibrated_threshold([1.0] * 19) is None
    assert bartlett_threshold([1.0] * 19) is None
    assert bartlett_threshold([0.0] * 20) is None
    assert bartlett_threshold([-1.0] * 20) is None


# --------------------------------------------------------------------------- #
# A19-A23: observation layer, growth curves, dynamics, meta-analysis, registry
# --------------------------------------------------------------------------- #


def test_observation_profile_boundary_constraints_and_scipy_divergence():
    all_zero_x = profile_od_layer([0.0, 0.0, 0.0], [0.1, 0.2, 0.3])
    assert all_zero_x.baseline_od == pytest.approx(0.2, abs=CLOSED_FORM)
    assert all_zero_x.scale_od == pytest.approx(MINIMUM_SCALE_OD, rel=CROSS_PLATFORM_SERIALIZATION)
    assert all_zero_x.active_constraint == "scaleOd_lower_limit"
    single = profile_od_layer([0.0], [0.5])
    assert single.baseline_od == pytest.approx(0.5, abs=CLOSED_FORM)
    assert single.scale_od == pytest.approx(MINIMUM_SCALE_OD, rel=CROSS_PLATFORM_SERIALIZATION)
    assert single.sum_squared_error == 0.0
    assert single.active_constraint == "scaleOd_lower_limit"
    const_x = profile_od_layer([0.2, 0.2, 0.2], [0.1, 0.2, 0.3])
    assert const_x.baseline_od == 0.0
    assert const_x.scale_od == pytest.approx(1.0, abs=CLOSED_FORM)
    assert const_x.active_constraint == "baselineOd_lower_bound"
    zero_y = profile_od_layer([0.0, 0.5, 1.0], [0.0, 0.0, 0.0])
    assert zero_y.baseline_od == 0.0
    assert zero_y.scale_od == pytest.approx(MINIMUM_SCALE_OD, rel=CROSS_PLATFORM_SERIALIZATION)
    assert zero_y.active_constraint == "baselineOd_lower_bound"
    for fractions, observed in (
        ([], []),
        ([0.1, 0.2], [0.1]),
        ([0.1, float("nan")], [0.1, 0.2]),
        ([0.1, 0.2], [0.1, -0.2]),
    ):
        with pytest.raises(ValueError):
            profile_od_layer(fractions, observed)
    scipy_layer = profile_od_layer_scipy([0.0, 1.0], [-0.1, 0.5])
    assert scipy_layer.baseline_od == pytest.approx(0.0, abs=CLOSED_FORM)
    assert scipy_layer.scale_od == pytest.approx(0.5, abs=CLOSED_FORM)
    assert scipy_layer.active_constraint == "baselineOd_lower_bound"
    # 10**-10 is not exactly representable and libm pow can differ by 1 ulp
    # across platforms (~1.3e-26 relative), so compare with rel=1e-12.
    assert latent_fraction(-1.0, 9.0) == pytest.approx(1e-10, rel=CLOSED_FORM)
    assert np.allclose(latent_fraction(np.array([8.0, 9.0, 9.0]), 9.0), [0.1, 1.0, 1.0])
    with pytest.raises(ValueError):
        latent_fraction(np.array([9.0, 10.0]), 9.0)
    assert np.allclose(apply_od_layer(np.array([0.0, 1.0]), 0.1, 0.2), [0.1, 0.3])
    layer_dict = profile_od_layer([0.0, 1.0], [0.1, 0.5]).as_dict()
    assert set(layer_dict) == {
        "baselineOd",
        "scaleOd",
        "sumSquaredErrors",
        "activeConstraint",
        "observationCount",
        "rootMeanSquaredError",
        "equation",
    }


def test_growth_curves_scalar_empty_and_invalid_inputs():
    parameters = {
        "baselineOd": 0.1,
        "amplitudeOd": 1.0,
        "ratePerHour": 0.5,
        "timingHours": 1.0,
    }
    scalar = curve("logistic", 2.0, parameters)
    assert isinstance(scalar, float)
    assert scalar == pytest.approx(0.7224593312, abs=CROSS_PLATFORM_SERIALIZATION)
    empty = curve("logistic", [], parameters)
    assert isinstance(empty, np.ndarray) and empty.size == 0
    with pytest.raises(ValueError):
        curve("logistic", [1.0], {**parameters, "amplitudeOd": 0.0})
    with pytest.raises(ValueError):
        curve("logistic", [1.0], {**parameters, "ratePerHour": 0.0})
    with pytest.raises(ValueError):
        jacobian("nope", [0.0], parameters)
    with pytest.raises(ValueError):
        mean_trajectory_mse("logistic", [], parameters)


def test_regoes_logistic_boundary_and_error_branches():
    drug = DrugParameters("d", 1.0, 1.0, -2.0)
    assert net_growth_rate(0.0, drug, 0.6) == 0.6
    with pytest.raises(ValueError):
        net_growth_rate(-1.0, drug, 0.6)
    steep = DrugParameters("d", 1.0, 2.0, -2.0)
    with pytest.raises(OverflowError):
        net_growth_rate(1e300, steep, 0.6)
    assert net_growth_rate_log_space(1e300, steep, 0.6) == -2.0
    with pytest.raises(ValueError):
        advance_population(1.0, 0.6, -1.0, 10.0)
    assert advance_population(10.0, 0.6, 1.0, 10.0) == 10.0
    with pytest.raises(ValueError):
        advance_population_log_odds(11.0, 0.6, 1.0, 10.0)
    assert advance_population_log_odds(10.0, 0.6, 1.0, 10.0) == 10.0
    assert ode_derivative(1.0, -0.5, 10.0) == -0.5
    assert ode_derivative(10.0, 0.6, 10.0) == 0.0
    with pytest.raises(ValueError):
        Segment(1.0, 1.0, 1.0)
    with pytest.raises(ValueError):
        simulate_piecewise([], [0.0], 1.0, PARAMETERS, drug)
    with pytest.raises(ValueError):
        simulate_piecewise([Segment(1.0, 2.0, 1.0)], [0.0], 1.0, PARAMETERS, drug)
    assert simulate_piecewise([Segment(0.0, 2.0, 1.0)], [], 1.0, PARAMETERS, drug) == []
    rows = simulate_piecewise([Segment(0.0, 2.0, 1.0)], [0.0, 1.0], 1.0, PARAMETERS, None)
    assert rows[0]["netGrowthLog10PerHour"] == pytest.approx(
        PARAMETERS.psi_max_log10_per_h, rel=CLOSED_FORM
    )
    assert rows[0]["netGrowthLog10PerHour"] == pytest.approx(0.43004285, abs=BOUNDARY_ABS)
    assert no_drug_growth_curve([], 1.0, PARAMETERS) == []


def test_curve_meta_degenerate_filtering_and_empty_pool():
    assert _dl_tau_squared(np.array([1.0]), np.array([0.1])) == 0.0
    assert _reml_tau_squared(np.array([1.0]), np.array([0.1])) == 0.0
    assert _reml_tau_squared(
        np.array([1.0, 2.0, 3.0]), np.array([0.01, 0.01, 0.01])
    ) == 1.0
    filtered = random_effects([0.5, None, float("nan")], [0.1, 0.1, 0.1])
    assert filtered["count"] == 1
    assert filtered["estimate"] == 0.5
    assert filtered["method"] == "insufficient_curves"
    empty = random_effects([None, float("nan")], [0.1, 0.1])
    assert empty["count"] == 0 and empty["estimate"] is None
    two = random_effects([0.5, 0.7], [0.01, 0.02])
    assert two["count"] == 2
    assert two["method"] == "dersimonian_laird"
    assert two["betweenCurveVariance"] == pytest.approx(0.005, abs=CLOSED_FORM)
    assert two["remlHksj"]["betweenCurveVariance"] == 0.0
    pooled = pool_curves({}, PARAMETERS)
    assert pooled["curveCount"] == 0
    assert pooled["perCurveMacroRmse"] is None
    assert pooled["heterogeneous"] is False
    info = _curve_information(
        np.array([0.0, 1.0]),
        np.array([0.1, 0.1]),
        PARAMETERS,
        np.array([0.4, 5.0]),
        0.0,
    )
    assert info["covariance"] is None
    assert all(value is None for value in info["standardErrors"].values())


def test_registry_unknown_ids_and_custom_dir():
    with pytest.raises(KeyError) as drug_error:
        PARAMETERS.drug("nope")
    message = str(drug_error.value)
    assert "Unknown drug id" in message
    assert all(drug_id in message for drug_id in PARAMETERS.drugs)
    with pytest.raises(KeyError, match="No registry record nope@1.0.0"):
        load_growth_model_parameters(parameter_set_id="nope")
    custom = load_growth_model_parameters(registry_dir=ROOT / "data" / "registry")
    assert custom.psi_max_log10_per_h == pytest.approx(0.43004285, abs=BOUNDARY_ABS)
