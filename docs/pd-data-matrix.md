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
