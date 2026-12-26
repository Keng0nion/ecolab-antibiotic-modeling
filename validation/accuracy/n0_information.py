#!/usr/bin/env python3
"""What is external N0 information worth? (B2a)

The roadmap's first target says the between-round SD (0.0494) and the between-curve
SD (0.0754) dwarf the within-round SE (0.00115), and that psi_max is collinear with
log10 N0 (r = -0.994). If that collinearity is the mechanism, then an independent
measurement of N0 should buy precision in psi_max without adding curves. This script
puts a number on how much, for sigma(log10 N0) = 0.05, 0.1 and 0.3.

Method: Fisher information on the project's own observation model.

    OD600(t) = baselineOd + scaleOd * f(t)
    f(t)     = 1 / (1 + ((1 - f0)/f0) * exp(-psi * t))      # logistic in linear N
    f0       = 10 ** (log10 N0 - log10 K)                    # K fixed by the model

This is `src/model/regoes-logistic-v1.js` (drug-free) composed with
`src/analysis/od-observation-model.js` ("OD600 = baselineOd + scaleOd * (N/K)"),
re-implemented here in pure Python so the number does not depend on the engine it
is meant to criticise.

The parameters at which the information is evaluated are not guessed: they are a
least-squares fit to the mean of 504 real curves (Cond00007, Round04), so the
collinearity in the calculation is the collinearity in the data.

An external N0 measurement enters as one extra term on the log10 N0 diagonal of the
information matrix. The comparison is then:

    SE(psi) with N0 free          (the status quo)
    SE(psi) with N0 measured      (sigma = 0.05 / 0.1 / 0.3)
    SE(psi) with N0 pinned        (sigma -> 0, the best case)

and, because "how much better" is easier to read as a count, the number of curves
with a free N0 that would be needed to match one curve with external N0.

Usage:
    python3 validation/accuracy/n0_information.py [--json-out PATH]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from k_shot_prediction import nelder_mead  # noqa: E402  (same directory, no deps)

ROOT = Path(__file__).resolve().parents[2]
CROSS_ROUND = ROOT / "validation" / "datasets" / "figshare-cond00007-cross-round-v1" / "figshare-cond00007-cross-round-v1.json"

# From data/legacy/model-parameters.v1.json: the carrying capacity is a fixed model
# assumption, not a fitted quantity, so it does not enter the information matrix.
LOG10_K = 9.0
# Legacy value: weighted mean of per-round psiMax SE (log10-fold/h), not OD noise; see docs/sigma-audit.md.
MEASUREMENT_SD = 0.002475
# B2a's three scenarios, fixed before the run.
SIGMA_LOG10_N0 = (0.05, 0.1, 0.3)


def fraction(time_hours, psi, log10_f0):
    """Latent N/K for logistic growth from a given starting fraction."""
    exponent = math.log(10.0 ** (-log10_f0) - 1.0) - psi * time_hours
    if exponent > 700.0:
        return 0.0
    if exponent < -700.0:
        return 1.0
    return 1.0 / (1.0 + math.exp(exponent))


def model_od(time_hours, parameters):
    psi, log10_f0, baseline, scale = parameters
    return baseline + scale * fraction(time_hours, psi, log10_f0)


def sse(parameters, points):
    total = 0.0
    for time_hours, observed in points:
        residual = model_od(time_hours, parameters) - observed
        total += residual * residual
    return total


def fit(points, fixed_psi=None):
    """Multi-start least squares over (psi, log10 f0, baseline, scale).

    `fixed_psi` refits only the other three. That is how the ridge sensitivity is
    run: psi and log10 f0 are not separately identified when K is fixed, so the
    information has to be evaluated at more than one point on the ridge before its
    answer can be believed.
    """
    observed = [value for _, value in points]
    lowest, highest = min(observed), max(observed)
    starts = []
    for psi in (0.2, 0.4, 0.8):
        for log10_f0 in (-4.8, -3.5, -2.0):
            starts.append([psi, log10_f0, lowest, max(highest - lowest, 1e-3)])
    best = None
    for start in starts:
        if fixed_psi is not None:
            start = [fixed_psi] + start[1:]
        point, value, _ = nelder_mead(
            lambda p: sse(p, points),
            start,
            [0.0 if fixed_psi is not None else 0.05, 0.2, max(0.01, lowest * 0.1), max(0.05, (highest - lowest) * 0.2)],
        )
        if fixed_psi is not None:
            point = [fixed_psi] + list(point[1:])
            value = sse(point, points)
        if best is None or value < best[1]:
            best = (point, value)
    return best[0], best[1]


def jacobian(points, parameters, relative_step=1e-6):
    """Central-difference Jacobian of OD with respect to the four parameters."""
    columns = []
    for index in range(len(parameters)):
        step = max(abs(parameters[index]) * relative_step, 1e-7)
        up = list(parameters)
        down = list(parameters)
        up[index] += step
        down[index] -= step
        columns.append([
            (model_od(t, up) - model_od(t, down)) / (2.0 * step) for t, _ in points
        ])
    # rows = observations, columns = parameters
    return [[columns[j][i] for j in range(len(parameters))] for i in range(len(points))]


def invert(matrix):
    """Gauss-Jordan with partial pivoting; the matrix is 4x4 and well scaled."""
    n = len(matrix)
    augmented = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]
    for column in range(n):
        pivot = max(range(column, n), key=lambda r: abs(augmented[r][column]))
        if abs(augmented[pivot][column]) < 1e-300:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(n):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor == 0.0:
                continue
            augmented[row] = [a - factor * b for a, b in zip(augmented[row], augmented[column])]
    return [row[n:] for row in augmented]


def information(points, parameters, sigma_od):
    """Fisher information for (psi, log10 f0, baseline, scale)."""
    rows = jacobian(points, parameters)
    n = len(parameters)
    matrix = [[0.0] * n for _ in range(n)]
    for row in rows:
        for i in range(n):
            for j in range(n):
                matrix[i][j] += row[i] * row[j] / (sigma_od * sigma_od)
    return matrix


def standard_errors(matrix):
    inverse = invert(matrix)
    if inverse is None:
        return None, None
    errors = [math.sqrt(max(inverse[i][i], 0.0)) for i in range(len(matrix))]
    return errors, inverse


def load_mean_curve(round_id="Round04"):
    """Mean OD at each time over the curves of one round, plus the per-time SD."""
    document = json.loads(CROSS_ROUND.read_text(encoding="utf-8"))
    series: dict[str, dict[float, float]] = {}
    for row in document["observations"]:
        if row.get("roundId") != round_id:
            continue
        series.setdefault(row["independentUnitId"], {})[float(row["timeHours"])] = float(row["value"])
    times = sorted(next(iter(series.values())).keys())
    mean_curve, sd_curve = [], []
    for time_hours in times:
        values = [curve[time_hours] for curve in series.values() if time_hours in curve]
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / max(len(values) - 1, 1)
        mean_curve.append((time_hours, mean))
        sd_curve.append(math.sqrt(variance))
    return mean_curve, sd_curve, len(series)


def analyse(points, parameters, label, sigma_od=None):
    """Information at one design point.

    `sigma_od` defaults to the module constant so this function's original
    behaviour is unchanged; the sigma audit's re-run passes the measured value
    explicitly instead of editing the constant, because a constant that gets
    edited between runs is exactly how the wrong number propagated in the first
    place.
    """
    sigma_od = MEASUREMENT_SD if sigma_od is None else sigma_od
    base = information(points, parameters, sigma_od)
    free_errors, free_inverse = standard_errors(base)
    if free_errors is None:
        raise SystemExit(f"{label}: information matrix is singular")
    psi_free = free_errors[0]
    correlation = free_inverse[0][1] / math.sqrt(free_inverse[0][0] * free_inverse[1][1])

    scenarios = {}
    for sigma in SIGMA_LOG10_N0:
        augmented = [row[:] for row in base]
        augmented[1][1] += 1.0 / (sigma * sigma)
        errors, _ = standard_errors(augmented)
        scenarios[str(sigma)] = {
            "sigmaLog10N0": sigma,
            "psiStandardError": errors[0],
            "reductionFraction": 1.0 - errors[0] / psi_free,
            # How many free-N0 curves would be needed to reach this SE. Information
            # adds, so n = (psi_free / psi_with_prior)^2 for independent curves.
            "equivalentFreeCurves": (psi_free / errors[0]) ** 2,
        }

    pinned = [row[:] for row in base]
    pinned[1][1] += 1e12
    pinned_errors, _ = standard_errors(pinned)
    scenarios["pinned"] = {
        "sigmaLog10N0": 0.0,
        "psiStandardError": pinned_errors[0],
        "reductionFraction": 1.0 - pinned_errors[0] / psi_free,
        "equivalentFreeCurves": (psi_free / pinned_errors[0]) ** 2,
    }

    return {
        "label": label,
        "timePoints": len(points),
        "parameters": {
            "psiMax": parameters[0],
            "log10InitialFraction": parameters[1],
            "log10N0": parameters[1] + LOG10_K,
            "baselineOd": parameters[2],
            "scaleOd": parameters[3],
        },
        "psiStandardErrorWithFreeN0": psi_free,
        "log10N0StandardErrorWithFreeN0": free_errors[1],
        "psiLog10N0Correlation": correlation,
        "scenarios": scenarios,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", default="data/derived/accuracy-n0-information.json")
    arguments = parser.parse_args()

    mean_curve, sd_curve, curve_count = load_mean_curve("Round04")
    parameters, value = fit(mean_curve)
    residual_sd = math.sqrt(value / (len(mean_curve) - len(parameters)))
    if not -8.0 < parameters[1] < -0.5:
        raise SystemExit(f"fit produced an implausible log10 f0 = {parameters[1]:.3f}")

    primary = analyse(mean_curve, parameters, "Cond00007 Round04 mean curve, free fit (a point on the psi-N0 ridge)")

    # The ridge: psi and log10 f0 trade off when K is fixed, so the free fit's psi
    # need not equal the project's psi_max. Re-evaluate with psi pinned at the value
    # docs/current-precision-status.md reports for this condition and round, refitting
    # the rest. If the reduction percentages agree, the answer does not depend on where
    # on the ridge the calculation sits.
    project_psi = 0.47365
    ridge_parameters, ridge_value = fit(mean_curve, fixed_psi=project_psi)
    ridge = analyse(mean_curve, ridge_parameters, f"same data, psi pinned at the reported {project_psi}/h (other parameters refit)")

    # Design sensitivity: the same parameters on a sparser grid. If the value of N0
    # information depends mostly on the early points, dropping them must change it.
    sparse = [point for index, point in enumerate(mean_curve) if index % 4 == 0]
    sparse_analysis = analyse(sparse, parameters, "same parameters, every 4th time point")

    # Denser design: the same parameters on a 0.25 h grid. No new data is invented -
    # the model curve is evaluated where the points would fall - so this is the
    # expected information gain from halving the sampling interval, which is what B7
    # needs in order to recommend a change with a number attached.
    first, last = mean_curve[0][0], mean_curve[-1][0]
    step = 0.25
    dense_times = []
    current = first
    while current <= last + 1e-9:
        dense_times.append(round(current, 6))
        current += step
    dense = [(t, model_od(t, parameters)) for t in dense_times]
    dense_analysis = analyse(dense, parameters, "same parameters on a 0.25 h grid (twice the points)")

    # How well does a saturating logistic describe this mean curve at all? The Fisher
    # numbers are only as meaningful as the model they are computed on, so the misfit
    # is reported rather than hidden.
    peak_time, peak_value = max(mean_curve, key=lambda point: point[1])
    model_adequacy = {
        "residualSdFreeFit": residual_sd,
        "measurementSd": MEASUREMENT_SD,
        "residualOverMeasurement": residual_sd / MEASUREMENT_SD,
        "residualSdRidgeFit": math.sqrt(ridge_value / (len(mean_curve) - 4)),
        "meanCurvePeak": {"timeHours": peak_time, "value": peak_value},
        "meanCurveFinal": {"timeHours": mean_curve[-1][0], "value": mean_curve[-1][1]},
        "declineAfterPeak": peak_value - mean_curve[-1][1],
        "note": "the mean curve peaks and then declines, which a saturating logistic cannot represent, so the free fit's residual is about 3x the measurement SD. The information numbers are therefore an order-of-magnitude guide conditional on this model, not a forecast.",
    }

    # The headline is a range across the two evaluation points, because the magnitude
    # of the reduction depends on where on the ridge the calculation sits while its
    # ordering does not.
    def reduction_range(sigma_key):
        values = [primary["scenarios"][sigma_key]["reductionFraction"],
                  ridge["scenarios"][sigma_key]["reductionFraction"]]
        return {"min": min(values), "max": max(values)}

    headline = {
        "reductionInPsiStandardError": {
            "sigma0.05": reduction_range("0.05"),
            "sigma0.1": reduction_range("0.1"),
            "sigma0.3": reduction_range("0.3"),
        },
        "freeN0StandardErrorRange": [
            min(primary["log10N0StandardErrorWithFreeN0"], ridge["log10N0StandardErrorWithFreeN0"]),
            max(primary["log10N0StandardErrorWithFreeN0"], ridge["log10N0StandardErrorWithFreeN0"]),
        ],
        "reading": "the curve already pins log10 N0 to 0.033-0.086 on the 43-point design, so an external measurement only helps if it is sharper than that. At sigma(log10 N0)=0.3, the best Aida can supply, the reduction in SE(psi) is 0.6-3.8% on this design. The sparse arm (every 4th point) reaches 14.3% at the same sigma because it determines N0 four times worse; that is a statement about a design we do not have, not about the data we do.",
    }

    document = {
        "kind": "ecolab.accuracy-n0-information",
        "schemaVersion": "1.0.0",
        "generatedBy": "validation/accuracy/n0_information.py",
        "protocol": {
            "method": "Fisher information on the project's observation model, evaluated at a least-squares fit to real data",
            "observationModel": "OD600 = baselineOd + scaleOd * f(t), f logistic in linear N with K fixed at 1e9 CFU/mL",
            "measurementSd": MEASUREMENT_SD,
            "sigmaLog10N0Scenarios": list(SIGMA_LOG10_N0),
            "externalInformation": "one term 1/sigma^2 added to the log10 N0 diagonal",
            "role": "DEVELOPMENT_ALREADY_VIEWED",
            "scope": "conditional on the fitted parameters; this is a design calculation, not a fit to a new dataset",
        },
        "fit": {
            "datasetId": "figshare-cond00007-cross-round-v1",
            "roundId": "Round04",
            "curvesAveraged": curve_count,
            "points": len(mean_curve),
            "parameters": {
                "psiMax": parameters[0],
                "log10InitialFraction": parameters[1],
                "baselineOd": parameters[2],
                "scaleOd": parameters[3],
            },
            "residualSdOfMeanCurve": residual_sd,
            "observedBetweenCurveSdAtEachTimeMedian": sorted(sd_curve)[len(sd_curve) // 2],
        },
        "primary": primary,
        "ridgeSensitivity": ridge,
        "ridgeFit": {
            "fixedPsi": project_psi,
            "parameters": {
                "psiMax": ridge_parameters[0],
                "log10InitialFraction": ridge_parameters[1],
                "baselineOd": ridge_parameters[2],
                "scaleOd": ridge_parameters[3],
            },
            "residualSd": math.sqrt(ridge_value / (len(mean_curve) - 4)),
        },
        "designSensitivity": sparse_analysis,
        "denseDesign": dense_analysis,
        "modelAdequacy": model_adequacy,
        "headline": headline,
    }

    out = Path(arguments.json_out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

    print(f"fitted on {curve_count} curves averaged, {len(mean_curve)} points: "
          f"psi={parameters[0]:.5f}/h log10f0={parameters[1]:.4f} "
          f"baseline={parameters[2]:.4f} scale={parameters[3]:.4f} (residual SD {residual_sd:.5f})")
    for analysis in (primary, ridge, sparse_analysis, dense_analysis):
        print()
        print(analysis["label"])
        print(f"  SE(psi) with N0 free: {analysis['psiStandardErrorWithFreeN0']:.6f}   "
              f"SE(log10 N0): {analysis['log10N0StandardErrorWithFreeN0']:.4f}   "
              f"corr(psi, log10 N0): {analysis['psiLog10N0Correlation']:+.4f}")
        for key, scenario in analysis["scenarios"].items():
            print(f"  sigma(log10 N0) {key:>6}: SE(psi) {scenario['psiStandardError']:.6f} "
                  f"(-{scenario['reductionFraction'] * 100:5.1f}%)  "
                  f"= {scenario['equivalentFreeCurves']:.2f} free-N0 curves")
    try:
        shown = out.relative_to(ROOT)
    except ValueError:
        shown = out
    print(f"\nwrote {shown}")


if __name__ == "__main__":
    main()
