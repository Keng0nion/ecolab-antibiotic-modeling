import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolveModelFromRegistries } from "../../model.js";
import { assessDatasetQuality } from "../dataset-quality.js";
import {
  groupResidualsByCurve,
  pooledAr1Coefficient,
  estimateVarianceComponents,
  ar1DesignEffect,
  ar1BlockSummaries,
  randomInterceptAr1ProfileNegativeLogLikelihood,
  refineThresholdCrossing,
} from "../residual-dependence.js";
import { morrisSensitivity } from "../sensitivity-morris.js";
import { runMonteCarlo, MONTE_CARLO_LIMITS } from "../monte-carlo.js";
import { runParameterScan, PARAMETER_SCAN_LIMITS } from "../parameter-scan.js";
import {
  applyOdObservationLayer,
  predictOdFromLatentFractions,
  profileOdObservationLayer,
} from "../od-observation-model.js";

const root = new URL("../../../", import.meta.url);

function expectCode(fn, code, ErrorType = Error) {
  assert.throws(fn, (error) => error instanceof ErrorType && error.code === code);
}

async function expectRejectCode(promise, code) {
  await assert.rejects(promise, (error) => error.code === code);
}

function observation(overrides = {}) {
  return {
    observationId: "o1",
    seriesId: "s1",
    independentUnitId: "u1",
    role: "training",
    timeHours: 1,
    drugId: "none",
    concentrationMgPerL: 0,
    measurementType: "od600",
    value: 0.2,
    censoring: "none",
    censoringBounds: null,
    replicate: "r1",
    conditions: { organism: "E. coli", strain: "BW25113", medium: "M9", temperatureC: 37 },
    ...overrides,
  };
}

test("assessDatasetQuality reports structural, censoring and series issues", () => {
  assert.throws(() => assessDatasetQuality(null, { keyConditionFields: "x" }), TypeError);
  assert.throws(() => assessDatasetQuality({}, { keyConditionFields: [""] }), TypeError);

  const invalidDataset = assessDatasetQuality(null);
  assert.equal(invalidDataset.valid, false);
  assert.ok(invalidDataset.errors.some((error) => error.code === "INVALID_DATASET"));

  const badMetadata = assessDatasetQuality({ metadata: null, observations: [] });
  assert.ok(badMetadata.errors.some((error) => error.code === "INVALID_DATASET_METADATA"));
  assert.ok(badMetadata.warnings.some((warning) => warning.code === "EMPTY_DATASET"));

  const badObservations = assessDatasetQuality({ metadata: {}, observations: "x" });
  assert.ok(badObservations.errors.some((error) => error.code === "INVALID_OBSERVATIONS"));

  const nullObservation = assessDatasetQuality({ metadata: {}, observations: [null] });
  assert.ok(nullObservation.errors.some((error) => error.code === "INVALID_OBSERVATION"));

  const report = assessDatasetQuality({
    metadata: { datasetId: "d1", conditions: { organism: "E. coli" } },
    observations: [
      observation({
        observationId: "",
        seriesId: "s1",
        independentUnitId: "u1",
        role: "bogus",
        timeHours: -1,
        concentrationMgPerL: -1,
        measurementType: "bogus",
        value: Number.NaN,
        conditions: null,
      }),
      observation({
        observationId: "o2",
        seriesId: "s2",
        independentUnitId: "u2",
        measurementType: "cfu_per_ml",
        value: -5,
        timeHours: 2,
      }),
      observation({
        observationId: "o3",
        seriesId: "s3",
        independentUnitId: "u3",
        measurementType: "od600",
        value: -0.1,
        timeHours: 3,
      }),
      observation({
        observationId: "o4",
        seriesId: "s4",
        independentUnitId: "u4",
        censoring: "bogus",
        timeHours: 4,
      }),
      observation({
        observationId: "o5",
        seriesId: "s5",
        independentUnitId: "u5",
        censoring: "none",
        censoringBounds: { upper: 1 },
        timeHours: 5,
      }),
      observation({
        observationId: "o6",
        seriesId: "s6",
        independentUnitId: "u6",
        censoring: "left",
        censoringBounds: null,
        timeHours: 6,
      }),
      observation({
        observationId: "o7",
        seriesId: "s7",
        independentUnitId: "u7",
        censoring: "left",
        censoringBounds: { upper: "x" },
        timeHours: 7,
      }),
      observation({
        observationId: "o8",
        seriesId: "s8",
        independentUnitId: "u8",
        censoring: "left",
        censoringBounds: { upper: 0.1 },
        value: 0.5,
        timeHours: 8,
      }),
      observation({
        observationId: "o9",
        seriesId: "s9",
        independentUnitId: "u9",
        censoring: "right",
        censoringBounds: { lower: "x" },
        timeHours: 9,
      }),
      observation({
        observationId: "o10",
        seriesId: "s10",
        independentUnitId: "u10",
        censoring: "right",
        censoringBounds: { lower: 0.5 },
        value: 0.1,
        timeHours: 10,
      }),
      observation({
        observationId: "o11",
        seriesId: "s11",
        independentUnitId: "u11",
        censoring: "interval",
        censoringBounds: { lower: 2, upper: 1 },
        timeHours: 11,
      }),
      observation({
        observationId: "o12",
        seriesId: "s12",
        independentUnitId: "u12",
        censoring: "interval",
        censoringBounds: { lower: 0.1, upper: 0.2 },
        value: 0.5,
        timeHours: 12,
      }),
    ],
  });
  const codes = new Set(report.errors.map((error) => error.code));
  for (const code of [
    "INVALID_REQUIRED_STRING",
    "INVALID_ROLE",
    "INVALID_TIME",
    "INVALID_CONCENTRATION",
    "INVALID_MEASUREMENT_TYPE",
    "INVALID_MEASUREMENT_VALUE",
    "NEGATIVE_MEASUREMENT_VALUE",
    "INVALID_CONDITIONS",
    "INVALID_CENSORING",
    "UNEXPECTED_CENSORING_BOUNDS",
    "MISSING_CENSORING_BOUNDS",
    "INVALID_LEFT_CENSORING_BOUNDS",
    "INVALID_RIGHT_CENSORING_BOUNDS",
    "INVALID_INTERVAL_CENSORING_BOUNDS",
  ]) {
    assert.ok(codes.has(code), `expected error ${code}`);
  }
  const warningCodes = new Set(report.warnings.map((warning) => warning.code));
  for (const code of [
    "NEGATIVE_OD_SOURCE_CONTEXT_REQUIRED",
    "CENSORED_VALUE_ABOVE_UPPER_BOUND",
    "CENSORED_VALUE_BELOW_LOWER_BOUND",
    "CENSORED_VALUE_OUTSIDE_INTERVAL",
    "MISSING_KEY_CONDITION_METADATA",
  ]) {
    assert.ok(warningCodes.has(code), `expected warning ${code}`);
  }
});

test("assessDatasetQuality detects series inconsistencies, duplicates and leakage", () => {
  const report = assessDatasetQuality({
    metadata: { datasetId: "d2", conditions: { organism: "E. coli", strain: "BW25113", medium: "M9", temperatureC: 37 } },
    observations: [
      observation({ observationId: "a1", seriesId: "s1", independentUnitId: "u1", timeHours: 1 }),
      observation({ observationId: "a2", seriesId: "s1", independentUnitId: "u1", role: "validation", timeHours: 1, measurementType: "od595", drugId: "ciprofloxacin", concentrationMgPerL: 0.1, conditions: { organism: "E. coli" } }),
      observation({ observationId: "a1", seriesId: "s2", independentUnitId: "u1", timeHours: 2 }),
    ],
  });
  const codes = new Set(report.errors.map((error) => error.code));
  assert.ok(codes.has("INCONSISTENT_SERIES_FIELD"));
  assert.ok(codes.has("INCONSISTENT_SERIES_MEASUREMENT"));
  assert.ok(codes.has("INCONSISTENT_SERIES_CONDITIONS"));
  assert.ok(codes.has("DUPLICATE_OBSERVATION_ID"));
  assert.ok(codes.has("INDEPENDENT_UNIT_ROLE_LEAKAGE"));
  assert.ok(report.warnings.some((warning) => warning.code === "DUPLICATE_SERIES_TIME"));
  assert.ok(report.info.some((entry) => entry.code === "OD_SEMANTICS_PRESERVED"));
  assert.equal(report.summary.uniqueObservationIdCount, 2);
});

test("residual-dependence helpers validate inputs and compute summaries", () => {
  expectCode(() => groupResidualsByCurve("a", []), "INVALID_ARRAY");
  expectCode(() => groupResidualsByCurve([], "a"), "INVALID_ARRAY");
  expectCode(() => groupResidualsByCurve([{}], []), "LENGTH_MISMATCH");
  expectCode(() => groupResidualsByCurve([{ timeHours: 1 }], [1]), "MISSING_INDEPENDENT_UNIT");
  expectCode(() => groupResidualsByCurve([{ timeHours: 1, unitId: "u" }], ["x"]), "INVALID_RESIDUAL");
  expectCode(() => groupResidualsByCurve([{ timeHours: Number.NaN, seriesId: "u" }], [1]), "INVALID_NUMBER");

  const blocks = groupResidualsByCurve(
    [
      { timeHours: 2, independentUnitId: "b" },
      { timeHours: 1, unitId: "a" },
      { timeHours: 1, seriesId: "a" },
    ],
    [3, { residual: 1 }, 2],
  );
  assert.deepEqual(blocks.map((block) => block.unit), ["a", "b"]);
  assert.deepEqual(blocks[0].residuals, [1, 2]);
  assert.deepEqual(blocks[0].index, [1, 2]);

  expectCode(() => pooledAr1Coefficient(
    [{ timeHours: 1, independentUnitId: "u" }, { timeHours: 1, independentUnitId: "u" }],
    [1, 2],
  ), "INVALID_TIME_ORDER");
  expectCode(() => pooledAr1Coefficient(
    [{ timeHours: 0, independentUnitId: "u" }, { timeHours: 1, independentUnitId: "u" }, { timeHours: 3, independentUnitId: "u" }],
    [1, 2, 3],
  ), "AR1_REQUIRES_EQUAL_SPACING");
  const zero = pooledAr1Coefficient(
    [{ timeHours: 0, independentUnitId: "u" }, { timeHours: 1, independentUnitId: "u" }],
    [0, 0],
  );
  assert.equal(zero.phi, 0);
  const clamped = pooledAr1Coefficient(
    [{ timeHours: 0, independentUnitId: "u" }, { timeHours: 1, independentUnitId: "u" }],
    [1, 100],
  );
  assert.equal(clamped.phi, 0.99);
  const negativeClamped = pooledAr1Coefficient(
    [{ timeHours: 0, independentUnitId: "u" }, { timeHours: 1, independentUnitId: "u" }],
    [1, -100],
  );
  assert.equal(negativeClamped.phi, -0.99);

  expectCode(() => estimateVarianceComponents([], []), "NO_CURVES");
  expectCode(() => estimateVarianceComponents(
    [{ timeHours: 0, independentUnitId: "a" }, { timeHours: 1, independentUnitId: "a" }, { timeHours: 0, independentUnitId: "b" }],
    [1, 2, 3],
  ), "UNBALANCED_CURVES");
  expectCode(() => estimateVarianceComponents(
    [{ timeHours: 0, independentUnitId: "a" }, { timeHours: 0, independentUnitId: "b" }],
    [1, 2],
  ), "TOO_FEW_POINTS");
  const single = estimateVarianceComponents(
    [{ timeHours: 0, independentUnitId: "a" }, { timeHours: 1, independentUnitId: "a" }],
    [1, 2],
  );
  assert.equal(single.curveCount, 1);
  assert.equal(single.betweenCurveVariance, 0);
  const zeroWithin = estimateVarianceComponents(
    [
      { timeHours: 0, independentUnitId: "a" }, { timeHours: 1, independentUnitId: "a" },
      { timeHours: 0, independentUnitId: "b" }, { timeHours: 1, independentUnitId: "b" },
    ],
    [1, 1, 1, 1],
  );
  assert.equal(zeroWithin.lambda, 0);
  assert.equal(zeroWithin.icc, 0);
  const balanced = estimateVarianceComponents(
    [
      { timeHours: 0, independentUnitId: "a" }, { timeHours: 1, independentUnitId: "a" },
      { timeHours: 0, independentUnitId: "b" }, { timeHours: 1, independentUnitId: "b" },
    ],
    [1, 2, 4, 5],
  );
  assert.ok(balanced.betweenCurveVariance > 0);
  assert.ok(balanced.lambda > 0);

  expectCode(() => ar1DesignEffect(2, Number.NaN), "INVALID_NUMBER");
  expectCode(() => ar1DesignEffect(2, 0.5, Number.NaN), "INVALID_NUMBER");
  expectCode(() => ar1DesignEffect(0, 0.5), "INVALID_SIZE");
  assert.equal(ar1DesignEffect(1, 0.5), 1);
  assert.ok(ar1DesignEffect(3, 0.5, 1) > 1);

  expectCode(() => ar1BlockSummaries([1], 1), "INVALID_PHI");
  expectCode(() => ar1BlockSummaries([1, Number.NaN], 0.5), "INVALID_NUMBER");
  assert.deepEqual(ar1BlockSummaries([], 0.5), { quadratic: 0, sumRE: 0, sumR1: 0, logDeterminant: 0 });
  assert.deepEqual(ar1BlockSummaries([2], 0.5), { quadratic: 4, sumRE: 2, sumR1: 1, logDeterminant: 0 });
  const summaries = ar1BlockSummaries([1, 2, 3], 0.5);
  assert.ok(summaries.quadratic > 0);
  assert.ok(summaries.sumR1 > 0);

  expectCode(() => randomInterceptAr1ProfileNegativeLogLikelihood({
    observations: [], residuals: [], phi: 0.5, lambda: -1,
  }), "INVALID_LAMBDA");
  expectCode(() => randomInterceptAr1ProfileNegativeLogLikelihood({
    observations: [], residuals: [], phi: 0.5, lambda: 0,
  }), "NO_OBSERVATIONS");
  expectCode(() => randomInterceptAr1ProfileNegativeLogLikelihood({
    observations: [{ timeHours: 0, independentUnitId: "u" }, { timeHours: 1, independentUnitId: "u" }],
    residuals: [0, 0],
    phi: 0.5,
    lambda: 0,
  }), "INVALID_QUADRATIC_FORM");
  const nll = randomInterceptAr1ProfileNegativeLogLikelihood({
    observations: [{ timeHours: 0, independentUnitId: "u" }, { timeHours: 1, independentUnitId: "u" }],
    residuals: [1, 2],
    phi: 0.5,
    lambda: 0.5,
  });
  assert.ok(Number.isFinite(nll));
});

test("refineThresholdCrossing validates brackets and handles evaluator failures", async () => {
  const base = {
    evaluate: async (x) => ({ delta: x - 10 }),
    inner: 0,
    outer: 20,
    innerDelta: -10,
    outerDelta: 10,
    threshold: 0,
    relativeTolerance: 1e-6,
    maxIterations: 8,
  };
  await expectRejectCode(refineThresholdCrossing({ ...base, evaluate: "x" }), "INVALID_EVALUATOR");
  await expectRejectCode(refineThresholdCrossing({ ...base, inner: Number.NaN }), "INVALID_NUMBER");
  await expectRejectCode(refineThresholdCrossing({ ...base, outerDelta: -1, innerDelta: 1 }), "INVALID_BRACKET");

  const converged = await refineThresholdCrossing(base);
  assert.equal(converged.converged, true);
  assert.equal(converged.failed, false);
  assert.ok(Math.abs(converged.value - 10) < 1e-3);
  assert.ok(converged.iterations > 0);

  const thrown = await refineThresholdCrossing({ ...base, evaluate: async () => { throw new Error("boom"); } });
  assert.equal(thrown.failed, true);
  assert.equal(thrown.converged, false);

  const nonFinite = await refineThresholdCrossing({ ...base, evaluate: async () => ({ delta: Number.NaN }) });
  assert.equal(nonFinite.failed, true);

  const noIterations = await refineThresholdCrossing({ ...base, maxIterations: 0 });
  assert.equal(noIterations.iterations, 0);
  assert.equal(noIterations.evaluations, 0);
});

test("morrisSensitivity validates options and evaluator outputs", async () => {
  const space = {
    parameters: [
      { name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "Synthetic Morris test." },
      { name: "carryingCapacityLog10CfuPerMl", lower: 0, upper: 1, rationale: "Synthetic Morris test." },
    ],
  };
  const base = {
    seed: 5,
    trajectories: 2,
    levels: 4,
    parameterSpace: space,
    evaluator: ({ psiMaxLog10PerHour: x, carryingCapacityLog10CfuPerMl: y }) => 2 * x - 3 * y + 5,
  };
  expectCode(() => morrisSensitivity(null), "INVALID_MORRIS_OPTIONS");
  expectCode(() => morrisSensitivity({ ...base, evaluator: undefined }), "EVALUATOR_REQUIRED");
  expectCode(() => morrisSensitivity({ ...base, trajectories: 0 }), "INVALID_TRAJECTORY_COUNT");
  expectCode(() => morrisSensitivity({ ...base, levels: 1 }), "INVALID_GRID_LEVELS");
  expectCode(() => morrisSensitivity({ ...base, delta: 0 }), "INVALID_MORRIS_DELTA");
  expectCode(() => morrisSensitivity({ ...base, delta: 1.5 }), "INVALID_MORRIS_DELTA");
  expectCode(() => morrisSensitivity({ ...base, delta: 0.3, levels: 4 }), "INVALID_MORRIS_DELTA");
  expectCode(() => morrisSensitivity({ ...base, evaluator: async () => 1 }), "ASYNC_EVALUATOR_NOT_SUPPORTED");
  expectCode(() => morrisSensitivity({ ...base, evaluator: () => Number.NaN }), "INVALID_EVALUATOR_RESULT");
  expectCode(() => morrisSensitivity({ ...base, evaluator: () => [] }), "INVALID_EVALUATOR_RESULT");
  expectCode(() => morrisSensitivity({ ...base, evaluator: () => [1, Number.NaN] }), "INVALID_EVALUATOR_RESULT");
  expectCode(() => morrisSensitivity({ ...base, evaluator: () => [1, 2], outputNames: ["a"] }), "INVALID_OUTPUT_NAMES");
  expectCode(() => morrisSensitivity({ ...base, evaluator: () => ({}) }), "INVALID_EVALUATOR_RESULT");
  expectCode(() => morrisSensitivity({ ...base, evaluator: () => ({ a: Number.NaN }) }), "INVALID_EVALUATOR_RESULT");
  expectCode(() => morrisSensitivity({ ...base, evaluator: () => "x" }), "INVALID_EVALUATOR_RESULT");

  const scalar = morrisSensitivity({ ...base, trajectories: 1 });
  assert.equal(scalar.byParameter.psiMaxLog10PerHour.sigma, null);
  assert.equal(scalar.byParameter.psiMaxLog10PerHour.sigmaEstimable, false);

  const arrayOutput = morrisSensitivity({
    ...base,
    evaluate: () => [1, 2],
    outputNames: ["a", "b"],
  });
  assert.deepEqual(arrayOutput.outputNames, ["a", "b"]);
  assert.equal(arrayOutput.byParameter.psiMaxLog10PerHour.outputs.a.count, 2);

  const objectOutput = morrisSensitivity({
    ...base,
    evaluator: () => ({ b: 2, a: 1 }),
  });
  assert.deepEqual(objectOutput.outputNames, ["a", "b"]);

  const aliases = morrisSensitivity({
    seed: 5,
    trajectoryCount: 2,
    gridLevels: 4,
    parameters: space.parameters,
    evaluator: ({ psiMaxLog10PerHour: x }) => x,
  });
  assert.equal(aliases.trajectories, 2);

  const [modelRegistry, parameterRegistry, sourceRegistry] = await Promise.all([
    readFile(new URL("data/registry/model-definitions.json", root), "utf8").then(JSON.parse),
    readFile(new URL("data/registry/parameter-sets.json", root), "utf8").then(JSON.parse),
    readFile(new URL("data/registry/sources.json", root), "utf8").then(JSON.parse),
  ]);
  const resolvedModel = resolveModelFromRegistries({
    modelRegistry,
    parameterRegistry,
    sourceRegistry,
    modelRef: { id: "ecolab.single-population.regoes-logistic", version: "1.0.0" },
    parameterSetRef: { id: "ecolab.bw25113-m9-regoes-transferred", version: "1.0.0" },
  });
  const withModel = morrisSensitivity({
    ...base,
    resolvedModel,
    evaluator: (parameters, context) => context.resolvedModel.parameters.psiMaxLog10PerHour,
  });
  assert.equal(withModel.evaluationCount, 2 * (2 + 1));
});

test("runMonteCarlo validates options, outputs and failure bookkeeping", () => {
  const distributions = { psiMaxLog10PerHour: { type: "uniform", minimum: 0, maximum: 1 } };
  const base = {
    seed: 3,
    sampleCount: 4,
    distributions,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  };
  expectCode(() => runMonteCarlo(null), "INVALID_MONTE_CARLO_OPTIONS");
  expectCode(() => runMonteCarlo({ ...base, evaluator: undefined }), "EVALUATOR_REQUIRED");
  expectCode(() => runMonteCarlo({ ...base, sampleCount: 0 }), "INVALID_SAMPLE_COUNT");
  expectCode(() => runMonteCarlo({ ...base, sampleCount: MONTE_CARLO_LIMITS.blockSamples + 1 }), "MONTE_CARLO_BLOCK_LIMIT");
  expectCode(() => runMonteCarlo({ ...base, distributions: [] }), "INVALID_MONTE_CARLO_OPTIONS");
  expectCode(() => runMonteCarlo({ ...base, distributions: {} }), "EMPTY_DISTRIBUTIONS");
  expectCode(() => runMonteCarlo({ ...base, onProgress: 1 }), "INVALID_PROGRESS_CALLBACK");
  expectCode(() => runMonteCarlo({ ...base, quantileProbabilities: [] }), "INVALID_QUANTILES");
  expectCode(() => runMonteCarlo({ ...base, quantileProbabilities: [1.5] }), "INVALID_QUANTILE_PROBABILITY");
  expectCode(() => runMonteCarlo({ ...base, evaluator: () => { throw new Error("x"); } }), "ALL_MONTE_CARLO_SAMPLES_FAILED");
  const failureCode = (evaluator) => runMonteCarlo({
    ...base,
    sampleCount: 2,
    evaluator: (parameters, context) => (context.sampleIndex === 0 ? 1 : evaluator(parameters, context)),
  }).failures[0].error.code;
  assert.equal(failureCode(async () => 1), "ASYNC_EVALUATOR_NOT_SUPPORTED");
  assert.equal(failureCode(() => [1, 2]), "INVALID_OUTPUT_NAMES");

  const failures = runMonteCarlo({
    ...base,
    evaluator: (parameters, context) => {
      if (context.sampleIndex === 0) {
        const error = new Error("bad sample");
        error.code = "SAMPLE_FAILED";
        error.path = "x";
        throw error;
      }
      if (context.sampleIndex === 1) throw "string failure";
      return context.sampleIndex;
    },
  });
  assert.equal(failures.successCount, 2);
  assert.equal(failures.failures.length, 2);
  assert.equal(failures.failures[0].error.code, "SAMPLE_FAILED");
  assert.equal(failures.failures[0].error.path, "x");
  assert.equal(failures.failures[1].error.name, "Error");

  const arrayOutput = runMonteCarlo({
    ...base,
    evaluator: () => [1, 2],
    outputNames: ["a", "b"],
    onProgress: () => {},
  });
  assert.deepEqual(arrayOutput.outputNames, ["a", "b"]);

  const objectOutput = runMonteCarlo({
    ...base,
    evaluator: () => ({ b: 2, a: 1 }),
  });
  assert.deepEqual(objectOutput.outputNames, ["a", "b"]);

  const namedFailure = (evaluator, outputNames) => runMonteCarlo({
    ...base,
    sampleCount: 2,
    outputNames,
    evaluator: (parameters, context) => (context.sampleIndex === 0 ? 1 : evaluator(parameters, context)),
  }).failures[0].error.code;
  assert.equal(namedFailure(() => [1, 2], ["a"]), "INVALID_OUTPUT_NAMES");
  assert.equal(namedFailure(() => ({})), "INVALID_EVALUATOR_RESULT");
  assert.equal(namedFailure(() => ({ a: Number.NaN })), "INVALID_EVALUATOR_RESULT");
  assert.equal(namedFailure(() => []), "INVALID_EVALUATOR_RESULT");
  assert.equal(namedFailure(() => [Number.NaN]), "INVALID_EVALUATOR_RESULT");
  assert.equal(namedFailure(() => "x"), "INVALID_EVALUATOR_RESULT");
  assert.equal(namedFailure(() => Number.NaN), "INVALID_EVALUATOR_RESULT");
});

test("runParameterScan validates options and covers methods, warnings and failures", () => {
  const space = {
    parameters: [
      { name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "Synthetic scan test." },
      { name: "carryingCapacityLog10CfuPerMl", lower: 0, upper: 1, rationale: "Synthetic scan test." },
    ],
  };
  const base = {
    parameterSpace: space,
    values: { psiMaxLog10PerHour: [0.2, 0.8], carryingCapacityLog10CfuPerMl: [0.5] },
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  };
  expectCode(() => runParameterScan(null), "INVALID_SCAN_OPTIONS");
  expectCode(() => runParameterScan({ ...base, evaluator: undefined }), "EVALUATOR_REQUIRED");
  expectCode(() => runParameterScan({ evaluator: () => 1 }), "PARAMETER_SPACE_REQUIRED");
  expectCode(() => runParameterScan({ ...base, values: {} }), "SCAN_VALUES_REQUIRED");
  expectCode(() => runParameterScan({ ...base, values: { psiMaxLog10PerHour: [Number.NaN], carryingCapacityLog10CfuPerMl: [0.5] } }), "INVALID_SCAN_VALUE");
  expectCode(() => runParameterScan({ ...base, values: { psiMaxLog10PerHour: [2], carryingCapacityLog10CfuPerMl: [0.5] } }), "SCAN_VALUE_OUT_OF_BOUNDS");
  expectCode(() => runParameterScan({ ...base, method: "bogus" }), "INVALID_SCAN_METHOD");
  expectCode(() => runParameterScan({ ...base, method: "explicit" }), "SCAN_CASES_REQUIRED");
  expectCode(() => runParameterScan({ ...base, method: "explicit", cases: [{ unknown: 1 }] }), "PARAMETER_NOT_IN_SPACE");
  expectCode(() => runParameterScan({ ...base, method: "explicit", cases: [{ psiMaxLog10PerHour: 2, carryingCapacityLog10CfuPerMl: 0.5 }] }), "SCAN_VALUE_OUT_OF_BOUNDS");
  expectCode(() => runParameterScan({ ...base, method: "explicit", cases: [null] }), "INVALID_SCAN_OPTIONS");
  expectCode(() => runParameterScan({ ...base, onProgress: 1 }), "INVALID_PROGRESS_CALLBACK");

  const cartesian = runParameterScan({ ...base, onProgress: () => {} });
  assert.equal(cartesian.candidateCount, 2);
  assert.equal(cartesian.successCount, 2);

  const oat = runParameterScan({
    ...base,
    method: "one-at-a-time",
    baseline: { psiMaxLog10PerHour: 0.5, carryingCapacityLog10CfuPerMl: 0.5 },
    includeBaseline: false,
  });
  assert.equal(oat.method, "one_at_a_time");
  assert.equal(oat.candidateCount, 2);

  const oatAlias = runParameterScan({
    ...base,
    mode: "oat",
    baseline: { psiMaxLog10PerHour: 0.5, carryingCapacityLog10CfuPerMl: 0.5 },
  });
  assert.equal(oatAlias.method, "one_at_a_time");
  assert.equal(oatAlias.candidateCount, 4);

  expectCode(() => runParameterScan({
    ...base,
    method: "one-at-a-time",
    baseline: { psiMaxLog10PerHour: 2, carryingCapacityLog10CfuPerMl: 0.5 },
  }), "BASELINE_OUT_OF_BOUNDS");
  expectCode(() => runParameterScan({
    ...base,
    method: "one-at-a-time",
    baseline: { psiMaxLog10PerHour: Number.NaN, carryingCapacityLog10CfuPerMl: 0.5 },
  }), "INVALID_SCAN_VALUE");

  const explicit = runParameterScan({
    ...base,
    method: "explicit",
    cases: [{ psiMaxLog10PerHour: 0.5, carryingCapacityLog10CfuPerMl: 0.5 }],
  });
  assert.equal(explicit.candidateCount, 1);

  const failures = runParameterScan({
    ...base,
    evaluator: (parameters) => {
      if (parameters.psiMaxLog10PerHour === 0.2) throw new Error("bad");
      return parameters.psiMaxLog10PerHour;
    },
  });
  assert.equal(failures.failureCount, 1);
  assert.equal(failures.failureFraction, 0.5);
  assert.equal(failures.results[0].status, "failed");

  const asyncScan = runParameterScan({ ...base, evaluator: async () => 1 });
  assert.equal(asyncScan.failureCount, 2);
  assert.equal(asyncScan.results[0].error.code, "ASYNC_EVALUATOR_NOT_SUPPORTED");

  const large = runParameterScan({
    parameterSpace: {
      parameters: [
        { name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "Large scan." },
        { name: "carryingCapacityLog10CfuPerMl", lower: 0, upper: 1, rationale: "Large scan." },
      ],
    },
    values: {
      psiMaxLog10PerHour: Array.from({ length: 101 }, (_, i) => i / 100),
      carryingCapacityLog10CfuPerMl: Array.from({ length: 101 }, (_, i) => i / 100),
    },
    evaluator: () => 1,
  });
  assert.ok(large.warnings.some((warning) => warning.code === "PARAMETER_SCAN_LARGE"));
  assert.equal(large.candidateCount, 10201);

  expectCode(() => runParameterScan({
    parameterSpace: {
      parameters: [
        { name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "Too large." },
        { name: "carryingCapacityLog10CfuPerMl", lower: 0, upper: 1, rationale: "Too large." },
      ],
    },
    values: {
      psiMaxLog10PerHour: Array.from({ length: 225 }, (_, i) => i / 224),
      carryingCapacityLog10CfuPerMl: Array.from({ length: 225 }, (_, i) => i / 224),
    },
    evaluator: () => 1,
  }), "PARAMETER_SCAN_BLOCK_LIMIT");
  assert.ok(PARAMETER_SCAN_LIMITS.blockCandidates > PARAMETER_SCAN_LIMITS.warningCandidates);
});

test("OD observation layer validates values and profiles active constraints", () => {
  expectCode(() => applyOdObservationLayer(-0.1, { baselineOd: 0.1, scaleOd: 0.5 }), "NEGATIVE_OD_OBSERVATION_VALUE");
  expectCode(() => applyOdObservationLayer(1.1, { baselineOd: 0.1, scaleOd: 0.5 }), "LATENT_FRACTION_OUT_OF_RANGE");
  expectCode(() => applyOdObservationLayer(0.5, null), "INVALID_OD_NUISANCE_PARAMETERS");
  expectCode(() => applyOdObservationLayer(0.5, []), "INVALID_OD_NUISANCE_PARAMETERS");
  expectCode(() => applyOdObservationLayer(0.5, { baselineOd: -1, scaleOd: 0.5 }), "NEGATIVE_OD_OBSERVATION_VALUE");
  expectCode(() => applyOdObservationLayer(0.5, { baselineOd: 0.1, scaleOd: 0 }), "NON_POSITIVE_OD_SCALE");
  expectCode(() => applyOdObservationLayer(0.5, { baselineOd: 0.1, scaleOd: Number.NaN }), "INVALID_OD_OBSERVATION_VALUE");
  assert.equal(applyOdObservationLayer(0.5, { baselineOd: 0.1, scaleOd: 0.5 }), 0.35);

  expectCode(() => predictOdFromLatentFractions([], { baselineOd: 0.1, scaleOd: 0.5 }), "INVALID_OD_OBSERVATION_ARRAY");
  expectCode(() => predictOdFromLatentFractions([1.1], { baselineOd: 0.1, scaleOd: 0.5 }), "LATENT_FRACTION_OUT_OF_RANGE");
  assert.deepEqual(predictOdFromLatentFractions([0, 1], { baselineOd: 0.1, scaleOd: 0.5 }), [0.1, 0.6]);

  expectCode(() => profileOdObservationLayer(null), "INVALID_OD_PROFILE_OPTIONS");
  expectCode(() => profileOdObservationLayer([]), "INVALID_OD_PROFILE_OPTIONS");
  expectCode(() => profileOdObservationLayer({ latentFractions: [], observedOd: [] }), "INVALID_OD_OBSERVATION_ARRAY");
  expectCode(() => profileOdObservationLayer({ latentFractions: [0.1], observedOd: [0.1, 0.2] }), "OD_PROFILE_LENGTH_MISMATCH");
  expectCode(() => profileOdObservationLayer({ latentFractions: [0.1], observedOd: [0.1], minimumScaleOd: 0 }), "NON_POSITIVE_OD_SCALE");
  expectCode(() => profileOdObservationLayer({ latentFractions: [0.1], observedOd: [-0.1] }), "NEGATIVE_OD_OBSERVATION_VALUE");

  const interior = profileOdObservationLayer({
    latentFractions: [0.01, 0.05, 0.2, 0.55, 0.9],
    observedOd: [0.075 + 0.31 * 0.01, 0.075 + 0.31 * 0.05, 0.075 + 0.31 * 0.2, 0.075 + 0.31 * 0.55, 0.075 + 0.31 * 0.9],
  });
  assert.equal(interior.activeConstraint, "none");
  assert.ok(Math.abs(interior.baselineOd - 0.075) < 1e-12);

  const zeroBaseline = profileOdObservationLayer({
    latentFractions: [0.1, 0.2, 0.3],
    observedOd: [0.5, 1.0, 1.5],
  });
  assert.equal(zeroBaseline.activeConstraint, "baselineOd_lower_bound");

  const zeroOd = profileOdObservationLayer({
    latentFractions: [0.1, 0.2, 0.3],
    observedOd: [0, 0, 0],
  });
  assert.equal(zeroOd.activeConstraint, "baselineOd_lower_bound");
  assert.equal(zeroOd.scaleOd, 1e-12);

  const scaleBoundary = profileOdObservationLayer({
    latentFractions: [0.1, 0.2, 0.3],
    observedOd: [0.5, 0.5, 0.5],
  });
  assert.equal(scaleBoundary.activeConstraint, "scaleOd_lower_limit");
  assert.equal(scaleBoundary.scaleOd, 1e-12);

  const constantX = profileOdObservationLayer({
    latentFractions: [0, 0, 0],
    observedOd: [0.1, 0.2, 0.3],
  });
  assert.equal(constantX.activeConstraint, "scaleOd_lower_limit");
});
