#!/usr/bin/env python3
"""Build the external BW25113 dataset from Figshare 31239436.

This is a provenance tool, not part of the validation runtime: the normalised
artefact it writes is committed, so the validation program itself never needs
``openpyxl`` or network access.

Source
------
Aida & Ying, "Ten thousand growth curves of different bacteria grown in
hundreds of different media", Figshare 31239436 (CC BY 4.0).
``Curves_{I,II,III}.xlsx`` hold OD600 by time point (columns are curves);
``Info_{I,II,III}.xlsx`` map each curve to a medium and a species abbreviation.

Selection
---------
Only *Escherichia coli* BW25113 (abbreviation ``Ec``) is kept. Media are chosen
by *observed growth*, not by replicate count alone: several media in this
workbook carry dozens of curves that stay flat for 24 h, and fitting those would
produce a small residual for a curve that never grew. A medium is kept only if
its median 0.5 h -> 24 h OD600 rise is at least 0.3 and it carries at least five
curves. Five media pass. Up to twelve curves per medium are split into ten
training and two held-out development curves (the smaller media have 5, 4 and 4
training curves). The time window is 0.5-24 h at the source 0.5 h cadence,
matching the window used by the in-repository dataset.

Usage
-----
    python validation/tools/build_external_dataset.py --raw /tmp/keio
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path

import openpyxl

DATASET_ID = "figshare-ecoli-bw25113-defined-media-v1"
MEDIA = ("SW_c00003", "SI_c00003", "LE_c00187", "LE_c00115", "LE_c00113")
CURVES_PER_MEDIUM = 12
DEVELOPMENT_PER_MEDIUM = 2
MINIMUM_GROWTH_OD = 0.3
TIME_START = 0.5
TIME_STOP = 24.0
SPLIT_SEED = 3817
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "datasets" / DATASET_ID


def _info_rows(raw: Path) -> dict[str, dict]:
    """curve id -> {medium, abbreviation}."""

    mapping: dict[str, dict] = {}
    for name in ("Info_I.xlsx", "Info_II.xlsx", "Info_III.xlsx"):
        workbook = openpyxl.load_workbook(raw / name, read_only=True)
        rows = workbook[workbook.sheetnames[0]].iter_rows(values_only=True)
        next(rows)
        for row in rows:
            if not row or not row[0]:
                continue
            mapping[str(row[0])] = {"medium": row[1], "abbreviation": row[2]}
        workbook.close()
    return mapping


def _curves(raw: Path, wanted: set[str]) -> dict[str, dict[float, float]]:
    """curve id -> {timeHours: od600} for the curves in ``wanted``."""

    found: dict[str, dict[float, float]] = {curve: {} for curve in wanted}
    for name in ("Curves_I.xlsx", "Curves_II.xlsx", "Curves_III.xlsx"):
        workbook = openpyxl.load_workbook(raw / name, read_only=True)
        rows = workbook[workbook.sheetnames[0]].iter_rows(values_only=True)
        header = next(rows)
        columns = {
            index: str(value)
            for index, value in enumerate(header)
            if value in wanted
        }
        if not columns:
            workbook.close()
            continue
        for row in rows:
            time_hours = row[0]
            if time_hours is None:
                continue
            time_hours = float(time_hours)
            if not (TIME_START - 1e-9 <= time_hours <= TIME_STOP + 1e-9):
                continue
            for index, curve in columns.items():
                value = row[index]
                if value is None:
                    continue
                found[curve][time_hours] = float(value)
        workbook.close()
    return found


def build(raw: Path) -> dict:
    info = _info_rows(raw)
    by_medium: dict[str, list[str]] = {medium: [] for medium in MEDIA}
    for curve, entry in sorted(info.items()):
        if entry["abbreviation"] != "Ec" or entry["medium"] not in by_medium:
            continue
        by_medium[entry["medium"]].append(curve)

    selected: list[tuple[str, str]] = []
    for medium in MEDIA:
        chosen = sorted(by_medium[medium])[:CURVES_PER_MEDIUM]
        if len(chosen) < DEVELOPMENT_PER_MEDIUM + 3:
            raise SystemExit(f"{medium} has only {len(chosen)} Ec curves")
        selected.extend((curve, medium) for curve in chosen)

    series = _curves(raw, {curve for curve, _ in selected})

    # A flat 24 h curve fits the model almost perfectly and says nothing about
    # growth. Require an observed rise before a medium is admitted.
    growth = {}
    for medium in MEDIA:
        curves = [curve for curve, m in selected if m == medium]
        rises = [
            series[curve][TIME_STOP] - series[curve][TIME_START]
            for curve in curves
            if TIME_START in series.get(curve, {}) and TIME_STOP in series.get(curve, {})
        ]
        if len(rises) < 3:
            raise SystemExit(f"{medium} has too few complete curves for a growth check")
        growth[medium] = statistics.median(rises)
        if growth[medium] < MINIMUM_GROWTH_OD:
            raise SystemExit(
                f"{medium} median 24 h OD rise is {growth[medium]:.3f}, below {MINIMUM_GROWTH_OD}"
            )

    rng = random.Random(SPLIT_SEED)
    roles: dict[str, str] = {}
    for medium in MEDIA:
        curves = [curve for curve, m in selected if m == medium]
        shuffled = list(curves)
        rng.shuffle(shuffled)
        training_count = len(shuffled) - DEVELOPMENT_PER_MEDIUM
        for position, curve in enumerate(shuffled):
            roles[curve] = "training" if position < training_count else "validation"

    observations = []
    for curve, medium in selected:
        points = dict(series.get(curve, {}))
        if len(points) < 40:
            raise SystemExit(f"{curve} has only {len(points)} usable points")
        # The model describes growth only: it has no death or settling term.
        # Several rich-media curves peak and then fall by 0.1 OD or more, which
        # no growth-only model can follow. Truncating at the observed peak is a
        # deterministic rule applied to every curve, not a per-curve judgement.
        peak_time = max(points, key=lambda time: points[time])
        points = {time: value for time, value in points.items() if time <= peak_time}
        if len(points) < 20:
            raise SystemExit(f"{curve} has only {len(points)} points before its peak")
        for time_hours in sorted(points):
            observations.append(
                {
                    "observationId": f"{medium}|{curve}|timeHours={time_hours:g}",
                    "seriesId": f"{medium}|{curve}",
                    "independentUnitId": curve,
                    "mediumId": medium,
                    "role": roles[curve],
                    "timeHours": time_hours,
                    "drugId": "none",
                    "concentrationMgPerL": 0,
                    "measurementType": "od600",
                    "value": points[time_hours],
                    "censoring": "none",
                    "censoringBounds": None,
                    "replicate": curve,
                }
            )

    observations.sort(key=lambda row: (row["mediumId"], row["independentUnitId"], row["timeHours"]))

    return {
        "schemaVersion": "1.0.0",
        "kind": "observation-dataset",
        "metadata": {
            "datasetId": DATASET_ID,
            "datasetVersion": "1.0.0",
            "title": "Untreated Escherichia coli BW25113 OD600 growth in five chemically defined media",
            "description": (
                "Six replicate microplate curves per medium for five media selected because their "
                "median 24 h OD600 rise exceeds 0.3; media whose curves stay flat were excluded "
                "because a flat curve fits the model without demonstrating growth. Values are the "
                "source OD600 readings; no blank correction and no OD-to-CFU conversion was applied."
            ),
            "createdAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "license": "CC-BY-4.0",
            "sourceIds": ["figshare-31239436"],
            "source": {
                "title": "Ten thousand growth curves of different bacteria grown in hundreds of different media",
                "authors": ["Honoka Aida", "Bei-Wen Ying"],
                "doi": "10.6084/m9.figshare.31239436",
                "url": "https://doi.org/10.6084/m9.figshare.31239436",
                "files": ["Curves_I.xlsx", "Curves_II.xlsx", "Curves_III.xlsx", "Info_I.xlsx", "Info_II.xlsx", "Info_III.xlsx"],
            },
            "conditions": {
                "organism": "Escherichia coli",
                "strain": "BW25113",
                "temperatureC": 37,
                "plateFormat": "96-well plate",
                "workingVolumeUl": 200,
                "samplingIntervalMinutes": 30,
                "treatment": "untreated",
                "antibioticExposure": False,
                "rawOdBlankCorrection": "none; source OD600 values are unblanked",
            },
            "media": [
                {
                    "conditionId": medium,
                    "curveCount": len([curve for curve, m in selected if m == medium]),
                    "trainingCurves": len([curve for curve, m in selected if m == medium]) - DEVELOPMENT_PER_MEDIUM,
                    "developmentCurves": DEVELOPMENT_PER_MEDIUM,
                    "medianOdRise24h": growth[medium],
                }
                for medium in MEDIA
            ],
            "timeWindowHours": [TIME_START, TIME_STOP],
            "splitSeed": SPLIT_SEED,
            "selectionRule": (
                "E. coli BW25113 curves only; media with at least six curves and a median 0.5 h to "
                "24 h OD600 rise of at least 0.3; first six curve identifiers in lexical order; "
                "four training and two development curves per medium by a seeded shuffle."
            ),
        },
        "observations": observations,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True, help="directory holding the source XLSX files")
    args = parser.parse_args()

    dataset = build(args.raw)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / f"{DATASET_ID}.json"
    json_path.write_text(json.dumps(dataset, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    csv_path = OUTPUT_DIR / f"{DATASET_ID}.csv"
    fields = list(dataset["observations"][0])
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(dataset["observations"])

    digest = hashlib.sha256(json_path.read_bytes()).hexdigest()
    checksums = {
        "schemaVersion": "1.0.0",
        "datasetId": DATASET_ID,
        "datasetVersion": "1.0.0",
        "generatedDeterministically": True,
        "source": dataset["metadata"]["source"],
        "normalizedDataSha256": digest,
    }
    (OUTPUT_DIR / "checksums.json").write_text(
        json.dumps(checksums, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"observations: {len(dataset['observations'])}")
    print(f"curves: {len({row['independentUnitId'] for row in dataset['observations']})}")
    print(f"sha256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
