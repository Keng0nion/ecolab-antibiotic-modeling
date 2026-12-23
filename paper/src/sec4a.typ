= Experimental design and validation results

== Data sources and experimental design

The recorded runs used an 8-core arm64 macOS workstation. R07 simulations, including the production-aligned experiment and its associated mechanism diagnostics, and the Python regression suite used Python 3.12.7, NumPy 1.26.4, SciPy 1.13.1 and pandas 2.2.2; the Python suite used pytest 7.4.4. The JavaScript suite used Node.js 20.19.0. The archived primary 1,800-dataset simulation, 1,200-run parameter-recovery study, 9,000-model optimisation audit and earlier numerical-accuracy run used Python 3.13.12, NumPy 2.5.5 and SciPy 1.18.1, as recorded in the earlier validation manifest. The production-aligned results in Table 7 were rerun in the Python 3.12.7 environment; the matching run configuration records seed 20261226, 60 replicates and eight workers. The R06 real-data parity run separately records Python 3.12.7. The primary coverage simulation used 21 groups, concentrations at zero and 20 geometric points from 0.03 to 30 mg/L, $m in {5, 12}$, three truth sets, seed 20261219 and 300 replicates per cell: 1,800 datasets and 36,000 records. Parameter recovery used 12 direct growth-rate observations in wide and narrow designs (seed 20261202, 1,200 runs). A separate interval pilot used seed 20261211. The data comprise 23 N. gonorrhoeae time-kill files from Foerster et al. [8] (2,056 observations, 130 left-censored), six groups derived from those files, 16 groups of unresolved provenance, and a local BW25113 E. coli dataset whose provenance and redistribution terms remain unresolved.

#figure(table(columns: (1.5fr, 0.7fr, 3.6fr), stroke: none, align: (left, center, left), inset: (x: 4pt, y: 2.4pt),
  table.hline(stroke: 0.9pt), [Test], [Count], [Result], table.hline(stroke: 0.5pt),
  [Node full suite], [988], [988 passed, 0 failed, 0 skipped on Node.js 20.19.0; 311.3 s],
  [Python full suite], [233], [233 passed on Python 3.12.7; 211.1 s],
  [Python paper-number and F-df checks], [4], [Positive and negative checker tests plus the m=5/m=40 F(1,17) regression passed],
  [Source checks], [3], [check:version, check:syntax and audit:data exited 0 on Node.js 20.19.0],
  table.hline(stroke: 0.9pt)), caption: [Table 1. Software tests and source checks run for this revision.])

== Numerical accuracy validation

Accuracy was checked against DOP853, between JavaScript and Python, across the three call paths, against R and on real data (Table 2). A separately coded SciPy OLS fit, using SciPy and NumPy [42, 43], on one dataset agreed within $8.96 times 10^(-9)$ in relative parameter terms and $3.93 times 10^(-16)$ in SSE; it reused the stage-one slopes and is a numerical consistency check, not independent validation. R implementations agreed to $2.2 times 10^(-9)$ for `limma`, $6.0 times 10^(-14)$ for `metafor`, $3.4 times 10^(-9)$ for HC3 and mHK factors, $6.4 times 10^(-8)$ for `nls` point estimates with profile endpoints at $2.4 times 10^(-4)$, and $3.3 times 10^(-5)$ for `drc` (Table 2). On Foerster file `22_3_2015_WT_CX.txt`, replacing the $t = 0$ counts and dilution by the file's geometric mean shifted the stage-one slope by 0.0144 or 0.0094; the gap is a preprocessing convention.

#[#set text(size: 8.6pt)
#figure(table(columns: (1.75fr, 1.25fr, 0.75fr, 2.5fr), stroke: none, align: (left, center, center, left), inset: (x: 4pt, y: 2.2pt),
  table.hline(stroke: 0.9pt), [Comparison], [Deviation], [Criterion], [Remark], table.hline(stroke: 0.5pt),
  [Analytic vs DOP853], [$1.51 times 10^(-12)$ log10], [$<= 10^(-8)$], [Piecewise closed form vs high-precision integrator],
  [Composition invariance], [$8.44 times 10^(-15)$ log10], [$<= 10^(-9)$], [State unchanged by composition order],
  [Boundary semantics], [0 log10], [continuous], [No jump at concentration steps],
  [PD function invariants], [$1.32 times 10^(-8)$], [definition and limits], [$psi(0)=psi_max$, $psi(z_"MIC")=0$, high concentration tends to $psi_min$],
  [OD observation layer], [$6.51 times 10^(-18)$ SSE], [$<= 10^(-8)$], [Analytic profile and direct fit agree in parameter difference],
  [Log-odds vs fractional form], [$1.78 times 10^(-15)$ log10], [$<= 10^(-10)$], [Two parameterisations equivalent],
  [Closed form vs stepping], [$1.78 times 10^(-15)$ log10], [$<= 10^(-10)$], [Constant-concentration segments match stepping],
  [JavaScript vs Python], [$4.44 times 10^(-15)$ log10], [$<= 10^(-10)$], [Population deviation; rate deviation 0],
  [SciPy OLS consistency check], [$8.96 times 10^(-9)$], [relative], [One dataset; shares stage-one slopes; SSE relative difference $3.93 times 10^(-16)$],
  [R limma fitFDistRobustly], [$2.2 times 10^(-9)$], [relative], [Scale; $"df"_2$ $7.1 times 10^(-8)$, $"df"_2$ shrunk $7.2 times 10^(-8)$],
  [R metafor DL $tau^2$], [$6.0 times 10^(-14)$], [relative], [27 linear meta-regression cases; intercept-only shortcut biased by up to 29.2%],
  [R numDeriv HC3 and mHK], [$3.4 times 10^(-9)$], [relative], [$q_j$ $3.4 times 10^(-9)$; mHK $8.2 times 10^(-11)$; SE $1.0 times 10^(-9)$],
  [R stats::nls], [$6.4 times 10^(-8)$], [relative], [Point estimates; OLS profile endpoints $2.4 times 10^(-4)$],
  [R drc LL.4], [$3.3 times 10^(-5)$], [relative], [Four-parameter point estimates, nine cases],
  [Command line vs HTTP], [0], [$<= 10^(-5)$], [Parameters, weights, status and threshold identical for four methods],
  [Browser vs command line], [0], [$<= 10^(-5)$], [Four exported JSON files identical in parameters, weights, SSE and profile intervals],
  table.hline(stroke: 0.9pt)), caption: [Table 2. Numerical accuracy and external-implementation checks from the eight-stage validation, R cross-checks and comparison scripts.])]

== Parameter recovery validation

Recovery used 12 observations in wide and narrow designs at two noise levels, 300 replicates per cell and 1,200 runs, all completed successfully (Table 3, Figure 3). At noise 0.03 the wide design put every estimate within 20% of the truth; at noise 0.15 $kappa$ RMSE rose to 0.8807. The narrow high-noise cell was worst, with 83 boundary datasets, $psi_min$ bias $-4.10$ and RMSE 8.87. These results describe the recovery design and do not include the production-aligned mechanism diagnostics reported below.

#[#set text(size: 8.6pt)
#figure(table(columns: (0.7fr, 0.6fr, 0.7fr, 0.65fr, 0.65fr, 0.75fr, 0.75fr, 0.75fr), stroke: none, align: (left, center, center, center, center, center, center, center), inset: (x: 3.5pt, y: 2.2pt),
  table.hline(stroke: 0.9pt), [Design], [Noise], [Parameter], [Bound], [Cond.], [Bias], [RMSE], [Within 20%], table.hline(stroke: 0.5pt),
  [Wide], [0.03], [$psi_max$], [0], [5.42], [0.0010], [0.0157], [1.000],
  [Wide], [0.03], [$psi_min$], [0], [5.42], [$-0.0032$], [0.0323], [1.000],
  [Wide], [0.03], [$kappa$], [0], [5.42], [$-0.0003$], [0.0948], [1.000],
  [Wide], [0.03], [$z_"MIC"$], [0], [5.42], [$-0.0048$], [0.0494], [1.000],
  [Wide], [0.15], [$psi_max$], [3], [5.49], [0.0182], [0.0852], [0.680],
  [Wide], [0.15], [$psi_min$], [3], [5.49], [$-0.0539$], [0.3528], [0.827],
  [Wide], [0.15], [$kappa$], [3], [5.49], [0.1666], [0.8807], [0.473],
  [Wide], [0.15], [$z_"MIC"$], [3], [5.49], [0.0264], [0.2343], [0.653],
  [Narrow], [0.03], [$psi_max$], [1], [16.91], [$-0.0013$], [0.0293], [0.997],
  [Narrow], [0.03], [$psi_min$], [1], [16.91], [$-0.1670$], [1.1936], [0.487],
  [Narrow], [0.03], [$kappa$], [1], [16.91], [0.0333], [0.2397], [0.770],
  [Narrow], [0.03], [$z_"MIC"$], [1], [16.91], [0.0018], [0.0304], [1.000],
  [Narrow], [0.15], [$psi_max$], [83], [11.83], [$-0.0079$], [0.1238], [0.450],
  [Narrow], [0.15], [$psi_min$], [83], [11.83], [$-4.0966$], [8.8707], [0.120],
  [Narrow], [0.15], [$kappa$], [83], [11.83], [1.0272], [2.2047], [0.223],
  [Narrow], [0.15], [$z_"MIC"$], [83], [11.83], [0.0220], [0.1759], [0.733],
  table.hline(stroke: 0.9pt)), caption: [Table 3. Independent parameter recovery (1200 runs, all successful). Bound counts datasets (of 300 per cell) with at least one parameter estimate at a bound; the same dataset-level count therefore repeats on all four parameter rows of a cell.])]

#figure(image("../figures/fig4-recovery.png", width: 100%), caption: [Figure 3. RMSE and boundary counts of independent recovery.])

== Coverage and interval calibration

The primary simulation (Tables 4 to 6, Figure 4) used 1,800 datasets, three truth sets, m in {5, 12}, 300 replicates per cell and five methods, with three starts and no adaptive-eb. OLS covered 0.9497 and 0.9469; WLS with estimated variances fell to 0.8683 at m=5; fixed and adaptive shrinkage gave 0.9592 and 0.9608 (m=5) and 0.9728 and 0.9739 (m=12); known weights gave 0.9422 and 0.9536. Joint coverage was lower throughout (Table 6): 0.797 to 0.867 for OLS, 0.873 to 0.930 for adaptive shrinkage and 0.553 to 0.680 for WLS at m=5.

Following the ADEMP framework [37], the production-aligned simulation (Table 7) used eight truths, five sample sizes, nine error structures and 60 replicates: 21,600 datasets and 432,000 parameter records. The production start design and $F(1,17)$ threshold were used. For adaptive-eb, F coverage was 0.942 to 0.951 across $m=5$ to 40, joint F was 0.834 to 0.854 and mHK was 0.964 to 0.970. Structure-level F coverage ranged from 0.9199 for tau to 0.9569. Unweighted averages across the eight non-LOD structures and five sample sizes were 0.9413 for OLS, 0.9108 for WLS, 0.9659 for adaptive, 0.9473 for adaptive-eb and 0.9472 for eb-r04. Naive detection-limit truncation had valid-cell coverage from 0.0865 to 0.3995 across $m$; pooled over valid $m=8$ to 40 cells, F and mHK coverage were 0.213 and 0.786. Mechanism diagnostics on these production-aligned trials found that 20.96% of fits with true $psi_min=-0.4$ hit the lower bound $-20$. Two of 60 $m=40$ replicates in the shallow-$kappa$ design had high $kappa$ estimates; a representative profile interval was $[0.234, 8.0]$ and covered the true value $kappa=0.5$. Refitting 17 extreme solutions with 100 to 200 additional starts improved relative SSE by at most $1.03 times 10^(-12)$, supporting weak identifiability rather than a missed lower-SSE solution in these checked cases.

For the fixed 21-group design, the finite-sample reference uses F(1,17) because the second-stage residual degrees of freedom are 21-4=17, independent of the number of time points per group. Using F(1,m-4) would give F(1,1)=161.45 at m=5 and an artificial coverage of 1.000. A separate width check used five replicates per cell (seed 20261226). Among valid non-LOD adaptive-eb intervals, mean log-width was 0.787 at m=5 and 0.735 at m=40; mean parameter-box fraction was 0.107 and 0.099, and endpoint bound rates were 0.062 and 0.066. The width check contained 1,280 interval records at each of those sample sizes.

Tobit stage one was tested on 800 simulated datasets (eight truths, five sample sizes, 20 replicates, detection limit 2.0). For adaptive-eb, F coverage ranged from 0.841 to 0.897, mHK from 0.889 to 0.959, and joint F from 0.550 to 0.738. Naive truncation had pooled F and mHK coverage of 0.213 and 0.786 across valid m=8 to 40 cells; at m=5, only 2.08% of weighted fits were valid. Among groups retained by Tobit, no simulation fit was invalid. Tobit dropped a mean of 8.61 of 21 concentration groups at m=5 and 1.54 at m=40; boundary rates were 0.619 and 0.125. Coverage is conditional on the retained groups, and the m=5 estimate is based on about 59% of the original groups. Tobit therefore improves fit availability under the simulated detection limit but does not restore nominal 0.95 coverage. An expanded run used 100 replicate IDs per cell; the non-overlapping extension (IDs 20 to 99, 640 datasets per $m$) gave adaptive-eb marginal coverage from 0.817 to 0.896 across $m=5$ to 40. These IDs do not overlap the baseline IDs 0 to 19; the extension uses the same data-generating process and analysis and is not an independent validation of the calibration method. Dataset-level bootstrap Monte Carlo intervals were 0.879 to 0.913 ($m=5$), 0.870 to 0.902 ($m=8$), 0.845 to 0.876 ($m=12$), 0.800 to 0.834 ($m=20$) and 0.812 to 0.845 ($m=40$). The undercoverage therefore persisted beyond the original 20-replicate cells; these intervals describe Monte Carlo error, and coverage remains conditional on retained groups.

The check of full endpoints and bootstrap intervals (Table 8, Figure 5) is a small pilot [26, 27]: 24 datasets and 672 records. Bootstrap intervals are parametric Gaussian with $B = 99$ resamples from the fitted curve and stage-one variances; percentile and basic intervals are formed in log-parameter space and transformed back. Median log-width ranged from 0.291 for WLS-F to 0.444 for OLS-F, and was 0.316 for both bootstrap types (Table 8). Endpoint residuals stayed below $10^(-5)$, with a maximum of $6.55 times 10^(-6)$; no replicate failed. Pooled coverage ranged from 42/48 to 48/48; with 48 intervals per cell, the Wilson interval is about 0.1 wide [45], so this run verifies endpoint accuracy and workflow integrity, not calibration. Two exploratory wild-bootstrap diagnostics were inconclusive. The original prototype used $B = 19$ resamples on 320 datasets: standard joint coverage ranged from 0.738 to 0.825, per-parameter calibrated joint coverage from 0.475 to 0.638, and the maximum-statistic version from 0.763 to 0.875. A separate HC2 comparison used Rademacher or Mammen multipliers ($B = 99$; 80 datasets); mean marginal coverage was 0.878 and 0.919, respectively, versus 0.919 under the standard F threshold, with cell-level results varying in direction. Neither diagnostic established a stable improvement, so no bootstrap correction is recommended.

#[#set text(size: 8.6pt)
#figure(table(columns: (1.3fr, 0.5fr, 1.05fr, 0.85fr, 1.3fr, 0.9fr, 0.65fr), stroke: none, align: (left, center, center, center, center, center, center), inset: (x: 4pt, y: 2.4pt),
  table.hline(stroke: 0.9pt), [Method], [m], [C/V], [C/N], [Wilson 95%], [LR cov.], [Bound], table.hline(stroke: 0.5pt),
  [OLS], [5], [3419/3600], [0.9497], [0.9421, 0.9564], [0.9097], [136],
  [WLS known], [5], [3392/3600], [0.9422], [0.9341, 0.9494], [0.9075], [16],
  [WLS estimated], [5], [3126/3600], [0.8683], [0.8569, 0.8790], [0.8211], [44],
  [Fixed shrinkage], [5], [3453/3600], [0.9592], [0.9522, 0.9652], [0.9325], [84],
  [Adaptive shrinkage], [5], [3459/3600], [0.9608], [0.9540, 0.9667], [0.9319], [84],
  [OLS], [12], [3409/3600], [0.9469], [0.9391, 0.9538], [0.9164], [84],
  [WLS known], [12], [3433/3600], [0.9536], [0.9462, 0.9600], [0.9247], [20],
  [WLS estimated], [12], [3373/3600], [0.9369], [0.9285, 0.9444], [0.9017], [24],
  [Fixed shrinkage], [12], [3502/3600], [0.9728], [0.9669, 0.9776], [0.9503], [56],
  [Adaptive shrinkage], [12], [3506/3600], [0.9739], [0.9682, 0.9786], [0.9519], [48],
  table.hline(stroke: 0.9pt)), caption: [Table 4. Pooled coverage (F reference; LR cov. is the asymptotic $chi^2$ comparison; Bound counts box-hit records per method at each sample size).])]

#[#set text(size: 8.5pt)
#figure(table(columns: (1.3fr, 0.42fr, 0.7fr, 0.7fr, 0.7fr, 0.7fr, 0.85fr, 0.8fr), stroke: none, align: (left, center, center, center, center, center, center, center), inset: (x: 3.2pt, y: 2.2pt),
  table.hline(stroke: 0.9pt), [Method], [m], [$psi_max$], [$psi_min$], [$kappa$], [$z_"MIC"$], [Max |Bias|], [Max RMSE], table.hline(stroke: 0.5pt),
  [OLS], [5], [0.974], [0.932], [0.950], [0.942], [$-0.749$], [3.69],
  [WLS known], [5], [0.943], [0.950], [0.943], [0.932], [$-0.151$], [1.37],
  [WLS estimated], [5], [0.851], [0.867], [0.892], [0.863], [$-0.351$], [2.30],
  [Fixed shrinkage], [5], [0.982], [0.940], [0.957], [0.958], [$-0.560$], [3.06],
  [Adaptive shrinkage], [5], [0.983], [0.939], [0.959], [0.962], [$-0.566$], [3.07],
  [OLS], [12], [0.967], [0.913], [0.956], [0.952], [$-0.473$], [2.86],
  [WLS known], [12], [0.953], [0.959], [0.950], [0.952], [$-0.158$], [1.51],
  [WLS estimated], [12], [0.934], [0.938], [0.940], [0.936], [$-0.197$], [1.68],
  [Fixed shrinkage], [12], [0.980], [0.961], [0.978], [0.972], [$-0.336$], [2.39],
  [Adaptive shrinkage], [12], [0.978], [0.964], [0.980], [0.973], [$-0.308$], [2.28],
  table.hline(stroke: 0.9pt)), caption: [Table 5. Per-parameter coverage and error (300 replicates per cell; last two columns are maxima over parameters).])]

#[#set text(size: 8.5pt)
#figure(table(columns: (1.3fr, 0.95fr, 1.0fr, 0.9fr, 0.9fr, 1.05fr), stroke: none, align: (left, center, center, center, center, center), inset: (x: 3.5pt, y: 2.4pt),
  table.hline(stroke: 0.9pt), [Method], [Joint $m=5$], [Joint $m=12$], [Pair diff $m=5$], [Pair diff $m=12$], [SE range], table.hline(stroke: 0.5pt),
  [OLS], [0.846], [0.841], [reference], [reference], [0.014 to 0.020],
  [WLS known], [0.824], [0.857], [$-0.021$], [0.016], [0.023 to 0.028],
  [WLS estimated], [0.622], [0.805], [$-0.223$], [$-0.037$], [0.027 to 0.032],
  [Fixed shrinkage], [0.874], [0.915], [0.028], [0.073], [0.015 to 0.018],
  [Adaptive shrinkage], [0.879], [0.917], [0.033], [0.076], [0.014 to 0.020],
  table.hline(stroke: 0.9pt)), caption: [Table 6. Joint coverage and dataset-paired differences against OLS.])]

#figure(image("../figures/fig3-coverage.png", width: 100%), caption: [Figure 4. F-reference coverage of the five weighting methods in the primary simulation.])

#[#set text(size: 8.2pt)
#figure(table(columns: (0.85fr, 0.62fr, 0.62fr, 0.7fr, 0.85fr, 0.85fr, 0.62fr, 0.62fr, 0.7fr, 0.85fr), stroke: none, align: (left, center, center, center, center, left, center, center, center, center), inset: (x: 3pt, y: 2.0pt),
  table.hline(stroke: 0.9pt), [Sample size], [$m$], [F], [mHK], [Joint F], [Joint Scheffé], [Structure], [F], [mHK], [Joint F], table.hline(stroke: 0.5pt),
  [adaptive-eb], [5], [0.9488], [0.9687], [0.8461], [0.9867], [design], [0.9559], [0.9722], [0.8708],
  [adaptive-eb], [8], [0.9510], [0.9695], [0.8539], [0.9867], [hetero], [0.9568], [0.9725], [0.8683],
  [adaptive-eb], [12], [0.9484], [0.9680], [0.8479], [0.9878], [hetero+], [0.9569], [0.9718], [0.8746],
  [adaptive-eb], [20], [0.9462], [0.9658], [0.8427], [0.9852], [outlier], [0.9514], [0.9722], [0.8496],
  [adaptive-eb], [40], [0.9423], [0.9639], [0.8344], [0.9812], [tau], [0.9199], [0.9487], [0.7758],
  [ ], [ ], [ ], [ ], [ ], [ ], [ar1], [0.9533], [0.9706], [0.8667],
  [ ], [ ], [ ], [ ], [ ], [ ], [contam], [0.9360], [0.9615], [0.8129],
  [ ], [ ], [ ], [ ], [ ], [ ], [trend], [0.9484], [0.9679], [0.8412],
  [ ], [ ], [ ], [ ], [ ], [ ], [lod naive], [0.213], [0.786], [0.050],
  table.hline(stroke: 0.9pt)), caption: [Table 7. Production-aligned simulation (21,600 datasets: 8 truths, five sample sizes, nine error structures, 60 replicates; production starts; $F(1,17)$ threshold). Left: adaptive-eb by sample size. Right: adaptive-eb by structure (five sample sizes averaged; lod is naive truncation over valid $m = 8$ to 40 cells). Joint Scheffé for structures was 0.970 to 0.991.])]

#[#set text(size: 8.6pt)
#figure(table(columns: (1.95fr, 1.05fr, 1.05fr, 1.0fr, 1.0fr, 1.05fr), stroke: none, align: (left, center, center, center, center, center), inset: (x: 4pt, y: 2.4pt),
  table.hline(stroke: 0.9pt), [Method], [Cov. $m=5$], [Cov. $m=12$], [Bound $m=5$], [Bound $m=12$], [Median log-width], table.hline(stroke: 0.5pt),
  [OLS-F], [47/48], [48/48], [2], [4], [0.444],
  [OLS-LR], [46/48], [45/48], [2], [4], [0.388],
  [WLS-F], [44/48], [48/48], [1], [3], [0.291],
  [Fixed F], [46/48], [48/48], [2], [3], [0.393],
  [Adaptive F], [46/48], [47/48], [2], [2], [0.385],
  [Adaptive bootstrap percentile], [43/48], [42/48], [0], [0], [0.316],
  [Adaptive bootstrap basic], [44/48], [42/48], [0], [0], [0.316],
  table.hline(stroke: 0.9pt)), caption: [Table 8. Small-sample check of full endpoints and bootstrap (24 datasets, 672 records). Bootstrap intervals are parametric Gaussian with $B = 99$, percentile and basic-log in log-parameter space. Median log-width is $ln("upper"\/"lower")$ for positive parameters and $ln(|"lower"|\/|"upper"|)$ for $psi_min$.])]

#figure(image("../figures/fig7-interval.png", width: 100%), caption: [Figure 5. Coverage of full endpoints and bootstrap intervals (Wilson 95% intervals).])

== External data applications

Foerster et al. [8] provide 23 time-kill files (2,056 observations, 130 left-censored at 100 CFU/mL). Six F: growth-rate groups were derived from these files; their recomputation reproduced stored results byte for byte. All 26 optimisation starts converged and each Jacobian had rank 4, with condition numbers from 4.0 to 24.0 (Table 9 and Figure 6). These fits use the four-parameter box recorded with inputs.csv, which differs from the default for all four parameters. In F:WT, the 0.15625 mg/L record had zero counts at all $t >= 1 "h"$ and was excluded. Sixteen A: derived groups have unresolved source provenance and are retained for traceability in the supplementary material; they are not treated as externally validated literature data. The provenance and redistribution terms for the local BW25113 E. coli dataset are also unresolved, so it is not used here as external validation. We also audited the public PDfunction reproduction repository [48]: 80 time-kill text files were present, 64 byte-identical to the Foerster v1 files, and one unique CX2 experiment was duplicated in two figure folders. The CX2 fit reached the lower $psi_min$ bound, so it is reported as an identifiability stress case rather than validation success.

Against R [41], stage one matched censReg [35] on 246 concentrations (257 rows minus 3 Python unbounded groups and 8 R records with missing standard errors): the maximum absolute slope difference was $1.24 times 10^(-7)$ and the maximum relative standard-error difference was $1.26 times 10^(-7)$, as recorded in the Python 3.12.7 R06 parity run. These values are specific to the archived Python 3.12.7 execution; no cross-environment comparison was conducted. Stage two matched drc [20] within $10^(-3)$ for 21 of 23 files; the two exceptions reached parameter bounds. Against 20 published parameter rows, the maximum relative differences for $psi_max$, $psi_min$, $kappa$ and $z_"MIC"$ were 0.79%, 3.72%, 0.39% and 1.54%; all 80 values lay inside the fitted intervals. This is point-estimate reproduction, not independent coverage validation. Replacing censored values by the detection limit [36] changed at least one parameter by more than 10% in 10 of 23 files, with $kappa$ changing by up to 799% (Table 10 and Figure 7). Five naive fits reached a parameter bound: 19_3_2015_WT_CX.txt at the lower $z_"MIC"$ bound and 19_3_2015_WT_Gen.txt, 19_3_2015_WT_Spec.txt, 22_3_2015_WT_Gen.txt and 22_3_2015_WT_Spec.txt at $kappa = 8$.

#[#set text(size: 8.8pt)
#figure(table(columns: (1.25fr, 0.95fr, 0.95fr, 0.75fr, 0.95fr, 0.95fr, 0.9fr, 0.8fr), stroke: none, align: (left, center, center, center, center, center, center, center), inset: (x: 3.2pt, y: 2.2pt),
  table.hline(stroke: 0.9pt), [Group], [$psi_max$], [$psi_min$], [$kappa$], [$z_"MIC"$], [SSE], [Cond.], [Bound], table.hline(stroke: 0.5pt),
  [F:WT], [0.1980], [$-4.754$], [1.128], [0.001739], [0.3862], [24.0], [no],
  [F:WHOG], [0.3720], [$-0.9649$], [0.692], [0.03273], [0.02583], [8.1], [no],
  [F:WHOK], [0.3238], [$-0.3199$], [1.474], [18.31], [0.002862], [8.6], [no],
  [F:WHOL], [0.3855], [$-0.4414$], [1.564], [6.351], [0.006395], [4.0], [no],
  [F:WHOM], [0.2682], [$-0.5139$], [3.488], [0.2122], [0.01045], [7.6], [no],
  [F:WHON], [0.3523], [$-0.2622$], [1.579], [1.741], [0.006240], [4.0], [no],
  table.hline(stroke: 0.9pt)), caption: [Table 9. Six growth-rate groups derived from Foerster data; all 26 optimisation starts converged, and Bound marks hits on the box of `inputs.csv`. F:WT excludes one record.])]


#figure(image("../figures/fig5a-derived-foerster.png", width: 100%), caption: [Figure 6. Fits to the six Foerster-derived groups; the 0.15625 mg/L point of F:WT (red cross) is excluded as in the original study. The F:WT axis is scaled to the fitted points, with the excluded record annotated rather than plotted.])


#[#set text(size: 8.8pt)
#figure(table(columns: (1.0fr, 1.1fr, 3.6fr), stroke: none, align: (left, center, left), inset: (x: 4pt, y: 2.4pt),
  table.hline(stroke: 0.9pt), [Check], [Result], [Detail], table.hline(stroke: 0.5pt),
  [Files and observations], [23 / 2056], [Nine antibiotics, DG666 and WHO G/K/L/M/N, 130 left-censored (6.3%)],
  [Stage one vs R censReg], [246 comparable], [257 rows minus 3 Python unbounded and 8 R NA standard errors; maximum absolute slope difference $1.24 times 10^(-7)$, maximum relative SE difference $1.26 times 10^(-7)$; Python 3.12.7 run],
  [Stage two vs R drc], [21/23 $<= 10^(-3)$], [Two files outside the box, both weakly identified ($z_"MIC"$ and $psi_min$ at a bound)],
  [20 published rows], [max relative difference 0.79% to 3.72%], [$psi_max$ 0.79%, $psi_min$ 3.72%, $kappa$ 0.39%, $z_"MIC"$ 1.54%; all published values inside engine intervals (point-estimate reproduction)],
  [Cost of ignoring left-censoring], [10/23 files], [At least one parameter changed by more than 10%; $kappa$ changed by up to 799%; four files reached $kappa=8$ and one reached the lower $z_"MIC"$ bound],
  [Stage-one diagnostics], [14/23 and 14/23], [Repeated minima in 14 files; significant quadratic curvature in 14; median lag-1 $-0.166$; variance rising with concentration in 20/23, median Spearman $rho = 0.755$],
  [Development checks], [257 leave-one-concentration sets], [RMSE 1.154, MAE 0.638, median absolute error 0.397; 34 of 64 concentration comparisons between eight replicate pairs inside the other's 95% interval (53.1%)],
  table.hline(stroke: 0.9pt)), caption: [Table 10. Summary of the real time-kill validation on the Foerster data.])]

#figure(image("../figures/fig6-real-data.png", width: 100%), caption: [Figure 7. Real-data validation: agreement with 20 published rows (left) and parameter changes above 10% when censoring is ignored (right).])
