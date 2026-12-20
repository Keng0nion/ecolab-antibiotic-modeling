import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
UP = ROOT / "upgrade/ecolab"
OUT = ROOT / "work/audit_r033"
PNAMES = ["psiMax", "psiMin", "kappa", "zMIC"]
common_m = [5, 8, 12, 20]
common_reg = ["design", "hetero"]
common_truths = [1, 2, 3, 4]

frames = []
for name, p in (("R03.1", "review-final-r03.1/expanded/expanded_trials.csv"),
                ("R03.2", "review-final-r03.2/expanded/expanded2_trials.csv"),
                ("R03.3", "review-final-r03.3/expanded/expanded3_trials.csv")):
    d = pd.read_csv(UP / p, usecols=["scenario", "m", "regime", "replicate", "method", "parameter", "estimate", "truth", "valid", "boundary", "shrinkage"])
    d = d[d.valid & d.method.isin(["adaptive", "adaptive-eb"]) & d.m.isin(common_m) & d.regime.isin(common_reg) & d.scenario.isin(common_truths)]
    d = d.assign(study=name)
    frames.append(d)
allc = pd.concat(frames, ignore_index=True)

rows = []
for (study, method, par), g in allc.groupby(["study", "method", "parameter"]):
    rows.append(dict(study=study, method=method, parameter=PNAMES[int(par)],
                     bias=float((g.estimate - g.truth).mean()),
                     rmse=float(np.sqrt(((g.estimate - g.truth) ** 2).mean())),
                     median_abs_err=float((g.estimate - g.truth).abs().median()),
                     boundary=int(g.boundary.sum()), n=len(g)))
pp = pd.DataFrame(rows)
pp.to_csv(OUT / "cross_study_per_parameter.csv", index=False)
print(pp.pivot_table(index=["parameter", "method"], columns="study", values="rmse").round(3).to_string())
print()
print(pp.pivot_table(index=["method", "parameter"], columns="study", values="bias").round(3).to_string())

# boundary and shrinkage on common cells
bs = allc.groupby(["study", "method"]).boundary.sum().unstack()
print("\nboundary (common cells):\n", bs)
sh = allc[allc.method == "adaptive-eb"].groupby("study").shrinkage.agg(["median", lambda x: (x >= 1 - 1e-12).mean()])
print("\nadaptive-eb shrinkage (common cells):\n", sh)
sh.to_csv(OUT / "cross_study_shrinkage.csv")

# per-method coverage_f / cal95 / cal99 by regime for R03.3
s3 = pd.read_csv(UP / "review-final-r03.3/expanded/expanded3_summary.csv")
eb = s3[s3.method == "adaptive-eb"]
print("\nadaptive-eb R03.3 by regime:")
for reg in ["design", "hetero", "hetero+"]:
    x = eb[eb.regime == reg]
    print(f"  {reg:8s} F {x.coverage_f.min():.4f}-{x.coverage_f.max():.4f} | cal95 {x.coverage_cal95.min():.4f}-{x.coverage_cal95.max():.4f} (mean {x.coverage_cal95.mean():.4f}) | cal99 {x.coverage_cal99.min():.4f}-{x.coverage_cal99.max():.4f} (mean {x.coverage_cal99.mean():.4f})")

# what does the 99% threshold cost relative to F: widths from cost_by_cell
cost = pd.read_csv(OUT / "cost_by_cell.csv")
x = cost[cost.method == "adaptive-eb"]
print("\nadaptive-eb width ratio cal99/F by regime:")
for reg in ["design", "hetero", "hetero+"]:
    y = x[x.regime == reg]
    print(f"  {reg:8s} median {y.ratio_cal99_f.median():.3f} range {y.ratio_cal99_f.min():.3f}-{y.ratio_cal99_f.max():.3f}; cal95/F median {y.ratio_cal95_f.median():.3f} range {y.ratio_cal95_f.min():.3f}-{y.ratio_cal95_f.max():.3f}")
print("\npsi_min significant share (adaptive-eb):")
for reg in ["design", "hetero", "hetero+"]:
    y = x[x.regime == reg]
    print(f"  {reg:8s} F {y.psi_min_sig_f.mean():.4f} cal95 {y.psi_min_sig_cal95.mean():.4f} cal99 {y.psi_min_sig_cal99.mean():.4f}")
