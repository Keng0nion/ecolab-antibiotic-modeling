#!/usr/bin/env python3
"""M1 functional comparison: EcoLab latent growth model on the canonical BW25113 OD600 curves."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "validation").exists():
    ROOT = ROOT / "repo"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from validation.models.profile import fit_latent_growth  # noqa: E402
from validation.models.registry import load_growth_model_parameters  # noqa: E402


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
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = json.loads(args.dataset.read_text())
    curves = defaultdict(list)
    for row in data["observations"]:
        curves[row["independentUnitId"]].append((float(row["timeHours"]), float(row["value"])))
    params = load_growth_model_parameters()
    out = {}
    t0 = time.time()
    for uid in sorted(curves):
        pts = sorted(curves[uid])
        t = np.array([p[0] for p in pts], float)
        y = np.array([p[1] for p in pts], float)
        rec = dict(unit=uid, n=len(t), status="FAILED")
        try:
            fit = fit_latent_growth(t, y, [uid] * len(t), params)
            p = fit["parameters"]
            rec.update(status=fit.get("status"), psiMax_log10_per_h=float(p["psiMaxLog10PerHour"]),
                       psiMax_ln_per_h=float(p["psiMaxLog10PerHour"]) * float(np.log(10.0)),
                       log10_N0=float(p["initialStates.pooled.log10PopulationDensity"]),
                       baseline_od=float(fit["nuisance"]["baselineOd"]),
                       scale_od=float(fit["nuisance"]["scaleOd"]),
                       sse=float(fit["sumSquaredError"]),
                       rmse=float(fit["metrics"]["macroRmse"]),
                       carrying_capacity_log10=float(params.carrying_capacity_log10))
        except Exception as exc:  # noqa: BLE001
            rec["error"] = repr(exc)
        out[uid] = rec
        print(uid, rec["status"], rec.get("psiMax_ln_per_h"), rec.get("rmse"), flush=True)
    payload = dict(kind="ecolab.m1.ecolab_od", dataset=str(args.dataset),
                   dataset_sha256=sha256_file(args.dataset),
                   model="EcoLab latent logistic growth with OD baseline/scale nuisance (no lag)",
                   curves=out, elapsed_seconds=round(time.time() - t0, 2))
    (args.out / "ecolab_od.json").write_text(json.dumps(payload, indent=2))
    print("elapsed", payload["elapsed_seconds"])


if __name__ == "__main__":
    main()
