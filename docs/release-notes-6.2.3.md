# Ecolab 6.2.3 release notes

Date: 2026-12-27. Application `6.2.3`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`.

This is an application-level version upgrade. No equation, parameter default, optimizer, dataset, source logic or analysis result changed: the analysis engine stays `2.2.0`, the teaching scientific core stays `2.0.0`, and the model stays `ecolab.single-population.regoes-logistic@1.0.0`. The 6.2.2 first-screen JS improvements (first-screen closure 66 → 23 modules, raw -76.0%; the research controller loads on demand on the first visit to `#/research`) are unchanged.

## What changed since 6.2.2

- **Version contract.** The application version advances to `6.2.3`. Replay requires application `6.2.3` and analysis `2.2.0` exactly; packages produced by `6.2.2` are inspect-only and are refused with `UNSUPPORTED_SOFTWARE_VERSION`. The `6.2.2` example pair is byte-frozen and joins the historical set; `historicalArtifacts` grows from 10 to 12. The new `6.2.3` example pair is generated with the `precision` preset.
- **Scientific results unchanged.** The `6.2.3` and `6.2.2` examples differ only in runId and version fields. After normalizing `capability.runId`, the canonical JSON is identical (SHA-256 `cb5bb9a7cfa9f1365d7502fd722ecfeee7fab74dcfd88a2f916c8de13a286411`), with 0 differences across 30,860 numeric leaves. `normalized-observation-dataset`, `dataset-split`, `locked-analysis-plan` and `resolved-model-snapshot` have 0 differences.
- **Derived data.** `data/derived/parameter-precision.json` is regenerated with only `generatedFrom.applicationVersion` changing from `6.2.2` to `6.2.3`. `prediction-band-coverage.json`, `external-model-test.json` and `claims-ledger.json` keep their historical baselines.
- **Tests.** Version constants, paths and runIds are synced to `6.2.3`; the frozen `6.2.2` example and its inspect-only replay are covered by new tests; no assertion is weakened.

## Versioned examples and replay

- The current example is `data/examples/ecolab-stage6-research-6.2.3.{json,md}`, generated with the `precision` preset and analysis `2.2.0`.
- The `5.0.0`, `6.0.0`, `6.1.0`, `6.2.0`, `6.2.1` and `6.2.2` example pairs are byte-frozen and are not regenerated. The `6.2.2` pair (`b3136c3e…`, `fce5e989…`) joined the frozen set in this release and is hash-checked by `npm run audit:release`.
- Replay requires application `6.2.3` and analysis `2.2.0` exactly. Packages produced by `6.2.2` are inspect-only under this build and are refused with `UNSUPPORTED_SOFTWARE_VERSION` instead of being silently recomputed.

## Verification

- `npm run check:version`: passed; application `6.2.3`, analysis `2.2.0` (`ecolab-research-analysis-v2`), core `2.0.0`, model `1.0.0`.
- `npm run check:syntax`: passed for 303 JavaScript files.
- `npm run audit:release` (after `build-core.js` + `build-web.js`, rerun after the rebase onto `main @ 11888d8`): passed for application `6.2.3`; `preset=precision`, scientific replay matched; scientific SHA-256 `d4432abc133772715b75b69e69af5b3cd70c31583c4764b5b1a3bcd33bddfda2`; 180-file manifest SHA-256 `9936d8005da2ba71918473f84b32356bd20f1334756e44109c2419c5bcb8f7ce`; 119 Markdown files checked.
- Node 20.19.0 `npm test` (run before the final rebase onto `main @ 11888d8`; the rebase only added Python validation tests, docs and research-audit scripts): **1546 tests: 1543 passed, 0 failed, 0 cancelled, 3 skipped** (505.82 s, concurrency 4, 181 files, 19 shard jobs). `data/derived/coverage-baseline.json` `expectedTests` raised 1061 → 1546 to match the actual suite count (the two new frozen-6.2.2 tests included). The CI coverage job on the rebased head passed.
- `pytest validation -q` (system Python 3.12 / numpy 1.26.4 / scipy 1.13.1, run after the rebase onto `main @ 11888d8`): **754 passed, 1 skipped**, 5 warnings (240.72 s).

## Distribution

- A `dist` archive is attached to the GitHub release. It contains `dist/core` (the CLI and scientific core) and `dist/web` (the static browser application), both produced by `npm run build:public` and verified by `npm run audit:release`.
- The browser application is also served from GitHub Pages at <https://keng0nion.github.io/ecolab-antibiotic-modeling/>.

## Boundaries

- This release changes only the application version contract, versioned examples, documentation and tests. It does not change the scientific core, analysis engine, model, datasets, parameter defaults, source logic or paper conclusions.
- Software tests still cannot establish experimental generalisation, confidence coverage or clinical effectiveness. See [limitations.md](./limitations.md).
- The paper in `paper/` still refers to `EcoLab 6.2.1`; updating the manuscript version wording and rebuilding the PDF is a separate decision.
