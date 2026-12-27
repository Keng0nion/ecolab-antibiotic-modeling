# Archived `expanded_coverage*.py` scripts

Historical R03 research-replication scripts kept verbatim for reproducibility of the
R03.1–R03.5 reports.  They are **not** the current validation path.

| File | Round | Status | Design (seed) | Result document |
| --- | --- | --- | --- | --- |
| `expanded_coverage.py` | R03.1 | superseded, archived | 4 truths × m∈{5,8,12,20} × 2 regimes × 150 = 4 800 (20261220) | `docs/archive/rounds/R03.1-upgrade.md` |
| `expanded_coverage_v2.py` | R03.2 | superseded, archived | 5 truths × m∈{5,8,12,20,30} × 2 regimes × 200 = 10 000 (20261222) | `docs/archive/rounds/R03.2-upgrade.md` |
| `expanded_coverage_v3.py` | R03.3 | superseded, archived | 6 truths × m∈{5,8,12,20,30,40} × 3 regimes × 150 = 16 200 (20261223) | `docs/archive/rounds/R03.3-upgrade.md` |
| `expanded_coverage_v4.py` | R03.4 | superseded, archived | 8 truths × m∈{5,8,12,20,30,40,60} × 4 regimes × 200 = 44 800 (20261224) | `docs/archive/rounds/R03.4-upgrade.md` |
| `../expanded_coverage_v5.py` | R03.5 | **current among this family**, kept in place | 6 truths × m∈{5,8,12,20,30,40} × 4 regimes × 150 = 21 600 (20261225) | `docs/archive/rounds/R04-optimization.md` |

## Why these four were archived

- `expanded_coverage_v5.py` is the latest and only script of the family that validates the
  R04 limma-style `adaptive-eb` engine; v1–v4 are superseded by it and by the
  production-aligned R05/R06 scripts (`r05_validation.py`, `r06_validation.py`).
- v1–v4 re-implement the fitter instead of calling `fit_two_stage` / `profile_f_statistics`
  (R05 review item 7); their results remain historical evidence and are cited in the
  R03.x/R04 documents.  They are retained, not deleted, and can still be run from this
  directory.
- `validation/tests/test_r03_upgrade.py` imports `weights_for` from
  `validation.research_replication.archive.expanded_coverage`; the function and assertion
  are unchanged.
- No result file was deleted or moved by this archive step.

## Running an archived script

```bash
# from the repository root (the scripts add the repository root and parent directory to sys.path)
python validation/research_replication/archive/expanded_coverage.py --replicates 150 --out <dir>
```

Each script writes per-cell checkpoints under `<out>/expanded*_cells/` and merged
`expanded*_trials.csv`, `expanded*_summary.csv`, `expanded*_summary.json` — identical to
the original behaviour.
