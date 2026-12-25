"""Cross-platform regression for the Tobit singular-information boundary (R13)."""
from __future__ import annotations

import numpy as np

from validation.models.two_stage_regoes import analyze, predict_params, tobit_slope


def _rows():
    truth = np.log([4.0, 0.05, 6.0, 1.5])
    concentrations = np.geomspace(0.05, 8.0, 6)
    rng = np.random.default_rng(41)
    rows = []
    for group, concentration in enumerate(concentrations):
        slope = float(predict_params(np.array([concentration]), truth)[0])
        for time_h in [0.0, 1.0, 2.0, 3.0]:
            y = 2.0 + slope * float(time_h) + rng.normal(0.0, 0.06)
            rows.append(
                {
                    "group": str(group),
                    "concentration_mg_l": repr(float(concentration)),
                    "time_h": repr(float(time_h)),
                    "log10_cfu_ml": repr(float(y)),
                    "censoring": "left" if (int(group) % 3 == 0 and time_h >= 2.0) else "none",
                }
            )
    return rows


def test_tobit_slope_singular_information_falls_back_to_pinv():
    rows = _rows()
    group3 = [row for row in rows if row["group"] == "3"]
    t = np.array([float(row["time_h"]) for row in group3])
    y = np.array([float(row["log10_cfu_ml"]) for row in group3])
    cens = np.array([row["censoring"] == "left" for row in group3])
    fit = tobit_slope(t, y, cens)
    assert fit["status"] == "tobit"
    assert fit["se"] is not None
    assert np.isfinite(fit["se"]) and fit["se"] > 0


def test_analyze_tobit_singular_group_is_usable():
    rows = _rows()
    result = analyze(rows, method="OLS", censoring="tobit", seed=11, grid=5, max_restart=0)
    assert result["stage_one_censoring"] == "tobit"
    assert len(result["groups"]) == 6
    group3 = next(group for group in result["groups"] if group["group"] == "3")
    assert group3["status"] == "tobit"
