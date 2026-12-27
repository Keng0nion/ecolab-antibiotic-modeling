# R50 M4：模型误设下的覆盖率与边界率（两阶段 Regoes 引擎）

日期：2026-12-28（JST）　·　分支：`r623-m4`　·　基线：`origin/main @ a6fd4a9c13821c3320b0528c2494343947382331`（应用 `6.2.3`）
范围：只新增研究脚本（`research-audit/m4_misspecification.py`）、本报告与 `docs/INDEX.md`、`research-audit/README.md` 同步；不改 `src/`、`data/`、`paper/`、`schemas/`、`index.html`、版本常量或既有测试。

---

## 一、结论摘要

现有两阶段 Regoes 覆盖率研究（primary 1,800 个数据集；production-aligned 21,600 个数据集）都用与拟合模型同构的 Regoes 函数生成数据。本轮在同一设计上新增 5 个明确标注的误设场景：2 个方差随浓度增长（`variance_trend_0.45`、`variance_trend_0.90`）与 3 个浓度响应曲线形状偏离 Regoes（`shape_5pl_nu2`、`shape_5pl_nu0.5`、`shape_biphasic_mix`），在 3 个真值 × `m ∈ {5, 12}` × 200 重复 × 5 方法（7,200 个数据集、144,000 条参数记录）上与同构基线 `isomorphic` 对比，报告边缘覆盖率、联合覆盖率与边界率。

| 结论项 | 结果 |
| --- | --- |
| 同构基线 | `m=12` 边缘覆盖 OLS `0.954`、WLS `0.928`、fixed `0.975`、adaptive `0.972`、adaptive-eb `0.952`；联合覆盖 `0.795` 至 `0.927`；边界率 `0.7%` 至 `4.2%`。`m=5` 边缘覆盖 `0.865` 至 `0.959`，联合 `0.633` 至 `0.878`。与既有 primary 研究（OLS `0.9497`/`0.9469`、WLS estimated `0.8683`/`0.9369`、fixed `0.9592`/`0.9728`、adaptive `0.9608`/`0.9739`）和 production-aligned 研究（adaptive-eb `0.942` 至 `0.951`）一致。 |
| 方差随浓度增长 | `m=12` 时，`variance_trend_0.45`（与 production `trend` 相同，噪声 SD 比 `4.41`、方差比 `19.4`）使 OLS 边缘覆盖从 `0.954` 降到 `0.917`、联合从 `0.858` 降到 `0.733`、边界率从 `4.2%` 升到 `9.2%`；adaptive-eb 为 `0.960`/`0.863`/`0.7%`，基本不变。`variance_trend_0.90`（SD 比 `19.40`、方差比 `376.5`）使 OLS 降到 `0.866`/`0.623`/`18.0%`，WLS `0.930`/`0.782`，fixed `0.948`/`0.837`，adaptive `0.957`/`0.862`，adaptive-eb `0.942`/`0.818`/`2.0%`；`m=5` 更差（adaptive-eb `0.908`/`0.732`/`3.2%`）。边界命中集中在 `psiMin` 上界（`|psiMin|=20`）与 `kappa` 上界（`8`），由浅 `psiMin` 真值 S2 驱动。 |
| 浓度响应形状偏离 | `shape_5pl_nu2`（最大偏差 `0.063` 至 `0.196`，为 `psiMax` 的 `25%` 至 `30%`；最佳 Regoes 拟合残差 RMSE `0.002` 至 `0.018`；`kappa` 偏差 `+7.5%` 至 `+19.1%`）使 `m=12` 边缘覆盖降到 `0.838` 至 `0.906`、联合 `0.488` 至 `0.703`；`shape_5pl_nu0.5`（最大偏差 `0.092` 至 `0.307`，`37%` 至 `47%` `psiMax`；`kappa` 偏差 `-9.4%` 至 `-23.3%`）降到 `0.799` 至 `0.870`/`0.430` 至 `0.565`；`shape_biphasic_mix`（最大偏差 `0.078` 至 `1.279`，`31%` 至 `197%` `psiMax`；`kappa` 偏差 `-21.4%` 至 `-61.3%`）降到 `0.635` 至 `0.723`/`0.273` 至 `0.353`。逐参数看，`kappa` 覆盖崩塌最严重（`5PL nu=2` 为 `0.605` 至 `0.808`；`5PL nu=0.5` 为 `0.582` 至 `0.708`；双相为 `0.302` 至 `0.402`），`psiMin` 次之；`psiMax` 与 `zMIC` 多数仍接近名义。边界率在形状偏离下反而低（`0.3%` 至 `5.5%`）：偏差在参数盒内部，边界率不能作为覆盖失效的充分诊断。 |
| 稳健区间 | `mHK` 与渐近 `LR` 阈值不能修复均值误设：`m=12` 的 `5PL nu=2` adaptive-eb 为 F `0.875`、mHK `0.895`、LR `0.830`；双相为 `0.656`/`0.696`/`0.621`。`mHK` 对强方差趋势有改善（`variance_trend_0.90` 的 OLS 从 `0.866` 升到 `0.917`，adaptive-eb 从 `0.942` 升到 `0.960`），但对形状偏离仍远低于 `0.95`。 |
| 负结果与不选择性呈现 | 5 个误设场景都至少对部分方法造成欠覆盖；adaptive-eb 对温和方差趋势稳健，但对形状偏离不稳健（`m=12` 的 `5PL nu=2` 为 `0.875`，低于 OLS 的 `0.905`；双相为 `0.656`，低于 OLS 的 `0.723`）。全部 60 个（场景 × `m` × 方法）单元、240 个逐参数单元、18 个场景真值组合与 180 个按真值单元均写入证据，未删除任何负结果。全部 7,200 个数据集有效率为 `1.000`，没有因权重拒绝或拟合失败而丢弃的数据集。 |

---

## 二、现有覆盖率研究与评估口径

本轮先核对了仓库中三类覆盖率研究，确认生成模型与评估口径，再选择与用户示例（方差随浓度增长、浓度响应曲线形状偏离 Regoes 函数）对应的两阶段 Regoes 研究作为扩展对象。

### 2.1 两阶段 Regoes primary 覆盖率研究

- 脚本：`validation/research_replication/formal_coverage.py`。
- 设计：`N=21` 个浓度组（`X = [0, geomspace(0.03, 30, 20)]`）、`P=4` 个参数、`DF=N-P=17`、种子 `20261219`（`formal_coverage.py:9`）；3 个真值 S1 `(0.4, -1.2, 1.4, 1.0)`、S2 `(0.25, -0.6, 0.8, 1.5)`、S3 `(0.65, -2.0, 2.5, 0.7)`；`m ∈ {5, 12}`；每单元 300 重复，共 1,800 个数据集；5 个方法（OLS、WLS known、WLS estimated、fixed shrinkage、adaptive shrinkage）。
- 生成模型：`raw = 2 + predict(X, TRUTH) * t + eps * 0.08 * rel * sqrt(Sxx)`，`rel = tile([0.5, 1, 2], 7)`，`eps ~ N(0, 1)`（`formal_coverage.py:19`、`:20`）。均值函数就是被拟合的四参数 Regoes 函数，因此与拟合模型同构。
- 评估口径：`F_j <= F(1, 17; 0.95)` 为有限样本覆盖（`finite_sample`），`N log(1 + F_j / DF) <= chi2(0.95, 1)` 为渐近对照（`asymptotic`）；边界率定义为任一参数 `min(z_j - L_j, H_j - z_j) < 1e-5`（`formal_coverage.py:49`）；联合覆盖为同一数据集 4 个参数全部覆盖（论文 Table 6）。
- 已发表结果（论文 Table 4 至 Table 6）：`m=5` 时 OLS `0.9497`、WLS known `0.9422`、WLS estimated `0.8683`、fixed `0.9592`、adaptive `0.9608`；`m=12` 时 `0.9469`/`0.9536`/`0.9369`/`0.9728`/`0.9739`；联合覆盖 `m=5` 为 OLS `0.846`、WLS estimated `0.622`、fixed `0.874`、adaptive `0.879`，`m=12` 为 `0.841`/`0.805`/`0.915`/`0.917`；边界计数（每方法 3,600 条参数记录）`m=5` 为 OLS `136`、WLS estimated `44`、adaptive `84`，`m=12` 为 `84`/`24`/`48`。

### 2.2 两阶段 Regoes production-aligned 覆盖率研究

- 脚本：`validation/research_replication/r06_validation.py`（以及 `expanded_coverage_v5.py` 的早期扩展）。
- 设计：种子 `20261226`；8 个真值；`m ∈ {5, 8, 12, 20, 40}`；9 种误差结构（`design`、`hetero`、`hetero+`、`outlier`、`tau`、`ar1`、`lod`、`contam`、`trend`）；每单元 60 重复，共 21,600 个数据集；5 个方法（OLS、WLS、adaptive、adaptive-eb、eb-r04）；全部使用生产 `stage_one`、`weights`/`_adaptive_eb_full`、`fit_two_stage`、`profile_f_statistics`、`_hksj_factor`。
- 生成模型：均值仍是 Regoes 函数；`trend` 结构把噪声尺度乘以 `exp(0.45 * z(log c))`（`r06_validation.py:17`、`:86`、`:109` 至 `:110`），即方差随浓度增长。该结构已覆盖「方差随浓度增长」这一维，但均值函数仍与拟合模型同构，没有覆盖「浓度响应曲线形状偏离 Regoes」。
- 已发表结果（`docs/R07-optimization.md` 与论文 Table 7）：adaptive-eb 的 F 覆盖 `0.942` 至 `0.951`、联合 F `0.834` 至 `0.854`、mHK `0.964` 至 `0.970`；按结构平均的 F 覆盖中 `trend` 为 `0.9484`、联合 F 为 `0.8412`。

### 2.3 其他覆盖率研究（不作为本轮扩展对象）

- OD 潜在生长模型的轮廓似然覆盖率：`validation/parameter_recovery/coverage.py`，6 个真值 × 3 个噪声水平 × 200 重复 = 3,600 个数据集/拆分，种子 `90261202` 与 `20261202`；生成模型与拟合模型同构（`validation/README.md:28`、`:347`）。结果：渐近阈值 `0.9475`（Wilson `[0.942, 0.952]`）、有限样本 F 阈值 `0.9483`（`[0.943, 0.953]`）；开区间计数为 `log10 N0` 60/3,600、`psiMax` 0/3,600（`validation/results/coverage.json`）。该研究没有浓度维，无法承载用户示例中的浓度响应形状偏离。
- 整轨迹 split-conformal 预测带覆盖率：`docs/prediction-band-coverage.md`，研究的是 OD 预测带的边际/条件覆盖率与可交换边界，已包含未来偏移/形状 2×、4×、跨轮次与跨条件等违反场景；它不是两阶段 Regoes 参数区间的覆盖率研究，本轮不重复。
- 既有探索性时间过程误设网格：`validation/research_replication/paper_validation_sim.py:5` 至 `:6`、`:37` 定义了 `biphasic`、`regrowth`、`heavy_t`（`m=12`、真值 0 与 6、200 重复），但仓库与论文中没有已运行结果；`docs/analysis-plan.md:72` 将其标为探索性。本轮未运行该网格，列为未覆盖项（见 §六）。

### 2.4 论文中的限制声明

`paper/src/sec5.typ:25` 明确写道：覆盖率研究使用与拟合模型一致的生成模型，因此不度量广泛的模型误设。本轮即针对这一限制补充可复现的误设场景证据。

---

## 三、误设场景设计

所有场景共用同一浓度网格、真值、时间网格、噪声公式与生产引擎；只改变均值函数 `mu(c)` 或噪声尺度 `scale(c)`。

### 3.1 场景定义

| 场景 | 均值函数 `mu(c)` | 噪声尺度 `scale(c)` | 偏离方式 |
| --- | --- | --- | --- |
| `isomorphic` | Regoes 真值 | `1` | 同构基线 |
| `variance_trend_0.45` | Regoes 真值 | `exp(0.45 z(log c))` | 方差随浓度增长，与 production `trend` 相同 |
| `variance_trend_0.90` | Regoes 真值 | `exp(0.90 z(log c))` | 更强的方差随浓度增长 |
| `shape_5pl_nu2` | 五参数 logistic，`nu=2` | `1` | 浓度响应曲线不对称，偏离 Regoes 形状 |
| `shape_5pl_nu0.5` | 五参数 logistic，`nu=0.5` | `1` | 反方向不对称 |
| `shape_biphasic_mix` | 两个 Regoes 分量混合（`zMIC/4` 与 `4 zMIC`） | `1` | 双相/肩部形状，偏离单相 Regoes |

其中 `z(log c)` 是 20 个正浓度对数浓度的标准化值，零浓度取最小值（与 `r06_validation.py:88` 至 `:90` 相同）。五参数 logistic 定义为

`psi(c) = psiMin + (psiMax - psiMin) / (1 + a (c / zMIC)^kappa)^nu`，`a = (1 + psiMax / (-psiMin))^(1/nu) - 1`，

使 `psi(0) = psiMax`、`psi(zMIC) = 0`、`psi(inf) = psiMin`；`nu = 1` 时严格退化为 Regoes 函数。双相混合定义为两个 Regoes 分量（`zMIC/4` 与 `4 zMIC`，共享 `psiMax`、`psiMin`、`kappa`）的加权和，权重在 `c = zMIC` 处解出使 `psi(zMIC) = 0`。

### 3.2 偏离幅度

偏离幅度由 `m4_scenario_deviations.csv` 给出：`raw max abs` 与 `raw RMSE` 是真实均值曲线相对同构 Regoes 真值曲线的最大绝对偏差与均方根偏差；`best-fit RMSE` 是把真实均值曲线用四参数 Regoes 函数（在 21 个浓度上无权重最小二乘）重新拟合后的残差 RMSE；`kappa bias` 与 `psiMin bias` 是该最佳 Regoes 拟合相对真值的相对偏差；`noise sd ratio` 与 `variance ratio` 是最高与最低浓度噪声尺度之比及其平方。

| 场景 | raw max abs | raw RMSE | best-fit RMSE | kappa bias | psiMin bias | noise sd ratio | variance ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `isomorphic` | 0 | 0 | 0 | 0 | 0 | 1.00 | 1.0 |
| `variance_trend_0.45` | 0 | 0 | 0 | 0 | 0 | 4.41 | 19.4 |
| `variance_trend_0.90` | 0 | 0 | 0 | 0 | 0 | 19.40 | 376.5 |
| `shape_5pl_nu2` | 0.063 至 0.196 | 0.028 至 0.069 | 0.002 至 0.018 | +0.075 至 +0.191 | -0.118 至 -0.007 | 1.00 | 1.0 |
| `shape_5pl_nu0.5` | 0.092 至 0.307 | 0.039 至 0.127 | 0.002 至 0.025 | -0.233 至 -0.094 | +0.030 至 +0.190 | 1.00 | 1.0 |
| `shape_biphasic_mix` | 0.078 至 1.279 | 0.039 至 0.520 | 0.003 至 0.107 | -0.613 至 -0.214 | -0.338 至 +0.014 | 1.00 | 1.0 |

逐真值的偏离幅度（`m4_scenario_deviations.csv`）：

| 场景 | 真值 | raw max abs | raw max / psiMax | best-fit RMSE | kappa bias | psiMin bias | zMIC bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `shape_5pl_nu2` | S1 | 0.1212 | 0.303 | 0.0099 | +0.158 | -0.029 | +0.005 |
| `shape_5pl_nu2` | S2 | 0.0634 | 0.253 | 0.0017 | +0.075 | -0.118 | -0.009 |
| `shape_5pl_nu2` | S3 | 0.1955 | 0.301 | 0.0182 | +0.191 | -0.007 | +0.006 |
| `shape_5pl_nu0.5` | S1 | 0.1832 | 0.458 | 0.0081 | -0.164 | +0.092 | +0.011 |
| `shape_5pl_nu0.5` | S2 | 0.0923 | 0.369 | 0.0015 | -0.094 | +0.190 | +0.015 |
| `shape_5pl_nu0.5` | S3 | 0.3067 | 0.472 | 0.0249 | -0.233 | +0.030 | -0.002 |
| `shape_biphasic_mix` | S1 | 0.3922 | 0.981 | 0.0171 | -0.506 | -0.338 | +0.127 |
| `shape_biphasic_mix` | S2 | 0.0785 | 0.314 | 0.0031 | -0.214 | +0.014 | +0.034 |
| `shape_biphasic_mix` | S3 | 1.2791 | 1.968 | 0.1065 | -0.613 | -0.251 | +0.312 |

读法：`shape_5pl_nu2` 与 `shape_5pl_nu0.5` 的最大偏差约为 `psiMax` 的 `25%` 至 `47%`，最佳 Regoes 拟合的残差 RMSE 为 `0.0015` 至 `0.0249`（小于或接近观测噪声 SD `0.04` 至 `0.16`），主要不可吸收部分是 `kappa` 偏差（`+7.5%` 至 `+19.1%` 或 `-9.4%` 至 `-23.3%`）。`shape_biphasic_mix` 在 S1 与 S3 上偏差很大（最大偏差为 `psiMax` 的 `0.98` 倍与 `1.97` 倍；S3 的最佳拟合残差 RMSE `0.1065` 与噪声同量级；`kappa` 偏差 `-50.6%` 与 `-61.3%`，`zMIC` 偏差 `+12.7%` 与 `+31.3%`），在 S2 上较温和（最大偏差 `0.0785`，`kappa` 偏差 `-21.4%`）。所有偏离幅度均如实列出，未只挑选最温和或最严重的真值。

---

## 四、方法

- **引擎**：生产 `validation.models.two_stage_regoes` 的 `stage_one`、`weights`（OLS、WLS、fixed、adaptive）与 `_adaptive_eb_full(groups, robust=True)`（adaptive-eb，与 `analyze` 默认路径一致）、`fit_two_stage`（默认种子 `20261202`、16 个起点）、`profile_f_statistics`、`_hksj_factor`、`_hc3_factors`。没有重新实现拟合或推断代码。
- **设计**：21 个浓度组 `X = [0, geomspace(0.03, 30, 20)]`；3 个真值 S1 至 S3（与 primary 研究相同）；`m ∈ {5, 12}`，时间点 `linspace(0, 1, m)`；每（场景、真值、`m`）单元 200 重复，根种子 `20261228`，每个数据集用 `SeedSequence([20261228, scenario_index, truth_index, m, replicate])` 派生独立随机流。
- **数据生成**：`log10 CFU = 2 + mu(c) t + eps * 0.08 * rel * scale(c) * sqrt(Sxx)`，`eps ~ N(0, 1)` 独立同分布，`rel = tile([0.5, 1, 2], 7)`；`stage_one` 对每条轨迹做 OLS 得到斜率与方差。
- **覆盖判据**：主判据为有限样本 profile F：`F_j <= F(1, 17; 0.95) = 4.4513`；同时报告稳健 mHK：`F_j <= max(1, hksj) * F(1, 17; 0.95)`，以及渐近 LR：`21 log(1 + F_j / 17) <= chi2(0.95, 1) = 3.8415`。边缘覆盖按有效参数记录计 `C/V`；联合覆盖要求同一数据集 4 个参数全部覆盖；同时给出 Wilson 95% 区间与 Monte Carlo 标准误。
- **边界率**：沿用 `r06_validation.py:197` 的定义，任一参数的对数空间估计满足 `min(z_j - L_j, H_j - z_j) < 1e-5` 即记为边界命中；另按参数报告下界/上界命中计数。无效拟合（权重拒绝或优化失败）计入 `N` 并单独报告，不静默丢弃；本轮全部单元有效率为 `1.000`。
- **汇总与检查**：每个（场景、真值、`m`）单元写一个检查点 CSV，只有在该单元 200 个重复全部完成后才落盘；合并时逐单元校验行数（`200 × 5 × 4 = 4,000`）与重复数（`200`），不完整则报错退出。最终 36 个单元全部通过校验，共 144,000 行。

---

## 五、结果

以下所有表格均来自 `m4_summary.csv`、`m4_per_parameter.csv`、`m4_by_truth.csv` 与 `m4_scenario_deviations.csv`；每个（场景、`m`、方法）单元为 600 个数据集（3 个真值 × 200 重复）、2,400 条参数记录。边缘覆盖的 Monte Carlo 标准误约 `0.004` 至 `0.006`，联合覆盖约 `0.013` 至 `0.016`。

### 5.1 `m=12`：边缘覆盖、联合覆盖与边界率

| 场景 | 方法 | 边缘 F | 联合 F | 边界率 | 有效率 | RMSE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `isomorphic` | OLS | 0.954 | 0.858 | 0.042 | 1.000 | 1.960 |
| `isomorphic` | WLS | 0.928 | 0.795 | 0.007 | 1.000 | 0.783 |
| `isomorphic` | fixed | 0.975 | 0.927 | 0.017 | 1.000 | 1.300 |
| `isomorphic` | adaptive | 0.972 | 0.920 | 0.015 | 1.000 | 1.227 |
| `isomorphic` | adaptive-eb | 0.952 | 0.865 | 0.010 | 1.000 | 0.927 |
| `variance_trend_0.45` | OLS | 0.917 | 0.733 | 0.092 | 1.000 | 2.808 |
| `variance_trend_0.45` | WLS | 0.940 | 0.805 | 0.010 | 1.000 | 0.996 |
| `variance_trend_0.45` | fixed | 0.971 | 0.907 | 0.037 | 1.000 | 1.851 |
| `variance_trend_0.45` | adaptive | 0.974 | 0.908 | 0.022 | 1.000 | 1.462 |
| `variance_trend_0.45` | adaptive-eb | 0.960 | 0.863 | 0.007 | 1.000 | 1.005 |
| `variance_trend_0.90` | OLS | 0.866 | 0.623 | 0.180 | 1.000 | 3.853 |
| `variance_trend_0.90` | WLS | 0.930 | 0.782 | 0.020 | 1.000 | 1.422 |
| `variance_trend_0.90` | fixed | 0.948 | 0.837 | 0.083 | 1.000 | 2.652 |
| `variance_trend_0.90` | adaptive | 0.957 | 0.862 | 0.060 | 1.000 | 2.346 |
| `variance_trend_0.90` | adaptive-eb | 0.942 | 0.818 | 0.020 | 1.000 | 1.514 |
| `shape_5pl_nu2` | OLS | 0.905 | 0.703 | 0.035 | 1.000 | 1.779 |
| `shape_5pl_nu2` | WLS | 0.838 | 0.488 | 0.003 | 1.000 | 0.645 |
| `shape_5pl_nu2` | fixed | 0.906 | 0.685 | 0.015 | 1.000 | 1.282 |
| `shape_5pl_nu2` | adaptive | 0.892 | 0.633 | 0.012 | 1.000 | 1.114 |
| `shape_5pl_nu2` | adaptive-eb | 0.875 | 0.582 | 0.008 | 1.000 | 0.926 |
| `shape_5pl_nu0.5` | OLS | 0.869 | 0.565 | 0.042 | 1.000 | 1.850 |
| `shape_5pl_nu0.5` | WLS | 0.799 | 0.430 | 0.012 | 1.000 | 1.154 |
| `shape_5pl_nu0.5` | fixed | 0.870 | 0.560 | 0.020 | 1.000 | 1.373 |
| `shape_5pl_nu0.5` | adaptive | 0.860 | 0.535 | 0.017 | 1.000 | 1.246 |
| `shape_5pl_nu0.5` | adaptive-eb | 0.832 | 0.472 | 0.007 | 1.000 | 0.872 |
| `shape_biphasic_mix` | OLS | 0.723 | 0.353 | 0.055 | 1.000 | 2.343 |
| `shape_biphasic_mix` | WLS | 0.635 | 0.273 | 0.020 | 1.000 | 1.536 |
| `shape_biphasic_mix` | fixed | 0.705 | 0.338 | 0.038 | 1.000 | 2.031 |
| `shape_biphasic_mix` | adaptive | 0.687 | 0.328 | 0.027 | 1.000 | 1.753 |
| `shape_biphasic_mix` | adaptive-eb | 0.656 | 0.302 | 0.018 | 1.000 | 1.512 |

关键单元（边缘 F 的 Wilson 95% 区间）：

| 场景 | 方法 | 边缘 F | Wilson 95% | 联合 F | Wilson 95% | 边界率 |
| --- | --- | ---: | --- | ---: | --- | ---: |
| `isomorphic` | OLS | 0.954 | [0.945, 0.962] | 0.858 | [0.828, 0.884] | 0.042 |
| `isomorphic` | adaptive-eb | 0.952 | [0.942, 0.960] | 0.865 | [0.835, 0.890] | 0.010 |
| `variance_trend_0.45` | OLS | 0.917 | [0.906, 0.928] | 0.733 | [0.697, 0.767] | 0.092 |
| `variance_trend_0.45` | adaptive-eb | 0.960 | [0.952, 0.968] | 0.863 | [0.834, 0.889] | 0.007 |
| `variance_trend_0.90` | OLS | 0.866 | [0.852, 0.879] | 0.623 | [0.584, 0.661] | 0.180 |
| `variance_trend_0.90` | adaptive-eb | 0.942 | [0.932, 0.950] | 0.818 | [0.785, 0.847] | 0.020 |
| `shape_5pl_nu2` | OLS | 0.905 | [0.893, 0.916] | 0.703 | [0.666, 0.738] | 0.035 |
| `shape_5pl_nu2` | adaptive-eb | 0.875 | [0.861, 0.887] | 0.582 | [0.542, 0.620] | 0.008 |
| `shape_5pl_nu0.5` | OLS | 0.869 | [0.855, 0.882] | 0.565 | [0.525, 0.604] | 0.042 |
| `shape_5pl_nu0.5` | adaptive-eb | 0.832 | [0.816, 0.846] | 0.472 | [0.432, 0.512] | 0.007 |
| `shape_biphasic_mix` | OLS | 0.723 | [0.705, 0.741] | 0.353 | [0.316, 0.392] | 0.055 |
| `shape_biphasic_mix` | adaptive-eb | 0.656 | [0.637, 0.675] | 0.302 | [0.266, 0.340] | 0.018 |

### 5.2 `m=5`：边缘覆盖、联合覆盖与边界率

| 场景 | 方法 | 边缘 F | 联合 F | 边界率 | 有效率 | RMSE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `isomorphic` | OLS | 0.947 | 0.858 | 0.030 | 1.000 | 1.592 |
| `isomorphic` | WLS | 0.865 | 0.633 | 0.007 | 1.000 | 0.847 |
| `isomorphic` | fixed | 0.959 | 0.878 | 0.013 | 1.000 | 1.099 |
| `isomorphic` | adaptive | 0.958 | 0.878 | 0.017 | 1.000 | 1.178 |
| `isomorphic` | adaptive-eb | 0.949 | 0.852 | 0.008 | 1.000 | 0.818 |
| `variance_trend_0.45` | OLS | 0.903 | 0.695 | 0.078 | 1.000 | 2.573 |
| `variance_trend_0.45` | WLS | 0.855 | 0.597 | 0.012 | 1.000 | 1.104 |
| `variance_trend_0.45` | fixed | 0.936 | 0.817 | 0.038 | 1.000 | 1.869 |
| `variance_trend_0.45` | adaptive | 0.935 | 0.815 | 0.040 | 1.000 | 1.906 |
| `variance_trend_0.45` | adaptive-eb | 0.933 | 0.805 | 0.017 | 1.000 | 1.291 |
| `variance_trend_0.90` | OLS | 0.876 | 0.640 | 0.158 | 1.000 | 3.598 |
| `variance_trend_0.90` | WLS | 0.860 | 0.602 | 0.023 | 1.000 | 2.520 |
| `variance_trend_0.90` | fixed | 0.930 | 0.788 | 0.085 | 1.000 | 2.621 |
| `variance_trend_0.90` | adaptive | 0.931 | 0.785 | 0.078 | 1.000 | 2.501 |
| `variance_trend_0.90` | adaptive-eb | 0.908 | 0.732 | 0.032 | 1.000 | 2.635 |
| `shape_5pl_nu2` | OLS | 0.901 | 0.675 | 0.023 | 1.000 | 1.505 |
| `shape_5pl_nu2` | WLS | 0.768 | 0.372 | 0.008 | 1.000 | 0.991 |
| `shape_5pl_nu2` | fixed | 0.897 | 0.633 | 0.015 | 1.000 | 1.205 |
| `shape_5pl_nu2` | adaptive | 0.900 | 0.645 | 0.015 | 1.000 | 1.216 |
| `shape_5pl_nu2` | adaptive-eb | 0.870 | 0.570 | 0.013 | 1.000 | 1.202 |
| `shape_5pl_nu0.5` | OLS | 0.868 | 0.573 | 0.035 | 1.000 | 1.827 |
| `shape_5pl_nu0.5` | WLS | 0.747 | 0.342 | 0.018 | 1.000 | 1.441 |
| `shape_5pl_nu0.5` | fixed | 0.866 | 0.555 | 0.028 | 1.000 | 1.641 |
| `shape_5pl_nu0.5` | adaptive | 0.869 | 0.568 | 0.030 | 1.000 | 1.694 |
| `shape_5pl_nu0.5` | adaptive-eb | 0.844 | 0.508 | 0.032 | 1.000 | 1.678 |
| `shape_biphasic_mix` | OLS | 0.720 | 0.343 | 0.080 | 1.000 | 2.764 |
| `shape_biphasic_mix` | WLS | 0.609 | 0.217 | 0.037 | 1.000 | 2.024 |
| `shape_biphasic_mix` | fixed | 0.705 | 0.332 | 0.050 | 1.000 | 2.235 |
| `shape_biphasic_mix` | adaptive | 0.711 | 0.340 | 0.058 | 1.000 | 2.380 |
| `shape_biphasic_mix` | adaptive-eb | 0.682 | 0.307 | 0.045 | 1.000 | 2.183 |

`m=5` 的 adaptive-eb 关键单元 Wilson 区间：`isomorphic` 边缘 `0.949 [0.940, 0.957]`、联合 `0.852 [0.821, 0.878]`；`variance_trend_0.45` `0.933 [0.922, 0.942]`/`0.805 [0.771, 0.835]`；`variance_trend_0.90` `0.908 [0.896, 0.919]`/`0.732 [0.695, 0.766]`；`shape_5pl_nu2` `0.870 [0.856, 0.882]`/`0.570 [0.530, 0.609]`；`shape_5pl_nu0.5` `0.844 [0.829, 0.858]`/`0.508 [0.468, 0.548]`；`shape_biphasic_mix` `0.682 [0.663, 0.700]`/`0.307 [0.271, 0.345]`。

### 5.3 逐参数覆盖

`m=12` 的 adaptive-eb 逐参数覆盖（完整 5 方法 × 4 参数 × 2 个 `m` 见 `m4_per_parameter.csv`）：

| 场景 | psiMax | psiMin | kappa | zMIC |
| --- | ---: | ---: | ---: | ---: |
| `isomorphic` | 0.962 | 0.942 | 0.950 | 0.953 |
| `variance_trend_0.45` | 0.982 | 0.940 | 0.963 | 0.957 |
| `variance_trend_0.90` | 0.985 | 0.910 | 0.940 | 0.932 |
| `shape_5pl_nu2` | 0.958 | 0.925 | 0.655 | 0.960 |
| `shape_5pl_nu0.5` | 0.967 | 0.783 | 0.608 | 0.968 |
| `shape_biphasic_mix` | 0.973 | 0.612 | 0.322 | 0.718 |

`m=5` 的 adaptive-eb 逐参数覆盖：

| 场景 | psiMax | psiMin | kappa | zMIC |
| --- | ---: | ---: | ---: | ---: |
| `isomorphic` | 0.972 | 0.912 | 0.943 | 0.970 |
| `variance_trend_0.45` | 0.982 | 0.877 | 0.933 | 0.940 |
| `variance_trend_0.90` | 0.985 | 0.833 | 0.913 | 0.900 |
| `shape_5pl_nu2` | 0.952 | 0.907 | 0.673 | 0.947 |
| `shape_5pl_nu0.5` | 0.957 | 0.800 | 0.663 | 0.957 |
| `shape_biphasic_mix` | 0.993 | 0.615 | 0.342 | 0.777 |

`m=12` 的 `kappa` 与 `psiMin` 覆盖（全部 5 方法）：

| 场景 | 方法 | kappa | psiMin |
| --- | --- | ---: | ---: |
| `isomorphic` | OLS / WLS / fixed / adaptive / adaptive-eb | 0.962 / 0.932 / 0.975 / 0.967 / 0.950 | 0.925 / 0.923 / 0.963 / 0.962 / 0.942 |
| `variance_trend_0.45` | OLS / WLS / fixed / adaptive / adaptive-eb | 0.932 / 0.942 / 0.977 / 0.978 / 0.963 | 0.773 / 0.942 / 0.927 / 0.943 / 0.940 |
| `variance_trend_0.90` | OLS / WLS / fixed / adaptive / adaptive-eb | 0.887 / 0.933 / 0.960 / 0.967 / 0.940 | 0.647 / 0.918 / 0.857 / 0.890 / 0.910 |
| `shape_5pl_nu2` | OLS / WLS / fixed / adaptive / adaptive-eb | 0.808 / 0.605 / 0.750 / 0.705 / 0.655 | 0.888 / 0.898 / 0.930 / 0.928 / 0.925 |
| `shape_5pl_nu0.5` | OLS / WLS / fixed / adaptive / adaptive-eb | 0.708 / 0.582 / 0.673 / 0.637 / 0.608 | 0.847 / 0.728 / 0.853 / 0.838 / 0.783 |
| `shape_biphasic_mix` | OLS / WLS / fixed / adaptive / adaptive-eb | 0.402 / 0.302 / 0.352 / 0.343 / 0.322 | 0.685 / 0.590 / 0.663 / 0.645 / 0.612 |

`m=12` 的 `psiMax` 与 `zMIC` 覆盖在所有场景下仍较高：adaptive-eb 的 `psiMax` 为 `0.958` 至 `0.985`，`zMIC` 为 `0.932` 至 `0.968`（双相为 `0.718`）；OLS 的 `psiMax` 为 `0.95` 至 `0.99`，`zMIC` 为 `0.90` 至 `0.97`（双相为 `0.78` 左右）。完整数值见 `m4_per_parameter.csv`。

### 5.4 稳健 mHK 与渐近 LR 阈值

`m=12` 的 adaptive-eb 与 OLS：

| 场景 | 方法 | 边缘 F | 边缘 mHK | 边缘 LR | 联合 F | 联合 mHK | 联合 LR |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `isomorphic` | OLS | 0.954 | 0.975 | 0.913 | 0.858 | 0.917 | 0.757 |
| `isomorphic` | adaptive-eb | 0.952 | 0.968 | 0.931 | 0.865 | 0.910 | 0.803 |
| `variance_trend_0.45` | OLS | 0.917 | 0.947 | 0.884 | 0.733 | 0.818 | 0.647 |
| `variance_trend_0.45` | adaptive-eb | 0.960 | 0.978 | 0.933 | 0.863 | 0.920 | 0.787 |
| `variance_trend_0.90` | OLS | 0.866 | 0.917 | 0.834 | 0.623 | 0.725 | 0.545 |
| `variance_trend_0.90` | adaptive-eb | 0.942 | 0.960 | 0.908 | 0.818 | 0.867 | 0.740 |
| `shape_5pl_nu2` | OLS | 0.905 | 0.932 | 0.854 | 0.703 | 0.777 | 0.575 |
| `shape_5pl_nu2` | adaptive-eb | 0.875 | 0.895 | 0.830 | 0.582 | 0.640 | 0.468 |
| `shape_5pl_nu0.5` | OLS | 0.869 | 0.899 | 0.828 | 0.565 | 0.640 | 0.477 |
| `shape_5pl_nu0.5` | adaptive-eb | 0.832 | 0.860 | 0.792 | 0.472 | 0.530 | 0.405 |
| `shape_biphasic_mix` | OLS | 0.723 | 0.762 | 0.679 | 0.353 | 0.398 | 0.302 |
| `shape_biphasic_mix` | adaptive-eb | 0.656 | 0.696 | 0.621 | 0.302 | 0.325 | 0.267 |

### 5.5 边界率与边界命中位置

`m=12` 的边界率（全部方法）：

| 场景 | OLS | WLS | fixed | adaptive | adaptive-eb |
| --- | ---: | ---: | ---: | ---: | ---: |
| `isomorphic` | 0.042 | 0.007 | 0.017 | 0.015 | 0.010 |
| `variance_trend_0.45` | 0.092 | 0.010 | 0.037 | 0.022 | 0.007 |
| `variance_trend_0.90` | 0.180 | 0.020 | 0.083 | 0.060 | 0.020 |
| `shape_5pl_nu2` | 0.035 | 0.003 | 0.015 | 0.012 | 0.008 |
| `shape_5pl_nu0.5` | 0.042 | 0.012 | 0.020 | 0.017 | 0.007 |
| `shape_biphasic_mix` | 0.055 | 0.020 | 0.038 | 0.027 | 0.018 |

`m=5` 的边界率（全部方法）：

| 场景 | OLS | WLS | fixed | adaptive | adaptive-eb |
| --- | ---: | ---: | ---: | ---: | ---: |
| `isomorphic` | 0.030 | 0.007 | 0.013 | 0.017 | 0.008 |
| `variance_trend_0.45` | 0.078 | 0.012 | 0.038 | 0.040 | 0.017 |
| `variance_trend_0.90` | 0.158 | 0.023 | 0.085 | 0.078 | 0.032 |
| `shape_5pl_nu2` | 0.023 | 0.008 | 0.015 | 0.015 | 0.013 |
| `shape_5pl_nu0.5` | 0.035 | 0.018 | 0.028 | 0.030 | 0.032 |
| `shape_biphasic_mix` | 0.080 | 0.037 | 0.050 | 0.058 | 0.045 |

边界命中几乎全部落在 `psiMin` 的 `|psiMin| = 20` 上界（即自然尺度 `psiMin = -20`）与 `kappa = 8` 上界，由浅 `psiMin` 真值 S2 驱动；下界命中仅 `variance_trend_0.90` 的 OLS `psiMin` 出现 2 次。`m=12` 的逐参数计数（OLS 与 adaptive-eb）：

| 场景 | 方法 | psiMin 边界率（上界次数） | kappa 边界率（上界次数） |
| --- | --- | ---: | ---: |
| `isomorphic` | OLS | 0.038（23） | 0.003（2） |
| `isomorphic` | adaptive-eb | 0.008（5） | 0.002（1） |
| `variance_trend_0.45` | OLS | 0.078（47） | 0.013（8） |
| `variance_trend_0.45` | adaptive-eb | 0.007（4） | 0.000（0） |
| `variance_trend_0.90` | OLS | 0.142（83） | 0.040（24） |
| `variance_trend_0.90` | adaptive-eb | 0.020（12） | 0.000（0） |
| `shape_5pl_nu2` | OLS | 0.030（18） | 0.005（3） |
| `shape_5pl_nu2` | adaptive-eb | 0.008（5） | 0.000（0） |
| `shape_5pl_nu0.5` | OLS | 0.033（20） | 0.008（5） |
| `shape_5pl_nu0.5` | adaptive-eb | 0.007（4） | 0.000（0） |
| `shape_biphasic_mix` | OLS | 0.050（30） | 0.005（3） |
| `shape_biphasic_mix` | adaptive-eb | 0.018（11） | 0.000（0） |

### 5.6 偏差与 RMSE（adaptive-eb，`m=12`）

| 场景 | 参数 | 偏差 | RMSE | 相对 RMSE |
| --- | --- | ---: | ---: | ---: |
| `isomorphic` | psiMax | 0.001 | 0.027 | 0.083 |
| `isomorphic` | psiMin | -0.229 | 1.810 | 3.016 |
| `isomorphic` | kappa | 0.034 | 0.363 | 0.433 |
| `isomorphic` | zMIC | 0.023 | 0.174 | 0.122 |
| `variance_trend_0.45` | psiMax | 0.001 | 0.015 | 0.048 |
| `variance_trend_0.45` | psiMin | -0.270 | 1.992 | 3.319 |
| `variance_trend_0.45` | kappa | 0.026 | 0.201 | 0.213 |
| `variance_trend_0.45` | zMIC | 0.016 | 0.181 | 0.125 |
| `variance_trend_0.90` | psiMax | 0.001 | 0.008 | 0.027 |
| `variance_trend_0.90` | psiMin | -0.561 | 3.014 | 5.022 |
| `variance_trend_0.90` | kappa | 0.024 | 0.208 | 0.219 |
| `variance_trend_0.90` | zMIC | 0.011 | 0.205 | 0.140 |
| `shape_5pl_nu2` | psiMax | -0.003 | 0.030 | 0.099 |
| `shape_5pl_nu2` | psiMin | -0.259 | 1.807 | 3.011 |
| `shape_5pl_nu2` | kappa | 0.259 | 0.370 | 0.277 |
| `shape_5pl_nu2` | zMIC | 0.005 | 0.155 | 0.109 |
| `shape_5pl_nu0.5` | psiMax | 0.008 | 0.030 | 0.090 |
| `shape_5pl_nu0.5` | psiMin | -0.112 | 1.681 | 2.799 |
| `shape_5pl_nu0.5` | kappa | -0.237 | 0.412 | 0.307 |
| `shape_5pl_nu0.5` | zMIC | 0.032 | 0.213 | 0.148 |
| `shape_biphasic_mix` | psiMax | 0.011 | 0.037 | 0.104 |
| `shape_biphasic_mix` | psiMin | -0.873 | 2.829 | 4.615 |
| `shape_biphasic_mix` | kappa | -0.782 | 1.031 | 0.536 |
| `shape_biphasic_mix` | zMIC | 0.156 | 0.268 | 0.251 |

`psiMin` 的 RMSE 与相对 RMSE 在所有场景都很大，主要由浅 `psiMin` 真值 S2 的边界解驱动（与 `docs/R07-optimization.md` 的机制诊断一致）；`kappa` 的偏差在形状偏离下明显（`+0.259`、`-0.237`、`-0.782`），与 §3.2 的最佳 Regoes 拟合偏差方向一致。

---

## 六、解释与限制

### 6.1 与既有研究的关系

- **同构基线复现既有结果**：`m=5` 的 OLS `0.947`、WLS `0.865`、fixed `0.959`、adaptive `0.958` 与 primary 研究的 `0.9497`/`0.8683`/`0.9592`/`0.9608` 很接近；`m=12` 的 `0.954`/`0.928`/`0.975`/`0.972` 与 `0.9469`/`0.9369`/`0.9728`/`0.9739` 也很接近。联合覆盖同样接近（`m=5` 的 OLS `0.858` 对 `0.846`、WLS `0.633` 对 `0.622`、fixed `0.878` 对 `0.874`、adaptive `0.878` 对 `0.879`；`m=12` 的 OLS `0.858` 对 `0.841`、WLS `0.795` 对 `0.805`、fixed `0.927` 对 `0.915`、adaptive `0.920` 对 `0.917`）。adaptive-eb 的 `0.949`/`0.952` 与 production-aligned 研究的 `0.942` 至 `0.951` 一致。差异来自生产引擎的 16 起点、profile-F 受限拟合的 3 个起点与 `zMIC` 下界 `1e-4`（primary 研究用 3 起点、2 个受限起点与 `1e-3` 下界），以及重复数与真值集合不同；本轮不把基线差异解释为方法改进。
- **`variance_trend_0.45` 与 production `trend` 一致**：`m=12` 的 adaptive-eb `0.960`/`0.863` 与 production-aligned 的 `trend` 平均 `0.9484`/`0.8412` 方向一致（后者平均 8 个真值与 5 个 `m`）；`m=5` 的 `0.933`/`0.805` 显示小样本下方差趋势的代价更大。
- **新增的浓度响应形状偏离是既有研究没有覆盖的维度**：primary 与 production-aligned 的均值函数都是 Regoes；`shape_5pl_nu2`、`shape_5pl_nu0.5` 与 `shape_biphasic_mix` 的欠覆盖不能由既有研究推出，也不能由 `trend` 的方差趋势结果代替。

### 6.2 机制解释

- **方差趋势**：OLS 忽略异方差，强趋势下 `psiMin` 与 `kappa` 的区间覆盖明显下降（`variance_trend_0.90` 的 OLS `psiMin` `0.647`、`kappa` `0.887`），边界命中增加（`psiMin` 上界 `14.2%`、`kappa` 上界 `4.0%`）。WLS、fixed、adaptive 与 adaptive-eb 从一阶段方差估计中自适应地吸收趋势，`m=12` 时 marginal 仍接近名义（`0.930` 至 `0.974`），但联合覆盖仍下降（`0.782` 至 `0.907`）；`m=5` 时方差估计自由度只有 3，所有方法都变差（adaptive-eb `0.908`/`0.732`）。`mHK` 对强趋势有改善（OLS `0.866` 到 `0.917`，adaptive-eb `0.942` 到 `0.960`），说明部分欠覆盖来自方差误设而非均值误设。
- **形状偏离**：最佳 Regoes 拟合把大部分曲线偏差吸收为 `kappa`（以及部分 `psiMin`、`zMIC`）的偏差，残差 RMSE 往往小于噪声；因此点估计落在参数盒内部，边界率低，但 profile-F 区间围绕有偏估计，`kappa` 覆盖崩塌（`5PL nu=2` 的 `0.605` 至 `0.808`，`5PL nu=0.5` 的 `0.582` 至 `0.708`，双相的 `0.302` 至 `0.402`）。`psiMax` 与 `zMIC` 多数仍接近名义，说明失效集中在形状参数而非尺度参数。
- **adaptive-eb 在形状偏离下并不优于 OLS**：`m=12` 的 `5PL nu=2` adaptive-eb 边缘 `0.875` 低于 OLS `0.905`；`5PL nu=0.5` 为 `0.832` 对 `0.869`；双相为 `0.656` 对 `0.723`。原因是 adaptive-eb 的收缩权重产生更窄的区间，而偏差仍在；这不是实现缺陷，而是「用方差收缩处理均值误设」的边界。`mHK` 与 `LR` 也不能修复形状偏离（例如双相 adaptive-eb 的 mHK `0.696`、LR `0.621`）。
- **边界率不是覆盖失效的充分诊断**：方差趋势下边界率升高且覆盖下降；形状偏离下边界率低（`0.3%` 至 `5.5%`）但覆盖严重下降。报告覆盖率时必须同时报告边界率，但不能用低边界率推断覆盖良好。

### 6.3 限制与未覆盖项

- 本轮只覆盖 3 个真值（S1 至 S3）、`m ∈ {5, 12}`、21 个浓度组、独立同分布高斯一阶段噪声与无删失 OLS 一阶段；没有覆盖 Tobit 左删失、`m=8/20/40`、其他真值、时间过程误设（`biphasic`、`regrowth`、`heavy_t`）或真实数据。
- `shape_biphasic_mix` 在 S3 上的偏离幅度很大（最大偏差为 `psiMax` 的 `1.97` 倍），应视为强误设压力场景；`shape_5pl_nu2` 与 `shape_5pl_nu0.5` 是较温和的 `25%` 至 `47%` `psiMax` 偏离。所有幅度已在 §3.2 列出，读者可按幅度解读，而不是只引用最严重或最温和的数字。
- 本轮是模拟研究，使用生产 Python 引擎；不是真实实验数据验证，也不是独立实现验证。覆盖率结论条件于上述设计，不能外推到其他采样方案、其他菌株/药物或临床预测。
- 既有探索性时间过程误设网格（`paper_validation_sim.py` 的 `biphasic`、`regrowth`、`heavy_t`）在本轮未运行；`docs/analysis-plan.md:72` 仍将其列为探索性。该网格与真实数据验证、Tobit 校准一起留待后续轮次。

---

## 七、复现命令与证据

### 7.1 命令（在仓库根目录执行；`<out>` 为输出目录）

```bash
python3.12 research-audit/m4_misspecification.py \
  --out <out> --replicates 200 --m 5,12 --workers 3
```

脚本支持 `--merge-only` 只合并已完成的单元；每个（场景、真值、`m`）单元在 200 个重复全部完成后才写检查点，合并时校验行数与重复数。

### 7.2 环境与输入

- Python `/opt/anaconda3/bin/python3.12`（3.12.7），NumPy 1.26.4，SciPy 1.13.1，pandas 2.2.2；macOS arm64，8 GiB 设备；重计算通过 `fcntl.flock` 在 `/tmp/ecolab-heavy.lock` 上串行。
- 根种子 `20261228`；每单元 200 重复；3 个真值；`m ∈ {5, 12}`；5 个方法；6 个场景。
- 输入 SHA-256：
  - `research-audit/m4_misspecification.py`：`1d11b1d07f906a6cec0487e57c365db182f2084b897d7f146c93e24e5cf6eea5`
  - `validation/models/two_stage_regoes.py`：`0696f63cc01dd272ca757071e1fde4529e15dff7e6926f25fabb7fbb0a2db594`
  - `validation/research_replication/independent_recompute.py`：`ecafeda8fb22159283e0c2f2f46a3d9455852315591e6179fb53355786c4f80d`
  - `validation/research_replication/formal_coverage.py`：`ef9eb3e39d51e6e280227e3687022854da2383a78a6b4630b828359700618c97`
  - `validation/research_replication/r06_validation.py`：`ab1714b0bbb7d0adef003970ce80eea011fcc7509c30dea8d020b246aa060c86`

### 7.3 证据文件

证据目录：`/Volumes/ボリューム/github任务/ecolab-optimization/r623/evidence/r6.2.3/m4/`，包含：

- `REPORT.md`（本报告）、`m4_summary.json`、`m4_summary.csv`、`m4_per_parameter.csv`、`m4_by_truth.csv`、`m4_scenario_deviations.csv`、`m4_trials.csv.gz`、`m4_joint.csv.gz`；
- `scripts/m4_misspecification.py`、`logs/run.log`、`environment.json`、`run_manifest.json`、`SHA256SUMS.txt`。

Captain handoff 副本：`~/.capy/artifacts/captain-ecolab-captain/handoffs/jam_01MAVZK4EXQZ8S7FJYX8JF2E3E/m4/`。

---

## 八、科学诚信声明

1. **全部结果保留**：6 个场景 × 2 个 `m` × 5 个方法 = 60 个汇总单元、240 个逐参数单元、18 个场景真值组合与 180 个按真值单元全部写入证据；欠覆盖、边界命中、偏差与 RMSE 均按实测报告，没有删除或改写负结果。
2. **基线差异如实说明**：同构基线与 primary/production-aligned 研究的数值接近但不完全相同；差异来源（生产引擎起点数、profile-F 受限起点、`zMIC` 下界、重复数与真值集合）已在 §6.1 说明，不把差异当作方法改进。
3. **不是独立验证**：本轮使用生产 Python 引擎与合成数据；结论只描述该引擎在给定设计下的频率表现，不是真实实验验证，也不是独立实现验证。
4. **未覆盖项明确列出**：时间过程误设网格、Tobit 左删失、其他 `m` 与真值、真实数据均未在本轮运行（§6.3）。
