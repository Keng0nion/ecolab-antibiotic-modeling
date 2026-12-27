"""Check numbers quoted in the manuscript against code and evidence.

The full check verifies the manuscript against the evidence package: pass
``--root`` pointing at a workspace that holds ``evidence/`` and ``paper/``
(for example the extracted ``inspection/`` directory of the R07 evidence
package, with ``paper/`` holding the final manuscript source).  Missing
evidence or manuscript files are errors, not skips.  The script exits non-zero
on any mismatch so that a stale table or formula cannot survive a rebuild.

``--self-check`` runs only the repository-side checks (thresholds, archive
layout, paper hygiene) and does not read the R07 evidence package.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chi2, f as f_dist

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from validation.models.profile import finite_sample_threshold

_MHK_REFERENCE = {1.0: 2.442015665390634, 1.5: 3.4785453814993392,
                  2.0: 4.4218827115345345, 3.0: 6.086995087710494}


def _check(name, got, want, tol=1e-9):
    ok = abs(got - want) <= tol * max(1.0, abs(want))
    print(f"{'OK ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        raise SystemExit(1)


def _mhk_threshold(q, n=21):
    f17 = f_dist.ppf(0.95, 1, n - 4)
    return 0.5 * n * math.log1p(max(1.0, q) * f17 / (n - 4))


def _thresholds():
    n, p = 21, 4
    c_f = finite_sample_threshold(n, p)
    _check("c_F(21,4)", c_f, 2.442015665390631, 1e-12)
    _check("2*c_F(21,4)", 2 * c_f, 4.884031330781262, 1e-12)
    c_od = finite_sample_threshold(352, 4)
    _check("c_F(352,4)", c_od, 1.9455975724981027, 1e-12)
    _check("2*c_F(352,4)", 2 * c_od, 3.8911951449962054, 1e-12)
    _check("0.5*chi2_1(0.95)", 0.5 * chi2.ppf(0.95, 1), 1.920729410347062, 1e-12)
    # mHK factor sits inside the logarithm (code: 0.5*n*log1p(mult*F/(n-4))).
    for q, want in _MHK_REFERENCE.items():
        _check(f"mHK(q={q})", _mhk_threshold(q), want, 1e-12)


def _bound_counts(evidence: Path):
    path = _require(evidence / "formal-coverage" / "formal_trials.csv")
    counts = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            key = (int(row["m"]), row["method"])
            counts[key] = counts.get(key, 0) + (1 if row["boundary"].strip().lower() == "true" else 0)
    expected = {
        (5, "OLS"): 136, (12, "OLS"): 84,
        (5, "WLS_known"): 16, (12, "WLS_known"): 20,
        (5, "WLS_estimated"): 44, (12, "WLS_estimated"): 24,
        (5, "shrink50"): 84, (12, "shrink50"): 56,
        (5, "adaptive"): 84, (12, "adaptive"): 48,
    }
    for key, want in expected.items():
        _check(f"boundary {key}", counts.get(key, -1), want, 0.0)
    _check("boundary total", sum(counts.values()), 596, 0.0)


def _interval_log_widths(evidence: Path):
    path = _require(evidence / "interval-full" / "trials.csv")
    widths = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            lo, hi, par = float(row["lower"]), float(row["upper"]), int(row["parameter"])
            lw = abs(math.log(lo / hi) if par == 1 else math.log(hi / lo))
            widths.setdefault(row["method"], []).append(lw)
    expected = {"OLS-F": 0.444, "OLS-LR": 0.388, "WLS-F": 0.291, "fixed-F": 0.393,
                "adaptive-F": 0.385, "adaptive-percentile": 0.316, "adaptive-basic-log": 0.316}
    for method, want in expected.items():
        if method not in widths:
            raise SystemExit(f"FAIL interval log-width: missing method {method!r}")
        _check(f"median log-width {method}", statistics.median(widths[method]), want, 5e-4)


EXPECTED = {
    "production_m_f": [0.9488, 0.9510, 0.9484, 0.9462, 0.9423],
    "production_m_joint_f": [0.8461, 0.8539, 0.8479, 0.8427, 0.8344],
    "production_m_joint_scheffe": [0.9867, 0.9867, 0.9878, 0.9852, 0.9812],
    "production_structure": {
        "design": [0.9559, 0.9722, 0.8708, 0.9887],
        "hetero": [0.9568, 0.9725, 0.8683, 0.9913],
        "hetero+": [0.9569, 0.9718, 0.8746, 0.9896],
        "outlier": [0.9514, 0.9722, 0.8496, 0.9900],
        "tau": [0.9199, 0.9487, 0.7758, 0.9758],
        "ar1": [0.9533, 0.9706, 0.8667, 0.9904],
        "contam": [0.9360, 0.9615, 0.8129, 0.9700],
        "trend": [0.9484, 0.9679, 0.8412, 0.9883],
    },
    "production_method_f": {"OLS": 0.9413, "WLS": 0.9108, "adaptive": 0.9659,
                            "adaptive-eb": 0.9473, "eb-r04": 0.9472},
    "parity": {"rows": 257, "compared": 246, "unbounded_python": 3, "r_returned_na": 8,
               "max_slope_abs_diff": 1.2420048e-7, "max_se_rel_diff": 1.2609981e-7},
    "tobit_lod": {"f_by_m": [0.897, 0.878, 0.845, 0.844, 0.841],
                  "mhk_by_m": [0.959, 0.952, 0.913, 0.894, 0.889],
                  "joint_by_m": [0.738, 0.706, 0.600, 0.550, 0.563],
                  "boundary_by_m": [0.619, 0.425, 0.338, 0.113, 0.125],
                  "dropped_by_m": [8.61, 7.54, 6.30, 4.35, 1.54]},
    "width": {"m5_mean_log_width": 0.79, "m40_mean_log_width": 0.73,
              "m5_mean_box_fraction": 0.107, "m40_mean_box_fraction": 0.099,
              "m5_touch_bound_rate": 0.062, "m40_touch_bound_rate": 0.066},
}


def _require(path: Path, kind: str = "evidence file"):
    if not path.is_file():
        raise FileNotFoundError(f"missing required {kind}: {path}")
    return path


def _require_m_values(values, expected, label):
    got = [int(v) for v in values]
    if got != list(expected):
        raise SystemExit(f"FAIL {label} m values: got {got!r}, want {list(expected)!r}")


def _bools(values):
    return values.astype(str).str.strip().str.lower().isin(("true", "1", "1.0", "yes"))


def _production_aligned(evidence: Path, expected=EXPECTED):
    base = evidence / "r07" / "production-aligned"
    trials_path = _require(base / "r06_trials.csv.gz")
    joint_path = _require(base / "r06_joint.csv.gz")
    summary_path = _require(base / "r06_summary.json")
    trials = pd.read_csv(trials_path)
    joint = pd.read_csv(joint_path)
    meta = json.loads(summary_path.read_text(encoding="utf-8"))
    _check("production seed", meta["seed"], 20261226, 0)
    _check("production replicates", meta["replicates"], 60, 0)
    _check("production dataset count", int(meta["nDataSets"]), 21600, 0)
    _check("production parameter rows", int(meta["nRows"]), 432000, 0)
    _check("production trial row count", len(trials), 432000, 0)
    _check("production unique datasets", trials[["scenario", "m", "regime", "replicate"]].drop_duplicates().shape[0], 21600, 0)
    fcrit = float(f_dist.ppf(0.95, 1, 17))
    _check("production F threshold", float(trials["fcrit"].max()), fcrit, 1e-14)
    _check("production threshold range", float(trials["fcrit"].max() - trials["fcrit"].min()), 0.0, 1e-14)

    ae = trials[(trials.method == "adaptive-eb") & (trials.regime != "lod")].copy()
    valid = _bools(ae["valid"])
    f_by_m = ae[valid].groupby("m")["covered_f"].apply(lambda x: _bools(x).mean()).sort_index()
    joint_ae = joint[(joint.method == "adaptive-eb") & (joint.regime != "lod")].copy()
    joint_valid = _bools(joint_ae["valid"])
    joint_f_by_m = joint_ae[joint_valid].groupby("m")["joint_f"].apply(lambda x: _bools(x).mean()).sort_index()
    joint_s_by_m = joint_ae[joint_valid].groupby("m")["joint_scheffe"].apply(lambda x: _bools(x).mean()).sort_index()
    for label, got, key in (("F", f_by_m, "production_m_f"), ("joint F", joint_f_by_m, "production_m_joint_f"),
                            ("joint Scheffe", joint_s_by_m, "production_m_joint_scheffe")):
        _require_m_values(got.index, (5, 8, 12, 20, 40), f"production {label}")
        for m, value, want in zip((5, 8, 12, 20, 40), got.to_numpy(), expected[key]):
            _check(f"production {label} m={m}", float(value), want, 8e-4)

    all_methods = trials[trials.regime != "lod"].copy()
    all_valid = _bools(all_methods["valid"])
    means = all_methods[all_valid].groupby("method")["covered_f"].apply(lambda x: _bools(x).mean())
    for method, want in expected["production_method_f"].items():
        _check(f"production method mean {method}", float(means[method]), want, 8e-4)
    regimes = sorted(trials[trials.regime != "lod"].regime.unique())
    _check("production non-LOD structures", len(regimes), 8, 0)
    reg_means = ae[valid].groupby("regime")["covered_f"].apply(lambda x: _bools(x).mean())
    _check("production structure minimum", float(reg_means.min()), 0.9199, 8e-4)
    _check("production structure maximum", float(reg_means.max()), 0.9569, 8e-4)
    for regime, wants in expected["production_structure"].items():
        cell = ae[valid & (ae.regime == regime)]
        joint_cell = joint_ae[joint_valid & (joint_ae.regime == regime)]
        got = (_bools(cell.covered_f).mean(), _bools(cell.covered_hksj).mean(),
               _bools(joint_cell.joint_f).mean(), _bools(joint_cell.joint_scheffe).mean())
        for label, value, want in zip(("F", "mHK", "joint F", "joint Scheffe"), got, wants):
            _check(f"production structure {regime} {label}", float(value), want, 8e-4)

    lod = trials[(trials.regime == "lod") & (trials.method == "adaptive-eb")].copy()
    lod_valid = _bools(lod["valid"])
    lod8 = lod[(lod.m >= 8) & lod_valid]
    _check("naive LOD F coverage m>=8", float(_bools(lod8["covered_f"]).mean()), 0.213, 0.003)
    _check("naive LOD mHK coverage m>=8", float(_bools(lod8["covered_hksj"]).mean()), 0.786, 0.01)
    _check("naive LOD boundary rate m>=8", float(_bools(lod8["boundary"]).mean()), 0.746, 0.01)
    lod_joint = joint[(joint.regime == "lod") & (joint.method == "adaptive-eb") & (joint.m >= 8)].copy()
    lod_joint = lod_joint[_bools(lod_joint["valid"])]
    _check("naive LOD joint F coverage m>=8", float(_bools(lod_joint["joint_f"]).mean()), 0.050, 0.003)
    _check("naive LOD joint Scheffe coverage m>=8", float(_bools(lod_joint["joint_scheffe"]).mean()), 0.096, 0.003)
    summary = pd.read_csv(_require(base / "r06_summary.csv"))
    lod_summary = summary[(summary.regime == "lod") & (summary.method == "adaptive-eb") & (summary.m >= 8)]
    _check("naive LOD valid-rate minimum", float(lod_summary.valid_rate.min()), 1.0, 0.0)
    _check("naive LOD valid-rate maximum", float(lod_summary.valid_rate.max()), 1.0, 0.0)
    _check("naive LOD F coverage minimum", float(lod_summary.coverage_f.min()), 0.0865, 0.003)
    _check("naive LOD F coverage maximum", float(lod_summary.coverage_f.max()), 0.3995, 0.003)


def _tobit_lod(evidence: Path, expected=EXPECTED):
    base = evidence / "r07" / "tobit-lod"
    trials = pd.read_csv(_require(base / "r07_tobit_lod_trials.csv.gz"))
    summary = pd.read_csv(_require(base / "r07_tobit_lod_summary.csv"))
    payload = json.loads(_require(base / "r07_tobit_lod.json").read_text(encoding="utf-8"))
    _check("Tobit LOD trials", len(trials), 4000, 0)
    _check("Tobit LOD seed", payload["seed"], 20261226, 0)
    _check("Tobit LOD replicates", payload["replicates"], 20, 0)
    ae = summary[summary.method == "adaptive-eb"].sort_values("m")
    _require_m_values(ae["m"], (5, 8, 12, 20, 40), "Tobit LOD")
    x = expected["tobit_lod"]
    for m, row, fval, hval, jval, bval, dval in zip((5, 8, 12, 20, 40), ae.to_dict("records"),
                                                     x["f_by_m"], x["mhk_by_m"], x["joint_by_m"],
                                                     x["boundary_by_m"], x["dropped_by_m"]):
        _check(f"Tobit LOD m={m} F coverage", float(row["coverage_f"]), fval, 0.006)
        _check(f"Tobit LOD m={m} mHK coverage", float(row["coverage_mhk"]), hval, 0.006)
        _check(f"Tobit LOD m={m} joint F coverage", float(row["joint_f"]), jval, 0.006)
        _check(f"Tobit LOD m={m} boundary rate", float(row["boundary_rate"]), bval, 0.015)
        _check(f"Tobit LOD m={m} dropped groups", float(row["mean_dropped_groups"]), dval, 0.15)


def _width_mechanism_box_boot(evidence: Path, expected=EXPECTED):
    base = evidence / "r07" / "width"
    trials = pd.read_csv(_require(base / "r07_width_trials.csv.gz"))
    width_json = json.loads(_require(base / "r07_width.json").read_text(encoding="utf-8"))
    adaptive = trials[(trials.method == "adaptive-eb") & (trials.parameter != "__all__")
                      & (trials.regime != "lod") & _bools(trials.valid)]
    for m in (5, 40):
        cell = adaptive[adaptive.m == m]
        got = {"mean_log_width": float(cell.log_width.mean()), "mean_box_fraction": float(cell.box_fraction.mean()),
               "touch_bound_rate": float(_bools(cell.touch_bound).mean())}
        stored = width_json["checkpoints"][str(m)]
        for k, digits in (("mean_log_width", 2), ("mean_box_fraction", 3), ("touch_bound_rate", 3)):
            _check(f"width JSON matches trial {k} m={m}", float(stored[k]), round(got[k], digits), 0)
        for k, suffix in (("mean_log_width", "mean_log_width"), ("mean_box_fraction", "mean_box_fraction"),
                          ("touch_bound_rate", "touch_bound_rate")):
            _check(f"width {k} m={m}", got[k], expected["width"][f"m{m}_{suffix}"], 0.006)
    _check("width replicates", width_json["replicates"], 5, 0)

    mechanism = json.loads(_require(evidence / "r07" / "mechanism" / "r07_mechanism.json").read_text(encoding="utf-8"))
    refit = mechanism["refit_summary"]
    _check("mechanism representative refits", refit["n_checked"], 17, 0)
    improved = refit.get("n_improved_gt_1e-6", refit.get("n_improved_gt_1e6"))
    if improved is None:
        raise SystemExit("FAIL mechanism refit summary has no improved-count key")
    _check("mechanism refit improvements > 1e-6", improved, 0, 0)
    _check("mechanism fully covered refits", refit["n_truth_covered_all"], 15, 0)
    _check("mechanism all refits covered flag", refit["all_truth_covered"], False, 0)
    if float(refit["max_relative_sse_improvement"]) > 1.1e-12:
        raise SystemExit(f"FAIL mechanism maximum refit improvement exceeds 1.1e-12: {refit['max_relative_sse_improvement']}")
    print(f"OK mechanism maximum refit improvement: {refit['max_relative_sse_improvement']!r} <= 1.1e-12")
    psi = mechanism["psiMin"]
    boundary = psi["boundary_lower_rate_by_truth"].get("-0.4")
    _check("mechanism psiMin boundary rate at -0.4", float(boundary), 0.209, 0.02)
    shallow = list(psi["rel_rmse_by_m_excluding_shallow"].values())
    _check("mechanism non-shallow psiMin minimum RMSE", min(shallow), 0.063, 0.01)
    _check("mechanism non-shallow psiMin maximum RMSE", max(shallow), 0.075, 0.01)
    kappa = mechanism["kappa"]
    _check("mechanism kappa high estimates", kappa["design_sc7_m40_high_est_n"], 2, 0)
    interval = kappa["design_sc7_m40_profile_interval"]
    _check("mechanism kappa profile lower", interval["low"], 0.234, 0.03)
    _check("mechanism kappa profile upper", interval["high"], 8.0, 0.02)

    box_base = evidence / "r07" / "box-relaxation"
    box = json.loads(_require(box_base / "r07_box_relaxation.json").read_text(encoding="utf-8"))
    stress = json.loads(_require(box_base / "r07_box_stress.json").read_text(encoding="utf-8"))
    coverage = pd.read_csv(_require(box_base / "r07_box_coverage_summary.csv"))
    real = pd.read_csv(_require(box_base / "r07_box_real.csv"))
    _check("box stress problems", stress["problems"], 240, 0)
    _check("box stress seed", stress["seed"], 20261229, 0)
    _check("box default stress failure rate", stress["summary"]["default"]["gap_gt_1e6"], 0.0, 1e-12)
    _check("box relaxed stress failure rate", stress["summary"]["relaxed"]["gap_gt_1e6"], 0.0542, 0.005)
    for box_name in ("default", "relaxed"):
        row_times = [row[f"{box_name}_ms"] for row in stress["rows"]]
        _check(f"box {box_name} mean time agrees with 240 trial records",
               statistics.mean(row_times), stress["summary"][box_name]["mean_ms"], 1e-12)
    _check("box coverage rows", len(coverage), 12, 0)
    _check("box default lower RMSE", float(coverage[coverage.box == "default"].rel_rmse.min()), 0.63, 0.15)
    _check("box default upper RMSE", float(coverage[coverage.box == "default"].rel_rmse.max()), 1.43, 0.25)
    _check("box relaxed lower RMSE", float(coverage[coverage.box == "relaxed"].rel_rmse.min()), 5.92, 1.0)
    _check("box relaxed upper RMSE", float(coverage[coverage.box == "relaxed"].rel_rmse.max()), 31.34, 4.0)
    _check("box real default near drc", box["real"]["default_OLS"]["n_within_1e3"], 21, 0)
    _check("box real relaxed near drc", box["real"]["relaxed_OLS"]["n_within_1e3"], 22, 0)
    _check("box real default max relative difference", box["real"]["default_OLS"]["max_rel_vs_drc"], 0.775, 0.02)
    _check("box real relaxed max relative difference", box["real"]["relaxed_OLS"]["max_rel_vs_drc"], 4.62, 0.2)
    _check("box relaxed minimum psiMin", float(real[real.box == "relaxed"].psiMin.min()), -500.0, 1e-6)
    paired = coverage.pivot(index=["m", "regime"], columns="box", values=["coverage_f", "joint_f"])
    for metric, target in (("coverage_f", 0.0015625), ("joint_f", 0.0)):
        delta = (paired[(metric, "default")] - paired[(metric, "relaxed")]).abs().max()
        _check(f"box maximum absolute change {metric}", float(delta), target, 1e-9)

    wild_base = evidence / "r07" / "wild-bootstrap"
    wild = json.loads(_require(wild_base / "r07_wild_bootstrap.json").read_text(encoding="utf-8"))
    wild_trials = pd.read_csv(_require(wild_base / "r07_wild_bootstrap_trials.csv"))
    wild_summary = pd.read_csv(_require(wild_base / "r07_wild_bootstrap_summary.csv"))
    _check("wild-bootstrap trial count", len(wild_trials), 320, 0)
    _check("wild-bootstrap simulation seed", wild["seed"], 20261226, 0)
    _check("wild-bootstrap resampling seed", wild["boot_seed"], 20261231, 0)
    _check("wild-bootstrap B", wild["B"], 19, 0)
    _check("wild-bootstrap replicates", wild["replicates"], 10, 0)
    _check("wild-bootstrap standard joint min", float(wild_summary.std_joint.min()), 0.738, 0.03)
    _check("wild-bootstrap standard joint max", float(wild_summary.std_joint.max()), 0.825, 0.03)
    _check("wild-bootstrap calibrated joint min", float(wild_summary.cal_joint.min()), 0.475, 0.03)
    _check("wild-bootstrap calibrated joint max", float(wild_summary.cal_joint.max()), 0.638, 0.03)
    _check("wild-bootstrap cost ratio min", float(wild_summary.cost_ratio.min()), 1.156, 0.003)
    _check("wild-bootstrap cost ratio max", float(wild_summary.cost_ratio.max()), 1.204, 0.003)


def _tobit_parity(evidence: Path, expected=EXPECTED):
    parity_path = _require(evidence / "real-r06" / "r06_real_parity.csv")
    summary_path = _require(evidence / "real-r06" / "r06_real_data.json")
    r07_csv = _require(evidence / "r07" / "tobit-parity" / "r07_tobit_parity.csv")
    r07_json = _require(evidence / "r07" / "tobit-parity" / "r07_tobit.json")
    d = pd.read_csv(parity_path)
    j = json.loads(summary_path.read_text(encoding="utf-8"))["summary"]["stage1_parity"]
    r07 = pd.read_csv(r07_csv)
    r07_summary = json.loads(r07_json.read_text(encoding="utf-8"))["summary"]
    x = expected["parity"]
    _check("real parity rows", len(d), x["rows"], 0)
    _check("R07 parity rows", len(r07), x["rows"], 0)
    _check("real parity comparable", _bools(d.comparable_new).sum(), x["compared"], 0)
    _check("real parity Python unbounded", (d.py_status == "unbounded").sum(), x["unbounded_python"], 0)
    _check("real parity R SE missing", ((~np.isfinite(d.r_se)) & (d.py_status != "unbounded")).sum(), x["r_returned_na"], 0)
    _check("real parity slope maximum", float(d.loc[_bools(d.comparable_new), "slope_abs_diff"].max()), x["max_slope_abs_diff"], 1e-9)
    _check("real parity SE maximum", float(d.loc[_bools(d.comparable_new), "se_rel_diff"].max()), x["max_se_rel_diff"], 1e-9)
    for key in ("compared", "unbounded_python", "max_slope_abs_diff", "max_se_rel_diff"):
        _check(f"r06/r07 parity {key}", float(j[key]), float(r07_summary[key]), 1e-9)
    _check("R07 parity exclusion count", r07_summary["skipped_r_na"], 8, 0)


def _box_constrained(evidence: Path):
    path = _require(evidence / "r07" / "box-relaxation" / "r07_box_real.csv")
    with path.open(newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["box"] == "default" and r["method"] == "OLS"]
    triggered = {r["file"]: json.loads(r["box_constrained"]) for r in rows if json.loads(r["box_constrained"])}
    expected = {"19_3_2015_WT_CX.txt": {"zMIC": "lower"},
                "19_3_2015_WT_Gen.txt": {"psiMin": "lower"}}
    if triggered != expected:
        raise SystemExit(f"FAIL box_constrained default OLS: got {triggered!r}, want {expected!r}")
    print("OK  box_constrained default OLS: 2 files (CX zMIC lower, Gen psiMin lower)")


def _archive_layout(source: Path):
    base = source / "validation" / "research_replication"
    for name in ("expanded_coverage.py", "expanded_coverage_v2.py",
                 "expanded_coverage_v3.py", "expanded_coverage_v4.py"):
        if not (base / "archive" / name).is_file():
            raise SystemExit(f"FAIL archive layout missing archive/{name}")
    if not (base / "expanded_coverage_v5.py").is_file() or not (base / "archive" / "README.md").is_file():
        raise SystemExit("FAIL archive layout missing v5 or archive/README.md")
    print("OK  archive layout: v1-v4 under archive/, v5 at top level")


def _documented_production_values(source: Path, evidence: Path):
    doc_path = _require(source / "docs" / "R07-optimization.md", "documentation file")
    doc = doc_path.read_text(encoding="utf-8")
    box = json.loads(_require(evidence / "r07" / "box-relaxation" / "r07_box_stress.json").read_text(encoding="utf-8"))
    wild = json.loads(_require(evidence / "r07" / "wild-bootstrap" / "r07_wild_bootstrap.json").read_text(encoding="utf-8"))
    box_runtime = (f"{box['summary']['default']['mean_ms']:.1f}",
                   f"{box['summary']['relaxed']['mean_ms']:.1f}")
    wild_ratio = (f"{min(row['cost_ratio'] for row in wild['summary']):.2f}–"
                  f"{max(row['cost_ratio'] for row in wild['summary']):.2f}")
    for needle in ("0.9488", "0.9510", "0.9484", "0.9462", "0.9423", "0.213", "0.841–0.897",
                   *box_runtime, wild_ratio):
        if needle not in doc:
            raise SystemExit(f"FAIL [doc-only] R07 record missing {needle}")
        print(f"OK [doc-only] R07 record contains {needle}")


def _paper_hygiene(paper: Path):
    main_typ = _require(paper / "main.typ", "manuscript file")
    src = paper / "src"
    if not src.is_dir():
        raise FileNotFoundError(f"missing required manuscript source directory: {src}")
    sources = sorted(src.glob("*.typ"))
    if not sources:
        raise FileNotFoundError(f"missing required manuscript source files: {src}/*.typ")
    banned = ["The analyses were preregistered", "acceptance ledger", "Antunes-derived", "independent Python validation program",
              "After correcting a degrees-of-freedom error", "All 988 Node and 229 Python tests",
              "public ledger", "27-row acceptance ledger", "1.349e-7", "2.982e-7", "TO BE ADDED"]
    for path in sources + [main_typ]:
        text = path.read_text(encoding="utf-8")
        for needle in banned:
            if needle in text:
                print(f"FAIL {path.name} contains banned text: {needle}")
                raise SystemExit(1)
    print("OK  paper source has no retired claims or submission placeholders")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2],
                    help="workspace containing evidence/ and paper/ (default: parent of the repository)")
    ap.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1],
                    help="repository root holding docs/ and validation/ (default: this repository)")
    ap.add_argument(
        "--self-check",
        action="store_true",
        help="run repository-side checks (thresholds, archive layout, paper hygiene) without the R07 evidence package",
    )
    args = ap.parse_args(argv)
    root = args.root.resolve()
    evidence = root / "evidence"
    paper = root / "paper"
    source = args.source_root.resolve()
    if args.self_check:
        try:
            _thresholds()
            _archive_layout(source)
            _paper_hygiene(source / "paper")
        except FileNotFoundError as exc:
            print(f"ERROR {exc}", file=sys.stderr)
            return 1
        print("paper_number_check self-check passed: thresholds, archive layout, paper hygiene")
        return 0
    try:
        _thresholds()
        _bound_counts(evidence)
        _interval_log_widths(evidence)
        _production_aligned(evidence)
        _tobit_lod(evidence)
        _width_mechanism_box_boot(evidence)
        _tobit_parity(evidence)
        _box_constrained(evidence)
        _archive_layout(source)
        _documented_production_values(source, evidence)
        _paper_hygiene(paper)
    except FileNotFoundError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1
    print("all manuscript number checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
