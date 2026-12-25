"""R32 覆盖率补强：bridging_correction、n0_information、n0_information_v2 与 k_shot_prediction。

覆盖 R11 基线未覆盖的主要函数、分支与错误路径，并优先闭合 R11 与 R24 合并后的残余未覆盖行：
bridging_correction 的 204、215、250、260、462 行；n0_information 的 67、69、260、375、400 行；
n0_information_v2 的 148、244 行；k_shot_prediction 的 251、254、353、468、473 至 474 行。
k_shot_prediction 的 139 与 244 行为不可达分支，485 行为脚本入口且真实拟合过重，均不强行覆盖。
所有输入为小规模合成数据或确定性桩，使用 tmp_path 与 monkeypatch，不读取仓库真实数据文件，不写入仓库目录。
No implementation code is changed.
"""

import json
import math
import runpy
import statistics
import sys
import types
import warnings
from pathlib import Path

import pytest

from validation.accuracy import bridging_correction as bc
from validation.accuracy import k_shot_prediction as ksp
from validation.accuracy import n0_information as n0i
from validation.accuracy import n0_information_v2 as n0v2
from validation.tools import xlsx_table


def _bridge_curve(condition, round_id, r, r_info=0, K=1.0, K_info=0):
    return {
        "condition": condition,
        "round": round_id,
        "r": r,
        "r_info": r_info,
        "K": K,
        "K_info": K_info,
    }


def _logistic_points(times, psi=0.8, midpoint=6.0, baseline=0.1, scale=0.8):
    return [
        (t, baseline + scale / (1.0 + math.exp(-psi * (t - midpoint))))
        for t in times
    ]


def test_r32_bridging_direction_consistency_single_bridge():
    """单桥对时 sdShift 返回 nan，零位移时多数方向仍为 increase。"""
    single = bc.direction_consistency([("c1", 1.0, 1.2)])
    assert single["positive"] == 1
    assert single["negative"] == 0
    assert single["zero"] == 0
    assert single["majorityDirection"] == "increase"
    assert single["majorityCount"] == 1
    assert single["fraction"] == 1.0
    assert single["meanShift"] == pytest.approx(0.2)
    assert math.isnan(single["sdShift"])
    assert single["meanRelativeShift"] == pytest.approx(0.2)

    flat = bc.direction_consistency([("c1", 1.0, 1.0)])
    assert flat["positive"] == 0
    assert flat["negative"] == 0
    assert flat["zero"] == 1
    assert flat["majorityDirection"] == "increase"
    assert flat["majorityCount"] == 0
    assert flat["fraction"] == 0.0
    assert flat["meanShift"] == 0.0
    assert math.isnan(flat["sdShift"])
    assert flat["meanRelativeShift"] == 0.0


def test_r32_bridging_evaluate_insufficient_bridges():
    """少于 3 个桥对时 additive 与 multiplicative 都不可用，selected 为 None。"""
    two = bc.evaluate([("c1", 1.0, 1.1), ("c2", 1.0, 1.2)], "r R03->R04")
    assert two["endpoint"] == "r R03->R04"
    assert two["selected"] is None
    assert "selectedForm" not in two
    assert "direction" not in two
    expected_two = {
        "available": False,
        "reason": "only 2 bridges; leave-one-out needs at least 3",
    }
    assert two["additive"] == expected_two
    assert two["multiplicative"] == expected_two

    empty = bc.evaluate([], "empty")
    assert empty["endpoint"] == "empty"
    assert empty["selected"] is None
    expected_empty = {
        "available": False,
        "reason": "only 0 bridges; leave-one-out needs at least 3",
    }
    assert empty["additive"] == expected_empty
    assert empty["multiplicative"] == expected_empty


def test_r32_bridging_noise_floor_skips_unreliable_curves():
    """noise_floor 跳过 r_info 非 0 与 r 非正的曲线，并忽略不在 pairs 中的 condition。"""
    curves = [
        _bridge_curve("C1", "R03", 0.40),
        _bridge_curve("C1", "R03", 0.42),
        _bridge_curve("C1", "R04", 0.50),
        _bridge_curve("C1", "R04", 0.52),
        _bridge_curve("C1", "R03", 100.0, r_info=1),
        _bridge_curve("C1", "R04", -0.5),
        _bridge_curve("C9", "R03", 0.30),
    ]
    floor = bc.noise_floor(curves, [("C1", 0.41, 0.51)], "R03", "R04")
    assert floor["available"] is True
    assert floor["bridges"] == 1
    entry = floor["perBridge"][0]
    assert entry["condition"] == "C1"
    assert entry["nSource"] == 2
    assert entry["nTarget"] == 2
    sd_source = statistics.stdev([0.40, 0.42])
    sd_target = statistics.stdev([0.50, 0.52])
    assert entry["sdSource"] == pytest.approx(sd_source)
    assert entry["sdTarget"] == pytest.approx(sd_target)
    assert entry["shiftStandardError"] == pytest.approx(
        math.sqrt(sd_source ** 2 / 2 + sd_target ** 2 / 2)
    )
    assert floor["typicalShiftStandardError"] == pytest.approx(
        entry["shiftStandardError"]
    )


def test_r32_bridging_noise_floor_requires_two_curves_per_round():
    """某桥任一轮可靠曲线少于 2 条时跳过；全部跳过时返回不可用。"""
    curves = [
        _bridge_curve("C1", "R03", 0.40),
        _bridge_curve("C1", "R03", 0.42),
        _bridge_curve("C1", "R04", 0.50),
        _bridge_curve("C1", "R04", 0.52),
        _bridge_curve("C2", "R03", 0.60),
        _bridge_curve("C2", "R04", 0.70),
        _bridge_curve("C2", "R04", 0.72),
        _bridge_curve("C3", "R03", 0.80),
        _bridge_curve("C3", "R03", 0.82),
    ]
    pairs = [("C1", 0.41, 0.51), ("C2", 0.60, 0.71), ("C3", 0.81, 0.90)]
    floor = bc.noise_floor(curves, pairs, "R03", "R04")
    assert floor["available"] is True
    assert floor["bridges"] == 1
    assert [entry["condition"] for entry in floor["perBridge"]] == ["C1"]

    short = bc.noise_floor(curves, pairs[1:], "R03", "R04")
    assert short == {
        "available": False,
        "reason": "no bridge has two or more reliable curves in both rounds",
    }


def test_r32_bridging_main_entrypoint_check(monkeypatch, capsys):
    """以 __main__ 运行 bridging_correction 并传 --check，覆盖入口行且不写文件。"""
    monkeypatch.setattr(sys, "path", list(sys.path))
    header = ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info"]
    rows = [header]
    for ci in range(3):
        for round_id, base in (("Round03", 0.4), ("Round04", 0.5)):
            for ui in range(2):
                rows.append(
                    [
                        f"Curve{ci}{round_id}{ui}",
                        f"{round_id}_{ci}{ui:04d}",
                        f"C{ci}",
                        1.0 + 0.01 * ci,
                        base + 0.01 * ci + 0.001 * ui,
                        0,
                        0,
                    ]
                )
    monkeypatch.setattr(xlsx_table, "read_first_sheet", lambda path: rows)

    real_stat = Path.stat
    real_read_text = Path.read_text
    read_names = []
    writes = []

    def fake_stat(self, *args, **kwargs):
        if self.name == "BW25113_GrowthDataEvaluation.xlsx":
            return types.SimpleNamespace(st_size=2048)
        return real_stat(self, *args, **kwargs)

    def fake_read_text(self, *args, **kwargs):
        read_names.append(self.name)
        if self.name == "accuracy-deposit-structure.json":
            return json.dumps({"crossRound": {"pairwiseOverlap": {"R03-R04": 3}}})
        if self.name == "accuracy-bridging-correction.json":
            return "{}"
        return real_read_text(self, *args, **kwargs)

    def fake_write_text(self, *args, **kwargs):
        writes.append(self)
        raise AssertionError("unexpected write")

    monkeypatch.setattr(Path, "stat", fake_stat)
    monkeypatch.setattr(Path, "read_text", fake_read_text)
    monkeypatch.setattr(Path, "write_text", fake_write_text)
    monkeypatch.setattr(sys, "argv", ["bridging_correction.py", "--check"])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_module(
                "validation.accuracy.bridging_correction", run_name="__main__"
            )
    assert excinfo.value.code == 1
    assert writes == []
    assert "accuracy-deposit-structure.json" in read_names
    assert "accuracy-bridging-correction.json" in read_names
    assert "is out of date with the workbook" in capsys.readouterr().err


def test_r32_n0_information_fraction_saturation():
    """fraction 在指数大于 700 与小于 -700 时分别饱和到 0.0 与 1.0。"""
    assert n0i.fraction(-2000, 0.4, -2) == 0.0
    assert n0i.fraction(2000, 0.4, -2) == 1.0
    assert n0i.fraction(-1740, 0.4, -2) == 0.0
    assert n0i.fraction(1762, 0.4, -2) == 1.0


def test_r32_n0_information_main_rejects_implausible_log10_f0(monkeypatch, tmp_path):
    """main 对超出 `(-8.0, -0.5)` 的 log10_f0 抛 SystemExit，且不写输出文件。"""
    times = [0.5 * i for i in range(24)]
    curve = _logistic_points(times, psi=0.8, midpoint=6.0)
    monkeypatch.setattr(
        n0i, "load_mean_curve", lambda round_id="Round04": (curve, [0.01] * 24, 3)
    )
    for index, bad in enumerate((-0.2, -9.0)):
        monkeypatch.setattr(
            n0i,
            "fit",
            lambda points, fixed_psi=None, bad=bad: ([0.4, bad, 0.1, 0.8], 0.001),
        )
        out = tmp_path / f"bad-{index}.json"
        monkeypatch.setattr(sys, "argv", ["n0_information.py", "--json-out", str(out)])
        with pytest.raises(SystemExit) as excinfo:
            n0i.main()
        message = str(excinfo.value)
        assert "implausible log10 f0" in message
        assert f"{bad:.3f}" in message
        assert not out.exists()


def test_r32_n0_information_main_relative_output_path(monkeypatch, tmp_path, capsys):
    """相对 --json-out 在 ROOT 下解析并写出，输出路径显示为相对路径。"""
    times = [0.5 * i for i in range(24)]
    curve = _logistic_points(times, psi=0.8, midpoint=6.0)
    monkeypatch.setattr(
        n0i, "load_mean_curve", lambda round_id="Round04": (curve, [0.01] * 24, 3)
    )
    monkeypatch.setattr(
        n0i,
        "fit",
        lambda points, fixed_psi=None: (
            [0.4 if fixed_psi is None else fixed_psi, -3.0, 0.1, 0.8],
            0.001,
        ),
    )
    monkeypatch.setattr(n0i, "ROOT", tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["n0_information.py", "--json-out", "relative-out.json"]
    )
    n0i.main()
    out = tmp_path / "relative-out.json"
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-n0-information"
    assert payload["fit"]["curvesAveraged"] == 3
    assert payload["fit"]["points"] == 24
    assert payload["fit"]["parameters"]["psiMax"] == pytest.approx(0.4)
    assert payload["ridgeFit"]["fixedPsi"] == pytest.approx(0.47365)
    assert payload["ridgeFit"]["parameters"]["psiMax"] == pytest.approx(0.47365)
    assert "wrote relative-out.json" in capsys.readouterr().out


def test_r32_n0_information_main_entrypoint(monkeypatch, tmp_path):
    """以 __main__ 运行 n0_information，配合顶层 k_shot_prediction 桩覆盖入口行。"""
    monkeypatch.setattr(sys, "path", list(sys.path))
    times = [0.5 * i for i in range(25)]
    values = [0.1 + 0.8 / (1.0 + math.exp(-0.8 * (t - 6.0))) for t in times]
    observations = []
    for ui, unit in enumerate(("U1", "U2")):
        for t, value in zip(times, values):
            observations.append(
                {
                    "roundId": "Round04",
                    "independentUnitId": unit,
                    "timeHours": t,
                    "value": value + 0.001 * ui,
                }
            )
    document = {"observations": observations}

    top_ksp = sys.modules["k_shot_prediction"]
    monkeypatch.setattr(
        top_ksp,
        "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: (
            list(start),
            objective(start),
            True,
        ),
    )
    real_read_text = Path.read_text
    read_names = []

    def fake_read_text(self, *args, **kwargs):
        read_names.append(self.name)
        if self.name == "figshare-cond00007-cross-round-v1.json":
            return json.dumps(document)
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    out = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", ["n0_information.py", "--json-out", str(out)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        runpy.run_module("validation.accuracy.n0_information", run_name="__main__")
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-n0-information"
    assert payload["fit"]["curvesAveraged"] == 2
    assert payload["fit"]["points"] == 25
    assert payload["fit"]["parameters"]["log10InitialFraction"] == pytest.approx(-2.0)
    assert payload["ridgeFit"]["fixedPsi"] == pytest.approx(0.47365)
    assert "figshare-cond00007-cross-round-v1.json" in read_names


def test_r32_n0_information_v2_build_skips_non_round04_rows(monkeypatch, tmp_path):
    """build 过滤非 Round04 观测；混入 Round03 行与纯 Round04 输入结果一致。"""
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    points = [
        (t, 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5)))) for t in times
    ]
    monkeypatch.setattr(
        n0v2.n0_information,
        "load_mean_curve",
        lambda round_id="Round04": (points, [0.01] * 5, 2),
    )
    monkeypatch.setattr(
        n0v2.n0_information, "fit", lambda pts: ([0.4, -3.0, 0.1, 0.8], 0.001)
    )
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
    monkeypatch.setattr(n0v2, "AUDIT", audit_path)
    monkeypatch.setattr(n0v2, "CURVE_COUNTS", (1, 2))

    round04_rows = [
        {"roundId": "Round04", "independentUnitId": "U1", "timeHours": t, "value": v}
        for t, v in points
    ] + [
        {
            "roundId": "Round04",
            "independentUnitId": "U2",
            "timeHours": t,
            "value": v + 0.01,
        }
        for t, v in points
    ]
    mixed = tmp_path / "mixed.json"
    mixed.write_text(
        json.dumps(
            {
                "observations": [
                    {
                        "roundId": "Round03",
                        "independentUnitId": "A_Round03",
                        "timeHours": t,
                        "value": 999.0,
                    }
                    for t in times
                ]
                + round04_rows
            }
        ),
        encoding="utf-8",
    )
    clean = tmp_path / "clean.json"
    clean.write_text(json.dumps({"observations": round04_rows}), encoding="utf-8")

    monkeypatch.setattr(n0v2.n0_information, "CROSS_ROUND", mixed)
    document = n0v2.build()
    arm = document["arms"]["readNoise"]
    assert arm["1"]["points"] == 5
    assert arm["1"]["curveCount"] == 1
    assert arm["1"]["psiMax"] == pytest.approx(0.4)
    assert arm["1"]["log10InitialFraction"] == pytest.approx(-3.0)
    assert arm["1"]["sigmaPerCurve"] == pytest.approx(0.002)
    assert arm["1"]["sigmaOfMean"] == pytest.approx(0.002)
    assert arm["2"]["sigmaOfMean"] == pytest.approx(0.002 / math.sqrt(2))
    assert "0.3" in arm["1"]["scenarios"]
    assert document["inputs"]["curveCounts"] == [1, 2]

    monkeypatch.setattr(n0v2.n0_information, "CROSS_ROUND", clean)
    clean_document = n0v2.build()
    assert clean_document == document


def test_r32_n0_information_v2_main_entrypoint_check(monkeypatch):
    """以 __main__ 运行 n0_information_v2 并传 --check，覆盖入口行且不写文件。"""
    monkeypatch.setattr(sys, "path", list(sys.path))
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    points = [
        (t, 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5)))) for t in times
    ]
    monkeypatch.setattr(
        n0v2.n0_information,
        "load_mean_curve",
        lambda round_id="Round04": (points, [0.01] * 5, 2),
    )
    monkeypatch.setattr(
        n0v2.n0_information, "fit", lambda pts: ([0.4, -3.0, 0.1, 0.8], 0.001)
    )
    audit = {
        "summary": {"readNoiseUpperBound": 0.002},
        "datasets": {
            "figshare-cond00007-cross-round-v1": {
                "mismatchResidual": {"pooledRmse": 0.01}
            }
        },
    }
    cross = {
        "observations": [
            {
                "roundId": "Round04",
                "independentUnitId": "U1",
                "timeHours": t,
                "value": v,
            }
            for t, v in points
        ]
        + [
            {
                "roundId": "Round04",
                "independentUnitId": "U2",
                "timeHours": t,
                "value": v + 0.01,
            }
            for t, v in points
        ]
    }
    real_read_text = Path.read_text
    read_names = []
    writes = []

    def fake_read_text(self, *args, **kwargs):
        read_names.append(self.name)
        if self.name == "accuracy-sigma-audit.json":
            return json.dumps(audit)
        if self.name == "figshare-cond00007-cross-round-v1.json":
            return json.dumps(cross)
        if self.name == "accuracy-n0-information-v2.json":
            return "{}"
        return real_read_text(self, *args, **kwargs)

    def fake_write_text(self, *args, **kwargs):
        writes.append(self)
        raise AssertionError("unexpected write")

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    monkeypatch.setattr(Path, "write_text", fake_write_text)
    monkeypatch.setattr(sys, "argv", ["n0_information_v2.py", "--check"])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_module(
                "validation.accuracy.n0_information_v2", run_name="__main__"
            )
    assert "does not reproduce the frozen file" in str(excinfo.value)
    assert writes == []
    assert "accuracy-sigma-audit.json" in read_names
    assert "figshare-cond00007-cross-round-v1.json" in read_names
    assert "accuracy-n0-information-v2.json" in read_names


def test_r32_k_shot_identifiability_nonfinite_and_nonpositive_eigenvalues():
    """identifiability 在特征值非有限与最小特征值不大于 0 时返回 None。"""
    tiny = [[1e-310, 0.0], [0.0, 1e-310]]
    assert ksp.cholesky(tiny) is not None
    assert ksp.identifiability(tiny) is None

    near_singular = [
        [1.5965870883729631, 0.8765456634788288],
        [0.8765456634788288, 0.4812341937116164],
    ]
    # Rank-deficient matrix: the correlation eigenvalue is <= 0 under IEEE 754 doubles.
    assert ksp.cholesky(near_singular) is not None
    assert ksp.identifiability(near_singular) is None


def test_r32_k_shot_evaluate_skips_small_conditions_and_empty_identified_only(
    monkeypatch,
):
    """evaluate 跳过曲线数不大于 k 的 condition，并覆盖 identifiedOnly 为空的分支。"""
    times = [0.0, 1.0, 2.0, 3.0]
    conditions = {}
    for ci in range(2):
        conditions[f"C{ci}"] = {
            f"U{ui}": {
                t: 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5))) + 0.01 * ui
                for t in times
            }
            for ui in range(3)
        }
    conditions["Csmall"] = {"U0": {t: 0.2 for t in times}}

    monkeypatch.setattr(ksp, "K_VALUES", (1, 2))
    monkeypatch.setattr(
        ksp,
        "fit",
        lambda model, points: (
            [0.1, 0.8, 0.5, 1.5],
            0.01,
            {
                "converged": True,
                "precision_assessed": True,
                "identified": model == "logistic",
                "condition_number": 10.0 if model == "logistic" else None,
            },
        ),
    )
    results = ksp.evaluate(conditions, "first")
    assert len(results) == 2
    assert [entry["k"] for entry in results] == [1, 2]
    for entry in results:
        assert entry["conditions"] == 2
        assert [row["conditionId"] for row in entry["perCondition"]] == ["C0", "C1"]
        assert set(entry["summary"]) == {"training_mean", "logistic", "gompertz"}
        assert entry["summary"]["logistic"]["conditionNumberQuantiles"]["count"] == 2
        assert entry["summary"]["gompertz"]["conditionNumberQuantiles"] is None
        assert list(entry["identifiedOnly"]) == ["logistic"]
        identified = entry["identifiedOnly"]["logistic"]
        assert identified["conditions"] == 2
        baseline = (
            sum(
                row["models"]["training_mean"]["macroRmse"]
                for row in entry["perCondition"]
            )
            / 2
        )
        parametric = (
            sum(
                row["models"]["logistic"]["macroRmse"]
                for row in entry["perCondition"]
            )
            / 2
        )
        assert identified["trainingMeanMacroRmse"] == pytest.approx(baseline)
        assert identified["parametricMacroRmse"] == pytest.approx(parametric)
        assert identified["meanBeatsParametricBy"] == pytest.approx(
            1.0 - baseline / parametric
        )

    monkeypatch.setattr(
        ksp,
        "fit",
        lambda model, points: (
            [0.1, 0.8, 0.5, 1.5],
            0.01,
            {
                "converged": True,
                "precision_assessed": True,
                "identified": False,
                "condition_number": None,
            },
        ),
    )
    unidentified = ksp.evaluate(conditions, "first")
    for entry in unidentified:
        assert entry["identifiedOnly"] == {}
        assert entry["summary"]["logistic"]["conditionNumberQuantiles"] is None
        assert entry["summary"]["gompertz"]["conditionNumberQuantiles"] is None
        assert entry["summary"]["logistic"]["identifiedFraction"] == 0.0


def test_r32_k_shot_load_panel_override_and_missing_keys(monkeypatch, tmp_path):
    """load_panel 对重复时间点后行覆盖前行，缺 conditionId 或 independentUnitId 抛 KeyError。"""
    document = {
        "metadata": {"datasetId": "demo", "roundId": "Round02"},
        "observations": [
            {
                "conditionId": "C1",
                "independentUnitId": "U1",
                "timeHours": 0.0,
                "value": 0.1,
            },
            {
                "conditionId": "C1",
                "independentUnitId": "U1",
                "timeHours": 0.0,
                "value": 0.25,
            },
            {
                "conditionId": "C1",
                "independentUnitId": "U2",
                "timeHours": 1.0,
                "value": 0.5,
            },
        ],
    }
    panel = tmp_path / "panel.json"
    panel.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(ksp, "PANEL", panel)
    metadata, conditions = ksp.load_panel()
    assert metadata == {"datasetId": "demo", "roundId": "Round02"}
    assert conditions == {"C1": {"U1": {0.0: 0.25}, "U2": {1.0: 0.5}}}

    missing_condition = tmp_path / "missing-condition.json"
    missing_condition.write_text(
        json.dumps(
            {
                "metadata": {},
                "observations": [
                    {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1}
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ksp, "PANEL", missing_condition)
    with pytest.raises(KeyError):
        ksp.load_panel()

    missing_unit = tmp_path / "missing-unit.json"
    missing_unit.write_text(
        json.dumps(
            {
                "metadata": {},
                "observations": [
                    {"conditionId": "C1", "timeHours": 0.0, "value": 0.1}
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ksp, "PANEL", missing_unit)
    with pytest.raises(KeyError):
        ksp.load_panel()


def test_r32_k_shot_main_relative_and_external_output_paths(
    monkeypatch, tmp_path, capsys
):
    """main 覆盖相对输出路径与 ROOT 外绝对输出路径的显示分支。"""
    minimal = [
        {
            "k": 1,
            "conditions": 1,
            "summary": {
                "training_mean": {"macroRmseMean": 0.1},
                "logistic": {"macroRmseMean": 0.05},
                "gompertz": {"macroRmseMean": 0.06},
            },
        }
    ]
    monkeypatch.setattr(
        ksp,
        "load_panel",
        lambda: (
            {"datasetId": "demo", "roundId": "Round01"},
            {"C1": {"U1": {0.0: 0.1}}},
        ),
    )
    monkeypatch.setattr(
        ksp, "evaluate", lambda conditions, selection="first": minimal
    )

    monkeypatch.setattr(ksp, "ROOT", tmp_path)
    monkeypatch.setattr(ksp, "PANEL", tmp_path / "panel.json")
    monkeypatch.setattr(
        sys, "argv", ["k_shot_prediction.py", "--json-out", "out/k.json"]
    )
    ksp.main()
    out = tmp_path / "out" / "k.json"
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-k-shot"
    assert payload["schemaVersion"] == "1.1.0"
    assert payload["dataset"]["path"] == "panel.json"
    assert payload["dataset"]["datasetId"] == "demo"
    assert payload["dataset"]["roundId"] == "Round01"
    assert payload["dataset"]["conditions"] == 1
    assert payload["dataset"]["curvesPerCondition"] == 1
    assert payload["results"] == minimal
    assert payload["robustness"] == minimal
    assert "wrote out/k.json" in capsys.readouterr().out

    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(ksp, "ROOT", root)
    monkeypatch.setattr(ksp, "PANEL", root / "panel.json")
    external = tmp_path / "elsewhere" / "k.json"
    monkeypatch.setattr(
        sys, "argv", ["k_shot_prediction.py", "--json-out", str(external)]
    )
    ksp.main()
    assert external.exists()
    assert f"wrote {external}" in capsys.readouterr().out


def test_r32_bridging_load_curves_header_and_legend(monkeypatch):
    """load_curves 缺表头列时抛 SystemExit，并跳过非 Curve 标签行。"""
    monkeypatch.setattr(bc, "read_first_sheet", lambda path: [["Label", "Assay ID"]])
    with pytest.raises(SystemExit, match="has no"):
        bc.load_curves()

    rows = [
        ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info"],
        ["legend", "Round01_0001", "C1", 1.0, 0.4, 0, 0],
        ["Curve1", "Round01_0002", "C1", 1.0, 0.4, 0, 0],
    ]
    monkeypatch.setattr(bc, "read_first_sheet", lambda path: rows)
    curves = bc.load_curves()
    assert len(curves) == 1
    assert curves[0]["label"] == "Curve1"
    assert curves[0]["round"] == "R01"
    assert curves[0]["condition"] == "C1"
    assert curves[0]["K"] == 1.0
    assert curves[0]["r"] == 0.4
    assert curves[0]["K_info"] == 0
    assert curves[0]["r_info"] == 0


def test_r32_bridging_main_write_check_and_print(monkeypatch, tmp_path, capsys):
    """main 覆盖写文件、--check 成功与失败分支，以及 verdict outcome 打印。"""
    curves = []
    for index in range(4):
        condition = f"C{index + 1}"
        for round_id, r_base, k_base in (("R03", 0.40, 1.00), ("R04", 0.50, 1.20)):
            for offset, suffix in ((0.0, "a"), (0.02, "b")):
                curves.append(
                    {
                        "label": f"Curve_{condition}_{round_id}_{suffix}",
                        "round": round_id,
                        "condition": condition,
                        "K": k_base + 0.05 * index + offset,
                        "r": r_base + 0.05 * index + offset,
                        "K_info": 0,
                        "r_info": 0,
                    }
                )
    structure = tmp_path / "structure.json"
    structure.write_text(
        json.dumps({"crossRound": {"pairwiseOverlap": {"R03-R04": 4}}}),
        encoding="utf-8",
    )
    workbook = tmp_path / "workbook.xlsx"
    workbook.write_bytes(b"workbook-bytes")
    out = tmp_path / "out.json"
    monkeypatch.setattr(bc, "load_curves", lambda: curves)
    monkeypatch.setattr(bc, "STRUCTURE", structure)
    monkeypatch.setattr(bc, "WORKBOOK", workbook)
    monkeypatch.setattr(bc, "ROOT", tmp_path)
    monkeypatch.setattr(bc, "OUT", out)
    monkeypatch.setattr(sys, "argv", ["bridging_correction.py"])

    assert bc.main() == 0
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-bridging-correction"
    text = capsys.readouterr().out
    assert "wrote out.json" in text
    assert "H1" in text
    assert "r:R03-R04" in text
    assert "K:R03-R04" in text

    monkeypatch.setattr(sys, "argv", ["bridging_correction.py", "--check"])
    assert bc.main() == 0
    assert "matches a fresh recomputation" in capsys.readouterr().out

    out.write_text("{}", encoding="utf-8")
    assert bc.main() == 1
    assert "is out of date" in capsys.readouterr().err


def test_r32_n0_information_standard_errors_load_mean_curve_and_singular_analyse(
    monkeypatch, tmp_path
):
    """standard_errors 奇异矩阵返回 (None, None)，load_mean_curve 过滤非目标轮次，analyse 奇异时抛 SystemExit。"""
    assert n0i.standard_errors([[1, 2], [2, 4]]) == (None, None)

    cross = tmp_path / "cross-round.json"
    cross.write_text(
        json.dumps(
            {
                "observations": [
                    {
                        "roundId": "Round03",
                        "independentUnitId": "U0",
                        "timeHours": 0.0,
                        "value": 9.9,
                    },
                    {
                        "roundId": "Round04",
                        "independentUnitId": "U1",
                        "timeHours": 0.0,
                        "value": 0.1,
                    },
                    {
                        "roundId": "Round04",
                        "independentUnitId": "U1",
                        "timeHours": 1.0,
                        "value": 0.5,
                    },
                    {
                        "roundId": "Round04",
                        "independentUnitId": "U2",
                        "timeHours": 0.0,
                        "value": 0.2,
                    },
                    {
                        "roundId": "Round04",
                        "independentUnitId": "U2",
                        "timeHours": 1.0,
                        "value": 0.6,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(n0i, "CROSS_ROUND", cross)
    mean_curve, sd_curve, count = n0i.load_mean_curve("Round04")
    assert count == 2
    assert len(mean_curve) == 2
    assert [time for time, _ in mean_curve] == [0.0, 1.0]
    assert [value for _, value in mean_curve] == pytest.approx([0.15, 0.55])
    assert len(sd_curve) == 2
    assert all(math.isfinite(value) for value in sd_curve)
    assert sd_curve == pytest.approx([math.sqrt(0.005), math.sqrt(0.005)])

    with pytest.raises(SystemExit, match="information matrix is singular"):
        n0i.analyse([(0.0, 0.1)], [0.4, -2.0, 0.08, 0.25], "x")


def test_r32_n0_information_v2_main_write_check_and_print(
    monkeypatch, tmp_path, capsys
):
    """main 覆盖写文件、--check 成功与失败分支，以及 reconciliation 与 reductionByCurveCount 打印。"""
    document = {
        "reconciliation": {
            "requested": {
                "sigma": 0.002,
                "scenarios": {
                    "0.3": {"reductionFraction": 0.1},
                    "0.1": {"reductionFraction": 0.2},
                    "0.05": {"reductionFraction": 0.3},
                },
            },
            "matches": True,
        },
        "reductionByCurveCount": {
            "readNoise": {"1": {"0.3": 0.1, "0.1": 0.2, "0.05": 0.3}}
        },
    }
    out = tmp_path / "out.json"
    monkeypatch.setattr(n0v2, "build", lambda: document)
    monkeypatch.setattr(n0v2, "ROOT", tmp_path)
    monkeypatch.setattr(n0v2, "OUT", out)
    monkeypatch.setattr(sys, "argv", ["n0_information_v2.py"])

    n0v2.main()
    assert out.exists()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload == document
    text = capsys.readouterr().out
    assert "reconciliation:" in text
    assert "readNoise:" in text
    assert "n=  1:" in text
    assert "wrote out.json" in text

    monkeypatch.setattr(sys, "argv", ["n0_information_v2.py", "--check"])
    n0v2.main()
    assert "reproduces the frozen file exactly" in capsys.readouterr().out

    out.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        n0v2.main()
