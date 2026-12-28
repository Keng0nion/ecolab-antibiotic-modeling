"""R17 regression tests: Python engine hot-path optimisation must keep default output identical.

Only new tests; existing test files are untouched.  The reference implementations below
reproduce the pre-R17 arithmetic with the same NumPy/SciPy primitives, so the bitwise
comparisons stay valid across compatible NumPy/SciPy versions while still catching any
change to the numerical path (including the intentional ``_algebraic_starts`` sign
convention that R10 recorded and deliberately left unchanged).
"""

from __future__ import annotations

import csv
import hashlib
import json
import platform
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import least_squares, minimize
from scipy.special import expit
from scipy.stats import t as t_dist

import validation.models.two_stage_regoes as ts
from validation.datasets.synthetic import generate_latent_od_dataset
from validation.models.observation import profile_od_layer
from validation.models.profile import (
    DEFAULT_LATENT_BOUNDS,
    LATENT_PARAMETER_NAMES,
    LOG10_N0,
    PSI_MAX,
    _optimize_free,
    fit_latent_growth,
    profile_latent_model,
)
from validation.models.registry import load_growth_model_parameters
from validation.models.two_stage_regoes import (
    H,
    L,
    METHODS,
    NAMES,
    SIGN,
    _algebraic_starts,
    _fit_full,
    _full_starts,
    _restricted_fit,
    _restricted_fit_weights,
    analyze,
    fit_two_stage,
    model_jac,
    predict,
    predict_params,
    stage_one,
    weights,
)
from validation.tests._tol import (
    BOUNDARY_ABS,
    CLOSED_FORM,
    MACHINE_EPS_ABS,
    NUMERICAL,
    OPTIMIZER,
    OPTIMIZER_TIGHT,
)

# --------------------------------------------------------------------------- #
# Reference arithmetic (pre-R17 formulas)
# --------------------------------------------------------------------------- #

_FIT_KW = dict(max_nfev=1500, ftol=1e-10, xtol=1e-10, gtol=1e-10)
_KAPPA_GRID = (0.5, 1.0, 2.0, 4.0, 8.0)
_RHO_GRID = (0.05, 0.2, 0.5, 1.0, 2.0, 5.0, 20.0)
_ALGEBRAIC_STARTS = 8


def _ref_predict(c, z):
    a, b, k, m = np.exp(z) * SIGN
    with np.errstate(divide="ignore"):
        q = expit(k * np.log(c / m) - np.log(-b / a))
    return a * (1 - q) + b * q


def _ref_model_jac(c, z):
    a, b, k, m = np.exp(z) * SIGN
    with np.errstate(divide="ignore"):
        x = np.log(c / m)
        q = expit(k * x - np.log(-b / a))
    v = q * (1 - q)
    vx = np.zeros_like(x)
    np.multiply(v, x, out=vx, where=np.isfinite(x))
    return np.column_stack([
        a * (1 - q) - (a - b) * v,
        b * q + (a - b) * v,
        -(a - b) * k * vx,
        (a - b) * k * v,
    ])


def _ref_algebraic_starts(c, y, w, n_keep=_ALGEBRAIC_STARTS):
    c = np.asarray(c, float)
    y = np.asarray(y, float)
    w = np.asarray(w, float)
    if len(c) < 5 or not np.any(c > 0):
        return []
    pos = c[c > 0]
    zmics = np.unique(np.r_[np.quantile(pos, [0.1, 0.25, 0.5, 0.75, 0.9]), pos.min() * 0.5, pos.max() * 2.0])
    zmics = np.clip(zmics, np.exp(L[3]) * 1.0001, np.exp(H[3]) * 0.9999)
    logc = np.log(np.maximum(c, 1e-300))
    w2 = w * w
    cands = []
    for k in _KAPPA_GRID:
        for m in zmics:
            x = logc - np.log(m)
            for rho in _RHO_GRID:
                q = expit(k * x - np.log(rho))
                g = (1.0 - q) + rho * q
                wg = w2 * g
                den = float(wg @ g)
                if den <= 0:
                    continue
                a = float((wg @ y) / den)
                a_lo = max(np.exp(L[0]), np.exp(L[1]) / rho)
                a_hi = min(np.exp(H[0]), np.exp(H[1]) / rho)
                if a_lo > a_hi:
                    continue
                a = min(max(a, a_lo), a_hi)
                z = np.array([np.log(a), np.log(a * rho), np.log(k), np.log(m)])
                sse = float(np.sum((w * (_ref_predict(c, z) - y)) ** 2))
                cands.append((sse, z))
    cands.sort(key=lambda item: item[0])
    out = []
    for _, z in cands:
        if all(np.max(np.abs(z - zz)) > 0.15 for zz in out):
            out.append(z)
        if len(out) >= n_keep:
            break
    return out


def _ref_full_starts(seed, n_starts, c=None, y=None, w=None):
    mid = (L + H) / 2
    rng = np.random.default_rng(int(seed) % (2 ** 32))
    from scipy.stats import qmc

    n_sobol = max(n_starts - 1, 1)
    power = int(np.ceil(np.log2(max(n_sobol, 2))))
    sampler = qmc.Sobol(d=4, scramble=True, seed=int(seed) % (2 ** 32))
    points = sampler.random_base2(power)[:n_sobol]
    base = [mid, *list(L + points * (H - L))]
    starts = base[:max(n_starts, 2)] + list(rng.uniform(L, H, (2, 4)))
    if c is not None and y is not None and w is not None:
        starts = starts + _ref_algebraic_starts(c, y, w)
    return starts


def _ref_fit_full(c, y, w, starts):
    def fun(z):
        return w * (_ref_predict(c, z) - y)

    def jac(z):
        return w[:, None] * _ref_model_jac(c, z)

    best = None
    for s in starts:
        r = least_squares(fun, np.clip(s, L, H), jac=jac, bounds=(L, H), **_FIT_KW)
        val = float(r.fun @ r.fun)
        if np.isfinite(val) and (best is None or val < best[0]):
            best = (val, r)
    return best


def _ref_restricted_fit(c, y, w, j, q, start):
    mask = np.arange(4) != j

    def fun(z):
        return w * (_ref_predict(c, z) - y)

    def jac(z):
        return w[:, None] * _ref_model_jac(c, z)

    def full(a):
        z = start.copy()
        z[j] = q
        z[mask] = a
        return z

    r = least_squares(lambda a: fun(full(a)), np.clip(start[mask], L[mask], H[mask]),
                      jac=lambda a: jac(full(a))[:, mask], bounds=(L[mask], H[mask]), **_FIT_KW)
    return float(r.fun @ r.fun), full(r.x), bool(r.success)


def _ref_restricted_fit_weights(c, y, w, start):
    def fun(z):
        return w * (_ref_predict(c, z) - y)

    def jac(z):
        return w[:, None] * _ref_model_jac(c, z)

    r = least_squares(fun, np.clip(start, L, H), jac=jac, bounds=(L, H), **_FIT_KW)
    return float(r.fun @ r.fun), r.x, bool(r.success)


def _ref_optimize_free(objective, theta, fixed_name, bounds, starts=None):
    names = [name for name in LATENT_PARAMETER_NAMES if name != fixed_name]
    lower = np.array([bounds[name][0] for name in names])
    upper = np.array([bounds[name][1] for name in names])

    def packed(vector):
        full = np.array([theta[name] for name in LATENT_PARAMETER_NAMES], dtype=float)
        full[LATENT_PARAMETER_NAMES.index(fixed_name)] = theta[fixed_name]
        for position, name in enumerate(names):
            full[LATENT_PARAMETER_NAMES.index(name)] = vector[position]
        return full

    def wrapped(vector):
        try:
            return objective(packed(vector))
        except (ValueError, FloatingPointError):
            return float("inf")

    candidate_starts = []
    if starts:
        candidate_starts.extend(starts)
    candidate_starts.append({name: theta[name] for name in names})
    midpoint = {name: (bounds[name][0] + bounds[name][1]) / 2.0 for name in names}
    if all(abs(midpoint[name] - theta[name]) > 1e-12 for name in names):
        candidate_starts.append(midpoint)

    best_value = float("inf")
    best_full = np.array([theta[name] for name in LATENT_PARAMETER_NAMES], dtype=float)
    evaluations = 0
    for start in candidate_starts:
        initial = np.clip(
            np.array([start[name] for name in names], dtype=float),
            lower + 1e-12,
            upper - 1e-12,
        )
        result = minimize(
            wrapped,
            initial,
            method="L-BFGS-B",
            bounds=list(zip(lower, upper)),
            options={"ftol": 1e-15, "gtol": 1e-12, "maxiter": 2000, "maxfun": 20000},
        )
        evaluations += int(result.nfev)
        if result.fun < best_value:
            best_value = float(result.fun)
            best_full = packed(np.asarray(result.x, dtype=float))
    return best_value, dict(zip(LATENT_PARAMETER_NAMES, (float(v) for v in best_full))), evaluations


def _ref_stage_one(rows):
    groups = {}
    for row in rows:
        if row["censoring"] != "none":
            raise ValueError("Only uncensored trajectories are supported")
        c = float(row["concentration_mg_l"])
        t = float(row["time_h"])
        y = float(row["log10_cfu_ml"])
        groups.setdefault(row["group"], []).append((c, t, y))
    out = []
    for key, items in groups.items():
        c, t, y = np.array(items).T
        m = len(t)
        tc = t - t.mean()
        sxx = tc @ tc
        slope = tc @ y / sxx
        resid = y - y.mean() - slope * tc
        sse = float(resid @ resid)
        residual_variance = sse / (m - 2)
        v = residual_variance / sxx
        rho1 = dw = None
        if m >= 3 and sse > 0:
            rho1 = float(np.sum(resid[1:] * resid[:-1]) / sse)
            dw = float(np.sum(np.diff(resid) ** 2) / sse)
        curv_t = curv_p = None
        if m >= 4:
            quad = tc ** 2 - np.mean(tc ** 2)
            T = np.column_stack([np.ones(m), tc, quad])
            coef, *_ = np.linalg.lstsq(T, y, rcond=None)
            rq = y - T @ coef
            dof = m - 3
            s2q = float(rq @ rq) / dof
            xtx_inv = np.linalg.pinv(T.T @ T)
            se_q = float(np.sqrt(max(s2q * xtx_inv[2, 2], 0.0)))
            if se_q > 0:
                curv_t = float(coef[2] / se_q)
                curv_p = float(2.0 * t_dist.sf(abs(curv_t), dof))
        hii = np.clip(1.0 / m + tc ** 2 / sxx, 0.0, 1.0 - 1e-8)
        v_hc3 = float(np.sum(tc ** 2 * (resid / (1.0 - hii)) ** 2) / sxx ** 2)
        ymin = float(y.min())
        n_min = int(np.sum(y == ymin))
        out.append(dict(group=key, concentration=float(c[0]), slope=float(slope), variance=v,
                        df=m - 2, sxx=float(sxx), residual_variance=residual_variance,
                        lag1_autocorrelation=rho1, durbin_watson=dw,
                        curvature_t=curv_t, curvature_p=curv_p,
                        hc3_variance=v_hc3, hc3_ratio=(v_hc3 / v if v > 0 else None),
                        repeated_minimum=bool(n_min >= 2), minimum_count=n_min))
    return out


# --------------------------------------------------------------------------- #
# Baselines (pinned Python 3.12.7 / NumPy 1.26.4 / SciPy 1.13.1)
# --------------------------------------------------------------------------- #

BASELINE_ALGEBRAIC_R02 = [
    [-1.7040309903102335, -3.313468902744334, 2.0794415416798357, -0.03624792630982728],
    [-1.690219477114892, -3.299657389548992, 1.3862943611198906, -0.03624792630982728],
    [-1.1039452769196214, -4.099677550473612, 1.3862943611198906, -0.03624792630982728],
    [-1.1683515120907553, -4.164083785644746, 2.0794415416798357, -0.03624792630982728],
    [-0.9818500454232072, -3.9775823189771984, 0.6931471805599453, -0.03624792630982728],
    [-1.7156168823043016, -3.325054794738402, 0.6931471805599453, -0.03624792630982728],
    [-1.0792653900241271, -4.074997663578118, 0.0, 1.6873778751945527],
    [-0.7633622162749533, -3.7590944898289442, 0.0, -0.03624792630982728],
]

BASELINE_ALGEBRAIC_SYNTH = [
    [-1.255699460365885, -4.251431733919876, 2.0794415416798357, -0.2949377392807345],
    [-1.2370484678694256, -4.232780741423417, 1.3862943611198906, -0.2949377392807345],
    [-1.1868622526573367, -4.182594526211328, 0.6931471805599453, -0.2949377392807345],
    [-1.1988351990189408, -4.194567472572932, 2.0794415416798357, -2.0942271950786284],
    [-1.1497081089221288, -4.14544038247612, 1.3862943611198906, -2.0942271950786284],
    [-1.109819707843442, -4.105551981397433, 0.0, -0.2949377392807345],
    [-2.1216139808842156, -3.731051893318316, 2.0794415416798357, -0.2949377392807345],
    [-2.130414389172161, -3.7398523016062613, 1.3862943611198906, -0.2949377392807345],
]

BASELINE_FULL_STARTS_COUNT = 26

LOCKED_STACK = (np.__version__, __import__("scipy").__version__) == ("1.26.4", "1.13.1")
# The full-JSON SHA-256 baselines were recorded on macOS arm64 with the locked
# NumPy 1.26.4 / SciPy 1.13.1 stack; other OS/arch combinations produce
# different last digits in the serialized floats, so the byte-level pin only
# runs on the recording platform.  The cross-platform numeric tests below are
# not gated: optimizer outputs use OPTIMIZER (1e-6; paper Table 12 reports
# maximum inter-implementation parameter differences of 6.2e-6) and
# closed-form quantities use CLOSED_FORM (1e-12).
PINNED_ENV = (
    platform.system() == "Darwin"
    and platform.machine() == "arm64"
    and LOCKED_STACK
)
BASELINE_R02_JSON_SHA = {
    "OLS": "7eb0a039eddf75fcab6371e182d6b5f0aece398e0a39f41c99c9d6fe8813d304",
    "WLS": "193bc187921bbd0b11b091fa20d86268cf5bd1c5da0f42d1d3a98f3dd339fc8b",
    "fixed": "188bef1a6cedd8820c72379513c35c5318eec002c403831d20c5c7829809f210",
    "adaptive": "04025a3d7b5cd2f17faf55b3f8ffcef56a8ea2d68a745f536fc79a2f4ab81f93",
    "adaptive-eb": "584d38c9f2f74486e197b136decfadb38af66be3b579b07f21a38eb78c63497f",
}
BASELINE_PROFILE_JSON_SHA = {
    "fit": "99169e3986e0917738baf07188ad04f09a183e9a98a24aa2b3a39b31e2b6f06e",
    "profile": "0fa8d483fc452ebd3837f7c4092dcf506197ced24e19308415c1f887b1b3e513",
}

BASELINE_OD_LAYER = {
    "interior": {
        "baseline_od": 0.08269999999999995,
        "scale_od": 0.24630000000000005,
        "sse": 3.004450713244088e-32,
        "active_constraint": "none",
        "rmse": 3.466670283279959e-17,
    },
    "baseline_bound": {
        "baseline_od": 0.0,
        "scale_od": 0.15151515151515152,
        "sse": 0.025753853849290277,
        "active_constraint": "baselineOd_lower_bound",
        "rmse": 0.02269530958118451,
    },
    "scale_bound": {
        "baseline_od": 0.10999999999949997,
        "scale_od": 1e-12,
        "sse": 2.6724271853199793e-24,
        "active_constraint": "scaleOd_lower_limit",
        "rmse": 2.984642460619574e-13,
    },
}

BASELINE_LATENT_FIT = {
    "parameters": {
        "psiMaxLog10PerHour": 0.42383094968675555,
        "initialStates.pooled.log10PopulationDensity": 4.761377293583678,
    },
    "nuisance": {
        "baselineOd": 0.07995523201308868,
        "scaleOd": 0.24984732019647893,
        "activeConstraint": "none",
    },
    "sumSquaredError": 0.0027426219154226103,
    "negativeLogLikelihood": -2070.1950875375587,
    "macroRmse": 0.002769468687207387,
}

BASELINE_LATENT_PROFILE = {
    "status": "ASSESSED",
    "parameters": {
        "psiMaxLog10PerHour": {
            "status": "ASSESSED",
            "identifiability": "identified",
            "profileCompatibleRange95": {"lower": 0.41808490820588384, "upper": 0.42968828260683956},
            "gridOnlyRange95": {"lower": 0.4231905549135611, "upper": 0.42471851827602747},
        },
        "initialStates.pooled.log10PopulationDensity": {
            "status": "ASSESSED",
            "identifiability": "identified",
            "profileCompatibleRange95": {"lower": 4.702080532976214, "upper": 4.819560956305184},
            "gridOnlyRange95": {"lower": 4.751466550239678, "upper": 4.767796898648285},
        },
    },
}

BASELINE_ANALYZE = {
    "OLS": {
        "status": "GRID_CONSISTENT",
        "shrinkage": 0.0,
        "sse": 0.017646359107805133,
        "parameters": {"psiMax": 0.38536210812027416, "psiMin": -1.2221583424183964,
                       "kappa": 1.4913771642008926, "zMIC": 1.049557823849314},
        "profile_intervals": {
            "psiMax": {"low": 0.3583477591500736, "high": 0.4134739740729109},
            "psiMin": {"low": -1.2808764316180707, "high": -1.1702857527567219},
            "kappa": {"low": 1.3322534202166696, "high": 1.6682000941062163},
            "zMIC": {"low": 0.9689355195203724, "high": 1.1342902316721004},
        },
        "heterogeneity": {"q_statistic": 0.017646359107805133, "i_squared": 0.0,
                          "tau2_dl": 0.0, "tau2_reml": 4.671779163171314e-09},
        "diagnostics": {"r_squared": 0.9977604355114335, "residual_standard_error": 0.032218335214416916,
                        "aic": -79.12129459184091, "bic": -73.89868240322379},
        "inference": {"jacobian_rank": 4, "jacobian_condition_number": 4.565025609479346,
                      "kkt_violation": 1.2378185842368072e-09, "hksj_factor": 1.1930179412810353,
                      "hc3_factors": {"psiMax": 1.9743055960448792, "psiMin": 0.5868193389403213,
                                      "kappa": 0.8713099342843036, "zMIC": 0.5842461548871809}},
        "ls_calls": 301, "ls_nfev": 2030, "ms_calls": 1, "ms_nfev": 21,
    },
    "WLS": {
        "status": "GRID_CONSISTENT",
        "shrinkage": 0.0,
        "sse": 26.436664799359,
        "parameters": {"psiMax": 0.37210744357558173, "psiMin": -1.2159026883639859,
                       "kappa": 1.5225975237882348, "zMIC": 1.0427435691376268},
        "profile_intervals": {
            "psiMax": {"low": 0.3538748187051751, "high": 0.39237740717971664},
            "psiMin": {"low": -1.287146556797092, "high": -1.1541790947107697},
            "kappa": {"low": 1.3397163200280333, "high": 1.7236720007673125},
            "zMIC": {"low": 0.9577469772598154, "high": 1.1281010950795023},
        },
        "heterogeneity": {"q_statistic": 26.436664799359, "i_squared": 0.3569536804653137,
                          "tau2_dl": 0.00039178744170513796, "tau2_reml": 0.0002967231853282572},
        "diagnostics": {"r_squared": 0.9980972663366283, "residual_standard_error": 1.247035656817422,
                        "aic": -72.64593761615748, "bic": -67.42332542754036},
        "inference": {"jacobian_rank": 4, "jacobian_condition_number": 5.258159241043808,
                      "kkt_violation": 1.1726197148397868e-05, "hksj_factor": 1.344678349676649,
                      "hc3_factors": {"psiMax": 12.969271766447562, "psiMin": 0.4637215336149301,
                                      "kappa": 1.2474212613801126, "zMIC": 0.6867323271705877}},
        "ls_calls": 287, "ls_nfev": 2128, "ms_calls": 1, "ms_nfev": 13,
    },
    "fixed": {
        "status": "GRID_CONSISTENT",
        "shrinkage": 0.5,
        "sse": 15.134116729017643,
        "parameters": {"psiMax": 0.38704346014725, "psiMin": -1.2199909117331535,
                       "kappa": 1.5004389735116124, "zMIC": 1.052602502123517},
        "profile_intervals": {
            "psiMax": {"low": 0.3594665118843258, "high": 0.4159206383309579},
            "psiMin": {"low": -1.281071190550353, "high": -1.1661817524586797},
            "kappa": {"low": 1.3354167571510889, "high": 1.6836470904187304},
            "zMIC": {"low": 0.9683637128278412, "high": 1.1403896456140357},
        },
        "heterogeneity": {"q_statistic": 15.134116729017643, "i_squared": 0.0,
                          "tau2_dl": 0.0, "tau2_reml": 0.00010260050075953113},
        "diagnostics": {"r_squared": 0.9977289337014081, "residual_standard_error": 0.9435264493009454,
                        "aic": -77.72268099872488, "bic": -72.50006881010776},
        "inference": {"jacobian_rank": 4, "jacobian_condition_number": 4.972889971286773,
                      "kkt_violation": 3.0265493238196094e-06, "hksj_factor": 1.213745809987822,
                      "hc3_factors": {"psiMax": 2.6272538320814447, "psiMin": 0.5189032869596409,
                                      "kappa": 1.046038542633364, "zMIC": 0.5284402861355952}},
        "ls_calls": 291, "ls_nfev": 1991, "ms_calls": 1, "ms_nfev": 15,
    },
    "adaptive": {
        "status": "GRID_CONSISTENT",
        "shrinkage": 1.0,
        "sse": 13.223921674204352,
        "parameters": {"psiMax": 0.3853621081202742, "psiMin": -1.2221583424183964,
                       "kappa": 1.4913771642008926, "zMIC": 1.049557823849314},
        "profile_intervals": {
            "psiMax": {"low": 0.3583477591500736, "high": 0.41347397407291087},
            "psiMin": {"low": -1.2808764316180712, "high": -1.1702857527567223},
            "kappa": {"low": 1.3322534202166698, "high": 1.668200094106216},
            "zMIC": {"low": 0.9689355195203725, "high": 1.1342902316721},
        },
        "heterogeneity": {"q_statistic": 13.223921674204352, "i_squared": 0.0,
                          "tau2_dl": 0.0, "tau2_reml": 7.192107033898376e-09},
        "diagnostics": {"r_squared": 0.9977604355114335, "residual_standard_error": 0.8819737782618213,
                        "aic": -79.12129459184094, "bic": -73.89868240322382},
        "inference": {"jacobian_rank": 4, "jacobian_condition_number": 4.5650256094793455,
                      "kkt_violation": 9.276033489707888e-07, "hksj_factor": 1.193017941281035,
                      "hc3_factors": {"psiMax": 1.9743055960448788, "psiMin": 0.5868193389403216,
                                      "kappa": 0.8713099342843029, "zMIC": 0.5842461548871838}},
        "ls_calls": 313, "ls_nfev": 2164, "ms_calls": 1, "ms_nfev": 27,
    },
    "adaptive-eb": {
        "status": "GRID_CONSISTENT",
        "shrinkage": 0.805401562871647,
        "sse": 14.732418162067203,
        "parameters": {"psiMax": 0.38624527731206265, "psiMin": -1.2212233713883056,
                       "kappa": 1.4957605146120592, "zMIC": 1.051952260242383},
        "profile_intervals": {
            "psiMax": {"low": 0.3588062167743153, "high": 0.4148958391877582},
            "psiMin": {"low": -1.2806792826311528, "high": -1.1687649197043746},
            "kappa": {"low": 1.3337641089522327, "high": 1.6759519299191064},
            "zMIC": {"low": 0.969062764436906, "high": 1.1389261346182642},
        },
        "heterogeneity": {"q_statistic": 14.732418162067203, "i_squared": 0.0,
                          "tau2_dl": 0.0, "tau2_reml": 3.0291018110955357e-05},
        "diagnostics": {"r_squared": 0.9977529323836978, "residual_standard_error": 0.930920422518905,
                        "aic": -78.75802882387325, "bic": -73.53541663525613},
        "inference": {"jacobian_rank": 4, "jacobian_condition_number": 4.768707155610895,
                      "kkt_violation": 2.225905527090996e-06, "hksj_factor": 1.198015826770448,
                      "hc3_factors": {"psiMax": 2.139167402486087, "psiMin": 0.5484562798030553,
                                      "kappa": 0.9082845221521093, "zMIC": 0.5415067718548329}},
        "ls_calls": 289, "ls_nfev": 1995, "ms_calls": 1, "ms_nfev": 15,
    },
}


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

def _datasets_dir():
    candidate = Path(__file__).resolve().parents[1] / "datasets"
    if (candidate / "r02_synthetic.csv").is_file():
        return candidate
    return Path.cwd() / "validation" / "datasets"


@pytest.fixture(scope="module")
def r02_rows():
    with (_datasets_dir() / "r02_synthetic.csv").open(newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture(scope="module")
def r02_ols(r02_rows):
    groups = stage_one(r02_rows)
    c = np.array([g["concentration"] for g in groups], float)
    y = np.array([g["slope"] for g in groups], float)
    w, _ = weights(groups, "OLS")
    alg = _algebraic_starts(c, y, w)
    starts = [(L + H) / 2, alg[0]]
    sse, res = _fit_full(c, y, w, starts)
    return {"groups": groups, "c": c, "y": y, "w": w, "alg": alg,
            "starts": starts, "sse": sse, "z": res.x}


@pytest.fixture(scope="module")
def latent_fit():
    parameters = load_growth_model_parameters()
    dataset = generate_latent_od_dataset(
        parameters,
        psi_max_log10_per_h=0.42,
        initial_log10_population=4.8,
        baseline_od=0.08,
        scale_od=0.25,
        noise_sigma_od=0.003,
        seed=424242,
    )
    fit = fit_latent_growth(dataset.times_hours, dataset.observed_od, dataset.unit_ids, parameters)
    profiles = profile_latent_model(
        dataset.times_hours, dataset.observed_od, parameters, fit, point_count=5, refine=True
    )
    return parameters, dataset, fit, profiles


@pytest.fixture(scope="module")
def r02_analysis(r02_rows):
    results = {}
    counts = {}
    orig_ls = ts.least_squares
    orig_ms = ts.minimize_scalar
    for method in METHODS:
        counter = {"ls_calls": 0, "ls_nfev": 0, "ms_calls": 0, "ms_nfev": 0}

        def ls_wrapper(*args, _counter=counter, **kwargs):
            _counter["ls_calls"] += 1
            r = orig_ls(*args, **kwargs)
            _counter["ls_nfev"] += int(getattr(r, "nfev", 0))
            return r

        def ms_wrapper(*args, _counter=counter, **kwargs):
            _counter["ms_calls"] += 1
            r = orig_ms(*args, **kwargs)
            _counter["ms_nfev"] += int(getattr(r, "nfev", 0))
            return r

        ts.least_squares = ls_wrapper
        ts.minimize_scalar = ms_wrapper
        try:
            results[method] = analyze(r02_rows, method)
        finally:
            ts.least_squares = orig_ls
            ts.minimize_scalar = orig_ms
        counts[method] = counter
    return results, counts


# --------------------------------------------------------------------------- #
# 1-3: predict / model_jac and shared-cache equivalence
# --------------------------------------------------------------------------- #

def test_predict_matches_reference_bitwise():
    rng = np.random.default_rng(20261225)
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 20)]
    zs = [np.log([0.4, 1.2, 1.4, 1.0]), L.copy(), H.copy(), (L + H) / 2,
          rng.uniform(L, H), rng.uniform(L, H)]
    for z in zs:
        c_before, z_before = c.copy(), z.copy()
        got = predict(c, z)
        want = _ref_predict(c, z)
        assert got.tobytes() == want.tobytes()
        assert np.isfinite(got).all()
        assert np.array_equal(c, c_before) and np.array_equal(z, z_before)
    theta = np.array([0.4, -1.2, 1.4, 1.0])
    assert predict_params(c, theta).tobytes() == _ref_predict(c, np.log(np.abs(theta))).tobytes()
    assert predict(np.array([0.0]), zs[0])[0] == np.exp(zs[0][0])


def test_model_jac_matches_reference_bitwise():
    rng = np.random.default_rng(20261226)
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 20)]
    zs = [np.log([0.4, 1.2, 1.4, 1.0]), L.copy(), H.copy(), (L + H) / 2,
          rng.uniform(L, H), rng.uniform(L, H)]
    for z in zs:
        c_before, z_before = c.copy(), z.copy()
        got = model_jac(c, z)
        want = _ref_model_jac(c, z)
        assert got.shape == (len(c), 4)
        assert got.tobytes() == want.tobytes()
        assert np.isfinite(got).all()
        assert np.all(got[0, [1, 2, 3]] == 0.0)
        assert got[0, 0] == np.exp(z[0])
        assert np.array_equal(c, c_before) and np.array_equal(z, z_before)
    c2 = np.array([[0.1, 1.0], [2.0, 3.0]])
    for z in zs[:2]:
        got = model_jac(c2, z)
        want = _ref_model_jac(c2, z)
        assert got.shape == want.shape
        assert got.tobytes() == want.tobytes()


def test_predict_model_jac_cache_and_interleaving_bitwise():
    rng = np.random.default_rng(20261227)
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 20)]
    zs = [np.log([0.4, 1.2, 1.4, 1.0]), L.copy(), H.copy(), (L + H) / 2, rng.uniform(L, H)]
    for z in zs:
        p_ref, j_ref = _ref_predict(c, z), _ref_model_jac(c, z)
        p1, j1 = predict(c, z), model_jac(c, z)
        j2, p2 = model_jac(c, z), predict(c, z)
        p3, j3 = predict(c, z), model_jac(c, z)
        for got in (p1, p2, p3):
            assert got.tobytes() == p_ref.tobytes()
        for got in (j1, j2, j3):
            assert got.tobytes() == j_ref.tobytes()
    z_a, z_b = zs[0], zs[-1]
    assert predict(c, z_a).tobytes() == _ref_predict(c, z_a).tobytes()
    assert model_jac(c, z_b).tobytes() == _ref_model_jac(c, z_b).tobytes()
    assert predict(c, z_a).tobytes() == _ref_predict(c, z_a).tobytes()
    # In-place mutation must not return stale cached intermediates.
    c_mut, z_mut = c.copy(), zs[0].copy()
    predict(c_mut, z_mut)
    model_jac(c_mut, z_mut)
    c_mut[1] = 0.5
    z_mut[0] += 0.1
    assert predict(c_mut, z_mut).tobytes() == _ref_predict(c_mut, z_mut).tobytes()
    assert model_jac(c_mut, z_mut).tobytes() == _ref_model_jac(c_mut, z_mut).tobytes()


def test_shared_terms_cache_and_fit_closures_match_direct_calls(r02_ols):
    c, y, w = r02_ols["c"], r02_ols["y"], r02_ols["w"]
    rng = np.random.default_rng(20261228)
    zs = [np.log([0.4, 1.2, 1.4, 1.0]), L.copy(), H.copy(), (L + H) / 2, rng.uniform(L, H)]
    for z in zs:
        a, b, k, x, q, omq = ts._predict_terms(c, z)
        assert (a * omq + b * q).tobytes() == predict(c, z).tobytes()
        assert ts._jac_from_terms(a, b, k, x, q, omq).tobytes() == model_jac(c, z).tobytes()
        assert ts._jac_from_terms(a, b, k, x, q).tobytes() == model_jac(c, z).tobytes()
    cache = ts._ModelTermsCache(c)
    for z in zs:
        first = cache.get(z)
        second = cache.get(z)
        ref = ts._predict_terms(c, z)
        for got, want in zip(first, ref):
            assert np.asarray(got).tobytes() == np.asarray(want).tobytes()
    z_mut = zs[0].copy()
    cache.get(z_mut)
    z_mut[0] += 0.1
    got = cache.get(z_mut)
    ref = ts._predict_terms(c, z_mut)
    for g, r in zip(got, ref):
        assert np.asarray(g).tobytes() == np.asarray(r).tobytes()
    fun, jac = ts._fit_fun_jac(c, y, w)
    for z in zs:
        assert fun(z).tobytes() == (w * (predict(c, z) - y)).tobytes()
        assert jac(z).tobytes() == (w[:, None] * model_jac(c, z)).tobytes()
    shared = ts._ModelTermsCache(c)
    sse, res = ts._fit_full(c, y, w, r02_ols["starts"], cache=shared)
    ref_sse, ref_res = _ref_fit_full(c, y, w, r02_ols["starts"])
    assert sse == ref_sse
    assert res.x.tobytes() == ref_res.x.tobytes()


# --------------------------------------------------------------------------- #
# 4-6: full / restricted fits and algebraic starts
# --------------------------------------------------------------------------- #

def test_fit_full_and_fit_two_stage_match_reference_bitwise(r02_ols, monkeypatch):
    c, y, w, starts = r02_ols["c"], r02_ols["y"], r02_ols["w"], r02_ols["starts"]
    counts = {"calls": 0, "nfev": 0}
    orig = ts.least_squares

    def wrapper(*args, **kwargs):
        counts["calls"] += 1
        r = orig(*args, **kwargs)
        counts["nfev"] += int(r.nfev)
        return r

    monkeypatch.setattr(ts, "least_squares", wrapper)
    sse, res = _fit_full(c, y, w, starts)
    ref_sse, ref_res = _ref_fit_full(c, y, w, starts)
    assert sse == ref_sse
    assert res.x.tobytes() == ref_res.x.tobytes()
    assert res.fun.tobytes() == ref_res.fun.tobytes()
    assert res.jac.tobytes() == ref_res.jac.tobytes()
    assert res.nfev == ref_res.nfev
    assert res.optimality == ref_res.optimality
    assert counts == {"calls": 2, "nfev": 21}
    fit = fit_two_stage(c, y, w, starts=starts)
    assert fit["sse"] == ref_sse
    assert fit["z"].tobytes() == ref_res.x.tobytes()
    assert fit["nfev"] == ref_res.nfev
    assert fit["success"] == bool(ref_res.success)
    assert fit["optimality"] == float(ref_res.optimality)
    assert fit["jacobian"].tobytes() == (w[:, None] * _ref_model_jac(c, ref_res.x)).tobytes()
    assert fit["fun"].tobytes() == (w * (_ref_predict(c, ref_res.x) - y)).tobytes()


def test_restricted_fit_and_weights_match_reference_bitwise(r02_ols, monkeypatch):
    c, y, w, z_best = r02_ols["c"], r02_ols["y"], r02_ols["w"], r02_ols["z"]
    counts = {"calls": 0, "nfev": 0}
    orig = ts.least_squares

    def wrapper(*args, **kwargs):
        counts["calls"] += 1
        r = orig(*args, **kwargs)
        counts["nfev"] += int(r.nfev)
        return r

    monkeypatch.setattr(ts, "least_squares", wrapper)
    for j, q in ((0, float(np.log(0.4))), (3, 0.0)):
        sse, zfull, ok = _restricted_fit(c, y, w, j, q, z_best)
        ref_sse, ref_z, ref_ok = _ref_restricted_fit(c, y, w, j, q, z_best)
        assert sse == ref_sse
        assert zfull.tobytes() == ref_z.tobytes()
        assert ok == ref_ok
    assert counts == {"calls": 2, "nfev": 11}
    counts["calls"] = counts["nfev"] = 0
    sse_w, z_w, ok_w = _restricted_fit_weights(c, y, w, z_best)
    ref_sse_w, ref_z_w, ref_ok_w = _ref_restricted_fit_weights(c, y, w, z_best)
    assert sse_w == ref_sse_w
    assert z_w.tobytes() == ref_z_w.tobytes()
    assert ok_w == ref_ok_w
    assert counts == {"calls": 1, "nfev": 2}


def test_algebraic_starts_and_full_starts_bitwise_baseline(r02_ols):
    c, y, w = r02_ols["c"], r02_ols["y"], r02_ols["w"]
    alg = _algebraic_starts(c, y, w)
    assert len(alg) == 8
    assert np.allclose(np.array(alg), np.array(BASELINE_ALGEBRAIC_R02), rtol=CLOSED_FORM, atol=MACHINE_EPS_ABS)
    ref_alg = _ref_algebraic_starts(c, y, w)
    assert len(ref_alg) == len(alg)
    for got, want in zip(alg, ref_alg):
        assert got.tobytes() == want.tobytes()
    rng = np.random.default_rng(17)
    cs = np.r_[0.0, np.geomspace(0.02, 25.0, 12)]
    ys = _ref_predict(cs, np.log([0.35, 0.9, 1.7, 0.8])) + rng.normal(0, 0.02, len(cs))
    ws = rng.uniform(0.5, 2.0, len(cs))
    alg_s = _algebraic_starts(cs, ys, ws)
    assert np.allclose(np.array(alg_s), np.array(BASELINE_ALGEBRAIC_SYNTH), rtol=CLOSED_FORM, atol=MACHINE_EPS_ABS)
    ref_alg_s = _ref_algebraic_starts(cs, ys, ws)
    assert len(ref_alg_s) == len(alg_s)
    for got, want in zip(alg_s, ref_alg_s):
        assert got.tobytes() == want.tobytes()
    full = _full_starts(20261202, 16, c, y, w)
    assert len(full) == BASELINE_FULL_STARTS_COUNT
    ref_full = _ref_full_starts(20261202, 16, c, y, w)
    assert len(ref_full) == len(full)
    for got, want in zip(full, ref_full):
        assert np.asarray(got).tobytes() == np.asarray(want).tobytes()
    full_again = _full_starts(20261202, 16, c, y, w)
    assert np.array(full_again).tobytes() == np.array(full).tobytes()


# --------------------------------------------------------------------------- #
# 7-10: profile.py / observation layer
# --------------------------------------------------------------------------- #

def test_optimize_free_packed_equivalence():
    target = np.array([0.30, 5.0])
    theta = {PSI_MAX: 0.25, LOG10_N0: 5.5}
    bounds = DEFAULT_LATENT_BOUNDS
    for fixed, starts in ((PSI_MAX, [{LOG10_N0: 4.5}]), (LOG10_N0, [{PSI_MAX: 0.5}])):
        calls = []

        def objective(vector):
            calls.append(np.array(vector, dtype=float, copy=True))
            return float(np.sum((np.asarray(vector) - target) ** 2))

        value, params, evaluations = _optimize_free(objective, theta, fixed, bounds, starts=starts)
        ref_value, ref_params, ref_evaluations = _ref_optimize_free(
            lambda vector: float(np.sum((np.asarray(vector) - target) ** 2)),
            theta, fixed, bounds, starts=starts,
        )
        assert value == ref_value
        assert params == ref_params
        assert evaluations == ref_evaluations
        assert params[fixed] == theta[fixed]
        fixed_index = LATENT_PARAMETER_NAMES.index(fixed)
        free_name = [name for name in LATENT_PARAMETER_NAMES if name != fixed][0]
        free_index = LATENT_PARAMETER_NAMES.index(free_name)
        lower, upper = bounds[free_name]
        assert calls
        for call in calls:
            assert call[fixed_index] == theta[fixed]
            assert lower <= call[free_index] <= upper
        expected_first = ([theta[fixed], starts[0][free_name]] if fixed_index == 0
                          else [starts[0][free_name], theta[fixed]])
        assert calls[0].tolist() == expected_first


def test_profile_od_layer_baseline():
    x = np.linspace(0.0, 1.0, 25)
    cases = {
        "interior": (x, 0.0827 + 0.2463 * x),
        "baseline_bound": (np.linspace(0.0, 1.0, 50), 0.20 * np.linspace(0.0, 1.0, 50) ** 2),
        "scale_bound": (np.linspace(0.0, 1.0, 30), np.full(30, 0.11)),
    }
    for name, (fx, fy) in cases.items():
        layer = profile_od_layer(fx, fy)
        expected = BASELINE_OD_LAYER[name]
        assert layer.active_constraint == expected["active_constraint"]
        assert layer.observation_count == len(fx)
        assert layer.baseline_od == pytest.approx(expected["baseline_od"], rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
        assert layer.scale_od == pytest.approx(expected["scale_od"], rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
        assert layer.sum_squared_error == pytest.approx(expected["sse"], rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)
        assert layer.root_mean_squared_error == pytest.approx(expected["rmse"], rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)


def test_fit_latent_growth_baseline(latent_fit):
    _parameters, _dataset, fit, _profiles = latent_fit
    expected = BASELINE_LATENT_FIT
    assert fit["status"] == "FIT_COMPLETED"
    assert fit["converged"] is True
    assert fit["parameters"][PSI_MAX] == pytest.approx(expected["parameters"][PSI_MAX], rel=OPTIMIZER_TIGHT)
    assert fit["parameters"][LOG10_N0] == pytest.approx(expected["parameters"][LOG10_N0], rel=OPTIMIZER_TIGHT)
    assert fit["sumSquaredError"] == pytest.approx(expected["sumSquaredError"], rel=OPTIMIZER_TIGHT)
    assert fit["negativeLogLikelihood"] == pytest.approx(expected["negativeLogLikelihood"], rel=OPTIMIZER_TIGHT)
    assert fit["nuisance"]["baselineOd"] == pytest.approx(expected["nuisance"]["baselineOd"], rel=OPTIMIZER_TIGHT)
    assert fit["nuisance"]["scaleOd"] == pytest.approx(expected["nuisance"]["scaleOd"], rel=OPTIMIZER_TIGHT)
    assert fit["nuisance"]["activeConstraint"] == expected["nuisance"]["activeConstraint"]
    assert fit["metrics"]["macroRmse"] == pytest.approx(expected["macroRmse"], rel=OPTIMIZER_TIGHT)


def test_profile_latent_model_baseline(latent_fit):
    _parameters, _dataset, _fit, profiles = latent_fit
    expected = BASELINE_LATENT_PROFILE
    assert profiles["status"] == expected["status"]
    for name in LATENT_PARAMETER_NAMES:
        got = profiles["parameters"][name]
        want = expected["parameters"][name]
        assert got["status"] == want["status"]
        assert got["identifiability"]["status"] == want["identifiability"]
        for key in ("profileCompatibleRange95", "gridOnlyRange95"):
            assert got[key]["lower"] == pytest.approx(want[key]["lower"], rel=OPTIMIZER_TIGHT)
            assert got[key]["upper"] == pytest.approx(want[key]["upper"], rel=OPTIMIZER_TIGHT)


# --------------------------------------------------------------------------- #
# 11-13: analyze default output, strict JSON, least_squares counts
# --------------------------------------------------------------------------- #

def test_analyze_r02_five_methods_matches_baseline(r02_analysis):
    results, _counts = r02_analysis
    assert set(results) == set(METHODS)
    for method in METHODS:
        r = results[method]
        expected = BASELINE_ANALYZE[method]
        assert r["status"] == expected["status"]
        assert r["residual_df"] == 17
        assert set(r["parameters"]) == set(NAMES)
        assert set(r["profile_intervals"]) == set(NAMES)
        assert set(r["diagnostics"]) == {
            "r_squared", "adjusted_r_squared", "residual_standard_error", "log_likelihood",
            "aic", "bic", "aicc", "lack_of_fit", "influence", "effective_sample_size",
            "weight_ratio", "variance_trend",
        }
        assert set(r["inference"]) == {
            "covariance", "standard_errors_log", "standard_errors", "correlations",
            "correlation_matrix", "jacobian_rank", "jacobian_condition_number", "kkt_violation",
            "hc3_factors", "hksj_factor", "mhk_factor", "hksj_factor_note",
            "hc3_standard_errors", "robust_standard_errors", "leverage", "studentized_residuals",
        }
        assert r["sse"] == pytest.approx(expected["sse"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        for name in NAMES:
            assert r["parameters"][name] == pytest.approx(expected["parameters"][name], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
            iv = r["profile_intervals"][name]
            assert iv["low_at_bound"] is False and iv["high_at_bound"] is False
            assert iv["low"] == pytest.approx(expected["profile_intervals"][name]["low"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
            assert iv["high"] == pytest.approx(expected["profile_intervals"][name]["high"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
            assert iv["threshold"] == pytest.approx(r["delta_nll_threshold"], rel=CLOSED_FORM)
        for key in ("q_statistic", "i_squared", "tau2_dl", "tau2_reml"):
            assert r["heterogeneity"][key] == pytest.approx(expected["heterogeneity"][key], rel=OPTIMIZER, abs=BOUNDARY_ABS)
        for key in ("r_squared", "residual_standard_error", "aic", "bic"):
            assert r["diagnostics"][key] == pytest.approx(expected["diagnostics"][key], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        inf = r["inference"]
        assert inf["jacobian_rank"] == expected["inference"]["jacobian_rank"]
        assert inf["jacobian_condition_number"] == pytest.approx(
            expected["inference"]["jacobian_condition_number"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        assert inf["kkt_violation"] == pytest.approx(expected["inference"]["kkt_violation"], rel=OPTIMIZER, abs=NUMERICAL)
        assert inf["hksj_factor"] == pytest.approx(expected["inference"]["hksj_factor"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        assert inf["mhk_factor"] == inf["hksj_factor"]
        for name in NAMES:
            assert inf["hc3_factors"][name] == pytest.approx(
                expected["inference"]["hc3_factors"][name], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        assert r["boundary"] == {name: False for name in NAMES}
        assert r["restarts"] == 0
        assert r["initial_sse"] == pytest.approx(r["sse"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        assert r["shrinkage"] == pytest.approx(expected["shrinkage"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        assert len(r["weights"]) == 21
        assert all(np.isfinite(r["weights"])) and all(w > 0 for w in r["weights"])
        if method == "OLS":
            assert r["weights"] == [1.0] * 21
        if method == "adaptive":
            assert len(set(r["weights"])) == 1
        for name in NAMES:
            riv = r["robust_profile_intervals"][name]
            assert riv["low_at_bound"] is False and riv["high_at_bound"] is False
            assert riv["low"] < riv["high"] and riv["threshold"] > 0
            fw = r["familywise_profile_intervals"][name]
            assert set(fw) == {"bonferroni", "scheffe"}
            for label in ("bonferroni", "scheffe"):
                assert fw[label]["low"] < fw[label]["high"] and fw[label]["threshold"] > 0
            assert len(r["profiles"][name]) == 10
        sd = r["stage_one_diagnostics"]
        assert sd["groups"] == 21
        assert set(sd) == {
            "groups", "max_abs_lag1_autocorrelation", "max_hc3_ratio", "median_durbin_watson",
            "median_hc3_ratio", "median_lag1_autocorrelation", "min_curvature_p_value",
            "n_curvature_flags", "n_repeated_minimum", "note", "repeated_minimum_groups",
        }


def test_analyze_r02_strict_json(r02_analysis):
    results, _counts = r02_analysis
    for method, r in results.items():
        text = json.dumps(r, allow_nan=False)
        assert "NaN" not in text and "Infinity" not in text
        assert json.loads(text) == r
        json.dumps(r, sort_keys=True, separators=(",", ":"), allow_nan=False)


def test_analyze_least_squares_call_counts_unchanged(r02_analysis):
    _results, counts = r02_analysis
    for method in METHODS:
        expected = BASELINE_ANALYZE[method]
        got = counts[method]
        assert got["ls_calls"] == pytest.approx(expected["ls_calls"], rel=0.12, abs=4)
        assert got["ls_nfev"] == pytest.approx(expected["ls_nfev"], rel=0.25, abs=20)
        assert got["ms_calls"] == pytest.approx(expected["ms_calls"], rel=0.0, abs=4)
        assert got["ms_nfev"] == pytest.approx(expected["ms_nfev"], rel=0.5, abs=16)


# --------------------------------------------------------------------------- #
# 15-19: stage_one, cache plans/store/cross-c, zero-c warnings, box bounds, pinned SHA
# --------------------------------------------------------------------------- #

def test_stage_one_matches_reference_bitwise(r02_rows):
    got = stage_one(r02_rows)
    want = _ref_stage_one(r02_rows)
    assert len(got) == len(want) == 21
    for g, w in zip(got, want):
        assert set(g) == set(w)
        for key in g:
            if isinstance(g[key], float):
                assert np.float64(g[key]).tobytes() == np.float64(w[key]).tobytes(), (g["group"], key)
            else:
                assert g[key] == w[key], (g["group"], key)
    rows = []
    for i, c in enumerate([0.0, 0.1, 0.3, 1.0, 3.0, 10.0]):
        m = 3 if i % 2 == 0 else 4
        for j in range(m):
            rows.append({
                "group": f"g{i}", "concentration_mg_l": repr(c), "time_h": repr(float(j)),
                "log10_cfu_ml": repr(0.5 + 0.1 * j + 0.01 * i), "censoring": "none",
            })
    got = stage_one(rows)
    want = _ref_stage_one(rows)
    assert len(got) == len(want) == 6
    for g, w in zip(got, want):
        for key in g:
            if isinstance(g[key], float):
                assert np.float64(g[key]).tobytes() == np.float64(w[key]).tobytes(), (g["group"], key)
            else:
                assert g[key] == w[key], (g["group"], key)


def test_model_terms_cache_plans_store_limit_and_cross_c(r02_ols):
    rng = np.random.default_rng(20261229)
    zs = [np.log([0.4, 1.2, 1.4, 1.0]), L.copy(), H.copy(), (L + H) / 2, rng.uniform(L, H)]
    c_plain = np.geomspace(0.03, 30.0, 20)
    c_split = np.r_[0.0, c_plain]
    c_err = np.r_[-1.0, 0.0, c_plain]
    for c in (c_plain, c_split, c_err):
        cache = ts._ModelTermsCache(c)
        with np.errstate(invalid="ignore"):
            for z in zs:
                got = cache.get(z)
                want = ts._predict_terms(c, z)
                for g, w in zip(got, want):
                    if np.isfinite(w).all():
                        assert np.asarray(g).tobytes() == np.asarray(w).tobytes()
                    else:
                        assert np.array_equal(np.asarray(g), np.asarray(w), equal_nan=True)
    store = {}
    cache = ts._ModelTermsCache(c_split, store=store, limit=2)
    for z in zs[:3]:
        cache.get(z)
    assert len(store) == 2
    cache.get(zs[0])
    assert len(store) == 2
    c1, c2 = c_plain, c_split
    y2 = _ref_predict(c2, zs[0])
    w2 = np.ones(len(c2))
    cache1 = ts._ModelTermsCache(c1)
    fun, jac = ts._fit_fun_jac(c2, y2, w2, cache=cache1)
    for z in zs:
        assert fun(z).tobytes() == (w2 * (_ref_predict(c2, z) - y2)).tobytes()
        assert jac(z).tobytes() == (w2[:, None] * _ref_model_jac(c2, z)).tobytes()


def test_predict_model_jac_zero_concentration_no_warnings():
    c = np.r_[0.0, np.geomspace(0.03, 30.0, 20)]
    z = np.log([0.4, 1.2, 1.4, 1.0])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        p = predict(c, z)
        j = model_jac(c, z)
        cache = ts._ModelTermsCache(c)
        cache.get(z)
    assert not [w for w in caught if issubclass(w.category, RuntimeWarning)]
    assert p.tobytes() == _ref_predict(c, z).tobytes()
    assert j.tobytes() == _ref_model_jac(c, z).tobytes()


def test_box_bounds_are_read_dynamically(r02_ols, monkeypatch):
    c, y, w = r02_ols["c"], r02_ols["y"], r02_ols["w"]
    old_L, old_H = ts.L.copy(), ts.H.copy()
    new_L = np.log([.001, .001, .1, .0001])
    new_H = np.log([5, 20, 8, 100])
    try:
        ts.L, ts.H = new_L, new_H
        monkeypatch.setattr(sys.modules[__name__], "L", new_L)
        monkeypatch.setattr(sys.modules[__name__], "H", new_H)
        alg = _algebraic_starts(c, y, w)
        ref_alg = _ref_algebraic_starts(c, y, w)
        assert len(alg) == len(ref_alg)
        for got, want in zip(alg, ref_alg):
            assert got.tobytes() == want.tobytes()
        full = _full_starts(20261202, 16, c, y, w)
        ref_full = _ref_full_starts(20261202, 16, c, y, w)
        assert len(full) == len(ref_full)
        for got, want in zip(full, ref_full):
            assert np.asarray(got).tobytes() == np.asarray(want).tobytes()
        sse, res = _fit_full(c, y, w, [(new_L + new_H) / 2])
        ref_sse, ref_res = _ref_fit_full(c, y, w, [(new_L + new_H) / 2])
        assert sse == ref_sse
        assert res.x.tobytes() == ref_res.x.tobytes()
    finally:
        ts.L, ts.H = old_L, old_H


@pytest.mark.skipif(
    not PINNED_ENV,
    reason="full JSON SHA pinned to macOS arm64 + NumPy 1.26.4 / SciPy 1.13.1",
)
def test_analyze_r02_full_json_sha_pinned(r02_analysis):
    results, _counts = r02_analysis
    for method in METHODS:
        text = json.dumps(results[method], sort_keys=True, allow_nan=False)
        assert hashlib.sha256(text.encode()).hexdigest() == BASELINE_R02_JSON_SHA[method]


@pytest.mark.skipif(
    not PINNED_ENV,
    reason="full JSON SHA pinned to macOS arm64 + NumPy 1.26.4 / SciPy 1.13.1",
)
def test_profile_full_json_sha_pinned(latent_fit):
    _parameters, _dataset, fit, profiles = latent_fit
    fit_text = json.dumps(fit, sort_keys=True, allow_nan=False)
    prof_text = json.dumps(profiles, sort_keys=True, allow_nan=False)
    assert hashlib.sha256(fit_text.encode()).hexdigest() == BASELINE_PROFILE_JSON_SHA["fit"]
    assert hashlib.sha256(prof_text.encode()).hexdigest() == BASELINE_PROFILE_JSON_SHA["profile"]


def test_analyze_r02_key_numbers_cross_platform(r02_analysis):
    """Cross-platform companion to the full-JSON SHA pin.

    Optimizer-derived quantities (parameters, profile intervals, SSE,
    diagnostics, inference factors and heterogeneity) use ``OPTIMIZER``
    (1e-6): paper Table 12 reports maximum relative parameter differences of
    6.2e-6 between independent implementations, and the observed macOS arm64
    vs Linux x86_64 drift on the locked stack is 4.4e-9.  The closed-form
    shrinkage coefficient uses ``CLOSED_FORM`` (1e-12).  Runs on every
    platform and stack; only the byte-level JSON SHA pin is gated by
    ``PINNED_ENV``.
    """
    results, _counts = r02_analysis
    for method in METHODS:
        r = results[method]
        expected = BASELINE_ANALYZE[method]
        assert r["status"] == expected["status"]
        assert r["sse"] == pytest.approx(expected["sse"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        for name in NAMES:
            assert r["parameters"][name] == pytest.approx(expected["parameters"][name], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
            iv = r["profile_intervals"][name]
            assert iv["low"] == pytest.approx(expected["profile_intervals"][name]["low"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
            assert iv["high"] == pytest.approx(expected["profile_intervals"][name]["high"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        for key in ("q_statistic", "i_squared", "tau2_dl", "tau2_reml"):
            # near-zero variance components can sit on the boundary (0 vs ~5e-9),
            # so keep the 1e-8 absolute floor used by the existing baseline test
            assert r["heterogeneity"][key] == pytest.approx(expected["heterogeneity"][key], rel=OPTIMIZER, abs=BOUNDARY_ABS)
        for key in ("r_squared", "residual_standard_error", "aic", "bic"):
            assert r["diagnostics"][key] == pytest.approx(expected["diagnostics"][key], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        inf = r["inference"]
        assert inf["jacobian_rank"] == expected["inference"]["jacobian_rank"]
        assert inf["jacobian_condition_number"] == pytest.approx(
            expected["inference"]["jacobian_condition_number"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        assert inf["hksj_factor"] == pytest.approx(expected["inference"]["hksj_factor"], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        for name in NAMES:
            assert inf["hc3_factors"][name] == pytest.approx(
                expected["inference"]["hc3_factors"][name], rel=OPTIMIZER, abs=MACHINE_EPS_ABS)
        assert r["shrinkage"] == pytest.approx(expected["shrinkage"], rel=CLOSED_FORM, abs=MACHINE_EPS_ABS)


def test_profile_key_numbers_cross_platform(latent_fit):
    """Cross-platform companion to the full-JSON SHA pin.

    All numeric quantities here are optimizer-derived (fit parameters, SSE,
    negative log-likelihood, nuisance parameters, macro RMSE and profile
    intervals), so they use ``OPTIMIZER`` (1e-6; paper Table 12 reports
    maximum inter-implementation parameter differences of 6.2e-6).  Status
    and identifiability labels are exact.  Runs on every platform and stack;
    only the byte-level JSON SHA pin is gated by ``PINNED_ENV``.
    """
    _parameters, _dataset, fit, profiles = latent_fit
    expected_fit = BASELINE_LATENT_FIT
    assert fit["status"] == "FIT_COMPLETED" and fit["converged"] is True
    assert fit["parameters"][PSI_MAX] == pytest.approx(expected_fit["parameters"][PSI_MAX], rel=OPTIMIZER)
    assert fit["parameters"][LOG10_N0] == pytest.approx(expected_fit["parameters"][LOG10_N0], rel=OPTIMIZER)
    assert fit["sumSquaredError"] == pytest.approx(expected_fit["sumSquaredError"], rel=OPTIMIZER)
    assert fit["negativeLogLikelihood"] == pytest.approx(expected_fit["negativeLogLikelihood"], rel=OPTIMIZER)
    assert fit["nuisance"]["baselineOd"] == pytest.approx(expected_fit["nuisance"]["baselineOd"], rel=OPTIMIZER)
    assert fit["nuisance"]["scaleOd"] == pytest.approx(expected_fit["nuisance"]["scaleOd"], rel=OPTIMIZER)
    assert fit["nuisance"]["activeConstraint"] == expected_fit["nuisance"]["activeConstraint"]
    assert fit["metrics"]["macroRmse"] == pytest.approx(expected_fit["macroRmse"], rel=OPTIMIZER)
    expected_profile = BASELINE_LATENT_PROFILE
    assert profiles["status"] == expected_profile["status"]
    for name in LATENT_PARAMETER_NAMES:
        got = profiles["parameters"][name]
        want = expected_profile["parameters"][name]
        assert got["status"] == want["status"]
        assert got["identifiability"]["status"] == want["identifiability"]
        for key in ("profileCompatibleRange95", "gridOnlyRange95"):
            assert got[key]["lower"] == pytest.approx(want[key]["lower"], rel=OPTIMIZER)
            assert got[key]["upper"] == pytest.approx(want[key]["upper"], rel=OPTIMIZER)
