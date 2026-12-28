# R12：文档与证据一致性修正（只改文档/注释）

日期：2026-12-25（JST）　·　应用 `6.2.1` / 分析 `2.2.0` / 教学核心 `2.0.0` / 验证程序 `1.8.0` 均不变
基线：原 main @ `12219070335bcf8869cad86b121fce1f9809e028`（R08 合并提交）；已 rebase 到 `origin/r11-tests` @ `b62f1bf1cc6a190f846ef2c0fe850a27ba159ada`（含 R09/R10/R11/R13/R19）；分支 `r12-docs`
输入：`00-账本/文档审计-2026-12-25.md`（H1–H9、M1–M30）、`00-账本/覆盖率审计-2026-12-25.md`、R07 证据包 `EcoLab-6.2.1-other-artifacts.zip` 的 `inspection/`。
范围：只改文档与注释（含 `validation/research_replication/r07_tobit.py` 的 docstring 与 `.github/workflows/coverage.yml` 第 7 行注释）；不改代码逻辑、论文数值、版本号；不改 `src/`、`paper/`、`index.html`、`schemas/`、既有测试；M10 经 Captain 授权只改 `data/derived/claims-ledger.json` 的 `citedIn` 并用 `--write` 重新生成 `docs/claims-ledger.md`；push `r12-docs`（不合并）。
约束：不手改生成文件 `docs/claims-ledger.md`（M10 用 `node scripts/benchmarks/claims-ledger.js --write` 生成）；R11/R13 已合并进 `origin/r11-tests`，rebase 后按实际计数同步（Node 1061 tests / 1059 pass + 2 skipped、pytest 420 passed、JS 226、`expectedTests` 1061、INDEX 82 份、`research_replication` R03–R09）。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| H1 环境 provenance | 已修正：R07 证据包 = Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4 / Node 20.19.0（`launcher.json`、11 个阶段 `config.json`、`inspection/README-REPORT.md` 15–20 行）；3.13.12 / 2.5.5 / 1.18.1 / 3.1.2 / 8.4.2 / 22.23.4 归为 archived primary simulation / earlier validation manifest（`validation-all/run_manifest.json`，论文 §4a）与预同步基线检查环境（`baseline-state.md` 5–6 行；`acceptance-ledger` L01–L08、L11–L27）。`docs/R07-optimization.md` §十、`docs/archive/rounds/R08-optimization.md`、`validation/README.md`、`validation/research_replication/README.md`、`docs/changelog.md` 同步；`paper/` 未改。 |
| H2/H3 外部数据集 | 已修正：`validation/README.md` 改为 43 条曲线 / 1,733 观测、留 2 条留出（10+2 / 10+2 / 5+2 / 4+2 / 4+2）、逐曲线 RMSE `0.011–0.027`、合并/逐曲线 `7.5–14.2x`（离散 ≤0.5 h 的三种培养基 `1.17–1.56`）、`ψmax` `0.1793–0.6628`（中位 `0.4419`，跨度 `1.09`）；结论表拆成“外部数据集”与“随机效应模拟（τ=0.08，5000 次重复）”两行。`docs/changelog.md` 同步。 |
| H4/H5 过期状态与旧路径 | 已修正：`docs/limitations.md:88` 改为 R08 已合并/推送/Pages success；`docs/R03-local-research.md:11` 改指 `archive/expanded_coverage.py`；`:5` 补 R07 Tobit 说明。 |
| H6/H7/H8 覆盖率口径 | 已修正：`docs/coverage-report.md` 顶部新增「当前基线快照（2026-12-25，main @ 1221907；R11/R13 合并前）」，记录该快照 CI run `51646160910`（981 tests / 979 pass / 2 skipped；gate overall 93.44 / 88.16 / 95.54；188 files；10577/11997；2 个 `new-unloaded-file` failure；runner all files 91.79 / 87.80 / 94.61）与基线（102 files / `expectedTests` 977 / overall 94.39 / 88.12 / 95.75 / 185 files / 10432 / 11838）；保留 2026-12-09 历史快照并标注；5 vs 6 统一为 5；晋升条件统一为连续 10 次完整运行、0 次 `branches-hit-loss`，并更新当前状态（run `48691212476` OK 977 tests；2026-12-20 起 5 次带 1 个 `new-unloaded-file` failure，2026-12-24 起 3 次带 2 个）。`docs/maintenance.md`、`docs/release-checklist.md`、`.github/workflows/coverage.yml:7` 同步。R11/R13 已合并：`expectedTests` 1061、Node 1061 tests（1059 pass + 2 skipped）、pytest 420 passed、JS 226；`docs/archive/rounds/R11-optimization.md`、`docs/archive/rounds/R13-optimization.md` 已在树内；快照中的 977/981/225 保留为 main @ 1221907 历史记录。 |
| H9 英文/日文 README | 已修正：补 calibration-branch 句、§5 Morris/Sobol 数字（small 与 6.2.1 precision）、§10.2 Python 验证段、日文 validation/README 链接、树状图 split-conformal 步、§2.1 链接、M19 误译、20.7% / `Cond00007` / 半径 0.0111→0.0627、英文 `not false`、日文中文词清理。 |
| M1–M9 | 已修正（M2 见下）：wild bootstrap max 统计量统一为“3 个单元改善、1 个单元下降（0.763–0.875）”；R04 版本 1.2.0 与 Phipson 后续注记；R06 Tobit 结论加 R07 注记；R03-local-research F 参考补 R07；changelog psiMax 范围/中位数；独立拟合相对差 `5.7e-7 / 5.4e-7 / 3.8e-9`；INDEX 编号 24/25、末行、现行汇总补 `deviations`、`coverage-change-design` 单列设计（未实现）、R08 标“最新合并轮”。 |
| M2 单位 | **审计建议不成立**：R 表 `stage1-slopes-r.csv`、`check_foerster_censreg.R:34`（R `log` 为自然对数）与 parity 循环（`paper_stage_rows` 返回 `math.log(cfu)`，直接传给 `tobit_slope`）均为 **ln 单位**；`r07_tobit.json` 的 `1.242e-7` 是 ln 差。保留 `docs/R07-optimization.md:205` 与 `docs/archive/rounds/R06-optimization.md` 的“ln 单位”；修正 `docs/archive/rounds/R08-optimization.md:17/54` 与 `validation/research_replication/r07_tobit.py:5-6` docstring 为 natural-log units；`SOURCE-README.md:32` 同步。 |
| M10 claims-ledger | **已处理（Captain 授权，rebase 后单独提交）**：`data/derived/claims-ledger.json` 的 `citedIn` 8 处错配已修正（`b2a-original-sigma0.3`、`b2a-requested-46.8`、`b9-bridging-drop`、`b11-ratio-b`、`b11-ratio-c`、`shape-gain-k8`、`same-condition-other-curves-rmse`、`builtin-dev-rmse` 通配符改为 5 个明确示例 JSON）；用 `node scripts/benchmarks/claims-ledger.js --write` 重新生成 `docs/claims-ledger.md`，`--check` OK（20 claims，17 verified and reproduced，0 warning）。 |
| M11–M12 validation README | 已修正：目录树 `accuracy/` 补 W/X 线、`reports/` 改为报告产物 `composition-parameter-model.md`、`research_replication/` 注明 README 聚焦 R07/R08；耗时说明改为“视机器与并行度而定”；工作进程改为“最多 4 个（覆盖率按 CPU 数一半、上限 4；异质性默认 4）”；快速开始补 `ECOLAB_REPLICATES_MAX_CURVES=80 ECOLAB_BATCH_MAX_CURVES=40`；外部数据集作者改为 Zhang、Sawamura 与 Ying（并注明数据集文件仍记 Aida 与 Ying，见 `docs/data-inventory-accuracy.md` §3.4）；`docs/data-license-note.md` 补 `31239436` 的 Figshare null / DataCite `cc-by-4.0` 记录；`validation/datasets/figshare-ecoli-bw25113-defined-media-v1/README.md` 与 `docs/changelog.md` 同步；`summary.md` 注记补 `CC-BY-4.0` 旧文本说明。 |
| M13–M19 SOURCE-README/README | 已修正：`audit:data` 缺原始工作簿说明；标题改“复现 R03.1–R19 研究输出”；R08 表补 3 个实际改动文件；英文/日文 §4.3/§6.1 段落归位并补 20.7% / `Cond00007` / 0.0111→0.0627 / benchmark 命令；§2.1 链接；树状图 split-conformal 步；M19 误译；`SOURCE-README.md` 细节（23 数据文件 + 2 清单、`package.json` 无 pytest、71 份索引为 R07 当时、种子列表补 20261221/20261240/20261250、`r07_wild_hc2_diagnostic.py` 注记）。 |
| M20–M23 README/limitations | 已修正：`README.md`、`README.en.md`、`README.ja.md`、`docs/limitations.md`、`docs/portfolio-case-study.md` 明确 small 预设（6.0.0/6.1.0）与当前 6.2.1 precision 示例（8 条 Morris 轨迹、64 个 Sobol 基础样本、`psiMax` `μ*≈0.22295`、`log10(N0)` `0.14053`、legacy macro RMSE `0.00833389`、`converged=true`）；limitations 适用版本补教学核心 2.0.0 / 验证程序 1.6.0；同时覆盖改 `80.8% → 80.7%`；英文摘要补校准分支模型句。 |
| M24–M30 覆盖率/细节 | 已修正：release-checklist 顶部加 2026-12-09 快照注记；coverage-report 5 vs 6 统一为 5；summary.md 0.0255 注记为随机效应 τ（同文件表格 0.02802）；全网格改“0–22 h 每 0.5 h，含 t=0 | 45”；`validation/research_replication/README.md` 标题统一为 `# R03–R09 research replication` 并加范围说明；`validation/requirements.txt` 头注释改 R03–R09；`SOURCE-README.md` 细节见 M28；其他低严重度措辞/历史口径同步。 |
| 版本/红线 | 应用 `6.2.1`、分析 `2.2.0`、教学核心 `2.0.0`、验证程序 `1.8.0` 不变；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、既有测试零改动；无代码逻辑改动；M10 例外仅 `data/derived/claims-ledger.json` 与生成的 `docs/claims-ledger.md`；push `r12-docs`（不合并）。 |

---

## 二、高严重度 H1–H9 修正明细

### H1 R07 证据包环境 provenance

- **证据**：`inspection/evidence/r07/launcher.json` 记录 `python = "3.12.7"`、`workers = 8`、`exit_code = 0`；`production-aligned`、`width`、`mechanism`、`tobit-lod`、`tobit-parity`、`box-relaxation`、`wild-bootstrap`、`wild-hc2-diagnostic` 的 `config.json` 记录 Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2；`inspection/README-REPORT.md` 15–20 行记录同一栈与 Node 20.19.0；`acceptance-ledger` L28–L44 对应 R07 证据包。
- **修正**：`docs/R07-optimization.md` §十（298–300 行）、`docs/archive/rounds/R08-optimization.md`（105/117/122/174 行，保留 R08 当时“两套环境”的历史记录并加 R12 更正）、`validation/README.md`（334 行）、`validation/research_replication/README.md`（28 行）、`docs/changelog.md`（25 行）统一为 R07 证据包 = Python 3.12.7 / numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4 / Node 20.19.0；3.13.12 / 2.5.5 / 1.18.1 / 3.1.2 / 8.4.2 / 22.23.4 归为 archived primary simulation / earlier validation manifest（`validation-all/run_manifest.json`，论文 §4a）与预同步基线检查环境（`baseline-state.md` 5–6 行；`acceptance-ledger` L01–L08、L11–L27）。
- **未改**：`paper/` 的归属正确，保持不动。

### H2/H3 外部数据集规模、拆分、数值与结论表

- **证据**：`validation/results/external.json`：`dataset.curveCount = 43`、`observationCount = 1733`；`media[*].independentUnitCount` 为 12 / 12 / 7 / 6 / 6；`pooling.pooledOverPerCurve` 为 1.17 / 1.56 / 1.20 / 7.46 / 14.20；`summary.pooling.perCurveMacroRmseRange = 0.01056–0.02748`；`summary.psiMaxPerCurveMedianAcrossMedia = 0.1793 / 0.4419 / 0.6628 / spread 1.094`；`heterogeneityStudy` 为 τ=0.08、5000 次重复的模拟（合并偏差 27.8% → 0.2%，RMSE 降 3.7 倍，覆盖 0.858 → 0.953）。
- **修正**：`validation/README.md` 结论表拆为“外部数据集（独立研究，5 种培养基，43 条曲线 / 1,733 观测）”与“随机效应模拟（τ=0.08，5000 次重复）”两行；正文与 English summary 改为 43 曲线 / 1,733 观测、留 2 条留出（10+2 / 10+2 / 5+2 / 4+2 / 4+2）、逐曲线 RMSE `0.011–0.027`、合并/逐曲线 `7.5–14.2x`（离散 ≤0.5 h 的三种培养基 `1.17–1.56`）、`ψmax` `0.1793–0.6628`（中位 `0.4419`，跨度 `1.09`）；`docs/changelog.md` 同步。

### H4/H5 过期状态与旧路径

- `docs/limitations.md:88`：改为 R08 已合并到 `main`（PR #1，merge commit `1221907`）并推送 GitHub；`.github/workflows/deploy-pages.yml` 在 push 后运行 `npm run build:public`，2026-12-24T18:43:04Z 触发的 Deploy Ecolab to GitHub Pages 已 success。
- `docs/R03-local-research.md:11`：`expanded_coverage.py` 改指 `validation/research_replication/archive/expanded_coverage.py`（R07 归档）；`:5` 补 R07 可选 Tobit 一阶段（F 覆盖 0.841–0.897，仍低于 0.95）。

### H6/H7/H8 覆盖率报告、晋升条件与 expectedTests

- `docs/coverage-report.md` 顶部新增「当前基线快照（2026-12-25，main @ 1221907）」：
  - 该快照 CI run `51646160910`（2026-12-24，Node 20.19.0；R11/R13 合并前）：981 tests / 979 pass / 0 fail / 2 skipped；gate `overall`（10 个受跟踪目录，188 files）行 93.44% / 分支 88.16% / 函数 95.54%；`branchesHit 10577 / branchesFound 11997`；2 个 `new-unloaded-file` failure（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）；1 个 `tests-exceed-expected` warning（981 vs 977）；runner `all files` 91.79 / 87.80 / 94.61。
  - 该快照记录的基线 `data/derived/coverage-baseline.json`（schema 1.1.0；R11 合并前）：102 个生产文件、`expectedTests 977`、`overall` 94.39 / 88.12 / 95.75（185 files，`linesFound 46140`，`branchesHit 10432 / branchesFound 11838`）。
  - 保留 2026-12-09 历史快照并标注；5 vs 6 文件笔误统一为 5；晋升条件统一为“连续 10 次完整运行、0 次 `branches-hit-loss`”，并记录 R11/R13 合并前状态（run `48691212476` OK 977 tests；2026-12-20 起 5 次带 1 个 `new-unloaded-file` failure，2026-12-24 起 3 次带 2 个；尚未达到连续 10 次 0 failure，门禁继续 report-only）。
- **rebase 后当前口径（2026-12-25，`origin/r11-tests` @ `b62f1bf`）**：R11/R13 已合并，`data/derived/coverage-baseline.json` 的 `expectedTests` 已为 **1061**；Node **1061 tests（1059 pass + 2 skipped）**、pytest **420 passed**、JS **226** 文件；`docs/archive/rounds/R11-optimization.md`、`docs/archive/rounds/R13-optimization.md` 已在树内。顶部快照中的 977/981/225 是 main @ 1221907（R11/R13 合并前）的历史记录。
- `docs/maintenance.md`（80/107/109/111/133/155/190/258/270/274 行）同步当前口径并加注记；`docs/release-checklist.md` 顶部加 2026-12-09 快照注记、20/62 行“无门禁”标历史；`.github/workflows/coverage.yml:7` 注释改为 `ten consecutive complete CI runs with no branches-hit-loss`。
- R11 的 `expectedTests` 对齐：R11 已合并，`expectedTests` 已对齐到 **1061**；`docs/archive/rounds/R11-optimization.md` 已存在并链接。

### H9 英文/日文 README

- `README.en.md` / `README.ja.md`：补 calibration-branch 句（预测带对应校准分支模型）、§5 Morris/Sobol 数字（small 与 6.2.1 precision）、§10.2 Python 验证段、日文 validation/README 链接、树状图 split-conformal 步、§2.1 `./docs/research-method-evidence.md` 链接、M19 误译修正、20.7% / `Cond00007` / 半径 0.0111→0.0627、英文 `not false`、日文中文词清理。

---

## 三、中严重度 M1–M30 修正明细

### M1–M9

- **M1**：`docs/R07-optimization.md:24` 与 `docs/changelog.md:37` 的 wild bootstrap max 统计量统一为“3 个单元改善、1 个单元下降（0.763–0.875）”，与 §六表格一致。
- **M2**：见 §四“与审计建议的差异”。
- **M3**：`docs/archive/rounds/R04-optimization.md:6` 验证程序版本为 `1.1.0 → 1.2.0`；文首加后续轮次注记（R05 Phipson、bootstrap 未采用、R06 同时区间、R07 Tobit）。
- **M4**：`docs/archive/rounds/R06-optimization.md` 文首加 R07 注记，§五/§六 Tobit 结论补 R07 可选 Tobit 一阶段与 F 覆盖 0.841–0.897（仍低于 0.95）。
- **M5**：`docs/archive/rounds/R04-optimization.md:108` 的“未实现 bootstrap 区间与 Phipson 稳健超参数”加后续注记：R05 已实现 `fitFDistRobustly`，bootstrap 在 R05/R07 评估后未采用。
- **补充（Captain 提供，2026-12-25）**：`docs/archive/rounds/R05-optimization.md` 的 R08 勘误块补 R08 修正脚本重算结果（`00-账本/R05-重算-2026-12-25.md`，只读台账）：adaptive-eb 整体 F 0.9499、mHK 0.9684、tau F 0.9267、联合 F 0.7925–0.8750；DL 分母修正后 tau2_dl 均值 0.006966→0.008452（+21.3%）。历史表仍不改写。
- **M6**：`docs/R03-local-research.md:5` 补 R07 可选 Tobit 一阶段说明。
- **M7**：`docs/changelog.md:107` 改为 `0.1793–0.6628`、median `0.4419`、spread `1.09`。
- **M8**：`validation/README.md:13-14`、`:348`、`docs/changelog.md:170` 统一为 `5.7e-7 / 5.4e-7 / 3.8e-9`（与 `identifiability.json` 一致）。
- **M9**：`docs/INDEX.md` 编号 24→25、`release-notes-6.0.0.md` 移到末行、注记改“上表 75 行”、现行汇总补 `deviations`、`coverage-change-design` 单列设计（未实现）、R08 标“最新合并轮”；`docs/archive/rounds/R08-optimization.md:116/175` 加 R12 修正注记。

### M10（已处理，Captain 授权，rebase 后单独提交）

`data/derived/claims-ledger.json` 的 `citedIn` 有 7+1 处错配，已按 Captain 授权修正：

- `b2a-original-sigma0.3`：`citedIn` 含 `docs/accuracy-roadmap.md`，实际在 `docs/accuracy-report.md`。
- `b2a-requested-46.8`：`citedIn` 只写 `docs/n0-information.md`，实际在 `docs/sigma-audit-design.md:97`。
- `b9-bridging-drop`：`citedIn` 含 `docs/accuracy-report.md`，实际在 `docs/bridging-correction.md`。
- `b11-ratio-b` / `b11-ratio-c`：`citedIn` 含 `docs/accuracy-report.md`，实际在 `validation/reports/composition-parameter-model.md`。
- `shape-gain-k8`：`citedIn` 含 `docs/shape-model-proposal.md`，实际在 `docs/w2-smoothing-vs-shape.md` 与 `docs/precision-closing-report.md`。
- `same-condition-other-curves-rmse`：`citedIn` 含 `docs/precision-closing-report.md`，实际在 `docs/builtin-generalisation.md`。
- `builtin-dev-rmse`：`data/examples/*.json` 通配符会匹配不含该值的 `ciprofloxacin-washout.json`，建议明确列出 5 个示例 JSON（5.0.0、6.0.0、6.1.0、6.2.0、6.2.1）。

处理结果（提交 `730177f`）：只改 `data/derived/claims-ledger.json` 的 `citedIn`（`b2a-original-sigma0.3` 删 `docs/accuracy-roadmap.md`；`b2a-requested-46.8` 改 `docs/sigma-audit-design.md`；`b9-bridging-drop` 删 `docs/accuracy-report.md`；`b11-ratio-b`/`b11-ratio-c` 删 `docs/accuracy-report.md`；`shape-gain-k8` 删 `docs/shape-model-proposal.md`；`same-condition-other-curves-rmse` 删 `docs/precision-closing-report.md`；`builtin-dev-rmse` 的 `data/examples/*.json` 改为 5 个明确示例 JSON：5.0.0、6.0.0、6.1.0、6.2.0、6.2.1），再用 `node scripts/benchmarks/claims-ledger.js --write` 重新生成 `docs/claims-ledger.md`；`--check` OK（20 claims，17 verified and reproduced，0 warning）。未手改生成文件。

### M11–M12 validation README 与数据许可

- **M11**：`validation/README.md` 目录树 `accuracy/` 改为“精度诊断模块（B/T/V/W/X 线）”；`reports/` 改为“验证报告（composition-parameter-model.md）”；`research_replication/` 改为“R03–R09 研究复现脚本与归档（README 聚焦 R07 证据包与 R08/R09 更新）”；耗时说明改为“覆盖率阶段约 4–6 分钟，视机器与并行度而定”；工作进程改为“默认最多 4 个（覆盖率按 CPU 数一半、上限 4；异质性默认 4）”；快速开始补 `ECOLAB_REPLICATES_MAX_CURVES=80 ECOLAB_BATCH_MAX_CURVES=40 python validation/run_validation.py all`；`:199` 改为“12 条曲线的培养基为 10+2”；`requirements.txt` / `requirements-lock.txt` 说明按 R13 的 CI 改动更新（`python-reproduce.yml` 安装 `requirements-lock.txt`，`validate-python.yml` 使用 `requirements.txt`）。
- **M12**：`validation/README.md:197` 与数据集 README 作者改为 Zhang、Sawamura 与 Ying（并注明数据集文件 `metadata.source.authors` 仍记 Aida 与 Ying，见 `docs/data-inventory-accuracy.md` §3.4）；许可表述统一为“许可未核实：Figshare API 元数据为 null；DataCite 记录 CC BY 4.0（2026-12-25 核对）”；`docs/data-license-note.md` §1 补 `31239436` 的 Figshare null 与 DataCite `cc-by-4.0` 记录，§3 表同步；`docs/changelog.md:102` 作者同步；`validation/README.md:110` 的 `summary.md` 注记补 `CC-BY-4.0` 旧文本说明。

### M13–M19 SOURCE-README 与英文/日文 README

- `SOURCE-README.md`：`npm run audit:data` 缺原始工作簿说明；标题改“复现 R03.1–R19 研究输出”；R08 表补 3 个实际改动文件（`r07_tobit_lod.py`/`r07_tobit.py`、`r06_validation.py`/`r07_pd_extra_check.py`/`r07_wild_bootstrap.py`、`run_r07.sh`/`README.md`）；Foerster 原始文件改为“23 个数据文件 + 2 个样本名清单（`raw/` 共 25 个 `.txt`）”；`package.json` 说明去掉 pytest；R07 表“71 份文档索引”注明 R07 当时（R08 后 76 份，当前见 `docs/INDEX.md`）；种子列表补 20261221、20261240、20261250；`r07_wild_hc2_diagnostic.py` 加“R07 文档未单列，见 `validation/research_replication/README.md`”。
- `README.en.md` / `README.ja.md`：§4.3/§6.1 段落归位；补 20.7% / `Cond00007` / 0.0111→0.0627 / benchmark 命令；§2.1 链接；树状图 split-conformal 步；M19 误译；英文 `not false`；日文中文词清理。

### M20–M23 README/limitations/portfolio

- `README.md`、`README.en.md`、`README.ja.md`：明确 `small` 预设（6.0.0/6.1.0 示例）的 2 条 Morris 轨迹、8 个 Sobol 基础样本、`log10(N0)` `μ*≈0.11151688`；补当前 6.2.1 `precision` 示例（8 条 Morris 轨迹、64 个 Sobol 基础样本、`psiMax` `μ*≈0.22295`、`log10(N0)` `0.14053`、legacy macro RMSE `0.00833389`）。
- `docs/limitations.md:40` 与 `docs/portfolio-case-study.md:10/119`：明确 small 预设（6.0.0/6.1.0）与当前 6.2.1 precision 示例的数值/收敛状态（small：`0.00833386`、未收敛；6.2.1 precision：`0.00833389`、`converged=true`，仍差于基线 `0.00304756`）。
- `docs/limitations.md:3` 适用版本补教学核心 `2.0.0` / 验证程序 `1.6.0`；`:58` 同时覆盖改 `80.8% → 80.7%`；`:94` 英文摘要补“The band corresponds to the model fitted on the calibration branch, not the full-training-set refit.”；`docs/changelog.md:135` 同步 `80.8% → 80.7%`。

### M24–M30 覆盖率与细节

- `docs/release-checklist.md` 顶部加 2026-12-09 快照注记（650 项 / 90.10% / 83.42% / 93.96%），当前基线 1061 tests（1059 pass + 2 skipped）、`expectedTests` 1061（R11 已合并）、最新 CI gate overall 93.44 / 88.16 / 95.54（run `51646160910`，R11/R13 合并前快照）；20/62 行“无门禁”标历史。
- `docs/coverage-report.md` 5 vs 6 统一为 5；`docs/maintenance.md` 同步当前口径。
- `validation/README.md:110` 的 `summary.md` 注记：`0.0255` 是随机效应 τ（`replicates.json` `betweenCurveStandardDeviation = 0.0254612`），同文件表格 `psi.standardDeviation = 0.0280206`；`summary.md:151` 的 `CC-BY-4.0` 来自冻结的 `external.json` `dataset.license`，以 README 的“许可未核实”为准。
- `validation/README.md:188` 全网格改为“全网格（0–22 h 每 0.5 h，含 t=0）| 45”。
- `validation/research_replication/README.md` 标题统一为 `# R03–R09 research replication`，并加“目录含 R03–R09 脚本与归档，README 聚焦 R07 证据包与 R08/R09 更新”；`validation/requirements.txt` 头注释改 R03–R09。
- `docs/archive/rounds/R03.1-upgrade.md`–`docs/archive/rounds/R03.4-upgrade.md` 加 R07 归档注记；`docs/archive/rounds/R05-optimization.md:27` 补 R07 归档路径注记；`docs/R03-local-research.md`、`docs/limitations.md`、`docs/portfolio-case-study.md` 其他低严重度措辞同步。

---

## 四、与审计建议的差异

1. **M2 不成立**：审计建议把 `docs/R07-optimization.md:205` / `docs/archive/rounds/R06-optimization.md:116` 的“ln 单位”改成“log10 单位”。核实 `validation/datasets/foerster-2016-timekill-v1/README.md:40-43`、`research-audit/check_foerster_censreg.R:34`（R `log` 为自然对数）、`validation/research_replication/r07_tobit.py:60-62`（parity 循环把 `paper_stage_rows` 的 `math.log(cfu)` 直接传给 `tobit_slope`）与 `r07_tobit.json`（`max_slope_abs_diff = 1.242004801227381e-07`，最差组 py ln slope `-3.09004558854522` vs R `-3.09004546434474`）后，确认 R 表与 parity 比较均为 **ln 单位**；`rows_for_file` 的 `/ LN10` 只用于 `stage_one`/`analyze` 路径。因此保留 R07/R06 的“ln 单位”，修正 `docs/archive/rounds/R08-optimization.md:17/54` 与 `r07_tobit.py:5-6` docstring 为 natural-log units；`SOURCE-README.md:32` 同步。
2. **M11 细化**：除审计所列耗时/阶段命令外，按核实报告修正目录树 `accuracy/`（B/T/V/W/X 线）、`reports/`（报告产物而非生成代码）、`research_replication/`（范围与 README 标题不一致）；工作进程改为“最多 4 个”；补 CI 缩减曲线数环境变量。
3. **M12 补强**：审计只指出许可矛盾；核实后同时修正作者署名（Zhang、Sawamura 与 Ying），并在 `docs/data-license-note.md` 补 `31239436` 的 DataCite 记录。
4. **M20 加强**：`docs/portfolio-case-study.md:10/119` 原把 small 数值当当前 6.2.1 案例；已明确区分 small（6.0.0/6.1.0）与当前 6.2.1 precision 的数值/收敛状态。
5. **M29 统一**：`validation/research_replication/README.md` 标题改为 `# R03–R09 research replication`，与 `SOURCE-README.md`、`validation/README.md`、`validation/requirements.txt` 一致。
6. **M10 已落地**：见 §三 M10；Captain 授权后在 rebase 后单独提交修改 `data/derived/claims-ledger.json` 并用 `--write` 重新生成 `docs/claims-ledger.md`。
7. **R11/R13 协调**：R11/R13 已合并进 `origin/r11-tests`；R12 rebase 后保留 R09/R10/R11/R13/R19 内容并同步实际计数（Node 1061 tests / 1059 pass + 2 skipped、pytest 420 passed、JS 226、`expectedTests` 1061、INDEX 82 份、`research_replication` R03–R09）；R13 的 `docs/archive/rounds/R13-optimization.md`、INDEX/changelog 条目已存在并保留；`python-reproduce.yml` 安装 `requirements-lock.txt`，`validate-python.yml` 使用 `requirements.txt`。

---

## 五、验证

- **`git diff --check`**：通过（rebase 后最终检查）。
- **rebase 后 `pytest validation -q`**（Python 3.12.7，`origin/r11-tests` @ `b62f1bf`）：**420 passed, 1 warning in 74.28s**（`~/.capy/work/r12/post-rebase-pytest.log`；基线 420，未新增测试）。
- **rebase 后 `node scripts/benchmarks/claims-ledger.js --check`**：OK（20 claims，17 verified and reproduced，0 warning）。
- **rebase 前验证（main @ 1221907，保留为历史记录）**：
  - `npm run check:version`：通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0）。
  - `npm run build:core && npm run build:web`：通过（Core 7.32 MiB / Web 7.89 MiB）。
  - `npm run audit:release`：通过（Markdown 90 文件；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变）。
  - `pytest validation -q`：**253 passed**（279.64 s；基线 253，未新增测试）。
  - `paper_number_check.py --root /tmp/r12-inspection/inspection`：通过（exit 0；含 R07 文档数值 needles 0.9488/0.9510/0.9484/0.9462/0.9423/0.213/0.841–0.897/423.0/875.1/1.16–1.20）。
  - Node 20.19.0 `npm test -- --test-concurrency=1`：**979 pass / 0 fail / 2 skipped**（981 tests，16m15.6s；`~/.capy/work/r12/after-npm-test5.log`）。说明：共享 8GB 设备上默认并发（`node --test`）曾因资源争抢出现 `release.test.js` 子测试空错误（`check-reproducible-build.js` 或 `rejects development metric and matching manifest`）以及 `catalog-loader.test.js` 的 `CATALOG_TIMEOUT`；单独 `node --test scripts/tests/release.test.js` 27/27 通过（4m3.7s），`node scripts/check-reproducible-build.js` 通过（125.4s），`node --test src/app/tests/catalog-loader.test.js` 4/4 通过（4.9s），串行全量通过。首次全量运行还暴露 `docs/coverage-report.md` 标题被改导致 `unloaded-files.test.js` 断言失败，已恢复标题原文并加注记，重跑通过。
- **rebase 后未重跑**：按 Captain 指示，rebase 后只跑 `pytest validation -q`，未重跑 `npm test` / `audit:release`；R11 合并后基线为 Node 1061 tests（1059 pass + 2 skipped）、pytest 420 passed、JS 226、`expectedTests` 1061，CI 会跑全量。
- **红线核对**：`git diff --name-only` 无 `src/`、`paper/`、`index.html`、`schemas/`、既有测试；`data/` 仅 M10 授权的 `data/derived/claims-ledger.json`（`citedIn`）与生成的 `docs/claims-ledger.md`；无代码逻辑/版本号改动；push `r12-docs`（不合并）。

---

## 六、红线核对

- `git diff --name-only` 仅文档/注释：`docs/`、`README*.md`、`SOURCE-README.md`、`validation/README.md`、`validation/research_replication/README.md`、`validation/datasets/figshare-ecoli-bw25113-defined-media-v1/README.md`、`validation/requirements.txt`（仅头注释）、`validation/research_replication/r07_tobit.py`（仅 docstring）、`.github/workflows/coverage.yml`（仅第 7 行注释）；M10 例外：`data/derived/claims-ledger.json`（仅 `citedIn`）与生成的 `docs/claims-ledger.md`。
- 无 `src/`、`paper/`、`index.html`、`schemas/`、既有测试改动；无代码逻辑改动；无版本号改动；push `r12-docs`（不合并）。

---

## 七、交付物与复现命令

- 分支 `r12-docs`（基于 `origin/r11-tests` @ `b62f1bf`，含 R09/R10/R11/R13/R19），push 到 `origin/r12-docs`，不合并；合并顺序 R09 → R10 → R11 → R12。
- 提交：`94c5937`（R12 文档/注释修正）、`f6926df`（验证注记）、`730177f`（M10 单独提交：`data/derived/claims-ledger.json` + `docs/claims-ledger.md`）、rebase 后口径更新提交（本文件等）。
- 新增 `docs/archive/rounds/R12-optimization.md`；更新 `docs/INDEX.md`（82 份顶层文档含索引）、`docs/changelog.md`、`SOURCE-README.md` 及上述文档。
- 台账：`00-账本/R12-立项.md`、`00-账本/R12-结果.md`；报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAMS2MPWA1PASWAJXER97KZ0.md`。

```bash
# Node 20.19.0
npm run check:version
npm test
npm run build:core && npm run build:web && npm run audit:release

# Python 3.12.7
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 证据包 inspection 根>
node scripts/benchmarks/claims-ledger.js --check
```
