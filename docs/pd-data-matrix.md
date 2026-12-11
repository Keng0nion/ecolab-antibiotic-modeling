# 药效（PD）数据矩阵：远程核查（B12）

核查日期：**2026-12-10**。方式：只读远程元数据与仓库 README，**未下载任何数据集**。
本文件不替代原始记录，每条都给了可复核的位置。

---

## 0. 结论先行

**不开层次重估。** 判定规则是"同一药物的同一参数被 ≥3 个独立来源约束"。按下面核查到的内容，**没有任何一种药物达到 3 个条件可比的来源**，最接近的是环丙沙星（2 个候选，其中 1 个未验证）。所以本轮只更新 `docs/experimental-design-accuracy.md`，不动模型。

另外有 **3 处编号与内容的错配**必须先纠正，否则后面的核查会建立在错的前提上（§1）。

## 1. 三处编号错配（必须先纠正）

| 题目给的标签 | 实际记录 | 性质 |
| --- | --- | --- |
| "Bollenbach Zenodo 21321592 / 15261454" | **Muetter, Malte（ETH Zurich）**，"Experimental Data For the Luminescence Experiments"，3.9 GB，CC BY 4.0；21321592 是 15261454 的 v2 | 作者与主题都不是 Bollenbach |
| "Kawano 2026 GitHub `kawano270/medium_drug_interplay`" | 记录存在，作者 Taro Kawano / Shunpei Araki / Bei-Wen Ying | ✅ 一致 |
| "Mitchell 2025 Zenodo 10.5281/zenodo.16813486" | 该 DOI 是**代码归档**（`Mitchell-SysBio/2025_GrowthCurves-published.zip`，16.3 MB），**数据在 GitHub 仓库里**（`.mat` 文件） | 数据位置与标签不同 |

**21321592 这条尤其要注意**：它不是 Bollenbach 的任何数据集，而是 Muetter 的发光报告基因数据。把它当成"Bollenbach 的杀菌数据"会得出完全错误的可用性判断。

## 2. 矩阵

列含义：**许可**（记录页原文）、**菌株**、**培养基**、**读出**、**药物 × 浓度**、**完整时序**（是否有逐时间点曲线，而不是只有拟合参数）、**重复结构**、**板/孔位**、**位置**。

| # | 来源 | 许可 | 菌株 | 培养基 | 读出 | 药物 × 浓度 | 完整时序 | 重复结构 | 板/孔位 | 位置 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Kawano, Araki & Ying（medium–drug interplay） | **未声明**（仓库根目录无 LICENSE，README 未提） | 未在 README 说明 | 44 组分化学限定培养基（列即浓度 mM） | **仅拟合参数** `r` / `K` / `t` | `na`、`multi`、`kan`、`nal`、`ery`、`rif` 六个工作表 = 六种药物条件，**每种一个固定浓度** | ❌ **无** | 未说明 | 无 | GitHub `kawano270/medium_drug_interplay`，`Data.xlsx` + `Nested_GBDT.ipynb` |
| 2 | El Karoui（CIP×TET 拮抗） | **未能核验**（记录页未渲染出 Rights 段） | README.txt 称有说明，页面未展开 | M9 + 葡萄糖 + 氨基酸 / M9 + 葡萄糖 / M9 + 甘油（快/中/慢生长） | OD600（空白校正） | **环丙沙星 × 四环素，二维棋盘梯度** | ✅ `growth-OD600-Blank_correct.xlsx`、`growth_data.xlsx`、`time_h.xlsx` | 批量实验 3 个生物学重复（`bulk_doubling rates_*.csv` 三行） | ❌ 页面未提 | Zenodo `15311905`（v2，2024-04-30） |
| 3 | Muetter（发光报告基因） | **CC BY 4.0** | 页面未说明 | 页面未说明 | **发光**（非 OD、非 CFU） | 页面未说明 | 页面未说明（3.9 GB 打包，很可能有） | 页面未说明 | 页面未说明 | Zenodo `21321592`（v2，2026-07-12）/ `15261454`（v1，2025-04-22） |
| 4 | Miyahara et al.（UPEC 氨苄西林存活） | **`{"value": null, "name": null, "url": null}`** —— 与 Aida 沉积同一模式 | 尿路致病性 *E. coli*（UPEC） | 页面未说明 | 单细胞显微（存活率、单细胞生长速率） | **氨苄西林**；浓度未在元数据中列出 | ❌ 打包为 16 个**按图编号**的 xlsx（`Fig1_S1.xlsx` … `FigS12.xlsx`），不是按条件组织的原始时序 | 未说明 | 页面未提 | Figshare `30780101`（v1，2026-02-02） |
| 5 | Mitchell（生长曲线 + 功能测定） | Zenodo 记录为**代码**归档；仓库许可未声明 | 多种，**含带链霉素抗性盒的菌株** | 页面未说明（有 `fittedODcurve100uLM9.mat`，暗示 M9） | OD600（Gompertz 拟合） | **多药 × 多浓度**（`AllGrowthCurves_Part1/2.mat`，"all drugs and all strains"；`getMICdata.m` 计算 MIC 与首个抑制浓度） | ✅ `.mat` 内含曲线 | 未说明 | 未说明 | Zenodo `16813486`（代码 zip）+ GitHub `Mitchell-SysBio/2025_GrowthCurves`（数据 `.mat`） |
| 6 | Meir（CFU 时间杀菌） | **CC BY 4.0** | 页面未说明 | 页面未说明 | **CFU** | 页面未说明药物种类与浓度 | 页面未说明 | 页面未说明 | 页面未提 | Zenodo `24480038`（v1，2026-11-23），单文件 `Data Set S1.xlsx` **59.8 kB** |
| 7 | Bollenbach（题目所指） | — | — | — | — | — | — | — | — | **未找到**：题目给的两个 Zenodo 编号是 #3，不是 Bollenbach |
| 8 | Vaisbourd 2025 | — | — | — | — | — | — | — | — | **未核查**（本轮未定位到记录） |
| 9 | Foerster 2016 | — | — | — | — | — | — | — | — | **未核查**（本轮未定位到记录） |

## 3. 三条强制限制（题目给定，逐条确认）

| 限制 | 核查结果 |
| --- | --- |
| **Kawano 2026 与 Cruz-Loya 只有单一固定浓度 → 不能用于 κ / zMIC** | ✅ **成立**。`Data.xlsx` 六个工作表各对应一种药物条件，README 明确列名是 `r`/`K`/`t` 三个参数，没有浓度轴。单点无法定 Hill 曲线，κ 与 zMIC 都估不出来。**Cruz-Loya 本轮未核查**（未定位到记录），限制照题目保留。 |
| **Mitchell 菌株带链霉素抗性盒 → 不能用于链霉素；其青霉素是羧苄西林且亚抑制浓度** | ⚠️ **部分可核验**。仓库确有"带 cassette 的菌株"与功能测定（`Fig4_Cassettes_V3.m`、`FunctionalAssayData_2025-03-20.mat`），但**抗性盒种类与羧苄西林浓度未在可读元数据中出现**。按题目给定的限制处理：**链霉素一律排除**。 |
| **利福平 / 链霉素缺现代条件匹配的杀菌数据 → 标为缺口** | ✅ **成立**。`rif` 只出现在 Kawano 的单浓度参数表里（#1）；链霉素在 Mitchell 里被抗性盒污染（#5）。**两者都没有"条件匹配 + 多浓度 + 时序"的数据。** |

## 4. 判定：为什么不开层次重估

规则：**≥3 个独立来源约束同一药物的同一参数**。

| 药物 | 可用来源 | 条件可比性 | 计数 |
| --- | --- | --- | ---: |
| 环丙沙星 | #2 El Karoui（CIP×TET 棋盘） | 单来源 | **1** |
| 四环素 | #2 El Karoui | 单来源 | **1** |
| 氨苄西林 | #4 UPEC（单细胞存活，非多浓度时序） | 单来源，且形态不匹配 | **1** |
| 卡那霉素 / 萘啶酸 / 红霉素 | #1 Kawano（单浓度，只有参数） | 单浓度 → 不能定 κ/zMIC | **1（不可用）** |
| 利福平 | #1 Kawano（单浓度） | 同上 | **1（不可用）** |
| 链霉素 | #5 Mitchell（抗性盒） | 排除 | **0** |
| CFU 杀菌（药物未知） | #6 Meir（59.8 kB，单文件） | 规模与内容均未核验 | **≤1** |

**没有任何药物达到 3。** 最高是 1，且其中两类连形态都不匹配（单浓度、单细胞存活）。

因此按题目给定的分支：**不开启分层重估**，改为更新 `docs/experimental-design-accuracy.md`。

## 5. 顺带得到的三条可操作结论

1. **真正的缺口不是"药效数据总量不够"，是"同一药物没有第二个条件匹配的来源"。** 现有资源里，#2 的棋盘设计与 #5 的 MIC 扫描各自都够扎实，但它们不覆盖同一药物，所以无法互相校准。要打开分层重估，最便宜的一步是**给 #2 的两种药各找一个独立来源**（再 1 个即可到 2，仍不足 3），或**把 #1 的单浓度扩成浓度系列**（作者自己的实验，成本最低）。
2. **许可状态和 Aida 沉积一样糟。** #1 无 LICENSE，#4 的 Figshare 许可字段是 `null`（与 `28342064` 完全相同的模式）。**这意味着"许可未核实"不是一次孤立事故，而是这批作者的常见状态**——`docs/data-license-note.md` 的判断可以外推，作者邮件里应当一并问 #4。
3. **`.mat` 是主要障碍。** #5 的全部数据在 MATLAB `.mat` 里，本项目的零依赖原则（`validation/` 只用标准库）读不了。要用它，先要一次显式的格式转换决策，不能顺手加 scipy。

## 6. 未核查 / 未验证（必须与上面的结论分开读）

1. **#7 Bollenbach 的真实记录未找到。** 题目给的两个编号属于 #3。Bollenbach 实验室的数据可能在别处（Dryad / 实验室主页），本轮没有定位。
2. **#8 Vaisbourd 2025、#9 Foerster 2016 完全未核查。** 没有定位到记录，因此这两条在矩阵里是空白，不是"没有数据"。
3. **Cruz-Loya 未核查**（题目在限制里提到，但不在核查清单里）。
4. **#2 El Karoui 的许可未核验**：记录页未渲染 Rights 段，Zenodo 的 JSON 导出被反爬拦截。**在拿到许可前不得下载。**
5. **#3、#6 的具体内容未核验**：只有记录页描述，没有打开文件。3.9 GB（#3）远超单文件 50 MB 的门槛，本轮不下载是正确的。
6. **所有"菌株/培养基/重复/板位"为"页面未说明"的单元格，都是元数据没写，不是数据集没有。** 要确认必须下载，本轮不做。
7. **没有检查任何数据集的时间点密度**（这是 B7 建议里最关键的一项），因为都需要下载。

## 7. 复现方式

```bash
# Zenodo 记录页（页面渲染，curl 走不通时用浏览器或 WebFetch）
https://zenodo.org/records/15311905
https://zenodo.org/records/21321592
https://zenodo.org/records/24480038

# Figshare API（curl 可用）
curl -sS https://api.figshare.com/v2/articles/30780101 | jq '{title,doi,license,files:[.files[]|{name,size}]}'

# GitHub README
https://github.com/kawano270/medium_drug_interplay
https://github.com/Mitchell-SysBio/2025_GrowthCurves
```

注：`https://zenodo.org/api/records/<id>` 在本机经代理返回 **HTTP 502**，`zenodo.org/records/<id>/export/json` 返回反爬页面，所以 Zenodo 一侧全部靠页面渲染核验。这一点限制了可自动化的程度。

---

# 追加核查（T5，2026-12-10）

**本节追加，不改上文。** 上文 §0–§5 的结论按当时掌握的信息写，保留原样。本节补上四件事：Mitchell 的药名清单、Cruz-Loya 的定位、Vaisbourd 与 Foerster 的性质、Muetter 的形态。

## 6 方法说明

本轮除页面元数据外，对 Mitchell 的两个 `.mat` 做了**本地只读诊断**：下载（2.7 MB + 5.8 MB，均 < 50 MB），用 zlib 解压 MAT v5 的 `miCOMPRESSED` 段，再对解压后的字节流做字符串扫描。文件未入库、未提交、未再分发，仅用于确认药名是否存在。复现命令：

```bash
curl -sL -o /tmp/mitchell_p1.mat https://raw.githubusercontent.com/Mitchell-SysBio/2025_GrowthCurves/main/AllGrowthCurves_Part1.mat
python3 - <<'PY'
import struct, zlib, re
b=open("/tmp/mitchell_p1.mat","rb").read(); i=128; out=b""
while i+8<=len(b):
    t,s=struct.unpack_from("<II",b,i)
    if t==15:
        try: out+=zlib.decompress(b[i+8:i+8+s])
        except Exception: pass
        i+=8+s; continue
    i+=8+s
    if s%8: i+=8-s%8
for m in sorted(set(re.findall(rb"[A-Z][a-z]{4,20}", out))):
    print(m.decode())
PY
```

## 7 Mitchell 的药名清单（已核实）

解压后的字符串中，与药物相关的条目（`AllGrowthCurves_Part1.mat` 与 `_Part2.mat` 各出现一次，内容一致）：

```
Azacitidine, Azithromycin, Carbenicillin, Chloramphenicol, Ciprofloxacin,
Clarithromycin, Fosfomycin, Furazolidone, Kanamycin, Kasugamycin,
Nitrofurantoin, Nourseothricin, Rifampicin, Streptozotocin,
Sulfamethoxazole, Sulfamonomethoxine, Tetracycline HCl, Trimethoprim
```

**题目问的三种药全部在列**：`Tetracycline HCl`、`Ciprofloxacin`、`Rifampicin`。

**一个必须纠正的点：Mitchell 的数据里没有链霉素。** 清单里只有 `Streptozotocin`（链脲佐菌素，一种 DNA 损伤剂，与链霉素无关）。上文 §3 按题目给定把"链霉素因抗性盒排除"，实际情况更简单：**该数据集根本不含链霉素**，所以它是"缺口"，不是"被排除的候选"。这条改变了 §3 第二行的性质判断，不改变结论。

**多浓度的核实程度**：药名是**直接读出的**（字节级，可复现）；浓度轴是**结构上成立**的，依据三处：

| 位置 | 依据 |
| --- | --- |
| `figure1/Fig1_GrowthCurves_V4.m` | `uniDil = unique(allCCData{RI,"uM"}); nColors = length(uniDil)+1;` 按不同浓度建色标 |
| `supplementary_figure/Table2/getMICdata.m` | `dilutions = allCCData{RI,"uM"}`，遍历浓度找首个抑制浓度（AUC 比值 < 0.05） |
| `README.md` | "AllGrowthCurves_Part1.mat … contains the growth curve data"，列含 `DrugName` / `uM` / `Strain` |

**未核实**：每种药各有多少个浓度点。该 `.mat` 把 MATLAB `table` 存为 MCOS 不透明对象（顶层 class 17），解析需要 MATLAB 或重型解析器，本轮不做。所以矩阵里记"多浓度（结构成立，点数未核）"，不记"已核实点数"。

## 8 Cruz-Loya：位置、许可、形态（已核实）

| 项 | 值 |
| --- | --- |
| 位置 | Dryad `doi:10.5068/D14T2B`（v4，2021-06-15），151 284 B |
| 许可 | **CC0 1.0**（`https://spdx.org/licenses/CC0-1.0.html`）——本矩阵里**唯一无争议的许可** |
| 菌株 | BW25113 |
| 培养基 | LB（10 g/L tryptone, 5 g/L yeast extract, 10 g/L NaCl） |
| 读出 | **OD600，接种后 24 h 单点**（不是时序） |
| 药物 × 浓度 | 数据集 1：**12 种抗生素各一个固定亚致死剂量**（AMP 1.2、FOX 1.2、LVX 0.01、CPR 0.005、NTR 2、TMP 0.1、TOB 1.5、GEN 1 …）+ 全部两两组合；数据集 2：**ERY 与 TMP 的浓度系列**（12 步 2 倍稀释） |
| 重复 | 每条件 4 个重复，同一药物母液 |
| 温度 | 22 / 25 / 30 / 37 / 41 / 44 / 46 °C |
| 文件 | `data.csv`（100 887 B）、`conc_data_ERY_TMP.csv`（48 020 B）、`README.txt`（2 377 B） |

**判定**：许可干净、菌株相同、但**只有 24 h 终点值，没有生长曲线**。因此它**不能**约束 κ 或 zMIC（这两个参数需要浓度–生长速率的关系，而这里每个浓度只有一个终点 OD）。它也不是"单一固定浓度"——12 种药是固定浓度，ERY/TMP 是浓度系列。上文 §3 第一行"Kawano 与 Cruz-Loya 只有单一固定浓度"对 Cruz-Loya **只对了一半**：12 药固定，2 药有浓度轴。**限制仍然成立**（不能用 κ/zMIC），但理由要改成"终点值而非时序"，不是"单一浓度"。

## 9 Vaisbourd 2025 与 Foerster 2016

| 标签 | 实际是什么 | 是否 PD 来源 |
| --- | --- | --- |
| "Vaisbourd 2025" | Vaisbourd E., Bren A., Alon U. & Glass D. S. (2025), *ACS Synthetic Biology* **14**(4), 1309–1315。合成基因线路/分化电路方向，来自 Uri Alon 实验室 | **不是**。与抗生素药效无关，本矩阵不计入 |
| "Foerster 2016" | Foerster et al., *BMC Microbiology* 2016, `10.1186/s12866-016-0838-9`，**淋病奈瑟菌**（*Neisseria gonorrhoeae*）时间杀菌曲线与药效建模，CC BY 4.0 | **是 PD 数据，但物种不同**。有 CFU 时间杀菌，可作为方法学参照，不能与大肠杆菌数据合并 |

Vaisbourd 的判定依据是 Alon 实验室的出版物列表（`weizmann.ac.il/mcb/alon/publications`），未能拿到全文（付费墙）。若该文实际含抗生素数据，本条需要更正——目前记为"非 PD"。

## 10 Muetter：与发光论文的对应关系

| 项 | 值 |
| --- | --- |
| 记录 | Zenodo `21321592`（v2，2026-07-12），`15261454`（v1，2025-04-22），后者是前者的版本源 |
| 作者 | Muetter, Malte（ETH Zurich） |
| 许可 | CC BY 4.0 |
| 标题 | "Experimental Data For the Luminescence Experiments" |
| 描述（原文） | "This repository contains all data and models we produced for the Luminescence Paper." |
| 是否含 CFU | **无证据**。描述只提"data and models"，标题指明读出是发光 |
| 是否条件匹配杀菌数据 | **否**。发光报告基因读出，不是 CFU 计数，也不是 OD 生长曲线 |
| 文件清单 | **未能核验**：Zenodo API 与记录页在本轮均返回 403（"unusual traffic"），DataCite 不提供文件列表 |

**结论**：这条记录与 Bollenbach 无关（上文 §1 已纠正），与抗生素药效也无关。它是一个发光报告基因数据集，**不计入 PD 矩阵**。

## 11 计数更新

| 药物 | 可用来源（更新后） | 可用于 κ / zMIC | 计数 |
| --- | --- | --- | ---: |
| **环丙沙星** | El Karoui（棋盘，时序）、Mitchell（多浓度，时序）、Cruz-Loya（固定剂量，24 h 终点） | 前两个可用；Cruz-Loya 因终点值不可用 | **2** |
| 四环素 | El Karoui（棋盘，时序）、Mitchell（多浓度，时序）、Cruz-Loya（无 TET） | 前两个可用 | **2** |
| 利福平 | Kawano（单浓度，仅参数）、Mitchell（多浓度，时序） | 仅 Mitchell 可用 | **1** |
| 红霉素 | Kawano（单浓度）、Mitchell（多浓度）、Cruz-Loya（浓度系列但终点值） | Mitchell 可用 | **1** |
| 甲氧苄啶 | Cruz-Loya（浓度系列，终点值）、Mitchell（多浓度，时序） | Mitchell 可用 | **1** |
| 氨苄西林 | UPEC（单细胞存活）、Cruz-Loya（固定剂量，终点值）、Foerster（不同物种） | 均不可用于 κ | **0** |
| 卡那霉素 / 萘啶酸 | Kawano（单浓度） | 否 | **1（不可用）** |
| 链霉素 | **无**（Mitchell 不含；Kawano 不含） | — | **0** |

**规则不变：≥3 个条件可比的独立来源才开分层重估。** 最高计数从 1 升到 **2**（环丙沙星、四环素），仍不足 3。

因此：**仍不开层次重估**，结论与上文 §0 一致。变化在于"最接近的是环丙沙星（2 个候选，其中 1 个未验证）"这句要改成"**环丙沙星与四环素各有 2 个可用来源，都还差 1 个**"——下一轮只要再找到任一药物的第三个条件匹配来源，就可以开。

## 12 本轮未做 / 未验证

1. **未核实** Mitchell 每种药的具体浓度点数（MCOS 不透明对象，见 §7）。
2. **未核实** Cruz-Loya 的 `data.csv` 逐列结构（只读了 Dryad 元数据与 `usageNotes`，未下载 CSV）。许可为 CC0，下载没有障碍，只是本轮没有需要。
3. **未核实** Vaisbourd 2025 全文（付费墙）。
4. **未核实** Muetter 的文件清单（Zenodo 403）。
5. **未重新核验** El Karoui 的许可（记录页仍不渲染 Rights 段）。

---

# 追加核查（V3，2026-12-11）

## 13 Vaisbourd 2025：以 PMC12607625 为入口重读

**结论：注册表里的归属是对的，错的不是归属，是"未核实"这三个字后面藏着的内容。**

| 项 | 值 | 来源 |
| --- | --- | --- |
| 标题 | Principles of bacteriostatic and bactericidal antibiotics at subinhibitory concentrations | PMC12607625 |
| 作者 | Elizabeth Vaisbourd, David Shaanan Glass, Yifan Yang, Avi Mayo, Anat Bren, Uri Alon | 同上 |
| 期刊 | *mBio* (ASM)，2025 | 同上 |
| DOI | `10.1128/mbio.02066-25` | 与注册表一致 |
| 菌株 | **MG1655**（CGSC #6300，主实验）；**BW25113**（验证，Fig. S3） | 同上 |
| 培养基 | M9 + 0.05% 酪蛋白氨基酸 + 0.2% 葡萄糖（M9C）；BW25113 用 M9 + 葡萄糖 | 同上 |
| 抗生素 | **15 种**：萘啶酸、呋喃妥因、甲氧苄啶、链霉素、壮观霉素、氯霉素、硫藤黄素、庆大霉素、氨苄西林、四环素、多西环素、利福平、磷霉素、红霉素、环丙沙星 | 同上 |
| 浓度设计 | 亚 MIC 系列，按各药 MIC 归一化；接种量实验用每药固定剂量 | 同上 |
| 时间分辨率 | **7–10 分钟**，培养 15–50 h | 同上 |
| 数据可得性 | **无仓库、无 accession、无数据集 DOI**；只有补充材料 PDF（`10.1128/mbio.02066-25.SuF1`，含 Fig. S1–S7、Table S1–S3） | 同上 |

**三条对本项目的直接后果：**

1. **不能用于重分析。** 生长曲线没有沉积，只有补充 PDF。所以它是"已知存在但不可用"的来源，不进任何计数。
2. **菌株不匹配。** 主实验是 MG1655，本项目与 Aida 沉积是 BW25113。BW25113 只出现在验证图里，不能当条件可比。
3. **它是链霉素唯一的现代条件匹配候选，但也用不了。** 这解释了为什么 `docs/pd-data-matrix.md` §11 里链霉素计数是 0——不是没人测，是测了没存。

**注册表处置**：`sources.json` 与 `datasets.json` 的 Vaisbourd 条目新增 `verifiedAttribution` 块（作者、菌株、培养基、15 种药、时间分辨率、数据可得性、可复用性），**原有字段一字未改**。归属本来就对，所以没有勘误，只有补全。

## 14 Cruz-Loya：元数据已核，字节未取到

| 项 | 值 | 状态 |
| --- | --- | --- |
| 浓度单位 | **mg/mL**（方法表 "Dose (mg/mL)"） | ✅ 已核 |
| 温度 | 22 / 25 / 30 / 37 / 41 / 44 / 46 °C，7 档 | ✅ 已核 |
| 读数时间点 | **接种后 24 h 单点 OD600** | ✅ 已核 |
| 菌株 / 培养基 | BW25113 / LB | ✅ 已核 |
| 重复 | 每条件 4 个，同一药物母液 | ✅ 已核 |
| 许可 | CC0 1.0 | ✅ 已核 |
| CSV 逐列结构 | `data.csv` 100 887 B、`conc_data_ERY_TMP.csv` 48 020 B | ❌ **未取到** |

**阻塞原因（如实记录）**：Dryad 的元数据 API 可读（`api/v2/datasets/...` 返回 200），但**文件字节端点要求 bearer token**：

```
GET https://datadryad.org/api/v2/files/748390/download  → 401 {"error":"Unauthorized, must have current bearer token"}
GET https://datadryad.org/stash/downloads/file_stream/748390 → 403
```

所以本轮**没有**做"教学参数预测 ψ(C)/ψmax 与观测相对生长的对照"，也**没有**提交派生表——没有字节就没有派生。这不是许可问题（CC0 明确允许），是访问问题。

**下一轮要做的**（已写进 `docs/option-b-runbook.md` 之外的待办，见 §15）：用带 token 的 Dryad 客户端或浏览器会话取一次 `data.csv`，核 24 h 终点值的列名与单位，再按 `ψ(C)/ψmax` 与 `OD_drug/OD_nodrug` 的方向性对照。**必须先写映射假设**（终点 OD 比 ↔ 生长速率比的粗糙程度），否则会把它当成校准。

## 15 计数是否变化

**不变。** Vaisbourd 因不可复用不计入，Cruz-Loya 已计入但只能作"终点值"参照。§11 的表格维持：

- 环丙沙星 2、四环素 2、利福平 1、红霉素 1、甲氧苄啶 1、链霉素 0。
- 规则不变（≥3 个条件可比），**仍不开层次重估**。

**一条新的判断**：链霉素的 0 现在是"确定性的 0"——Vaisbourd 测了 15 种药含链霉素，但没存数据。所以链霉素不是"缺研究"，是"缺公开数据"。这个区别影响下一步该做什么：不是找文献，是要数据。

---

## 16 Cruz-Loya 的 Zenodo 镜像：只有代码，没有数据（W5）

查 DataCite 标题检索，同一数据集在 Zenodo 上有两个记录：

| 记录 | 类型 | 许可 | 文件 |
| --- | --- | --- | --- |
| `10.5281/zenodo.4916623`（concept） | **Software** | MIT | — |
| `10.5281/zenodo.4916624`（v1） | **Software** | MIT | **仅 `get_fr_advi_params.py`，4 844 B** |

**镜像不是数据。** 它是 Dryad 提交里那个分析脚本的副本（Dryad 的 `relatedWorks` 也把它标为 `software`）。`data.csv` 与 `conc_data_ERY_TMP.csv` **不在 Zenodo 上**。

所以"优先尝试 Zenodo 镜像"这条路**走到头了**：不是没找到，是镜像里只有 4.8 kB 的 Python 文件。CSV 的唯一公开位置仍是 Dryad，而 Dryad 的文件端点要 bearer token（§14 已记录 401/403）。

**剩下的唯一路径**：由你在浏览器里登录 Dryad 手动下载两个 CSV（100 887 B + 48 020 B），放到本地。拿到字节后，按 §14 的待办做对照——**先写映射假设**（终点 OD 比 ↔ 生长速率比的粗糙程度），只报方向与量级，不当校准。

**注意许可层级**：Dryad 记录本身是 **CC0 1.0**，所以手动下载后做派生表并提交是允许的（这与 Aida 沉积的 `unverified` 完全不同）。Zenodo 那两个 MIT 记录只覆盖脚本，不覆盖数据。
