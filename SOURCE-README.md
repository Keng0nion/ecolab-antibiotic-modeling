# EcoLab 6.2.1 源代码包

本压缩包是 **EcoLab 6.2.1** 的完整源码树，叠加了研究模块升级与多轮优化（**R03.1–R03.4** 研究模块、**R04** 引擎优化、**R05** 代码复审、**R06** 再优化、**R07** 强度优化、**R08** 验证程序/复现基础设施强度优化、**R09** 统计覆盖率提升与 **R10** 算法与数值稳健性）：`adaptive-eb`（守卫式稳健 limma 经验贝叶斯）、解析 Jacobian、延续法+Brent 轮廓区间、mHK 稳健灵敏度区间、HC3 诊断、Scheffé/Bonferroni 同时区间、协方差/失拟/影响/异质性/方差趋势/一阶段诊断、代数（变量投影）+ Sobol 全局拟合、生产对齐模拟、Foerster (2016) 真实 time-kill 数据验证与 R 外部对照（limma、drc、metafor、censReg、numDeriv）；R07 新增参数盒越界标记 `box_constrained`、可选 Tobit 一阶段（`censoring='tobit'`，默认不变）、证据呈现修正、文档索引与归档；R08 修正 R05 验证脚本阈值自由度与 DL 分母、Mammen 乘子、`tobit_slope` 输入边界、R07 证据脚本硬编码/状态污染，新增 20 项测试、环境锁定与文档一致性修正；R09 为 `analyze()` 增加可选的逐参数 HC3 profile 区间（`hc3_intervals=True`，默认路径逐字节不变），恢复 `r07_tobit_lod.py` 的 `--replicate-start`/`--include-hc3` 覆盖率诊断能力，新增 8 项测试与 R09 文档；R10 增强 profile-likelihood 端点求根稳健性、新增 Raue 2009 风格可识别性/收敛诊断（opt-in `--diagnostics`）与极端权重/方差数值守卫（默认路径输出逐字节不变；不改 JS 应用/科学核心/论文数值）。

- 各轮变更说明见 `docs/R03.1-upgrade.md`–`docs/R03.4-upgrade.md`、`docs/R04-optimization.md`、`docs/R05-optimization.md`、`docs/R06-optimization.md`、`docs/R07-optimization.md`、`docs/R08-optimization.md`、`docs/R09-optimization.md`、`docs/R10-optimization.md`。
- 应用版本号仍为 **6.2.1**（JS 教学核心、模型、示例、发布哈希均未改动；仅两阶段研究界面更新）；Python 验证程序版本 `1.0.0 → 1.8.0`（R07 1.5.0，R08 1.6.0，R09 1.7.0，R10 1.8.0）。

## 目录

| 路径 | 内容 |
| --- | --- |
| `src/` `scripts/` `bin/` `index.html` `schemas/` | 应用源码（JS ES Modules、构建/检查脚本、CLI） |
| `data/` | 数据注册表、示例、原始/派生数据集（应用运行与测试需要） |
| `validation/` | Python 独立验证程序与 R03–R10 研究模块（`models/two_stage_regoes.py`、`models/profile.py`、`research_replication/`、`tests/`、`datasets/`、`requirements-lock.txt`） |
| `validation/datasets/foerster-2016-timekill-v1/` | R06 新增：Foerster et al. (2016) 23 个原始 time-kill 文件、规范化观测、R 一阶段斜率与 drc 参数、已发表参数映射（内容与校验和自 v1 起不变） |
| `validation/research_replication/archive/` | R07 归档：`expanded_coverage.py` v1–v4 与 `README.md`（v5 留在上一级；结果文件未删） |
| `docs/` | 文档（含 `INDEX.md` 阅读索引、`R03.1/2/3/4-upgrade.md`、`R04–R10-optimization.md`、`R03-local-research.md`、`changelog.md`） |
| `research-audit/` | 外部对照脚本（R `nls`、limma 稳健 EB、HC3/mHK、drc LL.4、metafor DL、censReg + drc 的 Foerster 复现） |
| `package.json` `package-lock.json` | Node 依赖与脚本（`npm test`、`pytest validation/tests` 等） |

不包含：`.venv/`、`node_modules/`、`dist/`、临时缓存与个人环境配置。

## R10 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `_Profile.eval` 重试与 `retries`/`retry_successes`；`_fit_success`；`_find_endpoint` 失败点重试/停滞上限/非单调细化/二分回退；`_bisect_crossing`；`_profile_shape`/`_grid_shape`/`_asymmetry_log`/`_profile_diagnostics`/`_identifiability_summary`/`_convergence_diagnostics`；`analyze(..., diagnostics=True)` 与 CLI `--diagnostics`；`_trigamma_inverse` 大 x 渐近、`_pooled_scale`、`fit_f_dist` 回退、`_winsorized_moments` 小 df2 钳制、`_safe_scale_and_fstat`、`fit_f_dist_robustly` 回退、`_heterogeneity` 溢出守卫、`_fit_weights` 权重归一化、`_is_exact_fit` 尺度不变判定、`_algebraic_starts` 提升不变量；默认路径输出逐字节不变 |
| `validation/models/profile.py` | `latent_fractions_at` 在指数溢出时用饱和极限替代 NaN |
| `validation/tests/test_r10_optimization.py` | 新增 29 项回归测试（只新增，不改既有测试） |
| `docs/R10-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`validation/README.md` | R10 文档、索引与计数、变更记录、诊断/数值边界说明、验证 README 同步 |
| `validation/__init__.py` | `__version__` 1.6.0 → 1.8.0（R09 为 1.7.0） |

## R09 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `analyze(..., hc3_intervals=True)` / `_analyze_groups(..., hc3_intervals=True)` 新增可选 `hc3_profile_intervals` 与 `hc3_thresholds`（逐参数 `max(1, HC3 factor)` 膨胀阈值，非有限因子用 `1e9`，永不窄于边际 F 区间）；默认 `hc3_intervals=False` 不新增键、输出逐字节不变；CLI 新增可选 `--hc3-intervals` |
| `validation/research_replication/r07_tobit_lod.py` | 恢复 `--replicate-start`、`--methods`、`--include-hc3`；默认 20 重复输出字段/JSON 与 R07 基线一致；`--include-hc3` 输出 HC3/HC3+mHK/Bonferroni/Scheffé 覆盖、联合覆盖、宽度因子与逐参数 `covered_*`/`F_*`/`hc3_q_*` |
| `validation/tests/test_r09_optimization.py` | 新增 8 项测试（默认路径无 HC3 键、HC3 阈值公式/嵌套/严格 JSON、Tobit 路径、`r07_tobit_lod` 默认/HC3 字段、`replicate_start`、summary 列）；Python 基线 253 → **261 passed** |
| `docs/R09-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md` | R09 文档、索引/计数/版本同步、HC3 覆盖率与宽度证据、复现命令 |
| `validation/__init__.py` | `__version__` 1.6.0 → 1.7.0 |

## R08 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `tobit_slope` 输入校验（`n≥3`、至少 2 个不同时间点、有限输入、`censored` 长度与 0/1 标志、`lod` 有限/可广播）；合法输入与默认路径数值不变 |
| `validation/research_replication/r05_validation.py` | `fcrit` 改为 `F(1, n_groups−4)=F(1,17)`；DL 分母改为回归式 `Σ a_i(1−h_ii)`；`fit is None` 分支按 4 参数写行 |
| `validation/research_replication/r07_evidence.py` | 新增正确键 `n_improved_gt_1e-6`（保留旧键兼容）；边界/scenario 常量替代硬编码；`profile_intervals` 状态保护；`fit_failed` 分支补 `__all__` 行 |
| `validation/research_replication/r07_box_relaxation.py` | `_box` context manager 保存/恢复模块全局 `L/H`，避免同进程污染 |
| `validation/research_replication/r07_wild_hc2_diagnostic.py` | Mammen 乘子改为 `r=√5`（方差 1）；抽出 `two_point_multiplier`；新增 `--out` 与 `main()` |
| `validation/research_replication/r07_tobit_lod.py`、`r07_tobit.py` | 导入 `L/H` 替代硬编码；修正 `r07_tobit.py` 单位 docstring；清理未使用导入 |
| `validation/research_replication/run_r07.sh`、`README.md` | box-relaxation config 记录 `simulation_seed=20261226` 与 `stress_seed=20261229`；补 `real-r06` 与 `wild-hc2-diagnostic` 步骤；环境说明区分 R07 证据环境与基线验证环境 |
| `validation/paper_number_check.py` | mHK 检查改为独立数值参考；新增 `box_constrained` 触发清单与归档布局检查；兼容新旧 refit 键 |
| `validation/requirements-lock.txt` | 基线环境精确锁定（Python 3.12.7：numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4） |
| `scripts/check-syntax.js`、`package.json` | `check:syntax` 改为遍历 `bin/`、`src/`、`scripts/` 全部 225 个 JS 文件 |
| `validation/tests/test_r08_optimization.py` | 新增 20 项回归测试（只新增，不改既有测试） |
| `docs/R08-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/R05-optimization.md`、`docs/R07-optimization.md`、`validation/README.md` | R08 文档、索引补全与计数修正、R05 勘误、R07 基线/环境/数据集 README 注记、验证 README 更新 |
| `validation/__init__.py` | `__version__` 1.5.0 → 1.6.0 |

## R07 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | 条件性 `box_constrained` 输出（自然尺度方向；无约束时不加键）；可选 `tobit_slope`、`stage_one(..., censoring='tobit')`、`analyze(..., censoring='tobit')`、CLI `--censoring/--on-unbounded` 与 stderr 提示；默认 `ols` 路径逐字节不变 |
| `validation/research_replication/r07_evidence.py` | B1 实际轮廓区间宽度/参数盒占比/端点碰盒（5 重复，seed 20261226，5 方法）；B2 ψmin/κ 机制复分析与 17 个极端解随机起点复拟合 |
| `validation/research_replication/r07_box_relaxation.py` | C3 放宽参数盒实验（240 压力题、960 覆盖数据集、23 真实文件），不改默认盒 |
| `validation/research_replication/r07_tobit.py`、`r07_tobit_lod.py` | D3 246 组 R censReg 对照；D4 全删失报错/标记；D5 lod 模拟（20 重复） |
| `validation/research_replication/r07_wild_bootstrap.py` | E wild bootstrap 原型评估（m∈{12,40}、tau/contam、B=19、10 重复） |
| `validation/research_replication/r07_wild_hc2_diagnostic.py` | HC2 Rademacher/Mammen 探索诊断；保留无稳定改善的结果 |
| `validation/research_replication/r07_pd_extra_check.py` | F PDfunction 额外数据哈希核对与 CX2 一致性检查 |
| `validation/research_replication/run_r07.sh`、`README.md` | R07 统一入口和每阶段命令、默认值、环境、证据路径说明 |
| `validation/paper_number_check.py` | 从底层证据复算稿件数值；缺文件或数值不一致时失败 |
| `validation/tests/test_paper_number_check.py` | 覆盖成功路径、缺失证据及篡改预期值的失败路径 |
| `src/app/research/two-stage-ui.js`、`scripts/static/two-stage.html` | 参数盒限制提示行 |
| `docs/R07-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`docs/R03-local-research.md` | R07 文档、71 份文档索引、变更记录、验证范围声明与 B3 措辞修正 |
| `validation/__init__.py` | `__version__` 1.4.0 → 1.5.0 |

## 如何构建与测试（macOS / Linux）

```bash
# Node 20.19.0 / npm 10.8.2
npm ci
npm test                      # Node 20.19.0: 979 passed, 0 failed, 2 skipped (unavailable source workbooks)
npm run check:version && npm run audit:data && npm run check:syntax
npm run build:web

# Python 3.12.7 / NumPy 1.26.4 / SciPy 1.13.1 / pandas 2.2.2 / pytest 7.4.4
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r validation/requirements.txt        # 兼容范围（CI）
pip install -r validation/requirements-lock.txt   # 精确锁定基线环境
pytest validation/tests -q    # 290 passed（R08 后 253 + R09 新增 8 + R10 新增 29）
```

Node 20.19.0 is the exact-reproduction reference for numerical artifacts. A Node 26.4.0 diagnostic produced three byte-identity failures in committed floating-point artifacts; those tests pass under Node 20.19.0. The diagnostic and logs are retained in the inspection archive.

## 复现 R03.1–R07 研究输出

```bash
# R06 生产对齐模拟与真实数据（见 docs/R06-optimization.md §七）
python validation/research_replication/r06_validation.py --replicates 60 --workers 8 --out <dir>
python validation/research_replication/r06_real_data.py --r-slopes <ext>/foerster_stage1_slopes_r.csv \
    --r-drc <ext>/foerster_drc_r.csv --out <dir>/real
# R07 新增（详见 docs/R07-optimization.md §十）
python validation/research_replication/r07_evidence.py width --replicates 5 --workers 8 --out <dir>
python validation/research_replication/r07_evidence.py mechanism --trials <r06>/r06_trials.csv.gz --out <dir>
python validation/research_replication/r07_box_relaxation.py --workers 8 --out <dir>
python validation/research_replication/r07_tobit.py --out <dir>
python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 8 --out <dir>
python validation/research_replication/r07_wild_bootstrap.py --replicates 10 --B 19 --workers 8 --out <dir>
python validation/research_replication/r07_pd_extra_check.py --pd <PDfunction-Reproduce> --out <dir>
# R08 新增检查（不重跑大模拟）
pytest validation/tests/test_r08_optimization.py -q
python validation/paper_number_check.py --root <R07 报告证据包根目录>
npm run check:syntax
# R09 新增：可选 HC3 profile 区间与 Tobit LOD HC3 覆盖率诊断（seed 20261226，20 重复，800 数据集）
python validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 4 --include-hc3 --out <dir>
pytest validation/tests/test_r09_optimization.py -q
# R10 新增检查（不重跑大模拟）
pytest validation/tests/test_r10_optimization.py -q
python -m validation.models.two_stage_regoes validation/datasets/r02_synthetic.csv \
    --method OLS --out /tmp/r10-diag.json --diagnostics
```

种子：R03.1 20261220；R03.2 20261222；R03.3 20261223；R03.4 20261224；R03.5 20261225；R05 20261226；R06 20261226（模拟）/ 20261229（优化器压力）；R07 20261226（宽度/机制/lod 复用 R06 数据集种子）、20261229（压力）、20261231（wild bootstrap 重抽）；R08 不新增模拟种子，沿用 R07 种子（Mammen 修正仍用 bootstrap seed 20261231）；R09 不新增模拟种子，沿用 R07 的 20261226（Tobit LOD 基线/确认性/独立块）；R10 不新增模拟种子，沿用既有夹具与种子。各脚本按单元写 checkpoint，可断点续跑。

## 科学论文

作者为 Kengo Kubota。英文论文 PDF、Typst 源码及所需图像保存在 `paper/`。使用 Typst 0.15.1，从该目录运行 `typst compile --diagnostic-format short main.typ main.pdf`。投稿仍需补充单位、通信邮箱、作者声明、目标期刊及归档 DOI 等作者输入；完整数值证据、执行日志和验收台账随检查材料单独归档。
