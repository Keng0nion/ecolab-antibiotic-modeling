"""R05 optimizer stress test: global reliability of the multi-start WLS fit.

Draws 240 random dose-response problems (truth log-uniform inside the inner 90% of
the parameter box, OLS weights, noise in {0.01, 0.03, 0.08}), computes a reference
optimum from 32 scrambled-Sobol starts and measures how often smaller start designs
stop at a worse local optimum (relative SSE gap above 1e-6, 1e-4 and 1e-2).

Start designs compared:
  * ``rand4``   -- R04 design: box midpoint + 3 uniform random starts;
  * ``sobol8``  -- midpoint + 7 scrambled-Sobol starts;
  * ``sobol16`` -- midpoint + 15 scrambled-Sobol starts (R05 default);
  * ``sobol32`` -- midpoint + 31 scrambled-Sobol starts.

Usage: python validation/research_replication/r05_optimizer_stress.py [--problems 600] [--out DIR] [--workers 4]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np
from scipy.stats import qmc

from validation.models.two_stage_regoes import H, L, SIGN, _fit_full, _sobol_starts, fit_two_stage, predict

SEED = 20261229
X = np.r_[0, np.geomspace(.03, 30, 20)]
NOISES = (0.01, 0.03, 0.08)


def problem(seed: int):
    rng = np.random.default_rng(seed)
    z_true = rng.uniform(L + 0.05 * (H - L), H - 0.05 * (H - L))
    noise = float(rng.choice(NOISES))
    y = predict(X, z_true) + rng.normal(0.0, noise, len(X))
    return z_true, noise, y


def one(seed: int):
    z_true, noise, y = problem(seed)
    w = np.ones(len(X))
    ref = fit_two_stage(X, y, w, starts=[L + u * (H - L) for u in qmc.Sobol(d=4, scramble=True, seed=seed + 999).random(32)])
    sse_ref = ref['sse']
    mid = (L + H) / 2
    designs = {}
    rng = np.random.default_rng(seed + 7)
    designs['rand4'] = [mid, *rng.uniform(L, H, (3, 4))]
    for n in (8, 16, 32):
        designs[f'sobol{n}'] = [mid, *_sobol_starts(n - 1, seed + 12345)]
    out = dict(seed=seed, noise=noise, sse_ref=sse_ref)
    for name, starts in designs.items():
        t0 = time.perf_counter()
        best = _fit_full(X, y, w, starts)
        dt = time.perf_counter() - t0
        out[f'{name}_gap'] = float((best[0] - sse_ref) / max(sse_ref, 1e-300))
        out[f'{name}_ms'] = float(dt * 1000.0)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--problems', type=int, default=240)
    ap.add_argument('--out', type=Path, default=Path(__file__).resolve().parent / 'r05_out')
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    seeds = [SEED + i for i in range(a.problems)]
    t0 = time.time()
    if a.workers <= 1:
        rows = []
        for k, seed in enumerate(seeds, 1):
            rows.append(one(seed))
            if k % 20 == 0:
                print(f"progress {k}/{len(seeds)} in {time.time() - t0:.0f}s", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            rows = list(pool.map(one, seeds, chunksize=8))
    names = ['rand4', 'sobol8', 'sobol16', 'sobol32']
    summary = {}
    for name in names:
        gaps = np.array([r[f'{name}_gap'] for r in rows])
        summary[name] = dict(
            gap_gt_1e6=float(np.mean(gaps > 1e-6)), gap_gt_1e4=float(np.mean(gaps > 1e-4)),
            gap_gt_1e2=float(np.mean(gaps > 1e-2)), median_gap=float(np.median(gaps)),
            max_gap=float(np.max(gaps)), mean_ms=float(np.mean([r[f'{name}_ms'] for r in rows])),
        )
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / 'r05_optimizer_stress.json').write_text(json.dumps(dict(seed=SEED, problems=a.problems, summary=summary), indent=2))
    print(json.dumps(summary, indent=2), 'elapsed', round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    main()
