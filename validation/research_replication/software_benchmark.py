"""Independent numerical benchmark of the two-stage Regoes fit.

Compares the production ``fit_two_stage`` (OLS stage two) against a separate
``scipy.optimize.least_squares`` implementation written directly from Eq. (1) in
natural-log parameter space, with deterministic multi-start.  The production
``stage_one`` and ``fit_two_stage`` are imported for the shared stage-one slopes and
the engine timing comparison; the reference fit itself is independent.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np
from scipy.optimize import least_squares
from scipy.special import expit

from validation.models.two_stage_regoes import NAMES, fit_two_stage, stage_one

L = np.log([.001, .001, .1, .0001])
H = np.log([5, 20, 8, 100])
SIGN = np.array([1, -1, 1, 1])


def independent_fit(c, y, n_starts=40, seed=20261221):
    c = np.asarray(c, float); y = np.asarray(y, float)
    def model(z):
        a, b, k, m = np.exp(z) * SIGN
        q = expit(k * np.log(c / m) - np.log(-b / a))
        return a * (1 - q) + b * q
    rng = np.random.default_rng(seed)
    best = None
    starts = [np.log([0.4, 1.2, 1.4, 1.0])] + [rng.uniform(L, H) for _ in range(n_starts - 1)]
    for z0 in starts:
        z0 = np.clip(z0, L + 1e-6, H - 1e-6)
        res = least_squares(lambda z: model(z) - y, z0, bounds=(L, H), xtol=1e-12, ftol=1e-12, gtol=1e-12, max_nfev=2000)
        if best is None or res.cost < best.cost:
            best = res
    return np.exp(best.x) * SIGN, float(2.0 * best.cost)


def run(csv_path, out):
    rows = list(csv.DictReader(open(csv_path, newline="")))
    groups = stage_one(rows)
    c = np.array([g["concentration"] for g in groups]); y = np.array([g["slope"] for g in groups])
    t0 = time.perf_counter(); fit = fit_two_stage(c, y, np.ones(len(y))); t_engine = time.perf_counter() - t0
    est = np.exp(fit["z"]) * SIGN
    t0 = time.perf_counter(); ref, sse_ref = independent_fit(c, y); t_ref = time.perf_counter() - t0
    result = dict(file=str(csv_path), n_groups=len(y), engine_seconds=t_engine, reference_seconds=t_ref,
                  engine_parameters=dict(zip(NAMES, map(float, est))),
                  reference_parameters=dict(zip(NAMES, map(float, ref))),
                  max_relative_difference=float(np.max(np.abs(est - ref) / np.abs(ref))),
                  engine_sse=float(fit["sse"]), reference_sse=sse_ref,
                  sse_relative_difference=float(abs(fit["sse"] - sse_ref) / max(abs(sse_ref), 1e-300)))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run(a.csv, a.out)
