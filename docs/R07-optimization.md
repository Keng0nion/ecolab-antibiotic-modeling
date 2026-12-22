# R07：强度优化与交付整理

日期：2026-12-21（JST）　·　验证程序 `1.4.0 → 1.5.0`　·　应用版本保持 `6.2.1`
输入：R06 源码与结果、PDfunction 原始数据
范围：文档卫生（A）、证据呈现修正（B）、参数盒越界标记与评估（C）、可选 Tobit 一阶段（D）、wild bootstrap 校准可行性评估（E）、PDfunction 额外数据核对与许可说明（F）。
约束：应用版本保持 `6.2.1`；JS 科学核心（`src/model`、`src/analysis` 除两阶段 UI 外）零改动；默认路径（不含 `box_constrained` 的夹具、默认 `censoring='ols'`）与 R06 逐字节一致；不修改测试阈值或降低断言；不引入大肠杆菌 time-kill 新数据集；不改变 Foerster 数据集 v1 的内容与校验和。

> **勘误（2026-12-21，复核阶段 0）**：R07 引用的 R06 朴素 LOD 基线 F 覆盖 **0.373** 与 mHK **0.840** 均含 m=5 假象（该格仅 40/1920 条参数记录有效，有效率 2.08%，覆盖率记为 1.000）。按 m=8–40 有效格重算，R06 朴素 LOD 基线为 **F 0.213、mHK 0.786**（R06 原阈值下 0.216/0.800）；m=8–40 的有效率原本即 1.000。Tobit 改善方向与幅度不变且更大（F 0.21→0.84–0.90），但引用基线时应使用 0.213 而非 0.373。独立复算脚本见 `validation/research_replication/` 下的 R07 脚本。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A 文档卫生 | 删除过期 `README-包说明.md`；`SOURCE-README.md` 为唯一包说明；新增 `docs/INDEX.md`（71 份文档 + R07/INDEX，按新人→使用者→验证者→维护者）；`expanded_coverage` v1–v4 移入 `validation/research_replication/archive/`（v5 留原位，结果文件未删）。 |
| B1 覆盖率 vs 信息量 | **发现并修正 R06 阈值自由度 bug**：`r06_validation.py merge()` 误用 `F(1, m−4)` 而非 `F(1, n_groups−4)=F(1,17)`，m=5 的 1.000 是 `F(1,1)=161.45` 的假象；修正后 adaptive-eb 非 lod 按 m F 覆盖 0.949/0.951/0.948/0.946/0.942（联合 0.846/0.854/0.848/0.843/0.834）。另新增实际轮廓区间宽度/碰盒统计（seed 20261226，5 重复/单元，5 方法）：m=5 宽度仅略大于 m=40（log 宽度 0.79 vs 0.73，盒占比 0.107 vs 0.099），并非区间占满参数盒。 |
| B2 ψmin / κ | ψmin 的相对 RMSE 约 8–10 **不随 m 下降**，由真值设置（ψmin=−0.4/−0.6 靠近 0 的浅曲线）与弱可识别导致的真全局边界解（约 20.9% 的 −0.4 拟合落在 ψmin=−20 下界）共同造成；κ 在 m=40 的 0.35→0.94 由真值 κ=0.5 的少数平坦脊解驱动，17 个代表性极端解用 100–200 个随机起点复拟合，SSE 相对改进最大 1.0e-12（不是优化器失败），轮廓区间覆盖真值。 |
| B3 措辞 | “已发表参数 100% 落在区间内”改为“点估计复现度”，并明确不是区间覆盖率的独立验证；已同步 `REPORT.md`、`docs/R06-optimization.md`、`docs/R03-local-research.md` 与 R07 报告。 |
| B4 验证范围 | `docs/limitations.md` 与本文新增“验证范围声明”：真实 time-kill 验证仅来自 Foerster 2016（淋病奈瑟菌，23 文件、9 药）；大肠杆菌 time-kill 真实数据验证尚未完成，相关结论仅由模拟支持。 |
| C1/C2 参数盒标记 | `analyze` 在最优解贴盒时新增 `box_constrained: {参数: 'lower'|'upper'}`（自然尺度；无约束时不加键以保持 CLI 逐字节一致）；CLI stderr 与两阶段 UI 摘要表显示“估计值受参数盒限制，区间可能偏窄/偏宽”。Foerster 23 个文件中恰好 2 个触发（19_3 CX zMIC=lower、19_3 Gen ψmin=lower），其余 21 个不触发。 |
| C3 放宽参数盒 | 只做实验不改默认：放宽后优化器压力测试失败率 0%→5%（>1e-6）、耗时 515→1042 ms；覆盖率不变但点估计相对 RMSE 因远端边界解从 0.6–1.4 恶化到 5.9–31.3；真实数据 OLS 21/23→22/23 与 drc ≤1e-3，但 19_3 Gen 跑到新下界 −500（相对差 1.44）且最大相对差 0.78→4.62。**结论：不建议改默认盒**，用 `box_constrained` 提示与弱识别解释。 |
| D 可选 Tobit | 新增 `stage_one(..., censoring='tobit')` / `tobit_slope` / `analyze(..., censoring='tobit')`，默认 `ols` 路径输出逐字节不变。246 个可比浓度组与 R `censReg` 斜率最大绝对差 **1.25e-7**、SE 最大相对差 **1.26e-7**（≤1e-6）；3 个无有限 MLE 的浓度组默认抛出可操作错误、`on_unbounded='drop'` 可剔除；lod 模拟（20 重复）下 adaptive-eb F 覆盖 0.213（R06 朴素截断 m=8–40 有效格；R06 原表 0.373 含 m=5 仅 2.08% 有效的 1.000 假象，见下方勘误）→**0.84–0.90**，m=5 有效率 2.08%→100%（平均丢弃 8.6 个组；m=8–40 原本即 100%），但仍低于 0.95，**不能声称达到名义覆盖**。 |
| E wild bootstrap | 原型（m∈{12,40}、tau/contam、B=19、10 重复、320 数据集）未显示稳定改善：逐参数校准的联合覆盖从 0.74–0.83 降到 0.48–0.64，最大统计量联合覆盖 2 个单元改善、1 个持平、1 个变差；耗时约为标准轮廓-F 的 1.22–1.36 倍（单起点热启动）。**不落地代码，只交付评估结论**。 |
| F 额外数据 | Figure4B 的 `22_3_2015_WT_CX1.txt` 与 v1 `raw/19_3_2015_WT_CX.txt` **逐字节相同**；Figure4A/4B 的 `22_3_2015_WT_CX2.txt` 是唯一未收录的 Figure4 独立重复实验（96 行、12 个浓度 vs 72 行、9 个浓度），拟合落到 ψmin 下界（box_constrained）；Figure4C 全部与 v1 相同。不并入 v1、不改校验和；GPL-3.0 数据与项目 MIT 代码分开标注，建议保留独立目录与 GPL 声明。 |
| 与既有报告矛盾 | (1) **R06 模拟覆盖率阈值自由度 bug**：`merge()` 用 `F(1,m−4)` 而非 `F(1,n_groups−4)=F(1,17)`，m=5 的 1.000 是 `F(1,1)=161.45` 假象；已修复并重算（adaptive-eb 非 lod F 0.942–0.951）。(2) R06 报告把 3 个“无有限 MLE”浓度组误写为 19_3 CIP 0.078/0.156 与 19_3 Gen 2.5；实际 Python `unbounded` 是 **19_3 Gen 2.5、19_3 Spec 50、22_3 CIP 0.15625**（19_3 CIP 两个组有 t=1 未删失点，是有限 MLE 但 σ 落到下界，R `censReg` 返回 NA SE）。 |

---

## 二、A 文档卫生

### A1 删除过期包说明

删除过期的旧包说明文件（其中引用了不存在的目录与过期测试数）。`SOURCE-README.md` 保留为唯一包说明，并已更新到 R07（版本、测试数、新文档、归档路径）。

### A2 过期说法检索与修正

检索命令（在源码树根目录执行）：

```bash
grep -rn --include="*.md" --include="*.py" --include="*.js" --include="*.html" \
  -E "README-包说明|过期包名|987 通过" . \
  --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=.venv
```

删除 `README-包说明.md` 后，剩余命中仅为数字子串误命中（如 `0.9875` Bonferroni 分位、`0.9878` 覆盖率、`98771a...` 哈希、`0.506908461575987` 等），不是过期声明。

`docs/INDEX.md` 已把上述历史文档逐行标注为“历史记录”。

### A3 `docs/INDEX.md`

新建 `docs/INDEX.md`：按 **新人 → 使用者 → 验证者 → 维护者** 给出阅读顺序，覆盖 R06 包中全部 71 份顶层 `docs/*.md`（每份一行说明 + 状态：现行/历史记录/预注册/草稿），并补充 `docs/research/` 2 份与 `docs/provenance/README.md`、R07 新增文档与索引本身。脚本核对：`missing 0`（71 份全部出现且无重复）。

### A4 `expanded_coverage*.py` 归档

判断：`expanded_coverage_v5.py`（R03.5，验证 R04 `adaptive-eb`，种子 20261225，21 600 数据集）是该系列中**当前有效版本**，保留在 `validation/research_replication/`；v1–v4 已被 v5 及 R05/R06 生产对齐脚本取代，移入 `validation/research_replication/archive/`：
- `expanded_coverage.py`（R03.1，种子 20261220，4 800）
- `expanded_coverage_v2.py`（R03.2，种子 20261222，10 000）
- `expanded_coverage_v3.py`（R03.3，种子 20261223，16 200）
- `expanded_coverage_v4.py`（R03.4，种子 20261224，44 800）

`archive/README.md` 写明版本谱系、种子、结果文档与运行方式；只调整了归档脚本的 `sys.path` 以继续能 `from recovery import ...`；`validation/tests/test_r03_upgrade.py` 的导入路径改为 `validation.research_replication.archive.expanded_coverage`（断言不变）；**未删除任何结果文件**。

### A5 Git 基线

源码树以单一提交纳入版本管理，提交信息只描述软件版本，不包含过程性说明。

---

## 三、B 证据呈现修正

### B1 覆盖率 vs 区间信息量

**重要发现（与 R06 报告矛盾，如实记录）**：R06 的 `r06_validation.py merge()` 计算 `fcrit` 时把残差自由度写成了 `m − 4`（时间点数），而正确自由度是 `n_groups − 4 = 21 − 4 = 17`（浓度组数固定 21）。因此：
- m=5 用了 `F(1,1;0.95)=161.45`，而正确阈值是 `F(1,17;0.95)=4.4513`；**R06 报告的“m=5 覆盖率恰为 1.000”是阈值自由度错误造成的假象**，不是区间极宽或小样本更优。
- m=8/12 也用了 `F(1,4)=7.71` / `F(1,8)=5.32`（偏宽，覆盖率被抬高）；m=20 为 `F(1,16)=4.49`（接近正确）；m=40 为 `F(1,36)=4.11`（偏窄，覆盖率被低估）。
- R07 已修复 `r06_validation.py merge()` 的 `df_resid = len(X) - 4`，并用现有 `r06_trials.csv.gz`（21 600 数据集、60 重复，估计值/F/mHK 均未变）按正确阈值重算全部覆盖指标：`results/r07_r06_coverage_corrected.csv`、`r07_r06_summary_corrected.csv`、`r07_r06_per_parameter_corrected.csv`。

**修正后的 R06 覆盖（adaptive-eb，非 lod，60 重复，F(1,17) 阈值）**

| m | F 覆盖（报告→修正） | mHK 覆盖（修正） | 联合 F（报告→修正） | 联合 Scheffé（修正） |
| ---: | ---: | ---: | ---: | ---: |
| 5 | 1.0000 → **0.9488** | 0.9687 | 1.0000 → **0.8461** | 0.9867 |
| 8 | 0.9869 → **0.9510** | 0.9695 | 0.9565 → **0.8539** | 0.9867 |
| 12 | 0.9636 → **0.9484** | 0.9680 | 0.8883 → **0.8479** | 0.9878 |
| 20 | 0.9471 → **0.9462** | 0.9658 | 0.8448 → **0.8427** | 0.9852 |
| 40 | 0.9327 → **0.9423** | 0.9639 | 0.8086 → **0.8344** | 0.9812 |

修正后 adaptive-eb 非 lod 按 regime（F / mHK / 联合 F / 联合 Scheffé）：design 0.9559/0.9722/0.8708/0.9887；hetero 0.9568/0.9725/0.8683/0.9913；hetero+ 0.9569/0.9718/0.8746/0.9896；outlier 0.9514/0.9722/0.8496/0.9900；tau 0.9199/0.9487/0.7758/0.9758；ar1 0.9533/0.9706/0.8667/0.9904；contam 0.9360/0.9615/0.8129/0.9700；trend 0.9484/0.9679/0.8412/0.9883。按方法（非 lod 平均）：OLS 0.9413/0.9685/0.8305/0.9832；WLS 0.9108/0.9424/0.7492/0.9499；adaptive 0.9659/0.9802/0.8985/0.9945；adaptive-eb 0.9473/0.9672/0.8450/0.9855；eb-r04 0.9472/0.9671/0.8447/0.9854。**修正后 adaptive-eb 的 F 覆盖在 0.942–0.951（接近名义 0.95），tau/contam 仍低于 0.95；R06 的 0.966/0.979 均值偏高。** lod 修正后 m=8..40 F 0.0865/0.1359/0.2302/0.3995、mHK 0.795/0.831/0.813/0.706（R06 报告 lod F 0.373、mHK 0.840 同时受阈值自由度与 m=5 假象影响：该格只有 10 个数据集/40 条参数记录有效、有效率 2.08%、F 记 1.000；按 m=8–40 有效格重算为 F 0.213、mHK 0.786，R06 原阈值下为 0.216/0.800；m=5 的 F 0.850 不可外推）。

**区间信息量（R07 新增 `r07_evidence.py width`，seed 20261226，5 重复/单元，真实轮廓区间端点）**

输出 `results/r07_width_summary.csv`、`r07_width_per_parameter.csv`、`r07_width_trials.csv.gz`、`r07_width.json`。命令：`python validation/research_replication/r07_evidence.py width --replicates 5 --workers 8 --out <report>/results`。

按 m（adaptive-eb，非 lod）：

| m | 区间覆盖 F | 联合覆盖 | 平均 log 宽度 | 参数盒占比 | 区间端点碰盒率 | 数据集任意碰盒率 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 0.9539 | 0.8438 | 0.79 | 0.107 | 0.062 | 0.191 |
| 8 | 0.9492 | 0.8531 | 0.76 | 0.102 | 0.062 | 0.188 |
| 12 | 0.9531 | 0.8688 | 0.73 | 0.097 | 0.052 | 0.169 |
| 20 | 0.9555 | 0.8562 | 0.73 | 0.099 | 0.052 | 0.181 |
| 40 | 0.9414 | 0.8187 | 0.73 | 0.099 | 0.066 | 0.184 |

按方法（非 lod 平均；全 regime 有效率 OLS 1.000、WLS/adaptive/adaptive-eb/eb-r04 0.978，lod m=5 零方差拒绝）：

| 方法 | 区间覆盖 F | 联合覆盖 | 平均 log 宽度 | 参数盒占比 | 端点碰盒率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| OLS | 0.9386 | 0.8225 | 1.28 | 0.169 | 0.122 |
| WLS | 0.9178 | 0.7562 | 0.68 | 0.092 | 0.054 |
| adaptive | 0.9698 | 0.9069 | 0.90 | 0.122 | 0.075 |
| adaptive-eb | 0.9506 | 0.8481 | 0.75 | 0.101 | 0.059 |
| eb-r04 | 0.9506 | 0.8481 | 0.75 | 0.100 | 0.059 |

按 regime（adaptive-eb，5 m 平均；F/联合/宽度/盒占比/碰盒）：design 0.9650/0.8950/0.70/0.093/0.051；hetero 0.9563/0.8600/0.70/0.093/0.053；hetero+ 0.9688/0.8950/0.59/0.081/0.041；outlier 0.9600/0.8600/0.68/0.092/0.051；tau 0.9100/0.7350/0.71/0.095/0.051；ar1 0.9525/0.8500/0.96/0.131/0.084；contam 0.9437/0.8450/0.91/0.124/0.080；trend 0.9488/0.8450/0.73/0.095/0.060；lod 0.2234/0.0500/0.90/0.110/0.559。

**m=5 覆盖率“1.000”的真正原因与信息量解读**：R06 的 1.000 来自 `F(1,1)=161.45` 的错误阈值（正确 `F(1,17)=4.451` 下为 0.9488）。修正后 m=5 的区间宽度只比 m=40 略宽（log 宽度 0.79 vs 0.73；参数盒占比 0.107 vs 0.099；端点碰盒率 0.062 vs 0.066），并不是“接近整个参数盒”；m=5 相对 RMSE 仍约 4.5（R06 表），覆盖率 0.949 与 m=40 的 0.942 接近。结论：覆盖率必须与**区间宽度/碰盒比例**一起读；R06 的 m=5 覆盖 1.000 既不表示小样本更优，也不表示区间占满参数盒，而是阈值自由度 bug；修正后覆盖接近名义值但 tau/contam 仍不足。

### B2 按参数讨论 ψmin 与 κ

R06 `results/r06_per_parameter.csv` 与 `r06_trials.csv.gz` 的再分析（`r07_evidence.py mechanism`，输出 `results/r07_mechanism.json`）显示：

**ψmin：相对 RMSE 约 8–10 不随 m 下降**

- 按真值分解（adaptive-eb，非 lod，8 真值 × 5 m × 8 regime × 60 重复）：相对 RMSE 几乎全部来自两个浅 ψmin 真值：−0.4（各 m 20.99–23.94）与 −0.6（4.93–7.80）；其余 6 个真值（−1.2…−2.5）相对 RMSE 仅 **0.011–0.147**，且随 m 略降。
- 去掉 −0.4/−0.6 后，ψmin 相对 RMSE 按 m 为 **0.075 / 0.071 / 0.066 / 0.063 / 0.066**（m=5/8/12/20/40），随 m 下降后趋于平台；中位绝对误差 0.058→0.051。
- 边界命中：−0.4 真值有 **20.9%**（594/2 844 个非 lod 拟合，各 m 约 18%–24%）的最优解落在 ψmin 自然下界 −20；−0.6 为 3.9%；其余真值为 0。落到 −20 时 `(est−truth)/|truth|` 可达 49，平方后把相对 RMSE 抬到 8–10。
- **是弱可识别/真值设置/碰边界，不是优化器失败**：对 17 个代表性极端解（含 12 个 ψmin=−20 边界解）用 100–200 个额外随机起点重新拟合，SSE 相对改进最大 **1.0e-12**，0 个改进 >1e-6；这些边界解是全局最优。轮廓区间覆盖（修正阈值后）：边界解 F 覆盖 0.944、其他 0.941；17 个检查中 15 个四个参数全部被覆盖（2 个单参数未覆盖）。结论：ψmin 在接近 0 的浅曲线下与 ψmax/κ/zMIC 存在平坦脊，相对 RMSE 对小 |ψmin| 真值敏感，增加 m 只降低斜率噪声而不消除该脊。

**κ：design 下 m=20→40 相对 RMSE 0.35→0.94**

- 同样由真值 κ=0.5（scenario 7，ψmin=−0.4）驱动：design 下 κ 相对 RMSE 按 m 为 1.472 / 0.839 / 0.526 / 0.352 / **0.938**；去掉该真值后为 **0.226 / 0.184 / 0.148 / 0.177 / 0.196**（m=5/8/12/20/40），没有 0.35→0.94 的反升。
- m=40、κ=0.5 的 60 个重复中位估计 0.552（真值 0.5），中位绝对相对误差 0.379；只有 2 个重复估计 >3（6.81、7.66），把相对 RMSE 从 ~0.35 抬到 2.60（该单元）/0.94（design 总体）。这 2 个解是**平坦脊上的全局最优**：随机 100 起点复拟合 SSE 相对改进 ≤1e-12；κ 的 95% 轮廓区间 [0.234, 8.0] 覆盖真值 0.5，真值处 F=1.20 < F(1,17)=4.451（覆盖）。其他方法也出现同样非单调（WLS 0.334→0.425、adaptive 0.781→0.947、eb-r04 0.352→0.759、OLS 2.177→2.669），不是 `adaptive-eb` 特有。
- 结论：κ 在浅曲线（κ≈0.5）下弱可识别，似然脊可延伸到 κ≈8；m 增大使斜率噪声变小，但脊的方向不变，少数重复落到脊的远端就会让相对 RMSE 跳升；覆盖与中位误差并未恶化。这是真值设置 + 弱可识别的表现，不是 m=40 的系统性退化，也不是优化器失败。

### B3 “100% 落在区间内”改述为“点估计复现度”

已将下列位置改为“点估计复现度”，并明确它不是区间覆盖率的独立验证：
- `docs/R06-optimization.md` §4.6(c)；
- `docs/R03-local-research.md` R06 增补；
- `docs/R07-optimization.md`（统一口径）。

口径：20 个已发表可识别行 × 4 参数的引擎点估计与发表值最大相对差 0.39%–3.72%（发表值舍入），发表值全部落在引擎轮廓/同时区间内；但区间与发表值来自同一批数据的重拟合，且条件于模型、参数盒与权重，因此只能说明点估计复现度，不能当作独立样本上的区间覆盖率验证。

### B4 验证范围声明

已在 `docs/limitations.md` 新增“验证范围声明（R07）”并同步英文摘要：
- 真实 time-kill 验证**仅来自 Foerster et al. (2016)**（淋病奈瑟菌，23 个原始文件、9 种药物，GPL-3.0 数据）；
- **大肠杆菌 time-kill 的真实数据验证尚未完成**；两阶段 Regoes、Tobit 一阶段、覆盖与区间结论在大肠杆菌 time-kill 上仅由模拟支持；
- 本轮不引入新的大肠杆菌 time-kill 数据集，不修改 Foerster v1 内容与校验和。

---

## 四、C 参数盒越界处理

### C1 `box_constrained` 标记与提示

`validation/models/two_stage_regoes.py` 的 `_analyze_groups` 在最优解贴盒（`z_j <= L_j + 1e-5` 或 `z_j >= H_j - 1e-5`）时新增：

```json
"box_constrained": {"zMIC": "lower"}
```

- 方向按**自然尺度**报告：`psiMin` 的 `SIGN=-1`，其自然下界 −20 对应 `log|psiMin|` 的 `H`，因此标记为 `lower`；自然上界 −0.001 对应 `L`，标记为 `upper`。其余三个正参数与 log 方向一致。
- 仅当至少一个参数贴盒时才写入该键；无约束时结果与 R06 逐字节一致（CLI 五方法夹具仍与 R06 `cli/*.json` 逐字节相同）。
- CLI（`python -m validation.models.two_stage_regoes`）在 stderr 打印一行：`提示：估计值受参数盒限制，区间可能偏窄/偏宽（box_constrained: ...）`；stdout/JSON 文件不变。
- 两阶段 UI（`src/app/research/two-stage-ui.js`）在摘要表首行显示“参数盒限制提示：估计值受参数盒限制，区间可能偏窄/偏宽（…）”；`scripts/static/two-stage.html` 说明文字同步补充。

### C2 Foerster 触发清单

用 `validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv` 的论文斜率表、引擎 OLS 拟合 23 个文件（`r07_evidence.py`/测试 `test_other_21_foerster_files_do_not_trigger_box_constrained`）：

| 文件 | `box_constrained` | 点估计 |
| --- | --- | --- |
| `19_3_2015_WT_CX.txt` | `{"zMIC": "lower"}` | zMIC=1.000e-4（drc 9.78e-5） |
| `19_3_2015_WT_Gen.txt` | `{"psiMin": "lower"}` | psiMin=−20.0（drc −204.8） |
| 其余 21 个文件 | 无（不写入键） | 无参数贴盒 |

测试 `test_foerster_two_boundary_files_trigger_box_constrained` 与 `test_other_21_foerster_files_do_not_trigger_box_constrained` 覆盖以上 23 个文件；`test_unconstrained_fixture_has_no_box_constrained_key` 保证无约束夹具不出现该键。

### C3 放宽参数盒影响评估（只做实验，不改默认盒）

实验脚本 `validation/research_replication/r07_box_relaxation.py`（输出 `results/r07_box_relaxation.json`、`r07_box_stress.json`、`r07_box_coverage_summary.csv`、`r07_box_real.csv`）。放宽盒：psiMax [0.0001, 50]、psiMin [−500, −0.0001]、kappa [0.01, 80]、zMIC [1e-6, 1000]（默认盒每侧约 10–100 倍）；通过临时替换模块全局 `L`/`H` 实现，默认源码常量不变。

| 比较 | 默认盒 | 放宽盒 |
| --- | --- | --- |
| 优化器压力（240 题，seed 20261229，参考=中点+47 Sobol+代数起点） | >1e-6 **0%**，>1% 0%，max gap 1.5e-10，515 ms/题 | >1e-6 **5.0%**，>1% 1.25%，max gap 0.090，1042 ms/题 |
| 覆盖率（8 真值 × m∈{12,40} × {design,tau,contam} × 20 重复，adaptive-eb） | F 0.9016–0.9625，联合 F 0.731–0.863 | F 0.9016–0.9625（逐单元相同），联合 F 相同 |
| 覆盖率实验点估计相对 RMSE（同数据集） | 0.63–1.43（中位 0.056–0.078） | **5.92–31.34**（中位不变；弱识别解跑到 −500 等远边界，最大单数据集相对 RMSE 624.5） |
| 真实数据 OLS（23 文件，对 drc 4.0.0） | 21/23 ≤1e-3，2 个贴盒（CX、Gen），max 相对差 0.775 | 22/23 ≤1e-3（CX 修复），但 Gen 落到新下界 −500（相对差 1.44），max 相对差 **4.62**；仍有 1 个贴盒 |
| 真实数据 adaptive-eb | 1 个贴盒（CX），4/23 ≤1e-3，max 3.33 | 0 个贴盒（因跑到远边界），仍 4/23 ≤1e-3，max 3.33 |

**结论：不建议修改默认参数盒。** 放宽盒只把 19_3 CX 的 zMIC 与 drc 对齐，却让 19_3 Gen 这类弱识别实验跑到更远的下界（−500 vs drc −204.8），在模拟中使优化器失败率从 0% 升到 5%、耗时翻倍，并让边界解的相对 RMSE 爆炸（中位数不变）。默认盒 + `box_constrained` 提示 + 弱识别解释是更诚实的处理；若用户要探索盒外解，应显式放宽并承担弱识别风险。

---

## 五、D 删失一阶段似然（Tobit）作为可选方法

### D1 可选路径与默认逐位不变

- 引擎新增 `tobit_slope(t, y, censored, lod=None)`、`stage_one(rows, censoring='ols'|'tobit', on_unbounded='raise'|'drop')`、`analyze(..., censoring='ols'|'tobit', on_unbounded=...)`，以及 CLI `--censoring {ols,tobit}`、`--on-unbounded {raise,drop}`。
- 默认 `censoring='ols'` 走原有代码路径，输出键、数值与 R06 逐字节一致；五方法 CLI JSON 已用 `cmp` 与 R06 `cli/*.json` 核对全部相同（见 §九）。
- Tobit 模式的 group 额外带 `n_censored`、`status`，结果额外带 `stage_one_censoring: 'tobit'`；默认模式不出现这些键。

### D2 Tobit 一阶段

对左删失正态回归 `y_i = a + b t_i + ε_i, ε_i ~ N(0, σ²)`：
- 未删失观测贡献 `0.5 z² + log σ`，删失观测（`y_i <= LOD`）贡献 `−log Φ((LOD − a − b t_i)/σ)`；`lod` 默认取该行观测到的 `log10_cfu_ml`（Foerster 数据即 100 CFU/mL → 2.0）。
- 输入沿用 Foerster 数据的 `censored` 0/1 标记（也接受文档列 `censoring` 的 `left/censored/lod/1`）；`tobit_slope` 用解析梯度 + 多起点 L-BFGS-B，观测信息 Hessian 解析计算，SE = sqrt(inv(H)[1,1])，`residual_variance = σ²`，`df = n − 2`。
- 允许同一浓度组内重复时间点（Foerster 的 `19_3_2015_WT_Spec.txt` 在剂量 50、6 h 有原始重复行，Tobit 照原文计入），仍要求至少 3 个观测、至少 2 个不同时间点。

### D3 与 R `censReg` 对照（246 组）

`validation/research_replication/r07_tobit.py`（输出 `results/r07_tobit.json`、`r07_tobit_parity.csv`）：

| 指标 | 结果 |
| --- | --- |
| 可比浓度组 | **246**（257 总行 − 3 个 Python `unbounded` − 8 个 R `se=NA`） |
| 斜率最大绝对差（ln 单位） | **1.25e-7**（最差：19_3 Spec 12.5 mg/L，Python −3.090045589 vs R −3.090045464） |
| SE 最大相对差 | **1.26e-7** |
| 目标 | ≤1e-6 量级：**达到** |

**与 R06 报告的矛盾（如实记录）**：R06 报告称 3 个“无有限 MLE”组为 19_3 CIP 0.078/0.156 与 19_3 Gen 2.5。实际检查：
- **Python `unbounded`（3 组）**：`19_3_2015_WT_Gen.txt` 2.5 mg/L、`19_3_2015_WT_Spec.txt` 50 mg/L、`22_3_2015_WT_CIP.txt` 0.15625 mg/L（这些组 t>0 全部删失，似然对斜率单调，无有限 MLE）；
- `19_3_2015_WT_CIP.txt` 0.078125 与 0.15625 mg/L 在 t=1 有未删失观测，是**有限 MLE**（斜率 −5.882/−7.269，与 R 斜率一致），但 σ 落到下界 1e-4、观测信息奇异，R `censReg` 返回 `NA` SE（这 8 个 R `se=NA` 行被跳过，不计入 246 的 SE 比较）。
R06 报告把“R 返回 NA SE”的组误当成“Python unbounded”。R07 以实际运行结果为准并保留此更正。

### D4 全删失浓度（无有限 MLE）

- `tobit_slope` 对 t>最小时间的观测全部删失（或全部删失）的组返回 `status='unbounded'`、`slope=None`、`se=None`，**不会静默拟合**。
- `stage_one(..., censoring='tobit')` 默认 `on_unbounded='raise'` 抛出可操作 `ValueError`：`Group '...' has no finite Tobit MLE: ... Remove that concentration group or call stage_one(..., on_unbounded='drop') ...`；`on_unbounded='drop'` 跳过该组。观测信息奇异（`tobit_singular`，如 σ 顶到方差下界）也按同样方式报错/剔除。
- `results/r07_tobit.json` 记录 3 个文件默认均 `raised=True`，`on_unbounded='drop'` 后各保留 11/12 个组。测试 `test_all_censored_group_is_flagged_and_raises_actionable_error` 覆盖。

### D5 lod 结构重跑模拟

`validation/research_replication/r07_tobit_lod.py`（输出 `results/r07_tobit_lod.json`、`r07_tobit_lod_summary.csv`、`r07_tobit_lod_trials.csv.gz`）：沿用 R06 `lod` 的模拟种子方案（seed 20261226，8 真值 × m∈{5,8,12,20,40} × **20 重复** = 800 数据集），把低于 LOD（2.0 log10 CFU/mL）的观测标为 `censoring='left'`，用 `stage_one(..., censoring='tobit', on_unbounded='drop')` + 五方法 + 生产 `fit_two_stage`/`profile_f_statistics`/HC3/mHK。

| m | 方法 | 有效率 | F 覆盖 | mHK 覆盖 | 联合 F | 碰边界率 | 平均丢弃组数 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | adaptive-eb | 1.000 | 0.905 | 0.961 | 0.750 | 0.619 | 8.63 |
| 8 | adaptive-eb | 1.000 | 0.881 | 0.953 | 0.706 | 0.431 | 7.53 |
| 12 | adaptive-eb | 1.000 | 0.841 | 0.905 | 0.594 | 0.331 | 6.28 |
| 20 | adaptive-eb | 1.000 | 0.841 | 0.897 | 0.556 | 0.125 | 4.33 |
| 40 | adaptive-eb | 1.000 | 0.839 | 0.888 | 0.556 | 0.125 | 1.54 |
| 5 | OLS | 1.000 | 0.963 | 0.980 | 0.894 | 0.669 | 8.63 |
| 40 | OLS | 1.000 | 0.856 | 0.919 | 0.581 | 0.319 | 1.54 |

与 R06 朴素 LOD 截断（adaptive-eb，m=8–40 有效格：F 0.213、mHK 0.786；R06 原表 0.373/0.840 含 m=5 仅 2.08% 有效的 1.000 假象；m=5 加权方法有效率 2.08%）相比：**覆盖率明显改善**（F 0.21→0.84–0.90，mHK 0.79→0.89–0.96），全部加权方法有效率 1.0（Tobit 丢弃全删失组而不是零方差拒绝；m=8–40 朴素截断原本即 100%，m=5 为 2.08%），但**仍明显低于名义 0.95**，联合 F 只有 0.56–0.75，碰边界率仍高（m=40 仍有 12.5%），且 m=5 平均丢弃 8.6/21 个浓度组、m=40 仍丢弃 1.5 个组。因此：Tobit 一阶段修复了“朴素截断导致 m=5 97.9% 加权拒绝”的崩溃，但**没有把覆盖恢复到名义水平**；m=5 的高覆盖（0.905）部分来自丢弃大量组后的宽区间，不能单独当作小样本优越的证据。如实报告，不宣称达标。

### D6 新增测试

`validation/tests/test_r07_optimization.py` 新增 9 项（C1/C2、D1–D5、A4；审稿修订后该文件共 10 项）：无约束键不出现、Foerster 2 触发/21 不触发、默认路径无 Tobit 键且 `censoring='ols'` 与默认结果相等、合成删失数据 Tobit 路径、R censReg 1e-6 子集、全删失报错/丢弃、Tobit lod 单 trial 可运行、归档布局。

---

## 六、E wild bootstrap 校准（可行性评估，未落地）

`validation/research_replication/r07_wild_bootstrap.py`（输出 `results/r07_wild_bootstrap.json`、`r07_wild_bootstrap_summary.csv`、`r07_wild_bootstrap_trials.csv`）：
- 设计：m∈{12,40} × {tau, contam} × 8 真值 × **10 重复** = **320 数据集**（R06 simulate 种子 20261226）；wild bootstrap **B=19**，Rademacher 权重，从拟合曲线+残差生成，热启动单起点重拟合全模型与 4 个受限拟合；bootstrap 种子 20261231。
- 结果（adaptive-eb）：

| m | regime | 标准边际 | 标准联合 | 校准边际（逐参数 q_j） | 校准联合（逐参数） | 校准联合（max F） | 平均 max q/Fcrit | 成本比 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 | contam | 0.925 | 0.825 | 0.841 | 0.600 | 0.838 | 1.63 | 1.36× |
| 12 | tau | 0.938 | 0.800 | 0.803 | 0.488 | 0.763 | 1.38 | 1.34× |
| 40 | contam | 0.934 | 0.800 | 0.856 | 0.638 | 0.875 | 1.57 | 1.26× |
| 40 | tau | 0.906 | 0.738 | 0.747 | 0.475 | 0.763 | 1.17 | 1.22× |

- 结论：**没有稳定改善**。逐参数校准的边际与联合覆盖全部低于标准阈值（联合 0.74–0.83 → 0.48–0.64）；max 统计量校准的联合覆盖 2 个单元略升（0.825→0.838、0.800→0.875）、1 个持平、1 个下降（0.800→0.763）。成本比 1.22–1.36× 是单起点热启动的乐观值，生产多起点会更高；B=19 分位也不稳定。因此按 E2 **只交付评估结论，不实现可选路径**。

---

## 七、F PDfunction-Reproduce 额外数据核对与许可

`validation/research_replication/r07_pd_extra_check.py`（输出 `results/r07_pd_extra_check.json`）核对 PDfunction-Reproduce 全部 `.txt` 与 v1 原始文件 SHA-256：

- **Figure4A/4B `22_3_2015_WT_CX1.txt`**：SHA-256 `97020ac…` 与 v1 `raw/19_3_2015_WT_CX.txt` **逐字节相同**（72 行、9 浓度），不是新实验。
- **Figure4A/4B `22_3_2015_WT_CX2.txt`**：SHA-256 `87a115ac…`，**v1 未收录**；96 行、12 个浓度（比 v1 CX 多 0.005/0.01/0.02 mg/L 三档），样本 ID 前缀相同（103）、同一天代码，是独立重复实验；不在 Tables S1/S2 的 20 个已发表可识别行映射中。
- **Figure4C** 的 6 个文件全部与 v1 `raw/` 对应文件逐字节相同（22_3 CIP、22_5 WHO* CIP）。
- 其他目录（Figure2/3、Table1、TableS1/S2）的差异文件是更早版本/重复实验（如 DOGK18_CIP、Figure3 的早期 WT_*），同样不并入 v1。
- 额外一致性检验：对 CX2 用 Tobit 一阶段 + 引擎 OLS/adaptive-eb 拟合（12 组，`GRID_CONSISTENT`），点估计 ψmax 0.848、ψmin **−20（触发 `box_constrained: psiMin=lower`）**、κ 0.169、zMIC 1.59e-4；与 v1 的 19_3 CX（ψmin −0.279、κ 2.06）和 22_3 CX（ψmin −0.379、κ 1.42）差别很大，属于弱识别边界实验。**结论：仅作为可选一致性记录，不并入数据集 v1，不改 v1 的 CSV/校验和**（`checksums.json` 保持不变）。
- **许可证关系**：Foerster 数据与 PDfunction R 代码为 **GPL-3.0**；EcoLab 项目代码为 **MIT**。数据/第三方脚本的 GPL 不自动传染到独立编写的 MIT 代码，但再分发 GPL 数据或其衍生文件时应保留 GPL-3.0 声明与来源、提供对应源码/获取方式，不能把 GPL 数据重新标为 MIT。建议：`validation/datasets/foerster-2016-timekill-v1/` 与任何 PDfunction 额外文件保留在独立目录，附 GPL-3.0 许可文本与 `README.md` 来源说明；MIT 仅覆盖 EcoLab 原创代码；不要把 GPL 原始数据打包进声称纯 MIT 的产物中（或在产物许可清单中明确区分）。本轮未新增 PDfunction 文件到源码树，仅在报告 `results/` 记录哈希与检查结果。

---

## 八、与既有报告的矛盾与更正汇总

1. **R06 模拟覆盖率阈值自由度错误**（见 B1）：`r06_validation.py merge()` 用 `m−4` 代替 `n_groups−4=17`，使 m=5 阈值变为 `F(1,1)=161.45`（正确 `F(1,17)=4.451`），R06 报告的 m=5 覆盖 1.000 及 m=8/12 高覆盖、m=40 低覆盖均受影响；已修复脚本并用现有 trials 重算（`results/r07_r06_coverage_corrected.csv`），修正后 adaptive-eb 非 lod F 覆盖 0.942–0.951。
2. **R06 报告 3 个 unbounded 组识别错误**（见 D3）：实际为 19_3 Gen 2.5、19_3 Spec 50、22_3 CIP 0.15625；19_3 CIP 0.078/0.156 是有限 MLE（σ 到边界，R NA SE）。
3. **“100% 落在区间内”口径**（见 B3）：改述为点估计复现度，不是独立区间覆盖率验证。
4. **m=5 覆盖 1.000 的原因**（见 B1）：R06 `merge()` 误用 `F(1, m−4)`；m=5 用了 `F(1,1)=161.45` 而非 `F(1,17)=4.451`，修正后 m=5 F 覆盖 0.9488；区间宽度仅略大于 m=40（log 宽度 0.79 vs 0.73），并非占满参数盒。
5. **ψmin/κ 相对 RMSE 的归因**（见 B2）：不是优化器失败或 m 的系统性退化，而是浅曲线真值 + 弱可识别平坦脊 + 边界/相对尺度；有 17 个极端解复拟合与轮廓覆盖证据。
6. **放宽参数盒**（见 C3）：只改善 1 个真实文件的 drc 对齐，却使优化器失败率 5%、耗时翻倍、边界解 RMSE 爆炸；不建议改默认盒。
7. **Tobit lod 覆盖**（见 D5）：明显改善但未达名义 0.95，且依赖丢弃无有限 MLE 的组；不宣称达标。

---

## 九、测试与验收



- Python：`python -m pytest validation/tests -q` → **217 passed**（55.5 s；R06 208 + 新增 9；日志 `logs/python-tests-r07.log`）。注：该计数为 R07 当时口径；审稿修订后最终批次为 229 项（修订前 227 + 新增 2 项回归测试），见 `docs/changelog.md` 文首。
- Node：`node --test` → **988 通过 / 0 失败**（单核约 7 分钟；日志 `logs/node-tests-r07.log`；首次与宽度模拟并发运行时 release 测试因 CPU 争用超时，单独重跑全绿）。
- `npm run check:version`、`npm run audit:data`、`npm run check:syntax`、`npm run build:web` 全部通过（日志 `logs/checks-build-r07.log`）。
- 默认 CLI 五方法输出与 R06 `cli/*.json` 逐字节相同（`cmp` 全 IDENTICAL；日志 `logs/cli-byte-identical-r07.log`）。
- MANIFEST：`shasum -a 256 -c MANIFEST.sha256` 全部 OK。
- 文档过期检索：见 §二 A2 命令与结果；另有 `node --test scripts/tests/claims-ledger.test.js` 通过（R07 文档未触发 superseded-number 警告）。

---

## 十、复现命令

```bash
# 环境（Python 3.13；numpy 2.5.5 / scipy 1.18.1 / pandas 3.1.2 / pytest 8.4.2；Node 22.23.4）
python -m venv .venv && . .venv/bin/activate
pip install -r validation/requirements.txt pandas matplotlib

# A4 归档检查
ls validation/research_replication/archive/   # v1-v4 + README；v5 在上一级

# B1 宽度/信息量（seed 20261226，5 重复/单元，8 进程）
python validation/research_replication/r07_evidence.py width --replicates 5 --workers 8 --out <report>/results
# B2 机制复分析（读取 R06 trials）
python validation/research_replication/r07_evidence.py mechanism --trials <r06-report>/results/r06_trials.csv.gz --out <report>/results

# C3 放宽盒实验（240 压力题 + 960 覆盖数据集 + 23 真实文件）
python validation/research_replication/r07_box_relaxation.py --workers 8 --out <report>/results

# D3/D4 Tobit 对照与全删失检查
python validation/research_replication/r07_tobit.py --out <report>/results
# D5 Tobit lod 模拟（seed 20261226，20 重复）
python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 8 --out <report>/results

# E wild bootstrap 原型（m∈{12,40}、tau/contam、B=19、10 重复）
python validation/research_replication/r07_wild_bootstrap.py --replicates 10 --B 19 --workers 8 --out <report>/results

# F PDfunction 额外数据核对
python validation/research_replication/r07_pd_extra_check.py --pd <PDfunction-Reproduce> --out <report>/results

# 测试与构建
python -m pytest validation/tests -q
npm test
npm run check:version && npm run audit:data && npm run check:syntax && npm run build:web
```

---

## 十一、交付物

- 源码包：完整源码树（新脚本、测试与文档，含 `docs/R07-optimization.md`、`docs/INDEX.md`、`SOURCE-README.md`）。
- 报告包：`REPORT.md`/`REPORT.html`、`summary.json`、`MANIFEST.sha256`、`docs/R07-optimization.md`、`results/`（R07 新结果 + R06 对照输入）、`logs/`（Python/Node/构建/模拟）、`external/`、`CHANGES-SUMMARY.md`（一页变更与结论摘要）。
