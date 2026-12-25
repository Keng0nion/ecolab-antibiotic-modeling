# R27：版本契约与发布哈希回归测试（只新增测试，不改实现）

日期：2026-12-25（JST）　·　验证程序保持 `1.7.0`　·　应用版本保持 `6.2.1`
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（开工时已用 `git ls-remote origin main` 复验；本轮进行中远程 main 推进到 `3cbc52af610cdf02a2936043d2cadedc376c97b5`，R10 已合并，R27 仍按任务书基于 `cbd94d2`，合并前需 rebase）、R04–R09 文档与台账、`docs/release-checklist.md`、`scripts/check-version.js`、`scripts/audit-release.js`。
范围：审计现有测试对版本契约的覆盖，补齐缺失的回归测试（只新增测试文件）；不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`，不改既有测试断言，不改实现。
约束：应用版本保持 `6.2.1`；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 与 release manifest SHA-256 `396bde9b3a99f776c43264fd5a5dcd0c937da4245adbf37edfe003ddfc52c15b` 不变；不 push。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 审计结论 | 现有已跟踪测试覆盖了应用 `6.2.1`、analysis `2.2.0` 与 ID、core `2.0.0`、model `1.0.0` 的主体断言，`check:version` 的 6 个拒绝分支，`audit:release` 的成功路径与 18 个示例篡改拒绝，replay 对 6.0.0 与 6.1.0 的版本门禁，以及 stage5 5.0.0 示例字面哈希。缺口集中在：scientific SHA-256 无字面断言、验证程序版本无断言、dist 文件数/字节数与 manifest 哈希无断言、`check:version` 精确输出与 16 个负向漂移分支未覆盖、`audit:release` 12 个回放前快速拒绝路径未覆盖、6.0.0/6.1.0/6.2.0 历史哈希无测试字面固定、schema 2.2.0 契约与 health 端点无断言。 |
| 新增测试 | 新增 3 个测试文件：`scripts/tests/r27-version-contract.test.js`（20 项）、`scripts/tests/r27-release-contract.test.js`（14 项）、`validation/tests/test_r27_version_contract.py`（6 项）；只新增，不改既有测试。 |
| 覆盖矩阵 | 应用 `6.2.1`、analysis `2.2.0`、core `2.0.0`、model `1.0.0`、验证程序 `1.7.0`、scientific SHA-256 `0d246a8d…`、release manifest SHA-256 `396bde9b…`、dist 73/107/180 文件与 7,679,483/8,275,190/15,954,673 字节、最大文件 4,295,960 B、`check:version` 精确 stdout 与 16 个负向分支、`audit:release` 12 个快速拒绝路径、8 个历史冻结示例哈希、schema 2.2.0 契约、health 端点与 `http_check.py`、`package-lock.json`、`validation/models/registry.py` 默认模型与参数集、`validation/results/run_manifest.json` 历史基线。 |
| 未覆盖与发现 | 未新增完整科学回放测试（沿用 `release.test.js`）；未直接测试 6.2.0 示例的 `inspectResearchPackage` 拒绝（7 秒级，已有 6.0.0/6.1.0/99.0.0 同门禁测试）；`check-version.js` 注释伪造字面量绕过、`audit-release.js` 检查顺序与 `--out-dir` 保护属实现缺口，本轮不改；`docs/portfolio-case-study.md:106` 与 `docs/release-checklist.md:97/338` 存在陈旧哈希/体积记录，`validation/datasets/reference.py:16` 仍指向 6.2.0 示例，均记录待后续文档或实现轮次处理。 |
| 红线 | `src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；既有测试文件零改动；不改实现；不 push。 |

---

## 二、现有测试覆盖审计

| 契约项 | 现有测试（main @ `cbd94d2`） | 缺口 | R27 新增测试 |
| --- | --- | --- | --- |
| 应用 `6.2.1` | `version.test.js:22`、`release.test.js:44-50/59-60`、`build.test.js:27`、`web-build.test.js:100`、`cli.test.js:98`、`generate-example-research.test.js:84/86/98`、`research-upgrade.test.js:68/101/106` | 未固定 `check-version.js` 精确 stdout；未测 `package.json` 单独漂移、两者同时升级、非法 semver、非字面量导出；未测 `package-lock.json` 与两阶段 UI 硬编码 | `r27-version-contract.test.js` 测试 1、2；`test_r27_version_contract.py` health 测试 |
| analysis `2.2.0` 与 ID | `version.test.js:23-25`、`release.test.js:47-48/61-66`、`build.test.js:33-35`、`web-build.test.js:110-112`、`cli.test.js:100-102`、`analysis-manifest-public.test.js:112/226`、`analysis-index-public.test.js:46-48` | 未测 analysis patch 漂移、两个稳定别名漂移、实现别名漂移、index 再导出层；schema 2.2.0 枚举与 `oneOf` 配对无直接断言 | `r27-version-contract.test.js` 测试 1、3；`test_r27_version_contract.py` schema 测试 |
| core `2.0.0` | `version.test.js:26`、`release.test.js:49/67`、`build.test.js:32`、`web-build.test.js:113`、`cli.test.js:99/126`、`generate-example-research.test.js:87`、`analysis-manifest-public.test.js:111` | 未测 core patch 漂移（2.0.1）；未测 model index 再导出层 | `r27-version-contract.test.js` 测试 1、3 |
| model `1.0.0` | `version.test.js:27`、`release.test.js:49/68-69`、`build.test.js:37`、`generate-example-research.test.js:92`、`analysis-manifest-public.test.js:145`、`registry.test.js:8` | 未测 `MODEL_ID`、`IMPLEMENTATION_ID`、registry `implementationId` 漂移、记录缺失、registry `schemaVersion` 与重复记录；`validation/models/registry.py` 默认模型与参数集版本无断言 | `r27-version-contract.test.js` 测试 1、3；`test_r27_version_contract.py` registry 测试 |
| 验证程序版本 | 无（现有 validation 测试不引用 `__version__`、`validationVersion`、`run_validation`、`run_manifest`、`local_research_server`） | `validation/__init__.py` `1.7.0`、`run_validation._environment()`、summary、health 端点、`http_check.py`、`run_manifest.json` 历史基线均无断言 | `test_r27_version_contract.py` 测试 1、2、3、6 |
| scientific SHA-256 `0d246a8d…` | 无字面断言；仅 `generate-example-research.test.js:268-296` 重生成逐字节比较与 `release.test.js:145-151` 审计成功间接覆盖 | 无测试断言 `scientificResultRef`、inventory 条目、`canonicalJson(scientific-result)` 复算值、示例 JSON/MD 字节哈希 | `r27-version-contract.test.js` 测试 4 |
| release hash `396bde9b…` | 无；`release.test.js:104-110` 只断言 manifest 行格式、排序、禁止路径与 `web/_headers` | 无测试断言 manifest SHA-256、行数、文件数、总字节数、最大文件与预算余量 | `r27-release-contract.test.js` 测试 1 |
| dist 文件数与大小 | 无；`build.test.js` 与 `web-build.test.js` 只查禁止路径；`release.test.js:211-226` 只查可复现与不动正式 dist | 无测试断言 core 73 文件 7,679,483 B、web 107 文件 8,275,190 B、总 180 文件 15,954,673 B、最大文件 4,295,960 B | `r27-release-contract.test.js` 测试 1 |
| `check:version` 行为 | `version.test.js` 6 个拒绝分支；`release.test.js:44-50` stdout 正则 | 未测精确 stdout、npm 脚本接线、`package.json` 单独漂移、两者同时升级、非法 semver、非字面量导出、导出改名、analysis/core patch 漂移、别名漂移、model ID/implementation/registry 漂移与记录缺失 | `r27-version-contract.test.js` 测试 1、2、3 |
| `audit:release` 行为 | `release.test.js` 成功路径、manifest 格式、18 个示例篡改拒绝；`cli.test.js` 6.0.0/6.1.0 拒绝 | 未测回放前快速拒绝路径：`package.json` 版本、源版本、构建 web 版本、core 包版本、缺 `_headers`/`model.js`/`analysis.js`/worker、未知选项、根目录保护、缺目录 | `r27-release-contract.test.js` 测试 2 |
| 历史示例冻结哈希 | `release.test.js:231-232` 只字面固定 stage5 5.0.0 JSON/MD；6.0.0/6.1.0/6.2.0 由 `audit-release.js:211-220` 生产代码固定并间接执行 | 无测试字面固定 8 个历史文件哈希与 `historicalArtifacts` 列表 | `r27-version-contract.test.js` 测试 4 |
| replay 版本门禁 | `cli.test.js:265-289` 6.0.0/6.1.0；`research-replay.test.js:313-346` 99.0.0 | 6.2.0 示例拒绝与 `research-replay.js:508` 精确消息未直接测试 | 记录为未覆盖；6.2.0 历史字节由测试 4 固定 |

---

## 三、新增测试详情

### A. `scripts/tests/r27-version-contract.test.js`（20 项）

| 测试 | 覆盖 |
| --- | --- |
| `version gate pins the 6.2.1 identity contract and prints the exact contract line` | `check-version.js` 精确 stdout；`package.json`、`package-lock.json`、`src/app/version.js`、`src/analysis/version.js` 与 `src/analysis/index.js` 再导出、`src/model/version.js` 与 `src/model/index.js` 再导出、模型注册表 `schemaVersion 1.0.0` 与唯一记录、`src/app/research/two-stage-ui.js` 的 `6.2.1` 健康检查、`src/analysis/kill-workflow.js` 的 `modelId`/`modelVersion`、npm 脚本接线 |
| `version gate rejects application drift in package.json and the literal export` | 6 个子测试：`package.json` 单独漂移、两者同时升级、`src/app/version.js` 单独漂移、非法 semver、非字面量导出、导出改名 |
| `version gate rejects analysis, core and model identity drift` | 10 个子测试：analysis patch 漂移、两个稳定别名漂移、实现别名漂移、core patch 漂移、`MODEL_ID` 漂移、`IMPLEMENTATION_ID` 漂移、registry version 漂移、registry implementationId 漂移、registry 记录缺失 |
| `current 6.2.1 example pins scientific SHA-256, provenance and frozen history` | 示例 JSON/MD 字节哈希、`artifactVersion`、`generatedFrom` 全字段（含 dataset 哈希与 seeds）、`scientificResultRef`、inventory 条目、`canonicalJson(scientific-result)` 复算 SHA-256 与 2,479,686 字节、`analysisManifest.versions`/`model`/`dataset`/`random`/`algorithm`/`baseParameterSet`、`replay.dependencies`、8 个历史文件哈希与 `historicalArtifacts` |

### B. `scripts/tests/r27-release-contract.test.js`（14 项）

| 测试 | 覆盖 |
| --- | --- |
| `release manifest hash, dist file counts and byte totals are pinned` | 临时构建 core 与 web；core 73 文件 7,679,483 B、web 107 文件 8,275,190 B、总 180 文件 15,954,673 B、最大文件 `core/data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json` 4,295,960 B、manifest SHA-256 `396bde9b…`、排序与格式、禁止路径、10 MiB 总量与 5 MiB 单文件预算、构建产物版本字面量 |
| `release audit rejects version, layout and option drift before scientific replay` | 12 个子测试：`package.json` 版本 6.2.2、源版本 6.2.0、构建 web 版本 6.2.0、core 包版本 6.2.0、缺 `web/_headers`、缺 `core/model.js`、缺 `core/analysis.js`、缺 worker、未知选项、`--core-dir .`、缺 core 目录、缺 web 目录；每个子测试断言失败且不写 manifest |

### C. `validation/tests/test_r27_version_contract.py`（6 项）

| 测试 | 覆盖 |
| --- | --- |
| `test_validation_program_version_is_pinned` | `validation.__version__ == "1.7.0"`、semver、`__all__`、源码字面量 |
| `test_run_validation_environment_and_summary_report_program_version` | `run_validation.py` 导入 `__version__`、`_environment()["validationVersion"]`、`build_summary_markdown` 记录版本 |
| `test_local_research_server_health_version_matches_package` | 启动 loopback server，`/api/two-stage/health` 返回 `{"version": "6.2.1", "local": true}`；`http_check.py` 期望一致 |
| `test_analysis_run_schema_accepts_current_analysis_contract` | `schemas/analysis-run.schema.json` 的 `schemaVersion 1.0.0`、analysis 枚举、`analysisEngineId`、`analysisImplementationId` 枚举与 `2.2.0` 的 `oneOf` 配对 |
| `test_validation_model_registry_constants_match_registries` | `validation/models/registry.py` 默认模型 `1.0.0`、参数集 `1.0.0` 与 JSON 注册表一致 |
| `test_validation_results_manifest_is_frozen_historical_baseline` | `validation/results/run_manifest.json` 的 `validationVersion 1.0.0`、`gitCommit ca1708d`、`generatedAt 2026-12-03T06:34:01+00:00`、8 个阶段 |

---

## 四、验证结果

本机 macOS（Darwin，arm64），Node 20.19.0 便携版，Python 3.12 `/opt/anaconda3/bin/python3.12`。设备为共享 8GB MacBook Air，负载波动大；重测试用 `lockf -t 7200 /tmp/ecolab-heavy.lock` 串行，等待锁的时间不计入测试耗时。

| 命令 | 实际结果 | 日志 |
| --- | --- | --- |
| `node --test scripts/tests/r27-version-contract.test.js scripts/tests/r27-release-contract.test.js` | **34 pass / 0 fail**（20 + 14；4.6 s） | 终端输出 |
| `/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r27_version_contract.py -q` | **6 passed**（2.9 s） | 终端输出 |
| `npm test`（Node 20.19.0） | **1015 tests：1013 pass / 0 fail / 2 skipped**，343.19 s（5m43s），exit 0；起始负载 27.36，结束 4.15 | `~/.capy/work/r27/npm-test.log` |
| `/opt/anaconda3/bin/python3.12 -m pytest validation -q` | **267 passed**，110.83 s（1m50s），exit 0；起始负载 8.19，结束 5.79 | `~/.capy/work/r27/heavy-validation.log` |
| `npm run check:version` | 通过：`Application version 6.2.1 is consistent; package.json is authoritative. Analysis 2.2.0 (ecolab-research-analysis-v2); core 2.0.0; model 1.0.0.` | `~/.capy/work/r27/heavy-validation.log` |
| `npm run build:core && npm run build:web && npm run audit:release` | 通过：`Release audit passed for application 6.2.1.`；`preset=precision`；`scientific SHA-256=0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37`；Markdown 91 文件；Core 7.32 MiB、Web 7.89 MiB；最大单文件 4.10 MiB；exit 0 | `~/.capy/work/r27/heavy-validation.log` |
| `dist/release-manifest.sha256` | 180 行（73 core + 107 web），SHA-256 `396bde9b3a99f776c43264fd5a5dcd0c937da4245adbf37edfe003ddfc52c15b`；`dist/core` 73 文件 7,679,483 B、`dist/web` 107 文件 8,275,190 B | 终端输出与 `dist/` |

说明：`npm test` 首次排队时 `lockf -t 3600` 在 12:31:08 超时（exit 75，未运行测试），随后以 `lockf -t 7200` 重新排队，于 12:35:07 起等待、13:20:41 完成；`pytest validation -q` 于 12:31:08 排队、13:03:27 完成（实际测试 110.83 s）；`build+audit` 于 13:03:27 至 13:07:27 完成。所有重测试均通过 `/tmp/ecolab-heavy.lock` 串行。

---

## 五、前后基准对比

同一设备、同一 Node 20.19.0 / Python 3.12；设备为共享 8GB MacBook Air，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ `cbd94d2`） | 改动后（`r27-contract-tests`） | 说明 |
| --- | --- | --- | --- |
| `npm test`（Node 20.19.0） | 979 pass / 0 fail / 2 skipped（981 tests） | **1013 pass / 0 fail / 2 skipped**（1015 tests，343.19 s） | 新增 34 项 JS 测试（20 + 14） |
| `pytest validation -q` | 261 passed | **267 passed**（110.83 s） | 新增 6 项 Python 测试 |
| 新增测试 | 0 | 40（34 JS + 6 Python，3 个新文件） | 只新增 |
| `check:version` | 通过 | 通过 | 应用 6.2.1 不变 |
| `audit:release` | 通过（scientific `0d246a8d…`） | 通过（scientific `0d246a8d…` 不变；Markdown 91 文件） | 新增 `docs/R27-optimization.md` 计入 Markdown 链接审计 |
| `dist/core` / `dist/web` | 73 文件 / 7,679,483 B；107 文件 / 8,275,190 B | 同左 | 发布哈希不变 |
| `dist/release-manifest.sha256` | 180 行；SHA-256 `396bde9b…` | 同左 | 发布哈希不变 |
| 6.2.1 示例 scientific SHA-256 | `0d246a8d…` | 同左 | 示例字节与科学结果不变 |

---

## 六、红线核对

- `git status --short`：仅 4 个未跟踪文件（`scripts/tests/r27-version-contract.test.js`、`scripts/tests/r27-release-contract.test.js`、`validation/tests/test_r27_version_contract.py`、`docs/R27-optimization.md`）；`git diff --stat cbd94d2` 为空，无已跟踪文件改动。
- `src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；既有测试文件零改动；实现零改动。
- 应用版本 `6.2.1` 不变；验证程序 `1.7.0` 不变；scientific SHA-256 `0d246a8d…` 与 release manifest SHA-256 `396bde9b…` 不变。
- 未安装软件；未 push；本地提交到 `r27-contract-tests`。
- 动态工作流：4 条只读阅读线（子代理 1 至 4）→ 4 条独立复核线（子代理 5 至 8）→ 汇总（子代理 9）→ 终审（子代理 10），共 10 个子代理；复核发现的文档表述、超时与 kill-workflow 覆盖问题已修正。

---

## 七、发现但未在本轮修改的事项

1. **`scripts/check-version.js:8-9` 注释伪造字面量绕过**：门禁只读取 `src/app/version.js` 原文并用未锚定正则匹配，前置注释中的同形字面量可抢先命中；同时不导入 app 版本模块，`export { APPLICATION_VERSION }` 或省略分号会被拒绝。属实现缺口，R27 不改实现；建议后续轮次改为导入导出值并锚定正则。
2. **`scripts/check-version.js` 未覆盖的身份面**：`validation/__init__.py` 的 `1.7.0`、`schemas/analysis-run.schema.json` 的枚举、health 端点与两阶段 UI 的 `6.2.1`、`package-lock.json`、`validation/models/registry.py` 的默认模型与参数集版本不在 `check-version.js` 检查范围；R27 新增测试已固定这些值。`research-upgrade.js` 与 `research-replay.js` 的 `6.2.1`/`2.2.0`/`1.0.0` 副本由既有行为测试与 R27 示例测试间接覆盖；`kill-workflow.js` 的 `modelId`/`modelVersion` 副本由 R27 新增测试直接固定；`research-workflow.js` 的模型门禁由既有行为测试覆盖。门禁脚本本身未扩展。
3. **`scripts/audit-release.js:317` 检查顺序**：科学回放在 CSP、构建 web 的 model/analysis 版本模块（应用版本模块在回放前已检查）、文件清单、禁止路径、预算与 manifest 写入之前，导致这些检查无法快速失败；R27 不改实现，新增测试覆盖回放前可触达的 12 个拒绝路径。
4. **`scripts/lib/release-utils.js:33` `--out-dir` 保护**：只拒绝项目根及祖先，允许项目内任意子目录；`build-core.js` 与 `build-web.js` 会先递归删除 `out-dir`，误传 `src` 等子目录会删除源码。属实现风险，R27 不改实现。
5. **文档陈旧记录**：`docs/portfolio-case-study.md:106` 把当前 6.2.1 示例科学哈希写成 6.1.0 的 `1f261285…`；`docs/release-checklist.md:97` 写 Web 7.86 MiB、`:338` 写 Core 7.14 MiB / Web 7.55 MiB，与当前 7.32/7.89 MiB 不一致。R27 不改既有文档，交 R12 或后续文档轮次处理。
6. **`validation/datasets/reference.py:16` 仍指向 6.2.0 示例**：现有 `test_reference_agreement.py` 只比较数值，不校验参考示例版本；R27 不改实现，记录为后续评估项。
7. **6.2.0 示例 replay 拒绝未直接测试**：`cli.test.js` 覆盖 6.0.0 与 6.1.0，`research-replay.test.js` 覆盖 99.0.0；6.2.0 走同一 `UNSUPPORTED_SOFTWARE_VERSION` 门禁，直接 `inspectResearchPackage` 约 7 秒，R27 未新增该重型测试，6.2.0 历史字节由测试 4 固定。
8. **验证程序版本合并注意**：R27 基于 main `cbd94d2`（`validation/__init__.py` 为 `1.7.0`）；本轮进行中远程 main 已推进到 `3cbc52a`（R10 合并，验证程序 `1.8.0`），R14 待合并分支为 `1.9.0`。按当前合并顺序 R13 → R11 → R12 → R14 → … → R27 → R28 → R29 → R21（6.2.2 最后），R27 rebase 后需把 `validation/tests/test_r27_version_contract.py` 的 `VALIDATION_VERSION` 更新为 `1.9.0`（只改新增测试常量，不改既有测试）。

---

## 八、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12：/opt/anaconda3/bin/python3.12

# 新增测试单独运行
node --test scripts/tests/r27-version-contract.test.js scripts/tests/r27-release-contract.test.js
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r27_version_contract.py -q

# 全量验证（重测试用 flock 串行）
flock /tmp/ecolab-heavy.lock npm test
flock /tmp/ecolab-heavy.lock /opt/anaconda3/bin/python3.12 -m pytest validation -q

# 版本与发布审计
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

---

## 九、交付物

- 新增测试：`scripts/tests/r27-version-contract.test.js`、`scripts/tests/r27-release-contract.test.js`、`validation/tests/test_r27_version_contract.py`。
- 文档：`docs/R27-optimization.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R27-立项.md`、`R27-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAP44FXCS9JQT8EAGX4GXSS0.md`。
- 本地分支：`r27-contract-tests`（基于 `cbd94d2`，未 push）。
