"""Small helpers for deterministic JSON result files and relative differences."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _sanitize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value]
    if hasattr(value, "tolist") and not isinstance(value, (str, bytes)):
        # numpy arrays and scalars
        return _sanitize(value.tolist())
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
        return value
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    # numpy scalars and similar
    if hasattr(value, "item"):
        return _sanitize(value.item())
    return str(value)


def write_json(name: str, payload: dict, directory: Path | None = None) -> Path:
    target_dir = directory or RESULTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / name
    with path.open("w", encoding="utf-8") as handle:
        json.dump(_sanitize(payload), handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    return path


def relative_difference(left: float, right: float) -> float | None:
    if left is None or right is None:
        return None
    scale = max(abs(left), abs(right), 1e-300)
    return abs(left - right) / scale
