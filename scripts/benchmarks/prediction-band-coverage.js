import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { resolveModelFromRegistries } from "../../src/model.js";
import { runEcolabResearchWorkflow } from "../../src/analysis/research-upgrade.js";
import { researchPreset } from "../../src/app/research/state.js";
import { assertKnownOptions, resolveFileOption, sha256, slashPath } from "../lib/release-utils.js";
import {
  requiredCalibrationUnits,
  requiredTrainingCurves,
  sampleStandardDeviation,
  simulateCalibrationStudy,
  simulateCoverage,
} from "./lib/prediction-coverage.js";

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const args = process.argv.slice(2);
assertKnownOptions(args, ["--replicates", "--calibration-replicates", "--future-replicates", "--json-out"]);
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
const legacyReplicates = Number(optionValue("--replicates") ?? 20_000);
if (!Number.isInteger(legacyReplicates) || legacyReplicates <= 0) throw new Error("--replicates must be a positive integer.");
const calibrationReplicates = Number(optionValue("--calibration-replicates") ?? 2_000);
if (!Number.isInteger(calibrationReplicates) || calibrationReplicates < 2) {
  throw new Error("--calibration-replicates must be an integer of at least two.");
}
const futureReplicates = Number(optionValue("--future-replicates") ?? 2_000);
if (!Number.isInteger(futureReplicates) || futureReplicates <= 0) {
  throw new Error("--future-replicates must be a positive integer.");
}
const jsonPath = resolveFileOption(args, "--json-out", "data/derived/prediction-band-coverage.json", rootPath);

const datasetPath = "data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json";
const checksumsPath = "data/datasets/figshare-bw25113-growth-v1/checksums.json";
const [datasetText, checksumsText, modelRegistry, parameterRegistry, sourceRegistry, packageJson] = await Promise.all([
  readFile(resolve(rootPath, datasetPath), "utf8"),
  readFile(resolve(rootPath, checksumsPath), "utf8"),
  readFile(resolve(rootPath, "data/registry/model-definitions.json"), "utf8").then(JSON.parse),
  readFile(resolve(rootPath, "data/registry/parameter-sets.json"), "utf8").then(JSON.parse),
  readFile(resolve(rootPath, "data/registry/sources.json"), "utf8").then(JSON.parse),
  readFile(resolve(rootPath, "package.json"), "utf8").then(JSON.parse),
]);
const checksums = JSON.parse(checksumsText);
const contentHash = sha256(datasetText);
if (contentHash !== checksums.normalizedDataSha256) {
  throw new Error("Bundled dataset bytes differ from the recorded checksums; audit the input first.");
}
const resolvedModel = resolveModelFromRegistries({
  modelRegistry, parameterRegistry, sourceRegistry,
  modelRef: { id: "ecolab.single-population.regoes-logistic", version: "1.0.0" },
  parameterSetRef: { id: "ecolab.bw25113-m9-regoes-transferred", version: "1.0.0" },
});
const preset = "small";
const seed = 123456789;
const result = await runEcolabResearchWorkflow({
  datasetInput: datasetText,
  resolvedModel,
  applicationVersion: packageJson.version,
  runId: "ecolab-prediction-band-coverage",
  createdAt: "2026-11-26T00:00:00.000Z",
  datasetVersion: checksums.datasetVersion,
  contentHash,
  seed,
  ...researchPreset(preset),
});
const trajectory = result.growthComparison.trajectoryPrediction;
const band = trajectory?.bands?.["0.8"];
if (!band || band.status !== "available" || !Number.isFinite(band.radius)) {
  throw new Error(`The 80% trajectory band is unavailable: ${band?.status ?? "missing"}.`);
}
const radius = band.radius;
const meanCurve = band.predictions.map(({ timeHours, predicted }) => ({ timeHours, predicted }));
const count = meanCurve.length;
const trainingSigma = trajectory.fit.trainingMetrics.pooledRmse;
const calibrationSigma = trajectory.calibration.evaluationMetrics.pooledRmse;
const betweenCurveSigma = sampleStandardDeviation(trajectory.fit.trainingMetrics.perUnit.map(({ meanResidual }) => meanResidual));
if (![trainingSigma, calibrationSigma, betweenCurveSigma].every((value) => Number.isFinite(value) && value > 0)) {
  throw new Error("Residual scale estimates must be finite and positive.");
}

// ---- Block 1: conditional coverage at the one radius the application reports --------
const scenario = (name, description, options, scenarioSeed) => ({
  name,
  description,
  ...simulateCoverage({ count, radius, replicates: legacyReplicates, seed: scenarioSeed, ...options }),
});
const fixedRadiusScenarios = [
  scenario("iid_training_sigma", "IID Gaussian residuals at the fit-split pooled RMSE.", { sigma: trainingSigma }, 101),
  scenario("iid_calibration_sigma", "IID Gaussian residuals at the calibration-split pooled RMSE.", { sigma: calibrationSigma }, 202),
  scenario("ar1_phi_0_8_calibration_sigma", "AR(1) within-trajectory residuals, phi=0.8, calibration-split sigma.", { sigma: calibrationSigma, phi: 0.8 }, 303),
  scenario("curve_offset_1x_plus_iid", "Observed between-curve offset sd plus IID fit-split residuals.", { sigma: trainingSigma, offsetSigma: betweenCurveSigma }, 404),
  scenario("curve_offset_2x_plus_iid", "Twice the observed between-curve offset sd plus IID fit-split residuals.", { sigma: trainingSigma, offsetSigma: 2 * betweenCurveSigma }, 505),
  scenario("curve_offset_4x_plus_iid", "Four times the observed between-curve offset sd plus IID fit-split residuals.", { sigma: trainingSigma, offsetSigma: 4 * betweenCurveSigma }, 606),
];

// ---- Block 2: repeated-calibration study -------------------------------------------
// Shape magnitudes are the empirical population-level spreads measured by
// `npm run benchmark:marginal` on the admitted Cond00003 curves (offset sd 0.00671 OD,
// time-shift sd 0.460 h, relative steepness sd 0.119). The bundled twelve are much tighter
// than that population, so these scenarios deliberately describe a wider population than the
// one the application calibrates on. The study's job is to test the estimator, not to
// reproduce the bundled radius.
const OBSERVED_SHAPE = Object.freeze({ slopeSd: 0.119, timeShiftSd: 0.46, offsetSigma: 0.00671 });
const study = (name, description, options, scenarioSeed) => ({
  name,
  description,
  ...simulateCalibrationStudy({
    count,
    level: 0.8,
    calibrationUnits: 4,
    replicates: calibrationReplicates,
    futureReplicates,
    seed: scenarioSeed,
    sigma: calibrationSigma,
    ...options,
  }),
});
const calibrationStudyScenarios = [
  study("iid_exchangeable", "Exchangeable future trajectories at the calibration-split noise scale; marginal coverage must land on nominal.", {}, 1_001),
  study("ar1_phi_0_8_exchangeable", "Exchangeable future trajectories with AR(1) within-curve correlation, phi=0.8.", { phi: 0.8 }, 1_002),
  study("offset_observed_exchangeable", "Exchangeable future trajectories with the observed between-curve offset sd.", { offsetSigma: OBSERVED_SHAPE.offsetSigma }, 1_003),
  study("slope_observed_exchangeable", "Exchangeable future trajectories with the observed 11.9% relative steepness spread.", {
    meanCurve, sigma: trainingSigma, slopeSd: OBSERVED_SHAPE.slopeSd,
  }, 1_004),
  study("timing_observed_exchangeable", "Exchangeable future trajectories with the observed 0.46 h time-shift spread.", {
    meanCurve, sigma: trainingSigma, timeShiftSd: OBSERVED_SHAPE.timeShiftSd,
  }, 1_005),
  study("shape_combined_exchangeable", "Exchangeable future trajectories with both observed shape spreads.", {
    meanCurve, sigma: trainingSigma, slopeSd: OBSERVED_SHAPE.slopeSd, timeShiftSd: OBSERVED_SHAPE.timeShiftSd,
  }, 1_006),
  study("future_offset_2x_violation", "Future curves carry twice the observed between-curve offset: exchangeability deliberately broken.", {
    sigma: trainingSigma, offsetSigma: OBSERVED_SHAPE.offsetSigma, futureScale: { offset: 2 },
  }, 1_007),
  study("future_offset_4x_violation", "Future curves carry four times the observed between-curve offset.", {
    sigma: trainingSigma, offsetSigma: OBSERVED_SHAPE.offsetSigma, futureScale: { offset: 4 },
  }, 1_008),
  study("future_shape_2x_violation", "Future curves carry twice the observed shape spreads.", {
    meanCurve, sigma: trainingSigma, slopeSd: OBSERVED_SHAPE.slopeSd, timeShiftSd: OBSERVED_SHAPE.timeShiftSd,
    futureScale: { slope: 2, timeShift: 2 },
  }, 1_009),
  study("future_shape_4x_violation", "Future curves carry four times the observed shape spreads.", {
    meanCurve, sigma: trainingSigma, slopeSd: OBSERVED_SHAPE.slopeSd, timeShiftSd: OBSERVED_SHAPE.timeShiftSd,
    futureScale: { slope: 4, timeShift: 4 },
  }, 1_010),
];
// Conditional spread is a property of the calibration count, not of the level, so the same
// 80% level is re-run at the calibration counts that would resolve 90% and 95%.
const calibrationCountSweep = [4, 9, 19].map((units, index) => ({
  calibrationUnits: units,
  ...simulateCalibrationStudy({
    count, level: 0.8, calibrationUnits: units,
    replicates: calibrationReplicates, futureReplicates,
    seed: 2_001 + index,
    sigma: calibrationSigma,
  }),
}));

const calibrationUnits = {
  available: trajectory.calibration.calibrationUnitCount,
  required: Object.fromEntries([0.8, 0.9, 0.95].map((level) => [String(level), requiredCalibrationUnits(level)])),
  requiredTrainingCurvesAtFortyPercentCalibration: Object.fromEntries([0.8, 0.9, 0.95]
    .map((level) => [String(level), requiredTrainingCurves(level, 0.4)])),
};
const report = {
  schemaVersion: "2.0.0",
  kind: "ecolab.prediction-band-coverage",
  generatedFrom: { runId: "ecolab-prediction-band-coverage", createdAt: "2026-11-26T00:00:00.000Z" },
  applicationVersion: packageJson.version,
  analysisImplementationId: result.implementationId,
  dataset: {
    id: result.dataset.id,
    version: checksums.datasetVersion,
    normalizedJsonArtifactSha256: contentHash,
    path: datasetPath,
  },
  preset,
  rootSeed: seed,
  band: {
    level: band.intervalLevel,
    radius,
    predictionTimeCount: count,
    method: trajectory.method,
    model: trajectory.fit.model,
    calibrationUnitCount: trajectory.calibration.calibrationUnitCount,
  },
  residualScales: {
    trainingPooledRmse: trainingSigma,
    calibrationPooledRmse: calibrationSigma,
    betweenCurveMeanResidualSd: betweenCurveSigma,
  },
  calibrationUnits,
  exactLevelGrid: {
    rule: "k = ceil((n + 1) * level), exact marginal target = k / (n + 1)",
    examples: [
      { calibrationUnits: 4, level: 0.8, orderStatistic: 4, exactTarget: 4 / 5 },
      { calibrationUnits: 20, level: 0.9, orderStatistic: 19, exactTarget: 19 / 21 },
      { calibrationUnits: 20, level: 0.95, orderStatistic: 20, exactTarget: 20 / 21 },
    ],
    note: "These are exact finite-sample fractions. The reported achievedMarginalLevel in each study must equal k / (n + 1).",
  },
  coverageSemantics: {
    fixedRadiusScenarios: "conditional_on_one_realised_radius",
    calibrationStudyScenarios: "marginal_over_calibration_and_future",
    note: "The two blocks answer different questions and must not be compared as if they estimated the same quantity.",
  },
  fixedRadiusScenarios,
  calibrationStudy: {
    settings: { calibrationReplicates, futureReplicates, level: 0.8, calibrationUnits: 4 },
    observedShape: OBSERVED_SHAPE,
    observedShapeSource: "npm run benchmark:marginal on validation/datasets/figshare-cond00003-replicates-v1",
    scenarios: calibrationStudyScenarios,
    calibrationCountSweep,
  },
  interpretation: [
    "fixedRadiusScenarios hold the radius constant and vary only the future trajectory, so each number is a conditional coverage for one realised calibration draw. Their Wilson intervals describe future-trajectory noise alone and are far too narrow to be read as intervals for the band's coverage.",
    "calibrationStudy re-draws the calibration set every replicate. Its marginal coverage is the quantity split conformal guarantees, and its standard error is taken across calibration draws; the pooled-pair interval it also reports is the one that understates uncertainty by the factor recorded in standardErrorRatio.",
    "Under exchangeability the marginal coverage must land on the nominal level; that is the acceptance criterion, not a scientific result. The *_violation scenarios deliberately break exchangeability and quantify sensitivity, which is not a coverage guarantee.",
    "Conditional coverage follows Beta(q, n + 1 - q) and does not concentrate at any finite calibration count: the calibrationCountSweep shows its spread shrinking with 1/sqrt(k) while the marginal level stays at 0.8.",
    "This is a parametric self-consistency check around a fitted mean curve. It does not prove coverage for real future experiments, and it cannot detect a batch effect in the bundled subset; the real-data study in docs/prediction-band-coverage.md does that.",
  ],
};
await mkdir(dirname(jsonPath), { recursive: true });
await writeFile(jsonPath, `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify({
  output: slashPath(relative(rootPath, jsonPath)),
  band: report.band,
  residualScales: report.residualScales,
  fixedRadiusCoverage: Object.fromEntries(fixedRadiusScenarios.map(({ name, coverage, coverageInterval95 }) => [name, { coverage, interval95: coverageInterval95 }])),
  calibrationStudy: Object.fromEntries(calibrationStudyScenarios.map(({ name, marginal, conditional }) => [name, {
    marginalCoverage: marginal.coverage,
    marginalInterval95: marginal.interval95,
    standardErrorRatio: marginal.standardErrorRatio,
    conditionalSd: conditional.standardDeviation,
  }])),
  calibrationCountSweep: calibrationCountSweep.map(({ calibrationUnits: units, marginal, conditional }) => ({
    calibrationUnits: units,
    marginalCoverage: marginal.coverage,
    conditionalSd: conditional.standardDeviation,
    conditionalQuantile05: conditional.quantiles["0.05"],
  })),
}, null, 2));
