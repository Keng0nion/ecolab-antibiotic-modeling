# R09：统计覆盖率提升——Tobit 一阶段可选 HC3 profile 区间校准（不新增功能）

日期：2026-12-25（JST）　·　验证程序 `1.6.0 → 1.7.0`　·　应用版本保持 `6.2.1`
输入：R07 源码与证据包（`EcoLab-6.2.1-other-artifacts.zip` 的 `inspection/evidence/r07/`，含 `tobit-lod`、`tobit-confirmatory`、`production-aligned`、`width`）、R07 报告证据包（`tobit-hc3-validation/`）、main @ `12219070335bcf8869cad86b121fce1f9809e028`。
范围：Tobit 一阶段覆盖率校准（A 可选 HC3 profile 区间、B 覆盖率证据与宽度代价、C 复现能力、D 测试与文档）；不改 JS 应用/科学核心，不改默认路径输出，不改论文数值。
约束：应用版本保持 `6.2.1`；`src/`、`index.html`、`schemas/`、`data/`、`paper/` 零改动；Foerster 数据集 v1 内容与校验和不变；默认路径输出逐字节不变；不修改既有测试阈值/断言；不引入新功能；不改论文结论数值。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 核实缺口 | 任务书 Tobit 数字 **0.8961 / 0.8867 / 0.8605 / 0.8172 / 0.8285**（m=5..40）是**确认性扩展**（IDs 20–99，640 数据集/m，seed 20261226）的 adaptive-eb `coverage_f`；R07 基线 20 重复（IDs 0–19，800 数据集）为 **0.8969 / 0.8781 / 0.8453 / 0.8438 / 0.8406**；两者同指标、不同 replicate 集，统计一致。来源：`inspection/evidence/r07/tobit-confirmatory/replicates-20-99-summary.csv`、`tobit-lod/r07_tobit_lod_summary.csv`、`docs/R07-optimization.md` §D5、论文 §4.4。 |
| 机制 | 高删失组（10–11/12 删失）的 Tobit 观测信息 SE 反保守（`z=(slope−truth)/se` 可达 −612.9/+261.7；σ 顶到下界 1e-4 仍被接受；`tobit_maxiter` 占 22.1%）；adaptive-eb 在 Tobit 删失下先验 df 过小（d0≈0.8–2.7、λ≈0.133、权重比≈29.6），极端小 SE 组获得极大逆方差权重，使 F 统计量在真值处爆炸。欠覆盖主要来自 `psiMin`（基线 F 0.6188–0.90；HC3 0.85–0.9625）。 |
| A 可选 HC3 profile 区间 | `analyze(..., hc3_intervals=True)` / `_analyze_groups(..., hc3_intervals=True)` 新增 `hc3_profile_intervals` 与 `hc3_thresholds`：逐参数 `q_j = max(1, HC3 factor)`（非有限因子用 `1e9`），阈值 `0.5·n·log1p(q_j·F(1,n−4;0.95)/(n−4))`，端点用现有 `_Profile` 缓存 + `_find_endpoint`（延续法 + Brent）。默认 `hc3_intervals=False` **不新增任何键、输出逐字节不变**；CLI 新增可选 `--hc3-intervals`。 |
| B 覆盖率（基线 800 数据集，adaptive-eb） | F 覆盖 0.8969/0.8781/0.8453/0.8438/0.8406（总体 **0.8609**）→ 可选 HC3 **0.9812/0.9688/0.9453/0.9500/0.9500（总体 0.9591）**；HC3+mHK 总体 **0.9672**；联合 F 0.7375/0.7062/0.6000/0.5500/0.5625（总体 0.6312）→ 联合 HC3 **0.9438/0.9125/0.8125/0.8250/0.8062（总体 0.8600）**；联合 HC3+mHK 总体 0.8863。独立块 IDs 100–199（R07 报告证据）同方向：F 0.9113/0.8981/0.8538/0.8203/0.8244 → HC3 **0.9847/0.9719/0.9562/0.9400/0.9219**。 |
| 宽度代价 | HC3 区间比 F 区间宽：基线块（IDs 0–19，本线程 800 数据集）adaptive-eb 宽度因子中位数 **3.39/2.93/2.04/1.87/1.73**（m=5..40），总体中位数 2.12、p90 51.1、p95 747、p99 18,596、均值 36,189（极端尾）；R07 报告证据块（IDs 100–199）`hc3-width-summary.csv` 中位数 **3.70/2.48/2.20/1.83/1.60**，q90 1081/105/26.3/7.21/4.26，q95 9365/1643/106/18.2/9.71。HC3 是“覆盖换宽度”的校准，不是无损改进。 |
| C 复现能力 | `r07_tobit_lod.py` 恢复 `--replicate-start`、`--methods`、`--include-hc3`；默认 20 重复输出字段/JSON 与 R07 基线一致；`--include-hc3` 输出 HC3/HC3+mHK/Bonferroni/Scheffé 覆盖、联合覆盖、宽度因子与逐参数 `covered_*`/`F_*`/`hc3_q_*`（对齐 R07 报告证据 `tobit-hc3-validation` 的 summary 列）。 |
| D 测试与文档 | 新增 `validation/tests/test_r09_optimization.py` **8 项**（只新增，不改既有测试）；Python 基线 253 → **261 passed**。新增本文档；`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` 同步；`validation/__init__.py` `1.6.0 → 1.7.0`。 |
| 默认路径与论文数值 | 默认 `analyze()` 与 CLI 五方法 JSON 与改动前**逐字节相同**（`cmp` 全 IDENTICAL）；`profile_intervals`/`robust_profile_intervals`/`familywise_profile_intervals` 不变；`paper/`、`docs/claims-ledger.md`、R07 证据包、`paper_number_check.py` 期望值不改；`paper_number_check.py --root <R07 报告证据包>` 通过。论文报告的 Tobit F 覆盖 0.841–0.897 / 0.817–0.896 与“默认 F 区间仍低于 0.95”的结论仍由默认路径复现；HC3 是 opt-in 校准，不改变默认声明。 |
| 未落地（调研记录） | conformal 预测带（可交换性限制 + JS 分析 2.2.0 冻结）、wild bootstrap（R07 无稳定改善，需 null-restricted studentized bootstrap 重计算）、联合 F 多重性（R06 familywise Scheffé/Bonferroni 已解决）、EB 先验 df 下限/收缩下限（C2，后续可选）、Tobit 退化拟合守卫（诊断显示可把 F 覆盖升至 0.9377 总体，但改变保留组估计对象，本轮不默认）、profile 形状/单侧阈值（Raue 2009 / 0.5χ²₀+0.5χ²₁，后续）。详见 §六。 |

---

## 二、A 可选 HC3 profile 区间

### A1 实现

`validation/models/two_stage_regoes.py`：

- 新增 `_hc3_intervals(profs, z_best, n, h0_by_param, hc3_factors)`：对每个参数 `j`，取 `q_j = max(1, hc3_factor_j)`（非有限用 `1e9`），阈值 `thr_j = 0.5·n·log1p(q_j·F(1, n−4; 0.95)/(n−4))`；用现有 `_Profile` 缓存与 `_find_endpoint(prof, thr_j, ±1, h0_j)` 求左右端点；返回 `{name: {...}}` 与 `{name: thr_j}`。区间字段：`low`、`high`、`low_at_bound`、`high_at_bound`、`delta_nll_low`、`delta_nll_high`、`threshold`、`threshold_factor`、`hc3_factor`、`confidence=0.95`、`type='profile_F_hc3'`、`method='continuation_brent'`。
- `analyze(..., hc3_intervals=False)` 与 `_analyze_groups(..., hc3_intervals=False)` 新增末尾可选参数；仅当 `hc3_intervals=True` 且 `status == 'GRID_CONSISTENT'` 时计算并加入 `hc3_profile_intervals`、`hc3_thresholds`，并在 `limitations` 末尾追加一句说明；默认 False 时结果字典的键、顺序、数值与旧版完全一致。
- CLI `main()` 新增 `--hc3-intervals`（`action='store_true'`，默认 False），透传 `analyze(..., hc3_intervals=...)`；默认五方法 JSON 不变。
- 等价关系：`F_j ≤ q_j·F(1, n−4; 0.95)` ⇔ `ΔNLL_j ≤ 0.5·n·log1p(q_j·F(1, n−4; 0.95)/(n−4))`；与 R07 报告证据脚本 `r07_tobit_lod.py` 的 `cov_hc3 = ok & (F <= q_hc3 * fcrit)` 同一口径。`q_j ≥ 1` 保证 HC3 区间永不窄于边际 F 区间；非有限 `q_j` 用 `1e9` 使区间触盒（由 `low_at_bound`/`high_at_bound` 标记）。

### A2 默认路径不变的证据

- `analyze(rows, 'adaptive-eb')` 与 `analyze(rows, 'adaptive-eb', hc3_intervals=False)` 相等，且不含 `hc3_profile_intervals`/`hc3_thresholds`；`analyze(rows, 'OLS')` 同样不含。
- CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与改动前 `~/.capy/work/r08/baseline-cli/` 逐字节相同（`cmp` 全 IDENTICAL）。
- 既有测试 `test_r07_optimization.py`、`test_r08_optimization.py` 零改动、全部通过。

---

## 三、B 覆盖率证据与宽度代价

### B1 基线 800 数据集（seed 20261226，20 重复，8 真值 × 5 m，5 方法）

运行：`r07_tobit_lod.py --replicates 20 --workers 4 --include-hc3 --out ~/.capy/work/r09/after-tobit-hc3`；Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2；4 workers；elapsed **521.4 s**（8m44s；设备负载 ~6.4–17.1，共享 8GB MacBook Air）；4,000 trial 行（800 数据集 × 5 方法）。R07 基线同一设计 8 workers 为 167.7 s（`tobit-lod/config.json`），耗时差异来自 worker 数与设备负载。

**adaptive-eb 按 m（`r07_tobit_lod_summary.csv`）**

| m | F 覆盖 | mHK | **HC3** | HC3+mHK | Bonferroni | Scheffé | 联合 F | 联合 HC3 | 联合 HC3+mHK | 联合 Scheffé | 碰边界率 | 平均丢弃组 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 0.8969 | 0.9594 | **0.9812** | 0.9875 | 0.9438 | 0.9625 | 0.7375 | 0.9438 | 0.9688 | 0.9062 | 0.6188 | 8.61 |
| 8 | 0.8781 | 0.9516 | **0.9688** | 0.9797 | 0.9406 | 0.9625 | 0.7062 | 0.9125 | 0.9375 | 0.9000 | 0.4250 | 7.54 |
| 12 | 0.8453 | 0.9125 | **0.9453** | 0.9547 | 0.9250 | 0.9641 | 0.6000 | 0.8125 | 0.8438 | 0.8625 | 0.3375 | 6.30 |
| 20 | 0.8438 | 0.8938 | **0.9500** | 0.9547 | 0.9078 | 0.9375 | 0.5500 | 0.8250 | 0.8375 | 0.7688 | 0.1125 | 4.35 |
| 40 | 0.8406 | 0.8891 | **0.9500** | 0.9594 | 0.9078 | 0.9359 | 0.5625 | 0.8062 | 0.8438 | 0.7812 | 0.1250 | 1.54 |
| 平均 | **0.8609** | 0.9212 | **0.9591** | 0.9672 | 0.9250 | 0.9525 | 0.6312 | 0.8600 | 0.8863 | 0.8438 | 0.3238 | 5.67 |

**adaptive-eb 逐参数（同一 800 数据集，`covered_f_*`/`covered_hc3_*`）**

| m | F psiMax | F psiMin | F kappa | F zMIC | HC3 psiMax | HC3 psiMin | HC3 kappa | HC3 zMIC |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 0.9125 | 0.9000 | 0.8938 | 0.8812 | 0.9875 | 0.9625 | 0.9875 | 0.9875 |
| 8 | 0.9312 | 0.7938 | 0.9000 | 0.8875 | 0.9875 | 0.9312 | 0.9688 | 0.9875 |
| 12 | 0.9438 | 0.7250 | 0.8750 | 0.8375 | 0.9688 | 0.8812 | 0.9750 | 0.9562 |
| 20 | 0.9500 | 0.6188 | 0.8688 | 0.9375 | 0.9812 | 0.8500 | 0.9750 | 0.9938 |
| 40 | 0.9562 | 0.6250 | 0.8625 | 0.9188 | 0.9812 | 0.8562 | 0.9812 | 0.9812 |
| 总体 | 0.9388 | **0.7325** | 0.8800 | 0.8925 | 0.9812 | **0.8962** | 0.9775 | 0.9812 |

读法：HC3 把总体边际覆盖从 0.8609 提到 0.9591（接近名义 0.95），主要修复 `psiMin`（0.7325 → 0.8962）与 `kappa`/`zMIC`（0.88–0.89 → 0.98）；`psiMin` 在 m=20/40 仍只有 0.85–0.86，HC3 不是万能。联合覆盖从 0.6312 提到 0.8600（HC3+mHK 0.8863），仍低于 0.95；若需要同时覆盖，应使用 familywise 组合：HC3+Bonferroni 联合 **0.9350**（边际 0.9828）、HC3+Scheffé 联合 **0.9600**（边际 0.9894），宽度中位数 2.87/3.53、p90 70.3/85.1（预研 B1 同一 800 数据集；本线程从 trials 复算一致）。单独 familywise Scheffé 联合 0.8438，因为 HC3 是逐参数校准而非同时校准。

**其他方法（同一 800 数据集，`coverage_f` → `coverage_hc3`）**

| 方法 | m=5 | m=8 | m=12 | m=20 | m=40 |
| --- | ---: | ---: | ---: | ---: | ---: |
| OLS | 0.9625 → 0.9891 | 0.9062 → 0.9828 | 0.8141 → 0.9719 | 0.7969 → 0.9609 | 0.8578 → 0.9750 |
| WLS | 0.8500 → 0.9547 | 0.8688 → 0.9516 | 0.8391 → 0.9438 | 0.8406 → 0.9453 | 0.8381 → 0.9513 |
| adaptive | 0.9703 → 0.9953 | 0.9250 → 0.9828 | 0.8922 → 0.9625 | 0.8625 → 0.9594 | 0.8844 → 0.9719 |
| adaptive-eb | 0.8969 → 0.9812 | 0.8781 → 0.9688 | 0.8453 → 0.9453 | 0.8438 → 0.9500 | 0.8406 → 0.9500 |
| eb-r04 | 0.8953 → 0.9812 | 0.8781 → 0.9688 | 0.8453 → 0.9453 | 0.8438 → 0.9500 | 0.8406 → 0.9500 |

### B2 独立块 IDs 100–199（R07 报告证据 `tobit-hc3-validation/`）

R07 报告证据包（`~/.capy/work/r08/r07-evidence/inspection/evidence/r07/tobit-hc3-validation/`，source hash `r07_tobit_lod.py` 26241a…，seed 20261226，replicates 100，replicate_start 100，800 数据集/m）给出同方向结果（adaptive-eb）：

| m | F 覆盖 | mHK | **HC3** | HC3+mHK | 联合 F | 联合 HC3 | 联合 HC3+mHK |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 0.9113 | 0.9722 | **0.9847** | 0.9916 | 0.7800 | 0.9500 | 0.9725 |
| 8 | 0.8981 | 0.9434 | **0.9719** | 0.9762 | 0.7338 | 0.9150 | 0.9288 |
| 12 | 0.8538 | 0.9075 | **0.9562** | 0.9628 | 0.6288 | 0.8488 | 0.8675 |
| 20 | 0.8203 | 0.8722 | **0.9400** | 0.9444 | 0.5050 | 0.7962 | 0.8088 |
| 40 | 0.8244 | 0.8631 | **0.9219** | 0.9306 | 0.4812 | 0.7312 | 0.7588 |

该块 `mc-intervals.csv`（dataset-cluster bootstrap，5000 重抽，seed 20261232）给出 adaptive-eb `coverage_hc3` 的 MC 95% 区间：m=5 [0.9797, 0.9894]、m=8 [0.9647, 0.9784]、m=12 [0.9481, 0.9638]、m=20 [0.9306, 0.9491]、m=40 [0.9116, 0.9316]；`coverage_f` 分别为 [0.8981, 0.9238]、[0.8847, 0.9116]、[0.8378, 0.8688]、[0.8053, 0.8353]、[0.8100, 0.8384]。两块（IDs 0–19 与 100–199）都显示 HC3 明显缩小欠覆盖，但 m=20/40 的 HC3 边际覆盖在独立块仍低于 0.95（0.9400/0.9219），因此**不能宣称“全部 m 达到 0.95”**；可宣称“可选 HC3 把 Tobit LOD adaptive-eb 边际覆盖从 0.82–0.91 提到 0.92–0.985，接近名义，但 m=20/40 仍略低，且联合覆盖仍低于 0.95”。

### B3 宽度代价

宽度因子 = 每个数据集 4 个参数的 `sqrt(max(1, q_hc3))` 均值（与 R07 报告证据 `hc3-width-summary.csv` 的 `mean_hc3_width_factor` 同口径）。**基线块（IDs 0–19，本线程 800 数据集，adaptive-eb）**：

| m | 中位数 | q90 | q95 | q99 | 均值 | 最大 | >2 比例 | >10 比例 | >100 比例 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 3.39 | 675 | 9482 | 107600 | 31576 | 4.70e6 | 0.675 | 0.331 | 0.150 |
| 8 | 2.93 | 816 | 4550 | 51880 | 1613 | 7.25e4 | 0.631 | 0.275 | 0.163 |
| 12 | 2.04 | 28.2 | 151 | 2613 | 147735 | 2.36e7 | 0.506 | 0.156 | 0.056 |
| 20 | 1.87 | 5.54 | 13.4 | 176 | 20.4 | 2246 | 0.450 | 0.069 | 0.019 |
| 40 | 1.73 | 4.30 | 7.53 | 15.4 | 2.60 | 19.9 | 0.394 | 0.044 | 0.000 |
| 总体 | **2.12** | **51.1** | 747 | 18596 | 36189 | 2.36e7 | 0.531 | 0.175 | 0.0775 |

基线块逐参数（合并 m，800 个/参数）：中位数 psiMax 1.34 / psiMin 2.16 / kappa 1.92 / zMIC 1.82；p90 7.38 / 49.8 / 22.4 / 59.7；p99 112 / 19044 / 9674 / 32813；非有限 0 / 3 / 0 / 3（共 6 个参数值，3 个数据集）。198/800 数据集至少一个 `q_hc3 > 100`，49/800 `> 1e6`；`q_hc3` 与删失比例负相关（Spearman psiMax −0.225、psiMin −0.342、kappa −0.295、zMIC −0.433）。

**R07 报告证据块（IDs 100–199，`hc3-width-summary.csv`，adaptive-eb）**：

| m | 中位数 | q90 | q95 | q99 | >2 比例 | >10 比例 | >100 比例 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 3.70 | 1081 | 9365 | 445638 | 0.691 | 0.331 | 0.178 |
| 8 | 2.48 | 105 | 1643 | 80429 | 0.585 | 0.229 | 0.102 |
| 12 | 2.20 | 26.3 | 106 | 13342 | 0.555 | 0.156 | 0.051 |
| 20 | 1.83 | 7.21 | 18.2 | 130 | 0.430 | 0.079 | 0.011 |
| 40 | 1.60 | 4.26 | 9.71 | 43.6 | 0.310 | 0.048 | 0.008 |

两块中位数接近（1.6–3.7 倍），但极端尾差异大（基线块总体 p90 51.1、均值 36,189；R07 证据块 m=5 均值 109,440）。预研 B1 的 80 数据集实际 profile 宽度核对（共同非触界子集 107 个区间）显示 `sqrt(thr)` 在 z 空间低估 HC3 实际宽度约 14%（1.695 vs 1.927），theta 空间受 `exp(·)` 放大（2.687）；50.4% 的区间至少一端触界（m=5 68.5%、m=40 35.7%），触界区间宽度比恒为 1，会低估宽度代价。因此 HC3 只作为 opt-in 校准，不替换默认 F 区间；默认报告仍以 F/mHK/familywise 为准，HC3 用于需要覆盖优先且能接受宽区间的场景。

### B4 机制诊断（只作证据，不改默认）

- 基线 800 数据集保留的 12,266 组：`tobit` 7,829、`tobit_maxiter` 2,710（22.1%）、`ols` 1,727；`rv<=1e-6` 102 组（93 数据集）、`rv<=1e-4` 293 组（231 数据集）、`se<0.01` 141 组。
- 20 数据集诊断（scenario 1、m=12、287 组）：`z=(slope−truth)/se` 的 IQR 1.613（标准正态 1.349）、`|z|>1.96` 14.6%、99% 分位 14.08；最差 `z=−612.9`（se=0.0016、σ=0.0001、10/12 删失）、`z=+261.7`（se=0.0031、σ=0.00032、10/12 删失）。
- 退化拟合过滤诊断（`~/.capy/work/r09/filter_hc3_results.csv`，同一 800 数据集，adaptive-eb）：丢弃 `rv<=1e-4` 且 `tobit_maxiter` 的组后，F 覆盖总体 0.8609 → 0.9377（m=5..40：0.9796/0.9562/0.9406/0.9172/0.8953），HC3 覆盖总体 0.9812（m=5..40：0.9953/0.9875/0.9906/0.9688/0.9641），联合 HC3 0.9337（HC3+mHK 0.9499）；但平均保留组数从 15.33 降到 11.66，改变了“条件于保留组”的估计对象。本轮不把它作为默认或可选 API，只记录为后续候选（若要做，需单独预注册并报告保留组变化）。
- 非 LOD production-aligned（R06/R07 修正后，adaptive-eb，60 重复，21,600 数据集）：F 覆盖 0.9423–0.9510、mHK 0.9639–0.9695、联合 F 0.8344–0.8539、联合 Scheffé 0.9812–0.9878；该缺口已接近名义，且联合 F 低是多重性定义结果，R09 不改默认区间。

---

## 四、C 复现能力：`r07_tobit_lod.py`

`validation/research_replication/r07_tobit_lod.py` 恢复 R07 报告证据所用的 HC3 能力，同时保持默认输出与 R07 基线一致：

- 新增 `--replicate-start`（默认 0）、`--methods`（默认五方法）、`--include-hc3`（默认 False）。
- `trial((scenario, m, i))` 默认返回与 R07 基线完全相同的 13 个字段（`scenario, m, replicate, method, valid, reason, dropped_groups, n_groups, coverage_f, coverage_mhk, joint_f, boundary, rel_rmse`）；`trial((scenario, m, i), include_hc3=True)` 或 5 元组任务额外返回 `coverage_hc3`、`coverage_hc3_mhk`、`coverage_bonferroni`、`coverage_scheffe`、`joint_mhk`、`joint_hc3`、`joint_hc3_mhk`、`joint_bonferroni`、`joint_scheffe`、宽度因子、逐参数 `covered_f_*`/`covered_hc3_*`/`covered_hc3_mhk_*`、`F_*`、`hc3_q_*`。
- 默认 summary CSV 列与旧版一致（`m, method, n_total, n_valid, valid_rate, coverage_f, coverage_mhk, joint_f, boundary_rate, rel_rmse, mean_dropped_groups`）；`--include-hc3` 时增加 HC3 等列（包含 R07 报告证据 `tobit-hc3-validation/r07_tobit_lod_summary.csv` 的全部 23 列并额外增加 `joint_mhk`，共 24 列）。
- 默认 JSON 字段与旧版一致；仅 `--replicate-start != 0` 时加 `replicate_start`，`--include-hc3` 时 note 追加说明。
- `simulate_lod` 未改；既有 `test_r07_optimization.py::test_tobit_lod_simulate_trial_runs` 与 `test_r08_optimization.py::test_tobit_lod_simulate_matches_r06_lod_truncation` 通过。

---

## 五、D 测试

新增 `validation/tests/test_r09_optimization.py`（8 项，只新增，不改既有测试）：

| 测试 | 覆盖 |
| --- | --- |
| `test_default_analyze_has_no_hc3_keys` | 默认 `analyze` 无 `hc3_profile_intervals`/`hc3_thresholds`；`hc3_intervals=False` 与默认相等；OLS 无 HC3 键 |
| `test_hc3_profile_intervals_opt_in_and_formula` | HC3 键集合、阈值公式、`hc3_factor >= 1`、区间含估计值、端点 `delta_nll` 与阈值差 <5e-3、包含边际 F 区间、`type/confidence`、严格 JSON、`limitations` 说明 |
| `test_hc3_threshold_equals_f_threshold_when_factor_below_one` | `q<=1` 时 HC3 阈值/端点等于 F 边际区间 |
| `test_hc3_intervals_tobit_path` | Tobit 合成删失夹具上 `analyze(..., censoring='tobit', hc3_intervals=True)` 返回 HC3 区间；默认 Tobit 无 HC3 键 |
| `test_tobit_lod_trial_default_keys_unchanged` | `trial((0,12,0))` 5 行、旧 13 键集合不变、至少 1 行 valid |
| `test_tobit_lod_trial_include_hc3` | `include_hc3=True` 的 HC3/HC3+mHK/联合覆盖单调性、逐参数键、宽度因子 |
| `test_tobit_lod_tasks_replicate_start` | `_tasks` 默认 800 任务、`replicate_start` 范围、`methods`/`include_hc3` 透传 |
| `test_tobit_lod_summary_columns` | 默认 summary 列顺序不变；HC3 summary 含全部新增列 |

---

## 六、调研但未落地的方向（记录）

R09 调研由 3 个只读子代理完成（A 覆盖率缺口与证据核实、B 可借鉴统计方法、C 代码与测试现状），报告见 `~/.capy/work/r09/{A,B,C}.md`；Captain 覆盖率审计见 `00-账本/覆盖率审计-2026-12-25.md`；第二轮文献扫描见 `00-账本/文献扫描-2026-12-25-覆盖率校准.md`。以下方向经评估后本轮不落地：

| 方向 | 证据/收益 | 不落地原因 |
| --- | --- | --- |
| Conformal 预测带有限样本修正 / CV+ / jackknife+ | 可交换场景已达名义（模拟 79.57%；真实 80.23/90.18/95.24%）；`ceil((n+1)(1−α))` 已在 JS 引擎/benchmark lib 实现；Mondrian 已评估（88.9/82.4/81.2%）；CV+ 未实现 | 真正限制是可交换边界（内置 12 条对同条件其他 300 条 21.19%，跨轮次 51.0%，跨条件 24.53%），不是算法；JS 分析 2.2.0 与 `src/` 冻结，不能改算法/半径/schema/版本 |
| Wild bootstrap 改进（B=199 + max-stat + Mammen+HC2） | R07 原型 B=19、逐参数校准、Rademacher 无 HC2、单起点，无稳定改善；R08 已修 Mammen 方差；Captain 线程已完成 r=√5 重跑（`00-账本/wild-bootstrap-重跑-2026-12-25.md`）：Mammen 臂 marginal 4/4 格低于标准、joint 2 格变差/2 格持平，旧 r=√2 唯一亮点 12/contam（+0.0500）消失，「无稳定改善」结论更强；预期 max-stat 联合 0.85–0.90，仍难到 0.95 | 需新方法/重计算（320 数据集 B=199 约 5–20 min/8 进程；完整 null-restricted bootstrap 更重）；论文明确“无稳定改善，不做 bootstrap 校正”；属未来工作 |
| 联合 F 覆盖 0.834–0.854 | 4 个边际 95% 区间未做多重性校正的定义性结果；R06 familywise Scheffé 0.981–0.988 / Bonferroni 0.946–0.958 已提供 | 不是算法失败；不应改边际区间去“修”联合 F；论文 Table 7 已并列 Joint F/Joint Scheffé |
| EB 先验 df 下限 / 收缩下限（B 的 C2） | Tobit LOD 下 adaptive-eb d0≈0.8–2.7、λ≈0.133、权重比≈29.6；`adaptive` λ≈0.213、权重比≈5.5，F 覆盖每个 m 更高（0.970/0.925/0.892/0.862/0.884） | 改变权重/拟合与默认 adaptive-eb 行为；需 opt-in 参数、非 LOD 8 结构回归检查与更多证据；本轮优先做更小的 HC3 区间校准 |
| Tobit 退化拟合守卫（σ 顶界 / `tobit_maxiter` 丢弃） | 诊断显示 F 覆盖总体 0.8609 → 0.9377、HC3 0.9812；但平均保留组数 15.33 → 11.66，改变“条件于保留组”的估计对象 | 改变 stage-one 保留组与默认 Tobit 行为；需单独预注册与保留组分层报告；本轮只记录诊断 |
| 边界参数单侧阈值（0.5χ²₀+0.5χ²₁ / Feldman–Cousins） | 文献扫描第二轮建议；ψmin 触界、κ 大时 Wald/双侧 F 不适用 | 需新阈值/新 API 与新模拟设计（n−p=6–20、删失率 0/25/75%）；属新功能/后续轮次 |
| Profile 形状/可识别性分类（Raue 2009） | 区分结构/实际不可识别、边界单侧区间、自适应网格 | 不直接提高覆盖率；若加进引擎/API 属新功能；可作后续诊断原型 |
| 放宽参数盒 | R07 C3 已证无覆盖收益（边际最多差 0.0016、联合逐格相同）、RMSE 爆炸（0.63–1.43 → 5.92–31.34）、优化器失败 0→5.4%、真实数据 max 相对差 0.775→4.62 | 明确否决，保留默认盒与 `box_constrained` 提示 |
| 文档/数字不一致（R07 doc 第 24/236 行、R06 doc tau m=40 Scheffé、HC2 Mammen 未重跑、环境版本混写等） | 见 `~/.capy/work/r09/A.md` §7 | 非覆盖率主目标；交文档审计线程/后续轮次，本轮不改历史文档数值（除 R09 文档记录） |

---

## 七、与既有报告的矛盾与更正汇总

1. **任务书 Tobit 数字 vs R07 基线**：任务书 0.8961/0.8867/0.8605/0.8172/0.8285 是确认性扩展（IDs 20–99，640 数据集/m；`tobit-confirmatory/replicates-20-99-summary.csv`；论文范围 0.817–0.896）；R07 基线 20 重复（IDs 0–19，800 数据集）为 0.8969/0.8781/0.8453/0.8438/0.8406（`tobit-lod/r07_tobit_lod_summary.csv`；论文范围 0.841–0.897）。两者同指标、不同 replicate 集，统计一致；引用时必须标明基线/扩展。
2. **R07 报告证据 `tobit-hc3-validation` 未进入论文**：R07 报告证据包已有 IDs 100–199 的 HC3/HC3+mHK/Bonferroni/Scheffé 覆盖（adaptive-eb HC3 0.9847/0.9719/0.9562/0.9400/0.9219），但论文 §4.4 只报告 F/mHK/联合 F，未报告 HC3；R09 把 HC3 作为可选 profile 区间引入公共仓库并补充证据，不修改论文数值。
3. **R07 文档第 24 行 vs 第 255 行**：第 24 行“最大统计量联合覆盖 2 个单元改善、1 个持平、1 个变差”与第 255 行“三个单元改善、一个单元下降”不一致；表 `docs/R07-optimization.md:250-253` 支持 3 改善/1 变差。R09 不改历史文档，记录于此。
4. **R07 文档第 236 行“全部加权方法有效率 1.0”**：`r07_tobit_lod_summary.csv` 中 m=40 WLS `n_valid=159/160`（valid_rate 0.99375）；adaptive-eb 全部 160/160 valid。R09 的 `r07_tobit_lod.py` 默认输出保留该事实。
5. **R07 文档第 205 行“ln 单位”**：R08 已把 `r07_tobit.py` docstring 改为 log10 单位（引擎与 R 表均为 log10）；R07 文档表仍写“ln 单位”。R09 不改历史文档，记录于此。
6. **R06 文档 tau m=40 联合 Scheffé 0.9375**：R07 修正后为 0.9604（`r07_r06_coverage_corrected` / `r06_joint.csv.gz`）；R06 表为历史记录，引用应用 R07 修正值。
7. **HC2 Mammen 0.919**：R08 修正 Mammen 乘子 `r=√2 → √5` 后，Captain 线程已完成 80 数据集重跑（`00-账本/wild-bootstrap-重跑-2026-12-25.md`）：Mammen 臂 marginal 4/4 格低于标准、joint 无改善，「无稳定改善」结论仍成立且更强；论文 0.919 仍是旧 r=√2 结果，R09 不改论文数值，记录为已知不一致。
8. **R07 报告证据 `tobit-hc3-validation` 列数**：summary 23 列、trials 38 列；R09 `--include-hc3` summary 24 列（多 `joint_mhk`）、trials 46 列（多 `F_*` 与 `hc3_q_*` 诊断列），包含证据全部列。

---

## 八、测试与验收

- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`）：`npm test` → **979 pass / 0 fail / 2 skipped**（981 tests；589.5 s / 9m50s；起始负载 19.24；`~/.capy/work/r09/after-npm-test.log`）；`npm run check:version` 通过；`npm run audit:release` 通过（scientific SHA-256 不变；Markdown 链接检查含新增 `docs/archive/rounds/R09-optimization.md`）。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：`pytest validation -q` → **261 passed**（基线 253 + R09 新增 8；耗时见 §九）；`pytest validation/tests/test_r09_optimization.py -q` → 8 passed。
- **论文数值门禁**：`python validation/paper_number_check.py --root <R07 报告证据包 inspection>` → 通过（exit 0）。
- **默认输出逐字节不变**：CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与改动前 `~/.capy/work/r08/baseline-cli/` `cmp` 全部 IDENTICAL；默认 `analyze()` 无 HC3 键。
- **红线核对**：`git diff --name-only` 无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/foerster-2016-timekill-v1/` 改动；既有测试文件零改动；应用版本 6.2.1 不变；`validation/__init__.py` 1.6.0 → 1.7.0。

---

## 九、前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ 1221907） | 改动后（r09-optimization） | 说明 |
| --- | --- | --- | --- |
| `pytest validation -q` | 253 passed（R08 基线；本轮未重跑改动前全量，沿用 R08 记录 65.9–73.6 s 低负载） | **261 passed**，221.40 s（负载 ~5.5–11.7） | 新增 8 项；耗时差异主要来自设备负载 |
| `pytest validation/tests/test_r09_optimization.py -q` | — | 8 passed（与 R07/R08 合计 38 passed，46.13 s） | 新增测试文件 |
| `npm test`（Node 20.19.0） | 979 pass / 0 fail / 2 skipped（R08 记录 707.1 s） | **979 pass / 0 fail / 2 skipped**（981 tests；589.5 s / 9m50s；起始负载 19.24；`~/.capy/work/r09/after-npm-test.log`） | 测试计数契约不变；本轮只改 Python/文档 |
| `paper_number_check.py --root <R07 报告证据包>` | 通过（exit 0） | 通过（exit 0） | 期望值/证据未改 |
| CLI 五方法 JSON | 基线 `~/.capy/work/r08/baseline-cli/` | 全部 IDENTICAL | `cmp` 逐字节 |
| Tobit LOD 覆盖率模拟（seed 20261226，20 重复，800 数据集，5 方法） | F 覆盖 adaptive-eb 0.8969/0.8781/0.8453/0.8438/0.8406（R07 基线 8 workers 167.7 s） | F 同左；**可选 HC3 0.9812/0.9688/0.9453/0.9500/0.9500**；4 workers 521.4 s（8m44s；负载 ~6.4–17.1） | 同一 800 数据集；耗时差异来自 4 vs 8 workers 与负载 |
| 独立块 IDs 100–199（R07 报告证据） | F 0.9113/0.8981/0.8538/0.8203/0.8244 | HC3 0.9847/0.9719/0.9562/0.9400/0.9219 | 800 数据集/m；R07 报告证据，未重跑 |
| `dist/core` / `dist/web` | 7,679,483 B / 73 文件；8,275,190 B / 107 文件 | 不变（未改 `src/`/`data/`；`audit:release` 通过） | 发布哈希不变 |
| 新增测试数 | 0 | 8 | `validation/tests/test_r09_optimization.py` |

---

## 十、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 测试
npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r09_optimization.py -q

# 论文数值门禁（需要 R07 报告证据包 inspection 根）
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 报告证据包 inspection 根>

# 构建与检查
npm run check:version
npm run audit:release

# 默认 CLI 五方法（与改动前逐字节比较）
for m in OLS WLS fixed adaptive adaptive-eb; do
  /opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
    validation/datasets/r02_synthetic.csv --method "$m" --out "/tmp/r09-$m.json"
done

# 可选 HC3 profile 区间（默认路径不变）
/opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
  validation/datasets/r02_synthetic.csv --method adaptive-eb --hc3-intervals --out /tmp/r09-hc3.json

# Tobit LOD 覆盖率（基线 800 数据集；F 与可选 HC3 同一运行）
/opt/anaconda3/bin/python3.12 validation/research_replication/r07_tobit_lod.py \
  --replicates 20 --workers 4 --include-hc3 --out ~/.capy/work/r09/after-tobit-hc3

# 独立块（IDs 100–199，800 数据集/m；R07 报告证据同口径）
/opt/anaconda3/bin/python3.12 validation/research_replication/r07_tobit_lod.py \
  --replicates 100 --replicate-start 100 --include-hc3 --workers 8 --out <dir>
```

---

## 十一、交付物

- 源码树（分支 `r09-optimization`，基于 main @ `1221907`）：`validation/models/two_stage_regoes.py`、`validation/research_replication/r07_tobit_lod.py`、`validation/tests/test_r09_optimization.py`、`validation/__init__.py`、`docs/archive/rounds/R09-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R09-立项.md`、`R09-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAMNYNMXD5CB3SRPY16DTDV7.md`。
- 基准/证据日志：`~/.capy/work/r09/`（`after-tobit-hc3/`、`after-tobit-hc3.log`、`after-cli/`、`filter_results.csv`、`filter_hc3_results.csv`、`tobit_groups.csv`、`A.md`、`B.md`、`C.md`、`after-npm-test.log` 等）。
