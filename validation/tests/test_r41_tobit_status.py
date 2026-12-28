"""Tests for R41/C2: Tobit status naming and convergence classification.

Covers the status vocabulary of ``tobit_slope`` / ``stage_one(censoring='tobit')``:
``tobit`` (converged, including line-search termination within tolerance),
``tobit_lnsrch`` (line-search termination outside tolerance), ``tobit_maxiter``
(iteration/evaluation limit), ``tobit_singular`` (singular observed information),
plus the unchanged ``ols``, ``unbounded`` and ``failed`` statuses.  Also checks
the Foerster (2016) Tobit parity summary under the new classification and the
guard semantics for non-converged fits.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.optimize import minimize

import validation.models.two_stage_regoes as ts
from validation.models.two_stage_regoes import (
    _classify_tobit_status,
    _tobit_nonconverged,
    _tobit_projected_gradient_norm,
    _tobit_relative_newton_decrement,
    _tobit_relative_objective_change,
    analyze,
    predict_params,
    stage_one,
    tobit_slope,
)
from validation.research_replication.r06_real_data import load_observations, paper_stage_rows
from validation.tests._tol import BOUNDARY_ABS, CLOSED_FORM, OPTIMIZER

DATASETS = Path(__file__).parents[1] / "datasets"
FOERSTER = DATASETS / "foerster-2016-timekill-v1"

TOBIT_KEYS = ["slope", "se", "residual_variance", "df", "n", "n_censored",
              "status", "log_sigma"]
STAGE_ONE_KEYS = [
    "group", "concentration", "slope", "variance", "df", "sxx", "residual_variance",
    "lag1_autocorrelation", "durbin_watson", "curvature_t", "curvature_p", "hc3_variance",
    "hc3_ratio", "repeated_minimum", "minimum_count", "n_censored", "status",
]


def _r19_rows():
    """The six-group censored fixture from test_r19_engine_fuzz (seed 21)."""
    concentrations = np.geomspace(0.05, 8.0, 6)
    times = [0.0, 1.0, 2.0, 3.0]
    truth = np.log([4.0, 0.05, 6.0, 1.5])
    rng = np.random.default_rng(21)
    rows = []
    for group, concentration in enumerate(concentrations):
        slope = float(predict_params(np.array([concentration]), truth)[0])
        for time_h in times:
            y = 2.0 + slope * float(time_h) + rng.normal(0.0, 0.08)
            cens = int(group) % 2 == 0 and time_h >= 2.0
            rows.append(dict(group=str(group), concentration_mg_l=repr(float(concentration)),
                             time_h=repr(float(time_h)), log10_cfu_ml=repr(float(y)),
                             censoring=("left" if cens else "none")))
    return rows


def _mixed_rows():
    """Five uncensored groups plus one censored group (for guard tests)."""
    t = np.array([0.0, 1.0, 2.0, 3.0])
    noise = np.array([0.05, -0.05, 0.05, -0.05])
    rows = []
    for g in range(5):
        conc = 0.1 * (g + 1)
        y = 5.0 - 0.5 * t + 0.01 * g + noise
        for tk, yk in zip(t, y):
            rows.append(dict(group=f"ols{g}", concentration_mg_l=repr(float(conc)),
                             time_h=repr(float(tk)), log10_cfu_ml=repr(float(yk)),
                             censoring="none", censored=0))
    y_c = np.array([5.0, 4.5, 4.0, 3.5])
    for tk, yk, ck in zip(t, y_c, [False, False, True, True]):
        rows.append(dict(group="cens", concentration_mg_l="1.0", time_h=repr(float(tk)),
                         log10_cfu_ml=repr(float(yk)),
                         censoring=("left" if ck else "none"), censored=int(ck)))
    return rows


def _fake_result(x, fun, jac, status, message, success):
    return SimpleNamespace(x=np.asarray(x, float), fun=float(fun), jac=np.asarray(jac, float),
                           nit=5, nfev=10, njev=10, status=status, message=message,
                           success=success)


# --------------------------------------------------------------------------- #
# Classification helper branches
# --------------------------------------------------------------------------- #

def test_classify_status_branches():
    assert _classify_tobit_status(True, 0, "CONVERGENCE", 0.0, 0.0, 0.0, True) == "tobit"
    assert _classify_tobit_status(True, 0, "CONVERGENCE", 0.0, 0.0, 0.0, False) == "tobit_singular"
    assert _classify_tobit_status(
        False, 1, "STOP: TOTAL NO. of ITERATIONS REACHED LIMIT", 0.0, 0.0, 0.0, True
    ) == "tobit_maxiter"
    assert _classify_tobit_status(
        False, 1, "STOP: TOTAL NO. of f AND g EVALUATIONS EXCEEDS LIMIT", 0.0, 0.0, 0.0, True
    ) == "tobit_maxiter"
    lnsrch = "ABNORMAL_TERMINATION_IN_LNSRCH"
    assert _classify_tobit_status(False, 2, lnsrch, 1e-9, 1.0, 1.0, True) == "tobit"
    assert _classify_tobit_status(False, 2, lnsrch, 1.0, 1e-13, 1.0, True) == "tobit"
    assert _classify_tobit_status(False, 2, lnsrch, 1.0, 1.0, 1e-13, True) == "tobit"
    assert _classify_tobit_status(False, 2, lnsrch, 1.0, 1.0, 1.0, True) == "tobit_lnsrch"
    assert _classify_tobit_status(False, 2, lnsrch, 1.0, 1.0, 1.0, False) == "tobit_singular"
    # maxiter takes precedence over the tolerance checks
    assert _classify_tobit_status(
        False, 1, "STOP: TOTAL NO. of ITERATIONS REACHED LIMIT", 0.0, 0.0, 0.0, True
    ) == "tobit_maxiter"


def test_projected_gradient_and_relative_measures():
    bounds = [(-30, 30), (-50, 50), (np.log(1e-4), np.log(20))]
    x = np.array([-30.0, 0.0, np.log(1e-4)])
    g = np.array([1.0, -2.0, 3.0])
    assert _tobit_projected_gradient_norm(x, g, bounds) == 2.0
    x = np.array([30.0, 0.0, np.log(20)])
    g = np.array([-1.0, 2.0, -3.0])
    assert _tobit_projected_gradient_norm(x, g, bounds) == 2.0
    assert _tobit_projected_gradient_norm(np.array([0.0, 0.0, 0.0]),
                                          np.zeros(3), bounds) == 0.0

    assert _tobit_relative_objective_change(10.0, 9.0) == pytest.approx(0.1)
    assert _tobit_relative_objective_change(10.0, None) == float("inf")
    assert _tobit_relative_objective_change(float("nan"), 1.0) == float("inf")

    cov = np.eye(3)
    assert _tobit_relative_newton_decrement(np.array([1.0, 0.0, 0.0]), cov, 10.0) == pytest.approx(0.05)
    assert _tobit_relative_newton_decrement(np.array([1.0, 0.0, 0.0]), -np.eye(3), 10.0) == float("inf")

    assert _tobit_nonconverged("tobit_maxiter")
    assert _tobit_nonconverged("tobit_lnsrch")
    assert not _tobit_nonconverged("tobit")
    assert not _tobit_nonconverged("tobit_singular")


# --------------------------------------------------------------------------- #
# Integration: converged and line-search-within-tolerance statuses
# --------------------------------------------------------------------------- #

def test_converged_and_line_search_within_tolerance_are_tobit():
    rows = _r19_rows()
    groups = stage_one(rows, censoring="tobit")
    assert [g["status"] for g in groups] == ["tobit", "ols", "tobit", "ols", "tobit", "ols"]
    # group 4 is the former tobit_maxiter line-search termination; it is now
    # classified as converged and keeps its numerical fit.
    g4 = groups[4]
    assert g4["status"] == "tobit"
    assert g4["slope"] == pytest.approx(-2.8764379002860667, rel=OPTIMIZER)
    assert g4["variance"] == pytest.approx(0.029008911985644842 ** 2, rel=OPTIMIZER)
    # the guard no longer drops a line-search termination that is within tolerance
    kept = stage_one(rows, censoring="tobit", tobit_guard="drop_maxiter")
    assert len(kept) == 6
    assert getattr(kept, "meta", {})["n_dropped_guard"] == 0
    kept_deg = stage_one(rows, censoring="tobit", tobit_guard="drop_degenerate")
    assert len(kept_deg) == 6
    assert getattr(kept_deg, "meta", {})["n_dropped_guard"] == 0


def test_foerster_tobit_parity_under_new_status():
    obs = load_observations(FOERSTER)
    ref = {(r["file"], float(r["dose"])): r
           for r in csv.DictReader((FOERSTER / "stage1-slopes-r.csv").open())}
    files = sorted({r["file"] for r in obs})
    statuses = {}
    n_cmp = n_unbounded = n_skip = 0
    max_slope = max_se = 0.0
    for f in files:
        for dose, pts in sorted(paper_stage_rows(obs, f).items()):
            t = [p[0] for p in pts]
            y = [p[1] for p in pts]
            cens = [p[2] for p in pts]
            out = tobit_slope(t, y, cens)
            statuses[out["status"]] = statuses.get(out["status"], 0) + 1
            r = ref[(f, float(dose))]
            if out["status"] == "unbounded":
                n_unbounded += 1
            elif r["slope"] == "NA" or r["se"] == "NA":
                n_skip += 1
            else:
                n_cmp += 1
                max_slope = max(max_slope, abs(out["slope"] - float(r["slope"])))
                max_se = max(max_se, abs(out["se"] - float(r["se"])) / float(r["se"]))
    assert statuses == {"ols": 219, "tobit": 35, "unbounded": 3}
    assert n_cmp == 246 and n_unbounded == 3 and n_skip == 8
    assert max_slope < 1e-6 and max_se < 1e-6
    assert max_slope == pytest.approx(1.242004801227381e-07, abs=BOUNDARY_ABS)
    assert max_se == pytest.approx(1.26099808530104e-07, abs=BOUNDARY_ABS)
    # the former tobit_maxiter group (19_3 Gen 1.25) is converged and unchanged
    pts = paper_stage_rows(obs, "19_3_2015_WT_Gen.txt")[1.25]
    out = tobit_slope([p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts])
    assert out["status"] == "tobit"
    assert out["slope"] == pytest.approx(-3.1422373647379866, rel=OPTIMIZER)
    assert out["se"] == pytest.approx(1.0176861485983077, rel=OPTIMIZER)
    # the three all-censored groups remain unbounded
    for f, dose in (("19_3_2015_WT_Gen.txt", 2.5), ("19_3_2015_WT_Spec.txt", 50.0),
                    ("22_3_2015_WT_CIP.txt", 0.15625)):
        pts = paper_stage_rows(obs, f)[dose]
        out = tobit_slope([p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts])
        assert out["status"] == "unbounded" and out["slope"] is None and out["se"] is None


# --------------------------------------------------------------------------- #
# Integration: line-search outside tolerance, maxiter, singular, failed
# --------------------------------------------------------------------------- #

def test_line_search_outside_tolerance_is_tobit_lnsrch_and_guard_drops():
    t = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([5.0, 4.5, 4.0, 3.5])
    cens = np.array([False, False, True, True])
    x0 = np.array([5.0, -0.5, np.log(0.5)])
    fun = float(ts._tobit_nll_grad(x0, t, y, cens, np.where(cens, y, 0.0))[0])
    fake = _fake_result(x0, fun, [1e3, 1e3, 1e3], 2, "ABNORMAL_TERMINATION_IN_LNSRCH", False)
    orig = ts.minimize
    ts.minimize = lambda *args, **kwargs: fake
    try:
        out = tobit_slope(t, y, cens)
        assert list(out) == TOBIT_KEYS
        assert out["status"] == "tobit_lnsrch"
        assert out["slope"] == pytest.approx(-0.5, rel=CLOSED_FORM)
        assert out["se"] is not None and np.isfinite(out["se"]) and out["se"] > 0
        assert out["residual_variance"] == pytest.approx(0.25, rel=CLOSED_FORM)
        json.dumps(out, allow_nan=False)

        rows = _mixed_rows()
        groups = stage_one(rows, censoring="tobit")
        assert len(groups) == 6
        assert groups[-1]["group"] == "cens" and groups[-1]["status"] == "tobit_lnsrch"
        for guard in ("drop_maxiter", "drop_degenerate", "drop_rv_or_maxiter"):
            kept = stage_one(rows, censoring="tobit", tobit_guard=guard)
            assert len(kept) == 5
            assert "cens" not in {g["group"] for g in kept}
            assert getattr(kept, "meta", {})["n_dropped_guard"] == 1
    finally:
        ts.minimize = orig


def test_iteration_limit_is_tobit_maxiter_and_guard_drops():
    t = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([5.0, 4.5, 4.0, 3.5])
    cens = np.array([False, False, True, True])
    x0 = np.array([5.0, -0.5, np.log(0.5)])
    fun = float(ts._tobit_nll_grad(x0, t, y, cens, np.where(cens, y, 0.0))[0])
    fake = _fake_result(x0, fun, [0.0, 0.0, 0.0], 1,
                        "STOP: TOTAL NO. of ITERATIONS REACHED LIMIT", False)
    orig = ts.minimize
    ts.minimize = lambda *args, **kwargs: fake
    try:
        out = tobit_slope(t, y, cens)
        assert out["status"] == "tobit_maxiter"
        assert out["slope"] == pytest.approx(-0.5, rel=CLOSED_FORM)
        rows = _mixed_rows()
        groups = stage_one(rows, censoring="tobit")
        assert groups[-1]["status"] == "tobit_maxiter"
        kept = stage_one(rows, censoring="tobit", tobit_guard="drop_maxiter")
        assert len(kept) == 5 and "cens" not in {g["group"] for g in kept}
        assert getattr(kept, "meta", {})["n_dropped_guard"] == 1
    finally:
        ts.minimize = orig


def test_singular_information_is_tobit_singular_and_takes_precedence():
    t = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([5.0, 4.5, 4.0, 3.5])
    cens = np.array([False, False, True, True])
    # Constructively singular fixture: exact linear trend censored at the LOD
    # with a large sigma floor gives a negative slope variance from pinv on
    # both macOS arm64 and Linux x86_64 (deterministic tobit_singular).
    t7 = np.linspace(0.0, 6.0, 7)
    y7 = np.maximum(5.0 - 1.0 * t7, 2.0)
    cens7 = (5.0 - 1.0 * t7) <= 2.0
    out = tobit_slope(t7, y7, cens7, sigma_floor=5.0)
    assert out["status"] == "tobit_singular"
    assert out["se"] is None and out["se_observed"] is None
    assert out["se_fallback"] is True
    assert out["sigma_at_bound"] is True
    json.dumps(out, allow_nan=False)
    # Deterministic singular observed information: zero Hessian -> pinv gives vb=0.
    orig_hessian = ts._tobit_hessian
    ts._tobit_hessian = lambda *args, **kwargs: np.zeros((3, 3))
    try:
        singular = tobit_slope(t, y, cens, sigma_floor=0.05)
        assert singular["status"] == "tobit_singular"
        assert singular["se"] is None and singular["se_observed"] is None
        assert singular["se_fallback"] is True
        assert singular["sigma_at_bound"] is True
        json.dumps(singular, allow_nan=False)
    finally:
        ts._tobit_hessian = orig_hessian
    # singular information takes precedence over a line-search termination
    x0 = np.array([5.0, -0.5, np.log(0.5)])
    fun = float(ts._tobit_nll_grad(x0, t, y, cens, np.where(cens, y, 0.0))[0])
    fake = _fake_result(x0, fun, [1e3, 1e3, 1e3], 2, "ABNORMAL_TERMINATION_IN_LNSRCH", False)
    orig_minimize = ts.minimize
    ts.minimize = lambda *args, **kwargs: fake
    ts._tobit_hessian = lambda *args, **kwargs: np.zeros((3, 3))
    try:
        out2 = tobit_slope(t, y, cens, sigma_floor=0.05)
        assert out2["status"] == "tobit_singular"
        assert out2["se"] is None
    finally:
        ts.minimize = orig_minimize
        ts._tobit_hessian = orig_hessian


def test_ols_unbounded_and_failed_statuses_unchanged():
    t = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([5.0, 4.5, 4.0, 3.5])
    ols = tobit_slope(t, y, [False] * 4)
    assert ols["status"] == "ols"
    unbounded = tobit_slope(t, np.full(4, 2.0), [True] * 4)
    assert unbounded["status"] == "unbounded" and unbounded["slope"] is None
    fake = SimpleNamespace(fun=float("nan"), x=np.zeros(3), jac=np.zeros(3), nit=0,
                           nfev=0, njev=0, status=2, message="ABNORMAL_TERMINATION_IN_LNSRCH",
                           success=False)
    orig = ts.minimize
    ts.minimize = lambda *args, **kwargs: fake
    try:
        failed = tobit_slope(t, y, [False, False, True, True])
        assert failed["status"] == "failed"
        assert failed["slope"] is None and failed["se"] is None
    finally:
        ts.minimize = orig


# --------------------------------------------------------------------------- #
# Backward-compatible schema and opt-in fields
# --------------------------------------------------------------------------- #

def test_status_schema_and_opt_in_fields_backward_compatible():
    rows = _r19_rows()
    groups = stage_one(rows, censoring="tobit")
    assert list(groups[0]) == STAGE_ONE_KEYS
    assert all("se_observed" not in g and "sigma_at_bound" not in g and "se_fallback" not in g
               for g in groups)
    t = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([5.0, 4.5, 4.0, 3.5])
    cens = np.array([False, False, True, True])
    base = tobit_slope(t, y, cens)
    assert list(base) == TOBIT_KEYS
    assert base["status"] in {"tobit", "tobit_lnsrch", "tobit_maxiter", "tobit_singular"}
    opt = tobit_slope(t, y, cens, se_method="hc3")
    assert list(opt) == TOBIT_KEYS + ["se_method", "se_observed", "sigma_at_bound", "se_fallback"]
    assert opt["se_method"] == "hc3"
    assert isinstance(opt["se_observed"], float)
    assert isinstance(opt["sigma_at_bound"], bool)
    assert isinstance(opt["se_fallback"], bool)
    json.dumps(opt, allow_nan=False)
    result = analyze(rows, "adaptive-eb", censoring="tobit")
    assert result["stage_one_censoring"] == "tobit"
    assert all(g["status"] in {"ols", "tobit", "tobit_lnsrch", "tobit_maxiter", "tobit_singular"}
               for g in result["groups"])
    json.dumps(result, allow_nan=False)
