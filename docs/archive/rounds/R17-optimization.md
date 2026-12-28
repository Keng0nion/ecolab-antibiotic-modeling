# R17：Python 引擎热路径性能优化（默认输出逐字节不变）

日期：2026-12-25（JST）　·　验证程序 `1.9.0`（R14 已升；R15/R16/R17 保持 1.9.0）　·　应用版本保持 `6.2.2`
输入：原始基线 main @ `cbd94d2fa6e79ee390355b51a6a2bb98f2428102`（R09 已合并）；堆叠基线 `origin/main` @ `9e06002`（R21 6.2.2 已合并；含 R10–R16、R15 `f266304` 测试容差放宽与已合并轮次 R18/R20/R21/R22/R23/R24/R25/R26/R27/R28/R29/R30/R31/R32/R33）；R10 只读调研 B（`~/.capy/work/r10/B/B.md`）与 R17 子代理调研（`~/.capy/work/r17/`）。
范围：`validation/models/two_stage_regoes.py`、`validation/models/profile.py`、`validation/models/observation.py` 的热路径微优化；新增测试与文档；不改 JS 应用/科学核心，不改默认路径输出，不改论文数值。
约束：应用版本保持 `6.2.2`；`src/`、`index.html`、`schemas/`、`data/`、`paper/`、Foerster 数据集 v1 零改动；默认路径输出逐字节不变；不修改既有测试阈值/断言；不引入新方法/新功能。

---

## 一、结论摘要

| 项 | 结论 |
| --- | --- |
| 优化范围 | 全部为“不改变优化路径、起点、容差、迭代次数”的热路径微优化：共享 `predict`/`model_jac` 同 z 中间量（C1）、`_algebraic_starts` 提升不变量（C2）、预分配 Jacobian 与按浓度向量选择 `plain`/`split`/`errstate` 路径（C3）、`_Profile` 已解列表与 `_analyze_groups` 网格复用、诊断复用最优点 `predict`/`J`/`Ainv`（C4）、REML 共享 terms 缓存、`profile.py` 的 `_optimize_free` packed 预计算与 `profile_od_layer` 固定观测预计算；与 R10/R15/R16 的 `_fit_weights` 权重归一化、`_fit_success`、`_Profile` 重试、`_heterogeneity` 有限性守卫、Tobit 稳健 SE/守卫、边界单侧区间与 profile 形状分类，以及 R21/6.2.2 与 R28 清理并存。 |
| 数值逐字节不变 | r02 五方法与 Foerster `19_3_2015_WT_CX.txt` 五方法的完整 `analyze()` 结果 canonical JSON SHA-256 与关键字段指纹全部 `exact=True`（原始 main 基线）；堆叠 rebase 到 R15 后 CLI 五方法 JSON 与原始基线 `cmp` 仍全部 IDENTICAL，R17 测试 20 项（含 pinned 完整 JSON SHA）全部通过；`profile.py` 的 `fit_latent_growth`/`profile_latent_model` 完整 JSON SHA-256 不变。 |
| 调用规模不变 | 五方法 `least_squares` 调用次数与总 nfev、`minimize_scalar` 调用次数与 nfev 与基线完全相同（r02：OLS 301/2030、WLS 287/2128、fixed 291/1991、adaptive 313/2164、adaptive-eb 289/1995；Foerster CX：OLS 298/2235、WLS 285/2255、fixed 290/2236、adaptive 291/2180、adaptive-eb 290/2193；`minimize_scalar` r02 1/21、1/13、1/15、1/27、1/15，Foerster CX 1/32、1/26、1/28、1/28、1/28）。 |
| 前后基准 | 见 §五；共享设备负载 136–145 下，CPU 中位加速 **1.032–1.180×**（r02 1.147–1.180×，Foerster CX 1.032–1.123×），墙钟 0.952–1.777×（噪声大）；逐字节一致、调用次数/nfev 不变是契约。 |
| 测试强度 | 新增 `validation/tests/test_r17_optimization.py` **20 项**（只新增，不改既有测试）；堆叠基线 main `9e06002` 后 Python 711（含 R28 新增 11 项）→ **731 passed**（rebase 后 `pytest validation -q` 302.17 s；`~/.capy/work/r17/logs/pytest-main-9e06002.log`）。 |
| 文档同步 | 新增本文档；`docs/INDEX.md` 加 R17 并重排编号（102 份顶层文档含索引，保留 R10–R16、R21/6.2.2 与 R22/R25/R26/R27/R28 等已合并轮次行）、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md` 同步；`validation/__init__.py` 保持 `1.9.0`（R14 已升；R15/R16/R17 保持 1.9.0）。 |
| 未落地（记录） | `_algebraic_starts` 符号修正（C9，改变默认起点/输出）、减少起点/REML/LOO/热启动端点（C10，改变结果）、`profile.py` 解析梯度（C11，改变优化路径）、并行化（C12，共享设备不适用）；R10/R15 已在堆叠基线中，R17 保留其改动并叠加 C1/C2/C3/C4/REML/profile.py/observation.py 优化。详见 §六。 |

---

## 二、背景与证据

### 2.1 调用规模与耗时结构（R10 只读调研 B）

- 干净 HEAD `1221907` 副本上，`analyze` 一次调用约 **287–313 次 `least_squares`、1991–2164 nfev**；`_restricted_fit` 210–212 次（网格 36 + 端点 174–176），端点受限拟合占全部受限拟合约 83%。
- 耗时结构（r02，轻量插桩）：端点求根 34.5–37.9%、profile 网格 25.8–27.5%、初始 26 起点 `_fit_full` 13.7–19.1%、REML 异质性 9.4–15.7%、留一诊断 4.1–5.2%、代数起点 2.1–2.4%、`stage_one` 1.0–1.6%。
- R10 调研结论：默认路径已较高效；C1（共享 `predict`/`model_jac` 同 z 中间量）、C2（`_algebraic_starts` 提升不变量）、C3（`predict`/`model_jac` 微优化）可保持默认输出逐字节不变；C9/C10/C11 会改变默认输出或优化路径，本轮不落地。
- R10 分支（`worktrees/r10`，`r10-optimization`）最初未合入 main；R17 最初基于 main @ `cbd94d2`（`validation/__init__.py` 为 `1.7.0`）独立实现，随后按 Captain 指示堆叠 rebase 到 `origin/r16-boundary`（含 R10–R16，验证程序 1.9.0），最终 rebase 到 `origin/main` @ `9e06002`（R21 6.2.2 已合并，含 R10–R16、R21、R28 等），保留 R10/R15/R16/R21/R28 对 `two_stage_regoes.py`/`profile.py` 的改动。

### 2.2 关键约束：数组内存布局

`least_squares` 的 `trf` 内部对 Jacobian 做 SVD/QR；受限拟合原实现返回 `(w[:, None] * model_jac(c, z))[:, mask]`，这是 `(n, 4)` 数组的**非连续列切片视图**（strides `(32, 8)`）。若改为返回紧凑的 `(n, 3)` 数组，数值相同但内存布局不同，LAPACK 路径会产生末位差异（实测 profile 网格 SSE 出现 1 ulp 差异）。因此受限拟合保持“先算 4 列、再列切片”的布局，只共享中间量与预分配 Jacobian。

---

## 三、实现内容

### 3.1 `validation/models/two_stage_regoes.py`

- **共享中间量（C1）**：新增 `_predict_terms(c, z, plan=None)` 返回六元组 `(a, b, k, x, q, 1 - q)`，`predict` 与 `model_jac` 复用同一组中间量；新增 `_ModelTermsCache` 以 `np.asarray(z, float).tobytes()` 为键缓存最近 z 的 terms；`_fit_fun_jac(c, y, w, cache=None)` 返回共享缓存的 `fun`/`jac` 闭包，供 `_fit_full`、`_restricted_fit`、`_restricted_fit_weights` 使用；若传入的 `cache` 绑定的 `c` 不是当前 `c`（对象身份不同），`_fit_fun_jac` 会新建缓存，避免跨浓度复用。`x = np.log(c / m)`、`q = expit(k * x - np.log(-b / a))`、`a * (1 - q) + b * q` 与各 Jacobian 列表达式保持原运算顺序。
- **按浓度向量选择路径（C3）**：`_ModelTermsCache` 根据 `c` 选择 `plain`（全部 `c > 1e-300`，无需 `np.errstate`）、`split`（非负有限且正浓度 `> 1e-300`，零浓度位置直接填 `-inf`，避免 `log(0)` 警告）或 `errstate`（其他输入，保持原 `np.errstate(divide='ignore')`）。公开 `predict`/`model_jac` 仍走 `plan=None` 的 `errstate` 路径，行为与警告不变。
- **预分配 Jacobian（C3）**：`_jac_from_terms(a, b, k, x, q, omq=None)` 对一维 `x` 用 `np.empty((np.size(x), 4))` 逐列赋值替代 `np.column_stack`，对非一维 `x` 保留 `np.column_stack` 回退以维持原行为；`ab = a - b` 只算一次；`vx` 仍用 `np.zeros_like(x)` 与 `np.multiply(..., where=np.isfinite(x))` 保持 `c = 0` 行为。
- **代数起点不变量提升（C2）**：`_algebraic_starts` 预计算 `log(m)`、`x = logc - log(m)`、`log(rho)`、`log(k)`、`a_lo/a_hi` 边界与 `k * x`，移出内层循环；候选 SSE 用与 `predict` 等价的算术内联计算（`a2, b2, k2, m2 = np.exp(z) * SIGN`、`x2 = np.log(c / m2)`、`q2 = expit(k2 * x2 - np.log(-b2 / a2))`、`a2 * (1 - q2) + b2 * q2`），并按 `m2.tobytes()` 缓存 `x2`；不修正 R10 记录的 `g = (1 - q) + rho * q` 符号约定。
- **profile 缓存与网格复用**：`_Profile` 维护 `solved` 列表（成功求解的 `(q, zfull)`），`eval` 不再每次扫描整个 `cache`；`_analyze_groups` 在 cycle 循环外计算一次 `lin_grids`，每个 cycle 计算一次 `grid_qs`，profile 网格构建复用同一列表。
- **诊断复用最优点中间量（C4）**：`_analyze_groups` 计算一次 `fitted = predict(c, r.x)` 与 `J = w[:, None] * model_jac(c, r.x)`，通过可选参数 `pred`/`jac`/`Ainv`/`cache` 传给 `_kkt_violation`、`_covariance`、`_robust_factors`、`_heterogeneity`，并向 `_diagnostics` 传 `jac`（R28 清理已去掉未使用的 `pred` 参数）；`_variance_trend(groups, fitted)` 只接收 `fitted`。各函数独立调用（不传可选参数）时行为不变。`_covariance` 仅在 `rank == 4` 且 `inv` 成功时缓存 `Ainv`，否则 `_robust_factors`/`_heterogeneity` 仍按原逻辑计算 `inv`/`pinv`。
- **REML 共享 terms 缓存**：`_heterogeneity` 创建 `_ModelTermsCache(c, store={})` 并传给 `neg_reml` 内的 `_fit_full`；REML 多次重拟合的起点 `z` 与盒中点 `(L + H) / 2` 重复出现，terms 只依赖 `c` 与 `z`，缓存命中不改变数值。
- **阈值复用**：`_profile_intervals(..., threshold=None)` 可选传入已算阈值；`_analyze_groups` 传入顶部已计算的 `finite_sample_threshold(n, 4)`，默认调用仍自行计算。

### 3.2 `validation/models/profile.py` 与 `validation/models/observation.py`

- `_optimize_free` 预计算 `fixed_index`、`free_indices` 与 `base` 向量，`packed(vector)` 用 `base.copy()` 与 `full[free_indices] = vector` 替代每次构造列表、`index` 查找与循环赋值；浮点值不变。
- `profile_od_layer` 抽出 `_profile_od_layer_core(x, y, mean_y, centered_y, minimum_scale_od)`；新增 `_profile_od_layer_prepared` 用于固定、已校验的 `observed_od`（前置条件：`observed_od` 为有限非负一维数组、`mean_y` 与 `centered_y` 由该数组预计算；跳过重复的 `y` 有限/非负检查，保留 `x` 的长度/范围/有限检查）。`fit_latent_growth` 与 `profile_latent_model` 在 `values` 合法且 `profile_od_layer` 仍为原始函数（未被 monkeypatch）时预计算 `mean_y` 与 `centered_y = values - mean_y`；`values` 非法或 `profile_od_layer` 被替换时回退到原 `profile_od_layer`，异常行为与 monkeypatch 兼容性不变；保留 R28 清理（移除未使用的 `latent_fraction` 导入）。

---

## 四、验证结果

### 4.1 测试与构建

- Python 3.12.7（`/opt/anaconda3/bin/python3.12`，numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）：rebase 到 `origin/main` @ `9e06002` 后 `pytest validation -q` → **731 passed**（main 基线 711（含 R28 新增 11 项）+ R17 新增 20；302.17 s；`~/.capy/work/r17/logs/pytest-main-9e06002.log`）；`pytest validation/tests/test_r17_optimization.py -q` → 20 passed（3.13 s；`~/.capy/work/r17/logs/test-r17-main-9e06002.log`）。numpy 2.5.5 venv（`tools/venv-np2`，numpy 2.5.5 / scipy 1.18.1 / pandas 3.1.2 / pytest 8.4.2）：`test_r17_optimization.py` → 18 passed + 2 skipped（pinned SHA 跳过；61.40 s；`~/.capy/work/r17/logs/test-r17-np2-main-9e06002.log`），全量 `pytest validation/tests -q` → 724 passed + 6 skipped + 1 个已知 macOS+numpy2.5.5 R15 失败（Captain 确认 Linux CI 通过、可忽略；其余失败 0；`~/.capy/work/r17/logs/pytest-np2-main-9e06002.log`）。历史 rebase 记录：`origin/r16-boundary` @ `f3e9db3` 后 714 passed（96.45 s）；@ `1cb7d18` 后 494 passed（75.88 s）；@ `9acc24e` 后 494 passed（77.03 s）；`origin/r15-tobit-se` 后 469 passed（74.06 s）；原始 main 基线（R09 后）261 passed；R17 在 main 上单独验证 281 passed（529.84 s，高负载）。
- Node 20.19.0（`tools/node-v20.19.0-darwin-arm64`）：原始 main 基线（R09 后）上 `npm test -- --test-concurrency=1` → **979 passed + 2 skipped**（0 fail / 0 cancelled；1322.7 s；低负载 load 约 8–12；`~/.capy/work/r17/logs/npm-test-final.log`）；标准并发 `npm test` 在共享设备 load 约 200 时 Stage 6 测试 600 s 超时（974 pass / 3 fail / 2 cancelled / 2 skipped，3 个 fail 均为该超时子测试的 `parentAlreadyFinished`），单独 `node --test scripts/tests/release.test.js` 在 load 28–85 下 27/27 通过（368.1 s；`~/.capy/work/r17/logs/release-test-2.log`）；`npm run check:version` 通过；`npm run build:core && npm run build:web && npm run audit:release` 通过（Markdown 91 文件；scientific SHA-256 `0d246a8d…` 不变；Core 7.32 MiB / Web 7.89 MiB；`~/.capy/work/r17/logs/build-audit.log`）。rebase 到 `origin/main` @ `9e06002` 后按 Captain 指示只复跑 `pytest validation -q`（731 passed）与 numpy2 venv 验证；Node 测试与 `audit:release` 由 CI 运行（R17 未改 JS）。
- 论文数值门禁：`python validation/paper_number_check.py --root <R07 证据包 inspection>` 通过（exit 0）。
- 红线核对：`git diff --name-only origin/main..HEAD` 仅 9 个 R17 文件（`SOURCE-README.md`、`docs/INDEX.md`、`docs/archive/rounds/R17-optimization.md`、`docs/changelog.md`、`validation/README.md`、`validation/models/observation.py`、`validation/models/profile.py`、`validation/models/two_stage_regoes.py`、`validation/tests/test_r17_optimization.py`），无 `src/`、`data/`、`paper/`、`index.html`、`schemas/`、Foerster v1 改动；既有测试文件零改动（仅新增 `validation/tests/test_r17_optimization.py`）；应用版本 6.2.2 不变；`validation/__init__.py` 保持 `1.9.0`。

### 4.2 默认输出逐字节不变

- CLI 五方法（OLS/WLS/fixed/adaptive/adaptive-eb）`r02_synthetic.csv` JSON 与改动前 `~/.capy/work/r17/baseline-cli/` `cmp` 全部 IDENTICAL（原始 main 基线与堆叠 rebase 后均核对；最终 rebase 到 `origin/main` @ `9e06002` 后输出在 `~/.capy/work/r17/after-cli-main-9e06002/`，五方法 `cmp` 全部 IDENTICAL）。
- `bench.py --compare`：r02 五方法与 Foerster CX 五方法的完整结果 canonical JSON SHA-256 与关键字段指纹全部 `exact=True`；`least_squares`/`minimize_scalar` 调用次数与 nfev 与基线完全相同。
- `profile.py`：`fit_latent_growth` 与 `profile_latent_model` 在 seed 424242 合成数据上的完整 JSON SHA-256 与基线相同（`fit_sha`、`prof_sha` 均相等）。
- 新增测试覆盖：`predict`/`model_jac` 对独立参考逐位（含 `c = 0`、边界、随机 z）、共享缓存与交错调用、`_fit_full`/`fit_two_stage`/`_restricted_fit`/`_restricted_fit_weights` 逐位、`_algebraic_starts`/`_full_starts` 逐位、`_optimize_free` packed 等价、`profile_od_layer`/`fit_latent_growth`/`profile_latent_model` 基线、r02 五方法关键字段与严格 JSON、调用次数/nfev 不变。

### 4.3 新增测试清单（20 项）

| # | 测试 | 覆盖点 |
| --- | --- | --- |
| 1 | `test_predict_matches_reference_bitwise` | `predict`/`predict_params` 对独立参考逐位（含 `c = 0`、边界、随机 z、输入不变） |
| 2 | `test_model_jac_matches_reference_bitwise` | `model_jac` 对独立参考逐位（含 `c = 0`、边界、随机 z、二维 `c` 回退） |
| 3 | `test_predict_model_jac_cache_and_interleaving_bitwise` | `predict`/`model_jac` 交错调用与原地修改输入不返回陈旧缓存 |
| 4 | `test_shared_terms_cache_and_fit_closures_match_direct_calls` | `_predict_terms` 六元组、`_jac_from_terms`（含 `omq=None`）、`_ModelTermsCache`、`_fit_fun_jac` 与直接调用逐位一致 |
| 5 | `test_fit_full_and_fit_two_stage_match_reference_bitwise` | `_fit_full`/`fit_two_stage` 对参考逐位，`least_squares` 调用 2 次/nfev 21 |
| 6 | `test_restricted_fit_and_weights_match_reference_bitwise` | `_restricted_fit`/`_restricted_fit_weights` 对参考逐位，调用 2 次/nfev 11 与 1 次/nfev 2 |
| 7 | `test_algebraic_starts_and_full_starts_bitwise_baseline` | `_algebraic_starts`/`_full_starts` 对参考逐位与 pinned 基线 |
| 8 | `test_optimize_free_packed_equivalence` | `_optimize_free` packed 等价、固定参数保持、起点顺序 |
| 9 | `test_profile_od_layer_baseline` | `profile_od_layer` 三种约束分支基线 |
| 10 | `test_fit_latent_growth_baseline` | `fit_latent_growth` 基线（seed 424242） |
| 11 | `test_profile_latent_model_baseline` | `profile_latent_model` 基线（seed 424242） |
| 12 | `test_analyze_r02_five_methods_matches_baseline` | r02 五方法关键字段、边界、权重、稳健/同时区间结构、一阶段诊断 |
| 13 | `test_analyze_r02_strict_json` | 五方法结果严格 JSON（无 NaN/Infinity） |
| 14 | `test_analyze_least_squares_call_counts_unchanged` | 五方法 `least_squares`/`minimize_scalar` 调用次数与 nfev 不变 |
| 15 | `test_stage_one_matches_reference_bitwise` | `stage_one` 对参考逐位（r02 与 m=3/4 合成轨迹） |
| 16 | `test_model_terms_cache_plans_store_limit_and_cross_c` | `plain`/`split`/`errstate` 三路径、store/limit、跨 `c` 不复用缓存 |
| 17 | `test_predict_model_jac_zero_concentration_no_warnings` | `c = 0` 时 `predict`/`model_jac`/缓存无 RuntimeWarning |
| 18 | `test_box_bounds_are_read_dynamically` | 修改 `ts.L`/`ts.H` 后 `_algebraic_starts`/`_full_starts`/`_fit_full` 读取当前边界 |
| 19 | `test_analyze_r02_full_json_sha_pinned` | pinned 环境（NumPy 1.26.4 / SciPy 1.13.1）r02 五方法完整 JSON SHA-256 |
| 20 | `test_profile_full_json_sha_pinned` | pinned 环境 `fit_latent_growth`/`profile_latent_model` 完整 JSON SHA-256 |

---

## 五、前后基准对比

同一设备、同一 Python 3.12.7（NumPy 1.26.4 / SciPy 1.13.1）；基线为 `~/.capy/work/r17/baseline-repo`（`git archive cbd94d2`），改动后为 worktree r17；`bench.py --runs 3` 先 warm-up 1 次再取 3 次中位；记录墙钟、CPU 时间、`least_squares`/`minimize_scalar` 调用次数与 nfev、完整 JSON SHA-256 与关键字段指纹。设备为共享 8GB MacBook Air，采集时 load 约 136–145，墙钟与 CPU 时间仅作参考；**逐字节一致、调用次数/nfev 不变是契约**。

| 夹具 | 方法 | 墙钟前 (s) | 墙钟后 (s) | 墙钟加速 | CPU 前 (s) | CPU 后 (s) | CPU 加速 | least_squares 调用/nfev | minimize_scalar 调用/nfev | exact |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| foerster | OLS | 1.2277 | 0.9268 | 1.325× | 0.5575 | 0.4964 | 1.123× | 298/2235 → 298/2235 | 1/32 → 1/32 | True |
| foerster | WLS | 1.2359 | 1.0086 | 1.225× | 0.5997 | 0.5476 | 1.095× | 285/2255 → 285/2255 | 1/26 → 1/26 | True |
| foerster | adaptive | 0.8679 | 0.9118 | 0.952× | 0.5290 | 0.5127 | 1.032× | 291/2180 → 291/2180 | 1/28 → 1/28 | True |
| foerster | adaptive-eb | 0.9289 | 0.8789 | 1.057× | 0.5485 | 0.5251 | 1.045× | 290/2193 → 290/2193 | 1/28 → 1/28 | True |
| foerster | fixed | 0.9924 | 0.9278 | 1.070× | 0.5795 | 0.5434 | 1.067× | 290/2236 → 290/2236 | 1/28 → 1/28 | True |
| r02 | OLS | 1.2859 | 0.7236 | 1.777× | 0.4981 | 0.4309 | 1.156× | 301/2030 → 301/2030 | 1/21 → 1/21 | True |
| r02 | WLS | 1.2206 | 0.8153 | 1.497× | 0.5326 | 0.4547 | 1.171× | 287/2128 → 287/2128 | 1/13 → 1/13 | True |
| r02 | adaptive | 1.0448 | 0.6900 | 1.514× | 0.5284 | 0.4480 | 1.180× | 313/2164 → 313/2164 | 1/27 → 1/27 | True |
| r02 | adaptive-eb | 1.0821 | 0.7823 | 1.383× | 0.5075 | 0.4425 | 1.147× | 289/1995 → 289/1995 | 1/15 → 1/15 | True |
| r02 | fixed | 1.0593 | 0.7247 | 1.462× | 0.4903 | 0.4224 | 1.161× | 291/1991 → 291/1991 | 1/15 → 1/15 | True |

- **逐字节一致**：`bench.py --compare before.json after.json` 输出 `All fingerprints exact=True (full JSON SHA-256 and key fields identical); counts exact=True`；10/10 组合 `full_json_sha256`、关键字段指纹、`least_squares`/`minimize_scalar` 调用次数与 nfev 全部相同，`deterministic=True`。
- **加速比**：CPU 中位加速 1.032–1.180×（r02 1.147–1.180×，Foerster CX 1.032–1.123×）；墙钟 0.952–1.777×（高负载下噪声大，Foerster adaptive 墙钟 0.952× 但 CPU 1.032×）。同进程交替 A/B（B 子代理，5 轮，load≈100）CPU 中位 1.114–1.177×（总中位 1.149×），与上表方向一致。
- **采集环境**：before 开始 load 142.95（结束 145.39），after 开始 load 145.39（结束 136.39）；Python 3.12.7 / NumPy 1.26.4 / SciPy 1.13.1；源码 SHA-256：before `two_stage_regoes.py` `083fec03…`、`profile.py` `9cea9603…`；after `two_stage_regoes.py` `76af92af…`、`profile.py` `ff97624e…`；夹具 SHA-256 前后相同（`r02_synthetic.csv` `9c33866d…`、`19_3_2015_WT_CX.txt` `97020ac7…`）。原始数据：`~/.capy/work/r17/before.json`、`after.json`、`logs/formal-bench.log`、`logs/bench-table.md`。
- **说明**：CPU 时间加速幅度低于 R10 调研的乐观估计（C1+C2+C3 预计 7–13%）；本轮实际落地 C1/C2/C3/C4/REML/profile.py/observation.py 后，r02 CPU 约 15–18%、Foerster CX 约 3–12%（高负载下 Foerster 的 CPU 时间受缓存竞争影响更大）；同进程 A/B 总中位约 15%。不改变优化路径与迭代次数，因此收益受 Python/NumPy 调用开销占比限制。

---

## 六、边界与未落地项

- **未改变优化路径**：起点集合（26 个全模型起点、2 个 REML 起点、受限拟合热启动规则）、容差（`ftol/xtol/gtol = 1e-10`）、迭代上限、`least_squares` 调用次数与 nfev 均未改变；因此默认输出逐字节不变。
- **未落地**：C9 `_algebraic_starts` 符号修正（真实起点启发式缺陷，但会改变默认起点与输出）；C10 减少起点/REML/LOO 或热启动端点（改变结果与可靠性）；C11 `profile.py` 解析梯度（改变优化路径与结果）；C12 并行化（共享 8GB 设备不适用）；H 的 `profile_od_sse` 专用路径（额外约 13–15% 收益，但需额外改动与验证）。这些留待后续版本单独评估。
- **R10/R15/R16/R21/R28 关系**：R10/R15/R16 与 R21 6.2.2、R28 清理均已在基线 `origin/main` @ `9e06002` 中；R17 保留其 `_fit_weights`/`_fit_success`/`_Profile` 重试/`_heterogeneity` 守卫/Tobit 稳健 SE/边界单侧区间与 profile 形状分类等改动，保留 R28 清理（`_diagnostics` 去掉未使用 `pred`、`profile.py` 移除未使用 `latent_fraction` 导入），并叠加 C1/C2/C3/C4/REML/profile.py/observation.py 优化；R16 的 `test_r16_optimization.py` 25 项在 rebase 后全量套件中全部通过；验证程序保持 `1.9.0`（R14 已升；R15/R16/R17 保持 1.9.0，不改既有测试 `test_validation_version_is_1_9_0`）。
- **共享设备负载**：墙钟与 CPU 时间受其他线程负载影响，基准表仅作参考；逐字节一致、nfev 不变与测试通过计数是契约。

---

## 七、复现命令

```bash
# 环境
# Node 20.19.0 便携版：/Volumes/ボリューム/github任务/ecolab-optimization/tools/node-v20.19.0-darwin-arm64/bin
# Python 3.12.7：/opt/anaconda3/bin/python3.12（numpy 1.26.4 / scipy 1.13.1 / pandas 2.2.2 / pytest 7.4.4）

# 测试
/opt/anaconda3/bin/python3.12 -m pytest validation -q
/opt/anaconda3/bin/python3.12 -m pytest validation/tests/test_r17_optimization.py -q
npm test   # 低负载；高负载下可用 npm test -- --test-concurrency=1

# 论文数值门禁（需要 R07 报告证据包；本机从 other-artifacts zip 的 inspection/ 解出）
/opt/anaconda3/bin/python3.12 validation/paper_number_check.py --root <R07 报告证据包 inspection 根>

# 版本与发布检查
npm run check:version
npm run build:core && npm run build:web && npm run audit:release

# 默认 CLI 五方法（与改动前逐字节比较）
for m in OLS WLS fixed adaptive adaptive-eb; do
  /opt/anaconda3/bin/python3.12 -m validation.models.two_stage_regoes \
    validation/datasets/r02_synthetic.csv --method "$m" --out "/tmp/r17-$m.json"
done

# 前后基准
/opt/anaconda3/bin/python3.12 ~/.capy/work/r17/bench.py \
  --root ~/.capy/work/r17/baseline-repo --out ~/.capy/work/r17/before.json --runs 3
/opt/anaconda3/bin/python3.12 ~/.capy/work/r17/bench.py \
  --root "/Volumes/ボリューム/github任务/ecolab-optimization/worktrees/r17" \
  --out ~/.capy/work/r17/after.json --runs 3
/opt/anaconda3/bin/python3.12 ~/.capy/work/r17/bench.py \
  --compare ~/.capy/work/r17/before.json ~/.capy/work/r17/after.json
```

---

## 八、矛盾与更正

- **`_predict_terms` 返回值**：初稿文档写为五元组 `(a, b, k, x, q)`，实现为六元组 `(a, b, k, x, q, 1 - q)`（避免 `_jac_from_terms` 重复计算 `1 - q`）；已更正 §3.1，测试 4 按六元组校验，并保留 `_jac_from_terms` 五参数调用兼容。
- **`_algebraic_starts` 是否调用 `predict`**：初稿文档称保留 `predict(c, z)` 调用；实际实现内联与 `predict` 等价的算术并按 `m2.tobytes()` 缓存 `x2`，未调用 `predict`。测试 7 对独立参考逐位一致，数值无差异；已更正 §3.1。
- **`_variance_trend` 参数**：初稿文档把 `_variance_trend` 列入接收 `pred`/`jac`/`Ainv`/`cache` 的诊断函数；实际只接收 `(groups, fitted)`；已更正 §3.1。
- **`_analyze_groups` 网格复用**：初稿文档称每 cycle 只计算一次 `lin_grids` 与 `grid_qs`；实际 `lin_grids` 在 cycle 循环外计算一次、`grid_qs` 每 cycle 计算一次；已更正 §3.1。
- **`weights` 早退顺序**：实现过程中曾把 `n = len(groups)` 提前到 OLS 早退之前，导致畸形 OLS `groups`（缺 `variance`/`df`）不再抛 `KeyError`；复核后已回退为基线顺序（先构造 `v`/`df` 再判断方法），保持异常行为不变。
- **`_ModelTermsCache` 跨 `c` 复用**：复核指出调用方若把绑定 `c1` 的缓存传给 `c2` 会得到错误 terms；`_fit_fun_jac` 现检查 `cache.c is not c` 时新建缓存，测试 16 覆盖。
- **`model_jac` 二维 `c`**：预分配实现最初只支持一维 `c`；`_jac_from_terms` 现对非一维 `x` 回退 `np.column_stack`，测试 2 覆盖二维 `c`。
- **`docs/INDEX.md` 计数**：原始 main 基线初稿只改了版本行，第 4 行仍写 77 份；已改为 78 份；堆叠 rebase 到 `origin/r16-boundary` @ `f3e9db3` 后合并为 **95 份顶层文档含索引**（保留 R10–R16 与 R18/R20/R23/R24/R29/R30/R31/R32/R33 行，R17 第 16 行，R16 第 17 行，编号 1–93 + 末行）。
- **`docs/limitations.md`**：立项第 7 条曾列入同步清单；复核确认本轮不改变统计方法或局限，故不改 `docs/limitations.md`，在 `R17-结果.md` 记录该决定。
- **验证程序版本**：R17 最初基于 main `1.7.0` 使用 `1.8.0`；Captain 决定 R14 已升 `1.9.0`，R15/R16/R17 均保持 `1.9.0`（不改既有测试 `test_validation_version_is_1_9_0`）；堆叠 rebase 后 `validation/__init__.py` 为 `1.9.0`。
- **R33 monkeypatch 兼容性**：新 R16 基线（`f3e9db3`）含 R33 `test_r33_profile.py::test_r33_fit_latent_growth_objective_exception_is_handled`，该测试 monkeypatch `profile.profile_od_layer` 并期望首次调用抛 `ValueError` 被捕获；R17 初版 prepared 路径绕过 `profile_od_layer` 导致该测试失败（1 failed / 713 passed）。已在 `profile.py` 增加 `_PROFILE_OD_LAYER` 身份守卫：仅当 `profile_od_layer` 仍为原始函数时走 `_profile_od_layer_prepared`，被替换时回退调用 `profile_od_layer`；修复后全量 714 passed，CLI 五方法仍全部 IDENTICAL。
- **`npm test` 超时**：原始 main 基线上标准并发 `npm test` 在共享设备 load 约 200 时 Stage 6 测试 600 s 超时（`release.test.js` 注释说明该测试为 harness 预算，重负载下会超时）；低负载下 `npm test -- --test-concurrency=1` 979 passed + 2 skipped，且 `release.test.js` 单独 27/27 通过。未修改任何测试阈值/断言。堆叠 rebase 后按 Captain 指示只复跑 `pytest validation -q`，Node 测试由 CI 运行。

---

## 九、交付物

- 源码树（分支 `r17-perf`，堆叠于 `origin/r16-boundary` @ `9acc24e`；最终 head 见 `R17-结果.md` 与交付报告）：`validation/models/two_stage_regoes.py`、`validation/models/profile.py`、`validation/models/observation.py`、`validation/tests/test_r17_optimization.py`、`validation/__init__.py`、`docs/archive/rounds/R17-optimization.md`、`docs/INDEX.md`、`docs/changelog.md`、`SOURCE-README.md`、`validation/README.md`。
- 台账：`/Volumes/ボリューム/github任务/ecolab-optimization/00-账本/R17-立项.md`、`R17-结果.md`。
- 报告：`~/.capy/artifacts/captain-ecolab-captain/reports/jam_01MANYCASFPWQXQ6VHXVBMSJCW.md`。
- 基准与调研产物：`~/.capy/work/r17/`（`bench.py`、`before.json`、`after.json`、`baseline-cli/`、`after-cli/`、`A.md`、`B.md`、`C.md`、`D.md`、`E.md`、`F.md`、`G.md`、`H/` 等）。
