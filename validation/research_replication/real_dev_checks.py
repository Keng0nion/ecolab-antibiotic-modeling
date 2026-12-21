"""Development-set checks on Foerster (2016): leave-one-concentration-out prediction
and between-experiment point-estimate/interval compatibility.  No coverage claims."""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np
from validation.models.two_stage_regoes import NAMES, _analyze_groups, fit_two_stage, predict
from validation.research_replication.r06_real_data import groups_from_table

FOER = _ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1"


def load_slopes():
    rows = list(csv.DictReader((FOER / "stage1-slopes-r.csv").open()))
    by = defaultdict(list)
    for r in rows:
        if r["slope"] in ("NA", ""):
            continue
        by[r["file"]].append(dict(dose=float(r["dose"]), slope=float(r["slope"]),
                                  se=(float(r["se"]) if r["se"] not in ("NA", "") else float("nan")),
                                  n=int(r["n"])))
    return by


def loo_prediction(by):
    out = []
    for fn, tab in sorted(by.items()):
        for k in range(len(tab)):
            train = tab[:k] + tab[k + 1:]
            if len(train) < 5 or len({x["dose"] for x in train}) < 5:
                continue
            groups = groups_from_table(train, require_se=False)
            c = np.array([g["concentration"] for g in groups]); y = np.array([g["slope"] for g in groups])
            fit = fit_two_stage(c, y, np.ones(len(y)))
            if fit is None:
                out.append(dict(file=fn, held_out=tab[k]["dose"], observed=tab[k]["slope"],
                                predicted=np.nan, error=np.nan, valid=False)); continue
            pred = float(predict(np.array([tab[k]["dose"]]), fit["z"])[0])
            out.append(dict(file=fn, held_out=tab[k]["dose"], observed=tab[k]["slope"],
                            predicted=pred, error=pred - tab[k]["slope"], valid=True))
    return out


def pair_compatibility(by):
    """For each drug pair, check whether file B's point estimate lies in file A's profile CI."""
    fits = {}
    for fn, tab in sorted(by.items()):
        r = _analyze_groups(groups_from_table(tab, require_se=False), "OLS")
        fits[fn] = r
    # Independent replicate experiments: 19_3_2015_WT_* and 22_3_2015_WT_* for the same drug.
    # WHO ciprofloxacin files are different strains, not replicates, and are excluded here.
    pairs = []
    names = sorted(fits)
    for a in names:
        for b in names:
            if a >= b:
                continue
            if not (a.startswith("19_3_2015_WT_") and b.startswith("22_3_2015_WT_")):
                continue
            da = a.replace(".txt", "").split("_")[-1]; db = b.replace(".txt", "").split("_")[-1]
            if da != db:
                continue
            if not (fits[a]["status"] == "GRID_CONSISTENT" and fits[b]["status"] == "GRID_CONSISTENT"):
                continue
            for direction, src, dst in (("A_in_B", a, b), ("B_in_A", b, a)):
                ivs = fits[dst].get("profile_intervals", {})
                for j, name in enumerate(NAMES):
                    iv = ivs.get(name)
                    if not iv:
                        continue
                    val = fits[src]["parameters"][name]
                    pairs.append(dict(pair=f"{a}|{b}", direction=direction, parameter=name,
                                      point=val, low=iv["low"], high=iv["high"],
                                      inside=bool(iv["low"] <= val <= iv["high"])))
    return pairs, fits


def main(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    by = load_slopes()
    loo = loo_prediction(by)
    with (out / "real_loo_predictions.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(loo[0])); w.writeheader(); w.writerows(loo)
    err = np.array([r["error"] for r in loo if r["valid"]], float)
    summary_loo = dict(n=int(len(err)), rmse=float(np.sqrt(np.mean(err ** 2))),
                       mae=float(np.mean(np.abs(err))), median_abs=float(np.median(np.abs(err))))
    pairs, fits = pair_compatibility(by)
    with (out / "real_pair_compatibility.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(pairs[0])); w.writeheader(); w.writerows(pairs)
    summary_pair = dict(n=int(len(pairs)), inside=int(sum(p["inside"] for p in pairs)),
                        inside_rate=float(np.mean([p["inside"] for p in pairs])),
                        n_pairs=len({p["pair"] for p in pairs}))
    summary = dict(loo=summary_loo, pair_compatibility=summary_pair)
    (out / "real_dev_checks.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
