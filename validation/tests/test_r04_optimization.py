"""Tests for the R04 optimisation: analytic Jacobian, limma-style EB, profile endpoints,
and external agreement with R's nls()/profile.nls()."""
import csv
from pathlib import Path

import numpy as np
import pytest
from scipy.special import digamma, polygamma
from scipy.optimize import brentq

from validation.models.two_stage_regoes import (
    METHODS, NAMES, L, H, analyze, fit_f_dist, model_jac, predict, stage_one, weights, _adaptive_eb,
)
from validation.tests._tol import CLOSED_FORM, OPTIMIZER_STRICT, TIGHT

DATASETS = Path(__file__).parents[1] / "datasets"


def _rows(name):
    with (DATASETS / name).open() as f:
        return list(csv.DictReader(f))


def test_model_jac_matches_finite_differences():
    rng = np.random.default_rng(7)
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 20)]
    zs = [np.log([.4, 1.2, 1.4, 1.0]), np.log([.25, .6, .8, 1.5]),
          rng.uniform(L, H)]
    for z in zs:
        jac = model_jac(c, z)
        num = np.zeros_like(jac)
        h = 1e-6
        for k in range(4):
            zp, zm = z.copy(), z.copy()
            zp[k] += h; zm[k] -= h
            num[:, k] = (predict(c, zp) - predict(c, zm)) / (2 * h)
        assert np.max(np.abs(jac - num)) <= 1e-7 * max(1.0, np.max(np.abs(num)))


def test_fit_f_dist_homogeneous_returns_infinite_prior_df():
    s0, d0 = fit_f_dist(np.full(21, 0.012), np.full(21, 3))
    assert np.isinf(d0)
    assert s0 == pytest.approx(0.012, rel=CLOSED_FORM)


def test_fit_f_dist_matches_independent_smyth_formula():
    rng = np.random.default_rng(11)
    # heterogeneous variances with df=3
    sigma2 = np.exp(rng.normal(np.log(0.01), 1.0, 200))
    df = np.full(200, 3.0)
    var = sigma2 * rng.chisquare(3, 200) / 3.0
    s0, d0 = fit_f_dist(var, df)
    # independent implementation: root-find trigamma(d0/2) = evar with brentq
    e = np.log(var) - digamma(df / 2) + np.log(df / 2)
    evar = np.var(e, ddof=1) - np.mean(polygamma(1, df / 2))
    assert evar > 0
    y = brentq(lambda t: polygamma(1, t) - evar, 1e-4, 1e4)
    d0_ref = 2 * y
    s0_ref = np.exp(np.mean(e) + digamma(d0_ref / 2) - np.log(d0_ref / 2))
    assert d0 == pytest.approx(d0_ref, rel=OPTIMIZER_STRICT)
    assert s0 == pytest.approx(s0_ref, rel=TIGHT)


def test_adaptive_eb_reports_prior_hyperparameters():
    rows = _rows("r02_synthetic.csv")
    g = stage_one(rows)
    w, lam, d0, s0 = _adaptive_eb(g)
    assert np.all(np.isfinite(w)) and np.all(w > 0)
    assert 0.0 <= lam <= 1.0
    assert s0 > 0
    r = analyze(rows, "adaptive-eb")
    assert r["status"] == "GRID_CONSISTENT"
    assert r["prior_df"] == (None if d0 is None else pytest.approx(d0))
    assert r["prior_variance"] == pytest.approx(s0)
    assert r["shrinkage"] == pytest.approx(lam)
    assert r["weights"] == pytest.approx((w * w).tolist())
    # other methods do not carry the EB hyperparameters
    assert "prior_df" not in analyze(rows, "OLS")


@pytest.mark.parametrize("method", METHODS)
def test_profile_intervals_bracket_and_hit_threshold(method):
    rows = _rows("r02_synthetic.csv")
    r = analyze(rows, method)
    assert r["status"] == "GRID_CONSISTENT"
    assert set(r["profile_intervals"]) == set(NAMES)
    thr = r["delta_nll_threshold"]
    for name, iv in r["profile_intervals"].items():
        est = r["parameters"][name]
        assert iv["low"] <= est + 1e-6 and est <= iv["high"] + 1e-6
        assert iv["low"] < iv["high"]
        assert iv["threshold"] == pytest.approx(thr)
        if not iv["low_at_bound"]:
            assert abs(iv["delta_nll_low"] - thr) < 0.05
        if not iv["high_at_bound"]:
            assert abs(iv["delta_nll_high"] - thr) < 0.05
        assert iv["low_at_bound"] is False and iv["high_at_bound"] is False


def test_profile_intervals_are_narrower_than_the_full_bound_range():
    r = analyze(_rows("r02_synthetic.csv"), "OLS")
    for name, iv in r["profile_intervals"].items():
        lo, hi = r["bounds"][name]
        assert iv["low"] > lo and iv["high"] < hi


# Reference values from R 4.6.2: nls(..., algorithm="port") on the same stage-one slopes,
# and confint(profile(nls)) for the OLS profile intervals (exp scale).
R_REF = {
    "r02_synthetic.csv": {
        "OLS": [0.385362112664526, -1.2221583506997, 1.49137710797061, 1.04955778823303],
        "WLS": [0.372107450285494, -1.21590271189238, 1.52259742809198, 1.04274353655274],
        "ci_OLS": {
            "psiMax": [0.358346866536167, 0.413473532965098],
            "psiMin": [-1.28087881382678, -1.1702874682756],
            "kappa": [1.33225056647904, 1.66820114366729],
            "zMIC": [0.968933444665325, 1.13428856238551],
        },
    },
    "r03_synthetic_wide.csv": {
        "OLS": [0.400924409756241, -1.19998163252301, 1.36641093688278, 0.970063604414372],
        "WLS": [0.404304669495656, -1.21054825695121, 1.33409340289693, 0.957972108211599],
        "ci_OLS": {
            "psiMax": [0.387302523641283, 0.414849547777607],
            "psiMin": [-1.22918929756279, -1.17263371225702],
            "kappa": [1.29454254672893, 1.44198020409733],
            "zMIC": [0.933980220624688, 1.0070685076304],
        },
    },
}


@pytest.mark.parametrize("name", list(R_REF))
def test_point_estimates_match_r_nls(name):
    rows = _rows(name)
    for method in ("OLS", "WLS"):
        r = analyze(rows, method)
        ours = np.array([r["parameters"][k] for k in NAMES])
        ref = np.array(R_REF[name][method])
        assert np.max(np.abs(ours - ref) / np.abs(ref)) < 1e-6


@pytest.mark.parametrize("name", list(R_REF))
def test_profile_intervals_match_r_profile_nls(name):
    r = analyze(_rows(name), "OLS")
    for k in NAMES:
        iv = r["profile_intervals"][k]
        lo, hi = R_REF[name]["ci_OLS"][k]
        assert abs(iv["low"] - lo) / abs(lo) < 5e-4
        assert abs(iv["high"] - hi) / abs(hi) < 5e-4
