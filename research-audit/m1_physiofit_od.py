#!/usr/bin/env python3
"""M1 functional comparison: PhysioFit 3.4.1 model_1 on the canonical BW25113 OD600 curves.

PhysioFit's model_1 is the steady-state batch model with lag phase:
    X(t) = X0                         for t < t_lag
    X(t) = X0 * exp(mu * (t - t_lag)) for t >= t_lag
It has no carrying capacity / plateau and no OD baseline/scale nuisance.

EcoLab's latent growth model is a logistic population with carrying capacity K
and an OD observation layer OD = baselineOd + scaleOd * (N/K), with no lag.
The model definitions differ, so this is a functional comparison, not a
numerical benchmark.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from physiofit.base.fitter import PhysioFitter
from physiofit.models.model_1 import ChildModel


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=20261227)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text())
    curves = defaultdict(list)
    for row in data["observations"]:
        curves[row["independentUnitId"]].append((float(row["timeHours"]), float(row["value"])))
    out = {}
    t0 = time.time()
    for idx, uid in enumerate(sorted(curves)):
        np.random.seed(args.seed + idx)
        pts = sorted(curves[uid])
        df = pd.DataFrame({"time": [p[0] for p in pts], "X": [p[1] for p in pts]})
        rec = dict(unit=uid, n=len(df), status="FAILED")
        try:
            model = ChildModel(df)
            model.get_params()
            model.args = {"Degradation constants": {}}
            fitter = PhysioFitter(data=model.data, model=model, mc=False, iterations=0, sd=1.0, debug_mode=False)
            fitter.optimize()
            opt = np.asarray(fitter.parameter_stats["optimal"], float)
            x0, mu, t_lag = float(opt[0]), float(opt[1]), float(opt[2])
            pred = model.simulate(list(opt), model.data.drop("time", axis=1), model.time_vector, model.args)[:, 0]
            resid = df["X"].to_numpy() - pred
            rec.update(status="OK", X_0=x0, growth_rate_per_h=mu, t_lag_h=t_lag,
                       sse=float(np.sum(resid ** 2)), rmse=float(np.sqrt(np.mean(resid ** 2))),
                       n_params=3, bounds={k: list(v) for k, v in model.bounds.items()})
        except Exception as exc:  # noqa: BLE001
            rec["error"] = repr(exc)
        out[uid] = rec
        print(uid, rec["status"], rec.get("growth_rate_per_h"), rec.get("rmse"), flush=True)
    payload = dict(kind="ecolab.m1.physiofit_od", dataset=str(args.dataset),
                   dataset_sha256=sha256_file(args.dataset),
                   physiofit_version=__import__("importlib.metadata", fromlist=["version"]).version("physiofit"),
                   numpy_version=np.__version__, pandas_version=pd.__version__,
                   model="PhysioFit model_1: Steady-state batch model with lag phase and degradation of metabolites (X only)",
                   seed=args.seed, seed_note="np.random.seed(seed + curve_index) before each differential_evolution call",
                   curves=out, elapsed_seconds=round(time.time() - t0, 2))
    (args.out / "physiofit_od.json").write_text(json.dumps(payload, indent=2))
    print("elapsed", payload["elapsed_seconds"])


if __name__ == "__main__":
    main()
