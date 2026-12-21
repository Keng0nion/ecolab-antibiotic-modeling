"""Curve-level estimates and random-effects pooling.

Why this exists
---------------
A pooled fit assumes every replicate curve of a condition follows one parameter
vector. When replicate curves differ — different inoculum state, different plate
row, different batch — that assumption produces a compromise fit that describes
none of them, and the residual grows even though every individual curve is
described well.

The fix is not a different growth law. It is to estimate each curve on its own
and then combine the curve-level estimates with a random-effects model, which
keeps the between-curve variance in the uncertainty instead of pretending it is
zero.

The pooling decision is data-driven: the DerSimonian-Laird heterogeneity
statistic ``Q`` and ``I^2`` say how much of the spread is real between-curve
variation rather than sampling noise. When ``I^2`` is large, a fixed-effect
pooled estimate is not a summary of the curves — it is an artefact.
"""

from __future__ import annotations

import math

import numpy as np

from .observation import profile_od_layer
from .profile import (
    DEFAULT_LATENT_BOUNDS,
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PSI_MAX,
    fit_latent_growth,
    latent_fractions_at,
)
from .registry import GrowthModelParameters

#: Parameters estimated per curve plus the two profiled OD-layer terms.
PARAMETERS_PER_CURVE = 4


def _curve_information(
    times: np.ndarray,
    values: np.ndarray,
    parameters: GrowthModelParameters,
    theta: np.ndarray,
    sse: float,
) -> dict:
    """Local 2x2 covariance for ``(psiMax, log10 N0)`` at the curve optimum."""

    carrying = parameters.carrying_capacity_log10

    def prediction(point: np.ndarray) -> np.ndarray:
        fractions = latent_fractions_at(times, point[0], point[1], carrying)
        layer = profile_od_layer(fractions, values)
        return layer.baseline_od + layer.scale_od * fractions

    columns = []
    for index, name in enumerate(LATENT_PARAMETER_NAMES):
        lower, upper = DEFAULT_LATENT_BOUNDS[name]
        step = 1e-4 * (upper - lower)
        high = theta.copy()
        low = theta.copy()
        high[index] += step
        low[index] -= step
        columns.append((prediction(high) - prediction(low)) / (2 * step))
    jacobian = np.column_stack(columns)
    jtj = jacobian.T @ jacobian
    dof = max(1, values.size - PARAMETERS_PER_CURVE)
    try:
        covariance = np.linalg.inv(jtj) * (sse / dof)
    except np.linalg.LinAlgError:
        return {"covariance": None, "standardErrors": {name: None for name in LATENT_PARAMETER_NAMES}}
    diagonal = np.clip(np.diag(covariance), 0.0, None)
    return {
        "covariance": covariance,
        "standardErrors": {
            name: float(math.sqrt(diagonal[index])) for index, name in enumerate(LATENT_PARAMETER_NAMES)
        },
    }


def per_curve_estimates(
    grouped: dict[str, list[dict]],
    parameters: GrowthModelParameters,
) -> list[dict]:
    """Fit each curve independently and return estimates with local standard errors."""

    carrying = parameters.carrying_capacity_log10
    estimates = []
    for unit in sorted(grouped):
        rows = grouped[unit]
        times = np.asarray([row["timeHours"] for row in rows], dtype=float)
        values = np.asarray([row["value"] for row in rows], dtype=float)
        units = [row["independentUnitId"] for row in rows]
        fit = fit_latent_growth(times, values, units, parameters)
        theta = np.array([fit["parameters"][name] for name in LATENT_PARAMETER_NAMES], dtype=float)
        information = _curve_information(times, values, parameters, theta, fit["sumSquaredError"])
        estimates.append(
            {
                "independentUnitId": unit,
                "observationCount": int(values.size),
                "parameters": dict(fit["parameters"]),
                "standardErrors": information["standardErrors"],
                "macroRmse": fit["metrics"]["macroRmse"],
                "pooledRmse": fit["metrics"]["pooledRmse"],
                "carryingCapacityLog10": carrying,
            }
        )
    return estimates


def _dl_tau_squared(y: np.ndarray, v: np.ndarray) -> float:
    weights = 1.0 / v
    fixed = float(np.sum(weights * y) / np.sum(weights))
    q = float(np.sum(weights * (y - fixed) ** 2))
    degrees = len(y) - 1
    denominator = float(np.sum(weights) - np.sum(weights**2) / np.sum(weights))
    return max(0.0, (q - degrees) / denominator) if denominator > 0 else 0.0


def _reml_tau_squared(y: np.ndarray, v: np.ndarray, max_iterations: int = 200) -> float:
    """Restricted maximum likelihood for the between-curve variance.

    DerSimonian-Laird is a moment estimator and is known to underestimate
    ``tau^2`` with few curves. REML iterates the score equation instead, which
    matters here because four curves per condition is exactly the small-``k``
    regime where the difference shows up.

    The raw Fisher-scoring step can overshoot when the per-curve variances span
    two orders of magnitude, so the step is damped and ``tau^2`` is bounded by
    the observed spread of the curve-level estimates. Without that guard the
    iteration diverges on real data and returns a ``tau`` far larger than any
    difference between the curves.
    """

    tau_squared = _dl_tau_squared(y, v)
    ceiling = max(float(np.var(y, ddof=1)) if len(y) > 1 else 0.0, tau_squared)
    for _ in range(max_iterations):
        weights = 1.0 / (v + tau_squared)
        estimate = float(np.sum(weights * y) / np.sum(weights))
        numerator = float(np.sum(weights**2 * ((y - estimate) ** 2 - v)))
        denominator = float(np.sum(weights**2)) + 1.0 / float(np.sum(weights))
        if denominator <= 0:
            break
        step = numerator / denominator
        updated = min(max(0.0, tau_squared + 0.5 * step), ceiling)
        if abs(updated - tau_squared) < 1e-12:
            tau_squared = updated
            break
        tau_squared = updated
    return tau_squared


def random_effects(values: list[float], variances: list[float]) -> dict:
    """Random-effects summary of curve-level estimates.

    Reports two estimators side by side because they disagree exactly where it
    matters — with few curves and real between-curve spread:

    ``dl``        DerSimonian-Laird ``tau^2`` with a normal interval
    ``remlHksj``  REML ``tau^2`` with the Hartung-Knapp-Sidik-Jonkman interval

    The HKSJ interval uses a t quantile with ``k - 1`` degrees of freedom, which
    is what keeps coverage near nominal when ``k`` is small. The top-level keys
    report the DerSimonian-Laird result, because it does not require the
    per-curve variances to be calibrated; the REML-HKSJ result is reported under
    ``remlHksj`` for comparison.
    """

    from scipy.stats import norm, t as t_distribution

    usable = [
        (float(value), float(variance))
        for value, variance in zip(values, variances)
        if value is not None and variance is not None and math.isfinite(value) and variance > 0
    ]
    if len(usable) < 2:
        return {
            "count": len(usable),
            "estimate": usable[0][0] if usable else None,
            "standardError": math.sqrt(usable[0][1]) if usable else None,
            "betweenCurveVariance": None,
            "iSquared": None,
            "q": None,
            "degreesOfFreedom": None,
            "method": "insufficient_curves",
        }

    y = np.array([value for value, _ in usable])
    v = np.array([variance for _, variance in usable])
    degrees = len(usable) - 1

    fixed_weights = 1.0 / v
    fixed = float(np.sum(fixed_weights * y) / np.sum(fixed_weights))
    q = float(np.sum(fixed_weights * (y - fixed) ** 2))
    i_squared = max(0.0, (q - degrees) / q) if q > 0 else 0.0

    tau_dl = _dl_tau_squared(y, v)
    tau_reml = _reml_tau_squared(y, v)

    def _weighted(tau_squared: float) -> tuple[float, float, np.ndarray]:
        weights = 1.0 / (v + tau_squared)
        estimate = float(np.sum(weights * y) / np.sum(weights))
        return estimate, float(math.sqrt(1.0 / np.sum(weights))), weights

    dl_estimate, dl_se, _ = _weighted(tau_dl)
    reml_estimate, reml_se, reml_weights = _weighted(tau_reml)

    # Hartung-Knapp-Sidik-Jonkman: scale the interval by the observed spread of
    # the curve-level estimates around the summary, and use a t quantile. The
    # scaling factor ``q`` should be about 1 when the per-curve variances are
    # calibrated; far below 1 means those variances are too large and HKSJ will
    # produce an interval that is too narrow, so the flag is reported.
    spread = float(np.sum(reml_weights * (y - reml_estimate) ** 2) / (len(usable) - 1))
    hksj_dispersion = spread
    hksj_se = math.sqrt(spread / float(np.sum(reml_weights))) if spread > 0 else reml_se
    hksj_critical = float(t_distribution.ppf(0.975, degrees))
    dl_critical = float(norm.ppf(0.975))

    return {
        "count": len(usable),
        # DerSimonian-Laird stays the reported estimator: it is the standard
        # choice and, unlike HKSJ, it does not depend on the per-curve variances
        # being calibrated — which they are not when a single curve is misfitted.
        "estimate": dl_estimate,
        "standardError": dl_se,
        "criticalValue": dl_critical,
        "fixedEffectEstimate": fixed,
        "betweenCurveVariance": tau_dl,
        "betweenCurveStandardDeviation": math.sqrt(tau_dl),
        "iSquared": i_squared,
        "q": q,
        "degreesOfFreedom": degrees,
        "method": "dersimonian_laird",
        "dl": {
            "estimate": dl_estimate,
            "standardError": dl_se,
            "criticalValue": dl_critical,
            "betweenCurveVariance": tau_dl,
        },
        "remlHksj": {
            "estimate": reml_estimate,
            "standardError": hksj_se,
            "criticalValue": hksj_critical,
            "betweenCurveVariance": tau_reml,
            "dispersion": hksj_dispersion,
            "variancesCalibrated": bool(0.5 <= hksj_dispersion <= 2.0),
        },
    }


def pool_curves(grouped: dict[str, list[dict]], parameters: GrowthModelParameters) -> dict:
    """Per-curve fits plus a random-effects summary for each latent parameter."""

    estimates = per_curve_estimates(grouped, parameters)
    summary = {}
    for name in LATENT_PARAMETER_NAMES:
        values = [entry["parameters"][name] for entry in estimates]
        variances = [
            (entry["standardErrors"][name] ** 2)
            if entry["standardErrors"][name] is not None
            else None
            for entry in estimates
        ]
        summary[name] = random_effects(values, variances)

    rmses = [entry["macroRmse"] for entry in estimates]
    return {
        "curveCount": len(estimates),
        "curves": estimates,
        "parameters": summary,
        "perCurveMacroRmse": float(np.mean(rmses)) if rmses else None,
        "perCurveRmse": rmses,
        "heterogeneous": bool(
            summary[PSI_MAX]["iSquared"] is not None and summary[PSI_MAX]["iSquared"] > 0.5
        ),
    }
