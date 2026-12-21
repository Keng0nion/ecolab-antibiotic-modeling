"""Summarise simulation cells with the independent recomputation route."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np
import pandas as pd
from scipy.stats import f as f_dist

from validation.research_replication.independent_recompute import (
    coverage_counts, joint_coverage, mcse, wilson_interval,
)


def summarise(cells_dir: Path, out: Path, kind: str):
    files = sorted(Path(cells_dir).glob(f"{kind}_*.csv"))
    if not files:
        raise SystemExit("no cells")
    d = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    rows = []
    for (s, m, regime, method, param), g in d.groupby(["scenario", "m", "regime", "method", "parameter"], sort=True):
        est = g["estimate"].to_numpy(float); truth = g["truth"].to_numpy(float)
        valid = g["valid"].to_numpy(bool) & np.isfinite(est)
        covered = valid & (g["F"].to_numpy(float) <= f_dist.ppf(0.95, 1, 17))
        covered_hk = valid & (g["F"].to_numpy(float) <= np.maximum(1.0, g["hksj"].to_numpy(float)) * f_dist.ppf(0.95, 1, 17))
        cnt = coverage_counts(covered, valid)
        lo, hi, _, _ = wilson_interval(cnt["C"], cnt["V"])
        lo_n, hi_n, _, _ = wilson_interval(cnt["C"], cnt["N"])
        err = est[valid] - truth[valid]
        rel = err / np.abs(truth[valid]) if np.any(truth[valid] != 0) else np.full(len(err), np.nan)
        rows.append(dict(scenario=int(s), m=int(m), regime=regime, method=method, parameter=param,
                         N=cnt["N"], V=cnt["V"], C=cnt["C"], C_over_V=cnt["C_over_V"], C_over_N=cnt["C_over_N"],
                         wilson_low=lo, wilson_high=hi, mcse=mcse(cnt["C_over_V"], cnt["V"]),
                         coverage_mhk=float(covered_hk.sum() / cnt["V"]) if cnt["V"] else np.nan,
                         bias=float(np.mean(err)) if len(err) else np.nan,
                         rmse=float(np.sqrt(np.mean(err ** 2))) if len(err) else np.nan,
                         rel_rmse=float(np.sqrt(np.mean(rel ** 2))) if len(err) else np.nan,
                         boundary_rate=float(np.nanmean(g["boundary"].to_numpy(float))) if len(g) else np.nan,
                         valid_rate=cnt["V"] / cnt["N"], failure_rate=1 - cnt["V"] / cnt["N"],
                         median_log_width=float(g["log_width"].median(skipna=True)) if g["log_width"].notna().any() else np.nan,
                         touch_bound_rate=float(g["touch_bound"].mean(skipna=True)) if g["touch_bound"].notna().any() else np.nan,
                         mean_dropped_groups=float(g["dropped_groups"].mean()) if "dropped_groups" in g else 0.0))
    per = pd.DataFrame(rows)
    per.to_csv(out / f"{kind}_per_parameter.csv", index=False)
    # dataset-level joint coverage: pivot covered flag; all four params valid & covered
    d["covered"] = d["valid"] & (d["F"] <= f_dist.ppf(0.95, 1, 17))
    joint = []
    for (s, m, regime, method), g in d.groupby(["scenario", "m", "regime", "method"], sort=True):
        p = g.pivot_table(index="replicate", columns="parameter", values="covered", aggfunc="first")
        v = g.pivot_table(index="replicate", columns="parameter", values="valid", aggfunc="first")
        if p.shape[1] != 4:
            continue
        jc = joint_coverage(p.to_numpy(bool), v.to_numpy(bool).all(axis=1))
        joint.append(dict(scenario=int(s), m=int(m), regime=regime, method=method, **{f"joint_{k}": val for k, val in jc.items()}))
    pd.DataFrame(joint).to_csv(out / f"{kind}_joint.csv", index=False)
    print("cells", len(files), "rows", len(d), "per-parameter rows", len(per), "joint rows", len(joint))


if __name__ == "__main__":
    summarise(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
