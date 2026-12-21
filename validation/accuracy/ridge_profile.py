#!/usr/bin/env python3
"""V2: what does moving along the N0-psi ridge actually cost?

psi and log10 N0 trade off along one direction when K is fixed, so a fitted
parameter pair is not a parameter estimate. This script pins N0 on a grid,
refits psi at each point, and reports two things separately: how much psi moves,
and how much the predicted curve moves.

Protocol: docs/ridge-profile-design.md (committed before this file existed).
Usage:
    python3 validation/accuracy/ridge_profile.py [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))

from shared_n0 import golden_section, latent_fraction, linear_fit  # noqa: E402

OUT = ROOT / "data" / "derived" / "accuracy-ridge-profile.json"
DATASETS = ROOT / "validation" / "datasets"

LOG10_K = 9.0
LN10 = math.log(10.0)
N0_GRID = [2.0 + 0.25 * step for step in range(19)]
PSI_BOUNDS = (0.05, 2.0)
BAND = 1.05

TARGETS = (
    ("cond00003", "figshare-cond00003-replicates-v1", None),
    ("cond00007", "figshare-cond00007-cross-round-v1", "Round04"),
    ("panel", "figshare-cross-condition-panel-v1", None),
)


def first_curve(dataset: str, round_id: str | None) -> dict:
    path = DATASETS / dataset / f"{dataset}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    grouped: dict[str, dict[float, float]] = {}
    rounds: dict[str, str] = {}
    for row in document["observations"]:
        if round_id is not None and row.get("roundId") != round_id:
            continue
        unit = row["independentUnitId"]
        grouped.setdefault(unit, {})[float(row["timeHours"])] = float(row["value"])
        rounds[unit] = row.get("roundId", "single")
    unit = sorted(grouped)[0]
    times = sorted(grouped[unit])
    return {
        "unit": unit,
        "round": rounds[unit],
        "times": times,
        "values": [grouped[unit][t] for t in times],
    }


def sse_at(curve: dict, psi: float, log10_n0: float) -> float:
    fractions = latent_fraction(curve["times"], psi, 10.0 ** (log10_n0 - LOG10_K))
    sse, _, _ = linear_fit(curve["values"], fractions)
    return sse


def profile(curve: dict) -> dict:
    points = []
    for log10_n0 in N0_GRID:
        psi, value = golden_section(
            lambda candidate: sse_at(curve, candidate, log10_n0),
            *PSI_BOUNDS,
            iterations=60,
        )
        rmse = math.sqrt(value / len(curve["times"]))
        fractions = latent_fraction(curve["times"], psi, 10.0 ** (log10_n0 - LOG10_K))
        _, baseline, scale = linear_fit(curve["values"], fractions)
        predicted = [baseline + scale * f for f in fractions]
        points.append(
            {
                "log10N0": log10_n0,
                "psiMax": psi / LN10,
                "sse": value,
                "rmse": rmse,
                "predicted": predicted,
            }
        )
    best = min(points, key=lambda p: p["rmse"])
    band = [p for p in points if p["rmse"] <= BAND * best["rmse"]]
    centre = min(band, key=lambda p: abs(p["log10N0"] - 4.25))
    spreads = []
    for point in band:
        spreads.append(
            max(abs(a - b) for a, b in zip(point["predicted"], centre["predicted"]))
        )
    return {
        "unit": curve["unit"],
        "round": curve["round"],
        "points": len(curve["times"]),
        "grid": [
            {
                "log10N0": p["log10N0"],
                "psiMax": p["psiMax"],
                "rmse": p["rmse"],
            }
            for p in points
        ],
        "minimum": {
            "log10N0": best["log10N0"],
            "psiMax": best["psiMax"],
            "rmse": best["rmse"],
        },
        "band": {
            "rule": f"rmse <= {BAND} x rmse_min",
            "log10N0Range": [band[0]["log10N0"], band[-1]["log10N0"]],
            "psiMaxRange": [
                min(p["psiMax"] for p in band),
                max(p["psiMax"] for p in band),
            ],
            "rmseRange": [min(p["rmse"] for p in band), max(p["rmse"] for p in band)],
            "pointCount": len(band),
            "maxPredictionDifference": max(spreads),
            "psiRelativeChange": (
                (max(p["psiMax"] for p in band) - min(p["psiMax"] for p in band))
                / min(p["psiMax"] for p in band)
            ),
            "rmseRelativeChange": (
                (max(p["rmse"] for p in band) - min(p["rmse"] for p in band))
                / min(p["rmse"] for p in band)
            ),
        },
    }


def build() -> dict:
    results = {}
    for label, dataset, round_id in TARGETS:
        results[label] = profile(first_curve(dataset, round_id))
    return {
        "kind": "ecolab.accuracy-ridge-profile",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/ridge_profile.py",
        "protocol": "docs/ridge-profile-design.md (committed before this script existed)",
        "inputs": {
            "n0Grid": N0_GRID,
            "band": BAND,
            "log10K": LOG10_K,
            "selection": "sorted(independentUnitId)[0]",
        },
        "results": results,
        "reading": (
            "Along the ridge psi moves by tens of percent while the predicted curve "
            "moves by thousandths of an OD unit. Prediction and parameter are two "
            "different precisions and the second one cannot be read off the first."
        ),
        "applied": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()

    document = build()
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if arguments.check:
        if OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("ridge profile does not reproduce the frozen file")
        print("ridge profile reproduces the frozen file exactly")
        return

    OUT.write_text(payload, encoding="utf-8")
    for label, entry in document["results"].items():
        band = entry["band"]
        print(
            f"{label:11} band N0 {band['log10N0Range'][0]:.2f}-{band['log10N0Range'][1]:.2f}  "
            f"psi {band['psiMaxRange'][0]:.4f}-{band['psiMaxRange'][1]:.4f} "
            f"({band['psiRelativeChange'] * 100:+.1f}%)  "
            f"rmse {band['rmseRange'][0]:.5f}-{band['rmseRange'][1]:.5f} "
            f"({band['rmseRelativeChange'] * 100:+.1f}%)  "
            f"max curve diff {band['maxPredictionDifference']:.5f}"
        )
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
