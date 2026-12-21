"""Experimental design: which sampling times actually inform the parameters?

The question is practical. If an experiment can only afford a dozen OD600
samples, when should they be taken so that the two latent parameters are best
determined?

Method
------
For a candidate design ``D`` (a set of sampling times) the OD prediction
Jacobian is partitioned into biological columns ``J_theta`` (psiMax, log10 N0)
and nuisance columns ``J_eta`` (baselineOd, scaleOd). Profiling the nuisance
parameters out gives the Schur complement

    I_prof(D) = J_theta^T J_theta - J_theta^T J_eta (J_eta^T J_eta)^-1 J_eta^T J_theta

and ``I_prof / sigma^2`` is the profiled Fisher information. Designs are
compared with the D-criterion ``det I_prof`` and reported as D-efficiencies
relative to the full 44-point grid.

Two honest limitations:

* The information matrix is evaluated at one parameter vector, so the result is
  a *local* design statement. Nonlinearity means a design that is optimal at
  the current estimate is not guaranteed to be optimal far from it.
* The nuisance parameters are assumed known in form but unknown in value, which
  is exactly the situation the analysis faces. If the OD layer were
  misspecified, the ranking could change.
"""

from __future__ import annotations

import math

import numpy as np

from ..datasets.canonical import load_observations, role_arrays, split_by_role
from ..models.profile import (
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PSI_MAX,
    fit_latent_growth,
)
from ..models.regoes_logistic import LN10
from ..models.registry import GrowthModelParameters, load_growth_model_parameters

NOMINAL_SIGMA_OD = 0.004


def latent_fraction_derivatives(
    times: np.ndarray,
    psi_max_log10_per_h: float,
    initial_log10_population: float,
    carrying_capacity_log10: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(f, df/dpsi, df/dlog10N0)`` in closed form.

    With ``f0 = 10^(n0-K)``, ``E = exp(r t)``, ``D = 1 + f0 (E - 1)`` and
    ``r = ln(10) psi``:

        f        = f0 E / D
        df/df0   = E / D^2
        df/dr    = f0 t E / D^2
        df/dpsi  = ln(10) f0 t E / D^2
        df/dn0   = ln(10) f0^2 E / D^2
    """

    times = np.asarray(times, dtype=float)
    fraction0 = 10.0 ** (initial_log10_population - carrying_capacity_log10)
    rate = LN10 * psi_max_log10_per_h
    exponent = np.exp(rate * times)
    denominator = 1.0 + fraction0 * np.expm1(rate * times)
    fraction = np.minimum(1.0, fraction0 * exponent / denominator)
    # d f / d f0 = E / D^2. For the rate derivative, d f / d E = f0 (1 - f0) / D^2,
    # which is where the (1 - f0) factor comes from; dropping it is a ~1e-4
    # relative error whenever the initial fraction is small.
    df_df0 = exponent / denominator**2
    df_dpsi = LN10 * times * fraction0 * (1.0 - fraction0) * df_df0
    df_dn0 = LN10 * fraction0 * df_df0
    return fraction, df_dpsi, df_dn0


def design_information(
    times: np.ndarray,
    theta: tuple[float, float],
    parameters: GrowthModelParameters,
    scale_od: float,
    sigma_od: float = NOMINAL_SIGMA_OD,
    replicate_count: int = 1,
) -> dict:
    """Profiled Fisher information for ``(psiMax, log10 N0)`` on one design.

    ``replicate_count`` multiplies the information to account for independent
    replicate curves at the same sampling times. Efficiency ratios are invariant
    to it; only the reported standard errors depend on it.
    """

    fraction, df_dpsi, df_dn0 = latent_fraction_derivatives(
        times, theta[0], theta[1], parameters.carrying_capacity_log10
    )
    j_theta = scale_od * np.column_stack([df_dpsi, df_dn0])
    j_eta = np.column_stack([np.ones_like(fraction), fraction])

    theta_information = j_theta.T @ j_theta
    cross = j_theta.T @ j_eta
    eta_information = j_eta.T @ j_eta
    try:
        nuisance_inverse = np.linalg.inv(eta_information)
    except np.linalg.LinAlgError:
        nuisance_inverse = np.linalg.pinv(eta_information)
    profiled = theta_information - cross @ nuisance_inverse @ cross.T
    profiled = profiled * float(replicate_count) / sigma_od**2

    sign, logdet = np.linalg.slogdet(profiled)
    feasible = bool(sign > 0)
    if feasible:
        covariance = np.linalg.inv(profiled)
        standard_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
        diagonal = np.sqrt(np.clip(np.diag(covariance), 0.0, None))
        correlation = covariance[0, 1] / (diagonal[0] * diagonal[1])
    else:
        standard_errors = np.array([math.nan, math.nan])
        correlation = math.nan
        logdet = -math.inf

    return {
        "observationCount": int(times.size),
        "replicateCount": int(replicate_count),
        "profiledInformation": profiled.tolist(),
        "logDeterminant": float(logdet),
        "feasible": feasible,
        "standardErrors": dict(
            zip(LATENT_PARAMETER_NAMES, (float(value) for value in standard_errors))
        ),
        "correlationPsiMaxN0": float(correlation),
        "unprofiledLogDeterminant": float(
            np.linalg.slogdet(theta_information / sigma_od**2)[1]
        ),
    }


def _indices_to_times(pool: np.ndarray, indices) -> np.ndarray:
    return np.asarray([pool[index] for index in sorted(indices)], dtype=float)


def greedy_d_optimal(
    pool: np.ndarray,
    count: int,
    theta: tuple[float, float],
    parameters: GrowthModelParameters,
    scale_od: float,
    sigma_od: float = NOMINAL_SIGMA_OD,
    initial_indices=None,
    max_sweeps: int = 60,
    replicate_count: int = 1,
) -> dict:
    """Fedorov-style exchange on the D-criterion, restricted to ``count`` points."""

    if count > pool.size:
        raise ValueError("count cannot exceed the candidate pool.")
    if initial_indices is None:
        stride = max(1, pool.size // count)
        selected = set(range(0, pool.size, stride))
        while len(selected) > count:
            selected.discard(max(selected))
        while len(selected) < count:
            selected.add(next(index for index in range(pool.size) if index not in selected))
    else:
        selected = set(initial_indices)

    def score(indices) -> float:
        return design_information(
            _indices_to_times(pool, indices),
            theta,
            parameters,
            scale_od,
            sigma_od,
            replicate_count=replicate_count,
        )["logDeterminant"]

    current = score(selected)
    history = []
    for sweep in range(max_sweeps):
        best_swap = None
        best_score = current
        for inside in sorted(selected):
            for outside in range(pool.size):
                if outside in selected:
                    continue
                candidate = set(selected)
                candidate.discard(inside)
                candidate.add(outside)
                candidate_score = score(candidate)
                if candidate_score > best_score + 1e-12:
                    best_score = candidate_score
                    best_swap = (inside, outside)
        if best_swap is None:
            history.append({"sweep": sweep, "improved": False, "logDeterminant": current})
            break
        selected.discard(best_swap[0])
        selected.add(best_swap[1])
        history.append(
            {
                "sweep": sweep,
                "improved": True,
                "swappedOutIndex": best_swap[0],
                "swappedInIndex": best_swap[1],
                "logDeterminant": best_score,
            }
        )
        current = best_score
    return {
        "indices": sorted(selected),
        "timesHours": [float(value) for value in _indices_to_times(pool, selected)],
        "logDeterminant": current,
        "sweeps": len(history),
        "history": history,
    }


def run_experimental_design(
    parameters: GrowthModelParameters | None = None,
    fit: dict | None = None,
    sigma_od: float = NOMINAL_SIGMA_OD,
    include_time_zero: bool = True,
    design_sizes: tuple[int, ...] = (8, 12, 16),
) -> dict:
    parameters = parameters or load_growth_model_parameters()
    dataset = load_observations()
    roles = split_by_role(dataset)
    times, values, unit_ids = role_arrays(roles["training"])
    fit = fit or fit_latent_growth(times, values, unit_ids, parameters)
    theta = (fit["parameters"][PSI_MAX], fit["parameters"][LOG10_N0])
    scale_od = float(fit["nuisance"]["scaleOd"])
    replicate_count = len(set(unit_ids))

    base_pool = np.round(np.arange(0.5, 22.0 + 1e-9, 0.5), 10)
    pool = np.concatenate([[0.0], base_pool]) if include_time_zero else base_pool
    pool_without_zero = base_pool

    reference = design_information(
        pool, theta, parameters, scale_od, sigma_od, replicate_count=replicate_count
    )
    uniform_indices = sorted(
        {int(round(value)) for value in np.linspace(0, pool.size - 1, 12)}
    )
    designs = {
        "full_grid_44": {
            "description": "Every 0.5 h from 0.5 to 22 h (the source design).",
            "timesHours": [float(value) for value in pool],
        },
        "uniform_12": {
            "description": "Twelve evenly spaced samples over the same window.",
            "timesHours": [float(value) for value in _indices_to_times(pool, uniform_indices)],
        },
        "early_12": {
            "description": "Twelve samples concentrated in the first 6 h.",
            "timesHours": [float(value) for value in pool if value <= 6.0][:12],
        },
        "late_12": {
            "description": "Twelve samples concentrated after 10 h.",
            "timesHours": [float(value) for value in pool if value >= 10.0][:12],
        },
    }

    greedy_results = {}
    for size in design_sizes:
        greedy_results[size] = greedy_d_optimal(
            pool,
            size,
            theta,
            parameters,
            scale_od,
            sigma_od,
            replicate_count=replicate_count,
        )

    evaluated = {}
    for name, design in designs.items():
        design_times = np.asarray(design["timesHours"], dtype=float)
        if design_times.size == 0:
            continue
        information = design_information(
            design_times,
            theta,
            parameters,
            scale_od,
            sigma_od,
            replicate_count=replicate_count,
        )
        efficiency = (
            math.exp((information["logDeterminant"] - reference["logDeterminant"]) / 2.0)
            if information["feasible"] and reference["feasible"]
            else None
        )
        evaluated[name] = {
            **design,
            "observationCount": int(design_times.size),
            "logDeterminant": information["logDeterminant"],
            "dEfficiencyVsFullGrid": efficiency,
            "standardErrors": information["standardErrors"],
            "correlationPsiMaxN0": information["correlationPsiMaxN0"],
        }

    for size, greedy in greedy_results.items():
        information = design_information(
            np.asarray(greedy["timesHours"], dtype=float),
            theta,
            parameters,
            scale_od,
            sigma_od,
            replicate_count=replicate_count,
        )
        evaluated[f"d_optimal_{size}"] = {
            "description": (
                f"Greedy D-optimal selection of {size} times from the candidate pool"
                + (" including t = 0." if include_time_zero else ".")
            ),
            "timesHours": greedy["timesHours"],
            "observationCount": size,
            "logDeterminant": greedy["logDeterminant"],
            "dEfficiencyVsFullGrid": (
                math.exp((greedy["logDeterminant"] - reference["logDeterminant"]) / 2.0)
                if reference["feasible"]
                else None
            ),
            "standardErrors": information["standardErrors"],
            "correlationPsiMaxN0": information["correlationPsiMaxN0"],
            "sweeps": greedy["sweeps"],
            "selectedTimeZero": 0.0 in greedy["timesHours"],
        }

    # Does allowing t = 0 change the answer? The source data starts at 0.5 h.
    greedy_no_zero = greedy_d_optimal(
        pool_without_zero,
        12,
        theta,
        parameters,
        scale_od,
        sigma_od,
        replicate_count=replicate_count,
    )
    information_no_zero = design_information(
        np.asarray(greedy_no_zero["timesHours"], dtype=float),
        theta,
        parameters,
        scale_od,
        sigma_od,
        replicate_count=replicate_count,
    )

    return {
        "kind": "ecolab.validation.experimental_design",
        "schemaVersion": "1.0.0",
        "evaluatedAt": {
            "parameterVector": {
                PSI_MAX: theta[0],
                LOG10_N0: theta[1],
            },
            "scaleOd": scale_od,
            "replicateCount": replicate_count,
            "assumedSigmaOd": sigma_od,
            "sourceOfParameters": "independent fit to the canonical training data",
            "localDesignCaveat": (
                "Information is evaluated at one parameter vector. D-optimality here "
                "is local to this estimate and is not a global guarantee."
            ),
        },
        "candidatePool": {
            "timeCount": int(pool.size),
            "minimumHours": float(pool.min()),
            "maximumHours": float(pool.max()),
            "stepHours": 0.5,
            "includesTimeZero": bool(include_time_zero),
        },
        "referenceDesign": {
            "name": "full_grid_44",
            "logDeterminant": reference["logDeterminant"],
            "standardErrors": reference["standardErrors"],
            "correlationPsiMaxN0": reference["correlationPsiMaxN0"],
        },
        "designs": evaluated,
        "timeZeroSensitivity": {
            "description": (
                "Greedy 12-point design restricted to the source window (0.5-22 h, no t=0)."
            ),
            "timesHours": greedy_no_zero["timesHours"],
            "logDeterminant": information_no_zero["logDeterminant"],
            "standardErrors": information_no_zero["standardErrors"],
            "dEfficiencyVsFullGrid": (
                math.exp((information_no_zero["logDeterminant"] - reference["logDeterminant"]) / 2.0)
                if reference["feasible"]
                else None
            ),
        },
        "interpretation": (
            "D-efficiency compares the determinant of the profiled information matrix "
            "with the full 44-point design; an efficiency of 0.9 means the reduced "
            "design carries about 90% of the information per parameter in the "
            "geometric-mean sense. Ratios are dimensionless and do not depend on the "
            "assumed noise level, which only scales the standard errors."
        ),
    }


def main() -> dict:
    import json

    result = run_experimental_design()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return result


if __name__ == "__main__":
    main()
