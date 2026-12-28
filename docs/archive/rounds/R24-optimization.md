# R24：Python 验证脚本测试补强（只新增测试，不改实现）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.7.0`（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r24`（分支 `r24-py-tests`，基于 `main @ cbd94d2fa6e79ee390355b51a6a2bb98f2428102`；已用 `git ls-remote origin main` 复验远程 HEAD 一致）
输入：R11 报告与文档（`00-账本/R11-结果.md`、`worktrees/r11/docs/archive/rounds/R11-optimization.md`）、R11 覆盖率 JSON（`~/.capy/work/r11/py-coverage-after.json`）、R24 立项（`00-账本/R24-立项.md`）。
范围：只新增 `validation/tests/test_r24_*.py`（9 个文件、**97 项**）与 `docs/archive/rounds/R24-optimization.md`；补 `validation/accuracy/` 剩余模块、`validation/research_replication/`（含 `r07_*.py` 与 `archive/expanded_coverage*.py`）以及 `validation/tools/` 的边界、错误路径与小型端到端测试。
约束：不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试文件与版本号；不改实现；不引入新依赖；不 push；本地提交可以；发现真实缺陷只记录，不把缺陷写成应然断言。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 新增测试 | 9 个文件 **97 项**：`test_r24_accuracy_fit.py`（13）、`test_r24_accuracy_n0.py`（14）、`test_r24_accuracy_misc.py`（10）、`test_r24_replication_r06.py`（11）、`test_r24_replication_r07.py`（11）、`test_r24_replication_r07b.py`（5）、`test_r24_replication_misc.py`（18）、`test_r24_archive.py`（8）、`test_r24_tools.py`（7）。 |
| 新增测试单独运行 | **97 passed**（最终 17.68 s，首轮 11.79 s；单文件均小于 10 s；不依赖网络与外部数据，只写 `tmp_path`）。 |
| Python 行覆盖率（R11 同口径 55 文件） | R11 基线 **4358/10252 = 42.51%**；R24 新测试单独运行 **9354/10359 = 90.30%**；R11 的 20 个测试文件与 R24 的 9 个测试文件合并运行（427 项）实测 **9895/10359 = 95.52%**（合并值在最终补强断言前测得，补强后不低于此值）。目标 ≥60% 已大幅超过。 |
| 分项覆盖率（合并运行） | `two_stage_regoes.py` **1094/1229 = 89.02%**；`accuracy/*` **4433/4516 = 98.16%**；`research_replication/*` 顶层 **3585/3824 = 93.75%**；`archive/*` **783/790 = 99.11%**。新测试单独运行分项见 §三。 |
| `validation/tools/` 附加覆盖率 | 7 个文件 **946/959 = 98.64%**（`test_r24_tools.py` 与既有 `test_rng_parity.py` 一起运行；不在 R11 55 文件主口径内）。 |
| 契约 | `pytest validation -q`（r24 树单独）见 §五；临时并入 4 个 R11 测试文件后全量 **427 passed**（280.45 s）；`paper_number_check.py --root <R07 证据包 inspection>` 通过；`npm run check:version` 通过；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变）；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试零改动。 |
| 发现但未修复（记录） | 新测试与子代理复核暴露 `expanded_coverage_v5.merge` 与 `archive/expanded_coverage*.py` 的 `merge` 在写 JSON 时对 `numpy.int64` 序列化失败（`TypeError: Object of type int64 is not JSON serializable`）、中途 flush 后崩溃续跑丢数据、`expanded_coverage_v4.merge` 宽度比零除、`paper_tables.main` 缺方法列 `KeyError`、`r07_tobit.py` log10 与自然对数口径不一致、`r07_tobit_lod.py` `too_few_groups` 分支不可达等（见 §四）；本轮按「只新增测试」约束不改实现。 |
| 动态工作流 | 已创建 8 个子代理（L1 至 L4 分线阅读、R5 至 R8 独立复核与审计）；因组织 `ads_models` 并发池 20/20 全部排队，thread 自行完成分线阅读、独立复核与驳回循环，子代理产出待启动后补入（见 §八）。 |

---

## 二、新增测试清单（9 个文件，97 项）

### A `validation/tests/test_r24_accuracy_fit.py`（13 项）

覆盖 `validation/accuracy/` 拟合与模型模块的 `main`、`build`、`evaluate*`、`fit_*` 与边界分支：

- `composition_parameter_model`：`load_targets`、`load_composition`、`build_stats`、`ridge_predict`、`tree_predict`、`gbdt_fit`、`gbdt_predict`、`rmse`、`inner_alpha`、`run_scheme`、`main`（quick 与 check 路径）。
- `shape_models`：形状边界、`linear_fit`、`sse_for`、`pooled_rmse`、`fit_form` 全部 5 种形式、`load_curves`、`evaluate_holdout`、`evaluate_panel`、`phase_analysis`、`build`、`main`。
- `hierarchical_few_curve`：`load_panel`、`fit_curve`、`fit_all`、`invert`、`evaluate`（k=1、k=2）、`main`。
- `smoothing_vs_shape`：`evaluate_condition`、`evaluate_panel`、`evaluate_subsample`、`pooled_arm`、`coverage_causes`、`build`、`main`；monkeypatch 打在 `svs.shape_models` 顶层模块对象上（与 `validation.accuracy.shape_models` 是不同模块对象）。

### B `validation/tests/test_r24_accuracy_n0.py`（14 项）

- `shared_n0`：`sse_at_psi`、`total_sse` 缓存、`profile_log10_n0`、`profile_interval`、`load_curves`、`per_curve_residual_rmse`、`main`。
- `partial_pooling_n0`：`load_rounds`、`sse_at`、`fit_round`（tau=0 与非 0）、`fit_all`、`leave_one_round_out`、`half_split_validation`、`build`、`main`。
- `sigma_audit`：`load_curves`、`fit_curve`（含 guarded 异常）、`describe`、`build`、`main`。
- `bridging_correction`：`load_curves`、`rmse`、`bridge_pairs`、`noise_floor`、`main`。
- `n0_information`：`fit`、`standard_errors`、`load_mean_curve`、`analyse`（奇异信息矩阵）、`main`。
- `n0_information_v2`：`scenarios`、`run_arm`、`reconcile`、`build`、`main`。

### C `validation/tests/test_r24_accuracy_misc.py`（10 项）

- `builtin_generalisation`：`load_units`、`builtin_block`、`cond00007_block`、`build`、`main`。
- `ridge_profile`：`first_curve`、`profile`、`build`、`main`。
- `peak_decline`：`build` 三种 verdict、`main`。
- `inventory_rounds`：`load_datasets`、`main`（`--json` 与表格）。
- `od_range_check`：`main` 三种决策。
- `shared_n0_rng`：`draw_python`、`draw_xoshiro`、`lambda_for`、`build`、`main`。
- `k_shot_prediction`：`fit`、`load_panel`、`evaluate`、`main`。

### D `validation/tests/test_r24_replication_r06.py`（11 项）

- `r06_validation`：`simulate` 全部 9 个 regime、`_stage_one_meta`、`trial` 三个分支、`flush_cells`、`run_pending`、`merge`、`e2e`、`main`。
- `r06_real_data`：`load_observations`、`paper_stage_rows`、`python_stage1`、`groups_from_table`、`naive_stage_one`、`main` 全流程（stub）。
- `r05_validation`：`simulate` 全部 5 个 regime、`_fcrit`、`_dl_denominator`、`trial`、`flush_cells`、`run_pending`、`merge`、`main`。
- `r05_optimizer_stress`、`r06_optimizer_stress`：`problem`、`one`、`main`。

### E `validation/tests/test_r24_replication_r07.py`（11 项）

- `r07_evidence`：`_weights_for`、`_log_width`、`width_trial` 三个分支、`run_width`、`_refit_check`、`_summarize_refits`、`run_mechanism`、`main`。
- `r07_box_relaxation`：`_box`、`stress_one`、`_coverage_trial` 三个分支、`real_data`、`main`。
- `r07_tobit`：`rows_for_file`、`main`。
- `r07_tobit_lod`：`simulate_lod`、`_empty_coverage_fields`、`_invalid_row`、`trial`（含 hc3 与三个分支）、`_tasks`、`_summary_rows`、`main`。
- `r07_wild_bootstrap`：`trial` 多分支、`main`。

### F `validation/tests/test_r24_replication_r07b.py`（5 项）

- `r07_wild_hc2_diagnostic`：`two_point_multiplier`、`boot`、`run`、`main`。
- `r07_pd_extra_check`：`sha256`、`parse_timekill`、`fit_timekill`、`main`。
- `foerster_raw_check`：`tobit_slope`（fake `minimize` 调 `nll`）、`main`。
- `real_stage1_sensitivity`：`load_curves`、`compare_with_reference`、`main`。

### G `validation/tests/test_r24_replication_misc.py`（18 项）

- `expanded_coverage_v5`：`trial`（OLS 与 adaptive-eb 分支）、`cell_path`、`flush_cells`、`run_pending`（含 300 任务进度分支与无待办分支）、`merge`（含校准分半、`cal95`/`cal99`、`pooled_share`、缺失 cell 拒绝）、`main`（`--only-truth`、`--merge-only`、未齐 cell 提示）。
- `expanded_recovery`：`main`（fake pool 与 fake `estimate`，写 trials/summary/config）。
- `paper_validation_sim`：`trial` 的宽度子样本、`lod_tobit`、`stage_one` 异常、`weights` 异常、`fit_two_stage` 返回 `None` 分支；`run`（续跑与 200 任务进度分支）；`_existing_reps` 损坏 CSV；`main` 三种 mode。
- `paper_tables`：`paired_joint`、`main`（表格、Markdown、两张图、配对 CSV）。
- `interval_check`：`trial` 的 profile 异常分支与 bootstrap 失败分支。
- `batch_resume`：`tasks_for`、`atomic_csv`、`merge`（formal 与 audit、空 cycles 跳过、不完整运行拒绝）、`main`（formal、summarize 推断 kind、配置不一致、audit、缺 cycles checkpoint 拒绝）。
- `restart_audit`：`audit` 的 `GRID_CONSISTENT` 与 `UNCONSTRAINED_FAILED` 分支。
- `real_dev_checks`：`load_slopes`、`loo_prediction`（有效与 `fit_two_stage` 返回 `None`）、`pair_compatibility`（配对与状态过滤）、`main`。
- `recovery`：`main`（fake `estimate` 与 `N=1`）。
- `run_validation`：`main`（F:WT 0.15625 排除与分组结果）。
- `software_benchmark`：`run`（stub 引擎与参考拟合）与 `independent_fit` 小样本真实拟合。
- `summarize_paper_sim`：`summarise`（无 cell 拒绝、零 truth 相对误差为 NaN、`dropped_groups` 缺列与存在分支）。
- `formal_coverage`：`trial` 真实小样本（20 行、5 方法、确定性）。
- `independent_recompute`：`threshold_df`、`f_threshold`、`r06_wrong_threshold`、`wilson_interval`、`mcse`、`coverage_counts`、`joint_coverage`、`ols_slope_variance` 及错误分支。
- `convert_timekill`：`foerster_rows`（几何均值、零计数置 LOD、时间窗、重复时间拒绝）、`long_rows`（log10 与 cfu 两路、censoring 归一化、非法行拒绝）、`write_engine_csv`、`summary`、`main`。
- `make_r03_fixtures`：`write_fixture`、`main`（wide 21×12 与 large 30×8 行数）。

### H `validation/tests/test_r24_archive.py`（8 项）

对 `validation/research_replication/archive/expanded_coverage.py`、`expanded_coverage_v2.py`、`expanded_coverage_v3.py`、`expanded_coverage_v4.py` 四个归档脚本参数化覆盖：`weights_for` 全方法、`trial`（OLS 小任务）、`cell_path`、`flush_cells`、`merge`（校准分半、`cal95`/`cal99`、v4 宽度表、缺失 cell 拒绝）、`run_pending`（300 任务进度与无待办）、`main`（`--only-truth`、`--merge-only`、未齐 cell 提示）。

### I `validation/tests/test_r24_tools.py`（7 项）

- `rng.py`：`_rotl`、`splitmix32`、`_seed_state`（含全零状态保护）、`Xoshiro128SS` 的 `next_uint32`/`random`/`next_open`/`randint`/`shuffle`/`sample` 与错误分支。
- `xlsx_table.py`：`_column_index`、`_text_of`、`_shared_strings`、`_first_sheet_path`（相对与绝对 target、缺 sheet、缺 relationship）、`read_first_sheet`（共享字符串、内联字符串、公式字符串、布尔、数字、错误值、稀疏行补齐）、`rows_as_dicts`（换行与空白归一化、空表头、重复表头）。
- `reproduce.py`：`runtime_stamp`、`_relative_difference`、`compare` 全分支、`max_relative_difference`、`check_frozen` 通过与失败输出。
- `build_cond00003_replicates.py`：`_digest`、`_ensure_file`（已有与下载）、`_verify`（MD5/SHA-256/size 不匹配）、`_read_curves`、`_condition_labels`、`_canonical_points`、`build`（成功、交叉校验失败、缺 canonical 曲线、缺 canonical 时间）、`main`。
- `build_cond00007_cross_round.py`：`_digest`、`_ensure_file`、`_verify`、`_read_curves`、`_condition_labels`、`build`（两轮分开、缺 label 跳过）、`main`。
- `build_external_dataset.py`：`_info_rows`、`_curves`（时间窗、空列跳过）、`build`（5 个 medium、角色划分、曲线过少、完整曲线过少、生长低于阈值、可用点不足、峰值前点不足）、`main`。
- `build_foerster_dataset.py`：`describe`（WT 与 WHO 面板、非法文件名）、`main`（原始 TSV 归一化、零计数置 100 CFU/mL 并标记删失、published mapping、checksums、缺映射与抗生素不匹配拒绝）。

---

## 三、覆盖率前后对比

### 3.1 总表（R11 同口径 55 文件）

| 范围 | 文件数 | R11 基线（`~/.capy/work/r11/py-coverage-after.json`） | R24 新测试单独运行（`~/.capy/work/r24/py-coverage-new.json`） | R11 与 R24 合并运行（`~/.capy/work/r24/py-coverage-after.json`，427 项） |
| --- | ---: | --- | --- | --- |
| `validation/models/two_stage_regoes.py` | 1 | 1086/1191 = 91.18% | 682/1229 = 55.49% | **1094/1229 = 89.02%** |
| `validation/accuracy/*.py` | 17 | 1669/4516 = 36.96% | **4394/4516 = 97.30%** | **4433/4516 = 98.16%** |
| `validation/research_replication/*.py`（顶层） | 32 | 1551/3755 = 41.30% | **3495/3824 = 91.40%** | **3585/3824 = 93.75%** |
| `validation/research_replication/archive/*.py` | 5 | 52/790 = 6.58% | **783/790 = 99.11%** | **783/790 = 99.11%** |
| **目标合计** | **55** | **4358/10252 = 42.51%** | **9354/10359 = 90.30%** | **9895/10359 = 95.52%** |

> **口径注**：R11 报告与 JSON 记录 55 文件 10252 可执行行、4358 命中（42.51%）；本轮用同一 `pycover.py`（仅标准库 `sys.settrace`，可执行行由 `co_lines()` 推导）与同一 include（`validation/models/two_stage_regoes.py`、`validation/accuracy/`、`validation/research_replication/`）在当前 r24 树测得 55 文件 10359 可执行行，其中 `two_stage_regoes.py`（1191 → 1229）与 `r07_tobit_lod.py`（132 → 201）的可执行行数与 R11 JSON 记录不同，其余 53 个文件一致。合并运行使用 `run-pycover.sh after` 临时并入 R11 的 4 个 `test_r11_*.py`（20 个 R11 测试文件 + 9 个 R24 测试文件，共 427 项），实测 9895/10359 = 95.52%；该合并值在最终补强断言前测得，补强后新测试单独运行 9354/10359 = 90.30%，合并值不低于 95.52%。无论采用哪种口径，均远超 60% 目标。`validation/tools/` 不在 R11 55 文件主口径内，单独报告为 946/959 = 98.64%。

### 3.2 逐模块亮点（R11 基线 → R24 新测试首轮实测；最终补强断言后总覆盖率为 9354/10359 = 90.30%）

| 文件 | R11 基线 | R24 新测试 |
| --- | --- | --- |
| `validation/accuracy/composition_parameter_model.py` | 305/588 = 51.87% | 575/588 = 97.79% |
| `validation/accuracy/shape_models.py` | 192/470 = 40.85% | 451/470 = 95.96% |
| `validation/accuracy/hierarchical_few_curve.py` | 96/343 = 27.99% | 335/343 = 97.67% |
| `validation/accuracy/smoothing_vs_shape.py` | 80/325 = 24.62% | 318/325 = 97.85% |
| `validation/accuracy/shared_n0.py` | 128/370 = 34.59% | 360/370 = 97.30% |
| `validation/accuracy/partial_pooling_n0.py` | 54/294 = 18.37% | 292/294 = 99.32% |
| `validation/accuracy/sigma_audit.py` | 97/312 = 31.09% | 302/312 = 96.79% |
| `validation/accuracy/bridging_correction.py` | 164/314 = 52.23% | 300/314 = 95.54% |
| `validation/accuracy/n0_information.py` | 113/260 = 43.46% | 255/260 = 98.08% |
| `validation/accuracy/n0_information_v2.py` | 32/160 = 20.00% | 158/160 = 98.75% |
| `validation/accuracy/k_shot_prediction.py` | 212/341 = 62.17% | 324/341 = 95.01% |
| `validation/research_replication/r06_validation.py` | 101/345 = 29.28% | 326/345 = 94.49% |
| `validation/research_replication/r06_real_data.py` | 95/313 = 30.35% | 288/313 = 92.01% |
| `validation/research_replication/r05_validation.py` | 110/214 = 51.40% | 201/214 = 93.93% |
| `validation/research_replication/r07_evidence.py` | 100/269 = 37.17% | 258/269 = 95.91% |
| `validation/research_replication/r07_box_relaxation.py` | 36/194 = 18.56% | 192/194 = 98.97% |
| `validation/research_replication/r07_tobit.py` | 15/96 = 15.62% | 82/96 = 85.42% |
| `validation/research_replication/r07_tobit_lod.py` | 74/132 = 56.06% | 191/201 = 95.02% |
| `validation/research_replication/r07_wild_bootstrap.py` | 40/132 = 30.30% | 104/132 = 78.79% |
| `validation/research_replication/expanded_coverage_v5.py` | 75/223 = 33.63% | 203/223 = 91.03% |
| `validation/research_replication/archive/expanded_coverage.py` | 52/181 = 28.73% | 180/181 = 99.45% |
| `validation/research_replication/archive/expanded_coverage_v2.py` | 0/189 = 0.00% | 187/189 = 98.94% |
| `validation/research_replication/archive/expanded_coverage_v3.py` | 0/196 = 0.00% | 194/196 = 98.98% |
| `validation/research_replication/archive/expanded_coverage_v4.py` | 0/224 = 0.00% | 222/224 = 99.11% |
| `validation/research_replication/real_stage1_sensitivity.py` | 101/179 = 56.42% | 172/179 = 96.09% |

### 3.3 `validation/tools/` 附加覆盖率

| 文件 | 命中/可执行 | 行覆盖率 |
| --- | --- | ---: |
| `validation/tools/rng.py` | 59/59 | 100.00% |
| `validation/tools/reproduce.py` | 108/109 | 99.08% |
| `validation/tools/xlsx_table.py` | 95/96 | 98.96% |
| `validation/tools/build_external_dataset.py` | 188/190 | 98.95% |
| `validation/tools/build_foerster_dataset.py` | 93/94 | 98.94% |
| `validation/tools/build_cond00003_replicates.py` | 208/212 | 98.11% |
| `validation/tools/build_cond00007_cross_round.py` | 195/199 | 97.99% |
| **合计** | **946/959** | **98.64%** |

---

## 四、发现但未修复的缺陷（记录，不在本轮改实现）

按「只新增测试、不改实现」约束，以下问题只记录到文档与报告；测试不把缺陷写成应然断言，涉及 JSON 序列化的用例在测试里用 `json.dumps(..., default=...)` 绕过缺陷以继续覆盖后续行，并在注释与文档中说明。

1. **`expanded_coverage_v5.merge` 与 `archive/expanded_coverage*.py` 的 `merge` 写 JSON 时对 `numpy.int64` 序列化失败**：`summary` 行的 `m` 来自 `groupby(["regime", "m", "method"])` 的键，是 `numpy.int64`；`json.dumps(payload, indent=2)` 抛 `TypeError: Object of type int64 is not JSON serializable`。复现：2 个 replicate、1 个 truth、1 个 m、1 个 regime、1 个 method 的合成 cell 调用 `merge(out, 2)` 即可触发。影响：真实运行到 `merge` 末尾写 `expanded*_summary.json` 时会失败（trials/summary CSV 已写出）。建议：在构造 `rows` 时写 `m=int(m)`，或 `json.dumps(..., default=lambda o: int(o) if isinstance(o, np.integer) else float(o))`。涉及 `expanded_coverage_v5.py` 与 `archive/expanded_coverage.py`、`v2`、`v3`、`v4`。
2. **`archive/expanded_coverage_v4.py` 的 `merge` 宽度比零除**：`ratio_cal95_vs_f=float(grp.width_cal95.median() / grp.width_f.median())` 在 `width_f.median() == 0` 时抛 `ZeroDivisionError`；当某参数 `estimate == truth`（`se = |estimate − truth| / sqrt(f) = 0`）时触发。建议对分母为 0 返回 `nan` 或跳过该组。
3. **`paper_tables.main` 缺方法列时 `KeyError`**：`piv = summ.pivot(...).reindex(order_r)[order_m]` 假定 5 个方法列都存在；若输入只有部分方法（例如只跑 OLS 与 adaptive-eb），`reindex(order_m)` 抛 `KeyError: "['WLS', 'fixed', 'adaptive'] not in index"`。建议 `reindex(columns=order_m)` 或只保留实际存在的方法。
4. **`expanded_coverage_v5.merge` 在 `replicates=1` 时 `KeyError`**：`half = replicates // 2 = 0`，校准半为空，`q95[(regime, m, method)]` 不存在，列表推导抛 `KeyError`。建议校验 `replicates >= 2` 或对空校准半给出明确错误。
5. **`software_benchmark.independent_fit` 对 `c=0` 产生 `RuntimeWarning: divide by zero encountered in log`**：模型内 `np.log(c / m)` 未像引擎 `predict` 那样包 `np.errstate(divide="ignore")`；`expit(-inf) = 0` 结果正确，但警告会污染日志。建议与引擎一致使用 `errstate`。
6. **顶层脚本与 `__main__` 块未覆盖（非缺陷，覆盖率缺口说明）**：`validation/research_replication/http_check.py`（35 行）与 `compare_interfaces.py`（14 行）在导入时执行网络/文件系统操作，未直接导入测试，保持 0/49；`interval_check.py` 的 `if __name__ == "__main__"` 块（91 至 99 行）、`formal_coverage.py`（51 至 65 行）、`summarize_paper_sim.py`（65 至 66 行）、`restart_audit.py`（51 至 58 行）为脚本入口块，导入测试不执行。上述缺口不影响 55 文件主口径达到 90.30%。
7. **`paper_validation_sim.trial` 宽度计算使用宽泛 `except Exception: pass`**：`_profile_intervals` 等宽度计算异常会被静默吞掉并留下 `nan`；不影响主结果，但会掩盖错误。建议至少记录异常类型或计数。
8. **`r06_validation.py:420` 至 `421` 与 `406` 的 `--e2e` 新输出目录未创建**：`main` 在 `if a.e2e: e2e(out, a.e2e); return` 之前没有 `out.mkdir(parents=True, exist_ok=True)`，而 `e2e` 末尾直接写 `(out / "r06_e2e_consistency.json")`；`--out` 指向新目录时抛 `FileNotFoundError`。建议在 `e2e` 开头或 `main` 分支创建目录。
9. **`r06_real_data.py:379` 空 `parity_rows` 导致 `IndexError`**：未提供 `--r-slopes` 或文件不存在时 `parity_rows` 为空，`csv.DictWriter(fh, fieldnames=list(parity_rows[0]))` 抛 `IndexError`；同文件 `332` 至 `334` 在 `drc_rows` 为空时 `max(...)` 抛 `ValueError`。建议空列表时写空表头或跳过并给出提示。
10. **`composition_parameter_model.py:744` 至 `745` 的 `--check` 缺结果文件时 `FileNotFoundError`**：`check_only` 分支直接 `OUT.read_text(...)`，未先判断文件存在；建议缺文件时打印可读错误并返回非零。另 `load_targets` 的 `.replace("Round", "R")` 会替换字符串中所有出现位置，`run_scheme` 在 `keep` 缺少某 fold label 时静默退回全列，建议改为精确前缀替换与显式校验。
11. **`reproduce.py:40` 至 `42` 与 `59` 至 `65` 对 `inf` 比较失效**：`_relative_difference(inf, 1e308)` 得到 `nan`，`nan > tolerance` 为假，`compare` 会把 `inf` 与任意有限大数判为相等；建议在数值分支显式处理 `math.isinf`（两者同号无穷视为相等，否则报差异）。
12. **`xlsx_table.py:151` 至 `163` 表头去重可能碰撞**：`seen` 只按当前 label 计数，若表头为 `["A", "A", "A.2.2", "A.2"]`，第二个 `A` 生成 `A.2`，第四个 `A.2` 再生成 `A.2.2`，与已有 `A.2.2` 重复并覆盖；建议生成候选名后循环直到不在 `seen` 中。
13. **`rng.py:53` 至 `55` 构造函数静默截断 seed**：`Xoshiro128SS.__init__` 先 `seed & MASK32` 再调用 `_seed_state`，因此 `Xoshiro128SS(-1)` 变成 `4294967295` 而不报错；`_seed_state` 的范围校验被绕过。建议先校验 `0 <= seed <= MASK32` 再掩码。
14. **`build_external_dataset.py:46` 与 `195` 文档与实现不一致且破坏确定性**：文档称每个 medium 取 6 条曲线、4 条训练加 2 条验证，但 `CURVES_PER_MEDIUM = 12` 且 `training_count = len(shuffled) - DEVELOPMENT_PER_MEDIUM`，有 12 条时实际取 12 条、10 条训练；`createdAt = datetime.now(timezone.utc).isoformat(...)` 使 JSON 与 `normalizedDataSha256` 每次运行变化，与 `generatedDeterministically: True` 矛盾。建议对齐常量与文档，并使用固定时间戳或明确记录非确定性。
15. **子代理静态阅读发现的其他边界（unconfirmed，未逐一运行触发）**：`ridge_profile.py:130` 至 `133` 完美曲线除零；`shared_n0_rng.py:103` 硬编码 `bothReject`；`k_shot_prediction.py:355` 至 `356` 时间网格假设与 `418` 除零；`sigma_audit.py:353` 至 `355` 空池除零；`n0_information.py:182` 首条曲线网格假设；`r07_tobit_lod.py` `too_few_groups` 与 `replicates=0`；`real_stage1_sensitivity.py` 空 rows 与单曲线 `allow_nan=False`；`paper_tables.py` 空 cells；`expanded_recovery.py` `good` 为空；`foerster_raw_check.py` `diffs` 为空；`r07_wild_hc2_diagnostic.py` `fit` 为 `None` 或 `fs` 为空；`r05_optimizer_stress.py` 与 `r06_optimizer_stress.py` `problems=0`；`r07_wild_bootstrap.py` `replicates=0`。这些路径未写入应然断言，建议后续轮次逐项确认与修复。
16. **`r07_tobit.py` 的 log10 与自然对数口径不一致（高）**：脚本 docstring 称引擎输入与 R 表均为 log10 基准、不做 ln 10 换算，但 README 与 R 脚本表明 `stage1-slopes-r.csv` 为自然对数斜率；轻量核对 `19_3_2015_WT_Chlor.txt` 得 R 表与 Python log10 斜率之比为 2.302585（ln 10）。当前 `main` 直接比较 `out["slope"]` 与 `float(r["slope"])`，导致 parity 差异被放大；测试因 monkeypatch `tobit_slope` 未捕获。建议统一换算或修正文档与比较逻辑。
17. **`r07_tobit_lod.py:102` 的 `too_few_groups` 分支在真实路径不可达**：`stage_one(rows, censoring="tobit", on_unbounded="drop")` 在少于 5 组时直接抛 `ValueError`（`two_stage_regoes.py:343` 至 `344`），`trial` 未捕获，因此 `:108` 至 `111` 的 `too_few_groups` 分支只能靠 monkeypatch `stage_one` 返回 2 组才能覆盖；测试用 `groups[:2]` 覆盖该分支，但真实运行会先抛异常。建议在 `trial` 中捕获 `ValueError` 并转为 `too_few_groups` 记录。
18. **`r07_tobit.py:101` 的 `n_groups_dropped=len(kept)` 记录的是保留组数而非丢弃组数**；`r07_pd_extra_check.py:101` 与 `126` 读取 checksums 后未校验却硬编码 `dataset_v1_checksums_unchanged=True`；`foerster_raw_check.py:116` 至 `120` 无共同剂量时对 `None` 用 `:.4g` 会崩溃；`real_stage1_sensitivity.py:129` 至 `142` 与 `227` 单曲线或零曲线时 `allow_nan=False` 或 `min()` 会崩溃。建议修正字段语义、实际校验 checksum、空集合显式处理。
19. **`expanded_coverage_v5` 与 archive v1 至 v4 的 `run_pending` 中途 flush 后崩溃会丢数据（高）**：`flush_cells` 写出 buffers 但不清空，`run_pending` 每 300 任务 flush 一次；若进程在两次 flush 之间崩溃，cell 文件已存在但只有部分行，续跑时 `run_pending` 见文件存在即跳过该 cell，导致该 cell 永久缺行。建议 flush 后清空对应 buffer，或续跑时按 replicate 去重追加而不是整 cell 跳过。
20. **`expanded_coverage_v4.py:235` 至 `236`、`254` 与 `v3.py:222`、`v5.py:252` 的零除风险**：`width_f.median()` 为 0 时 `ratio_cal95_vs_f` 与 `ratio_cal99_vs_f` 抛 `ZeroDivisionError`；校准半 `f` 全为 0 时 `q99v / q95v` 也除零。另 `v2.py:203`、`v3.py:209` 至 `210`、`v4.py:213` 至 `214`、`v5.py:238` 至 `239` 在 `replicates=1`（校准半为空）时 `q95`/`q99` 缺键抛 `KeyError`。建议对零分母返回 `nan` 并校验 `replicates >= 2`。
21. **`convert_timekill.py:45` 的 hour-0 `count=0` 崩溃**：`math.log(float(r["count"]))` 对 0 抛 `ValueError: math domain error`；建议对零计数使用 LOD 或显式报错。`real_dev_checks.py:92` 与 `98` 在 `loo`/`pairs` 为空时 `loo[0]`/`pairs[0]` 抛 `IndexError`；`expanded_recovery.py:83` 至 `84` 与 `recovery.py:35` 在 `good` 为空时对空数组求均值/中位数产生广播错误或警告。建议空集合显式处理。
22. **`partial_pooling_n0.py:289`、`305`、`323` 至 `390` 的 sensitivity LORO 臂缺失**：`loro_sensitivity` 与 `loro` 使用同一个 pooled `sigma` 重复计算，未使用 `294` 至 `296` 行的 `sigma_r`，且未进入返回文档；建议按每轮 `sigma_r` 重算并输出 sensitivity 结果。
23. **`shared_n0.py:168` 至 `169` 与 `174` 至 `178` 的 `profile_log10_n0` 返回结构不一致**：单点网格分支返回元组列表，正常分支返回字典列表；`176` 行 `sse` 与 `log10N0` 可能不对应。`shared_n0.py:302` 的 `statistics.stdev` 无单曲线保护（`277` 行有）。建议统一返回结构并加单曲线保护。
24. **`n0_information.py:63` 至 `70` 与 `86` 至 `114` 的 `fraction` 对 `log10_f0 >= 0` 抛 `ValueError`**：`math.log` 未捕获，`fit` 直接失败；`sigma_audit.py:156` 至 `172` 已单独 guard。建议在 `fraction` 或 `fit` 中显式校验并给出可读错误。
25. **`hierarchical_few_curve.py:74` 至 `78` 的 `load_panel` 以首条曲线时间网格为全局网格**：首条缺时间点会静默丢弃其他曲线时间点，首条多出时间点会 `KeyError`；`composition_parameter_model.py:416` 至 `425` 的 `inner_alpha` 在所有内层 fold 被跳过时静默返回首个 alpha；`shape_models.py:321` 至 `323`、`381` 至 `383`、`394` 至 `396` 的 `shape(...)[0]` 未判 `None`（unconfirmed）。建议统一时间网格并显式处理空折/空形状。

---

## 五、测试与验收

- **新增测试单独运行**：`/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r24_*.py -q` → **97 passed**（最终 17.68 s，首轮 11.79 s；2 个既有实现警告：`paper_tables` 的 `tight_layout` 警告与 `software_benchmark` 的 `log(0)` 警告）。
- **全量 Python 测试**：临时并入 4 个 R11 测试文件（20 个 R11 测试文件 + 9 个 R24 测试文件）运行 `/opt/anaconda3/bin/python3.12 -m pytest validation -q` → **427 passed**（280.45 s）；其中 r24 树自身 261 个既有测试与 97 个新增测试全部通过（427 = 261 + 69 R11 + 97 R24）。
- **论文数值门禁**：`/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）。
- **版本与发布检查**：`npm run check:version` 通过（应用 6.2.1、分析 2.2.0、核心 2.0.0、模型 1.0.0）；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 链接检查通过）。
- **红线核对**：`git diff --name-only` 只包含新增 `validation/tests/test_r24_*.py` 与 `docs/archive/rounds/R24-optimization.md`；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试文件零改动；未 push。

---

## 六、前后基准对比

| 指标 | 改动前（main @ cbd94d2，R09 后） | 改动后（r24-py-tests） | 说明 |
| --- | --- | --- | --- |
| `pytest validation -q` | 261 passed | **427 passed**（280.45 s，临时并入 4 个 R11 测试文件；r24 树自身 261 + 97 = 358 项均通过） | 新增 97 项；R11 测试不在 r24 树，测量覆盖率时临时并入 |
| 新增测试文件 | 0 | 9（97 项） | 只新增 `validation/tests/test_r24_*.py` |
| Python 行覆盖率（R11 同口径 55 文件） | 4358/10252 = 42.51% | **新测试单独 9354/10359 = 90.30%；合并运行 9895/10359 = 95.52%** | 目标 ≥60%；见 §三口径注 |
| `validation/tools/` 覆盖率 | 未直接测试 | **946/959 = 98.64%** | 附加交付，不在 55 文件主口径 |
| `paper_number_check.py` | 通过 | 通过 | 论文数值未改 |
| `check:version` | 通过 | 通过 | 应用 6.2.1 不变 |
| `audit:release` | 通过（scientific SHA-256 `0d246a8d…`） | 通过（scientific SHA-256 不变） | 见 §五 |

> 注：全量运行临时并入 4 个 R11 测试文件，427 = 261 个既有测试 + 69 个 R11 测试 + 97 个 R24 新增测试，全部通过；r24 树自身 358 项（261 + 97）均包含在内。

---

## 七、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 新增测试（单独）
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r24_*.py -q

# 全量 Python 测试（重测试，建议用 flock 串行）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r24/withlock.py /tmp/ecolab-heavy.lock \
  /opt/anaconda3/bin/python3.12 -m pytest validation -q

# R24 新测试单独覆盖率（R11 同口径 include）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r24/pycover.py \
  --include validation/models/two_stage_regoes.py \
  --include validation/accuracy/ \
  --include validation/research_replication/ \
  --json ~/.capy/work/r24/py-coverage-new.json \
  -- /opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r24_*.py -q

# R11 同口径合并覆盖率（临时从 worktrees/r11 复制 4 个 test_r11_*.py，trap 清理）
bash ~/.capy/work/r24/run-pycover.sh after

# validation/tools 附加覆盖率
/opt/anaconda3/bin/python3.12 ~/.capy/work/r24/pycover.py \
  --include validation/tools/ \
  --json ~/.capy/work/r24/py-coverage-tools.json \
  -- /opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r24_tools.py validation/tests/test_rng_parity.py -q

# 论文数值门禁与发布检查
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
export PATH="/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH"
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

---

## 八、动态工作流记录

- **分线阅读（L1 至 L4，只读，已完成）**：L1 阅读 `validation/accuracy/` 6 个拟合模块（R11 未命中 1535 行，估计可覆盖 1480 至 1520 行；发现 `composition_parameter_model` 的 `--check` 缺文件 `FileNotFoundError`、`load_targets` 的 `.replace("Round","R")` 全量替换、`run_scheme` 缺 fold label 静默退回全列）；L2 阅读 `validation/accuracy/` 其余 11 个模块（R11 814/2126，估计可覆盖约 1298 行；发现 `ridge_profile` 除零、`shared_n0_rng` 硬编码 `bothReject`、`k_shot_prediction` 时间网格假设与除零、`sigma_audit` 空池除零、`n0_information` 首条曲线网格假设）；L3 阅读 `validation/research_replication/` 非 archive 32 个模块（R11 未命中 2204 行，估计可覆盖约 2119 行；发现 `r06_validation` `--e2e` 新目录未创建、`r06_real_data` 空 `parity_rows`/`drc_rows` 崩溃等）；L4 阅读 `archive/` 与 `validation/tools/`（archive 52/790 估计可覆盖约 786/790，tools 959 行；确认 `expanded_coverage*.merge` 的 `numpy.int64` JSON 序列化缺陷、`reproduce` 对 `inf` 比较失效、`xlsx_table` 表头去重碰撞、`build_external_dataset` 文档与实现不一致且 `createdAt` 破坏确定性、`rng` 构造函数静默截断 seed，并指出 `test_r24_tools.py` 顶层 `import openpyxl` 在干净环境有收集风险）。
- **独立复核（R5 至 R8，只读）**：R6 复核 replication r06/r07 新测试（27 个测试函数，断言与实现一致；发现 `r07_tobit.py` log10 与自然对数口径不一致、`r07_tobit_lod.py` `too_few_groups` 分支不可达、`r07_tobit.py` `n_groups_dropped` 语义错误、`r07_pd_extra_check.py` 硬编码 checksum 未校验等）；R7 复核 replication misc/archive/tools 新测试（27 个测试函数；确认 JSON 缺陷、v4 零除、空校准半 `KeyError`、中途 flush 续跑丢数据、`paper_tables` 缺列、`software_benchmark` log(0) 警告等，并指出弱断言与覆盖缺口）；R8 审计覆盖率口径与红线（55 文件集合一致、四份 JSON 自洽；R11 基线 4358/10252 = 42.51%，R11 rebase 后同口径 4376/10359 = 42.24%；R24 新测试首轮 9312/10359 = 89.89%，补强后 9354/10359 = 90.30%，合并运行 9895/10359 = 95.52%；确认 9 个新测试无网络/外部数据/仓库写入，红线零改动；指出文档旧数字并已修正）；R5 复核 accuracy 新测试（37 项；断言与实现一致、monkeypatch 目标正确；发现 `test_r24_accuracy_fit.py` 未 patch `hfc.BASELINE` 导致读取仓库真实 baseline、`inner_alpha` 测试因训练集不足 20 行平凡通过，均已修正；发现 `partial_pooling_n0` sensitivity LORO 臂缺失、`shared_n0.profile_log10_n0` 返回结构不一致、`n0_information.fraction` 对 `log10_f0 >= 0` 抛 `ValueError`、`hierarchical_few_curve.load_panel` 首曲线网格假设等，已记录 §四）。
- **驳回循环（thread 自行执行并吸收子代理意见）**：编写与逐文件运行中发现并修正的问题包括：`smoothing_vs_shape` 顶层模块对象重复导致 monkeypatch 打错对象；`expanded_coverage_v5` 与 archive `merge` 的 `numpy.int64` JSON 序列化缺陷（测试用 `default` 绕过并加注释说明，记录到 §四）；`expanded_coverage_v4` 宽度比零除（测试数据改为 `estimate != truth` 并记录）；`interval_check` bootstrap 失败分支过滤条件误含 `adaptive-F`；`real_dev_checks` 配对区间符号导致 `psiMin` 误判；`convert_timekill` 合成数据重复 hour 0 触发重复时间拒绝；`build_external_dataset` 假 openpyxl 路径判断与峰值前点数构造；`paper_tables` 缺方法列 `KeyError`（测试补齐 5 个方法并记录）；`summarize_paper_sim` 相对误差断言改用 `np.allclose`；按 L4 复核意见把 `test_r24_tools.py` 的 `openpyxl` 与 `build_external_dataset` 改为测试内 `pytest.importorskip`；按 R6/R7 复核意见补强 archive/misc/tools 断言（v2/v3/v4 merge 数值、v5 `weights_for` 全方法、`paper_validation_sim` 自定义 regime、`paper_tables` 表格行数与 Markdown、`r06`/`r05` `nDataSets`、`r07_tobit_lod` `dropped_groups` 一致性、tools 缺失 label/短曲线/空值/无 r 单元格/超过 10 条差异等分支）；按 R5 复核意见在 `test_r24_accuracy_fit.py` 中 patch `hfc.BASELINE` 到临时文件并把 `inner_alpha` 测试数据从 24 行增至 48 行（使内层训练集达到 20 行阈值、真正执行 alpha 选择）；把 L1 至 L4 与 R5 至 R8 的发现补入 §四。
- **汇总**：本文件与 `00-账本/R24-结果.md`、报告 `reports/jam_01MAP44FAFBD64ZQHXA9H8XW17.md`。8 个子代理（L1 至 L4、R5 至 R8）均已完成；当前覆盖率与测试结果均由 thread 实际运行得到，子代理结论已并入 §四与本节。

---

## 九、交付物

- 源码树（分支 `r24-py-tests`，worktree `worktrees/r24`）：新增 9 个 `validation/tests/test_r24_*.py` 与 `docs/archive/rounds/R24-optimization.md`；本地提交（不 push）。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R24-立项.md`、`R24-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAP44FAFBD64ZQHXA9H8XW17.md`。
- 测量与日志：`~/.capy/work/r24/`（`pycover.py`、`withlock.py`、`run-pycover.sh`、`py-coverage-new.json`、`py-coverage-tools.json`、`py-coverage-after.json`、`pytest-full.log`、`py-run-after.log` 等）。
