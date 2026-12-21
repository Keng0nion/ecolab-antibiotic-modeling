# research-audit — 核对与外部对照脚本

- `audit_r033.py`：对 R03.3 的 388 800 行 trials 做三类核对——(1) 阈值模式是否改变点估计 / RMSE / 偏倚 / 边界（重算并与 summary 比对）；(2) R03.1/R03.2/R03.3 在共同单元上的 RMSE 降幅与聚类 bootstrap；(3) 99% 模式的区间宽度代价与 ψmin 显著性损失。
- `audit_cross.py`：分参数跨研究一致性、收缩强度、逐单元宽度代价。
- `check_r_nls.R`：用 R 4.6.2 的 `stats::nls(algorithm="port")` 与 `profile.nls`/`confint` 独立拟合同一 stage-one 斜率，作为外部对照。
- `r_crosscheck.py`：调用 `check_r_nls.R` 并与本引擎比较点估计与 OLS 轮廓区间端点。

`audit_cross.py` 与 `audit_r033.py` 默认从 `outputs/r03.*/expanded/` 读取 R03.1–R03.3 的扩展模拟输出，并把结果写入 `outputs/audit_r033/`；结果解读见 `docs/R03.4-upgrade.md`。`r_crosscheck.py` 与 `check_r_nls.R` 需在含研究输出目录的工作区运行（Rscript 可用）。
