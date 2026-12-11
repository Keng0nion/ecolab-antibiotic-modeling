# 声明台账（V0）

本文件由 `node scripts/benchmarks/claims-ledger.js --write` 从 `data/derived/claims-ledger.json` 生成，**不要手改**。

## 为什么有这个文件

0.002475 被引用了三个月，每次引用都复现得出，但附着在它上面的定义从来是错的。仓库里没有任何东西能发现这件事——复算只能证明数字没变，证明不了定义没变。所以每条被多处引用的数字在这里占一行：值、单位、**逐字定义**、引入它的提交、产出脚本、可复算命令、状态。

## 状态含义

- **verified** —— a committed derivation reproduces the value; the check runs in CI
- **superseded** —— the value is real but no longer the answer; a later entry replaces it
- **unreproduced** —— no committed derivation reproduces the value, and this round could not either
- **mislabeled** —— the value is right and reproducible, but the definition attached to it is wrong

## 台账

| 编号 | 展示值 | 单位 | 状态 | 定义 | 引用文档 |
| --- | --- | --- | --- | --- | --- |
| `between-round-sd` | 0.0494 | log10-fold/h | **verified** | Standard deviation (ddof = 1) of the three round-level random-effects estimates of psiMax for Cond00007. | docs/current-precision-status.md<br>docs/precision-limit-report.md<br>docs/accuracy-roadmap.md<br>…共 5 处 |
| `between-round-share` | 30.0% | fraction | **verified** | betweenRound.variance divided by the sum of the three variance components (betweenRound, betweenCurveWithinRound, withinCurve). | docs/current-precision-status.md<br>docs/precision-limit-report.md<br>docs/accuracy-roadmap.md |
| `between-curve-sd` | 0.0754 | log10-fold/h | **verified** | Curve-count-weighted root mean square of the per-round between-curve standard deviations: sqrt(sum(n_r * sd_r^2) / sum(n_r)). | docs/current-precision-status.md<br>docs/precision-limit-report.md<br>docs/accuracy-roadmap.md<br>…共 4 处 |
| `between-curve-share` | 69.9% | fraction | **verified** | betweenCurveWithinRound.variance divided by the sum of the three variance components. | docs/current-precision-status.md<br>docs/precision-limit-report.md<br>docs/accuracy-roadmap.md |
| `within-curve-se` | 0.002475 | log10-fold/h | **mislabeled** | Curve-count-weighted mean of the per-round random-effects standard errors of psiMax: sum(n_r * se_r) / sum(n_r). | docs/current-precision-status.md<br>docs/precision-limit-report.md<br>docs/accuracy-roadmap.md<br>…共 5 处 |
| `psi-n0-correlation` | -0.794 … -0.996 | dimensionless | **unreproduced** | Pearson correlation between the per-curve psiMax estimate and the per-curve log10 N0 estimate, recomputed per dataset with the B2a fitter. | docs/current-precision-status.md<br>docs/accuracy-roadmap.md<br>docs/data-inventory-accuracy.md<br>…共 6 处 |
| `cond00007-round-psi` | 0.37808 / 0.44814 / 0.47365 | log10-fold/h | **verified** | Simple arithmetic mean of the per-curve psiMax estimates within each round (Round01 / Round03 / Round04), rounded to 5 decimals. | docs/current-precision-status.md<br>docs/accuracy-roadmap.md<br>docs/data-inventory-accuracy.md<br>…共 4 处 |
| `b2a-original-sigma0.3` | 3.8% | fraction | **superseded** | Reduction in SE(psiMax) from an external log10 N0 measurement at sigma = 0.3, computed on the 504-curve mean curve charged with a single-curve sigma of 0.002475. | docs/n0-information.md<br>docs/accuracy-report.md<br>docs/accuracy-roadmap.md |
| `b2a-requested-46.8` | 46.8% | fraction | **verified** | Same configuration as b2a-original-sigma0.3 with the sigma replaced by 0.014: one curve's worth of information, prior at sigma(log10 N0) = 0.3. | docs/n0-information.md |
| `b2a-504-sigma0.3` | 0.2% | fraction | **verified** | Reduction in SE(psiMax) from an external log10 N0 measurement at sigma = 0.3, with 504 curves, per-curve sigma 0.012536, and the prior applied once (not scaled by n). | docs/n0-information.md<br>docs/accuracy-report.md<br>docs/current-precision-status.md<br>…共 4 处 |
| `external-band-coverage` | 35/48 = 72.9% | fraction | **verified** | Fraction of 48 held-out curves (12 new conditions x 4 curves, each with its own 80% band radius from 4 calibration curves) whose whole trajectory falls inside its band. | docs/external-model-test.md<br>docs/limitations.md<br>docs/changelog.md |
| `read-noise-upper` | [0, 0.00129] | OD600 | **verified** | Lower bound: median within-curve SD of OD inside the lag window (censored at zero for 64.5% of curves). Upper bound: median across groups of the SD across replicate curves at matched lag time points, which includes well-to-well offset. | docs/sigma-audit.md<br>docs/data-inventory-accuracy.md |
| `misfit-residual` | 0.0067-0.0125 | OD600 | **verified** | Per-curve fit RMSE, sqrt(SSE / n), with the B2a observation model. Quartile low and median pool all 1350 curves; pooledHigh is Cond00007's sqrt(sum SSE / sum n), the definition B10 used. | docs/sigma-audit.md<br>docs/shared-n0.md<br>docs/n0-information.md |
| `b9-bridging-drop` | 29.4% | fraction | **verified** | Relative drop in leave-one-bridge-out RMSE for the (Round03, Round04) pair of Cond00007, additive correction selected by the pre-declared rule. | docs/bridging-correction.md<br>docs/accuracy-report.md |
| `b11-ratio-b` | 0.983 | ratio | **verified** | Leave-round-out ridge RMSE divided by the between-condition SD of the target, for condition-mean psiMax (1 004 conditions). | validation/reports/composition-parameter-model.md<br>docs/accuracy-report.md |
| `b11-ratio-c` | 0.560 | ratio | **verified** | Leave-one-component-out ridge RMSE divided by the between-condition SD, for condition-mean psiMax. | validation/reports/composition-parameter-model.md<br>docs/accuracy-report.md |
| `peak-decline-fraction` | 98.4% / 99.3% / 86.8% | fraction of curves | **verified** | Fraction of curves whose peak OD minus final OD exceeds 0.005 OD. | docs/peak-decline.md<br>docs/precision-closing-report.md |
| `shape-gain-k8` | -7.3% | relative gain vs mean baseline | **verified** | (RMSE_mean - RMSE_richards) / RMSE_mean at k = 8 training curves on the 24-media panel. | docs/w2-smoothing-vs-shape.md<br>docs/shape-model-proposal.md<br>docs/precision-closing-report.md |
| `builtin-dev-rmse` | 0.00305 | OD600 | **verified** | Macro RMSE of the per-time training mean (8 curves, Curve00025-32) on the 4 bundled development curves (Curve00033-36) of the built-in 12-curve Cond00003 block. | README.md<br>README.en.md<br>README.ja.md<br>…共 9 处 |
| `same-condition-other-curves-rmse` | 0.01177 / 0.01659 | OD600 | **verified** | The same training mean applied to the other 300 complete 44-point curves of Cond00003: macro RMSE (mean of per-curve RMSE) and pooled RMSE. | docs/builtin-generalisation.md<br>docs/precision-closing-report.md |

## 状态说明（为什么每一条是这个状态）

### `between-round-sd` —— verified

Reproduced exactly from the three estimates recorded in the same file (0.37806707283814434, 0.44802267594932227, 0.4735322222369873).

- 引入提交：`8631856`
- 产出脚本：`validation/batch_effect/run.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `between-round-share` —— verified

The denominator includes the within-curve term, which is why the two shares sum to 0.9992 rather than 1.0. It describes this dataset's variance structure, not a population variance component.

- 引入提交：`8631856`
- 产出脚本：`validation/batch_effect/run.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `between-curve-sd` —— verified

This is the scale for predicting a new curve. It is not reducible by adding curves to the same round.

- 引入提交：`8631856`
- 产出脚本：`validation/batch_effect/run.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `between-curve-share` —— verified

Largest single component of the three. Roughly 0.04 of the 0.0754 is weak-growth fitting artefact (docs/precision-limit-report.md section 8), so the irreducible biological part is nearer 0.03.

- 引入提交：`8631856`
- 产出脚本：`validation/batch_effect/run.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `within-curve-se` —— mislabeled

The value is right and reproduces exactly. The label was wrong: data/derived/accuracy-baseline.json called it 'residual of a single-curve fit', and two documents repeated that. It is the standard error of a ROUND MEAN. Used as an OD observation sigma it understates the noise by 5.1x. See docs/sigma-audit.md.

- 引入提交：`8631856`
- 产出脚本：`validation/batch_effect/run.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `psi-n0-correlation` —— unreproduced

No committed derivation produces -0.994. Refitting every local curve gives -0.9792 (Cond00003, 504 curves), -0.9960 (Cond00007, 564), -0.7941 (Round02 panel, 288), so the documented digit is inside the range but not reproducible, and the secondary '-0.942 over 504 curves' is outside it. The correlation depends on the dataset and the fitting window, which is why the ledger records a range. The qualitative claim (strong collinearity) survives; the digit does not.

- 引入提交：`d7130ea`
- 产出脚本：**无**（手工冻结）
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `cond00007-round-psi` —— verified

The three digits do reproduce, but only as the plain mean. B10 refitted the same curves independently and got 0.37744 / 0.45160 / 0.49459, which is why the round was recorded as unable to reproduce them: the definition was never written down. Round04 differs by 4.4% between the two estimators, which is the same ridge problem the ledger entry above records.

- 引入提交：`8631856`
- 产出脚本：`validation/batch_effect/run.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `b2a-original-sigma0.3` —— superseded

Reproduces exactly, and is wrong on two counts: the sigma is a round-mean standard error in log10-fold/h, and the calculation fitted the mean of 504 curves while charging it the noise of one. Superseded by b2a-504-sigma0.3.

- 引入提交：`2fc2efc`
- 产出脚本：`validation/accuracy/n0_information.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `b2a-requested-46.8` —— verified

Reproduces to three decimals (0.468). It is the n = 1 end of the corrected curve, not the answer for a 504-curve experiment.

- 引入提交：`db7084d`
- 产出脚本：`validation/accuracy/n0_information_v2.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `b2a-504-sigma0.3` —— verified

The number that replaces 3.8%. It is small because the prior does not scale with the curve count, not because collinearity is harmless.

- 引入提交：`db7084d`
- 产出脚本：`validation/accuracy/n0_information_v2.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `external-band-coverage` —— verified

35/48 is a conditional coverage of twelve separate radii, so it is not evidence of under-coverage and not evidence of calibration either. The marginal figure on 312 real curves is 80.2%.

- 引入提交：`2d957e7`
- 产出脚本：`scripts/benchmarks/external-model-test.js`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `read-noise-upper` —— verified

An interval, not a point estimate. The deposit records OD to 0.001, so nothing below the rounding grid is observable and the lag estimator is censored rather than small.

- 引入提交：`db7084d`
- 产出脚本：`validation/accuracy/sigma_audit.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `misfit-residual` —— verified

The 5-10x gap to the read-noise upper bound is what makes model shape the last reachable accuracy lever: most of the residual is misfit, not noise.

- 引入提交：`db7084d`
- 产出脚本：`validation/accuracy/sigma_audit.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `b9-bridging-drop` —— verified

In-pool by construction: the bridges are the same conditions used to estimate the shift. The pre-registered median robustness check drops the direction fraction to 13/17, below the 0.80 line, so no correction is applied.

- 引入提交：`7b40989`
- 产出脚本：`validation/accuracy/bridging_correction.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `b11-ratio-b` —— verified

The pre-registered pass line was <= 0.5, so the model does not extrapolate to a new round. The reason is measured: maximum distance to training 4.690 versus 0.799 for leave-condition-out.

- 引入提交：`e5ca539`
- 产出脚本：`validation/accuracy/composition_parameter_model.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `b11-ratio-c` —— verified

Dropping the component column entirely changes the RMSE only from 0.1557 to 0.1530, so the model is not learning compound identity; that makes the 0.560 a stronger negative, not a weaker one.

- 引入提交：`e5ca539`
- 产出脚本：`validation/accuracy/composition_parameter_model.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `peak-decline-fraction` —— verified

Cond00003 / Cond00007 / Round02 panel. Lowering the threshold to 0.002 adds less than one point, and the fraction is flat across peak-OD terciles, so this is neither a threshold artefact nor saturation.

- 引入提交：`778899f`
- 产出脚本：`validation/accuracy/peak_decline.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `shape-gain-k8` —— verified

Negative: the parametric shape is worse than a parameter-free per-time mean at the interval the product actually runs at (12 curves split 8/4). The smoothing baseline gains +0.1%, so neither is needed.

- 引入提交：`2e8c0cf`
- 产出脚本：`validation/accuracy/smoothing_vs_shape.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `builtin-dev-rmse` —— verified

Reproduces to 8 decimals (0.003047562725247655). Scope: four development curves that sit inside the same 12-curve contiguous block as the training curves, so it measures within-block prediction, not prediction of the condition.

- 引入提交：`a9f34ef`
- 产出脚本：`validation/accuracy/builtin_generalisation.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

### `same-condition-other-curves-rmse` —— verified

3.86x the development macro and 5.22x the development pooled. The built-in block covers 12 of 504 curves (2.4%) and sits in one contiguous run of curve ids; the other 300 are spread across the round.

- 引入提交：`a82f561`
- 产出脚本：`validation/accuracy/builtin_generalisation.py`
- 复算：`node scripts/benchmarks/claims-ledger.js --check`

## 未进台账的数字

台账只收「被多处引用」的标志性数字。一次性数字（某次运行耗时、某个测试的中间量）不收——收进来会把台账变成第二份日志，反而没人看。新增标志性数字时先加一行，再引用。
