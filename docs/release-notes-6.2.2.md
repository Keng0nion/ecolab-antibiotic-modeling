# Ecolab 6.2.2 release notes

Date: 2026-12-25. Application `6.2.2`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`.

This is an application-level release. No equation, parameter default, optimizer, dataset or analysis result changed: the analysis engine stays `2.2.0`, the teaching scientific core stays `2.0.0`, and the model stays `ecolab.single-population.regoes-logistic@1.0.0`.

## What is new since 6.2.1

- **Direct analysis imports (B4).** `src/app/research/controller.js` and `src/app/research/dataset-loader.js` no longer import the `analysis/index.js` barrel. They import `DATASET_IMPORT_LIMITS` directly from `analysis/dataset-import.js` and `sha256Hex` directly from `analysis/fingerprint.js`. The first-screen JS closure drops from 66 to 33 modules: raw 1,141,706 → 509,285 B (-55.4%), gzip 303,881 → 135,206 B (-55.5%), brotli 259,345 → 113,761 B (-56.1%).
- **Lazy-loaded research controller.** `src/app/main.js` loads `research/controller.js` on the first visit to `#/research` instead of at startup. A placeholder shell shows a loading status, restores focus to the research heading when the controller renders, guards against route changes during loading, uses dedicated research error messages, disables save/restore while loading, and deduplicates concurrent `enter()` calls. The first-screen closure drops to 23 modules: raw 273,777 B (-76.0%), gzip 75,891 B (-75.0%), brotli 62,815 B (-75.8%). Entering `#/research` adds 10 JS requests. `dist/web` still contains all 71 JS files (1,180,104 B raw, +3,956 B); the gain is in first-screen network, parse and execution cost, not total dist bytes.
- **Version contract.** The application version advances to `6.2.2`. Replay requires application `6.2.2` and analysis `2.2.0` exactly; packages produced by `6.2.1` are inspect-only and are refused with `UNSUPPORTED_SOFTWARE_VERSION`. The `6.2.1` example pair is byte-frozen and joins the historical set; `historicalArtifacts` grows from 8 to 10. The new `6.2.2` example pair is generated with the `precision` preset.
- **Scientific results unchanged.** The `6.2.2` and `6.2.1` examples differ only in runId and version fields. After normalizing `capability.runId`, the canonical JSON is identical (SHA-256 `b0f3fbdab46a836fe7fa33af6a65536108bfb27bdf9a159ebd5bb3ebbcfbee1e`), with 0 differences across 30,860 numeric leaves. `normalized-observation-dataset`, `dataset-split`, `locked-analysis-plan` and `resolved-model-snapshot` have 0 differences.
- **Derived data.** `data/derived/parameter-precision.json` is regenerated with only `generatedFrom.applicationVersion` changing from `6.2.1` to `6.2.2`. `prediction-band-coverage.json`, `external-model-test.json` and `claims-ledger.json` keep their `6.2.1` historical baselines.

## Versioned examples and replay

- The current example is `data/examples/ecolab-stage6-research-6.2.2.{json,md}`, generated with the `precision` preset and analysis `2.2.0`.
- The `5.0.0`, `6.0.0`, `6.1.0`, `6.2.0` and `6.2.1` example pairs are byte-frozen and are not regenerated. The `6.2.1` pair (`49767b0f…`, `0f97c872…`) joined the frozen set in this release and is hash-checked by `npm run audit:release`.
- Replay requires application `6.2.2` and analysis `2.2.0` exactly. Packages produced by `6.2.1` are inspect-only under this build and are refused with `UNSUPPORTED_SOFTWARE_VERSION` instead of being silently recomputed.

## Verification

- Node 20.19.0 `npm test` (run before the final rebase onto `main`): 987 tests, 980 passed, 3 failed, 2 cancelled, 2 skipped. The 3 failures and 2 cancellations are all `scripts/tests/release.test.js` hitting its 600 s timeout under load 270; the same file passed in `npm run test:release` (92/92) during `build:public`.
- `npm run build:public` (run before the final rebase onto `main`): passed, including `test:release` (92 tests), core/web builds and `audit:release` (94 Markdown files, scientific SHA-256 `c026c4a6ad467bd97e7622fd6ae0d381c3c0706bde301a4f967923a93889c337`, 180-file manifest).
- `npm run check:reproducible`: passed; two clean temporary builds are byte-for-byte identical across 180 files.
- `pytest validation/tests -q` (rerun after rebase onto `main @ efc75b9`): numpy 2.5.5 venv / scipy 1.18.1 on macOS: 706 passed, 1 failed, 4 skipped; the single failure is R15 `test_tobit_slope_sandwich_matches_numerical_score_formula` (local L-BFGS-B returns ABNORMAL under scipy 1.18.1; the test passes on Linux CI). System Python (numpy 1.26.4 / scipy 1.13.1): 711 passed, 0 failed. Includes R10/R13/R19/R14/R15/R18/R20/R22/R23/R24/R25/R26/R27/R28/R29/R30/R31/R32/R33 and other merged rounds.
- `paper_number_check.py --root <R07 evidence package>`: passed.
- Headless Chrome lazy-load smoke: 6 checks passed; initial `#/learn` makes 24 JS requests and does not request `controller.js`; navigating to `#/research` adds 10 requests; a fresh deep link makes 34 requests; no console or page errors.
- Startup Chrome smoke: normal, storage-disabled and boot-watchdog assertions passed (run before the rebase onto R10).

## Distribution

- A `dist` archive is attached to the GitHub release. It contains `dist/core` (the CLI and scientific core) and `dist/web` (the static browser application), both produced by `npm run build:public` and verified by `npm run audit:release`.
- The browser application is also served from GitHub Pages at <https://keng0nion.github.io/ecolab-antibiotic-modeling/>.

## Boundaries

- This release changes application packaging, first-screen loading and the application version contract. It does not change the scientific core, analysis engine, model, datasets, parameter defaults or paper conclusions.
- Software tests still cannot establish experimental generalisation, confidence coverage or clinical effectiveness. See [limitations.md](./limitations.md).
- The paper in `paper/` still refers to `EcoLab 6.2.1`; updating the manuscript version wording and rebuilding the PDF is a separate decision.
