"""Generate the two larger synthetic fixtures added in R03.1.

r03_synthetic_wide.csv  : 21 groups x 12 time points (0..2 h), truth (0.4, -1.2, 1.4, 1.0), sd 0.03, seed 20261219
r03_synthetic_large.csv : 30 groups x 8 time points (0..1.5 h), truth (0.4, -1.2, 1.4, 1.0), sd 0.03, seed 20261220

Both keep the five-column contract of r02_synthetic.csv and are deterministic.
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
from scipy.special import expit

HERE = Path(__file__).resolve().parent
DATASETS = HERE.parent / "datasets"
TRUTH = np.array([0.4, -1.2, 1.4, 1.0])


def predict(c):
    a, b, k, m = TRUTH
    with np.errstate(divide="ignore"):
        q = expit(k * (np.log(c) - np.log(m)) - np.log(-b / a))
    return a - (a - b) * q


def write_fixture(path: Path, concentrations, times, sd: float, seed: int, y0: float = 6.0):
    rng = np.random.default_rng(seed)
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "concentration_mg_l", "time_h", "log10_cfu_ml", "censoring"])
        for gi, c in enumerate(concentrations):
            psi = float(predict(c))
            for t in times:
                y = y0 + psi * t + rng.normal(0, sd)
                w.writerow([gi, repr(float(c)), repr(float(t)), repr(float(y)), "none"])
    print(path.name, len(concentrations), "groups x", len(times), "points =", len(concentrations) * len(times), "rows")


def main():
    write_fixture(DATASETS / "r03_synthetic_wide.csv",
                  np.r_[0.0, np.geomspace(0.03, 30.0, 20)], np.linspace(0.0, 2.0, 12), 0.03, 20261219)
    write_fixture(DATASETS / "r03_synthetic_large.csv",
                  np.r_[0.0, np.geomspace(0.03, 30.0, 29)], np.linspace(0.0, 1.5, 8), 0.03, 20261220)


if __name__ == "__main__":
    main()
