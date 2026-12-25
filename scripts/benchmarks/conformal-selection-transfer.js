import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createRandom } from "../../src/analysis/random.js";
import { assertKnownOptions, resolveFileOption, slashPath } from "../lib/release-utils.js";
import { conformalOrderStatistic, wilsonInterval } from "./lib/prediction-coverage.js";

// Out-of-sample test of the selection heuristic.
//
// The in-pool result says a stratified twelve covers other curves of the SAME population much
// better than a contiguous twelve. That is not enough: the selection rule itself might be
// tuned to that population. This study freezes the rule using only Round01 Cond00003 curves,
// then applies the chosen radius to two pools the rule never saw: Round04 Cond00007 and the
// Round02 multi-medium panel. Test curves never take part in the ranking.

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const args = process.argv.slice(2);
assertKnownOptions(args, ["--replicates", "--json-out"]);
const optionValue = (name) => {
  const prefix = `${name}=`;
  const inline = args.find((argument) => argument.startsWith(prefix));
  if (inline !== undefined) {
    const value = inline.slice(prefix.length);
    if (!value || value.startsWith("--")) throw new Error(`${name} requires a value.`);
    return value;
  }
  const index = args.indexOf(name);
  if (index === -1) return null;
  const value = args[index + 1];
  if (!value || value.startsWith("--")) throw new Error(`${name} requires a value.`);
  return value;
};
const replicates = Number(optionValue("--replicates") ?? 1_000);
if (!Number.isInteger(replicates) || replicates < 2) throw new Error("--replicates must be an integer of at least two.");
const jsonPath = resolveFileOption(args, "--json-out", "data/derived/conformal-selection-transfer.json", rootPath);

const PATHS = {
  training: "validation/datasets/figshare-cond00003-replicates-v1/figshare-cond00003-replicates-v1.json",
  round04: "validation/datasets/figshare-cond00007-cross-round-v1/figshare-cond00007-cross-round-v1.json",
  round02: "validation/datasets/figshare-cross-condition-panel-v1/figshare-cross-condition-panel-v1.json",
};
const ROOT_SEED = 20261212;
const FIT_UNITS = 4;
const CALIBRATION_UNITS = 4;
const SELECTED_COUNT = 12;

const loaded = {};
for (const [name, path] of Object.entries(PATHS)) {
  const text = await readFile(resolve(rootPath, path), "utf8");
  loaded[name] = { path, sha256: createHash("sha256").update(text).digest("hex"), document: JSON.parse(text) };
}

function trajectories(document, { roundId = null, completeOnly = true } = {}) {
  const byUnit = new Map();
  for (const observation of document.observations) {
    if (roundId !== null && observation.roundId !== roundId) continue;
    if (!byUnit.has(observation.independentUnitId)) byUnit.set(observation.independentUnitId, []);
    byUnit.get(observation.independentUnitId).push(observation);
  }
  const supportCounts = new Map();
  for (const rows of byUnit.values()) {
    const key = rows.map((row) => row.timeHours).join(",");
    supportCounts.set(key, (supportCounts.get(key) ?? 0) + 1);
  }
  const [dominant, completeCount] = [...supportCounts].sort((left, right) => right[1] - left[1])[0];
  const times = dominant.split(",").map(Number);
  const units = [...byUnit.entries()]
    .filter(([, rows]) => !completeOnly || rows.map((row) => row.timeHours).join(",") === dominant)
    .map(([independentUnitId, rows]) => ({
      independentUnitId,
      values: [...rows].sort((left, right) => left.timeHours - right.timeHours).map((row) => row.value),
    }))
    .sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));
  if (units.some((unit) => unit.values.length !== times.length || !unit.values.every(Number.isFinite))) {
    throw new Error("A selected unit does not match the dominant time support.");
  }
  return { units, times, completeCount, totalUnits: byUnit.size };
}

const training = trajectories(loaded.training.document);
const round04 = trajectories(loaded.round04.document, { roundId: "Round04" });
const round02 = trajectories(loaded.round02.document);
if (training.times.join(",") !== round04.times.join(",") || training.times.join(",") !== round02.times.join(",")) {
  throw new Error("The three pools do not share a time support; the comparison would be invalid.");
}

const meanOf = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const sdOf = (values) => {
  const mean = meanOf(values);
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
};
const z = 1.959963984540054;

function maxDeviation(values, meanCurve) {
  let maximum = 0;
  for (let index = 0; index < values.length; index += 1) {
    const magnitude = Math.abs(values[index] - meanCurve[index]);
    if (magnitude > maximum) maximum = magnitude;
  }
  return maximum;
}
const pooledMean = training.times.map((_, index) => meanOf(training.units.map((unit) => unit.values[index])));
const deviationByIndex = training.units.map((unit) => maxDeviation(unit.values, pooledMean));

// Frozen rule: rank ONLY the training population by deviation from its own mean and take
// evenly spaced quantiles. Test curves from the other pools never enter the ranking.
const ranked = training.units
  .map((unit, index) => ({ index, deviation: deviationByIndex[index] }))
  .sort((left, right) => left.deviation - right.deviation || left.index - right.index);
const stratifiedIndices = Array.from({ length: SELECTED_COUNT }, (_, position) => {
  const target = Math.round(((position + 0.5) * ranked.length) / SELECTED_COUNT - 0.5);
  return ranked[Math.min(ranked.length - 1, Math.max(0, target))].index;
});
const bundledLabels = new Set(Array.from({ length: 12 }, (_, index) => `Curve${String(index + 25).padStart(5, "0")}`));
const contiguousIndices = training.units
  .map((unit, index) => ({ unit, index }))
  .filter(({ unit }) => bundledLabels.has(unit.independentUnitId.split("|")[0]))
  .map(({ index }) => index);
if (contiguousIndices.length !== SELECTED_COUNT || stratifiedIndices.length !== SELECTED_COUNT) {
  throw new Error("Both selection arms must contain exactly twelve curves.");
}
if (new Set([...stratifiedIndices, ...contiguousIndices]).size !== SELECTED_COUNT * 2 - contiguousIndices.filter((index) => stratifiedIndices.includes(index)).length) {
  throw new Error("Selection bookkeeping failed.");
}

const rng = createRandom(ROOT_SEED);
function shuffle(items) {
  for (let index = items.length - 1; index > 0; index -= 1) {
    const selected = Math.floor(rng.next() * (index + 1));
    [items[index], items[selected]] = [items[selected], items[index]];
  }
  return items;
}
function meanCurveOf(indices) {
  return training.times.map((_, timeIndex) => (
    indices.reduce((sum, unitIndex) => sum + training.units[unitIndex].values[timeIndex], 0) / indices.length
  ));
}

const POOLS = {
  inPoolRemaining: {
    units: training.units.filter((_, index) => !stratifiedIndices.includes(index) && !contiguousIndices.includes(index)),
    scope: "in_pool_random_split_same_batch_DEVELOPMENT_ALREADY_VIEWED",
  },
  round04Cond00007: {
    units: round04.units,
    scope: "out_of_pool_cross_round_cross_medium_DEVELOPMENT_ALREADY_VIEWED",
  },
  round02Panel: {
    units: round02.units,
    scope: "out_of_pool_cross_round_cross_medium_DEVELOPMENT_ALREADY_VIEWED",
  },
};
for (const [name, pool] of Object.entries(POOLS)) {
  if (pool.units.length === 0) throw new Error(`Pool ${name} is empty.`);
}

function study(selectedIndices) {
  const conditionalByPool = Object.fromEntries(Object.keys(POOLS).map((name) => [name, []]));
  const radii = [];
  const hits = Object.fromEntries(Object.keys(POOLS).map((name) => [name, 0]));
  const totals = Object.fromEntries(Object.keys(POOLS).map((name) => [name, 0]));
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const shuffled = shuffle([...selectedIndices]);
    const meanCurve = meanCurveOf(shuffled.slice(0, FIT_UNITS));
    const scores = shuffled.slice(FIT_UNITS, FIT_UNITS + CALIBRATION_UNITS)
      .map((unitIndex) => maxDeviation(training.units[unitIndex].values, meanCurve))
      .sort((left, right) => left - right);
    const radius = scores[conformalOrderStatistic(0.8, scores.length) - 1];
    radii.push(radius);
    for (const [name, pool] of Object.entries(POOLS)) {
      let covered = 0;
      for (const unit of pool.units) {
        if (maxDeviation(unit.values, meanCurve) <= radius) covered += 1;
      }
      hits[name] += covered;
      totals[name] += pool.units.length;
      conditionalByPool[name].push(covered / pool.units.length);
    }
  }
  return {
    level: 0.8,
    selectedCount: selectedIndices.length,
    radius: { mean: meanOf(radii), standardDeviation: sdOf(radii) },
    pools: Object.fromEntries(Object.keys(POOLS).map((name) => {
      const conditional = conditionalByPool[name];
      const standardError = sdOf(conditional) / Math.sqrt(replicates);
      const mean = meanOf(conditional);
      return [name, {
        scope: POOLS[name].scope,
        curveCount: POOLS[name].units.length,
        coverage: hits[name] / totals[name],
        standardError,
        interval95: {
          lower: Math.max(0, mean - z * standardError),
          upper: Math.min(1, mean + z * standardError),
        },
        pooledPairInterval95: wilsonInterval(hits[name], totals[name]),
        conditionalStandardDeviation: sdOf(conditional),
      }];
    })),
  };
}

const report = {
  schemaVersion: "1.0.0",
  kind: "ecolab.conformal-selection-transfer",
  generatedFrom: { study: "conformal-selection-transfer", createdAt: "2026-12-09T00:00:00.000Z" },
  rootSeed: ROOT_SEED,
  datasets: Object.fromEntries(Object.entries(loaded).map(([name, value]) => [name, { path: value.path, sha256: value.sha256 }])),
  settings: { level: 0.8, fitUnits: FIT_UNITS, calibrationUnits: CALIBRATION_UNITS, selectedCount: SELECTED_COUNT, replicates },
  selectionRule: {
    frozen: "Rank training curves by maximum absolute deviation from the training pooled mean; take evenly spaced quantiles. Test pools never enter the ranking.",
    stratifiedLabels: stratifiedIndices.map((index) => training.units[index].independentUnitId),
    contiguousLabels: contiguousIndices.map((index) => training.units[index].independentUnitId),
    stratifiedDeviationRange: [Math.min(...stratifiedIndices.map((index) => deviationByIndex[index])), Math.max(...stratifiedIndices.map((index) => deviationByIndex[index]))],
    contiguousDeviationRange: [Math.min(...contiguousIndices.map((index) => deviationByIndex[index])), Math.max(...contiguousIndices.map((index) => deviationByIndex[index]))],
  },
  arms: {
    contiguous: study(contiguousIndices),
    stratified: study(stratifiedIndices),
  },
  interpretation: [
    "The same twelve-curve selection rule is applied to both arms; only which curves are selected differs.",
    "inPoolRemaining is the population the rule was allowed to see. The other two pools were never used for ranking, so they are the out-of-sample test of the heuristic itself.",
    "All pools are DEVELOPMENT_ALREADY_VIEWED curves; none is an untouched holdout or external validation.",
  ],
};

await mkdir(dirname(jsonPath), { recursive: true });
await writeFile(jsonPath, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify({
  output: slashPath(relative(rootPath, jsonPath)),
  selectionRule: report.selectionRule,
  arms: Object.fromEntries(Object.entries(report.arms).map(([name, arm]) => [name, {
    radiusMean: arm.radius.mean,
    pools: Object.fromEntries(Object.entries(arm.pools).map(([pool, value]) => [pool, {
      coverage: value.coverage,
      interval95: value.interval95,
    }])),
  }])),
}, null, 2));
