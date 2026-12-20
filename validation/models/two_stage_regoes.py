"""Two-stage regression of independent uncensored log10 CFU trajectories.

Stage one fits a straight line to each independent trajectory (slope ``b_i``,
residual variance ``s_i^2``, slope variance ``v_i = s_i^2 / Sxx_i``,
``df_i = m_i - 2``).  Stage two fits the four-parameter Regoes pharmacodynamic
function (Regoes et al., 2004, Antimicrob. Agents Chemother. 48:3670-3676) to the
slopes by weighted nonlinear least squares.

Methods (``METHODS``):

* ``OLS``          -- equal weights;
* ``WLS``          -- raw inverse-variance weights ``1/sqrt(v_i)``;
* ``fixed``        -- 50/50 shrinkage of ``v_i`` toward its mean;
* ``adaptive``     -- moment-based adaptive shrinkage;
* ``adaptive-eb``  -- design-aware, outlier-robust empirical-Bayes moderation.

``adaptive-eb`` follows the moderated-variance model of Smyth (2004, Stat. Appl.
Genet. Mol. Biol. 3:Article 3; limma ``squeezeVar``/``fitFDist``) and its robust
hyperparameter extension of Phipson et al. (2016, Ann. Appl. Stat. 10:946-963;
limma ``fitFDistRobustly``): ``s_i^2 ~ s0^2 F(df_i, d0)``; the prior scale and
prior degrees of freedom are estimated by winsorized moments of ``log s_i^2``
against a scaled F distribution, outlying variances keep a smaller group-specific
prior df ``df2.shrunk_i``, and the posterior variance
``(df_i s_i^2 + df2.shrunk_i s0^2) / (df_i + df2.shrunk_i)`` is used with the
design-aware scaling ``v*_i = s_post_i^2 / Sxx_i``.

Inference maps the finite-sample ``F(1, n-4)`` reference to the profiled Gaussian
delta-NLL.  It is exact for linear Gaussian regression with fixed weights and
approximate for nonlinear regression and estimated weights.  Two interval families
are reported:

* ``profile_intervals`` -- the connected profile component at the finite-sample F
  threshold, found by continuation from the estimate and refined with Brent's
  method;
* ``robust_profile_intervals`` -- the same profile at the Hartung-Knapp-Sidik-Jonkman
  (HKSJ) scalar threshold inflated by ``max(1, q_HK)``, ``q_HK = sum e_i^2/(1-h_ii) / sum e_i^2``
  (Knapp & Hartung 2003; IntHout et al. 2014).  It is never narrower than the
  model-based interval and widens when weights are misspecified or residual
  heterogeneity is present.  Per-parameter HC3 factors (MacKinnon & White 1985;
  Long & Ervin 2000) are reported as diagnostics in ``inference``.

Additive diagnostics accompany every fit: local covariance, standard errors,
correlations, Jacobian condition number, KKT optimality residual, R^2, AIC/BIC,
pure-error lack-of-fit test (when concentrations are replicated), leave-one-group-
out influence, and heterogeneity statistics (Cochran Q, I^2, DerSimonian-Laird
and rescaled REML tau^2).
"""
from __future__ import annotations

import csv
import numpy as np
from scipy.optimize import brentq, least_squares, minimize_scalar
from scipy.special import digamma, expit, polygamma
from scipy.stats import chi2 as chi2_dist
from scipy.stats import f as f_dist
from scipy.stats import rankdata

from .profile import finite_sample_threshold

SIGN = np.array([1, -1, 1, 1])
L = np.log([.001, .001, .1, .001])
H = np.log([5, 20, 8, 100])
NAMES = ['psiMax', 'psiMin', 'kappa', 'zMIC']
METHODS = ('OLS', 'WLS', 'fixed', 'adaptive', 'adaptive-eb')

# Optimiser settings shared by the full and restricted fits.
_FIT_KW = dict(max_nfev=1500, ftol=1e-10, xtol=1e-10, gtol=1e-10)
_FULL_STARTS = 16
_PROFILE_TOL = 5e-4
_INTERVAL_TOL = 1e-6


# --------------------------------------------------------------------------- #
# Model, Jacobian, stage one
# --------------------------------------------------------------------------- #

def predict(c, z):
    """Regoes dose-response function at concentrations ``c`` for log-parameters ``z``."""
    a, b, k, m = np.exp(z) * SIGN
    with np.errstate(divide='ignore'):
        q = expit(k * np.log(c / m) - np.log(-b / a))
    return a * (1 - q) + b * q


def predict_params(c, theta):
    """Regoes function for natural-scale parameters ``(psiMax, psiMin, kappa, zMIC)``."""
    theta = np.asarray(theta, float)
    return predict(c, np.log(np.abs(theta)))


def model_jac(c, z):
    """Analytic Jacobian d predict / d z (shape ``len(c) x 4``).

    ``z`` is the log-parameter vector, so column ``j`` is
    ``d predict / d z_j = (d predict / d theta_j) * theta_j`` with
    ``theta = exp(z) * SIGN``.  At ``c = 0`` the terms involving ``log(c/m)`` are
    zero (the dose-response is flat in the concentration-dependent directions).
    """
    a, b, k, m = np.exp(z) * SIGN
    with np.errstate(divide='ignore'):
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


def stage_one(rows):
    """Fit one OLS line per independent trajectory and return the stage-one table."""
    groups = {}
    for row in rows:
        if row['censoring'] != 'none':
            raise ValueError('Only uncensored trajectories are supported')
        try:
            c, t, y = map(float, [row['concentration_mg_l'], row['time_h'], row['log10_cfu_ml']])
        except (TypeError, ValueError):
            raise ValueError('Invalid observation') from None
        if not np.isfinite([c, t, y]).all() or c < 0 or t < 0:
            raise ValueError('Invalid observation')
        groups.setdefault(row['group'], []).append((c, t, y))
    out = []
    for key, items in groups.items():
        c, t, y = np.array(items).T
        m = len(t)
        if m < 3 or len(set(t)) != m or len(set(c)) != 1:
            raise ValueError('Invalid independent trajectory')
        tc = t - t.mean()
        sxx = tc @ tc
        slope = tc @ y / sxx
        residual_variance = float(np.sum((y - y.mean() - slope * tc) ** 2) / (m - 2))
        v = residual_variance / sxx
        out.append(dict(group=key, concentration=float(c[0]), slope=float(slope), variance=v,
                        df=m - 2, sxx=float(sxx), residual_variance=residual_variance))
    if len(out) <= 4 or len({x['concentration'] for x in out}) < 5:
        raise ValueError('Need at least five independent groups and concentrations')
    return out


# --------------------------------------------------------------------------- #
# Variance moderation: Smyth (2004) and Phipson et al. (2016)
# --------------------------------------------------------------------------- #

def _trigamma_inverse(x: float) -> float:
    """Solve ``trigamma(y) = x`` for ``y > 0`` (Newton iteration, as in limma)."""
    x = float(x)
    if not np.isfinite(x) or x <= 0:
        return float('inf')
    if x > 1e7:
        return 1.0 / np.sqrt(x)
    if x < 1e-6:
        return 1.0 / x
    y = 0.5 + 1.0 / x
    for _ in range(100):
        step = (polygamma(1, y) - x) / polygamma(2, y)
        y_new = y - step
        if not np.isfinite(y_new) or y_new <= 0:
            y_new = y / 2.0
        if abs(y_new - y) <= 1e-10 * y:
            return float(y_new)
        y = y_new
    return float(y)


def fit_f_dist(var, df1):
    """Method-of-moments fit of a scaled F distribution (Smyth 2004, ``fitFDist``).

    ``var`` are independent sample variances with ``df1`` degrees of freedom.  Returns
    ``(s0_sq, d0)`` where ``s0_sq`` is the prior scale and ``d0`` the prior degrees of
    freedom (``inf`` when the log-variance dispersion does not exceed the chi-square
    noise, i.e. homogeneous variances, in which case ``s0_sq`` is the pooled variance).
    """
    var = np.asarray(var, float)
    df1 = np.asarray(df1, float)
    if var.size < 3:
        return float(np.mean(var)), float('inf')
    z = np.log(var)
    e = z - digamma(df1 / 2.0) + np.log(df1 / 2.0)
    emean = float(np.mean(e))
    evar = float(np.var(e, ddof=1) - np.mean(polygamma(1, df1 / 2.0)))
    if not np.isfinite(evar) or evar <= 0:
        total = float(np.sum(df1))
        pooled = float(np.sum(df1 * var) / total) if total > 0 else float(np.mean(var))
        return pooled, float('inf')
    d0 = 2.0 * _trigamma_inverse(evar)
    if not np.isfinite(d0) or d0 <= 0:
        total = float(np.sum(df1))
        pooled = float(np.sum(df1 * var) / total) if total > 0 else float(np.mean(var))
        return pooled, float('inf')
    s0_sq = float(np.exp(emean + digamma(d0 / 2.0) - np.log(d0 / 2.0)))
    return s0_sq, float(d0)


# 128-node Gauss-Legendre rule on [0, 1], matching limma's gauss.quad.prob(128).
_GL_X, _GL_W = np.polynomial.legendre.leggauss(128)
_GL_NODES = 0.5 * (_GL_X + 1.0)
_GL_WEIGHTS = 0.5 * _GL_W


def _f_cdf(x, d1, d2):
    """CDF of F(d1, d2); ``d2 = inf`` is the scaled chi-square limit."""
    x = np.asarray(x, float)
    if not np.isfinite(d2) or d2 > 1e12:
        return chi2_dist.cdf(d1 * x, d1)
    return f_dist.cdf(x, d1, d2)


def _f_ppf(p, d1, d2):
    if not np.isfinite(d2) or d2 > 1e12:
        return chi2_dist.ppf(p, d1) / d1
    return f_dist.ppf(p, d1, d2)


def _winsorized_moments(df1, df2, tail_p):
    """Mean and variance of log F(df1, df2) winsorized at ``tail_p`` (limma)."""
    if not np.isfinite(df2) or df2 > 1e12:
        df2 = np.inf
    p_lo, p_hi = tail_p[0], 1.0 - tail_p[1]
    fq = _f_ppf(np.array([p_lo, p_hi]), df1, df2)
    zq = np.log(fq)
    q = fq / (1.0 + fq)
    nodes = q[0] + (q[1] - q[0]) * _GL_NODES
    fnodes = nodes / (1.0 - nodes)
    znodes = np.log(fnodes)
    if np.isinf(df2):
        dens = chi2_dist.pdf(df1 * fnodes, df1) * df1 / (1.0 - nodes) ** 2
    else:
        dens = f_dist.pdf(fnodes, df1, df2) / (1.0 - nodes) ** 2
    q21 = q[1] - q[0]
    mean = q21 * np.sum(_GL_WEIGHTS * dens * znodes) + np.sum(zq * tail_p)
    var = q21 * np.sum(_GL_WEIGHTS * dens * (znodes - mean) ** 2) + np.sum((zq - mean) ** 2 * tail_p)
    return float(mean), float(var)


def _fit_f_dist_robustly_equal(x, df1, winsor_tail_p, nonrobust=None):
    """Core of limma ``fitFDistRobustly`` for equal residual df."""
    n = len(x)
    nr_s0, nr_d0 = fit_f_dist(x, df1) if nonrobust is None else nonrobust
    prob = [winsor_tail_p[0], 1.0 - winsor_tail_p[1]]
    if all(p < 1.0 / n for p in winsor_tail_p):
        return dict(scale=nr_s0, df2=nr_d0, df2_shrunk=np.full(n, nr_d0),
                    tail_p_value=np.ones(n), prob_outlier=np.zeros(n), df2_outlier=nr_d0)
    z = np.log(x)
    k = int(np.floor(n * winsor_tail_p[1]))
    zsort = np.sort(z)
    ztrend = float(np.mean(zsort[k:n - k])) if n - 2 * k > 0 else float(np.mean(z))
    zresid = z - ztrend
    zrq = np.quantile(zresid, prob)
    zwins = np.clip(zresid, zrq[0], zrq[1])
    zwmean = float(np.mean(zwins))
    zwvar = float(np.mean((zwins - zwmean) ** 2) * n / (n - 1))
    mom_inf = _winsorized_moments(float(df1[0]), np.inf, winsor_tail_p)
    funval_inf = (np.log(zwvar / mom_inf[1]) if (mom_inf[1] > 0 and zwvar > 0) else -np.inf)
    if funval_inf <= 0:
        df2 = np.inf
        ztrendcorrected = ztrend + zwmean - mom_inf[0]
        s20 = float(np.exp(ztrendcorrected))
        fstat = np.exp(z - ztrendcorrected)
        tail_p = chi2_dist.sf(fstat * df1, df=df1)
        ranks = rankdata(fstat)
        empirical = (n - ranks + 0.5) / n
        prob_not = np.minimum(tail_p / empirical, 1.0)
        df2_shrunk = np.full(n, df2)
        outlier = prob_not < 1.0
        if np.any(outlier):
            df2_shrunk[outlier] = prob_not[outlier] * (n * float(df1[0]))
            order = np.argsort(tail_p, kind='stable')
            df2_shrunk[order] = np.maximum.accumulate(df2_shrunk[order])
        return dict(scale=s20, df2=df2, df2_shrunk=df2_shrunk, tail_p_value=tail_p,
                    prob_outlier=1.0 - prob_not, df2_outlier=df2)
    if np.isinf(nr_d0):
        return dict(scale=nr_s0, df2=nr_d0, df2_shrunk=np.full(n, nr_d0),
                    tail_p_value=np.ones(n), prob_outlier=np.zeros(n), df2_outlier=nr_d0)

    def fun(par):
        d2 = par / (1.0 - par)
        mom = _winsorized_moments(float(df1[0]), d2, winsor_tail_p)
        return np.log(zwvar / mom[1])

    rbx = nr_d0 / (1.0 + nr_d0)
    funval_low = fun(rbx)
    if funval_low >= 0:
        df2 = nr_d0
    else:
        upper = 1.0 - 1e-13
        f_hi = fun(upper)
        if not f_hi > 0:
            upper = 1.0 - 1e-9
            f_hi = fun(upper)
        if f_hi > 0:
            u = brentq(fun, rbx, upper, xtol=1e-12, rtol=1e-12)
        else:
            u = rbx
        df2 = u / (1.0 - u)
    mom = _winsorized_moments(float(df1[0]), df2, winsor_tail_p)
    ztrendcorrected = ztrend + zwmean - mom[0]
    s20 = float(np.exp(ztrendcorrected))
    fstat = np.exp(z - ztrendcorrected)
    log_tail = f_dist.logsf(fstat, df1, df2)
    tail_p = np.exp(log_tail)
    ranks = rankdata(fstat)
    log_emp = np.log(n - ranks + 0.5) - np.log(n)
    log_pnot = np.minimum(log_tail - log_emp, 0.0)
    pnot = np.exp(log_pnot)
    pout = -np.expm1(log_pnot)
    if np.any(log_pnot < 0):
        min_log = float(np.min(log_tail))
        if min_log == -np.inf:
            df2_outlier = 0.0
            df2_shrunk = pnot * df2
        else:
            df2_outlier = np.log(0.5) / min_log * df2
            new_log = float(f_dist.logsf(np.max(fstat), df1[0], df2_outlier))
            df2_outlier = np.log(0.5) / new_log * df2_outlier
            df2_shrunk = pnot * df2 + pout * df2_outlier
        order = np.argsort(log_tail, kind='stable')
        ordered = df2_shrunk[order]
        running = np.cumsum(ordered) / np.arange(1, n + 1)
        imin = int(np.argmin(running))
        ordered[:imin + 1] = running[imin]
        df2_shrunk[order] = np.maximum.accumulate(ordered)
    else:
        df2_outlier = df2
        df2_shrunk = np.full(n, df2)
    return dict(scale=s20, df2=float(df2), df2_shrunk=df2_shrunk, tail_p_value=tail_p,
                prob_outlier=pout, df2_outlier=float(df2_outlier))


def fit_f_dist_robustly(var, df1, winsor_tail_p=(0.05, 0.1)):
    """Robust hyperparameter estimation for ``s_i^2 ~ s0^2 F(df_i, d0)``.

    Python port of limma's ``fitFDistRobustly`` (Phipson et al. 2016).  Returns a
    dict with ``scale`` (s0^2), ``df2`` (estimated prior df, ``inf`` when the
    winsorized dispersion does not exceed chi-square noise), ``df2_shrunk`` (per-
    group prior df used by ``squeezeVar(robust=TRUE)``; outliers keep a smaller
    df), ``prob_outlier`` and ``tail_p_value``.

    Unequal ``df1`` are mapped to the maximum df by the F-quantile transform, as
    in limma.  The result matches limma 4.0.1 ``fitFDistRobustly`` to ~1e-9 or
    better on the regression fixtures (see research-audit/check_limma_robust.R).
    """
    x = np.asarray(var, float)
    df1 = np.asarray(df1, float)
    n = len(x)
    if n < 2:
        return dict(scale=float('nan'), df2=float('nan'), df2_shrunk=np.full(n, np.nan),
                    tail_p_value=np.full(n, np.nan), prob_outlier=np.full(n, np.nan), df2_outlier=float('nan'))
    if df1.ndim == 0 or len(df1) == 1:
        df1 = np.full(n, float(df1 if df1.ndim == 0 else df1[0]))
    ok = np.isfinite(x) & (x > 0) & np.isfinite(df1) & (df1 > 1e-6)
    if not ok.all():
        # mirror limma: non-finite entries keep df2 as prior df
        good = fit_f_dist_robustly(x[ok], df1[ok], winsor_tail_p)
        shrunk = np.full(n, good['df2'], float)
        shrunk[ok] = good['df2_shrunk']
        return dict(scale=good['scale'], df2=good['df2'], df2_shrunk=shrunk,
                    tail_p_value=np.where(ok, good['tail_p_value'][:n] if len(good['tail_p_value']) == n else np.nan, np.nan),
                    prob_outlier=np.where(ok, good['prob_outlier'][:n] if len(good['prob_outlier']) == n else np.nan, np.nan),
                    df2_outlier=good['df2_outlier'])
    if n == 2:
        s0, d0 = fit_f_dist(x, df1)
        return dict(scale=s0, df2=d0, df2_shrunk=np.full(n, d0), tail_p_value=np.ones(n),
                    prob_outlier=np.zeros(n), df2_outlier=d0)
    nr_s0, nr_d0 = fit_f_dist(x, df1)
    if all(p < 1.0 / n for p in winsor_tail_p):
        return dict(scale=nr_s0, df2=nr_d0, df2_shrunk=np.full(n, nr_d0),
                    tail_p_value=np.ones(n), prob_outlier=np.zeros(n), df2_outlier=nr_d0)
    if len(df1) > 1 and float(np.max(df1)) - float(np.min(df1)) > 1e-14:
        df1max = float(np.max(df1))
        low = df1 < (df1max - 1e-14)
        f = x[low] / nr_s0
        if np.isfinite(nr_d0) and nr_d0 <= 1e12:
            logsf = f_dist.logsf(f, df1[low], nr_d0)
            logcdf = f_dist.logcdf(f, df1[low], nr_d0)
            up = logsf < logcdf
            ff = np.empty_like(f)
            if np.any(up):
                ff[up] = f_dist.isf(np.exp(np.maximum(logsf[up], -700.0)), df1max, nr_d0)
            if np.any(~up):
                ff[~up] = f_dist.ppf(np.exp(np.maximum(logcdf[~up], -700.0)), df1max, nr_d0)
        else:
            logsf = chi2_dist.logsf(f * df1[low], df1[low])
            logcdf = chi2_dist.logcdf(f * df1[low], df1[low])
            up = logsf < logcdf
            ff = np.empty_like(f)
            if np.any(up):
                ff[up] = chi2_dist.isf(np.exp(np.maximum(logsf[up], -700.0)), df1max) / df1max
            if np.any(~up):
                ff[~up] = chi2_dist.ppf(np.exp(np.maximum(logcdf[~up], -700.0)), df1max) / df1max
        x = x.copy()
        x[low] = ff * nr_s0
        df1 = np.full(n, df1max)
    m = float(np.median(x))
    if m <= 0:
        raise ValueError('Variances are mostly <= 0')
    tiny = x < m * 1e-12
    if np.any(tiny):
        x = x.copy()
        x[tiny] = m * 1e-12
    return _fit_f_dist_robustly_equal(x, df1, winsor_tail_p, nonrobust=(nr_s0, nr_d0))


def _adaptive_eb_full(groups, robust=True, winsor_tail_p=(0.05, 0.1)):
    """Return weights and hyperparameters for ``adaptive-eb``.

    Returns ``(w, lam, prior_df, prior_variance, extras)``.  ``lam`` is the mean
    group-specific shrinkage ``mean(df2_shrunk) / (mean(df) + mean(df2_shrunk))``
    (1 when the prior df is infinite everywhere).
    """
    v = np.array([x['variance'] for x in groups], float)
    df = np.array([x['df'] for x in groups], float)
    sxx = np.array([float(x.get('sxx', 1.0)) for x in groups], float)
    s2 = v * sxx
    s0_sq, d0 = fit_f_dist(s2, df)
    df2_group = np.full(len(s2), d0)
    prob_outlier = np.zeros(len(s2))
    robust_used = False
    if robust:
        fit = fit_f_dist_robustly(s2, df, winsor_tail_p)
        po = np.asarray(fit['prob_outlier'], float)
        prob_outlier = np.where(np.isfinite(po), po, 0.0)
        # Guarded robust EB: outlying variances (Phipson et al. 2016) are used only
        # when at least one group is flagged (prob_outlier >= 0.5); otherwise the
        # fit reduces exactly to the non-robust Smyth (2004) hyperparameters.
        if float(np.max(prob_outlier)) >= 0.5:
            s0_sq, d0, df2_group = fit['scale'], fit['df2'], fit['df2_shrunk']
            robust_used = True
    finite = np.isfinite(df2_group)
    if not finite.any():
        post = np.full(len(s2), s0_sq)
        lam = 1.0
    else:
        d_eff = np.where(finite, np.minimum(df2_group, 1e12), 0.0)
        post = np.where(finite, (df * s2 + d_eff * s0_sq) / (df + d_eff), s0_sq)
        lam = float(np.mean(d_eff) / (np.mean(df) + np.mean(d_eff)))
        lam = min(max(lam, 0.0), 1.0)
    w = 1.0 / np.sqrt(post / sxx)
    extras = dict(prior_df_group=[None if not np.isfinite(x) else float(x) for x in df2_group],
                  outlier_probability=[float(x) for x in np.asarray(prob_outlier, float)],
                  post_variance=[float(x) for x in post], robust_used=robust_used)
    return w, lam, (None if not np.isfinite(d0) else float(d0)), float(s0_sq), extras


def _adaptive_eb(groups):
    """Return ``(weights, shrinkage, prior_df, prior_variance)`` for ``adaptive-eb``."""
    w, lam, prior_df, prior_variance, _ = _adaptive_eb_full(groups)
    return w, lam, prior_df, prior_variance


def weights(groups, method):
    """Stage-two weights and shrinkage coefficient for ``method``.

    Returns ``(w, lam)`` with ``w`` the positive weight vector (``w_i = 1/sd``) and
    ``lam`` the scalar shrinkage coefficient in ``[0, 1]`` (``1`` means fully
    pooled).  For ``adaptive-eb``, ``lam = mean(df2_shrunk) / (mean(df) + mean(df2_shrunk))``.
    """
    v = np.array([x['variance'] for x in groups]); df = np.array([x['df'] for x in groups]); n = len(v)
    if method not in METHODS:
        raise ValueError('Unknown method')
    if method == 'OLS':
        return np.ones(n), 0.
    if not np.isfinite(v).all() or np.any(v <= 0):
        raise ValueError('Positive estimated variances required for weighted fitting')
    if method == 'adaptive-eb':
        w, lam, _, _ = _adaptive_eb(groups)
        return w, lam
    d = np.sum((v - v.mean()) ** 2); noise = np.sum(2 * v * v / (df + 2))
    lam = 0. if method == 'WLS' else .5 if method == 'fixed' else float(np.clip((1 - 1 / n) * noise / d, 0, 1)) if d > 0 else 1.
    return 1 / np.sqrt((1 - lam) * v + lam * v.mean()), lam


# --------------------------------------------------------------------------- #
# Fitting core
# --------------------------------------------------------------------------- #

def _sobol_starts(n_starts, seed):
    """Deterministic low-discrepancy starts inside the log-parameter box."""
    from scipy.stats import qmc
    power = int(np.ceil(np.log2(max(n_starts, 2))))
    sampler = qmc.Sobol(d=4, scramble=True, seed=int(seed) % (2 ** 32))
    points = sampler.random_base2(power)[:n_starts]
    return L + points * (H - L)


def _full_starts(seed, n_starts=_FULL_STARTS):
    mid = (L + H) / 2
    rng = np.random.default_rng(int(seed) % (2 ** 32))
    base = [mid, *list(_sobol_starts(max(n_starts - 1, 1), seed))]
    return base[:max(n_starts, 2)] + list(rng.uniform(L, H, (2, 4)))


def _fit_full(c, y, w, starts):
    """Multi-start bounded WLS fit; returns ``(sse, result)`` of the best run."""
    def fun(z):
        return w * (predict(c, z) - y)

    def jac(z):
        return w[:, None] * model_jac(c, z)

    best = None
    for s in starts:
        r = least_squares(fun, np.clip(s, L, H), jac=jac, bounds=(L, H), **_FIT_KW)
        val = float(r.fun @ r.fun)
        if np.isfinite(val) and (best is None or val < best[0]):
            best = (val, r)
    return best


def _restricted_fit(c, y, w, j, q, start):
    """Fit the model with log-parameter ``z_j`` fixed at ``q``; warm-started at ``start``."""
    mask = np.arange(4) != j

    def fun(z):
        return w * (predict(c, z) - y)

    def jac(z):
        return w[:, None] * model_jac(c, z)

    def full(a):
        z = start.copy()
        z[j] = q
        z[mask] = a
        return z

    r = least_squares(lambda a: fun(full(a)), np.clip(start[mask], L[mask], H[mask]),
                      jac=lambda a: jac(full(a))[:, mask], bounds=(L[mask], H[mask]), **_FIT_KW)
    return float(r.fun @ r.fun), full(r.x), bool(r.success)


def fit_two_stage(c, y, w, starts=None, seed=20261202, n_starts=None):
    """Public stage-two WLS fit shared by ``analyze`` and the simulation scripts.

    Returns a dict with the log-parameter optimum ``z``, weighted ``sse``,
    ``success``, scipy's scaled first-order ``optimality``, ``nfev``, the weighted
    ``jacobian`` and weighted residual vector ``fun``.  Returns ``None`` when every
    start fails.
    """
    c = np.asarray(c, float)
    y = np.asarray(y, float)
    w = np.asarray(w, float)
    if starts is None:
        starts = _full_starts(seed, n_starts or _FULL_STARTS)
    best = _fit_full(c, y, w, starts)
    if best is None:
        return None
    sse, r = best
    return dict(z=r.x, sse=float(sse), success=bool(r.success), optimality=float(r.optimality),
                nfev=int(r.nfev), jacobian=w[:, None] * model_jac(c, r.x), fun=w * (predict(c, r.x) - y))


def profile_f_statistics(c, y, w, z_best, sse_best, z0):
    """Finite-sample profile F statistics for H0: theta_j = theta0_j (j = 0..3).

    ``F_j = (n - 4) * (SSE_restricted(z0_j) - SSE_best) / SSE_best``.  Each restricted
    fit is attempted from the optimum and from the box midpoint; the lower SSE wins.
    Returns ``(F, ok)`` arrays of length four.
    """
    c = np.asarray(c, float)
    y = np.asarray(y, float)
    w = np.asarray(w, float)
    n = len(y)
    df = n - 4
    out = np.zeros(4)
    ok = np.ones(4, bool)
    mid = (L + H) / 2
    for j in range(4):
        best_sse, best_ok = np.inf, False
        for start in (np.asarray(z_best, float), mid):
            sse_j, _, success = _restricted_fit(c, y, w, j, float(z0[j]), start)
            if success and np.isfinite(sse_j) and sse_j < best_sse:
                best_sse, best_ok = sse_j, True
        if not best_ok or sse_best <= 0:
            out[j] = np.inf
            ok[j] = False
        else:
            out[j] = df * max(best_sse / sse_best - 1.0, 0.0)
    return out, ok


def _kkt_violation(c, y, w, z):
    """Max projected-gradient violation of the first-order optimality conditions."""
    r = w * (predict(c, z) - y)
    g = (w[:, None] * model_jac(c, z)).T @ r
    scale = max(1.0, float(np.linalg.norm(g, ord=np.inf)))
    viol = 0.0
    for j in range(4):
        if z[j] <= L[j] + 1e-9:
            viol = max(viol, max(0.0, -g[j]))
        elif z[j] >= H[j] - 1e-9:
            viol = max(viol, max(0.0, g[j]))
        else:
            viol = max(viol, abs(g[j]))
    return viol / scale


# --------------------------------------------------------------------------- #
# Inference and diagnostics
# --------------------------------------------------------------------------- #

def _robust_factors(c, y, w, z, sse):
    """HC3 per-parameter variance-inflation factors and the scalar HKSJ factor.

    With ``J = w * d predict / d z``, ``e = w * (predict - y)`` and leverages
    ``h_ii = diag(J (J'J)^-1 J')``:

    * ``q_j = Var_HC3(z_j) / (s^2 (J'J)^-1_jj)`` with the HC3 sandwich
      ``(J'J)^-1 J' diag(e_i^2 / (1 - h_ii)^2) J (J'J)^-1`` (MacKinnon & White 1985;
      Long & Ervin 2000);
    * ``q_hk = sum_i e_i^2 / (1 - h_ii) / sum_i e_i^2``, the scalar Hartung-Knapp
      inflation of the covariance (Knapp & Hartung 2003; IntHout et al. 2014).
    """
    J = w[:, None] * model_jac(c, z)
    e = w * (predict(c, z) - y)
    n = len(y)
    A = J.T @ J
    try:
        Ainv = np.linalg.inv(A)
    except np.linalg.LinAlgError:
        Ainv = np.linalg.pinv(A)
    h = np.einsum('ij,jk,ik->i', J, Ainv, J)
    h = np.clip(h, 0.0, 1.0 - 1e-8)
    meat = J.T @ ((e / (1.0 - h))[:, None] ** 2 * J)
    V = Ainv @ meat @ Ainv
    s2 = sse / max(n - 4, 1)
    v0 = np.diag(Ainv) * s2
    with np.errstate(divide='ignore', invalid='ignore'):
        q = np.where(v0 > 0, np.diag(V) / v0, np.inf)
    hksj = float(np.sum(e * e / (1.0 - h)) / sse) if sse > 0 else np.inf
    return np.where(np.isfinite(q), q, np.inf), hksj


def _hc3_factors(c, y, w, z, sse):
    """Per-parameter HC3 variance-inflation factors relative to the model covariance."""
    return _robust_factors(c, y, w, z, sse)[0]


def _hksj_factor(c, y, w, z, sse):
    """Scalar Hartung-Knapp-Sidik-Jonkman variance inflation factor."""
    return _robust_factors(c, y, w, z, sse)[1]


def _covariance(c, y, w, z, sse):
    """Local covariance, standard errors, correlations and Jacobian conditioning."""
    J = w[:, None] * model_jac(c, z)
    n = len(y)
    s2 = sse / max(n - 4, 1)
    A = J.T @ J
    # column-normalized Jacobian for a scale-free rank / condition diagnostic
    col = np.sqrt(np.clip(np.diag(A), 0.0, None))
    with np.errstate(divide='ignore', invalid='ignore'):
        Jn = np.where(col > 0, J / col, 0.0)
    sv = np.linalg.svd(Jn, compute_uv=False) if np.any(col > 0) else np.zeros(4)
    rank = int(np.sum(sv > (sv[0] if sv.size else 0.0) * 1e-8)) if sv.size and sv[0] > 0 else 0
    cond = float(sv[0] / sv[-1]) if rank == 4 and sv[-1] > 0 else float('inf')
    try:
        Ainv = np.linalg.inv(A) if rank == 4 else np.linalg.pinv(A)
    except np.linalg.LinAlgError:
        Ainv = np.linalg.pinv(A)
    cov_z = s2 * Ainv
    se_z = np.sqrt(np.clip(np.diag(cov_z), 0.0, None))
    theta = np.exp(z) * SIGN
    se_theta = np.abs(theta) * se_z
    denom = np.sqrt(np.clip(np.outer(np.diag(cov_z), np.diag(cov_z)), 0.0, None))
    with np.errstate(divide='ignore', invalid='ignore'):
        corr = np.where(denom > 0, cov_z / denom, 0.0)
    np.fill_diagonal(corr, np.where(se_z > 0, 1.0, 0.0))
    return dict(cov_z=cov_z, se_z=se_z, se_theta=se_theta, corr=corr, rank=rank,
                condition_number=cond, jacobian_norm=float(np.linalg.norm(J)))


def _heterogeneity(c, y, w, z, sse, residual_df):
    """Cochran Q, I^2, and DerSimonian-Laird / rescaled REML tau^2."""
    n = len(y)
    p = 4
    v = 1.0 / (w * w)
    q = float(sse)
    i2 = max(0.0, (q - residual_df) / q) if q > 0 else 0.0
    a = 1.0 / v
    denom = float(np.sum(a) - np.sum(a * a) / np.sum(a))
    tau_dl = max(0.0, (q - residual_df) / denom) if denom > 0 else 0.0
    # REML for tau^2 after rescaling v so that the fitted residual scale is 1
    s2 = sse / max(n - p, 1)
    v_hat = v * s2

    def neg_reml(log_tau2):
        tau2 = float(np.exp(log_tau2))
        wt = 1.0 / np.sqrt(v_hat + tau2)
        sse_t, zt, ok = _restricted_fit_weights(c, y, wt, z)
        if not ok or not np.isfinite(sse_t):
            return 1e12
        J = wt[:, None] * model_jac(c, zt)
        sign, logdet = np.linalg.slogdet(J.T @ J)
        if sign <= 0:
            return 1e12
        return float(np.sum(np.log(v_hat + tau2)) + logdet + sse_t)

    c0 = neg_reml(np.log(1e-12 * max(float(np.median(v_hat)), 1e-300)))
    hi = float(np.log(max(np.var(y) * 50.0, np.max(v_hat) * 50.0, 1e-12)))
    lo = float(np.log(max(float(np.median(v_hat)) * 1e-6, 1e-16)))
    if hi <= lo:
        tau_reml = 0.0
    else:
        res = minimize_scalar(neg_reml, bounds=(lo, hi), method='bounded', options=dict(xatol=1e-3, maxiter=40))
        tau_reml = 0.0 if c0 <= res.fun else float(np.exp(res.x))
    return dict(q_statistic=q, df=int(residual_df),
                p_value=float(chi2_dist.sf(q, residual_df)) if residual_df > 0 else None,
                i_squared=float(i2), tau2_dl=float(tau_dl), tau2_reml=float(tau_reml),
                note='Q equals the weighted SSE; REML uses variances rescaled by the residual scale.')


def _restricted_fit_weights(c, y, w, start):
    """Full fit with given weights, warm-started at ``start``."""
    def fun(z):
        return w * (predict(c, z) - y)

    def jac(z):
        return w[:, None] * model_jac(c, z)

    r = least_squares(fun, np.clip(start, L, H), jac=jac, bounds=(L, H), **_FIT_KW)
    return float(r.fun @ r.fun), r.x, bool(r.success)


def _diagnostics(c, y, w, z, sse, se_theta, names=NAMES):
    """Goodness of fit, pure-error lack-of-fit, influence and weight summary."""
    n = len(y)
    p = 4
    df = max(n - p, 1)
    fitted = predict(c, z)
    r = y - fitted
    # weighted R^2 (weights are precisions)
    prec = w * w
    ybar = float(np.sum(prec * y) / np.sum(prec))
    sst = float(np.sum(prec * (y - ybar) ** 2))
    r2 = 1.0 - sse / sst if sst > 0 else None
    adj = 1.0 - (1.0 - r2) * (n - 1) / df if r2 is not None and df > 0 else None
    sigma = float(np.sqrt(sse / df))
    ll = -0.5 * n * (np.log(2 * np.pi * sse / n) + 1.0)
    aic = float(-2 * ll + 2 * p)
    bic = float(-2 * ll + p * np.log(n))
    # pure-error lack of fit when concentrations are replicated
    lof = dict(status='not_assessable', reason='no_replicated_concentrations')
    conc = np.round(c, 12)
    uniq, inv, counts = np.unique(conc, return_inverse=True, return_counts=True)
    if np.any(counts > 1):
        sse_pure = 0.0
        for g in range(len(uniq)):
            idx = inv == g
            wg = prec[idx]
            ybar_g = float(np.sum(wg * y[idx]) / np.sum(wg))
            sse_pure += float(np.sum(wg * (y[idx] - ybar_g) ** 2))
        df_pure = n - len(uniq)
        df_lof = len(uniq) - p
        if df_pure > 0 and df_lof > 0 and sse_pure > 0:
            sse_lof = max(sse - sse_pure, 0.0)
            fval = (sse_lof / df_lof) / (sse_pure / df_pure)
            lof = dict(status='assessed', sse_pure_error=sse_pure, sse_lack_of_fit=sse_lof,
                       df_pure_error=int(df_pure), df_lack_of_fit=int(df_lof),
                       f_statistic=float(fval), p_value=float(f_dist.sf(fval, df_lof, df_pure)))
        else:
            lof = dict(status='not_assessable', reason='insufficient_residual_df',
                       df_pure_error=int(df_pure), df_lack_of_fit=int(df_lof))
    # leave-one-group-out influence
    theta = np.exp(z) * SIGN
    cooks = np.zeros(n)
    dfb = np.zeros((n, p))
    loo_theta = np.full((n, p), np.nan)
    loo_ok = np.zeros(n, bool)
    J = w[:, None] * model_jac(c, z)
    A = J.T @ J
    for i in range(n):
        keep = np.arange(n) != i
        sse_i, z_i, ok = _restricted_fit_weights(c[keep], y[keep], w[keep], z)
        if not ok or not np.isfinite(sse_i):
            continue
        loo_ok[i] = True
        th_i = np.exp(z_i) * SIGN
        loo_theta[i] = th_i
        dz = z_i - z
        cooks[i] = float(dz @ A @ dz / (p * max(sse / df, 1e-300)))
        dfb[i] = (th_i - theta) / np.where(se_theta > 0, se_theta, np.nan)
    n_ok = int(loo_ok.sum())
    if n_ok:
        ranges = {}
        for j, name in enumerate(names):
            vals = loo_theta[loo_ok, j]
            ranges[name] = [float(np.min(vals)), float(np.max(vals))]
        max_cook = float(np.max(cooks[loo_ok]))
        abs_dfb = np.abs(dfb[loo_ok])
        max_dfb = float(np.nanmax(abs_dfb)) if np.isfinite(abs_dfb).any() else None
        threshold_cook = 4.0 / n
        threshold_dfb = 2.0 / np.sqrt(n)
        flagged = []
        for k, i in enumerate(np.flatnonzero(loo_ok)):
            if cooks[i] > threshold_cook or np.nanmax(abs_dfb[k]) > threshold_dfb:
                flagged.append(dict(index=int(i), group=None, cooks_distance=float(cooks[i]),
                                    max_abs_dfb=float(np.nanmax(abs_dfb[k]))))
        influence = dict(status='assessed' if n_ok == n else 'partial', n_refit=n_ok,
                         max_cooks_distance=max_cook, max_abs_dfb=max_dfb,
                         flagged=flagged, leave_one_out_ranges=ranges,
                         thresholds=dict(cooks=threshold_cook, dfb=threshold_dfb))
    else:
        influence = dict(status='not_assessable', reason='all_leave_one_out_refits_failed',
                         n_refit=0, max_cooks_distance=None, max_abs_dfb=None, flagged=[],
                         leave_one_out_ranges={}, thresholds=dict(cooks=4.0 / n, dfb=2.0 / np.sqrt(n)))
    w2 = prec
    eff_n = float((np.sum(w2) ** 2) / np.sum(w2 * w2)) if np.sum(w2 * w2) > 0 else None
    return dict(r_squared=r2, adjusted_r_squared=adj, residual_standard_error=sigma,
                aic=aic, bic=bic, lack_of_fit=lof, influence=influence,
                effective_sample_size=eff_n,
                weight_ratio=float(np.max(w2) / np.min(w2)) if np.min(w2) > 0 else None)


# --------------------------------------------------------------------------- #
# Profile intervals
# --------------------------------------------------------------------------- #

class _Profile:
    """Cached profile evaluation for one parameter with warm-started continuation."""

    def __init__(self, c, y, w, j, z_best, sse_base, n):
        self.c, self.y, self.w = c, y, w
        self.j = j
        self.z_best = z_best.copy()
        self.sse_base = sse_base
        self.n = n
        self.mask = np.arange(4) != j
        self.cache = {float(z_best[j]): (sse_base, z_best.copy(), True)}
        self.failed = 0

    def eval(self, q):
        q = float(q)
        if q in self.cache:
            return self.cache[q]
        solved = [(k, v[1]) for k, v in self.cache.items() if v[2]]
        start = min(solved, key=lambda kv: abs(kv[0] - q))[1] if solved else self.z_best
        sse, zfull, ok = _restricted_fit(self.c, self.y, self.w, self.j, q, start)
        if not ok or not np.isfinite(sse):
            self.failed += 1
            self.cache[q] = (np.inf, None, False)
        else:
            self.cache[q] = (sse, zfull, True)
        return self.cache[q]

    def delta(self, q):
        sse = self.eval(q)[0]
        if not np.isfinite(sse):
            return np.inf
        return float(self.n / 2.0 * np.log(max(sse / self.sse_base, 1.0)))


def _find_endpoint(profile, threshold, direction, h0):
    """Locate the profile crossing on one side of the estimate.

    Continues outward from the estimate with geometrically growing steps until the
    profile rises above ``threshold``, then refines the bracket with Brent's method.
    Returns ``(q, at_bound, delta)``.
    """
    j = profile.j
    z0 = float(profile.z_best[j])
    bound = H[j] if direction > 0 else L[j]
    span = abs(bound - z0)
    if span <= 0:
        return z0, True, 0.0
    step = min(max(h0, 1e-3), span)
    inside = z0
    d_in = 0.0
    q = z0
    while True:
        q_next = min(H[j], z0 + step) if direction > 0 else max(L[j], z0 - step)
        if q_next == q:
            return bound, True, profile.delta(bound)
        d = profile.delta(q_next)
        if d > threshold:
            outside, d_out = q_next, d
            break
        inside, d_in = q_next, d
        q = q_next
        if abs(q - bound) <= 1e-12:
            return bound, True, d
        step *= 1.6
    # Brent root finding inside the bracket; the profile is smooth near a regular crossing
    lo, hi = (inside, outside) if direction > 0 else (outside, inside)
    g_lo = d_in - threshold
    g_hi = d_out - threshold
    if not (np.isfinite(g_lo) and np.isfinite(g_hi)) or g_lo > 0 or g_hi < 0:
        # non-monotone or failed outer point: fall back to bisection
        a, b = lo, hi
        ga = g_lo
        for _ in range(50):
            m = 0.5 * (a + b)
            gm = profile.delta(m) - threshold
            if gm <= 0:
                a, ga = m, gm
            else:
                b = m
            if abs(b - a) <= _INTERVAL_TOL:
                break
        q_root = 0.5 * (a + b)
    else:
        q_root = brentq(lambda t: profile.delta(t) - threshold, lo, hi,
                        xtol=_INTERVAL_TOL, rtol=1e-9, maxiter=80)
    return float(q_root), False, profile.delta(q_root)


def _profile_intervals(profs, z_best, n, h0_by_param, extra_thresholds=None):
    """Compute profile intervals for all four parameters from prepared profiles.

    ``extra_thresholds`` optionally maps parameter name -> (threshold, label) to
    compute additional crossings (e.g. HC3-inflated thresholds) from the same cache.
    """
    threshold = finite_sample_threshold(n, 4)
    out = {}
    for j, name in enumerate(NAMES):
        prof = profs[j]
        h0 = h0_by_param[j]
        q_lo, lo_bound, d_lo = _find_endpoint(prof, threshold, -1, h0)
        q_hi, hi_bound, d_hi = _find_endpoint(prof, threshold, +1, h0)
        v_lo, v_hi = float(np.exp(q_lo) * SIGN[j]), float(np.exp(q_hi) * SIGN[j])
        if v_lo <= v_hi:
            low_val, high_val, low_b, high_b, dlow, dhigh = v_lo, v_hi, lo_bound, hi_bound, d_lo, d_hi
        else:
            low_val, high_val, low_b, high_b, dlow, dhigh = v_hi, v_lo, hi_bound, lo_bound, d_hi, d_lo
        out[name] = dict(low=low_val, high=high_val, low_at_bound=bool(low_b), high_at_bound=bool(high_b),
                         delta_nll_low=float(dlow), delta_nll_high=float(dhigh),
                         threshold=float(threshold), confidence=0.95, type='profile_F',
                         method='continuation_brent')
        if extra_thresholds and name in extra_thresholds:
            spec = extra_thresholds[name]
            thr, label, q_mult = (spec[0], spec[1], spec[2]) if len(spec) >= 3 else (spec[0], spec[1], 1.0)
            if thr <= threshold + 1e-12:
                copy = dict(out[name])
                copy.update(threshold_factor=1.0, hksj_factor=float(q_mult), type='profile_F_hksj')
                out[name]['robust'] = copy
            else:
                # start from the F-interval endpoint, which is inside the wider threshold
                qa, ba, da = _find_endpoint(prof, thr, -1, max(abs(q_lo - z_best[j]), h0))
                qb, bb, db = _find_endpoint(prof, thr, +1, max(abs(q_hi - z_best[j]), h0))
                va, vb = float(np.exp(qa) * SIGN[j]), float(np.exp(qb) * SIGN[j])
                if va <= vb:
                    lv, hv, lb, hb, dl, dh = va, vb, ba, bb, da, db
                else:
                    lv, hv, lb, hb, dl, dh = vb, va, bb, ba, db, da
                out[name]['robust'] = dict(low=lv, high=hv, low_at_bound=bool(lb), high_at_bound=bool(hb),
                                           delta_nll_low=float(dl), delta_nll_high=float(dh),
                                           threshold=float(thr), threshold_factor=float(thr / threshold),
                                           hksj_factor=float(q_mult),
                                           confidence=0.95, type='profile_F_hksj', method='continuation_brent')
    return out, threshold


# --------------------------------------------------------------------------- #
# Main analysis
# --------------------------------------------------------------------------- #

def analyze(rows, method='OLS', seed=20261202, grid=9, max_restart=3):
    """Run the two-stage analysis with profile intervals and diagnostics.

    The returned dict keeps every R03/R04 key.  Additive keys are:

    * ``robust_profile_intervals`` -- HKSJ-inflated profile intervals (never narrower
      than ``profile_intervals``);
    * ``inference`` -- covariance, standard errors, correlations, Jacobian rank and
      condition number, KKT optimality residual, HKSJ factor, HC3 factors;
    * ``diagnostics`` -- R^2, AIC/BIC, pure-error lack-of-fit, leave-one-group-out
      influence, effective sample size and weight ratio;
    * ``heterogeneity`` -- Cochran Q, I^2, DerSimonian-Laird and rescaled REML tau^2;
    * for ``adaptive-eb``: ``prior_df_group`` and ``outlier_probability`` from the
      robust empirical-Bayes hyperparameter fit.
    """
    groups = stage_one(rows)
    extras = None
    if method == 'adaptive-eb':
        w, lam, prior_df, prior_variance, extras = _adaptive_eb_full(groups)
    else:
        w, lam = weights(groups, method)
        prior_df = prior_variance = None
    c = np.array([g['concentration'] for g in groups]); y = np.array([g['slope'] for g in groups]); n = len(y)
    threshold = finite_sample_threshold(n, 4)

    starts = _full_starts(seed)
    best = _fit_full(c, y, w, starts)
    if best is None:
        return {'status': 'NOT_ASSESSED', 'reason': 'unconstrained_failure'}
    sse_base, r = best
    initial = sse_base
    logs = []; restarts = 0

    profs = None
    for cycle in range(max_restart + 1):
        base = sse_base
        seeds = []; failures = 0
        profs = []
        for j in range(4):
            prof = _Profile(c, y, w, j, r.x, base, n)
            for q in sorted(set([float(q) for q in np.linspace(L[j], H[j], grid)] + [float(r.x[j])])):
                sse_q, zfull, ok = prof.eval(q)
                if not ok:
                    failures += 1
                elif sse_q < base - 1e-8 * max(1.0, base):
                    seeds.append((sse_q, zfull.copy()))
            profs.append(prof)
        logs.append({'cycle': cycle, 'sse': base, 'violations': len(seeds), 'failed_points': failures})
        if not seeds or cycle == max_restart:
            break
        new = _fit_full(c, y, w, [z for _, z in sorted(seeds, key=lambda x: x[0])[:4]])
        if new is None or new[0] >= base - 1e-8 * max(1.0, base):
            break
        sse_base, r = new
        restarts += 1

    status = 'GRID_CONSISTENT' if not seeds and not failures and sse_base > 1e-25 else 'NOT_ASSESSED'

    # diagnostics and inference
    kkt = _kkt_violation(c, y, w, r.x)
    cov = _covariance(c, y, w, r.x, sse_base)
    q_hc3, q_hksj = _robust_factors(c, y, w, r.x, sse_base)
    if status == 'GRID_CONSISTENT':
        het = _heterogeneity(c, y, w, r.x, sse_base, n - 4)
    else:
        het = None
    diag = _diagnostics(c, y, w, r.x, sse_base, cov['se_theta'])

    profiles = {}
    profile_intervals = {}
    robust_intervals = {}
    if status == 'GRID_CONSISTENT':
        for j, name in enumerate(NAMES):
            prof = profs[j]
            points = []
            for q in sorted(set([float(q) for q in np.linspace(L[j], H[j], grid)] + [float(r.x[j])])):
                sse_q, _, ok = prof.eval(q)
                d = float(n / 2.0 * np.log(max(sse_q / sse_base, 1.0))) if ok and np.isfinite(sse_q) else None
                points.append({'value': float(np.exp(q) * SIGN[j]), 'sse': (float(sse_q) if ok and np.isfinite(sse_q) else None),
                               'delta_nll': d, 'grid_compatible': (d <= threshold) if d is not None else None})
            profiles[name] = sorted(points, key=lambda p: p['value'])
        h0 = np.maximum(0.5 * cov['se_z'], 0.01)
        hksj_mult = max(1.0, q_hksj) if np.isfinite(q_hksj) else 1.0
        extra = {name: (float(0.5 * n * np.log1p(hksj_mult * f_dist.ppf(0.95, 1, n - 4) / (n - 4))), 'hksj', hksj_mult)
                 for name in NAMES}
        profile_intervals, threshold = _profile_intervals(profs, r.x, n, h0, extra)
        for name in NAMES:
            robust = profile_intervals[name].pop('robust', None)
            if robust is not None:
                robust_intervals[name] = robust

    inference = dict(
        covariance=[[float(v) for v in row] for row in cov['cov_z']],
        standard_errors_log={name: float(cov['se_z'][j]) for j, name in enumerate(NAMES)},
        standard_errors={name: float(cov['se_theta'][j]) for j, name in enumerate(NAMES)},
        correlations=[{'parameters': [NAMES[a], NAMES[b]], 'correlation': float(cov['corr'][a, b])}
                      for a in range(4) for b in range(a + 1, 4)],
        correlation_matrix=[[float(v) for v in row] for row in cov['corr']],
        jacobian_rank=int(cov['rank']),
        jacobian_condition_number=(float(cov['condition_number']) if np.isfinite(cov['condition_number']) else None),
        kkt_violation=float(kkt),
        hc3_factors={name: (None if not np.isfinite(q_hc3[j]) else float(q_hc3[j])) for j, name in enumerate(NAMES)},
        hksj_factor=(None if not np.isfinite(q_hksj) else float(q_hksj)),
        hc3_standard_errors={name: (None if not np.isfinite(q_hc3[j]) else float(cov['se_theta'][j] * np.sqrt(max(1.0, q_hc3[j]))))
                             for j, name in enumerate(NAMES)},
        robust_standard_errors={name: float(cov['se_theta'][j] * np.sqrt(max(1.0, q_hksj if np.isfinite(q_hksj) else 1.0)))
                                for j, name in enumerate(NAMES)},
    )

    result = dict(status=status, method=method, units='log10 CFU/mL per hour; concentration mg/L',
                  groups=groups, weights=(w * w).tolist(), shrinkage=lam,
                  parameters=dict(zip(NAMES, (np.exp(r.x) * SIGN).tolist())),
                  bounds=dict(zip(NAMES, [[float(min(a, b)), float(max(a, b))] for a, b in zip(np.exp(L) * SIGN, np.exp(H) * SIGN)])),
                  boundary=dict(zip(NAMES, (np.minimum(r.x - L, H - r.x) < 1e-5).tolist())),
                  initial_sse=initial, sse=sse_base, restarts=restarts, cycles=logs,
                  delta_nll_threshold=threshold, residual_df=n - 4, profiles=profiles,
                  profile_intervals=profile_intervals, robust_profile_intervals=robust_intervals,
                  inference=inference, diagnostics=diag, heterogeneity=het,
                  limitations='Profile intervals are connected profile components at the finite-sample F(1, n-4) threshold, conditional on the model, bounds and weights; approximate for nonlinear regression and estimated weights. robust_profile_intervals inflate the threshold by max(1, HKSJ factor) and are never narrower. Independent uncensored linear log10 trajectories required.')
    if method == 'adaptive-eb':
        result['prior_df'] = prior_df
        result['prior_variance'] = prior_variance
        result['prior_df_group'] = extras['prior_df_group']
        result['outlier_probability'] = extras['outlier_probability']
        result['robust_eb'] = extras['robust_used']
    return result


def main():
    import argparse, json
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv'); p.add_argument('--method', choices=METHODS, default='OLS'); p.add_argument('--out', required=True)
    a = p.parse_args()
    with open(a.csv, newline='') as f:
        result = analyze(list(csv.DictReader(f)), a.method)
    with open(a.out, 'w') as f:
        json.dump(result, f, indent=2, allow_nan=False)
    return 0 if result['status'] == 'GRID_CONSISTENT' else 2


if __name__ == '__main__':
    raise SystemExit(main())
