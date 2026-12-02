"""Curve-level estimates, random-effects pooling, and the heterogeneity study."""

from __future__ import annotations

import numpy as np
import pytest

from validation.external_validation.run import load_external_dataset
from validation.models.curve_meta import pool_curves, random_effects
from validation.models.profile import PSI_MAX
from validation.models.registry import load_growth_model_parameters
from validation.parameter_recovery.heterogeneity import run_heterogeneity_study

PARAMETERS = load_growth_model_parameters()
DATASET = load_external_dataset()


def _grouped(medium: str) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for row in DATASET["observations"]:
        if row["mediumId"] == medium:
            grouped.setdefault(row["independentUnitId"], []).append(row)
    return grouped


def test_random_effects_collapses_to_a_fixed_effect_without_heterogeneity():
    summary = random_effects([0.4, 0.4, 0.4, 0.4], [0.01, 0.01, 0.01, 0.01])
    assert summary["betweenCurveVariance"] == pytest.approx(0.0)
    assert summary["iSquared"] == pytest.approx(0.0)
    assert summary["estimate"] == pytest.approx(0.4)
    assert summary["standardError"] == pytest.approx(0.05)


def test_random_effects_adds_between_curve_variance():
    summary = random_effects([0.2, 0.45, 0.7, 0.3], [0.01, 0.01, 0.01, 0.01])
    assert summary["betweenCurveVariance"] > 0
    assert summary["iSquared"] > 0.5
    # The random-effects standard error must exceed the fixed-effect one.
    fixed_se = float(np.sqrt(1.0 / np.sum([1 / 0.01] * 4)))
    assert summary["standardError"] > fixed_se


def test_random_effects_reports_insufficient_curves():
    assert random_effects([0.4], [0.01])["method"] == "insufficient_curves"


def test_reml_and_hksj_are_reported_alongside_the_default():
    summary = random_effects([0.2, 0.45, 0.7, 0.3], [0.01, 0.01, 0.01, 0.01])
    # DerSimonian-Laird stays the reported estimator.
    assert summary["method"] == "dersimonian_laird"
    # HKSJ uses a t quantile on k - 1 degrees of freedom, so it is wider than z.
    assert summary["remlHksj"]["criticalValue"] > summary["dl"]["criticalValue"]
    # The REML variance must not exceed the observed spread of the estimates.
    observed_variance = float(np.var([0.2, 0.45, 0.7, 0.3], ddof=1))
    assert summary["remlHksj"]["betweenCurveVariance"] <= observed_variance + 1e-9


def test_homogeneous_medium_has_no_between_curve_signal():
    pooled = pool_curves(_grouped("SI_c00003"), PARAMETERS)
    assert pooled["parameters"][PSI_MAX]["iSquared"] < 0.5
    assert pooled["heterogeneous"] is False


def test_heterogeneous_medium_is_flagged():
    pooled = pool_curves(_grouped("LE_c00113"), PARAMETERS)
    assert pooled["parameters"][PSI_MAX]["iSquared"] > 0.8
    assert pooled["heterogeneous"] is True
    assert pooled["perCurveMacroRmse"] < 0.05


@pytest.fixture(scope="module")
def study():
    return run_heterogeneity_study(replicates=10, sweep_replicates=4, workers=4)


def test_study_has_the_control_level(study):
    control = study["levels"][0]
    assert control["betweenCurveSd"] == 0.0
    # With no heterogeneity the two estimators are equivalent.
    assert control["rmseRatioPooledOverMeta"] == pytest.approx(1.0, abs=0.5)


def test_random_effects_beats_pooling_when_curves_differ(study):
    worst = max(study["levels"], key=lambda level: level["betweenCurveSd"])
    assert worst["rmseRatioPooledOverMeta"] > 1.5
    assert abs(worst["meta"]["psi"]["bias"]) < abs(worst["pooled"]["psi"]["bias"])


def test_curve_sweep_reports_standard_error_reduction(study):
    sweep = study["curveSweep"]
    assert [entry["curves"] for entry in sweep] == sorted(entry["curves"] for entry in sweep)
    errors = [entry["remlHksj"]["psiMeanStandardError"] for entry in sweep]
    assert errors == sorted(errors, reverse=True)
    assert sweep[-1]["standardErrorReductionVsFourCurves"] > 0.2
