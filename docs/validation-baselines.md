# 验证基线：文件、平台与更新方法 / Validation baselines

适用版本：应用 `6.2.4` / 分析 `2.2.0` / 教学核心 `2.0.0` / 验证程序 `1.9.0`。

本文记录 Python 验证程序里「逐字节固定」与「数值容差」两类基线的位置、运行平台与更新步骤。逐字节 JSON SHA 基线只在记录平台（macOS arm64 + 锁定栈）上运行；其他平台由数值容差基线覆盖。相关口径见 [reproducibility-design.md](./reproducibility-design.md) 与 [claims-ledger.md](./claims-ledger.md)。

## 1 基线清单

| 基线 | 位置 | 门控 / 平台 | 比较方式 | CI 作业 |
| --- | --- | --- | --- | --- |
| R02 五方法完整 JSON SHA | `validation/tests/test_r17_optimization.py` 的 `BASELINE_R02_JSON_SHA`（`OLS`、`WLS`、`fixed`、`adaptive`、`adaptive-eb`） | `PINNED_ENV`：`Darwin` + `arm64` + NumPy `1.26.4` / SciPy `1.13.1` | `json.dumps(results[method], sort_keys=True, allow_nan=False)` 的 SHA-256 | 本地记录平台（macOS arm64 + anaconda 构建，OpenBLAS `0.3.29`）；CI 不运行（见 §2 注） |
| Latent fit / profile 完整 JSON SHA | 同文件的 `BASELINE_PROFILE_JSON_SHA`（`fit`、`profile`） | 同上 `PINNED_ENV` | `json.dumps(fit/profiles, sort_keys=True, allow_nan=False)` 的 SHA-256 | 同上 |
| R02 关键数值跨平台容差 | 同文件的 `BASELINE_ANALYZE` | `LOCKED_STACK`：NumPy `1.26.4` / SciPy `1.13.1`（任意 OS/arch） | 相对 `1e-9`（近零方差分量保留 `1e-8` 绝对下限） | `validate-python.yml` 的 `pytest`（`ubuntu-latest`，兼容范围）；本地记录平台（锁定栈） |
| Latent fit / profile 关键数值跨平台容差 | 同文件的 `BASELINE_LATENT_FIT`、`BASELINE_LATENT_PROFILE` | 同上 `LOCKED_STACK` | 相对 `1e-9` | 同上 |
| OD 观测层 / 代数起点 / 全模型起点 | 同文件的 `BASELINE_OD_LAYER`、`BASELINE_ALGEBRAIC_R02`、`BASELINE_ALGEBRAIC_SYNTH`、`BASELINE_FULL_STARTS_COUNT` | 无平台门控（同文件测试） | 相对 `1e-12`（`atol=1e-15`）；起点数量精确相等；同文件另有逐字节参考实现比较 | 两个 pytest 作业 |
| 无优化器脚本的逐字节比较 | `validation/accuracy/peak_decline.py --check`、`validation/accuracy/ridge_profile.py --check` | 任意平台（无多起点优化） | 与 `data/derived/accuracy-*.json` 逐字节比较 | `python-reproduce.yml`（`ubuntu-24.04`，Python `3.12.7`，lock，report-only） |
| 结构 + 容差检查 | `validation/accuracy/sigma_audit.py --check`、`partial_pooling_n0.py --check`、`smoothing_vs_shape.py --check` | 任意平台 | 结构逐项相同 + 相对容差 `1e-6`（`validation/tools/reproduce.py`） | `python-reproduce.yml`（report-only） |
| 已提交结果快照 | `validation/results/*.json`（1.0.0 历史基线）、`validation/research_replication/results.json`（六个 F: 组与十六个 A: 组） | 无逐字节门控 | 由测试与 `paper_number_check.py` 核对具体数值/一致性 | `pytest` 作业 |

### 1.1 逐字节 SHA 基线值（记录于 macOS arm64 + anaconda NumPy 1.26.4 / SciPy 1.13.1，OpenBLAS 0.3.29）

| 对象 | SHA-256 |
| --- | --- |
| `BASELINE_R02_JSON_SHA["OLS"]` | `7eb0a039eddf75fcab6371e182d6b5f0aece398e0a39f41c99c9d6fe8813d304` |
| `BASELINE_R02_JSON_SHA["WLS"]` | `193bc187921bbd0b11b091fa20d86268cf5bd1c5da0f42d1d3a98f3dd339fc8b` |
| `BASELINE_R02_JSON_SHA["fixed"]` | `188bef1a6cedd8820c72379513c35c5318eec002c403831d20c5c7829809f210` |
| `BASELINE_R02_JSON_SHA["adaptive"]` | `04025a3d7b5cd2f17faf55b3f8ffcef56a8ea2d68a745f536fc79a2f4ab81f93` |
| `BASELINE_R02_JSON_SHA["adaptive-eb"]` | `584d38c9f2f74486e197b136decfadb38af66be3b579b07f21a38eb78c63497f` |
| `BASELINE_PROFILE_JSON_SHA["fit"]` | `99169e3986e0917738baf07188ad04f09a183e9a98a24aa2b3a39b31e2b6f06e` |
| `BASELINE_PROFILE_JSON_SHA["profile"]` | `0fa8d483fc452ebd3837f7c4092dcf506197ced24e19308415c1f887b1b3e513` |

对应测试：`test_analyze_r02_full_json_sha_pinned` 与 `test_profile_full_json_sha_pinned`。在非记录平台上这两个测试由 `PINNED_ENV` 跳过；`test_analyze_r02_key_numbers_cross_platform` 与 `test_profile_key_numbers_cross_platform` 在 `LOCKED_STACK` 下以 `1e-9` 容差覆盖同一批数值。

## 2 CI 矩阵

| 工作流 / 作业 | Runner | Python 与依赖 | 运行内容 |
| --- | --- | --- | --- |
| `validate-python.yml` / `pytest` | `ubuntu-latest` | Python `3.12` + `validation/requirements.txt`（兼容范围） | 数值容差版本：`pytest validation/tests -q` 与缩减规模的 `validation/run_validation.py all` |
| `python-reproduce.yml` / `reproduce` | `ubuntu-24.04` | Python `3.12.7` + `validation/requirements-lock.txt` | 五个 `--check` 脚本（三个结构 + `1e-6` 容差，两个逐字节；report-only） |
| `lint-python.yml` / `lint-python` | `ubuntu-24.04` | Python `3.12.7` + `ruff==0.17.8` | `python validation/tools/ruff_gate.py`（ruff 不得新增门禁，见 `ruff.toml` 与 `validation/ruff-baseline.json`） |

> R13 曾记录 `macos-14` runner 不可用（`The configuration 'macos-14-arm64-us-default' is not supported`），当时把 `validate-python.yml` 回退为 `ubuntu-latest` + `requirements.txt`。R58 新增独立工作流 `validate-python-macos.yml`（`pinned-baselines` 作业）尝试在 GitHub 托管 macOS arm64 runner 上验证逐字节 pin；R61 实测该作业无法通过并已移除，原因有三：(1) `macos-14` 标签已于 2026-11-02 退役；(2) `macos-26` arm64 runner 上 `validation/requirements-lock.txt` 安装的是 PyPI wheel（NumPy `1.26.4` / SciPy `1.13.1`，内置 OpenBLAS `0.3.23.dev`），与记录平台使用的 anaconda 构建（OpenBLAS `0.3.29`）浮点末位不同——同一台 macOS arm64 机器上用 PyPI wheel venv 复现出与 runner 完全相同的 SHA（`OLS` `40f3d520…` vs 基线 `7eb0a039…`；`fit` `37c6d6f9…` vs 基线 `99169e39…`），证明差异来自 BLAS 构建而非 OS/CPU；(3) macOS arm64 runner 容量受限（首次排队 15 分钟后被取消：`The job was not acquired by Runner of type hosted even after multiple attempts`）。因此逐字节 pin 仍由 `PINNED_ENV` 门控、只在记录平台（本机 macOS arm64 + anaconda 栈）上运行；CI 的 `validate-python.yml` 与 `python-reproduce.yml` 覆盖跨平台容差与结构检查。`lint-python.yml` 固定 `ubuntu-24.04`，因为 `ubuntu-latest`（Ubuntu 26.04）没有 Python `3.12.7` 构建。

## 3 更新方法

逐字节 SHA 基线只能在记录平台（macOS arm64、Python `3.12.7`、anaconda 构建的 NumPy `1.26.4` / SciPy `1.13.1`，OpenBLAS `0.3.29`）上更新。`validation/requirements-lock.txt` 的 PyPI wheel（OpenBLAS `0.3.23.dev`）即使版本号相同也会产生不同的浮点末位，不能用来复现或更新逐字节基线（见 §2 注）。

```bash
python -m pip install -r validation/requirements-lock.txt
python validation/tools/check_requirements_lock.py --check-installed

# 1) 确认当前记录平台与栈
python -c 'import platform, numpy, scipy; print(platform.system(), platform.machine(), numpy.__version__, scipy.__version__)'

# 2) 运行逐字节 pin（记录平台上应为 2 passed；其他平台会按 PINNED_ENV 跳过）
python -m pytest validation/tests/test_r17_optimization.py -q -k pinned -rs

# 3) 如需打印当前 SHA 值（仅在记录平台上有意义）
python - <<'PY'
import hashlib, json
from validation.tests import test_r17_optimization as t

rows = t.r02_rows.__wrapped__()
results, _ = t.r02_analysis.__wrapped__(rows)
for method in t.METHODS:
    text = json.dumps(results[method], sort_keys=True, allow_nan=False)
    print(method, hashlib.sha256(text.encode()).hexdigest())

_parameters, _dataset, fit, profiles = t.latent_fit.__wrapped__()
for name, value in (("fit", fit), ("profile", profiles)):
    text = json.dumps(value, sort_keys=True, allow_nan=False)
    print(name, hashlib.sha256(text.encode()).hexdigest())
PY
```

更新规则：

1. **先解释差异，再改基线。** 逐字节 pin 失败时先确认是预期的数值路径变化（例如算法/优化器改动）还是平台或依赖漂移；不得为了让失败变绿而直接改 SHA。
2. **同步数值容差基线。** 若关键数值变化，同时更新 `BASELINE_ANALYZE`、`BASELINE_LATENT_FIT`、`BASELINE_LATENT_PROFILE` 等容差基线，并在 `docs/changelog.md` 记录；涉及科学结论数值时按 `docs/deviations.md` 记录偏差。
3. **在记录平台与 Linux 两侧验证。** 记录平台运行 `python -m pytest validation/tests -q`（或 `pytest validation -q`）；Linux/Ubuntu 侧由 `validate-python.yml` 的容差作业与 `python-reproduce.yml` 的 `--check` 脚本验证跨平台漂移。若 Linux 上出现超出容差的漂移，先报告再决定，不得直接放宽容差。
4. **提交信息写清平台与栈。** 记录更新时的 Python/NumPy/SciPy 版本与平台（`uname -sm`），便于以后判断基线属于哪套环境。
5. **不要修改 `PINNED_ENV` 或 `LOCKED_STACK` 的判定来绕过失败。** 平台/依赖变更应通过更新 `validation/requirements-lock.txt` 与基线一起评审。
