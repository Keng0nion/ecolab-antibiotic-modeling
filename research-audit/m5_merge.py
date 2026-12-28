"""Merge replicate-batch parts of the R57 P0-2 M5 block into one candidate table."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
for _p in (str(_ROOT), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from m5_common import BLOCK_NAME, BLOCK_START, M_LIST, REPLICATES  # noqa: E402
from validation.research_replication.r07_tobit_lod import _summary_rows  # noqa: E402


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--candidate", type=str, required=True)
    ap.add_argument("--block", type=str, default=BLOCK_NAME)
    a = ap.parse_args()
    out_root = a.out_dir.resolve()
    cand_dir = out_root / a.block / a.candidate
    parts_dir = cand_dir / "parts"
    parts = sorted(p for p in parts_dir.glob("rep_*") if p.is_dir())
    if not parts:
        raise SystemExit(f"no parts under {parts_dir}")
    frames = []
    payloads = []
    part_info = []
    for part in parts:
        trials = part / "r07_tobit_lod_trials.csv.gz"
        payload = part / "r07_tobit_lod.json"
        if not trials.exists() or not payload.exists():
            raise SystemExit(f"incomplete part: {part}")
        df = pd.read_csv(trials)
        frames.append(df)
        payloads.append(json.loads(payload.read_text()))
        part_info.append(dict(
            part=part.name, rows=int(len(df)),
            trials_sha256=sha256_file(trials),
            json_sha256=sha256_file(payload),
        ))
    cols = list(frames[0].columns)
    for df in frames[1:]:
        if list(df.columns) != cols:
            raise SystemExit("part column mismatch")
    d = pd.concat(frames, ignore_index=True)
    d = d.sort_values(["scenario", "m", "replicate", "method"], kind="mergesort").reset_index(drop=True)
    if len(d) != len(frames[0]) * len(frames):
        raise SystemExit("row count mismatch after concat")
    if d.duplicated(["scenario", "m", "replicate", "method"]).any():
        raise SystemExit("duplicate trial keys")
    reps = sorted(int(x) for x in d["replicate"].unique())
    expected = list(range(BLOCK_START, BLOCK_START + REPLICATES))
    if reps != expected:
        raise SystemExit(f"unexpected replicates: {reps[:3]}...{reps[-3:]}")
    if sorted(int(x) for x in d["m"].unique()) != list(M_LIST):
        raise SystemExit("unexpected m values")
    if sorted(int(x) for x in d["scenario"].unique()) != list(range(1, 9)):
        raise SystemExit("unexpected scenarios")
    summary = _summary_rows(d, include_hc3=True, include_intervals=True)
    d.to_csv(cand_dir / "r07_tobit_lod_trials.csv.gz", index=False, compression="gzip")
    pd.DataFrame(summary).to_csv(cand_dir / "r07_tobit_lod_summary.csv", index=False)
    first = payloads[0]
    payload = dict(
        kind=first.get("kind", "ecolab.research.r07_tobit_lod"),
        schemaVersion=first.get("schemaVersion", "1.0.0"),
        seed=first["seed"],
        replicates=REPLICATES,
        mList=list(M_LIST),
        truths=first["truths"],
        methods=first["methods"],
        note=first["note"],
        summary=summary,
        elapsed_seconds=round(sum(float(p.get("elapsed_seconds", 0.0)) for p in payloads), 1),
        replicate_start=BLOCK_START,
        include_intervals=True,
    )
    for key in ("tobit_se", "tobit_guard", "sigma_floor", "max_censored_fraction", "rv_threshold"):
        if key in first:
            payload[key] = first[key]
    (cand_dir / "r07_tobit_lod.json").write_text(json.dumps(payload, indent=2))
    manifest = dict(
        block=a.block, candidate=a.candidate, merged_utc=now_utc(),
        n_rows=int(len(d)), replicates=reps, parts=part_info,
        trials_sha256=sha256_file(cand_dir / "r07_tobit_lod_trials.csv.gz"),
        summary_sha256=sha256_file(cand_dir / "r07_tobit_lod_summary.csv"),
        json_sha256=sha256_file(cand_dir / "r07_tobit_lod.json"),
    )
    (cand_dir / "merge_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"[{now_utc()}] merged {len(parts)} parts -> {len(d)} rows for {a.candidate}", flush=True)


if __name__ == "__main__":
    main()
