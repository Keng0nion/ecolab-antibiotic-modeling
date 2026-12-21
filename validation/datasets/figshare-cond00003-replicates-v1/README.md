# figshare-cond00003-replicates-v1

`Cond00003`（化学成分明确培养基，K2HPO4 61.5 mM）的 **504 条** 独立生长曲线，用于把单条件参数估计从 12 条曲线扩展到全部可用重复。

## 来源

- 论文：Aida H, Ying B-W. *Population dynamics of Escherichia coli growing under chemically defined media.* Scientific Data 12:984 (2025). DOI [10.1038/s41597-025-05356-3](https://doi.org/10.1038/s41597-025-05356-3)
- 数据：Figshare [10.6084/m9.figshare.28342064.v1](https://doi.org/10.6084/m9.figshare.28342064.v1)，CC BY 4.0
- 使用文件：`BW25113_Growth_Round01.xlsx`（OD600 时间序列）、`BW25113_GrowthDataEvaluation.xlsx`（`Label` → `Condition ID` 映射）

## 为什么需要它

仓库的 canonical 数据集只用了 `Cond00003` 的 12 条曲线。源数据同一条件实际有 **540** 条（Round01 528 条 + Round04 12 条），其中 504 条在 0.5–22 h 窗口内至少 40 个有效点。丢掉其余 492 条，正是单条件标准误看起来"到顶"的原因。

## 选择规则

1. 只保留 `Condition ID = Cond00003` 且 `Assay ID` 以 `Round01` 开头的曲线（Round04 的 12 条在该文件中为空列）。
2. 时间窗 0.5–22 h，沿用源数据 0.5 h 采样间隔。
3. 每条曲线至少 40 个有限观测点；否则剔除。
4. 不做平滑、插值、扣空白或 OD→CFU 换算。

结果：**504 条曲线、21,792 个观测**。

## 真实性验证

构建脚本在写出任何文件前执行三项检查，任一失败即中止：

| 检查 | 结果 |
| --- | --- |
| `BW25113_Growth_Round01.xlsx` MD5 | `c24e2d5b0b54c79a55b11d8868e73ad8`（与 Figshare API 一致） |
| `BW25113_Growth_Round01.xlsx` SHA-256 | `d81c738fdf7885195203de9b8b28bc221cf81992dffe1288c42b81aa6876d921`（与仓库 `data/raw/.../acquisition.json` 一致） |
| `BW25113_GrowthDataEvaluation.xlsx` MD5 / SHA-256 | `6df4248797486cb5ecbafd598fb7d28e` / `2ae299c04f6a4de7401d3896413030db050b28691764be7940da471f351e03b1` |
| 与 canonical 12 条曲线逐点比对 | **528 点，最大绝对差异 0.0** |

第三项最关键：它证明本数据集与仓库已发布、已审核的数据来自同一份源文件，而不是另一份同名文件。

## 文件

| 文件 | 内容 |
| --- | --- |
| `figshare-cond00003-replicates-v1.json` | 规范化观测数据集（`kind = observation-dataset`） |
| `figshare-cond00003-replicates-v1.csv` | 同一份数据的表格形式 |
| `checksums.json` | 派生文件的 SHA-256、源文件校验值与交叉验证记录 |

## 复现

```bash
python -m pip install openpyxl
python validation/tools/build_cond00003_replicates.py --raw <存放源 XLSX 的目录>
```

若 `--raw` 目录缺少源文件，脚本会从 Figshare 下载并按上表校验。构建是确定性的：同样的输入得到逐字节相同的 JSON。

## 用途与限制

用于 `validation/replicates/`：逐曲线拟合 + 随机效应合并，估计 `Cond00003` 条件下 `ψmax` 的**条件均值**及其精度。

**必须区分两个量**：

- **条件均值的标准误**（随机效应，约 `0.0012`）：适合作为模型参数的不确定度。
- **单条曲线的预测离散**（曲线间 SD，约 `0.028`）：预测一条新曲线时应该用它，比前者大约 25 倍。

把后者当成前者，会得出"单条曲线也能精确到 0.001"的错误结论。

已知限制：

- 504 条曲线来自同一轮实验（Round01），但仍存在板间与批次变异（I² ≈ 0.998）。随机效应把这些变异保留在区间里，而不是当作噪声抹掉。
- 该条件 24 h OD 上升只有 0.21–0.28，属于弱生长条件。生长幅度小意味着信噪比低于富培养基，这也是曲线间 SD 偏大的原因之一。
- 这些曲线不含抗生素处理，只用于无药生长参数，不用于药效参数。
