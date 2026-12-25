"""R32 coverage tests for six validation/accuracy scripts.

Covers builtin_generalisation, ridge_profile, peak_decline, inventory_rounds,
od_range_check and shared_n0_rng with small synthetic inputs, fixed seeds,
tmp_path and monkeypatch. No implementation code is changed.
"""

from __future__ import annotations

import json
import random
import sys

import pytest

from validation.accuracy import builtin_generalisation as bg
from validation.accuracy import inventory_rounds as ir
from validation.accuracy import od_range_check as orc
from validation.accuracy import peak_decline as pd
from validation.accuracy import ridge_profile as rp
from validation.accuracy import shared_n0_rng as snr


# ---------------------------------------------------------------------------
# builtin_generalisation
# ---------------------------------------------------------------------------
def test_r32_builtin_load_units_rounds_duplicates_and_missing_unit(tmp_path):
    path = tmp_path / "units.json"
    document = {
        "observations": [
            {"roundId": "Round01", "independentUnitId": "Curve00025|Round01", "timeHours": 0, "value": 0.1},
            {"roundId": "Round01", "independentUnitId": "Curve00025|Round01", "timeHours": 0, "value": 0.2},
            {"roundId": "Round01", "independentUnitId": "Curve00025|Round01", "timeHours": 1, "value": 0.3},
            {"independentUnitId": "Curve00026|Round01", "timeHours": 0, "value": 0.4},
            {"roundId": None, "independentUnitId": "Curve00027|Round01", "timeHours": 0, "value": 0.5},
        ]
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    units = bg.load_units(path)
    assert set(units) == {
        ("Round01", "Curve00025|Round01"),
        ("single", "Curve00026|Round01"),
        (None, "Curve00027|Round01"),
    }
    assert units[("Round01", "Curve00025|Round01")] == {0.0: 0.2, 1.0: 0.3}
    assert units[("single", "Curve00026|Round01")] == {0.0: 0.4}
    assert units[(None, "Curve00027|Round01")] == {0.0: 0.5}
    assert all(isinstance(time, float) for series in units.values() for time in series)

    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({"observations": [{"roundId": "Round01", "timeHours": 0, "value": 0.1}]}),
        encoding="utf-8",
    )
    with pytest.raises(KeyError):
        bg.load_units(bad)


def test_r32_builtin_blocks_scores_and_ratios(monkeypatch):
    def series(value, points=4):
        return {float(time): value + 0.05 * time for time in range(points)}

    builtin_units = {}
    for number in range(25, 33):
        builtin_units[("single", f"Curve{number:05d}|Round01_{number:04d}")] = series(0.1 + 0.01 * number)
    for number in range(33, 37):
        builtin_units[("single", f"Curve{number:05d}|Round01_{number:04d}")] = series(
            0.1 + 0.01 * number + 0.02
        )

    big_units = {
        ("Round01", "Curve00001|Round01"): series(0.13, 44),
        ("Round02", "Curve00002|Round02"): series(0.15, 44),
        ("Round01", "Curve00003|Round01"): {0.0: 0.14, 1.0: 0.19, 2.0: 0.24},
        ("Round01", "Curve00025|Round01"): series(0.2, 44),
    }

    def fake_load_units(path):
        if path == bg.BUILTIN:
            return builtin_units
        return big_units

    monkeypatch.setattr(bg, "load_units", fake_load_units)
    block = bg.builtin_block()
    assert block["trainingCurves"] == 8
    assert block["developmentCurves"] == 4
    assert block["sameConditionComplete"]["curves"] == 2
    assert block["sameConditionComplete"]["points"] == 8
    assert block["sameConditionGapped"]["curves"] == 1
    assert block["sameConditionGapped"]["points"] == 3
    assert set(block["sameConditionByRound"]) == {"Round01", "Round02"}
    assert block["sameConditionByRound"]["Round01"]["curves"] == 1
    assert block["sameConditionByRound"]["Round02"]["curves"] == 1
    assert block["ratios"]["macro"] == pytest.approx(
        block["sameConditionComplete"]["macroRmse"] / block["development"]["macroRmse"]
    )
    assert block["ratios"]["pooled"] == pytest.approx(
        block["sameConditionComplete"]["pooledRmse"] / block["development"]["pooledRmse"]
    )
    assert block["ratios"]["macro"] > 0.0
    assert block["ratios"]["pooled"] > 0.0
    assert block["selectionEffect"]["macroDifference"] == pytest.approx(
        block["sameConditionGapped"]["macroRmse"] - block["sameConditionComplete"]["macroRmse"]
    )
    assert block["selectionEffect"]["pooledDifference"] == pytest.approx(
        block["sameConditionGapped"]["pooledRmse"] - block["sameConditionComplete"]["pooledRmse"]
    )
    assert "selection effect" in block["selectionEffect"]["note"]


def test_r32_builtin_cond00007_block_and_empty_others(monkeypatch):
    def series(value, points=4):
        return {float(time): value + 0.05 * time for time in range(points)}

    cond_units = {}
    for number in range(73, 81):
        cond_units[("Round01", f"Curve{number:05d}|Round01")] = series(0.1 + 0.01 * number)
    for number in range(81, 85):
        cond_units[("Round01", f"Curve{number:05d}|Round01")] = series(0.1 + 0.01 * number + 0.02)
    cond_units[("Round01", "Curve00001|Round01")] = series(0.13)
    cond_units[("Round03", "Curve00002|Round03")] = series(0.15)

    monkeypatch.setattr(bg, "load_units", lambda path: cond_units)
    block = bg.cond00007_block()
    assert block["trainingCurves"] == 8
    assert block["developmentCurves"] == 4
    assert block["otherCurves"]["curves"] == 2
    assert block["otherCurves"]["points"] == 8
    assert set(block["otherByRound"]) == {"Round01", "Round03"}
    assert block["otherByRound"]["Round01"]["curves"] == 1
    assert block["otherByRound"]["Round03"]["curves"] == 1

    block_numbers = bg.COND00007_TRAIN_NUMBERS | bg.COND00007_DEV_NUMBERS
    only_block = {
        key: value for key, value in cond_units.items() if bg.curve_number(key[1]) in block_numbers
    }
    monkeypatch.setattr(bg, "load_units", lambda path: only_block)
    empty = bg.cond00007_block()
    assert empty["otherCurves"] == {"curves": 0}
    assert empty["otherByRound"] == {}


def test_r32_builtin_build_and_main_check_paths(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(bg, "builtin_block", lambda: {"development": {"macroRmse": 0.11}})
    monkeypatch.setattr(bg, "cond00007_block", lambda: {"development": {"macroRmse": 0.22}})
    document = bg.build()
    assert document["kind"] == "ecolab.accuracy-builtin-generalisation"
    assert document["schemaVersion"] == "1.0.0"
    assert document["generatedBy"] == "python3 validation/accuracy/builtin_generalisation.py"
    assert "purpose" in document
    assert set(document["definitions"]) == {
        "reference",
        "macroRmse",
        "pooledRmse",
        "p90NearestRank",
        "p90Linear",
    }
    assert document["builtin"] == {"development": {"macroRmse": 0.11}}
    assert document["cond00007"] == {"development": {"macroRmse": 0.22}}
    assert document["applied"] is False
    assert "Research report only" in document["appliedNote"]

    minimal = {
        "builtin": {
            "development": {"macroRmse": 0.1, "pooledRmse": 0.1, "curves": 4},
            "sameConditionComplete": {
                "macroRmse": 0.2,
                "pooledRmse": 0.2,
                "medianRmse": 0.2,
                "p90NearestRank": 0.3,
                "curves": 2,
            },
            "ratios": {"macro": 2.0, "pooled": 2.0},
            "sameConditionGapped": {"macroRmse": 0.15, "pooledRmse": 0.15, "curves": 1},
            "sameConditionByRound": {"Round01": {"curves": 1, "macroRmse": 0.2}},
        },
        "cond00007": {
            "development": {"macroRmse": 0.1},
            "otherCurves": {"macroRmse": 0.2},
        },
    }
    monkeypatch.setattr(bg, "ROOT", tmp_path)
    monkeypatch.setattr(bg, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(bg, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["builtin_generalisation.py"])
    bg.main()
    out = tmp_path / "out.json"
    assert out.exists()
    text = capsys.readouterr().out
    assert "development  macro 0.10000000" in text
    assert "same condition macro 0.20000000" in text
    assert "ratios macro x2.00  pooled x2.00" in text
    assert "gapped curves macro 0.15000" in text
    assert "Round01: 1 curves macro 0.20000" in text
    assert "cond00007 development macro 0.10000" in text
    assert "wrote out.json" in text

    monkeypatch.setattr(sys, "argv", ["builtin_generalisation.py", "--check"])
    bg.main()
    assert "reproduces the frozen file exactly" in capsys.readouterr().out
    out.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        bg.main()


# ---------------------------------------------------------------------------
# ridge_profile
# ---------------------------------------------------------------------------
def test_r32_ridge_first_curve_selection_and_single_round(monkeypatch, tmp_path):
    demo = tmp_path / "demo"
    demo.mkdir()
    document = {
        "observations": [
            {"roundId": "Round04", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
            {"roundId": "Round04", "independentUnitId": "U2", "timeHours": 1.0, "value": 0.6},
            {"roundId": "Round03", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"independentUnitId": "U0", "timeHours": 0.0, "value": 0.05},
            {"independentUnitId": "U0", "timeHours": 1.0, "value": 0.15},
        ]
    }
    (demo / "demo.json").write_text(json.dumps(document), encoding="utf-8")
    explicit = tmp_path / "explicit"
    explicit.mkdir()
    (explicit / "explicit.json").write_text(
        json.dumps(
            {
                "observations": [
                    {"roundId": None, "independentUnitId": "U9", "timeHours": 0.0, "value": 0.3}
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(rp, "DATASETS", tmp_path)

    round4 = rp.first_curve("demo", "Round04")
    assert round4 == {"unit": "U2", "round": "Round04", "times": [0.0, 1.0], "values": [0.2, 0.6]}
    round3 = rp.first_curve("demo", "Round03")
    assert round3["unit"] == "U1"
    assert round3["round"] == "Round03"
    single = rp.first_curve("demo", None)
    assert single["unit"] == "U0"
    assert single["round"] == "single"
    assert single["times"] == [0.0, 1.0]
    assert single["values"] == [0.05, 0.15]
    explicit_round = rp.first_curve("explicit", None)
    assert explicit_round["unit"] == "U9"
    assert explicit_round["round"] is None


def test_r32_ridge_profile_grid_band_and_spreads(monkeypatch):
    real_golden = rp.golden_section
    monkeypatch.setattr(
        rp,
        "golden_section",
        lambda objective, low, high, iterations=60: real_golden(objective, low, high, iterations=8),
    )
    monkeypatch.setattr(rp, "N0_GRID", [7.8, 7.9, 8.0, 8.1, 8.2])
    monkeypatch.setattr(rp, "BAND", 2.0)
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    fractions = rp.latent_fraction(times, 0.4, 10.0 ** (8.0 - 9.0))
    noise = [0.001, -0.001, 0.0005, -0.0005, 0.0]
    values = [0.08 + 0.25 * fraction + offset for fraction, offset in zip(fractions, noise)]
    curve = {"unit": "U1", "round": "Round01", "times": times, "values": values}

    result = rp.profile(curve)
    assert result["unit"] == "U1"
    assert result["round"] == "Round01"
    assert result["points"] == 5
    assert [entry["log10N0"] for entry in result["grid"]] == [7.8, 7.9, 8.0, 8.1, 8.2]
    assert all(set(entry) == {"log10N0", "psiMax", "rmse"} for entry in result["grid"])
    best_rmse = min(entry["rmse"] for entry in result["grid"])
    assert result["minimum"]["rmse"] == pytest.approx(best_rmse)
    band = result["band"]
    assert band["rule"] == "rmse <= 2.0 x rmse_min"
    assert band["pointCount"] == 4
    assert band["log10N0Range"] == [7.8, 8.1]
    assert band["psiMaxRange"][0] < band["psiMaxRange"][1]
    assert band["rmseRange"][0] < band["rmseRange"][1]
    assert band["maxPredictionDifference"] > 0.0
    assert band["psiRelativeChange"] == pytest.approx(
        (band["psiMaxRange"][1] - band["psiMaxRange"][0]) / band["psiMaxRange"][0]
    )
    assert band["rmseRelativeChange"] == pytest.approx(
        (band["rmseRange"][1] - band["rmseRange"][0]) / band["rmseRange"][0]
    )


def test_r32_ridge_build_and_main_check_paths(monkeypatch, tmp_path, capsys):
    curve = {"unit": "U1", "round": "Round01", "times": [0.0, 1.0], "values": [0.1, 0.2]}
    sentinel = {"unit": "U1", "band": {"pointCount": 1}}
    monkeypatch.setattr(rp, "first_curve", lambda dataset, round_id: curve)
    monkeypatch.setattr(rp, "profile", lambda item: sentinel)
    document = rp.build()
    assert document["kind"] == "ecolab.accuracy-ridge-profile"
    assert document["schemaVersion"] == "1.0.0"
    assert document["generatedBy"] == "python3 validation/accuracy/ridge_profile.py"
    assert "ridge-profile-design.md" in document["protocol"]
    assert set(document["inputs"]) == {"n0Grid", "band", "log10K", "selection"}
    assert document["inputs"]["selection"] == "sorted(independentUnitId)[0]"
    assert document["results"] == {
        "cond00003": sentinel,
        "cond00007": sentinel,
        "panel": sentinel,
    }
    assert "predicted curve" in document["reading"]
    assert document["applied"] is False

    minimal = {
        "results": {
            "cond00003": {
                "band": {
                    "log10N0Range": [3.0, 4.0],
                    "psiMaxRange": [0.1, 0.2],
                    "psiRelativeChange": 0.5,
                    "rmseRange": [0.01, 0.02],
                    "rmseRelativeChange": 0.5,
                    "maxPredictionDifference": 0.01,
                }
            }
        }
    }
    monkeypatch.setattr(rp, "ROOT", tmp_path)
    monkeypatch.setattr(rp, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(rp, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["ridge_profile.py"])
    rp.main()
    out = tmp_path / "out.json"
    assert out.exists()
    text = capsys.readouterr().out
    assert "cond00003" in text
    assert "band N0 3.00-4.00" in text
    assert "psi 0.1000-0.2000 (+50.0%)" in text
    assert "rmse 0.01000-0.02000 (+50.0%)" in text
    assert "max curve diff 0.01000" in text
    assert "wrote out.json" in text

    monkeypatch.setattr(sys, "argv", ["ridge_profile.py", "--check"])
    rp.main()
    assert "reproduces the frozen file exactly" in capsys.readouterr().out
    out.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        rp.main()


# ---------------------------------------------------------------------------
# peak_decline
# ---------------------------------------------------------------------------
def test_r32_peak_decline_summarise_bands_and_thresholds():
    rows = [
        {
            "drop": 0.01,
            "rate": 0.005,
            "declines": True,
            "declinesSensitivity": True,
            "peakTimeHours": 2.0,
            "peakOd": 0.9,
        },
        {
            "drop": 0.004,
            "rate": None,
            "declines": False,
            "declinesSensitivity": True,
            "peakTimeHours": 1.0,
            "peakOd": 0.5,
        },
        {
            "drop": 0.0,
            "rate": 0.0,
            "declines": False,
            "declinesSensitivity": False,
            "peakTimeHours": 3.0,
            "peakOd": 0.7,
        },
    ]
    summary = pd.summarise(rows)
    assert summary["curves"] == 3
    assert summary["declineFraction"] == pytest.approx(1.0 / 3.0)
    assert summary["declineFractionSensitivity"] == pytest.approx(2.0 / 3.0)
    assert summary["medianDrop"] == pytest.approx(0.004)
    assert summary["maxDrop"] == pytest.approx(0.01)
    assert summary["medianRate"] == pytest.approx(0.005)
    assert summary["medianPeakTimeHours"] == 2.0
    assert summary["medianPeakOd"] == pytest.approx(0.7)
    no_rates = pd.summarise([{**rows[1], "rate": None}])
    assert no_rates["medianRate"] is None

    two = [{"peakOd": 0.2, "declines": True}, {"peakOd": 0.5, "declines": False}]
    bands = pd.by_peak_band(two)
    assert bands["low"] == {"curves": 1, "peakOdRange": [0.2, 0.2], "declineFraction": 1.0}
    assert bands["mid"] == {"curves": 1, "peakOdRange": [0.5, 0.5], "declineFraction": 0.0}
    assert bands["high"] == {"curves": 0, "peakOdRange": None, "declineFraction": None}
    one = pd.by_peak_band([{"peakOd": 0.3, "declines": False}])
    assert one["low"]["curves"] == 1
    assert one["mid"]["peakOdRange"] is None
    assert one["high"]["declineFraction"] is None

    small_drop = pd.curve_decline(
        {
            "unit": "U1",
            "condition": "C1",
            "round": "Round01",
            "times": [0.0, 1.0, 2.0],
            "values": [0.1, 0.5, 0.496],
        }
    )
    assert small_drop["drop"] == pytest.approx(0.004)
    assert small_drop["declines"] is False
    assert small_drop["declinesSensitivity"] is True
    tiny_drop = pd.curve_decline(
        {
            "unit": "U2",
            "condition": "C1",
            "round": "Round01",
            "times": [0.0, 1.0, 2.0],
            "values": [0.1, 0.5, 0.499],
        }
    )
    assert tiny_drop["drop"] == pytest.approx(0.001)
    assert tiny_drop["declines"] is False
    assert tiny_drop["declinesSensitivity"] is False


def test_r32_peak_decline_build_verdicts_and_panel_top_five(monkeypatch):
    def curves(drop, count, condition="C1", round_id="Round01", prefix="U"):
        return [
            {
                "unit": f"{prefix}{index}",
                "condition": condition,
                "round": round_id,
                "times": [0.0, 1.0, 2.0, 3.0],
                "values": [0.1, 0.5, 0.9, 0.9 - drop],
            }
            for index in range(count)
        ]

    def loader(cond00003, cond00007, panel):
        def load(name):
            if name == "figshare-cond00003-replicates-v1":
                return cond00003
            if name == "figshare-cond00007-cross-round-v1":
                return cond00007
            return panel

        return load

    panel = []
    for condition_index in range(6):
        for unit_index in range(6):
            drop = 0.1 if unit_index < condition_index else 0.0
            panel.append(
                {
                    "unit": f"P{condition_index}-{unit_index}",
                    "condition": f"C{condition_index}",
                    "round": "Round01",
                    "times": [0.0, 1.0, 2.0, 3.0],
                    "values": [0.1, 0.5, 0.9, 0.9 - drop],
                }
            )
    cond00003 = curves(0.1, 3, prefix="A") + curves(0.0, 2, prefix="A2")
    cond00007 = curves(0.1, 3, prefix="B") + curves(0.0, 2, prefix="B2")
    monkeypatch.setattr(pd.shape_models, "load_curves", loader(cond00003, cond00007, panel))
    widespread = pd.build()
    assert widespread["verdict"] == "widespread"
    assert widespread["groups"]["panel"]["overall"]["curves"] == 36
    assert widespread["groups"]["panel"]["overall"]["declineFraction"] == pytest.approx(15.0 / 36.0)
    top = widespread["groups"]["panel"]["highestDeclineConditions"]
    assert [entry["condition"] for entry in top] == ["C5", "C4", "C3", "C2", "C1"]
    assert [entry["declineFraction"] for entry in top] == pytest.approx(
        [5.0 / 6.0, 4.0 / 6.0, 3.0 / 6.0, 2.0 / 6.0, 1.0 / 6.0]
    )
    assert widespread["groups"]["cond00007"]["byRound"]["Round01"]["curves"] == 5
    assert widespread["applied"] is False
    assert "plate-reader artefact" in widespread["caveat"]

    panel_confined = (
        curves(0.1, 5, condition="C1", prefix="P")
        + curves(0.0, 1, condition="C1", prefix="P2")
        + curves(0.0, 6, condition="C2", prefix="Q")
    )
    monkeypatch.setattr(
        pd.shape_models,
        "load_curves",
        loader(curves(0.0, 6, prefix="A"), curves(0.0, 6, prefix="B"), panel_confined),
    )
    confined_by_condition = pd.build()
    assert confined_by_condition["verdict"] == "confined"
    assert confined_by_condition["groups"]["panel"]["byCondition"]["C1"][
        "declineFraction"
    ] == pytest.approx(5.0 / 6.0)

    cond00007_rounds = (
        curves(0.1, 5, round_id="Round01", prefix="B")
        + curves(0.0, 1, round_id="Round01", prefix="B2")
        + curves(0.0, 6, round_id="Round02", prefix="B3")
    )
    monkeypatch.setattr(
        pd.shape_models,
        "load_curves",
        loader(curves(0.0, 6, prefix="A"), cond00007_rounds, curves(0.0, 6, prefix="P")),
    )
    confined_by_round = pd.build()
    assert confined_by_round["verdict"] == "confined"
    assert set(confined_by_round["groups"]["cond00007"]["byRound"]) == {"Round01", "Round02"}
    assert confined_by_round["groups"]["cond00007"]["byRound"]["Round01"][
        "declineFraction"
    ] == pytest.approx(5.0 / 6.0)

    monkeypatch.setattr(
        pd.shape_models,
        "load_curves",
        loader(curves(0.0, 6, prefix="A"), curves(0.0, 6, prefix="B"), curves(0.0, 6, prefix="P")),
    )
    cannot_tell = pd.build()
    assert cannot_tell["verdict"] == "cannot_tell"


def test_r32_peak_decline_main_sanitize_and_check_paths(monkeypatch, tmp_path, capsys):
    minimal = {
        "groups": {
            "cond00003": {
                "overall": {
                    "curves": 6,
                    "declineFraction": 0.5,
                    "medianDrop": 0.1,
                    "medianPeakTimeHours": 2.0,
                    "extra": float("nan"),
                },
                "byPeakBand": {
                    "low": {"declineFraction": 0.25},
                    "mid": {"declineFraction": 0.5},
                    "high": {"declineFraction": 0.75},
                },
            },
            "panel": {
                "overall": {
                    "curves": 12,
                    "declineFraction": 0.25,
                    "medianDrop": 0.0,
                    "medianPeakTimeHours": 1.0,
                },
                "byPeakBand": {
                    "low": {"declineFraction": 0.0},
                    "mid": {"declineFraction": 0.25},
                    "high": {"declineFraction": 0.5},
                },
            },
        },
        "verdict": "confined",
    }
    monkeypatch.setattr(pd, "ROOT", tmp_path)
    monkeypatch.setattr(pd, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(pd, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["peak_decline.py"])
    pd.main()
    out = tmp_path / "out.json"
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["groups"]["cond00003"]["overall"]["extra"] is None
    text = capsys.readouterr().out
    assert (
        "cond00003   curves     6  decline  50.0%  median drop 0.1000  median peak t 2.0h"
        in text
    )
    assert "by peak band:" in text
    assert "cond00003   low 0.25  mid 0.50  high 0.75" in text
    assert "verdict: confined" in text
    assert "wrote out.json" in text

    monkeypatch.setattr(sys, "argv", ["peak_decline.py", "--check"])
    pd.main()
    assert "reproduces the frozen file exactly" in capsys.readouterr().out
    out.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        pd.main()


# ---------------------------------------------------------------------------
# inventory_rounds
# ---------------------------------------------------------------------------
def test_r32_inventory_load_datasets_skips_missing_json(monkeypatch, tmp_path):
    for name, condition in (("figshare-b", "B"), ("figshare-c", "C")):
        directory = tmp_path / name
        directory.mkdir()
        document = {"metadata": {"conditionId": condition}, "observations": []}
        (directory / f"{name}.json").write_text(json.dumps(document), encoding="utf-8")
    (tmp_path / "figshare-a").mkdir()
    (tmp_path / "figshare-a" / "README.md").write_text("no json here", encoding="utf-8")
    other = tmp_path / "other"
    other.mkdir()
    (other / "other.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ir, "DATASETS", tmp_path)

    loaded = list(ir.load_datasets())
    assert [name for name, _ in loaded] == ["figshare-b", "figshare-c"]
    assert loaded[0][1]["metadata"]["conditionId"] == "B"
    assert loaded[1][1]["metadata"]["conditionId"] == "C"


def test_r32_inventory_condition_of_edge_branches():
    assert ir.condition_of({"conditionId": None, "mediumId": "M1"}, {}, "d") == "M1"
    assert ir.condition_of({"conditionId": ""}, {}, "d") == ""
    assert ir.condition_of({}, {"conditionId": ""}, "d") == "<d>"
    assert ir.condition_of({"mediumId": None}, {"conditionId": "C"}, "d") == "C"
    assert ir.condition_of({"conditionId": None, "mediumId": None}, {}, "d") == "<d>"


def test_r32_inventory_main_json_and_text_df_branches(monkeypatch, tmp_path, capsys):
    def write_dataset(root, name, observations, metadata=None):
        directory = root / name
        directory.mkdir(parents=True)
        (directory / f"{name}.json").write_text(
            json.dumps({"metadata": metadata or {}, "observations": observations}),
            encoding="utf-8",
        )

    root = tmp_path / "full"
    write_dataset(
        root,
        "figshare-cond00003-replicates-v1",
        [
            {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
        ],
        {"conditionId": "Cond00003"},
    )
    observations = []
    for round_number in range(1, 5):
        observations.append(
            {
                "roundId": f"Round0{round_number}",
                "conditionId": "C1",
                "independentUnitId": f"U{round_number}",
                "timeHours": 0.0,
                "value": 0.1,
            }
        )
        observations.append(
            {
                "roundId": f"Round0{round_number}",
                "conditionId": "C2",
                "independentUnitId": f"V{round_number}",
                "timeHours": 0.0,
                "value": 0.2,
            }
        )
    observations.append(
        {
            "roundId": "Round01",
            "mediumId": "M1",
            "independentUnitId": "W1",
            "timeHours": 0.0,
            "value": 0.3,
        }
    )
    write_dataset(root, "figshare-other", observations)
    write_dataset(
        root,
        "figshare-noround",
        [{"conditionId": "C9", "independentUnitId": "U9", "timeHours": 0.0, "value": 0.4}],
    )
    monkeypatch.setattr(ir, "DATASETS", root)
    monkeypatch.setattr(sys, "argv", ["inventory_rounds.py", "--json"])
    ir.main()
    payload = json.loads(capsys.readouterr().out)
    assert payload["distinctConditions"] == 5
    assert payload["distinctConditionsWithRound"] == 4
    assert payload["conditionsInAtLeastTwoRounds"] == {
        "C1": ["Round01", "Round02", "Round03", "Round04"],
        "C2": ["Round01", "Round02", "Round03", "Round04"],
    }
    assert payload["roundDegreesOfFreedom"] == {
        "C1": {"rounds": 4, "df": 3},
        "C2": {"rounds": 4, "df": 3},
    }
    assert payload["datasetsWithoutRoundField"] == ["figshare-noround"]
    assert payload["rounds"]["Round01"] == {"conditions": 4, "curves": 4}
    assert payload["rounds"]["Round02"] == {"conditions": 2, "curves": 2}
    by_id = {entry["datasetId"]: entry for entry in payload["datasets"]}
    assert by_id["figshare-cond00003-replicates-v1"]["rounds"] == ["Round01"]
    assert by_id["figshare-noround"]["rounds"] == []

    monkeypatch.setattr(sys, "argv", ["inventory_rounds.py"])
    ir.main()
    text = capsys.readouterr().out
    assert "conditions in >=2 rounds: 2" in text
    assert "C1: Round01/Round02/Round03/Round04 -> df=3" in text
    assert "C2: Round01/Round02/Round03/Round04 -> df=3" in text
    assert "datasets without a round field: ['figshare-noround']" in text
    assert "figshare-noround | 1 | 1 | 1 | none" in text
    assert "NOT estimable" not in text

    small = tmp_path / "small"
    write_dataset(
        small,
        "figshare-small",
        [
            {
                "roundId": "Round01",
                "conditionId": "C1",
                "independentUnitId": "U1",
                "timeHours": 0.0,
                "value": 0.1,
            },
            {
                "roundId": "Round02",
                "conditionId": "C1",
                "independentUnitId": "U2",
                "timeHours": 0.0,
                "value": 0.2,
            },
        ],
    )
    monkeypatch.setattr(ir, "DATASETS", small)
    ir.main()
    small_text = capsys.readouterr().out
    assert "C1: Round01/Round02 -> df=1" in small_text
    assert "NOT estimable" in small_text
    assert "datasets without a round field" not in small_text


# ---------------------------------------------------------------------------
# od_range_check
# ---------------------------------------------------------------------------
def test_r32_od_range_main_relative_out_and_missing_json(monkeypatch, tmp_path, capsys):
    datasets = tmp_path / "datasets"
    low = datasets / "figshare-low"
    low.mkdir(parents=True)
    (low / "figshare-low.json").write_text(
        json.dumps(
            {
                "observations": [
                    {"value": 0.1},
                    {"value": 0.2},
                    {"value": 0.3},
                    {"value": 0.4},
                ]
            }
        ),
        encoding="utf-8",
    )
    (datasets / "figshare-empty").mkdir()
    monkeypatch.setattr(orc, "ROOT", tmp_path)
    monkeypatch.setattr(orc, "DATASETS", datasets)
    monkeypatch.setattr(sys, "argv", ["od_range_check.py", "--json-out", "out/od.json"])
    orc.main()
    out = tmp_path / "out" / "od.json"
    assert out.exists()
    text = capsys.readouterr().out
    assert "figshare-low | 4 | 0.1000 | 0.3000 | 0.4000" in text
    assert "stop B4: True" in text
    assert "wrote out/od.json" in text
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert set(payload["perDataset"]) == {"figshare-low"}
    entry = payload["perDataset"]["figshare-low"]
    assert entry["observations"] == 4
    assert entry["min"] == 0.1
    assert entry["max"] == 0.4
    assert entry["median"] == 0.3
    assert entry["p99"] == 0.4
    assert entry["shareAtOrAbove"] == {"0.6": 0.0, "1.0": 0.0}
    assert entry["pointsAtOrAbove"] == {"0.6": 0, "1.0": 0}
    assert payload["pooled"]["observations"] == 4
    assert payload["pooled"]["median"] == 0.3
    decision = payload["decision"]
    assert decision["stopB4"] is True
    assert decision["datasetsEntirelyLinear"] == ["figshare-low"]
    assert decision["datasetsReachingNonlinearRegime"] == []
    assert decision["datasetsTouchingBoundaryOnly"] == []
    assert "every local dataset stays below 0.6" in decision["reason"]
    assert payload["role"] == "DEVELOPMENT_ALREADY_VIEWED"


def test_r32_od_range_main_absolute_out_and_decision_reasons(monkeypatch, tmp_path, capsys):
    root = tmp_path / "root"
    datasets = root / "datasets"
    high = datasets / "figshare-high"
    high.mkdir(parents=True)
    (high / "figshare-high.json").write_text(
        json.dumps(
            {
                "observations": [
                    {"value": 0.1},
                    {"value": 0.2},
                    {"value": 0.7},
                    {"value": 1.1},
                ]
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "elsewhere" / "od.json"
    monkeypatch.setattr(orc, "ROOT", root)
    monkeypatch.setattr(orc, "DATASETS", datasets)
    monkeypatch.setattr(sys, "argv", ["od_range_check.py", "--json-out", str(out)])
    orc.main()
    assert out.exists()
    text = capsys.readouterr().out
    assert f"wrote {out}" in text
    assert "stop B4: False" in text
    payload = json.loads(out.read_text(encoding="utf-8"))
    decision = payload["decision"]
    assert decision["stopB4"] is False
    assert decision["datasetsReachingNonlinearRegime"] == ["figshare-high"]
    assert decision["datasetsTouchingBoundaryOnly"] == []
    assert decision["datasetsEntirelyLinear"] == []
    assert "one dataset reaches 0.6 and beyond" in decision["reason"]
    entry = payload["perDataset"]["figshare-high"]
    assert entry["pointsAtOrAbove"] == {"0.6": 2, "1.0": 1}
    assert entry["shareAtOrAbove"]["0.6"] == pytest.approx(0.5)
    assert entry["shareAtOrAbove"]["1.0"] == pytest.approx(0.25)


def test_r32_od_range_decision_share_boundaries(monkeypatch, tmp_path):
    def run_case(label, values):
        root = tmp_path / label
        directory = root / "datasets" / "figshare-case"
        directory.mkdir(parents=True)
        (directory / "figshare-case.json").write_text(
            json.dumps({"observations": [{"value": value} for value in values]}),
            encoding="utf-8",
        )
        out = tmp_path / f"{label}.json"
        monkeypatch.setattr(orc, "ROOT", root)
        monkeypatch.setattr(orc, "DATASETS", root / "datasets")
        monkeypatch.setattr(sys, "argv", ["od_range_check.py", "--json-out", str(out)])
        orc.main()
        return json.loads(out.read_text(encoding="utf-8"))

    exact = run_case("exact", [0.1] * 999 + [0.6])
    assert exact["perDataset"]["figshare-case"]["shareAtOrAbove"]["0.6"] == pytest.approx(0.001)
    assert exact["decision"]["stopB4"] is False
    assert exact["decision"]["datasetsReachingNonlinearRegime"] == ["figshare-case"]
    assert exact["decision"]["datasetsTouchingBoundaryOnly"] == []
    assert exact["decision"]["datasetsEntirelyLinear"] == []

    marginal = run_case("marginal", [0.1] * 1000 + [0.65])
    assert marginal["perDataset"]["figshare-case"]["shareAtOrAbove"]["0.6"] < 0.001
    assert marginal["decision"]["stopB4"] is True
    assert marginal["decision"]["datasetsTouchingBoundaryOnly"] == ["figshare-case"]
    assert marginal["decision"]["datasetsReachingNonlinearRegime"] == []
    assert marginal["decision"]["datasetsEntirelyLinear"] == []


# ---------------------------------------------------------------------------
# shared_n0_rng
# ---------------------------------------------------------------------------
def test_r32_shared_n0_rng_draws_determinism_and_input_preservation(monkeypatch):
    monkeypatch.setattr(snr, "DRAWS", 3)
    curves = [{"unit": f"U{index:02d}"} for index in range(5)]
    original = [dict(curve) for curve in curves]
    python_first = snr.draw_python(curves)
    python_second = snr.draw_python(curves)
    assert len(python_first) == 3
    assert len({curve["unit"] for curve in python_first}) == 3
    assert python_first == python_second
    assert python_first == random.Random(snr.SEED).sample(curves, 3)
    assert curves == original

    xoshiro_first = snr.draw_xoshiro(curves)
    xoshiro_second = snr.draw_xoshiro(curves)
    assert len(xoshiro_first) == 3
    assert len({curve["unit"] for curve in xoshiro_first}) == 3
    assert xoshiro_first == xoshiro_second
    assert curves == original
    assert all(curve in curves for curve in xoshiro_first)


def test_r32_shared_n0_rng_lambda_for_statistic_and_threshold(monkeypatch):
    sigma = snr.shared_n0.SIGMA
    threshold = snr.shared_n0.CHI2_2DF_99

    def fake_profile(group, cache=None):
        base = 0.1 * len(group)
        if cache is not None:
            return {"sse": base + 0.05, "log10N0": 4.0}
        return {"sse": base, "log10N0": 4.0}

    monkeypatch.setattr(snr.shared_n0, "profile_log10_n0", fake_profile)
    by_round = {"Round01": [{"unit": "A"}, {"unit": "B"}], "Round03": [{"unit": "C"}]}
    subsample = [{"unit": "D"}, {"unit": "E"}]
    result = snr.lambda_for(subsample, by_round)
    assert result["m0Sse"] == pytest.approx(0.55)
    assert result["m0Log10N0"] == 4.0
    assert result["m1Sse"] == pytest.approx(0.5)
    assert result["statistic"] == pytest.approx(0.05 / sigma ** 2)
    assert result["rejected"] is True

    def boundary_profile(group, cache=None):
        base = 0.1 * len(group)
        if cache is not None:
            return {"sse": base + threshold * sigma ** 2, "log10N0": 4.0}
        return {"sse": base, "log10N0": 4.0}

    monkeypatch.setattr(snr.shared_n0, "profile_log10_n0", boundary_profile)
    boundary = snr.lambda_for(subsample, by_round)
    # Exact-threshold boundary: statistic is 9.210299999996403 under IEEE 754 doubles.
    assert boundary["statistic"] <= threshold
    assert boundary["rejected"] is False

    with pytest.raises(KeyError):
        snr.lambda_for(subsample, {"Round01": by_round["Round01"]})


def test_r32_shared_n0_rng_build_arms_and_comparison(monkeypatch):
    def fake_profile(group, cache=None):
        total = sum(ord(curve["unit"][0]) for curve in group)
        base = 0.001 * total * total + 0.001 * len(group)
        if cache is not None:
            return {"sse": base + 2.0, "log10N0": 4.0}
        return {"sse": base, "log10N0": 4.0}

    curves = (
        [{"unit": f"A{index}", "round": "Round01"} for index in range(2)]
        + [{"unit": f"B{index}", "round": "Round03"} for index in range(2)]
        + [{"unit": f"{chr(67 + index)}{index}", "round": "Round04"} for index in range(5)]
    )
    monkeypatch.setattr(snr, "DRAWS", 3)
    monkeypatch.setattr(snr.shared_n0, "load_curves", lambda: curves)
    monkeypatch.setattr(snr.shared_n0, "profile_log10_n0", fake_profile)
    built = snr.build()
    assert built["kind"] == "ecolab.accuracy-shared-n0-rng"
    assert built["schemaVersion"] == "1.0.0"
    assert built["generatedBy"] == "python3 validation/accuracy/shared_n0_rng.py"
    assert built["seed"] == snr.SEED
    assert built["draws"] == 3
    assert set(built["arms"]) == {"pythonRandomAsUsed", "xoshiroAsRequired"}
    python_arm = built["arms"]["pythonRandomAsUsed"]
    xoshiro_arm = built["arms"]["xoshiroAsRequired"]
    assert len(python_arm["units"]) == 3
    assert len(xoshiro_arm["units"]) == 3
    assert python_arm["units"] == sorted(python_arm["units"])
    assert xoshiro_arm["units"] == sorted(xoshiro_arm["units"])
    assert set(python_arm["result"]) == {"m0Sse", "m0Log10N0", "m1Sse", "statistic", "rejected"}
    assert python_arm["result"]["rejected"] is True
    assert xoshiro_arm["result"]["rejected"] is True
    comparison = built["comparison"]
    assert comparison["sameSubsample"] is False
    assert comparison["statisticDifference"] == pytest.approx(
        xoshiro_arm["result"]["statistic"] - python_arm["result"]["statistic"]
    )
    assert comparison["statisticDifference"] != 0.0
    # Current behavior: build hardcodes bothReject True; main recomputes it from the arms.
    assert comparison["bothReject"] is True
    assert built["applied"] is False
    assert "Mersenne Twister" in python_arm["algorithm"]
    assert "xoshiro128ss-splitmix32-v1" in xoshiro_arm["algorithm"]


def test_r32_shared_n0_rng_main_recomputes_both_reject(monkeypatch, tmp_path, capsys):
    minimal = {
        "arms": {
            "pythonRandomAsUsed": {"result": {"statistic": 1.0, "rejected": False}},
            "xoshiroAsRequired": {"result": {"statistic": 2.0, "rejected": True}},
        },
        "comparison": {"sameSubsample": False, "bothReject": True},
    }
    monkeypatch.setattr(snr, "ROOT", tmp_path)
    monkeypatch.setattr(snr, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(snr, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["shared_n0_rng.py"])
    snr.main()
    out = tmp_path / "out.json"
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["comparison"]["bothReject"] is False
    text = capsys.readouterr().out
    assert "pythonRandomAsUsed" in text
    assert "xoshiroAsRequired" in text
    assert "same subsample: False" in text
    assert "wrote out.json" in text

    monkeypatch.setattr(sys, "argv", ["shared_n0_rng.py", "--check"])
    snr.main()
    assert "reproduces the frozen file exactly" in capsys.readouterr().out
    out.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        snr.main()


def test_r32_shared_n0_rng_main_both_reject_true_branch(monkeypatch, tmp_path, capsys):
    """python 臂 rejected 为 True 时求值 and 右操作数，覆盖 bothReject 的 True 与 False 分支。"""
    minimal = {
        "arms": {
            "pythonRandomAsUsed": {"result": {"statistic": 3.0, "rejected": True}},
            "xoshiroAsRequired": {"result": {"statistic": 4.0, "rejected": True}},
        },
        "comparison": {"sameSubsample": True, "bothReject": False},
    }
    monkeypatch.setattr(snr, "ROOT", tmp_path)
    monkeypatch.setattr(snr, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(snr, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["shared_n0_rng.py"])

    snr.main()
    out = tmp_path / "out.json"
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["comparison"]["bothReject"] is True
    text = capsys.readouterr().out
    assert "same subsample: True" in text
    assert "wrote out.json" in text

    minimal["arms"]["xoshiroAsRequired"]["result"]["rejected"] = False
    snr.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["comparison"]["bothReject"] is False
