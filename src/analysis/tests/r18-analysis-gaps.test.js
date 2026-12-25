import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolveModelFromRegistries } from "../../model.js";
import { differentialEvolution, nelderMead, optimizeBounded } from "../optimizers.js";
import { analyzeIdentifiability, transposeMultiply } from "../identifiability.js";
import { fitParameters } from "../fitting.js";
import {
  buildObservationProtocol,
  createScalarSummaryEvaluator,
  evaluateObservationDataset,
  evaluateObservationSeries,
} from "../model-evaluator.js";
import {
  importObservationDataset,
  normalizeObservationDataset,
  parseCsv,
  parseJsonStrict,
} from "../dataset-import.js";
import { assertKillDataset, runKillWorkflow } from "../kill-workflow.js";
import {
  researchWorkflowConfiguration,
  researchWorkflowRuntime,
  runEcolabStage4ResearchWorkflow,
} from "../research-workflow.js";

const root = new URL("../../../", import.meta.url);

function expectCode(fn, code, ErrorType = Error) {
  assert.throws(fn, (error) => error instanceof ErrorType && error.code === code);
}

async function expectRejectCode(promise, code) {
  await assert.rejects(promise, (error) => error.code === code);
}

test("optimizers cover defaults, initial population truncation, convergence and restarts", () => {
  const objective = (x) => (x[0] - 0.5) ** 2;
  const defaults = differentialEvolution({ objective, bounds: [[0, 1]], maxEvaluations: 8 });
  assert.equal(defaults.seed, 0);
  assert.equal(defaults.starts.length, 12);
  assert.equal(defaults.evaluationCount, 8);
  assert.equal(defaults.terminationReason, "maximum_evaluations");

  const bounded = optimizeBounded({ objective, bounds: [[0, 1]], restarts: 1 });
  assert.equal(bounded.restarts.length, 1);
  assert.ok(Number.isFinite(bounded.bestValue));
  assert.equal(bounded.restarts[0].differentialEvolution.optimizer, "differential_evolution");
  assert.equal(bounded.restarts[0].nelderMead.optimizer, "nelder_mead");

  const defaultRestarts = optimizeBounded({
    objective,
    bounds: [[0, 1]],
    differentialEvolution: { maxEvaluations: 8, populationSize: 4 },
    nelderMead: { maxEvaluations: 5 },
  });
  assert.equal(defaultRestarts.restarts.length, 3);
  assert.equal(defaultRestarts.starts.length, 3);
  assert.equal(defaultRestarts.seed, 0);

  const truncated = differentialEvolution({
    objective,
    bounds: [[0, 1]],
    populationSize: 4,
    maxEvaluations: 8,
    initialPopulation: [[0.1], [0.2], [0.3], [0.4], [0.5]],
  });
  assert.equal(truncated.starts.length, 4);
  assert.deepEqual(truncated.starts, [[0.1], [0.2], [0.3], [0.4]]);

  const zeroCrossover = differentialEvolution({
    objective: ({ 0: x, 1: y }) => (x - 0.5) ** 2 + (y - 0.5) ** 2,
    bounds: [[0, 1], [0, 1]],
    populationSize: 4,
    maxEvaluations: 8,
    crossoverRate: 0,
    seed: 1,
  });
  assert.equal(zeroCrossover.evaluationCount, 8);
  assert.equal(zeroCrossover.failedCandidates.length, 0);

  const spread = differentialEvolution({
    objective: () => 0,
    bounds: [[0, 1]],
    populationSize: 4,
    maxEvaluations: 20,
    tolerance: 1,
    objectiveTolerance: 1,
  });
  assert.equal(spread.converged, true);
  assert.equal(spread.terminationReason, "converged_spread");

  const simplex = nelderMead({
    objective: () => 0,
    bounds: [[0, 1]],
    maxEvaluations: 20,
    tolerance: 1,
    objectiveTolerance: 1,
  });
  assert.equal(simplex.converged, true);
  assert.equal(simplex.terminationReason, "converged_simplex");

  const upperStart = nelderMead({
    objective,
    bounds: [[0, 1]],
    start: [1],
    initialStep: 0.05,
    maxEvaluations: 20,
  });
  assert.deepEqual(upperStart.starts, [[1], [0.95]]);

  const multi = optimizeBounded({
    objective,
    bounds: [[0, 1]],
    restarts: 2,
    start: [0.5],
    differentialEvolution: { maxEvaluations: 8, populationSize: 4 },
    nelderMead: { maxEvaluations: 5 },
  });
  assert.deepEqual(multi.restarts[0].starts.differentialEvolution[0], [0.5]);
  assert.notDeepEqual(multi.restarts[1].starts.differentialEvolution[0], [0.5]);
  assert.equal(multi.bestValue, Math.min(...multi.restarts.map((restart) => restart.bestValue)));
});

test("identifiability covers near-optima, slices, scales, aliases and thresholds", () => {
  const base = {
    parameters: { x: 0.5 },
    bounds: { x: [0, 1] },
    evaluator: ({ x }) => [x, 2 * x],
  };
  const emptyOptimization = analyzeIdentifiability({ ...base, optimization: {} });
  assert.deepEqual(emptyOptimization.nearOptima, { bestValue: null, tolerance: null, optima: [], distinctCount: 0 });
  const emptyRestarts = analyzeIdentifiability({ ...base, optimization: { restarts: [] } });
  assert.equal(emptyRestarts.nearOptima.distinctCount, 0);

  const slices = analyzeIdentifiability({
    ...base,
    objectiveSlices: ["x"],
    objective: ({ x }) => (x - 0.5) ** 2,
  });
  assert.equal(slices.objectiveSlices.length, 1);
  assert.equal(slices.objectiveSlices[0].values.length, 9);
  assert.equal(slices.objectiveSlices[0].status, "completed");
  assert.equal(slices.objectiveSlices[0].minimumIndex, 4);
  assert.equal(slices.objectiveSlices[0].minimumAtBoundary, false);

  const clamped = analyzeIdentifiability({
    parameters: { x: 0.5, y: 0.5 },
    bounds: { x: [0, 1], y: [0, 1] },
    evaluator: ({ x, y }) => [x, y],
    objectiveSlices: { parameters: ["x", "y"], maxParameters: 1, points: 25 },
    objective: ({ x, y }) => (x - 0.5) ** 2 + (y - 0.5) ** 2,
  });
  assert.equal(clamped.objectiveSlices.length, 1);
  assert.equal(clamped.objectiveSlices[0].values.length, 21);

  const scales = analyzeIdentifiability({
    parameters: { x: 0.5 },
    bounds: { x: [0, 1] },
    evaluator: ({ x }) => [0.5 * x, -4 * x],
  });
  assert.deepEqual(scales.jacobian.outputScales, [1, 2]);

  const alias = analyzeIdentifiability({ ...base, finiteDifferenceRelativeStep: 1e-3 });
  assert.ok(Math.abs(alias.jacobian.schemes[0].normalizedStep - 2e-3) < 1e-12);

  const boundary = analyzeIdentifiability({
    parameters: { x: 0.05 },
    bounds: { x: [0, 1] },
    evaluator: ({ x }) => [x],
    boundaryTolerance: 0.1,
  });
  assert.deepEqual(boundary.boundaryHits, [{ parameter: "x", side: "lower", value: 0.05, bound: 0, normalizedDistance: 0.05 }]);
  assert.ok(boundary.warnings.some((warning) => warning.code === "PARAMETER_AT_BOUND"));

  const merged = analyzeIdentifiability({
    ...base,
    optima: [{ parameters: { x: 0.5 }, objectiveValue: 0 }, { parameters: { x: 0.9 }, objectiveValue: 1e-9 }],
    nearOptimumParameterSeparation: 0.5,
  });
  assert.equal(merged.nearOptima.optima.length, 2);
  assert.equal(merged.nearOptima.distinctCount, 1);
  assert.ok(!merged.warnings.some((warning) => warning.code === "MULTIPLE_NEAR_OPTIMA"));

  const correlated = analyzeIdentifiability({
    parameters: { a: 0.5, b: 0.5 },
    bounds: { a: [0, 1], b: [0, 1] },
    evaluator: ({ a, b }) => [a + b, 2 * (a + b)],
    correlationWarning: 0.5,
  });
  assert.ok(correlated.warnings.some((warning) => warning.code === "STRONG_PARAMETER_CORRELATION"));

  const conditioned = analyzeIdentifiability({
    parameters: { a: 0.5, b: 0.5 },
    bounds: { a: [0, 1], b: [0, 1] },
    evaluator: ({ a, b }) => [a, 1e-9 * b],
    conditionWarning: 1e3,
  });
  assert.ok(conditioned.warnings.some((warning) => warning.code === "HIGH_CONDITION_NUMBER"));

  const rank = analyzeIdentifiability({
    parameters: { a: 0.5, b: 0.5 },
    bounds: { a: [0, 1], b: [0, 1] },
    evaluator: ({ a, b }) => [a, 1e-6 * b],
    rankTolerance: 1e-3,
  });
  assert.equal(rank.rank, 1);
  assert.equal(rank.conditionNumber, Infinity);
  assert.equal(rank.covarianceApproximation, null);
  assert.deepEqual(transposeMultiply([[2]]), [[4]]);
});

test("fitting covers measurement fallback, sigma errors, fixed parameters and aliases", () => {
  const observations = [
    { id: "o1", role: "training", independentUnitId: "u1", x: 0, value: 1 },
    { id: "o2", role: "training", independentUnitId: "u2", x: 1, value: 2 },
  ];
  const generic = {
    observations,
    parameterPolicy: "generic_test_adapter",
    parameterWhitelist: ["slope"],
    bounds: { slope: [0, 5] },
    predictor: () => 0,
    differentialEvolution: { maxEvaluations: 20, populationSize: 4 },
    nelderMead: { maxEvaluations: 5 },
  };
  const fallback = fitParameters(generic);
  assert.equal(fallback.status, "NOT_IDENTIFIABLE");
  assert.equal(fallback.method, "exact_log10_least_squares");

  for (const overrides of [
    { sigma: {} },
    { errorModel: { kind: "fixed_gaussian" } },
    { errorModel: { parameter: "missingSigma" } },
    { sigma: () => 0 },
  ]) {
    expectCode(() => fitParameters({
      ...generic,
      method: "censored_gaussian_likelihood",
      ...overrides,
    }), "INVALID_SIGMA", RangeError);
  }

  const fixedFromInitial = fitParameters({
    ...generic,
    initialParameters: { slope: 1, intercept: -0.4 },
  });
  assert.deepEqual(fixedFromInitial.fixedParameters, { intercept: -0.4 });

  const scientific = fitParameters({
    observations: Array.from({ length: 4 }, (_, index) => ({
      id: `o${index}`,
      role: "training",
      independentUnitId: `u${index}`,
      timeHours: index,
      value: 0.3,
    })),
    parameterWhitelist: ["psiMaxLog10PerHour"],
    bounds: { psiMaxLog10PerHour: [0.1, 0.8] },
    predictor: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
    seed: 1,
    restarts: 1,
    differentialEvolution: { maxEvaluations: 200, populationSize: 8 },
    nelderMead: { maxEvaluations: 100 },
  });
  assert.equal(scientific.parameterPolicy, "scientific");
  assert.ok(["FIT_COMPLETED", "FIT_NOT_CONVERGED"].includes(scientific.status));
  assert.ok(Math.abs(scientific.fittedParameters.psiMaxLog10PerHour - 0.3) < 1e-3);

  const nine = Object.fromEntries(Array.from({ length: 9 }, (_, index) => [`p${index}`, [0, 1]]));
  expectCode(() => fitParameters({
    observations,
    parameterPolicy: "generic_test_adapter",
    parameterWhitelist: Object.keys(nine),
    bounds: nine,
    predictor: () => 0,
  }), "PARAMETER_LIMIT_EXCEEDED");

  const drugContext = fitParameters({
    ...generic,
    parameterPolicy: "scientific",
    parameterWhitelist: ["drugs.ampicillin.zMicMgPerL"],
    bounds: { "drugs.ampicillin.zMicMgPerL": [0.1, 10] },
    scientificParameterContext: { drugIds: ["ampicillin"] },
  });
  assert.equal(drugContext.status, "NOT_IDENTIFIABLE");
  const initialContext = fitParameters({
    ...generic,
    parameterPolicy: "scientific",
    parameterWhitelist: ["initialStates.pooled.log10PopulationDensity"],
    bounds: { "initialStates.pooled.log10PopulationDensity": [3, 8] },
    parameterContext: { declaredInitialStates: ["pooled"] },
  });
  assert.equal(initialContext.status, "NOT_IDENTIFIABLE");
  const topLevelContext = fitParameters({
    ...generic,
    parameterPolicy: "scientific",
    parameterWhitelist: ["initialStates.pooled.log10PopulationDensity"],
    bounds: { "initialStates.pooled.log10PopulationDensity": [3, 8] },
    initialStateSeriesIds: ["pooled"],
  });
  assert.equal(topLevelContext.status, "NOT_IDENTIFIABLE");
  const declaredContext = fitParameters({
    ...generic,
    parameterPolicy: "scientific",
    parameterWhitelist: ["initialStates.pooled.log10PopulationDensity"],
    bounds: { "initialStates.pooled.log10PopulationDensity": [3, 8] },
    declaredInitialStates: ["pooled"],
  });
  assert.equal(declaredContext.status, "NOT_IDENTIFIABLE");

  const odObservations = [
    { id: "o1", role: "training", independentUnitId: "u1", timeHours: 0, value: 0.1, measurementType: "OD600" },
    { id: "o2", role: "training", independentUnitId: "u2", timeHours: 1, value: 0.2, measurementType: "OD600" },
  ];
  const odFit = fitParameters({
    ...generic,
    observations: odObservations,
    observationModel: () => ({ predicted: 1 }),
    applyObservationModelToAll: false,
  });
  assert.equal(odFit.status, "NOT_IDENTIFIABLE");
  expectCode(() => fitParameters({
    ...generic,
    observations: odObservations,
    observationModel: () => ({ predicted: "x" }),
  }), "INVALID_NUMBER");
});

function resolvedModel(overrides = {}) {
  return {
    kind: "ResolvedModel",
    ref: {
      id: "ecolab.single-population.regoes-logistic",
      version: "1.0.0",
      implementationId: "regoes-logistic-piecewise-analytic-v1",
      parameterSetId: "base",
      parameterSetVersion: "1.0.0",
    },
    parameters: {
      psiMaxLog10PerHour: 0.3,
      carryingCapacityLog10CfuPerMl: 9,
      drugs: {
        ciprofloxacin: { zMicMgPerL: 1, hillKappa: 2, psiMinLog10PerHour: -1, paperBrothDilutionMicMgPerL: 1 },
      },
    },
    warnings: [],
    ...overrides,
  };
}

function observation(overrides = {}) {
  return {
    observationId: "o-0",
    seriesId: "series-a",
    independentUnitId: "unit-a",
    role: "training",
    timeHours: 0,
    drugId: "ciprofloxacin",
    concentrationMgPerL: 0,
    measurementType: "log10_cfu_per_ml",
    value: 6,
    censoring: "none",
    censoringBounds: null,
    replicate: "r1",
    conditions: {},
    ...overrides,
  };
}

function dataset(observations) {
  return {
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: { datasetId: "dataset-a", title: "Evaluator data" },
    observations,
  };
}

test("model-evaluator covers detection limits, summary aliases, snapshots and protocols", () => {
  const initialStates = {
    "series-a": { log10PopulationDensity: 2 },
    "series-b": { log10PopulationDensity: 2 },
  };
  const multiObservations = [
    observation({ observationId: "a0", seriesId: "series-a", independentUnitId: "unit-a", timeHours: 0, concentrationMgPerL: 100, value: 2 }),
    observation({ observationId: "a5", seriesId: "series-a", independentUnitId: "unit-a", timeHours: 5, concentrationMgPerL: 100, value: 2 }),
    observation({ observationId: "b0", seriesId: "series-b", independentUnitId: "unit-b", timeHours: 0, concentrationMgPerL: 100, value: 2 }),
    observation({ observationId: "b5", seriesId: "series-b", independentUnitId: "unit-b", timeHours: 5, concentrationMgPerL: 100, value: 2 }),
  ];
  const limits = evaluateObservationDataset({
    dataset: dataset(multiObservations),
    resolvedModel: resolvedModel(),
    initialStates,
    detectionLimits: {
      "series-a": { value: 100, unit: "CFU/mL" },
      "series-b": { value: 1000, unit: "CFU/mL" },
    },
    detectionLimitHandling: "report_at_limit",
  });
  assert.equal(limits.series.length, 2);
  assert.equal(limits.series[0].detectionLimitLog10, 2);
  assert.equal(limits.series[0].predictions[1], 2);
  assert.equal(limits.series[1].detectionLimitLog10, 3);
  assert.equal(limits.series[1].predictions[1], 3);

  const ignored = evaluateObservationDataset({
    dataset: dataset(multiObservations),
    resolvedModel: resolvedModel(),
    initialStates,
    detectionLimit: { value: 100, unit: "CFU/mL" },
    detectionLimitHandling: "latent",
  });
  assert.equal(ignored.series[0].detectionLimitLog10, null);
  assert.equal(ignored.series[1].detectionLimitLog10, null);
  assert.ok(ignored.series[0].predictions[1] < 2);
  expectCode(() => evaluateObservationDataset({
    dataset: dataset(multiObservations),
    resolvedModel: resolvedModel(),
    initialStates,
    detectionLimitHandling: "report_at_limit",
  }), "DETECTION_LIMIT_REQUIRED");

  const base = {
    dataset: dataset([observation(), observation({ observationId: "o-1", timeHours: 1 })]),
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { log10PopulationDensity: 6 } },
  };
  assert.equal(createScalarSummaryEvaluator({ ...base, summaryEvaluator: (evaluation) => evaluation.predictions[0] })(), 6);
  expectCode(() => createScalarSummaryEvaluator({ ...base, summary: "x" }), "INVALID_OBJECT");
  expectCode(() => createScalarSummaryEvaluator({ ...base, summary: {} }), "UNSUPPORTED_SCALAR_SUMMARY");
  expectCode(() => createScalarSummaryEvaluator({ ...base, summary: { kind: "prediction", observationId: "" } }), "INVALID_STRING");
  expectCode(() => createScalarSummaryEvaluator({ ...base, summary: { kind: "final_prediction", seriesId: "" } }), "INVALID_STRING");
  expectCode(() => createScalarSummaryEvaluator({ ...base, summarize: "x" }), "INVALID_SUMMARY_CALLBACK");
  expectCode(() => createScalarSummaryEvaluator({ ...base, summarize: () => Number.NaN })(), "NON_FINITE_NUMBER");

  const snapshot = evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { log10PopulationDensity: 5 } },
    context: { snapshot: resolvedModel({ initialStates: { "series-a": { log10PopulationDensity: 7 } } }) },
    observations: [observation(), observation({ observationId: "o-1", timeHours: 1 })],
  });
  assert.equal(snapshot.initialState.log10PopulationDensity, 7);

  const configured = evaluateObservationSeries({
    resolvedModel: resolvedModel({ initialStates: { "series-a": { log10PopulationDensity: 7 } } }),
    initialStates: { "series-a": { log10PopulationDensity: 5 } },
    observations: [observation(), observation({ observationId: "o-1", timeHours: 1 })],
  });
  assert.equal(configured.initialState.log10PopulationDensity, 5);

  const odObservations = [
    observation({ measurementType: "od600", value: 0.1 }),
    observation({ observationId: "o-1", timeHours: 1, measurementType: "od600", value: 0.2 }),
  ];
  expectCode(() => evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { log10PopulationDensity: 6 } },
    observations: odObservations,
    observationModel: () => Number.NaN,
  }), "NON_FINITE_NUMBER");
  let seenContext;
  evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { log10PopulationDensity: 6 } },
    observations: odObservations,
    observationModel: (_reported, _observation, context) => { seenContext = context; return 0.1; },
  });
  assert.deepEqual(Object.keys(seenContext).sort(), [
    "belowDetectionLimit",
    "detectionLimitLog10",
    "latentCfuPerMl",
    "latentLog10PopulationDensity",
    "observationIndex",
    "reportedLog10PopulationDensity",
    "resolvedModel",
    "seriesId",
  ]);

  const duplicateTimes = evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { log10PopulationDensity: 6 } },
    observations: [
      observation({ observationId: "o-0", timeHours: 0, concentrationMgPerL: 0 }),
      observation({ observationId: "o-1", timeHours: 0, concentrationMgPerL: 0 }),
      observation({ observationId: "o-2", timeHours: 1, concentrationMgPerL: 0 }),
    ],
  });
  assert.equal(duplicateTimes.observationCount, 3);
  assert.equal(duplicateTimes.protocol.segments.length, 1);

  const protocol = buildObservationProtocol({
    seriesId: "s",
    drugId: "d",
    exposureRows: [{ timeHours: 0, concentrationMgPerL: 0 }, { timeHours: 1, concentrationMgPerL: 0 }],
  });
  assert.equal(protocol.segments.length, 1);
  assert.equal(protocol.segments[0].start.value, 0);
  assert.equal(protocol.segments[0].end.value, 1);
});

test("dataset-import covers numeric tails, CSV edges, metadata and conditions", () => {
  assert.equal(parseJsonStrict("0"), 0);
  assert.equal(Object.is(parseJsonStrict("-0"), -0), true);
  assert.equal(parseJsonStrict("1.5"), 1.5);
  assert.equal(parseJsonStrict("0.5"), 0.5);
  assert.equal(parseJsonStrict("-0.25"), -0.25);
  for (const text of ["", "   "]) {
    assert.throws(() => parseJsonStrict(text), (error) => error.code === "INVALID_JSON_VALUE" && error.actual === "end of input" && error.path === "$");
  }

  assert.deepEqual(parseCsv('"a"').rows, [["a"]]);
  const bom = parseCsv("\ufeff");
  assert.deepEqual(bom.rows, []);
  assert.equal(bom.stats.bomRemoved, true);
  assert.equal(bom.stats.bytes, 3);
  assert.equal(bom.stats.columnCount, 0);

  assert.deepEqual(parseCsv("12345", { limits: { warningBytes: 5, blockBytes: 10 } }).warnings, []);
  assert.deepEqual(parseCsv("123456", { limits: { warningBytes: 5, blockBytes: 10 } }).warnings.map((warning) => warning.code), ["LARGE_INPUT"]);
  assert.deepEqual(parseCsv("h\n1", { limits: { warningRows: 1, blockRows: 10 } }).warnings, []);
  assert.deepEqual(parseCsv("h\n1\n2", { limits: { warningRows: 1, blockRows: 10 } }).warnings.map((warning) => warning.code), ["MANY_ROWS"]);

  const validDataset = () => dataset([observation()]);
  expectCode(() => normalizeObservationDataset({
    ...validDataset(),
    metadata: { datasetId: "d", title: "t", sourceIds: ["s", "s"] },
  }), "DUPLICATE_SOURCE_ID");
  expectCode(() => normalizeObservationDataset({
    ...validDataset(),
    metadata: { datasetId: "d", title: "t", sourceIds: "s" },
  }), "INVALID_SOURCE_IDS");
  expectCode(() => normalizeObservationDataset({
    ...validDataset(),
    metadata: { datasetId: "d", title: "t", sourceIds: [""] },
  }), "INVALID_STRING");
  expectCode(() => normalizeObservationDataset({ ...validDataset(), extra: 1 }), "UNKNOWN_PROPERTY");
  expectCode(() => normalizeObservationDataset({
    ...validDataset(),
    metadata: { datasetId: "d", title: "t", extra: 1 },
  }), "UNKNOWN_PROPERTY");

  const richConditions = normalizeObservationDataset({
    ...validDataset(),
    observations: [observation({ conditions: { tags: ["a", "b"], flag: true, note: null } })],
  });
  assert.deepEqual(richConditions.observations[0].conditions, { tags: ["a", "b"], flag: true, note: null });
  expectCode(() => normalizeObservationDataset({
    ...validDataset(),
    observations: [observation({ conditions: [] })],
  }), "INVALID_OBJECT");
  expectCode(() => normalizeObservationDataset({
    ...validDataset(),
    observations: [observation({ conditions: { bad: () => {} } })],
  }), "NON_JSON_VALUE");

  const interval = normalizeObservationDataset({
    ...validDataset(),
    observations: [observation({ censoring: "interval", censoringBounds: { lower: 2, upper: 2 } })],
  });
  assert.deepEqual(interval.observations[0].censoringBounds, { lower: 2, upper: 2 });

  const headers = [
    "observationId", "seriesId", "independentUnitId", "role", "timeHours", "drugId",
    "concentrationMgPerL", "measurementType", "value", "censoring", "censoringBounds", "replicate", "conditions",
  ];
  const row = (id, time) => [
    id, "s", "u", "training", String(time), "none", "0", "od600", "0.1", "none", "null", "r", "{}",
  ].join(",");
  const csvText = `${headers.join(",")}\n${row("o1", 0)}\n${row("o2", 1)}\n`;
  const importedCsv = importObservationDataset(csvText, {
    format: "csv",
    datasetMetadata: { datasetId: "d", title: "t" },
    limits: { warningBytes: 1, blockBytes: 10000, warningRows: 1, blockRows: 10 },
  });
  assert.deepEqual(importedCsv.warnings.map((warning) => warning.code), ["LARGE_INPUT", "MANY_ROWS"]);
  assert.equal(importedCsv.stats.columnCount, 13);
  assert.equal(importedCsv.stats.rowCount, 2);

  const bomCsv = importObservationDataset(`\ufeff${csvText}`, { datasetMetadata: { datasetId: "d", title: "t" } });
  assert.equal(bomCsv.format, "csv");
  expectCode(() => importObservationDataset("[1,2]", { format: "auto" }), "INVALID_OBJECT");
  const objectImport = importObservationDataset(validDataset(), { format: "object" });
  assert.deepEqual(objectImport.stats, { bytes: null, rowCount: 1, columnCount: null });
});

test("kill workflow covers defaults, single interior gap, quality failure and drug mismatch", async () => {
  const conditions = {
    organism: "Neisseria gonorrhoeae",
    medium: "GC liquid medium",
    temperatureC: 37,
    treatment: "ciprofloxacin time-kill",
    antibioticExposure: true,
  };
  const makeObservation = (unitId, role, timeHours, concentration, value, drugId = "ciprofloxacin") => ({
    observationId: `${unitId}|t=${timeHours}`,
    seriesId: unitId,
    independentUnitId: unitId,
    role,
    timeHours,
    drugId,
    concentrationMgPerL: concentration,
    measurementType: "log10_cfu_per_ml",
    value,
    censoring: "none",
    censoringBounds: null,
    replicate: "synthetic",
    conditions: { ...conditions, strain: "StrainA" },
  });
  const buildDataset = () => {
    const observations = [];
    for (const [concentration, role] of [[0.01, "training"], [0.05, "training"], [0.2, "validation"], [0.5, "validation"]]) {
      const unitId = `StrainA|C=${concentration}`;
      for (const timeHours of [0, 1, 2, 3, 4]) {
        observations.push(makeObservation(unitId, role, timeHours, concentration, 6 - timeHours * 0.5));
      }
    }
    return {
      schemaVersion: "1.0.0",
      kind: "observation-dataset",
      metadata: { datasetId: "kill-gaps", title: "Kill gaps", conditions: { ...conditions } },
      observations,
    };
  };

  const defaults = buildDataset();
  for (const observation of defaults.observations) delete observation.censoring;
  const facts = assertKillDataset(defaults);
  assert.equal(facts.units.size, 4);

  const missingConditions = buildDataset();
  delete missingConditions.observations[0].conditions;
  expectCode(() => assertKillDataset(missingConditions), "MISSING_REQUIRED_CONDITION");

  const gapped = buildDataset();
  gapped.observations = gapped.observations.filter((row) => !(row.independentUnitId === "StrainA|C=0.01" && row.timeHours === 2));
  const gappedFacts = assertKillDataset(gapped);
  assert.deepEqual(gappedFacts.incompleteUnits, [{ independentUnitId: "StrainA|C=0.01", strain: "StrainA", missingTimes: [2] }]);

  const duplicateId = buildDataset();
  duplicateId.observations[1].observationId = duplicateId.observations[0].observationId;
  await expectRejectCode(runKillWorkflow({ dataset: duplicateId, restarts: 1, bootstrapReplicates: 0, profileLikelihood: false }), "DATASET_QUALITY_FAILED");

  const drugMismatch = buildDataset();
  for (const row of drugMismatch.observations) {
    if (row.independentUnitId === "StrainA|C=0.05") row.drugId = "ampicillin";
  }
  await expectRejectCode(runKillWorkflow({ dataset: drugMismatch, restarts: 1, bootstrapReplicates: 0, profileLikelihood: false }), "DRUG_MISMATCH_PER_STRAIN");
});

test("research workflow covers null prototypes, metadata strings, aliases and reduced runs", async () => {
  const [datasetText, modelRegistry, parameterRegistry, sourceRegistry] = await Promise.all([
    readFile(new URL("data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json", root), "utf8"),
    readFile(new URL("data/registry/model-definitions.json", root), "utf8").then(JSON.parse),
    readFile(new URL("data/registry/parameter-sets.json", root), "utf8").then(JSON.parse),
    readFile(new URL("data/registry/sources.json", root), "utf8").then(JSON.parse),
  ]);
  const dataset = JSON.parse(datasetText);
  const resolvedModel = resolveModelFromRegistries({
    modelRegistry,
    parameterRegistry,
    sourceRegistry,
    modelRef: { id: "ecolab.single-population.regoes-logistic", version: "1.0.0" },
    parameterSetRef: { id: "ecolab.bw25113-m9-regoes-transferred", version: "1.0.0" },
  });

  const runtime = researchWorkflowRuntime({ runtime: Object.create(null) });
  runtime.check();
  await runtime.checkpoint();
  assert.equal(researchWorkflowConfiguration({ optimizer: Object.create(null) }).populationSize, 12);
  await expectRejectCode(runEcolabStage4ResearchWorkflow(Object.assign(Object.create(null), {
    datasetInput: "{}",
    resolvedModel,
    seed: 1,
  })), "UNSUPPORTED_SCHEMA_VERSION");

  const fullMetadata = {
    applicationVersion: "4.0.0",
    runId: "run-1",
    createdAt: "2026-08-21T12:00:00.000Z",
    datasetVersion: "1.0.0",
    contentHash: "a".repeat(64),
  };
  for (const field of Object.keys(fullMetadata)) {
    await expectRejectCode(runEcolabStage4ResearchWorkflow({
      datasetInput: "{}",
      resolvedModel,
      seed: 1,
      ...fullMetadata,
      [field]: "   ",
    }), "INVALID_WORKFLOW_STRING");
  }

  const mutated = structuredClone(dataset);
  mutated.observations[0].conditions = {};
  mutated.observations.splice(1, 1);
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ datasetInput: mutated, resolvedModel, seed: 1 }), "INCOMPLETE_INDEPENDENT_UNIT_TRAJECTORY");

  await expectRejectCode(runEcolabStage4ResearchWorkflow({ dataset: "{}", resolvedModel }), "UNSUPPORTED_SCHEMA_VERSION");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ datasetJson: "{}", resolvedModel }), "UNSUPPORTED_SCHEMA_VERSION");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ datasetInput: "{}", resolvedModel }), "UNSUPPORTED_SCHEMA_VERSION");

  const duplicateId = structuredClone(dataset);
  duplicateId.observations[1].observationId = duplicateId.observations[0].observationId;
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ datasetInput: duplicateId, resolvedModel, seed: 1 }), "DATASET_QUALITY_FAILED");

  const aliases = researchWorkflowConfiguration({
    populationSize: 8,
    differentialEvolutionMaxEvaluations: 100,
    optimizerRestarts: 2,
    nelderMeadMaxEvaluations: 50,
  });
  assert.equal(aliases.populationSize, 8);
  assert.equal(aliases.differentialEvolutionMaxEvaluations, 100);
  assert.equal(aliases.optimizerRestarts, 2);
  assert.equal(aliases.nelderMeadMaxEvaluations, 50);
  assert.equal(researchWorkflowConfiguration({ optimizer: { populationSize: 8 }, populationSize: 6 }).populationSize, 8);

  const tiny = {
    seed: 123456789,
    optimizer: { restarts: 1, populationSize: 4, differentialEvolutionMaxEvaluations: 8, nelderMeadMaxEvaluations: 8 },
    scanPointsPerAxis: 3,
    monteCarloSamples: 4,
    morrisTrajectories: 1,
    morrisLevels: 4,
    sobolSamples: 2,
    sobolBootstrapReplicates: 0,
    identifiabilityProfilePoints: 3,
    profileLikelihoodPoints: 5,
  };
  const modelNoOptional = structuredClone(resolvedModel);
  delete modelNoOptional.intendedUse;
  delete modelNoOptional.researchFitEligible;
  const reduced = await runEcolabStage4ResearchWorkflow({
    ...tiny,
    datasetInput: dataset,
    resolvedModel: modelNoOptional,
    includeMonteCarloSamples: true,
    returnedMonteCarloSamples: 2,
    planId: "custom-plan-id",
  });
  assert.notEqual(reduced.status, "NOT_IDENTIFIABLE");
  assert.equal(reduced.runMetadata.applicationVersion, "unknown");
  assert.equal(reduced.runMetadata.runId, null);
  assert.equal(reduced.runMetadata.settings.baseParameterSetIntendedUse, "unspecified");
  assert.equal(reduced.runMetadata.settings.baseParameterSetResearchFitEligible, null);
  assert.equal(reduced.training.parameterSetUse.intendedUse, "unspecified");
  assert.equal(reduced.training.parameterSetUse.researchFitEligible, null);
  assert.equal(reduced.dataset.sourceArtifactSha256, null);
  assert.equal(reduced.dataset.sourceArtifactSha256Verified, false);
  assert.equal(reduced.dataset.sourceContentHashVerified, false);
  assert.equal("datasetVersion" in reduced.reproducibility, false);
  assert.equal("runId" in reduced.reproducibility, false);
  assert.equal("manifest" in reduced, false);
  assert.equal("methodsSummaryMarkdown" in reduced, false);
  assert.equal("researchPackage" in reduced, false);
  assert.equal(reduced.analyses.monteCarlo.samples.length, 2);
  assert.equal(reduced.lockedPlan.id, "custom-plan-id");

  const development = await runEcolabStage4ResearchWorkflow({
    ...tiny,
    datasetInput: dataset,
    resolvedModel: { ...resolvedModel, researchFitEligible: false },
    developmentComparison: true,
    ...fullMetadata,
  });
  assert.equal(development.validation.role, "development_comparison");
  assert.equal(development.validation.evidenceStatus, "previously_viewed_development_comparison");
  assert.equal(development.validation.untouched, false);
  assert.equal(development.validation.previouslyViewed, true);
  assert.equal(development.validation.eligibleAsValidationEvidence, false);
  assert.equal(development.validation.l4IneligibilityReason, "Previously viewed development data; source plate/well independence is incompletely documented.");
  assert.equal(development.capability.heldOutValidationPerformed, false);
  assert.equal(development.capability.developmentComparisonPerformed, true);
  assert.equal(development.capability.untouched, false);
  assert.equal(development.capability.heldOutValidationEligibleForL4, false);
  assert.equal(development.split.lockedValidation, false);
  assert.equal(development.split.strategy, "declared_training_and_previously_viewed_development_using_legacy_validation_ids");
  assert.equal(development.lockedPlan.analysisKind, "training_profiled_od600_logistic_fit_and_development_comparison");
  assert.equal(development.lockedPlan.notes.evaluationRole, "development_comparison");
  assert.equal(development.training.parameterSetUse.researchFitEligible, false);
  assert.ok(development.warnings.some((warning) => warning.code === "TEACHING_PARAMETER_SET_ONLY"));
  assert.ok(development.warnings.some((warning) => warning.code === "INDEPENDENT_UNIT_DOCUMENTATION_INCOMPLETE" && warning.message.includes("Previously viewed development curves")));
  assert.equal(development.dataset.sourceArtifactSha256, "a".repeat(64));
  assert.equal(development.dataset.sourceArtifactSha256Verified, false);

  await expectRejectCode(runEcolabStage4ResearchWorkflow({
    ...tiny,
    datasetInput: dataset,
    resolvedModel,
    uncertaintyRangeFraction: 0.6,
  }), "INVALID_UNCERTAINTY_RANGE");
});
