# EcoLab 6.2.1 源代码包

本压缩包是 **EcoLab 6.2.1** 的完整源码树，叠加了研究模块升级与多轮优化（**R03.1–R03.4** 研究模块、**R04** 引擎优化、**R05** 代码复审、**R06** 再优化与 **R07** 强度优化）：`adaptive-eb`（守卫式稳健 limma 经验贝叶斯）、解析 Jacobian、延续法+Brent 轮廓区间、mHK 稳健灵敏度区间、HC3 诊断、Scheffé/Bonferroni 同时区间、协方差/失拟/影响/异质性/方差趋势/一阶段诊断、代数（变量投影）+ Sobol 全局拟合、生产对齐模拟、Foerster (2016) 真实 time-kill 数据验证与 R 外部对照（limma、drc、metafor、censReg、numDeriv）；R07 新增参数盒越界标记 `box_constrained`、可选 Tobit 一阶段（`censoring='tobit'`，默认不变）、证据呈现修正、文档索引与归档。

- 各轮变更说明见 `docs/R03.1-upgrade.md`–`docs/R03.4-upgrade.md`、`docs/R04-optimization.md`、`docs/R05-optimization.md`、`docs/R06-optimization.md`、`docs/R07-optimization.md`。
- 应用版本号仍为 **6.2.1**（JS 教学核心、模型、示例、发布哈希均未改动；仅两阶段研究界面更新）；Python 验证程序版本 `1.0.0 → 1.5.0`（R07）。

## 目录

| 路径 | 内容 |
| --- | --- |
| `src/` `scripts/` `bin/` `index.html` `schemas/` | 应用源码（JS ES Modules、构建/检查脚本、CLI） |
| `data/` | 数据注册表、示例、原始/派生数据集（应用运行与测试需要） |
| `validation/` | Python 独立验证程序与 R03–R07 研究模块（`models/two_stage_regoes.py`、`research_replication/`、`tests/`、`datasets/`） |
| `validation/datasets/foerster-2016-timekill-v1/` | R06 新增：Foerster et al. (2016) 23 个原始 time-kill 文件、规范化观测、R 一阶段斜率与 drc 参数、已发表参数映射（内容与校验和自 v1 起不变） |
| `validation/research_replication/archive/` | R07 归档：`expanded_coverage.py` v1–v4 与 `README.md`（v5 留在上一级；结果文件未删） |
| `docs/` | 文档（含 `INDEX.md` 阅读索引、`R03.1/2/3/4-upgrade.md`、`R04–R07-optimization.md`、`R03-local-research.md`、`changelog.md`） |
| `research-audit/` | 外部对照脚本（R `nls`、limma 稳健 EB、HC3/mHK、drc LL.4、metafor DL、censReg + drc 的 Foerster 复现） |
| `package.json` `package-lock.json` | Node 依赖与脚本（`npm test`、`pytest validation/tests` 等） |

不包含：`.venv/`、`node_modules/`、`dist/`、临时缓存与个人环境配置。

## R07 新增/变更摘要

| 文件 | 变更 |
| --- | --- |
| `validation/models/two_stage_regoes.py` | 条件性 `box_constrained` 输出（自然尺度方向；无约束时不加键）；可选 `tobit_slope`、`stage_one(..., censoring='tobit')`、`analyze(..., censoring='tobit')`、CLI `--censoring/--on-unbounded` 与 stderr 提示；默认 `ols` 路径逐字节不变 |
| `validation/research_replication/r07_evidence.py` | B1 实际轮廓区间宽度/参数盒占比/端点碰盒（5 重复，seed 20261226，5 方法）；B2 ψmin/κ 机制复分析与 17 个极端解随机起点复拟合 |
| `validation/research_replication/r07_box_relaxation.py` | C3 放宽参数盒实验（240 压力题、960 覆盖数据集、23 真实文件），不改默认盒 |
| `validation/research_replication/r07_tobit.py`、`r07_tobit_lod.py` | D3 246 组 R censReg 对照；D4 全删失报错/标记；D5 lod 模拟（20 重复） |
| `validation/research_replication/r07_wild_bootstrap.py` | E wild bootstrap 原型评估（m∈{12,40}、tau/contam、B=19、10 重复） |
| `validation/research_replication/r07_pd_extra_check.py` | F PDfunction 额外数据哈希核对与 CX2 一致性检查 |
| `validation/tests/test_r07_optimization.py` | 10 项 R07 测试（9 项 R07 + 1 项审稿回归） |
| `src/app/research/two-stage-ui.js`、`scripts/static/two-stage.html` | 参数盒限制提示行 |
| `docs/R07-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`docs/limitations.md`、`docs/R03-local-research.md` | R07 文档、71 份文档索引、变更记录、验证范围声明与 B3 措辞修正 |
| `validation/__init__.py` | `__version__` 1.4.0 → 1.5.0 |

## 如何构建与测试（macOS / Linux）

```bash
# Node 22.23.4 / npm 10.9.9
npm ci
npm test                      # 988 项（单核约 7 分钟；建议保留完整日志）
npm run check:version && npm run audit:data && npm run check:syntax
npm run build:web

# Python 3.13（numpy 2.5.5 / scipy 1.18.1 / pytest 8.4.2 / pandas 3.1.2）
python -m venv .venv && . .venv/bin/activate
pip install -r validation/requirements.txt pandas matplotlib
pytest validation/tests -q    # 229 项（修订前 227 + 2 项审稿回归测试；R07 文档旧口径 217 已过期）
```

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
```

种子：R03.1 20261220；R03.2 20261222；R03.3 20261223；R03.4 20261224；R03.5 20261225；R05 20261226；R06 20261226（模拟）/ 20261229（优化器压力）；R07 20261226（宽度/机制/lod 复用 R06 数据集种子）、20261229（压力）、20261231（wild bootstrap 重抽）。各脚本按单元写 checkpoint，可断点续跑。
