"""R07 C3: evaluate relaxing the parameter box (experiment only; default box unchanged).

The relaxed box multiplies every log-parameter bound outward:
    psiMax  [0.0001, 50]      (default [0.001, 5])
    psiMin  [-500, -0.0001]   (default [-20, -0.001])
    kappa   [0.01, 80]        (default [0.1, 8])
    zMIC    [1e-6, 1000]      (default [0.0001, 100])

Three comparisons, all on the same problems/datasets:
  1. optimizer stress: 240 random problems (same seed 20261229 as R06), default vs relaxed
     prod_r06 start design, reference = midpoint + 47 Sobol + algebraic starts in the
     same box;
  2. coverage: 8 truths x m in {12,40} x {design,tau,contam} x 20 replicates = 960
     datasets (seed 20261226, adaptive-eb), F / mHK / joint F coverage and boundary rate;
  3. real data: all 23 Foerster (2016) files, OLS on the paper slope table (and adaptive-eb
     where finite SEs exist), compared with drc 4.0.0 reference parameters and box flags.

Usage:
    python validation/research_replication/r07_box_relaxation.py --workers 8 --out <dir>
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_HERE = Path(__file__).resolve().parent
for _p in (str(_ROOT), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np

from validation.research_replication.r06_validation import TRUTHS, simulate

L_RELAX = np.log([0.0001, 0.0001, 0.01, 1e-6])
H_RELAX = np.log([50.0, 500.0, 80.0, 1000.0])
STRESS_SEED = 20261229
STRESS_X = np.r_[0, np.geomspace(.03, 30, 20)]
NOISES = (0.01, 0.03, 0.08)


@contextmanager
def _box(relaxed: bool):
    import validation.models.two_stage_regoes as ts
    old_L, old_H = ts.L, ts.H
    ts.L = L_RELAX if relaxed else np.log([.001, .001, .1, .0001])
    ts.H = H_RELAX if relaxed else np.log([5, 20, 8, 100])
    try:
        yield ts
    finally:
        ts.L, ts.H = old_L, old_H


def stress_one(seed: int):
    rng = np.random.default_rng(seed)
    import validation.models.two_stage_regoes as ts
    L0, H0 = np.log([.001, .001, .1, .0001]), np.log([5, 20, 8, 100])
    z_true = rng.uniform(L0 + 0.05 * (H0 - L0), H0 - 0.05 * (H0 - L0))
    noise = float(rng.choice(NOISES))
    # truth curve is box-independent
    y = ts.predict(STRESS_X, z_true) + rng.normal(0.0, noise, len(STRESS_X))
    w = np.ones(len(STRESS_X))
    out = dict(seed=seed, noise=noise)
    for tag, relaxed in (("default", False), ("relaxed", True)):
        with _box(relaxed) as ts:
            mid = (ts.L + ts.H) / 2
            alg = ts._algebraic_starts(STRESS_X, y, w)
            ref = ts._fit_full(STRESS_X, y, w, [mid, *ts._sobol_starts(47, seed + 555), *alg])
            sse_ref = ref[0]
            t0 = time.perf_counter()
            fit = ts._fit_full(STRESS_X, y, w, ts._full_starts(seed, 16, STRESS_X, y, w))
            dt = time.perf_counter() - t0
            out[f"{tag}_gap"] = float((fit[0] - sse_ref) / max(sse_ref, 1e-300))
            out[f"{tag}_ms"] = float(dt * 1000)
            out[f"{tag}_boundary"] = int(np.any(np.minimum(fit[1].x - ts.L, ts.H - fit[1].x) < 1e-5))
    return out


def _coverage_trial(task):
    scenario, m, regime, rep = task
    rows, truth, z_true, meta = simulate(scenario, m, regime, rep)
    out = []
    for tag, relaxed in (("default", False), ("relaxed", True)):
        with _box(relaxed) as ts:
            groups = ts.stage_one(rows)
            c = np.array([g["concentration"] for g in groups])
            y = np.array([g["slope"] for g in groups])
            n = len(y)
            try:
                w, lam, d0, s0, extras = ts._adaptive_eb_full(groups, robust=True)
            except ValueError as exc:
                out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, box=tag,
                                valid=False, reason="zero_variance", coverage_f=np.nan, coverage_mhk=np.nan,
                                joint_f=np.nan, boundary=np.nan, rel_rmse=np.nan))
                continue
            fit = ts.fit_two_stage(c, y, w)
            if fit is None:
                out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, box=tag,
                                valid=False, reason="fit_failed", coverage_f=np.nan, coverage_mhk=np.nan,
                                joint_f=np.nan, boundary=np.nan, rel_rmse=np.nan))
                continue
            F, ok = ts.profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
            hk = ts._hksj_factor(c, y, w, fit["z"], fit["sse"])
            from scipy.stats import f as f_dist
            fcrit = float(f_dist.ppf(0.95, 1, n - 4))
            est = np.exp(fit["z"]) * ts.SIGN
            cov_f = ok & (F <= fcrit)
            cov_mhk = ok & (F <= max(1.0, hk if np.isfinite(hk) else 1.0) * fcrit)
            boundary = bool(np.any(np.minimum(fit["z"] - ts.L, ts.H - fit["z"]) < 1e-5))
            out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, box=tag,
                            valid=bool(ok.all()), reason="", coverage_f=float(cov_f.mean()),
                            coverage_mhk=float(cov_mhk.mean()), joint_f=float(cov_f.all()),
                            boundary=float(boundary),
                            rel_rmse=float(np.sqrt(np.mean(((est - truth) / np.abs(truth)) ** 2)))))
    return out


def real_data(dataset: Path, drc_csv: Path):
    rows_out = []
    slopes = list(csv.DictReader((dataset / "stage1-slopes-r.csv").open()))
    files = sorted({r["file"] for r in slopes})
    drc = {r["file"]: r for r in csv.DictReader(drc_csv.open()) if r["ok"] == "TRUE"}
    from validation.research_replication.r06_real_data import groups_from_table
    for tag, relaxed in (("default", False), ("relaxed", True)):
        with _box(relaxed) as ts:
            for fn in files:
                tab = [dict(dose=float(r["dose"]), slope=float(r["slope"]),
                            se=(float(r["se"]) if r["se"] not in ("NA", "") else float("nan")),
                            n=int(r["n"])) for r in slopes if r["file"] == fn and r["slope"] not in ("NA", "")]
                for method in ("OLS", "adaptive-eb"):
                    groups = groups_from_table(tab, require_se=(method != "OLS"))
                    res = ts._analyze_groups(groups, method)
                    rec = dict(box=tag, file=fn, method=method, status=res.get("status"))
                    if res.get("status") == "GRID_CONSISTENT":
                        p = res["parameters"]
                        rec.update({k: float(p[k]) for k in ts.NAMES})
                        rec["boundary"] = [k for k, v in res["boundary"].items() if v]
                        rec["box_constrained"] = res.get("box_constrained", {})
                        if fn in drc:
                            ref = {k: float(drc[fn][k]) for k in ts.NAMES}
                            # engine rates are log10-based; drc-parameters-r.csv is natural-log based
                            p_ln = {"psiMax": p["psiMax"] * math.log(10.0), "psiMin": p["psiMin"] * math.log(10.0),
                                    "kappa": p["kappa"], "zMIC": p["zMIC"]}
                            rec["max_rel_vs_drc"] = float(max(abs(p_ln[k] - ref[k]) / abs(ref[k]) for k in ts.NAMES))
                    rows_out.append(rec)
    return rows_out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--stress-problems", type=int, default=240)
    ap.add_argument("--replicates", type=int, default=20)
    ap.add_argument("--dataset", type=Path, default=_ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1")
    ap.add_argument("--drc", type=Path, default=_ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1" / "drc-parameters-r.csv")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    # 1. optimizer stress
    seeds = [STRESS_SEED + i for i in range(a.stress_problems)]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        stress_rows = list(pool.map(stress_one, seeds, chunksize=4))
    stress_summary = {}
    for tag in ("default", "relaxed"):
        gaps = np.array([r[f"{tag}_gap"] for r in stress_rows])
        stress_summary[tag] = dict(
            gap_gt_1e6=float(np.mean(gaps > 1e-6)), gap_gt_1e4=float(np.mean(gaps > 1e-4)),
            gap_gt_1e2=float(np.mean(gaps > 1e-2)), max_gap=float(np.max(gaps)),
            mean_ms=float(np.mean([r[f"{tag}_ms"] for r in stress_rows])),
            boundary_rate=float(np.mean([r[f"{tag}_boundary"] for r in stress_rows])),
        )
    (a.out / "r07_box_stress.json").write_text(json.dumps(
        dict(seed=STRESS_SEED, problems=a.stress_problems, summary=stress_summary, rows=stress_rows), indent=2))
    print("stress", json.dumps(stress_summary, indent=2), flush=True)

    # 2. coverage
    tasks = [(s, m, g, i) for s in range(len(TRUTHS)) for m in (12, 40)
             for g in ("design", "tau", "contam") for i in range(a.replicates)]
    cov_rows = []
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for res in pool.map(_coverage_trial, tasks, chunksize=4):
            cov_rows.extend(res)
    import pandas as pd
    cd = pd.DataFrame(cov_rows)
    cd.to_csv(a.out / "r07_box_coverage_trials.csv", index=False)
    cov_summary = []
    for (m, regime, box), grp in cd.groupby(["m", "regime", "box"], sort=True):
        val = grp[grp.valid]
        cov_summary.append(dict(m=int(m), regime=regime, box=box, n=int(len(grp)), valid=int(len(val)),
                                coverage_f=float(val.coverage_f.mean()) if len(val) else None,
                                coverage_mhk=float(val.coverage_mhk.mean()) if len(val) else None,
                                joint_f=float(val.joint_f.mean()) if len(val) else None,
                                boundary_rate=float(grp.boundary.mean()),
                                rel_rmse=float(val.rel_rmse.mean()) if len(val) else None))
    pd.DataFrame(cov_summary).to_csv(a.out / "r07_box_coverage_summary.csv", index=False)
    print("coverage", pd.DataFrame(cov_summary).to_string(index=False), flush=True)

    # 3. real data
    real_rows = real_data(a.dataset, a.drc)
    with (a.out / "r07_box_real.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["box", "file", "method", "status", "psiMax", "psiMin", "kappa", "zMIC",
                                           "boundary", "box_constrained", "max_rel_vs_drc"])
        w.writeheader()
        for r in real_rows:
            rr = dict(r)
            rr["boundary"] = ",".join(rr.get("boundary", []))
            rr["box_constrained"] = json.dumps(rr.get("box_constrained", {}))
            w.writerow({k: rr.get(k) for k in w.fieldnames})
    real_summary = {}
    for tag in ("default", "relaxed"):
        for method in ("OLS", "adaptive-eb"):
            rs = [r for r in real_rows if r["box"] == tag and r["method"] == method and r["status"] == "GRID_CONSISTENT"]
            real_summary[f"{tag}_{method}"] = dict(
                n_fits=len(rs),
                n_boundary=int(sum(1 for r in rs if r.get("boundary"))),
                boundary_files=[r["file"] for r in rs if r.get("boundary")],
                n_within_1e3=int(sum(1 for r in rs if r.get("max_rel_vs_drc", 9) <= 1e-3)),
                max_rel_vs_drc=float(max((r.get("max_rel_vs_drc", 0) for r in rs), default=0)),
            )
    (a.out / "r07_box_real_summary.json").write_text(json.dumps(real_summary, indent=2))
    print("real", json.dumps(real_summary, indent=2), flush=True)

    payload = dict(kind="ecolab.research.r07_box_relaxation", schemaVersion="1.0.0",
                   default_bounds={"L": list(np.log([.001, .001, .1, .0001])), "H": list(np.log([5, 20, 8, 100]))},
                   relaxed_bounds={"L": L_RELAX.tolist(), "H": H_RELAX.tolist()},
                   stress=stress_summary, coverage=cov_summary, real=real_summary,
                   elapsed_seconds=round(time.time() - t0, 1))
    (a.out / "r07_box_relaxation.json").write_text(json.dumps(payload, indent=2))
    print("elapsed", payload["elapsed_seconds"], "s", flush=True)


if __name__ == "__main__":
    main()
