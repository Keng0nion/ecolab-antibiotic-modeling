#!/usr/bin/env python3
"""Inventory the round structure of the locally held Aida subsets (B1).

Reads only what is already committed under validation/datasets/, so it needs no
download and no network. It exists because docs/data-inventory-accuracy.md makes
three checkable claims and a hand-typed table rots:

  1. how many conditions appear in more than one round (the answer decides whether
     a round-level variance component is estimable at all);
  2. how unbalanced the rounds are in curve count;
  3. which datasets carry the condition in metadata rather than per row, which is
     the trap that makes a naive scan report "undefined".

Usage:
    python3 validation/accuracy/inventory_rounds.py [--json]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "validation" / "datasets"

# Datasets whose observations carry no roundId; the round is a property of the
# extraction, recorded in the dataset README rather than in every row.
IMPLIED_ROUNDS = {
    "figshare-cond00003-replicates-v1": "Round01",
}


def load_datasets():
    for directory in sorted(DATASETS.glob("figshare-*")):
        path = directory / f"{directory.name}.json"
        if not path.exists():
            continue
        yield directory.name, json.loads(path.read_text(encoding="utf-8"))


def condition_of(row, metadata, dataset_id):
    """Resolve the condition, tolerating the three different field conventions.

    The single-condition datasets declare it once in metadata and leave it out of
    every observation; the defined-media dataset calls it mediumId. Scanning for
    row["conditionId"] alone silently yields None for both.
    """
    if "conditionId" in row and row["conditionId"] is not None:
        return row["conditionId"]
    if "mediumId" in row and row["mediumId"] is not None:
        return row["mediumId"]
    declared = metadata.get("conditionId")
    if declared:
        return declared
    return f"<{dataset_id}>"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON instead of a table")
    arguments = parser.parse_args()

    datasets = []
    rounds: dict[str, dict[str, set]] = {}
    condition_rounds: dict[str, set] = {}
    all_conditions: set[str] = set()
    missing_round_field = []

    for dataset_id, document in load_datasets():
        metadata = document.get("metadata", {})
        observations = document["observations"]
        implied = IMPLIED_ROUNDS.get(dataset_id)

        conditions, curves, dataset_rounds = set(), set(), set()
        for row in observations:
            condition = condition_of(row, metadata, dataset_id)
            round_id = row.get("roundId") or implied
            conditions.add(condition)
            all_conditions.add(condition)
            curves.add(row["independentUnitId"])
            if round_id is None:
                missing_round_field.append(dataset_id)
                continue
            dataset_rounds.add(round_id)
            bucket = rounds.setdefault(round_id, {"conditions": set(), "curves": set()})
            bucket["conditions"].add(condition)
            bucket["curves"].add(row["independentUnitId"])
            condition_rounds.setdefault(condition, set()).add(round_id)

        datasets.append({
            "datasetId": dataset_id,
            "conditions": len(conditions),
            "curves": len(curves),
            "observations": len(observations),
            "rounds": sorted(dataset_rounds),
        })

    multi_round = {name: sorted(rs) for name, rs in condition_rounds.items() if len(rs) >= 2}
    # Degrees of freedom for a round-level variance component: (rounds - 1) for the
    # one condition that spans them. Reported so the "no round random effects" call
    # is arithmetic rather than opinion.
    degrees_of_freedom = {
        name: {"rounds": len(rs), "df": len(rs) - 1} for name, rs in multi_round.items()
    }

    summary = {
        "datasets": datasets,
        "rounds": {
            name: {"conditions": len(bucket["conditions"]), "curves": len(bucket["curves"])}
            for name, bucket in sorted(rounds.items())
        },
        "distinctConditions": len(all_conditions),
        "distinctConditionsWithRound": len(condition_rounds),
        "conditionsInAtLeastTwoRounds": multi_round,
        "roundDegreesOfFreedom": degrees_of_freedom,
        "datasetsWithoutRoundField": sorted(set(missing_round_field)),
    }

    if arguments.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return

    print("dataset | conditions | curves | observations | rounds")
    for entry in datasets:
        print(f"{entry['datasetId']} | {entry['conditions']} | {entry['curves']} | "
              f"{entry['observations']} | {'/'.join(entry['rounds']) or 'none'}")
    print()
    print("round | conditions | curves")
    for name, bucket in sorted(rounds.items()):
        print(f"{name} | {len(bucket['conditions'])} | {len(bucket['curves'])}")
    print()
    print(f"distinct condition identifiers: {len(all_conditions)} "
          f"({len(condition_rounds)} with a round, {len(all_conditions) - len(condition_rounds)} without)")
    print(f"conditions in >=2 rounds: {len(multi_round)}")
    for name, round_ids in sorted(multi_round.items()):
        df = len(round_ids) - 1
        print(f"  {name}: {'/'.join(round_ids)} -> df={df}")
    if len(multi_round) <= 1 or all(entry["df"] < 3 for entry in degrees_of_freedom.values()):
        print("=> a round-level variance component is NOT estimable on local data; "
              "do not promise round random effects")
    if missing_round_field:
        print(f"datasets without a round field: {sorted(set(missing_round_field))}")


if __name__ == "__main__":
    main()
