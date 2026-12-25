import test from "node:test";
import assert from "node:assert/strict";
import {
  ModelEvaluatorError,
  buildObservationProtocol,
  createObservationDatasetEvaluator,
  createObservationPredictionEvaluator,
  createScalarSummaryEvaluator,
  evaluateObservationDataset,
  evaluateObservationSeries,
} from "../model-evaluator.js";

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
        ciprofloxacin: {
          zMicMgPerL: 1,
          hillKappa: 2,
          psiMinLog10PerHour: -1,
          paperBrothDilutionMicMgPerL: 1,
        },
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

const initialStates = {
  "series-a": { log10PopulationDensity: 6 },
  "series-b": { log10PopulationDensity: 5 },
};

const baseObservations = [observation(), observation({ observationId: "o-1", timeHours: 1 })];

test("ModelEvaluatorError defaults path to null and keeps explicit details", () => {
  const bare = new ModelEvaluatorError("BARE", "No details.");
  assert.equal(bare.name, "ModelEvaluatorError");
  assert.equal(bare.code, "BARE");
  assert.equal(bare.path, null);
  assert.equal(bare.actual, undefined);
  const detailed = new ModelEvaluatorError("DETAILED", "Details.", { path: "options", actual: 7 });
  assert.equal(detailed.path, "options");
  assert.equal(detailed.actual, 7);
});

test("evaluator rejects malformed options, observations, and series identities", () => {
  for (const value of [null, undefined, [], "options", 42]) {
    assert.throws(() => evaluateObservationSeries(value), { code: "INVALID_OBJECT" });
  }
  const nullProto = Object.assign(Object.create(null), {});
  assert.throws(() => evaluateObservationSeries(nullProto), { code: "EMPTY_OBSERVATION_SERIES" });
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [] }),
    { code: "EMPTY_OBSERVATION_SERIES" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: "x" }),
    { code: "EMPTY_OBSERVATION_SERIES" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [null] }),
    { code: "INVALID_OBJECT" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ observationId: "" })] }),
    { code: "INVALID_STRING" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ seriesId: 42 })] }),
    { code: "INVALID_STRING" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ drugId: " " })] }),
    { code: "INVALID_STRING" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ seriesId: "__proto__" })] }),
    { code: "UNSAFE_OBJECT_KEY" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ drugId: "constructor" })] }),
    { code: "UNSAFE_OBJECT_KEY" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ timeHours: NaN })] }),
    { code: "NON_FINITE_NUMBER" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ timeHours: -1 })] }),
    { code: "NEGATIVE_TIME" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ concentrationMgPerL: "x" })] }),
    { code: "NON_FINITE_NUMBER" },
  );
  assert.throws(
    () => evaluateObservationSeries({ resolvedModel: resolvedModel(), initialStates, observations: [observation({ concentrationMgPerL: -1 })] }),
    { code: "NEGATIVE_CONCENTRATION" },
  );
  assert.throws(
    () => evaluateObservationSeries({
      resolvedModel: resolvedModel(),
      initialStates,
      observations: [observation(), observation({ observationId: "o-1", timeHours: 1, seriesId: "series-b" })],
    }),
    { code: "MIXED_SERIES" },
  );
  assert.throws(
    () => evaluateObservationSeries({
      resolvedModel: resolvedModel(),
      initialStates,
      observations: [
        observation(),
        observation({ observationId: "o-1", timeHours: 0, concentrationMgPerL: 10 }),
        observation({ observationId: "o-2", timeHours: 1, concentrationMgPerL: 10 }),
      ],
    }),
    { code: "CONFLICTING_EXPOSURE_AT_TIME" },
  );
});

test("evaluator rejects malformed overrides and unsafe initial states", () => {
  const base = { resolvedModel: resolvedModel(), initialStates, observations: baseObservations };
  assert.throws(() => evaluateObservationSeries({ ...base, overrides: { x: () => {} } }), { code: "NON_JSON_VALUE" });
  const cyclic = { label: "loop" };
  cyclic.self = cyclic;
  assert.throws(() => evaluateObservationSeries({ ...base, overrides: cyclic }), { code: "CYCLIC_VALUE" });
  const sparse = [];
  sparse[1] = 1;
  assert.throws(() => evaluateObservationSeries({ ...base, overrides: { x: sparse } }), { code: "SPARSE_ARRAY" });
  assert.throws(() => evaluateObservationSeries({ ...base, overrides: { x: new Date() } }), { code: "NON_JSON_VALUE" });
  const unsafe = JSON.parse('{"__proto__":1}');
  assert.throws(() => evaluateObservationSeries({ ...base, overrides: unsafe }), { code: "UNSAFE_OBJECT_KEY" });

  const unsafeInitial = JSON.parse('{"__proto__":{"log10PopulationDensity":6}}');
  assert.throws(
    () => evaluateObservationSeries({ ...base, initialStates: unsafeInitial }),
    { code: "UNSAFE_OBJECT_KEY" },
  );
  assert.throws(
    () => evaluateObservationSeries({ ...base, resolvedModel: resolvedModel({ initialStates: [] }) }),
    { code: "INVALID_OBJECT" },
  );
  assert.throws(
    () => evaluateObservationSeries({ ...base, initialStates: { "series-a": { log10PopulationDensity: "x" } } }),
    { code: "NON_FINITE_NUMBER" },
  );
  assert.throws(
    () => evaluateObservationSeries({ ...base, initialStates: { "series-a": {} } }),
    { code: "INITIAL_LATENT_STATE_REQUIRED" },
  );
});

test("observation protocol validation covers exposure rows, time zero, and builders", () => {
  assert.throws(() => buildObservationProtocol(null), { code: "INVALID_OBJECT" });
  assert.throws(
    () => buildObservationProtocol({ seriesId: "s", drugId: "d", exposureRows: [] }),
    { code: "INSUFFICIENT_EXPOSURE_TIMES" },
  );
  assert.throws(
    () => buildObservationProtocol({ seriesId: "s", drugId: "d", exposureRows: [{ timeHours: 0, concentrationMgPerL: 0 }] }),
    { code: "INSUFFICIENT_EXPOSURE_TIMES" },
  );
  assert.throws(
    () => buildObservationProtocol({
      seriesId: "s",
      drugId: "d",
      exposureRows: [
        { timeHours: 1, concentrationMgPerL: 0 },
        { timeHours: 2, concentrationMgPerL: 0 },
      ],
    }),
    { code: "INITIAL_TIME_REQUIRED" },
  );

  const base = { resolvedModel: resolvedModel(), initialStates, observations: baseObservations };
  assert.throws(
    () => evaluateObservationSeries({ ...base, protocolBuilder: "x" }),
    { code: "INVALID_PROTOCOL_BUILDER" },
  );
  assert.throws(
    () => evaluateObservationSeries({ ...base, protocolBuilders: { "series-a": "x" } }),
    { code: "INVALID_PROTOCOL_BUILDER" },
  );
  assert.throws(
    () => evaluateObservationSeries({ ...base, protocolBuilder: async () => ({}) }),
    { code: "ASYNC_PROTOCOL_BUILDER_NOT_SUPPORTED" },
  );
  assert.throws(
    () => evaluateObservationSeries({
      ...base,
      protocolBuilder: () => ({
        kind: "piecewise_constant",
        drugId: "other",
        segments: [{
          start: { value: 0, unit: "h" },
          end: { value: 1, unit: "h" },
          concentration: { value: 0, unit: "mg/L" },
        }],
      }),
    }),
    { code: "PROTOCOL_DRUG_MISMATCH" },
  );
  const built = evaluateObservationSeries({
    ...base,
    protocolBuilders: {
      "series-a": () => ({
        kind: "piecewise_constant",
        drugId: "ciprofloxacin",
        segments: [{
          start: { value: 0, unit: "h" },
          end: { value: 1, unit: "h" },
          concentration: { value: 0, unit: "mg/L" },
        }],
      }),
    },
  });
  assert.equal(built.seriesId, "series-a");
});

test("initial state resolution supports single-series shortcuts and contextual snapshots", () => {
  const single = evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialState: { log10PopulationDensity: 6 },
    observations: baseObservations,
  });
  assert.equal(single.initialState.log10PopulationDensity, 6);

  const contextual = evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { log10PopulationDensity: 5 } },
    context: {
      resolvedModel: resolvedModel({ initialStates: { "series-a": { log10PopulationDensity: 7 } } }),
    },
    observations: baseObservations,
  });
  assert.equal(contextual.initialState.log10PopulationDensity, 7);

  const fromSeriesKey = evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates,
    series: baseObservations,
  });
  assert.equal(fromSeriesKey.observationCount, 2);

  const population = evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { populationDensity: { value: 1e6, unit: "CFU/mL" } } },
    observations: baseObservations,
  });
  assert.ok(Math.abs(population.initialState.log10PopulationDensity - 6) < 1e-12);
});

test("detection limit handling covers aliases, per-series limits, and missing limits", () => {
  const observations = [
    observation({ concentrationMgPerL: 100, value: 2 }),
    observation({ observationId: "o-1", timeHours: 5, concentrationMgPerL: 100, value: 2 }),
  ];
  const base = {
    resolvedModel: resolvedModel(),
    initialStates: { "series-a": { log10PopulationDensity: 2 } },
    observations,
  };
  const perSeries = evaluateObservationSeries({
    ...base,
    detectionLimits: { "series-a": { value: 100, unit: "CFU/mL" } },
    detectionLimitHandling: "flag_only",
  });
  assert.equal(perSeries.detectionLimitHandling, "latent");
  assert.ok(perSeries.detectionLimitLog10 !== null);
  const shared = evaluateObservationSeries({
    ...base,
    sharedDetectionLimit: { value: 100, unit: "CFU/mL" },
    detectionHandling: "floor_at_limit",
  });
  assert.equal(shared.detectionLimitHandling, "report_at_limit");
  const substituted = evaluateObservationSeries({
    ...base,
    detectionLimit: { value: 100, unit: "CFU/mL" },
    detectionLimitHandling: "substitute_limit",
  });
  assert.equal(substituted.detectionLimitHandling, "report_at_limit");
  assert.throws(
    () => evaluateObservationSeries({ ...base, detectionLimitHandling: "magic" }),
    { code: "INVALID_DETECTION_LIMIT_HANDLING" },
  );
  assert.throws(
    () => evaluateObservationSeries({ ...base, detectionLimitHandling: "report_at_limit" }),
    { code: "DETECTION_LIMIT_REQUIRED" },
  );
});

test("OD observation models reject negative predictions and alias options work", () => {
  const odObservations = [
    observation({ measurementType: "od600", value: 0.1 }),
    observation({ observationId: "o-1", timeHours: 1, measurementType: "od600", value: 0.2 }),
  ];
  assert.throws(
    () => evaluateObservationSeries({
      resolvedModel: resolvedModel(),
      initialStates,
      observations: odObservations,
      observationModel: () => -1,
    }),
    { code: "NEGATIVE_OD_PREDICTION" },
  );
  const viaAlias = evaluateObservationSeries({
    resolvedModel: resolvedModel(),
    initialStates,
    observations: odObservations,
    observationModel: (_reported, _observation, context) => context.latentCfuPerMl / 1e7,
  });
  assert.equal(viaAlias.predictions[0], 0.1);
});

test("dataset evaluation rejects empty datasets and scalar summaries cover all kinds", () => {
  assert.throws(
    () => evaluateObservationDataset({
      resolvedModel: resolvedModel(),
      initialStates,
      dataset: dataset([]),
    }),
    { code: "EMPTY_DATASET" },
  );

  const base = {
    resolvedModel: resolvedModel(),
    initialStates,
    dataset: dataset(baseObservations),
  };
  const evaluator = createObservationDatasetEvaluator(base);
  const baseline = evaluator();
  const contextual = evaluator({}, { resolvedModel: resolvedModel({ initialStates: { "series-a": { log10PopulationDensity: 7 } } }) });
  assert.ok(contextual.predictions[0] > baseline.predictions[0]);
  assert.deepEqual(createObservationPredictionEvaluator(base)(), baseline.predictions);

  const prediction = createScalarSummaryEvaluator({
    ...base,
    summary: { kind: "prediction", observationId: "o-1" },
  });
  assert.equal(prediction(), baseline.predictions[1]);
  assert.throws(
    () => createScalarSummaryEvaluator({ ...base, summary: { kind: "prediction", observationId: "missing" } })(),
    { code: "SUMMARY_OBSERVATION_NOT_FOUND" },
  );
  const mean = createScalarSummaryEvaluator({ ...base, summary: { kind: "mean_prediction" } });
  assert.equal(mean(), (baseline.predictions[0] + baseline.predictions[1]) / 2);
  assert.throws(
    () => createScalarSummaryEvaluator({ ...base, summary: { kind: "final_prediction", seriesId: "missing" } })(),
    { code: "SUMMARY_SERIES_NOT_FOUND" },
  );
  assert.throws(
    () => createScalarSummaryEvaluator({ ...base, summary: { kind: "unknown" } }),
    { code: "UNSUPPORTED_SCALAR_SUMMARY" },
  );
  assert.throws(
    () => createScalarSummaryEvaluator({ ...base, summarize: "x" }),
    { code: "INVALID_SUMMARY_CALLBACK" },
  );
  assert.throws(
    () => createScalarSummaryEvaluator({ ...base, summarize: async () => 1 })(),
    { code: "ASYNC_SUMMARY_NOT_SUPPORTED" },
  );
  const custom = createScalarSummaryEvaluator({
    ...base,
    scalarSummary: (evaluation) => evaluation.predictions[0],
  });
  assert.equal(custom(), baseline.predictions[0]);
});
