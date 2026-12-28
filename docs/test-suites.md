# 测试入口：快速集与完整集 / Test suites: fast and full

日期：2026-12-27（JST）　·　Node 20.19.0 / Python 3.12.7（numpy 1.26.4 / scipy 1.13.1 / pytest 7.4.4）　·　应用版本 `6.2.4`（本文件不改版本常量）

本文件说明 Node 与 Python 全套件的「快速集」和「完整集」入口、包含/排除范围、预期耗时，以及 `scripts/tests/release.test.js` 的拆分与超时设置。快速集是完整集的子集，用于本地快速反馈；完整集是发布与 CI 的契约，包含全部测试文件。

## 入口一览

| 套件 | 快速集 | 完整集 | 运行器 |
| --- | --- | --- | --- |
| Node | `npm run test:fast`（`node scripts/run-node-tests.js --suite=fast`） | `npm run test:full` 或 `npm test`（`node scripts/run-node-tests.js --suite=full`） | `scripts/run-node-tests.js`；默认 `--suite=full` |
| Python | `npm run test:python:fast`（`python3 scripts/run-pytest-parallel.py --suite=fast`） | `npm run test:python:full` 或 `npm run test:python`（`python3 scripts/run-pytest-parallel.py --suite=full`） | `scripts/run-pytest-parallel.py`；标准串行 `pytest validation -q` 仍是完整集 |

`npm test` 与 `npm run test:full` 等价；`npm run test:python` 与 `npm run test:python:full` 等价。`npm run test:release` 仍是发布子集（`node --test` 直接运行 6 个发布相关测试文件），不属于快速集/完整集入口。

## 预期耗时（实测）

环境：macOS arm64（Apple M2，8 核，8 GiB），Node 20.19.0 便携版，Python 3.12.7（numpy 1.26.4 / scipy 1.13.1 / pytest 7.4.4）。下表为当前树（`main` 8c107b5 + C5）在外部 USB 卷共享设备上的实测；设备负载随时间波动（记录起止 load），内部 SSD 低负载窗口通常快 2–5 倍（Node 快速集约 15 s、Python 快速集约 6 s、Python 串行完整集约 80 s、Node 完整集约 12 分钟）。耗时仅作预期参考，**通过计数与断言是契约**。

| 套件 | 命令 | 计数 | 实测墙钟 | 负载（起 → 止） |
| --- | --- | --- | ---: | --- |
| Node 快速集 | `npm run test:fast` | 1301 tests / 1298 passed / 3 skipped / 0 failed | **22.78 s**（concurrency 4，165 文件） | 5.4 → 6.1 |
| Node 完整集 | `npm test`（`npm run test:full`） | 1548 tests / 1545 passed / 3 skipped / 0 failed | **743.90 s**（concurrency 4，181 文件，21 分片 job） | 5.1 → 5.4（运行后 1 分钟均值） |
| Python 快速集 | `npm run test:python:fast` | 525 passed | **8.29 s**（4 分片，suite fast） | 5.4 → 6.1 |
| Python 完整集（并行） | `npm run test:python:full` | 755 passed | **63.18 s**（4 分片，suite full） | 16.7 → 17.7 |
| Python 完整集（串行） | `pytest validation -q` | 755 passed | **85.31 s** | 5.8 → 5.3 |

说明：

- Node 完整集在外部 USB 卷低负载窗口实测 743.90 s；内部 SSD 高负载窗口（load 约 200）实测 714.81 s（1542 tests 基线）；R38 基线（外部 USB 卷、load 较低）为 630.80 s。低负载窗口通常约 6–15 分钟；`release.test.js` 的 4 个分片在本次低负载外部卷实测 111.2 / 83.8 / 131.9 / 129.5 s，均远低于 900 s 单测试超时；高负载外部卷窗口曾出现 360 s 超时（见下节），因此单测试预算设为 900 s。
- Python 完整集并行运行器在外部卷 load 16.7 → 17.7 实测 63.18 s；串行 `pytest validation -q` 在外部卷 load 5.8 → 5.3 实测 85.31 s（内部 SSD 低负载 78.12 s）；R38 基线（外部卷、串行）为 87.12 s。低负载窗口并行运行器通常约 30–60 秒（内部 SSD）或 60–90 秒（外部卷）。
- 单核环境：Node 运行器默认并发 `min(4, max(1, availableParallelism() - 1))`，单核时为 1；Python 运行器默认 `min(4, os.cpu_count() or 1)`，单核时为 1。单核下完整集按串行执行，耗时约为 4 并发墙钟的 2–4 倍；`release.test.js` 的每个顶层测试在单核下仍低于 900 s 超时（见下节）。

## 快速集排除范围

Node 快速集 = 运行器发现的全部测试文件减去 `scripts/run-node-tests.js` 中 `FAST_EXCLUDED_FILES` 列出的 16 个重型文件：

- `scripts/benchmarks/external-model-test.js`（基准脚本，非 `node:test` 用例；会写 `data/derived/external-model-test.json`）
- `scripts/benchmarks/tests/parameter-precision.test.js`
- `scripts/benchmarks/tests/prediction-band-coverage.test.js`
- `scripts/benchmarks/tests/prediction-coverage.test.js`
- `scripts/tests/generate-example-research.test.js`
- `scripts/tests/release.test.js`
- `src/analysis/tests/growth-comparison.test.js`
- `src/analysis/tests/kill-workflow.test.js`
- `src/analysis/tests/od-observation-model-workflow.test.js`
- `src/analysis/tests/research-replay.test.js`
- `src/analysis/tests/research-upgrade.test.js`
- `src/app/tests/research-api-integration.test.js`
- `src/cli/tests/cli.test.js`
- `src/cli/tests/qc-input-contract.test.js`
- `src/cli/tests/replay-inspect.test.js`
- `src/cli/tests/research-rejections.test.js`

Python 快速集 = `validation/` 下全部测试文件减去 `scripts/run-pytest-parallel.py` 中 `FAST_EXCLUDED_FILES` 列出的 14 个重型文件：

- `validation/tests/test_replicates.py`
- `validation/tests/test_r06_optimization.py`
- `validation/tests/test_batch_effect.py`
- `validation/tests/test_r07_optimization.py`
- `validation/tests/test_curve_meta.py`
- `validation/tests/test_external_validation.py`
- `validation/tests/test_r10_optimization.py`
- `validation/tests/test_r05_optimization.py`
- `validation/tests/test_r09_optimization.py`
- `validation/tests/test_r04_optimization.py`
- `validation/tests/test_r15_optimization.py`
- `validation/tests/test_r16_optimization.py`
- `validation/tests/test_r19_engine_fuzz.py`
- `validation/tests/test_recovery.py`

快速集不运行 `scripts/benchmarks/external-model-test.js`，因此不会改写 `data/derived/external-model-test.json`；完整集运行后该文件可能被改写，提交前用 `git checkout -- data/derived/external-model-test.json` 恢复（与 R38 基线记录一致）。

## `scripts/tests/release.test.js` 拆分与超时

原 `Stage 6 release audit verifies actual replay science and rejects rehashed claims without requiring a winner` 单测试串行执行 20 次 `audit-release.js` 科学重放（1 次接受 + 18 次篡改拒绝 + 1 次换种子接受），在内部 SSD 上实测约 325 s（外部 USB 卷约 505 s，R26 基线），高负载下会撞 600 s 单测试超时（R23/R26/R38 记录）。耗时来源：每次完整重放约 12–27 s（6 个重放型篡改测试，随负载波动），接受与换种子测试各约 24–34 s / 24–64 s，快速拒绝（schema/版本/哈希等）约 0.3–6 s。

现拆为 4 个顶层测试（同一进程内共享一次 fixture 创建；运行器按顶层测试名分 4 片并行）：

| 顶层测试 | 内容 | 内部 SSD 实测（单进程） | 超时 |
| --- | --- | ---: | ---: |
| `Stage 6 release audit accepts the actual new example and rejects non-replayable tampering` | 接受当前示例 + 12 个快速拒绝 | 56.4 s | 900 s |
| `Stage 6 release audit rejects rehashed cross-validation, selection and development claims` | 3 个完整重放拒绝 | 65.5 s | 900 s |
| `Stage 6 release audit rejects rehashed bootstrap, convergence and Sobol claims` | 3 个完整重放拒绝 | 40.0 s | 900 s |
| `Stage 6 release audit accepts another genuinely computed seed without a fixed winner or sign requirement` | 换种子重新生成 + 重放 | 23.5 s | 900 s |

- 每个顶层测试 `{ timeout: 900_000 }`；子进程 `run` 超时 240 s（原 120 s）；`release audit checks temporary products...` 保持 240 s 子进程预算。
- 运行器 `scripts/test-timings.json` 的 `shards["scripts/tests/release.test.js"] = 4`，4 个分片权重约 65.5 / 56.4 / 46.3 / 40.5 s；完整集实测 `release.test.js` 4 个分片并行：外部 USB 卷低负载 111.2 / 83.8 / 131.9 / 129.5 s；内部 SSD 高负载（load 约 200）200.4–255.6 s。
- 外部 USB 卷高负载窗口（load 约 28–72，4 个分片并发 + 其他重型测试）曾使 accept + non-replay 分片超过 360 s 超时；单进程在 load 约 87 时实测 fixture 创建约 176 s + 子测试约 48 s = 224.7 s。因此单测试预算从 360 s 提高到 900 s（fixture 创建计入首个顶层测试的超时预算；所有断言不变）。
- 单核环境：运行器默认并发 1，4 个分片串行；每个顶层测试约 23.5–65.5 s（内部 SSD，load 约 15–22），远低于 900 s。直接 `node --test scripts/tests/release.test.js`（单进程、顶层测试串行、共享 fixture）实测 **208.93 s，29 tests / 29 pass**（load 约 15–22）；原单测试基线为 325.5 s（load 约 15）。
- 所有断言、篡改用例与错误模式保持不变；仅拆分测试边界、共享 fixture 与调整超时预算。

## 调整与维护

- 新增重型测试时，把它加入对应运行器的 `FAST_EXCLUDED_FILES` 并更新本文件；新增快速测试无需改动，快速集会自动包含。
- 调整 `release.test.js` 的顶层测试名时，同步更新 `scripts/test-timings.json` 的 `tests["scripts/tests/release.test.js"]` 与 `shards`。
- 完整集与 CI 仍运行全部测试；快速集不替代完整集，也不改变任何测试断言或阈值。
