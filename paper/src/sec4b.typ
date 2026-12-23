== Independent reference comparisons and functional comparison

Numerical comparisons in Section 4.2 use the same defined inputs and targets across the EcoLab implementation and available R or SciPy reference calculations. The comparison with the six research-software systems below is different: descriptions are drawn from their cited papers and documentation, and none of these systems was rerun on EcoLab data. Table 11 is therefore a functional comparison, not a numerical benchmark.

EcoLab is narrower in scope than general systems-biology or parameter-estimation platforms. Its contribution is a documented path from microbial concentration-time trajectories to two-stage estimates, uncertainty intervals, diagnostics and retained execution evidence. The external systems provide broader model definitions, simulation or estimation workflows; they are not claimed to lack every function that EcoLab implements.

A single two-stage fit on 21 concentration groups took about 0.046 s in the recorded environment. The production-aligned coverage simulation used eight workers and took about 42 min; the 9,000-model optimisation audit took about 51 min. These timings describe this environment and are not cross-software performance comparisons.

#[#set text(size: 8.3pt)
#figure(table(columns: (1.0fr, 2.2fr, 2.1fr, 1.7fr), stroke: none, align: (left, left, left, left), inset: (x: 3.2pt, y: 2.6pt),
  table.hline(stroke: 0.9pt), [Tool], [Primary scope], [Relevant modelling or analysis functions], [Comparison evidence], table.hline(stroke: 0.5pt),
  [EcoLab 6.2.1], [Bacterial growth kinetics and antibiotic pharmacodynamics], [JavaScript application: population dynamics, OD models and single-step censored kill workflow. Python engine: two-stage Regoes regression, optional Tobit stage one, five weighting methods, profile and simultaneous intervals], [Numerical, simulation and Foerster-data results reported here],
  [COPASI], [Systems biology and biochemical networks], [SBML models, deterministic and stochastic simulation, steady-state analysis, parameter estimation and metabolic control analysis [2]], [Literature and documentation; not rerun here],
  [pyPESTO], [Parameter estimation for dynamic models], [Local and global optimisation, profile likelihood, posterior sampling and integrations with PEtab and AMICI [3]], [Literature and documentation; not rerun here],
  [PhysioFit], [Microbial growth-curve analysis], [Mechanistic Monod and empirical exponential models, weighted fitting, uncertainty analysis and model evaluation [4]], [Published growth datasets; not rerun here],
  [BioModME], [Interactive ODE and DAE model construction], [R Shiny interface, model fitting and export of model code [5]], [Examples in the cited paper; not rerun here],
  [PEtab-GUI], [PEtab problem preparation], [Create, edit and validate PEtab problems and inspect simulation output; parameter optimisation is delegated to other tools [6]], [Tool documentation and paper; not rerun here],
  [OpenPMX], [Population pharmacokinetic and pharmacodynamic modelling], [Population-level estimation, likelihood-based diagnostics and visual predictive checks [7]], [Tutorials and cited software description; not rerun here],
  table.hline(stroke: 0.9pt)), caption: [Table 11. Functional scope comparison with six research-software systems. No same-data numerical benchmark was conducted.])]
