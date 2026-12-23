== Summary of validation results

Validation supports the numerical implementation and identifies limits that matter for inference. The analytic population solution agreed with DOP853 within $1.51 times 10^(-12)$ log10 units, and JavaScript and Python population trajectories agreed within $4.44 times 10^(-15)$ log10 units. The production-aligned study placed adaptive empirical-Bayes F coverage between 0.942 and 0.951 under the $F(1,17)$ reference. Tobit improved fit availability under left-censoring but its coverage remained below 0.95 and was conditional on retaining groups. Foerster-data comparisons agreed closely with independent R fits; the one-dataset SciPy result is a consistency check sharing stage-one slopes, not independent validation. The unresolved source provenance of 16 derived groups and the BW25113 input limits external generalisation.

#[#set text(size: 8.6pt)
#figure(table(columns: (1.45fr, 4.1fr), stroke: none, align: (left, left), inset: (x: 4pt, y: 2.4pt),
  table.hline(stroke: 0.9pt), [Validation dimension], [Verified result], table.hline(stroke: 0.5pt),
  [Numerical accuracy], [Analytic vs DOP853: $1.51 times 10^(-12)$ log10; JavaScript vs Python population trajectories: $4.44 times 10^(-15)$ log10; one-dataset SciPy OLS consistency check: $8.96 times 10^(-9)$ maximum relative parameter difference; shared stage-one slopes],
  [Parameter recovery], [1,200/1,200 fits completed; the narrow high-noise design had 83 boundary datasets and $psi_min$ RMSE 8.87],
  [Primary coverage], [1,800 datasets; at m=5 pooled F coverage was 0.9497 for OLS, 0.8683 for estimated-variance WLS and 0.9608 for adaptive shrinkage],
  [Production-aligned coverage], [21,600 datasets and 432,000 parameter records; adaptive-eb F coverage was 0.9423 to 0.9510 and joint F coverage was 0.8344 to 0.8539. In 17 extreme solutions from this simulation, 100 to 200 extra starts improved relative SSE by at most $1.03 times 10^(-12)$],
  [Detection-limit simulation], [Baseline 800 datasets; adaptive-eb coverage 0.841 to 0.897. Non-overlapping replicate-ID extension: 640 datasets per m, coverage 0.817 to 0.896 with dataset-level MC intervals below 0.95; coverage is conditional on retained groups],
  [Interval pilot], [24 datasets and 672 records; endpoint residual at most $6.55 times 10^(-6)$; the sample is too small to establish interval calibration],
  [Foerster applications], [23 files/2,056 observations; 246 stage-one groups matched R; PDfunction audit: 80 TXT files, 64 duplicates, one unique CX2 stress case at $psi_min$ bound],
  [Unresolved data provenance], [Sixteen derived A: groups lack identified source publications and raw files; the local BW25113 dataset also lacks resolved provenance and redistribution terms],
  [Parameter-box stress], [Widening the box raised stress failures from 0% to 5.4% and relative RMSE to values from 5.92 to 31.34; the marginal-coverage difference was at most 0.00156],
  [Wild-bootstrap prototypes], [Original $B = 19$ pilot: calibrated joint coverage 0.475 to 0.638 vs standard 0.738 to 0.825. HC2 $B = 99$: marginal coverage 0.878 (Rademacher) and 0.919 (Mammen), vs standard 0.919; no stable improvement],
  [Software and reproducibility], [Python suite: 233 passed; the finite-sample F regression and positive and negative numerical evidence checks are covered],
  table.hline(stroke: 0.9pt)), caption: [Table 13. Summary of numerical, statistical and software validation results.])]
