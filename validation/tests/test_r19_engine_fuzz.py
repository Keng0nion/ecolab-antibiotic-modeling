"""Seeded property/fuzz tests for the two-stage Regoes engine (R19).

Every random draw uses a fixed seed so the suite is deterministic.  The tests
assert invariants (bounds, monotonicity, scale invariance, finite values,
strict JSON serialisation, determinism) rather than single hard-coded outputs.
Inputs that expose known defects on main are recorded in docs/R19-optimization.md
and are not asserted as expected behaviour here.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest
from scipy.special import digamma, polygamma
from scipy.stats import chi2 as chi2_dist

from validation.models.two_stage_regoes import (
    H,
    L,
    METHODS,
    NAMES,
    SIGN,
    _algebraic_starts,
    _covariance,
    _diagnostics,
    _f_cdf,
    _f_ppf,
    _full_starts,
    _hc3_factors,
    _heterogeneity,
    _hksj_factor,
    _is_left_censored,
    _robust_factors,
    _stage_one_summary,
    _trigamma_inverse,
    _variance_trend,
    _winsorized_moments,
    analyze,
    fit_f_dist,
    fit_f_dist_robustly,
    fit_two_stage,
    model_jac,
    predict,
    predict_params,
    profile_f_statistics,
    stage_one,
    tobit_slope,
    weights,
)
from validation.tests._tol import (
    CLOSED_FORM,
    COARSE,
    CROSS_PLATFORM_SERIALIZATION,
    MACHINE_EPS_ABS,
    NUMERICAL,
    OPTIMIZER,
    OPTIMIZER_STRICT,
    OPTIMIZER_TIGHT,
    STATISTICAL,
    TIGHT,
)


def _json_ok(value) -> str:
    text = json.dumps(value, allow_nan=False, sort_keys=True)
    json.loads(text)
    return text


def _assert_inf_approx(actual, expected, rel=CROSS_PLATFORM_SERIALIZATION, abs_tol=CLOSED_FORM):
    if math.isinf(expected):
        assert math.isinf(actual) and actual > 0
    else:
        assert actual == pytest.approx(expected, rel=rel, abs=abs_tol)


def _assert_array_inf_approx(actual, expected, rel=CROSS_PLATFORM_SERIALIZATION, abs_tol=CLOSED_FORM):
    actual = np.asarray(actual, float)
    expected = np.asarray(expected, float)
    assert actual.shape == expected.shape
    inf_mask = np.isinf(expected)
    assert np.all(np.isinf(actual[inf_mask]) & (actual[inf_mask] > 0))
    finite = ~inf_mask
    assert np.allclose(actual[finite], expected[finite], rtol=rel, atol=abs_tol)


def _rows_from_truth(
    truth,
    concentrations,
    times,
    *,
    seed=0,
    noise=0.05,
    y_offset=2.0,
    censoring=None,
):
    rng = np.random.default_rng(seed)
    rows = []
    for group, concentration in enumerate(concentrations):
        slope = float(predict_params(np.array([concentration]), truth)[0])
        for time_h in times:
            y = y_offset + slope * float(time_h) + rng.normal(0.0, noise)
            row = {
                "group": str(group),
                "concentration_mg_l": repr(float(concentration)),
                "time_h": repr(float(time_h)),
                "log10_cfu_ml": repr(float(y)),
                "censoring": "none",
            }
            if censoring is not None:
                row["censoring"] = censoring(group, time_h, y)
            rows.append(row)
    return rows


def _groups_from_rows(rows, censoring="ols"):
    return stage_one(rows, censoring=censoring)


def _fit_inputs(seed=0, n=6, noise=0.05):
    rng = np.random.default_rng(seed)
    truth = np.log([4.0, 0.05, 6.0, 1.5])
    concentrations = np.geomspace(0.05, 8.0, n)
    rows = _rows_from_truth(truth, concentrations, [0.0, 1.0, 2.0, 3.0], seed=seed, noise=noise)
    groups = stage_one(rows)
    c = np.array([g["concentration"] for g in groups], float)
    y = np.array([g["slope"] for g in groups], float)
    w = np.ones(n)
    return truth, rows, groups, c, y, w


# --------------------------------------------------------------------------- #
# Model, Jacobian and scale invariance
# --------------------------------------------------------------------------- #


def test_r19_predict_monotone_bounded_and_scale_invariant():
    rng = np.random.default_rng(20261225)
    for _ in range(8):
        z = rng.uniform(L, H)
        a, b = float(np.exp(z[0])), float(-np.exp(z[1]))
        c = np.concatenate([[0.0], np.geomspace(1e-6, 1e100, 9)])
        values = predict(c, z)
        assert np.isfinite(values).all()
        assert np.all(values <= a + 1e-9)
        assert np.all(values >= b - 1e-9)
        assert np.all(np.diff(values) <= 1e-9)
        assert values[0] == pytest.approx(a, rel=CLOSED_FORM)
        assert values[-1] == pytest.approx(b, abs=OPTIMIZER)
        # Concentration unit change shifts zMIC only.
        shifted = predict(10.0 * c, z + np.array([0.0, 0.0, 0.0, math.log(10.0)]))
        assert np.max(np.abs(shifted - values)) < 1e-9
        # predict_params agrees with predict on the natural scale.
        theta = np.exp(z) * SIGN
        assert np.max(np.abs(predict_params(c, theta) - values)) < 1e-9


def test_r19_model_jacobian_matches_finite_differences():
    rng = np.random.default_rng(7)
    for _ in range(6):
        z = rng.uniform(L, H)
        c = np.concatenate([[0.0], np.geomspace(1e-5, 1e5, 7)])
        analytic = model_jac(c, z)
        assert analytic.shape == (len(c), 4)
        assert np.isfinite(analytic).all()
        eps = 1e-6
        numeric = np.column_stack(
            [
                (predict(c, z + eps * np.eye(4)[j]) - predict(c, z - eps * np.eye(4)[j]))
                / (2.0 * eps)
                for j in range(4)
            ]
        )
        assert np.max(np.abs(analytic - numeric)) < 1e-5


# --------------------------------------------------------------------------- #
# Tobit stage one
# --------------------------------------------------------------------------- #


def test_r19_tobit_uncensored_matches_ols_and_all_censored_unbounded():
    rng = np.random.default_rng(11)
    for _ in range(5):
        n = int(rng.integers(3, 9))
        t = np.sort(rng.uniform(0.0, 8.0, n))
        if np.unique(t).size < 2:
            t[-1] = t[0] + 1.0
        y = 2.0 - 0.7 * t + rng.normal(0.0, 0.2, n)
        fit = tobit_slope(t, y, [False] * n)
        tc = t - t.mean()
        sxx = float(tc @ tc)
        slope = float(tc @ y / sxx)
        resid = y - y.mean() - slope * tc
        s2 = float(resid @ resid / (n - 2))
        assert fit["status"] == "ols"
        assert fit["slope"] == pytest.approx(slope, rel=CLOSED_FORM)
        assert fit["se"] == pytest.approx(math.sqrt(s2 / sxx), rel=CLOSED_FORM)
        assert fit["residual_variance"] == pytest.approx(s2, rel=CLOSED_FORM)
        assert fit["df"] == n - 2 and fit["n"] == n and fit["n_censored"] == 0
        assert fit["log_sigma"] == pytest.approx(0.5 * math.log(s2), rel=CLOSED_FORM)

    t = np.array([0.0, 1.0, 2.0, 3.0])
    all_censored = tobit_slope(t, np.full(4, 1.5), [True] * 4)
    assert all_censored["status"] == "unbounded"
    assert all_censored["slope"] is None and all_censored["se"] is None
    assert all_censored["n_censored"] == 4


def test_r19_tobit_random_censoring_invariants_and_invalid_inputs():
    rng = np.random.default_rng(13)
    for _ in range(6):
        n = int(rng.integers(4, 9))
        t = np.sort(rng.uniform(0.0, 8.0, n))
        if np.unique(t).size < 2:
            t[-1] = t[0] + 1.0
        y = 2.0 - 0.6 * t + rng.normal(0.0, 0.15, n)
        cens = rng.random(n) < 0.4
        cens[-1] = False  # keep a finite MLE
        if not cens.any():
            cens[0] = True
        fit = tobit_slope(t, y, cens)
        assert fit["status"] in {"tobit", "tobit_maxiter", "tobit_singular"}
        assert fit["slope"] is not None and math.isfinite(fit["slope"])
        assert fit["residual_variance"] is not None and fit["residual_variance"] > 0
        assert fit["df"] == n - 2 and fit["n"] == n
        assert fit["n_censored"] == int(cens.sum())
        if fit["se"] is not None:
            assert math.isfinite(fit["se"]) and fit["se"] > 0
        if fit["log_sigma"] is not None:
            assert math.isfinite(fit["log_sigma"])
        # Shifting y and the detection limit leaves the slope unchanged.
        shifted = tobit_slope(t, y + 10.0, cens, lod=np.where(cens, y + 10.0, 0.0))
        assert shifted["slope"] == pytest.approx(fit["slope"], rel=STATISTICAL, abs=STATISTICAL)
        # Permuting rows leaves the fit unchanged.
        order = rng.permutation(n)
        permuted = tobit_slope(t[order], y[order], cens[order])
        assert permuted["slope"] == pytest.approx(fit["slope"], rel=STATISTICAL, abs=STATISTICAL)

    with pytest.raises(ValueError):
        tobit_slope([0.0, 1.0], [1.0, 2.0], [False, False])
    with pytest.raises(ValueError):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0], [False, False, False])
    with pytest.raises(ValueError):
        tobit_slope([0.0, 1.0, 2.0], [1.0, float("nan"), 2.0], [False, False, False])
    with pytest.raises(ValueError):
        tobit_slope([1.0, 1.0, 1.0], [1.0, 2.0, 3.0], [False, False, False])
    with pytest.raises(ValueError):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], [0, 2, 0])
    with pytest.raises(ValueError):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], [False, True, False], lod=[0.0, float("nan"), 0.0])


# --------------------------------------------------------------------------- #
# Stage one OLS / Tobit
# --------------------------------------------------------------------------- #


def test_r19_stage_one_ols_random_trajectories():
    rng = np.random.default_rng(17)
    for seed in range(3):
        n = int(rng.integers(5, 9))
        m = int(rng.integers(3, 7))
        concentrations = np.geomspace(0.05, 8.0, n)
        times = np.arange(m, dtype=float)
        truth = np.log([4.0, 0.05, 6.0, 1.5])
        rows = _rows_from_truth(truth, concentrations, times, seed=seed, noise=0.08)
        groups = stage_one(rows)
        assert len(groups) == n
        for group in groups:
            t = times
            y = np.array([float(r["log10_cfu_ml"]) for r in rows if r["group"] == group["group"]])
            tc = t - t.mean()
            sxx = float(tc @ tc)
            slope = float(tc @ y / sxx)
            resid = y - y.mean() - slope * tc
            sse = float(resid @ resid)
            variance = (sse / (m - 2)) / sxx
            assert group["slope"] == pytest.approx(slope, rel=TIGHT, abs=CLOSED_FORM)
            assert group["sxx"] == pytest.approx(sxx, rel=CLOSED_FORM)
            assert group["residual_variance"] == pytest.approx(sse / (m - 2), rel=TIGHT)
            assert group["variance"] == pytest.approx(variance, rel=TIGHT)
            assert group["df"] == m - 2
            assert math.isfinite(group["hc3_variance"]) and group["hc3_variance"] >= 0
            if variance > 0:
                assert group["hc3_ratio"] == pytest.approx(group["hc3_variance"] / variance, rel=TIGHT)
            assert isinstance(group["repeated_minimum"], bool)
            assert group["minimum_count"] >= 1
            if m >= 4:
                assert group["curvature_t"] is None or math.isfinite(group["curvature_t"])
                assert group["curvature_p"] is None or 0.0 <= group["curvature_p"] <= 1.0
            else:
                assert group["curvature_t"] is None and group["curvature_p"] is None
            if sse > 0:
                assert math.isfinite(group["lag1_autocorrelation"])
                assert math.isfinite(group["durbin_watson"])


def test_r19_stage_one_tobit_and_unbounded_handling():
    concentrations = np.geomspace(0.05, 8.0, 6)
    times = [0.0, 1.0, 2.0, 3.0]
    truth = np.log([4.0, 0.05, 6.0, 1.5])

    def censor(group, time_h, y):
        return "left" if (int(group) % 2 == 0 and time_h >= 2.0) else "none"

    rows = _rows_from_truth(truth, concentrations, times, seed=21, noise=0.08, censoring=censor)
    groups = stage_one(rows, censoring="tobit")
    assert len(groups) == 6
    for group in groups:
        assert group["status"] in {"ols", "tobit", "tobit_maxiter", "tobit_singular"}
        assert math.isfinite(group["slope"])
        assert group["variance"] > 0 and math.isfinite(group["variance"])
        assert group["df"] == 2
        expected_censored = sum(
            1 for r in rows if r["group"] == group["group"] and r["censoring"] == "left"
        )
        assert group["n_censored"] == expected_censored

    all_censored = [dict(r) for r in rows]
    for row in all_censored:
        if row["group"] == "0":
            row["censoring"] = "left"
    with pytest.raises(ValueError, match="no finite Tobit MLE"):
        stage_one(all_censored, censoring="tobit")
    dropped = stage_one(all_censored, censoring="tobit", on_unbounded="drop")
    assert len(dropped) == 5
    assert "0" not in {g["group"] for g in dropped}

    with pytest.raises(ValueError):
        stage_one(rows, censoring="nope")
    with pytest.raises(ValueError):
        stage_one(rows, censoring="tobit", on_unbounded="nope")
    with pytest.raises(ValueError):
        stage_one([dict(r, censoring="left") for r in rows], censoring="ols")
    with pytest.raises(ValueError):
        stage_one([dict(r, concentration_mg_l="-1") for r in rows])
    with pytest.raises(ValueError):
        stage_one([dict(r, time_h="nan") for r in rows])


# --------------------------------------------------------------------------- #
# F distribution / trigamma helpers
# --------------------------------------------------------------------------- #


def test_r19_trigamma_inverse_and_f_distribution_helpers():
    for x in np.geomspace(1e-6, 1e8, 12):
        y = _trigamma_inverse(float(x))
        assert math.isfinite(y) and y > 0
        residual = float(polygamma(1, y))
        rtol = 1e-6 if x <= 1e7 else 1e-4
        assert residual == pytest.approx(float(x), rel=rtol)
    for bad in (0.0, -1.0, float("nan"), float("inf")):
        assert _trigamma_inverse(bad) == float("inf")

    for p in (0.05, 0.5, 0.95):
        for d1 in (1.0, 5.0, 20.0):
            for d2 in (1.0, 5.0, 50.0, float("inf")):
                q = float(_f_ppf(p, d1, d2))
                assert math.isfinite(q) and q > 0
                assert float(_f_cdf(q, d1, d2)) == pytest.approx(p, rel=OPTIMIZER, abs=CROSS_PLATFORM_SERIALIZATION)
            assert float(_f_ppf(p, d1, float("inf"))) == pytest.approx(
                float(chi2_dist.ppf(p, d1) / d1), rel=CLOSED_FORM
            )


def test_r19_fit_f_dist_and_robust_properties():
    rng = np.random.default_rng(23)
    for _ in range(6):
        n = int(rng.integers(4, 12))
        var = np.exp(rng.normal(0.0, 0.6, n)) * 0.01
        df1 = rng.integers(3, 20, n).astype(float)
        s0, d0 = fit_f_dist(var, df1)
        assert math.isfinite(s0) and s0 > 0
        assert d0 == float("inf") or (math.isfinite(d0) and d0 > 0)
        robust = fit_f_dist_robustly(var, df1)
        assert math.isfinite(robust["scale"]) and robust["scale"] > 0
        assert robust["df2"] == float("inf") or (math.isfinite(robust["df2"]) and robust["df2"] > 0)
        shrunk = np.asarray(robust["df2_shrunk"], float)
        assert shrunk.shape == (n,)
        assert np.all(np.isfinite(shrunk) | np.isinf(shrunk)) and np.all(shrunk > 0)
        tail = np.asarray(robust["tail_p_value"], float)
        pout = np.asarray(robust["prob_outlier"], float)
        assert np.all((tail >= 0.0) & (tail <= 1.0))
        assert np.all((pout >= 0.0) & (pout <= 1.0))

    constant = np.full(6, 0.25)
    s0, d0 = fit_f_dist(constant, np.full(6, 5.0))
    assert s0 == pytest.approx(0.25, rel=CLOSED_FORM)
    assert d0 == float("inf")
    assert fit_f_dist(np.array([1.0, 3.0]), np.array([5.0, 5.0])) == (2.0, float("inf"))
    pair = fit_f_dist_robustly(np.array([0.01, 0.02]), np.array([5.0, 5.0]))
    assert math.isfinite(pair["scale"]) and pair["scale"] > 0
    assert pair["df2"] > 0

    for df1 in (2.0, 5.0, 20.0):
        for df2 in (5.0, 10.0, float("inf")):
            mean, var = _winsorized_moments(df1, df2, (0.05, 0.1))
            assert math.isfinite(mean) and math.isfinite(var) and var >= 0


# --------------------------------------------------------------------------- #
# Weights, starts and stage-two fit
# --------------------------------------------------------------------------- #


def test_r19_weights_methods_scale_and_validation():
    _, _, groups, _, _, _ = _fit_inputs(seed=29, n=7)
    n = len(groups)
    for method in METHODS:
        w, lam = weights(groups, method)
        assert np.asarray(w).shape == (n,)
        assert np.isfinite(w).all() and np.all(w > 0)
        assert 0.0 <= lam <= 1.0
        scaled_groups = [dict(g, variance=g["variance"] * 4.0) for g in groups]
        w2, lam2 = weights(scaled_groups, method)
        assert lam2 == pytest.approx(lam, rel=TIGHT, abs=CLOSED_FORM)
        if method == "OLS":
            assert np.allclose(w, 1.0) and lam == 0.0
            assert np.allclose(w2, 1.0)
        else:
            assert np.allclose(w2, w / 2.0, rtol=OPTIMIZER_STRICT, atol=CLOSED_FORM)
        if method == "WLS":
            assert lam == 0.0
        if method == "fixed":
            assert lam == 0.5

    with pytest.raises(ValueError, match="Unknown method"):
        weights(groups, "bogus")
    zero = [dict(g, variance=0.0) for g in groups]
    for method in ("WLS", "fixed", "adaptive", "adaptive-eb"):
        with pytest.raises(ValueError, match="Positive estimated variances"):
            weights(zero, method)
    assert np.allclose(weights(zero, "OLS")[0], 1.0)


def test_r19_fit_two_stage_and_starts_properties():
    truth, _, _, c, y, w = _fit_inputs(seed=31, n=6)
    z_true = np.log(np.abs(np.exp(truth) * SIGN))
    fit = fit_two_stage(c, y, w, seed=5)
    assert fit is not None
    assert np.asarray(fit["z"]).shape == (4,)
    assert np.isfinite(fit["z"]).all()
    assert np.all(fit["z"] >= L - 1e-9) and np.all(fit["z"] <= H + 1e-9)
    assert math.isfinite(fit["sse"]) and fit["sse"] >= 0
    assert isinstance(fit["success"], bool)
    assert math.isfinite(fit["optimality"]) and fit["nfev"] > 0
    assert np.asarray(fit["jacobian"]).shape == (len(c), 4)
    assert np.asarray(fit["fun"]).shape == (len(c),)
    assert np.isfinite(fit["jacobian"]).all() and np.isfinite(fit["fun"]).all()
    truth_sse = float(np.sum((w * (predict(c, z_true) - y)) ** 2))
    with_truth_start = fit_two_stage(c, y, w, starts=[z_true])
    assert with_truth_start is not None
    assert with_truth_start["sse"] <= truth_sse + 1e-9
    again = fit_two_stage(c, y, w, seed=5)
    assert np.array_equal(fit["z"], again["z"])
    assert fit["sse"] == again["sse"]
    payload = {
        "z": fit["z"].tolist(),
        "sse": fit["sse"],
        "success": fit["success"],
        "optimality": fit["optimality"],
        "nfev": fit["nfev"],
        "jacobian": fit["jacobian"].tolist(),
        "fun": fit["fun"].tolist(),
    }
    _json_ok(payload)

    starts = _algebraic_starts(c, y, w)
    assert 1 <= len(starts) <= 8
    for z in starts:
        assert np.asarray(z).shape == (4,)
        assert np.isfinite(z).all()
        assert np.all(z >= L - 1e-9) and np.all(z <= H + 1e-9)
    full_a = _full_starts(5, 6, c, y, w)
    full_b = _full_starts(5, 6, c, y, w)
    assert len(full_a) == len(full_b) == 6 + 2 + len(starts)
    for za, zb in zip(full_a, full_b):
        assert np.array_equal(za, zb)
        assert np.isfinite(za).all()
        assert np.all(za >= L - 1e-9) and np.all(za <= H + 1e-9)
    assert not all(np.array_equal(a, b) for a, b in zip(full_a, _full_starts(6, 6, c, y, w)))


# --------------------------------------------------------------------------- #
# analyze: methods, JSON, intervals, determinism, Tobit
# --------------------------------------------------------------------------- #


def test_r19_analyze_methods_json_intervals_and_determinism():
    truth = np.log([4.0, 0.05, 6.0, 1.5])
    concentrations = np.geomspace(0.05, 8.0, 5)
    rows = _rows_from_truth(truth, concentrations, [0.0, 1.0, 2.0], seed=37, noise=0.05)
    results = {}
    for method in METHODS:
        result = analyze(rows, method=method, seed=11, grid=5, max_restart=0)
        results[method] = result
        assert result["status"] in {"GRID_CONSISTENT", "EXACT_FIT", "NOT_ASSESSED"}
        _json_ok(result)
        assert result["method"] == method
        assert set(result["parameters"]) == set(NAMES)
        assert len(result["weights"]) == 5
        assert all(math.isfinite(v) and v > 0 for v in result["weights"])
        assert "hc3_profile_intervals" not in result
        assert "hc3_thresholds" not in result
        assert "stage_one_censoring" not in result
        if method == "adaptive-eb":
            assert "prior_df" in result and "prior_variance" in result
            assert "prior_df_group" in result and "outlier_probability" in result and "robust_eb" in result
        else:
            assert "prior_df" not in result and "prior_variance" not in result
            assert "prior_df_group" not in result and "outlier_probability" not in result and "robust_eb" not in result
        w_expected, lam_expected = weights(result["groups"], method)
        assert np.allclose(result["weights"], np.asarray(w_expected) ** 2, rtol=TIGHT, atol=MACHINE_EPS_ABS)
        assert result["shrinkage"] == pytest.approx(lam_expected, rel=TIGHT, abs=MACHINE_EPS_ABS)
        assert result["initial_sse"] >= result["sse"] - 1e-12
        assert result["residual_df"] == 1
        assert result["restarts"] >= 0
        assert len(result["cycles"]) == result["restarts"] + 1
        assert result["cycles"][-1]["sse"] == pytest.approx(result["sse"], rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
        for name in NAMES:
            low, high = result["bounds"][name]
            assert low <= result["parameters"][name] <= high
            assert isinstance(result["boundary"][name], bool)
        if "box_constrained" in result:
            assert set(result["box_constrained"]) <= set(NAMES)
            assert all(v in {"lower", "upper"} for v in result["box_constrained"].values())
        c_groups = np.array([g["concentration"] for g in result["groups"]])
        y_groups = np.array([g["slope"] for g in result["groups"]])
        z_fit = np.log(np.abs(np.array([result["parameters"][name] for name in NAMES])))
        sse_check = float(np.sum(np.asarray(result["weights"]) * (predict(c_groups, z_fit) - y_groups) ** 2))
        assert result["sse"] == pytest.approx(sse_check, rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        if result["status"] == "GRID_CONSISTENT":
            assert set(result["profile_intervals"]) == set(NAMES)
            assert set(result["robust_profile_intervals"]) == set(NAMES)
            assert set(result["familywise_profile_intervals"]) == set(NAMES)
            assert set(result["profiles"]) == set(NAMES)
            marginal = result["delta_nll_threshold"]
            assert math.isfinite(marginal) and marginal > 0
            for name in NAMES:
                interval = result["profile_intervals"][name]
                assert interval["low"] <= interval["high"]
                assert interval["low"] <= result["parameters"][name] <= interval["high"]
                assert isinstance(interval["low_at_bound"], bool)
                assert isinstance(interval["high_at_bound"], bool)
                assert interval["threshold"] == pytest.approx(marginal, rel=CLOSED_FORM)
                assert interval["delta_nll_low"] <= marginal + 1e-4
                assert interval["delta_nll_high"] <= marginal + 1e-4
                if not interval["low_at_bound"]:
                    assert interval["delta_nll_low"] == pytest.approx(marginal, rel=COARSE, abs=STATISTICAL)
                if not interval["high_at_bound"]:
                    assert interval["delta_nll_high"] == pytest.approx(marginal, rel=COARSE, abs=STATISTICAL)
                robust = result["robust_profile_intervals"][name]
                assert robust["low"] <= interval["low"] + 1e-9
                assert robust["high"] >= interval["high"] - 1e-9
                assert robust["threshold"] >= marginal - 1e-12
                for label in ("scheffe", "bonferroni"):
                    fw = result["familywise_profile_intervals"][name][label]
                    assert fw["low"] <= interval["low"] + 1e-9
                    assert fw["high"] >= interval["high"] - 1e-9
                    assert fw["threshold"] >= marginal - 1e-12
                points = result["profiles"][name]
                assert points
                assert all(points[i]["value"] <= points[i + 1]["value"] for i in range(len(points) - 1))
                for point in points:
                    if point["delta_nll"] is None:
                        assert point["sse"] is None and point["grid_compatible"] is None
                    else:
                        assert point["sse"] is not None and point["sse"] >= 0
                        assert point["delta_nll"] >= 0
                        assert point["grid_compatible"] == (point["delta_nll"] <= marginal + 1e-12)
                assert any(
                    abs(point["value"] - result["parameters"][name]) <= 1e-9
                    and point["delta_nll"] is not None
                    and point["delta_nll"] <= 1e-9
                    for point in points
                )
            assert result["familywise_thresholds"]["bonferroni"] >= marginal
            assert result["familywise_thresholds"]["scheffe"] >= marginal
            inference = result["inference"]
            assert inference["jacobian_rank"] in {0, 1, 2, 3, 4}
            assert inference["kkt_violation"] >= 0
            assert len(inference["leverage"]) == 5
            assert len(inference["studentized_residuals"]) == 5
            assert all(v is None or math.isfinite(v) for v in inference["studentized_residuals"])
            cov_matrix = np.asarray(inference["covariance"], float)
            assert cov_matrix.shape == (4, 4)
            assert np.allclose(cov_matrix, cov_matrix.T, rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
            corr_matrix = np.asarray(inference["correlation_matrix"], float)
            assert corr_matrix.shape == (4, 4)
            assert np.allclose(corr_matrix, corr_matrix.T, rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
            assert all(corr_matrix[j, j] == pytest.approx(1.0 if inference["standard_errors_log"][NAMES[j]] > 0 else 0.0, abs=CLOSED_FORM) for j in range(4))
            assert set(inference["standard_errors_log"]) == set(NAMES)
            assert set(inference["standard_errors"]) == set(NAMES)
            assert len(inference["correlations"]) == 6
            assert set(inference["hc3_factors"]) == set(NAMES)
            assert inference["hksj_factor"] == inference["mhk_factor"]
            assert inference["jacobian_condition_number"] is None or inference["jacobian_condition_number"] >= 1.0
            for name in NAMES:
                assert inference["robust_standard_errors"][name] >= inference["standard_errors"][name] - 1e-12
                hc3_se = inference["hc3_standard_errors"][name]
                assert hc3_se is None or hc3_se >= inference["standard_errors"][name] - 1e-12
            diagnostics = result["diagnostics"]
            assert diagnostics["residual_standard_error"] >= 0
            assert diagnostics["effective_sample_size"] > 0
            assert diagnostics["effective_sample_size"] <= 5 + 1e-9
            assert diagnostics["weight_ratio"] >= 1.0
            assert diagnostics["lack_of_fit"]["status"] in {"not_assessable", "assessed"}
            assert diagnostics["influence"]["status"] in {"assessed", "partial", "not_assessable"}
            assert diagnostics["influence"]["n_refit"] >= 1
            assert diagnostics["variance_trend"]["n"] == 5
            for entry in diagnostics["influence"]["flagged"]:
                assert 0 <= entry["index"] < 5
                assert entry["group"] == result["groups"][entry["index"]]["group"]
                assert math.isfinite(entry["cooks_distance"]) and entry["cooks_distance"] >= 0
                assert math.isfinite(entry["max_abs_dfb"]) and entry["max_abs_dfb"] >= 0
            heterogeneity = result["heterogeneity"]
            assert heterogeneity["q_statistic"] == pytest.approx(result["sse"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
            assert heterogeneity["df"] == 1
            assert 0.0 <= heterogeneity["i_squared"] <= 1.0
            assert heterogeneity["tau2_dl"] >= 0 and heterogeneity["tau2_reml"] >= 0
            assert heterogeneity["tau2_dl_denominator"] >= 0
            assert 0.0 <= heterogeneity["p_value"] <= 1.0
            expected_i2 = max(0.0, (result["sse"] - 1.0) / result["sse"]) if result["sse"] > 0 else 0.0
            assert heterogeneity["i_squared"] == pytest.approx(expected_i2, rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
            assert heterogeneity["p_value"] == pytest.approx(float(chi2_dist.sf(result["sse"], 1)), rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
            if heterogeneity["tau2_dl_denominator"] > 0:
                expected_tau = max(0.0, (result["sse"] - 1.0) / heterogeneity["tau2_dl_denominator"])
                assert heterogeneity["tau2_dl"] == pytest.approx(expected_tau, rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
            assert result["stage_one_diagnostics"]["groups"] == 5

    again = analyze(rows, method="OLS", seed=11, grid=5, max_restart=0)
    assert _json_ok(again) == _json_ok(results["OLS"])


def test_r19_analyze_tobit_and_invalid_inputs():
    truth = np.log([4.0, 0.05, 6.0, 1.5])
    concentrations = np.geomspace(0.05, 8.0, 6)
    rows = _rows_from_truth(
        truth,
        concentrations,
        [0.0, 1.0, 2.0, 3.0],
        seed=41,
        noise=0.06,
        censoring=lambda group, time_h, y: "left" if (int(group) % 3 == 0 and time_h >= 2.0) else "none",
    )
    result = analyze(rows, method="OLS", censoring="tobit", seed=11, grid=5, max_restart=0)
    assert result["stage_one_censoring"] == "tobit"
    assert result["status"] in {"GRID_CONSISTENT", "EXACT_FIT", "NOT_ASSESSED"}
    _json_ok(result)
    assert sum(g["n_censored"] for g in result["groups"]) == sum(
        1 for r in rows if r["censoring"] == "left"
    )
    assert result["residual_df"] == 2
    assert result["stage_one_diagnostics"]["groups"] == 6
    assert result["diagnostics"]["variance_trend"]["n"] == 6
    expected_censored = {
        str(group): sum(1 for r in rows if r["group"] == str(group) and r["censoring"] == "left")
        for group in range(6)
    }
    for group in result["groups"]:
        assert group["status"] in {"ols", "tobit", "tobit_maxiter", "tobit_singular"}
        assert group["n_censored"] == expected_censored[group["group"]]
    for name in NAMES:
        low, high = result["bounds"][name]
        assert low <= result["parameters"][name] <= high
    if result["status"] == "GRID_CONSISTENT":
        for name in NAMES:
            interval = result["profile_intervals"][name]
            assert interval["low"] <= result["parameters"][name] <= interval["high"]

    all_censored = [dict(r) for r in rows]
    for row in all_censored:
        if row["group"] == "0":
            row["censoring"] = "left"
    with pytest.raises(ValueError, match="no finite Tobit MLE"):
        analyze(all_censored, method="OLS", censoring="tobit", grid=5, max_restart=0)
    plain = _rows_from_truth(truth, concentrations, [0.0, 1.0, 2.0, 3.0], seed=41, noise=0.06)
    with pytest.raises(ValueError, match="Unknown method"):
        analyze(plain, method="nope")
    with pytest.raises(ValueError, match="censoring must be"):
        analyze(plain, censoring="nope")
    with pytest.raises(ValueError):
        analyze(plain, censoring="tobit", on_unbounded="nope")
    with pytest.raises(ValueError):
        analyze([dict(r, censoring="maybe") for r in plain], censoring="tobit")
    with pytest.raises(KeyError):
        analyze([{k: v for k, v in r.items() if k != "censoring"} for r in plain])
    with pytest.raises(ValueError):
        analyze([])


# --------------------------------------------------------------------------- #
# Inference / diagnostics helpers
# --------------------------------------------------------------------------- #


def test_r19_inference_and_diagnostics_helpers():
    _, _, groups, c, y, w = _fit_inputs(seed=43, n=6)
    fit = fit_two_stage(c, y, w, seed=5)
    assert fit is not None
    z_best = fit["z"]
    sse_best = fit["sse"]

    f_zero, ok_zero = profile_f_statistics(c, y, w, z_best, sse_best, z_best)
    assert np.asarray(f_zero).shape == (4,)
    assert np.all(ok_zero)
    assert np.all(np.isfinite(f_zero)) and np.all(f_zero >= 0)
    assert np.max(np.abs(f_zero)) < 1e-6
    f_shift, ok_shift = profile_f_statistics(c, y, w, z_best, sse_best, z_best + 0.1)
    assert np.asarray(f_shift).shape == (4,)
    assert np.all(np.isfinite(f_shift)) and np.all(f_shift >= 0)
    assert ok_shift.dtype == bool
    assert np.all(ok_shift)
    assert np.all(f_shift >= f_zero - 1e-9)
    assert np.all(f_shift > 0)
    f_bounds, ok_bounds = profile_f_statistics(
        c, y, w, z_best, sse_best, np.array([L[0], H[1], L[2], H[3]])
    )
    assert np.asarray(f_bounds).shape == (4,)
    assert np.all(np.isfinite(f_bounds) | np.isinf(f_bounds))
    assert np.all(f_bounds >= 0)
    assert ok_bounds.dtype == bool

    cov = _covariance(c, y, w, z_best, sse_best)
    assert np.asarray(cov["cov_z"]).shape == (4, 4)
    assert np.isfinite(cov["cov_z"]).all()
    assert np.all(cov["se_z"] >= 0) and np.all(cov["se_theta"] >= 0)
    assert np.asarray(cov["corr"]).shape == (4, 4)
    for j in range(4):
        expected = 1.0 if cov["se_z"][j] > 0 else 0.0
        assert cov["corr"][j, j] == pytest.approx(expected, abs=CLOSED_FORM)
    assert cov["rank"] in {0, 1, 2, 3, 4}
    assert cov["condition_number"] >= 0 or cov["condition_number"] == float("inf")
    assert cov["jacobian_norm"] >= 0
    assert np.asarray(cov["leverage"]).shape == (len(c),)
    assert np.isfinite(cov["leverage"]).all()
    assert np.asarray(cov["studentized_residuals"]).shape == (len(c),)
    assert np.isfinite(cov["studentized_residuals"]).all()

    het = _heterogeneity(c, y, w, z_best, sse_best, len(c) - 4)
    assert het["q_statistic"] == pytest.approx(sse_best, rel=CLOSED_FORM)
    assert het["df"] == len(c) - 4
    assert 0.0 <= het["p_value"] <= 1.0
    assert 0.0 <= het["i_squared"] <= 1.0
    assert het["tau2_dl"] >= 0 and het["tau2_reml"] >= 0
    assert het["tau2_dl_denominator"] >= 0
    expected_i2 = max(0.0, (sse_best - (len(c) - 4)) / sse_best) if sse_best > 0 else 0.0
    assert het["i_squared"] == pytest.approx(expected_i2, rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
    assert het["p_value"] == pytest.approx(float(chi2_dist.sf(sse_best, len(c) - 4)), rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
    if het["tau2_dl_denominator"] > 0:
        expected_tau = max(0.0, (sse_best - (len(c) - 4)) / het["tau2_dl_denominator"])
        assert het["tau2_dl"] == pytest.approx(expected_tau, rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
    het0 = _heterogeneity(c, y, w, z_best, sse_best, 0)
    assert het0["df"] == 0 and het0["p_value"] is None
    assert het0["i_squared"] == pytest.approx(1.0, rel=CLOSED_FORM)
    assert het0["tau2_dl"] >= 0 and het0["tau2_reml"] >= 0
    if het0["tau2_dl_denominator"] > 0:
        assert het0["tau2_dl"] == pytest.approx(sse_best / het0["tau2_dl_denominator"], rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
    _json_ok(het)

    diag = _diagnostics(c, y, w, z_best, sse_best, cov["se_theta"], group_keys=[g["group"] for g in groups])
    assert math.isfinite(diag["r_squared"])
    assert diag["adjusted_r_squared"] is None or math.isfinite(diag["adjusted_r_squared"])
    assert diag["residual_standard_error"] >= 0
    assert math.isfinite(diag["log_likelihood"])
    assert math.isfinite(diag["aic"]) and math.isfinite(diag["bic"])
    assert diag["aicc"] is None or math.isfinite(diag["aicc"])
    assert diag["lack_of_fit"]["status"] in {"not_assessable", "assessed"}
    assert diag["influence"]["status"] in {"assessed", "partial", "not_assessable"}
    assert diag["effective_sample_size"] > 0
    assert diag["weight_ratio"] >= 1.0
    _json_ok(diag)

    trend = _variance_trend(groups, predict(c, z_best))
    assert trend["n"] == len(groups)
    if "log_concentration" in trend:
        assert -1.0 <= trend["log_concentration"]["spearman_rho"] <= 1.0
        assert 0.0 <= trend["log_concentration"]["p_value"] <= 1.0
    if "absolute_fitted_slope" in trend:
        assert -1.0 <= trend["absolute_fitted_slope"]["spearman_rho"] <= 1.0
        assert 0.0 <= trend["absolute_fitted_slope"]["p_value"] <= 1.0
    _json_ok(trend)

    summary = _stage_one_summary(groups)
    assert summary["groups"] == len(groups)
    assert summary["n_curvature_flags"] >= 0
    assert summary["n_repeated_minimum"] >= 0
    assert isinstance(summary["repeated_minimum_groups"], list)
    assert isinstance(summary["note"], str)
    _json_ok(summary)


def test_r19_left_censoring_flag_parsing():
    for flag in ("left", "censored", "lod", "1", "true", "yes", "LEFT"):
        assert _is_left_censored({"censoring": flag}) is True
    for flag in ("", "none", "0", "false", "no"):
        assert _is_left_censored({"censoring": flag}) is False
    assert _is_left_censored({"censoring": "none", "censored": "1"}) is True
    assert _is_left_censored({"censoring": "none", "censored": "0"}) is False
    with pytest.raises(ValueError):
        _is_left_censored({"censoring": "maybe"})
    with pytest.raises(ValueError):
        _is_left_censored({"censoring": "none", "censored": "2"})

def test_r19_stage_one_and_fit_large_n_m():
    n, m = 30, 60
    truth = np.log([4.0, 0.05, 6.0, 1.5])
    concentrations = np.geomspace(0.05, 8.0, n)
    times = np.arange(m, dtype=float)
    rows = _rows_from_truth(truth, concentrations, times, seed=47, noise=0.05)
    groups = stage_one(rows)
    assert len(groups) == n
    assert all(g["df"] == m - 2 for g in groups)
    assert all(math.isfinite(g["slope"]) and math.isfinite(g["variance"]) for g in groups)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    w = np.ones(n)
    fit = fit_two_stage(c, y, w, seed=5)
    assert fit is not None and fit["success"] is True
    assert math.isfinite(fit["sse"]) and fit["sse"] >= 0
    assert np.isfinite(fit["z"]).all()
    z_true = np.log(np.abs(np.exp(truth) * SIGN))
    truth_sse = float(np.sum((w * (predict(c, z_true) - y)) ** 2))
    assert fit["sse"] <= truth_sse + 1e-9
    _json_ok({"z": fit["z"].tolist(), "sse": fit["sse"]})
    for method in METHODS:
        w_m, lam_m = weights(groups, method)
        assert np.isfinite(w_m).all() and np.all(w_m > 0)
        assert 0.0 <= lam_m <= 1.0


def test_r19_analyze_extreme_concentrations_and_exact_fit():
    truth = np.log([4.0, 0.05, 6.0, 1.5])
    concentrations = [0.0, 1e-12, 1e-6, 1e6, 1e12]
    rows = _rows_from_truth(truth, concentrations, [0.0, 1.0, 2.0], seed=53, noise=0.05)
    result = analyze(rows, method="OLS", seed=11, grid=5, max_restart=0)
    assert result["status"] in {"GRID_CONSISTENT", "EXACT_FIT", "NOT_ASSESSED"}
    _json_ok(result)
    assert all(math.isfinite(v) for v in result["parameters"].values())
    assert all(math.isfinite(v) and v > 0 for v in result["weights"])
    assert result["residual_df"] == 1
    assert result["initial_sse"] >= result["sse"] - 1e-12
    assert [g["concentration"] for g in result["groups"]] == pytest.approx(concentrations)
    for name in NAMES:
        low, high = result["bounds"][name]
        assert low <= result["parameters"][name] <= high
    if result["status"] == "GRID_CONSISTENT":
        for name in NAMES:
            interval = result["profile_intervals"][name]
            assert interval["low"] <= interval["high"]
            assert interval["low"] <= result["parameters"][name] <= interval["high"]
    exact_rows = _rows_from_truth(
        truth, np.geomspace(0.05, 8.0, 5), [0.0, 1.0, 2.0], seed=59, noise=0.0
    )
    exact = analyze(exact_rows, method="OLS", seed=11, grid=5, max_restart=0)
    assert exact["status"] == "EXACT_FIT"
    assert exact["sse"] <= 1e-20
    assert exact["initial_sse"] >= exact["sse"] - 1e-12
    assert exact["residual_df"] == 1
    assert exact["profiles"] == {}
    assert exact["profile_intervals"] == {}
    assert exact["robust_profile_intervals"] == {}
    assert exact["familywise_profile_intervals"] == {}
    assert exact["familywise_thresholds"] is None
    assert exact["heterogeneity"] is None
    for name in NAMES:
        low, high = exact["bounds"][name]
        assert low <= exact["parameters"][name] <= high
        assert isinstance(exact["boundary"][name], bool)
    _json_ok(exact)


# --------------------------------------------------------------------------- #
# Additional seeded property/fuzz coverage (R19-C)
# --------------------------------------------------------------------------- #


def test_r19_trigamma_and_f_distribution_random_roundtrip():
    rng = np.random.default_rng(20261226)
    xs = np.geomspace(1e-12, 1e12, 25)
    ys = np.array([_trigamma_inverse(float(x)) for x in xs])
    assert np.all(np.isfinite(ys)) and np.all(ys > 0)
    assert np.all(np.diff(ys) < 0)
    for x, y in zip(xs, ys):
        assert float(polygamma(1, y)) == pytest.approx(float(x), rel=OPTIMIZER)
    for _ in range(10):
        p = float(rng.uniform(0.01, 0.99))
        d1 = float(rng.uniform(0.5, 50.0))
        d2 = float(rng.choice([rng.uniform(0.5, 100.0), np.inf]))
        q = float(_f_ppf(p, d1, d2))
        assert math.isfinite(q) and q > 0
        assert float(_f_cdf(q, d1, d2)) == pytest.approx(p, rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert float(_f_cdf(0.0, d1, d2)) == 0.0
        assert float(_f_cdf(float("inf"), d1, d2)) == 1.0
        q_lo = float(_f_ppf(p * 0.5, d1, d2))
        q_hi = float(_f_ppf(min(p * 1.5, 0.999), d1, d2))
        assert q_lo < q < q_hi
    for d1 in (1.0, 5.0, 20.0):
        assert float(_f_ppf(0.95, d1, 1e13)) == pytest.approx(
            float(_f_ppf(0.95, d1, float("inf"))), rel=CLOSED_FORM
        )
        assert float(_f_cdf(2.0, d1, 1e13)) == pytest.approx(
            float(_f_cdf(2.0, d1, float("inf"))), rel=CLOSED_FORM
        )


def test_r19_winsorized_moments_random_analytic_oracle():
    rng = np.random.default_rng(20261227)
    for _ in range(8):
        d1 = float(rng.uniform(1.0, 30.0))
        d2 = float(rng.choice([rng.uniform(1.0, 50.0), np.inf]))
        mean, var = _winsorized_moments(d1, d2, (1e-6, 1e-6))
        if math.isinf(d2):
            expected_mean = float(digamma(d1 / 2.0) - math.log(d1 / 2.0))
            expected_var = float(polygamma(1, d1 / 2.0))
        else:
            expected_mean = float(digamma(d1 / 2.0) - digamma(d2 / 2.0) + math.log(d2 / d1))
            expected_var = float(polygamma(1, d1 / 2.0) + polygamma(1, d2 / 2.0))
        assert mean == pytest.approx(expected_mean, abs=NUMERICAL)
        assert var == pytest.approx(expected_var, rel=STATISTICAL, abs=OPTIMIZER)
        wmean, wvar = _winsorized_moments(d1, d2, (0.05, 0.1))
        assert math.isfinite(wmean) and math.isfinite(wvar) and wvar >= 0
        assert wvar <= expected_var + 1e-9
    inf_moments = _winsorized_moments(5.0, float("inf"), (0.05, 0.1))
    big_moments = _winsorized_moments(5.0, 1e13, (0.05, 0.1))
    assert big_moments[0] == pytest.approx(inf_moments[0], rel=CLOSED_FORM, abs=CLOSED_FORM)
    assert big_moments[1] == pytest.approx(inf_moments[1], rel=CLOSED_FORM, abs=CLOSED_FORM)


def test_r19_fit_f_dist_scale_permutation_and_masks():
    rng = np.random.default_rng(20261228)
    for _ in range(3):
        n = int(rng.integers(4, 12))
        var = np.exp(rng.normal(0.0, 0.6, n)) * 0.01
        df1 = rng.integers(3, 20, n).astype(float)
        s0, d0 = fit_f_dist(var, df1)
        perm = rng.permutation(n)
        inv = np.argsort(perm)
        sp, dp = fit_f_dist(var[perm], df1[perm])
        _assert_inf_approx(sp, s0, rel=CLOSED_FORM)
        _assert_inf_approx(dp, d0, rel=CROSS_PLATFORM_SERIALIZATION)
        robust = fit_f_dist_robustly(var, df1)
        robust_p = fit_f_dist_robustly(var[perm], df1[perm])
        _assert_inf_approx(robust_p["scale"], robust["scale"], rel=CLOSED_FORM)
        _assert_inf_approx(robust_p["df2"], robust["df2"], rel=CROSS_PLATFORM_SERIALIZATION)
        _assert_inf_approx(robust_p["df2_outlier"], robust["df2_outlier"], rel=CROSS_PLATFORM_SERIALIZATION)
        _assert_array_inf_approx(robust_p["df2_shrunk"][inv], robust["df2_shrunk"], rel=CROSS_PLATFORM_SERIALIZATION)
        assert np.allclose(robust_p["tail_p_value"][inv], robust["tail_p_value"], rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
        assert np.allclose(robust_p["prob_outlier"][inv], robust["prob_outlier"], rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
        for k in (0.01, 100.0):
            sk, dk = fit_f_dist(k * var, df1)
            _assert_inf_approx(sk, k * s0, rel=CROSS_PLATFORM_SERIALIZATION)
            _assert_inf_approx(dk, d0, rel=CROSS_PLATFORM_SERIALIZATION)
            robust_k = fit_f_dist_robustly(k * var, df1)
            _assert_inf_approx(robust_k["scale"], k * robust["scale"], rel=CROSS_PLATFORM_SERIALIZATION)
            _assert_inf_approx(robust_k["df2"], robust["df2"], rel=CROSS_PLATFORM_SERIALIZATION)
            _assert_inf_approx(robust_k["df2_outlier"], robust["df2_outlier"], rel=CROSS_PLATFORM_SERIALIZATION)
            _assert_array_inf_approx(robust_k["df2_shrunk"], robust["df2_shrunk"], rel=CROSS_PLATFORM_SERIALIZATION)
            assert np.allclose(robust_k["tail_p_value"], robust["tail_p_value"], rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
            assert np.allclose(robust_k["prob_outlier"], robust["prob_outlier"], rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
    assert fit_f_dist(np.array([2.5]), np.array([5.0])) == (2.5, float("inf"))
    assert fit_f_dist(np.array([1.0, 3.0]), np.array([5.0, 5.0])) == (2.0, float("inf"))
    pair = fit_f_dist_robustly(np.array([0.01, 0.02]), np.array([5.0, 5.0]))
    assert pair["scale"] == pytest.approx(0.015, rel=CLOSED_FORM)
    assert pair["df2"] == float("inf")
    assert np.array_equal(pair["df2_shrunk"], np.full(2, float("inf")))
    assert np.array_equal(pair["tail_p_value"], np.ones(2))
    assert np.array_equal(pair["prob_outlier"], np.zeros(2))
    assert pair["df2_outlier"] == float("inf")
    var5 = np.array([0.01, 0.02, 0.03, 0.04, 0.05])
    df5 = np.full(5, 5.0)
    nonrobust = fit_f_dist(var5, df5)
    robust_small = fit_f_dist_robustly(var5, df5, winsor_tail_p=(0.01, 0.01))
    assert robust_small["scale"] == pytest.approx(nonrobust[0], rel=CLOSED_FORM)
    _assert_inf_approx(robust_small["df2"], nonrobust[1], rel=CLOSED_FORM)
    assert np.array_equal(robust_small["tail_p_value"], np.ones(5))
    assert np.array_equal(robust_small["prob_outlier"], np.zeros(5))
    scalar = fit_f_dist_robustly(var5, 5.0)
    array = fit_f_dist_robustly(var5, df5)
    assert scalar["scale"] == pytest.approx(array["scale"], rel=CLOSED_FORM)
    _assert_inf_approx(scalar["df2"], array["df2"], rel=CLOSED_FORM)
    one = fit_f_dist_robustly(var5, np.array([5.0]))
    assert one["scale"] == pytest.approx(array["scale"], rel=CLOSED_FORM)
    mixed = np.array([0.01, 0.0, 0.03, np.nan, 0.05, -1.0])
    df_mixed = np.full(6, 5.0)
    ok = np.isfinite(mixed) & (mixed > 0)
    good = fit_f_dist_robustly(mixed[ok], df_mixed[ok])
    masked = fit_f_dist_robustly(mixed, df_mixed)
    assert masked["scale"] == pytest.approx(good["scale"], rel=CLOSED_FORM)
    _assert_inf_approx(masked["df2"], good["df2"], rel=CLOSED_FORM)
    assert np.allclose(masked["df2_shrunk"][ok], good["df2_shrunk"], rtol=CLOSED_FORM, atol=MACHINE_EPS_ABS)
    assert np.allclose(masked["df2_shrunk"][~ok], good["df2"], rtol=CLOSED_FORM, atol=MACHINE_EPS_ABS)


def test_r19_weights_permutation_closed_forms_and_invalid():
    rng = np.random.default_rng(20261229)
    for _ in range(3):
        n = int(rng.integers(5, 11))
        v = np.exp(rng.normal(0.0, 0.5, n)) * 0.01
        df = rng.integers(3, 10, n).astype(float)
        sxx = np.exp(rng.normal(0.0, 0.3, n))
        groups = [dict(variance=float(vv), df=float(dd), sxx=float(ss)) for vv, dd, ss in zip(v, df, sxx)]
        perm = rng.permutation(n)
        for method in METHODS:
            w, lam = weights(groups, method)
            wp, lamp = weights([groups[i] for i in perm], method)
            assert np.asarray(w).shape == (n,)
            assert np.isfinite(w).all() and np.all(w > 0)
            assert 0.0 <= lam <= 1.0
            assert np.allclose(wp, w[perm], rtol=TIGHT, atol=CLOSED_FORM)
            assert lamp == pytest.approx(lam, rel=TIGHT, abs=CLOSED_FORM)
            k = float(rng.choice([0.01, 100.0]))
            scaled = [dict(g, variance=g["variance"] * k) for g in groups]
            wk, lamk = weights(scaled, method)
            assert lamk == pytest.approx(lam, rel=TIGHT, abs=CLOSED_FORM)
            if method == "OLS":
                assert np.allclose(w, 1.0) and lam == 0.0
                assert np.allclose(wk, 1.0)
            else:
                assert np.allclose(wk, w / math.sqrt(k), rtol=OPTIMIZER_STRICT, atol=CLOSED_FORM)
        w_wls, lam_wls = weights(groups, "WLS")
        assert lam_wls == 0.0
        assert np.allclose(w_wls, 1.0 / np.sqrt(v), rtol=CLOSED_FORM, atol=MACHINE_EPS_ABS)
        w_fixed, lam_fixed = weights(groups, "fixed")
        assert lam_fixed == 0.5
        assert np.allclose(w_fixed, 1.0 / np.sqrt(0.5 * v + 0.5 * v.mean()), rtol=CLOSED_FORM, atol=MACHINE_EPS_ABS)
        w_adaptive, lam_adaptive = weights(groups, "adaptive")
        d = float(np.sum((v - v.mean()) ** 2))
        noise = float(np.sum(2.0 * v * v / (df + 2.0)))
        expected_lam = float(np.clip((1.0 - 1.0 / n) * noise / d, 0.0, 1.0)) if d > 0 else 1.0
        assert lam_adaptive == pytest.approx(expected_lam, rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
        assert np.allclose(
            w_adaptive,
            1.0 / np.sqrt((1.0 - expected_lam) * v + expected_lam * v.mean()),
            rtol=CLOSED_FORM,
            atol=MACHINE_EPS_ABS,
        )
    base = [dict(variance=1.0, df=5.0, sxx=1.0) for _ in range(5)]
    for bad in (-1.0, float("nan"), float("inf")):
        bad_groups = [dict(g, variance=bad) for g in base]
        for method in ("WLS", "fixed", "adaptive", "adaptive-eb"):
            with pytest.raises(ValueError, match="Positive estimated variances"):
                weights(bad_groups, method)
        assert np.allclose(weights(bad_groups, "OLS")[0], 1.0)
    with pytest.raises(KeyError):
        weights([{"variance": 1.0}], "OLS")
    with pytest.raises(KeyError):
        weights([{"df": 5.0}], "OLS")


def test_r19_algebraic_starts_and_full_starts_invariances():
    rng = np.random.default_rng(20261230)
    theta = np.array([2.0, 0.2, 2.0, 1.0])
    z = np.log(np.abs(theta))
    c = np.geomspace(0.05, 8.0, 6)
    y = predict(c, z) + rng.normal(0.0, 0.02, 6)
    w = rng.uniform(0.5, 2.0, 6)
    starts = _algebraic_starts(c, y, w)
    assert 1 <= len(starts) <= 8
    for s in starts:
        assert np.asarray(s).shape == (4,)
        assert np.isfinite(s).all()
        assert np.all(s >= L - 1e-9) and np.all(s <= H + 1e-9)
    for k in (0.01, 100.0):
        scaled_w = _algebraic_starts(c, y, k * w)
        assert len(scaled_w) == len(starts)
        for a, b in zip(starts, scaled_w):
            assert np.allclose(a, b, rtol=TIGHT, atol=CLOSED_FORM)
    perm = rng.permutation(6)
    permuted = _algebraic_starts(c[perm], y[perm], w[perm])
    assert len(permuted) == len(starts)
    for a, b in zip(starts, permuted):
        assert np.allclose(a, b, rtol=TIGHT, atol=CLOSED_FORM)
    k = 2.0
    scaled_c = _algebraic_starts(k * c, y, w)
    assert len(scaled_c) == len(starts)
    shift = np.array([0.0, 0.0, 0.0, math.log(k)])
    for a, b in zip(starts, scaled_c):
        assert np.allclose(a + shift, b, rtol=TIGHT, atol=CLOSED_FORM)
    s = 0.5
    scaled_y = _algebraic_starts(c, s * y, w)
    assert len(scaled_y) == len(starts)
    y_shift = np.array([math.log(s), math.log(s), 0.0, 0.0])
    for a, b in zip(starts, scaled_y):
        assert np.allclose(a + y_shift, b, rtol=TIGHT, atol=CLOSED_FORM)
    with_zero = _algebraic_starts(np.r_[0.0, c], np.r_[y[0], y], np.r_[w[0], w])
    assert 1 <= len(with_zero) <= 8
    for s0 in with_zero:
        assert np.isfinite(s0).all()
        assert np.all(s0 >= L - 1e-9) and np.all(s0 <= H + 1e-9)
    for n_starts in (0, 1, 2, 20):
        a = _full_starts(5, n_starts)
        b = _full_starts(5, n_starts)
        assert len(a) == max(n_starts, 2) + 2
        assert len(a) == len(b)
        for za, zb in zip(a, b):
            assert np.array_equal(za, zb)
            assert np.isfinite(za).all()
            assert np.all(za >= L - 1e-9) and np.all(za <= H + 1e-9)
    assert all(np.array_equal(a, b) for a, b in zip(_full_starts(5), _full_starts(2 ** 32 + 5)))
    assert all(np.array_equal(a, b) for a, b in zip(_full_starts(-1), _full_starts(2 ** 32 - 1)))
    with_data = _full_starts(5, 6, c, y, w)
    assert len(with_data) == 6 + 2 + len(starts)


def test_r19_tobit_scalar_lod_scaling_and_shape_contracts():
    t = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([2.0, 1.5, 1.0, 0.2])
    cens = np.array([False, False, True, True])
    fit = tobit_slope(t, y, cens)
    assert fit["status"] in {"tobit", "tobit_maxiter", "tobit_singular"}
    assert fit["slope"] is not None and math.isfinite(fit["slope"])
    explicit = tobit_slope(t, y, cens, lod=np.where(cens, y, 0.0))
    for key in ("slope", "se", "residual_variance", "log_sigma", "status", "n_censored", "df", "n"):
        if fit[key] is None:
            assert explicit[key] is None
        elif isinstance(fit[key], float):
            assert explicit[key] == pytest.approx(fit[key], rel=TIGHT, abs=CLOSED_FORM)
        else:
            assert explicit[key] == fit[key]
    float_cens = tobit_slope(t, y, cens.astype(float))
    assert float_cens["slope"] == pytest.approx(fit["slope"], rel=TIGHT, abs=CLOSED_FORM)
    assert float_cens["status"] == fit["status"]
    scaled = tobit_slope(2.0 * t, 3.0 * y, cens, lod=np.where(cens, 3.0 * y, 0.0))
    assert scaled["slope"] == pytest.approx(1.5 * fit["slope"], rel=COARSE, abs=STATISTICAL)
    if fit["se"] is not None and scaled["se"] is not None:
        assert scaled["se"] == pytest.approx(1.5 * fit["se"], rel=COARSE, abs=STATISTICAL)
    assert scaled["residual_variance"] == pytest.approx(9.0 * fit["residual_variance"], rel=COARSE, abs=OPTIMIZER)
    if fit["log_sigma"] is not None and scaled["log_sigma"] is not None:
        assert scaled["log_sigma"] == pytest.approx(
            fit["log_sigma"] + math.log(3.0), rel=COARSE, abs=STATISTICAL
        )
    y0 = np.array([2.0, 1.0, 0.0, 0.0])
    scalar = tobit_slope(t, y0, cens, lod=0.0)
    vector = tobit_slope(t, y0, cens, lod=np.zeros(4))
    assert scalar["slope"] == pytest.approx(vector["slope"], rel=TIGHT, abs=CLOSED_FORM)
    assert scalar["status"] == vector["status"]
    unbounded = tobit_slope(t, y, [False, True, True, True])
    assert unbounded["status"] == "unbounded"
    assert unbounded["slope"] is None and unbounded["se"] is None
    with pytest.raises(ValueError):
        tobit_slope(t.reshape(2, 2), y, cens)
    with pytest.raises(ValueError):
        tobit_slope(t, y.reshape(2, 2), cens)
    with pytest.raises(ValueError):
        tobit_slope(t, y, cens.reshape(2, 2))
    with pytest.raises(ValueError):
        tobit_slope(t, y, [False, True])
    with pytest.raises(ValueError):
        tobit_slope(t, y, cens, lod=np.zeros((2, 2)))
    with pytest.raises(ValueError):
        tobit_slope([], [], [])
    with pytest.raises(ValueError):
        tobit_slope(t, y, ["no", "no", "yes", "yes"])
    with pytest.raises(ValueError):
        tobit_slope(t, y, cens, lod=float("nan"))


def test_r19_stage_one_scale_permutation_and_contracts():
    rng = np.random.default_rng(20270104)
    n, m = 6, 5
    c = np.geomspace(0.05, 8.0, n)
    times = np.arange(m, dtype=float)
    rows = []
    for group, concentration in enumerate(c):
        for time_h in times:
            y = 2.0 - 0.5 * concentration * time_h + 0.1 * time_h ** 2 + rng.normal(0.0, 0.05)
            rows.append(
                {
                    "group": str(group),
                    "concentration_mg_l": repr(float(concentration)),
                    "time_h": repr(float(time_h)),
                    "log10_cfu_ml": repr(float(y)),
                    "censoring": "none",
                }
            )
    base = {g["group"]: g for g in stage_one(rows)}
    perm = rng.permutation(len(rows))
    permuted = {g["group"]: g for g in stage_one([rows[i] for i in perm])}
    for key in ("slope", "variance", "sxx", "residual_variance", "hc3_variance", "hc3_ratio", "curvature_t", "curvature_p"):
        for group in base:
            assert permuted[group][key] == pytest.approx(base[group][key], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
    for group in base:
        assert permuted[group]["df"] == base[group]["df"]
        assert permuted[group]["repeated_minimum"] == base[group]["repeated_minimum"]
        assert permuted[group]["minimum_count"] == base[group]["minimum_count"]
    scaled_t = {
        g["group"]: g
        for g in stage_one([dict(r, time_h=repr(2.0 * float(r["time_h"]))) for r in rows])
    }
    for group in base:
        g0, gt = base[group], scaled_t[group]
        assert gt["slope"] == pytest.approx(0.5 * g0["slope"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gt["variance"] == pytest.approx(0.25 * g0["variance"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gt["sxx"] == pytest.approx(4.0 * g0["sxx"], rel=CROSS_PLATFORM_SERIALIZATION)
        assert gt["residual_variance"] == pytest.approx(g0["residual_variance"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gt["hc3_variance"] == pytest.approx(0.25 * g0["hc3_variance"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gt["hc3_ratio"] == pytest.approx(g0["hc3_ratio"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gt["curvature_t"] == pytest.approx(g0["curvature_t"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gt["curvature_p"] == pytest.approx(g0["curvature_p"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gt["lag1_autocorrelation"] == pytest.approx(g0["lag1_autocorrelation"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gt["durbin_watson"] == pytest.approx(g0["durbin_watson"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
    scaled_y = {
        g["group"]: g
        for g in stage_one([dict(r, log10_cfu_ml=repr(3.0 * float(r["log10_cfu_ml"]))) for r in rows])
    }
    for group in base:
        g0, gy = base[group], scaled_y[group]
        assert gy["slope"] == pytest.approx(3.0 * g0["slope"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gy["variance"] == pytest.approx(9.0 * g0["variance"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gy["residual_variance"] == pytest.approx(9.0 * g0["residual_variance"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gy["hc3_variance"] == pytest.approx(9.0 * g0["hc3_variance"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gy["hc3_ratio"] == pytest.approx(g0["hc3_ratio"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
        assert gy["curvature_t"] == pytest.approx(g0["curvature_t"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gy["curvature_p"] == pytest.approx(g0["curvature_p"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gy["lag1_autocorrelation"] == pytest.approx(g0["lag1_autocorrelation"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
        assert gy["durbin_watson"] == pytest.approx(g0["durbin_watson"], rel=CROSS_PLATFORM_SERIALIZATION, abs=TIGHT)
    dup = [dict(r) for r in rows]
    dup[1]["time_h"] = dup[0]["time_h"]
    with pytest.raises(ValueError):
        stage_one(dup)
    with pytest.raises(ValueError):
        stage_one([r for r in rows if r["group"] != "0" or float(r["time_h"]) < 2.0])
    with pytest.raises(ValueError):
        stage_one([dict(r, time_h="-1.0") if i == 0 else r for i, r in enumerate(rows)])
    with pytest.raises(ValueError):
        stage_one([r for r in rows if r["group"] not in {"4", "5"}])
    four_distinct = [
        dict(r, concentration_mg_l=next(x["concentration_mg_l"] for x in rows if x["group"] == "3"))
        if r["group"] == "4"
        else r
        for r in rows
        if r["group"] != "5"
    ]
    with pytest.raises(ValueError):
        stage_one(four_distinct)
    with pytest.raises(KeyError):
        stage_one([{k: v for k, v in r.items() if k != "censoring"} for r in rows])
    with pytest.raises(KeyError):
        stage_one([{k: v for k, v in r.items() if k != "concentration_mg_l"} for r in rows])
    with pytest.raises(KeyError):
        stage_one([{k: v for k, v in r.items() if k != "log10_cfu_ml"} for r in rows])
    with pytest.raises(ValueError):
        stage_one([dict(r, log10_cfu_ml="abc") if i == 0 else r for i, r in enumerate(rows)])
    with pytest.raises(ValueError):
        stage_one([dict(r, censoring=None) if i == 0 else r for i, r in enumerate(rows)])
    with pytest.raises(ValueError):
        stage_one([dict(r, censoring="LEFT") if i == 0 else r for i, r in enumerate(rows)])
    zero_c = stage_one([dict(r, concentration_mg_l="0.0") if r["group"] == "0" else r for r in rows])
    assert len(zero_c) == n
    assert all(math.isfinite(g["slope"]) for g in zero_c)


def test_r19_covariance_and_robust_factors_scale_invariance():
    rng = np.random.default_rng(20270105)
    draws = 0
    while draws < 3:
        z = np.log(np.abs([2.0, 0.2, 2.0, 1.0])) + rng.normal(0.0, 0.15, 4)
        z = np.clip(z, L + 0.1, H - 0.1)
        c = np.geomspace(0.05, 8.0, 6)
        y = predict(c, z) + rng.normal(0.0, 0.05, 6)
        w = rng.uniform(0.5, 2.0, 6)
        sse = float(np.sum((w * (predict(c, z) - y)) ** 2)) + 1e-4
        cov = _covariance(c, y, w, z, sse)
        if (
            cov["rank"] < 4
            or not math.isfinite(cov["condition_number"])
            or cov["condition_number"] > 1e4
        ):
            continue
        draws += 1
        q, hksj = _robust_factors(c, y, w, z, sse)
        assert np.asarray(q).shape == (4,)
        assert np.all(np.isfinite(q) | np.isinf(q)) and np.all(q >= 0)
        assert math.isfinite(hksj) and hksj >= 0
        assert np.allclose(_hc3_factors(c, y, w, z, sse), q, rtol=CLOSED_FORM, atol=MACHINE_EPS_ABS)
        assert _hksj_factor(c, y, w, z, sse) == pytest.approx(hksj, rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
        for k in (0.01, 100.0):
            cov_k = _covariance(c, y, k * w, z, k * k * sse)
            for key in ("cov_z", "se_z", "se_theta", "corr", "leverage", "studentized_residuals"):
                assert np.allclose(cov_k[key], cov[key], rtol=CROSS_PLATFORM_SERIALIZATION, atol=CLOSED_FORM)
            assert cov_k["rank"] == cov["rank"]
            if math.isinf(cov["condition_number"]):
                assert math.isinf(cov_k["condition_number"])
            else:
                assert cov_k["condition_number"] == pytest.approx(cov["condition_number"], rel=CROSS_PLATFORM_SERIALIZATION, abs=CLOSED_FORM)
            assert cov_k["jacobian_norm"] == pytest.approx(k * cov["jacobian_norm"], rel=CROSS_PLATFORM_SERIALIZATION)
            q_k, hksj_k = _robust_factors(c, y, k * w, z, k * k * sse)
            assert np.allclose(q_k, q, rtol=OPTIMIZER_TIGHT, atol=CROSS_PLATFORM_SERIALIZATION)
            assert hksj_k == pytest.approx(hksj, rel=OPTIMIZER_TIGHT, abs=CROSS_PLATFORM_SERIALIZATION)
    c = np.geomspace(0.05, 8.0, 5)
    z = np.log(np.abs([2.0, 0.2, 2.0, 1.0]))
    y = predict(c, z)
    w = np.ones(5)
    cov0 = _covariance(c, y, w, z, 0.0)
    assert np.allclose(cov0["cov_z"], 0.0) and np.allclose(cov0["se_z"], 0.0)
    assert np.allclose(cov0["se_theta"], 0.0) and np.allclose(cov0["corr"], 0.0)
    assert cov0["rank"] == 4
    q0, hksj0 = _robust_factors(c, y, w, z, 0.0)
    assert np.all(np.isinf(q0)) and math.isinf(hksj0)


def test_r19_diagnostics_replicated_and_influence():
    rng = np.random.default_rng(20270106)
    theta = np.array([2.0, 0.2, 2.0, 1.0])
    z = np.log(np.abs(theta))
    c = np.array([0.1, 0.1, 0.5, 1.0, 2.0, 4.0])
    y = predict(c, z) + rng.normal(0.0, 0.05, 6)
    w = np.ones(6)
    sse = float(np.sum((w * (predict(c, z) - y)) ** 2))
    keys = [f"g{i}" for i in range(6)]
    diag = _diagnostics(c, y, w, z, sse, np.ones(4), group_keys=keys)
    assert diag["lack_of_fit"]["status"] == "assessed"
    lof = diag["lack_of_fit"]
    assert lof["df_pure_error"] == 1 and lof["df_lack_of_fit"] == 1
    assert lof["sse_pure_error"] > 0 and lof["sse_lack_of_fit"] >= 0
    assert lof["f_statistic"] >= 0 and 0.0 <= lof["p_value"] <= 1.0
    assert diag["influence"]["status"] in {"assessed", "partial"}
    assert diag["influence"]["n_refit"] >= 1
    for entry in diag["influence"]["flagged"]:
        assert 0 <= entry["index"] < 6
        assert entry["group"] == keys[entry["index"]]
        assert math.isfinite(entry["cooks_distance"]) and entry["cooks_distance"] >= 0
        assert math.isfinite(entry["max_abs_dfb"]) and entry["max_abs_dfb"] >= 0
    assert diag["effective_sample_size"] == pytest.approx(6.0, rel=CLOSED_FORM)
    assert diag["weight_ratio"] == pytest.approx(1.0, rel=CLOSED_FORM)
    assert diag["aicc"] is None
    assert math.isfinite(diag["r_squared"]) and math.isfinite(diag["adjusted_r_squared"])
    _json_ok(diag)
    y_out = y.copy()
    y_out[0] += 2.0
    sse_out = float(np.sum((w * (predict(c, z) - y_out)) ** 2))
    diag_out = _diagnostics(c, y_out, w, z, sse_out, np.ones(4), group_keys=keys)
    assert diag_out["lack_of_fit"]["status"] == "assessed"
    assert diag_out["influence"]["flagged"]
    for entry in diag_out["influence"]["flagged"]:
        assert 0 <= entry["index"] < 6
        assert entry["group"] == keys[entry["index"]]
        assert math.isfinite(entry["cooks_distance"]) and entry["cooks_distance"] >= 0
        assert math.isfinite(entry["max_abs_dfb"]) and entry["max_abs_dfb"] >= 0
    _json_ok(diag_out)
    c7 = np.array([0.1, 0.1, 0.5, 1.0, 2.0, 4.0, 8.0])
    y7 = predict(c7, z) + rng.normal(0.0, 0.05, 7)
    w7 = np.ones(7)
    sse7 = float(np.sum((w7 * (predict(c7, z) - y7)) ** 2))
    diag7 = _diagnostics(c7, y7, w7, z, sse7, np.ones(4), group_keys=[f"h{i}" for i in range(7)])
    assert diag7["aicc"] is not None and math.isfinite(diag7["aicc"])
    assert diag7["lack_of_fit"]["status"] == "assessed"
    _json_ok(diag7)


def test_r19_variance_trend_oracle_and_masks():
    c = np.array([0.1, 0.2, 0.5, 1.0, 2.0, 4.0])
    v = np.array([0.01, 0.02, 0.04, 0.08, 0.16, 0.32])
    groups = [dict(concentration=float(cc), variance=float(vv), df=3, sxx=1.0) for cc, vv in zip(c, v)]
    fitted = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
    trend = _variance_trend(groups, fitted)
    assert trend["n"] == 6
    assert trend["log_concentration"]["spearman_rho"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert trend["log_concentration"]["p_value"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert trend["log_concentration"]["n"] == 6
    assert trend["absolute_fitted_slope"]["spearman_rho"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert trend["absolute_fitted_slope"]["p_value"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert trend["absolute_fitted_slope"]["n"] == 6
    _json_ok(trend)
    decreasing = [dict(g, variance=float(vv)) for g, vv in zip(groups, v[::-1])]
    trend_dec = _variance_trend(decreasing, fitted)
    assert trend_dec["log_concentration"]["spearman_rho"] == pytest.approx(-1.0, abs=CLOSED_FORM)
    assert trend_dec["absolute_fitted_slope"]["spearman_rho"] == pytest.approx(-1.0, abs=CLOSED_FORM)
    masked = [dict(g, variance=float(vv)) for g, vv in zip(groups, [0.0, 0.0, 0.04, 0.08, 0.16, 0.32])]
    assert _variance_trend(masked, fitted) == {"n": 6}
    c0 = [dict(g, concentration=float(cc)) for g, cc in zip(groups, [0.0, 0.2, 0.5, 1.0, 2.0, 4.0])]
    trend_c0 = _variance_trend(c0, fitted)
    assert trend_c0["log_concentration"]["n"] == 5
    assert trend_c0["absolute_fitted_slope"]["n"] == 6
    assert trend_c0["log_concentration"]["spearman_rho"] == pytest.approx(1.0, abs=CLOSED_FORM)
    const_var = [dict(g, variance=0.01) for g in groups]
    assert _variance_trend(const_var, fitted) == {"n": 6}
    const_fit = _variance_trend(groups, np.zeros(6))
    assert "log_concentration" in const_fit and "absolute_fitted_slope" not in const_fit
    no_sxx = [dict(concentration=g["concentration"], variance=g["variance"], df=3) for g in groups]
    trend_no = _variance_trend(no_sxx, fitted)
    assert trend_no["n"] == trend["n"]
    assert trend_no["log_concentration"]["spearman_rho"] == pytest.approx(
        trend["log_concentration"]["spearman_rho"], abs=CLOSED_FORM
    )
    assert trend_no["absolute_fitted_slope"]["spearman_rho"] == pytest.approx(
        trend["absolute_fitted_slope"]["spearman_rho"], abs=CLOSED_FORM
    )
    assert _variance_trend([], np.array([])) == {"n": 0}


def test_r19_stage_one_summary_oracle():
    groups = [
        dict(group="g0", lag1_autocorrelation=0.1, durbin_watson=1.5, curvature_p=0.01, hc3_ratio=1.2, repeated_minimum=True),
        dict(group="g1", lag1_autocorrelation=-0.2, durbin_watson=2.0, curvature_p=0.2, hc3_ratio=0.8, repeated_minimum=False),
        dict(group="g2", lag1_autocorrelation=None, durbin_watson=None, curvature_p=None, hc3_ratio=None, repeated_minimum=False),
    ]
    summary = _stage_one_summary(groups)
    assert summary["groups"] == 3
    assert summary["median_lag1_autocorrelation"] == pytest.approx(-0.05, abs=CLOSED_FORM)
    assert summary["max_abs_lag1_autocorrelation"] == pytest.approx(0.2, abs=CLOSED_FORM)
    assert summary["median_durbin_watson"] == pytest.approx(1.75, abs=CLOSED_FORM)
    assert summary["min_curvature_p_value"] == pytest.approx(0.01, abs=CLOSED_FORM)
    assert summary["n_curvature_flags"] == 1
    assert summary["median_hc3_ratio"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert summary["max_hc3_ratio"] == pytest.approx(1.2, abs=CLOSED_FORM)
    assert summary["n_repeated_minimum"] == 1
    assert summary["repeated_minimum_groups"] == ["g0"]
    assert isinstance(summary["note"], str) and summary["note"]
    _json_ok(summary)
    boundary = _stage_one_summary([dict(group="g", curvature_p=0.05)])
    assert boundary["n_curvature_flags"] == 0
    assert boundary["min_curvature_p_value"] == pytest.approx(0.05, abs=CLOSED_FORM)
    all_none = _stage_one_summary([dict(group="g")])
    assert all_none["groups"] == 1
    assert all_none["median_lag1_autocorrelation"] is None
    assert all_none["max_abs_lag1_autocorrelation"] is None
    assert all_none["median_durbin_watson"] is None
    assert all_none["min_curvature_p_value"] is None
    assert all_none["median_hc3_ratio"] is None
    assert all_none["max_hc3_ratio"] is None
    assert all_none["n_curvature_flags"] == 0
    assert all_none["n_repeated_minimum"] == 0
    assert all_none["repeated_minimum_groups"] == []
    _json_ok(all_none)


def test_r19_left_censoring_flag_edge_cases():
    assert _is_left_censored({}) is False
    assert _is_left_censored({"censoring": None, "censored": "1"}) is True
    assert _is_left_censored({"censoring": "", "censored": "true"}) is True
    assert _is_left_censored({"censoring": "none", "censored": "yes"}) is True
    assert _is_left_censored({"censoring": "none", "censored": "no"}) is False
    assert _is_left_censored({"censoring": "none", "censored": ""}) is False
    assert _is_left_censored({"censoring": "none", "censored": None}) is False
    assert _is_left_censored({"censoring": 1}) is True
    assert _is_left_censored({"censoring": 0}) is False
    assert _is_left_censored({"censoring": True}) is True
    assert _is_left_censored({"censoring": False}) is False
    assert _is_left_censored({"censoring": " left "}) is True
    assert _is_left_censored({"censoring": "none", "censored": True}) is True
    assert _is_left_censored({"censoring": "none", "censored": False}) is False
    with pytest.raises(ValueError):
        _is_left_censored({"censoring": "none", "censored": "maybe"})


def test_r19_fit_two_stage_scale_and_invalid_contracts():
    rng = np.random.default_rng(20270107)
    theta = np.array([2.0, 0.2, 2.0, 1.0])
    z_true = np.log(np.abs(theta))
    c = np.geomspace(0.05, 8.0, 6)
    y = predict(c, z_true) + rng.normal(0.0, 0.02, 6)
    w = np.ones(6)
    fit = fit_two_stage(c, y, w, starts=[z_true])
    assert fit is not None
    assert np.isfinite(fit["z"]).all()
    assert np.all(fit["z"] >= L - 1e-9) and np.all(fit["z"] <= H + 1e-9)
    truth_sse = float(np.sum((w * (predict(c, z_true) - y)) ** 2))
    assert fit["sse"] <= truth_sse + 1e-12
    k_c = 10.0
    fit_c = fit_two_stage(k_c * c, y, w, starts=[z_true + np.array([0.0, 0.0, 0.0, math.log(k_c)])])
    assert fit_c is not None
    assert np.allclose(fit_c["z"], fit["z"] + np.array([0.0, 0.0, 0.0, math.log(k_c)]), rtol=OPTIMIZER, atol=OPTIMIZER_TIGHT)
    assert fit_c["sse"] == pytest.approx(fit["sse"], rel=OPTIMIZER_STRICT, abs=CLOSED_FORM)
    k_w = 2.0
    fit_w = fit_two_stage(c, y, k_w * w, starts=[z_true])
    assert fit_w is not None
    assert np.allclose(fit_w["z"], fit["z"], rtol=OPTIMIZER, atol=OPTIMIZER_TIGHT)
    assert fit_w["sse"] == pytest.approx(k_w * k_w * fit["sse"], rel=OPTIMIZER_STRICT, abs=CLOSED_FORM)
    fit_oob = fit_two_stage(c, y, w, starts=[np.full(4, 1e6)])
    assert fit_oob is not None
    assert np.isfinite(fit_oob["z"]).all()
    assert np.all(fit_oob["z"] >= L - 1e-9) and np.all(fit_oob["z"] <= H + 1e-9)
    assert math.isfinite(fit_oob["sse"]) and fit_oob["sse"] >= 0
    with pytest.raises(ValueError):
        fit_two_stage(c, y[:-1], w, seed=3)
    with pytest.raises(ValueError):
        fit_two_stage(c, np.r_[y[:-1], np.nan], w, seed=3)
    with pytest.raises(ValueError):
        fit_two_stage(c, y, np.full(6, np.nan), seed=3)
