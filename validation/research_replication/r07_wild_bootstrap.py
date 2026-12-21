"""R07 E: feasibility prototype for wild-bootstrap calibration of the profile-F threshold.

For each dataset (R06 simulate() design, seed 20261226, regimes tau/contam, m in
{12,40}) the production adaptive-eb fit and the standard F-at-truth statistics are
computed.  Then B Rademacher wild-bootstrap samples are generated from the fitted
curve and residuals, each refitted (full) and its four restricted fits at the fitted
null are solved; the 95th percentiles of F_j* (per parameter) and of max_j F_j*
(joint) define calibrated thresholds.  Coverage of the truth under the standard and
wild-calibrated thresholds is compared.

Usage:
    python validation/research_replication/r07_wild_bootstrap.py --replicates 10 --B 19 \
        --workers 8 --out <dir>
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_HERE = Path(__file__).resolve().parent
for _p in (str(_ROOT), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
import pandas as pd
from scipy.stats import f as f_dist

from validation.models.two_stage_regoes import (
    L, H, NAMES, SIGN, _adaptive_eb_full, _fit_full, _restricted_fit,
    fit_two_stage, predict, profile_f_statistics, stage_one,
)
from validation.research_replication.r06_validation import SEED, TRUTHS, simulate

REGIMES = ("tau", "contam")
M_LIST = (12, 40)
BOOT_SEED = 20261231


def _boot_f(c, y, w, z_hat, sse_hat, rng):
    """One wild-bootstrap replicate: return F_j* at z_hat (null = fitted curve)."""
    n = len(y)
    mu = predict(c, z_hat)
    resid = y - mu
    v = rng.choice(np.array([-1.0, 1.0]), size=n)
    yb = mu + resid * v
    best = _fit_full(c, yb, w, [z_hat])
    if best is None or not np.isfinite(best[0]):
        return None
    sse_b, r = best
    if sse_b <= 1e-25:
        return None
    F = np.full(4, np.inf)
    for j in range(4):
        sse_j, _, ok = _restricted_fit(c, yb, w, j, float(z_hat[j]), r.x)
        if not ok or not np.isfinite(sse_j):
            sse_j2, _, ok2 = _restricted_fit(c, yb, w, j, float(z_hat[j]), z_hat)
            if ok2 and np.isfinite(sse_j2):
                sse_j = min(sse_j, sse_j2)
            else:
                continue
        F[j] = (n - 4) * max(sse_j / sse_b - 1.0, 0.0)
    return F


def trial(task):
    scenario, m, regime, rep, B = task
    rows, truth, z_true, meta = simulate(scenario, m, regime, rep)
    groups = stage_one(rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    n = len(y)
    w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=True)
    t0 = time.perf_counter()
    fit = fit_two_stage(c, y, w)
    if fit is None:
        return dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, valid=False)
    F_truth, ok = profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
    t_std = time.perf_counter() - t0
    if not ok.all():
        return dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, valid=False)
    fcrit = float(f_dist.ppf(0.95, 1, n - 4))
    std_cov = F_truth <= fcrit
    rng = np.random.default_rng(np.random.SeedSequence([BOOT_SEED, scenario, m, REGIMES.index(regime), rep]))
    t1 = time.perf_counter()
    Fstar = []
    for _ in range(B):
        fb = _boot_f(c, y, w, fit["z"], fit["sse"], rng)
        if fb is not None:
            Fstar.append(fb)
    t_boot = time.perf_counter() - t1
    if len(Fstar) < max(5, B // 2):
        return dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, valid=False)
    Fstar = np.array(Fstar)
    q_j = np.quantile(Fstar, 0.95, axis=0)
    q_max = float(np.quantile(Fstar.max(axis=1), 0.95))
    cal_cov = F_truth <= q_j
    joint_std = bool(std_cov.all())
    joint_cal = bool(cal_cov.all())
    joint_max = bool(F_truth.max() <= q_max)
    return dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, valid=True,
                n_boot=len(Fstar), B=B, t_std_s=t_std, t_boot_s=t_boot,
                std_marginal=float(std_cov.mean()), std_joint=float(joint_std),
                cal_marginal=float(cal_cov.mean()), cal_joint=float(joint_cal),
                cal_max_joint=float(joint_max),
                q_ratio_max=float(q_max / fcrit),
                q_ratio_mean=float(np.mean(q_j / fcrit)),
                F_max=float(F_truth.max()), fcrit=fcrit)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=10)
    ap.add_argument("--B", type=int, default=19)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tasks = [(s, m, g, i, a.B) for s in range(len(TRUTHS)) for m in M_LIST for g in REGIMES
             for i in range(a.replicates)]
    rows = []
    if a.workers <= 1:
        for task in tasks:
            rows.append(trial(task))
    else:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            for k, res in enumerate(pool.map(trial, tasks, chunksize=2), 1):
                rows.append(res)
                if k % 100 == 0:
                    print(f"wild progress {k}/{len(tasks)} in {time.time()-t0:.0f}s", flush=True)
    d = pd.DataFrame(rows)
    d.to_csv(a.out / "r07_wild_bootstrap_trials.csv", index=False)
    summary = []
    for (m, regime), grp in d.groupby(["m", "regime"], sort=True):
        val = grp[grp.valid]
        summary.append(dict(m=int(m), regime=regime, n=int(len(grp)), n_valid=int(len(val)),
                            std_marginal=float(val.std_marginal.mean()) if len(val) else None,
                            std_joint=float(val.std_joint.mean()) if len(val) else None,
                            cal_marginal=float(val.cal_marginal.mean()) if len(val) else None,
                            cal_joint=float(val.cal_joint.mean()) if len(val) else None,
                            cal_max_joint=float(val.cal_max_joint.mean()) if len(val) else None,
                            mean_q_ratio_max=float(val.q_ratio_max.mean()) if len(val) else None,
                            mean_std_s=float(val.t_std_s.mean()) if len(val) else None,
                            mean_boot_s=float(val.t_boot_s.mean()) if len(val) else None,
                            cost_ratio=float((val.t_boot_s / val.t_std_s).mean()) if len(val) else None))
    pd.DataFrame(summary).to_csv(a.out / "r07_wild_bootstrap_summary.csv", index=False)
    payload = dict(kind="ecolab.research.r07_wild_bootstrap", schemaVersion="1.0.0",
                   seed=SEED, boot_seed=BOOT_SEED, B=a.B, replicates=a.replicates,
                   mList=list(M_LIST), regimes=list(REGIMES), truths=TRUTHS.tolist(),
                   summary=summary, elapsed_seconds=round(time.time() - t0, 1),
                   note=("Prototype only: wild bootstrap from fitted curve with Rademacher weights, "
                         "B replicates, warm-started single-start refits; cost ratio = bootstrap time / "
                         "standard profile-F time per dataset."))
    (a.out / "r07_wild_bootstrap.json").write_text(json.dumps(payload, indent=2))
    print(pd.DataFrame(summary).to_string(index=False), flush=True)
    print("elapsed", payload["elapsed_seconds"], "s", flush=True)


if __name__ == "__main__":
    main()
