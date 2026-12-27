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
