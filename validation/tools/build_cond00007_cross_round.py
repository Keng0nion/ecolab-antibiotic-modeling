#!/usr/bin/env python3
"""Build the Cond00007 cross-round dataset.

Why this exists
---------------
``Cond00007`` is the only medium in the release with hundreds of curves in more
than one experimental round: 12 in Round01, 48 in Round03 and 504 in Round04.
That makes it the one place where the **between-round** component of the psiMax
uncertainty can be measured instead of assumed away.

The build keeps the rounds separate on purpose. Merging them would hide the very
effect this dataset exists to expose.

Usage
-----
    python validation/tools/build_cond00007_cross_round.py --raw <dir with xlsx>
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

DATASET_ID = "figshare-cond00007-cross-round-v1"
OUTPUT_DIR = VALIDATION_ROOT / "datasets" / DATASET_ID

CONDITION_ID = "Cond00007"
TIME_WINDOW = (0.5, 22.0)
MINIMUM_OBSERVATIONS = 40

SOURCE_FILES = {
    "Round01": {
        "name": "BW25113_Growth_Round01.xlsx",
        "file_id": 53453711,
        "bytes": 1004441,
        "md5": "c24e2d5b0b54c79a55b11d8868e73ad8",
        "sha256": "d81c738fdf7885195203de9b8b28bc221cf81992dffe1288c42b81aa6876d921",
    },
    "Round03": {
        "name": "BW25113_Growth_Round03.xlsx",
        "file_id": 53453717,
        "bytes": 907347,
        "md5": "768d06fe1a8b5790fa690ec8ad330a5a",
        "sha256": "48d262491f3842b4ce3733232ce5314d52e0b8f151ffd2f0b3732cb99ea0b992",
    },
    "Round04": {
        "name": "BW25113_Growth_Round04.xlsx",
        "file_id": 53453720,
        "bytes": 1066881,
        "md5": "93645c7998b172a557d8e926942f4e63",
        "sha256": "7e24eea2188306d1d40d0fc6279fae0f18f512b226dacee153d8a5e068eb97d6",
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
    print(f"  downloading {spec['name']} ...", flush=True)
    request = urllib.request.Request(
        f"https://ndownloader.figshare.com/files/{spec['file_id']}",
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://figshare.com/"},
    )
    with urllib.request.urlopen(request, timeout=180) as response, path.open("wb") as handle:
        handle.write(response.read())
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
    columns = {name: index for index, name in enumerate(header) if name}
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


def _condition_labels(evaluation_path: Path) -> dict[str, list[str]]:
    import openpyxl

    workbook = openpyxl.load_workbook(evaluation_path, read_only=True, data_only=True)
    worksheet = workbook["Sheet1"]
    labels: dict[str, list[str]] = defaultdict(list)
    for row in worksheet.iter_rows(min_row=2, values_only=True):
        if not row or not row[0]:
            continue
        if row[2] == CONDITION_ID:
            round_id = str(row[1]).split("_")[0]
            if round_id in SOURCE_FILES:
                labels[round_id].append(str(row[0]))
    workbook.close()
    return dict(labels)


def build(raw_dir: Path) -> dict:
    print("[1/4] verifying source files ...", flush=True)
    verified = {}
    paths = {}
    for key, spec in SOURCE_FILES.items():
        path = _ensure_file(raw_dir, spec)
        verified[key] = _verify(path, spec)
        paths[key] = path
        print(f"      {spec['name']}: MD5 OK, SHA-256 OK, {spec['bytes']} bytes", flush=True)

    print("[2/4] reading condition mapping ...", flush=True)
    labels_by_round = _condition_labels(paths["evaluation"])
    for round_id, labels in labels_by_round.items():
        print(f"      {round_id}: {len(labels)} {CONDITION_ID} labels", flush=True)

    print("[3/4] extracting curves ...", flush=True)
    observations = []
    counts = {}
    for round_id, labels in labels_by_round.items():
        times, series = _read_curves(paths[round_id])
        kept = 0
        for label in labels:
            values = series.get(label)
            if values is None:
                continue
            mask = np.isfinite(values) & (times >= TIME_WINDOW[0]) & (times <= TIME_WINDOW[1])
            if int(mask.sum()) < MINIMUM_OBSERVATIONS:
                continue
            unit_id = f"{label}|{round_id}"
            for time_hours, value in zip(times[mask], values[mask]):
                observations.append(
                    {
                        "observationId": f"{unit_id}|timeHours={float(time_hours):g}",
                        "independentUnitId": unit_id,
                        "roundId": round_id,
                        "role": "replicate",
                        "timeHours": float(time_hours),
                        "value": float(value),
                        "measurementType": "od600",
                        "censoring": "none",
                    }
                )
            kept += 1
        counts[round_id] = kept
        print(f"      {round_id}: kept {kept} curves", flush=True)

    print("[4/4] writing dataset ...", flush=True)
    dataset = {
        "schemaVersion": "1.0.0",
        "kind": "observation-dataset",
        "metadata": {
            "datasetId": DATASET_ID,
            "source": SOURCE,
            "conditionId": CONDITION_ID,
            "purpose": (
                "Cross-round comparison of the same defined medium. The two rounds are kept "
                "separate so the between-round variance can be estimated rather than pooled away."
            ),
            "selection": {
                "timeWindowHours": list(TIME_WINDOW),
                "minimumObservationCount": MINIMUM_OBSERVATIONS,
                "curvesPerRound": counts,
                "curveCount": sum(counts.values()),
                "observationCount": len(observations),
            },
            "verification": {"sourceFiles": verified},
        },
        "observations": observations,
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / f"{DATASET_ID}.json"
    json_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    csv_path = OUTPUT_DIR / f"{DATASET_ID}.csv"
    with csv_path.open("w", encoding="utf-8") as handle:
        handle.write("independentUnitId,roundId,timeHours,value\n")
        for row in observations:
            handle.write(
                f"{row['independentUnitId']},{row['roundId']},{row['timeHours']},{row['value']}\n"
            )

    checksums = {"datasetId": DATASET_ID, "source": SOURCE, "files": {}, "verification": dataset["metadata"]["verification"]}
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
    parser.add_argument("--raw", type=Path, default=Path("/tmp/figshare-cond00007-raw"))
    args = parser.parse_args(argv)
    build(args.raw)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
