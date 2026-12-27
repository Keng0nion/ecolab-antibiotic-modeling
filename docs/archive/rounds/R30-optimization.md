# R30：src/app 与 src/app/workers 分支覆盖补强（只新增测试，不改实现）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序版本不变（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r30`（分支 `r30-app-tests`，基于 `origin/main @ b0554060d34c0f2ca618a7f05d210f6d8a3a73c1`，已用 `git ls-remote origin main` 复验远程 main HEAD 一致）
输入：`data/derived/coverage-baseline.json`、`scripts/coverage-gate.js`、`docs/coverage-report.md`、`00-账本/R30-立项.md`、`~/.capy/work/r30/gaps.txt`、`~/.capy/work/r30/app-before.lcov`、`~/.capy/work/r30/after-app2.lcov`、`~/.capy/work/r30/after-full.lcov`。
范围：只新增测试文件（`src/app/tests/r30-*.test.js` 6 个，共 **56 项**），补 `src/app` 顶层可加载模块与 `src/app/workers` 的边界、错误路径与分支测试；不改 `src/` 实现、不改既有测试文件/阈值/断言、不引入新依赖、不改 `data/`、`paper/`、`index.html`、`schemas/`、`validation/`、不改版本号；不 push。
约束：不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试文件与版本号；不改 `docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`（由 R11/R12 统一同步，避免并行冲突）；不 push。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 新增测试 | 新增 **6 个文件 56 项**：`r30-worker-client-gaps`（11）、`r30-worker-protocol-gaps`（12）、`r30-worker-dispatch-gaps`（7）、`r30-persistence-gaps`（12）、`r30-experiment-export-gaps`（10）、`r30-catalog-i18n-gaps`（4）。覆盖 `task-client.js`、`task-protocol.js`、`analysis-worker.js`、`persistence.js`、`experiment.js`、`export.js`、`catalog-loader.browser.js`、`i18n.js`、`course.js` 的未覆盖分支与未覆盖函数。 |
| 定向覆盖率（`src/app/tests`，Node 20.19.0） | 改动前（274 tests）：`src/app` 分支 **955/1002 = 95.31%**，`src/app/workers` 分支 **357/418 = 85.41%**。改动后（330 tests，`after-app3.lcov`）：`src/app` 分支 **1329/1346 = 98.74%**，`src/app/workers` 分支 **507/509 = 99.61%**。 |
| 全量覆盖率（`npm test`，Node 20.19.0） | 基线（`coverage-baseline.json`）：`src/app` 分支 **952/996 = 95.58%**，`src/app/workers` 分支 **361/419 = 86.16%**。本轮全量（1037 tests / 1035 pass / 0 fail / 2 skipped，552.4 s，`after-full.lcov`）：`src/app` 分支 **1330/1347 = 98.74%**，`src/app/workers` 分支 **508/510 = 99.61%**。 |
| 生产文件口径 | `src/app` 顶层可加载文件：`experiment.js` 97/97、`export.js` 21/21、`i18n.js` 20/20、`persistence.js` 135/135、`course.js` 9/9、`ui-state.js` 26/26、`version.js` 1/1 全部 100%；`catalog-loader.browser.js` 25/26（仅 L78 不可达 `finally` 分支）。`src/app/workers`：`task-protocol.js` 188/188 = 100%（定向 187/187）；`task-client.js` 148/149 = 99.33%（仅 L255 不可达）；`analysis-worker.js` 172/173 = 99.42%（仅 L245 不可达）。 |
| 契约 | `npm test`（Node 20.19.0，含覆盖率）**1037 tests / 1035 pass / 0 fail / 2 skipped**（552.4 s，exit 0）；`pytest validation -q` **342 passed**（72.27 s）；`paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` 通过；`npm run check:version` 通过；`build:core` + `build:web` + `npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变）。应用 `6.2.1`、分析 `2.2.0`、核心 `2.0.0`、模型 `1.0.0` 不变。 |
| 发现但未修复（记录） | 新测试与复核暴露若干实现边界缺陷与不可达防御分支（见 §三）：`export.js` 的 `csvCell` 对负数值加单引号；`task-client.js` 的 `#pump` 在 `#createWorker` 返回后未复查 `settled` 与 `closed` 的重入缺陷；`task-client.js` 的 `normalizeSubmission` 把 `null` options 归一化为 `{}`，使 L151 的 `options === null` 成为死代码；`analysis-worker.js` 的 `fitOptions` 未调用 `assertJsonSafe`；`persistence.js` 的 `withStorageStatus` 原样 rethrow 非 Error 值。按「只新增测试」约束不改实现，测试不把缺陷写成应然断言。 |
| 第一轮检查与驳回循环 | 5 条只读线（A1 至 A5）与 4 个独立复核（R1 至 R4）完成。R1 指出 `serializeError({ name: "E", message: 5 })` 断言固定 `[object Object]` 回退，已改为只断言 `name` 与 `typeof message === "string"`；R2 指出负数值 CSV 断言固定实现缺陷，已改为正数并记录缺陷；R2 与 R4 指出 `globalThis.self` 恢复未包 `try/finally`、测试名与内容不符、下载测试真实计时等待，已修正；R3 指出 persistence 测试 `error === null` 断言与真实 10ms 计时，已改为只断言拒绝并捕获定时器。 |

---

## 二、覆盖率缺口与新增测试

### 2.1 定向覆盖率缺口（改动前，`src/app/tests` 274 tests）

| 文件 | 分支（改动前） | 未覆盖分支行 | 未覆盖函数 |
| --- | ---: | --- | --- |
| `src/app/workers/task-client.js` | 85/113（75.22%） | 25、26、67、97、100、109、110、118、120、123、151、154、160、162、192、199、235、248、255、259、262、291、307、344、357、375 | `TaskHandle.catch`、`finally`、`workerError`、`runTask`、`enqueue`、`submit`、`cancelTask`、`dispose`、`createTaskClient`、`worker.onerror`、`worker.onmessageerror` |
| `src/app/workers/task-protocol.js` | 116/138（84.06%） | 77、100、132、148、153、156、212、215、218、221、224、251、259、267、279、284、286、291、301、303、304 | `cloneJson` 数组回调、`safeErrorValue` 回调 |
| `src/app/workers/analysis-worker.js` | 156/167（93.41%） | 36、52、145、204、245、266、292、400、494 | `loadAnalysisApi`、`workerScope.onmessage` |
| `src/app/persistence.js` | 108/122（88.52%） | 30、32、94、192、236、241、248、293、297、299、310、318、329 | `requestPromise` 监听器、`listProjects`、`deleteProject`、`listAnalyses`、`deleteAnalysis`、`onTimeout`、超时清理回调 |
| `src/app/experiment.js` | 71/78（91.03%） | 13、108、114、143、195、225 | `renameProject`、`setInitialConditions`、`resetProject`、`hydrateProject` |
| `src/app/export.js` | 8/12（66.67%） | 15、19、25、52 | `projectToJson`、`downloadBlob`、`downloadText` |
| `src/app/catalog-loader.browser.js` | 16/22（72.73%） | 16、18、22、26、39、78 | — |
| `src/app/i18n.js` | 18/19（94.74%） | 1103 | — |
| `src/app/course.js` | 6/9（66.67%，仅 app 子集） | 61、67、88 | 完整套件已由 `src/cli` 测试覆盖（基线 9/9） |

### 2.2 新增测试文件

#### 1. `src/app/tests/r30-worker-client-gaps.test.js`（11 项）

`TaskRemoteError` 默认 `name`/`code` 与可选字段复制；`TaskClient` 构造选项（数字简写、非法 options、`maxConcurrency` 校验、`WorkerClass` 回退链、`workerFactory` 类型校验、`WORKER_UNAVAILABLE`）；`run` 选项与 `onProgress` 校验、自动 `taskId`、重复 `taskId`、`runTask`/`enqueue`/`submit`/`cancelTask` 别名、`null` options 的两种形式；`signal` 校验与预中止；`workerFactory` 正常创建、非法 Worker 形状、抛错与最小 Worker；`onerror`（Error、普通事件、空事件、迟到事件）与 `onmessageerror`（含迟到事件）；`postMessage` 失败、`onProgress` 抛错、`terminate` 抛错；`close` 幂等与 `dispose`；超时回调在任务已结算后忽略；`postMessage` 同步结算后再抛错保留已完成结果；`TaskHandle` 的 `catch` 与 `finally`。

#### 2. `src/app/tests/r30-worker-protocol-gaps.test.js`（12 项）

各信封 `assertType` 类型不匹配；`assertJsonSafe` 非 plain 对象与 null 原型记录；进度信封 `phase`/`completed`/`total`/范围/`fraction`/`detail` 校验；`assertSerializedError` 必填与可选字段校验；`assertWorkerEnvelope` 非对象与未知类型；结果信封全部不完整标记与数组/null；`cloneJson` 数组与嵌套克隆；`serializeError` 循环引用、Date、嵌套 Error、unsafe key、原始值、函数与畸形输入；`createErrorMessage` 原始值与结构化错误；`assertTask`/`assertRunEnvelope` 容器与 taskId 校验；`TaskProtocolError` 字段与默认值。

#### 3. `src/app/tests/r30-worker-dispatch-gaps.test.js`（7 项）

null 原型 evaluator 规格；`finite` 非数字值；`type` 别名（constant、parameter、linear）；linear observation predictor 的 `name`/`field` 别名与 `type` 别名；`fit` 的 `observation-predictions` `type` 别名；`dataset.parse` 默认 options、`dispatchTask` 默认加载公开 analysis API、`analysis.evaluate` 的默认参数与 `overrides`；Worker 作用域引导块（在独立测试进程导入前设置 `globalThis.self`，覆盖 `postMessage`、`close` 与可选链）；`handleRunEnvelope` 非法 taskId 占位符。

#### 4. `src/app/tests/r30-persistence-gaps.test.js`（12 项）

`repositoryErrorDetails` 对 null、undefined、`{}` 与 runtime 抛 null 的处理；memory 记录缺省 revision；`transactionDone` error 事件带错误；`requestPromise` error 事件；`database()` 迟到 error/blocked 与迟到 success 关闭；非整数 `oldVersion` 迁移；`saveRecord` 冲突 abort、缺省 revision、同 revision 保存；`loadRecord` 克隆与 running 分析归一化；`listRecords`/`deleteRecord` 覆盖全部 store 方法；`probeTimeoutMs` 非整数与负数校验；open 请求 error 事件回退（普通错误与 QuotaExceededError）；probe 超时后迟到 success 关闭数据库与迟到 error 忽略。

#### 5. `src/app/tests/r30-experiment-export-gaps.test.js`（10 项）

`validateProject` 非对象、错误 schemaVersion、非数组 segments/actions；`finite` 非数字、非有限值与边界；`selectDrug` 未知药物与 `setPendingDose` 对照非零浓度；`renameProject` 规范化与默认名；`setInitialConditions` 更新与已开始拒绝；`resetProject` 保留身份与设置；`hydrateProject` 深克隆与校验；`trajectoryToCsv` 对照行、null/undefined 单元格、引号转义与 zMIC 计算；`projectToJson` 版本化导出；`downloadBlob`/`downloadText` 的 anchor、文件名清洗与 URL 撤销（stub `document`、`URL` 与 `setTimeout`）。

#### 6. `src/app/tests/r30-catalog-i18n-gaps.test.js`（4 项）

catalog loader 的 HTTP 错误、content-length 过大、text 过大、JSON 解析失败、无效信封、网络错误；`timeoutMs` 非法值与默认超时常量；`i18n.text` 字符串与非字符串输入；`coursePreset` 的 control、zMIC、high、washout、compare 与未知动作。

---

## 三、未覆盖分支与不可达/缺陷记录

### 3.1 不可达或统计产物分支（不改实现，不写成应然断言）

| 位置 | 说明 |
| --- | --- |
| `src/app/catalog-loader.browser.js:78` | `finally` 行分支为 V8 分支统计产物：`try` 块总是 return 或 throw，`catch` 两条路径都 throw，正常落入 `finally` 的边不可达。 |
| `src/app/workers/analysis-worker.js:245` | `detailWithoutProgress` 的 `!isRecord(entry)` 分支不可达：唯一调用方 `analysisProgress` 在调用前先执行 `record(entry, "analysis progress")`，非记录输入会先抛 `INVALID_TASK_PAYLOAD`。 |
| `src/app/workers/task-client.js:255` | `#pump` 的 `if (record.settled) continue;` 在公开 API 下不可达：`cancel` 会从队列 splice 已排队记录，`close` 会清空队列。 |
| `src/app/persistence.js:397` | `withTimeout` 默认参数 `onTimeout = () => {}` 通过公开 API 不可达：唯一调用点 `createProjectRepository` 总是传入显式回调。 |

### 3.2 发现但未修复的实现问题（只记录）

1. `src/app/export.js:14` 至 `:20` 的 `csvCell` 先 `String(value)` 再对 `^[=+\-@]` 加单引号，导致负数值（如 `-0.2`）被写成 `'-0.2`；`src/app/research/export.js:47` 至 `:53` 对有限数值直接输出数值单元格，两者契约不一致。本轮测试使用正数避免固定该缺陷，留待后续修复。
2. `src/app/workers/task-client.js:258` 的 `#pump` 在 `#createWorker(record)` 返回后未复查 `record.settled` 与 `this.closed`；若 `workerFactory` 同步调用 `client.cancel(taskId)` 或 `client.close()`，已结算记录仍会被置为 running、加入 active、设置超时并 `postMessage`，可能泄漏 Worker 与 active 记录，或让任务在 close 后继续运行。
3. `src/app/workers/task-client.js:97` 与 `:100` 的 `?? {}` 把显式 `null` options 归一化为 `{}`，使 L151 的 `options === null` 校验成为死代码；测试只断言正常执行，不把 `null` 抛错写成应然契约。
4. `src/app/workers/analysis-worker.js:263` 的 `fitOptions` 未调用 `assertJsonSafe`，直接 `dispatchTask` 传 `NaN`/`Infinity` 时会到达 `finite` 并抛 `INVALID_EVALUATOR_SPEC`，而 `createSerializableEvaluator` 先抛 `NON_JSON_NUMBER`；属于直接调用导出函数的校验不一致。
5. `src/app/persistence.js:216` 至 `:227` 的 `withStorageStatus` 对非 Error 抛出值原样 rethrow（如 `null`），测试只断言拒绝发生与状态记录，不把 `error === null` 写成应然契约。

### 3.3 允许清单与口径说明

- `src/app/charts.js`、`src/app/main.js`、`src/app/boot-watchdog.js` 仍在 `data/derived/coverage-baseline.json` 的 `unloadedFiles` 允许清单中（依赖真实 DOM，留给浏览器 smoke），本轮不加载、不修改。
- R18 尚未合并到当前 main（`b055406`），当前基线 `src/app/research` 分支为 80.72%（1126/1395）；R18 分支口径的 98.89% 不属于本轮范围。
- 本轮在 `r30-worker-dispatch-gaps.test.js` 中通过设置 `globalThis.self` 后动态导入 `analysis-worker.js` 覆盖 Worker 作用域引导块（L494 至 L501），与 `docs/coverage-report.md` 第 816 行记录的「不伪造 self」决定口径不同；该测试在独立测试进程内恢复 `globalThis.self`，不替代浏览器 smoke。`docs/coverage-report.md` 第 816 行还称 `analysis-worker.js:52` 不可达，但本轮用 JSON 安全的非数值（字符串与 `null`）已覆盖该分支，旧结论不成立；本轮不改既有文档，留待 R12 或后续文档轮次同步。

---

## 四、验证结果

| 验证 | 结果 | 备注 |
| --- | --- | --- |
| 新增测试单跑（Node 20.19.0） | 56 passed（0 failed） | `node --test src/app/tests/r30-*.test.js` |
| 定向覆盖率（`src/app/tests`，Node 20.19.0） | 330 tests，exit 0（18.3 s） | `after-app3.lcov`：`src/app` 1329/1346 = 98.74%，`src/app/workers` 507/509 = 99.61% |
| `npm test`（Node 20.19.0，`run_locked.py` 串行，含覆盖率） | **1037 tests / 1035 pass / 0 fail / 2 skipped**（552.4 s，exit 0） | 日志 `~/.capy/work/r30/npm-test.log`；lcov `after-full.lcov`；基线 979 passed + 2 skipped = 981 tests，新增 56 项 |
| `pytest validation -q`（Python 3.12） | **342 passed**（72.27 s，exit 0） | 日志 `~/.capy/work/r30/pytest.log`；当前 main（b055406，含 R19）基线为 342 passed |
| `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` | 通过 | `all manuscript number checks passed` |
| `npm run check:version` | 通过 | 应用 `6.2.1`、分析 `2.2.0`、核心 `2.0.0`、模型 `1.0.0` |
| `npm run build:core && npm run build:web` | 通过 | Core 6.2.1 / Web 构建成功；日志 `~/.capy/work/r30/audit-release.log` |
| `npm run audit:release` | 通过 | scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 93 文件；Core 7.32 MiB / Web 7.89 MiB；preset=precision |

---

## 五、前后基准

| 指标 | 改动前（main @ b055406） | 改动后（r30-app-tests） |
| --- | --- | --- |
| `src/app/tests` 测试数 | 274 | 330（+56） |
| 定向 `src/app` 分支 | 955/1002（95.31%） | 1329/1346（98.74%，`after-app3.lcov`） |
| 定向 `src/app/workers` 分支 | 357/418（85.41%） | 507/509（99.61%，`after-app3.lcov`） |
| 全量 `src/app` 分支 | 952/996（95.58%） | 1330/1347（98.74%，`after-full.lcov`） |
| 全量 `src/app/workers` 分支 | 361/419（86.16%） | 508/510（99.61%，`after-full.lcov`） |
| 生产文件 `task-protocol.js` 分支 | 116/138（84.06%） | 188/188（100%，定向 187/187） |
| 生产文件 `task-client.js` 分支 | 85/113（75.22%） | 148/149（99.33%） |
| 生产文件 `analysis-worker.js` 分支 | 156/167（93.41%） | 172/173（99.42%） |
| 生产文件 `persistence.js` 分支 | 108/122（88.52%） | 135/135（100%） |
| 生产文件 `experiment.js` 分支 | 71/78（91.03%） | 97/97（100%） |
| 生产文件 `export.js` 分支 | 8/12（66.67%） | 21/21（100%） |
| 生产文件 `catalog-loader.browser.js` 分支 | 16/22（72.73%） | 25/26（96.15%，仅 L78 不可达） |
| 生产文件 `i18n.js` 分支 | 18/19（94.74%） | 20/20（100%） |
| 应用版本 / 验证程序版本 | `6.2.1` / 不变 | `6.2.1` / 不变 |

---

## 六、红线核对

- 仅新增：`src/app/tests/r30-worker-client-gaps.test.js`、`src/app/tests/r30-worker-protocol-gaps.test.js`、`src/app/tests/r30-worker-dispatch-gaps.test.js`、`src/app/tests/r30-persistence-gaps.test.js`、`src/app/tests/r30-experiment-export-gaps.test.js`、`src/app/tests/r30-catalog-i18n-gaps.test.js`、`docs/archive/rounds/R30-optimization.md`（提交前以 `git show --stat` 核对）。
- 未改：`src/` 实现、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试文件与断言、既有文档（`README*`、`SOURCE-README.md`、`validation/README.md`、`docs/*.md` 既有文件）。
- 应用版本 `6.2.1` 不变；未安装软件；未引入依赖；未 push；工作树干净。

---

## 七、交付物

- 测试：`worktrees/r30/src/app/tests/r30-worker-client-gaps.test.js`、`r30-worker-protocol-gaps.test.js`、`r30-worker-dispatch-gaps.test.js`、`r30-persistence-gaps.test.js`、`r30-experiment-export-gaps.test.js`、`r30-catalog-i18n-gaps.test.js`。
- 文档：`worktrees/r30/docs/archive/rounds/R30-optimization.md`。
- 台账：`00-账本/R30-立项.md`、`00-账本/R30-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAQ0XFBYKM9XQ18QZK33AMTP.md`。
- 本地提交：分支 `r30-app-tests`（未 push）。

---

## 八、动态工作流与子代理状态

- 5 条只读线（A1 至 A5）：`task-client.js`、`task-protocol.js`、`analysis-worker.js`、`persistence.js` 与 `i18n.js`、`experiment.js` 与 `export.js` 与 `catalog-loader.browser.js` 与 `course.js`。
- 4 个独立复核（R1 至 R4）：R1 复核 task-client 与 task-protocol 测试；R2 复核 analysis-worker 与 app 模块测试；R3 复核 persistence 测试；R4 红线与交付质量审计。
- 汇总子代理（S）：已合并 A1 至 A5 与 R1 至 R4 发现，保留 unconfirmed 标记，给出 conclusion、verified、notCovered、options 与 recommendedPlan；其建议的文档数字更新、pytest 与 audit:release 验证、本地提交与台账/报告已由 thread 执行。
- thread 驳回与修正：见 §一「第一轮检查与驳回循环」。

---

## 九、复现命令

```bash
cd /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r30
export PATH=/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH

# 新增测试单跑
node --test src/app/tests/r30-*.test.js

# 定向覆盖率（需先看 uptime，load > 30 等待；用 run_locked.py 串行）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r05-rerun/run_locked.py \
  node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=4 \
  --test-reporter=lcov --test-reporter-destination=/Users/luna/.capy/work/r30/after-app3.lcov \
  src/app/tests

# 全量验证
/opt/anaconda3/bin/python3.12 ~/.capy/work/r05-rerun/run_locked.py npm test
/opt/anaconda3/bin/python3.12 ~/.capy/work/r05-rerun/run_locked.py /opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
npm run check:version
/opt/anaconda3/bin/python3.12 ~/.capy/work/r05-rerun/run_locked.py npm run audit:release
```

---

## 十、遗留与后续建议

1. 修复 `src/app/export.js` 的 `csvCell` 对负数值加单引号问题，并补负数值保持数值单元格的回归断言（需后续实现轮次授权）。
2. 修复 `src/app/workers/task-client.js` 的 `#pump` 重入缺陷（`#createWorker` 返回后复查 `record.settled` 与 `this.closed`），并补 workerFactory 同步 cancel/close 的回归测试。
3. 统一 `task-client.js` 对 `null` options 的校验（L97/L100 与 L151），以及 `analysis-worker.js` 的 `fitOptions` 对非 JSON 安全 spec 的校验。
4. `charts.js`、`main.js`、`boot-watchdog.js` 仍依赖真实 DOM，继续由浏览器 smoke 覆盖；如需 Node 覆盖，需先拆分 DOM 无关纯函数（需重构授权）。
5. 后续轮次可继续补 `src/app/research`（当前基线 80.72%，R18 合并后预计 98.89%）与 `src/analysis` 的剩余分支。
