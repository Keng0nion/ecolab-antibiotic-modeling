import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createRandom } from "../../src/analysis/random.js";
import { assertKnownOptions, resolveFileOption, slashPath } from "../lib/release-utils.js";
import { conformalOrderStatistic, wilsonInterval } from "./lib/prediction-coverage.js";

// Round-aware conformal variants, evaluation only.
//
// Cond00007 is the only admitted condition present in more than one round. These three
// constructions ask different questions of that data and are reported side by side:
//
//  - leaveOneRoundOut: calibrate on the other rounds, test on the held-out round;
//  - mondrian: calibrate and test inside one round, i.e. condition on the round category;
//  - weighted: calibrate on the other rounds with importance weights derived from a
//    covariate (22 h OD), an exploratory covariate-shift variant.
//
// None of these enters the analysis engine. Estimated weights do not inherit the exact
// finite-sample split-conformal guarantee, and the weighted arm is labelled accordingly.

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
const jsonPath = resolveFileOption(args, "--json-out", "data/derived/conformal-round-aware.json", rootPath);

const DATASET_PATH = "validation/datasets/figshare-cond00007-cross-round-v1/figshare-cond00007-cross-round-v1.json";
const ROOT_SEED = 20261213;
const FIT_UNITS = 4;
const CALIBRATION_UNITS = 4;
const LEVEL = 0.8;
const WEIGHT_CAP = 10;

const datasetText = await readFile(resolve(rootPath, DATASET_PATH), "utf8");
const dataset = JSON.parse(datasetText);
const datasetSha256 = createHash("sha256").update(datasetText).digest("hex");

const byUnit = new Map();
for (const observation of dataset.observations) {
  if (!byUnit.has(observation.independentUnitId)) {
    byUnit.set(observation.independentUnitId, { roundId: observation.roundId, rows: [] });
  }
  byUnit.get(observation.independentUnitId).rows.push(observation);
}
const supportCounts = new Map();
for (const { rows } of byUnit.values()) {
  const key = rows.map((row) => row.timeHours).join(",");
  supportCounts.set(key, (supportCounts.get(key) ?? 0) + 1);
}
const [commonSupport, completeCount] = [...supportCounts].sort((left, right) => right[1] - left[1])[0];
const times = commonSupport.split(",").map(Number);
const units = [...byUnit.entries()]
  .filter(([, unit]) => unit.rows.map((row) => row.timeHours).join(",") === commonSupport)
  .map(([independentUnitId, unit]) => {
    const rows = [...unit.rows].sort((left, right) => left.timeHours - right.timeHours);
    const values = rows.map((row) => row.value);
    return { independentUnitId, roundId: unit.roundId, values, covariate: values[values.length - 1] };
  })
  .sort((left, right) => left.independentUnitId.localeCompare(right.independentUnitId));

const byRound = new Map();
for (const unit of units) {
  if (!byRound.has(unit.roundId)) byRound.set(unit.roundId, []);
  byRound.get(unit.roundId).push(unit);
}
const roundIds = [...byRound.keys()].sort();
if (roundIds.length < 3) throw new Error("Leave-one-round-out needs at least three rounds.");
for (const roundId of roundIds) {
  if (byRound.get(roundId).length < FIT_UNITS + CALIBRATION_UNITS + 1) {
    throw new Error(`Round ${roundId} has too few complete curves for the study.`);
  }
}

const meanOf = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const sdOf = (values) => {
  const mean = meanOf(values);
  return Math.sqrt(values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1));
};
const z = 1.959963984540054;
const rng = createRandom(ROOT_SEED);
function shuffle(items) {
  for (let index = items.length - 1; index > 0; index -= 1) {
    const selected = Math.floor(rng.next() * (index + 1));
    [items[index], items[selected]] = [items[selected], items[index]];
  }
  return items;
}
function meanCurveOf(items) {
  return times.map((_, timeIndex) => items.reduce((sum, item) => sum + item.values[timeIndex], 0) / items.length);
}
function maxDeviation(values, meanCurve) {
  let maximum = 0;
  for (let index = 0; index < values.length; index += 1) {
    const magnitude = Math.abs(values[index] - meanCurve[index]);
    if (magnitude > maximum) maximum = magnitude;
  }
  return maximum;
}
const orderStatistic = conformalOrderStatistic(LEVEL, CALIBRATION_UNITS);

// Gaussian kernel density ratio on one covariate. Bandwidth is a fixed multiple of the
// pooled standard deviation, so the weights are deterministic given the data.
const pooledSd = sdOf(units.map((unit) => unit.covariate)) || 1;
const bandwidth = 0.5 * pooledSd;
function densityAt(value, sample) {
  const coefficient = 1 / (sample.length * bandwidth * Math.sqrt(2 * Math.PI));
  let sum = 0;
  for (const item of sample) {
    const standardized = (value - item.covariate) / bandwidth;
    sum += Math.exp(-0.5 * standardized * standardized);
  }
  return coefficient * sum;
}
function importanceWeights(source, target) {
  return source.map((unit) => {
    const numerator = densityAt(unit.covariate, target);
    const denominator = densityAt(unit.covariate, source);
    const ratio = denominator > 0 ? numerator / denominator : 0;
    return Math.min(WEIGHT_CAP, Math.max(0, Number.isFinite(ratio) ? ratio : 0));
  });
}
function weightedRadius(scores, weights) {
  const pairs = scores.map((score, index) => ({ score, weight: weights[index] }))
    .sort((left, right) => left.score - right.score);
  const total = pairs.reduce((sum, pair) => sum + pair.weight, 0);
  if (!(total > 0)) return null;
  let cumulative = 0;
  for (const pair of pairs) {
    cumulative += pair.weight / total;
    if (cumulative >= LEVEL) return pair.score;
  }
  return pairs[pairs.length - 1].score;
}

function summarise({ covered, total, conditional, radii, scope, extra = {} }) {
  const mean = meanOf(conditional);
  const standardError = sdOf(conditional) / Math.sqrt(replicates);
  return {
    scope,
    coverage: covered / total,
    standardError,
    interval95: {
      lower: Math.max(0, mean - z * standardError),
      upper: Math.min(1, mean + z * standardError),
    },
    pooledPairInterval95: wilsonInterval(covered, total),
    radius: { mean: meanOf(radii), standardDeviation: sdOf(radii) },
    conditionalStandardDeviation: sdOf(conditional),
    pairs: total,
    ...extra,
  };
}

function measure(targetRound, mode) {
  const target = byRound.get(targetRound);
  const others = units.filter((unit) => unit.roundId !== targetRound);
  const conditional = [];
  const radii = [];
  let covered = 0;
  let total = 0;
  let weightSum = 0;
  let weightedReplicates = 0;
  for (let replicate = 0; replicate < replicates; replicate += 1) {
    let source;
    if (mode === "mondrian") source = shuffle([...target]);
    else source = shuffle([...others]);
    const fit = source.slice(0, FIT_UNITS);
    const calibration = source.slice(FIT_UNITS, FIT_UNITS + CALIBRATION_UNITS);
    const meanCurve = meanCurveOf(fit);
    const calibrationScores = calibration.map((unit) => maxDeviation(unit.values, meanCurve));
    let radius;
    if (mode === "weighted") {
      const weights = importanceWeights(calibration, target);
      radius = weightedRadius(calibrationScores, weights);
      weightSum += weights.reduce((sum, weight) => sum + weight, 0) / weights.length;
      weightedReplicates += 1;
    } else {
      radius = calibrationScores.sort((left, right) => left - right)[orderStatistic - 1];
    }
    if (radius === null) continue;
    radii.push(radius);
    let hits = 0;
    for (const unit of target) {
      if (maxDeviation(unit.values, meanCurve) <= radius) hits += 1;
    }
    covered += hits;
    total += target.length;
    conditional.push(hits / target.length);
  }
  const scope = mode === "mondrian"
    ? "in_pool_category_conditional_same_round_DEVELOPMENT_ALREADY_VIEWED"
    : mode === "weighted"
      ? "out_of_pool_cross_round_estimated_weights_no_exact_guarantee_DEVELOPMENT_ALREADY_VIEWED"
      : "out_of_pool_cross_round_unweighted_DEVELOPMENT_ALREADY_VIEWED";
  return summarise({
    covered, total, conditional, radii, scope,
    extra: mode === "weighted" ? { meanTotalWeightBeforeRadius: weightSum / weightedReplicates, weightCap: WEIGHT_CAP } : {},
  });
}

const results = Object.fromEntries(roundIds.map((roundId) => [roundId, {
  curveCount: byRound.get(roundId).length,
  leaveOneRoundOut: measure(roundId, "leaveOneRoundOut"),
  mondrian: measure(roundId, "mondrian"),
  weighted: measure(roundId, "weighted"),
}]));

const report = {
  schemaVersion: "1.0.0",
  kind: "ecolab.conformal-round-aware",
  generatedFrom: { study: "conformal-round-aware", createdAt: "2026-12-09T00:00:00.000Z" },
  rootSeed: ROOT_SEED,
  dataset: { id: dataset.metadata?.datasetId ?? "figshare-cond00007-cross-round-v1", path: DATASET_PATH, sha256: datasetSha256, roundIds, curveCount: units.length, excludedCurveCount: byUnit.size - units.length, completeCurveCount: completeCount, timePointCount: times.length },
  settings: { level: LEVEL, fitUnits: FIT_UNITS, calibrationUnits: CALIBRATION_UNITS, replicates, covariate: "22 h OD600", bandwidth: 0.5 * pooledSd, weightCap: WEIGHT_CAP },
  variants: {
    leaveOneRoundOut: "Calibrate on all other rounds and test on the held-out round. Unweighted; exchangeability is deliberately not assumed.",
    mondrian: "Calibrate and test within one round, conditioning on the round category. This is the category-conditional construction.",
    weighted: "Calibrate on other rounds with a Gaussian KDE importance ratio on 22 h OD. Estimated weights break the exact finite-sample guarantee; exploratory only.",
  },
  results,
  limitations: [
    "Only Cond00007 appears in more than one admitted round, so these results describe one medium, not a population of media.",
    "Two or three rounds cannot estimate a between-round variance component: there are at most two degrees of freedom. No round random effect is claimed.",
    "The weighted arm uses estimated density ratios and a capped weight; its numbers are descriptive and carry no exact coverage guarantee.",
    "All curves are DEVELOPMENT_ALREADY_VIEWED; none is an untouched holdout or external validation.",
  ],
};

await mkdir(dirname(jsonPath), { recursive: true });
await writeFile(jsonPath, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify({
  output: slashPath(relative(rootPath, jsonPath)),
  rounds: Object.fromEntries(Object.entries(results).map(([roundId, value]) => [roundId, {
    curveCount: value.curveCount,
    leaveOneRoundOut: value.leaveOneRoundOut.coverage,
    mondrian: value.mondrian.coverage,
    weighted: value.weighted.coverage,
  }])),
}, null, 2));
