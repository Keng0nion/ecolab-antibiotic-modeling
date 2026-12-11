#!/usr/bin/env python3
"""X3: how far does the built-in development score generalise?

The README quotes a development macro RMSE of 0.00304756 for the bundled 12-curve
dataset. That number is correct and reproducible. It is also measured on four
curves that sit next to the eight training curves in the same plate block, so it
answers "how well does this block predict its own neighbours", not "how well does
it predict the condition".

This script measures both: the development score, and the same training mean
applied to the other complete curves of the same condition. The gap between them
is the point.

No randomness, no downloads, no model fitting beyond a per-time mean.

Usage:
    python3 validation/accuracy/builtin_generalisation.py [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "derived" / "accuracy-builtin-generalisation.json"
BUILTIN = ROOT / "data" / "datasets" / "figshare-bw25113-growth-v1" / "figshare-bw25113-growth-v1.json"
COND00003 = (
    ROOT / "validation" / "datasets" / "figshare-cond00003-replicates-v1"
    / "figshare-cond00003-replicates-v1.json"
)
COND00007 = (
    ROOT / "validation" / "datasets" / "figshare-cond00007-cross-round-v1"
    / "figshare-cond00007-cross-round-v1.json"
)

# The bundled block, from the registry: 8 training + 4 development, Curve00025-36.
# The bundled dataset appends a per-unit suffix ("Curve00025|Round01_0025") while the
# Cond00003 dataset does not ("Curve00025|Round01"), so the block is identified by the
# numeric curve index rather than by the full unit string.
BUILTIN_TRAIN_NUMBERS = set(range(25, 33))
BUILTIN_DEV_NUMBERS = set(range(33, 37))
# The analogous block in Cond00007 Round01: 12 curves, 8 + 4.
COND00007_TRAIN_NUMBERS = set(range(73, 81))
COND00007_DEV_NUMBERS = set(range(81, 85))
FULL_GRID_POINTS = 44


def curve_number(unit: str) -> int | None:
    marker = unit.split("|")[0]
    if not marker.startswith("Curve") or not marker[5:].isdigit():
        return None
    return int(marker[5:])


def load_units(path: Path) -> dict[tuple[str, str], dict[float, float]]:
    document = json.loads(path.read_text(encoding="utf-8"))
    units: dict[tuple[str, str], dict[float, float]] = {}
    for row in document["observations"]:
        key = (row.get("roundId", "single"), row["independentUnitId"])
        units.setdefault(key, {})[float(row["timeHours"])] = float(row["value"])
    return units


def mean_curve(units: dict, keys: list[tuple[str, str]]) -> dict[float, float]:
    times = sorted({time for key in keys for time in units[key]})
    return {
        time: sum(units[key][time] for key in keys if time in units[key])
        / sum(1 for key in keys if time in units[key])
        for time in times
    }


def percentile_nearest_rank(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1))
    return ordered[index]


def percentile_linear(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    lower = int(math.floor(position))
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def score(units: dict, keys: list[tuple[str, str]], reference: dict[float, float]) -> dict:
    per_curve = []
    total_sse = 0.0
    total_points = 0
    for key in keys:
        sse = 0.0
        count = 0
        for time, value in units[key].items():
            if time not in reference:
                continue
            residual = value - reference[time]
            sse += residual * residual
            count += 1
        if count == 0:
            continue
        per_curve.append(math.sqrt(sse / count))
        total_sse += sse
        total_points += count
    if not per_curve:
        return {"curves": 0}
    return {
        "curves": len(per_curve),
        "points": total_points,
        "macroRmse": sum(per_curve) / len(per_curve),
        "pooledRmse": math.sqrt(total_sse / total_points),
        "medianRmse": statistics.median(per_curve),
        "p90NearestRank": percentile_nearest_rank(per_curve, 0.90),
        "p90Linear": percentile_linear(per_curve, 0.90),
        "minRmse": min(per_curve),
        "maxRmse": max(per_curve),
    }


def builtin_block() -> dict:
    units = load_units(BUILTIN)
    train = [key for key in units if curve_number(key[1]) in BUILTIN_TRAIN_NUMBERS]
    dev = [key for key in units if curve_number(key[1]) in BUILTIN_DEV_NUMBERS]
    reference = mean_curve(units, train)
    dev_score = score(units, dev, reference)

    block = BUILTIN_TRAIN_NUMBERS | BUILTIN_DEV_NUMBERS
    big = load_units(COND00003)
    others_full = [
        key for key in big
        if len(big[key]) == FULL_GRID_POINTS and curve_number(key[1]) not in block
    ]
    others_gapped = [
        key for key in big
        if len(big[key]) != FULL_GRID_POINTS and curve_number(key[1]) not in block
    ]
    full_score = score(big, sorted(others_full), reference)
    gapped_score = score(big, sorted(others_gapped), reference)

    by_round: dict[str, dict] = {}
    for key in others_full:
        by_round.setdefault(key[0], []).append(key)
    round_scores = {
        round_id: score(big, sorted(keys), reference) for round_id, keys in sorted(by_round.items())
    }

    return {
        "trainingCurves": len(train),
        "developmentCurves": len(dev),
        "development": dev_score,
        "sameConditionComplete": full_score,
        "sameConditionGapped": gapped_score,
        "sameConditionByRound": round_scores,
        "ratios": {
            "macro": full_score["macroRmse"] / dev_score["macroRmse"],
            "pooled": full_score["pooledRmse"] / dev_score["pooledRmse"],
        },
        "selectionEffect": {
            "note": "the gapped curves are scored on the points they have, which are mostly the flat early phase, so their RMSE is lower than the complete curves' - this is a selection effect, not better prediction",
            "macroDifference": gapped_score["macroRmse"] - full_score["macroRmse"],
            "pooledDifference": gapped_score["pooledRmse"] - full_score["pooledRmse"],
        },
    }


def cond00007_block() -> dict:
    units = load_units(COND00007)
    train = [key for key in units if curve_number(key[1]) in COND00007_TRAIN_NUMBERS]
    dev = [key for key in units if curve_number(key[1]) in COND00007_DEV_NUMBERS]
    reference = mean_curve(units, train)
    dev_score = score(units, sorted(dev), reference)

    by_round: dict[str, list[tuple[str, str]]] = {}
    for key in units:
        if curve_number(key[1]) in COND00007_TRAIN_NUMBERS | COND00007_DEV_NUMBERS:
            continue
        by_round.setdefault(key[0], []).append(key)
    round_scores = {
        round_id: score(units, sorted(keys), reference)
        for round_id, keys in sorted(by_round.items())
    }
    all_others = [key for keys in by_round.values() for key in keys]
    return {
        "trainingCurves": len(train),
        "developmentCurves": len(dev),
        "development": dev_score,
        "otherCurves": score(units, sorted(all_others), reference),
        "otherByRound": round_scores,
    }


def build() -> dict:
    return {
        "kind": "ecolab.accuracy-builtin-generalisation",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/builtin_generalisation.py",
        "purpose": "compare the bundled development score with the same training mean applied to the rest of the condition",
        "definitions": {
            "reference": "per-time arithmetic mean of the training curves",
            "macroRmse": "mean over curves of each curve's own RMSE",
            "pooledRmse": "sqrt(sum of squared residuals / total observations)",
            "p90NearestRank": "the 90th percentile with the nearest-rank rule (ceil(0.9 n) - 1)",
            "p90Linear": "the 90th percentile with linear interpolation, which is what numpy.percentile returns by default",
        },
        "builtin": builtin_block(),
        "cond00007": cond00007_block(),
        "applied": False,
        "appliedNote": "Research report only. src/ untouched, no version bump.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()

    document = build()
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if arguments.check:
        if OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("builtin generalisation does not reproduce the frozen file")
        print("builtin generalisation reproduces the frozen file exactly")
        return

    OUT.write_text(payload, encoding="utf-8")
    block = document["builtin"]
    print(
        f"development  macro {block['development']['macroRmse']:.8f}  "
        f"pooled {block['development']['pooledRmse']:.8f}  ({block['development']['curves']} curves)"
    )
    print(
        f"same condition macro {block['sameConditionComplete']['macroRmse']:.8f}  "
        f"pooled {block['sameConditionComplete']['pooledRmse']:.8f}  "
        f"median {block['sameConditionComplete']['medianRmse']:.5f}  "
        f"p90 {block['sameConditionComplete']['p90NearestRank']:.5f}  "
        f"({block['sameConditionComplete']['curves']} curves)"
    )
    print(f"ratios macro x{block['ratios']['macro']:.2f}  pooled x{block['ratios']['pooled']:.2f}")
    print(
        f"gapped curves macro {block['sameConditionGapped']['macroRmse']:.5f} "
        f"pooled {block['sameConditionGapped']['pooledRmse']:.5f} "
        f"({block['sameConditionGapped']['curves']} curves)"
    )
    for round_id, entry in block["sameConditionByRound"].items():
        print(f"  {round_id}: {entry['curves']} curves macro {entry['macroRmse']:.5f}")
    print(
        f"cond00007 development macro {document['cond00007']['development']['macroRmse']:.5f}  "
        f"other curves macro {document['cond00007']['otherCurves']['macroRmse']:.5f}"
    )
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
