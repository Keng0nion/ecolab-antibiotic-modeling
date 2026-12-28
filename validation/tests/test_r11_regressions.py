"""Tests for R11: cross-module boundary, error-path and state-restoration regressions."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
_RESEARCH_REPLICATION = ROOT / "validation" / "research_replication"
if str(_RESEARCH_REPLICATION) not in sys.path:
    sys.path.insert(0, str(_RESEARCH_REPLICATION))

import validation.models.two_stage_regoes as ts
from validation.models.profile import finite_sample_threshold
from validation.paper_number_check import _archive_layout, _bools, _check, _require
from validation.research_replication import (
    batch_resume,
    convert_timekill,
    independent_recompute,
    r05_validation,
    r06_validation,
)
from validation.research_replication import r07_box_relaxation as box
from validation.tests._tol import CLOSED_FORM, OPTIMIZER, STATISTICAL


# --------------------------------------------------------------------------- #
# D1: nested box contexts and exception restoration
# --------------------------------------------------------------------------- #

def test_box_context_nested_and_exception_restores():
    old_L, old_H = ts.L.copy(), ts.H.copy()
    with box._box(True) as patched:
        assert patched is ts
        assert np.array_equal(ts.L, box.L_RELAX)
        assert np.array_equal(ts.H, box.H_RELAX)
        with box._box(False) as inner:
            assert inner is ts
            assert np.allclose(ts.L, np.log([.001, .001, .1, .0001]))
            assert np.allclose(ts.H, np.log([5, 20, 8, 100]))
        assert np.array_equal(ts.L, box.L_RELAX)
        assert np.array_equal(ts.H, box.H_RELAX)
    assert np.array_equal(ts.L, old_L)
    assert np.array_equal(ts.H, old_H)

    with pytest.raises(RuntimeError, match="boom"):
        with box._box(True):
            assert np.array_equal(ts.L, box.L_RELAX)
            raise RuntimeError("boom")
    assert np.array_equal(ts.L, old_L)
    assert np.array_equal(ts.H, old_H)


# --------------------------------------------------------------------------- #
# D2: failed profile retry cache and non-finite endpoint fallback
# --------------------------------------------------------------------------- #

def test_profile_failed_cache_and_endpoint_inf_bisection(monkeypatch):
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 7)]
    y = np.ones(len(c))
    w = np.ones(len(c))
    original = ts._restricted_fit
    calls = []

    def failed_fit(*args, **kwargs):
        calls.append((args, kwargs))
        return (np.inf, None, False)

    with monkeypatch.context() as m:
        m.setattr(ts, "_restricted_fit", failed_fit)
        profile = ts._Profile(c, y, w, 0, np.zeros(4), 1.0, len(c))
        assert profile.eval(0.5) == (np.inf, None, False)
        assert profile.failed == 1
        assert math.isinf(profile.delta(0.5))
        assert profile.failed == 1
        assert profile.eval(0.5) == (np.inf, None, False)
        assert profile.failed == 1
        assert profile.retries == 1
        assert profile.retry_successes == 0
        assert len(calls) == 2
    assert ts._restricted_fit is original

    class StepProfile:
        j = 0
        z_best = np.zeros(4)

        def __init__(self):
            self.endpoint_records = {}

        def delta(self, q):
            return 0.0 if q < 0.1 else float("inf")

    step = StepProfile()
    q, at_bound, delta = ts._find_endpoint(step, 0.5, 1, 0.0)
    assert 0.0 < q < 0.1
    assert at_bound is False
    assert delta == 0.0
    assert step.endpoint_records[(1, 0.5)]["fit_failed"] is True


# --------------------------------------------------------------------------- #
# D3: extra profile thresholds on both sides of the base threshold
# --------------------------------------------------------------------------- #

def test_profile_intervals_extra_thresholds_both_branches():
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 7)]
    z_true = np.log([0.4, 1.2, 1.4, 1.0])
    rng = np.random.default_rng(7)
    y = ts.predict(c, z_true) + rng.normal(0.0, 0.01, len(c))
    w = np.ones(len(c))
    fit = ts.fit_two_stage(c, y, w)
    assert fit is not None and fit["success"]
    n = len(c)
    thr = finite_sample_threshold(n, 4)
    assert thr is not None

    def profiles():
        return [ts._Profile(c, y, w, j, fit["z"], fit["sse"], n) for j in range(4)]

    out_same, threshold = ts._profile_intervals(
        profiles(), fit["z"], n, [0.1] * 4,
        extra_thresholds={"psiMax": (thr, "hksj", 1.2)},
    )
    assert threshold == pytest.approx(thr)
    base_same = out_same["psiMax"]
    assert base_same["type"] == "profile_F"
    robust_same = base_same["robust"]
    assert robust_same["threshold_factor"] == 1.0
    assert robust_same["hksj_factor"] == 1.2
    assert robust_same["mhk_factor"] == 1.2
    assert robust_same["type"] == "profile_F_hksj"
    assert robust_same["low"] == pytest.approx(base_same["low"])
    assert robust_same["high"] == pytest.approx(base_same["high"])

    out_wide, _ = ts._profile_intervals(
        profiles(), fit["z"], n, [0.1] * 4,
        extra_thresholds={"psiMax": (thr * 2, "hksj", 1.2)},
    )
    base_wide = out_wide["psiMax"]
    robust_wide = base_wide["robust"]
    assert robust_wide["threshold_factor"] == 2.0
    assert robust_wide["threshold"] == pytest.approx(thr * 2)
    assert robust_wide["hksj_factor"] == 1.2
    assert robust_wide["mhk_factor"] == 1.2
    assert robust_wide["type"] == "profile_F_hksj"
    assert robust_wide["low"] <= base_wide["low"]
    assert robust_wide["high"] >= base_wide["high"]
    assert robust_wide["low"] < base_wide["low"]
    assert robust_wide["high"] > base_wide["high"]


# --------------------------------------------------------------------------- #
# D4: paper number check bool parsing, archive layout and failure exits
# --------------------------------------------------------------------------- #

def test_paper_number_check_bools_archive_layout_require_and_check(tmp_path, capsys):
    flags = _bools(pd.Series(["True", "1", "yes", " false", "0", ""]))
    assert flags.tolist() == [True, True, True, False, False, False]

    _archive_layout(ROOT)
    assert "OK  archive layout" in capsys.readouterr().out

    with pytest.raises(SystemExit) as exc:
        _archive_layout(tmp_path)
    assert "FAIL archive layout" in str(exc.value)

    with pytest.raises(FileNotFoundError, match="missing required evidence file"):
        _require(tmp_path / "nope")

    with pytest.raises(SystemExit) as exc:
        _check("x", 1.0, 2.0)
    assert exc.value.code == 1


# --------------------------------------------------------------------------- #
# D5: batch resume atomic writes, task grids and formal merge
# --------------------------------------------------------------------------- #

def test_batch_resume_atomic_tasks_and_merge(tmp_path):
    target = tmp_path / "x.csv"
    batch_resume.atomic_csv([{"a": 1}], target)
    assert target.is_file()
    assert not (tmp_path / "x.tmp").exists()
    assert pd.read_csv(target).to_dict("records") == [{"a": 1}]

    formal = batch_resume.tasks_for("formal", 2)
    assert len(formal) == 12
    assert formal[0] == (0, 0, 0)
    audit = batch_resume.tasks_for("audit", 1)
    assert len(audit) == 30
    assert audit[0] == (0, 0, 0, "OLS")

    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(RuntimeError, match="Incomplete run; resume before summarizing"):
        batch_resume.merge(out, "formal", 1)

    for idx, (s, c, i) in enumerate(batch_resume.tasks_for("formal", 1)):
        rows = [
            dict(scenario=s + 1, m=[5, 12][c], replicate=i, method=method, parameter=p,
                 estimate=1.0, truth=1.0, valid=True, finite_sample=True, raw_f=True,
                 asymptotic=True, boundary=False)
            for method in batch_resume.METHODS for p in range(4)
        ]
        pd.DataFrame(rows).to_csv(out / f"formal_{idx:05d}.csv", index=False)

    batch_resume.merge(out, "formal", 1)
    trials = pd.read_csv(out / "formal_trials.csv")
    summary = pd.read_csv(out / "formal_summary.csv")
    assert len(trials) == 120
    assert len(summary) == 120
    first = summary.iloc[0]
    assert first["coverage_f"] == pytest.approx(1.0)
    assert first["coverage_lr"] == pytest.approx(1.0)
    assert first["wilson_low"] == pytest.approx(0.2065, abs=STATISTICAL)
    assert first["wilson_high"] == pytest.approx(1.0)
    assert first["bias"] == pytest.approx(0.0)
    assert first["rmse"] == pytest.approx(0.0)


# --------------------------------------------------------------------------- #
# D6: independent recomputation error and boundary paths
# --------------------------------------------------------------------------- #

def test_independent_recompute_error_and_boundary_paths():
    with pytest.raises(ValueError, match="at least five groups"):
        independent_recompute.threshold_df(4)
    assert independent_recompute.f_threshold(21) == pytest.approx(4.451322, abs=OPTIMIZER)
    assert independent_recompute.r06_wrong_threshold(12) == pytest.approx(5.317655, abs=OPTIMIZER)

    assert all(math.isnan(v) for v in independent_recompute.wilson_interval(0, 0))
    lo, hi, centre, half = independent_recompute.wilson_interval(5, 10)
    assert lo == pytest.approx(0.2366, abs=STATISTICAL)
    assert hi == pytest.approx(0.7634, abs=STATISTICAL)
    assert centre == pytest.approx(0.5)
    assert half == pytest.approx(0.2634, abs=STATISTICAL)
    lo, hi, centre, half = independent_recompute.wilson_interval(0, 10)
    assert lo == pytest.approx(0.0, abs=CLOSED_FORM)
    assert hi == pytest.approx(0.2775, abs=STATISTICAL)
    assert centre == pytest.approx(0.1388, abs=STATISTICAL)
    assert half == pytest.approx(0.1388, abs=STATISTICAL)

    assert math.isnan(independent_recompute.mcse(0.5, 0))

    counts = independent_recompute.coverage_counts([True, False, True], [True, True, False])
    assert counts["N"] == 3 and counts["V"] == 2 and counts["C"] == 1
    assert counts["C_over_V"] == pytest.approx(0.5)
    assert counts["C_over_N"] == pytest.approx(1 / 3)
    with pytest.raises(ValueError, match="same shape"):
        independent_recompute.coverage_counts([True, False], [True])

    with pytest.raises(ValueError, match="2-D"):
        independent_recompute.joint_coverage([True, False])

    with pytest.raises(ValueError, match="at least three points"):
        independent_recompute.ols_slope_variance([0, 1], [1, 2])
    with pytest.raises(ValueError, match="distinct"):
        independent_recompute.ols_slope_variance([0, 0, 1], [1, 2, 3])
    slope, variance = independent_recompute.ols_slope_variance([0, 1, 2, 3], [5, 4, 3, 2])
    assert slope == pytest.approx(-1.0)
    assert variance == pytest.approx(0.0)


# --------------------------------------------------------------------------- #
# D7: R05/R06 simulation regimes and cell checkpoint IO
# --------------------------------------------------------------------------- #

def test_r05_r06_simulate_regimes_and_cell_io(tmp_path):
    rows_a, truth_a, z_a, meta_a = r05_validation.simulate(0, 5, "design", 0)
    rows_b, truth_b, z_b, meta_b = r05_validation.simulate(0, 5, "design", 0)
    assert len(rows_a) == 105
    assert rows_a == rows_b
    assert np.allclose(truth_a, [0.4, -1.2, 1.4, 1.0])
    assert np.allclose(truth_b, truth_a)
    assert np.allclose(z_a, np.log(np.abs(truth_a)))
    assert meta_a == {"outlier_index": -1}
    assert meta_b == meta_a

    for regime in ("design", "lod", "contam", "trend", "ar1"):
        rows, truth, z_true, meta = r06_validation.simulate(0, 5, regime, 0)
        assert len(rows) == 105
        assert np.allclose(truth, [0.4, -1.2, 1.4, 1.0])
        assert np.allclose(z_true, np.log(np.abs(truth)))
        if regime == "lod":
            values = [r["log10_cfu_ml"] for r in rows]
            assert min(values) >= 2.0
            assert any(v == 2.0 for v in values)
        if regime == "contam":
            assert meta["contam_index"] >= 1
            assert meta["outlier_index"] == -1
        if regime in ("design", "trend", "ar1"):
            assert meta == {"outlier_index": -1, "contam_index": -1}

    tau_a = r06_validation.simulate(0, 5, "tau", 0)
    tau_b = r06_validation.simulate(0, 5, "tau", 0)
    assert tau_a[0] == tau_b[0]
    assert np.allclose(tau_a[1], tau_b[1])
    assert np.allclose(tau_a[2], tau_b[2])
    assert tau_a[3] == tau_b[3] == {"outlier_index": -1, "contam_index": -1}

    assert r05_validation.cell_path(tmp_path, 0, 5, "design") == (
        tmp_path / "r05_cells" / "r05_s0_m5_gdesign.csv"
    )
    assert r06_validation.cell_path(tmp_path, 0, 5, "design") == (
        tmp_path / "r06_cells" / "r06_s0_m5_gdesign.csv"
    )

    for mod, folder in ((r05_validation, "r05_cells"), (r06_validation, "r06_cells")):
        buffers = {(0, 5, "design"): [{"a": 1}]}
        mod.flush_cells(tmp_path, buffers)
        path = tmp_path / folder / f"{folder[:3]}_s0_m5_gdesign.csv"
        assert path.is_file()
        assert not path.with_suffix(".tmp").exists()
        assert pd.read_csv(path).to_dict("records") == [{"a": 1}]
        assert buffers == {(0, 5, "design"): [{"a": 1}]}, (
            "flush_cells rewrites the accumulated buffer without clearing it"
        )


# --------------------------------------------------------------------------- #
# D8: convert_timekill error paths and empty summary
# --------------------------------------------------------------------------- #

def test_convert_timekill_error_paths_and_empty_summary():
    with pytest.raises(ValueError, match="file not found in table: nope"):
        convert_timekill.foerster_rows([], "nope")

    no_zero = [{"file": "x", "time_h": "1", "count": "10", "dilution": "1000", "dose_mg_l": "1.0"}]
    with pytest.raises(ValueError, match="no hour-0 rows for x"):
        convert_timekill.foerster_rows(no_zero, "x")

    duplicate = [
        {"file": "x", "time_h": "0", "count": "10", "dilution": "1000", "dose_mg_l": "1.0"},
        {"file": "x", "time_h": "0", "count": "10", "dilution": "1000", "dose_mg_l": "1.0"},
    ]
    with pytest.raises(ValueError, match=r"duplicate time point in x dose 1\.0"):
        convert_timekill.foerster_rows(duplicate, "x")

    assert convert_timekill.summary([]) == {
        "rows": 0, "groups": 0, "concentrations": 0, "min_timepoints": 0, "left_censored": 0,
    }
