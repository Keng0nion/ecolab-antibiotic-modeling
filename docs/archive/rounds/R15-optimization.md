# R15：Tobit 一阶段 SE 校准与退化拟合守卫（opt-in，不改默认路径）

日期：2026-12-25（JST）　·　验证程序 `1.9.0`（R14 已升 1.9.0，R15 保持 1.9.0；R11/R12/R13 保持 1.8.0）　·　应用版本保持 `6.2.1`
输入：R09 源码与证据（main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`）、R10 合并后的 main（`3cbc52a`）、当前 main（`a3c37de789313a91a79d814cc0241216aada0075`，含 R12/R14 合并）、r14-fixes 堆叠基线（`0608fe6e92fa28367a8bee7dacdd7f95edcd125d`，含 R11/R12/R13/R14/R19 等）、`00-账本/Tobit-校准预研-2026-12-25.md`、`00-账本/R15-立项.md`、R07/R09 报告证据包。
范围：Tobit 一阶段可选稳健 SE（sandwich/HC1/HC2/HC3/BHHH 型）、σ 下界与退化拟合守卫、800 数据集覆盖率/宽度/耗时对比、测试与文档；不改 JS 应用/科学核心，不改默认路径输出，不改论文数值。
约束：应用版本保持 `6.2.1`；`src/`、`index.html`、`schemas/`、`data/`、`paper/` 零改动；Foerster 数据集 v1 内容与校验和不变；默认路径输出逐字节不变；不修改既有测试阈值/断言；不引入新功能；不改论文结论数值。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 问题 | R09 的 opt-in HC3 profile 区间把 Tobit LOD 4 参数平均边际覆盖从 0.8609 提到 0.9591，但 `psiMin` 仅 0.8962（m=20/40 为 0.850/0.856），宽度中位数 2.12×、p90 51.1×、均值 36,189；根因是一阶段 Tobit 观测信息 SE 失准 + σ 落边界（预研 §2.2：12,266 保留组中 `tobit_maxiter` 2,710、σ 触下界 90 组、极端组 113 组/104 数据集，其中 108/113 状态为 `tobit`；D 审查：边界组 `n_unc<=2` 时 MLE 不存在/似然无界，稳健 SE 单独不能修复）。 |
| A 可选稳健 SE | `tobit_slope(..., se_method=...)` 新增 `sandwich`/`hc1`/`hc2`/`hc3`/`bhhh`/`bhhh_hc1`/`bhhh_hc3`：在 MLE 处用逐观测 NLL score 贡献构造 meat，observed information 逆作 bread，`V = bread·meat·bread`；HC1 权重 `n/(n−3)`，HC2 `1/(1−h_ii)`，HC3 `1/(1−h_ii)²`，杠杆 `h_ii = trace(H_i H^{-1})`（hii>1 时回退 observed 并记录 `se_fallback`；否则 clamp 到 `[0, 1−1e-8]`）；非有限/非正方差回退 observed 并记录 `se_fallback`。默认 `se_method='observed'` 输出键/顺序/数值逐字节不变。 |
| B σ 下界与守卫 | `tobit_slope(..., sigma_floor=...)` 控制 `log_sigma` 下界（默认 `1e-4` 不变）；`stage_one(..., tobit_guard=...)` 支持 `none`/`drop_sigma_bound`/`drop_high_cens`/`drop_maxiter`/`drop_degenerate`/`drop_sigma_bound_or_high_cens`/`drop_rv`/`drop_rv_or_maxiter`/`drop_rv_or_high_cens`，丢弃组数通过 `_StageOneGroups.meta` 与 `analyze` 的 `stage_one_tobit` 元数据报告；`max_censored_fraction`（默认 0.8）与 `rv_threshold`（默认 1e-4）可配。 |
| C 覆盖率（800 数据集，seed 20261226，20 重复，adaptive-eb；候选数字来自 B 原型） | 默认 F 覆盖 0.8969/0.8781/0.8453/0.8438/0.8406（总体 0.8609）→ 候选 `drop_sigma_bound_or_high_cens_0.80` 总体 **0.9597**（m=5..40：0.9688/0.9391/0.9500/0.9719/0.9688）；逐参数 `psiMax 0.9650 / psiMin 0.9550 / kappa 0.9700 / zMIC 0.9487`；联合覆盖 **0.8800**；对照 R09 HC3 0.9591/联合 0.8600。稳健 SE 单独不改善（`hc3_hess` 0.8388、mean_fallback 0.92（数据集级，即 800 个数据集中至少一组回退的比例）；`bhhh` 0.8747）；`drop_high_cens_0.75` 0.9584/0.8775、`drop_high_cens_0.80` 0.9503/0.8588、`drop_rv_1e-4_or_maxiter` 0.9377/0.8285、`sigma_floor_0.02` 0.9053/0.7250。 |
| 宽度代价 | 候选 `drop_sigma_bound_or_high_cens_0.80` 实际 profile 宽度比（B 原型，80 数据集子集 320 个参数区间，z 空间）中位数 **1.060**、p90 **4.124**、均值 **2.474**；共同非触界子集（153 区间）中位数 1.050、p90 1.866；per-dataset mean 中位数 1.153、p90 5.138。同一 80 子集 R09 HC3 的 per-interval 中位数 1.963、p90 24.94（per-dataset mean 2.215/60.3）；全 800 数据集 R09 HC3 per-dataset mean 中位数 2.121、p90 51.07、均值 36,189。守卫平均丢弃 8.24 组（其中 guard 2.575、unusable 5.6675），保留 12.76 组；估计对象改变。 |
| 耗时 | 稳健 SE 复用同一 MLE 的逐观测 score/Hessian，B 原型单变体总耗时 0.65–0.72 s/数据集（stage-one 0.36 s + 二阶段 0.29–0.36 s；baseline 0.685 s）；12 变体共享 stage-one 的 800 数据集运行 1232.1 s（1.54 s/数据集，3 workers，负载 6.2–156.4（结束 17.8））；生产基线 5 方法 + HC3 运行 750.2 s（3 workers）；生产候选 80 数据集复现 338.1 s（见 §三.D）。 |
| 默认路径与论文数值 | 默认 `tobit_slope`/`stage_one(censoring='tobit')`/`analyze(censoring='tobit')` 输出无新键、数值与 R09 基线逐字节一致；默认 CLI 五方法 JSON `cmp` 全 IDENTICAL；`paper/`、`docs/claims-ledger.md`、R07 证据包、`paper_number_check.py` 期望值不改；论文报告的 Tobit F 覆盖 0.841–0.897 / 0.817–0.896 与“默认 F 区间仍低于 0.95”的结论仍由默认路径复现。 |
| 测试与文档 | 新增 `validation/tests/test_r15_optimization.py` **24 项**（只新增，不改既有测试）；Python 基线 645（main 后）→ **669 passed**。新增本文档；`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` 同步；`validation/__init__.py` 保持 `1.9.0`（R14 已升）。 |
| 未落地（调研记录） | 见 §五：bootstrap 校准（组级/观测级/BCa/bootstrap-t）、固定全局乘数 c、per-m 校准、profile-likelihood SE、删失比例权重、se floor、winsorized 权重、放宽参数盒等；本轮只落地 opt-in 稳健 SE/σ floor/守卫与证据，不替换默认 Tobit 行为。 |

---

## 二、实现

### A `tobit_slope`：可选稳健 SE 与 σ 下界

`validation/models/two_stage_regoes.py`：

- 签名：`tobit_slope(t, y, censored, lod=None, se_method='observed', sigma_floor=1e-4)`。
- 默认 `se_method='observed'`、`sigma_floor=1e-4`：输出键、顺序、数值与 R09 完全一致（`slope, se, residual_variance, df, n, n_censored, status, log_sigma`），不新增诊断键。
- `se_method` 取值：`observed`（默认）、`sandwich`（HC0）、`hc1`、`hc2`、`hc3`、`bhhh`、`bhhh_hc1`、`bhhh_hc3`；非法值抛 `ValueError`。
- 稳健方差：在 MLE `x0=(a,b,log σ)` 处计算逐观测 NLL 梯度 `g_i` 与 Hessian `H_i`（`_tobit_obs_score_hess`），`s_i = −g_i`，`bread = H^{-1}`（奇异时 `pinv`），`meat = Σ w_i s_i s_i^T`，`V = bread·meat·bread`；HC2/HC3 的杠杆 `h_ii = trace(H_i·bread)`，hii>1 时回退 observed（`se_fallback=True`），否则 clamp 到 `[0, 1−1e-8]`；BHHH 型用 `opg = (Σ s_i s_i^T)^{-1}` 作 bread，`bhhh_hc3` 同样在 hii>1 时回退。无删失数据走 OLS 分支，`hc1` 权重 `n/(n−2)`，HC2 权重 `1/(1−h_ii)`（即 `(tc·e)²/(1−h_ii)`）、HC3 权重 `1/(1−h_ii)²`（即 `(tc·e/(1−h_ii))²`），杠杆 `1/n + (t−t̄)²/Sxx`。
- 回退：稳健方差非有限或非正时回退 observed SE，`se_fallback=True`；`status='tobit_singular'` 时 `se=None`、`se_observed=None`、`se_fallback=True`。
- `sigma_floor`：`log_sigma` 的 L-BFGS-B 下界由 `log(1e-4)` 改为 `log(sigma_floor)`；要求有限且 `0 < sigma_floor < 20`，否则抛 `ValueError`。
- opt-in 诊断键（仅当 `se_method != 'observed'` 或 `sigma_floor != 1e-4`）：`se_method`、`se_observed`、`sigma_at_bound`、`se_fallback`；默认调用不新增任何键。

### B `stage_one`：透传、守卫与丢弃元数据

- 签名：`stage_one(rows, censoring='ols', on_unbounded='raise', tobit_se='observed', tobit_guard='none', sigma_floor=1e-4, max_censored_fraction=0.8, rv_threshold=1e-4)`。
- 默认 `censoring='ols'` 路径与 R09 完全一致（普通 `list`，组字典键不变）；`censoring='tobit'` 默认路径组字典键与数值不变，返回 `_StageOneGroups`（`list` 子类，携带 `.meta`：`n_total`、`n_groups`、`n_dropped`、`n_dropped_unusable`、`n_dropped_guard`）。
- `tobit_se` 透传 `tobit_slope(se_method=...)`；`tobit_guard` 在组级丢弃退化拟合：
  - `drop_sigma_bound`：`status != 'ols'` 且 `log_sigma <= log(sigma_floor) + 1e-6`；
  - `drop_high_cens`：`n_censored / m >= max_censored_fraction`；
  - `drop_maxiter`：`status == 'tobit_maxiter'`；
  - `drop_degenerate`：σ 触界或 `tobit_maxiter` 或 `residual_variance <= rv_threshold`；
  - `drop_sigma_bound_or_high_cens`、`drop_rv`、`drop_rv_or_maxiter`、`drop_rv_or_high_cens` 为对应组合。
- opt-in（`tobit_se != 'observed'` 或 `tobit_guard != 'none'` 或 `sigma_floor != 1e-4` 或 `max_censored_fraction != 0.8` 或 `rv_threshold != 1e-4`）时，组字典附加 `se_observed`、`sigma_at_bound`、`se_fallback`；默认不附加。
- `censoring='ols'` 传非默认 `tobit_se`/`tobit_guard`/`sigma_floor`/`max_censored_fraction`/`rv_threshold` 抛明确 `ValueError`（`only apply to censoring='tobit'`）。
- 非法 `tobit_se`/`tobit_guard`/`max_censored_fraction`/`rv_threshold` 抛 `ValueError`。

### C `analyze` 与 CLI

- 签名：`analyze(..., censoring='ols', on_unbounded='raise', hc3_intervals=False, tobit_se='observed', tobit_guard='none', sigma_floor=1e-4, max_censored_fraction=0.8, rv_threshold=1e-4)`。
- 默认路径：不新增任何键，结果与 R09 基线逐字节一致；`censoring='ols'` 传非默认 Tobit 选项由 `stage_one` 抛 `ValueError`。
- opt-in（`censoring='tobit'` 且 `tobit_se != 'observed'` 或 `tobit_guard != 'none'` 或 `sigma_floor != 1e-4` 或 `max_censored_fraction != 0.8` 或 `rv_threshold != 1e-4`）：新增 `stage_one_tobit` 元数据（`se_method`、`guard`、`sigma_floor`、`max_censored_fraction`、`rv_threshold`、`n_total`、`n_groups`、`n_dropped`、`n_dropped_unusable`、`n_dropped_guard`、`se_fallback_count`），并在 `limitations` 末尾追加说明（`Stage-one Tobit opt-in: tobit_se=..., tobit_guard=..., sigma_floor=...; guards drop degenerate groups and change the retained-group estimand.`）；严格 JSON 可序列化（`json.dumps(..., allow_nan=False)`）。
- CLI `main()` 新增可选 `--tobit-se`、`--tobit-guard`、`--sigma-floor`、`--max-censored-fraction`、`--rv-threshold`（默认不变）；默认五方法 JSON 逐字节不变。

### D `r07_tobit_lod.py` 复现能力

- `trial(task, include_hc3=False)` 默认返回与 R07/R09 基线完全相同的 13 个字段；任务元组第 5–9 位可选携带 `tobit_se, tobit_guard, sigma_floor, max_censored_fraction, rv_threshold` 并透传 `stage_one`。
- `_tasks(replicates, replicate_start=0, methods=METHODS, include_hc3=False, tobit_se='observed', tobit_guard='none', sigma_floor=1e-4, max_censored_fraction=0.8, rv_threshold=1e-4)`：默认返回 5 元组（与 R09 一致）；任一 Tobit 选项非默认时返回 10 元组。
- CLI 新增 `--tobit-se`、`--tobit-guard`、`--sigma-floor`、`--max-censored-fraction`、`--rv-threshold`；默认输出 JSON/CSV 与 R09 基线一致；opt-in 时 note 追加说明，JSON 记录 `tobit_se`/`tobit_guard`/`sigma_floor`/`max_censored_fraction`/`rv_threshold`。
- 默认 summary CSV 列与旧版一致（`m, method, n_total, n_valid, valid_rate, coverage_f, coverage_mhk, joint_f, boundary_rate, rel_rmse, mean_dropped_groups`）；`--include-hc3` 列不变。
- `stage_one` 抛 `ValueError`（如 guard 后保留组 ≤4）时 `trial` 捕获并返回 `valid=False`、`reason='too_few_groups'` 的 invalid row，不中断运行。

---

## 三、覆盖率、宽度与耗时证据

> 800 数据集结果由 B 原型对比脚本（`~/.capy/work/r15/B/run_experiments.py`，与生产 `tobit_slope`/`stage_one` 公式一致）产出；A 的生产 `r07_tobit_lod.py --include-hc3` 基线复现了 R09 的 `adaptive-eb` 逐 m F 覆盖 0.8969/0.8781/0.8453/0.8438/0.8406、联合 0.7375/0.7063/0.6000/0.5500/0.5625、HC3 0.9812/0.9688/0.9453/0.9500/0.9500、HC3 联合 0.9438/0.9125/0.8125/0.8250/0.8062，与原型 `observed` 逐项一致（见 §三.D）。

### A 主设计

- 设计：R07 §D5 原样，`simulate_lod(scenario, m, i)`，seed 20261226，8 真值 × m∈{5,8,12,20,40} × 20 重复 = 800 数据集；LOD=2.0 log10 CFU/mL；`stage_one(censoring='tobit', on_unbounded='drop', ...)`；adaptive-eb；`fit_two_stage` + `profile_f_statistics`；名义 95% 覆盖 `F_j ≤ mult_j·F(1,n−4;0.95)`；联合覆盖 = 4 参数全中。
- 运行：B 原型 `run_experiments.py --replicates 20 --variants <12 个> --workers 3 --out full800`；Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2；elapsed **1232.1 s**（1.54 s/数据集；设备负载 6.2–156.4，结束 17.8，共享 8GB 设备）。A 的生产基线 `r07_tobit_lod.py --replicates 20 --workers 3 --include-hc3` 用时 **750.2 s**（起始负载 6.2；日志未记录全程负载）。

**adaptive-eb 按 m（候选 `drop_sigma_bound_or_high_cens_0.80`；F 覆盖 / 联合 F / 逐参数 / 宽度 / 丢弃组）**

| m | 默认 F | 候选 F | 候选联合 | psiMax | psiMin | kappa | zMIC | 宽度中位数 | 宽度 p90 | 平均丢弃组 | 保留组 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 0.8969 | 0.9688 | 0.8875 | 0.9688 | 0.9688 | 0.9812 | 0.9562 | 1.000 | 3.558 | 9.35 | 11.65 |
| 8 | 0.8781 | 0.9391 | 0.8125 | 0.9750 | 0.9062 | 0.9562 | 0.9188 | 1.000 | 1.175 | 8.23 | 12.78 |
| 12 | 0.8453 | 0.9500 | 0.8688 | 0.9688 | 0.9500 | 0.9500 | 0.9312 | 1.042 | 2.363 | 8.14 | 12.86 |
| 20 | 0.8438 | 0.9719 | 0.9375 | 0.9688 | 0.9688 | 0.9812 | 0.9688 | 1.288 | 8.127 | 8.04 | 12.96 |
| 40 | 0.8406 | 0.9688 | 0.8938 | 0.9438 | 0.9812 | 0.9812 | 0.9688 | 1.440 | 6.245 | 7.45 | 13.55 |
| 平均 | 0.8609 | 0.9597 | 0.8800 | 0.9650 | 0.9550 | 0.9700 | 0.9487 | 1.060 | 4.124 | 8.24 | 12.76 |

### B 候选方法对比（同一 800 数据集）

**B1 守卫与 σ floor（observed SE）**

| 方法 | se_method | guard | sigma_floor | cov_mean | joint | psiMax | psiMin | kappa | zMIC | 宽度中位数 | 宽度 p90 | 平均丢弃组 | 耗时/数据集 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | observed | none | 1e-4 | 0.8609 | 0.6312 | 0.9388 | 0.7325 | 0.8800 | 0.8925 | 1.000 | 1.000 | 5.67 | 0.685 |
| R09 HC3（全 800，R09 口径） | — | — | — | 0.9591 | 0.8600 | 0.9812 | 0.8962 | 0.9775 | 0.9812 | 2.121 | 51.07 | 5.67 | 0.94（5 方法 + HC3） |
| R09 HC3（同一 80 子集） | — | — | — | — | — | — | — | — | — | 1.963 | 24.94 | 5.71 | — |
| drop_sigma_bound_or_high_cens_0.80 | observed | drop_sigma_bound_or_high_cens | 1e-4 | 0.9597 | 0.8800 | 0.9650 | 0.9550 | 0.9700 | 0.9487 | 1.060 | 4.124 | 8.24 | 0.671 |
| drop_high_cens_0.75 | observed | drop_high_cens | 1e-4 | 0.9584 | 0.8775 | 0.9600 | 0.9625 | 0.9650 | 0.9463 | 1.151 | 4.804 | 8.71 | 0.695 |
| drop_high_cens_0.80 | observed | drop_high_cens | 1e-4 | 0.9503 | 0.8588 | 0.9600 | 0.9413 | 0.9587 | 0.9413 | 1.033 | 3.302 | 8.20 | 0.681 |
| drop_rv_1e-4_or_maxiter | observed | drop_rv_or_maxiter | 1e-4 | 0.9377 | 0.8285 | 0.9675 | 0.8861 | 0.9437 | 0.9537 | 1.237 | 3.863 | 9.35 | 0.703 |
| sigma_floor_0.02 | observed | none | 0.02 | 0.9053 | 0.7250 | 0.9663 | 0.7875 | 0.9225 | 0.9450 | —（未测） | —（未测） | 5.68 | 0.647 |
| drop_rv_1e-4 | observed | drop_rv | 1e-4 | 0.9084 | 0.7400 | 0.9663 | 0.7987 | 0.9213 | 0.9475 | —（未测） | —（未测） | 6.03 | 0.653 |
| drop_sigma_bound | observed | drop_sigma_bound | 1e-4 | 0.8866 | 0.6763 | 0.9600 | 0.7525 | 0.9062 | 0.9275 | —（未测） | —（未测） | 5.78 | 0.659 |

> B1 宽度列口径：候选行为 per-interval z 空间实际 profile 宽度比；R09 HC3 全 800 行为 per-dataset mean 阈值因子（2.121/51.07）；R09 HC3 同一 80 子集行为 per-interval 阈值因子（1.963/24.94）；同口径对照见 §三.C。

**B2 稳健 SE 与组合**

| 方法 | se_method | guard | sigma_floor | cov_mean | joint | psiMax | psiMin | kappa | zMIC | 宽度中位数 | 宽度 p90 | 平均丢弃组 | 耗时/数据集 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| hc3_hess | hc3 | none | 1e-4 | 0.8388 | 0.5738 | 0.9100 | 0.7113 | 0.8588 | 0.8750 | —（未测） | —（未测） | 5.67 | 0.690 |
| bhhh | bhhh | none | 1e-4 | 0.8747 | 0.6713 | 0.9250 | 0.8000 | 0.8888 | 0.8850 | —（未测） | —（未测） | 5.67 | 0.681 |
| hc1_drop_high_cens_0.80 | hc1 | drop_high_cens | 1e-4 | 0.9444 | 0.8525 | 0.9500 | 0.9400 | 0.9475 | 0.9400 | —（未测） | —（未测） | 8.20 | 0.687 |
| hc3_hess_drop_sigma_bound_or_high_cens_0.80_sigma_floor_0.02 | hc3 | drop_sigma_bound_or_high_cens | 0.02 | 0.9500 | 0.8738 | 0.9475 | 0.9513 | 0.9500 | 0.9513 | 1.110 | 4.599 | 8.63 | 0.700 |

> B2 的 `hc3_hess` 与组合变体为 hii>1 回退后的重跑（`full800_hc3fix2`）：mean_fallback 0.92/0.15（数据集级），SE 比 max 1.29e7/728.7；组合宽度为同一 80 子集重跑（1.110/4.599）。

### C 宽度与估计对象

- 宽度口径：实际 profile 区间宽度比（z 空间/theta 空间）或 SE 比；报告 median/p90/mean，不以均值单独下结论（R09 HC3 均值 36,189 由极端 q 拉爆）。B1 表候选列为 per-interval z 空间实际 profile 宽度比；R09 HC3 全 800 行为 per-dataset mean 宽度因子（2.121/51.07），同一 80 子集 per-interval 为 1.963/24.94、per-dataset mean 为 2.215/60.3；候选 per-dataset mean 为 1.153/5.138（同口径对照）。
- 守卫方法改变“条件于保留组”的估计对象：报告平均丢弃组数、保留组数、boundary 率；与 R09 预研 `drop_high_cens_0.8`（0.9503/联合 0.8588/平均丢弃 2.54 组）对照。
- 触界区间（`low_at_bound`/`high_at_bound`）会截断宽度比；如报告实际宽度，需区分共同非触界子集。

**守卫靶向性（A 诊断，12,266 个保留组；极端组 = `|z|>50` 或 `rv<=1e-6`，共 113 组/104 数据集）**

| 守卫 | 规则 | 丢弃组 | 丢弃率 | 捕获极端组 | 捕获率 | 丢弃非极端组 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `drop_sigma_bound` | σ 触下界（`rv≈1e-8`） | 90 | 0.73% | 90/113 | 79.6% | 0 |
| `drop_rv`（1e-6） | `rv<=1e-6` | 102 | 0.83% | 102/113 | 90.3% | 0 |
| `drop_rv`（1e-4） | `rv<=1e-4` | 293 | 2.39% | 113/113 | 100% | 180 |
| `drop_high_cens`（0.8） | `n_censored/m>=0.8` | 2,028 | 16.5% | 75/113 | 66.4% | 1,953 |
| `drop_maxiter` | `status=='tobit_maxiter'` | 2,710 | 22.1% | 5/113 | 4.4% | 2,705 |
| `drop_rv_or_maxiter` | `rv<=1e-4` 或 maxiter | 2,948 | 24.0% | 113/113 | 100% | 2,835 |
| `drop_sigma_bound_or_high_cens`（0.8） | σ 触界或 `n_censored/m>=0.8` | 2,060 | 16.8% | 107/113 | 94.7% | 1,953 |

- 结论：`drop_sigma_bound` 最靶向（0 非极端丢弃）但只捕获 79.6%；`drop_rv`（1e-4）捕获 100% 但丢 180 个非极端组；`drop_high_cens`（0.8）是广谱过滤（丢 1,953 个非极端组、只捕获 66.4%），其覆盖收益来自改变估计对象而非修复退化拟合；`drop_sigma_bound_or_high_cens` 捕获 94.7% 且丢弃组数略多于 `drop_high_cens`（2,060 vs 2,028，多 32 组）。极端组 111/113（98.2%）`n_unc<=2`，`n_unc<=2` 共 1,570 组（111 极端，7.1%），`n_unc>=3` 的 10,696 组仅 2 个极端（0.019%）。

### D 生产 CLI 复现

- A 的生产 `r07_tobit_lod.py --replicates 20 --workers 3 --include-hc3 --out ~/.capy/work/r15/A/baseline` 输出 `adaptive-eb` 逐 m F 覆盖 0.8969/0.8781/0.8453/0.8438/0.8406（总体 0.8609）、联合 0.7375/0.7063/0.6000/0.5500/0.5625（总体 0.6312）、HC3 0.9812/0.9688/0.9453/0.9500/0.9500（总体 0.9591）、HC3 联合 0.9438/0.9125/0.8125/0.8250/0.8062（总体 0.8600），与 R09 文档和 B 原型 `observed` 逐项一致。
- 生产 CLI 候选复现：`r07_tobit_lod.py --replicates 2 --workers 2 --methods adaptive-eb --tobit-se observed --tobit-guard drop_sigma_bound_or_high_cens --max-censored-fraction 0.8`（80 数据集，replicates 0–1）用时 338.1 s（共享设备负载波动），逐 m F 覆盖 0.9688/0.9688/0.8906/1.0000/0.9688、联合 0.8750/0.8750/0.8125/1.0000/0.9375、boundary 0.8750/0.5000/0.5000/0.6250/0.4375、rel_rmse 6.1362/8.5538/15.4300/6.4959/9.8455、dropped 9.625/8.0625/8.25/8.0625/7.5625，与 B 原型 `full800/results.csv` 中 `replicate<2` 的候选子集 80/80 行逐项一致（最大差 0.0）。全 800 数据集生产候选未跑（原型 `observed` 已由 A 生产基线逐项复现；候选守卫逻辑与原型逐行一致）。

---

## 四、测试

新增 `validation/tests/test_r15_optimization.py`（24 项，只新增，不改既有测试）：

| 测试 | 覆盖 |
| --- | --- |
| `test_tobit_slope_default_output_unchanged` | 默认 `tobit_slope` 键/顺序/数值与 R09 基线一致；OLS 分支不变；显式默认参数相等 |
| `test_tobit_slope_opt_in_diagnostics_and_finite_se` | 7 种稳健 SE 均返回有限正 SE 与 `se_method`/`se_observed`/`sigma_at_bound`/`se_fallback`；严格 JSON；默认无诊断键 |
| `test_tobit_slope_robust_variance_relations` | HC1 = `sqrt(n/(n−3))`×sandwich；BHHH_HC1 同理；HC2 ≥ sandwich、HC3 ≥ HC2 |
| `test_tobit_slope_sandwich_matches_numerical_score_formula` | 在 hii≤1 的良态 Tobit 夹具上，独立数值 score/Hessian 计算 sandwich 与 HC3 方差，与实现相对误差 <1e-4；`se_fallback=False` |
| `test_tobit_slope_uncensored_matches_ols_hc_formulas` | 无删失数据上 sandwich/HC1/HC2/HC3 与 OLS 公式逐项一致（HC2 `Σ(tc·e)²/(1−h)/Sxx²`、HC3 `Σ(tc·e/(1−h))²/Sxx²`）；sandwich 与 HC3 比值在 [0.8, 1.2] |
| `test_tobit_slope_sigma_floor_changes_bound` | σ 触界夹具上默认 floor=1e-4 得 `residual_variance≈1e-8`；floor=0.01 生效且 `sigma_at_bound=True`；floor=0.05 得 `tobit_singular` |
| `test_tobit_slope_rejects_invalid_opt_in_arguments` | 非法 `se_method`/`sigma_floor` 抛 `ValueError` |
| `test_tobit_slope_hii_above_one_falls_back_to_observed` | hii>1 的夹具组上 HC2/HC3 回退 observed，`se_fallback=True`、`se=se_observed` |
| `test_tobit_slope_unbounded_opt_in_returns_diagnostics` | 全删失（unbounded）时 opt-in 仍返回 `se_method`/`se_observed=None`/`sigma_at_bound=False`/`se_fallback=True`，严格 JSON |
| `test_stage_one_default_paths_unchanged` | Tobit 默认组字典 17 键不变、无诊断键、数值与基线一致、`meta` 丢弃数为 0；OLS 路径仍为普通 list 且键不变 |
| `test_stage_one_ols_rejects_tobit_options` | OLS 路径传非默认 `tobit_se`/`tobit_guard`/`sigma_floor`/`max_censored_fraction`/`rv_threshold` 抛 `ValueError` |
| `test_stage_one_tobit_se_opt_in_and_diagnostics` | `tobit_se='hc3'` 透传、组字典附加诊断键、`variance=se²`、严格 JSON；hii>1 组 hc3 回退 observed，sandwich 改变方差 |
| `test_stage_one_tobit_guard_drops_groups_and_reports_metadata` | 高删失组（8/10）与 σ 触界组被对应 guard 丢弃；`meta` 的 `n_total/n_groups/n_dropped/n_dropped_guard` 正确；`max_censored_fraction` 可配；仅 guard opt-in 时 `se_observed` 非 None 且等于 `sqrt(variance)` |
| `test_stage_one_guard_keeps_ols_groups_with_small_sigma` | 低噪声 OLS 组在 `sigma_floor=0.02` + `drop_sigma_bound` 下不被误判 `sigma_at_bound`、不被丢弃 |
| `test_stage_one_tobit_rejects_invalid_guard_arguments` | 非法 `tobit_guard`/`tobit_se`/`max_censored_fraction`/`rv_threshold` 抛 `ValueError` |
| `test_analyze_tobit_default_has_no_new_keys` | 默认 `analyze(censoring='tobit')` 无 `stage_one_tobit`、键顺序与 R09 基线一致、数值一致、严格 JSON |
| `test_analyze_tobit_opt_in_metadata_and_strict_json` | opt-in 返回 `stage_one_tobit` 元数据（se/guard/floor/丢弃数）、组诊断键、`limitations` 说明、严格 JSON |
| `test_analyze_ols_rejects_tobit_options` | `analyze(..., 'OLS', tobit_se=...)` 等抛 `ValueError` |
| `test_cli_default_json_unchanged_and_tobit_opt_in` | 默认 CLI JSON 与 `analyze` 输出一致且无新键；`--tobit-se/--tobit-guard/--sigma-floor` 透传并输出 `stage_one_tobit` |
| `test_tobit_lod_trial_default_and_opt_in_fields` | `trial` 默认 13 键不变；opt-in 任务透传后仍 13 键，丢弃组数不减少、保留组数不增加 |
| `test_tobit_lod_trial_guard_too_few_groups_returns_invalid` | guard 把保留组降到 ≤4 时 `trial` 返回 `valid=False`、`reason='too_few_groups'` 的 invalid row，不抛错 |
| `test_tobit_lod_tasks_default_and_opt_in` | `_tasks(20)` 默认 800 个 5 元组；opt-in 返回 10 元组并携带选项 |
| `test_tobit_lod_summary_columns_default_and_opt_in` | 默认/opt-in summary 列顺序不变 |
| `test_tobit_lod_cli_default_payload_and_opt_in_passthrough` | 默认 CLI payload 无 Tobit 键；opt-in 参数透传到 `trial` 并写入 payload/note |

---

## 五、调研但未落地的方向（记录）

| 方向 | 证据/收益 | 不落地原因 |
| --- | --- | --- |
| 组级/观测级 bootstrap、bootstrap-t、BCa | 预研 C：组级 0.810（同子集 baseline 0.8375），oracle 组级 0.831；观测级 max-F 0.931/联合 0.80/宽度 11.4×/12.1 s/数据集；BCa 0.635–0.756 | 根因是一阶段 Tobit SE 失准而非二阶段抽样；观测级代价约 21× baseline，且联合覆盖仍低 |
| 固定全局阈值乘数 c≈2.9 / per-param c / per-m c | 预研 B1：测试块 0.9594/联合 0.8725/宽度 1.70×；psiMin 需 c≈8.55；per-m 过拟合（m=8 测试 0.8969 vs 训练 0.9437） | 模拟特定基准，不是通用数据自适应方法；per-m 每层仅 80 训练集，不可外推 |
| profile-likelihood SE | 预研 B2 子集 120：0.8708 vs 子集 baseline 0.8375，耗时 1.66 s/数据集（约 2.9×） | 改善有限、耗时高；本轮优先零额外 MLE 的稳健 SE/守卫 |
| 删失比例权重（p1/p2/inv）、se floor、winsorized 权重 | 预研 B2：cens_weight_p1/p2 0.9056/0.9041 但压低 psiMax；se_floor 0.02–0.05 0.8944–0.9000；winsor_w_3 0.8709 | 改善有限或偏置参数；不优于稳健 SE/守卫组合 |
| 放宽参数盒 | R07 C3 已证无覆盖收益、RMSE 爆炸、真实数据 max 相对差 0.775→4.62 | 明确否决，保留默认盒与 `box_constrained` 提示 |
| 联合覆盖 0.86 | 4 个边际 95% 区间未做多重性校正的定义性结果；R06 familywise Scheffé/Bonferroni、R09 HC3+Bonferroni/Scheffé 已提供 | 不是算法失败；本轮不把联合覆盖当唯一目标，报告联合覆盖与宽度 |
| 默认路径替换为稳健 SE/守卫 | 候选 `drop_sigma_bound_or_high_cens_0.80` 覆盖 0.9597、宽度中位数 1.06×/p90 4.12×（80 子集）、丢弃 8.24 组 | 改变默认 Tobit 行为/估计对象与论文数值；本轮只做 opt-in，默认与论文数值不变 |

> 预研 scratch 复核（Captain 2026-12-25）：`drop_sigma_bound_or_high_cens_0.8` 0.9597/0.8800 与本轮完全一致；另 `drop_n_unc_le2_or_high_cens_0.8` 0.9669/0.9012（n=12.41，改变估计对象）、`sigma_fix_0.02` 0.8969/0.7013（宽度最窄 log 1.187/p90 1.450）、`cens_weight_p1` 0.9056/0.7575、bootstrap 不推荐；均不改变本轮结论。

---

## 六、与既有报告的矛盾与更正汇总

1. **R09 文档“HC3 覆盖 0.9591”口径**：该数字是 4 参数平均边际覆盖；`psiMin` 仅 0.8962（m=20/40 为 0.850/0.856），联合 0.8600，宽度中位数 2.12×/p90 51.1×。R15 文档与测试继续按逐参数/联合/宽度分列，不把 0.9591 写成“所有参数达标”。
2. **预研 `drop_rv1e-4_maxiter` 的“且/或”修正**：预研 B2 原实现误用“且”（只丢 55 组），修正为“或”后 0.9377 与 R09 诊断一致；R15 的 `drop_rv_or_maxiter` 按“或”实现，`drop_degenerate` 为 σ 触界或 maxiter 或 `rv<=rv_threshold`。
3. **R09 文档“Tobit 退化拟合守卫未落地”**：R15 以 opt-in `tobit_guard` 落地，默认 `none` 不变；`analyze` 仅在 opt-in 时新增 `stage_one_tobit` 元数据。
4. **R09 文档“HC3 宽度均值 36,189”**：R15 宽度报告以中位数/p90 为主，均值仅作参考；实际 profile 宽度比 `sqrt(thr)` 在 z 空间高约 14%（预研 B1 宽度核对）。
5. **`stage_one` OLS 路径 `hc3_variance` 与 `tobit_slope` OLS HC3**：既有 `stage_one` 的 `hc3_variance = Σ tc²(e/(1−h_ii))²/Sxx²` 与 `tobit_slope(..., se_method='hc3')` 的 OLS 分支 `Σ (tc·e/(1−h_ii))²/Sxx²` 是同一 HC3 公式（R06 测试锁定）；R15 初稿曾把 OLS HC3 误写为 `(tc·e/(1−h_ii)²)²`（权重 `1/(1−h)^4`），D 审查发现后已修正并加测试。OLS 分支 `hc2` 初稿也误用了 HC3 公式，E/F/G/H 复核发现后已修正为 `Σ (tc·e)²/(1−h_ii)/Sxx²` 并加测试。
6. **版本协调**：R15 立项时 R10 已用验证程序 1.8.0，R13 保持 1.8.0，R14 已升 1.9.0，R15 保持 1.9.0；已 rebase 到 main（`a3c37de`，含 R12/R14 合并；此前基于 r14-fixes `0608fe6`），`validation/__init__.py` 为 1.9.0，`docs/INDEX.md` 93 份（含索引，补 R14 行与 R18/R20/R23/R24/R29/R30/R31/R32/R33 行），R13 的 Tobit `pinv` 回退、R14 脚本修复、R10 的 profile 诊断/数值守卫与 R15 的 Tobit SE/守卫并存。
7. **D 审查：σ 边界是 MLE 不存在，不是 SE 公式选错**：边界组 `n_unc=1/2`（m=5、3–4 个删失）时 `H` 奇异/不定，observed SE 仅 `5e-5`/`5.66e-4`；sandwich/HC1/HC2/HC3 可给出 `8.9e-15`–`8.9e-7` 的极小 SE（修正前 `bhhh_hc3` 可达 `177.6`；hii>1 回退后回退 observed），且因“有限且为正”不触发 `se_fallback`。稳健 SE 必须与 `drop_sigma_bound`/边界回退一起用；单独使用可能让极端组权重更极端（sandwich SE `8.9e-15` → 权重约 `1e28`）。
8. **D 审查与 E/F/G/H 复核：OLS HC3/HC2、guard-only、r07 异常、hii 回退**：初稿 OLS HC3 `(tc·e/(1−h_ii)²)²` 实际权重 `1/(1−h)^4`，影响 1,727 个 `status='ols'` 组（占保留组 14.1%）；OLS HC2 初稿误用 HC3 公式；仅 guard opt-in 时 `se_observed=None`；`r07_tobit_lod.py` 在 guard 后 ≤4 组时抛错；OLS 组在 `sigma_floor>1e-4` 时被误判 `sigma_at_bound`；hii>1 时 clamp 产生 1e8/1e16 权重。均已修正 `two_stage_regoes.py`、`r07_tobit_lod.py`、B 原型与测试，并重跑 `hc3_hess` 两个变体（hii>1 回退后；见 §三）。
9. **其他与预研/R09 数字不一致处**：预研 `drop_rv1e-4_maxiter` 的“且/或”修正已在 §六.2 说明；800 数据集 `observed` 复现 R09 基线 0.8609/0.6312（逐 m 0.8969/0.8781/0.8453/0.8438/0.8406），无其他不一致。
10. **已知限制（未改默认路径契约）**：σ 边界组 `n_unc<=2` 时 H 奇异/不定，`status` 仍可能为 `tobit`（默认路径逐字节契约不改；用 `drop_sigma_bound` 守卫处理）；`sigma_floor` 边界测试对 x0 精度敏感；`r07_tobit_lod.trial` 的 `except ValueError` 仅捕获 `stage_one` 的“至少五组”错误并标 `too_few_groups`，其他 ValueError 继续抛出；`bhhh_hc3` 在 n_unc=1 时修正前可达 177.6，hii>1 回退后回退 observed；四舍五入口径未完全统一：原始值恰为 x.xxxx5 时，部分数值按 half-up（如 0.83875→0.8388、0.93875→0.9388），部分按 Python round（如 0.98125→0.9812、0.63125→0.6312），末位差 0.0001，均以原始 CSV 为准，不影响结论。
11. **R24 测试兼容（rebase 到 main/r14-fixes 后）**：`validation/tests/test_r24_replication_r07.py` 将 `stage_one` monkeypatch 为只接受 `(rows, censoring, on_unbounded)` 的 lambda；R15 初版 `trial` 在默认路径也传 5 个 Tobit kwargs，导致 `TypeError`。已改为仅 opt-in 时传 kwargs，默认路径调用签名与 R09/R10 完全一致；修复后 main（`a3c37de`）上全量 669 passed；r14-fixes 上 449 passed。

---

## 七、测试与验收

- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`）：main 已含 R11/R13/R14 与 R18/R20/R29/R30/R31 等合并轮次测试；本轮未改 JS；rebase 后按 Captain 指示只跑 pytest，`npm test` / `audit:release` 由 CI 运行（`check:version` 通过；R10 合并后曾通过：979/2 skipped、Markdown 92、scientific SHA-256 不变）。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：`pytest validation -q` → **669 passed**（main 基线 645 + R15 新增 24；rebase 后耗时 80.97 s，`pytest-main-a3c37de.log`；r14-fixes 上 449 passed / 75.60 s；R10 合并后 314 passed / 267.50 s）；`pytest validation/tests/test_r15_optimization.py -q` → 24 passed（rebase 前 30.07 s；rebase 后全量 669 passed 已含）。
- **论文数值门禁**：`python validation/paper_number_check.py --root <R07 报告证据包 inspection>` → 通过（exit 0）。
- **默认输出逐字节不变**：CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与改动前 `~/.capy/work/r15/baseline-cli/` `cmp` 全部 IDENTICAL；默认 `tobit_slope`/`stage_one(censoring='tobit')`/`analyze(censoring='tobit')` 无新键、数值与 `~/.capy/work/r15/baseline-tobit/` 一致（main `a3c37de` 上重跑：`after-main-a3c37de-cli/`、`after-main-a3c37de-tobit/`）。
- **红线核对**：`git diff --name-only origin/main`（`a3c37de`）仅 9 个 R15 文件，无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/foerster-2016-timekill-v1/` 改动；既有测试文件零改动；应用版本 6.2.1 不变；`validation/__init__.py` 1.9.0（R14 已升，R15 保持）。
- **rebase 后复验**：rebase 到 main（`a3c37de`）后按 Captain 指示只跑 `pytest validation -q`：**669 passed**（80.97 s，`pytest-main-a3c37de.log`）；R24 兼容修复保留（`trial` 默认路径不再向 `stage_one` 传额外 kwargs，见 §六.11）；CLI 五方法 JSON 与默认 Tobit 输出与基线 `cmp` 全 IDENTICAL（`after-main-a3c37de-cli/`、`after-main-a3c37de-tobit/`）；`paper_number_check.py` 通过；`check:version` 通过；`npm test` / `audit:release` 由 CI 运行。

---

## 八、前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ `a3c37de`，含 R12/R14 合并） | 改动后（r15-tobit-se） | 说明 |
| --- | --- | --- | --- |
| `pytest validation -q` | 645 passed（main 基线） | **669 passed**，80.97 s | 新增 24 项 |
| `pytest validation/tests/test_r15_optimization.py -q` | — | 24 passed（30.07 s，rebase 前） | 新增测试文件 |
| `npm test`（Node 20.19.0） | main 已含 R11/R13/R14 与 R18/R20/R29/R30/R31 等合并轮次测试 | 未改 JS；rebase 后由 CI 运行 | 测试计数契约不变；本轮只改 Python/文档 |
| `paper_number_check.py --root <R07 报告证据包>` | 通过（exit 0） | 通过（exit 0） | 期望值/证据未改 |
| CLI 五方法 JSON | 基线 `~/.capy/work/r15/baseline-cli/` | 全部 IDENTICAL | `cmp` 逐字节 |
| 默认 Tobit 输出 | 基线 `~/.capy/work/r15/baseline-tobit/` | 一致 | `tobit_slope`/`stage_one`/`analyze` 无新键 |
| Tobit LOD 覆盖率模拟（seed 20261226，20 重复，800 数据集，adaptive-eb；B 原型） | F 覆盖 0.8969/0.8781/0.8453/0.8438/0.8406（总体 0.8609）；联合 0.6312 | 候选 `drop_sigma_bound_or_high_cens_0.80`：F 0.9688/0.9391/0.9500/0.9719/0.9688（总体 0.9597）；联合 0.8800；宽度中位数 1.060、p90 4.124（80 子集）；耗时 0.671 s/数据集 | 同一 800 数据集；对照 R09 HC3 0.9591/0.8600 |
| `dist/core` / `dist/web` | 7,679,483 B / 73 文件；8,275,190 B / 107 文件 | 不变（未改 `src/`/`data/`；`audit:release` 通过） | 发布哈希不变 |
| 新增测试数 | 0 | 24 | `validation/tests/test_r15_optimization.py` |

---

## 九、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 测试
npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r15_optimization.py -q

# 论文数值门禁（需要 R07 报告证据包 inspection 根）
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 报告证据包 inspection 根>

# 构建与检查
npm run check:version
npm run audit:release

# 默认 CLI 五方法（与改动前逐字节比较）
for m in OLS WLS fixed adaptive adaptive-eb; do
  /opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
    validation/datasets/r02_synthetic.csv --method "$m" --out "/tmp/r15-$m.json"
done

# opt-in Tobit 稳健 SE / 守卫 / σ floor（默认路径不变）
/opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
  <tobit.csv> --method adaptive-eb --censoring tobit \
  --tobit-se hc3 --tobit-guard drop_high_cens --sigma-floor 0.01 --out /tmp/r15-tobit.json

# Tobit LOD 覆盖率（基线 800 数据集；默认输出与 R09 一致）
/opt/anaconda3/bin/python3.12 validation/research_replication/r07_tobit_lod.py \
  --replicates 20 --workers 3 --out ~/.capy/work/r15/after-tobit-default

# opt-in 候选对比（推荐候选：默认 observed SE + 守卫）
/opt/anaconda3/bin/python3.12 validation/research_replication/r07_tobit_lod.py \
  --replicates 20 --workers 3 --tobit-se observed --tobit-guard drop_sigma_bound_or_high_cens \
  --max-censored-fraction 0.8 --out ~/.capy/work/r15/after-tobit-optin
```

---

## 十、交付物

- 源码树（分支 `r15-tobit-se`，基于 main @ `a3c37de`）：`validation/models/two_stage_regoes.py`、`validation/research_replication/r07_tobit_lod.py`、`validation/tests/test_r15_optimization.py`、`docs/archive/rounds/R15-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md`（`validation/__init__.py` 保持 1.9.0，未改）。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R15-立项.md`、`R15-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MANYCAB378HQ03BV4A63X55C.md`。
- 基准/证据日志：`~/.capy/work/r15/`（`baseline-cli/`、`baseline-tobit/`、`A/`、`B/`、`C/`、`D/`、`main/` 等）。
