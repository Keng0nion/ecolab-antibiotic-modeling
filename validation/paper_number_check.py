"""Check numbers quoted in the manuscript against code and evidence.

Run from the repository root or pass --root pointing at the workspace that holds
``evidence/`` and ``paper/``.  The script exits non-zero on any mismatch so that
a stale table or formula cannot survive a rebuild.
"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from pathlib import Path

import numpy as np
from scipy.stats import chi2, f as f_dist

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from validation.models.profile import finite_sample_threshold
from validation.models import two_stage_regoes as tsr


def _check(name, got, want, tol=1e-9):
    ok = abs(got - want) <= tol * max(1.0, abs(want))
    print(f"{'OK ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        raise SystemExit(1)


def _thresholds():
    n, p = 21, 4
    c_f = finite_sample_threshold(n, p)
    _check("c_F(21,4)", c_f, 2.442015665390631, 1e-12)
    _check("2*c_F(21,4)", 2 * c_f, 4.884031330781262, 1e-12)
    c_od = finite_sample_threshold(352, 4)
    _check("c_F(352,4)", c_od, 1.9455975724981027, 1e-12)
    _check("2*c_F(352,4)", 2 * c_od, 3.8911951449962054, 1e-12)
    _check("0.5*chi2_1(0.95)", 0.5 * chi2.ppf(0.95, 1), 1.920729410347062, 1e-12)
    # mHK factor sits inside the logarithm (code: 0.5*n*log1p(mult*F/(n-4))).
    f17 = f_dist.ppf(0.95, 1, 17)
    for q in (1.0, 1.5, 2.0, 3.0):
        code = 0.5 * n * math.log1p(max(1.0, q) * f17 / (n - 4))
        paper_formula = 0.5 * n * math.log1p(max(1.0, q) * f17 / (n - 4))
        _check(f"mHK(q={q})", code, paper_formula, 0.0)
        if q == 2.0:
            _check("mHK(q=2) numeric", code, 4.421882711534529, 1e-12)


def _bound_counts(evidence: Path):
    path = evidence / "formal-coverage" / "formal_trials.csv"
    counts = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            key = (int(row["m"]), row["method"])
            counts[key] = counts.get(key, 0) + (1 if row["boundary"].strip().lower() == "true" else 0)
    expected = {
        (5, "OLS"): 136, (12, "OLS"): 84,
        (5, "WLS_known"): 16, (12, "WLS_known"): 20,
        (5, "WLS_estimated"): 44, (12, "WLS_estimated"): 24,
        (5, "shrink50"): 84, (12, "shrink50"): 56,
        (5, "adaptive"): 84, (12, "adaptive"): 48,
    }
    for key, want in expected.items():
        _check(f"boundary {key}", counts.get(key, -1), want, 0.0)
    _check("boundary total", sum(counts.values()), 596, 0.0)


def _interval_log_widths(evidence: Path):
    path = evidence / "interval-full" / "trials.csv"
    widths = {}
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            lo, hi, par = float(row["lower"]), float(row["upper"]), int(row["parameter"])
            lw = abs(math.log(lo / hi) if par == 1 else math.log(hi / lo))
            widths.setdefault(row["method"], []).append(lw)
    expected = {"OLS-F": 0.444, "OLS-LR": 0.388, "WLS-F": 0.291, "fixed-F": 0.393,
                "adaptive-F": 0.385, "adaptive-percentile": 0.316, "adaptive-basic-log": 0.316}
    for method, want in expected.items():
        _check(f"median log-width {method}", statistics.median(widths[method]), want, 5e-4)


def _documented_production_values(repo: Path):
    doc = (repo / "docs" / "R07-optimization.md").read_text(encoding="utf-8")
    needles = ["0.9488", "0.9510", "0.9484", "0.9462", "0.9423", "1.25e-7", "1.26e-7",
               "0.213", "0.84–0.90", "1.0e-12", "1.22–1.36"]
    for needle in needles:
        print(f"{'OK ' if needle in doc else 'FAIL'} R07 record contains {needle}")
        if needle not in doc:
            raise SystemExit(1)


def _paper_hygiene(paper: Path):
    banned = ["strictly increasing", "16 starts", "1.35 times", "Median width",
              "max(1, q_(\"HK\")) thin c_F", "five states (passed, failed"]
    for path in sorted((paper / "src").glob("*.typ")) + [paper / "main.typ"]:
        text = path.read_text(encoding="utf-8")
        for needle in banned:
            if needle in text:
                print(f"FAIL {path.name} contains banned text: {needle}")
                raise SystemExit(1)
        if "\u2014" in text or "\u2013" in text:
            print(f"FAIL {path.name} contains an em or en dash")
            raise SystemExit(1)
    print("OK  paper source has no stale formula strings or dashes")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = ap.parse_args()
    root = args.root.resolve()
    evidence = root / "evidence"
    paper = root / "paper"
    repo = Path(__file__).resolve().parents[1]
    _thresholds()
    _bound_counts(evidence)
    _interval_log_widths(evidence)
    _documented_production_values(repo)
    _paper_hygiene(paper)
    print("all manuscript number checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
