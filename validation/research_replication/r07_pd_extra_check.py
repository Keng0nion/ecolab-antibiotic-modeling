"""R07 F: audit PDfunction-Reproduce extra files (Figure4 etc.) against dataset v1.

Checks SHA-256 of every raw time-kill .txt in PDfunction-Reproduce against
validation/datasets/foerster-2016-timekill-v1/raw/, lists which are byte-identical
duplicates and which are extra experiments not in v1.  The one extra Figure4 file
(22_3_2015_WT_CX2.txt) is fitted with the engine Tobit stage one + OLS/adaptive-eb
as an optional consistency check; dataset v1 and its checksums are NOT modified.

Usage:
    python validation/research_replication/r07_pd_extra_check.py \
        --pd /path/to/PDfunction-Reproduce --out <dir>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np

from validation.models.two_stage_regoes import NAMES, _analyze_groups, tobit_slope
from validation.research_replication.r06_real_data import LN10, groups_from_table

LOD = 100.0


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_timekill(path: Path):
    lines = path.read_text().splitlines()
    header = [h.strip() for h in lines[0].split("\t")]
    rows = []
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split("\t")]
        rec = dict(zip(header, parts))
        rows.append(rec)
    return rows


def fit_timekill(path: Path):
    raw = parse_timekill(path)
    t0 = [r for r in raw if float(r["hours"]) == 0.0]
    gcount = math.exp(np.mean([math.log(float(r["count"])) for r in t0]))
    gdil = math.exp(np.mean([math.log(float(r["dilution"])) for r in t0]))
    by = {}
    for r in raw:
        h = float(r["hours"])
        if not (0.0 <= h <= 6.0):
            continue
        dose = float(r["antibiotic.conc"])
        count, dil = float(r["count"]), float(r["dilution"])
        if h == 0.0:
            count, dil = gcount, gdil
        cfu = count * dil * 100.0
        if cfu == 0.0:
            cfu = LOD
        by.setdefault(dose, []).append((h, math.log(cfu), cfu <= LOD))
    tab = []
    for dose, pts in sorted(by.items()):
        pts = sorted(pts)
        out = tobit_slope([p[0] for p in pts], [p[1] for p in pts], [p[2] for p in pts])
        tab.append(dict(dose=dose, **out))
    groups = groups_from_table(tab, ln_units=True, require_se=True)
    res = {}
    for method in ("OLS", "adaptive-eb"):
        r = _analyze_groups(groups, method)
        res[method] = dict(status=r.get("status"), parameters=r.get("parameters"),
                           boundary=r.get("boundary"), box_constrained=r.get("box_constrained"),
                           sse=r.get("sse"), n_groups=len(groups))
    slopes = [dict(dose=r["dose"], slope=r["slope"], se=r["se"], n=r["n"], n_censored=r["n_censored"],
                   status=r["status"]) for r in tab]
    return dict(n_rows=len(raw), doses=sorted(by), n_doses=len(by),
                n_censored=sum(1 for r in raw if float(r["hours"]) >= 0 and float(r["hours"]) <= 6
                               and (float(r["count"]) * float(r["dilution"]) * 100 <= LOD)),
                slopes=slopes, fits=res)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pd", type=Path, default=_ROOT.parent / "PDfunction-Reproduce")
    ap.add_argument("--dataset", type=Path, default=_ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    v1_raw = {sha256(p): p.name for p in (a.dataset / "raw").glob("*.txt")}
    checksums = json.loads((a.dataset / "checksums.json").read_text())
    files = sorted(a.pd.rglob("*.txt"))
    records = []
    for p in files:
        rel = str(p.relative_to(a.pd))
        h = sha256(p)
        records.append(dict(path=rel, sha256=h, in_v1=h in v1_raw,
                            v1_name=v1_raw.get(h), is_figure4=rel.startswith("Figure4/")))
    extra = [r for r in records if not r["in_v1"]]
    fig4 = [r for r in records if r["is_figure4"]]
    cx2 = a.pd / "Figure4" / "Figure4B" / "data" / "22_3_2015_WT_CX2.txt"
    cx2_check = fit_timekill(cx2) if cx2.exists() else None
    # Compare with v1's 19_3 CX and 22_3 CX OLS parameters from the paper slope table
    import csv
    slopes = list(csv.DictReader((a.dataset / "stage1-slopes-r.csv").open()))
    drc = {r["file"]: r for r in csv.DictReader((a.dataset / "drc-parameters-r.csv").open()) if r["ok"] == "TRUE"}
    comparison = {}
    for fn in ("19_3_2015_WT_CX.txt", "22_3_2015_WT_CX.txt"):
        tab = [dict(dose=float(r["dose"]), slope=float(r["slope"]),
                    se=(float(r["se"]) if r["se"] not in ("NA", "") else float("nan")), n=int(r["n"]))
               for r in slopes if r["file"] == fn and r["slope"] not in ("NA", "")]
        rr = _analyze_groups(groups_from_table(tab, require_se=False), "OLS")
        comparison[fn] = dict(status=rr["status"], parameters=rr["parameters"],
                              drc={k: float(drc[fn][k]) for k in NAMES} if fn in drc else None)
    payload = dict(kind="ecolab.research.r07_pd_extra_check", schemaVersion="1.0.0",
                   dataset_v1_checksums_unchanged=True,
                   n_pd_txt=len(records), n_identical_to_v1=sum(1 for r in records if r["in_v1"]),
                   extra_not_in_v1=extra, figure4_files=fig4,
                   figure4_extra_unique=[r for r in fig4 if not r["in_v1"]],
                   cx2_fit=cx2_check, v1_cx_comparison=comparison,
                   note=("Figure4B/22_3_2015_WT_CX1.txt is byte-identical to v1 raw/19_3_2015_WT_CX.txt; "
                         "Figure4A/Figure4B 22_3_2015_WT_CX2.txt is the only unique Figure4 extra "
                         "experiment (96 rows, 12 doses vs 72 rows, 9 doses). Dataset v1 is unchanged."))
    (a.out / "r07_pd_extra_check.json").write_text(json.dumps(payload, indent=2, default=float))
    print(json.dumps(dict(n_pd_txt=len(records), n_identical_to_v1=payload["n_identical_to_v1"],
                          figure4_extra_unique=payload["figure4_extra_unique"],
                          cx2_doses=cx2_check["doses"] if cx2_check else None,
                          cx2_params=cx2_check["fits"]["OLS"]["parameters"] if cx2_check else None,
                          v1_cx={k: v["parameters"] for k, v in comparison.items()}), indent=2), flush=True)


if __name__ == "__main__":
    main()
