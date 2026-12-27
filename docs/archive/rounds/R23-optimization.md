# R23：覆盖率门禁晋升准备（report-only → blocking，未强行改）

日期：2026-12-25（JST）　·　验证程序 `1.7.0`（不变）　·　应用版本保持 `6.2.1`
输入：main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（R09 合并提交）；工作树 `worktrees/r23`，分支 `r23-coverage-gate`。
范围：核对覆盖率门禁晋升条件、审计 main 上 coverage 工作流运行历史、产出差距清单与可执行晋升步骤、准备晋升补丁（不应用 blocking 改动）。
约束：不改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`；不改既有测试断言；不加新功能；不改科学数值；不 push。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 晋升条件 | 连续 **10** 次完整 CI 运行、**0** 次 `branches-hit-loss`（新规则，2026-12-10 起）；旧百分比规则下的 8 / 10 已封存，不延续、不相加。 |
| 是否满足 | **未满足**。新规则下最长连续干净 **7** 次（2026-12-10 的 `48450788876` 至 `48540664521`）；当前连续干净 **0** 次；审计快照时最近一次 main 运行 `51739764969`（`cbd94d2`）仍有 2 个 `new-unloaded-file` failure；快照后 R10 合并的新运行 `51773281125`（`3cbc52a`）结果相同（见 §3.6）。 |
| 当前 main 门禁状态 | report-only。`51739764969` 报 2 个 failure：`scripts/check-syntax.js` 与 `src/app/research/two-stage-ui.js` 未被任何测试加载且不在基线白名单；另有 `tests-exceed-expected` 警告（981 tests vs 基线 977）。快照后 `51773281125` 结果相同。 |
| 文档矛盾 | main 上 `docs/maintenance.md:80` 与 `.github/workflows/coverage.yml:7` 仍写「连续 5 次」，而 `docs/maintenance.md:109`、`docs/coverage-report.md:490` 写「连续 10 次」；R12 分支已统一为 10 次并更新状态，但尚未合并。 |
| 本轮改动 | 只新增 `docs/archive/rounds/R23-optimization.md`；**未改** `.github/workflows/coverage.yml`、`package.json`、`data/derived/coverage-baseline.json` 或任何既有测试。晋升补丁保存在 `~/.capy/work/r23/promotion.patch`（未应用）。 |
| 验证 | YAML 合法；`check:version` 通过；晋升补丁 `git apply --check` 与临时副本 3 项测试通过；`pytest validation -q` 261 passed；`build:core`、`build:web` 与 `audit:release` 通过；`npm test` 975 pass / 2 fail / 2 cancelled / 2 skipped（高负载下 `release.test.js` 测试 134 超时，单独重跑 27 / 27 通过），详见 §七。 |

---

## 二、晋升条件核对（规则与文档）

### 2.1 规则原文

- `docs/coverage-report.md:488` 至 `:492`：晋升条件（建议，未生效）写「连续 **10** 次完整运行、**0** 次误报（按上面的定义），才把门禁从 report-only 转为阻塞」；当前状态仍按旧规则记 8 / 10。
- `docs/coverage-report.md:555` 至 `:557`：晋升计数写「旧规则的 8 / 10 记录保留不删，但不再延续。新规则下重新从 0 开始计：**连续 10 次完整运行、0 次 `branches-hit-loss`** 才转阻塞。当前新规则计数 **0 / 10**（尚无在新基线上的 CI 运行）」。
- `docs/maintenance.md:109`：中文写「需要**连续 10 次完整运行、0 次 `branches-hit-loss`**。旧规则的 8/10 保留在案但不延续，两套判据的数字不能相加。当前新规则计数 **0 / 10**（还没有在新基线上跑过 CI）。门禁**仍然是 report-only**」。
- `docs/maintenance.md:133`：英文写「Promotion needs **ten consecutive CI runs with no false positive**」；同段又写「**Since 2026-12-10 the metric is branch hits and the count restarts from zero**: ten consecutive complete runs with no `branches-hit-loss`」。
- `docs/maintenance.md:155`：日文写「転正には**誤検知なしの CI が連続 10 回**必要」。
- `.github/workflows/coverage.yml:4` 至 `:9`：注释写「then runs the ratchet gate in report-only mode」与「The gate is report-only on purpose: it must produce five consecutive CI runs with no false positive before it is allowed to fail a build」。
- `.github/workflows/coverage.yml:91` 至 `:95`：步骤名为 `Coverage ratchet gate (report-only)`，执行 `npm run coverage:gate`。
- `package.json:45`：`coverage:gate` 为 `node scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt --report-only`。
- `docs/archive/rounds/R13-optimization.md:55`（r13 分支，未合并）：R13 给 coverage job 与 experiment job 都增加 `timeout-minutes: 45`、`npm -v`，gate 步骤改为 `set -o pipefail; npm run coverage:gate 2>&1 | tee coverage-gate.log`，artifact 增加 `coverage-gate.log`；并注明第 7 行晋升条件注释由 R12 分支改为「ten consecutive complete CI runs with no branches-hit-loss」，R13 未改该行。
- `docs/archive/rounds/R13-optimization.md:150`（r13 分支，未合并）：记录 R12 统一修正 `docs/maintenance.md` 与 `docs/coverage-report.md` 的旧计数与晋升条件（5 vs 10 次、expectedTests 977/1050 等）。

### 2.2 文档矛盾与口径

| 位置 | 写法 | 问题 |
| --- | --- | --- |
| `docs/maintenance.md:80` | 「连续 5 次 CI 无误报后才转阻塞」 | 与同文件 `:109`、`:133`、`:155` 的 10 次矛盾；R12 分支已改为 10 次，main 未合并。 |
| `.github/workflows/coverage.yml:7` | 「five consecutive CI runs」 | 同上；R12 分支已改为 ten consecutive complete CI runs with no branches-hit-loss。 |
| `docs/coverage-report.md:490` | 「0 次误报（按上面的定义）」 | 该行属于旧百分比规则小节（`:488`「晋升条件（建议，未生效）」），`:557` 属于新规则 A1 附录；两者是不同规则的口径，不是同一规则下的措辞差异。R12 已把 `:514` 标题与引文改为新规则口径。 |
| `docs/maintenance.md:133` | 「ten consecutive CI runs with no false positive」与「ten consecutive complete runs with no `branches-hit-loss`」 | 同一段两种措辞；应统一为「完整运行、0 次 `branches-hit-loss`、0 failure」。 |
| 计数口径 | 旧规则 8 / 10 与新规则 0 / 10 | 两套判据不能相加；新规则从 2026-12-10 的 `48450788876` 起算。 |

**本轮采用的判据**：以 2026-12-10 新规则为准，要求 main 上连续 10 次**完整**运行（`fail=0`、`cancelled=0`、`tests >= expectedTests`）且 gate 输出 0 failure（含 `directory-branches-hit-loss`、`file-branches-hit-loss`、`zero-coverage-file`、`new-unloaded-file`、`directory-missing`、`suite-incomplete`、`infrastructure-failure`）。`cancelled` 运行不算完整运行；PR 运行不计入 main 连续计数（但本轮也一并核对）。

---

## 三、main 上 coverage 工作流运行历史审计

### 3.1 方法

在 `repo/` 下执行 `gh run list --workflow=coverage.yml --limit 100 --json databaseId,headBranch,headSha,status,conclusion,event,createdAt,updatedAt,displayTitle`，筛出 `headBranch=main` 且 `createdAt >= 2026-12-10` 的运行；再对每次运行执行 `gh run view <id> --log`，提取 `coverage-gate:` 行与失败明细。原始数据保存在 `~/.capy/work/r23/coverage-runs.json` 与 `~/.capy/work/r23/run-history.json`。

### 3.2 main 运行表（2026-12-10 起，UTC）

| run | 时间（UTC） | 提交 | 事件 | 结论 | gate 结果 | 失败规则与文件 |
| --- | --- | --- | --- | --- | --- | --- |
| `48440986678` | 2026-12-10T00:34:54Z | `7dce1f7` | push | success | OK（旧规则） | 旧百分比规则，不计入新规则计数 |
| `48443293027` | 2026-12-10T00:50:38Z | `86c85ca` | push | success | OK（旧规则） | 旧百分比规则，不计入新规则计数 |
| `48450788876` | 2026-12-10T01:43:56Z | `b034627` | push | success | OK（新规则 1） | 无 |
| `48458413238` | 2026-12-10T02:40:49Z | `ea56666` | push | success | OK（新规则 2） | 无 |
| `48477044707` | 2026-12-10T05:07:00Z | `11b6230` | push | success | OK（新规则 3） | 无 |
| `48486869508` | 2026-12-10T06:22:50Z | `a27f69f` | push | success | OK（新规则 4） | 无 failure；warning `tests-exceed-expected`（955 vs 954） |
| `48493121988` | 2026-12-10T07:08:34Z | `e5ca539` | push | success | OK（新规则 5） | 无 failure；warning `tests-exceed-expected`（960 vs 954） |
| `48537293601` | 2026-12-10T11:37:42Z | `e7371cb` | push | success | OK（新规则 6） | 无 |
| `48540664521` | 2026-12-10T11:57:49Z | `696cd88` | push | success | OK（新规则 7） | 无 |
| `48677123287` | 2026-12-10T23:56:40Z | `b1dbc3a` | push | success | FAIL 1 | `new-unloaded-file`：`scripts/licence-deadline.js` |
| `48686092749` | 2026-12-11T00:57:31Z | `a82f561` | push | success | OK（新规则 1） | 无 |
| `48689990406` | 2026-12-11T01:25:18Z | `845a8c5` | push | success | OK（新规则 2） | 无 |
| `48691212476` | 2026-12-11T01:34:12Z | `ef372c5` | push | success | OK（新规则 3） | 无；最近一次干净运行 |
| `50646392681` | 2026-12-20T15:51:21Z | `08bd30e` | push | success | FAIL 1 | `new-unloaded-file`：`src/app/research/two-stage-ui.js`；warning 981 vs 977 |
| `50647017754` | 2026-12-20T15:57:18Z | `f20e6a6` | push | success | FAIL 1 | 同上 |
| `50991635460` | 2026-12-22T06:35:04Z | `fda8b5e` | push | cancelled | cancelled（未完成，不计入） | 取消运行缺少可解析的测试摘要（`testSummary` 全为 null），使 `infrastructureFailure` 与 `incomplete` 都为 false、`skipFloors` 为 false，门禁仍比较下限并打印 218 failure；该 run 的 `coverage-gate.js` 与当前 main 字节相同（sha256 一致），R13 的 `parseTestSummary` 在摘要缺失时返回 null 并以 exit 2 退出，且把 `zero-coverage-file` 与 `new-unloaded-file` 包进 `skipFloors` |
| `50992924382` | 2026-12-22T06:42:59Z | `d061e03` | push | cancelled | cancelled（未完成，不计入） | 同上 |
| `50994055411` | 2026-12-22T06:49:58Z | `f27551e` | push | success | FAIL 1 | `new-unloaded-file`：`src/app/research/two-stage-ui.js`；warning 981 vs 977 |
| `51374526084` | 2026-12-23T15:54:04Z | `84390e6` | push | success | FAIL 1 | 同上 |
| `51375087612` | 2026-12-23T15:56:45Z | `fd99b17` | push | success | FAIL 1 | 同上 |
| `51646160910` | 2026-12-24T18:43:04Z | `1221907` | push | success | FAIL 2 | `new-unloaded-file`：`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`；warning 981 vs 977 |
| `51739764969` | 2026-12-25T06:29:02Z | `cbd94d2` | push | success | FAIL 2 | 同上；审计快照时最新 main 运行（快照后 `51773281125` 相同，见 §3.6） |

### 3.3 PR 运行（不计入 main 连续计数，但同样带 failure）

| run | 时间（UTC） | 分支 | 提交 | gate 结果 | 失败规则与文件 |
| --- | --- | --- | --- | --- | --- |
| `51637384473` | 2026-12-24T17:46:24Z | `r08-optimization` | `ce8106a` | FAIL 2 | `scripts/check-syntax.js`、`src/app/research/two-stage-ui.js` |
| `51638380516` | 2026-12-24T17:52:52Z | `r08-optimization` | `c261497` | FAIL 2 | 同上 |
| `51692629994` | 2026-12-25T00:17:05Z | `r09-optimization` | `8410a84` | FAIL 2 | 同上 |
| `51767202032` | 2026-12-25T10:01:49Z | `r19-fuzz` | `b1cedf2` | FAIL 2 | 同上 |
| `51767231646` | 2026-12-25T10:02:04Z | `r10-optimization` | `bc2ba54` | FAIL 2 | 同上 |

> PR 表快照时间：2026-12-25T10:40Z 左右；之后新增的 PR 运行需重新拉取 `gh run list` 核对。

### 3.4 连续计数

- 新规则起点：`48450788876`（2026-12-10T01:43:56Z，`b034627`）。
- 最长连续干净：**7 次**（`48450788876`、`48458413238`、`48477044707`、`48486869508`、`48493121988`、`48537293601`、`48540664521`），随后 `48677123287` 因 `scripts/licence-deadline.js` 的 `new-unloaded-file` 中断。
- 第二段连续干净：**3 次**（`48686092749`、`48689990406`、`48691212476`），随后 `50646392681` 起连续失败。
- 当前连续干净：**0 次**（`51739764969` 有 2 个 failure；快照后 `51773281125` 同样 2 个 failure）。
- 结论：**未达到连续 10 次完整运行 0 failure**。补充口径：若只按字面「0 次 `branches-hit-loss`」统计完整运行，2026-12-10 至 2026-12-20 曾有 **13 次**连续完整运行 0 `branches-hit-loss`（其中 `48677123287`、`50646392681`、`50647017754` 带 `new-unloaded-file` failure）；2026-12-22 两次 cancelled 之后，`50994055411`、`51374526084`、`51375087612`、`51646160910`、`51739764969` 这 5 次完整运行同样 0 `branches-hit-loss`。按 cancelled 重置口径当前字面连续数为 5，按 cancelled 跳过口径累计 18 次完整运行 0 `branches-hit-loss`；两种口径都不满足 0 failure 的阻断语义，且当前 main 门禁不是绿色，晋升后第一次运行就会让 main 变红，因此不能宣布满足晋升条件。

### 3.5 审计快照时最新 main 运行 `51739764969` 明细

- 提交：`cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（R09 合并提交）。
- 测试：981 tests（979 pass、2 skipped、0 fail、0 cancelled）。
- gate：`mode: report-only`；`2 failure(s)`：
  - `scripts/check-syntax.js is not loaded by any test and is not in the baseline allow-list`
  - `src/app/research/two-stage-ui.js is not loaded by any test and is not in the baseline allow-list`
- warning：`tests-exceed-expected`，套件 981 tests，基线记录 977，最多 4 项测试的丢失不可见。
- info：`directory-branch-floor`，`src` 分支 93.15% 低于 floor 94.89%（-2.44pp，`branchesFound` 68 → 73）；按新规则只作信息输出，不触发失败。

### 3.6 快照后变化（2026-12-25T11:40Z 复核）

- 远程 main 在本轮进行中推进到 `3cbc52af610cdf02a2936043d2cadedc376c97b5`（R10 合并，PR #4）；本轮 r23 分支仍基于任务书指定的 `cbd94d2`，合并时再按当时 main 重做。
- 新运行 `51773281125`（2026-12-25T10:50:56Z，`3cbc52a`，push，conclusion success）的 gate 结果与 `51739764969` 相同：2 个 `new-unloaded-file` failure（`scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`）与 `tests-exceed-expected` 警告（981 vs 977）；当前连续干净仍为 0 次，结论不变。

---

## 四、差距清单（晋升前必须关闭）

| 编号 | 差距 | 证据 | 关闭条件 |
| --- | --- | --- | --- |
| G1 | 当前 main 门禁有 2 个 `new-unloaded-file` failure | `51739764969`、`51646160910`；`scripts/check-syntax.js`（R08 新增，`ce8106a`）与 `src/app/research/two-stage-ui.js`（浏览器 UI 脚本）未被任何测试加载，且不在 `data/derived/coverage-baseline.json` 的 `unloadedFiles` 白名单（当前 8 项） | 两条路径至少一条成立：① 新增测试真正加载这两个文件（`check-syntax.js` 可在仓库路径直接运行或导入；`two-stage-ui.js` 可用最小 DOM 桩加载）；② 经 Captain 批准后把文件加入白名单，并同步 `scripts/tests/unloaded-files.test.js` 的 `ALLOWED`、`docs/coverage-report.md` 的 A3 附录行与标题计数（涉及 `data/` 与既有测试，R23 不做） |
| G2 | 连续干净运行 0 / 10 | §3.4；最长 7 次，2026-12-11 之后无干净运行 | G1 关闭后，main 上连续 10 次完整运行（`fail=0`、`cancelled=0`、`tests >= expectedTests`）且 gate 0 failure；逐次记录 run 编号与日期；`cancelled` 运行不计入 |
| G3 | `expectedTests` 基线 977 落后于套件 981 | `51739764969` 的 `tests-exceed-expected` 警告；`data/derived/coverage-baseline.json` 的 `expectedTests: 977` | R11 已把 `expectedTests` 抬到 1050（r11 分支 `c5d751d`，Captain 已批准）；R14 计划在 R11 合并后抬到 1056；合并后确认无 `tests-exceed-expected` 警告。R23 不改 `data/` |
| G4 | R13 门禁加固未合并 | `docs/archive/rounds/R13-optimization.md`（r13 分支）：`parseLcov` 重复记录双向 max、`--allow-loss` 语义、`--update`/`--update-tests` 守卫、输入校验、未完成运行跳过 `new-unloaded-file`、`timeout-minutes: 45`、`coverage-gate.log` | R13 先合并；晋升补丁在 R13 之后的 main 上重做并重跑验证 |
| G5 | R12 文档修正未合并 | main 上 `docs/maintenance.md:80` 与 `.github/workflows/coverage.yml:7` 仍写 5 次；R12 分支已统一为 10 次并更新 2026-12-25 状态，但 R12 更新后的文档仍写 R13 将把 `expectedTests` 更新为 987、测试计数 260（R13 文档为 992 tests、268 passed），且快照基于 main @ 1221907（run 51646160910），未含 R09 合并后的 cbd94d2（run 51739764969） | R12 先合并；晋升提交在 R12 文本上更新为 10 / 10，同步最新 main 的 run 编号与提交，并修正 R13 预测计数 |
| G6 | 缺少晋升守卫测试 | 现有 `scripts/tests/coverage-gate.test.js` 覆盖 enforcing 与 report-only 模式，但没有测试断言 `package.json`、workflow 与文档处于 blocking 状态 | 晋升提交新增 `scripts/tests/r23-coverage-gate-promotion.test.js`（只新增，不改既有断言）；断言 `coverage:gate` 不含 `--report-only`、workflow 步骤名与注释为 blocking、两份台账记录同一组 10 个 run 编号 |
| G7 | main 上覆盖率文档状态过期 | `docs/coverage-report.md:1` 至 `:7` 仍写 2026-12-09 与 run `48276797698`（650 tests）；`:488` 至 `:492` 仍是旧规则 8 / 10；`:557` 仍写 0 / 10 | R12 合并后文档更新到 2026-12-25 状态，但快照基于 main @ 1221907（run 51646160910），且 R13 预测计数 987/260 已过期；晋升提交需同步到最新 main（cbd94d2 或合并后 HEAD）的 run 编号与提交，把晋升条件改为「已生效」、晋升计数改为 10 / 10，并保留旧规则 8 / 10 封存记录 |
| G8 | 晋升改动本身未应用 | `package.json:45` 仍带 `--report-only`；`.github/workflows/coverage.yml:91` 步骤名仍带 `(report-only)`；`:4` 至 `:9` 注释仍写 report-only 与 5 次 | 按 §五 步骤与 §六 补丁在条件满足后应用；本轮不强行改 |

---

## 五、可执行晋升步骤（Runbook）

### 5.1 前置条件（全部满足才可晋升）

1. 合并顺序已推进到 R23 之前：R10 → R13 → R11 → R12 → R14 → R15 → R16 → R17 → R18 → R19 → R20 → R22 已合并到 main；`git ls-remote origin main` 复验 HEAD。
2. G1 关闭：`scripts/check-syntax.js` 与 `src/app/research/two-stage-ui.js` 不再触发 `new-unloaded-file`（新增测试加载，或经 Captain 批准的白名单更新）。
3. G3 关闭：`data/derived/coverage-baseline.json` 的 `expectedTests` 等于当前 CI 套件数（R11 的 1050、R14 的 1056 只是中间值；R13 新增 11 项到 992、R18 新增 158 项到 1139 等，合并后以实际为准），CI 无 `tests-exceed-expected` 警告。晋升补丁新增 3 项测试，应用补丁后还需按实际套件数用 `--update-tests` 对齐（涉及 `data/`，需 Captain 批准）。
4. G2 关闭：main 上连续 10 次完整运行（`fail=0`、`cancelled=0`、`tests >= expectedTests`）且 gate 0 failure；逐次记录 run 编号、日期、提交；`cancelled` 运行不计入；PR 运行不计入 main 连续计数。
5. 最近一次 main 运行的 gate 输出为 `coverage-gate: OK`。

### 5.2 核对连续 10 次的命令

```bash
cd "/Volumes/ボリューム/github任务/ecolab-optimization/repo"
gh run list --workflow=coverage.yml --branch main --limit 40 \
  --json databaseId,headSha,conclusion,event,createdAt,displayTitle
# 对每个候选 run 提取 gate 结果（只读，不修改仓库）
for id in <最近 10 个 main run 的 id>; do
  echo "=== $id"
  gh run view "$id" --log 2>/dev/null | sed 's/^.*Z //' \
    | grep -E '^coverage-gate:|^  .* is not loaded|^  .*branch hits|^  .*0% line|^  .*produced no coverage|^  suite incomplete|^  infrastructure failure'
done
```

判定：10 个 run 均为 `conclusion=success`、gate 输出 `coverage-gate: OK — no branch-hit, file or unloaded-set regression.`，且没有 `failure(s)`、`suite-incomplete`、`infrastructure-failure`。`cancelled` 运行不是完整运行，不计入连续计数（跳过，不重置）；带 failure 的完整运行使计数归零，从下一个干净 run 重新起算。

### 5.3 晋升提交步骤（条件满足后）

```bash
cd "/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r23"
git fetch origin main
git rebase origin/main
# 1) 应用晋升补丁（package.json、coverage.yml、新增测试；见 §六）
#    若 R13、R12 已合并，coverage.yml 的 hunk 会冲突并导致 git apply 原子失败：
#    改为按 §6.1 改 package.json、按 §6.2 改 coverage.yml、按 §6.4 新建测试文件
git apply ~/.capy/work/r23/promotion.patch
# 2) 更新 docs/maintenance.md 与 docs/coverage-report.md 的晋升记录（见 §6.3）
# 3) 晋升补丁新增 3 项测试：按实际套件数用 --update-tests 对齐 expectedTests（需 Captain 批准，涉及 data/）
# 4) 验证（见 §5.4）
# 5) 本地提交（不 push）
git add package.json .github/workflows/coverage.yml \
  scripts/tests/r23-coverage-gate-promotion.test.js \
  docs/maintenance.md docs/coverage-report.md docs/archive/rounds/R23-optimization.md
git commit -m "R23: promote coverage ratchet gate from report-only to blocking"
```

说明：`promotion.patch` 基于 `cbd94d2` 生成；R13 合并后 `coverage.yml` 的 gate 步骤会多出 `set -o pipefail` 与 `tee coverage-gate.log`，R12 合并后第 7 行注释已改为 ten consecutive complete，因此 `git apply` 在合并后的文本上会因 `coverage.yml` hunk 冲突而原子失败（`package.json` 与新测试文件也不会落盘）。此时按 §6.1 改 `package.json`、按 §6.2 整段替换 `coverage.yml` 注释与步骤名、按 §6.4 新建测试文件。

### 5.4 晋升提交的验证命令

```bash
cd "/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r23"
# YAML 合法性（Python 3.12 已装 PyYAML 6.0.1）
/opt/anaconda3/bin/python3.12 - <<'PY'
import yaml
for path in [".github/workflows/coverage.yml"]:
    yaml.safe_load(open(path, encoding="utf-8"))
print("YAML OK")
PY

# 门禁与晋升守卫测试（Node 20.19.0；r11/r13 测试在对应轮次合并后存在则加入）
export PATH="/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH"
node --test scripts/tests/coverage-gate.test.js \
  scripts/tests/r23-coverage-gate-promotion.test.js \
  scripts/tests/unloaded-files.test.js \
  scripts/tests/r11-coverage-gate.test.js \
  scripts/tests/r13-gate-hardening.test.js

# 全量验证（本机没有 flock；用 run_locked.py 的 fcntl.flock 串行，并在 load < 30 后启动）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r23/run_locked.py npm test
/opt/anaconda3/bin/python3.12 ~/.capy/work/r23/run_locked.py /opt/anaconda3/bin/python3.12 -m pytest validation -q
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

说明：`scripts/tests/r23-coverage-gate-promotion.test.js` 只在应用晋升补丁后存在；上面的 `node --test` 命令适用于晋升提交，不适用于当前未应用补丁的 r23 工作树。`run_locked.py` 是 `~/.capy/work/r23/run_locked.py`（复制自 crew 的 `run_locked.py`，使用 `fcntl.flock` 锁 `/tmp/ecolab-heavy.lock` 并等待 load < 30）；本机没有 `flock` 命令。

### 5.5 合并后

1. 在 `docs/maintenance.md` 与 `docs/coverage-report.md` 的晋升记录中写入实际合并日期、PR 编号与 10 个 run 编号（晋升提交已写入，合并后复核）。
2. 按需更新 `docs/INDEX.md` 与 `docs/changelog.md` 的 R23 条目（R12、R13 合并后处理，避免并行冲突）。
3. 经 Captain 与用户批准后 push `r23-coverage-gate` 并开 PR；合并后观察第一次 main coverage 运行，确认 gate 以 blocking 模式通过。

---

## 六、准备的晋升补丁（未应用）

### 6.1 `package.json`

```diff
-    "coverage:gate": "node scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt --report-only"
+    "coverage:gate": "node scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt"
```

说明：`scripts/coverage-gate.js` 仍保留 `--report-only` 旗标供手工诊断使用；`scripts/tests/coverage-gate.test.js` 的 report-only 测试直接传旗标，不依赖 `package.json`，因此无需改既有测试。

### 6.2 `.github/workflows/coverage.yml`

```diff
-# in report-only mode.
+# in blocking mode.
 #
-# The gate is report-only on purpose: it must produce five consecutive CI runs
-# with no false positive before it is allowed to fail a build. See
-# docs/maintenance.md for the promotion rule and for what each rule means.
+# The gate is blocking: it was promoted after ten consecutive complete CI runs
+# with no branches-hit-loss. See docs/maintenance.md for the promotion record
+# and for what each rule means.
@@
-      - name: Coverage ratchet gate (report-only)
+      - name: Coverage ratchet gate
```

说明：R13 合并后 gate 步骤为 `set -o pipefail; npm run coverage:gate 2>&1 | tee coverage-gate.log`，保留该写法；R12 合并后第 7 行是「The gate is report-only on purpose: it must produce ten consecutive complete CI runs with no branches-hit-loss before it is allowed to fail a build」，晋升时需整段替换为上面的 blocking 注释（不能只把 `report-only` 换成 `blocking`，否则语义变成「blocking on purpose: it must produce … before it is allowed to fail」）。

### 6.3 文档晋升记录模板

在 `docs/maintenance.md` 的中文、英文、日文三节与 `docs/coverage-report.md` 的晋升条件与晋升计数两节各写入一行（日期与 run 编号在晋升时按实际填写）：

```text
**晋升记录（2026-XX-XX）**：连续 10 次完整运行 0 failure：`<run1>`、`<run2>`、`<run3>`、`<run4>`、`<run5>`、`<run6>`、`<run7>`、`<run8>`、`<run9>`、`<run10>`。
```

R12 合并后 `docs/coverage-report.md` 的标题是「晋升条件（新规则，未生效）」（`:514`），`docs/maintenance.md` 的状态段已改为「连续 10 次完整 CI 运行、0 次 `branches-hit-loss` 后才转阻塞」；晋升时把标题改为「晋升条件（新规则，已生效）」，把 `:518` 与 `:583` 的「当前状态（2026-12-25）：…」更新为 10 / 10 并写入晋升记录，把三语状态段改为 blocking 状态；旧百分比规则 8 / 10 的封存记录保留不删。

### 6.4 新增测试 `scripts/tests/r23-coverage-gate-promotion.test.js`

```js
/**
 * Guards the coverage gate's promotion from report-only to blocking.
 *
 * The gate is promoted only after ten consecutive complete CI runs with no
 * branches-hit-loss (docs/maintenance.md, docs/coverage-report.md). These
 * assertions keep the three places that decide whether the gate blocks — the
 * npm script, the workflow step and the promotion record — from drifting back
 * to report-only without a reviewed change.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const rootPath = new URL("../../", import.meta.url);
const packageJson = JSON.parse(await readFile(new URL("package.json", rootPath), "utf8"));
const workflow = await readFile(new URL(".github/workflows/coverage.yml", rootPath), "utf8");
const maintenance = await readFile(new URL("docs/maintenance.md", rootPath), "utf8");
const report = await readFile(new URL("docs/coverage-report.md", rootPath), "utf8");

function runIds(line) {
  return [...new Set(line.match(/\b\d{11}\b/gu) ?? [])].sort();
}

function promotionLines(text) {
  return text.split("\n").filter((line) => line.includes("晋升记录"));
}

test("the coverage:gate npm script runs the gate in blocking mode", () => {
  const script = packageJson.scripts?.["coverage:gate"] ?? "";
  assert.match(script, /scripts\/coverage-gate\.js/u);
  assert.doesNotMatch(script, /--report-only/u);
});

test("the coverage workflow runs the gate as a blocking step", () => {
  assert.doesNotMatch(workflow, /report-only/u);
  assert.match(workflow, /- name: Coverage ratchet gate\s*$/mu);
  assert.match(workflow, /blocking/u);
  assert.match(workflow, /ten consecutive/u);
  assert.match(workflow, /npm run coverage:gate/u);
});

test("both ledgers record the promotion date and the same ten run IDs", () => {
  const maintenanceLines = promotionLines(maintenance);
  const reportLines = promotionLines(report);
  assert.ok(maintenanceLines.length > 0, "docs/maintenance.md needs a 晋升记录 line");
  assert.ok(reportLines.length > 0, "docs/coverage-report.md needs a 晋升记录 line");
  for (const line of [...maintenanceLines, ...reportLines]) {
    assert.match(line, /20\d{2}-\d{2}-\d{2}/u, "the promotion record needs a date");
    assert.equal(runIds(line).length, 10, "the promotion record must name ten run IDs");
  }
  assert.deepEqual(runIds(reportLines[0]), runIds(maintenanceLines[0]), "both ledgers must record the same ten run IDs");
});
```

补丁文件：`~/.capy/work/r23/promotion.patch`（基于 `cbd94d2` 的 `package.json`、`.github/workflows/coverage.yml` 与上述新测试文件；`git apply --check` 在 `cbd94d2` 上通过）。

---

## 七、验证

| 验证 | 结果 |
| --- | --- |
| YAML 合法性 | 通过：5 个 workflow 文件（`coverage.yml`、`deploy-pages.yml`、`python-reproduce.yml`、`real-dataset.yml`、`validate-python.yml`）用 PyYAML 6.0.1 `safe_load` 解析成功 |
| `npm test`（Node 20.19.0，直接运行；load 117 至 210） | 981 tests / 975 pass / 2 fail / 2 cancelled / 2 skipped，exit 1，1008.19s（日志 `~/.capy/work/r23/npm-test-direct.log`）。2 fail 与 2 cancelled 全部来自 `scripts/tests/release.test.js` 测试 134（`Stage 6 release audit verifies actual replay science...`）在 600000ms 超时及其两个子测试 `parentAlreadyFinished`；属高负载超时，不是代码回归。单独重跑 `node --test scripts/tests/release.test.js`：27 tests / 27 pass / 0 fail，exit 0，644.6s（日志 `~/.capy/work/r23/release-test-rerun.log`） |
| `pytest validation -q`（Python 3.12.7，直接运行；load 82 至 136） | 261 passed in 552.68s (0:09:12)，exit 0（日志 `~/.capy/work/r23/pytest-direct.log`） |
| `npm run check:version` | 通过（应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0） |
| `npm run build:core && npm run build:web && npm run audit:release` | 通过，exit 0，43.4s（日志 `~/.capy/work/r23/build-audit.log`）；`Release audit passed for application 6.2.1`；scientific SHA-256 `0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；`Markdown files checked: 91`；Core 7.32 MiB / Web 7.89 MiB；写出 `dist/release-manifest.sha256` |
| 晋升补丁 `git apply --check` | 在 `cbd94d2` 上通过（未应用） |
| 晋升补丁临时副本验证 | 通过：应用补丁并写入模拟晋升记录后，晋升守卫测试 `scripts/tests/r23-coverage-gate-promotion.test.js` 3 项通过（临时副本） |
| 红线核对 | 通过：提交前 `git status --short` 仅 `?? docs/archive/rounds/R23-optimization.md`，`git diff --name-only` 为空；提交后工作树干净，`git diff --name-only cbd94d2..HEAD` 仅 `docs/archive/rounds/R23-optimization.md`；未改红线目录与既有测试 |

---

## 八、前后基准对比

| 指标 | 改动前（main @ `cbd94d2`） | 改动后（r23-coverage-gate） | 说明 |
| --- | --- | --- | --- |
| 门禁模式 | report-only | report-only（未强行改） | 条件未满足，只产出差距清单与晋升补丁 |
| 新规则连续干净运行 | 0 / 10（最长 7） | 0 / 10（最长 7） | 运行历史未变 |
| 最新 main gate failure | 2 个 `new-unloaded-file` | 2 个 `new-unloaded-file` | `scripts/check-syntax.js`、`src/app/research/two-stage-ui.js`；`51739764969` 与快照后 `51773281125` 相同 |
| `expectedTests` | 977（套件 981，warning） | 977（套件 981，warning） | R23 不改 `data/` |
| 文档矛盾 | 5 次 vs 10 次并存 | 记录在案，待 R12 合并修正 | R23 文档列出全部位置 |
| 晋升补丁 | 无 | `~/.capy/work/r23/promotion.patch`（未应用） | 含 `package.json`、`coverage.yml`、新测试 |
| 测试计数 | Node 979 pass + 2 skipped；Python 261 passed | Node 975 pass / 2 fail / 2 cancelled / 2 skipped（高负载超时；`release.test.js` 单独 27 / 27 通过）；Python 261 passed | 无代码改动，计数差异来自 `release.test.js` 超时；见 §七 |

---

## 九、复现命令

```bash
# 复验远程 main HEAD
cd "/Volumes/ボリューム/github任务/ecolab-optimization/repo"
git ls-remote origin main

# 运行历史
gh run list --workflow=coverage.yml --branch main --limit 40 \
  --json databaseId,headSha,conclusion,event,createdAt,displayTitle
gh run view 51739764969 --log 2>/dev/null | sed 's/^.*Z //' \
  | grep -E '^coverage-gate:|^  .* is not loaded'

# 晋升补丁检查（不应用）
cd "/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r23"
git apply --check ~/.capy/work/r23/promotion.patch

# 验证（本机没有 flock；用 run_locked.py）
export PATH="/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin:$PATH"
/opt/anaconda3/bin/python3.12 ~/.capy/work/r23/run_locked.py npm test
/opt/anaconda3/bin/python3.12 ~/.capy/work/r23/run_locked.py /opt/anaconda3/bin/python3.12 -m pytest validation -q
npm run check:version
npm run build:core && npm run build:web && npm run audit:release
```

---

## 十、红线核对

- 未改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`；未改既有测试断言；未加新功能；未改科学数值。
- 未改 `.github/workflows/coverage.yml`、`package.json`、`data/derived/coverage-baseline.json`；晋升补丁只保存在 `~/.capy/work/r23/promotion.patch`，未应用。
- 应用版本保持 `6.2.1`；验证程序保持 `1.7.0`；未 push。
- 本轮只新增 `docs/archive/rounds/R23-optimization.md`。
