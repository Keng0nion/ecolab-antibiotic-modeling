"""Pre-registered confirmation and exploratory simulation for the two-stage paper.

Confirmation grid (1000 replicates/cell): three primary truths x m in {5,12} x six
regimes (design, hetero, tau, contam, lod_naive, lod_tobit) x five methods.
Exploratory grid (200 replicates/cell): misspecification regimes (biphasic, regrowth,
heavy_t) at m=12.  Every dataset is reduced by the production stage_one / weights /
fit_two_stage / profile_f_statistics.  No fitting code is re-implemented.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np
import pandas as pd
from scipy.stats import f as f_dist

from validation.models.two_stage_regoes import (
    L, H, NAMES, SIGN, _adaptive_eb_full, _hc3_factors, _hksj_factor,
    fit_two_stage, predict, profile_f_statistics, stage_one, weights,
)
from validation.research_replication.r06_validation import REGIMES, TRUTHS, X, simulate

ROOT_SEED = 20261221
METHODS = ("OLS", "WLS", "fixed", "adaptive", "adaptive-eb")
CONF_TRUTHS = (0, 1, 2)
CONF_M = (5, 12)
CONF_REGIMES = ("design", "hetero", "tau", "contam", "lod_naive", "lod_tobit")
EXPL_TRUTHS = (0, 6)
EXPL_M = (12,)
EXPL_REGIMES = ("design", "hetero", "biphasic", "regrowth", "heavy_t")


def _simulate_custom(scenario, m, regime, rep, n_reps):
    """Confirmation / exploratory simulator with deterministic SeedSequence children."""
    if regime in REGIMES or regime in ("lod_naive", "lod_tobit"):
        base = "lod" if regime.startswith("lod") else regime
        # r06 simulate has its own seed; wrap by offsetting the replicate index so that
        # this project's root seed and replicate numbering are explicit.
        idx = rep + 100000
        rows, truth, z_true, meta = simulate(scenario, m, base, idx)
        if regime == "lod_tobit":
            for r in rows:
                if float(r["log10_cfu_ml"]) <= 2.0 + 1e-12:
                    r["censoring"] = "left"
        return rows, truth, z_true, meta
    rng = np.random.default_rng(np.random.SeedSequence([ROOT_SEED, scenario, m, EXPL_REGIMES.index(regime), rep]))
    truth = TRUTHS[scenario]
    z_true = np.log(np.abs(truth))
    t = np.linspace(0, 1, m)
    tc = t - t.mean(); sxx = tc @ tc
    rel = np.tile([.5, 1., 2.], 7)
    scale = np.ones(len(X)) if regime != "hetero" else np.exp(rng.normal(0, 0.35, len(X)))
    mu = predict(X, z_true)
    noise_sd = 0.08 * rel * scale * np.sqrt(sxx)
    if regime == "heavy_t":
        eps = rng.standard_t(3, size=(len(X), m)) / np.sqrt(3.0)
    else:
        eps = rng.normal(size=(len(X), m))
    raw = 2.0 + mu[:, None] * t + eps * noise_sd[:, None]
    if regime == "biphasic":
        tail = np.clip(t - 0.45, 0, None)
        raw = raw - 0.8 * tail[None, :]
    if regime == "regrowth":
        tail = np.clip(t - 0.45, 0, None)
        hi = (X > 0.5).astype(float)
        raw = raw + 1.5 * hi[:, None] * tail[None, :]
    rows = []
    for g in range(len(X)):
        for k in range(m):
            rows.append({"group": str(g), "concentration_mg_l": float(X[g]), "time_h": float(t[k]),
                         "log10_cfu_ml": float(raw[g, k]), "censoring": "none"})
    return rows, truth, z_true, {}


def trial(task):
    scenario, m, regime, rep, n_reps, width_reps = task
    rows, truth, z_true, meta = _simulate_custom(scenario, m, regime, rep, n_reps)
    censoring = "tobit" if regime == "lod_tobit" else "ols"
    dropped = 0
    try:
        if censoring == "tobit":
            groups = stage_one(rows, censoring="tobit", on_unbounded="drop")
            dropped = len(X) - len(groups)
        else:
            groups = stage_one(rows)
    except ValueError as exc:
        return [dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, method=meth,
                     parameter=NAMES[j], truth=float(truth[j]), estimate=np.nan, valid=False,
                     reason=str(exc)[:120], boundary=np.nan, F=np.nan, hksj=np.nan,
                     log_width=np.nan, touch_bound=np.nan, dropped_groups=dropped)
                for meth in METHODS for j in range(4)]
    c = np.array([g["concentration"] for g in groups]); y = np.array([g["slope"] for g in groups])
    n = len(y); df = n - 4
    fcrit = float(f_dist.ppf(0.95, 1, df)) if df > 0 else np.nan
    out = []
    for method in METHODS:
        try:
            if method == "adaptive-eb":
                w, lam, d0, s0, extras = _adaptive_eb_full(groups, robust=True)
            else:
                w, lam = weights(groups, method)
        except ValueError as exc:
            for j in range(4):
                out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, method=method,
                                parameter=NAMES[j], truth=float(truth[j]), estimate=np.nan, valid=False,
                                reason=str(exc)[:120], boundary=np.nan, F=np.nan, hksj=np.nan,
                                log_width=np.nan, touch_bound=np.nan, dropped_groups=dropped))
            continue
        fit = fit_two_stage(c, y, w)
        if fit is None:
            for j in range(4):
                out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, method=method,
                                parameter=NAMES[j], truth=float(truth[j]), estimate=np.nan, valid=False,
                                reason="fit_failed", boundary=np.nan, F=np.nan, hksj=np.nan,
                                log_width=np.nan, touch_bound=np.nan, dropped_groups=dropped))
            continue
        z_best, sse = fit["z"], fit["sse"]
        F, ok = profile_f_statistics(c, y, w, z_best, sse, z_true)
        hk = _hksj_factor(c, y, w, z_best, sse)
        est = np.exp(z_best) * SIGN
        boundary = bool(np.any(np.minimum(z_best - L, H - z_best) < 1e-5))
        # width on a deterministic subset only (cost control; recorded as width_subsample)
        lw = [np.nan] * 4; tb = [np.nan] * 4
        if rep < width_reps and fit.get("success"):
            try:
                from validation.models.two_stage_regoes import _covariance, _Profile, _profile_intervals
                h0 = np.maximum(0.5 * _covariance(c, y, w, z_best, sse)["se_z"], 0.01)
                profs = []
                for j in range(4):
                    pr = _Profile(c, y, w, j, z_best, sse, n)
                    for q in sorted(set([float(q) for q in np.linspace(L[j], H[j], 9)] + [float(z_best[j])])):
                        pr.eval(q)
                    profs.append(pr)
                ivs, _ = _profile_intervals(profs, z_best, n, h0, None)
                for j, name in enumerate(NAMES):
                    iv = ivs[name]
                    a, b = abs(float(iv["low"])), abs(float(iv["high"]))
                    lo, hi = min(a, b), max(a, b)
                    lw[j] = float(np.log(hi / lo)) if lo > 0 and hi > 0 else np.nan
                    tb[j] = float(bool(iv["low_at_bound"] or iv["high_at_bound"]))
            except Exception:
                pass
        for j in range(4):
            out.append(dict(scenario=scenario + 1, m=m, regime=regime, replicate=rep, method=method,
                            parameter=NAMES[j], truth=float(truth[j]), estimate=float(est[j]),
                            valid=bool(ok[j] and fit["success"]), reason="", boundary=boundary,
                            F=float(F[j]), hksj=float(hk) if np.isfinite(hk) else 1e9,
                            log_width=float(lw[j]), touch_bound=float(tb[j]), dropped_groups=dropped))
    return out


def cell_path(out: Path, s: int, m: int, g: str, kind: str):
    return out / "cells" / f"{kind}_s{s}_m{m}_{g}.csv"


def _existing_reps(p: Path):
    if not p.exists():
        return set()
    try:
        d = pd.read_csv(p, usecols=["replicate"])
        return set(int(x) for x in d["replicate"].unique())
    except Exception:
        return set()


def _append(out: Path, kind: str, s: int, m: int, g: str, rows):
    if not rows:
        return
    p = cell_path(out, s, m, g, kind); p.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    header = not p.exists()
    df.to_csv(p, mode="a", header=header, index=False)


def run(out: Path, kind: str, truths, m_list, regimes, replicates, workers: int, width_reps: int):
    out.mkdir(parents=True, exist_ok=True)
    tasks = []
    for s in truths:
        for m in m_list:
            for g in regimes:
                p = cell_path(out, s, m, g, kind)
                done = _existing_reps(p)
                tasks.extend((s, m, g, i, replicates, width_reps) for i in range(replicates) if i not in done)
    if not tasks:
        print("no pending tasks", flush=True); return
    t0 = time.time(); bufs = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for k, (task, rows) in enumerate(zip(tasks, pool.map(trial, tasks, chunksize=4)), 1):
            key = task[:3]; bufs.setdefault(key, []).extend(rows)
            if k % 200 == 0:
                for (s, m, g), rr in list(bufs.items()):
                    _append(out, kind, s, m, g, rr)
                bufs.clear()
                print(f"progress {k}/{len(tasks)} in {time.time()-t0:.0f}s", flush=True)
    for (s, m, g), rr in list(bufs.items()):
        _append(out, kind, s, m, g, rr)
    print(f"done {len(tasks)} tasks in {time.time()-t0:.0f}s", flush=True)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=("confirmation", "pilot", "exploratory"), required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--replicates", type=int, default=None)
    p.add_argument("--width-reps", type=int, default=25)
    a = p.parse_args()
    out = Path(a.out)
    if a.mode == "confirmation":
        run(out, "conf", CONF_TRUTHS, CONF_M, CONF_REGIMES, a.replicates or 1000, a.workers, a.width_reps)
    elif a.mode == "pilot":
        run(out, "pilot", CONF_TRUTHS, CONF_M, CONF_REGIMES, a.replicates or 50, a.workers, a.width_reps)
    else:
        run(out, "expl", EXPL_TRUTHS, EXPL_M, EXPL_REGIMES, a.replicates or 200, a.workers, a.width_reps)


if __name__ == "__main__":
    main()
