# 文档索引 / Documentation index

适用版本：应用 `6.2.4` / 分析 `2.2.0` / 教学核心 `2.0.0` / 验证程序 `1.9.0`（R14 已升 1.9.0，R15/R16/R17 保持 1.9.0；R11/R12/R13 保持 1.8.0）。
本索引覆盖 `docs/` 下 77 份顶层 Markdown 文档（含本索引），以及 `docs/archive/rounds/` 下 33 份 R 系列历史归档文档、`docs/research/` 与 `docs/provenance/` 的子目录文档。每份文档一行说明，并标注状态：**现行**（当前有效）、**历史记录**（某轮交付/基线，保留不改写）、**预注册**（先于分析的冻结协议）、**草稿**（未发送/未执行）。

> **R 系列文档整理（2026-12-27 / 2026-12-28）**：第一批（C5，2026-12-27）把 R03.1–R03.4、R04–R06、R08–R10、R13、R18–R20、R22–R33 共 26 份历史轮次报告移至 [`docs/archive/rounds/`](./archive/rounds/)；第二批（R58，2026-12-28）把已被取代的 R11、R12、R14、R15、R16、R17 与 R21 提案共 7 份移入同一目录，合计 33 份。内容保留、仅更新路径引用；`R03-local-research.md`（现行使用手册）、`R07-optimization.md`（`validation/paper_number_check.py` 直接读取的冻结证据）、`R44-m1-benchmark-comparison.md`（6.2.3 M1 证据）、`R49-m2-tobit-calibration.md`（6.2.3 M2 证据）、`R50-m4-misspecification.md`（6.2.3 M4 证据）与 `R57-m5-interval-width.md`（6.2.3 审阅整改 P0-2 区间宽度证据）保留在 `docs/` 顶层。冻结证据（`docs/provenance/`、`docs/research/`、`docs/claims-ledger.md`、`docs/coverage-report.md`、预注册设计文档、发布说明等）未移动、未删除。新增 [`validation-baselines.md`](./validation-baselines.md) 记录逐字节/容差基线、CI 平台矩阵与更新方法。

## 推荐阅读顺序

### 1. 新人（先理解项目与边界，约 1 小时）

| 顺序 | 文档 | 一句话说明 | 状态 |
| ---: | --- | --- | --- |
| 1 | [project-overview.md](./project-overview.md) | 项目定位、Learn/Sandbox 与 Research Workspace 两个工作区、版本与证据边界。 | 现行 |
| 2 | [architecture.md](./architecture.md) | 本地优先架构、科学核心/分析层/界面分层与数据流。 | 现行 |
| 3 | [scientific-core.md](./scientific-core.md) | 教学科学核心 `2.0.0` 的方程、单位、参数与版本契约。 | 现行 |
| 4 | [limitations.md](./limitations.md) | 能声称/不能声称的边界、验证范围声明与未完成验证。 | 现行 |
| 5 | [interactive-app.md](./interactive-app.md) | Learn / Sandbox 浏览器应用的定位、启动与 L1 证据等级。 | 现行 |
| 6 | [cli.md](./cli.md) | 终端前端 `ecolab` 的命令、输出与与浏览器共享科学核心的约束。 | 现行 |
| 7 | [research-workspace.md](./research-workspace.md) | `#/research` 真实数据 QC、拟合、CV、敏感性与回放契约。 | 现行 |
| 8 | [research-method-evidence.md](./research-method-evidence.md) | 论文方法、项目实现与当前数据支持结论的三者区分。 | 现行 |

### 2. 使用者（运行、导出、解释结果）

| 顺序 | 文档 | 一句话说明 | 状态 |
| ---: | --- | --- | --- |
| 9 | [R03-local-research.md](./R03-local-research.md) | 本地两阶段 Regoes 界面/HTTP 服务的使用手册与 R03.1–R07 增补说明。 | 现行 |
| 10 | [parameter-precision.md](./parameter-precision.md) | 参数精度诊断：五点网格假象、求根端点与相关残差敏感性区间。 | 现行 |
| 11 | [external-model-test.md](./external-model-test.md) | 两份外部数据上的预测带与模型选择行为测试（非独立生物学验证）。 | 现行 |
| 12 | [prediction-band-coverage.md](./prediction-band-coverage.md) | 整轨迹预测带的边际/条件覆盖率、可交换边界与跨轮次/跨培养基结果。 | 现行 |
| 13 | [portfolio-case-study.md](./portfolio-case-study.md) | 可用于简历/作品集的项目介绍草稿与真实结果引用口径。 | 现行 |
| 14 | [data-intake-checklist.md](./data-intake-checklist.md) | 任何外部数据进入 `data/` 或 `validation/` 前的逐项准入清单。 | 现行 |
| 15 | [deployment.md](./deployment.md) | 静态站点构建与部署方式。 | 现行 |

### 3. 验证者（复现研究、核对数字与外部对照）

| 顺序 | 文档 | 一句话说明 | 状态 |
| ---: | --- | --- | --- |
| 16 | [R07-optimization.md](./R07-optimization.md) | R07：文档卫生、证据呈现修正、参数盒越界标记、可选 Tobit 一阶段、wild bootstrap 评估、PDfunction 额外数据核对。 | 历史记录（R07 轮） |
| 17 | [changelog.md](./changelog.md) | 各版本（R03–R33 与 R21，含 R17）变更记录与未发布条目。 | 现行 |
| 18 | [claims-ledger.md](./claims-ledger.md) | 被多处引用数字的逐字定义、产出脚本、复算命令与状态台账。 | 现行 |
| 19 | [coverage-report.md](./coverage-report.md) | Node 内置代码覆盖率逐文件报告与未加载文件白名单说明。 | 现行 |
| 20 | [accuracy-report.md](./accuracy-report.md) | B0–B5 精准度改进汇总报告（不改 `src/`/版本/黄金示例）。 | 历史记录（B 线） |
| 21 | [accuracy-roadmap.md](./accuracy-roadmap.md) | 四条精度目标与冻结基线（B0），后续 B 线比较的唯一基线。 | 历史记录（B0 冻结） |
| 22 | [current-precision-status.md](./current-precision-status.md) | 2026-12-06 的精度状态与改进路径快照。 | 历史记录（6.2.1 早期） |
| 23 | [precision-closing-report.md](./precision-closing-report.md) | 精度收口：能声称/不能声称的一页表。 | 历史记录（收口） |
| 24 | [precision-limit-report.md](./precision-limit-report.md) | 精度为何停在 0.0087：算法、数据与使用率的修订记录。 | 历史记录（含 2026-12-03 修订） |
| 25 | [precision-two-kinds.md](./precision-two-kinds.md) | 预测精度与参数精度的区分（V2 共线脊剖面结果）。 | 历史记录（V 线） |
| 26 | [sigma-audit.md](./sigma-audit.md) | σ 估计的来源审计（T1）与 B2a/B2b 重评结果。 | 历史记录（T 线） |
| 27 | [sigma-audit-design.md](./sigma-audit-design.md) | σ 审计与 B2a/B2b 重评的预注册协议。 | 预注册（历史） |
| 28 | [reproducibility-design.md](./reproducibility-design.md) | 复现检查的口径（结构 + 容差，X6）。 | 现行 |
| 29 | [research-upgrade-plan.md](./research-upgrade-plan.md) | 2026-09-07 批准的 evidence-led 研究升级实施计划。 | 历史记录（计划） |
| 30 | [experimental-design-accuracy.md](./experimental-design-accuracy.md) | B7 精准度实验设计建议（只给建议，不改代码/参数）。 | 历史记录（B 线） |
| 31 | [data-inventory-accuracy.md](./data-inventory-accuracy.md) | B1 精准度数据清单：每个数据集能/不能回答什么。 | 历史记录（B 线） |
| 32 | [n0-information.md](./n0-information.md) | B2a 外部 N0 信息价值分析。 | 历史记录（B 线） |
| 33 | [hierarchical-few-curve.md](./hierarchical-few-curve.md) | B3 层次先验少曲线预测：不通过的结果记录。 | 历史记录（B 线） |
| 34 | [bridging-correction.md](./bridging-correction.md) | B9 轮间桥接修正结果（零下载、按预注册口径）。 | 历史记录（B 线） |
| 35 | [bridging-correction-design.md](./bridging-correction-design.md) | B9 轮间桥接修正预注册协议。 | 预注册（历史） |
| 36 | [composition-model-design.md](./composition-model-design.md) | B11 组成→生长参数零样本模型预注册协议。 | 预注册（历史） |
| 37 | [builtin-generalisation.md](./builtin-generalisation.md) | X3 内置开发集分数泛化范围核对（描述性）。 | 历史记录（X 线） |
| 38 | [deposit-structure.md](./deposit-structure.md) | B8 沉积整体结构（零下载、机器可读 JSON 生成）。 | 历史记录（B 线） |
| 39 | [data-candidate-review.md](./data-candidate-review.md) | 真实数据候选与准入审查（2026-09-07，应用 6.0.0）。 | 历史记录（6.0.0） |
| 40 | [data-license-note.md](./data-license-note.md) | 数据许可事实与三个处置选项（只做判断，不执行撤回）。 | 现行 |
| 41 | [option-b-runbook.md](./option-b-runbook.md) | 选项 B 撤回派生子集的执行手册（未执行）。 | 草稿/未执行 |
| 42 | [author-licence-request.md](./author-licence-request.md) | 致原作者的许可与数据说明询问草稿（未发送）。 | 草稿（未发送） |
| 43 | [data-request-letters.md](./data-request-letters.md) | 数据请求信草稿（未发送）。 | 草稿（未发送） |
| 44 | [pd-data-matrix.md](./pd-data-matrix.md) | B12 药效数据矩阵远程核查（未下载数据）。 | 历史记录（B 线） |
| 45 | [peak-decline.md](./peak-decline.md) | W3 峰后下降描述性普查。 | 历史记录（W 线） |
| 46 | [w2-smoothing-vs-shape.md](./w2-smoothing-vs-shape.md) | W2 平滑 vs 形状结果。 | 历史记录（W 线） |
| 47 | [w1-w3-design.md](./w1-w3-design.md) | W1–W3 补完项/平滑/峰后下降预注册。 | 预注册（历史） |
| 48 | [shared-n0.md](./shared-n0.md) | B10 共享接种量 N0 结果。 | 历史记录（B 线） |
| 49 | [shared-n0-design.md](./shared-n0-design.md) | B10 共享 N0 前提核查与预注册协议。 | 预注册（历史） |
| 50 | [partial-pooling-n0.md](./partial-pooling-n0.md) | T2b N0 约束值 τ 扫描结果。 | 历史记录（T 线） |
| 51 | [shape-model-report.md](./shape-model-report.md) | V1 模型形状研究结果。 | 历史记录（V 线） |
| 52 | [shape-model-proposal.md](./shape-model-proposal.md) | V1 形状模型提案（未实施）。 | 历史记录（提案） |
| 53 | [shape-model-design.md](./shape-model-design.md) | V1 模型形状研究预注册协议。 | 预注册（历史） |
| 54 | [ridge-profile-design.md](./ridge-profile-design.md) | V2 共线脊剖面预注册协议。 | 预注册（历史） |
| 55 | [kill-fit-diagnostics-2026-11-19.md](./kill-fit-diagnostics-2026-11-19.md) | 2026-11-19 杀菌曲线拟合诊断与坐标变换决定记录。 | 历史记录（运行笔记） |
| 56 | [kill-unit-identifiability-2026-11-25.md](./kill-unit-identifiability-2026-11-25.md) | 2026-11-25 逐浓度组生长率可识别性运行笔记（旧边界 `[-12,2]`）。 | 历史记录（运行笔记） |
| 57 | [kill-workflow-v6-contract.md](./kill-workflow-v6-contract.md) | Kill workflow v6 输出与分析契约（converged/boundary/identifiability 分离）。 | 现行 |
| 58 | [coverage-change-design.md](./coverage-change-design.md) | 两项覆盖率相关待决设计（仅设计，未实现）。 | 设计（未实现） |

### 4. 维护者（版本、发布、数据与架构维护）

| 顺序 | 文档 | 一句话说明 | 状态 |
| ---: | --- | --- | --- |
| 59 | [maintenance.md](./maintenance.md) | 版本策略、维护流程与数据更新规则。 | 现行 |
| 60 | [test-suites.md](./test-suites.md) | Node 与 Python 测试的快速集/完整集入口、预期耗时与 release.test.js 拆分说明。 | 现行 |
| 61 | [release-checklist.md](./release-checklist.md) | 发布检查表与未发布变更范围。 | 现行 |
| 62 | [release-notes-6.2.4.md](./release-notes-6.2.4.md) | 6.2.4 应用级版本升级说明（版本契约同步 + 6.2.3 审阅整改：checker 扩展、M5 区间宽度实验、测试容差策略、ruff 门禁/文档归档、论文措辞与表号）。 | 现行（发布说明） |
| 63 | [release-notes-6.2.3.md](./release-notes-6.2.3.md) | 6.2.3 应用级版本升级说明（纯版本契约同步；无模型/参数/数据变化）。 | 历史记录（发布说明） |
| 64 | [release-notes-6.2.2.md](./release-notes-6.2.2.md) | 6.2.2 应用级发布说明（首屏 JS 优化与版本契约同步；无模型/参数/数据变化）。 | 历史记录（发布说明） |
| 65 | [release-notes-6.2.1.md](./release-notes-6.2.1.md) | 6.2.1 应用级发布说明（无模型/参数/数据变化）。 | 历史记录（发布说明） |
| 66 | [release-notes-6.2.0.md](./release-notes-6.2.0.md) | 6.2.0 发布说明（导入/溯源与分析 2.2.0 精度更新）。 | 历史记录（发布说明） |
| 67 | [release-notes-6.1.0.md](./release-notes-6.1.0.md) | 6.1.0 发布说明（拟合状态、预测带与诊断）。 | 历史记录（发布说明） |
| 68 | [release-notes-analysis-2.2.0.md](./release-notes-analysis-2.2.0.md) | 分析引擎 2.2.0 发布说明（轮廓端点求根与依赖敏感区间）。 | 历史记录（发布说明） |
| 69 | [analysis-plan.md](./analysis-plan.md) | 两阶段 Regoes 引擎统计性能与边界的冻结分析计划（2026-12-21，非外部预注册）。 | 预注册（分析计划） |
| 70 | [deviations.md](./deviations.md) | 冻结后偏差与勘误记录（D-01 起，含 R06 朴素 LOD 基线更正）。 | 现行 |
| 71 | [release-notes-6.0.0.md](./release-notes-6.0.0.md) | 6.0.0 发布说明（分层升级、研究工作区与证据表达）。 | 历史记录（发布说明） |
| 72 | [R44-m1-benchmark-comparison.md](./R44-m1-benchmark-comparison.md) | R44 M1：同数据基准对比（Foerster 时间杀菌与 BW25113 OD；独立 SciPy、R nls/censReg/drc、pyPESTO、PhysioFit；数值基准 vs 功能对比 vs not assessed）。 | 现行（6.2.3 M1 证据） |
| 73 | [R49-m2-tobit-calibration.md](./R49-m2-tobit-calibration.md) | R49 M2：Tobit 校准预注册改进实验（校准块 500–519 选方法、冻结、独立验证块 600–619 评估；`drop_high_cens_0.75` 验证块边缘 0.9603、联合 0.8950、边界条件边缘 0.9586；m=5 与联合覆盖仍低于 0.95）。 | 现行（6.2.3 M2 证据） |
| 74 | [R50-m4-misspecification.md](./R50-m4-misspecification.md) | R50 M4：模型误设下的覆盖率与边界率（两阶段 Regoes 引擎；方差随浓度增长与浓度响应形状偏离；同构基线对比；全部场景与方法结果）。 | 现行（6.2.3 M4 证据） |
| 75 | [validation-baselines.md](./validation-baselines.md) | 验证基线：逐字节 JSON SHA（macOS arm64 + 锁定栈）与跨平台数值容差基线的位置、CI 矩阵与更新方法。 | 现行 |
| 76 | [R57-m5-interval-width.md](./R57-m5-interval-width.md) | R57 P0-2：新块 700–719 Tobit 区间宽度预注册实验（`drop_high_cens_0.75` 边缘 0.9653、联合 0.9038、中位宽度比 1.1365、贴边率 0.5372、非贴边覆盖 0.9568；`psiMin` 96.6% 贴边、非贴边覆盖 0.5926）。 | 现行（6.2.3 审阅整改 P0-2 证据） |

### 5. R 系列历史归档（`docs/archive/rounds/`，33 份）

以下文档为已合并轮次的历史交付/基线记录，按轮次编号排列；内容保留不改写，仅把路径引用更新为归档位置。完整集测试与发布审计仍会检查这些文档的本地链接。

| 顺序 | 文档 | 一句话说明 | 状态 |
| ---: | --- | --- | --- |
| A1 | [R03.1-upgrade.md](./archive/rounds/R03.1-upgrade.md) | R03.1：新增 `adaptive-eb` 方法、扩大覆盖率和参数恢复研究。 | 历史记录（R03 轮；归档） |
| A2 | [R03.2-upgrade.md](./archive/rounds/R03.2-upgrade.md) | R03.2：10 000 数据集校准/验证拆分与 `adaptive-eb` 公式评估。 | 历史记录（R03 轮；归档） |
| A3 | [R03.3-upgrade.md](./archive/rounds/R03.3-upgrade.md) | R03.3：6 真值 × 6 样本量 × 3 结构 16 200 数据集与 99% 校准阈值。 | 历史记录（R03 轮；归档） |
| A4 | [R03.4-upgrade.md](./archive/rounds/R03.4-upgrade.md) | R03.4：8 真值 × 7 样本量 × 4 噪声结构 44 800 数据集的覆盖率研究。 | 历史记录（R03 轮；归档） |
| A5 | [R04-optimization.md](./archive/rounds/R04-optimization.md) | R04：两阶段引擎大优化（解析 Jacobian、limma EB、轮廓端点、R03.5 验证）。 | 历史记录（R04 轮；归档） |
| A6 | [R05-optimization.md](./archive/rounds/R05-optimization.md) | R05：全代码复审与两阶段引擎强度优化（稳健 EB、mHK、HC3、轮廓区间、外部 R 对照）。 | 历史记录（R05 轮；归档） |
| A7 | [R06-optimization.md](./archive/rounds/R06-optimization.md) | R06：同行专家视角再审查（代数起点、同时区间、一阶段诊断、DL 分母、Foerster 真实数据、21 600 数据集模拟）。 | 历史记录（R06 轮；归档） |
| A8 | [R08-optimization.md](./archive/rounds/R08-optimization.md) | R08：验证程序与复现基础设施强度优化（脚本修正、测试强度、环境锁定、文档准确性；不改 JS 应用/科学核心）。 | 历史记录（R08 轮；归档） |
| A9 | [R09-optimization.md](./archive/rounds/R09-optimization.md) | R09：统计覆盖率提升——Tobit 一阶段可选 HC3 profile 区间校准（默认路径不变；新增测试与 HC3 覆盖率模拟复现）。 | 历史记录（R09 轮；归档） |
| A10 | [R10-optimization.md](./archive/rounds/R10-optimization.md) | R10（已合并轮）：算法与数值稳健性——profile-likelihood 端点求根稳健性、Raue 2009 可识别性/收敛诊断（opt-in `--diagnostics`）、极端权重/方差数值守卫；默认路径输出逐字节不变。 | 历史记录（R10 轮；归档） |
| A11 | [R11-optimization.md](./archive/rounds/R11-optimization.md) | R11（已合并轮）：测试强度与代码覆盖率（只新增 Python/JS 测试、覆盖率基线计数对齐；不改实现/版本）。 | 历史记录（R11 轮；归档） |
| A12 | [R12-optimization.md](./archive/rounds/R12-optimization.md) | R12（已合并轮）：文档与证据一致性修正（H1–H9、M1–M30；只改文档/注释，M10 经 Captain 授权只改 claims-ledger `citedIn` 并重新生成；不改代码逻辑/论文数值/版本号）。 | 历史记录（R12 轮；归档） |
| A13 | [R13-optimization.md](./archive/rounds/R13-optimization.md) | R13（已合并轮）：可复现基础设施与 CI 门禁（Python 3.12.7 + lock、provenance、覆盖率门禁加固；不改 JS 应用/科学核心）。 | 历史记录（R13 轮；归档） |
| A14 | [R14-optimization.md](./archive/rounds/R14-optimization.md) | R14（堆叠基线轮）：脚本缺陷修复（xlsx-reader / isMain / benchmark 等号选项 / serve-static / k-shot spread / coverage-gate 核对；不改 JS 应用/科学核心）。 | 历史记录（R14 轮；归档） |
| A15 | [R15-optimization.md](./archive/rounds/R15-optimization.md) | R15（更早轮次）：Tobit 一阶段可选稳健 SE（sandwich/HC1/HC2/HC3/BHHH）、σ 下界与退化拟合守卫（默认路径不变；新增测试与 800 数据集覆盖率/宽度/耗时对比）。 | 历史记录（R15 轮；归档） |
| A16 | [R16-optimization.md](./archive/rounds/R16-optimization.md) | R16（上一轮）：边界参数单侧阈值区间与 profile 形状分类（opt-in `--boundary-intervals`、`boundary_profile_intervals`、`boundary_thresholds`、`shape_class`/`non_identifiability`）；默认路径与 R10 诊断既有键（`hc3_intervals=False` 时）不变。 | 历史记录（R16 轮；归档） |
| A17 | [R17-optimization.md](./archive/rounds/R17-optimization.md) | R17：Python 引擎热路径性能优化（共享 predict/model_jac 中间量、代数起点不变量提升、profile 缓存与预分配、REML 缓存、OD 轮廓预计算；默认输出逐字节不变；新增 20 项测试）。 | 历史记录（R17 轮；归档） |
| A18 | [R18-optimization.md](./archive/rounds/R18-optimization.md) | R18（已合并轮）：`src/analysis` 与 `src/app/research` 分支覆盖补强（只新增 158 项 JS 测试，不改实现/版本）。 | 历史记录（R18 轮；归档） |
| A19 | [R19-optimization.md](./archive/rounds/R19-optimization.md) | R19（已合并轮）：Python 引擎属性与模糊测试——新增 52 项带固定种子的属性/模糊测试，记录 75 项缺陷/输入校验缺口（只新增测试，不改实现与版本）。 | 历史记录（R19 轮；归档） |
| A20 | [R20-optimization.md](./archive/rounds/R20-optimization.md) | R20（已合并轮）：`src/cli`/`src/model`/`src/experiment`/`src/registry`/`src/app/export.js` 测试补强（只新增 147 项 JS 测试）。 | 历史记录（R20 轮；归档） |
| A21 | [R21-6.2.2-proposal.md](./archive/rounds/R21-6.2.2-proposal.md) | R21：应用 6.2.2 升级提案——B4 直接导入、可选懒加载 controller、版本契约同步与验证记录。 | 历史记录（R21 提案；归档） |
| A22 | [R22-optimization.md](./archive/rounds/R22-optimization.md) | R22（已合并轮）：构建与检查脚本性能优化（输出逐字节不变）。 | 历史记录（R22 轮；归档） |
| A23 | [R23-optimization.md](./archive/rounds/R23-optimization.md) | R23（已合并轮）：覆盖率门禁晋升准备（report-only → blocking 差距清单与步骤，未应用 blocking 改动）。 | 历史记录（R23 轮；归档） |
| A24 | [R24-optimization.md](./archive/rounds/R24-optimization.md) | R24（已合并轮）：Python 验证脚本测试补强（只新增 97 项测试，不改实现/版本）。 | 历史记录（R24 轮；归档） |
| A25 | [R25-optimization.md](./archive/rounds/R25-optimization.md) | R25（已合并轮）：CI 工作流与供应链加固（actions SHA 固定、permissions 最小化、timeout、concurrency、persist-credentials）。 | 历史记录（R25 轮；归档） |
| A26 | [R26-optimization.md](./archive/rounds/R26-optimization.md) | R26（已合并轮）：测试运行速度优化（npm test 与 pytest validation）。 | 历史记录（R26 轮；归档） |
| A27 | [R27-optimization.md](./archive/rounds/R27-optimization.md) | R27（已合并轮）：版本契约与发布哈希回归测试（只新增测试，不改实现）。 | 历史记录（R27 轮；归档） |
| A28 | [R28-optimization.md](./archive/rounds/R28-optimization.md) | R28（已合并轮）：scripts/ 与 validation/ 死代码与重复代码清理（不新增功能）。 | 历史记录（R28 轮；归档） |
| A29 | [R29-optimization.md](./archive/rounds/R29-optimization.md) | R29（已合并轮）：文档命令与示例可运行性验证（只读审计 + 17 项冒烟测试）。 | 历史记录（R29 轮；归档） |
| A30 | [R30-optimization.md](./archive/rounds/R30-optimization.md) | R30（已合并轮）：`src/app` 与 `src/app/workers` 分支覆盖补强（只新增 56 项 JS 测试）。 | 历史记录（R30 轮；归档） |
| A31 | [R31-optimization.md](./archive/rounds/R31-optimization.md) | R31（已合并轮）：`scripts/lib` 与 `scripts/benchmarks` 剩余分支覆盖补强（只新增 46 项测试）。 | 历史记录（R31 轮；归档） |
| A32 | [R32-optimization.md](./archive/rounds/R32-optimization.md) | R32（已合并轮）：`validation/accuracy/*` 未覆盖行与分支补强（只新增 99 项测试，不改实现/版本）。 | 历史记录（R32 轮；归档） |
| A33 | [R33-optimization.md](./archive/rounds/R33-optimization.md) | R33（已合并轮）：`validation/models` 其余模块分支覆盖补强（只新增 24 项测试）。 | 历史记录（R33 轮；归档） |

> 注：上表 1–76 行覆盖 `docs/` 下 76 份顶层文档（不含本索引）；加上本索引共 77 份顶层文档。`docs/archive/rounds/` 另有 33 份归档文档（A1–A33）。`docs/` 下另有：
> - [research/2026-11-26-bw25113-expanded-real-data-validation.md](./research/2026-11-26-bw25113-expanded-real-data-validation.md) — 2026-11-26 BW25113 扩展真实数据验证记录（历史）。
> - [research/2026-11-26-bw25113-growth-r-crosscheck.md](./research/2026-11-26-bw25113-growth-r-crosscheck.md) — 2026-11-26 BW25113 生长曲线 R 交叉核对记录（历史）。
> - [provenance/README.md](./provenance/README.md) — 数据许可与来源取证（2026-12-10 原始响应与 MANIFEST）。

## 按状态汇总

- **现行**：project-overview、architecture、scientific-core、limitations、interactive-app、cli、research-workspace、research-method-evidence、R03-local-research、parameter-precision、external-model-test、prediction-band-coverage、portfolio-case-study、data-intake-checklist、deployment、changelog、claims-ledger、coverage-report、reproducibility-design、data-license-note、kill-workflow-v6-contract、maintenance、test-suites、release-checklist、release-notes-6.2.4、deviations、R44-m1-benchmark-comparison、R49-m2-tobit-calibration、R50-m4-misspecification、validation-baselines、R57-m5-interval-width。
- **历史记录**：R03.1–R03.4、R04–R06、R08–R17、R18–R33 优化文档与 R21 提案（其中 33 份归档于 `docs/archive/rounds/`；R07 保留在顶层作为冻结证据）、各发布说明、B/T/V/W/X 线结果与预注册、运行笔记、6.2.1 早期状态快照等（上表已逐行标注）。
- **预注册**：analysis-plan、sigma-audit-design、bridging-correction-design、composition-model-design、w1-w3-design、shared-n0-design、shape-model-design、ridge-profile-design。
- **草稿/未执行**：author-licence-request、data-request-letters、option-b-runbook、coverage-change-design。
