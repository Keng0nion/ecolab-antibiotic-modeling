"""OD observation layer: constrained least squares and its cross-check."""

from __future__ import annotations

import numpy as np
import pytest

from validation.models.observation import (
    MINIMUM_SCALE_OD,
    apply_od_layer,
    latent_fraction,
    profile_od_layer,
    profile_od_layer_scipy,
)
from validation.tests._tol import CLOSED_FORM, CROSS_PLATFORM_SERIALIZATION, TIGHT


def test_latent_fraction_is_one_at_capacity():
    assert latent_fraction(9.0, 9.0) == pytest.approx(1.0)


def test_latent_fraction_rejects_above_capacity():
    with pytest.raises(ValueError):
        latent_fraction(9.5, 9.0)


def test_apply_layer_requires_valid_parameters():
    with pytest.raises(ValueError):
        apply_od_layer(np.array([0.5]), -0.01, 0.2)
    with pytest.raises(ValueError):
        apply_od_layer(np.array([0.5]), 0.05, 0.0)


def test_interior_solution_matches_scipy():
    rng = np.random.default_rng(11)
    for _ in range(40):
        fractions = np.sort(rng.random(60))
        observed = 0.08 + 0.25 * fractions + rng.normal(0.0, 0.002, size=60)
        analytic = profile_od_layer(fractions, observed)
        reference = profile_od_layer_scipy(fractions, observed)
        assert analytic.sum_squared_error == pytest.approx(
            reference.sum_squared_error, abs=TIGHT
        )
        assert analytic.baseline_od == pytest.approx(reference.baseline_od, abs=CROSS_PLATFORM_SERIALIZATION)
        assert analytic.scale_od == pytest.approx(reference.scale_od, abs=CROSS_PLATFORM_SERIALIZATION)


def test_negative_baseline_is_projected_to_zero():
    """If the unconstrained intercept is negative, the constraint must bind."""

    fractions = np.linspace(0.0, 1.0, 50)
    observed = 0.20 * fractions ** 2  # non-negative, concave; linear intercept is negative
    layer = profile_od_layer(fractions, observed)
    assert layer.baseline_od == 0.0
    assert layer.active_constraint == "baselineOd_lower_bound"
    assert layer.scale_od > 0.0


def test_negative_observed_od_is_rejected():
    with pytest.raises(ValueError, match="non-negative"):
        profile_od_layer(np.array([0.1, 0.2]), np.array([0.1, -0.2]))


def test_constant_response_collapses_scale():
    fractions = np.linspace(0.0, 1.0, 30)
    observed = np.full(30, 0.11)
    layer = profile_od_layer(fractions, observed)
    assert layer.scale_od == pytest.approx(MINIMUM_SCALE_OD, rel=CROSS_PLATFORM_SERIALIZATION)
    assert layer.baseline_od == pytest.approx(0.11, abs=CLOSED_FORM)


def test_length_mismatch_rejected():
    with pytest.raises(ValueError):
        profile_od_layer(np.array([0.1, 0.2]), np.array([0.1]))


def test_perfect_fit_recovers_parameters():
    fractions = np.linspace(0.0, 1.0, 25)
    observed = 0.0827 + 0.2463 * fractions
    layer = profile_od_layer(fractions, observed)
    assert layer.baseline_od == pytest.approx(0.0827, abs=TIGHT)
    assert layer.scale_od == pytest.approx(0.2463, abs=TIGHT)
    assert layer.sum_squared_error < 1e-20
