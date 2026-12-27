# R19：Python 引擎属性与模糊测试（只新增测试）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.7.0`（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r19`（分支 `r19-fuzz`，基于 `main @ cbd94d2fa6e79ee390355b51a6a2bb98f2428102`；已用 `git fetch origin` 复验 `origin/main = cbd94d2`，工作树干净）
范围：只新增测试文件（`validation/tests/test_r19_engine_fuzz.py`、`validation/tests/test_r19_models_fuzz.py`，共 **52 项**），为 Python 验证引擎写带固定种子的属性/模糊测试；不改实现、不改既有测试阈值/断言、不引入新依赖、不改版本号与论文数值。
约束：`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试文件零改动；应用版本 `6.2.1`、验证程序 `1.7.0` 不变；不 push。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 新增测试 | 新增 2 个文件 **52 项**：`test_r19_engine_fuzz.py`（29 项，`two_stage_regoes.py`）、`test_r19_models_fuzz.py`（23 项，`profile.py`/`observation.py`/`regoes_logistic.py`/`growth_curves.py`/`curve_meta.py`/`registry.py`）。随机循环使用固定种子（`np.random.default_rng(seed)`），确定性断言不依赖随机；无新依赖。 |
| 覆盖的不变量 | 无 NaN/inf 泄漏（通过域内）、合法输入不抛未捕获异常、单调性/上下界/尺度不变性/对称性、Jacobian 与有限差分一致、Tobit 无删失=OLS 闭式、权重尺度性质、SSE ≤ 真值 SSE、区间包含关系（robust/familywise 不窄于 marginal）、JSON 严格可序列化（`allow_nan=False`）、默认路径确定性（同输入同种子同输出）。 |
| 测试结果 | 新文件单跑 **52 passed**（约 32.7 s，共享设备负载波动；C 单跑 29 项 4.3–6.5 s、D 单跑 23 项 6.9 s）；全量 `pytest validation -q` **313 passed**（94.93 s）；Node 20.19.0 `npm test` **979 passed + 2 skipped**（981 tests，579.1 s）。 |
| 发现的真实缺陷 | 探针与测试在 main 上确认 **75 项**缺陷/输入校验缺口：**A 组 12 项**已被待合并的 R10 数值守卫修复（`latent_fractions_at` 大 t NaN、`fit_f_dist_robustly` 极端方差 `ValueError`、`weights(adaptive)` 极端方差 NaN、`fit_two_stage` 权重尺度 `w=1e-6` 误停、`_winsorized_moments` 小 `df2` NaN、`fit_f_dist` NaN/零/`1e308`、`_heterogeneity` 极端权重异常、`_algebraic_starts` 极端权重空/NaN、`_analyze_groups` 均匀方差错参数/`EXACT_FIT`、`_find_endpoint` 失败点当穿越、`_trigamma_inverse` 大 x 精度、`_fit_success` 收敛判定）；**B 组 63 项**（B1–B37 主项 + B38–B63 补充分组）在 main 上均复现（其中 B24/B28/B36 的 3 行共 4 个子用例在 R10 上现象不同，见各行备注）（含高危 `simulate_piecewise` 采样时间超过末段 end 死循环、`fit_direct_od(max_evaluations=nan)` 挂起、`_analyze_groups` 4 组 `TypeError`、`analyze(max_restart=-1)` `UnboundLocalError`、`fit_f_dist_robustly(df1=0)` 全 NaN、`_algebraic_starts` NaN 起点、`tobit_slope` 极端 lod 448 条 RuntimeWarning、`profile_grid` 等界/NaN 估计/界反转、`profile_parameter` threshold=NaN 静默空区间、`fit_latent_growth` 空/负 OD/长度不匹配 `TypeError`/`IndexError`、`latent_fractions_at` initial>K 负时间负分数、`profile_od_layer` `minimum_scale_od<=0` 违反 scaleOd>0、`advance_population` 与 log-odds 路径在 x=-315 不一致、`no_drug_growth_curve` 大 t `OverflowError`、`fit_direct_od` 空轨迹 `ZeroDivisionError`、`random_effects` 1e-320 NaN、`registry` 负倍增时间等）。**只记录不修**，详见 §四。 |
| 契约 | `paper_number_check.py --root <R07 证据包 inspection>` 通过；`check:version` 通过；`build:core && build:web && audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变）；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试零改动。 |
| 未落地（记录） | 缺陷修复全部留给后续轮次；R10/R11 待合并（R19 基于 main，不含 R10 守卫与 R11 测试）；`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 未改（由 R11/R12 统一同步，避免并行冲突）。 |

---

## 二、背景与证据

### 2.1 调研输入

- **A 只读调研**（`~/.capy/work/r19/A/A-inventory.md`）：盘点 main 26 个测试模块 **261 collected**（修正基线：253 是 R09 合并前口径）、R11 待合并 4 个 Python 文件 69 项（rebase 后 330）、R10 待合并 29 项（290）；列出 R19 缺口与 main/R10 双跑缺陷（A 组 12 项、B 组 22 项）。
- **R10（待合并）**：`worktrees/r10/docs/archive/rounds/R10-optimization.md` 记录 profile 端点稳健性、Raue 诊断（opt-in）与数值守卫；R10 分支 `r10-optimization` 不在 main。R19 在 main 与 R10 分支上双跑复验 A 组 12 项（R10 已修）与 B 组 37 项（main 均复现；B24/B28/B36 的 3 行共 4 个子用例在 R10 上现象不同）。
- **R11（待合并）**：`worktrees/r11/validation/tests/test_r11_engine_properties.py`（23 项）、`test_r11_accuracy_properties.py`（21 项）等是确定性边界/属性测试；R19 避免重复，改用带种子的随机循环与不同断言角度（尺度不变性、区间包含、JSON 严格序列化、确定性、随机删失/随机轨迹/随机参数组合）。
- **D 编写子代理**：在 `test_r19_models_fuzz.py` 原 12 项基础上新增 11 项带种子模糊测试（共 23 项），并发现 `simulate_piecewise` 死循环等新缺陷（B23–B37）。
- **探针脚本**：`~/.capy/work/r19/lead_probe*.py`、`r10_check*.py`、`A/inventory_probe*.py`（只读复现，不入库）。

### 2.2 既有行为与缺口

- main 上 `validation/models/` 的公开/半公开函数已有 261 项测试（R09 后基线），但缺少：
  - 带种子的随机极端输入循环（极小/极大参数、极端权重、退化删失、边界参数、n 很小/很大、m 很小/很大）；
  - 系统性的不变量断言：`predict` 单调/有界/尺度不变、`model_jac` 有限差分、Tobit 随机删失、权重尺度性质、`fit_two_stage` SSE 上界与确定性、`analyze` 五方法 JSON/区间包含/确定性、`profile_parameter` 阈值单调、`observation` 两求解器一致、`regoes_logistic` 两路径一致、`growth_curves` Jacobian 有限差分、`curve_meta` 仿射/置换不变性、`registry` 确定性。
- main 上缺少 R10 数值守卫，极端输入会触发 NaN/inf、异常或误停；R19 把这些作为缺陷记录，而不是写成应然断言。

---

## 三、新增测试

### 3.1 `validation/tests/test_r19_engine_fuzz.py`（29 项）

| 测试 | 覆盖 |
| --- | --- |
| `test_r19_predict_monotone_bounded_and_scale_invariant` | 随机 `z∈[L,H]`：`predict` 有限、上下界 `[b,a]`、随浓度非增、`c=0` 等于 `a`、`c=1e100` 饱和到 `b`、浓度单位缩放不变性、`predict_params` 一致 |
| `test_r19_model_jacobian_matches_finite_differences` | 随机 `z`/`c`（含 `c=0`）：`model_jac` 与中心差分一致（<1e-5） |
| `test_r19_tobit_uncensored_matches_ols_and_all_censored_unbounded` | 随机 `t/y`：无删失 `tobit_slope` 等于 OLS 闭式（slope/se/residual_variance/df/n/log_sigma）；全删失 `unbounded`、`slope/se=None` |
| `test_r19_tobit_random_censoring_invariants_and_invalid_inputs` | 随机删失子集：状态/斜率/方差/`n_censored` 有限；`y/lod` 平移不变、行置换不变；非法输入 `ValueError` |
| `test_r19_stage_one_ols_random_trajectories` | 随机 n=5–8、m=3–6：`stage_one` 斜率/方差/`sxx`/`df` 与闭式一致；`hc3_variance`/`hc3_ratio`/`repeated_minimum`/`curvature`/`lag1`/`durbin_watson` 边界 |
| `test_r19_stage_one_tobit_and_unbounded_handling` | Tobit 随机删失轨迹；全删失组 `raise`/`drop`；非法 censoring/on_unbounded/负浓度/NaN 时间 `ValueError` |
| `test_r19_trigamma_inverse_and_f_distribution_helpers` | `_trigamma_inverse` 往返（1e-6..1e8）与非正/非有限返回 inf；`_f_ppf`/`_f_cdf` 往返与 `df2=inf` 卡方极限 |
| `test_r19_fit_f_dist_and_robust_properties` | 随机正方差/自由度：`fit_f_dist` 与 `fit_f_dist_robustly` 有限正尺度、`df2`、`df2_shrunk`、`tail_p_value`/`prob_outlier∈[0,1]`；常数方差 `d0=inf`；n<3 回退；`_winsorized_moments` 有限 |
| `test_r19_weights_methods_scale_and_validation` | 五方法权重正有限、`lam∈[0,1]`；方差 ×4 → 加权方法权重 ÷2、`lam` 不变；OLS 恒 1；未知方法/零方差 `ValueError` |
| `test_r19_fit_two_stage_and_starts_properties` | `fit_two_stage` 形状/边界/有限/SSE ≤ 真值 SSE/同种子确定性/JSON；`_algebraic_starts` 与 `_full_starts` 形状、边界、确定性、不同种子差异 |
| `test_r19_analyze_methods_json_intervals_and_determinism` | 五方法 `analyze`（grid=5, max_restart=0）：状态、严格 JSON、参数/权重、marginal/robust/familywise 区间包含关系、inference/diagnostics/heterogeneity/stage_one_diagnostics 字段；OLS 重复运行 JSON 完全一致；默认不写 `hc3_profile_intervals`/`stage_one_censoring` |
| `test_r19_analyze_tobit_and_invalid_inputs` | Tobit `analyze`：`stage_one_censoring='tobit'`、`n_censored` 汇总、JSON；全删失组 `ValueError`；非法 method/censoring/空输入 `ValueError` |
| `test_r19_inference_and_diagnostics_helpers` | `profile_f_statistics`（真值 F≈0、扰动 F≥0）、`_covariance`（形状/有限/相关对角/秩/条件数/杠杆/学生化残差）、`_heterogeneity`（Q=sse、I²∈[0,1]、τ²≥0、p∈[0,1]）、`_diagnostics`、`_variance_trend`、`_stage_one_summary` 与 JSON |
| `test_r19_left_censoring_flag_parsing` | `_is_left_censored` 合法/非法 flag 与 `censored` 列优先级 |
| `test_r19_stage_one_and_fit_large_n_m` | n=30、m=60：`stage_one` 30 组、`fit_two_stage` 成功且 SSE ≤ 真值、五方法权重有限 |
| `test_r19_analyze_extreme_concentrations_and_exact_fit` | 极端浓度 `[0,1e-12,1e-6,1e6,1e12]` 的 `analyze` 有限/JSON/区间；无噪声精确数据 `EXACT_FIT`、SSE ≤ 1e-20、JSON |

| `test_r19_trigamma_and_f_distribution_random_roundtrip` | `_trigamma_inverse` 1e-12..1e12 单调/往返；`_f_ppf`/`_f_cdf` 随机 p/d1/d2 往返、单调、`d2=1e13≈inf` |
| `test_r19_winsorized_moments_random_analytic_oracle` | 随机 df1/df2 解析 log-F 矩 oracle（有限与 inf）、winsor 方差 ≤ 全方差、`df2=1e13≈inf` |
| `test_r19_fit_f_dist_scale_permutation_and_masks` | `fit_f_dist`/`fit_f_dist_robustly` 置换等变、n=1/2 回退、小 winsor tail 退化、标量/长度 1 df1、无效条目掩码 |
| `test_r19_weights_permutation_closed_forms_and_invalid` | 五方法置换/尺度、WLS/fixed/adaptive 闭式、负/NaN/inf 方差 `ValueError`、缺键 `KeyError` |
| `test_r19_algebraic_starts_and_full_starts_invariances` | `_algebraic_starts` 权重/置换/浓度尺度/y 尺度不变性（含 c=0）；`_full_starts` 长度契约、seed mod 2^32 |
| `test_r19_tobit_scalar_lod_scaling_and_shape_contracts` | 标量 lod/默认 lod/0-1 float censored、t/y/lod 缩放、unbounded、2D/长度/非数值/NaN lod 契约 |
| `test_r19_stage_one_scale_permutation_and_contracts` | OLS 行置换（顺序无关字段）、t/y 缩放、重复时间/m=2/负时间/4 组/5 组 4 浓度/缺键/非数值/None/LEFT/c=0 |
| `test_r19_covariance_and_robust_factors_scale_invariance` | `_covariance`/`_robust_factors` 权重尺度不变性、sse=0；缩窄到良态设计（rank=4 且 condition≤1e4） |
| `test_r19_diagnostics_replicated_and_influence` | 重复浓度 lack-of-fit assessed、离群点 flagged、n=7 AICc 有限 |
| `test_r19_variance_trend_oracle_and_masks` | 单调 ±1、零/负/NaN 掩码、c=0、常数方差/拟合、缺 sxx、空输入 |
| `test_r19_stage_one_summary_oracle` | 精确中位数/最大值/flag、p=0.05 边界、全 None |
| `test_r19_left_censoring_flag_edge_cases` | 缺键/None/空串/bool/int/空白/非法值 |
| `test_r19_fit_two_stage_scale_and_invalid_contracts` | 自然真值 SSE≤真值 SSE、浓度尺度（zMIC 平移）、权重尺度（SSE×k²）、有限越界起点裁剪、长度不匹配/NaN y/NaN w `ValueError` |

### 3.2 `validation/tests/test_r19_models_fuzz.py`（23 项）

| 测试 | 覆盖 |
| --- | --- |
| `test_r19_profile_thresholds_and_nll_properties` | `finite_sample_threshold` 随 n 单调降、n≤p 为 None、置信度单调；`calibrated_threshold`/`bartlett_threshold` 样本数/非有限/零值边界；`gaussian_profile_nll` 公式与非法输入 |
| `test_r19_latent_fractions_monotone_and_bounded` | 随机 `psi/initial`：`latent_fractions_at` 有限、`[0,1]`、随 t 非减、`t=0` 精确、负 t ≤ t=0、`initial>K` 饱和 1、JSON |
| `test_r19_profile_grid_and_parameter_properties` | `profile_grid` 端点/严格递增/包含估计/越界夹取/`point_count<3`；`profile_parameter` 合成二次目标：`ASSESSED`/`identified`、区间包含 MLE、点列、JSON、确定性、`refine=False`、阈值单调（0.5 < 1.92 < 5 区间变宽）、非法 target/点数 |
| `test_r19_fit_latent_growth_and_profile_latent_model` | 合成 OD 数据：`fit_latent_growth` `FIT_COMPLETED`、参数在界内、SSE/指标/JSON/确定性；常数 OD；`profile_latent_model` 状态/参数键/JSON |
| `test_r19_observation_layer_properties` | `latent_fraction` 边界/单调/越界 `ValueError`；`apply_od_layer` 线性/单调/非法参数；`profile_od_layer` 与 `profile_od_layer_scipy` 一致（随机与全 0/全 1/全 0 OD 边界）、`as_dict` JSON、确定性、非法输入 |
| `test_r19_regoes_logistic_rate_and_population_properties` | 随机药物参数：`net_growth_rate` 与 `net_growth_rate_log_space` 一致、`c=0`/`c=zMIC`、单调/上下界；`advance_population` 与 `advance_population_log_odds` 一致、负速率线性、ODE 导数与有限差分一致、非法时长/起点 |
| `test_r19_regoes_logistic_piecewise_and_no_drug` | `simulate_piecewise` 分段右连续/状态连续/JSON/确定性/非法段；`no_drug_growth_curve` 单调有界、与 `advance_population` 一致、JSON |
| `test_r19_growth_curves_and_jacobian_properties` | 两模型随机参数：`curve` 有界/单调/拐点值；`jacobian` 与有限差分一致；`maximum_od_slope` 公式；`mean_trajectory_mse` 定义/空输入；非法模型/参数 |
| `test_r19_fit_direct_od_properties` | 两模型合成曲线：`fit_direct_od` 收敛、目标 ≤ 真值、参数在界内、JSON、确定性；含噪拟合；多轨迹拟合 |
| `test_r19_curve_meta_random_effects_properties` | 随机 k=2–8：`random_effects` 计数/固定效应/τ²≥0/I²∈[0,1]/估计在 min–max、DL/REML-HKSJ 字段、JSON、确定性、仿射等变、置换不变；单曲线/空/非有限/负方差过滤；`_dl_tau_squared` 闭式与 `_reml_tau_squared` 上限 |
| `test_r19_curve_meta_pool_curves_properties` | 2 条合成曲线：`pool_curves` 计数/参数汇总/JSON/确定性；空输入；`per_curve_estimates({})` |
| `test_r19_registry_properties` | `load_growth_model_parameters` 确定性、`psiMax` 由倍增时间重算、`carrying_capacity_log10`、药物字段/`as_dict` JSON、未知药物/参数集/模型 `KeyError`、缺失目录 `FileNotFoundError` |
| `test_r19_profile_thresholds_seeded_fuzz` | 随机 n/p/置信度：`finite_sample_threshold` 公式与单调性；`calibrated_threshold`/`bartlett_threshold` 与 scipy 公式一致；`gaussian_profile_nll` 公式/单调/非法输入 None |
| `test_r19_latent_fractions_seeded_fuzz` | 随机 psi/initial/K/t（t≤150）：`[0,1]`、单调、t=0 精确、负 t（initial≤K 域）≤t=0、与 `advance_population` 交叉一致、psi=0 常数、饱和 1、JSON |
| `test_r19_profile_grid_seeded_fuzz` | 随机界/估计/点数：端点、严格递增、包含夹取后估计、越界夹取、JSON；`point_count=0/2` `ValueError` |
| `test_r19_profile_parameter_seeded_fuzz` | 两个 target 随机二次目标：`ASSESSED`/`identified`、区间含 MLE 且在界内、阈值减半/加倍区间包含关系、`refine=False` 与 `gridOnlyRange95` 一致、`mle_objective` 显式传入一致、确定性、JSON；截断/零目标 `NOT_ASSESSED`；缺键 `KeyError`、非法 target/点数 `ValueError` |
| `test_r19_fit_latent_growth_seeded_fuzz` | 随机合成双 unit 数据：`FIT_COMPLETED`、参数在界内、SSE ≤ 真值 SSE、nll 与 SSE 一致、`pooledRmse`/`macroRmse` 手算一致、runs 字段、JSON；自定义 bounds/starts；单点拟合；非法 bounds `ValueError`、缺 start 键 `KeyError` |
| `test_r19_profile_latent_model_seeded_fuzz` | 随机合成数据 `refine=False`：状态/参数键/点数/`profileCompatibleRange95==gridOnlyRange95`/delta≥0/JSON；自定义 bounds 点值在界内；`point_count=2` `ValueError`、缺 fit 键/部分 bounds `KeyError` |
| `test_r19_observation_layer_seeded_fuzz` | 精确线性数据 `profile_od_layer` 恢复 baseline/scale 且 SSE≤1e-24；随机可行候选 SSE≥最优；active_constraint 一致性；自定义 `minimum_scale_od` 约束 SSE≥默认且 scale≥下限；`profile_od_layer_scipy` 在 n=1/2/全等 x/全等 y/y=0 上与主求解器 SSE 一致；`latent_fraction` 往返；非法 baseline/scale `ValueError` |
| `test_r19_regoes_logistic_seeded_fuzz` | 极端浓度 `[0,1e-300,...,1e300]` 下 `net_growth_rate_log_space` 有限/单调/上下界/c=zMIC=0；与 textbook 在 c≤1e6 一致；`advance_population` 与 log-odds 一致、半群性、时长单调、ODE 导数有限差分；随机分段 `simulate_piecewise` 与逐段 `advance_population` 状态一致、边界右连续、JSON/确定性、drug=None 与零浓度一致；`no_drug_growth_curve` 与 `advance_population` 一致、单调有界；非法 Segment/越界采样时间/非连续段 `ValueError` |
| `test_r19_growth_curves_seeded_fuzz` | 两模型随机参数：curve 有界/单调/拐点值、jacobian 与有限差分 <1e-4、`maximum_od_slope` 公式；`mean_trajectory_mse` 手算一致；随机真值 `fit_direct_od` 收敛、objective≤1e-6、objective==sumSquaredError==mean_trajectory_mse、含噪 objective≤真值 MSE；非法模型/参数/倒置 bounds/缺 bounds/NaN 残差/`max_evaluations=0`/NaN starts 的 `ValueError`/`KeyError` |
| `test_r19_curve_meta_seeded_fuzz` | 随机 y/v 下 `_dl_tau_squared`/`_reml_tau_squared` 非负、确定性、`max_iterations=0` 等于 DL、REML≤ceiling；k=2 等值/大跨度/混合 None/负方差过滤；`per_curve_estimates` 按 unit 排序与字段/JSON；单曲线 `pool_curves` 的 `insufficient_curves`/`heterogeneous=False`；`_curve_information` 协方差对称与标准误有限 |
| `test_r19_registry_seeded_fuzz(tmp_path)` | 随机 doubling/carrying/drug 写临时 registry，验证 psiMax 重算、carrying log10、drug 字段/JSON/确定性；错误单位 `ValueError`、未知 id/version `KeyError`、坏 JSON `ValueError`；复制真实 registry 加载结果等于默认；直接构造 `GrowthModelParameters` 的 `carrying_capacity_log10` 与未知 drug `KeyError` |

---

## 四、发现的真实缺陷（只记录不修）

以下缺陷均在 main @ `cbd94d2` 上复现；A 组在待合并的 R10 分支（`worktrees/r10`）上已修，B 组在 main 上均复现（B24/B28/B36 的 3 行共 4 个子用例在 R10 上现象不同，见各行备注）。精确复现输入可直接粘贴到 `/opt/anaconda3/bin/python3.12`（`PYTHONPATH=worktrees/r19` 或 `worktrees/r10`）。A 组 12 项与 B 组 B1–B22 来自 A 只读调研的双跑复验（`~/.capy/work/r19/A/A-inventory.md` §3.2/§3.3）；B23–B37 来自 D 编写子代理与主线程复验。

### A. R10 待合并已修（main 上仍存在，12 项）

| ID | 位置 | 复现输入 | main 现象 | R10 分支 |
| --- | --- | --- | --- | --- |
| A1 | `profile.latent_fractions_at` | `latent_fractions_at([0, 10, 1000], 0.8, 8.5, 9.0)` | `[0.31622777, 0.99999998, nan]` + 3 条 RuntimeWarning | `[0.31622777, 0.99999998, 1.0]`，0 警告 |
| A2 | `two_stage_regoes.fit_f_dist_robustly` | `fit_f_dist_robustly(np.geomspace(1e-300, 1e300, 10), np.full(10, 5.0))` | `ValueError: The function value at x=0.004284864537438661 is NaN; solver cannot continue.` | 有限 `scale≈5.1987e67`，0 警告 |
| A3 | `two_stage_regoes.weights`（`adaptive`） | `weights([dict(variance=float(v), df=5, sxx=1.0) for v in np.geomspace(1e-300, 1e300, 6)], "adaptive")` | `w=[nan]*6`、`lam=nan` + 3 条 RuntimeWarning | 有限权重、`lam≈0.285714` |
| A4 | `two_stage_regoes.fit_two_stage` | `fit_two_stage(np.array([0.05,0.2,0.5,1.,2.]), np.array([3.5,2.,0.5,-1.,-2.5]), np.full(5,1e-6), seed=3)` | 权重尺度 `1e-6` 误停：`sse=5.9898e-12`、`z=[0.8591,-0.7504,1.3863,-0.6931]`（与 `w=1` 的 `z=[1.5442,2.1340,-0.3898,-0.4596]` 不同） | 与 `w=1` 同 `z`，`sse=2.3899e-15`（按 `1e-12` 缩放） |
| A5 | `two_stage_regoes._winsorized_moments` | `_winsorized_moments(5.0, 0.001, (0.05, 0.1))` | `(nan, nan)` + 1 条 RuntimeWarning | `(46.3593, 16894.9415)` 有限 |
| A6 | `two_stage_regoes.fit_f_dist` | `fit_f_dist(np.array([1., np.nan, 2.]), np.array([5., 5., 5.]))` | `(nan, inf)` | `(1.5, inf)` |
| A7 | `two_stage_regoes.fit_f_dist` | `fit_f_dist(np.zeros(3), np.full(3, 5.0))` | `(0.0, inf)` + 2 条 RuntimeWarning | `(2.225e-308, inf)` |
| A8 | `two_stage_regoes.fit_f_dist` | `fit_f_dist(np.full(10, 1e308), np.full(10, 5.0))` | `(inf, inf)` + 1 条 RuntimeWarning | `(2.225e-308, inf)`，0 警告 |
| A9 | `two_stage_regoes._heterogeneity` | `_heterogeneity(np.array([0.03,0.1,0.3,1.,3.,10.,30.,100.]), np.array([0.5,0.45,0.4,0.35,0.3,0.25,0.2,0.15]), np.array([1e160,1e-160,1.,2.,1.,1.,1.,1.]), np.zeros(4), 1.0, 4)` | `ValueError: Optimization bounds must be finite scalars.` | 有限 `tau2_dl=0`、`tau2_reml≈1.0002e-6`、`i_squared=0`，0 警告 |
| A10 | `two_stage_regoes._algebraic_starts` | `_algebraic_starts(np.array([0.1,0.2,0.5,1.,2.]), np.array([1.,2.,3.,4.,5.]), np.full(5, 1e-200))`；`w=1e200` | `w=1e-200` 返回 `[]`；`w=1e200` 返回 `[array([nan, nan, -0.6931, -2.9957])]` + 246 条 RuntimeWarning | 两种权重均返回有限起点列表，0 警告 |
| A11 | `two_stage_regoes._analyze_groups`（均匀方差） | `groups = stage_one(r02_synthetic.csv)`；`scaled = [dict(g, variance=1e12) for g in groups]`；`_analyze_groups(scaled, "WLS")` / `"adaptive"`；`variance=1e300` 同 | `1e12`：`GRID_CONSISTENT` 但参数错 `psiMax=0.5161, zMIC=0.1569`（正确 `0.3854, 1.0496`）；`1e300` WLS：`EXACT_FIT` + 同样错参数（另有 2 条 RuntimeWarning）；`1e300` adaptive：`ValueError: Residuals are not finite in the initial point.` | 两方差、两方法均 `GRID_CONSISTENT`，参数正确，0 警告 |
| A12 | `two_stage_regoes._find_endpoint` | `FailProfile`（`eval_ok(q)=q<=0.15`，`delta(q)=10q if q<=0.15 else inf`），`_find_endpoint(profile, 2.0, +1, 0.1)` | 返回 `(0.15000015, False, inf)`：把失败点当作穿越并返回 `delta=inf` | 返回 `(0.10995, False, 1.0995)`，`fit_failed=True` |

> 另：A13 `_trigamma_inverse(1e8)` main 相对误差 1.6e-8、R10 1.0（精度改进，非 NaN/异常）；A14 `_fit_success` 为 R10 新增收敛判定（main 无此函数）。

### B. main 上均复现（37 项，交后续轮次；B24/B28/B36 的 3 行共 4 个子用例在 R10 上现象不同）

| ID | 位置 | 复现输入 | 现象 | 备注 |
| --- | --- | --- | --- | --- |
| B1 | `two_stage_regoes.analyze` | 合法 5 组×3 点 rows + `analyze(rows, method="OLS", grid=5, max_restart=-1)` | `UnboundLocalError: cannot access local variable 'seeds'` | 未校验 `max_restart >= 0` |
| B2 | `two_stage_regoes.fit_f_dist_robustly` | `fit_f_dist_robustly(np.array([1.,2.,3.]), np.array([0.,0.,0.]))` | 全部字段 NaN | `df1=0` 全部被 `ok` 掩码排除后递归空数组 |
| B3 | `two_stage_regoes._algebraic_starts` | `_algebraic_starts(np.array([0.1,0.2,0.5,1.,2.]), np.array([1.,np.nan,2.,3.,4.]), np.ones(5))` | 返回 `[array([nan, nan, -0.693, -2.996])]` | NaN y 未校验 |
| B4 | `two_stage_regoes.tobit_slope` | `tobit_slope([0.,1.,2.,3.], [2.,1.,0.,-1.], [False,False,True,True], lod=[0.,0.,1e300,1e300])` | 返回有限 `slope=-1.0, se=1.41e-4, residual_variance=1e-8, status='tobit'`，但产生 **448 条 RuntimeWarning** | 极端 lod 未做数值稳定/裁剪 |
| B5 | `profile.profile_grid` / `profile_parameter` | `profile_grid(1.0, 1.0, 1.0, 5)`；`profile_parameter(obj, mle, PSI_MAX, {PSI_MAX:(0.4,0.4), ...}, 20)` | `ValueError: max() iterable argument is empty` | 等界报错晦涩；R11 已记录 |
| B6 | `profile.profile_grid` | `profile_grid(0.0, 1.0, float("nan"), 5)` | 静默返回 `[0.0, 0.25, 0.5, 0.75, 1.0]` | NaN 估计被忽略 |
| B7 | `profile.fit_latent_growth` | `fit_latent_growth([], [], [], params)`；`fit_latent_growth(times, -od, units, params)` | `TypeError: 'NoneType' object is not subscriptable`（+ 168 条 RuntimeWarning） | R11 已记录空输入；负 OD 新 |
| B8 | `observation.latent_fraction` / `apply_od_layer` | `latent_fraction(np.nan, 9.0)`；`apply_od_layer([np.nan], 0.1, 1.0)`；`apply_od_layer([0.5], np.nan, 1.0)` | 返回 `nan` | NaN 泄漏 |
| B9 | `regoes_logistic.net_growth_rate_log_space` | `net_growth_rate_log_space(float("nan"), drug, 0.4)`；`(1.0, drug, 0.0)`；`(1.0, drug, -0.4)` | NaN→NaN；`psi_max=0`→`ZeroDivisionError`；`psi_max<0`→`ValueError: math domain error` | 输入校验缺口 |
| B10 | `regoes_logistic.advance_population` / `advance_population_log_odds` | `advance_population(5.0, 0.4, float("nan"), 9.0)`；`advance_population_log_odds(5.0, 0.4, -1.0, 9.0)`；`advance_population_log_odds(10.0, 0.4, 1.0, 9.0)` | NaN 时长返回 `9.0`；负时长返回 `4.6`；起点>K 抛 `ValueError: math domain error` | R11 已记录负时长/超 K；NaN 时长为新发现 |
| B11 | `regoes_logistic.simulate_piecewise` | `simulate_piecewise([Segment(0, 10, 0.0)], [2.0, 1.0], 5.0, params)` | 未排序采样时间不报错，t=1 返回 t=2 的状态 `5.8598` | R11 已记录 |
| B12 | `regoes_logistic.no_drug_growth_curve` | `no_drug_growth_curve([1000.0], 5.0, params)` | `OverflowError: math range error` | R11 已记录 |
| B13 | `growth_curves.maximum_od_slope` | `maximum_od_slope("bogus", dict(amplitudeOd=1.0, ratePerHour=1.0))` | 静默返回 `1/e ≈ 0.3679` | R11 已记录 |
| B14 | `growth_curves.fit_direct_od` | `fit_direct_od("logistic", [], {k:(0.,1.) for k in PARAMETER_NAMES})` | `ZeroDivisionError: float division by zero` | R11 已记录 |
| B15 | `growth_curves.curve` | `curve("logistic", [0.,1.], {..., "amplitudeOd": float("nan")})`；`curve("logistic", [0., float("nan")], p)` | 返回 `[nan, nan]` / `[0.145, nan]` | NaN 泄漏 |
| B16 | `observation.profile_od_layer_scipy` | `profile_od_layer_scipy([0.1,0.5,0.9], [-0.1,0.2,0.3])` | 返回有限结果（`baseline≈1.49e-20, scale≈0.336, sse≈0.0189`），未拒绝负 OD | R11 已记录 |
| B17 | `curve_meta.random_effects` | `random_effects([1.,2.,3.], [1.,2.])` | 静默截断为 2 条（`count=2`） | 长度不匹配不报错 |
| B18 | `two_stage_regoes.fit_f_dist_robustly` | `fit_f_dist_robustly(np.array([1.]), np.array([5.]))`；`fit_f_dist_robustly(np.array([1., np.nan, 2.]), np.array([5.,5.,5.]))` | n=1 全字段 NaN；含 NaN 条目时该条目 `tail_p_value/prob_outlier` 为 NaN | n<2 返回 NaN 未文档化 |
| B19 | `two_stage_regoes.predict` | `predict(np.array([1.0]), np.array([1000.0, 0.0, 0.0, 0.0]))` | 返回 `nan` + 2 条 RuntimeWarning（`exp(1000)` 溢出） | 参数盒外输入；盒内 `[L,H]` 正常 |
| B20 | `two_stage_regoes.fit_two_stage` | `fit_two_stage(c, y, w, starts=[np.full(4, np.nan)])` | `ValueError: \`x0\` is infeasible.`（scipy 内部错误） | 非法起点未校验 |
| B21 | `curve_meta._dl_tau_squared` / `_reml_tau_squared` | `_dl_tau_squared(np.array([1.,2.,3.]), np.array([0.,1.,2.]))`；`_reml_tau_squared(...)` | 返回 `0.0`，但产生 3/5 条 RuntimeWarning | 零方差输入未校验；R11 仅覆盖 k=1/常数方差，未覆盖零方差警告 |
| B22 | `profile.profile_parameter` | `profile_parameter(obj, {PSI_MAX: 2.0, LOG10_N0: 5.0}, PSI_MAX, {PSI_MAX:(0.05,0.8), ...}, 20)` | 返回 `ASSESSED`（MLE 在界外仍按界内网格评估） | 输入校验缺口 |
| B23 | `regoes_logistic.simulate_piecewise` | `simulate_piecewise([Segment(0.0, 2.0, 0.0)], [3.0], 5.0, PARAMETERS, DRUG)`；`[2.0000001]`、`[float("inf")]` 同 | **死循环不返回**（`timeout 3` exit 124）：采样时间超过末段 end 后 `exposure_at` 返回末段，`stop=min(target,end)=end`，`while cursor < target-1e-12` 永不退出 | **高危**；D 新发现；主线程 `signal.alarm(2)` 复验 HANG |
| B24 | `profile.latent_fractions_at` | `latent_fractions_at([-1.0], 0.8, 10.0, 9.0)`；`latent_fractions_at([-5.0], 1.5, 12.0, 5.0)`；`latent_fractions_at([0.0, float("inf")], 0.4, 5.0, 9.0)` | `[-0.2137]`、`[-3.16e-8]`（负分数越出 `[0,1]`）；`[1e-4, nan]` + RuntimeWarning；NaN 输入→NaN；`psi=-0.4` 递减无校验 | D 新发现；主线程复验负分数；R10 上 `inf`→`[1e-4, 1.0]`、NaN→`[1e-4, 0.0]`（0 警告，非有限 ratio 饱和），负时间/`psi=-0.4` 仍存在 |
| B25 | `profile.profile_grid` | `profile_grid(1.0, 0.0, 0.5, 5)`；`profile_grid(float("nan"), 1.0, 0.5, 5)`；`profile_grid(0.0, 1.0, 0.5, 3.5)` | lower>upper 静默交换返回 `[0,0.25,0.5,0.75,1]`；NaN lower→`[1.0, nan, nan, nan, nan]`；非整数点数→`TypeError` | D 新发现；主线程复验交换 |
| B26 | `profile.profile_parameter` | `profile_parameter(obj, mle, PSI_MAX, bounds, 20, point_count=5, threshold=float("nan"))`；`threshold=-1.0`；`threshold=0.0`；`observation_count=0/-5`；`mle_objective=0/-1/nan`；`relative_tolerance=0`/`max_iterations=0` | NaN/-1 阈值→`ASSESSED`/`identified` 且区间 `{lower: None, upper: None}`、`openLower/Upper=False`；0 阈值→`ASSESSED`/`identified` 且 `lower=upper=0.4`；observation_count≤0/mle_objective 非法→`NOT_ASSESSED`；容差/迭代 0→`ASSESSED`（线性插值回退） | D 新发现；主线程复验 NaN 阈值 |
| B27 | `profile.finite_sample_threshold` / `calibrated_threshold` / `bartlett_threshold` | `finite_sample_threshold(10, 4, 0.0)`；`(10,4,1.0)`；`(10,4,float("nan"))`；`(10,4,-1.0)`；`(10,4,2.0)`；`(10,-1)`；`bartlett_threshold([1.0]*20, 1.5)`；`calibrated_threshold([1.0]*20, 1.5)` | 0.0；inf；nan；nan；nan；1.82458（负 parameter_count 被接受）；nan；`ValueError: Quantiles must be in the range [0, 1]` | D 新发现 |
| B28 | `profile.fit_latent_growth` / `profile_latent_model` | `fit_latent_growth([0.0, 1.0], [0.1], ["u"], PARAMETERS)`；`fit_latent_growth([0.0, 1.0], [0.1, 0.2], ["u"], PARAMETERS)`；NaN time/OD；`profile_latent_model(times, -observed, PARAMETERS, fit, point_count=3)` | 长度不匹配→`TypeError: 'NoneType' object is not subscriptable` + 168 warnings；`IndexError: boolean index did not match...`；NaN→TypeError + 168 warnings；负 OD→`NOT_ASSESSED` + 168 warnings | D 新发现；与 B7 同根；R10 上 NaN time→`FIT_COMPLETED`（0 警告），其余子用例仍存在 |
| B29 | `observation.profile_od_layer` | `profile_od_layer([0.0,0.5,1.0], [0.1,0.1,0.1], minimum_scale_od=0.0)`；`minimum_scale_od=-1.0`；`minimum_scale_od=float("nan")`；2D 输入 | `scale=0.0, active='none'`（违反 scaleOd>0 契约）；`scale=0.0`；`scale=nan, sse=nan`；2D→`ValueError: matmul: Input operand 1 has a mismatch...` | D 新发现；主线程复验 scale=0 |
| B30 | `observation.profile_od_layer_scipy` | `profile_od_layer_scipy([], [])`；`([0.1, float("nan")], [0.1, 0.2])`；`([0.1, 2.0], [0.1, 0.2])`；2D 输入 | `ZeroDivisionError`；`LinAlgError: SVD did not converge in Linear Least Squares`；返回有限结果（fraction>1 未拒绝）；2D→`ValueError` | D 新发现 |
| B31 | `observation.apply_od_layer` / `latent_fraction` | `apply_od_layer([2.0], 0.1, 1.0)`；`apply_od_layer([-0.5], 0.1, 1.0)`；`apply_od_layer([float("inf")], 0.1, 1.0)`；`apply_od_layer([0.5], float("inf"), 1.0)`；`latent_fraction(5.0, float("nan"))`；`latent_fraction(float("-inf"), 9.0)` | 2.1；-0.4；inf；inf（fraction/baseline 非有限未校验）；nan；0.0 | D 新发现 |
| B32 | `regoes_logistic.simulate_piecewise` / `advance_population*` / `ode_derivative` | `simulate_piecewise([Segment(0,2,0)], [0.0, float("nan")], 5.0, PARAMETERS, DRUG)`；`simulate_piecewise([Segment(0,2,0)], [0.0], 10.0, PARAMETERS, DRUG)`；`Segment(0,2,float("nan"))`；`advance_population(-315.0, 0.4, 1.0, 9.0)`；`advance_population_log_odds(-315.0, 0.4, 1.0, 9.0)`；`advance_population(5.0, float("nan"), 1.0, 9.0)`；`advance_population(5.0, 0.4, float("inf"), 9.0)`；`advance_population(5.0, float("inf"), 1.0, 9.0)`；`advance_population_log_odds(5.0, float("nan"), 1.0, 9.0)`；`advance_population_log_odds(10.0, -0.4, 1.0, 9.0)`；`ode_derivative(5.0, float("nan"), 9.0)`；`ode_derivative(10.0, 0.4, 9.0)` | NaN 采样时间→第二行 time=nan、state=5.0；采样点=start 且 initial=10>K→state=10.0（未触发 >K 校验）；NaN 浓度→rate=nan、state=9.0；`Segment` 构造接受负/NaN 浓度，`simulate_piecewise` 有 drug 时负浓度抛 `ValueError`、`drug=None` 时接受；`advance_population(-315)`→`ValueError: math domain error` 而 log-odds→`-314.6`（两路径不一致）；NaN 速率/时长→9.0；inf 时长/速率→9.0；log-odds NaN 速率→9.0；log-odds x>K 且 rate≤0→9.6；ODE NaN→nan；x>K→-3.6 | D 新发现；主线程复验 -315 不一致 |
| B33 | `regoes_logistic.no_drug_growth_curve` | `no_drug_growth_curve([0.0, float("nan")], 5.0, PARAMETERS)`；`[0.0, float("inf")]`；`[0.0, float("-inf")]`；`initial=float("nan")`；`initial=-400.0`；`initial=10.0`；`t=716`/`717` | `[5.0, 9.0]`；`[5.0, 9.0]`；`ValueError: math domain error`；`[9.0]`；`ValueError`；`[9.0, 9.0]`（initial>K 静默夹到 K）；716→`[9.0]`、717→`OverflowError` | D 新发现；溢出阈值 t=717 |
| B34 | `regoes_logistic.net_growth_rate` / `net_growth_rate_log_space` | `net_growth_rate(1.0, DRUG, -0.4)`；`net_growth_rate(float("nan"), DRUG, 0.4)`；`net_growth_rate(1.0, DRUG, float("nan"))`；`net_growth_rate(float("inf"), DRUG, 0.4)`；`net_growth_rate_log_space(1.0, DrugParameters("d",1.0,1.0,0.0), 0.4)`；`DrugParameters("d",0.0,1.0,-2.0)`；`DrugParameters("d",-1.0,1.0,-2.0)`；`hill_kappa=float("nan")` | `-7.8737`（不报错；log-space 才抛 math domain）；nan；nan；nan；`ValueError: math domain error`；`ZeroDivisionError`；`ValueError`；nan | D 新发现；更正 B9 备注：`net_growth_rate(1.0, drug, -0.4)` 返回 -7.87 而非抛错 |
| B35 | `growth_curves.curve` / `jacobian` / `maximum_od_slope` / `mean_trajectory_mse` | `curve("gompertz", [-1e6], gp)`；`jacobian("logistic", [0,1], {**gp, "amplitudeOd": 0.0})`；`ratePerHour=0.0`；`amplitudeOd=float("nan")`；`maximum_od_slope("logistic", {**gp, "amplitudeOd": -1.0})`；`mean_trajectory_mse("logistic", [(np.array([]), np.array([]))], gp)`；`mean_trajectory_mse("logistic", [(np.array([0.,1.]), np.array([0.1]))], gp)` | `[0.05]` + RuntimeWarning overflow exp；有限数组（curve 对 amplitude=0 抛 ValueError）；有限数组；NaN 列；`-0.125`；nan + 2 条 RuntimeWarning；`0.005631`（长度 1 的 values 静默广播到长度 2 的 times） | D 新发现 |
| B36 | `curve_meta.random_effects` / `_dl_tau_squared` / `_reml_tau_squared` / `per_curve_estimates` / `pool_curves` / `_curve_information` | `random_effects([0.3,0.5],[1e-320,1e-320])`；`[1e-300,1e-300]`；`random_effects([0.3,0.5],[float("inf"),0.01])`；`_dl_tau_squared(np.array([]), np.array([]))`；`_dl_tau_squared(np.array([1,nan,3]), np.array([1,1,1]))`；`_reml_tau_squared(np.array([]), np.array([]))`；`_reml_tau_squared(np.array([1,nan,3]), np.array([1,1,1]))`；`_reml_tau_squared(np.array([1,2,3]), np.array([-1,1,2]))`；`per_curve_estimates({"u": []}, PARAMETERS)`；`pool_curves({"u": []}, PARAMETERS)`；`per_curve_estimates({"u": [{"timeHours": 0.0}]}, PARAMETERS)`；`_curve_information(times, values, PARAMETERS, np.array([nan,5.0]), 0.1)`；空 values | 1e-320→estimate/fixed/q/dispersion=nan、se=0.0 + 14 条 RuntimeWarning；1e-300→有限 + 4 条警告；inf 方差未过滤→有限结果 + 1 条警告；`_dl` 空→0.0 + 2 条警告；NaN y→0.0；`_reml` 空→`ZeroDivisionError` + 3 条警告；NaN y→0.0；负方差→0.0 + 200 条警告；空曲线→`TypeError: 'NoneType' object is not subscriptable` + 168 条警告；缺 value→`KeyError: 'value'`；NaN theta→`ValueError: fractions and observed_od must be finite.`；空 values→`ValueError: ... non-empty and equal length.` | D 新发现；主线程复验 1e-320 NaN；`_dl`/`_reml` 需 `np.array` 输入（传 list 抛 `TypeError`）；R10 上 NaN theta→`covariance=None`（0 警告），其余子用例仍存在 |
| B37 | `registry.load_growth_model_parameters` | 自定义 registry：`doublingTime.value=0`；`-42`；`carryingCapacity.value=0`；`registry_dir=Path("/etc/hosts")` | `ZeroDivisionError`；`psi_max_log10_per_h=-0.4300`（负生长率被接受）；访问 `carrying_capacity_log10` 抛 `ValueError: math domain error`；`NotADirectoryError` | D 新发现 |

| B38 | `growth_curves.fit_direct_od` | `fit_direct_od("logistic", [(times, values)], bounds, max_evaluations=float("nan"))` | **挂起 >12 s**（`0`/`-1` 抛 `ValueError`，`inf` 正常） | **高危**；B 探针新发现 |
| B39 | `two_stage_regoes._analyze_groups` | 4 组非精确数据；`_analyze_groups([])`；空 adaptive-eb | 4 组→`TypeError: '<=' not supported between instances of 'float' and 'NoneType'`（`threshold=None`，L1603）；空→`ZeroDivisionError`；空 adaptive-eb→`ValueError: zero-size array to reduction operation maximum which has no identity` | **高危**；B 探针新发现 |
| B40 | `curve_meta._reml_tau_squared` / `random_effects` | 空、负方差、`y=±1e300/±1e154` | `ZeroDivisionError` | B36 已含空/负方差；补充 y 极端 |
| B41 | `profile.profile_parameter` | `mle=NaN/inf/界外`、反向 bounds、`reltol=0`、`maxiter=0`、`obs=NaN`、目标抛异常 | 静默 `ASSESSED/identified` + `None` 区间；异常直接泄漏 | B26 补充；B 探针新发现 |
| B42 | `profile.profile_grid` | 反向/NaN bounds、`estimate=inf` | 静默排序/NaN 网格 | B25 补充 |
| B43 | `profile.latent_fractions_at` | `init-K=400/309/308`、`psi=inf`、`K=NaN/-inf`、`t=1e300` | `OverflowError` / NaN | B24 补充 |
| B44 | `profile.fit_latent_growth` | NaN bounds/starts、units 不匹配/空 | `TypeError`/`IndexError`/`macroRmse=nan` | B28 补充 |
| B45 | `profile.profile_latent_model` | `fit.parameters` NaN；空/负/不匹配数据 | `psiMax` 仍 `ASSESSED/identified`；336 条警告 | B28 补充 |
| B46 | `profile` 阈值 helpers | `confidence=1/1.1/-0.1/NaN`、`p=-1/NaN`、负阈值、`n=5.5` | `inf`/`nan`/`ValueError` | B27 补充 |
| B47 | `observation.profile_od_layer` / `_scipy` | `min_scale=NaN/inf`、x 全 0 + `min_scale=0`、`y=1e300`、scipy 空/NaN/inf | NaN/inf/`ZeroDivisionError`/`LinAlgError` | B29/B30 补充 |
| B48 | `regoes_logistic` 速率/推进 | `net_growth` c NaN/inf/1e300、psi_max 0/负；`advance` net NaN/start NaN/-400/K NaN；`log_odds` -inf/NaN；`ode` inf@K | NaN/`OverflowError`/`ZeroDivisionError`/K 或 inf | B32/B34 补充 |
| B49 | `regoes_logistic.simulate_piecewise` | start NaN、drug=None 负浓度、start>K 不推进 | NaN 行 / 状态>K / 接受负浓度 | B32 补充 |
| B50 | `regoes_logistic.no_drug_growth_curve` | `init>K,t=-1`、`psi=NaN`、`K=inf/-inf` | 返回 K / `ValueError` | B33 补充 |
| B51 | `growth_curves.curve` / `jacobian` | amp=inf 远点、rate=inf@ti、jacobian t/timing=inf、jacobian 跳过 amp/rate 校验 | NaN / 接受非法参数 | B35 补充 |
| B52 | `growth_curves.fit_direct_od` | bounds 相等/反向/NaN、starts 空/NaN、values NaN/长度 1 | `ValueError`/`None`/广播 | B35 补充 |
| B53 | `curve_meta` | `_dl` v=1e-300/1e-160、长度不匹配、空；`random_effects` v=inf；`_curve_information` sse=inf；`per_curve_estimates` 空 rows | 静默 0.0 / 接受 inf / -inf 协方差 / `TypeError` | B36 补充 |
| B54 | `two_stage_regoes.weights` / `_adaptive_eb_full` | df=NaN、sxx=0/NaN/inf/-1、空 groups、df=0/-1/NaN；adaptive v=1e200 | NaN / 负方差 / `ValueError`（v=1e200 属 A3 已修；其余 B） | B 探针新发现 |
| B55 | `fit_f_dist*` / `_winsorized_moments` | df1=inf、var inf/neg、空、robust n=2 df1=inf、负 var、tail 非法、winsor df1=0/df2=0/tail(0,0) | NaN/inf/0.667/`IndexError`/`ValueError`（A6–A8 已修部分；其余 B） | B 探针新发现 |
| B56 | `two_stage_regoes._algebraic_starts` | w=NaN/inf、c=NaN/负、y=1e300 | NaN 起点 / 245 条警告 | B3/B24 补充 |
| B57 | `two_stage_regoes.fit_two_stage` | w=0、c 空、w=1e-5/1e-4/1e-300/1e200、y=1e300、n_starts/seed NaN/inf | 静默 `sse=0 success`/误停/12624 条警告/异常（A4 已修权重尺度；其余 B） | B 探针新发现 |
| B58 | `two_stage_regoes` 推断 helpers | `_covariance` w=1e200/NaN、`_robust_factors` w=1e200、`_kkt_violation` w=NaN、`_diagnostics` w=0/w=1e200、`_stage_one_summary` NaN、`_Profile.delta` sse_base=0、`_find_endpoint` delta NaN/inf、`profile_f_statistics` n=3/4、`_profile_intervals`/`_hc3_intervals`/`_familywise_intervals` n=4 | `LinAlgError`/NaN/0.0/inf/`ZeroDivisionError`/`TypeError`（A9/A12 已修部分；其余 B） | B 探针新发现 |
| B59 | `two_stage_regoes.stage_one` / `_stage_one_tobit` | t=1e150/1e200/1e300、缺键、tobit 重复 t、tobit m=3 删失 t0、tobit y=1e300 删失 | 方差 0/NaN、`KeyError`、接受重复 t、`ValueError`、2326 条警告 | B 探针新发现 |
| B60 | `two_stage_regoes.tobit_slope` | lod=1e300 3 unc/1 unc t3/2 unc t0,t3/n=10、lod=1e308、lod=-1e300、y=1e300 删失、t=1e300 | 271–470 条警告；`failed`；448 条警告 | B4 补充 |
| B61 | `two_stage_regoes.analyze` / `_analyze_groups` | max_restart NaN/1.5、grid -1/2.5/NaN、seed NaN/inf、yscale 1e-150 WLS、1e+100/1e+150 adaptive、1e+100/1e+150/1e+300 OLS、单 y=1e300、tobit y=1e300、df NaN/0 adaptive-eb、sxx=0 adaptive-eb | `ValueError`/`TypeError`/`OverflowError`/2263–9556 条警告/静默 sse 2.017（A11 已修部分；其余 B） | B 探针新发现 |
| B62 | `two_stage_regoes.predict` / `model_jac` / `predict_params` | c 负/NaN/inf、z inf、theta 0/inf | NaN/0 + 警告 | B19 补充 |
| B63 | `registry.load_growth_model_parameters` | 缺 drug 键、坏 JSON | `KeyError`/`JSONDecodeError` | B37 补充 |

> 说明：A 组 12 项在 R10 分支已修（R19 不重复修）；B 组 63 项（B1–B37 主项 + B38–B63 补充分组，后者来自 B 探针 `B-design.md` 的 B1–B30 映射）在 main 上均复现；其中 B24/B28/B36 的 3 行共 4 个子用例在 R10 上现象不同（见各行备注）。按「只新增测试、不改实现」约束只记录，测试不把这些缺陷写成应然断言。B5/B7/B10（负时长/超 K）/B11–B14/B16 与 R11 文档已记录项重叠，在此标注以便去重；B21 的零方差 3/5 条警告未被 R11 覆盖（R11 仅测 k=1/常数方差）；B1–B4、B6、B8、B9、B15、B17–B21、B22–B37 为 R19 新发现（其中 B23 死循环、B38 挂起为最高危）；B38–B63 为 B 探针补充分组。D 探针另有若干次要输入校验缺口未逐条列出：`profile_grid(0.0, 1.0, ±inf, 5)` 静默夹取、`advance_population(nan, ...)`→9.0、`advance_population(5.0, 0.4, 1.0, nan)`→nan、`curve` amp=inf→`[inf, inf]`、`maximum_od_slope` amp=NaN→nan、`profile_parameter` objective 返回 nan/0/负→`NOT_ASSESSED`、`fit_latent_growth([0.0],[0.5],["u"],params)`→`FIT_COMPLETED`、`fit_direct_od` NaN values→`ValueError`、`curve` 缺键→`KeyError`、`latent_fraction` 2D 被接受、registry 坏 version→`KeyError`。

---

## 五、验证与验收

- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`，numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）：
  - 新文件单跑：`pytest validation/tests/test_r19_engine_fuzz.py validation/tests/test_r19_models_fuzz.py -q` → **52 passed**（约 32.7 s，共享设备负载波动；C 单跑 29 项 4.3–6.5 s、D 单跑 23 项 6.9 s）。
  - 全量：`pytest validation -q` → **313 passed in 94.93s**（基线 261 passed + 新增 52 = 313；`~/.capy/work/r19/pytest-full.log`）。
- **Node 20.19.0**（`~/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin`，官方 tarball 校验副本；外置盘副本曾出现启动挂起）：
  - `npm test` → **979 pass / 0 fail / 2 skipped**（981 tests，579.1 s / 9m39s；`~/.capy/work/r19/npm-test.log`；本轮不改 JS）。
  - `npm run check:version` → 通过（应用 6.2.1；Analysis 2.2.0；core 2.0.0；model 1.0.0）。
  - `npm run build:core && npm run build:web && npm run audit:release` → 通过（Core 7.32 MiB / Web 7.89 MiB；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 文件（加入本文档后已复跑通过；`~/.capy/work/r19/audit-release-after-doc.log`））。
- **论文数值门禁**：`python validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）。
- **红线核对**：`git status --short` 仅显示 3 个新增文件（`validation/tests/test_r19_engine_fuzz.py`、`validation/tests/test_r19_models_fuzz.py`、`docs/archive/rounds/R19-optimization.md`；`git diff --name-only` 为空，无既有文件改动）；无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/` 改动；既有测试文件零改动；应用版本 6.2.1、验证程序 1.7.0 不变。

---

## 六、前后对比

| 指标 | 改动前（main @ cbd94d2） | 改动后（r19-fuzz） | 说明 |
| --- | --- | --- | --- |
| Python 测试文件数 | 26 个测试模块（+ `__init__.py`） | **28 个测试模块** | 新增 2 个 `test_r19_*.py` |
| Python 测试数 | 261 collected（基线） | **313 passed**（实测） | 新增 52 项 |
| 新增测试行数 | 0 | **3260**（1474 + 1786） | 只新增测试文件 |
| 新文件单跑耗时 | — | **32.7 s**（负载波动；C 29 项 4.3–6.5 s、D 23 项 6.9 s） | 重计算（analyze/fit）用极小输入与少量种子 |
| Node `npm test` | 979 passed + 2 skipped | **979 pass / 0 fail / 2 skipped**（981 tests，579.1 s） | 本轮不改 JS |
| 发现的缺陷 | — | **75 项**（A 组 12 项 R10 待合并已修；B 组 63 项 main 均复现，B24/B28/B36 的 4 个子用例 R10 现象不同） | 只记录不修，见 §四 |
| 版本/哈希 | 应用 6.2.1；scientific SHA-256 `0d246a8d…` | 不变 | `check:version`、`audit:release` 通过 |

---

## 七、复现命令

```bash
cd "/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r19"
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r19_engine_fuzz.py validation/tests/test_r19_models_fuzz.py -q
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
PATH="$HOME/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH" npm test
PATH="$HOME/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH" npm run check:version
PATH="$HOME/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH" npm run build:core && npm run build:web && npm run audit:release
```

探针脚本（只读复现缺陷，位于线程临时目录，不入库）：`~/.capy/work/r19/lead_probe*.py`、`~/.capy/work/r19/r10_check*.py`、`~/.capy/work/r19/A/inventory_probe*.py`。

---

## 八、边界与未落地项

- **基于 main 而非 R10/R11**：R19 分支不含 R10 数值守卫与 R11 测试；A 组缺陷在 main 上仍存在，待 R10 合并后可由后续轮次把对应缺陷用例转为回归测试。
- **测试域**：正式测试只断言 main 通过的域；缺陷用例（A1–A12、B1–B63）未写成通过断言，也未写成「缺陷是应然」；精确复现见 §四。测试域缩窄示例：`latent_fractions_at` t≤150/200、`no_drug_growth_curve` t≤500、`advance_population` x≥-300、`simulate_piecewise` 采样时间≤末段 end。
- **未改文档索引**：`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 未改（由 R11/R12 统一同步，避免并行冲突）。
- **未改实现/版本**：应用 6.2.1、验证程序 1.7.0 不变；无新依赖；不 push。
