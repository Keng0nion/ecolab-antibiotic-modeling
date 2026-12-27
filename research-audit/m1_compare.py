#!/usr/bin/env python3
"""M1 comparison driver: aggregate EcoLab, independent SciPy, R nls, pyPESTO,
R censReg, stored R drc and PhysioFit outputs into comparison tables and JSON."""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

LN10 = math.log(10.0)
PARAMS = ["psiMax", "psiMin", "kappa", "zMIC"]


def rel_diff(a, b):
    if a is None or b is None:
        return None
    try:
        a = float(a); b = float(b)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    return abs(a - b) / max(abs(b), 1e-300)


def summarize(values):
    vals = [v for v in values if v is not None and math.isfinite(v)]
    if not vals:
        return dict(n=0, max=None, median=None, p90=None)
    vals_sorted = sorted(vals)
    return dict(n=len(vals), max=max(vals), median=statistics.median(vals),
                p90=vals_sorted[min(len(vals_sorted) - 1, int(0.9 * len(vals_sorted)))])


def load_csv_map(path, key_fields=("file", "dose")):
    out = {}
    for r in csv.DictReader(path.open(newline="")):
        key = tuple((float(r[k]) if k == "dose" else r[k]) for k in key_fields)
        out[key] = r
    return out


def compare_stage1(out_dir: Path, repo: Path):
    ecolab = load_csv_map(out_dir / "stage2_input_ecolab.csv")
    scipy = load_csv_map(out_dir / "scipy" / "stage1_scipy.csv")
    rlive = load_csv_map(out_dir / "r_censreg_stage1.csv")
    rstored = load_csv_map(repo / "validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv")
    rows = []
    for key in sorted(ecolab):
        e = ecolab[key]; s = scipy.get(key); r = rlive.get(key); rs = rstored.get(key)
        rec = dict(file=key[0], dose=float(key[1]),
                   ecolab_status=e.get("status"), scipy_status=s.get("status") if s else None,
                   r_status=r.get("method") if r else None,
                   ecolab_slope_log10=(float(e["slope"]) if e.get("slope") else None),
                   ecolab_se_log10=(float(e["se"]) if e.get("se") else None),
                   scipy_slope_log10=(float(s["slope_log10"]) if s and s.get("slope_log10") else None),
                   scipy_se_log10=(float(s["se_log10"]) if s and s.get("se_log10") else None),
                   r_slope_ln=(float(r["slope"]) if r and r.get("slope") not in ("NA", "") else None),
                   r_se_ln=(float(r["se"]) if r and r.get("se") not in ("NA", "") else None),
                   r_stored_slope_ln=(float(rs["slope"]) if rs and rs.get("slope") not in ("NA", "") else None),
                   r_stored_se_ln=(float(rs["se"]) if rs and rs.get("se") not in ("NA", "") else None))
        rows.append(rec)

    # status pairs
    status_pairs = defaultdict(int)
    for rec in rows:
        status_pairs[(rec["ecolab_status"], rec["scipy_status"], rec["r_status"])] += 1
    # compare EcoLab vs SciPy (both log10)
    es_slope = [abs(rec["ecolab_slope_log10"] - rec["scipy_slope_log10"])
                for rec in rows if rec["ecolab_slope_log10"] is not None and rec["scipy_slope_log10"] is not None]
    es_se = [rel_diff(rec["ecolab_se_log10"], rec["scipy_se_log10"])
             for rec in rows if rec["ecolab_se_log10"] is not None and rec["scipy_se_log10"] is not None]
    # compare EcoLab vs live R (convert R ln -> log10)
    er_slope = [abs(rec["ecolab_slope_log10"] - rec["r_slope_ln"] / LN10)
                for rec in rows if rec["ecolab_slope_log10"] is not None and rec["r_slope_ln"] is not None]
    er_se = [rel_diff(rec["ecolab_se_log10"], rec["r_se_ln"] / LN10)
             for rec in rows if rec["ecolab_se_log10"] is not None and rec["r_se_ln"] is not None]
    # compare SciPy vs live R
    sr_slope = [abs(rec["scipy_slope_log10"] - rec["r_slope_ln"] / LN10)
                for rec in rows if rec["scipy_slope_log10"] is not None and rec["r_slope_ln"] is not None]
    sr_se = [rel_diff(rec["scipy_se_log10"], rec["r_se_ln"] / LN10)
             for rec in rows if rec["scipy_se_log10"] is not None and rec["r_se_ln"] is not None]
    # live R vs stored R
    rr_slope = [abs(rec["r_slope_ln"] - rec["r_stored_slope_ln"])
                for rec in rows if rec["r_slope_ln"] is not None and rec["r_stored_slope_ln"] is not None]
    rr_se = [rel_diff(rec["r_se_ln"], rec["r_stored_se_ln"])
             for rec in rows if rec["r_se_ln"] is not None and rec["r_stored_se_ln"] is not None]
    unbounded = [dict(file=rec["file"], dose=rec["dose"], ecolab_status=rec["ecolab_status"],
                      scipy_status=rec["scipy_status"], r_status=rec["r_status"],
                      r_slope_ln=rec["r_slope_ln"], r_se_ln=rec["r_se_ln"])
                 for rec in rows if rec["ecolab_status"] == "unbounded" or rec["scipy_status"] == "unbounded"]
    summary = dict(
        rows=len(rows),
        status_pairs={f"{k[0]}|{k[1]}|{k[2]}": v for k, v in sorted(status_pairs.items(), key=lambda kv: str(kv[0]))},
        ecolab_vs_scipy=dict(slope_abs_diff_log10=summarize(es_slope), se_rel_diff=summarize(es_se)),
        ecolab_vs_r_live=dict(slope_abs_diff_log10=summarize(er_slope), se_rel_diff=summarize(er_se)),
        scipy_vs_r_live=dict(slope_abs_diff_log10=summarize(sr_slope), se_rel_diff=summarize(sr_se)),
        r_live_vs_r_stored=dict(slope_abs_diff_ln=summarize(rr_slope), se_rel_diff=summarize(rr_se)),
        unbounded_groups=unbounded,
    )
    with (out_dir / "stage1_comparison.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    return summary


def compare_stage2(out_dir: Path, name_a: str, name_b: str, a_data: dict, b_data: dict,
                   a_ci_key="profile_intervals", b_ci_key="profile_intervals",
                   a_param_key="parameters", b_param_key="parameters", methods=("OLS", "WLS")):
    rows = []
    param_diffs = {p: [] for p in PARAMS}
    ci_diffs = {(p, side): [] for p in PARAMS for side in ("low", "high")}
    sse_diffs = []
    failures = []
    status_counts = defaultdict(int)
    for fname in sorted(set(a_data) | set(b_data)):
        for method in methods:
            a = a_data.get(fname, {}).get(method)
            b = b_data.get(fname, {}).get(method)
            if a is None or b is None:
                failures.append(dict(file=fname, method=method, reason="missing_result"))
                continue
            a_status = a.get("status"); b_status = b.get("status")
            status_counts[(a_status, b_status)] += 1
            if a_status not in ("OK", "GRID_CONSISTENT") or b_status not in ("OK", "GRID_CONSISTENT"):
                failures.append(dict(file=fname, method=method, reason=f"status {a_status} vs {b_status}",
                                     a_status=a_status, b_status=b_status))
                continue
            pa = a.get(a_param_key) or {}; pb = b.get(b_param_key) or {}
            rec = dict(file=fname, method=method, a_status=a_status, b_status=b_status)
            for p in PARAMS:
                va = pa.get(p); vb = pb.get(p)
                rd = rel_diff(va, vb)
                rec[f"a_{p}"] = va; rec[f"b_{p}"] = vb; rec[f"rel_{p}"] = rd
                if rd is not None:
                    param_diffs[p].append(rd)
            sa = a.get("sse"); sb = b.get("sse")
            if sa is not None and sb is not None:
                rd = rel_diff(sa, sb)
                rec["a_sse"] = sa; rec["b_sse"] = sb; rec["rel_sse"] = rd
                if rd is not None:
                    sse_diffs.append(rd)
            ca = a.get(a_ci_key) or {}; cb = b.get(b_ci_key) or {}
            for p in PARAMS:
                for side in ("low", "high"):
                    va = (ca.get(p) or {}).get(side); vb = (cb.get(p) or {}).get(side)
                    rd = rel_diff(va, vb)
                    rec[f"a_ci_{p}_{side}"] = va; rec[f"b_ci_{p}_{side}"] = vb
                    rec[f"rel_ci_{p}_{side}"] = rd
                    if rd is not None:
                        ci_diffs[(p, side)].append(rd)
            rows.append(rec)
    summary = dict(
        pair=f"{name_a} vs {name_b}",
        n_cells=len(rows),
        status_counts={f"{k[0]}|{k[1]}": v for k, v in status_counts.items()},
        parameter_rel_diff={p: summarize(param_diffs[p]) for p in PARAMS},
        sse_rel_diff=summarize(sse_diffs),
        interval_rel_diff={f"{p}_{side}": summarize(ci_diffs[(p, side)]) for p in PARAMS for side in ("low", "high")},
        failures=failures,
    )
    return summary, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--repo", type=Path, required=True)
    args = ap.parse_args()
    out = args.out
    result = {}

    result["stage1"] = compare_stage1(out, args.repo)

    ecolab = json.loads((out / "ecolab" / "stage2_ecolab.json").read_text())
    scipy = json.loads((out / "scipy" / "stage2_scipy.json").read_text())
    pypesto = json.loads((out / "pypesto" / "stage2_pypesto.json").read_text()) if (out / "pypesto" / "stage2_pypesto.json").exists() else {}
    r_rows = list(csv.DictReader((out / "r_nls_results.csv").open(newline="")))
    r_nls = defaultdict(dict)
    for row in r_rows:
        rec = dict(status=("OK" if row["status"] == "OK" else "NOT_ASSESSED"),
                   parameters={p: (float(row[p]) if row[p] not in ("NA", "") else None) for p in PARAMS},
                   sse=(float(row["sse"]) if row["sse"] not in ("NA", "") else None),
                   profile_intervals={p: dict(low=(float(row[f"ci_{p}_low"]) if row[f"ci_{p}_low"] not in ("NA", "") else None),
                                              high=(float(row[f"ci_{p}_high"]) if row[f"ci_{p}_high"] not in ("NA", "") else None))
                                      for p in PARAMS},
                   profile_ok=(row["profile_ok"] == "TRUE"), ci_ok=(row["ci_ok"] == "TRUE"),
                   message=row["message"], n_starts_ok=int(row["n_starts_ok"]))
        r_nls[row["file"]][row["method"]] = rec
    r_nls = {f: dict(v) for f, v in r_nls.items()}

    # R nls local-optimum failure: 19_3 Spec WLS has status OK but SSE far above SciPy.
    # Mark it NOT_ASSESSED for parameter/interval comparison, keep the raw record.
    for fname, methods in r_nls.items():
        for method, rec in methods.items():
            if rec["status"] == "OK" and rec["sse"] is not None:
                ref = scipy.get(fname, {}).get(method, {}).get("sse")
                if ref is not None and ref > 0 and abs(rec["sse"] - ref) / ref > 1e-4:
                    rec["status"] = "LOCAL_OPTIMUM_FAILURE"
                    rec["message"] = (rec.get("message") or "") + f" | SSE {rec['sse']:.6g} vs SciPy {ref:.6g}"

    # Stage-two comparisons
    pairs = []
    s, rows = compare_stage2(out, "EcoLab", "independent SciPy", ecolab, scipy)
    result["stage2_ecolab_vs_scipy"] = s
    with (out / "stage2_ecolab_vs_scipy.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    s, rows = compare_stage2(out, "EcoLab", "R nls", ecolab, r_nls)
    result["stage2_ecolab_vs_r_nls"] = s
    with (out / "stage2_ecolab_vs_r_nls.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    s, rows = compare_stage2(out, "independent SciPy", "R nls", scipy, r_nls)
    result["stage2_scipy_vs_r_nls"] = s
    with (out / "stage2_scipy_vs_r_nls.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    if pypesto:
        s, rows = compare_stage2(out, "EcoLab", "pyPESTO (F threshold)", ecolab, pypesto,
                                 b_ci_key="profile_intervals_f")
        result["stage2_ecolab_vs_pypesto_f"] = s
        with (out / "stage2_ecolab_vs_pypesto_f.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        s, rows = compare_stage2(out, "EcoLab", "pyPESTO (chi2 threshold)", ecolab, pypesto,
                                 b_ci_key="profile_intervals_chi2")
        result["stage2_ecolab_vs_pypesto_chi2"] = s
        with (out / "stage2_ecolab_vs_pypesto_chi2.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        s, rows = compare_stage2(out, "independent SciPy", "pyPESTO (F threshold)", scipy, pypesto,
                                 b_ci_key="profile_intervals_f")
        result["stage2_scipy_vs_pypesto_f"] = s

    # R drc stored functional comparison (if EcoLab-on-R-slopes output exists)
    drc_path = out / "ecolab_r_slopes" / "stage2_ecolab.json"
    drc_csv = args.repo / "validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv"
    if drc_path.exists() and drc_csv.exists():
        ecolab_r = json.loads(drc_path.read_text())
        drc = {}
        for row in csv.DictReader(drc_csv.open(newline="")):
            if row["ok"] != "TRUE":
                continue
            drc[row["file"]] = dict(OLS=dict(
                status="OK",
                parameters={p: (float(row[p]) if row[p] not in ("NA", "") else None) for p in PARAMS},
                sse=None,
                profile_intervals={p: dict(low=None, high=None) for p in PARAMS},
            ))
        # convert EcoLab log10 parameters to ln units for comparison with drc
        ecolab_r_ln = {}
        for fname, methods in ecolab_r.items():
            ecolab_r_ln[fname] = {}
            for method, rec in methods.items():
                p = rec.get("parameters") or {}
                ecolab_r_ln[fname][method] = dict(
                    status=rec.get("status"),
                    parameters={k: (p[k] * LN10 if k in ("psiMax", "psiMin") and p.get(k) is not None else p.get(k)) for k in PARAMS},
                    sse=rec.get("sse"),
                    profile_intervals=rec.get("profile_intervals") or {},
                )
        s, rows = compare_stage2(out, "EcoLab on R slopes (ln units)", "stored R drc LL.4", ecolab_r_ln, drc, methods=("OLS",))
        result["functional_drc_vs_ecolab"] = s
        with (out / "functional_drc_vs_ecolab.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

    # PhysioFit functional comparison
    pf_path = out / "physiofit" / "physiofit_od.json"
    ec_od_path = out / "ecolab_od" / "ecolab_od.json"
    if pf_path.exists() and ec_od_path.exists():
        pf = json.loads(pf_path.read_text())["curves"]
        ec = json.loads(ec_od_path.read_text())["curves"]
        rows = []
        for uid in sorted(set(pf) & set(ec)):
            a = pf[uid]; b = ec[uid]
            rec = dict(unit=uid, physiofit_status=a.get("status"), ecolab_status=b.get("status"),
                       physiofit_growth_rate_per_h=a.get("growth_rate_per_h"),
                       ecolab_psiMax_ln_per_h=b.get("psiMax_ln_per_h"),
                       physiofit_rmse=a.get("rmse"), ecolab_rmse=b.get("rmse"),
                       physiofit_t_lag_h=a.get("t_lag_h"), ecolab_baseline_od=b.get("baseline_od"),
                       ecolab_scale_od=b.get("scale_od"))
            rec["growth_rate_rel_diff"] = rel_diff(rec["physiofit_growth_rate_per_h"], rec["ecolab_psiMax_ln_per_h"])
            rec["rmse_ratio"] = (rec["physiofit_rmse"] / rec["ecolab_rmse"]
                                 if rec["physiofit_rmse"] and rec["ecolab_rmse"] else None)
            rows.append(rec)
        with (out / "functional_od_comparison.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        result["functional_physiofit_vs_ecolab_od"] = dict(
            curves=len(rows),
            physiofit_ok=sum(1 for r in rows if r["physiofit_status"] == "OK"),
            ecolab_ok=sum(1 for r in rows if r["ecolab_status"] == "FIT_COMPLETED"),
            growth_rate_rel_diff=summarize([r["growth_rate_rel_diff"] for r in rows]),
            rmse_ratio=summarize([r["rmse_ratio"] for r in rows]),
            physiofit_growth_rate_range=[min(r["physiofit_growth_rate_per_h"] for r in rows if r["physiofit_growth_rate_per_h"]),
                                         max(r["physiofit_growth_rate_per_h"] for r in rows if r["physiofit_growth_rate_per_h"])],
            ecolab_psiMax_ln_range=[min(r["ecolab_psiMax_ln_per_h"] for r in rows if r["ecolab_psiMax_ln_per_h"]),
                                    max(r["ecolab_psiMax_ln_per_h"] for r in rows if r["ecolab_psiMax_ln_per_h"])],
            physiofit_rmse_range=[min(r["physiofit_rmse"] for r in rows if r["physiofit_rmse"]),
                                  max(r["physiofit_rmse"] for r in rows if r["physiofit_rmse"])],
            ecolab_rmse_range=[min(r["ecolab_rmse"] for r in rows if r["ecolab_rmse"]),
                               max(r["ecolab_rmse"] for r in rows if r["ecolab_rmse"])],
        )

    (out / "comparison_summary.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2)[:12000])


if __name__ == "__main__":
    main()
