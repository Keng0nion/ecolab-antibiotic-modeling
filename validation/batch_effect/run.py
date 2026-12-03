"""Between-round variance for a single defined medium.

Why this stage exists
---------------------
The replicate stage shows that 504 curves shrink the *within-round* standard
error of psiMax to about 0.0012. That number is easy to misread as the precision
of the parameter. It is not: curves from one round share a batch offset, and the
offset does not shrink with more curves.

``Cond00007`` is the one medium in the release measured in two rounds (12 curves
in Round01, 504 in Round04). Comparing the two round-level estimates separates
the two variance components:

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


def _round_summary(curves: dict[str, list[dict]], parameters) -> dict:
    psis, n0s, rmses, variances = [], [], [], []
    for unit_id, rows in curves.items():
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


def run_batch_effect(parameters=None) -> dict:
    parameters = parameters or load_growth_model_parameters()
    dataset = load_cross_round()
    grouped = _group(dataset)

    rounds = {round_id: _round_summary(curves, parameters) for round_id, curves in grouped.items()}
    ordered = sorted(rounds.items(), key=lambda item: item[0])

    between = None
    if len(ordered) >= 2:
        first_id, first = ordered[0]
        second_id, second = ordered[1]
        difference = abs(second["randomEffects"]["estimate"] - first["randomEffects"]["estimate"])
        se_first = first["randomEffects"]["standardError"] or 0.0
        se_second = second["randomEffects"]["standardError"] or 0.0
        combined = float(np.sqrt(se_first**2 + se_second**2))
        z_score = difference / combined if combined > 0 else None
        # With two rounds the between-round SD is estimated as |difference|/sqrt(2),
        # which is the method-of-moments value for a symmetric two-group split.
        sd_estimate = difference / np.sqrt(2.0)
        between = {
            "rounds": [first_id, second_id],
            "difference": difference,
            "combinedWithinStandardError": combined,
            "zScore": z_score,
            "betweenRoundStandardDeviation": float(sd_estimate),
            "significantlyDifferent": bool(z_score is not None and abs(z_score) > 1.96),
        }

    implication = None
    if between is not None:
        within = min(
            rounds[round_id]["randomEffects"]["standardError"] or float("inf")
            for round_id in between["rounds"]
        )
        between_sd = between["betweenRoundStandardDeviation"]
        total = float(np.sqrt(within**2 + between_sd**2))
        implication = {
            "withinRoundStandardError": float(within),
            "betweenRoundStandardDeviation": float(between_sd),
            "ratio": float(between_sd / within) if within > 0 else None,
            "trueUncertainty": total,
            "interpretation": (
                "The within-round standard error is what more curves buy. The between-round "
                "standard deviation is what they cannot buy. A deployed parameter should carry "
                "the total, not the within-round term."
            ),
        }

    return {
        "kind": "ecolab.validation.batch_effect",
        "schemaVersion": "1.0.0",
        "dataset": {
            "id": DATASET_ID,
            "conditionId": dataset["metadata"].get("conditionId"),
            "source": dataset["metadata"].get("source"),
            "selection": dataset["metadata"].get("selection"),
            "verification": dataset["metadata"].get("verification"),
        },
        "rounds": rounds,
        "betweenRound": between,
        "implication": implication,
        "interpretation": (
            "Curves from one round share a batch offset. The between-round difference here is "
            "measured, not modelled: the same medium, the same nominal protocol, two rounds."
        ),
    }


def main() -> dict:
    result = run_batch_effect()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return result


if __name__ == "__main__":
    main()
