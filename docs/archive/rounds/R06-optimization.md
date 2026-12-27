# R06：同行专家视角的再审查与两阶段引擎再优化（不新增功能）

> **R07 更正（2026-12-21）**：R06 的模拟覆盖率表在 `r06_validation.py merge()` 中误用 `F(1, m−4)`（时间点数）代替 `F(1, n_groups−4)=F(1,17)`（21 个浓度组），导致 m=5 覆盖率 1.000（`F(1,1)=161.45`）、m=8/12 偏高、m=40 偏低。修正后 adaptive-eb 非 lod F 覆盖按 m 为 0.9488/0.9510/0.9484/0.9462/0.9423；详见 `docs/R07-optimization.md` §B1 与 `results/r07_r06_coverage_corrected.csv`。另：R06 报告把 3 个无有限 MLE 浓度组误写为 19_3 CIP 0.078/0.156 与 19_3 Gen 2.5；实际为 19_3 Gen 2.5、19_3 Spec 50、22_3 CIP 0.15625（见 R07 §D3）。
>
> **R07 勘误 2（2026-12-21，复核阶段 0）**：本文件 lod 行（F 覆盖 0.3730、mHK 0.8397、有效率 0.804）同样含 m=5 假象：m=5 仅 40/1920 条参数记录有效（有效率 2.08%）且覆盖率记为 1.000。按 m=8–40 有效格重算，朴素截断基线为 **F 0.213、mHK 0.786、联合 F 0.050、联合 Scheffé 0.101**（m=8–40 有效率 1.000；R06 原阈值下 F 0.216、mHK 0.800）。原表数值保留作历史记录，引用时请用修正值；见 `docs/R07-optimization.md` 勘误说明。
>
> **R07 注记（Tobit 与单位，2026-12-25 R12 整理）**：§五「一阶段删失（Tobit）似然……不加入引擎」与 §六「检出限删失只能靠“重复最小值”提示，不能修正」已被 R07 改变：R07 新增可选 Tobit 一阶段 `stage_one(..., censoring='tobit')` / `tobit_slope` / `analyze(..., censoring='tobit')`，默认 `ols` 路径不变；F 覆盖率 0.841–0.897，仍低于名义 0.95（见 `docs/R07-optimization.md` §D5）。§4.2 的斜率最大绝对差 1.35e-7 为 R06 历史值（ln 单位；证据包 `r06_real_data.json` 为 1.242e-7），R07 重跑为 1.25e-7（ln 单位；证据包 `r07_tobit.json` 为 1.242e-7，见 `docs/R07-optimization.md` §D3）。


日期：2026-12-20　·　验证程序 `1.3.0 → 1.4.0`　·　应用版本保持 `6.2.1`
范围：`validation/models/two_stage_regoes.py`（核心引擎）、`validation/tests/test_r06_optimization.py`、
`validation/research_replication/r06_validation.py`、`r06_optimizer_stress.py`、`r06_real_data.py`、
`validation/tools/build_foerster_dataset.py`、`validation/datasets/foerster-2016-timekill-v1/`、
`research-audit/check_metafor_dl.R`、`check_foerster_censreg.R`、两阶段界面与本文档。
不新增方法、不改 `METHODS`、不改教学核心与 6.2.1 冻结示例。

---

## 一、专家会怎么"有话"：R06 复审发现（证据）

R05 把"模型内推断"补到了两阶段框架的上限。同行专家（抗菌药效建模、meta 分析/小样本推断、非线性回归、可复现研究）
仍会追问五类问题：**(1)** 证据与生产一致吗？**(2)** 四个参数一起看，覆盖够吗？**(3)** 真实 time-kill 数据最大的两个
违规——检出限删失与方差不齐——测过吗？**(4)** 统计量与命名对不对？**(5)** 优化器还能更可靠吗？

| # | 位置 | 专家会指出的问题（证据） | 严重度 | R06 处理 |
| --- | --- | --- | --- | --- |
| 1 | `r05_validation.py` L125 | "生产对齐模拟"给 `fit_two_stage` 传的是**中点 + 4 个均匀随机起点**，不是生产 `_full_starts`（R05 为 18 起点）；docstring 写 100 重复/20 000 数据集，实际运行 40 重复/8 000 | 高（证据） | 模拟改为 `fit_two_stage(c, y, w)` 生产默认（26 起点、默认种子）；docstring 修正；重跑 21 600 数据集 |
| 2 | `r05_optimizer_stress.py` L57 | `sobol16` 定义（中点+15 Sobol）**不是**生产 `_full_starts`（还多 2 个均匀随机点）；参考解只有 32 Sobol | 中（证据） | 压力测试并列 `prod_r05`、`prod_r06`、`sobol32`、`sobol8_alg8`；参考 = 47 Sobol + 代数起点 |
| 3 | `profile_intervals` / 报告 | 四个参数各报 95% 边际区间，**没有多重性校正**。R05 试验数据上"四参数同时覆盖"的联合覆盖率只有 **0.903**（m=40 时 **0.820**） | 高 | 新增 `familywise_profile_intervals`（Scheffé 同时区间、Bonferroni 区间）与 `familywise_thresholds`；模拟报告联合覆盖率 |
| 4 | `stage_one` / 真实数据 | time-kill 数据在检出限（100 CFU/mL）处**左删失**：Foerster 数据 2 056 个观测中 130 个（6.3%）删失。把低于检出限的值截断在检出限（最常见的朴素做法，Helsel 2006）会让 10/23 个实验至少一个参数变化 >10%（ψmin 最大 98%，κ 最大 8 倍并顶到边界）；引擎对删失无任何提示 | 高 | `stage_one` 新增 `repeated_minimum`/`minimum_count`；真实数据用 Tobit 一阶段对照并量化删失效应；删失似然属新功能，不加，写入局限 |
| 5 | `_adaptive_eb_full` | 轨迹残差方差为 0（如全部贴检出限）时，`WLS`/`adaptive` 报错，但 `adaptive-eb` **不报错**，把零方差组以无穷权重送入拟合。LOD 截断模拟 m=5 时 470/480 个数据集含零方差组 | 中高 | 抽出 `_require_positive_variances`，`weights` 与 `_adaptive_eb_full` 共用；错误信息说明原因与处置 |
| 6 | `_heterogeneity` | DL τ² 分母用截距式 `Σa − Σa²/Σa`；四参数回归的正确形式是 `Σ a_i(1−h_ii)`。r02 WLS 上 τ²(DL) 由 0.000256 变 0.000392（+53%）；metafor 27 个线性 meta 回归案例中旧式最多偏低 29% | 中 | 分母改为 `Σ a_i(1−h_ii)`，输出 `tau2_dl_denominator`；`check_metafor_dl.R` 对照 metafor 5.2.1：最大相对差 **6.0e-14** |
| 7 | `_diagnostics` | AIC/BIC 用 `−2ll + 2p`、`p=4`，**漏掉权重对数项 `Σ log v_i`**（不同方法间不可比），也没有小样本 AICc | 中 | 完整高斯剖面似然（含 `Σ log v_i`，`k=5`），新增 `log_likelihood`、`aicc`（`n > k+1` 才有定义） |
| 8 | `_diagnostics` L901 | `influence.flagged[].group` 永远是 `None` | 低 | 传入组键，填真实组名 |
| 9 | 命名 | 文档称"HKSJ 因子"，但 `q_HK = Σe²/(1−h)/Σe²` 是带杠杆校正的 **modified HK（mHK）**（Röver et al. 2015）。metafor `test="knha"` 的原始 HK 在固定权重下等于模型内 F 区间（R 对照 2e-16） | 中 | 新增同值别名 `mhk_factor` 与 `hksj_factor_note`；文档/界面改称 mHK（保留旧键） |
| 10 | `L = log([.001,.001,.1,.001])` | zMIC 下界 0.001 mg/L 把真实 β-内酰胺挡在盒外：Foerster 表 S1 中头孢克肟 zMIC=3.98e-4、头孢曲松 4.01e-4 mg/L | 中 | zMIC 下界放宽到 0.0001 mg/L；真实数据 21/23 个文件与 drc 相对差 ≤1e-3（余下 2 个为弱识别/仍越界文件，见 §四.6） |
| 11 | `profile_f_statistics` | 受限拟合只从最优点与盒中点出发；没有用真值本身 | 低 | 增加 `z0` 起点（360 个数据集的试探显示 F 不增；正式模拟全部走该入口） |
| 12 | `fit_f_dist_robustly` | 存在非有限输入时 `tail_p_value`/`prob_outlier` 整列变 NaN | 低 | 按 limma 语义保留有效位置、无效位置 NaN |
| 13 | 模拟设计 | **AR(1) 序列相关**没测过（同一培养物重复取样，时间序列的常识性质） | 中 | 新增 `ar1`（ρ=0.6）：F 覆盖 0.969、mHK 0.980；结论见 §四.4（OLS 的 s² 吸收 AR(1)，不是失效点）；`stage_one` 增加 lag-1/DW 诊断 |
| 14 | 模拟设计 | 只测了**方差离群**（噪声尺度 ×20），没测**响应污染**（一个浓度的斜率被抬高） | 中 | 新增 `contam`（+0.30 log10 CFU/mL/h）：F 0.959、mHK 0.974；m=40 时 F 0.918 → mHK 0.946；影响诊断在试探中 67%–95% 标出污染组 |
| 15 | 诊断 | 残差方差随浓度增长（低 CFU 计数噪声更大）是真实数据的普遍现象：Foerster 23 个实验文件里 20 个 SE 随浓度单调上升（中位 Spearman ρ=0.755），引擎无此诊断 | 中 | 新增 `diagnostics.variance_trend`；趋势 EB 原型验证后**否决**（§五） |
| 16 | 模拟报告 | 只报边际覆盖，没有按参数、按是否碰边界分层，也没有蒙特卡洛标准误 | 低 | 报告按参数覆盖（0.964–0.970）、边界条件覆盖（碰边界 F 0.947 vs 内部 0.967；mHK 0.977/0.979）、`mc_se_f` |
| 17 | 验证链 | 模拟用"真值处 F 值"判覆盖，`analyze` 用轮廓区间端点判覆盖，二者从未在端到端层面核对 | 中 | `r06_validation.py --e2e 120`：117 个可评估数据集、468 个参数区间，覆盖率 0.8846 vs 0.8868，仅 1 个不一致 |
| 18 | 文献 | **勘误**：R05 把 Damesa et al. (2017) 引作 *Crop Sci.* 57:2435–2447；实际为 *Agronomy Journal* 109:845–857（doi:10.2134/agronj2016.07.0395） | 低 | 本文档更正；两阶段 vs 一阶段结论不变 |
| 19 | 文档 | R05 docstring 写"profile_F_hc3"判覆盖，报告数字却是 HKSJ/mHK；两处口径需统一 | 低 | R06 模拟同时给出 F、mHK、Bonferroni、Scheffé 四个口径 |

> 说明：`src/` 下教学核心、分析引擎 2.2.0 与 `data/examples/ecolab-stage6-research-6.2.1.*` 仍是 6.2.1 冻结契约。
> 本轮 `src/` 只改两阶段研究界面（`two-stage-ui.js`、`two-stage.html`）；科学核心零改动。

## 二、文献与开源依据

- **模型与 time-kill 方法**：Regoes RR, Wiuff C, Zappala RM, Garner KN, Baquero F, Levin BR (2004) *Antimicrob. Agents Chemother.* 48:3670–3676；
  Foerster S, Unemo M, Hathaway LJ, Low N, Althaus CL (2016) *BMC Microbiol.* 16:216（doi:10.1186/s12866-016-0838-9；数据与 R 代码 `sunnivas/PDfunction`，GPL-3.0）；
  Nielsen EI, Friberg LE (2013) *Pharmacol. Rev.* 65:1053–1090。
- **两阶段 vs 一阶段**：Damesa TM, Möhring J, Worku M, Piepho HP (2017) *Agronomy Journal* 109:845–857（doi:10.2134/agronj2016.07.0395，**更正 R05 的期刊/卷页**）；
  Lindstrom & Bates (1990) *JASA* 85:1120–1129；Pinheiro & Bates (2000)；`saemix`（Comets, Lavenu, Lavielle 2017 *JSS* 80(3)）、`nlmixr2`（Fidler 2022, CRAN）为层级数据金标准，属新模型，不做。
- **变量投影 / 可分非线性最小二乘**：Golub GH & Pereyra V (1973) *SIAM J. Numer. Anal.* 10:413–432；Golub & Pereyra (2003) *Inverse Problems* 19:R1–R26；
  多起点参照 `nls.multstart`（Padfield, Matheson, Windram 2018, CRAN）。
- **小样本稳健推断与异质性**：Knapp G & Hartung J (2003) *Stat. Med.* 22:2693–2710；IntHout J, Ioannidis JPA, Borm GF (2014) *BMC Med. Res. Methodol.* 14:25；
  Röver C, Knapp G, Friede T (2015) *BMC Med. Res. Methodol.* 15:99（**mHK：`q = max(1, Σ w_i r_i²/(1−h_ii) / (k−p))`，即本引擎的 `hksj_factor`/`mhk_factor`**）；
  Viechtbauer W (2005) *J. Educ. Behav. Stat.* 30:261–293；Viechtbauer W (2010) *J. Stat. Softw.* 36(3)（metafor 5.2.1，本轮的 DL/HK 对照）；
  MacKinnon JG & White H (1985) *J. Econometrics* 29:305–325；Long JS & Ervin LH (2000) *Am. Stat.* 54:217–224；White H (1980) *Econometrica* 48:817–838；`sandwich`（Zeileis 2004 *JSS* 11(10)）。
- **多重性 / 同时区间**：Scheffé H (1953) *Biometrika* 40:87–104；Hothorn T, Bretz F, Westfall P (2008) *Biom. J.* 50:346–363（`multcomp`）。
- **经验贝叶斯与稳健超参数**：Smyth GK (2004) *Stat. Appl. Genet. Mol. Biol.* 3(1):Article 3；Phipson B et al. (2016) *Ann. Appl. Stat.* 10:946–963；
  Ritchie ME et al. (2015) *Nucleic Acids Res.* 43(7):e47（limma 4.0.1；注意 4.0.1 的 `squeezeVar(robust=TRUE)` 在不等 df 时改走 `fitFDistUnequalDF1`，本引擎的移植目标是 `fitFDistRobustly`，等 df 6 例逐项一致）。
- **非线性回归与参考实现**：Ritz C et al. (2015) *PLoS ONE* 10(12):e0146021（drc 4.0.0）；Baty F et al. (2015) *J. Stat. Softw.* 66(5)（nlstools）；
  Greenwell & Schubert Kabban (2016) *R J.* 8(1)（investr）；Neill JW (1988) *Ann. Stat.* 16:733–740（非线性失拟检验）；Sprouffske & Wagner (2016) *BMC Bioinformatics* 17:292（growthcurver，生长曲线实践）。
- **检出限 / 删失**：Helsel DR (2006) *Chemosphere* 65:2434–2439（替代法会毁掉结果）；`censReg` 0.5.40（Henningsen，Tobit 最大似然，Foerster 原文所用）。
- **模拟研究规范**：Morris TP, White IR, Crowther MJ (2019) *Stat. Med.* 38:2074–2102（ADEMP：目标、数据生成、估计、性能指标）；
  Koehler E, Brown E, Haneuse SJ-PA (2009) *Am. Stat.* 63:311–315（蒙特卡洛误差）。本轮据此补齐：按参数、按边界分层、联合覆盖、MC 标准误、与生产一致的估计路径。
- **诊断**：Durbin J & Watson GS (1950) *Biometrika* 37:409–428；Hurvich CM & Tsai C-L (1989) *Biometrika* 76:297–307（AICc）；
  轮廓似然：Venzon & Moolgavkar (1988)；Meeker & Escobar (1995)；Raue et al. (2009) *Bioinformatics* 25:1923–1929。
- **Bootstrap**：Efron (1987) *JASA* 82:171–185；DiCiccio & Efron (1996) *Stat. Sci.* 11:189–228；Davidson & Flachaire (2008) *J. Econometrics* 146:162–169（wild bootstrap，未实施，列为后续）。

## 三、实施内容

1. **代数（变量投影）起点**：`_algebraic_starts(c, y, w)` 利用 Regoes 曲线在固定 `(κ, zMIC, ρ=−ψmin/ψmax)` 时对 `ψmax` 线性：
   `g(c) = (1−q) + ρq`，`q = expit(κ log(c/zMIC) − log ρ)`，`ψ(c) = ψmax·g(c)`。在 `κ∈{0.5,1,2,4,8}` × `zMIC∈{7 个分位/端点}` × `ρ∈{0.05,0.2,0.5,1,2,5,20}`
   的网格上闭式求 `ψmax = Σw²gy / Σw²g²`（截断到盒内），按 SSE 取 8 个互异候选。`_full_starts(seed, n_starts, c, y, w)` 把它们接在 R05 起点之后：
   **生产起点 18 → 26**（中点 + 15 Sobol + 2 均匀 + 8 代数），全部确定性。`fit_two_stage`/`analyze` 传入数据即启用。
2. **zMIC 下界**：`L[3] = log(0.0001)`（原 0.001），覆盖头孢克肟/头孢曲松等低 zMIC 真实数据；其余界不变。
3. **同时区间**：`_familywise_intervals` 与 `profile_intervals` 共用轮廓缓存与延续法求根：
   - Scheffé：`ΔNLL` 阈值 `0.5·n·log(1 + 4·F(4, n−4; 0.95)/(n−4))`；
   - Bonferroni：`0.5·n·log(1 + F(1, n−4; 0.9875)/(n−4))`。
   输出 `familywise_profile_intervals[name] = {scheffe: {...}, bonferroni: {...}}` 与 `familywise_thresholds`；与边际区间满足 F ⊂ Bonferroni ⊂ Scheffé。
4. **一阶段诊断（加性，不改斜率/方差/权重）**：`stage_one` 每组新增
   `lag1_autocorrelation = Σe_t e_{t−1}/Σe²`、`durbin_watson = Σ(e_t−e_{t−1})²/Σe²`、
   `curvature_t`/`curvature_p`（对 `t` 加二次项 `tc²−mean(tc²)` 的 t 检验，df=m−3）、
   `hc3_variance = Σ tc²(e/(1−h_ii))²/Sxx²` 与 `hc3_ratio`、`repeated_minimum`/`minimum_count`（最小值重复出现 ≥2 次，提示检出限截断）。
   `analyze` 输出 `stage_one_diagnostics` 汇总（中位 lag-1/DW、曲率标记数、HC3 比中位/最大、重复最小值组名）。
5. **方差趋势诊断**：`diagnostics.variance_trend` 给出 `log s_i²` 对 `log c_i`（正浓度）与 `|拟合斜率|` 的 Spearman ρ 与 p；不改变权重。
6. **DL 回归分母**：`denom = Σ a_i(1−h_ii)`（`a_i = w_i²`，`h_ii` 为加权 Jacobian 的杠杆）；输出 `tau2_dl_denominator`。
7. **AIC/BIC/AICc**：`ll = −0.5·[n(log(2π·SSE/n)+1) + Σ log v_i]`（`v_i = 1/w_i²`），`k = 5`；`aicc = aic + 2k(k+1)/(n−k−1)`（`n>k+1`，否则 `None`）；新增 `log_likelihood`。
8. **诊断补全**：`inference.leverage`、`inference.studentized_residuals`；`influence.flagged[].group` 为真实组名。
9. **零方差守卫**：`_require_positive_variances(v)` 被 `weights` 与 `_adaptive_eb_full` 共用；错误信息指出"常数观测（如全部贴检出限）"及处置（用 OLS 或剔除该轨迹）。
10. **命名**：`inference.mhk_factor`（= `hksj_factor`）、`hksj_factor_note`；`robust_profile_intervals[name].mhk_factor`；模块 docstring 与界面文案改为 mHK（保留旧键与 `type="profile_F_hksj"` 兼容）。
11. **其他**：`profile_f_statistics` 增加 `z0` 起点；`_analyze_groups(groups, ...)` 从 `analyze` 拆出（真实数据用预计算 Tobit 斜率走同一二阶段引擎）；`fit_f_dist_robustly` 非有限输入位置修正；`_variance_trend` 过滤非有限方差。
12. **界面**：摘要表加"同时区间（Scheffé, 4 参数）"、稳健区间改称 mHK；诊断表加 AICc、方差趋势、一阶段诊断、同时区间阈值、标记组名；分组表加 lag-1、HC3 比、重复最小三列；状态行更新。

## 四、验证证据

### 4.1 测试、构建与接口

- **Python**：`pytest validation/tests -q` → **208 passed**（原 183 + 新增 25；`test_r06_optimization.py`）。（R06 当时口径；`test_r06_optimization.py` 当前 26 个用例，R07 新增 1 项；当前基线见 `validation/README.md`。）
- **Node**：`npm test` → **988 通过 / 0 失败**（源码只改两阶段界面与文档；`check:version`、`audit:data`、`check:syntax`、`build:web` 通过）。（R06 当时口径。）
- **CLI**：五方法 `GRID_CONSISTENT`；`adaptive-eb` 输出 30 键（新增 `familywise_profile_intervals`、`familywise_thresholds`、`stage_one_diagnostics`）。
- **无头 Chrome**（`work/browser-r06/browser-check-r06.js`）：健康徽标、示例 CSV、`adaptive-eb`/`OLS`/`WLS`/`fixed`/`adaptive` 五方法、摘要/诊断/分组表新行、非法 CSV 拒绝全部通过；**浏览器导出 JSON 与 CLI 逐字节一致**（`max|Δparam|=0`），无 4xx/5xx 与页面错误（除预期 400）。

### 4.2 外部实现对照（R 4.6.2）

| 对照 | 样本 | 指标 | 结果 |
| --- | --- | --- | --- |
| limma 4.0.1 `fitFDistRobustly` | 7 组（3 夹具 + 4 合成） | `scale` / `df2` / `df2_shrunk` | 最大相对差 **2.2e-9** / **7.1e-8** / **7.2e-8**；等 df 6 例 `var_post` ≤2.2e-9 |
| R `numDeriv` + 手工 HC3/mHK | 9 组（3 夹具 × 3 方法） | `q_j` / `mhk` / `SE(log θ)` | **3.4e-9** / **8.2e-11** / **1.0e-9**（与 R05 相同；改名不改数值） |
| drc 4.0.0 `LL.4` | 同上 9 组 | 四参数点估计 | **3.3e-5**（OLS ≤8.6e-6） |
| metafor 5.2.1 `rma(method="DL")` | 27 个线性 meta 回归案例（n=12/20/35，p=2/3/4，τ=0/0.08/0.25） | τ²(DL) | 回归分母 **6.0e-14**；截距式旧公式最大偏低 **29.2%** |
| metafor 5.2.1 `test="knha"` | 线性 meta 回归（固定权重 / τ²>0） | SE | 原始 HK = 模型 SE（固定权重，2.5e-16）；τ²>0 时手工 `Σw r²/(n−p)` 一致（2.3e-16）；mHK 比 HK 宽 1.098 倍 |
| censReg 0.5.40（Foerster 数据） | 23 个文件、246 个可比浓度 | 一阶段斜率 / SE | 最大绝对差 **1.35e-7**（ln 单位；R06 历史值，R07 重跑为 1.25e-7）/ 相对差 **3.0e-7** |
| drc 4.0.0（Foerster 数据，引擎 OLS 用同一斜率表） | 23 个文件 | 四参数点估计 | 21/23 文件最大相对差 **≤1e-3**；越界 2 个见 §4.6 |

> limma 说明：limma 4.0.1 的 `squeezeVar(robust=TRUE)` 在**不等 df** 时改走新函数 `fitFDistUnequalDF1`（本引擎未移植，仍按 `fitFDistRobustly` 的 F 分位变换）；
> 等 df 时两者是同一函数。这一点写入局限，不把不等 df 的 `var_post` 混入对照。

### 4.3 优化器全局可靠性（240 个随机问题）

参考解 = 中点 + 47 scrambled-Sobol 起点 + 12 个代数起点（比 R05 的 32-Sobol 参考更强）。`r06_optimizer_stress.py`：

| 起点设计 | 起点数 | >1e-6 | >1e-4 | >1% | 最大相对 SSE 差 | 平均耗时/问题 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `rand4`（R04） | 4 | 7.5% | 7.1% | 5.0% | 0.226 | 36 ms |
| `sobol16_r05`（R05 压力定义） | 16 | 4.17% | 3.33% | 2.08% | 0.168 | 161 ms |
| `prod_r05`（R05 生产） | 18 | 4.17% | 3.33% | 2.08% | 0.168 | 171 ms |
| `sobol8_alg8` | 16 | 1.25% | 0.83% | 0.42% | 0.0125 | 155 ms |
| **`prod_r06`（R06 生产）** | **26** | **0.83%** | **0.42%** | **0%** | **0.0038** | **232 ms** |
| `sobol32` | 32 | 2.08% | 1.25% | 0.83% | 0.062 | 299 ms |

- 同一 240 题、同一更强参考下，R05 生产起点有 5 题（2.08%）停在 >1% 次优解（R05 报告在 32-Sobol 参考下为 1.7%），R06 生产起点 **0 题**；>1e-6 由 10 题降到 2 题。
- `prod_r06` 比 `sobol32` 更快且更可靠：代数起点把起点放进"最优解贴盒面"的正确盆地，Sobol 云只负责覆盖内部。
- 剩余 2 题是同一极端退化问题（seed 20261250：ψmax→下界、zMIC→下界、κ→上界同时成立），SSE 差 0.38%，已由边界标记暴露。

### 4.4 生产对齐模拟（21 600 数据集）

设计（`r06_validation.py`，种子 20261226）：8 真值 × m∈{5,8,12,20,40} × **9 种结构** × 60 重复 = 21 600 数据集、432 000 条参数记录；
5 方法（OLS、WLS、adaptive、adaptive-eb、eb-r04）。每个数据集由原始 log10 CFU 轨迹生成，经生产 `stage_one`、生产 `fit_two_stage(c, y, w)`（默认种子、26 起点）、`profile_f_statistics`、`_hc3_factors`/`_hksj_factor`；
**不复制任何拟合代码**。9 种结构：`design`、`hetero`（尺度 sd 0.35）、`hetero+`（0.70）、`outlier`（一组噪声 ×20）、`tau`（组级斜率扰动 N(0,0.04)）、
`ar1`（组内残差 AR(1)，ρ=0.6）、`lod`（100 CFU/mL 检出限截断，朴素替代）、`contam`（一组真实斜率 +0.30）、`trend`（噪声尺度 ∝ exp(0.45·z(log c))）。

**adaptive-eb 按结构汇总（对 m 平均）**

| 结构 | F 覆盖 | mHK 覆盖 | Bonferroni | Scheffé | 联合 F | 联合 Bonferroni | 联合 Scheffé | 相对 RMSE | 碰边界 | 稳健 EB 触发 | 有效率 | mHK 宽度因子 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| design | 0.9706 | 0.9815 | 0.9931 | 0.9982 | 0.9125 | 0.9771 | 0.9933 | 4.42 | 0.035 | 0.095 | 1.000 | 1.111 |
| hetero | 0.9710 | 0.9826 | 0.9931 | 0.9979 | 0.9129 | 0.9788 | 0.9933 | 3.65 | 0.025 | 0.038 | 1.000 | 1.114 |
| hetero+ | 0.9733 | 0.9831 | 0.9939 | 0.9982 | 0.9208 | 0.9796 | 0.9938 | 3.78 | 0.028 | 0.033 | 1.000 | 1.112 |
| outlier | 0.9706 | 0.9828 | 0.9928 | 0.9988 | 0.9079 | 0.9771 | 0.9958 | 4.28 | 0.037 | 0.589 | 1.000 | 1.114 |
| tau | 0.9450 | 0.9660 | 0.9820 | 0.9943 | 0.8462 | 0.9462 | 0.9792 | 4.53 | 0.047 | 0.035 | 1.000 | 1.134 |
| ar1 | 0.9688 | 0.9804 | 0.9916 | 0.9978 | 0.9092 | 0.9754 | 0.9933 | 4.65 | 0.060 | 0.041 | 1.000 | 1.136 |
| contam | 0.9586 | 0.9742 | 0.9853 | 0.9934 | 0.8779 | 0.9538 | 0.9779 | 3.75 | 0.043 | 0.085 | 1.000 | 1.160 |
| trend | 0.9705 | 0.9829 | 0.9932 | 0.9982 | 0.9096 | 0.9792 | 0.9950 | 4.54 | 0.042 | 0.008 | 1.000 | 1.117 |
| **lod**（朴素截断）† | **0.3730** | 0.8397 | 0.4003 | 0.4193 | 0.0462 | 0.0658 | 0.0846 | 5.40 | 0.793 | 0.001 | 0.804 | 2299 |

† 该行原值含 m=5 假象（m=5 仅 2.08% 有效、覆盖率记为 1.000）；按 m=8–40 有效格重算为 F 0.213、mHK 0.786、联合 F 0.050、联合 Scheffé 0.101，见文首勘误 2。

**adaptive-eb 按 m（不含 lod，8 结构 × 60 重复 × 8 真值）**

| m | F 覆盖 | mHK 覆盖 | 联合 F | 联合 Bonferroni | 联合 Scheffé | 相对 RMSE | 碰边界 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 4.55 | 0.049 |
| 8 | 0.9869 | 0.9929 | 0.9565 | 0.9974 | 0.9992 | 4.12 | 0.038 |
| 12 | 0.9636 | 0.9799 | 0.8883 | 0.9784 | 0.9935 | 4.30 | 0.037 |
| 20 | 0.9471 | 0.9670 | 0.8448 | 0.9523 | 0.9862 | 3.93 | 0.037 |
| 40 | 0.9327 | 0.9562 | 0.8086 | 0.9263 | 0.9721 | 4.10 | 0.038 |

**关键单元（adaptive-eb）**

| 单元 | F 覆盖 | mHK 覆盖 | mHK 宽度因子 | 联合 F | 联合 Scheffé |
| --- | ---: | ---: | ---: | ---: | ---: |
| tau m=12 | 0.9490 | 0.9714 | 1.134 | 0.8354 | 0.9896 |
| tau m=20 | 0.9167 | 0.9443 | 1.134 | 0.7688 | 0.9688 |
| tau m=40 | 0.8818 | 0.9286 | 1.143 | 0.6979 | 0.9375 |
| contam m=40 | 0.9177 | 0.9464 | 1.157 | 0.7562 | 0.9521 |
| ar1 m=40 | 0.9370 | 0.9599 | 1.164 | 0.8188 | 0.9812 |
| design m=40 | 0.9359 | 0.9578 | 1.112 | 0.8271 | 0.9792 |
| trend m=40 | 0.9427 | 0.9641 | 1.111 | 0.8312 | 0.9833 |
| lod m=8 | 0.1010 | 0.8458 | 3513 | 0.0354 | 0.0542 |
| lod m=40 | 0.3906 | 0.6990 | 1404 | 0.0708 | 0.1479 |

**按参数（adaptive-eb，非 lod）**：F 覆盖 psiMax 0.970 / psiMin 0.964 / kappa 0.967 / zMIC 0.964；mHK 0.982 / 0.978 / 0.979 / 0.977。
**边界条件**（非 lod）：碰边界 3 044 条参数记录 F 0.947、mHK 0.977；内部 73 756 条 F 0.967、mHK 0.979。

**方法对照（非 lod，40 个单元平均）**

| 方法 | F 覆盖 | mHK 覆盖 | 联合 F | 联合 Bonferroni | 联合 Scheffé | 相对 RMSE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| OLS | 0.9628 | 0.9804 | 0.8915 | 0.9717 | 0.9896 | 4.83 |
| WLS | 0.9530 | 0.9703 | 0.8626 | 0.9571 | 0.9838 | 4.05 |
| adaptive | 0.9791 | 0.9878 | 0.9380 | 0.9848 | 0.9962 | 4.45 |
| **adaptive-eb** | **0.9661** | **0.9792** | **0.8996** | **0.9709** | **0.9902** | **4.20** |
| eb-r04 | 0.9659 | 0.9791 | 0.8990 | 0.9707 | 0.9902 | 4.19 |

**结论**

1. **R05 的结论在生产起点下复现**：正确设定与组间异方差（design/hetero/hetero+/outlier/trend）下 adaptive-eb 的 F 覆盖 0.971–0.973、mHK 0.982–0.983。
   40 个非 lod 单元里 29 个 F ≥ 0.95、37 个 mHK ≥ 0.95；未达 0.95 的集中在 m=40 与 tau/contam（m=40 的 F 均值 0.9327，mHK 0.9562）。
2. **多重性缺口是真实的，而且比 R05 报告显示的更大**：四个边际 95% 区间的联合覆盖只有 0.90（m=40 时 0.81）；Bonferroni 把它抬到 0.971、Scheffé 抬到 0.990（m=40：0.926 / 0.972）。
   新增的 `familywise_profile_intervals` 是"四参数一起看"时应当报告的口径；Scheffé 在 tau m=40 仍只有 0.9375（受 F 区间本身在未建模异质性下的不足拖累，需同时看 mHK 灵敏度区间）。
3. **AR(1) 序列相关不是失效点**：`ar1`（ρ=0.6）下 F 0.969、mHK 0.980，m=40 时 F 0.937 → mHK 0.960。原因：带截距的线性趋势里 OLS 的 `s²` 本身就把 AR(1) 的方差膨胀 `(1+ρ)/(1−ρ)` 吸收进残差方差，
   斜率方差近似不变；真正变差的是 m 大时 `s²` 的有效自由度减少（权重估计更抖），mHK 把它补回。`stage_one` 的 lag-1/DW 诊断（`ar1` 中位 0.127 vs 其他结构 −0.20）能识别这类数据。
4. **响应污染（contam）**：单组斜率 +0.30 时 F 0.959、mHK 0.974；m=40 时 F 0.918 → mHK 0.946。稳健 EB 只防方差离群，不防均值污染；这类点靠 `diagnostics.influence`（Cook/DFBETAS/留一）暴露。
5. **方差趋势（trend）**：噪声尺度随浓度变化 4.7 倍时覆盖仍为 F 0.971 / mHK 0.983——权重是相对量，共同尺度变化被 F 统计量的分子分母约掉；
   但 `diagnostics.variance_trend` 在真实数据上强烈显著（§4.6），提示"常数先验方差"的 EB 假设在真实数据上值得怀疑，分析时应同时看 WLS。
6. **检出限截断（lod）是唯一导致覆盖崩溃的结构**：朴素截断下原表 F 覆盖 0.373、mHK 0.840（含 m=5 仅 2.08% 有效的 1.000 假象；按 m=8–40 有效格重算为 F 0.213、mHK 0.786；mHK 宽度因子爆炸到 10³ 量级，只能当"严重失拟"信号），79% 的拟合碰边界，联合 Scheffé 仅 0.085（重算 0.101）；
   m=5 时 470/480 个数据集含常数轨迹，四个加权方法（WLS/adaptive/adaptive-eb/eb-r04）**拒绝拟合**（有效率 2.08%），只有 OLS 继续（F 0.67）。
   这不是引擎能靠加权修好的问题：一阶段必须用删失似然（Foerster 用 `censReg` 的 Tobit），这正是 §4.6 真实数据验证的入口。
7. **OLS 的 mHK 因子在污染/离群下不可用**（宽度因子均值 18.6 / 6.5），与 R05 的结论一致；mHK 面向方差收缩方法。
8. **稳健 EB 守卫**在 outlier 结构触发 58.9%、在干净结构 0.8%–9.5%；与 R04 非稳健 EB 的平均覆盖/RMSE 差异 <0.2%，仍是"无离群零退化"的安全守卫。

### 4.5 端到端一致性（`analyze` 轮廓区间 vs 真值处 F 值）

`r06_validation.py --e2e 120`：120 个数据集（循环覆盖 9 种结构 × 5 个 m，每格 1–2 个），`analyze(rows, 'adaptive-eb')` 直接给出的轮廓区间与同一数据上 `F_j ≤ F(1, n−4)` 的判定逐参数比较：

- 3 个数据集被拒绝（lod m=5 的零方差轨迹，符合预期）；0 个 `NOT_ASSESSED`；117 个可评估数据集、468 个参数区间；
- 轮廓区间覆盖率 **0.8846**，F 判定覆盖率 **0.8868**，仅 **1** 个不一致（0.2%）；
- 结论：R05 模拟所用的"真值处 F 值"快路径与生产 `analyze` 的轮廓区间端点一致，模拟证据可以代表生产行为。

### 4.6 真实数据验证：Foerster et al. (2016) time-kill 数据

**数据**（`validation/datasets/foerster-2016-timekill-v1/`，`sunnivas/PDfunction` 分支 `Reproduce` 提交 `091da60`，GPL-3.0）：
23 个原始文件（9 种抗生素 × DG666 的 18 个野生型实验 + 5 个 WHO 参考株环丙沙星实验）、2 056 个观测、**130 个左删失**（100 CFU/mL，6.3%）、0–6 h 每小时 7 个点、每文件 9–12 个浓度。
`19_3_2015_WT_Spec.txt` 在剂量 50、6 h 有一行重复（原始数据），Tobit 照原文计入，朴素 `stage_one` 路径按完全相同观测去重。

**（a）一阶段对照**：Python 左删失正态回归（Tobit MLE + 观测信息 SE）对 R `censReg` 0.5.40：246 个可比浓度，斜率最大绝对差 **1.35e-7**（ln 单位），SE 最大相对差 **3.0e-7**。
3 个浓度（19_3 CIP 的 0.078/0.156、19_3 Gen 的 2.5）在 t>0 全部删失，似然对斜率单调、**没有有限 MLE**：Python 标 `unbounded`；R `censReg` 返回任意的有限停点（−7.27、−5.88、−7.62），而正是这些任意值把已发表的 ψmin 锚在 −7.34 / −204.8。

**（b）二阶段对照**：引擎 OLS 用与论文相同的斜率表（drc 用全部有限斜率）对 23 个文件：

- 21/23 个文件四参数最大相对差 **≤1e-3**（多数 ≤1e-4；余下两个为 4.5e-4、2.8e-4 的 drc 收敛容差）；
- 2 个文件越出引擎参数盒：19_3 CX 的 drc zMIC=9.78e-5（< 下界 1e-4，差 2.3%）；19_3 Gen 的 drc ψmin=−204.8（< 下界 −20，ψmin 差 77.5%，其余参数 ≤12%）。两者都是弱识别实验（19_3 Gen 对应 fixture 排除行 9）。
- 若只用 Python 自己的 Tobit 斜率（剔除无有限 MLE 的 3 个浓度），19/23 个文件与 drc ≤1e-3；19_3 Spec、22_3 CIP 因剔除全删失浓度而偏离 26% / 6.9%——这是"剔除"与"用任意停点"的差别，不是数值错误。

**（c）已发表参数行**（表 S1/S2 的 20 个可识别行，fixture 见 `data/fixtures/foerster-2016-identifiable-parameter-references.json`）：

- 引擎点估计与发表值最大相对差：ψmax **0.79%**、ψmin **3.72%**、κ **0.39%**、zMIC **1.54%**（发表表只保留 2 位小数/3–4 位有效数字）；
- 20 行 × 4 参数的**点估计复现度**：引擎点估计与发表值最大相对差 ψmax 0.79%、ψmin 3.72%、κ 0.39%、zMIC 1.54%（发表值舍入），20 行 × 4 参数的发表值均落在引擎的 95% 轮廓区间、Bonferroni 与 Scheffé 同时区间内（100%）。**这是点估计复现度，不是区间覆盖率的独立验证**：区间围绕同一批数据/同一模型的拟合构造，发表值来自同一数据的重拟合且区间条件于模型、参数盒与权重，不能把它当作独立样本上的覆盖证据。

**（d）忽略删失的代价**（同一引擎、同一批文件，一阶段改用"截断在 100 CFU/mL 的 OLS"）：

| 参数 | 中位相对变化 | 最大相对变化 | 变化 >10% 的实验数（/23） |
| --- | ---: | ---: | ---: |
| ψmax | 0 | 22.3% | 6 |
| ψmin | 0 | **97.7%** | 10 |
| κ | 0 | **799%**（顶到 κ=8 上界） | 9 |
| zMIC | 0 | 38.3% | 4 |

- 10/23 个实验至少一个参数变化 >10%；5/23 个朴素拟合顶到边界（κ=8）。最严重的是 19_3 Gen（ψmin −1.08 vs −46.1、κ 8.0 vs 0.89）、22_3 Gen（κ 8.0 vs 1.17）、22_3 Spec、19_3 Spec、22_3 CIP、19_3 CIP。
- 另一半实验几乎不受影响（中位变化为 0），因为它们的浓度-时间网格在高于检出限处仍有信息。**是否受删失影响取决于高浓度组是否被截断**，不能用"整体看起来还行"掩盖。

**（e）诊断在真实数据上的表现**：

- `repeated_minimum`：14/23 个文件至少一组出现重复最小值（截断痕迹）；
- `curvature`：14/23 个文件至少一条轨迹的二次项 p<0.05（未校正，每条约 5% 假阳性；真实 time-kill 的滞后/双相使曲率比模拟更常见）；
- 一阶段残差 lag-1 中位 −0.17（负相关为主，与相邻时间点共享稀释/计数误差相符）；
- `variance_trend`：20/23 个文件的斜率 SE 随浓度上升，中位 Spearman ρ=0.755（把重复的 DOGK18_CIP 文件也算入时为 21/24、中位 0.775）。

### 4.7 速度

r02 夹具单方法 `analyze` 由 R05 的约 0.13 s 变为约 0.18–0.20 s（26 起点 vs 18，约 1.4×；`fit_two_stage` 全模型约 0.23 s/问题）。
新增的同时区间复用同一轮廓缓存，增加时间 <2%；`_heterogeneity` 的 REML 由单起点改为两起点，仍在噪声范围内。

## 五、被否决或未实施的方案（如实记录）

- **趋势经验贝叶斯（limma `trend=TRUE` 式先验方差）**：原型在 4 真值 × m∈{8,12,20} × 3 档浓度相关噪声（sd 0 / 0.45 / 0.70）× 40 重复上比较，趋势 EB 的覆盖与相对 RMSE 相对常数先验 EB 没有一致改善（trend_sd=0.7、m=12 时 0.481 vs 0.420，反而更差），故不进入引擎；只保留 `variance_trend` 诊断。
- **wild bootstrap 校准阈值**（Davidson & Flachaire 2008）：R05 已否决配对 BCa 与参数 bootstrap；wild bootstrap 可能改善小样本估计权重下的推断，但需要每数据集 B 次全模型 + 4 次受限拟合，本轮算力预算内无法给出足够重复数的证据，列为后续。
- **一阶段删失（Tobit）似然**：属新模型/新功能，不加入引擎；真实数据脚本用外部 Tobit 斜率 + `_analyze_groups` 走同一二阶段引擎，证明"接口已就绪"。（R07 已新增可选 Tobit 一阶段 `stage_one(..., censoring='tobit')`，默认 `ols` 路径不变；F 覆盖 0.841–0.897，仍低于 0.95，见 `docs/R07-optimization.md` §D5。）
- **`fitFDistUnequalDF1` 移植**：limma 4.0.1 的新算法，移植工作量大且不等 df 在本引擎中只出现在少数时间网格不等的真实数据；保持 `fitFDistRobustly` 语义并写明差异。
- **原始（未校正杠杆）HK 区间**：在固定权重下等于模型内 F 区间，不提供额外保护；继续以 mHK 作为灵敏度区间，但改名。
- **REML τ² 进权重**：R05 已否决（design 结构 RMSE 变差），本轮未改。

## 六、局限与后续

- F 参考对非线性回归与估计权重仍是近似；mHK 是灵敏度区间（保守），不是默认主区间；Scheffé/Bonferroni 同样是条件于模型、边界与权重的近似，且 m=40 的 tau 结构下 Scheffé 联合覆盖只有 0.9375。
- 检出限删失只能靠"重复最小值"提示，不能修正；真实分析应先做删失一阶段（如 Foerster 的 `censReg`/Tobit），否则 ψmin/κ 可能严重有偏。（R07 已新增可选 Tobit 一阶段 `censoring='tobit'`，见 `docs/R07-optimization.md` §D5。）
- 引擎参数盒仍有限：19_3 CX 的 zMIC（9.8e-5）与 19_3 Gen 的 ψmin（−204.8）仍越界；这两类弱识别实验应看边界标记与轮廓，而不是点估计。
- `variance_trend` 只报告、不改变权重；趋势 EB 原型未显示收益。
- 一阶段曲率/自相关诊断是逐轨迹、未校正的描述量，不构成失拟检验的替代（两阶段失拟检验仍需同浓度重复）。
- 一阶段 NLME（nlme/saemix/nlmixr2）、MCMC、交叉验证选模属于新模型/新功能，未做。
- `src/` 冻结项（JS 优化器、有限差分步长、χ² 阈值、Sobol 随机采样、覆盖率门禁）沿用 R05 记录，留待 6.2.2/7.0。

## 七、复现

```bash
# Python 测试（208 项）
python -m pytest validation/tests -q
# R06 模拟（21 600 数据集，8 进程约 40 分钟）
python validation/research_replication/r06_validation.py --replicates 60 --workers 8 --out <dir>
# 端到端一致性
python validation/research_replication/r06_validation.py --e2e 120 --out <dir>
# 优化器压力（240 问题，约 1 分钟）
python validation/research_replication/r06_optimizer_stress.py --problems 240 --workers 8 --out <dir>
# 真实数据：R 参考（需要 censReg、drc、jsonlite）
Rscript research-audit/check_foerster_censreg.R validation/datasets/foerster-2016-timekill-v1 <ext>
python validation/research_replication/r06_real_data.py \
    --r-slopes <ext>/foerster_stage1_slopes_r.csv --r-drc <ext>/foerster_drc_r.csv --out <dir>/real
# metafor 对照（需要 metafor、jsonlite）
Rscript research-audit/check_metafor_dl.R <ext>/metafor_parity.json
# R05 对照沿用（limma、numDeriv、drc）
ECOLAB_R_LIB=<Rlib> Rscript research-audit/check_limma_robust.R <cases.json> <out.json>
ECOLAB_R_LIB=<Rlib> Rscript research-audit/check_hc3.R <cases.json> <out.json>
ECOLAB_R_LIB=<Rlib> Rscript research-audit/check_drc_ll4.R <cases.json> <out.json>
```
