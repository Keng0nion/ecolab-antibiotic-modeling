# 独立 Python 验证程序

Ecolab 的科学计算核心用原生 JavaScript 实现，测试也在 JavaScript 内完成。同一份实现既写代码又写测试，无法回答一个问题：**换一种语言、换一套数值库、换一个优化器，结果还成立吗？**

本目录是回答这个问题的第二实现。它不导入、不执行、不翻译 `src/` 下的任何 JavaScript，而是从公开的模型方程重新写一遍，再用数值比对、独立拟合、模拟参数恢复、轮廓似然和实验设计去检验。

## 结论先行

| 检验 | 结果 |
| --- | --- |
| 解析解 vs DOP853 数值积分 | 最大偏差 `1.5e-12` log10 |
| 本实现 vs JavaScript 轨迹（含加药/稀释/洗脱） | 最大偏差 `4.4e-15` log10 |
| 独立拟合 ψmax / log10 N0（训练集 352 点） | 与仓库记录值相对差 `5.7e-7` / `5.4e-7` |
| 独立拟合 macro RMSE | 相对差 `3.8e-9` |
| 开发集独立拟合（留出 176 点，与训练目标完全分离） | 见 `results/summary.md` 第 2 节 |
| 95% 轮廓似然区间 | 与 JavaScript 端点相对差 `≤1.1e-6` |
| 局部相关（ψmax 与 log10 N0） | `-0.993658`，与 JavaScript `-0.99365846` 一致 |
| 模拟参数恢复（4 个主情景） | 偏差 `<1.1%`，重优化区间覆盖率 `19/20`–`24/24` |
| 95% 区间覆盖率（3600 数据集，独立验证种子） | 渐近阈值 `0.9475`，Wilson `[0.942, 0.952]` |
| 外部数据集（独立研究，5 种培养基，43 条曲线 / 1,733 观测） | 逐曲线 RMSE `0.011–0.027`；每种培养基留 2 条留出，其余训练 |
| 随机效应模拟（τ=0.08，5000 次重复） | 把合并偏差从真值的 27.8% 降到 0.2%，RMSE 降 3.7 倍；覆盖 `0.858 → 0.953` |

同时它复现并量化了原项目自己记录的一个陷阱：**只用网格线性插值取轮廓端点会把区间压窄约 10 倍**。真实数据上 ψmax 的网格端点给出 `[0.42162, 0.42454]`（±0.35%），二分求根后是 `[0.40797, 0.43892]`（±3.7%）；模拟数据上网格端点覆盖率只有 `5/24`，求根后是 `22/24`。

## 这不是什么

- 不是条件匹配的实验验证。菌株、培养基、温度、接种史的匹配问题一条都没有被解决。
- 覆盖率是**特定设计下**的结论：8 条曲线 × 44 个时间点、同构生成模型、参数边界固定。换设计要重新校准，不能外推。
- 不是临床或预测有效性证据。它检验的是数值与统计层面的可复现性。
- 不是替代 JavaScript 测试。两者互补：JS 测试锁定实现契约，这里检验跨实现与跨语言的数值一致性。

## 目录结构

```text
validation/
├── models/                 独立模型实现（不含任何 JS 依赖）
│   ├── registry.py         只读解析参数注册表，自行重算 psiMax 派生值
│   ├── regoes_logistic.py  ψ(C)、分段解析推进、ODE 右端、分段模拟
│   ├── observation.py      OD600 = b + s·(N/K) 的约束最小二乘（解析活动集 + SciPy 对照）
│   ├── growth_curves.py    Logistic/Gompertz 直接 OD 曲线与解析雅可比
│   ├── curve_meta.py       逐曲线估计与 DerSimonian–Laird 随机效应合并
│   └── profile.py          独立拟合 + 轮廓似然 + 二分求根
├── datasets/
│   ├── canonical.py        读取仓库规范 OD600 数据并按角色拆分
│   ├── synthetic.py        已知真值的合成数据生成器
│   └── reference.py        读取版本化示例中的 JavaScript 记录值
├── numerical_benchmark/    数值基准与跨语言比对
├── parameter_recovery/     模拟参数恢复（偏差/RMSE/覆盖率）
│   ├── coverage.py         95% 区间的有限样本覆盖率校准
│   └── heterogeneity.py    曲线间异质性下合并估计 vs 随机效应的模拟对比
├── identifiability/        雅可比秩/条件数/相关性、轮廓区间、开发集独立拟合、残差自相关
├── external_validation/    独立研究的第二份 BW25113 数据：跨培养基拟合与留出评估
├── experimental_design/    剖面 Fisher 信息与 D-最优采样时刻
├── replicates/             重复曲线分析（Cond00003 504 条）
├── batch_effect/           跨轮次批次效应（Cond00007）
├── accuracy/               精度诊断模块（B/T/V/W/X 线）
├── reports/                验证报告（composition-parameter-model.md）
├── research_replication/   R03–R09 研究复现脚本与归档（README 聚焦 R07 证据包与 R08/R09 更新）
├── tools/                  数据规范化工具（生成时需要 openpyxl，运行时不依赖）；R13 新增 check_requirements_lock.py
├── tests/                  pytest 套件（当前 731 项：R08 后 253 + R09 新增 8 + R10 新增 29 + R19 新增 52 + R13 新增 9 + R11 新增 69 + R14 新增 5 + R24 新增 97 + R32 新增 99 + R33 新增 24 + R15 新增 24 + R27 新增 6 + R16 新增 25 + R28 新增 11 + R17 新增 20）
├── results/                1.0.0 历史基线运行的 JSON 与 Markdown 报告（当前验证程序 1.9.0）
├── requirements.txt        兼容版本范围（validate-python 使用）
├── requirements-lock.txt   基线环境精确版本（python-reproduce 使用；Python 3.12.7：numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）
└── run_validation.py       统一入口
```

两阶段 Regoes 引擎与 R03–R17 研究模块见 [`research_replication/README.md`](./research_replication/README.md)。R09 为 `analyze()` 增加可选的逐参数 HC3 profile 区间（`hc3_intervals=True`，默认路径逐字节不变），并恢复 `r07_tobit_lod.py` 的 `--replicate-start`/`--include-hc3` 覆盖率诊断；详见 `docs/archive/rounds/R09-optimization.md`。R10 增强 profile-likelihood 端点求根稳健性、新增 Raue 2009 诊断（opt-in `--diagnostics`）与数值守卫；详见 `docs/archive/rounds/R10-optimization.md`。R13 在 `python-reproduce` 固定 Python 3.12.7 + lock、新增 provenance 与覆盖率门禁加固（`validation/tools/check_requirements_lock.py`、`paper_number_check.py --self-check`）并修复 `tobit_slope` 奇异信息矩阵回退（新增 9 项 Python 测试）；详见 `docs/archive/rounds/R13-optimization.md`。R19 新增 52 项 Python 引擎属性/模糊测试（`test_r19_engine_fuzz.py`、`test_r19_models_fuzz.py`）；详见 `docs/archive/rounds/R19-optimization.md`。R11 只新增测试（Python 69 项 + JS 69 项）与覆盖率基线计数对齐（`expectedTests` 977 → 1061），不改实现/版本；详见 `docs/archive/rounds/R11-optimization.md`。R14 修复 `xlsx-reader` 缺失单元格判空、`isMain` realpath、benchmark 等号选项、`serve-static` 符号链接逃逸、`k-shot` spread 测试集污染并核对 `coverage-gate`（新增 6 项 JS + 5 项 Python 测试）；详见 `docs/archive/rounds/R14-optimization.md`。R15 为 Tobit 一阶段增加可选的稳健 SE（`tobit_se='sandwich'/'hc1'/'hc2'/'hc3'/'bhhh'/'bhhh_hc1'/'bhhh_hc3'`）、σ 下界（`sigma_floor`）与退化拟合守卫（`tobit_guard`），`analyze()` 与 `r07_tobit_lod.py` 透传 opt-in 选项并报告丢弃组元数据；默认路径与论文数值不变。详见 `docs/archive/rounds/R15-optimization.md`。R16 为 `analyze()` 增加可选的边界参数单侧阈值区间（`boundary_intervals=True`，CLI `--boundary-intervals`，默认路径逐字节不变）与 profile 形状分类（`shape_class`/`non_identifiability`，加性扩展 R10 诊断），并新增 `r16_boundary_simulation.py` 边界模拟验证；详见 `docs/archive/rounds/R16-optimization.md`。R17 对两阶段引擎与 OD 轮廓路径做保持默认输出逐字节不变的热路径性能优化（共享 `predict`/`model_jac` 中间量、代数起点不变量提升、profile 缓存与预分配、诊断复用最优点 Jacobian、REML 共享 terms 缓存、`profile_od_layer` 固定观测预计算），新增 20 项测试；与 R10/R15/R16 的 `_fit_weights`/`_fit_success`/Tobit 稳健 SE/边界区间与形状分类等改动并存。详见 `docs/archive/rounds/R17-optimization.md`。

## 快速开始

```bash
# 精确锁定基线环境（Python 3.12.7；python-reproduce 使用）或兼容范围（validate-python 使用）
python -m pip install -r validation/requirements-lock.txt
python -m pip install -r validation/requirements.txt

# 全部阶段（覆盖率阶段约 4–6 分钟，视机器与并行度而定；replicates/batch 阶段各需拟合 504/564 条曲线，CI 用缩减规模）
python validation/run_validation.py all

# 只跑某一阶段
python validation/run_validation.py benchmark
python validation/run_validation.py identifiability
python validation/run_validation.py recovery
python validation/run_validation.py coverage
python validation/run_validation.py design
python validation/run_validation.py external
python validation/run_validation.py replicates
python validation/run_validation.py batch

# 快速冒烟（减少重复次数）／只打印不写文件
python validation/run_validation.py all --quick
python validation/run_validation.py all --no-write

# 测试
python -m pytest validation/tests
```

覆盖率与异质性阶段默认最多 4 个工作进程（覆盖率按 CPU 数一半、上限 4；异质性默认 4）；内存紧张或需要缩短运行时可用环境变量调整：

```bash
ECOLAB_VALIDATION_WORKERS=2 python validation/run_validation.py coverage

# 覆盖率每个单元重复数（默认 200 → 3600 个数据集/拆分）
ECOLAB_COVERAGE_REPLICATES=20 python validation/run_validation.py coverage

# 异质性模拟每个水平重复数与曲线数扫描重复数（默认 5000 / 800）
ECOLAB_HETEROGENEITY_REPLICATES=200 ECOLAB_HETEROGENEITY_SWEEP=50 \
  python validation/run_validation.py external

# CI 缩减曲线数（默认不限制；CI 用 80 / 40）
ECOLAB_REPLICATES_MAX_CURVES=80 ECOLAB_BATCH_MAX_CURVES=40 \
  python validation/run_validation.py all
```

`results/` 里提交的数字用的是完整规模（覆盖率 200/单元、异质性 5000/水平）。CI 只验证流程能跑通，因此用缩减规模。

`results/summary.md` 是自动生成的完整报告，`results/*.json` 是机器可读的明细。注：`results/summary.md` 为 1.0.0 历史快照的自动生成文件，个别文字未随扩样更新（如第 6 节仍写“每种培养基 4 条训练曲线 + 2 条留出曲线”、第 7 节把曲线间 SD 写成约 `0.0255`，实为随机效应 τ，同文件表格为 `0.02802`；第 6 节仍写 `CC-BY-4.0`，来自冻结的 `external.json` `dataset.license`）；以 `results/*.json` 与本 README 的“许可未核实”为准（R12 未改生成文件）。

## 八个阶段在做什么

### 1. 数值基准（`numerical_benchmark/`）

| 基准 | 检验的命题 |
| --- | --- |
| `analytic_vs_dop853` | 分段解析推进与独立 ODE 积分器在同一 ODE 上一致（7 个浓度 × 4 个时长） |
| `compositional_invariance` | 恒定暴露拆成 2/3/4/8/16/64 段后终态不变 |
| `boundary_semantics` | 边界上种群连续、浓度与净增长率右连续 |
| `pharmacodynamic_invariants` | ψ(0)=ψmax、ψ(zMIC)=0、ψ→ψmin、单调性，以及教科书式与对数空间式一致 |
| `od_layer_crosscheck` | 解析约束最小二乘与 `scipy.optimize.lsq_linear` 在 200 组随机数据上一致 |
| `log_odds_versus_fraction_form` | 两条代数路径（N/K 分数式与 log-odds 式）给出同一结果 |
| `closed_form_versus_piecewise` | 无药闭式解与单段分段模拟一致 |
| `javascript_cross_check` | 用 CLI 跑同一份加药/稀释/洗脱方案，逐点比对轨迹 |

`javascript_cross_check` 在没有 Node.js 时标记为跳过而不是失败。它解析 CLI 导出的轨迹 CSV，并剥掉导出器为防公式注入加的前导单引号。

### 2. 独立拟合与可识别性（`identifiability/`）

拟合使用 `scipy.optimize.minimize(L-BFGS-B)` 多起点，OD 干扰参数 `baselineOd`、`scaleOd` 在每次目标函数评价时解析求解。这与 JavaScript 的「差分进化 → Nelder–Mead」是不同算法，因此两者收敛到同一点本身就是证据。

**训练集与开发集各拟一次。** 训练集 352 个观测给出主估计；开发集（`role = validation` 的 176 个观测、4 条留出曲线）用同一个独立拟合器再拟一次，完全不读取训练集的参数、初值或 JavaScript 记录。两个参数向量的差异度量的是整条曲线层面的可迁移性，而不是优化器行为。只用训练集拟合、把开发集留给「对照」是一个缺口：它检验的是样本内拟合，不是跨曲线复现。

可识别性分三层报告，故意不混为一谈：

1. **局部几何**：归一化预测雅可比（每个扰动点重新 profile 干扰参数）的秩、奇异值、条件数、相关矩阵。
2. **轮廓支持**：固定一个参数、重优化其余参数，用 95% 似然比阈值 `0.5·χ²₁(0.95) = 1.920729410347062` 取交叉点，再用 `brentq` 求根。
3. **估计量精度**：逆信息矩阵给出的线性化标准误，仅作粗略对照。

三层会给出不同答案，这正是需要并列报告的原因。真实训练残差的 lag-1 自相关均值为 `0.78`、合并 Durbin–Watson 为 `0.39`，说明 iid 高斯似然偏乐观——这一点在报告中显式标注，而不是被区间宽度掩盖。

### 3. 模拟参数恢复（`parameter_recovery/`）

五个情景：注册表名义值、慢生长、快生长低密度、三倍噪声、以及一个**标注为 stress** 的曲线随机截距误设情景。每个情景 16–24 次重复，固定种子。

记录偏差、相对偏差、RMSE、均值标准误、以及两种区间的覆盖率（重优化 / 仅网格）。报告同时给出覆盖率的蒙特卡洛标准误，避免把 24 次重复的 `22/24` 读成「91.7% 覆盖率」。

### 4. 覆盖率校准（`parameter_recovery/coverage.py`）

95% 轮廓似然区间是渐近结论：它把似然比统计量对照 `χ²₁(0.95) = 3.841`。在有限样本下这个参考分布只是近似，所以「名义 95%」是否真的覆盖 95% 必须实测，不能假定。

这个阶段用两批**互不重叠**的模拟数据做这件事：

- **校准集**（3600 个数据集，种子 `90261202`）：只用来估计真值处的似然比分布，也就是有限样本阈值；
- **验证集**（3600 个数据集，种子 `20261202`）：只用来报告覆盖率。

同一批数据既校准又评估会让结论循环，这个拆分是结果可信的前提。

设计是 6 个真值 × 3 个噪声水平 × 每单元 200 次重复 = 3600 个数据集，每个数据集 8 条曲线 × 44 个时间点（352 个观测）。同时比较三种阈值：

| 阈值 | 定义 | 依据 |
| --- | --- | --- |
| 渐近 | `0.5·χ²₁(0.95) = 1.9207` | 项目默认，也是 JavaScript 使用的阈值 |
| 有限样本 | `0.5·F(0.95; 1, n−p)` | 高斯模型的精确参考，确定性、无估计误差 |
| 经验矩校准 | `0.5·mean(2Δℓ)·χ²₁(0.95)` | 仅作对照，**不推荐** |

结果：渐近阈值覆盖率 `0.9475`（Wilson `[0.942, 0.952]`），F 阈值 `0.9483`（`[0.943, 0.953]`），两者都覆盖名义 0.95。F 阈值把点估计往上推了一点，方向与理论一致。

经验矩校准是这次的一个**否定结果**：换一批种子，真值处的 2Δℓ 均值在 `0.97–1.01`、p95 在 `3.65–3.96` 之间摆动，用样本内矩去校准阈值，引入的抽样误差和它想修正的偏差同量级；本例中它把区间改窄，覆盖率反而降到 `0.945`。结论是不要用样本内分位或矩去「凑」覆盖率，用确定性的 F 阈值。

一个必须写清楚的教训：**540 个数据集（18 单元 × 30 次）的标准误约 0.009，单点覆盖率 0.9407 与 0.95 的 Wilson 区间仍然重叠。** 早期版本在同一规模报告 0.919（Wilson [0.892, 0.939]，不含 0.95）；当前实现修正了单侧区间计数（log10 N0 有 7 个开区间曾被误记为未覆盖），同一设计下为 0.9407，扩大到 3600 数据集为 0.9475。报告里用同一批种子在 540 / 1080 / 1800 / 3600 四个规模上重算，让这一点可见。

区间在参数边界处可能仍低于阈值，此时该侧是**开**的：区间向边界外延伸，而不是在边界处截断。覆盖率按单侧区间计数；把这类样本记成「未覆盖」会系统性压低覆盖率，这是报告口径错误，不是方法问题。

### 5. 实验设计（`experimental_design/`）

把 OD 预测雅可比按生物参数 `(ψmax, log10 N0)` 与干扰参数 `(b, s)` 分块，用 Schur 补得到剖面 Fisher 信息：

```text
I_prof = JθᵀJθ − JθᵀJη (JηᵀJη)⁻¹ JηᵀJθ
```

在该信息下做 Fedorov 交换式贪心 D-最优选点。结果（σ=0.004、8 条曲线、拟合点处评估）：

| 设计 | 点数 | D-效率 | SE(ψmax) | SE(log10 N0) |
| --- | --- | --- | --- | --- |
| 全网格（0–22 h 每 0.5 h，含 t=0） | 45 | 1.00 | 0.00425 | 0.0444 |
| 均匀 12 点 | 12 | 0.253 | 0.00855 | 0.0889 |
| 12 点 D-最优 | 12 | **0.500** | 0.00610 | 0.0641 |
| 仅前 6 h 的 12 点 | 12 | `7.9e-8` | 2.36 | 409 |

两个值得注意的结论：同样 12 个采样点，D-最优比均匀取点信息高一倍；而**只在前 6 小时密集采样几乎不提供关于 log10 N0 的信息**，因为缺少后期平台点就无法把 `scaleOd` 与初始密度分开。D-最优选中的时刻是 `t=0, 0.5, 9–12, 21–22`——两端定尺度、中段定增长率。

### 6. 外部数据集验证（`external_validation/`）

前面的阶段都在仓库自带的同一份数据上做。这个阶段换一份**独立发表**的 BW25113 数据：Zhang、Sawamura 与 Ying 的 Figshare 31239436（数据集文件 `metadata.source.authors` 仍记为 Aida 与 Ying，见 `docs/data-inventory-accuracy.md` §3.4；许可未核实：Figshare API 元数据为 null，DataCite 记录 CC BY 4.0，见 `docs/data-license-note.md`），5 种化学成分明确培养基、43 条曲线、1,733 个观测（12 / 12 / 7 / 6 / 6 条）。同菌株、不同培养基化学组成，可以直接检验「仓库里的标定是菌株性质还是这批数据的性质」。

每种培养基留 2 条作留出曲线，其余作训练曲线（12 条曲线的培养基为 10+2；7 条为 5+2；6 条为 4+2）。留出 RMSE 在冻结全部训练参数后计算，不重新校准 `b`、`s`。同时把每条曲线**单独**再拟一次，用来把「生长律不对」和「重复曲线不一致」这两种失败分开——它们要用完全不同的办法修。

| 培养基 | 曲线数 | 起始离散 | 逐曲线 RMSE | 合并 RMSE | 合并/逐曲线 | 随机效应 ψmax | I² | 判定 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `SW_c00003` | 12 | 0.5 h | 0.0203 | 0.0238 | 1.17 | 0.657 ± 0.011 | 0.00 | 合并有效 |
| `SI_c00003` | 12 | 0.5 h | 0.0210 | 0.0327 | 1.56 | 0.178 ± 0.002 | 0.00 | 合并有效 |
| `LE_c00187` | 7 | 0.5 h | 0.0275 | 0.0330 | 1.20 | 0.450 ± 0.016 | 0.73 | 合并有效 |
| `LE_c00115` | 6 | 2.5 h | 0.0147 | 0.1096 | 7.46 | 0.491 ± 0.023 | 0.97 | **批次效应** |
| `LE_c00113` | 6 | 3.5 h | 0.0106 | 0.1500 | 14.20 | 0.443 ± 0.036 | 0.98 | **批次效应** |

三个结论：

- **生长律够用。** 逐曲线单独拟合时，5 种培养基的 macro RMSE 全部在 `0.011–0.027`。没有任何一种培养基需要换模型形式。
- **合并拟合的前提被破坏。** 两种失败培养基的重复曲线起始时间相差 2.5–3.5 h（明显分成两簇，像是两个接种批次），而合并拟合要求所有曲线共用一套 `(ψmax, log10 N0)`。前提不成立，残差就放大到逐曲线水平的 7.5–14.2 倍（表中 7.46 / 14.20）；离散 ≤0.5 h 的三种培养基比值只有 1.17–1.56。
- **加滞后参数救不了。** 这是被显式检验并否定的方案：把模型扩成 `(ψmax, log10 N0, λ)` 重新拟合，合并残差从 `0.104 → 0.104`、`0.168 → 0.168`，几乎没有变化。因为滞后是**逐曲线**的，条件层面加一个 λ 仍然强制所有曲线共用一个 λ，与数据冲突。

### 7. 重复曲线分析（`replicates/`）

前面所有阶段都只用 `Cond00003` 的 12 条曲线。源数据（Aida & Ying 2025，Figshare 28342064）同一条件实际有 540 条，其中 504 条可用。这个阶段把全部重复纳入，做逐曲线拟合 + 随机效应合并。

数据真实性由构建脚本保证：源文件 MD5 与 Figshare API 一致、SHA-256 与仓库 `acquisition.json` 一致、12 条 canonical 曲线的 528 个观测逐点一致（最大差异 0）。

| 数据 | 曲线数 | ψmax | SE(ψmax) | 相对 8 条 |
| --- | ---: | ---: | ---: | ---: |
| canonical 训练集 | 8 | 0.42305 | 0.00871 | — |
| 全数据 | 12 | 0.42334 | 0.00716 | −17.9% |
| 重复曲线（随机效应） | 490 | 0.42371 | 0.00115 | −86.8% |

点估计只动 0.15%，标准误降 6.8 倍。逐曲线 ψmax 的曲线间 SD 是 `0.028`，I²=`0.998`——异质性真实存在，随机效应把它保留在区间里，而不是当作独立重复抹掉。

**关键区分**：`0.0012` 是**条件均值**的精度；单条新曲线的预测不确定度应取曲线间 SD（约 `0.028`），大 25 倍。把两者混用会得出「单条曲线也能精确到 0.001」的错误结论。

数据选择规则、校验记录和限制写在 `datasets/figshare-cond00003-replicates-v1/README.md`。

### 8. 跨轮次批次效应（`batch_effect/`）

第 7 阶段把轮内标准误压到 `0.0012`，但这个数字**不是参数精度**。同一轮内的曲线共享一个批次偏移，偏移不随曲线数缩小。`Cond00007` 在三个轮次都有曲线（Round01 12 条、Round03 48 条、Round04 504 条），培养基组成相同，是唯一能同时测轮间与轮内方差的地方。

| 轮次 | 曲线数 | ψmax | 轮内 SD | 随机效应 | 轮内 SE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Round01 | 12 | 0.37808 | 0.01532 | 0.37807 | 0.00376 |
| Round03 | 48 | 0.44814 | 0.04856 | 0.44802 | 0.00438 |
| Round04 | 504 | 0.47365 | 0.07833 | 0.47353 | 0.00226 |

三层方差分解（ψmax）：

| 层级 | SD | 方差占比 |
| --- | ---: | ---: |
| 轮间（批次） | 0.0494 | 30.0% |
| 轮内曲线间（生物学/微环境） | 0.0754 | 69.9% |
| 曲线内（测量误差） | 0.0025 | 0.1% |

成对差异全部显著：Round01 vs Round03 `0.070`（z=12.1）、Round01 vs Round04 `0.095`（z=21.8）、Round03 vs Round04 `0.026`（z=5.2）。

三个量必须分开：

- **轮内均值精度** `0.0025`：504 条曲线买到的。
- **轮间 SD** `0.0494`：批次效应，加曲线买不到。
- **曲线间 SD** `0.0754`：单条曲线的真实离散，预测新曲线时用。

**曲线间变异（69.9%）比轮间（30.0%）还大**，测量误差只占 0.1%。精度的最大瓶颈不是测量、不是算法、也不只是批次，而是**同一条件下曲线之间的生物学/微环境差异**。

ψmax 与 N0 沿共线方向滑动（Round01：ψ=0.378、N0=5.17；Round04：ψ=0.474、N0=4.12），所以轮间任何微小偏移都会让 ψ 估计滑 25%。

数据与校验记录见 `datasets/figshare-cond00007-cross-round-v1/README.md`。

### 随机效应：把「一套参数」换成「逐曲线 + 合并」

`models/curve_meta.py` 做两件事：逐曲线独立拟合，得到 `(ψ_i, N0_i)` 与各自的局部标准误；再用随机效应把它们合成条件层面的估计，把曲线间方差保留在不确定性里。

同时实现两个 τ² 估计量和两种区间：

| 方法 | τ² | 区间 | 用途 |
| --- | --- | --- | --- |
| DerSimonian–Laird | 矩估计 | 正态（z=1.96） | 报告用。不依赖逐曲线方差是否准确 |
| REML + HKSJ | 限制最大似然 | t 分位（k−1 自由度） | 对照。修小样本覆盖，但要求逐曲线方差已校准 |

报告仍以 DL 为主，原因写在代码注释里：HKSJ 的宽度取决于逐曲线标准误，而真实数据里单条曲线可能有失拟，标准误会被高估（实测离散因子 `q≈0.2`），此时 HKSJ 反而给出过窄的区间。模拟数据里模型正确、方差校准，HKSJ 才成立。

真值已知的模拟（条件均值 `ψmax=0.45`、每个水平 5000 次重复）：

| 曲线间 SD τ | 合并 RMSE | 随机效应 RMSE | RMSE 比 | DL 覆盖 | REML-HKSJ 覆盖 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0.0067 | 0.0068 | 0.99 | 0.954 | 0.947 |
| 0.08 | **0.1455** | **0.0397** | **3.7** | 0.858 | **0.953** |
| 0.16 | 0.2194 | 0.0751 | 2.9 | 0.818 | 0.936 |

`τ=0` 的对照组是关键：此时两者等价（RMSE 比 `0.99`），说明随机效应不是无条件更好。在实测的 `τ≈0.08` 下，合并估计偏差是真值的 **27.8%**，随机效应把偏差压到 `−0.0009`，RMSE 降低 **3.7 倍**。

覆盖是另一件事：DL 在 k=4 时低估 τ²，覆盖只有 `0.858`；REML + HKSJ 是 `0.953`。它修的是可靠性，不是精度——两者不能混为一谈。

### 精度还剩多少空间：曲线数

固定 `τ=0.08`，每个规模 800 次重复：

| 曲线数 k | ψmax 平均标准误 | 相对 4 条曲线的降幅 |
| ---: | ---: | ---: |
| 6 | 0.0313 | 16.8% |
| 8 | 0.0274 | **27.2%** |
| 12 | 0.0230 | **38.9%** |

标准误按 `1/√k` 下降，这是设计收益，不是估计量收益。两者叠加才是最终精度：估计量把偏差从真值的 27.8% 压到接近 0，曲线数决定还能再收紧多少。

在真实数据上验证同一结论：8 条训练曲线（352 观测）的线性化 `SE(ψmax)` 是 `0.00871`，把 4 条开发曲线一起用（12 条、528 观测）后降到 `0.00716`，降幅 `17.9%`，与 `1/√1.5 = 0.816` 的理论值 `0.821` 吻合。点估计从 `0.42305` 变到 `0.42334`（相对差 `0.07%`），说明收益来自样本量而不是换了估计量。`results/summary.md` 第 2 节的「全数据拟合」报告的就是这个：验证仍用 8 条，部署用 12 条，两个数字分开写。

还有两个被数据否定的方向，记下来避免重复尝试：

- **GLS-AR(1)**：在 AR(1) 模拟里能把 ψmax 的 RMSE 降 `6.6–10%`，但真实残差不是纯 AR(1)。用 GLS 参数预测留出集，macro RMSE 反而比 OLS 差 `12.1%`，所以不采用。
- **混合效应（共享 ψmax、逐曲线 N0）**：逐曲线拟合显示 ψmax 的曲线间 CV 只有 `1.85%`，N0 有 `0.29 log10` 的差异；但把 N0 放开后 ψmax 几乎不动（`0.4229` vs `0.4231`），留出预测差 `0.95%`，没有收益。

两个否定结果说明同一件事：当前 `0.0087` 的标准误不是估计量低效造成的，而是这条数据的信息量决定的。要再降一档，只能加曲线数、降观测噪声，或独立测 N0 来打破 `ψmax` 与 `log10 N0` 的 `-0.994` 共线。

外部数据集因此从每培养基 6 条扩到**最多 12 条**（`SW` 与 `SI` 各 12 条，`LE_c00187` 7 条，两个 `LE` 只有 6 条可用），观测数从 1,163 增到 1,733。`SW` 的 ψmax 标准误从 `0.017` 降到 `0.011`，`SI` 从 `0.003` 降到 `0.002`。

`ψmax` 跨培养基从 `0.1793` 到 `0.6628`（逐曲线中位数，中位 `0.4419`，相对跨度 `1.09`）。这是培养基的性质，不是估计误差——「BW25113 的 ψmax 是 0.423」只在原条件下成立。

数据的选择规则写在 `validation/datasets/figshare-ecoli-bw25113-defined-media-v1/README.md`，其中一条值得单独说：**按是否真的生长筛培养基**。源数据里有大量 24 小时几乎不动的曲线，拟合它们会得到很小的残差，却什么也没证明。

## 与 JavaScript 实现的关系

| 项 | JavaScript | 本程序 |
| --- | --- | --- |
| 语言/运行时 | Node 20.19+ / 浏览器 | Python 3.12（基线环境 3.12.7；`requirements.txt` 兼容 3.10+，`python-reproduce` 安装 `requirements-lock.txt` 的 3.12.7 精确版本，`validate-python` 使用 `requirements.txt`） |
| 优化器 | 自研有界 DE → Nelder–Mead | SciPy L-BFGS-B 多起点 |
| 线性代数 | 手写对称特征分解 | NumPy `eigh` / `slogdet` |
| 约束最小二乘 | 候选枚举 | 解析活动集 + `lsq_linear` 对照 |
| 轮廓求根 | 网格 + 二分/线性插值 | `brentq` |
| 数据来源 | 同一份 `data/` 规范数据与注册表 | 同左（只读） |

两条实现都不修改 `src/`、`data/` 或构建产物；本目录不进入 `dist/core` 与 `dist/web`。

## 复现性

- 所有随机性来自显式种子：恢复实验用 `base_seed + 1000·crc32(scenario) + replicate`，不用进程级随机化哈希。
- 结果 JSON 记录 Python / NumPy / SciPy 版本与仓库提交号。
- 基线验证环境为 Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4，精确版本见 `validation/requirements-lock.txt`；R07 报告证据包在同一套 Python 3.12.7 栈生成（见 `docs/R07-optimization.md` §十；zip 的 `launcher.json`、11 个阶段 `config.json`、`inspection/README-REPORT.md` 第 15–20 行记录一致）。Python 3.13.12 / numpy 2.5.5 / scipy 1.18.1 / pandas 3.1.2 / pytest 8.4.2 / Node 22.23.4 属于 archived primary simulation / earlier validation manifest（论文 §4a；`inspection/evidence/validation-all/run_manifest.json`）与预同步基线检查环境（`inspection/evidence/baseline-state.md` 第 5–6 行；`acceptance-ledger` L01–L08、L11–L27），不是 R07 证据包环境。
- 同一软件栈上重跑得到逐位相同的数值；跨 SciPy 版本末位可能变化，`results/summary.md` 中的比对阈值按 `1e-3` 相对差设计，留出余量。

## 局限（必读）

1. 数值一致不等于科学有效。跨实现一致只说明同一组方程被正确实现，不说明方程本身适合某个菌株或条件。
2. 轮廓区间以同方差高斯残差为条件。真实残差存在正自相关，因此 iid 区间偏乐观；AR(1) 敏感性分析在 JavaScript 的 `precision` 预设中，本程序未重复实现，只报告了自相关诊断。
3. 参数恢复的生成模型与拟合模型同构，因此它度量估计量行为，不度量模型误设。误设只出现在标注为 `stress` 的情景。
4. 实验设计在单一参数向量处评估，是局部结论；若真实参数远离该点，最优时刻可能改变。
5. 本程序不检验 UI、存储、Worker、复算包等应用层契约——那些仍由 JavaScript 测试覆盖。
6. 外部验证只用 5 种化学成分明确的培养基、单一温度、单一板型。它证明了「ψmax 随培养基变化」「重复曲线不一致时合并拟合有偏」和「随机效应能消除这个偏差」，没有证明对其他菌株、其他培养方式或加药条件成立。默认的 DL 区间在 k=4 时覆盖只有 `0.858`，不要把它当作 95% 保证；HKSJ 能修到 `0.953`，但要求逐曲线方差已校准，真实数据不满足。

## English summary

This directory is an independent Python re-implementation of the Ecolab scientific core, written from the published equations rather than translated from the JavaScript. It exists to test cross-language and cross-library reproducibility: the analytic advance is compared against DOP853 integration and against the JavaScript CLI trajectory (agreement to `4.4e-15` log10); the latent model is refitted with SciPy L-BFGS-B twice — once on the 352 training observations (agreement with the recorded JavaScript estimates to `5.7e-7` / `5.4e-7` relative on `psiMax` / `log10 N0`, macro RMSE `3.8e-9`) and once on the 176 held-out development observations, with no shared starting values or recorded parameters; 95% profile-likelihood intervals are recomputed with root refinement (agreement `≤1.1e-6`); parameter recovery is measured on synthetic data with known truth; the nominal 95% coverage of those intervals is calibrated on 3600 simulated datasets and then measured out of sample on 3600 more with independent seeds, comparing the asymptotic `chi2` threshold against a finite-sample `F` reference; a profiled Fisher-information D-optimal design is computed for the sampling times; and the same model is refitted to a second, independently published BW25113 dataset across five chemically defined media (43 curves, 1,733 observations), leaving two held-out curves per medium and the rest for training (10+2, 10+2, 5+2, 4+2, 4+2). That external stage refits every curve on its own as well as pooled, and shows the growth law is adequate everywhere (`0.011–0.027` OD per curve) while pooled fitting fails only in the two media whose replicate curves start 2.5–3.5 h apart (`7.5–14.2x` the per-curve residual). Adding a lag parameter was tested and rejected: it leaves the pooled residual unchanged at `0.104` and `0.168`, because the lag is curve-specific rather than condition-specific. Random-effects pooling of the per-curve estimates removes the resulting bias — in a 5000-replicate simulation at the observed between-curve spread of `tau = 0.08`, the pooled estimate is off by 27.8% of the truth while the random-effects estimate is off by 0.2%, with a 3.7x lower RMSE; at `tau = 0` the two are equivalent, so the gain is not unconditional. Interval reliability is a separate axis: DerSimonian–Laird covers `0.858` at `k = 4` while REML with a Hartung-Knapp-Sidik-Jonkman interval covers `0.953`. Precision beyond that is a design lever, not an estimator one — standard error falls as `1/sqrt(k)`, giving a 27.2% reduction at eight curves and 38.9% at twelve. `psiMax` ranges from `0.1793` to `0.6628` across media (median `0.4419`, relative spread `1.09`), so it is not a strain constant. Passing these checks supports numerical and statistical reproducibility only — not condition matching, experimental generalisation, or clinical validity. Coverage numbers are conditional on the stated design and do not transfer to other sampling schemes.
