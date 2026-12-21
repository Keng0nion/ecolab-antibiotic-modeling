"""Build manuscript tables/figures and paired comparisons from simulation cells."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import f as f_dist

from validation.research_replication.independent_recompute import coverage_counts, joint_coverage, wilson_interval


def paired_joint(cells: Path, kind: str, out: Path):
    files = sorted(Path(cells).glob(f"{kind}_*.csv"))
    d = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    d["covered"] = d["valid"] & (d["F"] <= f_dist.ppf(0.95, 1, 17))
    rows = []
    for (s, m, regime), g in d.groupby(["scenario", "m", "regime"]):
        p = g.pivot_table(index="replicate", columns=["method", "parameter"], values="covered", aggfunc="first")
        v = g.pivot_table(index="replicate", columns=["method", "parameter"], values="valid", aggfunc="first")
        methods = sorted({x[0] for x in p.columns})
        joint = {}
        for meth in methods:
            cols = [c for c in p.columns if c[0] == meth]
            if len(cols) != 4:
                continue
            joint[meth] = p[cols].to_numpy(bool).all(axis=1)
        if "OLS" not in joint:
            continue
        for meth in methods:
            if meth == "OLS" or meth not in joint:
                continue
            diff = joint[meth].astype(float) - joint["OLS"].astype(float)
            rows.append(dict(scenario=int(s), m=int(m), regime=regime, contrast=f"{meth} - OLS",
                             n=len(diff), mean_diff=float(diff.mean()),
                             se=float(diff.std(ddof=1) / np.sqrt(len(diff))) if len(diff) > 1 else np.nan))
    pd.DataFrame(rows).to_csv(out / f"{kind}_paired_joint.csv", index=False)
    return pd.DataFrame(rows)


def main(conf: Path, pilot: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    per = pd.read_csv(conf / "conf_per_parameter.csv")
    joint = pd.read_csv(conf / "conf_joint.csv")
    pil = pd.read_csv(pilot / "pilot_per_parameter.csv")
    # method x regime summary averaged over truths, m, parameters
    g = per.groupby(["regime", "method"]).agg(
        coverage=("C_over_V", "mean"), valid_rate=("valid_rate", "mean"),
        rmse=("rmse", "mean"), boundary=("boundary_rate", "mean"),
        touch_bound=("touch_bound_rate", "mean"), n_cells=("C_over_V", "size")).reset_index()
    jg = joint.groupby(["regime", "method"]).agg(joint_coverage=("joint_C_over_V", "mean")).reset_index()
    # pilot widths (exploratory 50-rep width subsample)
    w = pil.groupby(["regime", "method"]).agg(median_log_width=("median_log_width", "median")).reset_index()
    summ = g.merge(jg, on=["regime", "method"], how="left").merge(w, on=["regime", "method"], how="left")
    summ.to_csv(out / "table2_confirmation_summary.csv", index=False)
    # markdown table
    lines = ["| Regime | Method | Marginal C/V | Joint C/V | Valid rate | RMSE | Boundary | Median log width (pilot) |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    order_r = ["design", "hetero", "tau", "contam", "lod_naive", "lod_tobit"]
    order_m = ["OLS", "WLS", "fixed", "adaptive", "adaptive-eb"]
    for reg in order_r:
        for meth in order_m:
            row = summ[(summ.regime == reg) & (summ.method == meth)]
            if row.empty:
                continue
            r = row.iloc[0]
            lines.append(f"| {reg} | {meth} | {r.coverage:.3f} | {r.joint_coverage:.3f} | {r.valid_rate:.3f} | {r.rmse:.3f} | {r.boundary:.3f} | {r.median_log_width:.2f} |")
    (out / "table2_confirmation_summary.md").write_text("\n".join(lines) + "\n")
    # per truth/m for adaptive-eb
    sub = per[per.method == "adaptive-eb"].copy()
    sub.to_csv(out / "table3_adaptive_eb_by_cell.csv", index=False)
    # paired joint
    pair = paired_joint(conf / "cells", "conf", out)
    # figure 1: marginal and joint coverage
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, col, title in [(axes[0], "coverage", "Marginal coverage (C/V)"), (axes[1], "joint_coverage", "Joint coverage (all 4)")]:
        piv = summ.pivot(index="regime", columns="method", values=col).reindex(order_r)[order_m]
        im = ax.imshow(piv.to_numpy(float), vmin=0.0, vmax=1.0, cmap="viridis", aspect="auto")
        ax.set_xticks(range(len(order_m))); ax.set_xticklabels(order_m, rotation=30, ha="right")
        ax.set_yticks(range(len(order_r))); ax.set_yticklabels(order_r)
        for i in range(piv.shape[0]):
            for j in range(piv.shape[1]):
                v = piv.iloc[i, j]
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", color="white" if v < 0.55 else "black", fontsize=8)
        ax.set_title(title)
    fig.colorbar(im, ax=axes, fraction=0.025, pad=0.02)
    fig.suptitle("Confirmation grid: coverage by regime and method (500 replicates/cell)")
    fig.tight_layout()
    fig.savefig(out / "fig1_coverage_heatmap.png", dpi=300)
    plt.close(fig)
    # figure 2: valid rate and RMSE
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for meth in order_m:
        s = summ[summ.method == meth].set_index("regime").reindex(order_r)
        axes[0].plot(order_r, s["valid_rate"], marker="o", label=meth)
        axes[1].plot(order_r, s["rmse"], marker="o", label=meth)
    axes[0].set_ylabel("Valid-fit rate"); axes[1].set_ylabel("Mean RMSE (log10 CFU/mL/h)")
    for ax in axes:
        ax.set_xticks(range(len(order_r))); ax.set_xticklabels(order_r, rotation=30, ha="right"); ax.grid(alpha=0.3)
    axes[1].legend(fontsize=8, ncol=2)
    fig.tight_layout(); fig.savefig(out / "fig2_valid_rmse.png", dpi=300); plt.close(fig)
    print(summ.round(3).to_string(index=False))
    print("paired rows", len(pair))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
