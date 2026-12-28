"""Profile likelihood: threshold, grid construction, and interval behaviour."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import chi2

from validation.datasets.synthetic import generate_latent_od_dataset
from validation.models.observation import profile_od_layer
from validation.models.profile import (
    LATENT_PARAMETER_NAMES,
    PROFILE_THRESHOLD_95,
    fit_latent_growth,
    gaussian_profile_nll,
    latent_fractions_at,
    profile_grid,
    profile_latent_model,
)
from validation.models.registry import load_growth_model_parameters
from validation.tests._tol import CLOSED_FORM, CROSS_PLATFORM_SERIALIZATION

PARAMETERS = load_growth_model_parameters()


def test_threshold_matches_chi_square_quantile():
    assert PROFILE_THRESHOLD_95 == pytest.approx(0.5 * chi2.ppf(0.95, 1), rel=CLOSED_FORM)


def test_gaussian_nll_profiles_the_scale():
    n = 100
    sse = 0.4
    expected = 0.5 * n * np.log(sse / n)
    assert gaussian_profile_nll(sse, n) == pytest.approx(expected)
    assert gaussian_profile_nll(0.0, n) is None
    assert gaussian_profile_nll(float("nan"), n) is None


def test_profile_grid_contains_estimate_and_is_sorted_unique():
    grid = profile_grid(0.05, 0.8, 0.4231, 5)
    assert len(grid) == 5
    assert grid == sorted(grid)
    assert len(set(grid)) == 5
    assert grid[0] == pytest.approx(0.05)
    assert grid[-1] == pytest.approx(0.8)
    assert any(value == pytest.approx(0.4231) for value in grid)


def test_profile_grid_rejects_too_few_points():
    with pytest.raises(ValueError):
        profile_grid(0.0, 1.0, 0.5, 2)


@pytest.fixture(scope="module")
def synthetic_fit():
    dataset = generate_latent_od_dataset(
        PARAMETERS,
        psi_max_log10_per_h=0.42,
        initial_log10_population=4.8,
        baseline_od=0.08,
        scale_od=0.25,
        noise_sigma_od=0.003,
        seed=424242,
    )
    fit = fit_latent_growth(
        dataset.times_hours, dataset.observed_od, dataset.unit_ids, PARAMETERS
    )
    profiles = profile_latent_model(
        dataset.times_hours,
        dataset.observed_od,
        PARAMETERS,
        fit,
        point_count=5,
        refine=True,
    )
    return dataset, fit, profiles


def test_profile_intervals_contain_the_truth(synthetic_fit):
    dataset, _fit, profiles = synthetic_fit
    for name in LATENT_PARAMETER_NAMES:
        interval = profiles["parameters"][name]["profileCompatibleRange95"]
        truth = dataset.truth[name]
        assert interval["lower"] < truth < interval["upper"]


def test_refinement_widens_the_grid_only_interval(synthetic_fit):
    """Linear interpolation between grid points pulls endpoints inward."""

    _dataset, _fit, profiles = synthetic_fit
    for name in LATENT_PARAMETER_NAMES:
        refined = profiles["parameters"][name]["profileCompatibleRange95"]
        grid_only = profiles["parameters"][name]["gridOnlyRange95"]
        assert (refined["upper"] - refined["lower"]) > (grid_only["upper"] - grid_only["lower"])


def test_delta_increases_away_from_the_estimate(synthetic_fit):
    """The profile must be a minimum at the estimate and rise above threshold at both ends.

    Strict monotonicity is *not* asserted over the whole grid: at extreme
    parameter values the inner re-optimization can settle in a slightly
    different basin, so the profile is only guaranteed to be monotone close to
    the estimate.
    """

    _dataset, fit, profiles = synthetic_fit
    for name in LATENT_PARAMETER_NAMES:
        points = profiles["parameters"][name]["points"]
        estimate = fit["parameters"][name]
        deltas = [point["deltaNegativeLogLikelihood"] for point in points]
        nearest = int(np.argmin([abs(point["value"] - estimate) for point in points]))
        assert deltas[nearest] == pytest.approx(0.0, abs=CROSS_PLATFORM_SERIALIZATION)
        # Immediate neighbours on both sides carry positive support.
        if nearest > 0:
            assert deltas[nearest - 1] > 0.0
        if nearest < len(deltas) - 1:
            assert deltas[nearest + 1] > 0.0
        # Both endpoints must exceed the threshold, otherwise the interval
        # would be open at a bound and the status would not be "identified".
        assert deltas[0] > profiles["parameters"][name]["likelihoodRatioThreshold95"]
        assert deltas[-1] > profiles["parameters"][name]["likelihoodRatioThreshold95"]


def test_profile_status_is_assessed_and_identified(synthetic_fit):
    _dataset, _fit, profiles = synthetic_fit
    assert profiles["status"] == "ASSESSED"
    for name in LATENT_PARAMETER_NAMES:
        assert profiles["parameters"][name]["identifiability"]["status"] == "identified"


def test_profile_is_deterministic(synthetic_fit):
    dataset, fit, profiles = synthetic_fit
    repeat = profile_latent_model(
        dataset.times_hours,
        dataset.observed_od,
        PARAMETERS,
        fit,
        point_count=5,
        refine=True,
    )
    for name in LATENT_PARAMETER_NAMES:
        assert repeat["parameters"][name]["profileCompatibleRange95"] == pytest.approx(
            profiles["parameters"][name]["profileCompatibleRange95"]
        )


def test_objective_matches_manual_computation():
    times = np.arange(0.5, 8.0, 0.5)
    fractions = latent_fractions_at(times, 0.4, 4.5, PARAMETERS.carrying_capacity_log10)
    observed = 0.08 + 0.25 * fractions
    layer = profile_od_layer(fractions, observed)
    assert layer.sum_squared_error < 1e-20
