"""Regoes pharmacodynamics + density-dependent logistic growth, in pure Python.

Model (as published and as documented by the project)
----------------------------------------------------
Net growth rate for a single drug at concentration ``C`` (mg/L):

    q(C) = (C / zMIC) ** kappa
    psi(C) = psiMax - (psiMax - psiMin) * q / (q - psiMin/psiMax)

with ``psi(0) = psiMax`` and ``psi(zMIC) = 0``.

Population dynamics for a constant exposure over ``dt`` hours, with
``N`` in CFU/mL and ``K`` the carrying capacity:

    psi > 0 :  dN/dt = ln(10) * psi * N * (1 - N/K)
               solved in the N/K fraction:  df/dt = ln(10) * psi * f * (1 - f)
               f(t) = f0 e^{rt} / (1 + f0 (e^{rt} - 1)),  r = ln(10) * psi
    psi <= 0:  d log10(N)/dt = psi        (no density term, by design)

Why the negative branch omits ``1 - N/K``
-----------------------------------------
The project's stated semantics are that the density factor applies only to
positive net growth. Multiplying a decline by ``(1 - N/K)`` would make the
decline stop as ``N -> K``, which is not the intended model. This module
implements the documented behaviour and a test asserts it.

Numerical note
--------------
The textbook form above overflows for large ``(C/zMIC)**kappa``. The project
evaluates an algebraically identical log-space form:

    a = kappa * ln(C/zMIC) - ln(-psiMin/psiMax)
    w = sigmoid(a)
    psi = psiMax * (1 - w) + psiMin * w

Both are implemented. The log-space form is the one used for extreme
concentrations; the benchmark asserts the two agree wherever the textbook form
is still finite.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

from .registry import DrugParameters, GrowthModelParameters

LN10 = math.log(10.0)
ZERO_TOLERANCE = 1e-14


def _sigmoid(value: float) -> float:
    if value >= 0.0:
        return 1.0 / (1.0 + math.exp(-value))
    exponent = math.exp(value)
    return exponent / (1.0 + exponent)


def net_growth_rate(
    concentration_mg_per_l: float,
    drug: DrugParameters,
    psi_max_log10_per_h: float,
) -> float:
    """``psi(C)`` using the textbook algebraic form.

    Raises ``OverflowError`` for concentrations so large that ``q`` is not
    representable; callers that need the whole range should use
    :func:`net_growth_rate_log_space`.
    """

    if concentration_mg_per_l < 0:
        raise ValueError("Concentration must be non-negative.")
    if concentration_mg_per_l == 0.0:
        return psi_max_log10_per_h

    q = (concentration_mg_per_l / drug.z_mic_mg_per_l) ** drug.hill_kappa
    denominator = q - drug.psi_min_log10_per_h / psi_max_log10_per_h
    rate = psi_max_log10_per_h - (psi_max_log10_per_h - drug.psi_min_log10_per_h) * (
        q / denominator
    )
    return 0.0 if abs(rate) < ZERO_TOLERANCE else rate


def net_growth_rate_log_space(
    concentration_mg_per_l: float,
    drug: DrugParameters,
    psi_max_log10_per_h: float,
) -> float:
    """Overflow-free evaluation of the same function."""

    if concentration_mg_per_l < 0:
        raise ValueError("Concentration must be non-negative.")
    if concentration_mg_per_l == 0.0:
        return psi_max_log10_per_h

    log_power = drug.hill_kappa * math.log(
        concentration_mg_per_l / drug.z_mic_mg_per_l
    )
    log_q = math.log(-drug.psi_min_log10_per_h / psi_max_log10_per_h)
    effect_fraction = _sigmoid(log_power - log_q)
    rate = psi_max_log10_per_h * (1.0 - effect_fraction) + (
        drug.psi_min_log10_per_h * effect_fraction
    )
    return 0.0 if abs(rate) < ZERO_TOLERANCE else rate


def advance_population(
    log10_population: float,
    net_growth_log10_per_h: float,
    duration_hours: float,
    carrying_capacity_log10: float,
) -> float:
    """Advance ``log10(N)`` by ``duration_hours`` at constant exposure."""

    if duration_hours < 0:
        raise ValueError("duration_hours must be non-negative.")
    if log10_population > carrying_capacity_log10:
        raise ValueError("Population density cannot start above carrying capacity.")
    if duration_hours == 0.0 or net_growth_log10_per_h == 0.0:
        return log10_population

    if net_growth_log10_per_h < 0.0:
        return log10_population + net_growth_log10_per_h * duration_hours

    fraction0 = 10.0 ** (log10_population - carrying_capacity_log10)
    exponent = LN10 * net_growth_log10_per_h * duration_hours
    # Written with expm1 so that short intervals do not lose the increment to
    # cancellation when f0 * (exp(exponent) - 1) is small.
    denominator = 1.0 + fraction0 * math.expm1(exponent)
    fraction = fraction0 * math.exp(exponent) / denominator
    fraction = min(1.0, fraction)
    return carrying_capacity_log10 + math.log10(fraction)


def advance_population_log_odds(
    log10_population: float,
    net_growth_log10_per_h: float,
    duration_hours: float,
    carrying_capacity_log10: float,
) -> float:
    """Same advance evaluated in log-odds coordinates.

    Kept as a second, algebraically independent route so the fraction form and
    the log-odds form can be cross-checked against each other and against the
    JavaScript implementation (which uses log-odds).
    """

    if duration_hours == 0.0 or net_growth_log10_per_h == 0.0:
        return log10_population
    if net_growth_log10_per_h < 0.0:
        return log10_population + net_growth_log10_per_h * duration_hours
    if log10_population == carrying_capacity_log10:
        return carrying_capacity_log10

    natural_log_fraction = LN10 * (log10_population - carrying_capacity_log10)
    log_one_minus_fraction = math.log(-math.expm1(natural_log_fraction))
    initial_log_odds = natural_log_fraction - log_one_minus_fraction
    final_log_odds = initial_log_odds + LN10 * net_growth_log10_per_h * duration_hours
    # softplus(-x) without overflow
    argument = -final_log_odds
    softplus = argument if argument > 36 else math.log1p(math.exp(argument))
    final_natural_log_fraction = -softplus
    result = carrying_capacity_log10 + final_natural_log_fraction / LN10
    return min(carrying_capacity_log10, result)


def ode_derivative(
    log10_population: float,
    net_growth_log10_per_h: float,
    carrying_capacity_log10: float,
) -> float:
    """Right-hand side of the ODE in log10 units, for independent integration."""

    if net_growth_log10_per_h <= 0.0:
        return net_growth_log10_per_h
    fraction = 10.0 ** (log10_population - carrying_capacity_log10)
    return net_growth_log10_per_h * (1.0 - fraction)


@dataclass(frozen=True)
class Segment:
    """One constant-exposure interval, half-open ``[start, end)`` in hours."""

    start_hours: float
    end_hours: float
    concentration_mg_per_l: float

    def __post_init__(self) -> None:
        if not self.end_hours > self.start_hours:
            raise ValueError("Segment end must be greater than start.")


def simulate_piecewise(
    segments: Sequence[Segment],
    sample_times: Iterable[float],
    initial_log10_population: float,
    parameters: GrowthModelParameters,
    drug: DrugParameters | None = None,
) -> list[dict]:
    """Simulate a piecewise-constant exposure and sample at exact times.

    Boundaries are right-continuous for the reported concentration and growth
    rate: the row at ``t == segment.start`` reports the *new* exposure while the
    population state stays continuous. This mirrors the documented semantics.
    """

    if not segments:
        raise ValueError("At least one segment is required.")
    for previous, current in zip(segments, segments[1:]):
        if abs(previous.end_hours - current.start_hours) > 1e-12:
            raise ValueError("Segments must be contiguous and non-overlapping.")

    carrying = parameters.carrying_capacity_log10
    start_hours = segments[0].start_hours

    def exposure_at(time_hours: float) -> Segment:
        for segment in segments:
            if segment.start_hours - 1e-12 <= time_hours < segment.end_hours:
                return segment
        return segments[-1]

    def rate_for(segment: Segment) -> float:
        if drug is None or segment.concentration_mg_per_l == 0.0:
            return parameters.psi_max_log10_per_h
        return net_growth_rate_log_space(
            segment.concentration_mg_per_l, drug, parameters.psi_max_log10_per_h
        )

    rows: list[dict] = []
    state = initial_log10_population
    cursor = start_hours
    for target in sample_times:
        if target < start_hours - 1e-12:
            raise ValueError("Sample times cannot precede the protocol start.")
        while cursor < target - 1e-12:
            segment = exposure_at(cursor)
            stop = min(target, segment.end_hours)
            if stop > cursor:
                state = advance_population(
                    state, rate_for(segment), stop - cursor, carrying
                )
                cursor = stop
        segment = exposure_at(target)
        rows.append(
            {
                "timeHours": target,
                "concentrationMgPerL": segment.concentration_mg_per_l,
                "netGrowthLog10PerHour": rate_for(segment),
                "log10PopulationDensity": state,
            }
        )
    return rows


def no_drug_growth_curve(
    times_hours: Sequence[float],
    initial_log10_population: float,
    parameters: GrowthModelParameters,
) -> list[float]:
    """Closed-form ``log10(N(t))`` for untreated logistic growth from ``t = 0``.

    ``log10 N(t) = K + log10( f0 e^{rt} / (1 + f0 (e^{rt} - 1)) )``
    with ``f0 = N0/K`` and ``r = ln(10) * psiMax``.
    """

    carrying = parameters.carrying_capacity_log10
    rate = LN10 * parameters.psi_max_log10_per_h
    fraction0 = 10.0 ** (initial_log10_population - carrying)
    values = []
    for time_hours in times_hours:
        exponent = rate * time_hours
        denominator = 1.0 + fraction0 * math.expm1(exponent)
        fraction = fraction0 * math.exp(exponent) / denominator
        values.append(carrying + math.log10(min(1.0, fraction)))
    return values
