"""R24 tests for the R05/R06 validation and real-data scripts.

Covers r06_validation, r06_real_data, r05_validation, r05_optimizer_stress and
r06_optimizer_stress with synthetic small inputs and monkeypatched engine calls.
No implementation code is changed.
"""

from __future__ import annotations

import csv
import json
import math
import sys

import numpy as np
import pytest

from validation.models import two_stage_regoes as ts
from validation.research_replication import r05_optimizer_stress as r05s
from validation.research_replication import r05_validation as r05v
from validation.research_replication import r06_optimizer_stress as r06s
from validation.research_replication import r06_real_data as r06rd
from validation.research_replication import r06_validation as r06v


def _groups(n=21):
    groups = []
    for i in range(n):
        groups.append({
            "group": f"g{i}",
            "concentration": 0.03 * (1.2 ** i),
            "slope": 0.1 + 0.01 * i,
            "variance": 0.01 + 0.001 * i,
            "df": 3,
            "sxx": 1.0,
            "lag1_autocorrelation": 0.1,
            "durbin_watson": 2.0,
            "curvature_p": 0.5,
            "hc3_ratio": 1.0,
            "repeated_minimum": False,
        })
    return groups


class _FakePool:
    def __init__(self, max_workers=None):
        self.max_workers = max_workers

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def map(self, func, tasks, chunksize=1):
        return [func(task) for task in tasks]


# ---------------------------------------------------------------------------
# r06_validation
# ---------------------------------------------------------------------------
def test_r24_r06_validation_simulate_all_regimes():
    for regime in r06v.REGIMES:
        rows, truth, z_true, meta = r06v.simulate(0, 5, regime, 0)
        assert len(rows) == len(r06v.X) * 5
        assert len(truth) == 4
        assert len(z_true) == 4
        assert set(meta) == {"outlier_index", "contam_index"}
        if regime == "outlier":
            assert meta["outlier_index"] >= 0
        if regime == "contam":
            assert meta["contam_index"] >= 0
        if regime == "lod":
            assert all(row["log10_cfu_ml"] >= r06v.LOD_LOG10 for row in rows)
        assert all(row["censoring"] == "none" for row in rows)


def test_r24_r06_validation_stage_one_meta():
    groups = _groups()
    meta = r06v._stage_one_meta(groups, np.zeros(len(groups)))
    assert meta["s1_median_lag1"] == pytest.approx(0.1)
    assert meta["s1_median_durbin_watson"] == pytest.approx(2.0)
    assert meta["s1_curvature_flags"] == 0
    assert meta["s1_median_hc3_ratio"] == pytest.approx(1.0)
    assert meta["s1_n_repeated_minimum"] == 0
    assert "s1_variance_trend_rho" in meta


def test_r24_r06_validation_trial_branches(monkeypatch):
    groups = _groups()
    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(r06v, "simulate", lambda scenario, m, regime, i: ([], truth, z_true, {}))
    monkeypatch.setattr(r06v, "stage_one", lambda rows: groups)
    monkeypatch.setattr(r06v, "METHODS", ("OLS", "adaptive-eb"))
    monkeypatch.setattr(r06v, "weights", lambda g, method: (np.ones(len(g)), 0.0))
    monkeypatch.setattr(r06v, "_adaptive_eb_full", lambda g, robust=True: (
        np.ones(len(g)), 0.0, 5.0, 0.1, {"robust_used": True}
    ))
    monkeypatch.setattr(r06v, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r06v, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(r06v, "_hc3_factors", lambda c, y, w, z, sse: np.array([1.0, 1.0, 1.0, 1.0]))
    monkeypatch.setattr(r06v, "_hksj_factor", lambda c, y, w, z, sse: 1.0)
    rows = r06v.trial((0, 5, "design", 0))
    assert len(rows) == 2 * 4
    assert all(row["valid"] for row in rows)
    assert rows[0]["scenario"] == 1
    assert rows[0]["method"] == "OLS"
    assert any(row["method"] == "adaptive-eb" and row["robust_eb"] for row in rows)

    monkeypatch.setattr(r06v, "fit_two_stage", lambda c, y, w: None)
    failed = r06v.trial((0, 5, "design", 0))
    assert len(failed) == 8
    assert all(row["invalid_reason"] == "fit_failed" for row in failed)

    def raise_value(g, method):
        raise ValueError("zero variance")

    monkeypatch.setattr(r06v, "weights", raise_value)
    monkeypatch.setattr(r06v, "METHODS", ("OLS",))
    zero = r06v.trial((0, 5, "design", 0))
    assert len(zero) == 4
    assert all(row["invalid_reason"] == "zero_variance" for row in zero)


def test_r24_r06_validation_cells_run_pending_merge(monkeypatch, tmp_path):
    rows = [{"scenario": 1, "truth": 0.4, "m": 5, "regime": "design", "replicate": 0,
             "method": "OLS", "parameter": "psiMax", "estimate": 0.4, "valid": True,
             "F": 1.0, "hc3": 1.0, "hksj": 1.0, "boundary": False, "robust_eb": False,
             "prior_df": np.nan, "tau2_dl": 0.0, "i2": 0.0,
             "s1_median_lag1": 0.1, "s1_median_durbin_watson": 2.0,
             "s1_curvature_flags": 0, "s1_median_hc3_ratio": 1.0,
             "s1_n_repeated_minimum": 0, "s1_variance_trend_rho": 0.1}]
    r06v.flush_cells(tmp_path, {(0, 5, "design"): rows})
    path = r06v.cell_path(tmp_path, 0, 5, "design")
    assert path.exists()
    assert len(path.read_text(encoding="utf-8").splitlines()) == 2

    monkeypatch.setattr(r06v, "M_LIST", (5,))
    monkeypatch.setattr(r06v, "REGIMES", ("design",))
    monkeypatch.setattr(r06v, "trial", lambda task: rows)
    monkeypatch.setattr(r06v, "ProcessPoolExecutor", _FakePool)
    out = tmp_path / "run"
    r06v.run_pending(out, [0], 1, 1)
    assert r06v.cell_path(out, 0, 5, "design").exists()
    r06v.run_pending(out, [0], 1, 1)

    monkeypatch.setattr(r06v, "TRUTHS", np.array([[0.4, -1.2, 1.4, 1.0]]))
    monkeypatch.setattr(r06v, "METHODS", ("OLS", "adaptive-eb"))
    merge_out = tmp_path / "merge"
    merge_out.mkdir()
    frame_rows = []
    for method in ("OLS", "adaptive-eb"):
        for parameter in ts.NAMES:
            for replicate in (0, 1):
                frame_rows.append({
                    "scenario": 1, "truth": 0.4, "m": 5, "regime": "design", "replicate": replicate,
                    "method": method, "parameter": parameter, "estimate": 0.4 + 0.01 * replicate,
                    "valid": True, "F": 1.0, "hc3": 1.0, "hksj": 1.0, "boundary": False,
                    "robust_eb": method == "adaptive-eb", "prior_df": 5.0 if method == "adaptive-eb" else np.nan,
                    "tau2_dl": 0.0, "i2": 0.0, "s1_median_lag1": 0.1, "s1_median_durbin_watson": 2.0,
                    "s1_curvature_flags": 0, "s1_median_hc3_ratio": 1.0,
                    "s1_n_repeated_minimum": 0, "s1_variance_trend_rho": 0.1,
                })
    r06v.flush_cells(merge_out, {(0, 5, "design"): frame_rows})
    r06v.merge(merge_out, 2)
    assert (merge_out / "r06_trials.csv.gz").exists()
    assert (merge_out / "r06_joint.csv.gz").exists()
    assert (merge_out / "r06_summary.csv").exists()
    assert (merge_out / "r06_per_parameter.csv").exists()
    payload = json.loads((merge_out / "r06_summary.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r06_validation"
    assert payload["nRows"] == len(frame_rows)
    assert payload["nDataSets"] == 2
    assert r06v.profile_f_critical_value(5) > 0.0


def test_r24_r06_validation_e2e_and_main(monkeypatch, tmp_path):
    groups = _groups()
    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(r06v, "simulate", lambda scenario, m, regime, i: ([], truth, z_true, {}))
    monkeypatch.setattr(r06v, "stage_one", lambda rows: groups)
    monkeypatch.setattr(r06v, "_adaptive_eb_full", lambda g, robust=True: (
        np.ones(len(g)), 0.0, 5.0, 0.1, {"robust_used": True}
    ))
    monkeypatch.setattr(r06v, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r06v, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(ts, "analyze", lambda rows, method: {
        "status": "GRID_CONSISTENT",
        "profile_intervals": {name: {"low": -10.0, "high": 10.0} for name in ts.NAMES},
    })
    out = tmp_path / "e2e"
    out.mkdir()
    r06v.e2e(out, 1)
    payload = json.loads((out / "r06_e2e_consistency.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r06_e2e"
    assert payload["datasets"] == 1
    assert payload["parameter_intervals"] == 4

    monkeypatch.setattr(r06v, "e2e", lambda out, n: None)
    monkeypatch.setattr(sys, "argv", ["r06_validation.py", "--e2e", "1", "--out", str(tmp_path)])
    r06v.main()

    monkeypatch.setattr(r06v, "run_pending", lambda out, truths, replicates, workers: None)
    monkeypatch.setattr(r06v, "merge", lambda out, replicates: None)
    monkeypatch.setattr(r06v, "cell_path", lambda out, s, m, g: tmp_path / "cell.csv")
    (tmp_path / "cell.csv").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["r06_validation.py", "--merge-only", "--out", str(tmp_path)])
    r06v.main()


# ---------------------------------------------------------------------------
# r06_real_data
# ---------------------------------------------------------------------------
def _real_obs():
    return [
        {"file": "f1", "time_h": "0", "count": "10", "dilution": "100", "dose_mg_l": "1", "censored": "0"},
        {"file": "f1", "time_h": "0", "count": "20", "dilution": "200", "dose_mg_l": "1", "censored": "0"},
        {"file": "f1", "time_h": "1", "count": "5", "dilution": "100", "dose_mg_l": "1", "censored": "0"},
        {"file": "f1", "time_h": "2", "count": "0", "dilution": "100", "dose_mg_l": "1", "censored": "1"},
        {"file": "f1", "time_h": "7", "count": "9", "dilution": "100", "dose_mg_l": "1", "censored": "0"},
    ]


def test_r24_r06_real_data_helpers(monkeypatch, tmp_path):
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "foerster-2016-timekill-v1.csv").write_text(
        "file,time_h,count,dilution,dose_mg_l,censored\nf1,0,10,100,1,0\n", encoding="utf-8"
    )
    obs = r06rd.load_observations(dataset)
    assert obs[0]["file"] == "f1"

    rows = _real_obs()
    stage = r06rd.paper_stage_rows(rows, "f1")
    assert set(stage) == {1.0}
    pts = stage[1.0]
    assert len(pts) == 4
    assert pts[0][0] == 0.0
    assert pts[1][0] == 0.0
    assert pts[2][0] == 1.0
    assert pts[3][0] == 2.0
    assert pts[3][2] is True

    monkeypatch.setattr(r06rd, "tobit_slope", lambda t, y, cens: {
        "slope": 2.302585, "se": 0.2302585, "n": len(t), "n_censored": sum(cens), "status": "bounded",
    })
    py = r06rd.python_stage1(rows, ["f1"])
    assert py["f1"][0]["slope"] == pytest.approx(1.0)
    assert py["f1"][0]["se"] == pytest.approx(0.1)
    assert py["f1"][0]["censored"] == 1

    table = [
        {"dose": 1.0, "slope": 2.302585, "se": 0.2302585, "n": 5},
        {"dose": 2.0, "slope": 1.0, "se": None, "n": 4},
        {"dose": 3.0, "slope": None, "se": 0.1, "n": 4},
    ]
    groups = r06rd.groups_from_table(table, ln_units=True, require_se=True)
    assert len(groups) == 1
    assert groups[0]["slope"] == pytest.approx(1.0)
    assert groups[0]["variance"] == pytest.approx(0.01)
    groups_all = r06rd.groups_from_table(table, ln_units=False, require_se=False)
    assert len(groups_all) == 2
    assert math.isnan(groups_all[1]["variance"])

    monkeypatch.setattr(r06rd, "stage_one", lambda rows: [{"group": "1", "slope": 0.5}])
    naive = r06rd.naive_stage_one(rows, "f1")
    assert naive == [{"group": "1", "slope": 0.5}]


def test_r24_r06_real_data_main(monkeypatch, tmp_path):
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "foerster-2016-timekill-v1.csv").write_text(
        "file,time_h,count,dilution,dose_mg_l,censored\nf1,0,10,100,1,0\n", encoding="utf-8"
    )
    mapping = {"rows": [{
        "table": "S1", "row": 1, "file": "f1", "antibiotic": "AZ", "strain": "WT",
        "published": {"psiMax": 0.9, "psiMin": -1.1, "kappa": 1.0, "zMIC": 2.0},
    }]}
    (dataset / "published-parameter-mapping.json").write_text(json.dumps(mapping), encoding="utf-8")
    r_slopes = tmp_path / "r-slopes.csv"
    with r_slopes.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "dose", "slope", "se", "n", "n_censored", "method"])
        writer.writeheader()
        writer.writerow({"file": "f1", "dose": 1.0, "slope": 2.302585, "se": 0.2302585,
                         "n": 5, "n_censored": 1, "method": "censReg"})
    r_drc = tmp_path / "r-drc.csv"
    with r_drc.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "ok", "kappa", "psiMax", "psiMin", "zMIC", "n_conc"])
        writer.writeheader()
        writer.writerow({"file": "f1", "ok": "TRUE", "kappa": 1.0, "psiMax": 0.9,
                         "psiMin": -1.1, "zMIC": 2.0, "n_conc": 5})

    monkeypatch.setattr(r06rd, "load_observations", lambda path: _real_obs())
    monkeypatch.setattr(r06rd, "python_stage1", lambda obs, files: {"f1": [{
        "dose": 1.0, "n": 5, "censored": 1, "status": "bounded", "slope": 1.0, "se": 0.1,
    }]})
    monkeypatch.setattr(r06rd, "naive_stage_one", lambda obs, f: _groups(5))
    monkeypatch.setattr(r06rd, "_stage_one_summary", lambda groups: {
        "n_repeated_minimum": 0, "n_curvature_flags": 0, "median_lag1_autocorrelation": 0.1,
    })

    def fake_analyze(groups, method):
        params = {"psiMax": 0.4, "psiMin": -0.5, "kappa": 1.0, "zMIC": 2.0}
        return {
            "status": "GRID_CONSISTENT",
            "parameters": params,
            "profile_intervals": {name: {"low": params[name] - 1.0, "high": params[name] + 1.0} for name in ts.NAMES},
            "familywise_profile_intervals": {
                name: {"scheffe": {"low": params[name] - 2.0, "high": params[name] + 2.0},
                       "bonferroni": {"low": params[name] - 1.5, "high": params[name] + 1.5}}
                for name in ts.NAMES
            },
            "boundary": {name: False for name in ts.NAMES},
            "groups": groups,
            "sse": 0.1,
            "robust_eb": False,
            "inference": {"hksj_factor": 1.0},
            "diagnostics": {"variance_trend": {"log_concentration": {"spearman_rho": 0.1}}},
        }

    monkeypatch.setattr(r06rd, "_analyze_groups", fake_analyze)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "r06_real_data.py", "--dataset", str(dataset), "--r-slopes", str(r_slopes),
        "--r-drc", str(r_drc), "--out", str(out),
    ])
    r06rd.main()
    assert (out / "r06_real_data.json").exists()
    assert (out / "r06_real_data_detail.json").exists()
    assert (out / "r06_real_fits.csv").exists()
    assert (out / "r06_real_parity.csv").exists()
    assert (out / "r06_real_published.csv").exists()
    payload = json.loads((out / "r06_real_data.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r06_real_data"
    assert payload["summary"]["files"] == 1
    assert payload["summary"]["stage1_parity"]["compared"] == 1


# ---------------------------------------------------------------------------
# r05_validation
# ---------------------------------------------------------------------------
def test_r24_r05_validation_simulate_and_trial(monkeypatch):
    for regime in r05v.REGIMES:
        rows, truth, z_true, meta = r05v.simulate(0, 5, regime, 0)
        assert len(rows) == len(r05v.X) * 5
        assert len(truth) == 4
        if regime == "outlier":
            assert meta["outlier_index"] >= 0
    assert r05v._fcrit() > 0.0
    groups = _groups()
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    w = np.ones(len(groups))
    assert r05v._dl_denominator(c, y, w, np.zeros(4)) > 0.0

    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(r05v, "simulate", lambda scenario, m, regime, i: ([], truth, z_true, {}))
    monkeypatch.setattr(r05v, "stage_one", lambda rows: groups)
    monkeypatch.setattr(r05v, "METHODS", ("OLS", "adaptive-eb"))
    monkeypatch.setattr(r05v, "weights", lambda g, method: (np.ones(len(g)), 0.0))
    monkeypatch.setattr(r05v, "_adaptive_eb_full", lambda g, robust=True: (
        np.ones(len(g)), 0.0, 5.0, 0.1, {"robust_used": True}
    ))
    monkeypatch.setattr(r05v, "fit_two_stage", lambda c, y, w, starts=None: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r05v, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(r05v, "_hc3_factors", lambda c, y, w, z, sse: np.array([1.0, 1.0, 1.0, 1.0]))
    monkeypatch.setattr(r05v, "_hksj_factor", lambda c, y, w, z, sse: 1.0)
    rows = r05v.trial((0, 5, "design", 0))
    assert len(rows) == 8
    assert all(row["valid"] for row in rows)
    assert any(row["method"] == "adaptive-eb" and row["robust_eb"] for row in rows)

    monkeypatch.setattr(r05v, "fit_two_stage", lambda c, y, w, starts=None: None)
    failed = r05v.trial((0, 5, "design", 0))
    assert len(failed) == 8
    assert all(row["valid"] is False for row in failed)


def test_r24_r05_validation_cells_merge_main(monkeypatch, tmp_path):
    rows = [{"scenario": 1, "truth": 0.4, "m": 5, "regime": "design", "replicate": 0,
             "method": "OLS", "parameter": "psiMax", "estimate": 0.4, "valid": True,
             "F": 1.0, "hc3": 1.0, "hksj": 1.0, "boundary": False, "robust_eb": False,
             "prior_df": np.nan, "tau2_dl": 0.0, "i2": 0.0}]
    r05v.flush_cells(tmp_path, {(0, 5, "design"): rows})
    assert r05v.cell_path(tmp_path, 0, 5, "design").exists()

    monkeypatch.setattr(r05v, "M_LIST", (5,))
    monkeypatch.setattr(r05v, "REGIMES", ("design",))
    monkeypatch.setattr(r05v, "trial", lambda task: rows)
    monkeypatch.setattr(r05v, "ProcessPoolExecutor", _FakePool)
    out = tmp_path / "run"
    r05v.run_pending(out, [0], 1, 1)
    assert r05v.cell_path(out, 0, 5, "design").exists()
    r05v.run_pending(out, [0], 1, 1)

    monkeypatch.setattr(r05v, "TRUTHS", np.array([[0.4, -1.2, 1.4, 1.0]]))
    monkeypatch.setattr(r05v, "METHODS", ("OLS", "adaptive-eb"))
    merge_out = tmp_path / "merge"
    merge_out.mkdir()
    frame_rows = []
    for method in ("OLS", "adaptive-eb"):
        for parameter in ts.NAMES:
            for replicate in (0, 1):
                frame_rows.append({
                    "scenario": 1, "truth": 0.4, "m": 5, "regime": "design", "replicate": replicate,
                    "method": method, "parameter": parameter, "estimate": 0.4 + 0.01 * replicate,
                    "valid": True, "F": 1.0, "hc3": 1.0, "hksj": 1.0, "boundary": False,
                    "robust_eb": method == "adaptive-eb", "prior_df": 5.0 if method == "adaptive-eb" else np.nan,
                    "tau2_dl": 0.0, "i2": 0.0,
                })
    r05v.flush_cells(merge_out, {(0, 5, "design"): frame_rows})
    r05v.merge(merge_out, 2)
    assert (merge_out / "r05_trials.csv.gz").exists()
    assert (merge_out / "r05_summary.csv").exists()
    payload = json.loads((merge_out / "r05_summary.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r05_validation"
    assert payload["nRows"] == len(frame_rows)
    assert payload["nDataSets"] == 2

    monkeypatch.setattr(r05v, "run_pending", lambda out, truths, replicates, workers: None)
    monkeypatch.setattr(r05v, "merge", lambda out, replicates: None)
    monkeypatch.setattr(r05v, "cell_path", lambda out, s, m, g: tmp_path / "cell.csv")
    (tmp_path / "cell.csv").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["r05_validation.py", "--merge-only", "--out", str(tmp_path)])
    r05v.main()


# ---------------------------------------------------------------------------
# r05_optimizer_stress / r06_optimizer_stress
# ---------------------------------------------------------------------------
def test_r24_r05_optimizer_stress_problem_one_main(monkeypatch, tmp_path):
    z_true, noise, y = r05s.problem(r05s.SEED)
    assert len(z_true) == 4
    assert noise in r05s.NOISES
    assert len(y) == len(r05s.X)
    z2, noise2, y2 = r05s.problem(r05s.SEED)
    assert np.array_equal(y, y2)

    monkeypatch.setattr(r05s, "fit_two_stage", lambda c, y, w, starts=None: {"sse": 1.0})
    monkeypatch.setattr(r05s, "_fit_full", lambda c, y, w, starts: (1.0, None))
    monkeypatch.setattr(r05s, "_sobol_starts", lambda n, seed: [[0.0] * 4 for _ in range(n)])
    result = r05s.one(r05s.SEED)
    assert result["seed"] == r05s.SEED
    assert result["sse_ref"] == 1.0
    for name in ("rand4", "sobol8", "sobol16", "sobol32"):
        assert result[f"{name}_gap"] == 0.0
        assert result[f"{name}_ms"] >= 0.0

    def fake_one(seed):
        out = {"seed": seed, "noise": 0.01, "sse_ref": 1.0}
        for name in ("rand4", "sobol8", "sobol16", "sobol32"):
            out[f"{name}_gap"] = 0.0
            out[f"{name}_ms"] = 1.0
        return out

    monkeypatch.setattr(r05s, "one", fake_one)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["r05_optimizer_stress.py", "--problems", "1", "--workers", "1", "--out", str(out)])
    r05s.main()
    payload = json.loads((out / "r05_optimizer_stress.json").read_text(encoding="utf-8"))
    assert payload["problems"] == 1
    assert set(payload["summary"]) == {"rand4", "sobol8", "sobol16", "sobol32"}


def test_r24_r06_optimizer_stress_problem_one_main(monkeypatch, tmp_path):
    z_true, noise, y = r06s.problem(r06s.SEED)
    assert len(z_true) == 4
    assert noise in r06s.NOISES
    assert len(y) == len(r06s.X)

    monkeypatch.setattr(r06s, "_algebraic_starts", lambda c, y, w: [[0.0] * 4])
    monkeypatch.setattr(r06s, "_sobol_starts", lambda n, seed: [[0.0] * 4 for _ in range(n)])
    monkeypatch.setattr(r06s, "_full_starts", lambda seed, n, c, y, w: [[0.0] * 4])
    monkeypatch.setattr(r06s, "_fit_full", lambda c, y, w, starts: (1.0, None))
    result = r06s.one(r06s.SEED)
    assert result["seed"] == r06s.SEED
    assert result["sse_ref"] == 1.0
    for name in r06s.DESIGNS:
        assert result[f"{name}_gap"] == 0.0
        assert result[f"{name}_ms"] >= 0.0
        assert result[f"{name}_n_starts"] >= 1

    def fake_one(seed):
        out = {"seed": seed, "noise": 0.01, "sse_ref": 1.0, "n_ref_starts": 3}
        for name in r06s.DESIGNS:
            out[f"{name}_gap"] = 0.0
            out[f"{name}_ms"] = 1.0
            out[f"{name}_n_starts"] = 2
        return out

    monkeypatch.setattr(r06s, "one", fake_one)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["r06_optimizer_stress.py", "--problems", "1", "--workers", "1", "--out", str(out)])
    r06s.main()
    payload = json.loads((out / "r06_optimizer_stress.json").read_text(encoding="utf-8"))
    assert payload["problems"] == 1
    assert set(payload["summary"]) == set(r06s.DESIGNS)
    assert payload["failing_seeds"] == {name: [] for name in r06s.DESIGNS}
