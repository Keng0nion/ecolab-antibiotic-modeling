# R05：全代码复审与两阶段引擎强度优化（不新增功能）

> **R08 勘误（2026-12-25）**：本文件 §五 的覆盖率表由 `validation/research_replication/r05_validation.py` 的 `merge()` 计算，当时误用 `F(1, m−4)`（m 为时间点数）作为阈值自由度，而非 `F(1, n_groups−4)=F(1,17)`；m=5 时用了 `F(1,1)=161.45`（正确 `F(1,17)=4.4513`）。同时 `tau2_dl` 分母为截距式 `Σa−Σa²/Σa`，与生产 `_heterogeneity` 的回归式 `Σ a_i(1−h_ii)` 不一致。R08 已修正脚本（`_fcrit()`、`_dl_denominator()`），但未重跑 8,000 数据集；本文件历史表保留不改写，覆盖率结论请以 R06/R07 修正后的结果为准（`docs/R07-optimization.md` §B1、§D5）。R08 修正脚本重算结果见 `00-账本/R05-重算-2026-12-25.md`（只读台账，不在仓库）：adaptive-eb 整体 F 0.9499、mHK 0.9684、tau F 0.9267、联合 F 0.7925–0.8750；DL 分母修正后 tau2_dl 均值 0.006966→0.008452（+21.3%）。DL τ² 的现行口径见 `docs/archive/rounds/R06-optimization.md` 与 `validation/models/two_stage_regoes.py` 的 `_heterogeneity`。

日期：2026-12-20　·　验证程序 `1.2.0 → 1.3.0`　·　应用版本保持 `6.2.1`
范围：`validation/models/two_stage_regoes.py`（核心引擎）、`validation/tests/test_r05_optimization.py`、
`validation/research_replication/r05_validation.py`、`r05_optimizer_stress.py`、
`research-audit/check_limma_robust.R`、`check_hc3.R`、`check_drc_ll4.R`、两阶段界面与本文档。
不新增方法、不改 `METHODS`、不改教学核心与 6.2.1 冻结示例。

---

## 一、全代码复审：问题清单

复审覆盖 `src/`（教学核心、分析引擎、研究工作流、杀菌工作流、Worker、CLI、界面）、
`validation/`（独立验证程序、两阶段模块、研究复现脚本、测试）、`scripts/`（构建、审计、基准）
与 `docs/`。下表只列可核实的问题；"状态"说明本轮是否处理。

| # | 位置 | 问题（证据） | 严重度 | 状态 |
| --- | --- | --- | --- | --- |
| 1 | `validation/models/two_stage_regoes.py`（R04 `analyze`） | 全模型 4 个起点（中点 + 3 个均匀随机）。240 个随机问题的压力测试中，4 起点有 **7.5%** 停在次优局部解（SSE 相对差 >1e-6），**5.0%** 的 SSE 差 >1%；最优解多落在边界（κ=8、ψmin 下界、zMIC 上界）的退化问题上 | 高 | **已修**：16 个 Sobol 低差异起点（+ 中点） |
| 2 | 同上 | 无 KKT/一阶最优性检查；`least_squares.success` 不代表解满足投影梯度条件 | 中 | **已修**：`inference.kkt_violation` |
| 3 | 同上 | 轮廓区间在固定 9 点均匀网格上用 40 次二分求端点，网格可能离估计值很远；无单调性/多谷检查 | 中 | **已修**：从估计值出发的延续法（几何扩步）+ Brent 求根，网格保留兼容输出 |
| 4 | 同上 | `adaptive-eb` 用非稳健 `fitFDist`（Smyth 2004）；一个方差离群组会被过度收缩到先验，权重被高估 | 中高 | **已修**：limma 稳健超参数 `fitFDistRobustly`（Phipson et al. 2016），带"无离群则退化为 R04"守卫 |
| 5 | 同上 | 区间只有模型内 F 参考；权重估计误差、残差异方差或组间额外变异下覆盖率不足（R03.4：`WLS_estimated` 在 m=5 仅 0.86） | 中高 | **已修**：HKSJ 标量膨胀的 `robust_profile_intervals`（灵敏度区间，永不更窄）+ HC3 因子诊断 |
| 6 | 同上 | 无协方差/标准误/相关矩阵、无 Jacobian 条件数、无失拟检验、无影响诊断、无异质性统计量 | 中 | **已修**：`inference`、`diagnostics`、`heterogeneity`（加性字段） |
| 7 | `validation/research_replication/recovery.py`、`expanded_coverage_v2–v5.py`（R07 已把 v1–v4 归档到 `validation/research_replication/archive/`，v5 留在上一级；见 `docs/R07-optimization.md` §A4） | 模拟脚本自行复制 `model_jac`/`predict` 与受限拟合逻辑（v5 仅权重共享），与生产 `analyze` 存在漂移风险 | 中 | **已修（新研究）**：引擎导出 `fit_two_stage`/`profile_f_statistics`，`r05_validation.py` 全部调用生产函数；旧脚本保留用于历史复现 |
| 8 | `src/analysis/optimizers.js` `optimizeBounded` | 仅 DE + Nelder–Mead 无导数优化；研究预设每个拟合 1 400–2 800 次评价；`small` 预设 160 次预算直接 `FIT_NOT_CONVERGED`；`precision` 预设 9.3 s（8 曲线） | 高（冻结） | 记录，未改：改动会改变 6.2.1 科学哈希与黄金示例；建议下一应用版本改用带解析/数值 Jacobian 的箱约束 Gauss–Newton / LM（Moré 1978；Branch et al. 1999） |
| 9 | `src/analysis/identifiability.js` `numericalJacobian` | 固定相对步长 `1e-4 × 参数界宽`（第 99、125 行）；协方差为"未标度局部几何"（第 492 行），无噪声标度 SE | 中（冻结） | 记录，未改：建议步长按 eps^(1/3) 标度并做中心差分；本引擎已用解析 Jacobian 与 `s²(J'J)⁻¹` |
| 10 | `src/analysis/research-workflow.js` 第 568 行 | 轮廓阈值硬编码为渐近 `0.5·χ²₁(0.95)=1.9207`，与 Python 引擎的有限样本 F 参考不一致（n=352 时差异很小） | 低（冻结） | 记录，未改 |
| 11 | `src/analysis/sensitivity-sobol.js` | Sobol–Jansen 用独立随机采样，非低差异序列；同 n 下估计方差更大 | 低（冻结） | 记录，未改：可用 scrambled Sobol / LHS（Saltelli et al. 2010） |
| 12 | `src/analysis/kill-workflow.js` `profileLikelihood`/`bootstrapIntervals` | 每个轮廓点与每次 bootstrap 重拟合都用 DE+NM（约 2 600–7 600 次评价/拟合），6 参数 × ~30 点轮廓 + 100 次 bootstrap 成本高 | 中（冻结） | 记录，未改：同 #8 |
| 13 | `src/analysis/likelihood.js`、`random.js` | Cephes 对数空间正态尾概率、xoshiro128**+SplitMix32 确定性子流：复审未发现数值或可复现性问题 | — | 无需改动 |
| 14 | `docs/coverage-report.md`、`.github/workflows` | 覆盖率门禁为 report-only，未在 CI 拦截；未把未加载文件计为 0% | 低 | 记录，未改（工程治理项） |
| 15 | `validation/models/curve_meta.py` | 曲线级合并已有 DL/REML/HKSJ；两阶段回归此前没有对应的小样本/异方差校正 | — | 本轮在 #5 中补齐并统一术语 |
| 16 | `docs/archive/rounds/R04-optimization.md` 第 63 行 | 正文仍含 `claims-ledger` 检查的两个历史数字字面量，交付的 R03.3 源码树 `npm test` 因此有 **1 项失败**（`quoting a superseded number...`；基线 `checkDocs` 返回 3 条告警） | 中（交付回归） | **已修**：改写为不含字面量的描述，`claims-ledger.test.js` 7/7 通过 |

> 说明：`src/` 下的教学核心、分析引擎 2.2.0 与 `data/examples/ecolab-stage6-research-6.2.1.*` 是 6.2.1 的冻结契约，
> 改动会破坏逐字节复现与回放（`docs/data-license-note.md`）。因此本轮对 `src/` 只改两阶段研究界面
> （`src/app/research/two-stage-ui.js`、`scripts/static/two-stage.html`），科学核心不动。

## 二、文献与开源工具依据

- **经验贝叶斯方差收缩**：Smyth GK (2004) *Stat. Appl. Genet. Mol. Biol.* 3(1):Article 3（limma `squeezeVar`/`fitFDist`）；
  Phipson B, Lee S, Majewski IJ, Alexander WS, Smyth GK (2016) *Ann. Appl. Stat.* 10(2):946–963（稳健超参数 `fitFDistRobustly`）；
  Ritchie ME et al. (2015) *Nucleic Acids Res.* 43(7):e47（limma）。
  本轮以 R 4.6.2 + limma 4.0.1 为参照实现，7 组夹具逐项对照（见 §四）。
- **小样本稳健推断 / 异方差**：White H (1980) *Econometrica* 48:817–838；MacKinnon JG & White H (1985) *J. Econometrics* 29:305–325（HC3）；
  Long JS & Ervin LH (2000) *Am. Stat.* 54:217–224；Hartung J & Knapp G (2001) *Stat. Med.* 20:3875–3889；
  Knapp G & Hartung J (2003) *Stat. Med.* 22:2693–2710；IntHout J, Ioannidis JPA, Borm GF (2014) *BMC Med. Res. Methodol.* 14:25；
  Röver C, Knapp G, Friede T (2015) *BMC Med. Res. Methodol.* 15:99；Viechtbauer W (2005) *J. Educ. Behav. Stat.* 30:261–293（REML）；
  Viechtbauer W (2010) *J. Stat. Softw.* 36(3):1–48（metafor）；Langan D et al. (2019) *Res. Synth. Methods* 10:83–98。
  参数级 HC3 因子与标量 HKSJ 因子与 R `numDeriv` 独立计算逐项一致（≤3.5e-9 相对差）。
- **非线性回归诊断与参考实现**：Bates DM & Watts DG (1988) *Nonlinear Regression Analysis and Its Applications*；
  Ritz C, Baty F, Streibig JC, Gerhard D (2015) *PLoS ONE* 10(12):e0146021（drc）；Baty F et al. (2015) *J. Stat. Softw.* 66(5)（nlstools）；
  Greenwell BM & Schubert Kabban CM (2016) *R J.* 8(1)（investr）。Regoes 四参数族与 drc `LL.4` 等价（参数映射
  `upper=ψmax, lower=ψmin, slope=κ, ED50=zMIC·(ψmax/(-ψmin))^{1/κ}`），三组夹具 9 个拟合最大相对差 ≤3.3e-5。
- **轮廓似然**：Venzon DJ & Moolgavkar SH (1988) *Appl. Stat.* 37:87–94；Meeker WQ & Escobar LA (1995) *Am. Stat.* 49:48–53；
  Raue A et al. (2009) *Bioinformatics* 25:1923–1929。延续法 + Brent 求根与 R `profile.nls` 一致（OLS 端点 ≤2.4e-4，沿用 R04 测试）。
- **优化**：Moré JJ (1978) *The Levenberg–Marquardt algorithm: implementation and theory*, LNM 630:105–116；
  Branch MA, Coleman TF, Li Y (1999) *SIAM J. Sci. Comput.* 21:1–23；Virtanen P et al. (2020) *Nat. Methods* 17:261–272（SciPy `least_squares`）。
- **Bootstrap（本轮测试后否决）**：Efron B (1987) *JASA* 82:171–185（BCa）；DiCiccio TJ & Efron B (1996) *Stat. Sci.* 11:189–228。
  原型验证显示 n=5–21 时配对 bootstrap BCa 与参数 bootstrap 校准阈值均**不足名义覆盖**（§六），故不进入引擎。
- **时间-杀菌 / 药效模型**：Regoes RR et al. (2004) *Antimicrob. Agents Chemother.* 48:3670–3676；
  Foerster S et al. (2016) *BMC Microbiol.* 16:208（doi:10.1186/s12866-016-0838-9）。
- **两阶段 vs 一阶段**：Damesa TM, Möhring J, Worku M, Piepho HP (2017) *Crop Sci.* 57:2435–2447；
  Lindstrom MJ & Bates DM (1990) *JASA* 85:1120–1129；Pinheiro JC & Bates DM (2000) *Mixed-Effects Models in S and S-PLUS*。
  一阶段 NLME（nlme / saemix / nlmixr2）是层级数据的金标准，但会引入新模型与随机效应结构，属于新功能，本轮不做；
  两阶段引擎通过稳健 EB、HKSJ 与影响诊断把"在给定两阶段框架内能做到的推断强度"补到上限。

## 三、实施内容

1. **稳健经验贝叶斯（守卫式）**：`fit_f_dist_robustly(var, df1)` 移植 limma `fitFDistRobustly`（winsorized log-F 矩、
   128 节点 Gauss–Legendre 求积、F 分位数变换处理不等 df、离群组 `df2.shrunk` 收缩、`prob_outlier`）。
   `_adaptive_eb_full(groups, robust=True)` 同时计算非稳健与稳健超参数：**仅当至少一组 `prob_outlier ≥ 0.5` 时采用稳健结果**，
   否则精确退化为 R04 的 Smyth 超参数（r02 夹具上 `prior_df=12.416`、`shrinkage=0.805` 与 R04 完全一致）。输出新增
   `robust_eb`、`prior_df_group`、`outlier_probability`。
2. **HKSJ 稳健区间与 HC3 诊断**：`_robust_factors` 计算参数级 HC3 因子 `q_j` 与标量 HKSJ 因子
   `q_HK = Σ e_i²/(1-h_ii)/Σ e_i²`。`analyze` 输出 `robust_profile_intervals`（阈值乘以 `max(1,q_HK)`，永不窄于 F 区间；
   灵敏度分析）与 `inference.hc3_factors`、`inference.hksj_factor`、`robust_standard_errors`。
   HC3 仅作诊断：杠杆接近 1 的离群组会使 `q_j` 发散（模拟中 OLS 单离群组 `q_j≈7×10⁸`），不适合直接做区间阈值。
3. **推断与诊断输出（加性）**：
   - `inference`：`covariance`（log 参数空间 `s²(J'J)⁻¹`）、`standard_errors`（自然尺度，delta 法 `|θ|·SE(log θ)`）、
     `correlations`/`correlation_matrix`、`jacobian_rank`、`jacobian_condition_number`（列归一化 J 的奇异值比，尺度无关）、
     `kkt_violation`（投影梯度违背量）。
   - `diagnostics`：加权 `r_squared`、`adjusted_r_squared`、`residual_standard_error`、`aic`、`bic`；
     `lack_of_fit`（同浓度重复时的纯误差 F 检验；无重复时如实 `not_assessable`）；
     `influence`（逐组留一重拟合：最大 Cook 距离、最大 |DFBETAS|、被标记组、留一参数范围）；
     `effective_sample_size`（Kish）、`weight_ratio`。
   - `heterogeneity`：`q_statistic`（= 加权 SSE）、`p_value`（χ² 近似）、`i_squared`、`tau2_dl`、
     `tau2_reml`（按残差尺度重标后的 REML，1D 有界优化，重拟合 θ）。
4. **全局优化**：全模型起点改为 16 个 scrambled-Sobol 低差异点 + 中点（确定性，`seed` 派生）；保留 `max_restart`
   轮廓不一致重启；新增 `fit_two_stage` 公共入口（`analyze` 与模拟共用）。
5. **轮廓区间**：保留 9 点网格输出与 `grid_compatible`；端点改为从估计值出发的延续法（初始步长 `max(0.5·SE_log, 0.01)`，
   几何扩步 ×1.6 至越界或触界），再用 Brent 求根（`xtol=1e-6`）细化；同一缓存同时服务 F 阈值与 HKSJ 阈值。
6. **界面**：`two-stage.html` / `two-stage-ui.js` 增加"推断与诊断"表、稳健区间行、稳健 EB 触发状态、
   按组先验自由度与离群概率列；方法标签更新为"稳健经验贝叶斯收缩 WLS-F（R05）"。
7. **验证脚本与外部对照**：新增 `r05_validation.py`（生产对齐模拟，8 000 数据集）、`r05_optimizer_stress.py`
   （240 个随机问题 × 4 种起点设计）、三个 R 对照脚本；新增 `test_r05_optimization.py`（23 项）。

## 四、外部对照与兼容性

| 对照 | 对象 | 指标 | 结果 |
| --- | --- | --- | --- |
| limma 4.0.1 `fitFDistRobustly`/`squeezeVar(robust=TRUE)` | r02 / r03_wide / r03_large + 6 组合成方差（含离群、不等 df、极端离群） | `scale`、`df2`、`df2.shrunk`、`var.post` | 最大相对差 7.2e-8（3 组夹具 0–7.2e-8；4 组合成 0–1.1e-11；见 `research-audit/check_limma_robust.R` 与 7 组对照） |
| R `numDeriv::jacobian` + 手工 HC3/HKSJ | r02/r03_wide/r03_large × OLS/WLS/adaptive-eb 共 9 组 | `q_j`、`q_HK`、`SE(log θ)` | 最大相对差 3.5e-9 / 8.2e-11 / 1.0e-9 |
| drc 4.0.0 `LL.4`（权重为残差 SD，传 `1/w`） | 同上 9 组 | 四参数点估计 | 最大相对差 3.3e-5（OLS ≤8.6e-6） |
| R `nls(port)` / `profile.nls`（沿用 R04） | r02、r03_wide | 点估计 / OLS 轮廓端点 | ≤6.4e-8 / ≤2.4e-4（既有测试通过） |
| 6.2.1/R04 兼容性 | r02 夹具五方法 | OLS/WLS/fixed/adaptive 参数、`adaptive-eb` 超参数 | 与 R04 一致（`prior_df=12.41636`、`shrinkage=0.8054`；OLS/WLS/fixed/adaptive 参数不变） |

## 五、R05 生产对齐模拟

**设计**（`validation/research_replication/r05_validation.py`，种子 20261226）：8 个真值 × m∈{5,8,12,20,40} × 5 种噪声结构 × 40 重复 = **8,000 个数据集**、160,000 条参数记录；5 种方法（OLS、WLS、adaptive、adaptive-eb（R05 守卫式稳健 EB）、eb-r04（R04 非稳健 EB，对照））。
每个数据集先生成原始 log10 CFU 轨迹，再经生产 `stage_one` 汇总；权重、超参数、全模型拟合、4 个真值处受限拟合、HC3/HKSJ 因子全部调用引擎函数（`weights`/`_adaptive_eb_full`/`fit_two_stage`/`profile_f_statistics`/`_hc3_factors`/`_hksj_factor`），**不再复制拟合代码**。
覆盖率按与 `analyze` 相同的阈值比较计算：`F_j ≤ c_j·F(1,n−4)`，`c_j=1` 为 `profile_F`，`c_j=max(1, q_HK)` 为 `profile_F_hksj`。

**按噪声结构汇总（对 m 取平均）**

| 噪声结构 | 方法 | F 覆盖率（均值） | HKSJ 覆盖率（均值） | HKSJ 宽度因子 | 平均 RMSE | 边界比例 | 稳健 EB 触发率 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| design | OLS | 0.9681 | 0.9806 | 1.117 | 2.048 | 0.052 | 0.000 |
| design | WLS | 0.9606 | 0.9761 | 1.131 | 1.693 | 0.033 | 0.000 |
| design | adaptive | 0.9816 | 0.9892 | 1.102 | 1.945 | 0.041 | 0.000 |
| design | adaptive-eb | 0.9717 | 0.9823 | 1.111 | 1.851 | 0.035 | 0.096 |
| design | eb-r04 | 0.9717 | 0.9823 | 1.111 | 1.849 | 0.035 | 0.000 |
| hetero | OLS | 0.9673 | 0.9820 | 1.120 | 1.998 | 0.053 | 0.000 |
| hetero | WLS | 0.9605 | 0.9739 | 1.147 | 1.468 | 0.023 | 0.000 |
| hetero | adaptive | 0.9811 | 0.9897 | 1.103 | 1.650 | 0.034 | 0.000 |
| hetero | adaptive-eb | 0.9703 | 0.9828 | 1.116 | 1.497 | 0.026 | 0.046 |
| hetero | eb-r04 | 0.9703 | 0.9828 | 1.116 | 1.493 | 0.025 | 0.000 |
| hetero+ | OLS | 0.9655 | 0.9845 | 1.158 | 2.544 | 0.081 | 0.000 |
| hetero+ | WLS | 0.9586 | 0.9731 | 1.127 | 1.455 | 0.023 | 0.000 |
| hetero+ | adaptive | 0.9853 | 0.9914 | 1.093 | 1.654 | 0.032 | 0.000 |
| hetero+ | adaptive-eb | 0.9727 | 0.9823 | 1.109 | 1.556 | 0.026 | 0.026 |
| hetero+ | eb-r04 | 0.9727 | 0.9823 | 1.109 | 1.559 | 0.026 | 0.000 |
| outlier | OLS | 0.9527 | 0.9788 | 20.266 | 4.238 | 0.215 | 0.000 |
| outlier | WLS | 0.9627 | 0.9773 | 1.129 | 1.613 | 0.029 | 0.000 |
| outlier | adaptive | 0.9847 | 0.9912 | 1.099 | 2.186 | 0.060 | 0.000 |
| outlier | adaptive-eb | 0.9725 | 0.9842 | 1.115 | 1.709 | 0.033 | 0.581 |
| outlier | eb-r04 | 0.9711 | 0.9839 | 1.116 | 1.692 | 0.031 | 0.000 |
| tau | OLS | 0.9658 | 0.9825 | 1.142 | 2.629 | 0.077 | 0.000 |
| tau | WLS | 0.9244 | 0.9533 | 1.155 | 1.939 | 0.044 | 0.000 |
| tau | adaptive | 0.9725 | 0.9845 | 1.112 | 1.974 | 0.049 | 0.000 |
| tau | adaptive-eb | 0.9500 | 0.9684 | 1.131 | 1.954 | 0.044 | 0.031 |
| tau | eb-r04 | 0.9500 | 0.9684 | 1.133 | 1.942 | 0.045 | 0.000 |

**关键单元（adaptive-eb，除非另注）**

| 单元 | F 覆盖率 | HKSJ 覆盖率 | HKSJ 宽度因子 |
| --- | ---: | ---: | ---: |
| design m=40 adaptive-eb | 0.9406 | 0.9617 | 1.111 |
| hetero+ m=12 adaptive-eb | 0.9656 | 0.9805 | 1.113 |
| outlier m=12 adaptive-eb | 0.9656 | 0.9805 | 1.112 |
| outlier m=40 adaptive-eb | 0.9430 | 0.9625 | 1.118 |
| tau m=12 adaptive-eb | 0.9484 | 0.9695 | 1.134 |
| tau m=20 adaptive-eb | 0.9297 | 0.9516 | 1.135 |
| tau m=40 adaptive-eb | 0.8898 | 0.9359 | 1.137 |
| tau m=40 WLS | 0.8688 | 0.9234 | 1.143 |
| tau m=40 adaptive | 0.9305 | 0.9570 | 1.120 |
| outlier m=40 WLS | 0.9336 | 0.9586 | 1.122 |
| outlier m=40 adaptive | 0.9680 | 0.9789 | 1.093 |

**结论**

1. **模型内 F 区间在正确设定与异方差噪声下表现良好**：`adaptive-eb` 的 F 覆盖率在 design / hetero / hetero+ 三种结构上平均 **0.972 / 0.970 / 0.973**（25 个单元中 20 个 ≥0.95；最低 design m=40 为 0.9406，在 1280 条记录的蒙特卡洛误差内，且 HKSJ 把它抬到 0.9617）。
2. **HKSJ 灵敏度区间补上了“未建模的组间异质性”这一缺口**：在 `tau` 结构（真值斜率叠加 N(0, 0.04) 组级扰动，m 越大一阶段方差越小、异质性相对越强）下，F 覆盖率随 m 单调下降：**0.948（m=12）→ 0.930（m=20）→ 0.890（m=40）**；HKSJ 区间把同一批拟合抬到 **0.970 / 0.952 / 0.936**，宽度仅增大约 11%–14%（`width_factor_hksj` 1.13–1.14）。`outlier` 结构下 `adaptive-eb` 的 F 覆盖率为 0.966（m=12）→ 0.943（m=40），HKSJ 为 0.980 → 0.963。
3. **稳健 EB 是零代价的安全守卫，而不是本设定下的精度提升器**：守卫在 ×20 方差离群数据集中触发 58%，在干净数据集中触发 2.6%–10%（m=40、df=38 时 χ² 抽样波动偶尔越过 `prob_outlier ≥ 0.5`）。触发后逐组先验自由度下降（离群组 `df2.shrunk` 明显变小、权重降到接近 WLS），但在本模拟的 RMSE 上与 R04 非稳健 EB 差异 <0.5%（r02 夹具上两者完全一致）。它的价值在于与 limma 推荐路径一致、在温和离群（非稳健 EB 会过度收缩）时提供保护，且无离群时精确退化为 R04。
4. **REML τ² 仅作诊断，不进权重**：`heterogeneity.tau2_reml` 在 tau/outlier 结构为正、design 结构接近 0；另行试验过“按 1/(v*+τ²_reml) 重拟合并重算区间”，tau 结构覆盖率仅 0.90→0.93（需再叠加 HKSJ 才到 0.95），而 design 结构的相对 RMSE 均值反而变差（1.34→1.64），故未采用。
5. **OLS/WLS 的局限如实保留**：WLS 的 F 覆盖率 0.869–1.000（10/25 单元 ≥0.95），HKSJ 后 0.923–1.000；OLS 在 `outlier` 结构下 F 0.912–1.000，HKSJ 虽达 0.955–1.000，但单个高杠杆离群组使 `q_HK` 可达数百倍（m=40 时宽度因子平均 64×）——HKSJ 区间面向方差收缩方法（`adaptive-eb`/`adaptive`/`WLS`），OLS 下应视为“数据存在灾难性离群/杠杆点”的信号而非可用区间。参数级 HC3 因子在 OLS 离群时同样发散（`q_j≈10⁶–10⁸`），因此只放在 `inference` 中作诊断。
6. **推荐用法**：常规报告用 `profile_intervals`（F 参考）；怀疑存在未建模的组间异质性、批间差异或权重设定错误时，同时报告 `robust_profile_intervals`（HKSJ 灵敏度）与 `heterogeneity`/`diagnostics`。

## 六、被否决的方案：bootstrap 区间与 bootstrap 校准阈值

在进入引擎前，用原型（6 真值 × m∈{5,12} × 3 噪声结构 × 20 重复 = 720 个数据集、3 种方法、B=99）检验了两种
数据驱动区间方案：

- **配对 bootstrap BCa**（重抽浓度组，Efron 1987）：覆盖率 0.86–0.93（m=5 与 m=12 均低于 0.95），
  相对宽度为 |估计| 的 1.06–1.76 倍——小样本 + 估计权重下偏差与加速度项不稳定。
- **参数 bootstrap 校准阈值**（在拟合值 θ̂ 处模拟并重估权重，取 F* 的 95% 分位）：对 `adaptive-eb` 反而**更窄**
  （阈值 ≈0.65–0.82×F 临界值），样本外覆盖降到 0.85–0.93；对 `WLS` 阈值≈0.98×F，覆盖率仍 0.82–0.89。
  原因是 θ̂≠θ 的抽样不确定性未进入校准分布，小样本下重抽样分布偏轻尾。

结论：两者都不满足名义覆盖，**不进入引擎**；主推断保持有限样本 F 轮廓区间，稳健性由 HKSJ 灵敏度区间与 HC3 诊断承担。
脚本与原始结果保留在 `work/`（`proto_boot.py`、`proto_boot_rows.pkl`）。

## 七、优化器全局可靠性压力测试

`r05_optimizer_stress.py`：240 个随机问题（真值在对数参数盒内 90% 区间均匀抽取，OLS，噪声 ∈{1%,3%,8%}），
参考最优解取 32 个 scrambled-Sobol 起点中的最好值，比较 4 种起点设计（相对 SSE 差 > 阈值 记为未达全局）：

| 起点设计 | >1e-6 | >1e-4 | >1% | 最大相对差 | 平均耗时/问题 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `rand4`（R04：中点 + 3 均匀随机） | 7.5% | 7.1% | 5.0% | 0.226 | 19.8 ms |
| `sobol8` | 5.4% | 4.6% | 2.9% | 0.226 | 40.1 ms |
| **`sobol16`（R05 默认）** | **3.3%** | **2.9%** | **1.7%** | 0.168 | 80.2 ms |
| `sobol32` | 1.3% | 0.8% | 0.4% | 0.036 | 166.5 ms |

未达全局的问题集中在最优点落在参数边界（κ=8、ψmin 下界、zMIC 上界）的退化情形；在 `analyze` 中这些情形会触发
边界标记、轮廓不一致重启或 `NOT_ASSESSED`，不会被当作正常拟合。`sobol16` 以约 4 倍单次全模型耗时把 >1% 失败率
从 5.0% 降到 1.7%；若需要离线最高可靠性可用 `fit_two_stage(..., n_starts=32)`。

## 八、速度与兼容性

- `analyze` 单方法在 r02 夹具上约 **0.19–0.22 s**（R04 约 0.20–0.24 s；含 16 起点、完整轮廓+HKSJ 区间、留一影响诊断与 REML 异质性）。
  轮廓/诊断全部复用缓存；相比 R04 未增加数量级开销。
- 既有 160 项 Python 测试全部通过；新增 23 项 R05 测试（合计 183 项，32.7 s）。Node 全量 **988 通过 / 0 失败**（修正交付包 `docs/archive/rounds/R04-optimization.md` 既有的 claims-ledger 字面量告警后重跑；见 §一 #16）。`METHODS`、输出既有键、`profiles`/`grid_compatible` 语义不变。（以上为 R05 当时测试口径；当前基线见 `validation/README.md` 与 `docs/archive/rounds/R08-optimization.md`。）
- 界面导出的 JSON 为加性字段；`local_research_server.py` 无需改动。

## 九、局限与后续

- F 参考对非线性回归与估计权重仍是近似；HKSJ 区间是**灵敏度分析**（保守，r02 上宽度 ×1.1 左右），不是替代主推断的默认区间。
- REML τ² 采用"按残差尺度重标 + 固定尺度"的近似，用于诊断；未把 τ² 放进权重（原型显示会把 m=5 的 RMSE 从 0.18 抬到 0.65）。
- 失拟检验需要同浓度重复组；多数两阶段设计每个浓度只有一条轨迹，此时如实报告 `not_assessable`。
- 影响诊断的 Cook 距离基于线性化近似，留一重拟合本身是精确的；被标记组应结合 `leave_one_out_ranges` 阅读。
- 未做：一阶段 NLME（nlme/saemix/nlmixr2）、MCMC 后验、cross-validation 选模型——属于新模型/新功能，超出"不新增功能"约束。
- `src/` 冻结项的优化（#8–#12）留待下一应用版本（建议 6.2.2/7.0，同步重生成示例与哈希）。
