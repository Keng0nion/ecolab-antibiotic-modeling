# 文档索引 / Documentation index

适用版本：应用 `6.2.1` / 分析 `2.2.0` / 教学核心 `2.0.0` / 验证程序 `1.9.0`（R14 已升 1.9.0，R15/R16/R17 保持 1.9.0；R11/R12/R13 保持 1.8.0）。
本索引覆盖 `docs/` 下 96 份顶层 Markdown 文档（含本索引），以及 `docs/research/` 与 `docs/provenance/` 的子目录文档。每份文档一行说明，并标注状态：**现行**（当前有效）、**历史记录**（某轮交付/基线，保留不改写）、**预注册**（先于分析的冻结协议）、**草稿**（未发送/未执行）。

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
| 16 | [R17-optimization.md](./R17-optimization.md) | **R17 本轮**：Python 引擎热路径性能优化（共享 predict/model_jac 中间量、代数起点不变量提升、profile 缓存与预分配、REML 缓存、OD 轮廓预计算；默认输出逐字节不变；新增 20 项测试）。 | 现行 |
| 17 | [R16-optimization.md](./R16-optimization.md) | R16（上一轮）：边界参数单侧阈值区间与 profile 形状分类（opt-in `--boundary-intervals`、`boundary_profile_intervals`、`boundary_thresholds`、`shape_class`/`non_identifiability`）；默认路径与 R10 诊断既有键（`hc3_intervals=False` 时）不变。 | 现行 |
| 18 | [R15-optimization.md](./R15-optimization.md) | R15（更早轮次）：Tobit 一阶段可选稳健 SE（sandwich/HC1/HC2/HC3/BHHH）、σ 下界与退化拟合守卫（默认路径不变；新增测试与 800 数据集覆盖率/宽度/耗时对比）。 | 现行 |
| 19 | [R14-optimization.md](./R14-optimization.md) | R14（堆叠基线轮）：脚本缺陷修复（xlsx-reader / isMain / benchmark 等号选项 / serve-static / k-shot spread / coverage-gate 核对；不改 JS 应用/科学核心）。 | 现行 |
| 20 | [R12-optimization.md](./R12-optimization.md) | R12（已合并轮）：文档与证据一致性修正（H1–H9、M1–M30；只改文档/注释，M10 经 Captain 授权只改 claims-ledger `citedIn` 并重新生成；不改代码逻辑/论文数值/版本号）。 | 现行 |
| 21 | [R11-optimization.md](./R11-optimization.md) | R11（已合并轮）：测试强度与代码覆盖率（只新增 Python/JS 测试、覆盖率基线计数对齐；不改实现/版本）。 | 现行 |
| 22 | [R13-optimization.md](./R13-optimization.md) | R13（已合并轮）：可复现基础设施与 CI 门禁（Python 3.12.7 + lock、provenance、覆盖率门禁加固；不改 JS 应用/科学核心）。 | 历史记录（R13 轮） |
| 23 | [R19-optimization.md](./R19-optimization.md) | R19（已合并轮）：Python 引擎属性与模糊测试——新增 52 项带固定种子的属性/模糊测试，记录 75 项缺陷/输入校验缺口（只新增测试，不改实现与版本）。 | 历史记录（R19 轮） |
| 24 | [R10-optimization.md](./R10-optimization.md) | R10（已合并轮）：算法与数值稳健性——profile-likelihood 端点求根稳健性、Raue 2009 可识别性/收敛诊断（opt-in `--diagnostics`）、极端权重/方差数值守卫；默认路径输出逐字节不变。 | 历史记录（R10 轮） |
| 25 | [R09-optimization.md](./R09-optimization.md) | R09：统计覆盖率提升——Tobit 一阶段可选 HC3 profile 区间校准（默认路径不变；新增测试与 HC3 覆盖率模拟复现）。 | 历史记录（R09 轮） |
| 26 | [R08-optimization.md](./R08-optimization.md) | R08：验证程序与复现基础设施强度优化（脚本修正、测试强度、环境锁定、文档准确性；不改 JS 应用/科学核心）。 | 历史记录（R08 轮） |
| 27 | [R07-optimization.md](./R07-optimization.md) | R07：文档卫生、证据呈现修正、参数盒越界标记、可选 Tobit 一阶段、wild bootstrap 评估、PDfunction 额外数据核对。 | 历史记录（R07 轮） |
| 28 | [R06-optimization.md](./R06-optimization.md) | R06：同行专家视角再审查（代数起点、同时区间、一阶段诊断、DL 分母、Foerster 真实数据、21 600 数据集模拟）。 | 历史记录（R06 轮） |
| 29 | [R05-optimization.md](./R05-optimization.md) | R05：全代码复审与两阶段引擎强度优化（稳健 EB、mHK、HC3、轮廓区间、外部 R 对照）。 | 历史记录（R05 轮） |
| 30 | [R04-optimization.md](./R04-optimization.md) | R04：两阶段引擎大优化（解析 Jacobian、limma EB、轮廓端点、R03.5 验证）。 | 历史记录（R04 轮） |
| 31 | [R03.4-upgrade.md](./R03.4-upgrade.md) | R03.4：8 真值 × 7 样本量 × 4 噪声结构 44 800 数据集的覆盖率研究。 | 历史记录（R03 轮） |
| 32 | [R03.3-upgrade.md](./R03.3-upgrade.md) | R03.3：6 真值 × 6 样本量 × 3 结构 16 200 数据集与 99% 校准阈值。 | 历史记录（R03 轮） |
| 33 | [R03.2-upgrade.md](./R03.2-upgrade.md) | R03.2：10 000 数据集校准/验证拆分与 `adaptive-eb` 公式评估。 | 历史记录（R03 轮） |
| 34 | [R03.1-upgrade.md](./R03.1-upgrade.md) | R03.1：新增 `adaptive-eb` 方法、扩大覆盖率和参数恢复研究。 | 历史记录（R03 轮） |
| 35 | [changelog.md](./changelog.md) | 各版本（R03–R17、R19）变更记录与未发布条目。 | 现行 |
| 36 | [claims-ledger.md](./claims-ledger.md) | 被多处引用数字的逐字定义、产出脚本、复算命令与状态台账。 | 现行 |
| 37 | [coverage-report.md](./coverage-report.md) | Node 内置代码覆盖率逐文件报告与未加载文件白名单说明。 | 现行 |
| 38 | [accuracy-report.md](./accuracy-report.md) | B0–B5 精准度改进汇总报告（不改 `src/`/版本/黄金示例）。 | 历史记录（B 线） |
| 39 | [accuracy-roadmap.md](./accuracy-roadmap.md) | 四条精度目标与冻结基线（B0），后续 B 线比较的唯一基线。 | 历史记录（B0 冻结） |
| 40 | [current-precision-status.md](./current-precision-status.md) | 2026-12-06 的精度状态与改进路径快照。 | 历史记录（6.2.1 早期） |
| 41 | [precision-closing-report.md](./precision-closing-report.md) | 精度收口：能声称/不能声称的一页表。 | 历史记录（收口） |
| 42 | [precision-limit-report.md](./precision-limit-report.md) | 精度为何停在 0.0087：算法、数据与使用率的修订记录。 | 历史记录（含 2026-12-03 修订） |
| 43 | [precision-two-kinds.md](./precision-two-kinds.md) | 预测精度与参数精度的区分（V2 共线脊剖面结果）。 | 历史记录（V 线） |
| 44 | [sigma-audit.md](./sigma-audit.md) | σ 估计的来源审计（T1）与 B2a/B2b 重评结果。 | 历史记录（T 线） |
| 45 | [sigma-audit-design.md](./sigma-audit-design.md) | σ 审计与 B2a/B2b 重评的预注册协议。 | 预注册（历史） |
| 46 | [reproducibility-design.md](./reproducibility-design.md) | 复现检查的口径（结构 + 容差，X6）。 | 现行 |
| 47 | [research-upgrade-plan.md](./research-upgrade-plan.md) | 2026-09-07 批准的 evidence-led 研究升级实施计划。 | 历史记录（计划） |
| 48 | [experimental-design-accuracy.md](./experimental-design-accuracy.md) | B7 精准度实验设计建议（只给建议，不改代码/参数）。 | 历史记录（B 线） |
| 49 | [data-inventory-accuracy.md](./data-inventory-accuracy.md) | B1 精准度数据清单：每个数据集能/不能回答什么。 | 历史记录（B 线） |
| 50 | [n0-information.md](./n0-information.md) | B2a 外部 N0 信息价值分析。 | 历史记录（B 线） |
| 51 | [hierarchical-few-curve.md](./hierarchical-few-curve.md) | B3 层次先验少曲线预测：不通过的结果记录。 | 历史记录（B 线） |
| 52 | [bridging-correction.md](./bridging-correction.md) | B9 轮间桥接修正结果（零下载、按预注册口径）。 | 历史记录（B 线） |
| 53 | [bridging-correction-design.md](./bridging-correction-design.md) | B9 轮间桥接修正预注册协议。 | 预注册（历史） |
| 54 | [composition-model-design.md](./composition-model-design.md) | B11 组成→生长参数零样本模型预注册协议。 | 预注册（历史） |
| 55 | [builtin-generalisation.md](./builtin-generalisation.md) | X3 内置开发集分数泛化范围核对（描述性）。 | 历史记录（X 线） |
| 56 | [deposit-structure.md](./deposit-structure.md) | B8 沉积整体结构（零下载、机器可读 JSON 生成）。 | 历史记录（B 线） |
| 57 | [data-candidate-review.md](./data-candidate-review.md) | 真实数据候选与准入审查（2026-09-07，应用 6.0.0）。 | 历史记录（6.0.0） |
| 58 | [data-license-note.md](./data-license-note.md) | 数据许可事实与三个处置选项（只做判断，不执行撤回）。 | 现行 |
| 59 | [option-b-runbook.md](./option-b-runbook.md) | 选项 B 撤回派生子集的执行手册（未执行）。 | 草稿/未执行 |
| 60 | [author-licence-request.md](./author-licence-request.md) | 致原作者的许可与数据说明询问草稿（未发送）。 | 草稿（未发送） |
| 61 | [data-request-letters.md](./data-request-letters.md) | 数据请求信草稿（未发送）。 | 草稿（未发送） |
| 62 | [pd-data-matrix.md](./pd-data-matrix.md) | B12 药效数据矩阵远程核查（未下载数据）。 | 历史记录（B 线） |
| 63 | [peak-decline.md](./peak-decline.md) | W3 峰后下降描述性普查。 | 历史记录（W 线） |
| 64 | [w2-smoothing-vs-shape.md](./w2-smoothing-vs-shape.md) | W2 平滑 vs 形状结果。 | 历史记录（W 线） |
| 65 | [w1-w3-design.md](./w1-w3-design.md) | W1–W3 补完项/平滑/峰后下降预注册。 | 预注册（历史） |
| 66 | [shared-n0.md](./shared-n0.md) | B10 共享接种量 N0 结果。 | 历史记录（B 线） |
| 67 | [shared-n0-design.md](./shared-n0-design.md) | B10 共享 N0 前提核查与预注册协议。 | 预注册（历史） |
| 68 | [partial-pooling-n0.md](./partial-pooling-n0.md) | T2b N0 约束值 τ 扫描结果。 | 历史记录（T 线） |
| 69 | [shape-model-report.md](./shape-model-report.md) | V1 模型形状研究结果。 | 历史记录（V 线） |
| 70 | [shape-model-proposal.md](./shape-model-proposal.md) | V1 形状模型提案（未实施）。 | 历史记录（提案） |
| 71 | [shape-model-design.md](./shape-model-design.md) | V1 模型形状研究预注册协议。 | 预注册（历史） |
| 72 | [ridge-profile-design.md](./ridge-profile-design.md) | V2 共线脊剖面预注册协议。 | 预注册（历史） |
| 73 | [kill-fit-diagnostics-2026-11-19.md](./kill-fit-diagnostics-2026-11-19.md) | 2026-11-19 杀菌曲线拟合诊断与坐标变换决定记录。 | 历史记录（运行笔记） |
| 74 | [kill-unit-identifiability-2026-11-25.md](./kill-unit-identifiability-2026-11-25.md) | 2026-11-25 逐浓度组生长率可识别性运行笔记（旧边界 `[-12,2]`）。 | 历史记录（运行笔记） |
| 75 | [kill-workflow-v6-contract.md](./kill-workflow-v6-contract.md) | Kill workflow v6 输出与分析契约（converged/boundary/identifiability 分离）。 | 现行 |
| 76 | [coverage-change-design.md](./coverage-change-design.md) | 两项覆盖率相关待决设计（仅设计，未实现）。 | 设计（未实现） |

### 4. 维护者（版本、发布、数据与架构维护）

| 顺序 | 文档 | 一句话说明 | 状态 |
| ---: | --- | --- | --- |
| 77 | [maintenance.md](./maintenance.md) | 版本策略、维护流程与数据更新规则。 | 现行 |
| 78 | [release-checklist.md](./release-checklist.md) | 发布检查表与未发布变更范围。 | 现行 |
| 79 | [release-notes-6.2.1.md](./release-notes-6.2.1.md) | 6.2.1 应用级发布说明（无模型/参数/数据变化）。 | 历史记录（发布说明） |
| 80 | [release-notes-6.2.0.md](./release-notes-6.2.0.md) | 6.2.0 发布说明（导入/溯源与分析 2.2.0 精度更新）。 | 历史记录（发布说明） |
| 81 | [release-notes-6.1.0.md](./release-notes-6.1.0.md) | 6.1.0 发布说明（拟合状态、预测带与诊断）。 | 历史记录（发布说明） |
| 82 | [release-notes-analysis-2.2.0.md](./release-notes-analysis-2.2.0.md) | 分析引擎 2.2.0 发布说明（轮廓端点求根与依赖敏感区间）。 | 历史记录（发布说明） |
| 83 | [analysis-plan.md](./analysis-plan.md) | 两阶段 Regoes 引擎统计性能与边界的冻结分析计划（2026-12-21，非外部预注册）。 | 预注册（分析计划） |
| 84 | [deviations.md](./deviations.md) | 冻结后偏差与勘误记录（D-01 起，含 R06 朴素 LOD 基线更正）。 | 现行 |
| 85 | [R18-optimization.md](./R18-optimization.md) | R18（已合并轮）：`src/analysis` 与 `src/app/research` 分支覆盖补强（只新增 158 项 JS 测试，不改实现/版本）。 | 历史记录（R18 轮） |
| 86 | [R20-optimization.md](./R20-optimization.md) | R20（已合并轮）：`src/cli`/`src/model`/`src/experiment`/`src/registry`/`src/app/export.js` 测试补强（只新增 147 项 JS 测试）。 | 历史记录（R20 轮） |
| 87 | [R23-optimization.md](./R23-optimization.md) | R23（已合并轮）：覆盖率门禁晋升准备（report-only → blocking 差距清单与步骤，未应用 blocking 改动）。 | 历史记录（R23 轮） |
| 88 | [R24-optimization.md](./R24-optimization.md) | R24（已合并轮）：Python 验证脚本测试补强（只新增 97 项测试，不改实现/版本）。 | 历史记录（R24 轮） |
| 89 | [R29-optimization.md](./R29-optimization.md) | R29（已合并轮）：文档命令与示例可运行性验证（只读审计 + 17 项冒烟测试）。 | 历史记录（R29 轮） |
| 90 | [R30-optimization.md](./R30-optimization.md) | R30（已合并轮）：`src/app` 与 `src/app/workers` 分支覆盖补强（只新增 56 项 JS 测试）。 | 历史记录（R30 轮） |
| 91 | [R31-optimization.md](./R31-optimization.md) | R31（已合并轮）：`scripts/lib` 与 `scripts/benchmarks` 剩余分支覆盖补强（只新增 46 项测试）。 | 历史记录（R31 轮） |
| 92 | [R32-optimization.md](./R32-optimization.md) | R32（已合并轮）：`validation/accuracy/*` 未覆盖行与分支补强（只新增 99 项测试，不改实现/版本）。 | 历史记录（R32 轮） |
| 93 | [R33-optimization.md](./R33-optimization.md) | R33（已合并轮）：`validation/models` 其余模块分支覆盖补强（只新增 24 项测试）。 | 历史记录（R33 轮） |
| 94 | [R27-optimization.md](./R27-optimization.md) | R27（已合并轮）：版本契约与发布哈希回归测试（只新增 35 项 JS + 6 项 Python 测试，不改实现/版本）。 | 历史记录（R27 轮） |
| — | [release-notes-6.0.0.md](./release-notes-6.0.0.md) | 6.0.0 发布说明（分层升级、研究工作区与证据表达）。 | 历史记录（发布说明） |

> 注：上表 1–94 行加末行 `release-notes-6.0.0.md` 覆盖 `docs/` 下 95 份顶层文档（不含本索引）；加上本索引共 96 份。`docs/` 下另有：
> - [research/2026-11-26-bw25113-expanded-real-data-validation.md](./research/2026-11-26-bw25113-expanded-real-data-validation.md) — 2026-11-26 BW25113 扩展真实数据验证记录（历史）。
> - [research/2026-11-26-bw25113-growth-r-crosscheck.md](./research/2026-11-26-bw25113-growth-r-crosscheck.md) — 2026-11-26 BW25113 生长曲线 R 交叉核对记录（历史）。
> - [provenance/README.md](./provenance/README.md) — 数据许可与来源取证（2026-12-10 原始响应与 MANIFEST）。

## 按状态汇总

- **现行**：project-overview、architecture、scientific-core、limitations、interactive-app、cli、research-workspace、research-method-evidence、R03-local-research、parameter-precision、external-model-test、prediction-band-coverage、portfolio-case-study、data-intake-checklist、deployment、R17-optimization、R16-optimization、R15-optimization、R14-optimization、R12-optimization、R11-optimization、changelog、claims-ledger、coverage-report、reproducibility-design、data-license-note、kill-workflow-v6-contract、maintenance、release-checklist、deviations。
- **历史记录**：R03.1–R03.4、R04–R10、R13、R18、R19、R20、R23、R24、R27、R29、R30、R31、R32、R33 优化文档、各发布说明、B/T/V/W/X 线结果与预注册、运行笔记、6.2.1 早期状态快照等（上表已逐行标注）。
- **预注册**：analysis-plan、sigma-audit-design、bridging-correction-design、composition-model-design、w1-w3-design、shared-n0-design、shape-model-design、ridge-profile-design。
- **草稿/未执行**：author-licence-request、data-request-letters、option-b-runbook、coverage-change-design。
