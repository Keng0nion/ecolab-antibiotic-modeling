"""Tests for the R06 optimisation: algebraic (variable-projection) starts, DL regression
denominator, Scheffe / Bonferroni familywise profile intervals, stage-one diagnostics,
variance-trend test, AIC/AICc/BIC, mHK naming, and the Foerster (2016) real-data fixtures."""
import csv
import json
import math
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import f as f_dist

from validation.models.two_stage_regoes import (
    H, L, NAMES, SIGN, _algebraic_starts, _analyze_groups, _diagnostics, _fit_full, _full_starts,
    _heterogeneity, _restricted_fit, _sobol_starts, _variance_trend, analyze, fit_two_stage,
    model_jac, predict, profile_f_statistics, stage_one, weights,
)
from validation.research_replication.r06_validation import profile_f_critical_value
from validation.tests._tol import (
    CLOSED_FORM,
    CROSS_PLATFORM_SERIALIZATION,
    EXACT,
    TIGHT,
)

DATASETS = Path(__file__).parents[1] / "datasets"
FOERSTER = DATASETS / "foerster-2016-timekill-v1"
X = np.r_[0, np.geomspace(.03, 30, 20)]


def _rows(name):
    with (DATASETS / name).open() as f:
        return list(csv.DictReader(f))


def _problem(seed):
    rng = np.random.default_rng(seed)
    z_true = rng.uniform(L + 0.05 * (H - L), H - 0.05 * (H - L))
    noise = float(rng.choice((0.01, 0.03, 0.08)))
    y = predict(X, z_true) + rng.normal(0.0, noise, len(X))
    return z_true, y


def _traj(group, conc, t, y, censoring="none"):
    return [dict(group=str(group), concentration_mg_l=repr(float(conc)), time_h=repr(float(tk)),
                 log10_cfu_ml=repr(float(yk)), censoring=censoring) for tk, yk in zip(t, y)]


def _one(conc, t, y):
    """stage_one needs at least five groups at five concentrations; pad with linear fillers."""
    rows = _traj(0, conc, t, y)
    for k in range(1, 5):
        rows += _traj(k, conc + 10.0 * k, t, 5.0 + 0.1 * k * np.asarray(t, float))
    return stage_one(rows)[0]


# --------------------------------------------------------------------------- #
# Optimizer starts
# --------------------------------------------------------------------------- #

def test_full_starts_sizes_and_determinism():
    c = np.array([1.0, 2.0, 4.0, 8.0, 16.0]); y = np.linspace(1, -1, 5); w = np.ones(5)
    plain = _full_starts(11, 16)
    with_data = _full_starts(11, 16, c, y, w)
    assert len(plain) == 18 and len(with_data) == 26
    assert np.allclose(_full_starts(11, 16, c, y, w), with_data)
    arr = np.array(with_data)
    assert np.all(arr >= L - 1e-12) and np.all(arr <= H + 1e-12)
    assert len(_algebraic_starts(c, y, w)) == 8


@pytest.mark.parametrize("seed", [20261240, 20261266, 20261442])
def test_production_starts_recover_boundary_optima(seed):
    # R05 production starts (18) stopped >1% above the optimum on these problems; the
    # algebraic starts put a start in the right basin (see r06_optimizer_stress.py).
    _zt, y = _problem(seed)
    w = np.ones(len(X))
    ref = _fit_full(X, y, w, [(L + H) / 2, *_sobol_starts(63, seed + 555), *_algebraic_starts(X, y, w, 12)])
    fit = fit_two_stage(X, y, w, seed=seed)
    assert (fit["sse"] - ref[0]) / ref[0] < 1e-6


def test_algebraic_starts_do_not_change_fixture_optimum():
    # r02 OLS reference from drc 4.0.0 LL.4 (R05 test fixture)
    r = analyze(_rows("r02_synthetic.csv"), "OLS")
    ref = [0.385362069, -1.222158433, 1.491377495, 1.04955824]
    ours = np.array([r["parameters"][k] for k in NAMES])
    assert np.max(np.abs(ours - ref) / np.abs(ref)) < 1e-4


# --------------------------------------------------------------------------- #
# Heterogeneity: DL regression denominator (metafor parity)
# --------------------------------------------------------------------------- #

# metafor 5.2.1 reference cases from research-audit/check_metafor_dl.R (27 cases;
# max relative difference of the general denominator 6.0e-14, intercept-only 29.2%).
META_FOR = [
    dict(n=20, p=3, Q=30.157645507275, denom_general=331.447975591383,
         denom_intercept_only=374.897484907636, tau2=0.03969746830946),
    dict(n=35, p=4, Q=66.377312822255, denom_general=654.120544358537,
         denom_intercept_only=726.601914592386, tau2=0.05408378184628),
]


@pytest.mark.parametrize("case", META_FOR)
def test_dl_regression_denominator_matches_metafor_reference(case):
    df = case["n"] - case["p"]
    tau_general = max(0.0, (case["Q"] - df) / case["denom_general"])
    tau_shortcut = max(0.0, (case["Q"] - df) / case["denom_intercept_only"])
    assert tau_general == pytest.approx(case["tau2"], rel=TIGHT)
    assert tau_shortcut < tau_general * 0.95


def test_engine_dl_uses_regression_denominator():
    rows = _rows("r02_synthetic.csv")
    r = analyze(rows, "WLS")
    het = r["heterogeneity"]
    assert het["tau2_dl"] == pytest.approx(0.00039178744170511253, rel=CROSS_PLATFORM_SERIALIZATION)
    assert het["tau2_dl_denominator"] == pytest.approx(24086.184994314084, rel=CROSS_PLATFORM_SERIALIZATION)
    # manual recomputation: denom = sum a_i (1 - h_ii), strictly below the intercept-only shortcut
    g = stage_one(rows)
    c = np.array([x["concentration"] for x in g]); y = np.array([x["slope"] for x in g])
    w, _ = weights(g, "WLS")
    J = w[:, None] * model_jac(c, np.log(np.abs(np.array([r["parameters"][k] for k in NAMES]))))
    Ainv = np.linalg.inv(J.T @ J)
    h = np.einsum("ij,jk,ik->i", J, Ainv, J)
    a = w * w
    assert np.sum(a * (1 - h)) == pytest.approx(het["tau2_dl_denominator"], rel=TIGHT)
    shortcut = np.sum(a) - np.sum(a * a) / np.sum(a)
    assert het["tau2_dl_denominator"] < shortcut
    assert het["tau2_dl"] == pytest.approx(max(0.0, (het["q_statistic"] - het["df"]) / het["tau2_dl_denominator"]), rel=CLOSED_FORM)


# --------------------------------------------------------------------------- #
# Familywise profile intervals
# --------------------------------------------------------------------------- #

def test_familywise_intervals_nested_and_hit_thresholds():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    n = len(r["groups"]); df = n - 4
    thr_b = 0.5 * n * math.log1p(f_dist.ppf(1 - 0.05 / 4, 1, df) / df)
    thr_s = 0.5 * n * math.log1p(4 * f_dist.ppf(0.95, 4, df) / df)
    assert r["familywise_thresholds"]["bonferroni"] == pytest.approx(thr_b, rel=CLOSED_FORM)
    assert r["familywise_thresholds"]["scheffe"] == pytest.approx(thr_s, rel=CLOSED_FORM)
    assert r["delta_nll_threshold"] < thr_b < thr_s
    for name in NAMES:
        iv = r["profile_intervals"][name]
        bonf = r["familywise_profile_intervals"][name]["bonferroni"]
        sche = r["familywise_profile_intervals"][name]["scheffe"]
        assert bonf["low"] <= iv["low"] + 1e-9 and bonf["high"] >= iv["high"] - 1e-9
        assert sche["low"] <= bonf["low"] + 1e-9 and sche["high"] >= bonf["high"] - 1e-9
        assert bonf["low"] < r["parameters"][name] < bonf["high"]
        assert sche["threshold"] == pytest.approx(thr_s, rel=CLOSED_FORM)
        assert bonf["family_size"] == 4 and bonf["confidence"] == 0.95
        assert bonf["type"] == "profile_F_bonferroni" and sche["type"] == "profile_F_scheffe"
        assert abs(bonf["delta_nll_low"] - thr_b) < 5e-3 and abs(bonf["delta_nll_high"] - thr_b) < 5e-3
        assert abs(sche["delta_nll_low"] - thr_s) < 5e-3 and abs(sche["delta_nll_high"] - thr_s) < 5e-3


def test_r06_profile_f_uses_group_level_df_for_every_time_grid():
    # The 21 concentration groups determine residual df=17; changing time points m
    # must not turn m=5 into the invalid F(1,1) threshold that gave false full coverage.
    fcrit_m5 = profile_f_critical_value(5)
    fcrit_m40 = profile_f_critical_value(40)
    expected = f_dist.ppf(0.95, 1, 17)
    assert fcrit_m5 == pytest.approx(4.451321772468133, abs=CLOSED_FORM)
    assert fcrit_m5 == pytest.approx(fcrit_m40, rel=0, abs=EXACT)
    assert fcrit_m5 == pytest.approx(expected, rel=EXACT)
    assert (5.0 <= fcrit_m5) is False


def test_robust_interval_exposes_mhk_alias():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    assert r["inference"]["mhk_factor"] == r["inference"]["hksj_factor"]
    for name in NAMES:
        rob = r["robust_profile_intervals"][name]
        assert rob["mhk_factor"] == rob["hksj_factor"] == r["inference"]["mhk_factor"]


# --------------------------------------------------------------------------- #
# Stage-one diagnostics
# --------------------------------------------------------------------------- #

def test_stage_one_flags_ar1_curvature_and_repeated_minimum():
    m = 14
    t = np.linspace(0, 1, m)
    rng = np.random.default_rng(4)
    e = np.zeros(m); e[0] = rng.normal()
    for k in range(1, m):
        e[k] = 0.9 * e[k - 1] + math.sqrt(1 - 0.81) * rng.normal()
    g = _one(1.0, t, 5.0 + 0.3 * t + 0.15 * e)
    assert g["lag1_autocorrelation"] > 0.3 and g["durbin_watson"] < 2.0

    g = _one(1.0, t, 5.0 + 0.1 * t + 0.8 * t ** 2)
    assert g["curvature_p"] < 1e-4

    g = _one(1.0, t, np.r_[5.0, 3.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0])
    assert g["repeated_minimum"] is True and g["minimum_count"] >= 2

    assert _one(1.0, t, 5.0 + 0.3 * t + 0.01 * rng.normal(size=m))["repeated_minimum"] is False


def test_stage_one_hc3_variance_formula_and_inflation():
    t = np.linspace(0, 1, 6)
    y = 5.0 + 0.2 * t + np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.8])  # a late-time spike
    g = _one(1.0, t, y)
    tc = t - t.mean(); sxx = tc @ tc
    slope = tc @ y / sxx
    e = y - y.mean() - slope * tc
    h = 1.0 / len(t) + tc ** 2 / sxx
    v_hc3 = np.sum(tc ** 2 * (e / (1 - h)) ** 2) / sxx ** 2
    assert g["hc3_variance"] == pytest.approx(float(v_hc3), rel=CLOSED_FORM)
    assert g["hc3_ratio"] == pytest.approx(float(v_hc3 / g["variance"]), rel=CLOSED_FORM)
    assert g["hc3_ratio"] > 1.5


def test_stage_one_summary_and_variance_trend_in_analyze():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    s1 = r["stage_one_diagnostics"]
    assert s1["groups"] == 21 and s1["n_repeated_minimum"] == 0
    assert s1["median_durbin_watson"] == pytest.approx(2.618402751901606, rel=CROSS_PLATFORM_SERIALIZATION)
    vt = r["diagnostics"]["variance_trend"]
    assert vt["log_concentration"]["n"] == 20
    assert vt["log_concentration"]["spearman_rho"] == pytest.approx(-0.20902255639097742, rel=CROSS_PLATFORM_SERIALIZATION)


def test_variance_trend_detects_increasing_noise():
    groups = [dict(group=str(i), concentration=float(c), variance=float(0.001 * math.exp(0.8 * i)), df=5, sxx=1.0)
              for i, c in enumerate([0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0])]
    vt = _variance_trend(groups, np.zeros(8))
    assert vt["log_concentration"]["spearman_rho"] > 0.95
    assert vt["log_concentration"]["p_value"] < 0.01


# --------------------------------------------------------------------------- #
# Diagnostics: influence group names, AIC/BIC/AICc, JSON
# --------------------------------------------------------------------------- #

def test_influence_flagged_groups_are_named():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    flagged = r["diagnostics"]["influence"]["flagged"]
    assert flagged, "r02 fixture is expected to flag at least one influential group"
    for f in flagged:
        assert f["group"] == r["groups"][f["index"]]["group"]
        assert f["group"] is not None


def test_aic_bic_aicc_follow_full_gaussian_likelihood():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    d = r["diagnostics"]
    n = len(r["groups"]); sse = r["sse"]; w = np.array(r["weights"])
    ll = -0.5 * (n * (math.log(2 * math.pi * sse / n) + 1.0) + float(np.sum(np.log(1.0 / w))))
    k = 5
    assert d["log_likelihood"] == pytest.approx(ll, rel=CLOSED_FORM)
    assert d["aic"] == pytest.approx(-2 * ll + 2 * k, rel=CLOSED_FORM)
    assert d["bic"] == pytest.approx(-2 * ll + k * math.log(n), rel=CLOSED_FORM)
    assert d["aicc"] == pytest.approx(d["aic"] + 2 * k * (k + 1) / (n - k - 1), rel=CLOSED_FORM)


def test_aicc_is_none_when_not_defined():
    rows = []
    for g, conc in enumerate([0.0, 0.5, 1.0, 2.0, 4.0]):
        rows += _traj(g, conc, [0.0, 0.5, 1.0], [5.0, 5.0 + 0.3 * conc, 5.0 + 0.6 * conc])
    r = analyze(rows, "OLS")
    assert r["status"] == "GRID_CONSISTENT"
    assert r["diagnostics"]["aicc"] is None


def test_analyze_output_is_strict_json_and_has_new_fields():
    r = analyze(_rows("r02_synthetic.csv"), "adaptive-eb")
    json.dumps(r, allow_nan=False)
    for key in ("familywise_profile_intervals", "familywise_thresholds", "stage_one_diagnostics",
                "mhk_factor", "leverage", "studentized_residuals"):
        if key in ("mhk_factor", "leverage", "studentized_residuals"):
            assert key in r["inference"]
        else:
            assert key in r
    assert len(r["inference"]["leverage"]) == len(r["groups"]) == 21
    assert len(r["inference"]["studentized_residuals"]) == 21
    assert "variance_trend" in r["diagnostics"]


def test_analyze_groups_matches_analyze():
    rows = _rows("r02_synthetic.csv")
    a = analyze(rows, "adaptive-eb")
    b = _analyze_groups(stage_one(rows), "adaptive-eb")
    assert a["sse"] == pytest.approx(b["sse"], rel=EXACT)
    assert a["familywise_thresholds"] == b["familywise_thresholds"]
    for k in NAMES:
        assert a["parameters"][k] == pytest.approx(b["parameters"][k], rel=CLOSED_FORM)


# --------------------------------------------------------------------------- #
# Profile F statistics, robust EB partial input, zero-variance message
# --------------------------------------------------------------------------- #

def test_profile_f_statistics_truth_start_never_worse():
    rows = _rows("r02_synthetic.csv")
    g = stage_one(rows)
    c = np.array([x["concentration"] for x in g]); y = np.array([x["slope"] for x in g])
    w, _ = weights(g, "adaptive-eb")
    fit = fit_two_stage(c, y, w, seed=20261202)
    z_true = np.log([0.4, 1.2, 1.4, 1.0])
    F, ok = profile_f_statistics(c, y, w, fit["z"], fit["sse"], z_true)
    assert ok.all()
    # manual two-start restricted fits (R05 behaviour) can only give >= F
    for j in range(4):
        best = math.inf
        for start in (fit["z"], (L + H) / 2):
            sse_j, _, success = _restricted_fit(c, y, w, j, float(z_true[j]), start)
            if success and np.isfinite(sse_j):
                best = min(best, sse_j)
        f_two = (len(y) - 4) * max(best / fit["sse"] - 1.0, 0.0)
        assert F[j] <= f_two + 1e-9


def test_fit_f_dist_robustly_partial_invalid_keeps_positions():
    from validation.models.two_stage_regoes import fit_f_dist_robustly
    rng = np.random.default_rng(8)
    x = np.exp(rng.normal(math.log(0.01), 0.5, 20)) * rng.chisquare(5, 20) / 5.0
    x_bad = np.r_[x, np.nan, 0.0]
    fit = fit_f_dist_robustly(x_bad, np.full(22, 5.0))
    assert np.isfinite(fit["scale"]) and np.isfinite(fit["df2"])
    assert np.isfinite(fit["df2_shrunk"][:20]).all() and np.isfinite(fit["prob_outlier"][:20]).all()
    assert np.isnan(fit["prob_outlier"][20]) and np.isnan(fit["prob_outlier"][21])


def test_zero_variance_trajectory_gives_actionable_error():
    rows = []
    for g, conc in enumerate([0.0, 0.5, 1.0, 2.0, 4.0]):
        y = [5.0, 5.2, 5.4] if g == 0 else [2.0, 2.0, 2.0]
        rows += _traj(g, conc, [0.0, 0.5, 1.0], y)
    g = stage_one(rows)
    assert g[1]["variance"] == 0.0 and g[1]["repeated_minimum"] is True
    with pytest.raises(ValueError, match="detection limit"):
        weights(g, "WLS")
    with pytest.raises(ValueError, match="detection limit"):
        from validation.models.two_stage_regoes import _adaptive_eb_full
        _adaptive_eb_full(g, robust=True)
    r = analyze(rows, "OLS")
    assert r["status"] in ("GRID_CONSISTENT", "NOT_ASSESSED")


# --------------------------------------------------------------------------- #
# Foerster (2016) real-data fixtures
# --------------------------------------------------------------------------- #

def _read_foerster_slopes():
    with (FOERSTER / "stage1-slopes-r.csv").open() as f:
        return list(csv.DictReader(f))


def test_foerster_fixture_is_complete():
    mapping = json.loads((FOERSTER / "published-parameter-mapping.json").read_text())
    assert len(mapping["rows"]) == 20
    for row in mapping["rows"]:
        assert (FOERSTER / "raw" / row["file"]).exists()
    assert len(_read_foerster_slopes()) == 257


def test_foerster_tobit_slopes_match_r_censreg():
    from validation.research_replication.r06_real_data import load_observations, paper_stage_rows, tobit_slope
    obs = load_observations(FOERSTER)
    ref = {(r["file"], float(r["dose"])): r for r in _read_foerster_slopes()}
    checked = 0
    for fn in ("22_3_2015_WT_Gen.txt", "22_3_2015_WT_Spec.txt", "22_3_2015_WT_CIP.txt", "19_3_2015_WT_CIP.txt"):
        for dose, pts in paper_stage_rows(obs, fn).items():
            r = ref[(fn, float(dose))]
            if r["method"] != "censReg":
                continue
            try:
                se_r = float(r["se"])
            except ValueError:
                continue
            out = tobit_slope([p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts])
            if out["status"] != "tobit":
                continue
            assert abs(out["slope"] - float(r["slope"])) < 1e-4
            assert abs(out["se"] - se_r) / se_r < 1e-3
            checked += 1
    assert checked >= 6


def test_foerster_engine_matches_drc_on_real_files():
    from validation.research_replication.r06_real_data import LN10, groups_from_table
    slopes = _read_foerster_slopes()
    drc = {r["file"]: r for r in csv.DictReader((FOERSTER / "drc-parameters-r.csv").open()) if r["ok"] == "TRUE"}
    for fn in ("22_3_2015_WT_AZ.txt", "19_3_2015_WT_Chlor.txt", "22_5_2015_WHOM_CIP.txt"):
        tab = [dict(dose=float(r["dose"]), slope=float(r["slope"]), se=float(r["se"]) if r["se"] != "NA" else float("nan"),
                    n=int(r["n"])) for r in slopes if r["file"] == fn and r["slope"] != "NA"]
        res = _analyze_groups(groups_from_table(tab, require_se=False), "OLS")
        assert res["status"] == "GRID_CONSISTENT"
        ours = np.array([res["parameters"]["psiMax"] * LN10, res["parameters"]["psiMin"] * LN10,
                         res["parameters"]["kappa"], res["parameters"]["zMIC"]])
        ref = np.array([float(drc[fn]["psiMax"]), float(drc[fn]["psiMin"]), float(drc[fn]["kappa"]), float(drc[fn]["zMIC"])])
        assert np.max(np.abs(ours - ref) / np.abs(ref)) < 1e-3
        assert not any(res["boundary"].values())
