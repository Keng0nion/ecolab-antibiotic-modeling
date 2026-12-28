"""Tests for R08: validation-script correctness, API boundaries, reproducibility."""
import json
import math
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import f as f_dist

from validation.models.two_stage_regoes import (
    H, L, NAMES, SIGN, _Profile, _find_endpoint, _heterogeneity, analyze,
    fit_f_dist_robustly, model_jac, predict, predict_params, stage_one, tobit_slope,
)
from validation.tests._tol import (
    CLOSED_FORM,
    CROSS_PLATFORM_SERIALIZATION,
    EXACT,
    NUMERICAL,
    OPTIMIZER,
)

ROOT = Path(__file__).parents[2]


# --------------------------------------------------------------------------- #
# A13: tobit_slope input validation and valid paths
# --------------------------------------------------------------------------- #

def test_tobit_slope_rejects_invalid_inputs():
    with pytest.raises(ValueError, match="at least 3 observations"):
        tobit_slope([0.0, 1.0], [1.0, 2.0], [False, False])
    with pytest.raises(ValueError, match="at least 2 distinct time points"):
        tobit_slope([0.0, 0.0, 0.0], [1.0, 2.0, 3.0], [False, False, False])
    with pytest.raises(ValueError, match="finite"):
        tobit_slope([0.0, 1.0, 2.0], [1.0, float("nan"), 3.0], [False, False, False])
    with pytest.raises(ValueError, match="same length"):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0], [False, False, False])
    with pytest.raises(ValueError, match="same length as t"):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], [False, False])
    with pytest.raises(ValueError, match="boolean or 0/1"):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], ["bad", False, False])
    with pytest.raises(ValueError, match="boolean or 0/1"):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], [2, 0, 0])
    with pytest.raises(ValueError, match="lod must be finite"):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], [False, False, False], lod=float("nan"))
    with pytest.raises(ValueError, match="scalar or have the same length"):
        tobit_slope([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], [False, False, False], lod=[1.0, 2.0])


def test_tobit_slope_uncensored_ols_path_matches_manual():
    t = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    y = np.array([1.0, 2.0, 4.0, 3.0, 5.0])
    out = tobit_slope(t, y, [False] * 5)
    tc = t - t.mean()
    sxx = tc @ tc
    slope = tc @ y / sxx
    resid = y - y.mean() - slope * tc
    s2 = resid @ resid / (len(t) - 2)
    assert out["status"] == "ols"
    assert out["n"] == 5 and out["n_censored"] == 0 and out["df"] == 3
    assert out["slope"] == pytest.approx(slope, rel=CLOSED_FORM)
    assert out["se"] == pytest.approx(math.sqrt(s2 / sxx), rel=CLOSED_FORM)
    assert out["residual_variance"] == pytest.approx(s2, rel=CLOSED_FORM)


def test_tobit_slope_explicit_lod_scalar_and_array_agree():
    t = np.linspace(0.0, 6.0, 7)
    rng = np.random.default_rng(1)
    y = np.maximum(5.0 - 0.6 * t + rng.normal(0.0, 0.25, len(t)), 2.0)
    cens = y <= 2.0
    scalar = tobit_slope(t, y, cens, lod=2.0)
    array = tobit_slope(t, y, cens, lod=[2.0] * len(t))
    assert scalar == array
    # L-BFGS-B can stop with ABNORMAL line-search termination at the optimum on
    # some platforms (last-ulp differences in the normal draws); the legacy
    # status vocabulary labels that tobit_maxiter rather than tobit.  Accept
    # either converged-fit label and verify the estimates are the expected MLE.
    assert scalar["status"] in ("tobit", "tobit_maxiter")
    assert scalar["n_censored"] == int(cens.sum())
    assert np.isfinite(scalar["slope"]) and scalar["se"] is not None and scalar["se"] > 0
    assert scalar["residual_variance"] is not None and scalar["residual_variance"] > 0
    assert scalar["slope"] == pytest.approx(-0.6064119631113265, rel=OPTIMIZER)
    assert scalar["se"] == pytest.approx(0.0435063803683706, rel=OPTIMIZER)


def test_tobit_slope_accepts_integer_censoring_flags():
    t = np.linspace(0.0, 6.0, 7)
    rng = np.random.default_rng(1)
    y = np.maximum(5.0 - 0.6 * t + rng.normal(0.0, 0.25, len(t)), 2.0)
    cens = (y <= 2.0).astype(int)
    out = tobit_slope(t, y, cens)
    bool_out = tobit_slope(t, y, cens.astype(bool))
    assert out["status"] in ("tobit", "tobit_maxiter") and out["n_censored"] == int(cens.sum())
    assert out["slope"] == pytest.approx(bool_out["slope"], rel=CLOSED_FORM)
    assert out["se"] == pytest.approx(bool_out["se"], rel=CLOSED_FORM)


# --------------------------------------------------------------------------- #
# A8: strict exact-fit status, profile endpoint, robust F distribution edges
# --------------------------------------------------------------------------- #

def test_exact_fit_status_is_exact_fit():
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 20)]
    truth = np.array([0.4, -1.2, 1.4, 1.0])
    t = np.linspace(0.0, 1.0, 6)
    rows = []
    for g, conc in enumerate(c):
        for tk in t:
            rows.append(dict(group=str(g), concentration_mg_l=repr(float(conc)),
                             time_h=repr(float(tk)),
                             log10_cfu_ml=repr(float(2.0 + float(predict_params(np.array([conc]), truth)[0]) * tk)),
                             censoring="none"))
    res = analyze(rows, "OLS")
    assert res["status"] == "EXACT_FIT"
    assert res["sse"] < 1e-25
    json.dumps(res, allow_nan=False)


def test_find_endpoint_at_bound_and_linear_crossing():
    class BoundProfile:
        j = 0
        z_best = np.array([L[0], 0.0, 0.0, 0.0])

        def delta(self, q):
            return 0.0

    q, at_bound, delta = _find_endpoint(BoundProfile(), 1.0, -1, 0.1)
    assert q == pytest.approx(L[0]) and at_bound is True and delta == 0.0

    class LinearProfile:
        j = 0
        z_best = np.array([0.0, 0.0, 0.0, 0.0])

        def delta(self, q):
            return abs(float(q)) * 10.0

    q, at_bound, delta = _find_endpoint(LinearProfile(), 1.0, +1, 0.1)
    assert at_bound is False
    assert q == pytest.approx(0.1, abs=OPTIMIZER)
    assert delta == pytest.approx(1.0, abs=NUMERICAL)


def test_fit_f_dist_robustly_edge_cases():
    one = fit_f_dist_robustly([1.0], [10.0])
    assert math.isnan(one["scale"]) and math.isnan(one["df2"])
    assert np.isnan(one["df2_shrunk"]).all()

    two = fit_f_dist_robustly([1.0, 2.0], [10.0, 10.0])
    assert two["scale"] == pytest.approx(1.5)
    assert math.isinf(two["df2"])
    assert np.array_equal(two["tail_p_value"], np.ones(2))

    mixed = fit_f_dist_robustly([1.0, np.nan, 2.0, 3.0], [10, 10, 10, 10])
    assert np.isfinite(mixed["scale"]) and np.isfinite(mixed["df2"])
    assert math.isnan(mixed["tail_p_value"][1]) and math.isnan(mixed["prob_outlier"][1])
    assert mixed["df2_shrunk"][1] == mixed["df2"]

    unequal = fit_f_dist_robustly([1.0, 2.0, 3.0, 4.0], [5, 10, 15, 20])
    assert np.isfinite(unequal["scale"]) and np.isfinite(unequal["df2"])

    invalid = fit_f_dist_robustly([np.nan, -1.0], [10, 10])
    assert math.isnan(invalid["scale"]) and np.isnan(invalid["df2_shrunk"]).all()


# --------------------------------------------------------------------------- #
# A8: stage_one input boundaries
# --------------------------------------------------------------------------- #

def _row(group, conc, t, y, censoring="none"):
    return dict(group=str(group), concentration_mg_l=repr(float(conc)),
                time_h=repr(float(t)), log10_cfu_ml=repr(float(y)), censoring=censoring)


def test_stage_one_rejects_invalid_inputs():
    with pytest.raises(ValueError, match="censoring must be"):
        stage_one([], censoring="bad")
    with pytest.raises(ValueError, match="Only uncensored"):
        stage_one([_row(0, 0.0, 0.0, 1.0, censoring="left")])
    with pytest.raises(ValueError, match="Invalid observation"):
        stage_one([_row(0, -1.0, 0.0, 1.0)])
    with pytest.raises(ValueError, match="Invalid observation"):
        stage_one([_row(0, 0.0, 0.0, float("nan"))])
    with pytest.raises(ValueError, match="Invalid independent trajectory"):
        stage_one([_row(0, 0.0, 0.0, 1.0), _row(0, 0.0, 1.0, 2.0)])
    with pytest.raises(ValueError, match="Invalid independent trajectory"):
        stage_one([_row(0, 0.0, 0.0, 1.0), _row(0, 0.0, 0.0, 2.0), _row(0, 0.0, 1.0, 3.0)])
    with pytest.raises(ValueError, match="Invalid independent trajectory"):
        stage_one([_row(0, 0.0, 0.0, 1.0), _row(0, 1.0, 1.0, 2.0), _row(0, 0.0, 2.0, 3.0)])
    few = [_row(g, float(g), float(k), 1.0 + k) for g in range(4) for k in range(3)]
    with pytest.raises(ValueError, match="at least five independent groups"):
        stage_one(few)


def test_stage_one_tobit_rejects_invalid_inputs():
    with pytest.raises(ValueError, match="on_unbounded must be"):
        stage_one([], censoring="tobit", on_unbounded="bad")
    with pytest.raises(ValueError, match="Invalid observation"):
        stage_one([_row(0, 0.0, -1.0, 1.0)], censoring="tobit")
    with pytest.raises(ValueError, match="Invalid censoring flag"):
        stage_one([_row(0, 0.0, 0.0, 1.0, censoring="maybe")], censoring="tobit")
    with pytest.raises(ValueError, match="Invalid independent trajectory"):
        stage_one([_row(0, 0.0, 0.0, 1.0), _row(0, 0.0, 1.0, 2.0)], censoring="tobit")
    with pytest.raises(ValueError, match="Invalid independent trajectory"):
        stage_one([_row(0, 0.0, 0.0, 1.0), _row(0, 0.0, 0.0, 2.0), _row(0, 0.0, 0.0, 3.0)],
                  censoring="tobit")
    with pytest.raises(ValueError, match="Invalid independent trajectory"):
        stage_one([_row(0, 0.0, 0.0, 1.0), _row(0, 1.0, 1.0, 2.0), _row(0, 0.0, 2.0, 3.0)],
                  censoring="tobit")


# --------------------------------------------------------------------------- #
# A8: analytic Jacobian at zero concentration
# --------------------------------------------------------------------------- #

def test_model_jacobian_matches_finite_difference_at_zero_concentration():
    c = np.array([0.0, 0.03, 0.3, 3.0, 30.0])
    z = np.log([0.4, 1.2, 1.4, 1.0])
    analytic = model_jac(c, z)
    h = 1e-6
    numeric = np.empty_like(analytic)
    for j in range(4):
        step = np.zeros(4)
        step[j] = h
        numeric[:, j] = (predict(c, z + step) - predict(c, z - step)) / (2 * h)
    assert np.isfinite(analytic).all()
    assert np.max(np.abs(analytic - numeric)) < 1e-6
    assert np.allclose(analytic[0, [1, 2, 3]], 0.0, atol=CLOSED_FORM)


# --------------------------------------------------------------------------- #
# A1: R05 validation threshold and DL denominator
# --------------------------------------------------------------------------- #

def test_r05_fcrit_and_dl_denominator_match_production():
    from validation.research_replication import r05_validation as r05
    assert r05._fcrit() == pytest.approx(float(f_dist.ppf(0.95, 1, 17)), rel=EXACT)
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 20)]
    z = np.log([0.4, 1.2, 1.4, 1.0])
    y = predict(c, z) + np.linspace(-0.01, 0.01, len(c))
    w = np.linspace(0.8, 1.2, len(c))
    sse = float(np.sum((w * (predict(c, z) - y)) ** 2))
    denom = r05._dl_denominator(c, y, w, z)
    het = _heterogeneity(c, y, w, z, sse, len(c) - 4)
    assert denom == pytest.approx(het["tau2_dl_denominator"], rel=CLOSED_FORM)


def test_r05_fit_none_branch_writes_four_parameter_rows(monkeypatch):
    from validation.research_replication import r05_validation as r05
    monkeypatch.setattr(r05, "fit_two_stage", lambda *args, **kwargs: None)
    rows = r05.trial((0, 5, "design", 0))
    assert len(rows) == len(r05.METHODS) * 4
    assert {r["parameter"] for r in rows} == set(NAMES)
    assert all(r["valid"] is False and math.isnan(r["estimate"]) for r in rows)


# --------------------------------------------------------------------------- #
# A2: Mammen multiplier variance
# --------------------------------------------------------------------------- #

def test_mammen_multiplier_has_unit_variance():
    from validation.research_replication.r07_wild_hc2_diagnostic import (
        MAMMEN_R, two_point_multiplier,
    )
    assert MAMMEN_R == pytest.approx(math.sqrt(5.0), rel=EXACT)
    rng = np.random.default_rng(20261231)
    v = two_point_multiplier(rng, 200_000, MAMMEN_R)
    assert abs(float(v.mean())) < 0.01
    assert abs(float(np.mean(v ** 2)) - 1.0) < 0.01
    v2 = two_point_multiplier(np.random.default_rng(1), 200_000, math.sqrt(2.0))
    assert float(np.mean(v2 ** 2)) == pytest.approx(0.25, abs=0.01)


# --------------------------------------------------------------------------- #
# A12: box relaxation restores module globals
# --------------------------------------------------------------------------- #

def test_box_relaxation_context_manager_restores_bounds():
    from validation.research_replication import r07_box_relaxation as box
    import validation.models.two_stage_regoes as ts
    old_L, old_H = ts.L.copy(), ts.H.copy()
    with box._box(True) as patched:
        assert np.array_equal(patched.L, box.L_RELAX)
        assert np.array_equal(patched.H, box.H_RELAX)
    assert np.array_equal(ts.L, old_L) and np.array_equal(ts.H, old_H)
    with box._box(False) as patched:
        assert np.array_equal(patched.L, np.log([.001, .001, .1, .0001]))
        assert np.array_equal(patched.H, np.log([5, 20, 8, 100]))
    assert np.array_equal(ts.L, old_L) and np.array_equal(ts.H, old_H)


# --------------------------------------------------------------------------- #
# A4: Tobit LOD simulation matches R06 lod truncation
# --------------------------------------------------------------------------- #

def test_tobit_lod_simulate_matches_r06_lod_truncation():
    from validation.research_replication.r06_validation import LOD_LOG10, simulate
    from validation.research_replication.r07_tobit_lod import simulate_lod
    for scenario, m, rep in ((0, 5, 0), (2, 12, 3)):
        rows, _, _ = simulate_lod(scenario, m, rep)
        r06_rows, _, _, _ = simulate(scenario, m, "lod", rep)
        assert len(rows) == len(r06_rows)
        for left, right in zip(rows, r06_rows):
            assert left["group"] == right["group"]
            assert left["concentration_mg_l"] == right["concentration_mg_l"]
            assert left["time_h"] == right["time_h"]
            assert left["log10_cfu_ml"] == right["log10_cfu_ml"]
            assert right["censoring"] == "none"
            assert left["censored"] == int(left["log10_cfu_ml"] <= LOD_LOG10)
            assert left["censoring"] == ("left" if left["censored"] else "none")


# --------------------------------------------------------------------------- #
# A3/A10: R07 evidence constants, keys, and failed-fit branch
# --------------------------------------------------------------------------- #

def test_r07_evidence_constants_and_refit_summary_keys():
    from validation.research_replication import r07_evidence as ev
    from validation.research_replication.r06_validation import TRUTHS
    assert ev._SCENARIO_INDEX == 6
    assert np.allclose(TRUTHS[ev._SCENARIO_INDEX], [0.20, -0.40, 0.50, 2.0])
    assert ev._PSI_MIN_LOWER == pytest.approx(-20.0, abs=CROSS_PLATFORM_SERIALIZATION)
    summary = ev._summarize_refits([
        dict(relative_sse_improvement=0.0, truth_covered=[True, True, True, True]),
        dict(relative_sse_improvement=1e-12, truth_covered=[True, False, True, True]),
    ])
    assert summary["n_checked"] == 2
    assert summary["n_improved_gt_1e6"] == 0
    assert summary["n_improved_gt_1e-6"] == 0
    assert summary["n_truth_covered_all"] == 1
    assert summary["all_truth_covered"] is False


def test_r07_evidence_fit_failed_branch_has_all_row(monkeypatch):
    from validation.research_replication import r07_evidence as ev
    monkeypatch.setattr(ev, "fit_two_stage", lambda *args, **kwargs: None)
    rows = ev.width_trial((0, 5, "design", 0))
    assert len(rows) == len(ev.METHODS) * 5
    for method in ev.METHODS:
        method_rows = [r for r in rows if r["method"] == method]
        assert len(method_rows) == 5
        assert any(r["parameter"] == "__all__" and r["reason"] == "fit_failed" for r in method_rows)


# --------------------------------------------------------------------------- #
# A9: paper number check mHK independent reference
# --------------------------------------------------------------------------- #

def test_paper_number_check_mhk_reference():
    from validation.paper_number_check import _MHK_REFERENCE, _mhk_threshold
    for q, want in _MHK_REFERENCE.items():
        assert _mhk_threshold(q) == pytest.approx(want, rel=CLOSED_FORM)


# --------------------------------------------------------------------------- #
# C: reproducibility lock and launcher metadata
# --------------------------------------------------------------------------- #

def test_requirements_lock_pins_baseline_versions():
    lock = (ROOT / "validation" / "requirements-lock.txt").read_text()
    for pin in ("numpy==1.26.4", "scipy==1.13.1", "pandas==2.2.2", "pytest==7.4.4"):
        assert pin in lock


def test_run_r07_records_both_box_seeds():
    script = (ROOT / "validation" / "research_replication" / "run_r07.sh").read_text()
    assert '"simulation_seed": 20261226' in script
    assert '"stress_seed": 20261229' in script
