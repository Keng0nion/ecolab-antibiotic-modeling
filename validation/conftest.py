"""Pytest configuration: make the repository root importable.

Tests are run either as ``python -m pytest validation/tests`` from the
repository root or as ``pytest validation/tests`` from anywhere. Both need
``validation`` to be importable as a package, so the repository root is added
explicitly instead of relying on pytest's rootdir inference.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
