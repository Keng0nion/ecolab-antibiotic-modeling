"""R24 tests for the remaining R07 diagnostics and real-data scripts.

Covers r07_wild_hc2_diagnostic, r07_pd_extra_check, foerster_raw_check and
real_stage1_sensitivity with synthetic small inputs and monkeypatched engine calls.
No implementation code is changed.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys

import numpy as np
import pytest

from validation.models import two_stage_regoes as ts
from validation.research_replication import foerster_raw_check as frc
from validation.research_replication import r07_pd_extra_check as pdx
from validation.research_replication import r07_wild_hc2_diagnostic as hc2
from validation.research_replication import real_stage1_sensitivity as rss


def _groups(n=21):
    return [{
        "group": f"g{i}", "concentration": 0.03 * (1.2 ** i), "slope": 0.1 + 0.01 * i,
        "variance": 0.01 + 0.001 * i, "df": 3, "sxx": 1.0,
        "lag1_autocorrelation": 0.1, "durbin_watson": 2.0, "curvature_p": 0.5,
        "hc3_ratio": 1.0, "repeated_minimum": False,
    } for i in range(n)]


# ---------------------------------------------------------------------------
# r07_wild_hc2_diagnostic
# ---------------------------------------------------------------------------
def test_r24_hc2_multiplier_boot_and_run(monkeypatch, tmp_path):
    rng = np.random.default_rng(0)
    values = hc2.two_point_multiplier(rng, 1000, hc2.MAMMEN_R)
    assert set(np.unique(values)) <= {(1 - hc2.MAMMEN_R) / 2, (1 + hc2.MAMMEN_R) / 2}
    assert abs(values.mean()) < 0.1

    c = np.array([0.03, 0.1, 0.3, 1.0, 3.0, 10.0])
    y = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
    w = np.ones(len(c))
    z = np.log([0.4, 1.2, 1.4, 1.0])

    class Result:
        x = z

    monkeypatch.setattr(hc2, "_fit_full", lambda c, yb, w, starts: (1.0, Result()))
    monkeypatch.setattr(hc2, "_restricted_fit", lambda c, yb, w, j, q, start: (1.5, None, True))
    for kind in ("rademacher-hc2", "mammen-hc2"):
        F = hc2.boot(c, y, w, z, 1.0, np.random.default_rng(1), kind)
        assert F.shape == (4,)
        assert np.all(np.isfinite(F))

    monkeypatch.setattr(hc2, "_fit_full", lambda c, yb, w, starts: None)
    assert hc2.boot(c, y, w, z, 1.0, np.random.default_rng(1), "rademacher-hc2") is None
    monkeypatch.setattr(hc2, "_fit_full", lambda c, yb, w, starts: (1e-30, Result()))
    assert hc2.boot(c, y, w, z, 1.0, np.random.default_rng(1), "rademacher-hc2") is None
    monkeypatch.setattr(hc2, "_fit_full", lambda c, yb, w, starts: (1.0, Result()))
    monkeypatch.setattr(hc2, "_restricted_fit", lambda c, yb, w, j, q, start: (1.5, None, False))
    F = hc2.boot(c, y, w, z, 1.0, np.random.default_rng(1), "rademacher-hc2")
    assert np.all(np.isinf(F))

    truth = np.array([0.4, -1.2, 1.4, 1.0])
    z_true = np.log(np.abs(truth))
    monkeypatch.setattr(hc2, "simulate", lambda s, m, regime, rep: ([], truth, z_true, {}))
    monkeypatch.setattr(hc2, "stage_one", lambda rows: _groups())
    monkeypatch.setattr(hc2, "_adaptive_eb_full", lambda g, robust=True: (
        np.ones(len(g)), 0.0, 5.0, 0.1, {"robust_used": True},
    ))
    monkeypatch.setattr(hc2, "fit_two_stage", lambda c, y, w: {
        "z": np.log(np.abs(truth)), "sse": 1.0, "success": True,
    })
    monkeypatch.setattr(hc2, "profile_f_statistics", lambda c, y, w, z, sse, z0: (
        np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, True, True])
    ))
    monkeypatch.setattr(hc2, "boot", lambda c, y, w, z, sse, rng, kind: np.array([1.0, 1.0, 1.0, 1.0]))
    out = tmp_path / "out"
    rows = hc2.run(out)
    assert len(rows) == 2 * 2 * 2 * 10 * 2
    assert (out / "r07_wild_hc2_diagnostic.csv").exists()
    payload = json.loads((out / "r07_wild_hc2_diagnostic.json").read_text(encoding="utf-8"))
    assert payload["rows"] == len(rows)
    assert payload["B"] == 99

    monkeypatch.setattr(hc2, "run", lambda out=None: [])
    monkeypatch.setattr(sys, "argv", ["r07_wild_hc2_diagnostic.py", "--out", str(tmp_path)])
    hc2.main()


# ---------------------------------------------------------------------------
# r07_pd_extra_check
# ---------------------------------------------------------------------------
def test_r24_pd_extra_helpers_and_main(monkeypatch, tmp_path):
    sample = tmp_path / "sample.txt"
    sample.write_text("hello", encoding="utf-8")
    assert pdx.sha256(sample) == hashlib.sha256(b"hello").hexdigest()

    tsv = tmp_path / "data.txt"
    tsv.write_text(
        "antibiotic.conc\thours\tcount\tdilution\n"
        "1\t0\t10\t100\n"
        "1\t1\t0\t100\n"
        "1\t7\t5\t100\n",
        encoding="utf-8",
    )
    parsed = pdx.parse_timekill(tsv)
    assert len(parsed) == 3
    assert parsed[0]["antibiotic.conc"] == "1"

    monkeypatch.setattr(pdx, "tobit_slope", lambda t, y, cens: {
        "n": len(t), "n_censored": sum(cens), "status": "bounded", "slope": 0.5, "se": 0.1,
    })

    def fake_analyze(groups, method):
        return {
            "status": "GRID_CONSISTENT",
            "parameters": {"psiMax": 0.4, "psiMin": -0.5, "kappa": 1.0, "zMIC": 2.0},
            "boundary": {name: False for name in ts.NAMES},
            "box_constrained": {},
            "sse": 0.1,
        }

    monkeypatch.setattr(pdx, "_analyze_groups", fake_analyze)
    fit = pdx.fit_timekill(tsv)
    assert fit["n_rows"] == 3
    assert fit["n_doses"] == 1
    assert fit["fits"]["OLS"]["status"] == "GRID_CONSISTENT"
    assert len(fit["slopes"]) == 1

    pd_root = tmp_path / "pd"
    (pd_root / "Figure4" / "Figure4B" / "data").mkdir(parents=True)
    cx2 = pd_root / "Figure4" / "Figure4B" / "data" / "22_3_2015_WT_CX2.txt"
    cx2.write_text("antibiotic.conc\thours\tcount\tdilution\n1\t0\t10\t100\n", encoding="utf-8")
    (pd_root / "other.txt").write_text("x", encoding="utf-8")

    dataset = tmp_path / "dataset"
    (dataset / "raw").mkdir(parents=True)
    (dataset / "raw" / "v1.txt").write_text("x", encoding="utf-8")
    (dataset / "checksums.json").write_text("{}", encoding="utf-8")
    with (dataset / "stage1-slopes-r.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "dose", "slope", "se", "n"])
        writer.writeheader()
        for fn in ("19_3_2015_WT_CX.txt", "22_3_2015_WT_CX.txt"):
            writer.writerow({"file": fn, "dose": 1.0, "slope": 0.5, "se": 0.1, "n": 5})
    with (dataset / "drc-parameters-r.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "ok", "kappa", "psiMax", "psiMin", "zMIC"])
        writer.writeheader()
        for fn in ("19_3_2015_WT_CX.txt", "22_3_2015_WT_CX.txt"):
            writer.writerow({"file": fn, "ok": "TRUE", "kappa": 1.0, "psiMax": 0.4,
                             "psiMin": -0.5, "zMIC": 2.0})

    monkeypatch.setattr(pdx, "fit_timekill", lambda path: {
        "n_rows": 1, "doses": [1.0], "n_doses": 1, "n_censored": 0, "slopes": [],
        "fits": {"OLS": {"parameters": {"psiMax": 0.4, "psiMin": -0.5, "kappa": 1.0, "zMIC": 2.0}}},
    })
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "r07_pd_extra_check.py", "--pd", str(pd_root), "--dataset", str(dataset), "--out", str(out),
    ])
    pdx.main()
    payload = json.loads((out / "r07_pd_extra_check.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.research.r07_pd_extra_check"
    assert payload["n_pd_txt"] == 2
    assert payload["n_identical_to_v1"] == 1
    assert payload["cx2_fit"]["doses"] == [1.0]
    assert set(payload["v1_cx_comparison"]) == {"19_3_2015_WT_CX.txt", "22_3_2015_WT_CX.txt"}


# ---------------------------------------------------------------------------
# foerster_raw_check
# ---------------------------------------------------------------------------
def test_r24_foerster_tobit_and_main(monkeypatch, tmp_path):
    def fake_minimize(fun, x0, method=None, options=None):
        fun(x0)
        return type("Result", (), {"x": [x0[0], 0.5, x0[2]], "success": True})()

    monkeypatch.setattr(frc, "minimize", fake_minimize)
    x = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([math.log(1000.0), math.log(500.0), math.log(100.0), math.log(100.0)])
    slope, ok = frc.tobit_slope(x, y)
    assert slope == 0.5
    assert ok is True

    here = tmp_path / "here"
    here.mkdir()
    groups = ["F:WT", "F:WHOG", "F:WHOK", "F:WHOL", "F:WHOM", "F:WHON"]
    with (here / "inputs.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["group", "concentration", "rate"])
        writer.writeheader()
        for group in groups:
            writer.writerow({"group": group, "concentration": 1.0, "rate": 0.5})
            writer.writerow({"group": group, "concentration": 0.15625, "rate": 0.5})
    monkeypatch.setattr(frc, "HERE", here)

    pd_root = tmp_path / "pd"
    rels = [
        "Table1/data/19_3_2015_WT_CIP.txt", "Table1/data/22_3_2015_WT_CIP.txt",
        "Figure2/data/WHOG_CIP.txt", "Figure2/data/WHOK_CIP.txt",
        "Figure2/data/WHOL_CIP.txt", "Figure2/data/WHOM_CIP.txt", "Figure2/data/WHON_CIP.txt",
    ]
    for rel in rels:
        path = pd_root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    monkeypatch.setattr(frc, "slopes_for_file", lambda path: {
        1.0: {"n": 4, "censored": 0, "tobit_slope": 0.5, "tobit_ok": True, "ols_slope": 0.5},
        0.15625: {"n": 4, "censored": 0, "tobit_slope": 0.5, "tobit_ok": True, "ols_slope": 0.5},
    })
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "foerster_raw_check.py", "--pd-root", str(pd_root), "--out", str(out),
    ])
    frc.main()
    payload = json.loads((out / "foerster_raw_check.json").read_text(encoding="utf-8"))
    assert set(payload["comparison"]) == set(groups)
    assert payload["comparison"]["F:WT"]["max_abs_diff"] == 0.0
    assert "Table1/data/19_3_2015_WT_CIP.txt" in payload["wt_0_15625"]


# ---------------------------------------------------------------------------
# real_stage1_sensitivity
# ---------------------------------------------------------------------------
def test_r24_real_stage1_load_and_compare(monkeypatch, tmp_path):
    observations = tmp_path / "observations.csv"
    with observations.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["curveLabel", "timeHours", "value", "conditionId", "role"])
        writer.writeheader()
        for t in range(6):
            writer.writerow({"curveLabel": "C1", "timeHours": t, "value": 10 ** (0.2 * t),
                             "conditionId": "cond1", "role": "train"})
            writer.writerow({"curveLabel": "C2", "timeHours": t, "value": 2 * 10 ** (0.1 * t),
                             "conditionId": "cond1", "role": "dev"})
    curves = rss.load_curves(observations)
    assert set(curves) == {"C1", "C2"}
    assert curves["C1"][0][0] == 0.0
    assert curves["C1"][-1][0] == 5.0

    reference = tmp_path / "reference.csv"
    with reference.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["curve", "n", "t0", "t1", "slope", "variance"])
        writer.writeheader()
        writer.writerow({"curve": "C1", "n": 6, "t0": 0.0, "t1": 5.0, "slope": 0.2, "variance": 0.01})
        writer.writerow({"curve": "C2", "n": 6, "t0": 0.0, "t1": 5.0, "slope": 0.5, "variance": 0.01})
    monkeypatch.setattr(rss, "REFERENCE_CURVES", reference)
    rows = [
        {"curve": "C1", "n": 6, "t0": 0.0, "t1": 5.0, "slope": 0.2, "variance": 0.01},
        {"curve": "C2", "n": 6, "t0": 0.0, "t1": 5.0, "slope": 0.1, "variance": 0.01},
    ]
    comparison = rss.compare_with_reference(rows)
    assert comparison["reference_curves"] == 2
    assert comparison["exact"] == 1
    assert len(comparison["mismatched"]) == 1
    assert comparison["missing_in_rebuild"] == []

    monkeypatch.setattr(rss, "REFERENCE_CURVES", tmp_path / "missing.csv")
    assert rss.compare_with_reference(rows) is None


def test_r24_real_stage1_main(monkeypatch, tmp_path):
    observations = tmp_path / "observations.csv"
    with observations.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["curveLabel", "timeHours", "value", "conditionId", "role"])
        writer.writeheader()
        for t in range(6):
            writer.writerow({"curveLabel": "C1", "timeHours": t, "value": 10 ** (0.2 * t),
                             "conditionId": "cond1", "role": "train"})
            writer.writerow({"curveLabel": "C2", "timeHours": t, "value": 2 * 10 ** (0.1 * t),
                             "conditionId": "cond1", "role": "dev"})
        for t in range(3):
            writer.writerow({"curveLabel": "C3", "timeHours": t, "value": 10 ** (0.2 * t),
                             "conditionId": "cond1", "role": "dev"})
        for t in range(6):
            writer.writerow({"curveLabel": "C4", "timeHours": t, "value": 0.0,
                             "conditionId": "cond1", "role": "dev"})
    reference = tmp_path / "reference.csv"
    with reference.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["curve", "n", "t0", "t1", "slope", "variance"])
        writer.writeheader()
        writer.writerow({"curve": "C1", "n": 6, "t0": 0.0, "t1": 5.0, "slope": 0.2, "variance": 0.01})
        writer.writerow({"curve": "C5", "n": 6, "t0": 0.0, "t1": 5.0, "slope": 0.2, "variance": 0.01})
    out = tmp_path / "out"
    monkeypatch.setattr(rss, "OBSERVATIONS", observations)
    monkeypatch.setattr(rss, "REFERENCE_CURVES", reference)
    monkeypatch.setattr(rss, "OUT", out)
    monkeypatch.setattr(sys, "argv", [
        "real_stage1_sensitivity.py", "--thresholds", "0.99", "0.995",
    ])
    rss.main()
    assert (out / "b2_stage1_thresholds.csv").exists()
    assert (out / "b2_stage1_curves_099.csv").exists()
    assert (out / "b2_stage1_curves_0995.csv").exists()
    payload = json.loads((out / "b2_stage1_summary.json").read_text(encoding="utf-8"))
    assert payload["results"]["0.99"]["summary"]["curves_used"] == 2
    assert payload["results"]["0.99"]["summary"]["curves_dropped"] == 2
    assert payload["agreement_at_threshold_0_995"]["reference_curves"] == 2
    assert payload["agreement_at_threshold_0_995"]["exact"] == 1
