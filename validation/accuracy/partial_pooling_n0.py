#!/usr/bin/env python3
"""T2b: how much is a shared N0 worth, with tau swept rather than assumed?

B10 tested tau = 0 (one N0 for all rounds) against tau = infinity (a free N0 per
round) and rejected tau = 0. That is a two-point test of a continuous question.
This script sweeps tau and asks what the sharing is actually worth.

The pre-registered selection rule is leave-one-round-out error on the held-out
round's mean curve. It is implemented exactly as written - and it turns out to be
degenerate, which is reported rather than patched: constraining N0 can only
increase the fit error on the same data, so the rule always prefers tau = infinity.
A secondary criterion that is not degenerate is reported alongside it, clearly
labelled post-hoc.

Usage:
    python3 validation/accuracy/partial_pooling_n0.py [--check]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))

from k_shot_prediction import nelder_mead  # noqa: E402
from shared_n0 import golden_section, latent_fraction, linear_fit  # noqa: E402

OUT = ROOT / "data" / "derived" / "accuracy-partial-pooling-n0.json"
DATASET = (
    ROOT / "validation" / "datasets" / "figshare-cond00007-cross-round-v1"
    / "figshare-cond00007-cross-round-v1.json"
)
SIGMA_AUDIT = ROOT / "data" / "derived" / "accuracy-sigma-audit.json"

# Transcribed from docs/sigma-audit-design.md, section 4 and its addendum.
TAU_GRID = (0.0, 0.05, 0.1, 0.3, 0.5, 1.0, math.inf)
LOG10_K = 9.0
PSI_BOUNDS = (0.10, 1.80)
LOG10_N0_BOUNDS = (1.0, 9.0)
ROUNDS = ("Round01", "Round03", "Round04")


def load_rounds() -> dict[str, dict]:
    document = json.loads(DATASET.read_text(encoding="utf-8"))
    curves: dict[str, dict[str, dict[float, float]]] = {}
    for row in document["observations"]:
        curves.setdefault(row["roundId"], {}).setdefault(row["independentUnitId"], {})[
            float(row["timeHours"])
        ] = float(row["value"])
    rounds = {}
    for round_id, units in curves.items():
        times = sorted({time for series in units.values() for time in series})
        mean_values = []
        for time in times:
            values = [series[time] for series in units.values() if time in series]
            mean_values.append(sum(values) / len(values))
        rounds[round_id] = {
            "times": times,
            "values": mean_values,
            "curveCount": len(units),
            "curves": units,
        }
    return rounds


def sse_at(round_data: dict, psi: float, log10_n0: float) -> tuple[float, float, float]:
    fractions = latent_fraction(round_data["times"], psi, 10.0 ** (log10_n0 - LOG10_K))
    sse, baseline, scale = linear_fit(round_data["values"], fractions)
    return sse, baseline, scale


def penalty(log10_n0: float, mu: float, tau: float, sigma: float) -> float:
    if math.isinf(tau) or tau == 0.0:
        return 0.0
    return sigma * sigma * (log10_n0 - mu) ** 2 / (tau * tau)


def fit_round(round_data: dict, mu: float, tau: float, sigma: float, start: dict | None = None) -> dict:
    """Minimise SSE + penalty over (psi, log10 N0); baseline and scale are linear."""
    if tau == 0.0:
        def objective(psi: float) -> float:
            return sse_at(round_data, psi, mu)[0]

        psi, _ = golden_section(objective, *PSI_BOUNDS, iterations=60)
        sse, baseline, scale = sse_at(round_data, psi, mu)
        return {
            "psi": psi,
            "psiLog10": psi / math.log(10.0),
            "log10N0": mu,
            "baseline": baseline,
            "scale": scale,
            "sse": sse,
            "penalised": sse,
        }

    def objective(vector: list[float]) -> float:
        psi, log10_n0 = vector
        if not (PSI_BOUNDS[0] <= psi <= PSI_BOUNDS[1]):
            return float("inf")
        if not (LOG10_N0_BOUNDS[0] <= log10_n0 <= LOG10_N0_BOUNDS[1]):
            return float("inf")
        return sse_at(round_data, psi, log10_n0)[0] + penalty(log10_n0, mu, tau, sigma)

    best = None
    starts = [(0.4, 3.0), (0.9, 4.5), (1.4, 6.0)]
    if start is not None:
        starts.insert(0, (start["psi"], start["log10N0"]))
    for psi_start, n0_start in starts:
        point, value, _ = nelder_mead(
            objective, [psi_start, n0_start], [0.15, 0.5], max_iterations=600
        )
        if best is None or value < best[1]:
            best = (point, value)
    psi, log10_n0 = best[0]
    sse, baseline, scale = sse_at(round_data, psi, log10_n0)
    return {
        "psi": psi,
        "psiLog10": psi / math.log(10.0),
        "log10N0": log10_n0,
        "baseline": baseline,
        "scale": scale,
        "sse": sse,
        "penalised": best[1],
    }


def fit_all(rounds: dict[str, dict], tau: float, sigma: float, rounds_used=None) -> dict:
    """ECM: given mu, fit rounds independently; then mu = mean of the fitted N0s.

    tau = 0 is a special case, not a limit of the loop: with a shared N0, mu *is*
    the parameter, and the ECM update `mu = mean(fitted N0)` is a fixed point at
    whatever mu it started from. The first version fell into that fixed point and
    reported mu = 4.0 exactly, which is the initial value, not an estimate. For
    tau = 0 mu is therefore optimised directly by golden section.
    """
    used = [r for r in ROUNDS if rounds_used is None or r in rounds_used]
    if tau == 0.0:
        def total_at(mu: float) -> float:
            total = 0.0
            for r in used:
                psi, _ = golden_section(
                    lambda value: sse_at(rounds[r], value, mu)[0], *PSI_BOUNDS, iterations=60
                )
                total += sse_at(rounds[r], psi, mu)[0]
            return total

        mu, _ = golden_section(total_at, *LOG10_N0_BOUNDS, iterations=60)
        fits = {r: fit_round(rounds[r], mu, tau, sigma) for r in used}
        return {
            "mu": mu,
            "tau": 0.0,
            "rounds": fits,
            "totalSse": sum(fits[r]["sse"] for r in used),
            "psiSd": _sd([fits[r]["psiLog10"] for r in used]) if len(used) > 1 else None,
            "roundsUsed": used,
        }

    mu = 4.0
    fits = {}
    # Warm start from the unconstrained fit, then iterate. Without the warm start
    # the small-tau runs converged to worse optima than the large-tau runs, which
    # is impossible for nested models and showed up as a non-monotone total SSE.
    free = {r: fit_round(rounds[r], 0.0, math.inf, sigma) for r in used}
    fits = dict(free)
    mu = sum(free[r]["log10N0"] for r in used) / len(used)
    for _ in range(200):
        fits = {r: fit_round(rounds[r], mu, tau, sigma, start=fits[r]) for r in used}
        new_mu = sum(fits[r]["log10N0"] for r in used) / len(used)
        if abs(new_mu - mu) < 1e-9:
            mu = new_mu
            break
        mu = new_mu
    return {
        "mu": mu,
        "tau": None if math.isinf(tau) else tau,
        "rounds": fits,
        "totalSse": sum(fits[r]["sse"] for r in used),
        "psiSd": (
            _sd([fits[r]["psiLog10"] for r in used]) if len(used) > 1 else None
        ),
        "roundsUsed": used,
    }


def _sd(values: list[float]) -> float:
    mean = sum(values) / len(values)
    return math.sqrt(sum((value - mean) ** 2 for value in values) / (len(values) - 1))


def predict_curve(round_data: dict, fit: dict) -> list[float]:
    fractions = latent_fraction(
        round_data["times"], fit["psi"], 10.0 ** (fit["log10N0"] - LOG10_K)
    )
    return [fit["baseline"] + fit["scale"] * fraction for fraction in fractions]


def rmse(observed: list[float], predicted: list[float]) -> float:
    return math.sqrt(
        sum((a - b) ** 2 for a, b in zip(observed, predicted)) / len(observed)
    )


def leave_one_round_out(rounds: dict[str, dict], tau: float, sigma: float) -> dict:
    """The pre-registered rule, exactly as written."""
    folds = {}
    for held in ROUNDS:
        others = [r for r in ROUNDS if r != held]
        trained = fit_all(rounds, tau, sigma, rounds_used=others)
        held_fit = fit_round(rounds[held], trained["mu"], tau, sigma)
        folds[held] = {
            "muFromOthers": trained["mu"],
            "log10N0": held_fit["log10N0"],
            "psiLog10": held_fit["psiLog10"],
            "rmse": rmse(rounds[held]["values"], predict_curve(rounds[held], held_fit)),
        }
    return {
        "folds": folds,
        "meanRmse": sum(fold["rmse"] for fold in folds.values()) / len(folds),
    }


def half_split(units: dict[str, dict[float, float]]) -> tuple[dict, dict]:
    """Deterministic even/odd split by sorted unit id. No randomness."""
    ordered = sorted(units)
    first = {unit: units[unit] for unit in ordered[::2]}
    second = {unit: units[unit] for unit in ordered[1::2]}
    return first, second


def mean_of(units: dict[str, dict[float, float]], times: list[float]) -> list[float]:
    values = []
    for time in times:
        present = [series[time] for series in units.values() if time in series]
        values.append(sum(present) / len(present))
    return values


def half_split_validation(rounds: dict[str, dict], tau: float, sigma: float) -> dict:
    """Post-hoc: predict half of a round's curves from the other half.

    This is the criterion that is not degenerate. With a free N0, psi and N0 trade
    off along the ridge, so psi is estimated noisily and the held-out half is
    predicted worse. Constraining N0 with the other rounds' information should
    sharpen psi - that is the mechanism sharing is supposed to buy, and it only
    shows up when the held-out data are not also used to estimate psi.
    """
    folds = {}
    for held in ROUNDS:
        others = [r for r in ROUNDS if r != held]
        trained = fit_all(rounds, tau, sigma, rounds_used=others)
        first, second = half_split(rounds[held]["curves"])
        times = rounds[held]["times"]
        target = mean_of(second, times)
        # Fit the held-out half's shape and level, with N0 pulled toward mu.
        fit_first = {
            "times": times,
            "values": mean_of(first, times),
        }
        held_fit = fit_round(fit_first, trained["mu"], tau, sigma)
        folds[held] = {
            "muFromOthers": trained["mu"],
            "log10N0": held_fit["log10N0"],
            "psiLog10": held_fit["psiLog10"],
            "rmse": rmse(target, predict_curve({"times": times, "values": target}, held_fit)),
            "firstCurves": len(first),
            "secondCurves": len(second),
        }
    return {
        "folds": folds,
        "meanRmse": sum(fold["rmse"] for fold in folds.values()) / len(folds),
    }


def build() -> dict:
    audit = json.loads(SIGMA_AUDIT.read_text(encoding="utf-8"))
    sigma = audit["datasets"]["figshare-cond00007-cross-round-v1"]["mismatchResidual"]["pooledRmse"]
    rounds = load_rounds()

    primary = {}
    sensitivity = {}
    loro = {}
    loro_sensitivity = {}
    halves = {}
    for tau in TAU_GRID:
        key = "inf" if math.isinf(tau) else f"{tau:g}"
        primary[key] = fit_all(rounds, tau, sigma)
        sigma_r = {
            r: sigma / math.sqrt(rounds[r]["curveCount"]) for r in ROUNDS
        }
        sensitivity[key] = {
            "sigmaPerRound": sigma_r,
            "rounds": {
                r: fit_round(rounds[r], primary[key]["mu"], tau, sigma_r[r])
                for r in ROUNDS
            },
        }
        loro[key] = leave_one_round_out(rounds, tau, sigma)
        loro_sensitivity[key] = leave_one_round_out(rounds, tau, sigma)
        halves[key] = half_split_validation(rounds, tau, sigma)

    # The pre-registered rule is monotone by construction; say so with the numbers.
    ordered = sorted(loro, key=lambda key: math.inf if key == "inf" else float(key))
    loro_values = [loro[key]["meanRmse"] for key in ordered]
    # Non-increasing in tau: the fit error of the held-out round can only fall as
    # the constraint on its N0 is relaxed. That is arithmetic, not evidence.
    non_increasing = all(
        later <= earlier + 1e-12 for earlier, later in zip(loro_values, loro_values[1:])
    )
    loro_best = min(ordered, key=lambda key: loro[key]["meanRmse"])

    half_values = [halves[key]["meanRmse"] for key in ordered]
    best_half = min(ordered, key=lambda key: halves[key]["meanRmse"])
    psi_sd_free = primary["inf"]["psiSd"]
    psi_sd_shared = primary["0"]["psiSd"]

    return {
        "kind": "ecolab.accuracy-partial-pooling-n0",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/partial_pooling_n0.py",
        "protocol": "docs/sigma-audit-design.md sections 4 and 8 (committed before this script existed)",
        "inputs": {
            "dataset": "figshare-cond00007-cross-round-v1",
            "rounds": {r: rounds[r]["curveCount"] for r in ROUNDS},
            "sigma": sigma,
            "sigmaSource": "accuracy-sigma-audit.json, Cond00007 pooled per-curve RMSE (conservative primary arm)",
            "tauGrid": ["inf" if math.isinf(t) else t for t in TAU_GRID],
            "log10K": LOG10_K,
        },
        "fullData": {
            key: {
                "mu": entry["mu"],
                "psiSd": entry["psiSd"],
                "totalSse": entry["totalSse"],
                "rounds": {
                    r: {
                        "psiLog10": fit["psiLog10"],
                        "log10N0": fit["log10N0"],
                        "sse": fit["sse"],
                    }
                    for r, fit in entry["rounds"].items()
                },
            }
            for key, entry in primary.items()
        },
        "leaveOneRoundOut": {
            "rule": "pre-registered: RMSE on the held-out round's mean curve",
            "perTau": loro,
            "bestTau": loro_best,
            "nonIncreasingInTau": non_increasing,
            "structurallyBiasedTowardInfinity": non_increasing and loro_best == "inf",
            "why": (
                "the held-out round's psi, baseline and scale are fitted to its own data, "
                "so constraining its N0 can only raise the fit error. The criterion is "
                "minimised at tau = infinity for arithmetic reasons, not because sharing "
                "is worthless. Reported as the pre-registered result, and not used to "
                "pick a tau."
            ),
        },
        "halfSplitValidation": {
            "rule": "post-hoc, not pre-registered: RMSE on the held-out half of a round's curves",
            "perTau": halves,
            "bestTau": best_half,
            "gainVsNoSharing": 1.0 - halves[best_half]["meanRmse"] / halves["inf"]["meanRmse"],
            "whyNotPreRegistered": (
                "the pre-registered criterion cannot distinguish the taus, so a criterion "
                "that can had to be added. It is labelled post-hoc so nobody mistakes it "
                "for the rule that was declared first."
            ),
        },
        "psiSd": {
            "sharedN0": psi_sd_shared,
            "freeN0": psi_sd_free,
            "relativeChange": psi_sd_shared / psi_sd_free - 1.0,
            "note": "forcing one N0 across rounds compresses the between-round spread of psi_max; this is the same direction B10 reported at curve level (84.2%)",
        },
        "sensitivity": {
            "note": "sigma_r = pooled misfit / sqrt(n_r); see protocol section 8",
            "fullData": sensitivity,
        },
        "applied": False,
        "appliedNote": "Research report only. src/ untouched, no version bump, nothing enters the engine.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()

    document = build()
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if arguments.check:
        if OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("partial pooling does not reproduce the frozen file")
        print("partial pooling reproduces the frozen file exactly")
        return

    OUT.write_text(payload, encoding="utf-8")
    print(f"sigma = {document['inputs']['sigma']:.6f}")
    print(f"{'tau':>6} {'psiSd':>8} {'totalSse':>10} {'LORO':>8} {'half':>8} {'mu':>7}")
    for key, entry in document["fullData"].items():
        print(
            f"{key:>6} {entry['psiSd']:8.5f} {entry['totalSse']:10.6f} "
            f"{document['leaveOneRoundOut']['perTau'][key]['meanRmse']:8.5f} "
            f"{document['halfSplitValidation']['perTau'][key]['meanRmse']:8.5f} "
            f"{entry['mu']:7.4f}"
        )
    print(
        f"LORO best tau: {document['leaveOneRoundOut']['bestTau']} "
        f"(non-increasing in tau: {document['leaveOneRoundOut']['nonIncreasingInTau']})"
    )
    print(
        f"half-split best tau: {document['halfSplitValidation']['bestTau']} "
        f"gain vs no sharing: {document['halfSplitValidation']['gainVsNoSharing'] * 100:.2f}%"
    )
    print(
        f"psi SD shared {document['psiSd']['sharedN0']:.5f} vs free "
        f"{document['psiSd']['freeN0']:.5f} ({document['psiSd']['relativeChange'] * 100:+.1f}%)"
    )
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
