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
