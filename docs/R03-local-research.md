# R03 本地两阶段研究界面

在项目根目录执行 `python -m pip install -r validation/requirements.txt`、`npm run build:web`、`python -m validation.local_research_server`。打开 http://127.0.0.1:4173/，点击两阶段 Regoes 研究。下载合成示例，选择 CSV 和四种方法之一，运行，查看第一阶段斜率、方差、权重、收缩系数、四参数、边界和轮廓网格；导出 JSON。更改输入会清除旧结果。Ctrl+C 关闭服务。

仅绑定 127.0.0.1；不上传外网、不保存输入。服务限制请求 512 KiB、CSV 2000 行，一次只执行一组分析。公开静态网页只提供界面说明，不具备 Python 计算服务。只允许未删失独立 log10 CFU 线性时间序列。网格一致性不等于全局最优或完整置信区间。F 参考为近似，不能用于现有删失似然模型。浏览器交互与 HTTP 接口按本手册独立验收。

## R03.1 增补（验证程序 1.1.0）

第五种方法 `adaptive-eb`（界面标签「经验贝叶斯收缩 WLS-F（R03.1）」）：第一阶段仍为每组 OLS 斜率与方差 `v_i = s_i²/Sxx_i`（`df_i = m_i − 2`）；第二阶段把 `v_i` 向**设计先验** `v0_i = ŝ²_pool / Sxx_i` 收缩，`ŝ²_pool` 为自由度加权合并残差方差。方差齐性下 `r_i = v_i/v0_i` 满足 `E[r_i]=1`、`Var(r_i)=2/df_i`，故以 `λ = clip(Σ(2/df_i) / Σ(r_i−1)², 0, 1)` 度量收缩强度，并按自由度逐组取 `λ_i = ν0/(df_i+ν0)`、`ν0 = d̄·λ/(1−λ)`，权重 `w_i = 1/√((1−λ_i)v_i + λ_i v0_i)`。当所有组时间网格相同且方差齐性时 `λ→1`，退化为等权（与 OLS 一致）；时间网格或噪声异质时保留设计信息。第一阶段输出新增 `sxx` 与 `residual_variance` 两个字段（加性变更，不改变已有字段）。

新增夹具：`validation/datasets/r03_synthetic_wide.csv`（21 组 × 12 点，0–2 h）与 `r03_synthetic_large.csv`（30 组 × 8 点，0–1.5 h），由 `validation/research_replication/make_r03_fixtures.py` 确定性生成。扩大样本的模拟验证见 `validation/research_replication/expanded_coverage.py` 与 `expanded_recovery.py`，方案与结果见 `docs/R03.1-upgrade.md`。

## R04 增补（验证程序 1.2.0）

- `adaptive-eb` 改为 limma 风格经验贝叶斯方差收缩（Smyth 2004）：`s_i² ~ s0² F(df_i, d0)`，`d0`、`s0²` 由 `log s_i²` 的 digamma/trigamma 矩估计，后验方差按 `Sxx_i` 缩放；输出新增 `prior_df`、`prior_variance`（`d0=∞` 时为 `null`，表示方差齐性下完全合并）。
- 引擎新增解析 Jacobian（`model_jac`）；`analyze` 输出新增 `profile_intervals`：每个参数的 95% 轮廓区间端点（有限样本 `F(1, n−4)` 阈值下的连通分量，二分细化到 5e-4 log 参数），含边界标记与端点 ΔNLL。界面摘要表显示区间与 EB 超参数。
- 说明：轮廓区间仍是条件近似（模型、边界、权重固定），不是全局证书；F 参考对非线性回归与估计权重仍为近似。详见 `docs/R04-optimization.md`。


## R05 增补（验证程序 1.3.0）

- `adaptive-eb` 升级为**守卫式稳健经验贝叶斯**：先按 limma `fitFDistRobustly`（Phipson et al. 2016）估计稳健超参数与逐组 `df2.shrunk`、`prob_outlier`；仅当至少一组 `prob_outlier ≥ 0.5` 时采用稳健结果，否则精确退化为 R04 的 Smyth (2004) 超参数。输出新增 `robust_eb`、`prior_df_group`、`outlier_probability`。
- 新增 `robust_profile_intervals`：用标量 HKSJ 因子 `q_HK = Σ e_i²/(1−h_ii)/Σ e_i²` 膨胀阈值（乘以 `max(1, q_HK)`），作为异方差/设定错误下的**灵敏度区间**，永不窄于 `profile_intervals`。参数级 HC3 因子、`hksj_factor` 与稳健标准误在 `inference` 中报告。
- 新增加性输出 `inference`（协方差、自然尺度标准误、相关矩阵、Jacobian 秩/条件数、KKT 违背量）、`diagnostics`（加权 R²、调整 R²、残差标准误、AIC/BIC、纯误差失拟检验、留一组影响诊断、有效样本量、权重比）、`heterogeneity`（Q、p、I²、τ² DL 与重标 REML）。
- 全模型起点改为 16 个 scrambled-Sobol 低差异点 + 中点；轮廓端点改为从估计值出发的延续法 + Brent 求根（保留 9 点网格输出）。公共入口 `fit_two_stage`、`profile_f_statistics` 供模拟脚本复用，消除生产/模拟漂移。
- 界面新增"推断与诊断"表、稳健区间行、稳健 EB 状态与按组先验自由度/离群概率列。测试新增 `validation/tests/test_r05_optimization.py`（23 项）；外部对照见 `research-audit/check_limma_robust.R`、`check_hc3.R`、`check_drc_ll4.R`。详见 `docs/R05-optimization.md`。
