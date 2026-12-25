#!/usr/bin/env node
/**
 * Claims ledger checker (V0).
 *
 * Every number this project quotes in more than one place has a row in
 * data/derived/claims-ledger.json. This script makes the row mean something:
 * a claim marked `verified` must be reproducible from a committed artifact by a
 * derivation that lives here, and the derivation runs in CI.
 *
 * The ledger exists because 0.002475 was quoted for three months under a
 * definition that was never true. Nothing in the repository could have caught
 * that: the number reproduced perfectly, the label did not. So the check is not
 * "does the number appear" but "does the number still equal what its stated
 * derivation produces".
 *
 * `unreproduced` claims are checked in the opposite direction: the derivation
 * must still fail to produce the documented value, otherwise the status is stale.
 *
 * Usage:
 *   node scripts/benchmarks/claims-ledger.js --check
 *   node scripts/benchmarks/claims-ledger.js --write   (regenerate docs/claims-ledger.md)
 */

import { realpathSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const LEDGER = path.join(root, "data/derived/claims-ledger.json");
const DOC = path.join(root, "docs/claims-ledger.md");

const readJson = async (relative) =>
  JSON.parse(await readFile(path.join(root, relative), "utf8"));

function stdDdof1(values) {
  const mean = values.reduce((a, b) => a + b, 0) / values.length;
  const variance =
    values.reduce((a, v) => a + (v - mean) ** 2, 0) / (values.length - 1);
  return Math.sqrt(variance);
}

function correlation(xs, ys) {
  const n = xs.length;
  const mx = xs.reduce((a, b) => a + b, 0) / n;
  const my = ys.reduce((a, b) => a + b, 0) / n;
  let sxy = 0;
  let sxx = 0;
  let syy = 0;
  for (let index = 0; index < n; index += 1) {
    sxy += (xs[index] - mx) * (ys[index] - my);
    sxx += (xs[index] - mx) ** 2;
    syy += (ys[index] - my) ** 2;
  }
  return sxy / Math.sqrt(sxx * syy);
}

const REL = 1e-6;
const close = (a, b, tolerance = REL) =>
  Math.abs(a - b) <= tolerance * Math.max(1, Math.abs(a), Math.abs(b));

/**
 * Each check returns { value, tolerance?, expectMismatch? }.
 * `expectMismatch` marks a claim whose status is `unreproduced`: the derivation
 * must NOT reproduce it, and the check passes when it does not.
 */
const CHECKS = {
  "between-round-sd": async () => {
    const batch = await readJson("validation/results/batch.json");
    const estimates = Object.values(batch.rounds).map((r) => r.randomEffects.estimate);
    return { value: stdDdof1(estimates) };
  },
  "between-round-share": async () => {
    const batch = await readJson("validation/results/batch.json");
    const vc = batch.varianceComponents;
    const total = Object.values(vc).reduce((a, e) => a + e.variance, 0);
    return { value: vc.betweenRound.variance / total };
  },
  "between-curve-sd": async () => {
    const batch = await readJson("validation/results/batch.json");
    const rounds = Object.values(batch.rounds);
    const numerator = rounds.reduce(
      (a, r) => a + r.curveCount * r.psi.standardDeviation ** 2,
      0,
    );
    const denominator = rounds.reduce((a, r) => a + r.curveCount, 0);
    return { value: Math.sqrt(numerator / denominator) };
  },
  "between-curve-share": async () => {
    const batch = await readJson("validation/results/batch.json");
    const vc = batch.varianceComponents;
    const total = Object.values(vc).reduce((a, e) => a + e.variance, 0);
    return { value: vc.betweenCurveWithinRound.variance / total };
  },
  "within-curve-se": async () => {
    const batch = await readJson("validation/results/batch.json");
    const rounds = Object.values(batch.rounds);
    const numerator = rounds.reduce(
      (a, r) => a + r.curveCount * r.randomEffects.standardError,
      0,
    );
    const denominator = rounds.reduce((a, r) => a + r.curveCount, 0);
    return { value: numerator / denominator };
  },
  "psi-n0-correlation": async () => {
    const audit = await readJson("data/derived/accuracy-sigma-audit.json");
    const values = [];
    for (const dataset of Object.values(audit.datasets)) {
      values.push(
        correlation(
          dataset.perCurve.map((c) => c.psiMax),
          dataset.perCurve.map((c) => c.log10InitialFraction),
        ),
      );
    }
    return {
      value: values,
      expectMismatch: true,
      note: `recomputed ${values.map((v) => v.toFixed(4)).join(" / ")} on the three local datasets`,
    };
  },
  "cond00007-round-psi": async () => {
    const batch = await readJson("validation/results/batch.json");
    return {
      value: Object.values(batch.rounds).map((r) => r.psi.mean),
      tolerance: 1e-5,
      round: 5,
    };
  },
  "b2a-original-sigma0.3": async () => {
    const info = await readJson("data/derived/accuracy-n0-information.json");
    return { value: info.primary.scenarios["0.3"].reductionFraction, tolerance: 1e-2 };
  },
  "b2a-requested-46.8": async () => {
    const v2 = await readJson("data/derived/accuracy-n0-information-v2.json");
    return { value: v2.reconciliation.requested.scenarios["0.3"].reductionFraction, tolerance: 1e-3 };
  },
  "b2a-504-sigma0.3": async () => {
    const v2 = await readJson("data/derived/accuracy-n0-information-v2.json");
    return { value: v2.arms.mismatch["504"].scenarios["0.3"].reductionFraction, tolerance: 1e-2 };
  },
  "external-band-coverage": async () => {
    const external = await readJson("data/derived/external-model-test.json");
    const band = external.sameLaboratoryNewConditions.bandCoverage;
    return { value: band.covered / band.curves, note: `${band.covered}/${band.curves}` };
  },
  "read-noise-upper": async () => {
    const audit = await readJson("data/derived/accuracy-sigma-audit.json");
    return {
      value: {
        lower: audit.summary.readNoiseLowerBound,
        upper: audit.summary.readNoiseUpperBound,
      },
    };
  },
  "misfit-residual": async () => {
    const audit = await readJson("data/derived/accuracy-sigma-audit.json");
    return {
      value: {
        quartileLow: audit.summary.mismatchResidualQuartiles[0],
        median: audit.summary.mismatchResidualMedian,
        pooledHigh:
          audit.datasets["figshare-cond00007-cross-round-v1"].mismatchResidual.pooledRmse,
      },
    };
  },
  "b9-bridging-drop": async () => {
    const bridging = await readJson("data/derived/accuracy-bridging-correction.json");
    return { value: bridging.results["r:R03-R04"].selected.relativeDrop };
  },
  "b11-ratio-b": async () => {
    const model = await readJson("validation/results/composition-parameter-model.json");
    return { value: model.results.r.verdict.ratioB };
  },
  "peak-decline-fraction": async () => {
    const decline = await readJson("data/derived/accuracy-peak-decline.json");
    return {
      value: [
        decline.groups.cond00003.overall.declineFraction,
        decline.groups.cond00007.overall.declineFraction,
        decline.groups.panel.overall.declineFraction,
      ],
      tolerance: 1e-9,
    };
  },
  "shape-gain-k8": async () => {
    const smoothing = await readJson("data/derived/accuracy-smoothing-vs-shape.json");
    return { value: smoothing.panel["8"].pooled.richards.gainVsMean, tolerance: 1e-3 };
  },
  "builtin-dev-rmse": async () => {
    const data = await readJson("data/derived/accuracy-builtin-generalisation.json");
    return { value: data.builtin.development.macroRmse };
  },
  "same-condition-other-curves-rmse": async () => {
    const data = await readJson("data/derived/accuracy-builtin-generalisation.json");
    return {
      value: {
        macro: data.builtin.sameConditionComplete.macroRmse,
        pooled: data.builtin.sameConditionComplete.pooledRmse,
      },
    };
  },
  "b11-ratio-c": async () => {
    const model = await readJson("validation/results/composition-parameter-model.json");
    return { value: model.results.r.verdict.ratioC };
  },
};

function compare(claim, produced) {
  const tolerance = produced.tolerance ?? REL;
  const expected = claim.value;
  if (typeof expected === "number" && typeof produced.value === "number") {
    return close(produced.value, expected, tolerance);
  }
  if (Array.isArray(expected) && Array.isArray(produced.value)) {
    if (expected.length !== produced.value.length) return false;
    return expected.every((value, index) => {
      const actual = produced.round === undefined
        ? produced.value[index]
        : Number(produced.value[index].toFixed(produced.round));
      return Math.abs(actual - value) <= Math.max(tolerance, 1e-9);
    });
  }
  if (expected && typeof expected === "object") {
    return Object.keys(expected).every((key) => close(produced.value[key], expected[key], tolerance));
  }
  return false;
}

async function checkClaims() {
  const ledger = await readJson("data/derived/claims-ledger.json");
  const failures = [];
  const notes = [];
  const seen = new Set();

  for (const claim of ledger.claims) {
    if (seen.has(claim.id)) failures.push(`${claim.id}: duplicate id`);
    seen.add(claim.id);
    const check = CHECKS[claim.id];
    if (claim.status === "verified" && !check) {
      failures.push(`${claim.id}: marked verified but has no executable check`);
      continue;
    }
    if (!check) continue;
    const produced = await check();
    const matches = compare(claim, produced);
    if (produced.expectMismatch) {
      if (matches) failures.push(`${claim.id}: status is unreproduced but the check now reproduces it`);
      else notes.push(`${claim.id}: still unreproduced (${produced.note})`);
      continue;
    }
    if (!matches) {
      failures.push(
        `${claim.id}: ledger says ${JSON.stringify(claim.value)}, derivation gives ${JSON.stringify(produced.value)}`,
      );
    }
  }
  return { ledger, failures, notes };
}

function escapeForPattern(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

async function checkDocs(ledger) {
  const warnings = [];
  const { readdir } = await import("node:fs/promises");
  const docsDir = path.join(root, "docs");
  const docs = (await readdir(docsDir))
    .filter((name) => name.endsWith(".md"))
    .map((name) => path.join(docsDir, name));
  const readmes = ["README.md", "README.en.md", "README.ja.md"].map((name) => path.join(root, name));
  const markers = ["勘误", "superseded", "mislabeled", "混用", "已废弃", "SUPERSEDED", "不再成立"];

  // The watchlist is explicit; on top of it, every claim that is no longer true
  // contributes its own display value, so a new document cannot quote a dead
  // number just because nobody remembered to add it to the list.
  const patterns = (ledger.watchlist ?? []).map((entry) => ({
    pattern: entry.pattern,
    claimId: entry.claimId,
  }));
  for (const claim of ledger.claims) {
    if (!["superseded", "mislabeled", "unreproduced"].includes(claim.status)) continue;
    const display = String(claim.display).split("/")[0].trim();
    const numeric = display.match(/-?\d+\.?\d*/);
    if (!numeric) continue;
    const literal = escapeForPattern(numeric[0]);
    // Digit boundaries: "3.8" must not fire on 93.81 or 3.73, and "0.994" must not
    // fire on 0.9946. Without these the scan is noise and gets ignored.
    const percent = display.includes("%") ? "%" : "";
    const bounded = `(?<![\\d.])${literal}(?![\\d])${percent}`;
    if (patterns.some((entry) => entry.pattern === literal || entry.pattern === bounded)) continue;
    patterns.push({ pattern: bounded, claimId: claim.id });
  }

  for (const entry of patterns) {
    let pattern;
    try {
      pattern = new RegExp(entry.pattern);
    } catch {
      continue;
    }
    for (const file of [...docs, ...readmes]) {
      const text = await readFile(file, "utf8");
      if (!pattern.test(text)) continue;
      if (markers.some((marker) => text.includes(marker))) continue;
      warnings.push(
        `${path.relative(root, file)} quotes /${entry.pattern}/ (${entry.claimId}) without a dated correction marker`,
      );
    }
  }
  return warnings;
}

function renderMarkdown(ledger) {
  const lines = [];
  lines.push("# 声明台账（V0）");
  lines.push("");
  lines.push("本文件由 `node scripts/benchmarks/claims-ledger.js --write` 从 `data/derived/claims-ledger.json` 生成，**不要手改**。");
  lines.push("");
  lines.push("## 为什么有这个文件");
  lines.push("");
  lines.push("0.002475 被引用了三个月，每次引用都复现得出，但附着在它上面的定义从来是错的。仓库里没有任何东西能发现这件事——复算只能证明数字没变，证明不了定义没变。所以每条被多处引用的数字在这里占一行：值、单位、**逐字定义**、引入它的提交、产出脚本、可复算命令、状态。");
  lines.push("");
  lines.push("## 状态含义");
  lines.push("");
  for (const [key, text] of Object.entries(ledger.conventions.status)) {
    lines.push(`- **${key}** —— ${text}`);
  }
  lines.push("");
  lines.push("## 台账");
  lines.push("");
  lines.push("| 编号 | 展示值 | 单位 | 状态 | 定义 | 引用文档 |");
  lines.push("| --- | --- | --- | --- | --- | --- |");
  for (const claim of ledger.claims) {
    const cited = claim.citedIn.length > 3
      ? `${claim.citedIn.slice(0, 3).join("<br>")}<br>…共 ${claim.citedIn.length} 处`
      : claim.citedIn.join("<br>");
    lines.push(
      `| \`${claim.id}\` | ${claim.display} | ${claim.unit} | **${claim.status}** | ${claim.definition} | ${cited} |`,
    );
  }
  lines.push("");
  lines.push("## 状态说明（为什么每一条是这个状态）");
  lines.push("");
  for (const claim of ledger.claims) {
    lines.push(`### \`${claim.id}\` —— ${claim.status}`);
    lines.push("");
    lines.push(claim.statusNote);
    lines.push("");
    lines.push(`- 引入提交：\`${claim.originCommit}\``);
    lines.push(`- 产出脚本：${claim.script ? `\`${claim.script}\`` : "**无**（手工冻结）"}`);
    lines.push(`- 复算：\`${claim.recompute.command}\``);
    lines.push("");
  }
  lines.push("## 未进台账的数字");
  lines.push("");
  lines.push("台账只收「被多处引用」的标志性数字。一次性数字（某次运行耗时、某个测试的中间量）不收——收进来会把台账变成第二份日志，反而没人看。新增标志性数字时先加一行，再引用。");
  lines.push("");
  return lines.join("\n");
}

async function main() {
  const write = process.argv.includes("--write");
  const { ledger, failures, notes } = await checkClaims();
  const warnings = await checkDocs(ledger);

  if (write) {
    await writeFile(DOC, renderMarkdown(ledger), "utf8");
    console.log(`wrote ${path.relative(root, DOC)}`);
  }

  for (const note of notes) console.log(`note: ${note}`);
  for (const warning of warnings) console.log(`warning: ${warning}`);
  if (failures.length > 0) {
    for (const failure of failures) console.error(`FAIL ${failure}`);
    console.error(`claims-ledger: ${failures.length} failure(s)`);
    process.exitCode = 1;
    return;
  }
  console.log(
    `claims-ledger: OK — ${ledger.claims.length} claims, ` +
      `${ledger.claims.filter((c) => c.status === "verified").length} verified and reproduced, ` +
      `${warnings.length} warning(s)`,
  );
}

function isMainModule() {
  if (!process.argv[1]) return false;
  try {
    return realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
}

if (isMainModule()) {
  await main();
}

export { checkClaims, checkDocs, CHECKS };
