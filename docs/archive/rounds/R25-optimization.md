# R25：CI 工作流与供应链加固（actions SHA 固定、permissions 最小化、timeout、concurrency、persist-credentials）

日期：2026-12-25（JST）　·　应用版本保持 `6.2.1`　·　验证程序保持 `1.8.0`（本轮不改版本号）
输入：`origin/r22-script-perf` @ `3b208c97d06503bae4cc2839cbf4ed5286b58512`（含 R13、R10、R19、R22 等堆叠改动；R25 原基于 `cbd94d2`，按 Captain 指示 rebase 到该分支）、`.github/workflows/` 下 5 个 workflow、7 个第三方 action 的官方 `action.yml` 与 README。
范围：`.github/workflows/coverage.yml`、`.github/workflows/deploy-pages.yml`、`.github/workflows/python-reproduce.yml`、`.github/workflows/real-dataset.yml`、`.github/workflows/validate-python.yml` 的供应链与权限加固；不改触发条件、不改验证内容、不改科学数值。
约束：应用版本保持 `6.2.1`；`src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、`scripts/`、`package.json` 零改动；不改既有测试阈值/断言；不引入新功能；不 push 到他人分支。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 第三方 actions 固定 | 5 个 workflow 共 **19 处** `uses:`、**7 个**不同 action，全部从浮动主版本标签改为完整 40 位 commit SHA，并保留 `# vX` 版本注释；7 个标签均为轻量标签，直接指向 commit，已用 `git ls-remote`、GitHub API 与 `raw.githubusercontent.com/<sha>/action.yml` 三重核对。 |
| permissions 最小化 | `deploy-pages.yml` 原 workflow 级 `contents: read`、`pages: write`、`id-token: write` 同时授予 `build` 与 `deploy` 两个 job；现改为顶层 `permissions: {}`，`build` 仅 `contents: read` 与 `pages: read`（`configure-pages` 读取 Pages 站点需要），`deploy` 仅 `pages: write` 与 `id-token: write`（`deploy-pages` 官方最低要求）。其余 4 个 workflow 原已为 workflow 级 `contents: read`，保持不变。 |
| timeout-minutes | 在 `r22-script-perf` 基线上，7 个 job 中已有 6 个有超时（`coverage` 45、`experiment` 45、`deploy build` 30、`deploy deploy` 10、`python-reproduce` 20、`real-dataset` 40），仅 `validate-python` 缺失；R25 补齐 `validate-python` 为 40，并把 `deploy deploy` 由 10 提高到 15；最终 7/7 job 均有显式超时：`coverage` 45、`experiment` 45、`deploy build` 30、`deploy deploy` 15、`python-reproduce` 20、`real-dataset` 40、`validate-python` 40。 |
| concurrency 组 | 原来仅 `deploy-pages.yml` 有 `concurrency: pages`；现 5 个 workflow 均有 workflow 级 concurrency 组：`coverage-${{ github.ref }}`、`python-reproduce-${{ github.ref }}`、`validate-python-${{ github.ref }}` 在 PR 上 `cancel-in-progress: true`、在 main 与 `workflow_dispatch` 上 `false`；`real-dataset-${{ github.ref }}` 与 `pages` 保持 `cancel-in-progress: false`。 |
| checkout 凭据 | 5 个 workflow 共 **6 个** `actions/checkout` 步骤全部增加 `with: persist-credentials: false`；已核实后续步骤无 `git push`、`gh`、私有仓库拉取或需要认证的 git 操作。 |
| 语义不变 | 相对 `r22-script-perf` 基线，R25 只增加 SHA 替换、`persist-credentials: false`、`timeout-minutes`、`concurrency` 与 `deploy-pages` 的 job 级 `permissions`；`on:` 触发条件、`paths` 过滤、矩阵、`env`、`run` 脚本、`if` 条件、`continue-on-error`、`shell`、上传路径、artifact 名称、`environment`、`needs`、Node 20.19.0 与 Python 版本声明均保留基线内容。基线已有的 R13/R22 改动（`npm -v`、`coverage-gate.log`、可复现构建校验与 provenance 上传、`ubuntu-24.04`、Python `3.12.7`、`validation/requirements-lock.txt` 安装）全部保留。 |
| 验证 | 5 个 YAML 均通过 PyYAML 6.0.1 解析；19/19 `uses:` 固定；相对 `r22-script-perf` 的语义核对通过；rebase 后 `pytest validation -q` **351 passed**（74.27 秒，load≈2.87）；按 Captain 指示 rebase 后不跑 `npm test` 与 `audit:release`（由 CI 执行）。rebase 前在 `cbd94d2` 基线上 `check:version`、`build:core`、`build:web`、`audit:release` 均通过（scientific SHA-256 `0d246a8d…` 不变；Markdown 91；Core 7.32 MiB / Web 7.89 MiB）。 |
| 红线 | `git diff --name-only origin/r22-script-perf` 仅 `.github/workflows/` 下 5 个文件与新增 `docs/archive/rounds/R25-optimization.md`；R25 未改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、`scripts/`、`package.json` 与既有测试（`r22-script-perf` 基线自带改动不计入 R25）；未 push。 |
| 未落地（记录） | `validate-python.yml` 的 `pip install --upgrade pip` 与 `validation/requirements.txt` 未启用 `--require-hashes`、`validate-python.yml` 的 `python-version: "3.12"` 浮动补丁版本、`validate-python.yml` 的 `pull_request.paths` 未包含 workflow 文件本身、4 个 workflow 仍用 `ubuntu-latest`、GitHub 工作流依赖锁文件（`actions.lock`）方案、Dependabot/定期 SHA 更新；均因会改变运行环境或触发条件，本轮只记录不修改。详见 §十二。 |

---

## 二、A 第三方 actions 固定到 commit SHA

### A1 固定清单（2026-12-25 核实）

| Action | 原引用 | 固定 commit SHA | 对应补丁版本 | 使用位置 |
| --- | --- | --- | --- | --- |
| `actions/checkout` | `@v7` | `3d3c42e5aac5ba805825da76410c181273ba90b1` | v7.0.1 | `coverage.yml`（2 处）、`deploy-pages.yml`、`python-reproduce.yml`、`real-dataset.yml`、`validate-python.yml` |
| `actions/setup-node` | `@v7` | `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` | v7.2.0 | `coverage.yml`（2 处）、`deploy-pages.yml`、`real-dataset.yml` |
| `actions/upload-artifact` | `@v7` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | v7.0.2 | `coverage.yml`（2 处）、`deploy-pages.yml`（release provenance）、`real-dataset.yml` |
| `actions/configure-pages` | `@v6` | `45bfe0192ca1faeb007ade9deae92b16b8254a0d` | v6.0.0 | `deploy-pages.yml` |
| `actions/upload-pages-artifact` | `@v5` | `184611a949513b20f61dfa428290541c8711cfdf` | v5.0.1 | `deploy-pages.yml` |
| `actions/deploy-pages` | `@v5` | `368f82528645a54fb793d4d04e342629a3f51346` | v5.0.1 | `deploy-pages.yml` |
| `actions/setup-python` | `@v7` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | v7.1.0 | `python-reproduce.yml`、`validate-python.yml` |

### A2 核实方法

- `git ls-remote https://github.com/<owner>/<repo> refs/tags/<tag> refs/tags/<tag>^{}`：7 个标签均只返回一行，无 `^{}` 解引用行，说明均为轻量标签，直接指向 commit。
- GitHub API `repos/<owner>/<repo>/git/ref/tags/<tag>`：`object.type=commit`，`object.sha` 与上表一致；主版本标签与对应补丁标签（如 `v7` 与 `v7.0.1`）当前指向同一 commit（2026-12-25 由线D与复核D核实；未认证 API 额度受限时以 `git ls-remote` 与 `raw action.yml` 为准）。
- `raw.githubusercontent.com/<owner>/<repo>/<sha>/action.yml`：7 个 SHA 均返回 HTTP 200，确认 commit 存在且 `action.yml` 可读；同时核对输入名与默认值（`checkout` 的 `persist-credentials` 默认 `true`、`setup-node` 的 `node-version`、`upload-artifact` 的 `name`/`path`/`if-no-files-found`、`configure-pages` 的 `token`/`enablement`、`upload-pages-artifact` 的 `path`、`deploy-pages` 的 `artifact_name`、`setup-python` 的 `python-version`）。
- 7 个 action 的发布流程会移动主版本标签（如 `git tag -f` 或 `actions/publish-action`），因此固定到 SHA 才能锁定实际运行代码；复核D指出 `actions/checkout` 的 `update-main-version.yml` 选项列表只列 v5 至 v2、未列 v7，v7 的移动机制待查，但主版本标签可变这一结论仍成立。`uses: owner/repo@<40位SHA> # vX` 是 GitHub Actions 合法语法，官方 `upload-pages-artifact@v5` 的 `action.yml` 自身即使用该写法。
- 线D与复核D于 2026-12-25 查询 GitHub Advisory Database、7 个仓库的 security-advisories 与 OSV，未发现这 7 个 action 的已知安全公告（未穷尽第三方安全扫描器）。

### A3 示例

```yaml
      - name: Check out repository
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
        with:
          persist-credentials: false
```

---

## 三、B permissions 最小化

### B1 `deploy-pages.yml`

改动前（workflow 级，两个 job 共享）：

```yaml
permissions:
  contents: read
  pages: write
  id-token: write
```

改动后（顶层默认禁用，按 job 授予）：

```yaml
permissions: {}

jobs:
  build:
    permissions:
      contents: read
      pages: read
    # ...
  deploy:
    permissions:
      pages: write
      id-token: write
    # ...
```

依据：

- `build` job 需要 `contents: read` 供 `actions/checkout` 拉取代码；`actions/configure-pages@v6` 的 `src/api-client.js` 调用 `octokit.rest.repos.getPages`（`GET /repos/{owner}/{repo}/pages`），REST 文档要求 Pages 读权限（公开仓库可匿名读取，但显式授予 `pages: read` 最稳妥，且仓库转为私有或 Pages 设置变化时仍可用；2026-12-25 由线D与复核D核实）。`build` job 不再持有 `pages: write` 与 `id-token: write`。
- `deploy` job 仅执行 `actions/deploy-pages@v5`；其 README 明确要求执行部署的 job 至少具备 `pages: write` 与 `id-token: write`。`deploy-pages` 通过 `ACTIONS_RUNTIME_TOKEN` 获取 artifact 元数据，不需要 `actions: read`，也不需要 `contents: read`。
- `actions/upload-pages-artifact@v5` 是 composite action，内部调用 `actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a # v7.0.1`，使用 Actions 运行时令牌上传 artifact，不需要额外 `GITHUB_TOKEN` 权限；`deploy-pages.yml` 中 R22 新增的 `release-provenance` 上传步骤使用 `actions/upload-artifact@v7`，同样使用运行时令牌。

### B2 其余 4 个 workflow

`coverage.yml`、`python-reproduce.yml`、`real-dataset.yml`、`validate-python.yml` 原已为 workflow 级 `permissions: contents: read`，未指定权限默认为 `none`，已是最小权限；`actions/upload-artifact` 使用运行时令牌，不需要 `actions: write`。本轮保持不变。

---

## 四、C timeout-minutes 与 concurrency

### C1 timeout-minutes

| Workflow | Job | `r22-script-perf` 基线 | 改动后 | 依据 |
| --- | --- | --- | --- | --- |
| `coverage.yml` | `coverage` | 45 | **45**（保持） | R22 基线设置；`docs/coverage-report.md` 记录并发 2 下最近 10 次 job 墙钟 9m47s 至 14m49s，更早一次 experiment 运行 15m02s；45 分钟约 3 倍余量 |
| `coverage.yml` | `experiment` | 45 | **45**（保持） | 同一套件、同一并发网格；历史一次 experiment 运行 15m02s |
| `deploy-pages.yml` | `build` | 30 | **30**（保持） | R22 基线设置；`npm run build:public` 串联 `check:public`（含 `test:release` 6 个测试文件，其中 `release.test.js` 较慢：R08 记录 460.4 秒、R26 立项记录 574.0 秒且单项 505.8 秒）、构建、`check:reproducible` 与 `audit:release`；30 分钟留足余量 |
| `deploy-pages.yml` | `deploy` | 10 | **15**（R25 提高） | 仅 `deploy-pages` 一步；action 自身 `timeout` 默认 600000 毫秒（10 分钟），job 15 分钟留出排队与收尾余量 |
| `python-reproduce.yml` | `reproduce` | 20 | **20**（保持） | R22 基线设置；R22 新增 `validation/requirements-lock.txt` 安装、`pip check`、`check_requirements_lock.py --check-installed` 与 `pip freeze`，20 分钟留足余量 |
| `real-dataset.yml` | `real-dataset` | 40 | **40**（保持） | `docs/maintenance.md` 记录两次 CI 墙钟 11m23s 与 11m58s，40 分钟约 3 倍余量 |
| `validate-python.yml` | `pytest` | 无（默认 360 分钟） | **40**（R25 新增） | 独立复核子代理核实近 15 次 CI 运行中 pytest job 实测最长 28m02s（run `51767201786`，2026-12-25），另有 27m50s、27m35s、27m26s、26m06s；40 分钟留约 40% 余量。本地 `pytest validation -q` 351 项在 rebase 后实测 74.27 秒（load≈2.87）；R26 立项记录 261 项高负载 718.13 秒（R13 前基线）；CI 使用缩减环境变量 |

说明：`docs/maintenance.md` 第 74、127 行仍写有“没有超时门”或“no timeout gate”的旧表述；R22 已为 6 个 job 设置超时，R25 补齐 `validate-python` 并提高 `deploy deploy` 后该表述已过时，留待后续文档同步（本轮不改共享文档，避免与并行轮次冲突）。

### C2 concurrency

| Workflow | `r22-script-perf` 基线 | 改动后 |
| --- | --- | --- |
| `coverage.yml` | 无 | `group: coverage-${{ github.ref }}`；`cancel-in-progress: ${{ github.event_name == 'pull_request' }}` |
| `deploy-pages.yml` | `group: pages`；`cancel-in-progress: false` | 保持 |
| `python-reproduce.yml` | 无 | `group: python-reproduce-${{ github.ref }}`；`cancel-in-progress: ${{ github.event_name == 'pull_request' }}` |
| `real-dataset.yml` | 无 | `group: real-dataset-${{ github.ref }}`；`cancel-in-progress: false` |
| `validate-python.yml` | 无 | `group: validate-python-${{ github.ref }}`；`cancel-in-progress: ${{ github.event_name == 'pull_request' }}` |

语义说明：

- PR 上同一 PR 的新推送取消旧运行，避免重复占用 runner；main 推送、`workflow_dispatch` 与 `schedule` 不取消正在进行的运行，保留完整验证与测量数据。
- `coverage.yml` 的 `coverage` 与 `experiment` 两个 job 由 `if: ${{ !inputs.experiment }}` 与 `if: ${{ inputs.experiment }}` 互斥；workflow 级 concurrency 作用于整个 workflow run，同一 run 内的矩阵 job 不受影响。
- `real-dataset.yml` 的周任务与手动触发不会互相取消，只串行排队。

---

## 五、D checkout 凭据持久化

6 个 `actions/checkout` 步骤（`coverage.yml` 2 处、`deploy-pages.yml` 1 处、`python-reproduce.yml` 1 处、`real-dataset.yml` 1 处、`validate-python.yml` 1 处）均增加：

```yaml
        with:
          persist-credentials: false
```

依据：`actions/checkout@v7` 的 `action.yml` 中 `persist-credentials` 默认 `true`，会把令牌持久化供后续 git 命令使用。已核实 5 个 workflow 后续步骤没有 `git push`、`gh`、私有仓库拉取或需要认证的 git 操作：`real-dataset.yml` 的 `git ls-files data/raw` 只读本地索引；`npm run data:acquire:figshare` 使用 Node `fetch` 下载并校验字节数、MD5、SHA-256；`validation/run_validation.py` 只调用本地 `git rev-parse --short HEAD`；`package.json` 无第三方依赖，`npm run` 不需要先安装依赖。

---

## 六、语义不变与红线核对

- **基线保留**：`r22-script-perf` 已有的 R13/R22 改动全部保留，包括 `coverage.yml` 的 `npm -v`、`coverage-gate.log` 保存与 `timeout-minutes: 45`；`deploy-pages.yml` 的 `timeout-minutes: 30`、`check:reproducible` 步骤、`release-provenance` 上传与 `timeout-minutes: 10`（R25 提高到 15）；`python-reproduce.yml` 的 `ubuntu-24.04`、`timeout-minutes: 20`、Python `3.12.7`、`validation/requirements-lock.txt` 安装、`pip check`、`check_requirements_lock.py --check-installed` 与 `pip freeze`；`real-dataset.yml` 的 `npm -v`。
- **触发条件不变**：`coverage.yml`（push main、pull_request、workflow_dispatch 及 `experiment`/`concurrency` 输入）、`deploy-pages.yml`（push main、workflow_dispatch）、`python-reproduce.yml`（push main 与 pull_request 的 paths、workflow_dispatch）、`real-dataset.yml`（schedule `17 3 * * 1`、workflow_dispatch）、`validate-python.yml`（push main 与 pull_request 的 paths、workflow_dispatch）均未改动。
- **验证内容不变**：所有 `run` 脚本、`env`、矩阵、`if`、`continue-on-error`、`shell`、上传路径、artifact 名称、`environment`、`needs`、Node 20.19.0 与 Python 版本声明均未改动。
- **红线目录零改动**：`git diff --name-only origin/r22-script-perf` 仅 `.github/workflows/` 下 5 个文件与新增 `docs/archive/rounds/R25-optimization.md`；R25 未改 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、`validation/`、`scripts/`、`package.json` 与既有测试。
- **版本契约不变**：应用版本 `6.2.1`、分析 `2.2.0`、核心 `2.0.0`、模型 `1.0.0`、验证程序 `1.8.0` 均未改动。
- **共享文档未改**：`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`docs/maintenance.md` 未改，留待 R12/后续文档轮统一同步。

---

## 七、测试与验收

| 验证 | 结果 |
| --- | --- |
| YAML 解析（`/opt/anaconda3/bin/python3.12`，PyYAML 6.0.1） | 5 个 workflow 全部解析通过；`on` 键在 PyYAML 中解析为布尔 `True`，属 YAML 1.1 正常行为 |
| `uses:` 固定检查 | 19/19 处均为 `owner/repo@<40位十六进制SHA> # vX`，0 处浮动标签 |
| 语义 diff 核对（`~/.capy/work/r25/verify_semantics.py`，对比 `origin/r22-script-perf`） | **通过**：`on`、`jobs` 结构、`run` 脚本、`env`、矩阵、`if`、上传路径、`environment`、`needs` 与基线一致；仅新增 SHA 替换、`persist-credentials: false`、`concurrency`、`validate-python` 的 `timeout-minutes: 40`、`deploy deploy` 的 10 → 15 与 `deploy-pages` 的 job 级 `permissions` |
| rebase 后 `pytest validation -q`（Python 3.12.7） | **351 passed**，74.27 秒（load≈2.87；锁内 74.6 秒，rc=0） |
| rebase 前 `npm run check:version`（Node 20.19.0，`cbd94d2` 基线） | 通过：应用 6.2.1 / 分析 2.2.0 / 核心 2.0.0 / 模型 1.0.0 |
| rebase 前 `npm run build:core`、`npm run build:web`（Node 20.19.0，`cbd94d2` 基线） | 通过：Core 6.2.1 与 Browser application 构建成功（实测各约 1 秒） |
| rebase 前 `npm run audit:release`（Node 20.19.0，`cbd94d2` 基线） | **通过**：`Release audit passed for application 6.2.1.`；`scientific SHA-256=0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37` 不变；`Markdown files checked: 91.`；Core 7.32 MiB / Web 7.89 MiB；两次实测耗时约 62.6 秒与 56.6 秒 |
| rebase 后 `npm test`、`npm run audit:release` | 按 Captain 指示不跑（由 CI 执行）；未把未运行的验证写成已完成 |
| 独立复核 | 4 条只读线（子代理 1 至 4）与 4 个独立复核（子代理 5 至 8）逐条核实；实现 diff 由子代理 9 复核，文档与红线由子代理 10 复核，最终综合由子代理 11 完成；记录保存在 `~/.capy/work/r25/drafts/` 与 `~/.capy/work/r25/reviews/`。复核发现 `validate-python` 原定 30 分钟偏紧（实测最长 28m02s），已提高到 40 分钟并复跑语义检查 |
| rebase 冲突处理 | `coverage.yml`、`deploy-pages.yml`、`python-reproduce.yml` 冲突按“保留 `r22-script-perf` 基线改动 + 应用 R25 加固”解决；`real-dataset.yml`、`validate-python.yml` 自动合并；冲突解决后复跑 YAML 解析、固定检查与语义核对 |

---

## 八、前后基准对比

| 指标 | 改动前（`r22-script-perf` @ `3b208c9`） | 改动后（`r25-ci-hardening`） |
| --- | --- | --- |
| 第三方 action 引用 | 19 处全部浮动主版本标签（7 个不同 action） | **19/19 固定到 40 位 commit SHA**，保留 `# vX` 注释 |
| 有 `timeout-minutes` 的 job | 6/7（仅 `validate-python` 缺失；`deploy deploy` 10） | **7/7**（`validate-python` 40；`deploy deploy` 15） |
| 有 `concurrency` 的 workflow | 1/5（仅 `deploy-pages`） | **5/5** |
| `persist-credentials: false` 的 checkout | 0/6 | **6/6** |
| `deploy-pages.yml` 顶层 permissions | `contents: read`、`pages: write`、`id-token: write`（两个 job 共享） | **`permissions: {}`**；`build` 仅 `contents: read` + `pages: read`；`deploy` 仅 `pages: write` + `id-token: write` |
| 其余 4 个 workflow permissions | workflow 级 `contents: read` | 保持 `contents: read` |
| YAML 合法 | 5/5 | **5/5** |
| `pytest validation -q` | 基线 351 passed（R13 记录） | **351 passed**（74.27 秒，load≈2.87） |
| `check:version` / `audit:release` | 基线通过（R13 记录） | rebase 前在 `cbd94d2` 上通过；rebase 后按 Captain 指示未跑（CI 执行） |
| 改动文件 | — | `.github/workflows/` 5 个文件 + `docs/archive/rounds/R25-optimization.md` |

---

## 九、复现命令

```bash
# 环境
# Node 20.19.0：~/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（PyYAML 6.0.1）

# YAML 解析与固定检查
/opt/anaconda3/bin/python3.12 - <<'PY'
import yaml, pathlib, re
for p in sorted(pathlib.Path('.github/workflows').glob('*.yml')):
    d = yaml.safe_load(p.read_text())
    print(p.name, 'OK', list(d['jobs']))
    for m in re.finditer(r'uses:\s*(\S+)(.*)', p.read_text()):
        assert re.match(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$', m.group(1))
        assert re.match(r'^# v\d+$', m.group(2).strip())
PY

# 语义核对（对比 r22-script-perf 基线）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r25/verify_semantics.py

# rebase 后验证（Captain 指定只跑 pytest）
/opt/anaconda3/bin/python3.12 ~/.capy/work/r25/run_with_lock.py \
  /opt/anaconda3/bin/python3.12 -m pytest validation -q

# rebase 前在 cbd94d2 上跑过的版本与发布审计
export PATH="$HOME/.capy/work/r18/node20/node-v20.19.0-darwin-arm64/bin:$PATH"
npm run check:version
npm run build:core
npm run build:web
npm run audit:release

# 语义 diff
git diff origin/r22-script-perf -- .github/workflows/
git diff --name-only origin/r22-script-perf
```

---

## 十、交付物

- 源码树：`/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r25`（分支 `r25-ci-hardening`，基于 `origin/r22-script-perf` @ `3b208c9`，本地提交 `904f862`、`9f65179` 与文档修订提交（提交哈希见 `00-账本/R25-结果.md`），未 push）。
- Workflow 改动：`.github/workflows/coverage.yml`、`.github/workflows/deploy-pages.yml`、`.github/workflows/python-reproduce.yml`、`.github/workflows/real-dataset.yml`、`.github/workflows/validate-python.yml`。
- 文档：`docs/archive/rounds/R25-optimization.md`（本文件）。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R25-立项.md`、`R25-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MAP44FHEMMT58V8N1DVTK1YC.md`。
- 调研与复核记录：`~/.capy/work/r25/`（`draft/`、`drafts/lineA.json` 至 `lineD.json`、`reviews/reviewA.json` 至 `reviewD.json`、`reviews/review-impl.json`、`reviews/review-docs.json`、`transform.py`、`transform2.py`、`verify_semantics.py`、`run_with_lock.py` 等）。

---

## 十一、与既有报告的矛盾与更正汇总

- `docs/maintenance.md` 第 74、127 行仍写“没有超时门”或“no timeout gate”；R22 已为 6 个 job 设置超时，R25 补齐 `validate-python` 并提高 `deploy deploy` 后该表述已过时，留待 R12/后续文档轮同步。
- `docs/INDEX.md` 当前顶层文档计数为 80（含索引），新增 `docs/archive/rounds/R25-optimization.md` 后应为 81；本轮不改共享文档，留待后续同步。
- `00-账本/R25-立项.md` 初稿中 `coverage.yml` 的 `setup-node` 行号写作 126（实际 125）、`deploy-pages.yml` 的 `setup-node` 行号写作 27（实际 26），已在立项台账中更正。
- 独立复核发现 `validate-python.yml` 原定 `timeout-minutes: 30` 相对实测最长 28m02s 偏紧，已提高到 40 分钟；rebase 后保持 40。
- 独立复核指出 `release.test.js` 的“355 秒”无本地记录依据，已改为 R08 记录的 460.4 秒与 R26 立项记录的 574.0 秒（单项 505.8 秒）。
- 计划变更：R25 原基于 `cbd94d2` 完成并提交 `0681b88` + `65664b8`；按 Captain 指示改为独立栈 B，rebase 到 `origin/r22-script-perf` @ `3b208c9`，冲突解决保留 R22 的 `timeout-minutes`、`ubuntu-24.04`、Python `3.12.7`、`requirements-lock.txt`、可复现构建与 provenance 上传，并叠加 R25 加固；rebase 后提交为 `904f862` + `9f65179` + 文档修订提交。

---

## 十二、未落地与后续建议（记录，不在本轮修改）

1. **`validate-python.yml` 依赖安装未固定哈希**：`python -m pip install --upgrade pip` 每次拉取最新 pip；`python -m pip install -r validation/requirements.txt` 使用版本范围（`numpy>=1.24,<3`、`scipy>=1.10,<2`、`pandas>=2.0,<4`、`pytest>=7.4,<9`）且未启用 `--require-hashes`。`python-reproduce.yml` 已由 R13/R22 改为安装 `validation/requirements-lock.txt`（精确版本，无哈希）并运行 `pip check` 与 `check_requirements_lock.py --check-installed`；`validate-python.yml` 因 R13 记录的跨平台数值差异回退为 `ubuntu-latest` + Python `"3.12"` + `validation/requirements.txt`。固定 pip 版本、生成带哈希的锁文件或切换 `validate-python.yml` 到 lock 会改变 CI 运行环境，需单独决策与验证。
2. **Python 补丁版本浮动**：`validate-python.yml` 的 `python-version: "3.12"` 会解析到最新 3.12 补丁版本，与 `validation/requirements-lock.txt` 记录的 3.12.7 基线不完全一致；`python-reproduce.yml` 已固定 `3.12.7`。R13 记录 `ubuntu-24.04` + Python `3.12.7` 下 `pytest` 有 4 项跨平台数值差异失败，因此 `validate-python.yml` 的固定需单独验证。
3. **`validate-python.yml` 的 `pull_request.paths` 未包含 workflow 文件本身**：`push.paths` 包含 `.github/workflows/validate-python.yml`，`pull_request.paths` 未包含；仅修改该 workflow 的 PR 不会触发本工作流。补齐会改变 PR 触发范围，按“不改变触发条件”约束本轮保持现状。
4. **`ubuntu-latest` 浮动镜像**：`coverage.yml`、`deploy-pages.yml`、`real-dataset.yml`、`validate-python.yml` 仍使用 `ubuntu-latest`；`python-reproduce.yml` 已由 R13/R22 固定为 `ubuntu-24.04`。固定其余 workflow 会改变运行环境语义，本轮保持现状。
5. **GitHub 工作流依赖锁文件**：GitHub 文档现已推荐 `.github/workflows/actions.lock`（`gh actions-lock` 生成）作为比 SHA 固定更强的保护；采用它会新增锁文件与工具依赖，本轮未采用，保留为后续选项。
6. **Dependabot 或定期更新**：固定 SHA 后不会自动跟进安全补丁；建议后续增加 Dependabot 或定期用 `git ls-remote` 核对并更新 SHA。
7. **文档同步**：`docs/maintenance.md` 第 74、127 行旧表述、`docs/INDEX.md` 文档计数（80 至 81）、`docs/changelog.md` 与 `SOURCE-README.md` 的 R25 条目留待 R12/后续文档轮统一同步。
8. **仓库设置**：建议确认 `github-pages` environment 的保护规则与分支限制，以配合 `deploy-pages.yml` 的 `workflow_dispatch` 触发方式。
