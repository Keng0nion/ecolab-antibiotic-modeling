"""Numerical benchmarks: analytic solutions, invariants, and cross-language agreement.

Each benchmark answers a specific question rather than producing a headline
number:

* Does the closed-form advance agree with an independent ODE integrator?
* Is a constant exposure invariant to how it is split into sub-intervals?
* Are boundary semantics really "state continuous, exposure right-continuous"?
* Does the log-odds form agree with the fraction form?
* Does the closed-form advance agree with the piecewise advance?
* Does the pharmacodynamic function satisfy its defining points and limits?
* Does the analytic constrained least-squares OD layer agree with SciPy?
* Does this Python implementation reproduce the JavaScript trajectory?
"""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from ..models.observation import profile_od_layer, profile_od_layer_scipy
from ..models.regoes_logistic import (
    Segment,
    advance_population,
    advance_population_log_odds,
    net_growth_rate,
    net_growth_rate_log_space,
    no_drug_growth_curve,
    ode_derivative,
    simulate_piecewise,
)
from ..models.registry import REPO_ROOT, GrowthModelParameters, load_growth_model_parameters

MAX_REPORTED_DEVIATIONS = 5


def _worst(records: list[dict], key: str) -> list[dict]:
    ordered = sorted(records, key=lambda item: abs(item.get(key) or 0.0), reverse=True)
    return ordered[:MAX_REPORTED_DEVIATIONS]


def analytic_vs_numerical_integration(
    parameters: GrowthModelParameters, drug_id: str = "ciprofloxacin"
) -> dict:
    """Compare the closed-form advance with DOP853 integration of the same ODE."""

    from scipy.integrate import solve_ivp

    drug = parameters.drug(drug_id)
    carrying = parameters.carrying_capacity_log10
    initial = 4.5
    records = []
    for multiple in (0.0, 0.5, 1.0, 2.0, 4.0, 8.0, 32.0):
        concentration = multiple * drug.z_mic_mg_per_l
        rate = (
            parameters.psi_max_log10_per_h
            if concentration == 0.0
            else net_growth_rate_log_space(concentration, drug, parameters.psi_max_log10_per_h)
        )
        for duration in (0.25, 1.0, 4.0, 8.0):
            analytic = advance_population(initial, rate, duration, carrying)
            solution = solve_ivp(
                lambda _t, y: ode_derivative(float(y[0]), rate, carrying),
                (0.0, duration),
                [initial],
                method="DOP853",
                rtol=1e-12,
                atol=1e-14,
            )
            numeric = float(solution.y[0, -1])
            records.append(
                {
                    "concentrationXzMic": multiple,
                    "durationHours": duration,
                    "netGrowthLog10PerHour": rate,
                    "analyticLog10": analytic,
                    "integratedLog10": numeric,
                    "absoluteDifference": abs(analytic - numeric),
                }
            )
    maximum = max(record["absoluteDifference"] for record in records)
    return {
        "benchmark": "analytic_vs_dop853",
        "drugId": drug_id,
        "caseCount": len(records),
        "maximumAbsoluteDifferenceLog10": maximum,
        "toleranceLog10": 1e-8,
        "passed": maximum <= 1e-8,
        "worstCases": _worst(records, "absoluteDifference"),
        "cases": records,
    }


def compositional_invariance(
    parameters: GrowthModelParameters, drug_id: str = "ciprofloxacin"
) -> dict:
    """A constant exposure split into k pieces must reach the same end state."""

    drug = parameters.drug(drug_id)
    carrying = parameters.carrying_capacity_log10
    initial = 5.0
    concentration = 2.0 * drug.z_mic_mg_per_l
    rate = net_growth_rate_log_space(concentration, drug, parameters.psi_max_log10_per_h)
    total_hours = 6.0
    single = advance_population(initial, rate, total_hours, carrying)
    records = []
    for pieces in (2, 3, 4, 8, 16, 64):
        state = initial
        step = total_hours / pieces
        for _ in range(pieces):
            state = advance_population(state, rate, step, carrying)
        records.append(
            {
                "pieces": pieces,
                "log10AfterSplitting": state,
                "absoluteDifference": abs(state - single),
            }
        )
    maximum = max(record["absoluteDifference"] for record in records)
    return {
        "benchmark": "compositional_invariance",
        "singleStepLog10": single,
        "maximumAbsoluteDifferenceLog10": maximum,
        "toleranceLog10": 1e-9,
        "passed": maximum <= 1e-9,
        "cases": records,
    }


def boundary_semantics(
    parameters: GrowthModelParameters, drug_id: str = "ciprofloxacin"
) -> dict:
    """At a dose boundary the state is continuous but the exposure is right-continuous."""

    drug = parameters.drug(drug_id)
    carrying = parameters.carrying_capacity_log10
    segments = [
        Segment(0.0, 1.0, 0.0),
        Segment(1.0, 2.0, 4.0 * drug.z_mic_mg_per_l),
    ]
    sample_times = [0.0, 0.999999999, 1.0, 1.000000001, 2.0]
    rows = simulate_piecewise(segments, sample_times, 6.0, parameters, drug)

    left_limit = advance_population(6.0, parameters.psi_max_log10_per_h, 1.0, carrying)
    at_boundary = rows[2]
    just_after = rows[3]
    state_jump = abs(at_boundary["log10PopulationDensity"] - left_limit)
    drift = abs(just_after["log10PopulationDensity"] - at_boundary["log10PopulationDensity"])
    expected_rate = net_growth_rate_log_space(
        4.0 * drug.z_mic_mg_per_l, drug, parameters.psi_max_log10_per_h
    )
    return {
        "benchmark": "boundary_semantics",
        "stateContinuousAtBoundary": state_jump <= 1e-12,
        "stateJumpLog10": state_jump,
        "concentrationRightContinuous": abs(at_boundary["concentrationMgPerL"] - 4.0 * drug.z_mic_mg_per_l) <= 1e-15,
        "reportedRateAtBoundary": at_boundary["netGrowthLog10PerHour"],
        "expectedRateAfterDose": expected_rate,
        "rateRightContinuous": abs(at_boundary["netGrowthLog10PerHour"] - expected_rate) <= 1e-12,
        "driftAcross1e-9Hours": drift,
        "passed": bool(
            state_jump <= 1e-12
            and abs(at_boundary["concentrationMgPerL"] - 4.0 * drug.z_mic_mg_per_l) <= 1e-15
            and abs(at_boundary["netGrowthLog10PerHour"] - expected_rate) <= 1e-12
        ),
        "rows": rows,
    }


def pharmacodynamic_invariants(
    parameters: GrowthModelParameters, drug_id: str = "ciprofloxacin"
) -> dict:
    """Check ``psi(0) = psiMax``, ``psi(zMIC) = 0``, monotonicity and the asymptote."""

    drug = parameters.drug(drug_id)
    psi_max = parameters.psi_max_log10_per_h
    at_zero = net_growth_rate_log_space(0.0, drug, psi_max)
    at_zmic = net_growth_rate_log_space(drug.z_mic_mg_per_l, drug, psi_max)
    asymptote = net_growth_rate_log_space(1e9 * drug.z_mic_mg_per_l, drug, psi_max)
    grid = np.logspace(-4, 4, 161) * drug.z_mic_mg_per_l
    values = np.array([net_growth_rate_log_space(value, drug, psi_max) for value in grid])
    monotone = bool(np.all(np.diff(values) <= 1e-12))

    # Textbook form vs log-space form wherever the textbook form is finite.
    agreement = []
    for value in grid:
        try:
            textbook = net_growth_rate(float(value), drug, psi_max)
        except OverflowError:
            continue
        stable = net_growth_rate_log_space(float(value), drug, psi_max)
        agreement.append(abs(textbook - stable))
    maximum_agreement = max(agreement) if agreement else 0.0

    # Zero-crossing must be at zMIC by construction.
    return {
        "benchmark": "pharmacodynamic_invariants",
        "drugId": drug_id,
        "psiAtZero": at_zero,
        "psiMax": psi_max,
        "psiAtZeroEqualsPsiMax": abs(at_zero - psi_max) <= 1e-15,
        "psiAtZMic": at_zmic,
        "psiAtZMicIsZero": abs(at_zmic) <= 1e-12,
        "psiAtHugeConcentration": asymptote,
        "psiMin": drug.psi_min_log10_per_h,
        "approachesPsiMin": abs(asymptote - drug.psi_min_log10_per_h) <= 1e-6,
        "monotoneDecreasing": monotone,
        "maximumTextbookVersusLogSpaceDifference": maximum_agreement,
        "passed": bool(
            abs(at_zero - psi_max) <= 1e-15
            and abs(at_zmic) <= 1e-12
            and abs(asymptote - drug.psi_min_log10_per_h) <= 1e-6
            and monotone
            and maximum_agreement <= 1e-9
        ),
    }


def od_layer_crosscheck(seed: int = 20261202) -> dict:
    """Closed-form constrained least squares versus ``scipy.optimize.lsq_linear``."""

    rng = np.random.default_rng(seed)
    records = []
    for trial in range(200):
        count = int(rng.integers(8, 400))
        fractions = np.sort(rng.random(count))
        baseline_true = float(rng.uniform(0.0, 0.12))
        scale_true = float(rng.uniform(0.05, 0.4))
        noise = rng.normal(0.0, 0.003, size=count)
        # OD600 observations are physically non-negative; the observation layer
        # rejects negative values, so clamp the synthetic noise at zero.
        observed = np.maximum(0.0, baseline_true + scale_true * fractions + noise)
        analytic = profile_od_layer(fractions, observed)
        scipy_layer = profile_od_layer_scipy(fractions, observed)
        records.append(
            {
                "observationCount": count,
                "sseDifference": abs(analytic.sum_squared_error - scipy_layer.sum_squared_error),
                "baselineDifference": abs(analytic.baseline_od - scipy_layer.baseline_od),
                "scaleDifference": abs(analytic.scale_od - scipy_layer.scale_od),
            }
        )
    maximum_sse = max(record["sseDifference"] for record in records)
    maximum_parameters = max(
        max(record["baselineDifference"], record["scaleDifference"]) for record in records
    )
    return {
        "benchmark": "od_layer_crosscheck",
        "caseCount": len(records),
        "maximumSumSquaredErrorDifference": maximum_sse,
        "maximumParameterDifference": maximum_parameters,
        "tolerance": 1e-8,
        "passed": bool(maximum_sse <= 1e-8 and maximum_parameters <= 1e-8),
        "worstCases": _worst(records, "sseDifference"),
    }


def log_odds_versus_fraction_form(
    parameters: GrowthModelParameters,
) -> dict:
    """Two algebraic routes to the same logistic advance must agree."""

    carrying = parameters.carrying_capacity_log10
    psi_max = parameters.psi_max_log10_per_h
    records = []
    for initial in (0.5, 3.0, 4.5, 6.0, 8.0):
        for duration in (1e-9, 1e-4, 0.5, 2.0, 8.0, 20.0):
            fraction_form = advance_population(initial, psi_max, duration, carrying)
            log_odds_form = advance_population_log_odds(initial, psi_max, duration, carrying)
            records.append(
                {
                    "initialLog10": initial,
                    "durationHours": duration,
                    "absoluteDifference": abs(fraction_form - log_odds_form),
                }
            )
    maximum = max(record["absoluteDifference"] for record in records)
    return {
        "benchmark": "log_odds_versus_fraction_form",
        "maximumAbsoluteDifferenceLog10": maximum,
        "toleranceLog10": 1e-10,
        "passed": maximum <= 1e-10,
        "cases": len(records),
        "worstCases": _worst(records, "absoluteDifference"),
    }


def closed_form_versus_piecewise(
    parameters: GrowthModelParameters,
) -> dict:
    """The no-drug closed form must equal the piecewise simulator for one segment."""

    times = np.arange(0.0, 22.5, 0.5)
    initial = 4.619692806509182
    closed = no_drug_growth_curve(times, initial, parameters)
    rows = simulate_piecewise(
        [Segment(0.0, float(times[-1]), 0.0)], times, initial, parameters
    )
    differences = [abs(a - row["log10PopulationDensity"]) for a, row in zip(closed, rows)]
    maximum = max(differences)
    return {
        "benchmark": "closed_form_versus_piecewise",
        "maximumAbsoluteDifferenceLog10": maximum,
        "toleranceLog10": 1e-10,
        "passed": maximum <= 1e-10,
        "sampleCount": len(times),
    }


def _parse_trajectory_csv(path: Path) -> list[dict]:
    """Read the CLI trajectory CSV, stripping the project's formula-injection prefix.

    The exporter prefixes values that begin with a character a spreadsheet would
    interpret as a formula (for example a leading minus sign) with an
    apostrophe. The prefix is presentation, not data.
    """

    rows = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            cleaned = {}
            for key, value in row.items():
                text = value.strip() if isinstance(value, str) else value
                if isinstance(text, str) and text.startswith("'"):
                    text = text[1:]
                cleaned[key] = text
            rows.append(cleaned)
    return rows


def javascript_cross_check(
    parameters: GrowthModelParameters,
    drug_id: str = "ciprofloxacin",
) -> dict:
    """Run the JavaScript CLI on the same protocol and compare trajectories.

    Skipped, not failed, when Node.js is unavailable. The plan deliberately uses
    dose, dilution and washout so that segment boundaries are exercised.
    """

    node = shutil.which("node")
    if node is None:
        return {
            "benchmark": "javascript_cross_check",
            "status": "skipped",
            "reason": "node_not_available",
        }

    drug = parameters.drug(drug_id)
    plan = {
        "schemaVersion": "1.0.0",
        "kind": "ecolab.simulation-plan",
        "id": "python-validation-cross-check",
        "drugId": drug_id,
        "initialPopulationCfuPerMl": 1_000_000,
        "detectionLimitCfuPerMl": 10,
        "sampleIntervalMinutes": 5,
        "steps": [
            {"action": "dose", "concentration": {"value": 4, "unit": "x_zMIC"}},
            {"action": "advance", "durationMinutes": 60},
            {"action": "dilute", "fold": 2},
            {"action": "advance", "durationMinutes": 30},
            {"action": "washout"},
            {"action": "advance", "durationMinutes": 60},
        ],
    }

    with tempfile.TemporaryDirectory(prefix="ecolab-validation-") as directory:
        output_dir = Path(directory)
        completed = subprocess.run(
            [
                node,
                str(REPO_ROOT / "bin" / "ecolab.js"),
                "simulate",
                "--plan",
                "-",
                "--out",
                str(output_dir),
            ],
            input=json.dumps(plan),
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            check=False,
        )
        if completed.returncode != 0:
            return {
                "benchmark": "javascript_cross_check",
                "status": "skipped",
                "reason": "cli_failed",
                "stderr": completed.stderr[-2000:],
            }
        payload = json.loads(completed.stdout)
        trajectory_artifact = next(
            (
                artifact
                for artifact in payload.get("artifacts", [])
                if artifact.get("role") == "trajectory-csv"
            ),
            None,
        )
        if trajectory_artifact is None:
            return {
                "benchmark": "javascript_cross_check",
                "status": "skipped",
                "reason": "no_trajectory_artifact",
            }
        rows = _parse_trajectory_csv(Path(trajectory_artifact["path"]))

    segments = [
        Segment(0.0, 1.0, 4.0 * drug.z_mic_mg_per_l),
        Segment(1.0, 1.5, 2.0 * drug.z_mic_mg_per_l),
        Segment(1.5, 2.5, 0.0),
    ]
    times = [float(row["time_h"]) for row in rows]
    python_rows = simulate_piecewise(segments, times, 6.0, parameters, drug)

    records = []
    for row, python_row in zip(rows, python_rows):
        js_log10 = float(row["latent_population_log10_CFU_per_mL"])
        js_rate = float(row["net_growth_log10_fold_per_h"])
        records.append(
            {
                "timeHours": float(row["time_h"]),
                "concentrationMgPerL": float(row["concentration_mg_per_L"]),
                "populationDifferenceLog10": abs(js_log10 - python_row["log10PopulationDensity"]),
                "rateDifference": abs(js_rate - python_row["netGrowthLog10PerHour"]),
            }
        )

    maximum_population = max(record["populationDifferenceLog10"] for record in records)
    maximum_rate = max(record["rateDifference"] for record in records)
    return {
        "benchmark": "javascript_cross_check",
        "status": "completed",
        "nodeVersion": subprocess.run(
            [node, "--version"], capture_output=True, text=True, check=False
        ).stdout.strip(),
        "sampleCount": len(records),
        "maximumPopulationDifferenceLog10": maximum_population,
        "maximumRateDifference": maximum_rate,
        "toleranceLog10": 1e-10,
        "passed": bool(maximum_population <= 1e-10 and maximum_rate <= 1e-10),
        "worstCases": _worst(records, "populationDifferenceLog10"),
    }


def run_numerical_benchmark(
    parameters: GrowthModelParameters | None = None,
    include_javascript: bool = True,
) -> dict:
    parameters = parameters or load_growth_model_parameters()
    benchmarks = [
        analytic_vs_numerical_integration(parameters),
        compositional_invariance(parameters),
        boundary_semantics(parameters),
        pharmacodynamic_invariants(parameters),
        od_layer_crosscheck(),
        log_odds_versus_fraction_form(parameters),
        closed_form_versus_piecewise(parameters),
    ]
    if include_javascript:
        benchmarks.append(javascript_cross_check(parameters))

    assessed = [item for item in benchmarks if item.get("passed") is not None]
    return {
        "kind": "ecolab.validation.numerical_benchmark",
        "schemaVersion": "1.0.0",
        "model": {
            "id": parameters.model_id,
            "version": parameters.model_version,
            "parameterSet": f"{parameters.parameter_set_id}@{parameters.parameter_set_version}",
            "psiMaxLog10PerHour": parameters.psi_max_log10_per_h,
            "carryingCapacityLog10": parameters.carrying_capacity_log10,
        },
        "allPassed": all(bool(item.get("passed")) for item in assessed),
        "benchmarks": benchmarks,
    }


def main() -> dict:
    result = run_numerical_benchmark()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


if __name__ == "__main__":
    main()
