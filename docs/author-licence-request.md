# 致原作者的许可与数据说明询问（P0/L4 草稿）

- **状态：草稿，未发送。** 由你审阅、填写方括号内容后自行发送。
- 收件人建议：通讯作者 Bei-Wen Ying（筑波大学），并抄送第一作者 Honoka Aida；若 Figshare 记录里留有联系邮箱，一并抄送。
- 依据：`docs/provenance/`（一手证据）、`docs/data-license-note.md`（风险与选项）。
- 发送前请确认两件事：① 方括号里的姓名/单位；② **"非商业"这一表述是否与你的实际使用一致**——如果这门课有付费版本或用于商业培训，必须改写，否则就是虚假陈述。

---


> **（T6，2026-12-10 追加）发送时请把下面这一块放在正文最前面，其余内容作为支撑材料附后。** 原草稿的问题散在四节里，收件人需要读完才知道该回答什么。
>
> ---
>
> 我们只需要您对**一个问题**的回答，其余都是背景：
>
> **您是否同意我们以署名方式（Aida & Ying, *Scientific Data* 2025，DOI 10.1038/s41597-025-05356-3），在 GitHub 仓库与 Release 中再分发由该沉积归一化得到的派生子集（JSON/CSV，约 6.9 MB，含逐条 OD600 观测）？**
>
> - **是** —— 我们保留现有文件，并按您指定的署名格式标注。
> - **否** —— 我们在收到回复后 7 天内删除派生子集，保留取数脚本与校验和，并在仓库中说明原因。
> - **有条件** —— 请写下条件（例如仅限非商业、仅限教学、需逐次申请、需特定署名格式），我们按条件执行。
>
> 若您不便回答，回复"请删除"我们同样照办，不需要给出理由。
>
> ---
>
> **另外两个只读问题**（不影响上面的决定，但会影响我们的引用是否准确）：
>
> 1. Figshare 记录 `30780101`（Miyahara 等，UPEC 氨苄西林单细胞存活）的许可字段同样为空。那份数据不是您课题组的，如果您知道该由谁确认，烦请告知。
> 2. 我们引用了 GitHub 仓库 `kawano270/medium_drug_interplay`（Kawano、Araki、Ying），该仓库根目录没有 LICENSE 文件。若这是您课题组的成果，能否确认其许可？
>

## 中文版

**主题：关于 Figshare 数据集 10.6084/m9.figshare.28342064 的许可确认与几点方法学询问**

尊敬的 Ying 教授、Aida 博士：

您好。我是 [姓名]，[单位/职位]。我们开发了一个用于教学与研究的小型开源工具 Ecolab，用于演示抗生素作用下细菌种群动态的建模与不确定性分析（代码以 MIT 许可发布）。在构建教学与研究案例时，我们使用了你们发表于 *Scientific Data* 的工作：

- 论文：Aida H, Ying B-W, "Population Dynamics of *Escherichia coli* Growing under Chemically Defined Media", *Scientific Data* (2025), doi:10.1038/s41597-025-05356-3
- 数据：Figshare, doi:10.6084/m9.figshare.28342064

**一、许可确认（最要紧的一项）**

我们遇到一个无法自行解决的矛盾，想请你们确认：

1. 该沉积在 Figshare 上的元数据（API v2，四个 article：28342064、28342031、28746800、28342034）**license 字段为空**，即未声明许可；
2. 同一 DOI 在 **DataCite 的元数据里记录为 CC BY 4.0**；
3. 而论文本身为 **CC BY-NC-ND 4.0**。

我们不清楚哪一项代表你们对**数据**的真实意图。具体想请你们确认：

- 数据（而非论文）适用哪一份许可？
- 若是 CC BY 4.0：我们是否可以再分发**归一化后的子集**（见下）并保留署名？
- 若是 CC BY-NC-ND 4.0：把 XLSX 转成 JSON/CSV、抽取部分曲线并重组字段，是否被你们视为 "Adapted Material"？若被视为改编，我们不会继续再分发，改为只保留校验和与获取脚本。

**二、我们再分发了什么（如需要，我们可以立即撤下）**

目前在一个公开 GitHub 仓库中，与你们数据相关的派生产物包括：

- 从 `BW25113_Growth_Round01.xlsx` 的 `Sheet1` 抽取的 **12 条完整曲线、528 个观测**（Cond00003，未扣空白 OD600），存为 JSON 与 CSV，并逐点保留原始数值、未做 OD→CFU 转换；
- 另外三个子集：Cond00003 的 504 条曲线、Cond00007 跨三轮的 564 条曲线、24 个条件的 288 条曲线面板；
- 由上述数据计算的统计量（方差分量、预测覆盖率等）与若干示例输出文件。

**原始 XLSX 文件没有进入仓库**，仓库只保存校验和与获取脚本；任何使用者需自行从 Figshare 下载。

**三、几个方法学问题（用于判断我们的模型假设是否成立）**

1. **冻存库**：Rounds 01–07 是否使用**同一批冻存菌株**（同一 glycerol stock / 同一批过夜培养）？这决定我们能否假设各轮的初始种群 N0 相同。
2. **接种量记录**：方法里写明以 1,000 倍稀释接种，但是否有 **t0 的 CFU 平板计数**或实际接种 OD 的记录？哪怕只有部分轮次有，对我们判断批次差异也很有价值。
3. **轮次与板的对应**：每个 Round 对应几张 96 孔板？板号与孔位是否可提供？我们需要它来区分"批次效应"与"板内位置效应"。
4. **桥接条件是否有意设计**：我们观察到 Round03 与 Round04 之间有 17 个培养基条件重复出现（Round01 与 Round04 之间 5 个，Round01 与 Round03 之间 1 个）。这些重复是**有意设置的桥接对照**，还是实验排期的自然结果？这直接影响我们能否把跨轮偏移当作可校正的批次效应。
5. **数据质量标记**：`GrowthDataEvaluation.xlsx` 里的 `K_info` 与 `r_info` 字段，我们理解为拟合质量标记（0 表示可靠）。这样理解是否正确？

**四、一处署名问题**

另一个沉积（Figshare 31239436，"Ten thousand growth curves of different bacteria grown in hundreds of different media"）的 API 记录作者为 Aida 与 Ying，但据我们核对应为 **Shuyang Zhang、Kai Sawamura、Bei-Wen Ying**。我们已在本地记录该差异但未改动你们的元数据；如属实，建议在 Figshare 上更正。

**五、我们的承诺**

- 在收到你们的书面答复前，我们已把仓库中该数据的许可状态标注为"未核实"，并在文档中写明两个注册中心的矛盾，不再声称可再分发；
- 若你们希望我们停止再分发任何派生子集，我们会在收到回复后删除相应文件（保留获取脚本与校验和），并告知受影响的测试与文档；
- 我们会按你们指定的方式署名，并在所有派生产物中保留数据集标题与 DOI。

感谢你们公开这批数据——13,608 条化学定义培养基下的生长曲线对我们理解"培养基成分如何决定生长参数"极有帮助。

顺颂
研安

[姓名]
[单位]
[邮箱]
[日期]

---


> **(T6, added 2026-12-10) Put this block at the very top of the message when you send it; the rest is supporting detail.** The original draft scatters its questions across four sections, so the recipient has to read to the end to learn what is being asked.
>
> ---
>
> We need an answer to **one question**; everything else is background:
>
> **Do you agree to our redistributing, with attribution (Aida & Ying, *Scientific Data* 2025, DOI 10.1038/s41597-025-05356-3), the derived subset normalized from that deposit (JSON/CSV, about 6.9 MB, containing per-observation OD600 values) in a GitHub repository and its Releases?**
>
> - **Yes** — we keep the files and attribute them in whatever format you specify.
> - **No** — we delete the derived subset within 7 days of your reply, keep the acquisition script and checksums, and state the reason in the repository.
> - **Conditional** — please write the conditions (non-commercial only, teaching only, case-by-case permission, a specific attribution format), and we will follow them.
>
> If you would rather not decide, replying "please delete" is enough; no reason is needed.
>
> ---
>
> **Two read-only questions** (they do not affect the decision above, but they affect whether our citations are accurate):
>
> 1. The Figshare record `30780101` (Miyahara et al., UPEC ampicillin single-cell survival) also has an empty licence field. That work is not from your group; if you know who should confirm it, we would be grateful.
> 2. We cite the GitHub repository `kawano270/medium_drug_interplay` (Kawano, Araki, Ying), which has no LICENSE file at its root. If that is your group's work, could you confirm its licence?
>

## English version

**Subject: Licence confirmation and a few methodological questions regarding Figshare dataset 10.6084/m9.figshare.28342064**

Dear Professor Ying, Dr Aida,

I am [name], [position] at [institution]. We maintain Ecolab, a small open-source tool (MIT-licensed code) for teaching and research on bacterial population dynamics under antibiotic exposure. While building a teaching and research case, we used your *Scientific Data* work:

- Paper: Aida H, Ying B-W, "Population Dynamics of *Escherichia coli* Growing under Chemically Defined Media", *Scientific Data* (2025), doi:10.1038/s41597-025-05356-3
- Data: Figshare, doi:10.6084/m9.figshare.28342064

**1. Licence confirmation (the important one)**

We ran into a contradiction we cannot resolve ourselves and would like your confirmation:

1. The deposit's Figshare metadata (API v2, all four articles: 28342064, 28342031, 28746800, 28342034) has an **empty `license` field** — no licence declared;
2. The same DOI is recorded in **DataCite as CC BY 4.0**;
3. The article itself is **CC BY-NC-ND 4.0**.

We cannot tell which of these represents your intention for the **data**. Specifically:

- Which licence applies to the data (as opposed to the article)?
- If CC BY 4.0: may we redistribute **normalised subsets** (see below) with attribution?
- If CC BY-NC-ND 4.0: would you regard converting the XLSX to JSON/CSV, selecting a subset of curves and restructuring fields as "Adapted Material"? If so, we will stop redistributing and keep only checksums plus the acquisition script.

**2. What we currently redistribute (we can remove it immediately)**

In a public GitHub repository, the derived artefacts related to your data are:

- **12 complete curves, 528 observations** extracted from `BW25113_Growth_Round01.xlsx`, `Sheet1` (Cond00003, raw unblanked OD600), stored as JSON and CSV, with every value kept as the original parsed number and **no OD-to-CFU conversion**;
- Three further subsets: 504 curves for Cond00003, 564 curves for Cond00007 across three rounds, and a 288-curve panel over 24 media;
- Statistics computed from the above (variance components, prediction coverage) and a few example outputs.

**The original XLSX files are not in the repository.** Only checksums and the acquisition script are stored; users download the workbooks from Figshare themselves.

**3. Methodological questions (they decide whether our model assumptions hold)**

1. **Cryostock**: were Rounds 01–07 started from the **same frozen stock** (same glycerol stock / same overnight culture)? This decides whether we may assume a common initial population N0 across rounds.
2. **Inoculum records**: the methods state a 1,000-fold dilution, but is there a **CFU plate count at t0**, or a record of the actual inoculation OD? Even partial coverage would help us separate batch effects from inoculum effects.
3. **Round-to-plate mapping**: how many 96-well plates per round, and can plate numbers and well positions be provided? We need this to distinguish batch effects from within-plate position effects.
4. **Bridging conditions**: we see 17 media conditions repeated between Round03 and Round04 (5 between Round01 and Round04, 1 between Round01 and Round03). Were these **deliberate bridging controls**, or a by-product of scheduling? This decides whether we may treat a cross-round shift as a correctable batch effect.
5. **Quality flags**: we read `K_info` and `r_info` in `GrowthDataEvaluation.xlsx` as fit-quality flags (0 = reliable). Is that the intended meaning?

**4. One attribution issue**

A separate deposit (Figshare 31239436, "Ten thousand growth curves of different bacteria grown in hundreds of different media") lists Aida and Ying as authors in its API record, but our reading is that it should be **Shuyang Zhang, Kai Sawamura, Bei-Wen Ying**. We recorded the discrepancy locally without altering your metadata; if it is correct, you may wish to fix it on Figshare.

**5. What we will do**

- Until we hear from you, we have marked the licence status of this data as "unverified" in our repository and documented the conflict between the two registries; we no longer claim it is redistributable.
- If you prefer that we stop redistributing any derived subset, we will remove those files on hearing from you (keeping the acquisition script and checksums) and report which tests and documents are affected.
- We will use the attribution you specify and retain the dataset title and DOI in every derived artefact.

Thank you for making these data public — 13,608 growth curves across chemically defined media have been genuinely useful for understanding how medium composition determines growth parameters.

Kind regards,

[Name]
[Institution]
[Email]
[Date]
