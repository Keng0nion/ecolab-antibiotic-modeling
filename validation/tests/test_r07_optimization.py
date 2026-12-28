"""Tests for R07: box-constraint flag, optional Tobit stage one, archive layout."""
import csv
import json
import math
from pathlib import Path

import numpy as np
import pytest

from validation.models.two_stage_regoes import (
    NAMES, _analyze_groups, analyze, stage_one, tobit_slope,
)
from validation.research_replication.r06_real_data import groups_from_table
from validation.tests._tol import CLOSED_FORM

DATASETS = Path(__file__).parents[1] / "datasets"
FOERSTER = DATASETS / "foerster-2016-timekill-v1"


def _rows(name):
    with (DATASETS / name).open() as f:
        return list(csv.DictReader(f))


def _foerster_ols(file):
    slopes = list(csv.DictReader((FOERSTER / "stage1-slopes-r.csv").open()))
    tab = [dict(dose=float(r["dose"]), slope=float(r["slope"]),
                se=(float(r["se"]) if r["se"] not in ("NA", "") else float("nan")), n=int(r["n"]))
           for r in slopes if r["file"] == file and r["slope"] not in ("NA", "")]
    return _analyze_groups(groups_from_table(tab, require_se=False), "OLS")


def _traj(group, conc, t, y, censoring="none"):
    return [dict(group=str(group), concentration_mg_l=repr(float(conc)), time_h=repr(float(tk)),
                 log10_cfu_ml=repr(float(yk)), censoring=censoring) for tk, yk in zip(t, y)]


# --------------------------------------------------------------------------- #
# C1/C2: box_constrained flag
# --------------------------------------------------------------------------- #

def test_unconstrained_fixture_has_no_box_constrained_key():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    assert "box_constrained" not in r
    assert not any(r["boundary"].values())
    json.dumps(r, allow_nan=False)


def test_foerster_two_boundary_files_trigger_box_constrained():
    cx = _foerster_ols("19_3_2015_WT_CX.txt")
    assert cx["box_constrained"] == {"zMIC": "lower"}
    assert cx["boundary"]["zMIC"] is True
    gen = _foerster_ols("19_3_2015_WT_Gen.txt")
    assert gen["box_constrained"] == {"psiMin": "lower"}
    assert gen["boundary"]["psiMin"] is True


def test_other_21_foerster_files_do_not_trigger_box_constrained():
    slopes = list(csv.DictReader((FOERSTER / "stage1-slopes-r.csv").open()))
    files = sorted({r["file"] for r in slopes})
    triggered = []
    for fn in files:
        r = _foerster_ols(fn)
        if r.get("box_constrained"):
            triggered.append((fn, r["box_constrained"]))
    assert len(files) == 23
    assert triggered == [("19_3_2015_WT_CX.txt", {"zMIC": "lower"}),
                         ("19_3_2015_WT_Gen.txt", {"psiMin": "lower"})]


# --------------------------------------------------------------------------- #
# D1: default path unchanged / optional Tobit path
# --------------------------------------------------------------------------- #

def test_default_stage_one_has_no_tobit_keys_and_ols_path_identical():
    rows = _rows("r02_synthetic.csv")
    g = stage_one(rows)
    assert all("n_censored" not in x and "status" not in x for x in g)
    a = analyze(rows, "OLS")
    b = analyze(rows, "OLS", censoring="ols")
    assert a == b
    assert "stage_one_censoring" not in a


def test_tobit_optional_path_on_synthetic_censored_rows():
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
                             censoring=("left" if yk <= 2.0 else "none"), censored=(1 if yk <= 2.0 else 0)))
    # default path rejects censored rows
    with pytest.raises(ValueError, match="Only uncensored"):
        stage_one(rows)
    g_tobit = stage_one(rows, censoring="tobit")
    assert len(g_tobit) == 6
    assert all(x["status"] in ("tobit", "tobit_maxiter", "ols") for x in g_tobit)
    assert all(x["variance"] > 0 and np.isfinite(x["slope"]) for x in g_tobit)
    # direct tobit_slope agrees with the stage-one table on a censored group
    r0 = [r for r in rows if r["group"] == "1"]
    direct = tobit_slope([float(r["time_h"]) for r in r0], [float(r["log10_cfu_ml"]) for r in r0],
                         [r["censored"] == 1 for r in r0])
    assert direct["slope"] == pytest.approx(g_tobit[1]["slope"], rel=CLOSED_FORM)
    assert direct["se"] ** 2 == pytest.approx(g_tobit[1]["variance"], rel=CLOSED_FORM)
    res = analyze(rows, "adaptive-eb", censoring="tobit")
    assert res["status"] == "GRID_CONSISTENT"
    assert res["stage_one_censoring"] == "tobit"
    assert "Tobit censored normal likelihood" in res["limitations"]
    assert "Independent uncensored linear" not in res["limitations"]
    ols_res = analyze([r for r in rows if r["censoring"] == "none"], "OLS")
    assert "Independent uncensored linear" in ols_res["limitations"]


def test_exact_fit_has_a_separate_status_and_serialises():
    from validation.models.two_stage_regoes import predict_params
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
    res = analyze(rows, "OLS")
    assert res["status"] in ("EXACT_FIT", "GRID_CONSISTENT")
    assert res["status"] != "NOT_ASSESSED"
    json.dumps(res, allow_nan=False)


# --------------------------------------------------------------------------- #
# D3/D4: R censReg parity and all-censored handling
# --------------------------------------------------------------------------- #

def test_tobit_slopes_match_r_censreg_to_1e6():
    from validation.research_replication.r07_tobit import rows_for_file
    from validation.research_replication.r06_real_data import load_observations, paper_stage_rows
    obs = load_observations(FOERSTER)
    ref = {(r["file"], float(r["dose"])): r for r in csv.DictReader((FOERSTER / "stage1-slopes-r.csv").open())}
    checked = 0
    for fn in ("19_3_2015_WT_Spec.txt", "22_3_2015_WT_AZ.txt", "22_3_2015_WT_CIP.txt", "19_3_2015_WT_Pen.txt"):
        for dose, pts in paper_stage_rows(obs, fn).items():
            r = ref[(fn, float(dose))]
            if r["slope"] == "NA" or r["se"] == "NA":
                continue
            out = tobit_slope([p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts])
            assert out["status"] in ("tobit", "tobit_maxiter", "ols")
            assert abs(out["slope"] - float(r["slope"])) < 1e-6
            assert abs(out["se"] - float(r["se"])) / float(r["se"]) < 1e-6
            checked += 1
    assert checked >= 20


def test_all_censored_group_is_flagged_and_raises_actionable_error():
    t = np.linspace(0, 6, 7)
    y = np.r_[5.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0]
    out = tobit_slope(t, y, np.r_[False, True, True, True, True, True, True])
    assert out["status"] == "unbounded" and out["slope"] is None and out["se"] is None
    rows = []
    for g, conc in enumerate([0.0, 0.05, 0.2, 0.8, 3.0, 12.0]):
        yy = y if g == 1 else np.linspace(5.0, 4.0, 7)
        for k, (tk, yk) in enumerate(zip(t, yy)):
            rows.append(dict(group=str(g), concentration_mg_l=repr(float(conc)),
                             time_h=repr(float(tk)), log10_cfu_ml=repr(float(yk)),
                             censoring=("left" if g == 1 and k > 0 else "none")))
    with pytest.raises(ValueError, match="no finite Tobit MLE"):
        stage_one(rows, censoring="tobit")
    kept = stage_one(rows, censoring="tobit", on_unbounded="drop")
    assert len(kept) == 5


def test_tobit_lod_simulate_trial_runs():
    from validation.research_replication.r07_tobit_lod import trial
    res = trial((0, 12, 0))
    assert len(res) == 5
    assert any(r["valid"] for r in res)


# --------------------------------------------------------------------------- #
# A4: archive layout
# --------------------------------------------------------------------------- #

def test_expanded_coverage_archive_layout():
    base = Path(__file__).parents[1] / "research_replication"
    for name in ("expanded_coverage.py", "expanded_coverage_v2.py", "expanded_coverage_v3.py", "expanded_coverage_v4.py"):
        assert (base / "archive" / name).is_file()
    assert (base / "expanded_coverage_v5.py").is_file()
    assert (base / "archive" / "README.md").is_file()
