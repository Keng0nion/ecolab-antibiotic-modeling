"""Dataset access: the repository's canonical OD600 data and synthetic controls."""

from .canonical import (
    DEFAULT_DATASET_PATH,
    load_observations,
    role_arrays,
    split_by_role,
    trajectories,
)
from .reference import load_reference_result
from .synthetic import SyntheticDataset, generate_latent_od_dataset

__all__ = [
    "DEFAULT_DATASET_PATH",
    "SyntheticDataset",
    "generate_latent_od_dataset",
    "load_observations",
    "load_reference_result",
    "role_arrays",
    "split_by_role",
    "trajectories",
]
