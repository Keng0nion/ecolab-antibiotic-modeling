# 独立 Python 验证程序

Ecolab 的科学计算核心用原生 JavaScript 实现，测试也在 JavaScript 内完成。同一份实现既写代码又写测试，无法回答一个问题：**换一种语言、换一套数值库、换一个优化器，结果还成立吗？**

本目录是回答这个问题的第二实现。它不导入、不执行、不翻译 `src/` 下的任何 JavaScript，而是从公开的模型方程重新写一遍，再用数值比对、独立拟合、模拟参数恢复、轮廓似然和实验设计去检验。

## 结论先行

| 检验 | 结果 |
| --- | --- |
| 解析解 vs DOP853 数值积分 | 最大偏差 `1.5e-12` log10 |
| 本实现 vs JavaScript 轨迹（含加药/稀释/洗脱） | 最大偏差 `4.4e-15` log10 |
| 独立拟合 ψmax / log10 N0 | 与仓库记录值相对差 `6.5e-7` / `6.2e-7` |
| 独立拟合 macro RMSE | 相对差 `4.4e-9` |
| 95% 轮廓似然区间 | 与 JavaScript 端点相对差 `≤1.1e-6` |
| 局部相关（ψmax 与 log10 N0） | `-0.993658`，与 JavaScript `-0.99365846` 一致 |
| 模拟参数恢复（4 个主情景） | 偏差 `<1.1%`，重优化区间覆盖率 `19/20`–`24/24` |

同时它复现并量化了原项目自己记录的一个陷阱：**只用网格线性插值取轮廓端点会把区间压窄约 10 倍**。真实数据上 ψmax 的网格端点给出 `[0.42162, 0.42454]`（±0.35%），二分求根后是 `[0.40797, 0.43892]`（±3.7%）；模拟数据上网格端点覆盖率只有 `5/24`，求根后是 `22/24`。

## 这不是什么

- 不是条件匹配的实验验证。菌株、培养基、温度、接种史的匹配问题一条都没有被解决。
- 不是覆盖率证明。参数恢复的覆盖率带蒙特卡洛误差（n=24 时约 ±0.045），只能作为一致性检查。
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
│   └── profile.py          独立拟合 + 轮廓似然 + 二分求根
├── datasets/
│   ├── canonical.py        读取仓库规范 OD600 数据并按角色拆分
│   ├── synthetic.py        已知真值的合成数据生成器
│   └── reference.py        读取版本化示例中的 JavaScript 记录值
├── numerical_benchmark/    数值基准与跨语言比对
├── parameter_recovery/     模拟参数恢复（偏差/RMSE/覆盖率）
├── identifiability/        雅可比秩/条件数/相关性、轮廓区间、残差自相关
├── experimental_design/    剖面 Fisher 信息与 D-最优采样时刻
├── tests/                  pytest 套件（64 项）
├── results/                最近一次运行的 JSON 与 Markdown 报告
├── requirements.txt
└── run_validation.py       统一入口
```

## 快速开始

```bash
python -m pip install -r validation/requirements.txt

# 全部阶段，约 20 秒
python validation/run_validation.py all

# 只跑某一阶段
python validation/run_validation.py benchmark
python validation/run_validation.py identifiability
python validation/run_validation.py recovery
python validation/run_validation.py design

# 快速冒烟（减少重复次数）／只打印不写文件
python validation/run_validation.py all --quick
python validation/run_validation.py all --no-write

# 测试
python -m pytest validation/tests
```

`results/summary.md` 是自动生成的完整报告，`results/*.json` 是机器可读的明细。

## 四个阶段在做什么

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

可识别性分三层报告，故意不混为一谈：

1. **局部几何**：归一化预测雅可比（每个扰动点重新 profile 干扰参数）的秩、奇异值、条件数、相关矩阵。
2. **轮廓支持**：固定一个参数、重优化其余参数，用 95% 似然比阈值 `0.5·χ²₁(0.95) = 1.920729410347062` 取交叉点，再用 `brentq` 求根。
3. **估计量精度**：逆信息矩阵给出的线性化标准误，仅作粗略对照。

三层会给出不同答案，这正是需要并列报告的原因。真实训练残差的 lag-1 自相关均值为 `0.78`、合并 Durbin–Watson 为 `0.39`，说明 iid 高斯似然偏乐观——这一点在报告中显式标注，而不是被区间宽度掩盖。

### 3. 模拟参数恢复（`parameter_recovery/`）

五个情景：注册表名义值、慢生长、快生长低密度、三倍噪声、以及一个**标注为 stress** 的曲线随机截距误设情景。每个情景 16–24 次重复，固定种子。

记录偏差、相对偏差、RMSE、均值标准误、以及两种区间的覆盖率（重优化 / 仅网格）。报告同时给出覆盖率的蒙特卡洛标准误，避免把 24 次重复的 `22/24` 读成「91.7% 覆盖率」。

### 4. 实验设计（`experimental_design/`）

把 OD 预测雅可比按生物参数 `(ψmax, log10 N0)` 与干扰参数 `(b, s)` 分块，用 Schur 补得到剖面 Fisher 信息：

```text
I_prof = JθᵀJθ − JθᵀJη (JηᵀJη)⁻¹ JηᵀJθ
```

在该信息下做 Fedorov 交换式贪心 D-最优选点。结果（σ=0.004、8 条曲线、拟合点处评估）：

| 设计 | 点数 | D-效率 | SE(ψmax) | SE(log10 N0) |
| --- | --- | --- | --- | --- |
| 全网格（0.5–22 h 每 0.5 h） | 45 | 1.00 | 0.00425 | 0.0444 |
| 均匀 12 点 | 12 | 0.253 | 0.00855 | 0.0889 |
| 12 点 D-最优 | 12 | **0.500** | 0.00610 | 0.0641 |
| 仅前 6 h 的 12 点 | 12 | `7.9e-8` | 2.36 | 409 |

两个值得注意的结论：同样 12 个采样点，D-最优比均匀取点信息高一倍；而**只在前 6 小时密集采样几乎不提供关于 log10 N0 的信息**，因为缺少后期平台点就无法把 `scaleOd` 与初始密度分开。D-最优选中的时刻是 `t=0, 0.5, 9–12, 21–22`——两端定尺度、中段定增长率。

## 与 JavaScript 实现的关系

| 项 | JavaScript | 本程序 |
| --- | --- | --- |
| 语言/运行时 | Node 20.19+ / 浏览器 | Python 3.10+ |
| 优化器 | 自研有界 DE → Nelder–Mead | SciPy L-BFGS-B 多起点 |
| 线性代数 | 手写对称特征分解 | NumPy `eigh` / `slogdet` |
| 约束最小二乘 | 候选枚举 | 解析活动集 + `lsq_linear` 对照 |
| 轮廓求根 | 网格 + 二分/线性插值 | `brentq` |
| 数据来源 | 同一份 `data/` 规范数据与注册表 | 同左（只读） |

两条实现都不修改 `src/`、`data/` 或构建产物；本目录不进入 `dist/core` 与 `dist/web`。

## 复现性

- 所有随机性来自显式种子：恢复实验用 `base_seed + 1000·crc32(scenario) + replicate`，不用进程级随机化哈希。
- 结果 JSON 记录 Python / NumPy / SciPy 版本与仓库提交号。
- 同一软件栈上重跑得到逐位相同的数值；跨 SciPy 版本末位可能变化，`results/summary.md` 中的比对阈值按 `1e-3` 相对差设计，留出余量。

## 局限（必读）

1. 数值一致不等于科学有效。跨实现一致只说明同一组方程被正确实现，不说明方程本身适合某个菌株或条件。
2. 轮廓区间以同方差高斯残差为条件。真实残差存在正自相关，因此 iid 区间偏乐观；AR(1) 敏感性分析在 JavaScript 的 `precision` 预设中，本程序未重复实现，只报告了自相关诊断。
3. 参数恢复的生成模型与拟合模型同构，因此它度量估计量行为，不度量模型误设。误设只出现在标注为 `stress` 的情景。
4. 实验设计在单一参数向量处评估，是局部结论；若真实参数远离该点，最优时刻可能改变。
5. 本程序不检验 UI、存储、Worker、复算包等应用层契约——那些仍由 JavaScript 测试覆盖。

## English summary

This directory is an independent Python re-implementation of the Ecolab scientific core, written from the published equations rather than translated from the JavaScript. It exists to test cross-language and cross-library reproducibility: the analytic advance is compared against DOP853 integration and against the JavaScript CLI trajectory (agreement to `4.4e-15` log10); the latent model is refitted with SciPy L-BFGS-B (agreement with the recorded JavaScript estimates to `~6e-7` relative); 95% profile-likelihood intervals are recomputed with root refinement (agreement `≤1.1e-6`); parameter recovery is measured on synthetic data with known truth; and a profiled Fisher-information D-optimal design is computed for the sampling times. Passing these checks supports numerical and statistical reproducibility only — not condition matching, experimental generalisation, coverage guarantees, or clinical validity.
