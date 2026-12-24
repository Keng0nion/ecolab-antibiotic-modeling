"""Check that validation/requirements-lock.txt matches validation/requirements.txt.

The validation program keeps two files on purpose:

* ``requirements.txt`` carries the compatible version ranges used by local
  development;
* ``requirements-lock.txt`` pins the exact versions of the recorded Python
  3.12.7 baseline environment, and CI installs this file.

This script is the guard between them. It parses both files without third-party
dependencies, verifies that every requirement has a lock entry whose version
satisfies every range specifier, and rejects extra or duplicate entries. With
``--check-installed`` it also compares the lock against the versions actually
installed in the running interpreter, which is how CI proves that the lock was
the environment it tested.
"""
from __future__ import annotations

import argparse
import re
import sys
from importlib import metadata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS_PATH = REPO_ROOT / "validation" / "requirements.txt"
LOCK_PATH = REPO_ROOT / "validation" / "requirements-lock.txt"

_SPECIFIER = re.compile(r"^(==|!=|>=|<=|>|<|~=)\s*([0-9]+(?:\.[0-9]+)*)$")


def _strip_comment(line: str) -> str:
    return line.split("#", 1)[0].strip()


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _compare(left: tuple[int, ...], right: tuple[int, ...]) -> int:
    width = max(len(left), len(right))
    padded_left = left + (0,) * (width - len(left))
    padded_right = right + (0,) * (width - len(right))
    return (padded_left > padded_right) - (padded_left < padded_right)


def _satisfies(version: str, specifiers: list[str]) -> bool:
    actual = _version_tuple(version)
    for specifier in specifiers:
        match = _SPECIFIER.match(specifier)
        if match is None:
            raise ValueError(f"unsupported version specifier: {specifier!r}")
        operator, raw = match.groups()
        expected = _version_tuple(raw)
        comparison = _compare(actual, expected)
        if operator == "==" and comparison != 0:
            return False
        if operator == "!=" and comparison == 0:
            return False
        if operator == ">=" and comparison < 0:
            return False
        if operator == "<=" and comparison > 0:
            return False
        if operator == ">" and comparison <= 0:
            return False
        if operator == "<" and comparison >= 0:
            return False
        if operator == "~=":
            if comparison < 0:
                return False
            prefix = expected[:-1]
            upper = prefix + (prefix[-1] + 1,) if prefix else (expected[0] + 1,)
            if _compare(actual, upper) >= 0:
                return False
    return True


def load_requirements(path: Path = REQUIREMENTS_PATH) -> dict[str, list[str]]:
    requirements: dict[str, list[str]] = {}
    for number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = _strip_comment(raw_line)
        if not line:
            continue
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(.*)$", line)
        if match is None:
            raise ValueError(f"{path.name}:{number}: invalid requirement line: {raw_line!r}")
        name, rest = match.groups()
        if name in requirements:
            raise ValueError(f"{path.name}:{number}: duplicate requirement: {name}")
        specifiers = [re.sub(r"\s+", "", part) for part in rest.split(",") if part.strip()]
        if not specifiers:
            raise ValueError(f"{path.name}:{number}: requirement has no version range: {raw_line!r}")
        for specifier in specifiers:
            if _SPECIFIER.match(specifier) is None:
                raise ValueError(f"{path.name}:{number}: unsupported specifier {specifier!r}")
        requirements[name] = specifiers
    return requirements


def load_lock(path: Path = LOCK_PATH) -> dict[str, str]:
    locked: dict[str, str] = {}
    for number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = _strip_comment(raw_line)
        if not line:
            continue
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9]+(?:\.[0-9]+)*)$", line)
        if match is None:
            raise ValueError(f"{path.name}:{number}: lock entries must be exact pins (name==version): {raw_line!r}")
        name, version = match.groups()
        if name in locked:
            raise ValueError(f"{path.name}:{number}: duplicate lock entry: {name}")
        locked[name] = version
    return locked


def check_consistency(
    requirements_path: Path = REQUIREMENTS_PATH,
    lock_path: Path = LOCK_PATH,
) -> list[str]:
    errors: list[str] = []
    try:
        requirements = load_requirements(requirements_path)
        locked = load_lock(lock_path)
    except (OSError, ValueError) as error:
        return [str(error)]
    for name, specifiers in requirements.items():
        if name not in locked:
            errors.append(f"{name} is required by {requirements_path.name} but missing from {lock_path.name}")
            continue
        version = locked[name]
        try:
            if not _satisfies(version, specifiers):
                errors.append(f"{name}=={version} in {lock_path.name} does not satisfy {', '.join(specifiers)}")
        except ValueError as error:
            errors.append(f"{name}: {error}")
    for name in locked:
        if name not in requirements:
            errors.append(f"{name} is pinned in {lock_path.name} but not listed in {requirements_path.name}")
    return errors


def check_installed(lock_path: Path = LOCK_PATH) -> list[str]:
    errors: list[str] = []
    try:
        locked = load_lock(lock_path)
    except (OSError, ValueError) as error:
        return [str(error)]
    for name, expected in locked.items():
        try:
            actual = metadata.version(name)
        except metadata.PackageNotFoundError:
            errors.append(f"{name}=={expected} is pinned in {lock_path.name} but not installed")
            continue
        if actual != expected:
            errors.append(f"{name} is installed at {actual} but {lock_path.name} pins {expected}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requirements", type=Path, default=REQUIREMENTS_PATH)
    parser.add_argument("--lock", type=Path, default=LOCK_PATH)
    parser.add_argument(
        "--check-installed",
        action="store_true",
        help="also compare the lock with the versions installed in this interpreter",
    )
    args = parser.parse_args(argv)
    errors = check_consistency(args.requirements, args.lock)
    if args.check_installed:
        errors.extend(check_installed(args.lock))
    if errors:
        for error in errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1
    locked = load_lock(args.lock)
    requirements = load_requirements(args.requirements)
    print(
        f"requirements lock OK: {len(locked)} pinned package(s) satisfy "
        f"{len(requirements)} requirement range(s)"
        + (" and match the installed environment" if args.check_installed else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
