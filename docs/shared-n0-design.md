# 共享接种量（N0）：前提核查与预注册协议（B10）

**状态：前提核查已完成，预注册已提交，似然比检验未运行。**
本文件在写任何拟合代码之前提交。下方阈值与判定规则在看到检验数值之后**不得修改**。

---

## 1. 前提核查：论文说的是"一个冷冻菌种"吗？

**不是。** 这一条必须在跑检验之前说清楚，因为它决定了后面那个检验在问什么。

数据论文（Aida & Ying, *Scientific Data*, `10.1038/s41597-025-05356-3`）方法学 **"Bacterial strain and stock preparation"** 一节逐字原文：

> "The wild-type *E. coli* strain BW25113 provided by the National BioResource Project (National Institute of Genetics, Shizuoka, Japan) was used. **Over a hundred stocks of *E. coli* derived from the same culture were prepared to reduce experimental errors.** *E. coli* was cultured in 5 ml of M63 minimal medium in the test tube using a bioshaker (BR23-PF, Taitec) at 200 rpm and 37 °C and transferred to 5 mL of fresh M63 medium when it reached the exponential growth phase (optical density at 600 nm = 0.01 ~ 0.1). A 60% glycerol solution was added to the culture at a final concentration of 15% and mixed. Finally, the mixture was dispensed into 1.5 mL microtubes (Watson) at a volume of 60 μL and stored at −80 °C. **These *E. coli* stocks were used once in each growth assay, and the remaining culture was discarded.**"

同节 **"Growth assay"** 一步：

> "(b) The *E. coli* stocks were inoculated into these media with a dilution rate of 1,000-fold in a 5 mL tube (Watson)."

### 1.1 这三句话说的是什么

| 共享的 | 不共享的 |
| --- | --- |
| **母液**（"derived from the same culture"） | **分装管**（"over a hundred stocks"） |
| **稀释倍数**（1,000 倍） | 每管各自的冻融历史（每管只用一次，剩余丢弃） |
| 菌株（BW25113，单一来源） | 每管的活菌计数（论文未报告 CFU） |

所以：**"一个冷冻菌种"这个说法是错的。** 事实是"一个母培养物分装成一百多管，每管只用一次"。母液相同意味着名义接种量相同；分装一百多管意味着**管间活菌数有独立变异**，而论文没有给出任何 CFU 数据来约束这个变异。

### 1.2 因此本任务的检验换了含义

原来的说法（"共享 N0 是一个结构性约束"）建立在一个不存在的前提上。但检验本身仍然值得做，只是问题变成：

> **尽管菌种来自一百多管独立分装，有效接种量 N0 在统计上是否可以被视为跨轮次相同？**

这个问题有两面：

- 若**不能拒绝**共享 N0 → 分装管间的活菌数差异小到在这批数据里看不出来。共享 N0 可以作为**经验性**约束使用，但它的依据是数据，不是实验设计。
- 若**拒绝**共享 N0 → 轮次之间的差异在数据里真实存在，与"一百多管分装"这个事实一致。此时按协议退回 B2a（外部 N0 信息），因为 B2a 的前提是 N0 可独立测量，而这批数据没有 CFU。

**无论哪个结果，都不能说"论文说只有一个菌种所以 N0 应当共享"。** 这句话是假的。

### 1.3 顺带记下的一条：菌种携带会污染"零浓度"

同一节 **"Medium composition and preparation"** 里还有一句，与 B11 的零值处理直接相关：

> "The minimum concentration of these compounds was generally set to zero, and the maximum concentration was determined individually from the literature, laboratory manuals, and prior experiments. **Note that the minimum concentration of some compounds was not set to zero due to transfer from the *E. coli* stocks.**"

也就是说：组成矩阵里那些"最小浓度不为零"的组分，有一部分不是设计出来的，而是**接种时从菌种管带进来的**。B8 §7 记录的 3 427 个零单元格与 126 个不同正浓度值里，至少有一部分"最小值"是携带污染，不是实验因子。B11 的零值处理必须写明这一点。

## 2. 数据与模型（沿用项目自己的观测模型，不另立一套）

| 项 | 规定 |
| --- | --- |
| 数据 | `validation/datasets/figshare-cond00007-cross-round-v1/figshare-cond00007-cross-round-v1.json`，564 条曲线、24 384 条观测；Round01 12 条、Round03 48 条、Round04 504 条 |
| 下载 | **零**。文件已在仓库里 |
| 模型 | `OD600(t) = b + s · f(t)`，`f(t) = 1 / (1 + ((1−f0)/f0)·exp(−ψ·t))`，`f0 = 10^(log10 N0 − log10 K)`，`log10 K = 9`（`data/legacy/model-parameters.v1.json` 的固定假设，不拟合） |
| 来源 | 与 `validation/accuracy/n0_information.py`（B2a）**完全相同**的模型，这样两件事的数字可以放在一起读 |
| 每条曲线自由参数 | `ψ`、`b`（基线 OD）、`s`（标度）。`log10 N0` **不**逐曲线自由，它是被检验的结构参数 |
| 残差 SD | `σ = 0.002475`，固定，取 B0 的曲线内测量 SD（`docs/current-precision-status.md` §1.2）。固定 σ 使似然差退化为 `(SSE₀ − SSE₁)/σ²` |
| 拟合方式 | 给定 `log10 N0` 时，`f(t; ψ)` 定下后 `(b, s)` 是线性最小二乘，可解析求解；因此每条曲线只剩一维 `ψ` 搜索（黄金分割）。`log10 N0` 本身做一维剖面似然（粗网格 + 黄金分割细化） |

## 3. 两个模型

- **M0（共享）**：全部 564 条曲线共用一个 `log10 N0`。参数个数 = 1 + 3×564。
- **M1（逐轮）**：每个轮次各自一个 `log10 N0`（3 个）。参数个数 = 3 + 3×564。

M1 按轮次可分离：每个轮次的 `log10 N0` 只由该轮次的曲线决定，所以三次独立的一维剖面。

## 4. 检验与判定（先声明）

- 统计量：`Λ = (SSE₀ − SSE₁) / σ²`，在 M0 下渐近服从 `χ²`，自由度 = 3 − 1 = **2**。
- 显著性水平：**α = 0.01**。题目要求用 Bonferroni 校正后的 p > 0.01 作为"不拒绝"的线；本任务只有**一个**主检验，Bonferroni 对单次检验不改变阈值，故直接取 0.01。若日后加入 K 的同类检验，α 需按检验数拆分，届时重跑而不是沿用 0.01。
- 临界值：`χ²(2)` 在 0.99 分位 = **9.2103**。
- **不拒绝 M0**：`Λ < 9.2103`（等价 p > 0.01）。
- **拒绝 M0**：`Λ ≥ 9.2103`。

## 5. 两个分支各自报告什么

**若 M0 不被拒绝**（按协议）：
1. 报告 M0 下的逐曲线 `ψ`，算三轮的轮内均值；
2. 报告**轮间 ψmax SD**（三轮均值的样本 SD，n−1），与 B0 的 **0.04943** 对照；
3. 只有当轮间 SD 明显下降（判定见 §5.1）才可以说"共享 N0 吸收了部分轮间偏移"。

**若 M0 被拒绝**（按协议）：结论是"轮次之间的差异在数据里是真实的"，**退回 B2a**，并说明 B2a 需要的是可独立测量的 N0（CFU 或接种量记录），而这批数据没有。

### 5.1 轮间 SD 的"明显下降"（先声明，避免事后看图说话）

B0 的 0.04943 是 `Cond00007` 三轮 ψmax 的方差成分估计（`docs/current-precision-status.md` §1.2，三轮 0.37808 / 0.44814 / 0.47365）。

本任务报告的"轮间 SD"定义为**三轮轮内均值 ψ 的样本 SD**，与 B0 的口径不同（B0 是三层方差分解的轮间成分，本任务是三点的样本 SD）。两者不是同一个统计量，**不直接相减**。因此本任务只在**同一口径内**比较：M0 下的三轮均值 SD 与 M1 下的三轮均值 SD 之差。只有该差值 **≥ 20%**（相对 M1）才写"共享 N0 吸收了可观的轮间偏移"。

**不得**把本任务算出的 SD 与 0.04943 直接比较并声称"从 0.0494 降到 X"。口径不同，那样写是错的。B0 的数字只能作为背景引用。

### 5.2 附则：M0 不被拒绝时，必须先问这个检验有没有功效（**加入于运行之前**）

写实现的时候意识到 §5 漏了一种情况，在**尚未运行任何拟合**的前提下补上，因此仍是预注册。

问题：`ψmax` 与 `log10 N0` 的相关是 −0.994（B0）。既然每条曲线的 `ψ`、`b`、`s` 都自由，那么把 `log10 N0` 固定在一个错的值上，`ψ` 可以大幅补偿，残差几乎不变。**如果真是这样，M0 与 M1 的 SSE 会几乎相同，Λ 很小，检验不拒绝——但这不是"N0 共享成立"，而是"这批数据分辨不出 N0"。**

B2a 已经从信息矩阵的角度说过同一件事：N0 与 ψ 共线，外部 N0 的价值在于打破共线。所以这个担心不是臆测。

**先声明的判定顺序：**

1. 先算 Λ，按 §4 判定。
2. **若 M0 不被拒绝**，必须紧接着算 `log10 N0` 的剖面似然区间（M0 下 1 个，M1 下 3 个），显著性水平与主检验一致（`ΔSSE = 9.2103 · σ² ≈ 5.64 × 10⁻⁵`）。
3. 判定：
   - M0 下 `log10 N0` 的 99% 剖面区间**宽度 < 2 个数量级** → 检验有功效，不拒绝 M0 可以读作"共享 N0 与数据相容"。
   - 区间**宽度 ≥ 2 个数量级**（或剖面 SSE 在搜索区间内单调、无内部极小） → 判定为**检验无功效**，结论写"无法区分"，**不得**写"共享 N0 得到支持"。
4. 无论第 3 步结论如何，都要报告 M1 下三轮 `log10 N0` 的点估计与区间，看它们是否也互相重叠到无法分辨。

**这条附则的作用**：防止把"检验没拒绝"当成"假设成立"。在一个 N0 与 ψ 相关系数 −0.994 的系统里，这是最可能发生的误读。

## 6. 次级指标（只报告，不判定）

1. **实际失配量**：M0 与 M1 的逐曲线残差 RMSE（OD 单位），与 σ = 0.002475 比。**如果 Λ 很大但失配量远小于 σ，必须在结论里写明"统计上拒绝、实践上可忽略"**——24 384 条观测配固定 σ 的检验功效极高，几乎必然拒绝任何结构性约束，这是这个检验的已知弱点，不是发现。
2. **M1 的逐轮 `log10 N0` 点估计与剖面似然区间**。
3. **等样本量敏感性**：把 Round04 随机降采样到 12 条（与 Round01 同量），固定种子，重跑 LRT。若结论翻转，说明拒绝由 Round04 的 504 条驱动。

## 7. 明确不做

1. **不改 `src/`**，不改教学核心参数，不改版本号。共享 N0 即使成立也只写进研究报告，**不进引擎**。
2. **不用 B9 的轮次偏移**做任何校正；B9 已判定不施加修正。
3. **不把"论文说一个菌种"当依据**——论文说的是相反的话，见 §1。
4. **不做 CFU 相关推断**：这批数据没有 CFU，N0 只是从 OD 反推的有效参数，与活菌数不是同一个量。

## 8. 输出

- 脚本：`validation/accuracy/shared_n0.py`（纯标准库）
- 数值：`data/derived/accuracy-shared-n0.json`
- 报告：`docs/shared-n0.md`

每个数字带五标：来源、是否已看过、边际/条件、同批/跨批、池内/样本外。

> **勘误块（2026-12-11，V0）** —— 本文用 σ = 0.002475 做检验，该值的含义已判定为**标注错误**：它是三轮 ψmax 随机效应标准误的曲线数加权平均（轮均值标准误，`log10-fold/h`），不是"单曲线拟合残差"，也不是 OD 观测噪声。实测失配残差 0.0078（中位）/ 0.0125（合并），读数噪声上界 0.00129。本文的检验结论（拒绝 M0）在三种 σ 标定下都成立，但**σ 的语义按 `docs/sigma-audit.md` 与 `docs/claims-ledger.md` 的 `within-curve-se` 条为准**，不按本文的措辞。
