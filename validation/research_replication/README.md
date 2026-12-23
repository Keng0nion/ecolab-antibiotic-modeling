# R07 research replication

From the code root, run with Python dependencies installed:

```sh
PYTHON=python3.12 bash validation/research_replication/run_r07.sh --out /path/to/report/evidence/r07 --workers 8
```

The output path is resolved before the launcher changes into the code root. Set `PYTHON=python3.12` to match the recorded Python 3.12.7 environment; the launcher otherwise uses `python3`. The individual commands below use the same absolute output layout.

The launcher runs the experiments sequentially. Each experiment directory receives a `config.json` and `run.log`; the result JSON also embeds the same run configuration. Timestamps are UTC and hashes cover the listed input files. The launcher stops on the first nonzero exit code. Use the following commands to reproduce a single experiment.

| Experiment and script | Command / defaults | Outputs | Manuscript use |
|---|---|---|---|
| Production aligned (`r06_validation.py`) | `python3.12 validation/research_replication/r06_validation.py --replicates 60 --workers 8 --out <evidence/r07/production-aligned>`; seed 20261226, 21,600 datasets | `r06_trials.csv.gz`, `r06_joint.csv.gz`, `r06_summary.csv`, `r06_per_parameter.csv`, `r06_summary.json` | §4.4; Table 7 coverage and method comparisons |
| Width (`r07_evidence.py width`) | `python3.12 validation/research_replication/r07_evidence.py width --replicates 5 --workers 8 --out <evidence/r07/width>`; seed 20261226. The m checkpoints aggregate valid non-LOD trials only. | `r07_width_trials.csv.gz`, `r07_width_summary.csv`, `r07_width_per_parameter.csv`, `r07_width.json` | §4.4 interval width and parameter-box fractions |
| Mechanism (`r07_evidence.py mechanism`) | `python3.12 validation/research_replication/r07_evidence.py mechanism --trials <production-aligned/r06_trials.csv.gz> --out <evidence/r07/mechanism>`; simulation seed 20261226, representative refit seed 20261240 | `r07_mechanism.json` | §4.4 optimizer and boundary interpretation |
| Tobit LOD (`r07_tobit_lod.py`) | `python3.12 validation/research_replication/r07_tobit_lod.py --replicates 20 --workers 8 --out <evidence/r07/tobit-lod>`; seed 20261226, 8 truths × 5 m values × 20 replicates = 800 datasets | `r07_tobit_lod.json`, `r07_tobit_lod_summary.csv`, `r07_tobit_lod_trials.csv.gz` | §4.4 detection-limit coverage, boundary rate, and dropped groups |
| Tobit coverage extension | Same existing script with `--replicates 100`; seed 20261226. For independent confirmation, analyze only replicate IDs 20–99 (640 datasets per m) and keep original 0–19 baseline separate. | Report evidence: `evidence/r07/tobit-confirmatory/` | Research extension only; confirms undercoverage and is not a changed default. |
| Parameter box (`r07_box_relaxation.py`) | `python3.12 validation/research_replication/r07_box_relaxation.py --stress-problems 240 --replicates 20 --workers 8 --out <evidence/r07/box-relaxation>`; stress seed 20261229, simulation seed 20261226 | `r07_box_relaxation.json`, `r07_box_stress.json`, `r07_box_coverage_trials.csv`, `r07_box_coverage_summary.csv`, `r07_box_real.csv`, `r07_box_real_summary.json` | §4.7 negative result on parameter-box relaxation |
| Wild bootstrap (`r07_wild_bootstrap.py`) | `python3.12 validation/research_replication/r07_wild_bootstrap.py --replicates 10 --B 19 --workers 8 --out <evidence/r07/wild-bootstrap>`; simulation seed 20261226, bootstrap seed 20261231 | `r07_wild_bootstrap.json`, `r07_wild_bootstrap_summary.csv`, `r07_wild_bootstrap_trials.csv` | §4.7 exploratory bootstrap result and cost |
| HC2 wild-bootstrap diagnostic (`r07_wild_hc2_diagnostic.py`) | `python3.12 validation/research_replication/r07_wild_hc2_diagnostic.py`; simulation seed 20261226, bootstrap seed 20261231, 10 replicates per cell, B=99, 80 datasets | See inspection `evidence/r07/wild-hc2-diagnostic/`; exploratory negative result only. HC2-Rademacher and HC2-Mammen did not demonstrate stable coverage improvement. | §4.4 / §5.1 diagnostic, not a production interval |
| Tobit parity (`r07_tobit.py`) | `python3.12 validation/research_replication/r07_tobit.py --out <evidence/r07/tobit-parity>`; Foerster input, 257 concentration rows | `r07_tobit.json`, `r07_tobit_parity.csv` | §4.5 R `censReg` parity and exclusions |
| Real-data application (`r06_real_data.py`) | `python3.12 validation/research_replication/r06_real_data.py --r-slopes validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv --r-drc validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv --out <evidence/real-r06>` | `r06_real_parity.csv`, `r06_real_data.json`, `r06_real_data_detail.json`, fit and published-row tables | §4.5 Foerster applications and independent R comparison |

`r07_pd_extra_check.py` is an optional published-data integrity and boundary check. The recorded run used the public `sunnivas/PDfunction` repository pinned at commit `091da6075b73fc43cda89499e8b683f8db62da0e`; see `evidence/r07/pdfunction-extra/` in the inspection archive. It does not add a software method or alter the Foerster v1 inputs.

The new R07 evidence was generated with Python 3.12.7, NumPy 1.26.4, SciPy 1.13.1, pandas 2.2.2, and pytest 7.4.4. Each `config.json` records the Python, NumPy, SciPy, and pandas versions detected by the launcher, the worker count, UTC start and end times, and the exit code. The Python validation environment requirements are in `validation/requirements.txt`.
