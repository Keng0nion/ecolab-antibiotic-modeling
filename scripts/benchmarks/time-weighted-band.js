import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createRandom } from "../../src/analysis/random.js";
import { assertKnownOptions, resolveFileOption } from "../lib/release-utils.js";
import { conformalOrderStatistic, wilsonInterval } from "./lib/prediction-coverage.js";
import { weightsFor } from "./lib/time-weighted-band.js";

// Time-weighted prediction band, evaluation only.
//
// Implements the protocol pre-registered in docs/coverage-change-design.md,
// section "方案一的样本外判定：预注册评估协议". It does not touch the analysis
// engine and does not change any shipped band. It answers one question: at the
// same simultaneous coverage, is a band whose width follows the mean curve's
// own slope and height narrower than the constant band?
//
// The weight reads only the fitted mean curve, never a calibration score. That
// is the condition under which the split-conformal exchangeability argument
// survives, and it is why the sensitivity arm varies epsilon alone.
//
// What this cannot answer: C narrows the band inside one exchangeable
// assumption. It does not repair cross-batch or cross-medium failure; those are
// properties of the assumption, not of the width.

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
const replicates = Number(optionValue("--replicates") ?? 2_000);
if (!Number.isInteger(replicates) || replicates < 2) throw new Error("--replicates must be an integer of at least two.");
const jsonPath = resolveFileOption(args, "--json-out", "data/derived/time-weighted-band.json", rootPath);

const PANEL_PATH = "validation/datasets/figshare-cross-condition-panel-v1/figshare-cross-condition-panel-v1.json";
const CROSS_ROUND_PATH = "validation/datasets/figshare-cond00007-cross-round-v1/figshare-cond00007-cross-round-v1.json";
const ROOT_SEED = 20261220;
const LEVEL = 0.8;
const FIT_UNITS = 4;
const CALIBRATION_UNITS = 4;
const EPSILON = 0.02;
const EPSILON_SENSITIVITY = [0.01, 0.02, 0.05];
const ORDER_STATISTIC = conformalOrderStatistic(LEVEL, CALIBRATION_UNITS);
const EXACT_TARGET = ORDER_STATISTIC / (CALIBRATION_UNITS + 1);
const Z = 1.959963984540054;

const meanOf = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const sdOf = (values) => {
  const mean = meanOf(values);
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
};

/** Read one dataset into units that share the modal 44-point support. */
async function loadUnits(path) {
  const text = await readFile(resolve(rootPath, path), "utf8");
  const dataset = JSON.parse(text);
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
  const [commonSupport] = [...supportCounts].sort((left, right) => right[1] - left[1])[0];
  const times = commonSupport.split(",").map(Number);
  const units = [];
  for (const [independentUnitId, rows] of byUnit) {
    if (rows.map((row) => row.timeHours).join(",") !== commonSupport) continue;
    const ordered = [...rows].sort((left, right) => left.timeHours - right.timeHours);
    units.push({
      independentUnitId,
      conditionId: ordered[0].conditionId ?? null,
      roundId: ordered[0].roundId ?? null,
      values: ordered.map((row) => row.value),
    });
  }
  units.sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));
  return {
    datasetSha256: createHash("sha256").update(text).digest("hex"),
    datasetId: dataset.metadata?.datasetId ?? null,
    times,
    units,
  };
}

const panel = await loadUnits(PANEL_PATH);
const crossRound = await loadUnits(CROSS_ROUND_PATH);
if (panel.times.length !== crossRound.times.length) throw new Error("The two datasets must share one time support.");
const TIME_POINTS = panel.times.length;

function meanCurveOf(units) {
  const curve = new Array(TIME_POINTS).fill(0);
  for (const unit of units) {
    for (let index = 0; index < TIME_POINTS; index += 1) curve[index] += unit.values[index];
  }
  for (let index = 0; index < TIME_POINTS; index += 1) curve[index] /= units.length;
  return curve;
}

const deviationsOf = (units, meanCurve) =>
  units.map((unit) => unit.values.map((value, index) => Math.abs(value - meanCurve[index])));

const maxRatio = (deviations, weights) => {
  let maximum = 0;
  for (let index = 0; index < deviations.length; index += 1) {
    const ratio = deviations[index] / weights[index];
    if (ratio > maximum) maximum = ratio;
  }
  return maximum;
};

const rng = createRandom(ROOT_SEED);
function shuffle(items) {
  for (let index = items.length - 1; index > 0; index -= 1) {
    const selected = Math.floor(rng.next() * (index + 1));
    [items[index], items[selected]] = [items[selected], items[index]];
  }
  return items;
}

/**
 * One replicate. `groups` is a list of { fitPool, testUnits }: fit and
 * calibration are drawn from fitPool, coverage is measured on testUnits.
 * Splitting per group keeps the Round02 panel condition-conditional instead of
 * pooling 24 conditions into one band.
 */
function runReplicate(groups, epsilons) {
  const acc = new Map(epsilons.map((epsilon) => [epsilon, {
    covered: 0,
    total: 0,
    weightedWidth: 0,
    constantWidth: 0,
    groups: 0,
    radii: 0,
    pointHits: new Array(TIME_POINTS).fill(0),
    constantPointHits: new Array(TIME_POINTS).fill(0),
    floorPoints: 0,
    floorHits: 0,
    floorSlots: 0,
    constantCovered: 0,
  }]));
  for (const group of groups) {
    const shuffled = shuffle([...group.fitPool]);
    const fit = shuffled.slice(0, FIT_UNITS);
    const calibration = shuffled.slice(FIT_UNITS, FIT_UNITS + CALIBRATION_UNITS);
    // When the group does not name its own test units, the rest of the pool is
    // the test set. That keeps fit, calibration and test disjoint, which is the
    // whole point of a split-conformal measurement.
    const testUnits = group.testUnits ?? shuffled.slice(FIT_UNITS + CALIBRATION_UNITS);
    const meanCurve = meanCurveOf(fit);
    const calibrationDeviations = deviationsOf(calibration, meanCurve);
    const testDeviations = deviationsOf(testUnits, meanCurve);
    for (const epsilon of epsilons) {
      const weights = weightsFor(meanCurve, epsilon);
      const scores = calibrationDeviations.map((deviations) => maxRatio(deviations, weights))
        .sort((left, right) => left - right);
      const radius = scores[ORDER_STATISTIC - 1];
      const constantScores = calibrationDeviations
        .map((deviations) => Math.max(...deviations))
        .sort((left, right) => left - right);
      const constantRadius = constantScores[ORDER_STATISTIC - 1];
      const entry = acc.get(epsilon);
      entry.weightedWidth += 2 * radius * meanOf(weights);
      entry.constantWidth += 2 * constantRadius;
      entry.groups += 1;
      entry.radii += radius;
      const floorIndexes = [];
      for (let index = 0; index < TIME_POINTS; index += 1) {
        if (weights[index] <= epsilon * (1 + 1e-12)) floorIndexes.push(index);
      }
      entry.floorPoints += floorIndexes.length;
      entry.floorSlots += floorIndexes.length * testUnits.length;
      for (const deviations of testDeviations) {
        entry.total += 1;
        if (maxRatio(deviations, weights) <= radius) entry.covered += 1;
        if (Math.max(...deviations) <= constantRadius) entry.constantCovered += 1;
        for (let index = 0; index < TIME_POINTS; index += 1) {
          if (deviations[index] <= radius * weights[index]) {
            entry.pointHits[index] += 1;
            if (weights[index] <= epsilon * (1 + 1e-12)) entry.floorHits += 1;
          }
          if (deviations[index] <= constantRadius) entry.constantPointHits[index] += 1;
        }
      }
    }
  }
  return acc;
}

function measure(name, scope, groups, { epsilons = [EPSILON] } = {}) {
  const conditional = new Map(epsilons.map((epsilon) => [epsilon, []]));
  const constantConditional = [];
  const widths = new Map(epsilons.map((epsilon) => [epsilon, { weighted: [], constant: [] }]));
  const pointCoverage = new Array(TIME_POINTS).fill(0);
  const constantPointCoverage = new Array(TIME_POINTS).fill(0);
  const radii = [];
  const floorFractions = [];
  const floorCoverages = [];
  let units = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    const acc = runReplicate(groups, epsilons);
    for (const epsilon of epsilons) {
      const entry = acc.get(epsilon);
      conditional.get(epsilon).push(entry.covered / entry.total);
      widths.get(epsilon).weighted.push(entry.weightedWidth / entry.groups);
      widths.get(epsilon).constant.push(entry.constantWidth / entry.groups);
      if (epsilon !== EPSILON) continue;
      constantConditional.push(entry.constantCovered / entry.total);
      radii.push(entry.radii / entry.groups);
      units = entry.total;
      for (let index = 0; index < TIME_POINTS; index += 1) {
        pointCoverage[index] += entry.pointHits[index] / entry.total;
        constantPointCoverage[index] += entry.constantPointHits[index] / entry.total;
      }
      floorFractions.push(entry.floorPoints / (entry.groups * TIME_POINTS));
      floorCoverages.push(entry.floorSlots > 0 ? entry.floorHits / entry.floorSlots : null);
    }
  }
  const normalise = (values) => values.map((value) => value / replicates);
  const point = normalise(pointCoverage);
  const constantPoint = normalise(constantPointCoverage);
  const primary = conditional.get(EPSILON);
  const mean = meanOf(primary);
  const standardError = sdOf(primary) / Math.sqrt(replicates);
  const epsilonSummary = {};
  for (const epsilon of epsilons) {
    const values = conditional.get(epsilon);
    const coverage = meanOf(values);
    const error = sdOf(values) / Math.sqrt(replicates);
    epsilonSummary[`epsilon_${epsilon.toFixed(2)}`] = {
      coverage,
      standardError: error,
      gapFromExactTarget: coverage - EXACT_TARGET,
      gapInStandardErrors: error > 0 ? (coverage - EXACT_TARGET) / error : null,
      bandwidthRatio: meanOf(widths.get(epsilon).weighted) / meanOf(widths.get(epsilon).constant),
    };
  }
  const covered = Math.round(mean * units);
  return {
    name,
    scope,
    replicates,
    testUnitsPerReplicate: units,
    coverage: mean,
    standardError,
    interval95: { lower: Math.max(0, mean - Z * standardError), upper: Math.min(1, mean + Z * standardError) },
    pooledPairInterval95: wilsonInterval(covered, units),
    exactTarget: EXACT_TARGET,
    gapFromExactTarget: mean - EXACT_TARGET,
    gapInStandardErrors: standardError > 0 ? (mean - EXACT_TARGET) / standardError : null,
    bandwidthRatio: epsilonSummary[`epsilon_${EPSILON.toFixed(2)}`].bandwidthRatio,
    constantBandCoverage: meanOf(constantConditional),
    radius: { mean: meanOf(radii), standardDeviation: sdOf(radii) },
    pointCoverage: {
      min: Math.min(...point),
      max: Math.max(...point),
      range: Math.max(...point) - Math.min(...point),
      constantMin: Math.min(...constantPoint),
      constantMax: Math.max(...constantPoint),
      constantRange: Math.max(...constantPoint) - Math.min(...constantPoint),
    },
    floor: {
      fractionOfPoints: meanOf(floorFractions),
      coverageAtFloorPoints: meanOf(floorCoverages.filter((value) => value !== null)),
    },
    epsilonSensitivity: epsilonSummary,
  };
}

const panelByCondition = new Map();
for (const unit of panel.units) {
  if (!panelByCondition.has(unit.conditionId)) panelByCondition.set(unit.conditionId, []);
  panelByCondition.get(unit.conditionId).push(unit);
}
const panelGroups = [...panelByCondition.entries()]
  .filter(([, units]) => units.length >= FIT_UNITS + CALIBRATION_UNITS + 1)
  .sort((left, right) => left[0].localeCompare(right[0]))
  .map(([conditionId, units]) => ({ conditionId, fitPool: units }));
if (panelGroups.length === 0) throw new Error("The Round02 panel has no condition with enough curves.");

const cond07ByRound = new Map();
for (const unit of crossRound.units) {
  if (!cond07ByRound.has(unit.roundId)) cond07ByRound.set(unit.roundId, []);
  cond07ByRound.get(unit.roundId).push(unit);
}
const round04 = [...(cond07ByRound.get("Round04") ?? [])]
  .sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));
if (round04.length < FIT_UNITS + CALIBRATION_UNITS + 1) throw new Error("Round04 has too few complete curves.");

const loroRounds = [...cond07ByRound.keys()].sort();
const loroGroups = [];
for (const heldOut of loroRounds) {
  const pool = crossRound.units.filter((unit) => unit.roundId !== heldOut);
  const test = cond07ByRound.get(heldOut);
  if (pool.length < FIT_UNITS + CALIBRATION_UNITS || test.length === 0) continue;
  loroGroups.push({ heldOut, fitPool: pool, testUnits: test });
}
if (loroGroups.length < 2) throw new Error("Leave-one-round-out needs at least two usable rounds.");

const results = [
  measure("round02_panel", "in_batch_out_of_sample_same_condition", panelGroups, { epsilons: EPSILON_SENSITIVITY }),
  measure("cond00007_round04", "within_round_out_of_sample", [{ fitPool: round04 }], { epsilons: EPSILON_SENSITIVITY }),
  measure("leave_one_round_out", "cross_round_out_of_sample", loroGroups, { epsilons: EPSILON_SENSITIVITY }),
];

const thresholds = results.map((result) => {
  const epsilonArms = Object.values(result.epsilonSensitivity);
  return {
    name: result.name,
    coverageWithinTwoStandardErrors: Math.abs(result.gapInStandardErrors ?? Infinity) <= 2,
    bandwidthRatioAtMost085: result.bandwidthRatio <= 0.85,
    pointRangeNarrowerThanConstant: result.pointCoverage.range < result.pointCoverage.constantRange,
    floorFractionAtMost025: result.floor.fractionOfPoints <= 0.25,
    floorCoverageAtLeast95PercentOfNominal: result.floor.coverageAtFloorPoints >= 0.95 * LEVEL,
    epsilonArmsAtMost090AndWithinTwoStandardErrors: epsilonArms.every((arm) =>
      arm.bandwidthRatio <= 0.90 && Math.abs(arm.gapInStandardErrors ?? Infinity) <= 2),
  };
});
for (const entry of thresholds) {
  entry.passed = Object.entries(entry)
    .filter(([key]) => key !== "name" && key !== "passed")
    .every(([, value]) => value === true);
}

const document = {
  kind: "ecolab.time-weighted-band-evaluation",
  schemaVersion: "1.0.0",
  generatedBy: "scripts/benchmarks/time-weighted-band.js",
  protocol: "docs/coverage-change-design.md",
  nodeVersion: process.version,
  replicates,
  level: LEVEL,
  calibrationUnits: CALIBRATION_UNITS,
  orderStatistic: ORDER_STATISTIC,
  exactTarget: EXACT_TARGET,
  epsilon: EPSILON,
  epsilonSensitivity: EPSILON_SENSITIVITY,
  datasets: {
    panel: {
      path: PANEL_PATH,
      sha256: panel.datasetSha256,
      units: panel.units.length,
      conditions: panelByCondition.size,
      usedConditions: panelGroups.length,
    },
    crossRound: {
      path: CROSS_ROUND_PATH,
      sha256: crossRound.datasetSha256,
      units: crossRound.units.length,
      rounds: Object.fromEntries([...cond07ByRound].map(([round, units]) => [round, units.length])),
      loroRounds,
    },
  },
  scope: "C narrows the band inside one exchangeable assumption. It does not repair cross-batch or cross-medium failure; those are properties of the assumption, not of the width.",
  results,
  thresholds,
};
await mkdir(dirname(jsonPath), { recursive: true });
await writeFile(jsonPath, `${JSON.stringify(document, null, 2)}\n`, "utf8");
console.log(`time-weighted band evaluation written to ${relative(rootPath, jsonPath)}`);
for (const result of results) {
  console.log(`${result.name}: coverage ${result.coverage.toFixed(4)} vs target ${EXACT_TARGET.toFixed(4)} (${result.gapInStandardErrors?.toFixed(2)} SE), bandwidth ratio ${result.bandwidthRatio.toFixed(3)}, point range ${result.pointCoverage.range.toFixed(4)} vs constant ${result.pointCoverage.constantRange.toFixed(4)}, floor ${(100 * result.floor.fractionOfPoints).toFixed(1)}%`);
}
for (const entry of thresholds) console.log(`${entry.name}: ${entry.passed ? "passes" : "fails"} the pre-registered thresholds`);
