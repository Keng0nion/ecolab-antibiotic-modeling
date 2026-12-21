# 数据请求草稿（W5）

- 日期：2026-12-11
- 状态：**草稿，未发送。** 由你审阅、填写方括号内容后自行发送。
- 与 `docs/author-licence-request.md` 的关系：那一封问 Aida/Ying 的**许可**；这里的第一封是**新**请求（Vaisbourd/Alon），第二封是给 Aida/Ying 的**追加**，与那一封一起发或随后发都行。

发送后请把日期写进 `data/derived/licence-deadline.json`，`node scripts/licence-deadline.js` 会据此提示。

---

## 一、致 Vaisbourd / Alon 实验室

**收件人**：Anat Bren（anat.bren@weizmann.ac.il）、Uri Alon（uri.alon@weizmann.ac.il），抄送第一作者 Elizabeth Vaisbourd。
**主题**：Request for the raw growth curves behind mBio 10.1128/mbio.02066-25

### 中文版

尊敬的 Bren 博士、Alon 教授：

我们维护 Ecolab，一个 MIT 许可的开源教学与科研工具，用于讲解细菌群体动力学与抗生素药效。我们在核查药效数据的可用性时读到了你们的 *mBio* 论文：

> Vaisbourd E, Glass DS, Yang Y, Mayo A, Bren A, Alon U. "Principles of bacteriostatic and bactericidal antibiotics at subinhibitory concentrations." *mBio* (2025). doi:10.1128/mbio.02066-25

论文报告了 15 种抗生素在亚抑菌浓度下的生长曲线（OD600，7–10 分钟采样，15–50 h）。我们**没有**在论文或补充材料中找到原始曲线的存放位置——补充材料只有图与表。因此想直接询问：

**是否可以将这 15 种药物的原始生长曲线（时间、OD600、药物、浓度、菌株、培养基）以数据文件的形式提供给我们？**

优先级如下（如果有取舍）：

1. **链霉素、四环素、环丙沙星、利福平、氨苄西林** —— 这五种是我们教学核心使用的药物，目前缺少"条件匹配 + 多浓度 + 时序"的公开数据；
2. 其余 10 种；
3. 若原始曲线不便提供，**每个药物-浓度-菌株组合的拟合生长速率**（哪怕只有汇总表）也足够有用。

**用途**：仅用于开源仓库中的教学案例与精度评估，不用于任何商业用途，不再分发原始文件（只发布由它计算的汇总统计，并在每处标注来源与 DOI）。**署名方式**按你们的要求，默认写作"Aida & Ying / Vaisbourd et al., *mBio* 2025, doi:…"。

**许可**：我们愿意接受你们指定的任何许可（CC BY、CC BY-NC、CC0 均可；若你们希望仅限学术使用，也请写明，我们会照做并在仓库中声明）。

如果数据已经存放在某处而我们没找到，请告知位置即可，不必重复上传。

感谢你们把这批工作做出来——15 种药、亚抑菌浓度、7–10 分钟分辨率，正是这个领域最缺的那类数据。

此致
[姓名] [单位] [邮箱] [日期]

### English version

Dear Dr Bren, Professor Alon,

We maintain Ecolab, an MIT-licensed open-source tool for teaching and research on bacterial population dynamics and antibiotic pharmacodynamics. While auditing which pharmacodynamic datasets are actually reusable, we read your *mBio* paper:

> Vaisbourd E, Glass DS, Yang Y, Mayo A, Bren A, Alon U. "Principles of bacteriostatic and bactericidal antibiotics at subinhibitory concentrations." *mBio* (2025). doi:10.1128/mbio.02066-25

The paper reports growth curves for 15 antibiotics at subinhibitory concentrations (OD600, sampled every 7–10 minutes, 15–50 h). We could not find a deposit for the raw curves — the supplementary material contains figures and tables only. So we would like to ask directly:

**Would you be willing to share the raw growth curves for the 15 drugs (time, OD600, drug, concentration, strain, medium) as a data file?**

Priority, if a subset is easier:

1. **streptomycin, tetracycline, ciprofloxacin, rifampicin, ampicillin** — these five are the ones our teaching core uses, and there is currently no public data that is condition-matched, multi-concentration and time-resolved for them;
2. the remaining ten;
3. if raw curves are inconvenient, **fitted growth rates per drug-concentration-strain combination** (even a summary table) would already be useful.

**Use**: teaching cases and precision assessment in an open-source repository only, no commercial use, and we will not redistribute the raw files — we would publish only summary statistics computed from them, with the source and DOI cited wherever they appear. **Attribution** in whatever form you prefer; our default is "Aida & Ying / Vaisbourd et al., *mBio* 2025, doi:…".

**Licence**: we will accept whatever you specify (CC BY, CC BY-NC, CC0; if you prefer academic use only, please say so and we will state that in the repository).

If the data are already deposited somewhere we failed to find, a pointer is enough — no need to upload anything twice.

Thank you for producing this dataset; 15 drugs, subinhibitory concentrations and 7–10 minute resolution is exactly the combination this field lacks.

Kind regards,
[Name] [Institution] [Email] [Date]

---

## 二、致 Aida / Ying 的追加（接在许可请求之后）

**主题**：Three follow-up questions on the 13,608 growth curves (same thread as the licence request)

### 中文版

尊敬的 Ying 教授、Aida 博士：

接上一封关于许可的邮件，再问三件**只影响我们如何解读数据、不影响许可**的事。若不便逐一回答，回答任意一条都有帮助。

1. **接种量记录**：方法里写的是 1,000 倍稀释。是否有**任何**形式的起始菌量记录——t0 的 CFU 平板计数、接种时的 OD、或每批冻存管的活菌数？哪怕只覆盖部分轮次。
   *为什么问*：我们测出 ψmax 与 log10 N0 沿一条共线方向移动，同一条曲线可以把 ψ 从 0.41 报到 0.68 而不改变预测。有一个哪怕是粗略的 N0，就能把这个区间收窄。
2. **轮次与板的对应**：每一轮用了几块 96 孔板？能否提供**板号与孔位**？
   *为什么问*：我们发现 98% 的曲线在峰值后下降，但沉积里没有孔位字段，无法判断这是生物学还是读板/蒸发伪影。另外，预测带的跨批失效可能也与板有关。
3. **桥接条件的设计意图**：我们统计到 17 个培养基在 Round03 与 Round04 之间重复（Round01–Round04 有 5 个，Round01–Round03 有 1 个）。这些是**有意的桥接对照**，还是排班的结果？
   *为什么问*：如果是有意的，我们可以把跨轮偏移当作可校正的批次效应；如果是排班结果，那个偏移就不该被当作可校正的。

再次感谢。

### English version

Dear Professor Ying, Dr Aida,

Following the licence request, three questions that affect only how we interpret the data, not the licence. If answering all three is inconvenient, any one of them helps.

1. **Inoculum records**: the methods state a 1,000-fold dilution. Is there **any** record of the starting population — a CFU plate count at t0, the inoculation OD, or a viable count per frozen vial? Even partial coverage.
   *Why*: we measured that psi_max and log10 N0 move along one collinear direction, so the same curve can report psi_max anywhere from 0.41 to 0.68 without changing its prediction. Even a rough N0 would narrow that interval.
2. **Rounds to plates**: how many 96-well plates per round, and can plate numbers and well positions be provided?
   *Why*: we find that 98% of curves decline after their peak, but the deposit has no well field, so we cannot tell biology from a plate or evaporation artefact. The cross-round failure of our prediction bands may also be plate-related.
3. **Bridging conditions**: we count 17 media repeated between Round03 and Round04 (5 between Round01 and Round04, 1 between Round01 and Round03). Were these **deliberate bridging controls**, or a by-product of scheduling?
   *Why*: if deliberate, the cross-round shift can be treated as a correctable batch effect; if not, it should not be corrected.

Thank you again.

---

## 三、发送清单

- [ ] 填写所有方括号内容
- [ ] 确认"非商业"表述与实际使用一致（若有付费课程或商业培训，必须改写）
- [ ] 发送后把日期写入 `data/derived/licence-deadline.json`（`emailSentDate` 与 `dueDate`）
- [ ] 跑一次 `node scripts/licence-deadline.js` 确认状态从 `not scheduled` 变成剩余天数
- [ ] 若收到数据，先过 `docs/data-intake-checklist.md`，不要直接入库
