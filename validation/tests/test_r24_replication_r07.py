"""R24 tests for the R07 evidence, box-relaxation, Tobit and bootstrap scripts.

Covers r07_evidence, r07_box_relaxation, r07_tobit, r07_tobit_lod and
r07_wild_bootstrap with synthetic small inputs and monkeypatched engine calls.
No implementation code is changed.
"""

from __future__ import annotations

import csv
import json
import math
import sys

import numpy as np
import pandas as pd
import pytest

from validation.models import two_stage_regoes as ts
from validation.research_replication import r07_box_relaxation as r07b
from validation.research_replication import r07_evidence as r07e
from validation.research_replication import r07_tobit as r07t
from validation.research_replication import r07_tobit_lod as r07l
from validation.research_replication import r07_wild_bootstrap as r07w


def _groups(n=21):
    return [{
        "group": f"g{i}", "concentration": 0.03 * (1.2 ** i), "slope": 0.1 + 0.01 * i,
        "variance": 0.01 + 0.001 * i, "df": 3, "sxx": 1.0,
        "lag1_autocorrelation": 0.1, "durbin_watson": 2.0, "curvature_p": 0.5,
        "hc3_ratio": 1.0, "repeated_minimum": False,
    } for i in range(n)]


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
# r07_evidence
# ---------------------------------------------------------------------------
def test_r24_r07_evidence_weights_and_log_width(monkeypatch):
    groups = _groups()
    monkeypatch.setattr(r07e, "_adaptive_eb_full", lambda g, robust=True: (
        np.full(len(g), 2.0), 0.0, 5.0, 0.1, {"robust_used": robust},
    ))
    monkeypatch.setattr(r07e, "weights", lambda g, method: (np.full(len(g), 3.0), 0.0))
    assert np.all(r07e._weights_for(groups, "eb-r04") == 2.0)
    assert np.all(r07e._weights_for(groups, "adaptive-eb") == 2.0)
    assert np.all(r07e._weights_for(groups, "OLS") == 3.0)
    assert r07e._log_width(1.0, 10.0) == pytest.approx(math.log(10.0))
    assert r07e._log_width(0.0, 10.0) is None
    assert r07e._log_width(-1.0, -10.0) == pytest.approx(math.log(10.0))


def test_r24_r07_evidence_width_trial_branches(monkeypatch):
    groups = _groups()
    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(r07e, "simulate", lambda scenario, m, regime, rep: ([], truth, z_true, {}))
    monkeypatch.setattr(r07e, "stage_one", lambda rows: groups)
    monkeypatch.setattr(r07e, "METHODS", ("OLS",))
    monkeypatch.setattr(r07e, "_weights_for", lambda g, method: np.ones(len(g)))
    monkeypatch.setattr(r07e, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r07e, "_covariance", lambda c, y, w, z, sse: {"se_z": np.full(4, 0.1)})

    class FakeProfile:
        def __init__(self, *args, **kwargs):
            pass

        def eval(self, q):
            return 0.0

    monkeypatch.setattr(r07e, "_Profile", FakeProfile)
    monkeypatch.setattr(r07e, "_profile_intervals", lambda profs, z, n, h0, extra: (
        {name: {"low": -10.0, "high": 10.0, "low_at_bound": False, "high_at_bound": False}
         for name in ts.NAMES}, 1.0
    ))
    rows = r07e.width_trial((0, 5, "design", 0))
    assert len(rows) == 5
    assert all(row["valid"] for row in rows)
    assert rows[-1]["parameter"] == "__all__"

    monkeypatch.setattr(r07e, "fit_two_stage", lambda c, y, w: None)
    failed = r07e.width_trial((0, 5, "design", 0))
    assert len(failed) == 5
    assert all(row["reason"] == "fit_failed" for row in failed)

    def raise_value(g, method):
        raise ValueError("zero variance")

    monkeypatch.setattr(r07e, "_weights_for", raise_value)
    zero = r07e.width_trial((0, 5, "design", 0))
    assert len(zero) == 5
    assert all(row["reason"] == "zero_variance" for row in zero)


def test_r24_r07_evidence_run_width_and_refits(monkeypatch, tmp_path):
    def fake_width_trial(task):
        rows = []
        for method in ("OLS", "adaptive-eb"):
            for parameter in (*ts.NAMES, "__all__"):
                rows.append({
                    "scenario": 1, "m": 5, "regime": "design", "replicate": 0,
                    "method": method, "parameter": parameter, "valid": True, "reason": "",
                    "coverage_f": 1.0, "log_width": 1.0, "box_fraction": 0.5,
                    "touch_bound": 0.0, "covered": 1.0,
                })
        return rows

    monkeypatch.setattr(r07e, "width_trial", fake_width_trial)
    monkeypatch.setattr(r07e, "ProcessPoolExecutor", _FakePool)
    monkeypatch.setattr(r07e, "TRUTHS", np.array([[0.4, -1.2, 1.4, 1.0]]))
    monkeypatch.setattr(r07e, "M_LIST", (5,))
    monkeypatch.setattr(r07e, "REGIMES", ("design",))
    monkeypatch.setattr(r07e, "METHODS", ("OLS", "adaptive-eb"))
    out = tmp_path / "width"
    r07e.run_width(out, 1, 1)
    assert (out / "r07_width_trials.csv.gz").exists()
    assert (out / "r07_width_per_parameter.csv").exists()
    assert (out / "r07_width_summary.csv").exists()
    payload = json.loads((out / "r07_width.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r07_width"
    assert "5" in payload["checkpoints"]

    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(r07e, "simulate", lambda scenario, m, regime, rep: ([], truth, z_true, {}))
    monkeypatch.setattr(r07e, "stage_one", lambda rows: _groups())
    monkeypatch.setattr(r07e, "_adaptive_eb_full", lambda g, robust=True: (
        np.ones(len(g)), 0.0, 5.0, 0.1, {"robust_used": True},
    ))
    monkeypatch.setattr(r07e, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r07e, "_fit_full", lambda c, y, w, starts: (0.5, None))
    monkeypatch.setattr(r07e, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    check = r07e._refit_check(0, 5, "design", 0, n_random=2)
    assert check["scenario"] == 1
    assert check["relative_sse_improvement"] == pytest.approx(0.5)
    summary = r07e._summarize_refits([check, check])
    assert summary["n_checked"] == 2
    assert summary["n_improved_gt_1e6"] == 2
    assert summary["all_truth_covered"] is True


def test_r24_r07_evidence_run_mechanism_and_main(monkeypatch, tmp_path):
    rows = []
    for truth in (-0.4, 0.5):
        for m in (12, 40):
            for replicate in (0, 1):
                for parameter in ("psiMin", "kappa"):
                    rows.append({
                        "scenario": 1, "truth": truth, "m": m, "regime": "design",
                        "replicate": replicate, "method": "adaptive-eb", "parameter": parameter,
                        "estimate": truth + 0.01, "valid": True, "F": 1.0,
                    })
    trials = tmp_path / "trials.csv"
    pd.DataFrame(rows).to_csv(trials, index=False)
    monkeypatch.setattr(r07e, "simulate", lambda *args: ([], np.array([0.4, -1.2, 1.4, 1.0]),
                                                         np.log([0.4, 1.2, 1.4, 1.0]), {}))
    monkeypatch.setattr(r07e, "analyze", lambda rows, method: {
        "status": "GRID_CONSISTENT",
        "profile_intervals": {"kappa": {"low": 0.5, "high": 1.5}},
    })
    monkeypatch.setattr(r07e, "_refit_check", lambda scenario_idx, m, regime, rep, n_random=200: {
        "scenario": scenario_idx + 1, "m": m, "regime": regime, "replicate": rep,
        "relative_sse_improvement": 0.0, "truth_covered": [True, True, True, True],
    })
    out = tmp_path / "mech"
    r07e.run_mechanism(trials, out)
    payload = json.loads((out / "r07_mechanism.json").read_text(encoding="utf-8"))
    assert "psiMin" in payload and "kappa" in payload
    assert payload["refit_summary"]["n_checked"] >= 2
    assert payload["kappa"]["design_sc7_m40_profile_interval"] == {"low": 0.5, "high": 1.5}

    monkeypatch.setattr(r07e, "run_width", lambda out, replicates, workers: None)
    monkeypatch.setattr(r07e, "run_mechanism", lambda trials, out: None)
    monkeypatch.setattr(sys, "argv", ["r07_evidence.py", "width", "--out", str(tmp_path)])
    r07e.main()
    monkeypatch.setattr(sys, "argv", ["r07_evidence.py", "mechanism", "--trials", str(trials), "--out", str(tmp_path)])
    r07e.main()


# ---------------------------------------------------------------------------
# r07_box_relaxation
# ---------------------------------------------------------------------------
def test_r24_r07_box_context_and_stress(monkeypatch):
    old_L, old_H = ts.L.copy(), ts.H.copy()
    with r07b._box(False) as module:
        assert module is ts
        assert np.allclose(ts.L, np.log([.001, .001, .1, .0001]))
    assert np.allclose(ts.L, old_L)
    assert np.allclose(ts.H, old_H)
    with r07b._box(True):
        assert np.allclose(ts.L, r07b.L_RELAX)
        assert np.allclose(ts.H, r07b.H_RELAX)
    assert np.allclose(ts.L, old_L)

    monkeypatch.setattr(ts, "_algebraic_starts", lambda c, y, w: [[0.0] * 4])
    monkeypatch.setattr(ts, "_sobol_starts", lambda n, seed: [[0.0] * 4 for _ in range(n)])
    monkeypatch.setattr(ts, "_full_starts", lambda seed, n, c, y, w: [[0.0] * 4])

    class Result:
        def __init__(self, x):
            self.x = np.asarray(x)

    def fake_fit_full(c, y, w, starts):
        mid = (ts.L + ts.H) / 2
        return 1.0, Result(mid)

    monkeypatch.setattr(ts, "_fit_full", fake_fit_full)
    out = r07b.stress_one(r07b.STRESS_SEED)
    assert out["seed"] == r07b.STRESS_SEED
    assert out["default_gap"] == 0.0
    assert out["relaxed_gap"] == 0.0
    assert out["default_boundary"] == 0
    assert out["relaxed_boundary"] == 0


def test_r24_r07_box_coverage_trial_and_real_data(monkeypatch, tmp_path):
    groups = _groups()
    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(r07b, "simulate", lambda scenario, m, regime, rep: ([], truth, z_true, {}))
    monkeypatch.setattr(ts, "stage_one", lambda rows: groups)
    monkeypatch.setattr(ts, "_adaptive_eb_full", lambda g, robust=True: (
        np.ones(len(g)), 0.0, 5.0, 0.1, {"robust_used": True},
    ))
    monkeypatch.setattr(ts, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(ts, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(ts, "_hksj_factor", lambda c, y, w, z, sse: 1.0)
    rows = r07b._coverage_trial((0, 5, "design", 0))
    assert len(rows) == 2
    assert {row["box"] for row in rows} == {"default", "relaxed"}
    assert all(row["valid"] for row in rows)

    monkeypatch.setattr(ts, "fit_two_stage", lambda c, y, w: None)
    failed = r07b._coverage_trial((0, 5, "design", 0))
    assert all(row["reason"] == "fit_failed" for row in failed)

    def raise_value(g, robust=True):
        raise ValueError("zero variance")

    monkeypatch.setattr(ts, "_adaptive_eb_full", raise_value)
    zero = r07b._coverage_trial((0, 5, "design", 0))
    assert all(row["reason"] == "zero_variance" for row in zero)

    dataset = tmp_path / "dataset"
    dataset.mkdir()
    with (dataset / "stage1-slopes-r.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "dose", "slope", "se", "n"])
        writer.writeheader()
        writer.writerow({"file": "f1", "dose": 1.0, "slope": 0.5, "se": 0.1, "n": 5})
    drc = tmp_path / "drc.csv"
    with drc.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "ok", "kappa", "psiMax", "psiMin", "zMIC"])
        writer.writeheader()
        writer.writerow({"file": "f1", "ok": "TRUE", "kappa": 1.0, "psiMax": 0.4, "psiMin": -0.5, "zMIC": 2.0})

    def fake_analyze(groups, method):
        return {
            "status": "GRID_CONSISTENT",
            "parameters": {"psiMax": 0.4, "psiMin": -0.5, "kappa": 1.0, "zMIC": 2.0},
            "boundary": {name: False for name in ts.NAMES},
            "box_constrained": {},
        }

    monkeypatch.setattr(ts, "_analyze_groups", fake_analyze)
    real = r07b.real_data(dataset, drc)
    assert len(real) == 4
    assert {row["box"] for row in real} == {"default", "relaxed"}
    assert all(row["status"] == "GRID_CONSISTENT" for row in real)
    assert all("max_rel_vs_drc" in row for row in real)


def test_r24_r07_box_main(monkeypatch, tmp_path):
    monkeypatch.setattr(r07b, "ProcessPoolExecutor", _FakePool)
    monkeypatch.setattr(r07b, "stress_one", lambda seed: {
        "seed": seed, "noise": 0.01, "default_gap": 0.0, "relaxed_gap": 0.0,
        "default_ms": 1.0, "relaxed_ms": 1.0, "default_boundary": 0, "relaxed_boundary": 0,
    })
    monkeypatch.setattr(r07b, "_coverage_trial", lambda task: [
        {"scenario": 1, "m": 12, "regime": "design", "replicate": 0, "box": box,
         "valid": True, "reason": "", "coverage_f": 1.0, "coverage_mhk": 1.0,
         "joint_f": 1.0, "boundary": 0.0, "rel_rmse": 0.1}
        for box in ("default", "relaxed")
    ])
    monkeypatch.setattr(r07b, "real_data", lambda dataset, drc: [
        {"box": box, "file": "f1", "method": method, "status": "GRID_CONSISTENT",
         "psiMax": 0.4, "psiMin": -0.5, "kappa": 1.0, "zMIC": 2.0,
         "boundary": [], "box_constrained": {}, "max_rel_vs_drc": 0.0}
        for box in ("default", "relaxed") for method in ("OLS", "adaptive-eb")
    ])
    monkeypatch.setattr(r07b, "TRUTHS", np.array([[0.4, -1.2, 1.4, 1.0]]))
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "r07_box_relaxation.py", "--workers", "1", "--stress-problems", "1", "--replicates", "1",
        "--dataset", str(tmp_path), "--drc", str(tmp_path / "drc.csv"), "--out", str(out),
    ])
    r07b.main()
    assert (out / "r07_box_stress.json").exists()
    assert (out / "r07_box_coverage_trials.csv").exists()
    assert (out / "r07_box_coverage_summary.csv").exists()
    assert (out / "r07_box_real.csv").exists()
    assert (out / "r07_box_real_summary.json").exists()
    payload = json.loads((out / "r07_box_relaxation.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r07_box_relaxation"
    assert set(payload["stress"]) == {"default", "relaxed"}


# ---------------------------------------------------------------------------
# r07_tobit
# ---------------------------------------------------------------------------
def test_r24_r07_tobit_rows_and_main(monkeypatch, tmp_path):
    monkeypatch.setattr(r07t, "paper_stage_rows", lambda obs, file: {
        1.0: [(0.0, math.log(1000.0), False), (1.0, math.log(100.0), True)],
    })
    rows = r07t.rows_for_file([], "f1")
    assert len(rows) == 2
    assert rows[0]["censoring"] == "none"
    assert rows[1]["censoring"] == "left"
    assert rows[1]["censored"] == 1

    dataset = tmp_path / "dataset"
    dataset.mkdir()
    with (dataset / "stage1-slopes-r.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "dose", "method", "slope", "se"])
        writer.writeheader()
        writer.writerow({"file": "f1", "dose": 1.0, "method": "censReg", "slope": "0.5", "se": "0.1"})
        writer.writerow({"file": "f2", "dose": 1.0, "method": "censReg", "slope": "NA", "se": "NA"})
    monkeypatch.setattr(r07t, "load_observations", lambda path: [{"file": "f1"}, {"file": "f2"}])
    monkeypatch.setattr(r07t, "paper_stage_rows", lambda obs, file: {
        1.0: [(0.0, math.log(1000.0), False), (1.0, math.log(100.0), True)],
    })

    def fake_tobit(t, y, cens):
        if any(cens):
            return {"n": len(t), "n_censored": sum(cens), "status": "unbounded", "slope": None, "se": None}
        return {"n": len(t), "n_censored": 0, "status": "bounded", "slope": 0.5, "se": 0.1}

    monkeypatch.setattr(r07t, "tobit_slope", fake_tobit)

    def fake_stage_one(rows, censoring="ols", on_unbounded="raise"):
        if on_unbounded == "raise":
            raise ValueError("unbounded groups")
        return [{"group": "1"}]

    monkeypatch.setattr(r07t, "stage_one", fake_stage_one)
    monkeypatch.setattr(r07t, "analyze", lambda rows, method, censoring="ols": {
        "status": "GRID_CONSISTENT",
        "parameters": {"psiMax": 0.4, "psiMin": -0.5, "kappa": 1.0, "zMIC": 2.0},
        "boundary": {name: False for name in ts.NAMES},
        "box_constrained": {},
        "stage_one_censoring": "tobit",
        "groups": [{"n_censored": 1}],
    })
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "r07_tobit.py", "--dataset", str(dataset), "--out", str(out),
    ])
    r07t.main()
    assert (out / "r07_tobit_parity.csv").exists()
    payload = json.loads((out / "r07_tobit.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r07_tobit"
    assert payload["summary"]["unbounded_python"] == 2
    assert payload["summary"]["all_censored_error_checks"][0]["raised"] is True
    assert payload["summary"]["demo_analyze"]["status"] == "GRID_CONSISTENT"


# ---------------------------------------------------------------------------
# r07_tobit_lod
# ---------------------------------------------------------------------------
def test_r24_r07_tobit_lod_simulate_fields_and_trial(monkeypatch):
    rows, truth, z_true = r07l.simulate_lod(0, 5, 0)
    assert len(rows) == len(r07l.X) * 5
    assert all(row["log10_cfu_ml"] >= r07l.LOD_LOG10 for row in rows)
    assert any(row["censoring"] == "left" for row in rows)
    assert all(row["censored"] in (0, 1) for row in rows)

    fields = r07l._empty_coverage_fields(False)
    assert set(fields) == {"coverage_f", "coverage_mhk", "joint_f"}
    fields_hc3 = r07l._empty_coverage_fields(True)
    assert "coverage_hc3" in fields_hc3
    assert "F_psiMax" in fields_hc3
    invalid = r07l._invalid_row(0, 5, 0, "OLS", "too_few_groups", 1, 3, False)
    assert invalid["valid"] is False
    assert invalid["reason"] == "too_few_groups"

    groups = _groups()
    monkeypatch.setattr(r07l, "simulate_lod", lambda scenario, m, i: (
        [{"group": str(k)} for k in range(len(groups))], truth, z_true))
    monkeypatch.setattr(r07l, "stage_one", lambda rows, censoring="ols", on_unbounded="raise": groups)
    monkeypatch.setattr(r07l, "METHODS", ("OLS",))
    monkeypatch.setattr(r07l, "weights", lambda g, method: (np.ones(len(g)), 0.0))
    monkeypatch.setattr(r07l, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r07l, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(r07l, "_hksj_factor", lambda c, y, w, z, sse: 1.0)
    monkeypatch.setattr(r07l, "_hc3_factors", lambda c, y, w, z, sse: np.array([1.0, 1.0, 1.0, 1.0]))
    base = r07l.trial((0, 5, 0, ("OLS",), False))
    assert len(base) == 1
    assert base[0]["valid"] is True
    assert "coverage_hc3" not in base[0]
    hc3 = r07l.trial((0, 5, 0, ("OLS",), True))
    assert len(hc3) == 1
    assert "coverage_hc3" in hc3[0]
    assert "F_psiMax" in hc3[0]

    monkeypatch.setattr(r07l, "stage_one", lambda rows, censoring="ols", on_unbounded="raise": groups[:2])
    too_few = r07l.trial((0, 5, 0, ("OLS",), False))
    assert too_few[0]["reason"] == "too_few_groups"

    monkeypatch.setattr(r07l, "stage_one", lambda rows, censoring="ols", on_unbounded="raise": groups)
    monkeypatch.setattr(r07l, "fit_two_stage", lambda c, y, w: None)
    failed = r07l.trial((0, 5, 0, ("OLS",), False))
    assert failed[0]["reason"] == "fit_failed"

    def raise_value(g, method):
        raise ValueError("zero variance")

    monkeypatch.setattr(r07l, "weights", raise_value)
    zero = r07l.trial((0, 5, 0, ("OLS",), False))
    assert zero[0]["reason"] == "zero_variance"

    tasks = r07l._tasks(2, replicate_start=3, methods=("OLS",), include_hc3=True)
    assert len(tasks) == len(r07l.TRUTHS) * len(r07l.M_LIST) * 2
    assert tasks[0][2] == 3
    assert tasks[0][4] is True


def test_r24_r07_tobit_lod_summary_and_main(monkeypatch, tmp_path):
    rows = []
    for m in (5, 8):
        for method in ("OLS", "adaptive-eb"):
            rows.append({
                "m": m, "method": method, "valid": True, "coverage_f": 1.0, "coverage_mhk": 1.0,
                "joint_f": 1.0, "boundary": 0.0, "rel_rmse": 0.1, "dropped_groups": 0,
                "coverage_hc3": 1.0, "coverage_hc3_mhk": 1.0, "coverage_bonferroni": 1.0,
                "coverage_scheffe": 1.0, "joint_mhk": 1.0, "joint_hc3": 1.0,
                "joint_hc3_mhk": 1.0, "joint_bonferroni": 1.0, "joint_scheffe": 1.0,
                "mean_hc3_width_factor": 1.0, "mean_hc3_mhk_width_factor": 1.0,
                "bonferroni_width_factor": 1.0, "scheffe_width_factor": 1.0,
            })
    d = pd.DataFrame(rows)
    summary = r07l._summary_rows(d, False)
    assert len(summary) == 4
    assert "coverage_hc3" not in summary[0]
    summary_hc3 = r07l._summary_rows(d, True)
    assert "coverage_hc3" in summary_hc3[0]
    assert "joint_scheffe" in summary_hc3[0]

    monkeypatch.setattr(r07l, "TRUTHS", np.array([[0.4, -1.2, 1.4, 1.0]]))
    monkeypatch.setattr(r07l, "M_LIST", (5,))
    monkeypatch.setattr(r07l, "trial", lambda task: [{
        "scenario": 1, "m": 5, "replicate": 0, "method": "OLS", "valid": True, "reason": "",
        "dropped_groups": 0, "n_groups": 21, "coverage_f": 1.0, "coverage_mhk": 1.0,
        "joint_f": 1.0, "boundary": 0.0, "rel_rmse": 0.1,
        "coverage_hc3": 1.0, "coverage_hc3_mhk": 1.0, "coverage_bonferroni": 1.0,
        "coverage_scheffe": 1.0, "joint_mhk": 1.0, "joint_hc3": 1.0,
        "joint_hc3_mhk": 1.0, "joint_bonferroni": 1.0, "joint_scheffe": 1.0,
        "mean_hc3_width_factor": 1.0, "mean_hc3_mhk_width_factor": 1.0,
        "bonferroni_width_factor": 1.0, "scheffe_width_factor": 1.0,
    }])
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "r07_tobit_lod.py", "--replicates", "1", "--workers", "1", "--methods", "OLS",
        "--include-hc3", "--out", str(out),
    ])
    r07l.main()
    assert (out / "r07_tobit_lod_trials.csv.gz").exists()
    assert (out / "r07_tobit_lod_summary.csv").exists()
    payload = json.loads((out / "r07_tobit_lod.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r07_tobit_lod"
    assert payload["methods"] == ["OLS"]
    assert "HC3" in payload["note"]


# ---------------------------------------------------------------------------
# r07_wild_bootstrap
# ---------------------------------------------------------------------------
def test_r24_r07_wild_bootstrap_trial_and_main(monkeypatch, tmp_path):
    groups = _groups()
    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(r07w, "simulate", lambda scenario, m, regime, rep: ([], truth, z_true, {}))
    monkeypatch.setattr(r07w, "stage_one", lambda rows: groups)
    monkeypatch.setattr(r07w, "_adaptive_eb_full", lambda g, robust=True: (
        np.ones(len(g)), 0.0, 5.0, 0.1, {"robust_used": True},
    ))
    monkeypatch.setattr(r07w, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r07w, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(r07w, "_boot_f", lambda c, y, w, z, sse, rng: np.array([1.0, 1.0, 1.0, 1.0]))
    result = r07w.trial((0, 12, "tau", 0, 5))
    assert result["valid"] is True
    assert result["n_boot"] == 5
    assert result["std_marginal"] == 1.0
    assert result["cal_marginal"] == 0.25

    monkeypatch.setattr(r07w, "fit_two_stage", lambda c, y, w: None)
    assert r07w.trial((0, 12, "tau", 0, 5))["valid"] is False

    monkeypatch.setattr(r07w, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(r07w, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, False, True, True])
    ))
    assert r07w.trial((0, 12, "tau", 0, 5))["valid"] is False

    monkeypatch.setattr(r07w, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(r07w, "_boot_f", lambda c, y, w, z, sse, rng: None)
    assert r07w.trial((0, 12, "tau", 0, 2))["valid"] is False

    monkeypatch.setattr(r07w, "_boot_f", lambda c, y, w, z, sse, rng: np.array([1.0, 1.0, 1.0, 1.0]))
    monkeypatch.setattr(r07w, "TRUTHS", np.array([[0.4, -1.2, 1.4, 1.0]]))
    monkeypatch.setattr(r07w, "M_LIST", (12,))
    monkeypatch.setattr(r07w, "REGIMES", ("tau",))
    monkeypatch.setattr(r07w, "trial", lambda task: {
        "scenario": 1, "m": 12, "regime": "tau", "replicate": 0, "valid": True,
        "n_boot": 5, "B": 5, "t_std_s": 0.1, "t_boot_s": 0.2,
        "std_marginal": 1.0, "std_joint": 1.0, "cal_marginal": 1.0, "cal_joint": 1.0,
        "cal_max_joint": 1.0, "q_ratio_max": 1.0, "q_ratio_mean": 1.0,
        "F_max": 1.0, "fcrit": 1.0,
    })
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "r07_wild_bootstrap.py", "--replicates", "1", "--B", "5", "--workers", "1", "--out", str(out),
    ])
    r07w.main()
    assert (out / "r07_wild_bootstrap_trials.csv").exists()
    assert (out / "r07_wild_bootstrap_summary.csv").exists()
    payload = json.loads((out / "r07_wild_bootstrap.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r07_wild_bootstrap"
    assert payload["B"] == 5
    assert payload["summary"][0]["n_valid"] == 1
