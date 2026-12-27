#!/usr/bin/env python3
"""Run the EcoLab two-stage engine on the canonical M1 stage-one input and save results."""
from __future__ import annotations
import argparse, csv, json, sys, time
from collections import defaultdict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "validation").exists():
    ROOT = ROOT / "repo"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from validation.models.two_stage_regoes import _analyze_groups  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage1", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--methods", default="OLS,WLS")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(args.stage1.open(newline="")))
    by_file = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    out = {}
    t0 = time.time()
    for fname in sorted(by_file):
        out[fname] = {}
        for method in methods:
            groups = []
            for r in by_file[fname]:
                if r.get("status") in ("unbounded", "failed") or not r.get("slope"):
                    continue
                try:
                    slope = float(r["slope"])
                except (TypeError, ValueError):
                    continue
                if not np.isfinite(slope):
                    continue
                se = None
                try:
                    se = float(r["se"])
                except (TypeError, ValueError):
                    se = None
                if method == "WLS" and (se is None or not np.isfinite(se) or se <= 0):
                    continue
                groups.append(dict(group=f"{float(r['dose']):.6g}", concentration=float(r["dose"]),
                                   slope=slope, variance=(se * se if se is not None and np.isfinite(se) else float("nan")),
                                   df=max(int(r["n"]) - 2, 1), sxx=1.0))
            if len(groups) < 5:
                out[fname][method] = dict(status="NOT_ASSESSED", reason="fewer_than_5_groups", n=len(groups))
                continue
            res = _analyze_groups(groups, method=method)
            out[fname][method] = dict(
                status=res.get("status"),
                parameters=res.get("parameters"),
                sse=res.get("sse"),
                n=len(groups),
                residual_df=res.get("residual_df"),
                delta_nll_threshold=res.get("delta_nll_threshold"),
                profile_intervals=res.get("profile_intervals"),
                standard_errors=(res.get("inference") or {}).get("standard_errors"),
                standard_errors_log=(res.get("inference") or {}).get("standard_errors_log"),
                boundary=res.get("boundary"),
                box_constrained=res.get("box_constrained"),
                restarts=res.get("restarts"),
            )
            print(fname, method, out[fname][method]["status"], flush=True)
    (args.out / "stage2_ecolab.json").write_text(json.dumps(out, indent=2))
    print("elapsed", round(time.time() - t0, 2))


if __name__ == "__main__":
    main()
