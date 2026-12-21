# figshare-cross-condition-panel-v1

Round02 中 **24 个化学成分明确培养基**、每个 **12 条**生长曲线的平衡面板，共 **288 条曲线**、**12 672 个观测**，时间窗 0.5–22 h（44 个时间点）。

## 来源

- 论文：Aida H, Ying B-W. *Population dynamics of Escherichia coli growing under chemically defined media.* Scientific Data 12:984 (2025). DOI [10.1038/s41597-025-05356-3](https://doi.org/10.1038/s41597-025-05356-3)
- 数据：Figshare [10.6084/m9.figshare.28342064.v1](https://doi.org/10.6084/m9.figshare.28342064.v1)，CC BY 4.0
- 使用文件：`BW25113_Growth_Round02.xlsx`、`BW25113_GrowthDataEvaluation.xlsx`

## 为什么需要它

应用内置的全部曲线都来自**同一个**培养基（`Cond00003`）。用这些数据能回答的唯一问题是"这个带覆盖不覆盖同一培养基的更多曲线"，无法回答"它覆盖不覆盖**另一种**培养基"。加多少 `Cond00003` 的曲线都换不来这个答案。

Round02 在**同一个轮次**里测了 176 个不同培养基、每个 12 条曲线。轮次被固定住，条件轴单独变化，正好补上缺的那一维。`npm run benchmark:cross-condition` 用它测量跨条件覆盖率。

## 选择规则

1. 只取 `Assay ID` 前缀为 `Round02` 的测定。
2. 只保留在 0.5–22 h 内 **44 个时间点全部完整**的曲线。源工作簿里有 840 条曲线在该窗口内存在缺口，一律排除——宁可少选条件，也不让"12 个标签"冒充"12 条完整曲线"。
3. 只保留恰好有 12 条完整曲线的条件（共 120 个合格条件），避免某个条件因曲线多而被过度加权。
4. 合格条件按标识符排序后**等距抽 24 个**（步长 5），让面板跨越整个标识符范围，而不是取一段连续编号——连续取号正是内置子集已经暴露的选取缺陷。
5. 不做平滑、插值、扣空白或 OD→CFU 换算。

选中条件：`Cond00178`、`Cond00184`、`Cond00189`、`Cond00194`、`Cond00199`、`Cond00204`、`Cond00209`、`Cond00222`、`Cond00227`、`Cond00232`、`Cond00237`、`Cond00242`、`Cond00247`、`Cond00260`、`Cond00265`、`Cond00270`、`Cond00275`、`Cond00280`、`Cond00301`、`Cond00306`、`Cond00311`、`Cond00332`、`Cond00337`、`Cond00342`。

## 真实性验证

| 检查 | 结果 |
| --- | --- |
| `Round02.xlsx` 大小 / MD5 / SHA-256 | 1 048 361 字节 / `b65f3561…` / `ea786d6b…`（与 Figshare API 的 `computed_md5` 一致） |
| `GrowthDataEvaluation.xlsx` MD5 / SHA-256 | `6df42487…` / `2ae299c0…`（与仓库 `acquisition.json` 一致） |

## 复现

原始工作簿被 `.gitignore` 排除，因此入库的是派生 JSON/CSV。重新生成：

```bash
mkdir -p /tmp/figshare-round02-raw
curl -sL -o /tmp/figshare-round02-raw/BW25113_Growth_Round02.xlsx \
  "https://ndownloader.figshare.com/files/53453714"
cp data/raw/figshare-bw25113-growth-v1/BW25113_GrowthDataEvaluation.xlsx /tmp/figshare-round02-raw/
npm run data:build:panel -- --raw /tmp/figshare-round02-raw
```

同一工作簿重复运行必须逐字节一致；构建脚本对大小、MD5 与 SHA-256 三重校验，任一不符即退出。

## 限制

- 条件之间的差异**不是**独立实验室之间的差异；这里看不到实验室效应。
- 24 个条件是 120 个合格条件里的等距样本，不是随机样本，也不代表全部 176 个培养基。
- 曲线在重复之间被复用，因此标准误略微低估。
- 预测分支固定为训练均值模型；参数化分支未评估。
- 单个条件只有 12 条曲线，4 条用于拟合均值后最多剩 8 个校准单元，**结构上无法表达 90% 或 95% 水平**。跨条件池化后才有足够曲线。
