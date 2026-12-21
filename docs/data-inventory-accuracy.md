# 精准度数据清单（B1）

- 应用 `6.2.1` / 分析 `2.2.0` / 教学核心 `2.0.0`
- 日期：2026-12-10
- 上游：`docs/accuracy-roadmap.md`（B0 冻结基线）。本文件里的每个数字都要按那张表的五个标注读。
- 本文只做**清点与判定**：不改 `src/`、不改教学核心、不改版本号、不下载数据、不重生成黄金示例。

**一行一个数据集，写明它能回答哪个精度问题、不能回答哪个。** 没有出现在这里的精度主张，视为没有数据支撑。

## 结论摘要（五条）

1. **轮间方差估不出来**：本地 31 个条件标识里只有 `Cond00007` 跨轮次（Round01/03/04），df = 2，且只有 1 个条件。**不得承诺轮随机效应**，B3 只能在 Round02 面板内做条件级层次模型。
2. **接种信息只有一半**：稀释倍数 1:1000 有原文，**接种 OD 全文没有**。从"冻存前 OD 0.01–0.1"推得 σ(log10 N0) ≈ 0.29 以上，即 B2a 最悲观的那一档。B2b 应降级为"用 σ=0.3 代表 Aida 能给的最好情形"。
3. **许可证有一处必须上报的不一致**：两个 Figshare 沉积的元数据都**无许可证**，Aida 论文是 **CC BY-NC-ND 4.0**，而项目多处记为 `CC-BY-4.0` 且无出处。ND 条款与"提交归一化子集并再分发"直接冲突。另有一处署名写错（`31239436` 的作者应为 Zhang / Sawamura / Ying）。**本轮只记录、不修改。**
4. **本地没有任何药物数据**：四个数据集全部 untreated，所以 **B5（药效重估）在本地数据上无法启动**，必须先有含 CFU 或多浓度的杀菌数据。
5. **孔位与接种 N0 在所有数据集上都缺**：板效应与轮次效应不可分离，B0 看到的排序偏移只能描述、不能归因。

---

## 1. 零下载：本地数据的轮次结构

四个本地派生数据集**来自两个不同的 Figshare 沉积**，不是同一个：

| 沉积 | 标题 | 作者 | 数据集 |
| --- | --- | --- | --- |
| `10.6084/m9.figshare.28342064.v1` | Bacterial growth profiles across one-thousand chemical-defined media | Aida & Ying | `cond00003`、`cond00007`、`cross-condition-panel` |
| `10.6084/m9.figshare.31239436.v1` | Ten thousand growth curves of different bacteria grown in hundreds of different media | **Zhang, Sawamura & Ying** | `ecoli-bw25113-defined-media` |

下表由 `validation/datasets/*/*.json` 的 `observations` 逐条统计得出，不是从元数据抄的：

| 数据集 | 条件数 | 曲线数 | 观测数 | 轮次 |
| --- | ---: | ---: | ---: | --- |
| `figshare-cond00003-replicates-v1` | 1（`Cond00003`） | 504 | 21 792 | Round01 |
| `figshare-cond00007-cross-round-v1` | 1（`Cond00007`） | 564 | 24 384 | Round01 / Round03 / Round04 |
| `figshare-cross-condition-panel-v1` | 24 | 288 | 12 672 | Round02 |
| `figshare-ecoli-bw25113-defined-media-v1` | 5（`LE_c00113`、`LE_c00115`、`LE_c00187`、`SI_c00003`、`SW_c00003`） | 43 | 1 733 | 无轮次字段 |

按轮次合并：

| 轮次 | 条件数 | 曲线数 |
| --- | ---: | ---: |
| Round01 | 2 | 516 |
| Round02 | 24 | 288 |
| Round03 | 1 | 48 |
| Round04 | 1 | 504 |

**统计口径的一个坑**：`cond00003` 与 `cond00007` 两个数据集的 `observations` 里**没有 `conditionId` 字段**，条件只在 `metadata.conditionId` 声明一次；`defined-media` 用 `mediumId` 而不是 `conditionId`。按字段名扫 `observations` 会把这两个数据集的条件读成 `undefined`。上表已按 `metadata` 回落解析。

复现命令（零下载、无网络）：`python3 validation/accuracy/inventory_rounds.py`，加 `--json` 输出机器可读版本。上面两张表与该命令的输出逐字一致；命令最后一行会直接打印"轮级方差成分在本地数据上不可估"的判定。

### 1.1 轮间方差可估性判定

**本地 31 个条件标识（26 个 `CondNNNNN` + 5 个具名培养基）中，只有 `Cond00007` 出现在 ≥2 个轮次**，跨 Round01（12 条）、Round03（48 条）、Round04（504 条）。

- 轮次数 = 3 → 轮间方差的自由度 **df = 3 − 1 = 2**。
- **因此不得承诺轮随机效应。** df=2 估不出轮间方差成分，任何带 `round` 随机截距或随机斜率的层次模型都无法在此数据上被识别，只能退化为固定效应（3 个轮次哑变量）或干脆把轮次当批次标签做描述性报告。
- 即使 df 足够，代表性也不足：**n = 1 个条件**。一个条件上的轮间差异不能外推成"这套培养基体系的轮间差异"。
- 三个轮次的曲线数极不平衡（12 / 48 / 504）。轮间 SD 的估计会被 Round04 主导；用等权轮次均值会得到另一个数。两者都不该单独引用。

**这条直接约束 B3**：B3 的层次先验只能在 Round02 面板内做 leave-one-condition-out（24 个条件，条件级随机效应可估），**不能**加轮次层。B0 已把 B3 的通过线冻结在 k≤2 时 macro RMSE ≤0.00514，该线不含轮次项，与本节一致。

### 1.2 本地拿不到的轮次 —— **本节结论已被 B8 推翻**

> **更正（B8，2026-12-10）**：下面这段写的"零下载只能答一半"是**错的**。答案一直是可算的，因为 `BW25113_GrowthDataEvaluation.xlsx`（769 714 字节）本来就在本地，它含**全部 7 轮、13 608 条曲线**的 `Condition ID`。不需要下载 Round02–07 的六个工作簿就能数出跨轮次条件。
>
> 实际答案：**跨 ≥2 轮的条件 21 个**，其中 `Cond00007` 跨 3 轮（R01/R03/R04）；两两重叠 R03–R04 17 个、R01–R04 5 个、R01–R03 1 个。推导与逐项核对见 `docs/deposit-structure.md`，机器可读版本见 `data/derived/accuracy-deposit-structure.json`。
>
> 错的根源不是数据缺失，是**把"派生子集里没有"当成了"沉积里没有"**。派生子集只覆盖 Round02 面板和 Cond00007 两处，其余轮次从未被任何派生集加载过，而"从未加载"与"不存在"在这份文档里被写成了同一句话。

Figshare 沉积实际有 **7 轮**（`BW25113_Growth_Round01.xlsx` … `Round07.xlsx`，加培养基组成与评估表共 9 个文件，总计 9 931 433 字节 ≈ 9.5 MiB，逐文件 MD5 见附录 A）。本地只有 Round01 一个原始工作簿的记录，Round02–07 的曲线只以派生子集形式存在（Round02 面板、Cond00007 的 Round03/04）。

原文（保留以对照）："所以"Rounds 02–07 里有多少条件出现在 ≥2 轮"这个问题，零下载只能答一半：本地可答的是"在已派生的子集里只有 1 个"，不是"在整个沉积里只有 1 个"。完整答案需要下载 Round02–07 六个工作簿（约 5.5 MiB）。"——**这句话关于下载需求的部分不成立**；关于派生子集覆盖面的部分成立，但那不是关于沉积的结论。

---

## 2. 接种信息：有稀释倍数，没有接种 OD

B2b 的前提是"能不能拿到外部 N0 信息"。核查结果：

### 2.1 稀释倍数：有

> "The *E. coli* stocks were inoculated into these media with a dilution rate of 1,000-fold in a 5 mL tube (Watson)."

位置：Aida & Ying 2025, *Scientific Data* 12:984，Methods → *Growth assay*，步骤 b。

本项目文档已记录同一事实：`docs/data-candidate-review.md`「接种：1:1000」、`docs/research-workspace.md`「1:1000 接种」。

### 2.2 接种 OD / 起始细胞密度：没有

全文**没有**给出接种时的 OD600、CFU/mL 或起始细胞密度。唯一与"种子液浓度"有关的数字是**冻存前**的继代 OD：

> "*E. coli* was cultured in 5 ml of M63 minimal medium in the test tube using a bioshaker (BR23-PF, Taitec) at 200 rpm and 37 °C and transferred to 5 mL of fresh M63 medium when it reached the exponential growth phase (optical density at 600 nm = 0.01 ~ 0.1)."

位置：Methods → *Bacterial strain and stock preparation*。

这句描述的是**冻存前**继代到新鲜 M63 的时机，不是测定时的接种密度。而且甘油菌是 `−80 °C` 冻存、每次测定用一支（"These *E. coli* stocks were used once in each growth assay"），冻存与解冻本身引入的密度变化没有记录。

### 2.3 这对 B2b 意味着什么

只能做**区间推断**，不能做点估计：

- 若假定 OD600 与细胞密度线性、且冻存/解冻不改变密度，则接种 OD600 ≈ 0.01–0.1 除以 1000，即 **1e−5 – 1e−4**。
- 该区间宽 1 个数量级。若把冻存前 OD 视为区间内均匀分布，log10 的 SD ≈ 1/√12 ≈ **0.29**；考虑冻存、解冻、移液与"每管密度不同"，真实值只会更大。
- **所以从 Aida 能拿到的外部 N0 信息，其不确定度大约就是 B2a 三个情形里最悲观的那一档 σ(log10 N0) = 0.3。** 这正好是 B2a 要算的三个点之一，不必另设假设。

**结论**：B2b 的条件"仅当 Aida 记录了接种信息才做"只**部分**成立——稀释倍数成立，接种 OD 不成立。**按当前证据，B2b 应当降级为"用 σ=0.3 这一档代表 Aida 能给的最好情形"，而不是"用 Aida 的实测 N0"。** 若要用实测 N0，必须另有 CFU 计数或 OD–CFU 标定，本地没有。

### 2.4 引用可信度声明

上述英文引文由自动抓取（2026-12-10）从 Nature 文章页转录，**未与 PDF 原文逐字复核**。其中"1:1000"一项有本项目自身文档独立佐证，可信度较高；"只用内侧 60 孔"与"文章许可为 CC BY-NC-ND"两项为单源，见 §3。发布前应以 PDF 复核。

---

## 3. 许可证与署名：两处必须上报的溯源问题（本轮发现，未修改）

这是 B1 清单里"许可证"一栏查出来的问题，**不是本轮引入的**，但影响数据准入与再分发，必须写明。

### 3.1 证据

| 来源 | 陈述 | 获取方式 |
| --- | --- | --- |
| Figshare API v2，article `28342064` | `"license": {"value": null, "name": null, "url": null}` —— **沉积未声明许可证** | `https://api.figshare.com/v2/articles/28342064` |
| Figshare API v2，article `31239436` | `"license": {"value": null, "name": null, "url": null}` —— **同样未声明** | `https://api.figshare.com/v2/articles/31239436` |
| 同上，`description` | "Original experimental raw datasets used in the study reported by Aida et al., 2022, eLife. A total of 13,608 growth curves …" | 同上 |
| Figshare 页面 | 页面未显示许可证字段 | `https://figshare.com/articles/dataset/…/28342064` |
| Crossref，`10.1038/s41597-025-05356-3` | `license` 数组两项均为 `https://creativecommons.org/licenses/by-nc-nd/4.0`（`tdm` 与 `vor`） | `https://api.crossref.org/works/10.1038/s41597-025-05356-3` |
| Nature 文章页 | 文章许可为 **CC BY-NC-ND 4.0** | 同上文章页 Rights and permissions |

### 3.2 项目内的陈述（**已由 P0/L2 更正**）

本文件初稿写作时，项目在四处把它记为 `CC-BY-4.0`，并据此允许再分发：

- `data/raw/figshare-bw25113-growth-v1/acquisition.json`：`"license": {"id": "CC-BY-4.0", …, "redistributionStatus": "redistributable_with_attribution"}`
- `docs/data-candidate-review.md`：`License: CC-BY-4.0`
- `docs/research-workspace.md`：`CC BY 4.0`
- `README.en.md`：「continues to follow the original `CC BY 4.0` license」

**2026-12-10 更正**：这四处已全部改为"未核实"措辞，注册表 `licenseStatus` 现为 `unverified_deposit_license_paper_is_CC-BY-NC-ND`，`redistributionLicense` 字段被 `licenseEvidence` 取代（`sourceLicenseVerified: false`）。一处必须承认的错误：初稿说这个写法"没有出处"，**不准确**——DataCite 的 `rightsList` 确实写着 `cc-by-4.0`（见 `docs/provenance/`）。它的问题是**只引了 DataCite、没提 Figshare API 的 `null`**，把一个有争议的状态写成了确定状态。

仍未同步的：四个 `validation/datasets/*/*.json` 的 `metadata.source.license` 仍写着 `CC-BY-4.0`。它们由 `validation/tools/*.py` 生成，重新生成需要 Rounds 02–07 的原始工作簿（尚未下载）。生成脚本已改，产物待重建，这一不一致记录在 `docs/data-license-note.md`。

### 3.3 判定

- **能确定的**：两个沉积的 Figshare API 元数据都**没有**声明许可证；**DataCite 对 `28342064` 记录为 `cc-by-4.0`**；Aida 论文的许可是 **CC BY-NC-ND 4.0**（Crossref 与 Nature 页面两个独立来源一致）。
- **仍不能确定的**：哪个是作者的真实意图。两个官方注册中心互相矛盾，且没有任何一方能单独作为授权依据。
- **为什么这件事要紧**：CC BY-NC-ND 的 **ND（禁止改编）** 条款会直接冲突于本项目的做法——`validation/datasets/` 里提交的是归一化后的 JSON/CSV 子集，格式转换 + 子集选择 + 结构重组很可能构成 "Adapted Material"；`dist/` 还会再分发。若最终适用 NC-ND，则"再分发归一化子集"不被允许。**NC（禁止商用）** 则影响任何商业化发布。
- **本轮的处理**：**改了措辞，没有删数据**。三个处置选项（A 维持现状等回复 / B 只保留校验和与脚本 / C 只保留汇总统计）及其对测试与可复现性的影响见 `docs/data-license-note.md`，**由用户决定**。

### 3.4 另一处独立问题：`31239436` 的署名写错

与许可无关但同样属于溯源：`figshare-ecoli-bw25113-defined-media-v1` 的 `metadata.source.authors` 记为 `["Honoka Aida", "Bei-Wen Ying"]`，而该沉积的 API 作者是 **Shuyang Zhang、Kai Sawamura、Bei-Wen YING**。DOI 正确、标题正确、作者错误。

`CC BY` 系列许可把署名作为条件，所以这不只是措辞问题。但该数据集文件已被 `checksums.json` 固定，改它会改变 artifact 字节，属于数据溯源变更，本轮只上报。**建议在解决 §3.1 许可问题的同一次变更里一起修**，并重新生成 checksum。

### 3.5 建议的下一步（未执行）

1. 向作者或 Figshare 记录确认两个沉积的许可证（最直接、唯一有权威的做法）。
2. 核 eLife 2022 论文的 Data Availability 与许可，看 `CC BY 4.0` 是否由那里继承，并把这个出处写进 `acquisition.json` 的注释。
3. 修正 `31239436` 的作者署名并重算 checksum（与 2 合并做）。
4. 在结论落定前，**不要发布包含这些派生数据的 `dist/` 或 release 包**。本地研究与 CI 使用不受影响。

---

## 4. 逐数据集清单

四列固定：**能回答** / **不能回答** / 关键字段 / 限制。

### 4.1 `figshare-cond00003-replicates-v1`

- 范围：`Cond00003`，Round01，504 条曲线，21 792 观测，0.5–22 h，每 0.5 h，每条 ≥40 点。
- 许可：数据集文件记 `metadata.source.license = "CC-BY-4.0"`（继承自 `acquisition.json`，**出处未注明**，见 §3）；菌株 BW25113；培养基化学定义（K₂HPO₄ 61.5 mM 等，组成逐项记录）；读数原始未扣空白 OD600；**无药**。
- 重复结构：504 条同轮曲线，含板间与批次变异（`I² ≈ 0.998`）；`independentUnitsDocumented = false`，曲线标签不能证明独立生物批次。
- **能回答**：轮内曲线间方差（0.07543）；曲线内测量 SD（0.002475）；轮内均值 SE（0.00115，已到 Cramér–Rao 下界）；ψmax–log10 N0 共线（−0.994）；单条件池内少曲线预测。
- **不能回答**：轮间/批次方差（只有 1 轮）；跨实验室；任何药物效应（无药）；接种 N0（未记录）；板/孔效应（**观测里没有孔位字段**）。

> **勘误块（2026-12-10，T1/T3）** —— §4.1 与 §4.2 的"曲线内测量 SD（0.002475）"要改口径：
>
> 0.002475 是三轮 ψmax 随机效应标准误的曲线数加权平均，单位 `log10-fold/h`，即**轮均值标准误**，不是曲线内测量 SD（`docs/sigma-audit.md`）。按 T1 实测：
>
> | 数据集 | 读数噪声 | 失配残差（中位） | 失配残差（合并） |
> | --- | --- | ---: | ---: |
> | Cond00003 | [0, 0.00129] | 0.007665 | 0.008317 |
> | Cond00007 | [0, 0.00111] | 0.008751 | 0.012536 |
> | Round02 面板 | [0, 0.00134] | 0.005741 | 0.006660 |
>
> 读数噪声是区间而非点估计：OD 只发布到 0.001，64.5% 的滞后期窗口 SD 恰为 0，所以只能给下界 0 与上界（跨曲线 SD，含孔间偏移）。**这批数据不能支持任何小于 0.001 的读数噪声估计。**
>
> 另：§4.1 的"轮内均值 SE（0.00115，已到 Cramér–Rao 下界）"与 0.002475 是两个不同的量（前者 490 条、后者 564 条三轮加权），不要互相替换。

### 4.2 `figshare-cond00007-cross-round-v1`

- 范围：`Cond00007`，Round01 12 条 / Round03 48 条 / Round04 504 条，共 564 条，24 384 观测。
- 许可：`metadata.source.license = "CC-BY-4.0"`（同 §3 的出处问题）；菌株 BW25113；化学定义培养基；未扣空白 OD600；**无药**。
- **能回答**：单条件的轮间偏移（三轮 ψmax 0.37808 / 0.44814 / 0.47365，两两 z = 5.17 / 12.1 / 21.8）；轮间 SD 0.04943；LORO 覆盖率失效（0.717 对 0.8）。
- **不能回答**：可估的轮间方差成分（df=2）；轮效应的跨条件外推（n=1 条件）；轮次与板/孔的分离（无孔位字段）；接种 N0。

### 4.3 `figshare-cross-condition-panel-v1`

- 范围：Round02，24 个条件 × 12 条曲线 = 288 条，12 672 观测，0.5–22 h，44 个时间点。
- 许可：`metadata.source.license = "CC-BY-4.0"`（同 §3 的出处问题）；菌株 BW25113；24 种化学定义培养基；未扣空白 OD600；**无药**。
- 重复结构：每条件 12 条曲线；是否同板、是否同管分孔**未记录**。
- **能回答**：同一轮内跨条件异质性；leave-one-condition-out 的条件级层次先验（B3）；跨条件少曲线预测（B0 已算：k=1/2/4 的 macro RMSE 0.006527 / 0.005715 / 0.006188）；条件级方差成分。
- **不能回答**：跨轮次迁移；超出这 24 个条件的培养基外推；独立生物重复；板/孔效应；接种 N0。
- **已知偏差（B0 已量化）**：按 `independentUnitId` 排序取前 k 条，4 条均值基线的 RMSE 是留出曲线间 SD 的 2.1 倍（0.001705 / 0.000803），iid 应接近 1.12。**排序与板位相关的可能性无法验证，因为没有孔位字段。**

### 4.4 `figshare-ecoli-bw25113-defined-media-v1`

- 范围：5 种培养基（`LE_c00113` 6 条、`LE_c00115` 6、`LE_c00187` 7、`SI_c00003` 12、`SW_c00003` 12），共 43 条曲线，0.5–24 h，每曲线 25–48 点。
- **来源与另外三个不同**：沉积 `10.6084/m9.figshare.31239436.v1`（Zhang, Sawamura & Ying 2026），描述为"six model bacterial species, 664 different media, and 11,686 growth curves"。本项目取的是其中 BW25113 的 5 种培养基子集。
- **归属错误（本轮发现，未修改）**：数据集文件里 `metadata.source.authors` 写的是 `["Honoka Aida", "Bei-Wen Ying"]`，而该沉积的 API 元数据作者是 **Shuyang Zhang、Kai Sawamura、Bei-Wen YING**。DOI 指对了，作者写错了。`CC BY` 类许可要求署名准确，这是**必须修**的一处；但改它会改变已提交 artifact 的字节并使其 `checksums.json` 失效，属于数据溯源变更，本轮只上报。
- 许可：数据集文件记 `metadata.license = "CC-BY-4.0"`；**该沉积 API 元数据同样是 `license: null`**（见 §3），所以出处问题与 28342064 一样存在。
- 菌株 BW25113；`drugId = "none"`、`concentrationMgPerL = 0`；未扣空白 OD600。
- **能回答**：单一参数集能否跨培养基共用（**不能**：合并拟合残差 0.10–0.17 OD，逐条拟合 0.011–0.027 OD）；"同培养基两个接种批次"的现象（`LE_c00115`、`LE_c00113` 起始时间相差 2.5–3.5 h，分两簇）。
- **不能回答**：跨轮次；药物药效；接种 N0；超出曲线标签的独立重复。

### 4.5 四个数据集合起来的能力边界

- **没有任何一个本地数据集含药物**。四者全部 untreated（`drugId="none"` / 无药物字段）。**因此 B5（药效参数重估）无法在本地数据上运行**，必须有含 CFU 或含多浓度的杀菌数据（例如 Cruz-Loya）才能启动。这一条要在 B5 之前说清楚，否则会把"没数据"误报成"重估失败"。
- 前三个数据集同实验室（Aida / Ying）、同仪器（Epoch2，37 °C、567 rpm、200 µL、1:1000 接种），流程一致；**第四个来自另一个沉积（Zhang et al.），其方法写在"关联论文"里，本项目的派生文件没有记录仪器与操作条件**，所以"同一流程"对它不成立。跨实验室泛化，四个数据集一个都答不了。
- 全部缺接种 N0 与孔位，**N0 与板位两个混淆项在所有数据集上都不可分离**。

---

## 5. 规定限制（按本轮指令记录，未独立核对原文）

以下四条来自本轮任务的指令，作为硬约束使用；**本轮没有回到原始论文逐条核对**，故标注为"按指令"而非"已核实"。

| 数据集 | 限制 | 状态 |
| --- | --- | --- |
| Mitchell 2025 | 菌株 MG1655 + 链霉素抗性盒 → **不得用于链霉素**；其"青霉素"实为羧苄西林 → **不得当作氨苄西林**；浓度为亚抑制 → **不得作为 ψmin 证据** | 按指令；本地无此数据 |
| Cruz-Loya | 每药只有一个固定浓度 → **不得用于 κ / zMIC**（单浓度定不出 Hill 形状） | 按指令；本地无此数据 |
| EUCAST 野生型 MIC | 只作 zMIC 的**合理范围边界**，不是拟合数据 | 按指令 |
| Jones 2023 | 无许可证 → **只本地诊断，不入库、不进 `dist/`** | 按指令；本地无此数据 |

这四条与 `docs/accuracy-roadmap.md` §4「数据准入的硬约束」是同一份清单，两处必须同步修改。

---

## 6. 未做 / 未验证

1. **未下载 Round02–07 工作簿**（约 5.5 MiB）。因此"整个沉积里有多少条件出现在 ≥2 轮"**没有答案**，只有"本地派生子集里有 1 个"。未下载的原因：需要改 `data/raw/.../acquisition.json` 的 `files` 清单才能走校验流程，那是数据溯源变更，应单独提交并复核；且 A5 正是为此设计的 CI 任务。**这是本轮最值得补的一件事**，成本约 5.5 MiB 与一次提交。
2. **许可证未定论**（§3）。`CC-BY-4.0` 的出处未找到；两个沉积元数据均无许可；论文为 CC BY-NC-ND 4.0。已上报，未修改任何记录。
3. **署名错误未修**（§3.4）。`31239436` 的作者应为 Zhang / Sawamura / Ying。改它会改变 artifact 字节与 checksum，需与许可问题一起处理。
4. **英文引文未与 PDF 逐字复核**（§2.4）。"1:1000" 有项目内独立佐证，"内侧 60 孔"与论文许可为单源。
5. **孔位/板号不可得**：四个数据集的观测里都没有孔位字段，板效应与轮次效应在本地数据上不可分离。B0 观察到的排序偏移因此只能描述、不能归因。
6. **`independentUnitsDocumented = false` 未改变**：12 条/504 条曲线是否独立生物重复，源数据未提供证据，本轮也没有新增证据。
7. **B2b 的降级建议未落地为代码**：§2.3 建议用 σ(log10 N0)=0.3 代表 Aida 的最好情形，具体是否这样做取决于 B2a 的结果，本轮不动。
8. **`31239436` 的其余 4 种细菌没有清点**：该沉积含 6 种模式菌、664 种培养基、11 686 条曲线，本项目只用了 BW25113 的 5 种培养基。其余部分是否含可用数据（尤其是药物数据）**未查**。

---

## 附录 A：Figshare 沉积 28342064 的文件清单（API v2，2026-12-10）

| 文件 | 字节 | MD5 |
| --- | ---: | --- |
| `BW25113_Growth_Round01.xlsx` | 1 004 441 | `c24e2d5b0b54c79a55b11d8868e73ad8` |
| `BW25113_Growth_Round02.xlsx` | 1 048 361 | `b65f35616a06f3059e666995572ec350` |
| `BW25113_Growth_Round03.xlsx` | 907 347 | `768d06fe1a8b5790fa690ec8ad330a5a` |
| `BW25113_Growth_Round04.xlsx` | 1 066 881 | `93645c7998b172a557d8e926942f4e63` |
| `BW25113_Growth_Round05.xlsx` | 1 320 436 | `8808362e85be22c3a8ccd38dd959fe45` |
| `BW25113_Growth_Round06.xlsx` | 664 608 | `b06a9ec94a900f4249d02365d407d695` |
| `BW25113_Growth_Round07.xlsx` | 456 581 | `a754132fa3fb4fd3725f58f291a3d407` |
| `BW25113_Medium composition.xlsx` | 2 693 064 | `eab20d0936d82546e073e41005f313a9` |
| `BW25113_GrowthDataEvaluation.xlsx` | 769 714 | `6df4248797486cb5ecbafd598fb7d28e` |

合计 9 931 433 字节。本地 `acquisition.json` 只登记了其中 3 个（Round01、培养基组成、评估表），与本地实际持有的范围一致。
