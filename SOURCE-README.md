# EcoLab 6.2.1 + R03.1 / R03.2 / R03.3 / R03.4 / R04 / R05 源代码包

本压缩包是 **EcoLab 6.2.1** 的完整源码树，叠加了 **R03.1–R03.4** 研究模块升级、**R04 引擎大优化** 与 **R05 全代码复审后的强度优化**（不新增功能，只提高强度）：`adaptive-eb`（R05 起为守卫式稳健 limma 经验贝叶斯）、高覆盖率校准模式、覆盖率代价核对、解析 Jacobian、延续法+Brent 轮廓区间、HKSJ 稳健灵敏度区间、HC3 诊断、协方差/失拟/影响/异质性诊断、16 起点 Sobol 全局拟合、生产对齐模拟与 R 外部对照。

- 基线：交付包 `ecolab-r03-code-v2.zip`（分支 `ecolab-research-r03`，HEAD `8152f82`）。
- 相对 6.2.1 的改动见 `R03-upgrade.patch`（R03/R04 部分的 git diff，6 个已跟踪文件）与 `docs/R03.1-upgrade.md`、`docs/R03.2-upgrade.md`、`docs/R03.3-upgrade.md`、`docs/R03.4-upgrade.md`、`docs/R04-optimization.md`；**R05** 的完整复审与优化见 `docs/R05-optimization.md`（另含 `R05-upgrade.patch`，记录相对 R03.3 源码树的全部差异）。
- 应用版本号仍为 **6.2.1**（JS 教学核心、模型、示例、发布哈希均未改动；仅两阶段研究界面更新）；Python 验证程序版本 `1.0.0 → 1.3.0`。
- 研究输出（`review-final-r03.*/`）不在本包内，在测试报告包 `ecolab-r03-retest-report-20261219.zip` 的 `upgrade/results/` 中。

## 目录

| 路径 | 内容 |
| --- | --- |
| `src/` `scripts/` `bin/` `index.html` `schemas/` | 应用源码（JS ES Modules、构建/检查脚本、CLI） |
| `data/` | 数据注册表、示例、原始/派生数据集（应用运行与测试需要） |
| `validation/` | Python 独立验证程序与 R03 研究模块（`models/two_stage_regoes.py`、`research_replication/`、`tests/`、`datasets/`） |
| `docs/` | 文档（含 `R03.1/2/3/4-upgrade.md`、`R04-optimization.md`、`R03-local-research.md`、`changelog.md`） |
| `review-baseline/` | 6.2.1 原版基准记录 |
| `research-audit/` | 覆盖率代价核对与 R `nls` 外部对照脚本 |
| `package.json` `package-lock.json` | Node 依赖与脚本（`npm test`、`pytest validation/tests` 等） |

不包含：`.venv/`、`dist/`、`review-final*/`（6.2.1 交付输出与 R03.1–R03.5 研究输出）、`_diff/`、`.git/`。研究输出、测试报告、论文支持材料在另一个压缩包 `ecolab-r03-retest-report-20261219.zip` 中。

## 相对 6.2.1 的改动

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | `METHODS` 增加 `adaptive-eb`；`stage_one()` 输出加 `sxx`、`residual_variance`；非数值观测统一报 `Invalid observation`（F1）；**R04**：解析 Jacobian `model_jac`、limma 风格 EB（`fit_f_dist`/`_adaptive_eb`，输出 `prior_df`/`prior_variance`）、`profile_intervals`（网格 + 二分细化端点）；**R05**：`fit_f_dist_robustly`、守卫式稳健 EB（`robust_eb`/`prior_df_group`/`outlier_probability`）、`_robust_factors`（HC3 + HKSJ）、`robust_profile_intervals`、`inference`/`diagnostics`/`heterogeneity`、16 起点 Sobol、延续法+Brent 轮廓端点、`fit_two_stage`/`profile_f_statistics` 公共入口 |
| `scripts/static/two-stage.html`、`src/app/research/two-stage-ui.js` | 方法下拉加 `adaptive-eb`；摘要表显示先验自由度/先验方差、95% 轮廓区间、HKSJ 稳健区间与稳健 EB 状态；新增“推断与诊断”表与按组先验自由度/离群概率列 |
| `validation/research_replication/expanded_coverage.py` | R03.1：4 800 数据集扩展覆盖率（单元 checkpoint） |
| `validation/research_replication/expanded_recovery.py` | R03.1：7 200 次扩展参数恢复 |
| `validation/research_replication/expanded_coverage_v2.py` | R03.2：10 000 数据集 + 校准/验证拆分（q95 样本外覆盖率） |
| `validation/research_replication/expanded_coverage_v3.py` | R03.3：16 200 数据集 + 三种噪声结构 + 校准 99% 高覆盖率模式 |
| `validation/research_replication/expanded_coverage_v4.py` | R03.4：44 800 数据集（8 真值 × m=5–60 × 4 噪声 × 200 重复）+ 宽度/ψmin 显著性代价列 |
| `validation/research_replication/expanded_coverage_v5.py` | R03.5：21 600 数据集，对照 R04 `adaptive-eb` 与 R03.1 公式（7 方法） |
| `validation/research_replication/foerster_raw_check.py` | Förster 原始 time-kill 数据与 EcoLab 派生表核验 |
| `validation/research_replication/make_r03_fixtures.py` | 生成 `r03_synthetic_wide.csv`、`r03_synthetic_large.csv` |
| `validation/datasets/r03_synthetic_{wide,large}.csv` | 新增确定性夹具（21×12、30×8） |
| `validation/tests/test_r03_upgrade.py` | 10 项测试（方法性质、夹具、生成器、模拟/生产权重一致、F1 消息） |
| `validation/tests/test_r04_optimization.py` | 14 项测试（Jacobian、`fitFDist`、EB 超参数、轮廓区间、R `nls`/`profile.nls` 对照） |
| `validation/tests/test_r05_optimization.py` | 23 项测试（limma 稳健 EB 对照、守卫式 EB、HC3/HKSJ 对照、drc LL.4 对照、轮廓/HKSJ 端点、诊断字段、失拟、公共入口） |
| `validation/research_replication/r05_validation.py`、`r05_optimizer_stress.py` | R05 生产对齐模拟（8 000 数据集）与优化器全局可靠性压力测试（240 问题） |
| `research-audit/check_limma_robust.R`、`check_hc3.R`、`check_drc_ll4.R` | R 外部对照脚本（limma 4.0.1、numDeriv、drc 4.0.0） |
| `validation/__init__.py` | `__version__` 1.0.0 → 1.2.0 |
| `docs/R03-local-research.md`、`docs/changelog.md`、`docs/R03.1/2/3/4-upgrade.md`、`docs/R04-optimization.md` | 文档 |

## 如何构建与测试（macOS / Linux）

```bash
# Node 22.23.4 / npm 10.9.9
npm ci
npm test                      # 988 项
npm run check:version && npm run audit:data && npm run check:syntax
npm run build:public          # 构建 dist/core、dist/web，release audit，可复现检查

# Python 3.13（numpy 2.5.5 / scipy 1.18.1 / pytest 8.4.2 / pandas 3.1.2）
python -m venv .venv && . .venv/bin/activate
pip install -r validation/requirements.txt pandas matplotlib
pytest validation/tests -q    # 183 项
```

## 复现 R03.1–R03.5 研究输出

```bash
python validation/research_replication/expanded_coverage.py --replicates 150 --out <dir> --workers 6      # R03.1
python validation/research_replication/expanded_coverage_v2.py --replicates 200 --out <dir> --workers 6   # R03.2
python validation/research_replication/expanded_coverage_v3.py --replicates 150 --out <dir> --workers 6   # R03.3
python validation/research_replication/expanded_coverage_v4.py --replicates 200 --out <dir> --workers 6   # R03.4（约 22 分钟）
python validation/research_replication/expanded_coverage_v5.py --replicates 150 --out <dir> --workers 6   # R03.5（约 10 分钟）
python validation/research_replication/expanded_recovery.py --replicates 400 --out <dir> --workers 6      # 7 200 次恢复
python validation/research_replication/foerster_raw_check.py --pd-root <PDfunction-Reproduce> --out <dir>
python validation/research_replication/r05_validation.py --replicates 40 --workers 2 --out <dir>      # R05 8 000 数据集
python validation/research_replication/r05_optimizer_stress.py --problems 240 --workers 1 --out <dir>  # 优化器压力
```

种子：R03.1 20261220；R03.2 20261222；R03.3 20261223；R03.4 20261224；R03.5 20261225；扩展恢复 20261221。各脚本按单元写 checkpoint，可断点续跑。
