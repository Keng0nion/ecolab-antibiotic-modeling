"""Two-stage regression of independent uncensored log10 CFU trajectories.

Stage one fits a straight line to each independent trajectory (slope ``b_i``,
residual variance ``s_i^2``, slope variance ``v_i = s_i^2 / Sxx_i``,
``df_i = m_i - 2``).  Stage two fits the four-parameter Regoes pharmacodynamic
function (Regoes et al., 2004, Antimicrob. Agents Chemother. 48:3670-3676) to the
slopes by weighted nonlinear least squares.

Methods (``METHODS``):

* ``OLS``          -- equal weights;
* ``WLS``          -- inverse standard-deviation weights ``1/sqrt(v_i)`` (squared weights are inverse variances);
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
* ``robust_profile_intervals`` -- the same profile at a scalar threshold inflated by
  ``max(1, q_HK)``, ``q_HK = sum e_i^2/(1-h_ii) / sum e_i^2``, the leverage-corrected
  modified Hartung-Knapp factor (Rover, Knapp & Friede 2015; the key ``hksj_factor`` is
  kept for backward compatibility and equals ``mhk_factor``).  It is never narrower than
  the model-based interval and widens when weights are misspecified or residual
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
import math
import numpy as np
from scipy.optimize import brentq, least_squares, minimize, minimize_scalar
from scipy.special import digamma, expit, log_ndtr, polygamma, stdtr
from scipy.stats import chi2 as chi2_dist
from scipy.stats import f as f_dist
from scipy.stats import rankdata
from scipy.stats import spearmanr

from .profile import finite_sample_threshold

SIGN = np.array([1, -1, 1, 1])
L = np.log([.001, .001, .1, .0001])
H = np.log([5, 20, 8, 100])
NAMES = ['psiMax', 'psiMin', 'kappa', 'zMIC']
METHODS = ('OLS', 'WLS', 'fixed', 'adaptive', 'adaptive-eb')

# Optimiser settings shared by the full and restricted fits.
_FIT_KW = dict(max_nfev=1500, ftol=1e-10, xtol=1e-10, gtol=1e-10)
_FULL_STARTS = 16
_INTERVAL_TOL = 1e-6
_AT_BOUND_TOL = 1e-5
_NEAR_BOUND_TOL = 0.5
_ONE_SIDED_CONFIDENCE = 0.95
_ONE_SIDED_QUANTILE = 0.90


# --------------------------------------------------------------------------- #
# Model, Jacobian, stage one
# --------------------------------------------------------------------------- #

def _predict_terms(c, z, plan=None):
    """Shared intermediates of ``predict`` and ``model_jac`` for log-parameters ``z``."""
    if plan is None:
        a, b, k, m = np.exp(z) * SIGN
    else:
        ez = np.exp(z)
        a = ez[0]
        b = -ez[1]
        k = ez[2]
        m = ez[3]
    if plan is None or plan[0] == 'errstate':
        with np.errstate(divide='ignore'):
            x = np.log(c / m)
            q = expit(k * x - np.log(-b / a))
    else:
        if plan[0] == 'plain':
            x = np.log(c / m)
        else:
            _, pos_mask, c_pos = plan
            x = np.full(c.shape, -np.inf)
            x[pos_mask] = np.log(c_pos / m)
        q = expit(k * x - np.log(-b / a))
    return a, b, k, x, q, 1 - q


def predict(c, z):
    """Regoes dose-response function at concentrations ``c`` for log-parameters ``z``."""
    a, b, k, x, q, omq = _predict_terms(c, z)
    return a * omq + b * q


def predict_params(c, theta):
    """Regoes function for natural-scale parameters ``(psiMax, psiMin, kappa, zMIC)``."""
    theta = np.asarray(theta, float)
    return predict(c, np.log(np.abs(theta)))


def _jac_from_terms(a, b, k, x, q, omq=None):
    """Jacobian columns from the shared ``predict`` intermediates."""
    if omq is None:
        omq = 1 - q
    v = q * omq
    vx = np.zeros_like(x)
    np.multiply(v, x, out=vx, where=np.isfinite(x))
    ab = a - b
    if x.ndim != 1:
        return np.column_stack([
            a * omq - ab * v,
            b * q + ab * v,
            -ab * k * vx,
            ab * k * v,
        ])
    out = np.empty((np.size(x), 4))
    out[:, 0] = a * omq - ab * v
    out[:, 1] = b * q + ab * v
    out[:, 2] = -ab * k * vx
    out[:, 3] = ab * k * v
    return out


def model_jac(c, z):
    """Analytic Jacobian d predict / d z (shape ``len(c) x 4``).

    ``z`` is the log-parameter vector, so column ``j`` is
    ``d predict / d z_j = (d predict / d theta_j) * theta_j`` with
    ``theta = exp(z) * SIGN``.  At ``c = 0`` the terms involving ``log(c/m)`` are
    zero (the dose-response is flat in the concentration-dependent directions).
    """
    a, b, k, x, q, omq = _predict_terms(c, z)
    return _jac_from_terms(a, b, k, x, q, omq)


def _is_left_censored(row):
    """Return True when a row is flagged as left-censored (detection limit).

    Accepts the documented ``censoring`` column (``left``/``censored``/``lod``/``1``)
    and the ``censored`` 0/1 column of the Foerster (2016) normalised table.
    """
    val = row.get('censoring', 'none')
    if val is not None:
        v = str(val).strip().lower()
        if v in ('left', 'censored', 'lod', '1', 'true', 'yes'):
            return True
        if v not in ('', 'none', '0', 'false', 'no'):
            raise ValueError('Invalid censoring flag')
    cv = row.get('censored', '0')
    if cv is not None:
        c = str(cv).strip().lower()
        if c in ('1', 'true', 'yes'):
            return True
        if c not in ('', '0', 'false', 'no', 'none'):
            raise ValueError('Invalid censoring flag')
    return False


def _tobit_nll_grad(par, t, y, cens, lod):
    """Negative log-likelihood and gradient for left-censored normal regression."""
    a, b, ls = par
    s = np.exp(ls)
    mu = a + b * t
    z = (y - mu) / s
    unc = ~cens
    nll = 0.0
    dmu = np.zeros(len(t))
    if np.any(unc):
        nll += float(np.sum(0.5 * z[unc] ** 2 + ls + 0.5 * np.log(2 * np.pi)))
        dmu[unc] = -z[unc] / s
    if np.any(cens):
        zc = (lod[cens] - mu[cens]) / s
        logcdf = log_ndtr(zc)
        logpdf = -0.5 * zc ** 2 - 0.5 * np.log(2 * np.pi)
        lam = np.exp(logpdf - logcdf)
        nll -= float(np.sum(logcdf))
        dmu[cens] = lam / s
    ga = float(np.sum(dmu))
    gb = float(np.sum(t * dmu))
    gls = 0.0
    if np.any(unc):
        gls += float(np.sum(1.0 - z[unc] ** 2))
    if np.any(cens):
        gls += float(np.sum(lam * zc))
    return nll, np.array([ga, gb, gls])


def _tobit_hessian(par, t, y, cens, lod):
    """Observed information (Hessian of the negative log-likelihood)."""
    a, b, ls = par
    s = np.exp(ls)
    mu = a + b * t
    z = (y - mu) / s
    unc = ~cens
    h = np.zeros((3, 3))
    # accumulate second derivatives of the summed NLL wrt (mu, ls), then chain-rule
    # to (a, b, ls) with dmu/da = 1, dmu/db = t.
    h_mm = np.zeros(len(t)); h_ml = np.zeros(len(t)); h_ll = np.zeros(len(t))
    if np.any(unc):
        zu = z[unc]
        h_mm[unc] = 1.0 / s ** 2
        h_ml[unc] = 2.0 * zu / s
        h_ll[unc] = 2.0 * zu ** 2
    if np.any(cens):
        zc = (lod[cens] - mu[cens]) / s
        logcdf = log_ndtr(zc)
        logpdf = -0.5 * zc ** 2 - 0.5 * np.log(2 * np.pi)
        lam = np.exp(logpdf - logcdf)
        lam_p = -zc * lam - lam ** 2
        h_mm[cens] = (zc * lam + lam ** 2) / s ** 2
        h_ml[cens] = -(lam_p * zc + lam) / s
        h_ll[cens] = -zc * (lam_p * zc + lam)
    tt = np.array([np.ones_like(t), t]).T
    h[:2, :2] = tt.T @ (h_mm[:, None] * tt)
    h[:2, 2] = tt.T @ h_ml
    h[2, :2] = h[:2, 2]
    h[2, 2] = float(np.sum(h_ll))
    return h


_TOBIT_SE_METHODS = ('observed', 'sandwich', 'hc1', 'hc2', 'hc3', 'bhhh', 'bhhh_hc1', 'bhhh_hc3')
_TOBIT_GUARDS = ('none', 'drop_sigma_bound', 'drop_high_cens', 'drop_maxiter', 'drop_degenerate',
                 'drop_sigma_bound_or_high_cens', 'drop_rv', 'drop_rv_or_maxiter', 'drop_rv_or_high_cens')


def _tobit_obs_score_hess(par, t, y, cens, lod):
    """Per-observation NLL gradient (n, 3) and Hessian (n, 3, 3)."""
    a, b, ls = par
    s = np.exp(ls)
    mu = a + b * t
    n = len(t)
    g = np.zeros((n, 3))
    h = np.zeros((n, 3, 3))
    unc = ~cens
    if np.any(unc):
        z = (y[unc] - mu[unc]) / s
        tt = np.column_stack([np.ones(int(unc.sum())), t[unc]])
        g[unc, 0] = -z / s
        g[unc, 1] = -t[unc] * z / s
        g[unc, 2] = 1.0 - z * z
        h[unc, :2, :2] = (1.0 / s ** 2) * tt[:, :, None] * tt[:, None, :]
        h[unc, :2, 2] = (2.0 * z / s)[:, None] * tt
        h[unc, 2, :2] = h[unc, :2, 2]
        h[unc, 2, 2] = 2.0 * z * z
    if np.any(cens):
        zc = (lod[cens] - mu[cens]) / s
        logcdf = log_ndtr(zc)
        logpdf = -0.5 * zc ** 2 - 0.5 * np.log(2 * np.pi)
        lam = np.exp(logpdf - logcdf)
        lam_p = -zc * lam - lam ** 2
        tt = np.column_stack([np.ones(int(cens.sum())), t[cens]])
        dmu = lam / s
        g[cens, 0] = dmu
        g[cens, 1] = t[cens] * dmu
        g[cens, 2] = lam * zc
        h_mm = (zc * lam + lam ** 2) / s ** 2
        h_ml = -(lam_p * zc + lam) / s
        h_ll = -zc * (lam_p * zc + lam)
        h[cens, :2, :2] = h_mm[:, None, None] * tt[:, :, None] * tt[:, None, :]
        h[cens, :2, 2] = h_ml[:, None] * tt
        h[cens, 2, :2] = h[cens, :2, 2]
        h[cens, 2, 2] = h_ll
    return g, h


def _tobit_robust_variance(s_i, bread, se_method, n, h_i=None):
    """Sandwich / HC / BHHH variance for the Tobit slope from score contributions."""
    if se_method == 'observed':
        return bread
    if se_method in ('sandwich', 'hc1', 'hc2', 'hc3'):
        if se_method in ('hc2', 'hc3'):
            hii = np.einsum('nij,ji->n', h_i, bread)
            if np.any(hii > 1.0):
                return None
            hii = np.clip(hii, 0.0, 1.0 - 1e-8)
        if se_method == 'sandwich':
            w = np.ones(n)
        elif se_method == 'hc1':
            w = np.full(n, n / (n - 3.0))
        elif se_method == 'hc2':
            w = 1.0 / (1.0 - hii)
        else:
            w = 1.0 / (1.0 - hii) ** 2
        meat = (s_i * w[:, None]).T @ s_i
        return bread @ meat @ bread
    meat = s_i.T @ s_i
    try:
        opg = np.linalg.inv(meat)
    except np.linalg.LinAlgError:
        opg = np.linalg.pinv(meat)
    if se_method == 'bhhh':
        return opg
    if se_method == 'bhhh_hc1':
        return (n / (n - 3.0)) * opg
    hii = np.einsum('ni,ij,nj->n', s_i, opg, s_i)
    if np.any(hii > 1.0):
        return None
    hii = np.clip(hii, 0.0, 1.0 - 1e-8)
    w = 1.0 / (1.0 - hii) ** 2
    return opg @ ((s_i * w[:, None]).T @ s_i) @ opg


def _ols_robust_variance(t, y, resid, s2, se_method):
    """HC / BHHH slope variance for the uncensored OLS branch."""
    n = len(t)
    tc = t - t.mean()
    sxx = float(tc @ tc)
    hii = np.clip(1.0 / n + tc ** 2 / sxx, 0.0, 1.0 - 1e-8)
    e = resid
    if se_method == 'sandwich':
        return float(np.sum((tc * e) ** 2) / sxx ** 2)
    if se_method == 'hc1':
        return float((n / (n - 2.0)) * np.sum((tc * e) ** 2) / sxx ** 2)
    if se_method == 'hc2':
        return float(np.sum((tc * e) ** 2 / (1.0 - hii)) / sxx ** 2)
    if se_method == 'hc3':
        return float(np.sum((tc * e / (1.0 - hii)) ** 2) / sxx ** 2)
    sigma = np.sqrt(s2)
    z = e / sigma
    s_i = np.column_stack([z / sigma, t * z / sigma, z * z - 1.0])
    meat = s_i.T @ s_i
    try:
        opg = np.linalg.inv(meat)
    except np.linalg.LinAlgError:
        opg = np.linalg.pinv(meat)
    if se_method == 'bhhh':
        V = opg
    elif se_method == 'bhhh_hc1':
        V = (n / (n - 3.0)) * opg
    else:
        h2 = np.clip(np.einsum('ni,ij,nj->n', s_i, opg, s_i), 0.0, 1.0 - 1e-8)
        w = 1.0 / (1.0 - h2) ** 2
        V = opg @ ((s_i * w[:, None]).T @ s_i) @ opg
    return float(V[1, 1])


_TOBIT_MAXITER = 4000
_TOBIT_FTOL = 1e-15
_TOBIT_GTOL = 1e-12
_TOBIT_LNSRCH_GRAD_TOL = 1e-8
_TOBIT_LNSRCH_OBJ_TOL = 1e-12
_TOBIT_LNSRCH_NEWTON_TOL = 1e-12
_TOBIT_NONCONVERGED = ('tobit_maxiter', 'tobit_lnsrch')


def _tobit_projected_gradient_norm(x, grad, bounds):
    """Max-abs projected gradient norm for a box-constrained fit."""
    x = np.asarray(x, float)
    pg = np.asarray(grad, float).copy()
    for i, (lo, hi) in enumerate(bounds):
        if x[i] <= lo + 1e-12 and pg[i] > 0:
            pg[i] = 0.0
        elif x[i] >= hi - 1e-12 and pg[i] < 0:
            pg[i] = 0.0
    return float(np.max(np.abs(pg))) if pg.size else 0.0


def _tobit_relative_objective_change(fun, prev_fun):
    """Relative change between the last two accepted objective values."""
    if prev_fun is None or not np.isfinite(prev_fun) or not np.isfinite(fun):
        return float('inf')
    return float(abs(fun - prev_fun) / max(abs(fun), abs(prev_fun), 1.0))


def _tobit_relative_newton_decrement(grad, cov, fun):
    """Predicted remaining decrease 0.5 g' H^{-1} g relative to max(|f|, 1)."""
    g = np.asarray(grad, float)
    dec = float(0.5 * g @ cov @ g)
    if not np.isfinite(dec) or dec < 0:
        return float('inf')
    return float(dec / max(abs(fun), 1.0))


def _classify_tobit_status(success, status_code, message, grad_norm, rel_obj_change,
                           newton_rel, se_ok):
    """Map an L-BFGS-B result to the Tobit status vocabulary.

    ``tobit``: converged (success, or line-search termination whose projected
    gradient norm, relative objective change or relative Newton decrement is
    within tolerance); ``tobit_lnsrch``: line-search/abnormal termination not
    within tolerance; ``tobit_maxiter``: iteration/evaluation limit reached;
    ``tobit_singular``: observed information singular (takes precedence).
    """
    if not se_ok:
        return 'tobit_singular'
    if success:
        return 'tobit'
    msg = str(message or '').upper()
    if status_code == 1 or 'ITERATIONS REACHED LIMIT' in msg or 'EVALUATIONS' in msg:
        return 'tobit_maxiter'
    if (grad_norm <= _TOBIT_LNSRCH_GRAD_TOL
            or rel_obj_change <= _TOBIT_LNSRCH_OBJ_TOL
            or newton_rel <= _TOBIT_LNSRCH_NEWTON_TOL):
        return 'tobit'
    return 'tobit_lnsrch'


def _tobit_nonconverged(status):
    """True for statuses that did not converge (iteration limit or line search)."""
    return status in _TOBIT_NONCONVERGED


def tobit_slope(t, y, censored, lod=None, se_method='observed', sigma_floor=1e-4):
    """Left-censored normal (Tobit) regression of y on t.

    censored is a boolean vector; censored observations contribute
    log Phi((lod - a - b t)/s) with lod defaulting to their observed y
    (the detection limit on the log scale).  Returns a dict with slope, se,
    residual_variance (sigma^2), df, n, n_censored and status.  When every
    observation above the smallest time is censored the likelihood is monotone
    in the slope and there is no finite MLE: the function returns
    status='unbounded' with slope=None and se=None (never a silent fit).

    status is 'ols' for uncensored data, 'unbounded' for no finite MLE,
    'failed' when no start gives a finite objective, 'tobit_singular' when the
    observed information gives no positive slope variance, 'tobit_maxiter' when
    L-BFGS-B reaches its iteration/evaluation limit, 'tobit_lnsrch' when the
    line search terminates abnormally outside the convergence tolerances, and
    'tobit' when the fit converged (including line-search termination whose
    projected gradient norm, relative objective change or relative Newton
    decrement is within tolerance).

    se_method='observed' (default) uses the observed-information standard error
    and leaves the output unchanged.  Opt-in robust standard errors are available
    via se_method in ('sandwich', 'hc1', 'hc2', 'hc3', 'bhhh', 'bhhh_hc1',
    'bhhh_hc3'); they use the per-observation score contributions at the MLE with
    the observed-information inverse as bread (HC2/HC3 use the Hessian-based
    leverage trace(H_i H^{-1})).  sigma_floor (default 1e-4) sets the lower bound
    on sigma; opt-in calls add se_method, se_observed, sigma_at_bound and
    se_fallback diagnostics.
    """
    if se_method not in _TOBIT_SE_METHODS:
        raise ValueError('se_method must be one of ' + ', '.join(_TOBIT_SE_METHODS))
    if not np.isfinite(sigma_floor) or sigma_floor <= 0 or sigma_floor >= 20:
        raise ValueError('sigma_floor must be finite and in (0, 20)')
    t = np.asarray(t, float)
    y = np.asarray(y, float)
    if t.ndim != 1 or y.ndim != 1:
        raise ValueError('t and y must be one-dimensional')
    if len(t) != len(y):
        raise ValueError('t and y must have the same length')
    n = len(t)
    if n < 3:
        raise ValueError('tobit_slope requires at least 3 observations')
    if not np.isfinite(t).all() or not np.isfinite(y).all():
        raise ValueError('t and y must be finite')
    if len(set(t.tolist())) < 2:
        raise ValueError('tobit_slope requires at least 2 distinct time points')
    raw_cens = np.asarray(censored)
    if raw_cens.ndim != 1 or len(raw_cens) != n:
        raise ValueError('censored must have the same length as t')
    if raw_cens.dtype == bool:
        cens = raw_cens.copy()
    else:
        try:
            numeric = raw_cens.astype(float)
        except (TypeError, ValueError):
            raise ValueError('censored must contain boolean or 0/1 values') from None
        if not np.isin(numeric, [0.0, 1.0]).all():
            raise ValueError('censored must contain boolean or 0/1 values')
        cens = numeric.astype(bool)
    if lod is None:
        lod = np.where(cens, y, 0.0)
    else:
        lod_arr = np.asarray(lod, float)
        if not np.isfinite(lod_arr).all():
            raise ValueError('lod must be finite')
        try:
            lod = np.broadcast_to(lod_arr, (n,)).copy()
        except ValueError:
            raise ValueError('lod must be a scalar or have the same length as t') from None
    opt_in = (se_method != 'observed' or sigma_floor != 1e-4)
    if not cens.any():
        tc = t - t.mean()
        sxx = tc @ tc
        slope = float(tc @ y / sxx)
        resid = y - y.mean() - slope * tc
        s2 = float(resid @ resid / (n - 2))
        out = dict(slope=slope, se=float(np.sqrt(s2 / sxx)), residual_variance=s2,
                   df=n - 2, n=n, n_censored=0, status='ols',
                   log_sigma=0.5 * np.log(s2) if s2 > 0 else None)
        if not opt_in:
            return out
        se_obs = out['se']
        if se_method == 'observed':
            se_rob, se_fallback = se_obs, False
        else:
            vb_rob = _ols_robust_variance(t, y, resid, s2, se_method)
            if np.isfinite(vb_rob) and vb_rob > 0:
                se_rob, se_fallback = float(np.sqrt(vb_rob)), False
            else:
                se_rob, se_fallback = se_obs, True
        out['se'] = se_rob
        out['se_method'] = se_method
        out['se_observed'] = se_obs
        out['sigma_at_bound'] = False
        out['se_fallback'] = bool(se_fallback)
        return out
    if np.all(cens) or not np.any(~cens[t > t.min()]):
        out = dict(slope=None, se=None, residual_variance=None, df=n - 2, n=n,
                   n_censored=int(cens.sum()), status='unbounded', log_sigma=None)
        if opt_in:
            out.update(se_method=se_method, se_observed=None, sigma_at_bound=False, se_fallback=True)
        return out
    A = np.column_stack([np.ones_like(t), t])
    coef = np.linalg.lstsq(A, np.where(cens, lod, y), rcond=None)[0]
    starts = [(coef[0], coef[1], np.log(0.4)), (coef[0], -0.5, np.log(0.4)),
              (coef[0], -2.0, np.log(0.4)), (coef[0], -0.05, np.log(0.4))]
    bounds = [(-30, 30), (-50, 50), (np.log(sigma_floor), np.log(20))]
    best = None
    best_history = None
    for s0 in starts:
        last_fun = [None]
        history = []

        def objective(p, last_fun=last_fun):
            f, g = _tobit_nll_grad(p, t, y, cens, lod)
            last_fun[0] = f
            return f, g

        def record(xk, history=history, last_fun=last_fun):
            history.append(last_fun[0])

        res = minimize(objective, np.array(s0), jac=True, method='L-BFGS-B', bounds=bounds,
                       options=dict(maxiter=_TOBIT_MAXITER, ftol=_TOBIT_FTOL, gtol=_TOBIT_GTOL),
                       callback=record)
        if np.isfinite(res.fun) and (best is None or res.fun < best.fun):
            best = res
            best_history = history
    if best is None or not np.isfinite(best.fun):
        out = dict(slope=None, se=None, residual_variance=None, df=n - 2, n=n,
                   n_censored=int(cens.sum()), status='failed', log_sigma=None)
        if opt_in:
            out.update(se_method=se_method, se_observed=None, sigma_at_bound=False, se_fallback=True)
        return out
    x0 = best.x
    h = _tobit_hessian(x0, t, y, cens, lod)
    try:
        cov = np.linalg.inv(h)
    except np.linalg.LinAlgError:
        cov = np.linalg.pinv(h)
    vb = float(cov[1, 1])
    if not (np.isfinite(vb) and vb > 0):
        # Singular or numerically indefinite observed information can make inv
        # return a non-positive variance entry on some LAPACK builds while pinv
        # stays positive; fall back to the pseudo-inverse so the status does not
        # depend on the platform.
        cov = np.linalg.pinv(h)
        vb = float(cov[1, 1])
    se_ok = np.isfinite(vb) and vb > 0
    if not se_ok:
        vb = float('nan')
    sigma2 = float(np.exp(2.0 * x0[2]))
    if not se_ok:
        status = 'tobit_singular'
    elif best.success:
        status = 'tobit'
    else:
        grad = getattr(best, 'jac', None)
        if grad is None:
            grad = _tobit_nll_grad(x0, t, y, cens, lod)[1]
        grad = np.asarray(grad, float)
        grad_norm = _tobit_projected_gradient_norm(x0, grad, bounds)
        prev_fun = best_history[-2] if best_history is not None and len(best_history) >= 2 else None
        rel_obj_change = _tobit_relative_objective_change(best.fun, prev_fun)
        newton_rel = _tobit_relative_newton_decrement(grad, cov, best.fun)
        status = _classify_tobit_status(False, best.status, best.message, grad_norm,
                                        rel_obj_change, newton_rel, True)
    out = dict(slope=float(x0[1]), se=(float(np.sqrt(vb)) if se_ok else None),
               residual_variance=sigma2, df=n - 2, n=n, n_censored=int(cens.sum()),
               status=status, log_sigma=float(x0[2]))
    if not opt_in:
        return out
    se_obs = out['se']
    sigma_at_bound = bool(x0[2] <= np.log(sigma_floor) + 1e-6)
    if not se_ok:
        out['se_method'] = se_method
        out['se_observed'] = None
        out['sigma_at_bound'] = sigma_at_bound
        out['se_fallback'] = True
        return out
    g, H_i = _tobit_obs_score_hess(x0, t, y, cens, lod)
    s_i = -g
    V = _tobit_robust_variance(s_i, cov, se_method, n, h_i=H_i)
    if V is None:
        se_rob, se_fallback = se_obs, True
    else:
        vb_rob = float(V[1, 1])
        if np.isfinite(vb_rob) and vb_rob > 0:
            se_rob, se_fallback = float(np.sqrt(vb_rob)), False
        else:
            se_rob, se_fallback = se_obs, True
    out['se'] = se_rob
    out['se_method'] = se_method
    out['se_observed'] = se_obs
    out['sigma_at_bound'] = sigma_at_bound
    out['se_fallback'] = bool(se_fallback)
    return out


class _StageOneGroups(list):
    """List of stage-one group dicts carrying optional drop metadata."""

    def __init__(self, items=(), **meta):
        super().__init__(items)
        self.meta = dict(meta)


def _stage_one_tobit(rows, on_unbounded='raise', se_method='observed', guard='none',
                     sigma_floor=1e-4, max_censored_fraction=0.8, rv_threshold=1e-4):
    """Stage one with a left-censored (Tobit) normal likelihood per trajectory."""
    if on_unbounded not in ('raise', 'drop'):
        raise ValueError("on_unbounded must be 'raise' or 'drop'")
    if se_method not in _TOBIT_SE_METHODS:
        raise ValueError('se_method must be one of ' + ', '.join(_TOBIT_SE_METHODS))
    if guard not in _TOBIT_GUARDS:
        raise ValueError('guard must be one of ' + ', '.join(_TOBIT_GUARDS))
    if not np.isfinite(max_censored_fraction) or not (0 < max_censored_fraction <= 1):
        raise ValueError('max_censored_fraction must be in (0, 1]')
    if not np.isfinite(rv_threshold) or rv_threshold <= 0:
        raise ValueError('rv_threshold must be positive')
    opt_in = (se_method != 'observed' or guard != 'none' or sigma_floor != 1e-4
              or max_censored_fraction != 0.8 or rv_threshold != 1e-4)
    groups = {}
    for row in rows:
        try:
            c, t, y = map(float, [row['concentration_mg_l'], row['time_h'], row['log10_cfu_ml']])
        except (TypeError, ValueError, KeyError):
            raise ValueError('Invalid observation') from None
        if not np.isfinite([c, t, y]).all() or c < 0 or t < 0:
            raise ValueError('Invalid observation')
        cens = _is_left_censored(row)
        groups.setdefault(row['group'], []).append((c, t, y, cens))
    out = []
    dropped_unusable = 0
    dropped_guard = 0
    for key, items in groups.items():
        c, t, y, cens = (np.array(v) for v in zip(*items))
        c = c.astype(float); t = t.astype(float); y = y.astype(float); cens = cens.astype(bool)
        m = len(t)
        if m < 3 or len(set(t)) < 2 or len(set(c)) != 1:
            raise ValueError('Invalid independent trajectory')
        fit = tobit_slope(t, y, cens, se_method=se_method, sigma_floor=sigma_floor)
        if fit['status'] == 'unbounded':
            msg = (f"Group {key!r} has no finite Tobit MLE: every observation after the smallest time "
                   f"is left-censored at the detection limit. Remove that concentration group or call "
                   f"stage_one(..., on_unbounded='drop'); a censored likelihood cannot estimate its slope.")
            if on_unbounded == 'raise':
                raise ValueError(msg)
            dropped_unusable += 1
            continue
        if fit['slope'] is None or not np.isfinite(fit['slope']) or fit['se'] is None or not np.isfinite(fit['se']):
            msg = (f"Group {key!r} has no usable Tobit stage-one fit (status {fit['status']}: finite slope or "
                   f"finite standard error unavailable, e.g. observed information singular at the variance "
                   f"bound). Remove that concentration group or call stage_one(..., on_unbounded='drop').")
            if on_unbounded == 'raise':
                raise ValueError(msg)
            dropped_unusable += 1
            continue
        frac = fit['n_censored'] / m
        sigma_bound = bool(fit['status'] != 'ols' and fit['log_sigma'] is not None
                           and fit['log_sigma'] <= np.log(sigma_floor) + 1e-6)
        rv = fit['residual_variance']
        status = fit['status']
        drop = False
        if guard == 'drop_sigma_bound':
            drop = sigma_bound
        elif guard == 'drop_high_cens':
            drop = frac >= max_censored_fraction
        elif guard == 'drop_maxiter':
            drop = _tobit_nonconverged(status)
        elif guard == 'drop_degenerate':
            drop = sigma_bound or _tobit_nonconverged(status) or (rv is not None and rv <= rv_threshold)
        elif guard == 'drop_sigma_bound_or_high_cens':
            drop = sigma_bound or frac >= max_censored_fraction
        elif guard == 'drop_rv':
            drop = rv is not None and rv <= rv_threshold
        elif guard == 'drop_rv_or_maxiter':
            drop = (rv is not None and rv <= rv_threshold) or _tobit_nonconverged(status)
        elif guard == 'drop_rv_or_high_cens':
            drop = (rv is not None and rv <= rv_threshold) or frac >= max_censored_fraction
        if drop:
            dropped_guard += 1
            continue
        tc = t - t.mean()
        sxx = float(tc @ tc)
        ymin = float(y.min())
        n_min = int(np.sum(y == ymin))
        rec = dict(group=key, concentration=float(c[0]), slope=float(fit['slope']),
                   variance=float(fit['se'] ** 2), df=int(fit['df']), sxx=sxx,
                   residual_variance=float(fit['residual_variance']),
                   lag1_autocorrelation=None, durbin_watson=None,
                   curvature_t=None, curvature_p=None,
                   hc3_variance=None, hc3_ratio=None,
                   repeated_minimum=bool(n_min >= 2), minimum_count=n_min,
                   n_censored=int(fit['n_censored']), status=fit['status'])
        if opt_in:
            rec['se_observed'] = fit.get('se_observed', fit['se'])
            rec['sigma_at_bound'] = sigma_bound
            rec['se_fallback'] = bool(fit.get('se_fallback', False))
        out.append(rec)
    if len(out) <= 4 or len({x['concentration'] for x in out}) < 5:
        raise ValueError('Need at least five independent groups and concentrations')
    return _StageOneGroups(out, n_total=len(groups), n_groups=len(out),
                           n_dropped=dropped_unusable + dropped_guard,
                           n_dropped_unusable=dropped_unusable,
                           n_dropped_guard=dropped_guard)


def stage_one(rows, censoring='ols', on_unbounded='raise', tobit_se='observed', tobit_guard='none',
              sigma_floor=1e-4, max_censored_fraction=0.8, rv_threshold=1e-4):
    """Fit one line per independent trajectory and return the stage-one table.

    The default censoring='ols' is the original uncensored OLS path (unchanged,
    including its output keys).  censoring='tobit' is an optional left-censored
    normal (Tobit) stage one using the row censoring flag (censoring or the
    Foerster censored 0/1 column); an all-censored group with no finite MLE
    raises an actionable error unless on_unbounded='drop'.  Opt-in tobit_se
    (observed/sandwich/hc1/hc2/hc3/bhhh/bhhh_hc1/bhhh_hc3), tobit_guard
    (none/drop_sigma_bound/drop_high_cens/drop_maxiter/drop_degenerate/
    drop_sigma_bound_or_high_cens/drop_rv/drop_rv_or_maxiter/drop_rv_or_high_cens),
    sigma_floor, max_censored_fraction and rv_threshold only apply to
    censoring='tobit'; the default path is unchanged.  drop_maxiter (and the
    maxiter clause of drop_degenerate/drop_rv_or_maxiter) drops non-converged
    fits, i.e. status tobit_maxiter or tobit_lnsrch.
    """
    if censoring not in ('ols', 'tobit'):
        raise ValueError("censoring must be 'ols' or 'tobit'")
    if censoring == 'tobit':
        return _stage_one_tobit(rows, on_unbounded=on_unbounded, se_method=tobit_se, guard=tobit_guard,
                                sigma_floor=sigma_floor, max_censored_fraction=max_censored_fraction,
                                rv_threshold=rv_threshold)
    if (tobit_se != 'observed' or tobit_guard != 'none' or sigma_floor != 1e-4
            or max_censored_fraction != 0.8 or rv_threshold != 1e-4):
        raise ValueError("tobit_se, tobit_guard, sigma_floor, max_censored_fraction and rv_threshold "
                         "only apply to censoring='tobit'")
    groups = {}
    for row in rows:
        if row['censoring'] != 'none':
            raise ValueError('Only uncensored trajectories are supported')
        try:
            c = float(row['concentration_mg_l'])
            t = float(row['time_h'])
            y = float(row['log10_cfu_ml'])
        except (TypeError, ValueError):
            raise ValueError('Invalid observation') from None
        if not (math.isfinite(c) and math.isfinite(t) and math.isfinite(y)) or c < 0 or t < 0:
            raise ValueError('Invalid observation')
        groups.setdefault(row['group'], []).append((c, t, y))
    out = []
    for key, items in groups.items():
        c, t, y = np.array(items).T
        m = len(t)
        if m < 3 or len(set(t)) != m or len(set(c)) != 1:
            raise ValueError('Invalid independent trajectory')
        tc = t - t.mean()
        tc2 = tc ** 2
        sxx = tc @ tc
        slope = tc @ y / sxx
        resid = y - y.mean() - slope * tc
        sse = float(resid @ resid)
        residual_variance = sse / (m - 2)
        v = residual_variance / sxx
        # Stage-one diagnostics (additive; they never change the slope or variance).
        rho1 = dw = None
        if m >= 3 and sse > 0:
            rho1 = float(np.sum(resid[1:] * resid[:-1]) / sse)
            dw = float(np.sum(np.diff(resid) ** 2) / sse)
        curv_t = curv_p = None
        if m >= 4:
            quad = tc2 - np.mean(tc2)
            T = np.column_stack([np.ones(m), tc, quad])
            coef, *_ = np.linalg.lstsq(T, y, rcond=None)
            rq = y - T @ coef
            dof = m - 3
            s2q = float(rq @ rq) / dof
            xtx_inv = np.linalg.pinv(T.T @ T)
            se_q = float(np.sqrt(max(s2q * xtx_inv[2, 2], 0.0)))
            if se_q > 0:
                curv_t = float(coef[2] / se_q)
                curv_p = float(2.0 * stdtr(dof, -abs(curv_t)))
        hii = np.clip(1.0 / m + tc2 / sxx, 0.0, 1.0 - 1e-8)
        v_hc3 = float(np.sum(tc2 * (resid / (1.0 - hii)) ** 2) / sxx ** 2)
        ymin = float(y.min())
        n_min = int(np.sum(y == ymin))
        out.append(dict(group=key, concentration=float(c[0]), slope=float(slope), variance=v,
                        df=m - 2, sxx=float(sxx), residual_variance=residual_variance,
                        lag1_autocorrelation=rho1, durbin_watson=dw,
                        curvature_t=curv_t, curvature_p=curv_p,
                        hc3_variance=v_hc3, hc3_ratio=(v_hc3 / v if v > 0 else None),
                        repeated_minimum=bool(n_min >= 2), minimum_count=n_min))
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
        y0 = 1.0 / np.sqrt(x - np.pi ** 2 / 6.0)
        return float(y0 - 1.2020569031595942 * y0 ** 4)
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


def _pooled_scale(var, df1):
    """Finite positive pooled variance used as a fallback scale."""
    var = np.asarray(var, float)
    df1 = np.asarray(df1, float)
    mask = np.isfinite(var) & (var > 0) & np.isfinite(df1) & (df1 > 0)
    if np.any(mask):
        v = var[mask]
        d = df1[mask]
        total = float(np.sum(d))
        with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
            if total > 0:
                pooled = float(np.sum(d * v) / total)
                if np.isfinite(pooled) and pooled > 0:
                    return pooled
            mean = float(np.mean(v))
            if np.isfinite(mean) and mean > 0:
                return mean
            median = float(np.median(v))
        if np.isfinite(median) and median > 0:
            return median
    return float(np.finfo(float).tiny)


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
        return _pooled_scale(var, df1), float('inf')
    d0 = 2.0 * _trigamma_inverse(evar)
    if not np.isfinite(d0) or d0 <= 0:
        return _pooled_scale(var, df1), float('inf')
    with np.errstate(over='ignore', under='ignore'):
        s0_sq = float(np.exp(emean + digamma(d0 / 2.0) - np.log(d0 / 2.0)))
    if not np.isfinite(s0_sq):
        s0_sq = _pooled_scale(var, df1)
    elif s0_sq <= 0:
        s0_sq = float(np.finfo(float).tiny)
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
    with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
        fq = _f_ppf(np.array([p_lo, p_hi]), df1, df2)
        zq = np.log(fq)
        q = fq / (1.0 + fq)
    if not (np.isfinite(q).all() and q[1] > q[0]) and np.isfinite(df2):
        df2 = max(float(df2), 0.01)
        with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
            fq = _f_ppf(np.array([p_lo, p_hi]), df1, df2)
            zq = np.log(fq)
            q = fq / (1.0 + fq)
    nodes = q[0] + (q[1] - q[0]) * _GL_NODES
    fnodes = nodes / (1.0 - nodes)
    with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
        znodes = np.log(fnodes)
        if np.isinf(df2):
            dens = chi2_dist.pdf(df1 * fnodes, df1) * df1 / (1.0 - nodes) ** 2
        else:
            dens = f_dist.pdf(fnodes, df1, df2) / (1.0 - nodes) ** 2
        q21 = q[1] - q[0]
        wdens = _GL_WEIGHTS * dens
        mean = q21 * np.sum(np.where(wdens > 0, wdens * znodes, 0.0)) + np.sum(zq * tail_p)
        var = q21 * np.sum(np.where(wdens > 0, wdens * (znodes - mean) ** 2, 0.0)) + np.sum((zq - mean) ** 2 * tail_p)
    return float(mean), float(var)


def _safe_scale_and_fstat(z, ztrendcorrected, fallback):
    """Finite prior scale and F statistics for extreme log-variance trends."""
    if not np.isfinite(ztrendcorrected):
        ztrendcorrected = float(np.log(fallback)) if fallback > 0 else 0.0
    if ztrendcorrected >= 700.0 or ztrendcorrected <= -700.0:
        s20 = fallback
    else:
        s20 = float(np.exp(ztrendcorrected))
        if not np.isfinite(s20) or s20 <= 0:
            s20 = fallback
    fstat = np.exp(np.clip(z - ztrendcorrected, -700.0, 700.0))
    return s20, fstat


def _fit_f_dist_robustly_equal(x, df1, winsor_tail_p, nonrobust=None):
    """Core of limma ``fitFDistRobustly`` for equal residual df."""
    n = len(x)
    nr_s0, nr_d0 = fit_f_dist(x, df1) if nonrobust is None else nonrobust
    if not np.isfinite(nr_s0) or nr_s0 <= 0:
        nr_s0 = _pooled_scale(x, df1)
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
        s20, fstat = _safe_scale_and_fstat(z, ztrendcorrected, nr_s0)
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
        if not (np.isfinite(mom[1]) and mom[1] > 0 and zwvar > 0):
            return -np.inf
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
    s20, fstat = _safe_scale_and_fstat(z, ztrendcorrected, nr_s0)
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
            if np.isfinite(new_log) and new_log < 0:
                df2_outlier = np.log(0.5) / new_log * df2_outlier
            else:
                df2_outlier = 0.0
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
        tail = np.full(n, np.nan)
        tail[ok] = good['tail_p_value']
        pout = np.full(n, np.nan)
        pout[ok] = good['prob_outlier']
        return dict(scale=good['scale'], df2=good['df2'], df2_shrunk=shrunk,
                    tail_p_value=tail, prob_outlier=pout, df2_outlier=good['df2_outlier'])
    if n == 2:
        s0, d0 = fit_f_dist(x, df1)
        return dict(scale=s0, df2=d0, df2_shrunk=np.full(n, d0), tail_p_value=np.ones(n),
                    prob_outlier=np.zeros(n), df2_outlier=d0)
    nr_s0, nr_d0 = fit_f_dist(x, df1)
    if not np.isfinite(nr_s0) or nr_s0 <= 0:
        nr_s0 = _pooled_scale(x, df1)
        nr_d0 = float('inf')
    if all(p < 1.0 / n for p in winsor_tail_p):
        return dict(scale=nr_s0, df2=nr_d0, df2_shrunk=np.full(n, nr_d0),
                    tail_p_value=np.ones(n), prob_outlier=np.zeros(n), df2_outlier=nr_d0)
    if len(df1) > 1 and float(np.max(df1)) - float(np.min(df1)) > 1e-14:
        df1max = float(np.max(df1))
        low = df1 < (df1max - 1e-14)
        with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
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
            transformed = ff * nr_s0
        x = x.copy()
        x[low] = np.where(np.isfinite(transformed) & (transformed > 0), transformed, x[low])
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
    _require_positive_variances(v)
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


def _require_positive_variances(v):
    """Weighted methods need finite positive stage-one variances.

    A trajectory with zero residual variance (constant observations, typically all at a
    detection limit) has an unidentified slope; inverse-variance weighting would give it
    infinite weight, so every weighted method (WLS, fixed, adaptive, adaptive-eb) refuses
    it with an actionable message instead of returning a degenerate fit.
    """
    if not np.isfinite(v).all() or np.any(v <= 0):
        raise ValueError('Positive estimated variances required for weighted fitting: a trajectory has '
                         'zero or non-finite residual variance (for example constant observations at a '
                         'detection limit); weighted methods cannot use it. Use OLS or remove that trajectory.')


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
    _require_positive_variances(v)
    if method == 'adaptive-eb':
        w, lam, _, _ = _adaptive_eb(groups)
        return w, lam
    vmax = float(np.max(v))
    if np.isfinite(vmax) and vmax > 0 and (vmax > 1e150 or float(np.min(v)) < 1e-150):
        vn = v / vmax
        with np.errstate(over='ignore', under='ignore', invalid='ignore'):
            d = float(np.sum((vn - vn.mean()) ** 2))
            noise = float(np.sum(2 * vn * vn / (df + 2)))
    else:
        with np.errstate(over='ignore', under='ignore', invalid='ignore'):
            d = float(np.sum((v - v.mean()) ** 2))
            noise = float(np.sum(2 * v * v / (df + 2)))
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


# Variable-projection start grid: for fixed (kappa, zMIC, rho = -psiMin/psiMax) the
# Regoes curve is linear in psiMax, g(c) = (1-q) + rho*q, q = expit(kappa*log(c/zMIC) - log(rho)).
_ALGEBRAIC_STARTS = 8
_KAPPA_GRID = (0.5, 1.0, 2.0, 4.0, 8.0)
_RHO_GRID = (0.05, 0.2, 0.5, 1.0, 2.0, 5.0, 20.0)


def _algebraic_starts(c, y, w, n_keep=_ALGEBRAIC_STARTS):
    """Closed-form variable-projection starts for the four-parameter Regoes curve.

    Given ``(kappa, zMIC, rho)`` with ``rho = -psiMin/psiMax`` the curve is linear in
    ``psiMax``: ``g(c) = (1-q) + rho*q`` with ``q = expit(kappa*log(c/zMIC) - log(rho))``
    and ``psi(c) = psiMax * g(c)``.  A coarse grid over the three nonlinear directions
    solves ``psiMax`` in closed form by weighted least squares and keeps the best
    distinct candidates.  These starts complement the Sobol cloud: they place starts in
    the right basin when the optimum sits on a box face (large kappa, psiMin at its
    lower bound), where a space-filling cloud alone can miss it.
    """
    c = np.asarray(c, float)
    y = np.asarray(y, float)
    w = np.asarray(w, float)
    if len(c) < 5 or not np.any(c > 0):
        return []
    pos = c[c > 0]
    zmics = np.unique(np.r_[np.quantile(pos, [0.1, 0.25, 0.5, 0.75, 0.9]), pos.min() * 0.5, pos.max() * 2.0])
    zmics = np.clip(zmics, np.exp(L[3]) * 1.0001, np.exp(H[3]) * 0.9999)
    logc = np.log(np.maximum(c, 1e-300))
    w_fit, _ = _fit_weights(w)
    w2 = w_fit * w_fit
    exp_l0, exp_l1 = np.exp(L[0]), np.exp(L[1])
    exp_h0, exp_h1 = np.exp(H[0]), np.exp(H[1])
    rho_terms = [(rho, np.log(rho), max(exp_l0, exp_l1 / rho), min(exp_h0, exp_h1 / rho))
                 for rho in _RHO_GRID]
    m_terms = []
    for m in zmics:
        log_m = np.log(m)
        m_terms.append((m, log_m, logc - log_m))
    k_terms = [(k, np.log(k)) for k in _KAPPA_GRID]
    x_cache = {}
    cands = []
    for k, log_k in k_terms:
        for m, log_m, x in m_terms:
            kx = k * x
            for rho, log_rho, a_lo, a_hi in rho_terms:
                q = expit(kx - log_rho)
                g = (1.0 - q) + rho * q
                wg = w2 * g
                den = float(wg @ g)
                if den <= 0:
                    continue
                a = float((wg @ y) / den)
                if a_lo > a_hi:
                    continue
                a = min(max(a, a_lo), a_hi)
                z = np.array([np.log(a), np.log(a * rho), log_k, log_m])
                a2, b2, k2, m2 = np.exp(z) * SIGN
                mkey = m2.tobytes()
                x2 = x_cache.get(mkey)
                if x2 is None:
                    with np.errstate(divide='ignore'):
                        x2 = np.log(c / m2)
                    x_cache[mkey] = x2
                q2 = expit(k2 * x2 - np.log(-b2 / a2))
                pred = a2 * (1 - q2) + b2 * q2
                sse = float(np.sum((w_fit * (pred - y)) ** 2))
                cands.append((sse, z))
    cands.sort(key=lambda item: item[0])
    out = []
    for _, z in cands:
        if all(np.max(np.abs(z - zz)) > 0.15 for zz in out):
            out.append(z)
        if len(out) >= n_keep:
            break
    return out


def _full_starts(seed, n_starts=_FULL_STARTS, c=None, y=None, w=None):
    """Start design: midpoint + scrambled-Sobol cloud + two uniform draws (+ algebraic starts).

    The Sobol cloud and the two legacy draws are unchanged from R05.  When the data are
    supplied, ``_ALGEBRAIC_STARTS`` variable-projection starts are appended; they cost one
    closed-form evaluation each and are deterministic.
    """
    mid = (L + H) / 2
    rng = np.random.default_rng(int(seed) % (2 ** 32))
    base = [mid, *list(_sobol_starts(max(n_starts - 1, 1), seed))]
    starts = base[:max(n_starts, 2)] + list(rng.uniform(L, H, (2, 4)))
    if c is not None and y is not None and w is not None:
        starts = starts + _algebraic_starts(c, y, w)
    return starts


def _fit_weights(w):
    """Normalize extreme weight scales for the optimizer; returns ``(w_fit, scale)``."""
    w = np.asarray(w, float)
    if w.size == 0:
        return w, 1.0
    wmax = float(np.max(w))
    pos = w[w > 0]
    if not np.isfinite(wmax) or wmax <= 0 or pos.size == 0:
        return w, 1.0
    if wmax > 1e3 or float(np.min(pos)) < 1e-3:
        return w / wmax, wmax
    return w, 1.0


def _is_exact_fit(sse, w, y):
    """Scale-invariant exact-fit test relative to the weighted response scale."""
    scale = float(np.sum((np.asarray(w, float) * np.asarray(y, float)) ** 2))
    tol = 1e-25 * scale if np.isfinite(scale) and scale > 0 else 0.0
    return bool(np.isfinite(sse) and sse <= tol)


class _ModelTermsCache:
    """Last-z cache of the shared ``predict``/``model_jac`` intermediates.

    The cache is bound to one concentration vector ``c``; callers must not reuse
    an instance across different ``c`` arrays.
    """

    __slots__ = ('c', 'key', 'terms', 'plan', 'store', 'limit')

    def __init__(self, c, store=None, limit=256):
        self.c = np.asarray(c)
        self.key = None
        self.terms = None
        self.store = store
        self.limit = limit
        c_arr = self.c
        if c_arr.ndim == 1 and c_arr.size and np.all(c_arr > 1e-300):
            self.plan = ('plain',)
        elif (c_arr.ndim == 1 and c_arr.size
              and np.all((c_arr >= 0) & np.isfinite(c_arr))
              and np.all(c_arr[c_arr > 0] > 1e-300)):
            pos_mask = c_arr > 0
            self.plan = ('split', pos_mask, c_arr[pos_mask])
        else:
            self.plan = ('errstate',)

    def get(self, z):
        if type(z) is np.ndarray and z.dtype == np.float64 and z.shape == (4,):
            key = z.tobytes()
        else:
            z = np.asarray(z, float)
            key = z.tobytes()
        if key != self.key:
            if self.store is not None:
                terms = self.store.get(key)
                if terms is None:
                    terms = _predict_terms(self.c, z, self.plan)
                    if len(self.store) < self.limit:
                        self.store[key] = terms
                self.terms = terms
            else:
                self.terms = _predict_terms(self.c, z, self.plan)
            self.key = key
        return self.terms


def _fit_fun_jac(c, y, w, cache=None):
    """Weighted residual and Jacobian closures sharing the last-z intermediates."""
    if cache is None or cache.c is not c:
        cache = _ModelTermsCache(c)

    def fun(z):
        a, b, k, x, q, omq = cache.get(z)
        return w * (a * omq + b * q - y)

    def jac(z):
        a, b, k, x, q, omq = cache.get(z)
        return w[:, None] * _jac_from_terms(a, b, k, x, q, omq)

    return fun, jac


def _fit_full(c, y, w, starts, collect=None, cache=None):
    """Multi-start bounded WLS fit; returns ``(sse, result)`` of the best run."""
    w_fit, w_scale = _fit_weights(w)
    fun, jac = _fit_fun_jac(c, y, w_fit, cache=cache)

    best = None
    for idx, s in enumerate(starts):
        r = least_squares(fun, np.clip(s, L, H), jac=jac, bounds=(L, H), **_FIT_KW)
        val = float(r.fun @ r.fun) * w_scale * w_scale
        if collect is not None:
            collect.append(dict(index=idx, sse=(val if np.isfinite(val) else None),
                                success=bool(r.success),
                                optimality=(float(r.optimality) if np.isfinite(r.optimality) else None),
                                nfev=int(r.nfev), z=[float(v) for v in r.x]))
        if np.isfinite(val) and (best is None or val < best[0]):
            best = (val, r)
    return best


def _fit_success(r, sse):
    """Accept a bounded least-squares run that converged or has a small optimality residual."""
    if not np.isfinite(sse):
        return False
    if bool(r.success):
        return True
    opt = getattr(r, 'optimality', np.inf)
    return bool(np.isfinite(opt) and opt <= 1e-6)


def _restricted_fit(c, y, w, j, q, start):
    """Fit the model with log-parameter ``z_j`` fixed at ``q``; warm-started at ``start``."""
    mask = np.arange(4) != j
    w_fit, w_scale = _fit_weights(w)
    fun, jac = _fit_fun_jac(c, y, w_fit)

    def full(a):
        z = start.copy()
        z[j] = q
        z[mask] = a
        return z

    r = least_squares(lambda a: fun(full(a)), np.clip(start[mask], L[mask], H[mask]),
                      jac=lambda a: jac(full(a))[:, mask], bounds=(L[mask], H[mask]), **_FIT_KW)
    sse = float(r.fun @ r.fun) * w_scale * w_scale
    return sse, full(r.x), _fit_success(r, sse)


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
        starts = _full_starts(seed, n_starts or _FULL_STARTS, c, y, w)
    best = _fit_full(c, y, w, starts)
    if best is None:
        return None
    sse, r = best
    return dict(z=r.x, sse=float(sse), success=bool(r.success), optimality=float(r.optimality),
                nfev=int(r.nfev), jacobian=w[:, None] * model_jac(c, r.x), fun=w * (predict(c, r.x) - y))


def profile_f_statistics(c, y, w, z_best, sse_best, z0):
    """Finite-sample profile F statistics for H0: theta_j = theta0_j (j = 0..3).

    ``F_j = (n - 4) * (SSE_restricted(z0_j) - SSE_best) / SSE_best``.  Each restricted
    fit is attempted from the optimum, from the box midpoint and from ``z0`` itself
    (which is feasible for the restricted problem); the lower SSE wins.  Returns
    ``(F, ok)`` arrays of length four.
    """
    c = np.asarray(c, float)
    y = np.asarray(y, float)
    w = np.asarray(w, float)
    z0 = np.asarray(z0, float)
    n = len(y)
    df = n - 4
    out = np.zeros(4)
    ok = np.ones(4, bool)
    mid = (L + H) / 2
    for j in range(4):
        best_sse, best_ok = np.inf, False
        for start in (np.asarray(z_best, float), mid, z0):
            sse_j, _, success = _restricted_fit(c, y, w, j, float(z0[j]), start)
            if success and np.isfinite(sse_j) and sse_j < best_sse:
                best_sse, best_ok = sse_j, True
        if not best_ok or sse_best <= 0:
            out[j] = np.inf
            ok[j] = False
        else:
            out[j] = df * max(best_sse / sse_best - 1.0, 0.0)
    return out, ok


def _kkt_violation(c, y, w, z, pred=None, jac=None):
    """Max projected-gradient violation of the first-order optimality conditions."""
    r = w * ((predict(c, z) if pred is None else pred) - y)
    J = (w[:, None] * model_jac(c, z)) if jac is None else jac
    g = J.T @ r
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

def _robust_factors(c, y, w, z, sse, pred=None, jac=None, Ainv=None):
    """HC3 per-parameter variance-inflation factors and the scalar modified-HK factor.

    With ``J = w * d predict / d z``, ``e = w * (predict - y)`` and leverages
    ``h_ii = diag(J (J'J)^-1 J')``:

    * ``q_j = Var_HC3(z_j) / (s^2 (J'J)^-1_jj)`` with the HC3 sandwich
      ``(J'J)^-1 J' diag(e_i^2 / (1 - h_ii)^2) J (J'J)^-1`` (MacKinnon & White 1985;
      Long & Ervin 2000);
    * ``q_hk = sum_i e_i^2 / (1 - h_ii) / sum_i e_i^2``.  This is the leverage-corrected
      *modified* Hartung-Knapp factor of Rover, Knapp & Friede (2015): multiplying the
      model covariance by ``q_hk`` gives ``q_mHK (J'J)^-1`` with
      ``q_mHK = sum_i e_i^2 / (1 - h_ii) / (n - 4)`` and ``e_i = w_i r_i``.  The original HK estimator of
      Knapp & Hartung (2003) uses ``sum_i w_i r_i^2 / (n - 4)`` without the leverage
      correction; with fixed weights it equals the model-based F interval (verified
      against metafor 5.2.1 ``test="knha"`` in research-audit/check_metafor_dl.R).
      The output key ``hksj_factor`` is kept for backward compatibility and equals
      ``mhk_factor``.
    """
    J = (w[:, None] * model_jac(c, z)) if jac is None else jac
    e = w * ((predict(c, z) if pred is None else pred) - y)
    n = len(y)
    A = J.T @ J
    if Ainv is None:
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


def _covariance(c, y, w, z, sse, pred=None, jac=None, cache=None):
    """Local covariance, standard errors, correlations, leverage and Jacobian conditioning."""
    J = (w[:, None] * model_jac(c, z)) if jac is None else jac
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
    inv_ok = False
    try:
        if rank == 4:
            Ainv = np.linalg.inv(A)
            inv_ok = True
        else:
            Ainv = np.linalg.pinv(A)
    except np.linalg.LinAlgError:
        Ainv = np.linalg.pinv(A)
    if cache is not None and inv_ok:
        cache['Ainv'] = Ainv
        cache['J'] = J
        cache['A'] = A
    cov_z = s2 * Ainv
    se_z = np.sqrt(np.clip(np.diag(cov_z), 0.0, None))
    theta = np.exp(z) * SIGN
    se_theta = np.abs(theta) * se_z
    denom = np.sqrt(np.clip(np.outer(np.diag(cov_z), np.diag(cov_z)), 0.0, None))
    with np.errstate(divide='ignore', invalid='ignore'):
        corr = np.where(denom > 0, cov_z / denom, 0.0)
    np.fill_diagonal(corr, np.where(se_z > 0, 1.0, 0.0))
    # leverage and internally studentized weighted residuals (diagnostics only)
    h = np.einsum('ij,jk,ik->i', J, Ainv, J)
    e = w * (y - (predict(c, z) if pred is None else pred))
    with np.errstate(divide='ignore', invalid='ignore'):
        stud = np.where((1.0 - h) > 0, e / np.sqrt(np.maximum(s2 * (1.0 - h), 1e-300)), np.nan)
    return dict(cov_z=cov_z, se_z=se_z, se_theta=se_theta, corr=corr, rank=rank,
                condition_number=cond, jacobian_norm=float(np.linalg.norm(J)),
                leverage=h, studentized_residuals=stud)


def _heterogeneity(c, y, w, z, sse, residual_df, jac=None, Ainv=None):
    """Cochran Q, I^2, and DerSimonian-Laird / rescaled REML tau^2.

    The DL denominator is the regression form ``sum_i a_i (1 - h_ii)`` with ``a_i = w_i^2``
    and ``h_ii`` the leverage of the weighted Jacobian (the intercept-only shortcut
    ``sum a - sum a^2 / sum a`` is exact only when the design has a single column and
    understates tau^2 for a four-parameter curve).  Checked against metafor 5.2.1
    ``rma(..., method="DL")`` in research-audit/check_metafor_dl.R.
    """
    n = len(y)
    p = 4
    with np.errstate(over='ignore', under='ignore', divide='ignore', invalid='ignore'):
        v = 1.0 / (w * w)
    if not np.isfinite(v).all() or np.any(v <= 0):
        v = np.where(np.isfinite(v) & (v > 0), v, np.finfo(float).tiny)
    q = float(sse)
    i2 = max(0.0, (q - residual_df) / q) if q > 0 else 0.0
    with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
        a = 1.0 / v
    J = (w[:, None] * model_jac(c, z)) if jac is None else jac
    with np.errstate(over='ignore', invalid='ignore'):
        A = J.T @ J
    if not np.isfinite(A).all():
        Ainv = np.zeros((4, 4))
    elif Ainv is None:
        try:
            Ainv = np.linalg.inv(A)
        except np.linalg.LinAlgError:
            Ainv = np.linalg.pinv(A)
    with np.errstate(over='ignore', invalid='ignore'):
        h = np.einsum('ij,jk,ik->i', J, Ainv, J)
    if not np.isfinite(h).all():
        h = np.zeros_like(h)
    with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
        denom = float(np.sum(a * (1.0 - h)))
    if not np.isfinite(denom) or denom <= 0:
        denom = 0.0
    tau_dl = max(0.0, (q - residual_df) / denom) if denom > 0 else 0.0
    # REML for tau^2 after rescaling v so that the fitted residual scale is 1
    s2 = sse / max(n - p, 1)
    with np.errstate(over='ignore', invalid='ignore'):
        v_hat = v * s2
    if not np.isfinite(v_hat).all() or np.any(v_hat <= 0):
        v_hat = np.where(np.isfinite(v_hat) & (v_hat > 0), v_hat, np.finfo(float).tiny)
    terms_cache = _ModelTermsCache(c, store={})

    def neg_reml(log_tau2):
        tau2 = float(np.exp(log_tau2))
        with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
            wt = 1.0 / np.sqrt(v_hat + tau2)
            if not np.isfinite(wt).all():
                return 1e12
            try:
                best = _fit_full(c, y, wt, [np.asarray(z, float), (L + H) / 2], cache=terms_cache)
            except (ValueError, np.linalg.LinAlgError, FloatingPointError):
                return 1e12
            if best is None or not np.isfinite(best[0]):
                return 1e12
            sse_t, rt = best
            zt = rt.x
            Jt = wt[:, None] * model_jac(c, zt)
            try:
                sign, logdet = np.linalg.slogdet(Jt.T @ Jt)
            except np.linalg.LinAlgError:
                return 1e12
            if sign <= 0 or not np.isfinite(logdet):
                return 1e12
            val = float(np.sum(np.log(v_hat + tau2)) + logdet + sse_t)
        return val if np.isfinite(val) else 1e12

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
                i_squared=float(i2), tau2_dl=float(tau_dl), tau2_dl_denominator=float(denom),
                tau2_reml=float(tau_reml),
                note='Q equals the weighted SSE; DL denominator is sum a_i (1 - h_ii) (metafor regression form); REML uses variances rescaled by the residual scale.')


def _restricted_fit_weights(c, y, w, start):
    """Full fit with given weights, warm-started at ``start``."""
    w_fit, w_scale = _fit_weights(w)
    fun, jac = _fit_fun_jac(c, y, w_fit)
    r = least_squares(fun, np.clip(start, L, H), jac=jac, bounds=(L, H), **_FIT_KW)
    sse = float(r.fun @ r.fun) * w_scale * w_scale
    return sse, r.x, _fit_success(r, sse)


def _variance_trend(groups, fitted):
    """Spearman trend of the stage-one log residual variance against concentration / fitted slope.

    A significant positive trend means the constant-prior empirical-Bayes model
    ``s_i^2 ~ s0^2 F(df_i, d0)`` is questionable (noise grows with concentration, as in
    real time-kill data near the detection limit); the diagnostic reports it without
    changing the weights.
    """
    c = np.array([g['concentration'] for g in groups], float)
    s2 = np.array([g['variance'] * float(g.get('sxx', 1.0)) for g in groups], float)
    fitted = np.asarray(fitted, float)
    out = dict(n=int(len(c)))
    ok = np.isfinite(s2) & (s2 > 0)
    pos = (c > 0) & ok
    if int(pos.sum()) >= 5 and np.std(np.log(c[pos])) > 0 and np.std(np.log(s2[pos])) > 0:
        rho, p = spearmanr(np.log(c[pos]), np.log(s2[pos]))
        out['log_concentration'] = dict(spearman_rho=float(rho), p_value=float(p), n=int(pos.sum()))
    if int(ok.sum()) >= 5 and np.std(np.abs(fitted[ok])) > 0 and np.std(np.log(s2[ok])) > 0:
        rho, p = spearmanr(np.abs(fitted[ok]), np.log(s2[ok]))
        out['absolute_fitted_slope'] = dict(spearman_rho=float(rho), p_value=float(p), n=int(ok.sum()))
    return out


def _stage_one_summary(groups):
    """Aggregate of the per-trajectory stage-one diagnostics (additive, descriptive)."""
    def col(key):
        return [g[key] for g in groups if g.get(key) is not None]

    rho, dw, cp, hr = col('lag1_autocorrelation'), col('durbin_watson'), col('curvature_p'), col('hc3_ratio')
    repeated = [g['group'] for g in groups if g.get('repeated_minimum')]
    return dict(
        groups=len(groups),
        median_lag1_autocorrelation=float(np.median(rho)) if rho else None,
        max_abs_lag1_autocorrelation=float(np.max(np.abs(rho))) if rho else None,
        median_durbin_watson=float(np.median(dw)) if dw else None,
        min_curvature_p_value=float(np.min(cp)) if cp else None,
        n_curvature_flags=int(sum(1 for p in cp if p is not None and p < 0.05)),
        median_hc3_ratio=float(np.median(hr)) if hr else None,
        max_hc3_ratio=float(np.max(hr)) if hr else None,
        n_repeated_minimum=int(len(repeated)),
        repeated_minimum_groups=repeated,
        note=('Per-trajectory diagnostics; they never change slopes, variances or weights. '
              'curvature flags are unadjusted (p < 0.05 per trajectory); repeated minimum values '
              'suggest left-censoring or clamping at a detection limit, which the uncensored '
              'stage-one OLS slope does not model.'),
    )


def _diagnostics(c, y, w, z, sse, se_theta, names=NAMES, group_keys=None, jac=None):
    """Goodness of fit, pure-error lack-of-fit, influence and weight summary."""
    n = len(y)
    p = 4
    df = max(n - p, 1)
    # weighted R^2 (weights are precisions)
    prec = w * w
    ybar = float(np.sum(prec * y) / np.sum(prec))
    sst = float(np.sum(prec * (y - ybar) ** 2))
    r2 = 1.0 - sse / sst if sst > 0 else None
    adj = 1.0 - (1.0 - r2) * (n - 1) / df if r2 is not None and df > 0 else None
    sigma = float(np.sqrt(sse / df))
    # Gaussian profile log-likelihood with fixed relative variances v_i = 1 / w_i^2:
    #   -2 l = n log(SSE / n) + sum log(v_i) + const.  The sum log(v_i) term is constant
    # across parameters for one weight vector but differs between methods, so it must be
    # kept for AIC/BIC comparisons across methods.  k counts the 4 mean parameters and the
    # profiled scale (p + 1).
    v = 1.0 / (w * w)
    sse_ll = max(float(sse), 1e-300)
    ll = -0.5 * (n * (np.log(2 * np.pi * sse_ll / n) + 1.0) + float(np.sum(np.log(v))))
    k = p + 1
    aic = float(-2 * ll + 2 * k)
    bic = float(-2 * ll + k * np.log(n))
    aicc = float(aic + 2.0 * k * (k + 1) / (n - k - 1)) if n > k + 1 else None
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
    J = (w[:, None] * model_jac(c, z)) if jac is None else jac
    A = J.T @ J
    idx = np.arange(n)
    for i in range(n):
        keep = idx != i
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
                flagged.append(dict(index=int(i),
                                    group=(None if group_keys is None else group_keys[int(i)]),
                                    cooks_distance=float(cooks[i]),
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
                log_likelihood=float(ll), aic=aic, bic=bic, aicc=aicc,
                lack_of_fit=lof, influence=influence,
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
        self.solved = [(float(z_best[j]), z_best.copy())]
        self.failed = 0
        self.retries = 0
        self.retry_successes = 0
        self.endpoint_records = {}

    def eval(self, q):
        q = float(q)
        if q in self.cache:
            return self.cache[q]
        start = min(self.solved, key=lambda kv: abs(kv[0] - q))[1] if self.solved else self.z_best
        sse, zfull, ok = _restricted_fit(self.c, self.y, self.w, self.j, q, start)
        if not ok or not np.isfinite(sse):
            for alt in (self.z_best, (L + H) / 2.0):
                if np.array_equal(alt, start):
                    continue
                self.retries += 1
                sse2, zfull2, ok2 = _restricted_fit(self.c, self.y, self.w, self.j, q, alt)
                if ok2 and np.isfinite(sse2):
                    sse, zfull, ok = sse2, zfull2, True
                    self.retry_successes += 1
                    break
        if not ok or not np.isfinite(sse):
            self.failed += 1
            self.cache[q] = (np.inf, None, False)
        else:
            self.cache[q] = (sse, zfull, True)
            self.solved.append((q, zfull))
        return self.cache[q]

    def eval_ok(self, q):
        return bool(self.eval(q)[2])

    def delta(self, q):
        sse = self.eval(q)[0]
        if not np.isfinite(sse):
            return np.inf
        if self.sse_base <= 0:
            return 0.0 if sse <= 0 else np.inf
        return float(self.n / 2.0 * np.log(max(sse / self.sse_base, 1.0)))


def _bisect_crossing(profile, threshold, inside, outside):
    """Bisection fallback keeping ``inside`` (delta <= threshold) and ``outside`` (delta > threshold)."""
    a, b = inside, outside
    for _ in range(60):
        m = 0.5 * (a + b)
        if hasattr(profile, 'eval_ok') and not profile.eval_ok(m):
            return None
        dm = profile.delta(m)
        if not np.isfinite(dm):
            return None
        if dm <= threshold:
            a = m
        else:
            b = m
        if abs(b - a) <= _INTERVAL_TOL:
            break
    return 0.5 * (a + b)


def _find_endpoint(profile, threshold, direction, h0, record=None):
    """Locate the profile crossing on one side of the estimate.

    Continues outward from the estimate with geometrically growing steps until the
    profile rises above ``threshold``, then refines the bracket with Brent's method.
    Failed restricted fits are retried with smaller steps and never treated as a
    crossing; non-monotone profiles are refined with an adaptive sub-grid so the
    first crossing is reported.  Returns ``(q, at_bound, delta)``.
    """
    j = profile.j
    z0 = float(profile.z_best[j])
    bound = H[j] if direction > 0 else L[j]
    span = abs(bound - z0)
    rec = record if record is not None else {}
    store = record is None and hasattr(profile, 'endpoint_records')

    def finish(q, at_bound, delta, fit_failed, non_monotone, refined):
        rec.update(fit_failed=bool(fit_failed), non_monotone=bool(non_monotone), refined=bool(refined))
        if store:
            profile.endpoint_records[(direction, float(threshold))] = rec
        return q, at_bound, delta

    if span <= 0:
        return finish(z0, True, 0.0, False, False, False)
    step = min(max(h0, 1e-3), span)
    inside = z0
    d_in = 0.0
    q = z0
    prev_d = 0.0
    non_monotone = False
    tol = 1e-8 * max(1.0, float(threshold))
    n_fail = 0
    min_step = 1e-12 * max(1.0, span)
    for _ in range(200):
        if n_fail >= 8 or (n_fail > 0 and step < min_step):
            return finish(inside, False, d_in, True, non_monotone, False)
        q_next = min(H[j], z0 + step) if direction > 0 else max(L[j], z0 - step)
        if q_next == q:
            d_bound = profile.delta(bound)
            if not np.isfinite(d_bound):
                return finish(inside, False, d_in, True, non_monotone, False)
            return finish(bound, True, d_bound, False, non_monotone, False)
        ok = profile.eval_ok(q_next) if hasattr(profile, 'eval_ok') else True
        if not ok:
            found = False
            trial = step * 0.5
            for _ in range(4):
                q_try = min(H[j], z0 + trial) if direction > 0 else max(L[j], z0 - trial)
                if q_try == q or q_try == q_next:
                    trial *= 0.5
                    continue
                ok_try = profile.eval_ok(q_try) if hasattr(profile, 'eval_ok') else True
                if ok_try:
                    q_next = q_try
                    step = trial
                    found = True
                    break
                trial *= 0.5
            if not found:
                return finish(inside, False, d_in, True, non_monotone, False)
            n_fail += 1
        d = profile.delta(q_next)
        if not np.isfinite(d):
            return finish(inside, False, d_in, True, non_monotone, False)
        if (q_next - q) * direction > 0 and d < prev_d - tol:
            non_monotone = True
        if d > threshold:
            outside, d_out = q_next, d
            break
        inside, d_in = q_next, d
        prev_d = d
        q = q_next
        if abs(q - bound) <= 1e-12:
            return finish(bound, True, d, False, non_monotone, False)
        step *= 1.6
    else:
        return finish(inside, False, d_in, True, non_monotone, False)
    refined = False
    if non_monotone:
        n_sub = 8
        prev_q, prev_d = inside, d_in
        sub_outside, sub_d_out = outside, d_out
        for k in range(1, n_sub):
            frac = k / n_sub
            qk = inside + (outside - inside) * frac
            okk = profile.eval_ok(qk) if hasattr(profile, 'eval_ok') else True
            if not okk:
                continue
            dk = profile.delta(qk)
            if not np.isfinite(dk):
                continue
            if dk > threshold:
                sub_outside, sub_d_out = qk, dk
                break
            prev_q, prev_d = qk, dk
        inside, d_in = prev_q, prev_d
        outside, d_out = sub_outside, sub_d_out
        refined = True
    lo, hi = (inside, outside) if direction > 0 else (outside, inside)
    g_lo = d_in - threshold
    g_hi = d_out - threshold
    q_root = None
    if np.isfinite(g_lo) and np.isfinite(g_hi) and g_lo <= 0 and g_hi >= 0:
        try:
            q_root = brentq(lambda t: profile.delta(t) - threshold, lo, hi,
                            xtol=_INTERVAL_TOL, rtol=1e-9, maxiter=80)
        except (ValueError, RuntimeError):
            q_root = None
    if q_root is None:
        q_root = _bisect_crossing(profile, threshold, inside, outside)
    if q_root is None:
        return finish(inside, False, d_in, True, non_monotone, refined)
    d_root = profile.delta(q_root)
    if not np.isfinite(d_root):
        return finish(inside, False, d_in, True, non_monotone, refined)
    return finish(float(q_root), False, d_root, False, non_monotone, refined)


def _profile_intervals(profs, z_best, n, h0_by_param, extra_thresholds=None, threshold=None):
    """Compute profile intervals for all four parameters from prepared profiles.

    ``extra_thresholds`` optionally maps parameter name -> (threshold, label) to
    compute additional crossings (e.g. HC3-inflated thresholds) from the same cache.
    """
    if threshold is None:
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
                copy.update(threshold_factor=1.0, hksj_factor=float(q_mult), mhk_factor=float(q_mult), type='profile_F_hksj')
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
                                           hksj_factor=float(q_mult), mhk_factor=float(q_mult),
                                           confidence=0.95, type='profile_F_hksj', method='continuation_brent')
    return out, threshold


def _familywise_intervals(profs, z_best, n, h0_by_param, confidence=0.95, family_size=4):
    """Multiplicity-adjusted profile intervals for the four-parameter curve.

    Four marginal 95% profile intervals do not cover all four parameters jointly at 95%.
    Two standard families are computed from the same profile cache:

    * ``scheffe`` -- projection of the joint confidence region,
      ``F_j <= family_size * F(family_size, n - 4; confidence)`` (Scheffe 1953);
    * ``bonferroni`` -- ``F_j <= F(1, n - 4; 1 - (1 - confidence) / family_size)``.

    Returns ``{name: {'scheffe': {...}, 'bonferroni': {...}}}``.  Both are conditional on
    the same model, bounds and weights as the marginal intervals and are never narrower.
    """
    df = n - 4
    thresholds = dict(
        bonferroni=float(0.5 * n * np.log1p(f_dist.ppf(1.0 - (1.0 - confidence) / family_size, 1, df) / df)),
        scheffe=float(0.5 * n * np.log1p(family_size * f_dist.ppf(confidence, family_size, df) / df)),
    )
    out = {}
    for j, name in enumerate(NAMES):
        prof = profs[j]
        h0 = h0_by_param[j]
        entry = {}
        for label in ('bonferroni', 'scheffe'):
            thr = thresholds[label]
            q_lo, lo_b, d_lo = _find_endpoint(prof, thr, -1, h0)
            q_hi, hi_b, d_hi = _find_endpoint(prof, thr, +1, h0)
            v_lo, v_hi = float(np.exp(q_lo) * SIGN[j]), float(np.exp(q_hi) * SIGN[j])
            if v_lo <= v_hi:
                low_val, high_val, low_b, high_b, dl, dh = v_lo, v_hi, lo_b, hi_b, d_lo, d_hi
            else:
                low_val, high_val, low_b, high_b, dl, dh = v_hi, v_lo, hi_b, lo_b, d_hi, d_lo
            entry[label] = dict(low=low_val, high=high_val, low_at_bound=bool(low_b), high_at_bound=bool(high_b),
                                delta_nll_low=float(dl), delta_nll_high=float(dh), threshold=float(thr),
                                confidence=confidence, family_size=family_size,
                                type='profile_F_' + label, method='continuation_brent')
        out[name] = entry
    return out, thresholds


def _hc3_intervals(profs, z_best, n, h0_by_param, hc3_factors):
    """Per-parameter HC3-inflated profile intervals (opt-in calibration).

    Uses the same profile cache as the marginal intervals.  The threshold for
    parameter ``j`` is ``0.5 * n * log1p(q_j * F(1, n - 4; 0.95) / (n - 4))``
    with ``q_j = max(1, hc3_factor_j)``; a non-finite factor uses ``1e9`` so the
    interval reaches the parameter-box bound.  Intervals are never narrower than
    the marginal F intervals.
    """
    fcrit = float(f_dist.ppf(0.95, 1, n - 4))
    thresholds = {}
    out = {}
    for j, name in enumerate(NAMES):
        q = float(hc3_factors[j])
        if not np.isfinite(q):
            q = 1e9
        q = max(1.0, q)
        thr = float(0.5 * n * np.log1p(q * fcrit / (n - 4)))
        thresholds[name] = thr
        prof = profs[j]
        h0 = h0_by_param[j]
        q_lo, lo_b, d_lo = _find_endpoint(prof, thr, -1, h0)
        q_hi, hi_b, d_hi = _find_endpoint(prof, thr, +1, h0)
        v_lo, v_hi = float(np.exp(q_lo) * SIGN[j]), float(np.exp(q_hi) * SIGN[j])
        if v_lo <= v_hi:
            low_val, high_val, low_b, high_b, dl, dh = v_lo, v_hi, lo_b, hi_b, d_lo, d_hi
        else:
            low_val, high_val, low_b, high_b, dl, dh = v_hi, v_lo, hi_b, lo_b, d_hi, d_lo
        out[name] = dict(low=low_val, high=high_val, low_at_bound=bool(low_b), high_at_bound=bool(high_b),
                         delta_nll_low=float(dl), delta_nll_high=float(dh), threshold=float(thr),
                         threshold_factor=float(q), hc3_factor=float(q), confidence=0.95,
                         type='profile_F_hc3', method='continuation_brent')
    return out, thresholds
def _one_sided_thresholds(n):
    """One-sided boundary thresholds on the delta-NLL and LR scales.

    The asymptotic boundary reference is ``0.5*chi2_0 + 0.5*chi2_1`` (Chernoff
    1954; Self & Liang 1987; Cowan et al. 2011), whose 95% one-sided threshold is
    ``chi2_{1,0.90}`` on the LR scale.  The finite-sample analogue maps
    ``F(1, n-4; 0.90)`` to delta-NLL with the same ``0.5*n*log1p(F/(n-4))``
    conversion used for the two-sided profile intervals.
    """
    thr = finite_sample_threshold(n, 4, _ONE_SIDED_QUANTILE)
    return dict(
        threshold=thr,
        threshold_lr=(float(2.0 * thr) if thr is not None else None),
        threshold_chi2=float(0.5 * chi2_dist.ppf(_ONE_SIDED_QUANTILE, 1)),
        threshold_chi2_lr=float(chi2_dist.ppf(_ONE_SIDED_QUANTILE, 1)),
        two_sided_threshold=finite_sample_threshold(n, 4),
        confidence=_ONE_SIDED_CONFIDENCE,
        threshold_type='finite_sample_F_one_sided',
    )


def _boundary_status(z0, j, at_bound_flag=False):
    """Classify the point estimate as ``at_bound``, ``near_bound`` or ``interior``.

    ``at_bound`` uses a log-distance tolerance of ``1e-5`` (strictly less);
    ``near_bound`` uses ``_NEAR_BOUND_TOL = 0.5`` (inclusive), about a 1.65x
    factor to the nearest natural box bound.
    """
    if at_bound_flag:
        return 'at_bound'
    if z0 is None:
        return None
    dist = min(float(z0) - L[j], H[j] - float(z0))
    if dist < _AT_BOUND_TOL:
        return 'at_bound'
    if dist <= _NEAR_BOUND_TOL:
        return 'near_bound'
    return 'interior'


def _natural_bound_side(z0, j):
    """Natural-scale box side (``lower``/``upper``) nearest to the log estimate."""
    if z0 is None:
        return None
    log_side = 'lower' if (float(z0) - L[j]) <= (H[j] - float(z0)) else 'upper'
    if SIGN[j] > 0:
        return log_side
    return 'upper' if log_side == 'lower' else 'lower'


def _boundary_profile_intervals(profs, z_best, intervals, n, h0_by_param, boundary, threshold):
    """One-sided boundary profile intervals (opt-in; computed after R10 diagnostics).

    ``at_bound`` parameters get an exact one-sided interval: the endpoint on the
    box side is fixed at the natural box boundary and the interior endpoint is
    found with the finite-sample ``F(1, n-4; 0.90)`` threshold.  ``near_bound``
    parameters get the same construction marked ``approximate=True`` and
    ``applicable=False``; if the profile already exceeds the one-sided threshold
    at the box boundary, the bound-side endpoint is the crossing between the
    estimate and the boundary instead.  Interior parameters report only the
    two-sided reference and thresholds (``low``/``high`` are ``None``).  The
    function appends profile-cache points through ``_find_endpoint``; it is
    called after the R10 diagnostics so those cache-based fields are unaffected.
    """
    thr = _one_sided_thresholds(n)
    one_sided_threshold = thr['threshold']
    out = {}
    for j, name in enumerate(NAMES):
        prof = profs[j]
        z0 = float(z_best[j])
        iv = intervals.get(name, {})
        two_low = iv.get('low')
        two_high = iv.get('high')
        two_thr = iv.get('threshold', threshold)
        two_low = float(two_low) if (two_low is not None and np.isfinite(two_low)) else None
        two_high = float(two_high) if (two_high is not None and np.isfinite(two_high)) else None
        two_thr = float(two_thr) if (two_thr is not None and np.isfinite(two_thr)) else None
        status = _boundary_status(z0, j, bool(boundary.get(name, False)))
        bound_side = _natural_bound_side(z0, j) if status in ('at_bound', 'near_bound') else None
        entry = dict(
            applicable=False, approximate=False, boundary_status=status,
            bound_side=bound_side, one_sided=False, side=None,
            low=None, high=None, low_at_bound=None, high_at_bound=None,
            delta_nll_low=None, delta_nll_high=None, fit_failed=None, open_internal=False,
            threshold=thr['threshold'], threshold_lr=thr['threshold_lr'],
            threshold_chi2=thr['threshold_chi2'], threshold_chi2_lr=thr['threshold_chi2_lr'],
            threshold_type=thr['threshold_type'], confidence=thr['confidence'],
            two_sided_low=two_low, two_sided_high=two_high, two_sided_threshold=two_thr,
            width_ratio=None, method='not_applicable', note='',
        )
        if one_sided_threshold is None:
            entry['note'] = ('n <= 4: the finite-sample one-sided threshold is undefined; the one-sided '
                             'boundary interval is not computed. Two-sided reference and asymptotic '
                             'chi-square reference are reported for context.')
            out[name] = entry
            continue
        if status == 'interior':
            entry['note'] = ('Point estimate is interior to the parameter box; the one-sided boundary '
                             'threshold and interval are not applicable. Two-sided profile reference and '
                             'thresholds are reported for context.')
            out[name] = entry
            continue
        log_side = 'lower' if (z0 - L[j]) <= (H[j] - z0) else 'upper'
        log_bound = L[j] if log_side == 'lower' else H[j]
        direction = +1 if log_side == 'lower' else -1
        h0 = h0_by_param[j] if h0_by_param is not None else 0.01
        q_int, at_bound_int, d_int = _find_endpoint(prof, one_sided_threshold, direction, h0)
        val_int = float(np.exp(q_int) * SIGN[j])
        rec_int = (prof.endpoint_records.get((direction, float(one_sided_threshold)), {})
                   if hasattr(prof, 'endpoint_records') else {})
        fit_failed = bool(rec_int.get('fit_failed', False))
        d_bound = prof.delta(log_bound)
        d_bound = float(d_bound) if np.isfinite(d_bound) else None
        d_int = float(d_int) if np.isfinite(d_int) else None
        open_internal = bool(at_bound_int)
        bound_crossing = bool(d_bound is not None and d_bound > one_sided_threshold)
        if bound_crossing:
            q_bound, at_bound_bound, d_bound_cross = _find_endpoint(
                prof, one_sided_threshold, -direction, h0)
            bound_val = float(np.exp(q_bound) * SIGN[j])
            bound_at_bound = bool(at_bound_bound)
            d_bound_val = float(d_bound_cross) if np.isfinite(d_bound_cross) else None
            rec_bound = (prof.endpoint_records.get((-direction, float(one_sided_threshold)), {})
                         if hasattr(prof, 'endpoint_records') else {})
            fit_failed = fit_failed or bool(rec_bound.get('fit_failed', False))
        else:
            bound_val = float(np.exp(log_bound) * SIGN[j])
            bound_at_bound = True
            d_bound_val = d_bound
        if bound_side == 'lower':
            low, high = bound_val, val_int
            low_at_bound, high_at_bound = bound_at_bound, bool(at_bound_int)
            d_low, d_high = d_bound_val, d_int
        else:
            low, high = val_int, bound_val
            low_at_bound, high_at_bound = bool(at_bound_int), bound_at_bound
            d_low, d_high = d_int, d_bound_val
        two_width = (two_high - two_low) if (two_low is not None and two_high is not None) else None
        width_ratio = None
        if two_width is not None and two_width > 0:
            ratio = float((high - low) / two_width)
            width_ratio = ratio if np.isfinite(ratio) else None
        two_low_bound = iv.get('low_at_bound')
        two_high_bound = iv.get('high_at_bound')
        if two_low_bound is None or two_high_bound is None:
            two_one_sided = True
        else:
            two_one_sided = bool(two_low_bound != two_high_bound)
        if status == 'at_bound':
            if open_internal:
                note = ('Point estimate is at the natural %s box bound; the profile does not cross the '
                        'one-sided threshold on the interior side within the box (flat profile), so the '
                        'interval spans the box and is not an exact one-sided interval.') % bound_side
            else:
                note = ('Point estimate is at the natural %s box bound; the %s endpoint is fixed at the box '
                        'boundary and the interior endpoint uses the finite-sample F(1, n-4; 0.90) one-sided '
                        'threshold mapped to delta-NLL. The asymptotic 0.5*chi2_0 + 0.5*chi2_1 reference is '
                        'reported as threshold_chi2.') % (bound_side, bound_side)
            approximate = False
        else:
            if open_internal:
                note = ('Point estimate is near (not at) the natural %s box bound (log distance <= %.2f); '
                        'this one-sided interval is approximate: the profile does not cross the one-sided '
                        'threshold on the interior side within the box (flat profile), so the interval spans '
                        'the box and is not an exact one-sided interval.') % (bound_side, _NEAR_BOUND_TOL)
            elif bound_crossing:
                note = ('Point estimate is near (not at) the natural %s box bound (log distance <= %.2f); '
                        'this one-sided interval is approximate: the profile already exceeds the one-sided '
                        'threshold at the box boundary, so the bound-side endpoint is the crossing between '
                        'the estimate and the box boundary, and the interior endpoint uses the finite-sample '
                        'F(1, n-4; 0.90) one-sided threshold. Not eligible as an exact boundary interval.') % (
                            bound_side, _NEAR_BOUND_TOL)
            else:
                note = ('Point estimate is near (not at) the natural %s box bound (log distance <= %.2f); '
                        'this one-sided interval is approximate: the %s endpoint is fixed at the box boundary '
                        'and the interior endpoint uses the finite-sample F(1, n-4; 0.90) one-sided threshold. '
                        'Not eligible as an exact boundary interval.') % (bound_side, _NEAR_BOUND_TOL, bound_side)
            approximate = True
        if fit_failed:
            note += ' An endpoint fit failed; the interval is not reliable.'
        applicable = bool(status == 'at_bound' and two_one_sided and not open_internal
                          and not fit_failed and not bound_crossing)
        entry.update(
            applicable=applicable, approximate=approximate, one_sided=True,
            side=('upper' if bound_side == 'lower' else 'lower'),
            low=float(low), high=float(high), low_at_bound=bool(low_at_bound),
            high_at_bound=bool(high_at_bound), delta_nll_low=d_low, delta_nll_high=d_high,
            fit_failed=fit_failed, open_internal=open_internal,
            width_ratio=width_ratio, method='continuation_brent', note=note,
        )
        out[name] = entry
    return out


def _profile_shape(profile, z0, threshold):
    """Monotonicity and evaluation summary from the profile cache (no new fits)."""
    points = []
    for q, (sse, zfull, ok) in profile.cache.items():
        if not ok or not np.isfinite(sse):
            continue
        if profile.sse_base <= 0:
            d = 0.0 if sse <= 0 else np.inf
        else:
            d = float(profile.n / 2.0 * np.log(max(sse / profile.sse_base, 1.0)))
        if np.isfinite(d):
            points.append((float(q), d))
    tol = 1e-8 * max(1.0, float(threshold))
    lower = sorted(((q, d) for q, d in points if q < z0), key=lambda p: abs(p[0] - z0))
    upper = sorted(((q, d) for q, d in points if q > z0), key=lambda p: abs(p[0] - z0))

    def non_decreasing(seq):
        return all(b >= a - tol for a, b in zip(seq, seq[1:]))

    return dict(monotone=bool(non_decreasing([d for _, d in lower]) and non_decreasing([d for _, d in upper])),
                n_finite_evaluations=len(points))


def _grid_shape(points, estimate, threshold):
    """Shape metrics from the reported uniform profile grid (sorted by natural value)."""
    deltas = [p.get('delta_nll') for p in points]
    finite = [d for d in deltas if d is not None and np.isfinite(d)]
    crossings = 0
    for a, b in zip(deltas, deltas[1:]):
        if a is None or b is None:
            continue
        if (a <= threshold < b) or (b <= threshold < a):
            crossings += 1
    values = [p['value'] for p in points]
    monotone = None
    violations = 0
    local_minima = 0
    if points:
        est_idx = min(range(len(points)), key=lambda i: abs(values[i] - estimate))
        left = [d for d in deltas[:est_idx + 1] if d is not None]
        right = [d for d in deltas[est_idx:] if d is not None]
        tol = 1e-8 * max(1.0, float(threshold))
        for a, b in zip(left, left[1:]):
            if b > a + tol:
                violations += 1
        for a, b in zip(right, right[1:]):
            if b < a - tol:
                violations += 1
        monotone = violations == 0
        for i in range(1, len(deltas) - 1):
            if i == est_idx:
                continue
            a, b, c = deltas[i - 1], deltas[i], deltas[i + 1]
            if a is None or b is None or c is None:
                continue
            if b < a and b < c:
                local_minima += 1
    return dict(
        max_grid_delta_nll=(float(max(finite)) if finite else None),
        grid_threshold_crossings=int(crossings),
        grid_monotone=monotone,
        grid_monotone_violations=int(violations),
        grid_local_minima=int(local_minima),
        grid_failed_points=int(sum(1 for d in deltas if d is None)),
    )


def _asymmetry_log(low, high, estimate):
    if low is None or high is None or estimate is None:
        return None
    if not all(np.isfinite(v) for v in (low, high, estimate)):
        return None
    if low == 0 or high == 0 or estimate == 0:
        return None
    return float(np.log(abs(high / estimate)) - np.log(abs(estimate / low)))


def _empty_profile_summary(status):
    return dict(
        n_identified=0, n_practical_non_identifiable=0, n_structural_non_identifiable=0,
        n_boundary_constrained=0, n_fit_failed=0, n_exact_fit=(4 if status == 'exact_fit' else 0),
        n_not_assessed=(4 if status == 'not_assessed' else 0),
        structural_candidate=False, any_one_sided=False, any_fit_failed=False, any_non_monotone=False,
    )


def _empty_shape_summary(status):
    return dict(
        n_two_sided=0, n_one_sided_boundary=0, n_one_sided_open=0, n_flat=0,
        n_multi_root=0, n_fit_failed=0,
        n_exact_fit=(4 if status == 'exact_fit' else 0),
        n_not_assessed=(4 if status == 'not_assessed' else 0),
        n_structural_candidate=0, n_practical_non_identifiable=0, n_practical=0,
        n_boundary_one_sided=0,
        structural_candidate=False, any_practical_non_identifiable=False,
        any_multi_root=False, any_boundary_one_sided=False,
    )


def _profile_diagnostics(profs, z_best, intervals, profiles, threshold, boundary, status):
    """Raue (2009) style profile classification and shape diagnostics (read-only)."""
    criterion = ('Profile shape and open-side classification from the continuation cache and the '
                 'reported grid; finite parameter box; conditional on the model, bounds and weights. '
                 'F(1, n-4) threshold mapped to delta-NLL (not the asymptotic chi-square_1 threshold).')
    if status == 'EXACT_FIT':
        out = {}
        for j, name in enumerate(NAMES):
            prof = profs[j] if profs else None
            out[name] = dict(
                classification='exact_fit', open_lower=None, open_upper=None,
                low_at_bound=None, high_at_bound=None, one_sided=None, profile_flat=None,
                boundary_constrained=bool(boundary.get(name, False)),
                shape_class='exact_fit', non_identifiability='exact_fit',
                multi_root=None, flat=None, one_sided_crossing=None, two_sided_crossing=None,
                boundary_side=None, one_sided_interval_eligible=False, near_boundary=False,
                boundary_status=None,
                low_fit_failed=False, high_fit_failed=False,
                monotone=None, non_monotone_refined=False,
                delta_nll_at_lower_bound=None, delta_nll_at_upper_bound=None,
                max_grid_delta_nll=None, grid_threshold_crossings=None,
                grid_monotone=None, grid_monotone_violations=None, grid_local_minima=None,
                grid_failed_points=None, asymmetry_log=None,
                n_evaluations=(len(prof.cache) if prof is not None else 0),
                n_finite_evaluations=0,
                n_failed=(int(prof.failed) if prof is not None else 0),
                n_retries=(int(getattr(prof, 'retries', 0)) if prof is not None else 0),
                n_retry_successes=(int(getattr(prof, 'retry_successes', 0)) if prof is not None else 0),
                threshold=float(threshold), method='not_assessed_exact_fit')
        return dict(status='exact_fit', reason='exact_fit_sse_zero', criterion=criterion,
                    parameters=out, summary=_empty_profile_summary('exact_fit'),
                    shape_summary=_empty_shape_summary('exact_fit'))
    if status != 'GRID_CONSISTENT':
        out = {}
        for j, name in enumerate(NAMES):
            prof = profs[j] if profs else None
            out[name] = dict(
                classification='not_assessed', open_lower=None, open_upper=None,
                low_at_bound=None, high_at_bound=None, one_sided=None, profile_flat=None,
                boundary_constrained=bool(boundary.get(name, False)),
                shape_class='not_assessed', non_identifiability='not_assessed',
                multi_root=None, flat=None, one_sided_crossing=None, two_sided_crossing=None,
                boundary_side=None, one_sided_interval_eligible=False, near_boundary=False,
                boundary_status=None,
                low_fit_failed=False, high_fit_failed=False,
                monotone=None, non_monotone_refined=False,
                delta_nll_at_lower_bound=None, delta_nll_at_upper_bound=None,
                max_grid_delta_nll=None, grid_threshold_crossings=None,
                grid_monotone=None, grid_monotone_violations=None, grid_local_minima=None,
                grid_failed_points=None, asymmetry_log=None,
                n_evaluations=(len(prof.cache) if prof is not None else 0),
                n_finite_evaluations=0,
                n_failed=(int(prof.failed) if prof is not None else 0),
                n_retries=(int(getattr(prof, 'retries', 0)) if prof is not None else 0),
                n_retry_successes=(int(getattr(prof, 'retry_successes', 0)) if prof is not None else 0),
                threshold=float(threshold), method='not_assessed')
        return dict(status='not_assessed', reason='status_not_grid_consistent', criterion=criterion,
                    parameters=out, summary=_empty_profile_summary('not_assessed'),
                    shape_summary=_empty_shape_summary('not_assessed'))
    out = {}
    for j, name in enumerate(NAMES):
        prof = profs[j]
        iv = intervals.get(name, {})
        rec_lo = prof.endpoint_records.get((-1, float(threshold)), {}) if hasattr(prof, 'endpoint_records') else {}
        rec_hi = prof.endpoint_records.get((+1, float(threshold)), {}) if hasattr(prof, 'endpoint_records') else {}
        low_failed = bool(rec_lo.get('fit_failed', False))
        high_failed = bool(rec_hi.get('fit_failed', False))
        low_bound = bool(iv.get('low_at_bound', False))
        high_bound = bool(iv.get('high_at_bound', False))
        boundary_status = _boundary_status(float(z_best[j]), j, bool(boundary.get(name, False)))
        boundary_at_estimate = bool(boundary.get(name, False))
        at_bound_estimate = boundary_at_estimate or boundary_status == 'at_bound'
        boundary_side = (_natural_bound_side(float(z_best[j]), j)
                         if boundary_status in ('at_bound', 'near_bound') else None)
        shape = _profile_shape(prof, float(z_best[j]), threshold)
        if low_failed or high_failed:
            classification = 'fit_failed'
        elif low_bound and high_bound:
            classification = 'structural_non_identifiable'
        elif boundary_at_estimate:
            classification = 'boundary_constrained'
        elif low_bound or high_bound:
            classification = 'practical_non_identifiable'
        else:
            classification = 'identified'
        est_val = float(np.exp(z_best[j]) * SIGN[j])
        grid = _grid_shape(profiles.get(name, []), est_val, threshold)
        pts = profiles.get(name, [])
        non_monotone_refined = bool(rec_lo.get('refined', False) or rec_hi.get('refined', False))
        multi_root = bool((grid['grid_threshold_crossings'] or 0) > 2
                          or (grid['grid_local_minima'] or 0) > 0
                          or non_monotone_refined
                          or (shape['monotone'] is False))
        flat = bool(low_bound and high_bound)
        one_sided_crossing = bool(low_bound != high_bound)
        two_sided_crossing = bool((not low_bound) and (not high_bound))
        if low_failed or high_failed:
            shape_class = 'fit_failed'
        elif flat:
            shape_class = 'flat'
        elif multi_root:
            shape_class = 'multi_root'
        elif at_bound_estimate and one_sided_crossing:
            shape_class = 'one_sided_boundary'
        elif (not at_bound_estimate) and one_sided_crossing:
            shape_class = 'one_sided_open'
        else:
            shape_class = 'two_sided'
        if shape_class == 'fit_failed':
            non_ident = 'fit_failed'
        elif shape_class == 'flat':
            non_ident = 'structural_candidate'
        elif shape_class == 'one_sided_open':
            non_ident = 'practical'
        elif shape_class == 'multi_root':
            non_ident = 'none' if (two_sided_crossing or at_bound_estimate) else 'practical'
        else:
            non_ident = 'none'
        out[name] = dict(
            classification=classification,
            open_lower=low_bound, open_upper=high_bound,
            low_at_bound=low_bound, high_at_bound=high_bound,
            one_sided=bool(low_bound != high_bound),
            profile_flat=bool(low_bound and high_bound),
            boundary_constrained=boundary_at_estimate,
            shape_class=shape_class, non_identifiability=non_ident,
            multi_root=multi_root, flat=flat,
            one_sided_crossing=one_sided_crossing, two_sided_crossing=two_sided_crossing,
            boundary_side=boundary_side,
            one_sided_interval_eligible=bool(boundary_status == 'at_bound' and one_sided_crossing
                                             and not flat and not (low_failed or high_failed)),
            near_boundary=bool(boundary_status == 'near_bound'),
            boundary_status=boundary_status,
            low_fit_failed=low_failed, high_fit_failed=high_failed,
            monotone=bool(shape['monotone']),
            non_monotone_refined=non_monotone_refined,
            delta_nll_at_lower_bound=(pts[0].get('delta_nll') if pts else None),
            delta_nll_at_upper_bound=(pts[-1].get('delta_nll') if pts else None),
            max_grid_delta_nll=grid['max_grid_delta_nll'],
            grid_threshold_crossings=grid['grid_threshold_crossings'],
            grid_monotone=grid['grid_monotone'],
            grid_monotone_violations=grid['grid_monotone_violations'],
            grid_local_minima=grid['grid_local_minima'],
            grid_failed_points=grid['grid_failed_points'],
            asymmetry_log=_asymmetry_log(iv.get('low'), iv.get('high'), est_val),
            n_evaluations=int(len(prof.cache)),
            n_finite_evaluations=int(shape['n_finite_evaluations']),
            n_failed=int(prof.failed),
            n_retries=int(getattr(prof, 'retries', 0)),
            n_retry_successes=int(getattr(prof, 'retry_successes', 0)),
            threshold=float(threshold),
            method='continuation_brent',
        )
    summary = dict(
        n_identified=sum(1 for d in out.values() if d['classification'] == 'identified'),
        n_practical_non_identifiable=sum(1 for d in out.values() if d['classification'] == 'practical_non_identifiable'),
        n_structural_non_identifiable=sum(1 for d in out.values() if d['classification'] == 'structural_non_identifiable'),
        n_boundary_constrained=sum(1 for d in out.values() if d['classification'] == 'boundary_constrained'),
        n_fit_failed=sum(1 for d in out.values() if d['classification'] == 'fit_failed'),
        n_exact_fit=0, n_not_assessed=0,
        structural_candidate=any(d['classification'] == 'structural_non_identifiable' for d in out.values()),
        any_one_sided=any(bool(d['one_sided']) for d in out.values()),
        any_fit_failed=any(d['classification'] == 'fit_failed' for d in out.values()),
        any_non_monotone=any(not d['monotone'] for d in out.values()),
    )
    shape_summary = dict(
        n_two_sided=sum(1 for d in out.values() if d['shape_class'] == 'two_sided'),
        n_one_sided_boundary=sum(1 for d in out.values() if d['shape_class'] == 'one_sided_boundary'),
        n_one_sided_open=sum(1 for d in out.values() if d['shape_class'] == 'one_sided_open'),
        n_flat=sum(1 for d in out.values() if d['shape_class'] == 'flat'),
        n_multi_root=sum(1 for d in out.values() if d['shape_class'] == 'multi_root'),
        n_fit_failed=sum(1 for d in out.values() if d['shape_class'] == 'fit_failed'),
        n_exact_fit=0, n_not_assessed=0,
        n_structural_candidate=sum(1 for d in out.values() if d['non_identifiability'] == 'structural_candidate'),
        n_practical_non_identifiable=sum(1 for d in out.values() if d['non_identifiability'] == 'practical'),
        n_practical=sum(1 for d in out.values() if d['non_identifiability'] == 'practical'),
        n_boundary_one_sided=sum(1 for d in out.values() if d['shape_class'] == 'one_sided_boundary'),
        structural_candidate=any(d['non_identifiability'] == 'structural_candidate' for d in out.values()),
        any_practical_non_identifiable=any(d['non_identifiability'] == 'practical' for d in out.values()),
        any_multi_root=any(d['shape_class'] == 'multi_root' for d in out.values()),
        any_boundary_one_sided=any(d['shape_class'] == 'one_sided_boundary' for d in out.values()),
    )
    return dict(status='assessed', reason=None, criterion=criterion, parameters=out,
                summary=summary, shape_summary=shape_summary)


def _identifiability_summary(profile_diag, boundary, inference, status):
    """Top-level Raue (2009) identifiability summary for the two-stage profile."""
    criterion = ('Raue et al. (2009) profile-likelihood classification within the finite parameter box: '
                 'identified = both endpoints cross the F(1, n-4) threshold; practical_non_identifiable = '
                 'finite minimum but at least one side open at a bound; structural_non_identifiable = '
                 'profile stays below the threshold on both sides within the box (structural candidate, '
                 'not a global proof); boundary_constrained = point estimate at a box bound; '
                 'fit_failed = restricted refit failed after retries.')
    note = ('Finite box; conditional on the model, bounds and weights; F(1, n-4) threshold mapped to '
            'delta-NLL (not Raue chi-square_1). The OD-path profile.py reports open sides as lower/upper=None '
            'with openLower/openUpper; this two-stage block keeps the bound value in profile_intervals and '
            'reports open sides here. Point-estimate box constraints are in box_constrained when present.')
    rank = int(inference.get('jacobian_rank', 0)) if inference else 0
    if status == 'EXACT_FIT':
        return dict(status='exact_fit', criterion=criterion,
                    parameters={n: 'exact_fit' for n in NAMES},
                    open_sides={n: {'lower': None, 'upper': None} for n in NAMES},
                    one_sided_parameters=[], structural_candidates=[], practical_non_identifiable=[],
                    boundary_constrained=[n for n in NAMES if boundary.get(n)],
                    fit_failed=[], local_rank_deficient=bool(rank < 4), note=note,
                    shape_classes={n: 'exact_fit' for n in NAMES},
                    multi_root_parameters=[], boundary_one_sided_parameters=[])
    if status != 'GRID_CONSISTENT' or not profile_diag or profile_diag.get('status') != 'assessed':
        return dict(status='not_assessed', criterion=criterion,
                    parameters={n: 'not_assessed' for n in NAMES},
                    open_sides={n: {'lower': None, 'upper': None} for n in NAMES},
                    one_sided_parameters=[], structural_candidates=[], practical_non_identifiable=[],
                    boundary_constrained=[n for n in NAMES if boundary.get(n)],
                    fit_failed=[], local_rank_deficient=bool(rank < 4), note=note,
                    shape_classes={n: 'not_assessed' for n in NAMES},
                    multi_root_parameters=[], boundary_one_sided_parameters=[])
    params = profile_diag['parameters']
    classes = {n: params[n]['classification'] for n in NAMES}
    shape_classes = {n: params[n].get('shape_class') for n in NAMES}
    identified = [n for n in NAMES if classes[n] == 'identified']
    if len(identified) == 4:
        overall = 'identified'
    elif not identified:
        overall = 'not_identified'
    else:
        overall = 'partially_identified'
    return dict(
        status=overall, criterion=criterion, parameters=classes,
        open_sides={n: {'lower': bool(params[n]['open_lower']), 'upper': bool(params[n]['open_upper'])} for n in NAMES},
        one_sided_parameters=[n for n in NAMES if params[n]['one_sided']],
        structural_candidates=[n for n in NAMES if classes[n] == 'structural_non_identifiable'],
        practical_non_identifiable=[n for n in NAMES if classes[n] == 'practical_non_identifiable'],
        boundary_constrained=[n for n in NAMES if classes[n] == 'boundary_constrained'],
        fit_failed=[n for n in NAMES if classes[n] == 'fit_failed'],
        local_rank_deficient=bool(rank < 4), note=note,
        shape_classes=shape_classes,
        multi_root_parameters=[n for n in NAMES if shape_classes[n] == 'multi_root'],
        boundary_one_sided_parameters=[n for n in NAMES if shape_classes[n] == 'one_sided_boundary'])


def _convergence_diagnostics(fit_runs, best_r, sse_base, kkt, restarts, logs, profs, status, endpoint_failures):
    """Multi-start and profile convergence summary (read-only)."""
    note = ('full_fit_* describe the best least_squares run; start counts describe the initial '
            'multi-start fit; profile_* count cached profile evaluations, retries and failures; '
            'kkt_violation equals inference.kkt_violation.')
    if best_r is None:
        return dict(status='not_assessed', full_fit_success=False, full_fit_optimality=None,
                    full_fit_nfev=None, n_starts=0, n_converged_starts=0, n_finite_starts=0,
                    best_sse=None, best_start_index=None,
                    **{'n_starts_within_1e-6': None},
                    n_distinct_local_minima=None, second_best_distinct_sse=None,
                    second_best_gap_relative=None, restarts=int(restarts), cycles=int(len(logs)),
                    profile_evaluations=0, profile_failed_points=0, profile_retries=0,
                    profile_retry_successes=0, profile_endpoint_failures=int(endpoint_failures),
                    grid_failed_points=(int(logs[-1]['failed_points']) if logs else 0),
                    kkt_violation=None, note=note)
    finite_runs = [r for r in fit_runs if r['sse'] is not None]
    n_starts = len(fit_runs)
    n_converged = sum(1 for r in fit_runs if r['success'])
    n_finite = len(finite_runs)
    best_sse = float(sse_base) if sse_base is not None else None
    best_idx = None
    if finite_runs and best_sse is not None:
        best_idx = int(min(finite_runs, key=lambda r: r['sse'])['index'])
    within = None
    if finite_runs and best_sse is not None:
        within = int(sum(1 for r in finite_runs if (r['sse'] - best_sse) <= 1e-6 * max(best_sse, 1e-300)))
    clusters = []
    for r in sorted(finite_runs, key=lambda r: r['sse']):
        z = np.asarray(r['z'], float)
        if all(np.max(np.abs(z - c['z'])) > 0.05 for c in clusters):
            clusters.append(dict(z=z, sse=r['sse'], index=r['index']))
    second = clusters[1]['sse'] if len(clusters) > 1 else None
    gap = ((second - best_sse) / max(best_sse, 1e-300)) if (second is not None and best_sse is not None) else None
    prof_list = profs or []
    profile_evals = sum(len(p.cache) for p in prof_list)
    profile_failed = sum(int(p.failed) for p in prof_list)
    profile_retries = sum(int(getattr(p, 'retries', 0)) for p in prof_list)
    profile_retry_successes = sum(int(getattr(p, 'retry_successes', 0)) for p in prof_list)
    full_success = bool(best_r.success)
    opt = float(best_r.optimality) if np.isfinite(best_r.optimality) else None
    nfev = int(best_r.nfev)
    if status == 'NOT_ASSESSED':
        conv_status = 'not_assessed'
    elif full_success and kkt <= 1e-4 and profile_failed == 0 and endpoint_failures == 0:
        conv_status = 'converged'
    elif full_success:
        conv_status = 'converged_with_profile_failures'
    else:
        conv_status = 'not_converged'
    return dict(
        status=conv_status, full_fit_success=full_success, full_fit_optimality=opt,
        full_fit_nfev=nfev, n_starts=int(n_starts), n_converged_starts=int(n_converged),
        n_finite_starts=int(n_finite), best_sse=best_sse, best_start_index=best_idx,
        **{'n_starts_within_1e-6': within}, n_distinct_local_minima=int(len(clusters)),
        second_best_distinct_sse=(float(second) if second is not None else None),
        second_best_gap_relative=(float(gap) if gap is not None else None),
        restarts=int(restarts), cycles=int(len(logs)),
        profile_evaluations=int(profile_evals), profile_failed_points=int(profile_failed),
        profile_retries=int(profile_retries), profile_retry_successes=int(profile_retry_successes),
        profile_endpoint_failures=int(endpoint_failures),
        grid_failed_points=(int(logs[-1]['failed_points']) if logs else 0),
        kkt_violation=float(kkt), note=note)


# --------------------------------------------------------------------------- #
# Main analysis
# --------------------------------------------------------------------------- #

def analyze(rows, method='OLS', seed=20261202, grid=9, max_restart=3, censoring='ols', on_unbounded='raise',
            hc3_intervals=False, diagnostics=False, tobit_se='observed', tobit_guard='none',
            sigma_floor=1e-4, max_censored_fraction=0.8, rv_threshold=1e-4,
            boundary_intervals=False):
    """Run the two-stage analysis with profile intervals and diagnostics.

    The returned dict keeps every R03/R04 key.  Additive keys are:

    * ``robust_profile_intervals`` -- HKSJ-inflated profile intervals (never narrower
      than ``profile_intervals``);
    * ``familywise_profile_intervals`` -- Scheffe and Bonferroni profile intervals for
      simultaneous coverage of all four parameters;
    * ``hc3_profile_intervals`` / ``hc3_thresholds`` -- only when
      ``hc3_intervals=True``: per-parameter HC3-inflated profile intervals using
      ``max(1, HC3 factor)`` (never narrower than ``profile_intervals``);
    * ``stage_one_tobit`` -- only when ``censoring='tobit'`` and an opt-in stage-one
      option is active: ``se_method``, ``guard``, ``sigma_floor``, drop counts and
      ``se_fallback_count``;
    * ``stage_one_diagnostics`` -- per-trajectory autocorrelation, Durbin-Watson,
      curvature, HC3 variance ratio and repeated-minimum (possible detection-limit)
      flags, aggregated;
    * ``inference`` -- covariance, standard errors, correlations, Jacobian rank and
      condition number, KKT optimality residual, HKSJ factor, HC3 factors, leverage and
      studentized residuals;
    * ``diagnostics`` -- R^2, log-likelihood, AIC/AICc/BIC, pure-error lack-of-fit,
      leave-one-group-out influence, variance-trend tests, effective sample size and
      weight ratio;
    * ``heterogeneity`` -- Cochran Q, I^2, DerSimonian-Laird and rescaled REML tau^2;
    * for ``adaptive-eb``: ``prior_df_group`` and ``outlier_probability`` from the
      robust empirical-Bayes hyperparameter fit.

    With ``diagnostics=True`` three opt-in keys are added (the default output is
    unchanged): ``profile_diagnostics`` (Raue 2009 style profile classification and
    shape metrics), ``identifiability`` (top-level summary) and
    ``convergence_diagnostics`` (multi-start and profile convergence counts).

    Opt-in stage-one Tobit calibration: ``tobit_se`` selects the standard error
    (``observed`` default, or ``sandwich``/``hc1``/``hc2``/``hc3``/``bhhh``/
    ``bhhh_hc1``/``bhhh_hc3``), ``tobit_guard`` selects a degenerate-fit guard
    (``none`` default, or ``drop_sigma_bound``/``drop_high_cens``/``drop_maxiter``/
    ``drop_degenerate``/``drop_sigma_bound_or_high_cens``/``drop_rv``/
    ``drop_rv_or_maxiter``/``drop_rv_or_high_cens``), and ``sigma_floor``,
    ``max_censored_fraction`` and ``rv_threshold`` tune the guard.  The default
    path is unchanged.

    With ``boundary_intervals=True`` and ``status == 'GRID_CONSISTENT'`` the opt-in
    keys ``boundary_profile_intervals`` and ``boundary_thresholds`` add one-sided
    boundary profile intervals (finite-sample ``F(1, n-4; 0.90)`` threshold) for
    parameters at or near a box bound; the default output is unchanged.
    """
    if censoring not in ('ols', 'tobit'):
        raise ValueError("censoring must be 'ols' or 'tobit'")
    groups = stage_one(rows, censoring=censoring, on_unbounded=on_unbounded, tobit_se=tobit_se,
                       tobit_guard=tobit_guard, sigma_floor=sigma_floor,
                       max_censored_fraction=max_censored_fraction, rv_threshold=rv_threshold)
    result = _analyze_groups(groups, method=method, seed=seed, grid=grid, max_restart=max_restart,
                             censoring=censoring, hc3_intervals=hc3_intervals, diagnostics=diagnostics,
                             boundary_intervals=boundary_intervals)
    if censoring == 'tobit':
        result['stage_one_censoring'] = 'tobit'
        if (tobit_se != 'observed' or tobit_guard != 'none' or sigma_floor != 1e-4
                or max_censored_fraction != 0.8 or rv_threshold != 1e-4):
            meta = getattr(groups, 'meta', {})
            result['stage_one_tobit'] = dict(
                se_method=tobit_se, guard=tobit_guard, sigma_floor=float(sigma_floor),
                max_censored_fraction=float(max_censored_fraction), rv_threshold=float(rv_threshold),
                n_total=int(meta.get('n_total', len(groups))), n_groups=int(len(groups)),
                n_dropped=int(meta.get('n_dropped', 0)),
                n_dropped_unusable=int(meta.get('n_dropped_unusable', 0)),
                n_dropped_guard=int(meta.get('n_dropped_guard', 0)),
                se_fallback_count=int(sum(1 for g in groups if g.get('se_fallback'))),
            )
            if 'limitations' in result:
                result['limitations'] += (' Stage-one Tobit opt-in: tobit_se=' + tobit_se
                                          + ', tobit_guard=' + tobit_guard
                                          + ', sigma_floor=' + repr(float(sigma_floor))
                                          + '; guards drop degenerate groups and change the retained-group estimand.')
    return result


def _analyze_groups(groups, method='OLS', seed=20261202, grid=9, max_restart=3, censoring='ols',
                    hc3_intervals=False, diagnostics=False, boundary_intervals=False):
    """Stage-two analysis on a prepared stage-one table (the body of ``analyze``).

    ``groups`` is the list returned by ``stage_one`` or any table with the same keys
    (``group``, ``concentration``, ``slope``, ``variance``, ``df``, ``sxx``).  The
    real-data validation uses it to fit pre-computed censored (Tobit) stage-one slopes
    with the same stage-two engine.  With ``boundary_intervals=True`` and
    ``status == 'GRID_CONSISTENT'`` the opt-in ``boundary_profile_intervals`` and
    ``boundary_thresholds`` keys are added.
    """
    extras = None
    if method == 'adaptive-eb':
        w, lam, prior_df, prior_variance, extras = _adaptive_eb_full(groups)
    else:
        w, lam = weights(groups, method)
        prior_df = prior_variance = None
    c = np.array([g['concentration'] for g in groups]); y = np.array([g['slope'] for g in groups]); n = len(y)
    threshold = finite_sample_threshold(n, 4)

    starts = _full_starts(seed, _FULL_STARTS, c, y, w)
    fit_runs = []
    best = _fit_full(c, y, w, starts, collect=fit_runs if diagnostics else None)
    if best is None:
        out = {'status': 'NOT_ASSESSED', 'reason': 'unconstrained_failure'}
        if diagnostics:
            out['profile_diagnostics'] = _profile_diagnostics(None, None, {}, {}, threshold, {}, 'NOT_ASSESSED')
            out['identifiability'] = _identifiability_summary(None, {}, {'jacobian_rank': 0}, 'NOT_ASSESSED')
            out['convergence_diagnostics'] = _convergence_diagnostics([], None, None, None, 0, [], None, 'NOT_ASSESSED', 0)
        return out
    sse_base, r = best
    initial = sse_base
    logs = []; restarts = 0

    profs = None
    grid_qs = []
    lin_grids = [np.linspace(L[j], H[j], grid) for j in range(4)]
    for cycle in range(max_restart + 1):
        base = sse_base
        seeds = []; failures = 0
        profs = []
        grid_qs = []
        for j in range(4):
            prof = _Profile(c, y, w, j, r.x, base, n)
            qs = sorted(set([float(q) for q in lin_grids[j]] + [float(r.x[j])]))
            grid_qs.append(qs)
            for q in qs:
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

    if not seeds and not failures:
        status = 'EXACT_FIT' if _is_exact_fit(sse_base, w, y) else 'GRID_CONSISTENT'
    else:
        status = 'NOT_ASSESSED'

    # diagnostics and inference
    fitted = predict(c, r.x)
    J = w[:, None] * model_jac(c, r.x)
    cov_cache = {}
    kkt = _kkt_violation(c, y, w, r.x, pred=fitted, jac=J)
    cov = _covariance(c, y, w, r.x, sse_base, pred=fitted, jac=J, cache=cov_cache)
    q_hc3, q_hksj = _robust_factors(c, y, w, r.x, sse_base, pred=fitted, jac=J,
                                    Ainv=cov_cache.get('Ainv'))
    if status == 'GRID_CONSISTENT':
        het = _heterogeneity(c, y, w, r.x, sse_base, n - 4, jac=J, Ainv=cov_cache.get('Ainv'))
    else:
        het = None
    group_keys = [g['group'] for g in groups]
    diag = _diagnostics(c, y, w, r.x, sse_base, cov['se_theta'], group_keys=group_keys, jac=J)
    diag['variance_trend'] = _variance_trend(groups, fitted)

    profiles = {}
    profile_intervals = {}
    robust_intervals = {}
    familywise_intervals = {}
    familywise_thresholds = None
    hc3_profile_intervals = {}
    hc3_thresholds = None
    h0_by_param = None
    if status == 'GRID_CONSISTENT':
        for j, name in enumerate(NAMES):
            prof = profs[j]
            points = []
            for q in grid_qs[j]:
                sse_q, _, ok = prof.eval(q)
                d = float(n / 2.0 * np.log(max(sse_q / sse_base, 1.0))) if ok and np.isfinite(sse_q) else None
                points.append({'value': float(np.exp(q) * SIGN[j]), 'sse': (float(sse_q) if ok and np.isfinite(sse_q) else None),
                               'delta_nll': d, 'grid_compatible': (d <= threshold) if d is not None else None})
            profiles[name] = sorted(points, key=lambda p: p['value'])
        h0 = np.maximum(0.5 * cov['se_z'], 0.01)
        h0_by_param = h0
        hksj_mult = max(1.0, q_hksj) if np.isfinite(q_hksj) else 1.0
        extra = {name: (float(0.5 * n * np.log1p(hksj_mult * f_dist.ppf(0.95, 1, n - 4) / (n - 4))), 'hksj', hksj_mult)
                 for name in NAMES}
        profile_intervals, threshold = _profile_intervals(profs, r.x, n, h0, extra, threshold=threshold)
        for name in NAMES:
            robust = profile_intervals[name].pop('robust', None)
            if robust is not None:
                robust_intervals[name] = robust
        familywise_intervals, familywise_thresholds = _familywise_intervals(profs, r.x, n, h0)
        if hc3_intervals:
            hc3_profile_intervals, hc3_thresholds = _hc3_intervals(profs, r.x, n, h0, q_hc3)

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
        mhk_factor=(None if not np.isfinite(q_hksj) else float(q_hksj)),
        hksj_factor_note=('hksj_factor equals mhk_factor: the leverage-corrected modified Hartung-Knapp factor '
                          '(Rover, Knapp & Friede 2015). The unadjusted Knapp-Hartung (2003) estimator reduces to the '
                          'model-based F interval under fixed weights.'),
        hc3_standard_errors={name: (None if not np.isfinite(q_hc3[j]) else float(cov['se_theta'][j] * np.sqrt(max(1.0, q_hc3[j]))))
                             for j, name in enumerate(NAMES)},
        robust_standard_errors={name: float(cov['se_theta'][j] * np.sqrt(max(1.0, q_hksj if np.isfinite(q_hksj) else 1.0)))
                                for j, name in enumerate(NAMES)},
        leverage=[float(v) for v in cov['leverage']],
        studentized_residuals=[(None if not np.isfinite(v) else float(v)) for v in cov['studentized_residuals']],
    )

    boundary_dict = dict(zip(NAMES, (np.minimum(r.x - L, H - r.x) < 1e-5).tolist()))
    result = dict(status=status, method=method, units='log10 CFU/mL per hour; concentration mg/L',
                  groups=groups, weights=(w * w).tolist(), shrinkage=lam,
                  parameters=dict(zip(NAMES, (np.exp(r.x) * SIGN).tolist())),
                  bounds=dict(zip(NAMES, [[float(min(a, b)), float(max(a, b))] for a, b in zip(np.exp(L) * SIGN, np.exp(H) * SIGN)])),
                  boundary=boundary_dict,
                  initial_sse=initial, sse=sse_base, restarts=restarts, cycles=logs,
                  delta_nll_threshold=threshold, residual_df=n - 4, profiles=profiles,
                  profile_intervals=profile_intervals, robust_profile_intervals=robust_intervals,
                  familywise_profile_intervals=familywise_intervals,
                  familywise_thresholds=familywise_thresholds,
                  stage_one_diagnostics=_stage_one_summary(groups),
                  inference=inference, diagnostics=diag, heterogeneity=het,
                  limitations=('Profile intervals are connected profile components at the finite-sample F(1, n-4) threshold, conditional on the model, bounds and weights; approximate for nonlinear regression and estimated weights. robust_profile_intervals inflate the threshold by max(1, HKSJ factor) and are never narrower. familywise_profile_intervals give Scheffe and Bonferroni intervals for simultaneous coverage of the four parameters. ' + ('Stage one uses a Tobit censored normal likelihood; all-censored groups raise an actionable error unless on_unbounded=drop;' if censoring == 'tobit' else 'Independent uncensored linear log10 trajectories required;') + ' stage_one_diagnostics reports autocorrelation, curvature and repeated-minimum flags without changing the fit.'))
    if hc3_intervals:
        result['hc3_profile_intervals'] = hc3_profile_intervals
        result['hc3_thresholds'] = hc3_thresholds
        result['limitations'] += (' hc3_profile_intervals inflate each parameter threshold by max(1, HC3 factor) '
                                  'and are never narrower than profile_intervals.')
    if method == 'adaptive-eb':
        result['prior_df'] = prior_df
        result['prior_variance'] = prior_variance
        result['prior_df_group'] = extras['prior_df_group']
        result['outlier_probability'] = extras['outlier_probability']
        result['robust_eb'] = extras['robust_used']
    if diagnostics:
        profile_diag = _profile_diagnostics(profs, r.x, profile_intervals, profiles, threshold, boundary_dict, status)
        endpoint_failures = 0
        for prof in (profs or []):
            for (direction, thr), rec in getattr(prof, 'endpoint_records', {}).items():
                if abs(thr - float(threshold)) <= 1e-12 and rec.get('fit_failed'):
                    endpoint_failures += 1
        result['profile_diagnostics'] = profile_diag
        result['identifiability'] = _identifiability_summary(profile_diag, boundary_dict, inference, status)
        result['convergence_diagnostics'] = _convergence_diagnostics(
            fit_runs, r, sse_base, kkt, restarts, logs, profs, status, endpoint_failures)
    if boundary_intervals and status == 'GRID_CONSISTENT':
        boundary_thr = _one_sided_thresholds(n)
        result['boundary_thresholds'] = dict(
            n=int(n), df=int(n - 4),
            threshold=boundary_thr['threshold'], threshold_lr=boundary_thr['threshold_lr'],
            threshold_chi2=boundary_thr['threshold_chi2'],
            threshold_chi2_lr=boundary_thr['threshold_chi2_lr'],
            two_sided_threshold=boundary_thr['two_sided_threshold'],
            confidence=boundary_thr['confidence'],
            threshold_type=boundary_thr['threshold_type'],
        )
        result['boundary_profile_intervals'] = _boundary_profile_intervals(
            profs, r.x, profile_intervals, n, h0_by_param, boundary_dict, threshold)
    box_constrained = {}
    for j, name in enumerate(NAMES):
        at_log_lower = (r.x[j] - L[j]) < 1e-5
        at_log_upper = (H[j] - r.x[j]) < 1e-5
        # SIGN[j] = -1 for psiMin: log|psiMin| at H is the natural lower bound (-20),
        # log|psiMin| at L is the natural upper bound (-0.001).
        if SIGN[j] > 0:
            if at_log_lower:
                box_constrained[name] = 'lower'
            elif at_log_upper:
                box_constrained[name] = 'upper'
        else:
            if at_log_upper:
                box_constrained[name] = 'lower'
            elif at_log_lower:
                box_constrained[name] = 'upper'
    if box_constrained:
        result['box_constrained'] = box_constrained
    return result


def main():
    import argparse, json, sys
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv'); p.add_argument('--method', choices=METHODS, default='OLS'); p.add_argument('--out', required=True)
    p.add_argument('--censoring', choices=('ols', 'tobit'), default='ols')
    p.add_argument('--on-unbounded', choices=('raise', 'drop'), default='raise')
    p.add_argument('--hc3-intervals', action='store_true',
                   help='add per-parameter HC3-inflated profile intervals (opt-in; default output unchanged)')
    p.add_argument('--diagnostics', action='store_true')
    p.add_argument('--tobit-se', choices=_TOBIT_SE_METHODS, default='observed',
                   help='stage-one Tobit standard error (opt-in; default observed)')
    p.add_argument('--tobit-guard', choices=_TOBIT_GUARDS, default='none',
                   help='stage-one Tobit degenerate-fit guard (opt-in; default none)')
    p.add_argument('--sigma-floor', type=float, default=1e-4,
                   help='lower bound on the Tobit sigma (default 1e-4)')
    p.add_argument('--max-censored-fraction', type=float, default=0.8,
                   help='censoring fraction threshold for drop_high_cens guards (default 0.8)')
    p.add_argument('--rv-threshold', type=float, default=1e-4,
                   help='residual-variance threshold for drop_rv/drop_degenerate guards (default 1e-4)')
    p.add_argument('--boundary-intervals', action='store_true')
    a = p.parse_args()
    with open(a.csv, newline='') as f:
        result = analyze(list(csv.DictReader(f)), a.method, censoring=a.censoring,
                         on_unbounded=a.on_unbounded, hc3_intervals=a.hc3_intervals,
                         diagnostics=a.diagnostics,
                         tobit_se=a.tobit_se, tobit_guard=a.tobit_guard, sigma_floor=a.sigma_floor,
                         max_censored_fraction=a.max_censored_fraction, rv_threshold=a.rv_threshold,
                         boundary_intervals=a.boundary_intervals)
    with open(a.out, 'w') as f:
        json.dump(result, f, indent=2, allow_nan=False)
    if result.get('box_constrained'):
        print('提示：估计值受参数盒限制，区间可能偏窄/偏宽（box_constrained: '
              + ', '.join(f'{k}={v}' for k, v in result['box_constrained'].items()) + '）', file=sys.stderr)
    return 0 if result['status'] == 'GRID_CONSISTENT' else 2


if __name__ == '__main__':
    raise SystemExit(main())
