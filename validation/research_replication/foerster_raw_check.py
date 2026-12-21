"""Verify EcoLab's derived Foerster rates against the original time-kill data in PDfunction-Reproduce.

For every WT antibiotic file (Table1/data) and every WHO panel file (Figure2/data) the stage-one
growth-rate slope is recomputed from the raw counts:
  * left-censored Tobit regression of ln(CFU) on hours over 0..6 h, left = ln(100)  (as in Foerster et al. 2016, censReg)
  * ordinary least squares on ln(CFU) over the same window (no censoring)
and compared with the derived rates in validation/research_replication/inputs.csv (F: groups).

Usage: python validation/research_replication/foerster_raw_check.py --pd-root ../../pd-input/PDfunction-Reproduce --out DIR
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.stats import norm

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read_txt(path: Path):
    rows = []
    with path.open(newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            r = {(k.strip() if k else k): v for k, v in r.items()}
            rows.append(dict(dose=float(r["antibiotic.conc"]), hours=float(r["hours"]),
                             count=float(r["count"]), dilution=float(r["dilution"])))
    return rows


def cfu(r):
    v = r["count"] * r["dilution"] * 100.0
    return 100.0 if v == 0 else v


def tobit_slope(x, y, left=math.log(100.0)):
    def nll(p):
        a, b, ls = p
        s = math.exp(ls)
        mu = a + b * x
        unc = y > left + 1e-12
        ll = np.sum(norm.logpdf((y[unc] - mu[unc]) / s) - ls)
        ll += np.sum(norm.logcdf((left - mu[~unc]) / s))
        return -ll
    res = minimize(nll, [float(y[0]), 0.0, math.log(0.5)], method="Nelder-Mead",
                   options=dict(maxiter=40000, xatol=1e-11, fatol=1e-11))
    return float(res.x[1]), bool(res.success)


def ols_slope(x, y):
    xc = x - x.mean()
    return float((xc @ (y - y.mean())) / (xc @ xc))


def slopes_for_file(path: Path):
    rows = read_txt(path)
    by = defaultdict(list)
    for r in rows:
        if 0.0 <= r["hours"] <= 6.0:
            by[r["dose"]].append(r)
    out = {}
    for dose, pts in sorted(by.items()):
        x = np.array([p["hours"] for p in pts], float)
        y = np.array([math.log(cfu(p)) for p in pts], float)
        censored = int(np.sum(y <= math.log(100.0) + 1e-12))
        tb, ok = tobit_slope(x, y)
        out[dose] = dict(n=len(pts), censored=censored, tobit_slope=tb, tobit_ok=ok, ols_slope=ols_slope(x, y))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pd-root", type=Path, default=ROOT.parent / "pd-input" / "PDfunction-Reproduce")
    ap.add_argument("--out", type=Path, default=HERE)
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)

    inputs = defaultdict(list)
    with (HERE / "inputs.csv").open(newline="") as fh:
        for r in csv.DictReader(fh):
            if r["group"].startswith("F:"):
                inputs[r["group"]].append((float(r["concentration"]), float(r["rate"])))

    # mapping: EcoLab group -> raw file stem candidates
    mapping = {
        "F:WT": ["Table1/data/19_3_2015_WT_CIP.txt", "Table1/data/22_3_2015_WT_CIP.txt"],
        "F:WHOG": ["Figure2/data/WHOG_CIP.txt"],
        "F:WHOK": ["Figure2/data/WHOK_CIP.txt"],
        "F:WHOL": ["Figure2/data/WHOL_CIP.txt"],
        "F:WHOM": ["Figure2/data/WHOM_CIP.txt"],
        "F:WHON": ["Figure2/data/WHON_CIP.txt"],
    }
    report = {"files": {}, "comparison": {}, "wt_0_15625": {}}
    for group, rels in mapping.items():
        derived = inputs[group]
        doses = [d for d, _ in derived]
        rates = dict(derived)
        best = None
        for rel in rels:
            path = a.pd_root / rel
            if not path.exists():
                print("missing", path)
                continue
            sl = slopes_for_file(path)
            report["files"][rel] = {str(k): v for k, v in sl.items()}
            common = sorted(set(doses) & set(sl))
            diffs = [abs(sl[d]["tobit_slope"] - rates[d]) for d in common]
            entry = dict(n_common=len(common), max_abs_diff=max(diffs) if diffs else None,
                         mean_abs_diff=float(np.mean(diffs)) if diffs else None)
            if best is None or (entry["mean_abs_diff"] is not None and (best[1]["mean_abs_diff"] is None or entry["mean_abs_diff"] < best[1]["mean_abs_diff"])):
                best = (rel, entry)
            print(f"{group:7s} {rel:42s} doses={len(common):2d}/{len(doses)}  max|Δ|={entry['max_abs_diff']:.4g}  mean|Δ|={entry['mean_abs_diff']:.4g}")
        if best:
            report["comparison"][group] = dict(file=best[0], **best[1])

    # detail for the disputed WT 12th point (0.15625 mg/L)
    for rel in mapping["F:WT"]:
        sl = report["files"].get(rel, {})
        key = [k for k in sl if abs(float(k) - 0.15625) < 1e-9]
        if key:
            report["wt_0_15625"][rel] = sl[key[0]]
            print(f"WT 0.15625 mg/L in {rel}: n={sl[key[0]]['n']} censored={sl[key[0]]['censored']} tobit={sl[key[0]]['tobit_slope']:.3f} ols={sl[key[0]]['ols_slope']:.3f} derived={rates.get(0.15625)}")

    (out / "foerster_raw_check.json").write_text(json.dumps(report, indent=2))
    print("written", out / "foerster_raw_check.json")


if __name__ == "__main__":
    main()
