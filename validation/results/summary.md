# Ecolab 独立 Python 验证报告

本文件由 `validation/run_validation.py` 自动生成。它记录一次可复现运行的结果，不是人工撰写的结论。

## 运行环境

- 生成时间（UTC）：`2026-12-02T04:20:40+00:00`
- 验证程序版本：`1.0.0`
- Python `3.12.7` / NumPy `1.26.4` / SciPy `1.13.1`
- 仓库提交：`be8af8c`

## 1. 数值基准

模型：`ecolab.single-population.regoes-logistic@1.0.0`，参数集 `ecolab.bw25113-m9-regoes-transferred@1.0.0`。

| 基准 | 结果 | 判据 |
| --- | --- | --- |
| `analytic_vs_dop853` | 最大偏差 1.512e-12 log10（通过） | ≤ 1e-8 |
| `compositional_invariance` | 最大偏差 8.438e-15 log10（通过） | ≤ 1e-9 |
| `boundary_semantics` | 状态跳变 0 log10（通过） | 状态连续且浓度右连续 |
| `pharmacodynamic_invariants` | ψ(0)=ψmax，ψ(zMIC)=0, 渐近 ψmin 偏差 1.319e-08（通过） | 定义点、单调性与极限 |
| `od_layer_crosscheck` | SSE 差 6.939e-18（通过） | ≤ 1e-8 且参数差 ≤ 1e-8 |
| `log_odds_versus_fraction_form` | 最大偏差 1.776e-15 log10（通过） | ≤ 1e-10 |
| `closed_form_versus_piecewise` | 最大偏差 1.776e-15 log10（通过） | ≤ 1e-10 |
| `javascript_cross_check` | 最大种群偏差 4.441e-15 log10，最大速率偏差 0（通过） | ≤ 1e-10 |

总体判定：**全部通过**。

## 2. 独立拟合与可识别性

| 量 | Python 结果 |
| --- | --- |
| ψmax（log10-fold/h） | 0.4230542896 |
| log10 N0 | 4.619695688 |
| baselineOd | 0.082731028 |
| scaleOd | 0.24634167 |
| macro RMSE（OD） | 0.0081014885 |
| 归一化雅可比秩 | 2 |
| 条件数 | 18.8677 |
| ψmax 与 log10 N0 相关 | -0.993658 |
| 残差 lag-1 自相关（均值） | 0.7776 |
| Durbin–Watson（合并） | 0.3912 |

95% 轮廓似然支持区间（其余参数逐点重优化）：

| 参数 | 下界 | 上界 | 网格线性插值（仅示意） | 状态 |
| --- | --- | --- | --- | --- |
| `psiMaxLog10PerHour` | 0.40796504 | 0.43891554 | [0.42162106, 0.42453652] | identified |
| `initialStates.pooled.log10PopulationDensity` | 4.4507748 | 4.7803955 | [4.5856242, 4.6418256] | identified |

线性化标准误（局部二次近似，σ̂ = 0.00814596）：ψmax 0.008711，log10 N0 0.09111。

与仓库记录的 JavaScript 结果（`data/examples/ecolab-stage6-research-6.2.0.json`）比对：ψmax 相对差 6.534e-07，log10 N0 相对差 6.238e-07，macro RMSE 相对差 4.437e-09。

| 参数 | Python 区间 | JavaScript 区间 | 下界相对差 | 上界相对差 |
| --- | --- | --- | --- | --- |
| `psiMaxLog10PerHour` | [0.40796504, 0.43891554] | [0.40796524, 0.43891506] | 4.923e-07 | 1.079e-06 |
| `initialStates.pooled.log10PopulationDensity` | [4.4507748, 4.7803955] | [4.4507766, 4.7803938] | 4.076e-07 | 3.526e-07 |

## 3. 模拟参数恢复

固定种子 `20261202`，每个情景的重优化轮廓区间点数为 5。覆盖率同时给出线性插值网格端点（grid-only）作为对照。

| 情景 | 参数 | 真值 | 均值 | 相对偏差 | RMSE | 覆盖率（重优化） | 覆盖率（仅网格） | 平均区间宽度 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `registry_nominal` | `psiMaxLog10PerHour` | 0.43 | 0.42874 | -0.00303866 | 0.005551 | 22/24 | 5/24 | 0.01689 |
| `registry_nominal` | `initialStates.pooled.log10PopulationDensity` | 4.62 | 4.6326 | 0.0027292 | 0.05632 | 22/24 | 5/24 | 0.1739 |
| `slow_growth` | `psiMaxLog10PerHour` | 0.3 | 0.30015 | 0.000513553 | 0.002533 | 24/24 | 4/24 | 0.01125 |
| `slow_growth` | `initialStates.pooled.log10PopulationDensity` | 5.2 | 5.1971 | -0.000567269 | 0.03178 | 24/24 | 3/24 | 0.1419 |
| `fast_growth_low_density` | `psiMaxLog10PerHour` | 0.6 | 0.59964 | -0.00060749 | 0.005451 | 24/24 | 3/24 | 0.0269 |
| `fast_growth_low_density` | `initialStates.pooled.log10PopulationDensity` | 3.8 | 3.8029 | 0.000773831 | 0.04849 | 24/24 | 5/24 | 0.2357 |
| `high_noise` | `psiMaxLog10PerHour` | 0.43 | 0.42566 | -0.0101957 | 0.009652 | 19/20 | 8/20 | 0.05117 |
| `high_noise` | `initialStates.pooled.log10PopulationDensity` | 4.62 | 4.6592 | 0.00847699 | 0.1012 | 20/20 | 11/20 | 0.5276 |
| `curve_random_intercept` | `psiMaxLog10PerHour` | 0.43 | 0.42872 | -0.00308108 | 0.004877 | 16/16 | 3/16 | 0.03069 |
| `curve_random_intercept` | `initialStates.pooled.log10PopulationDensity` | 4.62 | 4.6342 | 0.00306676 | 0.04701 | 16/16 | 5/16 | 0.3159 |

覆盖率带蒙特卡洛误差：n 次重复下 95% 覆盖率的标准误约为 `sqrt(0.95×0.05/n)`。因此这些数字是一致性检查，不是覆盖率证明。

## 4. 实验设计

在拟合点 (ψmax=0.42305, log10 N0=4.6197) 处计算剖面 Fisher 信息，σ 假设 0.004，重复 8 条曲线。

| 设计 | 采样点数 | D-效率（相对全网格） | SE(ψmax) | SE(log10 N0) |
| --- | --- | --- | --- | --- |
| `full_grid_44` | 45 | 1 | 0.004252 | 0.04442 |
| `uniform_12` | 12 | 0.2528 | 0.008553 | 0.08889 |
| `early_12` | 12 | 7.897e-08 | 2.355 | 409.3 |
| `late_12` | 12 | 0.0331 | 0.02547 | 0.3343 |
| `d_optimal_8` | 8 | 0.3413 | 0.007083 | 0.07402 |
| `d_optimal_12` | 12 | 0.5005 | 0.006103 | 0.06409 |
| `d_optimal_16` | 16 | 0.6412 | 0.005212 | 0.05462 |

12 点 D-最优设计选中时刻（h）：0, 0.5, 9, 9.5, 10, 10.5, 11, 11.5, 12, 21, 21.5, 22。

D-效率是行列式的几何平均比值，与噪声尺度无关；标准误随 σ 线性缩放。信息在单一参数向量处评估，因此这是局部设计结论。

## 局限

- 这些检查证明的是数值与统计层面的可复现性，不证明菌株/培养基条件匹配、实验外推能力或临床有效性。
- 轮廓似然区间以同方差高斯残差模型为条件。真实训练残差存在明显正自相关，因此 iid 假设下的区间偏乐观。
- 参数恢复使用与拟合器同构的生成模型，因此它度量估计量行为，不度量模型误设的影响；误设只在标注为 stress 的情景中出现。
- 实验设计在单一参数向量处评估，且假定 OD 观测层形式正确。

