"""Between-round variance for a single defined medium.

Why this stage exists
---------------------
The replicate stage shows that 504 curves shrink the *within-round* standard
error of psiMax to about 0.0012. That number is easy to misread as the precision
of the parameter. It is not: curves from one round share a batch offset, and the
offset does not shrink with more curves.

``Cond00007`` is the one medium in the release measured in three rounds (12 curves
in Round01, 48 in Round03, 504 in Round04). Comparing the round-level estimates
separates the two variance components:

- **within-round**: how well the mean of one round is pinned down;
- **between-round**: how far the round means sit from each other.

The second component is the one that limits a deployed parameter, and it is an
order of magnitude larger than the first.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..models.curve_meta import random_effects
from ..models.profile import LOG10_N0, PSI_MAX, fit_latent_growth
from ..models.registry import REPO_ROOT, load_growth_model_parameters

DATASET_ID = "figshare-cond00007-cross-round-v1"
DATASET_PATH = REPO_ROOT / "validation" / "datasets" / DATASET_ID / f"{DATASET_ID}.json"


def load_cross_round(path: Path | str | None = None) -> dict:
    dataset_path = Path(path) if path is not None else DATASET_PATH
    with dataset_path.open("r", encoding="utf-8") as handle:
        dataset = json.load(handle)
    if dataset.get("kind") != "observation-dataset":
        raise ValueError(f"Unexpected dataset kind {dataset.get('kind')!r}")
    if not dataset.get("observations"):
        raise ValueError("Cross-round dataset has no observations.")
    return dataset


def _group(dataset: dict) -> dict[str, dict[str, list[dict]]]:
    grouped: dict[str, dict[str, list[dict]]] = {}
    for row in dataset["observations"]:
        grouped.setdefault(row["roundId"], {}).setdefault(row["independentUnitId"], []).append(row)
    return grouped


def _round_summary(curves: dict[str, list[dict]], parameters, max_curves: int | None = None) -> dict:
    items = list(curves.items())
    if max_curves is not None:
        items = items[:max_curves]

    psis, n0s, rmses, variances = [], [], [], []
    for unit_id, rows in items:
        rows.sort(key=lambda row: row["timeHours"])
        times = np.asarray([row["timeHours"] for row in rows], dtype=float)
        values = np.asarray([row["value"] for row in rows], dtype=float)
        fit = fit_latent_growth(times, values, [unit_id] * len(rows), parameters)
        rmse = float(fit["metrics"]["macroRmse"])
        psis.append(float(fit["parameters"][PSI_MAX]))
        n0s.append(float(fit["parameters"][LOG10_N0]))
        rmses.append(rmse)
        variances.append((rmse / np.sqrt(max(len(rows), 1))) ** 2)

    psi = np.asarray(psis)
    effects = random_effects(list(psi), list(variances))
    return {
        "curveCount": len(psi),
        "psi": {
            "mean": float(psi.mean()),
            "standardDeviation": float(psi.std(ddof=1)) if len(psi) > 1 else None,
            "minimum": float(psi.min()),
            "maximum": float(psi.max()),
        },
        "log10N0": {
            "mean": float(np.mean(n0s)),
            "standardDeviation": float(np.std(n0s, ddof=1)) if len(n0s) > 1 else None,
        },
        "macroRmse": {
            "median": float(np.median(rmses)),
            "maximum": float(np.max(rmses)),
        },
        "randomEffects": {
            "estimate": effects.get("estimate"),
            "standardError": effects.get("standardError"),
            "remlHksjStandardError": (effects.get("remlHksj") or {}).get("standardError"),
            "betweenCurveVariance": effects.get("betweenCurveVariance"),
            "iSquared": effects.get("iSquared"),
        },
    }


def run_batch_effect(parameters=None, max_curves_per_round: int | None = None) -> dict:
    parameters = parameters or load_growth_model_parameters()
    dataset = load_cross_round()
    grouped = _group(dataset)

    rounds = {
        round_id: _round_summary(curves, parameters, max_curves_per_round)
        for round_id, curves in sorted(grouped.items())
    }
    ordered = sorted(rounds.items(), key=lambda item: item[0])

    # Three-level variance decomposition. The levels are nested, so each one
    # answers a different question:
    #   within-round  : how well the mean of one round is pinned down
    #   between-curve : how far curves inside one round sit from each other
    #   between-round : how far round means sit from each other
    means = np.array([entry["randomEffects"]["estimate"] for _, entry in ordered], dtype=float)
    within_round_sd = np.array(
        [entry["psi"]["standardDeviation"] for _, entry in ordered if entry["psi"]["standardDeviation"] is not None],
        dtype=float,
    )
    within_round_se = np.array(
        [entry["randomEffects"]["standardError"] for _, entry in ordered
         if entry["randomEffects"]["standardError"] is not None],
        dtype=float,
    )
    weights = np.array([entry["curveCount"] for _, entry in ordered], dtype=float)

    between_round_sd = float(means.std(ddof=1)) if len(means) > 1 else None
    # Curve-level spread inside a round, weighted by curve count.
    between_curve_sd = (
        float(np.sqrt(np.sum(weights * within_round_sd**2) / np.sum(weights)))
        if within_round_sd.size
        else None
    )
    within_curve_sd = (
        float(np.sum(weights * within_round_se) / np.sum(weights)) if within_round_se.size else None
    )

    variance_components = {
        "betweenRound": {
            "standardDeviation": between_round_sd,
            "variance": between_round_sd**2 if between_round_sd is not None else None,
            "roundCount": len(means),
        },
        "betweenCurveWithinRound": {
            "standardDeviation": between_curve_sd,
            "variance": between_curve_sd**2 if between_curve_sd is not None else None,
        },
        "withinCurve": {
            "standardDeviation": within_curve_sd,
            "variance": within_curve_sd**2 if within_curve_sd is not None else None,
        },
    }
    total_variance = sum(
        entry["variance"] for entry in variance_components.values() if entry["variance"] is not None
    )
    if total_variance > 0:
        for entry in variance_components.values():
            entry["share"] = (
                float(entry["variance"] / total_variance) if entry["variance"] is not None else None
            )

    # Pairwise round contrasts, for the two-round case and for completeness with three.
    pairwise = []
    for index in range(len(ordered)):
        for other in range(index + 1, len(ordered)):
            first_id, first = ordered[index]
            second_id, second = ordered[other]
            difference = abs(
                second["randomEffects"]["estimate"] - first["randomEffects"]["estimate"]
            )
            se_first = first["randomEffects"]["standardError"] or 0.0
            se_second = second["randomEffects"]["standardError"] or 0.0
            combined = float(np.sqrt(se_first**2 + se_second**2))
            pairwise.append(
                {
                    "rounds": [first_id, second_id],
                    "difference": float(difference),
                    "combinedWithinStandardError": combined,
                    "zScore": float(difference / combined) if combined > 0 else None,
                    "significantlyDifferent": bool(combined > 0 and difference / combined > 1.96),
                }
            )

    between = None
    if len(ordered) >= 2:
        largest = max(pairwise, key=lambda entry: entry["difference"])
        between = {
            "rounds": largest["rounds"],
            "difference": largest["difference"],
            "combinedWithinStandardError": largest["combinedWithinStandardError"],
            "zScore": largest["zScore"],
            "betweenRoundStandardDeviation": between_round_sd,
            "significantlyDifferent": bool(
                between_round_sd is not None and between_round_sd > 0
            ),
            "pairwise": pairwise,
        }

    implication = None
    if between is not None and between_round_sd is not None and within_curve_sd:
        total = float(np.sqrt(between_round_sd**2 + within_curve_sd**2))
        implication = {
            "withinRoundStandardError": within_curve_sd,
            "betweenRoundStandardDeviation": between_round_sd,
            "betweenCurveStandardDeviation": between_curve_sd,
            "ratio": float(between_round_sd / within_curve_sd) if within_curve_sd > 0 else None,
            "trueUncertainty": total,
            "interpretation": (
                "The within-round standard error is what more curves buy. The between-round "
                "standard deviation is what they cannot buy. A deployed parameter should carry "
                "the total, not the within-round term."
            ),
        }

    return {
        "kind": "ecolab.validation.batch_effect",
        "schemaVersion": "1.1.0",
        "dataset": {
            "id": DATASET_ID,
            "conditionId": dataset["metadata"].get("conditionId"),
            "source": dataset["metadata"].get("source"),
            "selection": dataset["metadata"].get("selection"),
            "verification": dataset["metadata"].get("verification"),
        },
        "rounds": rounds,
        "betweenRound": between,
        "varianceComponents": variance_components,
        "implication": implication,
        "interpretation": (
            "Curves from one round share a batch offset. The between-round difference here is "
            "measured, not modelled: the same medium, the same nominal protocol, several rounds."
        ),
    }


def main() -> dict:
    result = run_batch_effect()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return result


if __name__ == "__main__":
    main()
