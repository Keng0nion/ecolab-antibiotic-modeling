"""Experimental design: derivatives, information consistency, D-optimality."""

from __future__ import annotations

import numpy as np
import pytest

from validation.datasets.canonical import load_observations, role_arrays, split_by_role
from validation.experimental_design.run import (
    NOMINAL_SIGMA_OD,
    design_information,
    greedy_d_optimal,
    latent_fraction_derivatives,
    run_experimental_design,
)
from validation.models.profile import LOG10_N0, PSI_MAX, fit_latent_growth, latent_fractions_at
from validation.models.registry import load_growth_model_parameters
from validation.tests._tol import CLOSED_FORM, CROSS_PLATFORM_SERIALIZATION, OPTIMIZER

PARAMETERS = load_growth_model_parameters()
THETA = (0.4231, 4.6197)
SCALE = 0.2463


def test_derivatives_match_finite_differences():
    """Analytic derivatives versus central differences.

    The step differs per parameter on purpose: a small step is needed for the
    growth-rate direction (curvature), a larger one for the density direction
    (cancellation once the latent fraction approaches 1 and the derivative
    falls below 1e-4).
    """

    times = np.arange(0.5, 22.5, 0.5)
    _fraction, df_dpsi, df_dn0 = latent_fraction_derivatives(
        times, THETA[0], THETA[1], PARAMETERS.carrying_capacity_log10
    )
    carrying = PARAMETERS.carrying_capacity_log10

    step_psi = 1e-6
    numeric_psi = (
        latent_fractions_at(times, THETA[0] + step_psi, THETA[1], carrying)
        - latent_fractions_at(times, THETA[0] - step_psi, THETA[1], carrying)
    ) / (2 * step_psi)

    step_n0 = 1e-4
    numeric_n0 = (
        latent_fractions_at(times, THETA[0], THETA[1] + step_n0, carrying)
        - latent_fractions_at(times, THETA[0], THETA[1] - step_n0, carrying)
    ) / (2 * step_n0)

    assert np.allclose(df_dpsi, numeric_psi, rtol=OPTIMIZER, atol=CLOSED_FORM)
    assert np.allclose(df_dn0, numeric_n0, rtol=OPTIMIZER, atol=CLOSED_FORM)


def test_more_observations_never_reduce_information():
    times = np.arange(0.5, 22.5, 0.5)
    subset = design_information(times[:12], THETA, PARAMETERS, SCALE)
    full = design_information(times, THETA, PARAMETERS, SCALE)
    assert full["logDeterminant"] > subset["logDeterminant"]


def test_replicate_count_scales_information_quadratically():
    times = np.arange(0.5, 22.5, 0.5)
    one = design_information(times, THETA, PARAMETERS, SCALE, sigma_od=1.0, replicate_count=1)
    eight = design_information(times, THETA, PARAMETERS, SCALE, sigma_od=1.0, replicate_count=8)
    assert eight["logDeterminant"] - one["logDeterminant"] == pytest.approx(
        2 * np.log(8), rel=CROSS_PLATFORM_SERIALIZATION
    )


def test_information_agrees_with_profiled_jacobian():
    """Analytic Schur complement must match the finite-difference profiled Jacobian."""

    from validation.identifiability.run import profiled_jacobian

    dataset = load_observations()
    roles = split_by_role(dataset)
    times, values, unit_ids = role_arrays(roles["training"])
    fit = fit_latent_growth(times, values, unit_ids, PARAMETERS)
    theta = np.array([fit["parameters"][PSI_MAX], fit["parameters"][LOG10_N0]])

    from validation.models.profile import DEFAULT_LATENT_BOUNDS

    numeric = profiled_jacobian(
        theta, times, values, PARAMETERS, DEFAULT_LATENT_BOUNDS, relative_step=1e-5
    )["raw"]
    numeric_information = numeric.T @ numeric

    unique_times = np.array(sorted(set(times.tolist())))
    analytic = design_information(
        unique_times,
        (theta[0], theta[1]),
        PARAMETERS,
        float(fit["nuisance"]["scaleOd"]),
        sigma_od=1.0,
        replicate_count=len(set(unit_ids)),
    )["profiledInformation"]

    # The finite-difference Jacobian uses a 1e-5 relative step; agreement to a
    # few percent is expected and is enough to catch a wrong derivative.
    assert analytic[0][0] == pytest.approx(numeric_information[0, 0], rel=0.05)
    assert analytic[1][1] == pytest.approx(numeric_information[1, 1], rel=0.05)


def test_greedy_design_beats_uniform_of_same_size():
    pool = np.round(np.arange(0.0, 22.0 + 1e-9, 0.5), 10)
    greedy = greedy_d_optimal(pool, 12, THETA, PARAMETERS, SCALE, NOMINAL_SIGMA_OD)
    uniform_indices = sorted({int(round(value)) for value in np.linspace(0, pool.size - 1, 12)})
    uniform_times = np.asarray([pool[index] for index in uniform_indices])
    uniform = design_information(uniform_times, THETA, PARAMETERS, SCALE)
    assert greedy["logDeterminant"] > uniform["logDeterminant"]
    assert len(greedy["timesHours"]) == 12


def test_design_report_structure():
    result = run_experimental_design()
    assert result["designs"]["full_grid_44"]["dEfficiencyVsFullGrid"] == pytest.approx(1.0)
    assert result["designs"]["d_optimal_12"]["dEfficiencyVsFullGrid"] > result["designs"][
        "uniform_12"
    ]["dEfficiencyVsFullGrid"]
    assert result["referenceDesign"]["standardErrors"][PSI_MAX] > 0
