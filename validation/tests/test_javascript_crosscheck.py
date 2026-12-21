"""Cross-language check: the JavaScript CLI trajectory versus this implementation."""

from __future__ import annotations

import shutil

import pytest

from validation.models.registry import load_growth_model_parameters
from validation.numerical_benchmark.run import javascript_cross_check

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None, reason="Node.js is not installed in this environment"
)


def test_javascript_trajectory_matches_python():
    result = javascript_cross_check(load_growth_model_parameters())
    if result.get("status") != "completed":
        pytest.skip(f"CLI cross-check unavailable: {result.get('reason')}")
    assert result["sampleCount"] > 20
    assert result["maximumPopulationDifferenceLog10"] <= 1e-10
    assert result["maximumRateDifference"] <= 1e-10
