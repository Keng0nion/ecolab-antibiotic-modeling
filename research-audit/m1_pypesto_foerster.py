#!/usr/bin/env python3
"""M1 external-tool comparison: pyPESTO 0.8.0 on Foerster stage-two slopes.

Same input, same parameterisation, same bounds and same objective as the EcoLab
engine stage-two fit:

    z = (ln psiMax, ln |psiMin|, ln kappa, ln zMIC)
    psi(c) = exp(z0) * (1 - q) - exp(z1) * q,
    q = sigmoid(exp(z2) * (log c - z3) - (z1 - z0))
    bounds: psiMax [0.001, 5], |psiMin| [0.001, 20],
            kappa [0.1, 8], zMIC [0.0001, 100]
    objective: Gaussian profile NLL = n/2 * ln(SSE(z)/n),
    SSE = sum_i w_i^2 (y_i - psi(c_i; z))^2, w = 1 (OLS) or 1/se (WLS).

pyPESTO's ScipyOptimizer (L-BFGS-B) performs the optimisation and
pypesto.profile.parameter_profile computes the profile likelihood.  The profile
threshold is set to the EcoLab finite-sample F(1, n-4) mapped delta-NLL so the
intervals are comparable; the asymptotic chi-square threshold interval is also
reported from the same profile points.

The objective, model and bounds are shared with EcoLab by construction; this is
an implementation/optimizer cross-check (numerical benchmark), not an
independent validation of the model.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.special import expit
from scipy.stats import chi2 as chi2_dist
from scipy.stats import f as f_dist

import pypesto
from pypesto import Objective, Problem
from pypesto.optimize import ScipyOptimizer, minimize
from pypesto.profile import ProfileOptions, parameter_profile
from pypesto.startpoint import UniformStartpoints

SIGN = np.array([1.0, -1.0, 1.0, 1.0])
L = np.log([0.001, 0.001, 0.1, 0.0001])
H = np.log([5.0, 20.0, 8.0, 100.0])
NAMES = ["psiMax", "psiMin", "kappa", "zMIC"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def regoes(c, z):
    a = np.exp(z[0]); b = -np.exp(z[1]); k = np.exp(z[2]); m = np.exp(z[3])
    u = k * np.log(c / m) - (z[1] - z[0])
    q = expit(u)
    return a * (1.0 - q) + b * q


def regoes_jac(c, z):
    a = np.exp(z[0]); b = -np.exp(z[1]); k = np.exp(z[2]); m = np.exp(z[3])
    logc = np.log(c / m)
    u = k * logc - (z[1] - z[0])
    q = expit(u)
    dq = q * (1.0 - q)
    J = np.empty((len(c), 4))
    J[:, 0] = a * (1.0 - q) + (b - a) * dq
    J[:, 1] = b * q + (a - b) * dq
    J[:, 2] = (b - a) * dq * (k * logc)
    J[:, 3] = (b - a) * dq * (-k)
    return J


def read_stage1_csv(path: Path):
    rows = list(csv.DictReader(path.open(newline="")))
    by_file = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)
    return by_file


def fit_one(c, y, w, seed, n_starts):
    n = len(y)

    def sse(z):
        r = w * (regoes(c, z) - y)
        return float(np.sum(r * r))

    def fun(z):
        s = sse(z)
        return 0.5 * n * math.log(max(s, 1e-300) / n)

    def grad(z):
        r = w * (regoes(c, z) - y)
        s = float(np.sum(r * r))
        J = w[:, None] * regoes_jac(c, z)
        return (n / s) * (J.T @ r)

    objective = Objective(fun=fun, grad=grad)
    problem = Problem(objective, lb=L, ub=H, x_names=NAMES,
                      startpoint_method=UniformStartpoints())
    np.random.seed(seed)
    optimizer = ScipyOptimizer(method="L-BFGS-B",
                               options={"ftol": 1e-12, "gtol": 1e-10, "maxiter": 2000})
    result = minimize(problem, optimizer=optimizer, n_starts=n_starts)
    best = result.optimize_result.list[0]
    z_best = np.asarray(best.x, float)
    fval_best = float(best.fval)
    theta = np.exp(z_best) * SIGN
    threshold_f = 0.5 * n * math.log1p(float(f_dist.ppf(0.95, 1, n - 4)) / (n - 4))
    ratio_f = float(math.exp(-threshold_f))
    ratio_chi2 = float(math.exp(-0.5 * float(chi2_dist.ppf(0.95, 1))))
    ratio_min = min(ratio_f, ratio_chi2)
    opts = ProfileOptions(
        default_step_size_absolute=0.01, min_step_size_absolute=0.002, max_step_size_absolute=0.05,
        default_step_size_relative=0.001, min_step_size_relative=0.0002, max_step_size_relative=0.005,
        ratio_min=ratio_min,
    )
    result = parameter_profile(problem, result, optimizer=optimizer,
                               profile_options=opts, progress_bar=False)
    profiles = result.profile_result.list[0]

    def interval_from_profile(j, ratio_target):
        p = profiles[j]
        xs = np.asarray(p.x_path[j], float)
        ratios = np.asarray(p.ratio_path, float)
        order = np.argsort(xs)
        xs = xs[order]; ratios = ratios[order]
        uniq, idx = np.unique(xs, return_index=True)
        rr = ratios[idx]
        zbest = float(z_best[j])
        lo_mask = uniq <= zbest
        hi_mask = uniq >= zbest
        zl, rl = uniq[lo_mask], rr[lo_mask]
        zh, rh = uniq[hi_mask], rr[hi_mask]
        lb_z = ub_z = None
        lb_bound = ub_bound = False
        for i in range(len(zl) - 1, 0, -1):
            if rl[i] >= ratio_target and rl[i - 1] < ratio_target:
                lb_z = zl[i - 1] + (ratio_target - rl[i - 1]) / (rl[i] - rl[i - 1]) * (zl[i] - zl[i - 1])
                break
        if lb_z is None:
            if len(zl) and rl[0] >= ratio_target:
                lb_z = float(L[j]); lb_bound = True
            else:
                lb_z = float(zl[0]) if len(zl) else float(L[j]); lb_bound = True
        for i in range(0, len(zh) - 1):
            if rh[i] >= ratio_target and rh[i + 1] < ratio_target:
                ub_z = zh[i] + (ratio_target - rh[i]) / (rh[i + 1] - rh[i]) * (zh[i + 1] - zh[i])
                break
        if ub_z is None:
            if len(zh) and rh[-1] >= ratio_target:
                ub_z = float(H[j]); ub_bound = True
            else:
                ub_z = float(zh[-1]) if len(zh) else float(H[j]); ub_bound = True
        v_lo = float(math.exp(lb_z) * SIGN[j]); v_hi = float(math.exp(ub_z) * SIGN[j])
        if v_lo <= v_hi:
            return dict(low=v_lo, high=v_hi, low_at_bound=bool(lb_bound), high_at_bound=bool(ub_bound),
                        n_points=int(len(uniq)), ratio_target=float(ratio_target))
        return dict(low=v_hi, high=v_lo, low_at_bound=bool(ub_bound), high_at_bound=bool(lb_bound),
                    n_points=int(len(uniq)), ratio_target=float(ratio_target))

    intervals_f = {name: interval_from_profile(j, ratio_f) for j, name in enumerate(NAMES)}
    intervals_chi2 = {name: interval_from_profile(j, ratio_chi2) for j, name in enumerate(NAMES)}
    return dict(
        status="OK" if np.isfinite(fval_best) else "FAILED",
        parameters={name: float(theta[j]) for j, name in enumerate(NAMES)},
        objective_fval=float(fval_best),
        sse=float(sse(z_best)),
        n=int(n), residual_df=int(n - 4),
        delta_nll_threshold_f=float(threshold_f),
        ratio_f=float(ratio_f), ratio_chi2=float(ratio_chi2),
        profile_intervals_f=intervals_f,
        profile_intervals_chi2=intervals_chi2,
        exitflag=int(best.exitflag) if best.exitflag is not None else None,
        message=str(best.message),
        n_fval=int(best.n_fval) if best.n_fval is not None else None,
        n_starts=int(n_starts),
        n_starts_ok=int(sum(1 for r in result.optimize_result.list if np.isfinite(r.fval))),
        best_time_seconds=float(best.time) if best.time is not None else None,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage1", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--n-starts", type=int, default=16)
    ap.add_argument("--methods", default="OLS,WLS")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    by_file = read_stage1_csv(args.stage1)
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    out = {}
    for fname in sorted(by_file):
        out[fname] = {}
        for method in methods:
            rows = []
            for r in by_file[fname]:
                if r.get("status") in ("unbounded", "failed") or not r.get("slope"):
                    continue
                try:
                    slope = float(r["slope"])
                except (TypeError, ValueError):
                    continue
                if not np.isfinite(slope):
                    continue
                se = None
                try:
                    se = float(r["se"])
                except (TypeError, ValueError):
                    se = None
                if method == "WLS" and (se is None or not np.isfinite(se) or se <= 0):
                    continue
                rows.append((float(r["dose"]), slope, se))
            if len(rows) < 5:
                out[fname][method] = dict(status="NOT_ASSESSED", reason="fewer_than_5_groups", n=len(rows))
                continue
            rows.sort()
            c = np.array([r[0] for r in rows], float)
            y = np.array([r[1] for r in rows], float)
            w = np.ones(len(rows)) if method == "OLS" else 1.0 / np.array([r[2] for r in rows], float)
            seed = args.seed + int(hashlib.sha256(f"{fname}|{method}".encode()).hexdigest()[:8], 16) % 100000
            try:
                out[fname][method] = fit_one(c, y, w, seed, args.n_starts)
            except Exception as exc:  # noqa: BLE001
                out[fname][method] = dict(status="FAILED", error=repr(exc))
            print(fname, method, out[fname][method].get("status"), flush=True)
    (args.out / "stage2_pypesto.json").write_text(json.dumps(out, indent=2))
    summary = dict(kind="ecolab.m1.pypesto", pypesto_version=pypesto.__version__,
                   numpy_version=np.__version__, seed=args.seed, n_starts=args.n_starts,
                   input=str(args.stage1), input_sha256=sha256_file(args.stage1),
                   files=len(out), methods=methods,
                   status_counts={m: {s: sum(1 for f in out if out[f][m].get("status") == s)
                                      for s in sorted({out[f][m].get("status") for f in out})} for m in methods},
                   elapsed_seconds=round(time.time() - t0, 2))
    (args.out / "pypesto_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
