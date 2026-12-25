"""Expanded parameter-recovery benchmark for the R03.1 upgrade (validation program 1.1.0).

Extends the delivered recovery design (2 designs x 2 noise levels x 300 replicates = 1200 fits)
to 6 designs x 3 noise levels x 400 replicates = 7200 fits:

* designs : broad, narrow, very_narrow, wide, sparse (m=5), dense (m=20)
* noise   : 0.03, 0.10, 0.15
* seed    : 20261221 (per-cell SeedSequence([SEED, design_index, noise_index]))

The estimator is imported unchanged from ``recovery.py`` (4 starts, analytic Jacobian,
bounds L/H). Outputs: expanded_recovery_trials.csv, expanded_recovery_summary.csv,
expanded_recovery_config.json.

Usage:
    python validation/research_replication/expanded_recovery.py [--replicates 400] [--out DIR] [--workers 4]
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import scipy  # noqa: E402
from recovery import TRUE, estimate, predict  # noqa: E402

SEED = 20261221
DESIGNS = {
    "broad": np.r_[0, np.geomspace(.03, 30, 11)],
    "narrow": np.r_[0, np.geomspace(.3, 3, 11)],
    "very_narrow": np.r_[0, np.geomspace(.5, 2.5, 11)],
    "wide": np.r_[0, np.geomspace(.01, 100, 11)],
    "sparse": np.r_[0, np.geomspace(.03, 30, 4)],
    "dense": np.r_[0, np.geomspace(.03, 30, 19)],
}
NOISES = (0.03, 0.10, 0.15)
NAMES = ["a", "b", "k", "m"]


def run_cell(task):
    d_idx, design, n_idx, noise, replicates = task
    c = DESIGNS[design]
    rng = np.random.default_rng(np.random.SeedSequence([SEED, d_idx, n_idx]))
    rows = []
    for i in range(replicates):
        y = predict(c, TRUE) + rng.normal(0, noise, len(c))
        p, ok, edge, rank, cond, sse = estimate(c, y, rng)
        rows.append(dict(design=design, noise=noise, replicate=i, success=bool(ok), boundary=bool(edge),
                         rank=int(rank), condition=float(cond), sse=float(sse),
                         **{k: float(v) for k, v in zip(NAMES, p)}))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replicates", type=int, default=400)
    ap.add_argument("--out", type=Path, default=_HERE)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tasks = [(d_idx, design, n_idx, noise, a.replicates)
             for d_idx, design in enumerate(DESIGNS) for n_idx, noise in enumerate(NOISES)]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        blocks = list(pool.map(run_cell, tasks))
    rows = [r for block in blocks for r in block]
    summary = []
    for d_idx, design in enumerate(DESIGNS):
        for n_idx, noise in enumerate(NOISES):
            sub = [r for r in rows if r["design"] == design and r["noise"] == noise]
            good = [r for r in sub if r["success"]]
            vals = np.array([[r[k] for k in NAMES] for r in good])
            rel = np.abs((vals - TRUE) / TRUE)
            for j, k in enumerate(NAMES):
                summary.append(dict(design=design, noise=noise, parameter=k, truth=float(TRUE[j]), n=a.replicates,
                                    success=len(good), boundary=sum(r["boundary"] for r in sub),
                                    median_condition=float(np.median([r["condition"] for r in good])),
                                    bias=float(np.mean(vals[:, j] - TRUE[j])),
                                    rmse=float(np.sqrt(np.mean((vals[:, j] - TRUE[j]) ** 2))),
                                    median_abs_relative_error=float(np.median(rel[:, j])),
                                    within_20pct=float(np.mean(rel[:, j] <= .2))))
    with (out / "expanded_recovery_trials.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with (out / "expanded_recovery_summary.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    config = dict(seed=SEED, repetitions=a.replicates, truth=TRUE.tolist(),
                  lower=[.001, -20, .1, .001], upper=[5, -.001, 8, 100],
                  numpy=np.__version__, scipy=scipy.__version__, python=platform.python_version(),
                  starts=4, noise=list(NOISES), designs={k: v.tolist() for k, v in DESIGNS.items()},
                  nFits=len(rows), seconds=round(time.time() - t0, 1))
    (out / "expanded_recovery_config.json").write_text(json.dumps(config, indent=2))
    print(f"{len(rows)} fits in {time.time() - t0:.0f}s; success {sum(r['success'] for r in rows)}; boundary {sum(r['boundary'] for r in rows)}", flush=True)
    for d in DESIGNS:
        line = [f"{d}:"]
        for noise in NOISES:
            sub = [r for r in summary if r["design"] == d and r["noise"] == noise]
            line.append(f"noise={noise} boundary={sub[0]['boundary']} " + " ".join(f"{r['parameter']}:rmse={r['rmse']:.2f}" for r in sub))
        print(" | ".join(line), flush=True)


if __name__ == "__main__":
    main()
