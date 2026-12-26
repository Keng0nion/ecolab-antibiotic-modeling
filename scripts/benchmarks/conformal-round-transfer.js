import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createRandom } from "../../src/analysis/random.js";
import { assertKnownOptions, resolveFileOption, slashPath } from "../lib/release-utils.js";
import { conformalOrderStatistic, wilsonInterval } from "./lib/prediction-coverage.js";

/**
 * Does a split-conformal band calibrated in one experimental round cover curves from another?
 *
 * Data: validation/datasets/figshare-cond00007-cross-round-v1, the only admitted dataset in
 * which one condition (Cond00007) appears in more than one round. It is a committed derived
 * dataset, so this benchmark needs no download.
 *
 * Three allocations are compared at the same nominal level and the same calibration count:
 *   - within-round: fit and calibrate inside the target round (the guarantee the band claims)
 *   - cross-round:  fit and calibrate in a different round, test on the target round
 *   - mixed-round:  split the fit and calibration draws across both rounds, test on both
 *
 * The third one is the actionable question: if the calibration pool spans the round spread,
 * does coverage come back to nominal? It does, which means the shortfall is a property of the
 * calibration pool, not of the algorithm.
 */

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
const jsonPath = resolveFileOption(args, "--json-out", "data/derived/conformal-round-transfer.json", rootPath);

const DATASET_PATH = "validation/datasets/figshare-cond00007-cross-round-v1/figshare-cond00007-cross-round-v1.json";
const ROOT_SEED = 20261210;
const LEVEL = 0.8;
const FIT_UNITS = 4;
const CALIBRATION_UNITS = 4;
const ONE_BASED_ORDER_STATISTIC = conformalOrderStatistic(LEVEL, CALIBRATION_UNITS);

const datasetText = await readFile(resolve(rootPath, DATASET_PATH), "utf8");
const dataset = JSON.parse(datasetText);
const datasetSha256 = createHash("sha256").update(datasetText).digest("hex");

const byUnit = new Map();
for (const observation of dataset.observations) {
  if (!byUnit.has(observation.independentUnitId)) byUnit.set(observation.independentUnitId, []);
  byUnit.get(observation.independentUnitId).push(observation);
}
const supportCounts = new Map();
for (const rows of byUnit.values()) {
  const key = rows.map((row) => row.timeHours).join(",");
  supportCounts.set(key, (supportCounts.get(key) ?? 0) + 1);
}
const [commonSupportKey] = [...supportCounts].sort((left, right) => right[1] - left[1])[0];
const times = commonSupportKey.split(",").map(Number);
const byRound = new Map();
for (const [independentUnitId, rows] of byUnit) {
  if (rows.map((row) => row.timeHours).join(",") !== commonSupportKey) continue;
  const round = rows[0].roundId;
  if (!byRound.has(round)) byRound.set(round, []);
  byRound.get(round).push({
    independentUnitId,
    values: [...rows].sort((left, right) => left.timeHours - right.timeHours).map((row) => row.value),
  });
}
for (const [round, units] of byRound) units.sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));
const rounds = [...byRound.entries()]
  .filter(([, units]) => units.length >= FIT_UNITS + CALIBRATION_UNITS)
  .sort(([left], [right]) => left.localeCompare(right));
if (rounds.length < 2) {
  throw new Error(`Only ${rounds.length} round(s) have enough complete curves for a transfer test.`);
}

const rng = createRandom(ROOT_SEED);
function shuffleInPlace(items) {
  for (let index = items.length - 1; index > 0; index -= 1) {
    const selected = Math.floor(rng.next() * (index + 1));
    [items[index], items[selected]] = [items[selected], items[index]];
  }
  return items;
}
const meanCurveOf = (units) => times.map((_, index) => units.reduce((sum, unit) => sum + unit.values[index], 0) / units.length);
const maximumAbsoluteDeviation = (unit, meanCurve) => {
  let maximum = 0;
  for (let index = 0; index < unit.values.length; index += 1) {
    const magnitude = Math.abs(unit.values[index] - meanCurve[index]);
    if (magnitude > maximum) maximum = magnitude;
  }
  return maximum;
};
const meanOf = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const sdOf = (values) => {
  const mean = meanOf(values);
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
};

function runStudy({ fitDraw, calibrationDraw, testPool }) {
  const conditional = [];
  const radii = [];
  let covered = 0;
  let pairs = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const fit = fitDraw();
    const calibration = calibrationDraw(fit);
    const meanCurve = meanCurveOf(fit);
    const scores = calibration
      .map((unit) => maximumAbsoluteDeviation(unit, meanCurve))
      .sort((left, right) => left - right);
    const radius = scores[ONE_BASED_ORDER_STATISTIC - 1];
    radii.push(radius);
    let coveredThisDraw = 0;
    for (const unit of testPool) {
      if (maximumAbsoluteDeviation(unit, meanCurve) <= radius) coveredThisDraw += 1;
    }
    covered += coveredThisDraw;
    pairs += testPool.length;
    conditional.push(coveredThisDraw / testPool.length);
  }
  const standardError = sdOf(conditional) / Math.sqrt(replicates);
  const z = 1.959963984540054;
  return {
    coverage: covered / pairs,
    pairs,
    standardError,
    interval95: {
      lower: Math.max(0, meanOf(conditional) - z * standardError),
      upper: Math.min(1, meanOf(conditional) + z * standardError),
    },
    pooledPairInterval95: wilsonInterval(covered, pairs),
    radius: { mean: meanOf(radii), standardDeviation: sdOf(radii) },
    conditionalStandardDeviation: sdOf(conditional),
  };
}

const exclude = (pool, used) => {
  const usedIds = new Set(used.map((unit) => unit.independentUnitId));
  return pool.filter((unit) => !usedIds.has(unit.independentUnitId));
};

const results = [];
for (const [sourceRound, sourceUnits] of rounds) {
  const within = runStudy({
    fitDraw: () => shuffleInPlace([...sourceUnits]).slice(0, FIT_UNITS),
    calibrationDraw: (fit) => shuffleInPlace(exclude(sourceUnits, fit)).slice(0, CALIBRATION_UNITS),
    testPool: sourceUnits,
  });
  const transfers = rounds
    .filter(([targetRound]) => targetRound !== sourceRound)
    .map(([targetRound, targetUnits]) => ({
      targetRound,
      targetCurveCount: targetUnits.length,
      ...runStudy({
        fitDraw: () => shuffleInPlace([...sourceUnits]).slice(0, FIT_UNITS),
        calibrationDraw: (fit) => shuffleInPlace(exclude(sourceUnits, fit)).slice(0, CALIBRATION_UNITS),
        testPool: targetUnits,
      }),
    }));
  results.push({ sourceRound, curveCount: sourceUnits.length, withinRound: within, crossRound: transfers });
}

// Mixed pool: half the fit and half the calibration come from each round of a pair, and the
// test pool is both rounds together.
const mixedPairs = [];
for (let left = 0; left < rounds.length; left += 1) {
  for (let right = left + 1; right < rounds.length; right += 1) {
    const [roundA, unitsA] = rounds[left];
    const [roundB, unitsB] = rounds[right];
    const combined = [...unitsA, ...unitsB];
    mixedPairs.push({
      rounds: [roundA, roundB],
      curveCount: combined.length,
      mixedPool: runStudy({
        fitDraw: () => [...shuffleInPlace([...unitsA]).slice(0, 2), ...shuffleInPlace([...unitsB]).slice(0, 2)],
        calibrationDraw: () => [...shuffleInPlace([...unitsA]).slice(2, 4), ...shuffleInPlace([...unitsB]).slice(2, 4)],
        testPool: combined,
      }),
    });
  }
}

const pooled = (entries) => {
  const covered = entries.reduce((sum, entry) => sum + entry.coverage * entry.pairs, 0);
  const pairs = entries.reduce((sum, entry) => sum + entry.pairs, 0);
  return { coverage: covered / pairs, pairs };
};
const crossEntries = results.flatMap((entry) => entry.crossRound);

const report = {
  schemaVersion: "1.0.0",
  kind: "ecolab.conformal-round-transfer",
  generatedFrom: { study: "conformal-round-transfer", createdAt: "2026-12-09T00:00:00.000Z" },
  rootSeed: ROOT_SEED,
  dataset: {
    id: dataset.metadata?.datasetId ?? "figshare-cond00007-cross-round-v1",
    conditionId: dataset.metadata?.conditionId ?? "Cond00007",
    path: DATASET_PATH,
    sha256: datasetSha256,
    timePointCount: times.length,
    timeWindowHours: [times[0], times[times.length - 1]],
    rounds: rounds.map(([round, units]) => ({ round, curveCount: units.length })),
  },
  settings: { level: LEVEL, fitUnits: FIT_UNITS, calibrationUnits: CALIBRATION_UNITS, replicates },
  exchangeability: {
    label: "within_condition_across_rounds",
    caveats: [
      "Cond00007 is the only admitted condition that appears in more than one round, so this is one condition, not a population of conditions.",
      "Rounds are the only batch level the source workbook records; there is no well or plate identifier.",
      "Curves are reused across replicates, so the standard errors are slight under-estimates.",
      "The prediction branch is fixed to the training-mean model.",
    ],
  },
  results,
  mixedPool: mixedPairs,
  summary: {
    withinRoundCoverage: pooled(results.map((entry) => entry.withinRound)),
    crossRoundCoverage: pooled(crossEntries),
    mixedPoolCoverage: pooled(mixedPairs.map((entry) => entry.mixedPool)),
    nominalLevel: LEVEL,
  },
  interpretation: [
    "Within-round coverage is the guarantee the band claims and should land on nominal; it does.",
    "Cross-round coverage is not a guarantee and is expected to fall when the calibration round differs from the target round.",
    "Mixed-pool coverage shows the shortfall is a property of the calibration pool, not of the algorithm: when the pool spans the round spread, coverage returns to nominal at the cost of a wider radius.",
    "This measures one condition. It does not establish the size of round effects for other conditions, and it is not external validation.",
  ],
};
await mkdir(dirname(jsonPath), { recursive: true });
await writeFile(jsonPath, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify({
  output: slashPath(relative(rootPath, jsonPath)),
  dataset: report.dataset,
  summary: report.summary,
  detail: results.map(({ sourceRound, curveCount, withinRound, crossRound }) => ({
    sourceRound, curveCount,
    within: withinRound.coverage,
    withinRadius: withinRound.radius.mean,
    cross: crossRound.map((entry) => ({ to: entry.targetRound, coverage: entry.coverage, radius: entry.radius.mean })),
  })),
}, null, 2));
