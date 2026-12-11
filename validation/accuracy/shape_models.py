#!/usr/bin/env python3
"""V1: is the residual a shape problem or a between-curve problem?

Read noise is at most about 0.0013 OD; the per-curve fit residual is 0.0067 to
0.0125. The gap is five to ten times the noise, so most of the residual is not
noise. Two explanations remain: the logistic is the wrong shape, or the curves
genuinely differ from each other and no shape can fix that.

This script fits five frozen forms to real curves, predicts held-out curves, and
reports the result against both the read-noise upper bound and the between-curve
spread. Nothing enters the engine.

Protocol: docs/shape-model-design.md (committed before this file existed).
Usage:
    python3 validation/accuracy/shape_models.py [--check] [--quick]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))

from k_shot_prediction import nelder_mead  # noqa: E402

OUT = ROOT / "data" / "derived" / "accuracy-shape-models.json"
DATASETS = ROOT / "validation" / "datasets"
SIGMA_AUDIT = ROOT / "data" / "derived" / "accuracy-sigma-audit.json"

LOG10_K = 9.0
K = 10.0 ** LOG10_K
LN10 = math.log(10.0)

# Transcribed from the protocol, section 2. Do not extend after a run.
FORMS = {
    "logistic": {
        "shapeParams": ["psi", "log10F0"],
        "totalParams": 4,
        "starts": {"psi": (0.4, 0.9, 1.4), "log10F0": (-4.5, -3.0)},
        "bounds": {"psi": (0.05, 2.0), "log10F0": (-7.0, -0.3)},
    },
    "gompertz": {
        "shapeParams": ["psi", "lag"],
        "totalParams": 4,
        "starts": {"psi": (0.4, 0.9, 1.4), "lag": (2.0, 6.0)},
        "bounds": {"psi": (0.05, 2.0), "lag": (0.0, 15.0)},
    },
    "richards": {
        "shapeParams": ["psi", "lag", "nu"],
        "totalParams": 5,
        "starts": {"psi": (0.4, 0.9, 1.4), "lag": (2.0, 6.0), "nu": (-0.5, 0.5)},
        "bounds": {"psi": (0.05, 2.0), "lag": (0.0, 15.0), "nu": (-0.9, 3.0)},
    },
    "baranyi-roberts": {
        "shapeParams": ["psi", "lag", "log10N0"],
        "totalParams": 5,
        "starts": {"psi": (0.4, 0.9, 1.4), "lag": (2.0, 6.0), "log10N0": (4.0, 5.0)},
        "bounds": {"psi": (0.05, 2.0), "lag": (0.0, 15.0), "log10N0": (1.0, 8.0)},
    },
    "delayed-logistic": {
        "shapeParams": ["psi", "log10F0", "lag"],
        "totalParams": 5,
        "starts": {"psi": (0.4, 0.9, 1.4), "log10F0": (-4.5, -3.0), "lag": (2.0, 6.0)},
        "bounds": {"psi": (0.05, 2.0), "log10F0": (-7.0, -0.3), "lag": (0.0, 15.0)},
    },
}

PHASES = (
    ("lag", 0.0, 0.10),
    ("exponential", 0.10, 0.50),
    ("transition", 0.50, 0.95),
    ("plateau", 0.95, 1.01),
)
CALIBRATION_CURVES = 2
K_VALUES = (1, 2, 4)


# ---------------------------------------------------------------------------
# shapes
# ---------------------------------------------------------------------------
def shape(name: str, parameters: dict, times: list[float]) -> list[float] | None:
    """g(t) in [0, 1]; None when the parameters leave the valid domain."""
    try:
        if name == "logistic":
            f0 = 10.0 ** parameters["log10F0"]
            if not 0.0 < f0 < 1.0:
                return None
            ratio = (1.0 - f0) / f0
            out = []
            for t in times:
                exponent = math.log(ratio) - parameters["psi"] * t
                if exponent > 700.0:
                    out.append(0.0)
                elif exponent < -700.0:
                    out.append(1.0)
                else:
                    out.append(1.0 / (1.0 + math.exp(exponent)))
            return out
        if name == "gompertz":
            return [
                math.exp(-math.exp(-parameters["psi"] * (t - parameters["lag"])))
                for t in times
            ]
        if name == "richards":
            nu = parameters["nu"]
            if abs(nu) < 1e-6:
                return [
                    math.exp(-math.exp(-parameters["psi"] * (t - parameters["lag"])))
                    for t in times
                ]
            out = []
            for t in times:
                base = 1.0 + nu * math.exp(-parameters["psi"] * (t - parameters["lag"]))
                if base <= 0.0:
                    return None
                out.append(base ** (-1.0 / nu))
            return out
        if name == "baranyi-roberts":
            n0 = 10.0 ** parameters["log10N0"]
            psi = parameters["psi"]
            lag = parameters["lag"]
            out = []
            for t in times:
                # A(t): the standard Baranyi-Roberts delay function.
                inner = (
                    math.exp(-psi * t) + math.exp(-psi * lag) - math.exp(-psi * (t + lag))
                )
                if inner <= 0.0:
                    return None
                a = t + math.log(inner) / psi
                exponent = psi * a
                if exponent > 700.0:
                    out.append(1.0)
                    continue
                ratio = (n0 / K) * math.exp(exponent)
                out.append(ratio / (1.0 + (n0 / K) * (math.exp(exponent) - 1.0)))
            return out
        if name == "delayed-logistic":
            f0 = 10.0 ** parameters["log10F0"]
            if not 0.0 < f0 < 1.0:
                return None
            ratio = (1.0 - f0) / f0
            lag = parameters["lag"]
            out = []
            for t in times:
                if t <= lag:
                    out.append(0.0)
                    continue
                exponent = math.log(ratio) - parameters["psi"] * (t - lag)
                if exponent > 700.0:
                    out.append(0.0)
                elif exponent < -700.0:
                    out.append(1.0)
                else:
                    out.append(1.0 / (1.0 + math.exp(exponent)))
            return out
    except (ValueError, OverflowError, ZeroDivisionError):
        return None
    raise ValueError(f"unknown shape {name!r}")


def linear_fit(values: list[float], fractions: list[float]) -> tuple[float, float, float]:
    count = len(values)
    sum_f = sum(fractions)
    sum_ff = sum(f * f for f in fractions)
    sum_y = sum(values)
    sum_fy = sum(f * y for f, y in zip(fractions, values))
    sum_yy = sum(y * y for y in values)
    denominator = count * sum_ff - sum_f * sum_f
    if denominator <= 1e-12:
        mean = sum_y / count
        return sum((y - mean) ** 2 for y in values), mean, 0.0
    scale = (count * sum_fy - sum_f * sum_y) / denominator
    baseline = (sum_y - scale * sum_f) / count
    sse = sum_yy - baseline * sum_y - scale * sum_fy
    return max(sse, 0.0), baseline, scale


def sse_for(name: str, parameters: dict, times: list[float], values: list[float]) -> float:
    fractions = shape(name, parameters, times)
    if fractions is None:
        return float("inf")
    sse, _, _ = linear_fit(values, fractions)
    return sse


def parameter_starts(spec: dict) -> list[dict]:
    keys = spec["shapeParams"]
    starts = [{}]
    for key in keys:
        extended = []
        for base in starts:
            for value in spec["starts"][key]:
                extended.append({**base, key: value})
        starts = extended
    return starts


def fit_form(name: str, times: list[float], values: list[float]) -> dict:
    spec = FORMS[name]
    keys = spec["shapeParams"]
    bounds = spec["bounds"]
    best = None
    for start in parameter_starts(spec):
        vector = [start[key] for key in keys]
        steps = [max(abs(v) * 0.2, 0.05) for v in vector]

        def objective(candidate: list[float]) -> float:
            parameters = dict(zip(keys, candidate))
            for key, value in parameters.items():
                low, high = bounds[key]
                if not (low <= value <= high):
                    return float("inf")
            return sse_for(name, parameters, times, values)

        point, value, converged = nelder_mead(objective, vector, steps, max_iterations=800)
        if best is None or value < best[1]:
            best = (dict(zip(keys, point)), value, bool(converged))
    parameters, sse, converged = best
    fractions = shape(name, parameters, times) or [0.0] * len(times)
    _, baseline, scale = linear_fit(values, fractions)
    predicted = [baseline + scale * g for g in fractions]
    return {
        "form": name,
        "parameters": {**parameters, "baseline": baseline, "scale": scale},
        "sse": sse,
        "rmse": math.sqrt(sse / len(values)),
        "converged": converged and math.isfinite(sse),
        "parameterCount": spec["totalParams"],
        "predicted": predicted,
        "fractions": fractions,
    }


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------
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
    curves.sort(key=lambda c: (c["round"], c["condition"], c["unit"]))
    return curves


def union_times(curves: list[dict]) -> list[float]:
    """All time points present in a group; rounds do not share an identical grid."""
    return sorted({time for curve in curves for time in curve["times"]})


def mean_curve(curves: list[dict], times: list[float]) -> list[float]:
    out = []
    for time in times:
        present = [c["values"][c["times"].index(time)] for c in curves if time in c["times"]]
        out.append(sum(present) / len(present) if present else 0.0)
    return out


def pooled_rmse(residuals: list[float]) -> float:
    if not residuals:
        return float("nan")
    return math.sqrt(sum(r * r for r in residuals) / len(residuals))


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------
def evaluate_holdout(group_name: str, curves: list[dict]) -> dict:
    times = union_times(curves)
    train = [c for index, c in enumerate(curves) if index % 5 != 0]
    holdout = [c for index, c in enumerate(curves) if index % 5 == 0]
    if not holdout:
        holdout, train = train[-1:], train[:-1]

    baseline_values = mean_curve(train, times)
    baseline_residuals = [
        value - baseline_values[times.index(time)]
        for curve in holdout
        for time, value in zip(curve["times"], curve["values"])
    ]
    # The irreducible floor: how far a held-out curve sits from the training mean.
    floor = pooled_rmse(baseline_residuals)

    forms = {}
    for name in FORMS:
        pooled_times = []
        pooled_values = []
        for curve in train:
            pooled_times.extend(curve["times"])
            pooled_values.extend(curve["values"])
        # Fit on the mean curve (one point per time), which is what the protocol calls
        # the mean-curve arm; the pooled arm fits every observation.
        mean_fit = fit_form(name, times, mean_curve(train, times))
        residuals = []
        for curve in holdout:
            for time, value in zip(curve["times"], curve["values"]):
                predicted = mean_fit["parameters"]["baseline"] + mean_fit["parameters"]["scale"] * shape(
                    name, mean_fit["parameters"], [time]
                )[0]
                residuals.append(value - predicted)
        forms[name] = {
            "meanCurveArm": {
                "rmse": pooled_rmse(residuals),
                "inSampleMeanCurveRmse": mean_fit["rmse"],
                "converged": mean_fit["converged"],
                "parameters": mean_fit["parameters"],
            }
        }

    return {
        "group": group_name,
        "curveCount": len(curves),
        "trainCurves": len(train),
        "holdoutCurves": len(holdout),
        "meanBaseline": {
            "holdoutRmse": floor,
            "note": "predict each held-out curve by the training mean at the same time point; no parameters",
        },
        "forms": forms,
        "betweenCurveFloor": floor,
    }


def evaluate_panel(curves: list[dict], quick: bool) -> dict:
    conditions: dict[str, list[dict]] = {}
    for curve in curves:
        conditions.setdefault(curve["condition"], []).append(curve)
    results = {}
    for k in K_VALUES:
        per_condition = []
        for condition_id in sorted(conditions):
            members = conditions[condition_id]
            if len(members) < k + CALIBRATION_CURVES + 1:
                continue
            times = union_times(members)
            train = members[:k]
            calibration = members[k : k + CALIBRATION_CURVES]
            holdout = members[k + CALIBRATION_CURVES :]
            baseline_values = mean_curve(train, times)
            baseline_residuals = [
                value - baseline_values[times.index(time)]
                for curve in holdout
                for time, value in zip(curve["times"], curve["values"])
            ]
            row = {
                "condition": condition_id,
                "holdoutCurves": len(holdout),
                "meanBaseline": {"rmse": pooled_rmse(baseline_residuals)},
                "forms": {},
            }
            for name in FORMS:
                fit = fit_form(name, times, mean_curve(train, times))
                calibration_scores = []
                for curve in calibration:
                    worst = 0.0
                    for time, value in zip(curve["times"], curve["values"]):
                        predicted = fit["parameters"]["baseline"] + fit["parameters"]["scale"] * shape(
                            name, fit["parameters"], [time]
                        )[0]
                        worst = max(worst, abs(value - predicted))
                    calibration_scores.append(worst)
                # The model's RMSE must be measured on the same curves as the
                # baseline's, i.e. the holdout. The first version accumulated
                # residuals from the CALIBRATION curves, so the two RMSEs were
                # computed on different data and the models looked better than the
                # baseline at small k purely because of that. Fixed in W2.
                residuals = []
                for curve in holdout:
                    for time, value in zip(curve["times"], curve["values"]):
                        predicted = fit["parameters"]["baseline"] + fit["parameters"]["scale"] * shape(
                            name, fit["parameters"], [time]
                        )[0]
                        residuals.append(value - predicted)
                radius = max(calibration_scores) if calibration_scores else float("nan")
                covered = 0
                total = 0
                for curve in holdout:
                    worst = 0.0
                    for time, value in zip(curve["times"], curve["values"]):
                        predicted = fit["parameters"]["baseline"] + fit["parameters"]["scale"] * shape(
                            name, fit["parameters"], [time]
                        )[0]
                        worst = max(worst, abs(value - predicted))
                    total += 1
                    covered += 1 if worst <= radius else 0
                row["forms"][name] = {
                    "rmse": pooled_rmse(residuals),
                    "converged": fit["converged"],
                    "parameters": fit["parameters"],
                    "band": {
                        "radius": radius,
                        "targetCoverage": CALIBRATION_CURVES / (CALIBRATION_CURVES + 1),
                        "empiricalCoverage": (covered / total) if total else None,
                        "curves": total,
                    },
                }
            per_condition.append(row)
            if quick and len(per_condition) >= 6:
                break
        pooled = {}
        for name in FORMS:
            residuals = []
            covered = 0
            curves_total = 0
            for row in per_condition:
                residuals.append(row["forms"][name]["rmse"] ** 2 * row["holdoutCurves"] * 43)
                covered += (row["forms"][name]["band"]["empiricalCoverage"] or 0) * row["holdoutCurves"]
                curves_total += row["holdoutCurves"]
            pooled[name] = {
                "rmse": math.sqrt(sum(residuals) / max(1, sum(row["holdoutCurves"] * 43 for row in per_condition))),
                "coverage": covered / curves_total if curves_total else None,
            }
        results[str(k)] = {
            "k": k,
            "conditions": per_condition,
            "pooled": pooled,
            "meanBaselinePooled": math.sqrt(
                sum(row["meanBaseline"]["rmse"] ** 2 * row["holdoutCurves"] for row in per_condition)
                / max(1, sum(row["holdoutCurves"] for row in per_condition))
            ),
        }
    return results


def phase_analysis(curves: list[dict], group: str) -> dict:
    """Where does the residual sit?

    Three quantities per phase, because "bias" needs a reference and the obvious
    reference is degenerate:

    - `modelBias`   mean of (observed - fitted logistic). Non-zero means the shape
                    systematically over- or under-predicts in that phase.
    - `modelRmse`   spread of the same residual.
    - `shapeGap`    mean of (fitted logistic - empirical mean curve). This is the
                    part of the error that a different shape could remove; the
                    spread around the mean curve is between-curve variation that
                    no shape can remove.

    Residuals against the mean curve itself average to zero by construction, so
    they are not reported as bias.
    """
    times = union_times(curves)
    values = mean_curve(curves, times)
    fit = fit_form("logistic", times, values)
    fraction_at = dict(zip(times, fit["fractions"]))
    mean_at = dict(zip(times, values))
    fitted_at = dict(zip(times, fit["predicted"]))

    per_phase = {}
    for label, low, high in PHASES:
        bias_terms = []
        gap_terms = []
        residual_terms = []
        for time in times:
            if not (low <= fraction_at[time] < high):
                continue
            gap_terms.append(fitted_at[time] - mean_at[time])
        for curve in curves:
            for time, value in zip(curve["times"], curve["values"]):
                if time in fraction_at and low <= fraction_at[time] < high:
                    residual = value - fitted_at[time]
                    bias_terms.append(residual)
                    residual_terms.append(residual)
        per_phase[label] = {
            "timePoints": len(gap_terms),
            "observationCount": len(bias_terms),
            "modelBias": (sum(bias_terms) / len(bias_terms)) if bias_terms else None,
            "modelRmse": pooled_rmse(residual_terms),
            "shapeGap": (sum(gap_terms) / len(gap_terms)) if gap_terms else None,
            "shapeGapRmse": pooled_rmse(gap_terms),
        }
    return {
        "group": group,
        "phaseSource": "phases defined by the group's fitted logistic mean curve (descriptive, not an independent test)",
        "meanCurveRmse": fit["rmse"],
        "perPhase": per_phase,
        "reading": "modelBias and modelRmse measure the fit; shapeGap measures how far the fitted shape sits from the empirical mean, which is the most a different shape could recover",
    }


def build(quick: bool = False) -> dict:
    audit = json.loads(SIGMA_AUDIT.read_text(encoding="utf-8"))
    read_upper = audit["summary"]["readNoiseUpperBound"]
    misfit = audit["datasets"]["figshare-cond00007-cross-round-v1"]["mismatchResidual"]["pooledRmse"]

    cond00003 = load_curves("figshare-cond00003-replicates-v1")
    cond00007 = load_curves("figshare-cond00007-cross-round-v1")
    panel = load_curves("figshare-cross-condition-panel-v1")

    holdouts = {}
    holdouts["cond00003"] = evaluate_holdout("Cond00003", cond00003)
    for round_id in sorted({c["round"] for c in cond00007}):
        members = [c for c in cond00007 if c["round"] == round_id]
        holdouts[f"cond00007-{round_id}"] = evaluate_holdout(f"Cond00007 {round_id}", members)

    phases = {}
    phases["cond00003"] = phase_analysis(cond00003, "Cond00003")
    phases["cond00007"] = phase_analysis(cond00007, "Cond00007 all rounds")
    for condition_id in sorted({c["condition"] for c in panel})[:4]:
        members = [c for c in panel if c["condition"] == condition_id]
        phases[f"panel-{condition_id}"] = phase_analysis(members, f"Panel {condition_id}")

    panel_results = evaluate_panel(panel, quick)

    # Pass line, section 6.
    verdicts = {}
    for k, block in panel_results.items():
        verdicts[k] = {}
        baseline = block["meanBaselinePooled"]
        for name in FORMS:
            ratios = []
            for row in block["conditions"]:
                base = row["meanBaseline"]["rmse"]
                if base > 0:
                    ratios.append(row["forms"][name]["rmse"] / base)
            ratios.sort()
            median = ratios[len(ratios) // 2] if ratios else None
            not_worse = sum(1 for r in ratios if r <= 1.02) / len(ratios) if ratios else None
            verdicts[k][name] = {
                "pooledRatio": block["pooled"][name]["rmse"] / baseline if baseline else None,
                "medianRatio": median,
                "fractionNotWorseThanBaseline": not_worse,
                "amplitudeMet": (block["pooled"][name]["rmse"] <= 1.5 * baseline) if baseline else None,
            }

    return {
        "kind": "ecolab.accuracy-shape-models",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/shape_models.py",
        "protocol": "docs/shape-model-design.md (committed before this script existed)",
        "quick": quick,
        "inputs": {
            "datasets": {
                "cond00003": len(cond00003),
                "cond00007": len(cond00007),
                "panel": len(panel),
            },
            "forms": {name: spec["totalParams"] for name, spec in FORMS.items()},
            "readNoiseUpperBound": read_upper,
            "misfitResidual": misfit,
            "calibrationCurves": CALIBRATION_CURVES,
            "kValues": list(K_VALUES),
        },
        "holdout": holdouts,
        "phases": phases,
        "panel": panel_results,
        "verdicts": verdicts,
        "applied": False,
        "appliedNote": "Research report only. src/ untouched, no version bump, nothing enters the engine.",
    }


def sanitize(value):
    """JSON has no NaN; a non-finite number here means the fit failed, not that it was large."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: sanitize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--quick", action="store_true")
    arguments = parser.parse_args()

    document = sanitize(build(quick=arguments.quick))
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if arguments.check:
        if OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("shape models do not reproduce the frozen file")
        print("shape models reproduce the frozen file exactly")
        return

    OUT.write_text(payload, encoding="utf-8")
    print("holdout RMSE (mean-curve arm) vs mean baseline")
    for group, block in document["holdout"].items():
        print(f"  {group}: baseline {block['meanBaseline']['holdoutRmse']:.5f}")
        for name, entry in block["forms"].items():
            ratio = entry["meanCurveArm"]["rmse"] / block["meanBaseline"]["holdoutRmse"]
            print(f"    {name:18} {entry['meanCurveArm']['rmse']:.5f}  x{ratio:.2f}")
    print("panel pooled ratio to baseline")
    for k, block in document["verdicts"].items():
        print(f"  k={k}: " + "  ".join(f"{n}:{v['pooledRatio']:.2f}" for n, v in block.items()))
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
