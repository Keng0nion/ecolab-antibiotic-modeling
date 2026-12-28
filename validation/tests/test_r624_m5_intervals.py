"""Tests for the opt-in profile-F interval recording in r07_tobit_lod.py."""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from validation.models.two_stage_regoes import H, L, NAMES
from validation.research_replication.r07_tobit_lod import (
    _empty_interval_fields, _invalid_row, _summary_rows, _tasks, trial,
)


def test_include_intervals_trial_fields_and_default_unchanged():
    base = trial((0, 12, 0, ("adaptive-eb",), False))
    assert len(base) == 1
    assert not any(k.startswith("ci_") for k in base[0])

    task = (0, 12, 0, ("adaptive-eb",), False, "observed", "none",
            1e-4, 0.8, 1e-4, True)
    rows = trial(task)
    assert len(rows) == 1
    r = rows[0]
    if r["valid"]:
        for j, name in enumerate(NAMES):
            assert r[f"ci_ok_{name}"] is True
            lo = r[f"ci_low_log_{name}"]
            hi = r[f"ci_high_log_{name}"]
            assert L[j] - 1e-8 <= lo <= hi <= H[j] + 1e-8
            assert r[f"ci_width_log_{name}"] == hi - lo
            assert r[f"ci_at_bound_{name}"] == (
                r[f"ci_low_at_bound_{name}"] or r[f"ci_high_at_bound_{name}"])
            assert r[f"ci_low_{name}"] <= r[f"ci_high_{name}"]
        assert r["ci_any_at_bound"] == any(r[f"ci_at_bound_{n}"] for n in NAMES)
        assert r["ci_n_at_bound"] == sum(r[f"ci_at_bound_{n}"] for n in NAMES)
        assert r["ci_all_ok"] is True
        assert r["ci_n_failed"] == 0

    fields = _empty_interval_fields()
    assert "ci_ok_psiMax" in fields and "ci_any_at_bound" in fields
    invalid = _invalid_row(0, 5, 0, "adaptive-eb", "too_few_groups", 1, 3, False,
                           include_intervals=True)
    assert invalid["valid"] is False
    assert "ci_ok_psiMax" in invalid and invalid["ci_all_ok"] is False


def test_tasks_include_intervals():
    t0 = _tasks(1, 700, ("adaptive-eb",), False)
    assert len(t0) == 40
    assert all(len(t) == 5 for t in t0)
    t1 = _tasks(1, 700, ("adaptive-eb",), False, include_intervals=True)
    assert len(t1) == 40
    assert all(len(t) == 11 and t[10] is True for t in t1)
    t2 = _tasks(1, 700, ("adaptive-eb",), False, tobit_guard="drop_high_cens",
                max_censored_fraction=0.75, include_intervals=True)
    assert len(t2) == 40
    assert all(len(t) == 11 and t[6] == "drop_high_cens" and t[8] == 0.75
               and t[10] is True for t in t2)


def test_summary_include_intervals_columns():
    task = (0, 12, 0, ("adaptive-eb",), True, "observed", "none",
            1e-4, 0.8, 1e-4, True)
    d = pd.DataFrame(trial(task))
    s = _summary_rows(d, True, True)[0]
    for key in ("interval_boundary_rate", "interval_any_boundary_rate",
                "median_log_width", "nonboundary_coverage",
                "boundary_interval_coverage"):
        assert key in s
    default_cols = ["m", "method", "n_total", "n_valid", "valid_rate", "coverage_f",
                    "coverage_mhk", "joint_f", "boundary_rate", "rel_rmse",
                    "mean_dropped_groups"]
    assert list(_summary_rows(d, False, False)[0]) == default_cols


def test_cli_include_intervals_payload(monkeypatch, tmp_path):
    import validation.research_replication.r07_tobit_lod as lod

    def fake_trial(task, *args, **kwargs):
        row = dict(scenario=1, m=5, replicate=0, method="adaptive-eb", valid=True,
                   reason="", dropped_groups=0, n_groups=10, coverage_f=1.0,
                   coverage_mhk=1.0, joint_f=1.0, boundary=0.0, rel_rmse=0.0)
        row.update(_empty_interval_fields())
        for name in NAMES:
            row[f"ci_ok_{name}"] = True
            row[f"ci_width_log_{name}"] = 1.0
            row[f"ci_low_log_{name}"] = -1.0
            row[f"ci_high_log_{name}"] = 0.0
            row[f"ci_low_{name}"] = 0.1
            row[f"ci_high_{name}"] = 1.0
        row["ci_all_ok"] = True
        row["ci_n_failed"] = 0
        return [row]

    monkeypatch.setattr(lod, "trial", fake_trial)
    out1 = tmp_path / "default"
    monkeypatch.setattr(sys, "argv", [
        "r07_tobit_lod.py", "--replicates", "1", "--workers", "1",
        "--methods", "adaptive-eb", "--out", str(out1)])
    lod.main()
    p1 = json.loads((out1 / "r07_tobit_lod.json").read_text())
    assert "include_intervals" not in p1

    out2 = tmp_path / "intervals"
    monkeypatch.setattr(sys, "argv", [
        "r07_tobit_lod.py", "--replicates", "1", "--workers", "1",
        "--methods", "adaptive-eb", "--include-intervals", "--out", str(out2)])
    lod.main()
    p2 = json.loads((out2 / "r07_tobit_lod.json").read_text())
    assert p2["include_intervals"] is True
    s = pd.read_csv(out2 / "r07_tobit_lod_summary.csv")
    assert "interval_boundary_rate" in s.columns
    assert "nonboundary_coverage" in s.columns
