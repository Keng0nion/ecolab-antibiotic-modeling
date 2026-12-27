# R28：scripts/ 与 validation/ 死代码与重复代码清理（不新增功能）

日期：2026-12-25（JST）　·　验证程序保持 `1.7.0`　·　应用版本保持 `6.2.1`
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（已用 `git ls-remote origin main` 复验）。
范围：`scripts/` 与 `validation/`（不含 `src/`）的未使用导出、死代码、重复实现、过期注释与 docstring；安全清理并保持行为不变，补测试，记录不清理原因。
约束：应用版本保持 `6.2.1`；`src/`、`index.html`、`schemas/`、`data/`、`paper/` 零改动；既有测试断言零改动；不引入新功能；原任务要求不 push，Captain 计划变更后已 push 到 `origin/r28-cleanup`（未合并、未开 PR）。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| JS 未使用导出 | 移除 **12** 处未使用 `export`（`acquire-figshare-bw25113.js` 2、`extract-figshare-bw25113.js` 7、`coverage-gate.js` 2、`validate-bw25113-expanded.js` 1）；`lib/xlsx-reader.js` 的 `columnNameToNumber`、`decodeXmlEntities` 因 R11 contract 测试导入而恢复导出（见 §五）。 |
| JS 死代码 | 删除 `validate-bw25113-expanded.js` 的 `pointIndex` 与 `developmentRows` 别名、`conformal-selection-transfer.js` 的 `completeOnly`/`completeCount`/`totalUnits`、`deposit-structure.js` 的 `name`/`code` 重复变量、`claims-ledger.js` 的未使用 `LEDGER` 常量、`validate-bw25113-expanded.R` 的恒真断言 `all(data$measurementType == "od600")`。 |
| JS 重复实现 | `optionValue` 7 份抽取到 `scripts/benchmarks/lib/cli.js`（`optionValueFor`，支持 `--name=value` 与空格分隔，保持 `requires a value.` 文案）；`sha256` 统一到 `scripts/lib/release-utils.js`（`extract-figshare-bw25113.js`；`deposit-structure.js` 保留本地实现以兼容 R11/R14 fixture，见 §五）；`excludeTests`/`assertMissing` 统一到 `release-utils.js`（`build-core.js`、`build-web.js`）；`build-cross-condition-panel.js` 的 `columnName` 改用 `columnNumberToName`；`xlsx-reader.js` 的 `firstElementText` 复用 `textElements`。 |
| Python 未使用导入与局部变量 | 非测试文件 `pyflakes` 告警 **37 → 0**；清理 11 组未使用导入与 20 余处未使用局部变量/死赋值（含 `partial_pooling_n0.py` 重复 `leave_one_round_out` 调用）。 |
| Python 未使用常量与死函数 | 删除 `PEAK_BANDS`、`peak_decline.DATASETS`、`shape_models.LN10`、`LOG_LOD`、`PROD_NAME`、`F_LR`、`_PROFILE_TOL`；`_f_cdf`、`rows_as_dicts`、`sigma_audit.DATASETS` 因 R19/R24/R32 测试依赖而保留/恢复（见 §五）。 |
| Python 重复实现 | 合并 `linear_fit`（`shape_models` ← `shared_n0`）、`invert`（`hierarchical_few_curve` ← `n0_information`）、`profile_f_critical_value` ← `r05_validation._fcrit`、`r06_validation` 内联 DL 分母 ← `r05_validation._dl_denominator`、`external_validation._arrays` 与 `replicates._rows_to_arrays` ← `datasets.canonical.role_arrays`、`experimental_design` 重复 `diag(covariance)` 赋值；`sigma_audit.load_curves` 合并已撤回（R24/R32 测试 monkeypatch `sigma_audit.DATASETS`）。 |
| 过期注释与 docstring | 修正 `r07_tobit.py` 单位说明（自然对数，非 log10；并更正 R08 文档中的错误表述）、`research_replication/README.md` 环境说明、`bridging_correction.py` CI 说明、`software_benchmark.py`、`expanded_recovery.py` 计数与 SeedSequence、`expanded_coverage_v5.py` 权重说明、`foerster_raw_check.py` 用法、`r05_optimizer_stress.py` 用法、`shared_n0.py`/`n0_information.py` 的 `0.002475` 注释、`k_shot_prediction.py` Hessian 说明、`time-weighted-band.test.js` 头注释、`deposit-structure.js` 的 `--check` 注释、`audit-release.js` 的 Stage 6.2 文案、`run_validation.py` 阶段列表、`external_validation/run.py` 五种培养基、`batch_effect/run.py` 三轮与 within-round、`experimental_design/run.py` 45 点、`coverage.py` bartlett、`xlsx_table.py` 依赖说明、`build_external_dataset.py` 计数、`build_cond00007_cross_round.py` 轮次、`numerical_benchmark/run.py` 基准清单、`observation.py` 平局规则、`reporting.py` 说明、`build_foerster_dataset.py` 输出位置。 |
| 新增测试 | `validation/tests/test_r28_optimization.py` **11 项**；`scripts/benchmarks/tests/cli.test.js` **4 项**；既有测试断言零改动。 |
| 验证 | 见 §六（全量验证结果）。 |
| 不清理项 | 归档脚本、历史结果、公开 API 门面、输出 schema 字段、报告正文硬编码数字、`parseCsv` 空行差异、`weightProfile` 与 `weightsFor` 时间网格假设、benchmark 统计 helper 的边界差异、R 脚本独立交叉复核、`two_stage_regoes.py` 核心数值块等；详见 §五。 |

---

## 二、JS 清理（`scripts/`）

### 2.1 未使用导出（12 处）

全仓库（`scripts/`、`validation/`、`src/`、`bin/`、`docs/`、`package.json`、测试）搜索确认无外部导入后，仅移除 `export` 关键字，保留函数与常量本身及其内部调用：

| 文件 | 移除导出的符号 |
| --- | --- |
| `scripts/acquire-figshare-bw25113.js` | `acquisitionManifest`、`acquireFigshareDataset` |
| `scripts/extract-figshare-bw25113.js` | `DATASET_ID`、`DATASET_VERSION`、`OUTPUT_FILES`、`SELECTED_LABELS`、`TRAINING_LABELS`、`VALIDATION_LABELS`、`SELECTED_TIMES` |
| `scripts/coverage-gate.js` | `TRACKED_DIRECTORIES`、`listProductionFiles` |
| `scripts/benchmarks/validate-bw25113-expanded.js` | `runExpandedBenchmark` |

说明：`scripts/lib/xlsx-reader.js` 的 `columnNameToNumber`、`decodeXmlEntities` 初稿移除导出，但 R11 contract 测试直接导入，已恢复导出（见 §五）。

说明：`runExpandedBenchmark` 是脚本主入口，初稿曾建议保留导出；复核确认仓库内无导入方，移除导出不改变运行行为，但属于模块导出面变化，已在 §五 记录。

### 2.2 死代码与恒真断言

- `scripts/benchmarks/validate-bw25113-expanded.js`：`observationsForCohort` 写入的 `pointIndex` 在 `normalizedCohort` 与 `serializeRun` 两处被解构丢弃，删除写入与两处解构；`developmentRows` 是 `selectedPredictions` 的同一数组引用，统一改用 `selectedPredictions`。
- `scripts/benchmarks/conformal-selection-transfer.js`：`trajectories` 的 `completeOnly` 选项从未传 `false`，返回字段 `completeCount` 与 `totalUnits` 从未读取；删除选项与字段，始终按原默认行为过滤完整曲线。
- `scripts/benchmarks/deposit-structure.js`：`name` 与 `code` 均取自 `row[8]`，合并为 `code`。
- `scripts/benchmarks/parameter-precision.js`：`budgets` 的 `standard` 项与 `standardOptimizer` 字面量相同，复用同一对象。
- `scripts/benchmarks/claims-ledger.js`：顶层常量 `LEDGER` 从未读取，删除。
- `scripts/benchmarks/validate-bw25113-expanded.R`：`all(data$measurementType == "od600")` 因 `observations.csv` 无 `measurementType` 列而恒为 TRUE（Rscript 实测 `all(NULL == "od600")` 为 TRUE），删除该恒真子句；其余 `stopifnot` 条件保留。

### 2.3 重复实现合并

- `optionValue`：7 个 benchmark 脚本逐字复制的实现抽取到 `scripts/benchmarks/lib/cli.js` 的 `optionValueFor(args)`；7 个脚本改为 `const optionValue = optionValueFor(args);`。支持 `--name=value` 与空格分隔，保持 `requires a value.` 错误文案（R14 测试要求内联选项被解析并校验，见 §五）。
- `sha256`：`extract-figshare-bw25113.js` 改用 `scripts/lib/release-utils.js` 导出的 `sha256`；`deposit-structure.js` 保留本地实现（R11/R14 fixture 只复制脚本与 `xlsx-import.js`，见 §五）。
- `excludeTests`/`assertMissing`：`build-core.js` 与 `build-web.js` 的重复实现抽到 `scripts/lib/release-utils.js`；`assertMissing` 增加 `context` 参数保留两条错误文案。
- `columnName`：`build-cross-condition-panel.js` 改用 `scripts/lib/xlsx-reader.js` 的 `columnNumberToName`。
- `firstElementText`：`scripts/lib/xlsx-reader.js` 改为 `textElements(xml, localName)[0] ?? null`。

### 2.4 过期注释与错误文案

- `scripts/benchmarks/tests/time-weighted-band.test.js` 文件头：由“四条回归测试”改为“草案四条加两条补充测试”（仅注释，断言未改）。
- `scripts/benchmarks/deposit-structure.js`：`--check` 注释改为“与重新计算比较、不重写文件；guard test 直接调用 `computeStructure()`”。
- `scripts/audit-release.js`：错误文案 `Stage 6.1` 改为 `Stage 6.2`（分析引擎 2.2.0 由 6.2.0 引入）。

---

## 三、Python 清理（`validation/`）

### 3.1 未使用导入与局部变量

`/opt/anaconda3/bin/pyflakes validation` 非测试文件告警从 **37** 降到 **0**（测试文件 20 条未改，既有测试保持原样）。清理包括：

- 未使用导入：`parameter_recovery/heterogeneity.py`（`LATENT_PARAMETER_NAMES`）、`models/observation.py`（`Iterable`）、`models/profile.py`（`latent_fraction`）、`models/curve_meta.py`（`LOG10_N0`）、`accuracy/builtin_generalisation.py`（`sys`）、`accuracy/shared_n0_rng.py`（`math`）、`accuracy/peak_decline.py`（`math`）、`accuracy/bridging_correction.py`（`argparse`）、`external_validation/run.py`（`math`、`profile_od_layer`）、`research_replication/summarize_paper_sim.py`（`json`）、`r05_optimizer_stress.py`（`SIGN`）、`paper_validation_sim.py`（`json`、`f_dist`、`_hc3_factors`）、`batch_resume.py`（`os`）、`paper_tables.py`（`json`、`coverage_counts`、`joint_coverage`、`wilson_interval`）、`r05_validation.py`（`_restricted_fit_weights`）、`r06_real_data.py`（`_variance_trend`、`predict`）。
- 未使用局部变量与死赋值：`models/growth_curves.py`（`b`）、`models/two_stage_regoes.py`（`unc`、`r`、`ga`）、`accuracy/partial_pooling_n0.py`（`loro_sensitivity`、重复 `leave_one_round_out` 调用、`half_values`）、`accuracy/n0_information_v2.py`（`sse`、读取后立即 `del` 的 `curves`）、`accuracy/composition_parameter_model.py`（`ratio_b`、`ratio_c`、`index`、`position`）、`research_replication/r06_real_data.py`（`r_method`）、`r06_validation.py`（`fcrit`、`meta`、`lam`、`s0`、`ok`）、`paper_validation_sim.py`（`fcrit`、`meta`、`lam`/`d0`/`s0`/`extras`；`n_reps` 参数保留，见 §五）、`r07_evidence.py`（`thr`、`val`、`ok`、`meta`、`z_true`、`lam`/`d0`/`s0`/`extras`）、`r07_tobit_lod.py`（`lam`/`d0`/`s0`/`extras`、`exc`）、`r07_box_relaxation.py`（`meta`、`lam`/`d0`/`s0`/`extras`、`exc`）、`r07_wild_bootstrap.py`（`truth`、`meta`、`lam`/`d0`/`s0`/`extras`；`sse_hat` 参数保留，见 §五）、`r07_wild_hc2_diagnostic.py`（`sse` 参数保留，见 §五）、`r05_optimizer_stress.py`/`r06_optimizer_stress.py`（`z_true`）、`interval_check.py`（`b`、`ab`）、`real_dev_checks.py`（`j`、`fits`）、`accuracy/bridging_correction.py`（`key`）、`accuracy/sigma_audit.py`（`time`）、`r07_pd_extra_check.py`（`checksums` 变量；保留 `json.loads` 读取以维持缺文件报错行为）、`r05_validation.py`（`meta`、`lam`、`s0`）。

### 3.2 未使用常量与死函数

- `validation/accuracy/peak_decline.py`：`DATASETS`、`PEAK_BANDS`。
- `validation/accuracy/shape_models.py`：`LN10`。
- `validation/research_replication/r06_real_data.py`：`LOG_LOD`。
- `validation/research_replication/expanded_coverage_v5.py`：`PROD_NAME`、`F_LR`；`trial`/`run_pending` 的 5 元组任务保留（见 §五）。
- `validation/models/two_stage_regoes.py`：`_PROFILE_TOL`；`_f_cdf` 保留（R19 fuzz 测试导入，见 §五）。
- `validation/tools/xlsx_table.py`：`rows_as_dicts` 保留（R24 测试调用，见 §五）。
- `validation/accuracy/sigma_audit.py`：`DATASETS` 与本地 `load_curves` 保留（R24/R32 测试 monkeypatch，见 §五）。

### 3.3 重复实现合并

- `shape_models.linear_fit` 改为从 `shared_n0` 导入（函数体逐字相同）。
- `hierarchical_few_curve.invert` 改为从 `n0_information` 导入（函数体逐字相同）。
- `sigma_audit.load_curves` 保留本地实现（与 `shape_models.load_curves` 逻辑相同，但 R24/R32 测试 monkeypatch `sigma_audit.DATASETS`，故不改为导入）。
- `r06_validation.profile_f_critical_value` 改为调用 `r05_validation._fcrit()`；`r06_validation` 内联 DL 分母改为调用 `r05_validation._dl_denominator(c, y, w, z_best)`。
- `external_validation._arrays` 与 `replicates._rows_to_arrays` 改用 `validation.datasets.canonical.role_arrays`。
- `experimental_design/run.py` 的 `standard_errors` 与 `diagonal` 重复 `np.sqrt(np.clip(np.diag(covariance), 0.0, None))`，合并为一次赋值。

### 3.4 过期注释与 docstring

- `validation/research_replication/r07_tobit.py`：单位说明改为自然对数（与 R 表、`paper_stage_rows` 一致），并说明 `rows_for_file` 为 `stage_one`/`analyze` 引擎输入转换为 log10；更正 R08 文档中“log10 单位”的错误表述（见 §五）。
- `validation/research_replication/README.md`：第 9 行改为“仓库基线验证环境 Python 3.12.7；记录的 R07 证据包使用 Python 3.13.12”，消除与第 28 行的矛盾。
- `validation/accuracy/bridging_correction.py`：CI 说明改为“CI 运行 pytest validation/tests；本脚本无自动测试，保留 `--check` 作为独立守卫”。
- `validation/research_replication/software_benchmark.py`：说明导入 `stage_one` 与 `fit_two_stage` 用于共享一阶段斜率与引擎计时，参考拟合本身独立。
- `validation/research_replication/expanded_recovery.py`：交付设计由“4 designs”改为“2 designs”；SeedSequence 描述改为 `[SEED, design_index, noise_index]`。
- `validation/research_replication/expanded_coverage_v5.py`：权重说明改为仅 adaptive/adaptive-eb 取自生产模块，其余内联。
- `validation/research_replication/foerster_raw_check.py`：用法路径改为 `<path-to-PDfunction-Reproduce>`。
- `validation/research_replication/r05_optimizer_stress.py`：用法默认 `--problems 240`（原写 600）。
- `validation/accuracy/shared_n0.py`、`validation/accuracy/n0_information.py`：`0.002475` 注释改为“轮均值 psiMax 标准误（log10-fold/h），非 OD 噪声；见 docs/sigma-audit.md”。 勘误（2026-12-25）：该值在 `docs/sigma-audit.md` 中定义为 per-round psiMax SE 的曲线数加权平均，不是 OD 噪声；本次仅更正注释措辞，不改数值。
- `validation/accuracy/k_shot_prediction.py`：`hessian` 移除未使用 `scale` 参数与不可达分支，docstring 改为“Central-difference Hessian”。
- `validation/run_validation.py`：Stages 列表补齐 `external`、`replicates`、`batch`。
- `validation/external_validation/run.py`：四种培养基改为五种（与数据集 metadata 一致）。
- `validation/batch_effect/run.py`：Cond00007 两轮改为三轮（Round01 12、Round03 48、Round04 504）；`within-curve` 注释改为 `within-round`。
- `validation/experimental_design/run.py`：docstring 的 44 点改为 45 点（含 0.0 h）；`full_grid_44` 键名与输出描述保留（见 §五）。
- `validation/parameter_recovery/coverage.py`：第三种阈值由 `calibrated` 改为 `bartlett`（与 `THRESHOLD_MODES` 一致）。
- `validation/tools/xlsx_table.py`：依赖说明改为 `requirements.txt` 列出 numpy、scipy、pandas、pytest，模块仍保持标准库实现。
- `validation/tools/build_external_dataset.py`：docstring 的“至少六条、四条训练”改为“至少五条、最多十二条、十训练加两留出（较小培养基为 5/4/4 训练）”。
- `validation/tools/build_cond00007_cross_round.py`：轮次与计数改为 Round01 12、Round03 48、Round04 504。
- `validation/numerical_benchmark/run.py`：基准清单补齐 log-odds 与 piecewise 两项（共 8 项）。
- `validation/models/observation.py`：平局规则改为实际排序键 `(sse, baseline, scale, tag)`。
- `validation/reporting.py`：docstring 改为 JSON 结果文件与相对差异辅助。
- `validation/tools/build_foerster_dataset.py`：输出位置改为 `validation/datasets/foerster-2016-timekill-v1`。

---

## 四、新增测试

### 4.1 `validation/tests/test_r28_optimization.py`（11 项）

| 测试 | 覆盖 |
| --- | --- |
| `test_shape_models_linear_fit_matches_shared_n0` | `shape_models.linear_fit` 与 `shared_n0.linear_fit` 结果一致 |
| `test_linear_fit_matches_manual_least_squares_and_degenerate_case` | 与 `np.linalg.lstsq` 对照；退化分母分支 |
| `test_hierarchical_few_curve_invert_matches_n0_information` | `invert` 合并后结果一致 |
| `test_invert_identity_and_singular_matrix` | 单位矩阵与奇异矩阵返回 `None` |
| `test_sigma_audit_load_curves_matches_shape_models` | `load_curves` 合并后结果一致 |
| `test_load_curves_returns_sorted_complete_curves` | 曲线排序、时间与值等长、时间升序 |
| `test_r06_profile_f_critical_value_reuses_r05_fcrit` | `profile_f_critical_value(5/40)` 等于 `F(1,17;0.95)` 与 `r05._fcrit()` |
| `test_r06_dl_denominator_is_shared_with_r05` | `r06._dl_denominator` 与 `r05._dl_denominator` 为同一函数 |
| `test_k_shot_hessian_accepts_two_arguments` | 二次函数 Hessian 对角近似 |
| `test_r07_tobit_docstring_uses_natural_log_units` | docstring 单位说明回归 |
| `test_r07_tobit_rows_for_file_converts_to_log10` | `rows_for_file` 的 log10 转换与时间字段 |

### 4.2 `scripts/benchmarks/tests/cli.test.js`（4 项）

覆盖 `optionValueFor`：缺省返回 `null`、空格分隔与 `--name=value` 取值、缺值抛 `requires a value.`、下一参数以 `--` 开头时抛错。

---

## 五、不清理项与原因

| 项 | 原因 |
| --- | --- |
| `validation/research_replication/archive/` | R03.1 至 R03.4 历史快照，README 明确“kept verbatim for reproducibility”；`test_r03_upgrade.py` 导入其中 `weights_for`。 |
| `validation/results/` | 1.0.0 历史基线结果；`claims-ledger.js`、`docs/sigma-audit.md` 与 CI 写入路径依赖。 |
| R02/R03 历史研究脚本与数据产物（`inputs.csv`、`results.json`、`recovery_*` 等） | 历史复现路径；`run_validation.py`、`foerster_raw_check.py`、`recovery.py` 读写；部分被测试或文档引用。 |
| `validation/models/__init__.py` 等公开 API 门面、`datasets/canonical.py:trajectories`、`registry.DrugParameters.as_dict`、`SyntheticDataset.observation_count/unit_count`、`GROWTH_CURVE_PARAMETER_NAMES` 别名 | 公开导出/数据类方法，仓库内无引用但可能被外部调用；清理会破坏 API。 |
| `validation/replicates/run.py` 的 `standardErrorRatioVsPooled` 与 `standardErrorReductionVsCanonical` 恒为 `None` | 输出 JSON schema 字段；删除会改变输出结构，需单独评审。 |
| `validation/run_validation.py` 报告正文硬编码数字（4 条训练曲线、1.16 倍、近 30 倍等） | 属于生成报告的输出文本而非注释；修改会改变 `validation/results/summary.md` 等产物，需单独轮次并重生成。 |
| `validation/README.md` 外部数据集计数（30 条曲线、1163 观测、4 训练加 2 留出） | 文档计数过期，但属于文档线（R12）范围，避免并行冲突；记录待文档线同步。 |
| `validation/tools/build_external_dataset.py` 的 `selectionRule` 输出字符串 | 已写入提交的数据集 JSON 与 `checksums.json`；修改会破坏校验和契约，仅修正 docstring。 |
| `validation/experimental_design/run.py` 的 `full_grid_44` 键名与输出描述 | 键名被 `test_experimental_design.py` 断言；描述属于输出 JSON，保留。 |
| `validation/tools/reproduce.py:_relative_difference` 与 `validation/reporting.py:relative_difference` | 分母下限不同（`1e-12` 与 `1e-300`）；合并需增加参数并回归，记录待后续。 |
| `validation/tools/build_cond00003_replicates.py` 与 `build_cond00007_cross_round.py` 的 `_digest`/`_ensure_file`/`_verify`/`_read_curves`/`_condition_labels` | `_ensure_file` 下载方式与 `_condition_labels` 返回结构不同；抽公共模块需保留差异，记录待后续。 |
| `validation/parameter_recovery/run.py:_summarise` 与 `heterogeneity.py:_summarise` | 字段与零值保护不同；合并需保留 `monteCarloStandardErrorOfMean` 与 `relativeBias` 行为，记录待后续。 |
| `validation/models/two_stage_regoes.py` 的区间组装、阈值公式、Tobit 删失块、`_restricted_fit_weights` 与 `_fit_full`、网格构造重复 | 核心数值代码；合并需逐位核对并跑 Tobit/profile 回归，风险高于本轮清理收益，仅删除未使用常量/函数/局部变量。 |
| `validation/models/curve_meta.py:_dl_tau_squared` 与 `two_stage_regoes.py:_heterogeneity` | 公式不同（截距式与回归式），不能合并。 |
| `validation/parameter_recovery/coverage.py:wilson_interval` 与 JS `wilsonInterval`、`paper_number_check.py:_mhk_threshold` 与生产阈值 | 跨语言/独立核对脚本刻意保留独立实现，避免同源错误。 |
| `scripts/benchmarks/deposit-structure.js` 的本地 `parseCsv` 与 `lib/csv.js` | `lib` 版本过滤全空行，`deposit` 版本不过滤；工作簿未入库，无法实测空行，合并有索引变化风险。 |
| `conformal-marginal-coverage.js` 的 `weightProfile` 与 `lib/time-weighted-band.js` 的 `weightsFor` | 当前等距时间网格逐位一致，但 `weightsFor` 用索引差、`weightProfile` 用时间差；非均匀网格会分歧，保留并记录。 |
| benchmark 脚本的 `meanOf`/`sdOf`/`shuffleInPlace`/`meanCurveOf`/`maximumAbsoluteDeviation`、`BUNDLED_LABELS`、`z` 常数、`levelGridExamples`、分层选样、轨迹加载、覆盖率汇总 | 各脚本边界分支（`sdOf` 长度小于 2 返回 0 或 NaN）、参数形态与 RNG 流不同；合并需逐脚本适配并重算 `data/derived` JSON，风险高于本轮收益。 |
| `scripts/benchmarks/claims-ledger.js` 的 `stdDdof1` 与 `lib/prediction-coverage.js` 的 `sampleStandardDeviation` | 公式相同但分属不同脚本/库；合并需改 `claims-ledger.js` 导入并回归 claims 测试，记录待后续。 |
| `scripts/benchmarks/validate-bw25113-expanded.js` 内联 `createHash("sha256")` | 多处内联哈希与 `release-utils.js` 的 `sha256` 重复；替换需改多处并重跑 expanded 测试，记录待后续。 |
| 两个 R 脚本的 `sha256_file`、`near`、`fit_sigmoid`、`rmse` 等重复 | 两个 R 脚本是独立交叉复核；共享 helper 会降低冗余校验价值，且 `fit_sigmoid` 返回契约不同。 |
| `r05_optimizer_stress.py` 与 `r06_optimizer_stress.py` 的 `problem` | 逐字相同，但两个脚本是独立压力测试入口；合并会引入跨脚本耦合，记录待后续。 |
| `r05_validation.py`、`r06_validation.py`、`expanded_coverage_v5.py` 的 `flush_cells`/`run_pending` | `flush_cells` 逐字相同，但 `run_pending` 的 flush 间隔与任务元组形状不同；合并需参数化并回归 `--merge-only` 路径。 |
| `scripts/acquire-figshare-bw25113.js` 与 `extract-figshare-bw25113.js` 的 `parseArguments`、`audit-data.js`/`acquire` 的通用 `digest` | 选项名、错误文案与算法（MD5/SHA256）不同；合并需参数化并补 CLI 测试，记录待后续。 |
| `scripts/coverage-gate.js`、`scripts/lib/release-utils.js`、`scripts/benchmarks/lib/cli.js` 三处 `optionValue` | 语义不同：`coverage-gate` 支持 `--name=value` 且缺值返回 `null`；`release-utils` 缺值抛 `requires a path.`；`cli.js` 支持 `--name=value` 与空格分隔且缺值抛 `requires a value.`。合并会改变 CLI 边界行为。 |
| `scripts/lib/xlsx-reader.js` 与 `src/app/research/xlsx-import.js` 的 `decodeXmlEntities` | Node 版对未知实体抛错，浏览器版返回原实体；跨构建层，合并会改变错误行为。 |
| `scripts/static/_headers` 的 CSP 哈希与 `sitemap.xml` 的 `lastmod` | 属于静态配置/行为修复（CSP 哈希不匹配、日期过期），不是死代码清理；需单独轮次验证浏览器与托管行为。 |
| `scripts/static/two-stage.html` 与 `two-stage-en.html` 的 R05/R06 标签 | 用户可见文案，且 R06 确实修改 adaptive-eb；保留。 |
| `scripts/build-cross-condition-panel.js` 的 `license: "CC-BY-4.0"` | 已写入提交数据集与 `checksums.json`；修改会破坏校验和契约，保留。 |
| `scripts/build-cross-condition-panel.js` 的 `--raw` 缺值处理 | 缺值时会向 `resolve` 传入 `undefined` 并抛 `TypeError`；属于错误处理增强而非清理，记录待后续。 |
| `scripts/coverage-gate.js:236` 的 632/650 历史注释 | 对应 `docs/coverage-report.md` 记录的历史 CI 运行，保留作为事故依据。 |
| `scripts/licence-deadline.js:3` 的 `(V4)` 标记 | 文档中无对应 V4 说明，疑似遗留版本标记；删除或改写需文档维护者确认，记录待后续。 |
| `scripts/benchmarks/validate-bw25113-expanded.R` 的 `near` 长度不等警告与 pinned hashes | `near` 改动属于错误处理增强；pinned hashes/行数/参考数值是复现性锚点，保留。 |
| `scripts/benchmarks/lib/prediction-coverage.js` 的全部导出、`deposit-structure.js` 的 `quantile` | 库 API/测试面与不同分位数定义，保留。 |
| `validation/tests/` 既有测试中的 20 条 `pyflakes` 告警 | 红线要求不改既有测试断言；未使用导入清理不影响断言，但为保持既有测试文件零改动，本轮不处理。 |
| `scripts/benchmarks/validate-bw25113-expanded.js` 的 `runExpandedBenchmark` 导出移除 | 仓库内无导入方，运行行为不变；但属于模块导出面变化，初稿曾建议保留。本轮按“未使用导出清理”移除，若需保持外部 API 可恢复 `export`。 |
| `validation/datasets/reference.py` 的 `REFERENCE_EXAMPLE` 指向 6.2.0 示例 | 6.2.0 为字节冻结历史示例集合；切换会改变输出 `source` 与 `artifactVersion` 并需重生成 `results/identifiability.json`。 |
| `validation/tools/build_foerster_dataset.py` 的 `checksums.json` 中 `files=len(rows)` | 已知元数据问题，已记录于 R07/R08 文档；修改会破坏 Foerster v1 校验和契约。 |
| `validation/research_replication/r07_evidence.py` 的 `n_improved_gt_1e6` 与 `n_improved_gt_1e-6` 双键 | 兼容旧证据与既有测试断言；`paper_number_check.py` 按新键优先旧键回退读取。 |
| `validation/research_replication/r06_validation.py` 的 `profile_f_critical_value(_m)` 签名 | `_m` 供 `DataFrame.map` 接口保留；`test_r06_optimization.py` 直接调用。 |
| `validation/research_replication/r05_validation.py` 的 `_dl_denominator(c, y, w, z)` 4 参数签名 | `y` 未使用但 `test_r08_optimization.py` 以 4 个位置参数调用；删参数会破坏测试。 |
| `validation/research_replication/r07_tobit_lod.py` 的 `trial(task, include_hc3=False)` 签名 | 同时支持 task 元组与关键字参数；`test_r09_optimization.py` 与 `_tasks` 5 元组协议依赖。 |
| `validation/research_replication/r07_wild_hc2_diagnostic.py` 的 `rng0.spawn(2)[0]` 共用子流 | 改动会改变已归档的 `r07_wild_hc2_diagnostic` 结果，不建议在清理批次修改。 |
| `validation/research_replication/r07_box_relaxation.py` 的 `_box` 临时替换全局 `L`/`H` | 实验语义与 `test_r08_optimization.py` 的恢复断言依赖，保留。 |
| `validation/accuracy/k_shot_prediction.py` 的 `hessian(objective, point)` 从 3 参数改为 2 参数 | 移除未使用的 `sse` 参数；仓库内无其他调用方，新增测试直接调用。 |
| `validation/models/two_stage_regoes.py` 的 `_f_cdf` | R19 fuzz 测试 `validation/tests/test_r19_engine_fuzz.py` 直接导入；rebase 到 `r26-test-speed` 后恢复，避免改测试。 |
| `validation/tools/xlsx_table.py` 的 `rows_as_dicts` | R24 `test_r24_tools.py::test_xlsx_table_reader` 直接调用；恢复。 |
| `validation/accuracy/sigma_audit.py` 的 `DATASETS` 与本地 `load_curves` | R24/R32 测试 monkeypatch `sa.DATASETS`；恢复本地实现。 |
| `validation/research_replication/paper_validation_sim.py` 的 `_simulate_custom(..., n_reps)` | R24 测试传 5 个位置参数；恢复 `n_reps` 参数。 |
| `validation/research_replication/r07_wild_bootstrap.py` 的 `_boot_f(..., sse_hat, rng)` | R24 测试 monkeypatch lambda 期望 6 参数；恢复 `sse_hat`。 |
| `validation/research_replication/expanded_coverage_v5.py` 的 `trial`/`run_pending` 5 元组任务 | R24 测试传 5 元组；恢复 `replicates` 字段。 |
| `validation/research_replication/r07_wild_hc2_diagnostic.py` 的 `boot(..., sse, rng, kind)` | R24 测试传 7 参数；恢复 `sse`。 |
| `scripts/lib/xlsx-reader.js` 的 `columnNameToNumber`、`decodeXmlEntities` 导出 | R11 `r11-scripts-contract.test.js` 直接导入；恢复导出。 |
| `scripts/benchmarks/deposit-structure.js` 的本地 `sha256` | R11/R14 fixture 只复制 `deposit-structure.js` 与 `xlsx-import.js`，从 `release-utils.js` 导入会 `ERR_MODULE_NOT_FOUND`；恢复本地实现。 |
| `scripts/benchmarks/lib/cli.js` 的 `optionValueFor` 支持 `--name=value` | R14 `benchmarkEqualsCases` 要求 `--replicates=1` 等内联选项被解析并校验；恢复内联解析。 |
| `validation/research_replication/r07_wild_hc2_diagnostic.py` 的 `boot(c, y, w, z, sse, rng, kind)` 保留 `sse` 参数 | R24 测试传 7 个位置参数；恢复 `sse` 参数（未使用但保留签名）。 |
| `scripts/` 下 12 处未使用导出移除（见 §2.1） | 仓库内无导入方；属模块导出面变化，若外部调用方需要可恢复 `export`。`xlsx-reader.js` 的 2 处导出已因 R11 测试恢复。 |
| `validation/datasets/figshare-ecoli-bw25113-defined-media-v1/figshare-ecoli-bw25113-defined-media-v1.json` 的 metadata description 仍写 “Six replicate microplate curves per medium” | 已提交数据集与 `checksums.json` 契约；修改会破坏校验和，保留。 |
| `docs/archive/rounds/R08-optimization.md` 中 `r07_tobit.py` 单位错误表述 | 历史报告不重写；在本文档 §3.4 记录更正。 |

## 六、验证结果

验证环境：macOS arm64，Node 20.19.0（便携版），Python 3.12（`/opt/anaconda3/bin/python3.12`），2026-12-25（JST）。重测试按 crew 规则在 load < 30 后用 `lockf /tmp/ecolab-heavy.lock` 串行执行。

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 版本契约 | `npm run check:version` | 通过：应用 6.2.1 一致；Analysis 2.2.0；core 2.0.0；model 1.0.0。 |
| JS 语法 | `npm run check:syntax` | 通过：227 个 JavaScript 文件。 |
| Python 静态检查 | `/opt/anaconda3/bin/pyflakes validation` | 20 条告警，全部在既有测试文件；非测试文件 0 条。 |
| 新增 Python 测试 | `pytest validation/tests/test_r28_optimization.py -q` | 11 passed。 |
| 新增 JS 测试 | `node --test scripts/benchmarks/tests/cli.test.js` | 4 passed。 |
| 相关既有 Python 测试 | `pytest validation/tests/test_r06_optimization.py validation/tests/test_r08_optimization.py validation/tests/test_r09_optimization.py -q` | 54 passed。 |
| 全量 Python 测试 | `lockf -t 7200 /tmp/ecolab-heavy.lock /opt/anaconda3/bin/python3.12 -m pytest validation -q` | **272 passed**（196.72s；main 基线 261，新增 11）。 |
| 全量 JS 测试 | `lockf -t 3600 /tmp/ecolab-heavy.lock npm test` | **983 passed + 2 skipped，0 failed**（985 tests；main 基线 979 passed + 2 skipped，新增 4）。 |
| 核心构建 | `npm run build:core` | 通过：Scientific core 6.2.1 built successfully。 |
| Web 构建 | `npm run build:web` | 通过：Browser application built successfully。 |
| 发布审计 | `npm run audit:release` | 通过：Release audit passed for application 6.2.1；scientific replay matched；preset SHA-256 `20691aa1…`；scientific SHA-256 `0d246a8d…`（与 main 基线一致）；Markdown files checked 91；core 7.32 MiB；web 7.89 MiB。 |
| 空白检查 | `git diff --check` | 通过。 |
| 红线目录 | `git diff --name-only cbd94d2 -- src data paper index.html schemas` | 0 个文件。 |

说明：首次全量 `npm test` 因本文档初稿引用 `0.002475` 未带更正标记触发 `claims-ledger.test.js` 的 superseded-number 告警（1 failed）；已在 §3.4 补“勘误（2026-12-25）”标记后重跑，全量通过。日志保存在 `~/.capy/work/r28/after-pytest.log`、`after-npm-test2.log`、`after-build-core.log`、`after-build-web.log`、`after-audit-release.log`。

rebase 到 `origin/r26-test-speed`（`09b5883`）后复跑 `pytest validation -q`：**362 passed**（71.85 s）。首次收集因 `validation/tests/test_r19_engine_fuzz.py` 导入 `_f_cdf` 失败；已恢复 `validation/models/two_stage_regoes.py` 的 `_f_cdf`（不改测试）后通过。按 Captain 指示，rebase 后只跑 pytest，不重跑 `npm test` 与 `audit:release`（CI 会跑）。日志保存在 `~/.capy/work/r28/after-rebase-pytest2.log`。

PR #5（R21，堆叠在 `r28-cleanup` 上）CI 在 Linux 失败 7 项，均为 R24/R32 已合并测试依赖的 API 被移除或签名变化。已恢复 `rows_as_dicts`、`sigma_audit.DATASETS`/`load_curves`、`_simulate_custom(..., n_reps)`、`boot(..., sse, ...)`、`_boot_f(..., sse_hat, ...)`、`expanded_coverage_v5` 5 元组任务（不改测试）。恢复后：本分支 `pytest validation -q` **362 passed**（72.39 s）；临时运行 R24/R32 测试 **196 passed**；在 PR #5 merge（`de09008`）上应用同一补丁后 `pytest validation -q` **582 passed**（74.13 s）。日志：`~/.capy/work/r28/after-api-restore-pytest.log`、`r24-r32-tests.log`、`pr5-merge-pytest.log`。

PR #5 coverage job 在 Linux 失败 5 项后，恢复 R11/R14 兼容：`xlsx-reader.js` 导出 `columnNameToNumber`/`decodeXmlEntities`、`deposit-structure.js` 本地 `sha256`、`lib/cli.js` 的 `optionValueFor` 支持 `--name=value`。在 PR #5 merge（`5f27e57`）临时 worktree 上应用修复后运行 `node --test scripts/tests/r11-scripts-contract.test.js scripts/tests/r14-script-fixes.test.js scripts/benchmarks/tests/r11-benchmarks.test.js`：**41 passed / 1 failed**；唯一失败为 `check-version` 测试期望 6.2.1 而 R21 将应用版本升到 6.2.2（与 R28 无关）；R28 相关的 `xlsx-reader`、`deposit-structure`、`benchmark scripts: --name=value` 测试全部通过。日志：`~/.capy/work/r28/r11-r14-node-tests.log`。

---

## 七、前后基准对比

| 指标 | 改动前（main @ cbd94d2） | 改动后（r28-cleanup） |
| --- | --- | --- |
| `scripts/` 非测试 JS 行数 | 9,293 | 9,229（含新增 `lib/cli.js` 9 行） |
| `validation/` 非测试 Python 行数 | 22,456 | 22,306 |
| `pyflakes validation` 总告警 | 57 | 20（全部在既有测试文件） |
| `pyflakes validation` 非测试告警 | 37 | **0** |
| JS 未使用导出（仓库内无导入方） | 14 | **0**（移除 12，恢复 2 处供 R11 测试导入） |
| `optionValue` 实现份数 | 7 | **1**（`scripts/benchmarks/lib/cli.js`） |
| `sha256` 本地实现（deposit/extract） | 2 | **1**（`deposit-structure.js` 保留本地实现；`extract-figshare-bw25113.js` 用 `release-utils.js`） |
| `excludeTests`/`assertMissing` 实现份数 | 2 | **1**（`release-utils.js`） |
| Python 重复实现合并 | 0 | **6 组**（`linear_fit`、`invert`、`_fcrit`、`_dl_denominator`、`role_arrays`、`experimental_design` 重复赋值；`load_curves` 合并已撤回） |
| 新增测试 | 0 | **15**（Python 11 + JS 4） |
| `npm test`（Node 20.19.0） | 979 passed + 2 skipped | **983 passed + 2 skipped**（0 failed） |
| `pytest validation -q` | 261 passed | **272 passed** |
| `npm run check:version` | 通过 | **通过** |
| `npm run audit:release` | 通过（scientific SHA-256 `0d246a8d…`） | **通过**（scientific SHA-256 `0d246a8d…` 不变） |

注：rebase 到 `origin/r26-test-speed` 后，栈内新增 R10/R13/R19 等测试，`pytest validation -q` 为 362 passed；见 §六。

---

## 八、红线核对

- 应用版本保持 `6.2.1`；验证程序保持 `1.7.0`。
- `src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动（`git diff --name-only` 核对）。
- 既有测试断言零改动；`scripts/benchmarks/tests/time-weighted-band.test.js` 仅修改文件头注释。
- 未引入新功能；已 push 到 `origin/r28-cleanup`（未合并、未开 PR）；本地提交见 `00-账本/R28-结果.md` §六。
- 未修改论文结论数值；未修改 Foerster v1 数据集与校验和。

---

## 九、复现命令

```sh
cd /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r28
export PATH="/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH"
npm run check:version
npm run check:syntax
/opt/anaconda3/bin/pyflakes validation
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r28_optimization.py -q
node --test scripts/benchmarks/tests/cli.test.js
# 重测试（设备负载 > 30 时等待；用 lockf 串行）
lockf -t 1800 /tmp/ecolab-heavy.lock npm test
lockf -t 1800 /tmp/ecolab-heavy.lock /opt/anaconda3/bin/python3.12 -m pytest validation -q
npm run build:core && npm run build:web && npm run audit:release
```

---

## 十、交付物

- `docs/archive/rounds/R28-optimization.md`（本文档）
- `validation/tests/test_r28_optimization.py`（11 项）
- `scripts/benchmarks/tests/cli.test.js`（4 项）
- `scripts/benchmarks/lib/cli.js`（共享 `optionValueFor`）
- `00-账本/R28-立项.md`、`00-账本/R28-结果.md`
- `reports/jam_01MAP44G347NHTZYXWW9BTD6XA.md`
