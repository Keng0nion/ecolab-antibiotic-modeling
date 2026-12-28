"""Tests for R10: profile-likelihood endpoint robustness and Raue-style diagnostics."""
import csv
import json
import math
import subprocess
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.special import polygamma

from validation.models import two_stage_regoes as ts
from validation.models.profile import latent_fractions_at
from validation.models.two_stage_regoes import (
    NAMES, _Profile, _analyze_groups, _asymmetry_log, _bisect_crossing,
    _convergence_diagnostics, _find_endpoint, _fit_full, _fit_success, _fit_weights,
    _full_starts, _grid_shape, _heterogeneity, _identifiability_summary, _is_exact_fit,
    _pooled_scale, _profile_diagnostics, _profile_shape, _safe_scale_and_fstat,
    _trigamma_inverse, _winsorized_moments, analyze, fit_f_dist, fit_f_dist_robustly,
    fit_two_stage, predict_params, stage_one,
)
from validation.research_replication.r06_real_data import groups_from_table
from validation.tests._tol import (
    BOUNDARY_ABS,
    CROSS_PLATFORM_SERIALIZATION,
    NUMERICAL,
    OPTIMIZER,
)

ROOT = Path(__file__).parents[2]
DATASETS = Path(__file__).parents[1] / "datasets"
NEW_KEYS = {"profile_diagnostics", "identifiability", "convergence_diagnostics"}


@pytest.fixture(scope="module")
def r02_rows():
    with (DATASETS / "r02_synthetic.csv").open() as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def r02_runs(r02_rows):
    return analyze(r02_rows, "OLS"), analyze(r02_rows, "OLS", diagnostics=True)


# --------------------------------------------------------------------------- #
# Numerical stability guards
# --------------------------------------------------------------------------- #

def test_trigamma_inverse_large_x_asymptotic():
    for x in (1e8, 1e10):
        y = _trigamma_inverse(x)
        assert np.isfinite(y) and y > 0
        assert abs(polygamma(1, y) / x - 1.0) < 1e-12
    assert math.isinf(_trigamma_inverse(float("inf")))
    assert math.isinf(_trigamma_inverse(0.0))


def test_pooled_scale_and_fit_f_dist_degenerate_fallbacks():
    assert _pooled_scale([4.0, 4.0, 4.0], [5.0, 5.0, 5.0]) == pytest.approx(4.0)
    assert _pooled_scale([4.0, float("nan"), 4.0], [5.0, 5.0, 5.0]) == pytest.approx(4.0)
    assert _pooled_scale([0.0, 0.0, float("nan")], [5.0, 5.0, 5.0]) == np.finfo(float).tiny
    s0, d0 = fit_f_dist([4.0, 4.0, 4.0], [5.0, 5.0, 5.0])
    assert s0 == pytest.approx(4.0) and math.isinf(d0)


def test_fit_f_dist_robustly_falls_back_when_method_of_moments_fails(monkeypatch):
    monkeypatch.setattr(ts, "fit_f_dist", lambda *a, **k: (float("nan"), float("nan")))
    out = fit_f_dist_robustly([1.0, 2.0, 4.0, 8.0], 5)
    assert np.isfinite(out["scale"]) and out["scale"] > 0
    assert math.isinf(out["df2"])


def test_fit_f_dist_robustly_extreme_variances_stay_finite():
    for x in ([1e300] * 10, [1e-300] * 10, [1.0] * 9 + [1e300]):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out = fit_f_dist_robustly(x, 5)
        assert np.isfinite(out["scale"]) and out["scale"] > 0
        assert not caught


def test_safe_scale_and_fstat_handles_extreme_and_nonfinite_trends():
    s20, fstat = _safe_scale_and_fstat(np.array([1.0]), 1e6, 2.0)
    assert s20 == 2.0 and np.isfinite(fstat).all()
    s20, fstat = _safe_scale_and_fstat(np.array([1.0]), float("nan"), 2.0)
    assert s20 == 2.0 and np.isfinite(fstat).all()


def test_winsorized_moments_tiny_df2_is_clamped_and_finite():
    for df2 in (0.001, 0.01):
        mean, var = _winsorized_moments(5.0, df2, (0.05, 0.1))
        assert np.isfinite(mean) and np.isfinite(var) and var > 0


def test_heterogeneity_extreme_weights_stay_finite():
    c = np.array([0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0])
    y = np.array([0.5, 0.45, 0.4, 0.35, 0.3, 0.25, 0.2, 0.15])
    w = np.array([1e160, 1e-160, 1.0, 2.0, 1.0, 1.0, 1.0, 1.0])
    out = _heterogeneity(c, y, w, np.zeros(4), 1.0, 4)
    for key in ("tau2_dl", "tau2_dl_denominator", "tau2_reml", "i_squared"):
        assert np.isfinite(out[key])
    assert out["tau2_dl"] >= 0 and out["tau2_reml"] >= 0


def test_latent_fractions_saturates_instead_of_nan():
    fractions = latent_fractions_at([0.0, 10.0, 1000.0], 0.8, 8.5, 9.0)
    assert np.isfinite(fractions).all()
    assert fractions[0] == pytest.approx(10.0 ** (8.5 - 9.0))
    assert 0.0 < fractions[0] < fractions[1] <= 1.0
    assert fractions[2] == 1.0


# --------------------------------------------------------------------------- #
# Endpoint solver and profile evaluation robustness
# --------------------------------------------------------------------------- #

def test_fit_success_accepts_converged_or_small_optimality():
    assert _fit_success(SimpleNamespace(success=True, optimality=1.0), 1.0)
    assert _fit_success(SimpleNamespace(success=False, optimality=1e-7), 1.0)
    assert not _fit_success(SimpleNamespace(success=False, optimality=1e-5), 1.0)
    assert not _fit_success(SimpleNamespace(success=True, optimality=0.0), float("nan"))


def test_fit_weights_normalizes_only_extreme_scales():
    w = np.array([1e-6, 2e-6])
    w_fit, scale = _fit_weights(w)
    assert scale == pytest.approx(2e-6)
    assert np.allclose(w_fit, [0.5, 1.0])
    w = np.array([1.0, 2.0])
    w_fit, scale = _fit_weights(w)
    assert scale == 1.0 and np.array_equal(w_fit, w)


def test_is_exact_fit_is_scale_invariant():
    assert _is_exact_fit(1e-30, np.ones(5), np.full(5, 2.0))
    assert not _is_exact_fit(6e-300, np.full(5, 1e-150), np.ones(5))
    assert _is_exact_fit(0.0, np.ones(5), np.zeros(5))


def test_weight_scale_invariance_of_full_fit(r02_rows):
    groups = stage_one(r02_rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    n = len(y)
    starts = _full_starts(20261202, 26, c, y, np.ones(n))
    sse1, r1 = _fit_full(c, y, np.ones(n), starts)
    sse2, r2 = _fit_full(c, y, np.full(n, 1e-6), starts)
    assert sse2 == pytest.approx(sse1 * 1e-12, rel=CROSS_PLATFORM_SERIALIZATION)
    assert np.allclose(r2.x, r1.x, atol=BOUNDARY_ABS)


def test_extreme_uniform_variance_is_not_misclassified_exact_fit(r02_rows):
    groups = stage_one(r02_rows)
    for variance in (1e12, 1e300):
        scaled = [dict(g, variance=float(variance)) for g in groups]
        for method in ("WLS", "adaptive"):
            res = _analyze_groups(scaled, method)
            assert res["status"] == "GRID_CONSISTENT"
            assert res["parameters"]["psiMax"] == pytest.approx(0.3853621081, rel=OPTIMIZER)
            assert res["parameters"]["zMIC"] == pytest.approx(1.0495578238, rel=OPTIMIZER)


def test_bisect_crossing_finds_root_and_handles_failed_eval():
    class FakeProfile:
        j = 0
        z_best = np.zeros(4)

        def __init__(self, fail_after=None):
            self.fail_after = fail_after

        def eval_ok(self, q):
            return self.fail_after is None or q <= self.fail_after

        def delta(self, q):
            return float(q) * 2.0

    root = _bisect_crossing(FakeProfile(), 1.0, 0.0, 1.0)
    assert root == pytest.approx(0.5, abs=NUMERICAL)
    assert _bisect_crossing(FakeProfile(fail_after=0.7), 1.0, 0.0, 1.0) is None


def test_find_endpoint_failed_fits_return_inside_point_without_infinity():
    class FailProfile:
        j = 0
        z_best = np.zeros(4)

        def __init__(self):
            self.endpoint_records = {}

        def eval_ok(self, q):
            return q <= 0.15

        def delta(self, q):
            return abs(float(q)) * 10.0 if q <= 0.15 else np.inf

    profile = FailProfile()
    q, at_bound, delta = _find_endpoint(profile, 2.0, +1, 0.1)
    assert 0.0 < q <= 0.15 and at_bound is False
    assert np.isfinite(delta) and delta <= 2.0
    rec = profile.endpoint_records[(1, 2.0)]
    assert rec["fit_failed"] is True
    assert rec["non_monotone"] is False and rec["refined"] is False


def test_find_endpoint_refines_non_monotone_profile_to_first_crossing():
    class NonMonoProfile:
        j = 0
        z_best = np.zeros(4)

        def __init__(self):
            self.endpoint_records = {}

        def delta(self, q):
            q = float(q)
            if q <= 0.1:
                return 0.5
            if q <= 0.26:
                return 0.8
            if q <= 0.516:
                return 0.4
            return 0.4 + (q - 0.516) * (1.1 / (0.9256 - 0.516))

    profile = NonMonoProfile()
    q, at_bound, delta = _find_endpoint(profile, 1.0, +1, 0.1)
    expected = 0.516 + 0.6 / (1.1 / (0.9256 - 0.516))
    assert q == pytest.approx(expected, rel=OPTIMIZER)
    assert delta == pytest.approx(1.0, rel=OPTIMIZER) and at_bound is False
    rec = profile.endpoint_records[(1, 1.0)]
    assert rec["non_monotone"] is True and rec["refined"] is True
    assert rec["fit_failed"] is False


def test_find_endpoint_retries_with_smaller_step_across_failed_gap():
    class GapProfile:
        j = 0
        z_best = np.zeros(4)

        def __init__(self):
            self.endpoint_records = {}

        def eval_ok(self, q):
            return not (0.4 < q < 0.45)

        def delta(self, q):
            return float(q) * 2.0

    profile = GapProfile()
    q, at_bound, delta = _find_endpoint(profile, 1.0, +1, 0.1)
    assert q == pytest.approx(0.5, abs=OPTIMIZER) and at_bound is False
    assert delta == pytest.approx(1.0, abs=NUMERICAL)
    assert profile.endpoint_records[(1, 1.0)]["fit_failed"] is False


def test_find_endpoint_keeps_minimal_fake_profile_compatibility():
    class LinearProfile:
        j = 0
        z_best = np.zeros(4)

        def delta(self, q):
            return abs(float(q)) * 10.0

    q, at_bound, delta = _find_endpoint(LinearProfile(), 1.0, +1, 0.1)
    assert at_bound is False
    assert q == pytest.approx(0.1, abs=OPTIMIZER)
    assert delta == pytest.approx(1.0, abs=NUMERICAL)


def test_profile_eval_retries_from_alternate_starts(monkeypatch, r02_rows):
    groups = stage_one(r02_rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    w = np.ones(len(y))
    fit = fit_two_stage(c, y, w)
    profile = _Profile(c, y, w, 0, fit["z"], fit["sse"], len(y))
    original = ts._restricted_fit
    calls = {"n": 0}

    def flaky(c_, y_, w_, j, q, start):
        calls["n"] += 1
        if calls["n"] == 1:
            return np.inf, None, False
        return original(c_, y_, w_, j, q, start)

    monkeypatch.setattr(ts, "_restricted_fit", flaky)
    q = float(fit["z"][0] + 0.05)
    sse, zfull, ok = profile.eval(q)
    assert ok and np.isfinite(sse) and zfull is not None
    assert profile.retries == 1 and profile.retry_successes == 1 and profile.failed == 0


def test_profile_eval_marks_failed_after_all_retries(monkeypatch, r02_rows):
    groups = stage_one(r02_rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    w = np.ones(len(y))
    fit = fit_two_stage(c, y, w)
    profile = _Profile(c, y, w, 0, fit["z"], fit["sse"], len(y))
    monkeypatch.setattr(ts, "_restricted_fit", lambda *a, **k: (np.inf, None, False))
    q = float(fit["z"][0] + 0.05)
    sse, zfull, ok = profile.eval(q)
    assert not ok and math.isinf(sse) and zfull is None
    assert profile.failed == 1 and profile.retries >= 1 and profile.retry_successes == 0
    assert math.isinf(profile.delta(q))


# --------------------------------------------------------------------------- #
# Raue-style diagnostics helpers
# --------------------------------------------------------------------------- #

def test_profile_shape_detects_monotonicity_from_cache():
    class FakeProfile:
        sse_base = 1.0
        n = 10

    profile = FakeProfile()
    profile.cache = {
        0.0: (1.0, None, True),
        0.5: (1.2, None, True),
        1.0: (1.5, None, True),
        -0.5: (1.1, None, True),
    }
    shape = _profile_shape(profile, 0.0, 1.0)
    assert shape["monotone"] is True and shape["n_finite_evaluations"] == 4
    profile.cache[1.0] = (1.05, None, True)
    assert _profile_shape(profile, 0.0, 1.0)["monotone"] is False


def test_grid_shape_and_asymmetry_metrics():
    points = [dict(value=v, delta_nll=d)
              for v, d in zip([1.0, 2.0, 3.0, 4.0, 5.0], [0.1, 0.5, 0.2, 1.5, 2.0])]
    grid = _grid_shape(points, 1.0, 1.0)
    assert grid["max_grid_delta_nll"] == 2.0
    assert grid["grid_threshold_crossings"] == 1
    assert grid["grid_monotone"] is False and grid["grid_monotone_violations"] == 1
    assert grid["grid_local_minima"] == 1 and grid["grid_failed_points"] == 0
    failed = [dict(value=1.0, delta_nll=None), dict(value=2.0, delta_nll=0.5)]
    assert _grid_shape(failed, 1.0, 1.0)["grid_failed_points"] == 1
    assert _asymmetry_log(1.0, 8.0, 2.0) == pytest.approx(math.log(2.0))
    assert _asymmetry_log(1.0, 4.0, 2.0) == pytest.approx(0.0)
    assert _asymmetry_log(0.0, 4.0, 2.0) is None


def test_profile_diagnostics_classifies_raue_categories():
    class FakeProfile:
        def __init__(self, recs=None, failed=0):
            self.cache = {q: (1.0 + 0.01 * abs(q), np.zeros(4), True)
                          for q in np.linspace(-1.0, 1.0, 9)}
            self.sse_base = 1.0
            self.n = 10
            self.failed = failed
            self.endpoint_records = recs or {}

    threshold = 1.0
    z_best = np.zeros(4)
    profiles = {name: [dict(value=float(v), delta_nll=0.1)
                       for v in np.linspace(0.1, 10.0, 9)] for name in NAMES}

    def run(intervals, recs=None, boundary=None):
        profs = [FakeProfile(recs) for _ in NAMES]
        return _profile_diagnostics(profs, z_best, intervals, profiles, threshold,
                                    boundary or {}, "GRID_CONSISTENT")

    closed = {n: dict(low=0.1, high=10.0, low_at_bound=False, high_at_bound=False) for n in NAMES}
    diag = run(closed)
    assert diag["status"] == "assessed"
    assert diag["summary"]["n_identified"] == 4
    ident = _identifiability_summary(diag, {}, {"jacobian_rank": 4}, "GRID_CONSISTENT")
    assert ident["status"] == "identified" and ident["local_rank_deficient"] is False

    open_both = {n: dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=True) for n in NAMES}
    diag = run(open_both)
    assert diag["summary"]["n_structural_non_identifiable"] == 4
    assert diag["summary"]["structural_candidate"] is True
    ident = _identifiability_summary(diag, {}, {"jacobian_rank": 3}, "GRID_CONSISTENT")
    assert ident["status"] == "not_identified" and ident["local_rank_deficient"] is True
    assert ident["structural_candidates"] == list(NAMES)

    open_one = {n: dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=False) for n in NAMES}
    diag = run(open_one)
    assert diag["summary"]["n_practical_non_identifiable"] == 4
    assert diag["summary"]["any_one_sided"] is True
    assert diag["parameters"]["psiMax"]["one_sided"] is True
    assert diag["parameters"]["psiMax"]["open_lower"] is True

    diag = run(closed, boundary={"psiMax": True})
    assert diag["parameters"]["psiMax"]["classification"] == "boundary_constrained"
    assert diag["parameters"]["psiMin"]["classification"] == "identified"
    ident = _identifiability_summary(diag, {"psiMax": True}, {"jacobian_rank": 4}, "GRID_CONSISTENT")
    assert ident["status"] == "partially_identified"
    assert ident["boundary_constrained"] == ["psiMax"]

    diag = run(closed, recs={(-1, threshold): {"fit_failed": True}})
    assert diag["summary"]["n_fit_failed"] == 4
    assert diag["summary"]["any_fit_failed"] is True
    ident = _identifiability_summary(diag, {}, {"jacobian_rank": 4}, "GRID_CONSISTENT")
    assert ident["fit_failed"] == list(NAMES)

    exact = _profile_diagnostics(None, None, {}, {}, threshold, {}, "EXACT_FIT")
    assert exact["status"] == "exact_fit" and exact["summary"]["n_exact_fit"] == 4
    assert all(v["classification"] == "exact_fit" for v in exact["parameters"].values())
    assert _identifiability_summary(exact, {}, {"jacobian_rank": 4}, "EXACT_FIT")["status"] == "exact_fit"

    missing = _profile_diagnostics(None, None, {}, {}, threshold, {}, "NOT_ASSESSED")
    assert missing["status"] == "not_assessed" and missing["summary"]["n_not_assessed"] == 4
    assert _identifiability_summary(missing, {}, {"jacobian_rank": 0}, "NOT_ASSESSED")["status"] == "not_assessed"


def test_convergence_diagnostics_counts_starts_and_clusters():
    runs = [
        dict(index=0, sse=1.0, success=True, optimality=1e-9, nfev=10, z=[0.0, 0.0, 0.0, 0.0]),
        dict(index=1, sse=1.0 + 1e-9, success=True, optimality=1e-9, nfev=10, z=[0.0, 0.0, 0.0, 0.001]),
        dict(index=2, sse=2.0, success=False, optimality=1e-2, nfev=10, z=[1.0, 1.0, 1.0, 1.0]),
    ]

    class FakeProfile:
        def __init__(self):
            self.cache = {0.0: (1.0, None, True), 1.0: (1.0, None, True)}
            self.failed = 1
            self.retries = 2
            self.retry_successes = 1

    best_r = SimpleNamespace(success=True, optimality=1e-9, nfev=10)
    out = _convergence_diagnostics(runs, best_r, 1.0, 1e-9, 0, [{"failed_points": 0}],
                                   [FakeProfile()], "GRID_CONSISTENT", 0)
    assert out["status"] == "converged_with_profile_failures"
    assert out["n_starts"] == 3 and out["n_converged_starts"] == 2 and out["n_finite_starts"] == 3
    assert out["n_starts_within_1e-6"] == 2
    assert out["n_distinct_local_minima"] == 2
    assert out["second_best_gap_relative"] == pytest.approx(1.0)
    assert out["profile_evaluations"] == 2 and out["profile_failed_points"] == 1
    assert out["profile_retries"] == 2 and out["profile_retry_successes"] == 1

    failed = _convergence_diagnostics(runs, SimpleNamespace(success=False, optimality=1e-2, nfev=10),
                                      1.0, 1e-2, 0, [], [], "GRID_CONSISTENT", 0)
    assert failed["status"] == "not_converged"
    missing = _convergence_diagnostics([], None, None, None, 0, [], None, "NOT_ASSESSED", 0)
    assert missing["status"] == "not_assessed" and missing["n_starts"] == 0


# --------------------------------------------------------------------------- #
# Opt-in analyze diagnostics
# --------------------------------------------------------------------------- #

def test_analyze_diagnostics_is_opt_in_and_preserves_existing_keys(r02_runs):
    default, diag = r02_runs
    assert not (NEW_KEYS & set(default))
    assert NEW_KEYS <= set(diag)
    assert {k: v for k, v in diag.items() if k not in NEW_KEYS} == default
    assert diag["identifiability"]["status"] == "identified"
    assert diag["identifiability"]["parameters"] == {n: "identified" for n in NAMES}
    assert diag["profile_diagnostics"]["status"] == "assessed"
    assert diag["profile_diagnostics"]["summary"]["n_identified"] == 4
    conv = diag["convergence_diagnostics"]
    assert conv["status"] == "converged" and conv["full_fit_success"] is True
    assert conv["n_starts"] == 26 and conv["n_converged_starts"] == 26
    assert conv["n_distinct_local_minima"] == 1
    assert conv["profile_evaluations"] > 0 and conv["profile_failed_points"] == 0
    assert conv["profile_endpoint_failures"] == 0
    assert conv["kkt_violation"] == diag["inference"]["kkt_violation"]
    json.dumps({k: diag[k] for k in NEW_KEYS}, allow_nan=False)


def test_boundary_constrained_diagnostics_on_foerster_cx():
    slopes = list(csv.DictReader((DATASETS / "foerster-2016-timekill-v1" / "stage1-slopes-r.csv").open()))
    table = [dict(dose=float(r["dose"]), slope=float(r["slope"]),
                  se=(float(r["se"]) if r["se"] not in ("NA", "") else float("nan")), n=int(r["n"]))
             for r in slopes if r["file"] == "19_3_2015_WT_CX.txt" and r["slope"] not in ("NA", "")]
    res = _analyze_groups(groups_from_table(table, require_se=False), "OLS", diagnostics=True)
    assert res["status"] == "GRID_CONSISTENT"
    assert res["box_constrained"] == {"zMIC": "lower"}
    assert res["identifiability"]["status"] == "partially_identified"
    assert res["identifiability"]["parameters"]["zMIC"] == "boundary_constrained"
    assert res["identifiability"]["boundary_constrained"] == ["zMIC"]
    zmic = res["profile_diagnostics"]["parameters"]["zMIC"]
    assert zmic["classification"] == "boundary_constrained"
    assert zmic["open_lower"] is True and zmic["boundary_constrained"] is True
    assert res["convergence_diagnostics"]["profile_endpoint_failures"] == 0
    json.dumps({k: res[k] for k in NEW_KEYS}, allow_nan=False)


def test_exact_fit_diagnostics_are_marked_exact_fit():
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
    res = analyze(rows, "OLS", diagnostics=True)
    assert res["status"] == "EXACT_FIT"
    assert res["profile_diagnostics"]["status"] == "exact_fit"
    assert res["profile_diagnostics"]["summary"]["n_exact_fit"] == 4
    assert all(v["classification"] == "exact_fit" for v in res["profile_diagnostics"]["parameters"].values())
    assert res["identifiability"]["status"] == "exact_fit"
    assert res["convergence_diagnostics"]["full_fit_success"] is True
    json.dumps({k: res[k] for k in NEW_KEYS}, allow_nan=False)


def test_not_assessed_early_return_includes_diagnostics(monkeypatch, r02_rows):
    monkeypatch.setattr(ts, "_fit_full", lambda *a, **k: None)
    res = _analyze_groups(stage_one(r02_rows), "OLS", diagnostics=True)
    assert res["status"] == "NOT_ASSESSED"
    assert res["profile_diagnostics"]["status"] == "not_assessed"
    assert res["identifiability"]["status"] == "not_assessed"
    assert res["convergence_diagnostics"]["status"] == "not_assessed"
    assert res["profile_diagnostics"]["summary"]["n_not_assessed"] == 4
    json.dumps({k: res[k] for k in NEW_KEYS}, allow_nan=False)


def test_cli_diagnostics_flag_writes_opt_in_keys(tmp_path):
    csv_path = DATASETS / "r02_synthetic.csv"
    out = tmp_path / "r02-diag.json"
    proc = subprocess.run(
        [sys.executable, "-m", "validation.models.two_stage_regoes", str(csv_path),
         "--method", "OLS", "--out", str(out), "--diagnostics"],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    data = json.loads(out.read_text())
    assert NEW_KEYS <= set(data)
    assert data["identifiability"]["status"] == "identified"

    out_default = tmp_path / "r02-default.json"
    proc = subprocess.run(
        [sys.executable, "-m", "validation.models.two_stage_regoes", str(csv_path),
         "--method", "OLS", "--out", str(out_default)],
        cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    default = json.loads(out_default.read_text())
    assert not (NEW_KEYS & set(default))
