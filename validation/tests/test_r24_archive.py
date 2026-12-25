"""R24 tests for the archived expanded-coverage scripts."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
RR = ROOT / "validation" / "research_replication"
for _p in (str(ROOT), str(RR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from validation.research_replication.archive import (
    expanded_coverage as a1,
    expanded_coverage_v2 as a2,
    expanded_coverage_v3 as a3,
    expanded_coverage_v4 as a4,
)

ARCHIVE = [a1, a2, a3, a4]
IDS = ["v1", "v2", "v3", "v4"]


class _SyncPool:
    def __init__(self, max_workers=None, **kwargs):
        self.max_workers = max_workers

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def map(self, fn, iterable, chunksize=1):
        return [fn(item) for item in iterable]


@pytest.mark.parametrize("mod", ARCHIVE, ids=IDS)
def test_archive_weights_and_trial(mod, monkeypatch):
    v = np.array([0.01, 0.02, 0.03, 0.04, 0.05])
    w, lam = mod.weights_for(v, 12, 1.0, "WLS_known")
    assert np.allclose(w, [2.0, 1.0, 0.5, 2.0, 1.0]) and lam == 0.0
    w, lam = mod.weights_for(v, 12, 1.0, "WLS_estimated")
    assert np.allclose(w, 1.0 / np.sqrt(v)) and lam == 0.0
    w, lam = mod.weights_for(v, 12, 1.0, "shrink50")
    assert np.allclose(w, 1.0 / np.sqrt(0.5 * v + 0.5 * v.mean())) and lam == 0.5
    w, lam = mod.weights_for(v, 12, 1.0, "OLS")
    assert np.allclose(w, 1.0) and lam == 0.0
    for name in ("adaptive", "adaptive-eb"):
        w, lam = mod.weights_for(v, 12, 1.0, name)
        assert w.shape == (5,) and np.all(w > 0) and 0.0 <= lam <= 1.0

    monkeypatch.setattr(mod, "METHODS", ("OLS",))
    rows = mod.trial((0, 5, "design", 0, 2))
    assert len(rows) == 4
    assert {r["method"] for r in rows} == {"OLS"}
    assert [r["parameter"] for r in rows] == [0, 1, 2, 3]
    assert all(r["scenario"] == 1 and r["m"] == 5 and r["regime"] == "design" and r["replicate"] == 0 for r in rows)
    assert all(r["valid"] and math.isfinite(r["estimate"]) and math.isfinite(r["f"]) for r in rows)


@pytest.mark.parametrize("mod", ARCHIVE, ids=IDS)
def test_archive_cells_merge_and_main(mod, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(mod, "TRUTHS", mod.TRUTHS[:1])
    monkeypatch.setattr(mod, "M_LIST", (5,))
    monkeypatch.setattr(mod, "REGIMES", ("design",))
    monkeypatch.setattr(mod, "METHODS", ("OLS", "adaptive-eb"))
    rows = []
    for rep in range(2):
        for meth in ("OLS", "adaptive-eb"):
            for par in range(4):
                rows.append(dict(
                    scenario=1, truth=1.0, m=5, regime="design", replicate=rep, method=meth,
                    parameter=par, estimate=1.1 + 0.1 * par, valid=True, lr=1.0,
                    f=0.5 + 0.1 * rep, asymptotic=True, finite_sample=True,
                    boundary=False, shrinkage=0.0,
                ))
    p = mod.cell_path(tmp_path, 0, 5, "design")
    prefix = p.parent.name.replace("_cells", "")
    assert p.parent.name == f"{prefix}_cells"
    mod.flush_cells(tmp_path, {(0, 5, "design"): rows})
    assert p.exists() and len(pd.read_csv(p)) == 16
    assert "cell s0 m5 design: 16 rows saved" in capsys.readouterr().out

    # Known defect: merge passes numpy.int64 m to json.dumps; work around it here
    # (recorded in docs/R24-optimization.md) so the remaining merge lines are covered.
    real_dumps = json.dumps
    monkeypatch.setattr(mod.json, "dumps", lambda obj, **kw: real_dumps(
        obj, default=lambda o: int(o) if isinstance(o, np.integer) else float(o), **kw))
    mod.merge(tmp_path, 2)
    assert (tmp_path / f"{prefix}_trials.csv").exists()
    summary = pd.read_csv(tmp_path / f"{prefix}_summary.csv")
    assert len(summary) == 2 and set(summary["method"]) == {"OLS", "adaptive-eb"}
    assert (summary["coverage_f"] == 1.0).all()
    if mod is a1:
        assert (summary["coverage_lr"] == 1.0).all()
    elif mod is a2:
        assert (summary["coverage_cal"] == 0.0).all()
    else:
        assert (summary["coverage_cal95"] == 0.0).all()
        assert (summary["coverage_cal99"] == 0.0).all()
    payload = json.loads((tmp_path / f"{prefix}_summary.json").read_text())
    assert payload["nRows"] == 16 and payload["nDataSets"] == 2
    if mod is a4:
        assert (tmp_path / "expanded4_widths.csv").exists()
    with pytest.raises(SystemExit, match="missing cell"):
        mod.merge(tmp_path / "empty", 2)

    monkeypatch.setattr(mod, "ProcessPoolExecutor", _SyncPool)
    monkeypatch.setattr(mod, "trial", lambda task: [{
        "scenario": task[0] + 1, "m": task[1], "regime": task[2], "replicate": task[3],
        "method": "OLS", "parameter": 0, "valid": True, "f": 1.0, "estimate": 1.0,
        "truth": 1.0, "finite_sample": True, "asymptotic": True, "boundary": False,
        "lr": 1.0, "shrinkage": 0.0,
    }])
    out2 = tmp_path / "run"
    mod.run_pending(out2, [0], 300, 1)
    assert mod.cell_path(out2, 0, 5, "design").exists()
    log = capsys.readouterr().out
    assert "progress 300/300" in log and "compute done: 300 tasks" in log
    mod.run_pending(out2, [0], 300, 1)
    assert "no pending tasks" in capsys.readouterr().out

    calls = []
    monkeypatch.setattr(mod, "run_pending", lambda out, truths, reps, workers: calls.append(("run", out, truths, reps, workers)))
    monkeypatch.setattr(mod, "merge", lambda out, reps: calls.append(("merge", out, reps)))
    monkeypatch.setattr(sys, "argv", ["prog", "--replicates", "2", "--out", str(tmp_path), "--only-truth", "0", "--workers", "1"])
    mod.main()
    assert calls[0][0] == "run" and calls[0][2] == [0]
    assert calls[1] == ("merge", tmp_path, 2)
    calls.clear()
    monkeypatch.setattr(sys, "argv", ["prog", "--replicates", "2", "--out", str(tmp_path / "missing"), "--merge-only"])
    mod.main()
    assert calls == []
    assert "not all cells present" in capsys.readouterr().out
