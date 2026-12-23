== Software stability and reproducibility

Software stability was assessed with the JavaScript and Python test suites, command-line and service consistency checks, optimisation audits, clean builds and an independent archive recovery.

=== Regression tests and computational consistency

The full Python suite passed 233 tests on Python 3.12.7; the finite-sample F degrees-of-freedom regression test and the numerical paper checker are included in that suite. The JavaScript suite and its restart tests were run with Node.js 20.19.0. The command-line methods returned GRID_CONSISTENT with 17 second-stage residual degrees of freedom and the finite-sample threshold; the HTTP interface returned the same estimates and intervals. Browser exports from the recorded four-method runs matched their command-line JSON results. The exact test and audit outputs are included in the evidence bundle.

=== Optimisation consistency and identifiability

The optimisation audit reused the primary design with 9,000 models and 36,000 parameter records, checking up to 11 fixed values per parameter (Table 12). All records were GRID_CONSISTENT, no unconstrained fit failed, and no scanned grid point improved the accepted result. Fifteen models (0.17%) found a better constrained solution during the first cycle; each restarted once and no violation remained. The other 35,940 records were unchanged. Three records had two connected support components; 640 records (1.78%) hit a bound, and four m=12 records changed coverage after restart. GRID_CONSISTENT refers only to the finite grid that was evaluated.

For the local BW25113 optical-density dataset, the fit used 352 observations and eight units. It estimated $psi_max=0.4230543$ and $log_10 N_0=4.6196957$; the two estimates differed from the JavaScript values by $6.59 times 10^(-7)$ and $6.32 times 10^(-7)$. Residual lag-1 correlation was 0.778 (Durbin-Watson 0.391), so the profile intervals are conditional on the model assumptions. Because the data provenance and redistribution terms remain unresolved, this is a software validation input rather than independent external evidence.

A parameter-box stress study compared the default bounds with bounds widened by factors of 10 to 100. Across 240 problems, the rate of a final fit with an optimality gap above $10^(-6)$ rose from 0% to 5.4%, and in this execution, mean runtime rose from 423.0 to 875.1 ms per fit. Across the coverage cells, marginal F coverage changed by at most 0.00156 and joint F coverage did not change; relative RMSE ranged from 0.63 to 1.43 with default bounds and from 5.92 to 31.34 with widened bounds. On Foerster data, the number of OLS fits within $10^(-3)$ of drc rose from 21/23 to 22/23, but a fit moved to $psi_min=-500$ and the maximum relative difference rose from 0.78 to 4.62. The default box was retained.

#[#set text(size: 8.8pt)
#figure(table(columns: (1.3fr, 0.8fr, 1.3fr, 1.0fr, 0.85fr, 1.15fr), stroke: none, align: (left, center, center, center, center, center), inset: (x: 4pt, y: 2.4pt),
  table.hline(stroke: 0.9pt), [Method], [Records], [GRID_CONSISTENT], [Restarted], [Bound], [Grid support cov.], table.hline(stroke: 0.5pt),
  [OLS], [7200], [7200], [6], [236], [0.9481],
  [WLS known], [7200], [7200], [0], [36], [0.9479],
  [WLS estimated], [7200], [7200], [2], [76], [0.9025],
  [Fixed shrinkage], [7200], [7200], [3], [148], [0.9658],
  [Adaptive shrinkage], [7200], [7200], [4], [144], [0.9674],
  table.hline(stroke: 0.9pt)), caption: [Table 12. Optimisation-consistency audit (9,000 models and four parameters per model; Bound counts box hits among 7,200 records for each method).])]

=== Build, replay and evidence records

Two clean builds produced 180 byte-identical files, and archived CLI outputs reproduced after extraction into a separate directory. Each R07 experiment includes a command, configuration, seed where applicable, software versions, input hashes, timestamps, exit code, results and execution log. These records make the reported simulations traceable to their inputs and execution environment.
