#set page(paper: "a4", margin: (x: 2.1cm, y: 2.3cm), numbering: "1", number-align: center)
#set text(font: "Libertinus Serif", size: 10.5pt, lang: "en", fill: rgb("#1a1a1a"))
#set par(justify: true, leading: 0.78em, spacing: 0.85em, first-line-indent: (amount: 1.6em, all: true))
#set heading(numbering: "1.1")
#show heading.where(level: 1): it => { v(0.9em); text(size: 14pt, weight: "bold", font: "PT Sans", fill: rgb("#1f3a5f"), it); v(0.35em) }
#show heading.where(level: 2): it => { v(0.7em); text(size: 11.5pt, weight: "bold", font: "PT Sans", fill: rgb("#1f3a5f"), it); v(0.25em) }
#show heading.where(level: 3): it => { v(0.5em); text(size: 10.5pt, weight: "bold", font: "PT Sans", it); v(0.2em) }
#show raw: it => text(font: "DejaVu Sans Mono", size: 8.6pt, it)
#show link: it => text(fill: rgb("#1f5f8f"), it)
#set table(stroke: none, inset: (x: 4pt, y: 2.6pt))
#show table: it => { set par(justify: false); set text(hyphenate: false); it }
#set figure(numbering: none)

#align(center)[
  #text(size: 16pt, weight: "bold", font: "PT Sans", fill: rgb("#1f3a5f"))[EcoLab: an auditable research-software system for#linebreak()growth-kinetics and pharmacodynamics modelling]
  #v(0.35em)
  #text(size: 11pt)[Kengo Kubota]
]

#v(0.5em)
#block(inset: (x: 1.0em, y: 0.2em), width: 100%)[
  #set par(first-line-indent: 0em, leading: 0.76em, spacing: 0.75em)
  #text(weight: "bold", font: "PT Sans", size: 11pt)[Abstract]
  #v(0.2em)
  Antibiotic pharmacodynamics links bacterial growth and killing to drug concentration, but fragmented workflows make data preparation, variance transfer, detection-limit handling and uncertainty calibration difficult to audit. EcoLab 6.2.1 is a local-first bilingual research-software system for growth-kinetics and pharmacodynamics modelling, designed around explicit models, reproducible runs and traceable outputs. Its JavaScript application provides a teaching interface, analytic population dynamics, optical-density models and a single-step censored kill workflow. A separate Python analysis engine implements two-stage Regoes regression, optional Tobit slope estimation, five variance-weighting methods, and profile, robust and simultaneous intervals. Validation combined analytic comparisons with DOP853, cross-language population checks, same-data R comparisons, a one-dataset SciPy OLS consistency check, real-data parity, parameter recovery and simulation-based coverage studies. The analytic population solution agreed with DOP853 within 1.51 × 10−12 log10 units; JavaScript and Python population trajectories agreed within 4.44 × 10−15 log10 units. In a 1,800-dataset study, estimated-variance weighting covered 0.8683 at five time points, compared with 0.9608 for adaptive shrinkage; a production-aligned 21,600-dataset study placed empirical-Bayes F coverage between 0.942 and 0.951. A 3,200-dataset Tobit extension with non-overlapping replicate IDs gave adaptive-eb marginal coverage from 0.817 to 0.896, conditional on retained groups and below nominal 0.95. Across 23 published gonococcal time-kill files, ignoring left-censoring changed at least one parameter by more than 10% in 10 files. The results support auditable small-sample analysis while showing limits in censoring, identifiability and external generalisation.
  #v(0.35em)
  #text(weight: "bold", font: "PT Sans")[Keywords: ]pharmacodynamics; growth kinetics; Regoes model; two-stage regression; profile likelihood; reproducible research
]

#v(0.3em)
#set par(first-line-indent: (amount: 1.6em, all: true))
#include "src/sec1.typ"
#include "src/sec2.typ"
#include "src/sec3.typ"
#include "src/sec4a.typ"
#include "src/sec4b.typ"
#include "src/sec4c.typ"
#include "src/sec4d.typ"
#include "src/sec5.typ"
#include "src/sec6.typ"
#include "src/appendix.typ"
#include "src/refs.typ"
