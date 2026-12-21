"""Convert curated time-kill tables to the five-column two-stage engine CSV.

This module is deliberately small and deterministic.  It never fits the engine and
never inspects response values to choose a time window: the window and the detection
limit are explicit arguments recorded in the conversion log.

Supported inputs
----------------
``foerster``
    The normalised Foerster et al. (2016) long table distributed with this repository
    (``foerster-2016-timekill-v1.csv``).  Hour-0 count and dilution are replaced by
    their geometric means across the file, CFU = count * dilution * 100, zero counts
    are set to the 100 CFU/mL detection limit and flagged left-censored; only rows in
    ``[0, time_max]`` are kept.  Group identifiers are ``file::dose`` so that files
    sharing a dose never collide.
``long``
    Any long table with explicit columns named by the caller.  ``log10_cfu_ml`` may be
    supplied directly; ``cfu_per_ml`` is log10-transformed when present.

Output columns are exactly ``group, concentration_mg_l, time_h, log10_cfu_ml, censoring``
with ``censoring`` in ``{none, left}``.
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

FIELDS = ["group", "concentration_mg_l", "time_h", "log10_cfu_ml", "censoring"]
LOD_CFU_PER_ML = 100.0


def foerster_rows(obs, file: str, time_max: float = 6.0, lod: float = LOD_CFU_PER_ML):
    """Return engine rows for one Foerster file (paper preprocessing, explicit window)."""
    rows = [r for r in obs if r["file"] == file]
    if not rows:
        raise ValueError(f"file not found in table: {file}")
    t0 = [r for r in rows if float(r["time_h"]) == 0.0]
    if not t0:
        raise ValueError(f"no hour-0 rows for {file}")
    gcount = math.exp(float(np.mean([math.log(float(r["count"])) for r in t0])))
    gdil = math.exp(float(np.mean([math.log(float(r["dilution"])) for r in t0])))
    by = defaultdict(list)
    for r in rows:
        h = float(r["time_h"])
        if h < 0.0 or h > time_max:
            continue
        count, dil = float(r["count"]), float(r["dilution"])
        if h == 0.0:
            count, dil = gcount, gdil
        cfu = count * dil * 100.0
        cens = cfu <= lod
        if cfu == 0.0:
            cfu = lod
        by[float(r["dose_mg_l"])].append((h, math.log10(cfu), cens))
    out = []
    for dose, pts in sorted(by.items()):
        pts = sorted(pts)
        times = [p[0] for p in pts]
        if len(set(times)) != len(times):
            raise ValueError(f"duplicate time point in {file} dose {dose}")
        for h, y, cens in pts:
            out.append({"group": f"{file}::{dose:.6g}", "concentration_mg_l": f"{dose:.10g}",
                        "time_h": f"{h:g}", "log10_cfu_ml": f"{y:.12g}",
                        "censoring": "left" if cens else "none"})
    return out


def long_rows(rows, group_col="group", concentration_col="concentration_mg_l",
              time_col="time_h", log10_col="log10_cfu_ml", cfu_col=None,
              censoring_col="censoring"):
    """Validate and normalise an explicit long table to engine rows."""
    out = []
    for i, r in enumerate(rows):
        try:
            conc = float(r[concentration_col]); t = float(r[time_col])
            if log10_col in r and r[log10_col] not in ("", None):
                y = float(r[log10_col])
            elif cfu_col and cfu_col in r:
                cfu = float(r[cfu_col])
                if cfu <= 0:
                    raise ValueError("cfu_per_ml must be positive; flag left-censoring explicitly")
                y = math.log10(cfu)
            else:
                raise KeyError(log10_col)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid row {i + 1}: {exc}") from None
        if conc < 0 or t < 0 or not np.isfinite([conc, t, y]).all():
            raise ValueError(f"invalid negative or non-finite value at row {i + 1}")
        flag = str(r.get(censoring_col, "none")).strip().lower()
        if flag in ("", "none", "0", "false", "no"):
            flag = "none"
        elif flag in ("left", "censored", "lod", "1", "true", "yes"):
            flag = "left"
        else:
            raise ValueError(f"invalid censoring flag at row {i + 1}: {flag}")
        out.append({"group": str(r[group_col]), "concentration_mg_l": f"{conc:.10g}",
                    "time_h": f"{t:g}", "log10_cfu_ml": f"{y:.12g}", "censoring": flag})
    return out


def write_engine_csv(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return path


def summary(rows):
    groups = {r["group"] for r in rows}
    conc = {r["concentration_mg_l"] for r in rows}
    per_group = defaultdict(int)
    for r in rows:
        per_group[r["group"]] += 1
    return {"rows": len(rows), "groups": len(groups), "concentrations": len(conc),
            "min_timepoints": min(per_group.values()) if per_group else 0,
            "left_censored": sum(r["censoring"] == "left" for r in rows)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--foerster-csv", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--time-max", type=float, default=6.0)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    with open(a.foerster_csv, newline="") as fh:
        obs = list(csv.DictReader(fh))
    rows = foerster_rows(obs, a.file, time_max=a.time_max)
    write_engine_csv(rows, a.out)
    print(summary(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
