"""R33 branch-gap tests for observation, growth curves, and registry."""

from __future__ import annotations

import json

import numpy as np
import pytest

from validation.models.growth_curves import PARAMETER_NAMES, curve, fit_direct_od
from validation.models.observation import latent_fraction, profile_od_layer
from validation.models.registry import (
    DEFAULT_MODEL_ID,
    DEFAULT_MODEL_VERSION,
    DEFAULT_PARAMETER_SET_ID,
    DEFAULT_PARAMETER_SET_VERSION,
    GrowthModelParameters,
    load_growth_model_parameters,
)
from validation.tests._tol import BOUNDARY_ABS, CLOSED_FORM


def test_r33_profile_od_layer_rejects_nonfinite_observed_od():
    """Non-finite observed OD hits the right-hand finite check."""

    for observed in (
        [0.1, float("nan")],
        [0.1, float("inf")],
        [0.1, float("-inf")],
    ):
        with pytest.raises(ValueError, match="finite"):
            profile_od_layer([0.1, 0.2], observed)


def test_r33_latent_fraction_tolerance_band_clips_to_one():
    """Fractions within the 1e-9 tolerance band clip to one; beyond it raises."""

    assert latent_fraction(9.0 + 1e-10, 9.0) == pytest.approx(1.0, abs=CLOSED_FORM)
    with pytest.raises(ValueError):
        latent_fraction(9.0 + 2e-9, 9.0)
    layer = profile_od_layer([0.0, 1.0 + 5e-10], [0.1, 0.2])
    assert layer.observation_count == 2
    with pytest.raises(ValueError):
        profile_od_layer([0.0, 1.0 + 2e-9], [0.1, 0.2])


def test_r33_fit_direct_od_custom_starts_selects_best():
    """Custom starts are evaluated and the best objective wins."""

    times = np.array([0.0, 2.0, 4.0, 6.0, 8.0, 10.0])
    truth = {
        "baselineOd": 0.08,
        "amplitudeOd": 0.30,
        "ratePerHour": 0.55,
        "timingHours": 9.0,
    }
    values = curve("logistic", times, truth)
    trajectories = [(times, values)]
    bounds = {
        "baselineOd": (0.0, 0.3),
        "amplitudeOd": (0.001, 1.0),
        "ratePerHour": (0.001, 4.0),
        "timingHours": (0.0, 30.0),
    }
    far = {
        "baselineOd": 0.25,
        "amplitudeOd": 0.05,
        "ratePerHour": 2.5,
        "timingHours": 20.0,
    }
    fit = fit_direct_od(
        "logistic",
        trajectories,
        bounds,
        starts=[truth, far],
        max_evaluations=200,
    )
    assert fit["converged"] is True
    assert fit["objective"] < 1e-12
    for name in PARAMETER_NAMES:
        assert abs(fit["parameters"][name] - truth[name]) <= 1e-4
    assert fit["evaluations"] > 0

    improved = fit_direct_od(
        "logistic",
        trajectories,
        bounds,
        starts=[far, truth],
        max_evaluations=200,
    )
    assert improved["converged"] is True
    assert improved["objective"] < 1e-12
    for name in PARAMETER_NAMES:
        assert abs(improved["parameters"][name] - truth[name]) <= 1e-4


def test_r33_registry_version_mismatch_reports_missing_record():
    """Matching ids with mismatched versions fall through to KeyError."""

    with pytest.raises(
        KeyError,
        match="No registry record ecolab.bw25113-m9-regoes-transferred@9.9.9",
    ):
        load_growth_model_parameters(parameter_set_version="9.9.9")
    with pytest.raises(
        KeyError,
        match="No registry record ecolab.single-population.regoes-logistic@9.9.9",
    ):
        load_growth_model_parameters(model_version="9.9.9")


def test_r33_registry_missing_records_key_and_empty_drugs(tmp_path):
    """Missing/empty records raise KeyError; empty drugs load as an empty mapping."""

    model_registry = {
        "records": [{"id": DEFAULT_MODEL_ID, "version": DEFAULT_MODEL_VERSION}]
    }
    parameter_registry = {
        "records": [
            {
                "id": DEFAULT_PARAMETER_SET_ID,
                "version": DEFAULT_PARAMETER_SET_VERSION,
                "parameters": {
                    "growth": {"doublingTime": {"value": 42, "unit": "min"}},
                    "population": {
                        "carryingCapacity": {"value": 1e9, "unit": "CFU/mL"}
                    },
                    "drugs": {},
                },
            }
        ]
    }
    missing_record_error = (
        "No registry record ecolab.single-population.regoes-logistic@1.0.0"
    )
    missing_parameter_error = (
        "No registry record ecolab.bw25113-m9-regoes-transferred@1.0.0"
    )

    (tmp_path / "model-definitions.json").write_text("{}", encoding="utf-8")
    (tmp_path / "parameter-sets.json").write_text("{}", encoding="utf-8")
    with pytest.raises(KeyError, match=missing_record_error):
        load_growth_model_parameters(registry_dir=tmp_path)

    (tmp_path / "model-definitions.json").write_text(
        json.dumps(model_registry), encoding="utf-8"
    )
    (tmp_path / "parameter-sets.json").write_text("{}", encoding="utf-8")
    with pytest.raises(KeyError, match=missing_parameter_error):
        load_growth_model_parameters(registry_dir=tmp_path)

    (tmp_path / "model-definitions.json").write_text(
        json.dumps({"records": []}), encoding="utf-8"
    )
    (tmp_path / "parameter-sets.json").write_text(
        json.dumps({"records": []}), encoding="utf-8"
    )
    with pytest.raises(KeyError, match=missing_record_error):
        load_growth_model_parameters(registry_dir=tmp_path)

    (tmp_path / "model-definitions.json").write_text(
        json.dumps(model_registry), encoding="utf-8"
    )
    (tmp_path / "parameter-sets.json").write_text(
        json.dumps(parameter_registry), encoding="utf-8"
    )
    loaded = load_growth_model_parameters(registry_dir=tmp_path)
    assert loaded.psi_max_log10_per_h == pytest.approx(0.43004285, abs=BOUNDARY_ABS)
    assert loaded.drugs == {}
    assert loaded.carrying_capacity_log10 == pytest.approx(9.0)


def test_r33_growth_model_parameters_default_drugs_and_capacity():
    """The drugs mapping defaults to empty and capacity converts to log10."""

    parameters = GrowthModelParameters(
        model_id="m",
        model_version="1",
        parameter_set_id="p",
        parameter_set_version="1",
        doubling_time_minutes=42.0,
        psi_max_log10_per_h=0.43,
        carrying_capacity_cfu_per_ml=1e9,
    )
    assert parameters.drugs == {}
    assert parameters.carrying_capacity_log10 == pytest.approx(9.0)
