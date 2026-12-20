"""Audit of the R03.3 high-coverage mode.

Questions addressed:
1. Does changing the acceptance threshold (F vs calibrated q95 vs calibrated q99)
   change any point estimate, bias, RMSE or boundary flag?  (It should not.)
2. Are the differences seen between R03.1 / R03.2 / R03.3 for adaptive-eb vs adaptive
   real changes or Monte Carlo noise from different truth sets / seeds / replicate counts?
3. What does the 99% mode cost (interval width, loss of "significant" decisions) and buy
   (out-of-sample coverage), per noise regime and sample size?
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import f as fdist

ROOT = Path(__file__).resolve().parents[1]
UP = ROOT / "upgrade/ecolab"
OUT = ROOT / "work/audit_r033"
OUT.mkdir(parents=True, exist_ok=True)

FC = float(fdist.ppf(0.95, 1, 17))
TRIALS3 = UP / "review-final-r03.3/expanded/expanded3_trials.csv"
SUM3 = UP / "review-final-r03.3/expanded/expanded3_summary.csv"
TRIALS2 = UP / "review-final-r03.2/expanded/expanded2_trials.csv"
TRIALS1 = UP / "review-final-r03.1/expanded/expanded_trials.csv"
SUM2 = UP / "review-final-r03.2/expanded/expanded2_summary.csv"
SUM1 = UP / "review-final-r03.1/expanded/expanded_summary.csv"

res = {"F_critical": FC}

d3 = pd.read_csv(TRIALS3)
s3 = pd.read_csv(SUM3)
print("R03.3 rows", len(d3), "datasets", len(d3) // 24)

# ---------------------------------------------------------------- 1. invariance
g = d3.groupby(["regime", "m", "method"])
inv = []
for key, grp in g:
    val = grp[grp.valid]
    inv.append(dict(
        regime=key[0], m=key[1], method=key[2],
        bias=float((val.estimate - val.truth).mean()),
        rmse=float(np.sqrt(((val.estimate - val.truth) ** 2).mean())),
        boundary=int(grp.boundary.sum()),
        n=int(len(val)),
    ))
inv = pd.DataFrame(inv)
chk = s3.merge(inv, on=["regime", "m", "method"], suffixes=("_sum", "_re"))
max_dbias = float((chk.bias_sum - chk.bias_re).abs().max())
max_drmse = float((chk.rmse_sum - chk.rmse_re).abs().max())
same_b = bool((chk.boundary_sum == chk.boundary_re).all())
res["invariance"] = dict(
    cells=len(chk),
    max_abs_bias_diff=max_dbias,
    max_abs_rmse_diff=max_drmse,
    boundary_identical=same_b,
    note="bias/RMSE/boundary recomputed from trials equal the summary exactly; the threshold mode only enters coverage_* columns",
)
print("invariance:", res["invariance"])

# also: estimates themselves are single-valued per (scenario,m,regime,replicate,method,parameter)
dup = d3.duplicated(["scenario", "m", "regime", "replicate", "method", "parameter"]).sum()
res["invariance"]["duplicate_estimate_rows"] = int(dup)
# the three coverage columns differ only through the threshold
sub = d3[d3.valid].copy()
res["invariance"]["cal95_equals_f_in_design"] = bool(
    (sub[sub.regime == "design"].finite_sample == sub[sub.regime == "design"].cal95).mean() > 0.99
)

# ---------------------------------------------------------------- 3. cost of 99%
# Approximate standard error of each estimate from the profile F at truth:
#   f = (est - truth)^2 / se^2  =>  se = |est - truth| / sqrt(f)   (valid, f > 0)
val = d3[d3.valid & (d3.f > 0)].copy()
val["se"] = (val.estimate - val.truth).abs() / np.sqrt(val.f)
q = {(r, m, me): (q95, q99) for r, m, me, q95, q99 in
     s3[["regime", "m", "method", "q95_f", "q99_f"]].itertuples(index=False)}
val["q95_f"] = [q[(r, m, me)][0] for r, m, me in zip(val.regime, val.m, val.method)]
val["q99_f"] = [q[(r, m, me)][1] for r, m, me in zip(val.regime, val.m, val.method)]

# decision metric: psi_min (parameter == 1) significant kill = upper CI bound < 0
val["is_psimin"] = val.parameter == 1
val["sig_f"] = val.estimate + np.sqrt(FC) * val.se < 0
val["sig_cal95"] = val.estimate + np.sqrt(val.q95_f) * val.se < 0
val["sig_cal99"] = val.estimate + np.sqrt(val.q99_f) * val.se < 0

rows = []
for (reg, m, me), grp in val.groupby(["regime", "m", "method"]):
    q95, q99 = q[(reg, m, me)]
    wf = np.sqrt(q99 / q95)
    # widths in parameter units, averaged over parameters (each parameter's own units)
    widths = {}
    for mode, qq in (("f", FC), ("cal95", q95), ("cal99", q99)):
        widths[mode] = float(np.median(2 * np.sqrt(qq) * grp.se))
    ps = grp[grp.is_psimin]
    rows.append(dict(
        regime=reg, m=m, method=me,
        coverage_f=float(grp.finite_sample.mean()) if "finite_sample" in grp else np.nan,
        width_f=widths["f"], width_cal95=widths["cal95"], width_cal99=widths["cal99"],
        ratio_cal99_f=widths["cal99"] / widths["f"],
        ratio_cal95_f=widths["cal95"] / widths["f"],
        psi_min_sig_f=float(ps.sig_f.mean()) if len(ps) else np.nan,
        psi_min_sig_cal95=float(ps.sig_cal95.mean()) if len(ps) else np.nan,
        psi_min_sig_cal99=float(ps.sig_cal99.mean()) if len(ps) else np.nan,
        n=len(grp),
    ))
cost = pd.DataFrame(rows)
cost.to_csv(OUT / "cost_by_cell.csv", index=False)

# coverage in the same frame (validation half only, as in summary)
s3v = s3.copy()
eb = s3v[s3v.method == "adaptive-eb"]
res["cost_summary"] = {}
for reg in ["design", "hetero", "hetero+"]:
    x = cost[(cost.regime == reg) & (cost.method == "adaptive-eb")]
    sx = eb[eb.regime == reg]
    res["cost_summary"][reg] = dict(
        adaptive_eb_coverage_f=float(sx.coverage_f.min()),
        adaptive_eb_coverage_cal95_mean=float(sx.coverage_cal95.mean()),
        adaptive_eb_coverage_cal99_min=float(sx.coverage_cal99.min()),
        adaptive_eb_coverage_cal99_mean=float(sx.coverage_cal99.mean()),
        median_width_ratio_cal99_vs_f=float(x.ratio_cal99_f.median()),
        median_width_ratio_cal95_vs_f=float(x.ratio_cal95_f.median()),
        psi_min_significant_f=float(x.psi_min_sig_f.mean()),
        psi_min_significant_cal95=float(x.psi_min_sig_cal95.mean()),
        psi_min_significant_cal99=float(x.psi_min_sig_cal99.mean()),
    )
print(json.dumps(res["cost_summary"], indent=1))

# per-method overall
res["method_summary"] = {}
for me, grp in cost.groupby("method"):
    sm = s3[s3.method == me]
    res["method_summary"][me] = dict(
        coverage_f_min=float(sm.coverage_f.min()), coverage_f_max=float(sm.coverage_f.max()),
        coverage_cal95_mean=float(sm.coverage_cal95.mean()),
        coverage_cal99_min=float(sm.coverage_cal99.min()), coverage_cal99_mean=float(sm.coverage_cal99.mean()),
        width_ratio_cal99_vs_f_median=float(grp.ratio_cal99_f.median()),
        width_ratio_cal99_vs_f_max=float(grp.ratio_cal99_f.max()),
        psi_min_sig_f=float(grp.psi_min_sig_f.mean()),
        psi_min_sig_cal99=float(grp.psi_min_sig_cal99.mean()),
    )
print(pd.DataFrame(res["method_summary"]).T.round(4).to_string())

# threshold table per regime (q95, q99, FC)
res["thresholds"] = {}
for reg in ["design", "hetero", "hetero+"]:
    x = s3[(s3.regime == reg) & (s3.method == "adaptive-eb")]
    res["thresholds"][reg] = dict(
        q95=[float(x.q95_f.min()), float(x.q95_f.max())],
        q99=[float(x.q99_f.min()), float(x.q99_f.max())],
        q95_vs_F=[float(x.q95_f.min() / FC), float(x.q95_f.max() / FC)],
        q99_vs_F=[float(x.q99_f.min() / FC), float(x.q99_f.max() / FC)],
    )

# ---------------------------------------------------------------- 2. cross-study consistency
def load(p, cols):
    df = pd.read_csv(p)
    return df[df.valid][cols + ["scenario", "m", "regime", "method", "parameter", "estimate", "truth", "replicate"]].copy()

d1 = pd.read_csv(TRIALS1)
cols = ["scenario", "m", "regime", "method", "parameter", "estimate", "truth", "valid", "replicate"]
d1 = d1[cols].copy()
# R03.1 trial column names?
print("R03.1 cols", list(pd.read_csv(TRIALS1, nrows=1).columns))

common_m = [5, 8, 12, 20]
common_reg = ["design", "hetero"]
common_truths = [1, 2, 3, 4]
parts = []
for name, df in (("R03.1", d1), ("R03.2", d2 := pd.read_csv(TRIALS2)), ("R03.3", d3)):
    v = df[df.valid & df.method.isin(["adaptive", "adaptive-eb"]) &
           df.m.isin(common_m) & df.regime.isin(common_reg) & df.scenario.isin(common_truths)]
    v = v.copy()
    v["study"] = name
    parts.append(v[["study", "scenario", "m", "regime", "method", "parameter", "estimate", "truth", "replicate"]])
allc = pd.concat(parts, ignore_index=True)

def rmse_table(df):
    out = []
    for (reg, m), grp in df.groupby(["regime", "m"]):
        row = dict(regime=reg, m=m)
        for me in ["adaptive", "adaptive-eb"]:
            x = grp[grp.method == me]
            row["rmse_" + me] = float(np.sqrt(((x.estimate - x.truth) ** 2).mean()))
            row["bias_" + me] = float((x.estimate - x.truth).mean())
        row["reduction_pct"] = 100 * (row["rmse_adaptive"] - row["rmse_adaptive-eb"]) / row["rmse_adaptive"]
        out.append(row)
    return pd.DataFrame(out)

cross = {}
for name, grp in allc.groupby("study"):
    cross[name] = rmse_table(grp)
cross["POOLED"] = rmse_table(allc)
print("\ncross-study adaptive-eb vs adaptive RMSE reduction (common 4 truths x m=5-20 x design/hetero):")
for name, t in cross.items():
    print(name, "cells lower", int((t.reduction_pct > 0).sum()), "/", len(t), "mean %.1f%%" % t.reduction_pct.mean(),
          "range %.1f..%.1f" % (t.reduction_pct.min(), t.reduction_pct.max()))
    t.to_csv(OUT / f"cross_{name}.csv", index=False)

# cluster bootstrap on the pooled data: paired by dataset (scenario,m,regime,replicate)
piv = allc.pivot_table(index=["study", "scenario", "m", "regime", "replicate", "parameter"],
                       columns="method", values="estimate", aggfunc="first").reset_index()
piv = piv.merge(allc.drop_duplicates(["study", "scenario", "m", "regime", "replicate", "parameter"])[
    ["study", "scenario", "m", "regime", "replicate", "parameter", "truth"]],
    on=["study", "scenario", "m", "regime", "replicate", "parameter"])
rng = np.random.default_rng(20261224)
boot = []
keys = piv[["study", "scenario", "m", "regime", "replicate"]].drop_duplicates().reset_index(drop=True)
grp_map = {k: g for k, g in piv.groupby(["study", "scenario", "m", "regime", "replicate"])}
idx = list(grp_map.values())
for b in range(400):
    pick = rng.integers(0, len(idx), len(idx))
    sample = pd.concat([idx[i] for i in pick], ignore_index=True)
    ra = np.sqrt(((sample["adaptive"] - sample["truth"]) ** 2).mean())
    re = np.sqrt(((sample["adaptive-eb"] - sample["truth"]) ** 2).mean())
    boot.append(100 * (ra - re) / ra)
boot = np.array(boot)
res["pooled_common"] = dict(
    datasets=int(len(idx)), rows=int(len(piv)),
    reduction_pct=float(100 * (np.sqrt(((piv["adaptive"] - piv["truth"]) ** 2).mean()) -
                               np.sqrt(((piv["adaptive-eb"] - piv["truth"]) ** 2).mean())) /
                        np.sqrt(((piv["adaptive"] - piv["truth"]) ** 2).mean())),
    bootstrap_ci95=[float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))],
    per_study={k: dict(cells=int(len(t)), lower=int((t.reduction_pct > 0).sum()),
                       mean_pct=float(t.reduction_pct.mean()),
                       min_pct=float(t.reduction_pct.min()), max_pct=float(t.reduction_pct.max()))
               for k, t in cross.items()},
)
print("pooled reduction", res["pooled_common"]["reduction_pct"], "CI", res["pooled_common"]["bootstrap_ci95"])

# cells where eb is worse in R03.3: bootstrap CI for those cells
worse = []
for (reg, m), grp in d3[d3.valid & d3.method.isin(["adaptive", "adaptive-eb"])].groupby(["regime", "m"]):
    ra = np.sqrt(((grp[grp.method == "adaptive"].estimate - grp[grp.method == "adaptive"].truth) ** 2).mean())
    re = np.sqrt(((grp[grp.method == "adaptive-eb"].estimate - grp[grp.method == "adaptive-eb"].truth) ** 2).mean())
    red = 100 * (ra - re) / ra
    if red <= 0:
        # paired cluster bootstrap over datasets
        sub = grp.pivot_table(index=["scenario", "replicate", "parameter"], columns="method", values="estimate").reset_index()
        sub = sub.merge(grp.drop_duplicates(["scenario", "replicate", "parameter"])[["scenario", "replicate", "parameter", "truth"]],
                        on=["scenario", "replicate", "parameter"])
        ds = [g for _, g in sub.groupby(["scenario", "replicate"])]
        bs = []
        for _ in range(400):
            s = pd.concat([ds[i] for i in rng.integers(0, len(ds), len(ds))], ignore_index=True)
            a = np.sqrt(((s["adaptive"] - s["truth"]) ** 2).mean()); e = np.sqrt(((s["adaptive-eb"] - s["truth"]) ** 2).mean())
            bs.append(100 * (a - e) / a)
        worse.append(dict(regime=reg, m=int(m), reduction_pct=float(red),
                          ci95=[float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))]))
res["r033_cells_where_eb_worse"] = worse
print("worse cells:", worse)

# adaptive-eb vs OLS / WLS_known gap: does the 99% threshold change the ranking?
rank = []
for (reg, m), grp in d3[d3.valid].groupby(["regime", "m"]):
    r = {}
    for me in ["OLS", "WLS_known", "WLS_estimated", "shrink50", "adaptive", "adaptive-eb"]:
        x = grp[grp.method == me]
        r[me] = float(np.sqrt(((x.estimate - x.truth) ** 2).mean()))
    rank.append(dict(regime=reg, m=int(m), **r))
rank = pd.DataFrame(rank)
res["r033_rmse_by_cell"] = rank.round(4).to_dict(orient="records")
print(rank.round(3).to_string(index=False))

(OUT / "audit.json").write_text(json.dumps(res, indent=2, default=float))
print("wrote", OUT / "audit.json")
