"""Empirical direct-OD600 growth curves (Logistic / Gompertz).

These are the project's *observation-scale* growth models, not CFU or
log-population Zwietering models:

    Logistic : OD(t) = b + A / (1 + exp(-r (t - ti)))
    Gompertz : OD(t) = b + A * exp(-exp(-r (t - ti)))

``b`` is the lower asymptote in OD units, ``A`` the amplitude, ``r`` an
empirical shape coefficient (1/h) and ``ti`` the inflection time (h). Maximum
OD slopes are ``A r / 4`` and ``A r / e`` respectively; ``r`` is **not** a
specific population growth rate and ``ti`` is **not** a physiological lag.

Analytic Jacobians are provided so that fitting and Fisher-information
computations do not depend on finite differences.
"""

from __future__ import annotations

import numpy as np

PARAMETER_NAMES = ("baselineOd", "amplitudeOd", "ratePerHour", "timingHours")
MODEL_IDS = ("logistic", "gompertz")


def _logistic_fraction(z: np.ndarray) -> np.ndarray:
    # Split sigmoid: no overflow at either tail.
    out = np.empty_like(z)
    positive = z >= 0
    out[positive] = 1.0 / (1.0 + np.exp(-z[positive]))
    exponent = np.exp(z[~positive])
    out[~positive] = exponent / (1.0 + exponent)
    return out


def curve(model: str, times_hours, parameters) -> np.ndarray:
    if model not in MODEL_IDS:
        raise ValueError(f"Unknown model {model!r}; expected one of {MODEL_IDS}.")
    b = parameters["baselineOd"]
    amplitude = parameters["amplitudeOd"]
    rate = parameters["ratePerHour"]
    timing = parameters["timingHours"]
    if amplitude <= 0 or rate <= 0:
        raise ValueError("amplitudeOd and ratePerHour must be positive.")
    t = np.asarray(times_hours, dtype=float)
    z = rate * (t - timing)
    if model == "logistic":
        return b + amplitude * _logistic_fraction(z)
    return b + amplitude * np.exp(-np.exp(-z))


def jacobian(model: str, times_hours, parameters) -> np.ndarray:
    """Analytic ``d OD / d theta`` with columns in :data:`PARAMETER_NAMES` order."""

    b = parameters["baselineOd"]
    amplitude = parameters["amplitudeOd"]
    rate = parameters["ratePerHour"]
    timing = parameters["timingHours"]
    t = np.asarray(times_hours, dtype=float)
    z = rate * (t - timing)
    columns = np.empty((t.size, len(PARAMETER_NAMES)), dtype=float)
    columns[:, 0] = 1.0
    if model == "logistic":
        fraction = _logistic_fraction(z)
        derivative_fraction = fraction * (1.0 - fraction)
        columns[:, 1] = fraction
        columns[:, 2] = amplitude * derivative_fraction * (t - timing)
        columns[:, 3] = -amplitude * derivative_fraction * rate
    elif model == "gompertz":
        exponent = np.exp(-z)
        fraction = np.exp(-exponent)
        derivative_fraction = fraction * exponent
        columns[:, 1] = fraction
        columns[:, 2] = amplitude * derivative_fraction * (t - timing)
        columns[:, 3] = -amplitude * derivative_fraction * rate
    else:
        raise ValueError(f"Unknown model {model!r}.")
    return columns


def maximum_od_slope(model: str, parameters) -> float:
    amplitude = parameters["amplitudeOd"]
    rate = parameters["ratePerHour"]
    return amplitude * rate / (4.0 if model == "logistic" else np.e)


def mean_trajectory_mse(
    model: str, trajectories: list[tuple[np.ndarray, np.ndarray]], parameters
) -> float:
    """Equal-weight mean of per-trajectory MSE (the project's comparison objective).

    ``trajectories`` is a list of ``(times, values)`` pairs; every trajectory
    contributes one term regardless of how many observations it carries.
    """

    if not trajectories:
        raise ValueError("At least one trajectory is required.")
    total = 0.0
    for times, values in trajectories:
        residual = np.asarray(values, dtype=float) - curve(model, times, parameters)
        total += float(np.mean(residual * residual))
    return total / len(trajectories)


def fit_direct_od(
    model: str,
    trajectories: list[tuple[np.ndarray, np.ndarray]],
    bounds: dict[str, tuple[float, float]],
    starts: list[dict[str, float]] | None = None,
    max_evaluations: int = 4000,
) -> dict:
    """Bounded nonlinear least squares on the mean-trajectory-MSE objective.

    Uses ``scipy.optimize.least_squares`` (trust-region reflective) with several
    deterministic starts. This is deliberately *not* the project's
    differential-evolution-then-Nelder-Mead scheme: agreement between the two is
    evidence that the reported optimum is not an artefact of one optimizer.
    """

    from scipy.optimize import least_squares

    lower = np.array([bounds[name][0] for name in PARAMETER_NAMES], dtype=float)
    upper = np.array([bounds[name][1] for name in PARAMETER_NAMES], dtype=float)

    times_all = [np.asarray(t, dtype=float) for t, _ in trajectories]
    values_all = [np.asarray(v, dtype=float) for _, v in trajectories]
    weights = 1.0 / len(trajectories)

    def residual_vector(vector: np.ndarray) -> np.ndarray:
        parameters = dict(zip(PARAMETER_NAMES, vector))
        pieces = []
        for times, values in zip(times_all, values_all):
            residual = values - curve(model, times, parameters)
            # sqrt(1/(n * U)) turns the mean-trajectory MSE into a sum of squares
            pieces.append(residual * np.sqrt(weights / values.size))
        return np.concatenate(pieces)

    if starts is None:
        midpoint = (lower + upper) / 2.0
        starts = [
            dict(zip(PARAMETER_NAMES, midpoint)),
            dict(zip(PARAMETER_NAMES, lower + 0.25 * (upper - lower))),
            dict(zip(PARAMETER_NAMES, lower + 0.75 * (upper - lower))),
        ]

    best = None
    for start in starts:
        start_vector = np.array([start[name] for name in PARAMETER_NAMES], dtype=float)
        start_vector = np.clip(start_vector, lower + 1e-12, upper - 1e-12)
        solution = least_squares(
            residual_vector,
            start_vector,
            bounds=(lower, upper),
            method="trf",
            xtol=1e-14,
            ftol=1e-14,
            gtol=1e-14,
            max_nfev=max_evaluations,
        )
        parameters = dict(zip(PARAMETER_NAMES, (float(v) for v in solution.x)))
        objective = mean_trajectory_mse(model, trajectories, parameters)
        candidate = {
            "model": model,
            "parameters": parameters,
            "objective": objective,
            "sumSquaredError": float(solution.fun @ solution.fun),
            "evaluations": int(solution.nfev),
            "status": int(solution.status),
            "converged": bool(solution.success),
            "optimality": float(solution.optimality),
        }
        if best is None or candidate["objective"] < best["objective"]:
            best = candidate
    return best
