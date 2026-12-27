# R03 本地两阶段研究界面

在项目根目录执行 `python -m pip install -r validation/requirements.txt`、`npm run build:web`、`python -m validation.local_research_server`。打开 http://127.0.0.1:4173/，点击两阶段 Regoes 研究。下载合成示例，选择 CSV 和五种方法之一，运行，查看第一阶段斜率、方差、权重、收缩系数、四参数、边界和轮廓网格；导出 JSON。更改输入会清除旧结果。Ctrl+C 关闭服务。

仅绑定 127.0.0.1；不上传外网、不保存输入。服务限制请求 512 KiB、CSV 2000 行，一次只执行一组分析。公开静态网页只提供界面说明，不具备 Python 计算服务。只允许未删失独立 log10 CFU 线性时间序列。网格一致性不等于全局最优或完整置信区间。F 参考为近似；R07 已提供可选 Tobit 一阶段（`censoring='tobit'`），其 F 覆盖率 0.841–0.897，仍低于名义 0.95（见 `docs/R07-optimization.md` §D5）。浏览器交互与 HTTP 接口按本手册独立验收。专项 Python 测试共 35 项（`test_coverage.py` 15、`test_profile_likelihood.py` 10、`test_two_stage_regoes.py` 10）。

## R03.1 增补（验证程序 1.1.0）

第五种方法 `adaptive-eb`（界面标签「经验贝叶斯收缩 WLS-F（R03.1）」）：第一阶段仍为每组 OLS 斜率与方差 `v_i = s_i²/Sxx_i`（`df_i = m_i − 2`）；第二阶段把 `v_i` 向**设计先验** `v0_i = ŝ²_pool / Sxx_i` 收缩，`ŝ²_pool` 为自由度加权合并残差方差。方差齐性下 `r_i = v_i/v0_i` 满足 `E[r_i]=1`、`Var(r_i)=2/df_i`，故以 `λ = clip(Σ(2/df_i) / Σ(r_i−1)², 0, 1)` 度量收缩强度，并按自由度逐组取 `λ_i = ν0/(df_i+ν0)`、`ν0 = d̄·λ/(1−λ)`，权重 `w_i = 1/√((1−λ_i)v_i + λ_i v0_i)`。当所有组时间网格相同且方差齐性时 `λ→1`，退化为等权（与 OLS 一致）；时间网格或噪声异质时保留设计信息。第一阶段输出新增 `sxx` 与 `residual_variance` 两个字段（加性变更，不改变已有字段）。

新增夹具：`validation/datasets/r03_synthetic_wide.csv`（21 组 × 12 点，0–2 h）与 `r03_synthetic_large.csv`（30 组 × 8 点，0–1.5 h），由 `validation/research_replication/make_r03_fixtures.py` 确定性生成。扩大样本的模拟验证见 `validation/research_replication/archive/expanded_coverage.py`（R07 归档）与 `expanded_recovery.py`，方案与结果见 `docs/archive/rounds/R03.1-upgrade.md`。

## R04 增补（验证程序 1.2.0）

- `adaptive-eb` 改为 limma 风格经验贝叶斯方差收缩（Smyth 2004）：`s_i² ~ s0² F(df_i, d0)`，`d0`、`s0²` 由 `log s_i²` 的 digamma/trigamma 矩估计，后验方差按 `Sxx_i` 缩放；输出新增 `prior_df`、`prior_variance`（`d0=∞` 时为 `null`，表示方差齐性下完全合并）。
- 引擎新增解析 Jacobian（`model_jac`）；`analyze` 输出新增 `profile_intervals`：每个参数的 95% 轮廓区间端点（有限样本 `F(1, n−4)` 阈值下的连通分量，二分细化到 5e-4 log 参数），含边界标记与端点 ΔNLL。界面摘要表显示区间与 EB 超参数。
- 说明：轮廓区间仍是条件近似（模型、边界、权重固定），不是全局证书；F 参考对非线性回归与估计权重仍为近似。详见 `docs/archive/rounds/R04-optimization.md`。


## R05 增补（验证程序 1.3.0）

- `adaptive-eb` 升级为**守卫式稳健经验贝叶斯**：先按 limma `fitFDistRobustly`（Phipson et al. 2016）估计稳健超参数与逐组 `df2.shrunk`、`prob_outlier`；仅当至少一组 `prob_outlier ≥ 0.5` 时采用稳健结果，否则精确退化为 R04 的 Smyth (2004) 超参数。输出新增 `robust_eb`、`prior_df_group`、`outlier_probability`。
- 新增 `robust_profile_intervals`：用标量 HKSJ 因子 `q_HK = Σ e_i²/(1−h_ii)/Σ e_i²` 膨胀阈值（乘以 `max(1, q_HK)`），作为异方差/设定错误下的**灵敏度区间**，永不窄于 `profile_intervals`。参数级 HC3 因子、`hksj_factor` 与稳健标准误在 `inference` 中报告。
- 新增加性输出 `inference`（协方差、自然尺度标准误、相关矩阵、Jacobian 秩/条件数、KKT 违背量）、`diagnostics`（加权 R²、调整 R²、残差标准误、AIC/BIC、纯误差失拟检验、留一组影响诊断、有效样本量、权重比）、`heterogeneity`（Q、p、I²、τ² DL 与重标 REML）。
- 全模型起点改为 16 个 scrambled-Sobol 低差异点 + 中点；轮廓端点改为从估计值出发的延续法 + Brent 求根（保留 9 点网格输出）。公共入口 `fit_two_stage`、`profile_f_statistics` 供模拟脚本复用，消除生产/模拟漂移。
- 界面新增"推断与诊断"表、稳健区间行、稳健 EB 状态与按组先验自由度/离群概率列。测试新增 `validation/tests/test_r05_optimization.py`（23 项）；外部对照见 `research-audit/check_limma_robust.R`、`check_hc3.R`、`check_drc_ll4.R`。详见 `docs/archive/rounds/R05-optimization.md`。

## R06 增补（验证程序 1.4.0）

- **代数（变量投影）起点**：`_algebraic_starts` 利用 Regoes 曲线在固定 `(κ, zMIC, ρ=−ψmin/ψmax)` 时对 `ψmax` 线性这一结构，用闭式最小二乘生成 8 个候选起点并并入 `_full_starts`（生产起点 18 → 26）。240 个随机问题（参考 = 47 Sobol + 代数起点）：>1% SSE 失败率 `prod_r05` 2.08% → `prod_r06` **0%**，>1e-6 4.17% → 0.83%；平均耗时 171 → 232 ms。`zMIC` 下界由 0.001 放宽到 0.0001 mg/L，覆盖头孢克肟/头孢曲松等低 zMIC 真实数据。
- **多重性校正区间**：`familywise_profile_intervals` 给出 Scheffé 同时区间（`4·F(4, n−4)`）与 Bonferroni 区间（`F(1, n−4; 0.9875)`），与 `profile_intervals` 共用同一轮廓缓存。
- **一阶段诊断**：`stage_one` 新增 `lag1_autocorrelation`、`durbin_watson`、`curvature_t/p`、`hc3_variance/hc3_ratio`、`repeated_minimum/minimum_count`；`analyze` 输出 `stage_one_diagnostics` 汇总；`diagnostics.variance_trend` 报告 `log s²` 对 `log c` 与 `|拟合斜率|` 的 Spearman 趋势。
- **修正**：`diagnostics.influence.flagged[].group` 填真实组名；AIC/BIC 计入权重对数项 `Σ log v_i` 且 `k=5`，新增 AICc 与 `log_likelihood`；DL τ² 分母改为回归形式 `Σ a_i(1−h_ii)`（metafor 5.2.1 对照 27 例最大相对差 6e-14，旧截距式公式最大偏低 29%）；`profile_f_statistics` 增加真值起点；`fit_f_dist_robustly` 非有限输入位置修正；零方差轨迹（如全部贴检出限）报可操作错误信息。
- **命名**：`hksj_factor` 实为带杠杆校正的 modified HK 因子（Röver et al. 2015），新增同值别名 `mhk_factor` 与说明；metafor `test="knha"` 的原始 HK 在固定权重下等于模型内 F 区间（R 对照 2e-16）。
- **真实数据**：`validation/datasets/foerster-2016-timekill-v1/`（23 个原始 time-kill 文件、2 056 观测、130 个左删失；来源 `sunnivas/PDfunction`，GPL-3.0）；`r06_real_data.py` 在 Foerster et al. (2016) 数据上验证：Python Tobit 斜率与 R `censReg` 246 组最大绝对差 1.3e-7；引擎 OLS 对 20 个已发表可识别参数行点估计最大相对差 3.7%（发表值舍入），发表值落在轮廓/同时区间内的点估计复现度为 100%（这是点估计复现度，不是区间覆盖率的独立验证）；忽略删失（截断在 100 CFU/mL）使 10/23 个实验至少一个参数变化 >10%（ψmin 最大 98%，κ 最大 8 倍）。
- **模拟**：`r06_validation.py` 9 种噪声/违规结构 × m∈{5,8,12,20,40} × 8 真值 × 60 重复 = 21 600 数据集，生产起点与默认种子；新增 AR(1)、检出限截断（lod）、斜率污染（contam）、方差趋势（trend）四种结构。详见 `docs/archive/rounds/R06-optimization.md`。

## R07 增补（验证程序 1.5.0）

- **参数盒越界提示**：当最优解贴参数盒边界时，`analyze` 结果新增条件性键 `box_constrained: {参数名: 'lower'|'upper'}`（自然尺度；无约束时不出现该键，默认 CLI 输出逐字节不变）；CLI stderr 与两阶段 UI 摘要表显示一行“估计值受参数盒限制，区间可能偏窄/偏宽”。
- **可选 Tobit 一阶段（非默认）**：`stage_one(..., censoring='tobit')` / `analyze(..., censoring='tobit')` / CLI `--censoring tobit` 对带删失标记（`censoring='left'` 或 Foerster 数据 `censored=1`）的轨迹用左删失正态（Tobit）似然估计斜率与方差；默认 `censoring='ols'` 路径逐位不变。全删失、无有限 MLE 的浓度组默认抛出可操作错误（可用 `on_unbounded='drop'` 剔除），不会静默拟合。真实数据对照与 lod 模拟结果见 `docs/R07-optimization.md`。
- **验证范围**：真实 time-kill 验证仅来自 Foerster et al. (2016)（淋病奈瑟菌，23 文件、9 药）；大肠杆菌 time-kill 的真实数据验证尚未完成，相关结论仅由模拟支持。
