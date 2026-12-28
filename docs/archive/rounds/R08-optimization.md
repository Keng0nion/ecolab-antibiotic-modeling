# R08：验证程序与复现基础设施的强度优化（不新增功能）

日期：2026-12-25（JST）　·　验证程序 `1.5.0 → 1.6.0`　·　应用版本保持 `6.2.1`
输入：R07 源码与证据包（`EcoLab-6.2.1-other-artifacts.zip` 的 `inspection/evidence/`）、main @ `fd99b170584a58b6a1fe00a9c05203f009c60cd7`。
范围：验证程序脚本正确性（A）、测试强度（B）、可复现基础设施与文档准确性（C）、构建/代码质量（D）；不改 JS 应用/科学核心。
约束：应用版本保持 `6.2.1`；`src/`、`index.html`、`schemas/`、`data/`、`paper/` 零改动；Foerster 数据集 v1 内容与校验和不变；默认路径输出逐字节不变；不修改既有测试阈值/断言；不引入新功能；不改论文结论数值。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A1 R05 验证脚本 | 修正 `r05_validation.py` 的 `fcrit`（`F(1, m−4)` → `F(1, n_groups−4)=F(1,17)=4.4513`）与 DL 分母（截距式 → 回归式 `Σ a_i(1−h_ii)`）；`fit is None` 分支按 4 参数写行。`docs/archive/rounds/R05-optimization.md` 文首加 R08 勘误，历史表保留不改写；未重跑 8,000 数据集。 |
| A2 Mammen 乘子 | `r07_wild_hc2_diagnostic.py` 的 Mammen 乘子由 `r=√2`（方差 0.25）改为 `r=√5`（方差 1）；抽出 `two_point_multiplier`；新增 `--out` 与 `main()`；保留探索脚本定位。 |
| A3/A10 R07 证据脚本 | `r07_evidence.py` 新增正确键 `n_improved_gt_1e-6`（保留旧键兼容既有证据）；边界用 `np.exp(H[1])*SIGN[1]`；scenario 6 通过 `TRUTHS` 查找；`profile_intervals` 读取前检查 `status`；`fit_failed` 分支补 `__all__` 行。`paper_number_check.py` 兼容新旧键。 |
| A4 Tobit 脚本 | `r07_tobit_lod.py` 导入 `L/H` 替代硬编码；`r07_tobit.py` docstring 单位说明（R08 曾改为 log10；R12 核实 R 表与 parity 循环均为 ln 单位后更正为 natural-log units，见 `docs/archive/rounds/R12-optimization.md`）；清理未使用导入。 |
| A12 参数盒 patch | `r07_box_relaxation.py` 用 `_box` context manager 保存/恢复模块全局 `L/H`，避免同进程后续调用被污染。 |
| A13 `tobit_slope` 边界 | 增加输入校验：`n≥3`、至少 2 个不同时间点、`t/y/lod` 有限、`censored` 长度一致且为 bool/0/1、`lod` 可广播；非法输入抛明确 `ValueError`。合法输入与默认 `stage_one` 路径数值不变（CLI 五方法 JSON 逐字节相同）。 |
| B 测试强度 | 新增 `validation/tests/test_r08_optimization.py` **20 项**（只新增，不改既有测试）；Python 基线 233 → **253 passed**。 |
| C 可复现基础设施 | 新增 `validation/requirements-lock.txt`（Python 3.12.7 基线：numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）；`run_r07.sh` 的 box-relaxation config 记录 `simulation_seed=20261226` 与 `stress_seed=20261229`，补 `real-r06` 与 `wild-hc2-diagnostic` 步骤；`paper_number_check.py` 的 mHK 检查改为独立数值参考，新增 `box_constrained` 触发清单与归档布局检查。 |
| D 构建/代码质量 | `package.json` 的 `check:syntax` 改为 `scripts/check-syntax.js`，覆盖 `bin/`、`src/`、`scripts/` 全部 **225** 个 JS 文件（原手工列表 65 个，漏掉 `two-stage-ui.js` 等）。 |
| 文档准确性 | 新增本文档；`docs/INDEX.md` 补 `analysis-plan.md`、`deviations.md` 并修正计数（76 份顶层文档含索引）；`docs/archive/rounds/R05-optimization.md` 加勘误；`docs/R07-optimization.md` 补当前基线注记、环境说明、matplotlib 可选依赖与 Foerster 数据集 README 勘误说明（不改 v1）；`validation/README.md`、`validation/research_replication/README.md`、`SOURCE-README.md`、`docs/changelog.md` 同步。 |
| 版本契约 | 应用版本保持 `6.2.1`；`src/`、`index.html`、`schemas/`、`data/`、`paper/`、Foerster v1 零改动；`dist/core` 与 `dist/web` 文件集合与 SHA-256 与改动前逐字节相同；`validation/__init__.py` `1.5.0 → 1.6.0`。 |
| 未落地（调研记录） | JS 应用性能/包体积（B1–B7、B10）因 `src/` 冻结与发布哈希约束不改；Python 引擎已充分缓存（B8）；`dist/web` 的 CSV 移除会破坏既有测试与发布契约（B10）。详见 §五。 |

---

## 二、A 数值/统计脚本修正

### A1 `r05_validation.py` 阈值自由度与 DL 分母

- **证据**：`validation/research_replication/r05_validation.py` 的 `merge()` 原为 `d["fcrit"] = [float(f_dist.ppf(0.95, 1, int(mm) - 4)) for mm in d.m]`，其中 `mm` 是时间点数 m（5/8/12/20/40），m=5 时得到 `F(1,1)=161.45`；正确自由度是 `n_groups−4 = 21−4 = 17`（`F(1,17;0.95)=4.451321772468133`）。`trial()` 的 DL 分母原为截距式 `Σa − Σa²/Σa`，与生产 `_heterogeneity` 已改用的回归式 `Σ a_i(1−h_ii)` 不一致。
- **修正**：新增 `_fcrit()`（`F(1, len(X)−4)`）与 `_dl_denominator(c, y, w, z)`（与生产 `_heterogeneity` 同一公式），`trial()` 与 `merge()` 共用；`fit is None` 分支按 4 个参数各写一行（与正常分支口径一致）；删除未使用的 `fcrit` 局部变量。
- **文档**：`docs/archive/rounds/R05-optimization.md` 文首加 R08 勘误块，说明 §五 历史表按错误阈值计算、已被 R06/R07 修正结果取代；不重写历史表、不重跑 8,000 数据集。
- **验证**：`test_r05_fcrit_and_dl_denominator_match_production` 断言 `_fcrit()` 等于 `F(1,17)`、`_dl_denominator` 与 `_heterogeneity()["tau2_dl_denominator"]` 一致；`test_r05_fit_none_branch_writes_four_parameter_rows` 断言失败分支写 4×5 行。

### A2 Mammen 乘子修正

- **证据**：`r07_wild_hc2_diagnostic.py` 原用 `r=np.sqrt(2)`，两点分布方差 `(r²−1)/4 = 0.25`，不是标准 Mammen（`r=√5`，方差 1），使 Mammen 臂残差缩小一半。
- **修正**：`MAMMEN_R = float(np.sqrt(5.0))`；抽出 `two_point_multiplier(rng, n, r)`；`boot()` 使用该函数；脚本改为 `main()` 入口并新增 `--out`（写 `r07_wild_hc2_diagnostic.csv` / `.json`）；清理未使用导入。
- **验证**：`test_mammen_multiplier_has_unit_variance` 断言 `MAMMEN_R=√5`、大样本 `E[v]≈0`、`E[v²]≈1`，并对照 `r=√2` 时 `E[v²]≈0.25`。

### A3/A10 `r07_evidence.py` 键名、硬编码与状态保护

- **证据**：`refit_summary` 键名 `n_improved_gt_1e6` 实际比较 `>1e-6`；`at_lower` 硬编码 `-20.0`；mechanism 硬编码 scenario 6；`design_case["profile_intervals"]` 未检查 `status`；`fit_failed` 分支只写 4 行（缺 `__all__`），与 `zero_variance` 分支 5 行不一致。
- **修正**：新增 `_PSI_MIN_LOWER = float(np.exp(H[1]) * SIGN[1])` 与 `_SCENARIO_INDEX`（按 `TRUTHS` 查找 `[0.20, -0.40, 0.50, 2.0]`）；`_summarize_refits()` 同时写旧键 `n_improved_gt_1e6` 与正确键 `n_improved_gt_1e-6`；`profile_intervals` 仅在 `status == "GRID_CONSISTENT"` 时读取，否则写 `{"status": ...}`；`fit_failed` 分支写 `(*NAMES, "__all__")` 5 行；清理未使用 `predict` 导入。
- **兼容性**：既有 R07 证据 JSON 仍含旧键，`paper_number_check.py` 按 `refit.get("n_improved_gt_1e-6", refit.get("n_improved_gt_1e6"))` 读取，新旧证据均可通过。
- **验证**：`test_r07_evidence_constants_and_refit_summary_keys`、`test_r07_evidence_fit_failed_branch_has_all_row`。

### A4 Tobit 脚本硬编码与单位说明

- `r07_tobit_lod.py`：从 `two_stage_regoes` 导入 `L, H`，`trial()` 的边界判断改用 `L/H`；清理未使用导入（`NAMES`、`_hc3_factors`、`AR1_RHO`、`CONTAM_SHIFT`、`OUTLIER_FACTOR`、`REGIME_SD`、`TAU_SLOPE_SD`、`TREND_SD`、`_TREND_Z`）。
- `r07_tobit.py`：docstring 原称“引擎按 log10 工作，斜率/SE 乘 ln 10 比较”。R08 曾改为“log10 CFU/mL per hour units（both log10-based; no ln 10 conversion）”，但核实 `stage1-slopes-r.csv`、`check_foerster_censreg.R:34`（R `log` 为自然对数）与 parity 循环（`paper_stage_rows` 返回 `math.log(cfu)`，直接传给 `tobit_slope`）后，确认 R 表与 parity 比较均为 **ln 单位**；`rows_for_file` 的 `/ LN10` 仅用于 `stage_one`/`analyze` 路径。R12 已将 docstring 更正为 natural-log units（见 `docs/archive/rounds/R12-optimization.md`）；清理未使用 `math`、`numpy` 导入。
- **验证**：`test_tobit_lod_simulate_matches_r06_lod_truncation` 断言 `simulate_lod` 与 R06 `simulate(..., "lod", ...)` 的截断值逐项相同、删失标记与 `<= LOD_LOG10` 一致。

### A12 `r07_box_relaxation.py` 参数盒恢复

- **证据**：`_patch(relaxed)` 直接改 `validation.models.two_stage_regoes.L/H`，`workers=1` 或同进程调用后模块停留在最后一次 patch 状态。
- **修正**：`_box(relaxed)` context manager 保存旧 `L/H` 并在 `finally` 恢复；`stress_one`、`_coverage_trial`、`real_data` 全部改用 `with _box(...) as ts:`。
- **验证**：`test_box_relaxation_context_manager_restores_bounds` 断言进入/退出后 `L/H` 正确恢复。

### A13 `tobit_slope` 输入边界

- **证据**：直接调用 `tobit_slope([0,1],[1,2],[False,False])` 原返回 `se=nan`、`status='ols'`、`df=0`；`stage_one` 已有 `m<3 or len(set(t))<2` 校验，但公开函数本身没有。
- **修正**：`tobit_slope` 入口校验 `t/y` 一维且等长、`n≥3`、`t/y` 有限、至少 2 个不同时间点、`censored` 一维等长且为 bool/0/1、`lod` 有限且可广播；非法输入抛 `ValueError`。合法输入（含 Foerster 246 组 R 对照）数值不变。
- **验证**：`test_tobit_slope_rejects_invalid_inputs`、`test_tobit_slope_uncensored_ols_path_matches_manual`、`test_tobit_slope_explicit_lod_scalar_and_array_agree`、`test_tobit_slope_accepts_integer_censoring_flags`；既有 `test_tobit_slopes_match_r_censreg_to_1e6` 仍通过。

---

## 三、B 测试强度

新增 `validation/tests/test_r08_optimization.py`（20 项，只新增，不改既有测试）：

| 测试 | 覆盖 |
| --- | --- |
| `test_tobit_slope_rejects_invalid_inputs` | n<3、<2 不同时间点、非有限、长度不一致、非法删失标志、非有限/不可广播 lod |
| `test_tobit_slope_uncensored_ols_path_matches_manual` | 无删失 OLS 路径与手算 slope/SE/方差一致 |
| `test_tobit_slope_explicit_lod_scalar_and_array_agree` | 显式 lod 标量与数组结果一致、`status='tobit'`、`n_censored` |
| `test_tobit_slope_accepts_integer_censoring_flags` | 0/1 整数删失标志 |
| `test_exact_fit_status_is_exact_fit` | 精确拟合严格返回 `EXACT_FIT` 且可序列化 |
| `test_find_endpoint_at_bound_and_linear_crossing` | 端点触界与线性剖面求根 |
| `test_fit_f_dist_robustly_edge_cases` | n=1、n=2、非有限混合、不等 df、全无效 |
| `test_stage_one_rejects_invalid_inputs` | OLS 路径非法输入（删失行、负浓度、非有限、<3 观测、重复时间、组内浓度不唯一、<5 组） |
| `test_stage_one_tobit_rejects_invalid_inputs` | Tobit 路径非法输入（on_unbounded、负时间、非法删失标志、<3 观测、<2 时间点、组内浓度不唯一） |
| `test_model_jacobian_matches_finite_difference_at_zero_concentration` | `c=0` 处解析 Jacobian 与中心差分一致、非 zMIC 方向导数为 0 |
| `test_r05_fcrit_and_dl_denominator_match_production` | R05 `_fcrit()` 与 `_dl_denominator` 对齐生产 |
| `test_r05_fit_none_branch_writes_four_parameter_rows` | R05 失败分支写 4 参数行 |
| `test_mammen_multiplier_has_unit_variance` | Mammen `r=√5` 矩条件 |
| `test_box_relaxation_context_manager_restores_bounds` | `_box` 恢复 `L/H` |
| `test_tobit_lod_simulate_matches_r06_lod_truncation` | Tobit LOD 模拟与 R06 lod 截断一致 |
| `test_r07_evidence_constants_and_refit_summary_keys` | scenario/边界常量、新旧键 |
| `test_r07_evidence_fit_failed_branch_has_all_row` | `fit_failed` 分支 5 行含 `__all__` |
| `test_paper_number_check_mhk_reference` | mHK 独立数值参考 |
| `test_requirements_lock_pins_baseline_versions` | lock 文件精确版本 |
| `test_run_r07_records_both_box_seeds` | launcher 记录两个种子 |

---

## 四、C/D 可复现基础设施、文档准确性与构建质量

### C-01/C-02 环境说明与锁定

- 新增 `validation/requirements-lock.txt`：`numpy==1.26.4`、`scipy==1.13.1`、`pandas==2.2.2`、`pytest==7.4.4`（Python 3.12.7 基线）；`validation/requirements.txt` 保留兼容范围（本地兼容；R13 起 `python-reproduce` 安装 `validation/requirements-lock.txt`，`validate-python` 使用 `validation/requirements.txt`，见 `docs/archive/rounds/R13-optimization.md`）。
- 环境说明（R08 当时记录 + R12 更正）：R08 当时把 R07 证据包记为 Python 3.13.12 / numpy 2.5.5 / scipy 1.18.1 / pandas 3.1.2 / pytest 8.4.2 / Node 22.23.4，把当前基线验证环境记为 Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4，两套分别记录（`docs/R07-optimization.md` §十、`validation/research_replication/README.md`、`validation/README.md`、`SOURCE-README.md`、lock 文件）。**R12 核实 zip 后更正**：R07 证据包实际为 Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4 / Node 20.19.0（`launcher.json`、11 个阶段 `config.json`、`inspection/README-REPORT.md` 第 15–20 行；`acceptance-ledger` L28–L44），与当前基线同一套 Python 栈；3.13.12 / 2.5.5 / 1.18.1 / 3.1.2 / 8.4.2 / 22.23.4 是预同步基线检查环境（`inspection/evidence/baseline-state.md` 第 5–6 行；`acceptance-ledger` L01–L08、L11–L27）与 archived validation-all 运行（`inspection/evidence/validation-all/run_manifest.json`；论文 §4a 所称 earlier validation manifest）的记录，不是 R07 证据包环境。
- `docs/R07-optimization.md` §十 注明 `matplotlib` 仅 `paper_tables.py` 需要，为可选依赖。

### C-05/C-06 `run_r07.sh`

- `run_logged` 支持 `EXTRA_CONFIG_JSON` 环境变量合并到 `config.json` 与 summary 内嵌 config；box-relaxation 调用记录 `{"simulation_seed": 20261226, "stress_seed": 20261229}`。
- 补 `real-r06`（`r06_real_data.py --r-slopes ... --r-drc ... --out "$OUT/real-r06"`）与 `wild-hc2-diagnostic`（`r07_wild_hc2_diagnostic.py --out "$OUT/wild-hc2-diagnostic"`）步骤；`r07_pd_extra_check.py` 依赖外部 `PDfunction-Reproduce` 仓库，保持可选并在 README 说明。
- `bash -n validation/research_replication/run_r07.sh` 通过。

### C-07/C-08/C-09/C-12/C-14/C-03 文档修正

- `docs/INDEX.md`：补 `analysis-plan.md`、`deviations.md`；加入 `R08-optimization.md`；重排阅读顺序编号（1–74 + `release-notes-6.0.0.md`）；修正计数为 76 份顶层文档（含索引）；`R03-local-research` 说明改为 R03.1–R07；`changelog` 说明改为 R03–R08；状态汇总同步。脚本核对：除 `INDEX.md` 自身外无缺失链接。（R08 时遗留编号重复 24/缺 25、状态汇总漏 `deviations`、`release-notes-6.0.0.md` 未在末行，已由 R12 修正。）
- `validation/README.md`：测试计数 96 → 253（基线 233 + R08 新增 20）；`results/` 标注为 1.0.0 历史基线快照（当前验证程序 1.6.0）；Python 运行时改为 3.12（基线 3.12.7，requirements 兼容 3.10+，CI 用 3.12）；快速开始补 lock 文件；复现性补两套环境说明（R08 当时误将 R07 证据包记为 3.13.12 栈；R12 核实 zip 后更正为同一套 Python 3.12.7 栈）。
- `docs/R07-optimization.md`：§九 补当前公开仓库基线（Python 233 → R08 后 253；Node 979 passed + 2 skipped；重负载下 `release.test.js` 可能 600 s 超时，单独重跑通过）；§十 补环境说明与 matplotlib 可选；§D3 后补 R08 注记：Foerster 数据集 README 仍保留 R06 旧表述、`checksums.json` 的 `"files": 2056` 实为观测行数且未覆盖 `published-parameter-mapping.json`/`LICENSE-NOTE.md`，为保持 v1 校验和不变均未改动。
- `docs/archive/rounds/R05-optimization.md`：文首 R08 勘误（见 A1）。
- `docs/changelog.md`：新增 R08 条目。
- `SOURCE-README.md`：更新到 R08（版本 1.6.0、R08 变更表、测试计数 253、lock 文件、R08 复现命令、种子说明）。
- `validation/research_replication/README.md`：环境段落区分 R07 证据环境与基线验证环境（R08 当时误记 R07 为 3.13.12 栈；R12 核实 zip 后更正为同一套 Python 3.12.7 栈）；HC2 行补 `--out` 与 Mammen `r=√5` 修正；说明 launcher 新增步骤。

### C-10 `check:syntax` 覆盖全部生产 JS

- 新增 `scripts/check-syntax.js`：遍历 `bin/`、`src/`、`scripts/` 下全部 `.js`，以 4 并发执行 `node --check`，失败时输出文件与错误并以非零退出。
- `package.json` 的 `check:syntax` 改为 `node scripts/check-syntax.js`；Node 20.19.0 下实测 **225 个文件**通过（原手工列表 65 个，漏掉 `src/app/research/two-stage-ui.js`、`src/analysis/analysis-plan.js`、`scripts/benchmarks/claims-ledger.js` 等）。

### C-11 未使用导入清理

清理 `r07_tobit_lod.py`、`r07_tobit.py`、`r07_wild_bootstrap.py`、`r07_evidence.py`、`r07_pd_extra_check.py`、`r06_validation.py`、`paper_number_check.py`、`r07_wild_hc2_diagnostic.py` 的未使用导入（AST 核对）。

### A9 `paper_number_check.py` 门禁强化

- mHK 检查原为同义反复（`code` 与 `paper_formula` 同一表达式）；改为独立数值参考 `_MHK_REFERENCE = {1.0: 2.442015665390634, 1.5: 3.4785453814993392, 2.0: 4.4218827115345345, 3.0: 6.086995087710494}`，`_mhk_threshold(q)` 与参考值比较（容差 1e-12）。
- 新增 `_box_constrained(evidence)`：从 `r07_box_real.csv` 读取 default OLS 的 `box_constrained`，断言恰好为 `19_3_2015_WT_CX.txt: {zMIC: lower}` 与 `19_3_2015_WT_Gen.txt: {psiMin: lower}`。
- 新增 `_archive_layout(source)`：断言 `expanded_coverage.py` v1–v4 在 `archive/`、v5 在上一级、`archive/README.md` 存在。
- 兼容新旧 refit 键（见 A3）；清理未使用 `tsr` 导入。
- 用 R07 报告证据包（`EcoLab-6.2.1-other-artifacts.zip` 的 `inspection/`）运行：`paper_number_check.py --root <inspection>` 通过（exit 0）。

---

## 五、调研但未落地的方向（记录）

R08 调研由 3 个只读子代理完成（A 数值/统计与测试强度、B 性能/构建/包体积、C 可复现基础设施/文档/代码质量），候选清单见 `~/.capy/work/r08/{A,B,C}.md`。以下方向经评估后本轮不落地：

| 方向 | 证据/收益 | 不落地原因 |
| --- | --- | --- |
| JS 工作流重复 SHA-256/解析/指纹（B1） | small 完整工作流 9.36 s 中约 5–6 s 为解析/哈希/打包；async 路径改 WebCrypto 可省 2–3 s | 需改 `src/analysis/`，属 6.2.1 冻结科学核心，会改变 dist 发布清单哈希；违反“发布哈希不变”红线 |
| `profiledTrainingEvaluation` 每评价开销（B2） | standard 预设 2853 次评价、precision 示例 28,498 次轮廓重拟合；缓存/轻量 snapshot 可降 40–60% | 同上，需改 `src/analysis/` 与 `src/model/simulate-piecewise.js` |
| `parseJsonStrict`/`canonicalJson`/`sha256HexFallback`（B3） | 手写解析器 323 ms vs `JSON.parse` 18.9 ms；纯 JS SHA-256 413–450 ms vs WebCrypto 22.6 ms | 同上；且严格解析器错误语义/路径需逐项保持，风险中 |
| 前端首屏去 barrel 静态导入（B4） | `controller.js`/`dataset-loader.js` 从 `analysis/index.js` 导入两个小符号，导致首屏加载整个分析引擎（约 1.2 MB 源码） | 需改 `src/app/research/`，会改变 dist/web 哈希；行为不变但违反发布哈希约束 |
| `buildResearchPackage` 去冗余深拷贝（B5） | `research_package` 阶段 1.41 s，可省 100–300 ms/包 | 需改 `src/analysis/analysis-manifest.js`，同上 |
| `growth-comparison.js`/`optimizers.js`/`fitting.js` 每评价开销（B6/B7） | 预计 5–20% 拟合阶段收益 | 需改 `src/analysis/`，且必须严格保持浮点运算顺序；同上 |
| Python 引擎微优化（B8） | `_find_endpoint` 末尾重复 `delta`、`_algebraic_starts` 245 次 `predict` 等，预计 1–3% | 收益小且任何改动可能改变数值路径；R04–R06 已充分缓存；本轮只做正确性修正，CLI 五方法逐字节不变 |
| `dist/web` 移除未使用 CSV（B10） | CSV 2.44 MiB，占 web 构建约 31% | `src/app/tests/web-build.test.js` 断言 CSV 存在于 dist/web，移除需改既有测试并改变发布清单；本轮红线禁止 |
| JS `optimizeBounded` 收敛状态误报（A5） | DE 收敛 + NM 预算耗尽时返回 `converged:false` | 属 6.2.1 冻结 JS 核心；默认 6.2.1 示例 19 个 optimization 条目未触发，但改动会改变 dist 哈希；记录为后续版本候选 |
| JS `distributions.js` truncated-normal 低精度 CDF（A7） | A&S 近似误差 ~7.5e-8，`likelihood.js` 已有高精度 Cephes | 改动会改变 truncated-normal 采样值；属冻结 JS 核心；记录为后续版本候选 |
| JS sensitivity/monte-carlo 标量多 outputNames（A6） | 非法输入路径静默 NaN | 属冻结 JS 核心；仅非法输入路径，记录为后续版本候选 |
| `r06_validation.py` valid 依赖 best-SSE 运行 success（A14） | 可能丢弃次优收敛起点 | 改 `fit_two_stage` 选择逻辑可能影响默认拟合结果；仅验证脚本改动收益小，未落地 |
| `expanded_coverage_v5.py` 历史脚本标注（A15） | v5 仍用 3 起点自实现拟合 | 历史脚本，R05 报告已记录漂移；本轮未改，避免重跑 21,600 数据集 |
| `audit-release.js` Markdown 链接根扩展（C-13） | 未检查 `README.en.md`/`README.ja.md`/`SOURCE-README.md` | 会改变 `audit-release` 输出与 release 测试预期；本轮未改，记录为后续候选 |
| `audit-data.js` 纳入 Foerster 校验和（C-15） | Foerster 不在注册表，`audit:data` 不校验其 `checksums.json` | 可能被视为新增功能，且涉及 v1 校验和冻结；未落地 |

---

## 六、与既有报告的矛盾与更正汇总

1. **R05 覆盖率阈值自由度 bug**（A1）：`r05_validation.py merge()` 用 `F(1, m−4)` 而非 `F(1,17)`；R05 报告 §五 覆盖率表受影响。R08 修脚本并在 R05 文首加勘误；历史表不改写，引用请用 R06/R07 修正结果。
2. **R05 DL 分母截距式**（A1）：`r05_validation.py` 的 `tau2_dl` 分母与生产 `_heterogeneity` 回归式不一致；R08 已统一。
3. **Mammen 乘子方差 0.25**（A2）：`r07_wild_hc2_diagnostic.py` 原用 `r=√2`；R08 改为 `r=√5`。该脚本为探索性诊断，未进入生产路径；R07 的“无稳定改善”结论仍以修正后脚本重跑为准（本轮未重跑 80 数据集）。
4. **Foerster 数据集 README 旧表述**（C-03）：`validation/datasets/foerster-2016-timekill-v1/README.md` 仍把 19_3 CIP 0.078/0.156 与 19_3 Gen 2.5 列为无有限 MLE；实际 R07 更正为 19_3 Gen 2.5、19_3 Spec 50、22_3 CIP 0.15625（19_3 CIP 两个组是有限 MLE 但 σ 到边界，R 返回 NA SE）。为保持 v1 校验和不变，R08 不改该文件，只在 `docs/R07-optimization.md` §D3 后加注记。
5. **Foerster `checksums.json` 元数据**（C-04）：`"files": 2056` 实为观测行数；`published-parameter-mapping.json`、`LICENSE-NOTE.md` 不在 `sha256` 映射。为保持 v1 校验和不变未改动，记录为已知问题。
6. **环境版本说明冲突**（C-01）：R08 当时记录 R07 文档 §十（Python 3.13；numpy 2.5.5 / scipy 1.18.1 / pandas 3.1.2 / pytest 8.4.2；Node 22.23.4）与 replication README / SOURCE-README（Python 3.12.7 / numpy 1.26.4）不一致，并据此区分两套环境、新增 lock 文件；R08 当时未更正 R07 文档 §十。**R12 核实 zip 后更正**：R07 证据包实际为 Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4 / Node 20.19.0（`launcher.json`、11 个阶段 `config.json`、`inspection/README-REPORT.md` 第 15–20 行；`acceptance-ledger` L28–L44）；R08 当时所记 3.13.12 / 2.5.5 / 1.18.1 / 3.1.2 / 8.4.2 / 22.23.4 是预同步基线检查环境（`baseline-state.md` 第 5–6 行；L01–L08、L11–L27）与 archived validation-all 运行（`validation-all/run_manifest.json`；论文 §4a）的记录，不是 R07 证据包环境。
7. **`docs/INDEX.md` 漏列与计数错误**（C-07）：原漏 `analysis-plan.md`、`deviations.md`，计数重复计算 R07 文档；R08 已补全并重排编号，现覆盖 76 份顶层文档（含索引）。（R08 时遗留编号重复 24/缺 25、状态汇总漏 `deviations`、`release-notes-6.0.0.md` 未在末行，已由 R12 修正。）
8. **`validation/README.md` 过期**（C-08/C-12）：原写 96 项测试、Python 3.10+、`results/` 为“最近一次运行”；R08 更新为 253 项、Python 3.12 基线、`results/` 为 1.0.0 历史快照。
9. **`paper_number_check.py` mHK 同义反复**（A9）：原 `code` 与 `paper_formula` 同一表达式；R08 改为独立数值参考。
10. **`run_r07.sh` box-relaxation seed 记录**（C-05）：原 config 只记录 20261226，未记录 stress seed 20261229；R08 已补 `simulation_seed`/`stress_seed`。

---

## 七、测试与验收

- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`，SHA-256 已核对 `SHASUMS256.txt`）：`npm test` → **979 pass / 0 fail / 2 skipped**（981 tests，707.1 s；见 §八）；`npm run check:syntax` 通过（225 个 JS 文件）；`npm run check:version` 通过；`npm run audit:release` 通过（`scientific SHA-256=0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变，Markdown 89 文件，Core 7.32 MiB / Web 7.89 MiB）；`node --test scripts/tests/claims-ledger.test.js` 7 passed。`npm run audit:data` 在本公开克隆因缺 `data/raw/figshare-bw25113-growth-v1/BW25113_Growth_Round01.xlsx` 失败（公开仓库未包含原始 Figshare 工作簿，属环境事实，非本轮回归；R07 报告包中该命令通过）。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：`pytest validation -q` → **253 passed**（基线 233 + R08 新增 20；首次 65.93 s，最终复跑 73.62 s）；`pytest validation/tests/test_r08_optimization.py -q` → 20 passed（1.92 s）。
- **论文数值门禁**：`python validation/paper_number_check.py --root <R07 报告证据包 inspection 根>` → **通过**（exit 0，含新增 `box_constrained` 与归档布局检查）；改动前 main 版本同一证据根同样通过。
- **默认输出逐字节不变**：CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与改动前 `cmp` 全部 IDENTICAL。
- **发布产物不变**：`npm run build:core && npm run build:web` 后 `dist/core`（7,679,483 B / 73 文件）与 `dist/web`（8,275,190 B / 107 文件）的 SHA-256 清单与改动前逐字节相同（`diff` 无差异）。
- **红线核对**：`git diff --name-only` 无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/foerster-2016-timekill-v1/` 改动；既有测试文件零改动；应用版本 6.2.1 不变；`validation/__init__.py` 1.5.0 → 1.6.0。

---

## 八、前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ fd99b17） | 改动后（r08-optimization） | 说明 |
| --- | --- | --- | --- |
| `pytest validation -q` | 233 passed，575.77 s（负载 ~100–170） | **253 passed**，65.93 s（首次）/ 73.62 s（最终复跑，负载 ~5） | 新增 20 项；耗时差异主要来自设备负载，非代码加速 |
| `pytest validation/tests/test_r08_optimization.py -q` | — | 20 passed，1.92 s | 新增测试文件 |
| `npm test`（Node 20.19.0） | 974 pass / 3 fail / 2 cancelled / 2 skipped（981 tests），918.6 s（15m21s；`release.test.js` 600 s 超时导致 3 fail + 2 cancelled） | **979 pass / 0 fail / 2 skipped**（981 tests），707.1 s（11m48s） | 测试计数契约不变；重负载下 release 测试可能超时，单独重跑 `release.test.js`：27 passed（改动前 140.4 s，改动后 460.4 s，负载不同） |
| `paper_number_check.py --root <R07 证据包>` | 通过（exit 0） | 通过（exit 0） | 新增 `box_constrained` 与归档布局检查 |
| CLI 五方法 JSON | 基线文件 | 全部 IDENTICAL | `cmp` 逐字节 |
| Python 引擎固定夹具（r02 OLS / r02 adaptive-eb / Foerster 19_3 CX OLS） | SSE 0.017646359107805133 / 14.732418162067203 / 0.002450171772076616；中位 1.034 / 0.839 / 0.987 s（负载高） | SSE 完全相同；中位 0.187 / 0.186 / 0.211 s（负载低） | 引擎热路径未改；耗时差异来自负载，SSE/status 一致 |
| `dist/core` | 7,679,483 B / 73 文件 | 7,679,483 B / 73 文件 | SHA-256 清单逐字节相同 |
| `dist/web` | 8,275,190 B / 107 文件 | 8,275,190 B / 107 文件 | SHA-256 清单逐字节相同 |
| `npm run check:syntax` | 手工列表 65 个文件 | 225 个文件，15.7 s（负载高时） | 覆盖全部 `bin/`、`src/`、`scripts/` JS |
| 新增测试数 | 0 | 20 | `validation/tests/test_r08_optimization.py` |

> **npm test 注记**：改动前全量运行在设备高负载（load ~100–170）下 `scripts/tests/release.test.js` 触发 600 s 超时，导致 3 fail + 2 cancelled；单独重跑 `release.test.js` 27 passed（140.4 s）。改动后第一次全量运行（`after-npm-test.log`）因 `docs/INDEX.md` 已链接 `R08-optimization.md` 而文档尚未写入，release audit 报 1 项坏链失败（978 pass / 1 fail）；补写文档后单独重跑 `release.test.js` 27 passed，最终全量重跑（`after-npm-test2.log`）**979 pass / 0 fail / 2 skipped**（707.1 s）。测试计数契约（979 passed + 2 skipped）未变。

---

## 九、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 测试
npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r08_optimization.py -q

# 论文数值门禁（需要 R07 报告证据包；本机从 other-artifacts zip 的 inspection/ 解出）
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 报告证据包 inspection 根>

# 构建与检查
npm run check:syntax
npm run check:version
# npm run audit:data 需要 data/raw/ 原始 Figshare 工作簿；公开克隆不含该文件
npm run build:core && npm run build:web

# 默认 CLI 五方法（与改动前逐字节比较）
for m in OLS WLS fixed adaptive adaptive-eb; do
  /opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
    validation/datasets/r02_synthetic.csv --method "$m" --out "/tmp/r08-$m.json"
done
```

---

## 十、交付物

- 源码树（分支 `r08-optimization`，提交 `ce8106a`，PR #1：https://github.com/Keng0nion/ecolab-antibiotic-modeling/pull/1）：上述修改文件 + 新增 `validation/tests/test_r08_optimization.py`、`validation/requirements-lock.txt`、`scripts/check-syntax.js`、`docs/archive/rounds/R08-optimization.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R08-立项.md`、`R08-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/<线程代码>.md`。
- 基准日志：`~/.capy/work/r08/`（baseline/after CLI、engine timing、pytest/npm test 日志、dist 哈希清单、paper check 日志）。
