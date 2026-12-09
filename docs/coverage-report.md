# Node 内置代码覆盖率：逐文件报告与短板

更新：2026-12-09。应用 `6.2.1`、分析 `2.2.0`。数据来源：`npm run test:coverage` = `node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=8`。

**项目覆盖率以 CI 为准**：GitHub Actions run `48276797698`（Node 20.19.0，无沙箱 shim）实测 **650 项 / 649 通过 / 1 跳过**，全文件 **行 90.10% / 分支 83.42% / 函数 93.96%**。本机 `NODE_OPTIONS` 注入的 4 个 WorkBuddy shim `.cjs` 会混进覆盖率报告，把本机总数拉到 90.01% / 81.95% / 93.37%（657 项全过）；那 4 个文件不属于项目，勿引用为项目覆盖率。下面逐文件表来自本机报告，需排除 `sandbox-center-runtime-kit` 行。测试数差异（657 vs 650）来自 `src/tests/real-dataset.test.js` 的 7 个依赖 gitignore 原始 XLSX 的子测试。

覆盖率描述的是**测试执行到的代码比例**，不是科学覆盖率，也不是模型有效性。所有统计覆盖率的边际/条件、同批/跨批、池内/样本外与 `DEVELOPMENT_ALREADY_VIEWED` 标注见 [预测带覆盖率研究](./prediction-band-coverage.md)。

## 从未被任何测试加载的生产文件（4 / 80）

- `src/analysis.js`：纯 re-export 桶（`export * from ./analysis/index.js`），没有可执行语句；测试直接导入下游模块。
- `src/app/boot-watchdog.js`：浏览器启动看门狗，模块顶层即读取 `document.querySelector('#app')` 并使用 DOM/timer，Node 测试环境没有 DOM。
- `src/app/charts.js`：SVG/DOM 绘图模块，依赖 `document.createElementNS` 与布局；只在真实浏览器里执行。
- `src/app/main.js`：浏览器 UI 入口，顶层绑定真实 DOM 与 Worker；Node 测试不启动完整应用外壳。

`--test-coverage-include` 只能把未加载文件计为 0%，不能代替加载它们。这 4 个文件里只有 `boot-watchdog.js` / `charts.js` / `main.js` 需要 DOM 无关拆分；`analysis.js` 无需单独测试。

## 逐文件覆盖率（80 个生产文件）

| 文件 | 行 % | 分支 % | 函数 % | 状态 |
| --- | ---: | ---: | ---: | --- |
| `src/analysis.js` | — | — | — | **未加载** |
| `src/analysis/analysis-manifest.js` | 93.59 | 60.75 | 100.00 | 已加载 |
| `src/analysis/analysis-plan.js` | 89.95 | 68.64 | 100.00 | 已加载 |
| `src/analysis/capability.js` | 99.05 | 94.85 | 100.00 | 已加载 |
| `src/analysis/condition-match.js` | 92.57 | 87.50 | 90.00 | 已加载 |
| `src/analysis/dataset-import.js` | 84.20 | 85.56 | 97.87 | 已加载 |
| `src/analysis/dataset-quality.js` | 90.88 | 87.39 | 100.00 | 已加载 |
| `src/analysis/distributions.js` | 84.91 | 74.73 | 90.91 | 已加载 |
| `src/analysis/fingerprint.js` | 77.25 | 88.89 | 100.00 | 已加载 |
| `src/analysis/fitting.js` | 87.46 | 68.64 | 100.00 | 已加载 |
| `src/analysis/growth-comparison.js` | 94.80 | 91.69 | 99.04 | 已加载 |
| `src/analysis/identifiability.js` | 91.10 | 87.90 | 96.55 | 已加载 |
| `src/analysis/index.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/analysis/kill-workflow.js` | 97.77 | 80.25 | 96.89 | 已加载 |
| `src/analysis/likelihood.js` | 87.42 | 69.14 | 85.00 | 已加载 |
| `src/analysis/metrics.js` | 78.64 | 61.64 | 94.12 | 已加载 |
| `src/analysis/model-evaluator.js` | 82.63 | 74.71 | 96.15 | 已加载 |
| `src/analysis/monte-carlo.js` | 75.23 | 51.39 | 80.95 | 已加载 |
| `src/analysis/od-observation-model.js` | 81.46 | 58.97 | 93.33 | 已加载 |
| `src/analysis/optimizers.js` | 89.82 | 81.93 | 97.92 | 已加载 |
| `src/analysis/parameter-scan.js` | 75.16 | 60.47 | 90.00 | 已加载 |
| `src/analysis/parameter-space.js` | 83.13 | 76.77 | 78.26 | 已加载 |
| `src/analysis/predictive-diagnostics.js` | 93.08 | 84.68 | 100.00 | 已加载 |
| `src/analysis/random.js` | 75.26 | 84.00 | 78.95 | 已加载 |
| `src/analysis/replay-warning-equivalence.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/analysis/research-replay.js` | 99.51 | 94.59 | 100.00 | 已加载 |
| `src/analysis/research-upgrade.js` | 97.75 | 88.96 | 95.83 | 已加载 |
| `src/analysis/research-workflow.js` | 92.54 | 78.38 | 96.69 | 已加载 |
| `src/analysis/residual-dependence.js` | 93.96 | 62.07 | 100.00 | 已加载 |
| `src/analysis/residuals.js` | 90.71 | 82.69 | 83.33 | 已加载 |
| `src/analysis/sensitivity-local.js` | 75.10 | 50.94 | 71.43 | 已加载 |
| `src/analysis/sensitivity-morris.js` | 89.84 | 78.38 | 89.47 | 已加载 |
| `src/analysis/sensitivity-sobol.js` | 94.02 | 86.84 | 100.00 | 已加载 |
| `src/analysis/split.js` | 88.93 | 72.50 | 96.43 | 已加载 |
| `src/analysis/validation.js` | 78.15 | 63.31 | 85.00 | 已加载 |
| `src/analysis/version.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/app/boot-watchdog.js` | — | — | — | **未加载** |
| `src/app/catalog-loader.browser.js` | 92.59 | 72.73 | 100.00 | 已加载 |
| `src/app/charts.js` | — | — | — | **未加载** |
| `src/app/course.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/app/experiment.js` | 83.99 | 90.00 | 89.66 | 已加载 |
| `src/app/export.js` | 77.42 | 66.67 | 62.50 | 已加载 |
| `src/app/i18n.js` | 99.73 | 46.15 | 71.43 | 已加载 |
| `src/app/main.js` | — | — | — | **未加载** |
| `src/app/persistence.js` | 96.04 | 88.52 | 89.16 | 已加载 |
| `src/app/research/charts.js` | 99.39 | 90.00 | 100.00 | 已加载 |
| `src/app/research/controller.js` | 79.64 | 77.49 | 87.27 | 已加载 |
| `src/app/research/dataset-loader.js` | 95.00 | 68.14 | 100.00 | 已加载 |
| `src/app/research/export.js` | 99.26 | 92.47 | 100.00 | 已加载 |
| `src/app/research/research-worker.js` | 69.44 | 81.82 | 66.67 | 已加载 |
| `src/app/research/state.js` | 99.13 | 75.47 | 93.75 | 已加载 |
| `src/app/research/view.js` | 99.33 | 76.72 | 93.81 | 已加载 |
| `src/app/research/xlsx-import.js` | 93.86 | 70.31 | 100.00 | 已加载 |
| `src/app/ui-state.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/app/version.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/app/workers/analysis-worker.js` | 83.23 | 64.62 | 92.86 | 已加载 |
| `src/app/workers/task-client.js` | 81.28 | 75.22 | 68.57 | 已加载 |
| `src/app/workers/task-protocol.js` | 92.12 | 83.21 | 93.33 | 已加载 |
| `src/cli/catalog.js` | 93.18 | 100.00 | 85.71 | 已加载 |
| `src/cli/info.js` | 100.00 | 38.10 | 100.00 | 已加载 |
| `src/cli/io.js` | 80.42 | 64.52 | 94.12 | 已加载 |
| `src/cli/main.js` | 93.06 | 72.09 | 88.46 | 已加载 |
| `src/cli/qc.js` | 78.10 | 33.33 | 57.14 | 已加载 |
| `src/cli/replay.js` | 100.00 | 18.18 | 100.00 | 已加载 |
| `src/cli/research.js` | 87.32 | 40.00 | 100.00 | 已加载 |
| `src/cli/serve.js` | 28.36 | 100.00 | 0.00 | 已加载 |
| `src/cli/simulate.js` | 86.44 | 64.62 | 100.00 | 已加载 |
| `src/cli/task.js` | 100.00 | 50.00 | 100.00 | 已加载 |
| `src/experiment/run-manifest.js` | 73.39 | 79.17 | 83.33 | 已加载 |
| `src/model.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/model/errors.js` | 68.97 | 75.00 | 66.67 | 已加载 |
| `src/model/index.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/model/observe.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/model/protocol.js` | 75.94 | 82.61 | 100.00 | 已加载 |
| `src/model/regoes-logistic-v1.js` | 86.44 | 85.29 | 100.00 | 已加载 |
| `src/model/simulate-piecewise.js` | 86.32 | 80.00 | 100.00 | 已加载 |
| `src/model/units.js` | 77.31 | 80.00 | 85.71 | 已加载 |
| `src/model/validate.js` | 61.86 | 85.71 | 75.00 | 已加载 |
| `src/model/version.js` | 100.00 | 100.00 | 100.00 | 已加载 |
| `src/registry/resolve.js` | 82.55 | 79.17 | 100.00 | 已加载 |

## 未覆盖分支 Top 20（按分支覆盖率升序）

| 文件 | 分支 % | 行 % | 函数 % | 目录 |
| --- | ---: | ---: | ---: | --- |
| `src/cli/replay.js` | 18.18 | 100.00 | 100.00 | src/cli |
| `src/cli/qc.js` | 33.33 | 78.10 | 57.14 | src/cli |
| `src/cli/info.js` | 38.10 | 100.00 | 100.00 | src/cli |
| `src/cli/research.js` | 40.00 | 87.32 | 100.00 | src/cli |
| `src/app/i18n.js` | 46.15 | 99.73 | 71.43 | src/app |
| `src/cli/task.js` | 50.00 | 100.00 | 100.00 | src/cli |
| `src/analysis/sensitivity-local.js` | 50.94 | 75.10 | 71.43 | src/analysis |
| `src/analysis/monte-carlo.js` | 51.39 | 75.23 | 80.95 | src/analysis |
| `src/analysis/od-observation-model.js` | 58.97 | 81.46 | 93.33 | src/analysis |
| `src/analysis/parameter-scan.js` | 60.47 | 75.16 | 90.00 | src/analysis |
| `src/analysis/analysis-manifest.js` | 60.75 | 93.59 | 100.00 | src/analysis |
| `src/analysis/metrics.js` | 61.64 | 78.64 | 94.12 | src/analysis |
| `src/analysis/residual-dependence.js` | 62.07 | 93.96 | 100.00 | src/analysis |
| `src/analysis/validation.js` | 63.31 | 78.15 | 85.00 | src/analysis |
| `src/cli/io.js` | 64.52 | 80.42 | 94.12 | src/cli |
| `src/app/workers/analysis-worker.js` | 64.62 | 83.23 | 92.86 | src/app/workers |
| `src/cli/simulate.js` | 64.62 | 86.44 | 100.00 | src/cli |
| `src/app/export.js` | 66.67 | 77.42 | 62.50 | src/app |
| `src/app/research/dataset-loader.js` | 68.14 | 95.00 | 100.00 | src/app/research |
| `src/analysis/analysis-plan.js` | 68.64 | 89.95 | 100.00 | src/analysis |

### 优先处理的分支族

1. **`src/app/research/xlsx-import.js`**：错误码分支（`XLSX_TOO_WIDE`、`XLSX_CORRUPT`、解压失败、越界路径）是稳定契约，应逐个加 fixture，不能只测 happy path。
2. **`src/cli/*`**：分支大多是参数校验与错误退出码。按参数组合补表驱动测试，成本低于改生产代码。
3. **分析层退化分支**：重点覆盖空输入、单曲线、NaN/Infinity、时间不单调、重复时间点、校准单元不足返回 `radius: null`。`growth-comparison.js` 的早退路径属于这一类。

## 目录级下限（建议，尚未设为门禁）

| 目录 | 建议下限 | 说明 |
| --- | --- | --- |
| `src/analysis/` | 行 75 / 分支 60 | 退化分支多，先补空输入与秩不足 |
| `src/cli/` | 行 85 / 分支 50 | 参数校验分支密集 |
| `src/model/` | 行 85 / 分支 80 | 已有较好基础 |
| `src/app/research/` | 行 85 / 分支 65 | 先拆 DOM 无关纯函数 |
| `scripts/benchmarks/` | 行 95 / 分支 80 | 新研究模块已达标 |

## 浏览器端测试策略

`src/app/charts.js`、`src/app/main.js`、`src/app/boot-watchdog.js` 的顶层 DOM 依赖让它们无法在 Node 里加载。建议把纯计算部分（刻度计算、颜色映射、序列化、状态判断）抽成不引用 `document` 的独立模块，再在 Node 里直接测；DOM 装配保留在薄壳里由浏览器 smoke 测试覆盖。这一步**不改变任何科学结果或契约**，但需要明确的重构授权。

## 变异测试：断言强度核验（项目外运行）

在项目外的临时目录复制 `prediction-coverage.js`、`random.js` 与测试文件，对四个关键函数做 5 个语义变异，再跑同一份测试。**5 / 5 全部被捕获**：

| 变异 | 结果 |
| --- | --- |
| `requiredCalibrationUnits` 的 `<=` 改成 `<` | 捕获 |
| 次序统计量 `Math.ceil` 改成 `Math.floor` | 捕获 |
| Wilson 区间默认 z `1.959963984540054` 改成 `1.0` | 捕获（新增精确值回归后） |
| Beta 均值 `alpha/total` 改成 `beta/total` | 捕获 |
| 半径取第 q 次序统计量改成取最小分数 | 捕获 |

第一轮 Wilson 的 z 变异**存活**，说明原测试只检查区间包含关系、不足以约束常数。已补一条闭式精确值断言（`wilsonInterval(8,10)` 下界 `0.49016247153664183`、上界 `0.9433178485456247`）后捕获。变异脚本不入库，不引入运行时依赖。

## CI 与慢测试治理

原有工作流：`deploy-pages.yml` 在 Node 20.19.0 跑 `npm run build:public`（含 `check:syntax` / `check:version` / `test:release`），`validate-python.yml` 跑 Python 验证；**两者都不跑 `npm run check` 或 `npm run test:coverage`**。

新增 `.github/workflows/coverage.yml`：push 到 main、PR 与手动触发时跑 `npm run test:coverage`，上传文本报告为 artifact，**不设门禁**。已在本地用 `node@20.19.0` 实测 `--experimental-test-coverage` 与 `--test-concurrency=8` 均可用并通过测试。

非插桩下各慢文件单独耗时（秒）：

| 文件 | 耗时 |
| --- | ---: |
| `scripts/tests/generate-example-research.test.js` | 29 |
| `src/app/tests/research-api-integration.test.js` | 11 |
| `scripts/tests/release.test.js` | 135 |
| `src/analysis/tests/kill-workflow.test.js` | 128 |
| `src/analysis/tests/research-replay.test.js` | 190 |

插桩后 `release.test.js` 的 `rejects CV score` 单项曾耗时 936 秒：默认并发下 22 分钟耗尽宿主沙箱 capability，3 个文件因 600 秒预算超时被判失败，覆盖率报告未生成。这不是断言失败。加 `--test-concurrency=8` 后全套 9 分钟内完成。

治理顺序：① 固定并发度（已完成）；② 把 `release.test.js` 的每个篡改用例拆成独立子测试，避免单点 600 秒预算吞掉整个文件；③ `kill-workflow.test.js` 与 `research-replay.test.js` 按场景分组拆文件；④ 继续用 `--test-timeout=600000` 而不是放宽断言。


## 附：抖动实测（同一提交、不同运行之间的差异）

### 样本

对同一份代码（提交 `5005731`，其间只改过 md 与测试）重复运行 `npm run test:coverage`，Node 20.19.0，CI 无沙箱注入。

| 运行 | 结论 | 测试数 | 行 / 分支 / 函数 | 用时 |
| --- | --- | ---: | --- | ---: |
| `48276797698` | success | 650 | 90.10 / 83.42 / 93.96 | 成功 |
| `48279104947` | success | 650 | 90.09 / 83.43 / 93.96 | 8m57s |
| `48282189460` | success | 650 | **90.08 / 83.32 / 93.96** | 9m02s |
| `48282204682` | **failure** | 637 | 86.55 / 82.24 / 92.61 | 10m23s |
| `48282219539` | **failure** | 632 | 54.33 / 75.47 / 69.63 | 10m22s |
| 本地冻结树（`git archive 5005731`），并发 4 | success | 650 | **90.06 / 83.30 / 93.96** | 8m00s |

### 结论一：完成的运行之间，聚合抖动很小

- 行：90.06 – 90.10（**0.04pp**，含本地一次）
- 分支：83.30 – 83.43（**0.13pp**）
- 函数：93.96（不动）

因此门禁的抖动项取 **0.2pp**（覆盖实测 0.13pp 并留余量），而不是 0.1pp。本地与 CI 的差别含操作系统与 `Intl` 实现差异，只能作量级参考，不能与 CI 数字混引。

### 结论二：未完成的运行会把覆盖率打穿，且不是回归

`48282204682` 与 `48282219539` 的失败原因是两个文件超时：

```
not ok 26 - src/analysis/tests/kill-workflow.test.js
  error: 'test timed out after 600000ms'
not ok 38 - src/analysis/tests/research-replay.test.js
  error: 'test timed out after 600000ms'
```

一旦这两个文件超时，它们覆盖的代码就完全不计入，行覆盖从 90.08 掉到 86.55，最坏一次掉到 **54.33**。**这不是覆盖率回归，是测试没跑完。** 任何只比较百分比的门禁都会在这里误报，而且是灾难性误报。

因此门禁增加了一条独立规则：读取 runner 自己的 `# tests` / `# fail`，与基线记录的 `expectedTests` 比较；不匹配或有失败时只报 `suite-incomplete`，**跳过全部下限比较**。先修超时，再谈覆盖率。

同一提交三次 `workflow_dispatch` 的结果是 **1 成功 / 2 失败**，说明这两个文件的 600 秒预算处在边界上，不是偶发环境噪声。

### 结论三：单文件抖动远大于聚合抖动

两次可比运行的 174 个文件中，只有 2 个数值变化：

| 文件 | 行 | 分支 | 变化 |
| --- | ---: | ---: | --- |
| `scripts/lib/release-utils.js` | 96.23 → 96.23 | 61.76 → **67.74** | 分支 **+5.98pp** |
| `src/analysis/research-workflow.js` | 92.91 → 92.54 | 78.76 → 78.38 | 行 −0.37pp，分支 −0.38pp |

> 单文件可达 6pp，聚合只有 0.11pp。所以门禁必须按**目录**设下限：按文件设会立刻误报，按聚合设又放过单文件回归。

翻转原因在 `scripts/lib/release-utils.js` 的 `listFiles()`：`entry.isDirectory()` / `entry.isFile()` 之外的 `else` 分支（符号链接与特殊文件）以及 `formatBytes()` 的量级阈值，都取决于**遍历时发布树里存在哪些文件**，而测试并发度固定为 8。这不是未固定种子，是**文件系统状态与并发顺序耦合**。

**处理决定**：不改。钉死它需要给发布树加锁或串行化遍历，会让发布审计在真实使用中变慢，收益只是让数字好看。抖动由目录级下限 + 0.2pp 容差吸收。保留理由记录在此，而不是悄悄把测试改绿。

### 结论四：墙钟时间的方差同样需要治理

| 场景 | 用时 |
| --- | ---: |
| CI 整套，顺利 | 8m57s – 9m02s |
| CI 整套，两个文件超时 | 10m22s – 10m23s |
| 本地 `scripts/tests/release.test.js` 单文件插桩 | 5m42s（用户态 331s） |
| 本地整套，冻结树，**并发 4** | **8m00s，650 项全过** |
| 本地整套，并发 8 | 未取得结论（运行被提前终止，不能据此判断不收敛） |

**更正**：本轮早些时候曾把"本地整套跑不完"记为限制，那是错的——并发 4 的冻结树 8 分钟就跑完了 650 项。之前的判断来自两次被中途终止的运行，不构成证据，此处撤回。

真正成立的事实是：**CI 的 2 核 runner 在并发 8 下，两个文件会撞 600 秒文件预算**（5 次运行中 3 次），而本地并发 4 不撞。因此治理方向有两条，且可以先用低成本那条：把 CI 的 `--test-concurrency` 降到 4 观察是否消除超时；无效再拆文件（见 [维护说明](./maintenance.md) 第 5 节）。

支持这个方向的直接证据：本地并发 4 下最慢的**单个**测试是 355 秒（Stage 6 release 审计），而两个超时文件里最重的测试分别是 96 秒（`research-replay`）与 81 秒（`kill-workflow`）——**没有一个单测接近 600 秒**。超时是并发争抢把整个文件推过 600 秒，不是某个测试本身慢。

## 附：被跳过的准入测试（7 个子测试）

`src/tests/real-dataset.test.js` 在公开检出里显示为 **1 条 skipped**，实际它内部有 **7 个子测试**一条都没注册。原因是结构性的：整个文件是**一个**顶层 `test()`，缺文件时先 `t.skip(...)` 再 `return`，子测试的 `t.test` 根本没执行到。

```js
if (workbookAvailability.every((exists) => !exists)) {
  t.skip("Optional Figshare source workbooks are not included in the public repository; ...");
  return;                       // ← 7 个子测试从这里被跳过
}
```

跳过是**显式**的（带原因文案），不是静默：这点符合要求。但代价是 CI 只记 1 条 skipped，7 条断言从计数里消失，而日志里只有一行文案。

### 7 个子测试各自保护的代码路径

| # | 子测试 | 保护的生产路径 | 能否用已入库夹具替代 |
| --- | --- | --- | --- |
| 1 | reader exposes exact selected workbook cells and source numeric tokens | `scripts/lib/xlsx-reader.js`：`getCell().rawValue`、`getValue()`、`sheetNames`、列字母映射 | 能（合成工作簿即可，但要另写夹具） |
| 2 | composition and evaluation join exactly by Label | `worksheetRecords`、`uniqueRecordMap`、按 Label / Assay ID / Condition ID 三键连接 | 能（需导出 `extractWorkbookData`） |
| 3 | independent extraction is deterministic and matches the bundled artifacts | `extractFigshareDataset` 全链路 + `checksums.normalizedDataSha256` | **不能**：断言的是"真实字节产出已入库产物" |
| 4 | all 528 normalized values are exact source cell parses with no OD-to-CFU conversion | 取值解析（不转换 OD→CFU） | **不能**：断言的是真实单元格的原始数值 |
| 5 | complete independent units are split without leakage | training/validation 角色分配与泄漏检查 | 能（合成数据也能验证不泄漏） |
| 6 | conditions preserve the full source composition and explicit experimental semantics | `mediumCompositionFromRecord`、`buildConditions` | 能（合成成分表也能验证字段保留） |
| 7 | generated JSON and CSV independently pass the strict importer and are identical | `importObservationDataset` 的 JSON/CSV 双路一致 | 能，且已部分被 `dataset-import` 测试覆盖 |

### 两条路线的评估与推荐

**(i) 用已入库的 `validation/datasets` 与 `data/fixtures` 小样本覆盖同一路径。**
可行，且对 #1、#2、#5、#6、#7 是够的：这些断言的是"路径通不通、字段留不留、有没有泄漏"，合成数据同样能证伪。成本是要把 `extractWorkbookData` 从 `scripts/extract-figshare-bw25113.js` 导出，并另写一个 12 列 × 44 行的合成工作簿夹具。

**(ii) 另起 report-only 的 `coverage-with-raw` job，下载三份 XLSX 并校验字节数 + MD5。**
`npm run data:acquire:figshare` 已经自带校验（`verifySourceBuffer` 比对字节数与 MD5），数据是 CC BY 4.0。代价实测：三份文件共 **4.2 MB**（752 KB + 981 KB + 2.5 MB），下载加校验在本机约 3 秒，CI 上估 10–20 秒；7 个子测试本身约 2 秒。总增量远小于一次普通测试。

### 推荐：(i) 与 (ii) 都要，但分工明确

- **(i) 负责"路径存在"**：#1、#2、#5、#6、#7 用合成夹具在每次 CI 上跑，不依赖下载。
- **(ii) 负责"真实字节 → 已入库产物"**：#3、#4 这两条**本质上不可替代**。它们的价值恰恰是"这 752 KB 的真实工作簿经过这套代码，必须产出与 `data/datasets/` 里逐字节一致的结果"；换成合成数据，断言的就变成了自己编的数，等于把准入检查降级成自证。

因此不建议用 (i) 取代 (ii)，也不建议用 (ii) 取代 (i)：前者会丢掉唯一的真实数据回归，后者会让 CI 依赖外网下载。**跳过必须在日志里带原因**——现状已满足，但建议把原因同时写进 job summary，否则"1 skipped"在界面上看不出是什么。

> 本轮状态：分析完成，**(i) 与 (ii) 均未实现**。原因见本轮报告——插桩下整套不收敛的问题（两个文件在 600 秒预算上掷硬币）必须先解决，否则新增 job 只会放大不确定性。
