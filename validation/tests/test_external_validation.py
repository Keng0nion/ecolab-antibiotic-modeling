"""External BW25113 dataset: schema invariants and fitting behaviour."""

from __future__ import annotations

import numpy as np
import pytest

from validation.external_validation.run import (
    DATASET_ID,
    _onset_hours,
    load_external_dataset,
    run_external_validation,
)

DATASET = load_external_dataset()


def test_dataset_declares_the_expected_kind_and_source():
    assert DATASET["kind"] == "observation-dataset"
    assert DATASET["metadata"]["datasetId"] == DATASET_ID
    assert DATASET["metadata"]["license"] == "CC-BY-4.0"
    assert DATASET["metadata"]["source"]["doi"] == "10.6084/m9.figshare.31239436"


def test_every_observation_is_complete_and_untreated():
    for row in DATASET["observations"]:
        assert row["measurementType"] == "od600"
        assert row["censoring"] == "none"
        assert row["drugId"] == "none"
        assert row["concentrationMgPerL"] == 0
        assert row["role"] in {"training", "validation"}
        assert np.isfinite(row["timeHours"]) and np.isfinite(row["value"])


def test_curves_are_unique_per_medium_and_split_is_disjoint():
    units: dict[str, set[str]] = {}
    roles: dict[str, set[str]] = {}
    for row in DATASET["observations"]:
        units.setdefault(row["mediumId"], set()).add(row["independentUnitId"])
        roles.setdefault(row["independentUnitId"], set()).add(row["role"])
    assert len(units) == 5
    declared = {entry["conditionId"]: entry for entry in DATASET["metadata"]["media"]}
    for medium, identifiers in units.items():
        assert len(identifiers) == declared[medium]["curveCount"], medium
        assert len(identifiers) >= 5, medium
    for identifier, assigned in roles.items():
        assert len(assigned) == 1, f"{identifier} appears in more than one role"


def test_every_medium_actually_grows():
    """A flat curve fits the model without demonstrating growth."""

    for entry in DATASET["metadata"]["media"]:
        rows = [row for row in DATASET["observations"] if row["mediumId"] == entry["conditionId"]]
        by_unit: dict[str, dict[float, float]] = {}
        for row in rows:
            by_unit.setdefault(row["independentUnitId"], {})[row["timeHours"]] = row["value"]
        rises = []
        for points in by_unit.values():
            ordered = sorted(points)
            rises.append(points[ordered[-1]] - points[ordered[0]])
        assert np.median(rises) >= 0.3, entry["conditionId"]


def test_onset_hours_measures_the_flat_stretch():
    rows = [
        {"independentUnitId": "a", "timeHours": 0.5, "value": 0.09},
        {"independentUnitId": "a", "timeHours": 2.0, "value": 0.09},
        {"independentUnitId": "a", "timeHours": 4.0, "value": 0.30},
        {"independentUnitId": "b", "timeHours": 0.5, "value": 0.09},
        {"independentUnitId": "b", "timeHours": 2.0, "value": 0.09},
        {"independentUnitId": "b", "timeHours": 4.0, "value": 0.31},
    ]
    assert _onset_hours(rows) == pytest.approx(3.5)


@pytest.fixture(scope="module")
def report():
    return run_external_validation()


def test_report_covers_every_medium_with_both_splits(report):
    assert len(report["media"]) == 5
    for entry in report["media"]:
        assert entry["trainingObservations"] > 0
        assert entry["developmentObservations"] > 0
        assert entry["trainingFit"]["macroRmse"] > 0
        assert entry["heldOut"]["frozenTrainingParametersRmse"] > 0


def test_the_growth_law_fits_every_curve_individually(report):
    """Per-curve fits isolate the growth law from replicate heterogeneity."""

    for entry in report["media"]:
        assert entry["perCurve"]["perCurveMacroRmse"] < 0.05, entry["mediumId"]


def test_pooling_is_invalid_exactly_where_onsets_spread(report):
    for entry in report["media"]:
        spread = entry["pooling"]["onsetSpreadHours"]
        expected = spread is None or spread <= entry["pooling"]["toleranceHours"]
        assert entry["pooling"]["valid"] is expected, entry["mediumId"]


def test_pooled_residual_blows_up_only_for_heterogeneous_media(report):
    for entry in report["media"]:
        ratio = entry["pooling"]["pooledOverPerCurve"]
        if entry["pooling"]["valid"]:
            assert ratio < 2.0, entry["mediumId"]
        else:
            assert ratio > 3.0, entry["mediumId"]


def test_summary_separates_the_two_failure_modes(report):
    summary = report["summary"]
    assert summary["pooling"]["validMedia"]
    assert summary["pooling"]["invalidMedia"]
    # The per-curve range stays small even where pooling fails.
    assert summary["pooling"]["perCurveMacroRmseRange"]["maximum"] < 0.05
    # Cross-medium psiMax is reported from per-curve medians, which do not
    # depend on the pooling assumption.
    assert summary["psiMaxPerCurveMedianAcrossMedia"]["spreadRelative"] > 0.5


def test_psi_max_spread_is_reported_not_hidden(report):
    spread = report["summary"]["psiMaxAcrossMedia"]
    assert spread["maximum"] > spread["minimum"]
    assert spread["spreadRelative"] > 0.5
