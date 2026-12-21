# 选项 B 执行手册：撤回派生子集

- 日期：2026-12-10
- 状态：**未执行**。本文件的存在是为了让"一个决定即可执行"，不是执行记录。
- 上游：`docs/data-license-note.md`（风险与选项）、`docs/provenance/README.md`（证据）

## 触发日期

| 字段 | 值 |
| --- | --- |
| 邮件发出日 | **待填**（发送后写入 `data/derived/licence-deadline.json`） |
| 触发日期（= 发出日 + 28 天） | **待填** |
| 提前提示（= 触发日 − 7 天） | 由 `node scripts/licence-deadline.js` 打印 |

规则写死：**触发日期 = 邮件发出日 + 28 个日历日**，不按工作日顺延，不因"再等等"延后。邮件没发出就没有触发日期，脚本会一直打印"未排期"——这是有意的，避免一个不存在的截止日被当成已排期。

到期日当天要做的两件事（脚本已备好，**本轮不执行**）：

```bash
node scripts/licence-deadline.js            # 打印状态，剩 7 天以内会告警
node scripts/licence-deadline.js --snapshot # 到期日当天跑，重新抓取并比对元数据
```

## 0 触发规则

**邮件发出日起 4 周内没有书面回复 → 执行本手册。** 有回复时按回复内容改选项，不执行。

判定"回复"的标准：作者本人（Aida 或 Ying）以邮件明确回答"是 / 否 / 有条件"。自动回复、共同作者以外的转述、口头承诺都不算。

执行前要做的唯一一件事：把 `docs/author-licence-request.md` 的发送日期与渠道记进 §7。

## 1 删除清单（逐文件）

### 1.1 内置数据集（仓库当前托管，6.9 MB）

| 路径 | 字节 | 处置 |
| --- | ---: | --- |
| `data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json` | 4 295 960 | **删** |
| `data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.csv` | 2 559 206 | **删** |
| `data/datasets/figshare-bw25113-growth-v1/checksums.json` | 8 690 | **删**（校验和是数据的指纹，留着等于留一份可复原的清单） |
| `data/datasets/figshare-bw25113-growth-v1/README.md` | 8 788 | **保留**，改写为"已撤回 + 原因 + 证据链接" |

### 1.2 验证数据集（17 MB）

整个目录下的**数据文件**删除，`README.md` 保留并改写：

| 目录 | 数据文件 | 字节 |
| --- | --- | ---: |
| `validation/datasets/figshare-cond00003-replicates-v1/` | `.json` + `.csv` + `checksums.json` | 5 641 451 |
| `validation/datasets/figshare-cond00007-cross-round-v1/` | `.json` + `.csv` + `checksums.json` | 7 111 327 |
| `validation/datasets/figshare-cross-condition-panel-v1/` | `.json` + `.csv` + `checksums.json` | 4 192 723 |
| `validation/datasets/figshare-ecoli-bw25113-defined-media-v1/` | `.json` + `.csv` + `checksums.json` | 892 543 |

`validation/datasets/__init__.py`、`canonical.py`、`reference.py`、`synthetic.py` 保留——它们不含量测数据。

### 1.3 黄金示例（54 MB）

`data/examples/` 下 11 个文件全部**删**。它们是内置数据的完整研究输出，逐条记录含 OD 观测值，删除数据集而保留示例等于换个文件名继续分发。

删除后 `scripts/generate-example-research.js` 的产物不再入库，CI 的示例校验改为"可选产物"。

### 1.4 派生结果（`data/derived/`，约 1.2 MB）

这些文件**不删**，理由要写清楚：它们是统计量（方差、RMSE、相关系数、计数），不是可复原的量测序列，不含逐条 OD。著作权不保护事实与数据本身，只保护表达；把 1 004 个条件压成 44 个数不构成对原始数据的替代。

**唯一例外**：`data/derived/figshare-bw25113-expanded-validation/observations.csv`（648 198 B）含逐条观测，**删**；同目录的 `model-scores.csv`、`heldout-trajectories.csv`、`ecolab-results.json` 保留。

### 1.5 不删的

- `data/raw/`：本来就不入库（`.gitignore` 排除），本地副本不属于分发。
- `docs/provenance/`：证据归档，属于合理使用范围内的引用与哈希，必须留。
- `validation/results/`：同 §1.4 的统计量逻辑。

## 2 注册表与审计的改动点

| 文件 | 改动 |
| --- | --- |
| `data/registry/datasets.json` | `figshare-bw25113-growth-v1` 的 `status` 改为 `withdrawn_pending_licence`；`licenseStatus` 保持 `unverified_…`；新增 `withdrawnAt` 与 `withdrawnReason`；删除 `paths` 与 `artifactIntegrity` |
| `data/registry/sources.json` | 不动。来源条目是引用，不是分发。 |
| `scripts/audit-data.js` | ① 允许 `status === "withdrawn_pending_licence"` 且无 `paths` 的记录通过；② 撤回态**不得**再要求 `artifactIntegrity`；③ 若撤回态仍存在 `paths` 指向的文件，报错；④ `evidenceArchive` 仍必须可读 |
| `scripts/coverage-gate.js` | 无改动 |
| `data/derived/coverage-baseline.json` | 若删除测试导致 `expectedTests` 下降，用 `--allow-loss=<n> --reason "option B: bundled dataset withdrawn"` 记录，不得静默下调 |

## 3 测试的跳过逻辑改动点

| 文件 | 现状 | 改动 |
| --- | --- | --- |
| `src/tests/real-dataset.test.js` | 载荷缺失时 skip | 无需改：删除后自然全 skip，但要在 README 说明"这不是回归" |
| `scripts/tests/deposit-structure.test.js` | 工作簿缺失时 skip | 同上 |
| `src/app/tests/research-dataset-loader.test.js` | 用夹具，不读真实文件 | 无需改 |
| `src/app/tests/research-api-integration.test.js` | 读 `data/datasets/` 真实文件 | **改**：改为纯夹具，或加 `skip` 守卫 |
| `src/app/tests/web-build.test.js` | 断言构建产物含数据集 | **改**：撤回后构建不含数据集，断言改为"不含" |
| `src/app/tests/research-export.test.js` | 导出披露含数据集指纹 | **改**：披露改为"数据集已撤回" |
| `scripts/tests/generate-example-research.test.js` | 校验示例产物 | **改**：产物不存在时 skip |

## 4 黄金示例的处理

`data/examples/ecolab-stage6-research-{6.0.0,6.1.0,6.2.0,6.2.1}.json` 是回放契约的锚点。删除它们会打断"同一输入可复现同一输出"的证据链。

处置：

1. 删除文件本身；
2. 在 `docs/release-checklist.md` 加一条勘误块，说明 6.0.0–6.2.1 的回放锚点已随数据集撤回而失效；
3. **不重新生成**（没有数据就生成不了，生成假的更糟）；
4. `scripts/check-reproducible-build.js` 的示例比对改为"示例缺失时跳过并打印原因"。

## 5 执行步骤（按顺序）

1. 建分支 `option-b-withdraw`；
2. 按 §1 删除，`git rm` 而非 `rm`，保留历史（**不**改写历史、**不** force push——改写历史会让已经克隆的人以为数据从未存在，那才是真的掩盖）；
3. 按 §2 改注册表与审计，跑 `npm run audit:data` 直到通过；
4. 按 §3 改测试，跑全量；
5. 按 §4 处理示例；
6. 三份 README 的许可段改为"已撤回"，中英日同步；
7. 打 tag `6.2.2-withdrawn`（**版本号变更需单独授权**，本手册不预设）；
8. 在 GitHub Release 说明里写明撤回原因与证据链接；
9. 若已发布过 `dist/`，一并下线。

## 6 执行后仍然留下的东西

- `docs/provenance/` 的证据与哈希：保留，且必须保留——否则无法证明"我们曾经有过什么、为什么撤"。
- 所有统计结论：保留。撤回数据不撤回结论，但每条结论要加"数据已撤回，无法在本地复算"的标注。
- `docs/sigma-audit.md`、`docs/deposit-structure.md`、`docs/bridging-correction.md` 等：保留，同样加标注。

## 7 发送记录（执行前填写）

| 项 | 值 |
| --- | --- |
| 邮件发出日期 | 待填 |
| 收件人 | 待填 |
| 渠道 | 待填 |
| 4 周截止日 | 待填（发出日 + 28 天） |
| 回复 | 待填 |

## 8 本手册不覆盖的

- **不覆盖**作者回复"有条件同意"时的处理。那需要按条件逐条评估（例如"仅限非商业"会与 MIT 代码许可共存，但需要改 README 与注册表字段），不在"一个决定即可执行"的范围内。
- **不覆盖** `data/examples` 之外的其他分发渠道（如已发布的网页应用缓存）。若存在，需单独排查。
