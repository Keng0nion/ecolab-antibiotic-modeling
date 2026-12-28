# 复现检查的口径：结构 + 容差（X6）

- 日期：2026-12-11
- 脚本：`validation/tools/reproduce.py`
- 适用：`sigma_audit.py`、`partial_pooling_n0.py`、`smoothing_vs_shape.py`
- 不适用：`peak_decline.py`、`ridge_profile.py`（这两者没有多起点优化，继续逐字节比较）

## 1 为什么改

外部核验者在 Linux / Python 3.12.3 上重跑，三个 `--check` 字节不相同。逐字段比较后：**结构完全一致，只有数值差异**，最大相对差分别是

| 脚本 | 最大相对差 |
| --- | ---: |
| `smoothing_vs_shape` | 2.9e-7 |
| `sigma_audit` | 1.4e-8 |
| `partial_pooling_n0` | 1.0e-7 |

来源是 Richards 的多起点 Nelder–Mead：不同平台/不同 `libm` 的 `exp`/`log` 末位不同，单纯形的反射路径随之分叉，最后收敛到同一个极小值的不同一点。

**逐字节比较在这里问的是错的问题。** 它问"这台机器是否产出了同一个文件"，而真正该问的是"是否产出了同一批数字，且差异小于任何结论所依赖的效应"。

## 2 新口径

`--check` 现在做两件事：

1. **结构逐项相同**：键集合、类型、数组长度、字符串、布尔、null 必须完全一致；缺键或多键立即失败。
2. **数值在相对容差内**：`|a−b| / max(|a|,|b|)` ≤ **1e-6**。

失败时输出**最大相对差与字段路径**，不只说"不一致"。

## 3 容差为什么是 1e-6

两个约束，取更严的那个：

**上界：必须大于已观测的跨平台漂移。** 最大观测值 2.9e-7，1e-6 是它的 3.4 倍，留出余量但不掩盖量级。

**下界：必须比结论所依赖的最小效应小两个数量级以上。** 本仓库里最小的、被写成结论的效应是 **0.2%**（`docs/w2-smoothing-vs-shape.md`：k=4/8 上平滑相对基线的增益 +0.1%～+0.2%，被用来判定"平滑也不显著"）。

```
1e-6 / 2e-3 = 5e-4  →  容差比该效应小 2000 倍（3.3 个数量级）
```

所以 1e-6 **不可能**把"0.2% 的差异"吞掉：任何达到 0.2% 的真实变化都会以 2000 倍的余量触发失败。

**不能放宽到掩盖真实差异。** 若将来某次改动让某个数变了 0.1%，它会被抓住；若只变了 1e-7，那是同一台机器换了 libm，不是结论变了。

## 4 冻结文件里的 runtime

三个 JSON 现在顶层有 `runtime`：

```json
"runtime": { "python": "3.13.12", "implementation": "CPython",
             "platform": "macOS-...", "machine": "arm64" }
```

**比较时排除该键**（`check_frozen` 里 pop 掉），因为它在不同机器上**本应**不同。它是元数据，不是结果。若把它纳入比较，检查就退化成逐字节比较。

## 5 CI

`.github/workflows/python-reproduce.yml`：Linux + Python **3.12.7**（`actions/setup-python` 精确 pin），安装 `validation/requirements-lock.txt` 并校验已安装版本，跑五个 `--check`，**report-only**（`continue-on-error: true`），不阻塞主分支。`validate-python.yml` 的 `pytest` 作业保持 `ubuntu-latest` + Python `3.12` + `validation/requirements.txt`（兼容范围，数值容差版本）。逐字节 JSON SHA pin 只在记录平台（macOS arm64 + anaconda 锁定栈）上由 `PINNED_ENV` 门控运行；R58 新增的 `validate-python-macos.yml` 在 R61 实测无法在 GitHub 托管 runner 上复现（`requirements-lock.txt` 的 PyPI wheel 与记录平台的 anaconda 构建 BLAS 版本不同，且 macOS arm64 runner 容量受限），已移除（见 [validation-baselines.md](./validation-baselines.md) §2 注）。`lint-python.yml` 运行 ruff 不得新增门禁（`ruff.toml` + `validation/ruff-baseline.json`）。

report-only 是刻意的：这个 job 的目的是**观测跨平台漂移**，不是执法。执法的是同一 workflow 的逐字节步骤（`peak_decline`、`ridge_profile`）、本地/Node 测试与台账校验。

## 6 已知局限

- **只在两个平台上看过**（macOS arm64 / Python 3.13.12，Linux x86_64 / Python 3.12.3）。R13 起 CI 固定 Python 3.12.7 并安装 `validation/requirements-lock.txt`；§7 的首次 Linux 运行记录（Python 3.12.16）保留为历史。第三个平台可能出现更大的漂移；若超过 1e-6，应当**先报告再决定**是否调容差，不得直接放宽。
- 容差是**相对**的，所以接近 0 的量（例如 `relativeDrop` 在 1e-4 量级）有更大的绝对余量。这在此处可接受：这些量本身的量级远大于 1e-6 的相对扰动。
- **整数与布尔仍要求精确相等**，只有浮点走容差。

## 7 首次 Linux 运行记录

run **`48689992826`**，`workflow_dispatch`，`main`@`845a8c5`，**success**，约 5 分 20 秒。
runner：`Linux x86_64`，**Python 3.12.16**（GCC 15.2.0）。

| 脚本 | 模式 | 最大相对差 | 位置 |
| --- | --- | ---: | --- |
| `sigma_audit` | 结构 + 1e-6 | **1.430e-08** | `datasets.figshare-cross-condition-panel-v1.perCurve[267].psiMax` |
| `partial_pooling_n0` | 结构 + 1e-6 | **1.030e-07** | `halfSplitValidation.perTau.0.1.folds.Round04.rmse` |
| `smoothing_vs_shape` | 结构 + 1e-6 | **2.922e-07** | `cond00003Subsample.2.conditions[1].methods.richards.band.radius` |
| `peak_decline` | 逐字节 | **0** | — |
| `ridge_profile` | 逐字节 | **0** | — |

三个数与本机（macOS arm64 / Python 3.13.12）的对照：**1.4e-8、1.0e-7、2.9e-7 完全一致**，即漂移是可重复的、由优化器路径决定，不是随机的。

**两个逐字节比较的脚本在 Linux 上仍然逐字节相同**——这验证了"把它们排除在容差比较之外"的判断：它们没有多起点优化，没有可漂移的东西。

最大漂移落在 `richards.band.radius` 上，与"集中在 Richards 多起点优化"的外部观察一致。
