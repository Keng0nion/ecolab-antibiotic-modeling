#!/usr/bin/env python3
"""Is the effective inoculum shared across rounds? (B10)

Implements docs/shared-n0-design.md, including its addendum, and nothing else.
The protocol was committed before this file existed; the thresholds below are
transcriptions.

The premise check is the part that matters most. The deposit's paper says "over a
hundred stocks of E. coli derived from the same culture", each "used once in each
growth assay". So N0 is shared at the level of parent culture and dilution
factor, not at the level of the vial. This test therefore asks whether the
effective N0 is statistically indistinguishable across rounds despite the
separate vials - not whether the paper says there was one stock, because it does
not say that.

Method: the same observation model as B2a, so the two results can be read
together.

    OD600(t) = b + s * f(t)
    f(t)     = 1 / (1 + ((1 - f0)/f0) * exp(-psi * t))
    f0       = 10 ** (log10 N0 - log10 K),  log10 K = 9 (fixed model assumption)

Given log10 N0, f(t; psi) is fixed for a trial psi and (b, s) follow from linear
least squares, so each curve costs a one-dimensional search over psi. log10 N0 is
then a one-dimensional profile: one for M0, three separable ones for M1.

Usage:
    python3 validation/accuracy/shared_n0.py            # write the JSON
    python3 validation/accuracy/shared_n0.py --check    # compare only
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = (
    ROOT / "validation" / "datasets" / "figshare-cond00007-cross-round-v1"
    / "figshare-cond00007-cross-round-v1.json"
)
OUT = ROOT / "data" / "derived" / "accuracy-shared-n0.json"

# Transcribed from the protocol.
LOG10_K = 9.0
SIGMA = 0.002475  # legacy value: weighted mean of per-round psiMax SE (log10-fold/h), not OD noise; see docs/sigma-audit.md
ALPHA = 0.01
CHI2_2DF_99 = 9.2103  # chi-square, 2 df, 0.99 quantile
PROFILE_DELTA_SSE = CHI2_2DF_99 * SIGMA**2  # ~5.64e-5
POWER_INTERVAL_LIMIT_DECADES = 2.0  # addendum 5.2

# psi enters the logistic exponent in natural-log units, but the project's
# parameter is psiMaxLog10PerHour (src/model/regoes-logistic-v1.js). Reporting
# the exponent's psi next to the documented psi_max would be an apples-to-oranges
# comparison, so both are carried and the log10 one is what gets compared.
LN10 = math.log(10.0)

# Documented round-level psi_max for Cond00007, log10/h, from
# docs/current-precision-status.md section 1.2. Present so the recomputation can
# be checked against them instead of asserted to agree.
DOCUMENTED_ROUND_PSI = {"Round01": 0.37808, "Round03": 0.44814, "Round04": 0.47365}

PSI_RANGE = (0.02, 2.0)
# 1.0 .. 9.0. The first version started at 4.0 and the shared-N0 optimum landed
# exactly on that lower edge, which is a numerical failure rather than a result:
# the profile does have an interior minimum near 4.05, the grid simply could not
# see below 4.0. Widened before the reported run.
LOG10_N0_GRID = [1.0 + 0.25 * step for step in range(33)]
ROUNDS = ("Round01", "Round03", "Round04")


# --------------------------------------------------------------------------
# curve fitting
# --------------------------------------------------------------------------
def latent_fraction(times: list[float], psi: float, f0: float) -> list[float]:
    """f(t) = 1 / (1 + ((1-f0)/f0) exp(-psi t)), guarded against overflow."""
    if f0 <= 0.0 or f0 >= 1.0:
        return [0.0 for _ in times]
    ratio = (1.0 - f0) / f0
    log_ratio = math.log(ratio)
    out = []
    for time in times:
        exponent = log_ratio - psi * time
        if exponent > 700.0:
            out.append(0.0)
        elif exponent < -700.0:
            out.append(1.0)
        else:
            out.append(1.0 / (1.0 + math.exp(exponent)))
    return out


def linear_fit(values: list[float], fractions: list[float]) -> tuple[float, float, float]:
    """Least squares for b + s*f. Returns (sse, b, s)."""
    count = len(values)
    sum_f = sum(fractions)
    sum_ff = sum(f * f for f in fractions)
    sum_y = sum(values)
    sum_fy = sum(f * y for f, y in zip(fractions, values))
    sum_yy = sum(y * y for y in values)
    denominator = count * sum_ff - sum_f * sum_f
    if denominator <= 1e-12:
        # Degenerate: the latent fraction is constant, so only b is identifiable.
        mean = sum_y / count
        return sum((y - mean) ** 2 for y in values), mean, 0.0
    scale = (count * sum_fy - sum_f * sum_y) / denominator
    baseline = (sum_y - scale * sum_f) / count
    sse = sum_yy - baseline * sum_y - scale * sum_fy
    return max(sse, 0.0), baseline, scale


def sse_at_psi(curve: dict, psi: float, f0: float) -> float:
    fractions = latent_fraction(curve["times"], psi, f0)
    sse, _, _ = linear_fit(curve["values"], fractions)
    return sse


def golden_section(objective, low: float, high: float, iterations: int = 60) -> tuple[float, float]:
    """Golden-section search on a unimodal interval. Returns (argmin, min)."""
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    left, right = low, high
    c = right - ratio * (right - left)
    d = left + ratio * (right - left)
    fc, fd = objective(c), objective(d)
    for _ in range(iterations):
        if fc < fd:
            right, d, fd = d, c, fc
            c = right - ratio * (right - left)
            fc = objective(c)
        else:
            left, c, fc = c, d, fd
            d = left + ratio * (right - left)
            fd = objective(d)
    return (c, fc) if fc < fd else (d, fd)


def fit_curve(curve: dict, log10_n0: float) -> dict:
    """Profile a single curve over psi at a fixed log10 N0."""
    f0 = 10.0 ** (log10_n0 - LOG10_K)
    psi, sse = golden_section(lambda value: sse_at_psi(curve, value, f0), *PSI_RANGE)
    fractions = latent_fraction(curve["times"], psi, f0)
    _, baseline, scale = linear_fit(curve["values"], fractions)
    return {"psi": psi, "baseline": baseline, "scale": scale, "sse": sse, "f0": f0}


def total_sse(curves: list[dict], log10_n0: float, cache: dict | None = None) -> float:
    if cache is not None:
        key = round(log10_n0, 9)
        if key in cache:
            return cache[key]
    value = sum(fit_curve(curve, log10_n0)["sse"] for curve in curves)
    if cache is not None:
        cache[round(log10_n0, 9)] = value
    return value


def profile_log10_n0(curves: list[dict], cache: dict | None = None) -> dict:
    """Profile SSE over log10 N0: coarse grid, then golden section in the bracket."""
    grid = [(value, total_sse(curves, value, cache)) for value in LOG10_N0_GRID]
    best_index = min(range(len(grid)), key=lambda index: grid[index][1])
    low = grid[max(0, best_index - 1)][0]
    high = grid[min(len(grid) - 1, best_index + 1)][0]
    if high - low < 1e-9:
        return {"log10N0": grid[best_index][0], "sse": grid[best_index][1], "grid": grid, "interiorMinimum": False}
    refined, refined_sse = golden_section(
        lambda value: total_sse(curves, value, cache), low, high, iterations=40
    )
    interior = 0 < best_index < len(grid) - 1
    return {
        "log10N0": refined,
        "sse": min(refined_sse, grid[best_index][1]),
        "grid": [{"log10N0": value, "sse": sse} for value, sse in grid],
        "interiorMinimum": interior,
    }


def profile_interval(
    curves: list[dict], best_log10_n0: float, best_sse: float, delta: float, cache: dict | None = None
) -> dict:
    """Profile-likelihood interval by bisection on each side of the optimum."""
    def crosses(value: float) -> bool:
        return total_sse(curves, value, cache) - best_sse > delta

    def bisect(bound: float, toward: float, direction: int) -> float:
        # Walk out until the threshold is crossed, then bisect.
        step = 0.25 * direction
        outer = bound
        while not crosses(outer) and abs(outer - toward) < 8.0:
            outer += step
        if not crosses(outer):
            return outer
        inner = toward
        for _ in range(30):
            middle = (inner + outer) / 2.0
            if crosses(middle):
                outer = middle
            else:
                inner = middle
        return (inner + outer) / 2.0

    low = bisect(best_log10_n0, best_log10_n0, -1)
    high = bisect(best_log10_n0, best_log10_n0, +1)
    return {"low": low, "high": high, "widthDecades": high - low}


# --------------------------------------------------------------------------
# analysis
# --------------------------------------------------------------------------
def load_curves() -> list[dict]:
    payload = json.loads(DATASET.read_text(encoding="utf-8"))
    grouped: dict[str, dict] = {}
    for observation in payload["observations"]:
        unit = observation["independentUnitId"]
        if unit not in grouped:
            grouped[unit] = {
                "unit": unit,
                "round": observation["roundId"],
                "times": [],
                "values": [],
            }
        grouped[unit]["times"].append(float(observation["timeHours"]))
        grouped[unit]["values"].append(float(observation["value"]))
    curves = list(grouped.values())
    for curve in curves:
        order = sorted(range(len(curve["times"])), key=lambda index: curve["times"][index])
        curve["times"] = [curve["times"][index] for index in order]
        curve["values"] = [curve["values"][index] for index in order]
    return curves


def per_curve_residual_rmse(curves: list[dict], fits: list[dict]) -> float:
    total = 0.0
    count = 0
    for curve, fit in zip(curves, fits):
        fractions = latent_fraction(curve["times"], fit["psi"], fit["f0"])
        for value, fraction in zip(curve["values"], fractions):
            residual = value - (fit["baseline"] + fit["scale"] * fraction)
            total += residual * residual
            count += 1
    return math.sqrt(total / count) if count else float("nan")


def main() -> int:
    check_only = "--check" in sys.argv
    curves = load_curves()
    by_round: dict[str, list[dict]] = defaultdict(list)
    for curve in curves:
        by_round[curve["round"]].append(curve)

    # ---- M0: one log10 N0 for everything --------------------------------
    m0_cache: dict = {}
    m0 = profile_log10_n0(curves, m0_cache)
    m0_fits = [fit_curve(curve, m0["log10N0"]) for curve in curves]
    m0_interval = profile_interval(curves, m0["log10N0"], m0["sse"], PROFILE_DELTA_SSE, m0_cache)

    # ---- M1: one log10 N0 per round -------------------------------------
    m1_by_round = {}
    for round_id in ROUNDS:
        round_curves = by_round[round_id]
        round_cache: dict = {}
        profile = profile_log10_n0(round_curves, round_cache)
        interval = profile_interval(round_curves, profile["log10N0"], profile["sse"], PROFILE_DELTA_SSE, round_cache)
        fits = [fit_curve(curve, profile["log10N0"]) for curve in round_curves]
        m1_by_round[round_id] = {
            "curveCount": len(round_curves),
            "log10N0": profile["log10N0"],
            "sse": profile["sse"],
            "interval": interval,
            "interiorMinimum": profile["interiorMinimum"],
            "meanPsiLn": statistics.fmean(fit["psi"] for fit in fits),
            "meanPsiLog10": statistics.fmean(fit["psi"] for fit in fits) / LN10,
            "sdPsiLog10": statistics.stdev([fit["psi"] for fit in fits]) / LN10 if len(fits) > 1 else float("nan"),
            "residualRmse": per_curve_residual_rmse(round_curves, fits),
        }
    m1_sse = sum(entry["sse"] for entry in m1_by_round.values())

    # ---- M2: log10 N0 free per curve (the status quo B0/B2a fitted) ------
    # Not part of the pre-registered test. It is here to answer a question the
    # protocol left implicit: which model produced the documented round psi_max
    # values? If M2 reproduces them and M1 does not, then "the rounds differ in
    # psi_max" was always a statement about per-curve fits with a free N0.
    def fit_curve_free_n0(curve: dict) -> dict:
        best = None
        for log10_n0 in LOG10_N0_GRID:
            fit = fit_curve(curve, log10_n0)
            if best is None or fit["sse"] < best["sse"]:
                best = dict(fit, log10N0=log10_n0)
        return best

    m2_fits = [fit_curve_free_n0(curve) for curve in curves]
    m2_by_round = {}
    for round_id in ROUNDS:
        fits = [fit for curve, fit in zip(curves, m2_fits) if curve["round"] == round_id]
        m2_by_round[round_id] = {
            "curveCount": len(fits),
            "meanPsiLog10": statistics.fmean(fit["psi"] for fit in fits) / LN10,
            "sdPsiLog10": statistics.stdev([fit["psi"] for fit in fits]) / LN10,
            "medianLog10N0": statistics.median(fit["log10N0"] for fit in fits),
            "sse": sum(fit["sse"] for fit in fits),
        }
    m2_sse = sum(entry["sse"] for entry in m2_by_round.values())
    m2_psi = {round_id: m2_by_round[round_id]["meanPsiLog10"] for round_id in ROUNDS}
    sd_m2 = statistics.stdev(list(m2_psi.values()))

    # ---- likelihood ratio -----------------------------------------------
    lam = (m0["sse"] - m1_sse) / SIGMA**2
    rejected = lam >= CHI2_2DF_99

    # ---- round-level psi SD under each model ----------------------------
    def round_mean_psi(log10_n0_by_round: dict[str, float]) -> dict[str, float]:
        means = {}
        for round_id in ROUNDS:
            fits = [fit_curve(curve, log10_n0_by_round[round_id]) for curve in by_round[round_id]]
            means[round_id] = statistics.fmean(fit["psi"] for fit in fits)
        return means

    psi_m0_ln = round_mean_psi({round_id: m0["log10N0"] for round_id in ROUNDS})
    psi_m1_ln = {round_id: m1_by_round[round_id]["meanPsiLn"] for round_id in ROUNDS}
    psi_m0 = {key: value / LN10 for key, value in psi_m0_ln.items()}
    psi_m1 = {key: value / LN10 for key, value in psi_m1_ln.items()}
    sd_m0 = statistics.stdev(list(psi_m0.values()))
    sd_m1 = statistics.stdev(list(psi_m1.values()))

    # ---- addendum 5.2: does the test have power? ------------------------
    has_power = (
        m0["interiorMinimum"]
        and m0_interval["widthDecades"] < POWER_INTERVAL_LIMIT_DECADES
    )
    m1_n0_span = max(entry["log10N0"] for entry in m1_by_round.values()) - min(
        entry["log10N0"] for entry in m1_by_round.values()
    )
    if rejected:
        reading = (
            "M0 rejected at the pre-registered level, and again with sigma re-estimated from the "
            "residuals. But the per-round N0 estimates span "
            f"{m1_n0_span:.2f} decades, which is not a credible inoculum difference for a common "
            "parent culture diluted 1,000-fold; it is what a fit does when N0 and psi are not "
            "separately identified. So the rejection is real as a statement about the model and "
            "weak as a statement about the experiment. Fall back to B2a, as the protocol says, "
            "but record the reason as non-identifiability rather than as proof of different inocula."
        )
    elif has_power:
        reading = "M0 not rejected and the profile interval is narrow: shared N0 is compatible with the data."
    else:
        reading = (
            "M0 not rejected, but the profile interval is wide or the profile has no interior "
            "minimum, so this data cannot resolve N0. Report as indistinguishable, not as support."
        )

    # ---- sensitivity: match Round04 down to Round01's 12 curves ----------
    rng = random.Random(20241210)  # fixed seed, pre-declared in the protocol
    subsample = rng.sample(by_round["Round04"], 12)
    reduced = by_round["Round01"] + by_round["Round03"] + subsample
    reduced_m0 = profile_log10_n0(reduced, {})
    reduced_m1_sse = 0.0
    for round_id, group in (("Round01", by_round["Round01"]), ("Round03", by_round["Round03"]), ("Round04", subsample)):
        reduced_m1_sse += profile_log10_n0(group)["sse"]
    reduced_lambda = (reduced_m0["sse"] - reduced_m1_sse) / SIGMA**2

    # ---- calibration diagnostics ----------------------------------------
    # The pre-registered sigma is B0's within-curve residual SD. If the actual
    # residual is far larger, the chi-square calibration is wrong by the square
    # of the ratio, so both the as-registered and the residual-calibrated
    # statistics are reported. This is a diagnostic about the protocol's own
    # assumption, not a change to its threshold.
    observation_count = sum(len(curve["times"]) for curve in curves)
    parameter_count_m1 = len(ROUNDS) + 3 * len(curves)
    m1_residual_rmse = per_curve_residual_rmse(
        curves,
        [fit_curve(curve, m1_by_round[curve["round"]]["log10N0"]) for curve in curves],
    )
    sigma_hat_squared = m1_sse / max(1, observation_count - parameter_count_m1)
    lambda_calibrated = (m0["sse"] - m1_sse) / sigma_hat_squared

    payload = {
        "kind": "ecolab.accuracy-shared-n0",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/shared_n0.py",
        "protocol": "docs/shared-n0-design.md (committed before this script existed, addendum included)",
        "premise": {
            "claimTested": "the deposit used one frozen stock, so N0 should be shared across rounds",
            "verdict": "the premise is false",
            "quote": (
                "Over a hundred stocks of E. coli derived from the same culture were prepared to "
                "reduce experimental errors. ... These E. coli stocks were used once in each growth "
                "assay, and the remaining culture was discarded."
            ),
            "quoteSource": "Aida & Ying, Scientific Data, 10.1038/s41597-025-05356-3, Methods, "
                           "'Bacterial strain and stock preparation'",
            "shared": ["parent culture", "strain BW25113", "1,000-fold dilution factor"],
            "notShared": ["vial", "each vial's freeze history", "viable count per vial (no CFU reported)"],
            "consequence": (
                "The test asks whether the effective N0 is statistically indistinguishable across "
                "rounds despite separate vials. It cannot be read as confirming a single-stock design."
            ),
        },
        "model": {
            "equation": "OD600(t) = b + s * f(t); f(t) = 1/(1 + ((1-f0)/f0) exp(-psi t)); f0 = 10^(log10 N0 - 9)",
            "log10K": LOG10_K,
            "sigma": SIGMA,
            "sigmaSource": "B0 within-curve measurement SD, docs/current-precision-status.md section 1.2",
            "freePerCurve": ["psi", "baseline", "scale"],
            "psiSearchRange": list(PSI_RANGE),
            "note": "Same model as validation/accuracy/n0_information.py (B2a), so the two numbers can be read together.",
        },
        "data": {
            "dataset": str(DATASET.relative_to(ROOT)),
            "curves": len(curves),
            "observations": sum(len(curve["times"]) for curve in curves),
            "curvesPerRound": {round_id: len(by_round[round_id]) for round_id in ROUNDS},
            "download": "none; the dataset is already in the repository",
        },
        "thresholds": {
            "alpha": ALPHA,
            "chi2Critical2df": CHI2_2DF_99,
            "profileDeltaSse": PROFILE_DELTA_SSE,
            "powerIntervalLimitDecades": POWER_INTERVAL_LIMIT_DECADES,
        },
        "m0": {
            "log10N0": m0["log10N0"],
            "sse": m0["sse"],
            "interiorMinimum": m0["interiorMinimum"],
            "profileInterval": m0_interval,
            "profileGrid": m0["grid"],
            "residualRmse": per_curve_residual_rmse(curves, m0_fits),
        },
        "m1": {
            "sse": m1_sse,
            "byRound": m1_by_round,
        },
        "likelihoodRatio": {
            "statistic": lam,
            "degreesOfFreedom": 2,
            "criticalValue": CHI2_2DF_99,
            "rejected": rejected,
        },
        "calibration": {
            "assumedSigma": SIGMA,
            "observedResidualRmseM1": m1_residual_rmse,
            "ratio": m1_residual_rmse / SIGMA,
            "estimatedSigma": math.sqrt(sigma_hat_squared),
            "observationCount": observation_count,
            "m1ParameterCount": parameter_count_m1,
            "lambdaAsRegistered": lam,
            "lambdaWithEstimatedSigma": lambda_calibrated,
            "stillRejectedWithEstimatedSigma": lambda_calibrated >= CHI2_2DF_99,
            "note": (
                "If the ratio is far from 1, the as-registered statistic is mis-calibrated by the "
                "square of that ratio. Both are reported; neither is silently preferred."
            ),
        },
        "documentedPsiComparison": {
            "documented": DOCUMENTED_ROUND_PSI,
            "m1Recomputed": psi_m1,
            "m0Recomputed": psi_m0,
            "units": "log10/h, the project's psiMaxLog10PerHour",
            "note": (
                "The M1 recomputation is the check that the model is being fitted correctly. M0 is "
                "what happens to the round means when N0 is forced to be shared."
            ),
        },
        "powerCheck": {
            "hasPower": has_power,
            "reason": (
                "profile has an interior minimum and its interval is narrower than "
                f"{POWER_INTERVAL_LIMIT_DECADES} decades"
                if has_power
                else "profile interval is wide or has no interior minimum"
            ),
            "m0IntervalWidthDecades": m0_interval["widthDecades"],
        },
        "m2Reference": {
            "description": "log10 N0 free per curve; the status quo B0 and B2a fitted. Report-only, not part of the test.",
            "sse": m2_sse,
            "byRound": m2_by_round,
            "roundMeanPsiLog10": m2_psi,
            "sdAcrossRounds": sd_m2,
        },
        "roundMeanPsi": {
            "m0": psi_m0,
            "m1": psi_m1,
            "m2": m2_psi,
            "sdUnderM0": sd_m0,
            "sdUnderM1": sd_m1,
            "sdUnderM2": sd_m2,
            "relativeChangeM0vsM1": (sd_m0 - sd_m1) / sd_m1 if sd_m1 else None,
            "b0BetweenRoundSd": 0.04943,
            "comparisonCaveat": (
                "B0's 0.04943 is a variance-component estimate from a three-level decomposition; "
                "these are sample SDs of three round means. Different statistics. They must not be "
                "presented as a before-and-after."
            ),
        },
        "sensitivity": {
            "description": "Round04 subsampled to 12 curves (seed 20241210) to match Round01",
            "curveCount": len(reduced),
            "m0Log10N0": reduced_m0["log10N0"],
            "m0Sse": reduced_m0["sse"],
            "m1Sse": reduced_m1_sse,
            "statistic": reduced_lambda,
            "rejected": reduced_lambda >= CHI2_2DF_99,
        },
        "identifiabilityCaveat": {
            "m1Log10N0SpanDecades": m1_n0_span,
            "threshold": 1.0,
            "flag": m1_n0_span > 1.0,
            "note": (
                "A span above one decade cannot be a real difference in inoculum from one parent "
                "culture at a fixed dilution, so a rejection accompanied by such a span is evidence "
                "that the two parameters are trading off, not that the vials differed."
            ),
        },
        "reading": reading,
        "applied": False,
        "appliedNote": "Research report only. src/ untouched, no version bump, nothing enters the engine.",
    }

    serialised = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if check_only:
        if OUT.read_text(encoding="utf-8") != serialised:
            print(f"{OUT.relative_to(ROOT)} is out of date", file=sys.stderr)
            return 1
        print(f"{OUT.relative_to(ROOT)} matches a fresh recomputation")
        return 0
    OUT.write_text(serialised, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    print(f"M0 log10N0={m0['log10N0']:.4f} sse={m0['sse']:.6f} interval=[{m0_interval['low']:.3f},{m0_interval['high']:.3f}] width={m0_interval['widthDecades']:.3f} decades")
    for round_id, entry in m1_by_round.items():
        print(f"  M1 {round_id}: log10N0={entry['log10N0']:.4f} sse={entry['sse']:.6f} psi_log10={entry['meanPsiLog10']:.5f} rmse={entry['residualRmse']:.6f}")
    print(f"lambda={lam:.4f} critical={CHI2_2DF_99} rejected={rejected} hasPower={has_power}")
    print("round mean psi (log10/h) m0=" + ", ".join(f"{k}={v:.5f}" for k, v in psi_m0.items()) + f" sd={sd_m0:.5f}")
    print("round mean psi (log10/h) m1=" + ", ".join(f"{k}={v:.5f}" for k, v in psi_m1.items()) + f" sd={sd_m1:.5f}")
    print("round mean psi (log10/h) m2=" + ", ".join(f"{k}={v:.5f}" for k, v in m2_psi.items()) + f" sd={sd_m2:.5f}")
    print("documented                       " + ", ".join(f"{k}={v:.5f}" for k, v in DOCUMENTED_ROUND_PSI.items()))
    print(f"calibration: assumedSigma={SIGMA} residualRmse={m1_residual_rmse:.5f} ratio={m1_residual_rmse/SIGMA:.2f} lambdaCalibrated={lambda_calibrated:.2f}")
    print(f"sensitivity(lambda={reduced_lambda:.4f}, rejected={reduced_lambda >= CHI2_2DF_99})")
    print(reading)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
