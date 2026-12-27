#!/usr/bin/env python3
"""M1 independent SciPy implementation for Foerster (2016) time-kill data.

This script intentionally does NOT import any EcoLab fitting code.  It implements
from scratch, with NumPy/SciPy only:

1. Stage one: left-censored normal (Tobit) regression of ln(CFU/mL) on time for
   each concentration group (0-6 h, geometric-mean hour-0 count/dilution,
   detection limit 100 CFU/mL), with OLS when no observation is censored.
2. Stage two: the four-parameter Regoes pharmacodynamic function fitted to the
   stage-one slopes by weighted least squares in log-parameter space
   z = (ln psiMax, ln |psiMin|, ln kappa, ln zMIC), with the same box bounds as
   the EcoLab engine:
       psiMax in [0.001, 5], |psiMin| in [0.001, 20],
       kappa in [0.1, 8], zMIC in [0.0001, 100].
3. Profile-F intervals: for each parameter, fix it on a grid, re-optimise the
   other three, and find the crossings of
       delta_nll(q) = n/2 * ln(SSE(q)/SSE_best)
   at the finite-sample threshold
       tau = n/2 * ln(1 + F(1, n-4; 0.95)/(n-4)).

The model, likelihood, parameterisation, bounds and interval definition are
shared with EcoLab by construction; this is an implementation cross-check
(numerical benchmark), not an independent validation of the model.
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
from scipy.optimize import brentq, least_squares, minimize
from scipy.special import expit, log_ndtr
from scipy.stats import f as f_dist
from scipy.stats import qmc

LOD = 100.0
LN10 = math.log(10.0)
SIGN = np.array([1.0, -1.0, 1.0, 1.0])
L = np.log([0.001, 0.001, 0.1, 0.0001])
H = np.log([5.0, 20.0, 8.0, 100.0])
NAMES = ["psiMax", "psiMin", "kappa", "zMIC"]
TOBIT_BOUNDS = [(-30.0, 30.0), (-50.0, 50.0), (math.log(1e-4), math.log(20.0))]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_paper_rows(dataset_csv: Path):
    rows = list(csv.DictReader(dataset_csv.open(newline="")))
    by_file = defaultdict(list)
    for row in rows:
        by_file[row["file"]].append(row)
    out = {}
    for fname, rs in by_file.items():
        t0 = [r for r in rs if float(r["time_h"]) == 0.0]
        gcount = math.exp(np.mean([math.log(float(r["count"])) for r in t0]))
        gdil = math.exp(np.mean([math.log(float(r["dilution"])) for r in t0]))
        by_dose = defaultdict(list)
        for r in rs:
            h = float(r["time_h"])
            if not (0.0 <= h <= 6.0):
                continue
            count, dil = float(r["count"]), float(r["dilution"])
            if h == 0.0:
                count, dil = gcount, gdil
            cfu = count * dil * 100.0
            if cfu == 0.0:
                cfu = LOD
            by_dose[float(r["dose_mg_l"])].append((h, math.log(cfu), cfu <= LOD))
        out[fname] = {dose: sorted(pts) for dose, pts in by_dose.items()}
    return out


def tobit_nll_grad(par, t, y, cens, lod):
    a, b, ls = par
    s = math.exp(ls)
    mu = a + b * t
    z = (y - mu) / s
    nll = 0.0
    ga = gb = gls = 0.0
    unc = ~cens
    if unc.any():
        zu = z[unc]
        nll += float(np.sum(0.5 * zu * zu + ls + 0.5 * math.log(2.0 * math.pi)))
        r = -zu / s
        ga += float(np.sum(r))
        gb += float(np.sum(r * t[unc]))
        gls += float(np.sum(1.0 - zu * zu))
    if cens.any():
        zc = (lod - mu[cens]) / s
        logcdf = log_ndtr(zc)
        nll += float(-np.sum(logcdf))
        logphi = -0.5 * zc * zc - 0.5 * math.log(2.0 * math.pi)
        lam = np.exp(logphi - logcdf)
        ga += float(np.sum(lam / s))
        gb += float(np.sum(lam / s * t[cens]))
        gls += float(np.sum(lam * zc))
    return nll, np.array([ga, gb, gls], float)


def tobit_fit(t, y, cens, lod):
    n = len(t)
    if not cens.any():
        tc = t - t.mean()
        sxx = float(tc @ tc)
        slope = float(tc @ y / sxx)
        resid = y - y.mean() - slope * tc
        s2 = float(resid @ resid / (n - 2))
        return dict(slope=slope, se=float(math.sqrt(s2 / sxx)), residual_variance=s2,
                    df=n - 2, n=n, n_censored=0, status="ols", log_sigma=0.5 * math.log(s2) if s2 > 0 else None,
                    nll=None, sigma=math.sqrt(s2) if s2 > 0 else None)
    if np.all(cens) or not np.any(~cens[t > t.min()]):
        return dict(slope=None, se=None, residual_variance=None, df=n - 2, n=n,
                    n_censored=int(cens.sum()), status="unbounded", log_sigma=None, nll=None, sigma=None)
    A = np.column_stack([np.ones_like(t), t])
    coef = np.linalg.lstsq(A, np.where(cens, lod, y), rcond=None)[0]
    starts = [(coef[0], coef[1], math.log(0.4)), (coef[0], -0.05, math.log(0.4)),
              (coef[0], -0.5, math.log(0.4)), (coef[0], -2.0, math.log(0.4)),
              (coef[0], -5.0, math.log(0.4))]
    best = None
    for s0 in starts:
        res = minimize(lambda p: tobit_nll_grad(p, t, y, cens, lod), np.array(s0, float), jac=True,
                       method="L-BFGS-B", bounds=TOBIT_BOUNDS,
                       options=dict(maxiter=4000, ftol=1e-15, gtol=1e-12))
        if np.isfinite(res.fun) and (best is None or res.fun < best.fun - 1e-10
                                     or (abs(res.fun - best.fun) <= 1e-10 and res.success and not best.success)):
            best = res
    if best is None or not np.isfinite(best.fun):
        return dict(slope=None, se=None, residual_variance=None, df=n - 2, n=n,
                    n_censored=int(cens.sum()), status="failed", log_sigma=None, nll=None, sigma=None)
    if not best.success:
        polish = minimize(lambda p: tobit_nll_grad(p, t, y, cens, lod), best.x.copy(), jac=True,
                          method="L-BFGS-B", bounds=TOBIT_BOUNDS,
                          options=dict(maxiter=4000, ftol=1e-12, gtol=1e-10))
        if polish.success and np.isfinite(polish.fun) and polish.fun <= best.fun + 1e-8:
            best = polish
    x0 = best.x
    # numerical Hessian of the negative log-likelihood (central differences of gradient)
    eps = 1e-5
    Hm = np.zeros((3, 3))
    for j in range(3):
        step = np.zeros(3); step[j] = eps
        _, gp = tobit_nll_grad(x0 + step, t, y, cens, lod)
        _, gm = tobit_nll_grad(x0 - step, t, y, cens, lod)
        Hm[:, j] = (gp - gm) / (2 * eps)
    Hm = 0.5 * (Hm + Hm.T)
    try:
        cov = np.linalg.inv(Hm)
    except np.linalg.LinAlgError:
        cov = np.linalg.pinv(Hm)
    vb = float(cov[1, 1])
    if not (np.isfinite(vb) and vb > 0):
        cov = np.linalg.pinv(Hm)
        vb = float(cov[1, 1])
    se_ok = np.isfinite(vb) and vb > 0
    sigma2 = float(math.exp(2.0 * x0[2]))
    status = "tobit" if best.success else "tobit_maxiter"
    if not se_ok:
        status = "tobit_singular"
    return dict(slope=float(x0[1]), se=(float(math.sqrt(vb)) if se_ok else None),
                residual_variance=sigma2, df=n - 2, n=n, n_censored=int(cens.sum()),
                status=status, log_sigma=float(x0[2]), nll=float(best.fun), sigma=float(math.exp(x0[2])))


def stage_one(dataset_csv: Path):
    data = load_paper_rows(dataset_csv)
    rows = []
    for fname in sorted(data):
        for dose, pts in sorted(data[fname].items()):
            t = np.array([p[0] for p in pts], float)
            y = np.array([p[1] for p in pts], float)
            cens = np.array([p[2] for p in pts], bool)
            r = tobit_fit(t, y, cens, math.log(LOD))
            rows.append(dict(file=fname, dose=float(dose), n=int(r["n"]), n_censored=int(r["n_censored"]),
                             slope_ln=r["slope"], se_ln=r["se"], status=r["status"],
                             slope_log10=(r["slope"] / LN10 if r["slope"] is not None else None),
                             se_log10=(r["se"] / LN10 if r["se"] is not None else None),
                             sigma=r["sigma"], nll=r["nll"]))
    return rows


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


def make_starts(c, y, n_starts, seed):
    starts = []
    mid = 0.5 * (L + H)
    starts.append(mid)
    # data-driven heuristic starts
    ymax = float(np.max(y)); ymin = float(np.min(y))
    psi_max0 = float(np.clip(max(ymax, 0.05), math.exp(L[0]) * 1.01, math.exp(H[0]) * 0.99))
    psi_min0 = float(np.clip(min(ymin, -0.05), -math.exp(H[1]) * 0.99, -math.exp(L[1]) * 1.01))
    # concentration where the slope crosses zero (log-linear interpolation)
    order = np.argsort(c)
    cs = c[order]; ys = y[order]
    zmic0 = float(np.median(c))
    for i in range(len(cs) - 1):
        if ys[i] > 0 >= ys[i + 1] or ys[i] < 0 <= ys[i + 1]:
            frac = (0.0 - ys[i]) / (ys[i + 1] - ys[i]) if ys[i + 1] != ys[i] else 0.5
            zmic0 = float(math.exp(math.log(cs[i]) + frac * (math.log(cs[i + 1]) - math.log(cs[i]))))
            break
    zmic0 = float(np.clip(zmic0, math.exp(L[3]) * 1.01, math.exp(H[3]) * 0.99))
    for kappa0 in (0.5, 1.0, 2.0, 4.0):
        starts.append(np.array([math.log(psi_max0), math.log(-psi_min0), math.log(kappa0), math.log(zmic0)]))
    starts.append(np.array([math.log(psi_max0), math.log(-psi_min0), math.log(1.0), math.log(zmic0)]))
    starts.append(np.array([math.log(0.4), math.log(1.0), math.log(1.4), math.log(1.0)]))
    # deterministic scrambled Sobol starts
    sobol = qmc.Sobol(d=4, scramble=True, seed=seed)
    pts = sobol.random(n_starts)
    for u in pts:
        starts.append(L + u * (H - L))
    return [np.clip(s, L + 1e-12, H - 1e-12) for s in starts]


def fit_stage_two(c, y, w, seed, n_starts):
    c = np.asarray(c, float); y = np.asarray(y, float); w = np.asarray(w, float)
    n = len(y)
    starts = make_starts(c, y, n_starts, seed)
    best = None
    runs = []
    for s0 in starts:
        try:
            res = least_squares(lambda z: w * (regoes(c, z) - y), s0, bounds=(L, H),
                                method="trf", ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=2000)
        except Exception as exc:  # noqa: BLE001
            runs.append(dict(ok=False, message=str(exc)))
            continue
        sse = float(np.sum(res.fun ** 2))
        runs.append(dict(ok=bool(res.success), sse=sse, nfev=int(res.nfev), optimality=float(res.optimality)))
        if np.isfinite(sse) and (best is None or sse < best[0]):
            best = (sse, res.x.copy(), res)
    if best is None:
        return dict(status="NOT_ASSESSED", reason="all_starts_failed", runs=runs)
    sse_best, z_best, res_best = best
    # covariance / Wald SEs
    J = w[:, None] * regoes_jac(c, z_best)
    try:
        cov = np.linalg.inv(J.T @ J) * (sse_best / max(n - 4, 1))
    except np.linalg.LinAlgError:
        cov = np.linalg.pinv(J.T @ J) * (sse_best / max(n - 4, 1))
    se_z = np.sqrt(np.maximum(np.diag(cov), 0.0))
    theta = np.exp(z_best) * SIGN
    se_theta = se_z * np.abs(theta)
    # profile-F intervals
    threshold = 0.5 * n * math.log1p(float(f_dist.ppf(0.95, 1, n - 4)) / (n - 4))
    cache = {}

    def profile_sse(j, q):
        key = (j, float(q))
        if key in cache:
            return cache[key]
        free = [i for i in range(4) if i != j]
        def resid(zf):
            z = np.empty(4); z[j] = q; z[free] = zf
            return w * (regoes(c, z) - y)
        best_sse = math.inf
        for start in (z_best[free], 0.5 * (L[free] + H[free])):
            try:
                r = least_squares(resid, np.clip(start, L[free] + 1e-12, H[free] - 1e-12),
                                  bounds=(L[free], H[free]), method="trf",
                                  ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=1500)
                s = float(np.sum(r.fun ** 2))
                if np.isfinite(s) and s < best_sse:
                    best_sse = s
            except Exception:  # noqa: BLE001
                pass
        cache[key] = best_sse
        return best_sse

    def delta(j, q):
        s = profile_sse(j, q)
        if not np.isfinite(s):
            return math.inf
        if sse_best <= 0:
            return 0.0 if s <= 0 else math.inf
        return 0.5 * n * math.log(max(s / sse_best, 1.0))

    intervals = {}
    endpoint_failures = 0
    for j, name in enumerate(NAMES):
        q0 = float(z_best[j])
        grid = np.unique(np.r_[np.linspace(L[j], H[j], 33), q0])
        # lower side
        def find_side(direction):
            nonlocal endpoint_failures
            if direction < 0:
                qs = grid[grid <= q0][::-1]
            else:
                qs = grid[grid >= q0]
            inside = q0
            outside = None
            for q in qs[1:]:
                d = delta(j, float(q))
                if d <= threshold:
                    inside = float(q)
                else:
                    outside = float(q)
                    break
            if outside is None:
                # threshold not crossed inside the box: endpoint at bound
                bound = float(L[j] if direction < 0 else H[j])
                d_bound = delta(j, bound)
                if not np.isfinite(d_bound):
                    endpoint_failures += 1
                return bound, True, d_bound
            try:
                qc = brentq(lambda q: delta(j, float(q)) - threshold, inside, outside, xtol=1e-7, rtol=1e-10, maxiter=100)
                return float(qc), False, float(delta(j, float(qc)))
            except Exception:  # noqa: BLE001
                endpoint_failures += 1
                return outside, False, float(delta(j, outside))
        q_lo, lo_bound, d_lo = find_side(-1)
        q_hi, hi_bound, d_hi = find_side(+1)
        v_lo = float(math.exp(q_lo) * SIGN[j]); v_hi = float(math.exp(q_hi) * SIGN[j])
        if v_lo <= v_hi:
            low, high, lb, hb, dl, dh = v_lo, v_hi, lo_bound, hi_bound, d_lo, d_hi
        else:
            low, high, lb, hb, dl, dh = v_hi, v_lo, hi_bound, lo_bound, d_hi, d_lo
        intervals[name] = dict(low=low, high=high, low_at_bound=bool(lb), high_at_bound=bool(hb),
                               delta_nll_low=float(dl), delta_nll_high=float(dh), threshold=float(threshold))
    boundary = {name: bool(min(z_best[j] - L[j], H[j] - z_best[j]) < 1e-5) for j, name in enumerate(NAMES)}
    return dict(status="OK", parameters={name: float(theta[j]) for j, name in enumerate(NAMES)},
                sse=float(sse_best), n=int(n), residual_df=int(n - 4),
                delta_nll_threshold=float(threshold),
                profile_intervals=intervals,
                standard_errors={name: float(se_theta[j]) for j, name in enumerate(NAMES)},
                standard_errors_log={name: float(se_z[j]) for j, name in enumerate(NAMES)},
                boundary=boundary, endpoint_failures=int(endpoint_failures),
                n_starts=len(starts), n_starts_ok=int(sum(1 for r in runs if r.get("ok"))),
                best_success=bool(res_best.success), best_nfev=int(res_best.nfev),
                best_optimality=float(res_best.optimality))


def read_stage1_csv(path: Path):
    rows = list(csv.DictReader(path.open(newline="")))
    by_file = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)
    return by_file


def stage_two_from_csv(stage1_csv: Path, methods, seed, n_starts):
    by_file = read_stage1_csv(stage1_csv)
    out = {}
    for fname in sorted(by_file):
        out[fname] = {}
        for method in methods:
            rows = []
            for r in by_file[fname]:
                if r.get("status") in ("unbounded", "failed") or r.get("slope") in ("", "None", None):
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
            out[fname][method] = fit_stage_two(c, y, w, seed, n_starts)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", type=Path, required=True, help="foerster-2016-timekill-v1.csv")
    ap.add_argument("--stage1", type=Path, default=None, help="optional canonical stage-one CSV for stage two")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--n-starts", type=int, default=32)
    ap.add_argument("--methods", default="OLS,WLS")
    ap.add_argument("--stage1-only", action="store_true")
    ap.add_argument("--stage2-only", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    payload = dict(kind="ecolab.m1.independent_scipy", seed=args.seed, n_starts=args.n_starts,
                   dataset=str(args.dataset), dataset_sha256=sha256_file(args.dataset),
                   bounds=dict(lower=L.tolist(), upper=H.tolist(), names=NAMES,
                               natural_lower=(np.exp(L) * SIGN).tolist(), natural_upper=(np.exp(H) * SIGN).tolist()),
                   tobit_bounds=TOBIT_BOUNDS)
    if not args.stage2_only:
        s1 = stage_one(args.dataset)
        with (args.out / "stage1_scipy.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(s1[0]))
            w.writeheader(); w.writerows(s1)
        payload["stage1"] = dict(rows=len(s1), files=len({r["file"] for r in s1}),
                                 status_counts={s: sum(1 for r in s1 if r["status"] == s) for s in sorted({r["status"] for r in s1})})
        print("stage1 rows", len(s1), payload["stage1"]["status_counts"], flush=True)
    if not args.stage1_only:
        stage1_csv = args.stage1 or (args.out / "stage1_scipy.csv")
        methods = [m.strip() for m in args.methods.split(",") if m.strip()]
        s2 = stage_two_from_csv(stage1_csv, methods, args.seed, args.n_starts)
        (args.out / "stage2_scipy.json").write_text(json.dumps(s2, indent=2))
        payload["stage2"] = dict(input=str(stage1_csv), input_sha256=sha256_file(stage1_csv),
                                 files=len(s2), methods=methods,
                                 status_counts={m: {s: sum(1 for f in s2 if s2[f][m].get("status") == s) for s in sorted({s2[f][m].get("status") for f in s2})} for m in methods})
        print("stage2", payload["stage2"]["status_counts"], flush=True)
    payload["elapsed_seconds"] = round(time.time() - t0, 2)
    (args.out / "independent_scipy_summary.json").write_text(json.dumps(payload, indent=2))
    print("elapsed", payload["elapsed_seconds"], "s")


if __name__ == "__main__":
    main()
