# R14：脚本缺陷修复（xlsx-reader / isMain / benchmark 等号选项 / serve-static / k-shot spread / coverage-gate 核对）

日期：2026-12-25（JST）　·　验证程序 `1.7.0 → 1.9.0`（R10 待合并分支已升 `1.8.0`）　·　应用版本保持 `6.2.1`
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（R09 合并提交）；工作树 `worktrees/r14`，分支 `r14-fixes`。
范围：修复 R11 §五 记录的真实脚本缺陷（A–E）；核对 R13 对 `coverage-gate.js` 的修复并记录剩余问题（F）；版本与文档（G）。不改 JS 应用/科学核心。
约束：应用版本保持 `6.2.1`；`src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；既有测试文件零改动；默认路径输出逐字节不变；不修改论文结论数值；不引入新功能。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A `xlsx-reader.js` 缺失单元格判空 | `worksheetRecords` 先归一化 `value = cell?.value ?? null`；缺失单元格与空单元格同样视为无值；「缺失 + 其余全空」的行不再被输出；默认夹具输出不变。 |
| B `isMain` realpath | `licence-deadline.js`、`claims-ledger.js`、`deposit-structure.js` 比较 `realpathSync(process.argv[1])` 与 `realpathSync(fileURLToPath(import.meta.url))`；经 `/tmp` 符号链接绝对路径调用会执行；正常调用/导入不变。 |
| C benchmark 等号选项 | 7 个 benchmark 脚本的本地 `optionValue` 同时支持 `--name value` 与 `--name=value`；空值/缺值/值以 `--` 开头抛 `${name} requires a value.`；默认值、数值校验与默认输出不变。 |
| D `serve-static.js` 符号链接逃逸 | `root` 取 `realRoot = await realpath(root)`；`safePath` 对存在路径 `realpath` 并校验仍在 `realRoot` 内；目录 `index.html` 再次校验；逃逸返回 400 `Invalid path`，缺失文件仍 404；root 内符号链接仍可服务。 |
| E `k_shot_prediction.py` spread 测试集污染 | `select(..., "spread")` 的 `test` 按未选中的整数下标取 `unit_ids`，`train`/`test` 不交且并集完整；`k <= 0` 或空输入不再除零；`selection="first"` 默认路径不变；R11 测试 `train == ["b","d"]` 仍成立。 |
| F `coverage-gate.js` 核对 | R13 分支（已 rebase 到 main，`9c9224b`）已修 R11 §五 的 `end_of_record` 永不匹配与 `--allow-loss`/`--update-tests` 组合守卫；R13 的 21 + 6 项测试通过。R13 未覆盖的剩余问题（`parseLcov` 去重键未归一化、`--lcov`/`--tests-report`/`--baseline` 目录/不可读路径未捕获）已复现并记录（§二 F），因 R13 未合并且改动区域重叠，本轮不重复修改 `coverage-gate.js`；R11 与 R13 测试在 `--allow-loss=0` 上存在冲突，记录给 Captain 协调。 |
| G 版本与文档 | `validation/__init__.py` `__version__` `1.7.0 → 1.9.0`；新增本文档；`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 由 R12 统一同步（R14 提供要点）。 |
| 测试 | 新增 `scripts/tests/r14-script-fixes.test.js` **6 项**（只新增）与 `validation/tests/test_r14_script_fixes.py` **5 项**（只新增）；既有测试文件零改动。 |
| 版本契约 | 应用版本保持 `6.2.1`；`src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；`dist/core`/`dist/web` SHA-256 清单与 scientific SHA-256 `0d246a8d…` 不变。 |

---

## 二、逐项修复

### A. `scripts/lib/xlsx-reader.js` 缺失单元格判空

- **证据（R11 §五 #3）**：`worksheetRecords` 原代码：
  ```js
  const cell = sheet.getCell(`${columnNumberToName(column)}${row}`);
  record[header] = cell?.value ?? null;
  if (cell?.value !== null && cell?.value !== "") hasValue = true;
  ```
  缺失单元格时 `cell` 为 `undefined`，`cell?.value` 为 `undefined`；`undefined !== null` 与 `undefined !== ""` 均为真，导致「表头列有缺失单元格、其余现有单元格全空」的行仍被当作非空记录输出。
- **复现**：表头 `a,b,c`，第 2 行只有 `<c r="A2"/><c r="B2"/>`（C2 缺失），第 3 行 `<c r="A3"/><c r="B3"><v>2</v></c>`，第 4 行只有 A4，第 5 行空行。修复前 `worksheetRecords` 输出 `rowNumber: 2` 与 `rowNumber: 5`（三列全 `null`）；修复后只输出 `rowNumber: 3`（`{a:null,b:2,c:null}`）与 `rowNumber: 4`（`{a:"x",b:null,c:null}`）。
- **修复**：先归一化 `const value = cell?.value ?? null;`，`record[header] = value;`，仅当 `value !== null && value !== ""` 时置 `hasValue`。
- **影响面**：只影响缺失单元格的判空；现有夹具（含 R11 的 `SHEET_XML` 第 5 行全空单元格）输出不变；`xlsx-import.test.js` 与 R11 `xlsx-reader` 契约测试全过。
- **回归测试**：`scripts/tests/r14-script-fixes.test.js` 第 1 项。

### B. `isMain` realpath（3 个脚本）

- **证据（R11 §五 #4）**：`scripts/licence-deadline.js:124`、`scripts/benchmarks/claims-ledger.js:387`、`scripts/benchmarks/deposit-structure.js:478` 直接比较 `process.argv[1]` 与 `fileURLToPath(import.meta.url)`。macOS 经 `/tmp` 或 `/var` 符号链接绝对路径调用时，`process.argv[1]` 是符号链接路径而 `import.meta.url` 是真实路径，比较为假 → 静默退出 0、无输出。
- **复现**：`ln -sf .../licence-deadline.js /tmp/r14-licence-link.js && node /tmp/r14-licence-link.js` → 无输出、exit 0；直接调用输出 `licence deadline: not scheduled…`。`claims-ledger.js --check` 与 `deposit-structure.js --check` 同样静默退出 0。
- **修复**：引入 `realpathSync`；每个脚本加 `isMainModule()` helper：`process.argv[1]` 缺失返回 false，`try { return realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url)); } catch { return false; }`；正常调用/导入/符号链接调用均正确，`process.argv[1]` 不存在时不会在 import 时抛 ENOENT（实测 `node -e "process.argv[1]='/nonexistent/r14.js'; import(...)"` 正常）。
- **影响面**：正常调用与作为模块导入的行为不变；`licence-deadline.test.js`、`claims-ledger.test.js`、`deposit-structure.test.js` 与 R11 契约/CLI 测试全过。
- **回归测试**：`scripts/tests/r14-script-fixes.test.js` 第 2–4 项（licence-deadline 临时夹具、claims-ledger 真实脚本符号链接、deposit-structure 合成 XLSX 夹具 + 符号链接 `--check`）。
- **同类未改**：`scripts/benchmarks/validate-bw25113-expanded.js`、`scripts/coverage-gate.js`、`scripts/acquire-figshare-bw25113.js`、`scripts/extract-figshare-bw25113.js` 使用 `path.resolve(process.argv[1])` 的同类写法；R11 §五 未列、且 `coverage-gate.js` 与 R13 改动重叠，本轮不改，记录为后续候选。

### C. benchmark 等号选项（7 个脚本）

- **证据（R11 §五 #5）**：`time-weighted-band.js`、`prediction-band-coverage.js`、`conformal-cross-condition.js`、`conformal-marginal-coverage.js`、`conformal-round-aware.js`、`conformal-round-transfer.js`、`conformal-selection-transfer.js` 的本地 `optionValue` 只认空格形式；`assertKnownOptions` 接受 `--replicates=20` 等，但 `optionValue` 返回 `null` 并回退默认值（1000/2000/20000 等）。
- **复现**：`time-weighted-band.js --replicates 1` 0.24 s 退出 1（参数校验）；`--replicates=1` 5 s 超时仍在跑默认 2000 重复。
- **修复**：本地 `optionValue` 先查 `--name=value` 形式，再查 `--name value`；两种形式都拒绝空值、缺值与以 `--` 开头的值，抛 `${name} requires a value.`。`assertKnownOptions` 与 `resolveFileOption` 已支持 `=` 形式，无需改动。
- **影响面**：默认值、数值校验、空格形式与默认输出不变；R11 的 7 脚本 CLI 测试全过。
- **回归测试**：`scripts/tests/r14-script-fixes.test.js` 第 5 项，覆盖 7 个脚本的 `--replicates=`、`--source-conditions=`、`--target-curves=`、`--test-curves=`、`--calibration-replicates=`、`--future-replicates=` 与 `--json-out=`，并验证空值 `--replicates=` 报错。

### D. `scripts/serve-static.js` 符号链接逃逸

- **证据（R11 §五 #6）**：`safePath` 只做词法校验（`resolve` + 前缀），root 内符号链接可指向 root 外；`stat`/`createReadStream` 跟随符号链接。
- **复现**：临时 site 内 `escape.txt -> ../secret.txt`，请求 `/escape.txt` 返回 `200` 与 `SECRET`。
- **修复**：
  - `root` 解析后取 `realRoot = await realpath(root)`；
  - `isInside(base, candidate)` 处理 `base` 为 `/` 的边界；
  - `safePath` 改为 async：词法校验后对存在的候选路径 `realpath`，要求仍在 `realRoot` 内；缺失路径返回候选交给 `stat` 产生 404；
  - 目录 `index.html` 解析后再次 `realpath` 并校验 `realRoot`；逃逸返回 400 `Invalid path`。
- **影响面**：既有路由、MIME、query、编码空格、目录 index、HEAD 404、路径逃逸、405、SIGTERM 等测试全过；root 内符号链接仍可服务；缺失文件仍 404。
- **回归测试**：`scripts/tests/r14-script-fixes.test.js` 第 6 项，覆盖文件符号链接逃逸、目录符号链接逃逸、目录 `index.html` 符号链接逃逸、root 内文件/目录符号链接正常服务、缺失文件 404、空目录 404。

### E. `validation/accuracy/k_shot_prediction.py` spread 测试集污染

- **证据（R11 §五 #7）**：`select(unit_ids, k, mode)` 的 `chosen` 是整数下标集合，`test = [unit_id for unit_id in unit_ids if unit_id not in chosen]` 用字符串 id 与整数集合比较，`test` 恒等于全部 `unit_ids`（训练曲线留在测试集）。
- **复现**：`select(["a","b","c","d","e"], 2, "spread")` 返回 `(["b","d"], ["a","b","c","d","e"])`；期望 `test == ["a","c","e"]`。
- **修复**：`test = [unit_ids[index] for index in range(len(unit_ids)) if index not in chosen]`；`k <= 0 or not unit_ids` 返回 `([], list(unit_ids))`，避免 `len(unit_ids) / k` 除零。
- **影响面**：`selection="first"` 的 headline 路径不变；R11 测试 `train == ["b","d"]` 仍成立；`data/derived/accuracy-k-shot.json` 不重生成（`data/` 红线），其 `robustness` 段仍为旧 spread 结果，待 Captain 批准后重算并更新 `accuracy-baseline.json`；`accuracy-baseline.test.js` 比较的是已提交 artifact 与 baseline，仍通过。
- **回归测试**：`validation/tests/test_r14_script_fixes.py` 5 项（spread 分区、其他尺寸、k=0/空输入、first 不变、版本 1.9.0）。

### F. `scripts/coverage-gate.js` 核对与剩余问题

- **R13 已修（核对通过）**：R13 分支 `9c9224b`（已 rebase 到 main）修复了 R11 §五 #1 `end_of_record` 永不匹配（改为先处理 `line === "end_of_record"`，重复记录双向 max 合并）与 #2 `--allow-loss` + `--update-tests` 组合守卫不可达（守卫前移到所有分支之前）；并新增参数校验、`--tests-report` 缺失/不可解析退出 2、`--allow-loss` 保留 `expectedTests`/`unloadedFiles` 只缩不增/拒绝零损失/计入目录损失、`--update` 保留字段/拒绝未完成、`--update-tests` 拒绝下调、`stale-unloaded-allowlist` 警告、未完成运行跳过 zero/new-unloaded 等。R13 分支上 `coverage-gate.test.js`（21 项）+ `r13-gate-hardening.test.js`（6 项）共 **27 passed**。
- **R13 未覆盖的剩余问题（已复现，未在 R14 修改）**：
  1. `parseLcov` 的 `files` 键未归一化：`SF:./src/analysis/metrics.js` 与 `SF:src/analysis/metrics.js` 被当作两个文件，`aggregate` 得到 `files: 2`、`branchesFound: 4`、`branchesHit: 2`（应为 1/2/1）；绝对路径 + 相对路径同样重复；`././src/...` 的 `directoryOf` 返回 `null`。R13 的 `normalize` 只用于 `directoryOf`/`aggregate`/`loaded`，未用于 `parseLcov` 去重键；per-file baseline Map 的 last-wins 与 aggregate 不一致，`loaded` 归一化后可能误报 `new-unloaded-file`。建议在 R13 分支的 `parseLcov` 中 `const name = normalize(line.slice(3));`，并把 `normalize` 的前导 `./` 处理扩展为 `/^(?:\.\/)+/u`。
  2. `--lcov` / `--tests-report` / `--baseline` 指向目录、不可读路径或坏 JSON 时未捕获读取错误：`--tests-report <dir>`、`--lcov <dir>`、`--baseline <dir>` 抛出未处理 `EISDIR`（exit 1 栈），`--baseline` 坏 JSON 抛 `SyntaxError`，`--lcov` 无权限抛 `EACCES`；期望明确消息退出 2。建议在 `main()` 读取前用 `statSync(path).isFile()` 校验并捕获 `readFile`/`JSON.parse` 错误。
  3. `--update` 不校验 `jitter`/`margin`：`--update --jitter abc` 写 `jitter: null`，`--margin -1` 写 `-1`；report 路径才校验非负，坏基线后续会 exit 2 或 null 静默回退 0。
  4. `parseTestSummary` 缺失 `fail`/`cancelled` 时按 0 处理：仅含 `ℹ tests 725 / ℹ pass 725` 的 report 可被 `--update-tests` 当作完整运行记录并写入 `expectedTests 725`。
  - 未在 R14 落地原因：R13 尚未合并，且上述问题与 R13 的 `parseLcov`/`main()` 改动区域重叠；在 main-based `r14-fixes` 上重复修改会与 R13 冲突。建议 R13 合并后由 R15 或 R13 后续提交处理。
- **跨轮测试冲突（记录，不改任何一方测试）**：R11 `r11-coverage-gate.test.js` 期望 `--allow-loss=0` 无损失时 exit 0 并记录零损失 allowance；R13 `r13-gate-hardening.test.js` 期望 exit 2（`no branch hits were lost`）。此外 R11 的删除文件测试 deepEqual `lossAllowances[1]` 不含 `directories` 键，而 R13 在 allowance 中新增 `"directories": []`，即使 exit 0 也会失败。两者基于同一 main 基线，合并时需 Captain 协调；R14 不依赖该行为。
- **R13 同类 isMain**：R13 `coverage-gate.js:882` 仍为 `path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)`，符号链接调用静默 exit 0；与 R14 的 3 个脚本同类，留给 R13 后续或 R15。

### G. 版本与文档

- `validation/__init__.py`：`__version__` `1.7.0 → 1.9.0`（R10 待合并分支已升 `1.8.0`；合并顺序 R10 → R14，或 R14 rebase 后保持 `1.9.0`）。
- 新增 `docs/archive/rounds/R14-optimization.md`（本文档）。
- `docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 由 R12 统一同步；R14 要点：验证程序 1.9.0；新增 R14 文档；新增 6 项 JS + 5 项 Python 测试；修复 A–E；R13 核对与剩余问题记录。

---

## 三、测试与验收

- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`）：`npm test` → **985 pass / 0 fail / 2 skipped**（987 tests；745.1 s / 12m25s；起始负载 9.16，结束负载 24.14；`~/.capy/work/r14/after-npm-test.log`）。基线 979 pass + 2 skipped（981 tests）；新增 6 项 JS 测试。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：`pytest validation -q` → **266 passed**（197.59 s / 3m17s；起始负载 23.73，结束负载 13.67；`~/.capy/work/r14/after-pytest.log`）。基线 261 passed（R09 后）；新增 5 项 Python 测试。
- 新增测试单独运行：`node --test scripts/tests/r14-script-fixes.test.js` → **6 pass / 0 fail**（2.8 s）；`pytest validation/tests/test_r14_script_fixes.py -q` → **5 passed**（0.06 s）。
- R11 兼容性（从 R11 分支 `133f356`（含 `dfdde66` 测试提交）提取测试到临时文件运行，不改既有测试）：`r11-coverage-gate.test.js` **14 pass**；`r11-scripts-contract.test.js` 的 xlsx/licence/serve-static **8 pass**（14 skipped by pattern）；`r11-benchmarks.test.js` 的 benchmark CLI + deposit-structure CLI **3 pass**（11 skipped by pattern）；`test_r11_accuracy_properties.py -k k_shot` **4 passed**（17 deselected）。
- R13 核对（在 `worktrees/r13` @ `9c9224b` 运行）：`coverage-gate.test.js` + `r13-gate-hardening.test.js` → **27 pass / 0 fail**（21 + 6）。
- `paper_number_check.py --root ~/.capy/work/r08/r07-evidence/inspection` → 通过（exit 0，`all manuscript number checks passed`；`after-paper-check.log`）。
- `npm run check:version` → 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0；`after-check-version.log`）。
- `npm run check:syntax` → 通过（226 个 JS 文件；`after-check-syntax.log`）。
- `npm run build:core && npm run build:web && npm run audit:release` → 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 91 文件；Core 7.32 MiB / Web 7.89 MiB；`dist/core` 73 文件 / 7,679,483 B、`dist/web` 107 文件 / 8,275,190 B，与 R11/R13 基线一致；`after-build.log`、`after-audit-release.log`）。
- k-shot 默认路径核对：`k_shot_prediction.py --json-out /tmp/r14-kshot.json` 与已提交 `data/derived/accuracy-k-shot.json` 比较：`results_equal True`（`selection="first"` headline 逐字节相同），`robustness_equal False`（spread 修复后 k=2 test 长度 12 → 10，train 不变）；`after-kshot.log`。

---

## 四、前后基准对比

同一设备、同一命令、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ `cbd94d2`） | 改动后（`r14-fixes`） | 说明 |
| --- | --- | --- | --- |
| `npm test`（Node 20.19.0） | 979 pass / 0 fail / 2 skipped（981 tests） | **985 pass / 0 fail / 2 skipped**（987 tests，745.1 s） | 新增 6 项 JS 测试；耗时受共享负载影响（峰值 ~155） |
| `pytest validation -q` | 261 passed（R09 后） | **266 passed**（197.59 s） | 新增 5 项 Python 测试 |
| 新增测试文件 | 0 | 2（JS 1 + Python 1） | 11 项（6 + 5），只新增 |
| `paper_number_check.py` | 通过 | 通过（exit 0） | 论文数值未改 |
| `check:version` | 通过 | 通过 | 应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0 |
| `check:syntax` | 通过 | 通过（226 个 JS 文件） | 新增测试文件计入 |
| `audit:release` | 通过（scientific SHA-256 `0d246a8d…`） | 通过（scientific SHA-256 `0d246a8d…` 不变；Markdown 91 文件） | 新增 `docs/archive/rounds/R14-optimization.md` |
| `dist/core` | 73 文件 / 7,679,483 B | 73 文件 / 7,679,483 B | 与 R11/R13 基线一致 |
| `dist/web` | 107 文件 / 8,275,190 B | 107 文件 / 8,275,190 B | 与 R11/R13 基线一致 |
| k-shot `results`（first） | — | `results_equal True` | 默认 headline 逐字节不变 |
| k-shot `robustness`（spread） | — | `robustness_equal False`；k=2 test 12 → 10 | 修复 spread 测试集污染；`data/` 未重生成 |

---

## 五、红线核对

- `git diff --name-only`：仅 `scripts/`（12 文件）、`validation/__init__.py`、`validation/accuracy/k_shot_prediction.py`、新增 `docs/archive/rounds/R14-optimization.md`、`scripts/tests/r14-script-fixes.test.js`、`validation/tests/test_r14_script_fixes.py`；无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/datasets/` 改动。
- 既有测试文件零改动（只新增 2 个测试文件）；未改既有测试阈值/断言。
- 应用版本 6.2.1 不变；验证程序 1.9.0；`dist/core`/`dist/web` 哈希与 scientific SHA-256 不变。
- 未安装软件；未 push；本地分支 `r14-fixes` 待 Captain 批准。
- 3 个只读子代理（A/B/C）已创建；A 完成复现核对，B/C 仍在运行/等待；A 的发现已并入本文档 §二 F。

---

## 六、风险与后续

1. **R13 尚未合并**：R14 基于 main `cbd94d2`，未包含 R13 的 `coverage-gate.js` 修复；R13 合并后 R14 需 rebase（R14 只改 `scripts/`、`validation/`、`docs/`，与 R13 的 `coverage-gate.js` 无重叠；若后续在 R13 上补 coverage-gate 剩余问题，需在 R13 合并后处理）。
2. **R11/R13 `--allow-loss=0` 测试冲突**：R11 期望 exit 0 并记录零损失 allowance，R13 期望 exit 2（`no branch hits were lost`）；R14 不改任何一方测试，需 Captain 协调。
3. **R10 版本 1.8.0**：R14 已升 `1.9.0`；合并顺序 R10 → R14，或 R14 rebase 后保持 `1.9.0`。
4. **k-shot robustness artifact**：`data/derived/accuracy-k-shot.json` 的 `robustness` 段仍为旧 spread 结果（train/test 重叠）；R14 按 `data/` 红线不重生成；需 Captain/用户批准后重算并更新 `data/derived/accuracy-baseline.json`。
5. **xlsx-reader 下游**：修复后缺失单元格行会被跳过；若重跑 `build-cross-condition-panel.js`/`extract-figshare-bw25113.js`/`validate-bw25113-expanded.js`，行数可能变化；本轮未重生成 `data/`，现有测试通过。
6. **R12 文档同步**：`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 仍写 `1.7.0`；R14 未改（R12 认领），需 R12 同步 `1.9.0` 与 R14 要点。
7. **设备负载**：`npm test` 745.1 s（起始负载 9.16，期间峰值 ~155，结束 24.14）；耗时仅参考，通过计数与逐字节一致性是契约。
8. **子代理**：A 完成；B 完成（发现已并入本文档）；C 因组织并发池排队/等待中；若未完成，报告注明。
9. **coverage baseline expectedTests**：main 基线 977，R11 待合并分支 1050；R14 新增 6 项 JS 测试，CI coverage gate 会报 `tests-exceed-expected` 警告（非失败）；R11 合并后预计约 1056，需一次获批的 `--update-tests` 提交（`data/` 红线）。
10. **k-shot roadmap 文档**：`docs/accuracy-roadmap.md` §2.2 引用旧 spread 数值（如 0.007681/0.004856/0.004626）与排序表述；重算 `accuracy-k-shot.json` 后需同步；`paper/` 未检出 k-shot robustness 数值（grep 无匹配），论文结论暂不受影响。
11. **release-utils `--json-out=` 空值**：`resolveFileOption` 对 `--json-out=` 返回 `""` 并解析到项目根目录，最终写文件 EISDIR；R14 未改 `release-utils.js`（影响所有脚本，建议单独评估）。
12. **serve-static TOCTOU**：`realpath` 校验与 `stat`/`createReadStream` 之间存在竞态；本地 127.0.0.1 开发服务器风险低，彻底修复需 `open`+`fstat`+`O_NOFOLLOW`。
13. **xlsx raw workbooks**：真实 raw workbooks 不在仓库（gitignored），无法在仓库内逐字节验证真实工作簿路径；R11 合成夹具输出不变。
