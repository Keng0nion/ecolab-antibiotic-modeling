# Changelog

## Unreleased

### Validation program: coverage calibration and a second independent fit

- Added a `coverage` stage to `validation/run_validation.py`. It calibrates the finite-sample reference for the 95% profile-likelihood interval on 3600 simulated datasets and then measures coverage out of sample on 3600 more with independent seeds (6 truth settings × 3 noise levels × 200 replicates, 8 curves × 44 time points each).
- Three thresholds are compared on the same validation data: the asymptotic `0.5·χ²₁(0.95) = 1.9207` used by the JavaScript implementation, the finite-sample `0.5·F(0.95; 1, n−p)`, and an in-sample moment-scaled threshold reported as a negative control. Asymptotic coverage is `0.9475` (Wilson `[0.942, 0.952]`) and finite-sample coverage is `0.9483` (`[0.943, 0.953]`); both bracket the nominal 0.95. The moment-scaled threshold is *not* recommended: its scale factor still swings between 0.97 and 1.01 across seed sets, so the sampling error it introduces is the same size as the bias it is meant to remove, and in this run it narrowed the interval and pushed coverage down to 0.945.
- Coverage is now counted with one-sided intervals handled correctly. A profile that is still below the threshold at a parameter bound is open on that side, and the interval is unbounded there rather than empty. Treating such a sample as a miss biases coverage downward and was a reporting error, not a property of the method.
- The report now shows the same validation seeds at 540 / 1080 / 1800 / 3600 datasets. A 540-dataset study has a standard error near 0.01, so a single point estimate of 0.94 cannot be distinguished from 0.95; the power analysis makes that explicit instead of leaving one under-powered number in the report.
- `identifiability` now fits the held-out development split (176 observations, 4 curves) independently, with no shared starting values, parameters or recorded JavaScript values. The previous report fitted only the 352 training observations, which tests in-sample fit rather than cross-curve replication.

### External dataset and cross-study validation

- Added `validation/datasets/figshare-ecoli-bw25113-defined-media-v1/`, a normalised BW25113 dataset derived from an independently published study (Aida & Ying, Figshare 31239436, CC BY 4.0): up to twelve curves per medium across five chemically defined media, two of them held out. The provenance tool is `validation/tools/build_external_dataset.py`; the normalised artefact is committed so the validation program needs neither `openpyxl` nor network access.
- Mediums are admitted by *observed growth* (median 0.5 h → 24 h OD600 rise ≥ 0.3) rather than by replicate count. Several media in the source workbook carry dozens of curves that stay flat for 24 h; fitting those yields a small residual without demonstrating growth.
- Added a sixth validation stage, `external`, which refits the same latent model per medium, evaluates held-out curves with every training quantity frozen, and refits the development split independently.
- Result: fitting every curve on its own gives `0.011–0.027` OD macro RMSE in all five media, so the growth law itself is adequate. Pooled fitting fails only in the two media whose replicate curves start growing 2.5–3.5 h apart (`LE_c00115`, `LE_c00113`), where the pooled residual is `6–15x` the per-curve value. Pooling assumes one parameter vector per condition; when replicate onsets split into two batches that assumption does not hold.
- A lag parameter was implemented and tested as the obvious fix, and **rejected on evidence**: extending the model to `(psiMax, log10 N0, lambda)` leaves the pooled residual essentially unchanged (`0.104 -> 0.104`, `0.168 -> 0.168`). The lag is curve-specific, not condition-specific, so a single condition-level `lambda` conflicts with the data. The remaining fix would be a curve-level random onset, which changes parameter meaning and the replay contract and is out of scope here.
- `psiMax` ranges from `0.178` to `0.642` across the five media (median of per-curve medians `0.361`). The parameter is a medium-and-strain property, not a strain constant, so the single in-repository estimate must not be read as one.
- Added a `pooling` diagnostic per medium (onset spread, per-curve versus pooled residual, verdict). It distinguishes "wrong growth law" from "heterogeneous replicates", which are fixed in completely different ways.
- Added `validation/models/curve_meta.py`: per-curve fits with local standard errors, combined by DerSimonian–Laird random effects, plus the heterogeneity statistics `Q` and `I^2`. Added `validation/parameter_recovery/heterogeneity.py`, a simulation study that compares pooled and random-effects estimates against a known condition mean at three between-curve spreads.
- Added REML for `tau^2` and a Hartung-Knapp-Sidik-Jonkman interval as a second estimator, reported alongside DerSimonian–Laird. REML is damped and bounded by the observed spread of the curve-level estimates; without that guard it diverges on real data and returns a `tau` far larger than any difference between the curves.
- Measured improvement at the observed between-curve spread (`tau = 0.08`, condition mean `psiMax = 0.45`, four curves, **5000 replicates**): the pooled estimate is biased by `-0.125` (27.8% of the truth) with RMSE `0.1455`; the random-effects estimate is biased by `-0.0009` with RMSE `0.0397`, a **3.7x reduction in RMSE**. At `tau = 0` the two are equivalent (RMSE ratio `0.99`), so the gain is conditional on real heterogeneity rather than unconditional.
- Interval reliability is a separate axis. DerSimonian–Laird covers `0.858` at `tau = 0.08` and `0.818` at `tau = 0.16`; REML with HKSJ covers `0.953` and `0.936`. HKSJ is *not* made the default: its width depends on the per-curve standard errors being calibrated, and on the real data a single misfitted curve inflates them (dispersion `q ~ 0.2`), which would make the interval too narrow.
- Added a curve-count sweep at `tau = 0.08` (800 replicates per level): standard error falls as `1/sqrt(k)`, giving a `16.8%` reduction at six curves, `27.2%` at eight and `38.9%` at twelve relative to four. That separates the design lever from the estimator lever.
- The external dataset now uses up to twelve curves per medium instead of six (12 / 12 / 7 / 6 / 6; 1,733 observations instead of 1,163). `SW_c00003` standard error on `psiMax` falls from `0.017` to `0.011` and `SI_c00003` from `0.003` to `0.002`.

## 6.2.1 — 2026-12-02

Application `6.2.1`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`. Release notes: [6.2.1](./release-notes-6.2.1.md).

### Independent Python validation program

- Added `validation/`, a NumPy/SciPy re-implementation of the scientific core built from the equations rather than from the JavaScript source, with deliberately different optimizers (multi-start L-BFGS-B against the browser's differential evolution plus Nelder–Mead). It covers numerical benchmarks, profile-likelihood checks, simulated parameter recovery and D-optimal experimental design, and compares every result against the JavaScript implementation.
- Cross-language agreement is tighter than the pass/fail tolerances: analytic versus DOP853 integration `1.5e-12` log10 units; Python trajectory versus the JavaScript CLI trajectory `4.4e-15` log10 units with a growth-rate difference of exactly zero; independent fit versus the recorded JavaScript values `6.5e-7` relative on `psiMax` and `log10 N0`.
- The program reproduces the profile-endpoint interpolation trap in a second language: the five-point grid reports `psiMax` as `±0.35%` while root refinement gives `±3.7%`, and synthetic coverage moves from `5/24` to `22/24`.
- Real residuals show lag-1 autocorrelation `0.78` and Durbin–Watson `0.39`, so IID profile intervals are optimistic; the report states this instead of presenting the intervals as coverage guarantees.
- A separate workflow, `.github/workflows/validate-python.yml`, runs the pytest suite and the four validation stages on changes to `validation/`, `data/` and `src/model/` or `src/analysis/`.

### Repository scope

- Removed `AGENTS.md`, `docs/superpowers/` and `experiments/bw25113-replication/`, including its IB IA formatted report. The repository now contains the application, its data, its documentation and the validation program.

### Versioned examples and replay

- The current example is `data/examples/ecolab-stage6-research-6.2.1.{json,md}`, regenerated with the `precision` preset. The `6.2.0` pair is byte-frozen (`4648e4ce…`, `833a0816…`) and added to the hash-checked historical set alongside `5.0.0`, `6.0.0` and `6.1.0`.
- Replay now requires application `6.2.1` and analysis `2.2.0` exactly. Packages produced by `6.2.0` are inspect-only under this build and are refused with `UNSUPPORTED_SOFTWARE_VERSION`, consistent with the existing exact-replay rule.

## 6.2.0 — 2026-11-26

Application `6.2.0`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`. Release notes: [6.2.0](./release-notes-6.2.0.md) and [analysis 2.2.0](./release-notes-analysis-2.2.0.md).

### Import and provenance

- Research Workspace import now accepts Excel workbooks (`.xlsx`) in addition to normalized JSON and CSV. `src/app/research/xlsx-import.js` reads the ZIP container and the first worksheet with no third-party dependency, converts it to CSV text, and hands that text to the existing strict importer, which keeps ownership of headers, units, ranges and censoring. Only the first worksheet is read, formulas use cached values, Excel dates are not converted, and the conversion is recorded as an `XLSX_FIRST_WORKSHEET_ONLY` import warning plus `sourceFormat: "xlsx"`. Decompression uses `DecompressionStream("deflate-raw")` (Chrome/Edge 103+, Safari 16.4+, Firefox 113+, Node 21+) and fails with `XLSX_INFLATE_UNAVAILABLE` rather than guessing.
- `data/raw/figshare-bw25113-growth-v1/acquisition.json` is now tracked while the three XLSX payloads stay ignored. `npm run audit:data` requires that manifest, so an untracked copy made a fresh clone fail with a missing-file error; the audit message now names the restore and regeneration commands.

### Profile precision (analysis 2.2.0)

- Raised the analysis engine to `2.2.0`. Profile-likelihood endpoints are now solved with a deterministic bracket-and-bisection refinement instead of being read off a five-point grid. The five-point grid had reported `psiMax` as `±0.345%`; the refined IID interval is `[0.407965, 0.438915]`, `±3.66%`. Nine and eleven grid points still report only `±0.730%` and `±0.856%`, so grid density alone cannot substitute for root refinement. The default eight iterations agree with a twenty-iteration run to `1.0e-6` relative. Evidence: `npm run benchmark:precision`, `docs/parameter-precision.md`.
- Added a random-intercept AR(1) sensitivity interval (`profileErrorModel: "both"`): `phi=0.835`, `lambda=0.122`, ICC `0.109`, mean design effect `15.13`, effective sample size `23.3`. It is anchored at the IID estimate, keeps nuisance reoptimization under IID least squares, and is reported as a sensitivity analysis, not a joint AR(1) refit. It widens and asymmetrically shifts the intervals; it never narrows them.
- Added a `precision` research preset (standard optimizer budget, 11 profile points, root refinement, AR(1) sensitivity) and wired it through the Research Workspace select, Chinese/English copy, CLI usage, replay options, export metadata and tests. `small` and `standard` keep their previous behaviour; `small` remains the default.
- Added `src/analysis/residual-dependence.js` with pure AR(1)/random-intercept covariance summaries, profiled-sigma negative log-likelihood and a deterministic threshold-crossing bisection, plus unit tests.
- The release audit now resolves the recorded preset through `researchWorkflowConfiguration` and compares it with the recorded replay options in both directions. The previous one-directional check could not tell `precision` from `standard`, which share an optimizer budget, so a preset substitution passed. `scripts/tests/release.test.js` "rejects stale preset" covers this.
- Added an external-data model test (`npm run benchmark:external`): five untreated wells from an independent laboratory (CC0) and 12 new conditions from the public BW25113 study, with 48 held-out curves. The 80% band covered 35/48 = 72.9% (95% CI 59.0-83.4%), consistent with the 73.1% simulation; the workflow refused a band in all five 4-curve folds as expected. Documented in [docs/external-model-test.md](./external-model-test.md).
- Added a deterministic prediction-band coverage study (`npm run benchmark:coverage`) with a documented report at [docs/prediction-band-coverage.md](./prediction-band-coverage.md). It is evidence tooling only: no analysis contract, version, or existing result changes.

### Versioned examples and replay

- Regenerated the current `6.2.0` example with the `precision` preset and analysis `2.2.0`. The `5.0.0`, `6.0.0` and `6.1.0` examples are byte-frozen and were not touched; the `6.1.0` pair was restored to its released bytes before regeneration.
- Replay now requires application `6.2.0` and analysis `2.2.0` exactly. Packages produced by `6.1.0` / `2.1.0` are inspect-only under this build, consistent with the existing exact-replay rule; the CLI and browser refuse them with `UNSUPPORTED_SOFTWARE_VERSION` instead of silently recomputing.

## 6.1.0 — 2026-11-26

- Added a shared fit eligibility check: a fit needs at least one more exact, uncensored training observation than its free parameter count. OD least-squares fits also stop when the local prediction Jacobian is rank deficient. These cases return `NOT_IDENTIFIABLE` without estimates, predictions, residuals, or validation metrics.
- Added per-fit convergence, parameter-boundary, σ lower-bound, and profile-likelihood status. Profile refits that fail convergence are `NOT_ASSESSED`; kill `psiMin` uses the −5 log10/h lower limit and does not report a boundary substitute as a point estimate when its profile remains open.
- Added import readiness, fit status, parameter-by-parameter boundary reporting, and status-preserving JSON/CSV exports with application version, settings, and random seeds.
- Marked the transferred parameter set as teaching calibration only and research-fit ineligible.
- Added Node regression references for informative rows in Foerster et al. (2016) supplementary Tables S1/S2 and an algebraic equivalence check for Regoes evaluation. The table fixture does not refit the article's original CFU observations.
- Published the current application / analysis versions as `6.1.0` / `2.1.0`; the teaching scientific core and model remain `2.0.0` / `1.0.0`. `schemas/analysis-run.schema.json` accepts analysis `2.1.0` while keeping the `1.0.0` and `2.0.0` manifest contracts valid. The 6.0.0 generated example remains a historical file and is inspect-only under 6.1.0 replay.

## 6.0.0

See [6.0.0 release notes](./release-notes-6.0.0.md).
