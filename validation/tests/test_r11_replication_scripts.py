"""Tests for research_replication pure helpers and small entry points (R11 C1-C17)."""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
RR = ROOT / "validation" / "research_replication"
for _p in (str(ROOT), str(RR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from validation.models.two_stage_regoes import fit_two_stage, predict, weights as production_weights
from validation.research_replication import (
    expanded_coverage_v5 as ec5,
    expanded_recovery as er,
    foerster_raw_check as frc,
    formal_coverage as fc,
    interval_check as ic,
    paper_validation_sim as pvs,
    r06_real_data as r06rd,
    r07_evidence as r07e,
    r07_pd_extra_check as pdx,
    r07_wild_bootstrap as wb,
    r07_wild_hc2_diagnostic as hc2,
    real_stage1_sensitivity as rss,
    recovery as rec,
    run_validation as rv,
    software_benchmark as sb,
    summarize_paper_sim as sps,
)
from validation.tests._tol import (
    CLOSED_FORM,
    COARSE,
    CROSS_PLATFORM_SERIALIZATION,
    MACHINE_EPS_ABS,
    OPTIMIZER,
    OPTIMIZER_TIGHT,
    STATISTICAL,
)

try:
    from validation.research_replication import paper_tables as pt
except ModuleNotFoundError as exc:
    if exc.name != "matplotlib":
        raise
    pt = None

DOSES = (0.1, 0.3, 1.0, 3.0, 10.0)
HOURS = range(4)


def _linear_cfu(h):
    return 1e6 * 10 ** (-0.3 * h)


def _fit8():
    c8 = np.r_[0, np.geomspace(0.03, 30, 7)]
    z_true = np.log([0.4, 1.2, 1.4, 1.0])
    y8 = predict(c8, z_true) + np.array([0.0, 0.01, -0.02, 0.015, -0.01, 0.02, -0.015, 0.005])
    fit8 = fit_two_stage(c8, y8, np.ones(len(y8)))
    return c8, z_true, y8, fit8


def test_r06_real_data_clean_and_paper_stage_rows():
    cleaned = r06rd._clean(
        {"a": float("nan"), "b": [np.float64(1.5), np.int64(2), np.bool_(True)], "c": (float("inf"), "x")}
    )
    assert cleaned == {"a": None, "b": [1.5, 2, True], "c": [None, "x"]}
    assert type(cleaned["b"][0]) is float and type(cleaned["b"][1]) is int and cleaned["b"][2] is True
    assert isinstance(cleaned["c"], list)

    obs = [
        {"file": "f1", "dose_mg_l": "1", "time_h": "0", "count": "10", "dilution": "1000"},
        {"file": "f1", "dose_mg_l": "1", "time_h": "1", "count": "5", "dilution": "1000"},
        {"file": "f1", "dose_mg_l": "1", "time_h": "2", "count": "0", "dilution": "1000"},
        {"file": "f1", "dose_mg_l": "1", "time_h": "7", "count": "1", "dilution": "1000"},
        {"file": "f1", "dose_mg_l": "2", "time_h": "0", "count": "10", "dilution": "1000"},
        {"file": "f1", "dose_mg_l": "2", "time_h": "1", "count": "1", "dilution": "100"},
    ]
    rows = r06rd.paper_stage_rows(obs, "f1")
    assert set(rows) == {1.0, 2.0}
    d1 = rows[1.0]
    assert [p[0] for p in d1] == [0.0, 1.0, 2.0]
    assert [p[2] for p in d1] == [False, False, True]
    assert [math.exp(p[1]) for p in d1] == pytest.approx([1e6, 5e5, 100.0], rel=CLOSED_FORM)
    d2 = rows[2.0]
    assert [p[0] for p in d2] == [0.0, 1.0]
    assert [p[2] for p in d2] == [False, False]
    assert [math.exp(p[1]) for p in d2] == pytest.approx([1e6, 1e4], rel=CLOSED_FORM)


def test_r06_real_data_groups_from_table_scaling_and_se_filtering():
    tab = [
        {"dose": 1.0, "slope": math.log(10), "se": 0.1 * math.log(10), "n": 5},
        {"dose": 2.0, "slope": 1.0, "se": None, "n": 1},
        {"dose": 3.0, "slope": None, "se": 0.1, "n": 4},
        {"dose": 4.0, "slope": float("nan"), "se": 0.1, "n": 4},
        {"dose": 5.0, "slope": 1.0, "se": 0.0, "n": 4},
    ]
    req = r06rd.groups_from_table(tab)
    assert len(req) == 1
    g = req[0]
    assert g["group"] == "1" and g["concentration"] == 1.0
    assert g["slope"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert g["variance"] == pytest.approx(0.01, rel=CLOSED_FORM)
    assert g["df"] == 3 and g["sxx"] == 1.0

    noreq = r06rd.groups_from_table(tab, require_se=False)
    assert [g["group"] for g in noreq] == ["1", "2", "5"]
    assert noreq[1]["concentration"] == 2.0
    assert noreq[1]["slope"] == pytest.approx(1.0 / math.log(10), rel=CLOSED_FORM)
    assert math.isnan(noreq[1]["variance"]) and noreq[1]["df"] == 1
    assert noreq[2]["concentration"] == 5.0
    assert noreq[2]["slope"] == pytest.approx(1.0 / math.log(10), rel=CLOSED_FORM)
    assert math.isnan(noreq[2]["variance"]) and noreq[2]["df"] == 2

    raw = r06rd.groups_from_table(tab, ln_units=False)
    assert len(raw) == 1
    assert raw[0]["slope"] == pytest.approx(math.log(10), rel=CLOSED_FORM)
    assert raw[0]["variance"] == pytest.approx((0.1 * math.log(10)) ** 2, rel=CLOSED_FORM)


def test_r06_real_data_python_stage1_and_naive_stage_one():
    obs = []
    for dose in DOSES:
        for h in HOURS:
            cfu = _linear_cfu(h)
            obs.append({"file": "lin", "dose_mg_l": str(dose), "time_h": str(h),
                        "count": repr(cfu / 1e5), "dilution": "1000"})
    out = r06rd.python_stage1(obs, ["lin"])
    assert set(out) == {"lin"}
    rows = out["lin"]
    assert len(rows) == 5
    assert [r["dose"] for r in rows] == list(DOSES)
    for r in rows:
        assert r["slope"] == pytest.approx(-0.3, abs=CLOSED_FORM)
        assert r["se"] == pytest.approx(0.0, abs=CLOSED_FORM)
        assert r["status"] == "ols"
        assert r["n_censored"] == 0 and r["censored"] == 0
        assert r["n"] == 4 and r["df"] == 2

    groups = r06rd.naive_stage_one(obs + [dict(obs[1])], "lin")
    assert len(groups) == 5
    assert [g["concentration"] for g in groups] == list(DOSES)
    for g in groups:
        assert g["slope"] == pytest.approx(-0.3, abs=CLOSED_FORM)
        assert g["df"] == 2
        assert g["sxx"] == pytest.approx(5.0, rel=CLOSED_FORM)
        assert g["variance"] >= 0 and math.isfinite(g["variance"])


def test_r07_evidence_log_width_and_weights_for():
    assert r07e._log_width(0.5, 2.0) == pytest.approx(math.log(4), rel=CLOSED_FORM)
    assert r07e._log_width(-0.5, 2.0) == pytest.approx(math.log(4), rel=CLOSED_FORM)
    assert r07e._log_width(0, 1) is None
    assert r07e._log_width(-1, -2) == pytest.approx(math.log(2), rel=CLOSED_FORM)

    groups = [
        {"group": str(i), "concentration": c, "slope": 0.4 - 0.1 * i,
         "variance": 0.01 * (i + 1), "df": 3, "sxx": 1.0}
        for i, c in enumerate([0.03, 0.1, 0.3, 1.0, 3.0, 10.0])
    ]
    variances = np.array([g["variance"] for g in groups])
    for method in r07e.METHODS:
        w = r07e._weights_for(groups, method)
        assert len(w) == 6
        assert np.all(np.isfinite(w)) and np.all(w > 0)
        if method == "OLS":
            assert np.allclose(w, 1.0)
        elif method == "WLS":
            assert np.allclose(w, 1.0 / np.sqrt(variances))
    with pytest.raises(ValueError, match="Unknown method"):
        r07e._weights_for(groups, "nope")


def test_r07_evidence_width_trial_success_ols_only(monkeypatch):
    original = r07e.METHODS
    monkeypatch.setattr(r07e, "METHODS", ("OLS",))
    out = r07e.width_trial((0, 5, "design", 0))
    monkeypatch.undo()
    assert r07e.METHODS == original

    assert len(out) == 5
    assert [r["parameter"] for r in out] == ["psiMax", "psiMin", "kappa", "zMIC", "__all__"]
    for r in out:
        assert r["scenario"] == 1 and r["m"] == 5 and r["regime"] == "design" and r["replicate"] == 0
        assert r["method"] == "OLS"
        assert r["valid"] is True and r["reason"] == ""
        assert r["touch_bound"] in (0.0, 1.0)
        assert r["coverage_f"] in (0.0, 1.0) and r["covered"] in (0.0, 1.0)
    for r in out[:-1]:
        assert np.isfinite(r["log_width"]) and r["log_width"] > 0
        assert np.isfinite(r["box_fraction"]) and 0 < r["box_fraction"] <= 1
    last = out[-1]
    assert last["parameter"] == "__all__"
    assert math.isnan(last["log_width"]) and math.isnan(last["box_fraction"])
    assert last["coverage_f"] == last["covered"]


def test_r07_wild_hc2_boot_returns_four_stats():
    c8, _z_true, y8, fit8 = _fit8()
    w = np.ones(len(y8))
    rad = hc2.boot(c8, y8, w, fit8["z"], fit8["sse"], np.random.default_rng(5), "rademacher-hc2")
    mam = hc2.boot(c8, y8, w, fit8["z"], fit8["sse"], np.random.default_rng(5), "mammen")
    for F in (rad, mam):
        assert F is not None
        assert F.shape == (4,)
        assert np.all(F >= 0) and np.all(~np.isnan(F))
        assert np.any(np.isfinite(F))
    rad2 = hc2.boot(c8, y8, w, fit8["z"], fit8["sse"], np.random.default_rng(5), "rademacher-hc2")
    assert np.array_equal(rad, rad2)
    assert not np.array_equal(rad, mam)


def test_r07_pd_extra_check_sha256_parse_and_fit_timekill(tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    f.write_bytes(b"abc")
    assert pdx.sha256(f) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

    tk = tmp_path / "tk.txt"
    tk.write_text("hours \tantibiotic.conc \tcount \tdilution \n0\t1\t10\t1000\n1\t1\t5\t1000\n2\t1\t0\t1000\n")
    parsed = pdx.parse_timekill(tk)
    assert parsed == [
        {"hours": "0", "antibiotic.conc": "1", "count": "10", "dilution": "1000"},
        {"hours": "1", "antibiotic.conc": "1", "count": "5", "dilution": "1000"},
        {"hours": "2", "antibiotic.conc": "1", "count": "0", "dilution": "1000"},
    ]

    lines = ["hours\tantibiotic.conc\tcount\tdilution"]
    for dose in DOSES:
        for h in HOURS:
            lines.append(f"{h}\t{dose}\t{_linear_cfu(h) / 1e5}\t1000")
    tk2 = tmp_path / "tk2.txt"
    tk2.write_text("\n".join(lines) + "\n")

    original = pdx._analyze_groups

    def stub(groups, method):
        return {"status": "STUB", "parameters": None, "boundary": None,
                "box_constrained": None, "sse": None}

    monkeypatch.setattr(pdx, "_analyze_groups", stub)
    result = pdx.fit_timekill(tk2)
    monkeypatch.undo()
    assert pdx._analyze_groups is original

    assert result["n_rows"] == 20
    assert result["n_doses"] == 5
    assert result["n_censored"] == 0
    assert result["doses"] == list(DOSES)
    assert len(result["slopes"]) == 5
    for row in result["slopes"]:
        assert row["status"] == "ols" and row["n_censored"] == 0 and row["n"] == 4
        assert row["slope"] == pytest.approx(-0.3 * math.log(10), abs=CLOSED_FORM)
    assert result["fits"]["OLS"]["status"] == "STUB"
    assert result["fits"]["adaptive-eb"]["status"] == "STUB"
    assert result["fits"]["OLS"]["n_groups"] == 5


def test_foerster_raw_check_read_cfu_ols_and_slopes_for_file(tmp_path):
    p = tmp_path / "raw.txt"
    p.write_text("antibiotic.conc \thours \tcount \tdilution \n1\t0\t10\t1000\n1\t1\t5\t1000\n1\t2\t0\t1000\n")
    rows = frc.read_txt(p)
    assert rows == [
        {"dose": 1.0, "hours": 0.0, "count": 10.0, "dilution": 1000.0},
        {"dose": 1.0, "hours": 1.0, "count": 5.0, "dilution": 1000.0},
        {"dose": 1.0, "hours": 2.0, "count": 0.0, "dilution": 1000.0},
    ]
    assert all(isinstance(v, float) for r in rows for v in r.values())

    assert frc.cfu({"count": 0, "dilution": 1000}) == 100.0
    assert frc.cfu({"count": 5, "dilution": 1000}) == 500000.0
    assert frc.ols_slope(np.array([0.0, 1.0, 2.0, 3.0]), np.array([5.0, 4.0, 3.0, 2.0])) == -1.0

    p2 = tmp_path / "raw2.txt"
    p2.write_text(
        "antibiotic.conc \thours \tcount \tdilution \n"
        "1\t0\t10\t1000\n1\t1\t5\t1000\n1\t2\t1\t1000\n"
        "2\t0\t10\t1000\n2\t1\t2\t1000\n2\t2\t0\t1000\n"
    )
    out = frc.slopes_for_file(p2)
    assert set(out) == {1.0, 2.0}
    d1 = out[1.0]
    assert d1["n"] == 3 and d1["censored"] == 0 and d1["tobit_ok"] is True
    assert d1["ols_slope"] == pytest.approx(-math.log(10) / 2, abs=CLOSED_FORM)
    assert d1["tobit_slope"] == pytest.approx(-math.log(10) / 2, abs=OPTIMIZER)
    d2 = out[2.0]
    assert d2["n"] == 3 and d2["censored"] == 1 and d2["tobit_ok"] is True
    assert d2["ols_slope"] == pytest.approx(-math.log(100), abs=CLOSED_FORM)
    assert math.isfinite(d2["tobit_slope"]) and d2["tobit_slope"] < 0


def test_real_stage1_sensitivity_window_select_screen_shrinkage_summarise(tmp_path):
    t = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    y = np.array([1.0, 10.0, 100.0, 1000.0, 10000.0])
    stats = rss.window_stats(t, y)
    assert stats["slope"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert stats["r2"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert stats["sse"] == pytest.approx(0.0, abs=CLOSED_FORM)
    assert stats["variance"] == pytest.approx(0.0, abs=CLOSED_FORM)
    const = rss.window_stats(t, np.array([5.0, 5.0, 5.0, 5.0, 5.0]))
    assert const["r2"] == 1.0
    assert abs(const["slope"]) < 1e-12
    assert const["sse"] < 1e-30 and const["variance"] < 1e-30

    win = rss.select_window(t, y, 0.99)
    assert win["n"] == 5 and win["t0"] == 0.0 and win["t1"] == 4.0
    assert win["slope"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert rss.select_window(t, np.array([1.0, 10.0, 1.0, 10.0, 1.0]), 0.999) is None
    assert rss.select_window(np.array([0.0, 0.2, 0.4, 0.6, 0.8]), y, 0.9) is None

    curves = {
        "good": [(0, 1, "c", "r"), (1, 10, "c", "r"), (2, 100, "c", "r"), (3, 1000, "c", "r"), (4, 10000, "c", "r")],
        "short": [(0, 1, "c", "r"), (1, 2, "c", "r")],
        "neg": [(0, 1, "c", "r"), (1, -1, "c", "r"), (2, 2, "c", "r"), (3, 3, "c", "r"), (4, 4, "c", "r")],
        "noisy": [(0, 1, "c", "r"), (1, 10, "c", "r"), (2, 1, "c", "r"), (3, 10, "c", "r"), (4, 1, "c", "r")],
    }
    rows, dropped = rss.screen(curves, 0.99)
    assert len(rows) == 1 and len(dropped) == 3
    assert rows[0]["curve"] == "good" and rows[0]["condition"] == "c" and rows[0]["role"] == "r"
    assert rows[0]["n"] == 5 and rows[0]["t0"] == 0.0 and rows[0]["t1"] == 4.0
    assert rows[0]["slope"] == pytest.approx(1.0, abs=CLOSED_FORM)
    assert dropped == [
        ("short", "nonpositive_or_too_short"),
        ("neg", "nonpositive_or_too_short"),
        ("noisy", "no_window_meets_threshold"),
    ]

    lam, noise, d = rss.shrinkage(list(range(1, 11)), [100] * 10)
    assert lam == pytest.approx(0.08235294117647059, rel=CLOSED_FORM)
    assert noise == pytest.approx(7.549019607843137, rel=CLOSED_FORM)
    assert d == pytest.approx(82.5, rel=CLOSED_FORM)
    lam_c, noise_c, d_c = rss.shrinkage([2.0, 2.0, 2.0], [3, 3, 3])
    assert lam_c == 1.0 and noise_c == pytest.approx(4.8, rel=CLOSED_FORM) and d_c == 0.0

    rows_rss = [
        {"n": 5, "variance": 0.01, "df": 3, "slope": 0.5, "r2": 0.999},
        {"n": 6, "variance": 0.02, "df": 4, "slope": 0.6, "r2": 0.995},
        {"n": 4, "variance": 0.015, "df": 2, "slope": 0.55, "r2": 0.997},
    ]
    summary = rss.summarise(rows_rss, 0.99)
    expected = {
        "threshold": 0.99, "curves_used": 3, "points_median": 5.0, "points_min": 4, "points_max": 6,
        "shrinkage_adaptive": 1.0, "noise_term": 0.00028583333333333336, "spread_term": 5e-05,
        "slope_mean": 0.55, "slope_sd": 0.05, "variance_median": 0.015,
        "variance_min": 0.01, "variance_max": 0.02,
        "weight_min": 8.16496580927726, "weight_max": 8.16496580927726, "r2_min": 0.995,
    }
    assert set(summary) == set(expected)
    for key, value in expected.items():
        assert summary[key] == pytest.approx(value, rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)

    p = tmp_path / "obs.csv"
    p.write_text("curveLabel,timeHours,value,conditionId,role\nc1,0,1,cond,role\nc1,1,10,cond,role\n")
    assert rss.load_curves(p) == {"c1": [(0.0, 1.0, "cond", "role"), (1.0, 10.0, "cond", "role")]}


def test_recovery_model_jac_fd_and_estimate():
    c8 = np.r_[0, np.geomspace(0.03, 30, 7)]
    z_true = np.log([0.4, 1.2, 1.4, 1.0])
    J = rec.model_jac(c8, z_true)
    assert J.shape == (8, 4) and np.all(np.isfinite(J))
    assert J[0] == pytest.approx([0.4, 0.0, 0.0, 0.0], abs=CLOSED_FORM)
    max_err = max(
        abs(J[i, j] - (
            rv.predict(c8, np.exp(z_true + 1e-6 * np.eye(4)[j]) * rec.SIGN)[i]
            - rv.predict(c8, np.exp(z_true - 1e-6 * np.eye(4)[j]) * rec.SIGN)[i]
        ) / 2e-6)
        for i in range(len(c8)) for j in range(4)
    )
    assert max_err < 1e-6

    rng = np.random.default_rng(1)
    y = rv.predict(c8, rec.TRUE) + rng.normal(0, 0.03, len(c8))
    params, ok, edge, rank, cond, sse = rec.estimate(c8, y, rng)
    assert params == pytest.approx([0.40481084, -1.19784212, 1.40205015, 1.02322902], abs=COARSE)
    assert ok is True and edge is False and rank == 4
    assert cond == pytest.approx(5.249979001624851, rel=COARSE)
    assert sse == pytest.approx(0.003497686079754879, rel=STATISTICAL)


def test_run_validation_predict_and_fit():
    p = rv.predict(np.array([0.0, 1.0]), [0.4, -1.2, 1.4, 1.0])
    assert p.shape == (2,)
    assert p[0] == pytest.approx(0.4, abs=CLOSED_FORM)
    assert p[1] == pytest.approx(0.0, abs=CLOSED_FORM)

    c8 = np.r_[0, np.geomspace(0.03, 30, 7)]
    y8 = rv.predict(c8, [0.4, -1.2, 1.4, 1.0]) + np.array([0.0, 0.01, -0.02, 0.015, -0.01, 0.02, -0.015, 0.005])
    r = rv.fit(c8, y8, [0.001, -20, 0.1, 0.0001], [5, -0.001, 8, 100])
    assert r["parameters"] == pytest.approx(
        [0.39956880102053527, -1.2062267631884969, 1.3893796000472567, 1.007618587099181], abs=COARSE
    )
    assert r["sse"] == pytest.approx(0.001398989677767469, rel=STATISTICAL)
    assert r["success"] is True and r["starts"] == 16 and r["rank"] == 4 and r["boundary"] is False
    assert math.isfinite(r["condition"]) and r["condition"] > 1


def test_software_benchmark_independent_fit_recovers_truth():
    c8 = np.r_[0, np.geomspace(0.03, 30, 7)]
    z_true = np.log([0.4, 1.2, 1.4, 1.0])
    y = predict(c8, z_true)
    with np.errstate(divide="ignore"):
        params, sse = sb.independent_fit(c8, y, n_starts=2)
    assert params == pytest.approx([0.4, -1.2, 1.4, 1.0], abs=COARSE)
    assert 0.0 <= sse < 1e-12


def test_paper_validation_sim_simulate_custom_and_append(tmp_path, monkeypatch):
    a = pvs._simulate_custom(0, 5, "design", 0, 1)
    b = pvs._simulate_custom(0, 5, "design", 0, 1)
    assert len(a[0]) == 105 and a[0] == b[0]
    assert list(a[1]) == pytest.approx([0.4, -1.2, 1.4, 1.0])
    assert list(a[2]) == pytest.approx(np.log([0.4, 1.2, 1.4, 1.0]))
    assert a[3] == b[3]
    assert all(r["censoring"] == "none" for r in a[0])

    a = pvs._simulate_custom(0, 5, "biphasic", 0, 1)
    b = pvs._simulate_custom(0, 5, "biphasic", 0, 1)
    assert len(a[0]) == 105 and a[0] == b[0] and a[3] == {}

    rows = pvs._simulate_custom(0, 5, "lod_tobit", 0, 1)[0]
    assert len(rows) == 105
    left = [r for r in rows if r["censoring"] == "left"]
    assert len(left) == 49
    assert max(r["log10_cfu_ml"] for r in left) == pytest.approx(2.0)
    assert all(r["censoring"] in ("none", "left") for r in rows)

    p = pvs.cell_path(tmp_path, 0, 5, "design", "conf")
    assert p == tmp_path / "cells" / "conf_s0_m5_design.csv"
    assert pvs._existing_reps(p) == set()
    pvs._append(tmp_path, "conf", 0, 5, "design", [])
    assert not p.exists()
    pvs._append(tmp_path, "conf", 0, 5, "design", [{"replicate": 0, "x": 1}])
    assert p.exists() and pvs._existing_reps(p) == {0}

    original = pvs.METHODS
    monkeypatch.setattr(pvs, "METHODS", ("OLS",))
    out = pvs.trial((0, 5, "design", 0, 1, 0))
    monkeypatch.undo()
    assert pvs.METHODS == original

    assert len(out) == 4
    assert [r["parameter"] for r in out] == ["psiMax", "psiMin", "kappa", "zMIC"]
    assert [r["truth"] for r in out] == pytest.approx([0.4, -1.2, 1.4, 1.0])
    for r in out:
        assert r["method"] == "OLS" and r["valid"] is True
        assert r["scenario"] == 1 and r["m"] == 5 and r["regime"] == "design" and r["replicate"] == 0
        assert math.isfinite(r["estimate"])
        assert math.isfinite(r["F"]) and r["F"] >= 0
        assert r["dropped_groups"] == 0


def test_expanded_coverage_v5_weights_for_all_methods():
    v = np.array([0.01, 0.02, 0.03, 0.04, 0.05])
    assert set(ec5.METHODS) == {
        "OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive", "adaptive-eb", "adaptive-eb-v1"
    }
    w, lam = ec5.weights_for(v, 12, 1.0, "OLS")
    assert np.allclose(w, 1.0) and lam == 0.0
    w, lam = ec5.weights_for(v, 12, 1.0, "WLS_known")
    assert np.allclose(w, [2.0, 1.0, 0.5, 2.0, 1.0]) and lam == 0.0
    w, lam = ec5.weights_for(v, 12, 1.0, "WLS_estimated")
    assert np.allclose(w, 1.0 / np.sqrt(v)) and lam == 0.0
    w, lam = ec5.weights_for(v, 12, 1.0, "shrink50")
    assert np.allclose(w, 1.0 / np.sqrt(0.5 * v + 0.5 * v.mean())) and lam == 0.5

    groups = [{"variance": float(v[i]), "df": 10, "sxx": 1.0} for i in range(5)]
    for name in ("adaptive", "adaptive-eb"):
        w, lam = ec5.weights_for(v, 12, 1.0, name)
        w_prod, lam_prod = production_weights(groups, name)
        assert np.allclose(w, w_prod)
        assert lam == pytest.approx(lam_prod, rel=CLOSED_FORM)
    assert ec5.weights_for(v, 12, 1.0, "adaptive")[1] == pytest.approx(0.7333333333333334, rel=CLOSED_FORM)
    assert ec5.weights_for(v, 12, 1.0, "adaptive-eb")[1] == pytest.approx(0.5439142445850825, rel=CLOSED_FORM)

    w, lam = ec5.weights_for(v, 12, 1.0, "adaptive-eb-v1")
    assert lam == pytest.approx(0.9, rel=CLOSED_FORM)
    assert np.allclose(w, 1.0 / np.sqrt(0.1 * v + 0.9 * 0.03))
    with pytest.raises(ValueError, match="nope"):
        ec5.weights_for(v, 12, 1.0, "nope")


def test_expanded_recovery_run_cell_and_summarize_paper_sim_and_paper_tables(tmp_path):
    rows = er.run_cell((0, "broad", 0, 0.03, 1))
    assert len(rows) == 1
    row = rows[0]
    assert set(row) == {
        "design", "noise", "replicate", "success", "boundary", "rank", "condition", "sse",
        "a", "b", "k", "m",
    }
    assert row["design"] == "broad" and row["noise"] == 0.03 and row["replicate"] == 0
    assert row["success"] is True and row["boundary"] is False and row["rank"] == 4
    assert math.isfinite(row["condition"]) and row["condition"] > 1
    assert math.isfinite(row["sse"]) and row["sse"] > 0
    assert [row[k] for k in ("a", "b", "k", "m")] == pytest.approx([0.4, -1.2, 1.4, 1.0], abs=0.1)

    cells = tmp_path / "cells"
    out = tmp_path / "out"
    cells.mkdir()
    out.mkdir()
    cell_rows = []
    for rep in range(2):
        for meth in ("OLS", "adaptive-eb"):
            for par in range(4):
                cell_rows.append(dict(
                    scenario=0, m=5, regime="design", method=meth, parameter=par, replicate=rep,
                    estimate=1.0 + par, truth=1.0 + par, valid=True,
                    F=(0.5 if meth == "adaptive-eb" else 2.0), hksj=1.0, boundary=0,
                    log_width=0.5, touch_bound=0.0, dropped_groups=0,
                ))
    pd.DataFrame(cell_rows).to_csv(cells / "conf_s0_m5_design.csv", index=False)

    sps.summarise(cells, out, "conf")
    per = pd.read_csv(out / "conf_per_parameter.csv")
    joint = pd.read_csv(out / "conf_joint.csv")
    assert len(per) == 8 and len(joint) == 2
    assert set(per["method"]) == {"OLS", "adaptive-eb"} and set(per["parameter"]) == {0, 1, 2, 3}
    assert (per["scenario"] == 0).all() and (per["m"] == 5).all() and (per["regime"] == "design").all()
    assert (per["N"] == 2).all() and (per["V"] == 2).all() and (per["C"] == 2).all()
    assert (per["C_over_V"] == 1.0).all() and (per["C_over_N"] == 1.0).all()
    assert (per["bias"] == 0.0).all() and (per["rmse"] == 0.0).all()
    assert per["wilson_low"].iloc[0] == pytest.approx(0.3423802239546494, rel=CLOSED_FORM)
    assert (per["wilson_high"] == 1.0).all()
    assert set(joint["method"]) == {"OLS", "adaptive-eb"}
    assert (joint["joint_N"] == 2).all() and (joint["joint_V"] == 2).all() and (joint["joint_C"] == 2).all()
    assert (joint["joint_C_over_V"] == 1.0).all()

    if pt is not None:
        pair = pt.paired_joint(cells, "conf", out)
        assert len(pair) == 1
        r = pair.iloc[0]
        assert r["scenario"] == 0 and r["m"] == 5 and r["regime"] == "design"
        assert r["contrast"] == "adaptive-eb - OLS"
        assert r["n"] == 2 and r["mean_diff"] == 0.0 and r["se"] == 0.0
        assert (out / "conf_paired_joint.csv").exists()


def test_interval_check_and_formal_coverage_small():
    t5 = np.linspace(0, 1, 5)
    rng = np.random.default_rng(3)
    raw = 2.0 + 0.5 * t5[None, :] + rng.normal(0, 0.05, (21, 5))
    y, a, v, lam = ic.stats(raw, t5)
    assert y.shape == (21,) and a.shape == (21,) and v.shape == (21,)
    assert lam == pytest.approx(0.9832723315690806, rel=CLOSED_FORM)

    vv = np.linspace(0.01, 0.05, 21)
    assert np.allclose(ic.weight(vv, 0.2, "OLS"), np.ones(21))
    assert np.allclose(ic.weight(vv, 0.2, "WLS"), 1.0 / np.sqrt(vv))
    assert np.allclose(ic.weight(vv, 0.2, "fixed"), 1.0 / np.sqrt(0.5 * vv + 0.5 * vv.mean()))
    assert np.allclose(ic.weight(vv, 0.2, "adaptive"), 1.0 / np.sqrt(0.8 * vv + 0.2 * vv.mean()))
    for bad in (np.r_[0.0, np.ones(20)], -np.ones(21)):
        with pytest.raises(ValueError, match="nonpositive variance"):
            ic.weight(bad, 0.2, "OLS")

    r, fun, jac = ic.fit(y, np.ones(21), [(ic.L + ic.H) / 2])
    assert r.success is True
    assert float(r.fun @ r.fun) == pytest.approx(0.06743997545028402, rel=STATISTICAL)
    assert r.x.shape == (4,) and np.all(np.isfinite(r.x))
    assert fun(r.x).shape == (21,) and jac(r.x).shape == (21, 4)

    lo, hi, status, err, robust = ic.profile(r, fun, jac, 0, ic.CUT)
    assert lo == pytest.approx(0.4701864322624786, abs=STATISTICAL)
    assert hi == pytest.approx(0.5291193189456945, abs=STATISTICAL)
    assert status == "FINITE" and robust is False
    assert err == pytest.approx(1.313507639544298e-06, abs=OPTIMIZER_TIGHT) and err < 2e-5

    assert fc.N == 21 and fc.P == 4 and fc.DF == 17
    assert fc.F_LR == pytest.approx(4.884031330781268, rel=OPTIMIZER)
    assert fc.LR == pytest.approx(3.8414588206941205, rel=OPTIMIZER)
    assert fc.FC == pytest.approx(4.451321772468133, rel=OPTIMIZER)
    rows = fc.trial((0, 0, 0))
    rows2 = fc.trial((0, 0, 0))
    assert len(rows) == 20 and rows == rows2
    assert all(bool(r["valid"]) and bool(r["finite_sample"]) for r in rows)
    assert {r["method"] for r in rows} == {"OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive"}
    assert {r["parameter"] for r in rows} == {0, 1, 2, 3}
    assert all(r["scenario"] == 1 and r["m"] == 5 and r["condition"] == 0 and r["replicate"] == 0 for r in rows)


def test_r07_wild_bootstrap_boot_f_none_and_finite():
    c8, _z_true, y8, fit8 = _fit8()
    w = np.ones(len(c8))
    perfect = wb._boot_f(c8, predict(c8, fit8["z"]), w, fit8["z"], fit8["sse"], np.random.default_rng(1))
    assert perfect is None
    F = wb._boot_f(c8, y8, w, fit8["z"], fit8["sse"], np.random.default_rng(1))
    assert F is not None and F.shape == (4,)
    assert np.all(np.isfinite(F)) and np.all(F >= 0)
    assert F == pytest.approx(
        [0.2412597837847743, 1.3334628665401196, 4.081181027273717, 1.4913984638397153],
        rel=OPTIMIZER, abs=CROSS_PLATFORM_SERIALIZATION,
    )
    F2 = wb._boot_f(c8, y8, w, fit8["z"], fit8["sse"], np.random.default_rng(1))
    assert np.array_equal(F, F2)
