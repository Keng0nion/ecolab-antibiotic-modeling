# R10：算法与数值稳健性（不新增功能）

日期：2026-12-25（JST）　·　验证程序 `1.6.0 → 1.8.0`（R09 1.7.0，R10 1.8.0）　·　应用版本保持 `6.2.1`
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（R09 已合并；R10 rebase 到新 main）。
范围：profile-likelihood 端点求根稳健性、Raue (2009) 风格可识别性/收敛诊断（opt-in）、极端权重/方差数值稳定性守卫；不改 JS 应用/科学核心，不改论文结论数值。
约束：应用版本保持 `6.2.1`；`src/`、`index.html`、`schemas/`、`data/`、`paper/`、Foerster 数据集 v1 零改动；默认路径输出逐字节不变；不修改既有测试阈值/断言；不引入新方法/新功能。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 端点求根稳健性 | `_find_endpoint` 在受限拟合失败时按 0.5 倍步长重试（最多 4 次），仍失败则返回最后一个可信的 `inside` 点并记录 `fit_failed=True`，不再返回 `inf` 或把失败点当作穿越；加入失败停滞上限（8 次失败循环 / 200 次迭代 / 最小步长 `1e-12·span`），修复失败点附近无限逼近的循环。非单调 profile 通过自适应子网格细化定位第一交点；`brentq` 失败回退到方向正确的 `_bisect_crossing`。`_Profile.eval` 在热启动失败后从 `z_best`、盒中点重试；`_fit_success` 接受 `optimality ≤ 1e-6` 的收敛结果。 |
| Raue 2009 诊断（opt-in） | `analyze(..., diagnostics=True)` 与 CLI `--diagnostics` 新增 `profile_diagnostics`、`identifiability`、`convergence_diagnostics` 三个键；默认 `diagnostics=False` 不写任何新键。逐参数分类 `identified` / `practical_non_identifiable` / `structural_non_identifiable` / `boundary_constrained` / `fit_failed` / `exact_fit` / `not_assessed`；汇总 `identified` / `partially_identified` / `not_identified` / `exact_fit` / `not_assessed`。含开侧、单侧、profile 单调性、网格穿越/局部极小/失败点、不对称度、评估/重试/失败计数、多起点聚类与 KKT 残差。 |
| 数值稳定性守卫 | `_trigamma_inverse` 大 x 渐近分支；`_pooled_scale` 过滤非有限/非正方差；`fit_f_dist` 退化回退；`_winsorized_moments` 小 `df2` 钳制；`_safe_scale_and_fstat` 防溢出；`fit_f_dist_robustly` 对非有限矩估计回退；`_heterogeneity` 极端权重/溢出守卫；`_fit_weights` 极端权重尺度归一化；`_is_exact_fit` 尺度不变精确拟合判定；`profile.py` 的 `latent_fractions_at` 饱和极限替代 NaN。 |
| 真实缺陷修复（B 调研） | 权重整体尺度 `w=1e-6`（均匀方差 `1e12`）原在 `nfev=1` 误停并返回错误局部解；修复后 WLS/adaptive-eb 恢复 OLS 参数与正确 SSE。均匀方差 `1e300` 原被误判 `EXACT_FIT`；修复后 `GRID_CONSISTENT`。`fit_f_dist_robustly` 在 `var=geomspace(1e-300,1e300,10)` 原抛 `ValueError` 或静默 NaN；修复后有限、0 警告。 |
| 测试强度 | 新增 `validation/tests/test_r10_optimization.py` **29 项**（只新增，不改既有测试）；Python 基线 261（R09 后）→ **290 passed**。 |
| 文档同步 | 新增本文档；`docs/INDEX.md` 加 R10 并重排编号（78 份顶层文档含索引）；`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`docs/limitations.md` 同步。 |
| 版本契约 | 应用版本保持 `6.2.1`；`validation/__init__.py` `1.6.0 → 1.8.0`；默认 CLI 五方法 JSON 与改动前逐字节相同；引擎指纹（r02 五方法 + Foerster 五方法）逐字段相同。 |
| 未落地（记录） | `_algebraic_starts` 的 `g=(1-q)+rho*q` 与 `predict` 的 `(1-q)-rho*q` 符号不一致（真实起点启发式缺陷，但修复会改变默认起点/输出，本轮为逐字节不变不落地）；C1 共享 `predict`/`model_jac` 中间量等性能优化未落地；极端混合方差（跨 600 个数量级）不再抛异常但仍有少量 RuntimeWarning。详见 §七。 |

---

## 二、背景与证据

### 2.1 调研输入

- **B 只读调研**（`~/.capy/work/r10/B/B.md`）：在干净 HEAD `1221907` 副本上做 cProfile、阶段分解与数值探针。r02 五方法单次中位 0.615–0.733 s（load≈7.8–8.2）；耗时结构为端点求根 34.5–37.9%、profile 网格 25.8–27.5%、初始 26 起点 13.7–19.1%、REML 9.4–15.7%、LOO 4.1–5.2%。探针发现 §一 所列真实缺陷（权重尺度、均匀/混合方差、`fit_f_dist_robustly` 极端方差、`_algebraic_starts` 符号）。
- **A 只读调研**（`~/.capy/work/r10/A.md`）：独立复核 profile 端点/失败路径、Raue 分类缺口、多起点选择、Tobit 极端 `zc`、Foerster 19_3 CIP 两组 σ 顶下界、`_winsorized_moments`/`_heterogeneity`/`_algebraic_starts`/`latent_fractions_at` 数值边界与性能热点；其候选与本轮实现高度重叠，未落地项见 §七。
- **C 只读调研**（`~/.capy/work/r10/C.md`）：Raue et al. (2009) 的 profile-likelihood 分类、收敛诊断与测试缺口对照；确认现有测试未覆盖失败受限拟合、非单调 profile、诊断分类与极端权重。
- **文献扫描**（`00-账本/文献扫描-2026-12-25-覆盖率校准.md`）：Venzon–Moolgavkar Newton → bisection/自适应网格 → trust-region 的端点回退链；F 阈值与 LR 的换算 `LR ≤ n log(1 + F/(n-p))`；边界参数（ψmin≈0、κ 大）的 `0.5χ²_0 + 0.5χ²_1` 混合阈值（95% 单侧 2.706）或 Feldman–Cousins；Raue 2009 结构/实际不可识别分类；Kreutz 2012 PPL 预测带。本轮只实现 Raue 风格分类与收敛诊断，混合阈值/PPL 未落地（见 §七）。

### 2.2 既有行为与缺口

- `_find_endpoint` 原在受限拟合失败时直接返回 `inf` 或把失败点当作穿越；在失败点附近反复“减半步长成功、放大步长失败”会无限逼近失败边界（本轮探针复现并修复）。
- `_Profile.eval` 原只从最近缓存点热启动一次；失败即记 `failed`，没有从 `z_best`/盒中点重试。
- 原输出没有 Raue 风格的可识别性分类、profile 形状指标或多起点收敛摘要；用户只能看 `profile_intervals` 的 `low_at_bound`/`high_at_bound` 与 `boundary`。
- 极端但合法的有限正方差（如均匀 `1e12`、`1e300`、`1e-300`，或跨 600 个数量级）会触发优化器绝对容差误停、`EXACT_FIT` 误判、`_winsorized_moments` 的 0/0 或 `_heterogeneity` 的溢出异常。

---

## 三、实现

### 3.1 端点求根稳健性（`validation/models/two_stage_regoes.py`）

- **`_Profile.eval` 重试**：热启动失败后依次从 `z_best`、盒中点重试（`np.array_equal` 去重）；全部失败才 `failed += 1` 并缓存 `(inf, None, False)`。新增 `retries`、`retry_successes` 计数与 `eval_ok(q)`；`delta(q)` 在 `sse_base <= 0` 时返回 0（`sse <= 0`）或 `inf`。
- **`_fit_success(r, sse)`**：`sse` 有限且（`r.success` 或 `r.optimality ≤ 1e-6`）即接受；`_restricted_fit` 与 `_restricted_fit_weights` 统一使用。
- **`_find_endpoint`**：
  - 失败点先以 `step*0.5` 重试最多 4 次；找到可行点则继续，否则返回 `(inside, False, d_in)` 并记录 `fit_failed=True`。
  - 停滞上限：失败循环 ≥8 次、迭代 ≥200 次或步长 `< 1e-12·max(1, span)` 时返回 `inside` 并标记 `fit_failed=True`，避免无限逼近。
  - 非单调检测：仅在继续向外移动时比较 `d < prev_d - tol`（`tol = 1e-8·max(1, threshold)`）；检测到后在 `inside`/`outside` 间采样 8 点找第一交点，再交给 Brent/二分。
  - `brentq` 包 `try/except (ValueError, RuntimeError)`；失败回退 `_bisect_crossing`（保持 `inside` 为 `delta ≤ threshold`、`outside` 为 `delta > threshold` 的方向）；根处 `delta` 非有限则标记 `fit_failed`。
  - `endpoint_records[(direction, threshold)]` 保存 `fit_failed`、`non_monotone`、`refined`；兼容只实现 `j`/`z_best`/`delta` 的最小 fake profile（R08 测试保持通过）。
- **`_algebraic_starts`**：提升 `log_rho`、`log_m`、`log_k` 到循环外（同值只算一次，默认输出逐字节不变）。

### 3.2 Raue 2009 诊断（opt-in）

`analyze(..., diagnostics=True)` 与 `_analyze_groups(..., diagnostics=True)` 在既有键之外写入：

- **`profile_diagnostics`**：`status` 为 `assessed` / `exact_fit` / `not_assessed`；`criterion` 说明有限盒、条件于模型/边界/权重、F(1,n−4) 阈值映射到 delta-NLL（不是渐近 χ²₁）；`parameters` 逐参数包含：
  - `classification`：`identified`（两侧都穿越阈值）、`practical_non_identifiable`（至少一侧在盒边界仍开放）、`structural_non_identifiable`（两侧都在盒边界仍开放，盒内结构候选，非全局证明）、`boundary_constrained`（点估计在盒边界）、`fit_failed`（受限重拟合重试后仍失败）、`exact_fit`、`not_assessed`；
  - `open_lower`/`open_upper`、`low_at_bound`/`high_at_bound`、`one_sided`、`profile_flat`、`boundary_constrained`、`low_fit_failed`/`high_fit_failed`；
  - `monotone`、`non_monotone_refined`、`delta_nll_at_lower_bound`/`delta_nll_at_upper_bound`；
  - 网格形状：`max_grid_delta_nll`、`grid_threshold_crossings`、`grid_monotone`、`grid_monotone_violations`、`grid_local_minima`、`grid_failed_points`；
  - `asymmetry_log = log|high/estimate| − log|estimate/low|`；
  - `n_evaluations`、`n_finite_evaluations`、`n_failed`、`n_retries`、`n_retry_successes`、`threshold`、`method`。
  - `summary` 汇总各分类计数、`structural_candidate`、`any_one_sided`、`any_fit_failed`、`any_non_monotone`。
- **`identifiability`**：`status` 为 `identified`（四参数均 identified）、`partially_identified`（部分 identified）、`not_identified`（无 identified；含全边界/全失败情形，需看 `parameters`）、`exact_fit`、`not_assessed`；含 `parameters`、`open_sides`、`one_sided_parameters`、`structural_candidates`、`practical_non_identifiable`、`boundary_constrained`、`fit_failed`、`local_rank_deficient`（`inference.jacobian_rank < 4`）、`criterion`、`note`。
- **`convergence_diagnostics`**：`status` 为 `converged` / `converged_with_profile_failures` / `not_converged` / `not_assessed`；含 `full_fit_success`、`full_fit_optimality`、`full_fit_nfev`、`n_starts`、`n_converged_starts`、`n_finite_starts`、`best_sse`、`best_start_index`、`n_starts_within_1e-6`、`n_distinct_local_minima`（起点 z 距离 >0.05 聚类）、`second_best_distinct_sse`、`second_best_gap_relative`、`restarts`、`cycles`、`profile_evaluations`、`profile_failed_points`、`profile_retries`、`profile_retry_successes`、`profile_endpoint_failures`、`grid_failed_points`、`kkt_violation`、`note`。
- `EXACT_FIT` 时 `profile_diagnostics.status='exact_fit'`、逐参数 `exact_fit`，`identifiability.status='exact_fit'`；`NOT_ASSESSED`（含 `best is None` 早退）时三者均为 `not_assessed`，且仍写齐键、严格 JSON 可序列化。
- 默认 `diagnostics=False` 不写上述三个键；`best is None` 早退也不写（除非 `diagnostics=True`）。既有键值不变。

### 3.3 数值稳定性守卫

- **`_trigamma_inverse`**：`x > 1e7` 用 `y0 = 1/sqrt(x − π²/6)`、`y = y0 − 1.2020569031595942·y0⁴`；探针 `x=1e8` 残差 0，`x=1e10` 相对残差约 `6.7e-16`。
- **`_pooled_scale(var, df1)`**：只使用有限正方差与正自由度；优先加权合并，其次均值、中位数，最后 `tiny`。
- **`fit_f_dist`**：`evar <= 0` 或 `d0` 非有限/≤0 返回 `_pooled_scale` 与 `inf`；`s0_sq` 非有限回退 pooled、≤0 回退 `tiny`。
- **`_winsorized_moments`**：F 分位/密度包 `errstate`；`q` 非有限或退化且 `df2` 有限时把 `df2` 钳到 ≥0.01 重算；`dens`/`zdens` 用 `np.where(wdens > 0, ..., 0)` 防 `0·inf`。
- **`_safe_scale_and_fstat`**：`ztrendcorrected` 非有限回退 `log(fallback)`；`|ztrendcorrected| ≥ 700` 用 fallback 尺度；`fstat` 指数裁剪到 `[-700, 700]`。
- **`fit_f_dist_robustly`**：`nr_s0` 非有限/≤0 时用 `_pooled_scale` 且 `nr_d0=inf`；不等 df 变换包 `errstate`，`ff` 非有限保留原 x；`fun(par)` 非有限返回 `-inf`；`new_log` 守卫。
- **`_heterogeneity`**：`v`/`v_hat` 非有限/≤0 钳到 `tiny`；`A` 非有限用零矩阵；`h` 非有限用零；分母非有限/≤0 设 0；`neg_reml` 包 `errstate`、捕获 `(ValueError, LinAlgError, FloatingPointError)`、`slogdet` 守卫、结果非有限返回 `1e12`。
- **`_fit_weights` / `_is_exact_fit`**：`_fit_full`、`_restricted_fit`、`_restricted_fit_weights` 在 `max(w) > 1e3` 或最小正权重 `< 1e-3` 时按 `max(w)` 归一化权重，返回 SSE 乘 `scale²`；`_is_exact_fit(sse, w, y)` 用 `sse ≤ 1e-25·Σ(w·y)²` 替代绝对 `sse ≤ 1e-25`。`weights()` 在方差 `>1e150` 或 `<1e-150` 时用 `v/max(v)` 计算 `adaptive` 的离散度比，避免 `inf/inf` 产生 NaN 权重；`_algebraic_starts` 内部也用归一化权重计算闭式 SSE（仅用于排序）。正常权重/方差（r02/Foerster）不触发归一化，默认输出逐字节不变。
- **`profile.py` 的 `latent_fractions_at`**：`ratio` 非有限时用 `log_fraction = log(fraction0) + exponent` 的饱和极限（`>0` → 1.0，否则 0.0）替代 NaN；`t=1000, psiMax=0.8, N0=8.5, K=9` 由 NaN 变 1.0，`t=0/10` 不变。

---

## 四、测试强度

新增 `validation/tests/test_r10_optimization.py`（29 项，只新增，不改既有测试）：

| 测试 | 覆盖 |
| --- | --- |
| `test_trigamma_inverse_large_x_asymptotic` | 大 x 渐近残差、非有限/非正输入 |
| `test_pooled_scale_and_fit_f_dist_degenerate_fallbacks` | 非有限/退化方差回退、常数方差 `d0=inf` |
| `test_fit_f_dist_robustly_falls_back_when_method_of_moments_fails` | 矩估计 NaN 时 pooled/inf 回退 |
| `test_fit_f_dist_robustly_extreme_variances_stay_finite` | `1e±300` 与混合极端方差有限、无警告 |
| `test_safe_scale_and_fstat_handles_extreme_and_nonfinite_trends` | 极端/非有限趋势回退 |
| `test_winsorized_moments_tiny_df2_is_clamped_and_finite` | `df2=0.001/0.01` 有限正方差 |
| `test_heterogeneity_extreme_weights_stay_finite` | `w=1e±160` 异质性统计有限 |
| `test_latent_fractions_saturates_instead_of_nan` | 饱和极限与 `t=0` 值 |
| `test_fit_success_accepts_converged_or_small_optimality` | `success`/`optimality`/非有限 SSE |
| `test_fit_weights_normalizes_only_extreme_scales` | 极端权重归一化、正常权重不动 |
| `test_is_exact_fit_is_scale_invariant` | 尺度不变精确拟合判定 |
| `test_weight_scale_invariance_of_full_fit` | `w=1e-6` 与 `w=1` 拟合参数一致、SSE 按 `1e-12` 缩放 |
| `test_extreme_uniform_variance_is_not_misclassified_exact_fit` | 均匀方差 `1e12`/`1e300` WLS 为 `GRID_CONSISTENT` 且参数正确 |
| `test_bisect_crossing_finds_root_and_handles_failed_eval` | 二分求根与失败点返回 `None` |
| `test_find_endpoint_failed_fits_return_inside_point_without_infinity` | 失败点返回 inside、`fit_failed=True`、不返回 inf |
| `test_find_endpoint_refines_non_monotone_profile_to_first_crossing` | 非单调 profile 第一交点、`refined=True` |
| `test_find_endpoint_retries_with_smaller_step_across_failed_gap` | 失败间隙缩小步长后继续求根 |
| `test_find_endpoint_keeps_minimal_fake_profile_compatibility` | 仅 `j`/`z_best`/`delta` 的 fake profile 兼容 |
| `test_profile_eval_retries_from_alternate_starts` | 热启动失败后从 `z_best`/中点重试成功 |
| `test_profile_eval_marks_failed_after_all_retries` | 全部重试失败后 `failed=1`、`delta=inf` |
| `test_profile_shape_detects_monotonicity_from_cache` | 缓存单调性检测 |
| `test_grid_shape_and_asymmetry_metrics` | 网格穿越/违背/局部极小/失败点、不对称度 |
| `test_profile_diagnostics_classifies_raue_categories` | identified/practical/structural/boundary_constrained/fit_failed/exact_fit/not_assessed 与汇总 |
| `test_convergence_diagnostics_counts_starts_and_clusters` | 起点计数、聚类、第二极小 gap、profile 失败/重试、not_converged/not_assessed |
| `test_analyze_diagnostics_is_opt_in_and_preserves_existing_keys` | 默认无新键、既有键完全相等、r02 OLS 诊断内容、严格 JSON |
| `test_boundary_constrained_diagnostics_on_foerster_cx` | Foerster CX 的 `zMIC` boundary_constrained、部分可识别 |
| `test_exact_fit_diagnostics_are_marked_exact_fit` | `EXACT_FIT` 诊断标记与严格 JSON |
| `test_not_assessed_early_return_includes_diagnostics` | `best is None` 早退仍写齐 not_assessed 诊断 |
| `test_cli_diagnostics_flag_writes_opt_in_keys` | CLI `--diagnostics` 写新键、默认 CLI 不写 |

---

## 五、验证与验收

- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`，numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）：`pytest validation -q` → **290 passed**（基线 261 + R10 新增 29；rebase 后复跑 201.27 s）；`pytest validation/tests/test_r10_optimization.py -q` → 29 passed。
- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`）：`npm test` → **979 passed + 2 skipped**（981 tests，rebase 后 486.2 s / 8m8.9s，与 R08 基线一致）；`npm run check:version` 通过；`npm run build:core && npm run build:web && npm run audit:release` 通过（Markdown 91 文件；`scientific SHA-256=0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Core 7.32 MiB / Web 7.89 MiB）。
- **论文数值门禁**：`python validation/paper_number_check.py --root <R07 报告证据包 inspection 根>` → 通过（exit 0）。
- **默认输出逐字节不变**：CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与改动前 `cmp` 全部 IDENTICAL；`r10_bench.py --compare` 对 r02 五方法与 Foerster `19_3_2015_WT_CX.txt` 五方法的指纹（status、SSE、参数、边界、区间端点、异质性、诊断、推断）全部 `exact=True`（JSON 值相等）。
- **红线核对**：`git diff --name-only` 无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/foerster-2016-timekill-v1/` 改动；既有测试文件零改动；应用版本 6.2.1 不变；`validation/__init__.py` `1.6.0 → 1.8.0`。

---

## 六、前后基准对比

同一设备、同一 Python 3.12.7；设备为共享 8GB MacBook Air，load≈9–14，耗时仅作参考；**指纹逐字段相等与通过计数是契约**。基线为干净 HEAD `1221907` 副本（`~/.capy/work/r10/B/baseline`），改动后为 `r10-optimization` worktree；`r10_bench.py --runs 3` 先 warm-up 1 次再取 3 次中位。

| 夹具/方法 | 改动前中位（s） | 改动后中位（s） | 指纹 |
| --- | ---: | ---: | --- |
| r02 OLS | 0.4659 | 0.6348 | exact |
| r02 WLS | 0.6520 | 0.4580 | exact |
| r02 fixed | 0.5366 | 0.4149 | exact |
| r02 adaptive | 0.5101 | 0.4911 | exact |
| r02 adaptive-eb | 0.4244 | 0.3670 | exact |
| Foerster CX OLS | 0.4520 | 0.8439 | exact |
| Foerster CX WLS | 0.7877 | 0.7222 | exact |
| Foerster CX fixed | 0.6935 | 0.5405 | exact |
| Foerster CX adaptive | 0.6243 | 0.4244 | exact |
| Foerster CX adaptive-eb | 0.5151 | 0.4369 | exact |

> 耗时在共享设备上可漂移约 3 倍（B 调研记录 load≈6.5 时 0.27–0.36 s、load≈7.8–8.2 时 0.61–0.73 s、load≈12–16 时 0.73–1.09 s）；本表前后中位互有高低，不能据此声称加速或回归。可确认的是 10 个夹具/方法指纹全部 `exact=True`，默认路径数值未变。R10 未做性能优化（C1/C3 未落地），新增的失败重试/诊断仅在极端输入或 `diagnostics=True` 时触发。

| 指标 | 改动前（main @ 1221907） | 改动后（r10-optimization） | 说明 |
| --- | --- | --- | --- |
| `pytest validation -q` | 261 passed（R09 基线） | **290 passed**，201.27 s（rebase 后） | 新增 29 项；耗时受设备负载影响 |
| `pytest validation/tests/test_r10_optimization.py -q` | — | 29 passed | 新增测试文件 |
| `npm test`（Node 20.19.0） | 979 passed + 2 skipped | **979 passed + 2 skipped**，486.2 s（rebase 后） | 测试计数契约不变 |
| `paper_number_check.py` | 通过 | 通过 | 论文数值门禁 |
| CLI 五方法 JSON | 基线文件 | 全部 IDENTICAL | `cmp` 逐字节 |
| 引擎指纹（r02 + Foerster 各五方法） | 基线 | 全部 exact | `r10_bench.py --compare` |
| 新增测试数 | 0 | 29 | `validation/tests/test_r10_optimization.py` |

---

## 七、边界、与文献的对照及未落地项

### 7.1 诊断的统计边界

- **有限盒**：`structural_non_identifiable` 只表示在默认参数盒内两侧 profile 都未穿越阈值，是盒内结构候选，不是全局结构不可识别证明；放宽参数盒可能改变分类（R07 的 `r07_box_relaxation.py` 已记录盒放宽实验）。
- **F 阈值不是 χ²**：两阶段 profile 用有限样本 `F(1, n−4)` 阈值映射到 delta-NLL；Raue (2009) 常用渐近 `χ²₁` 阈值。两者在 n 较小时不同，本诊断的 `criterion` 与 `note` 明确标注。文献中的 LR 换算 `LR ≤ n log(1 + F/(n−p))` 与边界参数混合阈值 `0.5χ²_0 + 0.5χ²_1`（95% 单侧 2.706）或 Feldman–Cousins 本轮未实现；对 ψmin≈0、κ 大等边界参数，现有区间可能偏保守/偏窄，需按 R07 的 `box_constrained` 与本文 `boundary_constrained` 解读。
- **条件性**：诊断条件于模型、参数盒与权重（`adaptive-eb` 的权重由数据估计）；不包含选模不确定性，也不替代外部验证。
- **两阶段 vs OD 路径**：OD 路径 `validation/models/profile.py` 把开放侧表示为 `lower`/`upper = None` 并带 `openLower`/`openUpper`；两阶段 `profile_intervals` 保留边界值并用 `low_at_bound`/`high_at_bound`，`identifiability.open_sides` 报告开侧。两者命名不同，不能直接混用字段。
- **`not_identified` 汇总**：表示四参数中没有任何一个 classified `identified`，可能由 `boundary_constrained`、`practical_non_identifiable`、`structural_non_identifiable` 或 `fit_failed` 组成；必须看 `parameters` 与 `profile_diagnostics`，不能把 `not_identified` 直接读作“结构不可识别”。
- **`EXACT_FIT`**：`profile_diagnostics.status='exact_fit'`、`identifiability.status='exact_fit'`；`convergence_diagnostics` 仍报告全拟合收敛状态（`full_fit_success` 等），但 profile 分类不评估。

### 7.2 数值守卫的边界

- 极端混合方差（如 11 组 `1e-300` + 10 组 `1e300`）在权重归一化与 `_heterogeneity` 守卫后不再抛异常，但权重动态范围仍达 600 个数量级，结果可能贴边界并伴随少量 RuntimeWarning；这类输入属于数值病态，不能当作正常精度声明。
- 均匀方差 `1e12`/`1e300` 的 WLS/adaptive/adaptive-eb 已恢复正确参数与 `GRID_CONSISTENT`；均匀 `1e-300` 仍有少量 RuntimeWarning（结果有限且与 OLS 参数一致）。
- `fit_f_dist_robustly` 对 `var=geomspace(1e-300,1e300,10)` 的等/不等 df 均返回有限结果、0 警告；`_winsorized_moments` 在 `df2 ≤ 0.0061` 的钳制值为 0.01，正常范围（`df2 ≥ 0.0084`）行为不变。
- `_algebraic_starts` 的 `g=(1-q)+rho*q` 与 `predict` 的 `(1-q)-rho*q` 符号不一致是真实起点启发式缺陷（B 调研 #8：r02 上最大差约 0.074）；因修复会改变起点与默认浮点路径，本轮为“默认输出逐字节不变”不落地，记录为后续版本候选。最终拟合用 `predict` 评估 SSE，故现有结果仍正确。
- 性能候选 C1（共享 `predict`/`model_jac` 中间量）、C3（`predict`/`model_jac` 微优化）、C10（减少起点/REML/LOO）未落地；C2（`_algebraic_starts` 提升不变量）已落地且逐字节不变。C9（符号修正）与 C11（`profile.py` 解析梯度）需单独评估默认输出变化。
- A 调研记录的 `_fit_full` 仍按最低有限 SSE 选最优（不优先 `success`）、`profile.py` 忽略 `minimize.success`、Tobit 极端负 `zc` 的 `lam_p` 抵消、Foerster 19_3 CIP 两组 σ 顶下界（R 返回 NA）等属于既有行为/其他模块；本轮为默认输出逐字节不变与避免与 R09 Tobit 工作重叠未改，记录为后续候选。
- PDfunction 复现包中的 CX2（`22_3_2015_WT_CX2.txt`，不在 Foerster v1）是弱识别/多局部极小真实案例（κ≈0.17–0.30、ψmin 触盒、多起点 LL.4 与引擎差异）；本轮未并入 v1，也未新增该案例测试，可作为后续诊断案例（见 `00-账本/PDfunction-Reproduce-分析-2026-12-25.md`）。

---

## 八、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 测试
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r10_optimization.py -q
npm test

# 论文数值门禁（需要 R07 报告证据包；本机从 other-artifacts zip 的 inspection/ 解出）
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 报告证据包 inspection 根>

# 版本与发布检查
npm run check:version
npm run audit:release

# 默认 CLI 五方法（与改动前逐字节比较）
for m in OLS WLS fixed adaptive adaptive-eb; do
  /opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
    validation/datasets/r02_synthetic.csv --method "$m" --out "/tmp/r10-$m.json"
done

# 诊断（opt-in）
/opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
  validation/datasets/r02_synthetic.csv --method OLS --out /tmp/r10-diag.json --diagnostics

# 前后基准（B 提供脚本）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r10/B/r10_bench.py \
  --root "/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r10" \
  --out ~/.capy/work/r10/B/after.json --runs 3
/opt/anaconda3/bin/python3.12 ~/.capy/work/r10/B/r10_bench.py \
  --compare ~/.capy/work/r10/B/before_r10.json ~/.capy/work/r10/B/after_r10.json
```

---

## 九、交付物

- 源码树（分支 `r10-optimization`，本地提交 `3b66f97`（rebase 到 R09 后），不 push）：`validation/models/two_stage_regoes.py`、`validation/models/profile.py`、`validation/tests/test_r10_optimization.py`、`validation/__init__.py`、`docs/archive/rounds/R10-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`SOURCE-README.md`、`validation/README.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R10-立项.md`、`R10-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAMNYNWXVE5DSRNFWZRT907V.md`。
- 基准与探针产物：`~/.capy/work/r10/B/`（`before_r10.json`、`after_r10.json`、`B.md`）、`~/.capy/work/r10/C.md`、`~/.capy/work/r10/A/`。
