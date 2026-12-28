"""Tests for R09: opt-in HC3 profile intervals and HC3 Tobit-LOD coverage diagnostics."""
import csv
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import f as f_dist

from validation.models.two_stage_regoes import NAMES, analyze
from validation.research_replication.r07_tobit_lod import _summary_rows, _tasks, trial
from validation.tests._tol import CLOSED_FORM

DATASETS = Path(__file__).parents[1] / "datasets"


def _rows(name):
    with (DATASETS / name).open() as f:
        return list(csv.DictReader(f))


def _tobit_rows():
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
    return rows


def test_default_analyze_has_no_hc3_keys():
    rows = _rows("r02_synthetic.csv")
    a = analyze(rows, "adaptive-eb")
    assert "hc3_profile_intervals" not in a
    assert "hc3_thresholds" not in a
    assert a == analyze(rows, "adaptive-eb", hc3_intervals=False)
    assert "hc3_profile_intervals" not in analyze(rows, "OLS")


def test_hc3_profile_intervals_opt_in_and_formula():
    rows = _rows("r02_synthetic.csv")
    r = analyze(rows, "adaptive-eb", hc3_intervals=True)
    assert set(r["hc3_profile_intervals"]) == set(NAMES)
    assert set(r["hc3_thresholds"]) == set(NAMES)
    n = len(r["groups"])
    df = n - 4
    fcrit = float(f_dist.ppf(0.95, 1, df))
    for name in NAMES:
        iv = r["hc3_profile_intervals"][name]
        raw = r["inference"]["hc3_factors"][name]
        q = max(1.0, raw if raw is not None else 1e9)
        want = 0.5 * n * math.log1p(q * fcrit / df)
        assert iv["threshold"] == pytest.approx(want, rel=CLOSED_FORM)
        assert r["hc3_thresholds"][name] == pytest.approx(want, rel=CLOSED_FORM)
        assert iv["hc3_factor"] == pytest.approx(q, rel=CLOSED_FORM)
        assert iv["type"] == "profile_F_hc3"
        assert iv["confidence"] == 0.95
        assert iv["low"] <= r["parameters"][name] <= iv["high"]
        assert abs(iv["delta_nll_low"] - want) < 5e-3
        assert abs(iv["delta_nll_high"] - want) < 5e-3
        f_iv = r["profile_intervals"][name]
        assert iv["low"] <= f_iv["low"] + 1e-12
        assert iv["high"] >= f_iv["high"] - 1e-12
    assert "hc3_profile_intervals" in r["limitations"]
    json.dumps(r, allow_nan=False)


def test_hc3_threshold_equals_f_threshold_when_factor_below_one():
    rows = _rows("r02_synthetic.csv")
    r = analyze(rows, "adaptive-eb", hc3_intervals=True)
    for name in NAMES:
        raw = r["inference"]["hc3_factors"][name]
        if raw is not None and raw <= 1.0:
            assert r["hc3_thresholds"][name] == pytest.approx(r["delta_nll_threshold"], rel=CLOSED_FORM)
            assert r["hc3_profile_intervals"][name]["low"] == pytest.approx(
                r["profile_intervals"][name]["low"], rel=CLOSED_FORM)
            assert r["hc3_profile_intervals"][name]["high"] == pytest.approx(
                r["profile_intervals"][name]["high"], rel=CLOSED_FORM)


def test_hc3_intervals_tobit_path():
    rows = _tobit_rows()
    default = analyze(rows, "adaptive-eb", censoring="tobit")
    assert "hc3_profile_intervals" not in default
    r = analyze(rows, "adaptive-eb", censoring="tobit", hc3_intervals=True)
    assert r["stage_one_censoring"] == "tobit"
    assert set(r["hc3_profile_intervals"]) == set(NAMES)
    for name in NAMES:
        iv = r["hc3_profile_intervals"][name]
        assert iv["low"] <= r["parameters"][name] <= iv["high"]
        assert iv["hc3_factor"] >= 1.0
    json.dumps(r, allow_nan=False)


def test_tobit_lod_trial_default_keys_unchanged():
    res = trial((0, 12, 0))
    assert len(res) == 5
    expected = {"scenario", "m", "replicate", "method", "valid", "reason", "dropped_groups",
                "n_groups", "coverage_f", "coverage_mhk", "joint_f", "boundary", "rel_rmse"}
    assert set(res[0]) == expected
    assert any(r["valid"] for r in res)


def test_tobit_lod_trial_include_hc3():
    res = trial((0, 12, 0), include_hc3=True)
    assert len(res) == 5
    for r in res:
        if not r["valid"]:
            continue
        assert 0.0 <= r["coverage_f"] <= 1.0
        assert 0.0 <= r["coverage_hc3"] <= 1.0
        assert r["coverage_hc3"] >= r["coverage_f"] - 1e-12
        assert r["coverage_hc3_mhk"] >= r["coverage_hc3"] - 1e-12
        assert r["joint_hc3"] >= r["joint_f"] - 1e-12
        assert r["joint_hc3_mhk"] >= r["joint_hc3"] - 1e-12
        assert all(f"covered_hc3_{name}" in r for name in NAMES)
        assert all(f"F_{name}" in r and f"hc3_q_{name}" in r for name in NAMES)
        assert r["mean_hc3_width_factor"] >= 1.0
        assert r["bonferroni_width_factor"] > 1.0
        assert r["scheffe_width_factor"] > r["bonferroni_width_factor"]


def test_tobit_lod_tasks_replicate_start():
    t0 = _tasks(20)
    assert len(t0) == 800
    assert t0[0][:3] == (0, 5, 0)
    assert t0[-1][:3] == (7, 40, 19)
    assert all(not t[4] for t in t0)
    t1 = _tasks(20, 20)
    assert t1[0][:3] == (0, 5, 20)
    assert t1[-1][:3] == (7, 40, 39)
    t2 = _tasks(2, 5, ("adaptive-eb",), True)
    assert len(t2) == 8 * 5 * 2
    assert all(t[3] == ("adaptive-eb",) and t[4] for t in t2)


def test_tobit_lod_summary_columns():
    d_default = pd.DataFrame(trial((0, 12, 0)))
    s_default = _summary_rows(d_default, False)[0]
    assert list(s_default) == ["m", "method", "n_total", "n_valid", "valid_rate", "coverage_f",
                               "coverage_mhk", "joint_f", "boundary_rate", "rel_rmse",
                               "mean_dropped_groups"]
    d_hc3 = pd.DataFrame(trial((0, 12, 0), include_hc3=True))
    s_hc3 = _summary_rows(d_hc3, True)[0]
    for key in ("coverage_hc3", "coverage_hc3_mhk", "coverage_bonferroni", "coverage_scheffe",
                "joint_mhk", "joint_hc3", "joint_hc3_mhk", "joint_bonferroni", "joint_scheffe",
                "mean_hc3_width_factor", "mean_hc3_mhk_width_factor",
                "bonferroni_width_factor", "scheffe_width_factor"):
        assert key in s_hc3
