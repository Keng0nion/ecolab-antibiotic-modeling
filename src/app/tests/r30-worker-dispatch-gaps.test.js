import test from "node:test";
import assert from "node:assert/strict";

const previousSelf = Object.getOwnPropertyDescriptor(globalThis, "self");
const scopeMessages = [];
let scopeClosed = false;
const workerScope = {
  postMessage(message) {
    scopeMessages.push(message);
  },
  close() {
    scopeClosed = true;
  },
};
let analysisWorker;
try {
  globalThis.self = workerScope;
  analysisWorker = await import("../workers/analysis-worker.js");
} finally {
  if (previousSelf === undefined) delete globalThis.self;
  else Object.defineProperty(globalThis, "self", previousSelf);
}
const {
  createSerializableEvaluator,
  dispatchTask,
  handleRunEnvelope,
} = analysisWorker;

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

function dataset() {
  return {
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: { datasetId: "worker-gap-data", title: "Worker gap data" },
    observations: [observation(), observation({ observationId: "o-1", timeHours: 1 })],
  };
}

test("null-prototype evaluator specs and non-numeric finite guards are handled", () => {
  const nullPrototype = Object.assign(Object.create(null), { kind: "constant", value: 4 });
  assert.equal(createSerializableEvaluator(nullPrototype)({}), 4);

  assert.throws(
    () => createSerializableEvaluator({ kind: "constant", value: "4" }),
    { code: "INVALID_EVALUATOR_SPEC", path: "evaluator.value" },
  );
  assert.throws(
    () => createSerializableEvaluator({ kind: "constant", value: null }),
    { code: "INVALID_EVALUATOR_SPEC", path: "evaluator.value" },
  );
  assert.throws(
    () => createSerializableEvaluator({ kind: "linear", offset: "1", terms: [{ parameter: "x" }] }),
    { code: "INVALID_EVALUATOR_SPEC", path: "evaluator.offset" },
  );
  assert.throws(
    () => createSerializableEvaluator({ kind: "linear", terms: [{ parameter: "x", coefficient: "2" }] }),
    { code: "INVALID_EVALUATOR_SPEC", path: "evaluator.terms[0].coefficient" },
  );
});

test("evaluator specs accept the type alias for built-in kinds", () => {
  assert.equal(createSerializableEvaluator({ type: "constant", value: 5 })({}), 5);
  assert.equal(createSerializableEvaluator({ type: "parameter", name: "x" })({ x: 3 }), 3);
  const linear = createSerializableEvaluator({
    type: "linear",
    constant: 1,
    terms: [{ name: "x", coefficient: 2 }],
  });
  assert.equal(linear({ x: 4 }), 9);
});

test("linear observation predictor accepts name and field aliases with the type alias", async () => {
  let captured;
  await dispatchTask({
    kind: "analysis.fit",
    payload: {
      options: {},
      evaluator: {
        type: "linear-observation",
        intercept: { value: 1 },
        terms: [{ name: "slope", field: "x" }],
      },
    },
  }, {
    analysisApi: {
      fitParameters(options) {
        captured = options.predictor;
        return { fittedParameters: {} };
      },
    },
  });
  assert.equal(captured({ slope: 2 }, { x: 3 }, 0), 7);
  assert.throws(() => captured({ slope: 2 }, { x: "3" }, 0), { code: "INVALID_EVALUATOR_INPUT" });
  assert.throws(() => captured({ slope: "2" }, { x: 3 }, 0), { code: "INVALID_EVALUATOR_INPUT" });
});

test("fit accepts observation-predictions through the type alias", async () => {
  let capturedOptions;
  await dispatchTask({
    kind: "analysis.fit",
    payload: {
      options: {},
      evaluator: {
        type: "observation-predictions",
        options: { dataset: { observations: [{ value: 1 }] } },
      },
    },
  }, {
    analysisApi: {
      createObservationPredictionEvaluator(options) {
        capturedOptions = options;
        return () => 42;
      },
      fitParameters(options) {
        assert.equal(options.evaluator({}), 42);
        assert.deepEqual(options.observations, [{ value: 1 }]);
        return { fittedParameters: {} };
      },
    },
  });
  assert.deepEqual(capturedOptions.dataset.observations, [{ value: 1 }]);
});

test("dataset.parse defaults options and dispatchTask loads the public analysis API", async () => {
  const parsed = await dispatchTask({
    kind: "dataset.parse",
    payload: { input: JSON.stringify(dataset()) },
  });
  assert.equal(parsed.format, "json");
  assert.equal(parsed.qualityReport.valid, true);
  assert.equal(parsed.dataset.metadata.datasetId, "worker-gap-data");

  const evaluated = await dispatchTask({
    kind: "analysis.evaluate",
    payload: {
      evaluator: { kind: "constant", value: 7 },
      parameters: {},
    },
  });
  assert.equal(evaluated, 7);

  const evaluatedDefaults = await dispatchTask({
    kind: "analysis.evaluate",
    payload: { evaluator: { kind: "constant", value: 8 } },
  });
  assert.equal(evaluatedDefaults, 8);

  const evaluatedOverrides = await dispatchTask({
    kind: "analysis.evaluate",
    payload: {
      evaluator: { kind: "parameter", parameter: "x" },
      overrides: { x: 3 },
    },
  });
  assert.equal(evaluatedOverrides, 3);
});

test("worker scope bootstrap handles run envelopes and optional close", async () => {
  assert.equal(typeof workerScope.onmessage, "function");
  const handler = workerScope.onmessage;
  await handler({
    data: {
      type: "run",
      taskId: "scope-1",
      task: {
        kind: "analysis.evaluate",
        payload: { evaluator: { kind: "constant", value: 3 }, parameters: {} },
      },
    },
  });
  assert.deepEqual(scopeMessages.map(({ type }) => type), ["progress", "progress", "result"]);
  assert.equal(scopeMessages.at(-1).result, 3);
  assert.equal(scopeClosed, true);
  assert.equal(workerScope.onmessage, null);

  delete workerScope.close;
  await handler({
    data: {
      type: "run",
      taskId: "scope-2",
      task: {
        kind: "analysis.evaluate",
        payload: { evaluator: { kind: "constant", value: 4 }, parameters: {} },
      },
    },
  });
  assert.equal(scopeMessages.at(-1).result, 4);
});

test("handleRunEnvelope reports invalid task IDs with the placeholder ID", async () => {
  const messages = [];
  await handleRunEnvelope(
    { type: "run", taskId: " bad ", task: { kind: "analysis.evaluate", payload: {} } },
    (message) => messages.push(message),
    { analysisApi: {} },
  );
  assert.equal(messages.length, 1);
  assert.equal(messages[0].type, "error");
  assert.equal(messages[0].taskId, "invalid-task");
  assert.equal(messages[0].error.code, "INVALID_TASK_ID");
});
