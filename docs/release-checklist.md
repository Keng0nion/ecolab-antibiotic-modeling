# Ecolab release checklist / 发布检查表

## 6.2.4 发布记录 / 6.2.4 release record

更新：2026-12-28；应用 `6.2.4`，分析 `2.2.0`，教学核心 `2.0.0`，教学模型 `1.0.0`，验证程序 `1.9.0`。发布说明见 [release-notes-6.2.4.md](./release-notes-6.2.4.md)。

本轮是应用层版本升级，并纳入 6.2.3 代码审阅整改轮：方程、参数默认值、优化器、数据集、模型实现与分析算法均未改变；应用版本号、回放契约、版本化示例、审阅整改代码/测试/文档与论文版本/措辞同步。

### 版本与契约

- [x] 应用 `6.2.3` → `6.2.4`：`package.json`、`package-lock.json`、`src/app/version.js`、`scripts/check-version.js`、`scripts/audit-release.js`、回放契约（`research-upgrade.js` / `research-replay.js`）、`two-stage-ui.js`、`validation/local_research_server.py`、`validation/research_replication/http_check.py` 与全部相关测试同步。
- [x] 回放契约现要求应用 `6.2.4` + 分析 `2.2.0`；`6.2.3` 生成的研究包在本构建下为 inspect-only，返回 `UNSUPPORTED_SOFTWARE_VERSION`。
- [x] 当前示例改为 `data/examples/ecolab-stage6-research-6.2.4.{json,md}`（`precision` 预设、分析 `2.2.0`；scientific SHA-256 `a9ce96f4…`）。
- [x] `6.2.3` 示例加入字节冻结集合（JSON `7c7e6999…`、MD `5711157b…`），`scripts/audit-release.js` 与生成脚本的冻结列表同步为 14 个历史文件；`5.0.0` / `6.0.0` / `6.1.0` / `6.2.0` / `6.2.1` / `6.2.2` 十二个历史文件字节未变。
- [x] 派生数据：`data/derived/parameter-precision.json` 仅 `generatedFrom.applicationVersion` 一行变化；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留历史基准。
- [x] 审阅整改：`paper_number_check` 扩展至 1,212 项；M5 新块 700–719 区间宽度实验；`_tol.py` 容差策略与 3 个脆弱测试修复；CI macOS arm64 作业（R58 新增，R61 实测 GitHub runner 无法复现逐字节 pin 后移除）；`audit:data` 显式 BLOCKED；ruff 门禁 413；docs 归档 7 份；论文措辞、表号（12–18）与 M5 结果。
- [x] 文档：三份 README、`SOURCE-README.md`、`docs/INDEX.md`（77 份顶层文档含索引，编号 1–76）、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.4.md` 与现行说明文档同步；`paper/` 版本表述同步到 6.2.4 并重编 PDF。

### 本轮验证

本机 macOS（Darwin arm64，Node `v20.19.0`，Python 3.12.7）。

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过，303 个 JS 文件。 |
| `npm run check:version` | 通过：应用 `6.2.4`、分析 `2.2.0` / `ecolab-research-analysis-v2`、核心 `2.0.0`、模型 `1.0.0`。 |
| `npm test` | **1548 项：1545 通过 / 0 失败 / 0 取消 / 3 跳过**（Node 20.19.0，685.48 秒）。 |
| `pytest validation -q`（系统 Python / numpy 1.26.4 / scipy 1.13.1） | **799 passed**，5 warnings（179.09 秒）。 |
| `build:clean` + `build:core` + `build:web` + `audit:release` | 通过（application 6.2.4）；`preset=precision`，科学回放匹配；scientific SHA-256 `a9ce96f4cb05be792067a76e24eca0db3340fc73bc8964e3c458235659d5fd0f`；manifest 180 文件，SHA-256 `6a3a22228e792be287b0c9f51e02049846785205d80b8f11a167b170bb8e17cc`；Markdown 链接检查 126 个文件；Core 7.32 MiB、Web 7.90 MiB，最大单文件 4.10 MiB。 |
| `paper_number_check.py --self-check` 与完整核对 | 通过：**1,212 OK / 0 FAIL**；`all manuscript number checks passed`。 |
| Typst 0.15.1 重编 `paper/main.pdf` | 28 页，SHA-256 `81e90fc087921d280c61b4084908b885ece3b2546708609877d5237b2fcfd530`；无 `6.2.1`/`6.2.2`/`1.5.0`/`Figure 8`；`[待作者提供]` 3 处。 |

### 分发

- 本轮仅本地提交到 `r624-version`，未 push、未开 PR；论文不公开，后续 push/PR 线程会排除 `paper/`。
- 离线压缩包与 Pages 部署沿用既有流程；本轮未重打交付物。

## 6.2.3 发布记录 / 6.2.3 release record

更新：2026-12-27；应用 `6.2.3`，分析 `2.2.0`，教学核心 `2.0.0`，教学模型 `1.0.0`。发布说明见 [release-notes-6.2.3.md](./release-notes-6.2.3.md)。

本轮是纯应用层版本升级：方程、参数默认值、优化器、数据集、源码逻辑与分析结果均未改变；仅应用版本号、回放契约、版本化示例、文档与测试同步。`paper/` 未改。

### 版本与契约

- [x] 应用 `6.2.2` → `6.2.3`：`package.json`、`package-lock.json`、`src/app/version.js`、`scripts/check-version.js`、`scripts/audit-release.js`、回放契约（`research-upgrade.js` / `research-replay.js`）、`two-stage-ui.js`、`validation/local_research_server.py`、`validation/research_replication/http_check.py` 与全部相关测试同步。
- [x] 回放契约现要求应用 `6.2.3` + 分析 `2.2.0`；`6.2.2` 生成的研究包在本构建下为 inspect-only，返回 `UNSUPPORTED_SOFTWARE_VERSION`。
- [x] 当前示例改为 `data/examples/ecolab-stage6-research-6.2.3.{json,md}`（`precision` 预设、分析 `2.2.0`）。
- [x] `6.2.2` 示例加入字节冻结集合（JSON `b3136c3e…`、MD `fce5e989…`），`scripts/audit-release.js` 与生成脚本的冻结列表同步为 12 个历史文件；`5.0.0` / `6.0.0` / `6.1.0` / `6.2.0` / `6.2.1` 十个历史文件字节未变。
- [x] 派生数据：`data/derived/parameter-precision.json` 仅 `generatedFrom.applicationVersion` 一行变化；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留历史基准。
- [x] 文档：三份 README、`SOURCE-README.md`、`docs/INDEX.md`（103 份顶层文档含索引，编号 1–102）、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.3.md` 与现行说明文档同步；`paper/` 未改。

### 本轮验证

本机 macOS（Darwin arm64，Node `v20.19.0`，Python 3.12.7）。

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过，303 个 JS 文件。 |
| `npm run check:version` | 通过：应用 `6.2.3`、分析 `2.2.0` / `ecolab-research-analysis-v2`、核心 `2.0.0`、模型 `1.0.0`。 |
| `npm test` | rebase 前实跑：**1546 项：1543 通过 / 0 失败 / 0 取消 / 3 跳过**（Node 20.19.0，505.82 秒，并发 4，181 个文件，19 个分片 job）。`data/derived/coverage-baseline.json` 的 `expectedTests` 1061 → 1546（按实际测试数更新，含新增 2 项 6.2.2 冻结示例测试）。rebase 到 `main @ 11888d8` 后 CI coverage job 通过。 |
| `pytest validation -q`（系统 Python / numpy 1.26.4 / scipy 1.13.1） | rebase 到 `main @ 11888d8` 后实跑：**754 passed / 1 skipped**，5 warnings（240.72 秒；含 C1/C2/C3 新增测试）。 |
| `build-core.js` + `build-web.js` + `audit:release` | rebase 到 `main @ 11888d8` 后实跑：通过（application 6.2.3）；`preset=precision`，科学回放匹配；scientific SHA-256 `d4432abc133772715b75b69e69af5b3cd70c31583c4764b5b1a3bcd33bddfda2`；manifest 180 文件，SHA-256 `9936d8005da2ba71918473f84b32356bd20f1334756e44109c2419c5bcb8f7ce`；Markdown 链接检查 119 个文件；Core 7.32 MiB、Web 7.90 MiB，最大单文件 4.10 MiB。 |

> **R58 整改注记（2026-12-28）**：公开克隆缺原始 XLSX 时 `npm run audit:data` 现在明确报告 `Data audit BLOCKED (not applicable in this public checkout)` 并退出 0（`--require-source` 仍失败）；`npm run build` 单条命令不再因缺原始 XLSX 失败。详见 `docs/changelog.md` 与 `docs/validation-baselines.md`。

### 分发

- 离线压缩包 `ecolab-6.2.3-dist.zip` 作为资产附加到 GitHub Release；内容为 `core/`、`web/` 与 `release-manifest.sha256`，由 `build-core` / `build-web` / `audit-release` 生成并校验。
- Pages 继续从 `main` 自动部署 `dist/web/`。

## 6.2.2 发布记录 / 6.2.2 release record

更新：2026-12-25；应用 `6.2.2`，分析 `2.2.0`，教学核心 `2.0.0`，教学模型 `1.0.0`。发布说明见 [release-notes-6.2.2.md](./release-notes-6.2.2.md)。

本轮是应用层发布：方程、参数默认值、优化器、数据集与分析结果均未改变；应用版本号、回放契约、版本化示例、首屏 JS 加载与文档随之更新。`paper/` 未改。

### 版本与契约

- [x] 应用 `6.2.1` → `6.2.2`：`package.json`、`package-lock.json`、`src/app/version.js`、`scripts/check-version.js`、`scripts/audit-release.js`、回放契约（`research-upgrade.js` / `research-replay.js`）、`two-stage-ui.js`、`validation/local_research_server.py`、`validation/research_replication/http_check.py` 与全部相关测试同步。
- [x] 回放契约现要求应用 `6.2.2` + 分析 `2.2.0`；`6.2.1` 生成的研究包在本构建下为 inspect-only，返回 `UNSUPPORTED_SOFTWARE_VERSION`。
- [x] 当前示例改为 `data/examples/ecolab-stage6-research-6.2.2.{json,md}`（`precision` 预设、分析 `2.2.0`）。
- [x] `6.2.1` 示例加入字节冻结集合（JSON `49767b0f…`、MD `0f97c872…`），`scripts/audit-release.js` 与生成脚本的冻结列表同步为 10 个历史文件；`5.0.0` / `6.0.0` / `6.1.0` / `6.2.0` 八个历史文件字节未变。
- [x] B4 直接导入：`src/app/research/controller.js` 与 `dataset-loader.js` 改从 `analysis/dataset-import.js`、`analysis/fingerprint.js` 直接导入；首屏闭包 66 → 33 模块（raw -55.4%）。
- [x] 可选懒加载 controller：`src/app/main.js` 首次进入 `#/research` 动态导入；占位加载态、独立错误文案、焦点恢复、失败路由竞态守卫、enter token 去重、加载中禁用保存/恢复；首屏闭包 23 模块（raw -76.0%）。
- [x] 派生数据：`data/derived/parameter-precision.json` 仅 `generatedFrom.applicationVersion` 一行变化；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留 6.2.1 历史基准。
- [x] 文档：三份 README、`SOURCE-README.md`、`docs/INDEX.md`（102 份顶层文档含索引，编号 1–101，含 R16）、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.2.md`、`docs/archive/rounds/R21-6.2.2-proposal.md` 与现行说明文档同步；`paper/` 未改。

### 本轮验证

本机 macOS（Darwin arm64，Node `v20.19.0`，Python 3.12.7）。

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过，225 个 JS 文件。 |
| `npm run check:version` | 通过：应用 `6.2.2`、分析 `2.2.0` / `ecolab-research-analysis-v2`、核心 `2.0.0`、模型 `1.0.0`。 |
| `npm test` | rebase 前实跑：**987 项：980 通过 / 3 失败 / 2 取消 / 2 跳过**（Node 20.19.0，约 1117 秒）；3 失败与 2 取消均为 `scripts/tests/release.test.js` 在 load 270 下 600 秒超时。 |
| `npm run test:release` | **92/92 通过**，0 失败（含 `release.test.js`，在 `build:public` 内运行）。 |
| `pytest validation/tests -q`（numpy 2.5.5 venv / scipy 1.18.1） | **706 passed / 1 failed / 4 skipped**（571.43 秒；唯一失败为 R15 `test_tobit_slope_sandwich_matches_numerical_score_formula`，macOS + scipy 1.18.1 下局部 L-BFGS-B 返回 ABNORMAL；Linux CI 通过）。 |
| `pytest validation/tests -q`（系统 Python / numpy 1.26.4 / scipy 1.13.1） | **711 passed，0 failed**（264.28 秒；rebase 到 `main @ efc75b9` 后；含 R10/R13/R19/R14/R15/R18/R20/R22/R23/R24/R25/R26/R27/R28/R29/R30/R31/R32/R33 等已合并轮次）。 |
| `paper_number_check.py --root <R07 证据包>` | 通过（all manuscript number checks passed）。 |
| `build-core.js` + `build-web.js` + `audit:release` | rebase 前实跑：发布审计通过（application 6.2.2）；`preset=precision`，科学回放匹配；scientific SHA-256 `c026c4a6ad467bd97e7622fd6ae0d381c3c0706bde301a4f967923a93889c337`；Markdown 链接检查 94 个文件；manifest 180 文件；Core 7.32 MiB、Web 7.90 MiB，最大单文件 4.10 MiB。 |
| `npm run check:reproducible` | 通过；两个干净临时构建 180 文件逐字节一致。 |
| headless Chrome 懒加载 smoke | 6 检查项通过；初始 `#/learn` 24 个 JS 请求且未请求 controller；导航 `#/research` 额外 10 个；深链 34 个；无 console/page 错误。 |
| `scripts/smoke-startup-chrome.js` | rebase 前实跑：断言通过（normal、withoutStorage、watchdog）；脚本清理临时 profile 时 ENOTEMPTY，非产品失败。 |
| `npm run audit:data` | 未运行；本轮不改数据注册表/原始数据，`build:public` 不包含该命令。 |

> 注：rebase 到 `main @ efc75b9` 后按 Captain 指示复跑 `pytest validation/tests -q`：numpy 2.5.5 venv / scipy 1.18.1 为 706 passed / 1 failed / 4 skipped（唯一失败为 R15 `test_tobit_slope_sandwich_matches_numerical_score_formula`，macOS + scipy 1.18.1 特有，Linux CI 通过）；系统 Python numpy 1.26.4 / scipy 1.13.1 为 711 passed，0 failed。其余验证为 rebase 前实跑结果，最终合并前会在新 main 上重跑。

### 分发

- 离线压缩包 `ecolab-6.2.2-dist.zip` 作为资产附加到 GitHub Release；内容为 `core/`、`web/` 与 `release-manifest.sha256`，由 `build-core` / `build-web` / `audit-release` 生成并校验。
- Pages 继续从 `main` 自动部署 `dist/web/`。

## 历史未发布记录（2026-12-09）：预测带覆盖率口径修正 / Historical unreleased: prediction-band coverage semantics

> **2026-12-25 注记（R12）**：本文件「历史未发布记录」节是 **2026-12-09 的快照**（650 项 / 90.10% / 83.42% / 93.96%），保留作历史记录。R11/R13 已合并（`origin/r11-tests` @ `b62f1bf`）：`data/derived/coverage-baseline.json` 的 `expectedTests` 为 **1061**，Node **1061 tests（1059 pass + 2 skipped）**、pytest **420 passed**、JS **226** 文件。R11/R13 合并前 main @ 1221907 基线为 981 tests（979 pass + 2 skipped）、`expectedTests` 977；该快照 CI run `51646160910` gate overall 行 93.44% / 分支 88.16% / 函数 95.54%。当前覆盖率口径见 [代码覆盖率报告](./coverage-report.md) 的「当前基线快照」。

更新：2026-12-09。应用 `6.2.1`、分析 `2.2.0`、教学核心 `2.0.0`、教学模型 `1.0.0` 均未变。本轮只改证据工具与文档：`src/` 未改动，预测带半径与全部已发布数值不变，示例未重生成。

### 变更范围

- **文案与 UI（唯一进入 `src/` 的改动）**：`src/app/i18n.js` 的中英 `research.growth.predictionLimitation` 增加"仅对同批次成立、跨轮次/跨培养基显著下降"；`src/app/research/view.js` 的预测带面板新增"校准来源"行，读取已有 unit id 与 observation conditions 显示校准曲线数、是否同批次、是否单一培养基，**不改 schema、不改分析契约**。i18n 字符串不在黄金示例内，也不参与任何冻结哈希（已核对），无需重生成示例。
- 证据工具：`scripts/benchmarks/lib/prediction-coverage.js`、`scripts/benchmarks/prediction-band-coverage.js`、新增 `conformal-marginal-coverage.js`、`conformal-round-transfer.js`、`conformal-cross-condition.js`、`conformal-selection-transfer.js`、`conformal-round-aware.js`、`scripts/build-cross-condition-panel.js`，以及六个测试文件。
- 产物：`data/derived/prediction-band-coverage.json` 升到 `schemaVersion 2.0.0`；新增 `conformal-marginal-coverage.json`、`conformal-round-transfer.json`、`conformal-cross-condition.json`、`conformal-selection-transfer.json`、`conformal-round-aware.json`。
- 新增派生数据集 `validation/datasets/figshare-cross-condition-panel-v1/`：Round02 的 24 个培养基 × 12 条完整曲线。原始工作簿被 `.gitignore` 排除，入库的是派生 JSON/CSV/checksums/README。
- `prediction-band-coverage.json`：`futureReplicates` 默认从 200 提高到 **2 000**；新增精确目标 k/(n+1) 示例（n=4→4/5=0.800；n=20 时 90%→19/21、95%→20/21）与 Monte-Carlo 相对标准误。
- `conformal-marginal-coverage.json`：新增 `gapCurveSensitivity`，分析 192 条缺口曲线（40–43 点）的偏移/时移/斜率差异，并按可用点计分测覆盖（完整曲线 81.32%，缺口曲线 84.72%，池内同批次、`DEVELOPMENT_ALREADY_VIEWED`）。
- `conformal-selection-transfer.json`：冻结选法后做样本外检验——分层 12 条池内 82.5%，从未参与排序的 Round04 仅 51.0%，Round02 面板 0%。**分层收益不跨批次。**
- `conformal-round-aware.json`：leave-one-round-out / Mondrian / weighted 三种构造并列评估；明确两三个轮次估不出轮间方差，不承诺轮次随机效应。
- `package.json`：新增 `benchmark:marginal`、`benchmark:round-transfer`、`benchmark:cross-condition`、`benchmark:selection-transfer`、`benchmark:round-aware`、`data:build:panel`、`test:coverage` 七个脚本，并把新增文件加入 `check:syntax`。
- `.github/workflows/coverage.yml`：report-only 覆盖率 job（Node 20.19.0，**无门禁**；2026-12-09 当时状态；当前已有 report-only 覆盖率门禁，见 [代码覆盖率报告](./coverage-report.md)）。
- 文档：`docs/prediction-band-coverage.md` 重写；新增 `docs/coverage-change-design.md`（两项仅设计、未实现）与 `docs/coverage-report.md`（逐文件覆盖率与短板）；`docs/limitations.md`、`docs/external-model-test.md`、`docs/changelog.md` 与三份 README 同步。

### 本轮验证

本机 macOS（Darwin，Node `v22.23.4`）。

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过，含全部新增文件。 |
| `npm run check:version` | 通过：应用 `6.2.1`、分析 `2.2.0`、核心 `2.0.0`、模型 `1.0.0`。 |
| `npm run audit:data` | 通过：1 个模型、1 个参数组、14 个来源、7 条数据集记录、6 条药物记录。 |
| `npm test` | 本地含 gitignore 的 Figshare 原始工作簿：**657 项全过 / 0 失败 / 0 跳过**。公开检出（无原始 XLSX）：**650 项 / 649 通过 / 0 失败 / 1 跳过**（`real-dataset.test.js` 的可选 admission 用例）。两者差异 7 项完全来自那三个 XLSX。 |
| `npm run benchmark:coverage` | 通过，约 313 秒（`futureReplicates=2000`）；产物含精确目标与 MC 相对标准误。 |
| `npm run benchmark:marginal` | 通过；连续两次运行产物**逐字节一致**，且新增块之外字段与上一版逐字节相同。 |
| `npm run benchmark:round-transfer` / `cross-condition` / `selection-transfer` / `round-aware` | 均通过，连续两次运行产物**逐字节一致**。 |
| `npm run data:build:panel` | 通过；大小 + MD5 + SHA-256 三重校验，重复运行逐字节一致。 |
| `build-core.js` + `build-web.js` + `audit:release` | 发布审计通过；`preset=precision`，科学回放匹配，`scientific SHA-256` 仍为 `0d246a8d…`，无数值漂移；42 个 Markdown 文件链接通过。 |
| `npm run test:coverage` | 见下方代码覆盖率基线。 |

### 代码覆盖率基线（Node 内置，无第三方依赖）

`npm run test:coverage` = `node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=8`。两个口径都要报，不能混用：

| 口径 | 测试 | 行 | 分支 | 函数 |
| --- | --- | ---: | ---: | ---: |
| **CI 实际结果**（Node 20.19.0，无沙箱注入；run `48276797698`） | 650 / 649 过 / 1 跳过 | **90.10%** | **83.42%** | **93.96%** |

本机诊断口径包含 4 个外部注入文件，不属于项目代码。**项目覆盖率以 CI 的 90.10% / 83.42% / 93.96% 为准。** 下方逐文件表来自本机报告，解读时应排除外部注入行。

| 指标 | 全文件 |
| --- | --- |
| 行 | **90.10%** |
| 分支 | **83.42%** |
| 函数 | **93.96%** |

逐文件表、未加载文件、Top 20 未覆盖分支、目录级下限建议、变异测试与 CI/慢测试治理见 [代码覆盖率报告](./coverage-report.md)。

**并发度是必须的，不是优化。** 默认并发下 22 分钟耗尽沙箱 capability，`release.test.js` 的 `rejects CV score` 插桩耗时 936 秒，3 个文件因 600 秒预算超时。加 `--test-concurrency=8` 后 9 分钟跑完；已在 Node 20.19.0 实测两个 flag 均可用。本版未设覆盖率门禁，只记录基线。

### 仍未验证

- 覆盖率门禁未设：已有 CI report-only job 与目录级下限建议，但尚未在 CI 拦截；也未使用 `--test-coverage-include` 把未加载文件计为 0%。（2026-12-09 当时状态；当前已有 report-only 覆盖率门禁，仍不拦截构建，见 [代码覆盖率报告](./coverage-report.md)。）
- 边界 fixture（负 OD / 缺 t=0 / 中间缺口 / 重复时间点 / 列错位）未从 Round01 派生。
- `data/derived/conformal-marginal-coverage.json` 只覆盖 Cond00003、Round01、`training_mean` 分支。
- `data/derived/conformal-round-transfer.json` 只有一个条件（`Cond00007`）。
- `data/derived/conformal-cross-condition.json` 只有一个轮次（Round02）。轮次被固定是设计意图（隔离条件轴），代价是条件 × 轮次的交互未测；24 个条件也是 120 个合格条件里的等距样本，不是随机样本。
- 跨条件池化只回到 75.4%，且校准单元扫描停在 74–76%；"在目标培养基上拟合、只跨条件校准"这一部署上不可得的情形没有测。
- 分层选法只试了按离散度分层一种；按轮次、平板或培养基成分分层未比较。样本外检验（结果 I）表明按离散度分层的池内收益不迁移，因此不建议把它当作跨批次修复。
- 时变带宽只做到"测量"：`bandShape.timeWeighted` 证明同一同时性保证下带宽可再窄 38%，但**未进入 `src/`**。采用它等于改变输出契约（带不再是常数半径），按约束需要分析版本号升级，本轮不做。
- 界面已显示可交换边界（i18n 中英 + 预测带面板校准来源行），但在不带 Round 标记或条件元数据的导入数据上会显示「无法判定」，这是刻意不猜测。

## 6.2.1 发布记录 / 6.2.1 release record

更新：2026-12-02；应用 `6.2.1`，分析 `2.2.0`，教学核心 `2.0.0`，教学模型 `1.0.0`。发布说明见 [release-notes-6.2.1.md](./release-notes-6.2.1.md)。

本轮是应用层发布：方程、参数默认值、优化器、数据集与分析结果均未改变，只有应用版本号、回放契约的应用版本要求、版本化示例与文档随之更新。

### 版本与契约

- [x] 应用 `6.2.0` → `6.2.1`：`package.json`、`src/app/version.js`、`scripts/check-version.js`、`scripts/audit-release.js`、回放契约（`research-upgrade.js` / `research-replay.js`）与全部相关测试同步。
- [x] 回放契约现要求应用 `6.2.1` + 分析 `2.2.0`；`6.2.0` 生成的研究包在本构建下为 inspect-only，返回 `UNSUPPORTED_SOFTWARE_VERSION`，与 6.1.0 包在 6.2.0 下的处理一致。
- [x] 当前示例改为 `data/examples/ecolab-stage6-research-6.2.1.{json,md}`（`precision` 预设、分析 `2.2.0`）。
- [x] `6.2.0` 示例加入字节冻结集合（JSON `4648e4ce…`、MD `833a0816…`），`scripts/audit-release.js` 与生成脚本的冻结列表同步为 8 个历史文件；`5.0.0` / `6.0.0` / `6.1.0` 六个历史文件字节未变。

### 本轮验证

本机 macOS（Darwin，Node `v22.22.2`）。

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过。 |
| `npm run check:version` | 通过：应用 `6.2.1`、分析 `2.2.0` / `ecolab-research-analysis-v2`、核心 `2.0.0`、模型 `1.0.0`。 |
| `npm test` | **630 项：629 通过 / 0 失败 / 1 跳过**，约 240 秒。 |
| `npm run test:release` | **86/86 通过**，0 失败，约 135 秒。 |
| `npm run example:research` | 生成 `6.2.1` 示例；`6.2.0` 及更早历史文件字节未变。 |
| `npm run benchmark:precision` | 产物仅 `applicationVersion` 由 `6.2.0` 变为 `6.2.1`，数值逐项相同。 |
| `npm run benchmark:coverage` | 同上，仅版本字段变化。 |
| `npm run benchmark:external` | 同上，仅版本字段变化。 |
| `build-core.js` + `build-web.js` + `audit-release.js`（临时目录） | 发布审计通过（application 6.2.1）；`preset=precision`，科学回放匹配；38 个 Markdown 链接通过；Core 7.32 MiB、Web 7.86 MiB，最大单文件 4.10 MiB。 |
| `npm run audit:data` | **未通过**：本地缺少 `data/raw/figshare-bw25113-growth-v1/` 下三个被 gitignore 的 XLSX 载荷，报 `ENOENT`。这是全新克隆的既有状态（6.2.0 记录亦注明"文件在位时通过"），与本次版本变更无关；需要时先运行 `npm run data:acquire:figshare`。 |

三个基准产物重跑后与提交版本逐字节比较，差异仅为 `applicationVersion` 一行，可作为"本轮无数值漂移"的证据。

### 分发

- 离线压缩包 `ecolab-6.2.1-dist.zip` 作为资产附加到 GitHub Release；内容为 `core/`、`web/` 与 `release-manifest.sha256`，由 `build-core` / `build-web` / `audit-release` 生成并校验。
- Pages 继续从 `main` 自动部署 `dist/web/`。

## 6.2.0 发布记录 / 6.2.0 release record

更新：2026-11-26；应用 `6.2.0`，分析 `2.2.0`，教学核心 `2.0.0`，教学模型 `1.0.0`。发布说明见 [release-notes-6.2.0.md](./release-notes-6.2.0.md) 与 [release-notes-analysis-2.2.0.md](./release-notes-analysis-2.2.0.md)。

### `acquisition.json` 缺失的根因与修复

- 现象：从 GitHub 取得 6.1.0 后运行 `npm run check` / `npm run audit:data` 报 `figshare-bw25113-growth-v1.paths.acquisitionMetadata cannot read data/raw/figshare-bw25113-growth-v1/acquisition.json: ENOENT`。
- 根因：`data/raw/` 整目录被 `.gitignore` 排除，但 `scripts/audit-data.js` 把 `acquisitionMetadata` 列为必需路径并校验其 SHA-256（`8a2aa270…`）。克隆产物因此缺少该清单。
- 修复：`.gitignore` 改为只放行 `data/raw/figshare-bw25113-growth-v1/acquisition.json`，三个 XLSX 载荷继续忽略；`audit:data` 的缺失报错补充 `git checkout --` 与 `npm run data:acquire:figshare` 两条恢复路径。发布产物仍不含 `data/raw/`（`build-web` / `build-core` 的 `assertMissing` 未改）。
- 复现验证：临时改名该文件后 `npm run audit:data` 复现同一错误并显示新提示；恢复后 SHA-256 仍为 `8a2aa270…`，审计通过。

### Excel（`.xlsx`）直接导入

- 新增 `src/app/research/xlsx-import.js`：纯 JS 读取 ZIP 中央目录与第一个工作表，支持 stored 与 deflate 条目，`DecompressionStream("deflate-raw")` 解压（Chrome/Edge 103+、Safari 16.4+、Firefox 113+、Node 21+），无第三方依赖。
- 转换结果交给既有严格导入器：列名、单位、测量语义、删失与范围校验仍由 `src/analysis/dataset-import.js` 负责；Excel 只是传输格式，不改变任何科学语义。
- 记录 `sourceFormat: "xlsx"`，并写入 `XLSX_FIRST_WORKSHEET_ONLY` 导入警告（工作表名、工作表数、行列数）；CSV / Excel 都必须显式填写 `datasetId`、标题、许可。
- 明确拒绝并给出稳定错误码：`.xls`（`XLSX_LEGACY_FORMAT`）、加密（`XLSX_ENCRYPTED`）、ZIP64（`XLSX_ZIP64`）、不支持的压缩方法（`XLSX_COMPRESSION`）、越界路径（`XLSX_UNSAFE_PATH`）、空表（`XLSX_EMPTY`）、无工作表（`XLSX_NO_WORKSHEET`）、超过 100 000 行 × 256 列（`XLSX_TOO_WIDE`）、解压失败（`XLSX_CORRUPT`）。
- 真实工作簿核对：`BW25113_GrowthDataEvaluation.xlsx` → 13 609 行 × 10 列；`BW25113_Medium composition.xlsx` → 13 609 行 × 47 列；`BW25113_Growth_Round01.xlsx` 是每孔一列的宽表，按设计返回 `XLSX_TOO_WIDE`，提示先转成长表。

### 本轮验证

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过（`src/app/research/xlsx-import.js` 已登记）。 |
| `node --test src/app/tests/xlsx-import.test.js` | **14/14 通过**（shared/inline string、稀疏单元格、实体、矩形填充、deflate/stored、默认解压器，以及 9 类拒绝路径）。 |
| `node --test src/app/tests/research-controller.test.js` | **68/68 通过**，含 XLSX→CSV→worker 全链路、`sourceFormat`、警告、CSV 元数据必填、`.xls` 与损坏文件拒绝。 |
| `npm test` | **633/633 通过**，0 失败/取消/跳过；约 505–719 秒（随主机负载）。 |
| `npm run test:release` | **82/82 通过**，约 311 秒。 |
| `npm run check:reproducible` | 两次干净临时构建 **175 个文件逐字节一致**。 |
| `scripts/build-core.js` + `build-web.js` + `audit-release.js`（临时目录） | 发布审计通过（application 6.2.0）；`preset=precision`，科学回放匹配；45 个 Markdown 链接通过；Core 7.32 MiB、Web 7.86 MiB。 |
| `npm run audit:data` | 通过（文件在位时）；文件缺失时复现用户报告的错误并显示新提示。 |

并发全量测试曾让 `release audit checks temporary products` 的子进程 60 秒预算超时（该测试单独运行 14 秒通过）。按既有原则只把该测试的 build/audit 子进程预算提到 240 秒，断言未改。

### 版本与示例（已完成）

- [x] 应用 `6.1.0` → `6.2.0`：`package.json`、`src/app/version.js`、`scripts/check-version.js`、回放契约（`research-replay.js` / `research-upgrade.js`）、版本门禁与全部测试同步。
- [x] 当前示例改为 `data/examples/ecolab-stage6-research-6.2.0.{json,md}`（`precision` 预设、分析 `2.2.0`）；JSON SHA-256 `4648e4ce…`。
- [x] `5.0.0`、`6.0.0`、`6.1.0` 六个历史文件字节未变；6.1.0 从 HEAD 恢复为发布字节（JSON `f13ebd58…`，MD `7ec7127c…`）。
- [x] `docs/release-notes-6.2.0.md` 与 changelog 的 6.2.0 段完成。

### 发布与线上复验

- 提交 `ca40757` 已推送到 `Keng0nion/ecolab-antibiotic-modeling` 的 `main`；Pages workflow [45840356037](https://github.com/Keng0nion/ecolab-antibiotic-modeling/actions/runs/45840356037) 的 build 与 deploy 均成功。
- GitHub Release [`v6.2.0`](https://github.com/Keng0nion/ecolab-antibiotic-modeling/releases/tag/v6.2.0) 已创建并标记为 Latest，标签指向 `ca40757`；未附加离线压缩包，分发以 Pages 与仓库源码为准。
- 线上 `https://keng0nion.github.io/ecolab-antibiotic-modeling/src/app/version.js` 返回 `APPLICATION_VERSION = "6.2.0"`；`src/app/research/xlsx-import.js` 返回 HTTP 200；`data/raw/figshare-bw25113-growth-v1/acquisition.json` 返回 404，确认来源清单只留在仓库、不进入发布产物。
- 未修改 `Keng0nion.github.io` 官网入口：本轮授权范围是仓库、Pages 与 Release。

### 分析 2.2.0 精度分层（含在 6.2.0 内）

更新：2026-11-26；应用 `6.2.0`，分析 `2.2.0`，教学核心 `2.0.0`，教学模型 `1.0.0`。科学细节见 [parameter-precision.md](./parameter-precision.md)。

- [x] 查清 `profileLikelihoodPoints` 的合法区间为 `[5, 11]`（`src/analysis/research-workflow.js` 的 `researchWorkflowConfiguration` → `integerOption(..., 5, 11)`），越界返回 `INVALID_WORKFLOW_LIMIT`（不是 `INVALID_WORKFLOW_OPTION`）；最大合法值 11 仍不足以替代求根。
- [x] 端点改为“网格括号 + 确定性二分 + 线性插值”，无 `Date.now()`、无墙钟、无随机数；同一输入两次运行产物 SHA-256 相同。
- [x] 新增 `src/analysis/residual-dependence.js` 与单元测试：AR(1) 块二次型、随机截距 Woodbury 修正、设计效应、阈值求根。
- [x] `precision` 预设贯通 UI select、中英文案、CLI 用法、回放选项、导出元数据与测试；`small` 仍是默认，`standard` 行为不变。
- [x] 当前示例以 `precision` 重新生成；`5.0.0` / `6.0.0` / `6.1.0` 六个历史文件字节未变。
- [x] 状态型结果（单时间点、秩亏）仍返回 `NOT_IDENTIFIABLE`，且不产生参数、预测、残差、`growthComparison`、`researchPackage` 或 `manifest`。
- [x] 修复发布审计的单向预设比较：`precision` 与 `standard` 共用优化预算，旧检查无法区分二者；现按 `researchWorkflowConfiguration` 解析后双向比较，`rejects stale preset` 恢复为有效断言。

### 已执行验证（本轮）

本机 macOS（Darwin，Node `v22.22.2`）。

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过（含新增 `src/analysis/residual-dependence.js`）。 |
| `npm run check:version` | 通过：应用 `6.1.0`、分析 `2.2.0` / `ecolab-research-analysis-v2`、核心 `2.0.0`、模型 `1.0.0`。 |
| `npm run audit:data` | 通过：1 model、1 parameter set、14 sources、7 dataset records、6 drug records。 |
| `npm test` | **610/610 通过**，0 失败/取消/跳过，约 293 秒。 |
| `npm run test:release` | **77/77 通过**，0 失败，约 145 秒。 |
| `npm run benchmark:precision`（两次） | 产物 SHA-256 均为 `b2d134e8…`，stdout 逐字节一致；无墙钟字段。 |
| `npm run benchmark:external` | 产物 SHA-256 `63bb513a…`，48 条留出覆盖 35/48 = 72.92%，`band.available` 5/5 折为 `false`。 |
| `npm run benchmark:coverage` | 20 000 次重复：IID 73.08%、AR(1) 82.13%、2× 偏移 84.42%、4× 偏移 53.29%，与文档一致。 |
| `npm run example:research`（两次） | 6.1.0 示例字节一致：JSON `156c9ec9…`，Markdown `29c0fbd2…`；历史哈希未变。 |
| `node scripts/build-core.js` + `build-web.js` + `audit-release.js`（临时目录） | 发布审计通过；`preset=precision`，科学回放匹配；43 个 Markdown 链接通过；Core 7.32 MiB、Web 7.85 MiB，最大单文件 4.10 MiB。 |
| `npm run check:reproducible` | 两次干净临时构建 **175 个文件逐字节一致**。 |
| `node bin/ecolab.js research --preset precision` | 成功，`FIT_COMPLETED` / profile `ASSESSED`，28498 次 profile 重拟合评价，空载 10.2 秒。 |

- `npm run build:public` 的 `build:clean` 步骤被宿主沙箱的批量删除保护拦截（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`，`dist/` 173 个文件）。未绕过该保护，改为等价的“临时目录干净构建 + 发布审计 + 可复现构建”三件事分别执行，断言未删减。
- 历史文件哈希（本轮前后一致）：5.0.0 JSON `f3365e5c…`、5.0.0 MD `05ca4c25…`、6.0.0 JSON `f5929dae…`、6.0.0 MD `2b451d5b…`。
- 浏览器小预设集成测试 `src/app/tests/research-api-integration.test.js` 通过；`research.progress.profile_likelihood` 中英文案均存在，且测试对每个实际出现的 phase 逐语言断言文案存在。

## 6.1.0 fit-status and audit release / 拟合状态与审计版本

更新：2026-11-26；应用 `6.1.0`，分析 `2.1.0`，教学核心 `2.0.0`，教学模型 `1.0.0`。6.0.0 release record follows unchanged below.

- [x] Shared exact-observation gates cover censored-likelihood and OD least-squares fit entry points; local rank-deficient OD fits return status only.
- [x] Results record convergence, all boundary hits, σ lower-bound status and profile state; unassessed profiles are explicit.
- [x] Import readiness, status-only fit presentation, parameter boundary lists and result-linked exports are covered by Node view/export tests.
- [x] Current transferred parameter set records teaching-only purpose and research-fit ineligibility.
- [x] Foerster 2016 S1/S2 informative-row fixture records source, units and exclusions; Regoes algebraic regression tests run through the scientific model evaluator.
- [x] App / analysis versions advanced to `6.1.0` / `2.1.0`; 6.0.0 example bytes remain preserved and are referenced as historical.
- [x] Version compatibility contract: `schemas/analysis-run.schema.json` accepts analysis `2.1.0` while `1.0.0` / `2.0.0` manifests remain valid; replay input treats `preset` as optional so 6.0.0 packages stay inspect-only rather than invalid.
- [x] Current example regenerated as `data/examples/ecolab-stage6-research-6.1.0.{json,md}`; the four frozen 5.0.0 / 6.0.0 files kept their recorded SHA-256 before and after generation.
- [x] Focused checks, full Node suite, public build and real-browser import → fit → export → reload flow executed; observed results are recorded below.

### 6.1.0 已执行验证

本机 macOS（Darwin，Node `v22.22.2`）。验证期间主机存在与本任务无关的外部高负载（load average 6–20），因此测试墙钟时间明显长于空闲机器；所有断言未删减，超时预算只做环境性调整（见下）。

| 命令 | 实际结果 |
| --- | --- |
| `npm run check:syntax` | 通过（含新增 `src/cli/*`、`scripts/benchmarks/*`、`predictive-diagnostics.js`）。 |
| `npm run check:version` | 通过：应用 `6.1.0`、分析 `2.1.0` / `ecolab-research-analysis-v2`、教学核心 `2.0.0`、模型 `1.0.0`。 |
| `npm run audit:data` | 通过：1 model、1 parameter set、14 sources、7 dataset records、6 drug records。 |
| `npm run test:release` | **77/77 通过**，0 失败/取消/跳过，约 199 秒。 |
| `npm test` | **590/590 通过**，0 失败/取消/跳过，约 270 秒。 |
| `npm run build:public` | 通过：干净 Core/Web 构建与发布审计；示例严格包检查通过、科学回放匹配（abs=1e-10, rel=1e-8）；39 个 Markdown 文件链接检查通过；Core 7.29 MiB、Web 7.81 MiB，最大单文件 4.10 MiB。 |

- 示例生成确定性：连续两次 `npm run example:research` 产物字节一致；科学结果 canonical SHA-256 为 `1f261285e1d4d597451b33110c277f726f73eae36cfa56659ec1e34c5904d9c8`，preset `small`，根种子 `123456789`。
- 历史文件哈希（生成前后一致）：5.0.0 JSON `f3365e5c616597c042aa87eb76040b620955f4ea9e8865c77b83e5245acc41b8`；5.0.0 Markdown `05ca4c25a2327f81119ee7af609d2536c1ec7072f35a4532f32319406f416bbd`；6.0.0 JSON `f5929dae8d22c9b6bc6839abb19d5e92dfa458566e9dd31cb2f82175e5c1d41f`；6.0.0 Markdown `2b451d5bd26add57098e0a6a7eabcc2a531bd945b710dd104b735a12efec1527`。
- 本轮发现并修复的回归：工作区曾用 6.1.0 代码覆盖 6.0.0 示例，并把新字节写入发布审计的历史哈希；现已恢复 6.0.0 原始字节，审计与示例引用改为 HEAD 记录。CSV 导出的 `random_algorithm` 曾因读取不存在的 `runMetadata.randomAlgorithm` 而为空，现读取 `runMetadata.seeds.algorithm` 并由测试断言具体值。状态型结果（单时间点、秩亏）曾使 v2 工作流在缺少 `researchPackage` 时抛 `TypeError`，现按状态输出返回，不伪造比较。
- 超时预算调整（仅环境预算，未放宽断言）：发布审计测试 `120s → 600s`（隔离约 60 秒，主机高负载下约 126 秒）；浏览器 API 集成测试 `30s → 120s`（隔离约 12 秒，高负载并发下约 50 秒）。

### 6.1.0 浏览器记录

2026-11-26，Chromium 真实浏览器会话，服务 `dist/web` 于 `http://127.0.0.1:43118`。全流程在同一真实浏览器会话内完成：

- 导入：内置 BW25113 数据加载并校验 SHA-256 `67b5fc27…f03817`，528 观测 / 12 独立单元 / 0 错误，显示“精确合约 · 可运行”，一键锁定工作流启用。
- 拟合：`small` 预设、默认种子 `1582041777`；真实 Worker 完成运行，结果页显示“拟合未收敛 · 需复核”、轮廓似然“未评估”、贴边参数 0、σ 下界“—”；completed=true / converged=false / identified=false / precisionAssessed=false；训练 352 观测 / 8 单元，开发比较 176 / 4；终止原因 `maximum_evaluations`。
- 导出：完整结果 JSON 记录应用 `6.1.0`、种子 `1582041777`、`settings.preset="small"`、RNG `xoshiro128ss-splitmix32-v1`、`training.status=FIT_NOT_CONVERGED`、边界列表为空、`sigmaAtLowerBound=null`、profile `NOT_ASSESSED`；数据集 CSV 头部记录 `application_version: 6.1.0`、`random_seed: 1582041777`、`random_algorithm: xoshiro128ss-splitmix32-v1`、`fit_status: FIT_NOT_CONVERGED` 与完整 `run_settings_json`。
- 重开：刷新后恢复保存的数据集与分析记录（同一 runId，状态“已完成”，数据集引用 `figshare-bw25113-growth-v1@1.0.0 · r1`），结果状态标签与“打开结果”均可用；设计区默认值恢复为种子 `1582041777`、预设 `small`。
- 研究包导入：当前 6.1.0 包检查为“版本兼容 · 等待显式重放”，显式重放返回“重放匹配”并显示比较报告与预览指标；历史 6.0.0 包检查为“仅检查 · 不可重放”，原因 `UNSUPPORTED_SOFTWARE_VERSION` 与 `UNSUPPORTED_GROWTH_COMPARISON_IMPLEMENTATION`，重放按钮禁用。
- 控制台无错误；观察到的应用请求均为 `127.0.0.1`，仅有构建未包含的 `favicon.ico` 404。未执行跨浏览器、窄屏、读屏或性能 P95 矩阵。

### 6.1.0 发布与线上复验

- 提交 `7cb8de8`（功能）、`96e1a47`（发布记录）、`f56a641`（README 拟合状态与轮廓似然说明）已推送到 `Keng0nion/ecolab-antibiotic-modeling` 的 `main`；Pages workflow [45764449041](https://github.com/Keng0nion/ecolab-antibiotic-modeling/actions/runs/45764449041)、[45764906384](https://github.com/Keng0nion/ecolab-antibiotic-modeling/actions/runs/45764906384)、[45767402777](https://github.com/Keng0nion/ecolab-antibiotic-modeling/actions/runs/45767402777) 均成功。
- GitHub Release [`v6.1.0`](https://github.com/Keng0nion/ecolab-antibiotic-modeling/releases/tag/v6.1.0) 已创建并标记为 Latest，标签指向 `f56a641`；未附加离线压缩包，分发以 Pages 与仓库源码为准。
- 线上 `https://keng0nion.github.io/ecolab-antibiotic-modeling/` 返回 `APPLICATION_VERSION = "6.1.0"`，页面标题与页脚显示 Ecolab 6.1.0；真实 Chromium 打开研究页并加载内置数据，显示同一 SHA-256 与“精确合约 · 可运行”。
- `data/examples/*` 不进入 `dist/web`（单文件约 12 MB，超出 5 MiB 单文件预算），因此线上示例 JSON 为 404 属预期；示例通过仓库文件与 README 链接分发。
- 官网 `Keng0nion.github.io` 的项目条目已更新并推送（提交 `48df8dd`，部署 [45764719908](https://github.com/Keng0nion/Keng0nion.github.io/actions/runs/45764719908) 成功），中英文详情页均显示新的 6.1.0 方法说明。
- 以上只证明本地构建、推送与 Pages 部署成功，不构成独立科学验证或跨浏览器认证。

更新：2026-09-07；本地 macOS，Node `v26.4.0`。这是本轮记录，不沿用历史 5.0.0 的 238 项测试数。

## 发布标识与范围

- [x] 应用 `6.0.0`：根 `package.json` 与 `src/app/version.js` 一致。
- [x] 分析 `2.0.0` / `ecolab-research-analysis-v2`；稳定 ID `ecolab.stage4.analysis` 不改名。
- [x] 教学核心 `2.0.0` / 模型 `1.0.0` 不变；原始数据和 5.0.0 工件不重写。
- [x] 不增加第三方运行时依赖；本地升级阶段没有提交、创建分支、推送或部署。完成验证后，用户于 2026-09-07 另行授权提交并上传现有 GitHub 仓库，见下方发布决定。

## 实现与科学声明

- [x] 修复存储状态/降级/冲突，恢复核对 dataset id + revision + contentHash，运行时配额失败明确报错。
- [x] 修复 NM 预算耗尽最佳点、Morris 归一化和单轨迹 σ、Sobol 配对 bootstrap 与资源上限。
- [x] 目标切片与真正 profile likelihood 分开；秩亏 covariance 为 null，伪逆不冒充参数不确定性。
- [x] 直接 OD Logistic/Gompertz、整训练曲线 CV、冻结开发比较、联合整曲线 bootstrap 及失败诊断已集成。
- [x] 安全 JSON/inventory/输入关联检查、显式同版回放、独立易失预览及取消已集成。
- [x] 独立审查发现“仅重哈希 manifest 可伪造 matched”，已加先失败后通过回归测试；回放现比较科学投影与完整 manifest。
- [x] 独立数据 CSV 的已查看开发集披露已做中英文回归修复，generic 来源不继承 Figshare 默认值。
- [x] 小预算实例如实保留基线获选、参数模型未收敛、非识别、采样精度不足和无药 OD 数据边界。
- [x] 方法论文、方程、单位、主要参数、真实结果和本人负责内容草稿已写入文档；个人历史分工仍需作者确认。

## 已执行验证

按执行顺序记录，避免把修复前通过冒充最终通过：

- 最后两项审查修复前：`npm test` **490/490 通过**，约 112 秒；`npm run audit:data` 通过，1 model / 1 parameter set / 11 sources / 7 dataset records / 4 drugs。
- CSV 修复：`node --test src/app/tests/research-export.test.js`，Red 18 通过 / 3 失败，Green **21/21 通过**。
- manifest 修复：`node --test --test-name-pattern='rehashed manifest science' src/analysis/tests/research-replay.test.js` 首次 7 项按预期失败；修复后连同真实回放、容差和结构比较的定向命令 **10/10 通过**。
- `node --test --test-name-pattern='Stage 6 release audit verifies' scripts/tests/release.test.js` **21/21 通过**，包含真实复算及重哈希篡改拒绝。
- `git diff --check` 通过；历史 5.0.0 两文件 SHA-256 与升级前匹配。

### 最终产物检查

- [x] 最后修复后的 `npm run build` 通过：语法/版本检查、数据审计、全量测试、干净 core/web 构建。
- [x] `npm run build:public` 通过：公开材料检查、**59/59 发布测试**、正式产物与发布审计；未依赖公开仓库排除的原始 XLSX。
- [x] `npm run check:reproducible` 通过：两次临时干净构建的 **157 个文件逐字节一致**。
- [x] 最终再单独运行 `npm test`：**500/500 通过**，0 失败/跳过/取消，约 140.27 秒。
- [x] 最终新产物真实 Chromium 检查 **24/24 通过**，包含正常复算、篡改清单检测和独立 CSV 披露。
- [x] 独立审查原探针复核：正常包 `matched=true`；仅改并重哈希 convergence 与开发 metric 的包 `matched=false`、2 个精确差异路径，0 网络调用。

以上均为本地验证，不单独证明远端推送、部署或科学独立验证成功；GitHub 上传是随后获用户授权的发布步骤。

## GitHub 上传后的跨运行时复验

主升级提交 [`a9f34ef`](https://github.com/Keng0nion/ecolab-antibiotic-modeling/commit/a9f34ef9f51c0452bcad59f079dded5054d9226b) 已推送到现有 `main`。[首次 Actions 34132393765](https://github.com/Keng0nion/ecolab-antibiotic-modeling/actions/runs/34132393765) 的 Ubuntu / Node 20.19.0 发布测试为 58 通过 / 1 失败，deploy 跳过。仅四处相关性警告的 message 不同，结构化数值没有超出复算容差；本地 Node 20.19.0 可复现。

兼容补丁只识别与各自数值字段逐字一致的封闭警告模板，仍核对所有结构化字段和完整 manifest。未更改科学结果、版本、示例、哈希或默认容差；模板之外的警告继续严格比较。

- [x] 原例子 Node 20.19.0：修复前四处 message 差异，修复后 `matched=true` / 0 差异。相关系数 `-0.9936582411628538` 与 `-0.9936582411628594` 的尾差未通过改写工件掩盖。
- [x] 新回归先失败后通过；连同原回放/manifest/容差/结构定向检查 **32/32** 通过，包含 16 个新负向子项和零容差反证。
- [x] 最终 `npm test`：**522/522** 通过，0 失败 / 取消 / 跳过，约 280.84 秒。
- [x] `npm exec --yes --package=node@20.19.0 -- npm run build:public` 单独执行：**59/59** 发布测试、Core/Web 构建、发布审计通过，发布测试约 60.23 秒。
- [x] `npm run check:reproducible`：**159 个文件逐字节一致**；新增模板模块分别进入 Core / Web，使文件数从 157 增至 159。
- [x] 全部 `data/examples` 相对主更新提交无变化；历史两哈希不变，`git diff --check` 及编辑器 diagnostics 通过。
- [x] 独立只读补丁审查未发现阻断项，确认双侧模板校验不短路数值/结构/manifest 比较。

一度将 Node 20 公开构建与全量测试并行执行，发布测试内部 120 秒超时，57 通过 / 2 取消，不计通过。随后在无并行重负载时使用相同上限重跑通过；未增加时限或跳过测试。下方 24 项 Chromium 记录属于主升级修复前产物，不冒充该兼容补丁的线上浏览器验证。最新部署结果以 Actions 对应提交为准。

## 浏览器记录

2026-09-07 初轮隔离 Chromium 自动化 **16 项通过、0 项失败**：Learn/Sandbox 启动、bundled 528 点导入/QC、small 实际 Worker 分析、开发与状态标签、UI 研究包下载、导入不自动运行、显式 Worker 回放 `matched=true` / 0 mismatches、IndexedDB 刷新恢复、分析/回放取消及初始化内存降级。

初轮证据在本地 `tmp/research-smoke/q6b-20260907-130645-report.json`，命令与事件同前缀；harness 125 秒总上限，实际约 22.54 秒。下载包 12,280,545 字节，低于 32 MiB 导入限额。观察的应用 HTTP 请求均为 loopback，无 page/console error；独立 session/服务器在 finally 关闭并检查无残留。此轮发生在最后 manifest/CSV 修复前；下面最终一轮已覆盖新修复。

一次额外浏览器 CLI 选项导致 dataset Worker 阻塞；有界退出，移除该选项并用新隔离 session 后通过。未修改应用来规避该问题。另一只读审查组合测试曾因 60 秒限制超时，不计为通过，也未用其代替本页实际测试结果。

### 最终新产物复验

新独立 session `qa-stage6-final-20260907-134805`，另有 `-nostorage` session；harness 硬总超时 145 秒，实际 **38.217 秒**。命令：

```bash
node --check tmp/research-smoke/q6final-20260907-134805-harness.mjs
node tmp/research-smoke/q6final-20260907-134805-harness.mjs
```

最终 **24/24 项通过**，0 失败/阻塞：

- 包含初轮全部 16 项：启动、数据 QC、真实 Worker、状态标签、正常包导出/仅检查/显式匹配、刷新恢复、取消与内存降级。
- 尚未运行分析时独立下载 normalized CSV，528 行，明确说明已查看开发集、保留源 validation 角色、独立性未核实。
- 分别修改 manifest 的 convergence 或开发 macro RMSE，并仅重哈希 manifest；两包仍允许尝试复算、无自动执行，但显式浏览器 Worker 回放均 `matched=false`，各唯一差异为 `$.analysisManifest.convergence.converged` / `$.analysisManifest.diagnostics.metrics.development.macroRmse`。
- 10 个关键源码/产物文件逐字节相同，QA 前后哈希未变；正常未改包先验证 `matched=true`、0 mismatches。
- 无 console/page errors，观察到的应用 HTTP 请求全部 loopback；finally 关闭两 session 和服务器，端口 `43229` 与进程清理检查通过。

本地证据（不随发布分发）：`tmp/research-smoke/q6final-20260907-134805-report.json`、同前缀 `commands.txt`、`events.jsonl`、`dist-source-consistency.json`、`standalone-normalized.csv` 和 `cleanup-check.json`。Node 只负责 harness / 文件与负向包准备，分析、检查、回放发生在真实浏览器 Worker 内。

尚未完成：

- [ ] Chrome / Firefox / Safari 人工工作流、键盘、窄屏、读屏矩阵。
- [ ] Safari WebDriver 流程；仍需本机 Allow remote automation。
- [ ] 浏览器交互、启动和网络 P95 性能测量。

单次 smoke 耗时不是性能 P95；自动化契约和颜色对比度测试不是完整可访问性认证。

## 产物、预算与复现契约

- 默认产物 `dist/core/` / `dist/web/`；两脚本均支持临时 `--out-dir`。
- `scripts/audit-release.js` 约束每产物总大小 **10 MiB**、最大单文件 **5 MiB**；限额未因新版提高。最终实测 Core **7.14 MiB**、Web **7.55 MiB**；各最大文件为规范数据 JSON，**4.10 MiB**。
- 发布排除 `data/raw/`、`.xlsx`、tests；生成排序 `dist/release-manifest.sha256`。
- Web 复制 `_headers`，但 GitHub Pages 不应用该文件，不能声称线上 CSP 响应头已部署。
- 6.0.0 例子由实际计算生成，严格包校验后复算科学投影与完整 manifest；不规定模型赢家或差值方向。
- 示例科学结果 SHA-256：`6c4657779363edb4d9d3cbe33c15520378eb5a62469f9caff7b52da54cafb84e`。
- 历史 JSON SHA-256：`f3365e5c616597c042aa87eb76040b620955f4ea9e8865c77b83e5245acc41b8`。
- 历史 Markdown SHA-256：`05ca4c25a2327f81119ee7af609d2536c1ec7072f35a4532f32319406f416bbd`。

## 发布决定与边界

本轮本地 B 升级、文档及自动化验证已完成。用户随后于 2026-09-07 明确授权将此次更新提交并上传 `Keng0nion/ecolab-antibiotic-modeling` 的现有 `main`，不强制推送或重写历史。推送将触发已有 Pages workflow；具体提交与部署结果分别以 [GitHub 提交记录](https://github.com/Keng0nion/ecolab-antibiotic-modeling/commits/main/) 和 [Actions 记录](https://github.com/Keng0nion/ecolab-antibiotic-modeling/actions/workflows/deploy-pages.yml) 为准。详细改动见 [6.0.0 更新说明](./release-notes-6.0.0.md)。

手动跨浏览器 / 可访问性矩阵、P95 及独立实验验证仍未完成。更多方法不能补足不存在的三药实验数据，测试通过与同版复算不证明模型有效性或来源真实性。

Current checks concern local software and reproducibility, not publication or scientific validation. The admitted data are untreated OD600; previously viewed holdouts remain development comparisons. Completion is not convergence, identification or precision. Actual final build results are recorded above rather than inherited from historical release logs.
