#!/usr/bin/env python3
"""Run the Python validation suite in parallel file shards with the standard library only.

The test files are independent (module-scoped fixtures stay inside one file), so
each shard is a separate pytest process.  Counts are parsed from pytest's own
summary lines and summed; any non-zero shard exit makes the runner fail.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Measured baseline wall seconds per file (shared 8 GB device, Node 20.19.0 /
# Python 3.12.7, 2026-12-25).  Used only to balance shards; correctness does
# not depend on these numbers.  Unknown files fall back to 1.0.
WEIGHTS: dict[str, float] = {
    "validation/tests/test_replicates.py": 220.0,
    "validation/tests/test_r09_optimization.py": 85.0,
    "validation/tests/test_r07_optimization.py": 81.3,
    "validation/tests/test_r06_optimization.py": 77.5,
    "validation/tests/test_r05_optimization.py": 49.4,
    "validation/tests/test_batch_effect.py": 35.5,
    "validation/tests/test_recovery.py": 30.4,
    "validation/tests/test_curve_meta.py": 29.9,
    "validation/tests/test_external_validation.py": 28.2,
    "validation/tests/test_r04_optimization.py": 28.1,
    "validation/tests/test_reference_agreement.py": 17.3,
    "validation/tests/test_experimental_design.py": 6.5,
    "validation/tests/test_two_stage_regoes.py": 6.4,
    "validation/tests/test_r08_optimization.py": 5.3,
    "validation/tests/test_coverage.py": 4.7,
    "validation/tests/test_r03_upgrade.py": 3.3,
    "validation/tests/test_profile_likelihood.py": 2.7,
    "validation/tests/test_javascript_crosscheck.py": 1.7,
    "validation/tests/test_all_curves.py": 0.5,
    "validation/tests/test_convert_timekill.py": 0.2,
    "validation/tests/test_growth_curves.py": 0.2,
    "validation/tests/test_rng_parity.py": 0.1,
    "validation/tests/test_paper_number_check.py": 0.1,
    "validation/tests/test_observation.py": 0.1,
    "validation/tests/test_independent_recompute.py": 0.1,
    # Files added after the R26 measurement; weights measured on 2026-12-27
    # (internal SSD, shared device under load) and used only for shard balance.
    "validation/tests/test_r10_optimization.py": 25.0,
    "validation/tests/test_r15_optimization.py": 19.3,
    "validation/tests/test_r16_optimization.py": 15.0,
    "validation/tests/test_r19_engine_fuzz.py": 10.4,
    "validation/tests/test_r24_replication_misc.py": 7.0,
    "validation/tests/test_r17_optimization.py": 5.1,
    "validation/tests/test_r13_repro_infra.py": 4.6,
    "validation/tests/test_r19_models_fuzz.py": 3.1,
    "validation/tests/test_r11_replication_scripts.py": 2.7,
    "validation/tests/test_r13_tobit_boundary.py": 1.4,
    "validation/tests/test_r11_engine_properties.py": 1.1,
    "validation/tests/test_r11_regressions.py": 0.7,
    "validation/tests/test_r27_version_contract.py": 0.7,
    "validation/tests/test_r32_accuracy_n0.py": 0.7,
    "validation/tests/test_r24_accuracy_n0.py": 0.6,
    "validation/tests/test_r24_tools.py": 0.5,
    "validation/tests/test_r24_archive.py": 0.4,
    "validation/tests/test_r32_accuracy_fit.py": 0.3,
    "validation/tests/test_r28_optimization.py": 0.2,
    "validation/tests/test_r24_replication_r07.py": 0.2,
    "validation/tests/test_r24_replication_r07b.py": 0.2,
    "validation/tests/test_r24_replication_r06.py": 0.2,
    "validation/tests/test_r33_profile.py": 0.1,
    "validation/tests/test_r24_accuracy_fit.py": 0.1,
    "validation/tests/test_r32_accuracy_info.py": 0.1,
    "validation/tests/test_r11_accuracy_properties.py": 0.1,
    "validation/tests/test_r32_accuracy_misc.py": 0.1,
    "validation/tests/test_r33_observation_growth_registry.py": 0.1,
    "validation/tests/test_r24_accuracy_misc.py": 0.1,
    "validation/tests/test_models.py": 0.1,
}

# The fast suite is the full discovery minus the heavy statistical simulation
# and coverage files. Keep this list in sync with docs/test-suites.md; the full
# suite always runs every discovered file.
FAST_EXCLUDED_FILES = {
    "validation/tests/test_replicates.py",
    "validation/tests/test_r06_optimization.py",
    "validation/tests/test_batch_effect.py",
    "validation/tests/test_r07_optimization.py",
    "validation/tests/test_curve_meta.py",
    "validation/tests/test_external_validation.py",
    "validation/tests/test_r10_optimization.py",
    "validation/tests/test_r05_optimization.py",
    "validation/tests/test_r09_optimization.py",
    "validation/tests/test_r04_optimization.py",
    "validation/tests/test_r15_optimization.py",
    "validation/tests/test_r16_optimization.py",
    "validation/tests/test_r19_engine_fuzz.py",
    "validation/tests/test_recovery.py",
}

SUMMARY_RE = re.compile(r"(\d+) (passed|failed|skipped|error|errors|xfailed|xpassed)")
SUMMARY_LINE_RE = re.compile(
    r"^(?:\d+ (?:passed|failed|skipped|error|errors|xfailed|xpassed|deselected|warnings?)(?:, )?)+ in [0-9.]+s"
)


def discover(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in (root / "validation").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        name = path.name
        if name.startswith("test_") or name.endswith("_test.py"):
            files.append(path)
    return sorted(files)


def relative(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def partition(root: Path, files: list[Path], workers: int) -> list[list[Path]]:
    bins: list[list[Path]] = [[] for _ in range(workers)]
    loads = [0.0] * workers
    ordered = sorted(files, key=lambda path: (-WEIGHTS.get(relative(root, path), 1.0), relative(root, path)))
    for path in ordered:
        index = min(range(workers), key=lambda i: (loads[i], len(bins[i])))
        bins[index].append(path)
        loads[index] += WEIGHTS.get(relative(root, path), 1.0)
    return [shard for shard in bins if shard]


def parse_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not SUMMARY_LINE_RE.match(stripped):
            continue
        found = SUMMARY_RE.findall(stripped)
        if not found:
            continue
        counts = {}
        for number, label in found:
            key = "errors" if label in ("error", "errors") else label
            counts[key] = counts.get(key, 0) + int(number)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument("--durations", type=int, default=None)
    parser.add_argument("--suite", choices=("fast", "full"), default="full",
                        help="fast excludes the heavy simulation/coverage files; full runs every discovered file")
    parser.add_argument("--dry-run", action="store_true")
    args, extra = parser.parse_known_args()
    if extra and extra[0] == "--":
        extra = extra[1:]

    files = discover(ROOT)
    if args.suite == "fast":
        files = [path for path in files if relative(ROOT, path) not in FAST_EXCLUDED_FILES]
    if not files:
        print("No test files found under validation/.", file=sys.stderr)
        return 5
    workers = max(1, min(args.workers, len(files)))
    shards = partition(ROOT, files, workers)
    if args.dry_run:
        print(f"suite: {args.suite} ({len(files)} files, {workers} shards)")
        for index, shard in enumerate(shards, 1):
            weight = sum(WEIGHTS.get(relative(ROOT, path), 1.0) for path in shard)
            print(f"shard {index}: {len(shard)} files, weight {weight:.1f}s")
            for path in shard:
                print(f"  {relative(ROOT, path)}")
        return 0

    started = time.time()
    temp_root = Path(tempfile.mkdtemp(prefix="ecolab-pytest-shards-"))
    processes = []
    env = dict(os.environ)
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    try:
        for index, shard in enumerate(shards, 1):
            basetemp = temp_root / f"shard-{index}"
            command = [
                sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                "--color=no", "--tb=short", f"--basetemp={basetemp}",
            ]
            if args.durations is not None:
                command.append(f"--durations={args.durations}")
            command.extend(extra)
            command.extend(relative(ROOT, path) for path in shard)
            processes.append((index, shard, command, subprocess.Popen(
                command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True,
            )))

        totals: dict[str, int] = {}
        failed = False
        for index, shard, command, process in processes:
            output, _ = process.communicate()
            counts = parse_counts(output)
            for key, value in counts.items():
                totals[key] = totals.get(key, 0) + value
            status = "ok" if process.returncode == 0 else f"exit {process.returncode}"
            print(f"--- shard {index}/{len(shards)} ({len(shard)} files, {status}) ---")
            print(output.rstrip())
            if process.returncode != 0:
                failed = True
    finally:
        for _, _, _, process in processes:
            if process.poll() is None:
                process.terminate()
        shutil.rmtree(temp_root, ignore_errors=True)

    elapsed = time.time() - started
    parts = [
        f"{totals.get(key, 0)} {key}"
        for key in ("passed", "failed", "skipped", "errors", "xfailed", "xpassed")
        if totals.get(key, 0)
    ]
    print(f"=== {', '.join(parts) or 'no tests'} in {elapsed:.2f}s (wall, {len(shards)} shards, suite {args.suite}) ===")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
