/**
 * The Worker boundary: what a task may say, and what happens when it says
 * something the Worker cannot honour.
 *
 * Everything crossing this boundary must be structured-clone-safe, so the
 * interesting contract is not "does it compute" but "does it refuse by name".
 * A callback that silently became `undefined`, or an evaluator spec that fell
 * through to the default case, would surface much later as a wrong number.
 */

import test from "node:test";
import assert from "node:assert/strict";
import {
  createSerializableEvaluator,
  dispatchTask,
  handleRunEnvelope,
  WorkerTaskError,
} from "../workers/analysis-worker.js";
import { evaluateObservationDataset } from "../../analysis/model-evaluator.js";

function api(overrides = {}) {
  return {
    evaluateObservationDataset,
    ...overrides,
  };
}

function dispatch(task, context = {}) {
  return dispatchTask(task, { analysisApi: api(), ...context });
}

async function refusal(code, task, context = {}) {
  await assert.rejects(() => dispatch(task, context), { code }, `expected ${code}`);
}

test("dispatch refusals: the task, the reporter, and the kind", async () => {
  await assert.rejects(() => dispatchTask(null, { analysisApi: api() }), { code: "INVALID_TASK_PAYLOAD" });
  await refusal("INVALID_PROGRESS_REPORTER", { kind: "dataset.parse", payload: {} }, { reportProgress: "yes" });
  await refusal("UNSUPPORTED_TASK_KIND", { kind: "analysis.explode", payload: {} });
  const error = new WorkerTaskError("CODE", "message", "path", 7);
  assert.equal(error.name, "WorkerTaskError");
  assert.equal(error instanceof TypeError, true);
  assert.equal(error.path, "path");
  assert.equal(error.actual, 7);
});

test("dataset tasks refuse a missing input and a missing dataset, and accept only plain options", async () => {
  await refusal("DATASET_INPUT_REQUIRED", { kind: "dataset.parse", payload: {} });
  await refusal("INVALID_TASK_PAYLOAD", { kind: "dataset.parse", payload: { input: "{}", options: "json" } });
  await refusal("DATASET_REQUIRED", { kind: "dataset.quality-check", payload: {} });
  await refusal("INVALID_TASK_PAYLOAD", { kind: "dataset.parse", payload: null });
});

test("evaluate without an evaluator spec falls through to the dataset evaluator", async () => {
  const seen = [];
  const result = await dispatch(
    { kind: "analysis.evaluate", payload: { marker: "payload" } },
    {
      analysisApi: api({
        evaluateObservationDataset(options) {
          seen.push(options);
          return "evaluated";
        },
      }),
    },
  );
  assert.equal(result, "evaluated");
  assert.equal(seen[0].marker, "payload");
});

test("evaluator specs are JSON-safe and refuse by name", () => {
  assert.throws(() => createSerializableEvaluator(null), { code: "INVALID_TASK_PAYLOAD" });
  assert.throws(() => createSerializableEvaluator({ kind: "constant", value: 1, extra: () => 1 }), {
    code: "NON_JSON_VALUE",
  });
  // Non-finite numbers never reach the per-kind checks: the JSON-safety pass
  // runs first, so the `finite()` guards inside each kind are unreachable from
  // the public entry point (recorded in the A4 appendix).
  assert.throws(() => createSerializableEvaluator({ kind: "constant", value: Number.NaN }), {
    code: "NON_JSON_NUMBER",
  });
  assert.throws(() => createSerializableEvaluator({ kind: "parameter", parameter: " x" }), {
    code: "INVALID_EVALUATOR_SPEC",
  });
  assert.throws(() => createSerializableEvaluator({ kind: "parameter", parameter: "" }), {
    code: "INVALID_EVALUATOR_SPEC",
  });
  assert.throws(() => createSerializableEvaluator({ kind: "linear", terms: [] }), {
    code: "INVALID_EVALUATOR_SPEC",
  });
  assert.throws(() => createSerializableEvaluator({ kind: "linear", terms: [null] }), {
    code: "INVALID_TASK_PAYLOAD",
  });
  assert.throws(() => createSerializableEvaluator({
    kind: "linear",
    terms: [{ parameter: "x", coefficient: Number.POSITIVE_INFINITY }],
  }), { code: "NON_JSON_NUMBER" });
  assert.throws(() => createSerializableEvaluator({ kind: "unknown" }), {
    code: "UNSUPPORTED_EVALUATOR_SPEC",
  });
});

test("a built-in evaluator refuses a parameter that is missing or non-finite at call time", () => {
  const parameter = createSerializableEvaluator({ kind: "parameter", name: "x" });
  assert.equal(parameter({ x: 2 }), 2);
  assert.throws(() => parameter({}), { code: "INVALID_EVALUATOR_INPUT" });
  assert.throws(() => parameter({ x: Number.NaN }), { code: "INVALID_EVALUATOR_INPUT" });
  assert.throws(() => parameter(null), { code: "INVALID_TASK_PAYLOAD" });

  // `constant` ignores its input entirely, which is the documented difference
  // between it and `parameter`.
  assert.equal(createSerializableEvaluator({ kind: "constant", value: 5 })({ x: Number.NaN }), 5);
});

test("linear combination supports the offset/constant aliases and defaults the coefficient", () => {
  const terms = [{ parameter: "x" }];
  assert.equal(createSerializableEvaluator({ kind: "linear", terms })({ x: 2 }), 2);
  assert.equal(createSerializableEvaluator({ kind: "linear", offset: 3, terms })({ x: 2 }), 5);
  assert.equal(createSerializableEvaluator({ kind: "linear", constant: 4, terms })({ x: 2 }), 6);
  assert.equal(
    createSerializableEvaluator({ kind: "linear-combination", terms: [{ name: "x", coefficient: -1 }] })({ x: 2 }),
    -2,
  );
});

test("observation evaluator kinds need the public analysis API, and say so", () => {
  for (const kind of ["observation-dataset", "observation-predictions", "observation-scalar"]) {
    assert.throws(
      () => createSerializableEvaluator({ kind, options: {} }, {}),
      { code: "ANALYSIS_API_REQUIRED" },
      kind,
    );
  }
});

test("observation options are taken from options/model/input and callbacks are refused by name", () => {
  const seen = [];
  const stub = (name) => ({
    [name](options) {
      seen.push([name, options]);
      return () => 0;
    },
  });

  createSerializableEvaluator(
    { kind: "observation-dataset", options: { dataset: "from-options" } },
    api(stub("createObservationDatasetEvaluator")),
  );
  createSerializableEvaluator(
    { kind: "observation-predictions", model: { dataset: "from-model" } },
    api(stub("createObservationPredictionEvaluator")),
  );
  createSerializableEvaluator(
    { kind: "observation-scalar-summary", input: { dataset: "from-input" } },
    api(stub("createScalarSummaryEvaluator")),
  );
  createSerializableEvaluator(
    { kind: "observation-dataset", dataset: "from-spec" },
    api(stub("createObservationDatasetEvaluator")),
  );
  assert.deepEqual(seen.map(([name, options]) => [name, options.dataset]), [
    ["createObservationDatasetEvaluator", "from-options"],
    ["createObservationPredictionEvaluator", "from-model"],
    ["createScalarSummaryEvaluator", "from-input"],
    ["createObservationDatasetEvaluator", "from-spec"],
  ]);

  // A function would be stopped earlier by the JSON-safety pass, so the
  // callback guard is pinned with a JSON-safe value under the same key: the
  // point is that the *name* is refused, whatever the caller put there.
  for (const callbackName of [
    "protocolBuilder",
    "protocolBuilders",
    "odObservationModel",
    "observationModel",
    "summarize",
    "scalarSummary",
    "summaryEvaluator",
  ]) {
    assert.throws(
      () => createSerializableEvaluator(
        { kind: "observation-dataset", options: { [callbackName]: "builder-name" } },
        api(stub("createObservationDatasetEvaluator")),
      ),
      { code: "UNSUPPORTED_EVALUATOR_CALLBACK" },
      callbackName,
    );
  }
});

test("the linear observation predictor reads fields off each observation and refuses unsafe ones", () => {
  const predictor = (spec) => {
    let captured;
    return dispatchTask({
      kind: "analysis.fit",
      payload: {
        options: {},
        evaluator: { kind: "linear-observation", ...spec },
      },
    }, {
      analysisApi: api({
        fitParameters(options) {
          captured = options.predictor;
          return { fittedParameters: {} };
        },
      }),
    }).then(() => captured);
  };

  return (async () => {
    const withInterceptValue = await predictor({
      intercept: { value: 1 },
      terms: [{ parameter: "slope", field: "x" }],
    });
    assert.equal(withInterceptValue({ slope: 2 }, { x: 3 }, 0), 7);

    const withInterceptParameter = await predictor({
      interceptParameter: "intercept",
      terms: [{ parameter: "slope", observationField: "x" }],
    });
    assert.equal(withInterceptParameter({ slope: 2, intercept: 0.5 }, { x: 3 }, 1), 6.5);

    const withInterceptObjectParameter = await predictor({
      intercept: { parameter: "intercept" },
      terms: [{ parameter: "slope", observationField: "x" }],
    });
    assert.equal(withInterceptObjectParameter({ slope: 2, intercept: 1 }, { x: 3 }, 2), 7);

    const withDefaultIntercept = await predictor({
      terms: [{ parameter: "slope", observationField: "x" }],
    });
    assert.equal(withDefaultIntercept({ slope: 2 }, { x: 3 }, 3), 6);

    // An unsafe field name would be a prototype walk, so it is refused before
    // the observation is read.
    const unsafe = await predictor({
      terms: [{ parameter: "slope", observationField: "constructor" }],
    });
    assert.throws(() => unsafe({ slope: 2 }, { constructor: 3 }, 4), { code: "UNSAFE_OBJECT_KEY" });

    const nonFinite = await predictor({
      terms: [{ parameter: "slope", observationField: "x" }],
    });
    assert.throws(() => nonFinite({ slope: 2 }, { x: "3" }, 5), { code: "INVALID_EVALUATOR_INPUT" });
    assert.throws(() => nonFinite({ slope: "2" }, { x: 3 }, 6), { code: "INVALID_EVALUATOR_INPUT" });
  })();
});

test("a linear-observation spec without terms is refused, because the predictor would be a constant", async () => {
  await refusal("INVALID_EVALUATOR_SPEC", {
    kind: "analysis.fit",
    payload: { options: {}, evaluator: { kind: "linear-observation", terms: [] } },
  }, {
    analysisApi: api({ fitParameters: () => ({}) }),
  });
});

test("kill-workflow runs when exported, forwards progress, and reports its own phase", async () => {
  const events = [];
  const result = await dispatchTask({
    kind: "analysis.kill-workflow",
    payload: { options: { runId: "kill-1" } },
  }, {
    analysisApi: {
      async runKillWorkflow(options) {
        options.onProgress({ completed: 1, total: 2, survivingFraction: 0.5 });
        return { kind: "kill-workflow", runId: options.runId };
      },
    },
    reportProgress: (...entry) => events.push(entry),
  });
  assert.deepEqual(result, { kind: "kill-workflow", runId: "kill-1" });
  assert.deepEqual(events.map(([phase]) => phase), ["kill-workflow", "kill-workflow", "kill-workflow"]);
  assert.deepEqual(events[1], ["kill-workflow", 1, 2, { survivingFraction: 0.5 }]);
});

test("fit refuses evaluator kinds it cannot serialize, and accepts observation-predictions", async () => {
  await refusal("UNSUPPORTED_FIT_EVALUATOR_SPEC", {
    kind: "analysis.fit",
    payload: { options: {}, evaluator: { kind: "constant", value: 1 } },
  });

  let captured;
  await dispatchTask({
    kind: "analysis.fit",
    payload: {
      options: {},
      evaluator: {
        kind: "observation-predictions",
        options: {
          dataset: { observations: [{ value: 1 }] },
        },
      },
    },
  }, {
    analysisApi: api({
      createObservationPredictionEvaluator(options) {
        captured = options;
        return (parameters) => 42;
      },
      fitParameters(options) {
        assert.equal(options.evaluator({}), 42);
        assert.deepEqual(options.observations, [{ value: 1 }]);
        return { fittedParameters: {} };
      },
    }),
  });
  assert.deepEqual(captured.dataset.observations, [{ value: 1 }]);
});

test("workflow and package tasks name the missing built-in instead of failing obscurely", async () => {
  await refusal("KILL_WORKFLOW_UNAVAILABLE", { kind: "analysis.kill-workflow", payload: {} }, { analysisApi: {} });
  await refusal("RESEARCH_PACKAGE_API_UNAVAILABLE", {
    kind: "research.package-inspect",
    payload: { input: "source" },
  }, { analysisApi: {} });
  await refusal("RESEARCH_PACKAGE_API_UNAVAILABLE", {
    kind: "research.package-replay",
    payload: { input: "source" },
  }, { analysisApi: {} });
  await refusal("INVALID_TASK_PAYLOAD", {
    kind: "research.package-inspect",
    payload: { input: "source", options: {} },
  }, {
    analysisApi: { inspectResearchPackage: () => ({}) },
  });
});

test("a progress entry must be an object, and a bare phase still reports", async () => {
  const events = [];
  await dispatchTask({
    kind: "analysis.research-workflow",
    payload: { options: {} },
  }, {
    analysisApi: {
      async runResearchWorkflow(options) {
        options.onProgress({ phase: "fit", completed: 1, total: 1, note: "half" });
        options.onProgress({ completed: 1, total: 1 });
        assert.throws(() => options.onProgress("fit"), { code: "INVALID_TASK_PAYLOAD" });
        return { ok: true };
      },
    },
    reportProgress: (...entry) => events.push(entry),
  });
  const phases = events.map(([phase]) => phase);
  assert.deepEqual(phases, ["research-workflow", "fit", "research-workflow", "research-workflow"]);
  assert.deepEqual(events[0], ["research-workflow", 0, 1], "the task reports its own start");
  assert.deepEqual(events[1], ["fit", 1, 1, { note: "half" }], "a bare phase passes through with its detail");
  assert.deepEqual(events[2], ["research-workflow", 1, 1, undefined], "the default phase fills in");
});

test("the envelope handler needs a poster, and names an unusable task id", async () => {
  await assert.rejects(() => handleRunEnvelope({}, null), TypeError);

  // An envelope whose task id is unusable cannot be trusted to carry an id, so
  // the error is attributed to a placeholder instead of the rejected value.
  const messages = [];
  await handleRunEnvelope(
    { type: "run", taskId: "", task: { kind: "analysis.explode", payload: {} } },
    (message) => messages.push(message),
    { analysisApi: api() },
  );
  assert.equal(messages.length, 1);
  assert.equal(messages[0].type, "error");
  assert.equal(messages[0].taskId, "invalid-task");

  const nonObject = [];
  await handleRunEnvelope("not a message", (message) => nonObject.push(message), { analysisApi: api() });
  assert.equal(nonObject[0].type, "error");
  assert.equal(nonObject[0].taskId, "invalid-task");
});

test("a task error keeps its code across the envelope boundary and drops the stack", async () => {
  const messages = [];
  await handleRunEnvelope({
    type: "run",
    taskId: "explode-1",
    task: { kind: "analysis.explode", payload: {} },
  }, (message) => messages.push(message), { analysisApi: api() });
  const error = messages.at(-1).error;
  assert.equal(error.code, "UNSUPPORTED_TASK_KIND");
  assert.equal(Object.hasOwn(error, "stack"), false);
});
