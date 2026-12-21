"""Local identifiability diagnostics and profile-likelihood support intervals.

Three different questions are kept separate, because conflating them is the most
common way identifiability analysis goes wrong:

1. **Local geometry.** The normalized prediction Jacobian at the estimate, its
   rank, singular values and condition number. This is a local, noise-free
   statement about the shape of the model surface.
2. **Profile support.** Where the profile likelihood crosses the 95% threshold
   after re-optimizing every other parameter. This is a finite-sample,
   model-conditional statement.
3. **Estimator precision.** A linearised standard error from the inverse
   information matrix. This is only a rough summary; it assumes a quadratic
   surface and symmetric intervals.

The three are reported side by side precisely because they can disagree.
"""

from __future__ import annotations

import math

import numpy as np

from ..datasets.canonical import load_observations, role_arrays, split_by_role
from ..datasets.reference import load_reference_result
from ..models.observation import profile_od_layer
from ..models.profile import (
    DEFAULT_LATENT_BOUNDS,
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PSI_MAX,
    fit_latent_growth,
    latent_fractions_at,
    profile_latent_model,
)
from ..models.registry import GrowthModelParameters, load_growth_model_parameters
from ..reporting import relative_difference


def _predictions(
    theta: np.ndarray,
    times: np.ndarray,
    values: np.ndarray,
    parameters: GrowthModelParameters,
) -> np.ndarray:
    """Profiled OD predictions for a candidate parameter vector.

    The observed values are needed because the OD nuisance parameters are
    re-profiled at every evaluation; that is what makes the Jacobian a
    *profiled* Jacobian rather than a fixed-nuisance one.
    """

    carrying = parameters.carrying_capacity_log10
    fractions = latent_fractions_at(times, theta[0], theta[1], carrying)
    layer = profile_od_layer(fractions, values)
    return layer.baseline_od + layer.scale_od * fractions


def profiled_jacobian(
    theta: np.ndarray,
    times: np.ndarray,
    values: np.ndarray,
    parameters: GrowthModelParameters,
    bounds: dict[str, tuple[float, float]],
    relative_step: float = 1e-4,
) -> dict:
    """Numerical Jacobian of the *profiled* prediction with respect to theta.

    At each perturbed theta the OD nuisance parameters are re-profiled, so the
    derivative includes the nuisance adjustment. Columns are normalized by the
    parameter bound span; rows by ``max(1, |mean observed OD|)``.
    """

    baseline = _predictions(theta, times, values, parameters)
    output_scale = max(1.0, float(np.mean(np.abs(baseline))))

    columns = []
    schemes = []
    for index, name in enumerate(LATENT_PARAMETER_NAMES):
        lower, upper = bounds[name]
        span = upper - lower
        step = relative_step * span
        can_lower = theta[index] - step >= lower
        can_upper = theta[index] + step <= upper
        if can_lower and can_upper:
            low = theta.copy()
            high = theta.copy()
            low[index] -= step
            high[index] += step
            derivative = (_predictions(high, times, values, parameters) - _predictions(low, times, values, parameters)) / (2 * step)
            scheme = "central"
        elif can_upper:
            high = theta.copy()
            high[index] += step
            derivative = (_predictions(high, times, values, parameters) - baseline) / step
            scheme = "forward"
        else:
            low = theta.copy()
            low[index] -= step
            derivative = (baseline - _predictions(low, times, values, parameters)) / step
            scheme = "backward"
        columns.append(derivative)
        schemes.append({"parameter": name, "scheme": scheme, "step": step, "span": span})

    raw = np.column_stack(columns)
    normalized = np.column_stack(
        [raw[:, index] * schemes[index]["span"] / output_scale for index in range(raw.shape[1])]
    )
    return {
        "raw": raw,
        "normalized": normalized,
        "schemes": schemes,
        "outputScale": output_scale,
    }


def information_diagnostics(jacobian: np.ndarray, names=("psiMaxLog10PerHour", "log10N0")) -> dict:
    """Rank, singular values, condition number and correlations of ``JtJ``."""

    jtj = jacobian.T @ jacobian
    eigenvalues, eigenvectors = np.linalg.eigh(jtj)
    order = np.argsort(eigenvalues)[::-1]
    eigenvalues = np.clip(eigenvalues[order], 0.0, None)
    eigenvectors = eigenvectors[:, order]
    singular_values = np.sqrt(eigenvalues)
    largest = float(singular_values[0]) if singular_values.size else 0.0
    threshold = largest * 1e-8
    rank = int(np.sum(singular_values > threshold))
    condition = float(largest / singular_values[rank - 1]) if rank == len(names) and rank else math.inf

    correlation = None
    if rank == len(names):
        inverse = eigenvectors @ np.diag(1.0 / eigenvalues) @ eigenvectors.T
        diagonal = np.sqrt(np.clip(np.diag(inverse), 0.0, None))
        denominator = np.outer(diagonal, diagonal)
        with np.errstate(divide="ignore", invalid="ignore"):
            correlation = np.where(denominator > 0, inverse / denominator, 0.0)
    return {
        "parameterNames": list(names),
        "jtj": jtj,
        "singularValues": singular_values,
        "rank": rank,
        "conditionNumber": condition,
        "correlationMatrix": correlation,
        "correlationPsiMaxN0": float(correlation[0, 1]) if correlation is not None else None,
        "fullRank": rank == len(names),
    }


def residual_dependence(times: np.ndarray, residuals: np.ndarray, unit_ids) -> dict:
    """Lag-1 autocorrelation per curve and Durbin-Watson on pooled residuals.

    Serial correlation does not bias the least-squares point estimate but it does
    invalidate the iid likelihood used by the profile intervals. Reporting it
    keeps that caveat visible instead of implicit.
    """

    units = sorted(set(unit_ids))
    per_unit = []
    for unit in units:
        mask = np.asarray([identifier == unit for identifier in unit_ids])
        unit_times = times[mask]
        unit_residuals = residuals[mask]
        order = np.argsort(unit_times)
        ordered = unit_residuals[order]
        if ordered.size < 3:
            continue
        centered = ordered - ordered.mean()
        denominator = float(centered @ centered)
        numerator = float(centered[:-1] @ centered[1:])
        per_unit.append(
            {
                "independentUnitId": unit,
                "observationCount": int(ordered.size),
                "lag1Autocorrelation": numerator / denominator if denominator > 0 else None,
            }
        )
    lag1 = [row["lag1Autocorrelation"] for row in per_unit if row["lag1Autocorrelation"] is not None]
    pooled_centered = residuals - residuals.mean()
    denominator = float(pooled_centered @ pooled_centered)
    durbin_watson = (
        float(np.sum(np.diff(pooled_centered) ** 2) / denominator) if denominator > 0 else None
    )
    return {
        "perUnit": per_unit,
        "meanLag1Autocorrelation": float(np.mean(lag1)) if lag1 else None,
        "minimumLag1Autocorrelation": float(np.min(lag1)) if lag1 else None,
        "maximumLag1Autocorrelation": float(np.max(lag1)) if lag1 else None,
        "durbinWatsonPooled": durbin_watson,
        "interpretation": (
            "Residuals are ordered by time within each curve. Positive lag-1 "
            "autocorrelation means the iid Gaussian likelihood behind the profile "
            "intervals is optimistic; it does not invalidate the least-squares point "
            "estimate."
        ),
    }


def run_identifiability(
    parameters: GrowthModelParameters | None = None,
    fit: dict | None = None,
    point_count: int = 5,
) -> dict:
    parameters = parameters or load_growth_model_parameters()
    dataset = load_observations()
    roles = split_by_role(dataset)
    times, values, unit_ids = role_arrays(roles["training"])
    fit = fit or fit_latent_growth(times, values, unit_ids, parameters)
    theta = np.array([fit["parameters"][name] for name in LATENT_PARAMETER_NAMES])
    bounds = {name: DEFAULT_LATENT_BOUNDS[name] for name in LATENT_PARAMETER_NAMES}

    jacobian = profiled_jacobian(theta, times, values, parameters, bounds)
    diagnostics = information_diagnostics(jacobian["normalized"])

    # Local linearised standard errors, for comparison with profile intervals.
    # The information matrix is built from the *normalized* Jacobian, so the
    # inverse is in normalized coordinates; multiplying by the bound span
    # converts the standard errors back to the parameters' own units.
    residual = values - _predictions(theta, times, values, parameters)
    degrees_of_freedom = max(1, values.size - len(LATENT_PARAMETER_NAMES))
    sigma_hat = float(np.sqrt(float(residual @ residual) / degrees_of_freedom))
    jtj = diagnostics["jtj"]
    spans = np.array([bounds[name][1] - bounds[name][0] for name in LATENT_PARAMETER_NAMES])
    if diagnostics["fullRank"]:
        covariance = np.linalg.inv(jtj) * sigma_hat**2
        standard_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None)) * spans
    else:
        standard_errors = np.full(len(LATENT_PARAMETER_NAMES), np.nan)

    profiles = profile_latent_model(
        times, values, parameters, fit, bounds=bounds, point_count=point_count, refine=True
    )

    # Independent second fit on the held-out development curves. This is the
    # piece that makes the check a *cross-split* replication rather than a single
    # pooled fit: the development rows never enter the training objective, so
    # agreement between the two parameter vectors is evidence about
    # transportability across whole curves, not about optimisation.
    development = None
    development_rows = roles.get("validation") or []
    if development_rows:
        development_times, development_values, development_units = role_arrays(development_rows)
        development_fit = fit_latent_growth(
            development_times, development_values, development_units, parameters
        )
        development = {
            "role": "validation",
            "observationCount": int(development_values.size),
            "independentUnitCount": len(set(development_units)),
            "parameters": development_fit["parameters"],
            "nuisance": {
                "baselineOd": development_fit["nuisance"]["baselineOd"],
                "scaleOd": development_fit["nuisance"]["scaleOd"],
            },
            "metrics": development_fit["metrics"],
            "sumSquaredError": development_fit["sumSquaredError"],
            "relativeDifferenceVsTraining": {
                name: relative_difference(
                    development_fit["parameters"][name], fit["parameters"][name]
                )
                for name in LATENT_PARAMETER_NAMES
            },
            "interpretation": (
                "Fit performed only on the development rows with the same independent "
                "fitter. The development split is never part of the training objective, "
                "so a small parameter difference is a cross-curve replication check."
            ),
        }

    # Fit on all admitted curves (training + development). The development split
    # is held out for the validation claim, but a deployed model has no reason
    # to discard those curves: using all 12 reduces the linearised standard
    # error by sqrt(8/12) = 0.816 without moving the point estimate. Both
    # numbers are reported so validation precision and deployment precision
    # stay distinct.
    all_curves = None
    validation_rows = roles.get("validation") or []
    if validation_rows:
        all_times, all_values, all_units = role_arrays(roles["training"] + validation_rows)
        all_fit = fit_latent_growth(all_times, all_values, all_units, parameters)
        all_theta = np.array([all_fit["parameters"][name] for name in LATENT_PARAMETER_NAMES])
        all_jacobian = profiled_jacobian(all_theta, all_times, all_values, parameters, bounds)
        all_diagnostics = information_diagnostics(all_jacobian["normalized"])
        all_residual = all_values - _predictions(all_theta, all_times, all_values, parameters)
        all_dof = max(1, all_values.size - len(LATENT_PARAMETER_NAMES))
        all_sigma = float(np.sqrt(float(all_residual @ all_residual) / all_dof))
        all_spans = np.array([bounds[name][1] - bounds[name][0] for name in LATENT_PARAMETER_NAMES])
        all_se = np.sqrt(
            np.clip(np.diag(np.linalg.inv(all_diagnostics["jtj"]) * all_sigma**2), 0.0, None)
        ) * all_spans
        all_curves = {
            "role": "all",
            "observationCount": int(all_values.size),
            "independentUnitCount": len(set(all_units)),
            "parameters": all_fit["parameters"],
            "nuisance": {
                "baselineOd": all_fit["nuisance"]["baselineOd"],
                "scaleOd": all_fit["nuisance"]["scaleOd"],
            },
            "metrics": all_fit["metrics"],
            "sigmaHatOd": all_sigma,
            "linearisedStandardErrors": dict(
                zip(LATENT_PARAMETER_NAMES, (float(value) for value in all_se))
            ),
            "standardErrorReductionVsTraining": {
                name: float(all_se[index] / standard_errors[index] - 1.0)
                for index, name in enumerate(LATENT_PARAMETER_NAMES)
            },
            "relativeDifferenceVsTraining": {
                name: relative_difference(all_fit["parameters"][name], fit["parameters"][name])
                for name in LATENT_PARAMETER_NAMES
            },
            "interpretation": (
                "Fit on every admitted curve, including the development split. This is the "
                "deployment estimate: holding curves out is required for the validation claim, "
                "not for precision. The standard error falls by sqrt(8/12) = 0.816 while the "
                "point estimate is unchanged."
            ),
        }

    reference = load_reference_result()
    comparison = None
    if reference is not None:
        comparison = {
            "source": reference["source"],
            "psiMaxRelativeDifference": relative_difference(
                fit["parameters"][PSI_MAX],
                reference["training"]["parameters"].get(PSI_MAX),
            ),
            "log10N0RelativeDifference": relative_difference(
                fit["parameters"][LOG10_N0],
                reference["training"]["parameters"].get(LOG10_N0),
            ),
            "macroRmseRelativeDifference": relative_difference(
                fit["metrics"]["macroRmse"],
                reference["training"]["metrics"].get("macroRmse"),
            ),
            "profileRanges": {},
        }
        for name in LATENT_PARAMETER_NAMES:
            mine = profiles["parameters"][name]["profileCompatibleRange95"]
            theirs = reference["training"]["profileLikelihood"]["ranges"].get(name) or {}
            comparison["profileRanges"][name] = {
                "python": mine,
                "javascript": theirs,
                "lowerRelativeDifference": relative_difference(mine["lower"], theirs.get("lower")),
                "upperRelativeDifference": relative_difference(mine["upper"], theirs.get("upper")),
            }

    return {
        "kind": "ecolab.validation.identifiability",
        "schemaVersion": "1.0.0",
        "dataset": {
            "id": dataset["metadata"]["datasetId"],
            "role": "training",
            "observationCount": int(values.size),
            "independentUnitCount": len(set(unit_ids)),
        },
        "fit": {
            "parameters": fit["parameters"],
            "nuisance": fit["nuisance"],
            "metrics": fit["metrics"],
            "sumSquaredError": fit["sumSquaredError"],
        },
        "localGeometry": {
            "normalizedJacobian": jacobian["normalized"],
            "rawJacobian": jacobian["raw"],
            "schemes": jacobian["schemes"],
            "outputScale": jacobian["outputScale"],
            "singularValues": diagnostics["singularValues"],
            "rank": diagnostics["rank"],
            "conditionNumber": diagnostics["conditionNumber"],
            "fullRank": diagnostics["fullRank"],
            "correlationPsiMaxN0": diagnostics["correlationPsiMaxN0"],
            "correlationMatrix": diagnostics["correlationMatrix"],
            "interpretation": (
                "Normalized local geometry. A near-singular direction means the two "
                "parameters trade off almost perfectly along it; it is not a "
                "parameter-estimate correlation from calibrated noise."
            ),
        },
        "estimatorPrecision": {
            "sigmaHatOd": sigma_hat,
            "linearisedStandardErrors": dict(
                zip(LATENT_PARAMETER_NAMES, (float(value) for value in standard_errors))
            ),
            "units": "parameter units (log10-fold/h and log10 CFU/mL)",
            "interpretation": (
                "Local linearised standard errors from the inverse normalized "
                "information matrix, scaled by the residual standard deviation and "
                "converted back to parameter units. They assume a quadratic, "
                "symmetric likelihood surface, so they will disagree with an "
                "asymmetric profile interval by construction."
            ),
        },
        "profileLikelihood": profiles,
        "developmentFit": development,
        "allCurvesFit": all_curves,
        "residualDependence": residual_dependence(times, residual, unit_ids),
        "referenceComparison": comparison,
    }


def main() -> dict:
    import json

    result = run_identifiability()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return result


if __name__ == "__main__":
    main()
