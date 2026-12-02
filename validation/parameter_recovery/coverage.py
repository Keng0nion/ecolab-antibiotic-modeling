"""Coverage calibration of the 95% profile-likelihood interval.

Why this stage exists
---------------------
The asymptotic reference for a one-degree-of-freedom likelihood ratio is
``chi2(0.95, df=1) = 3.841``. With a finite sample the statistic is slightly
heavier tailed, so a nominal 95% profile interval built on that quantile
under-covers. This stage measures the gap instead of asserting it away, and it
does so on two disjoint sets of simulated data:

* a **calibration** set, used only to estimate the finite-sample threshold;
* a **validation** set with independent seeds, used to report coverage.

Reusing one set for both would make the reported coverage circular. The split is
the reason the calibrated number below is evidence rather than arithmetic.

Three thresholds are compared on the same validation data:

``asymptotic``   0.5 * chi2(0.95, 1) = 1.9207 (the project's default)
``finite-sample`` 0.5 * F(0.95; 1, n - p), the exact Gaussian reference
``calibrated``   0.5 * empirical 95th percentile of the likelihood ratio at truth

Coverage is counted with one-sided intervals handled correctly: a profile that
is still below the threshold at a parameter bound is *open* on that side, and
the interval is then unbounded there rather than empty. Treating such an
interval as a miss is a reporting error that biases coverage downward.
"""

from __future__ import annotations

import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from ..datasets.synthetic import generate_latent_od_dataset
from ..models.observation import profile_od_layer
from ..models.profile import (
    DEFAULT_ESTIMATED_PARAMETER_COUNT,
    DEFAULT_LATENT_BOUNDS,
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PROFILE_THRESHOLD_95,
    PSI_MAX,
    _optimize_free,
    bartlett_threshold,
    calibrated_threshold,
    fit_latent_growth,
    finite_sample_threshold,
    gaussian_profile_nll,
    latent_fractions_at,
    profile_latent_model,
)
from ..models.registry import load_growth_model_parameters

#: Six truth settings spanning slow to fast untreated growth. Initial densities
#: are chosen so that every curve stays inside the OD range the model covers.
COVERAGE_TRUTHS: tuple[tuple[float, float], ...] = (
    (0.25, 5.30),
    (0.30, 5.20),
    (0.43, 4.62),
    (0.50, 4.40),
    (0.60, 3.80),
    (0.70, 3.55),
)

#: Three observation-noise levels spanning the observed residual scale.
COVERAGE_NOISES: tuple[float, ...] = (0.004, 0.008, 0.012)

COVERAGE_REPLICATES = 200

#: Replicate counts at which coverage is re-reported, to show how the estimate
#: settles as the simulation grows. 540 datasets (18 cells x 30) give a standard
#: error near one percentage point, which is too coarse to certify a 5% nominal
#: level; the larger rungs are what make the headline number conclusive.
POWER_LEVELS: tuple[int, ...] = (30, 60, 100, 200)

CALIBRATION_SEED = 90261202
VALIDATION_SEED = 20261202

THRESHOLD_MODES = ("asymptotic", "finiteSample", "bartlett")


@dataclass(frozen=True)
class CoverageCell:
    truth_index: int
    noise_index: int
    replicate: int
    seed: int

    @property
    def truth(self) -> dict[str, float]:
        psi, n0 = COVERAGE_TRUTHS[self.truth_index]
        return {PSI_MAX: psi, LOG10_N0: n0}

    @property
    def noise(self) -> float:
        return COVERAGE_NOISES[self.noise_index]


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float | None, float | None]:
    """Wilson score interval for a binomial proportion."""

    if total <= 0:
        return (None, None)
    proportion = successes / total
    denominator = 1.0 + z * z / total
    centre = (proportion + z * z / (2 * total)) / denominator
    half = z * math.sqrt(proportion * (1 - proportion) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, centre - half), min(1.0, centre + half))


def _cells(replicates: int, seed: int) -> list[CoverageCell]:
    return [
        CoverageCell(truth_index, noise_index, replicate, seed + 100003 * truth_index + 1009 * noise_index + replicate)
        for truth_index in range(len(COVERAGE_TRUTHS))
        for noise_index in range(len(COVERAGE_NOISES))
        for replicate in range(replicates)
    ]


def _prepare(cell: CoverageCell, parameters):
    dataset = generate_latent_od_dataset(
        parameters,
        cell.truth[PSI_MAX],
        cell.truth[LOG10_N0],
        0.0827,
        0.2463,
        unit_count=8,
        noise_sigma_od=cell.noise,
        seed=cell.seed,
    )
    fit = fit_latent_growth(
        dataset.times_hours, dataset.observed_od, dataset.unit_ids, parameters,
        bounds=DEFAULT_LATENT_BOUNDS,
    )
    return dataset, fit


def _likelihood_ratio_at_truth(cell: CoverageCell) -> dict:
    """``2 * (nll(truth) - nll(mle))`` with the other latent parameter re-optimized."""

    parameters = load_growth_model_parameters()
    carrying = parameters.carrying_capacity_log10
    dataset, fit = _prepare(cell, parameters)
    times, values = dataset.times_hours, dataset.observed_od
    count = values.size
    nll_mle = gaussian_profile_nll(fit["sumSquaredError"], count)

    def objective(vector: np.ndarray) -> float:
        fractions = latent_fractions_at(times, vector[0], vector[1], carrying)
        return profile_od_layer(fractions, values).sum_squared_error

    ratios = {}
    for name, truth in cell.truth.items():
        theta = dict(fit["parameters"])
        theta[name] = truth
        sse, _, _ = _optimize_free(objective, theta, name, DEFAULT_LATENT_BOUNDS)
        ratios[name] = 2.0 * (gaussian_profile_nll(sse, count) - nll_mle)
    return {"cell": cell, "ratios": ratios, "observationCount": count}


def _coverage_record(cell: CoverageCell, thresholds: dict[str, float], point_count: int) -> dict:
    parameters = load_growth_model_parameters()
    dataset, fit = _prepare(cell, parameters)
    record = {
        "truthIndex": cell.truth_index,
        "noiseIndex": cell.noise_index,
        "replicate": cell.replicate,
        "noise": cell.noise,
        "truth": dict(cell.truth),
        "estimate": dict(fit["parameters"]),
        "parameters": {},
    }
    for mode in THRESHOLD_MODES:
        profiles = profile_latent_model(
            dataset.times_hours, dataset.observed_od, parameters, fit,
            bounds=DEFAULT_LATENT_BOUNDS, point_count=point_count, refine=True,
            threshold=thresholds[mode],
        )
        entry = {}
        for name in LATENT_PARAMETER_NAMES:
            profile = profiles["parameters"][name]
            interval = profile["profileCompatibleRange95"]
            entry[name] = {
                "lower": interval["lower"],
                "upper": interval["upper"],
                "openLower": bool(profile["openLower"]),
                "openUpper": bool(profile["openUpper"]),
                "assessed": profile["status"] == "ASSESSED",
                "width": (
                    interval["upper"] - interval["lower"]
                    if interval["lower"] is not None and interval["upper"] is not None
                    else None
                ),
            }
        record["parameters"][mode] = entry
    return record


def _covered(interval: dict, truth: float) -> bool | None:
    """One-sided intervals are unbounded on the open side, not empty."""

    if not interval["assessed"]:
        return None
    lower, upper = interval["lower"], interval["upper"]
    if lower is None and not interval["openLower"]:
        return None
    if upper is None and not interval["openUpper"]:
        return None
    if lower is not None and truth < lower:
        return False
    if upper is not None and truth > upper:
        return False
    return True


def _summarise_mode(records: list[dict], mode: str) -> dict:
    summary = {}
    for name in LATENT_PARAMETER_NAMES:
        covered = assessed = 0
        widths = []
        open_lower = open_upper = 0
        for record in records:
            interval = record["parameters"][mode][name]
            truth = record["truth"][name]
            verdict = _covered(interval, truth)
            if verdict is None:
                continue
            assessed += 1
            covered += int(verdict)
            if interval["width"] is not None:
                widths.append(interval["width"])
            open_lower += int(interval["openLower"])
            open_upper += int(interval["openUpper"])
        lower, upper = wilson_interval(covered, assessed)
        summary[name] = {
            "assessed": assessed,
            "covered": covered,
            "coverage": (covered / assessed) if assessed else None,
            "wilsonLower": lower,
            "wilsonUpper": upper,
            "medianWidth": float(np.median(widths)) if widths else None,
            "openLowerCount": open_lower,
            "openUpperCount": open_upper,
            "unassessed": len(records) - assessed,
        }
    return summary


def _diagnostics(records: list[dict], mode: str) -> dict:
    diagnostics = {}
    for name in LATENT_PARAMETER_NAMES:
        biases, ratios, standardised = [], [], []
        for truth_index in range(len(COVERAGE_TRUTHS)):
            for noise_index in range(len(COVERAGE_NOISES)):
                cell = [
                    record for record in records
                    if record["truthIndex"] == truth_index and record["noiseIndex"] == noise_index
                ]
                estimates = np.array([record["estimate"][name] for record in cell], dtype=float)
                truth = cell[0]["truth"][name]
                spread = float(estimates.std(ddof=1))
                biases.append(float(estimates.mean() - truth))
                half_widths = [
                    record["parameters"][mode][name]["width"] / 2.0 / 1.959963984540054
                    for record in cell
                    if record["parameters"][mode][name]["width"] is not None
                ]
                if half_widths and spread > 0:
                    ratios.append(float(np.mean(half_widths) / spread))
                if spread > 0:
                    standardised.extend(((estimates - truth) / spread).tolist())
        diagnostics[name] = {
            "meanBias": float(np.mean(biases)) if biases else None,
            "meanHalfWidthOverEmpiricalSd": float(np.mean(ratios)) if ratios else None,
            "excessKurtosis": (
                float(np.mean((np.asarray(standardised) - np.mean(standardised)) ** 4)
                      / np.var(standardised) ** 2 - 3.0)
                if standardised and np.var(standardised) > 0 else None
            ),
        }
    return diagnostics


def _breakdown(records: list[dict], mode: str) -> dict:
    breakdown = {"byNoise": {}, "byTruth": {}}
    for noise_index, noise in enumerate(COVERAGE_NOISES):
        subset = [record for record in records if record["noiseIndex"] == noise_index]
        breakdown["byNoise"][str(noise)] = {
            name: _summarise_mode(subset, mode)[name]["coverage"] for name in LATENT_PARAMETER_NAMES
        }
    for truth_index, (psi, n0) in enumerate(COVERAGE_TRUTHS):
        subset = [record for record in records if record["truthIndex"] == truth_index]
        breakdown["byTruth"][f"psi={psi}"] = {
            name: _summarise_mode(subset, mode)[name]["coverage"] for name in LATENT_PARAMETER_NAMES
        }
    return breakdown


def _power_analysis(records: list[dict], replicates: int, mode: str = "asymptotic") -> list[dict]:
    """Coverage re-estimated on nested subsets of the validation split.

    A 540-dataset study has a standard error near 0.01, so a point estimate of
    0.94 is compatible with 0.95. Showing the same seeds at several sizes makes
    that explicit instead of leaving one under-powered number in the report.
    """

    analysis = []
    for level in POWER_LEVELS:
        if level > replicates:
            continue
        subset = [record for record in records if record["replicate"] < level]
        covered = assessed = 0
        for record in subset:
            for name in LATENT_PARAMETER_NAMES:
                verdict = _covered(record["parameters"][mode][name], record["truth"][name])
                if verdict is None:
                    continue
                assessed += 1
                covered += int(verdict)
        lower, upper = wilson_interval(covered, assessed)
        analysis.append(
            {
                "replicatesPerCell": level,
                "datasets": len(subset),
                "intervals": assessed,
                "covered": covered,
                "coverage": (covered / assessed) if assessed else None,
                "wilsonLower": lower,
                "wilsonUpper": upper,
                "attainsNominal": bool(lower is not None and lower <= 0.95 <= upper),
            }
        )
    return analysis


def _worker_count(workers: int | None) -> int:
    """Keep the pool small: each worker holds a full NumPy/SciPy stack."""

    import os

    if workers:
        return int(workers)
    override = os.environ.get("ECOLAB_VALIDATION_WORKERS")
    if override and override.isdigit() and int(override) > 0:
        return int(override)
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def run_coverage_study(
    replicates: int = COVERAGE_REPLICATES,
    point_count: int = 5,
    workers: int | None = None,
) -> dict:
    """Calibrate the finite-sample threshold, then measure coverage out of sample."""

    calibration_cells = _cells(replicates, CALIBRATION_SEED)
    validation_cells = _cells(replicates, VALIDATION_SEED)
    worker_count = _worker_count(workers)

    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        calibration = list(executor.map(_likelihood_ratio_at_truth, calibration_cells, chunksize=16))

    observation_count = calibration[0]["observationCount"]
    ratios = {
        name: [entry["ratios"][name] for entry in calibration] for name in LATENT_PARAMETER_NAMES
    }
    # One threshold per parameter: the finite-sample reference differs only
    # through the empirical quantile, not through the degrees of freedom.
    pooled_ratios = [value for name in LATENT_PARAMETER_NAMES for value in ratios[name]]
    bartlett = bartlett_threshold(pooled_ratios, 0.95)
    if bartlett is None:
        bartlett = PROFILE_THRESHOLD_95
    quantile = calibrated_threshold(pooled_ratios, 0.95)
    if quantile is None:
        quantile = PROFILE_THRESHOLD_95

    f_threshold = finite_sample_threshold(observation_count, DEFAULT_ESTIMATED_PARAMETER_COUNT, 0.95)
    if f_threshold is None:
        f_threshold = PROFILE_THRESHOLD_95

    thresholds = {
        "asymptotic": PROFILE_THRESHOLD_95,
        "finiteSample": f_threshold,
        "bartlett": bartlett,
    }

    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        records = list(executor.map(
            _coverage_record,
            validation_cells,
            [thresholds] * len(validation_cells),
            [point_count] * len(validation_cells),
            chunksize=16,
        ))

    modes = {mode: _summarise_mode(records, mode) for mode in THRESHOLD_MODES}
    diagnostics = {mode: _diagnostics(records, mode) for mode in THRESHOLD_MODES}

    nominal = 0.95
    overall = {}
    for mode in THRESHOLD_MODES:
        covered = sum(modes[mode][name]["covered"] for name in LATENT_PARAMETER_NAMES)
        assessed = sum(modes[mode][name]["assessed"] for name in LATENT_PARAMETER_NAMES)
        lower, upper = wilson_interval(covered, assessed)
        overall[mode] = {
            "covered": covered,
            "assessed": assessed,
            "coverage": covered / assessed if assessed else None,
            "wilsonLower": lower,
            "wilsonUpper": upper,
            "attainsNominal": bool(lower is not None and lower <= nominal <= upper),
        }

    return {
        "kind": "ecolab.validation.coverage",
        "schemaVersion": "1.0.0",
        "design": {
            "truths": [{"psiMaxLog10PerHour": psi, "log10PopulationDensity": n0} for psi, n0 in COVERAGE_TRUTHS],
            "noiseLevels": list(COVERAGE_NOISES),
            "replicatesPerCell": replicates,
            "cells": len(COVERAGE_TRUTHS) * len(COVERAGE_NOISES),
            "datasetsPerSplit": len(validation_cells),
            "unitCount": 8,
            "observationCount": observation_count,
            "calibrationSeed": CALIBRATION_SEED,
            "validationSeed": VALIDATION_SEED,
            "profilePointCount": point_count,
        },
        "thresholds": {
            "asymptotic": PROFILE_THRESHOLD_95,
            "finiteSample": f_threshold,
            "bartlett": bartlett,
            "asymptoticLikelihoodRatio": 2.0 * PROFILE_THRESHOLD_95,
            "finiteSampleLikelihoodRatio": 2.0 * f_threshold,
            "bartlettLikelihoodRatio": 2.0 * bartlett,
            "bartlettScale": 2.0 * bartlett / (2.0 * PROFILE_THRESHOLD_95),
            "quantileDiagnosticLikelihoodRatio": 2.0 * quantile,
            "empiricalLikelihoodRatioQuantiles": {
                name: {
                    "p50": float(np.quantile(ratios[name], 0.50)),
                    "p90": float(np.quantile(ratios[name], 0.90)),
                    "p95": float(np.quantile(ratios[name], 0.95)),
                    "mean": float(np.mean(ratios[name])),
                }
                for name in LATENT_PARAMETER_NAMES
            },
        },
        "nominalCoverage": nominal,
        "overall": overall,
        "powerAnalysis": _power_analysis(records, replicates),
        "parameters": modes,
        "breakdown": {mode: _breakdown(records, mode) for mode in THRESHOLD_MODES},
        "diagnostics": diagnostics,
        "interpretation": (
            "Coverage is measured on validation seeds that play no part in the calibration, so the "
            "calibrated number is out-of-sample. The asymptotic threshold is the project default and "
            "is what the JavaScript implementation uses; the calibrated threshold exists to quantify "
            "the finite-sample gap, not to replace the cross-language contract."
        ),
    }


def main() -> dict:
    import json

    result = run_coverage_study()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return result


if __name__ == "__main__":
    main()
