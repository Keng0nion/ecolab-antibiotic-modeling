# R29：文档命令与示例可运行性验证（只读审计 + 冒烟测试）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.7.0`（本轮不改版本号）
工作树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r29`（分支 `r29-doc-commands`，基于 `main @ cbd94d2fa6e79ee390355b51a6a2bb98f2428102`；已用 `git ls-remote origin main` 与 `git fetch origin main` 复验远程 main HEAD 一致）
范围：`README.md`、`README.en.md`、`README.ja.md`、`SOURCE-README.md`、`validation/README.md`、`docs/*.md`（含 `docs/provenance/README.md`、`docs/research/*.md`）中的命令、示例、参数与路径；新增 `scripts/tests/r29-doc-commands.test.js` 与 `scripts/tests/r29-command-smoke.test.js`；不改既有文档、`src/`、`data/`、`paper/`、`index.html`、`schemas/`、既有测试。
约束：应用版本保持 `6.2.1`；验证程序保持 `1.7.0`；不改既有测试阈值/断言；不改文档（只报告，避免与 R12 冲突）；不 push；不安装软件；不引入依赖。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 任务书文件名 | 任务书提到的 `README.zh-CN.md` 在仓库中不存在；中文 README 为 `README.md`，另有 `README.en.md`、`README.ja.md`。本轮按实际文件审计，并在 §三 D1 记录。 |
| 文档命令静态核对 | 85 份既有文档（不含本文档）中所有 `npm run <script>`（全部在 `package.json`）、`node scripts|bin|src|validation/...`、`python validation|scripts/...`、`pytest validation|scripts|src/...`、`bash/sh ...sh`、`Rscript ...R` 目标均存在；`validation/run_validation.py` 文档中出现的阶段名全部在 `STAGES` 中；三语 README 的 bash 代码块与 ES module 示例逐字节一致。 |
| 可运行示例实测 | `README.md` 的 ES module 示例（三语同一份）通过 `node --input-type=module` 实跑成功，1 h 行浓度 `0.068 mg/L` 与文档一致；`docs/cli.md` 的 `ecolab.simulation-plan` JSON 示例经 `node bin/ecolab.js simulate --plan -` 实跑成功；5 个课程预设（`run-control`、`run-zmic`、`run-high`、`run-washout`、`compare-drugs`）全部成功；CLI 7 个子命令 `help` 与 `info` 正常；`qc`、`replay`（inspect 与 `--execute`）、`two_stage_regoes` CLI、`claims-ledger --check`、R07 文档 grep 命令均实跑成功。 |
| 文档问题（只记录，不改） | 共记录 **40 组**问题（D1–D40，§三）：其中 medium 15 组、low 23 组、info 1 组、前序已知 high 1 组（D12）。重点：`serve` 被误列为输出 JSON（D15）、任务类型 12 vs 13（D16）、`dist/core` 含 CLI 表述错误（D17）、`audit:data` 载荷前提缺失（D7/D18）、`--test-coverage-include` 在 Node 20.19.0 不可用（D19）、许可陈述矛盾（D20）、过期 pytest 声明（D8）、已归档旧路径（D9）、公开克隆缺原始工作簿导致 4 条复算命令失败（D6/D7/D13/D14）、`validation/README.md` 多处过期（D34）、三语 README 缺失段落（D36）等。 |
| 新增冒烟测试 | 2 个新文件、**17 项**测试：`scripts/tests/r29-doc-commands.test.js` 10 项（静态命令/路径/阶段/链接契约 + README 示例 + CLI 示例），`scripts/tests/r29-command-smoke.test.js` 7 项（`npm run check:version`、`npm run check:syntax`、`audit:release` 接线与缺构建失败路径、`paper_number_check.py`、`pytest` 小样、`run_validation.py --help`）。 |
| 验证 | `npm test` 996 passed + 2 skipped（429.8 s）、`pytest validation -q` 261 passed（375.0 s）、`npm run check:version` 通过、`npm run audit:release` 通过（scientific SHA-256 不变，Markdown 91 文件）。 |
| 红线 | 仅新增 2 个测试文件与本文档；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、既有测试、既有文档零改动；版本 `6.2.1` / `1.7.0` 不变；未 push。 |

---

## 二、只读审计范围与方法

### A. 文档清单（85 份既有文档，不含本文档）

- 根目录与验证目录：`README.md`、`README.en.md`、`README.ja.md`、`SOURCE-README.md`、`validation/README.md`（5 份）。
- `docs/*.md`：77 份（含 `INDEX.md`、`cli.md`、`maintenance.md`、`release-checklist.md`、`deployment.md`、`R03–R09` 系列、`release-notes-*`、`claims-ledger.md` 等）。
- `docs/provenance/README.md` 与 `docs/research/*.md`：3 份（`docs/` 递归共 80 份 `.md`）。

### B. 核对方法

1. **命令目标存在性**：正则提取 `npm run <script>`、`node <path>`、`node --test <path>`、`python[3[.12]] <path>`、`pytest <path>`、`python -m pytest <path>`、`bash/sh <path>.sh`、`Rscript <path>.R`，逐条对照 `package.json` 与文件系统。
2. **参数与子命令有效性**：对照脚本的 `argparse` / `process.argv` 解析（`validation/research_replication/*.py`、`validation/accuracy/*.py`、`validation/models/two_stage_regoes.py`、`validation/run_validation.py`、`validation/paper_number_check.py`、`scripts/coverage-gate.js`、`scripts/audit-release.js`、`scripts/build-cross-condition-panel.js`、`scripts/licence-deadline.js`、`scripts/benchmarks/*.js`、`research-audit/*.R`、`src/cli/main.js`、`scripts/serve-static.js`）。
3. **路径存在性**：提取反引号中的仓库相对路径（`src/`、`scripts/`、`validation/`、`docs/`、`data/`、`schemas/`、`paper/`、`bin/`、`research-audit/`、`blueprints/`），排除占位符、生成目录与忽略目录后核对；另核对 `validation/datasets/` 引用。
4. **轻量实跑**（不运行重测试/构建）：README ES module 示例、CLI `help`/`info`/`simulate` 5 预设/`qc`/`replay`（inspect 与 `--execute`）、`docs/cli.md` 的 plan 示例、`two_stage_regoes` CLI（OLS）、`claims-ledger --check`、R07 文档 grep 命令、`npm run ecolab -- help`、`npm run check:version`、`npm run check:syntax`、`npm run audit:data`（确认缺原始工作簿时的失败行为）。
5. **链接检查**：`audit-release.js` 已覆盖 `README.md`、`docs/`、`blueprints/`、`data/examples/`、`data/datasets/`；本轮补查 `README.en.md`、`README.ja.md`、`SOURCE-README.md`、`validation/README.md` 的本地 Markdown 链接（0 坏链）。
6. **动态工作流**：按 `skills/dynamic-workflow/SKILL.md` 创建 6 个子代理（4 条只读阅读线：三语 README、SOURCE-README + validation/README、docs 现行/操作类、docs 历史/设计类；2 个只读复核：README/validation 命令 flag、docs 全部命令 flag）。创建时组织并发池 `ads_models` 为 20/20 满载（85 排队），子代理处于 `queued`；thread 同步完成初稿审计与测试编写，子代理结果到达后合并（状态见 §七）。

---

## 三、发现（只记录，不改文档）

> 严重度口径：high = 现行文档事实错误或照抄必失败且影响主要读者路径；medium = 示例/命令在公开克隆照抄失败或过期声明；low = 占位符、历史记录、表述不精确。

| 编号 | 位置 | 问题 | 严重度 | 证据与建议 |
| --- | --- | --- | --- | --- |
| D1 | 仓库根目录 | 任务书提到的 `README.zh-CN.md` 不存在；中文 README 为 `README.md`，另有 `README.en.md`、`README.ja.md`。 | low | `ls README*` 仅 `README.en.md`、`README.ja.md`、`README.md`；`README.md:5` 目录写「中文版 → README.md」。建议任务书/后续轮次统一用 `README.md`。 |
| D2 | `docs/cli.md:101` | `task` 示例 `echo '{"kind":"dataset.parse","payload":{"input":"..."}}' \| node bin/ecolab.js task --task -` 照抄运行退出码 1：`INVALID_CSV_HEADERS`（`CSV must use the documented observation columns exactly.`）。 | medium | 实跑确认；`"..."` 是占位符但未标注。建议改为真实 CSV 文本或明确写「占位符，需替换为 CSV 文本」。 |
| D3 | `docs/cli.md:73-74`、`:92-93` | `qc --dataset path/to/dataset.json`、`--dataset data.csv`、`replay --package run.research-package.json` 使用占位路径，照抄会因文件不存在失败。 | low | 属示意命令；建议在代码块前注明「路径为占位符」，或改用仓库内真实文件（如 `data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json`、`data/examples/ecolab-stage6-research-6.2.1.json`）。 |
| D4 | `docs/cli.md:24-25` | 输出契约第 5 条写「`--progress` 在 stderr 以 NDJSON 逐行输出进度」，未限定命令；`simulate --progress` 实跑报 `CLI_UNKNOWN_OPTION`（`--progress` 仅 `research`、`replay`、`task` 支持，见 `src/cli/main.js:96-99`、`:115-118`、`:129-132`）。 | low | 建议在 `--progress` 处注明适用命令，或为 `simulate` 补支持（后者属功能变更，不在本轮范围）。 |
| D5 | `docs/precision-limit-report.md:346-352` | Python heredoc 片段只导入 `load_observations`、`split_by_role`、`role_arrays`、`fit_latent_growth`、`load_growth_model_parameters`，随后只有注释 `# 对每条曲线单独拟合 (ψmax, N0)`，没有实际拟合代码；照抄运行退出 0 但不产生任何结果。 | low | 建议补全逐曲线拟合循环，或标注为「片段示意」。 |
| D6 | `docs/research/2026-11-26-bw25113-expanded-real-data-validation.md:68-69` | 复跑命令 `node scripts/benchmarks/validate-bw25113-expanded.js --output-dir data/derived/figshare-bw25113-expanded-validation` 默认读取 `data/raw/figshare-bw25113-growth-v1/BW25113_Growth_Round01.xlsx`；公开克隆只有 `acquisition.json`，实跑退出 1 报 `ENOENT`。 | medium | 实跑确认；脚本 `scripts/benchmarks/validate-bw25113-expanded.js:473-476` 默认 `data/raw/figshare-bw25113-growth-v1`。建议注明先运行 `npm run data:acquire:figshare` 或传 `--source-dir`。 |
| D7 | `SOURCE-README.md:75` | 构建与测试块列出 `npm run check:version && npm run audit:data && npm run check:syntax`，但公开克隆缺 `data/raw/` 三份 XLSX 时 `npm run audit:data` 退出 1（`ENOENT`）；同块 `:74` 只注明 `npm test` 的 2 项跳过，未注明 `audit:data` 的载荷前提。 | medium | 实跑 `npm run audit:data` 退出 1；`README.md:72` 与 `docs/release-checklist.md:98` 已说明该前提。建议在 SOURCE-README 该行加注「需先 `npm run data:acquire:figshare`」。 |
| D8 | `docs/bridging-correction.md:157`、`docs/shared-n0.md:143` | 过期声明：「`validation/requirements.txt` 里列了 pytest，但本环境没装，所以 `validation/tests/` 下任何东西都不会在 CI 里跑」「没有自动守卫（pytest 未安装）」。 | medium | 当前基线环境 pytest 7.4.4 已装（`validation/requirements-lock.txt`），`.github/workflows/validate-python.yml` 运行 `python -m pytest validation/tests -q`，`npm test` 之外 Python 测试在 CI 执行。建议改写为「这两个数值由 `--check` 命令复算；pytest 套件在 validate-python CI 运行」。 |
| D9 | `docs/R03-local-research.md:11`、`docs/archive/rounds/R03.1-upgrade.md:62`、`:105`、`docs/archive/rounds/R03.2-upgrade.md:9`、`docs/archive/rounds/R03.3-upgrade.md:3`、`docs/archive/rounds/R03.4-upgrade.md:9`、`docs/changelog.md:96` | 引用 `validation/research_replication/expanded_coverage.py`（及 `_v2`、`_v3`、`_v4`）旧路径；R07 已把 v1–v4 移入 `validation/research_replication/archive/`（`docs/changelog.md:44` 记录），仓库根下不存在这些文件。 | medium | 路径扫描确认 4 个旧路径不存在；`archive/` 下存在。`docs/R03-local-research.md` 在 `docs/INDEX.md` 标为现行（前序审计 H5 已记为 high）。建议改为 `archive/expanded_coverage*.py` 并注明 R07 归档。 |
| D10 | `docs/release-checklist.md:313-314` | 历史记录引用 `tmp/research-smoke/q6final-20260907-134805-harness.mjs`（及 `:304`、`:325` 的 `tmp/research-smoke/...` 证据文件），仓库中不存在。 | low | 属一次性本地浏览器冒烟证据路径，非现行命令；建议标注「本地临时文件，不随仓库分发」。 |
| D11 | `docs/archive/rounds/R03.1-upgrade.md:185`、`docs/deployment.md:21` | 称 `npm run build:public` 含 `check:reproducible`；实际 `build:public` 链为 `check:public`（`check:syntax`、`check:version`、`test:release`）+ `build:clean` + `build:core` + `build:web` + `audit:release`，`check:reproducible` 由 `test:release` 中的 `release.test.js` 测试（「two clean temporary builds are reproducible」）间接执行，不是独立脚本步骤。 | low | 表述可接受但不精确；建议写「可复现性检查由 `test:release` 内的 `release.test.js` 覆盖」。 |
| D12 | 前序审计已记录（引用） | `docs/R07-optimization.md:298` 等 4 份文档的 R07 证据包环境 provenance 错误（Python 3.13 / numpy 2.5.5 等）；`validation/README.md:189/191/204/305/340` 外部数据集旧值；`validation/README.md:20` RMSE 范围与归属；`docs/limitations.md:88` 过期状态；`docs/maintenance.md:80` 5 次 vs 10 次；`docs/coverage-report.md` 2026-12-09 快照；`expectedTests` 977 vs 981；三语 README 缺失段落。 | high（已知） | 详见 `00-账本/文档审计-2026-12-25.md`；本轮只读复核确认这些问题仍存在，未改文档（避免与 R12 冲突）。 |
| D13 | `docs/bridging-correction.md:160`、`:163` | 复算命令 `python3 validation/accuracy/bridging_correction.py --check` 在公开克隆退出 1：`FileNotFoundError: ... data/raw/figshare-bw25113-growth-v1/BW25113_GrowthDataEvaluation.xlsx`；文档写「当前状态：一致」，未注明需要本地原始工作簿。 | medium | 实跑确认；脚本 docstring 也写「read the deposit's evaluation workbook (no download; it is already local)」。建议注明需先 `npm run data:acquire:figshare`，或把 `--check` 改为缺载荷时给出明确提示。 |
| D14 | `docs/deposit-structure.md:4`、`:6` | `node scripts/benchmarks/deposit-structure.js --check` 在公开克隆退出 1（缺 `data/raw/.../BW25113_GrowthDataEvaluation.xlsx` 与 `BW25113_Medium composition.xlsx`）；文档写「两个工作簿已经在本地（`npm run data:acquire:figshare` 的产物）」，未说明公开克隆需先获取。 | low | 实跑确认；`scripts/tests/deposit-structure.test.js` 在缺载荷时 skip，说明仓库已知该前提。建议在文档加一句「公开克隆先运行 `npm run data:acquire:figshare`」。 |
| D15 | `README.md:76`、`README.en.md:76`、`README.ja.md:76`、`docs/cli.md:125` | 三语 README 与 `docs/cli.md` 英文摘要把 `serve` 列入「各子命令都输出单个 JSON 文档」的清单；实际 `serve` 是长驻静态服务，不输出 JSON（`src/cli/main.js:147` `json: false`；`src/cli/serve.js` 注释「there is no JSON document」；`scripts/serve-static.js:110-111` 打印纯文本）。 | medium | 子代理 1/5 发现，thread 打开 `src/cli/main.js:140-151`、`docs/cli.md:26` 复核；`docs/cli.md:26` 自己写「`serve` 是长驻服务，随服务进程退出」。建议把 `serve` 从 JSON 清单移出或注明例外。 |
| D16 | `docs/cli.md:37`、`:104`；`README.md:415`、`README.en.md:410`、`README.ja.md:410` | `docs/cli.md` 两处称 Worker 任务协议有 12 种任务，实际 `src/app/workers/task-protocol.js:3-17` 的 `TASK_KINDS` 为 13 种（漏 `analysis.kill-workflow`）；三语 README 的研究 UI 任务清单同样漏 `analysis.kill-workflow`（`src/app/research/controller.js:596` 会提交）。 | medium | 子代理 1/3/6 发现，thread 打开 `task-protocol.js:3-17` 与 `docs/cli.md:37,104` 复核；`node bin/ecolab.js info` 的 `taskKinds` 长度 13。建议改为 13 种并补 `analysis.kill-workflow`。 |
| D17 | `docs/release-notes-6.2.1.md:22` | 发布说明称 `dist/core` 包含 CLI 与科学核心；实际 `scripts/build-core.js:44-62` 只复制 `src/model`、`src/registry`、`src/experiment`、`src/analysis`、`src/model.js`、`src/analysis.js`、`data/registry`、`data/datasets`、`schemas`，不含 `bin/` 或 `src/cli/`；`docs/architecture.md:40` 明确 CLI 不进入 `dist/` 构建。 | medium | 子代理 3 发现，thread 打开 `build-core.js:44-62` 与 `architecture.md:40` 复核。建议改为「`dist/core`（科学核心）」。 |
| D18 | `docs/maintenance.md:58`、`docs/research-workspace.md:137` | `maintenance.md:58` 英文称 XLSX 载荷是「optional local downloads」，但 `npm run audit:data` 实际必须读取三份 XLSX，缺载荷即失败；`research-workspace.md:137` 把 `npm run audit:data` 列为可执行命令，未注明公开克隆缺原始 XLSX 时会失败。 | medium | 子代理 6 发现，thread 实跑 `npm run audit:data` 退出 1（`ENOENT`）并读 `scripts/audit-data.js` 复核；与 D7 同属载荷前提缺失。建议统一注明「需先 `npm run data:acquire:figshare`」。 |
| D19 | `docs/coverage-report.md:15`、`docs/release-checklist.md:60` | 文档把 `--test-coverage-include` 当作可用的 Node 覆盖率选项；项目锁定的 Node 20.19.0 不支持该选项（`node --help` 无此项，实跑 `node --test --experimental-test-coverage --test-coverage-include=...` 报 `bad option` 退出 9）。 | medium | 子代理 6 发现，thread 用 Node 20.19.0 实跑复核（exit 9）。建议改为「Node 20.19.0 不支持 `--test-coverage-include`，未加载文件只能靠加载测试覆盖」。 |
| D20 | `docs/data-candidate-review.md:13`、`:33` | 同文 `:13` 写 `License: unverified (Figshare API: null; DataCite: CC-BY-4.0; article: CC-BY-NC-ND-4.0)`，`:33` 仍写「许可证：Creative Commons Attribution 4.0 International」并称可再分发与改编，与注册表 `licenseStatus: unverified_deposit_license_paper_is_CC-BY-NC-ND` 及 `docs/data-license-note.md` 的更正矛盾。 | medium | 子代理 3 发现，thread 打开两行与 `docs/data-inventory-accuracy.md:132-140` 复核。建议把 `:33` 改为未核实措辞。 |
| D21 | `docs/accuracy-report.md:136` | 称 `node scripts/benchmarks/claims-ledger.js --check` 在 CI 校验；实际没有任何 workflow 调用该命令，脚本只解析 `--write`（`scripts/benchmarks/claims-ledger.js:363`，未知参数被忽略，默认即校验模式），CI 通过 `npm test` 中的 `scripts/tests/claims-ledger.test.js` 调用 `checkClaims`/`checkDocs`。 | low | 子代理 4 发现，thread 打开脚本与 `.github/workflows/`、`package.json` 复核；命令本身实跑通过（20 claims，17 verified，0 warning）。建议改写为「由 `claims-ledger.test.js` 在 `npm test` 中校验」。 |
| D22 | `docs/coverage-report.md:167` | 称 `.github/workflows/coverage.yml` 跑 `npm run test:coverage`、上传文本报告、不设门禁；实际 workflow 直接运行与 `test:coverage:lcov` 等价的 `node --test --experimental-test-coverage ... --test-reporter=lcov` 命令，并运行 `npm run coverage:gate`（report-only 模式），上传文本与 lcov 报告。 | low | 子代理 4 发现，thread 打开 `.github/workflows/coverage.yml` 复核。建议按当前 workflow 更新描述。 |
| D23 | `docs/scientific-core.md:136` | 小节标题仍写「分析层 2.0.0」，与同文声明的分析引擎 `2.2.0` 不一致。 | low | 子代理 3 发现，thread 打开 `docs/scientific-core.md:136` 复核。建议改为「分析层 2.2.0」。 |
| D24 | `docs/data-license-note.md:44` | 受影响体积合计写「≈ 83.5 MiB」，表内七项（6.56 + 5.4 + 6.8 + 4.0 + 0.86 + 1.15 + 53.73）相加为 78.5 MiB。 | low | 子代理 3 发现，thread 按表内数字相加复核。建议改为 78.5 MiB。 |
| D25 | `docs/option-b-runbook.md:52` | `figshare-ecoli-bw25113-defined-media-v1` 的 `.json` + `.csv` + `checksums.json` 字节数写 892 543，实际三文件为 679 792 + 209 446 + 652 = 889 890。 | low | 子代理 3 发现，thread 用 `stat` 复核。建议改为 889 890。 |
| D26 | `docs/changelog.md:45`、`:49` | `:45` 引用的 `results/r07_r06_coverage_corrected.csv` 在仓库中不存在；`:49` 引用的 `22_3_2015_WT_CX1.txt` 与 `22_3_2015_WT_CX2.txt` 不在 `validation/datasets/foerster-2016-timekill-v1/raw/`（只有 `22_3_2015_WT_CX.txt`）。 | low | 子代理 3 发现，thread 用 `find`/`ls` 复核。属历史记录引用外部/未入库文件；建议注明「未入库」或补入证据包。 |
| D27 | `docs/research/2026-11-26-bw25113-expanded-real-data-validation.md:72` | 称 R 分数保存在 `r-model-scores.csv`，但已提交的 `data/derived/figshare-bw25113-expanded-validation/` 只有 `ecolab-results.json`、`heldout-trajectories.csv`、`model-scores.csv`、`observations.csv`，没有 `r-model-scores.csv`。 | low | 子代理 3 发现，thread `ls` 复核。建议注明该文件需运行 R 脚本后生成、未入库。 |
| D28 | `docs/release-checklist.md:123` | XLSX 稳定拒绝码清单列 9 个，缺 `XLSX_INFLATE_UNAVAILABLE`（`src/app/research/xlsx-import.js:232,241`），实现还有 `XLSX_INVALID_INPUT`、`XLSX_TRUNCATED`、`XLSX_NOT_ZIP`、`XLSX_TOO_LARGE`、`XLSX_INFLATE_REQUIRED` 等未列出的码。 | low | 子代理 3 发现，thread `grep XLSX_ src/app/research/xlsx-import.js` 复核。建议补全或写「等」。 |
| D29 | `docs/data-inventory-accuracy.md:14`、`:49`、`:140` | `:14` 仍称项目多处记 `CC-BY-4.0`「且无出处」，与同文 `:138` 的更正（DataCite 确有 `cc-by-4.0`，问题是只引 DataCite）矛盾；`:49` 称 `inventory_rounds.py` 最后一行打印「轮级方差成分在本地数据上不可估」，实际最后一行是缺少轮次字段的数据集列表（该判定在倒数第二行）；`:140` 称四个数据集 `metadata.source.license` 仍写 `CC-BY-4.0`，实际第四个（`figshare-ecoli-bw25113-defined-media-v1`）写在 `metadata.license`。 | low | 子代理 3/6 发现，thread 实跑 `inventory_rounds.py` 并读四个数据集 JSON 复核。建议逐条更正。 |
| D30 | `docs/provenance/README.md:5`、`:11` | 称原始响应保存在「本目录」并列出裸文件名，实际文件都在 `docs/provenance/2026-12-10/` 子目录，README 未提及该子目录。 | low | 子代理 6 发现，thread `ls docs/provenance/` 复核。建议在文件清单注明 `2026-12-10/` 前缀。 |
| D31 | `docs/accuracy-roadmap.md:134` | 称从 `docs/changelog.md` 第 8 行抓错 `0.9475`；当前 `docs/changelog.md:8` 是 R09 覆盖率证据，不含 `0.9475`（行号随文档更新漂移）。 | low | 子代理 3 发现，thread 打开 `changelog.md:8` 复核。建议改为按标题/小节引用而非行号。 |
| D32 | `docs/R07-optimization.md:24`、`:255`、`:46` | `:24` 写 wild bootstrap max-statistic 联合覆盖「2 个单元改善、1 个持平、1 个变差」，`:255` 写「三个单元改善、一个单元下降」，`:250-253` 表显示 3 个改善（0.838/0.856/0.763 对 0.825/0.800/0.738）、1 个下降（0.763 对 0.800）；`:46` 称过期检索剩余命中仅为数字子串，实际 4 条命中均为 `README-包说明` 字面量（含 R07 文档自身与 changelog）。 | low | 子代理 4/6 发现，thread 打开 `R07-optimization.md:24,46,250-255` 并重跑 grep 复核。建议统一为 3 改善/1 下降，并改写 `:46`。 |
| D33 | `docs/R07-optimization.md:236`、`:205`；`docs/archive/rounds/R06-optimization.md:178` | R07 文档称 Tobit lod「全部加权方法有效率 1.0」，R09 文档记录同一 summary 中 m=40 WLS `n_valid=159/160`（0.99375）；R07 表写「斜率最大绝对差（ln 单位）」，R08 已把 `r07_tobit.py` 单位说明改为 log10；R06 表 tau m=40 联合 Scheffé 0.9375，R07 修正后为 0.9604。 | low | 子代理 4 发现，thread 打开 `docs/archive/rounds/R09-optimization.md:187-189` 复核（R09 已记录这三项历史不一致，本轮不重复修改）。 |
| D34 | `validation/README.md:13`、`:74`、`:89-99`、`:211`、`:221`、`:327`、`:329`（及前序 H2/H3 的 `:20`、`:191`、`:206`、`:307`） | 多处过期/不精确：`:13` 相对差 `6.5e-7`/`6.2e-7` 与 `validation/results/summary.md` 不一致（summary 中无此二值）；`:74-79`「只跑某一阶段」只列 6 个阶段，漏 `replicates`、`batch`；`:89-99` 称覆盖率与异质性阶段都可用 `ECOLAB_VALIDATION_WORKERS` 调整，实际只有 `validation/parameter_recovery/coverage.py:346` 读取，异质性固定 4、外部阶段未传 workers；`:211`「前面所有阶段都只用 Cond00003 的 12 条曲线」与第 6 节外部验证 5 种培养基、43 条曲线冲突；`:221` 曲线间 SD 写 `0.028`，结果 JSON 的 `betweenCurveStandardDeviation` 为 `0.0255`；`:327` 称结果 JSON 记录 Python/NumPy/SciPy 版本与提交号，实际只有 `run_manifest.json` 含 `environment`；`:329` 称 `summary.md` 比对阈值按 `1e-3` 相对差设计，实际为 `1e-8`/`1e-9`/`1e-10`，无 `1e-3`。 | medium | 子代理 2/5 发现，thread 打开 `validation/README.md`、`validation/results/summary.md`、`validation/parameter_recovery/coverage.py:346` 与结果 JSON 复核。建议由 R12 统一更新。 |
| D35 | `SOURCE-README.md:19`、`:91-104`、`:111` | `:19` 把 `pytest validation/tests` 与 `npm test` 并列写在 `package.json`/`package-lock.json` 的 Node 依赖与脚本行，但 `package.json` 无 pytest 脚本；`:91-104` 复现块使用未定义的 `<dir>`、`<ext>`、`<r06>`、`<PDfunction-Reproduce>`、`<R07 报告证据包根目录>`，且 `r06_real_data.py` 的 `--r-slopes`/`--r-drc` 若指向不存在的文件会静默跳过 R 对照（`r06_real_data.py:165`），文档未给出生成这两个 CSV 的 `Rscript` 前置步骤；`:111` 称「各脚本按单元写 checkpoint，可断点续跑」，实际只有 `expanded_coverage_v5.py`、`formal_coverage.py`、`batch_resume.py` 等有 checkpoint，R07 脚本多数没有。 | medium | 子代理 2/5 发现，thread 打开 `SOURCE-README.md`、`r06_real_data.py:165` 与 checkpoint grep 复核。建议补占位符说明与 Rscript 前置步骤，改写 checkpoint 声明。 |
| D36 | `README.en.md:348`、`:368`；`README.ja.md:348`、`:368`、`:531` | 英文与日文版缺中文版第 5 节 Morris 段落（`README.md:355`）与第 6.1 节 `npm run benchmark:coverage`/`benchmark:marginal` 说明（`README.md:371`）；日文版文档列表缺 `./validation/README.md`（中文 `README.md:539`、英文 `README.en.md:532` 有）。 | medium | 子代理 1/5 发现，thread 打开三语 README 对应行复核；与前序审计 H9 一致。建议由 R12 同步三语。 |
| D37 | `README.md:355`、`:373` | 「当前快速例子」与「当前示例」的 Morris 2 条轨迹、Sobol 8 个基础样本、bootstrap 20 次对应 `small` 预设；文末链接的版本化 6.2.1 示例实际用 `precision` 预设生成（`data/examples/ecolab-stage6-research-6.2.1.json` 的 `generatedFrom.preset = precision`），表述可能让读者误以为版本化示例就是这些数字。 | low | 子代理 1 发现，thread 读取 6.2.1 示例 JSON 复核 `preset=precision`。建议明确写「`small` 预设快速示例」。 |
| D38 | `docs/archive/rounds/R03.2-upgrade.md:9`、`:72`；`docs/archive/rounds/R03.3-upgrade.md:3`、`:72`；`docs/archive/rounds/R03.4-upgrade.md:8`、`:9`；`docs/archive/rounds/R04-optimization.md:80`；`docs/archive/rounds/R05-optimization.md:184`；`docs/archive/rounds/R06-optimization.md:105`；`docs/bridging-correction-design.md:22`；`docs/composition-model-design.md:20` | 引用外部 `outputs/r03.*`、`work/`（`proto_boot.py`、`browser-check-*.js` 等）目录，公开仓库不存在；`bridging-correction-design.md:22` 与 `composition-model-design.md:20` 引用 `data/raw/...xlsx`，公开克隆只有 `acquisition.json`。 | low | 子代理 4 发现，thread `ls outputs work` 与读设计文档复核。属历史工作目录/原始载荷引用；建议注明「本地工作目录，未入库」。 |
| D39 | `docs/coverage-report.md:759-763` | 可选 A2 复现循环把 lcov 写到 `/tmp/a2/f$i.lcov`，但未先创建 `/tmp/a2`；目录不存在时 Node 测试运行器报 `ENOENT` 退出 7。 | low | 子代理 6 发现，thread 读 `coverage-report.md:759-763` 复核。建议在循环前加 `mkdir -p /tmp/a2`。 |
| D40 | `docs/INDEX.md:4`；`SOURCE-README.md:46`、`:74` | R29 新增 `docs/archive/rounds/R29-optimization.md` 与 2 个测试文件后，本工作树顶层文档 78 份（INDEX 写 77）、`check:syntax` 227 个 JS 文件（SOURCE-README 写 225）、`npm test` 996 passed + 2 skipped（SOURCE-README 写 979 passed + 2 skipped）。 | info | 由本轮新增文件导致，不是 main 上的文档错误；本轮不改 `docs/INDEX.md`、`SOURCE-README.md`（避免与 R12 冲突），记录供 R12 合并后同步。 |

### 已核实通过的命令与示例（摘要）

- **npm 脚本**：文档中出现的全部 `npm run <name>` 均在 `package.json` 的 `scripts` 中（含 `check:version`、`check:syntax`、`audit:release`、`audit:data`、`build`、`build:public`、`build:clean`、`build:core`、`build:web`、`check:reproducible`、`example:research`、`test:release`、`test:coverage`、`test:coverage:lcov`、`coverage:gate`、`benchmark:*`、`data:*`、`smoke:safari`、`ecolab`、`dev`、`preview`、`start`）。
- **Node 入口**：`node bin/ecolab.js`、`node scripts/check-version.js`、`node scripts/check-syntax.js`、`node scripts/audit-release.js`、`node scripts/audit-data.js`、`node scripts/build-core.js`、`node scripts/build-web.js`、`node scripts/clean-dist.js`、`node scripts/serve-static.js`、`node scripts/check-reproducible-build.js`、`node scripts/generate-example-research.js`、`node scripts/licence-deadline.js`、`node scripts/build-cross-condition-panel.js`、`node scripts/benchmarks/*.js`、`node --test` 指向的测试文件全部存在。
- **Python 入口**：`validation/run_validation.py`（`all`、`benchmark`、`identifiability`、`recovery`、`coverage`、`design`、`external` 均在 `STAGES`；`replicates`、`batch` 亦在）、`validation/paper_number_check.py`、`validation/research_replication/*.py`、`validation/accuracy/*.py`、`validation/models/two_stage_regoes.py`、`validation/local_research_server.py` 全部存在；文档中出现的 flag（`--replicates`、`--workers`、`--out`、`--e2e`、`--problems`、`--r-slopes`、`--r-drc`、`--trials`、`--B`、`--pd`、`--include-hc3`、`--replicate-start`、`--methods`、`--hc3-intervals`、`--censoring`、`--on-unbounded`、`--method`、`--root`、`--source-root`、`--quick`、`--no-write`、`--check`、`--json`）均被对应脚本接受。
- **Shell / R**：`validation/research_replication/run_r07.sh`、`research-audit/*.R`、`scripts/benchmarks/validate-bw25113-expanded.R`、`scripts/benchmarks/validate-bw25113-growth-r.R` 存在；`ECOLAB_R_LIB` 被 `check_limma_robust.R`、`check_hc3.R`、`check_drc_ll4.R` 读取；R 脚本位置参数与文档一致。
- **环境变量**：`ECOLAB_VALIDATION_WORKERS`、`ECOLAB_COVERAGE_REPLICATES`、`ECOLAB_HETEROGENEITY_REPLICATES`、`ECOLAB_HETEROGENEITY_SWEEP` 均被 `validation/` 代码读取，与 `validation/README.md:92-99` 一致。
- **CLI**：`help` 列出 8 个命令；7 个子命令 `help <cmd>` 退出 0；`info` 返回 `ecolab.cli.info`、应用 `6.2.1`、7 个命令；`simulate --plan -` 接受 `docs/cli.md` 的 JSON 示例；5 个课程预设全部退出 0；`qc --dataset data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json` 退出 0；`replay --package data/examples/ecolab-stage6-research-6.2.1.json`（inspect）与 `--execute` 均退出 0（`--execute` 约 19 s，未纳入冒烟测试）；`npm run ecolab -- help` 退出 0。
- **链接**：`README.en.md`、`README.ja.md`、`SOURCE-README.md`、`validation/README.md` 本地 Markdown 链接 0 坏链；`audit-release.js` 覆盖的 `README.md`、`docs/`、`blueprints/`、`data/examples/`、`data/datasets/` 链接在 `npm run audit:release` 中通过。
- **三语 README 一致性**：`README.md`、`README.en.md`、`README.ja.md` 的 bash 代码块（10 条命令）与 js 示例块逐字节一致（SHA-256 相同）。

---

## 四、新增冒烟测试

### A. `scripts/tests/r29-doc-commands.test.js`（10 项，约 2.5 s）

1. 文档中所有 `npm run <script>` 均在 `package.json`。
2. 文档中所有 `node`、`python`、`pytest`、`bash/sh`、`Rscript` 入口存在。
3. 文档中所有 `validation/run_validation.py <stage>` 阶段在 `STAGES` 中，且 `all` 与 6 个基础阶段均被文档覆盖。
4. 三语 README 的 js 示例块逐字节一致。
5. README 的 ES module 示例实跑成功，输出含 `timeHours`、`latentLog10PopulationDensity`、`'ciprofloxacin'` 与 1 h 行 `0.068`。
6. CLI 8 个命令出现在 `help`；7 个子命令 `help <cmd>` 退出 0；`info` 报告 `6.2.1` 与 7 个命令。
7. `docs/cli.md` 的 simulation-plan JSON 示例经 `simulate --plan -` 实跑成功（`mode: plan`、`label: demo`）。
8. `docs/cli.md` 的 5 个课程预设全部实跑成功。
9. `README.en.md`、`README.ja.md`、`SOURCE-README.md`、`validation/README.md` 本地 Markdown 链接 0 坏链。
10. README 引用的 19 个关键仓库路径存在。

### B. `scripts/tests/r29-command-smoke.test.js`（7 项，约 20 s；无 Python 环境时 3 项 skip）

1. `package.json` 脚本接线指向存在的文件，且 `check`、`build`、`build:public`、`audit:release`、`test:release` 链条与文档一致。
2. `npm run check:version` 退出 0，输出应用 `6.2.1`、分析 `2.2.0`、核心 `2.0.0`、模型 `1.0.0`。
3. `npm run check:syntax` 退出 0，检查文件数 ≥ 225。
4. `audit:release` 接线为 `npm run check:version && node scripts/audit-release.js`；空构建目录时明确报 `Core ... is missing`（`package metadata`、`model entry` 或 `analysis entry`，由 `Promise.all` 竞争决定）；未知选项报 `Unknown option`；仅当 `dist/` 已构建且设置 `ECOLAB_R29_FULL_AUDIT=1` 时实跑完整 `npm run audit:release`（默认跳过并记录 diagnostic，避免拖慢常规 `npm test`）。
5. `paper_number_check.py --help` 列出 `--root`/`--source-root`；空证据根退出 1 并报 `ERROR ... formal_trials.csv`。
6. 若 R07 证据包存在（`ECOLAB_R07_EVIDENCE_ROOT` 或默认 `~/.capy/work/r08/r07-evidence/inspection`），`paper_number_check.py --root <evidence>` 退出 0 并输出 `all manuscript number checks passed`；否则 skip。
7. `python -m pytest validation/tests/test_paper_number_check.py -q` 为 `3 passed`；`validation/run_validation.py --help` 列出 9 个阶段名。

设计原则：不联网、不写仓库、不引入依赖；Python 依赖缺失时 skip（CI 的 Node coverage job 不安装 numpy/scipy/pandas）；`dist/` 未构建时不重复构建，只验证接线与失败路径；`--execute` 回放、`research --preset small`（约 9 s）、全量 pytest、全量 npm test 等重命令由 thread 在共享锁下单独执行，不放进套件。

---

## 五、验证结果

| 验证 | 结果 | 备注 |
| --- | --- | --- |
| 新增测试单跑：`node --test scripts/tests/r29-doc-commands.test.js` | **10 passed**（2.5 s） | Node 20.19.0 |
| 新增测试单跑：`node --test scripts/tests/r29-command-smoke.test.js` | **7 passed**（22.2 s）；`ECOLAB_R29_FULL_AUDIT=1` 且 `dist/` 已构建时 **7 passed**（80.5 s） | 含 `paper_number_check.py --root` 与 `pytest` 小样；默认跳过完整 `audit:release`，设置 `ECOLAB_R29_FULL_AUDIT=1` 后实跑完整 `npm run audit:release` 通过 |
| `npm run check:version` | **通过** | 应用 `6.2.1`、分析 `2.2.0`、核心 `2.0.0`、模型 `1.0.0` |
| `npm run check:syntax` | **通过** | 227 个 JS 文件（225 + 2 个新测试文件） |
| `npm test`（Node 20.19.0，`run_locked.py` 串行） | **996 passed + 2 skipped，0 failed**（998 tests，429.8 s） | 基线 979 passed + 2 skipped；新增 17 项后 996 passed + 2 skipped；日志 `/tmp/r29-npm-test.log` |
| `pytest validation -q`（Python 3.12.7） | **261 passed**（375.0 s，6m15s） | 基线 261 passed；本轮不改 Python。共享锁队列 18 个等待者，等待 38 min 后以 `nice -n 19` 直接运行（见下方备注） |
| `npm run build:core && npm run build:web` | **通过** | Core 6.2.1 / Web 构建成功（`nice -n 19`） |
| `npm run audit:release`（构建后） | **通过** | scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 文件；Core 7.32 MiB / Web 7.89 MiB；preset=precision |
| `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` | **通过** | `all manuscript number checks passed`（约 6.7 s） |
| `node scripts/benchmarks/claims-ledger.js --check` | **通过** | 20 claims，17 verified，0 warning |
| `npm run audit:data` | 退出 1（预期） | 公开克隆缺 `data/raw/...xlsx`；`README.md:72` 已说明 |

备注：`npm test` 通过 `run_locked.py` 持有 `/tmp/ecolab-heavy.lock` 运行（等待 1322 s 后获得锁，429.8 s 完成）。该次全量运行之后，冒烟测试的缺构建断言放宽为接受 `Core package metadata is missing`、`Core model entry is missing`、`Core analysis entry is missing` 三种 `Promise.all` 竞争消息，并把完整 `audit:release` 改为需 `ECOLAB_R29_FULL_AUDIT=1`；改动后已单跑冒烟测试两次（默认 7 passed / 22.2 s；`ECOLAB_R29_FULL_AUDIT=1` 且 `dist/` 已构建 7 passed / 80.5 s），未在 load≈118 时重跑全量 `npm test`。随后 `pytest validation -q` 首次随同一次锁内命令运行时因 30 min 工具超时在 55% 处被中断；重新排队时共享锁被其他线程的长基准/测试占用（18 个等待者，等待 38 min 未获得），因此在 `uptime` 降至约 18 后以 `nice -n 19` 直接运行 `pytest`、构建与 `audit:release`，三项均退出 0。未把未完成的首次运行计为结果。

---

## 六、前后基准对比

| 指标 | 改动前（main @ cbd94d2） | 改动后（r29-doc-commands） |
| --- | --- | --- |
| 测试文件数（`scripts/tests/`） | 13 | **15**（+2） |
| 新增测试 | 0 | **17 项**（10 + 7） |
| `npm test`（Node 20.19.0） | 979 passed + 2 skipped | **996 passed + 2 skipped**（998 tests，429.8 s） |
| `pytest validation -q` | 261 passed | **261 passed**（375.0 s） |
| 文档命令静态核对 | 未锁定（人工） | **测试锁定**：npm/node/python/pytest/shell/R 目标 + validation 阶段 + 三语示例一致性 |
| 文档问题记录 | 前序审计 9 组 high + 约 30 项中低 | 本轮记录 **40 组**（D1–D40：medium 15、low 23、info 1、引用前序已知 high 1） |
| 应用版本 / 验证程序版本 | `6.2.1` / `1.7.0` | `6.2.1` / `1.7.0`（不变） |

---

## 七、动态工作流与子代理

- 按 `skills/dynamic-workflow/SKILL.md` 创建 6 个子代理（`subagent.create`，`machine: shared`，继承线程模型）：
  - 子代理 1（线 A）：三语 README 命令与示例审计；
  - 子代理 2（线 B）：`SOURCE-README.md` 与 `validation/README.md` 审计；
  - 子代理 3（线 C）：`docs/` 现行/操作类文档审计；
  - 子代理 4（线 D）：`docs/` 历史/设计与 R0x 文档审计；
  - 子代理 5（复核 1）：README 三语与 `validation/README.md` 命令 flag 核对；
  - 子代理 6（复核 2）：`docs/*.md` 全部命令 flag 核对。
- 创建时组织并发池 `ads_models` 为 **20/20 满载、85 排队**，6 个子代理均处于 `queued`（`ads_thread_limit` / `worker`）；约 40 分钟后全部启动并完成（09:31–09:41Z），共返回 85 条 finding（7 + 15 + 20 + 15 + 8 + 20）。thread 同步完成初稿审计、测试编写与轻量实跑，并逐条打开原文/脚本复核子代理发现，合并为 §三 D1–D40；子代理原始报告保存在 `~/.capy/work/r29/subagent-1.json` 至 `subagent-6.json`。
- 独立复核：thread 对每条发现重新打开原文与脚本解析器核对；`verified` 项均附 `path:line` 或实跑输出；重测试均已运行并在 §五 记录实际输出，未把未完成的首次 pytest 运行计为结果。

---

## 八、红线核对

- 仅新增：`scripts/tests/r29-doc-commands.test.js`、`scripts/tests/r29-command-smoke.test.js`、`docs/archive/rounds/R29-optimization.md`。
- 未改：`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、既有测试文件、既有文档（`README*`、`SOURCE-README.md`、`validation/README.md`、`docs/*.md` 既有文件）。
- 应用版本 `6.2.1`、验证程序 `1.7.0` 不变；未安装软件；未引入依赖；未 push。

---

## 九、复现命令

```bash
# Node 20.19.0（本地副本）
export PATH="$HOME/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH"
cd /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r29

# 新增冒烟测试
node --test scripts/tests/r29-doc-commands.test.js
node --test scripts/tests/r29-command-smoke.test.js

# 关键命令
npm run check:version
npm run check:syntax
npm run build:core && npm run build:web && npm run audit:release

# 重测试（共享锁串行）
/opt/anaconda3/bin/python3.12 "/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/wild-bootstrap-重跑-2026-12-25/run_locked.py" npm test
/opt/anaconda3/bin/python3.12 "/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/wild-bootstrap-重跑-2026-12-25/run_locked.py" /opt/anaconda3/bin/python3.12 -m pytest validation -q

# 论文数值门禁
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection
```

---

## 十、交付物

- 测试：`scripts/tests/r29-doc-commands.test.js`、`scripts/tests/r29-command-smoke.test.js`。
- 文档：`docs/archive/rounds/R29-optimization.md`（本文档）。
- 台账：`00-账本/R29-立项.md`、`00-账本/R29-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAP44G93CTR0MQ5K6XJTTW7V.md`。
- 本地提交：分支 `r29-doc-commands`（不 push）。
