"""OD600 observation layer with constrained nuisance-parameter profiling.

The project models the measurement as

    OD600 = baselineOd + scaleOd * (N / K)

where ``baselineOd`` and ``scaleOd`` are *observation-layer nuisance*
parameters, not a calibrated OD-to-CFU conversion. ``K`` is fixed by the model
snapshot and is not estimated from OD data.

For a fixed latent trajectory the two nuisance parameters enter linearly, so
they can be solved exactly instead of being handed to a numerical optimizer.
This module implements the constrained least-squares solution by active-set
enumeration (interior / baseline-at-zero / scale-at-zero) and keeps a separate
SciPy-based solver purely as a cross-check.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

MINIMUM_SCALE_OD = 1e-12


@dataclass(frozen=True)
class ProfiledObservationLayer:
    baseline_od: float
    scale_od: float
    sum_squared_error: float
    active_constraint: str
    observation_count: int
    root_mean_squared_error: float

    def as_dict(self) -> dict:
        return {
            "baselineOd": self.baseline_od,
            "scaleOd": self.scale_od,
            "sumSquaredErrors": self.sum_squared_error,
            "activeConstraint": self.active_constraint,
            "observationCount": self.observation_count,
            "rootMeanSquaredError": self.root_mean_squared_error,
            "equation": "OD600 = baselineOd + scaleOd * (N/K)",
        }


def latent_fraction(log10_population: np.ndarray | float, carrying_capacity_log10: float):
    """Return ``N/K`` clipped into ``[0, 1]``."""

    fraction = np.power(10.0, np.asarray(log10_population, dtype=float) - carrying_capacity_log10)
    if np.any(fraction < 0) or np.any(fraction > 1.0 + 1e-9):
        raise ValueError("Latent fraction outside [0, 1]; check the population scale.")
    return np.minimum(1.0, fraction)


def apply_od_layer(
    fraction: np.ndarray, baseline_od: float, scale_od: float
) -> np.ndarray:
    if baseline_od < 0:
        raise ValueError("baselineOd must be non-negative.")
    if scale_od <= 0:
        raise ValueError("scaleOd must be positive.")
    return baseline_od + scale_od * np.asarray(fraction, dtype=float)


def profile_od_layer(
    fractions: Sequence[float] | np.ndarray,
    observed_od: Sequence[float] | np.ndarray,
    minimum_scale_od: float = MINIMUM_SCALE_OD,
) -> ProfiledObservationLayer:
    """Exact constrained least squares for ``(baselineOd, scaleOd)``.

    Constraints: ``baselineOd >= 0`` and ``scaleOd > 0``. Three candidates cover
    the whole constrained solution set for a two-parameter linear model:

    1. interior unconstrained solution (if feasible),
    2. ``baselineOd = 0`` with the best positive slope,
    3. ``scaleOd -> 0`` with ``baselineOd = mean(y)`` (if the mean is >= 0).

    Ties are broken by ``(sse, baseline, scale, tag)``: the smaller baseline
    wins, then the smaller scale, then the tag in lexical order.
    """

    x = np.asarray(fractions, dtype=float)
    y = np.asarray(observed_od, dtype=float)
    if x.size == 0 or x.size != y.size:
        raise ValueError("fractions and observed_od must be non-empty and equal length.")
    if np.any(x < 0) or np.any(x > 1.0 + 1e-9):
        raise ValueError("fractions must lie in [0, 1].")
    if np.any(~np.isfinite(x)) or np.any(~np.isfinite(y)):
        raise ValueError("fractions and observed_od must be finite.")
    if np.any(y < 0.0):
        raise ValueError("observed_od must be non-negative.")

    mean_y = float(y.mean())
    return _profile_od_layer_core(x, y, mean_y, y - mean_y, minimum_scale_od)


def _profile_od_layer_prepared(
    fractions: Sequence[float] | np.ndarray,
    observed_od: np.ndarray,
    mean_y: float,
    centered_y: np.ndarray,
    minimum_scale_od: float = MINIMUM_SCALE_OD,
) -> ProfiledObservationLayer:
    """``profile_od_layer`` for a fixed, already-validated ``observed_od`` vector."""
    x = np.asarray(fractions, dtype=float)
    if x.size == 0 or x.size != observed_od.size:
        raise ValueError("fractions and observed_od must be non-empty and equal length.")
    if np.any(x < 0) or np.any(x > 1.0 + 1e-9):
        raise ValueError("fractions must lie in [0, 1].")
    if np.any(~np.isfinite(x)):
        raise ValueError("fractions and observed_od must be finite.")
    return _profile_od_layer_core(x, observed_od, mean_y, centered_y, minimum_scale_od)


def _profile_od_layer_core(
    x: np.ndarray,
    y: np.ndarray,
    mean_y: float,
    centered_y: np.ndarray,
    minimum_scale_od: float,
) -> ProfiledObservationLayer:
    count = x.size
    mean_x = float(x.mean())
    centered_x = float(((x - mean_x) ** 2).sum())
    centered_xy = float(((x - mean_x) * centered_y).sum())
    sum_xy = float((x * y).sum())
    sum_x2 = float((x * x).sum())

    candidates: list[tuple[float, float, str]] = []

    if centered_x > 0.0:
        scale = centered_xy / centered_x
        baseline = mean_y - scale * mean_x
        if baseline >= 0.0 and scale >= minimum_scale_od:
            candidates.append((baseline, scale, "none"))

    if sum_x2 > 0.0:
        scale_zero_baseline = max(minimum_scale_od, sum_xy / sum_x2)
        candidates.append((0.0, scale_zero_baseline, "baselineOd_lower_bound"))
    else:
        candidates.append((0.0, minimum_scale_od, "baselineOd_lower_bound"))

    candidates.append((max(0.0, mean_y - minimum_scale_od * mean_x), minimum_scale_od, "scaleOd_lower_limit"))

    def sse(baseline: float, scale: float) -> float:
        residual = y - (baseline + scale * x)
        return float(residual @ residual)

    scored = [(sse(b, s), b, s, tag) for b, s, tag in candidates]
    scored.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    best_sse, best_baseline, best_scale, best_tag = scored[0]

    return ProfiledObservationLayer(
        baseline_od=best_baseline,
        scale_od=best_scale,
        sum_squared_error=best_sse,
        active_constraint=best_tag,
        observation_count=count,
        root_mean_squared_error=float(np.sqrt(best_sse / count)),
    )


def profile_od_layer_scipy(
    fractions: Sequence[float] | np.ndarray,
    observed_od: Sequence[float] | np.ndarray,
) -> ProfiledObservationLayer:
    """Independent cross-check of :func:`profile_od_layer` using SciPy.

    ``scipy.optimize.lsq_linear`` solves the same bounded linear problem with a
    trust-region algorithm. The two solvers share no algebra, so agreement is
    meaningful evidence that the active-set enumeration is correct.
    """

    from scipy.optimize import lsq_linear

    x = np.asarray(fractions, dtype=float)
    y = np.asarray(observed_od, dtype=float)
    design = np.column_stack([np.ones_like(x), x])
    solution = lsq_linear(
        design,
        y,
        bounds=([0.0, 0.0], [np.inf, np.inf]),
        tol=1e-15,
        max_iter=500,
    )
    residual = y - design @ solution.x
    sse = float(residual @ residual)
    baseline, scale = float(solution.x[0]), float(solution.x[1])
    active = "none"
    if baseline <= 1e-12:
        active = "baselineOd_lower_bound"
    if scale <= 1e-12:
        active = "scaleOd_lower_limit"
    return ProfiledObservationLayer(
        baseline_od=baseline,
        scale_od=max(scale, MINIMUM_SCALE_OD),
        sum_squared_error=sse,
        active_constraint=active,
        observation_count=x.size,
        root_mean_squared_error=float(np.sqrt(sse / x.size)),
    )
