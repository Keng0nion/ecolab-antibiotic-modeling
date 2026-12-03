"""Between-round variance: the component that more curves cannot shrink.

The tests pin the two facts that make this stage worth reporting:

1. the two rounds really are different (the difference is many standard errors);
2. the between-round spread is an order of magnitude larger than the within-round
   standard error, so quoting the latter as the parameter precision is wrong.
"""

import pytest

from validation.batch_effect.run import load_cross_round, run_batch_effect


@pytest.fixture(scope="module")
def report():
    return run_batch_effect()


def test_dataset_declares_all_rounds_and_its_source():
    dataset = load_cross_round()
    metadata = dataset["metadata"]
    assert metadata["conditionId"] == "Cond00007"
    assert metadata["source"]["datasetDoi"] == "10.6084/m9.figshare.28342064.v1"
    counts = metadata["selection"]["curvesPerRound"]
    assert counts["Round01"] == 12
    assert counts["Round03"] == 48
    assert counts["Round04"] == 504


def test_every_source_file_carries_verified_digests():
    files = load_cross_round()["metadata"]["verification"]["sourceFiles"]
    assert set(files) >= {"Round01", "Round04", "evaluation"}
    for entry in files.values():
        assert len(entry["md5"]) == 32
        assert len(entry["sha256"]) == 64


def test_both_rounds_are_summarised(report):
    assert set(report["rounds"]) == {"Round01", "Round03", "Round04"}
    for entry in report["rounds"].values():
        assert entry["curveCount"] > 0
        assert entry["randomEffects"]["standardError"] is not None


def test_variance_components_are_ordered_and_complete(report):
    components = report["varianceComponents"]
    within = components["withinCurve"]["standardDeviation"]
    between_round = components["betweenRound"]["standardDeviation"]
    between_curve = components["betweenCurveWithinRound"]["standardDeviation"]
    # Measurement error < batch offset < biological spread between curves.
    assert within < between_round < between_curve
    total_share = sum(entry["share"] for entry in components.values())
    assert abs(total_share - 1.0) < 1e-6


def test_every_pairwise_contrast_is_reported(report):
    pairs = report["betweenRound"]["pairwise"]
    assert len(pairs) == 3
    assert {tuple(entry["rounds"]) for entry in pairs} == {
        ("Round01", "Round03"),
        ("Round01", "Round04"),
        ("Round03", "Round04"),
    }


def test_rounds_differ_by_many_standard_errors(report):
    between = report["betweenRound"]
    assert between["significantlyDifferent"] is True
    assert between["zScore"] > 10


def test_between_round_spread_dominates_within_round_error(report):
    implication = report["implication"]
    assert implication["ratio"] > 10
    assert implication["trueUncertainty"] > 10 * implication["withinRoundStandardError"]


def test_psi_and_n0_move_in_opposite_directions(report):
    # Collinearity check: the round with the higher psi should have the lower N0.
    first, second = (report["rounds"][name] for name in report["betweenRound"]["rounds"])
    psi_order = first["psi"]["mean"] > second["psi"]["mean"]
    n0_order = first["log10N0"]["mean"] > second["log10N0"]["mean"]
    assert psi_order != n0_order
