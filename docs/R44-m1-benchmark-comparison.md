# R44 M1：同数据基准对比（外部工具 / 独立实现）

日期：2026-12-27（JST）　·　分支：`r623-m1`　·　基线：`origin/main @ f3723915c5b533607cbf8c1edfed5564bd24f5d2`（应用 `6.2.2`，未改版本常量）
范围：只新增对比脚本（`research-audit/m1_*`）、本报告与 `docs/INDEX.md` 计数同步；不改 `src/`、`data/`、`paper/`、`schemas/`、`index.html`、版本常量或既有测试。

> **外置卷离线说明**：2026-12-27 18:41 JST 外置卷「ボリューム」因 USB 集线器硬件断开而离线（与 R38/R45 记录同一次事件）。本轮在内部盘 `~/.capy/work/r44/` 完成，证据暂存 `~/.capy/work/r44/evidence/m1/` 并复制到 Captain handoff；卷恢复后复制到 `/Volumes/ボリューム/github任务/ecolab-optimization/r623/evidence/r6.2.3/m1/`。两个 Python venv 也建在内部盘（未全局安装）。

---

## 一、结论摘要

| 对比 | 数据 / 输入 | 参数化与边界 | 分类 | 结果 | 失败 / 限制 |
| --- | --- | --- | --- | --- | --- |
| Stage-one Tobit：EcoLab `tobit_slope` vs 独立 SciPy 实现 | Foerster 2016，257 个浓度组（254 有限斜率 + 3 全删失） | 同一 Tobit 似然（左删失 `ln 100`）、同一预处理；EcoLab 与独立 SciPy 使用同一优化器边界 | **数值基准**（实现交叉核对；共享模型假设，不是独立验证） | 254 组斜率最大绝对差 `6.9e-9` log10 CFU/mL/h，SE 最大相对差 `4.8e-8`；状态：219 OLS + 35 tobit + 3 unbounded（EcoLab 为 219 + 34 + 1 `tobit_maxiter` + 3 unbounded） | 3 个全删失组无有限 MLE，双方均标 `unbounded` |
| Stage-one Tobit：EcoLab vs R `censReg` 0.5.40 | 同上 | 同一 Tobit 模型与参数化；R `censReg` 无约束，EcoLab 有优化器边界 | **数值基准（254 个内点组）+ 失败模式对比（3 个 unbounded 组）** | 254 组斜率最大绝对差 `5.4e-8` log10，SE 最大相对差 `1.3e-7`；R 重跑与仓库存表 `stage1-slopes-r.csv` 逐值一致（差 `0`） | R 对 3 个 unbounded 组返回有限任意值（`-7.62`、`-9.62`、`-9.15` ln/h，SE=NA）；另有 8 个高度删失组 R 返回 SE=NA 而 EcoLab/独立 SciPy 返回有限 SE；斜率仍一致 |
| Stage-two Regoes OLS/WLS：EcoLab vs 独立 SciPy 实现 | 同一 canonical stage-one CSV（SHA-256 `4b305580…`），23 文件 × OLS/WLS = 46 格 | 同一 `z=(ln psiMax, ln|psiMin|, ln kappa, ln zMIC)`、同一边界 `L/H`、同一 OLS/WLS 权重、同一 profile-F 阈值 | **数值基准**（实现交叉核对；共享模型/参数化/边界/阈值，不是独立验证） | 45/46 格可比：参数最大相对差 `6.2e-6`，SSE 最大相对差 `2.3e-11`，区间端点最大相对差 `2.5e-7` | EcoLab 在 `19_3_2015_WT_Spec.txt` WLS 返回 `NOT_ASSESSED`（2 个 profile 网格点失败），但点估计与 SciPy 一致（SSE `0.6534970627323` vs `0.6534970627322`）；独立 SciPy 返回 `OK` |
| Stage-two Regoes：EcoLab vs R `stats::nls`（port） | 同上 | 同一参数化/边界/权重（R `nls` 的 `weights=1/se^2` 对应 WLS 目标） | **数值基准**（外部工具；共享模型/目标，不是独立验证） | 44/46 格可比：参数最大相对差 `5.7e-6`，SSE 最大相对差 `1.5e-11`；区间中位相对差 `1e-5` 至 `1.5e-4`，最大 `3.4%`（psiMin high）与 `4.8%`（zMIC high） | R `nls` 在 `22_3_2015_WT_Gen.txt` WLS 无收敛起点（`NOT_ASSESSED`）；`19_3_2015_WT_Spec.txt` WLS 收敛到边界局部最优（SSE `75026.8` vs `0.6535`）；`22_3_2015_WT_Spec.txt` OLS 的 `profile.nls` zMIC 下界 `0.0317` vs `2.3088`（`71.9×`） |
| Stage-two Regoes：EcoLab vs pyPESTO 0.8.0 | 同上 | 同一参数化/边界；目标为 Gaussian profile NLL（SSE 的单调变换，同最优）；profile 阈值设为同一 F 阈值 | **数值基准**（外部优化/剖面工具；目标函数由本轮编写，共享模型假设，不是独立验证） | 45/46 格可比：参数最大相对差 `5.7e-6`，SSE 最大相对差 `2.3e-11`；F 阈值区间最大相对差 `1.2%`（中位 `0.2%` 至 `0.5%`）；chi2 阈值区间最大差 `4.0×`（阈值定义不同） | 同 `19_3_2015_WT_Spec.txt` WLS：EcoLab `NOT_ASSESSED`，pyPESTO `OK`；pyPESTO 区间差异主要来自 profile 网格线性插值 |
| R `drc` 4.0.0 LL.4（仓库存表）vs EcoLab on R slopes | 仓库 `stage1-slopes-r.csv`（R `censReg` 0.5.40） | `drc` LL.4（slope/lower/upper/ED50）无约束 vs Regoes 有界；参数化不同 | **功能对比**（不是数值基准） | 23/23 OLS 可比；中位相对差 `2e-6` 至 `6e-6`；边界案例：`19_3_2015_WT_CX.txt` zMIC `2.3%`（drc `9.78e-5` 低于 `1e-4` 下界），`19_3_2015_WT_Gen.txt` psiMin `77.5%`（drc `-204.8` 低于 `-20` 下界），kappa `8.0%`，psiMax `2.3%` | `drc` 4.0.0 未在本次环境重跑（未安装）；使用仓库存表；R `censReg` 已重跑并逐值复现存表 |
| PhysioFit 3.4.1 model_1 vs EcoLab latent growth（OD） | 仓库 canonical BW25113 OD600 12 条曲线（SHA-256 `67b5fc27…`） | PhysioFit：`X(t)=X0 exp(mu(t-t_lag))`（无平台、无 OD baseline/scale）；EcoLab：logistic + 固定 K + OD baseline/scale（无 lag） | **功能对比**（模型定义不同，不是数值基准） | 12/12 双方拟合成功；PhysioFit `growth_rate` `0.0651` 至 `0.0664` h⁻¹ vs EcoLab `psiMax` `0.9427` 至 `1.0043` h⁻¹（相对差中位 `93.3%`）；RMSE `0.0525` 至 `0.0559` vs `0.0069` 至 `0.0080` OD（比值中位 `7.29×`） | PhysioFit model_1 无法表示平台期；PhysioFit 用于时间杀菌数据：**not assessed**（模型不适用） |

---

## 二、数据与输入

### 2.1 Foerster 2016 时间杀菌数据

- 数据集：`validation/datasets/foerster-2016-timekill-v1/foerster-2016-timekill-v1.csv`，23 个原始文件、2 056 条观测、130 条左删失（6.3%）；SHA-256 `b2b0ebf6f1659bd3b11940e558213da308cbff9fb0df895b251a16144cc5e36f`。
- 预处理（与论文脚本和 `validation/research_replication/r06_real_data.py` 相同）：窗口 0 至 6 h；hour-0 的 `count` 与 `dilution` 替换为文件内几何均值；`CFU/mL = count * dilution * 100`；零计数设为检测限 100 CFU/mL；`CFU/mL <= 100` 记为左删失；`y = ln(CFU/mL)`。
- 仓库存表：`stage1-slopes-r.csv`（SHA-256 `7362620e4191c613d047ed3189f8a5fe9d6864d2dd6ec5b8cdb70d7e1ff87e7e`，R `censReg` 0.5.40 / `lm`，257 组）与 `drc-parameters-r.csv`（SHA-256 `8fc121a18706fee728c05a5545d16ef17ee17dfb9ed61576568b767d99b736e2`，R `drc` 4.0.0 LL.4，23 文件）。

### 2.2 共同 stage-two 输入

- `stage2_input_ecolab.csv`：由 EcoLab 生产 `tobit_slope` 生成的 257 行 stage-one 表（`slope`/`se` 为 log10 CFU/mL/h；254 行有限斜率，3 行 `unbounded`）；SHA-256 `4b30558051979cec1f2208d6a8c332ff686f05b2dd5adc2af24293077490bd9d`。EcoLab、独立 SciPy、R `nls`、pyPESTO 的 stage-two 对比全部读取这一份 CSV。
- `stage2_input_r.csv`：由仓库存表 `stage1-slopes-r.csv` 的 ln 单位斜率/SE 除以 `ln(10)` 得到（257 行，全部有限斜率）；SHA-256 `0179351e57424295846e599bd0e4d5a442dd80c6a32d1cdfddc408501f29453b`。仅用于 R `drc` 功能对比（EcoLab on R slopes vs 存表 drc）。

### 2.3 OD 生长数据

- `data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json`：528 条 OD600 观测、12 条独立曲线（training 352 / validation 176）；SHA-256 `67b5fc2757073f92832a9c2cc575324eb91f54dd3621c3e5c2cfb335f8f03817`。仅用于 PhysioFit 功能对比。

---

## 三、工具盘点与环境

| 工具 | 版本 / 路径 | 状态 |
| --- | --- | --- |
| Python（系统 Anaconda） | 3.12.7；numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 | 可用；EcoLab 引擎与独立 SciPy 实现使用 |
| R | 4.6.2（`/opt/homebrew/bin/Rscript`） | 可用；`stats::nls(algorithm="port")` 与 `profile.nls` 可用 |
| R `censReg` | 0.5.40，源码安装到本地 `~/.capy/work/r44/Rlib-src`（非全局） | 可用；已重跑 Foerster stage-one，与仓库存表逐值一致 |
| R `drc` | 4.0.0 | **未安装**；使用仓库存表 `drc-parameters-r.csv`（未在本次环境重跑） |
| PhysioFit | 3.4.1，`uv` venv `~/.capy/work/r44/venv-physiofit`（Python 3.12.7，numpy 1.26.4 / scipy 1.17.1 / pandas 2.3.3） | 可用；已运行 12 条 OD 曲线 |
| pyPESTO | 0.8.0，`uv` venv `~/.capy/work/r44/venv-pypesto`（Python 3.12.7，numpy 2.5.5 / scipy 1.18.1 / pandas 3.1.2） | 可用；已运行 23 文件 × OLS/WLS 的优化与 profile |

> 未全局安装任何软件；两个 venv 与本地 R 库均在内部盘（外置卷离线期间）。外置卷恢复后可将 venv 留在内部盘或按需迁移；证据目录会复制到外置卷。

---

## 四、对比 A：Stage-one Tobit（EcoLab vs 独立 SciPy vs R `censReg`）

### 4.1 设置

- 输入：Foerster 原始数据（同一预处理）。
- 模型：`y_i = a + b t_i + eps_i`，`eps_i ~ N(0, sigma^2)`；删失观测贡献 `log Phi((ln 100 - a - b t_i)/sigma)`。
- 参数化：`(a, b, log sigma)`；EcoLab 与独立 SciPy 使用同一优化器边界 `a in [-30,30]`、`b in [-50,50]`、`log sigma in [ln 1e-4, ln 20]`；R `censReg` 无约束。
- 独立 SciPy 实现：`research-audit/m1_independent_scipy.py`，不导入任何 EcoLab 拟合代码；解析梯度 + L-BFGS-B + 数值 Hessian；对全删失组按同一判据标 `unbounded`。

### 4.2 结果

| 对比 | 可比组数 | 斜率最大绝对差（log10） | SE 最大相对差 | 状态差异 |
| --- | ---: | ---: | ---: | --- |
| EcoLab vs 独立 SciPy | 254 | `6.9e-9` | `4.8e-8` | EcoLab 1 组 `tobit_maxiter`（独立 SciPy 为 `tobit`，斜率差 `<1e-8`）；3 组双方均 `unbounded` |
| EcoLab vs R `censReg` 0.5.40（重跑） | 254 | `5.4e-8` | `1.3e-7` | R 对 3 个 unbounded 组返回有限值；另有 8 个高度删失组 R 返回 SE=NA |
| 独立 SciPy vs R `censReg` 0.5.40 | 254 | `5.4e-8` | `1.3e-7` | 同上 |
| R `censReg` 重跑 vs 仓库存表 | 257 斜率 / 246 SE | `0` | `0` | 逐值完全一致 |

### 4.3 失败与差异

- **3 个全删失组**（`19_3_2015_WT_Gen.txt` 2.5 mg/L、`19_3_2015_WT_Spec.txt` 50 mg/L、`22_3_2015_WT_CIP.txt` 0.15625 mg/L）：t = 0 之后所有观测均删失，Tobit 似然对斜率单调，无有限 MLE。EcoLab 与独立 SciPy 均返回 `unbounded`（`slope=None`）；R `censReg` 返回有限任意值（`-7.6177`、`-9.6216`、`-9.1496` ln/h）且 SE=NA。这是失败模式差异，不是数值基准差异。
- **8 个高度删失但存在有限 MLE 的组**：R `censReg` 的 `summary(fit)$estimate[2,2]` 返回 NA（Hessian 奇异/数值问题），EcoLab 与独立 SciPy 返回有限 SE；斜率仍与 R 一致（最大差 `5.4e-8` log10）。
- 分类：EcoLab vs 独立 SciPy 为**数值基准**（同输入、同模型、同参数化、同边界）；EcoLab vs R `censReg` 为**数值基准（254 个内点组）+ 失败模式对比（3 个 unbounded 组）**，因为 R 无约束边界。两者都共享 Tobit 模型假设，不是独立验证。

---

## 五、对比 B：Stage-two Regoes（EcoLab vs 独立 SciPy vs R `nls` vs pyPESTO）

### 5.1 设置

- 输入：`stage2_input_ecolab.csv`（同一份 254 个有限斜率；WLS 使用同一份 SE）。
- 模型：`psi(c) = psiMax (1-q) + psiMin q`，`q = sigmoid(kappa ln(c/zMIC) - ln(-psiMin/psiMax))`。
- 参数化：`z = (ln psiMax, ln |psiMin|, ln kappa, ln zMIC)`；边界 `psiMax in [0.001, 5]`、`|psiMin| in [0.001, 20]`、`kappa in [0.1, 8]`、`zMIC in [0.0001, 100]`（与 EcoLab `L/H` 相同）。
- 目标：OLS `w=1`；WLS `w=1/se`，`SSE = sum (w (y - psi(c)))^2`。
- 区间：profile-F，阈值 `tau = n/2 ln(1 + F(1, n-4; 0.95)/(n-4))`；EcoLab 与独立 SciPy 用同一阈值定义；R `nls` 用 `profile.nls` + `confint(0.95)`（t 阈值，单参数下 `t^2 = F(1, n-4)`）；pyPESTO 的 profile 阈值设为同一 F 阈值，并另报 chi2 阈值区间。
- 随机种子：独立 SciPy `seed=20261227`、`n_starts=32`（另加 7 个确定性启发式起点，共 39 个）；pyPESTO `seed=20261227` + 每文件/方法确定性哈希偏移、`n_starts=16`；R `nls` 17 个确定性起点（无 RNG）；EcoLab 默认 `seed=20261202`。

### 5.2 代表性文件：`19_3_2015_WT_Chlor.txt` OLS（n=11）

| 工具 | psiMax | psiMin | kappa | zMIC | SSE | psiMax 95% 区间 | zMIC 95% 区间 |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| EcoLab | 0.368729714 | -0.050187186 | 1.539800374 | 0.376718164 | 0.0032149459951703 | [0.338710, 0.405059] | [0.247106, 0.617706] |
| 独立 SciPy | 0.368729708 | -0.050187169 | 1.539800711 | 0.376718104 | 0.0032149459951697 | [0.338710, 0.405059] | [0.247106, 0.617706] |
| R `nls` (port) | 0.368729715 | -0.050187190 | 1.539800300 | 0.376718176 | 0.0032149459951706 | [0.338710, 0.405065] | [0.247114, 0.618394] |
| pyPESTO（F 阈值） | 0.368729708 | -0.050187170 | 1.539800679 | 0.376718110 | 0.0032149459951697 | [0.337782, 0.405887] | [0.245938, 0.621316] |
| pyPESTO（chi2 阈值） | 同上 | 同上 | 同上 | 同上 | 同上 | [0.346212, 0.394574] | [0.276118, 0.530428] |

### 5.3 汇总差异（46 格 = 23 文件 × OLS/WLS）

| 对比 | 可比格数 | 参数最大相对差 | SSE 最大相对差 | 区间最大相对差 | 失败 |
| --- | ---: | ---: | ---: | ---: | --- |
| EcoLab vs 独立 SciPy | 45 | `6.2e-6` | `2.3e-11` | `2.5e-7` | EcoLab `19_3_2015_WT_Spec.txt` WLS `NOT_ASSESSED`（2 个 profile 网格点失败）；点估计与 SciPy 一致 |
| EcoLab vs R `nls` | 44 | `5.7e-6` | `1.5e-11` | `3.4e-2`（psiMin high）；`4.8e-2`（zMIC high）；`7.19e1`（zMIC low 离群） | R `nls` `22_3_2015_WT_Gen.txt` WLS `NOT_ASSESSED`；`19_3_2015_WT_Spec.txt` WLS 局部最优（SSE `75026.8`）；`22_3_2015_WT_Spec.txt` OLS `profile.nls` zMIC 下界 `0.0317` vs `2.3088` |
| EcoLab vs pyPESTO（F 阈值） | 45 | `5.7e-6` | `2.3e-11` | `1.2e-2`（zMIC low/high） | 同 `19_3_2015_WT_Spec.txt` WLS：EcoLab `NOT_ASSESSED`，pyPESTO `OK` |
| EcoLab vs pyPESTO（chi2 阈值） | 45 | `5.7e-6` | `2.3e-11` | `4.0e0`（psiMax high） | 阈值定义不同（chi2 1.9207 vs 有限样本 F 阈值，如 n=11 时 3.0579），不是实现差异 |
| 独立 SciPy vs pyPESTO（F 阈值） | 46 | `5.4e-7` | `2.2e-13` | `1.2e-2` | 无 |

### 5.4 失败与差异

- **EcoLab `19_3_2015_WT_Spec.txt` WLS**：EcoLab 返回 `NOT_ASSESSED`，`cycles[0].failed_points = 2`；但点估计与独立 SciPy/pyPESTO 一致（EcoLab SSE `0.6534970627323493`，SciPy `0.6534970627321549`，pyPESTO `0.65349706273216`；参数相对差 `<1e-8`）。这是 EcoLab 的保守状态判定（profile 网格 2 个受限拟合失败），不是点估计失败；独立 SciPy 与 pyPESTO 均返回 `OK`。建议 6.2.3 代码修复线程检查该 profile 网格失败路径（本轮不改实现）。
- **R `nls` WLS 失败**：`22_3_2015_WT_Gen.txt` WLS 所有起点均未收敛（`NOT_ASSESSED`）；`19_3_2015_WT_Spec.txt` WLS 收敛到边界局部最优（psiMax=5、kappa=8、zMIC=1e-4，SSE `75026.8` vs SciPy `0.6535`），`profile` 失败。R `nls` 在 OLS 与其余 WLS 上与 EcoLab/SciPy 一致（参数 `<6e-6`，SSE `<1.5e-11`）。
- **R `profile.nls` 区间离群**：`22_3_2015_WT_Spec.txt` OLS 的 zMIC 下界 R 为 `0.0317`，EcoLab/独立 SciPy 为 `2.3088`（相对差 `71.9×`）；`22_3_2015_WT_Tet.txt` OLS 的 zMIC 上界 R `3.9307` vs `3.7437`（`4.8%`），psiMin 上界 `3.4%`。其余区间中位差 `1e-5` 至 `1.5e-4`。这是 `profile.nls` 的剖面步长/插值差异，不是点估计差异。
- **pyPESTO 区间差异**：F 阈值区间最大 `1.2%`（如 `22_5_2015_WHOL_CIP.txt` OLS zMIC 下界 `5.2168` vs `5.1550`），中位 `0.2%` 至 `0.5%`；来自 pyPESTO profile 网格的线性插值（其 profile 点 fval 与精确受限最优一致到 `1e-12`）。chi2 阈值区间显著更窄，是阈值定义不同。
- 分类：以上均为**数值基准**（同输入、同参数化、同边界、同目标/阈值；共享模型假设），不是独立验证。独立 SciPy 与 EcoLab 共享预处理、Tobit 似然、Regoes 函数、参数化、边界、权重与 profile-F 阈值；R `nls` 与 pyPESTO 共享同一模型/目标/数据。

---

## 六、对比 C：R `drc` 4.0.0 LL.4（功能对比，不是数值基准）

- 输入：`stage2_input_r.csv`（R `censReg` 斜率/SE，ln 单位转 log10）；EcoLab 引擎在 R 斜率上做 OLS；与仓库存表 `drc-parameters-r.csv`（drc 4.0.0 `LL.4`，无约束，参数化 `slope/lower/upper/ED50`，由 `research-audit/check_foerster_censreg.R` 生成）比较。比较前把 EcoLab 的 `psiMax`/`psiMin` 乘 `ln(10)` 转回 ln 单位。
- 结果：23/23 OLS 可比；中位相对差 `psiMax 4.0e-6`、`psiMin 1.9e-6`、`kappa 6.4e-6`、`zMIC 2.3e-6`。绝大多数文件与 drc 一致到 `<0.01%`。
- 边界案例（差异来源是参数化/边界，不是实现错误）：
  - `19_3_2015_WT_CX.txt`：drc zMIC `9.78e-5`（低于 EcoLab 下界 `1e-4`），EcoLab 落在 `1e-4` 边界；zMIC 相对差 `2.3%`，其余参数 `<0.7%`。
  - `19_3_2015_WT_Gen.txt`：drc psiMin `-204.76`（低于 EcoLab 下界 `-20`），EcoLab 落在 `-20` 边界；psiMin 相对差 `77.5%`，kappa `8.0%`，psiMax `2.3%`，zMIC `3.9%`。
- 分类：**功能对比**（模型定义/参数化/边界不同），不得称为数值基准。`drc` 4.0.0 未在本次环境重跑（未安装），使用仓库存表；R `censReg` 已重跑并逐值复现存表。

---

## 七、对比 D：PhysioFit 3.4.1 model_1（OD 功能对比，不是数值基准）

- 输入：`data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json` 的 12 条 OD600 曲线（每条 44 个时间点）。
- 模型差异：
  - PhysioFit model_1：`X(t)=X0`（`t<t_lag`），`X(t)=X0 exp(mu (t-t_lag))`（`t>=t_lag`）；无承载能力/平台，无 OD baseline/scale；参数 `X_0, growth_rate, t_lag`；`differential_evolution` + L-BFGS-B polish。
  - EcoLab：logistic 种群（固定 `K=10^9 CFU/mL`）+ OD 观测层 `OD = baselineOd + scaleOd (N/K)`；无 lag；参数 `psiMax, log10 N0` + profiled `baselineOd, scaleOd`。
- 结果：12/12 双方拟合成功。PhysioFit `growth_rate` `0.0651` 至 `0.0664` h⁻¹，RMSE `0.0525` 至 `0.0559` OD；EcoLab `psiMax`（转 ln 单位）`0.9427` 至 `1.0043` h⁻¹，RMSE `0.0069` 至 `0.0080` OD。生长率相对差中位 `93.3%`（范围 `93.1%` 至 `93.5%`），RMSE 比值中位 `7.29×`（范围 `6.81×` 至 `7.90×`）。
- 解释：PhysioFit model_1 的指数模型无法表示 OD 平台期，因此把平台期数据拟合为低生长率；差异主要来自模型定义，不是优化器或实现差异。PhysioFit 的 `differential_evolution` 无内置 seed；本轮在每条曲线前 `np.random.seed(20261227 + index)`，两次运行结果逐值一致（最大差 `0`）。
- 分类：**功能对比**（模型定义不同），不得称为数值基准。PhysioFit 用于时间杀菌数据：**not assessed**（PhysioFit 模型是生长曲线/代谢物模型，不是 log-CFU 时间杀菌似然）。

---

## 八、Not assessed 与限制

| 项 | 状态 | 原因 |
| --- | --- | --- |
| R `drc` 4.0.0 现场重跑 | **not assessed** | `drc` 未安装（仅 `censReg` 源码安装到本地库）；使用仓库存表 `drc-parameters-r.csv` 做功能对比；R `censReg` 已现场重跑并逐值复现存表 |
| PhysioFit 用于时间杀菌数据 | **not assessed** | PhysioFit 模型面向 OD/生物量生长曲线（含 lag/底物/产物），没有 log-CFU 时间杀菌似然；本轮只做 OD 功能对比 |
| pyPESTO 全两阶段联合似然（Tobit + Regoes） | **not assessed** | 本轮 pyPESTO 只用于 stage-two Regoes 目标（与 EcoLab stage-two 同目标/边界/参数化）；未实现联合 Tobit+Regoes 似然 |
| R `nls` 全两阶段 | **not assessed** | R `nls` 只用于 stage-two；stage-one 由 R `censReg` 单独对比 |
| 外置卷证据路径 | 待复制 | 外置卷 18:41 JST 离线；证据暂存内部盘 `~/.capy/work/r44/evidence/m1/` 与 Captain handoff；卷恢复后复制到 `/Volumes/ボリューム/github任务/ecolab-optimization/r623/evidence/r6.2.3/m1/` |
| 独立 SciPy 实现 | 数值基准，不是独立验证 | 与 EcoLab 共享预处理、Tobit 似然、Regoes 函数、参数化、边界、权重、profile-F 阈值；只独立编写代码/优化器/求根 |
| R `nls` / pyPESTO / R `censReg` | 数值基准，不是独立验证 | 共享同一模型/目标/数据；外部工具只提供独立实现/优化器/剖面机制 |
| R `drc` / PhysioFit | 功能对比，不是数值基准 | 模型定义/参数化/边界不同 |

---

## 九、科学诚信声明

1. **共享假设不算独立验证**：独立 SciPy 实现、R `nls`、pyPESTO、R `censReg` 与 EcoLab 共享 Foerster 数据预处理、Tobit/Regoes 模型、参数化、边界、权重或 profile 阈值；它们只能称为「数值基准 / 实现交叉核对」，不能称为「独立验证」。
2. **功能对比不算数值基准**：R `drc` LL.4 与 PhysioFit model_1 的模型定义/参数化/边界与 EcoLab 不同，只能做「功能对比」，不得称为数值基准。
3. **失败保留**：3 个全删失组的 `unbounded`、R `censReg` 的任意有限值/SE=NA、EcoLab `19_3_2015_WT_Spec.txt` WLS 的 `NOT_ASSESSED`、R `nls` 的 2 个 WLS 失败与 `profile.nls` 区间离群、pyPESTO 的 chi2/F 阈值差异均如实记录，未删除或改写。
4. **未运行的工具列 not assessed**：见第八节。

---

## 十、复现命令与证据

### 10.1 命令（在仓库根目录执行；`<out>` 为证据输出目录）

```bash
# 1) 独立 SciPy：stage-one 与 stage-two
python3.12 research-audit/m1_independent_scipy.py \
  --dataset validation/datasets/foerster-2016-timekill-v1/foerster-2016-timekill-v1.csv \
  --out <out>/scipy --stage1-only
python3.12 research-audit/m1_independent_scipy.py \
  --dataset validation/datasets/foerster-2016-timekill-v1/foerster-2016-timekill-v1.csv \
  --stage1 <out>/stage2_input_ecolab.csv --out <out>/scipy --stage2-only \
  --seed 20261227 --n-starts 32 --methods OLS,WLS

# 2) R nls（stage-two；17 个确定性起点）
Rscript research-audit/m1_r_nls_foerster.R \
  <out>/stage2_input_ecolab.csv <out>/r_nls_results.csv OLS,WLS

# 3) R censReg（stage-one；本地 R 库）
Rscript research-audit/m1_r_censreg_foerster.R \
  validation/datasets/foerster-2016-timekill-v1 <out>/r_censreg_stage1.csv <Rlib-src>

# 4) pyPESTO（stage-two；seed 20261227，n_starts 16）
<venv-pypesto>/bin/python research-audit/m1_pypesto_foerster.py \
  --stage1 <out>/stage2_input_ecolab.csv --out <out>/pypesto \
  --seed 20261227 --n-starts 16 --methods OLS,WLS

# 5) EcoLab stage-two（同一输入）
python3.12 research-audit/m1_ecolab_stage2.py \
  --stage1 <out>/stage2_input_ecolab.csv --out <out>/ecolab --methods OLS,WLS

# 6) PhysioFit / EcoLab OD 功能对比
<venv-physiofit>/bin/python research-audit/m1_physiofit_od.py \
  --dataset data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json \
  --out <out>/physiofit --seed 20261227
python3.12 research-audit/m1_ecolab_od.py \
  --dataset data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json \
  --out <out>/ecolab_od

# 7) 汇总
python3.12 research-audit/m1_compare.py --out <out> --repo .
```

### 10.2 输入 SHA-256

| 文件 | SHA-256 |
| --- | --- |
| `foerster-2016-timekill-v1.csv` | `b2b0ebf6f1659bd3b11940e558213da308cbff9fb0df895b251a16144cc5e36f` |
| `stage1-slopes-r.csv` | `7362620e4191c613d047ed3189f8a5fe9d6864d2dd6ec5b8cdb70d7e1ff87e7e` |
| `drc-parameters-r.csv` | `8fc121a18706fee728c05a5545d16ef17ee17dfb9ed61576568b767d99b736e2` |
| `stage2_input_ecolab.csv` | `4b30558051979cec1f2208d6a8c332ff686f05b2dd5adc2af24293077490bd9d` |
| `stage2_input_r.csv` | `0179351e57424295846e599bd0e4d5a442dd80c6a32d1cdfddc408501f29453b` |
| `figshare-bw25113-growth-v1.json` | `67b5fc2757073f92832a9c2cc575324eb91f54dd3621c3e5c2cfb335f8f03817` |

### 10.3 证据文件

- 证据目录（内部盘暂存）：`~/.capy/work/r44/evidence/m1/`，含 `REPORT.md`、`comparison_summary.json`、`stage1_comparison.csv`、`stage2_*.csv`、`functional_*.csv`、`inputs/`、`results/`、`scripts/`、`logs/`、`environment.json`、`run_manifest.json`、`SHA256SUMS.txt`。
- Captain handoff 副本：`~/.capy/artifacts/captain-ecolab-captain/handoffs/jam_01MAVB40R4G5QXG8ZV9CNSV486/m1/`。
- 外置卷恢复后目标：`/Volumes/ボリューム/github任务/ecolab-optimization/r623/evidence/r6.2.3/m1/`。

---

## 十一、结论

1. **Stage-one Tobit 实现一致**：在 254 个有限斜率组上，EcoLab 与独立 SciPy 的斜率最大差 `6.9e-9` log10、SE 最大相对差 `4.8e-8`；与 R `censReg` 0.5.40 的斜率最大差 `5.4e-8` log10、SE 最大相对差 `1.3e-7`。3 个全删失组 EcoLab/独立 SciPy 正确标 `unbounded`，R `censReg` 返回任意有限值；8 个高度删失组 R 返回 SE=NA 而 EcoLab/独立 SciPy 返回有限 SE。
2. **Stage-two Regoes 实现一致**：在 45/46 个可比格上，EcoLab 与独立 SciPy 的参数最大相对差 `6.2e-6`、SSE 最大相对差 `2.3e-11`、profile-F 区间端点最大相对差 `2.5e-7`；与 R `nls`（44 格）参数最大相对差 `5.7e-6`、SSE `1.5e-11`；与 pyPESTO（45 格）参数最大相对差 `5.7e-6`、SSE `2.3e-11`、F 阈值区间最大 `1.2%`。
3. **发现但未修复**：EcoLab 在 `19_3_2015_WT_Spec.txt` WLS 因 2 个 profile 网格点失败返回 `NOT_ASSESSED`（点估计与独立 SciPy/pyPESTO 一致）；R `nls` 在 2 个 WLS 拟合失败（1 个无收敛起点、1 个局部最优）且 `profile.nls` 在 `22_3_2015_WT_Spec.txt` OLS 的 zMIC 下界离群（`71.9×`）。这些是 6.2.3 代码修复/后续验证的输入，本轮不改实现。
4. **功能对比**：R `drc` LL.4 与 EcoLab 在绝大多数文件上一致到 `<0.01%`，差异集中在已知边界案例（zMIC 低于 `1e-4`、psiMin 低于 `-20`）；PhysioFit model_1 与 EcoLab OD 模型定义不同，生长率/RMSE 差异大，不能称为数值基准。
5. **不能声称**：以上任何对比都不是「独立验证」；共享模型/数据/假设的实现只能称为数值基准或实现交叉核对，模型定义不同的工具只能称为功能对比。
