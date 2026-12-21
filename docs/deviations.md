# Deviations and errata

## D-01 (pre-freeze, user-approved): R06 naive-LOD baseline 0.373 → ~0.21
The R07/CHANGES text quoted the R06 naive-LOD adaptive-eb F coverage as 0.373. Independent
recomputation from `r06_trials.csv.gz` shows 0.373 is the unweighted mean over m=5..40
including m=5, where only 40/1920 parameter rows were valid (2.08%) and coverage was
recorded as 1.000. Excluding m=5 (valid-only, m=8..40), the stored R06 threshold gives
0.2165; the corrected F(1,17) threshold gives 0.2129. Per user instruction on
2026-12-21, the baseline is quoted as **≈0.21** in this project's reports and manuscript.
This narrows nothing; it corrects an upward-biased baseline.

## D-02 (pre-freeze): confirmation set unavailable
No eligible external confirmation dataset was obtained before freeze. Details and search
log are in `work/workdir/02-data-registry/`. All real-data analyses are development-set
analyses; the paper claim is limited to simulation + N. gonorrhoeae development data.
The sealed folder remains empty. This is a scope limitation, not a protocol change.

## D-03 (pre-freeze): no one-stage baseline
A one-stage joint-likelihood baseline was not implemented; comparative claims are limited
to the two-stage family (planned in section 1 of the analysis plan).

## D-04 (pre-freeze): m=5/12 confirmation grid and exploratory regimes
The confirmation grid uses m ∈ {5,12} and six regimes rather than all m and all nine R06
regimes; the remaining m/regimes and the semi-synthetic/misspecification cells are
exploratory with 200 replicates. Rationale: compute budget for 1000-replicate
confirmation cells within one session.

## D-05 (pre-freeze, compute budget): confirmation replicates 1000 → 500 per cell
Pilot timing on the available machine (8 workers, single-threaded BLAS) measured about
0.86 core-s per dataset (five methods, full production fit and profile-F statistics).
The full 36-cell × 1000-replicate grid would require roughly 1.7–2 h and risked an
unfinished session. The confirmation grid was therefore run with **500 replicates per
cell** (MCSE at p=0.95 = 0.0098; Wilson intervals reported), with all 36 cells and the
same six regimes. The pilot (50 replicates/cell) was used only for timing and crash
detection. This is a precision reduction, not a change of criteria; no result was used
to choose the sample size. Remaining exploratory regimes use 200 replicates.
