import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createRandom } from "../../src/analysis/random.js";
import { assertKnownOptions, resolveFileOption, slashPath } from "../lib/release-utils.js";
import {
  betaReference,
  conformalOrderStatistic,
  requiredCalibrationUnits,
  sortedQuantile,
} from "./lib/prediction-coverage.js";

// Cross-condition transfer study.
//
// The bundled application calibrates its band on curves of one defined medium. The
// question this study answers is whether that band still holds on a *different*
// medium, which no amount of same-medium data can settle. The panel dataset supplies
// many media measured in a single round, so the condition axis is isolated from the
// round axis that `conformal-round-transfer` already covers.

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const args = process.argv.slice(2);
assertKnownOptions(args, ["--replicates", "--json-out", "--source-conditions", "--target-curves"]);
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
const sourceConditionCount = Number(optionValue("--source-conditions") ?? 8);
if (!Number.isInteger(sourceConditionCount) || sourceConditionCount < 2) {
  throw new Error("--source-conditions must be an integer of at least two.");
}
const targetCurveCount = Number(optionValue("--target-curves") ?? 12);
if (!Number.isInteger(targetCurveCount) || targetCurveCount < 1) {
  throw new Error("--target-curves must be a positive integer.");
}
const jsonPath = resolveFileOption(args, "--json-out", "data/derived/conformal-cross-condition.json", rootPath);

const DATASET_PATH = "validation/datasets/figshare-cross-condition-panel-v1/figshare-cross-condition-panel-v1.json";
const ROOT_SEED = 20261211;
const LEVELS = [0.8, 0.9, 0.95];
// A single condition carries twelve curves. Four are needed for the fitted mean, so at
// most eight calibration units remain: enough for the 80% level (four units) but not for
// 90% (nine) or 95% (nineteen). The per-condition blocks therefore report 80% only, and
// that limit is a property of the data design, not of this script.
const PER_CONDITION_LEVELS = [0.8];
const FIT_UNITS = 4;

const datasetText = await readFile(resolve(rootPath, DATASET_PATH), "utf8");
const dataset = JSON.parse(datasetText);
const datasetSha256 = createHash("sha256").update(datasetText).digest("hex");

// ---- Trajectories on the common time support --------------------------------------
const byUnit = new Map();
for (const observation of dataset.observations) {
  if (!byUnit.has(observation.independentUnitId)) {
    byUnit.set(observation.independentUnitId, { conditionId: observation.conditionId, rows: [] });
  }
  byUnit.get(observation.independentUnitId).rows.push(observation);
}
const supportCounts = new Map();
for (const { rows } of byUnit.values()) {
  const key = rows.map((row) => row.timeHours).join(",");
  supportCounts.set(key, (supportCounts.get(key) ?? 0) + 1);
}
const [commonSupportKey, completeCount] = [...supportCounts].sort((left, right) => right[1] - left[1])[0];
const times = commonSupportKey.split(",").map(Number);
const units = [...byUnit.entries()]
  .filter(([, unit]) => unit.rows.map((row) => row.timeHours).join(",") === commonSupportKey)
  .map(([independentUnitId, unit]) => ({
    independentUnitId,
    conditionId: unit.conditionId,
    values: [...unit.rows].sort((left, right) => left.timeHours - right.timeHours).map((row) => row.value),
  }))
  .sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));

const conditionIds = [...new Set(units.map((unit) => unit.conditionId))].sort();
const indicesByCondition = new Map(conditionIds.map((conditionId) => [conditionId, []]));
for (const [index, unit] of units.entries()) indicesByCondition.get(unit.conditionId).push(index);
for (const [conditionId, indices] of indicesByCondition) {
  if (indices.length !== targetCurveCount) {
    throw new Error(`Condition ${conditionId} has ${indices.length} curves; the panel promises ${targetCurveCount}.`);
  }
}
if (conditionIds.length <= sourceConditionCount) {
  throw new Error(`The panel has ${conditionIds.length} conditions; the study needs more than ${sourceConditionCount}.`);
}

// ---- Helpers ----------------------------------------------------------------------
const rng = createRandom(ROOT_SEED);
function shuffleInPlace(items) {
  for (let index = items.length - 1; index > 0; index -= 1) {
    const selected = Math.floor(rng.next() * (index + 1));
    [items[index], items[selected]] = [items[selected], items[index]];
  }
  return items;
}
const meanOf = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const sdOf = (values) => {
  if (values.length < 2) return 0;
  const mean = meanOf(values);
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
};
const meanCurveOf = (indices) => times.map((_, timeIndex) => (
  indices.reduce((sum, unitIndex) => sum + units[unitIndex].values[timeIndex], 0) / indices.length
));
const maximumAbsoluteDeviation = (values, meanCurve) => {
  let maximum = 0;
  for (let index = 0; index < values.length; index += 1) {
    const magnitude = Math.abs(values[index] - meanCurve[index]);
    if (magnitude > maximum) maximum = magnitude;
  }
  return maximum;
};
const z = 1.959963984540054;

// One replicate: fit on `fitIndices`, calibrate on `calibrationIndices`, score `testIndices`.
function calibrateAndScore({ fitIndices, calibrationIndices, testIndices, level }) {
  const meanCurve = meanCurveOf(fitIndices);
  const scores = calibrationIndices
    .map((unitIndex) => maximumAbsoluteDeviation(units[unitIndex].values, meanCurve))
    .sort((left, right) => left - right);
  const orderStatistic = conformalOrderStatistic(level, scores.length);
  const radius = scores[orderStatistic - 1];
  const testScores = testIndices.map((unitIndex) => maximumAbsoluteDeviation(units[unitIndex].values, meanCurve));
  const covered = testScores.filter((score) => score <= radius).length;
  return { radius, covered, testScores, total: testIndices.length };
}

// Aggregate a replicate stream into a marginal estimate with a cluster-robust interval.
// Test curves sharing one calibration set are correlated, so the standard error is taken
// across replicates rather than across pooled (calibration, future) pairs.
function summarise({ level, calibrationUnits, replicates: count, conditional, radii, covered, total, extra = {} }) {
  const conditionalMean = meanOf(conditional);
  const conditionalSd = sdOf(conditional);
  const standardError = conditionalSd / Math.sqrt(count);
  const sortedConditional = [...conditional].sort((left, right) => left - right);
  const sortedRadii = [...radii].sort((left, right) => left - right);
  const orderStatistic = conformalOrderStatistic(level, calibrationUnits);
  return {
    level,
    calibrationUnits,
    replicates: count,
    coverage: covered / total,
    standardError,
    interval95: {
      lower: Math.max(0, conditionalMean - z * standardError),
      upper: Math.min(1, conditionalMean + z * standardError),
    },
    nominalReached: conditionalMean + z * standardError >= level,
    conditional: {
      mean: conditionalMean,
      standardDeviation: conditionalSd,
      minimum: sortedConditional[0],
      maximum: sortedConditional[sortedConditional.length - 1],
      quantiles: Object.fromEntries([0.05, 0.25, 0.5, 0.75, 0.95]
        .map((probability) => [String(probability), sortedQuantile(sortedConditional, probability)])),
    },
    radius: {
      mean: meanOf(radii),
      standardDeviation: sdOf(radii),
      quantiles: Object.fromEntries([0.05, 0.5, 0.95]
        .map((probability) => [String(probability), sortedQuantile(sortedRadii, probability)])),
    },
    betaReference: betaReference(orderStatistic, calibrationUnits + 1 - orderStatistic),
    ...extra,
  };
}

// ---- A. Within-condition baseline -------------------------------------------------
// What the application does today: fit, calibrate and test on the same medium. This is
// the comparator every other block is read against.
const withinCondition = PER_CONDITION_LEVELS.map((level) => {
  const calibrationUnits = requiredCalibrationUnits(level);
  const conditional = [];
  const radii = [];
  let covered = 0;
  let total = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const conditionId = conditionIds[Math.floor(rng.next() * conditionIds.length)];
    const shuffled = shuffleInPlace([...indicesByCondition.get(conditionId)]);
    const result = calibrateAndScore({
      fitIndices: shuffled.slice(0, FIT_UNITS),
      calibrationIndices: shuffled.slice(FIT_UNITS, FIT_UNITS + calibrationUnits),
      testIndices: shuffled.slice(FIT_UNITS + calibrationUnits),
      level,
    });
    radii.push(result.radius);
    covered += result.covered;
    total += result.total;
    conditional.push(result.covered / result.total);
  }
  return summarise({ level, calibrationUnits, replicates, conditional, radii, covered, total });
});

// ---- B. Cross-condition transfer ---------------------------------------------------
// Fit and calibrate on one medium, test on a different medium. Every replicate uses a
// distinct (source, target) draw so the estimate is not tied to one pair.
const crossCondition = PER_CONDITION_LEVELS.map((level) => {
  const calibrationUnits = requiredCalibrationUnits(level);
  const conditional = [];
  const radii = [];
  const scoreRatios = [];
  const perTarget = new Map(conditionIds.map((conditionId) => [conditionId, { covered: 0, total: 0 }]));
  let covered = 0;
  let total = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const sourceIndex = Math.floor(rng.next() * conditionIds.length);
    let targetIndex = Math.floor(rng.next() * (conditionIds.length - 1));
    if (targetIndex >= sourceIndex) targetIndex += 1;
    const sourceCondition = conditionIds[sourceIndex];
    const targetCondition = conditionIds[targetIndex];
    const shuffled = shuffleInPlace([...indicesByCondition.get(sourceCondition)]);
    const result = calibrateAndScore({
      fitIndices: shuffled.slice(0, FIT_UNITS),
      calibrationIndices: shuffled.slice(FIT_UNITS, FIT_UNITS + calibrationUnits),
      testIndices: indicesByCondition.get(targetCondition),
      level,
    });
    radii.push(result.radius);
    covered += result.covered;
    total += result.total;
    conditional.push(result.covered / result.total);
    const bucket = perTarget.get(targetCondition);
    bucket.covered += result.covered;
    bucket.total += result.total;
    // How much wider this band would have to be to cover this target curve.
    for (const score of result.testScores) if (result.radius > 0) scoreRatios.push(score / result.radius);
  }
  // Required inflation: the multiplier m at which m * radius would reach the nominal
  // level on cross-condition targets. Read off the pooled ratio distribution.
  const sortedRatios = [...scoreRatios].sort((left, right) => left - right);
  const requiredMultiplier = sortedRatios.length > 0
    ? sortedQuantile(sortedRatios, level)
    : null;
  return summarise({
    level,
    calibrationUnits,
    replicates,
    conditional,
    radii,
    covered,
    total,
    extra: {
      requiredRadiusMultiplier: requiredMultiplier,
      radiusMultiplierNote:
        "The factor by which the same-condition radius would have to be widened to reach the nominal level on "
        + "cross-condition targets. A value near one means the band transfers; a value well above one quantifies the gap.",
      perTargetCondition: conditionIds.map((conditionId) => {
        const bucket = perTarget.get(conditionId);
        return {
          conditionId,
          coverage: bucket.total > 0 ? bucket.covered / bucket.total : null,
          pairs: bucket.total,
        };
      }),
    },
  });
});

// ---- C. Mixed pool across conditions -----------------------------------------------
// The candidate fix: instead of calibrating on one medium, pool curves from several.
// If this recovers the nominal level, the shortfall is a calibration-support problem and
// the remedy is a dataset that spans conditions, not a new algorithm.
const mixedPool = LEVELS.map((level) => {
  const calibrationUnits = requiredCalibrationUnits(level);
  const conditional = [];
  const radii = [];
  let covered = 0;
  let total = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const shuffledConditions = shuffleInPlace([...conditionIds]);
    const sourceConditions = shuffledConditions.slice(0, sourceConditionCount);
    const targetCondition = shuffledConditions[sourceConditionCount];
    const pool = shuffleInPlace(sourceConditions.flatMap((conditionId) => indicesByCondition.get(conditionId)));
    if (pool.length < FIT_UNITS + calibrationUnits) continue;
    const result = calibrateAndScore({
      fitIndices: pool.slice(0, FIT_UNITS),
      calibrationIndices: pool.slice(FIT_UNITS, FIT_UNITS + calibrationUnits),
      testIndices: indicesByCondition.get(targetCondition),
      level,
    });
    radii.push(result.radius);
    covered += result.covered;
    total += result.total;
    conditional.push(result.covered / result.total);
  }
  return summarise({
    level,
    calibrationUnits,
    replicates: conditional.length,
    conditional,
    radii,
    covered,
    total,
    extra: { sourceConditionCount },
  });
});

// ---- D. Calibration-count sweep under cross-condition targets ----------------------
// Distinguishes "not enough calibration units" from "wrong population". If the sweep
// plateaus below nominal, adding units cannot fix it and only a wider support can.
const calibrationCountSweep = [4, 9, 19].map((calibrationUnits) => {
  const level = 0.8;
  const conditional = [];
  const radii = [];
  let covered = 0;
  let total = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const shuffledConditions = shuffleInPlace([...conditionIds]);
    const sourceConditions = shuffledConditions.slice(0, sourceConditionCount);
    const targetCondition = shuffledConditions[sourceConditionCount];
    const pool = shuffleInPlace(sourceConditions.flatMap((conditionId) => indicesByCondition.get(conditionId)));
    if (pool.length < FIT_UNITS + calibrationUnits) continue;
    const result = calibrateAndScore({
      fitIndices: pool.slice(0, FIT_UNITS),
      calibrationIndices: pool.slice(FIT_UNITS, FIT_UNITS + calibrationUnits),
      testIndices: indicesByCondition.get(targetCondition),
      level,
    });
    radii.push(result.radius);
    covered += result.covered;
    total += result.total;
    conditional.push(result.covered / result.total);
  }
  return summarise({
    level,
    calibrationUnits,
    replicates: conditional.length,
    conditional,
    radii,
    covered,
    total,
    extra: { sourceConditionCount },
  });
});

const report = {
  schemaVersion: "1.0.0",
  kind: "ecolab.conformal-cross-condition",
  generatedFrom: { study: "conformal-cross-condition", createdAt: "2026-12-09T00:00:00.000Z" },
  rootSeed: ROOT_SEED,
  dataset: {
    id: dataset.metadata?.datasetId ?? "figshare-cross-condition-panel-v1",
    path: DATASET_PATH,
    sha256: datasetSha256,
    roundId: dataset.metadata?.roundId ?? null,
    conditionCount: conditionIds.length,
    conditionIds,
    curveCount: units.length,
    excludedCurveCount: byUnit.size - units.length,
    completeCurveCount: completeCount,
    timePointCount: times.length,
    timeWindowHours: [times[0], times[times.length - 1]],
  },
  settings: {
    fitUnits: FIT_UNITS,
    sourceConditionCount,
    targetCurveCount,
    replicates,
  },
  levelSupport: {
    note:
      "A single condition carries twelve curves, four of which fit the mean, so at most eight calibration units "
      + "remain. That supports the 80% level (four units) but not 90% (nine) or 95% (nineteen). The per-condition "
      + "blocks therefore report 80% only; the pooled blocks have enough curves for all three levels.",
    perConditionLevels: PER_CONDITION_LEVELS,
    pooledLevels: LEVELS,
    requiredCalibrationUnits: Object.fromEntries(LEVELS.map((level) => [String(level), requiredCalibrationUnits(level)])),
    maximumCalibrationUnitsPerCondition: targetCurveCount - FIT_UNITS,
  },
  exchangeability: {
    label: "within_round_across_conditions",
    caveats: [
      "Every curve is BW25113 from Figshare Round02, so rounds are held fixed and only the condition axis varies.",
      "The conditions are media, not independent laboratories; a laboratory effect would not appear here.",
      "Curves are re-used across replicates, so replicate draws are not independent and the standard errors are slight under-estimates.",
      "The prediction branch is fixed to the training-mean model; parameterised branches are not evaluated.",
    ],
  },
  withinCondition,
  crossCondition,
  mixedPool,
  calibrationCountSweep,
  interpretation: [
    "withinCondition is the comparator: the application's own protocol applied to the panel.",
    "crossCondition calibrates and tests on different media; it is the only block that speaks to whether the band generalises past the medium it was built on.",
    "mixedPool and the sweep test the remedy rather than the defect: pooling calibration curves across conditions is what a wider dataset would buy.",
  ],
};

await mkdir(dirname(jsonPath), { recursive: true });
await writeFile(jsonPath, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify({
  output: slashPath(relative(rootPath, jsonPath)),
  dataset: {
    conditionCount: report.dataset.conditionCount,
    curveCount: report.dataset.curveCount,
    timePointCount: report.dataset.timePointCount,
  },
  withinCondition: withinCondition.map(({ level, coverage, interval95, nominalReached, radius }) => ({
    level, coverage, interval95, nominalReached, radiusMean: radius.mean,
  })),
  crossCondition: crossCondition.map(({ level, coverage, interval95, nominalReached, radius, requiredRadiusMultiplier }) => ({
    level, coverage, interval95, nominalReached, radiusMean: radius.mean, requiredRadiusMultiplier,
  })),
  mixedPool: mixedPool.map(({ level, coverage, interval95, nominalReached, radius }) => ({
    level, coverage, interval95, nominalReached, radiusMean: radius.mean,
  })),
  calibrationCountSweep: calibrationCountSweep.map(({ level, calibrationUnits, coverage, interval95, radius }) => ({
    level, calibrationUnits, coverage, interval95, radiusMean: radius.mean,
  })),
}, null, 2));
