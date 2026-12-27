# R22：构建与检查脚本性能优化（输出逐字节不变）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.7.0`（本轮不改版本号）
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（`git ls-remote origin main` 复验）。
范围：`scripts/check-syntax.js`、`scripts/build-core.js`、`scripts/build-web.js`、`scripts/audit-release.js`、`scripts/check-version.js`、`scripts/check-reproducible-build.js`、`scripts/lib/release-utils.js`；新增 `scripts/tests/r22-*.test.js` 与本文档。
约束：应用版本保持 `6.2.1`；`src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；`dist/core` 与 `dist/web` 文件集合与 SHA-256 逐字节不变；`audit:release` scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；`check:version` 输出不变；`check:syntax` 检查文件数不变（225 → 228，新增 3 个测试文件）；不修改既有测试阈值/断言；不引入新依赖；Node 20.19.0 基准。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A `check:syntax` | 由「225 个文件逐个 `execFile(node --check)`、4 并发」改为「进程内 `vm.SourceTextModule` 解析、32 并发读取」；未启用 `--experimental-vm-modules` 时用 `spawnSync` 重新执行自身（带 `--experimental-vm-modules --disable-warning=ExperimentalWarning`），保持 `node scripts/check-syntax.js` 调用方式不变；失败时回退 `node --check` 取旧版 stderr 诊断，按文件排序输出，退出码 1。3 次中位：墙钟 **3.14 s → 0.38 s**（配对 4.58 s → 0.59 s），CPU **9.85 s → 0.24 s**（配对 11.03 s → 0.28 s），instructions retired **1.165 B → 0.270 B**；成功输出文本不变，文件数 225 → 228（新增 3 个测试文件）。 |
| B `audit:release` | 去掉 `auditPortfolioExample` 的首次 `inspectResearchPackage`（`replayResearchPackage` 内部 `src/analysis/research-replay.js:589` 仍执行完整严格检查）；轻量结构守卫保证缺失字段仍走 `Example strict package inspection failed: ...`；`RESEARCH_PACKAGE_NOT_REPLAYABLE` 时回退 inspect 生成旧版 `Example is not replayable: ...`；`RESEARCH_PACKAGE_*` 统一包装。`auditMarkdownLinks`、`auditInlineHandlers`、历史 artifact 哈希读取并行化并保持顺序。背靠背单次（负载约 70–110）：墙钟 **71.00 s → 60.32 s**（−15.0%），CPU **29.55 s → 26.45 s**（−10.5%），instructions **172.72 B → 157.47 B**（−8.8%）；stdout 6 行、scientific SHA-256 不变；18 个篡改用例仍按原正则拒绝。 |
| C `release-utils` | `fileInventory` 去掉冗余 `stat`，用 `readFile` 返回 Buffer 的 `content.length` 作为 `bytes`；audit 180 文件、可复现检查 360 文件各少一次系统调用。 |
| D `build:core` / `build:web` | `build-web` 去掉 8 个动态 import 的 `?build=` 查询串（消除 4 个 analysis 模块与 `model.js` 的重复实例化，约 214 KB 重复解析）、直接用已读入的 `sourceIndex` 校验、合并 4 个 `mkdir` 为 1 个；`build-core` 去掉冗余 `mkdir(dirname(verificationPath))`。`dist/core` 73 文件与 `dist/web` 107 文件 SHA-256 清单逐行一致；`build-web` instructions **1.402 B → 1.298 B**（−7.4%），CPU 0.37 s → 0.34 s；`build-core` CPU 0.22 s → 0.24 s（噪声内，无回归）。 |
| E `check:reproducible` | 每次构建内并行 core 与 web，first 与 second 并行；`Promise.allSettled` 按原顺序抛出错误（core 优先、first 优先）。配对墙钟 **2.38 s → 0.99 s**（约 2.4 倍），CPU 1.55 s → 1.53 s（并行不减少总 CPU）；输出 `Two clean temporary builds are byte-for-byte reproducible across 180 files.` 不变。 |
| F `check:version` | 并行读取 `package.json`、`src/app/version.js`、`data/registry/model-definitions.json`；校验顺序与 stdout 逐字节不变；耗时 0.08 s → 0.08 s（已处于 Node 启动与 3 次小文件读取的下限，instructions 273 M 不变）。 |
| G 测试与文档 | 新增 `scripts/tests/r22-check-syntax.test.js`（2 项）、`r22-release-utils.test.js`（1 项）、`r22-check-version.test.js`（1 项），共 **4 项**，只新增、不改既有测试；新增本文档。 |
| 契约不变 | `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`package.json`、既有测试零改动；`dist/core` 与 `dist/web` 180 文件 SHA-256 与改动前逐行相同；`audit:release` scientific SHA-256 不变；`check:version` 输出逐字节相同；不引入新依赖；未 push。 |
| 未落地（记录） | `audit:release` 剩余约 26.5 s CPU 主要来自 `src/analysis/` 的科学重放与纯 JS SHA-256（`src/` 冻结，不能改）；`check-version` 已到启动下限；`build-core`/`build-web` 主要受外部卷 IO 与模块加载限制；`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md` 同步延期（与 R19 相同，避免并行轮次冲突）。详见 §七。 |

---

## 二、热点分析（基线）

基线环境：Node 20.19.0 便携版 `/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin`；共享 8GB MacBook Air，外部卷 `/Volumes/ボリューム`；测量期间设备负载 70–250（其他线程同时运行 `npm test`、`pytest` 与覆盖率任务），墙钟受负载影响明显，因此同时记录 CPU（user+sys）与 `instructions retired` 作为负载无关参考。

1. **`scripts/check-syntax.js`（225 个 JS 文件，2.54 MB，56,810 行）**：原实现对每个文件执行 `execFile(process.execPath, ["--check", file])`，4 并发。基线 3 次中位墙钟 3.14 s、user 7.88 s、sys 1.95 s（CPU 9.83 s），instructions 1.165 B；225 次 Node 进程启动与退出是主要固定成本，V8 解析 2.54 MB 源码本身远低于此。
2. **`scripts/audit-release.js`（基线 CPU 27.4 s，instructions 173 B）**：`auditPortfolioExample` 在 `scripts/audit-release.js:153` 调用 `inspectResearchPackage`，随后 `replayResearchPackage` 在 `src/analysis/research-replay.js:589` 再次调用 `inspectResearchPackage`。示例 JSON 15.37 MB；单次 `inspectResearchPackage` 实测约 6.4–7.6 s 墙钟、约 3.5 s CPU、约 15 B instructions（纯 JS SHA-256 与 `canonicalJson`）。重复的一次检查约占 `audit-release` CPU 的 10%–13%。其余耗时来自 `runEcolabResearchWorkflow`（`precision` preset）与 `compareScientific` 的科学重放（约 15–20 s CPU），位于 `src/analysis/`，本轮红线不可改。
3. **`scripts/lib/release-utils.js`**：`fileInventory` 对每个文件同时 `readFile` 与 `stat`，`bytes` 取 `metadata.size`；`readFile` 无 encoding 返回 Buffer，`content.length` 即字节数；`listFiles` 已拒绝符号链接与特殊文件（`scripts/lib/release-utils.js:63-82`）。audit 180 文件、可复现检查 360 文件各多一次 `stat`。
4. **`scripts/build-web.js`**：8 个动态 import 带 `?build=${buildId}` 查询串，使 `research-workflow`、`growth-comparison`、`research-upgrade`、`research-replay` 四个 analysis 模块与 `model.js`（232 B）形成重复模块实例（约 214 KB 重复解析）；`index.html` 写出后又从构建目录读回校验；4 个 `mkdir` 可合并为 1 个。
5. **`scripts/check-reproducible-build.js`**：串行执行 4 次构建（first/second × core/web），每次 60 s 超时；基线 3 次中位墙钟 1.09 s（负载 119–136）与配对 2.38 s（负载 240–250），CPU 约 1.4–1.55 s，主要是子进程启动与临时目录 IO 等待。
6. **`scripts/check-version.js`**：只导入两个极小的版本常量模块（`src/analysis/version.js` 6 行、`src/model/version.js` 3 行），串行读取 3 个文件；基线 0.08 s 墙钟、0.05 s CPU，已接近 Node 启动下限。
7. **`scripts/build-core.js`**：9 个 `cp` 已并行；`data/datasets` 4 文件 6.87 MB 占 core 体积 89.5%；`mkdir(dirname(verificationPath))` 冗余（`distPath` 已创建）。

---

## 三、优化实现

### A. `scripts/check-syntax.js`

- 文件枚举逻辑不变：`roots = ["bin", "src", "scripts"]`，递归收集 `.js` 普通文件并排序；当前 228 个（新增 3 个测试文件）。
- 主路径：32 个并发 worker 读取源码并用 `new vm.SourceTextModule(source, { identifier: file })` 解析；ESM 语法、shebang、顶层 `await`、`import.meta` 均由 V8 模块解析器处理。
- 自重启：Node 默认不暴露 `vm.SourceTextModule`；脚本检测到 `typeof vm.SourceTextModule !== "function"` 时用 `spawnSync(process.execPath, ["--experimental-vm-modules", "--disable-warning=ExperimentalWarning", scriptPath, ...args], { stdio: "inherit" })` 重新执行自身，并用 `ECOLAB_CHECK_SYNTAX_REEXEC=1` 防止递归；子进程退出码原样传播。`package.json` 的 `check:syntax` 仍为 `node scripts/check-syntax.js`，无需改动。
- 失败路径：`vm.SourceTextModule` 抛错后回退 `node --check`；若 `node --check` 通过则按旧版语义放行，若失败则输出 `${relativePath}: ${stderr}` 并设退出码 1，与旧版失败格式一致；失败按文件排序输出（旧版为完成顺序，非确定性）。
- 成功输出：`Syntax check passed for ${files.length} JavaScript files.` 不变。

### B. `scripts/audit-release.js`

- `auditPortfolioExample` 不再先调用 `inspectResearchPackage`；改为轻量结构守卫（`pkg`、`contents.analysisManifest`、`contents.artifacts`、`research-replay-input.options`、`scientific-result`、`normalized-observation-dataset.observations`、`artifactInventory` 中的 `scientific-result`、`pkg.replay`），守卫失败时调用 `inspectExamplePackage` 生成旧版 `Example strict package inspection failed: ${code} at ${path}: ${message}`，并断言 `replayable` 生成旧版 `Example is not replayable: ...`。
- 成功路径由 `replayResearchPackage(pkg, { absoluteTolerance: 1e-10, relativeTolerance: 1e-8 })` 内部执行一次完整 `inspectResearchPackage`（`src/analysis/research-replay.js:589`）、`runEcolabResearchWorkflow` 与 `compareScientific`；`replay.matched` 断言不变。
- replay 抛 `RESEARCH_PACKAGE_NOT_REPLAYABLE` 时回退 `inspectExamplePackage(pkg)` 并断言 `replayable`，生成旧版 `Example is not replayable: UNSUPPORTED_DEPENDENCIES: ...`；其他 `RESEARCH_PACKAGE_*` 错误包装为旧版 `Example strict package inspection failed: ...`；`Scientific replay mismatch` 原样抛出。
- `auditMarkdownLinks` 按文件并行读取与检查，`Promise.all` 保序后 `flat()`；`auditInlineHandlers` 按文件并行读取，保序收集 violations；历史 artifact 哈希用 `Promise.allSettled` 并行读取，按原数组顺序检查拒绝与断言。错误文本与 `markdownCount` 不变。
- 已知边界：组合篡改时错误优先级由「严格 inspect 优先」变为「provenance/preset/historical/manifest 优先」；18 个单字段篡改用例不受影响。畸形嵌套字段可能抛原始 `TypeError` 而非包装错误（仍拒绝，不会误放行）。

### C. `scripts/lib/release-utils.js`

- `fileInventory` 删除 `stat` 导入与调用，`bytes: content.length`；`listFiles` 已保证只处理普通文件，`readFile` 无 encoding 返回 Buffer，字节数恒等于 `stat.size`（含二进制与多字节 UTF-8）。

### D. `scripts/build-web.js` 与 `scripts/build-core.js`

- `build-web`：8 个动态 import 改为无查询串的 `import(new URL(...).href)`；`?build=` 仅用于避免同进程缓存，但脚本每次在独立子进程运行，移除后模块解析结果与断言等价，且与浏览器无 query 的模块 URL 更一致。`index.html` 校验直接使用已读入的 `sourceIndex`（`scripts/static/` 不含 `index.html`，不会覆盖）。4 个 `mkdir` 合并为 `await mkdir(webPath, { recursive: true })`，子目录由 `fs.cp` 递归创建。
- `build-core`：删除 `mkdir(dirname(verificationPath))` 与 `dirname` 导入；`distPath` 已在 `scripts/build-core.js:34` 创建。

### E. `scripts/check-reproducible-build.js`

- `build(name)` 内用 `Promise.allSettled` 并行执行 `build-core.js` 与 `build-web.js`，按 core 优先、web 次之抛出错误；`first` 与 `second` 两次构建并行，按 first 优先、second 次之抛出错误。临时目录 `first/core`、`first/web`、`second/core`、`second/web` 互不重叠，`finally` 在全部 settle 后清理。输出文本与 180 文件清单排序不变。

### F. `scripts/check-version.js`

- 用 `Promise.all` 并行读取并解析 `package.json`、`src/app/version.js`、`data/registry/model-definitions.json`；后续校验顺序与 stdout 逐字节不变。已知边界：多文件同时缺失或非法 JSON 时错误优先级可能变化（单故障夹具不受影响）。

---

## 四、前后基准对比

### 4.1 三次独立运行中位数（记录负载）

基线 worktree：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r22-baseline`（detached @ `cbd94d2`）；改动后 worktree：`.../worktrees/r22`（`r22-script-perf`）。命令均以 `nice -n 19` 运行，`/usr/bin/time -l` 采集 real、user、sys 与 instructions retired。

| 脚本 | 指标 | 基线（负载 119–136） | 改动后（负载 123–188） | 变化 |
| --- | --- | ---: | ---: | --- |
| `check:syntax`（225 → 228 文件） | 墙钟中位 | 3.14 s | 0.38 s | −87.9% |
| | CPU 中位（user+sys） | 9.85 s | 0.24 s | −97.6% |
| | instructions 中位 | 1.165 B | 0.270 B | −76.8% |
| `build:core` | 墙钟中位 | 0.52 s | 0.58 s | 噪声内 |
| | CPU 中位 | 0.20 s | 0.23 s | 噪声内 |
| | instructions 中位 | 845.0 M | 837.5 M | −0.9% |
| `build:web` | 墙钟中位 | 0.64 s | 0.61 s | −4.7% |
| | CPU 中位 | 0.33 s | 0.32 s | −3.0% |
| | instructions 中位 | 1.407 B | 1.297 B | −7.8% |
| `audit:release` | 墙钟中位 | 53.75 s | 87.02 s | 负载不可比（见 4.2） |
| | CPU 中位 | 27.53 s | 27.53 s | 负载不可比（见 4.2） |
| | instructions 中位 | 172.99 B | 160.79 B | −7.1% |
| `check:version` | 墙钟中位 | 0.08 s | 0.13 s | 噪声内 |
| | CPU 中位 | 0.05 s | 0.06 s | 噪声内 |
| | instructions 中位 | 274.3 M | 275.3 M | 0% |
| `check:reproducible` | 墙钟中位 | 1.09 s | 1.34 s | 负载不可比（见 4.2） |
| | CPU 中位 | 1.41 s | 1.63 s | 负载不可比（见 4.2） |
| | instructions 中位 | 1.212 B | 1.215 B | 0% |

### 4.2 背靠背配对（同一时段、同一负载，公平对比）

由于设备负载在 70–250 间剧烈波动，另做 baseline 与 after 交替配对运行（`nice -n 19`，每轮先 baseline 后 after，共 3 轮；配对负载 239–251）：

| 脚本 | 基线墙钟中位 | 改动后墙钟中位 | 基线 CPU 中位 | 改动后 CPU 中位 | 基线 instructions | 改动后 instructions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `check:syntax` | 4.58 s | **0.59 s** | 11.03 s | **0.28 s** | 1.175 B | **0.271 B** |
| `build:core` | 0.51 s | 0.65 s | 0.22 s | 0.24 s | 844.3 M | 847.0 M |
| `build:web` | 0.74 s | **0.68 s** | 0.37 s | **0.34 s** | 1.402 B | **1.298 B** |
| `check:version` | 0.08 s | 0.08 s | 0.06 s | 0.05 s | 273.2 M | 272.4 M |
| `check:reproducible` | 2.38 s | **0.99 s** | 1.55 s | 1.53 s | 1.179 B | 1.237 B |

`audit:release` 单次背靠背（负载约 70–110；原始 time/out 与负载记录见 `~/.capy/work/r22/back-to-back/`）：

| 指标 | 基线 | 改动后 | 变化 |
| --- | ---: | ---: | --- |
| 墙钟 | 71.00 s | **60.32 s** | −15.0% |
| user | 28.48 s | **25.61 s** | −10.1% |
| sys | 1.07 s | **0.84 s** | −21.5% |
| CPU（user+sys） | 29.55 s | **26.45 s** | −10.5% |
| instructions retired | 172.72 B | **157.47 B** | −8.8% |

读法：`check:syntax` 的收益最大且稳定（CPU 约 40 倍、instructions 约 4.3 倍）；`audit:release` 去掉一次严格检查后 CPU 约降 3.1 s（约 10.5%），剩余约 26.5 s 主要来自 `src/` 的科学重放；`check:reproducible` 并行后墙钟约 2.4 倍但总 CPU 不变；`build-web` instructions 约降 7.4%；`build-core` 与 `check:version` 在噪声内无回归。墙钟随共享设备负载波动，契约以通过计数、输出文本与逐字节哈希为准。

---

## 五、正确性与契约验证

| 验证 | 结果 |
| --- | --- |
| `dist/core` 与 `dist/web` 文件与哈希 | 改动前基线 180 文件 SHA-256 清单（`~/.capy/work/r22/baseline/dist.sha256`）与改动后逐行 `diff` 为空；core 73 文件 7.32 MiB、web 107 文件 7.89 MiB。 |
| `audit:release` stdout 与 scientific SHA-256 | 6 行输出；`preset=precision`；`preset SHA-256=20691aa1215c4bd35113e5f98af91a0884f47fe9957b19e1a735bfa7b45ca520`；`scientific SHA-256=0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 文件数 90 → 91（新增本文档）；`~/.capy/work/r22/audit-release-final.log`。 |
| `check:version` 输出 | 与基线逐字节相同：`Application version 6.2.1 is consistent; package.json is authoritative. Analysis 2.2.0 (ecolab-research-analysis-v2); core 2.0.0; model 1.0.0.` |
| `check:syntax` 输出 | `Syntax check passed for 228 JavaScript files.`（基线 225 + 新增 3 个测试文件）；失败 fixture 退出码 1、stderr 含 `src/bad.js` 与 `SyntaxError`。 |
| 新增测试单跑 | 4 项全部通过（`node --test scripts/tests/r22-*.test.js`）。 |
| `npm test`（Node 20.19.0） | **983 pass / 0 fail / 2 skipped**（985 tests，866.27 s / 14m26s，负载 150–200；`~/.capy/work/r22/npm-test.log`；基线 979 passed + 2 skipped + 新增 4 项）。 |
| `pytest validation -q` | **261 passed in 392.74s**（6m32s，负载 150–186；`~/.capy/work/r22/pytest.log`）。 |
| `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` | 通过（exit 0，`all manuscript number checks passed`；`~/.capy/work/r22/paper-number-check.log`）。 |
| `check:reproducible` | `Two clean temporary builds are byte-for-byte reproducible across 180 files.` |
| 红线核对 | 提交 `9317335` 仅含 7 个 `scripts/` 文件、3 个 `scripts/tests/r22-*.test.js` 与 `docs/archive/rounds/R22-optimization.md`；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`package.json`、既有测试零改动；无新依赖；未 push；工作树干净。 |

---

## 六、新增测试

| 文件 | 测试 | 覆盖 |
| --- | --- | --- |
| `scripts/tests/r22-check-syntax.test.js` | `check-syntax reports every JavaScript file under bin, src and scripts` | 动态计算 `bin/`、`src/`、`scripts/` 下 `.js` 文件数，断言 stdout 精确文本与退出码 0。 |
| | `check-syntax rejects a syntax error and accepts shebang modules in a fixture` | 临时 fixture（含 `{"type":"module"}`）复制 `scripts/check-syntax.js`，含顶层 `await` 与 `import.meta` 的 `src/good.js`、带 shebang 的 `bin/tool.js`、语法错误 `src/bad.js`；断言退出码 1、stderr 含 `src/bad.js` 与 `SyntaxError` 且不含 `src/good.js`；删除坏文件后输出 `Syntax check passed for 3 JavaScript files.`。 |
| `scripts/tests/r22-release-utils.test.js` | `fileInventory derives byte length and SHA-256 from one read per file` | 多字节 UTF-8 文本与二进制文件；断言 `path`、`relativePath`、`bytes`（7 与 4）、SHA-256 与 `createHash` 一致。 |
| `scripts/tests/r22-check-version.test.js` | `check-version keeps its exact release identity output` | 断言 stderr 为空、stdout 逐字节等于当前发布身份文本。 |

新增 4 项测试只新增、不改既有测试；`npm test` 预期从 979 passed + 2 skipped 变为 983 passed + 2 skipped。

---

## 七、风险、边界与未落地

| 方向 | 证据/收益 | 处理与原因 |
| --- | --- | --- |
| 修改 `src/analysis/research-replay.js` 去掉内部 `inspectResearchPackage` 或加速纯 JS SHA-256 | `audit:release` 剩余约 26.5 s CPU 中，科学重放约 15–20 s、单次 inspect 约 3.5 s | `src/` 为本轮红线，不能改；已在脚本层去掉一次重复 inspect，剩余留给后续允许改 `src/` 的轮次。 |
| `check-version` 进一步优化 | 0.08 s 墙钟、0.05 s CPU、273 M instructions | 已处于 Node 启动与 3 个小文件读取下限；并行读取已落地，无更多可削减项。 |
| `build-core`/`build-web` 合并 `cp` 或改用 `readFile`/`writeFile` | 外部卷 IO 与模块加载占主导 | 合并 `cp` 会削弱显式白名单；大文件走 JS buffer 收益存疑且改变错误语义；保留现状。 |
| `check-reproducible-build` 4 路并行 | 配对墙钟 2.38 s → 0.99 s | 已落地；总 CPU 不变，失败路径会等待同组其他构建结束（最多 60 s，仍低于 120 s 外层超时）。 |
| `audit-release` 组合篡改错误优先级 | 旧版严格 inspect 优先；新版 provenance/preset/historical/manifest 优先 | 18 个单字段篡改用例全部保持原正则；畸形嵌套字段可能抛原始 `TypeError`（仍拒绝，不误放行）；记录为已知边界。 |
| `check-syntax` 失败输出顺序 | 旧版按 worker 完成顺序（非确定性）；新版按文件排序 | 确定性改善；单失败格式与退出码不变。 |
| `vm.SourceTextModule` 实验 API | 需 `--experimental-vm-modules`；Node 20.19.0 实测可用 | 自重启 + `--disable-warning=ExperimentalWarning`；失败回退 `node --check` 保持旧语义；新增 fixture 覆盖语法错误、shebang、顶层 `await`、`import.meta`。 |
| `docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md` 同步 | R08/R09 曾同步；R19 延期 | 本轮延期，避免与并行轮次（R23–R29）冲突；本文档与台账记录 R22 交付，后续统一同步时补入。 |
| `test:release` 不包含新测试 | `package.json:41` 显式列出 6 个测试文件 | `npm test` 自动发现 `scripts/tests/r22-*.test.js`；不改 `package.json` 以保持发布脚本契约。 |

---

## 八、复现命令

```bash
export PATH="/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH"
cd /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r22

# 新增测试
node --test scripts/tests/r22-check-syntax.test.js scripts/tests/r22-release-utils.test.js scripts/tests/r22-check-version.test.js

# 语法、版本、构建、审计
npm run check:syntax
npm run check:version
npm run build:core && npm run build:web && npm run audit:release

# 可复现构建
npm run check:reproducible

# 全量测试（Node 20.19.0）
npm test

# Python 验证与论文数字门禁
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection

# 基准（3 次中位；脚本见 ~/.capy/work/r22/bench.sh 与 paired.sh）
bash ~/.capy/work/r22/bench.sh after /Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r22
```

---

## 九、交付物

- 源码树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r22`（分支 `r22-script-perf`，基于 `main @ cbd94d2`；本地提交 `9317335`，未 push；工作树干净）。
- 改动文件：`scripts/check-syntax.js`、`scripts/build-core.js`、`scripts/build-web.js`、`scripts/audit-release.js`、`scripts/check-version.js`、`scripts/check-reproducible-build.js`、`scripts/lib/release-utils.js`；新增 `scripts/tests/r22-check-syntax.test.js`、`scripts/tests/r22-release-utils.test.js`、`scripts/tests/r22-check-version.test.js`、`docs/archive/rounds/R22-optimization.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R22-立项.md`、`R22-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAP44ER5M4XS9ZF3E66ZPZ33.md`。
- 基准与日志：`~/.capy/work/r22/`（`baseline/`、`after/`、`paired.tsv`、`paired-load.txt`、`back-to-back/`、`bench.sh`、`paired.sh`、`npm-test.log`、`pytest.log`、`paper-number-check.log`、`audit-release-final.log` 等）。
