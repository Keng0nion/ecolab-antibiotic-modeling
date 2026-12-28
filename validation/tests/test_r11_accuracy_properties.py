"""R11 property tests for the pure functions in validation/accuracy (B1-B21)."""

import math

import numpy as np
import pytest

from validation.accuracy.bridging_correction import (
    condition_level,
    decompose,
    direction_consistency,
    evaluate,
    is_reliable,
    leave_one_out,
    verdict,
)
from validation.accuracy.builtin_generalisation import (
    curve_number,
    mean_curve as builtin_mean_curve,
    percentile_linear,
    percentile_nearest_rank,
    score,
)
from validation.accuracy.composition_parameter_model import (
    FoldStats,
    best_split,
    build_stats,
    build_tree,
    component_folds,
    condition_folds,
    gbdt_fit,
    gbdt_predict,
    log10_features,
    nn_distance,
    ridge_fit_from_stats,
    ridge_predict,
    round_folds,
    solve,
)
from validation.accuracy.hierarchical_few_curve import (
    clamp,
    covariance_of,
    delta_variance,
    from_standard,
    invert as hfc_invert,
    normal_quantile,
    quadratic,
    standardise,
    to_standard,
)
from validation.accuracy.inventory_rounds import condition_of
from validation.accuracy.k_shot_prediction import (
    cholesky,
    fit,
    gompertz,
    hessian,
    identifiability,
    inverse_from_cholesky,
    logistic,
    nelder_mead,
    positive_definite,
    rmse as kshot_rmse,
    select,
    sse as kshot_sse,
    symmetric_eigenvalues,
)
from validation.accuracy.n0_information import (
    analyse,
    fraction,
    information,
    invert as n0_invert,
    jacobian,
    model_od,
    sse as n0_sse,
)
from validation.accuracy.n0_information_v2 import mean_curve_for
from validation.accuracy.od_range_check import quantile
from validation.accuracy.partial_pooling_n0 import (
    _sd,
    half_split,
    mean_of,
    penalty,
    rmse as pp_rmse,
)
from validation.accuracy.peak_decline import (
    by_peak_band,
    curve_decline,
    summarise as summarise_decline,
)
from validation.accuracy.ridge_profile import sse_at
from validation.accuracy.shape_models import (
    FORMS,
    fit_form,
    mean_curve as shape_mean_curve,
    parameter_starts,
    pooled_rmse,
    sanitize,
    shape,
    union_times,
)
from validation.accuracy.shared_n0 import (
    fit_curve,
    golden_section,
    latent_fraction,
    linear_fit,
    per_curve_residual_rmse,
    profile_interval,
    profile_log10_n0,
    total_sse,
)
from validation.accuracy.sigma_audit import (
    bootstrap_median,
    cross_curve_sd,
    lag_timepoints,
    lag_window,
    read_noise_per_curve,
)
from validation.accuracy.smoothing_vs_shape import (
    choose_bandwidth,
    kernel_predict,
    summarise as summarise_smoothing,
)
from validation.tools.rng import Xoshiro128SS
from validation.tests._tol import (
    CLOSED_FORM,
    COARSE,
    CROSS_PLATFORM_SERIALIZATION,
    NUMERICAL,
    OPTIMIZER,
)


def test_inventory_rounds_condition_of_precedence():
    assert condition_of({"conditionId": "c1"}, {}, "d") == "c1"
    assert condition_of({"mediumId": "m1"}, {}, "d") == "m1"
    assert condition_of({}, {"conditionId": "meta"}, "d") == "meta"
    assert condition_of({}, {}, "d") == "<d>"


def test_od_range_check_quantile_boundaries():
    assert quantile([], 0.5) is None
    values = [1, 2, 3, 4]
    assert quantile(values, 0.0) == 1
    assert quantile(values, 0.5) == 3
    assert quantile(values, 1.0) == 4


def test_peak_decline_curve_and_summaries():
    rising = curve_decline(
        {"unit": "u", "condition": "c", "round": "R", "times": [0, 1, 2], "values": [0.1, 0.2, 0.3]}
    )
    assert rising["rate"] is None
    assert rising["declines"] is False
    falling = curve_decline(
        {"unit": "u", "condition": "c", "round": "R", "times": [0, 1, 2], "values": [0.1, 0.3, 0.2]}
    )
    assert falling["drop"] == pytest.approx(0.1)
    assert falling["rate"] == pytest.approx(0.1)
    assert falling["declines"] is True
    assert summarise_decline([]) == {"curves": 0}
    empty_bands = by_peak_band([])
    assert set(empty_bands) == {"low", "mid", "high"}
    assert all(band["curves"] == 0 for band in empty_bands.values())
    bands = by_peak_band([{"peakOd": value, "declines": False} for value in (0.1, 0.2, 0.3, 0.4)])
    assert [bands[name]["curves"] for name in ("low", "mid", "high")] == [1, 1, 2]


def test_ridge_profile_sse_at_truth():
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    fractions = latent_fraction(times, 0.4, 10.0 ** -4.5)
    curve = {"times": times, "values": [0.08 + 0.25 * value for value in fractions]}
    assert sse_at(curve, 0.4, 4.5) == 0.0


def test_n0_information_fraction_model_and_sse():
    assert fraction(0, 0.4, -2) == pytest.approx(0.01)
    assert fraction(100, 0.4, -2) == pytest.approx(0.9999999999999996)
    with pytest.raises(ValueError):
        fraction(0, 0.4, 0)
    assert model_od(0, [0.4, -2, 0.08, 0.25]) == pytest.approx(0.0825)
    parameters = [0.4, -2.0, 0.08, 0.25]
    points = [(t, model_od(t, parameters)) for t in [0.0, 1.0, 2.0, 3.0, 4.0]]
    assert n0_sse(parameters, points) == 0.0
    matrix = jacobian(points, parameters)
    assert len(matrix) == 5
    assert all(len(row) == 4 for row in matrix)


def test_n0_information_invert_scaling_and_analyse():
    assert n0_invert([[1, 2], [2, 4]]) is None
    assert n0_invert([[1, 0], [0, 1]]) == [[1.0, 0.0], [0.0, 1.0]]
    parameters = [0.4, -2.0, 0.08, 0.25]
    points = [(t, model_od(t, parameters)) for t in [0.0, 1.0, 2.0, 3.0, 4.0]]
    info_sigma = information(points, parameters, 0.01)
    info_2sigma = information(points, parameters, 0.02)
    for i in range(4):
        for j in range(4):
            assert info_2sigma[i][j] == pytest.approx(info_sigma[i][j] / 4.0)
    analysis = analyse(points, parameters, "x")
    assert analysis["psiStandardErrorWithFreeN0"] == pytest.approx(5.1075531209856635)
    assert analysis["psiLog10N0Correlation"] == pytest.approx(0.9909199389922402)
    assert analysis["scenarios"]["0.1"]["reductionFraction"] == pytest.approx(0.8655429066451112)


def test_n0_information_v2_mean_curve_for():
    curves = {"b": {0: 2, 1: 4}, "a": {0: 1, 1: 3}}
    assert mean_curve_for(curves, 1) == [(0.0, 1.0), (1.0, 3.0)]
    assert mean_curve_for({"a": {0: 1}}, 0) == []


def test_builtin_generalisation_curve_number_percentiles_and_score():
    units = ["Curve00025|Round01", "Curve00025", "CurveABC", "curve00025", "Curve|R", "Curve00025x"]
    assert [curve_number(unit) for unit in units] == [25, 25, None, None, None, None]
    values = list(range(1, 11))
    assert percentile_nearest_rank(values, 0.9) == 9
    assert percentile_linear(values, 0.9) == pytest.approx(9.1)
    assert percentile_linear(values, 0.9) == pytest.approx(float(np.percentile(values, 90)))
    curves = {("R1", "u1"): {0.0: 1.0, 1.0: 2.0}, ("R1", "u2"): {0.0: 3.0}}
    assert builtin_mean_curve(curves, [("R1", "u1"), ("R1", "u2")]) == {0.0: 2.0, 1.0: 2.0}
    perfect = score(
        {("R1", "u1"): {0.0: 1.0, 1.0: 2.0}},
        [("R1", "u1")],
        {0.0: 1.0, 1.0: 2.0},
    )
    assert perfect["curves"] == 1
    assert perfect["points"] == 2
    assert perfect["macroRmse"] == 0.0
    assert score({("R1", "u1"): {5.0: 1.0}}, [("R1", "u1")], {0.0: 1.0}) == {"curves": 0}


def test_k_shot_limits_and_sse_invalid():
    assert logistic(0, 0.1, 0.3, 1, 0) == pytest.approx(0.25)
    assert logistic(1000, 0.1, 0.3, 1, 0) == pytest.approx(0.4)
    assert logistic(-1000, 0.1, 0.3, 1, 0) == pytest.approx(0.1)
    assert gompertz(0, 0.1, 0.3, 1, 0) == pytest.approx(0.1 + 0.3 * math.exp(-1.0))
    assert gompertz(1000, 0.1, 0.3, 1, 0) == pytest.approx(0.4)
    assert gompertz(-1000, 0.1, 0.3, 1, 0) == pytest.approx(0.1)
    assert kshot_sse("logistic", [0.1, 0, 1, 0], [(0, 0.1)]) == float("inf")
    assert kshot_sse("logistic", [0.1, 0.3, 1, 0], []) == 0.0


def test_k_shot_nelder_mead_hessian_cholesky():
    objective = lambda p: (p[0] - 1.0) ** 2 + (p[1] + 2.0) ** 2
    point, value, converged = nelder_mead(objective, [0.0, 0.0], [0.5, 0.5])
    assert point == pytest.approx([1.0, -2.0], abs=OPTIMIZER)
    assert value == pytest.approx(0.0, abs=CLOSED_FORM)
    assert converged is True
    point0, value0, converged0 = nelder_mead(
        lambda p: (p[0] - 1.0) ** 2, [0.0], [1.0], max_iterations=0
    )
    assert point0 == [0.0]
    assert value0 == 1.0
    assert converged0 is False
    matrix = hessian(lambda p: 2 * p[0] ** 2 + 3 * p[1] ** 2 + p[0] * p[1], [0.0, 0.0], None)
    assert matrix[0][0] == pytest.approx(4.0)
    assert matrix[0][1] == pytest.approx(1.0)
    assert matrix[1][1] == pytest.approx(6.0)
    low = cholesky([[4, 2], [2, 3]])
    assert low[0][0] == pytest.approx(2.0)
    assert low[1][0] == pytest.approx(1.0)
    assert low[1][1] == pytest.approx(math.sqrt(2.0))
    assert cholesky([[1, 2], [2, 1]]) is None
    assert cholesky([[float("nan"), 0], [0, 1]]) is None
    assert positive_definite([[1, 2], [2, 1]]) is False
    inverse = inverse_from_cholesky(low)
    matrix = [[4.0, 2.0], [2.0, 3.0]]
    product = [
        [sum(matrix[i][k] * inverse[k][j] for k in range(2)) for j in range(2)]
        for i in range(2)
    ]
    for i in range(2):
        for j in range(2):
            assert product[i][j] == pytest.approx(1.0 if i == j else 0.0, abs=CLOSED_FORM)
    assert sorted(symmetric_eigenvalues([[2, 1], [1, 2]])) == pytest.approx([1.0, 3.0])


def test_k_shot_identifiability_scale_invariance_select_rmse():
    assert identifiability([[1, 0], [0, 1]]) == pytest.approx(1.0)
    assert identifiability([[1, 0], [0, 100]]) == pytest.approx(1.0)
    assert identifiability([[1, 2], [2, 1]]) is None
    matrix = [[4.0, 1.0], [1.0, 3.0]]
    scale = [[2.0, 0.0], [0.0, 0.5]]
    scaled = [
        [
            sum(scale[i][k] * matrix[k][l] * scale[l][j] for k in range(2) for l in range(2))
            for j in range(2)
        ]
        for i in range(2)
    ]
    assert identifiability(scaled) == pytest.approx(identifiability(matrix), abs=CLOSED_FORM)
    ids = ["a", "b", "c", "d", "e"]
    assert select(ids, 2, "first") == (["a", "b"], ["c", "d", "e"])
    train, _test = select(ids, 2, "spread")
    assert train == ["b", "d"]
    assert select(ids, 0, "first") == ([], ids)
    assert kshot_rmse({0.0: 1.0, 1.0: 2.0}, {0.0: 1.0, 1.0: 2.0}) == 0.0


def test_k_shot_fit_perfect_logistic():
    points = [(0, 0.1), (1, 0.2), (2, 0.5), (3, 0.8), (4, 0.9)]
    parameters, value, flags = fit("logistic", points)
    assert flags["converged"] is True
    assert flags["precision_assessed"] is True
    assert flags["identified"] is True
    assert flags["condition_number"] == pytest.approx(59.337016024224134)
    assert value < 1e-12
    assert len(parameters) == 4


def test_hierarchical_few_curve_linear_algebra():
    assert hfc_invert([[1, 0], [0, 1]]) == [[1.0, 0.0], [0.0, 1.0]]
    assert quadratic([[2, 0], [0, 3]], [1, 2]) == 14.0
    matrix, mean = covariance_of([[1, 2], [3, 4], [5, 6]])
    assert matrix == [[4.0, 4.0], [4.0, 4.0]]
    assert mean == [3.0, 4.0]
    assert clamp([-1, 0, 10, 50]) == [0, 0.001, 5, 40]
    parameters = [[0.1, 0.2, 0.5, 1.0], [0.3, 0.8, 1.5, 5.0]]
    means, sds = standardise(parameters)
    assert means == pytest.approx([0.2, 0.5, 1.0, 3.0])
    for parameter in parameters:
        assert from_standard(to_standard(parameter, means, sds), means, sds) == pytest.approx(parameter)
    covariance = [[0.01 if i == j else 0.0 for j in range(4)] for i in range(4)]
    base, variances = delta_variance([0.1, 0.3, 1.0, 2.0], [0.0, 1.0, 2.0], covariance)
    assert len(base) == 3
    assert len(variances) == 3
    assert all(math.isfinite(value) and value >= 0.0 for value in variances)
    assert normal_quantile(0.5) == pytest.approx(0.0, abs=CLOSED_FORM)
    assert normal_quantile(0.975) == pytest.approx(1.95996, abs=NUMERICAL)
    assert normal_quantile(0.025) == pytest.approx(-1.95996, abs=NUMERICAL)


def test_partial_pooling_penalty_sd_rmse_half_split_mean_of():
    assert penalty(4, 4, 0.5, 0.1) == 0.0
    assert penalty(5, 4, 0.5, 0.1) == pytest.approx(0.04)
    assert penalty(5, 4, 0.0, 0.1) == 0.0
    assert penalty(5, 4, math.inf, 0.1) == 0.0
    assert _sd([1, 2, 3]) == 1.0
    assert pp_rmse([1, 2], [1, 4]) == pytest.approx(math.sqrt(2.0))
    first, second = half_split({"b": {0: 1}, "a": {0: 2}, "c": {0: 3}})
    assert first == {"a": {0: 2}, "c": {0: 3}}
    assert second == {"b": {0: 1}}
    assert mean_of({"a": {0.0: 1.0, 1.0: 2.0}, "b": {0.0: 3.0}}, [0.0, 1.0]) == [2.0, 2.0]


def test_shared_n0_latent_fraction_linear_fit_golden_section():
    assert latent_fraction([0, 1], 0.4, 0.5) == pytest.approx([0.5, 0.59868766])
    assert latent_fraction([0], 0.4, 0.0) == [0.0]
    assert latent_fraction([0], 0.4, 1.0) == [0.0]
    sse, baseline, scale = linear_fit([0.1, 0.3, 0.5], [0.0, 0.5, 1.0])
    assert sse == pytest.approx(0.0, abs=CLOSED_FORM)
    assert baseline == pytest.approx(0.1)
    assert scale == pytest.approx(0.4)
    sse, baseline, scale = linear_fit([0.1, 0.3, 0.5], [0.2, 0.2, 0.2])
    assert sse == pytest.approx(0.08)
    assert baseline == pytest.approx(0.3)
    assert scale == 0.0
    objective = lambda x: (x - 0.3) ** 2
    argmin, value = golden_section(objective, 0.0, 1.0, 60)
    assert argmin == pytest.approx(0.30000000000002364)
    assert value == pytest.approx(0.0, abs=CLOSED_FORM)
    argmin0, _ = golden_section(objective, 0.0, 1.0, 0)
    assert argmin0 == pytest.approx(0.3819660112501051)


def test_shared_n0_fit_curve_cache_and_profile():
    times = [0, 1, 2, 3, 4]
    fractions = latent_fraction(times, 0.4, 10.0 ** -4.5)
    curve = {"times": times, "values": [0.08 + 0.25 * value for value in fractions]}
    fitted = fit_curve(curve, 4.5)
    assert fitted["psi"] == pytest.approx(0.4001382, abs=NUMERICAL)
    assert fitted["baseline"] == pytest.approx(0.08, abs=NUMERICAL)
    assert fitted["scale"] == pytest.approx(0.2498252, abs=NUMERICAL)
    assert fitted["sse"] == pytest.approx(0.0, abs=CLOSED_FORM)
    cache = {}
    first = total_sse([curve], 4.5, cache)
    assert len(cache) == 1
    assert total_sse([curve], 4.5, cache) == first
    profile = profile_log10_n0([curve])
    assert profile["log10N0"] == pytest.approx(2.5)
    assert profile["sse"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert profile["interiorMinimum"] is True
    assert len(profile["grid"]) == 33
    interval = profile_interval([curve], 4.5, 0.0, 1e-6)
    assert interval["low"] == pytest.approx(-3.5)
    assert interval["high"] == pytest.approx(12.5)
    assert interval["widthDecades"] == pytest.approx(16.0)
    assert per_curve_residual_rmse([curve], [fitted]) == pytest.approx(
        8.186251344396661e-10, rel=COARSE
    )


def test_sigma_audit_lag_window_read_noise_cross_curve_bootstrap():
    assert lag_window([0, 1, 2, 3, 4], [0.1] * 5) == []
    assert lag_window([0, 1, 2, 3, 4], [0.1, 0.2, 0.3, 0.4, 0.5]) == []
    assert lag_window([0, 1, 2, 3], [0.1, 0.101, 0.099, 0.1]) == []
    flat = {"times": [0, 1, 2, 3, 4], "values": [0.1] * 5}
    assert read_noise_per_curve(flat) is None
    noisy = {
        "times": [0, 1, 2, 3, 4, 5],
        "values": [0.1, 0.101, 0.099, 0.101, 0.102, 0.5],
    }
    assert read_noise_per_curve(noisy) == pytest.approx(0.0011401754)
    curves = [
        {"times": [0, 1, 2, 3, 4, 5], "values": [0.1, 0.1, 0.1, 0.1, 0.1, 0.5]}
        for _ in range(3)
    ]
    assert lag_timepoints(curves) == [0, 1, 2, 3, 4]
    two = [
        {"times": [0, 1, 2, 3, 4], "values": [0.1, 0.2, 0.3, 0.4, 0.5]},
        {"times": [0, 1, 2, 3, 4], "values": [0.2, 0.3, 0.4, 0.5, 0.6]},
    ]
    assert cross_curve_sd(two, [0, 1, 2, 3, 4]) == []
    three = two + [{"times": [0, 1, 2, 3, 4], "values": [0.3, 0.4, 0.5, 0.6, 0.7]}]
    rows = cross_curve_sd(three, [0, 1, 2, 3, 4])
    assert len(rows) == 5
    assert all(row["curveCount"] == 3 for row in rows)
    assert bootstrap_median([], Xoshiro128SS(7)) == {
        "median": None,
        "low": None,
        "high": None,
        "resamples": 0,
    }
    first = bootstrap_median([1.0, 2.0, 3.0, 4.0], Xoshiro128SS(7), resamples=100)
    second = bootstrap_median([1.0, 2.0, 3.0, 4.0], Xoshiro128SS(7), resamples=100)
    assert first == second
    assert first["median"] == 2.5
    assert first["low"] == 1.5
    assert first["high"] == 4.0
    assert first["resamples"] == 100


def test_smoothing_vs_shape_kernel_bandwidth_summarise():
    train = [
        {"times": [0, 1], "values": [1.0, 3.0]},
        {"times": [0, 1], "values": [1.1, 2.1]},
    ]
    predicted = kernel_predict(train, [0.0, 0.5, 1.0], 1.0)
    assert predicted == pytest.approx([1.6163110031972185, 1.8, 1.983688996802782])
    empty = kernel_predict([], [1.0], 1.0)
    assert len(empty) == 1 and math.isnan(empty[0])
    k1 = choose_bandwidth(train[:1], [0.0, 0.5, 1.0])
    assert k1 == {
        "bandwidth": 1.0,
        "rule": "k=1: no inner split possible, grid median used",
        "scores": {},
    }
    train3 = [
        {"times": [0, 0.5, 1], "values": [1.0, 2.0, 3.0]},
        {"times": [0, 0.5, 1], "values": [1.1, 2.1, 2.9]},
    ]
    k2 = choose_bandwidth(train3, [0.0, 0.5, 1.0])
    assert k2["bandwidth"] == 0.25
    assert k2["rule"] == "leave-one-training-curve-out"
    rows = [
        {
            "holdoutCurves": 2,
            "methods": {
                "mean": {"rmse": 1.0, "converged": True, "band": {"empiricalCoverage": 1.0}},
                "smooth": {"rmse": 0.5, "converged": True, "band": {"empiricalCoverage": 0.5}},
                "logistic": {"rmse": 0.8, "converged": False, "band": {"empiricalCoverage": 0.0}},
                "richards": {"rmse": 0.4, "converged": True, "band": {"empiricalCoverage": 1.0}},
            },
        },
        {
            "holdoutCurves": 2,
            "methods": {
                "mean": {"rmse": 2.0, "converged": True, "band": {"empiricalCoverage": 0.0}},
                "smooth": {"rmse": 1.5, "converged": False, "band": {"empiricalCoverage": 1.0}},
                "logistic": {"rmse": 1.6, "converged": True, "band": {"empiricalCoverage": 0.5}},
                "richards": {"rmse": 0.8, "converged": True, "band": {"empiricalCoverage": 0.0}},
            },
        },
    ]
    assert summarise_smoothing([]) == {}
    summary = summarise_smoothing(rows)
    baseline = math.sqrt((1.0 ** 2 * 2 + 2.0 ** 2 * 2) / 4)
    expected = {
        "mean": (baseline, 1.0, 0.5),
        "smooth": (math.sqrt((0.5 ** 2 * 2 + 1.5 ** 2 * 2) / 4), 0.5, 0.75),
        "logistic": (math.sqrt((0.8 ** 2 * 2 + 1.6 ** 2 * 2) / 4), 0.5, 0.25),
        "richards": (math.sqrt((0.4 ** 2 * 2 + 0.8 ** 2 * 2) / 4), 1.0, 0.5),
    }
    for name, (rmse_value, converged, coverage) in expected.items():
        assert summary[name]["rmse"] == pytest.approx(rmse_value)
        assert summary[name]["convergedFraction"] == pytest.approx(converged)
        assert summary[name]["coverage"] == pytest.approx(coverage)
        assert summary[name]["gainVsMean"] == pytest.approx((baseline - rmse_value) / baseline)


def test_shape_models_forms_limits_fit_and_helpers():
    assert shape("logistic", {"psi": 0.4, "log10F0": -2.0}, [0, 1000]) == pytest.approx([0.01, 1.0])
    assert shape("logistic", {"psi": 0.4, "log10F0": 0.0}, [0, 1]) is None
    assert shape("gompertz", {"psi": 1.0, "lag": 0.0}, [0, 1000, -10]) == pytest.approx(
        [math.exp(-1.0), 1.0, 0.0]
    )
    assert shape("richards", {"psi": 0.4, "lag": 1.0, "nu": 0.0}, [0, 1, 2]) == pytest.approx(
        shape("gompertz", {"psi": 0.4, "lag": 1.0}, [0, 1, 2])
    )
    richards_one = shape("richards", {"psi": 0.4, "lag": 1.0, "nu": 1.0}, [0, 1, 2])
    assert richards_one == pytest.approx(
        [1.0 / (1.0 + math.exp(-0.4 * (t - 1.0))) for t in [0, 1, 2]]
    )
    baranyi = shape("baranyi-roberts", {"psi": 0.4, "lag": 1.0, "log10N0": 4.0}, [0, 1, 2])
    assert baranyi[0] == pytest.approx(1e-5)
    assert all(0.0 < value < 1.0 for value in baranyi)
    delayed = shape("delayed-logistic", {"psi": 0.4, "log10F0": -2.0, "lag": 1.0}, [0, 0.5, 1, 2])
    assert delayed[:3] == [0.0, 0.0, 0.0]
    assert delayed[3] == pytest.approx(0.014845234446979714)
    with pytest.raises(ValueError):
        shape("nope", {}, [0])
    assert len(parameter_starts(FORMS["logistic"])) == 6
    assert len(parameter_starts(FORMS["richards"])) == 12
    times = [0, 1, 2, 3, 4]
    fractions = shape("logistic", {"psi": 0.4, "log10F0": -2.0}, times)
    values = [0.08 + 0.25 * value for value in fractions]
    fitted = fit_form("logistic", times, values)
    assert fitted["converged"] is True
    assert fitted["sse"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert fitted["parameterCount"] == 4
    assert fitted["parameters"]["psi"] == pytest.approx(0.4, abs=COARSE)
    assert fitted["parameters"]["log10F0"] == pytest.approx(-2.0, abs=COARSE)
    assert fitted["parameters"]["baseline"] == pytest.approx(0.08, abs=COARSE)
    assert fitted["parameters"]["scale"] == pytest.approx(0.25, abs=COARSE)
    curves = [
        {"times": [0, 1], "values": [1.0, 2.0]},
        {"times": [1, 2], "values": [3.0, 4.0]},
    ]
    assert union_times(curves) == [0, 1, 2]
    mean_curves = [
        {"times": [0, 1], "values": [1.0, 2.0]},
        {"times": [0, 1], "values": [3.0, 4.0]},
    ]
    assert shape_mean_curve(mean_curves, [0, 1, 2]) == pytest.approx([2.0, 3.0, 0.0])
    assert math.isnan(pooled_rmse([]))
    assert pooled_rmse([3.0, 4.0]) == pytest.approx(math.sqrt(12.5))
    assert sanitize(
        {
            "a": float("nan"),
            "b": [float("inf"), -float("inf"), 1.5, 2],
            "c": {"d": float("nan")},
        }
    ) == {"a": None, "b": [None, None, 1.5, 2], "c": {"d": None}}


def test_bridging_correction_reliability_loo_direction_verdict_decompose():
    curve = {"r": 0.5, "K": 1.0, "r_info": 0, "K_info": 0}
    assert is_reliable(curve, "r") is True
    assert is_reliable(curve, "K") is True
    assert is_reliable({**curve, "r_info": 1}, "r") is False
    assert is_reliable({**curve, "r": -0.5}, "r") is False
    curves = [
        {"condition": "c", "round": "R1", "r": 1.0, "r_info": 0, "K": 1.0, "K_info": 0},
        {"condition": "c", "round": "R1", "r": 3.0, "r_info": 0, "K": 1.0, "K_info": 0},
        {"condition": "c", "round": "R1", "r": 100.0, "r_info": 1, "K": 1.0, "K_info": 0},
    ]
    assert condition_level(curves, "r", "mean") == {("c", "R1"): 2.0}
    assert condition_level(curves, "r", "median") == {("c", "R1"): 2.0}
    pairs = [("c1", 1.0, 1.1), ("c2", 1.0, 1.2), ("c3", 1.0, 1.3)]
    loo = leave_one_out(pairs, "additive")
    assert loo["available"] is True
    assert loo["baselineRmse"] == pytest.approx(0.21602468994692867)
    assert loo["correctedRmse"] == pytest.approx(0.12247448713915893)
    assert loo["relativeDrop"] == pytest.approx(0.43305329048615904)
    assert len(loo["predictions"]) == 3
    short = leave_one_out(pairs[:2], "additive")
    assert short == {
        "available": False,
        "reason": "only 2 bridges; leave-one-out needs at least 3",
    }
    direction = direction_consistency([("c1", 1.0, 1.2), ("c2", 1.0, 0.8), ("c3", 1.0, 1.0)])
    assert direction["positive"] == 1
    assert direction["negative"] == 1
    assert direction["zero"] == 1
    assert direction["majorityDirection"] == "increase"
    assert direction["fraction"] == pytest.approx(1.0 / 3.0)
    assert direction["meanShift"] == pytest.approx(0.0)
    assert direction["sdShift"] == pytest.approx(0.2)
    evaluated = evaluate(pairs, "x")
    assert evaluated["selectedForm"] == "additive"
    assert evaluated["selected"]["baselineRmse"] == pytest.approx(0.21602468994692867)
    assert evaluated["selected"]["correctedRmse"] == pytest.approx(0.12247448713915893)
    assert evaluated["selected"]["relativeDrop"] == pytest.approx(0.43305329048615904)
    both = verdict({"selected": {"relativeDrop": 0.2}, "direction": {"fraction": 0.9}})
    assert both["passes"] is True
    assert both["outcome"] == "both criteria met: H1 holds on this round pair, in-pool"
    amplitude_only = verdict({"selected": {"relativeDrop": 0.2}, "direction": {"fraction": 0.5}})
    assert amplitude_only["passes"] is False
    assert amplitude_only["outcome"] == (
        "amplitude met, direction not met: offset exists but is medium-specific"
    )
    direction_only = verdict({"selected": {"relativeDrop": 0.1}, "direction": {"fraction": 0.9}})
    assert direction_only["passes"] is False
    assert direction_only["outcome"] == (
        "direction met, amplitude not met: consistent but too small to be useful"
    )
    neither = verdict({"selected": {"relativeDrop": 0.1}, "direction": {"fraction": 0.5}})
    assert neither["passes"] is False
    assert neither["outcome"] == "neither criterion met: H1 fails on this round pair"
    assert verdict({"selected": None}) == {"passes": False, "reason": "no form could be fitted"}
    assert decompose({}) == {"available": False}
    entry = {
        "postHocNoiseFloor": {"typicalShiftStandardError": 0.1},
        "direction": {"sdShift": 0.2, "meanShift": 0.5},
        "observedBridgeCount": 4,
        "selected": {"correctedRmse": 0.15},
    }
    decomposed = decompose(entry)
    assert decomposed["available"] is True
    assert decomposed["noiseVarianceShare"] == pytest.approx(0.25)
    assert decomposed["tStatisticOfMeanShift"] == pytest.approx(10.0)
    assert decomposed["excessSdOfShift"] == pytest.approx(math.sqrt(0.03))
    assert decomposed["correctedResidualExcessSd"] == pytest.approx(math.sqrt(0.0125))


def test_composition_parameter_model_linear_algebra_folds_gbdt():
    assert log10_features([1, 0, -1, 100]) == [0.0, -7.0, -7.0, 2.0]
    assert solve([[2, 1], [1, 3]], [5, 10]) == pytest.approx([1.0, 3.0])
    total = build_stats([[5.0, 6.0], [1.0, 2.0]], [3.0, 4.0], 2)
    part = build_stats([[1.0, 2.0]], [4.0], 2)
    remainder = total.subtract(part)
    assert isinstance(remainder, FoldStats)
    assert remainder.n == 1
    assert remainder.sum_y == 3.0
    assert remainder.gram == [[25.0, 30.0], [30.0, 36.0]]
    stats = build_stats([[0.0], [1.0], [2.0], [3.0]], [1.0, 2.0, 3.0, 4.0], 1)
    model_zero = ridge_fit_from_stats(stats, 0.0)
    assert [ridge_predict(model_zero, [x]) for x in [0.0, 1.0, 2.0, 3.0]] == pytest.approx(
        [1.0, 2.0, 3.0, 4.0]
    )
    model_large = ridge_fit_from_stats(stats, 1e12)
    assert [ridge_predict(model_large, [x]) for x in [0.0, 1.0, 2.0, 3.0]] == pytest.approx(
        [2.5, 2.5, 2.5, 2.5], abs=CROSS_PLATFORM_SERIALIZATION
    )
    assert best_split([1.0, 2.0], [[0, 1]], [[0.0], [1.0]], [0, 1], [0], bytearray([1, 1])) is None
    assert build_tree(
        [[0.0], [1.0]], [1.0, 3.0], [[0, 1]], [0, 1], [0], 0, bytearray([1, 1])
    ) == {"leaf": 2.0}
    x = [[float(i), float(i % 2)] for i in range(8)]
    y = [float(i + 1) for i in range(8)]
    model = gbdt_fit(x, y)
    assert len(model["trees"]) == 150
    assert sum(model["importance"]) == pytest.approx(221.05261602461408)
    assert gbdt_predict(model, x[0]) == pytest.approx(1.0011477531807107)
    folds = condition_folds(["c1", "c2", "c3", "c4", "c5"], {})
    assert len(folds) == 5
    assert [name for name, _, _ in folds] == ["fold0", "fold1", "fold2", "fold3", "fold4"]
    assert sorted(index for _, _, test in folds for index in test) == [0, 1, 2, 3, 4]
    assert round_folds(["R1", "R2", "R1"]) == [("R1", [1], [0, 2]), ("R2", [0, 2], [1])]
    component_fold_list, keep = component_folds(
        ["c1", "c2", "c3"], {"A": ["c1"], "B": ["c2"]}, ["A", "B"], True
    )
    assert component_fold_list == [("A", [1, 2], [0]), ("B", [0, 2], [1])]
    assert keep == {"A": [1], "B": [0]}
    assert nn_distance([[0.0, 0.0], [1.0, 1.0]], [[0.0, 0.0], [2.0, 2.0]]) == pytest.approx(
        [0.0, 1.0]
    )
