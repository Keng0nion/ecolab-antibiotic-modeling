#!/usr/bin/env python3
"""Ruff "no new violations" gate for the Python validation and research scripts.

The repository carries a recorded baseline of existing ruff findings
(``validation/ruff-baseline.json``) for the rules selected in ``ruff.toml``.
This gate runs ruff over the repository, compares per-file/per-rule counts with
the baseline, and fails when any file/rule pair grows or a new pair appears.
Existing findings may be fixed (counts decrease) without updating the baseline;
``--update`` rewrites the baseline after an intentional change.

Usage:
    python validation/tools/ruff_gate.py
    python validation/tools/ruff_gate.py --update
    RUFF="uvx ruff" python validation/tools/ruff_gate.py
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE_PATH = REPO_ROOT / "validation" / "ruff-baseline.json"
CONFIG_PATH = REPO_ROOT / "ruff.toml"


def _ruff_command(explicit: str | None) -> list[str]:
    raw = explicit or os.environ.get("RUFF") or "ruff"
    return shlex.split(raw)


def _ruff_version(command: list[str]) -> str:
    completed = subprocess.run([*command, "--version"], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise SystemExit(f"ruff --version failed: {completed.stderr.strip() or completed.stdout.strip()}")
    match = re.search(r"ruff\s+([0-9][^\s]*)", completed.stdout)
    return match.group(1) if match else completed.stdout.strip()


def _config_select() -> list[str] | None:
    if not CONFIG_PATH.is_file():
        return None
    text = CONFIG_PATH.read_text(encoding="utf-8")
    try:
        import tomllib
    except ModuleNotFoundError:
        match = re.search(r"select\s*=\s*\[([^\]]*)\]", text)
        if not match:
            return None
        return re.findall(r'"([^"]+)"', match.group(1))
    data = tomllib.loads(text)
    select = data.get("lint", {}).get("select")
    return list(select) if isinstance(select, list) else None


def _run_ruff(command: list[str], select: list[str]) -> list[dict]:
    completed = subprocess.run(
        [*command, "check", ".", "--select", ",".join(select), "--output-format", "json", "--no-cache"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode not in (0, 1):
        raise SystemExit(f"ruff check failed (exit {completed.returncode}): {completed.stderr.strip()}")
    try:
        return json.loads(completed.stdout or "[]")
    except json.JSONDecodeError as error:
        raise SystemExit(f"ruff check returned invalid JSON: {error}\n{completed.stdout[:500]}") from error


def _normalise(filename: str) -> str:
    path = Path(filename)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(REPO_ROOT).as_posix()
        except ValueError:
            return path.as_posix()
    return path.as_posix()


def _counts(findings: list[dict]) -> tuple[Counter, dict[str, dict[str, int]]]:
    by_rule: Counter = Counter()
    by_file_rule: dict[str, dict[str, int]] = {}
    for finding in findings:
        code = finding.get("code") or "UNKNOWN"
        path = _normalise(finding.get("filename", ""))
        by_rule[code] += 1
        per_file = by_file_rule.setdefault(path, {})
        per_file[code] = per_file.get(code, 0) + 1
    return by_rule, by_file_rule


def _baseline_payload(version: str, select: list[str], by_rule: Counter, by_file_rule: dict[str, dict[str, int]]) -> dict:
    return {
        "schema": 1,
        "ruff_version": version,
        "select": select,
        "total": sum(by_rule.values()),
        "by_rule": dict(sorted(by_rule.items())),
        "by_file_rule": {path: dict(sorted(rules.items())) for path, rules in sorted(by_file_rule.items())},
    }


def _load_baseline(arguments: argparse.Namespace, version: str, configured: list[str] | None) -> dict:
    if BASELINE_PATH.is_file():
        return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    if not arguments.update:
        raise SystemExit(f"Missing baseline: {BASELINE_PATH}. Run with --update to create it.")
    if not configured:
        raise SystemExit("Cannot create baseline: ruff.toml has no lint.select list.")
    return {"select": configured, "ruff_version": version, "by_rule": {}, "by_file_rule": {}, "total": 0}


def _check_config(configured: list[str] | None, select: list[str]) -> None:
    if configured is not None and configured != select:
        raise SystemExit(
            f"ruff.toml select {configured} differs from baseline select {select}; "
            "update both together with --update."
        )


def _print_report(version: str, select: list[str], by_rule: Counter, baseline: dict) -> None:
    total = sum(by_rule.values())
    print(f"Ruff {version} select={','.join(select)}: {total} findings (baseline {baseline.get('total', 0)}).")
    for code in sorted(set(by_rule) | set(baseline.get("by_rule", {}))):
        current = by_rule.get(code, 0)
        allowed = baseline.get("by_rule", {}).get(code, 0)
        marker = "NEW" if current > allowed else ("fixed" if current < allowed else "ok")
        print(f"  {code:<8} {current:>4} / baseline {allowed:>4}  {marker}")


def _new_violations(by_file_rule: dict[str, dict[str, int]], baseline_by_file: dict) -> list[tuple[str, str, int, int]]:
    found: list[tuple[str, str, int, int]] = []
    for path, rules in sorted(by_file_rule.items()):
        for code, count in sorted(rules.items()):
            allowed = baseline_by_file.get(path, {}).get(code, 0)
            if count > allowed:
                found.append((path, code, count, allowed))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true", help="rewrite validation/ruff-baseline.json from the current tree")
    parser.add_argument("--ruff", default=None, help="ruff executable or command (default: $RUFF or ruff)")
    arguments = parser.parse_args()

    command = _ruff_command(arguments.ruff)
    try:
        version = _ruff_version(command)
    except FileNotFoundError:
        print(
            "ruff is not installed. Install ruff==0.17.8 (python -m pip install ruff==0.17.8) "
            "or run with RUFF=\"uvx ruff\".",
            file=sys.stderr,
        )
        return 2

    configured = _config_select()
    baseline = _load_baseline(arguments, version, configured)
    select = list(baseline.get("select") or [])
    if not select:
        print("Baseline has no select list.", file=sys.stderr)
        return 2
    _check_config(configured, select)

    findings = _run_ruff(command, select)
    by_rule, by_file_rule = _counts(findings)

    if arguments.update:
        payload = _baseline_payload(version, select, by_rule, by_file_rule)
        BASELINE_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Updated {BASELINE_PATH.relative_to(REPO_ROOT)}: {payload['total']} findings (ruff {version}).")
        return 0

    if version != baseline.get("ruff_version"):
        print(
            f"Warning: ruff {version} differs from baseline ruff {baseline.get('ruff_version')}; "
            "counts may drift with the ruff version."
        )
    _print_report(version, select, by_rule, baseline)
    new_violations = _new_violations(by_file_rule, baseline.get("by_file_rule", {}))
    if new_violations:
        print("\nNew or increased ruff findings (not allowed by baseline):")
        for path, code, count, allowed in new_violations:
            print(f"  {path}: {code} {count} (baseline {allowed})")
        print("\nFix the new findings or, for an intentional baseline change, run with --update.")
        return 1

    print("Ruff gate passed: no new violations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
