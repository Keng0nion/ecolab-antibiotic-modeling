"""Tests for the R03.1 upgrade: adaptive-eb method, new fixtures, expanded-study helpers."""
import csv
from pathlib import Path

import numpy as np
import pytest

from validation.models.two_stage_regoes import METHODS, analyze, stage_one, weights
from validation.tests._tol import CLOSED_FORM

DATASETS = Path(__file__).parents[1] / "datasets"


def _rows(name):
    with (DATASETS / name).open() as f:
        return list(csv.DictReader(f))


def test_methods_include_adaptive_eb():
    assert METHODS == ("OLS", "WLS", "fixed", "adaptive", "adaptive-eb")


def test_adaptive_eb_equal_design_homoscedastic_collapses_to_equal_weights():
    # identical sxx and identical variances: r_i == 1, dispersion 0 -> lambda = 1 -> equal weights
    groups = [{"variance": 0.02, "df": 3, "sxx": 0.625} for _ in range(21)]
    w, lam = weights(groups, "adaptive-eb")
    assert lam == 1.0
    assert np.allclose(w, w[0])


def test_adaptive_eb_design_prior_uses_sxx():
    # same residual variance (v * sxx constant) but sxx differs 4x -> prior variance differs 4x -> weight ratio 2
    s2 = 0.012
    groups = [
        {"variance": s2 / 0.5, "df": 3, "sxx": 0.5},
        {"variance": s2 / 2.0, "df": 3, "sxx": 2.0},
    ]
    w, lam = weights(groups, "adaptive-eb")
    assert lam == 1.0
    assert w[1] / w[0] == pytest.approx(2.0, rel=CLOSED_FORM)


def test_adaptive_eb_shrinks_when_heteroscedastic():
    # 21 groups, df=3: log-variance dispersion (1.386^2) exceeds the chi-square noise
    # trigamma(1.5)=0.935, so the empirical-Bayes prior df is finite (lam < 1).
    variances = (0.04,) * 10 + (0.0025,) * 10 + (0.01,)
    groups = [{"variance": v, "df": 3, "sxx": 1.0} for v in variances]
    w_eb, lam = weights(groups, "adaptive-eb")
    w_wls, _ = weights(groups, "WLS")
    assert 0.0 <= lam < 1.0
    assert np.all(np.isfinite(w_eb)) and np.all(w_eb > 0)
    # shrunk weights are strictly less extreme than raw inverse-SD weights (WLS)
    assert np.max(w_eb) / np.min(w_eb) < np.max(w_wls) / np.min(w_wls)


@pytest.mark.parametrize("name,groups_count,df", [("r03_synthetic_wide.csv", 21, 10), ("r03_synthetic_large.csv", 30, 6)])
def test_new_fixtures_fit_with_adaptive_eb(name, groups_count, df):
    rows = _rows(name)
    g = stage_one(rows)
    assert len(g) == groups_count
    assert all(x["df"] == df for x in g)
    assert all(x["sxx"] > 0 and x["residual_variance"] > 0 for x in g)
    r = analyze(rows, "adaptive-eb")
    assert r["status"] == "GRID_CONSISTENT"
    assert r["residual_df"] == groups_count - 4
    assert r["parameters"]["psiMax"] == pytest.approx(0.4, abs=0.1)
    assert 0 <= r["shrinkage"] <= 1


def test_fixture_generator_is_deterministic():
    import tempfile

    from validation.research_replication.make_r03_fixtures import write_fixture

    # Byte equality is not a cross-platform invariant: the generator writes
    # full-precision repr(float(...)) values whose last digit can differ by one
    # ulp between libm/BLAS builds (expit/log in predict(), normal draws, and
    # geomspace), while csv.writer's CRLF line endings are identical everywhere.
    # Compare the parsed rows instead: text columns must match exactly and
    # numeric columns must agree to rel=1e-12 (1 ulp is ~2e-16 relative, so this
    # still catches any change in seed, formula, or RNG stream).
    cases = (
        ("r03_synthetic_wide.csv", np.r_[0.0, np.geomspace(0.03, 30.0, 20)], np.linspace(0.0, 2.0, 12), 0.03, 20261219),
        ("r03_synthetic_large.csv", np.r_[0.0, np.geomspace(0.03, 30.0, 29)], np.linspace(0.0, 1.5, 8), 0.03, 20261220),
    )
    with tempfile.TemporaryDirectory() as tmp:
        for name, concentrations, times, sd, seed in cases:
            generated = Path(tmp) / name
            write_fixture(generated, concentrations, times, sd, seed)
            with generated.open(newline="") as fh:
                got = list(csv.reader(fh))
            with (DATASETS / name).open(newline="") as fh:
                want = list(csv.reader(fh))
            assert got[0] == want[0]
            assert len(got) == len(want)
            for row_got, row_want in zip(got[1:], want[1:]):
                assert row_got[0] == row_want[0] and row_got[4] == row_want[4]
                for col in (1, 2, 3):
                    assert float(row_got[col]) == pytest.approx(float(row_want[col]), rel=CLOSED_FORM, abs=CLOSED_FORM)


def test_expanded_coverage_uses_production_weights():
    from validation.research_replication.archive.expanded_coverage import METHODS as SIM_METHODS, weights_for

    assert "adaptive-eb" in SIM_METHODS and "WLS_known" in SIM_METHODS
    v = np.array([0.004, 0.001, 0.009, 0.002, 0.005])
    groups = [{"variance": float(x), "df": 3, "sxx": 0.625} for x in v]
    w_prod, lam_prod = weights(groups, "adaptive-eb")
    w_sim, lam_sim = weights_for(v, 5, 0.625, "adaptive-eb")
    assert np.allclose(w_prod, w_sim) and lam_prod == pytest.approx(lam_sim)


def test_expanded_recovery_designs():
    from validation.research_replication.expanded_recovery import DESIGNS, NOISES

    assert list(DESIGNS) == ["broad", "narrow", "very_narrow", "wide", "sparse", "dense"]
    assert list(NOISES) == [0.03, 0.10, 0.15]
    assert len(DESIGNS["sparse"]) == 5 and len(DESIGNS["dense"]) == 20


def test_non_numeric_observation_message():
    """R03.2 F1: non-numeric cells must report the documented 'Invalid observation' message."""
    rows = _rows("r02_synthetic.csv")
    rows[3]["log10_cfu_ml"] = "abc"
    with pytest.raises(ValueError, match="Invalid observation"):
        stage_one(rows)
