"""Cross-platform reproduction checks for the frozen JSON artefacts.

A byte comparison answers "did this machine produce the same file", which is the
wrong question when the file records a numerical optimum: two platforms can agree
to seven digits and disagree in the last bit, because the optimiser's line search
takes a different path to the same minimum. The right question is "did this
machine produce the same numbers, to a tolerance smaller than anything the
conclusions depend on".

So `--check` compares structure exactly (same keys, same types, same array
lengths) and numbers within a relative tolerance. Strings, booleans and nulls
must still match exactly.

The tolerance is 1e-6, justified in docs/reproducibility-design.md: it is two to
three orders of magnitude below the smallest effect any conclusion in this
repository rests on (the 0.2% smoothing gain), and above the largest
cross-platform drift observed so far (2.9e-7).
"""

from __future__ import annotations

import json
import math
import platform
from pathlib import Path

TOLERANCE = 1e-6


def runtime_stamp() -> dict:
    """Recorded inside every frozen file so a reader knows where it was made."""
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
    }


def _relative_difference(expected: float, actual: float) -> float:
    scale = max(abs(expected), abs(actual), 1e-12)
    return abs(expected - actual) / scale


def compare(expected, actual, path: str = "", tolerance: float = TOLERANCE) -> list[dict]:
    """Structural equality plus numeric tolerance. Returns a list of problems."""
    problems: list[dict] = []

    if isinstance(expected, bool) or isinstance(actual, bool):
        if expected is not actual:
            problems.append({"path": path, "reason": "boolean differs", "expected": expected, "actual": actual})
        return problems

    if expected is None or actual is None:
        if expected is not actual:
            problems.append({"path": path, "reason": "null differs", "expected": expected, "actual": actual})
        return problems

    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if math.isnan(expected) or math.isnan(actual):
            if not (math.isnan(expected) and math.isnan(actual)):
                problems.append({"path": path, "reason": "nan mismatch", "expected": expected, "actual": actual})
            return problems
        difference = _relative_difference(float(expected), float(actual))
        if difference > tolerance:
            problems.append(
                {
                    "path": path,
                    "reason": "number outside tolerance",
                    "expected": expected,
                    "actual": actual,
                    "relativeDifference": difference,
                }
            )
        return problems

    if isinstance(expected, str):
        if not isinstance(actual, str) or expected != actual:
            problems.append({"path": path, "reason": "string differs", "expected": expected, "actual": actual})
        return problems

    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            problems.append({"path": path, "reason": "expected an object", "actual": type(actual).__name__})
            return problems
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        if missing:
            problems.append({"path": path, "reason": "missing keys", "keys": missing})
        if extra:
            problems.append({"path": path, "reason": "unexpected keys", "keys": extra})
        for key in sorted(set(expected) & set(actual)):
            problems.extend(compare(expected[key], actual[key], f"{path}.{key}" if path else key, tolerance))
        return problems

    if isinstance(expected, list):
        if not isinstance(actual, list):
            problems.append({"path": path, "reason": "expected an array", "actual": type(actual).__name__})
            return problems
        if len(expected) != len(actual):
            problems.append(
                {"path": path, "reason": "array length differs", "expected": len(expected), "actual": len(actual)}
            )
            return problems
        for index, (left, right) in enumerate(zip(expected, actual)):
            problems.extend(compare(left, right, f"{path}[{index}]", tolerance))
        return problems

    problems.append({"path": path, "reason": "unsupported type", "actual": type(actual).__name__})
    return problems


def max_relative_difference(expected, actual, path: str = "") -> tuple[float, str]:
    """Largest numeric drift and where it lives, for the failure message."""
    best = (0.0, path)
    if isinstance(expected, bool) or isinstance(actual, bool):
        return best
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if math.isnan(expected) or math.isnan(actual):
            return best
        return (_relative_difference(float(expected), float(actual)), path)
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) & set(actual)):
            candidate = max_relative_difference(expected[key], actual[key], f"{path}.{key}" if path else key)
            if candidate[0] > best[0]:
                best = candidate
        return best
    if isinstance(expected, list) and isinstance(actual, list):
        for index, (left, right) in enumerate(zip(expected, actual)):
            candidate = max_relative_difference(left, right, f"{path}[{index}]")
            if candidate[0] > best[0]:
                best = candidate
    return best


def check_frozen(path: Path, produced: dict, tolerance: float = TOLERANCE) -> int:
    """Shared --check body. Returns a process exit code."""
    frozen = json.loads(path.read_text(encoding="utf-8"))
    # The runtime stamp is expected to differ between machines; it is metadata, not
    # a result, so it is excluded from the comparison and reported instead.
    frozen_body = {key: value for key, value in frozen.items() if key != "runtime"}
    produced_body = {key: value for key, value in produced.items() if key != "runtime"}

    problems = compare(frozen_body, produced_body, tolerance=tolerance)
    drift, where = max_relative_difference(frozen_body, produced_body)
    if problems:
        print(f"{path.name}: {len(problems)} difference(s) outside tolerance {tolerance:g}")
        print(f"  max relative difference {drift:.3e} at {where}")
        for problem in problems[:10]:
            print(f"  {problem}")
        if len(problems) > 10:
            print(f"  ... and {len(problems) - 10} more")
        return 1
    print(
        f"{path.name}: structure identical, numbers within {tolerance:g} "
        f"(max relative difference {drift:.3e} at {where})"
    )
    return 0
