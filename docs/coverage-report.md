# Node 内置代码覆盖率：逐文件报告与短板

更新：2026-12-25（新增当前基线快照；逐文件表保留 2026-12-09 历史快照）。应用 `6.2.4`、分析 `2.2.0`。6.2.4 未重跑覆盖率；数据来源：`npm run test:coverage` = `node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=8`。

## 当前基线快照（2026-12-25，main @ 1221907；R11/R13 合并前）

**项目覆盖率以 CI 为准**：该快照对应的 main CI run `51646160910`（2026-12-24，commit `1221907`，Node 20.19.0；R11/R13 合并前）实测 **981 tests / 979 通过 / 0 失败 / 2 跳过**，gate `overall`（10 个受跟踪目录，188 files）**行 93.44% / 分支 88.16% / 函数 95.54%**（`branchesHit 10577 / branchesFound 11997`，`linesFound 47240`）。gate 为 report-only，本次报 2 个 `new-unloaded-file` failure（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）与 1 个 warning `tests-exceed-expected`（981 vs 基线 977）。

该快照记录的基线 `data/derived/coverage-baseline.json`（schema 1.1.0，Node v20.19.0；R11 合并前）：**102 个生产文件**，`expectedTests 977`，`overall` **行 94.39% / 分支 88.12% / 函数 95.75%**（185 files，`linesFound 46140`，`branchesHit 10432 / branchesFound 11838`）。基线 `overall` 与 CI gate `overall` 口径相同（只覆盖受跟踪目录），但数字来自不同运行；runner 的 `all files` 行还含 `bin/` 与 `scripts/` 根下文件，不能与 gate `overall` 互换引用（该快照 CI 的 runner `all files` 为 91.79 / 87.80 / 94.61）。该快照 CI 实际未加载 10 项：基线白名单 8 项 + `scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`。R11/R13 已合并（`origin/r11-tests` @ `b62f1bf`）：`data/derived/coverage-baseline.json` 的 `expectedTests` 已对齐到 **1061**，Node **1061 tests（1059 pass + 2 skipped）**、pytest **420 passed**、JS **226** 文件；本快照仍按 main @ 1221907 记录 977/981/225 作为 R11/R13 合并前历史。

| 目录 | 基线 files（生产/测试） | 基线 行/分支/函数 % | 基线 hits/found | 最新 CI 分支 % / hit/found |
| --- | --- | --- | --- | --- |
| `src/analysis` | 78（35/43） | 95.09 / 88.55 / 96.66 | 6302 / 7117 | 88.69 / 6334 / 7142 |
| `src/app` | 32（8/24） | 98.50 / 95.58 / 94.53 | 952 / 996 | 95.52 / 960 / 1005 |
| `src/app/research` | 8（8/0） | 92.44 / 80.72 / 95.55 | 1126 / 1395 | 80.73 / 1144 / 1417 |
| `src/app/workers` | 3（3/0） | 91.34 / 86.16 / 87.85 | 361 / 419 | 86.16 / 361 / 419 |
| `src/cli` | 18（10/8） | 97.14 / 93.74 / 96.55 | 449 / 479 | 93.75 / 450 / 480 |
| `src/model` | 9（9/0） | 81.00 / 85.00 / 87.88 | 102 / 120 | 84.30 / 102 / 121 |
| `src/registry` | 1（1/0） | 82.55 / 79.17 / 100.00 | 38 / 48 | 79.17 / 38 / 48 |
| `src/experiment` | 1（1/0） | 73.39 / 79.17 / 83.33 | 19 / 24 | 79.17 / 19 / 24 |
| `src` | 11（2/9） | 69.70 / 95.59 / 78.95 | 65 / 68 | 93.15 / 68 / 73 |
| `scripts/benchmarks` | 24（13/11） | 91.83 / 86.86 / 96.47 | 1018 / 1172 | 86.83 / 1101 / 1268 |
| **overall** | **185**（`files` 102 生产） | **94.39 / 88.12 / 95.75** | **10432 / 11838** | **88.16 / 10577 / 11997** |

> 来源：R11 合并前的 `data/derived/coverage-baseline.json` 快照（只读）；run `51646160910` gate 日志（覆盖率审计 `00-账本/覆盖率审计-2026-12-25.md` 核验）。`src` 行 69.70% 含 `src/tests/real-dataset.test.js` 15.21%（7 个子测试在缺载荷时跳过），不是生产代码信号。R11 已合并，`expectedTests` 已对齐到 **1061**（`docs/archive/rounds/R11-optimization.md`）；本快照仍按 main @ 1221907 的 `coverage-baseline.json` 记录 977 作为历史。

## 2026-12-09 历史快照（逐文件表与当时 CI）

**以下为 2026-12-09 快照**：GitHub Actions run `48276797698`（Node 20.19.0，无沙箱 shim）实测 **650 项 / 649 通过 / 1 跳过**，全文件 **行 90.10% / 分支 83.42% / 函数 93.96%**。本机诊断口径包含 4 个外部注入文件，不属于项目代码；逐文件表来自本机报告，解读时应排除 `sandbox-center-runtime-kit` 行。测试数差异（657 vs 650）来自 `src/tests/real-dataset.test.js` 的 7 个依赖 gitignore 原始 XLSX 的子测试。

覆盖率描述的是**测试执行到的代码比例**，不是科学覆盖率，也不是模型有效性。所有统计覆盖率的边际/条件、同批/跨批、池内/样本外与 `DEVELOPMENT_ALREADY_VIEWED` 标注见 [预测带覆盖率研究](./prediction-band-coverage.md)。

## 从未被任何测试加载的文件（8 / 13，其余 5 个已在本轮补上测试）

> 本节为 2026-12-09 快照；当前基线见顶部「当前基线快照（2026-12-25，main @ 1221907）」。

`data/derived/coverage-baseline.json` 的 `unloadedFiles` 是"允许未加载"的白名单。本轮之前它只有 13 个文件名，没有一条理由；门禁只检查"集合不再变大"，不检查"为什么在这里"。A3 之后白名单只剩 8 项，每项都有书面理由，理由与白名单由 `scripts/tests/unloaded-files.test.js` 互相钉死：白名单多一项、少一项，或本节附录漏写一行理由，测试都会失败。

8 项里两项缺的是**数据载荷或原始工作簿**（`data/raw` 被 `.gitignore` 排除），五项缺的是**浏览器与 DOM**；其中 `scripts/clean-dist.js` 属于第三种情况——测试有，但只能跑副本，覆盖率记在临时路径上。逐项依据、以及本轮补上测试的 5 个文件各自钉住了什么，见 [附：13 个从未加载文件的处置（A3）](#附13-个从未加载文件的处置a3)。

`--test-coverage-include` 只能把未加载文件计为 0%，不能代替加载它们。载荷到位时 `audit-data.js` 由 `npm run check` 执行——A5 已在本机实测通过，并新增 `.github/workflows/real-dataset.yml` 每周带载荷跑一次（见 [维护说明](./maintenance.md)）；面板重建可复现性仍属未做项；DOM 三项需要先把 DOM 无关逻辑拆出来，那是应用启动路径的改动，不在本轮范围。

## 逐文件覆盖率（2026-12-09 快照，80 个生产文件）

下表是 **2026-12-09 的快照**（来源见本节开头），除 `src/analysis.js` 一行按 A3 的实测结果更新外未逐行重写；A3 之后 `unloadedFiles` 的当前状态以本节上方的说明与 A3 附录为准。当前基线为 102 个生产文件，逐文件数字以 `data/derived/coverage-baseline.json` 与最新 CI artifact 为准，不能用本表引用当前值。

| 文件 | 行 % | 分支 % | 函数 % | 状态 |
| --- | ---: | ---: | ---: | --- |
| `src/analysis.js` | 100.00 | 100.00 | 100.00 | 已加载（A3 补测） |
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

真正成立的事实是：**CI 在并发 8 下，两个文件会撞 600 秒文件预算**——截至 `de7926d`，并发 8 共 14 次运行，5 次有文件未跑完（见下一节的表 A）。本地并发 4 不撞。

**更正**：本节早先写作"2 核 runner"。`nproc` 直到提交 `f378306` 才被工作流记录，此前 14 次运行都没有记录过核数；`f378306` 之后每一次记录到的都是 `nproc=4`（内存 15.7–16.0 GB）。因此"2 核"没有任何观测支持，已删除，改为只陈述实测到的 `nproc=4`。

治理方向有两条，先做低成本那条：把 CI 的 `--test-concurrency` 降下来观察是否消除超时；无效再拆文件。降多少不靠猜，见下一节的扫描与验收。

支持这个方向的直接证据：本地并发 4 下最慢的**单个**测试是 355 秒（Stage 6 release 审计），而两个超时文件里最重的测试分别是 96 秒（`research-replay`）与 81 秒（`kill-workflow`）——**没有一个单测接近 600 秒**。超时是并发争抢把整个文件推过 600 秒，不是某个测试本身慢。

## 附：并发度实验（8 → 2）

### 协议

先在同一提交上把 `--test-concurrency` 扫过 {2, 4} × 3 次（`workflow_dispatch`，`experiment=true`，`fail-fast: false`），取**最小的全绿并发**；再在该并发上连续跑 5 次验收，标准是 **5/5 绿、0 cancelled、总时长 < 15 分钟**。任一条不满足就不采用，保留原设置并如实记录。每次运行都打印 `nproc`、`free -m`、`node -v`。

"绿"指 runner 退出状态为 0（`fail=0`、`cancelled=0`）。门禁本身是 report-only，不参与"绿"的判定，它的问题单独记在下面的观测 5。

### 表 A：并发 8 的完整历史（截至 `de7926d`）

同一套测试，14 次运行，**9 成功 / 5 失败**。失败全部是文件撞 600 秒预算，不是断言失败。

| run | 提交 | 结果 | 测试数 | cancelled | 行 / 分支 / 函数 | job 墙钟 |
| --- | --- | --- | ---: | ---: | --- | ---: |
| `48276797698` | `7a460ba` | success | 650 | 0 | 90.10 / 83.42 / 93.96 | 10m03s |
| `48279104947` | `5005731` | success | 650 | 0 | 90.09 / 83.43 / 93.96 | 9m00s |
| `48282189460` | `5005731` | success | 650 | 0 | 90.08 / 83.32 / 93.96 | 9m02s |
| `48282204682` | `5005731` | **failure** | 637 | 2 | 86.55 / 82.24 / 92.61 | 10m23s |
| `48282219539` | `5005731` | **failure** | 632 | 3 | 54.33 / 75.47 / 69.63 | 10m22s |
| `48285201567` | `b241711` | success | 720 | 0 | 90.47 / 84.20 / 94.20 | 9m13s |
| `48287001283` | `d0a0638` | success | 720 | 0 | 90.45 / 84.18 / 94.20 | 7m17s |
| `48288335354` | `59cdfd9` | **failure** | 708 | 2 | 87.00 / 82.96 / 92.97 | 10m22s |
| `48290363570` | `85a6648` | success | 724 | 0 | 90.44 / 83.95 / 94.21 | 7m16s |
| `48291687950` | `a8b7a57` | **failure** | 713 | 1 | 90.38 / 83.46 / 94.08 | 10m23s |
| `48292606019` | `cc550d1` | success | 724 | 0 | 90.50 / 84.22 / 94.21 | 8m34s |
| `48292637315` | `a9f4a3a` | **failure** | 708 | 3 | 86.98 / 83.15 / 92.88 | 10m22s |
| `48309089748` | `f378306` | success | 725 | 0 | 90.53 / 84.29 / 94.21 | 9m02s |
| `48312154731` | `de7926d` | success | 725 | 0 | 90.50 / 84.25 / 94.21 | 9m19s |

成功的 9 次墙钟 7m16s–10m03s，失败的 5 次 10m22s–10m23s：失败更慢，因为它在等 600 秒预算耗尽。失败的 5 次测试数分别少 **13 / 18 / 12 / 7 / 12** 项（相对当时的应有项数 650 / 650 / 720 / 720 / 720）。所以并发 8 不是必坏，而是**会掷硬币**。

### 表 B：扫描（run `48309186769`，提交 `f378306`）

6 个 job 同时起跑，每个 job 一台独立 runner。全部记录到 `nproc=4`、`mem_total_mb` 15700–15983、`node=v20.19.0`。

| 并发 | 重复 | 退出 | 测试数 | cancelled | 超时文件 | 测试步骤 | job 墙钟 | 行 / 分支 / 函数 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 2 | 1 | 0 | 725 | 0 | 0 | 890s | **15m02s** | 90.51 / 84.16 / 94.21 |
| 2 | 2 | 0 | 725 | 0 | 0 | 493s | 8m23s | 90.48 / 84.20 / 94.21 |
| 2 | 3 | 0 | 725 | 0 | 0 | 609s | 10m21s | 90.50 / 84.22 / 94.21 |
| 4 | 1 | 0 | 725 | 0 | 0 | 495s | 8m34s | 90.53 / 84.28 / 94.21 |
| 4 | 2 | 0 | 725 | 0 | 0 | 534s | 9m07s | 90.49 / 84.21 / 94.21 |
| 4 | 3 | **1** | 720 | 2 | 2（日志里 4 行，去重后 2 个文件） | 696s | 11m49s | 87.12 / 83.28 / 92.97 |

并发 4 是 **2/3 绿**，不是全绿，因此不能采用；并发 2 是 **3/3 绿**，是扫描里最小的全绿值。**但并发 2 的第 1 次 job 墙钟是 15m02s，已经越过 15 分钟 2 秒**——测试步骤 890 秒本身没越线，加上 checkout / setup / 门禁 / 上传就越了。

### 表 C：验收（提交 `de7926d`，并发 2，连续 5 次）

5 次都由 runner **自然结束**（运行状态 success，无取消记录，未手动终止）。

| run | 退出 | 测试数 | cancelled | 测试步骤 | job 墙钟 | 行 / 分支 / 函数 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `48312165343` | 0 | 725 | 0 | 828s | 14m05s | 90.50 / 84.27 / 94.21 |
| `48312183861` | 0 | 725 | 0 | 561s | 9m38s | 90.48 / 84.24 / 94.21 |
| `48312203081` | 0 | 725 | 0 | 529s | 9m07s | 90.52 / 84.24 / 94.21 |
| `48312220221` | 0 | 725 | 0 | 618s | 10m39s | 90.53 / 84.29 / 94.21 |
| `48312240068` | 0 | 725 | 0 | 610s | 10m30s | 90.51 / 84.18 / 94.21 |

5/5 绿、0 cancelled、最慢 14m05s（job 墙钟）——三条验收标准全部满足。

改完默认值之后的第一次 push 运行 `48340122764`（提交 `aa8167c`）是第 6 次连续绿：`CONCURRENCY: 2`（说明回退值生效）、`nproc=4`、725 项、`fail=0`、`cancelled=0`、90.53 / 84.28 / 94.21、job 墙钟 14m53s、门禁 `OK`。

### 观测

1. **并发 2 的 8 次运行（表 B 的 3 次 + 表 C 的 5 次）全部 `cancelled=0`、`fail=0`、725 项。** 并发 4 的 3 次里 1 次丢 2 个文件。并发 8 的 14 次里 5 次丢 1–3 个文件。三张表里的运行**全部由 runner 自然结束**，没有一次是手动取消或终止的，所以它们的耗时都可以当证据引用（见维护说明的证据规则）。
2. **时长没有余量**：并发 2 的前 8 次运行，测试步骤 493–890 秒，job 墙钟 8m23s–15m02s。**最慢那次（`48309186769` 的 `experiment (2, 1)`，job 起止 13:09:33 → 13:24:35，902 秒）已经超过 15 分钟 2 秒**；5 次验收里最慢的是 14m05s（`48312165343`），改默认值后的 `48340122764` 是 14m53s。所以"5/5 绿、0 cancelled、总时长 < 15 分钟"这条，在**验收集合内成立**，但同一设置已经有过一次越线记录，另有一次只剩 7 秒。若 15 分钟是硬上限，这个并发度只是在边缘上，不是安全值。
3. **覆盖率口径不变**：并发 2 的 8 次里行 90.48–90.53、分支 84.16–84.29、函数 94.21；并发 8 在 720 项之后的 6 次成功运行是行 90.44–90.53、分支 83.95–84.29、函数 94.20–94.21。两者落在同一区间，降并发没有改变覆盖率水平。
4. **5 次验收是同时起跑的**：`48312165343` 到 `48312240068` 的触发时间相差 25 秒（13:25:42–13:26:06），也就是 5 台 runner 同时在跑。这一点只作为样本属性记录，不用来解释任何差异。
5. **门禁在这 5 次里报了 1 次误报**：`48312240068` 的 `directory-branch-floor` 说 `src/app/research` 分支 80.04 < 下限 80.15。同一提交、同一并发、0 cancelled、725 项全过的 5 次运行里，该目录的分支是 **80.85 / 80.68 / 80.44 / 80.85 / 80.04**，极差 **0.81pp**；同目录的 `branchesFound` 是 **1389 / 1392 / 1396 / 1389 / 1403**，极差 **14**。也就是说分母本身在变，不只是命中数在变。根因已在后面的《`src/app/research` 分支分母翻转的根因》一节查完：`BRH` 恒定、`ΔBRF` 逐格等于 `Δuntaken`，即变的全是 `taken=0` 的槽位。
   - 后果一：0.2pp 抖动 + 0.5pp 余量 = 0.7pp 盖不住这个目录，门禁在这个目录上会误报。
   - 后果二：按"连续 5 次无误报才转阻塞"的规则，转正计数**归零**，门禁继续 report-only。（旧规则；2026-12-10 起改为连续 10 次完整运行、0 次 `branches-hit-loss`。）
   - 后果三：`src/app/research` 的行覆盖 5 次都是 92.43、函数都是 95.55，只有分支在动；所以这不是"少跑了测试"，是分支分母的记录差异。

### 决定

- CI 默认并发从 8 改为 **2**（`.github/workflows/coverage.yml` 的输入默认值与 `CONCURRENCY` 回退值）。依据是表 B 的全绿最小值和表 C 的 5/5 验收。
- **时长按观测记录，不设硬上限**：并发 2 下最近 10 次完整运行的 job 墙钟 9m47s–14m49s，中位数 **10m53s**、最大 **14m49s**；更早的 `48309186769` 的 `experiment (2, 1)` 是 15m02s（902 秒）。工作流没有对 job 时长设超时门，15 分钟只是一个被观测到的值，不是决定依据。**不采用付费的更大 runner**：为 2 秒越线付钱不划算。本轮**没有**做换 runner，也**没有**按协议出共享夹具抽取方案。
- **并发 4 比并发 2 更不稳定，原因未查明，列为未决项**：扫描里 4 是 2/3 绿、2 是 3/3 绿，3 对 3 的样本不足以断定 4 更差。推测（未验证）：4 核 runner 上并发 4 让插桩开销与 GC 争抢同一批核，把单个文件推过 600 秒。不作为"并发 4 不可用"的依据。
- **不拆** `kill-workflow.test.js` 与 `research-replay.test.js`：协议规定只有所有并发设置都失败才拆，而并发 2 已经 8/8 全绿。
- 本地 `package.json` 的 `test:coverage*` 仍是并发 8，**不改**。本地与 CI 是两套口径，引用时必须写明是哪一套，不能互相替代。
- 门禁的抖动假设没有改。把 0.2pp 抬到 0.9pp、或改成逐目录抖动，都能让 `src/app/research` 不再误报，但那是**调阈值让灯变绿**，需要单独的决定与单独的证据，不在本轮范围内。

## 附：`src/app/research` 分支分母翻转的根因

上一节观测 5 只记了"分母在变，原因未验证"。本节把它查完。

### 结论先行

1. **翻转的量是分母，不是分子。** 5 次同提交运行里，全项目 `BRH` 恒为 **9278**，`src/app/research` 的 `BRH` 恒为 **1123**。没有任何一条分支的"是否命中"发生过变化。
2. **分母的每一次变化，都恰好等于"从未命中槽位"数量的变化。** 7 个翻转文件 × 5 次运行，`ΔBRF = Δuntaken` 无一例外（见证据二）。也就是说，多出来或少掉的槽位**全部是 `taken=0` 的**。
3. **所以这不是测试不确定性。** 固定种子、await 终止、显式 import、去掉时钟竞争，这四类修法都以"某条执行路径的走向或次数发生变化"为前提；而 `ΔBRH = 0` 直接否定了这个前提。测试侧没有可修的行为差异。
4. 真正在变的是 **V8 报出的分支槽位清单，以及 `v8-to-istanbul` 跨进程合并这份清单的方式**。具体到"为什么有时多报 4 个槽位"，本轮**没有查到**，不推测。

### 证据一：分子不动，只有分母动

提交 `de7926d`，并发 2，连续 5 次验收（`48312165343` / `48312183861` / `48312203081` / `48312220221` / `48312240068`）。5 次都是 **725 项、`cancelled=0`、178 个文件**，输入完全相同。

| 文件 | `BRF`（5 次） | `BRH`（5 次） | 未命中槽位（5 次） |
| --- | --- | --- | --- |
| `src/analysis/dataset-import.js` | 286 / 286 / 284 / 282 / 282 | 243 ×5 | 43 / 43 / 41 / 39 / 39 |
| `src/analysis/distributions.js` | 91 / 91 / 91 / 93 / 91 | 68 ×5 | 23 / 23 / 23 / 25 / 23 |
| `src/analysis/parameter-space.js` | 99 / 99 / 99 / 99 / 100 | 76 ×5 | 23 / 23 / 23 / 23 / 24 |
| `src/analysis/research-workflow.js` | 419 / 421 / 419 / 419 / 421 | 330 ×5 | 89 / 91 / 89 / 89 / 91 |
| `src/analysis/sensitivity-morris.js` | 75 / 74 / 74 / 74 / 74 | 58 ×5 | 17 / 16 / 16 / 16 / 16 |
| `src/app/research/charts.js` | 206 / 206 / 210 / 206 / 210 | 189 ×5 | 17 / 17 / 21 / 17 / 21 |
| `src/app/research/export.js` | 143 / 146 / 146 / 143 / 153 | 135 ×5 | 8 / 11 / 11 / 8 / 18 |

其余 171 个文件的 `BRF` / `BRH` / `LF` / `LH` / `FNF` / `FNH` 在 5 次里全部不变。`LF` 与 `FNF`/`FNH`（文件的静态形状）**一次都没动**，说明不是"少编译了代码"。

### 证据二：`ΔBRF` 与 `Δuntaken` 逐格相等

以第 1 次为基准，7 个文件 × 4 个对比：

| 文件 | `ΔBRF` | `ΔBRH` | `Δuntaken` | 是否逐格相等 |
| --- | --- | --- | --- | --- |
| `dataset-import.js` | 0, 0, −2, −4, −4 | 0 ×5 | 0, 0, −2, −4, −4 | 是 |
| `distributions.js` | 0, 0, 0, +2, 0 | 0 ×5 | 0, 0, 0, +2, 0 | 是 |
| `parameter-space.js` | 0, 0, 0, 0, +1 | 0 ×5 | 0, 0, 0, 0, +1 | 是 |
| `research-workflow.js` | 0, +2, 0, 0, +2 | 0 ×5 | 0, +2, 0, 0, +2 | 是 |
| `sensitivity-morris.js` | 0, −1, −1, −1, −1 | 0 ×5 | 0, −1, −1, −1, −1 | 是 |
| `charts.js` | 0, 0, +4, 0, +4 | 0 ×5 | 0, 0, +4, 0, +4 | 是 |
| `export.js` | 0, +3, +3, 0, +10 | 0 ×5 | 0, +3, +3, 0, +10 | 是 |

这是本节最强的一条：**分母的变动 100% 由"新增/消失的未命中槽位"解释，没有一格例外。** 若某个测试发生了竞态、少跑了分支、或走了不同路径，`BRH` 必然至少动一次。它一次都没动。

### 证据三：文件集合完全相同时，分母仍然会变

5 次运行的输入是同一提交、同一并发、725 项、`cancelled=0`、同样的 178 个文件。在这个前提下 `charts.js` 的 `BRF` 仍然是 206 / 206 / 210 / 206 / 210。

由此可以排除一类修法：**"把某个模块的导入集中到一个测试文件"不能修好它**，因为 5 次运行的文件集合本来就已经完全相同。导入结构决定的是"哪些进程会加载这个模块"，而这里连进程集合都没变。

### 证据四：小集合完全可复现，大集合不可

同一台机器，Node v20.19.0，`--test-concurrency=2`：

| 集合 | 重复 | `dataset-import.js` 的 `BRF` / `BRH` / `LF` / `LH` |
| --- | ---: | --- |
| 6 个 `src/analysis` 测试文件 | 4 | **276 / 200 / 1000 / 752**，4 次逐字节相同 |
| 全部 35 个 `src/analysis` 测试文件 | 4 | 283 / 285 / 287 / 289（`BRH` 恒 240） |

`charts.js` 的对照（本地，各 5 次，含 CPU 加压与颠倒参数顺序）：

| 加载它的测试文件 | 重复 | `BRF` | `BRH` | 未命中 |
| --- | ---: | ---: | ---: | ---: |
| 只有 `research-charts.test.js` | 5 | 206 | 179 | 27 |
| 再加 `research-api-integration.test.js` | 5 | 210 | 189 | 21 |

小集合稳定、大集合不稳，且"加载者数量"能把 `BRF` 精确地推到 206 或 210（5/5 复现）——指向的是**跨进程合并**，不是单次运行内的随机性。

### 证据五：没有可修的时钟、种子或定时器

对 7 个翻转文件逐一检索 `Date.now` / `new Date` / `setTimeout` / `setInterval` / `Math.random` / `performance.now`：

- 6 个文件**一处都没有**。
- `src/analysis/research-workflow.js:183` 有一处 `await (runtime.yieldControl ? runtime.yieldControl() : new Promise((resolve) => setTimeout(resolve, 0)))`，已经 `await`，且 `BRH` 恒定，不可能改变任何分支的走向。

所以"固定种子 / await 终止 / 去掉时钟竞争"这三类修法在这批文件上**没有作用对象**。

### 逐文件判定

| 文件 | 现象 | 判定 |
| --- | --- | --- |
| `dataset-import.js` | `BRF` 282–286，`LH` 830–846，两者**反向** | 合并粒度差异：覆盖更"粗"时报出更多未命中槽位、更少命中行 |
| `distributions.js` | +2 槽位，全为 `taken=0`，出现在 `specification.minimum ?? specification.min` | V8 多报 `??` 默认臂 |
| `parameter-space.js` | +1 槽位，`taken=0` | 同上 |
| `research-workflow.js` | ±2 槽位，`taken=0`；`LH` 1997/2005 反向 | 合并粒度差异 |
| `sensitivity-morris.js` | −1 槽位，`taken=0` | V8 少报默认臂 |
| `charts.js` | ±4 槽位，`taken=0` | 合并粒度差异（见证据四） |
| `export.js` | +3 / +3 / 0 / +10 槽位，全 `taken=0`，集中在 `?? ` 兜底行 | V8 多报 `??` 默认臂，幅度最大 |

### 处理决定

- **不改测试。** `ΔBRH = 0` 意味着没有行为差异可修；任何"让它稳定"的测试改动都只能改数字，不能改事实。
- **不改 `src`。** `??` 默认臂是源码写法，改写法会影响行为，且被明令禁止。
- **幅度保留给容差表**（下一节）。`src/app/research` 的观测极差 0.81pp 是真实的，不能当作噪声抹掉。
- **未验证**：V8 为何有时多报 4 个槽位。可能与 tier-up 时机或 range 合并边界有关，但本轮没有取得能区分这两者的证据，**不作推测**。

## 附：逐目录容差（数据表，未改任何阈值）

本节只给数据与草案，**没有改门禁的任何阈值**。

### 误报的定义

> **误报**：同一提交上，至少一次运行通过，而另一次运行触发 `directory-branch-floor`。

这个定义把"整体掉下来"（真回归）与"同输入不同数字"（误报）分开。按此定义，`48312240068` 是**误报**：同提交的另外 4 次通过，它触发 `src/app/research` 分支 80.04 < 80.15。

### 表：12 次完整运行的逐目录观测区间

"完整运行"= 退出 0、`cancelled=0`、725 项。12 次运行的分支分母/分子由 CI 上传的 lcov 产物重新解析得到（提交 `de7926d` / `aa8167c` / `3966995` / `720a163`，其间只有 md 与 CI 改动，源码未变，故可合并统计）。

| 目录 | 完整运行 | 分支最小 | 分支最大 | 极差 | 当前基线 | 当前下限 | 最差运行 − 下限 | 草案 `tol_dir` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `src/analysis` | 12 | 84.38 | 84.49 | 0.12 | 84.40 | 83.70 | **+0.68** | 0.32 |
| `src/app` | 12 | 95.26 | 95.26 | 0.00 | 95.26 | 94.56 | +0.70 | 0.20 |
| `src/app/research` | 12 | 80.04 | 80.85 | **0.81** | 80.85 | 80.15 | **−0.11** | **1.01** |
| `src/app/workers` | 12 | 74.47 | 74.47 | 0.00 | 74.47 | 73.77 | +0.70 | 0.20 |
| `src/cli` | 12 | 67.62 | 67.62 | 0.00 | 64.59 | 63.89 | +3.73 | 0.20 |
| `src/model` | 12 | 84.17 | 84.17 | 0.00 | 84.17 | 83.47 | +0.70 | 0.20 |
| `src/registry` | 12 | 79.17 | 79.17 | 0.00 | 79.17 | 78.47 | +0.70 | 0.20 |
| `src/experiment` | 12 | 79.17 | 79.17 | 0.00 | 79.17 | 78.47 | +0.70 | 0.20 |
| `src` | 12 | 95.08 | 95.08 | 0.00 | 95.08 | 94.38 | +0.70 | 0.20 |
| `scripts/benchmarks` | 12 | 87.45 | 87.45 | 0.00 | 87.45 | 86.75 | +0.70 | 0.20 |

行覆盖与函数覆盖的极差：**除 `src/analysis` 的行覆盖 0.11pp 外，全部为 0.00**。也就是说抖动几乎全部集中在分支这一项上。

要点：

- **只有 `src/app/research` 一个目录的最差运行跌破当前下限**（−0.11pp）。其余 9 个目录最少也有 +0.68pp 余量，`src/cli` 有 +3.73pp。
- `src/app/research` 的极差 0.81pp 全部来自分母：`BRH` 恒为 1123，`BRF` 在 1389–1403 之间（极差 14）。
- `src/cli` 的观测 67.62 比基线 64.59 高 3.03pp，说明基线是旧提交记录的，**不能**据此判断它稳定；它的极差 0.00 只说明这 12 次之间没有变化。

### 草案

```
tol_dir = 该目录的观测极差 + 0.2pp
```

- 不全局放宽：稳定目录（极差 0.00）的容差就是 0.20pp，与今天的抖动项一致。
- 只有 `src/app/research` 会拿到 1.01pp。
- `src/analysis` 拿到 0.32pp。
- 代价必须写在旁边：`src/app/research` 的真实分支回归要超过 **1.01pp** 才会被拦下。按该目录 1389 个分支算，1.01pp ≈ **14 个分支**。这是用灵敏度换稳定性，不是免费选项。

### 证据充分性

- 分支：12 次 ≥ 10 次门槛，**证据充分**。
- 但**翻转机制的解释还不能算充分**：上一节确认了"变的是未命中槽位"，但没有确认"为什么有时多报 4 个"。因此本表只能支撑"该目录需要更大容差"这个结论，不能支撑"1.01pp 一定够"。
- 若按最差运行反推，`src/app/research` 需要 ≥ 0.81 + 0.2 = 1.01pp 才能包住已观测到的最差一次；**未观测到的更差运行不在保护范围内**。

### 晋升条件（新规则，未生效）

> 连续 **10** 次完整运行、**0** 次 `branches-hit-loss`（新规则；旧百分比规则下 8 / 10 已封存），才把门禁从 report-only 转为阻塞。

当前状态（2026-12-25，R11/R13 合并前记录）：2026-12-11 run `48691212476` gate OK（977 tests）；2026-12-20 起 5 次 completed run 带 1 个 `new-unloaded-file` failure，2026-12-24 起 3 次带 2 个（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）。因此新规则下尚未达到连续 10 次 0 failure，门禁继续 report-only。旧百分比规则下 `48312240068` 把计数归零，此后 **8 次连续运行（`48340122764` … `48440986678`）0 误报**，逐次核对过门禁输出，记为 **8 / 10（旧规则，已封存）**。

## 附：门禁改用命中分支数（A1）

### 规则变更

| 项 | 旧 | 新 |
| --- | --- | --- |
| 失败判据 | 目录/整体分支**百分比**低于 `基线 − 0.2 − 0.5` | 目录与文件的 **`branchesHit`** 低于基线 |
| 百分比、`branchesFound` | 触发失败 | 只作信息输出（`informational`） |
| 合法删除 | 无出口，只能改基线 | `--allow-loss=<n> --reason "<文本>"`，有上限、有理由、写入基线 |
| 基线 | `schemaVersion 1.0.0`，目录条目无 hit | `schemaVersion 1.1.0`，目录条目含 `branchesHit` |

失败信息给出丢失的文件与数量，例如 `src/app/research: 116 branch hits, down from 117 (-1); branchesFound 145 -> 145`——分母不动而命中少 1，读的人不会去猜是不是分母抖动。

**`--allow-loss` 的约束**（每条都有测试）：必须给 `--reason`（空白字符串也算没给）；必须给整数上限；实际损失超过上限则退出 1 并列出超出部分，**不写基线**；不能与 `--update` / `--update-tests` 同跑（否则会先被 `--update` 分支改掉基线再退出 0）；未完成运行（`fail>0` 或 `cancelled>0`）拒绝重记。接受后把 `allowed / lost / reason / files` 记进基线的 `lossAllowances`，并把新的 hit 数写进去，下一次运行才真正对齐。

### 回放：13 次历史运行，新规则 0 误报

用 CI 上传的 13 份 lcov 产物回放（提交 `de7926d` ×6、`aa8167c`、`3966995`、`720a163` ×5；其间源码未变，`scripts/coverage-gate.js` 也相同，因此可以放在同一基线下比较）。

基线这样构造，避免用"换了基线"来解释结果：**保留已提交基线的全部百分比与下限**（`src/app/research` 分支 80.85，下限 80.15），只补上各目录的 `branchesHit`。hit 在 13 次里恒定，所以取任意一次都等价；取 `48312165343`（该目录 `BRF=1389`，与基线一致）。

| 规则 | 13 次里触发次数 | 触发明细 |
| --- | ---: | --- |
| 新规则（`branchesHit` 不得下降） | **0** | 无 |
| 旧规则（分支百分比低于下限） | **1** | `48312240068`：`src/app/research` 80.04 < 80.15 |

同一批运行里，`src/app/research` 的 `branchesHit` 恒为 **1123**，`branchesFound` 为 1389 / 1392 / 1396 / 1389 / 1403，分支百分比 80.04–80.85。**旧规则唯一的那次触发，分母在 1403，命中一个没少。** 这正是新规则要消除的误报。

### 两次人工变异：新规则确实会失败

**变异一：删掉一个测试文件。** 先用两个测试文件记录临时基线（`xlsx-import.test.js` + `replay-inspect.test.js`），再只跑前一个（等价于删掉 `src/cli/tests/replay-inspect.test.js`）。

```
coverage-gate: 107 failure(s)
  src/cli/replay.js: 0 branch hits, down from 18 (-18)
```

退出码 **1**；其中 50 条是 `file-branches-hit-loss`。被删测试覆盖的 18 个分支全部被点名，没有靠百分比去猜。

**变异二：删掉一个分支的断言。** 在 lcov 上把 `src/app/research/xlsx-import.js` 的 `BRH` 从 117 减到 116（`BRF` 不动），模拟"少了一个断言，少命中一个分支"这一最小损失：

```
coverage-gate: 2 failure(s)
  src/app/research: 116 branch hits, down from 117 (-1); branchesFound 145 -> 145
  src/app/research/xlsx-import.js: 116 branch hits, down from 117 (-1)
```

退出码 **1**。**单条分支的损失在目录级和文件级同时被抓到**，而 `branchesFound 145 -> 145` 说明分母没变——旧规则在这种情况下只会看到百分比下降零点几个点，被 0.7pp 容差吃掉。

### 基线重记

基线按新 schema 重记了一次（`--update`，源自我方 742 项完整运行；当时口径；当前 main @ 1221907 基线 `expectedTests` 977，最新 CI 981 tests；R11/R13 合并后基线 `expectedTests` 1061、Node 1061 tests / 1059 pass + 2 skipped）。相对旧基线的变化都来自本轮之前的源码改动，不是容差调整：

| 目录 | 旧 分支 / found | 新 分支 / found / hit |
| --- | --- | --- |
| `src/app/research` | 80.85 / 1389 | 80.89 / 1392 / 1126 |
| `src/cli` | 64.59 / 257 | 67.62 / 281 / 190 |
| `scripts/benchmarks` | 87.45 / 932 | 87.21 / 1063 / 927 |

（`src/cli` 上升来自 `replay-inspect` 测试；`scripts/benchmarks` 的分母上升来自新增的评估脚本。）

### 晋升计数

**旧规则的 8 / 10 记录保留不删**，但不再延续。新规则下重新从 0 开始计：**连续 10 次完整运行、0 次 `branches-hit-loss`** 才转阻塞。当前状态（2026-12-25，R11/R13 合并前记录）：2026-12-11 run `48691212476` gate OK（977 tests）；2026-12-20 起 5 次 completed run 带 1 个 `new-unloaded-file` failure，2026-12-24 起 3 次带 2 个（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`），因此尚未达到连续 10 次 0 failure，门禁继续 report-only。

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
`npm run data:acquire:figshare` 已经自带校验（`verifySourceBuffer` 比对字节数与 MD5），数据许可未核实（Figshare API 无许可 / DataCite CC BY 4.0 / 论文 CC BY-NC-ND 4.0）。代价实测：三份文件共 **4.2 MB**（752 KB + 981 KB + 2.5 MB），下载加校验在本机约 3 秒，CI 上估 10–20 秒；7 个子测试本身约 2 秒。总增量远小于一次普通测试。

### 推荐：(i) 与 (ii) 都要，但分工明确

- **(i) 负责"路径存在"**：#1、#2、#5、#6、#7 用合成夹具在每次 CI 上跑，不依赖下载。
- **(ii) 负责"真实字节 → 已入库产物"**：#3、#4 这两条**本质上不可替代**。它们的价值恰恰是"这 752 KB 的真实工作簿经过这套代码，必须产出与 `data/datasets/` 里逐字节一致的结果"；换成合成数据，断言的就变成了自己编的数，等于把准入检查降级成自证。

因此不建议用 (i) 取代 (ii)，也不建议用 (ii) 取代 (i)：前者会丢掉唯一的真实数据回归，后者会让 CI 依赖外网下载。**跳过必须在日志里带原因**——现状已满足，但建议把原因同时写进 job summary，否则"1 skipped"在界面上看不出是什么。

> 本轮状态：分析完成，**(i) 与 (ii) 均未实现**。原因见本轮报告——插桩下整套不收敛的问题（两个文件在 600 秒预算上掷硬币）必须先解决，否则新增 job 只会放大不确定性。

## 附：13 个从未加载文件的处置（A3）

A3 的要求是"每个文件给一个处置：子进程端到端测试，或带书面理由的允许清单"。处置不是把文件名留在白名单里，而是让"未加载"这件事本身可核对：`scripts/tests/unloaded-files.test.js` 把白名单与本附录的表格行逐项对齐，并要求每行理由不短于 80 个字符。

### 一、本轮补上测试、已从白名单移除的 5 个文件

| 文件 | 测试 | 钉住的不变量 | 实测增量 |
| --- | --- | --- | ---: |
| `src/analysis.js` | `src/tests/analysis-entry.test.js` | 桶的导出名与 `src/analysis/index.js` 逐一相同且是同一个绑定；无 default；文件内容只有那一行 `export *` | 0.3 s |
| `scripts/serve-static.js` | `scripts/tests/serve-static.test.js` | 扩展名 → MIME（含 `application/octet-stream` 兜底）、目录取 `index.html`、非 GET/HEAD 405、缺失 404、越界路径 400、坏百分号编码不把服务打死、SIGTERM 退出码 0 且释放端口、端口占用按名字报错 | 1.5 s |
| `scripts/benchmarks/prediction-band-coverage.js` | `scripts/benchmarks/tests/prediction-band-coverage.test.js` | 数据集哈希自洽；calibration 计数由 level 现算并与 lib 对账；两块 coverage 的语义标签不同；同种子逐字节一致 | 7.6 s |
| `scripts/benchmarks/parameter-precision.js` | `scripts/benchmarks/tests/parameter-precision.test.js` | 残差结构自洽（`designEffect ≥ 1`、有效样本 ≤ 曲线数 × 时间点数）；`data/derived/parameter-precision.json` 与本次代码输出逐字节相同 | 26.2 s |
| `scripts/generate-example-research.js` | `scripts/tests/generate-example-research.test.js`（新增 1 项） | 已提交的 `data/examples/ecolab-stage6-research-6.2.4.{json,md}` 与仓库内脚本的输出逐字节相同 | 8.8 s |

两项逐字节对比是这次处置的主要收获，不是副产品：它们把"这份已入库产物是当前代码生成的"从口头声明变成每次 `npm test` 都会检查的事实。

本轮 `npm run test:coverage:lcov` 实测（805 项，804 通过，1 跳过，0 失败）这五个文件的行/分支覆盖：

| 文件 | 行 | 分支 |
| --- | ---: | ---: |
| `src/analysis.js` | 1/1（100.0%） | 1/1（100.0%） |
| `scripts/serve-static.js` | 102/125（81.6%） | 30/35（85.7%） |
| `scripts/benchmarks/prediction-band-coverage.js` | 240/246（97.6%） | 17/22（77.3%） |
| `scripts/benchmarks/parameter-precision.js` | 206/206（100.0%） | 41/55（74.5%） |
| `scripts/generate-example-research.js` | 258/262（98.5%） | 31/47（66.0%） |

`parameter-precision` 的 26.2 s 是全套里最贵的单文件测试。时间账要说清楚：整套项数 767 → 805；同一台机器上 `npm test` 两次分别用了 340 s 与 265 s，两次覆盖率跑用了 408 s 与 373 s，**波动大于本轮增量**，所以这里不给"新增测试耗时多少秒"的结论，只给单文件实测；这是并行度 8 下的结果，CI runner 只有 4 核，增量会更明显。如果将来要压缩，先砍 `parameter-precision`，砍之前请注意它是唯一把该 JSON 钉在代码上的东西。

### 二、`generate-example-research.js` 为什么之前"有测试却未加载"

`scripts/tests/generate-example-research.test.js` 一直把脚本**复制进临时 fixture** 再执行（为了测相对路径与历史产物保护）。V8 覆盖率按 URL 归属，于是这次执行被记在临时路径上，仓库路径一条都没有。实测证据：对该测试文件单独跑 `NODE_V8_COVERAGE=<tmp>` 后，覆盖率 JSON 里与生成器相关的 `url` 只有两条——

```
file:///private/tmp/ecolab-remote/scripts/tests/generate-example-research.test.js
file:///private/var/folders/.../ecolab-generator-test-g8Zuof/scripts/generate-example-research.js
```

仓库里的 `scripts/generate-example-research.js` 一条都没有。这也解释了为什么 `conformal-*.js` 不在白名单里：它们的测试 `spawn` 的是仓库路径，覆盖率因此能合并进主报告。所以这个文件不是"没测过"，而是"测的是副本"；处置因此选了"补一项跑仓库路径的测试"，而不是"给白名单写理由"。

### 三、仍在允许清单里的 8 个文件

| 文件 | 处置 | 依据 |
| --- | --- | --- |
| `scripts/audit-data.js` | 允许清单（**已实测执行**） | 需要 `data/raw/figshare-bw25113-growth-v1/` 下的三份 XLSX；`.gitignore` 明确排除 `data/raw/*` 且只放行 `acquisition.json`，所以任何 clone 与 CI 都没有载荷。A5 已在本机取回载荷后实跑：`npm run audit:data` → `Data audit passed: 1 model, 1 parameter set, 14 sources, 7 dataset records, 6 drug records.`（退出 0，自然结束）。R58 起缺载荷时脚本明确报告 `Data audit BLOCKED (not applicable in this public checkout)` 并退出 0（注册表、派生产物、清单与计数仍校验；`--require-source` 让缺载荷失败），不再在读取处直接失败；常规套件里它仍记 0%，因为载荷不进仓库；由 `.github/workflows/real-dataset.yml` 每周带载荷执行（`--require-source`）。 |
| `scripts/clean-dist.js` | 允许清单 | 测试存在且是端到端的（`scripts/tests/clean-dist.test.js`，3 项，0.3 s），但它必须跑**副本**：脚本按自身位置找 `dist/`，跑仓库副本会清掉开发者正在用的构建产物。于是 V8 把这次执行记在临时路径上，仓库路径一条都没有——与 `generate-example-research.js` 同一个机制。这里没有像生成器那样补一项"跑仓库路径"的测试，因为那会真的删掉 `dist/`。 |
| `scripts/build-cross-condition-panel.js` | 允许清单 | 需要 Round02 原始工作簿（同样被排除）才能重建面板；重建产物 `validation/datasets/figshare-cross-condition-panel-v1` 已入库，并被 `scripts/benchmarks/tests/conformal-cross-condition.test.js` 消费。要测"重建可复现"必须有载荷，属于 A5 的范围。 |
| `scripts/smoke-safari.js` | 允许清单 | 需要 macOS 的 `/System/Cryptexes/App/usr/bin/safaridriver` 与已构建的 `dist/web`；CI runner 两者都没有，测试机上也不该启动真实浏览器。 |
| `scripts/smoke-startup-chrome.js` | 允许清单 | 需要本机 `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` 与已构建的 `dist/web`；同上。 |
| `src/app/boot-watchdog.js` | 允许清单（本轮不动） | 模块顶层即读取 `document.querySelector('#app')` 并起 timer，Node 测试环境没有 DOM；拆出 DOM 无关部分会改应用启动路径，A3 明确不碰。 |
| `src/app/charts.js` | 允许清单（本轮不动） | SVG/DOM 绘图模块，依赖 `document.createElementNS` 与布局，只在真实浏览器里执行。 |
| `src/app/main.js` | 允许清单（本轮不动） | 浏览器 UI 入口，顶层绑定真实 DOM 与 Worker；Node 测试不启动完整应用外壳。 |

### 四、顺带发现并修掉的两处

**1. `clean-dist.js` 遇到名为 `dist` 的普通文件会卡死。** 它原来用 `new URL("dist/", root)`，带尾斜杠的 URL 会被解析成"必须是目录"的路径。如果某次构建在创建 `dist/` 之前先写出一个名为 `dist` 的普通文件（例如重定向写错），`rm` 会以 `ENOTDIR` 失败，`npm run build` 从此卡在第一步，只能手工删。去掉尾斜杠后 `rm` 对文件和目录都成立，`scripts/tests/clean-dist.test.js` 的第三项就是这条。这是一行行为改动，仅影响"`dist` 是文件"这种异常状态。

**2. `serve-static.js` 被信号打死时不会收尾。** 这一条是新测试逼出来的：写完 11 项断言后，覆盖率报告里 `serve-static.js` 只有 **16/113 行**（14.2%，当时文件 113 行），而请求处理函数明明每一行都跑过。原因是测试用 `SIGKILL` 收尾，子进程来不及写 V8 覆盖率。实测确认不是"测试没跑"：

```
SIGKILL 之后 coverage 文件数：0
SIGTERM 之后 coverage 文件数：0     ← 默认 SIGTERM 也不会 flush
```

所以问题在脚本本身：它没有任何关闭路径，进程只能被硬杀。加 5 行 `SIGINT`/`SIGTERM` → `server.closeAllConnections()` + `server.close(() => process.exit(0))` 之后，同一个测试文件把该文件的行覆盖率从 **14.2% 提到 81.6%（102/125）**，分支 50% → 85.7%（30/35），并新增一项断言"退出码 0 且端口已释放"。剩下未覆盖的是 `openBrowser()`（45-65 行，需要 `--open` 真的拉起浏览器，测试里不能做）与端口占用分支的 `else`（103-104 行）。

### 五、未做 / 未验证

- `audit-data.js` 的端到端执行**已在 A5 完成**（本机取回载荷后 `npm run audit:data` 通过）；R58 起公开克隆缺载荷时明确报告 BLOCKED 并退出 0（`--require-source` 仍失败）；`build-cross-condition-panel.js` 的重建可复现性仍未执行。
- `smoke-safari.js`、`smoke-startup-chrome.js` 仍未运行过；`charts.js` / `boot-watchdog.js` / `main.js` 按 A3 要求本轮不动。
- 白名单从 13 项减到 8 项（其中 `clean-dist.js` 是"有测试但覆盖率记在临时路径"，不是没测），`expectedTests` 随本轮新增测试上调；`unloadedFiles` 的收敛由门禁的 `new-unloaded-file` 规则与新增的 `unloaded-files` 测试共同约束，但门禁本身仍然只检查"集合不再变大"，不检查理由文本——理由由测试检查。

## 附：`--no-flush-bytecode` 实验（A2）

### 假设（不是结论）

给一个实验性 CI job 加 `--no-flush-bytecode`，连续 5 次运行后分支分母（`BRF`）逐字节稳定；**只有 5/5 完全相同才考虑采用**，否则丢弃并记录。

**这条假设没有被证实，也没有被证伪。** 预注册的 5/5 判据只跑了 2 次，其中 1 次不完整。下面每一个数字都写明它来自哪一次运行、能不能支持判据。

### 第一步就撞墙（可复用的事实）

```
$ NODE_OPTIONS=--no-flush-bytecode node -e '1'
node: --no-flush-bytecode is not allowed in NODE_OPTIONS
（退出码 9）
```

它是 V8 旗标，不能走 `NODE_OPTIONS`，只能作为 node 的命令行参数。已用探针验证 `node --test` 会把 `execArgv` 传给子进程：

```
$ node --no-flush-bytecode --test probe.test.js
# CHILD execArgv: ["--no-flush-bytecode"]
（1 项通过，退出码 0）
```

所以"加一个环境变量"这个原始设想在 Node 20.19.0 上不成立，必须改成命令行参数。这一点与覆盖率无关，是 V8 旗标白名单的限制。

### 三次运行

同一台机器（`nproc` = 8，Node v20.19.0），`--test-reporter=lcov`。**本机口径，不是 CI**：CI 默认并发 2、runner 4 核，两者数字不可混引。三次都由进程自然结束（`exit` 来自 `logf.txt`，不是人为终止）。

| 运行 | 命令 | 起止（UTC） | 墙钟 | 退出 | SF 记录数 | 是否完整 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 对照（无旗标） | `node --test --experimental-test-coverage ...` | 03:31→03:37 | 372.2 s | 0 | 195 | 完整 |
| `f1`（带旗标） | `node --no-flush-bytecode --test ...` | 02:44:37→02:54:49 | 611.4 s | **1** | 194 | **不完整** |
| `f2`（带旗标） | 同上 | 02:54:49→03:02:54 | 484.8 s | 0 | 195 | 完整 |

`f1` 退出码 1 的原因：`src/analysis/tests/research-replay.test.js` **整体缺席**（该文件在 `f1.lcov` 里没有 `SF:` 记录），与交接时已知的"两个文件在 600 秒预算上掷硬币"是同一件事。连带后果实测：`src/analysis/research-replay.js` 的 `BRH` 从 339 掉到 179。

### 一处必须更正的前提：对照组与 `f1`/`f2` 不在同一棵树上

交接记录写"同一提交 `ea56666`"。**实测不是。** 用 `git show HEAD:<路径>` 的行数逐文件核对三份 lcov 的 `LF`（`LF` 是文件的静态形状，不随运行变化）：

| 文件 | 对照 `LF` | `f1` `LF` | `f2` `LF` | `HEAD` 行数 |
| --- | ---: | ---: | ---: | ---: |
| `scripts/tests/unloaded-files.test.js` | **96** | 100 | 100 | 100 |

其余 193 个文件在三次运行里 `LF` 全部等于 `HEAD`。**只有这一个文件对不上，而它只在对照组里对不上。** 也就是说对照组跑的是 `unloaded-files.test.js` 还是 96 行时的树，`f1`/`f2` 跑的是提交后的树。

这一点对结论的影响要说清楚，不能含糊过去：

- 该文件是**测试文件**，不属于门禁的任何受跟踪目录（`directoryOf("scripts/tests/unloaded-files.test.js")` 返回 `null`），所以它不进入任何目录的 `branchesHit`。
- 因此"对照 vs `f2` 的 `BRF` 差 +10"**不能**说是同提交差异，也不能说是旗标造成的差异——两个变量同时变了。
- 但下面这条仍然成立且不受影响：**`f1` 与 `f2` 之间**（都带旗标、同一棵树）以及**对照组与 `f2` 之间**，命中数 `BRH` 一次都没动。

### 分母与分子（`f2` vs 对照）

原始求和（含 lcov 里重复的 `src/app/version.js` 记录）与门禁解析器（对重复记录取 `max`）两个口径：

| 口径 | 对照 `BRF`/`BRH`/`LF`/`LH` | `f2` `BRF`/`BRH`/`LF`/`LH` | 差 |
| --- | --- | --- | --- |
| 原始求和 | 11542 / 9725 / 47990 / 43673 | 11552 / 9725 / 47994 / 43665 | `BRF` **+10**，`BRH` **0** |
| 门禁解析器 | 11541 / 9724 / 47989 / 43672 | 11551 / 9724 / 47993 / 43664 | `BRF` **+10**，`BRH` **0** |

两个口径的**差值相同**，所以"分母动了 10、分子没动"这个结论不依赖取哪个口径。`src/app/version.js` 在三份 lcov 里都有两条记录（`BRDA:1,0,0,26` 与 `BRDA:1,0,0,1`），这是 lcov 产物的固有现象，门禁用 `Math.max` 合并。

逐文件看，`BRF` 变动的只有 4 个文件，**命中数一个没动**：

| 文件 | 对照 `BRF`/`BRH` | `f2` `BRF`/`BRH` | 未命中槽位 | `ΔBRF` | `Δuntaken` | 逐格相等 |
| --- | --- | --- | --- | ---: | ---: | --- |
| `src/analysis/dataset-import.js` | 282 / 243 | 284 / 243 | 39 → 41 | +2 | +2 | 是 |
| `src/analysis/research-workflow.js` | 422 / 333 | 424 / 333 | 89 → 91 | +2 | +2 | 是 |
| `src/analysis/sensitivity-morris.js` | 75 / 58 | 74 / 58 | 17 → 16 | −1 | −1 | 是 |
| `src/app/research/export.js` | 146 / 135 | 153 / 135 | 11 → 18 | +7 | +7 | 是 |

**全部 194 个文件的 `BRH` 变化数为 0。** `ΔBRF = Δuntaken` 四格全部成立——多出来或少掉的槽位全是 `taken=0` 的，与《`src/app/research` 分支分母翻转的根因》一节记录的机制一致。

另有 2 个文件的 `LH` 反向变化（`dataset-import.js` 846 → 842、`research-workflow.js` 2005 → 1997），同样与该节"合并粒度差异：覆盖更粗时报出更多未命中槽位、更少命中行"的判定吻合。

### 结论

1. **`--no-flush-bytecode` 没有冻结分母。** 带旗标的 `f2` 与对照组之间仍有 4 个文件的 `BRF` 不同（合计 +10），而 `BRH` 恒定。
2. **代价明确且不可接受。** 墙钟 372.2 s → 484.8 s（**+30%**）；2 次里有 1 次让已知边缘文件撞上 600 秒预算，整次运行变成"没跑完"。
3. **因此不采纳。** 不改 `coverage.yml`，不加任何旗标。
4. **预注册的 5/5 逐字节判据未完成**——只跑了 2 次，其中 1 次不完整。**不能写成"5 次都不同"**，也不能写成"5/5 相同"。本节只陈述已跑的 2 次。

### 若要把 A2 做完（可选，本轮未做）

```bash
for i in 1 2 3 4 5; do
  node --no-flush-bytecode --test --experimental-test-coverage \
    --test-timeout=900000 --test-concurrency=8 \
    --test-reporter=lcov --test-reporter-destination=/tmp/a2/f$i.lcov
done
```

把 `--test-timeout` 提到 900 s 是为了避免边缘超时污染结果，**但这会改变"是否撞预算"这一观察**，必须在文档里注明这是一次不同条件的运行，不能与本节的 `f1` 混引。同时必须在同一个提交上重跑对照组——本节已经证明跨树比较不成立。

### 未做 / 未验证

- 5/5 判据只完成 2 次（1 次不完整），**判据未达成**。
- 没有在 CI 上跑过；全部数字是本机并发 8 的口径。
- 对照组与 `f1`/`f2` 不在同一棵树（见上），所以"旗标是否改变分母"这个问题**没有干净的同提交对照**。已知的干净事实只有一条：`f1` 与 `f2` 都带旗标、同树，两者之间 `BRH` 也未变（但 `f1` 缺一个文件，不可整体比较）。
- V8 为何有时多报 4 个槽位，仍然未查明（与《根因》一节同一未决项，不推测）。

## 附：13 个分支缺口文件的特性测试（A4）

A4 的对象是分支覆盖率最低的 13 个文件。**纪律是特性测试，不是补覆盖率**：固定种子或不使用随机数、断言不变量与拒绝码、不用快照、不为触达写空断言。每个测试文件开头都写明了"这个文件钉住的是哪条契约"，理由随测试一起提交。

### 一、结果总表

分支覆盖率，`npm run test:coverage:lcov`（本机 `nproc=8`、Node v20.19.0、并发 8、`unset NODE_OPTIONS`）。"之前"取自交接时的 lcov（提交 `ea56666`），"之后"取自本机运行 `local-A4-3`（954 项，953 通过，1 跳过，0 失败，退出 0，**自然结束**，04:50:44→04:57:20 UTC，墙钟 396 s）。

| 文件 | 分支 % 之前 | 之后 | 新增测试 | 钉住的东西 |
| --- | ---: | ---: | ---: | --- |
| `src/cli/qc.js` | 33.33 | **76.92** | 5 + 6 | 四类拒绝（缺 `--dataset`、未知 `--format`、CSV 元数据不全、CSV 元数据用于 JSON）的退出码与 `actual`/`expected`；`--out` 产物；显式 format、BOM 嗅探、非内置数据集 |
| `src/cli/info.js` | 38.10 | **100.00** | 5 | `datasetRegistry` 缺失、无 bundled 记录、`artifactIntegrity` 缺失、药物无注册记录 |
| `src/cli/research.js` | 40.00 | **75.00** | 5 + 1 | 未知 preset/locale、空 run-id、越界 seed 四条拒绝；`--run-id` + `--out` 成功路径；不传 `--run-id` 时 run id 含时钟 |
| `src/analysis/sensitivity-local.js` | 50.94 | **100.00** | 16 | central/forward/backward 三个分子、auto 在盒内/下界/上界的三次选型、越界差分被拒而非降级、步长相对/绝对、`parameters:` 简写 |
| `src/analysis/monte-carlo.js` | 51.39 | **95.45** | 16 | R-7 分位插值、种子复现、失败样本留在原位、全失败即报错、区间名随观测误差切换、两个上限 |
| `src/analysis/od-observation-model.js` | 58.97 | **90.91** | 6 | 5 类拒绝码、精确直线恢复、负截距压到下界 |
| `src/analysis/parameter-scan.js` | 60.47 | **96.15** | 14 | cartesian/oat/explicit 三种候选集的**集合身份**、方法别名、候选失败留原位、硬上限在求值前拦截 |
| `src/analysis/analysis-manifest.js` | 60.75 | **91.67** | 17 | 24 个拒绝码逐个点名；别名（`modelRef`/`baseParameterRef`/`split`/`plan`/`analysisRunId`/`appVersion`）产出**相同**清单；null 原型对象算 plain、`Map`/`Date` 不算 |
| `src/analysis/metrics.js` | 61.64 | **97.94** | 8 | 12 种字段别名、删失拒绝、单位来源、baseline 预声明 |
| `src/analysis/residual-dependence.js` | 62.07 | **87.50** | 8 | 分组排序、合并 lag-1、方差分量手算（2×2）、设计效应公式、`R^-1` 二次型 |
| `src/cli/io.js` | 64.52 | **96.08** | 16 | 输入四种失败、stdout 单文档、stderr 进度通道、非可序列化 detail 降级 |
| `src/cli/simulate.js` | 64.62 | **98.26** | 11 | 计划结构/动作/浓度/单位全部拒绝码、`x_zMIC` 精确乘积、preset 归一化后的词表 |
| `src/app/workers/analysis-worker.js` | 64.62 | **95.15** | 16 | 任务、求值器规格、观察求值器三类边界；`ANALYSIS_API_REQUIRED` 与回调名拒绝；envelope 的 task id 兜底 |

合计新增 **112 项**（其中 6 份交接草稿 37 项、本轮新写 8 个文件 75 项），整套 805 → **954** 项。全项目分支 **84.43% → 88.12%**（`branchesHit` 9169 → 10432，`branchesFound` 10860 → 11838）。

### 二、几个测试暴露出来的真实事实（不是覆盖率数字）

1. **`x_zMIC` 与 `mg/L` 不可互换。** `simulate` 的两条分支只差一个 `unit`，但一条乘 `zMicMgPerL`、一条原样通过。测试断言两者对同一数值给出不同结果，否则"单位写错"会变成"剂量写错"。
2. **`--run-id` 不是可选项的装饰。** `research` 不传 `--run-id` 时，run id 形如 `research-v2-…-<seed>-<epoch-ms>`，**两次运行必然不同**。这条写进测试是为了防止有人把它"修"成常量，从而让两次不同运行撞成同一个 id。
3. **`planFromCoursePreset` 返回的是归一化词表**（`concentrationMgPerL`），不是输入词表（`{value, unit}`）。调用方读 `plans[0].plan` 时必须知道手里是哪一种，所以测试按字段断言而不是按整体深比较。
4. **异步求值器的处理在两个模块里不同，而且这个不同是对的。** `parameter-scan` / `monte-carlo` 把 `ASYNC_EVALUATOR_NOT_SUPPORTED` 记成**该候选/该样本的失败**并继续；`sensitivity-local` 直接抛出，因为它没有"每个候选一行"的记录位。测试分别钉住，避免有人把三者统一成一种行为。
5. **形状变化触发的是 `INVALID_EVALUATOR_RESULT`，不是 `INCONSISTENT_EVALUATOR_OUTPUT`。** 见下一节。

### 三、确认不可达的分支（没有为它们造场景）

| 位置 | 分支 | 为什么不可达 |
| --- | --- | --- |
| `src/analysis/monte-carlo.js:255` | `INCONSISTENT_EVALUATOR_OUTPUT` | `outputVector` 在 `outputNames` 已固定时**总是返回这份名字**；长度不符会先命中 `INVALID_OUTPUT_NAMES` 或逐字段有限性检查。该判断在外部没有可达路径，测试改为钉住实际触发的 `INVALID_EVALUATOR_RESULT` |
| `src/app/workers/analysis-worker.js:52` | 各 kind 内部的 `finite()` 守卫 | `createSerializableEvaluator` 先跑 `assertJsonSafe`，非有限数在那里就以 `NON_JSON_NUMBER` 失败；`finite()` 只在 spec 已被 JSON 安全检查放行后才可能被调用，因此从公开入口不可达 |
| `src/app/workers/analysis-worker.js:494-501` | `self.postMessage` 的 Worker 作用域块 | 只在真实 Worker 全局里执行；Node 测试进程没有 `self`。伪造一个 `self` 会让测试跑在与生产不同的加载路径上，本轮不做；该块只能由浏览器 smoke 覆盖（见 A3 允许清单里 `charts.js`/`main.js` 的同一理由） |
| `src/analysis/parameter-scan.js:301`、`:315` | `candidates.length === 0` 时的 `fraction`/`failureFraction` 兜底 | `SCAN_VALUES_REQUIRED` / `SCAN_CASES_REQUIRED` 保证候选集非空，三个方法都不可能产出 0 个候选 |
| `src/analysis/analysis-manifest.js:369` | `normalizedDatasetFingerprint ?? fingerprint` 的右侧 | `createAnalysisManifest` 总是同时写入三个同值字段，右侧永不求值 |
| `src/cli/io.js:116` | 进度事件不可序列化时的 `String(event?.phase ?? "unknown")` 兜底 | 只有 `event` 的 `phase` 取值本身抛错才走到这里（普通对象不会）；属于纯防御 |

这些分支**保留未覆盖**，理由是"改代码或造假状态才能触达"，不是"没写测试"。

### 四、仍然可达但未覆盖的（如实列出，未做）

- `src/analysis/analysis-manifest.js` 还剩 23 个槽位，几乎全是 `??` 链的未取侧（`options.model ?? options.modelRef ?? …`、`dataset.hash` 之后的几级回退）与 `replay.dependencies[*].version/description` 的可选字段。这些别名各写一条测试就能补齐，但边际价值低：每补一条只证明"另一个名字也能用"，而 §一 已经证明了主别名等价。
- `src/analysis/residual-dependence.js`（87.50）与 `src/analysis/metrics.js`（97.94）剩下的是退化输入分支（单曲线、空分组）。同一轮已经用"手算 2×2 方差分量"钉住了公式本身，退化输入属于另一类契约，留待后续。
- `src/cli/qc.js` 剩 3 个槽位在格式嗅探的三元表达式上；`src/cli/research.js` 剩 2 个（`workflowEligible === false` 的拒绝与 `selectedValidationUnit ?? null`）。前者需要一个不满足锁定工作流契约的内置数据集——只能靠篡改注册表构造，**不为数字造这种状态**。

### 五、基线重记与复核

`--update` 重记了两次（第一次 937 项，补测后第二次 954 项），两次 diff 都逐段看过：

- `expectedTests` 805 → 954；
- 每个目录的 `branchesHit` **只增不减**，文件级 **0 处命中下降**；
- `src/app/research` 的分支百分比 80.72（`branchesFound` 1396，`branchesHit` 仍为 1126）——这是《分支分母翻转的根因》一节记录的同一现象（分母动、分子不动），按 A1 的新规则只作信息输出，不触发失败，**没有**用 `--allow-loss` 掩盖；
- `unloadedFiles` 仍为 8 项，`lossAllowances` 未出现。

**未做 / 未验证**：`src/cli/serve.js`（行 28.36%）不在 A4 的 13 个文件里，本轮没碰；`src/app/export.js`（分支 66.67%）同理。

### 六、新规则下的晋级计数起点（P1/A1）

> 以下 954 / 960 / 965 / 972 为 2026-12-10 当时口径；当前 main @ 1221907 基线 `expectedTests` 为 **977**，最新 CI run `51646160910` 为 **981 tests（979 pass + 2 skipped）**；R11 已合并，`expectedTests` 已对齐到 **1061**（`docs/archive/rounds/R11-optimization.md`）；本快照仍按 main @ 1221907 记录 977。

A1 把门禁的强制指标换成了"命中分支数"（`branchesHit`，目录级 + 文件级），百分比只作信息输出。换规则之后，**`expectedTests` 这个晋级计数从 954 起算**——这是新规则下第一个被承认的计数起点，记录在此以免日后被当成"一直是这个数"。

| 台账 | 套件项数 | 跳过 | 通过 | 说明 |
| --- | ---: | ---: | ---: | --- |
| **不带载荷**（公开 clone、CI 常态） | **960** | 2 | 958 | 起点 954；本轮 P0 加 1 项、P2 加 5 项（其中 1 项需载荷） |
| **带载荷**（`data:acquire:figshare` 之后） | **967** | 0 | 967 | 起点 961；多出的 7 项是 `real-dataset.test.js` 的子测试从跳过转为运行 |

**两本台账不得混引。** 差值恒为 7，且**恰好**是 `real-dataset.test.js` 在缺载荷时从 8 项塌缩为 1 项造成的；`skipped` 从 0 变 2 则是 `real-dataset` 与 `deposit-structure` 各 1 项。

**本轮不晋级，保持 report-only。** 理由：`--update-tests` 会把 `expectedTests` 抬到当前值，此后"掉最多 N 项测试"就变得不可见——这正是门禁现有 `tests-exceed-expected` 警告存在的意义。P0 与 P2 加的是测试而不是改门禁，所以**让警告继续响**是正确状态，不是待修的缺陷。要晋级必须单独一次提交、单独看 diff。

**测法**（两本台账都是本机实测，不是推算）：`NODE_OPTIONS` 未设、Node v20.19.0、并发 4、`--test-timeout=600000`。不带载荷那一次把 `data/raw/figshare-bw25113-growth-v1/*.xlsx` 临时移出再移回（`/tmp/nopayload.log`，退出 0，墙钟 299 s）；带载荷那一次 967/967（`/tmp/p2-suite.log`，退出 0，墙钟 299 s）。

**本轮（T6，2026-12-10）更新到 965 / 972，并单独提交了 `--update-tests`：**

| 口径 | tests | skipped | pass | 变化 |
| --- | ---: | ---: | ---: | --- |
| 不带载荷 | **965** | 2 | 963 | T4 的 5 个许可测试（`src/app/tests/research-view.test.js`） |
| 带载荷 | **972** | 0 | 972 | 同上，另加 `real-dataset` 与 `deposit-structure` 的 7 个子测试 |

`expectedTests` 记为 **965**（不带载荷口径），因为 CI 的 coverage 作业不下载载荷。带载荷本地跑时门禁会报 `tests-exceed-expected: 972 vs 965`，这是**预期的两本账**，不是回归。

> 以上 954 / 960 / 965 / 972 为 2026-12-10 当时口径；当前 main @ 1221907 基线 `expectedTests` 为 **977**，最新 CI run `51646160910` 为 **981 tests（979 pass + 2 skipped）**；R11 已合并，`expectedTests` 已对齐到 **1061**（`docs/archive/rounds/R11-optimization.md`）；本快照仍按 main @ 1221907 记录 977。
