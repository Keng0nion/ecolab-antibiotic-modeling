import test from "node:test";
import assert from "node:assert/strict";
import {
  analyzeIdentifiability,
  numericalJacobian,
  transposeMultiply,
} from "../identifiability.js";
import { fingerprintValue, validateLockedPlan } from "../validation.js";

function identifiabilityBase(overrides = {}) {
  return {
    parameters: { x: 0.5 },
    bounds: { x: [0, 1] },
    evaluator: ({ x }) => [x, 2 * x],
    ...overrides,
  };
}

test("identifiability validates inputs, bounds, and parameter aliases", () => {
  for (const value of [null, undefined, "x", 42]) {
    assert.throws(() => analyzeIdentifiability(value), { code: "INVALID_OPTIONS" });
  }
  assert.throws(() => analyzeIdentifiability({}), { code: "PARAMETERS_REQUIRED" });
  assert.throws(() => analyzeIdentifiability({ parameters: [] }), { code: "PARAMETERS_REQUIRED" });
  assert.throws(() => analyzeIdentifiability({ parameters: "x" }), { code: "PARAMETERS_REQUIRED" });
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 0.5 }, parameterWhitelist: [] }),
    { code: "PARAMETERS_REQUIRED" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 0.5 }, parameterWhitelist: "x" }),
    { code: "PARAMETERS_REQUIRED" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 0.5 }, evaluator: () => [1] }),
    { code: "BOUNDS_REQUIRED" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 0.5 }, bounds: "x", evaluator: () => [1] }),
    { code: "BOUNDS_REQUIRED" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: "a" }, bounds: { x: [0, 1] }, evaluator: () => [1] }),
    { code: "INVALID_NUMBER" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 0.5 }, bounds: { x: [1, 0] }, evaluator: () => [1] }),
    { code: "INVALID_BOUNDS" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 0.5 }, bounds: { x: [0, NaN] }, evaluator: () => [1] }),
    { code: "INVALID_BOUNDS" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 0.5 }, bounds: { x: {} }, evaluator: () => [1] }),
    { code: "INVALID_BOUNDS" },
  );
  assert.throws(
    () => analyzeIdentifiability({ parameters: { x: 2 }, bounds: { x: [0, 1] }, evaluator: () => [1] }),
    { code: "PARAMETER_OUT_OF_BOUNDS" },
  );

  const viaBest = analyzeIdentifiability({
    bestParameters: { x: 0.5 },
    bounds: { x: { lower: 0, upper: 1 } },
    evaluator: ({ x }) => [x],
  });
  assert.equal(viaBest.rank, 1);
  const viaFitted = analyzeIdentifiability({
    fittedParameters: { x: 0.5 },
    bounds: { x: { min: 0, max: 1 } },
    evaluator: ({ x }) => [x],
  });
  assert.equal(viaFitted.rank, 1);
});

test("identifiability supports predictor, residual evaluator, and object outputs", () => {
  const viaPredictor = numericalJacobian({
    parameters: { x: 0.5 },
    bounds: { x: [0, 1] },
    predictor: ({ x }, observation) => x * observation.t,
    observations: [{ t: 1 }, { t: 2 }],
  });
  assert.equal(viaPredictor.baseline.length, 2);
  assert.throws(
    () => numericalJacobian({ parameters: { x: 0.5 }, bounds: { x: [0, 1] }, predictor: () => 1 }),
    { code: "EVALUATOR_REQUIRED" },
  );
  const viaResidual = numericalJacobian({
    parameters: { x: 0.5 },
    bounds: { x: [0, 1] },
    residualEvaluator: ({ x }) => [x - 1, x - 2],
  });
  assert.equal(viaResidual.baseline.length, 2);
  assert.throws(
    () => numericalJacobian({ parameters: { x: 0.5 }, bounds: { x: [0, 1] }, evaluator: () => [] }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  assert.throws(
    () => numericalJacobian({ parameters: { x: 0.5 }, bounds: { x: [0, 1] }, evaluator: () => "x" }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  assert.throws(
    () => numericalJacobian({ parameters: { x: 0.5 }, bounds: { x: [0, 1] }, evaluator: () => ["x"] }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  assert.throws(
    () => numericalJacobian({ parameters: { x: 0.5 }, bounds: { x: [0, 1] }, evaluator: () => [null] }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  for (const key of ["residual", "predicted", "value", "mean", "predictedValue"]) {
    const result = numericalJacobian({
      parameters: { x: 0.5 },
      bounds: { x: [0, 1] },
      evaluator: ({ x }) => [{ [key]: x }, { [key]: 2 * x }],
    });
    assert.equal(result.baseline.length, 2);
  }
});

test("numerical Jacobian validates steps, output scales, and output length stability", () => {
  for (const relativeStep of [0, -1, 0.5, 1, NaN, "x"]) {
    assert.throws(
      () => numericalJacobian(identifiabilityBase({ relativeStep })),
      { code: "INVALID_STEP" },
    );
  }
  assert.throws(
    () => numericalJacobian(identifiabilityBase({ outputScales: "x" })),
    { code: "INVALID_OUTPUT_SCALES" },
  );
  assert.throws(
    () => numericalJacobian(identifiabilityBase({ outputScales: [1] })),
    { code: "INVALID_OUTPUT_SCALES" },
  );
  assert.throws(
    () => numericalJacobian(identifiabilityBase({ outputScales: [1, 0] })),
    { code: "INVALID_OUTPUT_SCALES" },
  );
  assert.throws(
    () => numericalJacobian(identifiabilityBase({ outputScales: [1, "x"] })),
    { code: "INVALID_NUMBER" },
  );
  const scaled = numericalJacobian(identifiabilityBase({ outputScales: [2, 4] }));
  assert.deepEqual(scaled.outputScales, [2, 4]);

  assert.throws(
    () => numericalJacobian(identifiabilityBase({
      evaluator: ({ x }) => (x === 0.5 ? [1, 2] : [1]),
    })),
    { code: "EVALUATOR_LENGTH_CHANGED" },
  );
  assert.throws(
    () => numericalJacobian(identifiabilityBase({
      parameters: { x: 0 },
      evaluator: ({ x }) => (x === 0 ? [1, 2] : [1]),
    })),
    { code: "EVALUATOR_LENGTH_CHANGED" },
  );
  assert.throws(
    () => numericalJacobian(identifiabilityBase({
      parameters: { x: 1 },
      evaluator: ({ x }) => (x === 1 ? [1, 2] : [1]),
    })),
    { code: "EVALUATOR_LENGTH_CHANGED" },
  );
});

test("transposeMultiply validates matrices and handles multi-parameter geometry", () => {
  for (const matrix of [null, undefined, "x", [], [[]], [[1, 2], [3]], [[1], "x"]]) {
    assert.throws(() => transposeMultiply(matrix), { code: "INVALID_MATRIX" });
  }
  assert.deepEqual(transposeMultiply([[1, 2], [3, 4]]), [[10, 14], [14, 20]]);

  const three = analyzeIdentifiability({
    parameters: { a: 0.5, b: 0.5, c: 0.5 },
    bounds: { a: [0, 1], b: [0, 1], c: [0, 1] },
    evaluator: ({ a, b, c }) => [a + 2 * b + 3 * c, a - b + c, 2 * a + b - c],
  });
  assert.equal(three.rank, 3);
  assert.equal(three.JtJ.length, 3);
  assert.ok(Number.isFinite(three.conditionNumber));
});

test("identifiability near-optima collection covers restarts, aliases, and filtering", () => {
  const viaRestarts = analyzeIdentifiability(identifiabilityBase({
    optimization: {
      restarts: [
        { bestParameters: { x: 0.5 }, bestValue: 0, seed: 1, restart: 0 },
        { bestParameters: { x: 0.9 }, bestValue: 1e-9, seed: 2, restart: 1 },
      ],
    },
  }));
  assert.equal(viaRestarts.nearOptima.optima.length, 2);
  assert.equal(viaRestarts.nearOptima.distinctCount, 2);
  assert.ok(viaRestarts.warnings.some((warning) => warning.code === "MULTIPLE_NEAR_OPTIMA"));

  const viaBest = analyzeIdentifiability(identifiabilityBase({
    optimization: { bestParameters: { x: 0.5 }, bestValue: 0 },
  }));
  assert.equal(viaBest.nearOptima.optima.length, 1);

  const viaAliases = analyzeIdentifiability(identifiabilityBase({
    nearOptima: [
      { bestParameters: { x: 0.5 }, bestValue: 0 },
      { parameters: { x: 0.9 }, objectiveValue: 1e-9 },
      { parameters: { x: 0.6 }, objectiveValue: NaN },
      { parameters: {}, objectiveValue: 0 },
      { parameters: { x: 0.5 }, objectiveValue: "x" },
    ],
  }));
  assert.equal(viaAliases.nearOptima.optima.length, 2);

  const noOptimization = analyzeIdentifiability(identifiabilityBase({ optimization: "x" }));
  assert.equal(noOptimization.nearOptima.distinctCount, 0);
  const noOptima = analyzeIdentifiability(identifiabilityBase());
  assert.equal(noOptima.nearOptima.distinctCount, 0);
});

test("identifiability objective slices cover missing objective, failures, and partial status", () => {
  assert.throws(
    () => analyzeIdentifiability(identifiabilityBase({ objectiveSlices: true })),
    { code: "SLICE_OBJECTIVE_REQUIRED" },
  );
  assert.throws(
    () => analyzeIdentifiability(identifiabilityBase({ objectiveSlices: "x", objective: () => 1 })),
    { code: "INVALID_OBJECTIVE_SLICES" },
  );
  assert.throws(
    () => analyzeIdentifiability(identifiabilityBase({ objectiveSlices: [], objective: () => 1 })),
    { code: "INVALID_OBJECTIVE_SLICES" },
  );

  const partial = analyzeIdentifiability(identifiabilityBase({
    objectiveSlices: { parameters: ["x"], points: 3 },
    objective: ({ x }) => (x === 0 ? NaN : x ** 2),
  }));
  assert.equal(partial.objectiveSlices[0].status, "partial");
  assert.equal(partial.objectiveSlices[0].failedEvaluationCount, 1);
  assert.equal(partial.objectiveSlices[0].flat, null);
  assert.ok(partial.warnings.some((warning) => warning.code === "OBJECTIVE_SLICE_EVALUATION_FAILED"));

  const failed = analyzeIdentifiability(identifiabilityBase({
    objectiveSlices: { parameters: ["x"], points: 3 },
    objective: () => NaN,
  }));
  assert.equal(failed.objectiveSlices[0].status, "failed");
  assert.equal(failed.objectiveSlices[0].minimumIndex, null);
  assert.equal(failed.objectiveSlices[0].minimumAtBoundary, null);

  const thrown = analyzeIdentifiability(identifiabilityBase({
    objectiveSlices: { parameters: ["x"], points: 3 },
    objective: ({ x }) => {
      if (x === 0) throw new Error("boom");
      if (x === 1) throw "plain";
      return x;
    },
  }));
  assert.equal(thrown.objectiveSlices[0].values[0].reason, "objective_error");
  assert.equal(thrown.objectiveSlices[0].values[0].message, "boom");
  assert.equal(thrown.objectiveSlices[0].values[2].message, "plain");

  const flat = analyzeIdentifiability(identifiabilityBase({
    objectiveSlices: { parameters: ["x"], points: 3 },
    objective: () => 5,
  }));
  assert.equal(flat.objectiveSlices[0].flat, true);
  assert.ok(flat.warnings.some((warning) => warning.code === "FLAT_OBJECTIVE_SLICE"));

  const boundary = analyzeIdentifiability(identifiabilityBase({
    objectiveSlices: { parameters: ["x"], points: 3 },
    objective: ({ x }) => x,
  }));
  assert.equal(boundary.objectiveSlices[0].minimumAtBoundary, true);
  assert.ok(boundary.warnings.some((warning) => warning.code === "SLICE_MINIMUM_AT_BOUND"));
});

function validationObservations() {
  return [
    { id: "v1", role: "validation", independentUnitId: "validation-batch-1", value: 2, x: 1 },
    { id: "v2", role: "validation", independentUnitId: "validation-batch-2", value: 4, x: 2 },
  ];
}

function validationPlan(overrides = {}) {
  return {
    id: "locked-plan",
    locked: true,
    datasetFingerprint: "dataset:v1",
    splitFingerprint: "split:v1",
    parameters: { slope: 2 },
    errorModel: { kind: "fixed_gaussian", sigma: 0.5 },
    exclusions: [],
    metrics: ["macro_rmse", "pooled_rmse", "mae"],
    validationIndependentUnitIds: ["validation-batch-1", "validation-batch-2"],
    ...overrides,
  };
}

function validationOptions(overrides = {}) {
  return {
    plan: validationPlan(),
    observations: validationObservations(),
    datasetFingerprint: "dataset:v1",
    splitFingerprint: "split:v1",
    trainingIndependentUnitIds: ["training-batch-1"],
    predictor: ({ slope }, observation) => slope * observation.x,
    ...overrides,
  };
}

test("locked validation accepts role aliases, plan aliases, and prediction objects", () => {
  const aliasedRoles = validationObservations().map((observation, index) => ({
    ...observation,
    role: undefined,
    ...(index === 0 ? { dataRole: "validation" } : { partition: "validation" }),
  }));
  const roleResult = validateLockedPlan(validationOptions({ observations: aliasedRoles }));
  assert.equal(roleResult.observationCount, 2);

  const splitRole = validationObservations().map((observation) => ({
    ...observation,
    role: undefined,
    split: "validation",
  }));
  assert.equal(validateLockedPlan(validationOptions({ observations: splitRole })).observationCount, 2);

  const planAliases = {
    id: "locked-plan",
    status: "locked",
    sourceDatasetFingerprint: "dataset:v1",
    split: { splitFingerprint: "split:v1" },
    lockedParameters: { slope: 2 },
    errorModel: { kind: "fixed_gaussian", sigma: 0.5 },
    excludedObservationIds: [],
    metricNames: ["macro_rmse"],
    validationIndependentUnitIds: ["validation-batch-1", "validation-batch-2"],
  };
  const aliasResult = validateLockedPlan(validationOptions({ plan: planAliases }));
  assert.equal(aliasResult.planId, "locked-plan");
  assert.deepEqual(aliasResult.resolvedMetricNames, ["macroRmse"]);

  const noIdPlan = validationPlan();
  delete noIdPlan.id;
  assert.equal(validateLockedPlan(validationOptions({ plan: noIdPlan })).planId, null);

  for (const key of ["predicted", "value", "mean", "predictedValue"]) {
    const result = validateLockedPlan(validationOptions({
      predictor: ({ slope }, observation) => ({ [key]: slope * observation.x }),
    }));
    assert.equal(result.metrics.pooledRmse, 0);
  }
  assert.throws(
    () => validateLockedPlan(validationOptions({ predictor: () => ({ predicted: "x" }) })),
    { code: "INVALID_PREDICTION" },
  );
  assert.throws(
    () => validateLockedPlan(validationOptions({ predictor: () => null })),
    { code: "INVALID_PREDICTION" },
  );
});

test("locked validation covers fingerprint sources, exclusions, and dataset observation fallback", () => {
  const base = validationOptions();
  const splitRecord = { sourceDatasetFingerprint: "dataset:v1", roles: {} };
  splitRecord.splitFingerprint = fingerprintValue(splitRecord);
  const viaSplitSource = validateLockedPlan({
    ...base,
    datasetFingerprint: undefined,
    splitFingerprint: splitRecord.splitFingerprint,
    plan: validationPlan({ splitFingerprint: splitRecord.splitFingerprint }),
    split: splitRecord,
  });
  assert.equal(viaSplitSource.datasetFingerprint, "dataset:v1");

  const viaObservationFingerprints = validateLockedPlan({
    ...base,
    datasetFingerprint: undefined,
    splitFingerprint: undefined,
    observations: validationObservations().map((observation) => ({
      ...observation,
      datasetFingerprint: "dataset:v1",
      splitFingerprint: "split:v1",
    })),
  });
  assert.equal(viaObservationFingerprints.datasetFingerprint, "dataset:v1");

  assert.throws(
    () => validateLockedPlan({ ...base, datasetFingerprint: undefined }),
    { code: "DATASET_FINGERPRINT_REQUIRED" },
  );
  assert.throws(
    () => validateLockedPlan({ ...base, splitFingerprint: undefined }),
    { code: "SPLIT_FINGERPRINT_REQUIRED" },
  );

  const withExclusion = validateLockedPlan(validationOptions({
    plan: validationPlan({ exclusions: [{ id: "v1" }] }),
  }));
  assert.equal(withExclusion.observationCount, 1);
  assert.equal(withExclusion.excludedObservationCount, 1);

  const indexed = validationObservations().map((observation) => {
    const copy = { ...observation };
    delete copy.id;
    return copy;
  });
  const indexedResult = validateLockedPlan(validationOptions({
    observations: indexed,
    plan: validationPlan({ exclusions: ["index:0"] }),
  }));
  assert.equal(indexedResult.observationCount, 1);
  assert.throws(
    () => validateLockedPlan(validationOptions({ plan: validationPlan({ exclusions: [42] }) })),
    { code: "INVALID_LOCKED_EXCLUSION" },
  );

  const datasetObject = {
    observations: [
      { id: "t1", role: "training", independentUnitId: "training-batch-1", value: 1, x: 1 },
      ...validationObservations(),
    ],
  };
  const datasetFallback = validateLockedPlan({
    ...base,
    observations: undefined,
    dataset: datasetObject,
    plan: validationPlan({ datasetFingerprint: fingerprintValue(datasetObject) }),
  });
  assert.equal(datasetFallback.observationCount, 2);

  const splitWithRoles = { roles: { validation: { independentUnitIds: ["validation-batch-1", "validation-batch-2"] } } };
  splitWithRoles.splitFingerprint = fingerprintValue(splitWithRoles);
  const splitUnits = validateLockedPlan(validationOptions({
    plan: validationPlan({
      validationIndependentUnitIds: undefined,
      splitFingerprint: splitWithRoles.splitFingerprint,
    }),
    splitFingerprint: splitWithRoles.splitFingerprint,
    split: splitWithRoles,
  }));
  assert.deepEqual(splitUnits.independentUnits.validation, ["validation-batch-1", "validation-batch-2"]);

  const planSplitUnits = validateLockedPlan(validationOptions({
    splitFingerprint: splitWithRoles.splitFingerprint,
    plan: validationPlan({
      validationIndependentUnitIds: undefined,
      splitFingerprint: splitWithRoles.splitFingerprint,
      split: splitWithRoles,
    }),
  }));
  assert.deepEqual(planSplitUnits.independentUnits.validation, ["validation-batch-1", "validation-batch-2"]);
});
