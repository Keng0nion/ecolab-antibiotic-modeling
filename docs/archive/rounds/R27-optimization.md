# R27：版本契约与发布哈希回归测试（只新增测试，不改实现）

日期：2026-12-25（JST）　·　验证程序 `1.8.0`（合并 main `b0554060` 后；R14–R17 合并后更新为 `1.12.0`）　·　应用版本断言以 `package.json` 为准（当前 `6.2.1`，已适配 `6.2.2`）
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（开工时已用 `git ls-remote origin main` 复验；本轮进行中远程 main 推进到 `3cbc52af610cdf02a2936043d2cadedc376c97b5`，随后 R19 合并到 `b0554060d34c0f2ca618a7f05d210f6d8a3a73c1`；R27 分支已合并 `origin/main` @ `b0554060`，不 rebase、不 force-push）、R04–R09 文档与台账、`docs/release-checklist.md`、`scripts/check-version.js`、`scripts/audit-release.js`。
范围：审计现有测试对版本契约的覆盖，补齐缺失的回归测试（只新增测试文件）；不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`，不改既有测试断言，不改实现。
约束：应用版本保持 `6.2.1`；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 与 release manifest SHA-256 `396bde9b3a99f776c43264fd5a5dcd0c937da4245adbf37edfe003ddfc52c15b` 不变；不合并 PR。按 Captain 指示，应用版本断言改为以 `package.json` 为准的一致性断言（`package.json` == `src/app/version.js` == 再导出层 == 示例），保留 6.2.1 冻结示例哈希，并加入 6.2.2 期望映射，使 R21（6.2.2，最后合并）合并后测试仍成立。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 审计结论 | 现有已跟踪测试覆盖了应用 `6.2.1`、analysis `2.2.0` 与 ID、core `2.0.0`、model `1.0.0` 的主体断言，`check:version` 的 6 个拒绝分支，`audit:release` 的成功路径与 18 个示例篡改拒绝，replay 对 6.0.0 与 6.1.0 的版本门禁，以及 stage5 5.0.0 示例字面哈希。缺口集中在：scientific SHA-256 无字面断言、验证程序版本无断言、dist 文件数/字节数与 manifest 哈希无断言、`check:version` 精确输出与 16 个负向漂移分支未覆盖、`audit:release` 12 个回放前快速拒绝路径未覆盖、6.0.0/6.1.0/6.2.0 历史哈希无测试字面固定、schema 2.2.0 契约与 health 端点无断言。 |
| 新增测试 | 新增 3 个测试文件：`scripts/tests/r27-version-contract.test.js`（21 项）、`scripts/tests/r27-release-contract.test.js`（14 项）、`validation/tests/test_r27_version_contract.py`（6 项）；只新增，不改既有测试。 |
| 覆盖矩阵 | 应用版本以 `package.json` 为准（当前 `6.2.1`；`package.json` == `src/app/version.js` == 再导出层 == 示例，含 `6.2.2` 期望映射）、analysis `2.2.0`、core `2.0.0`、model `1.0.0`、验证程序 `1.8.0`（合并 main `b0554060` 后；R14–R17 合并后更新为 `1.12.0`）、6.2.1 冻结示例 scientific SHA-256 `0d246a8d…` 与 JSON/MD 字节哈希、6.2.2 示例期望哈希、release manifest SHA-256 `396bde9b…`（6.2.1）与 `8799792d…`（6.2.2）、dist 73/107/180 文件与 7,679,483/8,275,190/15,954,673 字节（6.2.1）及 7,679,483/8,279,146/15,958,629 字节（6.2.2）、最大文件 4,295,960 B、`check:version` 精确 stdout 与 16 个负向分支、`audit:release` 12 个快速拒绝路径、8 个历史冻结示例哈希、schema 2.2.0 契约、health 端点与 `http_check.py`、`package-lock.json`、`validation/models/registry.py` 默认模型与参数集、`validation/results/run_manifest.json` 历史基线。 |
| 未覆盖与发现 | 未新增完整科学回放测试（沿用 `release.test.js`）；未直接测试 6.2.0 示例的 `inspectResearchPackage` 拒绝（7 秒级，已有 6.0.0/6.1.0/99.0.0 同门禁测试）；`check-version.js` 注释伪造字面量绕过、`audit-release.js` 检查顺序与 `--out-dir` 保护属实现缺口，本轮不改；`docs/portfolio-case-study.md:106` 与 `docs/release-checklist.md:97/338` 存在陈旧哈希/体积记录，`validation/datasets/reference.py:16` 仍指向 6.2.0 示例，均记录待后续文档或实现轮次处理。CI Linux 上 `test_r19_engine_fuzz.py::test_r19_analyze_tobit_and_invalid_inputs` 在 main `b0554060` 已失败（本地 macOS 通过），非 R27 引入。 |
| 红线 | `src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；既有测试文件零改动；不改实现；不合并 PR。 |
| PR | Keng0nion/ecolab-antibiotic-modeling#11（OPEN，未合并；head 见提交记录）。 |

---

## 二、现有测试覆盖审计

| 契约项 | 现有测试（main @ `cbd94d2`） | 缺口 | R27 新增测试 |
| --- | --- | --- | --- |
| 应用版本（`package.json` 权威；当前 `6.2.1`，已适配 `6.2.2`） | `version.test.js:22`、`release.test.js:44-50/59-60`、`build.test.js:27`、`web-build.test.js:100`、`cli.test.js:98`、`generate-example-research.test.js:84/86/98`、`research-upgrade.test.js:68/101/106` | 未固定 `check-version.js` 精确 stdout；未测 `package.json` 单独漂移、两者同时升级、非法 semver、非字面量导出；未测 `package-lock.json` 与两阶段 UI 硬编码 | `r27-version-contract.test.js` 测试 1、2、4、5；`test_r27_version_contract.py` health 测试 |
| analysis `2.2.0` 与 ID | `version.test.js:23-25`、`release.test.js:47-48/61-66`、`build.test.js:33-35`、`web-build.test.js:110-112`、`cli.test.js:100-102`、`analysis-manifest-public.test.js:112/226`、`analysis-index-public.test.js:46-48` | 未测 analysis patch 漂移、两个稳定别名漂移、实现别名漂移、index 再导出层；schema 2.2.0 枚举与 `oneOf` 配对无直接断言 | `r27-version-contract.test.js` 测试 1、3；`test_r27_version_contract.py` schema 测试 |
| core `2.0.0` | `version.test.js:26`、`release.test.js:49/67`、`build.test.js:32`、`web-build.test.js:113`、`cli.test.js:99/126`、`generate-example-research.test.js:87`、`analysis-manifest-public.test.js:111` | 未测 core patch 漂移（2.0.1）；未测 model index 再导出层 | `r27-version-contract.test.js` 测试 1、3 |
| model `1.0.0` | `version.test.js:27`、`release.test.js:49/68-69`、`build.test.js:37`、`generate-example-research.test.js:92`、`analysis-manifest-public.test.js:145`、`registry.test.js:8` | 未测 `MODEL_ID`、`IMPLEMENTATION_ID`、registry `implementationId` 漂移、记录缺失、registry `schemaVersion` 与重复记录；`validation/models/registry.py` 默认模型与参数集版本无断言 | `r27-version-contract.test.js` 测试 1、3；`test_r27_version_contract.py` registry 测试 |
| 验证程序版本 | 无（现有 validation 测试不引用 `__version__`、`validationVersion`、`run_validation`、`run_manifest`、`local_research_server`） | `validation/__init__.py` `1.8.0`（合并 main `b0554060` 后）、`run_validation._environment()`、summary、health 端点、`http_check.py`、`run_manifest.json` 历史基线均无断言 | `test_r27_version_contract.py` 测试 1、2、3、6 |
| scientific SHA-256 `0d246a8d…` | 无字面断言；仅 `generate-example-research.test.js:268-296` 重生成逐字节比较与 `release.test.js:145-151` 审计成功间接覆盖 | 无测试断言 `scientificResultRef`、inventory 条目、`canonicalJson(scientific-result)` 复算值、示例 JSON/MD 字节哈希 | `r27-version-contract.test.js` 测试 4、5（6.2.1 冻结示例保留 `0d246a8d…`；6.2.2 映射 `c026c4a6…`） |
| release hash `396bde9b…` | 无；`release.test.js:104-110` 只断言 manifest 行格式、排序、禁止路径与 `web/_headers` | 无测试断言 manifest SHA-256、行数、文件数、总字节数、最大文件与预算余量 | `r27-release-contract.test.js` 测试 1（6.2.1 `396bde9b…`；6.2.2 `8799792d…`） |
| dist 文件数与大小 | 无；`build.test.js` 与 `web-build.test.js` 只查禁止路径；`release.test.js:211-226` 只查可复现与不动正式 dist | 无测试断言 core 73 文件 7,679,483 B、web 107 文件 8,275,190 B、总 180 文件 15,954,673 B、最大文件 4,295,960 B | `r27-release-contract.test.js` 测试 1（6.2.1 与 6.2.2 分别固定） |
| `check:version` 行为 | `version.test.js` 6 个拒绝分支；`release.test.js:44-50` stdout 正则 | 未测精确 stdout、npm 脚本接线、`package.json` 单独漂移、两者同时升级、非法 semver、非字面量导出、导出改名、analysis/core patch 漂移、别名漂移、model ID/implementation/registry 漂移与记录缺失 | `r27-version-contract.test.js` 测试 1、2、3（版本从 `package.json` 派生） |
| `audit:release` 行为 | `release.test.js` 成功路径、manifest 格式、18 个示例篡改拒绝；`cli.test.js` 6.0.0/6.1.0 拒绝 | 未测回放前快速拒绝路径：`package.json` 版本、源版本、构建 web 版本、core 包版本、缺 `_headers`/`model.js`/`analysis.js`/worker、未知选项、根目录保护、缺目录 | `r27-release-contract.test.js` 测试 2（版本与错误消息从 `package.json` 派生） |
| 历史示例冻结哈希 | `release.test.js:231-232` 只字面固定 stage5 5.0.0 JSON/MD；6.0.0/6.1.0/6.2.0 由 `audit-release.js:211-220` 生产代码固定并间接执行 | 无测试字面固定 8 个历史文件哈希与 `historicalArtifacts` 列表 | `r27-version-contract.test.js` 测试 4、5 |
| replay 版本门禁 | `cli.test.js:265-289` 6.0.0/6.1.0；`research-replay.test.js:313-346` 99.0.0 | 6.2.0 示例拒绝与 `research-replay.js:508` 精确消息未直接测试 | 记录为未覆盖；6.2.0 历史字节由测试 4 固定 |

---

## 三、新增测试详情

### A. `scripts/tests/r27-version-contract.test.js`（21 项）

| 测试 | 覆盖 |
| --- | --- |
| `version gate pins the identity contract and prints the exact contract line` | 从 `package.json` 读取 `APPLICATION_VERSION`；`check-version.js` 精确 stdout（版本派生）；`package.json`、`package-lock.json`、`src/app/version.js`、`src/analysis/version.js` 与 `src/analysis/index.js` 再导出、`src/model/version.js` 与 `src/model/index.js` 再导出、模型注册表 `schemaVersion 1.0.0` 与唯一记录、`src/app/research/two-stage-ui.js` 的当前版本健康检查（正则派生）、`src/analysis/kill-workflow.js` 的 `modelId`/`modelVersion`、npm 脚本接线 |
| `version gate rejects application drift in package.json and the literal export` | 6 个子测试：`package.json` 单独漂移（改为 `bumpPatch(APPLICATION_VERSION)`）、两者同时升级（期望 `Stage 6.2 requires application version <next>`）、`src/app/version.js` 单独漂移、非法 semver、非字面量导出、导出改名 |
| `version gate rejects analysis, core and model identity drift` | 10 个子测试：analysis patch 漂移、两个稳定别名漂移、实现别名漂移、core patch 漂移、`MODEL_ID` 漂移、`IMPLEMENTATION_ID` 漂移、registry version 漂移、registry implementationId 漂移、registry 记录缺失 |
| `current example pins scientific SHA-256, provenance and frozen history` | 读取 `data/examples/ecolab-stage6-research-${APPLICATION_VERSION}.json/.md`；6.2.1 与 6.2.2 分别固定 JSON/MD 字节哈希与 scientific SHA-256（6.2.1：`49767b0f…`、`0f97c872…`、`0d246a8d…`；6.2.2：`b3136c3e…`、`fce5e989…`、`c026c4a6…`）；`artifactVersion`、`generatedFrom` 全字段（含 dataset 哈希与 seeds）、`scientificResultRef`、inventory 条目、`canonicalJson(scientific-result)` 复算 SHA-256 与 2,479,686 字节、`analysisManifest.versions`/`model`/`dataset`/`random`/`algorithm`/`baseParameterSet`、`replay.dependencies`；8 个已知历史文件哈希必须出现在 `historicalArtifacts`（允许 6.2.2 追加 6.2.1 两条），所有条目在磁盘上逐字节校验，当前示例不得自列为历史 |
| `frozen 6.2.1 example retains its bytes and scientific SHA-256` | 独立固定 6.2.1 示例 JSON/MD 字节哈希、`artifactVersion 6.2.1`、`generatedFrom.applicationVersion 6.2.1`、`scientificResultRef`、`canonicalJson(scientific-result)` 复算 `0d246a8d…` 与 2,479,686 字节、`historicalArtifacts` 恰为 8 条；6.2.2 合并后仍成立 |

### B. `scripts/tests/r27-release-contract.test.js`（14 项）

| 测试 | 覆盖 |
| --- | --- |
| `release manifest hash, dist file counts and byte totals are pinned` | 从 `package.json` 读取 `APPLICATION_VERSION`；临时构建 core 与 web；`RELEASE_EXPECTATIONS` 按版本固定：6.2.1 为 core 73 文件 7,679,483 B、web 107 文件 8,275,190 B、总 180 文件 15,954,673 B、manifest SHA-256 `396bde9b…`；6.2.2 为 core 73 文件 7,679,483 B、web 107 文件 8,279,146 B、总 180 文件 15,958,629 B、manifest SHA-256 `8799792d…`；两者最大文件均为 `core/data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json` 4,295,960 B；始终校验排序与格式、禁止路径、10 MiB 总量与 5 MiB 单文件预算、构建产物版本字面量；未知版本回退结构、预算与版本一致性断言 |
| `release audit rejects version, layout and option drift before scientific replay` | 12 个子测试：`package.json` 版本改为 `bumpPatch(APPLICATION_VERSION)`（错误消息正则派生）、源版本 6.2.0、构建 web 版本 6.2.0、core 包版本 6.2.0、缺 `web/_headers`、缺 `core/model.js`、缺 `core/analysis.js`、缺 worker、未知选项、`--core-dir .`、缺 core 目录、缺 web 目录；每个子测试断言失败且不写 manifest |

### C. `validation/tests/test_r27_version_contract.py`（6 项）

| 测试 | 覆盖 |
| --- | --- |
| `test_validation_program_version_is_pinned` | `validation.__version__ == "1.8.0"`（合并 main `b0554060` 后；R14–R17 合并后更新为 `1.12.0`）、semver、`__all__`、源码字面量 |
| `test_run_validation_environment_and_summary_report_program_version` | `run_validation.py` 导入 `__version__`、`_environment()["validationVersion"]`、`build_summary_markdown` 记录版本 |
| `test_local_research_server_health_version_matches_package` | 从 `package.json` 读取 `APPLICATION_VERSION`；启动 loopback server，`/api/two-stage/health` 返回 `{"version": APPLICATION_VERSION, "local": true}`；`http_check.py` 期望一致（当前 6.2.1，6.2.2 兼容） |
| `test_analysis_run_schema_accepts_current_analysis_contract` | `schemas/analysis-run.schema.json` 的 `schemaVersion 1.0.0`、analysis 枚举、`analysisEngineId`、`analysisImplementationId` 枚举与 `2.2.0` 的 `oneOf` 配对 |
| `test_validation_model_registry_constants_match_registries` | `validation/models/registry.py` 默认模型 `1.0.0`、参数集 `1.0.0` 与 JSON 注册表一致 |
| `test_validation_results_manifest_is_frozen_historical_baseline` | `validation/results/run_manifest.json` 的 `validationVersion 1.0.0`、`gitCommit ca1708d`、`generatedAt 2026-12-03T06:34:01+00:00`、8 个阶段 |

---

## 四、验证结果

本机 macOS（Darwin，arm64），Node 20.19.0 便携版，Python 3.12 `/opt/anaconda3/bin/python3.12`。设备为共享 8GB MacBook Air，负载波动大；重测试用 `lockf -t 7200 /tmp/ecolab-heavy.lock` 串行，等待锁的时间不计入测试耗时。以下为合并 `origin/main` @ `b0554060`（R10+R19）并更新验证程序版本断言为 `1.8.0` 后的实际运行结果。

| 命令 | 实际结果 | 日志 |
| --- | --- | --- |
| `node --test scripts/tests/r27-version-contract.test.js scripts/tests/r27-release-contract.test.js` | **35 pass / 0 fail**（21 + 14；合并 main 后 3.44 s；适配提交时 3.15 s，单独运行 version 21 pass 0.96 s、release 14 pass 1.47 s） | 终端输出 |
| `/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r27_version_contract.py -q` | **6 passed**（合并 main 后 1.74 s；适配提交时 1.28 s） | 终端输出 |
| `npm test`（Node 20.19.0，合并 main 后） | **1016 tests：1014 pass / 0 fail / 2 skipped**，504.80 s（8m25s），exit 0 | `~/.capy/work/r27/npm-test-merged.log` |
| `/opt/anaconda3/bin/python3.12 -m pytest validation -q`（合并 main 后） | **348 passed**，97.67 s（1m38s），exit 0；含 R10/R19 新增测试与 R27 新增 6 项 | `~/.capy/work/r27/heavy-validation-merged.log` |
| `npm run check:version` | 通过：`Application version 6.2.1 is consistent; package.json is authoritative. Analysis 2.2.0 (ecolab-research-analysis-v2); core 2.0.0; model 1.0.0.` | `~/.capy/work/r27/release-merged.log` |
| `npm run build:core && npm run build:web && npm run audit:release` | 通过：`Release audit passed for application 6.2.1.`；`preset=precision`；`scientific SHA-256=0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37`；Markdown 93 文件；Core 7.32 MiB、Web 7.89 MiB；最大单文件 4.10 MiB；exit 0 | `~/.capy/work/r27/release-merged.log` |
| `dist/release-manifest.sha256` | 180 行（73 core + 107 web），SHA-256 `396bde9b3a99f776c43264fd5a5dcd0c937da4245adbf37edfe003ddfc52c15b`；`dist/core` 73 文件 7,679,483 B、`dist/web` 107 文件 8,275,190 B | 终端输出与 `dist/` |
| 6.2.2 兼容性预检（R21 @ `e00537f` 临时归档，复制 3 个新增测试文件） | JS **35 pass / 0 fail**（0.84 s）；Python **6 passed**（1.30 s；验证程序 `1.8.0` 与更新后的常量一致） | 终端输出 |
| CI 说明（PR #11） | GitHub Actions `pytest` 在 Linux 上失败：R27 的 2 项版本断言已通过合并 main 并更新为 `1.8.0` 修复；剩余 1 项为 main `b0554060` 已有的 `test_r19_engine_fuzz.py::test_r19_analyze_tobit_and_invalid_inputs` 失败（main 运行 51813266417 同样失败；本地 macOS 全量 348 passed） | GitHub Actions |

说明：`npm test` 与 `pytest validation -q` 均通过 `/tmp/ecolab-heavy.lock` 串行；`build+audit` 在 `pytest` 完成后运行。6.2.2 预检使用 `git archive` 临时目录，不修改 R21 工作树或 `repo/` 工作树。

---

## 五、前后基准对比

同一设备、同一 Node 20.19.0 / Python 3.12；设备为共享 8GB MacBook Air，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ `cbd94d2`） | 改动后（`r27-contract-tests` 合并 main `b0554060`） | 说明 |
| --- | --- | --- | --- |
| `npm test`（Node 20.19.0） | 979 pass / 0 fail / 2 skipped（981 tests） | **1014 pass / 0 fail / 2 skipped**（1016 tests，504.80 s） | 新增 35 项 JS 测试（21 + 14）；main `b0554060` 未新增 JS 测试 |
| `pytest validation -q` | 261 passed | **348 passed**（97.67 s） | main `b0554060` 基线 342 passed（R10/R19 新增 81 项），R27 新增 6 项 |
| 新增测试 | 0 | 41（35 JS + 6 Python，3 个新文件） | 只新增 |
| `check:version` | 通过 | 通过 | 应用 6.2.1 不变；断言从 `package.json` 派生 |
| `audit:release` | 通过（scientific `0d246a8d…`） | 通过（scientific `0d246a8d…` 不变；Markdown 93 文件） | 新增 `docs/archive/rounds/R27-optimization.md` 计入 Markdown 链接审计 |
| `dist/core` / `dist/web` | 73 文件 / 7,679,483 B；107 文件 / 8,275,190 B | 同左 | 发布哈希不变 |
| `dist/release-manifest.sha256` | 180 行；SHA-256 `396bde9b…` | 同左 | 发布哈希不变 |
| 6.2.1 示例 scientific SHA-256 | `0d246a8d…` | 同左 | 示例字节与科学结果不变；6.2.1 冻结哈希保留 |

---

## 六、红线核对

- `git diff --name-status origin/main..HEAD`：仅 4 个 `A` 文件（3 个新增测试文件 + `docs/archive/rounds/R27-optimization.md`）；相对 main 无既有已跟踪文件改动。
- `src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；既有测试文件零改动；实现零改动。
- 应用版本 `6.2.1` 不变；验证程序 `1.8.0`（合并 main `b0554060` 后）不变；scientific SHA-256 `0d246a8d…` 与 release manifest SHA-256 `396bde9b…` 不变；6.2.1 冻结示例哈希保留。
- 未安装软件；已推送 `r27-contract-tests` 并开 PR #11（OPEN，未合并）；未 force-push；未 rebase，使用 `git merge origin/main` 合入 main `b0554060`。
- 动态工作流：4 条只读阅读线（子代理 1 至 4）→ 4 条独立复核线（子代理 5 至 8）→ 汇总（子代理 9）→ 终审（子代理 10），共 10 个子代理；复核发现的文档表述、超时与 kill-workflow 覆盖问题已修正。Captain 最新指示的 6.2.2 适配与合并 main 后的 `1.8.0` 更新由本线程直接完成并复验。

---

## 七、发现但未在本轮修改的事项

1. **`scripts/check-version.js:8-9` 注释伪造字面量绕过**：门禁只读取 `src/app/version.js` 原文并用未锚定正则匹配，前置注释中的同形字面量可抢先命中；同时不导入 app 版本模块，`export { APPLICATION_VERSION }` 或省略分号会被拒绝。属实现缺口，R27 不改实现；建议后续轮次改为导入导出值并锚定正则。
2. **`scripts/check-version.js` 未覆盖的身份面**：`validation/__init__.py` 的 `1.8.0`、`schemas/analysis-run.schema.json` 的枚举、health 端点与两阶段 UI 的 `6.2.1`、`package-lock.json`、`validation/models/registry.py` 的默认模型与参数集版本不在 `check-version.js` 检查范围；R27 新增测试已固定这些值。`research-upgrade.js` 与 `research-replay.js` 的 `6.2.1`/`2.2.0`/`1.0.0` 副本由既有行为测试与 R27 示例测试间接覆盖；`kill-workflow.js` 的 `modelId`/`modelVersion` 副本由 R27 新增测试直接固定；`research-workflow.js` 的模型门禁由既有行为测试覆盖。门禁脚本本身未扩展。
3. **`scripts/audit-release.js:317` 检查顺序**：科学回放在 CSP、构建 web 的 model/analysis 版本模块（应用版本模块在回放前已检查）、文件清单、禁止路径、预算与 manifest 写入之前，导致这些检查无法快速失败；R27 不改实现，新增测试覆盖回放前可触达的 12 个拒绝路径。
4. **`scripts/lib/release-utils.js:33` `--out-dir` 保护**：只拒绝项目根及祖先，允许项目内任意子目录；`build-core.js` 与 `build-web.js` 会先递归删除 `out-dir`，误传 `src` 等子目录会删除源码。属实现风险，R27 不改实现。
5. **文档陈旧记录**：`docs/portfolio-case-study.md:106` 把当前 6.2.1 示例科学哈希写成 6.1.0 的 `1f261285…`；`docs/release-checklist.md:97` 写 Web 7.86 MiB、`:338` 写 Core 7.14 MiB / Web 7.55 MiB，与当前 7.32/7.89 MiB 不一致。R27 不改既有文档，交 R12 或后续文档轮次处理。
6. **`validation/datasets/reference.py:16` 仍指向 6.2.0 示例**：现有 `test_reference_agreement.py` 只比较数值，不校验参考示例版本；R27 不改实现，记录为后续评估项。
7. **6.2.0 示例 replay 拒绝未直接测试**：`cli.test.js` 覆盖 6.0.0 与 6.1.0，`research-replay.test.js` 覆盖 99.0.0；6.2.0 走同一 `UNSUPPORTED_SOFTWARE_VERSION` 门禁，直接 `inspectResearchPackage` 约 7 秒，R27 未新增该重型测试，6.2.0 历史字节由测试 4 固定。
8. **验证程序版本合并注意**：R27 最初基于 main `cbd94d2`（`validation/__init__.py` 为 `1.7.0`）；远程 main 已推进到 `b0554060`（R10+R19 合并，验证程序 `1.8.0`），分支已合并 `origin/main` 并把 `VALIDATION_VERSION` 更新为 `1.8.0`。R14–R17 合并后预计为 `1.12.0`，届时需再次更新该新增测试常量（只改新增测试常量，不改既有测试）并复跑。
9. **6.2.2 升级适配**：按 Captain 指示，应用版本断言已改为以 `package.json` 为准的一致性断言（`package.json` == `src/app/version.js` == 再导出层 == 示例），保留 6.2.1 冻结示例哈希（`49767b0f…`、`0f97c872…`、`0d246a8d…`），并加入 6.2.2 期望映射（示例 `b3136c3e…`、`fce5e989…`、`c026c4a6…`；manifest `8799792d…`；dist web 107 文件 8,279,146 B、总 180 文件 15,958,629 B）。已在 R21 @ `e00537f` 临时归档上预检：JS 35 pass / 0 fail，Python 6 passed；R21 最终合并内容若与 `e00537f` 不同，需同步更新 `CURRENT_EXAMPLE_EXPECTATIONS` 与 `RELEASE_EXPECTATIONS` 的 6.2.2 条目。
10. **CI Linux 预存失败**：PR #11 的 `pytest` 在 Linux 上失败于 `validation/tests/test_r19_engine_fuzz.py::test_r19_analyze_tobit_and_invalid_inputs`（`tobit_singular`），main `b0554060` 的 Validate scientific core 运行 51813266417 同样失败；本地 macOS 全量 `pytest validation -q` 为 348 passed。该失败非 R27 引入，按红线不改既有测试，记录待 R19 或后续轮次处理。

---

## 八、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12：/opt/anaconda3/bin/python3.12

# 新增测试单独运行
node --test scripts/tests/r27-version-contract.test.js scripts/tests/r27-release-contract.test.js
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r27_version_contract.py -q

# 全量验证（重测试用 lockf 串行；macOS 无 flock）
lockf -t 7200 /tmp/ecolab-heavy.lock npm test
lockf -t 7200 /tmp/ecolab-heavy.lock /opt/anaconda3/bin/python3.12 -m pytest validation -q

# 版本与发布审计
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

---

## 九、交付物

- 新增测试：`scripts/tests/r27-version-contract.test.js`（21 项）、`scripts/tests/r27-release-contract.test.js`（14 项）、`validation/tests/test_r27_version_contract.py`（6 项）。
- 文档：`docs/archive/rounds/R27-optimization.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R27-立项.md`、`R27-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAP44FXCS9JQT8EAGX4GXSS0.md`。
- 本地分支：`r27-contract-tests`（基于 `cbd94d2`，已合并 `origin/main` @ `b0554060`；提交 `c2958a8`、`65c427f`、`872275e` 及本次 `1.8.0` 更新提交；已推送并开 PR #11，未合并、未 force-push）。
