# 原版基准记录（步骤 01–04）

## 环境

| 项目 | 实际值 |
| --- | --- |
| 操作系统 | macOS 27.2.1 (Darwin 27.2.0, arm64, Apple M-series) |
| 主机 | Kengo.local |
| Node.js | v22.23.4（满足 engines >=20.19.0，22 系列） |
| npm | 10.9.9 |
| Python | 3.13.12（.venv 虚拟环境） |
| Git | 2.54.0 (Apple Git-157) |
| 应用版本 | 6.2.1（package.json 为准；check:version 通过） |
| 分析版本 | 2.2.0 (ecolab-research-analysis-v2)；core 2.0.0；model 1.0.0 |

Python 依赖（review-final/python-packages.txt）：numpy 2.5.5、scipy 1.18.1、pytest 8.4.2、pandas 3.1.2、matplotlib 3.11.2。`pip check` 无冲突。

## 源码来源与回滚点

- 原始 ZIP：`original-backup/ecolab-antibiotic-modeling-ef372c5.zip`
- 原始目录副本（项目目录之外）：`original-backup/ecolab-original-6.2.1/`
- ZIP 不含 Git 历史，按手册"无 Git 历史时保留原始目录副本"处理：导入后建立本地仓库，
  基线提交 `21cb81686393de0d6f52117b3a10c79a3bbcda48`（main），专用分支 `ecolab-research-r03`。
- 五个待改文件的原始 SHA-256 与手册 `原版 SHA-256` 逐项一致（见下表），确认未混入其它版本。

| 文件 | 原版 SHA-256 | 手册值一致 |
| --- | --- | --- |
| index.html | 068bf1760b59ebf536c8527506093784baa136413b452e8949494061460b8bac | 是 |
| src/analysis/kill-workflow.js | 98771a1459a605dd59dc8853548a4ef38d240d6458c4b420462fd218f5d47ee2 | 是 |
| validation/models/profile.py | fb6b99e98265ea512094712df16c66451f578b8a9c68bec26da6eec4b786d7d7 | 是 |
| validation/run_validation.py | d5ea9dac04876318ff46917b77ee30c9f9b4b47cf0e0dd6d35813a9964ca6424 | 是 |
| validation/tests/test_coverage.py | 42b4a364bff854d18f19e79f4270029f37268a0ef9a21b25e4fbcaa170c8562b | 是 |

## 原版测试结果

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `npm test` | 0 | tests 977，pass 975，fail 0，skipped 2，duration 324.6 s（node-tests.log） |
| `python -m pytest validation/tests -q` | 0 | 123 passed，33.3 s（python-tests.log） |
| `npm run audit:data` | 1 → 0 | 见下方说明 |
| `npm run check:version` | 0 | 6.2.1 一致（version.log） |

### 原版已有失败说明（必须记录）

`npm run audit:data` 首次执行退出码 1：

```
Error: figshare-bw25113-growth-v1 source file cannot read
data/raw/figshare-bw25113-growth-v1/BW25113_Growth_Round01.xlsx: ENOENT
```

原因：该数据集的三份 XLSX 原始载荷被 `.gitignore` 排除（`data/raw/*` 仅保留 `acquisition.json`），
发布 ZIP 中只有采集清单。按项目既有采集流程执行 `npm run data:acquire:figshare`
（按 `acquisition.json` 的 URL、字节数、MD5、SHA-256 逐份校验），三份载荷通过校验后
`audit:data` 退出码 0：`Data audit passed: 1 model, 1 parameter set, 14 sources, 7 dataset records, 6 drug records.`

结论：原版审计失败属于发布包缺少原始载荷，而非代码缺陷；补齐校验通过的载荷后基线为 PASS。

## 判定

| 项目 | 状态 |
| --- | --- |
| Node 全量测试 | PASS（977/975 pass，2 skip，0 fail） |
| Python 全量测试 | PASS（123 passed） |
| 数据审计 | PASS（补齐原始载荷后） |
| 版本一致性 | PASS |
