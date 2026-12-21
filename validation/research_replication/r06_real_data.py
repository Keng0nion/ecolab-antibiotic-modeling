"""R06 real-data validation on Foerster et al. (2016) time-kill data (N. gonorrhoeae).

Data: validation/datasets/foerster-2016-timekill-v1/ (23 raw files, 2,056 observations,
130 left-censored at the detection limit 100 CFU/mL; Tables S1/S2 of the paper).

The script does four things with the production two-stage engine:

1. **Stage-one parity** -- Python censored-normal (Tobit) slopes are compared with the
   paper's R pipeline (``censReg``, produced by research-audit/check_foerster_censreg.R)
   on every concentration where a finite MLE exists.
2. **Stage-two parity** -- the engine's OLS fit on the paper's slope table is compared
   with ``drc::drm(LL.4)`` for all 23 files; the 20 informative published rows of
   Tables S1/S2 are checked for agreement and for coverage by the engine's intervals.
3. **Censoring effect** -- the same engine on naive stage-one slopes (OLS on log CFU
   clamped at the detection limit, which is what ``stage_one`` receives when a user
   ignores censoring) is compared with the Tobit pipeline.
4. **Diagnostics on real data** -- repeated-minimum flags, variance-concentration trend
   and profile / simultaneous intervals for the real fits.

Usage:
    python validation/research_replication/r06_real_data.py --r-slopes <slopes.csv> \
        --r-drc <drc.csv> --out <dir>
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np
from scipy.optimize import minimize
from scipy.stats import norm

from validation.models.two_stage_regoes import (
    NAMES, _analyze_groups, _stage_one_summary, _variance_trend, predict, stage_one,
)

LOD = 100.0
LOG_LOD = math.log(LOD)
LN10 = math.log(10.0)  # the engine works in log10 CFU/mL per hour; the paper's rates are ln-based


def _clean(obj):
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def load_observations(dataset_dir: Path):
    with (dataset_dir / "foerster-2016-timekill-v1.csv").open(newline="") as fh:
        return list(csv.DictReader(fh))


def paper_stage_rows(obs, file: str):
    """Rows of one file with the paper's preprocessing: geometric-mean hour-0 count/dilution,
    CFU = count * dilution * 100, zero counts at the 100 CFU/mL detection limit."""
    rows = [r for r in obs if r["file"] == file]
    t0 = [r for r in rows if float(r["time_h"]) == 0.0]
    gcount = math.exp(np.mean([math.log(float(r["count"])) for r in t0]))
    gdil = math.exp(np.mean([math.log(float(r["dilution"])) for r in t0]))
    by = defaultdict(list)
    for r in rows:
        h = float(r["time_h"])
        if not (0.0 <= h <= 6.0):
            continue
        count, dil = float(r["count"]), float(r["dilution"])
        if h == 0.0:
            count, dil = gcount, gdil
        cfu = count * dil * 100.0
        if cfu == 0.0:
            cfu = LOD
        by[float(r["dose_mg_l"])].append((h, math.log(cfu), cfu <= LOD))
    return {dose: sorted(pts) for dose, pts in by.items()}


def ols_slope(t, y):
    t = np.asarray(t, float); y = np.asarray(y, float)
    tc = t - t.mean(); sxx = tc @ tc
    b = float(tc @ y / sxx)
    s2 = float(np.sum((y - y.mean() - b * tc) ** 2) / (len(t) - 2))
    return b, float(np.sqrt(s2 / sxx))


def tobit_slope(t, y, cens):
    """Left-censored normal regression slope (Tobit MLE) with observed-information SE."""
    t = np.asarray(t, float); y = np.asarray(y, float); cens = np.asarray(cens, bool)
    n = len(t)
    if not cens.any():
        b, se = ols_slope(t, y)
        return dict(slope=b, se=se, status="ols", censored=0, n=n)
    if np.all(cens[t > 0]):
        return dict(slope=None, se=None, status="unbounded", censored=int(cens.sum()), n=n)
    unc = ~cens

    def nll(p):
        a, b, ls = p
        s = math.exp(ls); mu = a + b * t
        return -(np.sum(norm.logpdf((y[unc] - mu[unc]) / s) - ls) + np.sum(norm.logcdf((LOG_LOD - mu[cens]) / s)))

    A = np.column_stack([np.ones_like(t), t])
    coef = np.linalg.lstsq(A, np.where(cens, LOG_LOD, y), rcond=None)[0]
    best = None
    for b0 in (coef[1], -0.5, -2.0):
        res = minimize(nll, [coef[0], b0, math.log(0.4)], method="L-BFGS-B",
                       bounds=[(-20, 20), (-20, 20), (math.log(1e-3), math.log(10))],
                       options=dict(maxiter=4000, ftol=1e-15, gtol=1e-10))
        if best is None or res.fun < best.fun:
            best = res
    x0 = best.x; eps = 1e-4; h = np.zeros((3, 3))
    for i in range(3):
        for j in range(3):
            ei = np.zeros(3); ej = np.zeros(3); ei[i] = eps; ej[j] = eps
            h[i, j] = (nll(x0 + ei + ej) - nll(x0 + ei - ej) - nll(x0 - ei + ej) + nll(x0 - ei - ej)) / (4 * eps * eps)
    try:
        cov = np.linalg.inv(h)
    except np.linalg.LinAlgError:
        cov = np.linalg.pinv(h)
    vb = float(cov[1, 1])
    if not np.isfinite(vb) or vb <= 0:
        vb = 1e-2
    return dict(slope=float(x0[1]), se=float(math.sqrt(vb)), status="tobit" if best.success else "tobit_maxiter",
                censored=int(cens.sum()), n=n)


def python_stage1(obs, files):
    out = {}
    for f in files:
        doses = paper_stage_rows(obs, f)
        tab = []
        for dose, pts in sorted(doses.items()):
            t = [p[0] for p in pts]; y = [p[1] for p in pts]; cens = [p[2] for p in pts]
            r = tobit_slope(t, y, cens)
            if r["slope"] is not None:
                r = dict(r, slope=r["slope"] / LN10, se=r["se"] / LN10)
            tab.append(dict(dose=dose, **r))
        out[f] = tab
    return out


def groups_from_table(tab, ln_units=True, require_se=True):
    """Stage-one table -> engine groups (variance = slope SE^2, sxx = 1).

    ``ln_units`` converts slopes in ln(CFU)/h (the paper's R pipeline) to the engine's
    log10 CFU/mL/h by dividing by ln(10); standard errors scale identically, so weights
    are unchanged.  ``require_se=False`` keeps rows with a finite slope but no usable
    standard error (the paper's ``drc`` OLS fit uses them; variance is then NaN).
    """
    scale = 1.0 / LN10 if ln_units else 1.0
    groups = []
    for r in tab:
        sl, se = r.get("slope"), r.get("se")
        if sl is None or not np.isfinite(sl):
            continue
        se_ok = se is not None and np.isfinite(se) and se > 0
        if require_se and not se_ok:
            continue
        groups.append(dict(group=f"{r['dose']:.6g}", concentration=float(r["dose"]), slope=float(sl) * scale,
                           variance=((float(se) * scale) ** 2 if se_ok else float("nan")),
                           df=max(int(r["n"]) - 2, 1), sxx=1.0))
    return groups


def naive_stage_one(obs, file):
    """What the uncensored engine sees when values below the detection limit are clamped."""
    doses = paper_stage_rows(obs, file)
    rows = []
    for dose, pts in sorted(doses.items()):
        seen = set()
        for h, log_cfu, _cens in pts:
            # the source file 19_3_2015_WT_Spec.txt repeats the (dose 50, hour 6, count 0) row;
            # stage_one rejects duplicate times, so exact duplicate observations are collapsed here.
            if (h, log_cfu) in seen:
                continue
            seen.add((h, log_cfu))
            rows.append(dict(group=f"{dose:.6g}", concentration_mg_l=repr(float(dose)), time_h=repr(float(h)),
                             log10_cfu_ml=repr(float(log_cfu / math.log(10.0))), censoring="none"))
    return stage_one(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", type=Path, default=_ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1")
    ap.add_argument("--r-slopes", type=Path, default=None)
    ap.add_argument("--r-drc", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t_start = time.time()
    a.out.mkdir(parents=True, exist_ok=True)
    obs = load_observations(a.dataset)
    mapping = json.loads((a.dataset / "published-parameter-mapping.json").read_text())
    files = sorted({r["file"] for r in obs})

    r_slopes = defaultdict(dict)
    r_method = {}
    if a.r_slopes and a.r_slopes.exists():
        for r in csv.DictReader(a.r_slopes.open()):
            r_method[(r["file"], float(r["dose"]))] = r["method"]
            try:
                sl = float(r["slope"])
            except ValueError:
                sl = float("nan")
            try:
                se = float(r["se"])
            except ValueError:
                se = float("nan")
            r_slopes[r["file"]][float(r["dose"])] = dict(dose=float(r["dose"]), slope=sl, se=se, n=int(r["n"]),
                                                         censored=int(r["n_censored"]), method=r["method"])
    r_drc = {}
    if a.r_drc and a.r_drc.exists():
        for r in csv.DictReader(a.r_drc.open()):
            if r["ok"] != "TRUE":
                continue
            r_drc[r["file"]] = dict(kappa=float(r["kappa"]), psiMax=float(r["psiMax"]), psiMin=float(r["psiMin"]),
                                    zMIC=float(r["zMIC"]), n_conc=int(r["n_conc"]))

    # 1. stage-one parity (Python Tobit vs R censReg)
    py = python_stage1(obs, files)
    parity_rows = []
    n_cmp = n_unbounded = n_r_na = 0
    max_slope_abs = max_se_rel = 0.0
    for f in files:
        for row in py[f]:
            key = (f, float(row["dose"]))
            r = r_slopes.get(f, {}).get(float(row["dose"]))
            if r is None:
                continue
            rec = dict(file=f, dose=float(row["dose"]), n=row["n"], n_censored=row["censored"], py_status=row["status"],
                       py_slope=row["slope"], py_se=row["se"], r_method=r["method"], r_slope=r["slope"], r_se=r["se"])
            if row["status"] == "unbounded":
                n_unbounded += 1
                rec["comparable"] = False
                if r["method"] == "censReg" and (not np.isfinite(r["slope"])):
                    n_r_na += 1
            elif np.isfinite(r["slope"]) and np.isfinite(r["se"]):
                # Python stage-one rows are stored in log10 units (engine contract); the R
                # censReg table is ln-based, so convert back before comparing.
                n_cmp += 1
                rec["comparable"] = True
                rec["slope_abs_diff"] = abs(row["slope"] * LN10 - r["slope"])
                rec["se_rel_diff"] = abs(row["se"] * LN10 - r["se"]) / r["se"]
                max_slope_abs = max(max_slope_abs, rec["slope_abs_diff"])
                max_se_rel = max(max_se_rel, rec["se_rel_diff"])
            else:
                rec["comparable"] = False
            parity_rows.append(rec)

    # 2. stage-two fits
    summary = dict(files=len(files), observations=len(obs),
                   censored_observations=int(sum(int(r["censored"]) for r in obs)))
    engines = {}
    fits = {}
    for f in files:
        rec = {"file": f}
        fits[f] = rec
        # (a) engine on the paper's R slope table
        if r_slopes.get(f):
            # drc uses every finite slope; WLS/adaptive-eb additionally need a finite SE
            tab_all = [v for v in r_slopes[f].values() if np.isfinite(v["slope"])]
            for method in ("OLS", "WLS", "adaptive-eb"):
                groups = groups_from_table(tab_all, require_se=(method != "OLS"))
                res = _analyze_groups(groups, method)
                engines[(f, method, "r_slopes")] = res
                if method == "OLS":
                    rec["r_slopes_ols"] = res
        # (b) engine on Python Tobit slopes (finite MLE only)
        groups_py = groups_from_table(py[f], ln_units=False)
        engines[(f, "OLS", "py_tobit")] = _analyze_groups(groups_py, "OLS")
        rec["py_tobit_ols"] = engines[(f, "OLS", "py_tobit")]
        # (c) naive clamped stage-one through the engine
        g_naive = naive_stage_one(obs, f)
        engines[(f, "OLS", "naive_clamped")] = _analyze_groups(g_naive, "OLS")
        rec["naive_ols"] = engines[(f, "OLS", "naive_clamped")]
        rec["naive_stage1"] = _stage_one_summary(g_naive)
        rec["tobit_stage1_repeated_min"] = int(sum(1 for r in py[f] if r["status"] == "unbounded"))

    def params_of(res):
        """Engine parameters in the paper's ln units (psiMax, psiMin multiplied by ln 10)."""
        if res.get("status") != "GRID_CONSISTENT":
            return None
        p = res["parameters"]
        return np.array([p["psiMax"] * LN10, p["psiMin"] * LN10, p["kappa"], p["zMIC"]])

    drc_rows = []
    for f in files:
        rec = {"file": f}
        if f in r_drc:
            ref = np.array([r_drc[f][k] for k in NAMES])
            for tag, key in (("r_slopes_ols", ("r_slopes_ols",)), ("py_tobit_ols", ("py_tobit_ols",)), ("naive_ols", ("naive_ols",))):
                p = params_of(fits[f][key[0]])
                if p is None:
                    continue
                rec[tag] = dict(max_rel=float(np.max(np.abs(p - ref) / np.abs(ref))),
                                rel={n: float(abs(p[j] - ref[j]) / abs(ref[j])) for j, n in enumerate(NAMES)})
            drc_rows.append(rec)

    # 3. published rows: agreement and interval coverage
    pub_rows = []
    for row in mapping["rows"]:
        f = row["file"]
        res = engines.get((f, "OLS", "r_slopes"))
        rec = dict(table=row["table"], row=row["row"], file=f, antibiotic=row["antibiotic"], strain=row["strain"])
        if res and res.get("status") == "GRID_CONSISTENT":
            p = res["parameters"]
            # engine rates are log10-based; the paper reports ln-based psiMax / psiMin
            eng_ln = {"psiMax": p["psiMax"] * LN10, "psiMin": p["psiMin"] * LN10, "kappa": p["kappa"], "zMIC": p["zMIC"]}
            pub_engine_units = {"psiMax": row["published"]["psiMax"] / LN10, "psiMin": row["published"]["psiMin"] / LN10,
                                "kappa": row["published"]["kappa"], "zMIC": row["published"]["zMIC"]}
            rec["engine"] = {k: float(eng_ln[k]) for k in NAMES}
            rec["engine_log10"] = {k: float(p[k]) for k in NAMES}
            rec["rel_diff"] = {k: float(abs(eng_ln[k] - row["published"][k]) / abs(row["published"][k])) for k in NAMES}
            inside = {}
            for k in NAMES:
                iv = res["profile_intervals"][k]
                fw = res["familywise_profile_intervals"][k]
                tgt = pub_engine_units[k]
                inside[k] = dict(profile=bool(iv["low"] <= tgt <= iv["high"]),
                                 scheffe=bool(fw["scheffe"]["low"] <= tgt <= fw["scheffe"]["high"]),
                                 bonferroni=bool(fw["bonferroni"]["low"] <= tgt <= fw["bonferroni"]["high"]))
            rec["covered"] = inside
            rec["boundary"] = res["boundary"]
            rec["width"] = {k: [float(res["profile_intervals"][k]["low"]), float(res["profile_intervals"][k]["high"])] for k in NAMES}
        pub_rows.append(rec)

    # 4. censoring effect: naive clamped vs Tobit (R-slope table is the paper pipeline)
    cens_rows = []
    for f in files:
        a_ = params_of(engines[(f, "OLS", "naive_clamped")])
        b_ = params_of(engines[(f, "OLS", "r_slopes")]) if (f, "OLS", "r_slopes") in engines else params_of(engines[(f, "OLS", "py_tobit")])
        if a_ is None or b_ is None:
            continue
        cens_rows.append(dict(file=f, rel_diff={n: float(abs(a_[j] - b_[j]) / abs(b_[j])) for j, n in enumerate(NAMES)},
                              naive={n: float(a_[j]) for j, n in enumerate(NAMES)}, tobit={n: float(b_[j]) for j, n in enumerate(NAMES)},
                              boundary_naive=engines[(f, "OLS", "naive_clamped")]["boundary"]))

    def agg_cens(key):
        vals = [r["rel_diff"][key] for r in cens_rows]
        return dict(median=float(np.median(vals)), max=float(np.max(vals)), n_gt_10pct=int(sum(v > 0.10 for v in vals)))

    pub_cov = {k: dict(profile=float(np.mean([r["covered"][k]["profile"] for r in pub_rows if "covered" in r])),
                       scheffe=float(np.mean([r["covered"][k]["scheffe"] for r in pub_rows if "covered" in r])),
                       bonferroni=float(np.mean([r["covered"][k]["bonferroni"] for r in pub_rows if "covered" in r])))
               for k in NAMES}
    pub_rel = {k: float(np.max([r["rel_diff"][k] for r in pub_rows if "rel_diff" in r])) for k in NAMES}

    payload = dict(
        kind="ecolab.research.r06_real_data", schemaVersion="1.0.0",
        dataset="validation/datasets/foerster-2016-timekill-v1",
        summary=dict(
            files=len(files), observations=len(obs), censored_observations=summary["censored_observations"],
            stage1_parity=dict(compared=n_cmp, unbounded_python=n_unbounded, r_returned_na=n_r_na,
                               max_slope_abs_diff=float(max_slope_abs), max_se_rel_diff=float(max_se_rel)),
            drc_parity=dict(
                r_slopes_ols_max_rel=float(max(r["r_slopes_ols"]["max_rel"] for r in drc_rows if "r_slopes_ols" in r)),
                py_tobit_ols_max_rel=float(max(r["py_tobit_ols"]["max_rel"] for r in drc_rows if "py_tobit_ols" in r)),
                naive_ols_max_rel=float(max(r["naive_ols"]["max_rel"] for r in drc_rows if "naive_ols" in r)),
                files=len(drc_rows),
                r_slopes_within_1e3=int(sum(1 for r in drc_rows if r.get("r_slopes_ols", {}).get("max_rel", 9) <= 1e-3)),
                r_slopes_within_1e2=int(sum(1 for r in drc_rows if r.get("r_slopes_ols", {}).get("max_rel", 9) <= 1e-2)),
                r_slopes_gt_1e3=[dict(file=r["file"], max_rel=r["r_slopes_ols"]["max_rel"],
                                      boundary=engines[(r["file"], "OLS", "r_slopes")]["boundary"])
                                 for r in drc_rows if r.get("r_slopes_ols", {}).get("max_rel", 0) > 1e-3],
                py_tobit_within_1e3=int(sum(1 for r in drc_rows if r.get("py_tobit_ols", {}).get("max_rel", 9) <= 1e-3)),
                py_tobit_gt_1e3=[dict(file=r["file"], max_rel=r["py_tobit_ols"]["max_rel"])
                                 for r in drc_rows if r.get("py_tobit_ols", {}).get("max_rel", 0) > 1e-3]),
            published=dict(rows=len(pub_rows), max_rel_diff=pub_rel, interval_coverage=pub_cov),
            censoring_effect=dict(by_parameter={k: agg_cens(k) for k in NAMES},
                                  files_with_any_gt_10pct=int(sum(any(v > 0.10 for v in r["rel_diff"].values()) for r in cens_rows)),
                                  n_files=len(cens_rows)),
            diagnostics=dict(
                files_with_repeated_minimum=int(sum(1 for f in files if fits[f]["naive_stage1"]["n_repeated_minimum"] > 0)),
                files_with_curvature_flag=int(sum(1 for f in files if fits[f]["naive_stage1"]["n_curvature_flags"] > 0)),
                median_lag1_autocorrelation=float(np.median([fits[f]["naive_stage1"]["median_lag1_autocorrelation"] for f in files])),
                variance_trend_rho_median=float(np.median([
                    engines[(f, "OLS", "r_slopes")]["diagnostics"]["variance_trend"].get("log_concentration", {}).get("spearman_rho", np.nan)
                    for f in files if (f, "OLS", "r_slopes") in engines and engines[(f, "OLS", "r_slopes")].get("status") == "GRID_CONSISTENT"
                ])),
                variance_trend_positive=int(sum(1 for f in files if (f, "OLS", "r_slopes") in engines and
                                                engines[(f, "OLS", "r_slopes")]["diagnostics"]["variance_trend"].get("log_concentration", {}).get("spearman_rho", 0) > 0)),
            ),
        ),
        elapsed_seconds=round(time.time() - t_start, 1),
    )

    # per-file table
    with (a.out / "r06_real_fits.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "pipeline", "method", "status", "kappa", "psiMax", "psiMin", "zMIC", "n_groups", "sse",
                    "robust_eb", "hksj_factor"])
        for f in files:
            for (ff, method, pipe), res in engines.items():
                if ff != f:
                    continue
                if res.get("status") == "GRID_CONSISTENT":
                    p = res["parameters"]
                    w.writerow([f, pipe, method, res["status"], p["kappa"], p["psiMax"], p["psiMin"], p["zMIC"],
                                len(res["groups"]), res["sse"], res.get("robust_eb"), res["inference"]["hksj_factor"]])
                else:
                    w.writerow([f, pipe, method, res.get("status"), "", "", "", "", "", "", "", ""])
    with (a.out / "r06_real_parity.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(parity_rows[0]))
        w.writeheader(); w.writerows(parity_rows)
    with (a.out / "r06_real_published.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["table", "row", "file", "antibiotic", "strain", "kappa", "psiMax", "psiMin", "zMIC",
                    "rel_kappa", "rel_psiMax", "rel_psiMin", "rel_zMIC", "covered_profile_all", "covered_scheffe_all"])
        for r in pub_rows:
            if "engine" not in r:
                w.writerow([r["table"], r["row"], r["file"], r["antibiotic"], r["strain"]])
                continue
            e = r["engine"]
            w.writerow([r["table"], r["row"], r["file"], r["antibiotic"], r["strain"], e["kappa"], e["psiMax"], e["psiMin"], e["zMIC"],
                        r["rel_diff"]["kappa"], r["rel_diff"]["psiMax"], r["rel_diff"]["psiMin"], r["rel_diff"]["zMIC"],
                        all(v["profile"] for v in r["covered"].values()), all(v["scheffe"] for v in r["covered"].values())])
    (a.out / "r06_real_data.json").write_text(json.dumps(_clean(payload), indent=2))
    (a.out / "r06_real_data_detail.json").write_text(json.dumps(_clean(dict(
        parity=parity_rows, drc=drc_rows, published=pub_rows, censoring=cens_rows,
        naive_stage1={f: fits[f]["naive_stage1"] for f in files},
    )), indent=2))
    print(json.dumps(_clean(payload["summary"]), indent=2))
    print("elapsed", payload["elapsed_seconds"], "s")


if __name__ == "__main__":
    main()
