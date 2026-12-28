"""Agreement with the JavaScript implementation's recorded results."""

from __future__ import annotations

import pytest

from validation.datasets.canonical import load_observations, role_arrays, split_by_role
from validation.datasets.reference import load_reference_result
from validation.models.profile import (
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PSI_MAX,
    fit_latent_growth,
    profile_latent_model,
)
from validation.models.registry import load_growth_model_parameters
from validation.tests._tol import COARSE, NUMERICAL, STATISTICAL

REFERENCE = load_reference_result()

pytestmark = pytest.mark.skipif(
    REFERENCE is None,
    reason="versioned example result is not present in this checkout",
)


@pytest.fixture(scope="module")
def training_fit():
    parameters = load_growth_model_parameters()
    dataset = load_observations()
    roles = split_by_role(dataset)
    times, values, unit_ids = role_arrays(roles["training"])
    fit = fit_latent_growth(times, values, unit_ids, parameters)
    return parameters, times, values, unit_ids, fit


def test_training_fit_matches_recorded_values(training_fit):
    _parameters, _times, _values, _units, fit = training_fit
    reference = REFERENCE["training"]["parameters"]
    assert fit["parameters"][PSI_MAX] == pytest.approx(reference[PSI_MAX], rel=STATISTICAL)
    assert fit["parameters"][LOG10_N0] == pytest.approx(reference[LOG10_N0], rel=STATISTICAL)


def test_nuisance_parameters_match_recorded_values(training_fit):
    _parameters, _times, _values, _units, fit = training_fit
    reference = REFERENCE["training"]["nuisance"]
    assert fit["nuisance"]["baselineOd"] == pytest.approx(
        reference["baselineOd"], rel=STATISTICAL
    )
    assert fit["nuisance"]["scaleOd"] == pytest.approx(reference["scaleOd"], rel=STATISTICAL)
    assert fit["nuisance"]["activeConstraint"] == reference["activeConstraint"]


def test_macro_rmse_matches_recorded_value(training_fit):
    _parameters, _times, _values, _units, fit = training_fit
    assert fit["metrics"]["macroRmse"] == pytest.approx(
        REFERENCE["training"]["metrics"]["macroRmse"], rel=STATISTICAL
    )


def test_profile_ranges_match_recorded_values(training_fit):
    parameters, times, values, _units, fit = training_fit
    profiles = profile_latent_model(
        times, values, parameters, fit, point_count=5, refine=True
    )
    reference = REFERENCE["training"]["profileLikelihood"]["ranges"]
    for name in LATENT_PARAMETER_NAMES:
        mine = profiles["parameters"][name]["profileCompatibleRange95"]
        theirs = reference[name]
        assert mine["lower"] == pytest.approx(theirs["lower"], rel=COARSE)
        assert mine["upper"] == pytest.approx(theirs["upper"], rel=COARSE)


def test_local_correlation_matches_recorded_value():
    from validation.identifiability.run import run_identifiability

    result = run_identifiability()
    assert result["localGeometry"]["rank"] == 2
    # The JavaScript run reports -0.9936584637151812 for this pair.
    assert result["localGeometry"]["correlationPsiMaxN0"] == pytest.approx(
        -0.9936584637151812, abs=NUMERICAL
    )
