"""Does random-effects pooling beat a pooled fit when replicates differ?

The external dataset shows that replicate curves of one condition can differ in
growth rate by 13-17 percent. A pooled fit then returns a compromise that
describes none of them. This stage measures the cost of that compromise against
the random-effects alternative on data where the truth is known.

Design
------
Each replicate draws a curve-level ``psi`` and ``log10 N0`` from a normal
distribution around the condition mean, simulates an untreated OD600 curve, and
fits it two ways:

``pooled``  one parameter vector for all curves (what the current workflow does)
``meta``    per-curve fits combined by DerSimonian-Laird random effects

Both are compared with the condition mean, which is the quantity of interest.
``tau = 0`` is the well-specified control: pooling should be fine there, and a
method that only wins at ``tau > 0`` is not automatically better.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np

from ..datasets.synthetic import generate_latent_od_dataset
from ..models.curve_meta import pool_curves
from ..models.profile import (
    DEFAULT_LATENT_BOUNDS,
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PSI_MAX,
    fit_latent_growth,
)
from ..models.registry import load_growth_model_parameters

CONDITION_PSI = 0.45
CONDITION_LOG10_N0 = 4.60
NOISE_OD = 0.004
CURVES_PER_CONDITION = 4
HETEROGENEITY_LEVELS = (0.0, 0.08, 0.16)
REPLICATES = 120
BASE_SEED = 20261202

#: Curve counts used for the design sweep at the observed between-curve spread.
#: Precision scales as ``1/sqrt(k)``, so this sweep is what separates an
#: estimator improvement from a design improvement.
CURVE_COUNT_SWEEP = (6, 8, 12)
CURVE_SWEEP_REPLICATES = 600


def _one_replicate(spec: tuple[float, int, int]) -> dict:
    tau, curves, replicate = spec
    parameters = load_growth_model_parameters()
    rng = np.random.default_rng(
        BASE_SEED + 7919 * int(round(tau * 1000)) + 104729 * curves + replicate
    )

    grouped: dict[str, list[dict]] = {}
    for index in range(curves):
        psi = float(rng.normal(CONDITION_PSI, tau)) if tau > 0 else CONDITION_PSI
        log10_n0 = float(rng.normal(CONDITION_LOG10_N0, tau)) if tau > 0 else CONDITION_LOG10_N0
        psi = float(np.clip(psi, 0.06, 0.79))
        log10_n0 = float(np.clip(log10_n0, 3.1, 8.4))
        dataset = generate_latent_od_dataset(
            parameters,
            psi,
            log10_n0,
            0.0827,
            0.2463,
            unit_count=1,
            noise_sigma_od=NOISE_OD,
            seed=int(rng.integers(1, 2**31 - 1)),
        )
        unit = f"curve-{index:02d}"
        grouped[unit] = [
            {
                "observationId": f"{unit}|{time:g}",
                "independentUnitId": unit,
                "timeHours": float(time),
                "value": float(value),
                "mediumId": "simulated",
                "role": "training",
            }
            for time, value in zip(dataset.times_hours, dataset.observed_od)
        ]

    times = np.concatenate([np.array([row["timeHours"] for row in rows]) for rows in grouped.values()])
    values = np.concatenate([np.array([row["value"] for row in rows]) for rows in grouped.values()])
    units = [row["independentUnitId"] for rows in grouped.values() for row in rows]
    pooled = fit_latent_growth(times, values, units, parameters, bounds=DEFAULT_LATENT_BOUNDS)
    meta = pool_curves(grouped, parameters)

    record = {
        "tau": tau,
        "curves": curves,
        "replicate": replicate,
        "pooled": {
            "psi": pooled["parameters"][PSI_MAX],
            "log10N0": pooled["parameters"][LOG10_N0],
            "macroRmse": pooled["metrics"]["macroRmse"],
        },
        "meta": {},
    }
    for name, truth in ((PSI_MAX, CONDITION_PSI), (LOG10_N0, CONDITION_LOG10_N0)):
        entry = meta["parameters"][name]
        methods = {}
        for method in ("dl", "remlHksj"):
            sub = entry.get(method) or {}
            estimate = sub.get("estimate")
            standard_error = sub.get("standardError")
            critical = sub.get("criticalValue")
            methods[method] = {
                "estimate": estimate,
                "standardError": standard_error,
                "covered": bool(
                    estimate is not None
                    and standard_error is not None
                    and critical is not None
                    and abs(estimate - truth) <= critical * standard_error
                ),
            }
        record["meta"][name] = methods
    record["meta"]["perCurveMacroRmse"] = meta["perCurveMacroRmse"]
    return record


def _summarise(records: list[dict], key: str, truth: float) -> dict:
    values = [record[key] for record in records if record[key] is not None]
    if not values:
        return {"count": 0, "bias": None, "rmse": None}
    array = np.asarray(values, dtype=float)
    bias = float(array.mean() - truth)
    return {
        "count": int(array.size),
        "mean": float(array.mean()),
        "bias": bias,
        "relativeBias": bias / truth,
        "rmse": float(np.sqrt(np.mean((array - truth) ** 2))),
        "standardDeviation": float(array.std(ddof=1)) if array.size > 1 else None,
    }


def _summarise_cell(subset: list[dict], tau: float, curves: int) -> dict:
    pooled_psi = _summarise(
        [{"value": record["pooled"]["psi"]} for record in subset], "value", CONDITION_PSI
    )
    pooled_n0 = _summarise(
        [{"value": record["pooled"]["log10N0"]} for record in subset], "value", CONDITION_LOG10_N0
    )
    methods = {}
    for method in ("dl", "remlHksj"):
        methods[method] = {
            "psi": _summarise(
                [{"value": record["meta"][PSI_MAX][method]["estimate"]} for record in subset],
                "value",
                CONDITION_PSI,
            ),
            "log10N0": _summarise(
                [{"value": record["meta"][LOG10_N0][method]["estimate"]} for record in subset],
                "value",
                CONDITION_LOG10_N0,
            ),
            "psiIntervalCoverage": float(
                np.mean([record["meta"][PSI_MAX][method]["covered"] for record in subset])
            ),
            "psiMeanStandardError": float(
                np.mean([record["meta"][PSI_MAX][method]["standardError"] for record in subset])
            ),
        }

    meta_psi = methods["remlHksj"]["psi"]
    return {
        "betweenCurveSd": tau,
        "curves": curves,
        "replicates": len(subset),
        "pooled": {
            "psi": pooled_psi,
            "log10N0": pooled_n0,
            "macroRmse": float(np.mean([record["pooled"]["macroRmse"] for record in subset])),
        },
        "meta": {
            "psi": meta_psi,
            "log10N0": methods["remlHksj"]["log10N0"],
            "macroRmse": float(
                np.mean([record["meta"]["perCurveMacroRmse"] for record in subset])
            ),
            "psiIntervalCoverage": methods["remlHksj"]["psiIntervalCoverage"],
        },
        "dl": {
            "psi": methods["dl"]["psi"],
            "psiIntervalCoverage": methods["dl"]["psiIntervalCoverage"],
            "psiMeanStandardError": methods["dl"]["psiMeanStandardError"],
        },
        "remlHksj": {
            "psi": methods["remlHksj"]["psi"],
            "psiIntervalCoverage": methods["remlHksj"]["psiIntervalCoverage"],
            "psiMeanStandardError": methods["remlHksj"]["psiMeanStandardError"],
        },
        "rmseRatioPooledOverMeta": (
            pooled_psi["rmse"] / meta_psi["rmse"] if meta_psi["rmse"] not in (None, 0) else None
        ),
        "rmseRatioDlOverReml": (
            methods["dl"]["psi"]["rmse"] / meta_psi["rmse"]
            if meta_psi["rmse"] not in (None, 0)
            else None
        ),
    }


def run_heterogeneity_study(
    replicates: int = REPLICATES,
    sweep_replicates: int = CURVE_SWEEP_REPLICATES,
    workers: int | None = None,
) -> dict:
    primary = [(tau, CURVES_PER_CONDITION) for tau in HETEROGENEITY_LEVELS]
    sweep = [(HETEROGENEITY_LEVELS[1], curves) for curves in CURVE_COUNT_SWEEP]
    specs = [(tau, curves, replicate) for (tau, curves) in primary for replicate in range(replicates)]
    specs += [
        (tau, curves, replicate)
        for (tau, curves) in sweep
        for replicate in range(sweep_replicates)
    ]
    with ProcessPoolExecutor(max_workers=workers or 4) as executor:
        records = list(executor.map(_one_replicate, specs, chunksize=8))

    levels = [
        _summarise_cell(
            [record for record in records if record["tau"] == tau and record["curves"] == curves],
            tau,
            curves,
        )
        for (tau, curves) in primary
    ]
    curve_sweep = [
        _summarise_cell(
            [record for record in records if record["tau"] == tau and record["curves"] == curves],
            tau,
            curves,
        )
        for (tau, curves) in sweep
    ]

    baseline = next(level for level in levels if level["betweenCurveSd"] == HETEROGENEITY_LEVELS[1])
    for level in curve_sweep:
        level["standardErrorReductionVsFourCurves"] = (
            1.0 - level["remlHksj"]["psiMeanStandardError"]
            / baseline["remlHksj"]["psiMeanStandardError"]
        )

    return {
        "kind": "ecolab.validation.heterogeneity",
        "schemaVersion": "1.0.0",
        "design": {
            "conditionPsi": CONDITION_PSI,
            "conditionLog10N0": CONDITION_LOG10_N0,
            "noiseOd": NOISE_OD,
            "curvesPerCondition": CURVES_PER_CONDITION,
            "replicates": replicates,
            "heterogeneityLevels": list(HETEROGENEITY_LEVELS),
            "curveCountSweep": list(CURVE_COUNT_SWEEP),
            "curveSweepReplicates": sweep_replicates,
            "baseSeed": BASE_SEED,
        },
        "levels": levels,
        "curveSweep": curve_sweep,
        "interpretation": (
            "The condition mean is the target. A pooled fit is efficient when tau is zero and biased "
            "when it is not; random effects stay close to unbiased at the cost of a wider interval. "
            "The tau = 0 control is what makes that a conditional statement rather than a slogan. "
            "The curve-count sweep separates estimator gains from design gains: standard error falls "
            "as 1/sqrt(k), so precision beyond the estimator limit has to come from more replicates."
        ),
    }


def main() -> dict:
    import json

    result = run_heterogeneity_study()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return result


if __name__ == "__main__":
    main()
