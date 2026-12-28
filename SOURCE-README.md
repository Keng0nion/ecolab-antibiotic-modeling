# EcoLab 6.2.4 源代码包

本压缩包是 **EcoLab 6.2.4** 的完整源码树，叠加了研究模块升级与多轮优化（**R03.1–R03.4** 研究模块、**R04** 引擎优化、**R05** 代码复审、**R06** 再优化、**R07** 强度优化、**R08** 验证程序/复现基础设施强度优化、**R09** 统计覆盖率提升、**R10** 算法与数值稳健性、**R12** 文档/证据一致性修正、**R14** 脚本缺陷修复、**R15** Tobit 一阶段 SE 校准与退化拟合守卫、**R16** 边界单侧区间与 profile 形状分类、**R17** Python 引擎热路径性能优化）：`adaptive-eb`（守卫式稳健 limma 经验贝叶斯）、解析 Jacobian、延续法+Brent 轮廓区间、mHK 稳健灵敏度区间、HC3 诊断、Scheffé/Bonferroni 同时区间、协方差/失拟/影响/异质性/方差趋势/一阶段诊断、代数（变量投影）+ Sobol 全局拟合、生产对齐模拟、Foerster (2016) 真实 time-kill 数据验证与 R 外部对照（limma、drc、metafor、censReg、numDeriv）；R07 新增参数盒越界标记 `box_constrained`、可选 Tobit 一阶段（`censoring='tobit'`，默认不变）、证据呈现修正、文档索引与归档；R08 修正 R05 验证脚本阈值自由度与 DL 分母、Mammen 乘子、`tobit_slope` 输入边界、R07 证据脚本硬编码/状态污染，新增 20 项测试、环境锁定与文档一致性修正；R09 为 `analyze()` 增加可选的逐参数 HC3 profile 区间（`hc3_intervals=True`，默认路径逐字节不变），恢复 `r07_tobit_lod.py` 的 `--replicate-start`/`--include-hc3` 覆盖率诊断能力，新增 8 项测试与 R09 文档；R10 增强 profile-likelihood 端点求根稳健性、新增 Raue 2009 风格可识别性/收敛诊断（opt-in `--diagnostics`）与极端权重/方差数值守卫（默认路径输出逐字节不变；不改 JS 应用/科学核心/论文数值）；R13 固定 CI Python 3.12.7 + lock、新增 provenance 与覆盖率门禁加固（不改 JS 应用/科学核心）并修复 `tobit_slope` 奇异信息矩阵回退；R19 新增 52 项 Python 引擎属性/模糊测试（只新增测试）；R11 只新增 138 项 Python/JS 测试（Python 69 + JS 69）并把覆盖率基线 `expectedTests` 对齐到 1061（R13 新增 11 项 Node 测试后；不改实现/版本/论文数值）；R12 只改文档/注释，修正 H1–H9、M1–M30 的证据一致性（M10 经 Captain 授权只改 `data/derived/claims-ledger.json` 的 `citedIn` 并用 `--write` 重新生成 `docs/claims-ledger.md`；不改代码逻辑、论文数值、版本号）；R16 新增边界参数单侧阈值区间（opt-in `--boundary-intervals`，`boundary_profile_intervals` 与 `boundary_thresholds`）与 profile 形状分类（`shape_class`/`non_identifiability`，加性扩展 R10 诊断），并新增 9 场景边界模拟脚本（默认路径输出逐字节不变；不改 JS 应用/科学核心/论文数值）；R22 优化构建与检查脚本（输出逐字节不变）；R25 加固 CI 工作流与供应链；R26 优化测试运行速度；R28 清理 scripts/validation 死代码与重复代码；R21 将应用版本升到 6.2.2，B4 直接导入 analysis helpers、研究 controller 按需懒加载并加固加载态/错误态/焦点恢复，同步版本契约、6.2.2 示例与发布文档（不改科学核心/分析引擎/模型/论文数值）；R39 将应用版本升到 6.2.3（纯版本契约同步：版本常量、回放契约、6.2.3 示例、文档与测试；不改科学核心/分析引擎/模型/论文数值）；R60 将应用版本升到 6.2.4（版本契约同步 + 6.2.3 审阅整改：paper_number_check 扩展至 1,212 项、M5 新块 700–719 区间宽度实验、测试容差策略与 3 个脆弱测试修复、CI macOS arm64 作业（尝试后移除：GitHub runner 的 PyPI wheel 栈与记录平台 BLAS 构建不同）、audit:data 显式 BLOCKED、ruff 门禁 413、docs 归档 7 份、论文措辞/表号/M5 更新；不改科学核心/分析引擎/模型/数据集/参数默认值）；R17 对两阶段 Regoes 引擎与 OD 轮廓路径做保持默认输出逐字节不变的热路径性能优化（共享 `predict`/`model_jac` 中间量、代数起点不变量提升、profile 缓存与预分配、诊断复用最优点 Jacobian、REML 共享 terms 缓存、`profile_od_layer` 固定观测预计算），新增 20 项测试（不改 JS 应用/科学核心/论文数值）。

- 各轮变更说明见 `docs/archive/rounds/R03.1-upgrade.md`–`docs/archive/rounds/R03.4-upgrade.md`、`docs/archive/rounds/R04-optimization.md`、`docs/archive/rounds/R05-optimization.md`、`docs/archive/rounds/R06-optimization.md`、`docs/R07-optimization.md`、`docs/archive/rounds/R08-optimization.md`、`docs/archive/rounds/R09-optimization.md`、`docs/archive/rounds/R10-optimization.md`、`docs/archive/rounds/R11-optimization.md`、`docs/archive/rounds/R12-optimization.md`、`docs/archive/rounds/R13-optimization.md`、`docs/archive/rounds/R19-optimization.md`、`docs/archive/rounds/R14-optimization.md`、`docs/archive/rounds/R15-optimization.md`、`docs/archive/rounds/R16-optimization.md`、`docs/archive/rounds/R22-optimization.md`、`docs/archive/rounds/R25-optimization.md`、`docs/archive/rounds/R26-optimization.md`、`docs/archive/rounds/R28-optimization.md`、`docs/archive/rounds/R21-6.2.2-proposal.md`、`docs/release-notes-6.2.2.md`、`docs/release-notes-6.2.3.md`、`docs/release-notes-6.2.4.md`、`docs/archive/rounds/R17-optimization.md`。
- 应用版本号为 **6.2.4**（6.2.3 → 6.2.4：版本契约同步 + 6.2.3 审阅整改，不改科学核心、分析引擎、模型与数据集/参数默认值；6.2.2 → 6.2.3 为纯版本契约同步；6.2.1 → 6.2.2 为首屏 JS 优化与版本契约同步）；Python 验证程序版本 `1.0.0 → 1.9.0`（R07 1.5.0，R08 1.6.0，R09 1.7.0，R10 1.8.0；R11、R12、R13 保持 1.8.0；R14 1.9.0；R15、R16、R17 保持 1.9.0）。

## 目录

| 路径 | 内容 |
| --- | --- |
| `src/` `scripts/` `bin/` `index.html` `schemas/` | 应用源码（JS ES Modules、构建/检查脚本、CLI） |
| `data/` | 数据注册表、示例、原始/派生数据集（应用运行与测试需要） |
| `validation/` | Python 独立验证程序与 R03–R17 研究复现模块（含 R10 数值稳健性、R14 脚本修复、R15 Tobit 一阶段、R16 边界区间/形状分类与 R17 热路径优化；`models/two_stage_regoes.py`、`models/profile.py`、`research_replication/`、`tests/`、`datasets/`、`requirements-lock.txt`） |
| `validation/datasets/foerster-2016-timekill-v1/` | R06 新增：Foerster et al. (2016) 23 个原始 time-kill 数据文件 + 2 个样本名清单（`raw/` 共 25 个 `.txt`）、规范化观测、R 一阶段斜率与 drc 参数、已发表参数映射（内容与校验和自 v1 起不变） |
| `validation/research_replication/archive/` | R07 归档：`expanded_coverage.py` v1–v4 与 `README.md`（v5 留在上一级；结果文件未删） |
| `docs/` | 文档（含 `INDEX.md` 阅读索引、`test-suites.md`、`validation-baselines.md`、`archive/rounds/` 下 33 份历史 R 系列报告、`R03-local-research.md`、`R07-optimization.md`、`R44-m1-benchmark-comparison.md`、`R49-m2-tobit-calibration.md`、`R50-m4-misspecification.md`、`R57-m5-interval-width.md`、`release-notes-6.2.2.md`、`release-notes-6.2.3.md`、`release-notes-6.2.4.md`、`changelog.md`） |
| `research-audit/` | 外部对照脚本（R `nls`、limma 稳健 EB、HC3/mHK、drc LL.4、metafor DL、censReg + drc 的 Foerster 复现） |
| `package.json` `package-lock.json` | Node 依赖与脚本（`npm test` 等）；Python 测试命令见下 |

不包含：`.venv/`、`node_modules/`、`dist/`、临时缓存与个人环境配置。

## R60 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `package.json`、`package-lock.json`、`src/app/version.js`、`scripts/check-version.js`、`scripts/audit-release.js`、`src/analysis/research-upgrade.js`、`src/analysis/research-replay.js`、`src/app/research/two-stage-ui.js`、`validation/local_research_server.py`、`validation/research_replication/http_check.py` | R60：应用版本 `6.2.3 → 6.2.4`；回放契约要求 6.2.4 + 分析 2.2.0；6.2.3 包变为 inspect-only |
| `data/examples/ecolab-stage6-research-6.2.4.{json,md}`、`scripts/generate-example-research.js`、`scripts/audit-release.js` | R60：新增 6.2.4 示例；6.2.3 对加入冻结历史（`historicalArtifacts` 12 → 14）；科学结果仅 runId/版本字段变化，30,860 数值叶 0 差异；scientific SHA-256 `a9ce96f4…` |
| `data/derived/parameter-precision.json` | R60：仅 `generatedFrom.applicationVersion` 6.2.3 → 6.2.4；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留历史基准 |
| `scripts/tests/r27-version-contract.test.js`、`scripts/tests/r27-release-contract.test.js`、`src/cli/tests/cli.test.js` 等 | R60：版本/路径/runId 同步；6.2.3 冻结示例与 inspect-only 回放测试覆盖；R27 发布契约期望映射新增 6.2.4；未削弱断言，测试计数不变 |
| `validation/paper_number_check.py`、`validation/tests/test_r623_paper_number_check_full.py` | R60：checker 扩展至 1,212 项（M1/M2/M4/M3/测试计数/种子/M5）；合成 fixture 版本字符串同步 |
| `paper/main.typ`、`paper/src/*.typ`、`paper/README.md`、`paper/main.pdf` | R60：版本表述 6.2.3 → 6.2.4（验证程序仍 1.9.0）；Typst 0.15.1 重编 PDF（28 页，SHA-256 `81e90fc0…`） |
| `README.md`、`README.en.md`、`README.ja.md`、`SOURCE-README.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.4.md` 等 | R60：6.2.4 发布文档、索引计数（77 份顶层文档含索引）、变更记录与发布检查表 |

## R39 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `package.json`、`package-lock.json`、`src/app/version.js`、`scripts/check-version.js`、`scripts/audit-release.js`、`src/analysis/research-upgrade.js`、`src/analysis/research-replay.js`、`src/app/research/two-stage-ui.js`、`validation/local_research_server.py`、`validation/research_replication/http_check.py` | R39：应用版本 `6.2.2 → 6.2.3`；回放契约要求 6.2.3 + 分析 2.2.0；6.2.2 包变为 inspect-only |
| `data/examples/ecolab-stage6-research-6.2.3.{json,md}`、`scripts/generate-example-research.js`、`scripts/audit-release.js` | R39：新增 6.2.3 示例；6.2.2 对加入冻结历史（`historicalArtifacts` 10 → 12）；科学结果仅 runId/版本字段变化，30,860 数值叶 0 差异 |
| `data/derived/parameter-precision.json` | R39：仅 `generatedFrom.applicationVersion` 6.2.2 → 6.2.3；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留历史基准 |
| `scripts/tests/r27-version-contract.test.js`、`scripts/tests/r27-release-contract.test.js`、`src/cli/tests/cli.test.js` 等 | R39：版本/路径/runId 同步；新增 6.2.2 冻结示例与 inspect-only 测试；未削弱断言 |
| `README.md`、`README.en.md`、`README.ja.md`、`SOURCE-README.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.3.md` 等 | R39：6.2.3 发布文档、索引计数（103 份顶层文档含索引）、变更记录与发布检查表；`paper/` 未改 |

## R17 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | 热路径优化（默认输出逐字节不变）：`_predict_terms`/`_jac_from_terms` 共享 `predict`/`model_jac` 中间量，`_ModelTermsCache` 在 `_fit_full`/`_restricted_fit`/`_restricted_fit_weights` 中复用同 z 的 `a,b,k,x,q`（保留 R15 的 `_fit_weights` 归一化与 `_fit_success` 判定）；`_algebraic_starts` 提升 `log(m)`/`log(rho)`/`x`/`k*x` 与边界不变量（保留 R15 的 `w_fit` 权重）；`_jac_from_terms` 预分配 Jacobian；`_Profile.solved` 维护已解列表（保留 R15 的重试与端点记录）；`_analyze_groups` 复用网格点集合与最优点 `predict`/`J`/`Ainv`；`_heterogeneity` REML 共享 terms 缓存（保留 R15 的 errstate/有限性守卫）；`_profile_intervals` 复用已算阈值；`_predict_terms` 按浓度向量选择 `plain`/`split`/`errstate` 路径（数值与警告行为不变）；保留 R16 的 `boundary_intervals`/`boundary_profile_intervals`/`boundary_thresholds` 与 profile 形状分类；保留 R28 清理（`_diagnostics` 去掉未使用的 `pred` 参数，保留 `jac` 复用） |
| `validation/models/profile.py`、`validation/models/observation.py` | `_optimize_free` 预计算 packed 基向量与索引；`profile_od_layer` 抽出 `_profile_od_layer_core` 与 `_profile_od_layer_prepared`，`fit_latent_growth`/`profile_latent_model` 对固定观测预计算均值与中心化向量（数值不变）；`profile_od_layer` 被 monkeypatch 时回退原函数（保留 R33 测试兼容性）；保留 R28 清理（移除未使用的 `latent_fraction` 导入） |
| `validation/tests/test_r17_optimization.py` | 新增 20 项测试（`predict`/`model_jac` 逐位、共享缓存与交错调用、`_fit_full`/`_restricted_fit`/`_restricted_fit_weights` 逐位、`_algebraic_starts`/`_full_starts` 逐位、`_optimize_free` packed 等价、`profile_od_layer`/`fit_latent_growth`/`profile_latent_model` 基线、r02 五方法关键字段与严格 JSON、`least_squares`/`minimize_scalar` 调用次数与 nfev 平台区间、`stage_one`、缓存三路径/store/limit/跨 c、`c=0` 无警告、`_box` 动态边界、pinned 完整 JSON SHA）；Python 基线 711（main 9e06002，含 R28 新增 11 项）→ **731 passed** |
| `docs/archive/rounds/R17-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` | R17 文档、索引/计数/版本同步、前后基准与逐字节一致证据（基于 main `9e06002`；保留 R10–R16、R21/6.2.2 与 R22/R25/R26/R27/R28 等已合并轮次行；102 份顶层文档含索引） |
| `validation/__init__.py` | `__version__` 保持 1.9.0（R14 已升；R15/R16/R17 保持 1.9.0） |

## R22/R25/R26/R28/R21 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `scripts/check-syntax.js`、`scripts/build-core.js`、`scripts/build-web.js`、`scripts/audit-release.js`、`scripts/check-version.js`、`scripts/check-reproducible-build.js`、`scripts/lib/release-utils.js` | R22：构建与检查脚本性能优化（输出逐字节不变） |
| `.github/workflows/coverage.yml`、`deploy-pages.yml`、`python-reproduce.yml`、`real-dataset.yml`、`validate-python.yml` | R25：CI 工作流与供应链加固（actions SHA 固定、permissions 最小化、timeout、concurrency、persist-credentials） |
| `scripts/run-node-tests.js`、`scripts/node-test-reporter.js`、`scripts/test-timings.json`、`scripts/run-pytest-parallel.py`、`package.json` | R26：测试运行速度优化（npm test 与 pytest validation；不改测试内容/断言/阈值） |
| `scripts/`、`validation/` | R28：死代码、未使用导出与重复代码清理（不新增功能；保留 R24/R32 测试所需 API） |
| `src/app/research/controller.js`、`src/app/research/dataset-loader.js`、`src/app/main.js`、`src/app/i18n.js` | R21：B4 直接导入 analysis helpers；研究 controller 首次进入 `#/research` 动态导入；加载态/错误态/焦点恢复/竞态守卫/enter token 去重/加载中禁用保存恢复 |
| `package.json`、`package-lock.json`、`src/app/version.js`、`scripts/check-version.js`、`scripts/audit-release.js`、`src/analysis/research-upgrade.js`、`src/analysis/research-replay.js`、`src/app/research/two-stage-ui.js`、`validation/local_research_server.py`、`validation/research_replication/http_check.py` | R21：应用版本 `6.2.1 → 6.2.2`；回放契约要求 6.2.2 + 分析 2.2.0；6.2.1 包变为 inspect-only |
| `data/examples/ecolab-stage6-research-6.2.2.{json,md}`、`scripts/generate-example-research.js`、`scripts/audit-release.js` | R21：新增 6.2.2 示例；6.2.1 对加入冻结历史（`historicalArtifacts` 8 → 10）；科学结果仅 runId/版本字段变化，30,860 数值叶 0 差异 |
| `data/derived/parameter-precision.json` | R21：仅 `generatedFrom.applicationVersion` 6.2.1 → 6.2.2；`prediction-band-coverage.json`、`external-model-test.json`、`claims-ledger.json` 保留 6.2.1 历史基准 |
| `README.md`、`README.en.md`、`README.ja.md`、`SOURCE-README.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/release-checklist.md`、`docs/release-notes-6.2.2.md`、`docs/archive/rounds/R21-6.2.2-proposal.md` 等 | R21：6.2.2 发布文档、索引计数、变更记录、发布检查表与提案文档；`paper/` 未改 |

## R16 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `_one_sided_thresholds`、`_boundary_status`、`_natural_bound_side`、`_boundary_profile_intervals`；`analyze(..., boundary_intervals=True)` / `_analyze_groups(..., boundary_intervals=True)` 新增 `boundary_profile_intervals` 与 `boundary_thresholds`（仅 `boundary_intervals=True` 且 `GRID_CONSISTENT`）；`profile_diagnostics` 加性新增 `shape_class`/`non_identifiability`/`multi_root`/`flat`/`one_sided_crossing`/`two_sided_crossing`/`boundary_side`/`one_sided_interval_eligible`/`near_boundary`/`boundary_status` 与 `shape_summary`；`identifiability` 加性新增 `shape_classes`/`multi_root_parameters`/`boundary_one_sided_parameters`；CLI `--boundary-intervals`；默认路径输出逐字节不变 |
| `validation/research_replication/r16_boundary_simulation.py` | 新增 9 场景边界模拟（seed 20261227，OLS，m=8，21 浓度，design 噪声，Wilson 95% CI，mismatch 计数，`--merge-json` 合并） |
| `validation/tests/test_r16_optimization.py` | 新增 25 项测试（提交 `fbbb017`；rebase 前 `09c33cd`；初始 `1bf4fab`/原 `e84caf6`、rebase 前 `3116d4c` 21 项 + 后续 4 项；只新增；另按 Captain 授权放宽 R15 两处 status 断言（tobit/tobit_maxiter）） |
| `docs/archive/rounds/R16-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`validation/README.md`、`validation/research_replication/README.md` | R16 文档、索引与计数（94 份顶层文档含索引）、变更记录、边界说明、验证 README 同步 |
| `validation/__init__.py` | `__version__` 保持 1.9.0（R14 已升；R15/R16 保持） |

## R15 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `tobit_slope(..., se_method='observed'/'sandwich'/'hc1'/'hc2'/'hc3'/'bhhh'/'bhhh_hc1'/'bhhh_hc3', sigma_floor=1e-4)`：opt-in 稳健 SE 与 σ 下界，默认输出逐字节不变；`stage_one(..., tobit_se=..., tobit_guard=..., sigma_floor=..., max_censored_fraction=0.8, rv_threshold=1e-4)`：透传、退化守卫与 `_StageOneGroups.meta` 丢弃元数据；`analyze(..., censoring='tobit', tobit_se=..., tobit_guard=..., sigma_floor=...)`：默认无新键，opt-in 新增 `stage_one_tobit` 元数据与 `limitations` 说明；CLI 新增 `--tobit-se`/`--tobit-guard`/`--sigma-floor`/`--max-censored-fraction`/`--rv-threshold`；保留 R13 的 `np.linalg.pinv` 回退 |
| `validation/research_replication/r07_tobit_lod.py` | `trial` 默认 13 键不变；`_tasks` 默认 5 元组、opt-in 10 元组透传；CLI 新增 `--tobit-se`/`--tobit-guard`/`--sigma-floor`/`--max-censored-fraction`/`--rv-threshold`；默认输出与 R09 基线一致，默认路径调用 `stage_one` 不传额外 kwargs（兼容 R24 测试），opt-in 时 note/JSON 记录选项 |
| `validation/tests/test_r15_optimization.py` | 新增 24 项测试（默认路径不变、稳健 SE 公式/有限性/严格 JSON、sandwich 与 OLS HC2/HC3 对照、σ floor、guard 丢弃与元数据、CLI 默认 JSON、`r07_tobit_lod` 默认/opt-in 字段）；Python 基线 645（main 后）→ **669 passed** |
| `docs/archive/rounds/R15-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` | R15 文档、索引/计数/版本同步、800 数据集覆盖率/宽度/耗时证据、复现命令 |
| `validation/__init__.py` | `__version__` 保持 1.9.0（R14 已升；R11/R12/R13 保持 1.8.0） |

## R14 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `scripts/lib/xlsx-reader.js` | `worksheetRecords` 先归一化 `value = cell?.value ?? null`；缺失单元格与空单元格同样视为无值；「缺失 + 其余全空」的行不再输出 |
| `scripts/lib/licence-deadline.js`、`claims-ledger.js`、`deposit-structure.js` | `isMain` 比较 `realpathSync(process.argv[1])` 与 `realpathSync(fileURLToPath(import.meta.url))`；经 `/tmp` 符号链接绝对路径调用会执行 |
| 7 个 benchmark 脚本 | 本地 `optionValue` 同时支持 `--name value` 与 `--name=value`；空值/缺值/值以 `--` 开头抛 `${name} requires a value.` |
| `scripts/serve-static.js` | `root` 取 `realRoot = await realpath(root)`；`safePath` 对存在路径 `realpath` 并校验仍在 `realRoot` 内；逃逸返回 400 `Invalid path`，缺失文件仍 404 |
| `validation/accuracy/k_shot_prediction.py` | `select(..., "spread")` 的 `test` 按未选中的整数下标取 `unit_ids`，`train`/`test` 不交且并集完整；`k <= 0` 或空输入不再除零 |
| `scripts/coverage-gate.js` | 核对 R13 已修 `end_of_record` 与 `--allow-loss`/`--update-tests` 组合守卫；剩余问题记录给后续轮次 |
| `scripts/tests/r14-script-fixes.test.js`、`validation/tests/test_r14_script_fixes.py` | 新增 6 项 JS + 5 项 Python 测试（只新增，不改既有测试） |
| `docs/archive/rounds/R14-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` | R14 文档、索引/计数、变更记录、验证 README 同步 |
| `validation/__init__.py` | `__version__` 1.7.0 → 1.9.0（R11/R12/R13 保持 1.8.0） |

## R12 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `docs/archive/rounds/R12-optimization.md` | 新增：H1–H9、M1–M30 文档/证据一致性修正记录、与审计建议的差异（M2 不成立、M10 在 rebase 后单独提交）、验证与红线核对 |
| `docs/R07-optimization.md`、`docs/archive/rounds/R08-optimization.md`、`validation/README.md`、`validation/research_replication/README.md`、`docs/changelog.md` | R07 证据包环境 provenance 更正为 Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4 / Node 20.19.0；3.13.12 栈归为 archived primary simulation / earlier validation manifest 与预同步基线检查环境 |
| `validation/README.md`、`validation/datasets/figshare-ecoli-bw25113-defined-media-v1/README.md`、`docs/data-license-note.md`、`docs/changelog.md` | 外部数据集 43 曲线 / 1,733 观测、10+2/10+2/5+2/4+2/4+2、7.5–14.2x、1.17–1.56、0.1793–0.6628/中位 0.4419/跨度 1.09；作者改为 Zhang、Sawamura 与 Ying（数据集文件仍记 Aida 与 Ying）；补 31239436 的 Figshare null / DataCite cc-by-4.0 记录 |
| `docs/coverage-report.md`、`docs/maintenance.md`、`docs/release-checklist.md`、`.github/workflows/coverage.yml` | 顶部新增当前基线快照（run `51646160910` 981 tests / 979 pass / 2 skipped；gate overall 93.44/88.16/95.54；基线 expectedTests 977 → R11 后 1061）；保留 2026-12-09 历史快照；5 vs 6 统一为 5；晋升条件统一为连续 10 次完整运行、0 次 `branches-hit-loss`；R11/R13 已合并（测试 420/1061、JS 226） |
| `README.md`、`README.en.md`、`README.ja.md`、`docs/limitations.md`、`docs/portfolio-case-study.md` | 明确 small 预设（6.0.0/6.1.0）与当前 6.2.1 precision 示例（8 条 Morris 轨迹、64 个 Sobol 基础样本、`psiMax` `μ*≈0.22295`、`log10(N0)` `0.14053`、legacy macro RMSE `0.00833389`、`converged=true`）；补 calibration-branch 句、§5 数字、§10.2 Python 验证段、树状图 split-conformal 步、§2.1 链接、M19 误译、20.7% / `Cond00007` / 0.0111→0.0627；limitations 适用版本补教学核心 2.0.0 / 验证程序 1.6.0（当前 1.8.0）；同时覆盖改 80.8% → 80.7% |
| `docs/R03-local-research.md`、`docs/R03.1–R03.4-upgrade.md`、`docs/archive/rounds/R04-optimization.md`、`docs/archive/rounds/R05-optimization.md`、`docs/archive/rounds/R06-optimization.md`、`docs/INDEX.md`、`SOURCE-README.md` | 过期状态/旧路径/后续轮次注记；INDEX 编号与计数（82 份顶层文档含索引）、现行汇总补 `deviations`、`coverage-change-design` 单列设计（未实现）；SOURCE-README 细节（23 数据文件 + 2 清单、`package.json` 无 pytest、71 份索引为 R07 当时、种子列表补 20261221/20261240/20261250、`r07_wild_hc2_diagnostic.py` 注记）；R05 重算注记（Captain 提供） |
| `validation/research_replication/r07_tobit.py` | 仅 docstring：单位说明更正为 natural-log units（R 表与 parity 循环均为 ln；`rows_for_file` 的 `/ LN10` 仅用于 `stage_one`/`analyze`） |
| `validation/research_replication/README.md`、`validation/requirements.txt` | 标题统一为 `# R03–R09 research replication`；requirements 头注释改 R03–R09；`python-reproduce` 安装 `requirements-lock.txt`、`validate-python` 使用 `requirements.txt` |
| `docs/archive/rounds/R12-optimization.md` | 记录 M10（claims-ledger citedIn 7+1 处错配）已在 rebase 后单独提交处理；R11/R13 已合并后的计数与协调口径 |

## R11 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/tests/test_r11_engine_properties.py` | 新增 23 项：`validation/models/*` 退化/边界/属性（`predict` 尺度不变、`tobit_slope` 全删失/常数 y、`_is_left_censored`、`_trigamma_inverse`/`_f_ppf`、`fit_f_dist*` 边界、`_winsorized_moments`、`_algebraic_starts`、`profile_f_statistics` sse=0、`_covariance` 秩亏、`_heterogeneity` 极小 SSE、`_variance_trend`/`_stage_one_summary` 空、`_diagnostics` 零响应、`analyze` 非法参数与精确边界 `box_constrained`、`profile_parameter` 状态机、`profile_grid` 夹取/等界、`observation` 四个 active constraint、`regoes_logistic` 错误分支、`curve_meta` 退化、`registry` 错误路径） |
| `validation/tests/test_r11_accuracy_properties.py` | 新增 21 项：`validation/accuracy/*` 17 个模块（此前 0 测试）纯函数属性/边界 |
| `validation/tests/test_r11_replication_scripts.py` | 新增 17 项：`validation/research_replication/*` 纯函数与小入口（r06_real_data、r07_evidence、r07_wild_hc2_diagnostic、r07_pd_extra_check、foerster_raw_check、real_stage1_sensitivity、recovery、run_validation、software_benchmark、paper_validation_sim、expanded_coverage_v5、expanded_recovery、summarize_paper_sim、paper_tables、interval_check、formal_coverage、r07_wild_bootstrap） |
| `validation/tests/test_r11_regressions.py` | 新增 8 项：`_box` 嵌套/异常恢复、`_Profile` 失败缓存与 `_find_endpoint` inf 二分、`_profile_intervals` `extra_thresholds`、`paper_number_check` 辅助、`batch_resume`、`independent_recompute` 错误路径、r05/r06 `simulate`/`cell_path`/`flush_cells`、`convert_timekill` 错误路径 |
| `scripts/tests/r11-benchmark-lib.test.js` | 新增 19 项：`scripts/benchmarks/lib/csv.js`、`time-weighted-band.js`、`prediction-coverage.js` 属性/边界（带种子 PRNG） |
| `scripts/tests/r11-coverage-gate.test.js` | 新增 14 项：`scripts/coverage-gate.js` 解析/聚合/规则与 CLI 分支（临时 baseline/lcov/report） |
| `scripts/tests/r11-scripts-contract.test.js` | 新增 22 项：`scripts/lib/release-utils.js`、`xlsx-reader.js`、`check-version.js`、`audit-release.js`、`clean-dist.js`、`check-syntax.js`、`licence-deadline.js`、`serve-static.js`、`generate-example-research.js`、`claims-ledger.js`、`build-core.js` |
| `scripts/benchmarks/tests/r11-benchmarks.test.js` | 新增 14 项：`validate-bw25113-expanded.js`、7 个 benchmark 脚本 CLI 错误分支与报告不变量、`deposit-structure.js` 合成 XLSX 夹具与 `--check` |
| `data/derived/coverage-baseline.json` | `expectedTests` 977 → 1061（R13 新增 11 项 + R11 新增 69 项；`--update-tests` 单独提交，只改该字段） |
| `docs/archive/rounds/R11-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` | R11 文档、索引/计数、变更记录、验证 README 同步（含 R13、R19 条目） |

## R13 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `.github/workflows/python-reproduce.yml`、`deploy-pages.yml`、`coverage.yml` | `python-reproduce.yml` 固定 `ubuntu-24.04` + Python 3.12.7 + `requirements-lock.txt`；`deploy-pages.yml` 运行 `check:reproducible -- --out` 并上传 `release-provenance` artifact；`coverage.yml` 保存 `coverage-gate.log` artifact、记录 `npm -v`；`validate-python.yml` 按 Captain 回退方案保持 pre-R13 配置（`ubuntu-latest` + Python `"3.12"` + `requirements.txt`） |
| `validation/tools/check_requirements_lock.py` | 新增：lock 与 requirements 一致性校验（纯标准库；`--check-installed`） |
| `validation/paper_number_check.py` | 新增 `--self-check`（仓库侧 thresholds / archive layout / paper hygiene） |
| `scripts/check-reproducible-build.js`、`scripts/audit-release.js` | 新增 `--out` / `--provenance-out` 写出 `ecolab.reproducible-build` 与 `ecolab.release-provenance` JSON；拒绝写入 `dist/core`/`dist/web` |
| `scripts/coverage-gate.js` | 修复 `parseLcov` 的 `end_of_record`（双向 max 合并）、`normalize`/`directoryOf` 路径归一化、`parseTestSummary` 要求 `fail`/`cancelled`、`--allow-loss` 零损失拒绝与 `directories` 记录、`--update-tests` 下调守卫、`isMain` realpath 等 |
| `validation/models/two_stage_regoes.py` | `tobit_slope` 在 `inv` 给出非有限/非正 `vb` 时回退 `pinv`，修复 Linux 与 macOS 的 `tobit_singular` 状态差异 |
| `validation/research_replication/run_r07.sh` | `config.json` provenance 字段与输入清单补全 |
| `scripts/tests/r13-gate-hardening.test.js`、`validation/tests/test_r13_repro_infra.py`、`validation/tests/test_r13_tobit_boundary.py` | 新增 11 项 Node + 9 项 Python 测试（只新增） |
| `docs/archive/rounds/R13-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/deployment.md`、`docs/reproducibility-design.md` | R13 文档、索引与计数（80 份顶层文档含索引，含 R19）、变更记录、部署与复现设计更新 |

## R19 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/tests/test_r19_engine_fuzz.py` | 新增 29 项：`two_stage_regoes.py` 带固定种子的属性/模糊测试（不变量、JSON 严格序列化、默认路径确定性） |
| `validation/tests/test_r19_models_fuzz.py` | 新增 23 项：`profile.py`、`observation.py`、`regoes_logistic.py`、`growth_curves.py`、`curve_meta.py`、`registry.py` 属性/模糊测试 |
| `docs/archive/rounds/R19-optimization.md` | R19 文档（记录 75 项缺陷/输入校验缺口，只记录不修；文档计数为 R19 分支口径） |

## R10 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `_Profile.eval` 重试与 `retries`/`retry_successes`；`_fit_success`；`_find_endpoint` 失败点重试/停滞上限/非单调细化/二分回退；`_bisect_crossing`；`_profile_shape`/`_grid_shape`/`_asymmetry_log`/`_profile_diagnostics`/`_identifiability_summary`/`_convergence_diagnostics`；`analyze(..., diagnostics=True)` 与 CLI `--diagnostics`；`_trigamma_inverse` 大 x 渐近、`_pooled_scale`、`fit_f_dist` 回退、`_winsorized_moments` 小 df2 钳制、`_safe_scale_and_fstat`、`fit_f_dist_robustly` 回退、`_heterogeneity` 溢出守卫、`_fit_weights` 权重归一化、`_is_exact_fit` 尺度不变判定、`_algebraic_starts` 提升不变量；默认路径输出逐字节不变 |
| `validation/models/profile.py` | `latent_fractions_at` 在指数溢出时用饱和极限替代 NaN |
| `validation/tests/test_r10_optimization.py` | 新增 29 项回归测试（只新增，不改既有测试） |
| `docs/archive/rounds/R10-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`validation/README.md` | R10 文档、索引与计数、变更记录、诊断/数值边界说明、验证 README 同步 |
| `validation/__init__.py` | `__version__` 1.6.0 → 1.8.0（R09 为 1.7.0） |

## R09 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `analyze(..., hc3_intervals=True)` / `_analyze_groups(..., hc3_intervals=True)` 新增可选 `hc3_profile_intervals` 与 `hc3_thresholds`（逐参数 `max(1, HC3 factor)` 膨胀阈值，非有限因子用 `1e9`，永不窄于边际 F 区间）；默认 `hc3_intervals=False` 不新增键、输出逐字节不变；CLI 新增可选 `--hc3-intervals` |
| `validation/research_replication/r07_tobit_lod.py` | 恢复 `--replicate-start`、`--methods`、`--include-hc3`；默认 20 重复输出字段/JSON 与 R07 基线一致；`--include-hc3` 输出 HC3/HC3+mHK/Bonferroni/Scheffé 覆盖、联合覆盖、宽度因子与逐参数 `covered_*`/`F_*`/`hc3_q_*` |
| `validation/tests/test_r09_optimization.py` | 新增 8 项测试（默认路径无 HC3 键、HC3 阈值公式/嵌套/严格 JSON、Tobit 路径、`r07_tobit_lod` 默认/HC3 字段、`replicate_start`、summary 列）；Python 基线 253 → **261 passed** |
| `docs/archive/rounds/R09-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` | R09 文档、索引/计数/版本同步、HC3 覆盖率与宽度证据、复现命令 |
| `validation/__init__.py` | `__version__` 1.6.0 → 1.7.0 |

## R08 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `tobit_slope` 输入校验（`n≥3`、至少 2 个不同时间点、有限输入、`censored` 长度与 0/1 标志、`lod` 有限/可广播）；合法输入与默认路径数值不变 |
| `validation/research_replication/r05_validation.py` | `fcrit` 改为 `F(1, n_groups−4)=F(1,17)`；DL 分母改为回归式 `Σ a_i(1−h_ii)`；`fit is None` 分支按 4 参数写行 |
| `validation/research_replication/r07_evidence.py` | 新增正确键 `n_improved_gt_1e-6`（保留旧键兼容）；边界/scenario 常量替代硬编码；`profile_intervals` 状态保护；`fit_failed` 分支补 `__all__` 行 |
| `validation/research_replication/r07_box_relaxation.py` | `_box` context manager 保存/恢复模块全局 `L/H`，避免同进程污染 |
| `validation/research_replication/r07_wild_hc2_diagnostic.py` | Mammen 乘子改为 `r=√5`（方差 1）；抽出 `two_point_multiplier`；新增 `--out` 与 `main()` |
| `validation/research_replication/r07_tobit_lod.py`、`r07_tobit.py` | 导入 `L/H` 替代硬编码；修正 `r07_tobit.py` docstring 的单位说明（parity 比较为 ln 单位）；清理未使用导入 |
| `validation/research_replication/run_r07.sh`、`README.md` | box-relaxation config 记录 `simulation_seed=20261226` 与 `stress_seed=20261229`；补 `real-r06` 与 `wild-hc2-diagnostic` 步骤；环境说明区分 R07 证据环境与基线验证环境（R08 当时误记 R07 为 3.13.12 栈；R12 核实 zip 后更正为同一套 Python 3.12.7 栈，3.13.12 属 archived primary simulation / earlier validation manifest 与预同步基线检查环境） |
| `validation/paper_number_check.py` | mHK 检查改为独立数值参考；新增 `box_constrained` 触发清单与归档布局检查；兼容新旧 refit 键 |
| `validation/requirements-lock.txt` | 基线环境精确锁定（Python 3.12.7：numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4） |
| `scripts/check-syntax.js`、`package.json` | `check:syntax` 改为遍历 `bin/`、`src/`、`scripts/` 全部 226 个 JS 文件（R13 新增后） |
| `validation/tests/test_r08_optimization.py` | 新增 20 项回归测试（只新增，不改既有测试） |
| `docs/archive/rounds/R08-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/archive/rounds/R05-optimization.md`、`docs/R07-optimization.md`、`validation/README.md` | R08 文档、索引补全与计数修正、R05 勘误、R07 基线/环境/数据集 README 注记、验证 README 更新 |
| `validation/__init__.py` | `__version__` 1.5.0 → 1.6.0 |

## R07 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | 条件性 `box_constrained` 输出（自然尺度方向；无约束时不加键）；可选 `tobit_slope`、`stage_one(..., censoring='tobit')`、`analyze(..., censoring='tobit')`、CLI `--censoring/--on-unbounded` 与 stderr 提示；默认 `ols` 路径逐字节不变 |
| `validation/research_replication/r07_evidence.py` | B1 实际轮廓区间宽度/参数盒占比/端点碰盒（5 重复，seed 20261226，5 方法）；B2 ψmin/κ 机制复分析与 17 个极端解随机起点复拟合 |
| `validation/research_replication/r07_box_relaxation.py` | C3 放宽参数盒实验（240 压力题、960 覆盖数据集、23 真实文件），不改默认盒 |
| `validation/research_replication/r07_tobit.py`、`r07_tobit_lod.py` | D3 246 组 R censReg 对照；D4 全删失报错/标记；D5 lod 模拟（20 重复） |
| `validation/research_replication/r07_wild_bootstrap.py` | E wild bootstrap 原型评估（m∈{12,40}、tau/contam、B=19、10 重复） |
| `validation/research_replication/r07_wild_hc2_diagnostic.py` | HC2 Rademacher/Mammen 探索诊断；保留无稳定改善的结果（R07 文档未单列，见 `validation/research_replication/README.md`） |
| `validation/research_replication/r07_pd_extra_check.py` | F PDfunction 额外数据哈希核对与 CX2 一致性检查 |
| `validation/research_replication/run_r07.sh`、`README.md` | R07 统一入口和每阶段命令、默认值、环境、证据路径说明 |
| `validation/paper_number_check.py` | 从底层证据复算稿件数值；缺文件或数值不一致时失败 |
| `validation/tests/test_paper_number_check.py` | 覆盖成功路径、缺失证据及篡改预期值的失败路径 |
| `src/app/research/two-stage-ui.js`、`scripts/static/two-stage.html` | 参数盒限制提示行 |
| `docs/R07-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`docs/R03-local-research.md` | R07 文档、71 份文档索引（R07 当时；当前见 `docs/INDEX.md`）、变更记录、验证范围声明与 B3 措辞修正 |
| `validation/__init__.py` | `__version__` 1.4.0 → 1.5.0 |

## 如何构建与测试（macOS / Linux）

```bash
# Node 20.19.0 / npm 10.8.2
npm ci
npm test                      # Node 20.19.0: 由 CI 运行（main 已含 R11/R13/R14 与 R18/R20/R29/R30/R31 等合并轮次；本轮未改 JS）
npm run check:version && npm run audit:data && npm run check:syntax
# 公开克隆缺 data/raw/ 原始 XLSX 时 audit:data 明确报告 BLOCKED 并退出 0；完整审计先 npm run data:acquire:figshare，或加 --require-source 让缺载荷失败
npm run build:web

# Python 3.12.7 / NumPy 1.26.4 / SciPy 1.13.1 / pandas 2.2.2 / pytest 7.4.4
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r validation/requirements-lock.txt   # 精确锁定基线环境（python-reproduce 使用）
pip install -r validation/requirements.txt        # 兼容范围（validate-python 使用）
pytest validation/tests -q    # 731 passed（main 9e06002 基线 711 + R17 新增 20 项；rebase 后复跑）
```

Node 20.19.0 is the exact-reproduction reference for numerical artifacts. A Node 26.4.0 diagnostic produced three byte-identity failures in committed floating-point artifacts; those tests pass under Node 20.19.0. The diagnostic and logs are retained in the inspection archive.

## 复现 R03.1–R19、R15–R17 研究输出

```bash
# R06 生产对齐模拟与真实数据（见 docs/archive/rounds/R06-optimization.md §七）
python validation/research_replication/r06_validation.py --replicates 60 --workers 8 --out <dir>
python validation/research_replication/r06_real_data.py --r-slopes <ext>/foerster_stage1_slopes_r.csv \
    --r-drc <ext>/foerster_drc_r.csv --out <dir>/real
# R07 新增（详见 docs/R07-optimization.md §十）
python validation/research_replication/r07_evidence.py width --replicates 5 --workers 8 --out <dir>
python validation/research_replication/r07_evidence.py mechanism --trials <r06>/r06_trials.csv.gz --out <dir>
python validation/research_replication/r07_box_relaxation.py --workers 8 --out <dir>
python validation/research_replication/r07_tobit.py --out <dir>
python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 8 --out <dir>
python validation/research_replication/r07_wild_bootstrap.py --replicates 10 --B 19 --workers 8 --out <dir>
python validation/research_replication/r07_pd_extra_check.py --pd <PDfunction-Reproduce> --out <dir>
# R08 新增检查（不重跑大模拟）
pytest validation/tests/test_r08_optimization.py -q
python validation/paper_number_check.py --root <R07 报告证据包根目录>
npm run check:syntax
# R09 新增：可选 HC3 profile 区间与 Tobit LOD HC3 覆盖率诊断（seed 20261226，20 重复，800 数据集）
python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 4 --include-hc3 --out <dir>
pytest validation/tests/test_r09_optimization.py -q
# R10 新增检查（不重跑大模拟）
pytest validation/tests/test_r10_optimization.py -q
python -m validation.models.two_stage_regoes validation/datasets/r02_synthetic.csv \
    --method OLS --out /tmp/r10-diag.json --diagnostics
# R11 新增测试（只新增测试，不改实现；详见 docs/archive/rounds/R11-optimization.md）
pytest validation/tests/test_r11_engine_properties.py validation/tests/test_r11_accuracy_properties.py \
  validation/tests/test_r11_replication_scripts.py validation/tests/test_r11_regressions.py -q
node --test scripts/tests/r11-benchmark-lib.test.js scripts/tests/r11-coverage-gate.test.js \
  scripts/tests/r11-scripts-contract.test.js scripts/benchmarks/tests/r11-benchmarks.test.js
npm run test:coverage:lcov && node scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt --report-only
# R13 新增检查（不重跑大模拟）
pytest validation/tests/test_r13_repro_infra.py validation/tests/test_r13_tobit_boundary.py -q
node --test scripts/tests/r13-gate-hardening.test.js
python validation/paper_number_check.py --self-check
# R19 新增测试（只新增测试，不改实现；详见 docs/archive/rounds/R19-optimization.md）
pytest validation/tests/test_r19_engine_fuzz.py validation/tests/test_r19_models_fuzz.py -q
# R15 新增：Tobit 一阶段 opt-in 稳健 SE / σ floor / 退化守卫（默认路径不变）
pytest validation/tests/test_r15_optimization.py -q
python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 3 \
    --tobit-se observed --tobit-guard drop_sigma_bound_or_high_cens --max-censored-fraction 0.8 --out <dir>
# R16 新增检查（不重跑大模拟；全量模拟见 docs/archive/rounds/R16-optimization.md §八）
pytest validation/tests/test_r16_optimization.py -q
python -m validation.models.two_stage_regoes validation/datasets/r02_synthetic.csv \
    --method OLS --out /tmp/r16-boundary.json --boundary-intervals
python validation/research_replication/r16_boundary_simulation.py \
    --replicates 100 --workers 2 --out ~/.capy/work/r16/C/full
# R17 新增检查（热路径优化，默认输出逐字节不变；全量基准见 docs/archive/rounds/R17-optimization.md §五）
pytest validation/tests/test_r17_optimization.py -q
python -m validation.models.two_stage_regoes validation/datasets/r02_synthetic.csv \
    --method OLS --out /tmp/r17-ols.json
```

种子（仅列主模拟种子；另有 20261221、20261240、20261250 等脚本内种子，见各脚本）：R03.1 20261220；R03.2 20261222；R03.3 20261223；R03.4 20261224；R03.5 20261225；R05 20261226；R06 20261226（模拟）/ 20261229（优化器压力）；R07 20261226（宽度/机制/lod 复用 R06 数据集种子）、20261229（压力）、20261231（wild bootstrap 重抽）；R08 不新增模拟种子，沿用 R07 种子（Mammen 修正仍用 bootstrap seed 20261231）；R09 不新增模拟种子，沿用 R07 的 20261226（Tobit LOD 基线/确认性/独立块）；R10 不新增模拟种子，沿用既有夹具与种子；R11 不新增模拟种子，新增测试全部使用固定种子（Python `default_rng`/`Xoshiro128SS`，JS mulberry32/`createRandom`）；R13 不新增模拟种子，provenance 记录 `refit_seed=20261240`、`boot_seed=20261231`、`B=19/99`、`stress_problems=240`；R19 不新增模拟种子，随机循环使用固定种子（`np.random.default_rng`）；R15 不新增模拟种子，沿用 R07 的 20261226（Tobit LOD 基线/opt-in 候选对比）；R16 新增边界模拟种子 20261227（9 场景，OLS，m=8，21 浓度）；R17 不新增模拟种子，沿用既有夹具与种子（新增测试使用固定种子，`profile.py` 基线用 seed 424242）。各脚本按单元写 checkpoint，可断点续跑。

## 科学论文

作者为 Kengo Kubota。英文论文 PDF、Typst 源码及所需图像保存在 `paper/`。使用 Typst 0.15.1，从该目录运行 `typst compile --diagnostic-format short main.typ main.pdf`。投稿仍需补充单位、通信邮箱、作者声明、目标期刊及归档 DOI 等作者输入；完整数值证据、执行日志和验收台账随检查材料单独归档。
