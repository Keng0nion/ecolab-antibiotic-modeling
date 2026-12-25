"""R24 tests for the remaining validation/accuracy modules.

Covers builtin_generalisation, ridge_profile, peak_decline, inventory_rounds,
od_range_check, shared_n0_rng and k_shot_prediction with synthetic small inputs.
No implementation code is changed.
"""

from __future__ import annotations

import json
import math
import sys

import pytest

from validation.accuracy import builtin_generalisation as bg
from validation.accuracy import inventory_rounds as ir
from validation.accuracy import k_shot_prediction as ksp
from validation.accuracy import od_range_check as orc
from validation.accuracy import peak_decline as pd
from validation.accuracy import ridge_profile as rp
from validation.accuracy import shared_n0_rng as snr


# ---------------------------------------------------------------------------
# builtin_generalisation
# ---------------------------------------------------------------------------
def test_r24_builtin_load_units_and_blocks(monkeypatch, tmp_path):
    document = {
        "observations": [
            {"independentUnitId": "Curve00025|R1", "timeHours": 0.0, "value": 0.1},
            {"independentUnitId": "Curve00025|R1", "timeHours": 1.0, "value": 0.5},
            {"roundId": "Round01", "independentUnitId": "Curve00033|R1", "timeHours": 0.0, "value": 0.2},
        ]
    }
    path = tmp_path / "data.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    units = bg.load_units(path)
    assert len(units) == 2
    assert units[("single", "Curve00025|R1")] == {0.0: 0.1, 1.0: 0.5}
    assert units[("Round01", "Curve00033|R1")] == {0.0: 0.2}

    def series(value, n=4):
        return {float(t): value + 0.01 * t for t in range(n)}

    builtin_units = {}
    for number in range(25, 37):
        builtin_units[("single", f"Curve{number:05d}|Round01_{number:04d}")] = series(0.1 + 0.001 * number)
    big_units = {}
    for number in range(25, 37):
        big_units[("Round01", f"Curve{number:05d}|Round01")] = series(0.1 + 0.001 * number, 44)
    big_units[("Round01", "Curve00001|Round01")] = series(0.2, 44)
    big_units[("Round02", "Curve00002|Round02")] = series(0.3, 44)
    big_units[("Round01", "Curve00003|Round01")] = series(0.4, 3)

    def fake_load_units(path):
        return builtin_units if path == bg.BUILTIN else big_units

    monkeypatch.setattr(bg, "load_units", fake_load_units)
    block = bg.builtin_block()
    assert block["trainingCurves"] == 8
    assert block["developmentCurves"] == 4
    assert block["sameConditionComplete"]["curves"] == 2
    assert block["sameConditionGapped"]["curves"] == 1
    assert set(block["sameConditionByRound"]) == {"Round01", "Round02"}
    assert block["ratios"]["macro"] > 0.0

    cond_units = {}
    for number in range(73, 85):
        cond_units[("Round01", f"Curve{number:05d}|Round01")] = series(0.1 + 0.001 * number)
    cond_units[("Round01", "Curve00001|Round01")] = series(0.2)
    cond_units[("Round03", "Curve00002|Round03")] = series(0.3)
    monkeypatch.setattr(bg, "load_units", lambda path: cond_units)
    cond = bg.cond00007_block()
    assert cond["trainingCurves"] == 8
    assert cond["developmentCurves"] == 4
    assert cond["otherCurves"]["curves"] == 2
    assert set(cond["otherByRound"]) == {"Round01", "Round03"}


def test_r24_builtin_build_and_main(monkeypatch, tmp_path):
    monkeypatch.setattr(bg, "builtin_block", lambda: {"development": {"macroRmse": 0.1}})
    monkeypatch.setattr(bg, "cond00007_block", lambda: {"development": {"macroRmse": 0.2}})
    document = bg.build()
    assert document["kind"] == "ecolab.accuracy-builtin-generalisation"
    assert document["builtin"]["development"]["macroRmse"] == 0.1

    monkeypatch.setattr(bg, "ROOT", tmp_path)
    monkeypatch.setattr(bg, "OUT", tmp_path / "out.json")
    minimal = {
        "builtin": {
            "development": {"macroRmse": 0.1, "pooledRmse": 0.1, "curves": 4},
            "sameConditionComplete": {"macroRmse": 0.2, "pooledRmse": 0.2, "medianRmse": 0.2,
                                      "p90NearestRank": 0.3, "curves": 2},
            "ratios": {"macro": 2.0, "pooled": 2.0},
            "sameConditionGapped": {"macroRmse": 0.15, "pooledRmse": 0.15, "curves": 1},
            "sameConditionByRound": {"Round01": {"curves": 1, "macroRmse": 0.2}},
        },
        "cond00007": {
            "development": {"macroRmse": 0.1},
            "otherCurves": {"macroRmse": 0.2},
        },
    }
    monkeypatch.setattr(bg, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["builtin_generalisation.py"])
    bg.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["builtin_generalisation.py", "--check"])
    bg.main()
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        bg.main()


# ---------------------------------------------------------------------------
# ridge_profile
# ---------------------------------------------------------------------------
def test_r24_ridge_profile_first_curve_profile_build(monkeypatch, tmp_path):
    dataset = tmp_path / "demo"
    dataset.mkdir()
    document = {
        "observations": [
            {"roundId": "Round04", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
            {"roundId": "Round04", "independentUnitId": "U2", "timeHours": 1.0, "value": 0.6},
            {"roundId": "Round03", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
        ]
    }
    (dataset / "demo.json").write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(rp, "DATASETS", tmp_path)
    curve = rp.first_curve("demo", "Round04")
    assert curve["unit"] == "U2"
    assert curve["round"] == "Round04"
    assert curve["times"] == [0.0, 1.0]
    assert curve["values"] == [0.2, 0.6]

    real_golden = rp.golden_section
    monkeypatch.setattr(
        rp, "golden_section",
        lambda objective, low, high, iterations=60: real_golden(objective, low, high, iterations=2),
    )
    monkeypatch.setattr(rp, "N0_GRID", [3.0, 4.0, 5.0])
    times = [0.0, 1.0, 2.0, 3.0]
    values = [0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5))) for t in times]
    profile = rp.profile({"unit": "U1", "round": "Round01", "times": times, "values": values})
    assert profile["unit"] == "U1"
    assert len(profile["grid"]) == 3
    assert profile["band"]["pointCount"] >= 1
    assert profile["band"]["maxPredictionDifference"] >= 0.0

    monkeypatch.setattr(rp, "first_curve", lambda dataset, round_id: {
        "unit": "U1", "round": "Round01", "times": times, "values": values,
    })
    built = rp.build()
    assert built["kind"] == "ecolab.accuracy-ridge-profile"
    assert set(built["results"]) == {"cond00003", "cond00007", "panel"}

    monkeypatch.setattr(rp, "ROOT", tmp_path)
    monkeypatch.setattr(rp, "OUT", tmp_path / "out.json")
    minimal = {"results": {"cond00003": {"band": {
        "log10N0Range": [3.0, 4.0], "psiMaxRange": [0.1, 0.2], "psiRelativeChange": 0.5,
        "rmseRange": [0.01, 0.02], "rmseRelativeChange": 0.5, "maxPredictionDifference": 0.01,
    }}}}
    monkeypatch.setattr(rp, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["ridge_profile.py"])
    rp.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["ridge_profile.py", "--check"])
    rp.main()
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        rp.main()


# ---------------------------------------------------------------------------
# peak_decline
# ---------------------------------------------------------------------------
def _decline_curves(drop, n=6, condition="C1", round_id="Round01"):
    curves = []
    for i in range(n):
        curves.append({
            "unit": f"U{i}", "condition": condition, "round": round_id,
            "times": [0.0, 1.0, 2.0, 3.0],
            "values": [0.1, 0.5, 0.9, 0.9 - drop],
        })
    return curves


def test_r24_peak_decline_build_verdicts(monkeypatch):
    def make_loader(cond00003, cond00007, panel):
        def loader(name):
            if name == "figshare-cond00003-replicates-v1":
                return cond00003
            if name == "figshare-cond00007-cross-round-v1":
                return cond00007
            return panel
        return loader

    monkeypatch.setattr(pd.shape_models, "load_curves", make_loader(
        _decline_curves(0.1), _decline_curves(0.1), _decline_curves(0.1)
    ))
    widespread = pd.build()
    assert widespread["verdict"] == "widespread"
    assert widespread["groups"]["cond00007"]["byRound"]["Round01"]["curves"] == 6
    assert widespread["groups"]["panel"]["byCondition"]["C1"]["curves"] == 6

    monkeypatch.setattr(pd.shape_models, "load_curves", make_loader(
        _decline_curves(0.0), _decline_curves(0.0),
        _decline_curves(0.1, condition="C1") + _decline_curves(0.0, condition="C2"),
    ))
    confined = pd.build()
    assert confined["verdict"] == "confined"

    monkeypatch.setattr(pd.shape_models, "load_curves", make_loader(
        _decline_curves(0.0), _decline_curves(0.0), _decline_curves(0.0)
    ))
    cannot = pd.build()
    assert cannot["verdict"] == "cannot_tell"


def test_r24_peak_decline_main(monkeypatch, tmp_path):
    monkeypatch.setattr(pd, "ROOT", tmp_path)
    monkeypatch.setattr(pd, "OUT", tmp_path / "out.json")
    minimal = {
        "groups": {"cond00003": {
            "overall": {"curves": 6, "declineFraction": 0.5, "medianDrop": 0.1, "medianPeakTimeHours": 2.0},
            "byPeakBand": {"low": {"declineFraction": 0.5}, "mid": {"declineFraction": 0.5},
                           "high": {"declineFraction": 0.5}},
        }},
        "verdict": "widespread",
    }
    monkeypatch.setattr(pd, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["peak_decline.py"])
    pd.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["peak_decline.py", "--check"])
    pd.main()
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        pd.main()


# ---------------------------------------------------------------------------
# inventory_rounds
# ---------------------------------------------------------------------------
def test_r24_inventory_rounds_load_and_main(monkeypatch, tmp_path, capsys):
    dataset_dir = tmp_path / "figshare-demo"
    dataset_dir.mkdir()
    document = {"metadata": {"conditionId": "C1"}, "observations": [
        {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
    ]}
    (dataset_dir / "figshare-demo.json").write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(ir, "DATASETS", tmp_path)
    loaded = list(ir.load_datasets())
    assert loaded == [("figshare-demo", document)]
    (dataset_dir / "figshare-demo.json").unlink()
    dataset_dir.rmdir()

    def write_dataset(name, observations, metadata=None):
        d = tmp_path / name
        d.mkdir()
        (d / f"{name}.json").write_text(
            json.dumps({"metadata": metadata or {}, "observations": observations}), encoding="utf-8"
        )

    write_dataset("figshare-cond00003-replicates-v1", [
        {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
        {"independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
    ], {"conditionId": "Cond00003"})
    write_dataset("figshare-other", [
        {"roundId": "Round01", "conditionId": "C1", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
        {"roundId": "Round02", "conditionId": "C1", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
        {"roundId": "Round01", "mediumId": "M1", "independentUnitId": "U3", "timeHours": 0.0, "value": 0.3},
    ])
    write_dataset("figshare-noround", [
        {"conditionId": "C9", "independentUnitId": "U9", "timeHours": 0.0, "value": 0.4},
    ])

    monkeypatch.setattr(sys, "argv", ["inventory_rounds.py", "--json"])
    ir.main()
    payload = json.loads(capsys.readouterr().out)
    assert payload["distinctConditions"] == 4
    assert payload["conditionsInAtLeastTwoRounds"] == {"C1": ["Round01", "Round02"]}
    assert payload["datasetsWithoutRoundField"] == ["figshare-noround"]
    assert payload["roundDegreesOfFreedom"]["C1"] == {"rounds": 2, "df": 1}

    monkeypatch.setattr(sys, "argv", ["inventory_rounds.py"])
    ir.main()
    text = capsys.readouterr().out
    assert "dataset | conditions | curves | observations | rounds" in text
    assert "conditions in >=2 rounds: 1" in text
    assert "datasets without a round field" in text


# ---------------------------------------------------------------------------
# od_range_check
# ---------------------------------------------------------------------------
def test_r24_od_range_check_main(monkeypatch, tmp_path):
    def write_dataset(name, values):
        d = tmp_path / name
        d.mkdir()
        observations = [{"value": v} for v in values]
        (d / f"{name}.json").write_text(json.dumps({"observations": observations}), encoding="utf-8")

    write_dataset("figshare-low", [0.1, 0.2, 0.3, 0.4])
    out = tmp_path / "out.json"
    monkeypatch.setattr(orc, "DATASETS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["od_range_check.py", "--json-out", str(out)])
    orc.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["decision"]["stopB4"] is True
    assert payload["decision"]["datasetsEntirelyLinear"] == ["figshare-low"]
    assert payload["pooled"]["observations"] == 4

    write_dataset("figshare-high", [0.1, 0.2, 0.7, 1.1])
    orc.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["decision"]["stopB4"] is False
    assert payload["decision"]["datasetsReachingNonlinearRegime"] == ["figshare-high"]

    write_dataset("figshare-marginal", [0.1] * 1000 + [0.65])
    orc.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["decision"]["datasetsTouchingBoundaryOnly"] == ["figshare-marginal"]


# ---------------------------------------------------------------------------
# shared_n0_rng
# ---------------------------------------------------------------------------
def test_r24_shared_n0_rng_draws_lambda_build_main(monkeypatch, tmp_path):
    curves = [{"unit": f"U{i:02d}", "round": "Round04"} for i in range(12)]
    monkeypatch.setattr(snr, "DRAWS", 3)
    python_draw = snr.draw_python(curves)
    xoshiro_draw = snr.draw_xoshiro(curves)
    assert len(python_draw) == 3
    assert len(xoshiro_draw) == 3
    assert len({c["unit"] for c in xoshiro_draw}) == 3
    assert snr.draw_xoshiro(curves) == xoshiro_draw

    monkeypatch.setattr(snr.shared_n0, "profile_log10_n0", lambda group, cache=None: {
        "sse": 0.1 * len(group), "log10N0": 4.0,
    })
    by_round = {"Round01": curves[:2], "Round03": curves[2:4]}
    result = snr.lambda_for(curves[4:6], by_round)
    assert result["m0Sse"] == pytest.approx(0.6)
    assert result["m1Sse"] == pytest.approx(0.6)
    assert result["statistic"] == pytest.approx(0.0)
    assert result["rejected"] is False

    monkeypatch.setattr(snr, "DRAWS", 12)
    monkeypatch.setattr(snr.shared_n0, "load_curves", lambda: [
        {"unit": f"R1-{i}", "round": "Round01"} for i in range(2)
    ] + [
        {"unit": f"R3-{i}", "round": "Round03"} for i in range(2)
    ] + [
        {"unit": f"R4-{i:02d}", "round": "Round04"} for i in range(12)
    ])
    monkeypatch.setattr(snr, "lambda_for", lambda subsample, rounds: {
        "m0Sse": 0.1, "m0Log10N0": 4.0, "m1Sse": 0.05, "statistic": 10.0, "rejected": True,
    })
    built = snr.build()
    assert built["kind"] == "ecolab.accuracy-shared-n0-rng"
    assert len(built["arms"]["pythonRandomAsUsed"]["units"]) == 12
    assert len(built["arms"]["xoshiroAsRequired"]["units"]) == 12
    assert built["comparison"]["bothReject"] is True

    monkeypatch.setattr(snr, "ROOT", tmp_path)
    monkeypatch.setattr(snr, "OUT", tmp_path / "out.json")
    minimal = {
        "arms": {
            "pythonRandomAsUsed": {"result": {"statistic": 1.0, "rejected": True}},
            "xoshiroAsRequired": {"result": {"statistic": 2.0, "rejected": True}},
        },
        "comparison": {"sameSubsample": False},
    }
    monkeypatch.setattr(snr, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["shared_n0_rng.py"])
    snr.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["shared_n0_rng.py", "--check"])
    snr.main()
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        snr.main()


# ---------------------------------------------------------------------------
# k_shot_prediction
# ---------------------------------------------------------------------------
def test_r24_k_shot_fit_load_panel_and_evaluate(monkeypatch, tmp_path):
    real_nm = ksp.nelder_mead
    monkeypatch.setattr(
        ksp, "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: real_nm(objective, start, steps, max_iterations=5),
    )
    times = [0.0, 1.0, 2.0, 3.0]
    points = [(t, 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5)))) for t in times]
    params, value, flags = ksp.fit("logistic", points)
    assert len(params) == 4
    assert value >= 0.0
    assert set(flags) == {"converged", "precision_assessed", "condition_number", "identified"}
    params2, value2, flags2 = ksp.fit("gompertz", points, objective=lambda p: ksp.sse("gompertz", p, points))
    assert len(params2) == 4
    assert value2 >= 0.0

    document = {
        "metadata": {"datasetId": "demo", "roundId": "Round01"},
        "observations": [
            {"conditionId": "C1", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"conditionId": "C1", "independentUnitId": "U1", "timeHours": 1.0, "value": 0.5},
        ],
    }
    panel = tmp_path / "panel.json"
    panel.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(ksp, "PANEL", panel)
    metadata, conditions = ksp.load_panel()
    assert metadata["datasetId"] == "demo"
    assert conditions["C1"]["U1"] == {0.0: 0.1, 1.0: 0.5}

    monkeypatch.setattr(ksp, "K_VALUES", (1, 2))
    monkeypatch.setattr(ksp, "fit", lambda model, pts: (
        [0.1, 0.8, 0.5, 1.5], 0.01,
        {"converged": True, "precision_assessed": True, "identified": model == "logistic",
         "condition_number": 10.0},
    ))
    conditions = {}
    for ci in range(2):
        conditions[f"C{ci}"] = {
            f"U{ui}": {t: 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5))) + 0.01 * ui for t in times}
            for ui in range(3)
        }
    results = ksp.evaluate(conditions, "first")
    assert len(results) == 2
    assert results[0]["conditions"] == 2
    assert set(results[0]["summary"]) == {"training_mean", "logistic", "gompertz"}
    assert "logistic" in results[0]["identifiedOnly"]
    assert "gompertz" not in results[0]["identifiedOnly"]
    assert results[0]["summary"]["logistic"]["conditionNumberQuantiles"]["count"] == 2

    spread = ksp.evaluate(conditions, "spread")
    assert len(spread) == 2


def test_r24_k_shot_main(monkeypatch, tmp_path):
    monkeypatch.setattr(ksp, "ROOT", tmp_path)
    panel = tmp_path / "panel.json"
    panel.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ksp, "PANEL", panel)
    monkeypatch.setattr(ksp, "load_panel", lambda: ({"datasetId": "demo", "roundId": "Round01"},
                                                    {"C1": {"U1": {0.0: 0.1}}}))
    results = [{
        "k": 1, "conditions": 1,
        "summary": {
            "training_mean": {"macroRmseMean": 0.1},
            "logistic": {"macroRmseMean": 0.05},
            "gompertz": {"macroRmseMean": 0.06},
        },
    }]
    monkeypatch.setattr(ksp, "evaluate", lambda conditions, selection="first": results)
    out = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", ["k_shot_prediction.py", "--json-out", str(out)])
    ksp.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-k-shot"
    assert payload["dataset"]["conditions"] == 1
    assert payload["results"] == results
    assert payload["robustness"] == results
