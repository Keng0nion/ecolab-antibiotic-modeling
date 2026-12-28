# research-audit — 核对与外部对照脚本

- `audit_r033.py`：对 R03.3 的 388 800 行 trials 做三类核对——(1) 阈值模式是否改变点估计 / RMSE / 偏倚 / 边界（重算并与 summary 比对）；(2) R03.1/R03.2/R03.3 在共同单元上的 RMSE 降幅与聚类 bootstrap；(3) 99% 模式的区间宽度代价与 ψmin 显著性损失。
- `audit_cross.py`：分参数跨研究一致性、收缩强度、逐单元宽度代价。
- `check_r_nls.R`：用 R 4.6.2 的 `stats::nls(algorithm="port")` 与 `profile.nls`/`confint` 独立拟合同一 stage-one 斜率，作为外部对照。
- `r_crosscheck.py`：调用 `check_r_nls.R` 并与本引擎比较点估计与 OLS 轮廓区间端点。

`audit_cross.py` 与 `audit_r033.py` 默认从 `outputs/r03.*/expanded/` 读取 R03.1–R03.3 的扩展模拟输出，并把结果写入 `outputs/audit_r033/`；结果解读见 `docs/archive/rounds/R03.4-upgrade.md`。`r_crosscheck.py` 与 `check_r_nls.R` 需在含研究输出目录的工作区运行（Rscript 可用）。

## M1 同数据基准对比（6.2.3）

- `m1_independent_scipy.py`：不导入 EcoLab 拟合代码的独立 SciPy 实现（Foerster stage-one Tobit + stage-two Regoes + profile-F 区间）。
- `m1_r_nls_foerster.R`：R `stats::nls(algorithm="port")` 在同一 stage-two 输入、同一 log 参数化与边界上的拟合与 `profile.nls` 区间。
- `m1_r_censreg_foerster.R`：R `censReg` 0.5.40 的 Foerster stage-one Tobit 斜率（与 `check_foerster_censreg.R` 同预处理）。
- `m1_pypesto_foerster.py`：pyPESTO 0.8.0 在同一 stage-two 目标、参数化与边界上的优化与 profile likelihood。
- `m1_physiofit_od.py` / `m1_ecolab_od.py`：PhysioFit 3.4.1 model_1 与 EcoLab latent growth 在 BW25113 OD600 曲线上的功能对比（模型定义不同，不是数值基准）。
- `m1_ecolab_stage2.py` / `m1_compare.py`：运行 EcoLab stage-two 并汇总全部对比表与 JSON。

结果与分类见 `docs/R44-m1-benchmark-comparison.md`；共享模型/数据/假设的实现只作数值基准（实现交叉核对），模型定义不同的工具只作功能对比，均不称为独立验证。

## M2 Tobit 校准预注册实验（6.2.3）

- `m2_common.py`：预注册候选（11 个候选加基线）、种子块（校准 500–519、验证 600–619）、bootstrap 参数与候选 CLI 参数。
- `m2_run_block.py`：等待 1 分钟负载低于 30 后获取 `/tmp/ecolab-heavy.lock`，串行调用生产 `validation/research_replication/r07_tobit_lod.py` 运行校准块或验证块；验证块只运行基线与 `selection.json` 中的冻结选定方法。
- `m2_analyze.py`：计算总体/逐 m/逐参数/边界条件/内部条件覆盖率、dataset-cluster bootstrap 95% 区间（B=5000，seed 20261232）、校准块选择规则与验证块成功判据。

结果见 `docs/R49-m2-tobit-calibration.md`；完整证据包（原始 trials、指标、MC 区间、预注册与选择哈希）位于本地 `r623/evidence/r6.2.3/m2/`。本轮只新增研究审计脚本与报告，不改默认 Tobit 行为、论文数值或既有测试。

## M4 模型误设覆盖率研究（6.2.3）

- `m4_misspecification.py`：两阶段 Regoes 引擎的误设覆盖率研究。同构基线 `isomorphic` 加 2 个方差随浓度增长场景（`variance_trend_0.45`、`variance_trend_0.90`）与 3 个浓度响应形状偏离 Regoes 场景（`shape_5pl_nu2`、`shape_5pl_nu0.5`、`shape_biphasic_mix`）；3 个真值 × `m ∈ {5, 12}` × 200 重复 × 5 方法；报告边缘/联合覆盖率、边界率、有效率、偏差与 RMSE。结果见 `docs/R50-m4-misspecification.md`。

## M5 Tobit 区间宽度预注册实验（6.2.3 审阅整改 P0-2）

- `m5_common.py`：新块 700–719（8 真值 × m∈{5,8,12,20,40} × 20 重复 = 800 数据集/方法）、基线 `baseline` 与冻结方法 `drop_high_cens_0.75`、bootstrap 参数与材料性宽度比上界。
- `m5_run_block.py`：等待 1 分钟负载低于 30 后获取 `/tmp/ecolab-heavy.lock`，按重复批次调用生产 `validation/research_replication/r07_tobit_lod.py --include-intervals`；`m5_merge.py` 合并重复批次为 800 数据集完整表。
- `m5_analyze.py`：计算总体边缘/联合覆盖、中位对数宽度比、贴边区间比例、非贴边区间覆盖率及逐 m/逐参数分解，dataset-cluster bootstrap 95% 区间（B=5000，seed 20261232），并执行预注册判读规则。
- 生产脚本 `validation/research_replication/r07_tobit_lod.py` 新增可选 `--include-intervals`，记录每个参数的 profile-F 95% 区间端点、对数宽度与参数盒贴边标志；默认路径输出不变。结果见 `docs/R57-m5-interval-width.md`；完整证据包位于本地 `r624/evidence/m5/`。

## 脚本版本与论文表格对应关系（6.2.3）

以下对应关系按 `paper/src/*.typ` 的表格标题与正文核对（只读核对；本轮不改 `paper/`）。论文表号以当前 6.2.3 稿件为准；历史 R03/R04 脚本不直接对应现行论文表格，单独列在 §版本谱系。

### research-audit 脚本

| 脚本 | 论文表格 / 位置 | 说明 |
| --- | --- | --- |
| `m1_independent_scipy.py`、`m1_r_nls_foerster.R`、`m1_r_censreg_foerster.R`、`m1_pypesto_foerster.py`、`m1_ecolab_stage2.py`、`m1_compare.py` | Table 14（同数据数值基准） | Stage-one Tobit（独立 SciPy、R `censReg`）与 stage-two Regoes（独立 SciPy、R `nls`、pyPESTO）的同数据实现交叉核对；结果与分类见 `docs/R44-m1-benchmark-comparison.md`。 |
| `m1_physiofit_od.py`、`m1_ecolab_od.py`；仓库存表 `drc-parameters-r.csv`（由 `check_drc_ll4.R` 生成） | Table 15（功能对比） | PhysioFit model_1 与 EcoLab latent growth 的 OD 功能对比；R `drc` 4.0.0 使用存表（本轮未重跑），与 EcoLab on R slopes 做功能对比；不是数值基准。 |
| `m2_common.py`、`m2_run_block.py`、`m2_analyze.py` | Table 9（M2 Tobit 校准） | 预注册候选与种子块（校准 IDs 500–519、验证 IDs 600–619）；`m2_run_block.py` 调用 `validation/research_replication/r07_tobit_lod.py`；`m2_analyze.py` 计算覆盖率、dataset-cluster bootstrap 区间与选择规则；结果见 `docs/R49-m2-tobit-calibration.md`。 |
| `m4_misspecification.py` | Table 16（M4 模型误设） | 6 场景 × 5 方法 × 3 真值 × `m ∈ {5, 12}` × 200 重复 = 7,200 数据集（seed 20261228）；结果见 `docs/R50-m4-misspecification.md`。 |
| `m5_common.py`、`m5_run_block.py`、`m5_merge.py`、`m5_analyze.py` | Table 10–11（M5 区间宽度） | 新块 700–719（800 数据集/方法），基线 `baseline` 与冻结方法 `drop_high_cens_0.75`；记录 profile-F 95% 区间端点、对数宽度与贴边标志，计算覆盖、贴边比例与配对宽度比；结果见 `docs/R57-m5-interval-width.md`。 |
| `check_limma_robust.R`、`check_metafor_dl.R`、`check_hc3.R`、`check_r_nls.R` + `r_crosscheck.py`、`check_drc_ll4.R` | Table 2（数值精度与外部实现核对） | R `limma`、`metafor`、`numDeriv` HC3/mHK、`stats::nls`、`drc` 的独立对照；`check_foerster_censreg.R` 生成 `stage1-slopes-r.csv`，供 Table 13/14 使用。 |
| `audit_r033.py`、`audit_cross.py` | 历史 R03.3/R03.4 审计（无现行论文表格） | 读取 `outputs/r03.*/expanded/` 的扩展模拟输出；解读见 `docs/archive/rounds/R03.4-upgrade.md`。 |

### validation 脚本

| 脚本 | 论文表格 / 位置 | 说明 |
| --- | --- | --- |
| `validation/run_validation.py`（八阶段） | Table 2（数值精度与外部实现核对） | `benchmark`、`identifiability`、`recovery`、`coverage`、`design`、`external`、`replicates`、`batch` 八阶段；结果在 `validation/results/`。 |
| `validation/parameter_recovery/run.py` | Table 3（独立参数恢复） | 1,200 次拟合（2 设计 × 2 噪声 × 300 重复，seed 20261202）。 |
| `validation/research_replication/formal_coverage.py` | Tables 4–6（主覆盖率模拟） | 1,800 数据集（3 真值 × `m ∈ {5, 12}` × 300 重复，seed 20261219），5 方法。 |
| `validation/research_replication/r06_validation.py` | Table 7（production-aligned 模拟） | 21,600 数据集（8 真值 × 5 样本量 × 9 误差结构 × 60 重复，seed 20261226），production 起点与 `F(1,17)` 阈值；与 `expanded_coverage_v5.py` 的 21,600 数据集不是同一设计。 |
| `validation/research_replication/interval_check.py` | Table 8（小样本端点与 bootstrap 试点） | seed 20261211，`B = 99`，24 数据集 / 672 条记录（3 场景 × 2 个 `m` × 4 重复 × 4 参数 × 7 方法）。 |
| `validation/research_replication/run_validation.py`（读 `inputs.csv`） | Table 12 与 Table A2 | 六个 F: 组（Table 12）与十六个 A: 组（Table A2）的拟合；输出 `validation/research_replication/results.json`。 |
| `validation/research_replication/r06_real_data.py`、`real_dev_checks.py`、`r07_tobit.py` | Table 13（Foerster 真实数据验证） | `r06_real_data.py`：stage-one/stage-two 对照、20 个已发表行、删失代价与诊断；`real_dev_checks.py`：留一浓度与重复对检查；`r07_tobit.py`：Tobit 与 R `censReg` 的 246 组 parity。 |
| `validation/research_replication/restart_audit.py` | Table 17（优化一致性审计） | 复用 `formal_coverage.py` 设计（seed 20261219），9,000 个模型 / 36,000 条参数记录，每方法 7,200 条。 |
| `validation/research_replication/r07_tobit_lod.py` | §4.4 检测限文本与 Table 18 行（检测限模拟） | 800 数据集基线（seed 20261226）；`--replicates 100` 的确认性扩展（IDs 20–99）在 §4.4 正文；M2 校准（Table 9）通过 `m2_run_block.py` 调用同一脚本。 |
| `validation/research_replication/r07_evidence.py` | §4.4 宽度与机制文本 | `width` 与 `mechanism` 子命令；不单独对应论文表格。 |
| `validation/research_replication/r07_box_relaxation.py` | §4.7 参数盒压力测试与 Table 18 行 | 240 个压力问题 + 覆盖单元 + Foerster 真实数据；负结果保留。 |
| `validation/research_replication/r07_wild_bootstrap.py`、`r07_wild_hc2_diagnostic.py` | §4.4/§5.1 文本与 Table 18 行 | 探索性 wild bootstrap 与 HC2 诊断；未进入生产区间。 |
| `validation/research_replication/r07_pd_extra_check.py` | §4.5 PDfunction 审计与 Table 18 行 | 80 个 TXT 文件、64 个重复、1 个 CX2 压力案例。 |
| `validation/research_replication/r16_boundary_simulation.py` | 无现行论文表格 | R16 opt-in 边界单侧区间与形状分类的模拟验证；默认路径与论文数值不变。 |
| `validation/research_replication/paper_tables.py` | 辅助生成表格/图 | 从模拟单元构建论文表格与配对比较；不单独对应某一张表。 |
| `validation/research_replication/paper_validation_sim.py` | 无现行论文表格 | 预注册确认/探索性网格；探索性时间过程网格（biphasic、regrowth、heavy_t）未运行（见 `docs/R50-m4-misspecification.md`）。 |
| `validation/research_replication/expanded_recovery.py` | 历史 R03.1 扩展恢复（无现行论文表格） | 7,200 次拟合；见 `docs/archive/rounds/R03.1-upgrade.md`。 |
| `validation/research_replication/compare_interfaces.py`、`http_check.py` | Table 2（CLI vs HTTP） | 命令行与 HTTP 接口的估计/区间一致性对照。 |

### `expanded_coverage` 版本谱系（v1–v5）

| 版本 | 文件 | 轮次 | 设计（seed） | 结果文档 | 与现行论文表格的关系 |
| --- | --- | --- | --- | --- | --- |
| v1 | `validation/research_replication/archive/expanded_coverage.py` | R03.1 | 4 真值 × `m ∈ {5,8,12,20}` × 2 噪声结构 × 150 = 4,800（20261220） | `docs/archive/rounds/R03.1-upgrade.md` | 历史 R03.1 证据；无现行论文表格 |
| v2 | `validation/research_replication/archive/expanded_coverage_v2.py` | R03.2 | 5 真值 × `m ∈ {5,8,12,20,30}` × 2 × 200 = 10,000（20261222） | `docs/archive/rounds/R03.2-upgrade.md` | 历史 R03.2 证据；无现行论文表格 |
| v3 | `validation/research_replication/archive/expanded_coverage_v3.py` | R03.3 | 6 真值 × `m ∈ {5,8,12,20,30,40}` × 3 × 150 = 16,200（20261223） | `docs/archive/rounds/R03.3-upgrade.md` | 历史 R03.3 证据；无现行论文表格 |
| v4 | `validation/research_replication/archive/expanded_coverage_v4.py` | R03.4 | 8 真值 × `m ∈ {5,8,12,20,30,40,60}` × 4 × 200 = 44,800（20261224） | `docs/archive/rounds/R03.4-upgrade.md` | 历史 R03.4 证据；无现行论文表格 |
| v5 | `validation/research_replication/expanded_coverage_v5.py` | R03.5 | 6 真值 × `m ∈ {5,8,12,20,30,40}` × 4 噪声结构 × 150 = 21,600（20261225） | `docs/archive/rounds/R04-optimization.md` | 历史 R04 `adaptive-eb` 验证；**不是**现行 Table 7 的来源（Table 7 为 `r06_validation.py`，seed 20261226，8 真值 × 5 样本量 × 9 误差结构 × 60 重复） |

### 核对注记（供论文线程复核，本轮未改 `paper/`）

- 原 Table 10（现 Table 12）标题曾写「all 26 optimisation starts converged」，但 `validation/research_replication/run_validation.py` 的 `fit()` 使用中点 + 15 个均匀随机起点（共 16 个），`validation/research_replication/results.json` 记录 `starts: 16`；Table 12 的数值与该 `results.json` 一致（例如 F:WT `0.1980 / -4.754 / 1.128 / 0.001739 / SSE 0.3862 / Cond. 24.0`）。R59 已按脚本与 `results.json` 将标题改为 16 个起点。
- Table 7 与 `expanded_coverage_v5.py` 都涉及 21,600 个数据集，但设计不同（见上表）；引用时不要混用。
