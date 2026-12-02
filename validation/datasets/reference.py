"""Golden reference values recorded by the JavaScript implementation.

The versioned example under ``data/examples`` is the project's own published
result for the fixed ``small`` preset and seed ``123456789``. Reading it here
means the Python program is compared against a *recorded artefact* rather than
against values copied by hand into a test file.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..models.registry import REPO_ROOT

REFERENCE_EXAMPLE = REPO_ROOT / "data" / "examples" / "ecolab-stage6-research-6.2.0.json"


def _as_dict(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def load_reference_result(path: Path | str | None = None) -> dict | None:
    """Return the recorded training fit and profile ranges, or ``None``.

    ``None`` means the artefact is absent (for example in a trimmed checkout);
    callers should skip rather than fail.
    """

    example_path = Path(path) if path is not None else REFERENCE_EXAMPLE
    if not example_path.exists():
        return None

    with example_path.open("r", encoding="utf-8") as handle:
        example = json.load(handle)

    package = example.get("researchPackage") or {}
    artifacts = _as_dict(package.get("contents", {}).get("artifacts", {}))
    result = artifacts.get("scientific-result")
    if result is None:
        return None
    result = _as_dict(result)

    training = result.get("training") or {}
    fitted = training.get("fittedBiologicalParameters") or {}
    layer = training.get("profiledObservationLayer") or {}
    metrics = training.get("metrics") or {}
    profile = (training.get("fitDiagnostics") or {}).get("profileLikelihood") or {}

    ranges = {
        name: entry.get("profileCompatibleRange95")
        for name, entry in (profile.get("parameters") or {}).items()
    }

    growth = result.get("growthComparison") or {}
    development = growth.get("development") or {}
    selection = growth.get("selection") or {}

    return {
        "source": str(example_path.relative_to(REPO_ROOT)),
        "artifactVersion": example.get("artifactVersion"),
        "applicationVersion": (example.get("generatedFrom") or {}).get("application"),
        "seed": (result.get("seeds") or {}).get("root"),
        "training": {
            "parameters": fitted,
            "nuisance": {
                "baselineOd": layer.get("baselineOd"),
                "scaleOd": layer.get("scaleOd"),
                "activeConstraint": layer.get("activeConstraint"),
            },
            "metrics": {
                "macroRmse": metrics.get("macroRmse"),
                "pooledRmse": metrics.get("pooledRmse"),
                "mae": metrics.get("mae"),
                "observationCount": metrics.get("observationCount"),
                "independentUnitCount": metrics.get("independentUnitCount"),
            },
            "status": training.get("status"),
            "profileLikelihood": {
                "status": profile.get("status"),
                "method": profile.get("method"),
                "pointCount": profile.get("pointCount"),
                "threshold95": profile.get("likelihoodRatioThreshold95"),
                "ranges": ranges,
            },
        },
        "growthComparison": {
            "selectedModel": selection.get("selectedModel"),
            "developmentMacroRmse": (
                (development.get("selected") or {}).get("metrics") or {}
            ).get("macroRmse"),
            "baselineDevelopmentMacroRmse": (
                (development.get("baseline") or {}).get("metrics") or {}
            ).get("macroRmse"),
        },
    }
