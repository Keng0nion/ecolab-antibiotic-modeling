"""R07 D3/D4: optional Tobit stage-one parity with R censReg and all-censored handling.

Compares the engine's ``tobit_slope`` (used by ``stage_one(..., censoring='tobit')``)
against the reference R ``censReg`` / ``lm`` table ``stage1-slopes-r.csv`` on all 246
concentration groups with a finite R slope and SE, in natural-log CFU/mL per hour units
(the paper's convention; both the engine input and the R table are natural-log based,
and no ln 10 conversion is applied). ``rows_for_file`` converts the paper rows to
log10 CFU/mL for the engine inputs (``stage_one`` / ``analyze``); the parity
comparison uses the natural-log paper rows directly.

Also verifies the three all-censored groups with no finite MLE are flagged
``unbounded`` by Python and that ``stage_one(..., censoring='tobit')`` raises an
actionable error for them unless ``on_unbounded='drop'``.

Usage:
    python validation/research_replication/r07_tobit.py --out <dir>
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from validation.models.two_stage_regoes import analyze, stage_one, tobit_slope
from validation.research_replication.r06_real_data import LN10, load_observations, paper_stage_rows


def rows_for_file(obs, file):
    """Paper-preprocessed rows of one file with the Foerster censored flag."""
    rows = []
    for dose, pts in sorted(paper_stage_rows(obs, file).items()):
        for h, log_cfu, cens in pts:
            rows.append(dict(group=f"{dose:.6g}", concentration_mg_l=repr(float(dose)),
                             time_h=repr(float(h)), log10_cfu_ml=repr(float(log_cfu / LN10)),
                             censoring=("left" if cens else "none"), censored=(1 if cens else 0)))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", type=Path, default=_ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = time.time()
    a.out.mkdir(parents=True, exist_ok=True)
    obs = load_observations(a.dataset)
    ref_rows = list(csv.DictReader((a.dataset / "stage1-slopes-r.csv").open()))
    ref = {(r["file"], float(r["dose"])): r for r in ref_rows}
    files = sorted({r["file"] for r in obs})

    parity = []
    n_cmp = n_unbounded = n_skip = 0
    max_slope_abs = max_se_rel = 0.0
    worst = None
    for f in files:
        for dose, pts in sorted(paper_stage_rows(obs, f).items()):
            t = [p[0] for p in pts]; y = [p[1] for p in pts]; cens = [p[2] for p in pts]
            out = tobit_slope(t, y, cens)
            r = ref[(f, float(dose))]
            rec = dict(file=f, dose=float(dose), n=out["n"], n_censored=out["n_censored"],
                       py_status=out["status"], py_slope=out["slope"], py_se=out["se"],
                       r_method=r["method"], r_slope=(float(r["slope"]) if r["slope"] != "NA" else None),
                       r_se=(float(r["se"]) if r["se"] != "NA" else None))
            if out["status"] == "unbounded":
                n_unbounded += 1
                rec["comparable"] = False
            elif r["slope"] == "NA" or r["se"] == "NA":
                n_skip += 1
                rec["comparable"] = False
            else:
                n_cmp += 1
                ds = abs(out["slope"] - float(r["slope"]))
                dse = abs(out["se"] - float(r["se"])) / float(r["se"])
                rec.update(comparable=True, slope_abs_diff=ds, se_rel_diff=dse)
                if ds > max_slope_abs:
                    max_slope_abs = ds
                    worst = dict(file=f, dose=float(dose), py_slope=out["slope"], r_slope=float(r["slope"]))
                max_se_rel = max(max_se_rel, dse)
            parity.append(rec)

    with (a.out / "r07_tobit_parity.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(parity[0].keys()))
        w.writeheader(); w.writerows(parity)

    # all-censored groups: actionable error by default, drop with on_unbounded='drop'
    all_censored = [r for r in parity if r["py_status"] == "unbounded"]
    error_checks = []
    for f in sorted({r["file"] for r in all_censored}):
        rows = rows_for_file(obs, f)
        try:
            stage_one(rows, censoring="tobit")
            raised = False; message = ""
        except ValueError as exc:
            raised = True; message = str(exc)
        kept = stage_one(rows, censoring="tobit", on_unbounded="drop")
        error_checks.append(dict(file=f, raised=raised, message=message[:200],
                                 n_groups_total=len({r["group"] for r in rows}), n_groups_dropped=len(kept)))

    # one complete file through analyze(censoring='tobit')
    demo_file = "22_3_2015_WT_AZ.txt"
    demo_rows = rows_for_file(obs, demo_file)
    demo = analyze(demo_rows, "adaptive-eb", censoring="tobit")
    demo_summary = dict(file=demo_file, status=demo["status"], parameters=demo["parameters"],
                        boundary=demo["boundary"], box_constrained=demo.get("box_constrained"),
                        stage_one_censoring=demo.get("stage_one_censoring"),
                        n_groups=len(demo["groups"]),
                        censored_groups=int(sum(1 for g in demo["groups"] if g.get("n_censored", 0) > 0)))

    payload = dict(kind="ecolab.research.r07_tobit", schemaVersion="1.0.0",
                   dataset="validation/datasets/foerster-2016-timekill-v1",
                   summary=dict(compared=n_cmp, unbounded_python=n_unbounded, skipped_r_na=n_skip,
                                max_slope_abs_diff=float(max_slope_abs), max_se_rel_diff=float(max_se_rel),
                                worst=worst, all_censored_groups=all_censored,
                                all_censored_error_checks=error_checks,
                                demo_analyze=demo_summary),
                   elapsed_seconds=round(time.time() - t0, 1))
    (a.out / "r07_tobit.json").write_text(json.dumps(payload, indent=2, default=float))
    print(json.dumps(payload["summary"], indent=2, default=float)[:2500], flush=True)
    print("elapsed", payload["elapsed_seconds"], "s", flush=True)


if __name__ == "__main__":
    main()
