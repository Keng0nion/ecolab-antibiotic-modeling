"""R07 evidence corrections: coverage vs interval informativeness, and per-parameter
psiMin / kappa mechanism checks.

Subcommands
-----------
``width``
    Re-runs the production-aligned R06 simulation design with a reduced number of
    replicates (default 5 per cell, same seed 20261226 so the first replicates match
    R06) and computes *actual profile intervals* for all five methods, recording
    log-width, fraction of the parameter-box width, and whether an interval endpoint
    touches the box bound.  Outputs r07_width_summary.csv, r07_width_per_parameter.csv
    and r07_width.json.
``mechanism``
    Reads the R06 trials table (``--trials``) and quantifies why psiMin relative RMSE
    stays ~8-10 and why kappa relative RMSE rises at m=40, then re-fits representative
    datasets with 200 random starts and profile intervals to test whether the extremes
    are optimizer failures or flat-likelihood/boundary optima.

Usage:
    python validation/research_replication/r07_evidence.py width --replicates 5 \
        --workers 8 --out <dir>
    python validation/research_replication/r07_evidence.py mechanism \
        --trials <r06_trials.csv.gz> --out <dir>
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_HERE = Path(__file__).resolve().parent
for _p in (str(_ROOT), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
import pandas as pd

from validation.models.two_stage_regoes import (
    H, L, NAMES, SIGN, _Profile, _adaptive_eb_full, _covariance, _fit_full,
    _profile_intervals, analyze, fit_two_stage, profile_f_statistics, stage_one, weights,
)
from validation.research_replication.r06_validation import (
    M_LIST, REGIMES, SEED, TRUTHS, X, simulate,
)

METHODS = ("OLS", "WLS", "adaptive", "adaptive-eb", "eb-r04")
BOUNDS = {name: (float(min(a, b)), float(max(a, b)))
          for name, a, b in zip(NAMES, np.exp(L) * SIGN, np.exp(H) * SIGN)}
_PSI_MIN_LOWER = float(np.exp(H[1]) * SIGN[1])
_SCENARIO_INDEX = next(i for i, truth in enumerate(TRUTHS)
                       if np.allclose(truth, [0.20, -0.40, 0.50, 2.0]))


def _weights_for(groups, method):
    if method == "eb-r04":
        w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=False)
        return w
    if method == "adaptive-eb":
        w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=True)
        return w
    w, _ = weights(groups, method)
    return w


def _log_width(low, high):
    a, b = abs(float(low)), abs(float(high))
    lo, hi = min(a, b), max(a, b)
    if lo <= 0 or hi <= 0:
        return None
    return float(np.log(hi / lo))


def width_trial(task):
    scenario, m, regime, rep = task
    rows, truth, z_true, meta = simulate(scenario, m, regime, rep)
    groups = stage_one(rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    n = len(y)
    out = []
    for method in METHODS:
        try:
            w = _weights_for(groups, method)
        except ValueError as exc:
            for pname in (*NAMES, "__all__"):
                out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep,
                                method=method, parameter=pname, valid=False,
                                reason="zero_variance", **{k: np.nan for k in
                                ("coverage_f", "log_width", "box_fraction", "touch_bound", "covered")}))
            continue
        fit = fit_two_stage(c, y, w)
        if fit is None:
            for pname in (*NAMES, "__all__"):
                out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep,
                                method=method, parameter=pname, valid=False, reason="fit_failed",
                                coverage_f=np.nan, log_width=np.nan, box_fraction=np.nan,
                                touch_bound=np.nan, covered=np.nan))
            continue
        h0 = np.maximum(0.5 * _covariance(c, y, w, fit["z"], fit["sse"])["se_z"], 0.01)
        profs = []
        for j in range(4):
            prof = _Profile(c, y, w, j, fit["z"], fit["sse"], n)
            for q in sorted(set([float(q) for q in np.linspace(L[j], H[j], 9)] + [float(fit["z"][j])])):
                prof.eval(q)
            profs.append(prof)
        ivs, thr = _profile_intervals(profs, fit["z"], n, h0, None)
        covered_any = True
        for j, name in enumerate(NAMES):
            iv = ivs[name]
            lw = _log_width(iv["low"], iv["high"])
            lo_b, hi_b = BOUNDS[name]
            span = abs(np.log(abs(hi_b) / abs(lo_b)))
            box_frac = lw / span if (lw is not None and span > 0) else np.nan
            inside = bool(iv["low"] <= truth[j] <= iv["high"])
            covered_any = covered_any and inside
            touch = bool(iv["low_at_bound"] or iv["high_at_bound"])
            out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep,
                            method=method, parameter=name, valid=True, reason="",
                            coverage_f=float(inside), log_width=lw, box_fraction=box_frac,
                            touch_bound=float(touch), covered=float(inside)))
        # one dataset-level record for joint coverage / any boundary touch
        for pname, val in (("__all__", 1.0),):
            rec = dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, method=method,
                       parameter=pname, valid=True, reason="", coverage_f=float(covered_any),
                       log_width=np.nan, box_fraction=np.nan,
                       touch_bound=float(any(ivs[k]["low_at_bound"] or ivs[k]["high_at_bound"] for k in NAMES)),
                       covered=float(covered_any))
            out.append(rec)
    return out


def run_width(out: Path, replicates: int, workers: int):
    tasks = []
    for s in range(len(TRUTHS)):
        for m in M_LIST:
            for g in REGIMES:
                for i in range(replicates):
                    tasks.append((s, m, g, i))
    t0 = time.time()
    rows = []
    if workers <= 1:
        for task in tasks:
            rows.extend(width_trial(task))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for k, res in enumerate(pool.map(width_trial, tasks, chunksize=2), 1):
                rows.extend(res)
                if k % 200 == 0:
                    print(f"width progress {k}/{len(tasks)} in {time.time()-t0:.0f}s", flush=True)
    d = pd.DataFrame(rows)
    out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out / "r07_width_trials.csv.gz", index=False, compression="gzip")
    per = []
    for (regime, m, method, parameter), grp in d.groupby(["regime", "m", "method", "parameter"], sort=True):
        val = grp[grp.valid]
        per.append(dict(regime=regime, m=int(m), method=method, parameter=parameter,
                        n_total=int(len(grp)), n_valid=int(len(val)),
                        valid_rate=float(len(val) / len(grp)),
                        coverage=float(val.covered.mean()) if len(val) else np.nan,
                        mean_log_width=float(val.log_width.mean()) if parameter != "__all__" and len(val) else np.nan,
                        median_log_width=float(val.log_width.median()) if parameter != "__all__" and len(val) else np.nan,
                        mean_box_fraction=float(val.box_fraction.mean()) if parameter != "__all__" and len(val) else np.nan,
                        touch_bound_rate=float(val.touch_bound.mean()) if len(val) else np.nan))
    pd.DataFrame(per).to_csv(out / "r07_width_per_parameter.csv", index=False)
    # method x m x regime summary (averaged over parameters for widths; joint coverage from __all__)
    summ = []
    for (regime, m, method), grp in d.groupby(["regime", "m", "method"], sort=True):
        val = grp[(grp.valid) & (grp.parameter != "__all__")]
        joint = grp[(grp.valid) & (grp.parameter == "__all__")]
        summ.append(dict(regime=regime, m=int(m), method=method,
                         n_total=int(len(grp[grp.parameter == "__all__"])),
                         n_valid=int(len(joint)),
                         coverage_f=float(val.covered.mean()) if len(val) else np.nan,
                         joint_coverage=float(joint.covered.mean()) if len(joint) else np.nan,
                         mean_log_width=float(val.log_width.mean()) if len(val) else np.nan,
                         mean_box_fraction=float(val.box_fraction.mean()) if len(val) else np.nan,
                         touch_bound_rate=float(val.touch_bound.mean()) if len(val) else np.nan,
                         any_bound_touch_rate=float(joint.touch_bound.mean()) if len(joint) else np.nan))
    pd.DataFrame(summ).to_csv(out / "r07_width_summary.csv", index=False)
    checkpoints = {}
    adaptive = d[(d.method == "adaptive-eb") & d.valid & (d.parameter != "__all__") & (d.regime != "lod")]
    for m in (5, 40):
        cell = adaptive[adaptive.m == m]
        checkpoints[str(m)] = dict(
            n=int(len(cell)),
            mean_log_width=round(float(cell.log_width.mean()), 2),
            mean_box_fraction=round(float(cell.box_fraction.mean()), 3),
            touch_bound_rate=round(float(cell.touch_bound.mean()), 3),
        )
    payload = dict(kind="ecolab.research.r07_width", schemaVersion="1.0.0", seed=SEED,
                   replicates=replicates, truths=TRUTHS.tolist(), mList=list(M_LIST),
                   regimes=list(REGIMES), methods=list(METHODS), checkpoints=checkpoints,
                   note=("Same simulate()/seed as r06_validation.py; first `replicates` replicates per cell. "
                         "Widths are actual profile-interval endpoints (production _Profile/_profile_intervals) "
                         "in log parameter scale; box_fraction = log-width / log-box-span; touch_bound means "
                         "low_at_bound or high_at_bound. `__all__` rows hold dataset-level joint coverage and "
                         "any-bound touch."),
                   elapsed_seconds=round(time.time() - t0, 1))
    (out / "r07_width.json").write_text(json.dumps(payload, indent=2))
    print("width done", len(d), "rows in", payload["elapsed_seconds"], "s", flush=True)


def _refit_check(scenario_idx, m, regime, rep, n_random=200, seed=20261240):
    rows, truth, z_true, meta = simulate(scenario_idx, m, regime, rep)
    groups = stage_one(rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    w, *_ = _adaptive_eb_full(groups, robust=True)
    fit = fit_two_stage(c, y, w)
    rng = np.random.default_rng(seed)
    starts = [(L + H) / 2] + [rng.uniform(L, H) for _ in range(n_random)]
    best = _fit_full(c, y, w, starts)
    F, ok = profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
    n = len(y)
    from scipy.stats import f as f_dist
    fcrit = float(f_dist.ppf(0.95, 1, n - 4))
    return dict(scenario=scenario_idx + 1, m=m, regime=regime, replicate=rep,
                truth=truth.tolist(), estimate=(np.exp(fit["z"]) * SIGN).tolist(),
                sse=float(fit["sse"]), random_best_sse=float(best[0]),
                relative_sse_improvement=float((fit["sse"] - best[0]) / max(fit["sse"], 1e-300)),
                F_at_truth=[float(x) for x in F], fcrit=fcrit,
                truth_covered=[bool(x <= fcrit) for x in F])


def _summarize_refits(uniq):
    improved = int(sum(ch["relative_sse_improvement"] > 1e-6 for ch in uniq))
    return dict(
        n_checked=len(uniq),
        max_relative_sse_improvement=float(max(ch["relative_sse_improvement"] for ch in uniq)),
        n_improved_gt_1e6=improved,
        all_truth_covered=bool(all(all(ch["truth_covered"]) for ch in uniq)),
        n_truth_covered_all=int(sum(all(ch["truth_covered"]) for ch in uniq)),
        **{"n_improved_gt_1e-6": improved},
    )


def run_mechanism(trials_path: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(trials_path, low_memory=False)
    d["estimate"] = pd.to_numeric(d["estimate"], errors="coerce")
    # R06's stored fcrit used F(1, m-4) instead of F(1, n_groups-4) with n_groups=21;
    # recompute the correct coverage indicator here (F(1, 17; 0.95) = 4.4513).
    from scipy.stats import f as f_dist
    d["covered_f"] = d["valid"] & (d["F"] <= float(f_dist.ppf(0.95, 1, len(X) - 4)))
    ae = d[(d.method == "adaptive-eb") & (d.regime != "lod")].copy()
    res = {}

    # --- psiMin ---
    pm = ae[ae.parameter == "psiMin"].copy()
    pm["rel"] = (pm.estimate - pm.truth) / pm.truth.abs()
    pm["at_lower"] = np.isclose(pm.estimate, _PSI_MIN_LOWER, atol=1e-6)
    res["psiMin"] = dict(
        by_truth_m=pm.pivot_table(index="truth", columns="m", values="rel",
                                  aggfunc=lambda x: float(np.sqrt(np.mean(x ** 2)))).round(6).to_dict(),
        boundary_lower_rate_by_truth=pm.groupby("truth").at_lower.mean().to_dict(),
        boundary_lower_rate_by_truth_m=pm.pivot_table(index="truth", columns="m", values="at_lower",
                                                      aggfunc="mean").round(6).to_dict(),
        rel_rmse_by_m=pm.groupby("m").rel.apply(lambda x: float(np.sqrt(np.mean(x ** 2)))).to_dict(),
        rel_rmse_by_m_excluding_shallow=pm[~pm.truth.isin([-0.4, -0.6])].groupby("m").rel.apply(
            lambda x: float(np.sqrt(np.mean(x ** 2)))).to_dict(),
        abs_error_median_by_m=pm.groupby("m").apply(
            lambda g: float(np.median(np.abs(g.estimate - g.truth))), include_groups=False).to_dict(),
        coverage_f_boundary=float(pm[pm.at_lower].covered_f.mean()) if pm.at_lower.any() else None,
        coverage_f_other=float(pm[~pm.at_lower].covered_f.mean()) if (~pm.at_lower).any() else None,
        n_boundary=int(pm.at_lower.sum()), n_total=int(len(pm)),
    )

    # --- kappa ---
    kk = ae[ae.parameter == "kappa"].copy()
    kk["rel"] = (kk.estimate - kk.truth) / kk.truth.abs()
    kd = kk[kk.regime == "design"]
    sc7 = kd[kd.truth == 0.5]
    res["kappa"] = dict(
        design_rel_rmse_by_m=kd.groupby("m").rel.apply(lambda x: float(np.sqrt(np.mean(x ** 2)))).to_dict(),
        design_rel_rmse_by_m_excluding_sc7=kd[kd.truth != 0.5].groupby("m").rel.apply(
            lambda x: float(np.sqrt(np.mean(x ** 2)))).to_dict(),
        design_sc7_rel_rmse_by_m=sc7.groupby("m").rel.apply(
            lambda x: float(np.sqrt(np.mean(x ** 2)))).to_dict(),
        design_sc7_median_abs_rel_by_m=sc7.groupby("m").rel.apply(
            lambda x: float(np.median(np.abs(x)))).to_dict(),
        design_m40_by_scenario=kd[kd.m == 40].groupby("truth").rel.apply(
            lambda x: float(np.sqrt(np.mean(x ** 2)))).to_dict(),
        design_sc7_m40_quantiles={str(q): float(np.quantile(sc7[sc7.m == 40].estimate, q))
                                  for q in (0, 0.05, 0.5, 0.95, 0.99, 1)},
        design_sc7_m40_high_est_n=int((sc7[sc7.m == 40].estimate > 3.0).sum()),
        design_sc7_m40_high_est_covered_f=float(sc7[(sc7.m == 40) & (sc7.estimate > 3.0)].covered_f.mean())
        if len(sc7[(sc7.m == 40) & (sc7.estimate > 3.0)]) else None,
    )
    design_case_rows, _, _, _ = simulate(_SCENARIO_INDEX, 40, "design", 28)
    design_case = analyze(design_case_rows, "adaptive-eb")
    if design_case.get("status") == "GRID_CONSISTENT":
        res["kappa"]["design_sc7_m40_profile_interval"] = design_case["profile_intervals"]["kappa"]
    else:
        res["kappa"]["design_sc7_m40_profile_interval"] = {"status": design_case.get("status")}

    # --- refit checks on representative datasets ---
    checks = []
    # kappa design m=40 scenario 7 (index 6), replicate 28 and 8
    for rep in (28, 8):
        checks.append(_refit_check(_SCENARIO_INDEX, 40, "design", rep))
    # psiMin boundary hits: find deterministic boundary cases from the trials
    pm12 = pm[(pm.regime == "design") & (pm.m == 12) & (pm.truth == -0.4) & (pm.at_lower)]
    for rep in sorted(pm12.replicate.unique())[:3]:
        checks.append(_refit_check(_SCENARIO_INDEX, 12, "design", int(rep)))
    # sample of boundary hits across regimes/m for truth -0.4
    sample = pm[(pm.truth == -0.4) & pm.at_lower].sort_values(["regime", "m", "replicate"]).head(12)
    for _, row in sample.iterrows():
        checks.append(_refit_check(_SCENARIO_INDEX, int(row.m), row.regime, int(row.replicate), n_random=100))
    # deduplicate by (m, regime, replicate)
    seen = set(); uniq = []
    for ch in checks:
        key = (ch["m"], ch["regime"], ch["replicate"])
        if key not in seen:
            seen.add(key); uniq.append(ch)
    res["refit_checks"] = uniq
    res["refit_summary"] = _summarize_refits(uniq)
    res["refit_seed"] = 20261240
    (out / "r07_mechanism.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res["refit_summary"], indent=2), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("width")
    w.add_argument("--replicates", type=int, default=5)
    w.add_argument("--workers", type=int, default=8)
    w.add_argument("--out", type=Path, required=True)
    m = sub.add_parser("mechanism")
    m.add_argument("--trials", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "width":
        run_width(a.out, a.replicates, a.workers)
    else:
        run_mechanism(a.trials, a.out)


if __name__ == "__main__":
    main()
