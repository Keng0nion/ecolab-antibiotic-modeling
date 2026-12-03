"""All-curve deployment fit: more observations, same estimate, smaller error.

The development split exists so the validation claim is honest. A deployed
model does not need to discard those curves, and using them cuts the linearised
standard error by ``sqrt(8/12) = 0.816`` without moving the point estimate.
These tests pin that behaviour so a future refactor cannot silently drop the
extra curves or let the two fits drift apart.
"""

import pytest

from validation.identifiability.run import run_identifiability


@pytest.fixture(scope="module")
def report():
    return run_identifiability()


def test_all_curve_fit_covers_every_admitted_curve(report):
    all_fit = report["allCurvesFit"]
    assert all_fit is not None
    assert all_fit["observationCount"] == 528
    assert all_fit["independentUnitCount"] == 12


def test_all_curve_fit_does_not_move_the_point_estimate(report):
    training = report["fit"]["parameters"]
    all_fit = report["allCurvesFit"]["parameters"]
    for name, value in training.items():
        relative = abs(all_fit[name] - value) / abs(value)
        assert relative < 0.01, (name, relative)


def test_all_curve_fit_reduces_the_standard_error(report):
    training = report["estimatorPrecision"]["linearisedStandardErrors"]
    all_se = report["allCurvesFit"]["linearisedStandardErrors"]
    for name, value in training.items():
        ratio = all_se[name] / value
        assert ratio < 1.0, (name, ratio)
        # sqrt(8/12) = 0.816; allow a little slack for the changing sigma-hat.
        assert 0.75 < ratio < 0.88, (name, ratio)


def test_all_curve_fit_records_the_reduction_it_claims(report):
    recorded = report["allCurvesFit"]["standardErrorReductionVsTraining"]
    training = report["estimatorPrecision"]["linearisedStandardErrors"]
    all_se = report["allCurvesFit"]["linearisedStandardErrors"]
    for name in training:
        expected = all_se[name] / training[name] - 1.0
        assert abs(recorded[name] - expected) < 1e-9
