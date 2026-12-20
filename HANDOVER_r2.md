# HANDOVER r2 — EcoLab R03 接手轮交接说明

日期：2026-12-12
分支：`ecolab-research-r03`（基线 `21cb816`；本轮提交数用 `git rev-list --count main..HEAD` 看，
清单用 `git log --oneline main..HEAD` 看。归档对应的提交号、提交数与哈希见
`review-final/recovery/RECOVERY_r2.md`——本文件在归档内，写自己的提交号同样会自我指涉）
版本：6.2.1

---

## 一、本轮做了什么

| 任务 | 内容 | 提交 | 状态 |
| --- | --- | --- | --- |
| 阶段 0 | 包完整性、环境重建、失败复现、改动前基线 | `4157137` | 完成 |
| A | 修复 ψmin 门控（唯一的必需项失败） | `cdd10e4`、`8b741c7` | **PASS** |
| B | 三项分析：Foerster WT 重拟合、真实 OD600 窗口敏感性、λ=1 措辞 | `c5d46ee` | **PASS** |
| C | 修复 `batch_resume.py` 的 summarize bug，并在 9000 组规模上复核合并 | `41c5c6d` | **PASS** |
| D | 登记表、提交说明、两篇论文更正与重生成 | `80ae656`、`de669d1` | **PASS** |
| E | 浏览器人手验收清单与目录 | `63d64a5` | 完成（待你执行） |
| F | 归档与独立恢复验收 | `5d69d55`、`c0acde6`、`baea292` | **PASS** |

### 阶段 0 关键数字

- 两个压缩包 `unzip -t` 无错误；条目数 2846 / 182 与任务书一致。
- 环境与上轮完全一致：macOS 27.2.1 arm64、Node 22.23.4、npm 10.9.9、Python 3.13.12，
  numpy 2.5.5 / scipy 1.18.1 / pytest 8.4.2 / pandas 3.1.2 / matplotlib 3.11.2。
- 三份 XLSX 的 SHA-256 与 `acquisition.json` 逐份一致。
- 失败复现 2/2：`-4.9999999999998455` vs `null`，与上轮数值相同。
- 改动前基线：Node **988 项（987 通过 / 1 失败 / 0 跳过）**、Python **135 通过**——与预期一致。

### 任务 A

根因实测确认：失败算例 `cycles=[{cycle:0, violations:0}]`、主拟合 `converged=true`，
ψmin 未收敛点为 0，只有 κ 与 zMIC 各 1 个。改动只落在门控调用处：
`fitLevelInconsistent = !audit.fit.converged || 最后一轮 violations > 0`，
为假时只降级 `status !== "ASSESSED"` 的剖面。**未改测试、未改阈值、未新增输出字段。**

- 目标用例连跑 3 次全过；`kill-profile-restart` 4/4；`kill-workflow` 17/17；
  **全量 Node 988/988**；Python 135；replay 47；published-regression 2；
  `check:reproducible` 179 文件逐字节可复现。

### 任务 B

- **B1**：F:WT 是 12 个浓度的剂量反应序列，**不是无药对照**（该组无零浓度行）。
  含第 12 条（−125.19，低于 ψmin 下界 −100）时 SSE 从 0.386 升到 725.36（约 1878 倍），
  ψmin 与 κ 触边界，条件数 23.97 → 4.41×10⁷，相关矩阵退化为 ±1。主结果 ψmin=−4.754 是外推，
  与 κ 的相关 −0.9019，属识别性问题。**排除依据未核验**（原始 time-kill 序列不在库），
  相关结果为条件性证据。已同步更正来源表中 6 个 F 组的"无药对照"记录。
- **B2**：重建窗口筛选，R²≥0.995 下 **180/186 逐位复现**（n/t0/t1/slope）。
  另 6 条是上轮固定回退窗口（首个 5 小时）的退化曲线，已判为无信息并剔除。
  三阈值结果：λ = 0.442 / 0.666 / 0.588，斜率均值 0.0846 / 0.0929 / 0.0519。
- **B3**：λ=1 是手册第 07 步公式在 21 组夹具（每组 5 点、df=3）上的计算结果；
  正式运行的 1800 个数据集中，m=5 的 λ 中位 0.6112、仅 0.11% 触及 1，m=12 中位 0.2986、无一触及 1。
  四方法在夹具上**状态相同但点估计不同**（WLS 与 OLS 的 κ 差 0.031）。

### 任务 C

- bug 确认：`kind='formal' if a.kind=='summarize' else a.kind` 导致 audit 目录汇总必报
  `Output configuration mismatch`。
- 修复：新增可选 `--kind`，省略时从 `config.json` 读回。
- **formal 行为逐字节不变**（`repeats=1` 下三个文件 SHA-256 相同）。
- audit-smoke 30 分片：合并输出与交付逐字节一致。
- **9000 组全量重跑完成**：分批生成 18000 个分片，用修复后的脚本合并，
  与交付的 `audit.csv` / `cycles.csv` **SHA-256 相同，数值最大绝对差 0.0**。

### 任务 D

登记表 31 步全部重填（版本/输入哈希/命令/依赖/种子/重复数/输出/时间/退出码/结论/异常），
新增 #14b；#12 降为 INCOMPLETE；#18 第二阶段改为 BLOCKED；#21 按 C4 口径重写；
#24 改为 PASS（F 完成后）。两篇论文从 md 重新生成 html 与 docx，
docx 用 python-docx 直接构建，`w:vertAlign` 计数 49 / 165（上下标未丢失）。
首轮生成时表格内的转义竖线 `\|` 被当成列分隔符（第二篇那张表被切成 13 列，源文件是 9 列），
`de669d1` 改为按未转义竖线切分并还原 `\|`，两篇论文的 html 与 docx 均重新生成。

### 任务 F

归档（含 `.git` 与手册 docx）已重打并重做独立验收：在项目外目录解压 → 重建 venv
（`pip check` 无冲突）→ 步骤 9 六条命令全部退出 0 → 步骤 11 四方法输出与归档**逐字节一致**
→ 哈希逐项全部通过（项数见 `review-final/recovery/RECOVERY_r2.md`）。归档的体积、文件数与 SHA-256 见 `review-final/recovery/RECOVERY_r2.md`
（本文件在归档内，写归档自身的体积和哈希都会自我指涉，故不在包内重复）。

首版归档的 `MANIFEST.sha256` 只有 871 行：生成时用 `-name 'MANIFEST.*'` 想排掉两份清单，
结果把 `docs/provenance/2026-12-10/MANIFEST.json` 也一起排掉了（它同样叫 `MANIFEST.*`）。
该文件在归档里但没被哈希覆盖。已改为只排除顶层两份清单，重新生成 872 行、重打归档、重做验收。

---

## 二、登记表最终状态

| 状态 | 条目 |
| --- | --- |
| PASS | #1–#11、#13、#14b、#15、#17、#18（第一阶段）、#19–#23、#24、#25–#31 |
| **FAIL** | #14（原行，按任务书保留，已由 #14b 修复） |
| **BLOCKED** | #16（Antunes 16 组来源未识别）、#18 第二阶段（单一浓度） |
| **INCOMPLETE** | #12（浏览器人手验收） |

---

## 三、未解决事项

1. **Antunes 16 组来源未识别**（BLOCKED）。需要你提供论文 DOI 或补充材料。
2. **真实数据第二阶段不可识别**（BLOCKED）。OD600 只有单一浓度，不满足 ≥5 浓度水平。
3. **22 组派生数据为条件性证据**。Foerster 6 组原始 time-kill 序列不在库；
   WT 第 12 条的排除依据未核验。
4. **浏览器人手验收未完成**（INCOMPLETE）。见第四节。
5. **`stage1_real_summary.json` 的 λ=0.373 不可复现**。模块公式在交付的 186 条方差上给 0.640
   （剔除 6 条退化为 0.662）。经你确认，论文与登记表改写为重算值并注明差异，未改写历史数字。
6. **"一条命令自动闭环"未满足**。宿主 broker 有 8192 条记录容量上限，9000 组审计必须分 9 段执行。
   修复后的脚本解决了 kind 识别，但没有解决单命令吞吐上限。
7. **`build:clean` 被批量删除保护拦截**（180 文件 > 阈值 50）。按 4.7(d) 把 `dist` 移出工作区后重建，
   未修改 `clean-dist.js`。这是环境限制，换机器可能不再出现。
8. **偏离清单**：D1（`kill-workflow.js` 门控粒度）、D2（`batch_resume.py` summarize）、
   D3（新增 `real_stage1_sensitivity.py`）。见 `review-final/DEVIATIONS.md`。
9. **归档内 `ACCEPTANCE.md` 的 #24 指向 `RECOVERY_r2.md`，而该报告刻意不在归档内**
   （否则哈希自我指涉）。报告在交付的 `review-final/recovery/` 中。

---

## 四、给你的待办

### 1. 浏览器人手验收（完成后 #12 才能改 PASS）

按 `review-final/browser-manual-checklist.md` 操作：

```bash
npm run build:web
python -m validation.local_research_server --port 4173   # 占用时用 4174
# 打开 http://127.0.0.1:4173/ → 点击「两阶段 Regoes 研究」
```

需要交回：四种方法的运行截图（每张同时含输入文件名、方法、运行状态、结果）、
四份改名后的 JSON、非法输入表的勾选结果、填好的 `results-template.csv`。
放入 `review-final/browser-manual/`。

### 2. 原始数据（完成后 #16 与 #18 第二阶段才能重评）

- **Antunes**：论文 DOI 或补充材料。**不要让我猜是哪一篇**。
- **Foerster 2016**：原始 time-kill 数据（含补充文件），用于重新评估 −125 记录的排除依据。

材料到位后按任务书第十二节（任务 G）执行，结果单独放 `R03-supplement/`，不改动已冻结的主交付。

---

## 五、交付物与校验

| 文件 | 内容 | SHA-256 |
| --- | --- | --- |
| `ecolab-r03-code-v2.zip` | 完整项目树（含 `.git` 与本轮全部新提交） | 见 `deliverables/SHA256SUMS.txt` |
| `ecolab-r03-outputs-v2.zip` | `review-final/` 与 `review-baseline/` | 见 `deliverables/SHA256SUMS.txt` |
| `archive/ecolab-r03-v2-20261212.tar.gz` | 自包含归档（含手册 docx） | 见 `review-final/recovery/RECOVERY_r2.md` |

哈希与体积刻意不写进本文件：本文件本身在 `code-v2.zip` 与归档内，写进去就会自我指涉
（内容一变，哈希和字节数就跟着变，永远对不上）。`deliverables/SHA256SUMS.txt` 与
`RECOVERY_r2.md` 都在三个包之外，是哈希的唯一权威来源；体积用 `ls -l` 看即可。

- `ecolab-r03-code-v2.zip`：完整项目树（含 `.git`，13 个新提交），排除 `node_modules`、`.venv`、`dist`、
  `__pycache__`、`.pytest_cache`、`*.pyc`、`.DS_Store`。
- `ecolab-r03-outputs-v2.zip`：`review-final/` 与 `review-baseline/`。
- 原始上传的两个压缩包未做任何修改。

## 六、环境限制记录（供下一轮参考）

| 限制 | 表现 | 绕行方式 |
| --- | --- | --- |
| 单条命令 600 s 上限 | `npm test` 约 267 s，八阶段更久 | 长任务分段，用可断点续跑的脚本 |
| 宿主 broker 8192 条记录上限 | 9000 组审计写 18000 文件时被终止 | 分 9 段生成，合并仍用原脚本 |
| 批量删除保护（阈值 50） | `build:clean` 删除 180 文件被拒 | 把 `dist` 移出工作区后重建 |
| 重任务并行 | `build:public` 首轮超时假失败 | 全部串行 |
| docx 转换器 | 压平 `<sub>/<sup>/<i>/<b>` | 用 python-docx 直接构建 |
