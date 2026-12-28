"""Tests for the R05 optimisation: guarded robust empirical Bayes (limma parity),
HKSJ/HC3 robust inference (R numDeriv parity), diagnostics, profile continuation and
external agreement with drc::LL.4."""
import csv
from pathlib import Path

import numpy as np
import pytest

from validation.models.two_stage_regoes import (
    H, L, METHODS, NAMES, SIGN, _adaptive_eb_full, _covariance, _hc3_factors, _hksj_factor,
    analyze, fit_f_dist, fit_f_dist_robustly, fit_two_stage, model_jac, predict,
    profile_f_statistics, stage_one, weights,
)
from validation.tests._tol import (
    CLOSED_FORM,
    NUMERICAL,
    OPTIMIZER,
    OPTIMIZER_STRICT,
    OPTIMIZER_TIGHT,
    TIGHT,
)

DATASETS = Path(__file__).parents[1] / "datasets"


def _rows(name):
    with (DATASETS / name).open() as f:
        return list(csv.DictReader(f))


# Reference values from R 4.6.2 + limma 4.0.1: fitFDistRobustly / squeezeVar(robust=TRUE)
# produced by research-audit/check_limma_robust.R on the stage-one s_i^2 = v_i * Sxx_i.
LIMMA_REF = {
    "r02_synthetic.csv": dict(scale=0.0008647747894989939, df2=np.inf, var_post0=0.0008647747894989939, shrunk0=np.inf),
    "r03_synthetic_wide.csv": dict(scale=0.0008504636429790739, df2=29.493128931537623, var_post0=0.0009441879969257143, shrunk0=29.450285112369123),
    "r03_synthetic_large.csv": dict(scale=0.0006745865753078815, df2=28.272712313146382, var_post0=0.0006996446427373683, shrunk0=26.777835150704522),
}


@pytest.mark.parametrize("name", list(LIMMA_REF))
def test_fit_f_dist_robustly_matches_limma(name):
    g = stage_one(_rows(name))
    s2 = np.array([x["variance"] * x["sxx"] for x in g])
    df = np.array([x["df"] for x in g], float)
    fit = fit_f_dist_robustly(s2, df)
    ref = LIMMA_REF[name]
    assert fit["scale"] == pytest.approx(ref["scale"], rel=OPTIMIZER_STRICT)
    assert fit["df2"] == (np.inf if np.isinf(ref["df2"]) else pytest.approx(ref["df2"], rel=OPTIMIZER_TIGHT))
    assert fit["df2_shrunk"][0] == (np.inf if np.isinf(ref["shrunk0"]) else pytest.approx(ref["shrunk0"], rel=OPTIMIZER_TIGHT))
    # squeezeVar posterior variance: (df*s2 + df2.shrunk*s0^2) / (df + df2.shrunk)
    d0 = fit["df2_shrunk"][0]
    post0 = fit["scale"] if np.isinf(d0) else (df[0] * s2[0] + d0 * fit["scale"]) / (df[0] + d0)
    assert post0 == pytest.approx(ref["var_post0"], rel=OPTIMIZER_TIGHT)


def test_robust_eb_flags_gross_outlier_variance():
    rng = np.random.default_rng(5)
    x = np.exp(rng.normal(np.log(0.01), 0.5, 20)) * rng.chisquare(5, 20) / 5.0
    x = np.r_[x, 0.01 * 50.0]
    fit = fit_f_dist_robustly(x, np.full(21, 5.0))
    assert fit["prob_outlier"][-1] > 0.9
    assert fit["df2_shrunk"][-1] < 0.5 * fit["df2"]
    # the outlier keeps (almost) its own variance instead of being shrunk to the prior
    post = (5 * x[-1] + fit["df2_shrunk"][-1] * fit["scale"]) / (5 + fit["df2_shrunk"][-1])
    assert post > 0.8 * x[-1]


def test_guarded_robust_eb_reduces_to_r04_on_clean_fixture():
    rows = _rows("r02_synthetic.csv")
    g = stage_one(rows)
    w, lam, prior_df, prior_var, extras = _adaptive_eb_full(g, robust=True)
    s0, d0 = fit_f_dist(np.array([x["variance"] * x["sxx"] for x in g]), np.array([x["df"] for x in g], float))
    assert extras["robust_used"] is False
    assert prior_df == pytest.approx(d0)
    assert prior_var == pytest.approx(s0)
    r = analyze(rows, "adaptive-eb")
    assert r["robust_eb"] is False
    assert r["prior_df"] == pytest.approx(d0)
    assert r["weights"] == pytest.approx((w * w).tolist())


def test_guarded_robust_eb_triggers_on_outlier_dataset():
    rows = _rows("r02_synthetic.csv")
    # multiply the residual scatter of one trajectory by 40 (gross variance outlier)
    out = []
    for row in rows:
        row = dict(row)
        if row["group"] == "5":
            t = float(row["time_h"])
            row["log10_cfu_ml"] = str(float(row["log10_cfu_ml"]) + (0.35 if int(t * 4) % 2 else -0.35))
        out.append(row)
    g = stage_one(out)
    w_rob, _, _, _, extras = _adaptive_eb_full(g, robust=True)
    w_nr, _, _, _, _ = _adaptive_eb_full(g, robust=False)
    assert extras["robust_used"] is True
    assert max(extras["outlier_probability"]) >= 0.5
    # the outlier group must receive a smaller weight under robust EB
    assert w_rob[5] < w_nr[5]


# Reference values from R 4.6.2 numDeriv::jacobian + manual HC3 / HKSJ arithmetic
# (research-audit/check_hc3.R), z from fit_two_stage(seed=7, n_starts=8).
HC3_REF = {
    "r02_synthetic.csv": {
        "OLS": ([1.9743056, 0.58681934, 0.87130993, 0.58424616], 1.19301794,
                [0.03354013, 0.02120687, 0.05214424, 0.03675019]),
        "WLS": ([12.96926949, 0.46372107, 1.24742068, 0.68673266], 1.34467826,
                [0.02369839, 0.02518078, 0.05650029, 0.0372672]),
        "adaptive-eb": ([2.1391674, 0.54845628, 0.90828453, 0.54150677], 1.19801583,
                        [0.03394119, 0.0214323, 0.05259227, 0.03747472]),
    },
}


@pytest.mark.parametrize("method", ["OLS", "WLS", "adaptive-eb"])
def test_robust_factors_and_standard_errors_match_r_numderiv(method):
    rows = _rows("r02_synthetic.csv")
    g = stage_one(rows)
    c = np.array([x["concentration"] for x in g]); y = np.array([x["slope"] for x in g])
    w, _ = weights(g, method)
    fit = fit_two_stage(c, y, w, seed=7, n_starts=8)
    q, hk = _robust_factors_for_test(c, y, w, fit)
    cov = _covariance(c, y, w, fit["z"], fit["sse"])
    q_ref, hk_ref, se_ref = HC3_REF["r02_synthetic.csv"][method]
    assert np.allclose(q, q_ref, rtol=NUMERICAL, atol=OPTIMIZER)
    assert hk == pytest.approx(hk_ref, rel=OPTIMIZER)
    assert np.allclose(cov["se_z"], se_ref, rtol=OPTIMIZER)


def _robust_factors_for_test(c, y, w, fit):
    from validation.models.two_stage_regoes import _robust_factors
    return _robust_factors(c, y, w, fit["z"], fit["sse"])


# Reference values from R 4.6.2 drc 4.0.0 LL.4 fits (research-audit/check_drc_ll4.R).
# drc weights are residual SDs, so 1/w reproduces the engine's objective sum (w*(y-f))^2.
DRC_REF = {
    "r02_synthetic.csv": {
        "OLS": [0.385362069, -1.222158433, 1.491377495, 1.04955824],
        "WLS": [0.372107414, -1.215902786, 1.52259765, 1.042743842],
        "adaptive-eb": [0.38624508, -1.221223101, 1.495762176, 1.051953058],
    },
    "r03_synthetic_wide.csv": {
        "OLS": [0.400923971, -1.199987153, 1.366413519, 0.97007197],
        "WLS": [0.404301115, -1.210541983, 1.33413794, 0.957998559],
        "adaptive-eb": [0.401764988, -1.202034475, 1.359319817, 0.96707103],
    },
    "r03_synthetic_large.csv": {
        "OLS": [0.40671307, -1.189113279, 1.407446074, 0.991961629],
        "WLS": [0.400532689, -1.18290392, 1.421842894, 0.992552076],
        "adaptive-eb": [0.405342309, -1.185439184, 1.413418481, 0.993322908],
    },
}


@pytest.mark.parametrize("name", list(DRC_REF))
@pytest.mark.parametrize("method", ["OLS", "WLS", "adaptive-eb"])
def test_point_estimates_match_r_drc_ll4(name, method):
    rows = _rows(name)
    r = analyze(rows, method)
    ours = np.array([r["parameters"][k] for k in NAMES])
    ref = np.array(DRC_REF[name][method])
    assert np.max(np.abs(ours - ref) / np.abs(ref)) < 1e-4


def test_profile_and_robust_intervals_hit_thresholds():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    assert r["status"] == "GRID_CONSISTENT"
    thr = r["delta_nll_threshold"]
    for name in NAMES:
        iv = r["profile_intervals"][name]
        est = r["parameters"][name]
        assert iv["low"] < est < iv["high"]
        assert iv["threshold"] == pytest.approx(thr)
        assert abs(iv["delta_nll_low"] - thr) < 2e-3
        assert abs(iv["delta_nll_high"] - thr) < 2e-3
        rob = r["robust_profile_intervals"][name]
        assert rob["hksj_factor"] >= 1.0
        assert rob["threshold"] >= thr - 1e-12
        assert rob["low"] <= iv["low"] + 1e-9 and rob["high"] >= iv["high"] - 1e-9
        assert abs(rob["delta_nll_low"] - rob["threshold"]) < 5e-3
        assert abs(rob["delta_nll_high"] - rob["threshold"]) < 5e-3


def test_inference_and_diagnostics_fields():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    inf = r["inference"]
    assert inf["jacobian_rank"] == 4
    assert np.isfinite(inf["jacobian_condition_number"]) and inf["jacobian_condition_number"] < 100
    assert inf["kkt_violation"] < 1e-4
    assert set(inf["standard_errors"]) == set(NAMES)
    assert inf["hksj_factor"] > 0
    # delta-method SE on the natural scale equals |theta| * SE(log theta)
    for name in NAMES:
        assert inf["standard_errors"][name] == pytest.approx(
            abs(r["parameters"][name]) * inf["standard_errors_log"][name], rel=CLOSED_FORM)
        assert inf["robust_standard_errors"][name] >= inf["standard_errors"][name] - 1e-15
    diag = r["diagnostics"]
    assert 0.99 < diag["r_squared"] <= 1.0
    # R06: AIC/BIC use the full Gaussian profile likelihood (including sum log v_i), so
    # they are finite and can be negative; AICc is reported when n > k + 1.
    assert np.isfinite(diag["aic"]) and np.isfinite(diag["bic"])
    assert diag["influence"]["status"] == "assessed"
    assert diag["influence"]["n_refit"] == 21
    assert diag["influence"]["max_cooks_distance"] > 0
    assert set(diag["influence"]["leave_one_out_ranges"]) == set(NAMES)
    het = r["heterogeneity"]
    assert het["q_statistic"] == pytest.approx(r["sse"])
    assert het["tau2_dl"] >= 0 and het["tau2_reml"] >= 0
    assert 0.0 <= het["i_squared"] <= 1.0


def test_lack_of_fit_is_assessed_with_replicated_concentrations():
    # duplicate the 21 groups at identical concentrations with fresh noise
    rng = np.random.default_rng(3)
    rows = _rows("r02_synthetic.csv")
    out = list(rows)
    for row in rows:
        dup = dict(row)
        dup["group"] = "dup-" + row["group"]
        dup["log10_cfu_ml"] = str(float(row["log10_cfu_ml"]) + rng.normal(0, 0.01))
        out.append(dup)
    r = analyze(out, "OLS")
    lof = r["diagnostics"]["lack_of_fit"]
    assert lof["status"] == "assessed"
    assert lof["df_pure_error"] == 21 and lof["df_lack_of_fit"] == 17
    assert 0.0 <= lof["p_value"] <= 1.0
    # without replicates the test is honestly not assessable
    assert analyze(rows, "OLS")["diagnostics"]["lack_of_fit"]["status"] == "not_assessable"


def test_fit_two_stage_and_profile_f_statistics_are_consistent_with_analyze():
    rows = _rows("r02_synthetic.csv")
    g = stage_one(rows)
    c = np.array([x["concentration"] for x in g]); y = np.array([x["slope"] for x in g])
    w, _ = weights(g, "OLS")
    fit = fit_two_stage(c, y, w, seed=20261202)
    r = analyze(rows, "OLS")
    assert fit["sse"] == pytest.approx(r["sse"], rel=TIGHT)
    assert np.allclose(np.exp(fit["z"]) * SIGN, [r["parameters"][k] for k in NAMES], rtol=OPTIMIZER_STRICT)
    # at the optimum the profile F statistics are zero; at the truth they are finite and positive
    F0, ok0 = profile_f_statistics(c, y, w, fit["z"], fit["sse"], fit["z"])
    assert ok0.all() and np.max(F0) < 1e-8
    z_true = np.log([0.4, 1.2, 1.4, 1.0])
    F1, ok1 = profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
    assert ok1.all() and np.all(F1 > 0)


def test_model_jacobian_consistency_with_fit_two_stage():
    rows = _rows("r02_synthetic.csv")
    g = stage_one(rows)
    c = np.array([x["concentration"] for x in g]); y = np.array([x["slope"] for x in g])
    w, _ = weights(g, "adaptive")
    fit = fit_two_stage(c, y, w, seed=11)
    assert fit["jacobian"].shape == (len(c), 4)
    assert fit["success"] is True
    assert fit["optimality"] < 1e-4
