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
identifiability  local geometry, profile-likelihood intervals, residual dependence
recovery       simulated parameter recovery with known truth
design         profiled-information experimental design

Results are written to ``validation/results`` as JSON plus a Markdown summary.
Nothing in this program writes to ``src/``, ``data/`` or the web build.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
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
from validation.identifiability.run import run_identifiability  # noqa: E402
from validation.models.profile import LOG10_N0, PSI_MAX  # noqa: E402
from validation.models.registry import load_growth_model_parameters  # noqa: E402
from validation.numerical_benchmark.run import run_numerical_benchmark  # noqa: E402
from validation.parameter_recovery.run import (  # noqa: E402
    Scenario,
    default_scenarios,
    run_parameter_recovery,
)
from validation.reporting import RESULTS_DIR, write_json  # noqa: E402

STAGES = ("benchmark", "identifiability", "recovery", "design")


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

    design = results.get("design")
    if design:
        lines.append("## 4. 实验设计")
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
        print("[1/4] 数值基准与跨语言比对 ...", flush=True)
        results["benchmark"] = run_numerical_benchmark(
            parameters, include_javascript=not args.skip_javascript
        )
        print(
            f"      allPassed = {results['benchmark']['allPassed']}",
            flush=True,
        )

    if "identifiability" in stages:
        print("[2/4] 独立拟合、可识别性与轮廓似然 ...", flush=True)
        results["identifiability"] = run_identifiability(
            parameters, point_count=args.point_count
        )
        print("      profile likelihood assessed", flush=True)

    if "recovery" in stages:
        print("[3/4] 模拟参数恢复 ...", flush=True)
        scenarios = _scale_scenarios(default_scenarios(), 0.5 if args.quick else 1.0)
        results["recovery"] = run_parameter_recovery(
            parameters, scenarios=scenarios, point_count=args.point_count
        )
        print(f"      {len(results['recovery']['scenarios'])} scenarios", flush=True)

    if "design" in stages:
        print("[4/4] 实验设计 ...", flush=True)
        results["design"] = run_experimental_design(parameters)
        print("      D-optimal designs computed", flush=True)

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
