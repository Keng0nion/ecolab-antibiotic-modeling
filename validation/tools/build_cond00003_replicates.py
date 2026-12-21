#!/usr/bin/env python3
"""Build the Cond00003 replicate dataset from the Aida & Ying figshare release.

Why this exists
---------------
The repository's canonical dataset uses 12 curves from ``Cond00003``. The source
release contains **540** curves for that same condition (528 in Round01, 12 in
Round04). Discarding 97.6% of the replicates is what made the standard error
look like it had hit a wall; the data was there all along.

This script rebuilds the replicate bundle deterministically:

1. read the source XLSX files (downloading only if absent);
2. verify Round01 against the MD5 published by the figshare API;
3. join the evaluation table by exact ``Label`` and keep ``Cond00003``;
4. keep curves with at least ``MINIMUM_OBSERVATIONS`` finite points in the
   0.5-22 h window;
5. cross-check the 12 canonical curves point by point against the repository
   dataset, and refuse to write anything if they disagree.

Usage
-----
    python validation/tools/build_cond00003_replicates.py --raw <dir with xlsx>

If ``--raw`` is omitted the files are fetched from figshare into a cache
directory. The output is deterministic: the same inputs produce byte-identical
JSON.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

import numpy as np

VALIDATION_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = VALIDATION_ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DATASET_ID = "figshare-cond00003-replicates-v1"
OUTPUT_DIR = VALIDATION_ROOT / "datasets" / DATASET_ID
CANONICAL_JSON = REPO_ROOT / "data" / "datasets" / "figshare-bw25113-growth-v1" / "figshare-bw25113-growth-v1.json"

CONDITION_ID = "Cond00003"
TIME_WINDOW = (0.5, 22.0)
MINIMUM_OBSERVATIONS = 40

# Published by https://api.figshare.com/v2/articles/28342064
SOURCE_FILES = {
    "round01": {
        "name": "BW25113_Growth_Round01.xlsx",
        "file_id": 53453711,
        "bytes": 1004441,
        "md5": "c24e2d5b0b54c79a55b11d8868e73ad8",
        "sha256": "d81c738fdf7885195203de9b8b28bc221cf81992dffe1288c42b81aa6876d921",
    },
    "evaluation": {
        "name": "BW25113_GrowthDataEvaluation.xlsx",
        "file_id": 53453777,
        "bytes": 769714,
        "md5": "6df4248797486cb5ecbafd598fb7d28e",
        "sha256": "2ae299c04f6a4de7401d3896413030db050b28691764be7940da471f351e03b1",
    },
}

SOURCE = {
    "title": "Bacterial growth profiles across one-thousand chemical-defined media",
    "authors": ["Honoka Aida", "Bei-Wen Ying"],
    "datasetDoi": "10.6084/m9.figshare.28342064.v1",
    "articleDoi": "10.1038/s41597-025-05356-3",
    "url": "https://figshare.com/articles/dataset/Bacterial_growth_profiles_across_one-thousand_chemical-defined_media/28342064",
    "publishedDate": "2025-05-23T01:20:20Z",
    "license": "CC-BY-4.0",
}


def _digest(path: Path) -> tuple[str, str]:
    md5 = hashlib.md5()
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            md5.update(chunk)
            sha.update(chunk)
    return md5.hexdigest(), sha.hexdigest()


def _ensure_file(raw_dir: Path, spec: dict) -> Path:
    path = raw_dir / spec["name"]
    if path.exists():
        return path
    raw_dir.mkdir(parents=True, exist_ok=True)
    url = f"https://ndownloader.figshare.com/files/{spec['file_id']}"
    print(f"  downloading {spec['name']} ...", flush=True)
    urllib.request.urlretrieve(url, path)
    return path


def _verify(path: Path, spec: dict) -> dict:
    md5, sha = _digest(path)
    size = path.stat().st_size
    if md5 != spec["md5"]:
        raise SystemExit(f"{path.name}: MD5 mismatch ({md5} != {spec['md5']})")
    if sha != spec["sha256"]:
        raise SystemExit(f"{path.name}: SHA-256 mismatch ({sha} != {spec['sha256']})")
    if size != spec["bytes"]:
        raise SystemExit(f"{path.name}: size mismatch ({size} != {spec['bytes']})")
    return {"name": path.name, "bytes": size, "md5": md5, "sha256": sha}


def _read_curves(path: Path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    import openpyxl

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook[workbook.sheetnames[0]]
    rows = worksheet.iter_rows(values_only=True)
    header = [str(value) if value is not None else None for value in next(rows)]
    columns: dict[str, int] = {name: index for index, name in enumerate(header) if name}
    times: list[float] = []
    series: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        if row[0] is None:
            continue
        times.append(float(row[0]))
        for name, index in columns.items():
            if index == 0:
                continue
            value = row[index] if index < len(row) else None
            series[name].append(float(value) if isinstance(value, (int, float)) else float("nan"))
    workbook.close()
    return np.asarray(times), {name: np.asarray(values) for name, values in series.items()}


def _condition_labels(evaluation_path: Path) -> list[str]:
    import openpyxl

    workbook = openpyxl.load_workbook(evaluation_path, read_only=True, data_only=True)
    worksheet = workbook["Sheet1"]
    labels: list[str] = []
    for row in worksheet.iter_rows(min_row=2, values_only=True):
        if not row or not row[0]:
            continue
        if row[2] == CONDITION_ID and str(row[1]).startswith("Round01"):
            labels.append(str(row[0]))
    workbook.close()
    return labels


def _canonical_points() -> dict[str, dict[float, float]]:
    dataset = json.loads(CANONICAL_JSON.read_text(encoding="utf-8"))
    points: dict[str, dict[float, float]] = defaultdict(dict)
    for row in dataset["observations"]:
        points[row["independentUnitId"].split("|")[0]][float(row["timeHours"])] = float(row["value"])
    return points


def build(raw_dir: Path) -> dict:
    print("[1/5] verifying source files ...", flush=True)
    verified = {}
    paths = {}
    for key, spec in SOURCE_FILES.items():
        path = _ensure_file(raw_dir, spec)
        verified[key] = _verify(path, spec)
        paths[key] = path
        print(f"      {spec['name']}: MD5 OK, SHA-256 OK, {spec['bytes']} bytes", flush=True)

    print("[2/5] reading condition mapping ...", flush=True)
    labels = _condition_labels(paths["evaluation"])
    print(f"      {CONDITION_ID} curves in Round01: {len(labels)}", flush=True)

    print("[3/5] extracting curves ...", flush=True)
    times, series = _read_curves(paths["round01"])
    selected = []
    for label in labels:
        values = series.get(label)
        if values is None:
            continue
        mask = np.isfinite(values) & (times >= TIME_WINDOW[0]) & (times <= TIME_WINDOW[1])
        if int(mask.sum()) < MINIMUM_OBSERVATIONS:
            continue
        selected.append((label, times[mask], values[mask]))
    observation_count = sum(len(item[1]) for item in selected)
    print(f"      kept {len(selected)} curves, {observation_count} observations", flush=True)

    print("[4/5] cross-checking the 12 canonical curves ...", flush=True)
    canonical = _canonical_points()
    checked = 0
    maximum_difference = 0.0
    for unit_id, expected in canonical.items():
        got = series.get(unit_id)
        if got is None:
            raise SystemExit(f"canonical curve {unit_id} is missing from Round01")
        for time_hours, value in expected.items():
            match = np.isclose(times, time_hours)
            if not match.any():
                raise SystemExit(f"canonical time {time_hours} missing for {unit_id}")
            difference = abs(float(got[match][0]) - value)
            maximum_difference = max(maximum_difference, difference)
            checked += 1
    if maximum_difference > 1e-9:
        raise SystemExit(f"cross-check failed: max difference {maximum_difference}")
    print(f"      {checked} points match, max difference {maximum_difference:.1e}", flush=True)

    print("[5/5] writing dataset ...", flush=True)
    conditions = json.loads(CANONICAL_JSON.read_text(encoding="utf-8"))["observations"][0]["conditions"]
    observations = []
    for label, curve_times, curve_values in selected:
        unit_id = f"{label}|Round01"
        for time_hours, value in zip(curve_times, curve_values):
            observations.append(
                {
                    "observationId": f"{unit_id}|timeHours={float(time_hours):g}",
                    "independentUnitId": unit_id,
                    "role": "replicate",
                    "timeHours": float(time_hours),
                    "value": float(value),
                    "measurementType": "od600",
                    "censoring": "none",
                }
            )

    dataset = {
        "schemaVersion": "1.0.0",
        "kind": "observation-dataset",
        "metadata": {
            "datasetId": DATASET_ID,
            "source": SOURCE,
            "conditionId": CONDITION_ID,
            "conditions": conditions,
            "selection": {
                "timeWindowHours": list(TIME_WINDOW),
                "minimumObservationCount": MINIMUM_OBSERVATIONS,
                "curveCount": len(selected),
                "observationCount": observation_count,
            },
            "verification": {
                "sourceFiles": verified,
                "canonicalCrossCheck": {
                    "points": checked,
                    "maximumAbsoluteDifference": maximum_difference,
                    "dataset": "figshare-bw25113-growth-v1",
                },
            },
        },
        "observations": observations,
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / f"{DATASET_ID}.json"
    json_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    csv_path = OUTPUT_DIR / f"{DATASET_ID}.csv"
    with csv_path.open("w", encoding="utf-8") as handle:
        handle.write("independentUnitId,timeHours,value\n")
        for row in observations:
            handle.write(f"{row['independentUnitId']},{row['timeHours']},{row['value']}\n")

    checksums = {
        "datasetId": DATASET_ID,
        "source": SOURCE,
        "files": {},
        "verification": dataset["metadata"]["verification"],
    }
    for path in (json_path, csv_path):
        md5, sha = _digest(path)
        checksums["files"][path.name] = {"bytes": path.stat().st_size, "md5": md5, "sha256": sha}
    (OUTPUT_DIR / "checksums.json").write_text(
        json.dumps(checksums, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"\nwritten to {OUTPUT_DIR}", flush=True)
    return dataset


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("/tmp/figshare-cond00003-raw"))
    args = parser.parse_args(argv)
    build(args.raw)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
