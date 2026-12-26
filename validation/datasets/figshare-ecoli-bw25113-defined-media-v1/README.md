# figshare-ecoli-bw25113-defined-media-v1

独立于仓库主数据集的第二份 *Escherichia coli* BW25113 OD600 数据，用于外部验证。

## 来源

- 沉积：Zhang S, Sawamura K, Ying B-W. *Ten thousand growth curves of different bacteria grown in hundreds of different media.*（Figshare 31239436；数据集文件 `metadata.source.authors` 仍记为 Aida 与 Ying，见 `docs/data-inventory-accuracy.md` §3.4）
- 仓库：[Figshare 31239436](https://doi.org/10.6084/m9.figshare.31239436)（许可未核实：Figshare API 元数据为 null；DataCite 记录 CC BY 4.0，2026-12-25 核对；见 `docs/data-license-note.md`）
- 使用文件：`Curves_I.xlsx`、`Curves_II.xlsx`、`Curves_III.xlsx`（OD600 时间序列）、`Info_I.xlsx`、`Info_II.xlsx`、`Info_III.xlsx`（曲线到培养基与物种的映射）

本目录只保存规范化后的派生数据；原始 XLSX 不随仓库分发，可由上述 DOI 下载。

## 选择规则

1. 只保留 `Bacterial abbr. = Ec`（*E. coli* BW25113）的曲线。
2. 只保留**确实生长**的培养基：0.5 h 到 24 h 的 OD600 中位上升 ≥ 0.3。这一步是必要的——源数据里有大量培养基的曲线在 24 h 内几乎不动，拟合它们会得到很小的残差，却没有证明任何生长行为。
3. 每种培养基按曲线 ID 字典序最多取 12 条（不足则全取），用种子 `3817` 洗牌后留 2 条作开发集，其余作训练集。
4. 时间窗 0.5–24 h，沿用源数据 0.5 h 的采样间隔。
5. 每条曲线截断到**观测峰值**。模型只有生长项，没有死亡或沉降项；若干富培养基曲线在峰值后回落 0.1 OD 以上，截断是逐条曲线统一应用的确定性规则。

通过的 5 种培养基及其 24 h OD 中位上升：

| 培养基 | 24 h OD 上升 |
| --- | ---: |
| `SW_c00003` | 0.796 |
| `SI_c00003` | 0.629 |
| `LE_c00187` | 1.195 |
| `LE_c00115` | 0.674 |
| `LE_c00113` | 0.705 |

## 文件

| 文件 | 内容 |
| --- | --- |
| `figshare-ecoli-bw25113-defined-media-v1.json` | 规范化观测数据集（`kind = observation-dataset`） |
| `figshare-ecoli-bw25113-defined-media-v1.csv` | 同一份数据的表格形式 |
| `checksums.json` | 规范化文件的 SHA-256 与来源信息 |

规模：1,733 个观测、43 条曲线、5 种培养基（12 / 12 / 7 / 6 / 6 条）。

## 复现

```bash
# 需要 openpyxl，仅生成时需要，验证程序运行时不依赖
python -m pip install openpyxl
python validation/tools/build_external_dataset.py --raw <存放源 XLSX 的目录>
```

生成过程是确定性的：同样的输入文件得到逐字节相同的 JSON。

## 用途与限制

这份数据用于 `validation/external_validation/` 的跨研究验证：同一菌株、不同实验室批次、不同培养基化学组成。

它**不**用于扩大主拟合的训练集。每种培养基有自己的 ψmax，把不同条件混在一起拟合一个参数没有物理意义；混合只会把培养基差异算进残差。

已知限制：5 种培养基中有 2 种（`LE_c00115`、`LE_c00113`）的重复曲线起始时间相差 2.5–3.5 h，明显分成两簇，像是两个接种批次。逐条曲线单独拟合时残差只有 0.011–0.027 OD，说明生长律够用；但合并拟合要求所有曲线共用一套参数，前提不成立，残差因此放大到 0.10–0.17 OD。详见 `validation/results/summary.md` 第 6 节。

这份数据因此也用来验证「合并有效性」诊断：起始时间离散超过 1 h 时，应当报告为批次效应，而不是把残差归咎于模型形式。
