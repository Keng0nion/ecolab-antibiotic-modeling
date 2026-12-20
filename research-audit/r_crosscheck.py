"""External cross-check: EcoLab two-stage engine vs R nls()/profile.nls().
Runs work/check_r_nls.R on two fixtures and compares point estimates and OLS profile CIs."""
import csv, json, subprocess, sys
from pathlib import Path
import numpy as np

WS = Path(__file__).resolve().parents[1]
ECOLAB = WS / "upgrade/ecolab"
sys.path.insert(0, str(ECOLAB))
from validation.models.two_stage_regoes import analyze, NAMES

CASES = [("r02_synthetic.csv", "r02"), ("r03_synthetic_wide.csv", "wide")]
out = {}
for csv_name, tag in CASES:
    csv_path = ECOLAB / "validation/datasets" / csv_name
    r_csv = Path(f"/tmp/r_nls_{tag}.csv")
    log = subprocess.run(["Rscript", str(WS / "work/check_r_nls.R"), str(csv_path), str(r_csv)],
                         capture_output=True, text=True, check=True)
    rows = list(csv.DictReader(csv_path.open()))
    r_ols, r_wls = analyze(rows, "OLS"), analyze(rows, "WLS")
    ref = {}
    for line in r_csv.read_text().splitlines()[1:]:
        k, p, v = line.split(","); ref[(k, p)] = float(v)
    res = {"r_log_tail": log.stdout.strip().splitlines()[-6:]}
    for meth, r, kind in (("OLS", r_ols, "ols"), ("WLS", r_wls, "wls")):
        rv = np.array([ref[(kind, "la")], -ref[(kind, "lb")], ref[(kind, "lk")], ref[(kind, "lm")]])
        ov = np.array([r["parameters"][k] for k in NAMES])
        res[meth] = {"r": rv.tolist(), "ecolab": ov.tolist(),
                     "max_rel_diff": float(np.max(np.abs(rv - ov) / np.abs(rv)))}
    ci = []
    for j, k in enumerate(NAMES):
        lo_r = ref[("ci_lo", ["la", "lb", "lk", "lm"][j])]; hi_r = ref[("ci_hi", ["la", "lb", "lk", "lm"][j])]
        if k == "psiMin": lo_r, hi_r = -hi_r, -lo_r
        iv = r_ols["profile_intervals"][k]
        ci.append({"param": k, "r": [lo_r, hi_r], "ecolab": [iv["low"], iv["high"]],
                   "max_rel_diff": float(max(abs(lo_r - iv["low"]) / abs(lo_r), abs(hi_r - iv["high"]) / abs(hi_r)))})
    res["ci_ols"] = ci
    out[csv_name] = res
    print(csv_name, "OLS max rel", f"{res['OLS']['max_rel_diff']:.2e}", "WLS", f"{res['WLS']['max_rel_diff']:.2e}",
          "CI max rel", f"{max(c['max_rel_diff'] for c in ci):.2e}")
(WS / "work/r_crosscheck.json").write_text(json.dumps(out, indent=1))
