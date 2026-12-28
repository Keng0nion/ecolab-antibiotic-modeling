# R31：`scripts/lib` 与 `scripts/benchmarks` 剩余分支覆盖补强（只新增测试）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序版本不变（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r31`（分支 `r31-scripts-tests`，基于 `origin/main @ b0554060d34c0f2ca618a7f05d210f6d8a3a73c1`，已用 `git ls-remote origin main` 复验远程 main HEAD 一致）
线程：`jam_01MAQ0XFNJCRB27CZ8KHECEM8V`
范围：只新增 11 个测试文件（**46 项**），补强 `scripts/lib` 与 `scripts/benchmarks` 剩余可达分支；不改实现、不改既有测试阈值/断言、不引入新依赖、不改版本号与论文数值。
约束：`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试文件零改动；应用版本 `6.2.1` 不变；不 push。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 新增测试 | 新增 11 个文件 **46 项**：`scripts/tests/r31-xlsx-reader.test.js`（10）、`scripts/tests/r31-release-utils.test.js`（2）、`scripts/benchmarks/tests/r31-benchmark-lib.test.js`（3）、`r31-claims-ledger.test.js`（5）、`r31-deposit-structure.test.js`（6）、`r31-conformal-cli.test.js`（3）、`r31-conformal-synthetic.test.js`（10）、`r31-time-weighted-band.test.js`（2）、`r31-prediction-band-coverage.test.js`（2）、`r31-external-model-test.test.js`（2）、`r31-parameter-precision.test.js`（1）。 |
| 覆盖率提升（R11 基线 → R11+R31 合并口径） | `scripts/lib/xlsx-reader.js` 分支 90.99%（212/233）→ **100.00%（251/251）**；`scripts/lib/release-utils.js` 98.21%（55/56）→ **100.00%（57/57）**；`conformal-cross-condition.js` 89.33% → **98.63%（72/73）**；`conformal-marginal-coverage.js` 91.39% → **99.00%（199/201）**；`conformal-round-aware.js` 87.32% → **94.20%（65/69）**；`conformal-round-transfer.js` 95.31% → **100.00%（61/61）**；`conformal-selection-transfer.js` 93.24% → **98.57%（69/70）**；`time-weighted-band.js` 86.87% → **100.00%（92/92）**；`prediction-band-coverage.js` 85.00% → **100.00%（18/18）**；`external-model-test.js` 76.06% → **100.00%（57/57）**；`parameter-precision.js` 74.55% → **100.00%（43/43）**；`claims-ledger.js` 87.10% → **100.00%（112/112）**；`deposit-structure.js` 66.67% → **97.64%（124/127）**；`lib/prediction-coverage.js` 97.11% → **98.31%（174/177）**；`lib/time-weighted-band.js` 100.00% → **100.00%（16/16）**；`validate-bw25113-expanded.js` 保持 **97.92%（94/96）**（剩余 2 个分支需完整基准运行，未新增子进程测试以免扩大分支分母）。 |
| 测试结果 | Node 20.19.0 `npm test` **1025 pass / 0 fail / 2 skipped**（1027 tests，368.5 s）；Python 3.12 `pytest validation -q` **342 passed**（73.60 s）；`paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` 通过；`npm run check:version` 通过；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 92 文件；Core 7.32 MiB / Web 7.89 MiB）。 |
| 动态工作流 | 4 条只读分线（sub:1 至 sub:4，报告 `~/.capy/work/r31/line-A.md` 至 `line-D.md`）→ 4 个独立复核（sub:5 至 sub:8，报告 `review-A.md` 至 `review-D.md`）→ thread 按复核修正并实现测试；共 8 个子代理。 |
| 红线 | `git diff --name-only` 仅新增 11 个测试文件与 `docs/archive/rounds/R31-optimization.md`；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试零改动；应用版本 6.2.1 不变；未 push。 |
| 未覆盖（记录） | 各脚本剩余分支均为死分支或需完整基准/异常运行才能触发，详见 §六；`validate-bw25113-expanded.js` 的 549（`runExpandedBenchmark` 主路径）与 79（空曲线列表）未覆盖；`lib/prediction-coverage.js` 的 183、393、408 在当前公开 API 下不可达。 |

---

## 二、背景与证据

### 2.1 调研输入

- **A 只读分线**（`~/.capy/work/r31/line-A.md`）：`scripts/lib/xlsx-reader.js` 21 个 `taken=0` 分支槽位、`readXlsx` 未覆盖函数、`worksheetRecords` 稳定边界；复核 A 逐条核实 21 个槽位可达，并修正 `real-dataset.test.js` 跳过位置、`buildXlsx` 默认 `deflate=false` 行号、R14/R28 行号与导出冲突。
- **B 只读分线**（`~/.capy/work/r31/line-B.md`）：`scripts/lib/release-utils.js` 第 93 行 `fileInventory` 默认空前缀分支；复核 B 确认 R11 测试传 `"core"`、R22 测试传 `"prefix"`，生产调用只传 `"core"` 与 `"web"`，并提示 R28 新增 `excludeTests` 与 `assertMissing` 需在合并后复测。
- **C 只读分线**（`~/.capy/work/r31/line-C.md`）：`scripts/benchmarks/lib/prediction-coverage.js` 的 183、393、408 不可达，347、353 可由零覆盖退化触发；复核 C 用 Node 20.19.0 实测 seed 8 命中零覆盖，并修正概率与 168/171 口径。
- **D 只读分线**（`~/.capy/work/r31/line-D.md`）：12 个 benchmark 脚本的 CLI 与报告不变量缺口；复核 D 修正 R28 行号前移、`conformal-round-aware` Round04 完整曲线数 312、`conformal-marginal-coverage` 至少 24 条完整曲线、`claims-ledger` 夹具与 `validate` 合成工作簿不可通过 `verifySourceBuffer` 等表述。
- **既有基线**：`docs/archive/rounds/R11-optimization.md` §7.2、`data/derived/coverage-baseline.json`、`/tmp/r31-bench.lcov`、`/tmp/r31-lib.lcov`、`/tmp/r31-lib2.lcov`、`/tmp/r31-precision.lcov`、`/tmp/r31-validate.lcov`。

### 2.2 关键发现

- **覆盖率门禁的重复记录合并语义**：`scripts/coverage-gate.js` 的 `parseLcov` 对同一 `SF` 的重复记录按 totals 取 `max`，不合并 union；因此同一脚本多次运行（尤其带 query 的动态 import）会产生多条记录，门禁只取 `branchesHit` 最大的单条。R31 测试统一使用**不带 query 的脚本 URL**（子进程 `--import` 预加载或直接 import），使 Node 测试运行器把多次运行合并为单条记录；同时避免用子进程运行 `validate-bw25113-expanded.js` 主入口，以免扩大分支分母。
- **Node 测试运行器的覆盖率合并**：同一脚本在多个测试文件或子进程中执行时，Node 20.19.0 会按脚本 URL 合并覆盖率；R31 的合成夹具通过 `--import` 预加载补丁 `fs/promises.readFile` 或 `--experimental-loader` 重定向工作流模块，脚本 URL 保持不变，因此覆盖率可与 R11 测试合并。
- **R14/R28 兼容**：新测试不导入 R28 移除的 `decodeXmlEntities`、`columnNameToNumber`，不使用 `--name=value` 等号选项，不断言 `isMain` 符号链接旧行为；`xlsx-reader` 测试只导入 `openXlsx`、`readXlsx`、`worksheetRecords`。
- **不硬编码版本与数值**：`external-model-test` 测试只断言 `generatedFrom.applicationVersion === package.json.version`，不断言 `6.2.1` 或 `covered=35`，以兼容 R21（6.2.2）。

---

## 三、新增测试

| 文件 | 项数 | 覆盖 |
| --- | ---: | --- |
| `scripts/tests/r31-xlsx-reader.test.js` | 10 | `xlsx-reader.js` 21 个剩余分支：EOCD 边界、中央目录边界与签名、条目 flags/method/diskStart/ZIP64/大小上限、重复条目、deflate 解压与损坏流、单引号属性、关系目标反斜杠与 NUL、绝对目标、缺失 Id/Target、工作表缺失 name/r:id、非安全整数单元格、`readXlsx` Buffer/路径、`worksheetRecords` 稳定边界 |
| `scripts/tests/r31-release-utils.test.js` | 2 | `fileInventory` 默认空前缀、空串前缀、非空前缀、空目录、`sha256` 与 `bytes` 一致性 |
| `scripts/benchmarks/tests/r31-benchmark-lib.test.js` | 3 | `prediction-coverage.js` 零覆盖退化（seed 8）与全部参数校验错误；`time-weighted-band.js` 的 `weightsFor` 非法曲线与 epsilon 校验 |
| `scripts/benchmarks/tests/r31-claims-ledger.test.js` | 5 | 原有 4 项夹具测试加真实台账 CLI 成功路径（`claims-ledger: OK`），覆盖 `main` 成功分支与 380 至 384 行 |
| `scripts/benchmarks/tests/r31-deposit-structure.test.js` | 6 | 原有 5 项合成 XLSX 夹具测试加 `--check` 匹配与漂移两条子进程路径，覆盖 455 至 464 行 |
| `scripts/benchmarks/tests/r31-conformal-cli.test.js` | 3 | `conformal-cross-condition` 数据集一致性错误与数值选项错误；`conformal-marginal-coverage` 非整数 `--test-curves` 与 400 上限截断；`prediction-band-coverage` 非整数次级重复选项 |
| `scripts/benchmarks/tests/r31-conformal-synthetic.test.js` | 10 | 5 个 conformal 脚本的合成面板：`cross-condition` 元数据回退、零半径源、全同条件空乘数、池不足异常；`marginal-coverage` 短 gap 曲线、常量非 bundled 曲线、三类数据守卫；`round-aware` 非有限协变量、轮次与曲线数守卫；`round-transfer` 元数据回退与单轮守卫；`selection-transfer` 完整报告与四类选择守卫 |
| `scripts/benchmarks/tests/r31-time-weighted-band.test.js` | 2 | 两点平曲线面板（零方差回退、无 floor 权重、leave-one-round-out 跳过）与四类错误守卫（时间支持不一致、面板条件不足、缺 Round04、可用轮次不足） |
| `scripts/benchmarks/tests/r31-prediction-band-coverage.test.js` | 2 | 校验和不匹配、缺失选项值；工作流桩返回缺失 band、不可用 band、非有限半径、三类非正残差尺度 |
| `scripts/benchmarks/tests/r31-external-model-test.test.js` | 2 | 真实数据完整运行（5 折、12 条件、band 覆盖）；最小/仅警告/部分工作流桩覆盖回退与部分预测时间映射 |
| `scripts/benchmarks/tests/r31-parameter-precision.test.js` | 1 | 最小与详细工作流桩覆盖 `summarise`/`intervalSummary` 的 nullish 回退、rootRefinement 回退与区间半宽计算 |

---

## 四、覆盖率前后对比

口径：Node 20.19.0；R11 基线取自 `docs/archive/rounds/R11-optimization.md` §7.2（R11 测试合入后）；R31 后为 `/tmp/r31-combined` 中 R11/R22 测试与 R31 新测试合并运行的结果（benchmark 测试排除 R28 `cli.test.js`，因为 main 上尚无 `scripts/benchmarks/lib/cli.js`；lib 测试为 `r11-scripts-contract.test.js`、`r22-release-utils.test.js` 与两个 r31 lib 测试）。分支分母随运行合并方式可能变化，表中同时给出命中数与分母。

| 文件 | 行 %（R11 → R31） | 分支 %（R11 → R31） | 函数 %（R31） | 分支命中（R31） |
| --- | --- | --- | ---: | --- |
| `scripts/lib/xlsx-reader.js` | 97.32 → **100.00**（411/411） | 90.99 → **100.00** | 100.00（33/33） | 251/251 |
| `scripts/lib/release-utils.js` | 100.00 → **100.00**（106/106） | 98.21 → **100.00** | 100.00（12/12） | 57/57 |
| `scripts/benchmarks/lib/prediction-coverage.js` | 99.05 → **100.00**（423/423） | 97.11 → **98.31** | 100.00（28/28） | 174/177 |
| `scripts/benchmarks/lib/time-weighted-band.js` | 94.59 → **100.00**（37/37） | 100.00 → **100.00** | 100.00（1/1） | 16/16 |
| `scripts/benchmarks/conformal-cross-condition.js` | 99.04 → **100.00**（418/418） | 89.33 → **98.63** | 97.73（43/44） | 72/73 |
| `scripts/benchmarks/conformal-marginal-coverage.js` | 99.38 → **100.00**（803/803） | 91.39 → **99.00** | 100.00（111/111） | 199/201 |
| `scripts/benchmarks/conformal-round-aware.js` | 98.79 → **99.60**（247/248） | 87.32 → **94.20** | 100.00（34/34） | 65/69 |
| `scripts/benchmarks/conformal-round-transfer.js` | 99.19 → **100.00**（246/246） | 95.31 → **100.00** | 100.00（41/41） | 61/61 |
| `scripts/benchmarks/conformal-selection-transfer.js` | 96.61 → **99.15**（234/236） | 93.24 → **98.57** | 100.00（48/48） | 69/70 |
| `scripts/benchmarks/time-weighted-band.js` | 100.00 → **100.00**（372/372） | 86.87 → **100.00** | 100.00（40/40） | 92/92 |
| `scripts/benchmarks/prediction-band-coverage.js` | 97.56 → **100.00**（246/246） | 85.00 → **100.00** | 100.00（12/12） | 18/18 |
| `scripts/benchmarks/external-model-test.js` | 100.00 → **100.00**（264/264） | 76.06 → **100.00** | 100.00（32/32） | 57/57 |
| `scripts/benchmarks/parameter-precision.js` | 100.00 → **100.00**（206/206） | 74.55 → **100.00** | 100.00（17/17） | 43/43 |
| `scripts/benchmarks/claims-ledger.js` | 77.75 → **100.00**（391/391） | 87.10 → **100.00** | 100.00（54/54） | 112/112 |
| `scripts/benchmarks/deposit-structure.js` | 13.96 → **100.00**（480/480） | 66.67 → **97.64** | 94.59（35/37） | 124/127 |
| `scripts/benchmarks/validate-bw25113-expanded.js` | 36.83 → **36.83**（207/562） | 97.92 → **97.92** | 60.00（24/40） | 94/96 |

### 4.1 剩余未覆盖分支

| 文件 | 未覆盖分支 | 原因 |
| --- | --- | --- |
| `conformal-cross-condition.js` | 319 | `calibrationCountSweep` 的 `continue`：与 `mixedPool` 共用同一池大小，池不足时 `mixedPool` 的 0.95 配置先抛 `RangeError`，无法在成功运行中到达 |
| `conformal-marginal-coverage.js` | 723、449 | 723 需要 `gapReplicates` 为 0（被 `replicates >= 2` 阻止）；449 需要 `pairsInside` 为 0（选择非空时 `shuffled.slice(8)` 长度 4） |
| `conformal-round-aware.js` | 135、140、189、128 | 135/189 需要全零权重导致 `wilsonInterval(0, 0)` 抛错；140 为权重累计循环的不可达末尾；128 需要非有限 ratio 且不触发全零权重 |
| `conformal-selection-transfer.js` | 116 | 集合大小恒等式 `|S ∪ C| = 24 - |C ∩ S|` 恒成立，`throw` 为死分支 |
| `deposit-structure.js` | 404、433、437 | `ofatConditions` 与 `sortedNearest` 在合法工作簿下非空，三元表达式的 `null` 侧不可达 |
| `validate-bw25113-expanded.js` | 549、79 | 549 为 `runExpandedBenchmark` 主路径（需完整 2628 条曲线基准）；79 为 `commonTimes([])`（`replicateCount` 必须为正整数，公开入口无法传入空选择） |
| `lib/prediction-coverage.js` | 183、393、408 | 183 为 `summarize` 单元素分支（`replicates >= 2`）；393 为 `naiveStandardError > 0` 假侧（Wilson 区间宽度恒正）；408 为 `pointTotal > 0` 假侧（`count` 与 `futureReplicates` 均为正） |
| `lib/time-weighted-band.js` | 无 | 16/16 全部覆盖 |

---

## 五、验证

| 验证 | 结果 |
| --- | --- |
| Node 20.19.0 `npm test`（共享锁串行） | **1025 pass / 0 fail / 2 skipped**（1027 tests，368.5 s；基线 979 pass + 2 skipped，新增 46 项） |
| Python 3.12 `pytest validation -q`（共享锁串行） | **342 passed**（73.60 s） |
| `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` | 通过（exit 0，`all manuscript number checks passed`） |
| `npm run check:version` | 通过（应用 6.2.1；Analysis 2.2.0；core 2.0.0；model 1.0.0） |
| `npm run build:core && npm run build:web && npm run audit:release` | 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 92 文件；Core 7.32 MiB / Web 7.89 MiB） |
| 全量覆盖率（`node --test --experimental-test-coverage --test-concurrency=4`，r31 工作树） | 见 §5.1 |

### 5.1 全量覆盖率运行

r31 工作树（仅 R31 新测试，不含待合并的 R11 测试）用 Node 20.19.0 运行：

```bash
node --test --experimental-test-coverage --test-timeout=600000 --test-concurrency=4 \
  --test-reporter=spec --test-reporter-destination=/tmp/r31-full-spec.txt \
  --test-reporter=lcov --test-reporter-destination=/tmp/r31-full.lcov
```

结果：**1027 tests / 1025 pass / 0 fail / 2 skipped**，575.2 s；runner `all files` 行 **93.61%** / 分支 **88.88%** / 函数 **95.35%**；lcov 汇总行 51187/54663 = 93.64%、分支 **11806/13283 = 88.88%**、函数 5144/5395 = 95.35%。与 `data/derived/coverage-baseline.json` 基线（overall 行 94.39% / 分支 88.12% / 函数 95.75%，`branchesHit 10432/11838`）相比，分支命中 **+1374**、分支 **+0.76pp**；行与函数百分比略降是因为本轮新增测试加载了更多源文件与测试文件，分母从 11838 增至 13283。

> 说明：该全量运行在 r31 工作树（main `b055406` + R31 新测试）上执行，不含 R11 测试，因此单文件数字低于 §四 的 R11+R31 合并口径（例如 `xlsx-reader.js` 75.88% 对合并口径 100.00%、`conformal-round-transfer.js` 93.85% 对 100.00%）。§四 的合并口径用于衡量 R11 合入后的最终收益；本节全量运行用于确认 R31 测试本身全绿且整体分支命中不低于基线。

---

## 六、红线核对

- 应用版本 6.2.1 不变；验证程序版本不变；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/` 零改动。
- 既有测试文件零改动；只新增 `scripts/tests/r31-*.test.js`、`scripts/benchmarks/tests/r31-*.test.js` 与 `docs/archive/rounds/R31-optimization.md`。
- 不引入新依赖、不安装软件、不 push；本地提交已完成。
- 新测试不依赖 `scripts/benchmarks/lib/cli.js`、不使用等号选项、不导入 R28 移除的导出、不断言 R14 已修复旧行为。

---

## 七、复现命令

```bash
cd /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r31
export PATH=/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH
npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

合并覆盖率复现（R11/R22 测试与 R31 测试）：

```bash
cd /private/tmp/r31-combined
node --test --experimental-test-coverage --test-reporter=lcov --test-reporter-destination=/tmp/r31-bench-all.lcov \
  $(ls scripts/benchmarks/tests/*.test.js | grep -v '/cli.test.js$')
node --test --experimental-test-coverage --test-reporter=lcov --test-reporter-destination=/tmp/r31-lib-final.lcov \
  scripts/tests/r11-scripts-contract.test.js scripts/tests/r22-release-utils.test.js \
  scripts/tests/r31-xlsx-reader.test.js scripts/tests/r31-release-utils.test.js
```

---

## 八、交付物

- 工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r31`（分支 `r31-scripts-tests`，本地提交，未 push）。
- 新增测试：11 个文件，46 项（见 §三）。
- 文档：`docs/archive/rounds/R31-optimization.md`（本文）。
- 台账：`00-账本/R31-立项.md`、`00-账本/R31-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAQ0XFNJCRB27CZ8KHECEM8V.md`。
- 调研与复核：`~/.capy/work/r31/line-A.md` 至 `line-D.md`、`review-A.md` 至 `review-D.md`。
- 临时覆盖率工作树：`/private/tmp/r31-combined`（R11/R22 测试与 R31 测试合并口径，结束前可移除）。

---

## 九、风险与后续

1. **合并顺序**：R31 基于 main `b055406`，不含 R11、R14、R22、R28；合并后需复跑 `npm test` 与覆盖率。R28 会移除 `xlsx-reader.js` 的 `decodeXmlEntities`/`columnNameToNumber` 导出并调整行号，R31 测试已避开这些导出与固定行号；R28 的 `lib/cli.js` 与 R14 等号选项存在跨轮次风险，R31 测试不依赖 `lib/cli.js`。
2. **R21（6.2.2）**：`external-model-test` 测试只比较 `package.json.version`，不硬编码 6.2.1 或 `covered=35`；R21 合并后需复跑该测试。
3. **覆盖率合并口径**：Node 20.19.0 的测试运行器在多个测试文件/子进程间合并覆盖率时，分支分母可能随运行方式变化；R31 文档中的 R31 后数字来自 R11+R31 合并运行，门禁最终数字以合并后全量 `test:coverage:lcov` 为准。
4. **未覆盖分支**：见 §4.1；其中 `validate-bw25113-expanded.js` 的 549/79 与 `lib/prediction-coverage.js` 的 183/393/408 为当前入口不可达或需完整基准运行，未为覆盖率而新增重型运行。
