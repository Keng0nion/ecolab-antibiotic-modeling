#!/usr/bin/env python3
"""T2a: B2a re-run with measured sigma, and across curve counts.

B2a asked "how much is an external N0 measurement worth?" and answered with
Fisher information on the project's own observation model. Two things were wrong
with the run, and both are fixed here without changing the model:

1. **The sigma was not an OD noise level.** 0.002475 is the standard error of a
   round-mean psiMax in log10-fold/h (see docs/sigma-audit.md). The measured
   per-observation residual is an order of magnitude larger.
2. **The curve count was smuggled in.** The script fitted the mean of 504 curves
   while charging it the noise of one. Information adds over curves, so the
   honest parameterisation is a per-curve sigma and a factor n:

       I_n(theta) = n * J^T J / sigma^2

   Equivalently, the mean of n curves carries noise `sigma / sqrt(n)`. Using a
   single-curve sigma on a 504-curve mean overstates the information by 504.

The prior does **not** scale with n. That asymmetry is the whole point: more
curves make an external measurement relatively less useful, and the reduction
fraction is the number that shows it.

Both sigma arms are reported. Neither is preferred, and the protocol forbids
choosing between them after seeing the answer.

Usage:
    python3 validation/accuracy/n0_information_v2.py [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))

import n0_information  # noqa: E402

OUT = ROOT / "data" / "derived" / "accuracy-n0-information-v2.json"
AUDIT = ROOT / "data" / "derived" / "accuracy-sigma-audit.json"

# Transcribed from docs/sigma-audit-design.md, section 3.
CURVE_COUNTS = (1, 4, 12, 504)
SIGMA_LOG10_N0 = (0.3, 0.1, 0.05)
# The number the requester reports having used for a single re-run.
REQUESTED_SIGMA = 0.014
REQUESTED_REDUCTIONS = {"0.3": 0.468, "0.1": 0.774, "0.05": 0.855}
ORIGINAL_REDUCTIONS = {"0.3": 0.038, "0.1": 0.239, "0.05": 0.489}


def mean_curve_for(curves: dict[str, dict[float, float]], count: int) -> list[tuple[float, float]]:
    """Mean OD over the first `count` curves, ordered by unit id (no randomness)."""
    units = sorted(curves)[:count]
    times = sorted({time for unit in units for time in curves[unit]})
    points = []
    for time in times:
        values = [curves[unit][time] for unit in units if time in curves[unit]]
        if values:
            points.append((time, sum(values) / len(values)))
    return points


def scenarios(analysis: dict) -> dict:
    return {
        key: {
            "sigmaLog10N0": entry["sigmaLog10N0"],
            "psiStandardError": entry["psiStandardError"],
            "reductionFraction": entry["reductionFraction"],
            "equivalentFreeCurves": entry["equivalentFreeCurves"],
        }
        for key, entry in analysis["scenarios"].items()
    }


def run_arm(points_by_count: dict[int, list[tuple[float, float]]], sigma: float) -> dict:
    """One sigma arm: fit each curve-count mean, charge it sigma/sqrt(n)."""
    result = {}
    for count, points in points_by_count.items():
        parameters, sse = n0_information.fit(points)
        sigma_n = sigma / math.sqrt(count)
        analysis = n0_information.analyse(
            points,
            parameters,
            f"{count} curves averaged, sigma {sigma:.6f} (sigma_n {sigma_n:.6f})",
            sigma_od=sigma_n,
        )
        result[str(count)] = {
            "curveCount": count,
            "points": len(points),
            "sigmaPerCurve": sigma,
            "sigmaOfMean": sigma_n,
            "psiMax": parameters[0],
            "log10InitialFraction": parameters[1],
            "psiStandardErrorWithFreeN0": analysis["psiStandardErrorWithFreeN0"],
            "log10N0StandardErrorWithFreeN0": analysis["log10N0StandardErrorWithFreeN0"],
            "psiLog10N0Correlation": analysis["psiLog10N0Correlation"],
            "scenarios": scenarios(analysis),
        }
    return result


def reconcile() -> dict:
    """Reproduce the requester's three numbers on the original configuration.

    Same data, same fit, same 504-curve mean curve; only the sigma constant
    changes. If this does not land on 46.8 / 77.4 / 85.5 then the requester's run
    and this one are not the same calculation, and that has to be said.
    """
    mean_curve, _, _ = n0_information.load_mean_curve("Round04")
    parameters, _ = n0_information.fit(mean_curve)
    rows = {}
    for label, sigma in (("asRegistered", n0_information.MEASUREMENT_SD), ("requested", REQUESTED_SIGMA)):
        analysis = n0_information.analyse(mean_curve, parameters, label, sigma_od=sigma)
        rows[label] = {
            "sigma": sigma,
            "psiStandardErrorWithFreeN0": analysis["psiStandardErrorWithFreeN0"],
            "scenarios": scenarios(analysis),
        }
    rows["requested"]["target"] = REQUESTED_REDUCTIONS
    rows["asRegistered"]["target"] = ORIGINAL_REDUCTIONS
    rows["matches"] = {
        key: abs(rows["requested"]["scenarios"][key]["reductionFraction"] - REQUESTED_REDUCTIONS[key]) < 5e-4
        for key in REQUESTED_REDUCTIONS
    }
    rows["originalMatches"] = {
        key: abs(rows["asRegistered"]["scenarios"][key]["reductionFraction"] - ORIGINAL_REDUCTIONS[key]) < 5e-4
        for key in ORIGINAL_REDUCTIONS
    }
    return rows


def build() -> dict:
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    read_upper = audit["summary"]["readNoiseUpperBound"]
    misfit = audit["datasets"]["figshare-cond00007-cross-round-v1"]["mismatchResidual"]["pooledRmse"]

    curves = n0_information.load_mean_curve("Round04")[0]
    del curves
    raw = {}
    document = json.loads(n0_information.CROSS_ROUND.read_text(encoding="utf-8"))
    for row in document["observations"]:
        if row.get("roundId") != "Round04":
            continue
        raw.setdefault(row["independentUnitId"], {})[float(row["timeHours"])] = float(row["value"])

    points_by_count = {count: mean_curve_for(raw, count) for count in CURVE_COUNTS}

    arms = {
        "readNoise": run_arm(points_by_count, read_upper),
        "mismatch": run_arm(points_by_count, misfit),
    }

    def table(arm: str) -> dict:
        out = {}
        for key, entry in arms[arm].items():
            out[key] = {
                str(sigma): entry["scenarios"][str(sigma)]["reductionFraction"]
                for sigma in SIGMA_LOG10_N0
            }
        return out

    equivalence = {}
    for arm in arms:
        entry = arms[arm]["1"]
        equivalence[arm] = {
            str(sigma): entry["scenarios"][str(sigma)]["equivalentFreeCurves"]
            for sigma in SIGMA_LOG10_N0
        }

    return {
        "kind": "ecolab.accuracy-n0-information-v2",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/n0_information_v2.py",
        "protocol": "docs/sigma-audit-design.md (committed before this script existed)",
        "inputs": {
            "sigmaReadNoiseUpperBound": read_upper,
            "sigmaReadNoiseSource": "data/derived/accuracy-sigma-audit.json summary.readNoiseUpperBound; the lower bound is 0 by censoring, which makes the information infinite, so only the upper bound is usable",
            "sigmaMismatch": misfit,
            "sigmaMismatchSource": "data/derived/accuracy-sigma-audit.json, Cond00007 pooled per-curve RMSE (the same sqrt(sum SSE / sum n) definition B10 used)",
            "curveCounts": list(CURVE_COUNTS),
            "sigmaLog10N0": list(SIGMA_LOG10_N0),
            "selectionRule": "sorted(independentUnitId)[:n]; no randomness",
        },
        "informationModel": {
            "formula": "I_n = n * J^T J / sigma^2, equivalent to fitting the n-curve mean with sigma/sqrt(n)",
            "prior": "1/sigma(log10N0)^2 added to the log10N0 diagonal; not scaled by n",
            "assumption": "the n curves are exchangeable and share the same parameters; the measured between-curve SD contradicts this, so the n-axis is a design calculation, not a forecast",
        },
        "reconciliation": reconcile(),
        "arms": arms,
        "reductionByCurveCount": {arm: table(arm) for arm in arms},
        "equivalentFreeCurvesAtOneCurve": equivalence,
        "reading": {
            "whatChanged": "the sigma, and the factor n that was missing",
            "whyReductionMoves": "SE(psi) with a free N0 is proportional to sigma; the prior term is not. So a larger sigma makes the data look weaker and the prior look stronger, and the reduction fraction rises. Changing sigma from 0.002475 to 0.014 moves it from single digits to 47-86%.",
            "whyCurveCountMoves": "the prior does not scale with n, so its relative weight falls as 1/n. An external N0 is worth most when you have one curve and almost nothing when you have 504.",
            "whatItCannotSay": "whether Aida can actually supply an N0 at the assumed precision, and whether the curves are exchangeable. Both are inputs here, not results.",
        },
        "applied": False,
        "appliedNote": "Research report only. src/ untouched, no version bump, nothing enters the engine.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()

    document = build()
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"

    if arguments.check:
        if OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("n0 information v2 does not reproduce the frozen file")
        print("n0 information v2 reproduces the frozen file exactly")
        return

    OUT.write_text(payload, encoding="utf-8")
    rec = document["reconciliation"]
    print(
        f"reconciliation: sigma {rec['requested']['sigma']} -> "
        + " / ".join(
            f"{key}:{rec['requested']['scenarios'][key]['reductionFraction'] * 100:.1f}%"
            for key in ("0.3", "0.1", "0.05")
        )
        + f"  matches {rec['matches']}"
    )
    for arm, rows in document["reductionByCurveCount"].items():
        print(f"  {arm}:")
        for count, values in rows.items():
            print(
                f"    n={count:>3}: "
                + "  ".join(f"sigmaN0 {k}: {v * 100:5.1f}%" for k, v in values.items())
            )
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
