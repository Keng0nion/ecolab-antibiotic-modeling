# R32：`validation/accuracy/*` 未覆盖行与分支补强（只新增测试，不改实现）

日期：2026-12-26（JST）　·　应用版本保持 `6.2.1`　·　验证程序版本保持 `1.8.0`（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r32`（分支 `r32-accuracy-tests`，基于 `origin/main @ b0554060d34c0f2ca618a7f05d210f6d8a3a73c1`，已用 `git ls-remote origin main` 复验一致）
立项：`00-账本/R32-立项.md`　·　结果：`00-账本/R32-结果.md`

## 一、结论摘要

| 项目 | 结果 |
| --- | --- |
| 新增测试 | **4 个文件、99 项**：`test_r32_accuracy_fit.py`（34）、`test_r32_accuracy_n0.py`（25）、`test_r32_accuracy_info.py`（19）、`test_r32_accuracy_misc.py`（21），全部以 `test_r32_` 开头 |
| 改动范围 | 只新增 4 个测试文件与本文档；未改实现、既有测试、`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/` |
| 覆盖率（`pycover.py`，`validation/accuracy/` 17 文件 4516 可执行行） | R11 基线 **1669/4516 = 36.96%**；R32 新测试单独 **4339/4516 = 96.08%**；R11 + R32 合并（120 项）**4504/4516 = 99.73%**；R11 + R24 accuracy + R32 合并 **4504/4516 = 99.73%** |
| 残余未覆盖 | 12 行：9 个 `if __name__ == "__main__"` 入口行（`shared_n0_rng.py:131`、`od_range_check.py:139`、`inventory_rounds.py:147`、`k_shot_prediction.py:485`、`ridge_profile.py:191`、`peak_decline.py:199`、`builtin_generalisation.py:260`、`composition_parameter_model.py:766`、`shape_models.py:616`）与 3 个不可达行（`composition_parameter_model.py:306`、`k_shot_prediction.py:139` 与 `244`） |
| 全量 Python 测试 | `pytest validation -q` **441 passed**（71.87 s；342 既有 + 99 新增） |
| 论文数值门禁 | `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` 通过（`all manuscript number checks passed`） |
| 版本与发布检查 | `npm run check:version` 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 93 文件） |
| 发现但未修复 | 本轮未发现新缺陷；复核确认 R11 §五 与 R24 §四 已记录缺陷仍在，测试未把缺陷写成应然断言（见 §四） |

## 二、新增测试清单（4 个文件，99 项）

### A `validation/tests/test_r32_accuracy_fit.py`（34 项）

覆盖 `composition_parameter_model.py`、`shape_models.py`、`hierarchical_few_curve.py`、`smoothing_vs_shape.py` 的 R11 基线未覆盖函数、分支与错误路径：

- `composition_parameter_model`（10 项）：`load_targets` 表头校验、可靠性过滤、跨轮次聚合与无可靠 r 条件跳过；`load_composition` 表头归一化、重复条件跳过与空值转 0.0；`composition_key` 与 `solve` 的零主元与零因子分支；`best_split` 非成员跳过与重复阈值；`inner_alpha` 内层折跳过与 `rmse` 空列表；`run_scheme` 空折、`keep` 子集列与 GBDT；`component_folds` 空家族与 `drop_column=False`；`main` 全流程（`--quick`、`--check` 匹配与不匹配、重复组成、K 端点跳过、距离摘要空折与空距离、M9 不可用）。
- `shape_models`（8 项）：五种形状的饱和、无效域与溢出异常捕获；`linear_fit` 退化分母与 `sse_for` 无效形状；`load_curves` 默认值与排序；`evaluate_holdout` 正常与空曲线；`evaluate_panel` 跳过、quick 截断、全同曲线、单曲线与 `CALIBRATION_CURVES=0`；`phase_analysis` 四相位与空相位；`build` 全同与零基线；`main` 写入与 `--check`。
- `hierarchical_few_curve`（8 项）：`load_panel` 统一网格与排序；`invert` 非对角、奇异与零矩阵；`fit_curve` 27 起点、边界夹紧与 span 下限；`select` 与 `fit_all`；`evaluate` 的 k=1 与 k=2 全路径（3 条件 × 5 曲线、4 维非共面参数偏移）；协方差求逆失败与后验协方差求逆失败两个 `SystemExit`；`main` 绝对、相对与 `ROOT` 外输出路径；`runpy` 入口（`__main__`）。
- `smoothing_vs_shape`（8 项）：`evaluate_condition` 四方法、覆盖带、`nuAtBound`、空校准与空留出；`evaluate_panel` 过小条件跳过与汇总；`evaluate_subsample` 过小抽样跳过与正常抽样；`pooled_arm` 的 `shape` 返回 `None` 跳过与有效参数；`coverage_causes` 过小条件跳过、正常覆盖与零校准分数；`build` 三份文档；`main` 写入、`sanitize`、空 `pooled` 打印跳过与 `--check`；`runpy` 入口（`__main__`）。

### B `validation/tests/test_r32_accuracy_n0.py`（25 项）

覆盖 `shared_n0.py`、`partial_pooling_n0.py`、`sigma_audit.py`：

- `shared_n0`（8 项）：`latent_fraction` 指数上溢与下溢；`profile_log10_n0` 单点网格早退与 `profile_interval` 二分；`load_curves` 分组与排序；`main` 的 rejected、compatible、indistinguishable 三个 reading 分支、真实函数 payload、`--check` 与 `__main__` 入口。
- `partial_pooling_n0`（7 项）：`load_rounds` 轮次分组与均值；`sse_at` 与 `predict_curve`；`fit_round` 的 `tau=0` 与越界守卫；`fit_all` 的 `tau=0` 与非收敛循环；`leave_one_round_out` 与 `half_split_validation`；`build` 的敏感性分支与 payload；`main` 的 `--check` 与 `__main__` 入口。
- `sigma_audit`（10 项）：`load_curves` 默认值与排序；`lag_window` 达到 `MAX_WINDOW_POINTS` 提前 `break`；`lag_timepoints` 跳过空窗口与空列表；`cross_curve_sd` 缺失时间点；`fit_curve` 的 `OverflowError` 守卫与全平曲线；`describe` 丢弃计数、空交叉组与空读噪声；`build` 的 pooled 统计与 `ratioUpperToLower` 两支；`main` 的 `--json-out`、`--check` 与 `__main__` 入口。

### C `validation/tests/test_r32_accuracy_info.py`（19 项）

覆盖 `bridging_correction.py`、`n0_information.py`、`n0_information_v2.py`、`k_shot_prediction.py`：

- `bridging_correction`（7 项）：`direction_consistency` 单桥对 `sdShift` 为 `nan`；`evaluate` 少于 3 桥对 `selected=None`；`noise_floor` 跳过不可靠曲线与每轮不足 2 条曲线；`load_curves` 缺表头列 `SystemExit` 与跳过 legend 行；`main` 的 `--check` 成功与失败、写文件、打印循环与 verdict outcome；`runpy` 入口。
- `n0_information`（6 项）：`fraction` 指数饱和；`main` 拒绝越界 `log10_f0` 与相对 `--json-out`；`standard_errors` 奇异矩阵返回 `(None, None)`；`load_mean_curve` 跳过非目标 `roundId` 行；`analyse` 奇异信息矩阵 `SystemExit`；`runpy` 入口。
- `n0_information_v2`（3 项）：`build` 过滤非 `Round04` 观测；`main` 的 `--check` 成功与失败、写文件与打印；`runpy` 入口。
- `k_shot_prediction`（3 项）：`identifiability` 非有限特征值与最小特征值不大于 0；`evaluate` 跳过曲线数不大于 k 的 condition 与 `identifiedOnly` 为空；`load_panel` 重复时间点与缺键 `KeyError`；`main` 相对与 `ROOT` 外绝对输出路径。

### D `validation/tests/test_r32_accuracy_misc.py`（21 项）

覆盖 `builtin_generalisation.py`、`ridge_profile.py`、`peak_decline.py`、`inventory_rounds.py`、`od_range_check.py`、`shared_n0_rng.py`：

- `builtin_generalisation`（4 项）：`load_units` 的 `roundId`、缺失 `roundId` 与重复时间点；`builtin_block` 与 `cond00007_block` 的 8 训练 + 4 开发、44 点完整曲线与缺口曲线；`build` 文档组装；`main` 写入与 `--check`。
- `ridge_profile`（3 项）：`first_curve` 多轮、多 unit 与无 `roundId`；`profile` 缩小 `N0_GRID` 与 `golden_section` 迭代后的网格、最优、band 与相对变化；`build` 与 `main` 写入与 `--check`。
- `peak_decline`（3 项）：`summarise` 非空 rows 的比例、中位数与 `medianRate`；`by_peak_band` 空 band 的 `None` 分支；`build` 三种 verdict 场景与超过 5 个 condition 的 `highestDeclineConditions`；`main` 的 `sanitize`、写入与 `--check`。
- `inventory_rounds`（3 项）：`load_datasets` 缺 JSON 目录跳过；`condition_of` 的 `None`、空字符串与 metadata 空值分支；`main` 的 `--json` 与文本分支（`df < 3` 与至少两个 condition 各 4 轮）。
- `od_range_check`（4 项）：`main` 的缺 JSON 目录跳过、perDataset 与 pooled 汇总；`decision` 的 entirely linear、达到 0.001 与 marginal 三类数据集；相对 `--json-out` 与 `ROOT` 外绝对路径；`shareAtOrAbove` 边界。
- `shared_n0_rng`（4 项）：`draw_python` 与 `draw_xoshiro` 的长度、唯一性、确定性与输入列表不被修改；`lambda_for` 的 m0、m1、statistic 与阈值边界；`build` 两臂与 comparison；`main` 的 `bothReject` 重算（含 `and` 右操作数分支）与 `--check`。

## 三、覆盖率前后对比

### 3.1 总表（`pycover.py`，include `validation/accuracy/`，17 文件 4516 可执行行）

| 口径 | 测试 | 命中/可执行 | 行覆盖率 |
| --- | --- | --- | --- |
| R11 基线 | `test_r11_accuracy_properties.py`（21 项） | 1669/4516 | **36.96%** |
| R32 新测试单独 | 4 个 `test_r32_accuracy_*.py`（99 项） | 4339/4516 | **96.08%** |
| R11 + R32 合并 | 21 + 99 = 120 项 | 4504/4516 | **99.73%** |
| R11 + R24 accuracy + R32 合并 | 21 + R24 的 3 个 accuracy 文件 + 99 项（临时并入 R24 测试，测后清理） | 4504/4516 | **99.73%** |

> **口径注**：R11 报告与 JSON 记录 `accuracy/*` 1669/4516 = 36.96%（`~/.capy/work/r11/py-coverage-after.json`）；本轮用同一 `pycover.py`（仅标准库 `sys.settrace`，可执行行由 `co_lines()` 推导）在当前 r32 树（main @ b055406）复测，基线一致（`~/.capy/work/r32/baseline-r11-verify.json`）。R32 新测试单独运行 4339/4516 = 96.08%（`~/.capy/work/r32/coverage-r32-alone.json`）；R11 + R32 合并 4504/4516 = 99.73%（`~/.capy/work/r32/coverage-r11-r32.json`）。R24 的 3 个 accuracy 测试文件（`test_r24_accuracy_fit.py`、`test_r24_accuracy_n0.py`、`test_r24_accuracy_misc.py`，位于 `worktrees/r24`，未合并）临时复制到 r32 树与 R11 + R32 合并运行，结果同为 4504/4516 = 99.73%（`~/.capy/work/r32/coverage-r11-r24-r32.json`），测后已删除临时文件；即 R32 已覆盖 R24 accuracy 测试覆盖的全部行，且 R24 accuracy 测试未额外增加命中行。R32 单独运行未覆盖的 177 行主要是 `k_shot_prediction.py` 的拟合与线性代数函数（112 行）与 `shape_models.py` 的 `fit_form` 等（43 行），这些由 R11 测试覆盖；R11 + R32 合并后仅剩 12 行（见 §3.2）。

### 3.2 逐模块对比

| 模块 | R11 基线 | R32 单独 | R11+R32 | R11+R24+R32 |
| --- | --- | --- | --- | --- |
| `bridging_correction.py` | 164/314 = 52.23% | 307/314 = 97.77% | 314/314 = 100.00% | 314/314 = 100.00% |
| `builtin_generalisation.py` | 80/188 = 42.55% | 185/188 = 98.40% | 187/188 = 99.47% | 187/188 = 99.47% |
| `composition_parameter_model.py` | 305/588 = 51.87% | 586/588 = 99.66% | 586/588 = 99.66% | 586/588 = 99.66% |
| `hierarchical_few_curve.py` | 96/343 = 27.99% | 343/343 = 100.00% | 343/343 = 100.00% | 343/343 = 100.00% |
| `inventory_rounds.py` | 21/95 = 22.11% | 94/95 = 98.95% | 94/95 = 98.95% | 94/95 = 98.95% |
| `k_shot_prediction.py` | 212/341 = 62.17% | 229/341 = 67.16% | 338/341 = 99.12% | 338/341 = 99.12% |
| `n0_information.py` | 113/260 = 43.46% | 259/260 = 99.62% | 260/260 = 100.00% | 260/260 = 100.00% |
| `n0_information_v2.py` | 32/160 = 20.00% | 160/160 = 100.00% | 160/160 = 100.00% | 160/160 = 100.00% |
| `od_range_check.py` | 15/93 = 16.13% | 91/93 = 97.85% | 92/93 = 98.92% | 92/93 = 98.92% |
| `partial_pooling_n0.py` | 54/294 = 18.37% | 293/294 = 99.66% | 294/294 = 100.00% | 294/294 = 100.00% |
| `peak_decline.py` | 53/142 = 37.32% | 140/142 = 98.59% | 141/142 = 99.30% | 141/142 = 99.30% |
| `ridge_profile.py` | 27/133 = 20.30% | 132/133 = 99.25% | 132/133 = 99.25% | 132/133 = 99.25% |
| `shape_models.py` | 192/470 = 40.85% | 427/470 = 90.85% | 469/470 = 99.79% | 469/470 = 99.79% |
| `shared_n0.py` | 128/370 = 34.59% | 369/370 = 99.73% | 370/370 = 100.00% | 370/370 = 100.00% |
| `shared_n0_rng.py` | 0/88 = 0.00% | 87/88 = 98.86% | 87/88 = 98.86% | 87/88 = 98.86% |
| `sigma_audit.py` | 97/312 = 31.09% | 312/312 = 100.00% | 312/312 = 100.00% | 312/312 = 100.00% |
| `smoothing_vs_shape.py` | 80/325 = 24.62% | 325/325 = 100.00% | 325/325 = 100.00% | 325/325 = 100.00% |
| **合计** | **1669/4516 = 36.96%** | **4339/4516 = 96.08%** | **4504/4516 = 99.73%** | **4504/4516 = 99.73%** |

### 3.3 残余未覆盖 12 行说明

| 文件:行 | 类型 | 说明 |
| --- | --- | --- |
| `composition_parameter_model.py:306` | 不可达 | `best_split` 中 `if best is None` 分支在 `total >= 8` 且成员非空时不可达（复核 R6 静态确认） |
| `k_shot_prediction.py:139` | 不可达 | `h[i]` 由 `max(1e-6, abs(point[i]) * 1e-4)` 生成，恒大于等于 `1e-6`，`if h[i] == 0.0` 不可达 |
| `k_shot_prediction.py:244` | 不可达 | 有限正定矩阵下 `deviations` 恒大于 0，`if any(value <= 0.0 ...)` 不可达 |
| `composition_parameter_model.py:766` | `__main__` 入口 | 默认运行会执行完整 GBDT 与真实工作簿读取，未用 `runpy` 覆盖 |
| `shape_models.py:616` | `__main__` 入口 | 默认运行会读取真实数据集并拟合五种形状，未用 `runpy` 覆盖 |
| `shared_n0_rng.py:131` | `__main__` 入口 | 默认运行会读取真实数据集并做完整 profile，未用 `runpy` 覆盖 |
| `od_range_check.py:139` | `__main__` 入口 | 默认运行读取真实数据集；未用 `runpy` 覆盖 |
| `inventory_rounds.py:147` | `__main__` 入口 | 默认运行读取真实数据集；未用 `runpy` 覆盖 |
| `ridge_profile.py:191` | `__main__` 入口 | 默认运行 3 数据集 × 19 网格点 × 60 次 `golden_section`，较重，未用 `runpy` 覆盖 |
| `peak_decline.py:199` | `__main__` 入口 | 默认运行读取真实数据集；未用 `runpy` 覆盖 |
| `builtin_generalisation.py:260` | `__main__` 入口 | 默认运行读取真实数据集；未用 `runpy` 覆盖 |
| `k_shot_prediction.py:485` | `__main__` 入口 | 默认运行读取真实 panel 并跑完整 Nelder-Mead 拟合，较重，未用 `runpy` 覆盖 |

其余 8 个模块的 `__main__` 入口行（`bridging_correction.py:462`、`hierarchical_few_curve.py:504`、`n0_information.py:400`、`n0_information_v2.py:244`、`partial_pooling_n0.py:429`、`shared_n0.py:547`、`sigma_audit.py:439`、`smoothing_vs_shape.py:432`）已由 `runpy` 入口测试覆盖。

## 四、发现但未修复的缺陷（记录，不在本轮改实现）

本轮未发现新的实现缺陷。复核确认 R11 §五 与 R24 §四 已记录缺陷仍在，测试按「只覆盖安全路径或明确标注当前行为」处理，未把缺陷写成应然断言：

1. `k_shot_prediction.select(..., "spread")` 的测试集污染：R32 未调用 `spread` 选择；`evaluate` 测试只用 `"first"`。
2. `ridge_profile.profile` 完美曲线除零：测试用带小扰动的合成曲线避开完美拟合。
3. `partial_pooling_n0._sd` 单值除零：单轮时 `psiSd` 为 `None`，未触发单值 `_sd`。
4. `builtin_generalisation.percentile_nearest_rank([])` IndexError：未传空列表。
5. `shared_n0_rng.build` 硬编码 `bothReject: True`：测试在 `build` 用例中加注释说明「当前行为：build 硬编码，main 按两臂重算」，并单独验证 `main` 的重算逻辑。
6. `composition_parameter_model` 的 `--check` 缺文件 `FileNotFoundError`、`load_targets` 的 `.replace("Round", "R")` 全量替换、`run_scheme` 缺 fold label 静默退回全列、`inner_alpha` 全折跳过：测试均先写 `OUT` 再跑 `--check`，Assay ID 避免多个 `Round` 子串，`keep` 提供完整标签，`inner_alpha` 用 48 行输入使内层训练集达到 20 行阈值。
7. `shape_models` 的 `shape(...)[0]` 未判 `None`：假 `fit_form` 保证 `shape` 返回非 `None`。
8. `hierarchical_few_curve.load_panel` 首曲线网格假设：测试使用统一时间网格。
9. `shared_n0.profile_log10_n0` 单点网格返回结构不一致：单点网格用例只断言 `log10N0`、`interiorMinimum`、`sse` 与 `len(grid)`，不断言 `grid` 元素结构。
10. `n0_information.fraction` 对 `log10_f0 >= 0` 抛 `ValueError`：测试使用负 `log10_f0`。
11. `partial_pooling_n0` sensitivity LORO 臂缺失：未断言 sensitivity 结果与 LORO 一致。
12. `sigma_audit` 空池除零：`build` 测试保证 pooled 非空且残差足够。

新增观察（低风险，未改实现）：

- `hierarchical_few_curve.py:442` 硬编码 `k in (1, 2)`，与模块常量 `K_VALUES` 耦合；`main` 测试显式设 `K_VALUES = (1, 2)` 规避。
- `composition_parameter_model.py:91` 在可靠性过滤前收集 `rounds`，不可靠行也会进入 `rounds` 列表（当前行为，未写成应然断言）。
- `bridging_correction.direction_consistency([])` 会在第 199 至 200 行除零（测试避开空列表）。
- `n0_information.main` 第 258 行按 `len(mean_curve) - len(parameters)` 作分母，若均值曲线恰好 4 点会除零（真实曲线 43 点）。
- `k_shot_prediction.py:139`、`244` 与 `composition_parameter_model.py:306` 为不可达死代码（见 §3.3）。

## 五、测试与验收

- **新增测试单独运行**：`/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r32_accuracy_*.py -q` → **99 passed in 0.58 s**（首轮 0.99 s；单文件均小于 1 秒）。
- **全量 Python 测试**：`/opt/anaconda3/bin/python3.12 -m pytest validation -q`（`flock /tmp/ecolab-heavy.lock` 串行）→ **441 passed in 71.87 s**（342 既有 + 99 新增；首轮 75.84 s）。
- **论文数值门禁**：`/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）。
- **版本检查**：`npm run check:version` → 通过（应用 6.2.1、分析 2.2.0、核心 2.0.0、模型 1.0.0）。
- **发布审计**：`npm run build:core && npm run build:web && npm run audit:release` → 通过（`Release audit passed for application 6.2.1`；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 93 文件）。
- **红线核对**：`git diff --name-only` 与 `git status --short` 只包含 4 个新增 `validation/tests/test_r32_accuracy_*.py` 与 `docs/archive/rounds/R32-optimization.md`；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试文件零改动；应用版本 6.2.1、验证程序 1.8.0 不变；已按 Captain 指示 push 并开 PR #16（未合并）。

## 六、前后基准对比

| 指标 | 改动前（main @ b055406） | 改动后（r32-accuracy-tests） |
| --- | --- | --- |
| `pytest validation -q` | 342 passed | **441 passed**（71.87 s；+99） |
| 新增测试 | 0 | **99**（4 个新文件） |
| `validation/accuracy/*` 行覆盖率（R11 口径） | 1669/4516 = 36.96% | R32 单独 **4339/4516 = 96.08%**；R11+R32 **4504/4516 = 99.73%**；R11+R24+R32 **4504/4516 = 99.73%** |
| 100% 覆盖模块数 | 0/17 | **8/17**（R11+R32 合并口径） |
| `paper_number_check.py` | 通过 | 通过 |
| `check:version` / `audit:release` | 通过 | 通过（scientific SHA-256 不变） |

## 七、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 新增测试（单独）
cd /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r32
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r32_accuracy_*.py -q

# 全量 Python 测试（重测试，flock 串行）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r05-rerun/run_locked.py \
  /opt/anaconda3/bin/python3.12 -m pytest validation -q

# R32 新测试单独覆盖率（include validation/accuracy/）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r32/pycover.py \
  --include validation/accuracy/ \
  --json ~/.capy/work/r32/coverage-r32-alone.json \
  -- /opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r32_accuracy_*.py -q

# R11 + R32 合并覆盖率（R11 测试从 ~/.capy/work/r32/test_r11_accuracy_properties.py 传入）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r32/pycover.py \
  --include validation/accuracy/ \
  --json ~/.capy/work/r32/coverage-r11-r32.json \
  -- /opt/anaconda3/bin/python3.12 -m pytest \
     ~/.capy/work/r32/test_r11_accuracy_properties.py \
     validation/tests/test_r32_accuracy_*.py -q

# 论文数值门禁与发布检查
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py \
  --root ~/.capy/work/r08/r07-evidence/inspection
export PATH=/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

## 八、动态工作流记录

- **分线阅读（L1 至 L5，只读，5 个子代理）**：按模块分组阅读 17 个 accuracy 模块、`gaps.md`、R11 测试与 R11/R24 缺陷记录，产出 120 条测试用例建议（每条附 path:line 与原文证据，初稿 status 一律 unconfirmed）。
- **独立复核（R6 至 R10，只读，5 个子代理）**：逐条打开引用位置核实，121 条发现中 112 条标 verified、9 条保留 unconfirmed 并写明原因与修正（主要是 `__main__` 入口 runpy 方案与若干缺少 monkeypatch 的测试思路）；复核员用只读 Python 探针核实了关键边界（`k_shot_prediction.identifiability` 两个矩阵、`shared_n0_rng.lambda_for` 阈值、`ridge_profile.profile` 与 `k_shot.evaluate` 合成输入、`inventory_rounds` 文本分支等）。
- **写手（W11 至 W15，4+1 个子代理）**：W11 写 `test_r32_accuracy_fit.py`（34 项）、W12 写 `test_r32_accuracy_n0.py`（25 项）、W13 写 `test_r32_accuracy_info.py`（15 项）、W14 写 `test_r32_accuracy_misc.py`（20 项）；W15 补齐 R11+R32 剩余可达未覆盖行（`bridging_correction` 76/82/441 至 458、`n0_information` 169/180/206、`n0_information_v2` 220 至 240、`shared_n0_rng` 114），共 +5 项。
- **独立测试复核（R16，只读，1 个子代理）**：逐行复核 4 个测试文件与 17 个源码模块，确认断言与实现一致、未把已记录缺陷写成应然断言、未写仓库目录、未依赖真实数据、随机性已固定；提出 4 条低风险建议（6 个模块入口行保留未覆盖、2 处浮点边界断言、5 个 runpy 测试未恢复 `sys.path`）。thread 采纳 `sys.path` 恢复（5 个 runpy 测试加 `monkeypatch.setattr(sys, "path", list(sys.path))`）与两处浮点边界注释，其余按 R24 先例保留并记录于 §3.3。
- **驳回循环**：thread 审阅复核结果，确认 9 条 unconfirmed 均有修正方案或明确保留原因；写手初稿运行中发现并修正 `pytest.approx` 不支持嵌套元组列表的问题；最终 99 项测试全绿。
- **汇总**：本文件、`00-账本/R32-结果.md` 与报告 `~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAQ0XFZNMDQWDQP8AFAEV370.md`。共 17 个子代理（L1 至 L5、R6 至 R10、W11 至 W15、R16、汇总 S17）；当前覆盖率与测试结果均由 thread 实际运行得到。

## 九、交付物

- 源码树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r32`（分支 `r32-accuracy-tests`，提交 `f3ce063`，已 push；PR #16：`https://github.com/Keng0nion/ecolab-antibiotic-modeling/pull/16`，未合并）。
- 新增测试：`validation/tests/test_r32_accuracy_fit.py`、`test_r32_accuracy_n0.py`、`test_r32_accuracy_info.py`、`test_r32_accuracy_misc.py`。
- 文档：`docs/archive/rounds/R32-optimization.md`（本文件）。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R32-立项.md`、`R32-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAQ0XFZNMDQWDQP8AFAEV370.md`。
- 测量与日志：`~/.capy/work/r32/`（`pycover.py`、`baseline-r11-verify.json`、`coverage-r32-alone.json`、`coverage-r11-r32.json`、`coverage-r11-r24-r32.json`、`gaps.md`、`line-L1.json` 至 `line-L5.json`、`review-R6.json` 至 `review-R10.json`、`pytest-full.log` 等）。
