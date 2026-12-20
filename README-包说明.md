# EcoLab 6.2.1 + R03/R04/R05/R06 —— 全部代码

本包是 EcoLab 6.2.1 完成 R03 研究性升级、R04/R05/R06 引擎强度优化后的**完整源码与数据**，可直接运行。R05 的复审、文献、实施与验证见 `docs/R05-optimization.md`；R06（同行专家视角的再优化：代数起点、同时区间、一阶段诊断、DL 回归分母、Foerster 2016 真实数据验证、21 600 数据集模拟）见 `docs/R06-optimization.md`。
产物（论文、日志、结果、截图、验收表）在另一个包 `ecolab-r03-outputs.zip` 中。

## 目录

```
ecolab-r03-code/
├── .git/                    版本记录（分支 ecolab-research-r03，基线提交 21cb8168）
├── bin/                     CLI 入口（bin/ecolab.js）
├── src/                     科学核心与浏览器应用
│   ├── analysis/            模型、似然、优化、分析工作流
│   │   └── tests/           含新增 kill-profile-restart.test.js
│   ├── app/                 浏览器应用
│   │   ├── research/        新增 two-stage-ui.js
│   │   └── styles/          新增 two-stage.css
│   ├── cli/  model/  experiment/  registry/  tests/
├── validation/              独立 Python 验证程序
│   ├── models/              含新增 two_stage_regoes.py
│   ├── tests/               含新增 test_two_stage_regoes.py
│   ├── datasets/            含新增 r02_synthetic.csv
│   ├── research_replication/ 新增：22 组复算、参数恢复、正式覆盖率、优化审计、区间检查、HTTP 检查
│   ├── local_research_server.py   新增：同源本地服务
│   └── run_validation.py    八阶段验证主程序
├── scripts/                 构建、审计、基准、静态资源
│   └── static/              含新增 two-stage.html、two-stage-example.csv
├── data/                    登记表、夹具、派生数据、原始公开数据（figshare 三份 XLSX 已校验）
├── schemas/                 15 个 JSON Schema
├── docs/                    64 份文档，含新增 R03-local-research.md
├── blueprints/              ecolab-system、scientific-evidence-and-data
├── review-baseline/         升级前基线日志（Node / Python / 数据审计 / 版本）
├── _diff/source-full.diff   升级的完整差异（156 660 行）
├── _diff/source.diff        差异统计
├── index.html               已加入本地研究入口
├── package.json             版本 6.2.1，engines.node >= 20.19.0
└── README*.md               原项目文档（中/英/日）
```

## 运行

```bash
# Node 侧（无第三方运行时依赖，Node 仅用于构建与测试）
node --version          # 需 >= 20.19.0，实测 v22.23.4
npm test                # 988 项：987 通过 / 1 失败（已知回归，见产物包 ACCEPTANCE.md §9）
npm run build:web       # 产出 dist/web

# Python 侧
python3 -m venv .venv
.venv/bin/python -m pip install -r validation/requirements.txt pandas matplotlib
.venv/bin/python -m pytest validation/tests -q          # 208 项（183 + 25 项 R06 测试）
.venv/bin/python validation/run_validation.py all --out review-final/science
```

## 本地两阶段研究界面

```bash
.venv/bin/python -m pip install -r validation/requirements.txt
npm run build:web
.venv/bin/python -m validation.local_research_server --port 4173
# 浏览器打开 http://127.0.0.1:4173/ ，点击"两阶段 Regoes 研究"
```

服务只绑定 127.0.0.1；请求体上限 512 KiB；CSV 1–2000 行；校验 Origin，跨源 403；一次一组分析。

## 本包不含

`.venv/`（502 MB）、`node_modules/`、`dist/`（构建产物，`npm run build:web` 可重建）、`.DS_Store`。
原始项目 ZIP 与未改动的原始目录副本在产物包中，便于回滚比对。

## 已核验的事实

| 项 | 值 |
| --- | --- |
| 版本 | 6.2.1（`npm run check:version` 通过） |
| 5 个修改文件 SHA-256 | 与手册目标哈希 5/5 一致 |
| 10 个新增文件 SHA-256 | 与手册目标哈希 10/10 一致（另有 9 个后续步骤文件同样一致） |
| 本包内文件数 | 2 508 + 2 个差异文件 |
| 可复现构建 | 179 个文件逐字节一致 |
