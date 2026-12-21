"""Synthetic OD600 datasets with a known generating parameter vector.

Parameter recovery only means something if the truth is known exactly. These
generators produce data from the *same* structural model used by the fitter, so
a recovery experiment measures estimator behaviour (bias, variance, interval
coverage) rather than model misspecification. Misspecification is deliberately
kept out of the primary recovery grid and reported separately as a stress case.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..models.profile import latent_fractions_at
from ..models.registry import GrowthModelParameters


@dataclass(frozen=True)
class SyntheticDataset:
    times_hours: np.ndarray
    observed_od: np.ndarray
    unit_ids: list[str]
    truth: dict[str, float]
    noise_sigma_od: float
    seed: int
    metadata: dict = field(default_factory=dict)

    @property
    def observation_count(self) -> int:
        return int(self.observed_od.size)

    @property
    def unit_count(self) -> int:
        return len(set(self.unit_ids))


def default_time_grid(start: float = 0.5, stop: float = 22.0, step: float = 0.5) -> np.ndarray:
    count = int(round((stop - start) / step)) + 1
    return np.round(start + step * np.arange(count), 10)


def generate_latent_od_dataset(
    parameters: GrowthModelParameters,
    psi_max_log10_per_h: float,
    initial_log10_population: float,
    baseline_od: float,
    scale_od: float,
    unit_count: int = 8,
    times_hours: np.ndarray | None = None,
    noise_sigma_od: float = 0.004,
    seed: int = 0,
    unit_offsets: bool = False,
    offset_sigma_od: float = 0.0,
) -> SyntheticDataset:
    """Simulate untreated OD600 curves from the latent model.

    Noise is additive Gaussian on the OD scale, matching the homoscedastic
    residual assumption used by the profile likelihood. ``unit_offsets`` adds a
    per-curve random intercept, which the primary analysis does *not* model; it
    exists so a stress case can quantify the cost of ignoring it.
    """

    times = default_time_grid() if times_hours is None else np.asarray(times_hours, dtype=float)
    carrying = parameters.carrying_capacity_log10
    fractions = latent_fractions_at(
        times, psi_max_log10_per_h, initial_log10_population, carrying
    )
    rng = np.random.default_rng(seed)
    rows_times: list[float] = []
    rows_values: list[float] = []
    rows_units: list[str] = []
    for unit in range(unit_count):
        offset = float(rng.normal(0.0, offset_sigma_od)) if unit_offsets else 0.0
        noise = rng.normal(0.0, noise_sigma_od, size=times.size)
        values = baseline_od + scale_od * fractions + offset + noise
        rows_times.extend(times.tolist())
        rows_values.extend(values.tolist())
        rows_units.extend([f"synthetic-curve-{unit + 1:02d}"] * times.size)

    return SyntheticDataset(
        times_hours=np.asarray(rows_times, dtype=float),
        observed_od=np.asarray(rows_values, dtype=float),
        unit_ids=rows_units,
        truth={
            "psiMaxLog10PerHour": float(psi_max_log10_per_h),
            "initialStates.pooled.log10PopulationDensity": float(initial_log10_population),
            "baselineOd": float(baseline_od),
            "scaleOd": float(scale_od),
        },
        noise_sigma_od=float(noise_sigma_od),
        seed=int(seed),
        metadata={
            "generator": "logistic_latent_plus_linear_od_layer",
            "unitCount": unit_count,
            "timeCount": int(times.size),
            "unitOffsets": bool(unit_offsets),
            "offsetSigmaOd": float(offset_sigma_od),
            "carryingCapacityLog10": carrying,
            "note": (
                "Synthetic control data. Not measurements; not evidence about "
                "any real strain, medium or antibiotic."
            ),
        },
    )
