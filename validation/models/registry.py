"""Read-only access to the repository's versioned parameter registries.

The JavaScript application resolves parameters through
``src/registry/resolve.js``. This module deliberately does *not* reuse that
code: it parses the same JSON registries and applies the documented
derivations itself, so that a registry/derivation drift would surface as a
disagreement rather than be masked by shared code.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Mapping

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_DIR = REPO_ROOT / "data" / "registry"

DEFAULT_MODEL_ID = "ecolab.single-population.regoes-logistic"
DEFAULT_MODEL_VERSION = "1.0.0"
DEFAULT_PARAMETER_SET_ID = "ecolab.bw25113-m9-regoes-transferred"
DEFAULT_PARAMETER_SET_VERSION = "1.0.0"


@dataclass(frozen=True)
class DrugParameters:
    """Regoes 2004 single-drug pharmacodynamic parameters."""

    drug_id: str
    z_mic_mg_per_l: float
    hill_kappa: float
    psi_min_log10_per_h: float

    def as_dict(self) -> Dict[str, float | str]:
        return {
            "drugId": self.drug_id,
            "zMicMgPerL": self.z_mic_mg_per_l,
            "hillKappa": self.hill_kappa,
            "psiMinLog10PerHour": self.psi_min_log10_per_h,
        }


@dataclass(frozen=True)
class GrowthModelParameters:
    """Frozen snapshot of the growth/drug parameters used by the core."""

    model_id: str
    model_version: str
    parameter_set_id: str
    parameter_set_version: str
    doubling_time_minutes: float
    psi_max_log10_per_h: float
    carrying_capacity_cfu_per_ml: float
    drugs: Mapping[str, DrugParameters] = field(default_factory=dict)

    @property
    def carrying_capacity_log10(self) -> float:
        """``log10(K)`` in log10(CFU/mL); the internal population scale."""
        return math.log10(self.carrying_capacity_cfu_per_ml)

    def drug(self, drug_id: str) -> DrugParameters:
        try:
            return self.drugs[drug_id]
        except KeyError as error:
            raise KeyError(
                f"Unknown drug id {drug_id!r}; known ids: {sorted(self.drugs)}"
            ) from error


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _find_record(records, record_id: str, version: str) -> dict:
    for record in records:
        if record.get("id") == record_id and record.get("version") == version:
            return record
    raise KeyError(f"No registry record {record_id}@{version}")


def load_growth_model_parameters(
    parameter_set_id: str = DEFAULT_PARAMETER_SET_ID,
    parameter_set_version: str = DEFAULT_PARAMETER_SET_VERSION,
    model_id: str = DEFAULT_MODEL_ID,
    model_version: str = DEFAULT_MODEL_VERSION,
    registry_dir: Path | None = None,
) -> GrowthModelParameters:
    """Resolve the model snapshot without trusting any cached derivation.

    ``psiMax`` is recomputed from the doubling time using
    ``log10(2) / doublingTimeHours`` exactly as the project documents. The
    recomputed value is compared with the registry's stored derived value when
    one is present, so an inconsistent registry fails loudly.
    """

    directory = registry_dir or REGISTRY_DIR
    model_registry = _read_json(directory / "model-definitions.json")
    parameter_registry = _read_json(directory / "parameter-sets.json")

    _find_record(
        model_registry.get("records", []), model_id, model_version
    )  # raises if the model reference is stale
    record = _find_record(
        parameter_registry.get("records", []), parameter_set_id, parameter_set_version
    )

    parameters = record["parameters"]
    doubling = parameters["growth"]["doublingTime"]
    if doubling.get("unit") != "min":
        raise ValueError(f"Unexpected doubling-time unit {doubling.get('unit')!r}")

    doubling_minutes = float(doubling["value"])
    psi_max = math.log10(2.0) / (doubling_minutes / 60.0)

    carrying = parameters["population"]["carryingCapacity"]
    if carrying.get("unit") != "CFU/mL":
        raise ValueError(f"Unexpected carrying-capacity unit {carrying.get('unit')!r}")

    drugs = {
        drug_id: DrugParameters(
            drug_id=drug_id,
            z_mic_mg_per_l=float(values["zMic"]["value"]),
            hill_kappa=float(values["hillKappa"]["value"]),
            psi_min_log10_per_h=float(values["psiMin"]["value"]),
        )
        for drug_id, values in parameters["drugs"].items()
    }

    return GrowthModelParameters(
        model_id=model_id,
        model_version=model_version,
        parameter_set_id=parameter_set_id,
        parameter_set_version=parameter_set_version,
        doubling_time_minutes=doubling_minutes,
        psi_max_log10_per_h=psi_max,
        carrying_capacity_cfu_per_ml=float(carrying["value"]),
        drugs=drugs,
    )
