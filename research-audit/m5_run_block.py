"""Run the pre-registered R57 P0-2 M5 block (replicates 700-719).

Waits until the 1-minute load average is below LOAD_THRESHOLD, then acquires an
exclusive fcntl lock on /tmp/ecolab-heavy.lock and runs the production
r07_tobit_lod.py with --include-intervals for each requested candidate
sequentially.  Completed candidates are skipped on resume unless --force is
given.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from m5_common import (  # noqa: E402
    BLOCK_NAME, BLOCK_START, CANDIDATES, LOAD_THRESHOLD, LOCK_PATH, POLL_SECONDS,
    REPLICATES, candidate_cli_args,
)

DEFAULT_REPO = _HERE.parent


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def wait_load_below(threshold: float, poll: float) -> None:
    while True:
        load = os.getloadavg()[0]
        if load < threshold:
            return
        print(f"[{now_utc()}] load={load:.2f} >= {threshold:.1f}; waiting {poll:.0f}s", flush=True)
        time.sleep(poll)


def acquire_lock(threshold: float, poll: float):
    while True:
        wait_load_below(threshold, poll)
        fh = open(LOCK_PATH, "a+")
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        load = os.getloadavg()[0]
        if load < threshold:
            print(f"[{now_utc()}] lock acquired; load={load:.2f}", flush=True)
            return fh
        print(f"[{now_utc()}] lock acquired but load={load:.2f} >= {threshold:.1f}; releasing", flush=True)
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()
        time.sleep(poll)


def is_complete(out_dir: Path) -> bool:
    payload = out_dir / "r07_tobit_lod.json"
    trials = out_dir / "r07_tobit_lod_trials.csv.gz"
    if not payload.exists() or not trials.exists():
        return False
    try:
        data = json.loads(payload.read_text())
    except Exception:
        return False
    return bool(data.get("include_intervals"))


def resolve_candidates(explicit: str | None) -> list[str]:
    if explicit:
        names = [x.strip() for x in explicit.split(",") if x.strip()]
        missing = [x for x in names if x not in CANDIDATES]
        if missing:
            raise SystemExit(f"unknown candidates: {missing}")
        return names
    return list(CANDIDATES.keys())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--repo", type=Path, default=DEFAULT_REPO)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--candidates", type=str, default=None,
                    help="comma-separated candidate names (default: baseline,drop_high_cens_0.75)")
    ap.add_argument("--replicate-start", type=int, default=BLOCK_START)
    ap.add_argument("--replicates", type=int, default=REPLICATES)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--load-threshold", type=float, default=LOAD_THRESHOLD)
    ap.add_argument("--poll", type=float, default=POLL_SECONDS)
    a = ap.parse_args()

    out_root = a.out_dir.resolve()
    block_dir = out_root / BLOCK_NAME
    block_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = out_root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    candidates = resolve_candidates(a.candidates)
    script = a.repo / "validation" / "research_replication" / "r07_tobit_lod.py"
    if not script.exists():
        raise SystemExit(f"missing production script: {script}")
    full_block = (a.replicate_start == BLOCK_START and a.replicates == REPLICATES)

    manifest_path = out_root / (
        "run_manifest.json" if full_block
        else f"run_manifest_rep_{a.replicate_start}_{a.replicates}_{'_'.join(candidates)}.json")
    manifest = dict(
        block=BLOCK_NAME, replicate_start=a.replicate_start, replicates=a.replicates,
        full_block=full_block, candidates=candidates, workers=a.workers, repo=str(a.repo),
        script=str(script), started_utc=now_utc(),
        load_threshold=a.load_threshold, lock_path=LOCK_PATH,
        runs=[],
    )
    lock_fh = acquire_lock(a.load_threshold, a.poll)
    t_block = time.time()
    try:
        for name in candidates:
            if full_block:
                out_dir = block_dir / name
            else:
                out_dir = block_dir / name / "parts" / f"rep_{a.replicate_start}_{a.replicates}"
            if is_complete(out_dir) and not a.force:
                print(f"[{now_utc()}] {BLOCK_NAME}/{name}: complete, skipping", flush=True)
                manifest["runs"].append(dict(candidate=name, status="skipped_complete",
                                             out_dir=str(out_dir)))
                continue
            if out_dir.exists():
                shutil.rmtree(out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            cmd = [
                sys.executable, str(script),
                "--replicates", str(a.replicates),
                "--replicate-start", str(a.replicate_start),
                "--methods", "adaptive-eb",
                "--include-hc3",
                "--include-intervals",
                "--workers", str(a.workers),
                "--out", str(out_dir),
            ] + candidate_cli_args(name)
            log_path = out_dir / "run.log"
            print(f"[{now_utc()}] {BLOCK_NAME}/{name}: starting", flush=True)
            t0 = time.time()
            with log_path.open("w") as log_fh:
                log_fh.write("COMMAND: " + " ".join(cmd) + "\n")
                log_fh.flush()
                proc = subprocess.run(cmd, cwd=str(a.repo), stdout=log_fh,
                                      stderr=subprocess.STDOUT, check=False)
            elapsed = time.time() - t0
            status = "ok" if proc.returncode == 0 and is_complete(out_dir) else "failed"
            print(f"[{now_utc()}] {BLOCK_NAME}/{name}: {status} rc={proc.returncode} "
                  f"elapsed={elapsed:.1f}s", flush=True)
            manifest["runs"].append(dict(
                candidate=name, status=status, returncode=proc.returncode,
                elapsed_seconds=round(elapsed, 2), out_dir=str(out_dir),
                command=cmd, log=str(log_path),
            ))
            if status != "ok":
                raise RuntimeError(f"{BLOCK_NAME}/{name} failed; see {log_path}")
    finally:
        manifest["elapsed_seconds"] = round(time.time() - t_block, 2)
        manifest["finished_utc"] = now_utc()
        manifest["load_at_end"] = round(os.getloadavg()[0], 2)
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        lock_fh.close()
        print(f"[{now_utc()}] lock released; block elapsed={manifest['elapsed_seconds']}s", flush=True)


if __name__ == "__main__":
    main()
