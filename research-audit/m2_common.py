"""Shared configuration for the R49 M2 Tobit calibration pre-registered experiment."""
from __future__ import annotations

from collections import OrderedDict

SEED = 20261226
REGIME_INDEX = 6  # REGIMES.index("lod") in r06_validation.py
REPLICATES = 20
CALIBRATION_START = 500
VALIDATION_START = 600
M_LIST = (5, 8, 12, 20, 40)
NAMES = ("psiMax", "psiMin", "kappa", "zMIC")

BOOTSTRAP_B = 5000
BOOTSTRAP_SEED = 20261232
WILSON_Z = 1.959963984540054

LOCK_PATH = "/tmp/ecolab-heavy.lock"
LOAD_THRESHOLD = 30.0
POLL_SECONDS = 10.0

CANDIDATES = OrderedDict([
    ("baseline", dict(
        se_method="observed", guard="none", sigma_floor=1e-4,
        max_censored_fraction=0.8, rv_threshold=1e-4,
        description="current default adaptive-eb (observed SE, no guard)")),
    ("hc3", dict(
        se_method="hc3", guard="none", sigma_floor=1e-4,
        max_censored_fraction=0.8, rv_threshold=1e-4,
        description="robust SE (HC3) alone")),
    ("bhhh", dict(
        se_method="bhhh", guard="none", sigma_floor=1e-4,
        max_censored_fraction=0.8, rv_threshold=1e-4,
        description="robust SE (BHHH/OPG) alone")),
    ("hc1", dict(
        se_method="hc1", guard="none", sigma_floor=1e-4,
        max_censored_fraction=0.8, rv_threshold=1e-4,
        description="robust SE (HC1) alone")),
    ("sigma_floor_0.02", dict(
        se_method="observed", guard="none", sigma_floor=0.02,
        max_censored_fraction=0.8, rv_threshold=1e-4,
        description="sigma lower bound alone")),
    ("drop_high_cens_0.75", dict(
        se_method="observed", guard="drop_high_cens", sigma_floor=1e-4,
        max_censored_fraction=0.75, rv_threshold=1e-4,
        description="drop high-censoring groups (threshold 0.75)")),
    ("drop_high_cens_0.80", dict(
        se_method="observed", guard="drop_high_cens", sigma_floor=1e-4,
        max_censored_fraction=0.80, rv_threshold=1e-4,
        description="drop high-censoring groups (threshold 0.80)")),
    ("drop_sigma_bound_or_high_cens_0.80", dict(
        se_method="observed", guard="drop_sigma_bound_or_high_cens", sigma_floor=1e-4,
        max_censored_fraction=0.80, rv_threshold=1e-4,
        description="drop sigma-bound or high-censoring groups (R15 exploratory best)")),
    ("drop_rv_or_maxiter", dict(
        se_method="observed", guard="drop_rv_or_maxiter", sigma_floor=1e-4,
        max_censored_fraction=0.8, rv_threshold=1e-4,
        description="drop low residual-variance or non-converged groups")),
    ("hc3_drop_sigma_bound_or_high_cens_0.80", dict(
        se_method="hc3", guard="drop_sigma_bound_or_high_cens", sigma_floor=1e-4,
        max_censored_fraction=0.80, rv_threshold=1e-4,
        description="robust SE + drop-group")),
    ("hc1_drop_high_cens_0.80", dict(
        se_method="hc1", guard="drop_high_cens", sigma_floor=1e-4,
        max_censored_fraction=0.80, rv_threshold=1e-4,
        description="robust SE + drop-group")),
    ("hc3_drop_sigma_bound_or_high_cens_0.80_sigma_floor_0.02", dict(
        se_method="hc3", guard="drop_sigma_bound_or_high_cens", sigma_floor=0.02,
        max_censored_fraction=0.80, rv_threshold=1e-4,
        description="robust SE + drop-group + sigma floor")),
])


def non_default_count(spec: dict) -> int:
    return sum([
        spec["se_method"] != "observed",
        spec["guard"] != "none",
        float(spec["sigma_floor"]) != 1e-4,
        float(spec["max_censored_fraction"]) != 0.8,
        float(spec["rv_threshold"]) != 1e-4,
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
