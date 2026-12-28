"""R32 accuracy 覆盖率补强：拟合与形状模块测试。

覆盖 validation/accuracy 下的 composition_parameter_model、shape_models、
hierarchical_few_curve 与 smoothing_vs_shape，使用小规模合成输入、tmp_path
与 monkeypatch，不依赖仓库真实数据文件，不联网，不写仓库目录。
No implementation code is changed.

已记录缺陷只覆盖安全路径或钉住当前行为，不写成应然断言：
composition_parameter_model 的 --check 缺文件、load_targets 的 Round 替换、
run_scheme 的 keep 缺标签、inner_alpha 全折跳过；shape_models 的 shape(...)[0]
未判 None；hierarchical_few_curve 的 load_panel 首曲线网格假设；
smoothing_vs_shape 的空池与零校准分数分支。
composition_parameter_model 第 306 行静态不可达；composition_parameter_model
第 766 行与 shape_models 第 616 行入口守卫按复核建议保留未覆盖。
"""

from __future__ import annotations

import json
import math
import runpy
import sys
from pathlib import Path

import pytest

import validation.tools.reproduce as reproduce
from validation.accuracy import composition_parameter_model as cpm
from validation.accuracy import hierarchical_few_curve as hfc
from validation.accuracy import shape_models as sm
from validation.accuracy import smoothing_vs_shape as svs
from validation.accuracy.k_shot_prediction import logistic
from validation.tests._tol import CLOSED_FORM


# ---------------------------------------------------------------------------
# composition_parameter_model
# ---------------------------------------------------------------------------
def test_r32_cpm_load_targets_filters_and_aggregates(monkeypatch, tmp_path):
    header = [" Label ", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info", None]
    rows = [
        header,
        ["Curve1", "Round03_0001", "M1", 0.8, 0.4, 0, 0, "x"],
        ["Curve2", "Round01_0002", "M1", 1.2, 0.6, 0, 0, "x"],
        ["Curve3", "Round02_0003", "M1", 0.5, 0.9, 1, 1, "x"],
        ["Curve4", "Round01_0004", "M2", 0.0, 0.0, 0, 0, "x"],
        ["Curve5", "Round01_0005", "M3", None, 0.5, 0, 0, "x"],
        ["Curve6", "Round01_0006", "M4", 2.0, 0.5, 0, 0, "x"],
        ["Curve7", "Round01_0007", "M4", 3.0, -0.1, 1, 0, "x"],
        ["Curve8", "Round01_0008", "M6", "1.0", "0.5", 0, 0, "x"],
        ["legend", "Round01_0009", "M5", 1.0, 1.0, 0, 0, "x"],
    ]
    monkeypatch.setattr(cpm, "EVALUATION", tmp_path / "eval.xlsx")
    monkeypatch.setattr(cpm, "read_first_sheet", lambda path: rows)
    targets = cpm.load_targets()
    assert set(targets) == {"M1", "M3", "M4"}
    assert targets["M1"]["r"] == pytest.approx(0.5)
    assert targets["M1"]["K"] == pytest.approx(1.0)
    assert targets["M1"]["reliableR"] == 2
    assert targets["M1"]["reliableK"] == 2
    assert targets["M1"]["round"] == "R01"
    assert targets["M1"]["rounds"] == ["R01", "R02", "R03"]
    assert targets["M3"]["r"] == pytest.approx(0.5)
    assert targets["M3"]["K"] is None
    assert targets["M3"]["reliableK"] == 0
    assert targets["M3"]["round"] == "R01"
    assert targets["M3"]["rounds"] == ["R01"]
    assert targets["M4"]["r"] == pytest.approx(0.5)
    assert targets["M4"]["K"] == pytest.approx(2.0)
    assert targets["M4"]["reliableR"] == 1
    assert targets["M4"]["reliableK"] == 1
    assert targets["M4"]["rounds"] == ["R01"]
    monkeypatch.setattr(cpm, "read_first_sheet", lambda path: [["Label", "Assay ID"]])
    with pytest.raises(SystemExit, match="has no 'Condition ID' column"):
        cpm.load_targets()


def test_r32_cpm_load_composition_normalises_header(monkeypatch):
    rows = [
        ["Label", "Condition ID", None, "  NaCl  ", "Glucose\t(mM)"],
        ["Curve1", "C1", "x", 2.0, None],
        ["Curve2", "C1", "x", 9.0, 9.0],
        ["Curve3", "C2", "x", 0.0, 1.5],
        ["legend", "C3", "x", 1.0, 1.0],
    ]
    monkeypatch.setattr(cpm, "read_first_sheet", lambda path: rows)
    compounds, vectors = cpm.load_composition()
    assert compounds == ["NaCl", "Glucose (mM)"]
    assert vectors == {"C1": [2.0, 0.0], "C2": [0.0, 1.5]}


def test_r32_cpm_composition_key_and_solve_edge_branches():
    assert cpm.composition_key([1.0, 0.5, 0.0]) == "1|0.5|0"
    assert cpm.composition_key([1e-6]) == "1e-06"
    assert cpm.composition_key([0.123456789012345]) == "0.123456789012"
    assert cpm.solve([[1.0, 0.0], [0.0, 1.0]], [3.0, 4.0]) == [3.0, 4.0]
    assert cpm.solve([[0.0, 0.0], [0.0, 1.0]], [1.0, 2.0]) == [1.0, 2.0]


def test_r32_cpm_best_split_member_and_duplicate_thresholds():
    x = [[float(i)] for i in range(10)]
    residual = [float(i) for i in range(10)]
    orders = [list(range(10))]
    indices = list(range(10))
    features = [0]
    member = bytearray([1, 0, 1, 0, 1, 0, 1, 0, 1, 0])
    split = cpm.best_split(residual, orders, x, indices, features, member)
    assert split == {"feature": 0, "threshold": 2.0, "gain": 233.125}
    x_dup = [[0.0], [1.0]] + [[2.0]] * 8
    tree = cpm.build_tree(
        x_dup, residual, [list(range(10))], indices, features, 1, bytearray([1] * 10)
    )
    assert tree == {"leaf": 4.5}


def test_r32_cpm_inner_alpha_and_rmse(monkeypatch):
    assert math.isnan(cpm.rmse([]))
    assert cpm.rmse([3.0, 4.0]) == pytest.approx(math.sqrt(12.5))
    monkeypatch.setattr(cpm, "FOLDS_CONDITION", 3)
    monkeypatch.setattr(cpm, "RIDGE_ALPHAS", (0.1, 1.0))
    rows = [[float(i), float(i % 3)] for i in range(29)]
    y = [0.5 * row[0] - 0.2 * row[1] + 1.0 for row in rows]
    stats = cpm.build_stats(rows, y, 2)
    alpha = cpm.inner_alpha(stats, rows, y, 2)
    assert alpha in (0.1, 1.0)


def test_r32_cpm_run_scheme_keep_gbdt_and_empty(monkeypatch):
    monkeypatch.setattr(cpm, "FOLDS_CONDITION", 2)
    monkeypatch.setattr(cpm, "RIDGE_ALPHAS", (0.1,))
    monkeypatch.setattr(cpm, "GBDT_ROUNDS", 2)
    monkeypatch.setattr(cpm, "GBDT_DEPTH", 1)
    monkeypatch.setattr(cpm, "inner_alpha", lambda stats, rows, y, d: 0.1)
    rows = [[float(i), float(i % 4)] for i in range(24)]
    y = [0.3 * row[0] - 0.5 * row[1] + 2.0 for row in rows]
    folds = [("empty", [], [0]), ("f0", list(range(12)), list(range(12, 24)))]
    result = cpm.run_scheme("s", folds, rows, y, False)
    assert result["scheme"] == "s"
    assert result["foldCount"] == 2
    assert result["testPoints"] == 12
    assert set(result["rmse"]) == {"mean", "ridge"}
    assert result["medianAlpha"] == 0.1
    kept = cpm.run_scheme("kept", folds, rows, y, False, keep={"f0": [0]})
    assert kept["testPoints"] == 12
    assert set(kept["rmse"]) == {"mean", "ridge"}
    gbdt = cpm.run_scheme("gbdt", folds, rows, y, True)
    assert set(gbdt["rmse"]) == {"mean", "ridge", "gbdt"}
    empty = cpm.run_scheme("empty", [("f", [], [1])], rows, y, False)
    assert empty == {"scheme": "empty", "foldCount": 1, "testPoints": 0, "rmse": {}}


def test_r32_cpm_component_folds_skip_and_keep():
    conditions = ["c1", "c2"]
    families = {
        "A": ["c1"],
        "B": ["c2"],
        "C": ["c3"],
        "D": ["c1", "c2"],
        "Z": ["c1"],
    }
    compounds = ["A", "B", "C", "D"]
    folds, keep = cpm.component_folds(conditions, families, compounds, True)
    assert folds == [("A", [1], [0]), ("B", [0], [1]), ("Z", [1], [0])]
    assert keep == {"A": [1, 2, 3], "B": [0, 2, 3], "Z": [0, 1, 2, 3]}
    folds_kept, keep_kept = cpm.component_folds(conditions, families, compounds, False)
    assert folds_kept == folds
    assert keep_kept == {"A": [0, 1, 2, 3], "B": [0, 1, 2, 3], "Z": [0, 1, 2, 3]}


def _cpm_synthetic_targets_and_vectors(compounds):
    conditions = [f"C{i}" for i in range(82)]
    targets = {}
    for i, condition in enumerate(conditions):
        targets[condition] = {
            "r": 0.2 + 0.01 * i,
            "K": None if i < 40 else 0.8 + 0.005 * i,
            "reliableR": 2,
            "reliableK": 0 if i < 40 else 2,
            "round": "R01" if i % 2 == 0 else "R02",
            "rounds": ["R01", "R02"],
        }
    targets["Cmissing"] = {
        "r": 0.5,
        "K": 1.0,
        "reliableR": 1,
        "reliableK": 1,
        "round": "R01",
        "rounds": ["R01"],
    }
    vectors = {
        condition: [1.0 + 0.1 * i, 0.5 + 0.01 * i, 2.0 + 0.05 * i, 0.0]
        for i, condition in enumerate(conditions)
    }
    vectors["C81"] = list(vectors["C80"])
    return targets, vectors


def _cpm_configure_main(monkeypatch, tmp_path, compounds, families, out_name="out.json"):
    monkeypatch.setattr(cpm, "ROOT", tmp_path)
    monkeypatch.setattr(cpm, "OUT", tmp_path / out_name)
    structure_path = tmp_path / "structure.json"
    structure_path.write_text(
        json.dumps({"design": {"ofat": {"families": families}}}), encoding="utf-8"
    )
    monkeypatch.setattr(cpm, "STRUCTURE", structure_path)
    targets, vectors = _cpm_synthetic_targets_and_vectors(compounds)
    monkeypatch.setattr(cpm, "load_targets", lambda: targets)
    monkeypatch.setattr(cpm, "load_composition", lambda: (compounds, vectors))
    monkeypatch.setattr(cpm, "FOLDS_CONDITION", 2)
    monkeypatch.setattr(cpm, "RIDGE_ALPHAS", (0.1, 1.0))
    monkeypatch.setattr(cpm, "GBDT_ROUNDS", 2)
    monkeypatch.setattr(cpm, "GBDT_DEPTH", 1)
    return targets, vectors


def test_r32_cpm_main_full_pipeline(monkeypatch, tmp_path, capsys):
    compounds = ["Na2HPO4", "NaCl", "Glucose", "Xylose"]
    families = {
        "Na2HPO4": {"conditions": [f"C{i}" for i in range(10)]},
        "NaCl": {"conditions": [f"C{i}" for i in range(10, 20)]},
        "Glucose": {"conditions": [f"C{i}" for i in range(20, 30)]},
        "(none)": {"conditions": []},
    }
    _cpm_configure_main(monkeypatch, tmp_path, compounds, families)
    monkeypatch.setattr(sys, "argv", ["composition_parameter_model.py"])
    assert cpm.main() == 0
    out = tmp_path / "out.json"
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.composition-parameter-model"
    assert payload["schemaVersion"] == "1.0.0"
    assert payload["data"]["conditionsWithReliableR"] == 83
    assert payload["data"]["conditionsUsed"] == 82
    assert payload["data"]["conditionsMissingComposition"] == ["Cmissing"]
    assert payload["data"]["duplicateGroups"] == 1
    assert set(payload["results"]) == {"r"}
    entry = payload["results"]["r"]
    assert entry["conditions"] == 82
    assert entry["betweenConditionSd"] > 0.0
    assert set(entry["schemes"]) == {
        "a_leaveConditionOut",
        "b_leaveRoundOut",
        "c_leaveComponentOut",
        "cAlt_columnKept",
    }
    assert set(entry["schemes"]["a_leaveConditionOut"]["rmse"]) == {"mean", "ridge", "gbdt"}
    assert set(entry["schemes"]["cAlt_columnKept"]["rmse"]) == {"mean", "ridge"}
    assert set(entry["verdict"]) == {
        "passRatio",
        "ratioB",
        "ratioC",
        "passes",
        "clearlyBetterThreshold",
        "aVsBRidge",
        "aVsCRidge",
    }
    assert entry["distanceToTraining"]["a"] is not None
    assert entry["distanceToTraining"]["b"] is not None
    assert set(entry["distanceToTraining"]["a"]) == {"median", "q90", "max"}
    m9 = payload["coverage"]["m9"]
    assert m9["available"] is True
    assert m9["matchedCompounds"] == ["Glucose", "Na2HPO4", "NaCl"]
    assert m9["unmatchedCompounds"] == ["KH2PO4", "NH4Cl", "MgSO4", "CaCl2"]
    assert m9["closestCondition"]["condition"] in {f"C{i}" for i in range(82)}
    assert payload["models"]["gbdt"]["omittedFor"] == ["cAlt_columnKept"]
    assert payload["applied"] is False
    assert "wrote out.json" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["composition_parameter_model.py", "--check"])
    assert cpm.main() == 0
    out.write_text("{}", encoding="utf-8")
    assert cpm.main() == 1
    monkeypatch.setattr(sys, "argv", ["composition_parameter_model.py", "--quick"])
    assert cpm.main() == 0
    quick_payload = json.loads(out.read_text(encoding="utf-8"))
    assert quick_payload["models"]["gbdt"]["omittedFor"] == ["cAlt_columnKept", "all"]
    assert set(quick_payload["results"]["r"]["schemes"]["a_leaveConditionOut"]["rmse"]) == {
        "mean",
        "ridge",
    }


def test_r32_cpm_main_distance_summary_empty_fold_and_no_distances(monkeypatch, tmp_path):
    compounds = ["Na2HPO4", "NaCl", "Glucose", "Xylose"]
    families = {
        "Na2HPO4": {"conditions": [f"C{i}" for i in range(10)]},
        "NaCl": {"conditions": [f"C{i}" for i in range(10, 20)]},
        "Glucose": {"conditions": [f"C{i}" for i in range(20, 30)]},
        "(none)": {"conditions": []},
    }
    _cpm_configure_main(monkeypatch, tmp_path, compounds, families, out_name="out2.json")
    original_round_folds = cpm.round_folds
    monkeypatch.setattr(
        cpm,
        "round_folds",
        lambda rounds: original_round_folds(rounds) + [("empty", [], [0])],
    )
    monkeypatch.setattr(cpm, "nn_distance", lambda train, test: [])
    monkeypatch.setattr(sys, "argv", ["composition_parameter_model.py", "--quick"])
    assert cpm.main() == 0
    payload = json.loads((tmp_path / "out2.json").read_text(encoding="utf-8"))
    assert payload["results"]["r"]["distanceToTraining"] == {"a": None, "b": None}


def test_r32_cpm_main_m9_unavailable(monkeypatch, tmp_path):
    compounds = ["Xylose", "Sucrose", "Glycerol", "Maltose"]
    families = {
        "Xylose": {"conditions": [f"C{i}" for i in range(10)]},
        "Sucrose": {"conditions": [f"C{i}" for i in range(10, 20)]},
        "Glycerol": {"conditions": [f"C{i}" for i in range(20, 30)]},
        "(none)": {"conditions": []},
    }
    _cpm_configure_main(monkeypatch, tmp_path, compounds, families, out_name="out3.json")
    monkeypatch.setattr(sys, "argv", ["composition_parameter_model.py", "--quick"])
    assert cpm.main() == 0
    payload = json.loads((tmp_path / "out3.json").read_text(encoding="utf-8"))
    assert payload["coverage"]["m9"] == {
        "available": False,
        "reason": "no M9 component matched a column name",
    }


# ---------------------------------------------------------------------------
# shape_models
# ---------------------------------------------------------------------------
def _shape_fake_fit(name, times, values):
    parameters = {
        "psi": 0.9,
        "log10F0": -3.0,
        "lag": 2.0,
        "nu": 0.0,
        "log10N0": 4.0,
    }
    fractions = sm.shape(name, parameters, times) or [0.5] * len(times)
    baseline, scale = 0.05, 0.3
    predicted = [baseline + scale * fraction for fraction in fractions]
    return {
        "form": name,
        "parameters": {**parameters, "baseline": baseline, "scale": scale},
        "sse": 0.01,
        "rmse": 0.1,
        "converged": True,
        "parameterCount": 4,
        "predicted": predicted,
        "fractions": fractions,
    }


def _shape_curves(
    n,
    condition="C1",
    round_id="Round01",
    times=(0.0, 1.0, 2.0, 3.0),
    offset=0.0,
    identical=False,
):
    curves = []
    for index in range(n):
        if identical:
            values = [0.1 + 0.05 * time for time in times]
        else:
            values = [
                0.1 + offset + 0.01 * index + 0.8 / (1.0 + math.exp(-1.2 * (time - 1.5)))
                for time in times
            ]
        curves.append(
            {
                "unit": f"U{index}",
                "condition": condition,
                "round": round_id,
                "times": list(times),
                "values": values,
            }
        )
    return curves


def test_r32_shape_models_saturation_invalid_domains_and_overflow():
    assert sm.shape("logistic", {"psi": 1.0, "log10F0": -0.3}, [-800.0]) == [0.0]
    assert sm.shape("logistic", {"psi": 1.0, "log10F0": -0.3}, [800.0]) == [1.0]
    assert sm.shape("richards", {"psi": 1.0, "lag": 0.0, "nu": -0.5}, [-10.0]) is None
    assert (
        sm.shape("baranyi-roberts", {"psi": 2.0, "lag": -1.0, "log10N0": 4.0}, [-1.0])
        is None
    )
    assert (
        sm.shape("delayed-logistic", {"psi": 1.0, "log10F0": 0.0, "lag": 0.0}, [1.0])
        is None
    )
    assert sm.shape(
        "delayed-logistic", {"psi": 1.0, "log10F0": -305.0, "lag": 0.0}, [0.5]
    ) == [0.0]
    assert sm.shape(
        "delayed-logistic", {"psi": 1.0, "log10F0": -0.3, "lag": 0.0}, [800.0]
    ) == [1.0]
    assert sm.shape(
        "baranyi-roberts", {"psi": 1.0, "lag": 0.0, "log10N0": 4.0}, [0.0, 800.0]
    ) == pytest.approx([1e-5, 1.0])
    assert sm.shape("logistic", {"psi": 0.4, "log10F0": 1000.0}, [0.0]) is None
    assert sm.shape("gompertz", {"psi": 1.0, "lag": 1000.0}, [0.0]) is None


def test_r32_shape_models_linear_fit_degenerate_and_sse_for():
    sse, baseline, scale = sm.linear_fit([1.0, 2.0, 3.0], [0.2, 0.2, 0.2])
    assert sse == pytest.approx(2.0)
    assert baseline == pytest.approx(2.0)
    assert scale == 0.0
    sse, baseline, scale = sm.linear_fit([0.1, 0.3, 0.5], [0.0, 0.5, 1.0])
    assert sse == pytest.approx(0.0, abs=CLOSED_FORM)
    assert baseline == pytest.approx(0.1)
    assert scale == pytest.approx(0.4)
    assert sm.sse_for("logistic", {"psi": 1.0, "log10F0": 0.0}, [0.0], [0.0]) == float(
        "inf"
    )


def test_r32_shape_models_load_curves_defaults_and_sorting(monkeypatch, tmp_path):
    dataset = tmp_path / "demo"
    dataset.mkdir()
    document = {
        "metadata": {"conditionId": "Cmeta"},
        "observations": [
            {"independentUnitId": "U1", "timeHours": 1.0, "value": 0.2},
            {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {
                "roundId": "R1",
                "conditionId": "C1",
                "independentUnitId": "U2",
                "timeHours": 0.0,
                "value": 0.3,
            },
        ],
    }
    (dataset / "demo.json").write_text(json.dumps(document), encoding="utf-8")
    fallback = tmp_path / "fallback"
    fallback.mkdir()
    fallback_document = {
        "metadata": {},
        "observations": [
            {"independentUnitId": "U9", "timeHours": 0.0, "value": 0.5},
        ],
    }
    (fallback / "fallback.json").write_text(
        json.dumps(fallback_document), encoding="utf-8"
    )
    monkeypatch.setattr(sm, "DATASETS", tmp_path)
    curves = sm.load_curves("demo")
    assert curves == [
        {"round": "R1", "condition": "C1", "unit": "U2", "times": [0.0], "values": [0.3]},
        {
            "round": "single",
            "condition": "Cmeta",
            "unit": "U1",
            "times": [0.0, 1.0],
            "values": [0.1, 0.2],
        },
    ]
    fallback_curves = sm.load_curves("fallback")
    assert fallback_curves == [
        {
            "round": "single",
            "condition": "single",
            "unit": "U9",
            "times": [0.0],
            "values": [0.5],
        },
    ]


def test_r32_shape_models_evaluate_holdout_normal_and_empty(monkeypatch):
    monkeypatch.setattr(sm, "fit_form", _shape_fake_fit)
    monkeypatch.setattr(sm, "FORMS", {"logistic": sm.FORMS["logistic"]})
    curves = _shape_curves(6)
    result = sm.evaluate_holdout("G", curves)
    assert result["group"] == "G"
    assert result["curveCount"] == 6
    assert result["trainCurves"] == 4
    assert result["holdoutCurves"] == 2
    assert result["betweenCurveFloor"] >= 0.0
    arm = result["forms"]["logistic"]["meanCurveArm"]
    assert set(arm) == {"rmse", "inSampleMeanCurveRmse", "converged", "parameters"}
    assert math.isfinite(arm["rmse"])
    assert arm["inSampleMeanCurveRmse"] == 0.1
    assert arm["converged"] is True
    assert arm["parameters"]["baseline"] == 0.05
    single = sm.evaluate_holdout("One", curves[:1])
    assert single["curveCount"] == 1
    assert single["trainCurves"] == 0
    assert single["holdoutCurves"] == 1
    empty = sm.evaluate_holdout("E", [])
    assert empty["curveCount"] == 0
    assert empty["trainCurves"] == 0
    assert empty["holdoutCurves"] == 0
    assert math.isnan(empty["betweenCurveFloor"])
    assert math.isnan(empty["forms"]["logistic"]["meanCurveArm"]["rmse"])


def test_r32_shape_models_evaluate_panel_skips_quick_and_empty(monkeypatch):
    monkeypatch.setattr(sm, "fit_form", _shape_fake_fit)
    monkeypatch.setattr(sm, "FORMS", {"logistic": sm.FORMS["logistic"]})
    monkeypatch.setattr(sm, "K_VALUES", (1,))
    panel = _shape_curves(4, condition="C1") + _shape_curves(3, condition="C2")
    results = sm.evaluate_panel(panel, quick=False)
    assert set(results) == {"1"}
    block = results["1"]
    assert len(block["conditions"]) == 1
    row = block["conditions"][0]
    assert row["holdoutCurves"] == 1
    assert row["meanBaseline"]["rmse"] > 0.0
    form = row["forms"]["logistic"]
    assert set(form) == {"rmse", "converged", "parameters", "band"}
    assert form["converged"] is True
    assert math.isfinite(form["rmse"])
    assert form["band"]["targetCoverage"] == pytest.approx(2.0 / 3.0)
    assert form["band"]["curves"] == 1
    assert form["band"]["empiricalCoverage"] in (0.0, 1.0)
    assert set(block["pooled"]["logistic"]) == {"rmse", "coverage"}
    assert block["meanBaselinePooled"] > 0.0
    panel7 = []
    for index in range(7):
        panel7.extend(_shape_curves(4, condition=f"C{index}", offset=0.01 * index))
    quick_results = sm.evaluate_panel(panel7, quick=True)
    assert len(quick_results["1"]["conditions"]) == 6
    identical = _shape_curves(4, condition="C1", identical=True)
    identical_results = sm.evaluate_panel(identical, quick=False)
    identical_row = identical_results["1"]["conditions"][0]
    assert identical_row["meanBaseline"]["rmse"] == 0.0
    assert identical_row["forms"]["logistic"]["band"]["empiricalCoverage"] == 1.0
    assert identical_results["1"]["meanBaselinePooled"] == 0.0
    single_results = sm.evaluate_panel(_shape_curves(1, condition="C1"), quick=False)
    assert single_results["1"]["conditions"] == []
    assert single_results["1"]["pooled"]["logistic"]["coverage"] is None
    assert single_results["1"]["meanBaselinePooled"] == 0.0
    monkeypatch.setattr(sm, "CALIBRATION_CURVES", 0)
    zero_calibration = sm.evaluate_panel(_shape_curves(2, condition="C1"), quick=False)
    band = zero_calibration["1"]["conditions"][0]["forms"]["logistic"]["band"]
    assert math.isnan(band["radius"])
    assert band["targetCoverage"] == 0.0
    assert band["empiricalCoverage"] == 0.0


def test_r32_shape_models_phase_analysis_phases_and_empty(monkeypatch):
    def phase_fit(name, times, values):
        fractions = [0.05, 0.3, 0.7, 0.99, 1.0]
        predicted = [0.1 + 0.2 * fraction for fraction in fractions]
        return {
            "form": name,
            "parameters": {
                "baseline": 0.1,
                "scale": 0.2,
                "psi": 0.9,
                "log10F0": -3.0,
                "lag": 2.0,
                "nu": 0.0,
                "log10N0": 4.0,
            },
            "sse": 0.01,
            "rmse": 0.02,
            "converged": True,
            "parameterCount": 4,
            "predicted": predicted,
            "fractions": fractions,
        }

    monkeypatch.setattr(sm, "fit_form", phase_fit)
    curves = [
        {
            "unit": "U0",
            "condition": "C1",
            "round": "R",
            "times": [0, 1, 2, 3, 4],
            "values": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
        {
            "unit": "U1",
            "condition": "C1",
            "round": "R",
            "times": [0, 1, 2, 3, 4],
            "values": [0.12, 0.22, 0.32, 0.42, 0.52],
        },
    ]
    result = sm.phase_analysis(curves, "G")
    assert result["group"] == "G"
    assert result["meanCurveRmse"] == 0.02
    per_phase = result["perPhase"]
    names = ("lag", "exponential", "transition", "plateau")
    assert set(per_phase) == set(names)
    assert [per_phase[name]["timePoints"] for name in names] == [1, 1, 1, 2]
    assert [per_phase[name]["observationCount"] for name in names] == [2, 2, 2, 4]
    for name in names:
        assert per_phase[name]["modelBias"] is not None
        assert math.isfinite(per_phase[name]["modelBias"])
        assert math.isfinite(per_phase[name]["modelRmse"])
        assert per_phase[name]["shapeGap"] is not None
        assert math.isfinite(per_phase[name]["shapeGap"])
        assert math.isfinite(per_phase[name]["shapeGapRmse"])

    def flat_fit(name, times, values):
        fractions = [0.05] * len(times)
        predicted = [0.1 + 0.2 * fraction for fraction in fractions]
        return {
            "form": name,
            "parameters": {
                "baseline": 0.1,
                "scale": 0.2,
                "psi": 0.9,
                "log10F0": -3.0,
                "lag": 2.0,
                "nu": 0.0,
                "log10N0": 4.0,
            },
            "sse": 0.01,
            "rmse": 0.02,
            "converged": True,
            "parameterCount": 4,
            "predicted": predicted,
            "fractions": fractions,
        }

    monkeypatch.setattr(sm, "fit_form", flat_fit)
    flat = sm.phase_analysis(curves, "G")
    assert flat["perPhase"]["lag"]["timePoints"] == 5
    assert flat["perPhase"]["lag"]["observationCount"] == 10
    for name in ("exponential", "transition", "plateau"):
        entry = flat["perPhase"][name]
        assert entry["timePoints"] == 0
        assert entry["observationCount"] == 0
        assert entry["modelBias"] is None
        assert entry["shapeGap"] is None
        assert math.isnan(entry["modelRmse"])
        assert math.isnan(entry["shapeGapRmse"])


def test_r32_shape_models_build_full_and_zero_baseline(monkeypatch, tmp_path):
    audit = {
        "summary": {"readNoiseUpperBound": 0.002},
        "datasets": {
            "figshare-cond00007-cross-round-v1": {
                "mismatchResidual": {"pooledRmse": 0.01}
            }
        },
    }
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    monkeypatch.setattr(sm, "SIGMA_AUDIT", audit_path)
    monkeypatch.setattr(sm, "fit_form", _shape_fake_fit)
    monkeypatch.setattr(sm, "FORMS", {"logistic": sm.FORMS["logistic"]})
    monkeypatch.setattr(sm, "K_VALUES", (1,))

    def loader(identical=False, mixed=False):
        def fake_load_curves(name):
            if name == "figshare-cond00003-replicates-v1":
                return _shape_curves(
                    6, condition="C1", round_id="Round01", identical=identical
                )
            if name == "figshare-cond00007-cross-round-v1":
                return _shape_curves(
                    3, condition="C1", round_id="Round01", identical=identical
                ) + _shape_curves(
                    3, condition="C1", round_id="Round02", identical=identical
                )
            if mixed:
                return _shape_curves(4, condition="C1", identical=True) + _shape_curves(
                    4, condition="C2", offset=0.05
                )
            return _shape_curves(
                4, condition="C1", identical=identical
            ) + _shape_curves(4, condition="C2", offset=0.05, identical=identical)

        return fake_load_curves

    monkeypatch.setattr(sm, "load_curves", loader())
    document = sm.build(quick=True)
    assert document["kind"] == "ecolab.accuracy-shape-models"
    assert document["schemaVersion"] == "1.0.0"
    assert document["quick"] is True
    assert document["inputs"]["datasets"] == {
        "cond00003": 6,
        "cond00007": 6,
        "panel": 8,
    }
    assert document["inputs"]["forms"] == {"logistic": 4}
    assert document["inputs"]["readNoiseUpperBound"] == 0.002
    assert document["inputs"]["misfitResidual"] == 0.01
    assert document["inputs"]["calibrationCurves"] == 2
    assert document["inputs"]["kValues"] == [1]
    assert set(document["holdout"]) == {
        "cond00003",
        "cond00007-Round01",
        "cond00007-Round02",
    }
    assert set(document["phases"]) == {
        "cond00003",
        "cond00007",
        "panel-C1",
        "panel-C2",
    }
    assert set(document["panel"]) == {"1"}
    assert len(document["panel"]["1"]["conditions"]) == 2
    verdict = document["verdicts"]["1"]["logistic"]
    assert set(verdict) == {
        "pooledRatio",
        "medianRatio",
        "fractionNotWorseThanBaseline",
        "amplitudeMet",
    }
    assert verdict["pooledRatio"] > 0.0
    assert verdict["medianRatio"] > 0.0
    assert 0.0 <= verdict["fractionNotWorseThanBaseline"] <= 1.0
    assert isinstance(verdict["amplitudeMet"], bool)
    assert document["applied"] is False
    monkeypatch.setattr(sm, "load_curves", loader(identical=True))
    zero = sm.build(quick=True)
    assert zero["panel"]["1"]["meanBaselinePooled"] == 0.0
    assert zero["verdicts"]["1"]["logistic"] == {
        "pooledRatio": None,
        "medianRatio": None,
        "fractionNotWorseThanBaseline": None,
        "amplitudeMet": None,
    }
    monkeypatch.setattr(sm, "load_curves", loader(mixed=True))
    mixed = sm.build(quick=True)
    bases = [row["meanBaseline"]["rmse"] for row in mixed["panel"]["1"]["conditions"]]
    assert bases[0] == 0.0
    assert bases[1] > 0.0
    mixed_verdict = mixed["verdicts"]["1"]["logistic"]
    assert mixed_verdict["medianRatio"] is not None
    assert mixed_verdict["fractionNotWorseThanBaseline"] is not None
    assert mixed_verdict["pooledRatio"] is not None


def test_r32_shape_models_main_write_and_check(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(sm, "ROOT", tmp_path)
    out = tmp_path / "out.json"
    monkeypatch.setattr(sm, "OUT", out)
    document = {
        "holdout": {
            "g": {
                "meanBaseline": {"holdoutRmse": 0.1},
                "forms": {"logistic": {"meanCurveArm": {"rmse": 0.05}}},
            }
        },
        "verdicts": {"1": {"logistic": {"pooledRatio": 0.5}}},
        "extra": float("nan"),
    }
    calls = []

    def fake_build(quick=False):
        calls.append(quick)
        return document

    monkeypatch.setattr(sm, "build", fake_build)
    monkeypatch.setattr(sys, "argv", ["shape_models.py", "--quick"])
    sm.main()
    assert calls == [True]
    expected = (
        json.dumps(sm.sanitize(document), indent=2, ensure_ascii=False, allow_nan=False)
        + "\n"
    )
    assert out.read_text(encoding="utf-8") == expected
    assert "null" in expected
    assert "NaN" not in expected
    printed = capsys.readouterr().out
    assert "holdout RMSE" in printed
    assert "wrote out.json" in printed
    monkeypatch.setattr(sys, "argv", ["shape_models.py", "--check"])
    sm.main()
    assert calls == [True, False]
    assert "reproduce" in capsys.readouterr().out
    out.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        sm.main()
    assert "do not reproduce" in str(excinfo.value)


# ---------------------------------------------------------------------------
# hierarchical_few_curve
# ---------------------------------------------------------------------------
def _hfc_synthetic_panel():
    times = [0.0, 1.0, 2.0, 3.0]
    bases = [
        [0.10, 0.50, 0.80, 1.50],
        [0.13, 0.55, 0.85, 1.60],
        [0.08, 0.48, 0.90, 1.45],
    ]
    offsets = [
        [0.010, 0.000, 0.000, 0.000],
        [0.000, 0.020, 0.000, 0.000],
        [0.000, 0.000, 0.030, 0.000],
        [0.000, 0.000, 0.000, 0.040],
        [0.005, -0.010, 0.015, -0.020],
    ]
    conditions = {}
    fitted = {}
    for index, base in enumerate(bases):
        condition_id = f"C{index}"
        parameters = [[a + b for a, b in zip(base, offset)] for offset in offsets]
        fitted[condition_id] = parameters
        conditions[condition_id] = [
            [(time, logistic(time, *parameter)) for time in times]
            for parameter in parameters
        ]
    return times, conditions, fitted


def test_r32_hfc_load_panel_orders_units_and_conditions(monkeypatch, tmp_path):
    document = {
        "observations": [
            {"conditionId": "C2", "independentUnitId": "U2", "timeHours": 1.0, "value": 4},
            {"conditionId": "C1", "independentUnitId": "U1", "timeHours": 1.0, "value": 2},
            {"conditionId": "C2", "independentUnitId": "U1", "timeHours": 0.0, "value": 1},
            {"conditionId": "C1", "independentUnitId": "U2", "timeHours": 0.0, "value": 3},
            {"conditionId": "C1", "independentUnitId": "U1", "timeHours": 0.0, "value": 1},
            {"conditionId": "C2", "independentUnitId": "U2", "timeHours": 0.0, "value": 2},
            {"conditionId": "C1", "independentUnitId": "U2", "timeHours": 1.0, "value": 4},
            {"conditionId": "C2", "independentUnitId": "U1", "timeHours": 1.0, "value": 3},
        ]
    }
    panel_path = tmp_path / "panel.json"
    panel_path.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(hfc, "PANEL", panel_path)
    times, conditions = hfc.load_panel()
    assert times == [0.0, 1.0]
    assert set(conditions) == {"C1", "C2"}
    assert conditions["C1"] == [
        [(0.0, 1.0), (1.0, 2.0)],
        [(0.0, 3.0), (1.0, 4.0)],
    ]
    assert conditions["C2"] == [
        [(0.0, 1.0), (1.0, 3.0)],
        [(0.0, 2.0), (1.0, 4.0)],
    ]
    assert all(
        isinstance(value, float)
        for curves in conditions.values()
        for curve in curves
        for _, value in curve
    )


def test_r32_hfc_invert_nonsingular_and_singular():
    inverse = hfc.invert([[2, 1], [1, 3]])
    assert inverse[0] == pytest.approx([0.6, -0.2])
    assert inverse[1] == pytest.approx([-0.2, 0.4])
    assert hfc.invert([[1, 2], [2, 4]]) is None
    assert hfc.invert([[0, 0], [0, 0]]) is None
    assert hfc.invert([[1, 0], [0, 1]]) == [[1.0, 0.0], [0.0, 1.0]]


def test_r32_hfc_fit_curve_multistart_bounds_and_span_floor(monkeypatch):
    records = []

    def fake_nelder_mead(objective, start, steps, max_iterations=4000):
        value = objective(start)
        records.append((list(start), list(steps), value))
        return list(start), value, True

    monkeypatch.setattr(hfc, "nelder_mead", fake_nelder_mead)
    points = [(0.0, 0.1), (1.0, 0.4), (2.0, 0.8), (3.0, 0.9)]
    parameters = hfc.fit_curve(points)
    assert len(records) == 27
    assert all(
        steps == pytest.approx([0.16, 0.16, 0.3, 2.0]) for _, steps, _ in records
    )
    starts = [start for start, _, _ in records]
    assert any(start == pytest.approx([0.1, 0.48, 0.3, -1.0]) for start in starts)
    assert any(start == pytest.approx([0.1, 1.12, 1.5, 5.0]) for start in starts)
    best_start = min(records, key=lambda item: item[2])[0]
    assert parameters == hfc.clamp(best_start)
    assert all(
        low <= value <= high
        for value, (low, high) in zip(parameters, hfc.PARAMETER_BOUNDS)
    )
    records.clear()
    flat = [(0.0, 0.5), (1.0, 0.5), (2.0, 0.5)]
    flat_parameters = hfc.fit_curve(flat)
    assert len(records) == 27
    assert all(
        steps == pytest.approx([0.0002, 0.0002, 0.3, 2.0]) for _, steps, _ in records
    )
    assert all(
        low <= value <= high
        for value, (low, high) in zip(flat_parameters, hfc.PARAMETER_BOUNDS)
    )
    calls = {"count": 0}

    def out_of_bounds_nelder_mead(objective, start, steps, max_iterations=4000):
        calls["count"] += 1
        objective(start)
        if calls["count"] == 1:
            return [-5.0, 10.0, 100.0, -10.0], 0.0, True
        return list(start), 1.0, True

    monkeypatch.setattr(hfc, "nelder_mead", out_of_bounds_nelder_mead)
    clamped = hfc.fit_curve(points)
    assert clamped == [0.0, 2.0, 5.0, 0.0]
    monkeypatch.setattr(
        hfc,
        "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: (list(start), 0.0, True),
    )
    fitted = hfc.fit_condition([points, points])
    assert len(fitted) == 2
    assert all(len(vector) == 4 for vector in fitted)
    assert all(
        low <= value <= high
        for vector in fitted
        for value, (low, high) in zip(vector, hfc.PARAMETER_BOUNDS)
    )


def test_r32_hfc_select_and_fit_all(monkeypatch):
    assert hfc.select(["a", "b", "c"], 2) == (["a", "b"], ["c"])
    assert hfc.select(["a", "b"], 0) == ([], ["a", "b"])
    assert hfc.select(["a"], 5) == (["a"], [])
    assert hfc.select([], 1) == ([], [])
    monkeypatch.setattr(
        hfc,
        "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: (list(start), 0.0, True),
    )
    points = [(0.0, 0.1), (1.0, 0.4), (2.0, 0.8), (3.0, 0.9)]
    fitted = hfc.fit_all({"C1": [points], "C2": [points, points]})
    assert set(fitted) == {"C1", "C2"}
    assert len(fitted["C1"]) == 1
    assert len(fitted["C2"]) == 2
    assert all(len(vector) == 4 for group in fitted.values() for vector in group)


def test_r32_hfc_evaluate_k1_k2_full_paths():
    times, conditions, fitted = _hfc_synthetic_panel()
    folds_k1 = hfc.evaluate(times, conditions, 1, fitted)
    assert len(folds_k1) == 3
    assert [fold["conditionId"] for fold in folds_k1] == ["C0", "C1", "C2"]
    for fold in folds_k1:
        assert fold["k"] == 1
        assert fold["coverage"] is None
        assert fold["odResidualVariance"] >= 0.0
        assert len(fold["posteriorParameters"]) == 4
        assert set(fold["macroRmse"]) == {
            "training_mean",
            "hierarchicalParameter",
            "hierarchicalTimewise",
            "oracleConditionMean",
        }
        assert all(
            math.isfinite(value) and value >= 0.0
            for value in fold["macroRmse"].values()
        )
    folds_k2 = hfc.evaluate(times, conditions, 2, fitted)
    assert len(folds_k2) == 3
    for fold in folds_k2:
        coverage = fold["coverage"]
        assert coverage is not None
        assert coverage["total"] == 12
        assert 0 <= coverage["covered"] <= coverage["total"]
        assert 0.0 <= coverage["coverage"] <= 1.0
        assert coverage["meanHalfWidth"] >= 0.0
        assert fold["odResidualVariance"] >= 0.0
        assert len(fold["posteriorParameters"]) == 4


def test_r32_hfc_evaluate_covariance_inversion_failures(monkeypatch):
    times = [0.0, 1.0, 2.0, 3.0]
    identical = [0.1, 0.5, 1.0, 2.0]
    conditions = {
        "C0": [[(time, logistic(time, *identical)) for time in times] for _ in range(2)],
        "C1": [[(time, logistic(time, *identical)) for time in times] for _ in range(2)],
    }
    fitted = {
        "C0": [list(identical), list(identical)],
        "C1": [list(identical), list(identical)],
    }
    with pytest.raises(SystemExit, match="covariance inversion failed"):
        hfc.evaluate(times, conditions, 1, fitted)
    distinct = {
        "C0": [[0.10, 0.50, 0.80, 1.50], [0.12, 0.55, 0.85, 1.60]],
        "C1": [[0.09, 0.48, 0.90, 1.45], [0.11, 0.52, 0.88, 1.55]],
    }
    conditions2 = {
        condition_id: [
            [(time, logistic(time, *parameter)) for time in times]
            for parameter in parameters
        ]
        for condition_id, parameters in distinct.items()
    }
    calls = {"count": 0}

    def failing_invert(matrix):
        calls["count"] += 1
        if calls["count"] == 3:
            return None
        return [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]

    monkeypatch.setattr(hfc, "invert", failing_invert)
    with pytest.raises(SystemExit, match="posterior covariance inversion failed"):
        hfc.evaluate(times, conditions2, 1, distinct)
    assert calls["count"] == 3


def test_r32_hfc_main_absolute_relative_and_outside_paths(
    monkeypatch, tmp_path, capsys
):
    repo = tmp_path / "repo"
    derived = repo / "data" / "derived"
    derived.mkdir(parents=True)
    baseline_path = derived / "accuracy-baseline.json"
    baseline_path.write_text(
        json.dumps(
            {"preRegisteredThresholds": {"B3": {"numericBar": {"maxAllowedRmse": 0.00514}}}}
        ),
        encoding="utf-8",
    )
    (derived / "accuracy-k-shot.json").write_text(
        json.dumps(
            {
                "results": [
                    {"k": 1, "summary": {"logistic": {"macroRmseMean": 0.01}}},
                    {"k": 2, "summary": {"logistic": {"macroRmseMean": 0.009}}},
                ]
            }
        ),
        encoding="utf-8",
    )
    times, conditions, fitted = _hfc_synthetic_panel()
    monkeypatch.setattr(hfc, "ROOT", repo)
    monkeypatch.setattr(hfc, "BASELINE", baseline_path)
    monkeypatch.setattr(hfc, "load_panel", lambda: (times, conditions))
    monkeypatch.setattr(hfc, "fit_all", lambda conds: fitted)
    monkeypatch.setattr(hfc, "K_VALUES", (1, 2))
    out = repo / "out.json"
    monkeypatch.setattr(sys, "argv", ["hierarchical_few_curve.py", "--json-out", str(out)])
    hfc.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-hierarchical"
    assert payload["schemaVersion"] == "1.0.0"
    assert set(payload["results"]) == {"1", "2"}
    assert payload["results"]["1"]["coverageEstimable"] is False
    assert payload["results"]["2"]["coverageEstimable"] is True
    assert payload["results"]["2"]["coverage"]["level"] == pytest.approx(2.0 / 3.0)
    assert payload["results"]["2"]["coverage"]["points"] > 0
    assert set(payload["verdict"]) == {"rmseBarMet", "coverageBarMet", "passed", "note"}
    assert payload["preRegistered"] == {"numericBar": {"maxAllowedRmse": 0.00514}}
    assert payload["protocol"]["parameters"] == list(hfc.PARAMETER_NAMES)
    summary = payload["results"]["1"]["summary"]
    assert set(summary) == {
        "training_mean",
        "hierarchicalParameter",
        "hierarchicalTimewise",
        "oracleConditionMean",
        "logistic",
        "hierarchicalParameterBeatsBaselineBy",
        "hierarchicalTimewiseBeatsBaselineBy",
        "oracleConditionMeanBeatsBaselineBy",
        "hierarchicalBeatsBaselineBy",
    }
    printed = capsys.readouterr().out
    assert "coverage not estimable" in printed
    assert "wrote out.json" in printed
    assert "PASS:" in printed
    monkeypatch.setattr(
        sys, "argv", ["hierarchical_few_curve.py", "--json-out", "nested/hier.json"]
    )
    hfc.main()
    nested = repo / "nested" / "hier.json"
    assert nested.exists()
    assert (
        json.loads(nested.read_text(encoding="utf-8"))["kind"]
        == "ecolab.accuracy-hierarchical"
    )
    outside = tmp_path / "outside" / "hier.json"
    monkeypatch.setattr(
        sys, "argv", ["hierarchical_few_curve.py", "--json-out", str(outside)]
    )
    hfc.main()
    assert outside.exists()
    outside_printed = capsys.readouterr().out
    assert "wrote" in outside_printed
    assert str(outside) in outside_printed


def test_r32_hfc_main_entry_runpy(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "path", list(sys.path))
    times, conditions, fitted = _hfc_synthetic_panel()
    observations = []
    for condition_id, curves in conditions.items():
        for unit_index, curve in enumerate(curves):
            for time, value in curve:
                observations.append(
                    {
                        "conditionId": condition_id,
                        "independentUnitId": f"U{unit_index}",
                        "timeHours": time,
                        "value": value,
                    }
                )
    panel_document = {"observations": observations}
    baseline_document = {
        "preRegisteredThresholds": {"B3": {"numericBar": {"maxAllowedRmse": 0.00514}}}
    }
    k_shot_document = {
        "results": [
            {"k": 1, "summary": {"logistic": {"macroRmseMean": 0.01}}},
            {"k": 2, "summary": {"logistic": {"macroRmseMean": 0.009}}},
            {"k": 4, "summary": {"logistic": {"macroRmseMean": 0.008}}},
        ]
    }
    presets = [parameter for parameters in fitted.values() for parameter in parameters]
    k_shot_module = sys.modules["k_shot_prediction"]
    counter = {"calls": 0}

    def fake_nelder_mead(objective, start, steps, max_iterations=4000):
        index = counter["calls"]
        counter["calls"] += 1
        point = presets[(index // 27) % len(presets)]
        if index % 27 == 0:
            return list(point), 0.0, True
        return list(point), 1.0, True

    monkeypatch.setattr(k_shot_module, "nelder_mead", fake_nelder_mead)
    original_read_text = Path.read_text

    def fake_read_text(self, *args, **kwargs):
        if self.name == "figshare-cross-condition-panel-v1.json":
            return json.dumps(panel_document)
        if self.name == "accuracy-baseline.json":
            return json.dumps(baseline_document)
        if self.name == "accuracy-k-shot.json":
            return json.dumps(k_shot_document)
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    out = tmp_path / "hier.json"
    monkeypatch.setattr(sys, "argv", ["hierarchical_few_curve.py", "--json-out", str(out)])
    runpy.run_path(str(hfc.__file__), run_name="__main__")
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-hierarchical"
    assert set(payload["results"]) == {"1", "2", "4"}
    assert payload["results"]["1"]["coverageEstimable"] is False
    assert payload["results"]["2"]["coverageEstimable"] is True
    assert payload["results"]["4"]["coverageEstimable"] is True
    assert counter["calls"] == 15 * 27


# ---------------------------------------------------------------------------
# smoothing_vs_shape
# ---------------------------------------------------------------------------
def _svs_fake_fit(name, times, values, log10f0=-3.0, nu=0.0):
    parameters = {
        "psi": 0.4,
        "log10F0": log10f0,
        "lag": 0.0,
        "log10N0": 4.0,
        "baseline": 0.1,
        "scale": 0.2,
    }
    if name == "richards":
        parameters["nu"] = nu
    return {
        "converged": True,
        "parameters": parameters,
        "parameterCount": 4,
        "rmse": 0.01,
    }


def _svs_curves(
    n,
    condition="C1",
    times=(0.0, 1.0, 2.0),
    offset=0.0,
    identical=False,
    round_id="Round01",
):
    curves = []
    for index in range(n):
        if identical:
            values = [0.1 + 0.05 * time for time in times]
        else:
            values = [
                0.1 + offset + 0.01 * index + 0.5 / (1.0 + math.exp(-1.2 * (time - 1.0)))
                for time in times
            ]
        curves.append(
            {
                "unit": f"U{index}",
                "condition": condition,
                "round": round_id,
                "times": list(times),
                "values": values,
            }
        )
    return curves


def test_r32_svs_evaluate_condition_methods_bands_and_empty_groups(monkeypatch):
    monkeypatch.setattr(svs.shape_models, "fit_form", _svs_fake_fit)
    train = _svs_curves(2, condition="C1", times=(0.0, 1.0, 2.0))
    calibration = _svs_curves(2, condition="C1", times=(0.0, 1.0, 2.0), offset=0.02)
    holdout = _svs_curves(2, condition="C1", times=(0.0, 1.0, 2.0, 3.0), offset=0.04)
    row = svs.evaluate_condition(train, calibration, holdout)
    assert row["trainCurves"] == 2
    assert row["calibrationCurves"] == 2
    assert row["holdoutCurves"] == 2
    assert math.isfinite(row["betweenCurveFloor"])
    assert row["bandwidth"] in svs.BANDWIDTHS
    assert row["bandwidthRule"] == "leave-one-training-curve-out"
    assert set(row["methods"]) == {"mean", "smooth", "logistic", "richards"}
    expected_parameters = {"mean": 0, "smooth": 1, "logistic": 4, "richards": 4}
    for name, entry in row["methods"].items():
        assert math.isfinite(entry["rmse"])
        assert entry["converged"] is True
        assert entry["parameters"] == expected_parameters[name]
        band = entry["band"]
        assert math.isfinite(band["radius"])
        assert band["targetCoverage"] == pytest.approx(2.0 / 3.0)
        assert band["empiricalCoverage"] in (0.0, 0.5, 1.0)
        assert band["curves"] == 2
    assert row["methods"]["logistic"]["nuAtBound"] is False
    assert row["methods"]["richards"]["nuAtBound"] is False
    monkeypatch.setattr(
        svs.shape_models,
        "fit_form",
        lambda name, times, values: _svs_fake_fit(name, times, values, nu=3.0),
    )
    upper = svs.evaluate_condition(train, calibration, holdout)
    assert upper["methods"]["logistic"]["nuAtBound"] is False
    assert upper["methods"]["richards"]["nuAtBound"] is True
    monkeypatch.setattr(
        svs.shape_models,
        "fit_form",
        lambda name, times, values: _svs_fake_fit(name, times, values, nu=-0.9),
    )
    lower = svs.evaluate_condition(train, calibration, holdout)
    assert lower["methods"]["logistic"]["nuAtBound"] is False
    assert lower["methods"]["richards"]["nuAtBound"] is True
    monkeypatch.setattr(svs.shape_models, "fit_form", _svs_fake_fit)
    empty_calibration = svs.evaluate_condition(train, [], holdout)
    assert math.isnan(empty_calibration["methods"]["mean"]["band"]["radius"])
    assert empty_calibration["methods"]["mean"]["band"]["empiricalCoverage"] == 0.0
    empty_holdout = svs.evaluate_condition(train, calibration, [])
    assert math.isnan(empty_holdout["methods"]["mean"]["rmse"])
    assert empty_holdout["methods"]["mean"]["band"]["empiricalCoverage"] is None
    assert empty_holdout["methods"]["mean"]["band"]["curves"] == 0


def test_r32_svs_evaluate_panel_skip_and_summary(monkeypatch):
    monkeypatch.setattr(svs.shape_models, "fit_form", _svs_fake_fit)
    monkeypatch.setattr(svs, "K_VALUES", (1,))
    monkeypatch.setattr(svs, "REFERENCE_K", ())
    panel = _svs_curves(3, condition="C1") + _svs_curves(5, condition="C2")
    results = svs.evaluate_panel(panel)
    assert set(results) == {"1"}
    block = results["1"]
    assert len(block["conditions"]) == 1
    row = block["conditions"][0]
    assert row["trainCurves"] == 1
    assert row["calibrationCurves"] == 2
    assert row["holdoutCurves"] == 2
    assert set(block["pooled"]) == {"mean", "smooth", "logistic", "richards"}
    for summary in block["pooled"].values():
        assert set(summary) == {"rmse", "convergedFraction", "coverage", "gainVsMean"}
        assert math.isfinite(summary["rmse"])
        assert summary["convergedFraction"] == 1.0
        assert 0.0 <= summary["coverage"] <= 1.0
        assert summary["gainVsMean"] is not None
    skipped = svs.evaluate_panel(_svs_curves(3, condition="C1"))
    assert skipped["1"] == {"conditions": [], "pooled": {}}


def test_r32_svs_evaluate_subsample_skip_and_draws(monkeypatch):
    monkeypatch.setattr(svs.shape_models, "fit_form", _svs_fake_fit)
    monkeypatch.setattr(svs, "SUBSAMPLE_DRAWS", 2)
    monkeypatch.setattr(svs, "SUBSAMPLE_SIZE", 3)
    monkeypatch.setattr(svs, "K_VALUES", (1,))
    monkeypatch.setattr(svs, "REFERENCE_K", ())
    skipped = svs.evaluate_subsample(_svs_curves(5, condition="C1"))
    assert skipped["1"] == {"draws": 0, "conditions": [], "pooled": {}}
    monkeypatch.setattr(svs, "SUBSAMPLE_SIZE", 4)
    drawn = svs.evaluate_subsample(_svs_curves(6, condition="C1"))
    assert drawn["1"]["draws"] == 2
    assert len(drawn["1"]["conditions"]) == 2
    assert set(drawn["1"]["pooled"]) == {"mean", "smooth", "logistic", "richards"}
    monkeypatch.setattr(svs, "K_VALUES", (4,))
    too_small = svs.evaluate_subsample(_svs_curves(6, condition="C1"))
    assert too_small["4"]["draws"] == 0


def test_r32_svs_pooled_arm_skip_none_shape_and_valid(monkeypatch):
    monkeypatch.setattr(
        svs.shape_models,
        "fit_form",
        lambda name, times, values: _svs_fake_fit(name, times, values, log10f0=0.0),
    )
    curves = _svs_curves(5, condition="C1")
    skipped = svs.pooled_arm(curves)
    assert skipped["trainCurves"] == 4
    assert skipped["holdoutCurves"] == 1
    assert set(skipped["forms"]) == {
        "logistic",
        "gompertz",
        "richards",
        "baranyi-roberts",
        "delayed-logistic",
    }
    assert math.isnan(skipped["forms"]["logistic"]["rmse"])
    assert math.isnan(skipped["forms"]["delayed-logistic"]["rmse"])
    for name in ("gompertz", "richards", "baranyi-roberts"):
        assert math.isfinite(skipped["forms"][name]["rmse"])
    for entry in skipped["forms"].values():
        assert entry["converged"] is True
        assert entry["inSampleRmse"] == 0.01
        assert entry["parameters"] == 4
    monkeypatch.setattr(
        svs.shape_models,
        "fit_form",
        lambda name, times, values: _svs_fake_fit(name, times, values, log10f0=-3.0),
    )
    valid = svs.pooled_arm(curves)
    assert all(math.isfinite(entry["rmse"]) for entry in valid["forms"].values())


def test_r32_svs_coverage_causes_skip_and_zero_calibration():
    panel = _svs_curves(10, condition="C1") + _svs_curves(11, condition="C2", offset=0.02)
    result = svs.coverage_causes(panel)
    assert result["conditions"] == 1
    assert len(result["rows"]) == 1
    row = result["rows"][0]
    assert row["condition"] == "C2"
    assert row["c2"]["targetCoverage"] == pytest.approx(2.0 / 3.0)
    assert row["c6"]["targetCoverage"] == pytest.approx(6.0 / 7.0)
    for key in ("c2", "c6"):
        assert 0.0 <= row[key]["empiricalCoverage"] <= 1.0
        assert row[key]["medianCalibrationScore"] > 0.0
        assert row[key]["medianHoldoutScore"] is not None
        assert row[key]["holdoutToCalibrationRatio"] > 0.0
    summary = result["summary"]
    assert set(summary) == {
        "gapWithTwoCalibrationCurves",
        "gapWithSixCalibrationCurves",
        "gapShrankByMoreThanHalf",
        "medianHoldoutToCalibrationRatio",
        "exchangeabilityViolated",
    }
    assert isinstance(summary["gapShrankByMoreThanHalf"], bool)
    assert summary["medianHoldoutToCalibrationRatio"] is not None
    assert isinstance(summary["exchangeabilityViolated"], bool)
    skipped = svs.coverage_causes(_svs_curves(10, condition="C1"))
    assert skipped["conditions"] == 0
    assert skipped["rows"] == []
    assert skipped["summary"]["gapWithTwoCalibrationCurves"] == 1.0
    assert skipped["summary"]["gapWithSixCalibrationCurves"] == 1.0
    assert skipped["summary"]["gapShrankByMoreThanHalf"] is False
    assert skipped["summary"]["medianHoldoutToCalibrationRatio"] is None
    assert skipped["summary"]["exchangeabilityViolated"] is None
    identical = svs.coverage_causes(_svs_curves(11, condition="C1", identical=True))
    identical_row = identical["rows"][0]
    assert identical_row["c2"]["medianCalibrationScore"] == 0.0
    assert identical_row["c6"]["medianCalibrationScore"] == 0.0
    assert "holdoutToCalibrationRatio" not in identical_row["c2"]
    assert "holdoutToCalibrationRatio" not in identical_row["c6"]
    assert identical["summary"]["medianHoldoutToCalibrationRatio"] is None
    assert identical["summary"]["exchangeabilityViolated"] is None


def test_r32_svs_build_documents(monkeypatch, tmp_path):
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(
        json.dumps({"summary": {"readNoiseUpperBound": 0.002}}), encoding="utf-8"
    )
    monkeypatch.setattr(svs, "SIGMA_AUDIT", audit_path)
    monkeypatch.setattr(svs.shape_models, "fit_form", _svs_fake_fit)
    monkeypatch.setattr(svs, "runtime_stamp", lambda: {"python": "test"})
    monkeypatch.setattr(svs, "SUBSAMPLE_DRAWS", 1)
    monkeypatch.setattr(svs, "SUBSAMPLE_SIZE", 4)
    monkeypatch.setattr(svs, "K_VALUES", (1,))
    monkeypatch.setattr(svs, "REFERENCE_K", ())

    def fake_load_curves(name):
        if name == "figshare-cross-condition-panel-v1":
            return _svs_curves(4, condition="C1")
        if name == "figshare-cond00007-cross-round-v1":
            return _svs_curves(4, condition="C1", round_id="Round04")
        return _svs_curves(4, condition="C1")

    monkeypatch.setattr(svs.shape_models, "load_curves", fake_load_curves)
    shape_document, pooled_document, coverage_document = svs.build()
    assert shape_document["kind"] == "ecolab.accuracy-smoothing-vs-shape"
    assert shape_document["schemaVersion"] == "1.0.0"
    assert shape_document["runtime"] == {"python": "test"}
    assert shape_document["inputs"]["bandwidths"] == list(svs.BANDWIDTHS)
    assert shape_document["inputs"]["kValues"] == [1]
    assert shape_document["inputs"]["referenceK"] == []
    assert shape_document["inputs"]["calibrationCurves"] == 2
    assert shape_document["inputs"]["subsampleSeed"] == svs.SUBSAMPLE_SEED
    assert shape_document["inputs"]["subsampleDraws"] == 1
    assert shape_document["inputs"]["subsampleSize"] == 4
    assert shape_document["inputs"]["readNoiseUpperBound"] == 0.002
    assert shape_document["inputs"]["productDefault"] == {
        "curves": 12,
        "training": 8,
        "development": 4,
    }
    assert set(shape_document["panel"]) == {"1"}
    assert len(shape_document["panel"]["1"]["conditions"]) == 1
    assert shape_document["cond00003Subsample"]["1"]["draws"] == 1
    assert shape_document["applied"] is False
    assert pooled_document["kind"] == "ecolab.accuracy-pooled-arm"
    assert pooled_document["cond00003"]["trainCurves"] == 3
    assert pooled_document["cond00003"]["holdoutCurves"] == 1
    assert pooled_document["cond00007Round04"]["trainCurves"] == 3
    assert pooled_document["cond00007Round04"]["holdoutCurves"] == 1
    assert set(pooled_document["cond00003"]["forms"]) == {
        "logistic",
        "gompertz",
        "richards",
        "baranyi-roberts",
        "delayed-logistic",
    }
    assert pooled_document["applied"] is False
    assert coverage_document["kind"] == "ecolab.accuracy-coverage-causes"
    assert coverage_document["result"]["conditions"] == 0
    assert coverage_document["result"]["rows"] == []
    assert set(coverage_document["result"]["summary"]) == {
        "gapWithTwoCalibrationCurves",
        "gapWithSixCalibrationCurves",
        "gapShrankByMoreThanHalf",
        "medianHoldoutToCalibrationRatio",
        "exchangeabilityViolated",
    }
    assert coverage_document["applied"] is False


def test_r32_svs_main_write_sanitize_and_check(monkeypatch, tmp_path, capsys):
    out_shape = tmp_path / "shape.json"
    out_pooled = tmp_path / "pooled.json"
    out_coverage = tmp_path / "coverage.json"
    monkeypatch.setattr(svs, "OUT_SHAPE", out_shape)
    monkeypatch.setattr(svs, "OUT_POOLED", out_pooled)
    monkeypatch.setattr(svs, "OUT_COVERAGE", out_coverage)
    pooled_block = {
        "mean": {"rmse": 0.1, "gainVsMean": 0.0},
        "smooth": {"rmse": 0.09, "gainVsMean": 0.1},
        "logistic": {"rmse": 0.08, "gainVsMean": 0.2},
        "richards": {"rmse": 0.07, "gainVsMean": 0.3},
    }
    shape_document = {
        "panel": {"1": {"pooled": {}}, "2": {"pooled": pooled_block}},
        "cond00003Subsample": {"1": {"pooled": {}}},
        "extra": float("nan"),
    }
    pooled_document = {
        "cond00003": {"forms": {"logistic": {"rmse": 0.1}, "richards": {"rmse": 0.2}}},
        "extra": float("nan"),
    }
    coverage_document = {
        "result": {"summary": {"gapWithTwoCalibrationCurves": 0.1}},
        "extra": float("nan"),
    }
    monkeypatch.setattr(
        svs, "build", lambda: (shape_document, pooled_document, coverage_document)
    )
    monkeypatch.setattr(sys, "argv", ["smoothing_vs_shape.py"])
    svs.main()
    for path in (out_shape, out_pooled, out_coverage):
        assert path.exists()
        written = path.read_text(encoding="utf-8")
        assert "null" in written
        assert "NaN" not in written
        assert json.loads(written)["extra"] is None
    printed = capsys.readouterr().out
    assert "== panel" in printed
    assert "k=2: mean" in printed
    assert "== cond00003" in printed
    assert "pooled arm:" in printed
    assert "coverage causes:" in printed
    calls = []

    def check_ok(path, document):
        calls.append(path)
        return 0

    monkeypatch.setattr(svs, "check_frozen", check_ok)
    monkeypatch.setattr(sys, "argv", ["smoothing_vs_shape.py", "--check"])
    with pytest.raises(SystemExit) as excinfo:
        svs.main()
    assert excinfo.value.code == 0
    assert calls == [out_shape, out_pooled, out_coverage]
    calls.clear()

    def check_mismatch(path, document):
        calls.append(path)
        return 1 if path == out_pooled else 0

    monkeypatch.setattr(svs, "check_frozen", check_mismatch)
    with pytest.raises(SystemExit) as excinfo:
        svs.main()
    assert excinfo.value.code == 1
    assert calls == [out_shape, out_pooled, out_coverage]


def test_r32_svs_main_entry_runpy(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(svs.shape_models, "fit_form", _svs_fake_fit)

    def fake_load_curves(name):
        if name == "figshare-cross-condition-panel-v1":
            return _svs_curves(4, condition="C1")
        if name == "figshare-cond00007-cross-round-v1":
            return _svs_curves(4, condition="C1", round_id="Round04")
        return _svs_curves(4, condition="C1")

    monkeypatch.setattr(svs.shape_models, "load_curves", fake_load_curves)
    monkeypatch.setattr(reproduce, "check_frozen", lambda path, document: 0)
    monkeypatch.setattr(reproduce, "runtime_stamp", lambda: {"python": "test"})
    original_read_text = Path.read_text

    def fake_read_text(self, *args, **kwargs):
        if self.name == "accuracy-sigma-audit.json":
            return json.dumps({"summary": {"readNoiseUpperBound": 0.002}})
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    monkeypatch.setattr(sys, "argv", ["smoothing_vs_shape.py", "--check"])
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(svs.__file__), run_name="__main__")
    assert excinfo.value.code == 0
