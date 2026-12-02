"""Read the repository's canonical observation dataset.

The file under ``data/datasets/figshare-bw25113-growth-v1`` is a normalised
``ecolab.observation-dataset``: uncensored OD600, one row per observation, with
an explicit ``role`` (``training`` / ``validation``) and an
``independentUnitId`` identifying a complete curve.

This loader is intentionally thin. It does not re-implement the project's
import/QC pipeline; it reads the canonical artefact that the pipeline produced
and checks the invariants this validation relies on.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

import numpy as np

from ..models.registry import REPO_ROOT

DEFAULT_DATASET_PATH = (
    REPO_ROOT
    / "data"
    / "datasets"
    / "figshare-bw25113-growth-v1"
    / "figshare-bw25113-growth-v1.json"
)


def load_observations(path: Path | str | None = None) -> dict:
    """Load the canonical dataset and validate its structure."""

    dataset_path = Path(path) if path is not None else DEFAULT_DATASET_PATH
    with dataset_path.open("r", encoding="utf-8") as handle:
        dataset = json.load(handle)

    if dataset.get("kind") != "observation-dataset":
        raise ValueError(f"Unexpected dataset kind {dataset.get('kind')!r}")

    observations = dataset.get("observations")
    if not isinstance(observations, list) or not observations:
        raise ValueError("Dataset has no observations.")

    required = {"observationId", "independentUnitId", "role", "timeHours", "value", "measurementType", "censoring"}
    for index, row in enumerate(observations):
        missing = required.difference(row)
        if missing:
            raise ValueError(f"observations[{index}] is missing fields {sorted(missing)}")
        if row["measurementType"] != "od600":
            raise ValueError("This validation only supports od600 observations.")
        if row["censoring"] != "none":
            raise ValueError("This validation only supports uncensored observations.")
        if not np.isfinite(row["timeHours"]) or not np.isfinite(row["value"]):
            raise ValueError("Observation time/value must be finite.")

    identifiers = [row["observationId"] for row in observations]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Observation IDs must be unique.")

    dataset["_path"] = str(dataset_path)
    return dataset


def split_by_role(dataset: dict) -> dict[str, list[dict]]:
    roles: dict[str, list[dict]] = {}
    for row in dataset["observations"]:
        roles.setdefault(row["role"], []).append(row)
    return roles


def role_arrays(rows: Sequence[dict]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Return ``(times, values, unit_ids)`` for a set of observation rows."""

    times = np.asarray([row["timeHours"] for row in rows], dtype=float)
    values = np.asarray([row["value"] for row in rows], dtype=float)
    unit_ids = [row["independentUnitId"] for row in rows]
    return times, values, unit_ids


def trajectories(rows: Sequence[dict]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Group observations into complete curves sorted by time."""

    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["independentUnitId"], []).append(row)

    result: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for unit_id, unit_rows in grouped.items():
        ordered = sorted(unit_rows, key=lambda row: row["timeHours"])
        times = np.asarray([row["timeHours"] for row in ordered], dtype=float)
        values = np.asarray([row["value"] for row in ordered], dtype=float)
        if np.any(np.diff(times) <= 0):
            raise ValueError(f"Trajectory {unit_id} has duplicate or unsorted times.")
        result[unit_id] = (times, values)
    return result
