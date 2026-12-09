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

