# Analysis plan — two-stage Regoes engine: statistical performance and boundaries

Status: pre-specified and frozen before any confirmation-set fit (2026-12-21, JST). Tags `analysis-frozen` and `analysis-frozen-v2` mark the frozen plan versions. No external timestamp registry (e.g. OSF) was used; this is not external pre-registration.
Author: Kengo Kubota.
Date: 2026-12-21 (JST).

## 0. Scope and claim language

This is an in-vitro statistical-performance evaluation of the two-stage Regoes engine.
We do **not** claim that the engine is "proven reliable" or that the model is "validated".
We ask: *under which data-generating conditions do the point estimates, profile-F
intervals, robust mHK intervals and simultaneous intervals have adequate frequentist
performance, and where do they fail?* Negative findings (under-coverage, wide ψmin
intervals, low joint coverage, Tobit censoring shortfall) are primary results.

No clinical dose, efficacy or resistance prediction is made. All simulation truths are
in log10 CFU/mL per hour for ψmax/ψmin, dimensionless κ, and mg/L for zMIC.

## 1. Estimands and methods

Parameters: ψmax, ψmin, κ, zMIC (natural scale); 95% intervals for each. Methods are the
five engine methods (`OLS`, `WLS`, `fixed`, `adaptive`, `adaptive-eb`) plus the optional
Tobit stage-one path (`--censoring tobit`) for left-censored regimes. `WLS` uses known
stage-one variances in simulation as the reference weighted fit; in real data it uses
estimated variances. Fixed shrinkage λ=0.5, adaptive moment shrinkage, adaptive-eb
robust empirical Bayes (Smyth 2004; Phipson et al. 2016).

A one-stage joint likelihood baseline was **not** implemented in this cycle; therefore
all comparative claims are limited to **comparisons within the two-stage family** and to
absolute coverage against the nominal 0.95 level. This limitation is stated in the paper.

## 2. Success / failure criteria (fixed before confirmation runs)

For each cell (truth × m × regime × method × parameter):
- Coverage: Wilson 95% interval around C/V. "Consistent with nominal" if
  |coverage − 0.95| ≤ 2×MCSE; "clear under-coverage" if < 0.93; "conservative" if > 0.97.
- Valid-fit rate: proportion of datasets with successful convergence and finite
  intervals. Coverage is a primary conclusion only when valid-fit rate ≥ 0.95;
  otherwise it is reported separately and flagged.
- Joint coverage (all four parameters in the same dataset) is reported separately and
  never pooled with marginal coverage.
- Informativeness: median log interval width, fraction of parameter-box width, and
  proportion of interval endpoints touching a box bound. High boundary touching is not
  positive evidence for coverage.
- Also reported: bias, RMSE in original units, relative RMSE, boundary rate, failure
  rate, mean shrinkage, mean dropped groups (Tobit).

## 3. Simulation study (ADEMP)

### Aims
A1. Quantify marginal and joint coverage of profile-F, mHK and simultaneous intervals
for the five methods under correctly specified and misspecified trajectories.
A2. Quantify the effect of left-censoring at 100 CFU/mL and whether the optional Tobit
stage one restores coverage.
A3. Quantify weak identifiability of ψmin and κ (relative RMSE, boundary solutions).
A4. Compare methods on the same datasets (paired by dataset).

### Data-generating mechanisms
Inherited from R06 (`r06_validation.py`), verified by re-reading the code:
- G = 21 independent concentration groups; concentrations X = 0 plus 20 log-spaced
  values 0.03–30 mg/L; each group has m time points on [0,1] h.
- Truths (primary three): S1 (0.4, −1.2, 1.4, 1.0), S2 (0.25, −0.6, 0.8, 1.5),
  S3 (0.65, −2.0, 2.5, 0.7). Additional R06 truths (S4–S8) are used only in exploratory
  semi-synthetic checks.
- Error structure: log10 CFU = 2 + ψ(c)·t + ε·0.08·rel·scale·sqrt(Sxx), with
  rel = [0.5,1,2] repeated; m points, OLS stage one.
- Confirmation regimes (1000 replicates per cell):
  `design` (correct), `hetero` (lognormal group scale sd 0.35), `tau` (group slope
  perturbation N(0,0.04)), `contam` (one random group slope +0.30), `lod_naive`
  (clamp at 2.0 log10, OLS stage one) and `lod_tobit` (same censored data, Tobit stage
  one, unbounded groups dropped). m ∈ {5, 12}. Total 3×2×6×1000 = 36 000 datasets.
- Exploratory regimes (200 replicates, clearly labelled exploratory, not primary):
  biphasic kill, regrowth, heavy-tailed errors (t3), semi-synthetic calibrated to
  Foerster fits (parameter estimates and residual scale from development data).
- Seeds: root seed 20261221, derived with `numpy.random.SeedSequence([20261221, ...])`;
  each cell/rep has a deterministic child seed; checkpoint per cell for resumption.

### Performance measures
Coverage (C/V, C/N), Wilson interval, MCSE, bias, RMSE, relative RMSE, boundary rate,
valid-fit rate, median log width, box-width fraction, endpoint-at-bound rate, joint
coverage; paired method differences at the dataset level.

### Replicates and budget
- Confirmation cells: 1000 replicates each (MCSE ≤ 0.0069 at p=0.95).
- Pilot ≤5% (50 replicates per cell) used only for timing/crash detection, not for
  changing criteria.
- Exploratory cells: 200 replicates, labelled exploratory and excluded from primary
  claims.

## 4. Real data (truth unknown; no coverage claims)

- **Development set**: Foerster et al. (2016) N. gonorrhoeae, 23 files, 9 antibiotics.
  Already used for engine development (R03–R07), so it is **not** a confirmation set.
  Analyses: stage-one parity with R `censReg` slopes, point-estimate reproduction of
  published parameters ("复现度", not coverage), leave-one-concentration-out prediction,
  and box-boundary diagnostics. Report separately from any confirmation data.
- **Confirmation set**: none available at freeze. Searches (Zenodo, Figshare, Dryad,
  DataCite, Europe PMC, PLOS, GitHub) found no E. coli raw CFU time-kill dataset with
  ≥5 concentrations and ≥3 time points; the fallback P. aeruginosa meropenem dataset
  (10.57745/7UWQXI) was inaccessible (repository HTTP 503). `confirm-sealed/` is empty.
  No confirmation-set response values were inspected. If a dataset becomes available,
  it will be analysed under this same plan and the tag `analysis-frozen-v2`.

## 5. Multiplicity and reporting
All cells, including failures and under-covering regimes, are reported. Any analysis not
listed here is labelled exploratory. Tables include N, V, C, C/V, C/N and Wilson bounds.

## 6. Independent recomputation (section F)
`validation/research_replication/independent_recompute.py` and
`validation/tests/test_independent_recompute.py` independently recompute:
threshold df G−4 and F(1,G−4), the R06 F(1,m−4) defect, Wilson intervals, MCSE, C/V and
C/N, joint coverage, and stage-one slopes/variances (against SciPy/NumPy). Every summary
table is cross-checked once against this route.

## 7. Deviations
Recorded in `docs/deviations.md`; fixes after freeze require a new commit and tag
`analysis-frozen-v2`, with affected results named.
