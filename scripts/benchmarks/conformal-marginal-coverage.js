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
  wilsonInterval,
} from "./lib/prediction-coverage.js";

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const args = process.argv.slice(2);
assertKnownOptions(args, ["--replicates", "--json-out", "--test-curves"]);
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
const replicates = Number(optionValue("--replicates") ?? 2_000);
if (!Number.isInteger(replicates) || replicates < 2) throw new Error("--replicates must be an integer of at least two.");
const testCurveCount = Number(optionValue("--test-curves") ?? 60);
if (!Number.isInteger(testCurveCount) || testCurveCount < 1) throw new Error("--test-curves must be a positive integer.");
const jsonPath = resolveFileOption(args, "--json-out", "data/derived/conformal-marginal-coverage.json", rootPath);

const DATASET_PATH = "validation/datasets/figshare-cond00003-replicates-v1/figshare-cond00003-replicates-v1.json";
const ROOT_SEED = 20261209;
const LEVELS = [0.8, 0.9, 0.95];

const datasetText = await readFile(resolve(rootPath, DATASET_PATH), "utf8");
const dataset = JSON.parse(datasetText);
const datasetSha256 = createHash("sha256").update(datasetText).digest("hex");

// ---- Build trajectories on one common time support -------------------------------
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
const [commonSupportKey, completeCount] = [...supportCounts].sort((left, right) => right[1] - left[1])[0];
const times = commonSupportKey.split(",").map(Number);
const units = [...byUnit.entries()]
  .filter(([, rows]) => rows.map((row) => row.timeHours).join(",") === commonSupportKey)
  .map(([independentUnitId, rows]) => ({
    independentUnitId,
    values: [...rows].sort((left, right) => left.timeHours - right.timeHours).map((row) => row.value),
  }))
  .sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));
if (units.length < 20) throw new Error(`Only ${units.length} curves share the dominant time support; the study needs more.`);
for (const unit of units) {
  if (unit.values.length !== times.length || !unit.values.every(Number.isFinite)) {
    throw new Error(`Curve ${unit.independentUnitId} does not match the common time support.`);
  }
}

// ---- Empirical curve-shape decomposition -----------------------------------------
// Regress each curve's residual from the pooled mean curve on three regressors:
// a constant (between-curve offset), the mean curve's derivative (a time shift), and
// (t - t_inflection) * derivative (a steepness change pivoting at the steepest point).
const pooledMean = times.map((_, index) => units.reduce((sum, unit) => sum + unit.values[index], 0) / units.length);
const derivative = times.map((_, index) => {
  if (index === 0) return (pooledMean[1] - pooledMean[0]) / (times[1] - times[0]);
  if (index === times.length - 1) {
    const last = times.length - 1;
    return (pooledMean[last] - pooledMean[last - 1]) / (times[last] - times[last - 1]);
  }
  return (pooledMean[index + 1] - pooledMean[index - 1]) / (times[index + 1] - times[index - 1]);
});
let inflectionIndex = 1;
for (let index = 1; index < derivative.length; index += 1) {
  if (Math.abs(derivative[index]) > Math.abs(derivative[inflectionIndex])) inflectionIndex = index;
}
const inflection = times[inflectionIndex];
const regressors = times.map((timeHours, index) => [
  1,
  -derivative[index],
  (timeHours - inflection) * derivative[index],
]);

function solveNormalEquations(columns, response) {
  const size = columns.length;
  const matrix = Array.from({ length: size }, (_, row) => Array.from({ length: size }, (_, column) => {
    let sum = 0;
    for (let index = 0; index < response.length; index += 1) sum += columns[row][index] * columns[column][index];
    return sum;
  }));
  const vector = columns.map((column) => {
    let sum = 0;
    for (let index = 0; index < response.length; index += 1) sum += column[index] * response[index];
    return sum;
  });
  for (let pivot = 0; pivot < size; pivot += 1) {
    let best = pivot;
    for (let row = pivot + 1; row < size; row += 1) {
      if (Math.abs(matrix[row][pivot]) > Math.abs(matrix[best][pivot])) best = row;
    }
    if (Math.abs(matrix[best][pivot]) < 1e-12) return null;
    [matrix[pivot], matrix[best]] = [matrix[best], matrix[pivot]];
    [vector[pivot], vector[best]] = [vector[best], vector[pivot]];
    for (let row = pivot + 1; row < size; row += 1) {
      const factor = matrix[row][pivot] / matrix[pivot][pivot];
      for (let column = pivot; column < size; column += 1) matrix[row][column] -= factor * matrix[pivot][column];
      vector[row] -= factor * vector[pivot];
    }
  }
  const solution = new Array(size).fill(0);
  for (let row = size - 1; row >= 0; row -= 1) {
    let sum = vector[row];
    for (let column = row + 1; column < size; column += 1) sum -= matrix[row][column] * solution[column];
    solution[row] = sum / matrix[row][row];
  }
  return solution;
}

const columns = regressors[0].map((_, index) => regressors.map((row) => row[index]));
const offsetCoefficientByUnit = new Array(units.length).fill(null);
const timeShifts = [];
const slopeChanges = [];
for (const [unitIndex, unit] of units.entries()) {
  const response = unit.values.map((value, index) => value - pooledMean[index]);
  const solution = solveNormalEquations(columns, response);
  if (solution === null) continue;
  offsetCoefficientByUnit[unitIndex] = solution[0];
  timeShifts.push(solution[1]);
  slopeChanges.push(solution[2]);
}
const offsets = offsetCoefficientByUnit.filter((value) => value !== null);
const meanOf = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const sdOf = (values) => {
  const mean = meanOf(values);
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
};
const empiricalShape = {
  method: "ordinary least squares per curve on [1, -dmean/dt, (t - t_inflection) * dmean/dt]",
  curveCount: offsets.length,
  pooledMeanCurveSha256: createHash("sha256").update(pooledMean.map((value) => value.toFixed(12)).join(",")).digest("hex"),
  offsetSd: sdOf(offsets),
  timeShiftSdHours: sdOf(timeShifts),
  slopeRelativeSd: sdOf(slopeChanges),
  note: "Descriptive spread of a first-order shape decomposition, not an estimate of any batch-effect model.",
};

// ---- Repeated calibration study on real curves -----------------------------------
const rng = createRandom(ROOT_SEED);
function shuffleInPlace(items) {
  for (let index = items.length - 1; index > 0; index -= 1) {
    const selected = Math.floor(rng.next() * (index + 1));
    [items[index], items[selected]] = [items[selected], items[index]];
  }
  return items;
}
const meanCurveOf = (indices) => times.map((_, timeIndex) => indices.reduce((sum, unitIndex) => sum + units[unitIndex].values[timeIndex], 0) / indices.length);
const maximumAbsoluteDeviation = (values, meanCurve) => {
  let maximum = 0;
  for (let index = 0; index < values.length; index += 1) {
    const magnitude = Math.abs(values[index] - meanCurve[index]);
    if (magnitude > maximum) maximum = magnitude;
  }
  return maximum;
};

const FIT_UNITS = 4;
const configurations = LEVELS.map((level) => {
  const calibrationUnits = requiredCalibrationUnits(level);
  const testUnits = Math.min(testCurveCount, units.length - FIT_UNITS - calibrationUnits);
  if (testUnits < 1) throw new Error(`Not enough curves for the ${level} configuration.`);
  return { level, fitUnits: FIT_UNITS, calibrationUnits, testUnits };
});

const indexPool = units.map((_, index) => index);
const results = configurations.map(({ level, fitUnits, calibrationUnits, testUnits }) => {
  const oneBasedOrderStatistic = conformalOrderStatistic(level, calibrationUnits);
  const conditionalCoverages = [];
  const radii = [];
  let coveredTotal = 0;
  let pairTotal = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const shuffled = shuffleInPlace([...indexPool]);
    const fitIndices = shuffled.slice(0, fitUnits);
    const calibrationIndices = shuffled.slice(fitUnits, fitUnits + calibrationUnits);
    const testIndices = shuffled.slice(fitUnits + calibrationUnits, fitUnits + calibrationUnits + testUnits);
    const meanCurve = meanCurveOf(fitIndices);
    const scores = calibrationIndices
      .map((unitIndex) => maximumAbsoluteDeviation(units[unitIndex].values, meanCurve))
      .sort((left, right) => left - right);
    const radius = scores[oneBasedOrderStatistic - 1];
    radii.push(radius);
    let covered = 0;
    for (const unitIndex of testIndices) {
      if (maximumAbsoluteDeviation(units[unitIndex].values, meanCurve) <= radius) covered += 1;
    }
    coveredTotal += covered;
    pairTotal += testIndices.length;
    conditionalCoverages.push(covered / testIndices.length);
  }
  const sortedConditional = [...conditionalCoverages].sort((left, right) => left - right);
  const sortedRadii = [...radii].sort((left, right) => left - right);
  const conditionalMean = meanOf(conditionalCoverages);
  const conditionalSd = sdOf(conditionalCoverages);
  const standardError = conditionalSd / Math.sqrt(replicates);
  const z = 1.959963984540054;
  const naive = wilsonInterval(coveredTotal, pairTotal);
  const reference = betaReference(oneBasedOrderStatistic, calibrationUnits + 1 - oneBasedOrderStatistic);
  const threshold = Math.max(0, level - 0.05);
  return {
    level,
    fitUnits,
    calibrationUnits,
    testUnits,
    oneBasedOrderStatistic,
    achievedMarginalLevel: oneBasedOrderStatistic / (calibrationUnits + 1),
    replicates,
    marginal: {
      covered: coveredTotal,
      total: pairTotal,
      coverage: coveredTotal / pairTotal,
      standardError,
      interval95: {
        lower: Math.max(0, conditionalMean - z * standardError),
        upper: Math.min(1, conditionalMean + z * standardError),
      },
      intervalScope: "curve_role_assignment_across_the_bundled_curves",
      futureOnlyInterval95: naive,
      note: "Standard error is taken across replicate role assignments, because test curves sharing one calibration set are correlated.",
    },
    conditional: {
      mean: conditionalMean,
      standardDeviation: conditionalSd,
      minimum: sortedConditional[0],
      maximum: sortedConditional[sortedConditional.length - 1],
      quantiles: Object.fromEntries([0.05, 0.25, 0.5, 0.75, 0.95]
        .map((probability) => [String(probability), sortedQuantile(sortedConditional, probability)])),
      probabilityAtOrBelowThreshold: conditionalCoverages.filter((value) => value <= threshold).length / conditionalCoverages.length,
      threshold,
      intervalScope: "one_realised_radius",
    },
    radius: {
      mean: meanOf(radii),
      standardDeviation: sdOf(radii),
      quantiles: Object.fromEntries([0.05, 0.25, 0.5, 0.75, 0.95]
        .map((probability) => [String(probability), sortedQuantile(sortedRadii, probability)])),
    },
    betaReference: reference,
    nominalReached: conditionalMean + z * standardError >= level,
  };
});

// ---- Representativeness of the bundled 12-curve subset ---------------------------
// The application calibrates its 80% band on 8 training curves of Cond00003 and holds
// 4 of them out for calibration. This block asks whether a radius obtained that way still
// covers a future curve drawn from the wider Cond00003 population, using the 300 curves
// that the application does not ship. The control is the population-sampled configuration
// above: if that reaches nominal and this does not, the shortfall is a selection effect in
// the bundled subset, not an algorithm defect.
const BUNDLED_LABELS = new Set(Array.from({ length: 12 }, (_, index) => `Curve${String(index + 25).padStart(5, "0")}`));
const bundledIndices = units
  .map((unit, index) => ({ label: unit.independentUnitId.split("|")[0], index }))
  .filter(({ label }) => BUNDLED_LABELS.has(label))
  .map(({ index }) => index);
const outsideIndices = indexPool.filter((index) => !bundledIndices.includes(index));
let representativeness = null;
if (bundledIndices.length === 12 && outsideIndices.length > 0) {
  const oneBasedOrderStatistic = conformalOrderStatistic(0.8, 4);
  const insideIndices = bundledIndices;
  const conditionalCoverages = [];
  const radii = [];
  const covered = { inside: 0, insideTotal: 0, outside: 0, outsideTotal: 0 };
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const shuffledBundled = shuffleInPlace([...insideIndices]);
    const meanCurve = meanCurveOf(shuffledBundled.slice(0, 4));
    const scores = shuffledBundled.slice(4, 8)
      .map((unitIndex) => maximumAbsoluteDeviation(units[unitIndex].values, meanCurve))
      .sort((left, right) => left - right);
    const radius = scores[oneBasedOrderStatistic - 1];
    radii.push(radius);
    // Test pool A: the remaining bundled curves, i.e. the same block as the calibration set.
    let insideCovered = 0;
    for (const unitIndex of shuffledBundled.slice(8)) {
      if (maximumAbsoluteDeviation(units[unitIndex].values, meanCurve) <= radius) insideCovered += 1;
    }
    covered.inside += insideCovered;
    covered.insideTotal += shuffledBundled.slice(8).length;
    // Test pool B: every Cond00003 curve outside the bundled block.
    let outsideCovered = 0;
    for (const unitIndex of outsideIndices) {
      if (maximumAbsoluteDeviation(units[unitIndex].values, meanCurve) <= radius) outsideCovered += 1;
    }
    covered.outside += outsideCovered;
    covered.outsideTotal += outsideIndices.length;
    conditionalCoverages.push(outsideCovered / outsideIndices.length);
  }
  const sortedConditional = [...conditionalCoverages].sort((left, right) => left - right);
  const sortedRadii = [...radii].sort((left, right) => left - right);
  const conditionalMean = meanOf(conditionalCoverages);
  const conditionalSd = sdOf(conditionalCoverages);
  const standardError = conditionalSd / Math.sqrt(replicates);
  const z = 1.959963984540054;
  representativeness = {
    level: 0.8,
    bundledCurveCount: bundledIndices.length,
    fitUnits: 4,
    calibrationUnits: 4,
    replicates,
    insideBundledBlock: {
      coverage: covered.inside / covered.insideTotal,
      pairs: covered.insideTotal,
      testUnits: bundledIndices.length - 8,
      interpretation: "The same block as the calibration curves: this is the population the band is actually exchangeable with.",
    },
    outsideBundledBlock: {
      coverage: covered.outside / covered.outsideTotal,
      pairs: covered.outsideTotal,
      testUnits: outsideIndices.length,
      standardError,
      interval95: {
        lower: Math.max(0, conditionalMean - z * standardError),
        upper: Math.min(1, conditionalMean + z * standardError),
      },
      conditional: {
        mean: conditionalMean,
        standardDeviation: conditionalSd,
        quantiles: Object.fromEntries([0.05, 0.5, 0.95]
          .map((probability) => [String(probability), sortedQuantile(sortedConditional, probability)])),
      },
      interpretation: "The wider condition: same condition ID and same round, but outside the bundled block.",
    },
    radius: {
      mean: meanOf(radii),
      standardDeviation: sdOf(radii),
      quantiles: Object.fromEntries([0.05, 0.5, 0.95]
        .map((probability) => [String(probability), sortedQuantile(sortedRadii, probability)])),
    },
    nominalReachedOutside: conditionalMean + z * standardError >= 0.8,
    note: "The control is the 0.8 configuration above, which samples the same 4 + 4 split from the whole population instead of the bundled twelve. If the control reaches nominal and the outside block does not, the shortfall is a selection effect in the bundled subset rather than an algorithm defect.",
  };
}

// ---- Label-adjacency diagnostic ---------------------------------------------------
// The source workbook carries no well or plate identifier, so batch structure cannot be
// read directly. Curve labels are sequential assay numbers, so if assays were read
// plate-by-plate then neighbouring labels should be more similar than distant ones.
// This tests the proxy, not the physical layout: a flat curve here does not prove there
// are no batches, and a rising curve does not identify them.
const labelOrder = units
  .map((unit, index) => ({ index, label: Number(unit.independentUnitId.split("|")[0].replace(/[^0-9]/g, "")) }))
  .filter(({ index }) => offsetCoefficientByUnit[index] !== null)
  .sort((left, right) => left.label - right.label);
const offsetByPosition = new Map();
for (const [position, { index }] of labelOrder.entries()) offsetByPosition.set(position, offsetCoefficientByUnit[index]);
const distanceBuckets = [
  { label: "1", minimum: 1, maximum: 1 },
  { label: "2-3", minimum: 2, maximum: 3 },
  { label: "4-7", minimum: 4, maximum: 7 },
  { label: "8-15", minimum: 8, maximum: 15 },
  { label: "16-31", minimum: 16, maximum: 31 },
  { label: "32+", minimum: 32, maximum: Number.POSITIVE_INFINITY },
];
const adjacency = distanceBuckets.map(({ label, minimum, maximum }) => {
  let sum = 0;
  let count = 0;
  for (let left = 0; left < labelOrder.length; left += 1) {
    for (let right = left + minimum; right <= Math.min(left + maximum, labelOrder.length - 1); right += 1) {
      sum += Math.abs(offsetByPosition.get(left) - offsetByPosition.get(right));
      count += 1;
    }
  }
  return { labelDistance: label, pairCount: count, meanAbsoluteOffsetDifference: count > 0 ? sum / count : null };
});
let overallSum = 0;
let overallCount = 0;
for (let left = 0; left < labelOrder.length; left += 1) {
  for (let right = left + 1; right < labelOrder.length; right += 1) {
    overallSum += Math.abs(offsetByPosition.get(left) - offsetByPosition.get(right));
    overallCount += 1;
  }
}
const labelAdjacency = {
  method: "mean absolute difference of the per-curve offset coefficient against sequential label distance",
  curveCount: labelOrder.length,
  overallMeanAbsoluteOffsetDifference: overallCount > 0 ? overallSum / overallCount : null,
  buckets: adjacency,
  reading: "A clear rise from distance 1 to 32+ means neighbouring assay numbers share a level shift, which is consistent with plate-by-plate reading. A flat series means label order carries no detectable level structure.",
};

// ---- Selection lever: contiguous twelve versus stratified twelve ------------------
// The bundled subset is a contiguous run of assay numbers. This block asks whether the
// coverage shortfall is a property of the subset's *size* or of its *selection*: a stratified
// twelve of the same size, spread across the deviation ranking, is compared against it on the
// same test pool. If only the selection matters, the fix costs no new data.
const deviationFromPooledMean = units.map((unit) => maximumAbsoluteDeviation(unit.values, pooledMean));
const rankedByDeviation = units
  .map((unit, index) => ({ index, deviation: deviationFromPooledMean[index] }))
  .sort((left, right) => left.deviation - right.deviation || left.index - right.index);
const stratifiedIndices = Array.from({ length: 12 }, (_, position) => {
  const target = Math.round(((position + 0.5) * rankedByDeviation.length) / 12 - 0.5);
  return rankedByDeviation[Math.min(rankedByDeviation.length - 1, Math.max(0, target))].index;
});
function selectionStudy(selectedIndices) {
  const testIndices = indexPool.filter((index) => !selectedIndices.includes(index));
  const conditional = [];
  const radii = [];
  let coveredOutside = 0;
  let pairsOutside = 0;
  let coveredInside = 0;
  let pairsInside = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const shuffled = shuffleInPlace([...selectedIndices]);
    const meanCurve = meanCurveOf(shuffled.slice(0, 4));
    const scores = shuffled.slice(4, 8)
      .map((unitIndex) => maximumAbsoluteDeviation(units[unitIndex].values, meanCurve))
      .sort((left, right) => left - right);
    const radius = scores[conformalOrderStatistic(0.8, 4) - 1];
    radii.push(radius);
    let outside = 0;
    for (const unitIndex of testIndices) {
      if (maximumAbsoluteDeviation(units[unitIndex].values, meanCurve) <= radius) outside += 1;
    }
    coveredOutside += outside;
    pairsOutside += testIndices.length;
    conditional.push(outside / testIndices.length);
    for (const unitIndex of shuffled.slice(8)) {
      if (maximumAbsoluteDeviation(units[unitIndex].values, meanCurve) <= radius) coveredInside += 1;
      pairsInside += 1;
    }
  }
  const standardError = sdOf(conditional) / Math.sqrt(replicates);
  const z = 1.959963984540054;
  const sortedRadii = [...radii].sort((left, right) => left - right);
  return {
    level: 0.8,
    selectedCount: selectedIndices.length,
    testCurveCount: testIndices.length,
    coverageOfOtherCurves: coveredOutside / pairsOutside,
    standardError,
    interval95: {
      lower: Math.max(0, meanOf(conditional) - z * standardError),
      upper: Math.min(1, meanOf(conditional) + z * standardError),
    },
    coverageOfOwnBlock: pairsInside > 0 ? coveredInside / pairsInside : null,
    radius: {
      mean: meanOf(radii),
      standardDeviation: sdOf(radii),
      quantiles: Object.fromEntries([0.05, 0.5, 0.95]
        .map((probability) => [String(probability), sortedQuantile(sortedRadii, probability)])),
    },
  };
}
const selection = bundledIndices.length === 12
  ? {
    note: "Both selections use twelve curves, the same 4 + 4 fit/calibration split, and the same nominal level. Only the choice of curves differs.",
    contiguous: {
      labels: bundledIndices.map((index) => units[index].independentUnitId),
      deviationRange: bundledIndices.map((index) => deviationFromPooledMean[index]),
      ...selectionStudy(bundledIndices),
    },
    stratified: {
      labels: stratifiedIndices.map((index) => units[index].independentUnitId),
      deviationRange: stratifiedIndices.map((index) => deviationFromPooledMean[index]),
      ...selectionStudy(stratifiedIndices),
    },
  }
  : null;

// ---- Band shape: simultaneous over 44 points versus pointwise ----------------------
// The band is simultaneous over the whole trajectory, so its radius is the maximum over 44
// time points. This block reports what a pointwise 80% band would cost instead, which is the
// precision the simultaneous requirement consumes. It changes the claim, not the data.
const bandShapeReplicates = Math.min(replicates, 600);
const simultaneousRadii = [];
const pointwiseRadiiByTime = times.map(() => []);
let simultaneousCovered = 0;
let simultaneousPairs = 0;
let pointwiseCovered = 0;
let pointwisePairs = 0;
for (let replicate = 0; replicate < bandShapeReplicates; replicate += 1) {
  const shuffled = shuffleInPlace([...indexPool]);
  const meanCurve = meanCurveOf(shuffled.slice(0, 4));
  const calibrationIndices = shuffled.slice(4, 8);
  const testIndices = shuffled.slice(8, 8 + Math.min(testCurveCount, indexPool.length - 8));
  const calibrationResiduals = calibrationIndices
    .map((unitIndex) => units[unitIndex].values.map((value, timeIndex) => Math.abs(value - meanCurve[timeIndex])));
  const simultaneous = Math.max(...calibrationResiduals.map((row) => Math.max(...row)));
  simultaneousRadii.push(simultaneous);
  const pointwise = times.map((_, timeIndex) => {
    const column = calibrationResiduals.map((row) => row[timeIndex]).sort((left, right) => left - right);
    return column[conformalOrderStatistic(0.8, column.length) - 1];
  });
  pointwise.forEach((radius, timeIndex) => pointwiseRadiiByTime[timeIndex].push(radius));
  for (const unitIndex of testIndices) {
    const residuals = units[unitIndex].values.map((value, timeIndex) => Math.abs(value - meanCurve[timeIndex]));
    if (Math.max(...residuals) <= simultaneous) simultaneousCovered += 1;
    simultaneousPairs += 1;
    for (let timeIndex = 0; timeIndex < residuals.length; timeIndex += 1) {
      if (residuals[timeIndex] <= pointwise[timeIndex]) pointwiseCovered += 1;
      pointwisePairs += 1;
    }
  }
}
const pointwiseMeanByTime = pointwiseRadiiByTime.map((values) => meanOf(values));

// ---- Time-weighted simultaneous band -----------------------------------------------
// A constant radius is not required: any fixed weight profile w(t) gives the score
// max_t |y_t - mean_t| / w_t and the band mean_t +/- q * w_t, with the same simultaneous
// guarantee. The profile below is derived from the mean curve alone (its slope and its level
// above baseline, combined geometrically), so it is fixed before any calibration score is
// seen. This measures whether a shaped band is narrower than a constant one at the same level.
function weightProfile(meanCurve) {
  const count = meanCurve.length;
  const slope = meanCurve.map((_, index) => {
    if (index === 0) return Math.abs((meanCurve[1] - meanCurve[0]) / (times[1] - times[0]));
    if (index === count - 1) {
      return Math.abs((meanCurve[count - 1] - meanCurve[count - 2]) / (times[count - 1] - times[count - 2]));
    }
    return Math.abs((meanCurve[index + 1] - meanCurve[index - 1]) / (times[index + 1] - times[index - 1]));
  });
  const slopeMax = Math.max(...slope) || 1;
  const low = Math.min(...meanCurve);
  const span = (Math.max(...meanCurve) - low) || 1;
  return meanCurve.map((value, index) => {
    const normalizedSlope = Math.max(slope[index] / slopeMax, 0.02);
    const normalizedLevel = Math.max((value - low) / span, 0.02);
    return Math.sqrt(normalizedSlope * normalizedLevel);
  });
}
const weightedWidths = [];
const weightedPointwiseHits = times.map(() => 0);
const weightedPointwiseTotals = times.map(() => 0);
let weightedSimultaneousCovered = 0;
let weightedSimultaneousPairs = 0;
for (let replicate = 0; replicate < bandShapeReplicates; replicate += 1) {
  const shuffled = shuffleInPlace([...indexPool]);
  const meanCurve = meanCurveOf(shuffled.slice(0, 4));
  const weights = weightProfile(meanCurve);
  const calibrationIndices = shuffled.slice(4, 8);
  const testIndices = shuffled.slice(8, 8 + Math.min(testCurveCount, indexPool.length - 8));
  const scores = calibrationIndices
    .map((unitIndex) => {
      let maximum = 0;
      for (let timeIndex = 0; timeIndex < times.length; timeIndex += 1) {
        const value = Math.abs(units[unitIndex].values[timeIndex] - meanCurve[timeIndex]) / weights[timeIndex];
        if (value > maximum) maximum = value;
      }
      return maximum;
    })
    .sort((left, right) => left - right);
  const radius = scores[conformalOrderStatistic(0.8, scores.length) - 1];
  weightedWidths.push(2 * radius * meanOf(weights));
  for (const unitIndex of testIndices) {
    let maximum = 0;
    for (let timeIndex = 0; timeIndex < times.length; timeIndex += 1) {
      const residual = Math.abs(units[unitIndex].values[timeIndex] - meanCurve[timeIndex]);
      if (residual <= radius * weights[timeIndex]) weightedPointwiseHits[timeIndex] += 1;
      weightedPointwiseTotals[timeIndex] += 1;
      const scaled = residual / weights[timeIndex];
      if (scaled > maximum) maximum = scaled;
    }
    if (maximum <= radius) weightedSimultaneousCovered += 1;
    weightedSimultaneousPairs += 1;
  }
}
const weightedPointwiseCoverage = weightedPointwiseHits.map((hits, index) => hits / weightedPointwiseTotals[index]);
const timeWeighted = {
  weightProfile: "geometric mean of normalised |d(mean)/dt| and normalised level above baseline, floored at 0.02",
  weightProfileDependsOn: "the fitted mean curve only, never on calibration scores",
  meanBandWidth: meanOf(weightedWidths),
  simultaneousCoverage: weightedSimultaneousCovered / weightedSimultaneousPairs,
  simultaneousPairs: weightedSimultaneousPairs,
  pointwiseCoverage: {
    minimum: Math.min(...weightedPointwiseCoverage),
    mean: meanOf(weightedPointwiseCoverage),
    maximum: Math.max(...weightedPointwiseCoverage),
    profile: times.map((timeHours, index) => ({ timeHours, coverage: weightedPointwiseCoverage[index] })),
  },
  widthRatioToConstant: meanOf(weightedWidths) / (2 * meanOf(simultaneousRadii)),
};

const bandShape = {
  level: 0.8,
  replicates: bandShapeReplicates,
  testCurveCount: Math.min(testCurveCount, indexPool.length - 8),
  simultaneous: {
    radius: meanOf(simultaneousRadii),
    radiusStandardDeviation: sdOf(simultaneousRadii),
    coverage: simultaneousCovered / simultaneousPairs,
    pairs: simultaneousPairs,
    claim: "the whole trajectory at once, over all time points",
  },
  pointwise: {
    meanRadius: meanOf(pointwiseMeanByTime),
    minimumRadius: Math.min(...pointwiseMeanByTime),
    maximumRadius: Math.max(...pointwiseMeanByTime),
    minimumRadiusTimeHours: times[pointwiseMeanByTime.indexOf(Math.min(...pointwiseMeanByTime))],
    maximumRadiusTimeHours: times[pointwiseMeanByTime.indexOf(Math.max(...pointwiseMeanByTime))],
    radiusProfile: times.map((timeHours, index) => ({ timeHours, radius: pointwiseMeanByTime[index] })),
    coverage: pointwiseCovered / pointwisePairs,
    pairs: pointwisePairs,
    claim: "each time point separately at the same nominal level",
  },
  widthRatioPointwiseToSimultaneous: meanOf(pointwiseMeanByTime) / meanOf(simultaneousRadii),
  timeWeighted,
  note: "The simultaneous band must hold over every time point at once, so its radius is the maximum of 44 pointwise scores. A pointwise band answers a weaker question and is much narrower; switching claims is a contract change, not an implementation change. The time-weighted variant keeps the simultaneous claim and shapes the band instead, which is also a contract change because the band is no longer a constant radius.",
};

// ---- Gap-curve sensitivity --------------------------------------------------------
// Of the 504 Cond00003 curves, 312 have all 44 points in the window and 192 are short by
// one to four points. The main study excludes those 192. This block reports how they
// differ in shape and what happens if they are scored on their available points only.
// It uses its own RNG stream so that every number above stays byte-identical.
const gapUnits = [];
const timeIndexByHour = new Map(times.map((timeHours, index) => [timeHours, index]));
for (const [unitId, grouped] of byUnit) {
  if (grouped.map((row) => row.timeHours).join(",") === commonSupportKey) continue;
  const points = new Array(times.length).fill(null);
  for (const row of grouped) {
    const index = timeIndexByHour.get(row.timeHours);
    if (index !== undefined) points[index] = row.value;
  }
  gapUnits.push({ independentUnitId: unitId, points, available: points.map((value, index) => value === null ? -1 : index).filter((index) => index >= 0) });
}
gapUnits.sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));

const coefficientSummary = (values) => values.length === 0 ? null : ({
  count: values.length,
  mean: meanOf(values),
  standardDeviation: sdOf(values),
  quantiles: Object.fromEntries([0.05, 0.5, 0.95]
    .map((probability) => [String(probability), sortedQuantile([...values].sort((a, b) => a - b), probability)])),
});

const gapCoefficients = { offset: [], timeShift: [], slope: [] };
const skippedGapCoefficients = [];
for (const unit of gapUnits) {
  const regressorRows = unit.available.map((index) => regressors[index]);
  const columns = regressorRows[0].map((_, position) => regressorRows.map((row) => row[position]));
  const response = unit.available.map((index) => unit.points[index] - pooledMean[index]);
  const solution = solveNormalEquations(columns, response);
  if (solution === null) {
    skippedGapCoefficients.push(unit.independentUnitId);
    continue;
  }
  gapCoefficients.offset.push(solution[0]);
  gapCoefficients.timeShift.push(solution[1]);
  gapCoefficients.slope.push(solution[2]);
}

const gapRng = createRandom(ROOT_SEED + 1);
function gapShuffle(items) {
  for (let index = items.length - 1; index > 0; index -= 1) {
    const selected = Math.floor(gapRng.next() * (index + 1));
    [items[index], items[selected]] = [items[selected], items[index]];
  }
  return items;
}
const gapScore = (points, availableIndices, meanCurve) => {
  let maximum = 0;
  for (const index of availableIndices) {
    const magnitude = Math.abs(points[index] - meanCurve[index]);
    if (magnitude > maximum) maximum = magnitude;
  }
  return maximum;
};
const gapReplicates = Math.min(replicates, 1_000);
const gapTestCount = Math.min(60, units.length - 8);
const gapOrderStatistic = conformalOrderStatistic(0.8, 4);
let gapCovered = 0;
let gapTotal = 0;
let completeCovered = 0;
let completeTotal = 0;
const gapRadii = [];
for (let replicate = 0; replicate < gapReplicates; replicate += 1) {
  const shuffled = gapShuffle([...indexPool]);
  const meanCurve = meanCurveOf(shuffled.slice(0, 4));
  const scores = shuffled.slice(4, 8)
    .map((unitIndex) => maximumAbsoluteDeviation(units[unitIndex].values, meanCurve))
    .sort((left, right) => left - right);
  const radius = scores[gapOrderStatistic - 1];
  gapRadii.push(radius);
  for (const unitIndex of shuffled.slice(8, 8 + gapTestCount)) {
    if (maximumAbsoluteDeviation(units[unitIndex].values, meanCurve) <= radius) completeCovered += 1;
    completeTotal += 1;
  }
  for (const unit of gapUnits) {
    if (gapScore(unit.points, unit.available, meanCurve) <= radius) gapCovered += 1;
    gapTotal += 1;
  }
}

const gapCurveSensitivity = {
  level: 0.8,
  replicates: gapReplicates,
  gapCurveCount: gapUnits.length,
  excludedCurveCount: byUnit.size - units.length,
  observationCountByCurve: Object.fromEntries(
    [...new Set(gapUnits.map((unit) => unit.available.length))].sort((a, b) => a - b)
      .map((count) => [String(count), gapUnits.filter((unit) => unit.available.length === count).length]),
  ),
  shapeComparison: {
    method: "same OLS decomposition as the main study, fitted on each gap curve's available points",
    complete: {
      offset: coefficientSummary(offsets),
      timeShift: coefficientSummary(timeShifts),
      slope: coefficientSummary(slopeChanges),
    },
    gap: {
      offset: coefficientSummary(gapCoefficients.offset),
      timeShift: coefficientSummary(gapCoefficients.timeShift),
      slope: coefficientSummary(gapCoefficients.slope),
    },
    skippedCurveCount: skippedGapCoefficients.length,
  },
  coverage: {
    completeCurves: {
      coverage: completeTotal > 0 ? completeCovered / completeTotal : null,
      pairs: completeTotal,
      scope: "in_pool_random_split_same_batch_DEVELOPMENT_ALREADY_VIEWED",
    },
    gapCurvesScoredOnAvailablePoints: {
      coverage: gapTotal > 0 ? gapCovered / gapTotal : null,
      pairs: gapTotal,
      scope: "in_pool_random_split_same_batch_DEVELOPMENT_ALREADY_VIEWED_missing_points_scored_as_available",
    },
    radius: {
      mean: meanOf(gapRadii),
      standardDeviation: sdOf(gapRadii),
    },
  },
  note:
    "The radius is calibrated only on the 312 complete curves. Gap curves are never used to fit or calibrate; "
    + "they are scored with the maximum absolute residual over their available points, so a shorter series has "
    + "fewer chances to exceed the radius. This is an in-pool, same-batch diagnostic on DEVELOPMENT_ALREADY_VIEWED "
    + "curves, not a holdout or a coverage promise for a new batch.",
};

const report = {
  schemaVersion: "1.0.0",
  kind: "ecolab.conformal-marginal-coverage",
  generatedFrom: { study: "conformal-marginal-coverage", createdAt: "2026-12-09T00:00:00.000Z" },
  rootSeed: ROOT_SEED,
  dataset: {
    id: dataset.metadata?.datasetId ?? "figshare-cond00003-replicates-v1",
    conditionId: dataset.metadata?.conditionId ?? null,
    path: DATASET_PATH,
    sha256: datasetSha256,
    curveCount: units.length,
    excludedCurveCount: byUnit.size - units.length,
    completeCurveCount: completeCount,
    timePointCount: times.length,
    timeWindowHours: [times[0], times[times.length - 1]],
  },
  exchangeability: {
    label: "same_round_same_condition_diagnostic",
    caveats: [
      "Every admitted curve is BW25113 Cond00003 from Figshare Round01, so this measures exchangeability within one round and one condition.",
      "It is not an independent biological batch, not an independent laboratory, and not external validation.",
      "Curves are re-used across replicates, so replicate role assignments are not independent; the reported standard error is therefore a slight under-estimate.",
      "The prediction branch is fixed to the training-mean model, which the pipeline selects on this data; the band is not evaluated for the parameterised branches.",
    ],
  },
  empiricalShape,
  configurations: results,
  representativeness,
  selection,
  bandShape,
  labelAdjacency,
  gapCurveSensitivity,
  interpretation: [
    "Marginal coverage is the only quantity split conformal guarantees; it must be read against the nominal level with its cluster-robust interval.",
    "Conditional coverage describes one realised radius and follows Beta(q, n + 1 - q) under exchangeability; it does not concentrate for any finite calibration count.",
    "A point estimate below nominal with an interval that contains nominal is not evidence of under-coverage; it is the expected behaviour of a single calibration draw.",
  ],
};

await mkdir(dirname(jsonPath), { recursive: true });
await writeFile(jsonPath, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify({
  output: slashPath(relative(rootPath, jsonPath)),
  dataset: report.dataset,
  empiricalShape: {
    offsetSd: empiricalShape.offsetSd,
    timeShiftSdHours: empiricalShape.timeShiftSdHours,
    slopeRelativeSd: empiricalShape.slopeRelativeSd,
  },
  configurations: results.map(({ level, fitUnits, calibrationUnits, testUnits, marginal, conditional, radius, nominalReached }) => ({
    level, fitUnits, calibrationUnits, testUnits,
    marginalCoverage: marginal.coverage,
    marginalInterval95: marginal.interval95,
    nominalReached,
    conditionalSd: conditional.standardDeviation,
    conditionalQuantile05: conditional.quantiles["0.05"],
    radiusMean: radius.mean,
    radiusSd: radius.standardDeviation,
  })),
}, null, 2));
