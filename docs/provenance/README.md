# 一手许可与溯源证据（P0/L1）

抓取时间：**2026-12-10T06:04:08Z**（UTC）。环境：本机 macOS arm64，无代理，未认证访问公开端点，`curl -L`、45 s 超时、UA `ecolab-provenance/1.0`。

原始响应保存在本目录：三个注册中心的 JSON 逐字节原样，未做任何编辑；校验和与字节数见 `MANIFEST.json`。**出版方页面是例外**——只存许可声明摘录，理由见第 1.1 节。本文件只做转述与定位，不替代原始文件。

## 1. 文件清单

| 文件 | 来源 | 字节 | sha256（前 16 位） |
| --- | --- | ---: | --- |
| `figshare-28342064.json` | Figshare API v2 `/articles/28342064` | 5 690 | `6fe85139425138f7` |
| `figshare-28342031.json` | Figshare API v2 `/articles/28342031` | 135 559 | `88e8fc49f26d5915` |
| `figshare-28746800.json` | Figshare API v2 `/articles/28746800` | 126 421 | `aaa28b323a25abfc` |
| `figshare-28342034.json` | Figshare API v2 `/articles/28342034` | 80 914 | `05491c13127fafd4` |
| `datacite-10.6084-m9.figshare.28342064.json` | DataCite REST `/dois/10.6084/m9.figshare.28342064` | 5 378 | `7625fecda28a62b7` |
| `crossref-10.1038-s41597-025-05356-3.json` | Crossref `/works/10.1038/s41597-025-05356-3` | 10 950 | `e762bb3a2686a892` |
| `nature-s41597-025-05356-3-licence-excerpt.txt` | Nature 文章页，**仅许可声明摘录** | 2 378 | `d665b58a13a70c5a` |

**未能归档的一项**：Figshare 文章页（`figshare.com/articles/dataset/…/28342064`）对非浏览器客户端返回 **HTTP 202 且 body 为 0 字节**（反爬挑战）。因此"页面不显示许可字段"这句话**在本目录里没有文件支撑**，它来自一次人工浏览器访问，只能作为人工观察记录，不能当作一手证据引用。已在 `MANIFEST.json` 的 `failed_attempts` 里如实记下。

### 1.1 为什么出版方页面只存摘录

第一版把 Nature 文章页的完整 HTML（295 127 字节）原样存进了仓库。这是错的，而且错在本轮要纠正的同一件事上：**该文章是 CC BY-NC-ND 4.0**，把渲染后的全文复制进一个公开源码仓库，就是在 ND 条款下分发受许可保护的材料。注册中心的 JSON 是另一回事——那是小体积的事实性元数据，不存就无法复现"三方冲突"这个结论，存下来属于合理引用。

现在的做法：全文抓取过、哈希过（`full_page_sha256 = 346c13e7…`，记在 `MANIFEST.json` 的 `excerpt_of` 里），但**不入库**；只保留许可声明那一段逐字原文，因为那是本目录唯一需要证明的东西。`MANIFEST.json` 的 `withheld` 字段写明了这条判断。

顺带说明这段摘录**不能**证明什么：它只证明**论文**是 CC BY-NC-ND 4.0，不证明沉积的许可。Springer 的标准措辞本身就写着第三方材料"unless indicated otherwise"不在此列，而沉积是独立条目、有独立的注册记录——这正是三方分歧的由来。

## 2. 三方陈述对照（核心）

| 来源 | 字段路径 | 陈述 |
| --- | --- | --- |
| Figshare API v2，`28342064` | `license` | `{"value": null, "name": null, "url": null}` —— **未声明** |
| Figshare API v2，`28342031` | `license` | 同上，**未声明** |
| Figshare API v2，`28746800` | `license` | 同上，**未声明** |
| Figshare API v2，`28342034` | `license` | 同上，**未声明** |
| **DataCite REST，`10.6084/m9.figshare.28342064`** | `data.attributes.rightsList[0]` | **`cc-by-4.0`**，`"Creative Commons Attribution 4.0 International"`，`https://creativecommons.org/licenses/by/4.0/legalcode` |
| Crossref，论文 `10.1038/s41597-025-05356-3` | `message.license[0..1]` | **CC BY-NC-ND 4.0**（`tdm` 与 `vor` 两条都是） |
| Nature 文章页 | Rights and permissions 段 | `Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International License` |

## 3. 冲突逐条

**冲突一：沉积的许可在两个官方注册中心里不一致。**
同一个 DOI（`10.6084/m9.figshare.28342064`），Figshare 自己的 API 说"无许可"，DataCite（DOI 的权威注册机构）说 **CC BY 4.0**。两者都不是第三方转述，都是机器可读的一手元数据。**目前无法从这两个来源判定哪个是作者的真实意图**，只能记为"未核实"。

**冲突二：数据与论文的许可不同。**
沉积（数据）与论文（文章）是两个独立作品：数据一侧最多只能说 CC BY 4.0（DataCite），论文一侧明确是 CC BY-NC-ND 4.0。**不能把论文的 NC-ND 直接套到数据上**，也不能反过来用数据的 CC BY 去解释论文。

**冲突三：历史报告之间互相矛盾，且两边的依据不同。**
上一轮 B1 记录"沉积未声明许可证"（依据 Figshare API，正确）；本轮之前的注册表写 `redistributable_with_attribution_CC-BY-4.0`（依据 DataCite，**也不是凭空来的**）。两句话各对一半，冲突的根源是**引用的是不同的注册中心**，而不是有人编造。

**因此本轮更正一处既有判断**：`redistributable_with_attribution_CC-BY-4.0` 这个写法**有出处**（DataCite `rightsList`），说它"没有出处"不准确；它的问题是**只引了 DataCite、没提 Figshare API 的 null**，把一个有争议的状态写成了确定状态。正确写法是"未核实，且两个注册中心互相矛盾"。

## 4. 四个沉积是什么（同一批资产，按轮次切分）

| article | 标题 | 文件数 | 合计字节 | 类型 |
| --- | --- | ---: | ---: | --- |
| `28342064` | Bacterial growth profiles across one-thousand chemical-defined media | 9 | 9 931 433 | **9 个 XLSX** |
| `28342031` | Bacterial growth curve images I (Rounds 1-3) | 421 | 17 228 126 | PNG（420）+ 1 个 INI |
| `28746800` | Bacterial growth curve images II (Rounds 4-5) | 392 | 14 631 691 | PNG（390）+ 2 个 INI |
| `28342034` | Bacterial growth curve images III (Rounds 6-7) | 248 | 9 039 066 | PNG（248） |

`28342064` 的 9 个文件，全部是 `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`：

| 文件 | 字节 |
| --- | ---: |
| `BW25113_Growth_Round01.xlsx` | 1 004 441 |
| `BW25113_Growth_Round02.xlsx` | 1 048 361 |
| `BW25113_Growth_Round03.xlsx` | 907 347 |
| `BW25113_Growth_Round04.xlsx` | 1 066 881 |
| `BW25113_Growth_Round05.xlsx` | 1 320 436 |
| `BW25113_Growth_Round06.xlsx` | 664 608 |
| `BW25113_Growth_Round07.xlsx` | 456 581 |
| `BW25113_Medium composition.xlsx` | 2 693 064 |
| `BW25113_GrowthDataEvaluation.xlsx` | 769 714 |

**这条清单改变了一个此前的假设**：Rounds 02–07 的原始 OD **不是只有图片**，它们有完整的 XLSX 工作簿，且单个文件都小于 1.4 MB。Rounds 02–07 六个工作簿合计 **5 464 214 字节（约 5.2 MB）**，远低于 50 MB 的授权门槛。P3 的"取得 Cond00003/00007 所在轮次的原始 OD 重拟合"因此是可行的，前提是许可状态按 L2 的措辞标注为"仅本地诊断"。

## 5. 结论（供 L2/L3 引用）

1. **沉积许可状态 = 未核实**。两个官方注册中心互相矛盾（null vs CC BY 4.0），没有任何一方能单独作为授权依据。
2. **论文许可 = CC BY-NC-ND 4.0**，三方一致（Crossref 两条、Nature 页面），这条没有争议。
3. 因此 `data/registry/datasets.json` 里的状态必须写成"未核实"，并在同一处**同时**写出两个冲突来源；只写"论文是 NC-ND"会隐去 DataCite 的 CC BY 4.0，只写"CC BY 4.0"会隐去 Figshare API 的 null。
4. 风险等级与处置选项见 `docs/data-license-note.md`（L3）。**在拿到作者书面确认前，不新增任何以再分发为目的的派生产物。**
