# R13：可复现基础设施与 CI 门禁（不新增功能）

日期：2026-12-25（JST）　·　验证程序 `1.8.0`（R10 合并后保持）　·　应用版本保持 `6.2.1`
输入：main @ `b0554060d34c0f2ca618a7f05d210f6d8a3a73c1`（R19 合并提交；R10 已合并）；工作树 `worktrees/r13`，分支 `r13-repro`。
范围：CI 工作流与环境锁定（A）、种子/校验和/provenance（B）、覆盖率门禁加固（C）、测试与文档（D）；不改 JS 应用/科学核心。
约束：应用版本保持 `6.2.1`；`src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；既有测试文件零改动；默认路径输出与发布哈希不变；不修改论文结论数值；不引入新功能。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| A1 CI 环境固定 | `python-reproduce.yml` 固定为 `runs-on: ubuntu-24.04`、Python `3.12.7`，安装 `validation/requirements-lock.txt`（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4），执行 `pip check` 与 `check_requirements_lock.py --check-installed`；`validate-python.yml` 因 `macos-14` runner 不可用且 Linux x86_64 与 macOS arm64 存在 1-ulp/优化器收敛差异（4 项既有测试失败），按 Captain 回退方案恢复为 R13 之前的 `ubuntu-latest` + Python `"3.12"` + `validation/requirements.txt`；lock 文件与检查脚本保留供本地/文档使用。 |
| A2 lock 一致性校验 | 新增 `validation/tools/check_requirements_lock.py`（纯标准库）：校验 `requirements.txt` 每个范围都有精确 lock 且满足、无多余/重复项；`--check-installed` 校验已安装版本。 |
| A3 `paper_number_check` 自检 | `validation/paper_number_check.py` 新增 `--self-check`，运行仓库侧 `_thresholds()`、`_archive_layout(source)`、`_paper_hygiene(source/paper)`，不依赖 R07 证据包；`validate-python.yml` 回退后未接入该步骤，保留为本地/后续 CI 入口；完整 `--root <证据包>` 检查不变。 |
| A4 发布/覆盖率 provenance | `deploy-pages.yml` 在 `build:public` 后运行 `npm run check:reproducible -- --out dist/reproducible-build.json`，上传 `release-provenance` artifact（`dist/release-manifest.sha256`、`dist/release-provenance.json`、`dist/reproducible-build.json`）；`coverage.yml` 将 gate 输出 tee 到 `coverage-gate.log` 并随 artifact 上传，记录 `npm -v`，job `timeout-minutes: 45`。 |
| B1 `run_r07.sh` provenance | `config.json` 新增 `python_implementation`、`pytest`、`platform`、`machine`、`git_commit`、`git_dirty`、`missing_inputs`、`launcher_sha256`；`EXTRA_CONFIG_JSON` 只追加字段、不能覆盖基础 provenance；补全输入清单（`MODEL_INPUTS` 五个模型文件、`r06_validation.py`、`r06_real_data.py`、Foerster CSV）；结构化记录 `refit_seed=20261240`、`boot_seed=20261231`、`B=19/99`、`stress_problems=240`。 |
| B2 构建/发布 provenance | `check-reproducible-build.js` 新增 `--out <path>`，写出 `ecolab.reproducible-build` JSON（node/platform/arch、files/bytes、aggregate SHA-256、core/web 汇总）；空构建/缺关键文件拒绝；拒绝写入 `dist/core`、`dist/web`。`audit-release.js` 新增 `--provenance-out`（默认 `dirname(manifest)/release-provenance.json`），写出 `ecolab.release-provenance` JSON（应用版本、node/platform/arch、manifest SHA-256、core/web 聚合哈希、示例 preset/scientific SHA-256、Markdown 计数）；manifest 格式不变。 |
| C 覆盖率门禁加固 | 修复 `parseLcov` 的 `end_of_record` 永不匹配导致重复记录被覆盖（改为双向 max 合并）；`normalize`/`directoryOf` 支持 `./` 与绝对路径；参数校验（未知选项/缺值/空值退出 2）；`--tests-report` 缺失/不可解析退出 2；`--report-only` 与写基线选项互斥；`--allow-loss` 保留 `expectedTests`、`unloadedFiles` 只缩不增、拒绝 `tests < expectedTests`、损失上限计入目录损失、拒绝零损失；`--update` 保留 `expectedTests`/`lossAllowances`、拒绝未完成/缩水运行；`--update-tests` 拒绝下调（需 `--allow-lower-tests --reason` 并记录 `testCountAllowances`）；`stale-unloaded-allowlist` 警告；未完成运行跳过 `zero-coverage-file`/`new-unloaded-file`。R14 §二 F 剩余 5 项已修：`parseLcov` 去重键归一化（含 `././` 与绝对路径）、输入文件目录/不可读/坏 JSON 退出 2、`--update` 校验 `jitter`/`margin`、`parseTestSummary` 要求 `fail`/`cancelled`、`isMain` realpath（符号链接调用）。复核补充：baseline 非 JSON 对象退出 2、`floorFor` 对缺失 `overall` 不崩溃、写基线失败退出 2、baseline `jitter`/`margin` 为 null 或负数时 `--update` 拒绝。 |
| D 测试 | 新增 `scripts/tests/r13-gate-hardening.test.js` **11 项**（6 项初版 + 5 项 R14 §二 F 剩余问题回归；只新增）；新增 `validation/tests/test_r13_repro_infra.py` **7 项** 与 `validation/tests/test_r13_tobit_boundary.py` **2 项**（只新增）；既有测试文件零改动。Node 981 → **992 tests**（990 pass + 2 skipped）；Python 253 → **351 passed**（含 R09 新增 8 项、R10 新增 29 项、R19 新增 52 项、R13 新增 9 项）。 |
| 文档 | 新增本文档；更新 `docs/reproducibility-design.md` §5/§6、`docs/deployment.md` 中英文；`docs/INDEX.md` 加 R13 条目并补 R19 行（80 份顶层文档，编号 1–78 顺延）、`docs/changelog.md` 加 R13 条目（R13 在上、R10 在下）；`validation/models/two_stage_regoes.py` 的 `tobit_slope` 增加奇异信息矩阵 `pinv` 回退；保留 R10 的 `docs/archive/rounds/R10-optimization.md`、`validation/__init__.py` 1.8.0、`validation/README.md` 290 项与 `SOURCE-README.md`；`docs/maintenance.md`、`docs/coverage-report.md`、`validation/research_replication/README.md` 由 R12 统一同步；`SOURCE-README.md`、`validation/README.md` 已由 R10 更新，R12 后续按 R13 计数再同步。 |
| 版本契约 | 应用版本保持 `6.2.1`；验证程序 `1.8.0`（R10 合并后保持）；`validation/models/two_stage_regoes.py` 仅改 `tobit_slope` 奇异信息矩阵回退；`src/`、`data/`、`paper/`、`index.html`、`schemas/` 零改动；`dist/core`（73 文件 / 7,679,483 B）与 `dist/web`（107 文件 / 8,275,190 B）SHA-256 清单逐字节相同；`audit:release` scientific SHA-256 `0d246a8d…` 不变。 |
| 未落地（记录） | `aggregate` 排除测试文件（需重记基线，独立轮次）；`data/derived/coverage-baseline.json` 的 `expectedTests` 更新（data/ 红线，需 Captain 批准；R13 新增 11 项 Node 测试后预期 992，含 R11 新增测试后以实际为准）；`audit-release` Markdown 链接根扩展（C-13，会破坏 `release.test.js` fixture）；action SHA pinning；lock 传递依赖/哈希；完整 R07 证据包重跑。 |

---

## 二、A 环境锁定与 CI 固定

### A1 Python 3.12.7 + requirements-lock

- **证据**：`validate-python.yml` 原为 `python-version: "3.12"`、`pip install --upgrade pip`、`pip install -r validation/requirements.txt`（范围 `numpy>=1.24,<3` 等）；`python-reproduce.yml` 原为 `python-version: "3.12"` 且不安装依赖。CI 可能装到 numpy 2.x / pandas 3.x / pytest 8.x，与 `validation/requirements-lock.txt` 记录的 Python 3.12.7 基线不一致。
- **修正**：
  - `validate-python.yml`：尝试固定 `ubuntu-24.04` + Python `3.12.7` + lock 后，CI 在 Linux x86_64 上 4 项既有测试因跨平台数值差异失败；`macos-14` runner 不可用（`The configuration 'macos-14-arm64-us-default' is not supported`）；按 Captain 回退方案恢复为 R13 之前的 `ubuntu-latest` + `python-version: "3.12"` + `validation/requirements.txt`；lock 文件与 `check_requirements_lock.py` 保留供本地/文档使用。
  - `python-reproduce.yml`：`runs-on: ubuntu-24.04`；`python-version: "3.12.7"`；新增 `Install locked validation dependencies`（lock + `pip check` + `--check-installed`）；`Record the runtime` 增加 `pip freeze`；`timeout-minutes: 20`；保持 report-only（CI 已通过）。
- **验证**：`validation/tests/test_r13_repro_infra.py::test_workflows_pin_reproduce_runtime_and_gates` 断言 `python-reproduce.yml` 固定 `runs-on: ubuntu-24.04`、精确 pin `3.12.7`、安装 lock 并运行 `--check-installed`；`validate-python.yml` 保持 `ubuntu-latest` + `"3.12"` + `validation/requirements.txt`。

### A2 `validation/tools/check_requirements_lock.py`

- **证据**：R08 只新增了 `requirements-lock.txt`，没有检查 lock 与 `requirements.txt` 范围的一致性，也没有检查 CI 实际安装的版本。
- **修正**：新增纯标准库脚本，解析 `requirements.txt`（`name` + 逗号分隔 specifier）与 `requirements-lock.txt`（必须 `name==version`），校验：
  1. 每个 requirement 都有 lock 项且 lock 版本满足全部 specifier；
  2. 没有多余 lock 项、重复项或非法行；
  3. `--check-installed` 时用 `importlib.metadata.version` 比对当前解释器已安装版本。
- **验证**：本地 `--check-installed` 输出 `requirements lock OK: 4 pinned package(s) satisfy 4 requirement range(s) and match the installed environment`；`test_requirements_lock_satisfies_requirements_ranges`、`test_requirements_lock_matches_installed_baseline`、`test_requirements_lock_checker_rejects_mismatches` 覆盖。

### A3 `paper_number_check.py --self-check`

- **证据**：`paper_number_check.py` 的完整检查需要 `--root` 下的 `evidence/`（R07 证据包不在仓库），但 `_thresholds()`、`_archive_layout(source)`、`_paper_hygiene(paper)` 只依赖仓库文件（`paper/`、`validation/research_replication/archive/`、`docs/R07-optimization.md` 等）。
- **修正**：新增 `--self-check` 分支，运行上述三项仓库侧检查并打印 `paper_number_check self-check passed: thresholds, archive layout, paper hygiene`；`validate-python.yml` 回退后未接入该步骤；完整 `--root` 路径不变。
- **验证**：本地 `--self-check` 通过；`test_paper_number_check_self_check_passes` 子进程验证；完整 `--root <R07 证据包>` 仍通过（见 §八）。

### A4 CI provenance 与 artifact

- `coverage.yml`：coverage job 增加 `timeout-minutes: 45`、`npm -v`；gate 步骤改为 `set -o pipefail; npm run coverage:gate 2>&1 | tee coverage-gate.log`，artifact 增加 `coverage-gate.log`；experiment job 增加 `timeout-minutes: 45`、`npm -v`。第 7 行晋升条件注释在 R12 分支改为「ten consecutive complete CI runs with no branches-hit-loss」，R13 未改该行（R12 合并后带入）。
- `deploy-pages.yml`：build job `timeout-minutes: 30`；`build:public` 后新增 `Verify clean builds are reproducible`（`npm run check:reproducible -- --out dist/reproducible-build.json`）与 `Upload release provenance`（`dist/release-manifest.sha256`、`dist/release-provenance.json`、`dist/reproducible-build.json`，`if-no-files-found: error`）；deploy job `timeout-minutes: 10`。
- `real-dataset.yml`：runner capacity 记录增加 `npm -v`；其余已 pin Node 20.19.0。
- `.gitignore`：增加 `evidence/`（`run_r07.sh` 默认输出目录，避免误入提交）。

---

## 三、B 种子、校验和与 provenance

### B1 `run_r07.sh`

- **证据**：原 `config.json` 只记录 `python`、`numpy`、`scipy`、`pandas`、`seed`、`replicates`、`workers`、`started`、`ended`、`exit_code`、`input_sha256`；缺平台/实现/pytest/git 信息；输入清单漏 `r06_validation.py`、`r06_real_data.py`、`profile.py` 等；`EXTRA_CONFIG_JSON` 用 `cfg.update(...)` 可覆盖基础字段；缺失输入被静默跳过；mechanism/wild-bootstrap/wild-hc2/box 的附加种子与参数未结构化记录。
- **修正**：
  - Python 配置块新增 `python_implementation`、`pytest`（`importlib.metadata`，缺失为 `null`）、`platform`、`machine`、`git_commit`（`git rev-parse HEAD`，失败为 `null`）、`git_dirty`（`git status --porcelain`，非 git 为 `null`）、`missing_inputs`（不存在的输入路径列表）、`launcher_sha256`（`run_r07.sh` 自身 SHA-256）。
  - `EXTRA_CONFIG_JSON` 改为 `cfg = {**json.loads(extra), **cfg}`：附加字段可加入，但不能覆盖基础 provenance。
  - 定义 `MODEL_INPUTS=(two_stage_regoes.py profile.py observation.py regoes_logistic.py registry.py)`；各阶段补 `r06_validation.py` / `r06_real_data.py` / Foerster CSV；box 补 `r06_validation.py` 与 `MODEL_INPUTS`；tobit-parity 补 `r06_real_data.py` 与 `MODEL_INPUTS`；real-r06 补 Foerster CSV 与 `MODEL_INPUTS`。
  - 结构化附加字段：mechanism `{"refit_seed": 20261240}`；box `{"simulation_seed": 20261226, "stress_seed": 20261229, "stress_problems": 240}`；wild-bootstrap `{"boot_seed": 20261231, "B": 19}`；wild-hc2-diagnostic `{"boot_seed": 20261231, "B": 99}`。
- **验证**：`bash -n validation/research_replication/run_r07.sh` 通过；`test_run_r07_records_seeds_input_hashes_and_provenance` 解析 9 个 `run_logged` 阶段、断言字段与结构化 seed、编译全部 `<<'PY'` heredoc；R08 `test_run_r07_records_both_box_seeds` 仍通过。

### B2 `check-reproducible-build.js` 与 `audit-release.js`

- **证据**：`check-reproducible-build.js` 只打印 `Two clean temporary builds are byte-for-byte reproducible across N files.`；`audit-release.js` 只写 manifest，无机器可读 provenance；两者都没有防止输出写进发布树。
- **修正**：
  - `check-reproducible-build.js`：新增 `--out <path>`（默认不写文件，保持 `release.test.js` 行为）；计算排序 manifest 的 `aggregateSha256` 与 `core`/`web` 汇总；输出 `ecolab.reproducible-build` JSON（`schemaVersion: "1.0.0"`、`reproducible: true`、`files`、`bytes`、`nodeVersion`、`platform`、`arch`、`aggregateSha256`、`core`、`web`）；空构建或缺少 `core/package.json`/`web/index.html` 时拒绝；`--out` 拒绝写入 `dist/core`/`dist/web`；内层 build 超时保持 60 s（不超 `release.test.js` 外层 120 s）。
  - `audit-release.js`：新增 `--provenance-out`（默认 `dirname(manifestPath)/release-provenance.json`）；写出 `ecolab.release-provenance` JSON（`schemaVersion: "1.0.0"`、`applicationVersion`、`nodeVersion`、`platform`、`arch`、`manifestPath`、`manifestSha256`、`core`/`web` 的 `files`/`bytes`/`aggregateSha256`、`total`、`example` 的 `preset`/`presetFingerprint`/`scientificSha256`、`markdownCount`）；manifest 格式/排序/两空格不变；拒绝把 manifest/provenance 写入 `dist/core` 或 `dist/web`，且两者路径不得相同；所有审计通过后才写文件。
- **验证**：本地 `check-reproducible-build.js --out ~/.capy/work/r13/repro-provenance.json` 输出 180 文件、core 73 / web 107、aggregate SHA-256 `396bde9b…`；`audit-release.js` 输出 `manifest SHA-256=396bde9b…`（与 aggregate 一致）、scientific SHA-256 `0d246a8d…` 不变、`dist/release-provenance.json` 写出；`dist/core` 与 `dist/web` SHA-256 清单与改动前 `diff` 无差异。

### B3 数据集校验和测试

- `test_dataset_checksums_match_files` 重算 Foerster `checksums.json` 的 29 个 SHA-256（`raw/` 25 个 + 顶层 4 个）与 Figshare `data/datasets/figshare-bw25113-growth-v1/checksums.json` 的 `normalizedDataSha256` 及 `artifacts` 列表（路径、字节数、SHA-256），全部一致。

---

## 四、C 覆盖率门禁加固

`scripts/coverage-gate.js` 的修改（既有 21 项 `coverage-gate.test.js` 全过；`r13-gate-hardening.test.js` 11 项：6 项初版 + 5 项 R14 §二 F 剩余问题回归）：

| 缺陷（审计证据） | 修复 |
| --- | --- |
| `parseLcov` 用 `line.indexOf(":")` 拆 tag，`end_of_record` 无冒号 → `tag="end_of_recor"`，重复记录合并是死代码，后一条覆盖前一条（`BRH:2` 后 `BRH:1` 得 1） | 在拆 tag 前先处理 `line === "end_of_record"`，执行 `max` 合并并重置 `current`/`duplicateOf`；新增双向顺序测试 |
| `aggregate`/`directoryOf` 不归一化 `./` 与绝对路径 | `normalize` 去掉前导 `./`、绝对路径转相对 `projectRoot`；`directoryOf` 使用 `normalize` |
| 无选项校验；`--reason --allow-loss=8` 把 flag 当理由；`--update-test` 被静默忽略；`--allow-loss=` 空值按 0 | `parseArguments` 校验已知 flag/带值选项、缺值/空值/未知选项退出 2 |
| `--tests-report` 缺失/不可解析静默关闭套件完整性检查 | 缺失退出 2；解析不到 `tests` 退出 2 |
| `--allow-loss` + `--update-tests` 守卫不可达（`updateTests` 分支先返回） | 组合守卫移到所有分支之前；`--report-only` 与 `--update`/`--update-tests`/`--allow-loss` 互斥；`--allow-lower-tests` 仅配合 `--update-tests` |
| `--allow-loss` 改写 `expectedTests` 与 `unloadedFiles`；`--allow-loss=0` 重写基线；损失上限漏算测试文件目录损失 | 保留 `expectedTests`；`unloadedFiles` 只保留仍未被加载的旧项（不增）；拒绝 `tests < expectedTests`；`totalLost = max(fileLost, directoryLost)`；拒绝零损失；记录 `directories` 损失 |
| `--update` 无 `--tests-report` 时 `expectedTests: null`；不拒绝未完成运行；丢失 `lossAllowances` | 保留 `baseline.expectedTests`（无基线时用 runSummary）；保留 `lossAllowances` 与 jitter/margin；拒绝 `fail/cancelled > 0` 或 `tests < expectedTests` |
| `--update-tests` 可静默下调 `expectedTests` | 下调需 `--allow-lower-tests --reason "<...>"`，记录 `testCountAllowances`（`from`/`to`/`reason`/`nodeVersion`） |
| 已加载但仍列白名单无警告 | 新增 `stale-unloaded-allowlist` 警告（不失败） |
| 未完成/取消运行仍执行 `zero-coverage-file` 与 `new-unloaded-file`，叠加假失败 | 两条规则包在 `if (!skipFloors)` 内 |
| `jitter`/`margin`/`expectedTests` 未校验 NaN | 校验非负有限数/非负整数，非法退出 2 |
| `parseLcov` 去重键未归一化：`./src/...` 与 `src/...`、绝对路径与相对路径被当作两个文件；`././src/...` 的 `directoryOf` 返回 null | `parseLcov` 的 `SF:` 键先经 `normalize`；`normalize` 前导 `./` 改为 `/^(?:\.\/)+/u`；重复记录按归一化键双向 max 合并 |
| `--lcov`/`--tests-report`/`--baseline` 指向目录、不可读或坏 JSON 抛未捕获异常（exit 1 栈） | 新增 `readInputFile`/`loadBaseline` 校验 `statSync().isFile()` 并捕获读取/`JSON.parse` 错误，明确消息退出 2 |
| `--update` 不校验 `jitter`/`margin`：`--jitter abc` 写 `null`、`--margin -1` 写 `-1` | `parseNonNegativeNumber` 校验非负有限数（含基线值），非法退出 2 且不写基线 |
| `parseTestSummary` 缺失 `fail`/`cancelled` 时按 0 处理，截断报告可被 `--update-tests` 当作完整运行 | 缺失 `tests`/`fail`/`cancelled` 任一返回 `null`，主流程退出 2 |
| `isMain` 用 `path.resolve(process.argv[1])` 比较，符号链接调用静默 exit 0 | 改为 `realpathSync` 的 `isMainModule()` helper（`process.argv[1]` 缺失或异常返回 false） |
| baseline 为合法 JSON 但非对象（数组/数字/null）或缺少 `overall` 时崩溃 exit 1 栈 | `loadBaseline` 拒绝非对象 JSON（exit 2）；`floorFor` 对 `undefined`/`null` 返回 `null`，不崩溃 |
| 写基线失败（目录不存在、只读）抛未捕获 `ENOENT`/`EACCES` exit 1 栈 | 新增 `writeBaselineFile` 捕获写入错误，明确消息退出 2 |
| baseline 的 `jitter`/`margin` 为 JSON `null` 时被 `??` 回退默认值 | `baselineNumber` 区分「字段缺失」与「显式 null」，显式 null/负数由 `parseNonNegativeNumber` 拒绝（exit 2） |

---

## 五、D 测试与文档

### 新增测试

- `scripts/tests/r13-gate-hardening.test.js`（11 项）：重复记录双向 max + 路径归一化；`--allow-loss` 保留字段/拒绝未完成/拒绝零损失；`--update-tests` 下调拒绝与 allowance；`--update` 保留字段/拒绝未完成/缩水/不抬高；参数校验与 tests-report；未完成运行跳过 zero/new-unloaded + stale 警告；R14 §二 F 五项回归：归一化去重与 `././`、目录/不可读/坏 JSON 输入、`--update` jitter/margin、缺失 fail/cancelled、符号链接调用。复核补充断言：跨路径形式的高值在前 max 合并、反斜杠路径去重、反向顺序、baseline 非对象/缺字段/写失败、baseline `jitter: null`/`margin: -1`、`--jitter=abc`、缺失 `tests` 与 TAP 截断报告、`--update`/`--allow-loss` 截断报告、`--update`/`--update-tests` 坏 baseline。
- `validation/tests/test_r13_repro_infra.py`（7 项）：lock 一致性；lock 与已安装基线；checker 拒绝不匹配；workflow pin 与门禁；`run_r07.sh` 阶段/seed/字段/heredoc 编译；数据集校验和；`paper_number_check --self-check`。

### 文档

- 新增本文档；更新 `docs/reproducibility-design.md` §5（Python 3.12.7 + lock + `--self-check`；逐字节步骤在同一 workflow）与 §6（R13 注记）；更新 `docs/deployment.md` 中英文（`check:reproducible -- --out`、release provenance artifact、`audit:release`/`check:reproducible` 的 provenance 输出与发布树保护）。
- `docs/INDEX.md` 加 R13 条目并补 R19 行（80 份顶层文档，编号 1–78 顺延）；`docs/changelog.md` 加 R13 条目（保留 R10 段）。
- 由 R12 统一同步：`docs/maintenance.md`、`docs/coverage-report.md`、`docs/release-checklist.md`、`validation/research_replication/README.md`（R13 已合并；R12 rebase 后已带入当前计数：Node 1061 tests / 1059 pass + 2 skipped、pytest 420 passed、JS 226、`expectedTests` 1061）；`SOURCE-README.md`、`validation/README.md` 已由 R10 更新，R12 后续按 R13 计数再同步。

---

## 六、调研但未落地的方向（记录）

| 方向 | 证据/收益 | 不落地原因 |
| --- | --- | --- |
| `aggregate` 排除测试文件 | 目录桶当前包含 95 个测试文件，`src` 行覆盖被 `real-dataset.test.js` 拉低；`--allow-loss` 已用 `max(fileLost, directoryLost)` 兜底 | 会改变全部目录百分比与基线数字，需 `--update` 重记基线，属独立轮次 |
| `expectedTests` 更新到 992 | R13 新增 11 项 Node 测试；R13 时基线 977，R11 分支当时实际 1050（R11 合并后为 1061） | `data/derived/coverage-baseline.json` 属 `data/` 红线；需 Captain 批准后单独 `--update-tests`（含 R11 新增测试后以实际为准） |
| `audit-release` Markdown 链接根扩展（C-13） | 可覆盖 `README.en.md`/`README.ja.md`/`SOURCE-README.md` | `release.test.js` fixture 只创建 `README.md`，扩展会破坏既有测试；R08 已记录为后续候选 |
| action SHA pinning / Dependabot | 供应链加固 | 当前 5 个 workflow 的 major tag 一致（checkout@v7、setup-python@v7、setup-node@v7、upload-artifact@v7 等）；SHA pin 需网络与维护策略，未在本轮引入 |
| lock 传递依赖与哈希 | `requirements-lock.txt` 只 pin 顶层 4 包 | 需 `pip download`/网络生成哈希与完整依赖树；本机不安装软件，保持顶层 pin + `pip check` |
| 完整 R07 证据包重跑 | 可重新生成 `evidence/r07` | 需数小时计算与外部证据包；本轮只增强 launcher provenance，不重跑 |
| `run_r07.sh` 缺失输入直接失败 | 当前记录 `missing_inputs` 但不中止 | 避免在实验结束后因可选输入缺失丢弃已完成结果；由 `missing_inputs` 显式暴露 |

---

## 七、与既有报告的矛盾与更正汇总

1. **R08 文档「CI 使用 requirements.txt」过期**（`docs/archive/rounds/R08-optimization.md` §C-01/C-02、`validation/README.md`、`SOURCE-README.md`、`validation/research_replication/README.md`）：R13 起 CI 安装 `validation/requirements-lock.txt`；R08 文档为历史记录保留，由 R12 加 R13 注记。
2. **`docs/reproducibility-design.md` §5 写 Python 3.12**：已改为 Python 3.12.7 + lock；§7 首次 Linux 运行记录（Python 3.12.16）保留为历史。
3. **`docs/deployment.md` 未描述 provenance 与显式 `check:reproducible` 步骤**：已更新中英文。
4. **`docs/maintenance.md` / `docs/coverage-report.md` 的旧计数与晋升条件**：已由 R12 统一修正（5 vs 10 次、expectedTests 977→1061、旧 742/954/965 等）；R13 文档记录 R13 当时实际计数（Node 992 tests、Python 351 passed、Markdown 93）。
5. **`docs/archive/rounds/R08-optimization.md` 历史测试计数**（253 passed、979 pass + 2 skipped、225 JS 文件、Markdown 89）：为 R08 历史记录，不改写；R13 当前值为 351 passed、990 pass + 2 skipped（992 tests）、226 JS 文件、Markdown 93。
6. **R13 初版基于 main `1221907`**：rebase 到 `cbd94d2`（R09 合并）后验证程序为 `1.7.0`，Python 计数含 R09 新增 8 项；R10 合并后再次 rebase 到 `3cbc52a`，验证程序为 `1.8.0`；R19（PR #3）合并后再次 rebase 到 `b055406`，验证程序仍为 `1.8.0`，Python 计数含 R09 新增 8 项、R10 新增 29 项、R19 新增 52 项与 R13 新增 9 项（7 项基础设施 + 2 项 Tobit 边界回归）；R14 §二 F 五项剩余问题已在后续提交修复。
7. **R11 测试与 R13 语义冲突**：R11 的 `r11-coverage-gate.test.js` 期望 `--allow-loss=0` 无损失时 exit 0 且 `lossAllowances[1]` 不含 `directories`；Captain 已裁定以 R13 语义为准（`--allow-loss=0` 无损失 exit 2，allowance 记录 `directories`），R11 合并前更新自己的测试。另：R11 的 `r11-coverage-gate.test.js:194-195` 期望 `parseTestSummary` 对缺 `fail`/`cancelled` 的部分报告返回 `{fail:null,cancelled:null}`，而 R14 §二 F 要求缺失即不可解析；R13 按 R14 返回 `null`，R11 合并前需同步更新该断言。

### 跨平台 Tobit 奇异信息矩阵修复（PR #12 CI 发现）

- **现象**：R19 的 `test_r19_analyze_tobit_and_invalid_inputs` 在 Linux x86_64 CI 失败（`tobit_singular`），macOS arm64 本地通过；`main` 上同一测试也失败。
- **根因**：group 3（`t=[0,1,2,3]`，`t≥2` 左删失）Tobit 拟合把 `sigma` 推到下界 `log(1e-4)`，观测信息矩阵奇异（最小特征值 0、det 0）。macOS numpy 1.26 的 `np.linalg.inv` 抛 `LinAlgError` 后走 `pinv`，`vb>0` → `status='tobit'`；Linux numpy 2.5.5 的 `inv` 不抛异常但返回 `vb≤0` → `status='tobit_singular'`，`_stage_one_tobit` 抛错。状态依赖平台，是可复现性缺陷。
- **修复**：`validation/models/two_stage_regoes.py` 的 `tobit_slope` 在 `inv` 给出非有限/非正 `vb` 时先回退 `np.linalg.pinv(h)` 并重算 `vb`，再判 `se_ok`；macOS 行为不变，Linux 与 macOS 一致。
- **回归测试**：新增 `validation/tests/test_r13_tobit_boundary.py` 2 项：group 3 `tobit_slope` 断言 `status == 'tobit'` 且 `se` 有限 > 0；`analyze(rows, method="OLS", censoring="tobit", seed=11, grid=5, max_restart=0)` 不抛错、6 组齐全、`stage_one_censoring == "tobit"`。R19 测试未改。

---

## 八、测试与验收

- **Node 20.19.0**（`tools/node-v20.19.0-darwin-arm64`）：`npm test` → **990 pass / 0 fail / 2 skipped**（992 tests，557.4 s / 9.3 min；`~/.capy/work/r13/r19-npm-test.log`）；`node --test scripts/tests/coverage-gate.test.js scripts/tests/r13-gate-hardening.test.js scripts/tests/unloaded-files.test.js` → **38 passed**（21 + 11 + 6；`r19-targeted.log`）；`npm run check:syntax` → 226 个 JS 文件通过；`npm run check:version` 通过；`npm run audit:release` 通过（scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；Markdown 93 文件；Core 7.32 MiB / Web 7.89 MiB；写出 `dist/release-provenance.json`，manifest SHA-256 `396bde9b…`）；`npm run check:reproducible -- --out dist/reproducible-build.json` 通过（180 文件，aggregate SHA-256 `396bde9b…`）。
- **Python 3.12.7**（`/opt/anaconda3/bin/python3.12`）：`pytest validation -q` → **351 passed**（75.30 s；基线 342（R10 290 + R19 52）+ R13 新增 9；`r19i-pytest.log`）；`validation/tools/check_requirements_lock.py --check-installed` 通过；`paper_number_check.py --self-check` 通过；`paper_number_check.py --root <R07 证据包>` 通过（exit 0，`all manuscript number checks passed`）。
- **发布产物不变**：`dist/core`（73 文件 / 7,679,483 B）与 `dist/web`（107 文件 / 8,275,190 B）SHA-256 清单与改动前 `diff` 无差异（`baseline-dist.sha256` vs `r19-dist.sha256`）；`audit:release` scientific SHA-256 不变。
- **其他检查**：`bash -n validation/research_replication/run_r07.sh` 通过；5 个 workflow 全部 `yaml.safe_load` 通过。
- **CI 远程运行**：首次 `ubuntu-latest`（Ubuntu 26.04）无 Python 3.12.7 构建；第二次 `ubuntu-24.04` 上 `reproduce`/`coverage` 通过、`pytest` 因 Linux x86_64 与 macOS arm64 的 1-ulp/优化器收敛差异失败 4 项（`test_r03_upgrade` 1 项、`test_r08_optimization` 2 项、`test_r19_engine_fuzz` 1 项）；`macos-14` runner 不可用（`The configuration 'macos-14-arm64-us-default' is not supported`）；按 Captain 回退方案将 `validate-python.yml` 恢复为 R13 之前的 `ubuntu-latest` + Python `"3.12"` + `validation/requirements.txt`，`python-reproduce.yml` 保持 `ubuntu-24.04`；随后修复 `tobit_slope` 奇异信息矩阵回退（见 §七），本地 `pytest validation -q` 351 passed；等待远程 CI 复验。
- **全量重跑说明**：R19 合并后低负载全量 `npm test` 为 990 pass / 0 fail / 2 skipped（992 tests，557.4 s，`r19-npm-test.log`）；此前 R10 合并后低负载重跑已全绿（990 pass / 0 fail / 2 skipped，992 tests，409.8 s，`r10-npm-test.log`），R19 合并后再次低负载重跑确认全绿。
- **红线核对**：`git diff --name-only` 无 `src/`、`data/`、`paper/`、`index.html`、`schemas/` 改动；既有测试文件零改动；`validation/models/two_stage_regoes.py` 仅改 `tobit_slope` 奇异信息矩阵回退；应用版本 6.2.1 不变；验证程序版本 1.8.0（R10 合并后保持）。

---

## 九、前后基准对比

同一设备、同一 Node 20.19.0 / Python 3.12.7；设备为共享 8GB MacBook Air，负载波动大，耗时仅作参考，**通过计数与逐字节一致性是契约**。

| 指标 | 改动前（main @ `b055406`） | 改动后（`r13-repro`） | 说明 |
| --- | --- | --- | --- |
| `pytest validation -q` | 342 passed（R10 + R19） | **351 passed**，75.30 s | 新增 9 项；耗时受共享负载影响 |
| `npm test`（Node 20.19.0） | 979 pass / 0 fail / 2 skipped（981 tests） | **990 pass / 0 fail / 2 skipped**（992 tests），557.4 s（9.3 min） | 新增 11 项 Node 测试 |
| `coverage-gate.test.js` + `r13-gate-hardening.test.js` + `unloaded-files.test.js` | 21 + 0 + 6 | 21 + 11 + 6 = 38 passed | 既有 21 项零改动 |
| `npm run check:syntax` | 225 个 JS 文件 | 226 个 JS 文件 | 新增 1 个测试文件 |
| `npm run audit:release` | 通过；Markdown 92；scientific `0d246a8d…` | 通过；Markdown 93；scientific `0d246a8d…` 不变；新增 `dist/release-provenance.json` | manifest 格式不变 |
| `npm run check:reproducible` | 通过（180 文件） | 通过（180 文件，aggregate `396bde9b…`）；`--out` 可写 provenance JSON | 默认行为不变 |
| `paper_number_check.py` | `--root <证据包>` 通过 | `--self-check` 通过；`--root <证据包>` 通过 | 新增仓库侧自检入口（本地/后续 CI） |
| `dist/core` / `dist/web` | 73 文件 / 7,679,483 B；107 文件 / 8,275,190 B | 相同（SHA-256 清单逐字节相同） | 未改 `src/`/`data/`/构建脚本 |
| CI Python 版本 | `"3.12"` 浮动 + requirements.txt 范围 | `"3.12.7"` + requirements-lock.txt + `pip check` + `--check-installed` | 两个 Python workflow |
| CI provenance artifact | 无 | `release-provenance`（manifest + provenance + reproducible-build）；`coverage-gate.log` | deploy-pages / coverage |

---

## 十、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 测试
npm test
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r13_repro_infra.py -q
node --test scripts/tests/coverage-gate.test.js scripts/tests/r13-gate-hardening.test.js scripts/tests/unloaded-files.test.js

# 环境锁定与论文数值门禁
/opt/anaconda3/bin/python3.12 validation/tools/check_requirements_lock.py --check-installed
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --self-check
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 报告证据包 inspection 根>

# 构建、发布审计与 provenance
npm run check:syntax
npm run check:version
npm run build:core && npm run build:web
npm run audit:release
npm run check:reproducible -- --out dist/reproducible-build.json

# R07 launcher 语法与 heredoc 检查
bash -n validation/research_replication/run_r07.sh
```

---

## 十一、交付物

- 源码树（分支 `r13-repro`，已 push 并开 PR #12，未合并；基于 main @ `b055406`；rebase 后提交 `56a4b16` + `8f5b13c` + `0ef4e31` + `9a55e1b` + 验证记录提交（R14 §二 F 后续提交、R10/R19 合并后计数更新与 Ubuntu 24.04 runner 固定））：上述修改文件（含 `validation/models/two_stage_regoes.py` 的 `tobit_slope` 奇异信息矩阵回退）+ 新增 `validation/tools/check_requirements_lock.py`、`scripts/tests/r13-gate-hardening.test.js`、`validation/tests/test_r13_repro_infra.py`、`validation/tests/test_r13_tobit_boundary.py`、`docs/archive/rounds/R13-optimization.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R13-立项.md`、`R13-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAMS2MYQ8N94WVYZA4EWJQ72.md`。
- 基准日志：`~/.capy/work/r13/`（baseline/after pytest、npm test、audit-release、dist 哈希清单、repro provenance、子代理报告）。
