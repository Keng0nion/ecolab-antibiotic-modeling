"""R14 regression tests for the k-shot spread selection fix."""

from validation.accuracy.k_shot_prediction import select


def test_k_shot_spread_test_set_excludes_training_curves():
    ids = ["a", "b", "c", "d", "e"]
    train, test = select(ids, 2, "spread")
    assert train == ["b", "d"]
    assert test == ["a", "c", "e"]
    assert set(train).isdisjoint(test)
    assert sorted(train + test) == sorted(ids)
    assert len(train) == 2
    assert len(test) == 3


def test_k_shot_spread_partitions_for_other_sizes():
    cases = [
        (["a", "b", "c", "d", "e", "f", "g"], 3, ["b", "d", "f"], ["a", "c", "e", "g"]),
        (["a", "b", "c", "d", "e", "f"], 1, ["d"], ["a", "b", "c", "e", "f"]),
        (["a", "b", "c", "d", "e"], 4, ["a", "b", "d", "e"], ["c"]),
    ]
    for ids, k, expected_train, expected_test in cases:
        train, test = select(ids, k, "spread")
        assert train == expected_train
        assert test == expected_test
        assert set(train).isdisjoint(test)
        assert sorted(train + test) == sorted(ids)


def test_k_shot_spread_zero_or_empty_does_not_divide_by_zero():
    ids = ["a", "b"]
    assert select(ids, 0, "spread") == ([], ids)
    assert select([], 0, "spread") == ([], [])
    assert select([], 2, "spread") == ([], [])


def test_k_shot_first_selection_is_unchanged():
    ids = ["a", "b", "c", "d", "e"]
    assert select(ids, 2, "first") == (["a", "b"], ["c", "d", "e"])
    assert select(ids, 0, "first") == ([], ids)


def test_validation_version_is_1_9_0():
    import validation

    assert validation.__version__ == "1.9.0"
