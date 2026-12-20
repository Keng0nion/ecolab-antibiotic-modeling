import json
from pathlib import Path
import numpy as np
root = Path("review-final")
for method in ("OLS", "WLS", "fixed", "adaptive"):
    cli = json.loads((root / (method + ".json")).read_text())
    http = json.loads((root / "http" / (method + ".json")).read_text())
    assert cli["status"] == http["status"] == "GRID_CONSISTENT"
    assert cli["residual_df"] == http["residual_df"] == 17
    for key, value in cli["parameters"].items():
        assert abs(value - http["parameters"][key]) <= 1e-5, (method, key)
    np.testing.assert_allclose(cli["weights"], http["weights"], rtol=1e-8, atol=1e-10)
    assert abs(cli["shrinkage"] - http["shrinkage"]) <= 1e-10
    print(method, "independent interface comparison passed")
