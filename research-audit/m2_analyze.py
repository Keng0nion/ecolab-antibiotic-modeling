"""Analyze R49 M2 pre-registered Tobit calibration blocks.

Stages:
  calibration : compute metrics + dataset-cluster bootstrap intervals for all
                calibration candidates and write calibration_metrics.* and
                calibration_mc_intervals.csv.
  select      : apply the frozen selection rule to the calibration metrics and
                write selection.json / selection.md / selection.sha256.
  validation  : compute metrics for baseline + selected candidate on the
                validation block, paired bootstrap differences, and the
                pre-registered success decision.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from m2_common import (  # noqa: E402
    BOOTSTRAP_B, BOOTSTRAP_SEED, CANDIDATES, M_LIST, NAMES, WILSON_Z,
    non_default_count,
)

PRIMARY_METHOD = "dataset_cluster_bootstrap_5000_seed_20261232"


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def wilson_ci(k: float, n: int, z: float = WILSON_Z) -> tuple[float, float]:
    if n <= 0:
        return (float("nan"), float("nan"))
    p = float(k) / float(n)
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(max(p * (1.0 - p) / n + z * z / (4.0 * n * n), 0.0)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def load_trials(block_dir: Path, candidate: str) -> pd.DataFrame:
    path = block_dir / candidate / "r07_tobit_lod_trials.csv.gz"
    if not path.exists():
        raise FileNotFoundError(path)
    df = pd.read_csv(path)
    df["valid"] = df["valid"].astype(bool)
    return df


def _rng(scope_id: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence([BOOTSTRAP_SEED, int(scope_id)]))


def _boot_means(values: np.ndarray, idx: np.ndarray) -> np.ndarray:
    return values[idx].mean(axis=1)


def _ci(means: np.ndarray) -> tuple[float, float]:
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def _scope_stats(cov, joint, boundary, covered, dropped, retained, scope_id: int,
                 include_boundary_rate: bool = True):
    """Bootstrap one scope; return dict of estimates and CIs."""
    n = len(cov)
    out = {}
    if n == 0:
        return out
    rng = _rng(scope_id)
    idx = rng.integers(0, n, size=(BOOTSTRAP_B, n))
    cov_b = _boot_means(cov, idx)
    joint_b = _boot_means(joint, idx)
    out["marginal"] = (float(cov.mean()), *_ci(cov_b))
    out["joint"] = (float(joint.mean()), *_ci(joint_b))
    if include_boundary_rate:
        b_b = _boot_means(boundary.astype(float), idx)
        out["boundary_rate"] = (float(boundary.mean()), *_ci(b_b))
    drop_b = _boot_means(dropped, idx)
    ret_b = _boot_means(retained, idx)
    out["mean_dropped_groups"] = (float(dropped.mean()), *_ci(drop_b))
    out["mean_retained_groups"] = (float(retained.mean()), *_ci(ret_b))
    for j, name in enumerate(NAMES):
        p_b = _boot_means(covered[:, j], idx)
        out[f"cov_{name}"] = (float(covered[:, j].mean()), *_ci(p_b))
    return out


def _all_row_stats(dropped, retained, scope_id: int):
    """Bootstrap mean dropped/retained groups over all rows (including invalid)."""
    n = len(dropped)
    if n == 0:
        return {}
    rng = _rng(scope_id)
    idx = rng.integers(0, n, size=(BOOTSTRAP_B, n))
    return dict(
        mean_dropped_groups=(float(dropped.mean()), *_ci(_boot_means(dropped, idx))),
        mean_retained_groups=(float(retained.mean()), *_ci(_boot_means(retained, idx))),
    )


def compute_candidate(df: pd.DataFrame, block: str, candidate: str, block_dir: Path):
    n_total = int(len(df))
    valid_df = df[df["valid"]].copy()
    n_valid = int(len(valid_df))
    valid_rate = float(n_valid / n_total) if n_total else float("nan")
    cov = valid_df["coverage_f"].to_numpy(float)
    joint = valid_df["joint_f"].to_numpy(float)
    boundary = (valid_df["boundary"].to_numpy(float) > 0.5)
    covered = valid_df[[f"covered_f_{n}" for n in NAMES]].to_numpy(float)
    dropped_all = df["dropped_groups"].to_numpy(float)
    retained_all = df["n_groups"].to_numpy(float)
    dropped_valid = valid_df["dropped_groups"].to_numpy(float)
    retained_valid = valid_df["n_groups"].to_numpy(float)

    nan3 = (float("nan"), float("nan"), float("nan"))
    overall = _scope_stats(cov, joint, boundary, covered, dropped_valid, retained_valid, 0)
    allstats = _all_row_stats(dropped_all, retained_all, 11)
    bmask = boundary
    imask = ~boundary
    bstats = _scope_stats(cov[bmask], joint[bmask], boundary[bmask], covered[bmask],
                          dropped_valid[bmask], retained_valid[bmask], 6,
                          include_boundary_rate=False)
    istats = _scope_stats(cov[imask], joint[imask], boundary[imask], covered[imask],
                          dropped_valid[imask], retained_valid[imask], 7,
                          include_boundary_rate=False)

    # Wilson auxiliary intervals (parameter-level for marginal, dataset-level for joint)
    k_marg = int(round(float(cov.sum()) * 4.0)) if n_valid else 0
    n_marg = 4 * n_valid
    w_marg = wilson_ci(k_marg, n_marg)
    k_joint = int(round(float(joint.sum()))) if n_valid else 0
    w_joint = wilson_ci(k_joint, n_valid)

    row = dict(
        block=block, candidate=candidate,
        n_total=n_total, n_valid=n_valid, valid_rate=valid_rate,
        marginal=overall.get("marginal", nan3)[0],
        marginal_ci_low=overall.get("marginal", nan3)[1],
        marginal_ci_high=overall.get("marginal", nan3)[2],
        marginal_wilson_low=w_marg[0], marginal_wilson_high=w_marg[1],
        joint=overall.get("joint", nan3)[0],
        joint_ci_low=overall.get("joint", nan3)[1], joint_ci_high=overall.get("joint", nan3)[2],
        joint_wilson_low=w_joint[0], joint_wilson_high=w_joint[1],
        boundary_rate=overall.get("boundary_rate", nan3)[0],
        boundary_rate_ci_low=overall.get("boundary_rate", nan3)[1],
        boundary_rate_ci_high=overall.get("boundary_rate", nan3)[2],
        boundary_n=int(bmask.sum()),
        boundary_marginal=bstats.get("marginal", nan3)[0],
        boundary_marginal_ci_low=bstats.get("marginal", nan3)[1],
        boundary_marginal_ci_high=bstats.get("marginal", nan3)[2],
        boundary_joint=bstats.get("joint", nan3)[0],
        boundary_joint_ci_low=bstats.get("joint", nan3)[1],
        boundary_joint_ci_high=bstats.get("joint", nan3)[2],
        interior_n=int(imask.sum()),
        interior_marginal=istats.get("marginal", nan3)[0],
        interior_marginal_ci_low=istats.get("marginal", nan3)[1],
        interior_marginal_ci_high=istats.get("marginal", nan3)[2],
        interior_joint=istats.get("joint", nan3)[0],
        interior_joint_ci_low=istats.get("joint", nan3)[1],
        interior_joint_ci_high=istats.get("joint", nan3)[2],
        mean_dropped_groups=allstats.get("mean_dropped_groups", nan3)[0],
        mean_dropped_groups_ci_low=allstats.get("mean_dropped_groups", nan3)[1],
        mean_dropped_groups_ci_high=allstats.get("mean_dropped_groups", nan3)[2],
        mean_retained_groups=allstats.get("mean_retained_groups", nan3)[0],
        mean_retained_groups_ci_low=allstats.get("mean_retained_groups", nan3)[1],
        mean_retained_groups_ci_high=allstats.get("mean_retained_groups", nan3)[2],
    )
    for name in NAMES:
        row[f"cov_{name}"] = overall.get(f"cov_{name}", nan3)[0]
        row[f"boundary_cov_{name}"] = bstats.get(f"cov_{name}", nan3)[0]

    # Long MC interval rows
    mc_rows = []
    def add_mc(metric, scope, triple, n_ds, n_units):
        mc_rows.append(dict(
            block=block, candidate=candidate, metric=metric, scope=scope,
            estimate=float(triple[0]), ci_low=float(triple[1]), ci_high=float(triple[2]),
            n_datasets=int(n_ds), n_units=int(n_units), method=PRIMARY_METHOD,
        ))
    def add_mc_if(metric, scope, stats, key, n_ds, n_units):
        if key in stats:
            add_mc(metric, scope, stats[key], n_ds, n_units)
    for metric in ("marginal", "joint", "boundary_rate"):
        add_mc_if(metric, "overall", overall, metric, n_valid,
                  n_valid * 4 if metric == "marginal" else n_valid)
    for metric in ("mean_dropped_groups", "mean_retained_groups"):
        add_mc_if(metric, "overall", allstats, metric, n_total, n_total)
    for name in NAMES:
        add_mc_if(f"cov_{name}", "overall", overall, f"cov_{name}", n_valid, n_valid)
    for metric in ("marginal", "joint"):
        add_mc_if(f"boundary_{metric}", "boundary", bstats, metric, int(bmask.sum()),
                  int(bmask.sum()) * 4 if metric == "marginal" else int(bmask.sum()))
        add_mc_if(f"interior_{metric}", "interior", istats, metric, int(imask.sum()),
                  int(imask.sum()) * 4 if metric == "marginal" else int(imask.sum()))
    for name in NAMES:
        add_mc_if(f"boundary_cov_{name}", "boundary", bstats, f"cov_{name}",
                  int(bmask.sum()), int(bmask.sum()))
    # Wilson auxiliary rows
    if "marginal" in overall:
        mc_rows.append(dict(
            block=block, candidate=candidate, metric="marginal", scope="overall",
            estimate=float(overall["marginal"][0]), ci_low=float(w_marg[0]), ci_high=float(w_marg[1]),
            n_datasets=n_valid, n_units=n_marg, method="wilson_95_parameter_level_ignores_clustering",
        ))
    if "joint" in overall:
        mc_rows.append(dict(
            block=block, candidate=candidate, metric="joint", scope="overall",
            estimate=float(overall["joint"][0]), ci_low=float(w_joint[0]), ci_high=float(w_joint[1]),
            n_datasets=n_valid, n_units=n_valid, method="wilson_95_dataset_level",
        ))

    # Per-m rows
    by_m_rows = []
    for mi, m in enumerate(M_LIST):
        sub = valid_df[valid_df["m"] == m]
        n_m_total = int((df["m"] == m).sum())
        n_m_valid = int(len(sub))
        if n_m_valid == 0:
            continue
        c_m = sub["coverage_f"].to_numpy(float)
        j_m = sub["joint_f"].to_numpy(float)
        b_m = (sub["boundary"].to_numpy(float) > 0.5)
        cov_m = sub[[f"covered_f_{n}" for n in NAMES]].to_numpy(float)
        d_m = sub["dropped_groups"].to_numpy(float)
        r_m = sub["n_groups"].to_numpy(float)
        st = _scope_stats(c_m, j_m, b_m, cov_m, d_m, r_m, 1 + mi)
        all_m = _all_row_stats(
            df[df["m"] == m]["dropped_groups"].to_numpy(float),
            df[df["m"] == m]["n_groups"].to_numpy(float), 30 + mi)
        bsub = b_m
        bst = _scope_stats(c_m[bsub], j_m[bsub], b_m[bsub], cov_m[bsub],
                           d_m[bsub], r_m[bsub], 20 + mi, include_boundary_rate=False)
        by_m_rows.append(dict(
            block=block, candidate=candidate, m=int(m),
            n_total=n_m_total, n_valid=n_m_valid,
            valid_rate=float(n_m_valid / n_m_total) if n_m_total else float("nan"),
            marginal=st["marginal"][0], marginal_ci_low=st["marginal"][1],
            marginal_ci_high=st["marginal"][2],
            joint=st["joint"][0], joint_ci_low=st["joint"][1], joint_ci_high=st["joint"][2],
            boundary_rate=st["boundary_rate"][0],
            boundary_n=int(bsub.sum()),
            boundary_marginal=bst.get("marginal", nan3)[0],
            boundary_marginal_ci_low=bst.get("marginal", nan3)[1],
            boundary_marginal_ci_high=bst.get("marginal", nan3)[2],
            boundary_joint=bst.get("joint", nan3)[0],
            boundary_joint_ci_low=bst.get("joint", nan3)[1],
            boundary_joint_ci_high=bst.get("joint", nan3)[2],
            mean_dropped_groups=all_m.get("mean_dropped_groups", nan3)[0],
            mean_retained_groups=all_m.get("mean_retained_groups", nan3)[0],
        ))
        for metric in ("marginal", "joint", "boundary_rate"):
            add_mc_if(metric, f"m={m}", st, metric, n_m_valid,
                      n_m_valid * 4 if metric == "marginal" else n_m_valid)
        for metric in ("mean_dropped_groups", "mean_retained_groups"):
            add_mc_if(metric, f"m={m}", all_m, metric, n_m_total, n_m_total)
        for metric in ("marginal", "joint"):
            add_mc_if(f"boundary_{metric}", f"m={m}|boundary", bst, metric, int(bsub.sum()),
                      int(bsub.sum()) * 4 if metric == "marginal" else int(bsub.sum()))

    # Cross-check against the production summary CSV
    summary_path = block_dir / candidate / "r07_tobit_lod_summary.csv"
    summary = pd.read_csv(summary_path)
    summary = summary[summary["n_valid"] > 0]
    if len(summary) and summary["n_valid"].sum() > 0:
        w_cov = float((summary["coverage_f"] * summary["n_valid"]).sum() / summary["n_valid"].sum())
        w_joint = float((summary["joint_f"] * summary["n_valid"]).sum() / summary["n_valid"].sum())
        check = max(abs(w_cov - row["marginal"]), abs(w_joint - row["joint"]))
    else:
        check = float("nan")
    row["summary_check_max_abs_diff"] = check
    return row, by_m_rows, mc_rows


def compute_block(out_dir: Path, block: str, candidates: list[str]):
    block_dir = out_dir / block
    overall_rows, by_m_rows, mc_rows = [], [], []
    for name in candidates:
        df = load_trials(block_dir, name)
        row, bm, mc = compute_candidate(df, block, name, block_dir)
        overall_rows.append(row)
        by_m_rows.extend(bm)
        mc_rows.extend(mc)
    overall_df = pd.DataFrame(overall_rows)
    by_m_df = pd.DataFrame(by_m_rows)
    mc_df = pd.DataFrame(mc_rows)
    overall_df.to_csv(out_dir / f"{block}_metrics.csv", index=False)
    by_m_df.to_csv(out_dir / f"{block}_by_m.csv", index=False)
    mc_df.to_csv(out_dir / f"{block}_mc_intervals.csv", index=False)
    payload = dict(
        block=block, generated_utc=now_utc(),
        bootstrap=dict(B=BOOTSTRAP_B, seed=BOOTSTRAP_SEED,
                       method="dataset_cluster_bootstrap_percentile_95",
                       rng="numpy.random.SeedSequence([20261232, scope_id])"),
        candidates=candidates,
        overall=overall_rows,
        by_m=by_m_rows,
        summary_check_max_abs_diff=float(overall_df["summary_check_max_abs_diff"].max()),
    )
    (out_dir / f"{block}_metrics.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"[{now_utc()}] wrote {block} metrics for {len(candidates)} candidates; "
          f"summary check max abs diff = {payload['summary_check_max_abs_diff']:.3e}", flush=True)
    return overall_df, by_m_df, mc_df


def run_select(out_dir: Path):
    cal = pd.read_csv(out_dir / "calibration_metrics.csv")
    cal_records = json.loads(cal.to_json(orient="records"))
    baseline = next(r for r in cal_records if r["candidate"] == "baseline")
    candidates_records = [r for r in cal_records if r["candidate"] != "baseline"]
    candidates = cal[cal["candidate"] != "baseline"].copy()
    eligibility = {}
    eligible_rows = []
    for _, r in candidates.iterrows():
        valid_ok = bool(r["valid_rate"] >= 0.99)
        joint_ok = bool(r["joint"] >= baseline["joint"] - 1e-12)
        elig = valid_ok and joint_ok
        eligibility[r["candidate"]] = dict(valid_rate_ok=valid_ok, joint_ok=joint_ok, eligible=elig)
        if elig:
            eligible_rows.append(r)
    if eligible_rows:
        elig_df = pd.DataFrame(eligible_rows)
        max_marg = float(elig_df["marginal"].max())
        top = elig_df[elig_df["marginal"] >= max_marg - 0.005].copy()
        top["non_default_count"] = [non_default_count(CANDIDATES[n]) for n in top["candidate"]]
        top = top.sort_values(
            by=["joint", "mean_dropped_groups", "non_default_count", "candidate"],
            ascending=[False, True, True, True],
        )
        selected = str(top.iloc[0]["candidate"])
        reason = (f"eligible candidates={len(eligible_rows)}; max marginal={max_marg:.4f}; "
                  f"top within 0.005={list(top['candidate'])}; tie-break order joint desc, "
                  f"mean_dropped_groups asc, non_default_count asc, name asc")
        if float(top.iloc[0]["marginal"]) <= float(baseline["marginal"]):
            selected = "baseline"
            reason += "; highest eligible candidate does not exceed baseline marginal -> baseline"
    else:
        selected = "baseline"
        reason = "no candidate met eligibility (valid_rate >= 0.99 and joint >= baseline joint)"
    prereg_sha = sha256_file(out_dir / "preregistration.md")
    cal_sha = sha256_file(out_dir / "calibration_metrics.csv")
    selection = dict(
        block="calibration",
        generated_utc=now_utc(),
        preregistration_sha256=prereg_sha,
        calibration_metrics_sha256=cal_sha,
        baseline=baseline,
        candidates=candidates_records,
        eligibility=eligibility,
        selected=selected,
        selected_spec=CANDIDATES[selected],
        selection_reason=reason,
        rule=("eligible: valid_rate >= 0.99 and joint >= baseline joint; select highest "
              "calibration marginal; if top two within 0.005, tie-break by joint desc, "
              "mean_dropped_groups asc, non_default_count asc, name asc; if no eligible "
              "candidate or highest eligible <= baseline marginal, select baseline"),
    )
    (out_dir / "selection.json").write_text(
        json.dumps(selection, indent=2, ensure_ascii=False) + "\n")
    lines = [
        "# R49 M2 校准块选择结果（冻结）",
        "",
        f"- 生成时间（UTC）：{selection['generated_utc']}",
        f"- 预注册文档 SHA-256：`{prereg_sha}`",
        f"- 校准指标 SHA-256：`{cal_sha}`",
        f"- 选定方法：**`{selected}`**",
        f"- 选择理由：{reason}",
        "",
        "## 校准块 500–519 指标（800 数据集）",
        "",
        "| 候选 | 边缘覆盖 | 联合覆盖 | 有效率 | 边界条件边缘 | 边界条件联合 | 平均丢弃组 | 资格 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for _, r in cal.iterrows():
        name = r["candidate"]
        if name == "baseline":
            elig_txt = "对照"
        else:
            e = eligibility[name]
            elig_txt = "是" if e["eligible"] else ("否（有效率）" if not e["valid_rate_ok"] else "否（联合覆盖）")
        lines.append(
            f"| `{name}` | {r['marginal']:.4f} | {r['joint']:.4f} | {r['valid_rate']:.4f} | "
            f"{r['boundary_marginal']:.4f} | {r['boundary_joint']:.4f} | "
            f"{r['mean_dropped_groups']:.2f} | {elig_txt} |")
    lines += [
        "",
        "## 预注册规则",
        "",
        selection["rule"],
        "",
        "选择结果在运行验证块之前冻结；验证块只运行 `baseline` 与选定方法。",
        "",
    ]
    (out_dir / "selection.md").write_text("\n".join(lines))
    sel_json_sha = sha256_file(out_dir / "selection.json")
    sel_md_sha = sha256_file(out_dir / "selection.md")
    (out_dir / "selection.sha256").write_text(
        f"{sel_json_sha}  selection.json\n{sel_md_sha}  selection.md\n")
    print(f"[{now_utc()}] selected={selected}; reason={reason}", flush=True)
    return selection


def _paired_bootstrap(base_df: pd.DataFrame, cand_df: pd.DataFrame, scope_id: int):
    keys = ["scenario", "m", "replicate"]
    b = base_df[base_df["valid"]][keys + ["coverage_f", "joint_f", "boundary"]].copy()
    c = cand_df[cand_df["valid"]][keys + ["coverage_f", "joint_f", "boundary"]].copy()
    m = b.merge(c, on=keys, suffixes=("_base", "_cand"))
    if len(m) == 0:
        return dict(n=0, diff_cov=float("nan"), cov_ci=(float("nan"), float("nan")),
                    diff_joint=float("nan"), joint_ci=(float("nan"), float("nan")),
                    base_cov=float("nan"), cand_cov=float("nan"),
                    base_joint=float("nan"), cand_joint=float("nan"))
    d_cov = (m["coverage_f_cand"] - m["coverage_f_base"]).to_numpy(float)
    d_joint = (m["joint_f_cand"] - m["joint_f_base"]).to_numpy(float)
    rng = _rng(scope_id)
    idx = rng.integers(0, len(m), size=(BOOTSTRAP_B, len(m)))
    cov_b = _boot_means(d_cov, idx)
    joint_b = _boot_means(d_joint, idx)
    return dict(
        n=int(len(m)),
        diff_cov=float(d_cov.mean()), cov_ci=_ci(cov_b),
        diff_joint=float(d_joint.mean()), joint_ci=_ci(joint_b),
        base_cov=float(m["coverage_f_base"].mean()), cand_cov=float(m["coverage_f_cand"].mean()),
        base_joint=float(m["joint_f_base"].mean()), cand_joint=float(m["joint_f_cand"].mean()),
    )


def run_validation(out_dir: Path):
    selection = json.loads((out_dir / "selection.json").read_text())
    selected = selection["selected"]
    val = pd.read_csv(out_dir / "validation_metrics.csv")
    val_records = json.loads(val.to_json(orient="records"))
    base_row = next(r for r in val_records if r["candidate"] == "baseline")
    sel_row = next(r for r in val_records if r["candidate"] == selected)
    base_df = load_trials(out_dir / "validation", "baseline")
    cand_df = load_trials(out_dir / "validation", selected)
    paired_all = _paired_bootstrap(base_df, cand_df, 8)
    # boundary / interior paired subsets
    b_valid = base_df[base_df["valid"]].copy()
    c_valid = cand_df[cand_df["valid"]].copy()
    keys = ["scenario", "m", "replicate"]
    merged = b_valid[keys + ["coverage_f", "joint_f", "boundary"]].merge(
        c_valid[keys + ["coverage_f", "joint_f", "boundary"]], on=keys,
        suffixes=("_base", "_cand"))
    def subset_paired(mask, scope_id):
        sub = merged[mask]
        if len(sub) == 0:
            return dict(n=0, diff_cov=float("nan"), cov_ci=(float("nan"), float("nan")),
                        diff_joint=float("nan"), joint_ci=(float("nan"), float("nan")),
                        base_cov=float("nan"), cand_cov=float("nan"),
                        base_joint=float("nan"), cand_joint=float("nan"))
        d_cov = (sub["coverage_f_cand"] - sub["coverage_f_base"]).to_numpy(float)
        d_joint = (sub["joint_f_cand"] - sub["joint_f_base"]).to_numpy(float)
        rng = _rng(scope_id)
        idx = rng.integers(0, len(sub), size=(BOOTSTRAP_B, len(sub)))
        return dict(
            n=int(len(sub)), diff_cov=float(d_cov.mean()), cov_ci=_ci(_boot_means(d_cov, idx)),
            diff_joint=float(d_joint.mean()), joint_ci=_ci(_boot_means(d_joint, idx)),
            base_cov=float(sub["coverage_f_base"].mean()), cand_cov=float(sub["coverage_f_cand"].mean()),
            base_joint=float(sub["joint_f_base"].mean()), cand_joint=float(sub["joint_f_cand"].mean()),
        )
    paired_boundary = subset_paired(
        (merged["boundary_base"] > 0.5) & (merged["boundary_cand"] > 0.5), 9)
    paired_interior = subset_paired(
        (merged["boundary_base"] <= 0.5) & (merged["boundary_cand"] <= 0.5), 10)

    paired_rows = []
    for label, p in (("overall", paired_all), ("boundary_both", paired_boundary),
                     ("interior_both", paired_interior)):
        paired_rows.append(dict(
            subset=label, n_pairs=p["n"], baseline_marginal=p["base_cov"],
            candidate_marginal=p["cand_cov"], diff_marginal=p["diff_cov"],
            diff_marginal_ci_low=p["cov_ci"][0], diff_marginal_ci_high=p["cov_ci"][1],
            baseline_joint=p["base_joint"], candidate_joint=p["cand_joint"],
            diff_joint=p["diff_joint"], diff_joint_ci_low=p["joint_ci"][0],
            diff_joint_ci_high=p["joint_ci"][1], method=PRIMARY_METHOD,
        ))
    pd.DataFrame(paired_rows).to_csv(out_dir / "validation_paired.csv", index=False)

    crit1 = bool(sel_row["marginal"] >= 0.95)
    crit2 = bool(paired_all["cov_ci"][0] > 0.0)
    crit3 = bool(sel_row["joint"] >= base_row["joint"] - 1e-12)
    crit4 = bool(sel_row["valid_rate"] >= 0.99)
    success = bool(crit1 and crit2 and crit3 and crit4)
    cal = pd.read_csv(out_dir / "calibration_metrics.csv")
    cal_records = json.loads(cal.to_json(orient="records"))
    cal_base = next(r for r in cal_records if r["candidate"] == "baseline")
    cal_sel = next(r for r in cal_records if r["candidate"] == selected)
    decision = dict(
        block="validation",
        generated_utc=now_utc(),
        selected=selected,
        baseline=base_row,
        selected_metrics=sel_row,
        paired=paired_rows,
        criteria=dict(
            marginal_ge_0_95=crit1,
            paired_delta_marginal_ci_low_gt_0=crit2,
            joint_ge_baseline=crit3,
            valid_rate_ge_0_99=crit4,
        ),
        success=success,
        conclusion=("validated improvement" if success else
                    "negative result: pre-registered candidate did not demonstrate validated improvement to nominal 0.95 coverage"),
        calibration_to_validation=dict(
            selected_calibration_marginal=float(cal_sel["marginal"]),
            selected_validation_marginal=float(sel_row["marginal"]),
            selected_shrinkage=float(sel_row["marginal"] - cal_sel["marginal"]),
            baseline_calibration_marginal=float(cal_base["marginal"]),
            baseline_validation_marginal=float(base_row["marginal"]),
            baseline_shrinkage=float(base_row["marginal"] - cal_base["marginal"]),
        ),
    )
    (out_dir / "validation_decision.json").write_text(
        json.dumps(decision, indent=2, ensure_ascii=False) + "\n")
    print(f"[{now_utc()}] validation selected={selected} success={success} "
          f"criteria={decision['criteria']}", flush=True)
    return decision


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", choices=("calibration", "select", "validation"), required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--candidates", type=str, default=None)
    a = ap.parse_args()
    out_dir = a.out_dir.resolve()
    if a.stage == "calibration":
        if a.candidates:
            names = [x.strip() for x in a.candidates.split(",") if x.strip()]
        else:
            names = list(CANDIDATES.keys())
        compute_block(out_dir, "calibration", names)
    elif a.stage == "select":
        run_select(out_dir)
    elif a.stage == "validation":
        if a.candidates:
            names = [x.strip() for x in a.candidates.split(",") if x.strip()]
        else:
            selection = json.loads((out_dir / "selection.json").read_text())
            sel = selection["selected"]
            names = ["baseline"] if sel == "baseline" else ["baseline", sel]
        compute_block(out_dir, "validation", names)
        run_validation(out_dir)


if __name__ == "__main__":
    main()
