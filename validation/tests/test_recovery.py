"""Parameter recovery: small deterministic smoke test of the recovery engine."""

from __future__ import annotations

import pytest

from validation.parameter_recovery.run import Scenario, recover_scenario
from validation.models.profile import LATENT_PARAMETER_NAMES
from validation.models.registry import load_growth_model_parameters
from validation.tests._tol import CLOSED_FORM, CROSS_PLATFORM_SERIALIZATION

PARAMETERS = load_growth_model_parameters()


@pytest.fixture(scope="module")
def recovery():
    scenario = Scenario(
        name="pytest_smoke",
        description="Small deterministic recovery check.",
        psi_max_log10_per_h=0.40,
        initial_log10_population=4.70,
        noise_sigma_od=0.003,
        replicates=3,
    )
    return recover_scenario(scenario, PARAMETERS, point_count=5, base_seed=987654)


def test_all_replicates_converge(recovery):
    assert recovery["convergedReplicates"] == recovery["scenario"]["replicates"]


def test_bias_is_small_relative_to_parameter_scale(recovery):
    truth = recovery["scenario"]["truth"]
    for name in LATENT_PARAMETER_NAMES:
        summary = recovery["parameters"][name]["estimates"]
        # Three replicates cannot establish a bias, but a gross error (sign
        # flip, wrong parameter, bound collapse) would still show up here.
        assert abs(summary["bias"]) < 0.1 * abs(truth[name])


def test_refined_intervals_cover_the_truth(recovery):
    for name in LATENT_PARAMETER_NAMES:
        coverage = recovery["parameters"][name]["coverageRefined"]
        assert coverage["assessed"] == recovery["scenario"]["replicates"]
        assert coverage["covered"] >= 2


def test_recovery_is_deterministic():
    scenario = Scenario(
        name="determinism",
        description="Same seed must give the same estimate.",
        psi_max_log10_per_h=0.42,
        initial_log10_population=4.6,
        replicates=2,
    )
    first = recover_scenario(scenario, PARAMETERS, point_count=5, base_seed=13579)
    second = recover_scenario(scenario, PARAMETERS, point_count=5, base_seed=13579)
    for name in LATENT_PARAMETER_NAMES:
        assert first["parameters"][name]["estimates"]["mean"] == pytest.approx(
            second["parameters"][name]["estimates"]["mean"], rel=CLOSED_FORM
        )


def test_different_seeds_change_the_sample():
    scenario = Scenario(
        name="seed_sensitivity",
        description="Different seeds must not produce identical data.",
        psi_max_log10_per_h=0.42,
        initial_log10_population=4.6,
        replicates=1,
    )
    first = recover_scenario(scenario, PARAMETERS, point_count=5, base_seed=1)
    second = recover_scenario(scenario, PARAMETERS, point_count=5, base_seed=2)
    assert first["records"][0]["estimates"][LATENT_PARAMETER_NAMES[0]] != pytest.approx(
        second["records"][0]["estimates"][LATENT_PARAMETER_NAMES[0]], rel=CROSS_PLATFORM_SERIALIZATION
    )
