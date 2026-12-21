#!/usr/bin/env python3
"""W3: how often does a single curve decline after its peak?

V1's phase analysis said the shape error sits in the transition and plateau
phases, where the empirical mean curve declines after its peak. A mean can decline
for two very different reasons: most curves decline a little, or a few curves
decline a lot. The second case is a different problem and needs a different
answer, so this counts curves rather than averages them.

Descriptive only. No model is added.

Protocol: docs/w1-w3-design.md section 4.
Usage:
    python3 validation/accuracy/peak_decline.py [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))

import shape_models  # noqa: E402

OUT = ROOT / "data" / "derived" / "accuracy-peak-decline.json"
DATASETS = ROOT / "validation" / "datasets"

# Transcribed from the protocol, section 4.2.
DROP_THRESHOLD = 0.005
SENSITIVITY_THRESHOLD = 0.002
PEAK_BANDS = ("low", "mid", "high")


def curve_decline(curve: dict) -> dict:
    values = curve["values"]
    times = curve["times"]
    peak_value = max(values)
    peak_index = values.index(peak_value)
    final_value = values[-1]
    drop = peak_value - final_value
    span = times[-1] - times[peak_index]
    return {
        "unit": curve["unit"],
        "condition": curve["condition"],
        "round": curve["round"],
        "peakTimeHours": times[peak_index],
        "peakOd": peak_value,
        "finalOd": final_value,
        "drop": drop,
        "rate": (drop / span) if span > 0 else None,
        "declines": drop > DROP_THRESHOLD,
        "declinesSensitivity": drop > SENSITIVITY_THRESHOLD,
    }


def summarise(rows: list[dict]) -> dict:
    if not rows:
        return {"curves": 0}
    drops = sorted(row["drop"] for row in rows)
    rates = sorted(row["rate"] for row in rows if row["rate"] is not None)
    return {
        "curves": len(rows),
        "declineFraction": sum(1 for row in rows if row["declines"]) / len(rows),
        "declineFractionSensitivity": sum(1 for row in rows if row["declinesSensitivity"]) / len(rows),
        "medianDrop": drops[len(drops) // 2],
        "maxDrop": drops[-1],
        "medianRate": rates[len(rates) // 2] if rates else None,
        "medianPeakTimeHours": sorted(row["peakTimeHours"] for row in rows)[len(rows) // 2],
        "medianPeakOd": sorted(row["peakOd"] for row in rows)[len(rows) // 2],
    }


def by_peak_band(rows: list[dict]) -> dict:
    ordered = sorted(rows, key=lambda row: row["peakOd"])
    size = max(1, len(ordered) // 3)
    bands = {
        "low": ordered[:size],
        "mid": ordered[size : 2 * size],
        "high": ordered[2 * size :],
    }
    return {
        name: {
            "curves": len(members),
            "peakOdRange": [members[0]["peakOd"], members[-1]["peakOd"]] if members else None,
            "declineFraction": (
                sum(1 for row in members if row["declines"]) / len(members) if members else None
            ),
        }
        for name, members in bands.items()
    }


def build() -> dict:
    cond00003 = shape_models.load_curves("figshare-cond00003-replicates-v1")
    cond00007 = shape_models.load_curves("figshare-cond00007-cross-round-v1")
    panel = shape_models.load_curves("figshare-cross-condition-panel-v1")

    groups = {}
    for label, curves in (("cond00003", cond00003), ("cond00007", cond00007), ("panel", panel)):
        rows = [curve_decline(curve) for curve in curves]
        entry = {"overall": summarise(rows), "byPeakBand": by_peak_band(rows)}
        if label == "cond00007":
            entry["byRound"] = {
                round_id: summarise([row for row in rows if row["round"] == round_id])
                for round_id in sorted({row["round"] for row in rows})
            }
        if label == "panel":
            per_condition = {}
            for condition_id in sorted({row["condition"] for row in rows}):
                per_condition[condition_id] = summarise(
                    [row for row in rows if row["condition"] == condition_id]
                )
            entry["byCondition"] = per_condition
            top = sorted(
                per_condition.items(), key=lambda item: -item[1]["declineFraction"]
            )[:5]
            entry["highestDeclineConditions"] = [
                {"condition": condition, **summary} for condition, summary in top
            ]
        groups[label] = entry

    overall_fraction = {
        label: groups[label]["overall"]["declineFraction"] for label in groups
    }
    if all(value >= 0.40 for value in overall_fraction.values()) and (
        sum(overall_fraction.values()) / len(overall_fraction) >= 0.50
    ):
        verdict = "widespread"
    elif any(
        entry.get("declineFraction", 0) >= 0.80
        for entry in groups.get("panel", {}).get("byCondition", {}).values()
    ) or any(
        entry.get("declineFraction", 0) >= 0.80
        for entry in groups.get("cond00007", {}).get("byRound", {}).values()
    ):
        verdict = "confined"
    else:
        verdict = "cannot_tell"

    return {
        "kind": "ecolab.accuracy-peak-decline",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/peak_decline.py",
        "protocol": "docs/w1-w3-design.md section 4 (committed before this script existed)",
        "thresholds": {
            "drop": DROP_THRESHOLD,
            "sensitivity": SENSITIVITY_THRESHOLD,
            "rule": "a curve declines if peak - final exceeds the threshold",
        },
        "groups": groups,
        "verdict": verdict,
        "verdictRule": {
            "widespread": "every dataset >= 40% and the mean >= 50%",
            "confined": "overall below that, but one round or one condition >= 80%",
            "cannot_tell": "neither",
        },
        "caveat": "The deposit has no well or plate field, so a plate-reader artefact cannot be tested. Round is not a substitute for well.",
        "applied": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()

    document = shape_models.sanitize(build())
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if arguments.check:
        if OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("peak decline does not reproduce the frozen file")
        print("peak decline reproduces the frozen file exactly")
        return

    OUT.write_text(payload, encoding="utf-8")
    for label, entry in document["groups"].items():
        overall = entry["overall"]
        print(
            f"{label:11} curves {overall['curves']:5}  decline {overall['declineFraction'] * 100:5.1f}%  "
            f"median drop {overall['medianDrop']:.4f}  median peak t {overall['medianPeakTimeHours']:.1f}h"
        )
    print("by peak band:")
    for label, entry in document["groups"].items():
        bands = entry["byPeakBand"]
        print(
            f"  {label:11} low {bands['low']['declineFraction']:.2f}  "
            f"mid {bands['mid']['declineFraction']:.2f}  high {bands['high']['declineFraction']:.2f}"
        )
    print(f"verdict: {document['verdict']}")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
