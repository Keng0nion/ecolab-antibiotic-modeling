# 数据许可说明与三个处置选项（P0/L3）

- 写于 2026-12-10；**本文只做判断与选项，不执行任何删除或撤回**
- 一手证据：`docs/provenance/2026-12-10/`（7 份原始响应 + `MANIFEST.json`，抓取时间 2026-12-10T06:04:08Z）
- 相关任务：P0/L1（取证）、P0/L2（注册表措辞）

## 1. 事实（只陈述能复核的）

| 对象 | 来源 | 陈述 |
| --- | --- | --- |
| 沉积 `10.6084/m9.figshare.28342064` | Figshare API v2 `license` 字段 | `null`（`value`/`name`/`url` 全空）。四个 article（28342064、28342031、28746800、28342034）**全部如此** |
| 同一个 DOI | DataCite REST `rightsList[0]` | `cc-by-4.0`，`Creative Commons Attribution 4.0 International` |
| 沉积 `10.6084/m9.figshare.31239436` | Figshare API v2 `license` 字段 | `null`（`value`/`name`/`url` 全空） |
| 同一个 DOI | DataCite REST `rightsList[0]`（2026-12-25 核对） | `cc-by-4.0`，`Creative Commons Attribution 4.0 International` |
| 论文 `10.1038/s41597-025-05356-3` | Crossref（`tdm` 与 `vor` 两条）、Nature 页面 | **CC BY-NC-ND 4.0** |

**两个官方注册中心对同一份数据给出不同答案**：Figshare 说没有许可，DataCite 说 CC BY 4.0。论文的 NC-ND 是第三个独立陈述，作用对象是文章，不是数据。

因此本项目能确定的最强陈述只有一句：**沉积的许可状态未核实**。任何"可以再分发"或"不可以再分发"的断言都超出了证据。

## 2. 风险：NC-ND 与"提交归一化子集"是什么关系

两个条款要分开看，因为它们指向不同的动作。

**ND（禁止演绎）针对"改编"。** 本项目做的是：把 `BW25113_Growth_Round01.xlsx` 的 `Sheet1` 读出来，抽出 12 条曲线、528 个观测，重排为 `observation-dataset` JSON/CSV，并把 44 个化合物浓度逐条复制进每个观测的 `conditions`。这不是逐字节复制，而是**格式转换 + 子集选择 + 结构重组**。它是否构成 CC 意义上的 "Adapted Material"，取决于是否"以需要许可的方式修改、转换或基于原作创作"。**格式转换通常被视为改编**（CC 官方 FAQ 对 "adapted material" 的说明把转换与修改并列）。所以：**若最终适用的是论文的 NC-ND，则已提交的归一化子集存在实质风险**，而不是形式风险。

**NC（非商业）针对"用途"。** 本项目定位是教学与研究。教学是否算商业（尤其在高校、付费培训、商业课程包场景）本身有争议。**本项目不应自行断言"非商业"**，这也是给作者写信时必须问清的一项。

**已入库的 `data/raw` 三份 XLSX 不在此列**：它们被 `.gitignore` 排除、不在仓库、不在 Release 里（`git ls-files data/raw` 只有 `acquisition.json`）。风险只落在**派生产物**上。

**风险不对称**：如果真实许可是 DataCite 的 CC BY 4.0，那么现状完全合规，撤下反而是过度反应；如果是论文的 NC-ND，现状有实质风险。**在没有作者书面确认前，两种可能都不能排除**——这正是"未核实"的含义。

## 3. 受影响的文件清单与体积

只列**已提交进仓库**的派生产物（本机实测，2026-12-10）：

| 目录 | 体积 | 内容 | 与沉积的关系 |
| --- | ---: | --- | --- |
| `data/datasets/figshare-bw25113-growth-v1/` | **6.56 MiB** | 归一化 JSON（4.10 MiB）、CSV（2.44 MiB）、数据卡、校验和 | **直接派生**：528 个观测逐点来自 `Round01.xlsx` |
| `validation/datasets/figshare-cond00003-replicates-v1/` | 5.4 MiB | 504 条曲线 / 21 792 观测 | **直接派生** |
| `validation/datasets/figshare-cond00007-cross-round-v1/` | 6.8 MiB | 564 条曲线 / 24 384 观测 | **直接派生** |
| `validation/datasets/figshare-cross-condition-panel-v1/` | 4.0 MiB | 24 条件 / 288 曲线 / 12 672 观测 | **直接派生** |
| `validation/datasets/figshare-ecoli-bw25113-defined-media-v1/` | 0.86 MiB | 5 培养基 / 43 曲线 / 1 733 观测 | **另一沉积**（`31239436`，Figshare API 元数据许可为 null；DataCite 记录 `cc-by-4.0`，2026-12-25 核对） |
| `data/derived/` | 2.34 MiB | k-shot、conformal、prediction band、OD range、N0 信息等 | **间接派生**：含由上述数据算出的统计量与逐条件数值 |
| `data/examples/` | **83.12 MiB** | 黄金示例 6.0.0–6.2.3 的 JSON/MD | **间接派生**：示例里嵌了数据集与逐点预测 |
| 合计 | **≈ 109.0 MiB** | | |

对照：原始 XLSX 三份共 **4.26 MiB**，且**不在仓库里**。

**这个比例本身就是结论**：仓库里与这份数据相关的体积，**95% 是派生产物，只有 5% 是原始文件，而原始文件恰恰没有提交**。若要处置，处置对象是派生产物，不是原始数据。

Release 资产：本机没有 `dist/`，本轮未构建；`audit:release` 的作用是确认发布产物不含 `data/raw/` 与 `.xlsx`。若曾发布过带 `data/datasets` 或 `data/examples` 的资产，它们属于同一批风险，**需要你确认后另行处理**（我不动已发布资产）。

## 4. 三个选项

### 选项 A：维持现状，等作者回复

- **动作**：无代码或数据改动；保留 L2 已完成的措辞更正（注册表与文档不再声称可再分发）。
- **优点**：不破坏任何现有能力；若作者确认 CC BY 4.0，一切照旧，零返工。
- **缺点**：在回复到达前，仓库持续托管可能构成改编的派生物；风险窗口 = 邮件往返时间。
- **对测试的影响**：无。
- **对可复现性的影响**：无。
- **适合**：你判断作者大概率会确认（DataCite 的 CC BY 4.0 就是他们自己填的）。

### 选项 B：只保留校验和与获取脚本，从仓库与 Release 移除派生数据

- **动作**：删除 `data/datasets/*`、`validation/datasets/*`、`data/derived/*`、`data/examples/*` 中由该沉积派生的部分；保留 `acquisition.json`（校验和与 URL）、`scripts/acquire-figshare-bw25113.js`、`scripts/extract-figshare-bw25113.js`。任何人可用一条命令在本地重建。
- **代价（必须提前说清）**：
  - **`npm test` 会大面积变红**：`dataset-import`、`research-*`、`published-regression`、`real-dataset`、`analysis-manifest-public`、`web-build` 等依赖内置数据集的测试将失去夹具。约需新增"无载荷时跳过"的分支，等同于把 A5 的跳过逻辑推广到更多文件。
  - **黄金示例必须删除**（6.0.0–6.2.3 全部），但红线禁止"重新生成黄金示例"——删除与重新生成是两件事，删除是允许的，代价是历史版本的可比性断裂。
  - **B 线全部结论失去可复核性**：`accuracy-k-shot.json`、`conformal-*.json` 等被删后，读者只能重跑 Python 脚本；而重跑需要先下载 4.26 MiB 原始数据。
  - `audit:data` 会失败（它要求 5 个产物路径存在），需要同步改门禁。
- **优点**：风险归零，且**不损失可复现性**（获取脚本 + 校验和足以重建）。
- **适合**：你判断作者可能不回复，或回复不利于再分发。

### 选项 C：只保留汇总统计

- **动作**：删除逐点数据，只保留聚合量（条件均值、方差分量、覆盖率数字）与生成它们的脚本。
- **代价**：
  - **几乎所有"真实数据"测试失效**：导入、质控、拆分、回放、研究包都建立在逐点观测上；只剩汇总统计时这些测试没有输入。
  - **B 线结论降级为"报告过的数字"**：无法再从仓库内复核，只能引用文档。这与"每个数字必须来自命令输出"的项目纪律冲突。
  - **教学模拟不受影响**（它用 `data/legacy` 参数，不用这份数据），但**研究工作区整块失去真实数据**。
- **优点**：体积最小（< 1 MiB），且仍能支撑文档里的统计结论。
- **缺点**：可复现性最差，且**最难向读者解释**——"我们有结论但没有数据"比"我们没有数据"更难辩护。
- **适合**：只有在作者明确拒绝再分发、且你不愿接受选项 B 的测试返工时。

## 5. 我的建议（供你决定，不代替你决定）

**先走 A，并把 A 的窗口设为有时限的**：邮件发出后 4 周内无回复，自动转入 B。理由是 DataCite 的 CC BY 4.0 是作者自己填进 DOI 元数据的，书面确认的概率不低；而 B 的代价（测试大面积返工 + 黄金示例删除）在确认到来后无法回收。

**不建议 C**：它同时损失可复现性与可解释性，换来的只是体积，而体积从来不是这个项目的约束。

## 6. 不执行的部分

本文**没有**删除、移动或撤回任何文件；**没有**修改 Release；**没有**联系作者（邮件草稿在 `docs/author-licence-request.md`，由你发送）。注册表与文档的措辞更正在 L2 已完成，那是"不再声称"，不是"撤回数据"。

## 7. L2 实际改了什么，以及一处必须说明的分歧

**改了的（措辞层，不改行为）**：

| 位置 | 改动 |
| --- | --- |
| `data/registry/datasets.json` | `licenseStatus` → `unverified_deposit_license_paper_is_CC-BY-NC-ND`；`redistributionLicense` 删除，改为 `licenseEvidence`（含 `sourceLicenseVerified: false`、证据归档路径、冻结产物声明） |
| `data/registry/sources.json` | 同一条记录的 `license` 改为同一状态 + 冲突证据 |
| `data/raw/.../acquisition.json` | 由 `scripts/acquire-figshare-bw25113.js` 重新生成，`license` 改为状态 + 冲突证据 |
| `scripts/audit-data.js` | 门禁从"必须声称可再分发"改为"要么声称并可交叉核对，要么记录未核实且**必须**带可读证据"；未核实路径禁止 `sourceLicenseVerified: true` |
| `README.md` / `README.en.md` / `README.ja.md` | 许可段落改为未核实 + 冲突三方 + 两个文档链接 |
| `docs/` 12 处、`blueprints/` 2 处 | 把作为事实陈述的 `CC BY 4.0` 改为未核实措辞 |
| `src/cli/info.js` | `license` 字段在没有 `redistributionLicense` 时回退到 `licenseStatus`，避免把"未核实"显示成"没有许可" |
| `src/app/research/export.js` | 导出披露从 `CC BY 4.0` 改为 `unverified (Figshare API null; DataCite CC BY 4.0; article CC BY-NC-ND 4.0)` |
| `src/tests/dataset-registry.test.js` | 新增一条契约测试：内置数据若为未核实状态，必须带证据、必须 `sourceLicenseVerified: false`、且不得再出现 `redistributionLicense` |

**没改的，以及为什么**：

`data/datasets/figshare-bw25113-growth-v1/*` 的字节**保持原样**，其中 `metadata.license` 仍是 `CC-BY-4.0`。

这不是遗漏。实测发现这些字节是**锁定研究工作流契约的一部分**：把它们改掉会让 `matchedBundledArtifact` 仍为真、但 `workflowEligible` 变假（"Bundled normalized JSON artifact SHA-256 does not match the supported contract."），并同时打断三件事——黄金示例 `ecolab-stage6-research-6.2.3.json` 的逐字节复现测试、`data/derived/parameter-precision.json` 的复现测试、以及 `od-observation-model-workflow` 的 `CONTENT_HASH_MISMATCH`。而红线明确"不重生成黄金示例"。

**因此采取的处理**：注册表的 `licenseStatus` 是**活权威**，冻结产物保留历史字节；两者的分歧**必须显式声明**，否则 `audit:data` 失败——`licenseEvidence.frozenArtifactLicense = "CC-BY-4.0"` 就是那个声明，`audit-data.js` 会检查：归一化产物的 `metadata.license` 要么等于活状态，要么等于声明的冻结值，其它一律拒绝。这样"分歧"是被记录的状态，而不是被遗忘的例外。

**如果要把冻结产物也改掉**，需要一次**数据集版本升级**（`figshare-bw25113-growth-v1@1.0.0` → `1.1.0`）+ 重新生成黄金示例 + 更新工作流契约哈希 + 重记发布回归基线。这是四件事一起动，属于你列表里"要改版本号"的停止条件，**我没有做**，等你决定。
