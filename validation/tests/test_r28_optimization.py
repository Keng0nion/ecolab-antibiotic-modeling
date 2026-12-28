"""R28 regression tests for dead-code and duplicate-implementation cleanup."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.stats import f as f_dist
from validation.tests._tol import CLOSED_FORM, EXACT, NUMERICAL


def test_shape_models_linear_fit_matches_shared_n0():
    from validation.accuracy import shape_models, shared_n0

    values = [1.0, 2.0, 2.5, 4.0]
    fractions = [0.0, 0.25, 0.5, 1.0]
    assert shape_models.linear_fit(values, fractions) == shared_n0.linear_fit(values, fractions)


def test_linear_fit_matches_manual_least_squares_and_degenerate_case():
    from validation.accuracy import shared_n0

    values = [1.0, 2.0, 2.5, 4.0]
    fractions = [0.0, 0.25, 0.5, 1.0]
    sse, baseline, scale = shared_n0.linear_fit(values, fractions)
    design = np.column_stack([np.ones(len(values)), fractions])
    expected_baseline, expected_scale = np.linalg.lstsq(design, values, rcond=None)[0]
    expected_sse = float(np.sum((np.asarray(values) - design @ np.array([expected_baseline, expected_scale])) ** 2))
    assert baseline == pytest.approx(expected_baseline, rel=CLOSED_FORM)
    assert scale == pytest.approx(expected_scale, rel=CLOSED_FORM)
    assert sse == pytest.approx(expected_sse, rel=CLOSED_FORM)

    degenerate_sse, degenerate_baseline, degenerate_scale = shared_n0.linear_fit([1.0, 2.0, 3.0], [0.5, 0.5, 0.5])
    assert degenerate_baseline == pytest.approx(2.0)
    assert degenerate_scale == 0.0
    assert degenerate_sse == pytest.approx(2.0)


def test_hierarchical_few_curve_invert_matches_n0_information():
    from validation.accuracy import hierarchical_few_curve, n0_information

    matrix = [[4.0, 1.0, 0.0], [1.0, 3.0, 0.5], [0.0, 0.5, 2.0]]
    assert hierarchical_few_curve.invert(matrix) == n0_information.invert(matrix)


def test_invert_identity_and_singular_matrix():
    from validation.accuracy import n0_information

    assert n0_information.invert([[1.0, 0.0], [0.0, 1.0]]) == [[1.0, 0.0], [0.0, 1.0]]
    assert n0_information.invert([[1.0, 2.0], [2.0, 4.0]]) is None


def test_sigma_audit_load_curves_matches_shape_models():
    from validation.accuracy import shape_models, sigma_audit

    name = "figshare-cond00003-replicates-v1"
    assert sigma_audit.load_curves(name) == shape_models.load_curves(name)


def test_load_curves_returns_sorted_complete_curves():
    from validation.accuracy import shape_models

    curves = shape_models.load_curves("figshare-cond00003-replicates-v1")
    assert curves
    assert curves == sorted(curves, key=lambda curve: (curve["round"], curve["condition"], curve["unit"]))
    assert all(len(curve["times"]) == len(curve["values"]) for curve in curves)
    assert all(curve["times"] == sorted(curve["times"]) for curve in curves)


def test_r06_profile_f_critical_value_reuses_r05_fcrit():
    from validation.research_replication import r05_validation, r06_validation

    expected = float(f_dist.ppf(0.95, 1, 17))
    assert r05_validation._fcrit() == pytest.approx(expected, rel=EXACT)
    assert r06_validation.profile_f_critical_value(5) == pytest.approx(expected, rel=EXACT)
    assert r06_validation.profile_f_critical_value(40) == pytest.approx(expected, rel=EXACT)


def test_r06_dl_denominator_is_shared_with_r05():
    from validation.research_replication import r05_validation, r06_validation

    assert r06_validation._dl_denominator is r05_validation._dl_denominator


def test_k_shot_hessian_accepts_two_arguments():
    from validation.accuracy import k_shot_prediction

    def objective(point):
        return point[0] ** 2 + 3.0 * point[1] ** 2

    matrix = k_shot_prediction.hessian(objective, [1.0, 2.0])
    assert matrix[0][0] == pytest.approx(2.0, rel=NUMERICAL)
    assert matrix[1][1] == pytest.approx(6.0, rel=NUMERICAL)
    assert matrix[0][1] == pytest.approx(0.0, abs=NUMERICAL)
    assert matrix[1][0] == pytest.approx(0.0, abs=NUMERICAL)


def test_r07_tobit_docstring_uses_natural_log_units():
    from validation.research_replication import r07_tobit

    assert "natural-log CFU/mL per hour" in r07_tobit.__doc__
    assert "log10-based" not in r07_tobit.__doc__


def test_r07_tobit_rows_for_file_converts_to_log10():
    from validation.research_replication import r06_real_data, r07_tobit

    dataset = r07_tobit._ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1"
    observations = r06_real_data.load_observations(dataset)
    file_name = sorted({row["file"] for row in observations})[0]
    rows = r07_tobit.rows_for_file(observations, file_name)
    assert rows
    paper_rows = r06_real_data.paper_stage_rows(observations, file_name)
    first_dose = sorted(paper_rows)[0]
    first_time, first_log_cfu, _ = paper_rows[first_dose][0]
    matching = [row for row in rows if float(row["concentration_mg_l"]) == pytest.approx(first_dose)]
    assert matching
    assert float(matching[0]["log10_cfu_ml"]) == pytest.approx(first_log_cfu / math.log(10.0), rel=CLOSED_FORM)
    assert float(matching[0]["time_h"]) == pytest.approx(first_time)
