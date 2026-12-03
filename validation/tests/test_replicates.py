"""Replicate-curve stage: data provenance, random effects, and the SE caveat.

Two things are being pinned here:

1. **Provenance.** The bundle must declare the source DOI, the verified file
   digests, and a zero-difference cross-check against the canonical dataset.
   If a future rebuild silently swaps the source file, these tests fail.
2. **The distinction between precision and predictability.** The random-effects
   standard error describes the condition mean; the between-curve spread is an
   order of magnitude larger and is what a single future curve would face.
"""

import pytest

from validation.replicates.run import DATASET_PATH, load_replicates, run_replicates


@pytest.fixture(scope="module")
def report():
    return run_replicates()


def test_dataset_exists_and_declares_its_source():
    dataset = load_replicates()
    metadata = dataset["metadata"]
    assert metadata["datasetId"] == "figshare-cond00003-replicates-v1"
    assert metadata["source"]["datasetDoi"] == "10.6084/m9.figshare.28342064.v1"
    assert metadata["source"]["license"] == "CC-BY-4.0"
    assert metadata["conditionId"] == "Cond00003"
    assert DATASET_PATH.exists()


def test_every_source_file_carries_verified_digests():
    dataset = load_replicates()
    files = dataset["metadata"]["verification"]["sourceFiles"]
    assert files, "no source files recorded"
    for entry in files.values():
        assert len(entry["md5"]) == 32
        assert len(entry["sha256"]) == 64
        assert entry["bytes"] > 0


def test_canonical_curves_match_point_for_point():
    dataset = load_replicates()
    cross = dataset["metadata"]["verification"]["canonicalCrossCheck"]
    assert cross["points"] == 528
    assert cross["maximumAbsoluteDifference"] == 0.0


def test_curve_and_observation_counts_match_the_selection_rule(report):
    selection = report["dataset"]["selection"]
    assert report["curveCount"] == selection["curveCount"]
    assert report["observationCount"] == selection["observationCount"]
    assert report["curveCount"] >= 490
    assert report["observationCount"] >= 21000


def test_random_effects_reduce_the_standard_error(report):
    headline = report["filters"][report["headlineFilter"]]["randomEffects"]
    assert headline["standardError"] is not None
    assert headline["standardError"] < 0.002


def test_point_estimate_matches_the_canonical_twelve(report):
    # The extra 492 curves must not move the estimate by more than 1%.
    assert report["comparison"]["psiRelativeDifference"] < 0.01


def test_between_curve_spread_dominates_the_standard_error(report):
    headline = report["filters"][report["headlineFilter"]]["randomEffects"]
    assert headline["betweenCurveStandardDeviation"] is not None
    ratio = headline["betweenCurveStandardDeviation"] / headline["standardError"]
    assert ratio > 10, ratio


def test_pooling_is_flagged_as_optimistic(report):
    pooled = report["pooled"]
    assert pooled["curveCount"] == report["curveCount"]
    assert "understates" in pooled["note"]


def test_headline_filter_keeps_most_curves(report):
    headline = report["filters"][report["headlineFilter"]]
    assert headline["curveCount"] >= 0.5 * report["curveCount"]
