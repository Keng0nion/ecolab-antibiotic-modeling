# R20：src/cli、src/model、src/experiment、src/registry 与 src/app/export.js 测试补强（只新增测试，不改实现）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.6.0`（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r20`（分支 `r20-js-tests`，基于 `main @ cbd94d2fa6e79ee390355b51a6a2bb98f2428102`）
输入：`data/derived/coverage-baseline.json`、`scripts/coverage-gate.js`、`docs/coverage-report.md`、`00-账本/覆盖率审计-2026-12-25.md`、R20 调研（`~/.capy/work/r20/A-gaps.md`、`B1-model-design.md`、`B2-registry-experiment-export-design.md`、`B3-cli-design.md`）、定向覆盖率 `~/.capy/work/r20/before-target.lcov`。
范围：只新增测试文件（`src/tests/r20-model-*.test.js` 8 个、`src/tests/r20-registry.test.js`、`src/tests/r20-run-manifest.test.js`、`src/app/tests/r20-export.test.js`、`src/cli/tests/r20-*.test.js` 9 个，共 **20 个文件 147 项**），补 `src/cli`、`src/model`、`src/experiment`、`src/registry` 与 `src/app/export.js` 的边界/属性/回归测试；不改 `src/` 实现、不改既有测试文件/阈值/断言、不引入新依赖、不改 `data/`（含 `coverage-baseline.json`）、不改版本号。
约束：不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试文件与版本号；不改 `docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`（由 R11/R12 统一同步，避免并行冲突）；不 push。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A `src/model` 新测试 | 新增 **8 个文件 68 项**：`r20-model-errors-validate`（13）、`r20-model-units`（10）、`r20-model-protocol`（9）、`r20-model-regoes`（8）、`r20-model-simulate`（12）、`r20-model-observe`（4）、`r20-model-index-version`（4）、`r20-model-properties`（8）。覆盖 `errors.js`、`validate.js`、`protocol.js`、`units.js`、`regoes-logistic-v1.js`、`simulate-piecewise.js`、`observe.js`、`index.js`、`version.js` 的边界/错误路径与固定种子属性循环。 |
| B `src/registry`、`src/experiment`、`src/app/export.js` 新测试 | 新增 **3 个文件 37 项**：`r20-registry`（14）、`r20-run-manifest`（9）、`r20-export`（14）。覆盖 `resolve.js` 的注册表校验/来源引用/错误码/可选字段默认值、`run-manifest.js` 的 JSON 规范化与清单校验、`export.js` 的 CSV 转义/无药对照/项目导出/下载 stub。 |
| C `src/cli` 新测试 | 新增 **9 个文件 42 项**：`r20-cli-options`（6）、`r20-task`（3）、`r20-qc`（5）、`r20-replay`（5）、`r20-research`（3）、`r20-catalog`（4）、`r20-serve`（5）、`r20-io`（6）、`r20-simulate`（5）。覆盖 `main.js` 选项解析与帮助、`task.js` 裸 task 与 run envelope、`qc.js` CSV 嗅探与元数据、`replay.js` 小包 inspect/unwrap/execute 拒绝、`research.js` 快速校验拒绝、`catalog.js` fileFetch/哈希校验、`serve.js` 非法端口/缺目录/EACCES/EADDRINUSE/开发模式、`io.js` 非 Buffer stdin 与 unknown phase、`simulate.js` null-prototype 与 CLI 边界。 |
| 测试计数 | Node 20.19.0 `npm test`：**1126 pass / 0 fail / 2 skipped**（1128 tests，479.6 s；基线 979 pass + 2 skipped = 981 tests；新增 147 项）。Python `pytest validation -q`：**261 passed**（91.76 s；main 基线 261，本轮不改 Python）。 |
| 覆盖率（Node） | 基线（`coverage-baseline.json`）：overall 行 94.39% / 分支 88.12% / 函数 95.75%，`branchesHit 10432/11838`；`src/experiment` 分支 79.17%（19/24）、`src/registry` 79.17%（38/48）、`src/model` 85.00%（102/120）、`src/cli` 93.74%（449/479）。本轮 after 全量 lcov（`--test-concurrency=4`，1128 tests / 1126 pass / 0 fail / 2 skipped，659.1 s）：overall 行 **94.92%** / 分支 **89.65%** / 函数 **95.94%**，`branchesHit 11872/13242`（**+1440 hits**，分支 **+1.53pp**，行 **+0.53pp**，函数 **+0.19pp**）；目标目录 `src/model` 100.00%、`src/registry` 100.00%、`src/experiment` 100.00%、`src/cli` 97.15%；目标文件 `src/cli/task.js` 100%、`src/app/export.js` 100%。 |
| 契约 | `paper_number_check.py --root <R07 证据包 inspection>` 通过；`check:version` 通过；`audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变）；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试零改动；应用 6.2.1、验证程序 1.6.0 不变。 |
| 发现但未修复（记录） | 新测试暴露若干实现边界缺陷与不可达防御分支（见 §五）；按「只新增测试」约束不改实现，测试不把缺陷写成应然断言，留待后续轮次修复。 |
| 第一轮检查 | 13 个子代理：4 个只读调研（A 缺口定位、B1/B2/B3 测试设计）→ 4 个编写（C1 至 C4，互不重叠的新测试文件）→ 4 个独立复核（R1 至 R4，未参与初稿，逐条核实 path:line 证据）→ 1 个汇总（S，合并去重，`~/.capy/work/r20/summary.md`）。R2 发现 2 处 medium（`r20-registry.test.js` 把缺 version 默认 null 与 `drugs: {}` 解析成功写成应然断言），R3 发现 1 处 medium（`r20-qc.test.js` 把 CSV 零 metadata 抛原始 Error 写成应然断言）；thread 驳回 C2、C3 修正后重跑全绿，R1、R4 无 medium/high。 |

---

## 二、A `src/model` 新测试（8 个文件，68 项）

### A1 `r20-model-errors-validate.test.js`（13 项）

`errors.js`：`ScientificValidationError` 构造默认值、`details.path` 为 null/undefined 时的 `?? null` 回退、`validationError` 工厂字段与空路径、`toJSON` 返回新对象。`validate.js`：`assertPlainObject` 接受 plain object 并返回原对象、拒绝 null/原始值/数组/null-prototype 对象；`assertArray` 类型与 `minLength`；`assertFiniteNumber` 边界与 exclusiveMinimum/maximum；`assertNonEmptyString` 空白与非字符串；`assertEnum` 允许值与精确错误消息；`deepFreeze` 嵌套/数组/环/原始值；`cloneJson` JSON 往返语义；`getAtPath` 嵌套路径与缺失段。

### A2 `r20-model-units.test.js`（10 项）

`CANONICAL_UNITS` 冻结与精确值；`timeToHours` 的 min/h 换算与负值/零/极值；`concentrationToMgPerL` 四种单位与负值拒绝；`populationToLog10` 的 log10 与线性单位、单位不匹配与非正线性值拒绝；`log10PopulationToLinear` 正常范围与上溢/下溢标志；`assertQuantity` 校验顺序；`makeQuantity` 校验与返回新对象。

### A3 `r20-model-protocol.test.js`（9 项）

`normalizePiecewiseProtocol` 单位换算、连续性、冻结与键序无关；`UNSUPPORTED_PROTOCOL`；`drugId` 与 `segments` 容器校验；segment 数量与路径校验；零/负时长 `INVALID_SEGMENT_DURATION` 与精确 `actual`；首段起点非零 `PROTOCOL_MUST_START_AT_ZERO` 与 1e-12 容差内连续性 snap；`none` 对照非零浓度拒绝；`normalizeSampleTimes` 数组/范围/严格递增/首尾补齐；`segmentAtTime` 右连续与容差。

### A4 `r20-model-regoes.test.js`（8 项）

`validateGrowthParameters` 合法参数返回原对象、非法 `psiMax`/容量/`drugs` 容器/药物字段；`evaluateRegoesNetGrowth` 的 `none` 对照与零浓度、未知药与非法浓度、`ZERO_TOLERANCE` 近零归零；`advancePopulationAnalytically` 输入校验与超容量拒绝、零/负增长与极端区间（含 `softplus` 两侧与 `naturalLogFraction < -36`）；`advanceConstantExposure` 状态与暴露组合。

### A5 `r20-model-simulate.test.js`（12 项）

多段轨迹右连续与潜在状态连续；采样点规范化与末端补齐；边界容差选择右连续段；单位等价请求轨迹一致；拆分恒定段轨迹不变；`UNKNOWN_DRUG` 与 `POPULATION_ABOVE_CAPACITY` 精确错误；observation 与检测限边界；request/protocol/sampleTimes/initialState 容器校验顺序；diagnostics warnings 为副本；请求与协议输入不被修改；对象键插入顺序不影响规范化与轨迹。

### A6 `r20-model-observe.test.js`（4 项）

`normalizeObservation` 默认值与合法检测限、非法 observation 与检测限拒绝；`observePopulation` 严格小于检测限比较与非法 latent 拒绝。

### A7 `r20-model-index-version.test.js`（4 项）

`src/model/index.js` 公开导出面（16 键）、内部 helper 不泄漏、与直接导入及 `src/model.js` 21 键一致；`version.js` 常量精确、semver 形状与注册表一致。

### A8 `r20-model-properties.test.js`（8 项，固定种子 `0x5EED2026`）

单位换算往返；Regoes 单调性、界与 zMIC 两侧符号；logistic 积分组合不变性与界；协议规范化单位不变性与连续性 snap；采样点规范化不变量与幂等；`simulatePiecewise` 轨迹不变量、细化不变性与单位等价；`log10PopulationToLinear` 单调性与标志一致；`deepFreeze` 幂等与 `cloneJson` JSON 往返。

---

## 三、B `src/registry`、`src/experiment`、`src/app/export.js` 新测试（3 个文件，37 项）

### B1 `r20-registry.test.js`（14 项）

`recordsFromRegistry` 非对象注册表与非数组 records；`findRegistryRecord` 精确版本、歧义与未找到；`indexUnique` 重复 source ID 与畸形记录；`resolveModel` 的 `UNSUPPORTED_MODEL`、`UNSUPPORTED_IMPLEMENTATION`、`MODEL_VERSION_MISMATCH`、`INVALID_DOUBLING_TIME`、`UNIT_MISMATCH`（hillKappa/psiMin）、`MISSING_SOURCE_LOCATOR`；来源引用遍历嵌套数组、跳过非对象、去重排序；药物与群体参数范围；warnings 规范化与可选字段默认值；深度冻结与输入隔离；`resolveModelFromRegistries` 重复/缺失/歧义记录；固定种子属性循环（打乱 provenance 后 sourceIds 排序一致）。

### B2 `r20-run-manifest.test.js`（9 项）

`canonicalizeJson` 标量/数组/对象键排序；非有限数 `NON_JSON_NUMBER`；undefined/函数/Symbol/BigInt `NON_JSON_VALUE` 与对象属性 undefined `UNDEFINED_JSON_VALUE`；`createRunManifest` 必填字段校验顺序、非法时间戳 `INVALID_TIMESTAMP`、精确清单结构与输入隔离、非 JSON 值拒绝；固定种子属性循环（键序无关、往返、幂等；随机 JSON 输入往返与隔离）。

### B3 `r20-export.test.js`（14 项）

`trajectoryToCsv` 精确表头与数值列；无药对照的 null zMIC 与检测限空列；`concentration_x_zMIC` 按协议药物计算；公式前缀保护与引号/逗号/换行转义；warnings 拼接与空 warnings；群体上溢/下溢与检测标志；行数/列数/数值不变量；`projectToJson` 版本化与 2 空格缩进；`downloadBlob` 文件名清洗与 anchor 下载；`downloadText` 类型化 Blob；`buildRunManifest` 由项目时间派生 runId 与 ISO 时间戳；固定种子属性循环（项目 JSON 往返、文件名清洗、drugId CSV 转义）。

---

## 四、C `src/cli` 新测试（9 个文件，42 项）

### C1 `r20-cli-options.test.js`（6 项）

`parseOptions` 位置参数与裸 `--`、inline 值与空值、缺值/布尔带值/未知选项；`helpText` 与 `runCli` 的总帮助、命令帮助、未知 help 目标、命令 `--help`/`-h`；`--created-at` 非法与合法 ISO；`serve` 选项解析的坏端口与缺目录（不启动服务器）。

### C2 `r20-task.test.js`（3 项）

无 `--task` 的 `CLI_TASK_INPUT`；裸 task 与 run envelope 结果一致、4 条 progress 事件与 `--progress` stderr 形状；非对象/数组/畸形 envelope/非 JSON payload 的协议错误码与路径。

### C3 `r20-qc.test.js`（5 项）

CSV 自动嗅探与显式 `--format csv`；零 metadata 在 import 前拒绝、部分 metadata 精确点名缺失旗标；`--out` 写 normalized CSV（record id stem 与 locale 披露）；bundled 哈希匹配与无 `datasetRegistry` 回退；stdin CSV 与 metadata。

### C4 `r20-replay.test.js`（5 项）

无 `--package` 的 `CLI_REPLAY_INPUT`；tiny package 的 bare/wrapped inspect 字段一致；`--execute` 拒绝非可重放包且 stdout 为空（含 `--progress` stderr 形状）；CLI schema 拒绝；stdin 读取。

### C5 `r20-research.test.js`（3 项）

直接调用在读取数据集前拒绝非法 preset/locale/runId/seed；`researchPresetNames` 三个预设；CLI 快速拒绝坏 seed、坏时间戳、preset 大小写与 locale。

### C6 `r20-catalog.test.js`（4 项）

`fileFetch` 成功响应形状；缺失文件与目录映射为 `CLI_CATALOG_FILE_UNAVAILABLE`；`loadCatalog` 从仓库文件解析模型与五个注册表；`readBundledDataset` 用 `checksums.json` 小文件验证哈希匹配、不匹配与缺失记录。

### C7 `r20-serve.test.js`（5 项）

`runServeCommand` 非法端口（0/65536/-1/1.5/NaN/字符串/null）先于文件系统校验；缺目录（绝对与相对路径解析）；EACCES 与 ENOTDIR 透传；EADDRINUSE 子进程（`--dir`、`--dir --open`、无 `--dir` 开发模式；`--open` 子进程 PATH 指向空临时目录避免弹浏览器）；free port + SIGTERM smoke（退出码 0）。

### C8 `r20-io.test.js`（6 项）

子进程 `process.stdin.setEncoding("utf8")` 覆盖非 Buffer stdin chunk；无 phase 不可序列化 progress 事件回退 `"unknown"`（含 null/数字 phase 与循环对象）；progress fraction/detail 边界；`safeFileStem` 边界表与幂等性；`writeArtifact` 拒绝 null/number/array/Buffer；`cliError` null details 与 `readTextInput` 非文件系统错误 rethrow。

### C9 `r20-simulate.test.js`（5 项）

`validateSimulationPlan` 接受 null-prototype plan/step/concentration（含 `x_zMIC`）；拒绝 Date/Map/class/自定义 prototype；CLI 拒绝未知 preset、preset 带 run-id、缺失 plan、坏 JSON、坏 schema；相对 `--out` 按 cwd 解析；`compare-drugs --out` 每药一份 manifest 与 trajectory。

---

## 五、发现但未修复的缺陷（记录，不在本轮改实现）

新测试暴露的真实缺陷；按「只新增测试、不改实现」约束，测试不把缺陷写成应然断言（R2、R3 复核发现的三处已驳回修正），留待后续轮次修复：

1. **`src/model/units.js` 原型链查找**：`convert` 用 `factors[quantity.unit]`，`"toString"`/`"constructor"`/`"__proto__"` 等单位会取到原型属性并返回 `NaN`，而不是 `UNIT_MISMATCH`。
2. **`src/model/regoes-logistic-v1.js` 与 `simulate-piecewise.js` 药物查找**：`parameters.drugs[drugId]` 同样受原型链影响，`"toString"` 等可绕过 `UNKNOWN_DRUG`（浓度 0 时静默成功，浓度大于 0 时误抛 `INVALID_NUMBER`）。
3. **`src/model/validate.js` `assertFiniteNumber(Symbol)`**：比较 `Symbol` 与数字抛 `TypeError`，不是 `INVALID_NUMBER`。
4. **`src/model/protocol.js` 稀疏数组**：稀疏 `segments`/`sampleTimes` 抛 `TypeError` 或保留空洞并产生重复轨迹行。
5. **`src/model/simulate-piecewise.js` 缺失容器**：缺失或 `null` 的 `initialState` 与畸形 `resolvedModel` 抛原始 `TypeError`。
6. **`src/model/observe.js` 检测限 truthiness**：`normalizeObservation` 用 `observation.detectionLimit ? ... : null`，`0`、`""`、`false`、`NaN` 被当作未提供。
7. **`src/model/regoes-logistic-v1.js` `advanceConstantExposure`**：不校验 `state.timeHours`，`NaN` 或字符串会传播。
8. **`src/registry/resolve.js` 缺字段与宽松校验**：缺 `parameters.growth`/`population` 抛原始 `TypeError`；`provenance` 非数组被静默忽略；`locator.value === ""` 被接受；`pooling.inputs[].sourceId` 不收集/不校验；`findRegistryRecord` 缺 `version` 默认 `null` 使版本过滤失效；`drugs: {}` 解析成功；`id@version` 与 `definition.version` 未校验非空。
9. **`src/experiment/run-manifest.js` 非 plain 对象与校验顺序**：`canonicalizeJson` 把 `Date`/`Map`/`Set`/`RegExp` 当空对象 `"{}"`；先 `cloneJson` 后 `assertJsonValue` 导致 `NaN` 变 `null`、`undefined`/函数/Symbol 被丢弃、顶层 `undefined` 抛 `SyntaxError`、`BigInt`/循环抛 `TypeError`；`ref`/`sourceIds`/`warnings` 形状未校验；`Date.parse` 接受非 ISO 与日历溢出；`sourceIds` 浅拷贝会冻结输入对象；忽略 Symbol 键。
10. **`src/app/export.js` CSV 与缺失字段**：负数数值被公式保护加 `'`（如 `-4` 变 `'-4`，与 `src/app/research/export.js` 不一致）；`\r` 未加引号/转义；未知 `protocol.drugId` 抛原始 `TypeError`；缺 `warnings`/`trajectory`/`drugs` 抛原始 `TypeError`；公式保护不覆盖前导 tab/CR；`downloadBlob` 未挂载 anchor；空 trajectory 多一空行。
11. **`src/cli/task.js` 解包条件过宽**：只看 `value.task` 是否为非 null 对象，不校验 `type === "run"`/`taskId`；裸 task 多带 `task` 键会被 `task` 字段劫持；直接 API 不传 `reportProgress` 时在发出进度时抛 `TypeError: report is not a function`。
12. **`src/cli/qc.js` CSV 零 metadata 错误类型**：`validateCsvMetadata({})` 抛原始 `Error`（`name: "Error"`、`code: "CSV_METADATA_REQUIRED"`），不是 `CLI_CSV_METADATA_INCOMPLETE`，且 `missing` 属性被 `serializeError` 丢弃；`validateCsvMetadata` 的 trim 返回值被忽略，带空格 metadata 通过校验后在 import 阶段抛 `INVALID_STRING`。
13. **`src/cli/io.js` 进度边界**：`progressFromArgs(report)("p", 1, 2, null)` 在 `Object.keys(null)` 抛 `TypeError`；`createProgressReporter(true)(undefined)` 写 `"undefined\n"`（非 JSON）。
14. **`src/cli/serve.js` 与 `scripts/serve-static.js` 错误契约**：EADDRINUSE 走纯文本 stderr 并设 `process.exitCode = 1`，不是 `ecolab.cli.error` JSON；`--progress` 时 stderr 是 progress 行加 pretty error 多文档。
15. **`src/cli/research.js` 输入宽松**：`runId` 不 trim；`seed` 接受 `0x10`/`1e3` 等 `Number()` 可解析形式。

**已知不可达/防御分支（不造状态）**：`src/cli/replay.js` L20、L25 至 L31 共 8 个 `??` 回退（schema 校验先抛，`replay-inspect.test.js` 已记录）；`src/cli/research.js` L102 `validationUnits[0] ?? null`（受 L75 `workflowEligible` 门禁保护）；`src/cli/simulate.js` L245 `target !== currentConcentration`（当前固定 `coursePreset` 无后续 dose 段）；`src/cli/catalog.js` L25 `error?.code ?? null`（真实 fs 错误均带 `code`）；`src/cli/serve.js` build 模式（干净检出无 `dist/web`，不为数字写仓库 `dist/`）；`src/cli/research.js` L75 拒绝分支（需在 `data/datasets/` 写临时数据集，不为数字造状态）。

---

## 六、测试与验收

- **Node 20.19.0**（本地副本 `~/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin`）：新增 20 个测试文件单独运行 **147 pass / 0 fail / 0 skipped**（约 1.4 s）；`npm test` → **1126 pass / 0 fail / 2 skipped**（1128 tests，479.6 s，`~/.capy/work/r20/after-npm-test.log`）；全量覆盖率运行 **1128 tests / 1126 pass / 0 fail / 2 skipped**（659.1 s，`~/.capy/work/r20/after-coverage.log`）；`npm run check:version` 通过；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 文件；Core 7.32 MiB / Web 7.89 MiB）。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：`pytest validation -q` → **261 passed**（91.76 s）。
- **论文数值门禁**：`python validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`）。
- **红线核对**：`git diff --stat` 与 `git diff --cached --stat` 为空；`git status --short` 仅 21 个未跟踪文件（20 个 `r20-*.test.js` 与 `docs/archive/rounds/R20-optimization.md`）；无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/` 改动；既有测试文件零改动；应用版本 6.2.1、验证程序 1.6.0 不变。

---

## 七、前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ cbd94d2） | 改动后（r20-js-tests） | 说明 |
| --- | --- | --- | --- |
| `npm test`（Node 20.19.0） | 979 pass / 0 fail / 2 skipped（981 tests） | **1126 pass / 0 fail / 2 skipped**（1128 tests，479.6 s） | 新增 147 项 JS 测试 |
| `pytest validation -q` | 261 passed | **261 passed**（91.76 s） | 本轮不改 Python |
| 新增测试文件 | 0 | 20（147 项） | 只新增 `r20-*.test.js` |
| Node 覆盖率（`test:coverage:lcov` + `coverage:gate`） | 基线：overall 行 94.39 / 分支 88.12 / 函数 95.75，`branchesHit 10432/11838` | **overall 行 94.92 / 分支 89.65 / 函数 95.94，`branchesHit 11872/13242`**（+1440 hits，分支 +1.53pp）；runner `all files` 93.36 / 89.28 / 95.10 | 见 §7.1 与 §7.2；`coverage:gate --report-only` 无 `branches-hit-loss`，仅剩已知 `new-unloaded-file` ×2 与 `tests-exceed-expected` 警告（1128 vs 977） |
| `paper_number_check.py` | 通过（exit 0） | 通过（exit 0，`all manuscript number checks passed`） | 论文数值未改 |
| `check:version` | 通过 | 通过 | 应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0 |
| `audit:release` | 通过（scientific SHA-256 `0d246a8d…`） | 通过（scientific SHA-256 不变） | 见 §六 |

### 7.1 Node 覆盖率逐目录（`coverage:gate --report-only`，after 运行）

| 目录 | 文件 | 行 % | 分支 % | 函数 % | `branchesHit / branchesFound` | 基线 `branchesHit` | 变化 |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| `src/analysis` | 79 | 95.11 | 88.75 | 96.53 | 6341 / 7145 | 6302 | +39 |
| `src/app` | 33 | 98.80 | 95.99 | 95.33 | 1076 / 1121 | 952 | +124 |
| `src/app/research` | 8 | 92.64 | 81.33 | 95.56 | 1159 / 1425 | 1126 | +33 |
| `src/app/workers` | 3 | 91.34 | 86.38 | 87.85 | 368 / 426 | 361 | +7 |
| `src/cli` | 27 | 99.43 | 97.15 | 95.54 | 818 / 842 | 449 | +369 |
| `src/model` | 9 | 100.00 | 100.00 | 100.00 | 156 / 156 | 102 | +54 |
| `src/registry` | 1 | 100.00 | 100.00 | 100.00 | 64 / 64 | 38 | +26 |
| `src/experiment` | 1 | 100.00 | 100.00 | 100.00 | 32 / 32 | 19 | +13 |
| `src` | 21 | 96.37 | 99.21 | 96.54 | 757 / 763 | 65 | +692 |
| `scripts/benchmarks` | 26 | 84.86 | 86.83 | 95.23 | 1101 / 1268 | 1018 | +83 |
| **overall** | **208** | **94.92** | **89.65** | **95.94** | **11872 / 13242** | **10432** | **+1440** |

- 门禁强制指标（目录级与文件级 `branchesHit` 不下降）：**0 个 `branches-hit-loss`**；`tests-exceed-expected` 警告仍在（1128 vs 基线 977，本轮不改 `expectedTests`，避免与待合并的 R11 冲突）；仅剩已知 `new-unloaded-file` ×2（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）。
- 分支百分比与命中数：`src/cli/serve.js`（100.00 → 85.71，命中 1 → 12，分母 1 → 14）与 `src/cli/catalog.js`（100.00 → 90.00，命中 7 → 9，分母 7 → 10）百分比下降是首次执行新路径后 V8 暴露更多分支槽位；门禁按 `branchesHit` 不下降判定，无 `branches-hit-loss`。
- 分母增长说明：overall 文件 185 → 208（新增 20 个 `r20-*.test.js` 与 3 个此前未计入的已加载生产文件 `claims-ledger.js`、`deposit-structure.js`、`licence-deadline.js`），`branchesFound` 11838 → 13242（+1404）。按基线 102 个生产文件同口径：`branchesHit` 7857 → 8154（**+297**）；本轮 22 个目标生产文件 436 → 667（**+231**）；20 个新测试文件自身贡献 1036/1047 分支命中（测试文件也计入受跟踪目录）。

### 7.2 JS 逐文件亮点（基线 → after）

| 文件 | 行 % | 分支 % | 函数 % | `branchesHit` | 说明 |
| --- | --- | --- | --- | --- | --- |
| `src/model/errors.js` | 68.97 → **100.00** | 75.00 → **100.00** | 66.67 → **100.00** | 3 → 5 | `path ?? null` 与 `toJSON` |
| `src/model/validate.js` | 61.86 → **100.00** | 85.71 → **100.00** | 75.00 → **100.00** | 18 → 37 | 四类拒绝、`assertEnum`、`getAtPath` |
| `src/model/protocol.js` | 75.94 → **100.00** | 82.61 → **100.00** | 100.00 | 19 → 31 | 四类拒绝、容差、采样点 |
| `src/model/units.js` | 77.31 → **100.00** | 80.00 → **100.00** | 85.71 → **100.00** | 16 → 24 | 单位拒绝、溢出/下溢、`makeQuantity` |
| `src/model/regoes-logistic-v1.js` | 90.96 → **100.00** | 88.24 → **100.00** | 100.00 | 30 → 39 | `psiMin=0`、超容量、低密度 softplus |
| `src/model/simulate-piecewise.js` | 86.32 → **100.00** | 80.00 → **100.00** | 100.00 | 8 → 12 | `UNKNOWN_DRUG`、超容量 |
| `src/registry/resolve.js` | 82.55 → **100.00** | 79.17 → **100.00** | 100.00 | 38 → 64 | 10 个分支与 48 行全部命中 |
| `src/experiment/run-manifest.js` | 73.39 → **100.00** | 79.17 → **100.00** | 83.33 → **100.00** | 19 → 32 | JSON 校验、数组规范化、时间戳 |
| `src/app/export.js` | 77.42 → **100.00** | 66.67 → **100.00** | 62.50 → **100.00** | 8 → 21 | CSV 转义、无药对照、项目导出、下载 stub |
| `src/cli/task.js` | 100.00 | 50.00 → **100.00** | 100.00 | 2 → 11 | 缺 `--task`、run envelope 解包 |
| `src/cli/qc.js` | 100.00 | 76.92 → **100.00** | 87.50 → **100.00** | 10 → 34 | CSV 嗅探、元数据、catalog 回退 |
| `src/cli/io.js` | 100.00 | 96.08 → **100.00** | 100.00 | 49 → 52 | 非 Buffer stdin、unknown phase |
| `src/cli/main.js` | 93.06 → **100.00** | 81.58 → **98.88** | 88.46 → **100.00** | 31 → 88 | 选项解析、帮助、时间戳、serve 选项 |
| `src/cli/simulate.js` | 100.00 | 98.26 → **100.00** | 100.00 | 113 → 120 | null-prototype 分支 |
| `src/cli/serve.js` | 28.36 → **92.54** | 100.00 → 85.71 | 0.00 → **100.00** | 1 → 12 | 非法端口、缺目录、EACCES/ENOTDIR、EADDRINUSE、SIGTERM；build 模式未造 |
| `src/cli/research.js` | 95.77 | 75.00 → **88.89** | 100.00 | 6 → 16 | 快速校验拒绝；L75/L102 不可达 |
| `src/cli/replay.js` | 100.00 | 69.23 → **70.37** | 100.00 | 18 → 19 | 8 个 `??` 防御分支不可达 |
| `src/cli/catalog.js` | 93.18 → **100.00** | 100.00 → 90.00 | 85.71 → **100.00** | 7 → 9 | `fileFetch` 失败路径；L25 防御回退不可达，命中数上升 |
| `src/cli/info.js` | 100.00 | 100.00 | 100.00 | 32 → 33 | 既有覆盖保持 100% |

---

## 八、复现命令

```bash
# 环境
# Node 20.19.0 本地副本：/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 新增测试（单独）
cd /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r20
/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin/node --test \
  src/tests/r20-*.test.js src/app/tests/r20-*.test.js src/cli/tests/r20-*.test.js

# 全量
PATH="/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH" NODE_OPTIONS= npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q

# 覆盖率（本机安静时段用并发 4；CI 用并发 2；package.json 默认并发 8 在共享负载下可能超时）
/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin/node --test \
  --experimental-test-coverage --test-timeout=600000 --test-concurrency=4 \
  --test-reporter=spec --test-reporter-destination=coverage-report.txt \
  --test-reporter=lcov --test-reporter-destination=coverage.lcov
/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin/node \
  scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt --report-only

# 论文数值门禁与发布检查
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
PATH="/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH" npm run check:version
PATH="/Users/luna/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH" npm run audit:release
```

---

## 九、交付物

- 源码树（分支 `r20-js-tests`，worktree `worktrees/r20`）：本地提交（HEAD，未 push）：20 个 `r20-*.test.js` 与 `docs/archive/rounds/R20-optimization.md`；未改既有文件。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R20-立项.md`、`R20-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/<线程代码>.md`。
- 调研与基准日志：`~/.capy/work/r20/`（`A-gaps.md`、`B1-model-design.md`、`B2-registry-experiment-export-design.md`、`B3-cli-design.md`、`before-target.lcov`、`after-target.lcov`、`after-npm-test.log`、`after-pytest.log`、`after-coverage.log`、`after-gate.json`、`review-R1.md` 至 `review-R4.md` 等）。
