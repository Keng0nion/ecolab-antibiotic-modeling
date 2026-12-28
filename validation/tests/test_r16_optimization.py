"""Tests for R16: one-sided boundary profile intervals and profile shape classification."""
import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import chi2 as chi2_dist
from scipy.stats import f as f_dist

from validation.models import two_stage_regoes as ts
from validation.models.two_stage_regoes import (
    H, L, NAMES, SIGN, _NEAR_BOUND_TOL, _analyze_groups, _boundary_profile_intervals,
    _boundary_status, _identifiability_summary, _natural_bound_side, _one_sided_thresholds,
    _profile_diagnostics, analyze, predict_params, stage_one,
)
from validation.research_replication.r06_real_data import groups_from_table
from validation.tests._tol import (
    CLOSED_FORM,
    COARSE,
    CROSS_PLATFORM_SERIALIZATION,
    OPTIMIZER,
    STATISTICAL,
)

ROOT = Path(__file__).parents[2]
DATASETS = Path(__file__).parents[1] / "datasets"
BOUNDARY_KEY = "boundary_profile_intervals"
R10_KEYS = {"profile_diagnostics", "identifiability", "convergence_diagnostics"}
BOUNDARY_FIELDS = {
    "applicable", "approximate", "boundary_status", "bound_side", "one_sided", "side",
    "low", "high", "low_at_bound", "high_at_bound", "delta_nll_low", "delta_nll_high",
    "fit_failed", "open_internal", "threshold", "threshold_lr", "threshold_chi2", "threshold_chi2_lr", "threshold_type",
    "confidence", "two_sided_low", "two_sided_high", "two_sided_threshold", "width_ratio",
    "method", "note",
}
SHAPE_FIELDS = {
    "shape_class", "non_identifiability", "multi_root", "flat", "one_sided_crossing",
    "two_sided_crossing", "boundary_side", "one_sided_interval_eligible", "near_boundary",
    "boundary_status",
}


@pytest.fixture(scope="module")
def r02_rows():
    with (DATASETS / "r02_synthetic.csv").open() as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def r16_runs(r02_rows):
    return {
        "default": analyze(r02_rows, "OLS"),
        "diag": analyze(r02_rows, "OLS", diagnostics=True),
        "boundary": analyze(r02_rows, "OLS", boundary_intervals=True),
        "both": analyze(r02_rows, "OLS", diagnostics=True, boundary_intervals=True),
    }


class _QuadraticProfile:
    """Minimal profile cache with a quadratic delta-NLL around the estimate."""

    def __init__(self, j, z0, scale=1.0, n=21):
        self.j = j
        self.z_best = np.zeros(4)
        self.z_best[j] = z0
        self.n = n
        self.sse_base = 1.0
        self.failed = 0
        self.retries = 0
        self.retry_successes = 0
        self.cache = {float(z0): (1.0, self.z_best.copy(), True)}
        self.endpoint_records = {}
        self.scale = scale

    def delta(self, q):
        return float(self.scale * (q - self.z_best[self.j]) ** 2)

    def eval_ok(self, q):
        return True


class _FailingProfile(_QuadraticProfile):
    """Profile whose restricted fits fail away from the estimate."""

    def eval_ok(self, q):
        return abs(float(q) - float(self.z_best[self.j])) <= 1e-12

    def delta(self, q):
        if abs(float(q) - float(self.z_best[self.j])) <= 1e-12:
            return 0.0
        return float("inf")


class _FakeProfile:
    """Profile stub for shape diagnostics (same shape as the R10 test stub)."""

    def __init__(self, recs=None, failed=0, center=0.0):
        self.cache = {center + q: (1.0 + 0.01 * abs(q), np.zeros(4), True)
                      for q in np.linspace(-1.0, 1.0, 9)}
        self.sse_base = 1.0
        self.n = 10
        self.failed = failed
        self.endpoint_records = recs or {}


def _quadratic_profs(j, z0, scale=1.0, n=21):
    profs = [_QuadraticProfile(k, 0.0, scale=scale, n=n) for k in range(4)]
    profs[j] = _QuadraticProfile(j, z0, scale=scale, n=n)
    zbest = np.zeros(4)
    zbest[j] = z0
    return profs, zbest


def _two_sided_intervals():
    out = {}
    for j, name in enumerate(NAMES):
        vals = sorted([float(np.exp(L[j]) * SIGN[j]), float(np.exp(H[j]) * SIGN[j])])
        out[name] = dict(low=vals[0], high=vals[1], threshold=3.0)
    return out


def _shape_diag(intervals, recs=None, boundary=None, zbest=None, profiles_override=None):
    threshold = 1.0
    z_best = np.zeros(4) if zbest is None else zbest
    profiles = profiles_override or {
        name: [dict(value=float(v), delta_nll=0.1) for v in np.linspace(0.1, 10.0, 9)]
        for name in NAMES
    }
    profs = [_FakeProfile(recs, center=float(z_best[j])) for j in range(4)]
    return _profile_diagnostics(profs, z_best, intervals, profiles, threshold,
                                boundary or {}, "GRID_CONSISTENT")


# --------------------------------------------------------------------------- #
# Thresholds and boundary helpers
# --------------------------------------------------------------------------- #

def test_one_sided_thresholds_match_asymptotic_and_finite_sample_references():
    thr = _one_sided_thresholds(21)
    df = 17
    expected = 0.5 * 21 * math.log1p(f_dist.ppf(0.90, 1, df) / df)
    assert thr["threshold"] == pytest.approx(expected)
    assert thr["threshold"] == pytest.approx(1.7202113061091922)
    assert thr["threshold_lr"] == pytest.approx(2.0 * expected)
    assert thr["threshold_lr"] == pytest.approx(3.4404226122183843)
    assert thr["threshold_chi2"] == pytest.approx(0.5 * chi2_dist.ppf(0.90, 1))
    assert thr["threshold_chi2"] == pytest.approx(1.352771727047709)
    assert thr["threshold_chi2_lr"] == pytest.approx(chi2_dist.ppf(0.90, 1))
    assert thr["threshold_chi2_lr"] == pytest.approx(2.705543454095418)
    assert thr["two_sided_threshold"] == pytest.approx(2.442015665390634)
    assert thr["threshold"] / thr["two_sided_threshold"] == pytest.approx(0.7044227154185846)
    assert thr["threshold_type"] == "finite_sample_F_one_sided"
    assert thr["confidence"] == 0.95
    assert _one_sided_thresholds(9)["threshold"] == pytest.approx(2.67514901234308)
    assert _one_sided_thresholds(12)["threshold"] == pytest.approx(2.1554373395788864)
    for n in (4, 3):
        small = _one_sided_thresholds(n)
        assert small["threshold"] is None and small["threshold_lr"] is None
        assert small["two_sided_threshold"] is None
        assert small["threshold_chi2"] == pytest.approx(1.352771727047709)


def test_boundary_status_and_natural_side_helpers():
    assert _boundary_status(L[3], 3) == "at_bound"
    assert _boundary_status(L[3] + 0.2, 3) == "near_bound"
    assert _boundary_status(L[3] + _NEAR_BOUND_TOL, 3) == "near_bound"
    assert _boundary_status(L[3] + _NEAR_BOUND_TOL + 0.01, 3) == "interior"
    assert _boundary_status(L[3] + 1e-5 - 1e-12, 3) == "at_bound"
    assert _boundary_status(L[3] + 1e-5 + 1e-12, 3) == "near_bound"
    assert _boundary_status(0.0, 3) == "interior"
    assert _boundary_status(None, 3) is None
    assert _boundary_status(0.0, 3, at_bound_flag=True) == "at_bound"
    assert _NEAR_BOUND_TOL == 0.5
    # psiMin has SIGN=-1: log H is the natural lower bound (-20), log L the natural upper (-0.001).
    assert _natural_bound_side(H[1], 1) == "lower"
    assert _natural_bound_side(L[1], 1) == "upper"
    assert _natural_bound_side(L[3], 3) == "lower"
    assert _natural_bound_side(H[3], 3) == "upper"
    assert _natural_bound_side(None, 1) is None


# --------------------------------------------------------------------------- #
# One-sided intervals on synthetic profiles
# --------------------------------------------------------------------------- #

def test_one_sided_interval_lower_bound_zmic():
    j = 3
    z0 = L[j]
    profs, zbest = _quadratic_profs(j, z0, scale=1.0)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    entry = out["zMIC"]
    thr = _one_sided_thresholds(21)["threshold"]
    assert entry["applicable"] is True and entry["approximate"] is False
    assert entry["boundary_status"] == "at_bound"
    assert entry["bound_side"] == "lower" and entry["side"] == "upper"
    assert entry["one_sided"] is True
    assert entry["low"] == pytest.approx(0.0001, rel=CROSS_PLATFORM_SERIALIZATION)
    assert entry["high"] == pytest.approx(0.0001 * math.exp(math.sqrt(thr)), rel=OPTIMIZER)
    assert entry["low_at_bound"] is True and entry["high_at_bound"] is False
    assert entry["delta_nll_low"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert entry["delta_nll_high"] == pytest.approx(thr, rel=OPTIMIZER)
    assert entry["fit_failed"] is False and entry["open_internal"] is False
    assert entry["threshold"] == pytest.approx(thr)
    assert entry["threshold_lr"] == pytest.approx(2.0 * thr)
    assert entry["threshold_chi2"] == pytest.approx(1.352771727047709)
    assert entry["threshold_chi2_lr"] == pytest.approx(2.705543454095418)
    assert entry["threshold_type"] == "finite_sample_F_one_sided"
    assert entry["confidence"] == 0.95
    assert entry["two_sided_low"] == pytest.approx(0.0001, rel=CROSS_PLATFORM_SERIALIZATION)
    assert entry["two_sided_high"] == pytest.approx(100.0, rel=CROSS_PLATFORM_SERIALIZATION)
    assert entry["two_sided_threshold"] == 3.0
    expected_ratio = (entry["high"] - entry["low"]) / (entry["two_sided_high"] - entry["two_sided_low"])
    assert entry["width_ratio"] == pytest.approx(expected_ratio)
    assert entry["method"] == "continuation_brent"
    assert "at the natural lower box bound" in entry["note"]
    json.dumps(entry, allow_nan=False)


def test_one_sided_interval_upper_bound_zmic():
    j = 3
    z0 = H[j]
    profs, zbest = _quadratic_profs(j, z0, scale=1.0)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    entry = out["zMIC"]
    thr = _one_sided_thresholds(21)["threshold"]
    assert entry["applicable"] is True and entry["approximate"] is False
    assert entry["bound_side"] == "upper" and entry["side"] == "lower"
    assert entry["high"] == pytest.approx(100.0, rel=CROSS_PLATFORM_SERIALIZATION)
    assert entry["low"] == pytest.approx(100.0 * math.exp(-math.sqrt(thr)), rel=OPTIMIZER)
    assert entry["low_at_bound"] is False and entry["high_at_bound"] is True
    assert entry["delta_nll_high"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert entry["delta_nll_low"] == pytest.approx(thr, rel=OPTIMIZER)
    json.dumps(entry, allow_nan=False)


def test_one_sided_interval_psiMin_sign_mapping_lower_bound():
    j = 1
    z0 = H[j]
    profs, zbest = _quadratic_profs(j, z0, scale=1.0)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    entry = out["psiMin"]
    thr = _one_sided_thresholds(21)["threshold"]
    assert entry["boundary_status"] == "at_bound"
    assert entry["bound_side"] == "lower" and entry["side"] == "upper"
    assert entry["low"] == pytest.approx(-20.0, rel=CROSS_PLATFORM_SERIALIZATION)
    assert entry["high"] == pytest.approx(-20.0 * math.exp(-math.sqrt(thr)), rel=OPTIMIZER)
    assert entry["low"] < entry["high"]
    assert entry["low_at_bound"] is True and entry["high_at_bound"] is False
    assert entry["delta_nll_low"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert entry["delta_nll_high"] == pytest.approx(thr, rel=OPTIMIZER)
    json.dumps(entry, allow_nan=False)


def test_one_sided_interval_psiMin_sign_mapping_upper_bound():
    j = 1
    z0 = L[j]
    profs, zbest = _quadratic_profs(j, z0, scale=1.0)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    entry = out["psiMin"]
    thr = _one_sided_thresholds(21)["threshold"]
    assert entry["boundary_status"] == "at_bound"
    assert entry["bound_side"] == "upper" and entry["side"] == "lower"
    assert entry["high"] == pytest.approx(-0.001, rel=CROSS_PLATFORM_SERIALIZATION)
    assert entry["low"] == pytest.approx(-0.001 * math.exp(math.sqrt(thr)), rel=OPTIMIZER)
    assert entry["low"] < entry["high"]
    assert entry["low_at_bound"] is False and entry["high_at_bound"] is True
    assert entry["delta_nll_high"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert entry["delta_nll_low"] == pytest.approx(thr, rel=OPTIMIZER)
    json.dumps(entry, allow_nan=False)


def test_near_bound_interval_is_approximate_and_interior_is_not_applicable():
    j = 3
    profs, zbest = _quadratic_profs(j, L[j] + 0.2, scale=1.0)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    near = out["zMIC"]
    assert near["boundary_status"] == "near_bound"
    assert near["applicable"] is False and near["approximate"] is True
    assert near["one_sided"] is True
    assert near["low"] == pytest.approx(0.0001, rel=CROSS_PLATFORM_SERIALIZATION)
    assert near["low_at_bound"] is True and near["high_at_bound"] is False
    assert near["open_internal"] is False and near["fit_failed"] is False
    assert "approximate" in near["note"]
    json.dumps(near, allow_nan=False)

    profs, zbest = _quadratic_profs(j, L[j] + 0.6, scale=1.0)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    interior = out["zMIC"]
    assert interior["boundary_status"] == "interior"
    assert interior["applicable"] is False and interior["approximate"] is False
    assert interior["one_sided"] is False
    assert interior["low"] is None and interior["high"] is None
    assert interior["low_at_bound"] is None and interior["high_at_bound"] is None
    assert interior["delta_nll_low"] is None and interior["delta_nll_high"] is None
    assert interior["fit_failed"] is None and interior["open_internal"] is False
    assert interior["bound_side"] is None and interior["side"] is None
    assert interior["width_ratio"] is None
    assert interior["two_sided_low"] == pytest.approx(0.0001, rel=CROSS_PLATFORM_SERIALIZATION)
    assert interior["two_sided_high"] == pytest.approx(100.0, rel=CROSS_PLATFORM_SERIALIZATION)
    assert interior["method"] == "not_applicable"
    assert "interior" in interior["note"]
    json.dumps(interior, allow_nan=False)


def test_one_sided_endpoint_at_opposite_bound_marks_both_sides():
    j = 3
    profs, zbest = _quadratic_profs(j, L[j], scale=1e-6)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    entry = out["zMIC"]
    assert entry["applicable"] is False and entry["approximate"] is False
    assert entry["open_internal"] is True
    assert entry["low_at_bound"] is True and entry["high_at_bound"] is True
    assert entry["low"] == pytest.approx(0.0001, rel=CROSS_PLATFORM_SERIALIZATION)
    assert entry["high"] == pytest.approx(100.0, rel=CROSS_PLATFORM_SERIALIZATION)
    assert "flat profile" in entry["note"]
    json.dumps(entry, allow_nan=False)


def test_near_bound_with_boundary_above_threshold_uses_crossing_endpoint():
    j = 3
    z0 = L[j] + 0.2
    scale = 100.0
    profs, zbest = _quadratic_profs(j, z0, scale=scale)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    entry = out["zMIC"]
    thr = _one_sided_thresholds(21)["threshold"]
    dq = math.sqrt(thr / scale)
    assert entry["boundary_status"] == "near_bound"
    assert entry["applicable"] is False and entry["approximate"] is True
    assert entry["one_sided"] is True and entry["open_internal"] is False
    assert entry["low"] == pytest.approx(0.0001 * math.exp(0.2 - dq), rel=OPTIMIZER)
    assert entry["high"] == pytest.approx(0.0001 * math.exp(0.2 + dq), rel=OPTIMIZER)
    assert entry["low"] > 0.0001
    assert entry["low_at_bound"] is False and entry["high_at_bound"] is False
    assert entry["delta_nll_low"] == pytest.approx(thr, rel=OPTIMIZER)
    assert entry["delta_nll_high"] == pytest.approx(thr, rel=OPTIMIZER)
    assert entry["fit_failed"] is False
    assert "crossing between the estimate and the box boundary" in entry["note"]
    json.dumps(entry, allow_nan=False)


def test_flat_at_bound_and_fit_failed_at_bound_are_not_applicable():
    j = 3
    profs, zbest = _quadratic_profs(j, L[j], scale=1e-6)
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    flat = out["zMIC"]
    assert flat["boundary_status"] == "at_bound"
    assert flat["applicable"] is False and flat["open_internal"] is True
    assert flat["low_at_bound"] is True and flat["high_at_bound"] is True
    assert "flat profile" in flat["note"]
    json.dumps(flat, allow_nan=False)

    profs = [_QuadraticProfile(k, 0.0) for k in range(4)]
    profs[j] = _FailingProfile(j, L[j])
    out = _boundary_profile_intervals(profs, zbest, _two_sided_intervals(), 21,
                                      np.full(4, 0.01), {}, 3.0)
    failed = out["zMIC"]
    assert failed["boundary_status"] == "at_bound"
    assert failed["fit_failed"] is True
    assert failed["applicable"] is False
    assert "fit failed" in failed["note"]
    json.dumps(failed, allow_nan=False)


# --------------------------------------------------------------------------- #
# Shape classification
# --------------------------------------------------------------------------- #

def test_shape_class_branches_and_non_identifiability_mapping():
    closed = {n: dict(low=0.1, high=10.0, low_at_bound=False, high_at_bound=False) for n in NAMES}
    diag = _shape_diag(closed)
    assert all(v["shape_class"] == "two_sided" for v in diag["parameters"].values())
    assert all(v["non_identifiability"] == "none" for v in diag["parameters"].values())
    assert all(v["one_sided_interval_eligible"] is False for v in diag["parameters"].values())
    assert diag["shape_summary"]["n_two_sided"] == 4

    open_both = {n: dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=True) for n in NAMES}
    diag = _shape_diag(open_both)
    assert all(v["shape_class"] == "flat" for v in diag["parameters"].values())
    assert all(v["non_identifiability"] == "structural_candidate" for v in diag["parameters"].values())
    assert diag["shape_summary"]["n_flat"] == 4
    assert diag["shape_summary"]["n_structural_candidate"] == 4
    assert diag["shape_summary"]["structural_candidate"] is True

    open_one = {n: dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=False) for n in NAMES}
    diag = _shape_diag(open_one)
    assert all(v["shape_class"] == "one_sided_open" for v in diag["parameters"].values())
    assert all(v["non_identifiability"] == "practical" for v in diag["parameters"].values())
    assert diag["shape_summary"]["n_one_sided_open"] == 4
    assert diag["shape_summary"]["n_practical_non_identifiable"] == 4
    assert diag["shape_summary"]["any_practical_non_identifiable"] is True

    diag = _shape_diag(open_one, boundary={"psiMax": True})
    assert diag["parameters"]["psiMax"]["shape_class"] == "one_sided_boundary"
    assert diag["parameters"]["psiMax"]["non_identifiability"] == "none"
    assert diag["parameters"]["psiMax"]["one_sided_interval_eligible"] is True
    assert diag["parameters"]["psiMax"]["boundary_side"] == "upper"
    assert diag["parameters"]["psiMin"]["shape_class"] == "one_sided_open"
    assert diag["shape_summary"]["n_one_sided_boundary"] == 1
    assert diag["shape_summary"]["n_boundary_one_sided"] == 1
    assert diag["shape_summary"]["any_boundary_one_sided"] is True

    diag = _shape_diag(closed, recs={(-1, 1.0): {"fit_failed": True}})
    assert all(v["shape_class"] == "fit_failed" for v in diag["parameters"].values())
    assert all(v["non_identifiability"] == "fit_failed" for v in diag["parameters"].values())
    assert diag["shape_summary"]["n_fit_failed"] == 4


def test_shape_class_priority_and_multi_root():
    closed = {n: dict(low=0.1, high=10.0, low_at_bound=False, high_at_bound=False) for n in NAMES}
    open_one = {n: dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=False) for n in NAMES}
    open_both = {n: dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=True) for n in NAMES}
    multi_profiles = {
        name: [dict(value=float(v), delta_nll=d)
               for v, d in zip([1.0, 2.0, 3.0, 4.0, 5.0], [0.1, 1.5, 0.2, 1.5, 0.1])]
        for name in NAMES
    }
    diag = _shape_diag(closed, profiles_override=multi_profiles)
    assert all(v["shape_class"] == "multi_root" for v in diag["parameters"].values())
    assert all(v["multi_root"] is True for v in diag["parameters"].values())
    assert all(v["non_identifiability"] == "none" for v in diag["parameters"].values())
    assert diag["shape_summary"]["n_multi_root"] == 4
    assert diag["shape_summary"]["any_multi_root"] is True

    # multi_root outranks one_sided_open; the open side still makes it practical.
    diag = _shape_diag(open_one, profiles_override=multi_profiles)
    assert diag["parameters"]["psiMax"]["shape_class"] == "multi_root"
    assert diag["parameters"]["psiMax"]["non_identifiability"] == "practical"

    # multi_root outranks one_sided_boundary; at-bound one-sided stays non-identifiability none.
    diag = _shape_diag(open_one, boundary={"psiMax": True}, profiles_override=multi_profiles)
    assert diag["parameters"]["psiMax"]["shape_class"] == "multi_root"
    assert diag["parameters"]["psiMax"]["non_identifiability"] == "none"

    # flat outranks multi_root.
    diag = _shape_diag(open_both, profiles_override=multi_profiles)
    assert diag["parameters"]["psiMax"]["shape_class"] == "flat"
    assert diag["parameters"]["psiMax"]["non_identifiability"] == "structural_candidate"

    # fit_failed outranks flat and multi_root.
    diag = _shape_diag(open_both, recs={(-1, 1.0): {"fit_failed": True}},
                       profiles_override=multi_profiles)
    assert diag["parameters"]["psiMax"]["shape_class"] == "fit_failed"
    assert diag["parameters"]["psiMax"]["non_identifiability"] == "fit_failed"

    # non-monotone refinement also triggers multi_root.
    diag = _shape_diag(closed, recs={(-1, 1.0): {"refined": True}})
    assert all(v["shape_class"] == "multi_root" for v in diag["parameters"].values())


def test_shape_near_boundary_and_eligibility_flags():
    closed = {n: dict(low=0.1, high=10.0, low_at_bound=False, high_at_bound=False) for n in NAMES}
    zbest = np.zeros(4)
    zbest[3] = L[3] + 0.2
    diag = _shape_diag(closed, zbest=zbest)
    zmic = diag["parameters"]["zMIC"]
    assert zmic["boundary_status"] == "near_bound"
    assert zmic["near_boundary"] is True
    assert zmic["one_sided_interval_eligible"] is False
    assert zmic["boundary_side"] == "lower"
    assert diag["parameters"]["psiMax"]["boundary_status"] == "interior"
    assert diag["parameters"]["psiMax"]["near_boundary"] is False
    assert diag["parameters"]["psiMax"]["one_sided_interval_eligible"] is False

    # at_bound with both sides crossing is two_sided, not eligible.
    zbest = np.zeros(4)
    zbest[3] = L[3]
    diag = _shape_diag(closed, zbest=zbest)
    zmic = diag["parameters"]["zMIC"]
    assert zmic["boundary_status"] == "at_bound"
    assert zmic["near_boundary"] is False
    assert zmic["shape_class"] == "two_sided"
    assert zmic["one_sided_interval_eligible"] is False
    assert zmic["boundary_side"] == "lower"

    # at_bound with one side open is one_sided_boundary and eligible.
    one_open = dict(closed)
    one_open["zMIC"] = dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=False)
    diag = _shape_diag(one_open, boundary={"zMIC": True}, zbest=zbest)
    zmic = diag["parameters"]["zMIC"]
    assert zmic["shape_class"] == "one_sided_boundary"
    assert zmic["one_sided_interval_eligible"] is True

    # near_bound with one side open is one_sided_open and not eligible.
    diag = _shape_diag(one_open, zbest=np.r_[0.0, 0.0, 0.0, L[3] + 0.2])
    zmic = diag["parameters"]["zMIC"]
    assert zmic["shape_class"] == "one_sided_open"
    assert zmic["one_sided_interval_eligible"] is False

    # at_bound flat is not eligible.
    flat = dict(closed)
    flat["zMIC"] = dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=True)
    diag = _shape_diag(flat, boundary={"zMIC": True}, zbest=zbest)
    zmic = diag["parameters"]["zMIC"]
    assert zmic["shape_class"] == "flat"
    assert zmic["one_sided_interval_eligible"] is False

    # at_bound multi_root keeps the one-sided interval eligible (shape is flagged separately).
    multi_profiles = {
        name: [dict(value=float(v), delta_nll=d)
               for v, d in zip([1.0, 2.0, 3.0, 4.0, 5.0], [0.1, 1.5, 0.2, 1.5, 0.1])]
        for name in NAMES
    }
    diag = _shape_diag(one_open, boundary={"zMIC": True}, zbest=zbest,
                       profiles_override=multi_profiles)
    zmic = diag["parameters"]["zMIC"]
    assert zmic["shape_class"] == "multi_root"
    assert zmic["one_sided_interval_eligible"] is True

    # at_bound fit_failed is not eligible.
    diag = _shape_diag(one_open, boundary={"zMIC": True}, zbest=zbest,
                       recs={(-1, 1.0): {"fit_failed": True}})
    zmic = diag["parameters"]["zMIC"]
    assert zmic["shape_class"] == "fit_failed"
    assert zmic["one_sided_interval_eligible"] is False


def test_shape_summary_and_identifiability_lists():
    intervals = {
        "psiMax": dict(low=0.1, high=10.0, low_at_bound=False, high_at_bound=False),
        "psiMin": dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=False),
        "kappa": dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=False),
        "zMIC": dict(low=0.1, high=10.0, low_at_bound=True, high_at_bound=True),
    }
    diag = _shape_diag(intervals, boundary={"psiMin": True})
    assert diag["parameters"]["psiMax"]["shape_class"] == "two_sided"
    assert diag["parameters"]["psiMin"]["shape_class"] == "one_sided_boundary"
    assert diag["parameters"]["kappa"]["shape_class"] == "one_sided_open"
    assert diag["parameters"]["zMIC"]["shape_class"] == "flat"
    summary = diag["shape_summary"]
    assert summary["n_two_sided"] == 1
    assert summary["n_one_sided_boundary"] == 1
    assert summary["n_one_sided_open"] == 1
    assert summary["n_flat"] == 1
    assert summary["n_structural_candidate"] == 1
    assert summary["n_practical_non_identifiable"] == 1
    assert summary["n_boundary_one_sided"] == 1
    assert summary["structural_candidate"] is True
    assert summary["any_practical_non_identifiable"] is True
    assert summary["any_boundary_one_sided"] is True
    ident = _identifiability_summary(diag, {"psiMin": True}, {"jacobian_rank": 4}, "GRID_CONSISTENT")
    assert ident["shape_classes"] == {
        "psiMax": "two_sided", "psiMin": "one_sided_boundary",
        "kappa": "one_sided_open", "zMIC": "flat",
    }
    assert ident["multi_root_parameters"] == []
    assert ident["boundary_one_sided_parameters"] == ["psiMin"]
    json.dumps(diag, allow_nan=False)
    json.dumps(ident, allow_nan=False)


def test_exact_fit_and_not_assessed_shape_fields():
    threshold = 1.0
    exact = _profile_diagnostics(None, None, {}, {}, threshold, {}, "EXACT_FIT")
    assert exact["status"] == "exact_fit"
    assert all(v["shape_class"] == "exact_fit" for v in exact["parameters"].values())
    assert all(v["non_identifiability"] == "exact_fit" for v in exact["parameters"].values())
    assert all(v["one_sided_interval_eligible"] is False for v in exact["parameters"].values())
    assert exact["shape_summary"]["n_exact_fit"] == 4
    ident = _identifiability_summary(exact, {}, {"jacobian_rank": 4}, "EXACT_FIT")
    assert ident["shape_classes"] == {n: "exact_fit" for n in NAMES}
    assert ident["multi_root_parameters"] == []
    assert ident["boundary_one_sided_parameters"] == []
    json.dumps(exact, allow_nan=False)
    json.dumps(ident, allow_nan=False)

    missing = _profile_diagnostics(None, None, {}, {}, threshold, {}, "NOT_ASSESSED")
    assert missing["status"] == "not_assessed"
    assert all(v["shape_class"] == "not_assessed" for v in missing["parameters"].values())
    assert all(v["non_identifiability"] == "not_assessed" for v in missing["parameters"].values())
    assert missing["shape_summary"]["n_not_assessed"] == 4
    ident = _identifiability_summary(missing, {}, {"jacobian_rank": 0}, "NOT_ASSESSED")
    assert ident["shape_classes"] == {n: "not_assessed" for n in NAMES}
    assert ident["multi_root_parameters"] == []
    assert ident["boundary_one_sided_parameters"] == []
    json.dumps(missing, allow_nan=False)
    json.dumps(ident, allow_nan=False)


# --------------------------------------------------------------------------- #
# Opt-in analyze output and CLI
# --------------------------------------------------------------------------- #

def test_boundary_intervals_is_opt_in_and_does_not_open_r10_keys(r16_runs):
    assert BOUNDARY_KEY not in r16_runs["default"]
    assert "boundary_thresholds" not in r16_runs["default"]
    assert BOUNDARY_KEY not in r16_runs["diag"]
    assert "boundary_thresholds" not in r16_runs["diag"]
    assert R10_KEYS <= set(r16_runs["diag"])
    assert BOUNDARY_KEY in r16_runs["boundary"]
    assert "boundary_thresholds" in r16_runs["boundary"]
    assert not (R10_KEYS & set(r16_runs["boundary"]))
    assert BOUNDARY_KEY in r16_runs["both"]
    assert "boundary_thresholds" in r16_runs["both"]
    assert R10_KEYS <= set(r16_runs["both"])
    assert {k: v for k, v in r16_runs["both"].items()
            if k not in R10_KEYS | {BOUNDARY_KEY, "boundary_thresholds"}} == r16_runs["default"]
    for key in R10_KEYS:
        assert r16_runs["both"][key] == r16_runs["diag"][key]


def test_boundary_profile_intervals_fields_and_strict_json(r16_runs):
    res = r16_runs["both"]
    json.dumps(res, allow_nan=False)
    thresholds = res["boundary_thresholds"]
    assert thresholds["n"] == 21 and thresholds["df"] == 17
    assert thresholds["threshold"] == pytest.approx(1.7202113061091922)
    assert thresholds["threshold_lr"] == pytest.approx(3.4404226122183843)
    assert thresholds["threshold_chi2"] == pytest.approx(1.352771727047709)
    assert thresholds["threshold_chi2_lr"] == pytest.approx(2.705543454095418)
    assert thresholds["two_sided_threshold"] == pytest.approx(2.442015665390634)
    assert thresholds["confidence"] == 0.95
    assert thresholds["threshold_type"] == "finite_sample_F_one_sided"
    block = res["boundary_profile_intervals"]
    assert set(block) == set(NAMES)
    for name in NAMES:
        entry = block[name]
        assert BOUNDARY_FIELDS <= set(entry)
        assert entry["boundary_status"] in ("at_bound", "near_bound", "interior")
        assert isinstance(entry["applicable"], bool)
        assert isinstance(entry["approximate"], bool)
        assert isinstance(entry["one_sided"], bool)
        assert entry["threshold_type"] == "finite_sample_F_one_sided"
        assert entry["confidence"] == 0.95
        assert entry["threshold_chi2"] == pytest.approx(1.352771727047709)
        assert entry["threshold_chi2_lr"] == pytest.approx(2.705543454095418)
        if entry["boundary_status"] == "interior":
            assert entry["low"] is None and entry["high"] is None
            assert entry["applicable"] is False and entry["one_sided"] is False
            assert entry["fit_failed"] is None and entry["open_internal"] is False
        else:
            assert entry["low"] is not None and entry["high"] is not None
            assert entry["low"] <= entry["high"]
        json.dumps(entry, allow_nan=False)
    for name in NAMES:
        param = res["profile_diagnostics"]["parameters"][name]
        assert SHAPE_FIELDS <= set(param)
        assert param["shape_class"] in (
            "two_sided", "one_sided_boundary", "one_sided_open", "flat",
            "multi_root", "fit_failed", "exact_fit", "not_assessed")
        assert param["non_identifiability"] in (
            "none", "practical", "structural_candidate", "fit_failed",
            "exact_fit", "not_assessed")
    assert "shape_summary" in res["profile_diagnostics"]
    ident = res["identifiability"]
    assert "shape_classes" in ident
    assert "multi_root_parameters" in ident
    assert "boundary_one_sided_parameters" in ident


def test_boundary_intervals_not_written_for_exact_fit_or_not_assessed(monkeypatch, r02_rows):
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
    exact = analyze(rows, "OLS", boundary_intervals=True)
    assert exact["status"] == "EXACT_FIT"
    assert BOUNDARY_KEY not in exact
    assert "boundary_thresholds" not in exact
    json.dumps(exact, allow_nan=False)

    monkeypatch.setattr(ts, "_fit_full", lambda *a, **k: None)
    missing = _analyze_groups(stage_one(r02_rows), "OLS", boundary_intervals=True)
    assert missing["status"] == "NOT_ASSESSED"
    assert BOUNDARY_KEY not in missing
    assert "boundary_thresholds" not in missing
    json.dumps(missing, allow_nan=False)


def test_cli_boundary_intervals_flag(tmp_path):
    csv_path = DATASETS / "r02_synthetic.csv"
    out = tmp_path / "r02-boundary.json"
    proc = subprocess.run(
        [sys.executable, "-m", "validation.models.two_stage_regoes", str(csv_path),
         "--method", "OLS", "--out", str(out), "--boundary-intervals"],
        cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    data = json.loads(out.read_text())
    assert BOUNDARY_KEY in data
    assert not (R10_KEYS & set(data))
    assert set(data[BOUNDARY_KEY]) == set(NAMES)
    json.dumps(data, allow_nan=False)

    out_diag = tmp_path / "r02-diag.json"
    proc = subprocess.run(
        [sys.executable, "-m", "validation.models.two_stage_regoes", str(csv_path),
         "--method", "OLS", "--out", str(out_diag), "--diagnostics"],
        cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    diag = json.loads(out_diag.read_text())
    assert BOUNDARY_KEY not in diag
    assert R10_KEYS <= set(diag)


def test_boundary_intervals_handles_n_le_4_and_nonfinite_two_sided():
    j = 3
    profs, zbest = _quadratic_profs(j, L[j], scale=1.0, n=4)
    small = _two_sided_intervals()
    for value in small.values():
        value["threshold"] = None
    out = _boundary_profile_intervals(profs, zbest, small, 4,
                                      np.full(4, 0.01), {}, 3.0)
    entry = out["zMIC"]
    assert entry["threshold"] is None and entry["threshold_lr"] is None
    assert entry["two_sided_threshold"] is None
    assert entry["applicable"] is False and entry["one_sided"] is False
    assert entry["low"] is None and entry["high"] is None
    assert "n <= 4" in entry["note"]
    json.dumps(entry, allow_nan=False)

    bad = _two_sided_intervals()
    bad["zMIC"] = dict(low=float("nan"), high=float("inf"), threshold=float("nan"))
    profs, zbest = _quadratic_profs(j, L[j], scale=1.0, n=21)
    out = _boundary_profile_intervals(profs, zbest, bad, 21, np.full(4, 0.01), {}, 3.0)
    entry = out["zMIC"]
    assert entry["two_sided_low"] is None and entry["two_sided_high"] is None
    assert entry["two_sided_threshold"] is None
    assert entry["width_ratio"] is None
    json.dumps(entry, allow_nan=False)


def test_multi_root_from_non_monotone_cache():
    class NonMonotoneProfile(_FakeProfile):
        def __init__(self):
            super().__init__()
            self.cache = {
                -1.0: (1.5, np.zeros(4), True),
                -0.5: (1.1, np.zeros(4), True),
                -0.25: (1.3, np.zeros(4), True),
                0.0: (1.0, np.zeros(4), True),
                0.25: (1.3, np.zeros(4), True),
                0.5: (1.1, np.zeros(4), True),
                1.0: (1.5, np.zeros(4), True),
            }

    closed = {n: dict(low=0.1, high=10.0, low_at_bound=False, high_at_bound=False) for n in NAMES}
    profiles = {name: [dict(value=float(v), delta_nll=0.1)
                       for v in np.linspace(0.1, 10.0, 9)] for name in NAMES}
    profs = [NonMonotoneProfile() for _ in NAMES]
    diag = _profile_diagnostics(profs, np.zeros(4), closed, profiles, 1.0, {}, "GRID_CONSISTENT")
    assert all(v["monotone"] is False for v in diag["parameters"].values())
    assert all(v["multi_root"] is True for v in diag["parameters"].values())
    assert all(v["shape_class"] == "multi_root" for v in diag["parameters"].values())


def test_applicable_and_eligible_consistency():
    j = 3
    intervals = _two_sided_intervals()
    intervals["zMIC"] = dict(low=0.0001, high=100.0, low_at_bound=True, high_at_bound=False, threshold=3.0)
    profs, zbest = _quadratic_profs(j, L[j], scale=1.0, n=21)
    out = _boundary_profile_intervals(profs, zbest, intervals, 21, np.full(4, 0.01), {"zMIC": True}, 3.0)
    assert out["zMIC"]["applicable"] is True
    diag = _shape_diag(intervals, boundary={"zMIC": True}, zbest=zbest)
    assert diag["parameters"]["zMIC"]["one_sided_interval_eligible"] is True

    flat = dict(intervals)
    flat["zMIC"] = dict(low=0.0001, high=100.0, low_at_bound=True, high_at_bound=True, threshold=3.0)
    profs, zbest = _quadratic_profs(j, L[j], scale=1e-6, n=21)
    out = _boundary_profile_intervals(profs, zbest, flat, 21, np.full(4, 0.01), {"zMIC": True}, 3.0)
    assert out["zMIC"]["applicable"] is False and out["zMIC"]["open_internal"] is True
    diag = _shape_diag(flat, boundary={"zMIC": True}, zbest=zbest)
    assert diag["parameters"]["zMIC"]["one_sided_interval_eligible"] is False

    multi_profiles = {
        name: [dict(value=float(v), delta_nll=d)
               for v, d in zip([1.0, 2.0, 3.0, 4.0, 5.0], [0.1, 1.5, 0.2, 1.5, 0.1])]
        for name in NAMES
    }
    diag = _shape_diag(intervals, boundary={"zMIC": True}, zbest=zbest, profiles_override=multi_profiles)
    assert diag["parameters"]["zMIC"]["shape_class"] == "multi_root"
    assert diag["parameters"]["zMIC"]["one_sided_interval_eligible"] is True


def test_cli_diagnostics_and_boundary_intervals_together(tmp_path):
    csv_path = DATASETS / "r02_synthetic.csv"
    out = tmp_path / "r02-both.json"
    proc = subprocess.run(
        [sys.executable, "-m", "validation.models.two_stage_regoes", str(csv_path),
         "--method", "OLS", "--out", str(out), "--diagnostics", "--boundary-intervals"],
        cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    data = json.loads(out.read_text())
    assert R10_KEYS <= set(data)
    assert BOUNDARY_KEY in data and "boundary_thresholds" in data
    json.dumps(data, allow_nan=False)

    out_default = tmp_path / "r02-default.json"
    proc = subprocess.run(
        [sys.executable, "-m", "validation.models.two_stage_regoes", str(csv_path),
         "--method", "OLS", "--out", str(out_default)],
        cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr
    default = json.loads(out_default.read_text())
    assert BOUNDARY_KEY not in default and "boundary_thresholds" not in default


# --------------------------------------------------------------------------- #
# Foerster 19_3 real-data checks
# --------------------------------------------------------------------------- #

def _foerster_groups(filename):
    slopes = list(csv.DictReader((DATASETS / "foerster-2016-timekill-v1" / "stage1-slopes-r.csv").open()))
    table = [dict(dose=float(r["dose"]), slope=float(r["slope"]),
                  se=(float(r["se"]) if r["se"] not in ("NA", "") else float("nan")), n=int(r["n"]))
             for r in slopes if r["file"] == filename and r["slope"] not in ("NA", "")]
    return groups_from_table(table, require_se=False), len(table)


def test_foerster_19_3_cx_zmic_one_sided_interval():
    groups, n = _foerster_groups("19_3_2015_WT_CX.txt")
    assert n == 9
    res = _analyze_groups(groups, "OLS", diagnostics=True, boundary_intervals=True)
    assert res["status"] == "GRID_CONSISTENT"
    assert res["box_constrained"] == {"zMIC": "lower"}
    entry = res["boundary_profile_intervals"]["zMIC"]
    assert entry["boundary_status"] == "at_bound"
    assert entry["applicable"] is True and entry["approximate"] is False
    assert entry["bound_side"] == "lower" and entry["side"] == "upper"
    assert entry["one_sided"] is True
    assert entry["low"] == pytest.approx(0.0001, rel=OPTIMIZER)
    assert entry["high"] == pytest.approx(0.000108508, rel=STATISTICAL)
    assert entry["low_at_bound"] is True and entry["high_at_bound"] is False
    assert entry["fit_failed"] is False and entry["open_internal"] is False
    assert entry["two_sided_low"] == pytest.approx(0.0001, rel=OPTIMIZER)
    assert entry["two_sided_high"] == pytest.approx(0.000111568, rel=STATISTICAL)
    assert entry["width_ratio"] == pytest.approx(0.7355, rel=COARSE)
    assert entry["threshold"] == pytest.approx(2.67514901234308, rel=OPTIMIZER)
    assert entry["threshold_lr"] == pytest.approx(2.0 * 2.67514901234308, rel=OPTIMIZER)
    zmic = res["profile_diagnostics"]["parameters"]["zMIC"]
    assert zmic["shape_class"] == "one_sided_boundary"
    assert zmic["non_identifiability"] == "none"
    assert zmic["one_sided_interval_eligible"] is True
    assert zmic["near_boundary"] is False
    assert zmic["boundary_side"] == "lower"
    assert zmic["multi_root"] is False and zmic["flat"] is False
    assert zmic["one_sided_crossing"] is True and zmic["two_sided_crossing"] is False
    assert res["identifiability"]["boundary_one_sided_parameters"] == ["zMIC"]
    assert res["identifiability"]["shape_classes"]["zMIC"] == "one_sided_boundary"
    json.dumps({k: res[k] for k in (BOUNDARY_KEY, "boundary_thresholds",
                                    "profile_diagnostics", "identifiability")}, allow_nan=False)


def test_foerster_19_3_gen_psimin_one_sided_interval():
    groups, n = _foerster_groups("19_3_2015_WT_Gen.txt")
    assert n == 12
    res = _analyze_groups(groups, "OLS", diagnostics=True, boundary_intervals=True)
    assert res["status"] == "GRID_CONSISTENT"
    assert res["box_constrained"] == {"psiMin": "lower"}
    entry = res["boundary_profile_intervals"]["psiMin"]
    assert entry["boundary_status"] == "at_bound"
    assert entry["applicable"] is True and entry["approximate"] is False
    assert entry["bound_side"] == "lower" and entry["side"] == "upper"
    assert entry["one_sided"] is True
    assert entry["low"] == pytest.approx(-20.0, rel=OPTIMIZER)
    assert entry["high"] == pytest.approx(-5.38718, rel=STATISTICAL)
    assert entry["low_at_bound"] is True and entry["high_at_bound"] is False
    assert entry["fit_failed"] is False and entry["open_internal"] is False
    assert entry["two_sided_low"] == pytest.approx(-20.0, rel=OPTIMIZER)
    assert entry["two_sided_high"] == pytest.approx(-4.53852, rel=STATISTICAL)
    assert entry["width_ratio"] == pytest.approx(0.9451, rel=COARSE)
    assert entry["threshold"] == pytest.approx(2.1554373395788864, rel=OPTIMIZER)
    pmin = res["profile_diagnostics"]["parameters"]["psiMin"]
    assert pmin["shape_class"] == "one_sided_boundary"
    assert pmin["non_identifiability"] == "none"
    assert pmin["one_sided_interval_eligible"] is True
    assert pmin["near_boundary"] is False
    assert pmin["boundary_side"] == "lower"
    assert pmin["multi_root"] is False and pmin["flat"] is False
    assert pmin["one_sided_crossing"] is True and pmin["two_sided_crossing"] is False
    assert res["identifiability"]["boundary_one_sided_parameters"] == ["psiMin"]
    assert res["identifiability"]["shape_classes"]["psiMin"] == "one_sided_boundary"
    json.dumps({k: res[k] for k in (BOUNDARY_KEY, "boundary_thresholds",
                                    "profile_diagnostics", "identifiability")}, allow_nan=False)
