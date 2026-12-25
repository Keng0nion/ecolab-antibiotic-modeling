"""R24 tests for the fitting and model modules in validation/accuracy.

Covers composition_parameter_model, shape_models, hierarchical_few_curve and
smoothing_vs_shape with synthetic small inputs, tmp_path and monkeypatched
heavy optimisers. No implementation code is changed.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

from validation.accuracy import composition_parameter_model as cpm
from validation.accuracy import hierarchical_few_curve as hfc
from validation.accuracy import shape_models as sm
from validation.accuracy import smoothing_vs_shape as svs
from validation.accuracy.k_shot_prediction import logistic


# ---------------------------------------------------------------------------
# composition_parameter_model
# ---------------------------------------------------------------------------
def test_r24_cpm_load_targets_and_composition(monkeypatch):
    header = ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info"]
    rows = [
        header,
        ["Curve1", "Round01_0001", "C1", 0.9, 0.4, 0, 0],
        ["Curve2", "Round02_0002", "C1", 1.1, 0.6, 0, 0],
        ["Curve3", "Round01_0003", "C1", 0.5, 0.2, 1, 1],
        ["Curve4", "Round01_0004", "C2", 0.8, 0.3, 1, 0],
        ["Curve5", "Round01_0005", "C2", None, None, 0, 0],
        ["legend", "Round01_0006", "C3", 1.0, 1.0, 0, 0],
    ]
    monkeypatch.setattr(cpm, "read_first_sheet", lambda path: rows)
    targets = cpm.load_targets()
    assert set(targets) == {"C1", "C2"}
    assert targets["C1"]["r"] == pytest.approx(0.5)
    assert targets["C1"]["K"] == pytest.approx(1.0)
    assert targets["C1"]["reliableR"] == 2
    assert targets["C1"]["reliableK"] == 2
    assert targets["C1"]["round"] == "R01"
    assert targets["C1"]["rounds"] == ["R01", "R02"]
    assert targets["C2"]["K"] is None
    assert targets["C2"]["reliableK"] == 0

    monkeypatch.setattr(cpm, "read_first_sheet", lambda path: [["Label", "Assay ID"]])
    with pytest.raises(SystemExit):
        cpm.load_targets()

    comp_header = ["Label", "Condition ID", "Note", "Glucose", "NaCl"]
    comp_rows = [
        comp_header,
        ["Curve1", "C1", "x", 2.0, 0.0],
        ["Curve2", "C1", "x", 9.0, 9.0],
        ["Curve3", "C2", "x", None, 1.5],
        ["legend", "C3", "x", 1.0, 1.0],
    ]
    monkeypatch.setattr(cpm, "read_first_sheet", lambda path: comp_rows)
    compounds, vectors = cpm.load_composition()
    assert compounds == ["Glucose", "NaCl"]
    assert vectors == {"C1": [2.0, 0.0], "C2": [0.0, 1.5]}


def test_r24_cpm_stats_ridge_tree_and_rmse():
    rows = [[1.0, 0.0], [2.0, 1.0], [3.0, 0.5], [4.0, 1.5], [5.0, 2.0]]
    y = [1.0, 2.0, 2.5, 4.0, 5.0]
    stats = cpm.build_stats(rows, y, 2)
    assert stats.n == 5
    model = cpm.ridge_fit_from_stats(stats, 0.1)
    assert len(model["coefficients"]) == 2
    assert cpm.ridge_predict(model, [3.0, 1.0]) == pytest.approx(
        model["yMean"] + model["coefficients"][0] * (3.0 - model["means"][0])
        + model["coefficients"][1] * (1.0 - model["means"][1])
    )
    assert cpm.rmse([]) != cpm.rmse([])
    assert cpm.rmse([3.0, 4.0]) == pytest.approx(math.sqrt(12.5))

    tree = {"feature": 0, "threshold": 2.5, "gain": 1.0,
            "left": {"leaf": 1.0}, "right": {"leaf": 2.0}}
    assert cpm.tree_predict(tree, [1.0]) == 1.0
    assert cpm.tree_predict(tree, [3.0]) == 2.0

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(cpm, "GBDT_ROUNDS", 2)
    monkeypatch.setattr(cpm, "GBDT_DEPTH", 1)
    model = cpm.gbdt_fit(rows, y)
    assert len(model["trees"]) == 2
    assert len(model["importance"]) == 2
    assert math.isfinite(cpm.gbdt_predict(model, [2.5, 0.5]))
    monkeypatch.undo()


def test_r24_cpm_inner_alpha_and_run_scheme(monkeypatch):
    monkeypatch.setattr(cpm, "FOLDS_CONDITION", 2)
    monkeypatch.setattr(cpm, "RIDGE_ALPHAS", (0.1, 1.0))
    rows = [[float(i), float(i % 3)] for i in range(48)]
    y = [0.5 * r[0] - 0.2 * r[1] + 1.0 for r in rows]
    stats = cpm.build_stats(rows, y, 2)
    alpha = cpm.inner_alpha(stats, rows, y, 2)
    assert alpha in (0.1, 1.0)

    folds = [("fold0", list(range(24)), list(range(24, 48)))]
    result = cpm.run_scheme("test", folds, rows, y, use_gbdt=False)
    assert result["scheme"] == "test"
    assert result["testPoints"] == 24
    assert set(result["rmse"]) == {"mean", "ridge"}
    assert "medianAlpha" in result

    monkeypatch.setattr(cpm, "GBDT_ROUNDS", 2)
    monkeypatch.setattr(cpm, "GBDT_DEPTH", 1)
    result_gbdt = cpm.run_scheme("gbdt", folds, rows, y, use_gbdt=True)
    assert "gbdt" in result_gbdt["rmse"]

    kept = cpm.run_scheme("kept", folds, rows, y, use_gbdt=False, keep={"fold0": [0]})
    assert kept["testPoints"] == 24
    assert cpm.run_scheme("empty", [("f", [], [1])], rows, y, False)["testPoints"] == 0


def test_r24_cpm_main_quick_and_check(monkeypatch, tmp_path):
    monkeypatch.setattr(cpm, "ROOT", tmp_path)
    monkeypatch.setattr(cpm, "OUT", tmp_path / "out.json")
    structure = {
        "design": {
            "ofat": {
                "families": {
                    "Glucose": {"conditions": [f"C{i}" for i in range(10)]},
                    "NaCl": {"conditions": [f"C{i}" for i in range(10, 20)]},
                    "(none)": {"conditions": []},
                }
            }
        }
    }
    structure_path = tmp_path / "structure.json"
    structure_path.write_text(json.dumps(structure), encoding="utf-8")
    monkeypatch.setattr(cpm, "STRUCTURE", structure_path)

    conditions = [f"C{i}" for i in range(50)]
    targets = {
        c: {"r": 0.3 + 0.01 * i, "K": 0.8 + 0.005 * i, "reliableR": 2, "reliableK": 2,
            "round": "R1" if i % 2 == 0 else "R2", "rounds": ["R1", "R2"]}
        for i, c in enumerate(conditions)
    }
    vectors = {c: [1.0 + 0.1 * i, 0.5, 0.0] for i, c in enumerate(conditions)}
    monkeypatch.setattr(cpm, "load_targets", lambda: targets)
    monkeypatch.setattr(cpm, "load_composition", lambda: (["Na2HPO4", "NaCl", "Glucose"], vectors))
    monkeypatch.setattr(cpm, "FOLDS_CONDITION", 2)
    monkeypatch.setattr(cpm, "RIDGE_ALPHAS", (0.1, 1.0))
    monkeypatch.setattr(sys, "argv", ["composition_parameter_model.py", "--quick"])

    assert cpm.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.composition-parameter-model"
    assert payload["data"]["conditionsUsed"] == 50
    assert "r" in payload["results"] and "K" in payload["results"]
    assert payload["coverage"]["m9"]["available"] is True

    monkeypatch.setattr(sys, "argv", ["composition_parameter_model.py", "--quick", "--check"])
    assert cpm.main() == 0
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    assert cpm.main() == 1


# ---------------------------------------------------------------------------
# shape_models
# ---------------------------------------------------------------------------
def _curve(unit, condition, round_id, times, values):
    return {"unit": unit, "condition": condition, "round": round_id,
            "times": list(times), "values": list(values)}


def _synthetic_curves(n=6, condition="C1", round_id="Round01", times=(0.0, 1.0, 2.0, 3.0)):
    curves = []
    for i in range(n):
        values = [0.1 + 0.01 * i + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5))) for t in times]
        curves.append(_curve(f"U{i}", condition, round_id, times, values))
    return curves


def _fake_fit_form(name, times, values):
    params = {"psi": 0.9, "log10F0": -3.0, "lag": 2.0, "nu": 0.0, "log10N0": 4.0}
    fractions = sm.shape(name, params, times) or [0.5] * len(times)
    sse, baseline, scale = sm.linear_fit(values, fractions)
    predicted = [baseline + scale * f for f in fractions]
    return {
        "form": name,
        "parameters": {**params, "baseline": baseline, "scale": scale},
        "sse": sse,
        "rmse": math.sqrt(sse / len(values)),
        "converged": True,
        "parameterCount": 4,
        "predicted": predicted,
        "fractions": fractions,
    }


def test_r24_shape_models_edge_branches_and_linear_fit():
    assert sm.shape("logistic", {"psi": 2.0, "log10F0": -0.3}, [-400.0]) == [0.0]
    assert sm.shape("logistic", {"psi": 2.0, "log10F0": -0.3}, [400.0]) == [1.0]
    assert sm.shape("richards", {"psi": 2.0, "lag": 0.0, "nu": -0.9}, [-10.0]) is None
    assert sm.shape("baranyi-roberts", {"psi": 1.0, "lag": -1.0, "log10N0": 4.0}, [-1.0]) is None
    assert sm.shape("delayed-logistic", {"psi": 1.0, "log10F0": 0.5, "lag": 0.0}, [1.0]) is None
    assert sm.shape("delayed-logistic", {"psi": 1.0, "log10F0": -305.0, "lag": 0.0}, [1.0]) == [0.0]
    assert sm.shape("delayed-logistic", {"psi": 2.0, "log10F0": -0.3, "lag": 0.0}, [400.0]) == [1.0]
    assert sm.sse_for("logistic", {"psi": 1.0, "log10F0": 0.5}, [0.0], [0.0]) == float("inf")
    sse, baseline, scale = sm.linear_fit([1.0, 1.0, 1.0], [0.5, 0.5, 0.5])
    assert sse == pytest.approx(0.0)
    assert baseline == pytest.approx(1.0)
    assert scale == 0.0
    assert math.isnan(sm.pooled_rmse([]))


def test_r24_shape_models_fit_form_all_forms(monkeypatch):
    real_nm = sm.nelder_mead

    def fast_nm(objective, start, steps, max_iterations=4000):
        return real_nm(objective, start, steps, max_iterations=min(max_iterations, 15))

    monkeypatch.setattr(sm, "nelder_mead", fast_nm)
    monkeypatch.setattr(
        sm, "parameter_starts",
        lambda spec: [{key: spec["starts"][key][0] for key in spec["shapeParams"]}],
    )
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    values = [0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 2.0))) for t in times]
    for name in sm.FORMS:
        fit = sm.fit_form(name, times, values)
        assert fit["form"] == name
        assert len(fit["predicted"]) == len(times)
        assert math.isfinite(fit["sse"])
        assert fit["parameterCount"] == sm.FORMS[name]["totalParams"]


def test_r24_shape_models_load_curves(monkeypatch, tmp_path):
    dataset = tmp_path / "demo"
    dataset.mkdir()
    document = {
        "metadata": {"conditionId": "Cmeta"},
        "observations": [
            {"independentUnitId": "U1", "timeHours": 1.0, "value": 0.2},
            {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"roundId": "R1", "conditionId": "C1", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.3},
        ],
    }
    (dataset / "demo.json").write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(sm, "DATASETS", tmp_path)
    curves = sm.load_curves("demo")
    assert len(curves) == 2
    assert curves[0]["round"] == "R1"
    assert curves[0]["condition"] == "C1"
    assert curves[0]["times"] == [0.0]
    assert curves[1]["times"] == [0.0, 1.0]
    assert curves[1]["values"] == [0.1, 0.2]
    assert curves[1]["condition"] == "Cmeta"


def test_r24_shape_models_evaluate_holdout_panel_phase(monkeypatch):
    monkeypatch.setattr(sm, "fit_form", _fake_fit_form)
    monkeypatch.setattr(sm, "FORMS", {"logistic": sm.FORMS["logistic"]})
    curves = _synthetic_curves(6)
    holdout = sm.evaluate_holdout("Cond", curves)
    assert holdout["curveCount"] == 6
    assert holdout["trainCurves"] == 4
    assert holdout["holdoutCurves"] == 2
    assert "logistic" in holdout["forms"]
    assert holdout["betweenCurveFloor"] >= 0.0

    single = sm.evaluate_holdout("One", curves[:1])
    assert single["holdoutCurves"] == 1

    panel = _synthetic_curves(4, condition="C1") + _synthetic_curves(4, condition="C2")
    monkeypatch.setattr(sm, "K_VALUES", (1,))
    results = sm.evaluate_panel(panel, quick=True)
    assert "1" in results
    assert len(results["1"]["conditions"]) == 2
    assert "logistic" in results["1"]["pooled"]
    assert results["1"]["meanBaselinePooled"] >= 0.0

    phase = sm.phase_analysis(curves, "Cond")
    assert phase["group"] == "Cond"
    assert set(phase["perPhase"]) == {"lag", "exponential", "transition", "plateau"}
    assert math.isfinite(phase["meanCurveRmse"])


def test_r24_shape_models_build_and_main(monkeypatch, tmp_path):
    monkeypatch.setattr(sm, "fit_form", _fake_fit_form)
    monkeypatch.setattr(sm, "FORMS", {"logistic": sm.FORMS["logistic"]})
    monkeypatch.setattr(sm, "K_VALUES", (1,))

    def fake_load_curves(name):
        if name == "figshare-cond00003-replicates-v1":
            return _synthetic_curves(6, condition="C1", round_id="Round01")
        if name == "figshare-cond00007-cross-round-v1":
            return _synthetic_curves(3, condition="C1", round_id="Round01") + _synthetic_curves(
                3, condition="C1", round_id="Round02"
            )
        return _synthetic_curves(4, condition="C1") + _synthetic_curves(4, condition="C2")

    monkeypatch.setattr(sm, "load_curves", fake_load_curves)
    audit = {
        "summary": {"readNoiseUpperBound": 0.002},
        "datasets": {"figshare-cond00007-cross-round-v1": {"mismatchResidual": {"pooledRmse": 0.01}}},
    }
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    monkeypatch.setattr(sm, "SIGMA_AUDIT", audit_path)
    document = sm.build(quick=True)
    assert document["kind"] == "ecolab.accuracy-shape-models"
    assert document["quick"] is True
    assert "cond00003" in document["holdout"]
    assert "cond00007-Round01" in document["holdout"]
    assert "1" in document["verdicts"]
    assert document["inputs"]["readNoiseUpperBound"] == 0.002

    monkeypatch.setattr(sm, "ROOT", tmp_path)
    monkeypatch.setattr(sm, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(sm, "build", lambda quick=False: {
        "holdout": {"g": {"meanBaseline": {"holdoutRmse": 0.1},
                          "forms": {"logistic": {"meanCurveArm": {"rmse": 0.05}}}}},
        "verdicts": {"1": {"logistic": {"pooledRatio": 0.5}}},
    })
    monkeypatch.setattr(sys, "argv", ["shape_models.py"])
    sm.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["shape_models.py", "--check"])
    sm.main()
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        sm.main()


# ---------------------------------------------------------------------------
# hierarchical_few_curve
# ---------------------------------------------------------------------------
def test_r24_hfc_load_panel_and_fit(monkeypatch, tmp_path):
    document = {
        "observations": [
            {"conditionId": "C1", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"conditionId": "C1", "independentUnitId": "U1", "timeHours": 1.0, "value": 0.5},
            {"conditionId": "C1", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
            {"conditionId": "C1", "independentUnitId": "U2", "timeHours": 1.0, "value": 0.6},
        ]
    }
    panel = tmp_path / "panel.json"
    panel.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(hfc, "PANEL", panel)
    times, conditions = hfc.load_panel()
    assert times == [0.0, 1.0]
    assert conditions == {"C1": [[(0.0, 0.1), (1.0, 0.5)], [(0.0, 0.2), (1.0, 0.6)]]}

    monkeypatch.setattr(hfc, "nelder_mead", lambda objective, start, steps, max_iterations=4000: (list(start), 0.0, True))
    points = [(0.0, 0.1), (1.0, 0.4), (2.0, 0.8), (3.0, 0.9)]
    params = hfc.fit_curve(points)
    assert len(params) == 4
    assert all(lo <= value <= hi for value, (lo, hi) in zip(params, hfc.PARAMETER_BOUNDS))
    fitted = hfc.fit_all({"C1": [points, points]})
    assert len(fitted["C1"]) == 2
    assert hfc.invert([[1.0, 0.0], [0.0, 1.0]]) == [[1.0, 0.0], [0.0, 1.0]]
    assert hfc.invert([[0.0, 0.0], [0.0, 0.0]]) is None


def test_r24_hfc_evaluate_and_main(monkeypatch, tmp_path):
    times = [0.0, 1.0, 2.0, 3.0]
    cond_params = [
        [0.10, 0.50, 0.80, 1.50],
        [0.12, 0.55, 0.85, 1.60],
        [0.09, 0.48, 0.90, 1.45],
        [0.14, 0.60, 0.78, 1.70],
        [0.11, 0.52, 0.95, 1.55],
    ]
    ui_offsets = [
        [0.005, -0.01, 0.02, 0.05],
        [-0.004, 0.012, 0.015, -0.04],
        [0.006, 0.008, -0.018, 0.03],
        [-0.003, -0.006, 0.012, 0.02],
        [0.002, 0.004, -0.010, -0.03],
    ]
    conditions = {}
    fitted = {}
    for ci in range(5):
        cid = f"C{ci}"
        curves = []
        params_list = []
        for ui in range(5):
            params = [a + b for a, b in zip(cond_params[ci], ui_offsets[ui])]
            params_list.append(params)
            curves.append([(t, logistic(t, *params)) for t in times])
        conditions[cid] = curves
        fitted[cid] = params_list

    folds_k1 = hfc.evaluate(times, conditions, 1, fitted)
    assert len(folds_k1) == 5
    assert folds_k1[0]["coverage"] is None
    assert set(folds_k1[0]["macroRmse"]) == {
        "training_mean", "hierarchicalParameter", "hierarchicalTimewise", "oracleConditionMean"
    }
    folds_k2 = hfc.evaluate(times, conditions, 2, fitted)
    assert folds_k2[0]["coverage"] is not None
    assert folds_k2[0]["coverage"]["total"] > 0

    monkeypatch.setattr(hfc, "ROOT", tmp_path)
    derived = tmp_path / "data" / "derived"
    derived.mkdir(parents=True)
    (derived / "accuracy-baseline.json").write_text(
        json.dumps({"preRegisteredThresholds": {"B3": {"numericBar": {"maxAllowedRmse": 0.00514}}}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(hfc, "BASELINE", derived / "accuracy-baseline.json")
    (derived / "accuracy-k-shot.json").write_text(
        json.dumps({"results": [{"k": 1, "summary": {"logistic": {"macroRmseMean": 0.01}}},
                                {"k": 2, "summary": {"logistic": {"macroRmseMean": 0.009}}}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(hfc, "load_panel", lambda: (times, conditions))
    monkeypatch.setattr(hfc, "fit_all", lambda conds: fitted)
    monkeypatch.setattr(hfc, "K_VALUES", (1, 2))
    out = tmp_path / "hier.json"
    monkeypatch.setattr(sys, "argv", ["hierarchical_few_curve.py", "--json-out", str(out)])
    hfc.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-hierarchical"
    assert set(payload["results"]) == {"1", "2"}
    assert payload["results"]["1"]["coverageEstimable"] is False
    assert payload["results"]["2"]["coverageEstimable"] is True
    assert "passed" in payload["verdict"]


# ---------------------------------------------------------------------------
# smoothing_vs_shape
# ---------------------------------------------------------------------------
def test_r24_svs_evaluate_condition_and_panel(monkeypatch):
    monkeypatch.setattr(svs.shape_models, "fit_form", _fake_fit_form)
    train = _synthetic_curves(4, condition="C1")
    calibration = _synthetic_curves(2, condition="C1")
    holdout = _synthetic_curves(2, condition="C1")
    row = svs.evaluate_condition(train, calibration, holdout)
    assert row["trainCurves"] == 4
    assert row["calibrationCurves"] == 2
    assert row["holdoutCurves"] == 2
    assert set(row["methods"]) == {"mean", "smooth", "logistic", "richards"}
    assert row["methods"]["logistic"]["converged"] is True
    assert row["methods"]["richards"]["nuAtBound"] is False

    monkeypatch.setattr(svs, "K_VALUES", (1,))
    monkeypatch.setattr(svs, "REFERENCE_K", ())
    panel = _synthetic_curves(4, condition="C1") + _synthetic_curves(4, condition="C2")
    results = svs.evaluate_panel(panel)
    assert set(results) == {"1"}
    assert len(results["1"]["conditions"]) == 2
    assert "mean" in results["1"]["pooled"]

    monkeypatch.setattr(svs, "SUBSAMPLE_DRAWS", 1)
    monkeypatch.setattr(svs, "SUBSAMPLE_SIZE", 4)
    sub = svs.evaluate_subsample(_synthetic_curves(6, condition="C1"))
    assert sub["1"]["draws"] == 1

    pooled = svs.pooled_arm(_synthetic_curves(6, condition="C1"))
    assert pooled["trainCurves"] == 4
    assert pooled["holdoutCurves"] == 2
    assert "logistic" in pooled["forms"]

    causes = svs.coverage_causes(_synthetic_curves(11, condition="C1"))
    assert causes["conditions"] == 1
    assert "gapWithTwoCalibrationCurves" in causes["summary"]


def test_r24_svs_build_and_main(monkeypatch, tmp_path):
    monkeypatch.setattr(svs.shape_models, "fit_form", _fake_fit_form)
    monkeypatch.setattr(svs, "runtime_stamp", lambda: {"python": "test"})
    monkeypatch.setattr(svs, "K_VALUES", (1,))
    monkeypatch.setattr(svs, "REFERENCE_K", ())
    monkeypatch.setattr(svs, "SUBSAMPLE_DRAWS", 1)
    monkeypatch.setattr(svs, "SUBSAMPLE_SIZE", 4)

    def fake_load_curves(name):
        if name == "figshare-cross-condition-panel-v1":
            return _synthetic_curves(11, condition="C1")
        if name == "figshare-cond00007-cross-round-v1":
            return _synthetic_curves(6, condition="C1", round_id="Round04")
        return _synthetic_curves(6, condition="C1")

    monkeypatch.setattr(svs.shape_models, "load_curves", fake_load_curves)
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(json.dumps({"summary": {"readNoiseUpperBound": 0.002}}), encoding="utf-8")
    monkeypatch.setattr(svs, "SIGMA_AUDIT", audit_path)
    shape_doc, pooled_doc, coverage_doc = svs.build()
    assert shape_doc["kind"] == "ecolab.accuracy-smoothing-vs-shape"
    assert pooled_doc["kind"] == "ecolab.accuracy-pooled-arm"
    assert coverage_doc["kind"] == "ecolab.accuracy-coverage-causes"
    assert "1" in shape_doc["panel"]
    assert "cond00003" in pooled_doc

    monkeypatch.setattr(svs, "OUT_SHAPE", tmp_path / "shape.json")
    monkeypatch.setattr(svs, "OUT_POOLED", tmp_path / "pooled.json")
    monkeypatch.setattr(svs, "OUT_COVERAGE", tmp_path / "coverage.json")
    monkeypatch.setattr(svs, "check_frozen", lambda path, document: 0)
    minimal_shape = {
        "panel": {"1": {"pooled": {"mean": {"rmse": 0.1, "gainVsMean": 0.0},
                                   "smooth": {"rmse": 0.09, "gainVsMean": 0.1},
                                   "logistic": {"rmse": 0.08, "gainVsMean": 0.2},
                                   "richards": {"rmse": 0.07, "gainVsMean": 0.3}}}},
        "cond00003Subsample": {"1": {"pooled": {"mean": {"rmse": 0.1, "gainVsMean": 0.0},
                                                "smooth": {"rmse": 0.09, "gainVsMean": 0.1},
                                                "logistic": {"rmse": 0.08, "gainVsMean": 0.2},
                                                "richards": {"rmse": 0.07, "gainVsMean": 0.3}}}},
    }
    minimal_pooled = {"cond00003": {"forms": {"logistic": {"rmse": 0.1}}}}
    minimal_coverage = {"result": {"summary": {"gapWithTwoCalibrationCurves": 0.1}}}
    monkeypatch.setattr(svs, "build", lambda: (minimal_shape, minimal_pooled, minimal_coverage))
    monkeypatch.setattr(sys, "argv", ["smoothing_vs_shape.py"])
    svs.main()
    assert (tmp_path / "shape.json").exists()
    assert (tmp_path / "pooled.json").exists()
    assert (tmp_path / "coverage.json").exists()
    monkeypatch.setattr(sys, "argv", ["smoothing_vs_shape.py", "--check"])
    with pytest.raises(SystemExit) as excinfo:
        svs.main()
    assert excinfo.value.code == 0
