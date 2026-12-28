# R11：测试强度与代码覆盖率（只新增测试，不改实现）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.8.0`（R10；R13、R19 保持；本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r11`（分支 `r11-tests`，基于 `main @ f6237fd505b021c11bf4ddc3f88b8f8699917e0e`，R13 合并后已 rebase）
输入：`docs/coverage-report.md`、`data/derived/coverage-baseline.json`、`scripts/coverage-gate.js`、`00-账本/覆盖率审计-2026-12-25.md`、R11 调研（`~/.capy/work/r11/A-coverage.md`、`B-python-gaps.md`、`C-js-gaps.md`）。
范围：只新增测试文件（Python 4 个、JS 4 个，共 **138 项**），补 Python 验证引擎与 JS 脚本的边界/属性/回归测试；按 Captain 批准用既有 `--update-tests` 把 `data/derived/coverage-baseline.json` 的 `expectedTests` 977 → 1061（R13 合并后对齐；单独提交，只改该字段）；同步文档。
约束：不改 `src/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试文件与版本号；`data/` 仅 `coverage-baseline.json` 的 `expectedTests` 一个字段；不引入新依赖（本机无 hypothesis / fast-check / coverage / pytest-cov，属性测试用带种子随机循环）；不改论文结论数值。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A Python 验证引擎测试 | 新增 4 个文件 **69 项**：`test_r11_engine_properties.py`（23）、`test_r11_accuracy_properties.py`（21）、`test_r11_replication_scripts.py`（17）、`test_r11_regressions.py`（8）。覆盖 `validation/models/*` 退化/边界、`validation/accuracy/*`（此前 17 个模块 0 测试）、`validation/research_replication/*` 纯函数与小入口、R08 修复点相邻回归。 |
| B JS 脚本测试 | 新增 4 个文件 **69 项**：`scripts/tests/r11-benchmark-lib.test.js`（19）、`scripts/tests/r11-coverage-gate.test.js`（14）、`scripts/tests/r11-scripts-contract.test.js`（22）、`scripts/benchmarks/tests/r11-benchmarks.test.js`（14）。覆盖 `scripts/benchmarks/lib/*` 属性/边界、`scripts/benchmarks/*` 报告不变量与 CLI 错误分支、`scripts/coverage-gate.js` 规则与 CLI、`scripts/lib/release-utils.js` / `xlsx-reader.js`、`check-version.js` / `audit-release.js` / `clean-dist.js` / `check-syntax.js` / `licence-deadline.js` / `serve-static.js` / `claims-ledger.js` / `build-core.js`。 |
| C 覆盖率基线计数 | `data/derived/coverage-baseline.json` 的 `expectedTests` 977 → **1061**（R13 新增 11 项 + R11 新增 69 项；R19 不改 JS；`--update-tests`，单独提交，只改该字段）；`unloadedFiles` 与覆盖率数字未改。 |
| 测试计数 | Node 20.19.0 `npm test`：**1059 passed / 0 failed / 2 skipped**（1061 tests，240.98 s，R13 合并后 rebase；基线 990 passed + 2 skipped / 992 tests）；Python `pytest validation -q`：**420 passed**（R10 290 + R19 52 + R13 9 + R11 新增 69，80.88 s）。 |
| 覆盖率（Node） | 基线（`coverage-baseline.json`）：overall 行 94.39% / 分支 88.12% / 函数 95.75%，`branchesHit 10432/11838`。本轮全量 `test:coverage:lcov`（Node 20.19.0，并发 4，1061 tests / 1059 pass / 0 fail / 2 skipped，467.83 s）实测：overall 行 **93.67%** / 分支 **88.78%** / 函数 **95.67%**，`branchesHit 10806/12171`（**+374 hits**，分支 **+0.66pp**）；runner `all files` 行 **93.07%** / 分支 **88.87%** / 函数 **95.32%**（R09 前同树 CI runner all files 91.81 / 87.88 / 94.61，PR #1 run 51638380516）。行/函数百分比略降是分母增长（新计入 `claims-ledger.js` 391 行、`deposit-structure.js` 480 行、新测试文件 1055 行）；排除这 3 个新文件后行 94.50%（+0.11pp）、分支 88.68%（+0.56pp）。`scripts/benchmarks` 分支 86.86% → **92.23%**（1018 → 1330 hits）；`scripts/lib/xlsx-reader.js` 行 11.68% → **97.32%**、`release-utils.js` 分支 67.74% → **98.21%**、`coverage-gate.js` 分支 68.06% → **79.90%**（R13 加固后重测）。 |
| 覆盖率（Python） | **R10 代码口径（R13 合并后未重测，见 §7.3 注）**：改动前（18 个既有测试文件 / 218 项，`pycover.py`，R10 代码）：目标 55 文件 **2353/10867 = 21.65%**；`two_stage_regoes.py` 90.50%；`accuracy/*` 0.00%；`research_replication/*` 19.06%（顶层）。改动后（同 18 文件 + 4 个新文件 / 287 项，R10 代码）：目标 55 文件 **4923/10867 = 45.30%**（+23.65pp）；`two_stage_regoes.py` **91.19%**（1584/1737）；`accuracy/*` **36.96%**（1669/4516）；`research_replication/*` **42.31%**（1618/3824，顶层）；`archive/*` 6.58% 不变。分母 10867 含 R09 新增 107 与 R10 在 `two_stage_regoes.py` 新增 508 个可执行行（R09 前为 10252）；R13 在 `two_stage_regoes.py` 新增 3 个可执行行（`tobit_slope` pinv 回退），R19 未改目标 55 文件；R13 合并后未重测。 |
| 契约 | `paper_number_check.py --root <R07 证据包 inspection>` 与 `--self-check` 通过；`check:version` 通过；`check:syntax` 通过（230 个 JS 文件）；`audit:release` 通过（scientific SHA-256 不变；Markdown 94 文件；写出 `dist/release-provenance.json`）；`src/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试零改动；应用 6.2.1、验证程序 1.8.0 不变。 |
| 发现但未修复（记录） | 测试探索与代码审阅发现 2 个 `scripts/coverage-gate.js` 真实缺陷与若干验证脚本边界问题（见 §五）；R13 已修复 `end_of_record`、`--allow-loss`/`--update-tests` 组合守卫、`parseTestSummary` 缺字段与 `coverage-gate.js` 的 `isMain`，R11 测试已按 R13 语义同步；其余按「只新增测试」约束不改实现，除 §五 明确标注的钉住用例（`profile_od_layer_scipy` 负 OD、benchmark 库非有限输入 documented risk）外不把缺陷写成应然断言，留待后续轮次修复。R19 文档 §四 另记录 75 项缺陷/输入校验缺口。 |

---

## 二、A Python 验证引擎测试（4 个新文件，69 项）

### A1 `validation/tests/test_r11_engine_properties.py`（23 项）

覆盖 `validation/models/two_stage_regoes.py`、`profile.py`、`observation.py`、`regoes_logistic.py`、`growth_curves.py`、`curve_meta.py`、`registry.py` 的退化/边界/属性分支：

- 引擎：`predict` 在 zMIC 精确零点与仅 zMIC 平移的尺度不变性；`tobit_slope` 全删失（`unbounded`）与常数 y 零方差；`_is_left_censored` 行级 flag 优先级与非法 flag；`_trigamma_inverse` 往返与 `_f_ppf` 的 `df2=inf` 极限；`fit_f_dist` n<3 与 `fit_f_dist_robustly` n=3 回退；`_winsorized_moments` 对解析 log-F 矩；`_algebraic_starts` 退化输入与 `fit_two_stage(starts=[])`；`profile_f_statistics` `sse_best=0` 除零保护；`_covariance` 秩亏与 `_heterogeneity` 极小 SSE；`_variance_trend` <5 正浓度与 `_stage_one_summary([])`；`_diagnostics` 全零响应 `r_squared is None`；`analyze` 非法 method/censoring 报错文本；`analyze` 合成精确边界 `EXACT_FIT` + `box_constrained={'psiMax':'upper','kappa':'upper'}`。
- 剖面/观测：`profile_parameter` 的 `ASSESSED`/`NOT_IDENTIFIABLE`/`NOT_ASSESSED`、边界 MLE `openLower/openUpper`、`refine=False`、极窄阈值；`profile_grid` 夹取/等界/3 点；`gaussian_profile_nll`/`calibrated_threshold`/`bartlett_threshold` 短输入与非法输入；`profile_od_layer` 四个 active constraint 边界（全 x=0、单点、常数 x、全 y=0）、非法输入、`profile_od_layer_scipy` 负 OD 分歧、`latent_fraction` 下界与超 K 拒绝、`as_dict`。
- 生长/元分析：`growth_curves` 标量/空时间/非法参数/未知模型/空 MSE；`regoes_logistic` 负浓度、负时长、超 K、溢出、`Segment` 非法、`simulate_piecewise` 空段/早于起点/空 times/`drug=None`、`no_drug_growth_curve([])`；`curve_meta` k=1 DL/REML、REML ceiling、None/NaN 过滤、全无效、k=2、空 pool、奇异信息矩阵；`registry` 未知 drug/record 错误消息与自定义 `registry_dir`。

### A2 `validation/tests/test_r11_accuracy_properties.py`（21 项）

`validation/accuracy/*` 17 个模块此前 **0 测试**；本轮覆盖全部 17 个模块的纯函数（小输入、固定种子）：

- `inventory_rounds.condition_of` 优先级；`od_range_check.quantile` 边界；`peak_decline` 曲线/汇总/分带；`ridge_profile.sse_at` 真值零 SSE；`n0_information` fraction/model_od/sse/jacobian/invert/information 缩放/analyse；`n0_information_v2.mean_curve_for`；`builtin_generalisation` 曲线编号/最近秩与线性分位/均值曲线/score；`k_shot_prediction` logistic/gompertz 极限、Nelder–Mead/Hessian/Cholesky/特征值、identifiability 缩放不变、select first/spread、rmse、完美 logistic 拟合；`hierarchical_few_curve` 线性代数/标准化往返/分位；`partial_pooling_n0` penalty/_sd/rmse/half_split/mean_of；`shared_n0` latent_fraction/linear_fit/golden_section/fit_curve 缓存/profile/区间/残差；`sigma_audit` lag_window/read_noise/lag_timepoints/cross_curve_sd/bootstrap_median 种子复现；`smoothing_vs_shape` kernel_predict/choose_bandwidth/summarise；`shape_models` 五种形式极限/未知形式/starts/完美拟合/union_times/mean_curve/pooled_rmse/sanitize；`bridging_correction` is_reliable/condition_level/leave_one_out/direction_consistency/evaluate/verdict/decompose；`composition_parameter_model` log10_features/solve/FoldStats/ridge/best_split/build_tree/gbdt/folds/nn_distance。

### A3 `validation/tests/test_r11_replication_scripts.py`（17 项）

覆盖 `validation/research_replication/*` 中可导入且不依赖外部数据/重计算的函数与小入口（重函数按需 monkeypatch 缩小规模）：

- `r06_real_data` `_clean`/`paper_stage_rows`/`groups_from_table`/`python_stage1`/`naive_stage_one`；`r07_evidence` `_log_width`/`_weights_for`/`width_trial`（OLS-only）；`r07_wild_hc2_diagnostic.boot`（Rademacher/Mammen HC2，种子复现）；`r07_pd_extra_check` sha256/parse_timekill/fit_timekill（stub `_analyze_groups`）；`foerster_raw_check` read_txt/cfu/ols_slope/slopes_for_file；`real_stage1_sensitivity` window_stats/select_window/screen/shrinkage/summarise/load_curves；`recovery` model_jac 有限差分/estimate；`run_validation` predict/fit；`software_benchmark.independent_fit`；`paper_validation_sim` `_simulate_custom`（design/biphasic/lod_tobit）/cell_path/_existing_reps/_append/trial（OLS-only）；`expanded_coverage_v5.weights_for` 7 方法；`expanded_recovery.run_cell`/`summarize_paper_sim.summarise`/`paper_tables.paired_joint`；`interval_check` stats/weight/fit/profile 与 `formal_coverage` 常量/trial；`r07_wild_bootstrap._boot_f` 完美拟合 `None` 与噪声有限值。

### A4 `validation/tests/test_r11_regressions.py`（8 项）

跨模块回归与错误路径：`_box` 嵌套与异常恢复；`_Profile` 失败缓存与 `_find_endpoint` inf 跳变二分；`_profile_intervals` `extra_thresholds` 两个分支；`paper_number_check` `_bools`/`_archive_layout`/`_require`/`_check`；`batch_resume` atomic_csv/tasks_for/merge（含不完整运行拒绝）；`independent_recompute` 错误与边界路径；`r05_validation`/`r06_validation` `simulate` 各 regime、`cell_path`、`flush_cells`（保留 buffer 语义）；`convert_timekill` 错误路径与空 summary。

---

## 三、B JS 脚本测试（4 个新文件，69 项）

### B1 `scripts/tests/r11-benchmark-lib.test.js`（19 项）

- `scripts/benchmarks/lib/csv.js`：空串/全空行/引号内换行与逗号/尾逗号/CR/字段中间引号。
- `scripts/benchmarks/lib/time-weighted-band.js`：`weightsFor` 入参校验、两点精确权重与反转对称、200 条带种子随机曲线的仿射不变性/上下界/反转、非有限输入当前行为（记录风险）。
- `scripts/benchmarks/lib/prediction-coverage.js`：`gaussian` Box–Muller 闭式、`ar1Residuals` phi=0/count=1/校验、`wilsonInterval` 对称/z=0/非法输入、`requiredCalibrationUnits`/`requiredTrainingCurves` 最小性与 null 路径、`conformalOrderStatistic` 网格性质与报错、`betaReference` 对称/方差恒等式/Infinity 风险、`sortedQuantile` 单元素/NaN/单调性、`simulateCoverage` 校验/半径单调/最大残差与半径无关/count=1、`simulateCalibrationStudy` 校验/空 futureScale 等价/汇总不变量、`sampleStandardDeviation` 过滤与空数组。

### B2 `scripts/tests/r11-coverage-gate.test.js`（14 项）

`parseLcov` 重复记录不求和/`end_of_record` 合并与未知标签、`directoryOf` 反斜杠与边界、`aggregate` 未跟踪/空输入、`parseTestSummary` spec/TAP 混合与缺 `fail`/`cancelled` 返回 `null`；CLI：report-only 无基线、`--update` schema 1.1.0、`--update`/`--update-tests` 分离与缺基线、`--allow-loss` 缺基线/负数拒绝、`--allow-loss=0` 无损失拒绝（exit 2，stderr `no branch hits were lost`）、删除文件计全损并追加 allowance（含 `directories: []`、保留 `expectedTests`）、`--allow-loss` 与 `--update-tests` 组合拒绝、`--report-only` 与写基线互斥、`--update-tests` 下调需 `--allow-lower-tests --reason`、参数校验与坏输入退出 2、`new-directory`/`zero-coverage-file`/`new-unloaded-file`、信息性 percent/overall floor 与 contributors、`infrastructure-failure` 优先与 fail-only `--update-tests` 拒绝。所有 CLI 用例使用 `mkdtemp` 临时 baseline/lcov/report，不触碰 `data/derived/coverage-baseline.json`。

### B3 `scripts/tests/r11-scripts-contract.test.js`（22 项）

`scripts/lib/release-utils.js`（`resolveDirectoryOption`/`resolveFileOption`/`assertKnownOptions`/`listFiles`/`fileInventory`/`sha256`/`slashPath`/`formatBytes`）；`scripts/lib/xlsx-reader.js`（列名映射、XML 实体、`openXlsx` 工作表/单元格/公式/缓存、`worksheetRecords` 表头/重复/空行、ZIP 容器校验、路径安全与关系校验、单元格/XML 校验错误）；`check-version.js` 5 条错误路径；`audit-release.js` CLI 错误与假树版本不一致；`clean-dist.js` 符号链接替换；`check-syntax.js` 夹具树合法/非法；`licence-deadline.js` 边界/阈值/CLI 守卫；`serve-static.js` MIME/query/`%20`/无 index/HEAD 404；`generate-example-research.js` 目录目标与空白/`--` 值；`claims-ledger.js` 失败分支与 `--write`；`build-core.js` 版本与 `--out-dir` 守卫。

### B4 `scripts/benchmarks/tests/r11-benchmarks.test.js`（14 项）

`validate-bw25113-expanded.js` 的 `selectEvenlySpaced`/`splitCurveLabels`/`selectEligibleConditionCohorts`/`growthComparisonOptions` 与 CLI `--help`/未知参数/缺值；7 个 benchmark 脚本的数值选项校验、缺值/未知选项/额外选项（含 `external-model-test.js` 快速失败分支，不 import 它）；`time-weighted-band`、`prediction-band-coverage`、`conformal-cross-condition`、`conformal-round-aware`/`round-transfer`、`conformal-selection-transfer`/`marginal-coverage` 报告不变量（sha256、阈值、区间、分位数、设置、解释字段）；`deposit-structure.js` 合成 XLSX 夹具覆盖 `computeStructure` 全部逻辑与 CLI `--check` 漂移检测。每个脚本最小预算只跑一次并缓存，全部输出到临时目录。

---

## 四、C 覆盖率基线计数对齐（Captain 批准）

- R09 前 main（`1221907`）的 CI run `51646160910` 报 `tests-exceed-expected`（981 vs 基线 977）；R13 合并后 main 实际 992 tests（R10 981 + R13 11），本轮新增 69 项 JS 测试后实际 1061 tests。
- 用既有工具单独提交：`node scripts/coverage-gate.js --tests-report coverage-report.txt --update-tests` → `data/derived/coverage-baseline.json` 的 `expectedTests` **977 → 1061**（R13 合并后对齐；R13 新增 11 项 + R11 新增 69 项），只改该字段（`git diff` 核对），不改 `unloadedFiles`、不改任何覆盖率数字、不改 `data/raw` 或 `validation/datasets`。
- 已知 `new-unloaded-file` ×2（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）仍在：前者顶层执行、后者顶层 DOM 依赖；本轮不通过改 `src/` 或白名单消除，如实记录为 report-only failure。

---

## 五、发现但未修复的缺陷（记录，不在本轮改实现）

测试探索与代码审阅发现的真实缺陷；按「只新增测试、不改实现」约束，除下方明确标注的钉住用例外，测试不把缺陷写成应然断言，留待后续轮次修复：

1. **`scripts/coverage-gate.js:110` `end_of_record` 标签解析错误（R13 已修复）**：`line.slice(0, line.indexOf(":"))` 对无冒号的 `end_of_record` 得到 `"end_of_recor"`，`case "end_of_record"` 永不匹配 → 重复记录不会按 `Math.max` 合并（最后一条覆盖），`end_of_record` 之后的行仍改写上一条记录。现有 `coverage-gate.test.js` 因第二条更大而碰巧通过；R11 新增的重复记录用例同样因第三条最大而无法区分修复前后。R13 已修复（见 `docs/archive/rounds/R13-optimization.md` §四），`scripts/tests/r13-gate-hardening.test.js` 覆盖双向 max；R11 的重复记录用例仍通过。
2. **`scripts/coverage-gate.js:325–375` `--allow-loss` 与 `--update-tests` 组合守卫不可达（R13 已修复）**：`if (updateTests)` 分支所有路径都 `return`，组合守卫在其后；`--allow-loss=8 --reason x --update-tests` + 基线 + 完整 report 会退出 0 并把 `expectedTests` 写回（静默忽略 `--allow-loss`）。R11 测试未组合调用该路径，未把缺陷写成应然断言。R13 已将组合守卫移到所有分支之前，`scripts/tests/r13-gate-hardening.test.js` 覆盖组合拒绝。
3. **`scripts/lib/xlsx-reader.js:406` `worksheetRecords` 缺失单元格判空**：`cell?.value !== null && cell?.value !== ""` 对缺失单元格（`undefined`）为真，导致「表头列有缺失单元格、其余现有单元格全空」的行仍被当作非空记录输出。建议先归一化 `const value = cell?.value ?? null;`。
4. **`isMain` 判断（R13 已修复 `scripts/coverage-gate.js`；其余 3 个脚本未修）**：`scripts/licence-deadline.js:124`、`scripts/benchmarks/claims-ledger.js:387`、`scripts/benchmarks/deposit-structure.js` 直接比较 `process.argv[1] === fileURLToPath(import.meta.url)`，未做 realpath；macOS 经 `/tmp` 或 `/var` 符号链接绝对路径调用时静默不执行（退出 0、无输出）。`scripts/coverage-gate.js` 已由 R13 改为 `realpathSync` 的 `isMainModule()`；其余 3 个脚本建议比较前 `realpathSync`。
5. **`scripts/benchmarks/*.js` 数值选项等号形式被静默忽略**：`--replicates=20` 等被 `assertKnownOptions` 接受但本地 `optionValue` 只认空格形式，回退默认值（2000/20000 等）。新测试一律用空格形式。
6. **`scripts/benchmarks/lib/prediction-coverage.js` 非有限输入**：`weightsFor([0, NaN])` 静默落到 epsilon 下限、`weightsFor([0, Infinity])` 返回 NaN、`ar1Residuals(rng, 0, ...)` 返回长度 1、`simulateCoverage({phi: -1})` 按 IID 处理、`betaReference(Infinity, 1)` 返回 NaN；`scripts/serve-static.js` 的 `safePath` 只做词法校验（root 内符号链接可指向 root 外）。测试只钉住当前行为并标注风险（修复时需同步更新 `scripts/tests/r11-benchmark-lib.test.js` 的对应断言），未断言漏洞为正确。
7. **Python 验证脚本边界**：`validation/accuracy/k_shot_prediction.py:341` `select(..., "spread")` 用字符串 id 与整数下标集合比较，`test` 恒等于全部 `unit_ids`（训练曲线留在测试集）；`validation/models/profile.py` `latent_fractions_at` 大 t 溢出 nan（R10 已修复为饱和极限）；`regoes_logistic.advance_population_log_odds` 负时长不校验；`simulate_piecewise` 未排序 `sample_times` 不报错；`no_drug_growth_curve` 大 t `OverflowError`；`growth_curves.maximum_od_slope` 未知模型静默；`fit_direct_od([])` 除零；`profile_grid` 等界报错晦涩；`fit_latent_growth([], ...)` TypeError；`_analyze_groups([])` 除零；`_heterogeneity(sse=0)` 崩溃；`ridge_profile.profile` 完美曲线除零；`select(..., k=0, "spread")` 除零；`partial_pooling_n0._sd` 单值除零；`builtin_generalisation.percentile_nearest_rank([])` IndexError；`observation.profile_od_layer_scipy` 不校验负 OD；`r06_real_data.paper_stage_rows` 多条 h=0 不折叠；`formal_coverage.trial` 返回 `numpy.bool_`。除 `profile_od_layer_scipy` 负 OD 用例记录当前返回（`baseline_od=0.0`、`active_constraint="baselineOd_lower_bound"`）外，测试未把上述崩溃/错误行为写成应然断言；修复负 OD 校验时需同步更新 `validation/tests/test_r11_engine_properties.py` 的该断言。R19 文档 §四 另记录 75 项缺陷/输入校验缺口（A1–A12 在 R10 已修；B1–B63 在 main 复现；B5/B7/B10/B11–B14/B16 与本节重叠）。

---

## 六、测试与验收

- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`）：`npm test` → **1059 pass / 0 fail / 2 skipped**（1061 tests，240.98 s，R13 合并后 rebase；基线 990 pass + 2 skipped / 992 tests）；新增 4 个 JS 测试文件单独运行 **69 pass / 0 fail**（6.17 s）；`npm run check:version` 通过；`npm run check:syntax` 通过（230 个 JS 文件）；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 不变，Markdown 94 文件，见 §七）。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：`pytest validation -q` → **420 passed**（R10 290 + R19 52 + R13 9 + R11 新增 69；80.88 s，R13 合并后 rebase）；新增 4 个 Python 测试文件单独运行 **69 passed**（3.72 s，R13 合并后 rebase；其中 `test_r11_regressions.py` 的 `_Profile` 重试与 `_find_endpoint` 非有限回退断言已按 R10 语义更新）。
- **论文数值门禁**：`python validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）；`--self-check` → 通过。
- **红线核对**：`git diff --name-only f6237fd505b021c11bf4ddc3f88b8f8699917e0e..HEAD` 无 `src/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/` 改动；既有测试文件零改动；`data/` 仅 `data/derived/coverage-baseline.json` 的 `expectedTests`（单独提交）；应用版本 6.2.1、验证程序 1.8.0 不变。

---

## 七、前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ f6237fd505b021c11bf4ddc3f88b8f8699917e0e，R13 合并后） | 改动后（r11-tests） | 说明 |
| --- | --- | --- | --- |
| `npm test`（Node 20.19.0） | 990 pass / 0 fail / 2 skipped（992 tests；R13 合并后） | **1059 pass / 0 fail / 2 skipped**（1061 tests，240.98 s，R13 合并后 rebase） | 新增 69 项 JS 测试；耗时差异主要来自设备负载 |
| `pytest validation -q` | 351 passed（R13 合并后：R10 290 + R19 52 + R13 9） | **420 passed**（80.88 s，R13 合并后 rebase） | 新增 69 项 Python 测试；耗时差异主要来自设备负载 |
| 新增测试文件 | 0 | 8（Python 4 + JS 4） | 138 项 |
| Node 覆盖率（`test:coverage:lcov` + `coverage:gate`） | 基线：overall 行 94.39 / 分支 88.12 / 95.75，`branchesHit 10432/11838`；R09 前 CI（run 51646160910）：93.44 / 88.16 / 95.54，`10577/11997` | **overall 行 93.67 / 分支 88.78 / 函数 95.67，`branchesHit 10806/12171`**（+374 hits，分支 +0.66pp）；runner `all files` 93.07 / 88.87 / 95.32（R09 前同树 CI runner all files 91.81 / 87.88 / 94.61，PR #1 run 51638380516） | 见 §七注；`coverage:gate --report-only` 无 `branches-hit-loss`，仅剩已知 `new-unloaded-file` ×2 |
| Python 行覆盖率（`pycover.py`，R10 代码口径） | 55 文件 2353/10867 = 21.65%；two_stage 90.50%；accuracy 0.00%；research_replication 19.06%（顶层） | 55 文件 **4923/10867 = 45.30%**；two_stage **91.19%**；accuracy **36.96%**；research_replication **42.31%**（顶层）；archive 6.58% | 同口径 18 个既有测试文件（218 项）+ 4 个新文件（287 项），R10 代码（pycover 235.6 s / 222.2 s）；R13 合并后未重测（见 §7.3 注）；分母 10867 含 R09 新增 107 与 R10 新增 508 个可执行行 |
| `paper_number_check.py` | 通过（exit 0） | 通过（exit 0） | 论文数值未改；`--self-check` 通过 |
| `check:version` | 通过 | 通过 | 应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0 |
| `audit:release` | 通过（scientific SHA-256 `0d246a8d…`） | 通过（scientific SHA-256 不变；Markdown 94 文件） | 见 §六 |
| `data/derived/coverage-baseline.json` | `expectedTests 977` | `expectedTests 1061` | 单独提交，只改该字段 |

### 7.1 Node 覆盖率逐目录（`coverage:gate --report-only`，after 运行）

| 目录 | 文件 | 行 % | 分支 % | 函数 % | `branchesHit / branchesFound` | 基线 `branchesHit` | 变化 |
| --- | ---: | ---: | ---: | ---: | --- | ---: | --- |
| `src/analysis` | 79 | 95.05 | 88.66 | 96.53 | 6334 / 7144 | 6302 | +32 |
| `src/app` | 32 | 98.53 | 95.52 | 94.59 | 960 / 1005 | 952 | +8 |
| `src/app/research` | 8 | 92.51 | 80.73 | 95.56 | 1144 / 1417 | 1126 | +18 |
| `src/app/workers` | 3 | 91.34 | 86.16 | 87.85 | 361 / 419 | 361 | 0 |
| `src/cli` | 18 | 97.14 | 93.95 | 96.55 | 450 / 479 | 449 | +1 |
| `src/model` | 9 | 81.00 | 85.00 | 87.88 | 102 / 120 | 102 | 0 |
| `src/registry` | 1 | 82.55 | 79.17 | 100.00 | 38 / 48 | 38 | 0 |
| `src/experiment` | 1 | 73.39 | 79.17 | 83.33 | 19 / 24 | 19 | 0 |
| `src` | 11 | 70.27 | 93.15 | 79.66 | 68 / 73 | 65 | +3 |
| `scripts/benchmarks` | 27 | 87.74 | 92.23 | 96.12 | 1330 / 1442 | 1018 | **+312** |
| **overall** | **189** | **93.67** | **88.78** | **95.67** | **10806 / 12171** | **10432** | **+374** |

- 门禁强制指标（目录级与文件级 `branchesHit` 不下降）：**0 个 `branches-hit-loss`**；`tests-exceed-expected` 警告消失（`expectedTests` 1061 = 实际 1061）；仅剩已知 `new-unloaded-file` ×2（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）。
- 基线 102 个生产文件：`branchesHit` 7857 → 8305（**+448**），无文件丢失命中；新增计入的 3 个文件为 `scripts/benchmarks/claims-ledger.js`（81/93）、`scripts/benchmarks/deposit-structure.js`（2/3）、`scripts/benchmarks/tests/r11-benchmarks.test.js`（139/141）。R13 的 `parseLcov` 修复（`end_of_record` 双向 max 合并）使 `src/app/research` 的 `branchesFound` 为 1417、`src/cli` 为 479、`overall` 为 12171；`coverage:gate --report-only` 无 `branches-hit-loss`、无 `suite-incomplete`，仅剩已知 `new-unloaded-file` ×2（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）。

### 7.2 JS 逐文件亮点（基线 → after）

| 文件 | 行 % | 分支 % | 函数 % | 说明 |
| --- | --- | --- | --- | --- |
| `scripts/benchmarks/lib/prediction-coverage.js` | 99.05 → **100.00** | 88.31 → **97.11**（168/173） | 100.00 | 属性/边界测试 |
| `scripts/benchmarks/lib/time-weighted-band.js` | 94.59 → **100.00** | 80.00 → **100.00**（16/16） | 100.00 | 仿射不变性/边界 |
| `scripts/lib/xlsx-reader.js` | 11.68 → **97.32** | 100.00 → 90.99（212/233） | 0.00 → **96.97** | 合成 XLSX 夹具覆盖全部导出与错误路径 |
| `scripts/lib/release-utils.js` | 96.23 → **100.00** | 67.74 → **98.21**（55/56） | 100.00 | 守卫/排序/格式边界 |
| `scripts/coverage-gate.js` | 87.67 → **97.52** | 68.06 → **79.90** | 83.87 → 82.93 | 解析/聚合/CLI 分支；R13 加固后重测 |
| `scripts/benchmarks/validate-bw25113-expanded.js` | 30.07 → **36.83** | 75.81 → **97.92**（94/96） | 55.00 → 60.00 | 纯函数边界与 CLI |
| `scripts/benchmarks/conformal-cross-condition.js` | 98.09 → 99.04 | 83.54 → **89.33** | 97.73 | 报告不变量/CLI |
| `scripts/benchmarks/conformal-marginal-coverage.js` | 99.38 → 99.38 | 88.73 → **91.39** | 100.00 | 报告不变量/CLI |
| `scripts/benchmarks/conformal-round-aware.js` | 98.79 → 98.79 | 82.67 → **87.32** | 100.00 | 报告不变量/CLI |
| `scripts/benchmarks/conformal-round-transfer.js` | 99.19 → 99.19 | 89.71 → **95.31** | 100.00 | 报告不变量/CLI |
| `scripts/benchmarks/conformal-selection-transfer.js` | 96.61 → 96.61 | 88.46 → **93.24** | 100.00 | 报告不变量/CLI |
| `scripts/benchmarks/prediction-band-coverage.js` | 97.56 → 97.56 | 77.27 → **85.00** | 100.00 | 报告不变量/CLI |
| `scripts/benchmarks/time-weighted-band.js` | 100.00 → 100.00 | 83.50 → **86.87** | 100.00 | 报告不变量/CLI |
| `scripts/audit-release.js` | 96.56 → 96.25 | 80.70 → 78.87 | 92.86 → 93.94 | CLI 错误/假树；R13 新增 `--provenance-out` 后重测 |
| `scripts/check-reproducible-build.js` | — → 72.36 | — → 73.68 | — → 75.00 | R13 新增 `--out` provenance 后重测 |
| `scripts/serve-static.js` | 81.60 → 81.60 | 85.71 → **86.49** | 88.89 | MIME/query/HEAD |
| `scripts/benchmarks/claims-ledger.js` | 77.75 | 87.10（81/93） | 96.23 | 夹具测试跑副本，仓库路径未加载 |
| `scripts/benchmarks/deposit-structure.js` | 13.96 | 66.67（2/3） | 11.11 | 合成夹具跑副本（同 clean-dist 限制） |
| `scripts/check-version.js` | 65.85 | 30.77 | 100.00 | 错误路径跑夹具副本 |

### 7.3 Python 行覆盖率（`pycover.py`，R10 代码：18 个既有测试文件 218 项 → 加 4 个新文件 287 项）

| 范围 | 文件数 | 改动前 | 改动后 | 变化 |
| --- | ---: | --- | --- | --- |
| `validation/models/two_stage_regoes.py` | 1 | 1572/1737 = 90.50% | **1584/1737 = 91.19%** | +0.69pp（R10 新增 508 个可执行行） |
| `validation/accuracy/*.py` | 17 | 0/4516 = 0.00% | **1669/4516 = 36.96%** | +36.96pp |
| `validation/research_replication/*.py`（顶层） | 32 | 729/3824 = 19.06% | **1618/3824 = 42.31%** | +23.25pp |
| `validation/research_replication/archive/*.py` | 5 | 52/790 = 6.58% | 52/790 = 6.58% | 0 |
| **目标合计** | **55** | **2353/10867 = 21.65%** | **4923/10867 = 45.30%** | **+23.65pp** |

> **覆盖率口径注**：Node 覆盖率以 `node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=4 --test-reporter=spec --test-reporter=lcov`（Node 20.19.0，安静时段单跑）实测为准：1061 tests / 1059 pass / 0 fail / 2 skipped，467.83 s，`coverage.lcov` 约 1.0 MB；`package.json` 的 `test:coverage:lcov` 默认并发 8 在本机共享负载下曾使 `release.test.js`、`kill-workflow.test.js`、`research-replay.test.js` 撞 600 s 预算（与 `docs/coverage-report.md` 记录一致），并发 4 安静时段完整通过。首次覆盖率运行因 `src/cli/tests/research-rejections.test.js` 的 1000 ms 拒绝耗时阈值在覆盖率插桩下偶发 1233 ms 失败（1 failed，`suite-incomplete`），重跑后 0 fail；该测试单独跑 5 pass。`coverage:gate` 的 `overall` 只统计 10 个受跟踪目录（`src/analysis`、`src/app`、`src/app/research`、`src/app/workers`、`src/cli`、`src/model`、`src/registry`、`src/experiment`、`src`、`scripts/benchmarks`），`scripts/lib/*`、`scripts/coverage-gate.js` 等不计入 `overall`，其提升体现在 runner 的 `all files` 与逐文件数字。R13 的 `parseLcov` 修复（`end_of_record` 双向 max 合并）使 `src/app/research` 的 `branchesFound` 为 1417、`src/cli` 为 479、`overall` 为 12171；`coverage:gate --report-only` 无 `branches-hit-loss`、无 `suite-incomplete`，仅剩已知 `new-unloaded-file` ×2。Python 行覆盖率用 `~/.capy/work/r11/pycover.py`（仅标准库 `sys.settrace`，可执行行由 `co_lines()` 推导），与 coverage.py 口径可能有 1–2 行差异；R10 合并后重测：改动前用 18 个既有测试文件（含 R09 8 项与 R10 29 项，共 218 项，pycover 235.6 s），改动后用同 18 文件 + 4 个新文件（287 项，pycover 222.2 s），均测于 R10 代码；R13 合并后未重测（Captain 指示收尾优先；R13 在 `two_stage_regoes.py` 新增 3 个可执行行并新增 9 项测试，R19 新增 52 项测试，其中 29 项 engine fuzz 直接覆盖 `two_stage_regoes.py`，实际覆盖率会高于本表）。R09 合并后（R09 代码、20 文件 / 250 项）的旧口径为 1774/10252 = 17.30% → 4376/10359 = 42.24%，因 R10 在 `two_stage_regoes.py` 新增 508 个可执行行而更新为上表。

---

## 八、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 新增测试（单独）
/opt/anaconda3/bin/python3.12 -m pytest \
  validation/tests/test_r11_engine_properties.py \
  validation/tests/test_r11_accuracy_properties.py \
  validation/tests/test_r11_replication_scripts.py \
  validation/tests/test_r11_regressions.py -q
node --test \
  scripts/tests/r11-benchmark-lib.test.js \
  scripts/tests/r11-coverage-gate.test.js \
  scripts/tests/r11-scripts-contract.test.js \
  scripts/benchmarks/tests/r11-benchmarks.test.js

# 全量
npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q

# 覆盖率（本机安静时段用并发 4；CI 用并发 2；package.json 默认并发 8 在共享负载下可能超时）
node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=4 \
  --test-reporter=spec --test-reporter-destination=coverage-report.txt \
  --test-reporter=lcov --test-reporter-destination=coverage.lcov
node scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt --report-only
/opt/anaconda3/bin/python3.12 ~/.capy/work/r11/pycover.py \
  --include validation/models/two_stage_regoes.py \
  --include validation/accuracy/ \
  --include validation/research_replication/ \
  -- /opt/anaconda3/bin/python3.12 -m pytest <22 个既有测试文件（含 R19 2 个与 R13 2 个）> -q

# 论文数值门禁与发布检查
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --self-check
npm run check:version
npm run check:syntax
npm run build:core && npm run build:web && npm run audit:release
```

---

## 九、交付物

- 源码树（分支 `r11-tests`，worktree `worktrees/r11`）：新增 8 个测试文件、`docs/archive/rounds/R11-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`data/derived/coverage-baseline.json`（仅 `expectedTests`）；R13 合并后提交 `ad80b55`（测试+文档，含 R13 语义测试适配与 R13/R19 文档同步）、`6d9d004`（`expectedTests` 1061，单独提交）、`22314f4`（R09 合并后文档同步）、`e7773bc`（R10 语义测试适配与文档同步）、R11: sync docs with R13 and R19 merges（HEAD），见 §十。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R11-立项.md`、`R11-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/<线程代码>.md`。
- 调研与基准日志：`~/.capy/work/r11/`（`A-coverage.md`、`B-python-gaps.md`、`C-js-gaps.md`、`pycover.py`、`after-npm-test.log`、`after-coverage.log`、`after-build-audit.log`、`py-coverage-after.json`、`r13-pytest.log`、`r13-npm-test.log`、`r13-coverage.log`、`r13-gate-report.log`、`r13-audit-release.log` 等）。

---

## 十、合并后 rebase 记录

### 10.1 R09 合并后 rebase（2026-12-25）

- **基线**：R09 合并后 `origin/main` = `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（PR #2 merge commit）；`git fetch origin main` 确认后执行 `git rebase origin/main`。
- **冲突文件（4 个）与解决**：
  - `docs/INDEX.md`：以 R09 版为基（77 份文档、编号 1–75 修正重复 24 与缺号 25），插入 R11 行 16，原 >=16 行号 +1（R09→17、R08→18、…、deviations→76）；R09 行改为「R09：…」状态「历史记录（R09 轮）」，R11 行「**R11 本轮**…」状态「现行」；顶部 77→78 份、版本行「验证程序 `1.7.0`（R09；R11 测试与覆盖率轮不改版本）」；注「上表 1–76 行…77 份…共 78 份」；changelog 描述 R03–R11；现行列表 R09-optimization→R11-optimization（并补入既有漏列的 `deviations`）；历史记录 R04–R09；`ls docs/*.md` = 78。
  - `docs/changelog.md`：保留 R11 条目在前、R09 条目在后；R11 标题改「验证程序保持 1.7.0（R09 后）」；Python 计数改「基线 261（R09 后）→ **330 passed**」；INDEX 计数改 78 份；验证行 `pytest validation -q` 330 passed。
  - `SOURCE-README.md`：以 R09 版为基合并 R11：intro 加 R11 句子与 R09 并列；docs 列表加 `R11-optimization.md`；版本 `1.0.0 → 1.7.0`（R09 1.7.0；R11 保持 1.7.0）；docs 行 `R04–R09-optimization.md`、`R11-optimization.md`；在 R09 摘要前插入 R11 摘要表；`npm test` 行改 1048 passed；`pytest` 行改「330 passed（R09 后 261 + R11 新增 69）」；R09 命令块后追加 R11 命令块；种子行追加 R11 固定种子说明。
  - `validation/README.md`：tests 行「当前 330 项：R09 后 261 + R11 新增 69」；results 行「当前验证程序 1.7.0」；R09 说明后追加 R11 说明。
- **rebase 后提交**：`6abb10c`（R11: add Python and JS test coverage for validation engine and scripts，含冲突解决与文档同步）、`c5d751d`（R11: raise coverage baseline expectedTests to 1050，单独提交只改该字段）；文档同步提交位于 `c5d751d` 之后（HEAD）。
- **rebase 后验证（亲自复跑）**：
  - Python 3.12.7 `pytest validation -q` → **330 passed**（R09 后 261 + R11 新增 69；200.26 s）；R11 4 个 Python 测试文件单独 **69 passed**（23.75 s）。
  - Node 20.19.0 `npm test`（共享锁 `/tmp/ecolab-heavy.lock` 串行）→ **1048 pass / 0 fail / 2 skipped**（1050 tests，667.4 s）。
  - `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）。
  - `npm run check:version` → 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）。
  - `npm run audit:release` → 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 文件，R09 后 90 + R11 文档 1）。
  - Python 行覆盖率（`pycover.py`，同口径 20 个测试文件 / 250 项，rebase 后 R09 代码）：250 passed（98.35 s）；目标 55 文件 **4376/10359 = 42.24%**；`two_stage_regoes.py` 1094/1229 = 89.02%；`accuracy/*` 1669/4516 = 36.96%；`research_replication/*` 顶层 1561/3824 = 40.82%；`archive/*` 52/790 = 6.58%。
- **红线核对**：`git diff --name-only cbd94d2..HEAD` 共 14 个文件（8 个新测试 + 6 个文档/基线），无 `src/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、`package.json`、`validation/__init__.py` 改动；既有测试零改动；`data/` 仅 `data/derived/coverage-baseline.json` 的 `expectedTests`（`c5d751d` 单独提交，只改该字段）。
### 10.2 R10 合并后 rebase（2026-12-25）

- **基线**：R10 合并后 `origin/main` = `3cbc52af610cdf02a2936043d2cadedc376c97b5`（PR #4 merge commit）；`git fetch origin main` 确认后执行 `git rebase origin/main`。
- **冲突文件（4 个）与解决**：
  - `docs/INDEX.md`：以 R10 版为基（78 份文档、编号 1–76），插入 R11 行 16，R10→17、R09→18、…、deviations→77；R10 行改「历史记录（R10 轮）」，R11 行「**R11 本轮**」现行；顶部 79 份、版本行「验证程序 `1.8.0`（R10；R11 测试与覆盖率轮不改版本）」；注「上表 1–77 行…78 份…共 79 份」；changelog 描述 R03–R11；现行列表 R11-optimization、R10-optimization、…、deviations；历史记录 R04–R10；`ls docs/*.md` = 79。
  - `docs/changelog.md`：R11 条目在前、R10 条目居中、R09 条目在后；R11 标题「验证程序保持 1.8.0（R10 后）」；Python 计数「基线 290（R10 后）→ **359 passed**」；INDEX 79 份；验证行 `pytest validation -q` 359 passed。
  - `SOURCE-README.md`：以 R10 版为基合并 R11：intro 加 R11 句子；docs 列表加 `R11-optimization.md`；版本 `1.0.0 → 1.8.0`（R10 1.8.0；R11 保持 1.8.0）；docs 行 `R04–R10-optimization.md`、`R11-optimization.md`；R11 摘要表在 R10 摘要前；`pytest` 行改「359 passed（R08 后 253 + R09 新增 8 + R10 新增 29 + R11 新增 69）」；R10 命令块后追加 R11 命令块；种子行合并 R10 与 R11 说明。
  - `validation/README.md`：tests 行「当前 359 项：R08 后 253 + R09 新增 8 + R10 新增 29 + R11 新增 69」；results 行「当前验证程序 1.8.0」；R09 说明后补 R10 说明与 R11 说明。
- **测试适配（R10 语义为准）**：R10 改变 `_Profile.eval`（失败后从 `z_best`/盒中点重试）与 `_find_endpoint`（非有限 delta 视为失败拟合，返回最后一个可信 inside 点并记录 `fit_failed=True`，不再返回 inf）；`validation/tests/test_r11_regressions.py::test_profile_failed_cache_and_endpoint_inf_bisection` 已按 R10 语义更新（失败重试 2 次调用、`retries=1`、`retry_successes=0`；StepProfile 返回 `0 < q < 0.1`、`delta=0.0`、`fit_failed=True`），其余 68 项无需改动。
- **rebase 后提交**：`f5b85ab`（R11: add Python and JS test coverage for validation engine and scripts，含冲突解决）、`3a7b2d8`（R11: raise coverage baseline expectedTests to 1050，单独提交只改该字段）、`9806e0a`（R11: sync docs with R09 merge）、R10 语义测试适配与文档同步提交（HEAD）。
- **rebase 后验证（亲自复跑）**：
  - Python 3.12.7 `pytest validation -q` → **359 passed**（R10 后 290 + R11 新增 69；196.46 s）；R11 4 个 Python 测试文件单独 **69 passed**（10.05 s）。
  - Node 20.19.0 `npm test`（共享锁 `/tmp/ecolab-heavy.lock` 串行）→ **1048 pass / 0 fail / 2 skipped**（1050 tests，525.1 s）。
  - `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）。
  - `npm run check:version` → 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）。
  - `npm run audit:release` → 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 92 文件，R10 后 91 + R11 文档 1）。
  - Python 行覆盖率（`pycover.py`，R10 代码）：改动前 18 个既有测试文件 / 218 项（235.6 s）→ 改动后同 18 文件 + 4 个新文件 / 287 项（222.2 s）；目标 55 文件 **2353/10867 = 21.65% → 4923/10867 = 45.30%**；`two_stage_regoes.py` 90.50% → 91.19%；`accuracy/*` 0.00% → 36.96%；`research_replication/*` 顶层 19.06% → 42.31%；`archive/*` 6.58% 不变。
- **红线核对**：`git diff --name-only 3cbc52a..HEAD` 共 14 个文件（8 个新测试 + 6 个文档/基线），无 `src/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、`package.json`、`validation/__init__.py` 改动；既有测试零改动；`data/` 仅 `data/derived/coverage-baseline.json` 的 `expectedTests`（`3a7b2d8` 单独提交，只改该字段）。

### 10.3 R13 合并后 rebase（2026-12-26）

- **基线**：R13 合并后 `origin/main` = `f6237fd505b021c11bf4ddc3f88b8f8699917e0e`（PR #12 merge commit；合并前 `origin/main` = `b055406` 为 R19 合并提交）；`git fetch origin main` 确认后执行 `git rebase origin/main`。
- **冲突与文档同步（4 个文件）**：
  - `docs/INDEX.md`：以 R13 版为基（80 份文档、编号 1–78，含 R13 行 16、R19 行 17、R10 行 18、R09 行 19），插入 R11 行 16，R13→17、R19→18、R10→19、R09→20、…、deviations→79；R13 行改「R13（已合并轮）」状态「历史记录（R13 轮）」，R11 行「**R11 本轮**」现行；顶部 81 份、版本行「验证程序 `1.8.0`（R10；R13 保持；R11 测试与覆盖率轮不改版本）」；注「上表 1–79 行加末行 `release-notes-6.0.0.md` 覆盖 `docs/` 下 80 份顶层文档（不含本索引）；加上本索引共 81 份」；changelog 描述「R03–R13、R19」；现行列表加 `R11-optimization`、移除 `R13-optimization`、补 `deviations`；历史记录加 `R13`；`ls docs/*.md` = 81。
  - `docs/changelog.md`：R11 条目在前、R13 条目居中、**补 R19 条目**、R10 条目在后；R11 标题「验证程序保持 1.8.0（R10 后；R13、R19 保持）」；Python 计数「基线 351（R13 后：R10 后 290 + R19 新增 52 + R13 新增 9）→ **420 passed**」；Node 计数「990 passed + 2 skipped（992 tests，R13 后）→ **1059 passed + 2 skipped**（1061 tests）」；INDEX 81 份；Markdown 94；`expectedTests` 977 → 1061；验证行 `pytest validation -q` 420 passed。
  - `SOURCE-README.md`（无文本冲突，按合并后口径更新）：intro 补 R13、R19 句子并把 R11 的 `expectedTests` 改 1061；docs 列表加 `R13-optimization.md`、`R19-optimization.md`；版本「R10 1.8.0；R11、R13、R19 保持 1.8.0」；在 R11 摘要后插入 R13、R19 摘要表；`npm test` 行 1059 passed；`pytest` 行「420 passed（R08 后 253 + R09 新增 8 + R10 新增 29 + R19 新增 52 + R13 新增 9 + R11 新增 69）」；R11 命令块后追加 R13、R19 命令；种子行补 R13 provenance 与 R19 固定种子说明。
  - `validation/README.md`（无文本冲突，按合并后口径更新）：tools 行补 `check_requirements_lock.py`；tests 行「当前 420 项：R08 后 253 + R09 新增 8 + R10 新增 29 + R19 新增 52 + R13 新增 9 + R11 新增 69」；R10 说明后补 R13、R19 说明并把 R11 的 `expectedTests` 改 1061。
- **测试适配（R13 语义为准）**：`scripts/tests/r11-coverage-gate.test.js` 更新 3 处：`parseTestSummary` 缺 `fail`/`cancelled` 返回 `null`；`--allow-loss=0` 无损失 exit 2、stderr 含 `no branch hits were lost`、baseline 不变；删除文件 allowance 含 `directories: []` 并保留 `expectedTests`。其余 68 项无需改动；`r11-scripts-contract.test.js` 的 audit-release 用例实跑通过。
- **expectedTests 对齐**：R13 合并后实际 992 tests（R10 981 + R13 11），R11 新增 69 后 1061；用 R13 的 `--update-tests --tests-report coverage-report.txt` 把 `expectedTests` 977 → 1061（单独提交，只改该字段）。
- **rebase 后提交**：`ad80b55`（R11: add Python and JS test coverage for validation engine and scripts，含冲突解决、R13 语义测试适配与 R13/R19 文档同步）、`6d9d004`（R11: raise coverage baseline expectedTests to 1061，单独提交只改该字段）、`22314f4`（R11: sync docs with R09 merge）、`e7773bc`（R11: adapt regression test and docs to R10 merge）、R11: sync docs with R13 and R19 merges（HEAD）。
- **rebase 后验证（亲自复跑）**：
  - Python 3.12.7 `pytest validation -q` → **420 passed**（R10 290 + R19 52 + R13 9 + R11 新增 69；80.88 s）；R11 4 个 Python 测试文件单独 **69 passed**（3.72 s）；R13 9 项与 R19 52 项单独 **61 passed**。
  - Node 20.19.0 `npm test`（共享锁 `/tmp/ecolab-heavy.lock` 串行）→ **1059 pass / 0 fail / 2 skipped**（1061 tests，240.98 s）；R11 4 个 JS 测试文件单独 **69 pass / 0 fail**（6.17 s）。
  - `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` 与 `--self-check` → 通过。
  - `npm run check:version` → 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）；`npm run check:syntax` → 230 个 JS 文件通过。
  - `npm run audit:release` → 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 94 文件；写出 `dist/release-provenance.json`）。
  - Node 覆盖率（`test:coverage:lcov`，并发 4，1061 tests / 1059 pass / 0 fail / 2 skipped，467.83 s）：overall 行 93.67 / 分支 88.78 / 函数 95.67，`branchesHit 10806/12171`；runner `all files` 93.07 / 88.87 / 95.32；`coverage:gate --report-only` 无 `branches-hit-loss`，仅剩已知 `new-unloaded-file` ×2。
  - Python 行覆盖率（`pycover.py`）：R13 合并后未重测（Captain 指示收尾优先）；保留 R10 代码口径：改动前 18 个既有测试文件 / 218 项（235.6 s）→ 改动后同 18 文件 + 4 个新文件 / 287 项（222.2 s）；目标 55 文件 **2353/10867 = 21.65% → 4923/10867 = 45.30%**；`two_stage_regoes.py` 90.50% → 91.19%；`accuracy/*` 0.00% → 36.96%；`research_replication/*` 顶层 19.06% → 42.31%；`archive/*` 6.58% 不变。R13 在 `two_stage_regoes.py` 新增 3 个可执行行（`tobit_slope` pinv 回退）并新增 9 项测试，R19 新增 52 项测试（其中 29 项 engine fuzz 直接覆盖 `two_stage_regoes.py`），R13+R19 树上的实际 Python 覆盖率会高于本口径。
- **红线核对**：`git diff --name-only f6237fd505b021c11bf4ddc3f88b8f8699917e0e..HEAD` 共 14 个文件（8 个新测试 + 6 个文档/基线），无 `src/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、`package.json`、`validation/__init__.py` 改动；既有测试零改动；`data/` 仅 `data/derived/coverage-baseline.json` 的 `expectedTests`（`6d9d004` 单独提交，只改该字段）。
- **R13/R19 文档口径**：`docs/archive/rounds/R13-optimization.md` 与 `docs/archive/rounds/R19-optimization.md` 保留为历史记录不改写（R13 文档已更新为 351 passed / Markdown 93 / 80 份顶层文档；R19 文档的 1.7.0 / 313 passed / 981 tests 为 R19 分支口径，合并后为 1.8.0、R10+R19 基线 342 passed）；合并后当前口径以本文件、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 为准。
