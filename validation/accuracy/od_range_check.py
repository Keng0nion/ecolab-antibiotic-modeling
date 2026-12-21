#!/usr/bin/env python3
"""Observation-model check: where does the measured OD actually sit? (B4)

The pre-registered condition for B4 is: report the OD range and the share of
high-density points first, and stop if that share is low. The reason is that the
project's OD layer is linear in N/K, and the linearity of an OD600 reading breaks
down well before saturation - above roughly 0.6 the relationship bends and a linear
observation model is the wrong instrument.

So this script answers one question only: is any of the local data in the regime
where a linear OD layer is questionable? If not, B4 stops here rather than spending
effort on an observation-model revision that the data cannot evaluate.

Usage:
    python3 validation/accuracy/od_range_check.py [--json-out PATH]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "validation" / "datasets"

# Thresholds fixed before the run: the linear-OD regime is commonly taken to end
# around 0.6, and 1.0 is unambiguous saturation territory.
THRESHOLDS = (0.6, 1.0)


def quantile(sorted_values, fraction):
    if not sorted_values:
        return None
    index = min(int(round(fraction * (len(sorted_values) - 1))), len(sorted_values) - 1)
    return sorted_values[index]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", default="data/derived/accuracy-od-range.json")
    arguments = parser.parse_args()

    per_dataset = {}
    pooled = []
    for directory in sorted(DATASETS.glob("figshare-*")):
        path = directory / f"{directory.name}.json"
        if not path.exists():
            continue
        document = json.loads(path.read_text(encoding="utf-8"))
        values = [float(row["value"]) for row in document["observations"]]
        pooled.extend(values)
        ordered = sorted(values)
        per_dataset[directory.name] = {
            "observations": len(values),
            "min": ordered[0],
            "max": ordered[-1],
            "median": quantile(ordered, 0.5),
            "p99": quantile(ordered, 0.99),
            "shareAtOrAbove": {
                str(threshold): sum(1 for value in values if value >= threshold) / len(values)
                for threshold in THRESHOLDS
            },
            "pointsAtOrAbove": {
                str(threshold): sum(1 for value in values if value >= threshold)
                for threshold in THRESHOLDS
            },
        }

    ordered = sorted(pooled)
    pooled_summary = {
        "observations": len(pooled),
        "min": ordered[0],
        "max": ordered[-1],
        "median": quantile(ordered, 0.5),
        "p99": quantile(ordered, 0.99),
        "shareAtOrAbove": {
            str(threshold): sum(1 for value in pooled if value >= threshold) / len(pooled)
            for threshold in THRESHOLDS
        },
    }

    # The stop condition is decided per dataset, not on the pool: pooling hides the
    # one dataset that does reach the nonlinear regime behind three that never leave it.
    # A single point at 0.606 is not a regime; a tenth of a percent is the cut used to
    # separate "touches the boundary" from "lives beyond it".
    above = {
        name: entry["shareAtOrAbove"]["0.6"] >= 0.001 for name, entry in per_dataset.items()
    }
    marginal = {
        name: 0.0 < entry["shareAtOrAbove"]["0.6"] < 0.001 for name, entry in per_dataset.items()
    }
    stop = not any(above.values())

    document = {
        "kind": "ecolab.accuracy-od-range",
        "schemaVersion": "1.0.0",
        "generatedBy": "validation/accuracy/od_range_check.py",
        "thresholds": list(THRESHOLDS),
        "perDataset": per_dataset,
        "pooled": pooled_summary,
        "decision": {
            "linearOdRegimeEndsAround": 0.6,
            "datasetsReachingNonlinearRegime": [name for name, flag in above.items() if flag],
            "datasetsTouchingBoundaryOnly": [name for name, flag in marginal.items() if flag],
            "datasetsEntirelyLinear": [name for name, flag in above.items() if not flag and not marginal[name]],
            "stopB4": stop,
            "reason": ("every local dataset stays below 0.6, so a nonlinear observation model cannot be evaluated and B4 stops at the report"
                       if stop else
                       "one dataset reaches 0.6 and beyond, so B4 does not stop, but the evidence for a nonlinear observation model rests on that dataset alone"),
        },
        "role": "DEVELOPMENT_ALREADY_VIEWED",
    }

    out = Path(arguments.json_out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    print("dataset | n | min | median | max | share>=0.6 | share>=1.0")
    for name, entry in per_dataset.items():
        print(f"{name} | {entry['observations']} | {entry['min']:.4f} | {entry['median']:.4f} | "
              f"{entry['max']:.4f} | {entry['shareAtOrAbove']['0.6'] * 100:.2f}% | "
              f"{entry['shareAtOrAbove']['1.0'] * 100:.2f}%")
    print(f"pooled | {pooled_summary['observations']} | {pooled_summary['min']:.4f} | "
          f"{pooled_summary['median']:.4f} | {pooled_summary['max']:.4f} | "
          f"{pooled_summary['shareAtOrAbove']['0.6'] * 100:.2f}% | "
          f"{pooled_summary['shareAtOrAbove']['1.0'] * 100:.2f}%")
    print(f"stop B4: {stop}")
    try:
        shown = out.relative_to(ROOT)
    except ValueError:
        shown = out
    print(f"wrote {shown}")


if __name__ == "__main__":
    main()
