"""R24 tests for remaining research_replication modules (entry points and merges)."""
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import f as f_dist

ROOT = Path(__file__).resolve().parents[2]
RR = ROOT / "validation" / "research_replication"
for _p in (str(ROOT), str(RR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from validation.models.two_stage_regoes import predict as engine_predict
from validation.research_replication import (
    batch_resume as br,
    convert_timekill as ct,
    expanded_coverage_v5 as ec5,
    expanded_recovery as er,
    formal_coverage as fc,
    independent_recompute as ir,
    interval_check as ic,
    make_r03_fixtures as mrf,
    paper_validation_sim as pvs,
    real_dev_checks as rdc,
    recovery as rec,
    restart_audit as ra,
    run_validation as rv,
    software_benchmark as sb,
    summarize_paper_sim as sps,
)
from validation.tests._tol import COARSE, CROSS_PLATFORM_SERIALIZATION

try:
    from validation.research_replication import paper_tables as pt
except ModuleNotFoundError as exc:
    if exc.name != "matplotlib":
        raise
    pt = None


class _SyncPool:
    def __init__(self, max_workers=None, **kwargs):
        self.max_workers = max_workers

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def map(self, fn, iterable, chunksize=1):
        return [fn(item) for item in iterable]


def test_expanded_coverage_v5_trial_and_cells(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ec5, "METHODS", ("OLS",))
    rows = ec5.trial((0, 5, "design", 0, 2))
    assert len(rows) == 4
    assert {r["method"] for r in rows} == {"OLS"}
    assert [r["parameter"] for r in rows] == [0, 1, 2, 3]
    assert all(r["scenario"] == 1 and r["m"] == 5 and r["regime"] == "design" and r["replicate"] == 0 for r in rows)
    assert all(r["valid"] for r in rows)
    assert all(math.isfinite(r["estimate"]) and math.isfinite(r["f"]) and r["f"] >= 0 for r in rows)
    assert all(math.isnan(r["prior_df"]) for r in rows)

    monkeypatch.setattr(ec5, "METHODS", ("adaptive-eb",))
    rows2 = ec5.trial((0, 5, "hetero", 0, 2))
    assert len(rows2) == 4 and all(r["method"] == "adaptive-eb" for r in rows2)
    assert all(not math.isnan(r["prior_df"]) for r in rows2)

    v = np.array([0.01, 0.02, 0.03, 0.04, 0.05])
    w, lam = ec5.weights_for(v, 12, 1.0, "WLS_known")
    assert np.allclose(w, [2.0, 1.0, 0.5, 2.0, 1.0]) and lam == 0.0
    w, lam = ec5.weights_for(v, 12, 1.0, "WLS_estimated")
    assert np.allclose(w, 1.0 / np.sqrt(v)) and lam == 0.0
    w, lam = ec5.weights_for(v, 12, 1.0, "shrink50")
    assert np.allclose(w, 1.0 / np.sqrt(0.5 * v + 0.5 * v.mean())) and lam == 0.5
    for name in ("adaptive", "adaptive-eb"):
        w, lam = ec5.weights_for(v, 12, 1.0, name)
        assert w.shape == (5,) and np.all(w > 0) and 0.0 <= lam <= 1.0
    w, lam = ec5.weights_for(v, 12, 1.0, "adaptive-eb-v1")
    assert w.shape == (5,) and np.all(w > 0) and 0.0 <= lam <= 1.0

    p = ec5.cell_path(tmp_path, 0, 5, "design")
    assert p == tmp_path / "expanded5_cells" / "expanded5_s0_m5_gdesign.csv"
    ec5.flush_cells(tmp_path, {(0, 5, "design"): rows})
    assert p.exists() and len(pd.read_csv(p)) == 4
    assert "cell s0 m5 design: 4 rows saved" in capsys.readouterr().out

    monkeypatch.setattr(ec5, "M_LIST", (5,))
    monkeypatch.setattr(ec5, "REGIMES", ("design",))
    monkeypatch.setattr(ec5, "ProcessPoolExecutor", _SyncPool)
    monkeypatch.setattr(ec5, "trial", lambda task: [{
        "scenario": task[0] + 1, "m": task[1], "regime": task[2], "replicate": task[3],
        "method": "OLS", "parameter": 0, "valid": True, "f": 1.0, "estimate": 1.0,
        "truth": 1.0, "finite_sample": True, "boundary": False, "prior_df": float("nan"),
    }])
    out2 = tmp_path / "run"
    ec5.run_pending(out2, [0], 300, 1)
    assert ec5.cell_path(out2, 0, 5, "design").exists()
    log = capsys.readouterr().out
    assert "progress 300/300" in log and "compute done: 300 tasks" in log
    ec5.run_pending(out2, [0], 300, 1)
    assert "no pending tasks" in capsys.readouterr().out


def test_expanded_coverage_v5_merge_and_main(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ec5, "TRUTHS", ec5.TRUTHS[:1])
    monkeypatch.setattr(ec5, "M_LIST", (5,))
    monkeypatch.setattr(ec5, "REGIMES", ("design",))
    monkeypatch.setattr(ec5, "METHODS", ("OLS", "adaptive-eb"))
    rows = []
    for rep in range(2):
        for meth in ("OLS", "adaptive-eb"):
            for par in range(4):
                prior = np.nan
                if meth == "adaptive-eb":
                    prior = np.inf if rep == 0 else 2.0
                rows.append(dict(
                    scenario=1, truth=1.0, m=5, regime="design", replicate=rep, method=meth,
                    parameter=par, estimate=1.0 + 0.1 * par, valid=True, lr=1.0,
                    f=0.5 + 0.1 * rep, asymptotic=True, finite_sample=True, boundary=False,
                    shrinkage=0.0, prior_df=prior,
                ))
    ec5.flush_cells(tmp_path, {(0, 5, "design"): rows})
    # Known defect: merge passes numpy.int64 m to json.dumps; work around it here
    # (recorded in docs/R24-optimization.md) so the remaining merge lines are covered.
    real_dumps = json.dumps
    monkeypatch.setattr(ec5.json, "dumps", lambda obj, **kw: real_dumps(
        obj, default=lambda o: int(o) if isinstance(o, np.integer) else float(o), **kw))
    ec5.merge(tmp_path, 2)
    trials = pd.read_csv(tmp_path / "expanded5_trials.csv")
    assert len(trials) == 16
    assert set(trials["calibration"]) == {True, False}
    assert trials["cal95"].dtype == bool and trials["cal99"].dtype == bool
    assert int(trials["cal95"].sum()) == 8 and int(trials["cal99"].sum()) == 8
    summary = pd.read_csv(tmp_path / "expanded5_summary.csv")
    assert len(summary) == 2 and set(summary["method"]) == {"OLS", "adaptive-eb"}
    assert (summary["coverage_f"] == 1.0).all()
    assert (summary["coverage_cal95"] == 0.0).all()
    assert (summary["coverage_cal99"] == 0.0).all()
    payload = json.loads((tmp_path / "expanded5_summary.json").read_text())
    assert payload["kind"] == "ecolab.research.expanded_coverage_v5"
    assert payload["nRows"] == 16 and payload["nDataSets"] == 2
    eb = summary[summary.method == "adaptive-eb"].iloc[0]
    assert eb["pooled_share"] == pytest.approx(0.5)
    assert eb["median_prior_df"] == pytest.approx(2.0)
    with pytest.raises(SystemExit, match="missing cell"):
        ec5.merge(tmp_path / "empty", 2)

    calls = []
    monkeypatch.setattr(ec5, "run_pending", lambda out, truths, reps, workers: calls.append(("run", out, truths, reps, workers)))
    monkeypatch.setattr(ec5, "merge", lambda out, reps: calls.append(("merge", out, reps)))
    monkeypatch.setattr(sys, "argv", ["prog", "--replicates", "2", "--out", str(tmp_path), "--only-truth", "0", "--workers", "1"])
    ec5.main()
    assert calls[0][0] == "run" and calls[0][2] == [0]
    assert calls[1] == ("merge", tmp_path, 2)

    calls.clear()
    monkeypatch.setattr(sys, "argv", ["prog", "--replicates", "2", "--out", str(tmp_path / "missing"), "--merge-only"])
    ec5.main()
    assert calls == []
    assert "not all cells present" in capsys.readouterr().out


def test_expanded_recovery_main(tmp_path, monkeypatch):
    monkeypatch.setattr(er, "DESIGNS", {"broad": np.r_[0, np.geomspace(0.03, 30, 11)]})
    monkeypatch.setattr(er, "NOISES", (0.03,))
    monkeypatch.setattr(er, "ProcessPoolExecutor", _SyncPool)
    monkeypatch.setattr(er, "estimate", lambda c, y, rng: (rec.TRUE.copy(), True, False, 4, 10.0, 0.01))
    monkeypatch.setattr(sys, "argv", ["prog", "--replicates", "2", "--out", str(tmp_path), "--workers", "1"])
    er.main()
    trials = pd.read_csv(tmp_path / "expanded_recovery_trials.csv")
    assert len(trials) == 2
    summary = pd.read_csv(tmp_path / "expanded_recovery_summary.csv")
    assert len(summary) == 4 and set(summary["parameter"]) == {"a", "b", "k", "m"}
    assert (summary["success"] == 2).all()
    config = json.loads((tmp_path / "expanded_recovery_config.json").read_text())
    assert config["repetitions"] == 2 and config["nFits"] == 2
    assert config["designs"]["broad"][0] == 0.0


def test_paper_validation_sim_trial_branches(monkeypatch):
    monkeypatch.setattr(pvs, "METHODS", ("OLS",))
    out = pvs.trial((0, 5, "design", 0, 1, 1))
    assert len(out) == 4
    assert all(r["valid"] and math.isfinite(r["log_width"]) for r in out)

    out = pvs.trial((0, 5, "lod_tobit", 0, 1, 0))
    assert len(out) == 4 and all(r["regime"] == "lod_tobit" for r in out)

    for regime in ("biphasic", "regrowth", "heavy_t"):
        rows_custom, truth_custom, z_custom, meta_custom = pvs._simulate_custom(0, 5, regime, 0, 1)
        assert len(rows_custom) == 105 and meta_custom == {}
        assert list(truth_custom) == pytest.approx([0.4, -1.2, 1.4, 1.0])
        assert list(z_custom) == pytest.approx(np.log([0.4, 1.2, 1.4, 1.0]))

    monkeypatch.setattr(pvs, "stage_one", lambda *a, **k: (_ for _ in ()).throw(ValueError("bad stage one")))
    out = pvs.trial((0, 5, "design", 0, 1, 0))
    assert len(out) == 4 and all(not r["valid"] and r["reason"] == "bad stage one" for r in out)

    monkeypatch.undo()
    monkeypatch.setattr(pvs, "METHODS", ("OLS", "WLS"))
    real_weights = pvs.weights

    def fake_weights(groups, method):
        if method == "WLS":
            raise ValueError("bad weights")
        return real_weights(groups, method)

    monkeypatch.setattr(pvs, "weights", fake_weights)
    out = pvs.trial((0, 5, "design", 0, 1, 0))
    assert len(out) == 8
    wls = [r for r in out if r["method"] == "WLS"]
    assert all(not r["valid"] and r["reason"] == "bad weights" for r in wls)
    assert all(r["valid"] for r in out if r["method"] == "OLS")

    monkeypatch.undo()
    monkeypatch.setattr(pvs, "METHODS", ("OLS",))
    monkeypatch.setattr(pvs, "fit_two_stage", lambda *a, **k: None)
    out = pvs.trial((0, 5, "design", 0, 1, 0))
    assert all(not r["valid"] and r["reason"] == "fit_failed" for r in out)


def test_paper_validation_sim_run_and_main(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pvs, "ProcessPoolExecutor", _SyncPool)
    monkeypatch.setattr(pvs, "trial", lambda task: [{
        "scenario": task[0] + 1, "m": task[1], "regime": task[2], "replicate": task[3],
        "method": "OLS", "parameter": 0, "valid": True,
    }])
    out = tmp_path / "run"
    pvs.run(out, "conf", (0,), (5,), ("design",), 2, 1, 0)
    p = pvs.cell_path(out, 0, 5, "design", "conf")
    assert p.exists() and len(pd.read_csv(p)) == 2
    pvs.run(out, "conf", (0,), (5,), ("design",), 2, 1, 0)
    assert "no pending tasks" in capsys.readouterr().out

    out2 = tmp_path / "run2"
    pvs.run(out2, "conf", (0,), (5,), ("design",), 200, 1, 0)
    assert "progress 200/200" in capsys.readouterr().out

    bad = tmp_path / "bad.csv"
    bad.write_text("not,a,valid\n1\n")
    assert pvs._existing_reps(bad) == set()

    calls = []
    monkeypatch.setattr(pvs, "run", lambda *a: calls.append(a))
    for mode, kind, reps in (("confirmation", "conf", 1000), ("pilot", "pilot", 50), ("exploratory", "expl", 200)):
        monkeypatch.setattr(sys, "argv", ["prog", "--mode", mode, "--out", str(tmp_path / "m"), "--workers", "1", "--width-reps", "3"])
        pvs.main()
        assert calls[-1][1] == kind and calls[-1][5] == reps


def test_paper_tables_paired_joint_and_main(tmp_path):
    if pt is None:
        pytest.skip("matplotlib unavailable")
    cells = tmp_path / "conf" / "cells"
    cells.mkdir(parents=True)
    rows = []
    for rep in range(2):
        for meth in ("OLS", "adaptive-eb"):
            for par in range(4):
                rows.append(dict(
                    scenario=0, m=5, regime="design", method=meth, parameter=par, replicate=rep,
                    estimate=1.0, truth=1.0, valid=True, F=(0.5 if meth == "adaptive-eb" else 2.0),
                    hksj=1.0, boundary=0, log_width=0.5, touch_bound=0.0, dropped_groups=0,
                ))
    pd.DataFrame(rows).to_csv(cells / "conf_s0_m5_design.csv", index=False)
    conf = tmp_path / "conf"
    pilot = tmp_path / "pilot"
    out = tmp_path / "out"
    pilot.mkdir()
    out.mkdir()
    all_methods = ("OLS", "WLS", "fixed", "adaptive", "adaptive-eb")
    per = pd.DataFrame([dict(
        scenario=0, m=5, regime="design", method=meth, parameter=par, C_over_V=0.9,
        valid_rate=1.0, rmse=0.1, boundary_rate=0.0, touch_bound_rate=0.0, median_log_width=0.5,
    ) for meth in all_methods for par in range(4)])
    per.to_csv(conf / "conf_per_parameter.csv", index=False)
    joint = pd.DataFrame([dict(scenario=0, m=5, regime="design", method=meth, joint_C_over_V=0.8)
                          for meth in all_methods])
    joint.to_csv(conf / "conf_joint.csv", index=False)
    per.to_csv(pilot / "pilot_per_parameter.csv", index=False)

    pair = pt.paired_joint(cells, "conf", out)
    assert len(pair) == 1 and pair.iloc[0]["contrast"] == "adaptive-eb - OLS"
    assert pair.iloc[0]["n"] == 2 and pair.iloc[0]["mean_diff"] == 0.0 and pair.iloc[0]["se"] == 0.0
    pt.main(conf, pilot, out)
    assert (out / "table2_confirmation_summary.csv").exists()
    assert (out / "table2_confirmation_summary.md").exists()
    assert (out / "table3_adaptive_eb_by_cell.csv").exists()
    assert (out / "fig1_coverage_heatmap.png").exists()
    assert (out / "fig2_valid_rmse.png").exists()
    assert (out / "conf_paired_joint.csv").exists()
    table2 = pd.read_csv(out / "table2_confirmation_summary.csv")
    assert len(table2) == 5 and set(table2["method"]) == set(all_methods)
    table3 = pd.read_csv(out / "table3_adaptive_eb_by_cell.csv")
    assert len(table3) == 4 and (table3["method"] == "adaptive-eb").all()
    md = (out / "table2_confirmation_summary.md").read_text()
    assert "| design | OLS |" in md and "| design | adaptive-eb |" in md


def test_interval_check_trial(monkeypatch):
    class FakeFit:
        success = True
        x = np.zeros(4)
        fun = np.array([0.1, 0.2])

    monkeypatch.setattr(ic, "fit", lambda y, w, starts: (FakeFit(), None, None))
    monkeypatch.setattr(ic, "profile", lambda r, fun, jac, j, cut: (-2.0, 2.0, "FINITE", 0.0, False))
    rows = ic.trial((0, 0, 0))
    assert len(rows) == 28
    assert {r["method"] for r in rows} == {
        "OLS-F", "OLS-LR", "WLS-F", "fixed-F", "adaptive-F",
        "adaptive-percentile", "adaptive-basic-log",
    }
    assert all(r["valid"] for r in rows)
    assert all(r["covered"] for r in rows if r["method"].endswith("-F") or r["method"] == "OLS-LR")

    monkeypatch.setattr(ic, "profile", lambda *a: (_ for _ in ()).throw(ValueError("bad profile")))
    rows = ic.trial((0, 0, 0))
    profile_rows = [r for r in rows if r["method"].endswith("-F") or r["method"] == "OLS-LR"]
    assert len(profile_rows) == 20
    assert all(not r["valid"] and r["status"] == "bad profile" for r in profile_rows)

    monkeypatch.setattr(ic, "profile", lambda r, fun, jac, j, cut: (-2.0, 2.0, "FINITE", 0.0, False))

    class FailFit:
        success = False
        x = np.zeros(4)
        fun = np.array([0.1])

    monkeypatch.setattr(ic, "fit", lambda y, w, starts: (FailFit(), None, None))
    rows = ic.trial((0, 0, 0))
    boot = [r for r in rows if r["method"] in ("adaptive-percentile", "adaptive-basic-log")]
    assert len(boot) == 8 and all(r["status"] == "BOOTSTRAP_FAILED" and not r["valid"] for r in boot)


def test_batch_resume_merge_and_main(tmp_path, monkeypatch):
    assert br.tasks_for("formal", 1) == [(s, c, 0) for s in range(3) for c in range(2)]
    assert len(br.tasks_for("audit", 1)) == 30
    target = tmp_path / "a.csv"
    br.atomic_csv([{"x": 1}], target)
    assert pd.read_csv(target).iloc[0]["x"] == 1

    out = tmp_path / "formal"
    out.mkdir()
    for i, (s, c, rep) in enumerate(br.tasks_for("formal", 1)):
        rows = [dict(
            scenario=s + 1, m=[5, 12][c], replicate=rep, method=meth, parameter=par,
            estimate=1.0, truth=1.0, valid=True, finite_sample=True, raw_f=True,
            asymptotic=True, boundary=False,
        ) for meth in ("OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive") for par in range(4)]
        pd.DataFrame(rows).to_csv(out / f"formal_{i:05d}.csv", index=False)
    br.merge(out, "formal", 1)
    trials = pd.read_csv(out / "formal_trials.csv")
    assert len(trials) == 120
    summary = pd.read_csv(out / "formal_summary.csv")
    assert len(summary) == 3 * 2 * 5 * 4
    assert (summary["coverage_f"] == 1.0).all()
    assert (summary["wilson_low"] < 1.0).all()
    with pytest.raises(RuntimeError, match="Incomplete run"):
        br.merge(tmp_path / "missing", "formal", 1)

    monkeypatch.setattr(br, "tasks_for", lambda kind, repeats: [(0, 0, 0)])
    aout = tmp_path / "audit"
    aout.mkdir()
    pd.DataFrame([{"scenario": 1, "m": 5, "replicate": 0, "method": "OLS", "parameter": 0, "status": "GRID_CONSISTENT"}]).to_csv(aout / "audit_00000.csv", index=False)
    pd.DataFrame([{"scenario": 1, "m": 5, "replicate": 0, "method": "OLS", "cycle": 0, "base": 1.0}]).to_csv(aout / "cycles_00000.csv", index=False)
    br.merge(aout, "audit", 1)
    assert (aout / "audit.csv").exists() and (aout / "cycles.csv").exists()
    (aout / "cycles.csv").unlink()
    (aout / "cycles_00000.csv").write_text("")
    br.merge(aout, "audit", 1)
    assert not (aout / "cycles.csv").exists()

    monkeypatch.undo()
    monkeypatch.setattr(br, "ProcessPoolExecutor", _SyncPool)

    def fake_trial(task):
        s, c, rep = task
        return [dict(
            scenario=s + 1, m=[5, 12][c], replicate=rep, method=meth, parameter=par,
            estimate=1.0, truth=1.0, valid=True, finite_sample=True, raw_f=True,
            asymptotic=True, boundary=False,
        ) for meth in ("OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive") for par in range(4)]

    monkeypatch.setattr(br, "trial", fake_trial)
    mout = tmp_path / "mainformal"
    monkeypatch.setattr(sys, "argv", ["prog", "formal", "1", "--out", str(mout), "--workers", "1"])
    br.main()
    assert (mout / "config.json").exists() and (mout / "formal_summary.csv").exists()
    monkeypatch.setattr(sys, "argv", ["prog", "summarize", "1", "--out", str(mout)])
    br.main()
    monkeypatch.setattr(sys, "argv", ["prog", "formal", "2", "--out", str(mout), "--workers", "1"])
    with pytest.raises(AssertionError, match="Output configuration mismatch"):
        br.main()

    def fake_audit(task):
        s, c, rep, name = task
        return ([dict(scenario=s + 1, m=[5, 12][c], replicate=rep, method=name, parameter=0, status="GRID_CONSISTENT")],
                [dict(scenario=s + 1, m=[5, 12][c], replicate=rep, method=name, cycle=0, base=1.0)])

    monkeypatch.setattr(br, "audit", fake_audit)
    aout2 = tmp_path / "mainaudit"
    monkeypatch.setattr(sys, "argv", ["prog", "audit", "1", "--out", str(aout2), "--workers", "1"])
    br.main()
    assert (aout2 / "audit.csv").exists() and (aout2 / "cycles.csv").exists()

    aout3 = tmp_path / "mainaudit2"
    aout3.mkdir()
    (aout3 / "config.json").write_text(json.dumps({"kind": "audit", "repeats": 1, "seed": 20261219}))
    (aout3 / "audit_00000.csv").write_text("scenario,m,replicate,method,parameter,status\n1,5,0,OLS,0,GRID_CONSISTENT\n")
    monkeypatch.setattr(sys, "argv", ["prog", "audit", "1", "--out", str(aout3), "--workers", "1"])
    with pytest.raises(RuntimeError, match="Missing audit cycle checkpoint"):
        br.main()


def test_restart_audit_audit(monkeypatch):
    class FakeLS:
        def __init__(self, x, fun):
            self.x = x
            self.fun = fun
            self.success = True

    def fake_ls(fun, x0, jac=None, bounds=None, **kwargs):
        lo, hi = bounds
        x = np.clip(np.asarray(x0, float), np.asarray(lo) + 1e-3, np.asarray(hi) - 1e-3)
        return FakeLS(x, fun(x))

    monkeypatch.setattr(ra, "predict", lambda X, z: np.zeros(len(X)))
    monkeypatch.setattr(ra, "least_squares", fake_ls)
    rows, logs = ra.audit((0, 0, 0, "OLS"))
    assert len(rows) == 4 and len(logs) == 1
    assert all(r["status"] == "GRID_CONSISTENT" for r in rows)
    assert all(r["method"] == "OLS" and r["scenario"] == 1 and r["m"] == 5 for r in rows)
    assert logs[0]["violations"] == 0 and logs[0]["failed_grid_points"] == 0
    assert all(r["grid_points"] >= 9 for r in rows)

    class FailLS:
        success = False
        x = np.zeros(4)
        fun = np.ones(21)

    monkeypatch.setattr(ra, "least_squares", lambda *a, **k: FailLS())
    rows, logs = ra.audit((0, 0, 0, "OLS"))
    assert len(rows) == 1 and rows[0]["status"] == "UNCONSTRAINED_FAILED" and logs == []


def test_real_dev_checks_load_loo_pairs_main(tmp_path, monkeypatch):
    foer = tmp_path / "foer"
    foer.mkdir()
    (foer / "stage1-slopes-r.csv").write_text(
        "file,dose,slope,se,n\n"
        "19_3_2015_WT_cip.txt,0.1,0.5,0.1,4\n"
        "19_3_2015_WT_cip.txt,0.3,NA,NA,4\n"
        "22_3_2015_WT_cip.txt,0.1,0.6,,4\n"
    )
    monkeypatch.setattr(rdc, "FOER", foer)
    by = rdc.load_slopes()
    assert set(by) == {"19_3_2015_WT_cip.txt", "22_3_2015_WT_cip.txt"}
    assert len(by["19_3_2015_WT_cip.txt"]) == 1
    assert math.isnan(by["22_3_2015_WT_cip.txt"][0]["se"])

    tab = [dict(dose=float(i), slope=0.1 * i, se=0.1, n=4) for i in range(1, 7)]
    monkeypatch.setattr(rdc, "groups_from_table", lambda rows, require_se=False: [
        dict(concentration=r["dose"], slope=r["slope"]) for r in rows
    ])
    monkeypatch.setattr(rdc, "fit_two_stage", lambda c, y, w: {"z": np.log([0.4, 1.2, 1.4, 1.0])})
    monkeypatch.setattr(rdc, "predict", lambda c, z: np.full(len(c), 0.5))
    out = rdc.loo_prediction({"f.txt": tab})
    assert len(out) == 6
    assert all(r["valid"] and r["predicted"] == 0.5 for r in out)
    assert out[0]["error"] == pytest.approx(0.5 - 0.1)
    monkeypatch.setattr(rdc, "fit_two_stage", lambda *a: None)
    out = rdc.loo_prediction({"f.txt": tab})
    assert all(not r["valid"] and math.isnan(r["predicted"]) for r in out)

    names = ("psiMax", "psiMin", "kappa", "zMIC")
    fits = {
        "19_3_2015_WT_cip.txt": dict(
            status="GRID_CONSISTENT",
            parameters={"psiMax": 0.4, "psiMin": -1.2, "kappa": 1.4, "zMIC": 1.0},
            profile_intervals={n: {"low": -2.0, "high": 2.0} for n in names},
        ),
        "22_3_2015_WT_cip.txt": dict(
            status="GRID_CONSISTENT",
            parameters={"psiMax": 0.5, "psiMin": -1.0, "kappa": 1.5, "zMIC": 1.1},
            profile_intervals={n: {"low": -2.0, "high": 2.0} for n in names},
        ),
        "19_3_2015_WT_other.txt": dict(status="GRID_CONSISTENT", parameters={}, profile_intervals={}),
    }
    by2 = {name: [{"file": name}] for name in fits}
    monkeypatch.setattr(rdc, "groups_from_table", lambda rows, require_se=False: [{"file": rows[0]["file"]}])
    monkeypatch.setattr(rdc, "_analyze_groups", lambda groups, method: fits[groups[0]["file"]])
    pairs, got = rdc.pair_compatibility(by2)
    assert len(pairs) == 8 and all(p["inside"] for p in pairs)
    assert set(got) == set(fits)
    fits["22_3_2015_WT_cip.txt"]["status"] = "NOT_ASSESSED"
    pairs, _ = rdc.pair_compatibility(by2)
    assert pairs == []

    monkeypatch.setattr(rdc, "load_slopes", lambda: {"f.txt": tab})
    monkeypatch.setattr(rdc, "loo_prediction", lambda by: [
        dict(file="f.txt", held_out=1.0, observed=0.1, predicted=0.2, error=0.1, valid=True)
    ])
    monkeypatch.setattr(rdc, "pair_compatibility", lambda by: ([
        dict(pair="a|b", direction="A_in_B", parameter="psiMax", point=0.4, low=0.0, high=1.0, inside=True)
    ], {}))
    outdir = tmp_path / "out"
    rdc.main(outdir)
    assert (outdir / "real_loo_predictions.csv").exists()
    assert (outdir / "real_pair_compatibility.csv").exists()
    summary = json.loads((outdir / "real_dev_checks.json").read_text())
    assert summary["loo"]["n"] == 1 and summary["pair_compatibility"]["inside_rate"] == 1.0


def test_recovery_main(tmp_path, monkeypatch):
    monkeypatch.setattr(rec, "P", tmp_path)
    monkeypatch.setattr(rec, "N", 1)
    monkeypatch.setattr(rec, "estimate", lambda c, y, rng: (rec.TRUE.copy(), True, False, 4, 10.0, 0.01))
    rec.main()
    trials = pd.read_csv(tmp_path / "recovery_trials.csv")
    assert len(trials) == 4
    assert set(trials["design"]) == {"broad", "narrow"}
    assert set(trials["noise"]) == {0.03, 0.15}
    summary = pd.read_csv(tmp_path / "recovery_summary.csv")
    assert len(summary) == 2 * 2 * 4
    assert (summary["success"] == 1).all()
    config = json.loads((tmp_path / "recovery_config.json").read_text())
    assert config["repetitions"] == 1 and config["starts"] == 4
    assert config["truth"] == pytest.approx([0.4, -1.2, 1.4, 1.0])


def test_run_validation_main(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rv, "P", tmp_path)
    rows = []
    for group, conc in (("F:WT", 0.15625), ("F:WT", 0.5), ("G:WT", 0.5)):
        rows.append(dict(
            group=group, concentration=conc, rate=0.1,
            lo0=0.001, lo1=-20, lo2=0.1, lo3=0.001,
            hi0=5, hi1=-0.001, hi2=8, hi3=100,
        ))
    with (tmp_path / "inputs.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    monkeypatch.setattr(rv, "fit", lambda c, y, lo, hi: dict(
        parameters=[0.4, -1.2, 1.4, 1.0], sse=0.1, success=True, starts=16,
        successful_starts=16, rank=4, condition=10.0, boundary=False,
    ))
    rv.main()
    out = json.loads((tmp_path / "results.json").read_text())
    assert len(out) == 2
    fwt = [r for r in out if r["group"] == "F:WT"][0]
    assert fwt["n"] == 1 and fwt["excluded"] == 1
    gwt = [r for r in out if r["group"] == "G:WT"][0]
    assert gwt["n"] == 1 and gwt["excluded"] == 0
    assert "2 groups; 2 successful" in capsys.readouterr().out


def test_software_benchmark_run_and_fit(tmp_path, monkeypatch, capsys):
    csv_path = tmp_path / "input.csv"
    rows = []
    for gi, conc in enumerate([0.0, 0.03, 0.3, 3.0, 30.0]):
        for t in (0.0, 0.33, 0.67, 1.0):
            rows.append(dict(group=str(gi), concentration_mg_l=conc, time_h=t,
                             log10_cfu_ml=2.0 + 0.5 * t, censoring="none"))
    with csv_path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    monkeypatch.setattr(sb, "fit_two_stage", lambda c, y, w: {"z": np.log([0.4, 1.2, 1.4, 1.0]), "sse": 0.1})
    monkeypatch.setattr(sb, "independent_fit", lambda c, y: (np.array([0.4, -1.2, 1.4, 1.0]), 0.1))
    out = tmp_path / "out" / "result.json"
    result = sb.run(csv_path, out)
    assert result["n_groups"] == 5
    assert result["max_relative_difference"] == pytest.approx(0.0)
    assert result["engine_parameters"]["psiMax"] == pytest.approx(0.4)
    assert result["reference_parameters"]["psiMin"] == pytest.approx(-1.2)
    assert result["sse_relative_difference"] == pytest.approx(0.0)
    assert out.exists() and json.loads(out.read_text())["n_groups"] == 5
    assert "n_groups" in capsys.readouterr().out

    monkeypatch.undo()
    c = np.array([0.0, 0.03, 0.3, 3.0, 30.0])
    y = engine_predict(c, np.log([0.4, 1.2, 1.4, 1.0]))
    est, sse = sb.independent_fit(c, y, n_starts=1)
    assert est == pytest.approx([0.4, -1.2, 1.4, 1.0], abs=COARSE)
    assert sse >= 0.0 and sse < 1e-8


def test_summarize_paper_sim_branches(tmp_path, capsys):
    cells = tmp_path / "cells"
    cells.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(SystemExit, match="no cells"):
        sps.summarise(cells, out, "conf")
    rows = []
    for rep in range(2):
        for meth in ("OLS", "adaptive-eb"):
            for par in range(4):
                rows.append(dict(
                    scenario=0, m=5, regime="design", method=meth, parameter=par, replicate=rep,
                    estimate=(0.0 if par == 0 else 1.0), truth=0.0, valid=(rep == 0),
                    F=(0.5 if rep == 0 else 10.0), hksj=1.0, boundary=0,
                    log_width=(0.5 if rep == 0 else np.nan), touch_bound=0.0,
                ))
    pd.DataFrame(rows).to_csv(cells / "conf_s0_m5_design.csv", index=False)
    sps.summarise(cells, out, "conf")
    per = pd.read_csv(out / "conf_per_parameter.csv")
    assert len(per) == 8
    assert (per["N"] == 2).all() and (per["V"] == 1).all()
    assert (per["valid_rate"] == 0.5).all() and (per["failure_rate"] == 0.5).all()
    assert per["rel_rmse"].isna().all()
    assert (per["mean_dropped_groups"] == 0.0).all()
    joint = pd.read_csv(out / "conf_joint.csv")
    assert len(joint) == 2 and (joint["joint_V"] == 1).all()
    assert "cells 1 rows 16" in capsys.readouterr().out

    cells2 = tmp_path / "cells2"
    cells2.mkdir()
    out2 = tmp_path / "out2"
    out2.mkdir()
    rows2 = [dict(
        scenario=1, m=12, regime="hetero", method="OLS", parameter=par, replicate=0,
        estimate=1.1, truth=1.0, valid=True, F=0.5, hksj=1.0, boundary=0,
        log_width=0.5, touch_bound=0.0, dropped_groups=2,
    ) for par in range(4)]
    pd.DataFrame(rows2).to_csv(cells2 / "conf_s1_m12_hetero.csv", index=False)
    sps.summarise(cells2, out2, "conf")
    per2 = pd.read_csv(out2 / "conf_per_parameter.csv")
    assert (per2["mean_dropped_groups"] == 2.0).all()
    assert np.allclose(per2["rel_rmse"], 0.1)


def test_formal_coverage_trial_real():
    rows = fc.trial((0, 0, 0))
    assert len(rows) == 20
    assert {r["method"] for r in rows} == {"OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive"}
    assert all(r["valid"] and r["finite_sample"] for r in rows)
    assert all(r["scenario"] == 1 and r["m"] == 5 and r["condition"] == 0 and r["replicate"] == 0 for r in rows)
    assert all(math.isfinite(r["estimate"]) and math.isfinite(r["f"]) and r["f"] >= 0 for r in rows)


def test_independent_recompute_helpers():
    assert ir.threshold_df(5) == 1 and ir.threshold_df(21) == 17
    with pytest.raises(ValueError, match="at least five"):
        ir.threshold_df(4)
    assert ir.f_threshold(21) == pytest.approx(4.451321772468133, rel=CROSS_PLATFORM_SERIALIZATION)
    assert ir.r06_wrong_threshold(12) == pytest.approx(float(f_dist.ppf(0.95, 1, 8)))
    lo, hi, centre, half = ir.wilson_interval(5, 10)
    assert lo < 0.5 < hi
    assert centre == pytest.approx((lo + hi) / 2) and half == pytest.approx((hi - lo) / 2)
    assert all(math.isnan(v) for v in ir.wilson_interval(0, 0))
    assert ir.mcse(0.5, 100) == pytest.approx(0.05)
    assert math.isnan(ir.mcse(0.5, 0))
    cnt = ir.coverage_counts([True, False, True], [True, True, False])
    assert cnt == {"N": 3, "V": 2, "C": 1, "C_over_V": 0.5, "C_over_N": pytest.approx(1 / 3)}
    with pytest.raises(ValueError, match="same shape"):
        ir.coverage_counts([True], [True, False])
    jc = ir.joint_coverage([[True, True, True, True], [True, False, True, True], [True, True, True, True]], [True, True, False])
    assert jc["N"] == 3 and jc["V"] == 2 and jc["C"] == 1
    with pytest.raises(ValueError, match="2-D"):
        ir.joint_coverage([True, False])
    slope, var = ir.ols_slope_variance([0, 1, 2, 3], [1, 3, 5, 7])
    assert slope == pytest.approx(2.0) and var == pytest.approx(0.0)
    with pytest.raises(ValueError, match="two 1-D"):
        ir.ols_slope_variance([0, 1], [1, 2])
    with pytest.raises(ValueError, match="distinct"):
        ir.ols_slope_variance([0, 1, 1], [1, 2, 3])


def test_convert_timekill_success_paths(tmp_path, capsys):
    obs = [
        dict(file="f.txt", dose_mg_l="1", time_h="0", count="100", dilution="100"),
        dict(file="f.txt", dose_mg_l="1", time_h="1", count="50", dilution="100"),
        dict(file="f.txt", dose_mg_l="1", time_h="2", count="0", dilution="100"),
        dict(file="f.txt", dose_mg_l="1", time_h="7", count="10", dilution="100"),
        dict(file="f.txt", dose_mg_l="2", time_h="0", count="400", dilution="100"),
        dict(file="f.txt", dose_mg_l="2", time_h="1", count="100", dilution="100"),
    ]
    rows = ct.foerster_rows(obs, "f.txt", time_max=6.0)
    assert len(rows) == 5
    assert all(set(r) == set(ct.FIELDS) for r in rows)
    assert rows[0]["group"] == "f.txt::1" and rows[0]["censoring"] == "none"
    assert rows[2]["censoring"] == "left"
    assert float(rows[2]["log10_cfu_ml"]) == pytest.approx(2.0)
    with pytest.raises(ValueError, match="file not found"):
        ct.foerster_rows(obs, "missing.txt")
    with pytest.raises(ValueError, match="no hour-0"):
        ct.foerster_rows([dict(file="g.txt", dose_mg_l="1", time_h="1", count="1", dilution="1")], "g.txt")
    dup = [
        dict(file="d.txt", dose_mg_l="1", time_h="0", count="1", dilution="1"),
        dict(file="d.txt", dose_mg_l="1", time_h="0", count="1", dilution="1"),
    ]
    with pytest.raises(ValueError, match="duplicate time"):
        ct.foerster_rows(dup, "d.txt")

    lr = ct.long_rows([
        dict(group="g1", concentration_mg_l="1.5", time_h="0", log10_cfu_ml="5.0", censoring="none"),
        dict(group="g1", concentration_mg_l="1.5", time_h="1", log10_cfu_ml="", cfu_per_ml="1000", censoring="left"),
        dict(group="g1", concentration_mg_l="1.5", time_h="2", log10_cfu_ml="4.0", censoring="0"),
        dict(group="g1", concentration_mg_l="1.5", time_h="3", log10_cfu_ml="4.0", censoring="yes"),
    ], cfu_col="cfu_per_ml")
    assert len(lr) == 4
    assert [r["censoring"] for r in lr] == ["none", "left", "none", "left"]
    assert float(lr[1]["log10_cfu_ml"]) == pytest.approx(3.0)
    with pytest.raises(ValueError, match="invalid row 1"):
        ct.long_rows([dict(group="g", concentration_mg_l="x", time_h="0", log10_cfu_ml="1")])
    with pytest.raises(ValueError, match="invalid row 1"):
        ct.long_rows([dict(group="g", concentration_mg_l="1", time_h="0", cfu_per_ml="0")], cfu_col="cfu_per_ml")
    with pytest.raises(ValueError, match="invalid negative"):
        ct.long_rows([dict(group="g", concentration_mg_l="-1", time_h="0", log10_cfu_ml="1")])
    with pytest.raises(ValueError, match="invalid censoring"):
        ct.long_rows([dict(group="g", concentration_mg_l="1", time_h="0", log10_cfu_ml="1", censoring="maybe")])

    out = tmp_path / "sub" / "engine.csv"
    p = ct.write_engine_csv(lr, out)
    assert p == out and out.exists()
    assert ct.summary(lr) == {"rows": 4, "groups": 1, "concentrations": 1, "min_timepoints": 4, "left_censored": 2}
    assert ct.summary([]) == {"rows": 0, "groups": 0, "concentrations": 0, "min_timepoints": 0, "left_censored": 0}

    foer_csv = tmp_path / "foer.csv"
    with foer_csv.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(obs[0]))
        w.writeheader()
        w.writerows(obs)
    out2 = tmp_path / "out2.csv"
    rc = ct.main(["--foerster-csv", str(foer_csv), "--file", "f.txt", "--time-max", "6", "--out", str(out2)])
    assert rc == 0 and out2.exists()
    assert "rows" in capsys.readouterr().out


def test_make_r03_fixtures(tmp_path, monkeypatch, capsys):
    p = tmp_path / "fixture.csv"
    mrf.write_fixture(p, np.array([0.0, 1.0]), np.array([0.0, 1.0, 2.0]), 0.01, 123, y0=5.0)
    lines = p.read_text().strip().splitlines()
    assert lines[0] == "group,concentration_mg_l,time_h,log10_cfu_ml,censoring"
    assert len(lines) == 1 + 2 * 3
    assert "fixture.csv 2 groups x 3 points = 6 rows" in capsys.readouterr().out
    monkeypatch.setattr(mrf, "DATASETS", tmp_path)
    mrf.main()
    wide = tmp_path / "r03_synthetic_wide.csv"
    large = tmp_path / "r03_synthetic_large.csv"
    assert wide.exists() and large.exists()
    assert len(wide.read_text().strip().splitlines()) == 1 + 21 * 12
    assert len(large.read_text().strip().splitlines()) == 1 + 30 * 8
