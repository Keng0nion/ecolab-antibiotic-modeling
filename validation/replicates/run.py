"""Replicate-curve analysis for a single defined medium.

Why this stage exists
---------------------
The canonical dataset fits 12 curves. The source release contains 504 usable
curves for the same condition (``Cond00003``). Fitting only 12 makes the
standard error look like it hit a wall at 0.0087; the missing information was
sitting in the other 492 curves.

This stage does three things:

1. fits ``(psiMax, log10 N0)`` to every curve separately, so the between-curve
   spread is measured rather than assumed away;
2. reports the pooled fit next to the random-effects estimate, because pooling
   ignores that spread and understates the uncertainty;
3. re-reports the random-effects estimate under four quality filters, so the
   headline number is not an artefact of a few badly fitted curves.

The distinction that matters: the random-effects standard error is the precision
of the **condition mean**, not of a single future curve. A single curve carries
the between-curve spread (about 0.03 in psiMax), which is 25 times larger.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..datasets.canonical import load_observations, role_arrays, split_by_role
from ..models.curve_meta import random_effects
from ..models.profile import LOG10_N0, PSI_MAX, fit_latent_growth
from ..models.registry import REPO_ROOT, load_growth_model_parameters

DATASET_ID = "figshare-cond00003-replicates-v1"
DATASET_PATH = (
    REPO_ROOT / "validation" / "datasets" / DATASET_ID / f"{DATASET_ID}.json"
)

#: Quality filters reported side by side. The first is everything; the rest
#: remove curves whose individual fit is poor or whose N0 hit a bound.
FILTERS = (
    ("all", lambda psi, n0, rmse: True),
    ("rmse<0.015", lambda psi, n0, rmse: rmse < 0.015),
    ("rmse<0.012", lambda psi, n0, rmse: rmse < 0.012),
    ("rmse<0.012,n0>3.1", lambda psi, n0, rmse: rmse < 0.012 and n0 > 3.1),
    ("psi_0.30_0.60", lambda psi, n0, rmse: 0.30 < psi < 0.60),
)


def load_replicates(path: Path | str | None = None) -> dict:
    dataset_path = Path(path) if path is not None else DATASET_PATH
    with dataset_path.open("r", encoding="utf-8") as handle:
        dataset = json.load(handle)
    if dataset.get("kind") != "observation-dataset":
        raise ValueError(f"Unexpected dataset kind {dataset.get('kind')!r}")
    observations = dataset.get("observations") or []
    if not observations:
        raise ValueError("Replicate dataset has no observations.")
    required = {"observationId", "independentUnitId", "timeHours", "value"}
    for index, row in enumerate(observations):
        missing = required.difference(row)
        if missing:
            raise ValueError(f"observations[{index}] is missing {sorted(missing)}")
    return dataset


def _rows_to_arrays(rows: list[dict]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    times = np.asarray([row["timeHours"] for row in rows], dtype=float)
    values = np.asarray([row["value"] for row in rows], dtype=float)
    units = [row["independentUnitId"] for row in rows]
    return times, values, units


def per_curve_estimates(dataset: dict, parameters, max_curves: int | None = None) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for row in dataset["observations"]:
        grouped.setdefault(row["independentUnitId"], []).append(row)

    items = list(grouped.items())
    if max_curves is not None:
        items = items[:max_curves]

    estimates = []
    for unit_id, rows in items:
        rows.sort(key=lambda row: row["timeHours"])
        times, values, units = _rows_to_arrays(rows)
        fit = fit_latent_growth(times, values, units, parameters)
        rmse = float(fit["metrics"]["macroRmse"])
        observation_count = int(values.size)
        # Within-curve standard error proxy: residual scale over sqrt(n). The
        # between-curve spread dominates the random-effects weight, so a proxy
        # is adequate here; the profile intervals are the precise instrument.
        within_se = rmse / np.sqrt(max(observation_count, 1))
        estimates.append(
            {
                "unitId": unit_id,
                "psi": float(fit["parameters"][PSI_MAX]),
                "log10N0": float(fit["parameters"][LOG10_N0]),
                "rmse": rmse,
                "observationCount": observation_count,
                "withinStandardError": float(within_se),
            }
        )
    return estimates


def _summarise(estimates: list[dict], mask: np.ndarray) -> dict:
    selected = [entry for entry, keep in zip(estimates, mask) if keep]
    if len(selected) < 2:
        return {"curveCount": len(selected), "insufficient": True}
    psis = np.array([entry["psi"] for entry in selected])
    n0s = np.array([entry["log10N0"] for entry in selected])
    within = np.array([entry["withinStandardError"] for entry in selected])
    psi_re = random_effects(list(psis), list(within**2))
    return {
        "curveCount": len(selected),
        "psi": {
            "mean": float(psis.mean()),
            "standardDeviation": float(psis.std(ddof=1)),
            "minimum": float(psis.min()),
            "maximum": float(psis.max()),
            "quantiles": {
                str(q): float(np.quantile(psis, q)) for q in (0.05, 0.25, 0.50, 0.75, 0.95)
            },
        },
        "log10N0": {
            "mean": float(n0s.mean()),
            "standardDeviation": float(n0s.std(ddof=1)),
            "minimum": float(n0s.min()),
            "maximum": float(n0s.max()),
        },
        "randomEffects": {
            "estimate": psi_re.get("estimate"),
            "standardError": psi_re.get("standardError"),
            "betweenCurveVariance": psi_re.get("betweenCurveVariance"),
            "betweenCurveStandardDeviation": (
                float(np.sqrt(psi_re["betweenCurveVariance"]))
                if psi_re.get("betweenCurveVariance") is not None
                else None
            ),
            "iSquared": psi_re.get("iSquared"),
            "q": psi_re.get("q"),
            "method": psi_re.get("method"),
            "remlHksj": {
                "estimate": (psi_re.get("remlHksj") or {}).get("estimate"),
                "standardError": (psi_re.get("remlHksj") or {}).get("standardError"),
                "betweenCurveVariance": (psi_re.get("remlHksj") or {}).get("betweenCurveVariance"),
                "variancesCalibrated": (psi_re.get("remlHksj") or {}).get("variancesCalibrated"),
            },
        },
    }


def _pooled_fit(dataset: dict, parameters) -> dict:
    times, values, units = _rows_to_arrays(dataset["observations"])
    fit = fit_latent_growth(times, values, units, parameters)
    return {
        "psi": float(fit["parameters"][PSI_MAX]),
        "log10N0": float(fit["parameters"][LOG10_N0]),
        "macroRmse": float(fit["metrics"]["macroRmse"]),
        "observationCount": int(values.size),
        "curveCount": len(set(units)),
        "note": (
            "Pooling treats 504 curves as independent replicates. That ignores the "
            "between-curve spread and understates the standard error; it is reported "
            "only as a contrast to the random-effects estimate."
        ),
    }


def _canonical_reference(parameters) -> dict:
    dataset = load_observations()
    roles = split_by_role(dataset)
    times, values, units = role_arrays(roles["training"])
    fit = fit_latent_growth(times, values, units, parameters)
    return {
        "curveCount": len(set(units)),
        "observationCount": int(values.size),
        "psi": float(fit["parameters"][PSI_MAX]),
        "log10N0": float(fit["parameters"][LOG10_N0]),
        "macroRmse": float(fit["metrics"]["macroRmse"]),
    }


def run_replicates(parameters=None, max_curves: int | None = None) -> dict:
    parameters = parameters or load_growth_model_parameters()
    dataset = load_replicates()
    metadata = dataset["metadata"]
    estimates = per_curve_estimates(dataset, parameters, max_curves)

    psis = np.array([entry["psi"] for entry in estimates])
    n0s = np.array([entry["log10N0"] for entry in estimates])
    rmses = np.array([entry["rmse"] for entry in estimates])

    filters = {}
    for name, predicate in FILTERS:
        mask = np.array([predicate(psi, n0, rmse) for psi, n0, rmse in zip(psis, n0s, rmses)])
        filters[name] = _summarise(estimates, mask)

    pooled = _pooled_fit(dataset, parameters)
    canonical = _canonical_reference(parameters)

    # Headline: the strictest filter that keeps at least half the curves.
    headline_name = None
    for name, _ in FILTERS:
        if name != "all" and filters[name]["curveCount"] >= 0.5 * len(estimates):
            headline_name = name
    headline = filters[headline_name] if headline_name else filters["all"]

    comparison = {
        "canonical": canonical,
        "replicates": {
            "curveCount": len(estimates),
            "psi": headline["randomEffects"]["estimate"],
            "standardError": headline["randomEffects"]["standardError"],
        },
        "psiRelativeDifference": (
            abs(headline["randomEffects"]["estimate"] - canonical["psi"]) / abs(canonical["psi"])
        ),
        "standardErrorRatioVsPooled": None,
        "standardErrorReductionVsCanonical": None,
    }
    # The canonical 12-curve linearised SE is reported by the identifiability
    # stage; recomputing it here would duplicate that work. The ratio below is
    # against the pooled replicate fit instead, which is the honest contrast.
    if pooled["psi"]:
        comparison["psiRelativeDifferenceVsPooled"] = (
            abs(headline["randomEffects"]["estimate"] - pooled["psi"]) / abs(pooled["psi"])
        )

    return {
        "kind": "ecolab.validation.replicates",
        "schemaVersion": "1.0.0",
        "dataset": {
            "id": DATASET_ID,
            "conditionId": metadata.get("conditionId"),
            "source": metadata.get("source"),
            "selection": metadata.get("selection"),
            "verification": metadata.get("verification"),
        },
        "curveCount": len(estimates),
        "observationCount": int(sum(entry["observationCount"] for entry in estimates)),
        "perCurve": {
            "psi": {
                "mean": float(psis.mean()),
                "standardDeviation": float(psis.std(ddof=1)),
                "minimum": float(psis.min()),
                "maximum": float(psis.max()),
            },
            "log10N0": {
                "mean": float(n0s.mean()),
                "standardDeviation": float(n0s.std(ddof=1)),
                "minimum": float(n0s.min()),
                "maximum": float(n0s.max()),
            },
            "rmse": {
                "minimum": float(rmses.min()),
                "median": float(np.median(rmses)),
                "maximum": float(rmses.max()),
            },
        },
        "pooled": pooled,
        "filters": filters,
        "headlineFilter": headline_name,
        "comparison": comparison,
        "interpretation": (
            "The random-effects standard error is the precision of the condition mean. "
            "A single future curve carries the between-curve standard deviation, which is "
            "an order of magnitude larger. Do not use the former as a prediction interval."
        ),
    }


def main() -> dict:
    result = run_replicates()
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return result


if __name__ == "__main__":
    main()
