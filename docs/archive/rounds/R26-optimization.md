# R26：测试运行速度优化（npm test 与 pytest validation）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.7.0`（本轮不改版本号）
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`；基线日志 `~/.capy/work/r26/baseline-npm-test.log`、`baseline-pytest.log`、`baseline-node.json`。
范围：只改测试运行方式（运行器、排序、分片、并发与 pytest 参数）；不改任何测试文件内容、断言、阈值与测试集合；不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、`.github/workflows/`；不加依赖；不 push。
约束：应用版本保持 `6.2.1`；发布哈希不变；测试计数契约 `npm test` **979 passed + 2 skipped**（981 tests，106 个文件）、`pytest validation` **261 passed**；不修改既有测试阈值/断言；不引入新功能。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| Node 运行器 | 新增 `scripts/run-node-tests.js`、`scripts/node-test-reporter.js`、`scripts/test-timings.json`；`package.json` 的 `test` 改为 `node scripts/run-node-tests.js`。发现规则与 Node 20.19.0 默认测试发现一致（106 个文件，含 `scripts/benchmarks/external-model-test.js`），按基线顶层耗时做 LPT 排序，对 6 个重型文件按顶层 test 名称用 `--test-name-pattern` 分片（共 119 个 job），默认并发 `min(4, max(1, availableParallelism() - 1))`（本机 4；实测 7 并发在共享设备高负载下会让 `release.test.js` 的 600 秒单测试超时，4 并发在 load 204 下通过），可用 `--concurrency`、`--shards`、`--no-shard`、`--dry-run`、`--verbose` 调整。 |
| Node 计数契约 | 改动后全量 `npm test`（默认并发 4）：**979 pass / 0 fail / 2 skipped**（981 tests，106 个文件，19 个分片 job）；低负载窗口 **509.61 s**（real 513.29 s、user 1657.08 s、sys 40.44 s；起始 load 16.25，结束 34.04）；高负载窗口 **617.42 s**（起始 load 203.75，结束 160.93）。reporter 剔除 `--test-name-pattern` 产生的 `test name does not match pattern` 伪 skip，保留真实 skip；`scripts/benchmarks/external-model-test.js` 权重设为 `1e12` 并先于 `scripts/tests/claims-ledger.test.js` 完成，避免两者读写 `data/derived/external-model-test.json` 的竞争。 |
| Python 运行器 | 新增 `scripts/run-pytest-parallel.py`；`package.json` 增加 `test:python`。按文件 LPT 分 4 片：`test_replicates.py` 单独一片，其余三片各约 165 s 权重；每片独立 pytest 进程，使用 `-q -p no:cacheprovider --color=no --tb=short --basetemp=<独立目录>` 与 `PYTHONDONTWRITEBYTECODE=1`；汇总 pytest 摘要行计数与退出码。标准 `pytest validation -q` 命令保持不变。 |
| Python 计数契约 | 改动后全量 `python3 scripts/run-pytest-parallel.py`：**261 passed**；低负载窗口墙钟 **75.80 s**（real 76.42 s、user 235.99 s、sys 11.46 s；起始 load 17.40，结束 31.93）；高负载窗口 **264.48 s**（real 266.31 s、user 245.68 s、sys 7.78 s；起始 load 63.27，结束 164.27）；4 片分别 9 / 64 / 52 / 136 passed。低负载下标准串行 `pytest validation -q` 为 141.83 s（real 142.76 s、user 191.28 s、sys 7.60 s；起始 load 12.83，结束 11.30），并行 runner 约为其 1.87 倍速度（见 §六）。 |
| 墙钟对比 | 基线 `npm test` **729.99 s**（user 1663.08 s、sys 58.71 s；起始 load 13.53，结束 load 17.79）；改动后低负载窗口 **509.61 s**（real 513.29 s、user 1657.08 s、sys 40.44 s；起始 load 16.25，结束 34.04），墙钟下降约 **30.2%**，user CPU 基本持平（1663.08 → 1657.08 s）。基线 `pytest validation` **718.13 s**（real 718.87 s、user 238.70 s、sys 7.15 s；起始 load 35.27，结束 load 197.41，高负载）；改动后并行 runner 低负载 **75.80 s**（起始 load 17.40，结束 31.93）、高负载 **264.48 s**（起始 load 63.27，结束 164.27）；同低负载下标准串行 141.83 s，并行 runner 约为其 1.87 倍速度；相对基线高负载墙钟下降约 89.4%，但负载差异大，不能全部归因于并行。 |
| 契约与红线 | `npm run check:version` 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）；`npm run check:syntax` 通过（227 个 JS 文件）；`npm run build:core && npm run build:web && npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 个文件；Core 7.32 MiB、Web 7.89 MiB）；`git diff --name-only` 只有 `package.json`，无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试文件与 `.github/workflows/` 改动。 |
| 动态工作流 | 13 个子代理：A 至 H 八条只读分线（Node、Python、并行安全、红线契约、Node 重型静态成本、Python 重型静态、运行器设计、文档格式）→ A、B、C、D 四条独立复核 → thread 审阅（未发现需驳回项）→ 汇总子代理合并去重：663 条原始 finding 归并为 238 条（159 verified、79 unconfirmed，未静默删除）；A、B、C、D 初稿获复核证实并修正行号与表述，E、F、G、H 无独立复核，其独有发现保留 unconfirmed。结论与未覆盖见 §九与报告。 |
| 未落地 | 不改测试文件（因此 `test_convert_timekill.py` 的仓库内固定临时文件、`release.test.js` 对正式 `dist` 的断言、`persistence.test.js` 的 500 ms 与 `research-rejections.test.js` 的 1000 ms 墙钟断言、`serve-static.test.js` 的端口探测竞态等只能作为后续轮次建议）；不更新 `data/derived/coverage-baseline.json`；不同步 `docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`；不改 `.github/workflows/`。 |

---

## 二、基线测量与热点

### 2.1 Node 基线（Node 20.19.0，`node --test`）

运行：`npm test`（通过 `NODE_OPTIONS` 挂只读观测 reporter 采集每文件耗时，不改变测试执行）；**979 pass / 0 fail / 2 skipped**（981 tests，106 个文件）；real **729.99 s**、user **1663.08 s**、sys **58.71 s**；起始 load 13.53，运行中峰值约 155，结束 load 17.79。

顶层 test 耗时之和为 2976.9 s，墙钟 730 s，说明重文件串行段是主要瓶颈。主要热点（秒）：

| 文件 | 顶层耗时 | 说明 |
| --- | ---: | --- |
| `scripts/tests/release.test.js` | 574.0 | 单个 `Stage 6 release audit…` 测试 505.8，`release audit checks temporary products…` 65.9 |
| `src/analysis/tests/research-replay.test.js` | 699.1 | 25 个顶层测试，最高 151.4 与 150.9，其余 61.5、58.7、45.9、43.1、38.5、37.2 等 |
| `src/analysis/tests/kill-workflow.test.js` | 601.5 | 9 个重型测试，最高 159.7，其余 85.6、70.8、53.8、50.6、48.4、47.1、46.1、39.3 |
| `scripts/tests/generate-example-research.test.js` | 240.9 | 生成器与示例测试 |
| `src/analysis/tests/research-upgrade.test.js` | 218.4 | 升级与重放测试 |
| `scripts/benchmarks/tests/parameter-precision.test.js` | 144.6 | 参数精度基准 |
| `src/cli/tests/cli.test.js` | 127.9 | CLI 工作流与 replay |
| `src/analysis/tests/od-observation-model-workflow.test.js` | 102.3 | 观测模型工作流 |
| `src/app/tests/research-api-integration.test.js` | 82.5 | 研究 API 集成 |
| `src/cli/tests/qc-input-contract.test.js` | 47.9 | QC 输入契约 |

关键发现：Node 20.19.0 默认发现规则 `((^test(-.+)?)|(.+[.\-_]test))\.[cm]?js$` 会命中 `scripts/benchmarks/external-model-test.js`（因此是 106 个文件而非 105；该脚本没有 `node:test` 用例，Node 记为 1 个通过项，耗时约 7.4 s，并写出 `data/derived/external-model-test.json`）。基线 981 tests 包含这一项；运行器必须保留该发现，否则计数会变成 978 pass + 2 skipped。Node 默认并发为 7（8 核）。

### 2.2 Python 基线（Python 3.12.7，pytest 7.4.4，无 xdist）

运行：`/opt/anaconda3/bin/python3.12 -m pytest validation -q --durations=0`（仅报告器；因 r13 的 `run_locked.py` 持锁等待 load<30，基线在无锁状态运行并记录负载）；**261 passed**；墙钟 **718.13 s**（real 718.87 s、user 238.70 s、sys 7.15 s；起始 load 35.27，结束 load 197.41）。

按文件汇总耗时（秒）：

| 文件 | 耗时 | 说明 |
| --- | ---: | --- |
| `validation/tests/test_replicates.py` | 220.0 | module 级 fixture `run_replicates()` 218.9 |
| `validation/tests/test_r09_optimization.py` | 85.0 | R09 覆盖率与 HC3 |
| `validation/tests/test_r07_optimization.py` | 81.3 | Tobit LOD 与 R07 |
| `validation/tests/test_r06_optimization.py` | 77.5 | 覆盖率与 familywise |
| `validation/tests/test_r05_optimization.py` | 49.4 | 两阶段与 profile |
| `validation/tests/test_batch_effect.py` | 35.5 | 批次效应 |
| `validation/tests/test_recovery.py` | 30.4 | 恢复与重算 |
| `validation/tests/test_curve_meta.py` | 29.9 | 自带 4 个 `ProcessPoolExecutor` worker |
| `validation/tests/test_external_validation.py` | 28.2 | 外部验证 |
| `validation/tests/test_r04_optimization.py` | 28.1 | R04 优化 |
| `validation/tests/test_reference_agreement.py` | 17.3 | 参考一致性 |
| 其余 15 个文件 | 约 40 | 合计约 40 s |

user CPU 仅 238.70 s，说明墙钟主要受单进程串行与外部负载影响。

---

## 三、Node 运行器设计

### 3.1 发现与排序

`scripts/run-node-tests.js` 递归扫描仓库（跳过 `node_modules` 与 `.git`），匹配 Node 20.19.0 默认测试发现规则：`*.test.js`、`*-test.js`、`*_test.js`、`test-*.js`、`test.js`，以及 `test/` 目录下的 `.js` 文件（含 `.cjs`、`.mjs`）。共发现 **106 个文件**，与基线一致，保留 `scripts/benchmarks/external-model-test.js`。

权重来自 `scripts/test-timings.json`（`generatedAt` 为 2026-12-25T10:26:46.813562Z，Node v20.19.0）：`files[file].weight_ms` 为基线顶层 test 耗时之和；`tests[file][name]` 为分片文件各顶层 test 的耗时。运行器按权重降序做 LPT 排序，重型 job 先启动，减少尾部等待。

### 3.2 分片

对 6 个重型文件按顶层 `test("…")` 名称用 `--test-name-pattern` 分片，每个顶层 test 只进入一个分片；同一文件的不同分片是独立 `node --test` 进程，分片内顶层 test 仍串行：

| 文件 | 分片数 | 说明 |
| --- | ---: | --- |
| `src/analysis/tests/research-replay.test.js` | 5 | 25 个顶层测试按耗时 LPT 分 5 组 |
| `src/analysis/tests/kill-workflow.test.js` | 4 | 9 个重型测试分 4 组 |
| `scripts/tests/generate-example-research.test.js` | 3 | 生成器与示例测试分 3 组 |
| `src/analysis/tests/research-upgrade.test.js` | 3 | 升级与重放测试分 3 组 |
| `src/analysis/tests/od-observation-model-workflow.test.js` | 2 | 观测模型工作流分 2 组 |
| `scripts/tests/release.test.js` | 2 | 505.8 s 单测试单独一组，其余测试另一组 |

其余 100 个文件整文件运行；`--dry-run` 显示 `files=106 jobs=119 concurrency=4`。

### 3.3 reporter 与计数

`scripts/node-test-reporter.js` 是自定义 Node test reporter：监听 `test:pass` 与 `test:fail` 事件，按 `skip`、`todo`、`failureType === "cancelledByParent"` 分类计数；`skip === "test name does not match pattern"` 是 `--test-name-pattern` 对未选中测试产生的框架伪 skip，reporter 将其标记为 `artificial` 并从计数中剔除，同时保留真实 skip（例如 `real-dataset.test.js` 的 2 项）。每个 job 把计数与失败详情写入临时 JSON（`ECOLAB_TEST_REPORT`），运行器汇总后输出 `# tests`、`# pass`、`# fail`、`# cancelled`、`# skipped`、`# todo` 与一行 `Node tests: …` 摘要；任一 job 非零退出、有失败或 cancelled 时整体退出码为 1。

### 3.4 依赖调度与并发

`scripts/benchmarks/external-model-test.js` 会写 `data/derived/external-model-test.json`，而 `scripts/tests/claims-ledger.test.js` 通过 `scripts/benchmarks/claims-ledger.js` 读取同一文件。运行器把该脚本权重设为 `1e12`（最先启动），并让 `claims-ledger.test.js` 等待该文件所有 job 完成后再运行，避免共享写读竞争；不修改脚本本身，也不把该文件从发现集合中移除。

默认并发为 `min(4, max(1, os.availableParallelism() - 1))`（本机 4）。实测默认 7 在共享设备 load 231 至 247 下两次让 `release.test.js` 的 `Stage 6 release audit…` 单测试触发 600 秒超时；4 并发在 load 204 下该测试 446.3 s 通过，全量 979 pass。可用 `--concurrency=N` 或 `ECOLAB_TEST_CONCURRENCY=N` 覆盖；`--shards=N` 覆盖所有分片数（`0` 等价于 `--no-shard`）；`--dry-run` 打印 job 与权重；`--verbose` 打印每个 job 的输出。非法参数返回退出码 2。

---

## 四、Python 运行器设计

`scripts/run-pytest-parallel.py` 只使用 Python 标准库：

- 发现 `validation/` 下 `test_*.py` 与 `*_test.py`（跳过 `__pycache__`），共 26 个文件。
- 权重来自基线每文件耗时（见 §2.2）；按 LPT 分 4 片：`test_replicates.py` 单独一片，其余三片各约 165 s 权重；`--workers=N` 可调，`--dry-run` 打印分片与权重。
- 每片独立 `pytest` 进程，命令为 `python -m pytest -q -p no:cacheprovider --color=no --tb=short --basetemp=<独立目录> <分片文件…>`，环境设置 `PYTHONDONTWRITEBYTECODE=1`；`--durations=N` 可透传。
- 解析每个分片的 pytest 摘要行（`N passed`、`N failed`、`N skipped`、`N error(s)` 等）并求和；任一分片非零退出则整体退出码为 1；最后输出 `=== N passed in X.XXs (wall, 4 shards) ===`。
- 标准 `pytest validation -q` 命令保持不变；`npm run test:python` 是并行入口。

---

## 五、并行安全与红线核对

子代理 C 线静态审查与独立复核确认的并行风险与本轮处理：

| 风险 | 证据 | 本轮处理 |
| --- | --- | --- |
| `external-model-test.js` 写受版本控制的 `data/derived/external-model-test.json`，`claims-ledger.test.js` 读取同一文件 | `scripts/benchmarks/external-model-test.js:13,258-259`；`scripts/benchmarks/claims-ledger.js:142` | 运行器权重 `1e12` 先跑，并让 `claims-ledger.test.js` 等待其完成；不改脚本、不移除发现 |
| `release.test.js` 读取正式 `dist/web/src/app/version.js` 并断言字节不变 | `scripts/tests/release.test.js:212` | 测试运行期间不并行运行 `npm run build`、`clean-dist` 或 `audit:release`；构建与审计在测试完成后串行执行 |
| `test_convert_timekill.py` 写仓库内固定临时文件 `validation/tests/_tmp_convert_test.csv` | `validation/tests/test_convert_timekill.py:59` | 按文件分片，该文件只出现在一个 pytest 分片；不并行运行两个 pytest runner |
| `persistence.test.js` 500 ms 与 `research-rejections.test.js` 1000 ms 墙钟断言 | `src/app/tests/persistence.test.js:345-357`；`src/cli/tests/research-rejections.test.js:45-54` | 不改断言；LPT 排序使小文件在尾部运行，降低并发争用；若高负载下抖动，降低并发重跑并记录 |
| `serve-static.test.js` 端口探测与启动竞态 | `scripts/tests/serve-static.test.js:60-76` | 不改测试；运行期间不并行启动其他本地服务 |
| `test_curve_meta.py` 自带 4 个 `ProcessPoolExecutor` worker | `validation/tests/test_curve_meta.py` | 4 分片下总进程数可能超过 4；记录负载与耗时，必要时用 `--workers=3` 或串行标准命令复核 |
| `test_javascript_crosscheck.py` 依赖 PATH 中的 `node` | `validation/tests/test_javascript_crosscheck.py:17`；`validation/numerical_benchmark/run.py:345-389` | 运行 pytest runner 时把 Node 20.19.0 便携版放在 PATH 前部，与 Node 测试基准一致 |
| 进程级全局状态（`process.chdir`、`globalThis.fetch`、`DecompressionStream`） | `src/cli/tests/io-contract.test.js:113`；`src/analysis/tests/research-replay.test.js:263`；`src/app/tests/xlsx-import.test.js:231` | 分片是独立进程，分片内顶层 test 串行；不把同一文件的不同顶层 test 放进同一进程并发执行 |
| 固定端口 4173、4174、4175、9224 与 `outputs/http` | `package.json:33,34,36`；`scripts/smoke-safari.js:4-5`；`scripts/smoke-startup-chrome.js:5-8`；`validation/research_replication/http_check.py:6-8` | 这些脚本不在 `npm test` 与 `pytest validation` 内；运行测试期间不并行启动本地服务或 smoke |
| 新增 `scripts/` 根 JS 进入 `check:syntax` 与 coverage-gate 生产文件集合 | `scripts/check-syntax.js`；`scripts/coverage-gate.js` | 新脚本通过 `node --check`；coverage-gate 为 report-only；不更新 `data/derived/coverage-baseline.json`（红线） |

红线核对：

| 红线 | 核对方式 | 结果 |
| --- | --- | --- |
| 不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/` | `git diff --name-only` | 通过：`git diff --name-only` 只有 `package.json`；`git status --short` 只有 `package.json` 与 5 个新增文件（`docs/archive/rounds/R26-optimization.md`、`scripts/node-test-reporter.js`、`scripts/run-node-tests.js`、`scripts/run-pytest-parallel.py`、`scripts/test-timings.json`）；`data/derived/external-model-test.json` 无改动 |
| 不改既有测试文件与断言/阈值 | `git diff --name-only` | 通过：无既有测试文件改动；`validation/tests/_tmp_convert_test.csv` 运行后不存在 |
| 不加依赖 | `package.json` diff | 通过：只改 `test` 与新增 `test:python`，无依赖变化 |
| 应用版本 6.2.1 | `npm run check:version` | 通过：应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0 |
| 发布哈希不变 | `npm run build:core && npm run build:web && npm run audit:release` | 通过：scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 个文件；Core 7.32 MiB、Web 7.89 MiB；real 33.82 s |
| 语法检查 | `npm run check:syntax` | 通过：227 个 JavaScript 文件 |

---

## 六、验证与前后对比

### 6.1 Node 改动后全量运行

| 运行 | 并发 | 计数 | 墙钟 | real / user / sys | 起始 load → 结束 load | 日志 |
| --- | ---: | --- | ---: | --- | --- | --- |
| 低负载窗口（默认） | 4 | **979 pass / 0 fail / 2 skipped**（981 tests，106 文件，19 分片 job） | **509.61 s** | 513.29 / 1657.08 / 40.44 s | 16.25 → 34.04 | `~/.capy/work/r26/after-npm-test-lowload.log` |
| 高负载窗口（默认） | 4 | **979 pass / 0 fail / 2 skipped**（981 tests，106 文件，19 分片 job） | **617.42 s** | 619.18 / 1705.20 / 46.08 s | 203.75 → 160.93 | `~/.capy/work/r26/after-npm-test-c4.log` |
| 负载上升窗口（默认） | 4 | **979 pass / 0 fail / 2 skipped**（981 tests，106 文件，19 分片 job） | 763.33 s | 765.85 / 1696.04 / 51.15 s | 20.59 → 105.13（运行中峰值约 159，r13 同时跑 verify_r10） | `~/.capy/work/r26/after-npm-test-final.log` |
| 默认 7 尝试 1 | 7 | 973 pass / 1 fail / 1 cancelled / 2 skipped（977 tests） | 738.12 s | 740.36 / 1633.71 / 72.76 s | 73.43 → 186.59（峰值约 247） | `~/.capy/work/r26/after-npm-test.log` |
| 默认 7 尝试 2 | 7 | 977 pass / 1 fail / 1 cancelled / 2 skipped（979 tests） | 605.54 s | 611.32 / 1715.35 / 65.84 s | 139.03 → 139.61（峰值约 231） | `~/.capy/work/r26/after-npm-test-default.log` |

默认 7 的两次失败均为 `scripts/tests/release.test.js` 的 `Stage 6 release audit verifies actual replay science and rejects rehashed claims without requiring a winner` 单测试触发 600 秒超时（`test timed out after 600000ms`），其余 job 全部通过；这是共享设备高负载下的超时，不是计数或分片错误。随后把默认并发改为 `min(4, max(1, availableParallelism() - 1))`（本机 4），三次默认 4 全量运行均为 **979 pass / 0 fail / 2 skipped**，其中低负载窗口 509.61 s、高负载窗口 617.42 s。默认 7 的失败运行不计入验收，保留日志作为选择默认 4 的依据。

低负载窗口的主要 job 耗时（秒）：`release.test.js (1/2)` **383.0**（基线单测试 505.8）、`research-replay.test.js (1/5)` **188.5**（基线整文件 699.1）、`kill-workflow.test.js (4/4)` **135.0**（基线整文件 601.5）、`research-replay.test.js (5/5)` 136.8、`research-replay.test.js (3/5)` 129.7、`kill-workflow.test.js (2/4)` 98.4、`parameter-precision.test.js` 77.2、`research-replay.test.js (2/5)` 73.0、`research-replay.test.js (4/5)` 113.7、`kill-workflow.test.js (3/4)` 113.7、`cli.test.js` 47.4、`generate-example-research.test.js (3/3)` 51.7。`release.test.js (1/2)` 仍是墙钟下界；分片把 research-replay 与 kill-workflow 的串行段分别从 699.1 s、601.5 s 降到 188.5 s、135.0 s。

### 6.2 Python 改动后全量运行

运行：`/opt/anaconda3/bin/python3.12 scripts/run-pytest-parallel.py`（PATH 前置 Node 20.19.0）；**261 passed**。

| 运行 | 结果 | 墙钟 | real / user / sys | 起始 load → 结束 load | 日志 |
| --- | --- | ---: | --- | --- | --- |
| 低负载窗口（并行 runner） | **261 passed** | **75.80 s** | 76.42 / 235.99 / 11.46 s | 17.40 → 31.93 | `~/.capy/work/r26/after-pytest-lowload.log` |
| 高负载窗口（并行 runner） | **261 passed** | **264.48 s** | 266.31 / 245.68 / 7.78 s | 63.27 → 164.27 | `~/.capy/work/r26/after-pytest.log` |
| 低负载窗口（标准串行 `pytest validation -q`） | **261 passed** | 141.83 s | 142.76 / 191.28 / 7.60 s | 12.83 → 11.30 | `~/.capy/work/r26/after-pytest-standard.log` |

低负载并行 runner 分片明细：分片 1（`test_replicates.py`，1 文件）9 passed 56.34 s；分片 2（9 文件）64 passed 40.31 s；分片 3（7 文件）52 passed 75.18 s；分片 4（9 文件）136 passed 54.18 s；墙钟 75.80 s。高负载并行 runner 分片明细：分片 1 9 passed 148.04 s；分片 2 64 passed 130.85 s；分片 3 52 passed 262.38 s；分片 4 136 passed 172.21 s；墙钟 264.48 s。

低负载下并行 runner 75.80 s 对标准串行 141.83 s，约 1.87 倍速度；高负载下并行 runner 264.48 s 仍比基线 718.13 s 快，但基线本身在高负载窗口，不能把全部差异归因于并行。分片 3 在高负载下是瓶颈（262.38 s），权重估算为 165.2 s；后续可按实测把 `test_batch_effect.py` 或 `test_external_validation.py` 移到分片 2 或 4 进一步平衡，但本轮不再改动已验证的权重。

### 6.3 构建、发布审计与契约检查

| 检查 | 结果 |
| --- | --- |
| `npm run check:version` | 通过：应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0 |
| `npm run check:syntax` | 通过：227 个 JavaScript 文件 |
| `npm run build:core && npm run build:web && npm run audit:release` | 通过：real 33.82 s、user 28.24 s、sys 0.99 s；起始 load 25.03，结束 18.76；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 个文件；Core 7.32 MiB、Web 7.89 MiB；日志 `~/.capy/work/r26/after-build-audit.log` |
| `git diff --name-only` | 只有 `package.json`；无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试文件、`.github/workflows/` 改动 |
| `git status --short` | `M package.json`；`?? docs/archive/rounds/R26-optimization.md`、`scripts/node-test-reporter.js`、`scripts/run-node-tests.js`、`scripts/run-pytest-parallel.py`、`scripts/test-timings.json`；`data/derived/external-model-test.json` 无改动 |
| 临时文件 | `validation/tests/_tmp_convert_test.csv` 运行后不存在 |

### 6.4 前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ cbd94d2） | 改动后（r26-test-speed） | 说明 |
| --- | --- | --- | --- |
| `npm test`（Node 20.19.0） | **979 pass / 0 fail / 2 skipped**（981 tests，106 文件；729.99 s；user 1663.08 s、sys 58.71 s；起始 load 13.53，结束 17.79） | **979 pass / 0 fail / 2 skipped**（981 tests，106 文件，19 分片 job；低负载窗口 **509.61 s**；user 1657.08 s、sys 40.44 s；起始 load 16.25，结束 34.04） | 墙钟下降约 30.2%；user CPU 基本持平；高负载窗口 617.42 s 也通过；默认 7 在高负载下 release 单测试超时，故默认 4 |
| `pytest validation` | **261 passed**（718.13 s；real 718.87 s、user 238.70 s、sys 7.15 s；起始 load 35.27，结束 197.41，高负载） | **261 passed**（并行 runner 低负载 **75.80 s**、高负载 264.48 s；标准串行低负载 141.83 s） | 同低负载下并行 runner 约为标准串行 1.87 倍速度；4 分片，`test_replicates.py` 单独一片 |
| Node job 数 | 106 个文件（默认并发 7） | **119 个 job（6 个文件分片，默认并发 4）** | `--dry-run` 核对 |
| Python 分片 | 单进程串行 | **4 片（`test_replicates.py` 单独一片）** | `--dry-run` 核对 |
| 应用版本 | 6.2.1 | **6.2.1** | `check:version` 通过 |
| scientific SHA-256 | `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` | `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` | `audit:release` 不变 |
| Markdown 文件数 | 90 | **91**（新增 `docs/archive/rounds/R26-optimization.md`） | `audit:release` |

### 6.5 负载与锁说明

- 基线 pytest 因 r13 的 `run_locked.py` 持锁等待 load<30，在无锁状态运行并记录负载（起始 35.27，结束 197.41）。
- 改动后 npm test 与 pytest runner 运行期间，`/tmp/ecolab-heavy.lock` 被 r13 的 `run_locked.py` 持有并等待 load<30；为避免在锁内等待造成排队，本轮在无锁状态运行并记录每次前后 load 与 user/sys（与基线 pytest 同一处理方式）。运行期间其他线程的 r13、r18、r17 等重测试同时存在，导致 load 波动 16 至 247；默认 7 的两次 release 超时即发生在 load 231 至 247 的窗口。
- 低负载窗口（起始 load 16.25）的 509.61 s 与高负载窗口（起始 load 203.75）的 617.42 s 都通过 979 pass；默认 4 在两种负载下均未出现 release 超时。后续若设备空闲且需要更快，可用 `--concurrency=7` 实测；本轮默认保持 4 以优先保证计数契约。
- `scripts/benchmarks/external-model-test.js` 运行后 `git status` 无 `data/` 改动，`claims-ledger.test.js` 通过；未发现共享写读竞争导致的失败。

---

## 七、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# Node 全量测试（默认并发 min(4, availableParallelism() - 1)，本机 4）
export PATH="/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH"
npm test

# 查看 job 与权重，或调整并发与分片
node scripts/run-node-tests.js --dry-run
node scripts/run-node-tests.js --concurrency=7
node scripts/run-node-tests.js --no-shard

# Python 并行测试（4 分片）与标准串行命令
/opt/anaconda3/bin/python3.12 scripts/run-pytest-parallel.py
/opt/anaconda3/bin/python3.12 scripts/run-pytest-parallel.py --dry-run
/opt/anaconda3/bin/python3.12 -m pytest validation -q

# 契约检查
npm run check:version
npm run check:syntax
npm run build:core && npm run build:web && npm run audit:release
```

---

## 八、交付物

- 源码树（分支 `r26-test-speed`，基于 main @ `cbd94d2`）：`package.json`、`scripts/run-node-tests.js`、`scripts/node-test-reporter.js`、`scripts/test-timings.json`、`scripts/run-pytest-parallel.py`、`docs/archive/rounds/R26-optimization.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R26-立项.md`、`R26-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAP44FQTY0NRRTHVK5AAJWZJ.md`。
- 基准与验证日志：`~/.capy/work/r26/`（`baseline-npm-test.log`、`baseline-pytest.log`、`baseline-node.json`、`after-npm-test.log`、`after-pytest.log`、`after-build-audit.log`、`subagent-1.json` 至 `subagent-13.json`）。

---

## 九、未覆盖与后续建议

### 9.1 本轮未覆盖

- 子代理未运行任何重测试、构建、覆盖率或 smoke；979 pass / 2 skipped 与 261 passed 由 thread 实测（见 §六）。
- 未验证 `scripts/benchmarks/external-model-test.js` 输出与已提交 `data/derived/external-model-test.json` 是否逐字节一致，以及 `docs/external-model-test.md` 记录的 SHA-256 `63bb513a…` 与当前文件 `2391d2f9…` 不一致的原因；本轮不改 `data/`，运行后以 `git status` 核对无 `data/` 改动。
- 未验证 `test_curve_meta.py` 的 4 个 `ProcessPoolExecutor` worker 在 4 分片叠加下的实际资源竞争与耗时；未验证 `test_javascript_crosscheck.py` 在 PATH 中 Node 20.19.0 下的实际输出；未验证 `test_convert_timekill.py` 固定临时文件在并发运行时的实际冲突概率（按文件分片只出现在一个分片）。
- 未运行覆盖率模拟、`scripts/smoke-safari.js`、`scripts/smoke-startup-chrome.js`、CI 工作流；未修改 CI 直接调用的 `node --test` 与 `pytest validation/tests -q`；未验证 GitHub 分支保护与远程状态。
- 未逐行打开全部 106 个 Node 测试文件与 26 个 Python 测试文件；未对 E、F、G、H 四条初稿线做独立复核，其独有发现保留 unconfirmed。
- 未同步 `docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`；未更新 `data/derived/coverage-baseline.json`（红线；且 `unloaded-files.test.js` 硬编码 8 项清单，改 baseline 会破坏既有测试断言）。

### 9.2 后续轮次建议（本轮不实施，因触碰既有测试或 `data/`）

1. `validation/tests/test_convert_timekill.py` 的固定临时文件改为 pytest `tmp_path`，避免仓库内残留与并发冲突。
2. `scripts/tests/release.test.js` 对正式 `dist/web/src/app/version.js` 的断言改为只检查临时构建产物，或在测试前隔离 `dist` 路径。
3. `src/app/tests/persistence.test.js` 的 500 ms 与 `src/cli/tests/research-rejections.test.js` 的 1000 ms 墙钟断言改为可注入时钟或更宽松预算，避免高负载假失败。
4. `scripts/tests/serve-static.test.js` 改为由子进程绑定端口 0 并回报实际端口，或使用锁串行化端口探测与启动。
5. `scripts/smoke-safari.js`、`scripts/smoke-startup-chrome.js` 与 4173 本地服务增加端口参数或启动前占用检查。
6. `scripts/benchmarks/external-model-test.js` 改名或从测试发现中排除，或改为只写临时目录；需同步 `coverage-baseline.json`、`docs/external-model-test.md` 与相关脚本引用，并接受计数变化。
7. `parseTopLevelTestNames` 增加对 `test.skip`、模板字符串与缩进写法的处理或校验；当前 6 个分片文件全部匹配、无重名。
8. `scripts/coverage-gate.js` 的 `parseLcov` 求和与 `expectedTests` 977 与 981 对齐；`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md` 同步。
9. 评估把 `test:coverage` 与 `test:coverage:lcov` 的 `--test-concurrency=8` 降到 4 至 6（CI 注释记录 8 并发下 14 次有 5 次因 600 秒预算丢失文件）。
