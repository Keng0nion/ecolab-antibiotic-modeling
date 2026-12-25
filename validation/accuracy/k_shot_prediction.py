"""Few-curve prediction on the Aida Round02 panel: B0 item (2).

Independent Python implementation. It does not import the JavaScript analysis
engine and does not feed anything back into it; it exists to put a frozen number
on the question "how well can k curves predict the rest of the same condition".

Models are the same empirical OD600 forms the engine uses
(`src/analysis/growth-comparison.js`, `evaluateOdGrowthCurve`):

    logistic : b + A / (1 + exp(-r * (t - c)))
    gompertz : b + A * exp(-exp(-r * (t - c)))

b and A are OD, r > 0 is an empirical shape coefficient in 1/h, c is the
inflection time in hours. These are NOT CFU or log-population Zwietering models,
and r is not a specific growth rate.

Three predictors, as pre-registered:

    per-time mean : the mean of the k training curves at each time point
    logistic      : one parameter set fitted to all k training curves pooled
    gompertz      : same, with the gompertz form

Selection of the k training curves is deterministic: curves are sorted by
`independentUnitId` and the first k are used. No RNG is involved, so the
"randomness only via xoshiro128ss-splitmix32-v1" rule is satisfied by having no
randomness at all. The cost is that k is nested (the k=2 set contains the k=1
set), which is stated with the numbers rather than hidden.

Optimiser: Nelder-Mead, pure Python, multi-start from a deterministic grid.
Convergence is reported, not assumed. Parameter precision comes from a
finite-difference Hessian; a fit is reported as `precision_assessed` only when
the Hessian is positive definite at the optimum.

Usage:
    python3 validation/accuracy/k_shot_prediction.py --json-out data/derived/accuracy-k-shot.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "validation/datasets/figshare-cross-condition-panel-v1/figshare-cross-condition-panel-v1.json"
K_VALUES = (1, 2, 4)
MODELS = ("training_mean", "logistic", "gompertz")
CONVERGENCE_TOLERANCE = 1e-8


def logistic(t, b, a, r, c):
    z = r * (t - c)
    if z >= 0:
        fraction = 1.0 / (1.0 + math.exp(-z))
    else:
        fraction = math.exp(z) / (1.0 + math.exp(z))
    return b + a * fraction


def gompertz(t, b, a, r, c):
    z = r * (t - c)
    # Same saturation guard the engine's curve() applies to the logistic form:
    # exp(-z) overflows for very negative z, where the limit is exactly 0.
    if z < -700.0:
        return b
    if z > 700.0:
        return b + a
    return b + a * math.exp(-math.exp(-z))


CURVES = {"logistic": logistic, "gompertz": gompertz}


def sse(model, parameters, points):
    f = CURVES[model]
    b, a, r, c = parameters
    if not (a > 0.0) or not (r > 0.0) or not all(math.isfinite(v) for v in parameters):
        return float("inf")
    total = 0.0
    for t, y in points:
        residual = f(t, b, a, r, c) - y
        total += residual * residual
    return total


def nelder_mead(objective, start, steps, max_iterations=4000):
    """Plain Nelder-Mead. Returns (best_point, best_value, converged)."""
    n = len(start)
    simplex = [list(start)]
    for i in range(n):
        vertex = list(start)
        vertex[i] += steps[i]
        simplex.append(vertex)
    values = [objective(v) for v in simplex]
    converged = False
    for _ in range(max_iterations):
        order = sorted(range(n + 1), key=lambda i: values[i])
        simplex = [simplex[i] for i in order]
        values = [values[i] for i in order]
        spread = max(
            max(abs(simplex[j][i] - simplex[0][i]) for i in range(n)) for j in range(1, n + 1)
        )
        if spread < CONVERGENCE_TOLERANCE:
            converged = True
            break
        centroid = [sum(simplex[j][i] for j in range(n)) / n for i in range(n)]
        worst = simplex[-1]
        reflected = [centroid[i] + (centroid[i] - worst[i]) for i in range(n)]
        f_reflected = objective(reflected)
        if f_reflected < values[0]:
            expanded = [centroid[i] + 2.0 * (centroid[i] - worst[i]) for i in range(n)]
            f_expanded = objective(expanded)
            if f_expanded < f_reflected:
                simplex[-1], values[-1] = expanded, f_expanded
            else:
                simplex[-1], values[-1] = reflected, f_reflected
            continue
        if f_reflected < values[-2]:
            simplex[-1], values[-1] = reflected, f_reflected
            continue
        contracted = [centroid[i] + 0.5 * (worst[i] - centroid[i]) for i in range(n)]
        f_contracted = objective(contracted)
        if f_contracted < values[-1]:
            simplex[-1], values[-1] = contracted, f_contracted
            continue
        for j in range(1, n + 1):
            simplex[j] = [simplex[0][i] + 0.5 * (simplex[j][i] - simplex[0][i]) for i in range(n)]
            values[j] = objective(simplex[j])
    return simplex[0], values[0], converged


def hessian(objective, point, scale):
    """Central-difference Hessian; scale sets the step per parameter."""
    n = len(point)
    h = [max(1e-6, abs(point[i]) * 1e-4) for i in range(n)]
    for i in range(n):
        if h[i] == 0.0:
            h[i] = 1e-6
    matrix = [[0.0] * n for _ in range(n)]
    f0 = objective(point)
    for i in range(n):
        for j in range(i, n):
            if i == j:
                up = list(point); up[i] += h[i]
                down = list(point); down[i] -= h[i]
                matrix[i][i] = (objective(up) - 2.0 * f0 + objective(down)) / (h[i] * h[i])
            else:
                pp = list(point); pp[i] += h[i]; pp[j] += h[j]
                pm = list(point); pm[i] += h[i]; pm[j] -= h[j]
                mp = list(point); mp[i] -= h[i]; mp[j] += h[j]
                mm = list(point); mm[i] -= h[i]; mm[j] -= h[j]
                matrix[i][j] = matrix[j][i] = (objective(pp) - objective(pm) - objective(mp) + objective(mm)) / (4.0 * h[i] * h[j])
    return matrix


def cholesky(matrix):
    """Lower Cholesky factor, or None when the matrix is not positive definite.

    Non-finite entries are rejected explicitly: every comparison against NaN is
    false, so a NaN Hessian would otherwise sail through `total <= 0.0` and be
    reported as positive definite.
    """
    n = len(matrix)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            total = matrix[i][j] - sum(low[i][k] * low[j][k] for k in range(j))
            if not math.isfinite(total):
                return None
            if i == j:
                if total <= 0.0:
                    return None
                low[i][i] = math.sqrt(total)
            else:
                low[i][j] = total / low[j][j]
    return low


def positive_definite(matrix):
    """Cholesky test: succeeds only for a positive-definite matrix."""
    return cholesky(matrix) is not None


def inverse_from_cholesky(low):
    """Invert a matrix from its lower Cholesky factor."""
    n = len(low)
    inv_low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        inv_low[i][i] = 1.0 / low[i][i]
        for j in range(i):
            partial = sum(low[i][k] * inv_low[k][j] for k in range(j, i))
            inv_low[i][j] = -partial / low[i][i]
    inverse = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            inverse[i][j] = sum(inv_low[k][i] * inv_low[k][j] for k in range(max(i, j), n))
    return inverse


def symmetric_eigenvalues(matrix, sweeps=60):
    """Jacobi rotations; the matrix is 4x4, so this is exact enough and dependency-free."""
    n = len(matrix)
    a = [row[:] for row in matrix]
    for _ in range(sweeps):
        off = sum(a[i][j] * a[i][j] for i in range(n) for j in range(i + 1, n))
        if off <= 1e-30:
            break
        for p in range(n):
            for q in range(p + 1, n):
                if abs(a[p][q]) <= 1e-18:
                    continue
                theta = (a[q][q] - a[p][p]) / (2.0 * a[p][q])
                t = (1.0 if theta >= 0.0 else -1.0) / (abs(theta) + math.sqrt(theta * theta + 1.0))
                c = 1.0 / math.sqrt(t * t + 1.0)
                s = t * c
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s * akq
                    a[k][q] = s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s * aqk
                    a[q][k] = s * apk + c * aqk
    return [a[i][i] for i in range(n)]


def identifiability(matrix):
    """Condition number of the correlation-scaled Hessian, or None.

    A positive-definite Hessian only says the optimum is a local minimum. It does
    not say the four parameters are separately determined: the Hessian can be
    positive definite and still have a near-null direction, which is the ordinary
    failure mode of a four-parameter sigmoid fitted to a handful of curves. The
    correlation-scaled condition number is the cheap diagnostic for that, and it
    is scale-free, so the four parameters (OD, OD, 1/h, h) can be compared.
    """
    low = cholesky(matrix)
    if low is None:
        return None
    inverse = inverse_from_cholesky(low)
    deviations = [math.sqrt(max(inverse[i][i], 0.0)) for i in range(len(inverse))]
    if any(value <= 0.0 for value in deviations):
        return None
    correlation = [
        [inverse[i][j] / (deviations[i] * deviations[j]) for j in range(len(inverse))]
        for i in range(len(inverse))
    ]
    values = symmetric_eigenvalues(correlation)
    if any(not math.isfinite(value) for value in values):
        return None
    smallest, largest = min(values), max(values)
    if smallest <= 0.0 or not math.isfinite(largest / smallest):
        return None
    return largest / smallest


# Pre-stated, not tuned after the fact: a correlation-scaled condition number above
# this means some linear combination of the four parameters is determined an order
# of magnitude worse than the best-determined one, and the fit should not be read as
# a parameter estimate. The sensitivity counts below report the neighbouring decades
# so a reader can see whether the conclusion depends on the threshold.
IDENTIFIED_MAX_CONDITION = 1e4
CONDITION_SENSITIVITY = (1e3, 1e4, 1e6)


def fit(model, points, objective=None):
    """Multi-start Nelder-Mead; returns parameters, value, flags.

    `objective` overrides the plain sum of squares, so a caller can fit the same
    model under bounds or a penalty without a second optimiser.
    """
    if objective is None:
        objective = lambda p: sse(model, p, points)  # noqa: E731
    times = [t for t, _ in points]
    values = [y for _, y in points]
    low, high = min(values), max(values)
    amplitude = max(high - low, 1e-3)
    midpoint = sum(times) / len(times)
    starts = []
    for rate in (0.2, 0.5, 1.0):
        for timing in (midpoint, max(times) * 0.5):
            starts.append([low, amplitude, rate, timing])
    best = None
    any_converged = False
    for start in starts:
        point, value, converged = nelder_mead(
            objective, start, [max(amplitude * 0.1, 1e-3), max(amplitude * 0.1, 1e-3), 0.1, 1.0]
        )
        any_converged = any_converged or converged
        if best is None or value < best[1]:
            best = (point, value, converged)
    point, value, converged = best
    matrix = hessian(objective, point, None)
    precision = positive_definite(matrix)
    condition = identifiability(matrix) if precision else None
    identified = bool(precision and condition is not None and condition < IDENTIFIED_MAX_CONDITION)
    return point, value, {
        "converged": bool(converged or any_converged),
        "precision_assessed": bool(precision),
        "condition_number": condition,
        "identified": identified,
    }


def load_panel():
    document = json.loads(PANEL.read_text(encoding="utf-8"))
    conditions: dict[str, dict[str, dict[float, float]]] = {}
    for row in document["observations"]:
        conditions.setdefault(row["conditionId"], {}).setdefault(row["independentUnitId"], {})[
            float(row["timeHours"])
        ] = float(row["value"])
    return document["metadata"], conditions


def rmse(predictions, truth):
    total = 0.0
    for t, y in truth.items():
        total += (predictions[t] - y) ** 2
    return math.sqrt(total / len(truth))


def select(unit_ids, k, mode):
    """Deterministic choice of the k training curves.

    "first"  : the first k sorted ids. Nested in k, and vulnerable to a
               systematic offset if the id order correlates with plate
               position — the diagnostic in the roadmap doc measures this.
    "spread" : k ids spread evenly across the sorted order, so the training
               curves are not all taken from one end.

    Both are RNG-free. "first" is the frozen headline rule; "spread" exists to
    show whether the ranking of the three predictors survives a different
    deterministic choice.
    """
    if mode == "first":
        return unit_ids[:k], unit_ids[k:]
    if k <= 0 or not unit_ids:
        return [], list(unit_ids)
    step = len(unit_ids) / k
    chosen = {min(len(unit_ids) - 1, int((index + 0.5) * step)) for index in range(k)}
    train = [unit_ids[index] for index in sorted(chosen)]
    test = [unit_ids[index] for index in range(len(unit_ids)) if index not in chosen]
    return train, test


def evaluate(conditions, selection="first"):
    results = []
    for k in K_VALUES:
        per_condition = []
        for condition_id in sorted(conditions):
            curves = conditions[condition_id]
            unit_ids = sorted(curves)
            if len(unit_ids) <= k:
                continue
            train_ids, test_ids = select(unit_ids, k, selection)
            times = sorted(next(iter(curves.values())).keys())
            points = [(t, curves[unit_id][t]) for unit_id in train_ids for t in times]
            row = {"conditionId": condition_id, "train": train_ids, "test": test_ids, "models": {}}

            mean_curve = {t: sum(curves[unit_id][t] for unit_id in train_ids) / k for t in times}
            row["models"]["training_mean"] = {
                "macroRmse": sum(rmse(mean_curve, curves[unit_id]) for unit_id in test_ids) / len(test_ids),
                "converged": True,
                "precisionAssessed": True,
                "identified": True,
                "conditionNumber": None,
            }
            for model in ("logistic", "gompertz"):
                parameters, _, flags = fit(model, points)
                predictions = {t: CURVES[model](t, *parameters) for t in times}
                row["models"][model] = {
                    "macroRmse": sum(rmse(predictions, curves[unit_id]) for unit_id in test_ids) / len(test_ids),
                    "converged": flags["converged"],
                    "precisionAssessed": flags["precision_assessed"],
                    "identified": flags["identified"],
                    "conditionNumber": None if flags["condition_number"] is None else round(flags["condition_number"], 2),
                    "parameters": [round(value, 8) for value in parameters],
                }
            per_condition.append(row)
        summary = {}
        for model in MODELS:
            values = [entry["models"][model]["macroRmse"] for entry in per_condition]
            condition_numbers = [entry["models"][model]["conditionNumber"] for entry in per_condition]
            finite = sorted(value for value in condition_numbers if value is not None)
            summary[model] = {
                "macroRmseMean": sum(values) / len(values),
                "macroRmseMedian": sorted(values)[len(values) // 2],
                "macroRmseMin": min(values),
                "macroRmseMax": max(values),
                "convergedFraction": sum(1 for e in per_condition if e["models"][model]["converged"]) / len(per_condition),
                "precisionAssessedFraction": sum(1 for e in per_condition if e["models"][model]["precisionAssessed"]) / len(per_condition),
                "identifiedFraction": sum(1 for e in per_condition if e["models"][model]["identified"]) / len(per_condition),
                "conditionNumberQuantiles": None if not finite else {
                    "min": round(finite[0], 2),
                    "median": round(finite[len(finite) // 2], 2),
                    "max": round(finite[-1], 2),
                    "count": len(finite),
                },
                "identifiedFractionSensitivity": {
                    str(threshold): sum(1 for value in finite if value < threshold) / len(per_condition)
                    for threshold in CONDITION_SENSITIVITY
                },
            }
        # The headline comparison could still be an estimation-noise artefact if the
        # parametric fits were weakly identified: a badly determined fit is not
        # evidence about the model, only about the fit. Restrict to identified fits
        # and re-run the comparison, so the claim can be read either way.
        identified_only = {}
        for model in ("logistic", "gompertz"):
            subset = [entry for entry in per_condition if entry["models"][model]["identified"]]
            if not subset:
                continue
            parametric = sum(entry["models"][model]["macroRmse"] for entry in subset) / len(subset)
            baseline = sum(entry["models"]["training_mean"]["macroRmse"] for entry in subset) / len(subset)
            identified_only[model] = {
                "conditions": len(subset),
                "parametricMacroRmse": parametric,
                "trainingMeanMacroRmse": baseline,
                "meanBeatsParametricBy": 1.0 - baseline / parametric,
            }
        results.append({
            "k": k,
            "conditions": len(per_condition),
            "summary": summary,
            "identifiedOnly": identified_only,
            "perCondition": per_condition,
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-out", default="data/derived/accuracy-k-shot.json")
    arguments = parser.parse_args()
    metadata, conditions = load_panel()
    results = evaluate(conditions, "first")
    robustness = evaluate(conditions, "spread")
    document = {
        "kind": "ecolab.accuracy-k-shot",
        "schemaVersion": "1.1.0",
        "generatedBy": "validation/accuracy/k_shot_prediction.py",
        "dataset": {
            "path": str(PANEL.relative_to(ROOT)),
            "datasetId": metadata.get("datasetId"),
            "roundId": metadata.get("roundId"),
            "conditions": len(conditions),
            "curvesPerCondition": len(next(iter(conditions.values()))),
        },
        "protocol": {
            "selection": "first k curves after sorting independentUnitId; no RNG",
            "nested": True,
            "role": "DEVELOPMENT_ALREADY_VIEWED",
            "scope": "same round, same batch, in-pool; not cross-batch and not cross-condition",
            "metric": "macro RMSE in OD600 over held-out curves of the same condition",
            "robustnessSelection": "spread k ids evenly across the sorted order; no RNG",
            "flags": {
                "converged": "the Nelder-Mead simplex collapsed below tolerance on at least one start",
                "precisionAssessed": "the central-difference Hessian at the optimum is positive definite",
                "identified": "positive definite AND the correlation-scaled Hessian condition number is below IDENTIFIED_MAX_CONDITION",
                "identifiedMaxCondition": IDENTIFIED_MAX_CONDITION,
                "note": "a positive-definite Hessian does not imply the four parameters are separately determined; identifiedFraction is the flag that carries that distinction, and identifiedFractionSensitivity reports it at neighbouring decades so the conclusion can be seen not to hinge on the threshold",
            },
        },
        "results": results,
        "robustness": robustness,
    }
    out = Path(arguments.json_out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    try:
        shown = out.relative_to(ROOT)
    except ValueError:
        shown = out
    print(f"wrote {shown}")
    for entry in results:
        parts = [f"k={entry['k']}"]
        for model in MODELS:
            s = entry["summary"][model]
            parts.append(f"{model} {s['macroRmseMean']:.6f}")
        print("  " + "  ".join(parts))


if __name__ == "__main__":
    main()
