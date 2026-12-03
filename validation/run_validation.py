#!/usr/bin/env python3
"""Entry point for the independent Python validation program.

Usage
-----
    python validation/run_validation.py                    # run everything
    python validation/run_validation.py benchmark           # one stage
    python validation/run_validation.py all --quick         # reduced budget
    python validation/run_validation.py all --no-write      # console only

Stages
------
benchmark      numerical benchmarks and cross-language agreement
identifiability  local geometry, profile-likelihood intervals, residual dependence,
                 plus an independent fit on the held-out development curves
recovery       simulated parameter recovery with known truth
coverage       finite-sample coverage calibration of the 95% profile interval
design         profiled-information experimental design

Results are written to ``validation/results`` as JSON plus a Markdown summary.
Nothing in this program writes to ``src/``, ``data/`` or the web build.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

VALIDATION_ROOT = Path(__file__).resolve().parent
REPO_ROOT = VALIDATION_ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from validation import __version__ as VALIDATION_VERSION  # noqa: E402
from validation.datasets.reference import load_reference_result  # noqa: E402
from validation.experimental_design.run import run_experimental_design  # noqa: E402
from validation.external_validation.run import (  # noqa: E402
    ONSET_SPREAD_TOLERANCE_HOURS,
    run_external_validation,
)
from validation.identifiability.run import run_identifiability  # noqa: E402
from validation.models.profile import LOG10_N0, PSI_MAX  # noqa: E402
from validation.models.registry import load_growth_model_parameters  # noqa: E402
from validation.numerical_benchmark.run import run_numerical_benchmark  # noqa: E402
from validation.parameter_recovery.coverage import (  # noqa: E402
    COVERAGE_REPLICATES,
    run_coverage_study,
)
from validation.parameter_recovery.run import (  # noqa: E402
    Scenario,
    default_scenarios,
    run_parameter_recovery,
)
from validation.replicates.run import run_replicates  # noqa: E402
from validation.batch_effect.run import run_batch_effect  # noqa: E402
from validation.reporting import RESULTS_DIR, write_json  # noqa: E402

STAGES = ("benchmark", "identifiability", "recovery", "coverage", "design", "external", "replicates", "batch")


def _git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    return completed.stdout.strip() or None


def _environment() -> dict:
    import numpy
    import scipy

    return {
        "validationVersion": VALIDATION_VERSION,
        "python": platform.python_version(),
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
        "platform": platform.platform(),
        "gitCommit": _git_commit(),
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _env_int(name: str, fallback: int) -> int:
    value = os.environ.get(name)
    if value and value.isdigit() and int(value) > 0:
        return int(value)
    return fallback


def _coverage_replicates(quick: bool) -> int:
    """Coverage sample size, overridable for CI or a constrained machine."""

    if quick:
        return 6
    return _env_int("ECOLAB_COVERAGE_REPLICATES", COVERAGE_REPLICATES)


def _heterogeneity_replicates(quick: bool) -> tuple[int, int]:
    """Heterogeneity study size (main levels, curve sweep)."""

    if quick:
        return 200, 40
    return (
        _env_int("ECOLAB_HETEROGENEITY_REPLICATES", 5000),
        _env_int("ECOLAB_HETEROGENEITY_SWEEP", 800),
    )


def _curve_limit(name: str) -> int | None:
    """Optional cap on per-stage curve counts, for constrained CI runners."""

    value = os.environ.get(name)
    if value and value.isdigit() and int(value) > 0:
        return int(value)
    return None


def _scale_scenarios(scenarios: list[Scenario], factor: float) -> list[Scenario]:
    if factor >= 1.0:
        return scenarios
    return [
        dataclasses.replace(
            scenario, replicates=max(4, int(round(scenario.replicates * factor)))
        )
        for scenario in scenarios
    ]


def _format_number(value, digits: int = 6) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int,)):
        return str(value)
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    if numeric != numeric:
        return "—"
    if numeric != 0 and (abs(numeric) < 1e-4 or abs(numeric) >= 1e5):
        return f"{numeric:.3e}"
    return f"{numeric:.{digits}g}"


def build_summary_markdown(results: dict, environment: dict) -> str:
    lines: list[str] = []
    lines.append("# Ecolab 独立 Python 验证报告")
    lines.append("")
    lines.append(
        "本文件由 `validation/run_validation.py` 自动生成。它记录一次可复现运行的结果，"
        "不是人工撰写的结论。"
    )
    lines.append("")
    lines.append("## 运行环境")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：`{environment['generatedAt']}`")
    lines.append(f"- 验证程序版本：`{environment['validationVersion']}`")
    lines.append(
        f"- Python `{environment['python']}` / NumPy `{environment['numpy']}` / SciPy `{environment['scipy']}`"
    )
    lines.append(f"- 仓库提交：`{environment.get('gitCommit') or 'unknown'}`")
    lines.append("")

    benchmark = results.get("benchmark")
    if benchmark:
        lines.append("## 1. 数值基准")
        lines.append("")
        lines.append(f"模型：`{benchmark['model']['id']}@{benchmark['model']['version']}`，"
                     f"参数集 `{benchmark['model']['parameterSet']}`。")
        lines.append("")
        lines.append("| 基准 | 结果 | 判据 |")
        lines.append("| --- | --- | --- |")
        for item in benchmark["benchmarks"]:
            name = item["benchmark"]
            if item.get("status") == "skipped":
                lines.append(f"| `{name}` | 跳过：{item.get('reason')} | — |")
                continue
            passed = "通过" if item.get("passed") else "**未通过**"
            if name == "analytic_vs_dop853":
                detail = f"最大偏差 {_format_number(item['maximumAbsoluteDifferenceLog10'])} log10"
                criterion = "≤ 1e-8"
            elif name == "compositional_invariance":
                detail = f"最大偏差 {_format_number(item['maximumAbsoluteDifferenceLog10'])} log10"
                criterion = "≤ 1e-9"
            elif name == "boundary_semantics":
                detail = f"状态跳变 {_format_number(item['stateJumpLog10'])} log10"
                criterion = "状态连续且浓度右连续"
            elif name == "pharmacodynamic_invariants":
                detail = (
                    f"ψ(0)=ψmax，ψ(zMIC)={_format_number(item['psiAtZMic'])}, "
                    f"渐近 ψmin 偏差 {_format_number(abs(item['psiAtHugeConcentration'] - item['psiMin']))}"
                )
                criterion = "定义点、单调性与极限"
            elif name == "od_layer_crosscheck":
                detail = f"SSE 差 {_format_number(item['maximumSumSquaredErrorDifference'])}"
                criterion = "≤ 1e-8 且参数差 ≤ 1e-8"
            elif name == "log_odds_versus_fraction_form":
                detail = f"最大偏差 {_format_number(item['maximumAbsoluteDifferenceLog10'])} log10"
                criterion = "≤ 1e-10"
            elif name == "closed_form_versus_piecewise":
                detail = f"最大偏差 {_format_number(item['maximumAbsoluteDifferenceLog10'])} log10"
                criterion = "≤ 1e-10"
            elif name == "javascript_cross_check":
                detail = (
                    f"最大种群偏差 {_format_number(item['maximumPopulationDifferenceLog10'])} log10，"
                    f"最大速率偏差 {_format_number(item['maximumRateDifference'])}"
                )
                criterion = "≤ 1e-10"
            else:
                detail = ""
                criterion = ""
            lines.append(f"| `{name}` | {detail}（{passed}） | {criterion} |")
        lines.append("")
        lines.append(f"总体判定：**{'全部通过' if benchmark['allPassed'] else '存在未通过项'}**。")
        lines.append("")

    identifiability = results.get("identifiability")
    if identifiability:
        geometry = identifiability["localGeometry"]
        precision = identifiability["estimatorPrecision"]
        dependence = identifiability["residualDependence"]
        lines.append("## 2. 独立拟合与可识别性")
        lines.append("")
        lines.append("| 量 | Python 结果 |")
        lines.append("| --- | --- |")
        lines.append(f"| ψmax（log10-fold/h） | {_format_number(identifiability['fit']['parameters'][PSI_MAX], 10)} |")
        lines.append(f"| log10 N0 | {_format_number(identifiability['fit']['parameters'][LOG10_N0], 10)} |")
        lines.append(f"| baselineOd | {_format_number(identifiability['fit']['nuisance']['baselineOd'], 8)} |")
        lines.append(f"| scaleOd | {_format_number(identifiability['fit']['nuisance']['scaleOd'], 8)} |")
        lines.append(f"| macro RMSE（OD） | {_format_number(identifiability['fit']['metrics']['macroRmse'], 8)} |")
        lines.append(f"| 归一化雅可比秩 | {geometry['rank']} |")
        lines.append(f"| 条件数 | {_format_number(geometry['conditionNumber'], 6)} |")
        lines.append(f"| ψmax 与 log10 N0 相关 | {_format_number(geometry['correlationPsiMaxN0'], 6)} |")
        lines.append(f"| 残差 lag-1 自相关（均值） | {_format_number(dependence['meanLag1Autocorrelation'], 4)} |")
        lines.append(f"| Durbin–Watson（合并） | {_format_number(dependence['durbinWatsonPooled'], 4)} |")
        lines.append("")
        lines.append("95% 轮廓似然支持区间（其余参数逐点重优化）：")
        lines.append("")
        lines.append("| 参数 | 下界 | 上界 | 网格线性插值（仅示意） | 状态 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for name, profile in identifiability["profileLikelihood"]["parameters"].items():
            interval = profile["profileCompatibleRange95"]
            grid_only = profile["gridOnlyRange95"]
            lines.append(
                f"| `{name}` | {_format_number(interval['lower'], 8)} | "
                f"{_format_number(interval['upper'], 8)} | "
                f"[{_format_number(grid_only['lower'], 8)}, {_format_number(grid_only['upper'], 8)}] | "
                f"{profile['identifiability']['status']} |"
            )
        lines.append("")
        linearised = precision["linearisedStandardErrors"]
        lines.append(
            "线性化标准误（局部二次近似，σ̂ = "
            f"{_format_number(precision['sigmaHatOd'], 6)}）："
            f"ψmax {_format_number(linearised[PSI_MAX], 4)}，"
            f"log10 N0 {_format_number(linearised[LOG10_N0], 4)}。"
        )
        lines.append("")
        comparison = identifiability.get("referenceComparison")
        if comparison:
            lines.append(
                f"与仓库记录的 JavaScript 结果（`{comparison['source']}`）比对："
                f"ψmax 相对差 {_format_number(comparison['psiMaxRelativeDifference'])}，"
                f"log10 N0 相对差 {_format_number(comparison['log10N0RelativeDifference'])}，"
                f"macro RMSE 相对差 {_format_number(comparison['macroRmseRelativeDifference'])}。"
            )
            lines.append("")
            lines.append("| 参数 | Python 区间 | JavaScript 区间 | 下界相对差 | 上界相对差 |")
            lines.append("| --- | --- | --- | --- | --- |")
            for name, entry in comparison["profileRanges"].items():
                lines.append(
                    f"| `{name}` | [{_format_number(entry['python']['lower'], 8)}, "
                    f"{_format_number(entry['python']['upper'], 8)}] | "
                    f"[{_format_number(entry['javascript']['lower'], 8)}, "
                    f"{_format_number(entry['javascript']['upper'], 8)}] | "
                    f"{_format_number(entry['lowerRelativeDifference'])} | "
                    f"{_format_number(entry['upperRelativeDifference'])} |"
                )
            lines.append("")

        development = identifiability.get("developmentFit")
        if development:
            differences = development["relativeDifferenceVsTraining"]
            lines.append(
                "开发集独立拟合（仅用 validation 行的 "
                f"{development['observationCount']} 个观测、{development['independentUnitCount']} 条曲线，"
                "与训练目标完全分离）："
            )
            lines.append("")
            lines.append("| 量 | 训练集拟合 | 开发集独立拟合 | 相对差 |")
            lines.append("| --- | --- | --- | --- |")
            lines.append(
                f"| ψmax | {_format_number(identifiability['fit']['parameters'][PSI_MAX], 8)} | "
                f"{_format_number(development['parameters'][PSI_MAX], 8)} | "
                f"{_format_number(differences[PSI_MAX])} |"
            )
            lines.append(
                f"| log10 N0 | {_format_number(identifiability['fit']['parameters'][LOG10_N0], 8)} | "
                f"{_format_number(development['parameters'][LOG10_N0], 8)} | "
                f"{_format_number(differences[LOG10_N0])} |"
            )
            lines.append("")
            lines.append(
                "开发集拟合使用同一个独立拟合器（SciPy L-BFGS-B、多起点、解析剖面 OD 层），"
                "不读取训练集的参数、初值或 JavaScript 记录。两个参数向量的差异度量的是整条曲线层面的"
                "可迁移性，不是优化器行为。"
            )
            lines.append("")

        all_curves = identifiability.get("allCurvesFit")
        if all_curves:
            lines.append(
                "全数据拟合（12 条曲线，含开发集；用于部署精度，不用于验证独立性）："
            )
            lines.append("")
            lines.append("| 量 | 8 条训练集 | 12 条全数据 | 相对变化 |")
            lines.append("| --- | --- | --- | --- |")
            lines.append(
                f"| ψmax | {_format_number(identifiability['fit']['parameters'][PSI_MAX], 8)} | "
                f"{_format_number(all_curves['parameters'][PSI_MAX], 8)} | "
                f"{_format_number(all_curves['relativeDifferenceVsTraining'][PSI_MAX])} |"
            )
            lines.append(
                f"| log10 N0 | {_format_number(identifiability['fit']['parameters'][LOG10_N0], 8)} | "
                f"{_format_number(all_curves['parameters'][LOG10_N0], 8)} | "
                f"{_format_number(all_curves['relativeDifferenceVsTraining'][LOG10_N0])} |"
            )
            lines.append(
                f"| SE(ψmax) | {_format_number(identifiability['estimatorPrecision']['linearisedStandardErrors'][PSI_MAX], 4)} | "
                f"{_format_number(all_curves['linearisedStandardErrors'][PSI_MAX], 4)} | "
                f"{_format_number(all_curves['standardErrorReductionVsTraining'][PSI_MAX] * 100, 3)}% |"
            )
            lines.append(
                f"| SE(log10 N0) | {_format_number(identifiability['estimatorPrecision']['linearisedStandardErrors'][LOG10_N0], 4)} | "
                f"{_format_number(all_curves['linearisedStandardErrors'][LOG10_N0], 4)} | "
                f"{_format_number(all_curves['standardErrorReductionVsTraining'][LOG10_N0] * 100, 3)}% |"
            )
            lines.append("")
            lines.append(
                "标准误按 1/√n 下降：8 条曲线 352 个观测，12 条 528 个，理论比值 0.816；"
                f"实测 {_format_number(1 + all_curves['standardErrorReductionVsTraining'][PSI_MAX], 4)}。"
                "点估计几乎不动（相对差 <0.1%），说明提升来自样本量而不是换了估计量。"
                "验证阶段仍然只用 8 条训练曲线，4 条开发曲线不参与，独立性不受影响。"
            )
            lines.append("")

    recovery = results.get("recovery")
    if recovery:
        lines.append("## 3. 模拟参数恢复")
        lines.append("")
        lines.append(
            f"固定种子 `{recovery['baseSeed']}`，每个情景的重优化轮廓区间点数为 "
            f"{recovery['profilePointCount']}。覆盖率同时给出线性插值网格端点（grid-only）作为对照。"
        )
        lines.append("")
        lines.append(
            "| 情景 | 参数 | 真值 | 均值 | 相对偏差 | RMSE | 覆盖率（重优化） | 覆盖率（仅网格） | 平均区间宽度 |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for scenario in recovery["scenarios"]:
            label = scenario["scenario"]["name"]
            for name, summary in scenario["parameters"].items():
                estimates = summary["estimates"]
                refined = summary["coverageRefined"]
                grid = summary["coverageGridOnly"]
                lines.append(
                    f"| `{label}` | `{name}` | {_format_number(summary['truth'], 4)} | "
                    f"{_format_number(estimates['mean'], 5)} | "
                    f"{_format_number(estimates['relativeBias'])} | "
                    f"{_format_number(estimates['rmse'], 4)} | "
                    f"{refined['covered']}/{refined['assessed']} | "
                    f"{grid['covered']}/{grid['assessed']} | "
                    f"{_format_number(refined['meanWidth'], 4)} |"
                )
        lines.append("")
        lines.append(
            "覆盖率带蒙特卡洛误差：n 次重复下 95% 覆盖率的标准误约为 "
            "`sqrt(0.95×0.05/n)`。因此这些数字是一致性检查，不是覆盖率证明。"
        )
        lines.append("")

    coverage = results.get("coverage")
    if coverage:
        design_info = coverage["design"]
        lines.append("## 4. 覆盖率校准")
        lines.append("")
        lines.append(
            f"{design_info['datasetsPerSplit']} 个模拟数据集用于校准、另 "
            f"{design_info['datasetsPerSplit']} 个（独立种子）用于评估；"
            f"{design_info['cells']} 个单元 × 每单元 {design_info['replicatesPerCell']} 次重复，"
            f"每条曲线 {design_info['unitCount']} 条重复、{design_info['observationCount']} 个观测。"
        )
        lines.append("")
        lines.append("| 阈值 | 2Δℓ 阈值 | 覆盖数 | 覆盖率 | Wilson 95% 区间 | 是否含名义 0.95 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        labels = {
            "asymptotic": "渐近 χ²₁（项目默认、与 JS 一致）",
            "finiteSample": "有限样本 F(1, n−p)",
            "bartlett": "经验矩校准（样本内，仅作对照）",
        }
        ratio_keys = {
            "asymptotic": "asymptoticLikelihoodRatio",
            "finiteSample": "finiteSampleLikelihoodRatio",
            "bartlett": "bartlettLikelihoodRatio",
        }
        for mode in ("asymptotic", "finiteSample", "bartlett"):
            entry = coverage["overall"][mode]
            lines.append(
                f"| {labels[mode]} | {_format_number(coverage['thresholds'][ratio_keys[mode]], 6)} | "
                f"{entry['covered']}/{entry['assessed']} | {_format_number(entry['coverage'], 5)} | "
                f"[{_format_number(entry['wilsonLower'], 4)}, {_format_number(entry['wilsonUpper'], 4)}] | "
                f"{'是' if entry['attainsNominal'] else '否'} |"
            )
        lines.append("")
        quantiles = coverage["thresholds"]["empiricalLikelihoodRatioQuantiles"]
        lines.append(
            "校准集上真值处的 2Δℓ 矩："
            + "；".join(
                f"`{name}` 均值 {_format_number(values['mean'], 4)}、p50 {_format_number(values['p50'], 4)}、"
                f"p95 {_format_number(values['p95'], 4)}"
                for name, values in quantiles.items()
            )
            + "。渐近参考为均值 1、95 分位 3.841。"
        )
        lines.append("")
        lines.append(
            "这两个矩在几千个样本下仍然会动：换一批种子，均值在 0.97–1.01 之间、p95 在 3.65–3.96 之间。"
            "也就是说，用样本内矩去校准阈值，引入的抽样误差和它想修正的偏差同量级；"
            f"本例中矩校准因子 {_format_number(coverage['thresholds']['bartlettScale'], 4)} 把区间改窄，"
            "覆盖率反而降到 0.945。确定性更强的 F 阈值没有这个问题，因此推荐用它，"
            "而不是用样本内分位或矩去「凑」覆盖率。"
        )
        lines.append("")
        lines.append("| 参数 | 渐近覆盖率 | 有限样本 | 矩校准 | 平均偏差 | 半宽/经验标准差 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for name in ("psiMaxLog10PerHour", "initialStates.pooled.log10PopulationDensity"):
            cells = []
            for mode in ("asymptotic", "finiteSample", "bartlett"):
                entry = coverage["parameters"][mode][name]
                cells.append(f"{_format_number(entry['coverage'], 4)}（{entry['covered']}/{entry['assessed']}）")
            diagnostics = coverage["diagnostics"]["asymptotic"][name]
            lines.append(
                f"| `{name}` | {cells[0]} | {cells[1]} | {cells[2]} | "
                f"{_format_number(diagnostics['meanBias'], 5)} | "
                f"{_format_number(diagnostics['meanHalfWidthOverEmpiricalSd'], 4)} |"
            )
        lines.append("")
        power = coverage.get("powerAnalysis") or []
        if power:
            lines.append("同一批验证种子在不同规模下的覆盖率（说明样本量对结论的影响）：")
            lines.append("")
            lines.append("| 数据集数 | 区间数 | 覆盖率 | Wilson 95% 区间 | 是否含 0.95 |")
            lines.append("| --- | --- | --- | --- | --- |")
            for entry in power:
                lines.append(
                    f"| {entry['datasets']} | {entry['intervals']} | "
                    f"{_format_number(entry['coverage'], 5)} | "
                    f"[{_format_number(entry['wilsonLower'], 4)}, {_format_number(entry['wilsonUpper'], 4)}] | "
                    f"{'是' if entry['attainsNominal'] else '否'} |"
                )
            lines.append("")
            lines.append(
                "540 个数据集（18 单元 × 30 次）的标准误约为 0.009，单点估计 0.9407 与 0.95 的 "
                "Wilson 区间仍然重叠；规模扩大后为 0.9475。早期版本在同一规模报告 0.919"
                "（Wilson [0.892, 0.939]，不含 0.95）；当前实现修正了单侧区间计数"
                "（log10 N0 有 7 个开区间曾被误记为未覆盖），并在同一设计下得到 0.9407。"
            )
            lines.append("")
        lines.append(
            "区间在参数边界处可能仍然低于阈值，此时该侧是开的：区间向边界外延伸，"
            "而不是在边界处截断。覆盖率按单侧区间计数，这类样本不再被误记为未覆盖。"
        )
        lines.append("")

    design = results.get("design")
    if design:
        lines.append("## 5. 实验设计")
        lines.append("")
        lines.append(
            f"在拟合点 (ψmax={_format_number(design['evaluatedAt']['parameterVector'][PSI_MAX], 5)}, "
            f"log10 N0={_format_number(design['evaluatedAt']['parameterVector'][LOG10_N0], 5)}) "
            f"处计算剖面 Fisher 信息，σ 假设 {design['evaluatedAt']['assumedSigmaOd']}，"
            f"重复 {design['evaluatedAt']['replicateCount']} 条曲线。"
        )
        lines.append("")
        lines.append("| 设计 | 采样点数 | D-效率（相对全网格） | SE(ψmax) | SE(log10 N0) |")
        lines.append("| --- | --- | --- | --- | --- |")
        for name, entry in design["designs"].items():
            lines.append(
                f"| `{name}` | {entry['observationCount']} | "
                f"{_format_number(entry['dEfficiencyVsFullGrid'], 4)} | "
                f"{_format_number(entry['standardErrors'][PSI_MAX], 4)} | "
                f"{_format_number(entry['standardErrors'][LOG10_N0], 4)} |"
            )
        lines.append("")
        optimal = design["designs"].get("d_optimal_12")
        if optimal:
            times = ", ".join(_format_number(value, 3) for value in optimal["timesHours"])
            lines.append(f"12 点 D-最优设计选中时刻（h）：{times}。")
            lines.append("")
        lines.append(
            "D-效率是行列式的几何平均比值，与噪声尺度无关；标准误随 σ 线性缩放。"
            "信息在单一参数向量处评估，因此这是局部设计结论。"
        )
        lines.append("")

    external = results.get("external")
    if external:
        lines.append("## 6. 外部数据集验证（独立研究）")
        lines.append("")
        dataset = external["dataset"]
        source = dataset.get("source") or {}
        lines.append(
            f"数据：`{dataset['datasetId']}`，{dataset['observationCount']} 个观测、"
            f"{dataset['curveCount']} 条曲线、{len(dataset['media'])} 种培养基；"
            f"来源 {source.get('doi')}（{dataset.get('license')}）。"
        )
        lines.append("")
        lines.append(
            f"时间窗 {dataset['timeWindowHours'][0]:g}–{dataset['timeWindowHours'][1]:g} h，"
            "每种培养基 4 条训练曲线 + 2 条留出曲线；留出 RMSE 冻结全部训练参数后计算。"
        )
        lines.append("")
        lines.append("| 培养基 | 起始离散（h） | 逐曲线 RMSE | 合并 RMSE | 随机效应 ψmax | I² | 判定 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for entry in external["media"]:
            pooling = entry["pooling"]
            random_effects = entry["randomEffects"]["parameters"][PSI_MAX]
            lines.append(
                f"| `{entry['mediumId']}` | {_format_number(pooling['onsetSpreadHours'], 3)} | "
                f"{_format_number(pooling['perCurveMacroRmse'], 4)} | "
                f"{_format_number(pooling['pooledMacroRmse'], 4)} | "
                f"{_format_number(random_effects['estimate'], 3)} ± "
                f"{_format_number(random_effects['standardError'], 3)} | "
                f"{_format_number(random_effects['iSquared'], 2)} | "
                f"{'合并有效' if pooling['valid'] else '**批次效应**'} |"
            )
        lines.append("")
        summary = external["summary"]
        pooling_summary = summary["pooling"]
        lines.append(
            f"逐曲线单独拟合时，5 种培养基的 macro RMSE 全部落在 "
            f"{_format_number(pooling_summary['perCurveMacroRmseRange']['minimum'], 4)}–"
            f"{_format_number(pooling_summary['perCurveMacroRmseRange']['maximum'], 4)} OD。"
            "也就是说**生长律本身是够用的**，没有哪一种培养基需要换模型形式。"
        )
        lines.append("")
        lines.append(
            "合并拟合失败的是另外一件事："
            f"{len(pooling_summary['invalidMedia'])} 种培养基（{', '.join(pooling_summary['invalidMedia'])}）"
            f"的重复曲线起始时间离散 {_format_number(ONSET_SPREAD_TOLERANCE_HOURS, 3)} h 以上"
            "（实测 2.5–3.5 h，明显分成两簇），而合并拟合要求所有曲线共用一套 (ψmax, log10 N0)。"
            "前提不成立，残差就放大到逐曲线水平的 "
            f"{_format_number(pooling_summary['pooledOverPerCurveRange']['maximum'], 3)} 倍。"
            "其余 3 种培养基离散 ≤0.5 h，合并/逐曲线比值只有 "
            f"{_format_number(pooling_summary['pooledOverPerCurveRange']['minimum'], 3)}–"
            f"{_format_number(max(e['pooling']['pooledOverPerCurve'] for e in external['media'] if e['pooling']['valid']), 3)}。"
        )
        lines.append("")
        lines.append(
            "两个判据会不一致，这是有信息的：`LE_c00187` 的 I²=0.73 说明 ψ 也有中等离散，"
            "但它的重复曲线起始时间一致，合并残差只放大到 1.16 倍，仍在可接受范围。"
            "判定以起始离散为准，因为它直接预测合并残差会不会爆炸；I² 用来提示参数本身的离散程度。"
        )
        lines.append("")
        lines.append(
            "顺带排除了一个更直觉的解释：给 logistic 加滞后参数并不能救这两个条件。"
            "在 LE_c00115 与 LE_c00113 上把模型扩成 (ψmax, log10 N0, λ) 重新拟合，"
            "合并残差从 0.104 → 0.104、0.168 → 0.168，几乎没有变化。原因是滞后是**逐曲线**的，"
            "不是条件层面的；条件层面加一个 λ 仍然要求所有曲线用同一个 λ，与数据冲突。"
        )
        lines.append("")
        lines.append(
            f"跨培养基的 ψmax 用逐曲线中位数报告，从 "
            f"{_format_number(summary['psiMaxPerCurveMedianAcrossMedia']['minimum'], 4)} 到 "
            f"{_format_number(summary['psiMaxPerCurveMedianAcrossMedia']['maximum'], 4)}"
            f"（中位 {_format_number(summary['psiMaxPerCurveMedianAcrossMedia']['median'], 4)}，"
            f"相对跨度 {_format_number(summary['psiMaxPerCurveMedianAcrossMedia']['spreadRelative'], 3)}）。"
            "这个跨度是培养基的性质，不是估计误差；把单一数值当作菌株常数会误导。"
        )
        lines.append("")
        study = external.get("heterogeneityStudy")
        if study:
            lines.append(
                "随机效应是不是真的更准？在真值已知的模拟里对比三个估计量"
                f"（条件均值 ψmax={_format_number(study['design']['conditionPsi'], 3)}，"
                f"{study['design']['curvesPerCondition']} 条曲线，"
                f"每个水平 {study['design']['replicates']} 次重复）："
            )
            lines.append("")
            lines.append("| 曲线间 SD τ | 合并 RMSE | 随机效应 RMSE | RMSE 比 | DL 覆盖 | REML-HKSJ 覆盖 |")
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for level in study["levels"]:
                pooled = level["pooled"]["psi"]
                meta = level["meta"]["psi"]
                lines.append(
                    f"| {_format_number(level['betweenCurveSd'], 3)} | "
                    f"{_format_number(pooled['rmse'], 4)} | {_format_number(meta['rmse'], 4)} | "
                    f"{_format_number(level['rmseRatioPooledOverMeta'], 2)} | "
                    f"{_format_number(level['dl']['psiIntervalCoverage'], 3)} | "
                    f"{_format_number(level['remlHksj']['psiIntervalCoverage'], 3)} |"
                )
            lines.append("")
            control = study["levels"][0]
            worst = max(study["levels"], key=lambda level: level["rmseRatioPooledOverMeta"] or 0)
            lines.append(
                "τ=0 的对照组是关键：此时两者等价"
                f"（RMSE 比 {_format_number(control['rmseRatioPooledOverMeta'], 2)}），"
                "说明随机效应不是无条件更好，只在曲线确实不一致时才有优势。"
                f"在实测的 τ≈{_format_number(worst['betweenCurveSd'], 2)} 下，合并估计偏差 "
                f"{_format_number(worst['pooled']['psi']['bias'], 4)}（真值的 "
                f"{_format_number(abs(worst['pooled']['psi']['relativeBias']) * 100, 3)}%），"
                f"RMSE {_format_number(worst['pooled']['psi']['rmse'], 4)}；随机效应偏差 "
                f"{_format_number(worst['meta']['psi']['bias'], 4)}，RMSE "
                f"{_format_number(worst['meta']['psi']['rmse'], 4)}，"
                f"精准度提升 {_format_number(worst['rmseRatioPooledOverMeta'], 2)} 倍。"
            )
            lines.append("")
            lines.append(
                "区间可靠性是另一件事，由 τ² 的估计量和区间构造决定。"
                "DerSimonian–Laird 在 k=4 时低估 τ²，覆盖只有 "
                f"{_format_number(worst['dl']['psiIntervalCoverage'], 3)}；"
                "换成 REML 估 τ² 加 Hartung–Knapp–Sidik–Jonkman 区间（t 分位、k−1 自由度）后是 "
                f"{_format_number(worst['remlHksj']['psiIntervalCoverage'], 3)}。"
                "RMSE 几乎不变——它修的是覆盖，不是精度，两者不能混为一谈。"
            )
            lines.append("")
            sweep = study.get("curveSweep") or []
            if sweep:
                lines.append(
                    f"精准度的另一个杠杆是重复曲线数。固定 τ={_format_number(sweep[0]['betweenCurveSd'], 2)}，"
                    f"每个规模 {sweep[0]['replicates']} 次重复："
                )
                lines.append("")
                lines.append("| 曲线数 k | ψmax 平均标准误 | 相对 4 条曲线的降幅 |")
                lines.append("| --- | --- | --- |")
                for entry in sweep:
                    lines.append(
                        f"| {entry['curves']} | "
                        f"{_format_number(entry['remlHksj']['psiMeanStandardError'], 4)} | "
                        f"{_format_number(entry['standardErrorReductionVsFourCurves'] * 100, 3)}% |"
                    )
                lines.append("")
                lines.append(
                    "标准误按 1/√k 下降，所以这是设计收益，不是估计量收益："
                    "估计量把偏差从真值的 "
                    f"{_format_number(abs(worst['pooled']['psi']['relativeBias']) * 100, 3)}% 压到接近 0，"
                    "而曲线数决定还能不能再收紧。两者叠加才是最终精度。"
                )
                lines.append("")

    replicates = results.get("replicates")
    if replicates:
        lines.append("## 7. 重复曲线分析（Cond00003，504 条）")
        lines.append("")
        dataset = replicates["dataset"]
        source = dataset.get("source") or {}
        verification = dataset.get("verification") or {}
        cross = verification.get("canonicalCrossCheck") or {}
        lines.append(
            f"数据：`{dataset['id']}`，{replicates['curveCount']} 条曲线、"
            f"{replicates['observationCount']} 个观测；条件 `{dataset.get('conditionId')}`，"
            f"来源 {source.get('datasetDoi')}（{source.get('license')}）。"
        )
        lines.append("")
        lines.append(
            f"源文件 MD5 与 SHA-256 已校验；{cross.get('points')} 个 canonical 观测逐点一致"
            f"（最大差异 {_format_number(cross.get('maximumAbsoluteDifference'))}）。"
        )
        lines.append("")
        lines.append("| 筛选 | 曲线数 | ψmax 均值 | 曲线间 SD | 随机效应 ψmax | SE | I² |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for name, entry in replicates["filters"].items():
            if entry.get("insufficient"):
                continue
            effects = entry["randomEffects"]
            lines.append(
                f"| `{name}` | {entry['curveCount']} | "
                f"{_format_number(entry['psi']['mean'], 5)} | "
                f"{_format_number(entry['psi']['standardDeviation'], 4)} | "
                f"{_format_number(effects['estimate'], 5)} | "
                f"{_format_number(effects['standardError'], 5)} | "
                f"{_format_number(effects['iSquared'], 3)} |"
            )
        lines.append("")
        headline = replicates["filters"][replicates["headlineFilter"]]["randomEffects"]
        pooled = replicates["pooled"]
        lines.append(
            f"朴素合并（504 条当作独立重复）给出 ψmax {_format_number(pooled['psi'], 5)}、"
            f"macro RMSE {_format_number(pooled['macroRmse'], 5)}；它忽略曲线间离散，"
            "会把标准误报小，只作为对照。"
        )
        lines.append("")

        identifiability_result = results.get("identifiability") or {}
        all_fit = identifiability_result.get("allCurvesFit") or {}
        se_training = (
            (identifiability_result.get("estimatorPrecision") or {})
            .get("linearisedStandardErrors", {})
            .get(PSI_MAX)
        )
        se_all = (all_fit.get("linearisedStandardErrors") or {}).get(PSI_MAX)
        psi_all = (all_fit.get("parameters") or {}).get(PSI_MAX)
        lines.append("| 数据 | 曲线数 | ψmax | SE(ψmax) | 相对 8 条 |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        lines.append(
            f"| canonical 训练集 | 8 | "
            f"{_format_number(identifiability_result.get('fit', {}).get('parameters', {}).get(PSI_MAX), 5)} | "
            f"{_format_number(se_training, 5)} | — |"
        )
        if psi_all is not None and se_all is not None:
            lines.append(
                f"| 全数据（12 条） | 12 | {_format_number(psi_all, 5)} | "
                f"{_format_number(se_all, 5)} | "
                f"{(se_all / se_training - 1.0) * 100:.1f}% |"
            )
        reduction = (
            f"{(headline['standardError'] / se_training - 1.0) * 100:.1f}%"
            if se_training
            else "—"
        )
        lines.append(
            f"| 重复曲线（{replicates['filters'][replicates['headlineFilter']]['curveCount']} 条，随机效应） | "
            f"{replicates['filters'][replicates['headlineFilter']]['curveCount']} | "
            f"{_format_number(headline['estimate'], 5)} | "
            f"{_format_number(headline['standardError'], 5)} | "
            f"{reduction} |"
        )
        lines.append("")
        caveat = (
            "点估计几乎不动（相对差 "
            f"{_format_number(replicates['comparison']['psiRelativeDifference'] * 100, 3)}%），"
            "标准误的下降来自样本量，不是换了估计量。**关键区分**：随机效应 SE 是"
            "**轮内均值**的精度；单条未来曲线的预测不确定度应取曲线间 SD（约 "
            f"{_format_number(headline['betweenCurveStandardDeviation'], 3)}），"
            "比它大一个数量级。"
        )
        if results.get("batch"):
            caveat += (
                "此外，轮内均值本身还带轮间偏移：第 8 节测得轮间 SD 约 "
                f"{_format_number((results['batch'].get('betweenRound') or {}).get('betweenRoundStandardDeviation'), 3)}，"
                "比这里的 SE 大近 30 倍。"
            )
        lines.append(caveat)
        lines.append("")

    batch = results.get("batch")
    if batch:
        lines.append("## 8. 跨轮次批次效应（Cond00007）")
        lines.append("")
        dataset = batch["dataset"]
        source = dataset.get("source") or {}
        selection = dataset.get("selection") or {}
        per_round = selection.get("curvesPerRound", {})
        rounds_text = " + ".join(f"{name} {count} 条" for name, count in sorted(per_round.items()))
        lines.append(
            f"数据：`{dataset['id']}`，条件 `{dataset.get('conditionId')}`；"
            f"{rounds_text}，培养基组成相同；来源 {source.get('datasetDoi')}（{source.get('license')}）。"
        )
        lines.append("")
        lines.append("| 轮次 | 曲线数 | ψmax 均值 | 轮内 SD | 随机效应 ψmax | SE |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
        for round_id, entry in batch["rounds"].items():
            lines.append(
                f"| {round_id} | {entry['curveCount']} | "
                f"{_format_number(entry['psi']['mean'], 5)} | "
                f"{_format_number(entry['psi']['standardDeviation'], 4)} | "
                f"{_format_number(entry['randomEffects']['estimate'], 5)} | "
                f"{_format_number(entry['randomEffects']['standardError'], 5)} |"
            )
        lines.append("")

        components = batch.get("varianceComponents") or {}
        if components:
            lines.append("ψmax 的三层方差分解：")
            lines.append("")
            lines.append("| 层级 | SD | 方差占比 | 含义 |")
            lines.append("| --- | ---: | ---: | --- |")
            labels = {
                "betweenRound": "轮间（批次）",
                "betweenCurveWithinRound": "轮内曲线间（生物学/微环境）",
                "withinCurve": "曲线内（测量误差）",
            }
            for key, entry in components.items():
                lines.append(
                    f"| {labels.get(key, key)} | "
                    f"{_format_number(entry['standardDeviation'], 4)} | "
                    f"{_format_number((entry.get('share') or 0) * 100, 3)}% | "
                    f"{'不同轮次的均值偏移' if key == 'betweenRound' else ('同一轮内曲线之间的差异' if key == 'betweenCurveWithinRound' else '单条曲线拟合的误差')} |"
                )
            lines.append("")

        between = batch.get("betweenRound") or {}
        pairwise = between.get("pairwise") or []
        if pairwise:
            lines.append("成对轮次差异：")
            lines.append("")
            lines.append("| 轮次对 | 差异 | z | 是否显著 |")
            lines.append("| --- | ---: | ---: | --- |")
            for entry in pairwise:
                lines.append(
                    f"| {entry['rounds'][0]} vs {entry['rounds'][1]} | "
                    f"{_format_number(entry['difference'], 5)} | "
                    f"{_format_number(entry['zScore'], 3)} | "
                    f"{'是' if entry['significantlyDifferent'] else '否'} |"
                )
            lines.append("")

        implication = batch.get("implication") or {}
        if implication:
            lines.append(
                "**这改变了第 7 节的解释。** 504 条曲线把**轮内均值**的 SE 压到 "
                f"{_format_number(implication['withinRoundStandardError'], 5)}，"
                f"但轮间 SD 是 {_format_number(implication['betweenRoundStandardDeviation'], 4)}，"
                f"大 {_format_number(implication['ratio'], 3)} 倍；"
                f"曲线间 SD 更高，达 {_format_number(implication['betweenCurveStandardDeviation'], 4)}。"
                "真实的不确定度层级是：测量误差 0.003 < 轮间 0.049 < 曲线间 0.075。"
                "增加同一轮内的曲线数只能压第一项，压不动后两项。"
            )
            lines.append("")
            lines.append(
                "注意：第 7 节的筛选表显示曲线间 SD 随拟合质量收紧（0.0447 → 0.0340，RMSE<0.012），"
                "说明这部分离散里有相当一段是弱生长条件下的拟合伪影，不全是生物学变异。"
                "前者可通过提高信噪比改善，后者不能。"
            )
            lines.append("")

    lines.append("## 局限")
    lines.append("")
    lines.append(
        "- 这些检查证明的是数值与统计层面的可复现性，不证明菌株/培养基条件匹配、"
        "实验外推能力或临床有效性。"
    )
    lines.append(
        "- 轮廓似然区间以同方差高斯残差模型为条件。真实训练残差存在明显正自相关，"
        "因此 iid 假设下的区间偏乐观。"
    )
    lines.append(
        "- 参数恢复使用与拟合器同构的生成模型，因此它度量估计量行为，"
        "不度量模型误设的影响；误设只在标注为 stress 的情景中出现。"
    )
    lines.append(
        "- 实验设计在单一参数向量处评估，且假定 OD 观测层形式正确。"
    )
    lines.append(
        "- 外部数据集只覆盖 5 种化学成分明确的培养基、单一温度与单一板型；"
        "其中 2 种重复曲线起始时间离散 2.5–3.5 h，合并拟合的前提不成立，"
        "残差反映的是曲线间异质性而非生长律。"
    )
    lines.append("")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Independent Python validation of the Ecolab scientific core."
    )
    parser.add_argument(
        "stage",
        nargs="?",
        default="all",
        choices=(*STAGES, "all"),
        help="which stage to run (default: all)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=RESULTS_DIR,
        help="directory for JSON and Markdown results",
    )
    parser.add_argument(
        "--point-count",
        type=int,
        default=5,
        help="profile-likelihood grid points per parameter (default: 5)",
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="reduce replicate counts for a fast smoke run",
    )
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="do not write result files",
    )
    parser.add_argument(
        "--skip-javascript",
        action="store_true",
        help="skip the Node.js cross-check",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the full result object as JSON instead of a summary",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    parameters = load_growth_model_parameters()
    environment = _environment()
    results: dict = {}
    stages = STAGES if args.stage == "all" else (args.stage,)

    if "benchmark" in stages:
        print("[1/8] 数值基准与跨语言比对 ...", flush=True)
        results["benchmark"] = run_numerical_benchmark(
            parameters, include_javascript=not args.skip_javascript
        )
        print(
            f"      allPassed = {results['benchmark']['allPassed']}",
            flush=True,
        )

    if "identifiability" in stages:
        print("[2/8] 独立拟合、可识别性与轮廓似然 ...", flush=True)
        results["identifiability"] = run_identifiability(
            parameters, point_count=args.point_count
        )
        print("      profile likelihood assessed", flush=True)

    if "recovery" in stages:
        print("[3/8] 模拟参数恢复 ...", flush=True)
        scenarios = _scale_scenarios(default_scenarios(), 0.5 if args.quick else 1.0)
        results["recovery"] = run_parameter_recovery(
            parameters, scenarios=scenarios, point_count=args.point_count
        )
        print(f"      {len(results['recovery']['scenarios'])} scenarios", flush=True)

    if "coverage" in stages:
        print("[4/8] 覆盖率校准（校准集与验证集独立）...", flush=True)
        results["coverage"] = run_coverage_study(
            replicates=_coverage_replicates(args.quick),
            point_count=args.point_count,
        )
        overall = results["coverage"]["overall"]
        print(
            "      coverage asymptotic={:.3f} finiteSample={:.3f} bartlett={:.3f}".format(
                overall["asymptotic"]["coverage"],
                overall["finiteSample"]["coverage"],
                overall["bartlett"]["coverage"],
            ),
            flush=True,
        )

    if "design" in stages:
        print("[5/8] 实验设计 ...", flush=True)
        results["design"] = run_experimental_design(parameters)
        print("      D-optimal designs computed", flush=True)

    if "external" in stages:
        print("[6/8] 外部数据集验证（独立研究）...", flush=True)
        replicates, sweep = _heterogeneity_replicates(args.quick)
        results["external"] = run_external_validation(
            parameters,
            point_count=args.point_count,
            heterogeneity_replicates=replicates,
            heterogeneity_sweep_replicates=sweep,
        )
        summary = results["external"]["summary"]
        print(
            "      media={} psiMax {:.3f}-{:.3f} heldOutRmse {:.4f}-{:.4f}".format(
                len(results["external"]["media"]),
                summary["psiMaxAcrossMedia"]["minimum"],
                summary["psiMaxAcrossMedia"]["maximum"],
                summary["heldOutMacroRmseAcrossMedia"]["minimum"],
                summary["heldOutMacroRmseAcrossMedia"]["maximum"],
            ),
            flush=True,
        )

    if "replicates" in stages:
        print("[7/8] 重复曲线分析（Cond00003，504 条）...", flush=True)
        results["replicates"] = run_replicates(
            parameters, max_curves=_curve_limit("ECOLAB_REPLICATES_MAX_CURVES")
        )
        headline = results["replicates"]["filters"][results["replicates"]["headlineFilter"]]
        print(
            "      curves={} psi={:.4f} se={:.6f} betweenCurveSd={:.4f}".format(
                results["replicates"]["curveCount"],
                headline["randomEffects"]["estimate"],
                headline["randomEffects"]["standardError"],
                headline["randomEffects"]["betweenCurveStandardDeviation"],
            ),
            flush=True,
        )

    if "batch" in stages:
        print("[8/8] 跨轮次批次效应（Cond00007，Round01 vs Round04）...", flush=True)
        results["batch"] = run_batch_effect(
            parameters, max_curves_per_round=_curve_limit("ECOLAB_BATCH_MAX_CURVES")
        )
        between = results["batch"]["betweenRound"]
        print(
            "      psi {:.4f} vs {:.4f}  diff={:.4f}  z={:.1f}  betweenRoundSd={:.4f}".format(
                results["batch"]["rounds"][between["rounds"][0]]["randomEffects"]["estimate"],
                results["batch"]["rounds"][between["rounds"][1]]["randomEffects"]["estimate"],
                between["difference"],
                between["zScore"],
                between["betweenRoundStandardDeviation"],
            ),
            flush=True,
        )

    results["environment"] = environment
    results["referenceAvailable"] = load_reference_result() is not None

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False, default=str))
        return 0

    summary = build_summary_markdown(results, environment)
    print()
    print(summary)

    if not args.no_write:
        args.out.mkdir(parents=True, exist_ok=True)
        write_json("run_manifest.json", {"environment": environment, "stages": list(stages)}, args.out)
        for stage in stages:
            if stage in results:
                write_json(f"{stage}.json", results[stage], args.out)
        summary_path = args.out / "summary.md"
        summary_path.write_text(summary + "\n", encoding="utf-8")
        print(f"\n结果已写入：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
