#!/usr/bin/env python3
"""Bridging correction: is the round-to-round r shift consistent across media? (B9)

Implements docs/bridging-correction-design.md and nothing else. The protocol was
committed before this file existed, so the thresholds below are transcriptions,
not choices.

What it does, in the pre-registered order:

  1. read the deposit's evaluation workbook (no download; it is already local);
  2. reduce each (condition, round) to an equal-weight condition-level mean of r
     over reliable curves (r_info == 0 and r > 0);
  3. for the (R03,R04) bridge set fixed by B8, fit both a round-level additive
     offset and a multiplicative factor, each leave-one-bridge-out;
  4. pick the form with the lower leave-one-bridge-out RMSE, as pre-declared,
     and report both;
  5. apply the two pass criteria - amplitude (RMSE drop >= 15%) and direction
     (>= 80% of bridges shifting the same way);
  6. repeat for K, report-only;
  7. run the three sensitivity checks.

The one thing it cannot do is test transfer to non-bridge conditions, because in
(R03,R04) every condition measured in both rounds is in the bridge set. The
report says so; the numbers here are in-pool by construction.

Usage:
    python3 validation/accuracy/bridging_correction.py            # write the JSON
    python3 validation/accuracy/bridging_correction.py --check    # compare only

--check exists because this file has no automated guard: pytest is listed in
validation/requirements.txt but is not installed in this environment, so nothing
under validation/tests runs in CI. Rather than pretend the numbers are pinned,
the recompute-and-compare is one command away and the report says so.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from validation.tools.xlsx_table import read_first_sheet  # noqa: E402

WORKBOOK = ROOT / "data" / "raw" / "figshare-bw25113-growth-v1" / "BW25113_GrowthDataEvaluation.xlsx"
STRUCTURE = ROOT / "data" / "derived" / "accuracy-deposit-structure.json"
OUT = ROOT / "data" / "derived" / "accuracy-bridging-correction.json"

# Pre-registered thresholds, transcribed from section 4 of the design document.
AMPLITUDE_THRESHOLD = 0.15  # leave-one-bridge-out RMSE must fall by >= 15%
DIRECTION_THRESHOLD = 0.80  # >= 80% of bridges must shift the same way
MIN_BRIDGES_FOR_TRANSFER = 8  # section 5: below this, no transfer to other pairs

HEADER = {
    "label": "Label",
    "assay": "Assay ID",
    "condition": "Condition ID",
    "K": "K",
    "r": "r",
    "K_info": "K_info",
    "r_info": "r_info",
}


def load_curves() -> list[dict]:
    rows = read_first_sheet(WORKBOOK)
    header = [None if name is None else str(name).strip() for name in rows[0]]
    index = {name: position for position, name in enumerate(header)}
    for key, name in HEADER.items():
        if name not in index:
            raise SystemExit(f"{WORKBOOK.name} has no {name!r} column; the sheet layout changed.")

    curves = []
    for row in rows[1:]:
        label = row[index["Label"]]
        if not isinstance(label, str) or not label.startswith("Curve"):
            continue  # the legend block in columns H-J lives on these rows
        curves.append(
            {
                "label": label,
                "round": row[index["Assay ID"]].split("_")[0].replace("Round", "R"),
                "condition": row[index["Condition ID"]],
                "K": row[index["K"]],
                "r": row[index["r"]],
                "K_info": row[index["K_info"]],
                "r_info": row[index["r_info"]],
            }
        )
    return curves


def is_reliable(curve: dict, field: str) -> bool:
    """r_info == 0 and value > 0. Same definition as B8, applied per field.

    K uses K_info, r uses r_info: they are separate quality codes and a curve can
    have a usable r with an unusable K (code 3, detection at the endpoint).
    """
    info = curve["r_info"] if field == "r" else curve["K_info"]
    value = curve[field]
    return info == 0 and isinstance(value, (int, float)) and value > 0


def condition_level(curves: list[dict], field: str, statistic: str) -> dict[tuple[str, str], float]:
    """(condition, round) -> mean (or median) of the field over reliable curves."""
    buckets: dict[tuple[str, str], list[float]] = {}
    for curve in curves:
        if not is_reliable(curve, field):
            continue
        buckets.setdefault((curve["condition"], curve["round"]), []).append(float(curve[field]))
    result: dict[tuple[str, str], float] = {}
    for key, values in buckets.items():
        values.sort()
        if statistic == "median":
            middle = len(values) // 2
            result[key] = values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
        else:
            result[key] = sum(values) / len(values)
    return result


def rmse(values: list[float]) -> float:
    return math.sqrt(sum(value * value for value in values) / len(values)) if values else float("nan")


def bridge_pairs(values: dict[tuple[str, str], float], source: str, target: str) -> list[tuple[str, float, float]]:
    pairs = []
    for (condition, round_id), value in values.items():
        if round_id != source:
            continue
        other = values.get((condition, target))
        if other is not None:
            pairs.append((condition, value, other))
    return sorted(pairs)


def leave_one_out(pairs: list[tuple[str, float, float]], form: str) -> dict:
    """Fit the offset on all-but-one bridge, predict the held-out one.

    With one parameter this is the leave-one-out mean (additive) or the
    leave-one-out mean of the ratio (multiplicative); no optimiser needed, and no
    temptation to tune anything.
    """
    if len(pairs) < 3:
        return {"available": False, "reason": f"only {len(pairs)} bridges; leave-one-out needs at least 3"}

    residuals = []
    predictions = []
    for index, (condition, source, target) in enumerate(pairs):
        others = [pair for position, pair in enumerate(pairs) if position != index]
        if form == "additive":
            offset = sum(other_target - other_source for _, other_source, other_target in others) / len(others)
            predicted = source + offset
        else:
            ratios = [other_target / other_source for _, other_source, other_target in others]
            predicted = source * (sum(ratios) / len(ratios))
        residuals.append(target - predicted)
        predictions.append(
            {
                "condition": condition,
                "source": source,
                "observed": target,
                "predicted": predicted,
                "residual": target - predicted,
            }
        )

    baseline_residuals = [target - source for _, source, target in pairs]
    baseline = rmse(baseline_residuals)
    corrected = rmse(residuals)
    return {
        "available": True,
        "form": form,
        "bridgeCount": len(pairs),
        "baselineRmse": baseline,
        "correctedRmse": corrected,
        "relativeDrop": (baseline - corrected) / baseline if baseline else float("nan"),
        "predictions": predictions,
        "largestResidual": max(predictions, key=lambda entry: abs(entry["residual"])),
    }


def direction_consistency(pairs: list[tuple[str, float, float]]) -> dict:
    shifts = [target - source for _, source, target in pairs]
    positive = sum(1 for shift in shifts if shift > 0)
    negative = sum(1 for shift in shifts if shift < 0)
    zero = sum(1 for shift in shifts if shift == 0)
    majority = max(positive, negative)
    return {
        "positive": positive,
        "negative": negative,
        "zero": zero,
        "majorityDirection": "increase" if positive >= negative else "decrease",
        "majorityCount": majority,
        "fraction": majority / len(pairs),
        "meanShift": sum(shifts) / len(shifts),
        "sdShift": (
            math.sqrt(sum((shift - sum(shifts) / len(shifts)) ** 2 for shift in shifts) / (len(shifts) - 1))
            if len(shifts) > 1
            else float("nan")
        ),
        "meanRelativeShift": sum((target - source) / source for _, source, target in pairs) / len(pairs),
    }


def evaluate(pairs: list[tuple[str, float, float]], label: str) -> dict:
    additive = leave_one_out(pairs, "additive")
    multiplicative = leave_one_out(pairs, "multiplicative")
    candidates = [entry for entry in (additive, multiplicative) if entry.get("available")]
    if not candidates:
        return {"endpoint": label, "additive": additive, "multiplicative": multiplicative, "selected": None}
    selected = min(candidates, key=lambda entry: entry["correctedRmse"])
    direction = direction_consistency(pairs)
    return {
        "endpoint": label,
        "additive": additive,
        "multiplicative": multiplicative,
        "selectedForm": selected["form"],
        "selectionRule": "lower leave-one-bridge-out RMSE; pre-declared in the design document",
        "selected": {
            "baselineRmse": selected["baselineRmse"],
            "correctedRmse": selected["correctedRmse"],
            "relativeDrop": selected["relativeDrop"],
        },
        "direction": direction,
    }


def noise_floor(curves: list[dict], pairs: list[tuple[str, float, float]], source: str, target: str) -> dict:
    """POST-HOC DIAGNOSTIC, not part of the pre-registered protocol.

    The direction criterion counts how many bridges shift the same way, but it
    counts a +0.005 shift the same as a +0.17 one. If the between-bridge SD of
    the shift is barely above the standard error of the difference of two
    condition means, then the sign of a small-shift bridge is a coin flip and the
    count is measuring noise as much as biology.

    This estimates that floor: within-condition, within-round SD of r over
    reliable curves, divided by sqrt(n), combined across the two rounds. It does
    not change any verdict; it exists so the report can say how much of the
    apparent spread is measurement error rather than medium specificity.
    """
    buckets: dict[tuple[str, str], list[float]] = {}
    for curve in curves:
        if not is_reliable(curve, "r"):
            continue
        key = (curve["condition"], curve["round"])
        if key in {(condition, source) for condition, _, _ in pairs} | {(condition, target) for condition, _, _ in pairs}:
            buckets.setdefault(key, []).append(float(curve["r"]))

    per_bridge = []
    for condition, _, _ in pairs:
        left = buckets.get((condition, source), [])
        right = buckets.get((condition, target), [])
        if len(left) < 2 or len(right) < 2:
            continue
        sd_left = statistics.stdev(left)
        sd_right = statistics.stdev(right)
        sem = math.sqrt((sd_left**2) / len(left) + (sd_right**2) / len(right))
        per_bridge.append(
            {
                "condition": condition,
                "nSource": len(left),
                "nTarget": len(right),
                "sdSource": sd_left,
                "sdTarget": sd_right,
                "shiftStandardError": sem,
            }
        )
    if not per_bridge:
        return {"available": False, "reason": "no bridge has two or more reliable curves in both rounds"}
    combined = math.sqrt(sum(entry["shiftStandardError"] ** 2 for entry in per_bridge) / len(per_bridge))
    return {
        "available": True,
        "notPreRegistered": "post-hoc diagnostic added after the pre-registered run; it changes no verdict",
        "bridges": len(per_bridge),
        "typicalShiftStandardError": combined,
        "perBridge": per_bridge,
    }


def decompose(entry: dict) -> dict:
    """POST-HOC: split the observed shift spread into real and noise components.

    With a per-bridge measurement floor `s` and an observed between-bridge SD `d`,
    the excess SD is sqrt(d^2 - s^2) when that is positive. Reporting only `d`
    overstates how medium-specific the shift is; reporting only the excess
    understates the uncertainty. Both are given.
    """
    floor = (entry.get("postHocNoiseFloor") or {}).get("typicalShiftStandardError")
    direction = entry.get("direction") or {}
    observed = direction.get("sdShift")
    if not floor or not observed:
        return {"available": False}
    excess_squared = observed**2 - floor**2
    excess = math.sqrt(excess_squared) if excess_squared > 0 else 0.0
    count = entry["observedBridgeCount"]
    mean = direction["meanShift"]
    standard_error_of_mean = floor / math.sqrt(count)
    corrected = (entry.get("selected") or {}).get("correctedRmse")
    residual_excess = None
    if corrected is not None:
        residual_squared = corrected**2 - floor**2
        residual_excess = math.sqrt(residual_squared) if residual_squared > 0 else 0.0
    return {
        "available": True,
        "notPreRegistered": "post-hoc decomposition of numbers already in this file",
        "observedSdOfShift": observed,
        "measurementFloorSd": floor,
        "noiseVarianceShare": (floor**2) / (observed**2) if observed else None,
        "excessSdOfShift": excess,
        "standardErrorOfMeanShift": standard_error_of_mean,
        "tStatisticOfMeanShift": mean / standard_error_of_mean if standard_error_of_mean else None,
        "correctedResidualSd": corrected,
        "correctedResidualExcessSd": residual_excess,
        "reading": (
            "The mean shift can be non-zero and precisely estimated while the per-medium "
            "consistency is weak: the t statistic describes the mean, the excess SD describes "
            "how far individual media sit from it."
        ),
    }


def verdict(result: dict) -> dict:
    """Apply the two pre-registered criteria to the selected form."""
    if result.get("selected") is None:
        return {"passes": False, "reason": "no form could be fitted"}
    amplitude = result["selected"]["relativeDrop"] >= AMPLITUDE_THRESHOLD
    direction = result["direction"]["fraction"] >= DIRECTION_THRESHOLD
    if amplitude and direction:
        outcome = "both criteria met: H1 holds on this round pair, in-pool"
    elif amplitude:
        outcome = "amplitude met, direction not met: offset exists but is medium-specific"
    elif direction:
        outcome = "direction met, amplitude not met: consistent but too small to be useful"
    else:
        outcome = "neither criterion met: H1 fails on this round pair"
    return {
        "amplitudeMet": amplitude,
        "directionMet": direction,
        "passes": amplitude and direction,
        "outcome": outcome,
        "amplitudeThreshold": AMPLITUDE_THRESHOLD,
        "directionThreshold": DIRECTION_THRESHOLD,
    }


def main() -> int:
    check_only = "--check" in sys.argv
    curves = load_curves()
    structure = json.loads(STRUCTURE.read_text(encoding="utf-8"))
    bridge_sets = {
        pair: count for pair, count in structure["crossRound"]["pairwiseOverlap"].items()
    }

    results = {}
    for field in ("r", "K"):
        values = condition_level(curves, field, "mean")
        median_values = condition_level(curves, field, "median")
        for pair, expected in bridge_sets.items():
            source, target = pair.split("-")
            pairs = bridge_pairs(values, source, target)
            key = f"{field}:{pair}"
            entry = evaluate(pairs, f"{field} {source}->{target}")
            entry["expectedBridgeCount"] = expected
            entry["observedBridgeCount"] = len(pairs)
            entry["bridgeCountMatchesStructure"] = len(pairs) == expected

            # Sensitivity 1: median instead of mean.
            median_pairs = bridge_pairs(median_values, source, target)
            median_entry = evaluate(median_pairs, f"{field} {source}->{target} (median)")
            entry["sensitivityMedian"] = {
                "selectedForm": median_entry.get("selectedForm"),
                "relativeDrop": (median_entry.get("selected") or {}).get("relativeDrop"),
                "directionFraction": median_entry["direction"]["fraction"] if median_entry.get("direction") else None,
            }

            # Sensitivity 2: drop Cond00007.
            without_anchor = [pair_entry for pair_entry in pairs if pair_entry[0] != "Cond00007"]
            drop_entry = evaluate(without_anchor, f"{field} {source}->{target} (no Cond00007)")
            entry["sensitivityWithoutCond00007"] = {
                "bridgeCount": len(without_anchor),
                "selectedForm": drop_entry.get("selectedForm"),
                "relativeDrop": (drop_entry.get("selected") or {}).get("relativeDrop"),
                "directionFraction": drop_entry["direction"]["fraction"] if drop_entry.get("direction") else None,
            }

            # Transfer permission, per section 5.
            entry["transferAllowed"] = len(pairs) >= MIN_BRIDGES_FOR_TRANSFER
            entry["transferRule"] = (
                f"at least {MIN_BRIDGES_FOR_TRANSFER} bridges are required before an offset may be "
                "applied to other round pairs; pre-declared"
            )
            if field == "r":
                entry["verdict"] = verdict(entry)
                if pair == "R03-R04":
                    entry["postHocNoiseFloor"] = noise_floor(curves, pairs, source, target)
                    entry["postHocDecomposition"] = decompose(entry)
            else:
                entry["verdict"] = {"applies": False, "reason": "K is report-only; it has no pass line"}
            results[key] = entry

    payload = {
        "kind": "ecolab.accuracy-bridging-correction",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/bridging_correction.py",
        "protocol": "docs/bridging-correction-design.md (committed before this script existed)",
        "inputs": {
            "workbook": str(WORKBOOK.relative_to(ROOT)),
            "workbookBytes": WORKBOOK.stat().st_size,
            "structure": str(STRUCTURE.relative_to(ROOT)),
            "curveCount": len(curves),
        },
        "readingConvention": {
            "tags": {
                "source": "this file, recomputable from the workbook",
                "viewed": "DEVELOPMENT_ALREADY_VIEWED",
                "marginality": "marginal (a condition-level mean, not one fit)",
                "batch": "cross-batch (the two rounds are different experimental batches)",
                "pool": "in-pool (the bridges are both the fitting set and the evaluation set)",
            },
            "note": "Every number here is in-pool by construction. Section 8 of the protocol explains why transfer to non-bridge conditions cannot be tested with this deposit.",
        },
        "thresholds": {
            "amplitudeRelativeDrop": AMPLITUDE_THRESHOLD,
            "directionFraction": DIRECTION_THRESHOLD,
            "minBridgesForTransfer": MIN_BRIDGES_FOR_TRANSFER,
        },
        "results": results,
    }

    serialised = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if check_only:
        if OUT.read_text(encoding="utf-8") != serialised:
            print(f"{OUT.relative_to(ROOT)} is out of date with the workbook", file=sys.stderr)
            return 1
        print(f"{OUT.relative_to(ROOT)} matches a fresh recomputation")
        return 0
    OUT.write_text(serialised, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    for key, entry in results.items():
        selected = entry.get("selected") or {}
        direction = entry.get("direction") or {}
        print(
            f"{key:12s} bridges={entry['observedBridgeCount']:2d} "
            f"form={entry.get('selectedForm')} "
            f"rmse {selected.get('baselineRmse', float('nan')):.4f} -> {selected.get('correctedRmse', float('nan')):.4f} "
            f"drop={selected.get('relativeDrop', float('nan')):.3f} "
            f"dir={direction.get('fraction', float('nan')):.3f} "
            f"meanShift={direction.get('meanShift', float('nan')):+.4f}"
        )
        if "verdict" in entry and entry["verdict"].get("outcome"):
            print(f"             {entry['verdict']['outcome']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
