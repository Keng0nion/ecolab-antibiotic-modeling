#!/usr/bin/env python3
"""T1b: separate read noise from model misfit.

B0 froze a single number, 0.002475, and B10 used it as the standard deviation of
an OD observation. Those are different quantities in different units, so the
audit needs both measured on the same data before anything is re-run:

- **read noise**: the SD of OD inside a curve's own flat lag segment, where no
  growth is happening, so whatever moves is noise;
- **mismatch residual**: the RMSE of a whole-curve fit, which is read noise plus
  everything the logistic cannot represent (the decline after the peak, the
  shoulder, the plate drift).

The deposit records OD to three decimals. That makes the lag-segment estimator
censored: on most curves every value in the window is the same rounded number,
so the sample SD is exactly zero. The protocol's rule applies - above a 20%
censoring rate the lag estimator is a lower bound only, and the replicate
cross-check supplies an upper bound. Both are reported; neither is promoted to
"the" answer.

Usage:
    python3 validation/accuracy/sigma_audit.py [--check] [--json-out PATH]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))
sys.path.insert(0, str(ROOT))

import n0_information  # noqa: E402  (same fitter as B2a, per the protocol)
from k_shot_prediction import nelder_mead  # noqa: E402
from validation.tools.rng import Xoshiro128SS  # noqa: E402

OUT = ROOT / "data" / "derived" / "accuracy-sigma-audit.json"
DATASETS = ROOT / "validation" / "datasets"

# Transcribed from docs/sigma-audit-design.md, section 2.
RISE_FRACTION = 0.10
MAX_WINDOW_POINTS = 8
MIN_WINDOW_POINTS = 5
REFERENCE_POINTS = 3
CENSORING_THRESHOLD = 0.20
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261210
COVERAGE_FRACTION = 0.90

# The published values are multiples of 0.001. A uniform rounding error on that
# grid has SD width/sqrt(12); anything smaller than that is not observable here.
REPORTING_RESOLUTION = 0.001


def load_curves(name: str) -> list[dict]:
    path = DATASETS / name / f"{name}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    grouped: dict[tuple, dict[float, float]] = {}
    for row in document["observations"]:
        key = (
            row.get("roundId", "single"),
            row.get("conditionId", document["metadata"].get("conditionId", "single")),
            row["independentUnitId"],
        )
        grouped.setdefault(key, {})[float(row["timeHours"])] = float(row["value"])
    curves = []
    for (round_id, condition_id, unit_id), series in grouped.items():
        times = sorted(series)
        curves.append(
            {
                "round": round_id,
                "condition": condition_id,
                "unit": unit_id,
                "times": times,
                "values": [series[t] for t in times],
            }
        )
    curves.sort(key=lambda curve: (curve["round"], curve["condition"], curve["unit"]))
    return curves


def lag_window(times: list[float], values: list[float]) -> list[float]:
    """The flat stretch at the start of a curve, per the pre-registered rule."""
    reference = statistics.median(values[:REFERENCE_POINTS])
    rise = max(values) - reference
    if rise <= 0:
        return []
    limit = reference + RISE_FRACTION * rise
    window = []
    for time, value in zip(times, values):
        if value >= limit:
            break
        window.append(value)
        if len(window) == MAX_WINDOW_POINTS:
            break
    return window if len(window) >= MIN_WINDOW_POINTS else []


def read_noise_per_curve(curve: dict) -> float | None:
    window = lag_window(curve["times"], curve["values"])
    if len(window) < MIN_WINDOW_POINTS:
        return None
    return statistics.stdev(window)


def lag_timepoints(curves: list[dict]) -> list[float]:
    """Time points that at least 90% of the curves place inside their lag window."""
    counts: dict[float, int] = {}
    for curve in curves:
        window = lag_window(curve["times"], curve["values"])
        if not window:
            continue
        reference = statistics.median(curve["values"][:REFERENCE_POINTS])
        rise = max(curve["values"]) - reference
        limit = reference + RISE_FRACTION * rise
        kept = 0
        for time, value in zip(curve["times"], curve["values"]):
            if value >= limit or kept == MAX_WINDOW_POINTS:
                break
            counts[time] = counts.get(time, 0) + 1
            kept += 1
    if not curves:
        return []
    needed = COVERAGE_FRACTION * len(curves)
    return sorted(time for time, count in counts.items() if count >= needed)


def cross_curve_sd(curves: list[dict], times: list[float]) -> list[dict]:
    """SD across replicate curves at each matched time point."""
    rows = []
    for time in times:
        values = [
            curve["values"][curve["times"].index(time)]
            for curve in curves
            if time in curve["times"]
        ]
        if len(values) < 3:
            continue
        rows.append(
            {
                "timeHours": time,
                "curveCount": len(values),
                "standardDeviation": statistics.stdev(values),
                "distinctValues": len(set(values)),
            }
        )
    return rows


def fit_curve(curve: dict) -> dict:
    """Fit one curve with B2a's multi-start Nelder-Mead, plus a domain guard.

    `n0_information.fraction` computes `log(10**(-log10_f0) - 1)`, which is
    undefined once the search wanders to `log10_f0 > 0` (an initial population
    above the carrying capacity). On the mean curve the fit never goes there, so
    B2a never hit it; on individual curves the optimiser does. Returning `inf`
    for an undefined point is the smallest possible change: it tells the
    optimiser the point is bad instead of aborting the whole run.
    """
    points = list(zip(curve["times"], curve["values"]))

    def guarded(parameters: list[float]) -> float:
        try:
            return n0_information.sse(parameters, points)
        except (ValueError, OverflowError):
            return float("inf")

    observed = [value for _, value in points]
    lowest, highest = min(observed), max(observed)
    best = None
    for psi in (0.2, 0.4, 0.8):
        for log10_f0 in (-4.8, -3.5, -2.0):
            start = [psi, log10_f0, lowest, max(highest - lowest, 1e-3)]
            point, value, _ = nelder_mead(
                guarded,
                start,
                [0.05, 0.2, max(0.01, lowest * 0.1), max(0.05, (highest - lowest) * 0.2)],
            )
            if best is None or value < best[1]:
                best = (point, value)
    parameters, sse = best
    rmse = math.sqrt(sse / len(points))
    return {
        "psiMax": parameters[0],
        "log10InitialFraction": parameters[1],
        "baselineOd": parameters[2],
        "scaleOd": parameters[3],
        "rmse": rmse,
        "points": len(points),
    }


def bootstrap_median(values: list[float], rng: Xoshiro128SS, resamples: int = BOOTSTRAP_RESAMPLES) -> dict:
    if not values:
        return {"median": None, "low": None, "high": None, "resamples": 0}
    medians = []
    count = len(values)
    for _ in range(resamples):
        draw = [values[rng.next_uint32() % count] for _ in range(count)]
        medians.append(statistics.median(draw))
    medians.sort()
    return {
        "median": statistics.median(values),
        "low": medians[int(0.025 * resamples)],
        "high": medians[min(int(0.975 * resamples), resamples - 1)],
        "resamples": resamples,
    }


def describe(name: str, curves: list[dict], rng: Xoshiro128SS) -> dict:
    read_values = []
    dropped = 0
    for curve in curves:
        value = read_noise_per_curve(curve)
        if value is None:
            dropped += 1
        else:
            read_values.append(value)
    zero_count = sum(1 for value in read_values if value == 0.0)
    censored = zero_count / len(read_values) if read_values else 1.0

    groups: dict[tuple, list[dict]] = {}
    for curve in curves:
        groups.setdefault((curve["round"], curve["condition"]), []).append(curve)

    cross = []
    for (round_id, condition_id), members in sorted(groups.items()):
        times = lag_timepoints(members)
        rows = cross_curve_sd(members, times)
        if not rows:
            continue
        cross.append(
            {
                "round": round_id,
                "condition": condition_id,
                "curveCount": len(members),
                "lagTimepoints": [row["timeHours"] for row in rows],
                "medianCrossCurveSd": statistics.median(
                    [row["standardDeviation"] for row in rows]
                ),
                "rows": rows,
            }
        )

    fits = [fit_curve(curve) for curve in curves]
    residuals = [entry["rmse"] for entry in fits]

    read_summary = bootstrap_median(read_values, rng)
    cross_summary = bootstrap_median(
        [entry["medianCrossCurveSd"] for entry in cross], rng
    )
    residual_summary = bootstrap_median(residuals, rng)

    return {
        "datasetId": name,
        "curveCount": len(curves),
        "rounds": sorted({curve["round"] for curve in curves}),
        "conditions": sorted({curve["condition"] for curve in curves}),
        "readNoise": {
            "estimator": "within-curve SD of OD inside the lag window",
            "curvesUsed": len(read_values),
            "curvesDropped": dropped,
            "censoredFraction": censored,
            "censoredBranch": censored > CENSORING_THRESHOLD,
            "zeroSdCurves": zero_count,
            "quantizationSdFloor": REPORTING_RESOLUTION / math.sqrt(12.0),
            "median": read_summary,
            "quartiles": (
                statistics.quantiles(read_values, n=4) if len(read_values) > 3 else None
            ),
            "maximum": max(read_values) if read_values else None,
        },
        "replicateCrossCheck": {
            "estimator": "SD across replicate curves at matched lag time points",
            "includes": "well-to-well baseline offset and biological variation, so this is an upper bound on read noise, not a point estimate",
            "groups": cross,
            "median": cross_summary,
        },
        "mismatchResidual": {
            "estimator": "per-curve fit RMSE, sqrt(SSE / n), same model and fitter as B2a",
            "median": residual_summary,
            "quartiles": statistics.quantiles(residuals, n=4) if len(residuals) > 3 else None,
            "minimum": min(residuals),
            "maximum": max(residuals),
            "pooledRmse": math.sqrt(
                sum(entry["rmse"] ** 2 * entry["points"] for entry in fits)
                / sum(entry["points"] for entry in fits)
            ),
            "pooledNote": "sqrt(sum SSE / sum n) over every curve, which is the definition B10 used for its 0.0094 / 0.0113 / 0.0138; the median is smaller because the per-curve distribution is right-skewed",
            "byRound": {
                round_id: {
                    "median": bootstrap_median(
                        [entry["rmse"] for entry, curve in zip(fits, curves) if curve["round"] == round_id],
                        rng,
                    ),
                    "pooledRmse": math.sqrt(
                        sum(
                            entry["rmse"] ** 2 * entry["points"]
                            for entry, curve in zip(fits, curves)
                            if curve["round"] == round_id
                        )
                        / sum(
                            entry["points"]
                            for entry, curve in zip(fits, curves)
                            if curve["round"] == round_id
                        )
                    ),
                    "curveCount": sum(1 for curve in curves if curve["round"] == round_id),
                }
                for round_id in sorted({curve["round"] for curve in curves})
            },
        },
        "perCurve": [
            {
                "unit": curve["unit"],
                "round": curve["round"],
                "condition": curve["condition"],
                "readNoiseSd": read_noise_per_curve(curve),
                "mismatchRmse": entry["rmse"],
                "psiMax": entry["psiMax"],
                "log10InitialFraction": entry["log10InitialFraction"],
            }
            for curve, entry in zip(curves, fits)
        ],
    }


def build() -> dict:
    rng = Xoshiro128SS(BOOTSTRAP_SEED)
    names = [
        "figshare-cond00003-replicates-v1",
        "figshare-cond00007-cross-round-v1",
        "figshare-cross-condition-panel-v1",
    ]
    datasets = {}
    for name in names:
        datasets[name] = describe(name, load_curves(name), rng)

    pooled_read = [entry["readNoiseSd"] for dataset in datasets.values() for entry in dataset["perCurve"] if entry["readNoiseSd"] is not None]
    pooled_cross = [
        group["medianCrossCurveSd"]
        for dataset in datasets.values()
        for group in dataset["replicateCrossCheck"]["groups"]
    ]
    pooled_residual = [entry["mismatchRmse"] for dataset in datasets.values() for entry in dataset["perCurve"]]

    censored = sum(1 for value in pooled_read if value == 0.0) / len(pooled_read)
    read_low = statistics.median(pooled_read)
    read_high = statistics.median(pooled_cross)

    return {
        "kind": "ecolab.accuracy-sigma-audit",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/sigma_audit.py",
        "protocol": "docs/sigma-audit-design.md (committed before this script existed)",
        "random": {
            "algorithm": "xoshiro128ss-splitmix32-v1",
            "seed": BOOTSTRAP_SEED,
            "port": "validation/tools/rng.py",
            "parityTest": "validation/tests/test_rng_parity.py",
        },
        "thresholds": {
            "riseFraction": RISE_FRACTION,
            "maxWindowPoints": MAX_WINDOW_POINTS,
            "minWindowPoints": MIN_WINDOW_POINTS,
            "censoringThreshold": CENSORING_THRESHOLD,
            "bootstrapResamples": BOOTSTRAP_RESAMPLES,
        },
        "quantization": {
            "reportingResolutionOd": REPORTING_RESOLUTION,
            "uniformRoundingSd": REPORTING_RESOLUTION / math.sqrt(12.0),
            "note": "every value in the deposit is a multiple of 0.001, so no estimator of read noise can resolve below this grid",
        },
        "datasets": datasets,
        "summary": {
            "pooledCurveCount": len(pooled_read),
            "censoredFraction": censored,
            "censoredBranchApplied": censored > CENSORING_THRESHOLD,
            "readNoiseLowerBound": read_low,
            "readNoiseUpperBound": read_high,
            "mismatchResidualMedian": statistics.median(pooled_residual),
            "mismatchResidualQuartiles": statistics.quantiles(pooled_residual, n=4),
            "ratioUpperToLower": (read_high / read_low) if read_low > 0 else None,
            "reading": (
                "Read noise is not point-identified on this deposit. The lag-segment SD is "
                "zero on most curves because OD is published to three decimals, so it only "
                "bounds read noise from below; the replicate cross-check bounds it from above "
                "but carries well-to-well variation. What the data do rule out is a read noise "
                "as large as the misfit residual: the two differ by an order of magnitude."
            ),
        },
        "applied": False,
        "appliedNote": "Research report only. src/ untouched, no version bump, nothing enters the engine.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()

    document = build()
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"

    if arguments.check:
        frozen = OUT.read_text(encoding="utf-8")
        if frozen != payload:
            raise SystemExit("sigma audit does not reproduce the frozen file")
        print("sigma audit reproduces the frozen file exactly")
        return

    out = Path(arguments.json_out) if arguments.json_out else OUT
    out.write_text(payload, encoding="utf-8")
    summary = document["summary"]
    print(
        f"read noise: lower {summary['readNoiseLowerBound']:.6f} "
        f"upper {summary['readNoiseUpperBound']:.6f} "
        f"(censored {summary['censoredFraction']:.1%})"
    )
    print(
        f"mismatch residual: median {summary['mismatchResidualMedian']:.6f} "
        f"quartiles {['%.6f' % q for q in summary['mismatchResidualQuartiles']]}"
    )
    for name, dataset in document["datasets"].items():
        print(
            f"  {name}: curves {dataset['curveCount']} "
            f"read median {dataset['readNoise']['median']['median']} "
            f"cross {dataset['replicateCrossCheck']['median']['median']:.6f} "
            f"misfit {dataset['mismatchResidual']['median']['median']:.6f}"
        )
    print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")


if __name__ == "__main__":
    main()
