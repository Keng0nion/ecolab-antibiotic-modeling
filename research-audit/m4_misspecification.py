#!/usr/bin/env python3
"""M4 misspecification coverage study for the two-stage Regoes engine.

The existing coverage studies (``validation/research_replication/formal_coverage.py``
and ``r06_validation.py``) generate stage-one slopes from the same four-parameter
Regoes function that the engine fits.  This script keeps the same design and
engine but adds explicitly labelled misspecification scenarios, so marginal and
joint coverage and the boundary rate can be compared with an isomorphic baseline
on the same truths, concentrations, time grids and random seeds.

Design
------
* Concentrations: 21 groups, ``X = [0, geomspace(0.03, 30, 20)]`` mg/L.
* Truths: the three primary coverage truths S1-S3 from ``formal_coverage.py``.
* Time grid: ``m`` points on [0, 1] h, ``m in {5, 12}``.
* Stage one: ``log10 CFU = 2 + mu(c) t + eps * 0.08 * rel * scale(c) * sqrt(Sxx)``,
  ``eps ~ N(0, 1)`` iid, ``rel = tile([0.5, 1, 2], 7)``; the production
  ``stage_one`` recovers the slopes and variances.
* Scenarios:
    - ``isomorphic``: ``mu = Regoes(c; truth)``, ``scale = 1`` (baseline).
    - ``variance_trend_0.45``: ``mu = Regoes``, ``scale = exp(0.45 z(log c))``
      (the same variance trend as the production-aligned ``trend`` regime).
    - ``variance_trend_0.90``: ``mu = Regoes``, ``scale = exp(0.90 z(log c))``
      (stronger monotone variance growth with concentration).
    - ``shape_5pl_nu2``: five-parameter logistic with asymmetry ``nu = 2``,
      anchored to the same psiMax, psiMin, kappa and zMIC (psi(zMIC) = 0).
    - ``shape_5pl_nu0.5``: the same with ``nu = 0.5`` (opposite asymmetry).
    - ``shape_biphasic_mix``: mixture of two Regoes curves with zMIC/4 and
      4 zMIC, weights chosen so psi(zMIC) = 0.
* Engine: production ``stage_one``, ``weights`` / ``_adaptive_eb_full``,
  ``fit_two_stage``, ``profile_f_statistics``, ``_hksj_factor`` and
  ``_hc3_factors`` from ``validation.models.two_stage_regoes``.
* Methods: OLS, WLS, fixed, adaptive, adaptive-eb.
* Replicates: 200 per (scenario, truth, m) cell; root seed 20261228.
* Coverage: finite-sample profile F (``F_j <= F(1, 17; 0.95)``), robust mHK
  (``F_j <= max(1, hksj) * Fcrit``) and asymptotic LR
  (``N log(1 + F_j / DF) <= chi2(0.95, 1)``); marginal per parameter and pooled,
  and dataset-level joint coverage (all four parameters covered).
* Boundary rate: fraction of datasets whose point estimate is within 1e-5 of
  any log-space parameter bound; per-parameter lower/upper counts are also
  reported.  Invalid fits are counted separately and never silently dropped.

All scenarios, methods, parameters and truths are written to the summary files;
negative results (under-coverage, boundary hits, invalid fits) are reported as
measured.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "validation").exists():
    ROOT = ROOT / "repo"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.special import expit
from scipy.stats import chi2, f as f_dist, spearmanr

from validation.models.two_stage_regoes import (
    H,
    L,
    NAMES,
    SIGN,
    _adaptive_eb_full,
    _hc3_factors,
    _hksj_factor,
    fit_two_stage,
    predict,
    profile_f_statistics,
    stage_one,
    weights,
)
from validation.research_replication.independent_recompute import wilson_interval

SEED = 20261228
X = np.r_[0, np.geomspace(0.03, 30, 20)]
TRUTHS = np.array([
    [0.4, -1.2, 1.4, 1.0],
    [0.25, -0.6, 0.8, 1.5],
    [0.65, -2.0, 2.5, 0.7],
])
METHODS = ("OLS", "WLS", "fixed", "adaptive", "adaptive-eb")
SCENARIOS = (
    "isomorphic",
    "variance_trend_0.45",
    "variance_trend_0.90",
    "shape_5pl_nu2",
    "shape_5pl_nu0.5",
    "shape_biphasic_mix",
)
SCENARIO_DESCRIPTIONS = {
    "isomorphic": "Regoes mean; rel=[0.5,1,2] repeating; scale=1 (primary/production design).",
    "variance_trend_0.45": "Regoes mean; stage-one noise scale exp(0.45 z(log c)) (production trend).",
    "variance_trend_0.90": "Regoes mean; stage-one noise scale exp(0.90 z(log c)) (stronger trend).",
    "shape_5pl_nu2": "5-parameter logistic with asymmetry nu=2, anchored at psiMax, psiMin, kappa, zMIC.",
    "shape_5pl_nu0.5": "5-parameter logistic with asymmetry nu=0.5, anchored at psiMax, psiMin, kappa, zMIC.",
    "shape_biphasic_mix": "Mixture of two Regoes curves at zMIC/4 and 4*zMIC, weights set so psi(zMIC)=0.",
}
DF = len(X) - 4
FCRIT = float(f_dist.ppf(0.95, 1, DF))
LRCRIT = float(chi2.ppf(0.95, 1))
REL = np.tile([0.5, 1.0, 2.0], 7)
_ZLOG = np.log(np.maximum(X, 1e-12))
_ZPOS = (_ZLOG[1:] - _ZLOG[1:].mean()) / _ZLOG[1:].std()
_TREND_Z = np.r_[_ZPOS.min(), _ZPOS]


def regoes(c, theta):
    """Regoes concentration-response curve at natural-scale parameters."""
    return predict(c, np.log(np.abs(theta)))


def shape_5pl(c, theta, nu):
    """Five-parameter logistic anchored to the same psiMax, psiMin, kappa, zMIC."""
    psi_max, psi_min, kappa, zmic = theta
    a0 = -psi_min / psi_max
    a = (1.0 + 1.0 / a0) ** (1.0 / nu) - 1.0
    r = np.where(c > 0, (c / zmic) ** kappa, 0.0)
    return psi_min + (psi_max - psi_min) / (1.0 + a * r) ** nu


def shape_biphasic_mix(c, theta, r1=0.25, r2=4.0):
    """Two-subpopulation Regoes mixture with transitions at zMIC*r1 and zMIC*r2."""
    psi_max, psi_min, kappa, zmic = theta
    a0 = -psi_min / psi_max

    def component(cc, z):
        r = np.where(cc > 0, (cc / z) ** kappa, 0.0)
        return psi_min + (psi_max - psi_min) / (1.0 + r / a0)

    z1, z2 = zmic * r1, zmic * r2
    v1 = component(np.array([zmic]), z1)[0]
    v2 = component(np.array([zmic]), z2)[0]
    w = (0.0 - v2) / (v1 - v2)
    return w * component(c, z1) + (1.0 - w) * component(c, z2)


def scenario_mean(scenario, theta):
    if scenario in ("isomorphic", "variance_trend_0.45", "variance_trend_0.90"):
        return regoes(X, theta)
    if scenario == "shape_5pl_nu2":
        return shape_5pl(X, theta, 2.0)
    if scenario == "shape_5pl_nu0.5":
        return shape_5pl(X, theta, 0.5)
    if scenario == "shape_biphasic_mix":
        return shape_biphasic_mix(X, theta)
    raise ValueError(f"unknown scenario: {scenario}")


def scenario_scale(scenario):
    if scenario == "variance_trend_0.45":
        return np.exp(0.45 * _TREND_Z)
    if scenario == "variance_trend_0.90":
        return np.exp(0.90 * _TREND_Z)
    return np.ones(len(X))


def simulate(scenario, truth_index, m, rep):
    """Return (rows, truth, z_true) for one synthetic data set."""
    truth = TRUTHS[truth_index]
    z_true = np.log(np.abs(truth))
    t = np.linspace(0.0, 1.0, m)
    tc = t - t.mean()
    sxx = tc @ tc
    rng = np.random.default_rng(
        np.random.SeedSequence([SEED, SCENARIOS.index(scenario), truth_index, m, rep])
    )
    mu = scenario_mean(scenario, truth)
    scale = scenario_scale(scenario)
    raw = 2.0 + mu[:, None] * t + rng.normal(size=(len(X), m)) * (
        0.08 * REL * scale * np.sqrt(sxx)
    )[:, None]
    rows = [
        {
            "group": str(g),
            "concentration_mg_l": float(X[g]),
            "time_h": float(t[k]),
            "log10_cfu_ml": float(raw[g, k]),
            "censoring": "none",
        }
        for g in range(len(X))
        for k in range(m)
    ]
    return rows, truth, z_true


def _invalid_rows(scenario, truth_index, m, rep, method, truth, reason):
    return [
        dict(
            scenario=scenario,
            truth_index=truth_index,
            m=m,
            replicate=rep,
            method=method,
            parameter=NAMES[j],
            truth=float(truth[j]),
            estimate=np.nan,
            valid=False,
            F=np.inf,
            hksj=np.inf,
            boundary=True,
            bound_side="invalid",
            reason=reason,
        )
        for j in range(4)
    ]


def trial(task):
    scenario, truth_index, m, rep = task
    rows, truth, z_true = simulate(scenario, truth_index, m, rep)
    groups = stage_one(rows)
    c = np.array([g["concentration"] for g in groups])
    y = np.array([g["slope"] for g in groups])
    out = []
    for method in METHODS:
        try:
            if method == "adaptive-eb":
                w, _, _, _, _ = _adaptive_eb_full(groups, robust=True)
            else:
                w, _ = weights(groups, method)
        except ValueError as exc:
            out.extend(_invalid_rows(scenario, truth_index, m, rep, method, truth, str(exc)[:120]))
            continue
        fit = fit_two_stage(c, y, w)
        if fit is None:
            out.extend(_invalid_rows(scenario, truth_index, m, rep, method, truth, "fit_failed"))
            continue
        z = fit["z"]
        F, ok = profile_f_statistics(c, y, w, z, fit["sse"], z_true)
        hk = _hksj_factor(c, y, w, z, fit["sse"])
        _hc3_factors(c, y, w, z, fit["sse"])
        est = np.exp(z) * SIGN
        boundary = bool(np.any(np.minimum(z - L, H - z) < 1e-5))
        for j in range(4):
            if z[j] - L[j] < 1e-5:
                side = "lower"
            elif H[j] - z[j] < 1e-5:
                side = "upper"
            else:
                side = ""
            out.append(
                dict(
                    scenario=scenario,
                    truth_index=truth_index,
                    m=m,
                    replicate=rep,
                    method=method,
                    parameter=NAMES[j],
                    truth=float(truth[j]),
                    estimate=float(est[j]),
                    valid=bool(fit["success"] and ok[j]),
                    F=float(F[j]),
                    hksj=float(hk) if np.isfinite(hk) else 1e9,
                    boundary=boundary,
                    bound_side=side,
                    reason="",
                )
            )
    return out


def cell_path(out: Path, scenario: str, truth_index: int, m: int) -> Path:
    return out / "m4_cells" / f"m4_{scenario}_s{truth_index + 1}_m{m}.csv"


def run_pending(out: Path, scenarios, truths, m_list, replicates: int, workers: int):
    tasks = []
    for scenario in scenarios:
        for truth_index in truths:
            for m in m_list:
                path = cell_path(out, scenario, truth_index, m)
                if path.exists():
                    continue
                tasks.extend((scenario, truth_index, m, rep) for rep in range(replicates))
    if not tasks:
        print("no pending tasks", flush=True)
        return
    t0 = time.time()
    buffers: dict[tuple[str, int, int], list[dict]] = {}
    counts: dict[tuple[str, int, int], int] = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for k, (task, rows) in enumerate(zip(tasks, pool.map(trial, tasks, chunksize=4)), 1):
            key = task[:3]
            buffers.setdefault(key, []).extend(rows)
            counts[key] = counts.get(key, 0) + 1
            if counts[key] >= replicates:
                path = cell_path(out, key[0], key[1], key[2])
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                pd.DataFrame(buffers.pop(key)).to_csv(tmp, index=False)
                tmp.replace(path)
                del counts[key]
            if k % 120 == 0:
                print(f"progress {k}/{len(tasks)} in {time.time() - t0:.0f}s", flush=True)
    for (scenario, truth_index, m), cell_rows in list(buffers.items()):
        path = cell_path(out, scenario, truth_index, m)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        pd.DataFrame(cell_rows).to_csv(tmp, index=False)
        tmp.replace(path)
    print(f"compute done: {len(tasks)} tasks in {time.time() - t0:.0f}s", flush=True)


def _best_regoes(y):
    starts = [np.log(np.abs(t)) for t in TRUTHS] + [(L + H) / 2.0]

    def residual(z):
        return predict(X, z) - y

    best = None
    for z0 in starts:
        r = least_squares(residual, np.clip(z0, L, H), bounds=(L, H), max_nfev=2000)
        if best is None or float(r.fun @ r.fun) < float(best.fun @ best.fun):
            best = r
    params = np.exp(best.x) * SIGN
    resid = best.fun
    return params, float(np.sqrt(np.mean(resid ** 2))), float(np.max(np.abs(resid)))


def scenario_deviations(scenarios=None):
    rows = []
    for scenario in (SCENARIOS if scenarios is None else scenarios):
        for truth_index, theta in enumerate(TRUTHS):
            mu_true = scenario_mean(scenario, theta)
            mu_regoes = regoes(X, theta)
            delta = mu_true - mu_regoes
            fit_params, fit_rmse, fit_max = _best_regoes(mu_true)
            scale = scenario_scale(scenario)
            slope_sd = 0.08 * REL * scale
            if np.allclose(scale, scale[0]):
                rho = 0.0
            else:
                rho = float(spearmanr(np.log(X[1:]), scale[1:]).statistic)
            rows.append(
                dict(
                    scenario=scenario,
                    truth_index=truth_index,
                    truth=[float(v) for v in theta],
                    raw_max_abs=float(np.max(np.abs(delta))),
                    raw_rmse=float(np.sqrt(np.mean(delta ** 2))),
                    raw_max_rel_psimax=float(np.max(np.abs(delta)) / theta[0]),
                    fit_rmse=fit_rmse,
                    fit_max_abs=fit_max,
                    fit_psiMax=float(fit_params[0]),
                    fit_psiMin=float(fit_params[1]),
                    fit_kappa=float(fit_params[2]),
                    fit_zMIC=float(fit_params[3]),
                    rel_bias_psiMax=float((fit_params[0] - theta[0]) / abs(theta[0])),
                    rel_bias_psiMin=float((fit_params[1] - theta[1]) / abs(theta[1])),
                    rel_bias_kappa=float((fit_params[2] - theta[2]) / abs(theta[2])),
                    rel_bias_zMIC=float((fit_params[3] - theta[3]) / abs(theta[3])),
                    noise_scale_min=float(scale.min()),
                    noise_scale_max=float(scale.max()),
                    noise_scale_ratio=float(scale.max() / scale.min()),
                    noise_variance_ratio=float((scale.max() / scale.min()) ** 2),
                    noise_log_conc_spearman=rho,
                    slope_sd_min=float(slope_sd.min()),
                    slope_sd_max=float(slope_sd.max()),
                )
            )
    return rows


def _wilson(covered: int, assessed: int):
    low, high, _, _ = wilson_interval(int(covered), int(assessed))
    return float(low), float(high)


def _mcse(p: float, n: int) -> float:
    if n <= 0 or not np.isfinite(p):
        return float("nan")
    return float(np.sqrt(max(p * (1.0 - p), 0.0) / n))


def merge(out: Path, scenarios, truths, m_list, replicates: int):
    frames = []
    for scenario in scenarios:
        for truth_index in truths:
            for m in m_list:
                path = cell_path(out, scenario, truth_index, m)
                if not path.exists():
                    raise SystemExit(f"missing cell {path}; run the remaining cells first")
                cell = pd.read_csv(path)
                expected = replicates * len(METHODS) * 4
                if len(cell) != expected or cell.replicate.nunique() != replicates:
                    raise SystemExit(
                        f"incomplete cell {path}: {len(cell)} rows, {cell.replicate.nunique()} replicates; "
                        f"expected {expected} rows and {replicates} replicates"
                    )
                frames.append(cell)
    d = pd.concat(frames, ignore_index=True)
    d["covered_f"] = d.valid & (d.F <= FCRIT)
    d["covered_hksj"] = d.valid & (d.F <= np.maximum(1.0, d.hksj) * FCRIT)
    d["covered_lr"] = d.valid & (len(X) * np.log1p(np.maximum(d.F, 0.0) / DF) <= LRCRIT)
    d.to_csv(out / "m4_trials.csv.gz", index=False, compression="gzip")

    keys = ["scenario", "truth_index", "m", "replicate", "method"]
    joint = d.groupby(keys, sort=False).agg(
        joint_f=("covered_f", "min"),
        joint_hksj=("covered_hksj", "min"),
        joint_lr=("covered_lr", "min"),
        valid_all=("valid", "all"),
        boundary=("boundary", "first"),
        invalid=("bound_side", lambda s: bool((s == "invalid").any())),
    ).reset_index()
    joint.to_csv(out / "m4_joint.csv.gz", index=False, compression="gzip")

    summary_rows = []
    per_param_rows = []
    by_truth_rows = []
    for scenario in scenarios:
        for m in m_list:
            for method in METHODS:
                g = d[(d.scenario == scenario) & (d.m == m) & (d.method == method)]
                jg = joint[(joint.scenario == scenario) & (joint.m == m) & (joint.method == method)]
                val = g[g.valid]
                n_records = len(g)
                n_valid = len(val)
                c_f = int(val.covered_f.sum())
                c_hk = int(val.covered_hksj.sum())
                c_lr = int(val.covered_lr.sum())
                p_f = c_f / n_valid if n_valid else float("nan")
                lo, hi = _wilson(c_f, n_valid)
                jc_f = int(jg.joint_f.sum())
                jc_hk = int(jg.joint_hksj.sum())
                jc_lr = int(jg.joint_lr.sum())
                jp_f = jc_f / len(jg) if len(jg) else float("nan")
                jlo, jhi = _wilson(jc_f, len(jg))
                valid_ds = jg[jg.valid_all]
                jp_f_valid = float(valid_ds.joint_f.mean()) if len(valid_ds) else float("nan")
                summary_rows.append(
                    dict(
                        scenario=scenario,
                        m=int(m),
                        method=method,
                        datasets=int(len(jg)),
                        parameter_records=int(n_records),
                        valid_records=int(n_valid),
                        valid_rate=float(n_valid / n_records) if n_records else float("nan"),
                        valid_datasets=int(len(valid_ds)),
                        valid_dataset_rate=float(len(valid_ds) / len(jg)) if len(jg) else float("nan"),
                        marginal_f_covered=c_f,
                        marginal_f_assessed=n_valid,
                        marginal_f_coverage=p_f,
                        marginal_f_wilson_low=lo,
                        marginal_f_wilson_high=hi,
                        marginal_f_mcse=_mcse(p_f, n_valid),
                        marginal_hksj_coverage=float(c_hk / n_valid) if n_valid else float("nan"),
                        marginal_lr_coverage=float(c_lr / n_valid) if n_valid else float("nan"),
                        joint_f_covered=jc_f,
                        joint_f_assessed=int(len(jg)),
                        joint_f_coverage=jp_f,
                        joint_f_wilson_low=jlo,
                        joint_f_wilson_high=jhi,
                        joint_f_mcse=_mcse(jp_f, len(jg)),
                        joint_f_coverage_valid=jp_f_valid,
                        joint_hksj_coverage=float(jc_hk / len(jg)) if len(jg) else float("nan"),
                        joint_lr_coverage=float(jc_lr / len(jg)) if len(jg) else float("nan"),
                        boundary_rate=float(jg.boundary.mean()) if len(jg) else float("nan"),
                        boundary_rate_valid=float(valid_ds.boundary.mean()) if len(valid_ds) else float("nan"),
                        bias=float(np.mean(val.estimate - val.truth)) if n_valid else float("nan"),
                        rmse=float(np.sqrt(np.mean((val.estimate - val.truth) ** 2))) if n_valid else float("nan"),
                        median_f=float(np.median(val.F)) if n_valid else float("nan"),
                        mean_hksj=float(np.mean(val.hksj)) if n_valid else float("nan"),
                    )
                )
                for parameter in NAMES:
                    gp = g[g.parameter == parameter]
                    vp = gp[gp.valid]
                    n_vp = len(vp)
                    c_p = int(vp.covered_f.sum())
                    p_p = c_p / n_vp if n_vp else float("nan")
                    plo, phi = _wilson(c_p, n_vp)
                    est = vp.estimate.to_numpy(float)
                    truth = vp.truth.to_numpy(float)
                    per_param_rows.append(
                        dict(
                            scenario=scenario,
                            m=int(m),
                            method=method,
                            parameter=parameter,
                            assessed=int(n_vp),
                            covered_f=c_p,
                            coverage_f=p_p,
                            wilson_low=plo,
                            wilson_high=phi,
                            mcse=_mcse(p_p, n_vp),
                            coverage_hksj=float(vp.covered_hksj.mean()) if n_vp else float("nan"),
                            coverage_lr=float(vp.covered_lr.mean()) if n_vp else float("nan"),
                            bias=float(np.mean(est - truth)) if n_vp else float("nan"),
                            rmse=float(np.sqrt(np.mean((est - truth) ** 2))) if n_vp else float("nan"),
                            rel_rmse=float(np.sqrt(np.mean(((est - truth) / np.abs(truth)) ** 2))) if n_vp else float("nan"),
                            boundary_rate=float((gp.bound_side.isin(["lower", "upper"])).mean()) if len(gp) else float("nan"),
                            boundary_lower=int((gp.bound_side == "lower").sum()),
                            boundary_upper=int((gp.bound_side == "upper").sum()),
                            boundary_invalid=int((gp.bound_side == "invalid").sum()),
                            median_f=float(np.median(vp.F)) if n_vp else float("nan"),
                        )
                    )
                for truth_index in truths:
                    gt = g[g.truth_index == truth_index]
                    jt = jg[jg.truth_index == truth_index]
                    vt = gt[gt.valid]
                    by_truth_rows.append(
                        dict(
                            scenario=scenario,
                            truth_index=int(truth_index),
                            truth=[float(v) for v in TRUTHS[truth_index]],
                            m=int(m),
                            method=method,
                            datasets=int(len(jt)),
                            valid_datasets=int(jt.valid_all.sum()),
                            marginal_f_coverage=float(vt.covered_f.mean()) if len(vt) else float("nan"),
                            joint_f_coverage=float(jt.joint_f.mean()) if len(jt) else float("nan"),
                            boundary_rate=float(jt.boundary.mean()) if len(jt) else float("nan"),
                            rmse=float(np.sqrt(np.mean((vt.estimate - vt.truth) ** 2))) if len(vt) else float("nan"),
                        )
                    )

    summary = pd.DataFrame(summary_rows)
    per_param = pd.DataFrame(per_param_rows)
    by_truth = pd.DataFrame(by_truth_rows)
    deviations = pd.DataFrame(scenario_deviations(scenarios))
    summary.to_csv(out / "m4_summary.csv", index=False)
    per_param.to_csv(out / "m4_per_parameter.csv", index=False)
    by_truth.to_csv(out / "m4_by_truth.csv", index=False)
    deviations.to_csv(out / "m4_scenario_deviations.csv", index=False)

    payload = dict(
        kind="ecolab.research.m4_misspecification",
        schemaVersion="1.0.0",
        seed=SEED,
        replicates=replicates,
        mList=[int(m) for m in m_list],
        scenarios=list(scenarios),
        scenarioDescriptions={s: SCENARIO_DESCRIPTIONS[s] for s in scenarios},
        methods=list(METHODS),
        truths=TRUTHS.tolist(),
        concentrations=[float(v) for v in X],
        design=dict(
            groups=len(X),
            df=DF,
            fCrit=FCRIT,
            lrCrit=LRCRIT,
            noise="0.08 * rel * scale * sqrt(Sxx) on log10 CFU; rel = tile([0.5, 1, 2], 7)",
            varianceTrendZ="standardized log concentration over the 20 positive groups; zero group gets the minimum z",
            fThreshold="F_j <= F(1, 17; 0.95)",
            mhkThreshold="F_j <= max(1, hksj) * F(1, 17; 0.95)",
            lrThreshold="N log(1 + F_j / 17) <= chi2(0.95, 1)",
            boundary="any log-space parameter estimate within 1e-5 of its bound",
            joint="all four parameters covered in the same dataset",
        ),
        deviations=deviations.to_dict(orient="records"),
        summary=summary.to_dict(orient="records"),
        perParameter=per_param.to_dict(orient="records"),
        byTruth=by_truth.to_dict(orient="records"),
        notes=[
            "All scenarios, methods, parameters and truths are reported; no cell is dropped.",
            "Invalid fits (weight refusal or failed optimisation) are counted in N and reported separately; coverage is C/V over valid records.",
            "Boundary rate follows r06_validation: invalid fits carry boundary=True; boundary_rate_valid restricts to valid datasets.",
            "The isomorphic baseline uses the primary coverage design (rel=[0.5,1,2] repeating) and the production engine.",
            "The variance_trend_0.45 scenario matches the production-aligned trend regime (TREND_SD=0.45).",
        ],
    )
    (out / "m4_summary.json").write_text(json.dumps(payload, indent=2))
    print(summary[["scenario", "m", "method", "marginal_f_coverage", "joint_f_coverage",
                   "boundary_rate", "valid_rate", "rmse"]].round(3).to_string(index=False), flush=True)
    print("wrote", out / "m4_summary.json", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--replicates", type=int, default=200)
    ap.add_argument("--m", default="5,12")
    ap.add_argument("--scenarios", default=",".join(SCENARIOS))
    ap.add_argument("--truths", default="0,1,2")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--merge-only", action="store_true")
    args = ap.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    m_list = [int(v) for v in args.m.split(",") if v.strip()]
    scenarios = [v.strip() for v in args.scenarios.split(",") if v.strip()]
    truths = [int(v) for v in args.truths.split(",") if v.strip()]
    for scenario in scenarios:
        if scenario not in SCENARIOS:
            raise SystemExit(f"unknown scenario {scenario}; choose from {SCENARIOS}")
    if not args.merge_only:
        run_pending(out, scenarios, truths, m_list, args.replicates, args.workers)
    all_exist = all(
        cell_path(out, scenario, truth_index, m).exists()
        for scenario in scenarios
        for truth_index in truths
        for m in m_list
    )
    if all_exist:
        merge(out, scenarios, truths, m_list, args.replicates)
    else:
        print("not all cells present yet; merged outputs not written", flush=True)


if __name__ == "__main__":
    main()
