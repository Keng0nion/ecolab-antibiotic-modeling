"""B2: first-stage window-threshold sensitivity on the real BW25113 OD600 panel.

Rebuilds the stage-one screening that produced review-final/real-data/stage1_real_curves.csv.
The original screening script was not part of the handover package; the procedure below is a
reconstruction that reproduces 180 of the 186 delivered curves exactly on (n, t0, t1, slope).

Screening rule
--------------
For every curve, enumerate all contiguous windows and keep those that
  * contain at least 5 points,
  * span at least 1 h,
  * are not constant (a constant window carries no slope information),
  * reach R^2 >= threshold for log10(OD600) regressed on time.
Among the qualifying windows take the one with the most points; ties go to the earliest window.
A curve with no qualifying window is dropped.

Usage
-----
    python -m validation.research_replication.real_stage1_sensitivity
    python -m validation.research_replication.real_stage1_sensitivity --thresholds 0.99 0.995 0.999

Outputs (review-final/sensitivity/):
    b2_stage1_thresholds.csv       one row per threshold
    b2_stage1_curves_<thr>.csv     per-curve window and stage-one statistics
    b2_stage1_summary.json         everything, including the agreement check against the handover
"""
import argparse
import collections
import csv
import json
import pathlib

import numpy as np

P = pathlib.Path(__file__).resolve().parent
REPO = P.parents[1]
OBSERVATIONS = REPO / "data" / "derived" / "figshare-bw25113-expanded-validation" / "observations.csv"
HANDOVER_CURVES = REPO / "review-final" / "real-data" / "stage1_real_curves.csv"
OUT = REPO / "review-final" / "sensitivity"

MIN_POINTS = 5
MIN_SPAN_HOURS = 1.0


def load_curves(path):
    curves = collections.defaultdict(list)
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh):
            curves[row["curveLabel"]].append(
                (float(row["timeHours"]), float(row["value"]), row["conditionId"], row["role"])
            )
    return {k: sorted(v) for k, v in curves.items()}


def window_stats(t, y):
    """Ordinary least squares of log10(y) on t, plus the slope-variance used downstream."""
    ly = np.log10(y)
    tc = t - t.mean()
    sxx = float(tc @ tc)
    slope = float(tc @ ly / sxx)
    intercept = float(ly.mean() - slope * t.mean())
    residual = ly - (intercept + slope * t)
    sse = float(residual @ residual)
    sst = float(((ly - ly.mean()) ** 2).sum())
    r2 = 1.0 - sse / sst if sst > 0 else 1.0
    df = len(t) - 2
    variance = sse / df / sxx if df > 0 and sxx > 0 else float("inf")
    return dict(slope=slope, r2=r2, sse=sse, df=df, variance=variance)


def select_window(t, y, threshold):
    n = len(t)
    best = None
    for i in range(n):
        for j in range(i + MIN_POINTS - 1, n):
            if t[j] - t[i] < MIN_SPAN_HOURS - 1e-12:
                continue
            if y[i:j + 1].max() <= y[i:j + 1].min():
                continue
            stats = window_stats(t[i:j + 1], y[i:j + 1])
            if stats["r2"] < threshold:
                continue
            size = j - i + 1
            if best is None or size > best[0]:
                best = (size, i, j, stats)
    if best is None:
        return None
    size, i, j, stats = best
    return dict(n=size, t0=float(t[i]), t1=float(t[j]), **stats)


def screen(curves, threshold):
    rows = []
    dropped = []
    for label, points in curves.items():
        t = np.array([p[0] for p in points])
        y = np.array([p[1] for p in points])
        if (y <= 0).any() or len(t) < MIN_POINTS:
            dropped.append((label, "nonpositive_or_too_short"))
            continue
        win = select_window(t, y, threshold)
        if win is None:
            dropped.append((label, "no_window_meets_threshold"))
            continue
        rows.append(dict(curve=label, condition=points[0][2], role=points[0][3], **win))
    return rows, dropped


def shrinkage(v, df):
    """Adaptive shrinkage exactly as validation/models/two_stage_regoes.py:weights does it."""
    v = np.asarray(v, dtype=float)
    df = np.asarray(df, dtype=float)
    n = len(v)
    d = float(np.sum((v - v.mean()) ** 2))
    noise = float(np.sum(2 * v * v / (df + 2)))
    lam = float(np.clip((1 - 1 / n) * noise / d, 0, 1)) if d > 0 else 1.0
    return lam, noise, d


def summarise(rows, threshold):
    v = np.array([r["variance"] for r in rows])
    df = np.array([r["df"] for r in rows])
    slopes = np.array([r["slope"] for r in rows])
    lam, noise, d = shrinkage(v, df)
    weights = 1 / np.sqrt((1 - lam) * v + lam * v.mean())
    return dict(
        threshold=threshold,
        curves_used=len(rows),
        points_median=float(np.median([r["n"] for r in rows])),
        points_min=int(min(r["n"] for r in rows)),
        points_max=int(max(r["n"] for r in rows)),
        shrinkage_adaptive=lam,
        noise_term=noise,
        spread_term=d,
        slope_mean=float(slopes.mean()),
        slope_sd=float(slopes.std(ddof=1)),
        variance_median=float(np.median(v)),
        variance_min=float(v.min()),
        variance_max=float(v.max()),
        weight_min=float(weights.min()),
        weight_max=float(weights.max()),
        r2_min=float(min(r["r2"] for r in rows)),
    )


def compare_with_handover(rows):
    if not HANDOVER_CURVES.exists():
        return None
    handover = {r["curve"]: r for r in csv.DictReader(HANDOVER_CURVES.open())}
    mine = {r["curve"]: r for r in rows}
    exact, mismatched, missing = 0, [], []
    for label, ref in handover.items():
        cur = mine.get(label)
        if cur is None:
            missing.append(label)
            continue
        same = (cur["n"] == int(ref["n"])
                and abs(cur["t0"] - float(ref["t0"])) < 1e-9
                and abs(cur["t1"] - float(ref["t1"])) < 1e-9
                and abs(cur["slope"] - float(ref["slope"])) < 1e-12)
        if same:
            exact += 1
        else:
            mismatched.append(dict(
                curve=label,
                mine=dict(n=cur["n"], t0=cur["t0"], t1=cur["t1"], slope=cur["slope"]),
                handover=dict(n=int(ref["n"]), t0=float(ref["t0"]), t1=float(ref["t1"]),
                              slope=float(ref["slope"]), variance=float(ref["variance"])),
            ))
    return dict(handover_curves=len(handover), exact=exact,
                mismatched=mismatched, missing_in_rebuild=missing)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--thresholds", nargs="+", type=float, default=[0.99, 0.995, 0.999])
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    curves = load_curves(OBSERVATIONS)
    results = {}
    agreement = None
    for threshold in args.thresholds:
        rows, dropped = screen(curves, threshold)
        summary = summarise(rows, threshold)
        summary["curves_total"] = len(curves)
        summary["curves_dropped"] = len(dropped)
        results[f"{threshold:g}"] = dict(summary=summary, dropped=dropped)

        tag = f"{threshold:g}".replace(".", "")
        with (OUT / f"b2_stage1_curves_{tag}.csv").open("w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["curve", "condition", "role", "n", "t0", "t1", "r2", "slope",
                             "variance", "sse", "df"])
            for r in rows:
                writer.writerow([r["curve"], r["condition"], r["role"], r["n"], r["t0"], r["t1"],
                                 repr(r["r2"]), repr(r["slope"]), repr(r["variance"]),
                                 repr(r["sse"]), r["df"]])
        if abs(threshold - 0.995) < 1e-12:
            agreement = compare_with_handover(rows)

    with (OUT / "b2_stage1_thresholds.csv").open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["threshold", "curves_used", "curves_dropped", "points_median",
                         "points_min", "points_max", "shrinkage_adaptive", "slope_mean", "slope_sd",
                         "variance_median", "variance_min", "variance_max",
                         "weight_min", "weight_max"])
        for key in results:
            s = results[key]["summary"]
            writer.writerow([s["threshold"], s["curves_used"], s["curves_dropped"],
                             s["points_median"], s["points_min"], s["points_max"],
                             repr(s["shrinkage_adaptive"]), repr(s["slope_mean"]),
                             repr(s["slope_sd"]), repr(s["variance_median"]),
                             repr(s["variance_min"]), repr(s["variance_max"]),
                             repr(s["weight_min"]), repr(s["weight_max"])])

    payload = dict(
        source="data/derived/figshare-bw25113-expanded-validation/observations.csv",
        response="log10 OD600 (raw unblanked), not CFU",
        rule=dict(min_points=MIN_POINTS, min_span_hours=MIN_SPAN_HOURS,
                  selection="max points, ties to the earliest window",
                  constant_window="excluded (no slope information)",
                  r2="1 - SSE/SST of log10(OD) on time within the window"),
        results=results,
        agreement_at_threshold_0_995=agreement,
    )
    (OUT / "b2_stage1_summary.json").write_text(json.dumps(payload, indent=2, allow_nan=False))

    for key in results:
        s = results[key]["summary"]
        print(f"R2>={s['threshold']:<6g} curves={s['curves_used']:3d} dropped={s['curves_dropped']:2d} "
              f"pts_med={s['points_median']:4.1f} lambda={s['shrinkage_adaptive']:.6f} "
              f"slope={s['slope_mean']:.6f}+-{s['slope_sd']:.6f} "
              f"var_med={s['variance_median']:.3e}")
    if agreement:
        print(f"agreement at 0.995: {agreement['exact']}/{agreement['handover_curves']} exact, "
              f"{len(agreement['mismatched'])} mismatched")


if __name__ == "__main__":
    main()
