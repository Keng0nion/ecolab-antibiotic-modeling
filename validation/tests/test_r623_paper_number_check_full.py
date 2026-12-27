"""R623 C3: full paper_number_check verification tests.

The full check (without ``--self-check``) must verify the final manuscript and
the R07 evidence package.  These tests build a self-contained synthetic
evidence package that satisfies every full-check assertion, then exercise the
positive and negative paths: a complete package passes; missing evidence files
or manuscript sources fail instead of being skipped; changing an expected value
or an evidence value fails.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import f as f_dist

from validation import paper_number_check as pnc

REPO_ROOT = Path(__file__).resolve().parents[2]

SCENARIOS = list(range(1, 9))
MS = [5, 8, 12, 20, 40]
REGIMES = ["design", "hetero", "hetero+", "outlier", "tau", "ar1", "contam", "trend"]
METHODS = ["OLS", "WLS", "adaptive", "adaptive-eb", "eb-r04"]
PARAMS = ["psiMax", "psiMin", "kappa", "zMIC"]
REPLICATES = list(range(60))

PRODUCTION_M_F = [0.9488, 0.9510, 0.9484, 0.9462, 0.9423]
PRODUCTION_M_JOINT_F = [0.8461, 0.8539, 0.8479, 0.8427, 0.8344]
PRODUCTION_M_JOINT_S = [0.9867, 0.9867, 0.9878, 0.9852, 0.9812]
PRODUCTION_STRUCTURE = {
    "design": [0.9559, 0.9722, 0.8708, 0.9887],
    "hetero": [0.9568, 0.9725, 0.8683, 0.9913],
    "hetero+": [0.9569, 0.9718, 0.8746, 0.9896],
    "outlier": [0.9514, 0.9722, 0.8496, 0.9900],
    "tau": [0.9199, 0.9487, 0.7758, 0.9758],
    "ar1": [0.9533, 0.9706, 0.8667, 0.9904],
    "contam": [0.9360, 0.9615, 0.8129, 0.9700],
    "trend": [0.9484, 0.9679, 0.8412, 0.9883],
}
PRODUCTION_METHOD_F = {"OLS": 0.9413, "WLS": 0.9108, "adaptive": 0.9659,
                       "adaptive-eb": 0.9473, "eb-r04": 0.9472}


def _balanced_counts(row_targets, row_sizes, col_targets, col_sizes, cap):
    """Integer cell counts with the requested row/column totals and a cell cap."""
    rows = [round(t * s) for t, s in zip(row_targets, row_sizes)]
    cols = [round(t * s) for t, s in zip(col_targets, col_sizes)]
    diff = sum(rows) - sum(cols)
    if diff > 0:
        i = max(range(len(rows)), key=lambda k: rows[k])
        rows[i] -= diff
    elif diff < 0:
        i = max(range(len(cols)), key=lambda k: cols[k])
        cols[i] += diff
    total = sum(rows)
    assert total == sum(cols)
    nrows, ncols = len(rows), len(cols)
    counts = [[int(rows[i] * cols[j] // total) for j in range(ncols)] for i in range(nrows)]
    row_def = [rows[i] - sum(counts[i]) for i in range(nrows)]
    col_def = [cols[j] - sum(counts[i][j] for i in range(nrows)) for j in range(ncols)]
    for i in range(nrows):
        for j in range(ncols):
            add = min(row_def[i], col_def[j], cap - counts[i][j])
            counts[i][j] += add
            row_def[i] -= add
            col_def[j] -= add
    assert all(v == 0 for v in row_def), row_def
    assert all(v == 0 for v in col_def), col_def
    return counts


def _spread(total, cells):
    base, rem = divmod(total, cells)
    return [base + (1 if i < rem else 0) for i in range(cells)]


def _write_gz_csv(frame: pd.DataFrame, path: Path):
    with gzip.open(path, "wt", compresslevel=1, newline="") as fh:
        frame.to_csv(fh, index=False)


def _write_fixture(root: Path, source_root: Path):
    root = Path(root)
    source_root = Path(source_root)
    ev = root / "evidence"
    for sub in ("formal-coverage", "interval-full", "r07/production-aligned", "r07/tobit-lod",
                "r07/width", "r07/mechanism", "r07/box-relaxation", "r07/wild-bootstrap",
                "r07/tobit-parity", "real-r06"):
        (ev / sub).mkdir(parents=True, exist_ok=True)
    (root / "paper" / "src").mkdir(parents=True, exist_ok=True)
    (source_root / "docs").mkdir(parents=True, exist_ok=True)
    (source_root / "validation" / "research_replication" / "archive").mkdir(parents=True, exist_ok=True)

    bound = {(5, "OLS"): 136, (12, "OLS"): 84, (5, "WLS_known"): 16, (12, "WLS_known"): 20,
             (5, "WLS_estimated"): 44, (12, "WLS_estimated"): 24, (5, "shrink50"): 84,
             (12, "shrink50"): 56, (5, "adaptive"): 84, (12, "adaptive"): 48}
    with (ev / "formal-coverage" / "formal_trials.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["m", "method", "boundary"])
        for (m, method), n in bound.items():
            for _ in range(n):
                w.writerow([m, method, "true"])

    widths = {"OLS-F": 0.444, "OLS-LR": 0.388, "WLS-F": 0.291, "fixed-F": 0.393,
              "adaptive-F": 0.385, "adaptive-percentile": 0.316, "adaptive-basic-log": 0.316}
    with (ev / "interval-full" / "trials.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "parameter", "lower", "upper"])
        for method, lw in widths.items():
            w.writerow([method, 2, 1.0, math.exp(lw)])

    base = ev / "r07" / "production-aligned"
    fcrit = float(f_dist.ppf(0.95, 1, 17))
    n_scen, n_rep, n_param = len(SCENARIOS), len(REPLICATES), len(PARAMS)
    cell_trials = n_scen * n_rep * n_param
    cell_joint = n_scen * n_rep

    k_cf = _balanced_counts(PRODUCTION_M_F, [cell_trials * len(REGIMES)] * len(MS),
                            [PRODUCTION_STRUCTURE[r][0] for r in REGIMES],
                            [cell_trials * len(MS)] * len(REGIMES), cell_trials)
    k_jf = _balanced_counts(PRODUCTION_M_JOINT_F, [cell_joint * len(REGIMES)] * len(MS),
                            [PRODUCTION_STRUCTURE[r][2] for r in REGIMES],
                            [cell_joint * len(MS)] * len(REGIMES), cell_joint)
    k_js = _balanced_counts(PRODUCTION_M_JOINT_S, [cell_joint * len(REGIMES)] * len(MS),
                            [PRODUCTION_STRUCTURE[r][3] for r in REGIMES],
                            [cell_joint * len(MS)] * len(REGIMES), cell_joint)
    k_hksj = {r: round(PRODUCTION_STRUCTURE[r][1] * cell_trials * len(MS)) for r in REGIMES}
    k_method = {m: round(t * cell_trials * len(REGIMES) * len(MS)) for m, t in PRODUCTION_METHOD_F.items()}
    lod_cf = round(0.213 * cell_trials * 4)
    lod_hksj = round(0.786 * cell_trials * 4)
    lod_bound = round(0.746 * cell_trials * 4)
    lod_jf = round(0.050 * cell_joint * 4)
    lod_js = round(0.096 * cell_joint * 4)

    hksj_cells = {r: _spread(k_hksj[r], len(MS)) for r in REGIMES}
    method_cells = {m: _spread(k_method[m], len(MS) * len(REGIMES)) for m in METHODS}
    lod_cf_cells = _spread(lod_cf, 4)
    lod_hksj_cells = _spread(lod_hksj, 4)
    lod_bound_cells = _spread(lod_bound, 4)
    lod_jf_cells = _spread(lod_jf, 4)
    lod_js_cells = _spread(lod_js, 4)

    base_scen = np.repeat(np.array(SCENARIOS, dtype=np.int16), n_rep * n_param)
    base_rep = np.tile(np.repeat(np.array(REPLICATES, dtype=np.int16), n_param), n_scen)
    base_j_scen = np.repeat(np.array(SCENARIOS, dtype=np.int16), n_rep)
    base_j_rep = np.tile(np.array(REPLICATES, dtype=np.int16), n_scen)

    t_cols = {k: [] for k in ("scenario", "m", "regime", "replicate", "method", "valid",
                              "covered_f", "covered_hksj", "boundary", "fcrit")}
    j_cols = {k: [] for k in ("scenario", "m", "regime", "replicate", "method", "valid",
                              "joint_f", "joint_scheffe", "boundary")}

    for method in METHODS:
        for regime in REGIMES + ["lod"]:
            for mi, m in enumerate(MS):
                n = cell_trials
                cf = np.zeros(n, dtype=bool)
                hk = np.zeros(n, dtype=bool)
                bd = np.zeros(n, dtype=bool)
                if method == "adaptive-eb" and regime != "lod":
                    ri = REGIMES.index(regime)
                    cf[:k_cf[mi][ri]] = True
                    hk[:hksj_cells[regime][mi]] = True
                elif method == "adaptive-eb" and regime == "lod" and m >= 8:
                    li = MS.index(m) - 1
                    cf[:lod_cf_cells[li]] = True
                    hk[:lod_hksj_cells[li]] = True
                    bd[:lod_bound_cells[li]] = True
                elif method != "adaptive-eb" and regime != "lod":
                    ri = REGIMES.index(regime)
                    cf[:method_cells[method][mi * len(REGIMES) + ri]] = True
                t_cols["scenario"].append(base_scen)
                t_cols["m"].append(np.full(n, m, dtype=np.int16))
                t_cols["regime"].append(np.full(n, regime, dtype=object))
                t_cols["replicate"].append(base_rep)
                t_cols["method"].append(np.full(n, method, dtype=object))
                t_cols["valid"].append(np.ones(n, dtype=bool))
                t_cols["covered_f"].append(cf)
                t_cols["covered_hksj"].append(hk)
                t_cols["boundary"].append(bd)
                t_cols["fcrit"].append(np.full(n, fcrit, dtype=float))

                jn = cell_joint
                jf = np.zeros(jn, dtype=bool)
                js = np.zeros(jn, dtype=bool)
                if method == "adaptive-eb" and regime != "lod":
                    ri = REGIMES.index(regime)
                    jf[:k_jf[mi][ri]] = True
                    js[:k_js[mi][ri]] = True
                elif method == "adaptive-eb" and regime == "lod" and m >= 8:
                    li = MS.index(m) - 1
                    jf[:lod_jf_cells[li]] = True
                    js[:lod_js_cells[li]] = True
                j_cols["scenario"].append(base_j_scen)
                j_cols["m"].append(np.full(jn, m, dtype=np.int16))
                j_cols["regime"].append(np.full(jn, regime, dtype=object))
                j_cols["replicate"].append(base_j_rep)
                j_cols["method"].append(np.full(jn, method, dtype=object))
                j_cols["valid"].append(np.ones(jn, dtype=bool))
                j_cols["joint_f"].append(jf)
                j_cols["joint_scheffe"].append(js)
                j_cols["boundary"].append(np.zeros(jn, dtype=bool))

    trials = pd.DataFrame({k: np.concatenate(v) for k, v in t_cols.items()})
    joint = pd.DataFrame({k: np.concatenate(v) for k, v in j_cols.items()})
    _write_gz_csv(trials, base / "r06_trials.csv.gz")
    _write_gz_csv(joint, base / "r06_joint.csv.gz")
    (base / "r06_summary.json").write_text(json.dumps(
        {"seed": 20261226, "replicates": 60, "nDataSets": 21600, "nRows": 432000}), encoding="utf-8")
    with (base / "r06_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["regime", "method", "m", "valid_rate", "coverage_f"])
        for m, cov in ((8, 0.0865), (12, 0.3995), (20, 0.2), (40, 0.3)):
            w.writerow(["lod", "adaptive-eb", m, 1.0, cov])

    base = ev / "r07" / "tobit-lod"
    _write_gz_csv(pd.DataFrame({"x": np.arange(4000)}), base / "r07_tobit_lod_trials.csv.gz")
    with (base / "r07_tobit_lod_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "m", "coverage_f", "coverage_mhk", "joint_f", "boundary_rate", "mean_dropped_groups"])
        for m, cf, cm, jf, br, dg in (
            (5, 0.897, 0.959, 0.738, 0.619, 8.61),
            (8, 0.878, 0.952, 0.706, 0.425, 7.54),
            (12, 0.845, 0.913, 0.600, 0.338, 6.30),
            (20, 0.844, 0.894, 0.550, 0.113, 4.35),
            (40, 0.841, 0.889, 0.563, 0.125, 1.54),
        ):
            w.writerow(["adaptive-eb", m, cf, cm, jf, br, dg])
    (base / "r07_tobit_lod.json").write_text(json.dumps({"seed": 20261226, "replicates": 20}), encoding="utf-8")

    base = ev / "r07" / "width"
    wrows = []
    for m, lw, bf, tb in ((5, 0.79, 0.107, 31), (40, 0.73, 0.099, 33)):
        for i in range(500):
            wrows.append({"method": "adaptive-eb", "parameter": "psiMax", "regime": "design",
                          "valid": True, "m": m, "log_width": lw, "box_fraction": bf,
                          "touch_bound": i < tb})
    wrows.append({"method": "adaptive-eb", "parameter": "__all__", "regime": "design",
                  "valid": True, "m": 5, "log_width": 99.0, "box_fraction": 99.0, "touch_bound": True})
    wrows.append({"method": "adaptive-eb", "parameter": "psiMax", "regime": "lod",
                  "valid": True, "m": 5, "log_width": 99.0, "box_fraction": 99.0, "touch_bound": True})
    wrows.append({"method": "adaptive-eb", "parameter": "psiMax", "regime": "design",
                  "valid": False, "m": 5, "log_width": 99.0, "box_fraction": 99.0, "touch_bound": True})
    _write_gz_csv(pd.DataFrame(wrows), base / "r07_width_trials.csv.gz")
    (base / "r07_width.json").write_text(json.dumps({
        "replicates": 5,
        "checkpoints": {
            "5": {"mean_log_width": 0.79, "mean_box_fraction": 0.107, "touch_bound_rate": 0.062},
            "40": {"mean_log_width": 0.73, "mean_box_fraction": 0.099, "touch_bound_rate": 0.066},
        },
    }), encoding="utf-8")

    (ev / "r07" / "mechanism" / "r07_mechanism.json").write_text(json.dumps({
        "refit_summary": {"n_checked": 17, "n_improved_gt_1e-6": 0, "n_truth_covered_all": 15,
                          "all_truth_covered": False, "max_relative_sse_improvement": 0.0},
        "psiMin": {"boundary_lower_rate_by_truth": {"-0.4": 0.209},
                   "rel_rmse_by_m_excluding_shallow": {"5": 0.063, "8": 0.070, "12": 0.075}},
        "kappa": {"design_sc7_m40_high_est_n": 2,
                  "design_sc7_m40_profile_interval": {"low": 0.234, "high": 8.0}},
    }), encoding="utf-8")

    base = ev / "r07" / "box-relaxation"
    (base / "r07_box_relaxation.json").write_text(json.dumps({
        "real": {"default_OLS": {"n_within_1e3": 21, "max_rel_vs_drc": 0.775},
                 "relaxed_OLS": {"n_within_1e3": 22, "max_rel_vs_drc": 4.62}},
    }), encoding="utf-8")
    (base / "r07_box_stress.json").write_text(json.dumps({
        "problems": 240, "seed": 20261229,
        "summary": {"default": {"gap_gt_1e6": 0.0, "mean_ms": 1.0},
                    "relaxed": {"gap_gt_1e6": 0.0542, "mean_ms": 2.0}},
        "rows": [{"default_ms": 1.0, "relaxed_ms": 2.0} for _ in range(240)],
    }), encoding="utf-8")
    with (base / "r07_box_coverage_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["box", "m", "regime", "coverage_f", "joint_f", "rel_rmse"])
        pairs = [(5, "design"), (5, "hetero"), (5, "tau"), (12, "design"), (12, "hetero"), (12, "tau")]
        for i, (m, regime) in enumerate(pairs):
            delta = 0.0015625 if i == 0 else 0.0
            w.writerow(["default", m, regime, 0.95 + delta, 0.90, 0.63 if i == 0 else (1.43 if i == 1 else 1.0)])
            w.writerow(["relaxed", m, regime, 0.95, 0.90, 5.92 if i == 0 else (31.34 if i == 1 else 10.0)])
    with (base / "r07_box_real.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["box", "method", "file", "box_constrained", "psiMin"])
        w.writerow(["default", "OLS", "19_3_2015_WT_CX.txt", json.dumps({"zMIC": "lower"}), -1.0])
        w.writerow(["default", "OLS", "19_3_2015_WT_Gen.txt", json.dumps({"psiMin": "lower"}), -1.0])
        w.writerow(["default", "OLS", "other.txt", "false", -1.0])
        w.writerow(["relaxed", "OLS", "19_3_2015_WT_CX.txt", "false", -500.0])
        w.writerow(["relaxed", "OLS", "other.txt", "false", -1.0])

    base = ev / "r07" / "wild-bootstrap"
    (base / "r07_wild_bootstrap.json").write_text(json.dumps({
        "seed": 20261226, "boot_seed": 20261231, "B": 19, "replicates": 10,
        "summary": [{"cost_ratio": 1.156}, {"cost_ratio": 1.204}],
    }), encoding="utf-8")
    pd.DataFrame({"x": np.arange(320)}).to_csv(base / "r07_wild_bootstrap_trials.csv", index=False)
    with (base / "r07_wild_bootstrap_summary.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["std_joint", "cal_joint", "cost_ratio"])
        w.writerow([0.738, 0.475, 1.156])
        w.writerow([0.825, 0.638, 1.204])

    base = ev / "r07" / "tobit-parity"
    pd.DataFrame({"file": ["f"] * 257, "dose": [1.0] * 257}).to_csv(base / "r07_tobit_parity.csv", index=False)
    (base / "r07_tobit.json").write_text(json.dumps({"summary": {
        "compared": 246, "unbounded_python": 3, "max_slope_abs_diff": 1.2420048e-7,
        "max_se_rel_diff": 1.2609981e-7, "skipped_r_na": 8,
    }}), encoding="utf-8")

    base = ev / "real-r06"
    with (base / "r06_real_parity.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["comparable_new", "py_status", "r_se", "slope_abs_diff", "se_rel_diff"])
        for i in range(246):
            w.writerow(["True", "ok", 0.1, 1.2420048e-7 if i == 0 else 0.0, 1.2609981e-7 if i == 1 else 0.0])
        for _ in range(3):
            w.writerow(["False", "unbounded", "", 0.0, 0.0])
        for _ in range(8):
            w.writerow(["False", "ok", "", 0.0, 0.0])
    (base / "r06_real_data.json").write_text(json.dumps({"summary": {"stage1_parity": {
        "compared": 246, "unbounded_python": 3, "max_slope_abs_diff": 1.2420048e-7,
        "max_se_rel_diff": 1.2609981e-7,
    }}}), encoding="utf-8")

    (root / "paper" / "main.typ").write_text("= Synthetic manuscript\n", encoding="utf-8")
    (root / "paper" / "src" / "sec1.typ").write_text("Synthetic section.\n", encoding="utf-8")
    (source_root / "docs" / "R07-optimization.md").write_text(
        "0.9488 0.9510 0.9484 0.9462 0.9423 0.213 0.841–0.897 1.0 2.0 1.16–1.20\n", encoding="utf-8")
    for name in ("expanded_coverage.py", "expanded_coverage_v2.py", "expanded_coverage_v3.py",
                 "expanded_coverage_v4.py", "README.md"):
        (source_root / "validation" / "research_replication" / "archive" / name).write_text("", encoding="utf-8")
    (source_root / "validation" / "research_replication" / "expanded_coverage_v5.py").write_text("", encoding="utf-8")


@pytest.fixture(scope="module")
def fixture_roots(tmp_path_factory):
    base = tmp_path_factory.mktemp("paper-number-fixture")
    root = base / "root"
    source = base / "source"
    _write_fixture(root, source)
    return root, source


@pytest.fixture
def fixture_copy(fixture_roots, tmp_path):
    root, source = fixture_roots
    root_copy = tmp_path / "root"
    source_copy = tmp_path / "source"
    shutil.copytree(root, root_copy)
    shutil.copytree(source, source_copy)
    return root_copy, source_copy


def test_full_check_passes_on_complete_fixture(fixture_roots, capsys):
    root, source = fixture_roots
    rc = pnc.main(["--root", str(root), "--source-root", str(source)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "all manuscript number checks passed" in captured.out
    assert "FAIL" not in captured.out


def test_full_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED["parity"], "compared", 245)
    with pytest.raises(SystemExit) as exc:
        pnc._tobit_parity(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL real parity comparable" in capsys.readouterr().out


def test_production_check_fails_when_expected_value_is_changed(fixture_roots, monkeypatch, capsys):
    root, _ = fixture_roots
    monkeypatch.setitem(pnc.EXPECTED, "production_m_f", [0.95, 0.9510, 0.9484, 0.9462, 0.9423])
    with pytest.raises(SystemExit) as exc:
        pnc._production_aligned(root / "evidence")
    assert exc.value.code == 1
    assert "FAIL production F m=5" in capsys.readouterr().out


def test_full_check_fails_when_evidence_file_is_missing(fixture_copy, capsys):
    root, source = fixture_copy
    (root / "evidence" / "formal-coverage" / "formal_trials.csv").unlink()
    rc = pnc.main(["--root", str(root), "--source-root", str(source)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "missing required evidence file" in captured.err
    assert "formal_trials.csv" in captured.err


def test_full_check_fails_when_evidence_value_is_tampered(fixture_copy, capsys):
    root, source = fixture_copy
    path = root / "evidence" / "formal-coverage" / "formal_trials.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[1] = lines[1].replace("true", "false")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc.main(["--root", str(root), "--source-root", str(source)])
    assert exc.value.code == 1
    assert "FAIL boundary" in capsys.readouterr().out


def test_full_check_requires_evidence_root(tmp_path, capsys):
    rc = pnc.main(["--root", str(tmp_path), "--source-root", str(REPO_ROOT)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "missing required evidence file" in captured.err
    assert "formal_trials.csv" in captured.err


def test_full_check_fails_when_manuscript_source_is_missing(fixture_copy):
    root, _ = fixture_copy
    paper = root / "paper"
    shutil.rmtree(paper / "src")
    with pytest.raises(FileNotFoundError, match="missing required manuscript source directory"):
        pnc._paper_hygiene(paper)
    (paper / "src").mkdir()
    with pytest.raises(FileNotFoundError, match="missing required manuscript source files"):
        pnc._paper_hygiene(paper)
    (paper / "src" / "sec1.typ").write_text("Synthetic section.\n", encoding="utf-8")
    (paper / "main.typ").unlink()
    with pytest.raises(FileNotFoundError, match="missing required manuscript file"):
        pnc._paper_hygiene(paper)


def test_paper_hygiene_rejects_banned_text(fixture_copy):
    root, _ = fixture_copy
    (root / "paper" / "src" / "sec1.typ").write_text("TO BE ADDED\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._paper_hygiene(root / "paper")
    assert exc.value.code == 1


def test_full_check_fails_when_tobit_lod_missing_m40(fixture_copy):
    root, _ = fixture_copy
    path = root / "evidence" / "r07" / "tobit-lod" / "r07_tobit_lod_summary.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if ",40," not in line]
    assert len(kept) == len(lines) - 1
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._tobit_lod(root / "evidence")
    assert "FAIL Tobit LOD m values" in str(exc.value)


def test_full_check_fails_when_interval_method_is_missing(fixture_copy):
    root, _ = fixture_copy
    path = root / "evidence" / "interval-full" / "trials.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if not line.startswith("adaptive-basic-log,")]
    assert len(kept) == len(lines) - 1
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        pnc._interval_log_widths(root / "evidence")
    assert "missing method 'adaptive-basic-log'" in str(exc.value)


def test_full_check_fails_when_width_json_is_missing(fixture_copy):
    root, _ = fixture_copy
    (root / "evidence" / "r07" / "width" / "r07_width.json").unlink()
    with pytest.raises(FileNotFoundError, match="missing required evidence file"):
        pnc._width_mechanism_box_boot(root / "evidence")


def test_self_check_does_not_require_evidence(tmp_path, capsys):
    rc = pnc.main(["--self-check", "--root", str(tmp_path / "missing-root"), "--source-root", str(REPO_ROOT)])
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert "self-check passed" in captured.out


def test_require_m_values_rejects_missing_or_extra_m():
    pnc._require_m_values([5, 8, 12, 20, 40], (5, 8, 12, 20, 40), "grid")
    with pytest.raises(SystemExit, match="FAIL grid m values"):
        pnc._require_m_values([5, 8, 12, 20], (5, 8, 12, 20, 40), "grid")
    with pytest.raises(SystemExit, match="FAIL grid m values"):
        pnc._require_m_values([5, 8, 12, 20, 99], (5, 8, 12, 20, 40), "grid")
