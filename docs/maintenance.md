# Maintenance, versioning, and data updates / 维护、版本与数据更新

## 中文

### 版本策略

Ecolab 分开维护三个版本面：

- 应用与发布 `6.2.4`：UI、发布线、文档、部署或整体产品契约变化时升级。
- 科学核心引擎 `2.0.0`，教学模型 `1.0.0`：模型实现、单位、状态、协议或数值语义变化时分别升级。
- 分析引擎 `2.2.0`：拟合、指标、评价、不确定性或敏感性算法契约变化时升级；当前 implementation 为 `ecolab-research-analysis-v2`，稳定 ID 仍是 `ecolab.stage4.analysis`。

根 `package.json` 是应用版本的唯一权威来源。`src/app/version.js` 是浏览器可导入的镜像，必须由 `npm run check:version` 与根版本一致。`build-core.js` 直接读取根 package 版本，不保留第二份发布版本常量。

发布应用版本时：

1. 更新根 `package.json`；
2. 同步 `src/app/version.js`；
3. 新建对应版本示例文件名与固定复现元数据，不能覆盖已发布历史工件；
4. 运行 `npm run check:version`、目标测试、构建和发布审计；
5. 只有科学语义变化时才升级科学核心或分析引擎，并同步 schema、测试和方法文档。

### 数据更新流程

1. 在 `data/registry/` 记录来源、许可证、条件、用途与版本。
2. 保存原始来源校验和；只有许可证允许时才保留可再分发原始文件。
3. 使用获取/提取脚本产生规范 JSON/CSV，不手工修饰源测量值。
4. 运行 `npm run audit:data` 验证注册表、哈希、计数和准入规则。公开克隆缺原始 XLSX 时，脚本会明确报告 `BLOCKED (not applicable in this public checkout)` 并退出 0（注册表、派生产物、清单与计数仍全部校验，原始工作簿的字节数/MD5/SHA-256 标为未校验）；要跑完整审计先运行 `npm run data:acquire:figshare`，需要把缺载荷当作失败时加 `--require-source`。
5. 更新数据卡和 `docs/data-candidate-review.md`，明确转换、排除和证据资格。
6. 若数据或结果影响作品集案例，重新运行 `npm run example:research`，检查 L3/L4、基线和警告是否仍准确。
7. 运行 `npm run audit:release`，确认发布产物不含 `data/raw/`、`.xlsx` 或测试目录。

新增数据集不能因为“可下载”就默认允许再分发；未知条件不能继承内置数据默认值。任何 OD 数据都必须保留 OD 语义，除非存在独立验证的转换证据。已查看的留出曲线不能因修改算法或版本号重新成为 untouched test；当前仅开发比较，原始文件的 `validation` 角色保留用于溯源。

### 回放与统计维护

- `schemas/analysis-run.schema.json` 接受明确的 v1/v2 版本和 implementation 配对；接受查看不代表能运行。完整输入与精确内置版本匹配才允许显式复算，不自动升级旧算法。
- 研究包是数据自包含、软件依赖显式的 JSON，不是独立可执行文件；复算同时比较科学投影与完整 manifest，不能只检查重新计算的哈希。
- 更新默认参数、预算、RNG 或统计语义后，运行示例生成和真实回放审计；保留负面结果、非收敛、非识别及精度警告，测试不能断言偏好的获胜模型。
- Morris 全范围与 Sobol 独立三角工程范围不可混淆，轨迹 bootstrap 联合样本不可拆成独立参数边际。
- 不通过提高预算上限掩盖资源风险；导入大小、嵌套深度、节点数及计算预算都需对应拒绝测试。
- 存储结构未变，仍是 IndexedDB v2；恢复结果核对 id/revision/contentHash。初始化内存降级是易失模式；运行时配额失败应提示导出/清理，不自动丢弃数据或换库。

### 维护节奏

- 依赖：项目当前无第三方运行时依赖；提高 Node 最低版本前先验证 CI/本地环境。
- 测试：本地快速反馈用 `npm run test:fast` / `npm run test:python:fast`；发布与 CI 用完整集 `npm test` / `npm run test:python:full`（或串行 `pytest validation -q`）；入口、排除范围与预期耗时见 [测试入口](./test-suites.md)。
- 文档：每个概念只保留一个主页面，其他页面链接引用。
- 蓝图：只记录长期决策、边界和阶段状态，不复制用户指南。
- 预算：产物字节预算变化必须有测量与理由，不能用提高上限掩盖意外膨胀。
- 发布：不依赖 Git 状态或标签；release manifest 根据实际产物内容生成。

## English

Ecolab versions the application release, scientific core, and analysis engine separately. The root `package.json` is the sole authority for the application version. `src/app/version.js` is the browser-importable mirror checked by `npm run check:version`, while `build-core.js` reads the root package directly.

Scientific core `2.0.0` and teaching model `1.0.0` remain unchanged. Application `6.2.4` includes analysis `2.2.0` (`ecolab-research-analysis-v2`), retaining stable engine ID `ecolab.stage4.analysis`. Preserve historical artifacts, pin replay dependencies exactly, and compare the complete recomputed manifest as well as scientific output. Previously inspected holdouts remain development data; higher budgets and passing software tests do not establish scientific validation.

`data/raw/` stays out of the published build, but `data/raw/figshare-bw25113-growth-v1/acquisition.json` is tracked on purpose: `npm run audit:data` requires it, and the XLSX payloads next to it are optional local downloads. Without the workbooks the audit prints `Data audit BLOCKED (not applicable in this public checkout)` with the missing paths and exits 0 after verifying the registries, derived artifacts, manifests and counts; it never reports a silent pass. Run `npm run data:acquire:figshare` for the full raw-byte audit, or pass `--require-source` to make missing workbooks fail. Never commit the workbooks; keep the manifest.

For data updates: register provenance, license, conditions, intended use, and version; retain source checksums; use deterministic acquisition/extraction scripts; run `npm run audit:data`; update the data card and candidate review; regenerate the portfolio artifact when results may change; and run the release audit to exclude raw workbooks and tests. Download availability does not imply redistribution permission, unknown conditions must remain unknown, and OD measurements must retain OD semantics unless an independently validated conversion exists.

For local feedback use `npm run test:fast` / `npm run test:python:fast`; releases and CI use the full suites `npm test` / `npm run test:python:full` (or serial `pytest validation -q`). See [test suites](./test-suites.md) for entries, exclusions and expected durations.

## 覆盖率门禁 / Coverage ratchet / カバレッジゲート

### 中文

**证据规则（先于本节其余内容生效）**：任何关于耗时、收敛、超时的结论，必须同时附上 **运行编号**、**退出状态**，并注明 **进程是否被人为终止**。缺任一项的结论按未证实处理，不得写进文档，也不得据此调整并发、超时或测试结构。被 `kill`/`Ctrl-C`/任务管理器结束的运行，**不构成**关于收敛或耗时的证据——本轮曾因此得出"本地整套跑不完"的错误结论，后由一次自然结束的运行（650 项、8 分 00 秒、0 cancelled）推翻，该结论已撤回。推测的原因可以写，但必须与观测分开，且标注为推测。

`npm run test:coverage:lcov` 同时产出文本表与 `coverage.lcov`（Node 20.19.0 实测支持 `--test-reporter=lcov`，因此门禁解析 lcov，不解析文本表）。`npm run coverage:gate` 执行 `scripts/coverage-gate.js`，零依赖。

> 当前口径（2026-12-25，`origin/r11-tests` @ `b62f1bf`）：`data/derived/coverage-baseline.json` 的 `expectedTests` 为 **1061**；Node **1061 tests / 1059 pass + 2 skipped**、pytest **420 passed**、JS **226** 文件（R11/R13 已合并）。R11/R13 合并前 main CI run `51646160910`（2026-12-24，`1221907`）为 **981 tests / 979 pass / 2 skipped**，保留为历史快照。下文 736 / 742 / 954 / 960 / 965 / 967 / 972 均为 2026-12-10 历史记录。

**规则（2026-12-10 起以命中分支数为判据）**：① 每个受跟踪目录的 `branchesHit` 不得低于基线；② 每个生产文件的 `branchesHit` 不得低于基线；③ 被加载的文件不得为 0% 行覆盖；④ 从未被加载的生产文件清单不得增长。**分支百分比与 `branchesFound` 只作信息输出，不触发失败**——同一提交 5 次运行里命中数恒定而分母可动 14 个槽位（见[代码覆盖率报告](./coverage-report.md)的根因一节），百分比阈值会对着提交没有造成的算术开火。旧的下限（`baseline − 抖动 0.2pp − 余量 0.5pp`）仍然计算、仍然打印，但只作为 `informational`，用来显示"旧规则会在这里触发而新规则不会"。基线只由 `--update` 显式写入。**合法删除的出口**：`--allow-loss=<n> --reason "<文本>"`，必须有整数上限和理由，超限即失败且不写基线，接受后把上限与理由记进基线的 `lossAllowances`；它不能与 `--update` 同跑，也拒绝用未完成运行重记。门禁的 `overall` 只覆盖受跟踪目录，**不等于** runner 的 `all files` 行（后者还含 `bin/` 与 `scripts/` 根下的文件），两者不可互换引用。另有 `directory-missing` 规则：某个目录在报告中整体消失即失败，避免最弱的目录无声退场。

**第五条规则（因实测而加）**：门禁读 runner 的 `# tests` / `# fail`，与基线的 `expectedTests` 比对；不匹配或有失败时只报 `suite-incomplete`，**跳过全部下限比较**。原因是插桩下 `kill-workflow.test.js` 与 `research-replay.test.js` 会在 600 秒预算上掷硬币：并发 8 的 14 次运行里有 5 次丢文件，行覆盖从 90.08 掉到 86.55，最坏 54.33。那是测试没跑完，不是回归。**同一条规则也覆盖 `cancelled > 0` 的运行**：只要有文件被取消或超时，就只报 `infrastructure-failure`，不比较任何下限——基础设施失败不是覆盖率下降。

**并发度已按实测改为 2（2026-12-09，提交 `de7926d`）**：扫描 run `48309186769` 在 {2,4} 各跑 3 次，并发 4 是 2/3 绿（第 3 次丢 2 个文件），并发 2 是 3/3 绿；随后并发 2 连续 5 次验收（`48312165343`、`48312183861`、`48312203081`、`48312220221`、`48312240068`）全部 725 项、`fail=0`、`cancelled=0`，最慢一次 job 墙钟 14m05s。因此 `.github/workflows/coverage.yml` 的默认值改为 2。**时长按观测记录，不设硬上限**：并发 2 下最近 10 次完整运行的 job 墙钟是 9m47s–14m49s，**中位数 10m53s，最大值 14m49s**（`48312220221` 10m34s、`48312240068` 10m25s、`48340122764` 14m49s、`48343450575` 10m54s、`48345939678` 14m03s、`48432259881` 10m56s、`48432269685` 9m47s、`48432279779` 9m52s、`48432288832` 10m53s、`48440986678` 13m59s）。这 10 次没有一次越过 15 分钟，但更早的扫描运行 `48309186769` 的 `experiment (2, 1)` 是 **15m02s（902 秒）**，越线 2 秒。**所以 15 分钟不是硬上限，只是一个被观测到的值**：工作流里没有对 job 时长设任何超时门，它也不是任何决定的依据。**不采用付费的更大 runner**——为 2 秒越线付钱不划算，而且那会把一个观测问题变成采购问题。**本地 `package.json` 仍是 8，不改**：本地与 CI 是两套口径，引用时必须写明哪一套。**不拆** `kill-workflow.test.js` / `research-replay.test.js`——协议规定所有并发设置都失败才拆，而并发 2 已 8/8 全绿。全部数据（含 `nproc`、每 run 的退出状态、cancelled、超时文件、覆盖率）在 [代码覆盖率报告](./coverage-report.md) 的"并发度实验"一节。

**并发 4 比并发 2 更不稳定，原因未查明，列为未决项**：扫描 run `48309186769` 里并发 4 是 **2/3 绿**（第 3 次丢 2 个文件、`cancelled=2`），并发 2 是 **3/3 绿**。样本是 3 次对 3 次，**不足以断定并发 4 更差**，只能说在唯一一次对照里它更差。推测（未验证）：4 核 runner 上并发 4 让插桩开销与 GC 争抢同一批核，把单个文件推过 600 秒预算。这条留在未决清单里，**不作为"并发 4 不可用"的依据**；将来若要提并发，先补 ≥10 次对照再下结论。

**`--no-flush-bytecode` 不采纳（A2，2026-12-10）**：它是 V8 旗标，不能进 `NODE_OPTIONS`（实测 `node: --no-flush-bytecode is not allowed in NODE_OPTIONS`，退出码 9），只能作为 node 命令行参数；已用探针验证 `node --test` 会把它传给子进程。带旗标的两次本机运行里，一次完整（484.8 s，退出 0）、一次因 `research-replay.test.js` 撞 600 秒预算而不完整（611.4 s，退出 1）。完整那次与无旗标对照相比，`BRF` 仍有 4 个文件不同（合计 +10）而 `BRH` 恒定——**旗标没有冻结分母**，代价却是墙钟 +30%。**预注册的 5/5 逐字节判据未完成**（只跑了 2 次，其中 1 次不完整），因此既不能写"5 次都不同"也不能写"5/5 相同"。另有一处前提更正：对照组与这两次运行**不在同一棵树上**（`scripts/tests/unloaded-files.test.js` 在对照组是 96 行、提交后是 100 行），所以"旗标是否改变分母"没有干净的同提交对照。实测数据与逐文件表见[代码覆盖率报告](./coverage-report.md)的 A2 附录。

`--report-only` 是当前状态：记录失败但不让构建失败；缺基线时也不红，而是打印醒目提示。**连续 10 次完整 CI 运行、0 次 `branches-hit-loss` 后才转阻塞**（新规则；旧百分比规则下 8/10 已封存），转正时在本节记录日期与 run 编号。目前全部带基线的运行记录如下（`suite-incomplete` / `infrastructure-failure` 不算误报，因为它们是真实的"没跑完"）：

| run | 提交 | 并发 | 结果 | 说明 |
| --- | --- | ---: | --- | --- |
| `48285201567` | `b241711` | 8 | 未评估 | 尚无基线，门禁打印提示 |
| `48287001283` | `d0a0638` | 8 | OK | 首次带基线评估，零失败 |
| `48288335354` | `59cdfd9` | 8 | `suite-incomplete` | 708 < 720，2 个文件超时；下限未比较 |
| `48290363570` | `85a6648` | 8 | OK | 零失败 |
| `48291687950` | `a8b7a57` | 8 | `suite-incomplete` | 713 < 720，1 个文件超时 |
| `48292606019` | `cc550d1` | 8 | OK | 零失败 |
| `48292637315` | `a9f4a3a` | 8 | `suite-incomplete` | 708 < 720，3 个文件超时 |
| `48309089748` | `f378306` | 8 | OK | 零失败 |
| `48312154731` | `de7926d` | 8 | OK | 零失败（并发 8 的最后一次） |
| `48312165343` | `de7926d` | 2 | OK | 零失败 |
| `48312183861` | `de7926d` | 2 | OK | 零失败 |
| `48312203081` | `de7926d` | 2 | OK | 零失败 |
| `48312220221` | `de7926d` | 2 | OK | 零失败 |
| `48312240068` | `de7926d` | 2 | **误报** | `directory-branch-floor`：`src/app/research` 80.04 < 80.15；同一提交的另外 4 次是 80.44–80.85 |
| `48340122764` | `aa8167c` | 2 | OK | 默认值改为 2 之后的第一次 push，零失败 |
| `48343450575` | `3966995` | 2 | OK | 零失败 |
| `48345939678` | `720a163` | 2 | OK | 零失败 |
| `48432259881` | `720a163` | 2 | OK | 零失败 |
| `48432269685` | `720a163` | 2 | OK | 零失败 |
| `48432279779` | `720a163` | 2 | OK | 零失败 |
| `48432288832` | `720a163` | 2 | OK | 零失败 |
| `48440986678` | `7dce1f7` | 2 | OK | 零失败；首次按 736 项评估（`expectedTests` 已同步），无 `tests-exceed-expected` 警告 |

因此**旧规则的连续 5 次计数在 `48312240068` 处归零**：那是一次真实的误报（同一提交、同一并发、725 项全过、0 cancelled）。此后旧规则下 **8 次连续运行（`48340122764` … `48440986678`）全部 OK、0 误报**，逐次核对过门禁输出，记为 **8 / 10（旧规则，已封存）**。

**2026-12-10 起判据换成命中分支数，计数按新规则从 0 重新开始**：需要**连续 10 次完整运行、0 次 `branches-hit-loss`**。旧规则的 8/10 保留在案但不延续，两套判据的数字不能相加。当前状态（2026-12-25，R11/R13 合并前记录）：2026-12-11 run `48691212476` gate OK（977 tests）；2026-12-20 起 5 次 completed run 带 1 个 `new-unloaded-file` failure，2026-12-24 起 3 次带 2 个（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`），因此尚未达到连续 10 次 0 failure，门禁**仍然是 report-only**。

基线由 `48285201567` 的 lcov 记录并提交。**已知缺口已补齐**：基线里的 `expectedTests` 原为 720、套件当时 725，门禁只做"不少于"的单边比较，发现不了"从 725 掉到 721"。现在 `--update-tests` 把测试数与覆盖率彻底分开——它只改 `expectedTests`，拒绝与 `--update` 同一次运行、拒绝记录未完成运行的项数；基线已按此上调到 **736**（当时；此后随测试增加依次上调到 742、965，当前 main @ 1221907 为 **977**；R11 已合并，`expectedTests` 已对齐到 **1061**（`docs/archive/rounds/R11-optimization.md`））。单边性仍然存在，但不再沉默：套件比基线大时门禁报 `tests-exceed-expected` 警告，并说明最多能丢多少项而看不见。补齐用的是 `--update-tests`，**不是** `--update`，所以上面的误报判据与所有下限一个字都没动。

单文件抖动可达 5.98pp（`scripts/lib/release-utils.js`），已决定不改；聚合抖动实测 0.11pp。并发 2 的 5 次同提交运行显示 `src/app/research` 的**目录**分支极差 0.81pp，超过 0.2 + 0.5 的容差——但**这不再造成误报**：改用命中数后，13 次历史运行回放为 0 误报，而那 0.81pp 全部来自分母（命中恒为 1123）。逐目录容差表仍留在[代码覆盖率报告](./coverage-report.md)里作为数据，**没有采用**，也没有据此改任何阈值。

慢测试治理：① 固定并发度已完成，且已按实测定为 CI 2；② `release.test.js` 的逐例 `t.test` **已经存在**，早先文档的"待办"是过时描述；③ 拆 `kill-workflow.test.js` 与 `research-replay.test.js` **不做**——并发 2 下 8 次运行没有一次丢文件，拆文件的前提（所有并发设置都失败）不成立。若将来加测试或改并发后重新出现 600 秒超时，先给出共享夹具抽取方案再动手，不要直接拆：拆文件会改变 lcov 的记录集合，顺序必须是"记基线 → 拆 → 重记基线"，不能一次提交同时改两件事。

### English

**Evidence rule (takes precedence over the rest of this section):** any conclusion about duration, convergence or timeouts must carry the **run id**, the **exit status**, and an explicit note on whether the process was **terminated by hand**. A conclusion missing any of the three counts as unproven: do not write it down and do not change concurrency, timeouts or test structure because of it. A run that was killed, interrupted or stopped from a task manager is **not** evidence about convergence or duration — this round produced exactly that mistake ("a local full-suite run never finishes"), later overturned by a run that ended on its own (650 tests, 8m00s, 0 cancelled); that claim has been retracted. A guessed cause may be written, but it must be kept apart from the observation and labelled as a guess.

`npm run test:coverage:lcov` emits both the text table and `coverage.lcov`; Node 20.19.0 supports `--test-reporter=lcov` (verified, not assumed), so the gate parses lcov rather than the human-readable table. `npm run coverage:gate` runs `scripts/coverage-gate.js` with zero dependencies.

**Rules (branch *hits*, not percentages, since 2026-12-10):** ① every tracked directory's `branchesHit` must not fall below the baseline; ② every production file's `branchesHit` must not fall below the baseline; ③ a loaded file must not report 0% line coverage; ④ the never-loaded production file set must not grow. **Branch percentages and `branchesFound` are reported, never enforced** — five runs of one commit keep hits fixed while the denominator moves by up to 14 slots (see the root-cause section of the [code coverage report](./coverage-report.md)), so a percentage threshold fires on arithmetic the commit did not cause. The old floors (`baseline − jitter 0.2pp − margin 0.5pp`) are still computed and still printed, but as `informational`, so a reader can see that the old rule would have fired where the new one does not. The baseline is only rewritten by an explicit `--update`. **The exit for a legitimate deletion** is `--allow-loss=<n> --reason "<text>"`: a whole-number ceiling and a reason are both required, exceeding the ceiling fails without touching the baseline, and an accepted loss records its ceiling, reason and per-file losses in the baseline's `lossAllowances`. It refuses to run alongside `--update` and refuses to re-record from an incomplete run. The gate's `overall` covers the tracked directories only and is **not** the runner's `all files` line, which also counts `bin/` and the files directly under `scripts/`; never quote one as the other. A `directory-missing` rule also fails the build when a directory disappears from the report entirely, so the weakest directory cannot exit silently.

**A fifth rule, added because of measurement:** the gate reads the runner's `# tests` / `# fail` and compares them with `expectedTests` in the baseline. On a mismatch or any failure it reports `suite-incomplete` only and **skips every floor comparison**. Under instrumentation `kill-workflow.test.js` and `research-replay.test.js` are a coin flip against the 600 s budget: five of fourteen runs at concurrency 8 lost files, and a failed run drops line coverage from 90.08 to 86.55, worst case 54.33. That is an unfinished run, not a regression. **The same rule covers `cancelled > 0`**: if any file was cancelled or timed out the gate reports `infrastructure-failure` and compares no floors at all — an infrastructure failure is not a coverage drop.

**CI concurrency is now 2, measured rather than chosen (2026-12-09, commit `de7926d`):** sweep run `48309186769` ran {2,4} three times each; 4 went green 2/3 (the third lost two files), 2 went green 3/3. Five consecutive runs at 2 (`48312165343`, `48312183861`, `48312203081`, `48312220221`, `48312240068`) then finished 725 tests with `fail=0` and `cancelled=0`, slowest job 14m05s wall clock, and the first push run after the change (`48340122764`) was green as well. `.github/workflows/coverage.yml` therefore defaults to 2. **Duration is recorded as an observation, not enforced as a ceiling:** the last ten complete runs at concurrency 2 took 9m47s–14m49s of job wall clock, **median 10m53s, maximum 14m49s** (`48312220221` 10m34s, `48312240068` 10m25s, `48340122764` 14m49s, `48343450575` 10m54s, `48345939678` 14m03s, `48432259881` 10m56s, `48432269685` 9m47s, `48432279779` 9m52s, `48432288832` 10m53s, `48440986678` 13m59s). None of those ten crossed 15 minutes, but the earlier sweep run `48309186769`, job `experiment (2, 1)`, took **15m02s (902 s)** — two seconds over. **Fifteen minutes is therefore not a hard ceiling, only a value that was observed**: the workflow puts no timeout gate on job duration, and no decision depends on it. **A paid larger runner is not on the table** — paying to recover two seconds is a bad trade, and it would turn an observation into a procurement question. **Local `package.json` stays at 8 and is not changed**: local and CI are two separate calibers and a number must always say which one it came from. `kill-workflow.test.js` and `research-replay.test.js` are **not** split — the protocol only splits when every concurrency setting fails, and 2 was green 8 times out of 8. All measurements (per-run `nproc`, exit status, cancelled count, timed-out files, coverage) are in the concurrency section of the [code coverage report](./coverage-report.md).

**Concurrency 4 was less stable than concurrency 2, cause not identified, listed as open:** in sweep run `48309186769`, concurrency 4 went green **2/3** (the third run lost two files, `cancelled=2`) while concurrency 2 went green **3/3**. That is three runs against three runs, **far too few to conclude that 4 is worse**; all it supports is that 4 was worse in the one comparison that exists. Guess (unverified): on a 4-core runner, concurrency 4 makes instrumentation overhead and GC contend for the same cores and pushes one file past the 600 s budget. The item stays on the open list and is **not** grounds for "concurrency 4 is unusable"; anyone who wants to raise concurrency should first collect ≥10 paired runs.

**`--no-flush-bytecode` is not adopted (A2, 2026-12-10):** it is a V8 flag and cannot go into `NODE_OPTIONS` (measured: `node: --no-flush-bytecode is not allowed in NODE_OPTIONS`, exit 9); it only works as a node command-line argument, and a probe confirmed `node --test` passes it to child processes. Of the two flagged local runs, one completed (484.8 s, exit 0) and one was incomplete because `research-replay.test.js` hit the 600 s budget (611.4 s, exit 1). The complete one still differs from the unflagged control in four files' `BRF` (total +10) with `BRH` constant — **the flag does not freeze the denominator**, and the price is +30% wall clock. **The pre-registered 5/5 byte-identical criterion was not completed** (two runs, one of them incomplete), so this must be written neither as "all five differed" nor as "5/5 identical". One premise is also corrected: the control run and these two runs are **not on the same tree** (`scripts/tests/unloaded-files.test.js` was 96 lines in the control and 100 after the commit), so there is no clean same-commit comparison of whether the flag moves the denominator. Measurements and the per-file table are in the A2 appendix of the [code coverage report](./coverage-report.md).

The gate is report-only today: it records failures without failing the build, and a missing baseline is loud but not red. Promotion needs **ten consecutive complete CI runs with no `branches-hit-loss`** (the new rule; the old percentage-rule 8 / 10 is sealed), recorded here with the date and run IDs. The five-run count **was reset to zero by `48312240068`**, a genuine false positive under the old percentage rule (`directory-branch-floor` for `src/app/research`, 80.04 against a floor of 80.15, on the same commit where four other runs measured 80.44–80.85). The old rule then ran **eight consecutive clean runs (`48340122764` … `48440986678`)**, each gate output checked by hand, recorded as **8 / 10 under the old rule and sealed**. **Since 2026-12-10 the metric is branch hits and the count restarts from zero**: ten consecutive complete runs with no `branches-hit-loss`. The old 8 / 10 stays on the record but is not continued, and the two counts are never added together. Current status (2026-12-25, before R11/R13 merges): run `48691212476` (2026-12-11) was gate OK (977 tests); from 2026-12-20, five completed runs carried one `new-unloaded-file` failure, and from 2026-12-24 three carried two (`scripts/check-syntax.js`, `src/app/research/two-stage-ui.js`), so ten consecutive clean runs have not yet been reached and the gate is **still report-only**. The baseline was recorded from run `48285201567` and re-recorded on 2026-12-10 with `branchesHit` per directory (schema 1.1.0). **The expectedTests gap is closed:** `--update-tests` separates the test count from coverage entirely — it rewrites only `expectedTests`, refuses to run in the same invocation as `--update`, and refuses to record the count of an incomplete run — and the baseline now records **742** (at the time; the current main @ 1221907 baseline records **977**, and R11 is merged with `expectedTests` aligned to **1061** (`docs/archive/rounds/R11-optimization.md`)). A suite larger than the baseline raises a `tests-exceed-expected` warning that names how many tests could be lost unseen.

Per-file jitter reaches 5.98pp (`scripts/lib/release-utils.js`) and is deliberately left alone; measured aggregate jitter is 0.11pp. Five same-commit runs at concurrency 2 put `src/app/research`'s **directory** branch reading 0.81pp apart, beyond the 0.2 + 0.5 tolerance — but **that no longer produces a false positive**: with hits as the metric, replaying 13 historical runs gives zero false positives, and all of the 0.81pp comes from the denominator (hits stayed at 1123). The per-directory tolerance table stays in the [code coverage report](./coverage-report.md) as data; it was **not adopted**, and no threshold was changed on the strength of it.

Slow-test governance: ① fixed concurrency is done, and CI is now 2 by measurement; ② `release.test.js` already uses one `t.test` per mutation, so the earlier "pending" note was stale; ③ splitting `kill-workflow.test.js` and `research-replay.test.js` is **not** happening — no run at concurrency 2 lost a file, so the precondition for splitting (every concurrency setting failing) does not hold. If a future test or a future concurrency change brings the 600 s timeout back, present a shared-fixture extraction plan before touching the files: splitting changes the lcov record set, so the order must be record baseline → split → re-record, never both in one commit.

### 日本語

**証拠の規則（本節の他の記述より優先）**：所要時間・収束・タイムアウトに関する結論には、必ず **run 番号**、**終了ステータス**、そして **プロセスが人為的に終了されたかどうか** を添えてください。いずれかが欠けた結論は未証明として扱い、文書に書かず、並列度・タイムアウト・テスト構造の変更の根拠にもしないでください。`kill`・`Ctrl-C`・タスクマネージャで終了させた実行は、収束や所要時間の**証拠になりません**。今期はまさにその誤り（「ローカルの全体実行は終わらない」）を生み、後にある自然終了した実行（650 件・8 分 00 秒・cancelled 0）によって覆され、当該記述は撤回済みです。推測した原因は書いてかまいませんが、観測と分離し、推測であると明記してください。

`npm run test:coverage:lcov` はテキスト表と `coverage.lcov` の両方を出力します。Node 20.19.0 が `--test-reporter=lcov` に対応していることを実測で確認済みのため、ゲートは人が読む表ではなく lcov を解析します。`npm run coverage:gate` が `scripts/coverage-gate.js` を実行し、依存はありません。

**規則（2026-12-10 以降は「命中した分岐数」が判定基準）**：① 追跡対象ディレクトリの `branchesHit` がベースラインを下回らないこと、② 本番ファイルごとの `branchesHit` がベースラインを下回らないこと、③ 読み込まれたファイルが 0% 行カバレッジであってはならないこと、④ 一度も読み込まれていない本番ファイルの集合が増えないこと。**分岐の百分比と `branchesFound` は情報出力のみで、失敗の原因にしません**——同一コミットの 5 回の実行では命中数が一定のまま分母が最大 14 スロット動くため（[コードカバレッジ報告](./coverage-report.md)の原因究明の節を参照）、百分比のしきい値はコミットが起こしていない算術に対して発火します。旧来の下限（`baseline − 揺らぎ 0.2pp − 余裕 0.5pp`）は計算も表示も続けますが、`informational` としてのみ扱い、「旧規則なら発火したが新規則では発火しない」ことを読めるようにします。ベースラインは明示的な `--update` でのみ書き換えます。**正当な削除の出口**は `--allow-loss=<n> --reason "<テキスト>"` です。整数の上限と理由の両方が必須で、上限を超えればベースラインを書かずに失敗し、受け入れた場合は上限・理由・ファイル別の損失をベースラインの `lossAllowances` に記録します。`--update` との同時実行は拒否し、未完了の実行からの再記録も拒否します。ゲートの `overall` は追跡対象ディレクトリのみで、runner の `all files` 行（`bin/` と `scripts/` 直下も含む）とは**異なり**、相互に引用できません。また `directory-missing` 規則により、あるディレクトリがレポートから完全に消えた場合も失敗します。

**五つ目の規則（実測により追加）**：ゲートは runner の `# tests` / `# fail` を読み、ベースラインの `expectedTests` と比較します。不一致または失敗がある場合は `suite-incomplete` のみを報告し、**すべての下限比較を飛ばします**。計測付きでは `kill-workflow.test.js` と `research-replay.test.js` が 600 秒の予算に対してコイントスになります。並列 8 の 14 回のうち 5 回でファイルが落ち、失敗時は行カバレッジが 90.08 から 86.55、最悪 54.33 まで落ちます。これは回帰ではなく、テストが終わっていない状態です。**同じ規則は `cancelled > 0` にも適用されます**：キャンセルまたはタイムアウトしたファイルが一つでもあれば `infrastructure-failure` のみを報告し、下限は一切比較しません。インフラ障害はカバレッジ低下ではありません。

**CI の並列度は実測により 2 に変更しました（2026-12-09、コミット `de7926d`）**：スキャン run `48309186769` は {2,4} を各 3 回実行し、4 は 2/3 成功（3 回目で 2 ファイル喪失）、2 は 3/3 成功でした。続いて 2 で 5 回連続の受け入れ（`48312165343`、`48312183861`、`48312203081`、`48312220221`、`48312240068`）がすべて 725 件・`fail=0`・`cancelled=0`、最も遅い job で 14m05s でした。変更後の最初の push 実行（`48340122764`）も成功しています。したがって `.github/workflows/coverage.yml` の既定値を 2 にしました。**所要時間は観測として記録し、厳格な上限としては扱いません**：並列 2 での直近 10 回の完全実行は job で 9m47s–14m49s、**中央値 10m53s、最大 14m49s** でした（`48312220221` 10m34s、`48312240068` 10m25s、`48340122764` 14m49s、`48343450575` 10m54s、`48345939678` 14m03s、`48432259881` 10m56s、`48432269685` 9m47s、`48432279779` 9m52s、`48432288832` 10m53s、`48440986678` 13m59s）。この 10 回はいずれも 15 分を超えていませんが、それ以前のスキャン run `48309186769` の `experiment (2, 1)` は **15m02s（902 秒）** で 2 秒超えています。**つまり 15 分は厳格な上限ではなく、観測された一つの値です**：ワークフローに job 時間のタイムアウト制限はなく、判断の根拠にもしていません。**有料のより大きな runner は採用しません**——2 秒のために費用を払うのは割に合わず、観測の問題を調達の問題に変えてしまうためです。**ローカルの `package.json` は 8 のままで、変更しません**：ローカルと CI は別の口径であり、数値を引くときはどちらの口径かを必ず明記します。`kill-workflow.test.js` と `research-replay.test.js` の**分割は行いません**。プロトコルは「すべての並列度設定が失敗した場合のみ分割」であり、並列 2 は 8 回すべて成功しているためです。実測値（run ごとの `nproc`、終了ステータス、cancelled、タイムアウトしたファイル、カバレッジ）は[コードカバレッジ報告](./coverage-report.md)の並列度の節にあります。

**並列 4 は並列 2 より不安定でしたが、原因は特定できておらず、未決項目とします**：スキャン run `48309186769` では並列 4 が **2/3 成功**（3 回目で 2 ファイル喪失、`cancelled=2`）、並列 2 が **3/3 成功**でした。3 回対 3 回では**並列 4 が劣ると断定するには足りず**、唯一の比較で劣っていた、という以上のことは言えません。推測（未検証）：4 コアの runner では並列 4 により計測のオーバーヘッドと GC が同じコアを奪い合い、1 ファイルを 600 秒の予算超過に押しやる。この項目は未決リストに残し、**「並列 4 は使えない」の根拠にはしません**。将来並列度を上げる場合は、まず 10 回以上の対照実行を揃えてください。

**`--no-flush-bytecode` は採用しません（A2、2026-12-10）**：これは V8 のフラグであり `NODE_OPTIONS` には入れられません（実測：`node: --no-flush-bytecode is not allowed in NODE_OPTIONS`、終了コード 9）。node のコマンドライン引数としてのみ有効で、`node --test` が子プロセスに引き継ぐことはプローブで確認しました。フラグ付きのローカル 2 回の実行のうち、1 回は完了（484.8 秒、終了 0）、1 回は `research-replay.test.js` が 600 秒の予算に当たり不完全（611.4 秒、終了 1）でした。完了した回も、フラグなしの対照と比べて 4 ファイルの `BRF` が異なり（合計 +10）、`BRH` は一定でした——**フラグは分母を固定せず**、代償は wall clock +30% です。**事前登録した 5/5 バイト一致の判規は未完了**（2 回のみ、そのうち 1 回は不完全）なので、「5 回とも違った」とも「5/5 一致した」とも書いてはいけません。前提の訂正も一つあります：対照実行とこの 2 回は**同じツリーではありません**（`scripts/tests/unloaded-files.test.js` は対照で 96 行、コミット後は 100 行）。したがって「フラグが分母を動かすか」を示す同コミットの対照は存在しません。実測値とファイル別の表は[コードカバレッジ報告](./coverage-report.md)の A2 付録にあります。

現在は report-only です。失敗を記録しますがビルドは落としません。ベースラインが無い場合も赤くならず、目立つ形で警告します。転正には**`branches-hit-loss` なしの完全な CI 実行が連続 10 回**必要で（新規則。旧百分比規則の 8 / 10 は封存）、その日付と run 番号をここに記録します。5 回連続のカウントは run `48312240068` で**ゼロに戻りました**。旧来の百分比規則における実際の誤検知です（`src/app/research` の `directory-branch-floor`、80.04 対 下限 80.15。同じコミットの他の 4 回は 80.44–80.85）。その後、旧規則では **8 回連続（`48340122764` … `48440986678`）がすべて OK、誤検知ゼロ**で、いずれもゲート出力を個別に確認し、**旧規則の 8 / 10 として封存**しました。**2026-12-10 以降は判定基準が「命中した分岐数」になり、カウントはゼロから再開します**：`branches-hit-loss` なしの完全実行が連続 10 回です。旧規則の 8 / 10 は記録として残しますが継続せず、二つのカウントを合算してはいけません。現在の状態（2026-12-25、R11/R13 マージ前の記録）：2026-12-11 の run `48691212476` は gate OK（977 tests）。2026-12-20 以降の 5 回の completed run は `new-unloaded-file` failure を 1 件、2026-12-24 以降の 3 回は 2 件（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）伴っていたため、連続 10 回の 0 failure にはまだ達しておらず、ゲートは**引き続き report-only** です。ベースラインは run `48285201567` から記録し、2026-12-10 にディレクトリごとの `branchesHit` 付きで再記録しました（schema 1.1.0）。**既知の欠落は解消済み**：`--update-tests` がテスト数とカバレッジを完全に分離し、ベースラインは **742** を記録しています（当時。現在の main @ 1221907 のベースラインは **977**、R11 はマージ済みで `expectedTests` は **1061** に更新済み（`docs/archive/rounds/R11-optimization.md`））。スイートがベースラインより大きい場合は `tests-exceed-expected` 警告で、見えないまま失われ得る件数を明示します。

単一ファイルの揺らぎは 5.98pp（`scripts/lib/release-utils.js`）に達しますが、意図的にそのままにし、集合の揺らぎは実測 0.11pp です。並列 2 での同一コミット 5 回では `src/app/research` の**ディレクトリ**分岐が 0.81pp 動き、0.2 + 0.5 の許容を超えていますが、**これはもはや誤検知になりません**：命中数を基準にすると 13 回の過去実行の再現で誤検知はゼロで、その 0.81pp はすべて分母に由来します（命中は 1123 で一定）。ディレクトリ別の許容表は[コードカバレッジ報告](./coverage-report.md)にデータとして残していますが、**採用しておらず**、それを根拠にしきい値を変えてもいません。

遅いテストの治理：① 並列度の固定は完了し、CI は実測により 2 です。② `release.test.js` は既に改変ごとに `t.test` を持っており、以前の「未対応」は古い記述です。③ `kill-workflow.test.js` と `research-replay.test.js` の分割は**行いません**。並列 2 では 8 回ともファイルを失っておらず、分割の前提（すべての並列度設定が失敗）が成立しないためです。将来テストの追加や並列度の変更で 600 秒のタイムアウトが再発した場合は、まず共有フィクスチャ抽出の案を出してから着手してください。分割は lcov のレコード集合を変えるため、順序は「ベースライン記録 → 分割 → 再記録」であり、一度のコミットで両方を変えてはいけません。

## 真实数据准入任务（A5）/ Real-dataset admission job (A5)

### 中文

`src/tests/real-dataset.test.js` 的 7 个子测试在缺少三份原始 XLSX 时自己 `t.skip`，而 `data/raw/*` 被 `.gitignore` 排除、只放行 `acquisition.json`。结果是公开仓库里这条唯一"真实字节 → 入库产物"的回归**从不执行**，摘要行只写 `1 skipped`——与 `1 passed` 在界面上同样"绿"。

`.github/workflows/real-dataset.yml` 是它真正执行的地方。触发只有 `schedule`（每周一 03:17 UTC）与 `workflow_dispatch`，**不挂在 `push` / `pull_request` 上**：第三方下载的可用性不该决定 main 是不是绿的，所以这个 job 在结构上不可能挡住任何合并，也不需要额外的 report-only 开关。任务内固定 `--test-concurrency=2`，理由同上一节：4 核 runner 上并发 8 有 5/14 次丢文件，一个每周自己变红的任务只会教人忽略它。

| 步骤 | 作用 |
| --- | --- |
| `npm run data:acquire:figshare` | 取回三份工作簿，逐份校验字节数、MD5、SHA-256；任一不符即失败，因此上游静默替换文件会在这里暴露，而不是在下游数字里 |
| `npm run check:syntax` / `check:version` | 与本地 `npm run check` 的前两步一致 |
| `npm run audit:data -- --require-source` | 校验载荷与已入库派生产物的一致性；`--require-source` 让缺载荷直接失败（公开克隆直接运行 `npm run audit:data` 会明确报告 BLOCKED 并退出 0，不静默通过） |
| `node --test --test-timeout=600000 --test-concurrency=2` | 带载荷跑整套 |
| 单独再跑 `real-dataset.test.js` 并断言 `skipped=0`、`fail=0`、`pass≥7` | 这个 job 存在的理由：`1 skipped` 与 `7 passed` 在摘要里看起来一样 |

`ADMISSION pass=… skipped=… fail=… run_id=…` 一行写进 job summary，`suite.log` 与 `real-dataset.txt` 作为 artifact 上传，方便直接引用运行编号。

**本地实测（2026-12-10，本机 macOS arm64、`nproc=8`、Node v20.19.0、`unset NODE_OPTIONS`；全部进程自然结束）**：

| 命令 | 结果 | 耗时 |
| --- | --- | --- |
| `npm run data:acquire:figshare` | 3 个文件、合计 **4 467 219 字节**（769 714 + 1 004 441 + 2 693 064），字节数/MD5/SHA-256 全部校验通过，退出 0 | 4 s |
| `npm run audit:data` | 带载荷：`Data audit passed: 1 model, 1 parameter set, 14 sources, 7 dataset records, 6 drug records.`，退出 0；公开克隆无载荷：`Data audit BLOCKED (not applicable in this public checkout)`，列出 3 个缺失 XLSX，退出 0（`--require-source` 退出 1） | <1 s |
| `node --test src/tests/real-dataset.test.js` | **8 项 / 8 通过 / 0 跳过 / 0 失败**（1 个父测试 + 7 个子测试），退出 0 | 3.7 s |
| `node --test --test-timeout=600000 --test-concurrency=2`（带载荷整套） | **961 项 / 961 通过 / 0 跳过 / 0 失败**，退出 0 | 459.9 s |

对照：同一棵树、不带载荷时整套是 **954 项 / 953 通过 / 1 跳过**。所以载荷到位后的净变化就是那 7 个子测试从"被跳过"变成"真跑并通过"，**项数 954 → 961、`skipped` 1 → 0**，没有别的变化。

基线里的 `expectedTests` 是**不带载荷**的 954（公开 clone 与 CI 的常态；当时口径；当前 main @ 1221907 基线为 977，最新 CI 981 tests；R11/R13 合并后基线 1061、Node 1061 tests / 1059 pass + 2 skipped）。带载荷时套件是 961，大于基线，门禁只会报 `tests-exceed-expected` 警告、不会失败——这是单边比较的既有设计，不是缺口。**本轮之后两本台账分别是 960（不带载荷，2 跳过）与 967（带载荷，0 跳过）**，差仍是 7；未晋级，理由见 `docs/coverage-report.md` 第六节。**但要注意它意味着"带载荷跑覆盖率"与"不带载荷跑覆盖率"不是同一口径**，两个数字不能混引。

**已在 GitHub Actions 上实跑（2026-12-10）**，run `48486890133`。详见下一节。

#### A5 第一次真实 CI 运行（run `48486890133`）

| 项 | 值 |
| --- | --- |
| 触发方式 | `workflow_dispatch`，`--ref main` |
| 提交 | `a27f69f`（P0 提交，即本轮第一次推送的 HEAD） |
| 开始 / 结束（UTC） | `06:22:59` / `06:34:22` |
| 墙钟时长 | **11 分 23 秒** |
| runner | `nproc=4`、`mem_total_mb=15982`、`node v20.19.0`、`ubuntu-latest` |
| 结论 | **success**，11 个步骤全绿 |

| 步骤 | 起止（UTC） | 耗时 |
| --- | --- | ---: |
| Acquire the three workbooks（含三项校验） | 06:23:11 → 06:23:13 | **2 s** |
| Syntax and version checks | 06:23:13 → 06:23:15 | 2 s |
| Audit the payload and the derived artifacts | 06:23:15 → 06:23:16 | 1 s |
| **Full suite with the payload present** | 06:23:16 → 06:34:11 | **655 s** |
| The admission test must run, not skip | 06:34:11 → 06:34:17 | 6 s |

**admission 断言行**（作业摘要原文）：

```
ADMISSION pass=8 skipped=0 fail=0 run_id=48486890133
```

**这一步是本工作流存在的理由，它第一次给出了答案：`skipped=0`，`pass=8`。** 公开 clone 里那 7 个子测试（外加 1 个）现在有 CI 证据表明真的跑了。

CI 上全套测试计数：**962 tests / 962 pass / 0 fail / 0 skipped**。与本地 962 一致。

**三个此前"未观测"的问题，现在都有观测了**：

1. **下载端点在 runner 上可达**：acquisition 步骤 2 秒完成，三份文件字节数、MD5、SHA-256 全部校验通过。
2. **`nproc=4` 下并发 2 不丢文件**：655 s 内跑完 962 项，`fail 0`，无超时。之前 14 次 CI 里 8 并发有 5 次因 600 s 预算丢文件的记录，在并发 2 下没有重现。
3. **实际耗时**：全套 655 s，比本机 459.9 s 慢 42%，但仍远低于 `timeout-minutes: 40`。

**一个必须记住的口径差**：这次跑的是 `a27f69f`（P0），当时套件是 962 项。当前 HEAD 带载荷是 **967** 项（P2 加了 5 个 deposit-structure 测试）。**引用"CI 962 项全绿"时要说清它对应哪个提交**，不要把它当成当前 HEAD 的 CI 记录。

#### A5 第二次真实 CI 运行（run `48537319529`，T6）

| 项 | 值 |
| --- | --- |
| 触发方式 | `workflow_dispatch`，`--ref main` |
| 提交 | `e7371cb`（本轮最后一个提交） |
| 开始 / 结束（UTC） | `11:37:51` / `11:49:49` |
| 墙钟时长 | **11 分 58 秒** |
| runner | `nproc=4`、`mem_total_mb=15982`、`node v20.19.0`、`ubuntu-latest` |
| 结论 | **success**，11 个步骤全绿 |

| 步骤 | 耗时 |
| --- | ---: |
| Acquire the three workbooks（含三项校验） | **2 s** |
| Syntax and version checks | 1 s |
| Audit the payload and the derived artifacts | 1 s |
| **Full suite with the payload present** | **690 s** |
| The admission test must run, not skip | 7 s |

```
ADMISSION pass=8 skipped=0 fail=0 run_id=48537319529
```

CI 上全套计数：**972 tests / 972 pass / 0 fail / 0 skipped**。与本机带载荷的 972 一致。

**与第一次的差别**：套件从 962 增至 972（P2 的 5 个 deposit-structure 测试 + T4 的 5 个许可测试），全套耗时从 655 s 增至 690 s（+5.3%），仍远低于 `timeout-minutes: 40`。两次都 `skipped=0`，说明准入路径在 CI 上稳定可跑，不是一次侥幸。

**口径仍要记住**：972 是 `e7371cb` 带载荷的数；不带载荷是 **965**（963 pass + 2 skipped），覆盖率门禁记录的 `expectedTests` 是 965，因为 CI 的 coverage 作业不下载载荷。**两本账不能互相替换。**（T6 当时口径；当前 main @ 1221907 基线 `expectedTests` 977，最新 CI run `51646160910` 为 981 tests / 979 pass + 2 skipped；R11/R13 合并后基线 `expectedTests` 1061、Node 1061 tests / 1059 pass + 2 skipped。）

### English

The seven admission subtests in `src/tests/real-dataset.test.js` call `t.skip` when the three original XLSX workbooks are absent, and they are absent from every clone: `.gitignore` excludes `data/raw/*` and admits only `acquisition.json`. The one regression that pushes real bytes through the import pipeline therefore never runs in the public repository, and the summary line reads `1 skipped` — indistinguishable, at a glance, from `1 passed`.

`.github/workflows/real-dataset.yml` is where it runs. It is triggered by `schedule` (Mondays 03:17 UTC) and `workflow_dispatch` only, never by `push` or `pull_request`: a third-party download must not decide whether main is green, so the job cannot block a merge by construction and needs no report-only switch. It pins `--test-concurrency=2` for the reason recorded above — five of fourteen CI runs at 8 lost files to the 600 s budget on a 4-core runner, and a weekly job that goes red on its own teaches people to ignore it.

The steps are `data:acquire:figshare` (verifies byte count, MD5 and SHA-256 per file and fails on any mismatch, so a silent upstream replacement surfaces here), `check:syntax`, `check:version`, `audit:data -- --require-source` (the weekly job requires the raw workbooks; a public clone without them gets an explicit `BLOCKED` report and exit 0 from plain `audit:data`), the full suite, and then a separate run of `real-dataset.test.js` asserting `skipped=0`, `fail=0` and `pass>=7`. That last assertion is the job's reason to exist. `ADMISSION pass=… skipped=… fail=… run_id=…` goes to the job summary so the numbers can be quoted with their run id.

**Measured locally on 2026-12-10** (macOS arm64, `nproc=8`, Node v20.19.0, `NODE_OPTIONS` unset, every process ended on its own): acquisition stored three files totalling **4,467,219 bytes** (769,714 + 1,004,441 + 2,693,064) with all three checksums verified, in 4 s; `audit:data` passed (`1 model, 1 parameter set, 14 sources, 7 dataset records, 6 drug records`); `real-dataset.test.js` ran **8 tests, 8 pass, 0 skipped, 0 fail** in 3.7 s; the full suite at concurrency 2 with the payload ran **961 tests, 961 pass, 0 skipped, 0 fail** in 459.9 s. Without the payload the same tree runs **954 tests with 1 skipped**, so the net effect of the payload is exactly those seven subtests moving from skipped to passing — 954 → 961, `skipped` 1 → 0, nothing else.

`expectedTests` in the baseline is the **no-payload** 954, because that is the normal state of a public clone and of CI. After this round the two ledgers are **960 (no payload, 2 skipped)** and **967 (with payload, 0 skipped)**, still seven apart; nothing was promoted, for the reason given in docs/coverage-report.md section 6. With the payload the suite is above the baseline, so the gate emits a `tests-exceed-expected` warning rather than failing — the existing one-sided design, not a gap. It does mean a coverage run with the payload and one without are **two different calibers** and their numbers must not be quoted interchangeably. (These 954 / 960 / 967 figures are the 2026-12-10 record; the current main @ 1221907 baseline records **977**, and the latest CI run `51646160910` reports **981 tests / 979 pass / 2 skipped**; after the R11/R13 merges the baseline records **1061** and Node reports **1061 tests / 1059 pass + 2 skipped**.)

**Run on GitHub Actions on 2026-12-10**, run `48486890133`: dispatched on `main` at `a27f69f`, success, 11 min 23 s wall (job 06:23:04 → 06:34:19 UTC) on a 4-core / 15,982 MB `ubuntu-latest` runner with Node v20.19.0. Acquisition with all three checksums took 2 s, so the download endpoint is reachable from a runner; the full suite took **655 s** at concurrency 2 and reported **962 tests, 962 pass, 0 fail, 0 skipped**, so concurrency 2 does not lose files on 4 cores and the 600 s budget is not close. The admission assertion printed `ADMISSION pass=8 skipped=0 fail=0 run_id=48486890133` — the job's whole purpose, answered for the first time.

That run tested `a27f69f` (the P0 commit), where the suite was 962. The current tree with the payload is **967**, five deposit-structure tests later. "CI 962 green" belongs to that commit and must not be quoted as a record of the current HEAD. (These 962 / 967 figures are the 2026-12-10 record; the current main @ 1221907 baseline records **977**, and the latest CI run `51646160910` reports **981 tests / 979 pass / 2 skipped**; after the R11/R13 merges the baseline records **1061** and Node reports **1061 tests / 1059 pass + 2 skipped**.)
