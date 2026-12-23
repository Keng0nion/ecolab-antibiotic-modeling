= Appendix: supplementary material

== Failure modes and refusal contracts

Table A1 lists inputs and states that EcoLab refuses rather than silently repairs. Each refusal names a scientific reason and is covered by a test or an explicit result field.

#[#set text(size: 8.3pt)
#figure(table(columns: (1.55fr, 2.0fr, 2.05fr), stroke: none, align: (left, left, left), inset: (x: 3.5pt, y: 2.2pt),
  table.hline(stroke: 0.9pt), [Abnormal input or state], [Refusal or reporting mechanism], [Scientific reason], table.hline(stroke: 0.5pt),
  [Zero-variance trajectory, such as all points at the detection limit], [Weights and adaptive-eb raise an actionable error; infinite weight is never used], [A flat trajectory carries no slope information and would dominate the fit],
  [All post-baseline counts censored], [Tobit stage one returns unbounded and raises unless the group is explicitly dropped], [The slope likelihood is monotone and no finite maximum-likelihood estimate exists],
  [Repeated time points in one trajectory], [Uncensored stage one rejects the trajectory; only documented Tobit replicates are kept], [The slope variance requires distinct times, and undocumented duplicates hide preprocessing errors],
  [Wide table with one column per time point], [Service requires exactly the five documented columns], [Column meaning stays explicit and unit leakage is avoided],
  [Training and validation share an independent unit], [Analysis plan rejects duplicate validation unit identifiers and marks validation leakage], [Leakage inflates validation evidence],
  [Non-finite number in JSON output], [Serialiser uses allow_nan=false and fails], [NaN or infinity would silently corrupt results],
  [Browser storage unavailable], [Repository falls back to memory and shows an export warning], [Results may be lost on refresh, so the user must export them],
  [Fit reaches a bound or profile reaches the box], [box_constrained, BOUNDARY_TRUNCATED, condition number and profile status are reported], [Weak identification must be visible rather than hidden],
  [Unknown path, non-JSON body, oversized or concurrent request], [404, 415, 413 or 429 with a JSON error; single-analysis loopback service], [A clear interface contract and no concurrent state mutation],
  table.hline(stroke: 0.9pt)), caption: [Table A1. Failure modes and refusal contracts.])]

== Derived groups with unresolved provenance

The following 16 A: groups are retained for computational traceability. Their source publications and raw files could not be identified, so the fitted values are not treated as external validation results.

#[#set text(size: 8.5pt)
#figure(table(columns: (1.2fr, 0.9fr, 0.9fr, 0.8fr, 0.95fr, 0.95fr, 0.9fr, 0.8fr), stroke: none, align: (left, center, center, center, center, center, center, center), inset: (x: 3.2pt, y: 2.2pt),
  table.hline(stroke: 0.9pt), [Group], [$psi_max$], [$psi_min$], [$kappa$], [$z_"MIC"$], [SSE], [Cond.], [Bound], table.hline(stroke: 0.5pt),
  [A:Mellitin], [0.3762], [$-100.0$], [0.3301], [4.704], [1.555], [2909], [yes],
  [A:Mellitin_Anc], [0.4085], [$-6.796$], [2.414], [0.008678], [1.473], [16.0], [no],
  [A:Pexiganan], [0.1573], [$-6.213$], [2.005], [0.04800], [20.70], [54.0], [no],
  [A:Pex_Anc], [0.2227], [$-7.008$], [4.588], [0.001419], [12.09], [74.3], [no],
  [A:CP1], [0.03699], [$-16.41$], [0.9172], [0.0003906], [5.230], [1140], [yes],
  [A:CP1_Anc], [0.03593], [$-6.961$], [2.874], [0.002084], [5.928], [223.5], [no],
  [A:PA13], [0.09350], [$-7.873$], [1.289], [0.005811], [19.24], [223.6], [no],
  [A:PA13_Anc], [0.3242], [$-6.776$], [3.180], [0.004616], [9.804], [35.9], [no],
  [A:SLM1], [0.1339], [$-9.195$], [1.420], [0.01449], [27.25], [117.9], [no],
  [A:SLM1_Anc], [0.07730], [$-7.380$], [3.609], [0.004035], [6.229], [114.2], [no],
  [A:pFdK5], [0.00007616], [$-7.815$], [2.782], [0.003125], [12.70], [261645], [yes],
  [A:pFdK5_Anc], [0.009983], [$-6.732$], [9.058], [0.05137], [2.734], [831.2], [no],
  [A:pFdK5 20_80], [0.1068], [$-8.124$], [2.840], [0.04073], [29.99], [104.8], [no],
  [A:pFdK5 20_80_Anc], [0.1340], [$-7.259$], [2.234], [0.007456], [39.71], [86.2], [no],
  [A:FK20], [0.0001556], [$-7.338$], [3.164], [0.003125], [2.506], [128061], [yes],
  [A:FK20_Anc], [0.1542], [$-7.059$], [2.307], [0.003125], [0.6466], [135.7], [yes],
  table.hline(stroke: 0.9pt)), caption: [Table A2. Fits to the 16 A: groups with unresolved provenance; Bound marks box hits and Anc marks ancestor variants.])]

#figure(image("../figures/fig5b-derived-unresolved.png", width: 100%), caption: [Figure A1. Fits to the sixteen derived A: groups whose source provenance remains unresolved.])
