# Changelog

## 6.2.4 — 2026-12-28

Application `6.2.4`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`; Python validation program `1.9.0`. Release notes: [6.2.4](./release-notes-6.2.4.md).

### 应用层版本升级 + 6.2.3 审阅整改（无模型/参数/数据变化）

- **版本契约**：应用 `6.2.3 → 6.2.4`；回放契约要求 6.2.4 + 分析 2.2.0；6.2.3 包变为 inspect-only；6.2.3 示例字节冻结并加入历史列表（`historicalArtifacts` 12 → 14）；新增 `data/examples/ecolab-stage6-research-6.2.4.{json,md}`（`precision` 预设、分析 `2.2.0`）。
- **科学结果不变**：6.2.4 示例与 6.2.3 示例仅 runId/版本字段变化；归一化 runId 后 canonical JSON 相同（SHA-256 `a9ce96f4…`），30,860 个数值叶 0 差异；`normalized-observation-dataset`、`dataset-split`、`locked-analysis-plan`、`resolved-model-snapshot` 0 差异。
- **派生数据**：`data/derived/parameter-precision.json` 仅 `generatedFrom.applicationVersion` 一行变化（6.2.3 → 6.2.4）；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留历史基准。
- **审阅整改（P0/P1/P2）**：`paper_number_check` 扩展至 1,212 项（覆盖 M1/M2/M4/M3/测试计数/种子/M5）；M5 新块 700–719 区间宽度预指定实验（`drop_high_cens_0.75` 边缘 0.8416→0.9653、联合 0.5787→0.9038、中位宽度比 1.1365、贴边率 0.3694→0.5372、非贴边覆盖 0.9568、`psiMin` 96.6% 贴边/77.6% 全盒宽/非贴边 0.5926、数据集级非贴边 0.7143、m=40 宽度比 1.5330、多丢 3.15 组）；`pre-specified` 措辞、摘要 250 词、`external implementations`、表号 12–18、Table 12 16 个起点、Five limits；`_tol.py` 12 命名容差 + 33 测试文件 778 处替换 + 3 个脆弱测试修复；CI macOS arm64 作业；`audit:data` 显式 BLOCKED（`--require-source` 严格）；ruff 门禁 413；docs 归档 7 份。
- **论文**：`paper/` 版本表述 6.2.3 → 6.2.4（验证程序仍 1.9.0）；Typst 0.15.1 重编 `main.pdf`（28 页，SHA-256 `81e90fc0…`）；无 6.2.1/6.2.2/1.5.0/Figure 8；`[待作者提供]` 3 处。
- **测试**：版本常量/路径/runId 同步到 6.2.4；6.2.3 冻结示例（JSON/MD 字节、scientific SHA-256、historicalArtifacts）与 6.2.3 inspect-only 回放测试覆盖；R27 发布契约期望映射新增 6.2.4；未削弱任何断言；测试计数不变（Node 1548/1545/3；Python 799 passed）。
- **文档**：三份 README、`SOURCE-README.md`、`docs/INDEX.md`（77 份顶层文档含索引，编号 1–76）、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.4.md` 与现行说明文档同步。
- **验证**：`npm run check:version`（6.2.4 / 2.2.0 / 2.0.0 / 1.0.0）、`npm run check:syntax`（303 文件）、`build:clean` + `build:core` + `build:web` + `audit:release`（application 6.2.4；scientific SHA-256 `a9ce96f4…`；180 文件 manifest `6a3a2222…`；126 个 Markdown 文件）通过；Node 20.19.0 `npm test` **1548 项：1545 通过 / 0 失败 / 0 取消 / 3 跳过**（685.48 秒）；`pytest validation -q` **799 passed**（179.09 秒，5 warnings）；`paper_number_check.py` 自检与完整核对 **1,212 OK / 0 FAIL**。

## 6.2.3 — 2026-12-27

Application `6.2.3`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`. Release notes: [6.2.3](./release-notes-6.2.3.md).

### 应用层版本升级：版本契约同步（无模型/参数/数据变化）

- **版本契约**：应用 `6.2.2 → 6.2.3`；回放契约要求 6.2.3 + 分析 2.2.0；6.2.2 包变为 inspect-only；6.2.2 示例字节冻结并加入历史列表（`historicalArtifacts` 10 → 12）；新增 `data/examples/ecolab-stage6-research-6.2.3.{json,md}`（`precision` 预设、分析 `2.2.0`）。
- **科学结果不变**：6.2.3 示例与 6.2.2 示例仅 runId/版本字段变化；归一化 runId 后 canonical JSON 相同（SHA-256 `cb5bb9a7…`），30,860 个数值叶 0 差异；`normalized-observation-dataset`、`dataset-split`、`locked-analysis-plan`、`resolved-model-snapshot` 0 差异。
- **派生数据**：`data/derived/parameter-precision.json` 仅 `generatedFrom.applicationVersion` 一行变化（6.2.2 → 6.2.3）；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留历史基准。
- **测试**：版本常量/路径/runId 同步到 6.2.3；新增 6.2.2 冻结示例（JSON/MD 字节、scientific SHA-256、historicalArtifacts）与 6.2.2 inspect-only 回放测试；R27 发布契约期望映射新增 6.2.3；未削弱任何断言。
- **文档**：三份 README、`SOURCE-README.md`、`docs/INDEX.md`（103 份顶层文档含索引，编号 1–102）、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.3.md` 与现行说明文档同步；`paper/` 未改。
- **验证**：`npm run check:version`、`npm run check:syntax`（303 文件）、`build-core` + `build-web` + `audit:release`（application 6.2.3；scientific SHA-256 `d4432abc…`；180 文件 manifest `9936d800…`；118 个 Markdown 文件）通过；Node 20.19.0 `npm test` **1546 项：1543 通过 / 0 失败 / 0 取消 / 3 跳过**（505.82 秒）；`pytest validation -q` **754 passed / 1 skipped**（240.72 秒，rebase 到 `main @ 11888d8` 后；含 C1/C2/C3 新增测试）。

## R58（工程卫生整改，2026-12-28）

### P1-3 CI 平台矩阵 + P1-5 audit:data + P2 ruff 门禁与文档归档（应用 6.2.3 / 分析 2.2.0 / 核心 2.0.0 / 验证程序 1.9.0 不变）

- **P1-3 macOS 固定基线 CI（尝试后移除）**：R58 新增 `.github/workflows/validate-python-macos.yml`（`pinned-baselines` 作业，先断言 `PINNED_ENV` 平台与依赖栈，再运行 `pytest validation/tests/test_r17_optimization.py -q -k pinned -rs` 并断言 `2 passed` 且无 skipped，随后运行完整 `pytest validation/tests -q`）。R61 实测该作业无法在 GitHub 托管 runner 上通过：`macos-14` 标签已于 2026-11-02 退役；改用 `macos-26`（arm64）后首次排队 15 分钟被取消（`The job was not acquired by Runner of type hosted even after multiple attempts`），重跑获得 runner 后逐字节 pin 失败（`OLS` `40f3d520…` vs 基线 `7eb0a039…`；`fit` `37c6d6f9…` vs 基线 `99169e39…`）——`requirements-lock.txt` 的 PyPI wheel（OpenBLAS `0.3.23.dev`）与记录平台的 anaconda 构建（OpenBLAS `0.3.29`）浮点末位不同，同一台 macOS arm64 机器上用 PyPI wheel venv 复现出与 runner 相同的 SHA。因此移除该工作流，逐字节 pin 仍由 `PINNED_ENV` 门控、只在记录平台运行；`validate-python.yml` 的 Ubuntu 作业保持 `requirements.txt` 数值容差版本（既有测试 `test_r13_repro_infra.py` 断言该工作流不引用 `requirements-lock.txt`，本轮不改测试）。新增 `docs/validation-baselines.md`（基线文件、SHA 值、CI 矩阵、更新方法）；`docs/reproducibility-design.md` §5 同步。
- **P1-5 audit:data 公开克隆行为**：`scripts/audit-data.js` 在缺原始 XLSX 时不再抛 `ENOENT`，而是完成注册表、派生产物、校验和、清单、许可与计数校验后输出 `Data audit BLOCKED (not applicable in this public checkout)`、缺失路径、原因、已验证摘要、未验证项与获取命令并退出 0；`--require-source` 使缺载荷退出 1；损坏的原始文件仍按大小/哈希失败。`.github/workflows/real-dataset.yml` 改为 `npm run audit:data -- --require-source`。文档同步：`docs/maintenance.md`、`docs/release-checklist.md`、`docs/research-workspace.md`、`docs/data-intake-checklist.md`、`docs/data-candidate-review.md`、`docs/coverage-report.md`、`SOURCE-README.md`。
- **P2 ruff 门禁**：新增 `ruff.toml`（`target-version = "py312"`、`line-length = 120`、`select = ["B", "C90", "F", "PLW"]`）、`validation/tools/ruff_gate.py`（按文件/规则的无新增门禁，`--update` 更新基线，校验配置 select 与 ruff 版本）与 `validation/ruff-baseline.json`（R58 记录 388 项；R55/R57/R59 合并后按集成树更新为 413 项，ruff `0.17.8`）；新增 `.github/workflows/lint-python.yml`（`ubuntu-24.04`，Python `3.12.7`，`ruff==0.17.8`）。修复 `validation/research_replication/r16_boundary_simulation.py` 的 2 处 `PLW1510`（`subprocess.run(..., check=True)`）；R58 时 ruff 计数 390 → 388（`PLW1510` 9 → 7），集成树 413 项（新增 `research-audit/m5_analyze.py`、`m5_merge.py`、`validation/tests/test_r624_m5_intervals.py` 与扩展后的 `paper_number_check.py` 等）。`F401` 26 处全部位于本轮禁止修改的 `validation/tests/*`（23）与 `research-audit/*`（3），剩余 `PLW1510` 7 处全部位于 `validation/tests/*`，只报告不修。
- **P2 文档归档与索引**：`docs/R11-optimization.md`、`R12-optimization.md`、`R14-optimization.md`、`R15-optimization.md`、`R16-optimization.md`、`R17-optimization.md`、`R21-6.2.2-proposal.md` 移入 `docs/archive/rounds/`（26 → 33 份）；重写 `docs/INDEX.md`（75 份顶层含索引 + 33 份归档，编号 1–74 + 索引 + A1–A33）；更新全仓路径引用与归档文档相对链接；`research-audit/README.md` 新增脚本版本与论文表格对应关系（含 `expanded_coverage` v1–v5、m1/m2/m4、validation 脚本与 Table 10 起点数注记）。
- **验证**：`npm run check:syntax`（303 文件）、`npm run check:version`（6.2.3 / 2.2.0 / 2.0.0 / 1.0.0）、`npm run audit:data`（退出 0，BLOCKED 报告）、`npm run audit:data -- --require-source`（退出 1）、`ruff_gate.py`（413/413 通过）、`pytest validation/tests/test_r13_repro_infra.py validation/tests/test_r17_optimization.py -q`（29 passed）、`pytest validation/tests/test_r17_optimization.py -q -k pinned -rs`（2 passed, 20 deselected）、`node --test scripts/tests/r29-doc-commands.test.js scripts/tests/unloaded-files.test.js`（16 passed）、`node --test scripts/tests/r13-gate-hardening.test.js`（11 passed）、全量 `pytest validation -q`（755 passed，548.96 秒，5 warnings）；`npm run build`（`ECOLAB_TEST_CONCURRENCY=2`，高负载下串行）退出 0：Node 20.19.0 `npm test` **1548 项：1545 通过 / 0 失败 / 0 取消 / 3 跳过**（724.89 秒，181 文件，21 分片），`build:clean`/`build:core`/`build:web` 通过；`npm run audit:release` 通过（application 6.2.3；scientific SHA-256 `d4432abc…`；180 文件 manifest `9936d800…`；123 个 Markdown 文件）。

## 6.2.2 — 2026-12-25

Application `6.2.2`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`. Release notes: [6.2.2](./release-notes-6.2.2.md).

### 应用层发布：首屏 JS 优化与版本契约同步（无模型/参数/数据变化）

- **B4 直接导入**：`src/app/research/controller.js` 与 `dataset-loader.js` 不再静态导入 `analysis/index.js` barrel，改为直接从 `analysis/dataset-import.js` 与 `analysis/fingerprint.js` 导入 `DATASET_IMPORT_LIMITS`、`sha256Hex`；首屏闭包 66 → 33 模块，raw -55.4% / gzip -55.5% / brotli -56.1%。
- **可选懒加载 controller**：`src/app/main.js` 首次进入 `#/research` 时动态 `import("./research/controller.js")`；占位加载态、独立错误文案、焦点恢复、失败路由竞态守卫、enter token 去重、加载中禁用保存/恢复；首屏闭包 23 模块，raw -76.0% / gzip -75.0% / brotli -75.8%；进入 `#/research` 额外 10 个 JS 请求。
- **版本契约**：应用 `6.2.1 → 6.2.2`；回放契约要求 6.2.2 + 分析 2.2.0；6.2.1 包变为 inspect-only；6.2.1 示例字节冻结并加入历史列表（`historicalArtifacts` 8 → 10）；新增 `data/examples/ecolab-stage6-research-6.2.2.{json,md}`。
- **科学结果不变**：6.2.2 示例与 6.2.1 示例仅 runId/版本字段变化；归一化 runId 后 canonical JSON 相同（SHA-256 `b0f3fbda…`），30,860 个数值叶 0 差异；`normalized-observation-dataset`、`dataset-split`、`locked-analysis-plan`、`resolved-model-snapshot` 0 差异。
- **派生数据**：`data/derived/parameter-precision.json` 仅 `generatedFrom.applicationVersion` 一行变化；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留 6.2.1 历史基准。
- **测试**：版本常量/路径/runId 同步；新增 6.2.1 inspect-only 测试与 1 项懒加载源码断言测试；未削弱任何断言。Node 20.19.0 `npm test` 987 tests / 980 pass / 3 fail / 2 cancelled / 2 skipped（3 fail 与 2 cancelled 均为 `scripts/tests/release.test.js` 在 load 270 下 600 秒超时；同一文件在 `build:public` 的 `test:release` 中 92/92 通过）；`build:public`、`audit:release`、`check:reproducible`、`pytest validation/tests -q`（numpy 2.5.5 venv / scipy 1.18.1：706 passed / 1 failed / 4 skipped，唯一失败为 R15 `test_tobit_slope_sandwich_matches_numerical_score_formula` 在 macOS + scipy 1.18.1 下局部 L-BFGS-B 返回 ABNORMAL，Linux CI 上该测试通过；系统 Python numpy 1.26.4 / scipy 1.13.1：711 passed，0 failed；含 R10/R13/R19/R14/R15/R18/R20/R22/R23/R24/R25/R26/R27/R28/R29/R30/R31/R32/R33 等已合并轮次；rebase 到 `main @ efc75b9` 后复跑）、`paper_number_check.py` 均通过。
- **文档**：三份 README、`SOURCE-README.md`、`docs/INDEX.md`（102 份顶层文档含索引，编号 1–101，含 R16）、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.2.md`、`docs/archive/rounds/R21-6.2.2-proposal.md` 与现行说明文档同步；`paper/` 未改（论文结论数值不变）。
- **验证**：详见 `docs/archive/rounds/R21-6.2.2-proposal.md` §4.3 与 §七；`docs/release-checklist.md` 6.2.2 发布记录。

## R17（验证程序 1.9.0，2026-12-25）

### Python 引擎热路径性能优化（应用版本保持 6.2.2；默认输出逐字节不变）

- **共享中间量与缓存**：`validation/models/two_stage_regoes.py` 新增 `_predict_terms`/`_jac_from_terms` 与 `_ModelTermsCache`，`_fit_full`/`_restricted_fit`/`_restricted_fit_weights` 的 `fun`/`jac` 共享同 z 的 `a,b,k,x,q` 中间量（保留 R15 的 `_fit_weights` 归一化与 `_fit_success` 判定）；`_algebraic_starts` 提升 `log(m)`/`log(rho)`/`x`/`k*x` 与边界不变量（保留 R15 的 `w_fit` 权重）；`_jac_from_terms` 预分配 Jacobian；`_Profile` 维护已解列表（保留 R15 的重试与端点记录）；`_analyze_groups` 复用网格点集合与最优点 `predict`/`J`/`Ainv`；`_heterogeneity` REML 共享 terms 缓存（保留 R15 的 errstate/有限性守卫）；`_profile_intervals` 复用已算阈值；`_predict_terms` 按浓度向量选择 `plain`/`split`/`errstate` 路径（数值与警告行为不变）；保留 R16 的 `boundary_intervals`/`boundary_profile_intervals`/`boundary_thresholds` 与 profile 形状分类；保留 R28 清理（`_diagnostics` 去掉未使用的 `pred` 参数，保留 `jac` 复用）。
- **OD 轮廓路径**：`validation/models/profile.py` 的 `_optimize_free` 预计算 packed 基向量与索引；`validation/models/observation.py` 抽出 `_profile_od_layer_core`/`_profile_od_layer_prepared`，`fit_latent_growth`/`profile_latent_model` 对固定观测预计算均值与中心化向量（数值不变）；`profile_od_layer` 被 monkeypatch 时回退原函数（保留 R33 测试兼容性）；保留 R28 清理（移除未使用的 `latent_fraction` 导入）。
- **逐字节不变证据**：r02 五方法与 Foerster CX 五方法完整 `analyze()` 结果 canonical JSON SHA-256 与关键字段指纹全部 `exact=True`；CLI 五方法 JSON 与改动前 `cmp` 全部 IDENTICAL；`least_squares`/`minimize_scalar` 调用次数与 nfev 在平台区间内；`profile.py` 的 `fit_latent_growth`/`profile_latent_model` 完整 JSON SHA-256 不变。
- **测试**：新增 `validation/tests/test_r17_optimization.py` 20 项（只新增，不改既有测试）；Python 基线 711（main `9e06002`，含 R28 新增 11 项）→ **731 passed**（rebase 到 main `9e06002` 后复跑）；跨平台断言（heterogeneity `abs=1e-8`、`kkt_violation` `rel=1e-6, abs=1e-5`、parameters/sse/profile_intervals `rel=1e-6`、diagnostics/jacobian_condition_number/hksj_factor/hc3_factors/initial_sse/shrinkage `rel=1e-6`、调用次数平台区间）。
- **文档/版本**：新增 `docs/archive/rounds/R17-optimization.md`；`docs/INDEX.md` 加 R17（102 份顶层文档含索引，保留 R10–R16、R21/6.2.2 与 R22/R25/R26/R27/R28 等已合并轮次行）、`SOURCE-README.md`、`validation/README.md` 同步；`validation/__init__.py` 保持 `1.9.0`（R14 已升；R15/R16/R17 保持 1.9.0）；应用 6.2.2 与发布哈希不变；与 R10/R15/R16 的 `_fit_weights`/`_fit_success`/Tobit 稳健 SE/边界区间与形状分类等改动并存。
- **验证**：原始 main 基线（R09 后）上 Node 20.19.0 `npm test -- --test-concurrency=1` 979 passed + 2 skipped（低负载；标准并发 `npm test` 在 load 约 200 时 Stage 6 测试 600 s 超时，单独 `release.test.js` 27/27 通过）；`paper_number_check.py --root <R07 报告证据包>` 通过；`npm run check:version`、`npm run build:core && npm run build:web && npm run audit:release` 通过。rebase 到 main `9e06002` 后按 Captain 指示复跑 `pytest validation -q`（731 passed）与 numpy2 venv 验证；Node 测试与 `audit:release` 由 CI 运行（R17 未改 JS）。详见 `docs/archive/rounds/R17-optimization.md`。

## R28（死代码与重复代码清理，2026-12-25）

### `scripts/` 与 `validation/` 死代码与重复代码清理（不新增功能）

- 移除 12 处未使用 `export` 与多处死代码；`optionValue` 7 份抽取到 `scripts/benchmarks/lib/cli.js`，`sha256`（`extract-figshare-bw25113.js` 改用 `release-utils.js`；`deposit-structure.js` 保留本地实现以兼容 R11/R14 fixture）、`excludeTests`、`assertMissing` 统一到 `scripts/lib/release-utils.js`；Python 非测试文件 `pyflakes` 告警 37 → 0，清理未使用导入、局部变量、常量与死函数并合并重复实现；修正 `r07_tobit.py` 等单位与 docstring；新增 `validation/tests/test_r28_optimization.py` 11 项与 `scripts/benchmarks/tests/cli.test.js` 4 项（既有测试断言零改动）；`src/`、`index.html`、`schemas/`、`data/`、`paper/` 零改动；本轮不改版本号；随 PR #5 合并（合并时应用 6.2.2 / 验证程序 1.9.0）。详见 `docs/archive/rounds/R28-optimization.md`。

## R26（测试运行速度优化，2026-12-25）

### `npm test` 与 `pytest validation` 运行速度优化（不改测试内容/断言/阈值）

- 新增 `scripts/run-node-tests.js`、`scripts/node-test-reporter.js`、`scripts/test-timings.json`，`npm test` 改为 LPT 排序 + 6 个重型文件分片（119 个 job，默认并发 4）；全量 `npm test` 979 pass / 0 fail / 2 skipped（981 tests），低负载墙钟 729.99 s → 509.61 s（约 −30.2%）。新增 `scripts/run-pytest-parallel.py` 与 `test:python`，按文件 LPT 分 4 片，`pytest validation` 261 passed，低负载墙钟 75.80 s（同负载串行 141.83 s，约 1.87 倍）；不改任何测试文件、断言、阈值与测试集合；本轮不改版本号；随 PR #5 合并（合并时应用 6.2.2 / 验证程序 1.9.0）。详见 `docs/archive/rounds/R26-optimization.md`。

## R25（CI 工作流与供应链加固，2026-12-25）

### CI 工作流与供应链加固（actions SHA 固定、permissions 最小化、timeout、concurrency、persist-credentials）

- 5 个 workflow 共 19 处 `uses:`、7 个第三方 action 全部固定到 40 位 commit SHA；`deploy-pages.yml` 改为顶层 `permissions: {}` 与 job 级最小权限；7/7 job 均有显式 `timeout-minutes`；5 个 workflow 均有 concurrency 组；6 个 `actions/checkout` 步骤全部 `persist-credentials: false`；不改触发条件、验证内容与科学数值；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、`scripts/`、`package.json` 零改动；本轮不改版本号；随 PR #5 合并（合并时应用 6.2.2 / 验证程序 1.9.0）。详见 `docs/archive/rounds/R25-optimization.md`。

## R22（构建与检查脚本性能优化，2026-12-25）

### 构建与检查脚本性能优化（输出逐字节不变）

- `check:syntax` 改为进程内 `vm.SourceTextModule` 解析（墙钟 3.14 s → 0.38 s，CPU 9.85 s → 0.24 s）；`audit:release` 去掉首次冗余 `inspectResearchPackage` 并并行化 Markdown/内联处理器/历史哈希检查（墙钟 71.00 s → 60.32 s，CPU 29.55 s → 26.45 s）；`check:reproducible` 并行 core/web 与两次构建（2.38 s → 0.99 s）；`build-web` 去掉动态 import 查询串并合并 `mkdir`；`dist/core` 73 文件与 `dist/web` 107 文件 SHA-256 逐行一致，scientific SHA-256 `0d246a8d…` 不变；新增 4 项测试；本轮不改版本号；随 PR #5 合并（合并时应用 6.2.2 / 验证程序 1.9.0）。详见 `docs/archive/rounds/R22-optimization.md`。

## R16（验证程序 1.9.0，2026-12-25）

### 边界参数单侧阈值区间与 profile 形状分类（opt-in；应用版本保持 6.2.1；默认路径/论文数值不变）

- **边界单侧阈值与区间（opt-in）**：`validation/models/two_stage_regoes.py` 的 `analyze(..., boundary_intervals=True)` / `_analyze_groups(..., boundary_intervals=True)` 与 CLI `--boundary-intervals` 新增 `boundary_profile_intervals` 与 `boundary_thresholds`（仅 `boundary_intervals=True` 且 `status == 'GRID_CONSISTENT'` 时写入）。单侧阈值 `0.5·n·log1p(F(1, n−4; 0.90)/(n−4))`（delta-NLL）与 `2·threshold`（LR）；n=21（df=17）时双侧 delta-NLL `2.44202`、单侧 delta-NLL `1.72021`、单侧 LR `3.44042`、渐近单侧 `1.35277`（`χ²_{1,0.90}` LR `2.705543`）。`_boundary_status` 按 log 距离分 `at_bound`（`< 1e-5`）、`near_bound`（`≤ 0.5`，`_NEAR_BOUND_TOL = 0.5`）、`interior`；`at_bound` 给精确单侧区间（贴盒侧固定盒边界，内部侧用单侧阈值求根），`near_bound` 给近似区间（`approximate=True`、`applicable=False`），`interior` 不适用（`low`/`high=None`）；ψmin 的 `SIGN=-1` 上下界映射已覆盖。默认 `boundary_intervals=False` 不新增键、输出逐字节不变。
- **Profile 形状分类（加性扩展 R10）**：`profile_diagnostics` 逐参数新增 `shape_class`（`two_sided`/`one_sided_boundary`/`one_sided_open`/`flat`/`multi_root`/`fit_failed`/`exact_fit`/`not_assessed`；优先级 `fit_failed > flat > multi_root > one_sided_boundary > one_sided_open > two_sided`）、`non_identifiability`（`none`/`practical`/`structural_candidate`/`fit_failed`/`exact_fit`/`not_assessed`）、`multi_root`、`flat`、`one_sided_crossing`、`two_sided_crossing`、`boundary_side`、`one_sided_interval_eligible`、`near_boundary`、`boundary_status` 与 `shape_summary`（16 键）；`identifiability` 加性新增 `shape_classes`、`multi_root_parameters`、`boundary_one_sided_parameters`。`EXACT_FIT`/`NOT_ASSESSED` 路径写齐字段且严格 JSON 安全；R10 既有字段语义不变。
- **R10 兼容与缓存顺序**：`diagnostics=True` 且 `boundary_intervals=False`（且 `hc3_intervals=False`）时 R10 三键既有键值不变、不新增顶层键；`boundary_profile_intervals` 在 R10 诊断之后计算，避免 `_find_endpoint` 追加缓存影响 R10 的 cache 型字段。
- **模拟验证**：新增 `validation/research_replication/r16_boundary_simulation.py`（seed `20261227`，9 场景，OLS，m=8，21 浓度，design 噪声，每数据集 `analyze(rows, "OLS", diagnostics=True, boundary_intervals=True)`）；报告 `box_constrained` 命中率、条件覆盖、宽度与宽度比、`shape_class`/`non_identifiability` 计数、Wilson 95% CI 与 mismatch 计数；支持 `--merge-json` 合并分批结果。全量结果见 `docs/archive/rounds/R16-optimization.md` §六。
- **测试强度**：新增 `validation/tests/test_r16_optimization.py` 25 项（提交 `fbbb017`；rebase 前 `09c33cd`；初始 `1bf4fab`/原 `e84caf6`、rebase 前 `3116d4c` 21 项 + 后续 4 项；只新增；另按 Captain 授权放宽 R15 两处 status 断言（tobit/tobit_maxiter）），覆盖阈值数值、边界状态与 ψmin `SIGN=-1` 映射、`near_bound`/`interior`/`flat`/`fit_failed`、`shape_class` 分支与优先级、`shape_summary`/`identifiability`、`EXACT_FIT`/`NOT_ASSESSED`、opt-in 与严格 JSON、CLI `--boundary-intervals` 与双标志组合、Foerster 19_3 CX/Gen。聚焦运行 62 passed（25 + 29 + 8；rebase 前 77.97 s，rebase 后 69.50 s）；全量 `pytest validation -q` 700 passed（rebase 到 `main` 后 109.21 s；旧 main 基线 315 passed，366.98 s）。
- **文档**：新增 `docs/archive/rounds/R16-optimization.md`；`docs/INDEX.md` 加 R16 并重排编号（94 份顶层文档含索引）；`docs/limitations.md` 补边界单侧阈值/形状分类的统计与实现边界；`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` 同步。
- **版本**：`validation/__init__.py` `__version__` 保持 1.9.0（R14 已升；R15/R16 保持）；应用版本保持 6.2.1，JS 科学核心/模型/示例/发布哈希零改动。
- **验证**：默认 CLI 五方法 `r02_synthetic.csv` JSON 与 R10 rebased 基线逐字节相同（`cmp` 全部 IDENTICAL）；Foerster 19_3 CX zMIC 单侧 `[0.0001, 0.000108508]`（宽度比 0.7355）、19_3 Gen ψmin 单侧 `[-20, -5.387180]`（宽度比 0.9451）；`paper_number_check.py` 与 `npm run check:version` 通过；`npm test`、`npm run audit:release` 与全量模拟结果见 `docs/archive/rounds/R16-optimization.md`。详见 `docs/archive/rounds/R16-optimization.md`。

## R15（验证程序 1.9.0，2026-12-25）

### Tobit 一阶段 SE 校准与退化拟合守卫（opt-in，不改默认路径；应用版本保持 6.2.1）

- **可选稳健 SE**：`validation/models/two_stage_regoes.py` 的 `tobit_slope(..., se_method=...)` 新增 `sandwich`/`hc1`/`hc2`/`hc3`/`bhhh`/`bhhh_hc1`/`bhhh_hc3`：在 MLE 处用逐观测 NLL score 贡献构造 meat、observed information 逆作 bread，`V = bread·meat·bread`；HC1 权重 `n/(n−3)`，HC2 `1/(1−h_ii)`，HC3 `1/(1−h_ii)²`，杠杆 `h_ii = trace(H_i H^{-1})`（hii>1 时回退 observed 并记录 `se_fallback`）；非有限/非正方差回退 observed 并记录 `se_fallback`；保留 R13 的 `np.linalg.pinv` 回退（`tobit_singular` 跨平台一致）。默认 `se_method='observed'` 输出键/顺序/数值逐字节不变。
- **σ 下界与退化守卫**：`tobit_slope(..., sigma_floor=...)` 控制 `log_sigma` 下界（默认 `1e-4` 不变）；`stage_one(..., tobit_se=..., tobit_guard=..., sigma_floor=..., max_censored_fraction=0.8, rv_threshold=1e-4)` 支持 `none`/`drop_sigma_bound`/`drop_high_cens`/`drop_maxiter`/`drop_degenerate`/`drop_sigma_bound_or_high_cens`/`drop_rv`/`drop_rv_or_maxiter`/`drop_rv_or_high_cens`，丢弃组数通过 `_StageOneGroups.meta` 与 `analyze` 的 `stage_one_tobit` 元数据报告；`censoring='ols'` 传非默认 Tobit 选项抛 `ValueError`。
- **`analyze` 与 CLI**：`analyze(..., censoring='tobit', tobit_se=..., tobit_guard=..., sigma_floor=..., max_censored_fraction=..., rv_threshold=...)` 默认不新增键；opt-in 时新增 `stage_one_tobit` 元数据（`se_method`、`guard`、`sigma_floor`、`n_total`、`n_groups`、`n_dropped`、`n_dropped_unusable`、`n_dropped_guard`、`se_fallback_count` 等）与 `limitations` 说明，严格 JSON 可序列化；CLI 新增可选 `--tobit-se`/`--tobit-guard`/`--sigma-floor`/`--max-censored-fraction`/`--rv-threshold`，默认五方法 JSON 逐字节不变。
- **复现能力**：`validation/research_replication/r07_tobit_lod.py` 的 `trial` 默认 13 键不变；`_tasks` 默认仍返回 5 元组，任一 Tobit 选项非默认时返回 10 元组并透传；CLI 新增 `--tobit-se`/`--tobit-guard`/`--sigma-floor`/`--max-censored-fraction`/`--rv-threshold`，默认输出与 R09 基线一致，opt-in 时 note/JSON 记录选项；默认路径调用 `stage_one` 不传额外 kwargs（兼容 R24 monkeypatch 测试）。
- **覆盖率/宽度/耗时证据**：同一 800 数据集（seed 20261226，20 重复，adaptive-eb；B 原型）默认 F 覆盖 0.8969/0.8781/0.8453/0.8438/0.8406（总体 0.8609）→ 候选 `drop_sigma_bound_or_high_cens_0.80` 总体 **0.9597**（m=5..40：0.9688/0.9391/0.9500/0.9719/0.9688），逐参数 0.9650/0.9550/0.9700/0.9487，联合 **0.8800**；宽度中位数 1.060、p90 4.124（80 子集 320 区间，z 空间；共同非触界 1.050/1.866）；平均丢弃组 8.24（guard 2.575）、保留 12.76；原型单变体耗时 0.671 s/数据集。对照 R09 HC3 0.9591/联合 0.8600/宽度中位数 2.12×（全 800 per-dataset mean；同一 80 子集 per-interval 1.963/24.94）。稳健 SE 单独不改善（`hc3_hess` 0.8388、`bhhh` 0.8747）；`drop_high_cens_0.75` 0.9584/0.8775、`drop_high_cens_0.80` 0.9503/0.8588、`drop_rv_1e-4_or_maxiter` 0.9377/0.8285、`sigma_floor_0.02` 0.9053/0.7250。
- **测试**：新增 `validation/tests/test_r15_optimization.py` 24 项（只新增，不改既有测试）；Python 基线 645（main 后）→ **669 passed**；Node 测试由 CI 运行（main 已含 R11/R13/R14 与 R18/R20/R29/R30/R31 等合并轮次；本轮未改 JS）。
- **文档/版本**：新增 `docs/archive/rounds/R15-optimization.md`；`docs/INDEX.md` 加 R15（93 份顶层文档含索引，保留 R14/R12/R11/R13/R19/R10 行并补入 R18/R20/R23/R24/R29/R30/R31/R32/R33 行）、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` 同步；`validation/__init__.py` 保持 `1.9.0`（R14 已升；R11/R12/R13 保持 1.8.0）；应用 6.2.1 与发布哈希不变；与 R13 的 Tobit `pinv` 回退、R14 脚本修复并存。
- **验证**：Node 20.19.0 `npm test` 由 CI 运行（main 已含 R11/R13/R14 与 R18/R20/R29/R30/R31 等合并轮次；本轮未改 JS）；Python `pytest validation -q` 669 passed；`paper_number_check.py --root <R07 报告证据包>` 通过；CLI 五方法 JSON 与改动前逐字节相同。详见 `docs/archive/rounds/R15-optimization.md`。

## R27（版本契约与发布哈希回归测试，2026-12-25）

### 版本契约与发布哈希回归测试（只新增测试，不改实现）

- 新增 `scripts/tests/r27-version-contract.test.js`（21 项）、`scripts/tests/r27-release-contract.test.js`（14 项）与 `validation/tests/test_r27_version_contract.py`（6 项）；覆盖应用版本（以 `package.json` 为准，含 6.2.2 期望映射）、analysis `2.2.0`、core `2.0.0`、model `1.0.0`、验证程序版本、6.2.1 冻结示例 scientific SHA-256 `0d246a8d…` 与 6.2.2 期望哈希、release manifest SHA-256、dist 文件数/字节数、`check:version` 精确输出与 16 个负向分支、`audit:release` 12 个快速拒绝路径、8 个历史冻结示例哈希、schema 2.2.0 契约与 health 端点；`src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动，既有测试零改动。详见 `docs/archive/rounds/R27-optimization.md`。

## R14（脚本缺陷修复，2026-12-25）

### 脚本缺陷修复（应用版本保持 6.2.1；验证程序 1.9.0；不改 JS 应用/科学核心）

- **xlsx-reader 缺失单元格判空**：`worksheetRecords` 先归一化 `value = cell?.value ?? null`；缺失单元格与空单元格同样视为无值；「缺失 + 其余全空」的行不再输出；默认夹具输出不变。
- **isMain realpath**：`licence-deadline.js`、`claims-ledger.js`、`deposit-structure.js` 比较 `realpathSync(process.argv[1])` 与 `realpathSync(fileURLToPath(import.meta.url))`；经 `/tmp` 符号链接绝对路径调用会执行；正常调用/导入不变。
- **benchmark 等号选项**：7 个 benchmark 脚本的本地 `optionValue` 同时支持 `--name value` 与 `--name=value`；空值/缺值/值以 `--` 开头抛 `${name} requires a value.`；默认值、数值校验与默认输出不变。
- **serve-static 符号链接逃逸**：`root` 取 `realRoot = await realpath(root)`；`safePath` 对存在路径 `realpath` 并校验仍在 `realRoot` 内；目录 `index.html` 再次校验；逃逸返回 400 `Invalid path`，缺失文件仍 404；root 内符号链接仍可服务。
- **k-shot spread 测试集污染**：`select(..., "spread")` 的 `test` 按未选中的整数下标取 `unit_ids`，`train`/`test` 不交且并集完整；`k <= 0` 或空输入不再除零；`selection="first"` 默认路径不变；R11 测试 `train == ["b","d"]` 仍成立。
- **coverage-gate 核对**：R13 分支已修 `end_of_record` 与 `--allow-loss`/`--update-tests` 组合守卫；R13 未覆盖的剩余问题（`parseLcov` 去重键未归一化、`--lcov`/`--tests-report`/`--baseline` 目录/不可读路径未捕获）已复现并记录；R11 与 R13 测试在 `--allow-loss=0` 上存在冲突，记录给 Captain 协调。
- **测试**：新增 `scripts/tests/r14-script-fixes.test.js` 6 项与 `validation/tests/test_r14_script_fixes.py` 5 项（只新增，不改既有测试）。
- **版本/文档**：`validation/__init__.py` `1.7.0 → 1.9.0`；新增 `docs/archive/rounds/R14-optimization.md`；`docs/INDEX.md` 加 R14 行（83 份顶层文档含索引，保留 R12/R11/R13/R19/R10 行；R15 rebase 时补入并更新为 93 份，含已合并轮次行）、`docs/changelog.md` 加 R14 条目；`SOURCE-README.md`、`validation/README.md` 同步；应用 6.2.1 与发布哈希不变。
- **验证**：R14 原始验证（基于 R09）：Node 20.19.0 `npm test` 985 passed + 2 skipped（987 tests）；Python `pytest validation -q` 266 passed；rebase 到 r12-docs 后与 R11/R12/R13/R19 合并，R15 统一重跑 `pytest validation -q` 669 passed（含 R15 24 项）。详见 `docs/archive/rounds/R14-optimization.md`。

## R12（文档与证据一致性修正，2026-12-25）

### 只改文档/注释（应用 6.2.1 / 分析 2.2.0 / 教学核心 2.0.0 / 验证程序 1.8.0 不变；代码逻辑/论文数值零改动）

- **环境 provenance（H1）**：R07 证据包统一为 Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4 / Node 20.19.0（`launcher.json`、11 个阶段 `config.json`、`inspection/README-REPORT.md` 15–20 行）；3.13.12 / 2.5.5 / 1.18.1 / 3.1.2 / 8.4.2 / 22.23.4 归为 archived primary simulation / earlier validation manifest（`validation-all/run_manifest.json`，论文 §4a）与预同步基线检查环境（`baseline-state.md` 5–6 行；`acceptance-ledger` L01–L08、L11–L27）。`docs/R07-optimization.md` §十、`docs/archive/rounds/R08-optimization.md`、`validation/README.md`、`validation/research_replication/README.md` 同步；`paper/` 未改。
- **外部数据集（H2/H3/M7）**：`validation/README.md` 改为 43 条曲线 / 1,733 观测、留 2 条留出（10+2 / 10+2 / 5+2 / 4+2 / 4+2）、逐曲线 RMSE `0.011–0.027`、合并/逐曲线 `7.5–14.2x`（离散 ≤0.5 h 的三种培养基 `1.17–1.56`）、`ψmax` `0.1793–0.6628`（中位 `0.4419`，跨度 `1.09`）；结论表拆成“外部数据集”与“随机效应模拟（τ=0.08，5000 次重复）”两行；本文件 psiMax 范围/中位数同步。
- **过期状态与旧路径（H4/H5/M6）**：`docs/limitations.md:88` 改为 R08 已合并/推送/Pages success；`docs/R03-local-research.md:11` 改指 `archive/expanded_coverage.py`；`:5` 补 R07 Tobit 说明。
- **覆盖率口径（H6/H7/H8/M24/M25）**：`docs/coverage-report.md` 顶部新增「当前基线快照（2026-12-25，main @ 1221907；R11/R13 合并前）」，记录该快照 CI run `51646160910`（981 tests / 979 pass / 2 skipped；gate overall 93.44 / 88.16 / 95.54；188 files；10577/11997；2 个 `new-unloaded-file` failure；runner all files 91.79 / 87.80 / 94.61）与基线（102 files / `expectedTests` 977 / overall 94.39 / 88.12 / 95.75 / 185 files / 10432 / 11838）；保留 2026-12-09 历史快照并标注；5 vs 6 统一为 5；晋升条件统一为连续 10 次完整运行、0 次 `branches-hit-loss`，并更新当前状态（run `48691212476` OK 977 tests；2026-12-20 起 5 次带 1 个 `new-unloaded-file` failure，2026-12-24 起 3 次带 2 个）。`docs/maintenance.md`、`docs/release-checklist.md`、`.github/workflows/coverage.yml:7` 同步；R11/R13 已合并：`expectedTests` 1061、Node 1061 tests（1059 pass + 2 skipped）、pytest 420 passed、JS 226；快照中的 977/981/225 保留为 main @ 1221907 历史记录。
- **英文/日文 README（H9/M16–M19）**：补 calibration-branch 句、§5 Morris/Sobol 数字（small 与 6.2.1 precision）、§10.2 Python 验证段、日文 validation/README 链接、树状图 split-conformal 步、§2.1 链接、M19 误译、20.7% / `Cond00007` / 半径 0.0111→0.0627、英文 `not false`、日文中文词清理。
- **中严重度（M1–M9、M11–M30）**：wild bootstrap max 统计量统一为“3 个单元改善、1 个单元下降（0.763–0.875）”；R04 版本 1.2.0 与 Phipson 后续注记；R06 Tobit 结论加 R07 注记；R03-local-research F 参考补 R07；独立拟合相对差 `5.7e-7 / 5.4e-7 / 3.8e-9`；INDEX 编号 24/25、末行、现行汇总补 `deviations`、`coverage-change-design` 单列设计（未实现）、R08 标“最新合并轮”；`validation/README.md` 目录树 `accuracy/`（B/T/V/W/X 线）、`reports/`（报告产物）、`research_replication/`（范围说明）、耗时/工作进程/CI 缩减曲线数环境变量；外部数据集作者改为 Zhang、Sawamura 与 Ying（数据集文件仍记 Aida 与 Ying，见 `docs/data-inventory-accuracy.md` §3.4）；`docs/data-license-note.md` 补 `31239436` 的 Figshare null / DataCite `cc-by-4.0` 记录；`SOURCE-README.md` 细节（23 数据文件 + 2 清单、`package.json` 无 pytest、71 份索引为 R07 当时、种子列表补 20261221/20261240/20261250、`r07_wild_hc2_diagnostic.py` 注记）；`README.md`/`README.en.md`/`README.ja.md`/`docs/limitations.md`/`docs/portfolio-case-study.md` 明确 small 预设（6.0.0/6.1.0）与当前 6.2.1 precision 示例（8 条 Morris 轨迹、64 个 Sobol 基础样本、`psiMax` `μ*≈0.22295`、`log10(N0)` `0.14053`、legacy macro RMSE `0.00833389`、`converged=true`）；limitations 适用版本补教学核心 2.0.0 / 验证程序 1.6.0；同时覆盖改 `80.8% → 80.7%`；英文摘要补校准分支模型句；summary.md 0.0255 注记为随机效应 τ（同文件表格 0.02802）；全网格改“0–22 h 每 0.5 h，含 t=0 | 45”；`validation/research_replication/README.md` 标题统一为 `# R03–R09 research replication`；`validation/requirements.txt` 头注释改 R03–R09；`docs/archive/rounds/R03.1-upgrade.md`–`docs/archive/rounds/R03.4-upgrade.md` 加 R07 归档注记。
- **M2 单位（审计建议不成立）**：R 表 `stage1-slopes-r.csv`、`check_foerster_censreg.R:34`（R `log` 为自然对数）与 parity 循环（`paper_stage_rows` 返回 `math.log(cfu)`，直接传给 `tobit_slope`）均为 **ln 单位**；`r07_tobit.json` 的 `1.242e-7` 是 ln 差。保留 `docs/R07-optimization.md:205` 与 `docs/archive/rounds/R06-optimization.md` 的“ln 单位”；修正 `docs/archive/rounds/R08-optimization.md:17/54` 与 `validation/research_replication/r07_tobit.py:5-6` docstring 为 natural-log units；`SOURCE-README.md:32` 同步。
- **M10 已处理（Captain 授权，rebase 后单独提交）**：修正 `data/derived/claims-ledger.json` 的 `citedIn` 8 处错配（`b2a-original-sigma0.3`、`b2a-requested-46.8`、`b9-bridging-drop`、`b11-ratio-b`、`b11-ratio-c`、`shape-gain-k8`、`same-condition-other-curves-rmse`、`builtin-dev-rmse` 通配符改为 5 个明确示例 JSON），用 `node scripts/benchmarks/claims-ledger.js --write` 重新生成 `docs/claims-ledger.md`；`--check` OK（20 claims，17 verified and reproduced，0 warning）。
- **R11/R13 协调**：R11/R13 已合并进 `origin/r11-tests`；R12 rebase 后保留 R09/R10/R11/R13/R19 内容并同步实际计数（Node 1061 tests / 1059 pass + 2 skipped、pytest 420 passed、JS 226、`expectedTests` 1061、INDEX 82 份、`research_replication` R03–R09）；R13 的 `docs/archive/rounds/R13-optimization.md`、INDEX/changelog 条目已存在并保留；`python-reproduce.yml` 安装 `requirements-lock.txt`，`validate-python.yml` 使用 `requirements.txt`。
- **验证**：见 `docs/archive/rounds/R12-optimization.md` §五。

## R29（文档命令与示例可运行性验证，2026-12-25）

### 文档命令与示例可运行性验证（只读审计 + 冒烟测试）

- 审计 85 份既有文档中的 `npm run`、`node`、`python`/`pytest`、`bash`/`Rscript` 命令与路径，全部目标存在；实跑 README ES module 示例、`docs/cli.md` 的 `ecolab.simulation-plan` 示例、5 个课程预设、CLI 7 个子命令 `help`/`info` 与 `qc`/`replay`/`two_stage_regoes`/`claims-ledger --check` 等；记录 40 组文档问题（D1–D40：15 medium、23 low、1 info、1 已知 high），本轮只报告不改文档；新增 `scripts/tests/r29-doc-commands.test.js` 10 项与 `scripts/tests/r29-command-smoke.test.js` 7 项；`npm test` 996 pass + 2 skipped，`pytest validation -q` 261 passed；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R29-optimization.md`。

## R11（测试强度与代码覆盖率，2026-12-25）

### 只新增测试与覆盖率基线计数对齐（应用版本保持 6.2.1；验证程序保持 1.8.0（R10 后；R13、R19 保持）；不改实现）

- **Python 验证引擎测试**：新增 `validation/tests/test_r11_engine_properties.py`（23 项，models 退化/边界/属性）、`test_r11_accuracy_properties.py`（21 项，`validation/accuracy/*` 17 个模块此前 0 测试）、`test_r11_replication_scripts.py`（17 项，`research_replication/*` 纯函数与小入口）、`test_r11_regressions.py`（8 项，状态恢复/错误路径/回归）。Python 基线 351（R13 后：R10 后 290 + R19 新增 52 + R13 新增 9）→ **420 passed**。
- **JS 脚本测试**：新增 `scripts/tests/r11-benchmark-lib.test.js`（19 项，benchmarks 库属性/边界）、`scripts/tests/r11-coverage-gate.test.js`（14 项，门禁规则与 CLI）、`scripts/tests/r11-scripts-contract.test.js`（22 项，`release-utils`/`xlsx-reader`/`check-version`/`audit-release`/`clean-dist`/`check-syntax`/`licence-deadline`/`serve-static`/`generate-example-research`/`claims-ledger`/`build-core`）、`scripts/benchmarks/tests/r11-benchmarks.test.js`（14 项，benchmark 报告不变量/CLI 错误分支/deposit-structure 合成夹具）。Node 20.19.0 基线 990 passed + 2 skipped（992 tests，R13 后）→ **1059 passed + 2 skipped**（1061 tests）。
- **覆盖率基线计数**：按 Captain 批准用既有 `--update-tests` 单独提交 `data/derived/coverage-baseline.json` 的 `expectedTests` 977 → 1061（R13 新增 11 项 + R11 新增 69 项；只改该字段，不改 `unloadedFiles`/覆盖率数字）。
- **文档**：新增 `docs/archive/rounds/R11-optimization.md`；`docs/INDEX.md` 加入 R11 并重排编号（81 份顶层文档含索引，含 R13、R19）；`docs/changelog.md` 加 R11 条目并补 R19 条目；`SOURCE-README.md`、`validation/README.md` 同步测试计数与 R11 摘要。
- **发现未修复**：新测试暴露 `scripts/coverage-gate.js` 的 `end_of_record` 解析与 `--allow-loss`/`--update-tests` 组合守卫缺陷等（见 `docs/archive/rounds/R11-optimization.md` §五）；R13 已修复 `end_of_record`、组合守卫、`parseTestSummary` 缺字段与 `isMain`，R11 测试已按 R13 语义同步；其余按「只新增测试」约束不改实现。
- **验证**（R13 合并后 rebase 到新 main，保留 R10 的 1.8.0 与 R13/R19 文档/计数）：Node 20.19.0 `npm test` 1059 pass / 0 fail / 2 skipped（1061 tests）；`pytest validation -q` 420 passed；`paper_number_check.py` 通过；`check:version`、`audit:release` 通过；`src/`、`paper/`、`index.html`、`schemas/`、既有测试零改动。详见 `docs/archive/rounds/R11-optimization.md`。

## R32（`validation/accuracy/*` 覆盖补强，2026-12-26）

### `validation/accuracy/*` 未覆盖行与分支补强（只新增测试，不改实现）

- 新增 4 个测试文件 99 项（`test_r32_accuracy_fit.py` 34、`test_r32_accuracy_n0.py` 25、`test_r32_accuracy_info.py` 19、`test_r32_accuracy_misc.py` 21）；`validation/accuracy/` 17 文件 4516 可执行行覆盖率 R11 基线 36.96% → R32 单独 96.08%、R11 + R32 合并 99.73%（残余 12 行：9 个 `__main__` 入口与 3 个不可达行）；`pytest validation -q` 441 passed；`paper_number_check.py`、`check:version`、`build:core`/`build:web`/`audit:release` 通过（scientific SHA-256 `0d246a8d…` 不变）；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R32-optimization.md`。

## R33（`validation/models` 其余模块分支覆盖补强，2026-12-26）

### `validation/models` 其余模块分支覆盖补强（只新增测试，不改实现）

- 新增 3 个测试文件 24 项（`test_r33_profile.py` 9、`test_r33_observation_growth_registry.py` 6、`test_r33_regoes_curve_meta.py` 9）；`validation/models` 其余 6 个模块行覆盖率 R11 基线 98.30% → R11 + R33 合并 99.46%，分支完全覆盖 82.63% → 87.71%；`pytest validation -q`（r33 树单独）366 passed；记录 22 条疑似缺陷（只记录不修）；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R33-optimization.md`。

## R24（Python 验证脚本测试补强，2026-12-25）

### Python 验证脚本测试补强（只新增测试，不改实现）

- 新增 9 个 `validation/tests/test_r24_*.py` 文件 97 项，覆盖 `validation/accuracy/` 剩余模块、`validation/research_replication/`（含 `r07_*.py` 与 `archive/expanded_coverage*.py`）与 `validation/tools/`；Python 行覆盖率（R11 同口径 55 文件）42.51% → R24 单独 90.30%、R11 + R24 合并 95.52%；新增测试单独 97 passed，临时并入 4 个 R11 测试文件后全量 427 passed；记录 `expanded_coverage*.merge` 的 `numpy.int64` 序列化失败等缺陷（只记录不修）；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R24-optimization.md`。

## R18（JS 分支覆盖补强，2026-12-25）

### `src/analysis` 与 `src/app/research` 分支覆盖补强（只新增测试，不改实现）

- 新增 24 个测试文件 158 项（`src/analysis` 16 个文件 110 项、`src/app/research` 8 个文件 48 项）；Node 20.19.0 `npm test` 1139 tests / 1137 pass / 0 fail / 2 skipped；overall 分支 88.12% → 96.33%，`src/analysis` 分支 88.55% → 97.99%，`src/app/research` 分支 80.72% → 98.89%；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试零改动；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R18-optimization.md`。

## R30（`src/app` 与 `src/app/workers` 分支覆盖补强，2026-12-25）

### `src/app` 与 `src/app/workers` 分支覆盖补强（只新增测试，不改实现）

- 新增 6 个测试文件 56 项（`r30-worker-client-gaps` 11、`r30-worker-protocol-gaps` 12、`r30-worker-dispatch-gaps` 7、`r30-persistence-gaps` 12、`r30-experiment-export-gaps` 10、`r30-catalog-i18n-gaps` 4）；`src/app` 分支 95.58% → 98.74%，`src/app/workers` 分支 86.16% → 99.61%；`npm test` 1037 tests / 1035 pass / 0 fail / 2 skipped，`pytest validation -q` 342 passed；记录 `csvCell` 负数值、`task-client` 重入等缺陷（只记录不修）；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R30-optimization.md`。

## R31（`scripts/lib` 与 `scripts/benchmarks` 分支覆盖补强，2026-12-25）

### `scripts/lib` 与 `scripts/benchmarks` 剩余分支覆盖补强（只新增测试）

- 新增 11 个测试文件 46 项；`scripts/lib/xlsx-reader.js` 分支 90.99% → 100.00%，`release-utils.js` 98.21% → 100.00%，`conformal-*` 87.32%–95.31% → 94.20%–100%，`time-weighted-band.js`/`prediction-band-coverage.js`/`external-model-test.js`/`parameter-precision.js`/`claims-ledger.js` 均达 100%，`deposit-structure.js` 66.67% → 97.64%；`npm test` 1025 pass / 0 fail / 2 skipped（1027 tests），`pytest validation -q` 342 passed；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/`、既有测试零改动；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R31-optimization.md`。

## R23（覆盖率门禁晋升准备，2026-12-25）

### 覆盖率门禁晋升准备（report-only → blocking，未强行改）

- 核对晋升条件（连续 10 次完整 CI 运行、0 次 `branches-hit-loss`）与 main 运行历史：未满足（新规则下最长连续干净 7 次，当前 0 次；main 门禁仍为 report-only，最近运行仍有 2 个 `new-unloaded-file` failure）；产出差距清单与可执行晋升步骤，晋升补丁保存在 `~/.capy/work/r23/promotion.patch`（未应用）；本轮只新增 `docs/archive/rounds/R23-optimization.md`，未改 `.github/workflows/coverage.yml`、`package.json`、`data/derived/coverage-baseline.json` 或既有测试；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R23-optimization.md`。

## R20（JS 测试补强，2026-12-25）

### `src/cli`、`src/model`、`src/experiment`、`src/registry` 与 `src/app/export.js` 测试补强（只新增测试，不改实现）

- 新增 20 个测试文件 147 项（`src/model` 8 个文件 68 项、`src/registry`/`src/experiment`/`src/app/export.js` 3 个文件 37 项、`src/cli` 9 个文件 42 项）；Node 20.19.0 `npm test` 1128 tests / 1126 pass / 0 fail / 2 skipped；overall 分支 88.12% → 89.65%，`src/model`、`src/registry`、`src/experiment` 分支均达 100%，`src/cli` 97.15%；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试零改动；应用 6.2.1 / 验证程序 1.8.0（合并时 main）不变。详见 `docs/archive/rounds/R20-optimization.md`。

## R13（可复现基础设施与 CI 门禁，2026-12-25）

### 可复现基础设施与 CI 门禁（应用版本保持 6.2.1；验证程序 1.8.0（R10 合并后保持）；不改 JS 应用/科学核心）

- **CI 环境固定**：`python-reproduce.yml` 固定 `runs-on: ubuntu-24.04`、精确 pin Python `3.12.7`，安装 `validation/requirements-lock.txt`，执行 `pip check`、`check_requirements_lock.py --check-installed` 与 `pip freeze`，`timeout-minutes: 20`；`validate-python.yml` 因 `macos-14` runner 不可用且 Linux x86_64 与 macOS arm64 存在 1-ulp/优化器收敛差异（4 项既有测试失败），按 Captain 回退方案恢复为 R13 之前的 `ubuntu-latest` + Python `"3.12"` + `validation/requirements.txt`；lock 文件与检查脚本保留供本地/文档使用。
- **lock 一致性**：新增 `validation/tools/check_requirements_lock.py`（纯标准库；lock 必须精确 `name==version`、覆盖全部 requirements 且满足 ranges、无多余/重复；`--check-installed` 校验已安装版本）。
- **`paper_number_check` 自检**：新增 `--self-check`（仓库侧 thresholds / archive layout / paper hygiene，不依赖 R07 证据包）；`validate-python.yml` 回退后未接入该步骤，保留为本地/后续 CI 入口；完整 `--root <证据包>` 仍通过。
- **provenance**：`check-reproducible-build.js` 新增 `--out` 写 `ecolab.reproducible-build` JSON（180 文件、core 73 / web 107、aggregate SHA-256 `396bde9b…`）；`audit-release.js` 新增 `--provenance-out`（默认 `dist/release-provenance.json`）写 `ecolab.release-provenance` JSON（manifest SHA-256 `396bde9b…`、scientific `0d246a8d…`、Markdown 93）；两者拒绝写入 `dist/core`/`dist/web`；`deploy-pages.yml` 显式运行 `check:reproducible -- --out dist/reproducible-build.json` 并上传 `release-provenance` artifact；`coverage.yml` 保存 `coverage-gate.log` artifact、记录 `npm -v`、`timeout-minutes: 45`。
- **`run_r07.sh` provenance**：`config.json` 新增 `python_implementation`、`pytest`、`platform`、`machine`、`git_commit`、`git_dirty`、`missing_inputs`、`launcher_sha256`；`EXTRA_CONFIG_JSON` 只追加不覆盖；补全输入清单（`MODEL_INPUTS` 五文件 + `r06_validation.py`/`r06_real_data.py`/Foerster CSV）；结构化记录 `refit_seed=20261240`、`boot_seed=20261231`、`B=19/99`、`stress_problems=240`。
- **覆盖率门禁加固**：`scripts/coverage-gate.js` 修复 `parseLcov` 的 `end_of_record` 永不匹配（重复记录双向 max 合并）；`normalize`/`directoryOf` 支持 `./` 与绝对路径；参数校验；`--tests-report` 缺失/不可解析退出 2；`--report-only` 与写基线互斥；`--allow-loss` 保留 `expectedTests`、`unloadedFiles` 只缩不增、拒绝 `tests < expectedTests`、损失上限计入目录损失、拒绝零损失；`--update` 保留 `expectedTests`/`lossAllowances`、拒绝未完成/缩水；`--update-tests` 拒绝下调（需 `--allow-lower-tests --reason` 并记录 `testCountAllowances`）；`stale-unloaded-allowlist` 警告；未完成运行跳过 `zero-coverage-file`/`new-unloaded-file`。R14 §二 F 剩余 5 项：`parseLcov` 去重键归一化（含 `././` 与绝对路径）、输入文件目录/不可读/坏 JSON 退出 2、`--update` 校验 `jitter`/`margin`、`parseTestSummary` 要求 `fail`/`cancelled`、`isMain` realpath（符号链接调用）。复核补充：baseline 非 JSON 对象退出 2、`floorFor` 对缺失 `overall` 不崩溃、写基线失败退出 2、baseline `jitter`/`margin` 为 null 或负数时 `--update` 拒绝。
- **跨平台 Tobit 边界修复**：`validation/models/two_stage_regoes.py` 的 `tobit_slope` 在 `np.linalg.inv` 给出非有限/非正 `vb` 时回退 `np.linalg.pinv` 并重算 `vb`，修复 Linux x86_64 与 macOS arm64 上 `tobit_singular` 状态不一致；新增 `validation/tests/test_r13_tobit_boundary.py` 2 项回归；R19 测试未改。
- **测试**：新增 `scripts/tests/r13-gate-hardening.test.js` 11 项、`validation/tests/test_r13_repro_infra.py` 7 项、`validation/tests/test_r13_tobit_boundary.py` 2 项；既有测试零改动；Node 981 → **992 tests**（990 pass + 2 skipped），Python 253 → **351 passed**（含 R09 新增 8 项、R10 新增 29 项、R19 新增 52 项、R13 新增 9 项）。
- **文档/版本**：新增 `docs/archive/rounds/R13-optimization.md`；`docs/INDEX.md` 加 R13 并补 R19 行（80 份顶层文档，编号 1–78 顺延）、`docs/changelog.md` 加 R13 条目；`docs/reproducibility-design.md` §5/§6、`docs/deployment.md` 中英文更新；`docs/maintenance.md`、`docs/coverage-report.md`、`validation/research_replication/README.md` 由 R12 统一同步；`SOURCE-README.md`、`validation/README.md` 已由 R10 更新，R12 后续按 R13 计数再同步；验证程序保持 `1.8.0`（R10），应用 6.2.1 与发布哈希不变。
- **验证**：Node 20.19.0 `npm test` 990 passed + 2 skipped（992 tests）；Python `pytest validation -q` 351 passed；`paper_number_check.py --self-check` 与 `--root <R07 报告证据包>` 通过；`check:version`、`check:syntax`（226 个 JS 文件）、`audit:release`（Markdown 93；scientific `0d246a8d…` 不变）、`check:reproducible`（180 文件，aggregate `396bde9b…`）通过；`dist/core`/`dist/web` SHA-256 清单与改动前逐字节相同；CI 首次 `ubuntu-latest` 无 Python 3.12.7 构建；`ubuntu-24.04` 上 `reproduce`/`coverage` 通过、`pytest` 4 项跨平台数值差异失败；`macos-14` runner 不可用，已按 Captain 回退方案将 `validate-python.yml` 恢复为 R13 之前的 `ubuntu-latest` + Python `"3.12"` + `validation/requirements.txt`，`python-reproduce.yml` 保持 `ubuntu-24.04`。详见 `docs/archive/rounds/R13-optimization.md` §八。

## R19（Python 引擎属性与模糊测试，2026-12-25）

### 只新增测试（应用版本保持 6.2.1；验证程序保持 1.8.0（R10 合并后；R19 分支基于 R09 合并后 main，文档中的 1.7.0 为当时口径）；不改实现）

- **Python 属性/模糊测试**：新增 `validation/tests/test_r19_engine_fuzz.py`（29 项，`two_stage_regoes.py`）与 `validation/tests/test_r19_models_fuzz.py`（23 项，`profile.py`、`observation.py`、`regoes_logistic.py`、`growth_curves.py`、`curve_meta.py`、`registry.py`），共 **52 项**；固定种子随机循环与不变量断言；无新依赖。
- **发现的缺陷（只记录不修）**：在 main 上确认 75 项缺陷/输入校验缺口（A 组 12 项由 R10 修复；B 组 63 项记录在 `docs/archive/rounds/R19-optimization.md` §四）。
- **测试结果**：新增 52 项单跑 52 passed；全量 `pytest validation -q` 313 passed（R19 分支基线 261 + 52）；Node 20.19.0 `npm test` 979 passed + 2 skipped（981 tests，本轮不改 JS）。
- **文档**：新增 `docs/archive/rounds/R19-optimization.md`；`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 未改（由 R11、R12 统一同步）。

## R10（验证程序 1.8.0，2026-12-25）

### 算法与数值稳健性（应用版本保持 6.2.1；JS 应用/科学核心零改动）

- **端点求根稳健性**：`_Profile.eval` 在热启动失败后从 `z_best`/盒中点重试并记录 `retries`/`retry_successes`；`_fit_success` 接受 `optimality ≤ 1e-6`；`_find_endpoint` 失败点按 0.5 倍步长重试、仍失败返回最后一个可信 `inside` 点并记录 `fit_failed=True`（不再返回 `inf`），加入失败停滞上限（8 次失败循环 / 200 次迭代 / 最小步长）修复无限逼近；非单调 profile 用自适应子网格细化定位第一交点；`brentq` 失败回退方向正确的 `_bisect_crossing`；兼容最小 fake profile。
- **Raue 2009 诊断（opt-in）**：`analyze(..., diagnostics=True)` 与 CLI `--diagnostics` 新增 `profile_diagnostics`、`identifiability`、`convergence_diagnostics`；逐参数分类 `identified`/`practical_non_identifiable`/`structural_non_identifiable`/`boundary_constrained`/`fit_failed`/`exact_fit`/`not_assessed`，含开侧、单调性、网格形状、不对称度、评估/重试/失败计数、多起点聚类与 KKT 残差；默认 `diagnostics=False` 不写新键，既有键值不变。
- **数值稳定性守卫**：`_trigamma_inverse` 大 x 渐近；`_pooled_scale` 过滤非有限/非正方差；`fit_f_dist` 退化回退；`_winsorized_moments` 小 `df2` 钳制；`_safe_scale_and_fstat` 防溢出；`fit_f_dist_robustly` 非有限矩估计回退；`_heterogeneity` 极端权重/溢出守卫；`_fit_weights` 极端权重尺度归一化；`_is_exact_fit` 尺度不变精确拟合判定；`weights()` 极端方差归一化；`profile.py` 的 `latent_fractions_at` 饱和极限替代 NaN；`_algebraic_starts` 提升不变量（同值只算一次）。
- **真实缺陷修复**：权重整体尺度 `w=1e-6`（均匀方差 `1e12`）不再在 `nfev=1` 误停；均匀方差 `1e300` 不再误判 `EXACT_FIT`；`adaptive` 在均匀方差 `1e300` 不再产生 NaN 权重；`fit_f_dist_robustly` 在 `var=geomspace(1e-300,1e300,10)` 不再抛 `ValueError`/静默 NaN。
- **测试强度**：新增 `validation/tests/test_r10_optimization.py` 29 项（只新增，不改既有测试），覆盖端点失败/非单调/重试、Raue 分类、诊断 opt-in 与严格 JSON、数值守卫、权重尺度不变性与极端方差。Python 基线 261（R09 后）→ **290 passed**。
- **文档**：新增 `docs/archive/rounds/R10-optimization.md`；`docs/INDEX.md` 加 R10 并重排编号（78 份顶层文档含索引）；`docs/limitations.md` 补诊断有限盒/F 阈值/边界参数/OD 命名差异与数值守卫边界；`SOURCE-README.md`、`validation/README.md` 同步。
- **版本**：`validation/__init__.py` `__version__` 1.6.0 → 1.8.0（R09 为 1.7.0；R09 已合并，R10 rebase 到新 main）；应用版本保持 6.2.1，JS 科学核心/模型/示例/发布哈希零改动。
- **验证**：Node 20.19.0 `npm test` 全绿（979 passed + 2 skipped）；Python `pytest validation -q` 290 passed；`paper_number_check.py --root <R07 报告证据包>` 通过；CLI 五方法 JSON 与改动前逐字节相同；`r10_bench.py --compare` 对 r02/Foerster 各五方法指纹全部 `exact=True`。详见 `docs/archive/rounds/R10-optimization.md`。

## R09（验证程序 1.7.0，2026-12-25）

### 统计覆盖率提升：Tobit 一阶段可选 HC3 profile 区间校准（应用版本保持 6.2.1；默认路径/论文数值不变）

- **可选 HC3 profile 区间**：`validation/models/two_stage_regoes.py` 的 `analyze(..., hc3_intervals=True)` / `_analyze_groups(..., hc3_intervals=True)` 新增 `hc3_profile_intervals` 与 `hc3_thresholds`：逐参数 `q_j = max(1, HC3 factor)`（非有限因子用 `1e9`），阈值 `0.5·n·log1p(q_j·F(1,n−4;0.95)/(n−4))`，端点用现有 `_Profile` 缓存 + `_find_endpoint`；默认 `hc3_intervals=False` 不新增键、输出逐字节不变；CLI 新增可选 `--hc3-intervals`。
- **覆盖率证据**：Tobit LOD 基线 800 数据集（seed 20261226，20 重复，adaptive-eb）F 覆盖 0.8969/0.8781/0.8453/0.8438/0.8406（总体 0.8609）→ 可选 HC3 0.9812/0.9688/0.9453/0.9500/0.9500（总体 0.9591）；联合 F 0.6312 → 联合 HC3 0.8600；独立块 IDs 100–199（R07 报告证据）F 0.9113/0.8981/0.8538/0.8203/0.8244 → HC3 0.9847/0.9719/0.9562/0.9400/0.9219。宽度代价：HC3 宽度因子中位数 3.70/2.48/2.20/1.83/1.60（m=5..40），均值受极端 q 影响大；HC3 仅 opt-in，不替换默认 F 区间。
- **复现能力**：`validation/research_replication/r07_tobit_lod.py` 恢复 `--replicate-start`、`--methods`、`--include-hc3`；默认 20 重复输出字段/JSON 与 R07 基线一致；`--include-hc3` 输出 HC3/HC3+mHK/Bonferroni/Scheffé 覆盖、联合覆盖、宽度因子与逐参数 `covered_*`/`F_*`/`hc3_q_*`。
- **测试**：新增 `validation/tests/test_r09_optimization.py` 8 项（只新增，不改既有测试）；Python 基线 253 → **261 passed**。
- **文档/版本**：新增 `docs/archive/rounds/R09-optimization.md`；`docs/INDEX.md` 加 R09（77 份顶层文档，编号 1–75 修正重复 24/缺 25）、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` 同步；`validation/__init__.py` `1.6.0 → 1.7.0`；应用 6.2.1 与发布哈希不变。
- **验证**：Node 20.19.0 `npm test` 979 passed + 2 skipped；Python `pytest validation -q` 261 passed；`paper_number_check.py --root <R07 报告证据包>` 通过；CLI 五方法 JSON 与改动前逐字节相同。详见 `docs/archive/rounds/R09-optimization.md`。

## R08（验证程序 1.6.0，2026-12-25）

### 验证程序与复现基础设施强度优化（应用版本保持 6.2.1；JS 应用/科学核心零改动）

- **数值/统计脚本修正**：`r05_validation.py` 的 `fcrit` 由 `F(1, m−4)` 改为 `F(1, n_groups−4)=F(1,17)`，DL 分母改为回归式 `Σ a_i(1−h_ii)`，`fit is None` 分支按 4 参数写行；`r07_wild_hc2_diagnostic.py` 的 Mammen 乘子由 `r=√2`（方差 0.25）改为 `r=√5`（方差 1），抽出 `two_point_multiplier` 并新增 `--out`；`r07_evidence.py` 新增正确键 `n_improved_gt_1e-6`（保留旧键兼容）、边界/scenario 常量替代硬编码、`profile_intervals` 状态保护、`fit_failed` 分支补 `__all__` 行；`r07_box_relaxation.py` 用 `_box` context manager 保存/恢复模块全局 `L/H`；`r07_tobit_lod.py` 导入 `L/H` 替代硬编码；`r07_tobit.py` 修正单位 docstring；清理 8 个验证脚本的未使用导入。
- **API 边界**：`tobit_slope` 增加输入校验（`n≥3`、至少 2 个不同时间点、有限 `t/y/lod`、`censored` 长度与 0/1 标志）；非法输入抛明确 `ValueError`，合法输入与默认 `stage_one` 路径数值不变。
- **测试强度**：新增 `validation/tests/test_r08_optimization.py` 20 项（只新增，不改既有测试），覆盖 `tobit_slope` 边界/OLS/显式 lod/整数标志、exact fit 严格 `EXACT_FIT`、触界端点、`fit_f_dist_robustly` 边界、`stage_one` 非法输入、`model_jac` 在 `c=0` 的有限差分一致性、R05 `fcrit`/DL 分母、Mammen 矩、box patch 恢复、`simulate_lod` 与 R06 lod 截断一致性、`r07_evidence` 常量/键/失败分支、`paper_number_check` mHK 独立参考、lock 文件与 launcher 种子元数据。Python 基线 233 → **253 passed**。
- **可复现基础设施**：新增 `validation/requirements-lock.txt`（Python 3.12.7 基线：numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）；`run_r07.sh` 的 box-relaxation config 记录 `simulation_seed=20261226` 与 `stress_seed=20261229`，补 `real-r06` 与 `wild-hc2-diagnostic` 步骤；`paper_number_check.py` 的 mHK 检查改为独立数值参考，新增 `box_constrained` 触发清单与归档布局检查，兼容新旧 refit 键。
- **构建/代码质量**：`package.json` 的 `check:syntax` 改为 `scripts/check-syntax.js`，覆盖 `bin/`、`src/`、`scripts/` 全部 225 个 JS 文件（原手工列表 65 个，漏掉 `two-stage-ui.js` 等）。
- **文档准确性**：新增 `docs/archive/rounds/R08-optimization.md`；`docs/INDEX.md` 补 `analysis-plan.md`、`deviations.md` 并修正计数（76 份顶层文档含索引）；`docs/archive/rounds/R05-optimization.md` 文首加 R08 勘误；`docs/R07-optimization.md` 补当前基线注记、环境说明、matplotlib 可选依赖与 Foerster 数据集 README 勘误说明（不改 v1 文件与校验和）；`validation/README.md` 更新测试计数、Python 版本、`results/` 历史快照说明与 lock 文件说明；`SOURCE-README.md` 更新到 R08。
- **版本**：`validation/__init__.py` `__version__` 1.5.0 → 1.6.0；应用版本保持 6.2.1，JS 科学核心/模型/示例/发布哈希零改动。
- **验证**：Node 20.19.0 `npm test` 全绿（979 passed + 2 skipped；重负载下 `release.test.js` 单独重跑 27 passed）；Python `pytest validation -q` 253 passed；`paper_number_check.py --root <R07 报告证据包>` 通过；CLI 五方法 JSON 与改动前逐字节相同。详见 `docs/archive/rounds/R08-optimization.md`。

## 仓库同步与稿件更新（2026-12-23）

- 将本地已完成的 R07 验证提交移植到 GitHub 最新 `main`，保留远端 CI、依赖声明和 OD 观测层修正。
- 添加作者为 Kengo Kubota 的英文论文 PDF、Typst 源码和图像；三种语言的 README 均链接到论文。
- 合并后使用 Node.js 20.19.0 运行 JavaScript 全套：979 passed，0 failed，2 skipped（公开仓库未包含原始 Figshare 工作簿）；Python 全套：233 passed。
- Node.js 26.4.0 的单独诊断有三个浮点数值工件字节一致性检查失败。对应检查在 Node.js 20.19.0 下通过；见检查归档中的 runtime compatibility 日志。

## 审稿修订（2026-12-22，应用 6.2.1 / 验证程序 1.5.0）

- **测试**：Python 最终批次 229 项（修订前 227 项，新增 2 项回归测试：`test_negative_observed_od_is_rejected` 与 `test_exact_fit_has_a_separate_status_and_serialises`）；Node 988 项。`SOURCE-README.md` 与 R07 文档中的 217 项为 R07 当时口径，已过期；pytest 8.4.2 是预同步基线检查环境（2026-12-22 审稿修订时；`inspection/evidence/baseline-state.md` 第 6 行；`acceptance-ledger` L01/L04）的记录，最终 R07 证据包与 R08 基线为 pytest 7.4.4（`inspection/README-REPORT.md` 第 15 行；`validation/requirements-lock.txt`）。
- **修复**：Tobit 模式下 `limitations` 文本按删失分支生成；SSE 为零的精确拟合单独标为 `EXACT_FIT` 并可序列化；两阶段页面健康检查改为 `EcoLab 6.2.1 local service connected` 并同步服务端与 `http_check.py`；Python OD 观测层与 JS 统一为拒绝负观测值，并将 `scaleOd_lower_limit` 分支基线改为 `max(0, mean_y − minimum_scale_od·mean_x)`；新增 `validation/paper_number_check.py`。
- **文档**：`SOURCE-README.md` 测试计数与 pytest 版本更新；`docs/R03-local-research.md` 方法数更新为五种并记录专项测试 35 项。

## R07（验证程序 1.5.0，2026-12-21）

### 强度优化与交付整理（应用版本保持 6.2.1）

- **文档卫生**：删除过期 `README-包说明.md`；`SOURCE-README.md` 为唯一包说明；新增 `docs/INDEX.md`（71 份文档按新人→使用者→验证者→维护者，标注历史记录）；`expanded_coverage` v1–v4 移入 `validation/research_replication/archive/`（v5 留原位，`archive/README.md`，结果文件未删，测试导入路径同步）。
- **证据呈现修正**：新增 `r07_evidence.py`（B1 发现并修正 R06 `r06_validation.py merge()` 阈值自由度 bug（误用 `F(1,m−4)`；m=5 的 1.000 是 `F(1,1)=161.45` 而非 `F(1,17)=4.451`），重算修正覆盖（adaptive-eb 非 lod F 0.942–0.951，见 `results/r07_r06_coverage_corrected.csv`），并给出实际轮廓区间宽度/参数盒占比/端点碰盒比例（seed 20261226，5 重复/单元，5 方法；m=5 宽度仅略大于 m=40））；B2 机制复分析（ψmin 相对 RMSE 由 −0.4/−0.6 浅真值、20.9% 的 −20 边界全局解与相对尺度造成；κ m=40 反升由 κ=0.5 平坦脊少数解驱动，17 个极端解 100–200 随机起点复拟合 SSE 改进约 1.02e-12）；B3 将“100% 落在区间内”改述为“点估计复现度”，同步 `REPORT.md`/`docs/archive/rounds/R06-optimization.md`/`docs/R03-local-research.md`；B4 在 `docs/limitations.md` 与 `docs/R07-optimization.md` 新增验证范围声明（真实 time-kill 仅 Foerster 2016，淋病奈瑟菌 23 文件 9 药；大肠杆菌 time-kill 真实验证未完成，仅模拟支持）。
- **参数盒越界处理**：`analyze` 在最优解贴盒时新增 `box_constrained: {参数: 'lower'|'upper'}`（自然尺度，无约束时不加键，默认 CLI 五方法输出与 R06 逐字节一致）；CLI stderr 与两阶段 UI 摘要表提示“估计值受参数盒限制，区间可能偏窄/偏宽”；Foerster 23 文件中恰好 19_3 CX（zMIC lower）与 19_3 Gen（psiMin lower）触发，其余 21 个不触发；放宽盒实验（`r07_box_relaxation.py`）显示优化器失败率 0→5%、耗时 2×、覆盖率不变但边界解相对 RMSE 爆炸、19_3 Gen 跑到 −500，**不建议改默认盒**。
- **可选 Tobit 一阶段**：新增 `tobit_slope`、`stage_one(..., censoring='tobit')`、`analyze(..., censoring='tobit')` 与 CLI `--censoring`；默认 `ols` 路径逐字节不变。246 组与 R `censReg` 斜率最大绝对差 1.25e-7、SE 最大相对差 1.26e-7；3 个无有限 MLE 组（19_3 Gen 2.5、19_3 Spec 50、22_3 CIP 0.15625）默认可操作报错、`on_unbounded='drop'` 可剔除（并更正 R06 报告对 3 个 unbounded 组的误识别）；lod 模拟（20 重复）adaptive-eb F 覆盖 0.213（R06 朴素截断 m=8–40 有效格；R06 原表 0.373 含 m=5 仅 2.08% 有效的 1.000 假象，勘误见 `docs/R07-optimization.md`）→0.84–0.90，m=5 有效率 2.08%→100%（平均丢弃 8.6 组；m=8–40 原本即 100%），但仍低于 0.95，不宣称达标。
- **wild bootstrap 评估**：原型（m∈{12,40}、tau/contam、B=19、10 重复、320 数据集）逐参数校准联合覆盖 0.74–0.83→0.48–0.64，max 统计量校准 2 改善/1 持平/1 变差，本次实跑成本 1.16–1.20×（单起点热启动，运行时间依赖执行环境）；无稳定改善，不落地代码。
- **PDfunction 额外数据**：核对 Figure4 等；`22_3_2015_WT_CX1.txt` 与 v1 `19_3_2015_WT_CX.txt` 逐字节相同；`22_3_2015_WT_CX2.txt` 是唯一未收录 Figure4 独立重复（96 行/12 浓度，拟合落到 ψmin 下界），不并入 v1、不改校验和；GPL-3.0 数据与 MIT 代码分开标注与分发。
- **测试**：新增 `validation/tests/test_r07_optimization.py`（9 项，R07 当时口径）；Python 217 项、Node 988 项全绿；`check:version`、`audit:data`、`check:syntax`、`build:web` 通过。后续审稿修订新增 2 项，最终批次 229 项，见文首“审稿修订”。详见 `docs/R07-optimization.md`。

## R06（验证程序 1.4.0，2026-12-20）

### 两阶段引擎：同行专家视角的再优化（不新增功能）

- **代数（变量投影）起点**：`_algebraic_starts` 利用 Regoes 曲线在固定 `(κ, zMIC, ρ=−ψmin/ψmax)` 时对 `ψmax` 线性，闭式求解并给出 8 个起点；`_full_starts` 生产起点 18 → 26。240 个随机问题（参考 = 47 Sobol + 代数起点）：>1% SSE 失败率 `prod_r05` 2.08% → `prod_r06` **0%**，>1e-6 4.17% → 0.83%；平均 171 → 232 ms。`zMIC` 下界 `0.001 → 0.0001 mg/L`，覆盖头孢克肟/头孢曲松等低 zMIC 真实数据。
- **同时区间**：`familywise_profile_intervals`（Scheffé `4·F(4,n−4)`、Bonferroni `F(1,n−4;0.9875)`）与 `familywise_thresholds`；四个边际 95% 区间的联合覆盖在 R05 数据中仅 0.90（m=40 时 0.82），Scheffé/Bonferroni 校正后联合覆盖 0.99/0.97。
- **一阶段诊断**：`stage_one` 新增 `lag1_autocorrelation`、`durbin_watson`、`curvature_t/p`、`hc3_variance/hc3_ratio`、`repeated_minimum/minimum_count`；`analyze` 新增 `stage_one_diagnostics`、`diagnostics.variance_trend`、`inference.leverage`、`inference.studentized_residuals`。
- **修正**：`influence.flagged[].group` 填真实组名；AIC/BIC 使用完整高斯剖面似然（含 `Σ log v_i`，`k=5`），新增 `log_likelihood` 与 AICc；DL τ² 分母改为回归形式 `Σ a_i(1−h_ii)`（metafor 5.2.1 对照 27 例最大相对差 6e-14，旧式最大偏低 29%）；`profile_f_statistics` 增加真值起点；`fit_f_dist_robustly` 非有限位置修正；零方差轨迹（全部贴检出限）给出可操作错误信息。
- **命名纠正**：`hksj_factor` 实为带杠杆校正的 modified HK 因子（Röver et al. 2015）；新增同值别名 `mhk_factor` 与 `hksj_factor_note`。metafor `test="knha"` 的原始 HK 在固定权重下等于模型内 F 区间（R 对照 2e-16）。
- **真实数据**：新增 `validation/datasets/foerster-2016-timekill-v1/`（23 个原始文件、2 056 观测、130 个左删失，`sunnivas/PDfunction`，GPL-3.0）与 `r06_real_data.py`：Python Tobit 斜率与 R `censReg` 逐组一致（246 组，最大绝对差 1.3e-7）；引擎 OLS 复现 20 个已发表可识别参数行（最大相对差 3.7%，为发表值舍入）；忽略删失使 10/23 个实验至少一个参数变化 >10%。
- **模拟**：`r06_validation.py`（21 600 数据集，9 种结构：design/hetero/hetero+/outlier/tau/ar1/lod/contam/trend；生产起点与默认种子）与 `r06_optimizer_stress.py`；`research-audit/check_metafor_dl.R`、`check_foerster_censreg.R`；新增 `test_r06_optimization.py`（25 项）。界面新增同时区间、一阶段诊断与方差趋势行。详见 `docs/archive/rounds/R06-optimization.md`。

## R05（验证程序 1.3.0，2026-12-20）

### 两阶段引擎强度优化（不新增功能）

- **守卫式稳健经验贝叶斯**：`validation/models/two_stage_regoes.py` 新增 `fit_f_dist_robustly`（limma 4.0.1 `fitFDistRobustly` 的 Python 移植，Phipson et al. 2016）；`adaptive-eb` 仅在至少一组 `prob_outlier ≥ 0.5` 时采用逐组 `df2.shrunk` 的稳健收缩，否则退化为 R04 的 Smyth 超参数。与 limma 对照最大相对差 ≤7.3e-8。输出新增 `robust_eb`、`prior_df_group`、`outlier_probability`。
- **HKSJ 灵敏度区间与 HC3 诊断**：新增 `_robust_factors`（参数级 HC3 因子 + 标量 HKSJ 因子）；`analyze` 输出 `robust_profile_intervals`（阈值 × `max(1, q_HK)`，永不窄于 F 区间）与 `inference.hc3_factors`/`hksj_factor`/`robust_standard_errors`。与 R `numDeriv` 手工计算相对差 ≤3.5e-9。
- **推断与诊断（加性字段）**：`inference`（协方差、标准误、相关、Jacobian 秩/条件数、KKT 违背量）、`diagnostics`（加权 R²、AIC/BIC、纯误差失拟、留一影响、有效样本量、权重比）、`heterogeneity`（Q、I²、τ² DL/REML）。
- **全局优化**：16 个 scrambled-Sobol 起点 + 中点；240 个随机问题的压力测试中，>1% SSE 失败率由 4 随机起点的 5.0% 降到 1.7%。
- **轮廓区间**：延续法 + Brent 求根（保留 9 点网格与 `grid_compatible`）；同一缓存同时给出 F 与 HKSJ 阈值端点。
- **生产对齐模拟**：新增 `validation/research_replication/r05_validation.py`（8 000 数据集）与 `r05_optimizer_stress.py`；`fit_two_stage`/`profile_f_statistics` 公共入口消除模拟与生产漂移。
- **外部对照**：drc 4.0.0 `LL.4` 点估计（≤3.3e-5）、limma 4.0.1 稳健 EB、R `numDeriv` HC3/HKSJ；R `nls`/`profile.nls` 对照沿用。
- **界面**：`two-stage.html`/`two-stage-ui.js` 增加推断与诊断表、稳健区间、稳健 EB 状态；`validation/__init__.py` 1.2.0 → 1.3.0；新增 23 项 Python 测试。详见 `docs/archive/rounds/R05-optimization.md`。

## R04（验证程序 1.2.0，2026-12-20）

### 两阶段引擎大优化（不新增功能）

- **解析 Jacobian**：`validation/models/two_stage_regoes.py` 新增 `model_jac`，全模型与所有受限拟合改用解析导数（与有限差分相对误差 2–5e-10）；OLS / WLS / fixed / adaptive 与 6.2.1 交付结果最大绝对差 ≤4.3e-9。
- **`adaptive-eb` 升级为 limma 风格经验贝叶斯**（Smyth 2004 `squeezeVar`/`fitFDist`）：对 `s_i^2 = v_i·Sxx_i` 用 `log s_i^2` 的 digamma/trigamma 矩估计先验尺度 `s0^2` 与先验自由度 `d0`，后验方差 `(df_i s_i^2 + d0 s0^2)/(df_i + d0)` 按 `Sxx_i` 缩放为权重；输出新增 `prior_df`、`prior_variance`。与开源 `pylimma` 的 `fit_f_dist`/`squeeze_var` 逐位一致。
- **轮廓区间端点**：在 9 点网格上用二分法细化 `ΔNLL = 阈值` 交点，输出 `profile_intervals`（`low`/`high`/边界标记/端点 `delta_nll`/`threshold`/`type`）；保留原 `profiles`、`grid_compatible`。与 R `profile.nls` 的 OLS 区间端点相对差 ≤2.4e-4。
- **界面**：摘要表显示 `先验自由度 d0`、`先验方差 s0²` 与四参数 `95% 轮廓区间`；状态文案改为“轮廓区间为条件近似（F 参考），非全局证书”。
- **测试**：新增 `validation/tests/test_r04_optimization.py`（14 项）；Python 测试 146 → 160。
- **验证研究 R03.5**（`expanded_coverage_v5.py`，种子 20261225）：6 真值 × m=5–40 × 4 噪声结构 × 150 重复 = 21 600 数据集，对照 R04 `adaptive-eb` 与 R03.1 公式；结果见 `docs/archive/rounds/R04-optimization.md`。
- 文档：`docs/archive/rounds/R04-optimization.md`（复审、文献、实施、验证）。

## R03.1（验证程序 1.1.0，2026-12-19）

### 两阶段模块：新增 `adaptive-eb`（经验贝叶斯收缩 WLS-F）

- 新方法 `adaptive-eb` 把第一阶段斜率方差向设计先验 `v0_i = ŝ²_pool/Sxx_i` 收缩，收缩强度由 χ² 离散度比 `Σ(2/df_i)/Σ(r_i−1)²` 估计，并按自由度逐组分配收缩权重。`validation/models/two_stage_regoes.py` 的 `METHODS`、CLI、HTTP 服务与界面下拉同步接入；第一阶段输出新增 `sxx` 与 `residual_variance` 两个加性字段。
- 扩大样本的覆盖率研究（`validation/research_replication/expanded_coverage.py`）：4 个真值情景 × 4 个样本量（m=5/8/12/20）× 2 种噪声结构（design / hetero）× 150 重复 = 4800 个数据集、115 200 行。`adaptive-eb` 的有限样本覆盖率在全部 8 个（噪声结构 × 样本量）单元为 0.960–0.969（均不低于名义 0.95），RMSE 在 8/8 单元低于 `adaptive`（降幅 0.6%–20.5%，均值约 12.8%），边界命中在 7/8 单元更少或持平；WLS_estimated 在 m=5 的覆盖率仅 0.872（design）/ 0.876（hetero），说明收缩修正确有必要。
- 扩大样本的参数恢复研究（`validation/research_replication/expanded_recovery.py`）：6 种设计（新增 very_narrow、wide、sparse m=5、dense m=20）× 3 档噪声（3%/10%/15%）× 400 重复 = 7200 次拟合，7200/7200 收敛、528 次边界。dense 与 wide 设计在 15% 噪声下 0 次边界，而 sparse 63 次、narrow 105 次、very_narrow 155 次——样本量（时间点数）比噪声水平更能决定 ψmin/κ 的可识别性。
- 新增确定性夹具 `r03_synthetic_wide.csv`（21 组 × 12 点）与 `r03_synthetic_large.csv`（30 组 × 8 点）。
- 验证程序版本 1.0.0 → 1.1.0；方案、验收与结果见 `docs/archive/rounds/R03.1-upgrade.md`。

## Unreleased

### Validation program: coverage calibration and a second independent fit

- Added a `coverage` stage to `validation/run_validation.py`. It calibrates the finite-sample reference for the 95% profile-likelihood interval on 3600 simulated datasets and then measures coverage out of sample on 3600 more with independent seeds (6 truth settings × 3 noise levels × 200 replicates, 8 curves × 44 time points each).
- Three thresholds are compared on the same validation data: the asymptotic `0.5·χ²₁(0.95) = 1.9207` used by the JavaScript implementation, the finite-sample `0.5·F(0.95; 1, n−p)`, and an in-sample moment-scaled threshold reported as a negative control. Asymptotic coverage is `0.9475` (Wilson `[0.942, 0.952]`) and finite-sample coverage is `0.9483` (`[0.943, 0.953]`); both bracket the nominal 0.95. The moment-scaled threshold is *not* recommended: its scale factor still swings between 0.97 and 1.01 across seed sets, so the sampling error it introduces is the same size as the bias it is meant to remove, and in this run it narrowed the interval and pushed coverage down to 0.945.
- Coverage is now counted with one-sided intervals handled correctly. A profile that is still below the threshold at a parameter bound is open on that side, and the interval is unbounded there rather than empty. Treating such a sample as a miss biases coverage downward and was a reporting error, not a property of the method.
- The report now shows the same validation seeds at 540 / 1080 / 1800 / 3600 datasets. A 540-dataset study has a standard error near 0.01, so a single point estimate of 0.94 cannot be distinguished from 0.95; the power analysis makes that explicit instead of leaving one under-powered number in the report.
- `identifiability` now fits the held-out development split (176 observations, 4 curves) independently, with no shared starting values, parameters or recorded JavaScript values. The previous report fitted only the 352 training observations, which tests in-sample fit rather than cross-curve replication.

### External dataset and cross-study validation

- Added `validation/datasets/figshare-ecoli-bw25113-defined-media-v1/`, a normalised BW25113 dataset derived from an independently published study (Aida & Ying, Figshare 31239436, licence unverified): up to twelve curves per medium across five chemically defined media, two of them held out. The provenance tool is `validation/tools/build_external_dataset.py`; the normalised artefact is committed so the validation program needs neither `openpyxl` nor network access.
- Mediums are admitted by *observed growth* (median 0.5 h → 24 h OD600 rise ≥ 0.3) rather than by replicate count. Several media in the source workbook carry dozens of curves that stay flat for 24 h; fitting those yields a small residual without demonstrating growth.
- Added a sixth validation stage, `external`, which refits the same latent model per medium, evaluates held-out curves with every training quantity frozen, and refits the development split independently.
- Result: fitting every curve on its own gives `0.011–0.027` OD macro RMSE in all five media, so the growth law itself is adequate. Pooled fitting fails only in the two media whose replicate curves start growing 2.5–3.5 h apart (`LE_c00115`, `LE_c00113`), where the pooled residual is `6–15x` the per-curve value. Pooling assumes one parameter vector per condition; when replicate onsets split into two batches that assumption does not hold.
- A lag parameter was implemented and tested as the obvious fix, and **rejected on evidence**: extending the model to `(psiMax, log10 N0, lambda)` leaves the pooled residual essentially unchanged (`0.104 -> 0.104`, `0.168 -> 0.168`). The lag is curve-specific, not condition-specific, so a single condition-level `lambda` conflicts with the data. The remaining fix would be a curve-level random onset, which changes parameter meaning and the replay contract and is out of scope here.
- `psiMax` ranges from `0.178` to `0.642` across the five media (median of per-curve medians `0.361`). The parameter is a medium-and-strain property, not a strain constant, so the single in-repository estimate must not be read as one.
- Added a `pooling` diagnostic per medium (onset spread, per-curve versus pooled residual, verdict). It distinguishes "wrong growth law" from "heterogeneous replicates", which are fixed in completely different ways.
- Added `validation/models/curve_meta.py`: per-curve fits with local standard errors, combined by DerSimonian–Laird random effects, plus the heterogeneity statistics `Q` and `I^2`. Added `validation/parameter_recovery/heterogeneity.py`, a simulation study that compares pooled and random-effects estimates against a known condition mean at three between-curve spreads.
- Added REML for `tau^2` and a Hartung-Knapp-Sidik-Jonkman interval as a second estimator, reported alongside DerSimonian–Laird. REML is damped and bounded by the observed spread of the curve-level estimates; without that guard it diverges on real data and returns a `tau` far larger than any difference between the curves.
- Measured improvement at the observed between-curve spread (`tau = 0.08`, condition mean `psiMax = 0.45`, four curves, **5000 replicates**): the pooled estimate is biased by `-0.125` (27.8% of the truth) with RMSE `0.1455`; the random-effects estimate is biased by `-0.0009` with RMSE `0.0397`, a **3.7x reduction in RMSE**. At `tau = 0` the two are equivalent (RMSE ratio `0.99`), so the gain is conditional on real heterogeneity rather than unconditional.
- Interval reliability is a separate axis. DerSimonian–Laird covers `0.858` at `tau = 0.08` and `0.818` at `tau = 0.16`; REML with HKSJ covers `0.953` and `0.936`. HKSJ is *not* made the default: its width depends on the per-curve standard errors being calibrated, and on the real data a single misfitted curve inflates them (dispersion `q ~ 0.2`), which would make the interval too narrow.
- Added a curve-count sweep at `tau = 0.08` (800 replicates per level): standard error falls as `1/sqrt(k)`, giving a `16.8%` reduction at six curves, `27.2%` at eight and `38.9%` at twelve relative to four. That separates the design lever from the estimator lever.
- The external dataset now uses up to twelve curves per medium instead of six (12 / 12 / 7 / 6 / 6; 1,733 observations instead of 1,163). `SW_c00003` standard error on `psiMax` falls from `0.017` to `0.011` and `SI_c00003` from `0.003` to `0.002`.

### Prediction-band coverage: marginal versus conditional, and the exchangeability boundary

Evidence tooling only. No analysis contract, application version or existing scientific result changes; the band radius and every quoted prediction are unchanged.

- `npm run benchmark:coverage` now reports two blocks with explicit `coverageSemantics`. `fixedRadiusScenarios` reproduce the previous six numbers bit for bit and are labelled `conditional_on_one_realised_radius`; the new `calibrationStudy` re-draws the calibration set every replicate and reports `marginal_over_calibration_and_future`. The report moves to `schemaVersion 2.0.0`.
- Corrected a reporting error rather than a calculation. The old Wilson interval was a valid interval for the conditional coverage of one realised radius, but it was read as the band's coverage. With 20 000 future trajectories its standard error is about `0.0028`, while conditional coverage itself has standard deviation `0.163` under `Beta(4,1)` — a factor of about 58. The marginal standard error must be taken across calibration draws, and is now reported alongside the pooled-pair interval with `standardErrorRatio` making the gap explicit.
- Verified the `Beta(q, n+1−q)` identity the previous report only asserted. Simulated conditional-coverage standard deviation at four calibration units is `0.1625` against the closed-form `0.1633`; at nineteen units it is `0.0519` against `0.0476`. `P(conditional ≤ 0.7308) = 0.285` under `Beta(4,1)`, so the previously quoted 73.08% is a normal draw, not evidence of under-coverage.
- Added curve-shape scenarios that are geometric perturbations of the fitted mean curve instead of constant offsets: a time shift pivots nothing and moves the curve along the time axis, and a slope change rescales time about the steepest point. Amplitudes come from a measured per-curve first-order decomposition of 312 real Cond00003 curves (`0.00671` OD offset, `0.460` h time shift, `0.119` relative steepness). Shape variation widens the radius (0.0141 to 0.0479) without breaking coverage under exchangeability; `futureScale` deliberately breaks exchangeability for the sensitivity scenarios.
- Added `npm run benchmark:marginal` (`scripts/benchmarks/conformal-marginal-coverage.js`) and `data/derived/conformal-marginal-coverage.json`: a repeated-calibration study on 312 real Cond00003 curves. Marginal coverage is `80.23%` / `90.18%` / `95.24%` at `80/90/95%`, all bracketing nominal. This is an implementation check by random splitting within one in-pool population under exchangeability, **not a coverage promise for a new batch**; the curves are DEVELOPMENT_ALREADY_VIEWED, not an untouched holdout.
- **New limitation.** The bundled twelve curves are exchangeable with themselves but not with the wider condition: the same radius covers `81.27%` of the remaining bundled curves and `21.19%` of the other 300 Cond00003 curves, while the population-sampled control reaches `80.23%`. The band therefore applies to future curves from the same batch. Label adjacency rises monotonically with assay distance (`0.00561` at distance 1 to `0.00733` at 32+), which is consistent with plate-by-plate reading but does not prove it; the source workbook carries no well or plate identifier.
- Corrected the calibration-unit table. At a 40% calibration split the training-curve requirement is `8 / 21 / 46` for `80 / 90 / 95%`, not `10 / 23 / 48`; the old table also contradicted its own sentence that 8 training curves give 4 calibration units. `requiredTrainingCurves()` now computes this instead of dividing.
- Added regression tests that assert mathematical identities rather than preferred outcomes: the order-statistic grid, the closed-form `Beta(q, n+1−q)` mean and standard deviation, and that the cluster-robust standard error exceeds the pooled-pair one. 19 library tests and 1 script smoke test.
- **Superseded claim.** The `6.2.0` entry below says the external test's 72.9% was "consistent with the 73.1% simulation". Both numbers are conditional coverages of one radius each, so their agreement carries no information about simulator accuracy, and neither is evidence of under-coverage. `docs/external-model-test.md` is corrected.

### Prediction-band coverage: the shortfall tracks selection, not sample size

- Added `npm run benchmark:round-transfer` (`scripts/benchmarks/conformal-round-transfer.js`) and `data/derived/conformal-round-transfer.json`. `Cond00007` is the only admitted condition present in more than one round, so it carries the cross-round test on committed data. Within-round coverage is `81.05%`; cross-round coverage is `50.98%`; a calibration pool split evenly across two rounds recovers `75.46%`. The direction is informative: a band from the most homogeneous round (radius `0.0403`) covers `27.8–29.8%` of the others, while a band from the most heterogeneous round (radius `0.1148`) covers `81.4–90.6%`.
- Added a selection comparison to `npm run benchmark:marginal`. The bundled twelve are a contiguous run of assay numbers; selecting twelve curves by stratification across the deviation ranking instead, with the same `4 + 4` split and the same nominal level, moves coverage of the other 287 curves from `20.7%` to `82.7%` while widening the radius from `0.0111` to `0.0627`. No new data, no engine change, no analysis-version change.
- Added a band-shape comparison. At the same nominal 80% the simultaneous radius is `0.0677` and the pointwise mean radius is `0.0167` (from `0.0021` at 4.5 h to `0.0574` at 11 h). The four-fold width difference is the cost of the whole-trajectory claim, not of the data; switching claims is a contract change and was not made.
- Measured a time-weighted simultaneous band: score `max_t |y_t - mean_t| / w_t` with a weight profile built from the fitted mean curve alone (normalised slope and normalised level above baseline, combined geometrically). At the same nominal level the mean band width falls from `0.1353` to `0.0843` (**38% narrower**) with simultaneous coverage unchanged (`80.7%`), and pointwise coverage becomes more uniform (`94.3-99.2%` instead of `88.3-99%`). A constant radius is therefore both too wide early and too narrow around 10.5 h. **Not implemented**: a shaped band is no longer a constant radius, so it changes the schema and the replay contract and would require an analysis-version bump.
- Recorded the mechanism in one place: the radius reads the heterogeneity of the calibration pool, not the number of curves. Three independent measurements agree — contiguous twelve `20.7%`, stratified twelve `82.7%`, and the round-transfer asymmetry above.
- A broader one-off analysis over 15 conditions and the Round02–07 workbooks gives the same picture (`80.92%` within-round, `58.87%` cross-round, `80.83%` mixed pool). It is **not** committed: the raw workbooks are gitignored. `docs/prediction-band-coverage.md` records the download commands and the six MD5 values so it can be reproduced.

### Cross-condition transfer: widening the dataset would make the shipped band worse

- Added `validation/datasets/figshare-cross-condition-panel-v1/`, built by the new `npm run data:build:panel` (`scripts/build-cross-condition-panel.js`): **24 defined media × 12 complete curves** from Figshare Round02, 288 curves and 12 672 observations on the same 44-point 0.5–22 h support used everywhere else. Rounds are held fixed so the condition axis varies alone — the axis the single-condition bundled data cannot supply. Conditions are sampled at an even stride across the identifier range rather than as a contiguous block, because a contiguous run of assay numbers is the selection defect the bundled subset already exhibits. Eligibility is decided on *complete* curves: 840 of the 2 640 Round02 series have a gap inside the window and are excluded rather than counted as labels.
- Added `npm run benchmark:cross-condition` (`scripts/benchmarks/conformal-cross-condition.js`) and `data/derived/conformal-cross-condition.json`. Same-condition calibration reaches `79.95%`; calibrating on one medium and testing another gives **`24.53%`**, and the same band would have to be widened **`4.63×`** to reach nominal. Both radii are essentially equal (`0.0235` vs `0.0237`), so the radius is computed correctly — the population it describes has changed.
- Pooling eight conditions recovers `75.38%` / `84.65%` / `88.40%` at `80/90/95%`: the right direction, short of nominal at every level. Sweeping the calibration count at a fixed 80% level with the same pool gives `74.98%` (k=4), `75.98%` (k=9) and `74.18%` (k=19) — flat. The gap is a mismatch between the score distribution and the target, not a shortage of calibration units.
- **This refutes the most intuitive remedy.** Expanding the bundled dataset from one medium to many would fit the shipped mean curve across media and calibrate against between-medium spread, which is the `75.38%` row — *worse* than the `79.95%` a single-medium user gets today. What a dataset should widen is the heterogeneity of the population it claims, not the number of populations it mixes.
- A single condition carries twelve curves, four of which fit the mean, so at most eight calibration units remain: the per-condition blocks can express the 80% level but not 90% or 95%. The report states this in `levelSupport` instead of silently dropping those levels.
- Fixed the instrumented coverage run. Under the default test-runner concurrency the full suite took 22 minutes, exhausted the host sandbox capability, and timed out three test files (the slowest instrumented subtest took 936 s). `test:coverage` now pins `--test-concurrency=8`; the full suite completes in 544 317 ms with 651/651 passing and reports line/branch/function coverage of `89.86% / 81.87% / 93.18%`.

### Disclosure, out-of-sample checks and test assurance (A-D)

- **A — text-only disclosure.** The Chinese and English `research.growth.predictionLimitation` strings now state that coverage holds only for future curves from the same batch and drops across rounds and media. The prediction-band panel gained a "Calibration source" line showing calibration-curve count, same-batch status and single-medium status, derived from existing unit ids and observation conditions with no schema change. Verified that i18n strings are absent from golden examples and from every frozen hash, so no example was regenerated. Changelog/README claims were rewritten from "first reached nominal on real data" to "random in-pool splitting under exchangeability, an implementation check, not a coverage promise for a new batch".
- **B1 — exact target and Monte-Carlo error.** `futureReplicates` default raised from 200 to 2 000. Reports now state the exact finite-sample target k/(n+1) (n=4 → 4/5 = 0.800; n=20 → 19/21 at 90% and 20/21 at 95%) and both pooled and conditional Monte-Carlo relative standard errors. The Wilson interval's z constant is now pinned by exact closed-form regression after mutation testing showed it was unconstrained.
- **B2 — 192 gap curves.** `gapCurveSensitivity` analyses the 192 Cond00003 curves with 40–43 points: their first-order shape coefficients versus the 312 complete curves, and coverage when scored on available points (complete 81.32%, gap 84.72%; in-pool, same-batch, DEVELOPMENT_ALREADY_VIEWED). All fields outside the new block are byte-identical to the previous report.
- **B3 — out-of-sample selection.** `npm run benchmark:selection-transfer` freezes the stratified rule on Round01 curves only and tests on pools never used for ranking. Stratified twelve: 82.5% in-pool, 51.0% on Round04 Cond00007, 0% on the Round02 panel; contiguous twelve: 20.6% / 5.3% / 0%. The in-pool gain of the selection heuristic does not transfer across batches.
- **B4/B5 — round-aware evaluation.** `npm run benchmark:round-aware` reports leave-one-round-out, Mondrian (round-conditional) and weighted (KDE importance ratio) conformal on Cond00007. Mondrian stays near nominal (88.9% / 82.4% / 81.2%); leave-one-round-out and weighted fall short on the largest round. The report states explicitly that two or three rounds cannot estimate a between-round variance component and claims no round random effect.
- **C — design only.** `docs/coverage-change-design.md` specifies the time-weighted band's schema, replay contract, analysis-version bump and golden-example impact, and the gated proposal for changing the bundled twelve. Neither is implemented; both remain a separate decision.
- **D — test assurance.** `docs/coverage-report.md` contains the 80-file per-file table, the four production files never loaded by tests with reasons, Top-20 uncovered branches by directory, proposed directory-level floors, a DOM-independent split plan, five mutation tests (5/5 caught after adding the Wilson regression), the new report-only CI coverage job verified on Node 20.19.0, and measured slow-test timings.

### XLSX import: `XLSX_INFLATE_UNAVAILABLE` is reachable again

- `readEntry` caught every error from the inflater and relabelled it `XLSX_CORRUPT`, so `XLSX_INFLATE_UNAVAILABLE` — documented in the 6.2.0 release notes as a stable rejection code and described in this changelog as the failure mode "rather than guessing" — could never reach the user. On a runtime without `DecompressionStream` the user saw "the workbook may be damaged or truncated" instead of "re-export the sheet as CSV", which is the wrong advice for a workbook that is perfectly intact.
- The catch now rethrows an error that already carries an `XLSX_` code and converts only genuine decompression failures, so damage still reports `XLSX_CORRUPT` with the entry name. Import layer only: no analysis, schema, golden-example or version change, and the replay SHA-256 is unchanged.

## 6.2.1 — 2026-12-02

Application `6.2.1`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`. Release notes: [6.2.1](./release-notes-6.2.1.md).

### Independent Python validation program

- Added `validation/`, a NumPy/SciPy re-implementation of the scientific core built from the equations rather than from the JavaScript source, with deliberately different optimizers (multi-start L-BFGS-B against the browser's differential evolution plus Nelder–Mead). It covers numerical benchmarks, profile-likelihood checks, simulated parameter recovery and D-optimal experimental design, and compares every result against the JavaScript implementation.
- Cross-language agreement is tighter than the pass/fail tolerances: analytic versus DOP853 integration `1.5e-12` log10 units; Python trajectory versus the JavaScript CLI trajectory `4.4e-15` log10 units with a growth-rate difference of exactly zero; independent fit versus the recorded JavaScript values `6.5e-7` relative on `psiMax` and `log10 N0`.
- The program reproduces the profile-endpoint interpolation trap in a second language: the five-point grid reports `psiMax` as `±0.35%` while root refinement gives `±3.7%`, and synthetic coverage moves from `5/24` to `22/24`.
- Real residuals show lag-1 autocorrelation `0.78` and Durbin–Watson `0.39`, so IID profile intervals are optimistic; the report states this instead of presenting the intervals as coverage guarantees.
- A separate workflow, `.github/workflows/validate-python.yml`, runs the pytest suite and the four validation stages on changes to `validation/`, `data/` and `src/model/` or `src/analysis/`.

### Repository scope

- The repository contains the application, its versioned data, its documentation and the validation program.

### Versioned examples and replay

- The current example is `data/examples/ecolab-stage6-research-6.2.1.{json,md}`, regenerated with the `precision` preset. The `6.2.0` pair is byte-frozen (`4648e4ce…`, `833a0816…`) and added to the hash-checked historical set alongside `5.0.0`, `6.0.0` and `6.1.0`.
- Replay now requires application `6.2.1` and analysis `2.2.0` exactly. Packages produced by `6.2.0` are inspect-only under this build and are refused with `UNSUPPORTED_SOFTWARE_VERSION`, consistent with the existing exact-replay rule.

## 6.2.0 — 2026-11-26

Application `6.2.0`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`. Release notes: [6.2.0](./release-notes-6.2.0.md) and [analysis 2.2.0](./release-notes-analysis-2.2.0.md).

### Import and provenance

- Research Workspace import now accepts Excel workbooks (`.xlsx`) in addition to normalized JSON and CSV. `src/app/research/xlsx-import.js` reads the ZIP container and the first worksheet with no third-party dependency, converts it to CSV text, and hands that text to the existing strict importer, which keeps ownership of headers, units, ranges and censoring. Only the first worksheet is read, formulas use cached values, Excel dates are not converted, and the conversion is recorded as an `XLSX_FIRST_WORKSHEET_ONLY` import warning plus `sourceFormat: "xlsx"`. Decompression uses `DecompressionStream("deflate-raw")` (Chrome/Edge 103+, Safari 16.4+, Firefox 113+, Node 21+) and fails with `XLSX_INFLATE_UNAVAILABLE` rather than guessing.
- `data/raw/figshare-bw25113-growth-v1/acquisition.json` is now tracked while the three XLSX payloads stay ignored. `npm run audit:data` requires that manifest, so an untracked copy made a fresh clone fail with a missing-file error; the audit message now names the restore and regeneration commands.

### Profile precision (analysis 2.2.0)

- Raised the analysis engine to `2.2.0`. Profile-likelihood endpoints are now solved with a deterministic bracket-and-bisection refinement instead of being read off a five-point grid. The five-point grid had reported `psiMax` as `±0.345%`; the refined IID interval is `[0.407965, 0.438915]`, `±3.66%`. Nine and eleven grid points still report only `±0.730%` and `±0.856%`, so grid density alone cannot substitute for root refinement. The default eight iterations agree with a twenty-iteration run to `1.0e-6` relative. Evidence: `npm run benchmark:precision`, `docs/parameter-precision.md`.
- Added a random-intercept AR(1) sensitivity interval (`profileErrorModel: "both"`): `phi=0.835`, `lambda=0.122`, ICC `0.109`, mean design effect `15.13`, effective sample size `23.3`. It is anchored at the IID estimate, keeps nuisance reoptimization under IID least squares, and is reported as a sensitivity analysis, not a joint AR(1) refit. It widens and asymmetrically shifts the intervals; it never narrows them.
- Added a `precision` research preset (standard optimizer budget, 11 profile points, root refinement, AR(1) sensitivity) and wired it through the Research Workspace select, Chinese/English copy, CLI usage, replay options, export metadata and tests. `small` and `standard` keep their previous behaviour; `small` remains the default.
- Added `src/analysis/residual-dependence.js` with pure AR(1)/random-intercept covariance summaries, profiled-sigma negative log-likelihood and a deterministic threshold-crossing bisection, plus unit tests.
- The release audit now resolves the recorded preset through `researchWorkflowConfiguration` and compares it with the recorded replay options in both directions. The previous one-directional check could not tell `precision` from `standard`, which share an optimizer budget, so a preset substitution passed. `scripts/tests/release.test.js` "rejects stale preset" covers this.
- Added an external-data model test (`npm run benchmark:external`): five untreated wells from an independent laboratory (CC0) and 12 new conditions from the public BW25113 study, with 48 held-out curves. The 80% band covered 35/48 = 72.9% (95% CI 59.0-83.4%), consistent with the 73.1% simulation; the workflow refused a band in all five 4-curve folds as expected. Documented in [docs/external-model-test.md](./external-model-test.md).
- Added a deterministic prediction-band coverage study (`npm run benchmark:coverage`) with a documented report at [docs/prediction-band-coverage.md](./prediction-band-coverage.md). It is evidence tooling only: no analysis contract, version, or existing result changes.

### Versioned examples and replay

- Regenerated the current `6.2.0` example with the `precision` preset and analysis `2.2.0`. The `5.0.0`, `6.0.0` and `6.1.0` examples are byte-frozen and were not touched; the `6.1.0` pair was restored to its released bytes before regeneration.
- Replay now requires application `6.2.0` and analysis `2.2.0` exactly. Packages produced by `6.1.0` / `2.1.0` are inspect-only under this build, consistent with the existing exact-replay rule; the CLI and browser refuse them with `UNSUPPORTED_SOFTWARE_VERSION` instead of silently recomputing.

## 6.1.0 — 2026-11-26

- Added a shared fit eligibility check: a fit needs at least one more exact, uncensored training observation than its free parameter count. OD least-squares fits also stop when the local prediction Jacobian is rank deficient. These cases return `NOT_IDENTIFIABLE` without estimates, predictions, residuals, or validation metrics.
- Added per-fit convergence, parameter-boundary, σ lower-bound, and profile-likelihood status. Profile refits that fail convergence are `NOT_ASSESSED`; kill `psiMin` uses the −5 log10/h lower limit and does not report a boundary substitute as a point estimate when its profile remains open.
- Added import readiness, fit status, parameter-by-parameter boundary reporting, and status-preserving JSON/CSV exports with application version, settings, and random seeds.
- Marked the transferred parameter set as teaching calibration only and research-fit ineligible.
- Added Node regression references for informative rows in Foerster et al. (2016) supplementary Tables S1/S2 and an algebraic equivalence check for Regoes evaluation. The table fixture does not refit the article's original CFU observations.
- Published the current application / analysis versions as `6.1.0` / `2.1.0`; the teaching scientific core and model remain `2.0.0` / `1.0.0`. `schemas/analysis-run.schema.json` accepts analysis `2.1.0` while keeping the `1.0.0` and `2.0.0` manifest contracts valid. The 6.0.0 generated example remains a historical file and is inspect-only under 6.1.0 replay.

## 6.0.0

See [6.0.0 release notes](./release-notes-6.0.0.md).
