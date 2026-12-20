"""R06 optimizer stress test: global reliability of the multi-start WLS fit.

Same 240 random dose-response problems as R05 (seed 20261229): truth log-uniform
inside the inner 90% of the parameter box, OLS weights, noise in {0.01, 0.03, 0.08}.
The reference optimum is the best of 48 scrambled-Sobol starts plus the algebraic
(variable-projection) starts, which is stronger than the 32-Sobol reference of R05.

Start designs compared:

  * ``rand4``        -- R04 design: midpoint + 3 uniform random starts;
  * ``sobol16_r05``  -- R05 stress definition: midpoint + 15 scrambled-Sobol starts;
  * ``prod_r05``     -- R05 production ``_full_starts``: sobol16_r05 + 2 uniform draws;
  * ``sobol8_alg8``  -- midpoint + 7 Sobol + 8 algebraic starts (16 starts);
  * ``prod_r06``     -- R06 production ``_full_starts``: prod_r05 + 8 algebraic (26 starts);
  * ``sobol32``      -- midpoint + 31 scrambled-Sobol starts.

Usage: python validation/research_replication/r06_optimizer_stress.py [--problems 240] [--out DIR] [--workers 8]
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

from validation.models.two_stage_regoes import (
    H, L, _algebraic_starts, _fit_full, _full_starts, _sobol_starts, predict,
)

SEED = 20261229
X = np.r_[0, np.geomspace(.03, 30, 20)]
NOISES = (0.01, 0.03, 0.08)
DESIGNS = ("rand4", "sobol16_r05", "prod_r05", "sobol8_alg8", "prod_r06", "sobol32")


def problem(seed: int):
    rng = np.random.default_rng(seed)
    z_true = rng.uniform(L + 0.05 * (H - L), H - 0.05 * (H - L))
    noise = float(rng.choice(NOISES))
    y = predict(X, z_true) + rng.normal(0.0, noise, len(X))
    return z_true, noise, y


def one(seed: int):
    z_true, noise, y = problem(seed)
    w = np.ones(len(X))
    mid = (L + H) / 2
    alg = _algebraic_starts(X, y, w)
    ref_starts = [mid, *_sobol_starts(47, seed + 555), *alg]
    ref = _fit_full(X, y, w, ref_starts)
    sse_ref = ref[0]
    rng = np.random.default_rng(seed + 7)
    designs = {
        "rand4": [mid, *rng.uniform(L, H, (3, 4))],
        "sobol16_r05": [mid, *_sobol_starts(15, seed + 12345)],
        "prod_r05": [mid, *_sobol_starts(15, seed + 12345), *np.random.default_rng(seed % (2 ** 32)).uniform(L, H, (2, 4))],
        "sobol8_alg8": [mid, *_sobol_starts(7, seed + 12345), *alg],
        "prod_r06": _full_starts(seed, 16, X, y, w),
        "sobol32": [mid, *_sobol_starts(31, seed + 12345)],
    }
    out = dict(seed=seed, noise=noise, sse_ref=float(sse_ref), n_ref_starts=len(ref_starts))
    for name, starts in designs.items():
        t0 = time.perf_counter()
        best = _fit_full(X, y, w, starts)
        dt = time.perf_counter() - t0
        out[f"{name}_gap"] = float((best[0] - sse_ref) / max(sse_ref, 1e-300))
        out[f"{name}_ms"] = float(dt * 1000.0)
        out[f"{name}_n_starts"] = len(starts)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--problems", type=int, default=240)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "r06_out")
    ap.add_argument("--workers", type=int, default=8)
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
            rows = list(pool.map(one, seeds, chunksize=4))
    summary = {}
    for name in DESIGNS:
        gaps = np.array([r[f"{name}_gap"] for r in rows])
        summary[name] = dict(
            n_starts=int(rows[0][f"{name}_n_starts"]),
            gap_gt_1e6=float(np.mean(gaps > 1e-6)),
            gap_gt_1e4=float(np.mean(gaps > 1e-4)),
            gap_gt_1e2=float(np.mean(gaps > 1e-2)),
            n_gap_gt_1e6=int(np.sum(gaps > 1e-6)),
            n_gap_gt_1e2=int(np.sum(gaps > 1e-2)),
            median_gap=float(np.median(gaps)),
            max_gap=float(np.max(gaps)),
            mean_ms=float(np.mean([r[f"{name}_ms"] for r in rows])),
        )
    a.out.mkdir(parents=True, exist_ok=True)
    payload = dict(seed=SEED, problems=a.problems, reference="midpoint + 47 scrambled-Sobol starts + algebraic starts",
                   designs=list(DESIGNS), summary=summary,
                   failing_seeds={name: [int(r["seed"]) for r in rows if r[f"{name}_gap"] > 1e-2] for name in DESIGNS},
                   rows=rows)
    (a.out / "r06_optimizer_stress.json").write_text(json.dumps(payload, indent=2))
    print(json.dumps(summary, indent=2), "elapsed", round(time.time() - t0, 1), "s")
    print("failing seeds (>1%):", payload["failing_seeds"])


if __name__ == "__main__":
    main()
