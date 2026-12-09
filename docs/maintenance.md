# Maintenance, versioning, and data updates / 维护、版本与数据更新

## 中文

### 版本策略

Ecolab 分开维护三个版本面：

- 应用与发布 `6.2.1`：UI、发布线、文档、部署或整体产品契约变化时升级。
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
4. 运行 `npm run audit:data` 验证注册表、哈希、计数和准入规则。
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
- 文档：每个概念只保留一个主页面，其他页面链接引用。
- 蓝图：只记录长期决策、边界和阶段状态，不复制用户指南。
- 预算：产物字节预算变化必须有测量与理由，不能用提高上限掩盖意外膨胀。
- 发布：不依赖 Git 状态或标签；release manifest 根据实际产物内容生成。

## English

Ecolab versions the application release, scientific core, and analysis engine separately. The root `package.json` is the sole authority for the application version. `src/app/version.js` is the browser-importable mirror checked by `npm run check:version`, while `build-core.js` reads the root package directly.

Scientific core `2.0.0` and teaching model `1.0.0` remain unchanged. Application `6.2.1` includes analysis `2.2.0` (`ecolab-research-analysis-v2`), retaining stable engine ID `ecolab.stage4.analysis`. Preserve historical artifacts, pin replay dependencies exactly, and compare the complete recomputed manifest as well as scientific output. Previously inspected holdouts remain development data; higher budgets and passing software tests do not establish scientific validation.

`data/raw/` stays out of the published build, but `data/raw/figshare-bw25113-growth-v1/acquisition.json` is tracked on purpose: `npm run audit:data` requires it, and the XLSX payloads next to it are optional local downloads. Never commit the workbooks; keep the manifest.

For data updates: register provenance, license, conditions, intended use, and version; retain source checksums; use deterministic acquisition/extraction scripts; run `npm run audit:data`; update the data card and candidate review; regenerate the portfolio artifact when results may change; and run the release audit to exclude raw workbooks and tests. Download availability does not imply redistribution permission, unknown conditions must remain unknown, and OD measurements must retain OD semantics unless an independently validated conversion exists.

## 覆盖率门禁 / Coverage ratchet / カバレッジゲート

### 中文

**证据规则（先于本节其余内容生效）**：任何关于耗时、收敛、超时的结论，必须同时附上 **运行编号**、**退出状态**，并注明 **进程是否被人为终止**。缺任一项的结论按未证实处理，不得写进文档，也不得据此调整并发、超时或测试结构。被 `kill`/`Ctrl-C`/任务管理器结束的运行，**不构成**关于收敛或耗时的证据——本轮曾因此得出"本地整套跑不完"的错误结论，后由一次自然结束的运行（650 项、8 分 00 秒、0 cancelled）推翻，该结论已撤回。推测的原因可以写，但必须与观测分开，且标注为推测。

`npm run test:coverage:lcov` 同时产出文本表与 `coverage.lcov`（Node 20.19.0 实测支持 `--test-reporter=lcov`，因此门禁解析 lcov，不解析文本表）。`npm run coverage:gate` 执行 `scripts/coverage-gate.js`，零依赖。

四条规则：受跟踪目录的分支覆盖率不得低于下限；整体分支覆盖率不得低于下限；被加载的文件不得为 0% 行覆盖；从未被加载的生产文件清单不得增长。下限 = 基线 − 抖动 − 0.2pp，基线只由 `--update` 显式写入。**不采用**早先建议的"分析层分支 60 / CLI 分支 50"，那些值低于多数文件现状，会放过回归。门禁的 `overall` 只覆盖受跟踪目录，**不等于** runner 的 `all files` 行（后者还含 `bin/` 与 `scripts/` 根下的文件），两者不可互换引用。另有 `directory-missing` 规则：某个目录在报告中整体消失即失败，避免最弱的目录无声退场。

**第五条规则（因实测而加）**：门禁读 runner 的 `# tests` / `# fail`，与基线的 `expectedTests` 比对；不匹配或有失败时只报 `suite-incomplete`，**跳过全部下限比较**。原因是插桩下 `kill-workflow.test.js` 与 `research-replay.test.js` 会在 600 秒预算上掷硬币：同一提交三次 `workflow_dispatch` 是 1 成功 2 失败，失败时行覆盖从 90.08 掉到 86.55，最坏 54.33。那是测试没跑完，不是回归。**同一套测试在本地并发 4 下 8 分钟跑完 650 项**，所以先试把 CI 的 `--test-concurrency` 降到 4；仍撞 600 秒再拆文件。

`--report-only` 是当前状态：记录失败但不让构建失败；缺基线时也不红，而是打印醒目提示。**连续 5 次 CI 无误报后才转阻塞**，转正时在本节记录日期与 run 编号。目前已转正的运行记录如下（需要连续 5 次无**误报**；`suite-incomplete` 不算误报，因为它是真实未跑完）：

| run | 提交 | 结果 | 说明 |
| --- | --- | --- | --- |
| `48285201567` | `b241711` | 未评估 | 尚无基线，门禁打印提示 |
| `48287001283` | `d0a0638` | OK | 首次带基线评估，零失败 |
| `48288335354` | `59cdfd9` | `suite-incomplete` | 两个文件 600 秒超时，708 < 720；下限未比较，**未误报** |
| `48290363570` | `85a6648` | OK | 第二次零失败 |

因此计数是 **2 / 5**。基线已由 `48285201567` 的 lcov 记录并提交。

单文件抖动可达 5.98pp（`scripts/lib/release-utils.js`），已决定不改，由目录级下限吸收；聚合抖动实测 0.11pp，容差取 0.2pp。数据见 [代码覆盖率报告](./coverage-report.md)。

慢测试治理：① 固定并发度已完成；② `release.test.js` 的逐例 `t.test` **已经存在**，早先文档的"待办"是过时描述；③ 拆 `kill-workflow.test.js` 与 `research-replay.test.js` 是**当前最优先项**，因为它们是 2/3 失败率的直接原因。拆文件会改变 lcov 的记录集合，因此顺序是：先记录基线 → 拆文件 → 重记基线，不要一次提交同时改两件事。

### English

**Evidence rule (takes precedence over the rest of this section):** any conclusion about duration, convergence or timeouts must carry the **run id**, the **exit status**, and an explicit note on whether the process was **terminated by hand**. A conclusion missing any of the three counts as unproven: do not write it down and do not change concurrency, timeouts or test structure because of it. A run that was killed, interrupted or stopped from a task manager is **not** evidence about convergence or duration — this round produced exactly that mistake ("a local full-suite run never finishes"), later overturned by a run that ended on its own (650 tests, 8m00s, 0 cancelled); that claim has been retracted. A guessed cause may be written, but it must be kept apart from the observation and labelled as a guess.

`npm run test:coverage:lcov` emits both the text table and `coverage.lcov`; Node 20.19.0 supports `--test-reporter=lcov` (verified, not assumed), so the gate parses lcov rather than the human-readable table. `npm run coverage:gate` runs `scripts/coverage-gate.js` with zero dependencies.

Four rules: every tracked directory's branch coverage must stay above its floor; the overall branch coverage must stay above its floor; a loaded file must not report 0% line coverage; the never-loaded production file set must not grow. Floor = baseline − jitter − 0.2pp, and the baseline is only rewritten by an explicit `--update`. The earlier suggested floors (analysis branch 60, CLI branch 50) are deliberately not used: they sit below most files' current values and would let a regression through. The gate's `overall` covers the tracked directories only and is **not** the runner's `all files` line, which also counts `bin/` and the files directly under `scripts/`; never quote one as the other. A `directory-missing` rule also fails the build when a directory disappears from the report entirely, so the weakest directory cannot exit silently.

**A fifth rule, added because of measurement:** the gate reads the runner's `# tests` / `# fail` and compares them with `expectedTests` in the baseline. On a mismatch or any failure it reports `suite-incomplete` only and **skips every floor comparison**. Under instrumentation `kill-workflow.test.js` and `research-replay.test.js` are a coin flip against the 600 s budget: three `workflow_dispatch` runs on one commit gave one success and two failures, and a failed run drops line coverage from 90.08 to 86.55, worst case 54.33. That is an unfinished run, not a regression. **The same suite finishes 650 tests in 8 minutes locally at concurrency 4**, so try lowering CI's `--test-concurrency` to 4 first; split the files only if it still hits 600 s.

The gate is report-only today: it records failures without failing the build, and a missing baseline is loud but not red. It becomes blocking only after **five consecutive CI runs with no false positive**, recorded here with the date and run IDs. It has not been promoted yet, and the baseline is not recorded yet (record it once with `--update` after the first lcov-producing CI run and commit the result).

Per-file jitter reaches 5.98pp (`scripts/lib/release-utils.js`) and is deliberately left alone, absorbed by the directory floors; measured aggregate jitter is 0.11pp, so the tolerance is 0.2pp. See the [code coverage report](./coverage-report.md).

Slow-test governance: ① fixed concurrency is done; ② `release.test.js` already uses one `t.test` per mutation, so the earlier "pending" note was stale; ③ splitting `kill-workflow.test.js` and `research-replay.test.js` is now the top priority, because those two files cause the 2-in-3 failure rate. Splitting changes the lcov record set, so the order is: record the baseline, then split, then re-record — never both in one commit.

### 日本語

**証拠の規則（本節の他の記述より優先）**：所要時間・収束・タイムアウトに関する結論には、必ず **run 番号**、**終了ステータス**、そして **プロセスが人為的に終了されたかどうか** を添えてください。いずれかが欠けた結論は未証明として扱い、文書に書かず、並列度・タイムアウト・テスト構造の変更の根拠にもしないでください。`kill`・`Ctrl-C`・タスクマネージャで終了させた実行は、収束や所要時間の**証拠になりません**。今期はまさにその誤り（「ローカルの全体実行は終わらない」）を生み、後にある自然終了した実行（650 件・8 分 00 秒・cancelled 0）によって覆され、当該記述は撤回済みです。推測した原因は書いてかまいませんが、観測と分離し、推測であると明記してください。

`npm run test:coverage:lcov` はテキスト表と `coverage.lcov` の両方を出力します。Node 20.19.0 が `--test-reporter=lcov` に対応していることを実測で確認済みのため、ゲートは人が読む表ではなく lcov を解析します。`npm run coverage:gate` が `scripts/coverage-gate.js` を実行し、依存はありません。

四つの規則：追跡対象ディレクトリの分岐カバレッジが下限以上であること、全体の分岐カバレッジが下限以上であること、読み込まれたファイルが 0% 行カバレッジであってはならないこと、一度も読み込まれていない本番ファイルの集合が増えないこと。下限 = ベースライン − 揺らぎ − 0.2pp で、ベースラインは明示的な `--update` でのみ書き換えます。以前に提案された下限（解析層の分岐 60、CLI の分岐 50）は採用しません。多くのファイルの現状より低く、回帰を通してしまうためです。ゲートの `overall` は追跡対象ディレクトリのみで、runner の `all files` 行（`bin/` と `scripts/` 直下も含む）とは**異なり**、相互に引用できません。また `directory-missing` 規則により、あるディレクトリがレポートから完全に消えた場合も失敗します。

**五つ目の規則（実測により追加）**：ゲートは runner の `# tests` / `# fail` を読み、ベースラインの `expectedTests` と比較します。不一致または失敗がある場合は `suite-incomplete` のみを報告し、**すべての下限比較を飛ばします**。計測付きでは `kill-workflow.test.js` と `research-replay.test.js` が 600 秒の予算に対してコイントスになります。同一コミットでの `workflow_dispatch` 3 回は 1 成功 2 失敗で、失敗時は行カバレッジが 90.08 から 86.55、最悪 54.33 まで落ちます。これは回帰ではなく、テストが終わっていない状態です。**同じテスト群はローカルの並列 4 では 8 分で 650 件を完走します**。まず CI の `--test-concurrency` を 4 に下げ、それでも 600 秒に達する場合にファイルを分割してください。

現在は report-only です。失敗を記録しますがビルドは落としません。ベースラインが無い場合も赤くならず、目立つ形で警告します。**誤検知なしの CI が連続 5 回**そろってから阻塞に切り替え、その日付と run 番号をここに記録します。まだ切り替えておらず、ベースラインも未記録です（lcov を出す最初の CI の後に `--update` で一度記録してコミットします）。

単一ファイルの揺らぎは 5.98pp（`scripts/lib/release-utils.js`）に達しますが、意図的にそのままにし、ディレクトリ下限で吸収します。集合の揺らぎは実測 0.11pp のため、許容は 0.2pp です。実測値は[コードカバレッジ報告](./coverage-report.md)にあります。

遅いテストの治理：① 並列度の固定は完了。② `release.test.js` は既に改変ごとに `t.test` を持っており、以前の「未対応」は古い記述です。③ `kill-workflow.test.js` と `research-replay.test.js` の分割が現在の最優先です。2/3 の失敗率の直接原因だからです。分割は lcov のレコード集合を変えるため、順序は「ベースライン記録 → 分割 → 再記録」であり、一度のコミットで両方を変えてはいけません。
