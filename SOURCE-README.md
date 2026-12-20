# EcoLab 6.2.1 + R03.1 / R03.2 / R03.3 / R03.4 / R04 / R05 / R06 源代码包

本压缩包是 **EcoLab 6.2.1** 的完整源码树，叠加了 **R03.1–R03.4** 研究模块升级、**R04 引擎大优化**、**R05 全代码复审后的强度优化** 与 **R06 同行专家视角的再优化**（均不新增功能，只提高强度）：`adaptive-eb`（R05 起为守卫式稳健 limma 经验贝叶斯）、解析 Jacobian、延续法+Brent 轮廓区间、mHK 稳健灵敏度区间、HC3 诊断、Scheffé/Bonferroni 同时区间、协方差/失拟/影响/异质性/方差趋势/一阶段诊断、代数（变量投影）+ Sobol 全局拟合、生产对齐模拟、Foerster (2016) 真实 time-kill 数据验证与 R 外部对照（limma、drc、metafor、censReg、numDeriv）。

- 基线：交付包 `ecolab-r03-code-v2.zip`（分支 `ecolab-research-r03`，HEAD `8152f82`）。
- 相对 6.2.1 的改动见 `R03-upgrade.patch`（R03/R04 部分）、`docs/R03.1-upgrade.md`–`docs/R03.4-upgrade.md`、`docs/R04-optimization.md`、`docs/R05-optimization.md`；**R06** 见 `docs/R06-optimization.md` 与 `R06-upgrade.patch`（相对 R05 源码树的全部差异）。
- 应用版本号仍为 **6.2.1**（JS 教学核心、模型、示例、发布哈希均未改动；仅两阶段研究界面更新）；Python 验证程序版本 `1.0.0 → 1.4.0`。
- R03–R06 的研究输出与报告在 `ecolab-r06-report-20261220.zip` 中。

## 目录

| 路径 | 内容 |
| --- | --- |
| `src/` `scripts/` `bin/` `index.html` `schemas/` | 应用源码（JS ES Modules、构建/检查脚本、CLI） |
| `data/` | 数据注册表、示例、原始/派生数据集（应用运行与测试需要） |
| `validation/` | Python 独立验证程序与 R03–R06 研究模块（`models/two_stage_regoes.py`、`research_replication/`、`tests/`、`datasets/`） |
| `validation/datasets/foerster-2016-timekill-v1/` | R06 新增：Foerster et al. (2016) 23 个原始 time-kill 文件、规范化观测、R 一阶段斜率与 drc 参数、已发表参数映射 |
| `docs/` | 文档（含 `R03.1/2/3/4-upgrade.md`、`R04-optimization.md`、`R05-optimization.md`、`R06-optimization.md`、`R03-local-research.md`、`changelog.md`） |
| `review-baseline/` | 6.2.1 原版基准记录 |
| `research-audit/` | 外部对照脚本（R `nls`、limma 稳健 EB、HC3/mHK、drc LL.4、metafor DL、censReg + drc 的 Foerster 复现） |
| `package.json` `package-lock.json` | Node 依赖与脚本（`npm test`、`pytest validation/tests` 等） |

不包含：`.venv/`、`dist/`、`review-final*/`、`_diff/`、`.git/`。

## 相对 6.2.1 的改动（R06 新增部分）

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | **R06**：`_algebraic_starts`（变量投影闭式起点）并入 `_full_starts`（生产起点 26）；`zMIC` 下界 `0.001 → 0.0001`；`familywise_profile_intervals`（Scheffé/Bonferroni）与 `familywise_thresholds`；`stage_one` 新增自相关/DW/曲率/HC3/重复最小值诊断；`analyze` 新增 `stage_one_diagnostics`、`diagnostics.variance_trend`、`inference.leverage`/`studentized_residuals`/`mhk_factor`/`hksj_factor_note`；AIC/BIC 完整似然 + AICc + `log_likelihood`；DL 回归分母；`influence.flagged[].group`；`profile_f_statistics` 真值起点；`_analyze_groups` 拆分；`fit_f_dist_robustly` 部分无效输入修正；零方差轨迹可操作报错 |
| `validation/research_replication/r06_validation.py` | R06 生产对齐模拟：9 种结构 × m∈{5,8,12,20,40} × 8 真值 × 60 重复 = 21 600 数据集；生产起点/默认种子；同时覆盖、按参数覆盖、一阶段诊断均值；`--e2e` 校验 `analyze` 区间与 F 真值路径一致 |
| `validation/research_replication/r06_optimizer_stress.py` | R06 优化器压力测试（240 问题，6 种起点设计，参考 = 47 Sobol + 代数起点） |
| `validation/research_replication/r06_real_data.py` | Foerster (2016) 真实数据验证：Python Tobit 与 R `censReg` 对照、引擎与 drc 对照、已发表参数覆盖、删失效应、诊断 |
| `validation/tools/build_foerster_dataset.py`、`validation/datasets/foerster-2016-timekill-v1/` | 真实数据规范化与 provenance |
| `research-audit/check_metafor_dl.R`、`check_foerster_censreg.R` | metafor DL/HK 对照；Foerster 一阶段 + drc 参考实现 |
| `validation/tests/test_r06_optimization.py` | 25 项 R06 测试 |
| `src/app/research/two-stage-ui.js`、`scripts/static/two-stage.html` | 同时区间（Scheffé）、mHK 标签、AICc、方差趋势、一阶段诊断列与标记组名 |
| `validation/__init__.py` | `__version__` 1.3.0 → 1.4.0 |
| `docs/R06-optimization.md`、`docs/changelog.md`、`docs/R03-local-research.md` | 文档 |

## 如何构建与测试（macOS / Linux）

```bash
# Node 22.23.4 / npm 10.9.9
npm ci
npm test                      # 988 项
npm run check:version && npm run audit:data && npm run check:syntax
npm run build:web

# Python 3.13（numpy 2.5.5 / scipy 1.18.1 / pytest 8.4.2 / pandas 3.1.2）
python -m venv .venv && . .venv/bin/activate
pip install -r validation/requirements.txt pandas matplotlib
pytest validation/tests -q    # 208 项（183 + 25）
```

## 复现 R03.1–R06 研究输出

```bash
python validation/research_replication/r06_validation.py --replicates 60 --workers 8 --out <dir>       # R06 21 600 数据集
python validation/research_replication/r06_validation.py --e2e 120 --out <dir>                          # 端到端一致性
python validation/research_replication/r06_optimizer_stress.py --problems 240 --workers 8 --out <dir>   # 优化器压力
Rscript research-audit/check_foerster_censreg.R validation/datasets/foerster-2016-timekill-v1 <ext>     # 需要 censReg、drc
python validation/research_replication/r06_real_data.py --r-slopes <ext>/foerster_stage1_slopes_r.csv \
    --r-drc <ext>/foerster_drc_r.csv --out <dir>/real                                                   # 真实数据验证
Rscript research-audit/check_metafor_dl.R <ext>/metafor_parity.json                                     # 需要 metafor
# 以及 R03–R05 的复现命令（见 docs/R04-optimization.md、docs/R05-optimization.md）
```

种子：R03.1 20261220；R03.2 20261222；R03.3 20261223；R03.4 20261224；R03.5 20261225；R05 20261226；R06 20261226（模拟）/ 20261229（优化器压力）。各脚本按单元写 checkpoint，可断点续跑。
