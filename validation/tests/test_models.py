"""Dynamical model: defining points, branches, invariants, composition."""

from __future__ import annotations

import math

import numpy as np
import pytest

from validation.models.regoes_logistic import (
    Segment,
    advance_population,
    advance_population_log_odds,
    net_growth_rate,
    net_growth_rate_log_space,
    no_drug_growth_curve,
    ode_derivative,
    simulate_piecewise,
)
from validation.models.registry import load_growth_model_parameters
from validation.tests._tol import (
    CLOSED_FORM,
    CROSS_PLATFORM_SERIALIZATION,
    EXACT,
    OPTIMIZER,
    TIGHT,
)

PARAMETERS = load_growth_model_parameters()
DRUG = PARAMETERS.drug("ciprofloxacin")
CARRYING = PARAMETERS.carrying_capacity_log10
PSI_MAX = PARAMETERS.psi_max_log10_per_h


def test_psi_at_zero_is_psi_max():
    assert net_growth_rate_log_space(0.0, DRUG, PSI_MAX) == PSI_MAX


def test_psi_at_zmic_is_zero():
    assert abs(net_growth_rate_log_space(DRUG.z_mic_mg_per_l, DRUG, PSI_MAX)) < 1e-12


def test_psi_approaches_psi_min():
    value = net_growth_rate_log_space(1e9 * DRUG.z_mic_mg_per_l, DRUG, PSI_MAX)
    assert value == pytest.approx(DRUG.psi_min_log10_per_h, abs=OPTIMIZER)


def test_psi_is_monotone_decreasing():
    grid = np.logspace(-3, 3, 200) * DRUG.z_mic_mg_per_l
    values = [net_growth_rate_log_space(value, DRUG, PSI_MAX) for value in grid]
    assert all(later <= earlier + 1e-12 for earlier, later in zip(values, values[1:]))


def test_textbook_and_log_space_forms_agree():
    for multiple in (0.01, 0.5, 1.0, 2.0, 10.0, 100.0):
        concentration = multiple * DRUG.z_mic_mg_per_l
        assert net_growth_rate(concentration, DRUG, PSI_MAX) == pytest.approx(
            net_growth_rate_log_space(concentration, DRUG, PSI_MAX), rel=CLOSED_FORM, abs=EXACT
        )


def test_negative_concentration_rejected():
    with pytest.raises(ValueError):
        net_growth_rate_log_space(-1.0, DRUG, PSI_MAX)


def test_zero_duration_and_zero_rate_are_identity():
    assert advance_population(5.0, 0.4, 0.0, CARRYING) == 5.0
    assert advance_population(5.0, 0.0, 3.0, CARRYING) == 5.0


def test_population_above_capacity_rejected():
    with pytest.raises(ValueError):
        advance_population(CARRYING + 0.1, 0.4, 1.0, CARRYING)


def test_positive_growth_saturates_at_capacity():
    result = advance_population(8.99, 0.43, 500.0, CARRYING)
    assert result <= CARRYING + 1e-12
    assert result == pytest.approx(CARRYING, abs=OPTIMIZER)


def test_negative_branch_has_no_density_term():
    """A decline must not be slowed by the density factor at N = K."""

    expected = CARRYING - 2.0 * 1.5
    assert advance_population(CARRYING, -2.0, 1.5, CARRYING) == pytest.approx(expected)


def test_fraction_and_log_odds_forms_agree():
    for initial in (1.0, 4.5, 7.0, 8.9):
        for duration in (1e-6, 0.1, 2.0, 12.0):
            assert advance_population(initial, PSI_MAX, duration, CARRYING) == pytest.approx(
                advance_population_log_odds(initial, PSI_MAX, duration, CARRYING),
                abs=TIGHT,
            )


def test_compositional_invariance():
    single = advance_population(4.5, 0.3, 6.0, CARRYING)
    state = 4.5
    for _ in range(24):
        state = advance_population(state, 0.3, 0.25, CARRYING)
    assert state == pytest.approx(single, abs=CROSS_PLATFORM_SERIALIZATION)


def test_closed_form_matches_single_segment_simulation():
    times = np.arange(0.0, 22.5, 0.5)
    closed = no_drug_growth_curve(times, 4.6197, PARAMETERS)
    rows = simulate_piecewise([Segment(0.0, 22.0, 0.0)], times, 4.6197, PARAMETERS)
    for expected, row in zip(closed, rows):
        assert expected == pytest.approx(row["log10PopulationDensity"], abs=TIGHT)


def test_boundary_state_continuous_exposure_right_continuous():
    segments = [Segment(0.0, 1.0, 0.0), Segment(1.0, 2.0, 4.0 * DRUG.z_mic_mg_per_l)]
    rows = simulate_piecewise(segments, [1.0 - 1e-9, 1.0], 6.0, PARAMETERS, DRUG)
    left_limit = advance_population(6.0, PSI_MAX, 1.0, CARRYING)
    assert rows[1]["log10PopulationDensity"] == pytest.approx(left_limit, abs=CROSS_PLATFORM_SERIALIZATION)
    assert rows[1]["concentrationMgPerL"] == pytest.approx(4.0 * DRUG.z_mic_mg_per_l)
    expected_rate = net_growth_rate_log_space(4.0 * DRUG.z_mic_mg_per_l, DRUG, PSI_MAX)
    assert rows[1]["netGrowthLog10PerHour"] == pytest.approx(expected_rate)


def test_segments_must_be_contiguous():
    segments = [Segment(0.0, 1.0, 0.0), Segment(1.5, 2.0, 0.0)]
    with pytest.raises(ValueError):
        simulate_piecewise(segments, [0.5], 5.0, PARAMETERS)


def test_ode_derivative_matches_finite_difference():
    rate = 0.35
    state = 4.2
    step = 1e-6
    numeric = (advance_population(state, rate, step, CARRYING) - state) / step
    assert ode_derivative(state, rate, CARRYING) == pytest.approx(numeric, rel=OPTIMIZER)


def test_analytic_matches_ode_integration():
    from scipy.integrate import solve_ivp

    rate = 0.35
    analytic = advance_population(3.0, rate, 6.0, CARRYING)
    solution = solve_ivp(
        lambda _t, y: ode_derivative(float(y[0]), rate, CARRYING),
        (0.0, 6.0),
        [3.0],
        method="DOP853",
        rtol=1e-12,
        atol=1e-14,
    )
    assert analytic == pytest.approx(float(solution.y[0, -1]), abs=CROSS_PLATFORM_SERIALIZATION)


def test_no_drug_curve_starts_at_initial_density():
    values = no_drug_growth_curve([0.0], 4.2, PARAMETERS)
    assert values[0] == pytest.approx(4.2, abs=CLOSED_FORM)


def test_growth_rate_scales_with_doubling_time():
    expected = math.log10(2) / (PARAMETERS.doubling_time_minutes / 60.0)
    assert PSI_MAX == pytest.approx(expected, rel=EXACT)
