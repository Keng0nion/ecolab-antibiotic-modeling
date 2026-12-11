#!/usr/bin/env python3
"""W1a + W2: does smoothing explain the gain a parametric shape gets?

V1 compared parametric shapes against a per-time arithmetic mean and found the
shapes losing on dense data and winning when only a few curves were available.
That comparison could not say whether the win came from the shape or from the
smoothing: a 4-parameter curve smooths by construction, so "logistic beats the
empirical mean at k = 1" may be a statement about noise, not about biology.

This script adds the missing arm - a kernel smoother with its bandwidth chosen by
cross-validation inside the training set - and reruns the comparison at the
interval the product actually uses (k = 8 training curves, 4 development).

It also finishes V1's uncompleted pooled-fit arm.

Protocol: docs/w1-w3-design.md (committed before this file existed).
Usage:
    python3 validation/accuracy/smoothing_vs_shape.py [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))
sys.path.insert(0, str(ROOT))

import shape_models  # noqa: E402
from validation.tools.rng import Xoshiro128SS  # noqa: E402

OUT_SHAPE = ROOT / "data" / "derived" / "accuracy-smoothing-vs-shape.json"
OUT_POOLED = ROOT / "data" / "derived" / "accuracy-pooled-arm.json"
OUT_COVERAGE = ROOT / "data" / "derived" / "accuracy-coverage-causes.json"
SIGMA_AUDIT = ROOT / "data" / "derived" / "accuracy-sigma-audit.json"

BANDWIDTHS = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
K_VALUES = (4, 8)
REFERENCE_K = (1, 2)
CALIBRATION = 2
LARGE_CALIBRATION = 6
SUBSAMPLE_SEED = 20261211
SUBSAMPLE_DRAWS = 20
SUBSAMPLE_SIZE = 12


# ---------------------------------------------------------------------------
# smoothing
# ---------------------------------------------------------------------------
def kernel_predict(train: list[dict], times: list[float], bandwidth: float) -> list[float]:
    """Nadaraya-Watson mean over every training observation, weighted in time."""
    observations = [
        (time, value) for curve in train for time, value in zip(curve["times"], curve["values"])
    ]
    out = []
    for target in times:
        numerator = 0.0
        denominator = 0.0
        for time, value in observations:
            weight = math.exp(-0.5 * ((time - target) / bandwidth) ** 2)
            numerator += weight * value
            denominator += weight
        out.append(numerator / denominator if denominator > 0 else float("nan"))
    return out


def choose_bandwidth(train: list[dict], times: list[float]) -> dict:
    """Leave-one-training-curve-out. Never touches the evaluation curves."""
    if len(train) < 2:
        return {"bandwidth": 1.0, "rule": "k=1: no inner split possible, grid median used", "scores": {}}
    scores = {}
    for bandwidth in BANDWIDTHS:
        total = 0.0
        count = 0
        for index, curve in enumerate(train):
            rest = train[:index] + train[index + 1 :]
            predicted = kernel_predict(rest, times, bandwidth)
            for time, value in zip(curve["times"], curve["values"]):
                if time in times:
                    residual = value - predicted[times.index(time)]
                    total += residual * residual
                    count += 1
        scores[str(bandwidth)] = math.sqrt(total / count) if count else float("nan")
    best = min(scores, key=lambda key: scores[key])
    return {"bandwidth": float(best), "rule": "leave-one-training-curve-out", "scores": scores}


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------
def evaluate_condition(train: list[dict], calibration: list[dict], holdout: list[dict]) -> dict:
    # The grid must cover every group: a training curve can miss a late time point
    # that the held-out curves have, and indexing a shorter grid raises.
    times = sorted({t for curve in train + calibration + holdout for t in curve["times"]})
    baseline = shape_models.mean_curve(train, times)
    floor_residuals = [
        value - baseline[times.index(time)]
        for curve in holdout
        for time, value in zip(curve["times"], curve["values"])
    ]

    choice = choose_bandwidth(train, times)
    smoothed = kernel_predict(train, times, choice["bandwidth"])

    predictors = {
        "mean": (lambda time, table={t: v for t, v in zip(times, baseline)}: table[time], True, 0),
        "smooth": (lambda time, table={t: v for t, v in zip(times, smoothed)}: table[time], True, 1),
    }
    extra = {}
    for form in ("logistic", "richards"):
        fit = shape_models.fit_form(form, times, baseline)
        extra[form] = {
            "converged": fit["converged"],
            "nuAtBound": (
                fit["parameters"].get("nu") is not None
                and (abs(fit["parameters"]["nu"] - 3.0) < 1e-6 or abs(fit["parameters"]["nu"] + 0.9) < 1e-6)
            ),
        }
        predictors[form] = (
            (lambda time, fit=fit, form=form: fit["parameters"]["baseline"]
             + fit["parameters"]["scale"] * shape_models.shape(form, fit["parameters"], [time])[0]),
            fit["converged"],
            fit["parameterCount"],
        )

    row = {
        "trainCurves": len(train),
        "calibrationCurves": len(calibration),
        "holdoutCurves": len(holdout),
        "betweenCurveFloor": shape_models.pooled_rmse(floor_residuals),
        "bandwidth": choice["bandwidth"],
        "bandwidthRule": choice["rule"],
        "methods": {},
    }

    for name, (predict, converged, parameter_count) in predictors.items():
        residuals = [
            value - predict(time)
            for curve in holdout
            for time, value in zip(curve["times"], curve["values"])
        ]
        scores = []
        for curve in calibration:
            worst = 0.0
            for time, value in zip(curve["times"], curve["values"]):
                worst = max(worst, abs(value - predict(time)))
            scores.append(worst)
        radius = max(scores) if scores else float("nan")
        covered = 0
        for curve in holdout:
            worst = 0.0
            for time, value in zip(curve["times"], curve["values"]):
                worst = max(worst, abs(value - predict(time)))
            covered += 1 if worst <= radius else 0
        entry = {
            "rmse": shape_models.pooled_rmse(residuals),
            "converged": converged,
            "parameters": parameter_count,
            "band": {
                "radius": radius,
                "targetCoverage": CALIBRATION / (CALIBRATION + 1),
                "empiricalCoverage": covered / len(holdout) if holdout else None,
                "curves": len(holdout),
            },
        }
        if name in extra:
            entry.update(extra[name])
        row["methods"][name] = entry
    return row


def summarise(rows: list[dict]) -> dict:
    if not rows:
        return {}
    total_curves = sum(row["holdoutCurves"] for row in rows)
    out = {}
    for name in ("mean", "smooth", "logistic", "richards"):
        weights = [row["methods"][name]["rmse"] ** 2 * row["holdoutCurves"] for row in rows]
        out[name] = {
            "rmse": math.sqrt(sum(weights) / total_curves),
            "convergedFraction": sum(1 for row in rows if row["methods"][name]["converged"]) / len(rows),
            "coverage": (
                sum((row["methods"][name].get("band") or {}).get("empiricalCoverage") or 0 for row in rows)
                / len(rows)
            ),
        }
    baseline = out["mean"]["rmse"]
    for name in out:
        out[name]["gainVsMean"] = (baseline - out[name]["rmse"]) / baseline if baseline else None
    return out


def evaluate_panel(panel: list[dict]) -> dict:
    conditions: dict[str, list[dict]] = {}
    for curve in panel:
        conditions.setdefault(curve["condition"], []).append(curve)
    results = {}
    for k in K_VALUES + REFERENCE_K:
        rows = []
        for condition_id in sorted(conditions):
            members = conditions[condition_id]
            if len(members) < k + CALIBRATION + 1:
                continue
            rows.append(evaluate_condition(members[:k], members[k : k + CALIBRATION], members[k + CALIBRATION :]))
        results[str(k)] = {"conditions": rows, "pooled": summarise(rows)}
    return results


def evaluate_subsample(curves: list[dict]) -> dict:
    """Twenty fixed draws of 12 curves from Cond00003, then the same k-split."""
    rng = Xoshiro128SS(SUBSAMPLE_SEED)
    pool = list(curves)
    results = {}
    for k in K_VALUES + REFERENCE_K:
        rows = []
        for _ in range(SUBSAMPLE_DRAWS):
            order = list(range(len(pool)))
            rng.shuffle(order)
            drawn = [pool[index] for index in order[:SUBSAMPLE_SIZE]]
            if len(drawn) < k + CALIBRATION + 1:
                continue
            rows.append(evaluate_condition(drawn[:k], drawn[k : k + CALIBRATION], drawn[k + CALIBRATION :]))
        results[str(k)] = {"draws": len(rows), "conditions": rows, "pooled": summarise(rows)}
    return results


# ---------------------------------------------------------------------------
# W1a pooled arm
# ---------------------------------------------------------------------------
def pooled_arm(curves: list[dict]) -> dict:
    train = [curve for index, curve in enumerate(curves) if index % 5 != 0]
    holdout = [curve for index, curve in enumerate(curves) if index % 5 == 0]
    times = [t for curve in train for t in curve["times"]]
    values = [v for curve in train for v in curve["values"]]
    out = {}
    for form in ("logistic", "gompertz", "richards", "baranyi-roberts", "delayed-logistic"):
        fit = shape_models.fit_form(form, times, values)
        residuals = []
        for curve in holdout:
            for time, value in zip(curve["times"], curve["values"]):
                fraction = shape_models.shape(form, fit["parameters"], [time])
                if fraction is None:
                    continue
                predicted = fit["parameters"]["baseline"] + fit["parameters"]["scale"] * fraction[0]
                residuals.append(value - predicted)
        out[form] = {
            "rmse": shape_models.pooled_rmse(residuals),
            "converged": fit["converged"],
            "inSampleRmse": fit["rmse"],
            "parameters": fit["parameterCount"],
        }
    return {
        "trainCurves": len(train),
        "holdoutCurves": len(holdout),
        "forms": out,
        "note": "every training observation pooled into one least-squares problem; this is the arm V1's protocol required and did not run",
    }


# ---------------------------------------------------------------------------
# W1b coverage causes
# ---------------------------------------------------------------------------
def coverage_causes(panel: list[dict]) -> dict:
    conditions: dict[str, list[dict]] = {}
    for curve in panel:
        conditions.setdefault(curve["condition"], []).append(curve)
    rows = []
    for condition_id in sorted(conditions):
        members = conditions[condition_id]
        if len(members) < 4 + LARGE_CALIBRATION + 1:
            continue
        train = members[:4]
        times = sorted({t for curve in members for t in curve["times"]})
        baseline = shape_models.mean_curve(train, times)
        entry = {"condition": condition_id}
        for calibration_size in (CALIBRATION, LARGE_CALIBRATION):
            calibration = members[4 : 4 + calibration_size]
            holdout = members[4 + calibration_size :]
            scores = []
            for curve in calibration:
                worst = 0.0
                for time, value in zip(curve["times"], curve["values"]):
                    worst = max(worst, abs(value - baseline[times.index(time)]))
                scores.append(worst)
            radius = max(scores)
            covered = 0
            holdout_scores = []
            for curve in holdout:
                worst = 0.0
                for time, value in zip(curve["times"], curve["values"]):
                    worst = max(worst, abs(value - baseline[times.index(time)]))
                holdout_scores.append(worst)
                covered += 1 if worst <= radius else 0
            entry[f"c{calibration_size}"] = {
                "targetCoverage": calibration_size / (calibration_size + 1),
                "empiricalCoverage": covered / len(holdout) if holdout else None,
                "medianCalibrationScore": sorted(scores)[len(scores) // 2],
                "medianHoldoutScore": (
                    sorted(holdout_scores)[len(holdout_scores) // 2] if holdout_scores else None
                ),
            }
            if entry[f"c{calibration_size}"]["medianCalibrationScore"]:
                entry[f"c{calibration_size}"]["holdoutToCalibrationRatio"] = (
                    entry[f"c{calibration_size}"]["medianHoldoutScore"]
                    / entry[f"c{calibration_size}"]["medianCalibrationScore"]
                )
        rows.append(entry)

    def mean_of(key: str) -> float | None:
        values = [row["c2"][key] for row in rows if row["c2"].get(key) is not None]
        return sum(values) / len(values) if values else None

    gap_small = 1.0 - (mean_of("empiricalCoverage") or 0) / (CALIBRATION / (CALIBRATION + 1))
    large = [row["c6"]["empiricalCoverage"] for row in rows if row["c6"].get("empiricalCoverage") is not None]
    mean_large = sum(large) / len(large) if large else 0.0
    gap_large = 1.0 - mean_large / (LARGE_CALIBRATION / (LARGE_CALIBRATION + 1))
    ratios = [row["c2"]["holdoutToCalibrationRatio"] for row in rows if row["c2"].get("holdoutToCalibrationRatio")]

    return {
        "conditions": len(rows),
        "rows": rows,
        "summary": {
            "gapWithTwoCalibrationCurves": gap_small,
            "gapWithSixCalibrationCurves": gap_large,
            "gapShrankByMoreThanHalf": gap_large < 0.5 * gap_small,
            "medianHoldoutToCalibrationRatio": sorted(ratios)[len(ratios) // 2] if ratios else None,
            "exchangeabilityViolated": (sorted(ratios)[len(ratios) // 2] > 1.2) if ratios else None,
        },
    }


def build() -> tuple[dict, dict, dict]:
    audit = json.loads(SIGMA_AUDIT.read_text(encoding="utf-8"))
    read_upper = audit["summary"]["readNoiseUpperBound"]

    panel = shape_models.load_curves("figshare-cross-condition-panel-v1")
    cond00003 = shape_models.load_curves("figshare-cond00003-replicates-v1")

    shape_document = {
        "kind": "ecolab.accuracy-smoothing-vs-shape",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/smoothing_vs_shape.py",
        "protocol": "docs/w1-w3-design.md (committed before this script existed)",
        "inputs": {
            "bandwidths": list(BANDWIDTHS),
            "bandwidthRule": "leave-one-training-curve-out, inside the training set only",
            "kValues": list(K_VALUES),
            "referenceK": list(REFERENCE_K),
            "calibrationCurves": CALIBRATION,
            "subsampleSeed": SUBSAMPLE_SEED,
            "subsampleDraws": SUBSAMPLE_DRAWS,
            "subsampleSize": SUBSAMPLE_SIZE,
            "readNoiseUpperBound": read_upper,
            "productDefault": {"curves": 12, "training": 8, "development": 4},
        },
        "panel": evaluate_panel(panel),
        "cond00003Subsample": evaluate_subsample(cond00003),
        "applied": False,
    }

    pooled_document = {
        "kind": "ecolab.accuracy-pooled-arm",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/smoothing_vs_shape.py",
        "protocol": "docs/shape-model-design.md section 4, the arm V1 did not run",
        "cond00003": pooled_arm(cond00003),
        "cond00007Round04": pooled_arm(
            [c for c in shape_models.load_curves("figshare-cond00007-cross-round-v1") if c["round"] == "Round04"]
        ),
        "applied": False,
    }

    coverage_document = {
        "kind": "ecolab.accuracy-coverage-causes",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/smoothing_vs_shape.py",
        "protocol": "docs/w1-w3-design.md section 2",
        "result": coverage_causes(panel),
        "applied": False,
    }
    return shape_document, pooled_document, coverage_document


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()

    shape_document, pooled_document, coverage_document = build()
    payloads = [
        (OUT_SHAPE, shape_document),
        (OUT_POOLED, pooled_document),
        (OUT_COVERAGE, coverage_document),
    ]
    if arguments.check:
        for path, document in payloads:
            text = json.dumps(shape_models.sanitize(document), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
            if path.read_text(encoding="utf-8") != text:
                raise SystemExit(f"{path.name} does not reproduce")
        print("smoothing vs shape reproduces all three frozen files")
        return

    for path, document in payloads:
        path.write_text(
            json.dumps(shape_models.sanitize(document), indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )

    for label, block in (("panel", shape_document["panel"]), ("cond00003", shape_document["cond00003Subsample"])):
        print(f"== {label}")
        for k, entry in block.items():
            pooled = entry["pooled"]
            if not pooled:
                continue
            print(
                f"  k={k}: mean {pooled['mean']['rmse']:.5f}  smooth {pooled['smooth']['rmse']:.5f} "
                f"(gain {pooled['smooth']['gainVsMean'] * 100:+.1f}%)  "
                f"logistic {pooled['logistic']['rmse']:.5f} ({pooled['logistic']['gainVsMean'] * 100:+.1f}%)  "
                f"richards {pooled['richards']['rmse']:.5f} ({pooled['richards']['gainVsMean'] * 100:+.1f}%)"
            )
    print("pooled arm:", {k: round(v["rmse"], 5) for k, v in pooled_document["cond00003"]["forms"].items()})
    print("coverage causes:", json.dumps(coverage_document["result"]["summary"]))


if __name__ == "__main__":
    main()
