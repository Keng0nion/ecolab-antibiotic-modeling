"""Independent fitting and profile-likelihood machinery.

Two statistical objects are built here:

1. **The latent growth model calibration** used by the project for untreated
   OD600 data: fit ``(psiMax, log10 N0)`` with the OD nuisance parameters
   profiled analytically at every objective evaluation.
2. **Profile likelihood**: fix one parameter, re-optimize the rest, and find the
   parameter values where the profile negative log-likelihood rises by the 95%
   likelihood-ratio threshold for one degree of freedom,
   ``0.5 * chi2.ppf(0.95, 1) = 1.920729410347062``.

The Gaussian residual scale is profiled analytically:
``NLL(SSE) = (n/2) * ln(SSE/n)``, which is the maximized Gaussian likelihood up
to a parameter-free constant. Because only differences are used, that constant
cancels.

Intervals produced here are *profile-likelihood support intervals* under a
homoscedastic Gaussian residual model, conditional on the model form, the
parameter bounds and the fitted nuisance structure. They are not coverage
certificates.
"""

from __future__ import annotations

import math
from typing import Callable, Mapping, Sequence

import numpy as np
from scipy.optimize import brentq, minimize

from .observation import _profile_od_layer_prepared, latent_fraction, profile_od_layer
from .regoes_logistic import LN10
from .registry import GrowthModelParameters

_PROFILE_OD_LAYER = profile_od_layer

PSI_MAX = "psiMaxLog10PerHour"
LOG10_N0 = "initialStates.pooled.log10PopulationDensity"
LATENT_PARAMETER_NAMES = (PSI_MAX, LOG10_N0)

#: Bounds declared by the project's research workflow for the latent model.
DEFAULT_LATENT_BOUNDS: dict[str, tuple[float, float]] = {
    PSI_MAX: (0.05, 0.8),
    LOG10_N0: (3.0, 8.5),
}

#: 0.5 * chi2.ppf(0.95, df=1); the 95% profile-likelihood threshold.
PROFILE_THRESHOLD_95 = 1.920729410347062

#: Free mean parameters: two latent parameters plus baselineOd and scaleOd.
DEFAULT_ESTIMATED_PARAMETER_COUNT = 4


def finite_sample_threshold(
    observation_count: int,
    parameter_count: int = DEFAULT_ESTIMATED_PARAMETER_COUNT,
    confidence: float = 0.95,
) -> float | None:
    """Extra-SSE F reference mapped to profiled Gaussian delta-NLL.

    Exact for regular linear Gaussian regression, approximate for nonlinear
    regression. Count free mean parameters, excluding profiled variance.
    """

    from scipy.stats import f as f_distribution

    degrees_of_freedom = int(observation_count) - int(parameter_count)
    if degrees_of_freedom <= 0:
        return None
    return float(0.5 * observation_count * math.log1p(
        f_distribution.ppf(confidence, 1, degrees_of_freedom) / degrees_of_freedom
    ))


def calibrated_threshold(
    likelihood_ratios_at_truth: Sequence[float], confidence: float = 0.95
) -> float | None:
    """Empirical quantile threshold from ``2 * (nll - nll_mle)`` values.

    Reported as a diagnostic only. The 95th percentile of a heavy-tailed
    statistic needs far more than a few thousand draws to stabilise, so this
    number is useful for showing where the reference distribution sits but not
    for building the interval. :func:`bartlett_threshold` is the stable version.
    """

    values = [float(value) for value in likelihood_ratios_at_truth if value is not None and math.isfinite(value)]
    if len(values) < 20:
        return None
    return float(0.5 * np.quantile(np.asarray(values, dtype=float), confidence))


def bartlett_threshold(
    likelihood_ratios_at_truth: Sequence[float], confidence: float = 0.95
) -> float | None:
    """Moment-scaled ("Bartlett") finite-sample threshold on the ``0.5 * LR`` scale.

    Under the asymptotic reference ``E[2 * (nll - nll_mle)] = 1``. A finite-sample
    design typically has a mean slightly above one, and dividing the statistic by
    that mean restores the reference distribution to first order. The mean is far
    more stable than an empirical 95th percentile: with a few thousand datasets
    the quantile still moves by tenths, while the mean is pinned to a few
    hundredths. Returns ``None`` when there are too few values.
    """

    from scipy.stats import chi2

    values = [float(value) for value in likelihood_ratios_at_truth if value is not None and math.isfinite(value)]
    if len(values) < 20:
        return None
    scale = float(np.mean(values))
    if not math.isfinite(scale) or scale <= 0:
        return None
    return float(0.5 * scale * chi2.ppf(confidence, 1))


def gaussian_profile_nll(sum_squared_error: float, observation_count: int) -> float | None:
    """Maximized-scale Gaussian negative log-likelihood (up to a constant)."""

    if not math.isfinite(sum_squared_error) or sum_squared_error <= 0.0:
        return None
    if observation_count <= 0:
        return None
    return 0.5 * observation_count * math.log(sum_squared_error / observation_count)


def latent_fractions_at(
    times_hours: Sequence[float],
    psi_max_log10_per_h: float,
    initial_log10_population: float,
    carrying_capacity_log10: float,
) -> np.ndarray:
    """``N(t)/K`` for untreated logistic growth started at ``t = 0``."""

    times = np.asarray(times_hours, dtype=float)
    fraction0 = 10.0 ** (initial_log10_population - carrying_capacity_log10)
    rate = LN10 * psi_max_log10_per_h
    exponent = rate * times
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        numerator = fraction0 * np.exp(exponent)
        denominator = 1.0 + fraction0 * np.expm1(exponent)
        ratio = numerator / denominator
    if not np.isfinite(ratio).all():
        with np.errstate(divide='ignore', invalid='ignore'):
            log_fraction = np.log(fraction0) + exponent
        ratio = np.where(np.isfinite(ratio), ratio, np.where(log_fraction > 0, 1.0, 0.0))
    return np.minimum(1.0, ratio)


def _metrics(
    times: np.ndarray,
    values: np.ndarray,
    predictions: np.ndarray,
    unit_ids: Sequence[str],
) -> tuple[dict, list[dict]]:
    residual = values - predictions
    units = sorted(set(unit_ids))
    per_unit = []
    for unit in units:
        mask = np.asarray([identifier == unit for identifier in unit_ids])
        unit_residual = residual[mask]
        per_unit.append(
            {
                "independentUnitId": unit,
                "count": int(mask.sum()),
                "rmse": float(np.sqrt(np.mean(unit_residual**2))),
                "mae": float(np.mean(np.abs(unit_residual))),
                "meanResidual": float(np.mean(unit_residual)),
            }
        )
    summary = {
        "observationCount": int(values.size),
        "independentUnitCount": len(units),
        "macroRmse": float(np.mean([row["rmse"] for row in per_unit])),
        "pooledRmse": float(np.sqrt(np.mean(residual**2))),
        "mae": float(np.mean(np.abs(residual))),
        "meanResidual": float(np.mean(residual)),
        "medianAbsoluteError": float(np.median(np.abs(residual))),
        "residualConvention": "observed - predicted",
    }
    return summary, per_unit


def fit_latent_growth(
    times_hours: Sequence[float],
    observed_od: Sequence[float],
    unit_ids: Sequence[str],
    parameters: GrowthModelParameters,
    bounds: Mapping[str, tuple[float, float]] | None = None,
    starts: Sequence[Mapping[str, float]] | None = None,
) -> dict:
    """Fit ``(psiMax, log10 N0)`` to untreated OD600 with profiled nuisance.

    The objective is the pooled training SSE after profiling ``baselineOd`` and
    ``scaleOd`` at every evaluation, matching the project's legacy latent-model
    calibration. No drug parameters are fitted.
    """

    bound_map = {name: tuple(bounds[name]) if bounds else DEFAULT_LATENT_BOUNDS[name] for name in LATENT_PARAMETER_NAMES}
    times = np.asarray(times_hours, dtype=float)
    values = np.asarray(observed_od, dtype=float)
    carrying = parameters.carrying_capacity_log10
    lower = np.array([bound_map[name][0] for name in LATENT_PARAMETER_NAMES])
    upper = np.array([bound_map[name][1] for name in LATENT_PARAMETER_NAMES])

    if profile_od_layer is _PROFILE_OD_LAYER and values.size and np.all(np.isfinite(values)) and not np.any(values < 0.0):
        y_mean = float(values.mean())
        y_centered = values - y_mean

        def evaluate(vector: np.ndarray) -> tuple[float, object, np.ndarray]:
            fractions = latent_fractions_at(times, vector[0], vector[1], carrying)
            layer = _profile_od_layer_prepared(fractions, values, y_mean, y_centered)
            return layer.sum_squared_error, layer, fractions
    else:
        def evaluate(vector: np.ndarray) -> tuple[float, object, np.ndarray]:
            fractions = latent_fractions_at(times, vector[0], vector[1], carrying)
            layer = profile_od_layer(fractions, values)
            return layer.sum_squared_error, layer, fractions

    def objective(vector: np.ndarray) -> float:
        try:
            return evaluate(vector)[0]
        except (ValueError, FloatingPointError):
            return float("inf")

    if starts is None:
        mid = (lower + upper) / 2.0
        starts = [
            {PSI_MAX: mid[0], LOG10_N0: mid[1]},
            {PSI_MAX: parameters.psi_max_log10_per_h, LOG10_N0: mid[1]},
            {PSI_MAX: lower[0] + 0.3 * (upper[0] - lower[0]), LOG10_N0: lower[1] + 0.2 * (upper[1] - lower[1])},
            {PSI_MAX: lower[0] + 0.7 * (upper[0] - lower[0]), LOG10_N0: lower[1] + 0.8 * (upper[1] - lower[1])},
        ]

    best_vector = None
    best_value = float("inf")
    total_evaluations = 0
    runs = []
    for start in starts:
        initial = np.clip(
            np.array([start[PSI_MAX], start[LOG10_N0]], dtype=float),
            lower + 1e-12,
            upper - 1e-12,
        )
        result = minimize(
            objective,
            initial,
            method="L-BFGS-B",
            bounds=list(zip(lower, upper)),
            options={"ftol": 1e-15, "gtol": 1e-12, "maxiter": 5000, "maxfun": 40000},
        )
        total_evaluations += int(result.nfev)
        runs.append(
            {
                "start": {PSI_MAX: float(initial[0]), LOG10_N0: float(initial[1])},
                "objective": float(result.fun),
                "evaluations": int(result.nfev),
                "converged": bool(result.success),
                "message": str(result.message),
            }
        )
        if result.fun < best_value:
            best_value = float(result.fun)
            best_vector = np.asarray(result.x, dtype=float)

    sse, layer, fractions = evaluate(best_vector)
    predictions = layer.baseline_od + layer.scale_od * fractions
    metrics, per_unit = _metrics(times, values, predictions, unit_ids)
    nll = gaussian_profile_nll(sse, values.size)

    return {
        "status": "FIT_COMPLETED" if math.isfinite(sse) else "FIT_FAILED",
        "method": "scipy_lbfgsb_multistart_profiled_nuisance",
        "parameterNames": list(LATENT_PARAMETER_NAMES),
        "bounds": {name: list(bound_map[name]) for name in LATENT_PARAMETER_NAMES},
        "parameters": {
            PSI_MAX: float(best_vector[0]),
            LOG10_N0: float(best_vector[1]),
        },
        "nuisance": layer.as_dict(),
        "sumSquaredError": float(sse),
        "negativeLogLikelihood": nll,
        "observationCount": int(values.size),
        "metrics": metrics,
        "perUnit": per_unit,
        "runs": runs,
        "evaluations": total_evaluations,
        "converged": bool(np.isfinite(best_value)),
    }


def profile_grid(
    lower: float, upper: float, estimate: float, point_count: int
) -> list[float]:
    """Uniform grid with the estimate substituted for the nearest interior point.

    Mirrors the project's grid construction so that grid-only and root-refined
    endpoints can be compared on equal terms.
    """

    if point_count < 3:
        raise ValueError("point_count must be at least 3.")
    values = [lower + (upper - lower) * index / (point_count - 1) for index in range(point_count)]
    interior = list(range(1, point_count - 1))
    nearest = min(interior, key=lambda index: abs(values[index] - estimate))
    values[nearest] = min(upper, max(lower, estimate))
    unique = sorted(set(values))
    while len(unique) < point_count:
        gaps = [(unique[i + 1] - unique[i], i) for i in range(len(unique) - 1)]
        _, index = max(gaps)
        unique.insert(index + 1, (unique[index] + unique[index + 1]) / 2.0)
    return unique


def _optimize_free(
    objective: Callable[[np.ndarray], float],
    theta: Mapping[str, float],
    fixed_name: str,
    bounds: Mapping[str, tuple[float, float]],
    starts: Sequence[Mapping[str, float]] | None = None,
) -> tuple[float, dict[str, float], int]:
    """Minimize over every parameter except ``fixed_name``."""

    names = [name for name in LATENT_PARAMETER_NAMES if name != fixed_name]
    lower = np.array([bounds[name][0] for name in names])
    upper = np.array([bounds[name][1] for name in names])
    fixed_index = LATENT_PARAMETER_NAMES.index(fixed_name)
    free_indices = [LATENT_PARAMETER_NAMES.index(name) for name in names]
    base = np.array([theta[name] for name in LATENT_PARAMETER_NAMES], dtype=float)
    base[fixed_index] = theta[fixed_name]

    def packed(vector: np.ndarray) -> np.ndarray:
        full = base.copy()
        full[free_indices] = vector
        return full

    def wrapped(vector: np.ndarray) -> float:
        try:
            return objective(packed(vector))
        except (ValueError, FloatingPointError):
            return float("inf")

    candidate_starts = []
    if starts:
        candidate_starts.extend(starts)
    candidate_starts.append({name: theta[name] for name in names})
    midpoint = {name: (bounds[name][0] + bounds[name][1]) / 2.0 for name in names}
    if all(abs(midpoint[name] - theta[name]) > 1e-12 for name in names):
        candidate_starts.append(midpoint)

    best_value = float("inf")
    best_full = np.array([theta[name] for name in LATENT_PARAMETER_NAMES], dtype=float)
    evaluations = 0
    for start in candidate_starts:
        initial = np.clip(
            np.array([start[name] for name in names], dtype=float),
            lower + 1e-12,
            upper - 1e-12,
        )
        result = minimize(
            wrapped,
            initial,
            method="L-BFGS-B",
            bounds=list(zip(lower, upper)),
            options={"ftol": 1e-15, "gtol": 1e-12, "maxiter": 2000, "maxfun": 20000},
        )
        evaluations += int(result.nfev)
        if result.fun < best_value:
            best_value = float(result.fun)
            best_full = packed(np.asarray(result.x, dtype=float))
    return best_value, dict(zip(LATENT_PARAMETER_NAMES, (float(v) for v in best_full))), evaluations


def profile_parameter(
    objective: Callable[[np.ndarray], float],
    mle: Mapping[str, float],
    target: str,
    bounds: Mapping[str, tuple[float, float]],
    observation_count: int,
    point_count: int = 5,
    threshold: float = PROFILE_THRESHOLD_95,
    refine: bool = True,
    relative_tolerance: float = 1e-6,
    max_iterations: int = 80,
    mle_objective: float | None = None,
) -> dict:
    """Profile likelihood for one parameter, with optional root refinement."""

    if target not in LATENT_PARAMETER_NAMES:
        raise ValueError(f"Unknown target parameter {target!r}.")
    lower, upper = bounds[target]
    estimate = float(mle[target])
    if mle_objective is None:
        mle_objective = objective(np.array([mle[name] for name in LATENT_PARAMETER_NAMES], dtype=float))

    cache: dict[float, dict] = {}
    reference_minimum: list[float | None] = [None]

    def evaluate(value: float) -> dict:
        key = round(value, 12)
        if key in cache:
            return cache[key]
        if abs(value - estimate) <= 1e-12 * max(1.0, abs(value)):
            sse = float(mle_objective)
            full = dict(mle)
            evaluations = 0
        else:
            theta = dict(mle)
            theta[target] = float(value)
            sse, full, evaluations = _optimize_free(objective, theta, target, bounds)
        nll = gaussian_profile_nll(sse, observation_count)
        floor = reference_minimum[0]
        delta = None
        if nll is not None and floor is not None:
            delta = max(0.0, nll - floor)
        record = {
            "value": float(value),
            "sumSquaredError": float(sse) if math.isfinite(sse) else None,
            "negativeLogLikelihood": nll,
            "deltaNegativeLogLikelihood": delta,
            "parameters": full,
            "evaluations": evaluations,
            "converged": bool(math.isfinite(sse) and nll is not None),
        }
        cache[key] = record
        return record

    grid = profile_grid(lower, upper, estimate, point_count)
    points = [evaluate(value) for value in grid]

    usable = [point for point in points if point["negativeLogLikelihood"] is not None]
    minimum = min((point["negativeLogLikelihood"] for point in usable), default=None)
    reference_minimum[0] = minimum
    for point in points:
        if point["negativeLogLikelihood"] is None or minimum is None:
            point["deltaNegativeLogLikelihood"] = None
        else:
            point["deltaNegativeLogLikelihood"] = max(
                0.0, point["negativeLogLikelihood"] - minimum
            )

    failures = sum(
        1
        for point in points
        if point["deltaNegativeLogLikelihood"] is None or not point["converged"]
    )
    assessed = failures == 0 and len(points) >= 3
    left_open = assessed and points[0]["deltaNegativeLogLikelihood"] <= threshold
    right_open = assessed and points[-1]["deltaNegativeLogLikelihood"] <= threshold
    if not assessed:
        status = "NOT_ASSESSED"
        reason = "profile_refit_nonconvergence_or_invalid_objective"
    elif left_open and right_open:
        status = "NOT_IDENTIFIABLE"
        reason = "profile_support_spans_parameter_bounds"
    elif left_open:
        status = "lower-unidentified"
        reason = "profile_open_at_lower_bound"
    elif right_open:
        status = "upper-unidentified"
        reason = "profile_open_at_upper_bound"
    else:
        status = "identified"
        reason = None

    def delta_at(value: float) -> float:
        point = evaluate(value)
        if point["deltaNegativeLogLikelihood"] is None:
            return float("nan")
        return float(point["deltaNegativeLogLikelihood"])

    def bracket(direction: str):
        ordered = points if direction == "lower" else list(reversed(points))
        for outer, inner in zip(ordered, ordered[1:]):
            outer_delta = outer["deltaNegativeLogLikelihood"]
            inner_delta = inner["deltaNegativeLogLikelihood"]
            if outer_delta is None or inner_delta is None:
                continue
            if outer_delta > threshold >= inner_delta:
                return outer["value"], inner["value"]
        return None

    def crossing_from_grid(direction: str) -> float | None:
        ordered = points if direction == "lower" else list(reversed(points))
        for outer, inner in zip(ordered, ordered[1:]):
            outer_delta = outer["deltaNegativeLogLikelihood"]
            inner_delta = inner["deltaNegativeLogLikelihood"]
            if outer_delta is None or inner_delta is None:
                continue
            if outer_delta > threshold >= inner_delta:
                span = outer_delta - inner_delta
                fraction = (threshold - inner_delta) / span if span else 0.0
                return inner["value"] + (outer["value"] - inner["value"]) * fraction
        return None

    def refine_side(direction: str) -> dict | None:
        limits = bracket(direction)
        if limits is None:
            return None
        outer, inner = limits

        def gap(value: float) -> float:
            delta = delta_at(value)
            return delta - threshold if math.isfinite(delta) else float("nan")

        low, high = (inner, outer) if inner < outer else (outer, inner)
        try:
            root = brentq(
                gap,
                low,
                high,
                xtol=relative_tolerance * max(1.0, abs(inner)),
                rtol=1e-12,
                maxiter=max_iterations,
            )
            method = "brentq_bisection_interpolation"
            converged = True
        except (ValueError, RuntimeError):
            root = crossing_from_grid(direction)
            method = "linear_interpolation_fallback"
            converged = root is not None
        return {
            "direction": direction,
            "bracket": [inner, outer],
            "value": root,
            "method": method,
            "converged": bool(converged),
        }

    lower_crossing = None if left_open or not assessed else crossing_from_grid("lower")
    upper_crossing = None if right_open or not assessed else crossing_from_grid("upper")
    refinements = {}
    if refine and assessed:
        if lower_crossing is not None:
            refinement = refine_side("lower")
            if refinement and refinement["converged"]:
                lower_crossing = refinement["value"]
            refinements["lower"] = refinement
        if upper_crossing is not None:
            refinement = refine_side("upper")
            if refinement and refinement["converged"]:
                upper_crossing = refinement["value"]
            refinements["upper"] = refinement

    grid_only = {
        "lower": None if left_open or not assessed else crossing_from_grid("lower"),
        "upper": None if right_open or not assessed else crossing_from_grid("upper"),
    }

    return {
        "parameter": target,
        "status": "ASSESSED" if assessed else "NOT_ASSESSED",
        "method": "profile_likelihood_gaussian_ssr_sigma_profiled",
        "profilePointCount": len(points),
        "convergedPointCount": len(points) - failures,
        "nonConvergedPointCount": failures,
        "profileMinimumNegativeLogLikelihood": minimum,
        "likelihoodRatioThreshold95": threshold,
        "profileCompatibleRange95": {"lower": lower_crossing, "upper": upper_crossing},
        # A profile that is still below the threshold at a parameter bound is
        # *open* on that side: the support interval extends to the bound rather
        # than stopping at it. Reporting the flags keeps a one-sided interval
        # distinguishable from a failed computation.
        "openLower": bool(left_open),
        "openUpper": bool(right_open),
        "gridOnlyRange95": grid_only,
        "rootRefinement": {
            "enabled": bool(refine),
            "method": "brentq_on_delta_nll",
            "relativeTolerance": relative_tolerance,
            "sides": refinements,
        },
        "identifiability": {
            "status": status,
            "trend": reason,
            "criterion": (
                "95% profile-likelihood support under a homoscedastic Gaussian residual "
                "model with the residual scale profiled analytically; all other "
                "parameters are reoptimized at every profile point"
            ),
        },
        "evaluationCount": sum(point["evaluations"] for point in cache.values()),
        "points": [
            {
                "value": point["value"],
                "sumSquaredError": point["sumSquaredError"],
                "negativeLogLikelihood": point["negativeLogLikelihood"],
                "deltaNegativeLogLikelihood": point["deltaNegativeLogLikelihood"],
                "converged": point["converged"],
            }
            for point in points
        ],
    }


def profile_latent_model(
    times_hours: Sequence[float],
    observed_od: Sequence[float],
    parameters: GrowthModelParameters,
    fit: Mapping[str, object],
    bounds: Mapping[str, tuple[float, float]] | None = None,
    point_count: int = 5,
    refine: bool = True,
    threshold: float = PROFILE_THRESHOLD_95,
) -> dict:
    """Profile both latent parameters around an existing fit."""

    bound_map = {
        name: tuple(bounds[name]) if bounds else DEFAULT_LATENT_BOUNDS[name]
        for name in LATENT_PARAMETER_NAMES
    }
    times = np.asarray(times_hours, dtype=float)
    values = np.asarray(observed_od, dtype=float)
    carrying = parameters.carrying_capacity_log10
    mle = {name: float(fit["parameters"][name]) for name in LATENT_PARAMETER_NAMES}

    if profile_od_layer is _PROFILE_OD_LAYER and values.size and np.all(np.isfinite(values)) and not np.any(values < 0.0):
        y_mean = float(values.mean())
        y_centered = values - y_mean

        def objective(vector: np.ndarray) -> float:
            fractions = latent_fractions_at(times, vector[0], vector[1], carrying)
            return _profile_od_layer_prepared(fractions, values, y_mean, y_centered).sum_squared_error
    else:
        def objective(vector: np.ndarray) -> float:
            fractions = latent_fractions_at(times, vector[0], vector[1], carrying)
            return profile_od_layer(fractions, values).sum_squared_error

    profiles = {
        target: profile_parameter(
            objective,
            mle,
            target,
            bound_map,
            observation_count=int(values.size),
            point_count=point_count,
            refine=refine,
            threshold=threshold,
            mle_objective=float(fit["sumSquaredError"]),
        )
        for target in LATENT_PARAMETER_NAMES
    }
    status = (
        "ASSESSED"
        if all(profile["status"] == "ASSESSED" for profile in profiles.values())
        else "NOT_ASSESSED"
    )
    return {
        "status": status,
        "method": "profile_likelihood_gaussian_ssr_sigma_profiled",
        "pointCount": point_count,
        "likelihoodRatioThreshold95": threshold,
        "rootRefinementEnabled": bool(refine),
        "parameters": profiles,
    }
