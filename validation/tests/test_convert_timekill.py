"""Tests for the deterministic time-kill conversion helper."""
import csv
import math
from pathlib import Path

import pytest

from validation.research_replication.convert_timekill import (
    FIELDS, foerster_rows, long_rows, summary, write_engine_csv,
)

DATASETS = Path(__file__).parents[1] / "datasets"
FOERSTER = DATASETS / "foerster-2016-timekill-v1" / "foerster-2016-timekill-v1.csv"


def _obs():
    with FOERSTER.open(newline="") as fh:
        return list(csv.DictReader(fh))


def test_foerster_conversion_shape_and_censoring():
    rows = foerster_rows(_obs(), "22_3_2015_WT_CIP.txt")
    s = summary(rows)
    assert s["rows"] == 84 and s["groups"] == 12 and s["concentrations"] == 12
    assert s["min_timepoints"] == 7 and s["left_censored"] == 23
    assert list(rows[0]) == FIELDS
    assert all(r["censoring"] in ("none", "left") for r in rows)
    assert min(float(r["time_h"]) for r in rows) == 0.0
    assert max(float(r["time_h"]) for r in rows) == 6.0


def test_foerster_groups_do_not_collide_across_files():
    a = foerster_rows(_obs(), "22_3_2015_WT_CIP.txt")
    b = foerster_rows(_obs(), "22_3_2015_WT_Gen.txt")
    assert not ({r["group"] for r in a} & {r["group"] for r in b})


def test_foerster_zero_counts_become_lod_and_are_flagged():
    rows = foerster_rows(_obs(), "22_3_2015_WT_CIP.txt")
    lod_rows = [r for r in rows if float(r["log10_cfu_ml"]) == pytest.approx(2.0)]
    assert lod_rows and all(r["censoring"] == "left" for r in lod_rows)


def test_long_rows_accepts_log10_or_cfu_and_rejects_bad_values():
    base = [{"g": "A", "c": "1", "t": "0", "y": "5", "flag": "none"},
            {"g": "A", "c": "1", "t": "1", "y": "4", "flag": "left"}]
    out = long_rows(base, "g", "c", "t", "y", censoring_col="flag")
    assert out[0]["censoring"] == "none" and out[1]["censoring"] == "left"
    cfu = [{"g": "A", "c": "1", "t": "0", "cfu": "1000"}]
    out2 = long_rows(cfu, "g", "c", "t", "missing", cfu_col="cfu", censoring_col="none")
    assert float(out2[0]["log10_cfu_ml"]) == pytest.approx(3.0)
    bad = [{"g": "A", "c": "1", "t": "-1", "y": "5", "flag": "none"}]
    with pytest.raises(ValueError):
        long_rows(bad, "g", "c", "t", "y", censoring_col="flag")


def test_write_engine_csv_roundtrip():
    rows = foerster_rows(_obs(), "19_3_2015_WT_CX.txt")
    p = Path(__file__).parent / "_tmp_convert_test.csv"
    try:
        write_engine_csv(rows, p)
        with p.open(newline="") as fh:
            back = list(csv.DictReader(fh))
        assert list(back[0]) == FIELDS and len(back) == len(rows)
    finally:
        p.unlink(missing_ok=True)
