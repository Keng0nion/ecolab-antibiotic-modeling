# R18：src/analysis 与 src/app/research 分支覆盖（只新增测试，不改实现）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.6.0`（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r18`（分支 `r18-js-tests`，本地提交 `0b17b73`，已 rebase 到 `main @ 3cbc52af610cdf02a2936043d2cadedc376c97b5`（R10 已合并）；原基于 `cbd94d2`）
输入：`data/derived/coverage-baseline.json`、`scripts/coverage-gate.js`、`docs/coverage-report.md`、`00-账本/覆盖率审计-2026-12-25.md`、R11 参考 lcov（`worktrees/r11/coverage.lcov`）与 `~/.capy/work/r18/gaps.json`、R18 调研（`~/.capy/work/r18/A1-analysis-gaps.md`、`A2-research-gaps.md`、`B1-analysis-design.md`、`B2-research-design.md`、`B3-analysis-props-design.md`）。
范围：只新增测试文件（`src/analysis/tests/r18-*.test.js` 16 个、`src/app/tests/r18-*.test.js` 8 个，共 **158 项**），补 `src/analysis` 与 `src/app/research` 的边界/属性/回归测试；不改 `src/` 实现、不改既有测试文件/阈值/断言、不引入新依赖、不改 `data/`（含 `coverage-baseline.json`）、不改版本号。
约束：不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试文件与版本号；不改 `docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`（由 R11/R12 统一同步，避免并行冲突）；不 push。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A `src/analysis` 新测试 | 新增 **16 个文件 110 项**：`r18-analysis-core`（8）、`r18-analysis-gaps`（7）、`r18-analysis-misc`（9）、`r18-analysis-models`（8）、`r18-analysis-plan`（9）、`r18-dataset-import`（6）、`r18-fitting`（6）、`r18-growth-comparison`（3）、`r18-growth-comparison-gaps`（4）、`r18-identifiability-validation`（8）、`r18-kill-workflow`（11）、`r18-likelihood-split`（10）、`r18-model-evaluator`（8）、`r18-replay-upgrade`（5）、`r18-research-workflow`（5）、`r18-sensitivity-sobol`（3）。覆盖 35 个生产文件中的 32 个（`sensitivity-local.js`、`replay-warning-equivalence.js` 由既有测试覆盖，`version.js` 为常量）。 |
| B `src/app/research` 新测试 | 新增 **8 个文件 48 项**：`r18-research-charts`（4）、`r18-research-controller`（8）、`r18-research-gaps`（7）、`r18-research-loader-xlsx`（13）、`r18-research-state-export`（6）、`r18-research-view`（8）、`r18-research-worker-bootstrap`（1）、`r18-research-worker-nopost`（1）。覆盖全部 8 个生产文件。 |
| 测试计数 | Node 20.19.0 `npm test`（rebase 后低负载 flock 重跑）：**1139 tests / 1137 pass / 0 fail / 2 skipped**（567.2 s，exit 0；基线 979 passed + 2 skipped = 981 tests，新增 158 项）。此前高负载覆盖率运行（load 173–249）曾出现 8 fail + 2 cancelled，全部集中在既有 `scripts/tests/release.test.js` 的 Stage 6 release audit 父测试 600 s 超时；低负载重跑已全绿。Python `pytest validation -q`：**290 passed**（70.07 s；R10 合并后基线 290，本轮不改 Python）。 |
| 覆盖率（Node） | 基线（`coverage-baseline.json`）：overall 行 94.39% / 分支 88.12% / 函数 95.75%，`branchesHit 10432/11838`；`src/analysis` 分支 88.55%（6302/7117）；`src/app/research` 分支 80.72%（1126/1395）。本轮 after 全量 lcov：**overall 行 96.69% / 分支 96.33% / 函数 96.54%，`branchesHit 14330/14876`（+3898）**；`src/analysis` 分支 **97.99%**（9165/9353，+2863）；`src/app/research` 分支 **98.89%**（1781/1801，+655）；生产文件口径 `src/analysis` 分支 **97.52%**（6174/6331，基线 4576，+1598）、`src/app/research` 分支 **98.89%**（1781/1801，基线 1126，+655）。 |
| 契约 | `paper_number_check.py --root <R07 证据包 inspection>` 通过；`check:version` 通过；`build:core` + `build:web` + `audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变）；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试零改动；应用 6.2.1、验证程序 1.6.0 不变。 |
| 发现但未修复（记录） | 新测试暴露若干实现边界缺陷与不可达防御分支（见 §四）；按「只新增测试」约束不改实现，测试不把缺陷写成应然断言，留待后续轮次修复。 |
| 第一轮检查 | 5 个只读 subagents（A1/A2 缺口定位、B1/B2/B3 测试设计）报告均含可复现用例、已验证输出与不可达分支说明；thread 逐份核对后采用，未驳回。B2 的 worker bootstrap 独立文件/无 query 要求、B3 的 growth/replay/upgrade 夹具均按报告落地并复跑通过。 |

---

## 二、A `src/analysis` 新测试（16 个文件，110 项）

### A1 `r18-analysis-core.test.js`（8 项）

`condition-match.js`（`matchConditions` 输入校验、比较器、transfer 标志与 matched/partial/transferred/unknown 分类）、`residuals.js`（`residualForObservation` 精确/删失/畸形观测、`computeResiduals` 数组校验与 sigma 来源）、`fingerprint.js`（`canonicalJson` 与指纹辅助拒绝非规范值）、`random.js`（种子与子流参数校验）、`metrics.js`（`calculateMetrics` 输入与基线声明）、`capability.js`（`assessCapability` 等级/别名/告警）。

### A2 `r18-analysis-gaps.test.js`（7 项）

`optimizers.js`（默认值、初始种群截断、`converged_spread`/`converged_simplex`、restarts 起点与最优选择）、`identifiability.js`（空 optimization、目标切片、参数上限夹取、输出尺度、别名步长、边界命中、近优合并、相关/条件数/秩告警、`transposeMultiply`）、`fitting.js`（measurement 回退、sigma 错误、固定参数、scientific 拟合、参数上限、药物/初始状态上下文、OD 观测模型）、`model-evaluator.js`（检测限按 series/全局/忽略、缺失检测限、summary 别名与回调、快照优先级、OD 观测模型上下文、重复时间协议）、`dataset-import.js`（`parseJsonStrict` 数字尾部、CSV 引号/BOM/大小与行数告警、metadata/sourceIds/conditions 校验、interval 边界、CSV 导入告警、object 导入）、`kill-workflow.js`（默认 censoring、单内部缺口、质量失败、药物不一致）、`research-workflow.js`（null-prototype 输入、metadata 字符串、别名、缩减运行、developmentComparison、`TEACHING_PARAMETER_SET_ONLY`、`INVALID_UNCERTAINTY_RANGE`）。

### A3 `r18-analysis-misc.test.js`（9 项）

`distributions.js`（别名、经验权重、非法输入、采样随机源与尾部）、`optimizers.js`（选项/边界/候选/失败目标、Nelder–Mead 与 bounded 默认值/预算/重启选择）、`parameter-space.js`（别名、对象声明、变换、快照辅助）、`sensitivity-sobol.js`（选项/输出/别名/resolved-model 上下文）、`predictive-diagnostics.js`（混合输入、删失分支、conformal 轨迹与时间残差诊断）、`analysis-manifest.js`（显式引用、别名、默认值、包别名）。

### A4 `r18-analysis-models.test.js`（8 项）

`dataset-quality.js`（结构/删失/series 问题、series 不一致/重复/泄漏）、`residual-dependence.js`（输入校验与汇总）、`parameter-scan.js`（`refineThresholdCrossing` 括号与 evaluator 失败、`runParameterScan` 选项/方法/告警/失败）、`sensitivity-morris.js`（选项与 evaluator 输出）、`monte-carlo.js`（选项/输出/失败记账）、`od-observation-model.js`（数值校验与 active constraints 剖面）。

### A5 `r18-analysis-plan.test.js`（9 项）

`analysis-plan.js`：`AnalysisPlanError` 默认 path、非 plain 顶层输入/非字符串字段、非 JSON 值/环/非 plain 嵌套/不安全键、畸形指纹与引用版本、字段别名/药物 ID/字符串排除项、空种子/不安全种子名/未完整锁定参数、排除项/指标/验证单元、schema/kind 与锁定布尔、`fingerprintAnalysisPlan` 的 `requireLocked`/`forceLocked` 与锁定校验。

### A6 `r18-dataset-import.test.js`（6 项）

`dataset-import.js`：`DatasetImportError` 默认 path/offset 与 JSON 序列化、CSV 限制/文本/分隔符/空输入、严格 JSON 字面量/数字/转义/结构错误、归一化拒绝不安全键/kind/role/measurement/censoring/限制、CSV 导入空输入/表头/嵌套 JSON/非有限数、未知格式与 JSON 大小告警。

### A7 `r18-fitting.test.js`（6 项）

`fitting.js`：选项/观测容器/role 校验、参数策略/上下文/白名单/上限、边界/初值/固定参数/变换、predictor/evaluator/observation model/预测形状、删失描述符/观测值别名/sigma 来源、方法别名与默认 seed/restarts。

### A8 `r18-growth-comparison.test.js`（3 项）

`growth-comparison.js`：选项/runtime 钩子/数据集契约、split 角色/development 角色/训练上限、bounds/optimizer/folds/bootstrap 校验与 `EVALUATION_LIMIT`。

### A9 `r18-growth-comparison-gaps.test.js`（4 项）

`growth-comparison.js` 剩余可达分支：`restarts=2` 重启路径与最优重启比较、巨值观测非有限拟合（`jsonSafe` 非有限数→null、`parameters=null`、`metrics=null`、`CV_CANDIDATE_UNAVAILABLE`）、交替巨值 `NO_ELIGIBLE_MODEL`、省略 optimizer/bootstrap 的默认配置与 bootstrap 缺失支持失败、校准拟合未收敛（`calibration_fit_not_converged`）、校准轨迹预测不完整（`calibration_trajectory_prediction_incomplete`）、确定性与 development 隔离。

### A10 `r18-identifiability-validation.test.js`（8 项）

`identifiability.js`（输入/边界/参数别名、predictor/residual evaluator/对象输出、数值 Jacobian 步长/输出尺度/长度稳定性、`transposeMultiply` 多参数几何、近优收集、目标切片缺失/失败/部分状态）与 `validation.js`（锁定校验角色别名/plan 别名/预测对象、指纹来源/排除项/观测回退）。

### A11 `r18-kill-workflow.test.js`（11 项）

`kill-workflow.js`：`assertKillDataset` 容器/元数据、首条观测回填 conditions、逐观测字段、暴露一致性、strain 网格/轨迹完整性/split 规则；`classifyKillProfile` 各形态；`restartKillProfileFit` 网格一致性与非改进停止；`unitGrowthRateIdentifiability` 不足/检测限组；`runKillWorkflow` 选项/数据集输入、回调/设置覆盖、默认设置（`bootstrapMaxAttemptsMultiplier`/`profileLikelihoodStrains`/`profilePoints`）与 `fitAllRolesForOracle` oracle 范围。

### A12 `r18-likelihood-split.test.js`（10 项）

`likelihood.js`（正态辅助函数无穷/非法/对数差、区间概率反向/等界/无穷、删失描述符与别名、逐观测 sigma 与数值行）与 `split.js`（`DatasetSplitError`、畸形数据集/身份/角色、null-prototype 记录/指纹/策略、重叠校验、比例分配/未知角色/种子/默认值、`validateDatasetSplit` 缺失/畸形指纹）。

### A13 `r18-model-evaluator.test.js`（8 项）

`model-evaluator.js`：选项/观测/series 身份校验、覆盖项与不安全初始状态、观测协议暴露行/零时刻/构造器、初始状态单 series 快捷与上下文快照、检测限别名/按 series/缺失、OD 观测模型负预测与别名、空数据集与 scalar summary 全类型。

### A14 `r18-replay-upgrade.test.js`（5 项）

`research-replay.js`：legacy 包闰年时间戳（2024/2000 合法、2023/1900 拒绝）、稀疏数组+额外属性、replay 三种状态、origin 对象/sourceArtifactSha256/algorithm.settings、`checked()` 捕获非 `ResearchReplayError`、模型实现不一致；v2 包 `EVALUATION_LIMIT`、未排序 folds、dataset id 不一致链、`scientific-result.warnings` 长度/越界索引 replay mismatch。
`research-upgrade.js`：顶层输入（null/数组/Date）、seed 整数、growth bounds、folds 长度、datasetVersion、object format、`EVALUATION_LIMIT`、10002 观测 `GROWTH_DATASET_LIMIT`、2 training 轨迹 status-only 结果、3 training + 未排序 folds、默认 optimizer 与 `optimizerRestarts` 别名、对象输入 `datasetFormat: "object"`、`SOBOL_IMPRECISE`、DE 收敛而 NM 未收敛（`LEGACY_OPTIMIZER_STAGE_NOT_CONVERGED`）。

### A15 `r18-research-workflow.test.js`（5 项）

`research-workflow.js`：`researchWorkflowRuntime` 回调与取消、`researchWorkflowConfiguration` 默认值与逐项校验、`researchWorkflowComputationSettings` 固定规则与 Morris delta、`runEcolabStage4ResearchWorkflow` 选项/模型/seed/sobol/元数据校验与数据集契约拒绝。

### A16 `r18-sensitivity-sobol.test.js`（3 项）

`sensitivity-sobol.js`：选项/分布/预算校验、evaluator 输出与异步回调、别名/多输出/resolved-model 上下文。

---

## 三、B `src/app/research` 新测试（8 个文件，48 项）

### B1 `r18-research-charts.test.js`（4 项）

`charts.js`：`alignedValidationRows` 缺失输入/预测形状、`renderResearchCharts` 缺失容器/空数据、scan/uncertainty/sensitivity 图形边界、`serializeResearchDashboard` 输入/locale/默认值。

### B2 `r18-research-controller.test.js`（8 项）

`controller.js`：`importFile` csv/json/auto/失败、`loadBundled` 校验与 fetch 失败、progress 取消与缺失分数、`runAnalysis` kill/不可用数据集/取消/dispose、`cancelAnalysis` 空闲与不可取消、selection/save/restore、`exportResearch` 全类型/未知类型/slug 回退、`handleClick`/`handleChange`/`afterRender`/`dispose`。

### B3 `r18-research-gaps.test.js`（7 项）

`view.js`（source 回退、未知目标、kill 就绪、结果边界、growth/result summary/warning 回退）、`controller.js`（render、默认 TaskClient、bundled QC 失败、格式检测、xlsx 告警、包进度、守卫、kill 取消、保存修订）、`xlsx-import.js`（EOCD 扫描、截断、缺失引用、shared strings、行上限）、`charts.js`（extent 回退、precision 回退、指数格式、空选择、高度）、`research-worker.js`（非函数别名、默认 api、undefined 输入）。

### B4 `r18-research-loader-xlsx.test.js`（13 项）

`dataset-loader.js`（workflow 资格逐项不匹配、bundled registry 缺失/未打包/无路径、bundled fetch HTTP 失败、kill 资格缺失/混合角色/单单元/非法 QC、dataset 记录可选元数据/告警/stats/格式、条件比较对象标签/混合测量/空白校正/目标回退、`datasetSummary` 缺失记录与空观测、CSV 元数据逐项缺失与裁剪）与 `xlsx-import.js`（XML 实体/单引号属性/稀疏行、ZIP 尾注释/无命名工作表、截断 local header/不一致 inflater、损坏 deflate 默认 inflater、`rowsToCsv` 空行/非字符串单元格）。

### B5 `r18-research-state-export.test.js`（6 项）

`state.js`（路由/preset/seed/section、评估角色/敏感度行/run capture）、`export.js`（披露与 CSV 辅助 locale/元数据/公式、`predictionsMetricsToCsv` 验证对齐/growth/诊断、JSON/methods/availability 校验）、`research-worker.js`（workflow 别名解析与缺失导出拒绝）。

### B6 `r18-research-view.test.js`（8 项）

`view.js`：`licenseDisclosure` 三态、data section URL 回退/状态/问题/已保存数据集、kill readiness 与选中数据集面板、design section teaching-only 参数集与 preset、analysis section kill 模式/错误/取消/包预览、results section status-only/development/丰富诊断、growth trajectory prediction 校准来源变体、结果状态 chip 全分支。

### B7 `r18-research-worker-bootstrap.test.js`（1 项）

`research-worker.js` 顶层 bootstrap：独立文件先设 `globalThis.self`（`postMessage`/`close`），再 `await import("../research/research-worker.js")`（不带 query，避免 lcov 重复 `SF:` 记录），验证 `onmessage` 安装、未知 envelope 错误回包与 `close` 后清理。

### B8 `r18-research-worker-nopost.test.js`（1 项）

`research-worker.js` 顶层 bootstrap：`self` 存在但无 `postMessage` 时跳过安装（独立文件，避免与 B7 的模块缓存/分支合并互相影响）。

---

## 四、发现但未修复的缺陷（记录，不在本轮改实现）

新测试暴露的真实缺陷与不可达防御分支；按「只新增测试、不改实现」约束，测试不把缺陷写成应然断言，留待后续轮次修复：

1. **`src/analysis/dataset-import.js` `parseCsv` 把 options 当 limits**：`parseCsv("a;b", { delimiter: ";" })` 在 `mergeLimits(options.limits ?? options)` 处把整个 options 当 limits 校验，抛 `DatasetImportError UNKNOWN_LIMIT: Unknown import limit: delimiter.`。带 `limits` 对象时正常；建议改为 `mergeLimits(options.limits ?? {})`。
2. **`src/analysis/parameter-space.js` `toTransformedValue`/`fromTransformedValue` 缺 definition 时 TypeError**：`toTransformedValue(2, undefined)` 与 `fromTransformedValue(2, undefined)` 在 `definition.transform` 处抛原生 `TypeError`（非 `ParameterSpaceError`）；公开 API 未校验第二个参数。
3. **`src/app/research/dataset-loader.js` `datasetSummary` 对 null/空记录 TypeError**：`datasetSummary(null)` 在 `record.normalizedDataset` 处抛原生 `TypeError`；`datasetSummary({ normalizedDataset: {} })` 在 `observations.filter` 处抛原生 `TypeError`。建议对 null/缺失 `observations` 给出明确错误或空摘要。
4. **`src/app/research/charts.js` `extent` 全非有限值产生 NaN 坐标**：`extent(values, fallback)` 在 values 全为 `NaN`/`Infinity` 时返回 `[NaN, NaN]` 而非 fallback，后续 SVG 坐标出现 `NaN`（现有行为；测试只钉住当前回退/空数据路径，未断言无 NaN）。
5. **不可达/防御分支（源码核对，未写应然断言）**：
   - `src/analysis/monte-carlo.js:256` `INCONSISTENT_EVALUATOR_OUTPUT`：evaluator 输出形状在采样间变化的分支在现有调用约定下不可达。
   - `src/analysis/kill-workflow.js:256` `UNIT_TIME_NOT_IN_STRAIN_GRID`：`assertKillDataset` 已保证 unit 时间在 strain 网格内，公开 API 不可达。
   - `src/analysis/research-workflow.js:315` 观测级 `MISSING_REQUIRED_CONDITION`：metadata 完整时逐观测条件缺失会先由回退/上层校验处理，公开路径不可达（`199` 的 metadata 级检查可达并已覆盖）。
   - `src/analysis/research-replay.js` 部分防御分支（B3 报告 §9 列出的 `checked()` 之外的内部不变量分支）与 `analysis-plan.js:150`（`cloneJson` 先拦截不安全键）、`identifiability.js:289/290`（满秩时协方差对角线必正）、`model-evaluator.js:351`（`simulatePiecewise` 返回所有 sampleTimes）等，均按不可达记录，不为覆盖率硬造测试。
6. **调研脚本与实现差异（非产品缺陷）**：B3 的 `verify-replay-small.mjs` 把 `artifacts` 误放进 `replay` 选项，导致 R4 的 `checked()` 捕获路径未触发；thread 复核后用顶层 `artifacts` 复现并落地到 `r18-replay-upgrade.test.js`。B3 的 U7 在 `populationSize: 4` 时 DE 未收敛，改用 `populationSize: 8` 后复现 DE 收敛/NM 未收敛并落地。

---

## 五、测试与验收

- **Node 20.19.0**（本地副本 `~/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin/node`，官方 tarball 校验）：rebase 到 `3cbc52a` 后低负载（load 10–20）用 `run_locked.py`（flock `/tmp/ecolab-heavy.lock`）重跑 `npm test` → **1139 tests / 1137 pass / 0 fail / 2 skipped**（567.2 s，exit 0；`/tmp/r18-rebased-npm-test.txt`）。此前在 `cbd94d2` 上的全量覆盖率运行（`--test-concurrency=2 --test-timeout=1800000`，2461.1 s，load 173–249）为 1139 tests / 1127 pass / 8 fail / 2 cancelled / 2 skipped，8 fail + 2 cancelled 全部是既有 `scripts/tests/release.test.js` 的 Stage 6 release audit 父测试硬编码 600 s 超时（高负载下每个 audit-release 子测试 100 s+，父测试 600 s 被取消，后续子测试报 `test could not be started because its parent finished`），不是实现或新测试失败；低负载重跑已确认全绿。新增 24 个测试文件单独运行 **158 pass / 0 fail**（`r18-analysis-gaps` 6.8 s、`r18-replay-upgrade` 3.8 s、`r18-growth-comparison-gaps` 1.4 s、`r18-kill-workflow` 4.0 s，其余均 < 1 s；16 个 analysis 文件合并 110 pass / 7.0 s）。`npm run check:version` 通过；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 不变，Markdown 92 文件，见 §六）。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：rebase 后低负载 `pytest validation -q` → **290 passed**（70.07 s；R10 合并后基线 290 = 261 + R10 新增 29；本轮不改 Python；`/tmp/r18-rebased-pytest.txt`）。
- **论文数值门禁**：`python validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）。
- **红线核对**：`git diff --name-only` 无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/` 改动；既有测试文件零改动；新增文件仅 `src/analysis/tests/r18-*.test.js`（16）、`src/app/tests/r18-*.test.js`（8）、`docs/archive/rounds/R18-optimization.md`；应用版本 6.2.1、验证程序 1.6.0 不变。

---

## 六、前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ cbd94d2） | 改动后（r18-js-tests） | 说明 |
| --- | --- | --- | --- |
| `npm test`（Node 20.19.0） | 979 pass / 0 fail / 2 skipped（981 tests） | **1139 tests / 1137 pass / 0 fail / 2 skipped**（rebase 后低负载 flock 重跑，567.2 s，exit 0） | 新增 158 项 JS 测试（24 个新文件）；高负载覆盖率运行中 `release.test.js` 600 s 超时，低负载重跑全绿 |
| `pytest validation -q` | 261 passed（R09 后） | **290 passed**（70.07 s；R10 合并后基线 290） | 本轮不改 Python；R10 新增 29 项 |
| 新增测试文件 | 0 | 24（analysis 16 + app 8） | 158 项 |
| Node 覆盖率（after 全量 lcov） | 基线：overall 行 94.39 / 分支 88.12 / 函数 95.75，`branchesHit 10432/11838`；`src/analysis` 分支 88.55%（6302/7117）；`src/app/research` 分支 80.72%（1126/1395） | **overall 行 96.69 / 分支 96.33 / 函数 96.54，`branchesHit 14330/14876`（+3898）**；`src/analysis` 分支 **97.99%**（9165/9353，+2863）；`src/app/research` 分支 **98.89%**（1781/1801，+655）；生产文件口径 `src/analysis` 分支 **97.52%**（6174/6331，基线 4576，+1598）、`src/app/research` 分支 **98.89%**（1781/1801，基线 1126，+655） | 见 §6.1–6.2；目录聚合含测试文件，生产文件口径单列 |
| `paper_number_check.py` | 通过（exit 0） | 通过（exit 0） | 论文数值未改 |
| `check:version` | 通过 | 通过 | 应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0 |
| `audit:release` | 通过（scientific SHA-256 `0d246a8d…`） | 通过（scientific SHA-256 不变） | 见 §五 |
| `data/derived/coverage-baseline.json` | `expectedTests 977` | 未改（`expectedTests 977`） | 本轮不改 `data/`；`tests-exceed-expected` 为 report-only 警告，留待后续计数对齐 |

### 6.1 Node 覆盖率逐目录（`coverage:gate --report-only`，after 运行）

| 目录 | 文件 | 行 % | 分支 % | 函数 % | `branchesHit / branchesFound` | 基线 `branchesHit` | 变化 |
| --- | ---: | ---: | ---: | ---: | --- | ---: | --- |
| `src/analysis` | 95 | 99.34 | 97.99 | 97.50 | 9165 / 9353 | 6302 | **+2863** |
| `src/app` | 40 | 98.93 | 96.06 | 95.13 | 1243 / 1294 | 952 | +291 |
| `src/app/research` | 8 | 99.97 | 98.89 | 98.82 | 1781 / 1801 | 1126 | **+655** |
| `src/app/workers` | 3 | 91.82 | 87.20 | 87.85 | 361 / 414 | 361 | 0 |
| `src/cli` | 18 | 97.14 | 93.95 | 96.55 | 450 / 479 | 449 | +1 |
| `src/model` | 9 | 81.00 | 85.25 | 87.88 | 104 / 122 | 102 | +2 |
| `src/registry` | 1 | 82.55 | 79.17 | 100.00 | 38 / 48 | 38 | 0 |
| `src/experiment` | 1 | 73.39 | 79.17 | 83.33 | 19 / 24 | 19 | 0 |
| `src` | 11 | 70.27 | 93.15 | 79.66 | 68 / 73 | 65 | +3 |
| `scripts/benchmarks` | 26 | 84.86 | 86.83 | 95.23 | 1101 / 1268 | 1018 | +83 |
| **overall** | **212** | **96.69** | **96.33** | **96.54** | **14330 / 14876** | **10432** | **+3898** |

> 口径说明：`coverage:gate` 的目录聚合包含测试文件（新测试文件自身 100% 覆盖会抬高目录百分比与 hits）；为便于看生产代码，另按基线 `files` 中的生产文件单列：`src/analysis` 35 个生产文件行 **98.95%** / 分支 **97.52%**（6174/6331，基线 `branchesHit` 4576，**+1598**；R11 生产文件口径 85.41% = 4595/5380，**+12.11pp**）；`src/app/research` 8 个生产文件行 **99.97%** / 分支 **98.89%**（1781/1801，基线 1126，**+655**；R11 生产文件口径 80.91% = 1144/1414，**+17.98pp**）。after 覆盖率运行在 rebase 前的 `cbd94d2` 上取得；R10 合并只改了 `validation/` 与文档（`git diff --name-only cbd94d2..3cbc52a` 无 `src/analysis`/`src/app/research` 改动），故上述两目录覆盖率对 rebase 后代码仍然有效。该运行中既有 `scripts/tests/release.test.js` 因高负载 600 s 父测试超时（见 §五），但 `src/analysis` 与 `src/app/research` 的全部测试文件（含 `kill-workflow.test.js`、`research-replay.test.js`）均通过，故两目录覆盖率完整；rebase 后低负载 `npm test` 已 1137 pass / 0 fail / 2 skipped。

### 6.2 JS 逐文件亮点（基线 → after）

| 文件 | 基线分支 %（hits） | after 分支 %（hits/found） | 变化 |
| --- | --- | --- | --- |
| `src/analysis/kill-workflow.js` | 80.25（443） | **89.89**（551/613） | +108 |
| `src/analysis/research-workflow.js` | 78.91（333） | **93.99**（438/466） | +105 |
| `src/analysis/research-replay.js` | 94.69（339） | **98.63**（360/365） | +21 |
| `src/analysis/research-upgrade.js` | 88.96（145） | **98.90**（179/181） | +34 |
| `src/analysis/growth-comparison.js` | 91.69（309） | **98.62**（358/363） | +49 |
| `src/analysis/analysis-plan.js` | 68.64（81） | **99.30**（142/143） | +61 |
| `src/analysis/fitting.js` | 68.64（151） | **99.35**（305/307） | +154 |
| `src/analysis/identifiability.js` | 87.95（219） | **99.08**（324/327） | +105 |
| `src/analysis/model-evaluator.js` | 74.71（130） | **98.72**（231/234） | +101 |
| `src/analysis/dataset-import.js` | 86.17（243） | **100.00**（358/358） | +115 |
| `src/analysis/optimizers.js` | 81.93（136） | **99.56**（224/225） | +88 |
| `src/analysis/likelihood.js` | 69.14（56） | **100.00**（128/128） | +72 |
| `src/analysis/split.js` | 72.50（58） | **99.14**（115/116） | +57 |
| `src/analysis/validation.js` | 91.59（207） | **99.18**（242/244） | +35 |
| `src/analysis/distributions.js` | 73.40（69） | **95.77**（136/142） | +67 |
| `src/analysis/parameter-space.js` | 78.22（79） | **99.22**（127/128） | +48 |
| `src/analysis/predictive-diagnostics.js` | 84.68（105） | **99.36**（155/156） | +50 |
| `src/analysis/sensitivity-morris.js` | 78.38（58） | **99.03**（102/103） | +44 |
| `src/analysis/sensitivity-sobol.js` | 86.84（132） | **98.82**（168/170） | +36 |
| `src/analysis/analysis-manifest.js` | 91.67（253） | **98.97**（289/292） | +36 |
| `src/analysis/residuals.js` | 78.18（43） | **100.00**（88/88） | +45 |
| `src/analysis/dataset-quality.js` | 87.39（104） | **98.74**（157/159） | +53 |
| `src/analysis/condition-match.js` | 87.50（70） | **99.04**（103/104） | +33 |
| `src/analysis/random.js` | 84.00（21） | **95.56**（43/45） | +22 |
| `src/analysis/fingerprint.js` | 88.89（56） | **97.22**（70/72） | +14 |
| `src/app/research/view.js` | 76.72（346） | **99.49**（590/593） | +244 |
| `src/app/research/controller.js` | 77.49（210） | **98.91**（362/366） | +152 |
| `src/app/research/dataset-loader.js` | 68.75（77） | **100.00**（167/167） | +90 |
| `src/app/research/xlsx-import.js` | 83.33（120） | **98.29**（172/175） | +52 |
| `src/app/research/charts.js` | 90.00（189） | **98.31**（232/236） | +43 |
| `src/app/research/state.js` | 75.47（40） | **95.77**（68/71） | +28 |
| `src/app/research/export.js` | 94.41（135） | **98.31**（174/177） | +39 |
| `src/app/research/research-worker.js` | 81.82（9） | **100.00**（16/16） | +7 |

> 未列出的 `src/analysis` 生产文件：`capability.js` 98.06%、`metrics.js` 98.98%、`monte-carlo.js` 96.38%、`od-observation-model.js` 96.55%、`parameter-scan.js` 96.21%、`residual-dependence.js` 95.12%、`sensitivity-local.js` 100.00%、`replay-warning-equivalence.js` 100.00%、`version.js` 100.00%、`index.js` 100.00%。

---

## 七、复现命令

```bash
# 环境
# Node 20.19.0 本地副本：/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 新增测试（单独）
node --test src/analysis/tests/r18-*.test.js src/app/tests/r18-*.test.js

# 全量
npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q

# 覆盖率（本机安静时段用并发 4；CI 用并发 2；package.json 默认并发 8 在共享负载下可能超时）
node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=4 \
  --test-reporter=spec --test-reporter-destination=coverage-report.txt \
  --test-reporter=lcov --test-reporter-destination=coverage.lcov
node scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt --report-only

# 论文数值门禁与发布检查
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

---

## 八、交付物

- 源码树（分支 `r18-js-tests`，worktree `worktrees/r18`）：本地提交 `0b17b73`（rebase 到 `3cbc52a`），新增 24 个测试文件、`docs/archive/rounds/R18-optimization.md`；未改 `src/` 实现、`data/`、既有测试与版本号；未 push。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R18-立项.md`、`R18-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MANYCAZACTRJJTT2TCS6GZAV.md`。
- 调研与日志：`~/.capy/work/r18/`（`A1-analysis-gaps.md`、`A2-research-gaps.md`、`B1-analysis-design.md`、`B2-research-design.md`、`B3-analysis-props-design.md`、`gaps.json`、`parse_lcov.py`、`run_locked.py`、`node20/` 等）。
