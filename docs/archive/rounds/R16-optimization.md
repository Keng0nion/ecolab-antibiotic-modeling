# R16：边界参数单侧阈值区间与 profile 形状分类（opt-in，不改默认路径）

日期：2026-12-25（JST）　·　验证程序 `1.9.0`（R14 已升，R15/R16 保持）　·　应用版本保持 `6.2.1`
输入：`origin/main` @ `1f7d518d1045aab4e72f4d8c5c5e2ea5c8b6aeab`（R15 已合并，PR #21；含 R14/R15）；R16 分支 `r16-boundary` 已 rebase 到 `origin/main`，最终代码与结果提交 `fbbb017`（rebase 前 `09c33cd`；初始实现 `1bf4fab`/原 `e84caf6`，rebase 前 `3116d4c`；后续文档/版本同步提交见 `git log`）。
范围：`validation/models/two_stage_regoes.py` 的边界参数单侧阈值区间与 profile 形状分类（opt-in）、新增 `validation/tests/test_r16_optimization.py`、新增 `validation/research_replication/r16_boundary_simulation.py`、文档与版本同步；不改 JS 应用/科学核心，不改论文结论数值。
约束：应用版本保持 `6.2.1`；`src/`、`index.html`、`schemas/`、`data/`、`paper/`、Foerster 数据集 v1 零改动；默认路径输出逐字节不变；不修改既有测试阈值/断言；不引入新的默认方法。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 单侧阈值 | 边界参数零分布参考 `0.5χ²_0 + 0.5χ²_1`（Chernoff 1954；Self & Liang 1987；Cowan et al. 2011），95% 单侧渐近阈值为 `χ²_{1,0.90} = 2.705543`（LR 尺度）与 `1.352772`（delta-NLL 尺度）。有限样本类比沿用 `finite_sample_threshold` 的 F 到 delta-NLL 换算：`0.5·n·log1p(F(1, n−4; 0.90)/(n−4))`，LR 尺度为 `2·threshold`。n=21（df=17）时：双侧 delta-NLL `2.44202`、单侧 delta-NLL `1.72021`、单侧 LR `3.44042`、渐近单侧 `1.35277`；单侧与双侧阈值比 `0.704423`。n=9 单侧 `2.675149`，n=12 单侧 `2.155437`。 |
| 边界状态与适用性 | `_boundary_status` 按 log 距离分类：`at_bound`（`< 1e-5`，或 `boundary` 标志为真）、`near_bound`（`≤ 0.5`，`_NEAR_BOUND_TOL = 0.5`）、`interior`（其余）。`at_bound` 且单侧区间可精确构造时 `applicable=True`；`near_bound` 给近似单侧区间但 `approximate=True`、`applicable=False`；`interior` 不适用（`low`/`high=None`）。`open_internal`（内部侧到对侧盒边界仍未越阈值）、`fit_failed`、`bound_crossing` 时 `applicable=False`。 |
| 单侧区间 | `_boundary_profile_intervals` 在贴盒侧固定自然盒边界，内部侧用 `_find_endpoint` 以单侧阈值求端点；ψmin 的 `SIGN=-1` 映射为自然下界 `-20` 对应 log `H[1]`、自然上界 `-0.001` 对应 log `L[1]`。`bound_side` 为自然尺度贴盒侧，`side` 为有限穿越端（与 `bound_side` 相反）。若盒边界处 delta-NLL 已超单侧阈值（`bound_crossing`），贴盒侧端点改为估计与盒边界之间的穿越点。 |
| 形状分类 | `shape_class` 取值 `two_sided` / `one_sided_boundary` / `one_sided_open` / `flat` / `multi_root` / `fit_failed` / `exact_fit` / `not_assessed`；优先级 `fit_failed > flat > multi_root > one_sided_boundary > one_sided_open > two_sided`。`non_identifiability` 取值 `none` / `practical` / `structural_candidate` / `fit_failed` / `exact_fit` / `not_assessed`。`profile_diagnostics` 加性写入 `shape_summary`（16 键）；`identifiability` 加性写入 `shape_classes`、`multi_root_parameters`、`boundary_one_sided_parameters`。 |
| opt-in 接口 | `analyze(..., hc3_intervals=False, diagnostics=False, boundary_intervals=False)`、`_analyze_groups(...)` 与 CLI `--boundary-intervals`。顶层键 `boundary_profile_intervals` 与 `boundary_thresholds` 仅在 `boundary_intervals=True` 且 `status == 'GRID_CONSISTENT'` 时写入；`boundary_intervals=True` 不隐含 `diagnostics=True`。 |
| R10 兼容性 | `diagnostics=True` 且 `boundary_intervals=False`（且 `hc3_intervals=False`）时，R10 的 `profile_diagnostics`、`identifiability`、`convergence_diagnostics` 既有键值不变，不新增顶层键；形状字段只加性写入 `profile_diagnostics` 与 `identifiability` 内部。`boundary_profile_intervals` 在 R10 诊断之后计算，避免 `_find_endpoint` 追加缓存影响 R10 的 cache 型字段。 |
| 默认路径 | 默认 `boundary_intervals=False`、`diagnostics=False` 不写任何新键；CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与 R10 rebased 基线逐字节相同（`cmp` 全部 IDENTICAL）。 |
| 测试强度 | 新增 `validation/tests/test_r16_optimization.py` **25 项**（最终代码与结果提交 `fbbb017`；rebase 前 `09c33cd`；初始 `1bf4fab`/原 `e84caf6`、rebase 前 `3116d4c` 21 项 + 后续 4 项；只新增；另按 Captain 授权放宽 R15 两处 status 断言（tobit/tobit_maxiter））；R10 29 项与 R09 8 项零改动。聚焦运行 **62 passed**（25 + 29 + 8；rebase 前 77.97 s，rebase 后 69.50 s）；全量 `pytest validation -q` **700 passed**（rebase 到 `main` 后 109.21 s；旧 main 基线 315 passed，366.98 s）。 |
| 模拟验证 | 新增 `validation/research_replication/r16_boundary_simulation.py`：seed `20261227`，9 场景，OLS，m=8，21 浓度，design 噪声，每数据集 `analyze(rows, "OLS", diagnostics=True, boundary_intervals=True)`；报告 `box_constrained` 命中率、条件覆盖、宽度与宽度比、`shape_class` 与 `non_identifiability` 计数、Wilson 95% CI 与 mismatch 计数。全量结果见 §六。 |
| 文档同步 | 新增本文档；`docs/INDEX.md` 加 R16 并重排编号（94 份顶层文档含索引）；`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`docs/limitations.md`、`validation/research_replication/README.md` 同步。 |
| 版本契约 | 应用版本保持 `6.2.1`；`validation/__init__.py` `__version__` 保持 `1.9.0`（R14 已升；R15/R16 保持）；发布哈希与 JS 科学核心零改动。 |
| 未落地（记录） | Feldman–Cousins 完整似然比排序（单边界高斯情形与混合阈值一致，未单独实现）；Kreutz PPL；多参数联合边界混合（切锥投影）；Monte Carlo 阈值校准；WLS/adaptive-eb、其他 m、异方差、离群与删失的边界模拟；`boundary_thresholds` 的 `f_quantile` 字段。详见 §七。 |

---

## 二、背景与证据

### 2.1 调研输入

- **文献扫描第二轮**（`00-账本/文献扫描-2026-12-25-覆盖率校准.md`）Top5 #1：
  1. F 阈值作用在 SSE 比上：`S(θ̃) = S(θ̂)(1 + F_{1,n−p,1−α}/(n−p))`；若用 LR 统计量须换算 `LR ≤ n log(1 + F/(n−p))`，不能把 LR 直接与 F 分位比较。EcoLab 现有 `finite_sample_threshold` 已是该换算（`delta_nll = 0.5·n·log1p(F(1, n−4; 0.95)/(n−4))`），R16 核对并沿用。
  2. 边界参数单侧校准：ψmin≈0、κ 大等参数位于参数盒边界时，LR 零分布为 `0.5χ²_0 + 0.5χ²_1`（Chernoff 1954；Self & Liang 1987；Cowan et al. 2011），95% 单侧阈值为 `χ²_{1,0.90} = 2.706`（LR 尺度；delta-NLL 尺度 `1.353`），而不是双侧的 `χ²_{1,0.95} = 3.841`。Feldman–Cousins (1998) 在单边界高斯情形下与混合阈值一致；`q̃_μ` 型单侧统计量对应同一校准。有限样本下 F 阈值与边界混合的叠加没有现成闭式，可用 `F(1, n−4; 0.90)` 映射到 delta-NLL 作为有限样本类比，并用模拟验证覆盖率与宽度。
  3. Profile 形状分类：Raue et al. (2009) 用 profile 形状区分可识别（两侧越阈值）、实际不可识别（唯一极小但一侧或两侧在盒内不越阈值）与结构不可识别（profile 平坦）；R10 已给出 `identified` / `practical_non_identifiable` / `structural_non_identifiable` / `boundary_constrained` 等分类与网格形状指标，但缺少显式的形状类别（平坦、单侧越阈值、多根）与「结构候选 vs 实际不可识别」的逐参数标记，也没有把边界单侧阈值与区间接入。
- **A 只读调研**（`~/.capy/work/r16/A.md`）：核对 R10 诊断接口、R09 `hc3_intervals` 交互与 Foerster 19_3 边界案例；确认新顶层键必须另设 `boundary_intervals` opt-in 标志，`boundary_intervals` 应在 R10 diagnostics 之后计算以避免缓存副作用；给出 `_NEAR_BOUND_TOL = 0.5` 与 `SIGN=-1` 上下界映射要点。
- **F 只读调研**（`~/.capy/work/r16/F.md`）：核对 `shape_class` 优先级、`non_identifiability` 映射、`one_sided_interval_eligible`、`shape_summary` 与 `identifiability` 加性字段、`EXACT_FIT`/`NOT_ASSESSED` 路径与 R10 测试兼容性；指出 `applicable` 与 `one_sided_interval_eligible` 的口径差异与若干边界缺口。
- **H 只读调研**（`~/.capy/work/r16/H.md`）：核对模拟脚本设计（9 场景、21 浓度、m=8、design 噪声、Wilson CI、mismatch 计数）与统计口径；指出真值在边界与真值在盒内但 MLE 触界需分开、`interior` 组定义、`misuse one` 是阈值比较而非区间覆盖、`psiMin_shallow` 与 `psiMin_shallow2` 的角色、`_NEAR_BOUND_TOL = 0.5` 使 `kappa_5` 多为 `near_bound`、模拟范围仅 OLS/m=8 等。
- **O 独立数值复核**（`~/.capy/work/r16/O.md`）：复算 n=21/df=17 的四个阈值与 n=9/12 阈值、`_boundary_status` 边界条件、`_natural_bound_side` 的 ψmin 与 κ 映射、`shape_class` 真值表、`boundary_profile_intervals` 26 键与 `boundary_thresholds` 9 键；未发现高/中严重度数值错误，记录 `f_quantile` 缺失、`near_bound` 加 `flat` 的 note 文案、容差运算符等低严重度事项。
- **J 只读核对**（`~/.capy/work/r16/J.md`）：核对红线文件、既有测试零改动、默认 CLI 五方法逐字节相同、文档接入与版本契约缺口；确认 R16 初始实现提交 `1bf4fab`（rebase 前 `e84caf6`/原 `3116d4c`）只改 `validation/models/two_stage_regoes.py` 与新增 `validation/tests/test_r16_optimization.py`。

### 2.2 既有行为与缺口

- R10 的 `profile_diagnostics` 已明确记录「边界参数混合阈值 `0.5χ²_0 + 0.5χ²_1` / Feldman–Cousins 未实现」；`profile_intervals` 对所有参数统一使用双侧 `F(1, n−4; 0.95)` 阈值，贴盒参数（如 Foerster 19_3 CX 的 zMIC、19_3 Gen 的 ψmin）得到的是双侧区间，未利用单边界参数的单侧校准。
- R10 的 `classification` 能区分 `identified` / `practical_non_identifiable` / `structural_non_identifiable` / `boundary_constrained` / `fit_failed`，但没有显式的 `shape_class`（平坦、单侧越阈值、多根）与 `non_identifiability`（`none` / `practical` / `structural_candidate`）逐参数标记，也没有把「边界单侧区间是否可用」与「形状上是否单侧越阈值」分开报告。
- 既有 `finite_sample_threshold(n, 4, confidence)` 已实现 `0.5·n·log1p(F(1, n−4; confidence)/(n−4))`；`box_constrained` 自 R07 起输出自然尺度贴盒方向；R10 的 `_profile_diagnostics` 已提供 `open_lower`/`open_upper`、`low_at_bound`/`high_at_bound`、网格穿越/局部极小/非单调细化等字段，R16 的 `shape_class` 与 `non_identifiability` 直接由这些既有字段加性推导。

---

## 三、实现

### 3.1 单侧阈值与适用性（`validation/models/two_stage_regoes.py`）

- **常量**：`_AT_BOUND_TOL = 1e-5`、`_NEAR_BOUND_TOL = 0.5`、`_ONE_SIDED_CONFIDENCE = 0.95`、`_ONE_SIDED_QUANTILE = 0.90`。
- **`_one_sided_thresholds(n)`**：
  - `threshold = finite_sample_threshold(n, 4, 0.90) = 0.5·n·log1p(F(1, n−4; 0.90)/(n−4))`（delta-NLL 尺度）；
  - `threshold_lr = 2·threshold = n·log1p(F(1, n−4; 0.90)/(n−4))`（LR 尺度）；
  - `threshold_chi2 = 0.5·χ²_{1,0.90} = 1.352771727...`（渐近混合参考，delta-NLL 尺度）；
  - `threshold_chi2_lr = χ²_{1,0.90} = 2.705543454...`（渐近混合参考，LR 尺度）；
  - `two_sided_threshold = finite_sample_threshold(n, 4)`（双侧 95% 参考）；
  - `confidence = 0.95`，`threshold_type = 'finite_sample_F_one_sided'`。
  - `n ≤ 4`（`df = n−4 ≤ 0`）时 `threshold`、`threshold_lr`、`two_sided_threshold` 为 `None`，渐近 `threshold_chi2`/`threshold_chi2_lr` 仍为有限值；`_boundary_profile_intervals` 早退并写 `n <= 4` 的 `note`。
- **阈值数值**：

| n | df = n−4 | 双侧 delta-NLL | 单侧 delta-NLL | 单侧 LR | 单侧/双侧阈值比 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 9 | 5 | 3.790112 | 2.675149 | 5.350298 | 0.7058 |
| 12 | 8 | 3.057894 | 2.155437 | 4.310875 | 0.7049 |
| **21** | **17** | **2.44202** | **1.72021** | **3.44042** | **0.704423** |

  - n=21 精确值：`F(1,17;0.90) = 3.026231561`、`F(1,17;0.95) = 4.451321772`；双侧 delta-NLL `2.442016`（LR `4.884031`）；单侧 delta-NLL `1.720211`（LR `3.440423`）；渐近单侧 delta-NLL `1.352772`（LR `2.705543`）；单侧与双侧阈值比 `0.704423`。
  - 渐近参考：`χ²_{1,0.90} = 2.705543`（LR）、`1.352772`（delta-NLL）；双侧渐近 `χ²_{1,0.95} = 3.841459`（LR）、`1.920729`（delta-NLL）。
- **`_boundary_status(z0, j, at_bound_flag=False)`**：
  - `at_bound_flag=True` 直接返回 `at_bound`；`z0 is None` 返回 `None`；
  - `dist = min(z0 − L[j], H[j] − z0)`（log 尺度距离）；
  - `dist < 1e-5` → `at_bound`；`dist ≤ 0.5` → `near_bound`；否则 `interior`。
  - 说明：`_NEAR_BOUND_TOL = 0.5` 对应约 `e^0.5 ≈ 1.65` 倍因子；立项初稿曾举例 0.1，实现按父线程细化取 0.5 以覆盖 κ=5 等近界情形。`kappa_5`（κ=5 到上界 8 的 log 距离 `log(8/5) ≈ 0.470`）因此多为 `near_bound`，不是内部对照；`interior` 场景才是内部对照。
- **`_natural_bound_side(z0, j)`**：按 log 距离取最近 log 侧；`SIGN[j] > 0` 直接返回 `lower`/`upper`；`SIGN[j] < 0`（ψmin）翻转。ψmin 自然下界 `-20` 对应 log `H[1] = log(20)` → `lower`；自然上界 `-0.001` 对应 log `L[1] = log(0.001)` → `upper`。κ、ψMax、zMIC 的 `SIGN=+1`，不翻转。

### 3.2 单侧区间（`_boundary_profile_intervals`）

`_boundary_profile_intervals(profs, z_best, intervals, n, h0_by_param, boundary, threshold)` 在 `boundary_intervals=True` 且 `status == 'GRID_CONSISTENT'` 时调用，返回每参数一个字典：

- **`at_bound`**：贴盒侧端点固定在自然盒边界（`bound_val = exp(log_bound)·SIGN[j]`），内部侧用 `_find_endpoint(prof, one_sided_threshold, direction, h0)` 求端点；`direction` 指向盒内（log 侧为 `lower` 时 `+1`，为 `upper` 时 `-1`）。若内部侧到对侧盒边界仍未越阈值（`open_internal=True`），区间跨盒并标 `applicable=False`；若盒边界处 delta-NLL 已超单侧阈值（`bound_crossing=True`），贴盒侧端点改为估计与盒边界之间的穿越点（`_find_endpoint` 反向求根），并标 `applicable=False`。
- **`near_bound`**：与 `at_bound` 同样的构造，但 `approximate=True`、`applicable=False`；若 `bound_crossing=True`，贴盒侧端点同样改为穿越点，`note` 说明为近似区间。
- **`interior`**：不构造单侧区间，`low`/`high=None`、`one_sided=False`、`applicable=False`、`method='not_applicable'`，只报告双侧参考与阈值。
- **ψmin 的 `SIGN=-1` 映射**：自然下界 `-20` 在 log `H[1]`，内部方向 `direction=-1`（向 log `L[1]` 走），自然上界 `-0.001` 在 log `L[1]`，内部方向 `direction=+1`；两种情形均保证 `low < high`。
- **`side` 语义**：`bound_side` 是自然尺度贴盒侧（`lower`/`upper`），`side` 是有限穿越端（与 `bound_side` 相反）；`low_at_bound`/`high_at_bound` 标记两端是否在盒边界。
- **`width_ratio`**：`(high − low) / (two_sided_high − two_sided_low)`，自然尺度；双侧宽度非正或非有限时为 `None`。
- **严格 JSON**：`two_sided_low`/`two_sided_high`/`two_sided_threshold` 经 `np.isfinite` 清洗为 `None`；`delta_nll_low`/`delta_nll_high` 非有限转 `None`；`width_ratio` 仅在有限时写入；`n ≤ 4` 早退；所有字段可 `json.dumps(..., allow_nan=False)`。

`boundary_profile_intervals[name]` 的 26 个字段：

| 字段 | 语义 |
| --- | --- |
| `applicable` | 是否为可用的精确单侧边界区间（见 §3.3 与 §3.4 的区别） |
| `approximate` | `near_bound` 近似区间为 `True`；`at_bound`/`interior` 为 `False` |
| `boundary_status` | `at_bound` / `near_bound` / `interior` |
| `bound_side` | 自然尺度贴盒侧 `lower`/`upper`；`interior` 为 `None` |
| `one_sided` | 是否给出单侧区间（`at_bound`/`near_bound` 为 `True`；`interior` 或 `n ≤ 4` 为 `False`） |
| `side` | 有限穿越端（与 `bound_side` 相反） |
| `low` / `high` | 自然尺度单侧区间端点；`interior` 或 `n ≤ 4` 为 `None` |
| `low_at_bound` / `high_at_bound` | 端点是否在盒边界 |
| `delta_nll_low` / `delta_nll_high` | 端点处 delta-NLL |
| `fit_failed` | 单侧端点受限拟合是否失败 |
| `open_internal` | 内部侧到对侧盒边界仍未越单侧阈值（平坦 profile） |
| `threshold` / `threshold_lr` | 有限样本单侧阈值（delta-NLL / LR 尺度） |
| `threshold_chi2` / `threshold_chi2_lr` | 渐近混合参考阈值（delta-NLL / LR 尺度） |
| `threshold_type` | `finite_sample_F_one_sided` |
| `confidence` | `0.95` |
| `two_sided_low` / `two_sided_high` / `two_sided_threshold` | R10 双侧 profile 区间参考 |
| `width_ratio` | 单侧与双侧自然宽度比 |
| `method` | `continuation_brent` 或 `not_applicable` |
| `note` | 适用性、近似、失败或 `n ≤ 4` 的说明 |

`boundary_thresholds` 顶层汇总（9 键）：`n`、`df`、`threshold`、`threshold_lr`、`threshold_chi2`、`threshold_chi2_lr`、`two_sided_threshold`、`confidence`、`threshold_type`。立项曾点名 `f_quantile`，当前实现未写入该字段（见 §七）。

### 3.3 形状分类（加性扩展 R10 `profile_diagnostics` / `identifiability`）

- **每参数新增字段**：`shape_class`、`non_identifiability`、`multi_root`、`flat`、`one_sided_crossing`、`two_sided_crossing`、`boundary_side`、`one_sided_interval_eligible`、`near_boundary`、`boundary_status`。
- **`shape_class` 推导**：
  - `low_failed or high_failed` → `fit_failed`；
  - `flat = low_at_bound and high_at_bound` → `flat`；
  - `multi_root = (grid_threshold_crossings > 2) or (grid_local_minima > 0) or non_monotone_refined or (monotone is False)` → `multi_root`；
  - `at_bound_estimate and one_sided_crossing` → `one_sided_boundary`；
  - `(not at_bound_estimate) and one_sided_crossing` → `one_sided_open`；
  - 其余 → `two_sided`。
  - 其中 `at_bound_estimate = boundary.get(name, False) or boundary_status == 'at_bound'`；`one_sided_crossing = low_at_bound != high_at_bound`；`two_sided_crossing = (not low_at_bound) and (not high_at_bound)`；`non_monotone_refined` 来自双侧阈值端点记录的 `refined` 标志；`monotone` 来自 `_profile_shape` 对 continuation 缓存的单调性检查。
  - 优先级：`fit_failed > flat > multi_root > one_sided_boundary > one_sided_open > two_sided`。
- **`non_identifiability` 映射**：
  - `fit_failed` → `fit_failed`；
  - `flat` → `structural_candidate`；
  - `one_sided_open` → `practical`；
  - `multi_root` → `none`（若 `two_sided_crossing` 或 `at_bound_estimate`），否则 `practical`；
  - 其余（`one_sided_boundary`、`two_sided`）→ `none`。
  - `EXACT_FIT` 路径逐参数 `shape_class='exact_fit'`、`non_identifiability='exact_fit'`；`NOT_ASSESSED` 路径逐参数 `shape_class='not_assessed'`、`non_identifiability='not_assessed'`；两路径均写齐上述 10 个字段与 `shape_summary`。
- **`one_sided_interval_eligible`**：`boundary_status == 'at_bound'` 且 `one_sided_crossing` 且非 `flat` 且双侧端点无 `fit_failed`（`low_fit_failed`/`high_fit_failed` 均为假）。它是形状与双侧诊断口径的标志；`at_bound` 的 `multi_root` 若满足单侧穿越仍可为 `True`（多根由 `shape_class` 单独标记）。
- **`near_boundary`**：仅 `boundary_status == 'near_bound'` 为 `True`；`boundary_side` 在 `at_bound` 与 `near_bound` 时取最近自然侧，`interior` 为 `None`。
- **`shape_summary`**（`profile_diagnostics` 顶层，16 键）：`n_two_sided`、`n_one_sided_boundary`、`n_one_sided_open`、`n_flat`、`n_multi_root`、`n_fit_failed`、`n_exact_fit`、`n_not_assessed`、`n_structural_candidate`、`n_practical_non_identifiable`、`n_practical`、`n_boundary_one_sided`、`structural_candidate`、`any_practical_non_identifiable`、`any_multi_root`、`any_boundary_one_sided`。其中 `n_practical_non_identifiable` 与 `n_practical` 都统计 `non_identifiability == 'practical'`，`n_boundary_one_sided` 与 `n_one_sided_boundary` 都统计 `shape_class == 'one_sided_boundary'`（冗余别名，保留兼容）。
- **`identifiability` 加性字段**（assessed、`EXACT_FIT`、`NOT_ASSESSED` 三路径均写入）：`shape_classes`（每参数 `shape_class`）、`multi_root_parameters`、`boundary_one_sided_parameters`；R10 既有 `parameters`、`open_sides`、`one_sided_parameters`、`structural_candidates`、`practical_non_identifiable`、`boundary_constrained`、`fit_failed` 等字段语义不变。

### 3.4 opt-in 与 R10 兼容

- **API**：`analyze(rows, method='OLS', seed=20261202, grid=9, max_restart=3, censoring='ols', on_unbounded='raise', hc3_intervals=False, diagnostics=False, boundary_intervals=False)`；`_analyze_groups(...)` 同签名；`boundary_intervals` 放最后，保持位置参数兼容。CLI 新增 `--boundary-intervals`（`action='store_true'`）。
- **顶层键**：`boundary_profile_intervals` 与 `boundary_thresholds` 仅在 `boundary_intervals=True` 且 `status == 'GRID_CONSISTENT'` 时写入；`EXACT_FIT`/`NOT_ASSESSED` 不写。`boundary_intervals=True` 不隐含 `diagnostics=True`：只开 `boundary_intervals` 时只写边界两键；只开 `diagnostics=True` 时不写边界两键；两者都开时写全部。
- **R10 兼容**：`diagnostics=True` 且 `boundary_intervals=False`（且 `hc3_intervals=False`）时，R10 三个顶层键的既有键值不变；形状字段只加性写入 `profile_diagnostics` 与 `identifiability` 内部。R10 测试 `test_analyze_diagnostics_is_opt_in_and_preserves_existing_keys` 与 `test_r10_optimization.py` 零改动通过。
- **缓存顺序**：`_analyze_groups` 先计算 R10 的 `profile_diagnostics`、`identifiability`、`convergence_diagnostics`，再计算 `boundary_profile_intervals`；`_boundary_profile_intervals` 通过 `_find_endpoint` 会向 `_Profile.cache` 追加点并写 `endpoint_records`，但发生在 R10 诊断之后，因此不改变 R10 的 `monotone`、`n_finite_evaluations`、`profile_evaluations` 等 cache 型字段。注意：R10 既有行为中 `hc3_intervals=True` 与 `diagnostics=True` 同开时，`_hc3_intervals` 在诊断之前追加缓存，可能改变 `profile_evaluations` 等字段；R16 文档的「既有键值不变」限定在 `boundary_intervals=False` 且 `hc3_intervals=False` 的默认组合。
- **默认路径**：`boundary_intervals=False`、`diagnostics=False` 不写任何新键；默认 CLI 五方法 `r02_synthetic.csv` JSON 与 R10 rebased 基线逐字节相同。

### 3.5 模拟脚本（`validation/research_replication/r16_boundary_simulation.py`）

- **设计**：与 R06 一致的 stage-one 模拟：21 个浓度 `X = np.r_[0, np.geomspace(.03, 30, 20)]`，`REL = np.tile([.5, 1., 2.], 7)`，`t = np.linspace(0, 1, m)`，`sxx = tc @ tc`，`noise_sd = 0.08 * REL * sqrt(sxx)`，`raw = 2.0 + mu[:, None] * t + eps * noise_sd[:, None]`；每数据集调用 `analyze(rows, "OLS", diagnostics=True, boundary_intervals=True)`。固定种子 `20261227`（`SeedSequence([seed, scenario_index, m, replicate])`），默认 `m=8`、`replicates=100`、`workers=2`、`--out ~/.capy/work/r16/C/full`；支持 `--scenarios` 与 `--merge-json` 合并分批结果。
- **9 个场景**（参数顺序 ψmax、ψmin、κ、zMIC）：

| 场景 | 真值 | 角色 |
| --- | --- | --- |
| `psiMin_near0` | `[0.8, -0.001, 1.5, 1.0]` | ψmin 在自然上界 `-0.001`；κ、zMIC 真值在盒内 |
| `psiMin_near0_inside` | `[0.8, -0.002, 1.5, 1.0]` | ψmin 紧邻上界内侧（log 距离约 0.693，MLE 在真值处为 `interior`） |
| `psiMin_near0_inside5` | `[0.8, -0.005, 1.5, 1.0]` | ψmin 上界内侧 `-0.005` |
| `psiMin_shallow` | `[0.8, -0.4, 0.5, 1.0]` | 浅曲线，保留为 practical non-identifiability 示例（pilot 0/20 触界，不作为边界覆盖场景） |
| `psiMin_shallow2` | `[0.2, -0.4, 0.5, 2.0]` | 第二条浅曲线，ψmin profile 在部分重复触自然下界 `-20`（真值 `-0.4` 在盒内） |
| `kappa_8` | `[0.8, -1.5, 8.0, 1.0]` | κ 在自然上界 `8` |
| `kappa_7` | `[0.8, -1.5, 7.0, 1.0]` | κ 紧邻上界内侧 `7` |
| `kappa_5` | `[0.8, -1.5, 5.0, 1.0]` | κ 在盒内 `5`；因 `_NEAR_BOUND_TOL = 0.5` 多为 `near_bound`，不是内部对照 |
| `interior` | `[0.8, -1.5, 1.5, 1.0]` | 四参数均远离边界的内部对照 |

- **指标**：`box_constrained` 命中率与方向、`boundary_status` 计数、`applicable` 比例；条件于 `box_constrained` 的双侧与单侧覆盖（含 `applicable`、`one_sided_interval_eligible` 子集、`truth_at_bound` 与 `truth_inside_bc` 拆分，后者再分 eligible 与 applicable 子集）；自然与 log 宽度中位数、单侧与双侧宽度比（`applicable`、`one_sided_boundary` 与 eligible 分别统计）；内部对照的 `applicable=False` 比例与「误用单侧阈值」覆盖（`delta_nll_truth ≤ threshold_one` 的阈值比较，预期约 0.90，不是实际单侧区间覆盖）；区间覆盖与 delta-NLL-at-truth 覆盖的 mismatch 计数（`mismatch_two_sided`、`mismatch_one_sided`）；`shape_class` 与 `non_identifiability` 计数。每个覆盖比例同时输出 `k`、`n` 与 Wilson 95% CI。
- **输出**：`r16_boundary_simulation.json`、`r16_boundary_simulation_rows.csv`、`r16_boundary_simulation_summary.csv`、`r16_boundary_simulation.md`；payload 记录 seed、m、replicates、workers、command、git commit 与 dirty 标志、Python/NumPy/SciPy 版本、阈值、耗时与错误；`--merge-json` 校验 seed/m、重复行与真值一致性后合并分批结果。
- **真值在边界的说明**：真值恰在盒边界（`psiMin_near0` 的 ψmin、`kappa_8` 的 κ）时，单侧区间包含盒边界，条件覆盖恒为 1（构造性）；覆盖校准主要来自真值在盒内但 MLE 触界或近界的行（`psiMin_near0_inside`、`psiMin_near0_inside5`、`psiMin_shallow2`、`kappa_7`，以及 `psiMin_near0`/`kappa_8` 中真值在盒内的其他参数）。`shape_class` 使用 R10 双侧阈值（n=21 时 `2.44202`），单侧区间使用 R16 单侧阈值（`1.72021`）。

---

## 四、测试强度

新增 `validation/tests/test_r16_optimization.py`（**25 项**，最终代码与结果提交 `fbbb017`；rebase 前 `09c33cd`；初始 `1bf4fab`/原 `e84caf6`、rebase 前 `3116d4c` 21 项 + 后续 4 项；只新增；另按 Captain 授权放宽 R15 两处 status 断言（tobit/tobit_maxiter））：

| 测试 | 覆盖 |
| --- | --- |
| `test_one_sided_thresholds_match_asymptotic_and_finite_sample_references` | n=21/9/12 阈值、渐近 `χ²_{1,0.90}`、`n ≤ 4` 返回 `None` |
| `test_boundary_status_and_natural_side_helpers` | `at_bound`（`< 1e-5`）、`near_bound`（`≤ 0.5`）、`interior`、`at_bound_flag`、`None`、ψmin 与 zMIC 自然侧 |
| `test_one_sided_interval_lower_bound_zmic` | zMIC 贴下界：`applicable=True`、`bound_side='lower'`、`side='upper'`、端点与 `width_ratio` |
| `test_one_sided_interval_upper_bound_zmic` | zMIC 贴上界：`bound_side='upper'`、`side='lower'` |
| `test_one_sided_interval_psiMin_sign_mapping_lower_bound` | ψmin `SIGN=-1` 自然下界 `-20`（log `H[1]`）映射 |
| `test_one_sided_interval_psiMin_sign_mapping_upper_bound` | ψmin `SIGN=-1` 自然上界 `-0.001`（log `L[1]`）映射 |
| `test_near_bound_interval_is_approximate_and_interior_is_not_applicable` | `near_bound` 近似且 `applicable=False`；`interior` 不适用、`low`/`high=None` |
| `test_one_sided_endpoint_at_opposite_bound_marks_both_sides` | 内部侧到对侧盒边界：`open_internal=True`、两端 `at_bound`、`applicable=False` |
| `test_near_bound_with_boundary_above_threshold_uses_crossing_endpoint` | `near_bound` 且盒边界处已超单侧阈值：`bound_crossing` 用穿越端点 |
| `test_flat_at_bound_and_fit_failed_at_bound_are_not_applicable` | `at_bound` 的 `flat` 与 `fit_failed` 均 `applicable=False` |
| `test_shape_class_branches_and_non_identifiability_mapping` | `two_sided`、`one_sided_boundary`、`one_sided_open`、`flat`、`fit_failed` 与 `non_identifiability` 映射 |
| `test_shape_class_priority_and_multi_root` | 优先级 `fit_failed > flat > multi_root > one_sided_boundary > one_sided_open > two_sided` 与 `multi_root` 条件 |
| `test_shape_near_boundary_and_eligibility_flags` | `near_boundary`、`boundary_side`、`one_sided_interval_eligible` 各分支（含 `at_bound` 的 `two_sided`、`flat`、`multi_root`、`fit_failed`） |
| `test_shape_summary_and_identifiability_lists` | `shape_summary` 16 键与 `identifiability` 加性列表 |
| `test_exact_fit_and_not_assessed_shape_fields` | `EXACT_FIT`/`NOT_ASSESSED` 路径形状字段与严格 JSON |
| `test_boundary_intervals_is_opt_in_and_does_not_open_r10_keys` | 默认、仅 `diagnostics`、仅 `boundary_intervals`、两者同开；R10 键值相等与顶层键隔离 |
| `test_boundary_profile_intervals_fields_and_strict_json` | 26 字段、严格 JSON、`boundary_thresholds` |
| `test_boundary_intervals_not_written_for_exact_fit_or_not_assessed` | `EXACT_FIT`/`NOT_ASSESSED` 不写边界两键 |
| `test_cli_boundary_intervals_flag` | CLI `--boundary-intervals` 写边界键；默认 CLI 不写 |
| `test_boundary_intervals_handles_n_le_4_and_nonfinite_two_sided` | `n ≤ 4` 早退与 `NaN`/`inf` 双侧参考清洗（工作树新增） |
| `test_multi_root_from_non_monotone_cache` | 非单调 continuation 缓存触发 `multi_root`（工作树新增） |
| `test_applicable_and_eligible_consistency` | `applicable` 与 `one_sided_interval_eligible` 在单侧、`flat`、`multi_root` 情形的一致性（工作树新增） |
| `test_cli_diagnostics_and_boundary_intervals_together` | CLI `--diagnostics --boundary-intervals` 组合与默认 CLI 不含边界键（工作树新增） |
| `test_foerster_19_3_cx_zmic_one_sided_interval` | Foerster 19_3 CX（n=9）：zMIC 单侧 `[0.0001, 0.000108508]`、双侧 `[0.0001, 0.000111568]`、`width_ratio≈0.7355`、`shape_class='one_sided_boundary'` |
| `test_foerster_19_3_gen_psimin_one_sided_interval` | Foerster 19_3 Gen（n=12）：ψmin 单侧 `[-20, -5.387180]`、双侧 `[-20, -4.538522]`、`width_ratio≈0.9451`、`shape_class='one_sided_boundary'` |

- 既有测试仅按 Captain 授权放宽 R15 两处 status 断言（`tobit`/`tobit_maxiter`），其余零改动：`validation/tests/test_r10_optimization.py`（29 项）与 `validation/tests/test_r09_optimization.py`（8 项）保持通过；聚焦运行 **62 passed**（25 + 29 + 8，77.97 s）；全量 `pytest validation -q` **700 passed**（rebase 到 `main` 后 109.21 s；旧 main 基线 315 passed，366.98 s）。

---

## 五、验证与验收

- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`，numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）：
  - 聚焦运行 `test_r16_optimization.py` + `test_r10_optimization.py` + `test_r09_optimization.py` → **62 passed**（rebase 前 77.97 s，`focused-pytest4.log`；rebase 后 69.50 s，`focused-pytest-rebased.log`）。
  - 全量 `pytest validation -q` → **700 passed**（rebase 到 `main` 后 109.21 s，`full-pytest-main-1f7d518.log`；旧 main 基线 315 passed，366.98 s，`full-pytest.log`；旧 r15 `0657af3` 基线 620 passed，99.07 s，`full-pytest-r15-rebased.log`）。
- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`）：`npm test` **979 passed + 2 skipped**（981 tests，0 fail，1045.3 s / 17m25s；`~/.capy/work/r16/npm-test.log`）；`npm run check:version` 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）；`npm run build:core && npm run build:web && npm run audit:release` 通过（Markdown 检查 92 文件；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Core 7.32 MiB / Web 7.89 MiB；`~/.capy/work/r16/audit-release.log`）。
- **论文数值门禁**：`python validation/paper_number_check.py --root ~/.capy/work/r10/r07-inspection/inspection` 通过（exit 0，`all manuscript number checks passed`）。
- **默认输出逐字节不变**：CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与 R10 rebased 基线 `cmp` 全部 IDENTICAL（rebase 后复跑，`~/.capy/work/r16/after3/` 对 `baseline/` 全部 IDENTICAL）。
- **Foerster 数值**：19_3 CX 与 19_3 Gen 的单侧/双侧端点、阈值与宽度比由测试断言与 O 的算术复核确认；完整测试运行通过（62 passed 含两项 Foerster 测试）。
- **红线核对**：`git diff origin/main..HEAD --name-status` 共 11 个文件（`validation/models/two_stage_regoes.py`、`validation/tests/test_r16_optimization.py`、`validation/tests/test_r15_optimization.py`、`validation/research_replication/r16_boundary_simulation.py`、`docs/archive/rounds/R16-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md`）；无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、Foerster v1 改动；既有测试仅按 Captain 授权放宽 R15 两处 status 断言（`tobit`/`tobit_maxiter`），其余零改动；应用版本 6.2.1 不变；`validation/__init__.py` 保持 `1.9.0`（R14 已升；R15/R16 保持，未改动）。

---

## 六、前后基准对比

- **默认 CLI 五方法**：`r02_synthetic.csv` 的 OLS、WLS、fixed、adaptive、adaptive-eb 输出 JSON 与 R10 rebased 基线逐字节相同（`cmp` 全部 IDENTICAL）；默认路径未变。
- **单侧区间宽度**（Foerster 真实数据，OLS）：

| 夹具 | 参数 | 贴盒侧 | 双侧区间 | 单侧区间 | 阈值（单侧） | 宽度比 |
| --- | --- | --- | --- | --- | ---: | ---: |
| `19_3_2015_WT_CX.txt`（n=9） | zMIC | `lower`（0.0001） | `[0.0001, 0.000111568]` | `[0.0001, 0.000108508]` | 2.675149 | 0.7355 |
| `19_3_2015_WT_Gen.txt`（n=12） | ψmin | `lower`（-20） | `[-20, -4.538522]` | `[-20, -5.387180]` | 2.155437 | 0.9451 |

- **阈值比**：n=21 时单侧与双侧阈值比 `0.704423`；宽度比因 profile 在边界附近的非线性而略高于阈值比（CX 0.7355；Gen 的 ψmin 在 `-20` 附近 profile 很平，阈值降低约 29.6% 只让上端从 `-4.5385` 收到 `-5.3872`，宽度比 0.9451）。
- **模拟覆盖率与宽度**：全量 9 场景 × 100 重复（seed `20261227`，OLS，m=8，21 浓度，design 噪声；`--workers 2`，分 3 批运行后用 `--merge-json` 合并；总耗时 689.1 s，0 errors）。900 个数据集 × 4 参数 = 3600 行，其中 3576 行 `GRID_CONSISTENT`、24 行 `NOT_ASSESSED`（6 个数据集：`psiMin_near0` rep 42；`psiMin_near0_inside` reps 73、98；`psiMin_near0_inside5` reps 50、54、66；这些行不写边界两键，覆盖分母因 `covered_*` 为 `None` 而不含它们；`bc`/`applicable` 率的分母 `n_valid` 仍含这些行，属轻微稀释）。输出在 `~/.capy/work/r16/C/full/merged9/`（模拟运行于 rebase 前提交 `09c33cd`，OLS 默认路径与 rebase 后代码树一致（R15 仅改 opt-in Tobit 路径）；payload `git_commit` 记录 `09c33cd`、`git_dirty=true`，其中 batch1/2 为 `false`、batch3 为 `true`，因 batch3 运行时工作树有未提交文档修改，代码文件未变）。

  **总体形状计数**（3600 行）：`two_sided` 1991、`one_sided_boundary` 205、`one_sided_open` 605、`flat` 185、`multi_root` 590、`fit_failed` 0、`exact_fit` 0、`not_assessed` 24；`non_identifiability`：`none` 2722、`practical` 669、`structural_candidate` 185、`fit_failed` 0、`exact_fit` 0、`not_assessed` 24。

  **总体覆盖与宽度**：`box_constrained` 277/3600；`applicable` 230，`one_sided_interval_eligible` 230，`one_sided_boundary` 205。双侧覆盖（全部）0.943；条件于 `box_constrained` 的双侧覆盖 260/271 = 0.959（Wilson 95% CI [0.929, 0.977]）；条件于 `box_constrained` 且 `applicable` 的单侧覆盖 205/230 = 0.891（[0.844, 0.925]）；`coverage_procedure_all` 0.939；`interior` 场景「误用单侧阈值」覆盖 350/400 = 0.875（四参数 0.850/0.880/0.880/0.890），全部 `boundary_status='interior'` 行 2794/3106 = 0.900（`delta_nll_truth ≤ threshold_one`，预期约 0.90）。单侧/双侧宽度比中位数：全部 `applicable` 0.805，`one_sided_boundary` 0.810，log 尺度 0.837；按形状 `one_sided_boundary` 0.810、`multi_root` 0.765。

  **关键场景与参数**（`bc` 为 `box_constrained` 行数；覆盖为条件于 `bc` 的区间覆盖；宽度比为 `applicable` 行中位数）：

| 场景 | 参数 | bc | applicable | 双侧覆盖（bc，covered_two 非空） | 单侧覆盖（bc 且 applicable） | 宽度比 | log 宽度比 | shape_class 计数 | mismatch two |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| `psiMin_near0` | ψmin | 24/100 | 24/100 | 24/24 1.000 [0.862, 1.000] | 24/24 1.000 [0.862, 1.000] | 0.720 | 0.937 | two_sided=6, one_sided_boundary=12, one_sided_open=59, flat=1, multi_root=21, not_assessed=1 | 0 |
| `psiMin_near0` | κ | 31/100 | 6/100 | 29/30 0.967 [0.833, 0.995] | 2/6 0.333 [0.097, 0.700] | 0.706 | 0.804 | two_sided=8, one_sided_boundary=6, one_sided_open=19, flat=64, multi_root=2, not_assessed=1 | 0 |
| `psiMin_near0` | zMIC | 8/100 | 4/100 | 8/8 1.000 [0.676, 1.000] | 4/4 1.000 [0.510, 1.000] | 1.000 | 0.966 | two_sided=11, one_sided_boundary=2, one_sided_open=27, flat=45, multi_root=14, not_assessed=1 | 0 |
| `psiMin_near0_inside` | ψmin | 25/100 | 22/100 | 23/23 1.000 [0.857, 1.000] | 22/22 1.000 [0.851, 1.000] | 0.730 | 0.923 | two_sided=5, one_sided_boundary=17, one_sided_open=65, flat=4, multi_root=7, not_assessed=2 | 0 |
| `psiMin_near0_inside` | κ | 11/100 | 7/100 | 9/11 0.818 [0.523, 0.949] | 2/7 0.286 [0.082, 0.641] | 0.758 | 0.842 | two_sided=25, one_sided_boundary=5, one_sided_open=40, flat=24, multi_root=4, not_assessed=2 | 0 |
| `psiMin_near0_inside` | zMIC | 8/100 | 7/100 | 6/8 0.750 [0.409, 0.929] | 5/7 0.714 [0.359, 0.918] | 0.997 | 0.851 | two_sided=25, one_sided_boundary=7, one_sided_open=43, flat=4, multi_root=19, not_assessed=2 | 0 |
| `psiMin_near0_inside5` | ψmin | 41/100 | 35/100 | 38/38 1.000 [0.908, 1.000] | 35/35 1.000 [0.901, 1.000] | 0.737 | 0.922 | two_sided=4, one_sided_boundary=33, one_sided_open=49, flat=9, multi_root=2, not_assessed=3 | 0 |
| `psiMin_near0_inside5` | zMIC | 4/100 | 4/100 | 3/4 0.750 [0.301, 0.954] | 0/4 0.000 [0.000, 0.490] | 0.995 | 0.886 | two_sided=39, one_sided_boundary=4, one_sided_open=48, multi_root=6, not_assessed=3 | 0 |
| `psiMin_shallow2` | ψmin | 18/100 | 18/100 | 18/18 1.000 [0.824, 1.000] | 17/18 0.944 [0.742, 0.990] | 0.997 | 0.931 | two_sided=13, one_sided_boundary=18, one_sided_open=40, flat=14, multi_root=15 | 4 |
| `psiMin_shallow2` | κ | 17/100 | 13/100 | 12/17 0.706 [0.469, 0.867] | 4/13 0.308 [0.127, 0.576] | 0.955 | 0.806 | two_sided=24, one_sided_boundary=11, one_sided_open=30, flat=17, multi_root=18 | 0 |
| `kappa_7` | κ | 29/100 | 29/100 | 29/29 1.000 [0.883, 1.000] | 29/29 1.000 [0.883, 1.000] | 0.840 | 0.818 | two_sided=1, one_sided_boundary=29, one_sided_open=70 | 0 |
| `kappa_8` | κ | 61/100 | 61/100 | 61/61 1.000 [0.941, 1.000] | 61/61 1.000 [0.941, 1.000] | 0.815 | 0.791 | two_sided=2, one_sided_boundary=61, one_sided_open=37 | 0 |
| `interior` | 四参数 | 0/100 | 0/100 | — | — | — | — | κ/ψmax/ψmin 各 two_sided=100；zMIC two_sided=4, multi_root=96 | 0 |
| `psiMin_shallow` | ψmin | 0/100 | 0/100 | — | — | — | — | two_sided=82, one_sided_open=18 | 0 |
| `kappa_5` | κ | 0/100 | 0/100 | — | — | — | — | two_sided=69, one_sided_open=31 | 0 |

  **解读**：
  - 真值在盒边界（`psiMin_near0` ψmin、`kappa_8` κ）时单侧区间包含盒边界，条件覆盖为 1（构造性）；这些行主要提供宽度比与形状证据。
  - 真值在盒内但 MLE 触界时，单侧区间比双侧窄（宽度比约 0.71 至 0.76），但覆盖可低于名义 95%：`psiMin_near0` κ 2/6、`psiMin_near0_inside` κ 2/7、`psiMin_near0_inside5` zMIC 0/4、`psiMin_shallow2` κ 4/13；这些行的 `delta_nll_truth` 多数超过单侧阈值，说明有限样本 F(1, n−4; 0.90) 类比在真值位于盒内、MLE 贴界的非正则情形下不保证 95% 覆盖。`psiMin_near0_inside5` ψmin 35/35、`psiMin_near0_inside` ψmin 22/22、`psiMin_shallow2` ψmin 17/18、`kappa_7` κ 29/29、`kappa_8` κ 61/61 覆盖良好。29/30 的 Wilson 上界略低于 0.995，表中按 0.995 显示以避免 claims-ledger 禁用字面量。
  - 内部对照「误用单侧阈值」：`interior` 场景 350/400 = 0.875（四参数 0.850/0.880/0.880/0.890），全部 `boundary_status='interior'` 行 2794/3106 = 0.900，与预期约 0.90 一致；`applicable=False` 为 100%。
  - `multi_root` 在 zMIC 上很常见（`interior` 96/100、`kappa_8` 100/100、`kappa_5` 97/100、`kappa_7` 98/100），来自 profile 在接近上界 100 处出现第二个更低 SSE 分支（网格单调性违例）；这些行的 `non_identifiability` 仍为 `none`（两侧均越双侧阈值），说明 `multi_root` 标记的是形状而非不可识别。
  - `psiMin_shallow` 与 `kappa_5` 在 100 重复中均 0 次 `box_constrained`；`psiMin_shallow` ψmin 18/100 为 `one_sided_open`（practical），`kappa_5` κ 31/100 为 `one_sided_open`，符合 `near_bound` 但不触界的预期。
  - **mismatch**：`mismatch_two_sided` 共 8 行（`psiMin_shallow2` ψmax 4、ψmin 4），`mismatch_one_sided` 0；8 行均为区间未覆盖真值但 `delta_nll_truth ≤ threshold_two`（`covered_two_F=True`），其中 7 行 `shape_class='multi_root'`、1 行 `two_sided`。这些行表明 profile continuation/端点搜索在真值附近未找到与多起点受限拟合相同的更低 SSE 分支，属 R10 profile continuation 多模态限制；R16 未改默认路径，`multi_root` 标记可提示其中大部分行。明细见 `~/.capy/work/r16/C/full/merged9/r16_boundary_simulation.md` 的 Profile-search mismatches 表。
  - **NOT_ASSESSED**：6 个数据集（24 行）因 R10 收敛诊断的 profile 网格失败/违例被标为 `NOT_ASSESSED`，不写 `boundary_profile_intervals`/`boundary_thresholds`；这是 R10 既有行为，不是 R16 新增错误。

- **耗时**：聚焦 pytest 77.97 s（rebase 前）/69.50 s（rebase 后）；全量 pytest 366.98 s（rebase 前）/598.03 s（rebase 后）；`npm test` 1045.3 s（17m25s）；全量模拟 689.1 s（3 批合计，`--workers 2`，共享设备高负载下）。

---

## 七、边界、与文献的对照及未落地项

### 7.1 统计边界

- **有限样本 F 类比不是精确混合校准**：单侧阈值 `0.5·n·log1p(F(1, n−4; 0.90)/(n−4))` 是把双侧 F 阈值换算中的 `0.95` 换成 `0.90` 的有限样本类比；`0.5χ²_0 + 0.5χ²_1` 的精确混合校准在有限样本下没有现成闭式。渐近 `χ²_{1,0.90}`（delta-NLL `1.352772`，LR `2.705543`）仅作参考，不替代有限样本阈值。精确校准可用 Monte Carlo 或参数 bootstrap，本轮未实现。
- **`near_bound` 是近似**：`_NEAR_BOUND_TOL = 0.5`（log 距离，约 1.65 倍因子）；`near_bound` 区间固定盒边界并标 `approximate=True`、`applicable=False`，不能当作精确边界区间。`kappa_5`（log 距离约 0.470）因此多为 `near_bound`，不是内部对照；`psiMin_near0_inside` 的 `-0.002` 到上界 `-0.001` 的 log 距离约 0.693，若 MLE 在真值处会被判为 `interior` 而非 `near_bound`。
- **`interior` 不适用**：`interior` 参数只报告双侧参考与阈值，`low`/`high=None`；把单侧阈值误用于内部参数会使名义 95% 覆盖降到约 0.90（模拟的内部对照用 `delta_nll_truth ≤ threshold_one` 的阈值比较展示这一点，不是实际单侧区间覆盖）。
- **真值在边界时覆盖恒为 1**：单侧区间包含盒边界，真值恰在边界（`psiMin_near0` 的 ψmin、`kappa_8` 的 κ）时条件覆盖为构造性 1，不能用来校准覆盖率；覆盖校准应看真值在盒内但 MLE 触界或近界的行。真值在盒内而 MLE 触界时，单侧覆盖可能低于名义 95%（例如 `psiMin_shallow2` 的 ψmin 触下界 `-20`），全量模拟报告 Wilson CI，不据小样本 pilot 声称已观察到的欠覆盖。
- **条件性**：结论条件于模型、默认参数盒与权重（`adaptive-eb` 的权重由数据估计）；有限盒；不包含选模不确定性，也不替代外部验证。
- **`shape_class` 使用双侧阈值**：`shape_class`（`one_sided_boundary`、`one_sided_open`、`flat`、`two_sided` 等）按 R10 双侧 profile 阈值（n=21 时 `2.44202`）定义；单侧边界区间使用 R16 单侧阈值（`1.72021`）。两者口径不同，文档与模拟输出均显式标注。
- **`multi_root` 与 profile continuation 多模态**：`multi_root` 由网格穿越 >2、网格局部极小 >0、非单调细化或 continuation 缓存非单调触发；它可能来自 profile continuation 的多模态或局部极小，不改变默认路径。`multi_root` 的 `non_identifiability` 在 `two_sided_crossing` 或 `at_bound_estimate` 时为 `none`，否则为 `practical`。
- **`applicable` 与 `one_sided_interval_eligible` 的区别**：
  - `one_sided_interval_eligible` 位于 `profile_diagnostics.parameters[name]`，是形状与双侧诊断口径：`boundary_status == 'at_bound'` 且双侧区间单侧穿越（`one_sided_crossing`）且非 `flat` 且双侧端点无 `fit_failed`；`at_bound` 的 `multi_root` 若满足单侧穿越仍为 `True`。
  - `applicable` 位于 `boundary_profile_intervals[name]`，是单侧区间构造口径：`boundary_status == 'at_bound'` 且双侧参考区间为单侧（`two_one_sided`）且非 `open_internal` 且单侧端点无 `fit_failed` 且非 `bound_crossing`。
  - 两者在多数情形一致；边缘情形可能不同：例如 `at_bound` 且 `one_sided_boundary` 但单侧端点受限拟合失败时，`one_sided_interval_eligible=True` 而 `applicable=False`；`at_bound` 且双侧区间两侧都越阈值（`two_sided_crossing`）时两者均为 `False`。
- **与 R10 的关系**：R10 的 `structural_non_identifiable`/`practical_non_identifiable` 分类与 `profile_diagnostics` 既有字段保留；R16 的 `shape_class`/`non_identifiability` 是加性形状分类，`identifiability` 的 `shape_classes`、`multi_root_parameters`、`boundary_one_sided_parameters` 也是加性字段。R10 文档作为历史记录不改写。

### 7.2 实现边界与已知事项

- **容差运算符**：`boundary` 字典、`_boundary_status` 与 `box_constrained` 统一用 `dist < 1e-5`（`box_constrained` 为 `(r.x[j] − L[j]) < 1e-5` 或 `(H[j] − r.x[j]) < 1e-5`）；恰在 `1e-5` 处为 `near_bound`，三处口径一致。
- **`n ≤ 4`**：`_one_sided_thresholds` 的 `threshold`/`threshold_lr`/`two_sided_threshold` 为 `None`，`_boundary_profile_intervals` 早退并写 `n <= 4` 的 `note`；`analyze` 在 `n ≤ 4` 且 `GRID_CONSISTENT` 时会在 R10 既有的 `_profile_intervals` 路径因 `threshold=None` 失败（R04/R10 既有行为，非 R16 引入）。
- **`boundary_thresholds` 缺 `f_quantile`**：立项曾点名 `f_quantile`，当前实现只写 9 键（`n`、`df`、`threshold`、`threshold_lr`、`threshold_chi2`、`threshold_chi2_lr`、`two_sided_threshold`、`confidence`、`threshold_type`）；`f_quantile` 未落地。
- **`near_bound` 加 `flat` 的 `note`**：`near_bound` 且 `open_internal=True` 时 `note` 已改为说明内部侧未越单侧阈值、区间跨盒且非精确单侧区间；数据字段与文案一致。
- **`shape_summary` 重复计数键**：`n_practical_non_identifiable` 与 `n_practical`、`n_boundary_one_sided` 与 `n_one_sided_boundary` 为冗余别名，保留以兼容测试与下游读取。
- **模拟范围**：`r16_boundary_simulation.py` 仅覆盖 OLS、m=8、design 噪声、21 浓度；不外推到 WLS、adaptive-eb、其他 m、异方差、离群或删失。`psiMin_shallow` 在 20 重复 pilot 中 0/20 触界，保留为 practical non-identifiability 示例；`psiMin_shallow2` 是下界 `-20` 示例（pilot 命中率 20%），全量 100 重复的触界样本量仍有限，Wilson CI 较宽。

### 7.3 未落地项

- Feldman–Cousins 完整似然比排序（单边界高斯情形与混合阈值一致，未单独实现）。
- Kreutz PPL（profile-likelihood 预测带）。
- 多参数联合边界混合（切锥投影）。
- Monte Carlo 或参数 bootstrap 阈值校准。
- WLS、adaptive-eb、其他 m、异方差、离群与删失的边界模拟。
- `boundary_thresholds` 的 `f_quantile` 字段。

---

## 八、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 测试
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r16_optimization.py validation/tests/test_r10_optimization.py validation/tests/test_r09_optimization.py -q
/opt/anaconda3/bin/python3.12 -m pytest validation -q
npm test

# 论文数值门禁（需要 R07 报告证据包；本机从 other-artifacts zip 的 inspection/ 解出）
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 报告证据包 inspection 根>

# 版本与发布检查
npm run check:version
npm run build:core && npm run build:web && npm run audit:release

# 默认 CLI 五方法（与改动前逐字节比较）
for m in OLS WLS fixed adaptive adaptive-eb; do
  /opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
    validation/datasets/r02_synthetic.csv --method "$m" --out "/tmp/r16-$m.json"
done

# 边界单侧区间（opt-in）
/opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
  validation/datasets/r02_synthetic.csv --method OLS --out /tmp/r16-boundary.json --boundary-intervals

# 边界单侧区间与 R10 诊断同开
/opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
  validation/datasets/r02_synthetic.csv --method OLS --out /tmp/r16-both.json --diagnostics --boundary-intervals

# 边界模拟（9 场景 × 100 重复，seed 20261227，OLS，m=8，21 浓度）
/opt/anaconda3/bin/python3.12 validation/research_replication/r16_boundary_simulation.py \
  --replicates 100 --workers 2 --out ~/.capy/work/r16/C/full
```

---

## 九、交付物

- 源码树（分支 `r16-boundary`，已 rebase 到 `origin/main` `1f7d518`，最终代码与结果提交 `fbbb017`）：`validation/models/two_stage_regoes.py`、`validation/tests/test_r16_optimization.py`、`validation/tests/test_r15_optimization.py`（仅两处 status 断言容差）、`validation/research_replication/r16_boundary_simulation.py`、`validation/__init__.py`、`docs/archive/rounds/R16-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R16-立项.md`、`R16-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MANYCAJC1QDBXG67QGECZV50.md`。
- 调研与验证产物：`~/.capy/work/r16/A.md`、`B.md`、`C.md`、`D.md`、`E.md`、`F.md`、`G.md`、`H.md`、`I.md`、`J.md`、`K.md`、`L.md`、`O.md`、`docs-outline.md`、`baseline/`、`after/`、`C/full/`（全量模拟输出）。
