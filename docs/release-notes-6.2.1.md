# Ecolab 6.2.1 release notes

Date: 2026-12-02. Application `6.2.1`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`.

This is an application-level release. No equation, parameter default, optimizer, dataset or analysis result changed: the analysis engine stays `2.2.0`, the teaching scientific core stays `2.0.0`, and the model stays `ecolab.single-population.regoes-logistic@1.0.0`.

## What is new since 6.2.0

- **Independent Python validation program.** `validation/` re-implements the scientific core from the equations in NumPy/SciPy, deliberately using different optimizers from the browser build: multi-start L-BFGS-B instead of differential evolution plus Nelder–Mead. It runs four stages — numerical benchmarks, profile-likelihood checks, simulated parameter recovery, and D-optimal experimental design — and compares every result against the JavaScript implementation. Cross-language agreement is far tighter than the pass/fail tolerances: analytic versus DOP853 integration agrees to `1.5e-12` log10 units, and the Python trajectory versus the JavaScript CLI trajectory agrees to `4.4e-15` log10 units with a growth-rate difference of exactly zero.
- **A reproducible finding about profile endpoints.** Grid interpolation alone narrows the interval by roughly an order of magnitude: on the real dataset the five-point grid reports `psiMax` as `±0.35%` while root refinement gives `±3.7%`; on synthetic data grid-only coverage is `5/24` against `22/24` with refinement. This reproduces, independently and in another language, the behaviour described in the 6.2.0 notes.
- **Residual autocorrelation is quantified, not assumed away.** The real residuals show lag-1 autocorrelation `0.78` and a Durbin–Watson statistic of `0.39`, so the IID profile intervals are optimistic. The validation report states this explicitly rather than presenting the intervals as coverage guarantees.
- **Repository scope.** Agent scaffolding (`AGENTS.md`, `docs/superpowers/`) and the BW25113 replication experiment directory, including its 3326-word IB IA report, were removed. The repository now contains only the application, its data, its documentation and the validation program.

## Versioned examples and replay

- The current example is `data/examples/ecolab-stage6-research-6.2.1.{json,md}`, generated with the `precision` preset and analysis `2.2.0`.
- The `5.0.0`, `6.0.0`, `6.1.0` and `6.2.0` example pairs are byte-frozen and are not regenerated. The `6.2.0` pair (`4648e4ce…`, `833a0816…`) joined the frozen set in this release and is now hash-checked by `npm run audit:release`.
- Replay requires application `6.2.1` and analysis `2.2.0` exactly. Packages produced by `6.2.0` are inspect-only under this build and are refused with `UNSUPPORTED_SOFTWARE_VERSION` instead of being silently recomputed. This is the same exact-replay rule that applied to `6.1.0` packages under 6.2.0.

## Distribution

- A `dist` archive is attached to the GitHub release. It contains `dist/core` (the CLI and scientific core) and `dist/web` (the static browser application), both produced by `npm run build:public` and verified by `npm run audit:release`.
- The browser application is also served from GitHub Pages at <https://keng0nion.github.io/ecolab-antibiotic-modeling/>.

## Boundaries

- The Python program is a cross-language numerical check. It does not add biological validation, does not widen any claim about strain or culture-condition matching, and does not turn profile intervals into coverage guarantees.
- Software tests still cannot establish experimental generalisation, confidence coverage or clinical effectiveness. See [limitations.md](./limitations.md).
- The Python program requires NumPy, SciPy and pytest; the browser application continues to have no third-party runtime dependency.
