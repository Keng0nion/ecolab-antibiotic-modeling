# Ecolab 6.2.4 release notes

Date: 2026-12-28. Application `6.2.4`; analysis engine `2.2.0`; scientific core `2.0.0`; teaching model `1.0.0`; Python validation program `1.9.0`.

This is an application-level version upgrade that also carries the 6.2.3 code-review remediation round. No equation, parameter default, optimizer, dataset, model implementation or analysis algorithm changed: the analysis engine stays `2.2.0`, the teaching scientific core stays `2.0.0`, the model stays `ecolab.single-population.regoes-logistic@1.0.0`, and the Python validation program stays `1.9.0`. The 6.2.2 first-screen JS improvements (first-screen closure 66 → 23 modules, raw -76.0%; the research controller loads on demand on the first visit to `#/research`) are unchanged.

## What changed since 6.2.3

### Version contract

- **Application version.** The application version advances to `6.2.4`. Replay requires application `6.2.4` and analysis `2.2.0` exactly; packages produced by `6.2.3` are inspect-only and are refused with `UNSUPPORTED_SOFTWARE_VERSION`. The `6.2.3` example pair is byte-frozen and joins the historical set; `historicalArtifacts` grows from 12 to 14. The new `6.2.4` example pair is generated with the `precision` preset.
- **Scientific results unchanged.** The `6.2.4` and `6.2.3` examples differ only in runId and version fields. After normalizing `capability.runId`, the canonical JSON is identical (SHA-256 `a9ce96f4cb05be792067a76e24eca0db3340fc73bc8964e3c458235659d5fd0f`), with 0 differences across 30,860 numeric leaves. `normalized-observation-dataset`, `dataset-split`, `locked-analysis-plan` and `resolved-model-snapshot` have 0 differences.
- **Derived data.** `data/derived/parameter-precision.json` is regenerated with only `generatedFrom.applicationVersion` changing from `6.2.3` to `6.2.4`. `prediction-band-coverage.json`, `external-model-test.json` and `claims-ledger.json` keep their historical baselines.

### 6.2.3 code-review remediation

- **P0-1 paper-number checker.** `validation/paper_number_check.py` is extended from 205 checks at the 6.2.3 release to 1,212 checks. It now covers the M1 same-data benchmarks, M2 Tobit calibration, M4 misspecification study, M3 external search, M5 interval-width experiment, test counts, seeds, paper table numbering and abstract length. The paper-number tests total 55 (56 with the F(1,17) regression).
- **P0-2 M5 interval-width experiment.** A pre-specified experiment on the new replicate block 700–719 (800 datasets per method; seed 20261226; dataset-cluster bootstrap B = 5000, seed 20261232; frozen protocol SHA-256 `fe72d7bd54e567c044917ec163a341dc49c76f0cc8667bb63cfd07bda3e7be8c`, frozen 2026-12-28T03:01:06Z) recorded profile-F 95% interval endpoints, log-widths and parameter-box boundary flags. From baseline to `drop_high_cens_0.75`: marginal coverage 0.8416 → 0.9653; joint coverage 0.5787 → 0.9038; median paired log-width ratio 1.1365 (95% CI 1.1109–1.1664); boundary-touching interval rate 0.3694 → 0.5372; non-boundary coverage 0.9568 (0.9444–0.9680); extra dropped groups 3.15 (5.53/15.47 → 8.68/12.32). The `psiMin` exception is explicit: 96.6% of its intervals touched a boundary, 77.6% spanned the full box, and its non-boundary coverage was 0.5926 (16/27); dataset-level non-boundary coverage was 0.7143 (5/7); the width ratio at m = 40 was 1.5330. The conclusion is that the M2 conclusion replicated and is supported as an informative improvement overall, with the `psiMin` limitation stated.
- **P0-3 manuscript wording.** "Pre-specified" replaces "pre-registered" (the protocol was frozen with hash `675770b1…` at 15:18Z, is not externally registered and is not in the public repository). The abstract is 250 words; "external implementations" replaces wording that could imply independent validation; the [50]/[51] DOIs were verified; the repository URL is visible in the PDF text layer.
- **P1-1/P1-2 test tolerance policy.** `validation/tests/_tol.py` defines 12 named tolerances; 33 test files use 778 named replacements. Three fragile tests were fixed: the optimizer tolerance is 1e-6, one fixture was made non-degenerate, and a singular-information test was added.
- **P1-3 CI macOS arm64 job (attempted, then removed).** A `pinned-baselines` job on `macos-26` (arm64; `macos-14` was retired on 2026-11-02) with Python 3.12.7 and `validation/requirements-lock.txt` was added in R58 and tested in R61. It could not pass on GitHub-hosted runners: the first attempt was cancelled after a 15-minute queue (`The job was not acquired by Runner of type hosted even after multiple attempts`), and the re-run failed the byte-exact pins (`OLS` `40f3d520…` vs baseline `7eb0a039…`; `fit` `37c6d6f9…` vs baseline `99169e39…`) because the PyPI wheels in the lock file (OpenBLAS `0.3.23.dev`) and the recording platform's anaconda build (OpenBLAS `0.3.29`) differ in the last digits; a PyPI-wheel venv on the same macOS arm64 machine reproduced the runner's exact SHAs. The workflow was removed; the byte-exact pin stays gated by `PINNED_ENV` and runs on the recording platform, while CI covers the cross-platform tolerance and structure checks.
- **P1-5 audit:data.** In a public checkout without the raw XLSX, `npm run audit:data` reports `Data audit BLOCKED (not applicable in this public checkout)` and exits 0; `--require-source` remains strict and exits 1.
- **P2 ruff gate.** `ruff.toml`, `validation/tools/ruff_gate.py` and `validation/ruff-baseline.json` record 413 findings under ruff 0.17.8 (388 at R58; updated to the integrated 6.2.4 tree after R55/R57/R59 merged); `.github/workflows/lint-python.yml` runs the gate.
- **P2 documentation.** Seven superseded R-series documents moved to `docs/archive/rounds/` (26 → 33); `docs/INDEX.md` was rewritten; `docs/validation-baselines.md` records the byte-exact and tolerance baselines and the CI matrix.
- **Manuscript.** Version statements are updated to 6.2.4. M5 results are added as Table 10 (overall) and Table 11 (per-parameter); the former Tables 10–16 are renumbered 12–18; Table 12 reports 16 optimisation starts; "Five limits" replaces "Four limits"; the abstract is 250 words. The PDF was rebuilt with Typst 0.15.1 (28 pages).

### Tests

- Version constants, paths and runIds are synced to `6.2.4`; the frozen `6.2.3` example (JSON/MD bytes, scientific SHA-256, `historicalArtifacts`) and its inspect-only replay are covered; the R27 release expectations add `6.2.4`; no assertion is weakened. Test counts are unchanged: Node 1548 tests (1545 passed, 3 skipped) and Python 799 passed.

## Versioned examples and replay

- The current example is `data/examples/ecolab-stage6-research-6.2.4.{json,md}`, generated with the `precision` preset and analysis `2.2.0`; its scientific result canonical SHA-256 is `a9ce96f4cb05be792067a76e24eca0db3340fc73bc8964e3c458235659d5fd0f` (2,479,686 bytes).
- The `5.0.0`, `6.0.0`, `6.1.0`, `6.2.0`, `6.2.1`, `6.2.2` and `6.2.3` example pairs are byte-frozen and are not regenerated. The `6.2.3` pair (`7c7e6999…`, `5711157b…`) joined the frozen set in this release and is hash-checked by `npm run audit:release`.
- Replay requires application `6.2.4` and analysis `2.2.0` exactly. Packages produced by `6.2.3` are inspect-only under this build and are refused with `UNSUPPORTED_SOFTWARE_VERSION` instead of being silently recomputed.

## Verification

- `npm run check:version`: passed; application `6.2.4`, analysis `2.2.0` (`ecolab-research-analysis-v2`), core `2.0.0`, model `1.0.0`.
- `npm run check:syntax`: passed for 303 JavaScript files.
- `npm run build:clean && npm run build:core && npm run build:web && npm run audit:release`: passed for application `6.2.4`; `preset=precision`, scientific replay matched; scientific SHA-256 `a9ce96f4cb05be792067a76e24eca0db3340fc73bc8964e3c458235659d5fd0f`; 180-file manifest SHA-256 `6a3a22228e792be287b0c9f51e02049846785205d80b8f11a167b170bb8e17cc`; 126 Markdown files checked.
- Node 20.19.0 `npm test`: **1548 tests: 1545 passed, 0 failed, 0 cancelled, 3 skipped** (685.48 s).
- `pytest validation -q` (system Python 3.12 / numpy 1.26.4 / scipy 1.13.1): **799 passed**, 5 warnings (179.09 s).
- `validation/paper_number_check.py --self-check` and the full check against the `evidence/r6.2.3/` tree: **1,212 OK / 0 FAIL**; `all manuscript number checks passed`.
- Typst 0.15.1 `main.pdf`: 28 pages; no `6.2.1`, `6.2.2`, `1.5.0` or `Figure 8`; one `[待作者提供]` placeholder (archival DOI); the manuscript records the release tag `v6.2.4` and the final commit of the public main branch. The manuscript PDF is local and its SHA-256 is recorded in the delivery record.

## Boundaries

- This release changes the application version contract, versioned examples, review-remediation code/tests/documentation and manuscript version/wording. It does not change the scientific core, analysis engine, model, datasets, parameter defaults, model equations or analysis algorithms.
- Software tests still cannot establish experimental generalisation, confidence coverage or clinical effectiveness. See [limitations.md](./limitations.md).
- The manuscript remains local; it records the release tag (`v6.2.4`) and the final commit of the public main branch, while the archival DOI remains `[待作者提供]`.
