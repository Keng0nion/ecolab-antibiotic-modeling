"""Tests for R15: opt-in Tobit stage-one robust SE, sigma floor and degenerate-fit guards."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.optimize import minimize
from scipy.special import log_ndtr

from validation.models.two_stage_regoes import analyze, stage_one, tobit_slope
from validation.research_replication.r07_tobit_lod import _summary_rows, _tasks, trial
from validation.tests._tol import (
    CLOSED_FORM,
    OPTIMIZER,
    STATISTICAL,
    TIGHT,
)

DATASETS = Path(__file__).parents[1] / "datasets"

BASELINE_ANALYZE_KEYS = [
    "status", "method", "units", "groups", "weights", "shrinkage", "parameters", "bounds",
    "boundary", "initial_sse", "sse", "restarts", "cycles", "delta_nll_threshold",
    "residual_df", "profiles", "profile_intervals", "robust_profile_intervals",
    "familywise_profile_intervals", "familywise_thresholds", "stage_one_diagnostics",
    "inference", "diagnostics", "heterogeneity", "limitations", "prior_df", "prior_variance",
    "prior_df_group", "outlier_probability", "robust_eb", "box_constrained",
    "stage_one_censoring",
]

STAGE_ONE_KEYS = [
    "group", "concentration", "slope", "variance", "df", "sxx", "residual_variance",
    "lag1_autocorrelation", "durbin_watson", "curvature_t", "curvature_p", "hc3_variance",
    "hc3_ratio", "repeated_minimum", "minimum_count", "n_censored", "status",
]

TRIAL_KEYS = {
    "scenario", "m", "replicate", "method", "valid", "reason", "dropped_groups",
    "n_groups", "coverage_f", "coverage_mhk", "joint_f", "boundary", "rel_rmse",
}


def _rows(name):
    with (DATASETS / name).open() as f:
        return list(csv.DictReader(f))


def _tobit_rows(extra_high_cens=False, extra_sigma_bound=False):
    rng = np.random.default_rng(7)
    t = np.linspace(0, 6, 7)
    rows = []
    for g, conc in enumerate([0.0, 0.05, 0.2, 0.8, 3.0, 12.0]):
        true_slope = 0.6 - 0.12 * conc
        y = 5.0 + true_slope * t + rng.normal(0, 0.15, len(t))
        y_clamped = np.maximum(y, 2.0)
        for tk, yk in zip(t, y_clamped):
            rows.append(dict(group=str(g), concentration_mg_l=repr(float(conc)),
                             time_h=repr(float(tk)), log10_cfu_ml=repr(float(yk)),
                             censoring=("left" if yk <= 2.0 else "none"),
                             censored=(1 if yk <= 2.0 else 0)))
    if extra_high_cens:
        t10 = np.linspace(0, 9, 10)
        y10 = np.array([5.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.1])
        c10 = np.array([False] + [True] * 8 + [False])
        for tk, yk, ck in zip(t10, y10, c10):
            rows.append(dict(group="6", concentration_mg_l="20.0", time_h=repr(float(tk)),
                             log10_cfu_ml=repr(float(yk)),
                             censoring=("left" if ck else "none"), censored=int(ck)))
    if extra_sigma_bound:
        t7 = np.linspace(0, 6, 7)
        y7 = np.maximum(5.0 - 1.0 * t7, 2.0)
        c7 = (5.0 - 1.0 * t7) <= 2.0
        for tk, yk, ck in zip(t7, y7, c7):
            rows.append(dict(group="7", concentration_mg_l="30.0", time_h=repr(float(tk)),
                             log10_cfu_ml=repr(float(yk)),
                             censoring=("left" if ck else "none"), censored=int(ck)))
    return rows


def _group_arrays(rows, group):
    r = [x for x in rows if x["group"] == group]
    return (np.array([float(x["time_h"]) for x in r]),
            np.array([float(x["log10_cfu_ml"]) for x in r]),
            np.array([x["censored"] == 1 for x in r]))


def _write_rows_csv(rows, path):
    fields = ["group", "concentration_mg_l", "time_h", "log10_cfu_ml", "censoring", "censored"]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows:
            w.writerow({k: row[k] for k in fields})


# --------------------------------------------------------------------------- #
# tobit_slope: default path, opt-in robust SE, sigma floor
# --------------------------------------------------------------------------- #

def test_tobit_slope_default_output_unchanged():
    rows = _tobit_rows()
    t, y, cens = _group_arrays(rows, "5")
    out = tobit_slope(t, y, cens)
    assert list(out) == ["slope", "se", "residual_variance", "df", "n", "n_censored",
                         "status", "log_sigma"]
    assert out["status"] in {"tobit", "tobit_maxiter"}
    assert out["n"] == 7 and out["n_censored"] == 3 and out["df"] == 5
    assert out["slope"] == pytest.approx(-0.8162257446773743, rel=OPTIMIZER)
    assert out["se"] == pytest.approx(0.04199255526948286, rel=OPTIMIZER)
    assert out["residual_variance"] == pytest.approx(0.008861584272057079, rel=OPTIMIZER)
    assert out["log_sigma"] == pytest.approx(-2.3630148593027354, rel=OPTIMIZER)
    assert out == tobit_slope(t, y, cens, se_method="observed", sigma_floor=1e-4)

    t0, y0, c0 = _group_arrays(rows, "0")
    ols = tobit_slope(t0, y0, c0)
    assert list(ols) == ["slope", "se", "residual_variance", "df", "n", "n_censored",
                         "status", "log_sigma"]
    assert ols["status"] == "ols" and ols["n_censored"] == 0
    assert ols["slope"] == pytest.approx(0.5861540530333956, rel=OPTIMIZER)
    assert ols["se"] == pytest.approx(0.013822795011834692, rel=OPTIMIZER)
    assert ols["residual_variance"] == pytest.approx(0.005349950534297657, rel=OPTIMIZER)


def test_tobit_slope_opt_in_diagnostics_and_finite_se():
    rows = _tobit_rows()
    t, y, cens = _group_arrays(rows, "5")
    base = tobit_slope(t, y, cens)
    for method in ("sandwich", "hc1", "hc2", "hc3", "bhhh", "bhhh_hc1", "bhhh_hc3"):
        out = tobit_slope(t, y, cens, se_method=method)
        assert out["se_method"] == method
        assert out["se_observed"] == pytest.approx(base["se"], rel=CLOSED_FORM)
        assert isinstance(out["sigma_at_bound"], bool)
        assert isinstance(out["se_fallback"], bool)
        assert out["se"] is not None and np.isfinite(out["se"]) and out["se"] > 0
        assert out["slope"] == pytest.approx(base["slope"], rel=CLOSED_FORM)
        assert out["residual_variance"] == pytest.approx(base["residual_variance"], rel=CLOSED_FORM)
        json.dumps(out, allow_nan=False)
    assert list(tobit_slope(t, y, cens, se_method="observed", sigma_floor=1e-4)) == list(base)
    opt_obs = tobit_slope(t, y, cens, se_method="observed", sigma_floor=0.01)
    assert opt_obs["se_method"] == "observed"
    assert opt_obs["se"] == pytest.approx(opt_obs["se_observed"], rel=CLOSED_FORM)
    assert opt_obs["se_fallback"] is False


def test_tobit_slope_robust_variance_relations():
    rows = _tobit_rows()
    t, y, cens = _group_arrays(rows, "5")
    n = len(t)
    se = {m: tobit_slope(t, y, cens, se_method=m)["se"]
          for m in ("sandwich", "hc1", "hc2", "hc3", "bhhh", "bhhh_hc1", "bhhh_hc3")}
    assert se["hc1"] == pytest.approx(np.sqrt(n / (n - 3.0)) * se["sandwich"], rel=TIGHT)
    assert se["bhhh_hc1"] == pytest.approx(np.sqrt(n / (n - 3.0)) * se["bhhh"], rel=TIGHT)
    assert se["hc2"] >= se["sandwich"] - 1e-12
    assert se["hc3"] >= se["hc2"] - 1e-12


def test_tobit_slope_sandwich_matches_numerical_score_formula():
    rng = np.random.default_rng(3)
    t = np.linspace(0, 1, 15)
    y = np.maximum(5.0 + 0.5 * t + rng.normal(0, 0.08, len(t)), 5.2)
    cens = y <= 5.2
    lod = np.where(cens, y, 0.0)

    def nll_obs(par):
        a, b, ls = par
        s = np.exp(ls)
        mu = a + b * t
        out = np.empty(len(t))
        unc = ~cens
        out[unc] = 0.5 * ((y[unc] - mu[unc]) / s) ** 2 + ls + 0.5 * np.log(2 * np.pi)
        zc = (lod[cens] - mu[cens]) / s
        out[cens] = -log_ndtr(zc)
        return out

    res = minimize(lambda p: float(nll_obs(p).sum()), np.array([5.0, 0.5, np.log(0.1)]),
                   method="L-BFGS-B", bounds=[(-30, 30), (-50, 50), (np.log(1e-4), np.log(20))],
                   options=dict(maxiter=4000, ftol=1e-15, gtol=1e-12))
    # ftol=1e-15 is below machine precision for this objective, so L-BFGS-B can
    # stop with ABNORMAL line-search termination (status 2, success=False) at
    # the optimum on some platforms.  Check first-order stationarity instead:
    # the finite-difference gradient is ~1e-6 at the optimum vs ~26 at the start.
    assert np.isfinite(res.fun)
    assert res.jac is not None and np.max(np.abs(res.jac)) < 1e-4
    h = 1e-5
    n = len(t)
    g = np.zeros((n, 3))
    H = np.zeros((n, 3, 3))
    for i in range(n):
        for j in range(3):
            e = np.zeros(3)
            e[j] = h
            g[i, j] = (nll_obs(res.x + e)[i] - nll_obs(res.x - e)[i]) / (2 * h)
            for k in range(3):
                ek = np.zeros(3)
                ek[k] = h
                H[i, j, k] = (nll_obs(res.x + e + ek)[i] - nll_obs(res.x + e - ek)[i]
                              - nll_obs(res.x - e + ek)[i] + nll_obs(res.x - e - ek)[i]) / (4 * h * h)
    bread = np.linalg.inv(H.sum(axis=0))
    V_sandwich = bread @ (g.T @ g) @ bread
    hii = np.einsum("nij,ji->n", H, bread)
    assert np.all(hii <= 1.0)
    hii = np.clip(hii, 0.0, 1.0 - 1e-8)
    w = 1.0 / (1.0 - hii) ** 2
    V_hc3 = bread @ ((g * w[:, None]).T @ g) @ bread
    assert tobit_slope(t, y, cens, se_method="sandwich")["se"] == pytest.approx(
        float(np.sqrt(V_sandwich[1, 1])), rel=STATISTICAL)
    out = tobit_slope(t, y, cens, se_method="hc3")
    assert out["se_fallback"] is False
    assert out["se"] == pytest.approx(float(np.sqrt(V_hc3[1, 1])), rel=STATISTICAL)


def test_tobit_slope_uncensored_matches_ols_hc_formulas():
    rng = np.random.default_rng(11)
    t = np.linspace(0, 1, 50)
    y = 5.0 + 0.2 * t + rng.normal(0, 0.05, len(t))
    n = len(t)
    tc = t - t.mean()
    sxx = tc @ tc
    slope = tc @ y / sxx
    e = y - y.mean() - slope * tc
    hii = 1.0 / n + tc ** 2 / sxx
    expected = {
        "sandwich": np.sqrt(np.sum((tc * e) ** 2) / sxx ** 2),
        "hc1": np.sqrt((n / (n - 2.0)) * np.sum((tc * e) ** 2) / sxx ** 2),
        "hc2": np.sqrt(np.sum((tc * e) ** 2 / (1.0 - hii)) / sxx ** 2),
        "hc3": np.sqrt(np.sum((tc * e / (1.0 - hii)) ** 2) / sxx ** 2),
    }
    se_obs = float(np.sqrt((e @ e / (n - 2)) / sxx))
    for method, want in expected.items():
        out = tobit_slope(t, y, [False] * n, se_method=method)
        assert out["status"] == "ols"
        assert out["se"] == pytest.approx(float(want), rel=CLOSED_FORM)
        assert out["se_observed"] == pytest.approx(se_obs, rel=CLOSED_FORM)
        assert out["sigma_at_bound"] is False
        assert out["se_fallback"] is False
    assert 0.8 <= expected["sandwich"] / expected["hc3"] <= 1.2


def _tobit_sigma_floor_fixture():
    """Non-degenerate censored fixture for sigma-floor tests.

    The linear trend 5 - t is kept, but the detection limit is placed at 2.5
    (0.5 above the trend at the first censored time) and the uncensored points
    carry a fixed 1e-4 perturbation.  The margin keeps the censored likelihood
    contribution negligible at every tested sigma_floor (z >= 0.5/sigma), and
    the perturbation makes the uncensored residuals nonzero, so the observed
    information is positive definite on both macOS arm64 and Linux x86_64.
    """
    t = np.linspace(0, 6, 7)
    base = 5.0 - 1.0 * t
    cens = base <= 2.5
    y = np.maximum(base, 2.5).copy()
    y[~cens] += np.array([1e-4, -1e-4, 0.0])
    return t, y, cens


def test_tobit_slope_sigma_floor_changes_bound():
    t, y, cens = _tobit_sigma_floor_fixture()
    default = tobit_slope(t, y, cens)
    assert default["status"] == "tobit"
    assert default["residual_variance"] == pytest.approx(1e-8, rel=OPTIMIZER)
    assert "sigma_at_bound" not in default
    floored = tobit_slope(t, y, cens, sigma_floor=0.01)
    assert floored["status"] == "tobit"
    assert floored["sigma_at_bound"] is True
    assert floored["residual_variance"] >= 0.01 ** 2 - CLOSED_FORM
    assert floored["log_sigma"] == pytest.approx(np.log(0.01), abs=OPTIMIZER)
    assert floored["se"] is not None and np.isfinite(floored["se"]) and floored["se"] > 0
    assert floored["se_method"] == "observed"
    assert floored["se_observed"] == pytest.approx(floored["se"], rel=CLOSED_FORM)
    assert floored["residual_variance"] > default["residual_variance"]
    json.dumps(floored, allow_nan=False)
    high_floor = tobit_slope(t, y, cens, sigma_floor=0.05)
    assert high_floor["status"] == "tobit"
    assert high_floor["sigma_at_bound"] is True
    assert high_floor["residual_variance"] == pytest.approx(0.05 ** 2, rel=OPTIMIZER)
    assert high_floor["se"] is not None and np.isfinite(high_floor["se"]) and high_floor["se"] > 0
    assert high_floor["se_method"] == "observed"
    assert high_floor["se_observed"] == pytest.approx(high_floor["se"], rel=CLOSED_FORM)
    json.dumps(high_floor, allow_nan=False)


def test_tobit_slope_singular_information_status():
    """Constructively singular fixture: exact linear trend censored at the LOD.

    With y = max(5 - t, 2) the uncensored residuals are zero and the censored
    observations sit at the detection limit (z = 0), so the censored likelihood
    contribution is indefinite.  At sigma_floor=5.0 the optimizer sits on the
    floor and the observed information has a negative eigenvalue; the slope
    variance from pinv is negative on both NumPy 1.26/SciPy 1.13 and NumPy
    2.5/SciPy 1.18, giving a deterministic ``tobit_singular`` status.
    """
    t = np.linspace(0, 6, 7)
    y = np.maximum(5.0 - 1.0 * t, 2.0)
    cens = (5.0 - 1.0 * t) <= 2.0
    out = tobit_slope(t, y, cens, sigma_floor=5.0)
    assert out["status"] == "tobit_singular"
    assert out["se"] is None and out["se_observed"] is None
    assert out["se_fallback"] is True
    assert out["sigma_at_bound"] is True
    assert out["residual_variance"] == pytest.approx(5.0 ** 2, rel=OPTIMIZER)
    json.dumps(out, allow_nan=False)


def test_tobit_slope_rejects_invalid_opt_in_arguments():
    t = np.linspace(0, 6, 7)
    y = np.maximum(5.0 - 0.6 * t, 2.0)
    cens = y <= 2.0
    with pytest.raises(ValueError, match="se_method must be"):
        tobit_slope(t, y, cens, se_method="bad")
    for bad in (0.0, -0.01, 20.0, float("nan")):
        with pytest.raises(ValueError, match="sigma_floor must be"):
            tobit_slope(t, y, cens, sigma_floor=bad)


def test_tobit_slope_hii_above_one_falls_back_to_observed():
    rows = _tobit_rows()
    t, y, cens = _group_arrays(rows, "5")
    base = tobit_slope(t, y, cens)
    for method in ("hc2", "hc3"):
        out = tobit_slope(t, y, cens, se_method=method)
        assert out["se_fallback"] is True
        assert out["se"] == pytest.approx(base["se"], rel=CLOSED_FORM)


def test_tobit_slope_unbounded_opt_in_returns_diagnostics():
    t = np.linspace(0, 1, 5)
    y = np.full(5, 2.0)
    cens = np.ones(5, dtype=bool)
    out = tobit_slope(t, y, cens, se_method="hc3")
    assert out["status"] == "unbounded" and out["se"] is None
    assert out["se_method"] == "hc3" and out["se_observed"] is None
    assert out["sigma_at_bound"] is False and out["se_fallback"] is True
    json.dumps(out, allow_nan=False)


def test_stage_one_guard_keeps_ols_groups_with_small_sigma():
    rows = _tobit_rows()
    t = np.linspace(0, 6, 7)
    y = 5.0 + 0.1 * t + np.linspace(-1e-4, 1e-4, 7)
    for tk, yk in zip(t, y):
        rows.append(dict(group="8", concentration_mg_l="40.0", time_h=repr(float(tk)),
                         log10_cfu_ml=repr(float(yk)), censoring="none", censored=0))
    out = stage_one(rows, censoring="tobit", tobit_guard="drop_sigma_bound", sigma_floor=0.02)
    assert "8" in {x["group"] for x in out}
    kept = [x for x in out if x["group"] == "8"][0]
    assert kept["status"] == "ols" and kept["sigma_at_bound"] is False


# --------------------------------------------------------------------------- #
# stage_one: default path, opt-in SE, guards and metadata
# --------------------------------------------------------------------------- #

def test_stage_one_default_paths_unchanged():
    rows = _tobit_rows()
    g = stage_one(rows, censoring="tobit")
    assert len(g) == 6
    assert list(g[0]) == STAGE_ONE_KEYS
    assert all("se_observed" not in x and "sigma_at_bound" not in x and "se_fallback" not in x
               for x in g)
    assert g[5]["slope"] == pytest.approx(-0.8162257446773743, rel=OPTIMIZER)
    assert g[5]["variance"] == pytest.approx(0.04199255526948286 ** 2, rel=OPTIMIZER)
    assert g[5]["status"] in {"tobit", "tobit_maxiter"}
    explicit = stage_one(rows, censoring="tobit", tobit_se="observed", tobit_guard="none",
                         sigma_floor=1e-4)
    assert list(g) == list(explicit)
    assert getattr(g, "meta", {}) == {"n_total": 6, "n_groups": 6, "n_dropped": 0,
                                      "n_dropped_unusable": 0, "n_dropped_guard": 0}
    ols_rows = _rows("r02_synthetic.csv")
    g_ols = stage_one(ols_rows)
    assert type(g_ols) is list
    assert all("n_censored" not in x and "status" not in x for x in g_ols)
    assert g_ols == stage_one(ols_rows, tobit_se="observed", tobit_guard="none", sigma_floor=1e-4)


def test_stage_one_ols_rejects_tobit_options():
    rows = _rows("r02_synthetic.csv")
    for kwargs in (dict(tobit_se="hc3"), dict(tobit_guard="drop_high_cens"),
                   dict(sigma_floor=0.01), dict(max_censored_fraction=0.7),
                   dict(rv_threshold=1e-5)):
        with pytest.raises(ValueError, match="only apply to censoring='tobit'"):
            stage_one(rows, **kwargs)


def test_stage_one_tobit_se_opt_in_and_diagnostics():
    rows = _tobit_rows()
    base = stage_one(rows, censoring="tobit")
    opt = stage_one(rows, censoring="tobit", tobit_se="hc3")
    assert len(opt) == len(base) == 6
    for a, b in zip(base, opt):
        assert b["slope"] == pytest.approx(a["slope"], rel=CLOSED_FORM)
        assert b["se_observed"] == pytest.approx(np.sqrt(a["variance"]), rel=CLOSED_FORM)
        assert isinstance(b["sigma_at_bound"], bool)
        assert isinstance(b["se_fallback"], bool)
        assert b["variance"] > 0 and np.isfinite(b["variance"])
        assert "se_observed" not in a
    assert opt[5]["se_fallback"] is True
    assert opt[5]["variance"] == pytest.approx(base[5]["variance"], rel=CLOSED_FORM)
    sand = stage_one(rows, censoring="tobit", tobit_se="sandwich")
    assert sand[5]["se_fallback"] is False
    assert sand[5]["variance"] != pytest.approx(base[5]["variance"], rel=OPTIMIZER)
    assert getattr(opt, "meta", {})["n_dropped"] == 0
    json.dumps([dict(x) for x in opt], allow_nan=False)


def test_stage_one_tobit_guard_drops_groups_and_reports_metadata():
    rows = _tobit_rows(extra_high_cens=True, extra_sigma_bound=True)
    base = stage_one(rows, censoring="tobit")
    assert len(base) == 8
    assert getattr(base, "meta", {})["n_total"] == 8
    high = stage_one(rows, censoring="tobit", tobit_guard="drop_high_cens")
    assert len(high) == 7
    assert "6" not in {x["group"] for x in high}
    for x in high:
        assert x["se_observed"] is not None and x["se_observed"] > 0
        assert x["se_observed"] == pytest.approx(np.sqrt(x["variance"]), rel=CLOSED_FORM)
        assert x["se_fallback"] is False
    assert getattr(high, "meta", {}) == {"n_total": 8, "n_groups": 7, "n_dropped": 1,
                                         "n_dropped_unusable": 0, "n_dropped_guard": 1}
    sigma = stage_one(rows, censoring="tobit", tobit_guard="drop_sigma_bound")
    assert len(sigma) == 7
    assert "7" not in {x["group"] for x in sigma}
    assert getattr(sigma, "meta", {})["n_dropped_guard"] == 1
    for x in sigma:
        assert x["se_observed"] is not None and x["se_observed"] > 0
    both = stage_one(rows, censoring="tobit", tobit_guard="drop_sigma_bound_or_high_cens")
    assert len(both) == 6
    assert getattr(both, "meta", {})["n_dropped_guard"] == 2
    loose = stage_one(rows, censoring="tobit", tobit_guard="drop_high_cens",
                      max_censored_fraction=0.9)
    assert len(loose) == 8


def test_stage_one_tobit_rejects_invalid_guard_arguments():
    rows = _tobit_rows()
    with pytest.raises(ValueError, match="guard must be"):
        stage_one(rows, censoring="tobit", tobit_guard="bad")
    with pytest.raises(ValueError, match="se_method must be"):
        stage_one(rows, censoring="tobit", tobit_se="bad")
    with pytest.raises(ValueError, match="max_censored_fraction"):
        stage_one(rows, censoring="tobit", tobit_guard="drop_high_cens",
                  max_censored_fraction=0.0)
    with pytest.raises(ValueError, match="rv_threshold"):
        stage_one(rows, censoring="tobit", tobit_guard="drop_rv", rv_threshold=-1.0)


# --------------------------------------------------------------------------- #
# analyze: default path, opt-in metadata, strict JSON
# --------------------------------------------------------------------------- #

def test_analyze_tobit_default_has_no_new_keys():
    rows = _tobit_rows()
    r = analyze(rows, "adaptive-eb", censoring="tobit")
    assert "stage_one_tobit" not in r
    assert list(r) == BASELINE_ANALYZE_KEYS
    assert r["status"] == "GRID_CONSISTENT"
    assert r["sse"] == pytest.approx(2.033374540618296, rel=OPTIMIZER)
    assert r["parameters"]["psiMax"] == pytest.approx(0.5667275492500655, rel=OPTIMIZER)
    assert r["parameters"]["kappa"] == pytest.approx(1.0874353043046778, rel=OPTIMIZER)
    assert r["parameters"]["zMIC"] == pytest.approx(5.089475586729136, rel=OPTIMIZER)
    assert r == analyze(rows, "adaptive-eb", censoring="tobit", tobit_se="observed",
                        tobit_guard="none", sigma_floor=1e-4)
    json.dumps(r, allow_nan=False)


def test_analyze_tobit_opt_in_metadata_and_strict_json():
    rows = _tobit_rows(extra_high_cens=True)
    r = analyze(rows, "adaptive-eb", censoring="tobit", tobit_se="hc3",
                tobit_guard="drop_high_cens", sigma_floor=0.01)
    assert r["status"] == "GRID_CONSISTENT"
    assert r["stage_one_censoring"] == "tobit"
    meta = r["stage_one_tobit"]
    assert meta["se_method"] == "hc3"
    assert meta["guard"] == "drop_high_cens"
    assert meta["sigma_floor"] == pytest.approx(0.01, rel=CLOSED_FORM)
    assert meta["n_total"] == 7 and meta["n_groups"] == 6
    assert meta["n_dropped"] == 1 and meta["n_dropped_guard"] == 1
    assert meta["n_dropped_unusable"] == 0
    assert len(r["groups"]) == 6
    assert all("se_observed" in g and "sigma_at_bound" in g and "se_fallback" in g
               for g in r["groups"])
    assert all(np.isfinite(g["variance"]) and g["variance"] > 0 for g in r["groups"])
    assert all(np.isfinite(v) for v in r["parameters"].values())
    assert any(tok in r["limitations"] for tok in ("stage_one_tobit", "tobit_se", "tobit_guard"))
    json.dumps(r, allow_nan=False)


def test_analyze_ols_rejects_tobit_options():
    rows = _rows("r02_synthetic.csv")
    for kwargs in (dict(tobit_se="hc3"), dict(tobit_guard="drop_high_cens"),
                   dict(sigma_floor=0.01)):
        with pytest.raises(ValueError, match="tobit"):
            analyze(rows, "OLS", **kwargs)


def test_cli_default_json_unchanged_and_tobit_opt_in(monkeypatch, tmp_path):
    import validation.models.two_stage_regoes as ts
    rows = _rows("r02_synthetic.csv")
    out_default = tmp_path / "default.json"
    monkeypatch.setattr(sys, "argv", ["two_stage_regoes", str(DATASETS / "r02_synthetic.csv"),
                                      "--method", "adaptive-eb", "--out", str(out_default)])
    assert ts.main() == 0
    payload = json.loads(out_default.read_text())
    expected = json.loads(json.dumps(analyze(rows, "adaptive-eb"), allow_nan=False))
    assert payload == expected
    assert "stage_one_tobit" not in payload
    tobit_csv = tmp_path / "tobit.csv"
    _write_rows_csv(_tobit_rows(extra_high_cens=True), tobit_csv)
    out_tobit = tmp_path / "tobit.json"
    monkeypatch.setattr(sys, "argv", ["two_stage_regoes", str(tobit_csv), "--method", "adaptive-eb",
                                      "--censoring", "tobit", "--tobit-se", "hc3",
                                      "--tobit-guard", "drop_high_cens", "--sigma-floor", "0.01",
                                      "--out", str(out_tobit)])
    assert ts.main() == 0
    tobit_payload = json.loads(out_tobit.read_text())
    assert tobit_payload["stage_one_censoring"] == "tobit"
    assert tobit_payload["stage_one_tobit"]["se_method"] == "hc3"
    assert tobit_payload["stage_one_tobit"]["guard"] == "drop_high_cens"
    assert tobit_payload["stage_one_tobit"]["n_dropped_guard"] == 1


# --------------------------------------------------------------------------- #
# r07_tobit_lod: default/opt-in fields, tasks, summary, CLI
# --------------------------------------------------------------------------- #

def test_tobit_lod_trial_default_and_opt_in_fields():
    base = trial((0, 12, 0))
    assert len(base) == 5
    assert set(base[0]) == TRIAL_KEYS
    assert any(r["valid"] for r in base)
    task = _tasks(1, 0, ("adaptive-eb",), False, tobit_se="hc3",
                  tobit_guard="drop_high_cens", sigma_floor=0.01)[0]
    opt = trial(task)
    assert len(opt) == 1
    assert set(opt[0]) == TRIAL_KEYS
    base_ae = [r for r in base if r["method"] == "adaptive-eb"][0]
    assert opt[0]["method"] == "adaptive-eb"
    assert opt[0]["dropped_groups"] >= base_ae["dropped_groups"]
    assert opt[0]["n_groups"] <= base_ae["n_groups"]
    if opt[0]["valid"]:
        assert 0.0 <= opt[0]["coverage_f"] <= 1.0
        assert np.isfinite(opt[0]["rel_rmse"])


def test_tobit_lod_trial_guard_too_few_groups_returns_invalid():
    task = (0, 5, 0, ("adaptive-eb",), False, "observed", "drop_high_cens", 1e-4, 0.01, 1e-4)
    rows = trial(task)
    assert len(rows) == 1
    assert rows[0]["valid"] is False and rows[0]["reason"] == "too_few_groups"
    assert rows[0]["n_groups"] == 0 and rows[0]["dropped_groups"] == 21


def test_tobit_lod_tasks_default_and_opt_in():
    t0 = _tasks(20)
    assert len(t0) == 800
    assert t0[0][:3] == (0, 5, 0)
    assert t0[-1][:3] == (7, 40, 19)
    assert all(not t[4] for t in t0)
    assert all(t[5:] in ((), ("observed", "none", 1e-4)) for t in t0)
    t1 = _tasks(2, 5, ("adaptive-eb",), False, tobit_se="hc3",
                tobit_guard="drop_high_cens", sigma_floor=0.01)
    assert len(t1) == 8 * 5 * 2
    assert all(t[3] == ("adaptive-eb",) and not t[4] for t in t1)
    assert all(t[5:8] == ("hc3", "drop_high_cens", 0.01) for t in t1)
    assert all(t[8:] == (0.8, 1e-4) for t in t1)


def test_tobit_lod_summary_columns_default_and_opt_in():
    d = pd.DataFrame(trial((0, 12, 0)))
    s = _summary_rows(d, False)[0]
    assert list(s) == ["m", "method", "n_total", "n_valid", "valid_rate", "coverage_f",
                       "coverage_mhk", "joint_f", "boundary_rate", "rel_rmse",
                       "mean_dropped_groups"]
    task = _tasks(1, 0, ("adaptive-eb",), False, tobit_se="hc3")[0]
    d2 = pd.DataFrame(trial(task))
    s2 = _summary_rows(d2, False)[0]
    assert list(s2) == list(s)


def test_tobit_lod_cli_default_payload_and_opt_in_passthrough(monkeypatch, tmp_path):
    import validation.research_replication.r07_tobit_lod as lod
    calls = []

    def fake_trial(task, *args, **kwargs):
        calls.append((task, args, kwargs))
        return [dict(scenario=1, m=5, replicate=0, method="adaptive-eb", valid=True, reason="",
                     dropped_groups=0, n_groups=10, coverage_f=1.0, coverage_mhk=1.0,
                     joint_f=1.0, boundary=0.0, rel_rmse=0.0)]

    monkeypatch.setattr(lod, "trial", fake_trial)
    out1 = tmp_path / "default"
    monkeypatch.setattr(sys, "argv", ["r07_tobit_lod.py", "--replicates", "1", "--workers", "1",
                                      "--methods", "adaptive-eb", "--out", str(out1)])
    lod.main()
    payload = json.loads((out1 / "r07_tobit_lod.json").read_text())
    assert payload["kind"] == "ecolab.research.r07_tobit_lod"
    assert payload["replicates"] == 1 and payload["methods"] == ["adaptive-eb"]
    assert "tobit_se" not in payload and "tobit_guard" not in payload and "sigma_floor" not in payload
    assert len(calls) == 8 * 5 * 1
    calls.clear()
    out2 = tmp_path / "optin"
    monkeypatch.setattr(sys, "argv", ["r07_tobit_lod.py", "--replicates", "1", "--workers", "1",
                                      "--methods", "adaptive-eb", "--tobit-se", "hc3",
                                      "--tobit-guard", "drop_high_cens", "--sigma-floor", "0.01",
                                      "--out", str(out2)])
    lod.main()
    assert len(calls) == 8 * 5 * 1
    task, args, kwargs = calls[0]
    flat = list(task) + list(args) + list(kwargs.values())
    assert "hc3" in flat and "drop_high_cens" in flat
    assert any(x == 0.01 or x == "0.01" for x in flat)
    opt_payload = json.loads((out2 / "r07_tobit_lod.json").read_text())
    assert opt_payload["tobit_se"] == "hc3"
    assert opt_payload["tobit_guard"] == "drop_high_cens"
    assert opt_payload["sigma_floor"] == pytest.approx(0.01, rel=CLOSED_FORM)
    assert "Stage-one Tobit opt-in" in opt_payload["note"]
