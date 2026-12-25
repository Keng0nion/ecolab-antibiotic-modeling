import test from "node:test";
import assert from "node:assert/strict";
import { fitParameters } from "../fitting.js";

function observation(overrides = {}) {
  return {
    id: "o1",
    role: "training",
    independentUnitId: "u1",
    x: 0,
    value: 1,
    measurementType: "log10_cfu",
    ...overrides,
  };
}

const observations = [0, 1, 2, 3].map((x, index) => observation({
  id: `o${index}`,
  independentUnitId: `u${index}`,
  x,
  value: 2.5 * x - 0.4,
}));

function base(overrides = {}) {
  return {
    observations: observations.slice(0, 1),
    parameterPolicy: "generic_test_adapter",
    parameterWhitelist: ["slope"],
    bounds: { slope: [0, 5] },
    predictor: () => 0,
    ...overrides,
  };
}

function tiny(overrides = {}) {
  return base({
    differentialEvolution: { maxEvaluations: 20, populationSize: 4 },
    nelderMead: { maxEvaluations: 5 },
    ...overrides,
  });
}

test("fitParameters rejects invalid options, observation containers, and roles", () => {
  for (const value of [null, undefined, "options", 42]) {
    assert.throws(() => fitParameters(value), { code: "INVALID_OPTIONS" });
  }
  assert.throws(() => fitParameters({ observations: [] }), { code: "INVALID_OBSERVATIONS" });
  assert.throws(() => fitParameters({ observations: "x" }), { code: "INVALID_OBSERVATIONS" });
  assert.throws(() => fitParameters({ observations: [null] }), { code: "INVALID_OBSERVATION" });
  assert.throws(() => fitParameters({ observations: [[]] }), { code: "INVALID_OBSERVATION" });
  assert.throws(() => fitParameters({ observations: ["x"] }), { code: "INVALID_OBSERVATION" });
  assert.throws(() => fitParameters(base({ observations: [observation({ role: undefined })] })), {
    code: "TRAINING_ROLE_REQUIRED",
  });
  assert.throws(() => fitParameters(base({ observations: [observation({ role: "unknown" })] })), {
    code: "TRAINING_ROLE_REQUIRED",
  });
  assert.throws(() => fitParameters(base({ observations: [observation({ role: "test" })] })), {
    code: "VALIDATION_DATA_IN_FIT",
  });
  assert.throws(() => fitParameters(base({ observations: [observation({ role: "holdout" })] })), {
    code: "VALIDATION_DATA_IN_FIT",
  });
  assert.throws(() => fitParameters(base({ observations: [observation({ role: "validation" })] })), {
    code: "VALIDATION_DATA_IN_FIT",
  });

  for (const roleField of [
    { role: undefined, dataRole: "training" },
    { role: undefined, split: "train" },
    { role: undefined, partition: "training-calibration" },
  ]) {
    const result = fitParameters(tiny({ observations: [observation(roleField)] }));
    assert.equal(result.status, "NOT_IDENTIFIABLE");
  }
});

test("fitParameters validates parameter policy, context, whitelist, and limits", () => {
  assert.throws(() => fitParameters(base({ parameterPolicy: "other" })), { code: "INVALID_PARAMETER_POLICY" });
  assert.throws(
    () => fitParameters(base({ parameterPolicy: "scientific", parameterContext: [] })),
    { code: "INVALID_PARAMETER_CONTEXT" },
  );
  assert.throws(
    () => fitParameters(base({ parameterPolicy: "scientific", parameterContext: "x" })),
    { code: "INVALID_PARAMETER_CONTEXT" },
  );
  assert.throws(() => fitParameters(base({ parameterWhitelist: undefined })), { code: "PARAMETER_WHITELIST_REQUIRED" });
  assert.throws(() => fitParameters(base({ parameterWhitelist: [] })), { code: "PARAMETER_WHITELIST_REQUIRED" });
  assert.throws(() => fitParameters(base({ parameterWhitelist: "slope" })), { code: "PARAMETER_WHITELIST_REQUIRED" });
  assert.throws(() => fitParameters(base({ parameterWhitelist: ["slope", "slope"] })), { code: "DUPLICATE_PARAMETER" });
  assert.throws(() => fitParameters(base({ parameterWhitelist: [""] })), { code: "INVALID_PARAMETER_NAME" });
  assert.throws(() => fitParameters(base({ parameterWhitelist: [42] })), { code: "INVALID_PARAMETER_NAME" });
  assert.throws(() => fitParameters(base({ maxParameters: 0 })), { code: "INVALID_PARAMETER_LIMIT" });
  assert.throws(() => fitParameters(base({ maxParameters: 1.5 })), { code: "INVALID_PARAMETER_LIMIT" });
  assert.throws(() => fitParameters(base({ maxParameters: 13 })), { code: "HARD_PARAMETER_LIMIT_EXCEEDED" });
  assert.throws(
    () => fitParameters(base({
      parameterWhitelist: ["slope", "intercept"],
      bounds: { slope: [0, 5], intercept: [-2, 2] },
      maxParameters: 1,
    })),
    { code: "PARAMETER_LIMIT_EXCEEDED" },
  );

  const viaWhitelist = fitParameters(tiny({ parameterWhitelist: undefined, whitelist: ["slope"] }));
  assert.equal(viaWhitelist.status, "NOT_IDENTIFIABLE");

  const viaResolvedModel = fitParameters(tiny({
    parameterPolicy: "scientific",
    parameterWhitelist: ["drugs.ampicillin.zMicMgPerL"],
    bounds: { "drugs.ampicillin.zMicMgPerL": [0.1, 10] },
    resolvedModel: { parameters: { drugs: { ampicillin: {} } } },
  }));
  assert.equal(viaResolvedModel.status, "NOT_IDENTIFIABLE");

  const scientificDefault = fitParameters(tiny({
    parameterPolicy: "scientific",
    parameterWhitelist: ["psiMaxLog10PerHour"],
    bounds: { psiMaxLog10PerHour: [0.1, 0.8] },
    initialStates: { pooled: {} },
  }));
  assert.equal(scientificDefault.status, "NOT_IDENTIFIABLE");
});

test("fitParameters validates bounds, initial values, fixed parameters, and transforms", () => {
  for (const bounds of [undefined, null, "x", 42]) {
    assert.throws(() => fitParameters(base({ bounds })), { code: "PARAMETER_BOUNDS_REQUIRED" });
  }
  assert.throws(() => fitParameters(base({ bounds: { slope: [5, 0] } })), { code: "INVALID_PARAMETER_BOUNDS" });
  assert.throws(() => fitParameters(base({ bounds: { slope: [0, NaN] } })), { code: "INVALID_PARAMETER_BOUNDS" });
  assert.throws(() => fitParameters(base({ bounds: { slope: [0] } })), { code: "INVALID_PARAMETER_BOUNDS" });
  assert.throws(() => fitParameters(base({ bounds: {} })), { code: "INVALID_PARAMETER_BOUNDS" });
  assert.equal(fitParameters(tiny({ bounds: { slope: { lower: 0, upper: 5 } } })).status, "NOT_IDENTIFIABLE");
  assert.equal(fitParameters(tiny({ bounds: { slope: { min: 0, max: 5 } } })).status, "NOT_IDENTIFIABLE");

  for (const initialParameters of [[], "x", 42]) {
    assert.throws(
      () => fitParameters(base({ initialParameters })),
      { code: "INVALID_INITIAL_PARAMETERS" },
    );
  }
  assert.throws(
    () => fitParameters(base({ initialParameters: { slope: 9 } })),
    { code: "INITIAL_PARAMETER_OUT_OF_BOUNDS" },
  );
  assert.throws(
    () => fitParameters(base({ initialParameters: { slope: NaN } })),
    { code: "INVALID_NUMBER" },
  );
  assert.equal(fitParameters(tiny({ start: { slope: 1 } })).status, "NOT_IDENTIFIABLE");

  for (const fixedParameters of [[], "x", 42]) {
    assert.throws(
      () => fitParameters(base({ fixedParameters })),
      { code: "INVALID_FIXED_PARAMETERS" },
    );
  }
  const viaBase = fitParameters(tiny({ baseParameters: { intercept: -0.4 } }));
  assert.deepEqual(viaBase.fixedParameters, { intercept: -0.4 });
  const viaParameters = fitParameters(tiny({ parameters: { intercept: -0.4 } }));
  assert.deepEqual(viaParameters.fixedParameters, { intercept: -0.4 });

  for (const optimizationTransforms of [[], "x", 42]) {
    assert.throws(
      () => fitParameters(base({ optimizationTransforms })),
      { code: "INVALID_OPTIMIZATION_TRANSFORMS" },
    );
  }
  assert.throws(
    () => fitParameters(base({ optimizationTransforms: { other: "log" } })),
    { code: "UNKNOWN_OPTIMIZATION_TRANSFORM" },
  );
  assert.throws(
    () => fitParameters(base({ optimizationTransforms: { slope: "sqrt" } })),
    { code: "INVALID_OPTIMIZATION_TRANSFORM" },
  );
  assert.throws(
    () => fitParameters(base({ optimizationTransforms: { slope: "log" } })),
    { code: "INVALID_OPTIMIZATION_TRANSFORM_BOUNDS" },
  );
  assert.throws(
    () => fitParameters(base({
      bounds: { slope: [-5, 1] },
      optimizationTransforms: { slope: "negative_log" },
    })),
    { code: "INVALID_OPTIMIZATION_TRANSFORM_BOUNDS" },
  );
  const negativeLog = fitParameters(tiny({
    bounds: { slope: [-5, -0.1] },
    initialParameters: { slope: -1 },
    optimizationTransforms: { slope: "negative_log" },
  }));
  assert.equal(negativeLog.status, "NOT_IDENTIFIABLE");
});

test("fitParameters validates predictor, evaluator, observation model, and prediction shapes", () => {
  assert.throws(() => fitParameters(base({ predictor: undefined })), { code: "PREDICTOR_REQUIRED" });
  assert.throws(
    () => fitParameters(base({ predictor: undefined, evaluator: "x" })),
    { code: "PREDICTOR_REQUIRED" },
  );
  assert.throws(
    () => fitParameters(tiny({ observations: observations.slice(0, 2), evaluator: () => "x" })),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  assert.throws(
    () => fitParameters(tiny({ observations: observations.slice(0, 2), evaluator: () => [0] })),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  const viaEvaluator = fitParameters(tiny({
    observations: observations.slice(0, 2),
    predictor: undefined,
    evaluator: () => [0, 0],
  }));
  assert.equal(viaEvaluator.status, "NOT_IDENTIFIABLE");

  for (const badPrediction of ["x", null]) {
    assert.throws(
      () => fitParameters(tiny({ observations: observations.slice(0, 2), predictor: () => badPrediction })),
      { code: "INVALID_PREDICTION" },
    );
  }
  assert.throws(
    () => fitParameters(tiny({ observations: observations.slice(0, 2), predictor: () => ({ predicted: "x" }) })),
    { code: "INVALID_NUMBER" },
  );
  for (const key of [
    "predicted",
    "value",
    "mean",
    "predictedValue",
    "predictedLog10",
    "log10Value",
    "log10PopulationDensity",
  ]) {
    const result = fitParameters(tiny({
      observations: observations.slice(0, 2),
      predictor: () => ({ [key]: 1 }),
    }));
    assert.equal(result.status, "NOT_IDENTIFIABLE");
  }

  for (const kindField of [
    { measurementType: "OD600" },
    { measurementType: undefined, measurement: "optical_density" },
    { measurementType: undefined, observable: "optical density" },
    { measurementType: undefined, scale: "od" },
    { measurementType: undefined, unit: "OD600" },
  ]) {
    assert.throws(
      () => fitParameters(base({ observations: [observation(kindField)] })),
      { code: "OD_OBSERVATION_MODEL_REQUIRED" },
    );
  }
  const odWithModel = fitParameters(tiny({
    observations: [observation({ measurementType: "OD600" }), observation({ id: "o2", measurementType: "OD600" })],
    observationModel: () => 1,
  }));
  assert.equal(odWithModel.status, "NOT_IDENTIFIABLE");
  const allWithModel = fitParameters(tiny({
    observations: observations.slice(0, 2),
    observationModel: () => 1,
    applyObservationModelToAll: true,
  }));
  assert.equal(allWithModel.status, "NOT_IDENTIFIABLE");
  assert.throws(
    () => fitParameters(tiny({
      observations: observations.slice(0, 2),
      observationModel: () => "bad",
      applyObservationModelToAll: true,
    })),
    { code: "INVALID_PREDICTION" },
  );
});

test("fitParameters handles censoring descriptors, observed-value aliases, and sigma sources", () => {
  for (const censoring of ["left", "left_censored", "below", "<", "right", "right_censored", "above", ">", "interval_censored"]) {
    assert.throws(
      () => fitParameters(base({ observations: [observation({ censoring, upper: 0, lower: 0 })] })),
      { code: "CENSORED_DATA_REQUIRE_LIKELIHOOD" },
    );
  }
  assert.throws(
    () => fitParameters(base({ observations: [observation({ censoring: { type: "left", upper: 0 } })] })),
    { code: "CENSORED_DATA_REQUIRE_LIKELIHOOD" },
  );
  assert.throws(
    () => fitParameters(base({ observations: [observation({ censoringType: "right", lower: 0 })] })),
    { code: "CENSORED_DATA_REQUIRE_LIKELIHOOD" },
  );
  assert.throws(
    () => fitParameters(base({ observations: [observation({ censorType: "interval_censored", lower: 0, upper: 1 })] })),
    { code: "CENSORED_DATA_REQUIRE_LIKELIHOOD" },
  );
  for (const censoring of ["none", "uncensored", "observed", "exact"]) {
    const result = fitParameters(tiny({ observations: [observation({ censoring })] }));
    assert.equal(result.status, "NOT_IDENTIFIABLE");
  }

  for (const valueField of [
    { value: undefined, observed: 1 },
    { value: undefined, observedValue: 1 },
    { value: undefined, log10Value: 1 },
    { value: undefined, observedLog10: 1 },
    { value: undefined, censoring: { type: "exact", value: 1 } },
  ]) {
    const result = fitParameters(tiny({
      observations: [observation(valueField), observation({ id: "o2", ...valueField })],
    }));
    assert.equal(result.status, "NOT_IDENTIFIABLE");
  }

  const exactRows = [observation({ value: 1 }), observation({ id: "o2", value: 2 })];
  for (const sigmaOptions of [
    { sigma: 0.5 },
    { sigma: () => 0.5 },
    { errorModel: 0.5 },
    { errorModel: { sigma: 0.5 } },
    { errorModel: { standardDeviation: 0.5 } },
    { errorModel: { parameter: "sigmaParam" }, fixedParameters: { sigmaParam: 0.5 } },
  ]) {
    const result = fitParameters(tiny({
      observations: exactRows,
      method: "censored_gaussian_likelihood",
      ...sigmaOptions,
    }));
    assert.ok(["FIT_COMPLETED", "FIT_NOT_CONVERGED"].includes(result.status));
  }
  for (const sigma of [0, -1, NaN, "x"]) {
    assert.throws(
      () => fitParameters(tiny({ observations: exactRows, method: "censored_gaussian_likelihood", sigma })),
      { code: "INVALID_SIGMA" },
    );
  }
});

test("fitParameters normalizes method aliases and defaults seed and restarts", () => {
  for (const method of ["least_squares", "log10_least_squares", "exact_log10_least_squares", "sse", "least-squares", "log10 least squares"]) {
    const result = fitParameters(tiny({ method }));
    assert.equal(result.method, "exact_log10_least_squares");
  }
  for (const method of ["censored_gaussian", "censored_gaussian_likelihood", "gaussian_likelihood", "negative_log_likelihood", "nll", "censored-gaussian"]) {
    const result = fitParameters(tiny({
      observations: [observation({ value: 1 }), observation({ id: "o2", value: 2 })],
      method,
      sigma: 0.5,
    }));
    assert.equal(result.method, "censored_gaussian_likelihood");
  }
  assert.throws(() => fitParameters(base({ method: "magic" })), { code: "INVALID_FITTING_METHOD" });
  assert.equal(fitParameters(tiny({ objective: "nll", observations: [observation({ value: 1 }), observation({ id: "o2", value: 2 })], sigma: 0.5 })).method, "censored_gaussian_likelihood");
  assert.equal(fitParameters(tiny({ loss: "sse" })).method, "exact_log10_least_squares");

  const defaulted = fitParameters(base({
    observations: observations.slice(0, 2),
    predictor: (parameters, row) => parameters.slope * row.x,
    differentialEvolution: { maxEvaluations: 20, populationSize: 4 },
    nelderMead: { maxEvaluations: 5 },
  }));
  assert.equal(defaulted.optimization.restarts.length, 3);
  assert.equal(defaulted.optimization.seed, 0);

  const sigmaNamed = fitParameters(tiny({
    observations: observations.slice(0, 2),
    parameterPolicy: "scientific",
    parameterWhitelist: ["errorSigmaLog10"],
    bounds: { errorSigmaLog10: [0.01, 1] },
  }));
  assert.equal(typeof sigmaNamed.fitDiagnostics.sigmaAtLowerBound, "boolean");
});
