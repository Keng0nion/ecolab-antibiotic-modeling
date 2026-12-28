"""Shared configuration for the R57 P0-2 M5 Tobit interval-width experiment."""
from __future__ import annotations

from collections import OrderedDict

SEED = 20261226
REGIME_INDEX = 6  # REGIMES.index("lod") in r06_validation.py
REPLICATES = 20
BLOCK_START = 700
BLOCK_END = 719
BLOCK_NAME = "block_700_719"
M_LIST = (5, 8, 12, 20, 40)
NAMES = ("psiMax", "psiMin", "kappa", "zMIC")

BOOTSTRAP_B = 5000
BOOTSTRAP_SEED = 20261232
WILSON_Z = 1.959963984540054

LOCK_PATH = "/tmp/ecolab-heavy.lock"
LOAD_THRESHOLD = 30.0
POLL_SECONDS = 10.0

# Pre-registered materiality bound for the median log width ratio:
# exp(median log(width_candidate / width_baseline)) <= 1.5.
WIDTH_RATIO_MATERIAL = 1.5

CANDIDATES = OrderedDict([
    ("baseline", dict(
        se_method="observed", guard="none", sigma_floor=1e-4,
        max_censored_fraction=0.8, rv_threshold=1e-4,
        description="current default adaptive-eb (observed SE, no guard)")),
    ("drop_high_cens_0.75", dict(
        se_method="observed", guard="drop_high_cens", sigma_floor=1e-4,
        max_censored_fraction=0.75, rv_threshold=1e-4,
        description="drop high-censoring groups (threshold 0.75)")),
])


def candidate_cli_args(name: str) -> list[str]:
    spec = CANDIDATES[name]
    return [
        "--tobit-se", str(spec["se_method"]),
        "--tobit-guard", str(spec["guard"]),
        "--sigma-floor", repr(float(spec["sigma_floor"])),
        "--max-censored-fraction", repr(float(spec["max_censored_fraction"])),
        "--rv-threshold", repr(float(spec["rv_threshold"])),
    ]
