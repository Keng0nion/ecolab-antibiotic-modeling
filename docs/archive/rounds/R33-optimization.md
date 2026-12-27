# R33：`validation/models` 其余模块分支覆盖补强（只新增测试，不改实现）

日期：2026-12-26（JST）　·　应用版本保持 `6.2.1`　·　验证程序版本不变（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r33`（分支 `r33-models-tests`，基于 `origin/main @ b0554060d34c0f2ca618a7f05d210f6d8a3a73c1`；已用 `git ls-remote origin main` 复验远程 main HEAD 一致）
线程：`jam_01MAQ0XGC80JBRRD9G4ZVPFDFY`
范围：只新增 `validation/tests/test_r33_profile.py`、`test_r33_observation_growth_registry.py`、`test_r33_regoes_curve_meta.py`（3 个文件、**24 项**）与 `docs/archive/rounds/R33-optimization.md`；补 `validation/models` 其余 6 个模块（`profile.py`、`observation.py`、`regoes_logistic.py`、`growth_curves.py`、`curve_meta.py`、`registry.py`）的分支、边界与错误路径测试。
约束：不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试文件与版本号；不改实现；不引入新依赖；不 push；本地提交可以；发现真实缺陷只记录，不把缺陷写成应然断言。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 新增测试 | 3 个文件 **24 项**：`test_r33_profile.py`（9）、`test_r33_observation_growth_registry.py`（6）、`test_r33_regoes_curve_meta.py`（9）。 |
| 新增测试单独运行 | **24 passed**（1.12 s，2 条 scipy `_numdiff` RuntimeWarning，与 R11 同类；不依赖网络与外部数据，只写 `tmp_path`）。 |
| Python 行覆盖率（6 模块，R11 同口径 `pycover.py`） | 现有测试单独运行 **1091/1117 = 97.67%**；R11 基线（411 项）**1098/1117 = 98.30%**；R11 与 R33 合并运行（435 项）**1111/1117 = 99.46%**（较 R11 基线 +13 行、+1.16 个百分点）。 |
| 分支覆盖率（6 模块，`branchcover.py`） | R11 基线（411 项）236 个条件分支中 **195 个完全覆盖（82.63%）**，37 partial、4 unreached；R11 与 R33 合并运行（435 项）**207 个完全覆盖（87.71%）**，27 partial、2 unreached（+12 个完全覆盖分支、+5.08 个百分点）。 |
| 剩余未覆盖 | 行 6 行：`profile.py` 465、468、476、481、486 与 `curve_meta.py` 146；分支 29 个：18 个死分支或不可达、8 个工具伪分支、3 个疑似缺陷路径（逐条见 §3.3 与 §3.4）。 |
| 契约验证 | `pytest validation -q`（r33 树单独）**366 passed**（71.87 s，342 项既有加 24 项新增）；`paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` 通过；`npm run check:version` 通过；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 92 文件）。 |
| 发现但未修复（记录） | 22 条疑似缺陷（§四），含高严重度 `simulate_piecewise` 采样时间晚于最后一段结束死循环、`fit_latent_growth` 全起点失败抛 `TypeError`、`profile_parameter` 负阈值返回 `identified` 但区间为空等；本轮按「只新增测试」约束不改实现，测试未将其写成应然断言。 |
| 动态工作流 | 共创建 **13 个子代理**：L1 至 L3 分线阅读、R1 至 R3 独立复核、W1 至 W3 写手、V1 至 V3 测试独立复核、S1 汇总；W2 与 W3 首稿各有一处断言错误被 thread 驳回并修正，V1 至 V3 的测试质量建议由 thread 在提交前收紧（见 §八）。 |

---

## 二、新增测试清单（3 个文件，24 项）

### A `validation/tests/test_r33_profile.py`（9 项）

覆盖 `validation/models/profile.py` 的异常处理、brentq 回退、阈值过滤与 `profile_latent_model` 聚合分支：

- `test_r33_fit_latent_growth_objective_exception_is_handled`：monkeypatch `profile_od_layer` 首次调用抛 `ValueError`，覆盖 `fit_latent_growth` 的 objective 异常捕获（212 至 213 行）；断言 `FIT_COMPLETED`、`converged` 与参数在 `DEFAULT_LATENT_BOUNDS` 内。
- `test_r33_optimize_free_starts_and_exception_fallback`：直接调用 `_optimize_free`，覆盖 `starts` 真分支（332 行）与 `wrapped` 异常捕获（327 至 328 行）；恒抛 `ValueError` 目标返回 `inf` 且保持 MLE，二次目标返回 0.5 与 0.4、5.0。
- `test_r33_profile_parameter_brentq_fallback_on_nan_gap`：二次目标在 `0.24 <= x[0] <= 0.249` 返回 0.0，使 brentq 评估到零 SSE 平台点、`delta_at` 返回 NaN（456 行）、`gap` 返回 NaN（491 行）并触发 `ValueError` 回退（505 至 508 行）；断言 lower 侧 `linear_interpolation_fallback`、upper 侧 `brentq_bisection_interpolation`。
- `test_r33_profile_parameter_relative_tolerance_zero_falls_back`：`relative_tolerance=0.0` 使 brentq 因 `xtol <= 0` 抛 `ValueError`，两侧均走回退（505 至 508 行）；断言区间与 `gridOnlyRange95` 一致。
- `test_r33_profile_parameter_raising_objective_not_assessed`：恒抛 `ValueError` 目标加 `mle_objective=1.0`，覆盖 `wrapped` 异常捕获（327 至 328 行）与 `nll is None` 时 delta 置 `None`（422 至 423 行）；断言 `NOT_ASSESSED`、1 个收敛点、4 个未收敛点。
- `test_r33_profile_parameter_crossing_not_in_first_grid_interval`：`point_count=7` 使 crossing 落在第二个区间，覆盖 `bracket` 与 `crossing_from_grid` 条件假分支（466、477 行）；断言区间约 `(0.2469708, 0.5530293)` 与 lower bracket `[0.4, 1/6]`。
- `test_r33_profile_latent_model_not_assessed_when_fit_sse_zero`：传入 `sumSquaredError=0.0` 的 fit，覆盖 `profile_latent_model` 的 `NOT_ASSESSED` 聚合分支（624 至 625 行）。
- `test_r33_thresholds_filter_none_and_nonfinite_scale`：`calibrated_threshold` 与 `bartlett_threshold` 的 `None` 过滤分支（85、106 行）以及 `bartlett_threshold` 非有限均值返回 `None`（110 至 111 行，`[1e308] * 20` 在 `np.errstate(over="ignore")` 下）。
- `test_r33_latent_fractions_extreme_negative_time_stays_bounded`：极端负时间 `latent_fractions_at([-100.0], 0.8, 9.0, 9.0)` 覆盖 `log_fraction <= 0` 的 0.0 分支（144 行）；只断言有限且在 `[0, 1]`，不断言具体 0.0，避免把疑似数值缺陷写成应然。

### B `validation/tests/test_r33_observation_growth_registry.py`（6 项）

覆盖 `observation.py`、`growth_curves.py`、`registry.py` 的剩余分支与边界：

- `test_r33_profile_od_layer_rejects_nonfinite_observed_od`：`observed_od` 为 `nan`、`inf`、`-inf` 时覆盖 `np.any(~np.isfinite(y))` 右操作数分支（91 至 92 行），断言 `ValueError`。
- `test_r33_latent_fraction_tolerance_band_clips_to_one`：`latent_fraction(9.0 + 1e-10, 9.0)` 裁剪为 1.0（`abs=1e-12`），`9.0 + 2e-9` 抛 `ValueError`；`profile_od_layer` 接受 `1.0 + 5e-10`、拒绝 `1.0 + 2e-9`，锁定 1e-9 容差语义（55、89 行）。
- `test_r33_fit_direct_od_custom_starts_selects_best`：自定义 `starts=[truth, far]` 与 `[far, truth]` 两次调用，覆盖 `starts is not None` 路径与 best 比较两种结果；断言收敛、目标值小于 `1e-12`、参数误差不超过 `1e-4`。
- `test_r33_registry_version_mismatch_reports_missing_record`：`parameter_set_version="9.9.9"` 与 `model_version="9.9.9"` 覆盖 id 匹配但 version 不匹配的短路分支（79 行），断言完整 `KeyError` 消息。
- `test_r33_registry_missing_records_key_and_empty_drugs`：在 `tmp_path` 写入缺 `records` 键、空 `records` 与合法记录加 `drugs: {}` 的注册表 JSON，覆盖 `.get("records", [])` 默认值、`_find_record` 耗尽循环与空 drugs 推导式（78 至 81、104、107、122 至 130 行）；断言 `psi_max_log10_per_h` 约 `0.43004285`、`drugs == {}`、`carrying_capacity_log10` 约 9.0。
- `test_r33_growth_model_parameters_default_drugs_and_capacity`：不传 `drugs` 构造 `GrowthModelParameters`，覆盖 `default_factory=dict` 与 `carrying_capacity_log10` 属性（56、59 至 61 行）。

### C `validation/tests/test_r33_regoes_curve_meta.py`（9 项）

覆盖 `regoes_logistic.py` 与 `curve_meta.py` 的剩余分支与数值边界：

- `test_r33_advance_population_log_odds_zero_duration_and_rate`：零时长与零速率分别覆盖 `or` 左右操作数（149 至 150 行），断言返回初始值 5.0。
- `test_r33_advance_population_log_odds_large_negative_argument`：`advance_population_log_odds(-10.0, 0.1, 1.0, 9.0)` 使 softplus argument 约 43.5，确定性回归 `argument > 36` 分支（161 至 162 行，R19 已覆盖），断言有限、不超过容量且与 `advance_population` 一致。
- `test_r33_simulate_piecewise_single_sample_across_multiple_segments`：三段零浓度加单个采样时间 3.0，使 `while` 连续迭代三次（236 至 243 行），断言结果与 `no_drug_growth_curve([3.0], 5.0, PARAMETERS)` 一致。
- `test_r33_ode_derivative_zero_rate`：速率恰为 0.0 的等号边界（175 至 176 行）。
- `test_r33_random_effects_filters_none_zero_and_nonfinite`：`variance=None`、`variance=0.0` 与 `value=inf` 分别覆盖过滤条件各分支（174 至 178 行），断言 `count == 1`、`estimate` 约 0.3、`standardError` 约 0.1、`method == "insufficient_curves"`。
- `test_r33_random_effects_hksj_dispersion_above_two`：`random_effects([0.0, 10.0, 10.0], [23.0, 1.0, 1.0])` 使 `hksj_dispersion` 约 2.1277，覆盖 `> 2.0` 值边界（249 行），断言 `variancesCalibrated is False` 与 REML 估计、标准误。
- `test_r33_random_effects_i_squared_half_boundary`：`random_effects([0.0, 2.0], [1.0, 1.0])` 的 `iSquared == 0.5`、`q == 2.0`、`degreesOfFreedom == 1`、`betweenCurveVariance == 1.0`。
- `test_r33_pool_curves_handles_none_standard_errors`：monkeypatch `curve_meta.per_curve_estimates` 返回标准误全为 `None` 的单条估计，覆盖 `pool_curves` 的 `None` 标准误分支（263 至 264 行）；断言 `count == 0`、`estimate is None`、`standardError is None`、`method == "insufficient_curves"`、`heterogeneous is False`。
- `test_r33_pool_curves_heterogeneous_boundary`：monkeypatch 返回两条 `PSI_MAX` 为 0.0 与 2.0、标准误均为 1.0 的估计，覆盖 `heterogeneous` 的 `iSquared == 0.5` 等号边界（276 至 278 行），断言 `heterogeneous is False`。

---

## 三、覆盖率前后对比

### 3.1 行覆盖率（`pycover.py`，6 模块，1117 个可执行行）

| 文件 | 现有测试单独运行（342 项） | R11 基线（411 项） | R11 与 R33 合并（435 项） | 变化（相对 R11 基线） |
| --- | --- | --- | --- | --- |
| `validation/models/profile.py` | 444/464 = 95.69% | 448/464 = 96.55% | **459/464 = 98.92%** | +11 行，+2.37pp |
| `validation/models/curve_meta.py` | 165/169 = 97.63% | 167/169 = 98.82% | **168/169 = 99.41%** | +1 行，+0.59pp |
| `validation/models/regoes_logistic.py` | 160/162 = 98.77% | 161/162 = 99.38% | **162/162 = 100.00%** | +1 行，+0.62pp |
| `validation/models/growth_curves.py` | 117/117 = 100.00% | 117/117 = 100.00% | **117/117 = 100.00%** | 0 |
| `validation/models/observation.py` | 111/111 = 100.00% | 111/111 = 100.00% | **111/111 = 100.00%** | 0 |
| `validation/models/registry.py` | 94/94 = 100.00% | 94/94 = 100.00% | **94/94 = 100.00%** | 0 |
| **合计** | **1091/1117 = 97.67%** | **1098/1117 = 98.30%** | **1111/1117 = 99.46%** | **+13 行，+1.16pp** |

> 口径注：`pycover.py` 仅用标准库 `sys.settrace`，可执行行由 `co_lines()` 推导，与 coverage.py 口径可能有 1 至 2 行差异。现有测试单独运行基线为 `~/.capy/work/r33/baseline-existing.json`；R11 基线为临时并入 R11 的 4 个 `test_r11_*.py` 后运行 411 项（`baseline-r11.json`）；合并结果为同一 4 个 R11 文件加 3 个 R33 文件运行 435 项（`after-r11-r33.json`）。R33 树自身不含 R11 测试文件，`pytest validation -q` 为 366 passed（342 项既有加 24 项新增）。

### 3.2 分支覆盖率（`branchcover.py`，Python 3.12 `sys.monitoring` BRANCH 事件加 `dis` 静态分支）

| 文件 | R11 基线（411 项） | R11 与 R33 合并（435 项） | 变化 |
| --- | --- | --- | --- |
| `validation/models/profile.py` | 96/122 = 78.69%（22 partial、4 unreached） | **101/122 = 82.79%**（19 partial、2 unreached） | +5 个完全覆盖分支，+4.10pp |
| `validation/models/curve_meta.py` | 30/34 = 88.24%（4 partial） | **32/34 = 94.12%**（2 partial） | +2 个，+5.88pp |
| `validation/models/observation.py` | 16/18 = 88.89%（2 partial） | **17/18 = 94.44%**（1 partial） | +1 个，+5.55pp |
| `validation/models/regoes_logistic.py` | 28/33 = 84.85%（5 partial） | **31/33 = 93.94%**（2 partial） | +3 个，+9.09pp |
| `validation/models/growth_curves.py` | 19/20 = 95.00%（1 partial） | **19/20 = 95.00%**（1 partial） | 0 |
| `validation/models/registry.py` | 6/9 = 66.67%（3 partial） | **7/9 = 77.78%**（2 partial） | +1 个，+11.11pp |
| **合计** | **195/236 = 82.63%**（37 partial、4 unreached） | **207/236 = 87.71%**（27 partial、2 unreached） | **+12 个，+5.08pp** |

> 口径注：`branchcover.py` 用 `sys.monitoring` 记录条件跳转弧，静态分支由 `dis` 的 `POP_JUMP_IF_*`、`FOR_ITER`、`SEND` 推导；`FOR_ITER` 出口已按 `END_FOR` 后一条指令修正。该工具会把 `with` 与 `try/except` 的异常匹配伪分支计入，因此原始百分比低于真实条件分支覆盖率；剩余 29 个未完全覆盖分支的归类见 §3.3。覆盖率在最终断言微调前测得；微调只收紧断言、修正 docstring 并增加一次同分支拟合调用，不改变覆盖路径。

### 3.3 剩余 29 个未完全覆盖分支归类

| 类别 | 数量 | 位置与原因 |
| --- | ---: | --- |
| 死分支或不可达 | 18 | `profile.py` 422（`minimum is None` 不可达）、432（`not converged` 被前条件短路）、466（`outer_delta > threshold` 假分支不可达）、468（bracket 循环耗尽返回 `None` 不可达）、475（`delta is None` 在 `assessed` 为真时不可达）、479（`span` 必大于 0）、486（`refine_side` 的 `limits is None` 不可达）、523 两处与 528 两处（`refinement` 恒真、回退 `converged` 恒真）、261（`FIT_FAILED` 不可达）、297（`profile_grid` 第二次迭代回边不可达）、358（生成器等长 `zip` 退出边不可达）；`observation.py` 53（`fraction < 0` 恒假）；`curve_meta.py` 145（合法正方差下 `denominator <= 0` 不可达）；`regoes_logistic.py` 219（首个比较在合法输入下恒真）；`growth_curves.py` 160（生成器等长 `zip` 退出边不可达）。 |
| 工具伪分支 | 8 | `profile.py` 137、142（`with np.errstate` 上下文管理伪分支）、212、327、505（`try/except` 异常匹配伪分支，处理器体已覆盖）；`curve_meta.py` 73（`try/except LinAlgError` 异常匹配伪分支，R11 已覆盖处理器体）；`registry.py` 66（`except KeyError` 异常匹配伪分支，R19 已覆盖处理器体）、73（`with path.open` 上下文管理伪分支）。 |
| 疑似缺陷路径 | 3 | `profile.py` 472（循环耗尽到 `return None` 仅在负阈值或 NaN 阈值时发生）、477（`outer_delta > threshold` 假分支仅 NaN 阈值可达）、`regoes_logistic.py` 239（采样时间晚于最后一段结束的 `stop > cursor` 假分支导致死循环）；本轮按立项避开，未写成应然断言。 |

### 3.4 剩余 6 行未覆盖

| 文件:行 | 原因 |
| --- | --- |
| `validation/models/profile.py:465` | `bracket` 内 `delta is None` 的 `continue`，`assessed` 为真时不可达。 |
| `validation/models/profile.py:468` | `bracket` 循环耗尽返回 `None`，与 `crossing_from_grid` 条件相同，不可达。 |
| `validation/models/profile.py:476` | `crossing_from_grid` 内 `delta is None` 的 `continue`，`assessed` 为真时不可达。 |
| `validation/models/profile.py:481` | `crossing_from_grid` 返回 `None`，仅在负阈值或 NaN 阈值时可达（疑似缺陷路径）。 |
| `validation/models/profile.py:486` | `refine_side` 的 `limits is None` 返回 `None`，不可达。 |
| `validation/models/curve_meta.py:146` | `_reml_tau_squared` 的 `denominator <= 0` 中断，合法正方差下不可达。 |

---

## 四、疑似缺陷记录（本轮不修复，测试未写成应然断言）

### `validation/models/profile.py`（7 条）

1. **212 至 213、255 行（`fit_latent_growth`，中）**：`starts=[]` 或 `observed_od` 含负值、NaN、空观测时，所有起点目标值为 `inf`，`best_vector` 保持 `None`，第 255 行 `evaluate(best_vector)` 抛 `TypeError`，而不是返回 `FIT_FAILED`。
2. **435 至 451、477 至 481 行（`profile_parameter`，中）**：`threshold` 未校验为正且有限；`threshold < 0` 或 NaN 时所有 delta 大于等于 0，`left_open` 与 `right_open` 为 `False`，`status` 变为 `identified`，但 `profileCompatibleRange95` 的 lower 与 upper 均为 `None`；`threshold = 0` 得到 lower 等于 upper 等于 estimate 的退化区间。
3. **380 至 381 行（`profile_parameter`，低）**：`mle_objective` 为 `None` 时直接调用 `objective`，没有像 `wrapped` 那样捕获 `ValueError` 与 `FloatingPointError`；`objective` 在 MLE 处抛异常会直接传播，而不是走 `NOT_ASSESSED`。
4. **118 至 122 行（`gaussian_profile_nll`，低）**：只检查 `sum_squared_error <= 0.0`，未检查 `sum_squared_error / observation_count` 下溢为 0.0；例如 `gaussian_profile_nll(1e-320, 10**10)` 会进入 `math.log(0.0)` 抛 `ValueError`。
5. **141 至 145 行（`latent_fractions_at`，低）**：只做 `np.minimum(1.0, ratio)`，未把负 ratio 截到 0；初始值大于容量且时间为负时可返回负分数（如 `latent_fractions_at([-1.0], 0.8, 10.0, 9.0)` 约 `-0.21373842`），随后 `profile_od_layer` 抛 `ValueError`。
6. **155 至 172 行（`_metrics`，低）**：`unit_ids` 为空时 `per_unit` 为空，`np.mean([])` 产生 NaN 与 RuntimeWarning，`macroRmse` 为 nan。
7. **379 至 397 行（`profile_parameter`，中）**：MLE 越界或为 NaN 时，`profile_grid` 夹取后的网格点都不等于 `estimate`，所有点走 `_optimize_free`，`mle_objective` 被忽略，最终静默返回 `ASSESSED` 与 `identified`。

### `validation/models/observation.py`（4 条）

8. **124 至 126 行（`profile_od_layer`，中）**：docstring 称并列时优先 interior，但排序键为 `(SSE, baseline, scale, tag)`，tag 字符串使 `baselineOd_lower_bound` 字典序小于 `none`；interior 与 baseline 候选并列时选中 `baselineOd_lower_bound` 而非 interior，与 docstring 不一致。
9. **52 至 55 行（`latent_fraction`，低）**：NaN 输入时 `fraction < 0` 与 `fraction > 1.0 + 1e-9` 均为假，最终返回 NaN 而不抛 `ValueError`。
10. **109 至 118 行（`profile_od_layer`，低）**：`minimum_scale_od` 未校验正数；传 0 或负数时可返回 `scale_od <= 0`，违反 docstring 的 `scaleOd > 0` 与 `apply_od_layer` 的约束。
11. **61 至 65 行（`apply_od_layer`，低）**：只检查 `baseline_od < 0` 与 `scale_od <= 0`，未检查 NaN 或 inf；NaN 参数绕过比较并返回 NaN。

### `validation/models/growth_curves.py`（4 条）

12. **81 至 84 行（`maximum_od_slope`，中）**：未知模型不校验，条件表达式把非 logistic 一律按 gompertz 的 `np.e` 处理，返回 `amplitude * rate / e` 而非抛 `ValueError`，与 `curve`、`jacobian` 的未知模型行为不一致。
13. **127 行（`fit_direct_od`，低）**：空 trajectories 在 `1.0 / len(trajectories)` 处抛 `ZeroDivisionError`，且早于模型名校验；`mean_trajectory_mse` 对空 trajectories 抛 `ValueError`，两者不一致。
14. **138 至 147、174 行（`fit_direct_od`，中）**：`starts=[]` 时跳过默认起点，`for start in starts` 零次迭代，`best` 保持 `None` 并直接返回 `None`，同时跳过模型与 bounds 区间合法性校验。
15. **69 至 75 行（`jacobian`，低）**：gompertz 在极端负 z（约 `z < -709`）时 `np.exp(-z)` 溢出为 inf，`fraction * exponent` 变成 `0 * inf = nan`，返回含 NaN 的列。

### `validation/models/registry.py`（2 条）

16. **91 至 97、115 至 116 行（`load_growth_model_parameters`，中）**：docstring 声称会把重算的 psiMax 与 registry 中存储的 derived value 比较并在不一致时失败，但代码从未读取 `parameters["growth"]["psiMax"]`；存储 `value: 999` 仍静默加载成功。
17. **115 至 116、59 至 61 行（`load_growth_model_parameters`、`carrying_capacity_log10`，低）**：`doubling_minutes` 与 `carryingCapacity` 未校验正数；`doublingTime.value=0` 抛 `ZeroDivisionError`，负值得到负 psiMax，`carryingCapacity.value <= 0` 加载时不报错、访问 `carrying_capacity_log10` 时才由 `math.log10` 抛 `ValueError`。

### `validation/models/regoes_logistic.py`（4 条）

18. **149 至 157 行（`advance_population_log_odds`，中）**：不校验 `duration_hours < 0`，也不在入口校验 `log10_population > carrying_capacity_log10`；负时长直接按公式返回，高于容量且正速率时仅因 `math.log` 定义域偶然抛 `ValueError`，零时长或负速率时不报错，与 `advance_population` 的显式校验不一致。
19. **233 至 236 行（`simulate_piecewise`，中）**：不校验 `sample_times` 非降序；乱序输入不报错且复用已前进的 cursor，导致较早时间点报告较晚时刻的状态。
20. **236 至 243 行（`simulate_piecewise`，高）**：采样时间晚于最后一段结束超过 `1e-12` 时，`exposure_at` 回退到最后一段，`stop = min(target, last_end) <= cursor`，`stop > cursor` 为假，cursor 不更新，外层 `while` 永远为真，形成死循环；本轮未执行该输入。
21. **267 至 275 行（`no_drug_growth_curve`，中）**：不校验 `initial_log10_population <= carrying_capacity_log10`，也不校验 `times_hours` 非负；初始值高于容量时 `min(1.0, fraction)` 截断为 1.0，返回容量值而非初始值（如 `no_drug_growth_curve([0.0], 10.0, PARAMETERS)` 返回 9.0），负时间静默返回下降后的值。

### `validation/models/curve_meta.py`（1 条）

22. **174 至 178、183、144 行（`random_effects`、`_reml_tau_squared`，低）**：过滤条件检查 `math.isfinite(value)` 但未检查 `math.isfinite(variance)`；`variance=inf` 会通过过滤，单曲线返回 `standardError=inf`（`json.dumps(allow_nan=False)` 会失败），多曲线时 inf 方差被当作零权重，全部方差为 inf 时在 `_reml_tau_squared` 第 144 行 `1.0 / 0.0` 抛 `ZeroDivisionError`。

---

## 五、验证结果

| 验证 | 结果 |
| --- | --- |
| 新增 3 个测试文件单独运行 | **24 passed**（1.12 s，2 条 scipy `_numdiff` RuntimeWarning；命令输出见 `~/.capy/work/r33/` 最终运行记录）。 |
| Python 3.12.7 `pytest validation -q`（r33 树单独） | **366 passed**（71.87 s；342 项既有加 24 项新增；`~/.capy/work/r33/pytest-full.log`）。 |
| 覆盖率运行（临时并入 R11 的 4 个测试文件） | 行覆盖 **435 passed**（147.09 s，`after-r11-r33.log`）；分支覆盖 **435 passed**（108.45 s，`after-branch-r11-r33.log`）；临时复制的 R11 测试文件已删除，`git status` 仅 3 个新增测试文件。 |
| `validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` | 通过（exit 0，`all manuscript number checks passed`）。 |
| `npm run check:version` | 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）。 |
| `npm run build:core && npm run build:web && npm run audit:release` | 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 92 文件；`dist/release-manifest.sha256` 生成；`~/.capy/work/r33/build-audit-release.log`）。注：未构建时直接运行 `npm run audit:release` 会因缺少 `dist/core` 失败，先构建后通过。 |
| 红线核对 | `git status` 仅 3 个新增测试文件与 `docs/archive/rounds/R33-optimization.md`；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试零改动；应用版本 6.2.1 不变；未 push；未安装软件或引入依赖；`dist/` 已被 `.gitignore` 忽略。 |

---

## 六、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 新增测试（单独）
/opt/anaconda3/bin/python3.12 -m pytest \
  validation/tests/test_r33_profile.py \
  validation/tests/test_r33_observation_growth_registry.py \
  validation/tests/test_r33_regoes_curve_meta.py -q

# 全量
/opt/anaconda3/bin/python3.12 -m pytest validation -q

# 行覆盖率（R11 基线：临时复制 R11 的 4 个 test_r11_*.py 后运行 411 项）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r24/pycover.py \
  --include validation/models/profile.py \
  --include validation/models/observation.py \
  --include validation/models/regoes_logistic.py \
  --include validation/models/growth_curves.py \
  --include validation/models/curve_meta.py \
  --include validation/models/registry.py \
  --json ~/.capy/work/r33/after-r11-r33.json \
  -- /opt/anaconda3/bin/python3.12 -m pytest validation/tests -q

# 分支覆盖率（同一测试集合）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r33/branchcover.py \
  --include validation/models/profile.py \
  --include validation/models/observation.py \
  --include validation/models/regoes_logistic.py \
  --include validation/models/growth_curves.py \
  --include validation/models/curve_meta.py \
  --include validation/models/registry.py \
  --json ~/.capy/work/r33/after-branch-r11-r33.json \
  -- /opt/anaconda3/bin/python3.12 -m pytest validation/tests -q

# 论文数值门禁与发布检查
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

---

## 七、动态工作流记录

- **分线阅读（3 个子代理）**：L1 负责 `profile.py`，L2 负责 `observation.py`、`growth_curves.py`、`registry.py`，L3 负责 `regoes_logistic.py`、`curve_meta.py`；每条 finding 附 `path:line` 与原文证据，初稿 status 一律 `unconfirmed`，输出保存于 `~/.capy/work/r33/reading-L1.json`、`reading-L2.json`、`reading-L3.json`。
- **独立复核（3 个子代理）**：R1 至 R3 未参与初稿，逐条打开引用位置核实并修正初稿错误（如 R1 修正第 401 行组合已覆盖、R2 修正 `growth_curves.py:172` 两种结果已覆盖、R3 修正 `regoes_logistic.py:162` 已被 R19 覆盖），输出保存于 `~/.capy/work/r33/review-R1.json`、`review-R2.json`、`review-R3.json`。
- **写手（3 个子代理）**：W1 写 `test_r33_profile.py`，W2 写 `test_r33_observation_growth_registry.py`，W3 写 `test_r33_regoes_curve_meta.py`；只写各自文件，不运行重测试。
- **驳回循环**：W2 首稿把「model 合法、parameter-sets 为 `{}`」的 `KeyError` 消息误写成 model id，W3 首稿把 `standardErrors` 全为 `None` 时 `pool_curves` 的 `count` 误写成 1、`estimate` 误写成 0.4；thread 运行新增测试发现 2 项失败后驳回，W2 与 W3 各自修正，复跑 24 passed。
- **测试独立复核（3 个子代理）**：V1 至 V3 未参与写稿，逐条核对测试输入、断言、重复性与红线；V1 指出 `evaluations >= 0` 恒真，V2 指出 `pytest.approx(1.0)` 容差过宽且 `fit_direct_od` 未触发 `candidate < best` 真分支，V3 指出 docstring 把正 softplus argument 写成 negative；thread 已收紧 `abs=1e-12`、改为 `evaluations > 0`、增加 `starts=[far, truth]` 第二次调用并修正 docstring，输出保存于 `~/.capy/work/r33/test-review-V1.json`、`test-review-V2.json`、`test-review-V3.json`。
- **汇总（1 个子代理）**：S1 合并去重、保留 `unconfirmed` 标记，给出 conclusion、verified、notCovered、options、recommendedPlan、remainingBranches 与 defects；输出保存于 `~/.capy/work/r33/` 汇总记录，并据此撰写本文件与台账结果。
- **子代理统计**：共 13 个（L1 至 L3、R1 至 R3、W1 至 W3、V1 至 V3、S1），均继承线程模型，分批启动；子代理只读或只写自己负责的文件，未运行重测试；重测试与覆盖率由 thread 用共享锁串行执行。

---

## 八、交付物

- 源码树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r33`（分支 `r33-models-tests`，本地提交，不 push）：新增 `validation/tests/test_r33_profile.py`、`test_r33_observation_growth_registry.py`、`test_r33_regoes_curve_meta.py`、`docs/archive/rounds/R33-optimization.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R33-立项.md`、`R33-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAQ0XGC80JBRRD9G4ZVPFDFY.md`。
- 测量与日志：`~/.capy/work/r33/`（`branchcover.py`、`baseline-existing.json`、`baseline-r11.json`、`branch-baseline-r11-v2.json`、`after-r11-r33.json`、`after-branch-r11-r33.json`、`pytest-full.log`、`build-audit-release.log`、`reading-L1.json` 至 `reading-L3.json`、`review-R1.json` 至 `review-R3.json`、`test-review-V1.json` 至 `test-review-V3.json` 等）。
