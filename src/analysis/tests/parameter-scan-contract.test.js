/**
 * The scan contract: which candidate sets each method builds, and which
 * refusals guard the ones it will not build.
 *
 * The point of pinning this is that a scan is an experiment. If "cartesian"
 * silently degraded to "one at a time", or if a failed candidate were dropped
 * instead of retained in place, the returned document would still look
 * plausible while the experiment it describes is different. So the tests check
 * set identity and failure position, not just counts.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { PARAMETER_SCAN_LIMITS, runParameterScan } from "../parameter-scan.js";

const SPACE = {
  parameters: [
    { name: "psiMaxLog10PerHour", lower: 0, upper: 10, rationale: "Scan contract test." },
    { name: "carryingCapacityLog10CfuPerMl", lower: 6, upper: 10, rationale: "Scan contract test." },
  ],
};

const ONE = {
  parameters: [{ name: "psiMaxLog10PerHour", lower: 0, upper: 10, rationale: "Scan contract test." }],
};

function refusal(code, options) {
  assert.throws(() => runParameterScan(options), { code }, `expected ${code}`);
}

test("cartesian is the default method and the candidate order is lexicographic by definition order", () => {
  const result = runParameterScan({
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [0, 5, 10] },
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour * 2,
  });
  assert.equal(result.method, "cartesian");
  assert.equal(result.candidateCount, 3);
  assert.equal(result.successCount, 3);
  assert.equal(result.failureCount, 0);
  assert.equal(result.failureFraction, 0);
  assert.deepEqual(result.results.map(({ value }) => value), [0, 10, 20]);
  assert.deepEqual(result.results.map(({ index }) => index), [0, 1, 2]);
});

test("cartesian covers the full product of both parameters", () => {
  const result = runParameterScan({
    parameterSpace: SPACE,
    values: {
      psiMaxLog10PerHour: [1, 2],
      carryingCapacityLog10CfuPerMl: [7, 8, 9],
    },
    evaluator: ({ psiMaxLog10PerHour, carryingCapacityLog10CfuPerMl }) =>
      psiMaxLog10PerHour + carryingCapacityLog10CfuPerMl,
  });
  assert.equal(result.candidateCount, 6);
  const pairs = result.results.map(({ parameters }) => [
    parameters.psiMaxLog10PerHour,
    parameters.carryingCapacityLog10CfuPerMl,
  ]);
  assert.deepEqual(pairs, [[1, 7], [1, 8], [1, 9], [2, 7], [2, 8], [2, 9]]);
  assert.deepEqual(result.results.map(({ value }) => value), [8, 9, 10, 9, 10, 11]);
});

test("one-at-a-time aliases are the same method, and the baseline is included by default", () => {
  for (const alias of ["one_at_a_time", "one-at-a-time", "oat"]) {
    const result = runParameterScan({
      parameterSpace: ONE,
      values: { psiMaxLog10PerHour: [0, 5, 10] },
      baseline: { psiMaxLog10PerHour: 5 },
      method: alias,
      evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
    });
    assert.equal(result.method, "one_at_a_time", alias);
    // Baseline first, then every value including the one equal to the baseline:
    // the default is "show me the baseline row", not "skip it".
    assert.deepEqual(result.results.map(({ value }) => value), [5, 0, 5, 10]);
  }

  const withoutBaseline = runParameterScan({
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [0, 5, 10] },
    baseline: { psiMaxLog10PerHour: 5 },
    method: "oat",
    includeBaseline: false,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.deepEqual(withoutBaseline.results.map(({ value }) => value), [0, 10]);
});

test("one-at-a-time varies one parameter at a time, never the product", () => {
  const result = runParameterScan({
    parameterSpace: SPACE,
    values: {
      psiMaxLog10PerHour: [1, 2],
      carryingCapacityLog10CfuPerMl: [7, 8],
    },
    baseline: { psiMaxLog10PerHour: 2, carryingCapacityLog10CfuPerMl: 8 },
    method: "oat",
    includeBaseline: false,
    evaluator: ({ psiMaxLog10PerHour, carryingCapacityLog10CfuPerMl }) => ({
      psi: psiMaxLog10PerHour,
      capacity: carryingCapacityLog10CfuPerMl,
    }),
  });
  assert.equal(result.candidateCount, 2);
  assert.deepEqual(
    result.results.map(({ parameters }) => [parameters.psiMaxLog10PerHour, parameters.carryingCapacityLog10CfuPerMl]),
    [[1, 8], [2, 7]],
  );
});

test("explicit cases are validated against the declared space", () => {
  const result = runParameterScan({
    parameterSpace: SPACE,
    method: "explicit",
    cases: [
      { psiMaxLog10PerHour: 1, carryingCapacityLog10CfuPerMl: 9 },
      { psiMaxLog10PerHour: 3, carryingCapacityLog10CfuPerMl: 6 },
    ],
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.deepEqual(result.results.map(({ value }) => value), [1, 3]);

  refusal("SCAN_CASES_REQUIRED", { parameterSpace: SPACE, method: "explicit", evaluator: () => 1 });
  refusal("SCAN_CASES_REQUIRED", { parameterSpace: SPACE, method: "explicit", cases: [], evaluator: () => 1 });
  refusal("PARAMETER_NOT_IN_SPACE", {
    parameterSpace: ONE,
    method: "explicit",
    cases: [{ psiMaxLog10PerHour: 1, unknown: 2 }],
    evaluator: () => 1,
  });
  refusal("SCAN_VALUE_OUT_OF_BOUNDS", {
    parameterSpace: ONE,
    method: "explicit",
    cases: [{ psiMaxLog10PerHour: 99 }],
    evaluator: () => 1,
  });
  refusal("INVALID_SCAN_VALUE", {
    parameterSpace: ONE,
    method: "explicit",
    cases: [{ psiMaxLog10PerHour: "1" }],
    evaluator: () => 1,
  });
  refusal("INVALID_SCAN_OPTIONS", {
    parameterSpace: ONE,
    method: "explicit",
    cases: [null],
    evaluator: () => 1,
  });
});

test("scan value and space refusals", () => {
  refusal("INVALID_SCAN_OPTIONS", null);
  refusal("EVALUATOR_REQUIRED", { parameterSpace: ONE, values: { psiMaxLog10PerHour: [1] } });
  refusal("PARAMETER_SPACE_REQUIRED", { values: { psiMaxLog10PerHour: [1] }, evaluator: () => 1 });
  refusal("SCAN_VALUES_REQUIRED", { parameterSpace: ONE, evaluator: () => 1 });
  refusal("SCAN_VALUES_REQUIRED", {
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [] },
    evaluator: () => 1,
  });
  refusal("SCAN_VALUE_OUT_OF_BOUNDS", {
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [-1] },
    evaluator: () => 1,
  });
  refusal("INVALID_SCAN_METHOD", {
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1] },
    method: "random",
    evaluator: () => 1,
  });
});

test("scan values may be embedded in the parameter definitions", () => {
  const result = runParameterScan({
    parameters: [{
      name: "psiMaxLog10PerHour",
      lower: 0,
      upper: 10,
      rationale: "Embedded values.",
      values: [1, 2],
    }],
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.deepEqual(result.results.map(({ value }) => value), [1, 2]);
});

test("baseline resolution: supplied values win, the resolved model fills the rest, bounds are enforced", () => {
  const resolvedModel = {
    parameters: { psiMaxLog10PerHour: 4, carryingCapacityLog10CfuPerMl: 9, drugs: {} },
  };
  const fromModel = runParameterScan({
    parameterSpace: SPACE,
    values: { psiMaxLog10PerHour: [1], carryingCapacityLog10CfuPerMl: [8] },
    resolvedModel,
    method: "oat",
    includeBaseline: true,
    evaluator: (parameters) => parameters.psiMaxLog10PerHour,
  });
  assert.deepEqual(fromModel.results[0].parameters, {
    psiMaxLog10PerHour: 4,
    carryingCapacityLog10CfuPerMl: 9,
  });

  const mixed = runParameterScan({
    parameterSpace: SPACE,
    values: { psiMaxLog10PerHour: [1], carryingCapacityLog10CfuPerMl: [8] },
    resolvedModel,
    baseline: { psiMaxLog10PerHour: 2 },
    method: "oat",
    includeBaseline: true,
    evaluator: (parameters) => parameters.psiMaxLog10PerHour,
  });
  assert.equal(mixed.results[0].parameters.psiMaxLog10PerHour, 2);
  assert.equal(mixed.results[0].parameters.carryingCapacityLog10CfuPerMl, 9);

  refusal("BASELINE_OUT_OF_BOUNDS", {
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1] },
    baseline: { psiMaxLog10PerHour: 99 },
    method: "oat",
    evaluator: () => 1,
  });
  refusal("INVALID_SCAN_VALUE", {
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1] },
    method: "oat",
    evaluator: () => 1,
  });
});

test("a failing candidate is retained in place with a serialized error, and the scan continues", () => {
  const result = runParameterScan({
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [0, 5, 10] },
    evaluator: ({ psiMaxLog10PerHour }) => {
      if (psiMaxLog10PerHour === 5) throw Object.assign(new Error("singular"), { code: "SINGULAR" });
      return psiMaxLog10PerHour;
    },
  });
  assert.equal(result.successCount, 2);
  assert.equal(result.failureCount, 1);
  assert.equal(result.failureFraction, 1 / 3);
  assert.deepEqual(result.results.map(({ status }) => status), ["ok", "failed", "ok"]);
  assert.deepEqual(result.results.map(({ index }) => index), [0, 1, 2]);
  assert.equal(result.results[1].error.code, "SINGULAR");
  assert.equal(result.results[1].error.message, "singular");
  assert.equal(result.results[1].error.name, "Error");
  assert.equal(Object.hasOwn(result.results[1], "value"), false);
});

test("a non-Error rejection is still serialized into a string message", () => {
  const result = runParameterScan({
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1] },
    evaluator: () => {
      // eslint-disable-next-line no-throw-literal
      throw "plain string";
    },
  });
  assert.equal(result.results[0].status, "failed");
  assert.deepEqual(result.results[0].error, { name: "Error", message: "plain string" });
});

test("an asynchronous evaluator is refused, not awaited — and the refusal is per candidate", () => {
  // The async check lives inside the per-candidate try, so a mistaken async
  // evaluator does not abort the scan: every candidate is recorded as failed
  // with that code, which is what a caller reading the result will see.
  const result = runParameterScan({
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1, 2] },
    evaluator: async () => 1,
  });
  assert.equal(result.successCount, 0);
  assert.equal(result.failureCount, 2);
  assert.deepEqual(
    result.results.map(({ error }) => error.code),
    ["ASYNC_EVALUATOR_NOT_SUPPORTED", "ASYNC_EVALUATOR_NOT_SUPPORTED"],
  );
  assert.equal(Object.hasOwn(result.results[0], "value"), false);
});

test("progress is a function or absent, and each event carries its own counts", () => {
  refusal("INVALID_PROGRESS_CALLBACK", {
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1] },
    evaluator: () => 1,
    onProgress: "yes",
  });

  const events = [];
  runParameterScan({
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1, 2] },
    evaluator: ({ psiMaxLog10PerHour }) => {
      if (psiMaxLog10PerHour === 2) throw new Error("no");
      return 1;
    },
    onProgress: (event) => events.push(event),
  });
  assert.equal(events.length, 2);
  assert.deepEqual(events.map(({ completed }) => completed), [1, 2]);
  assert.deepEqual(events.map(({ total }) => total), [2, 2]);
  assert.deepEqual(events.map(({ fraction }) => fraction), [0.5, 1]);
  assert.deepEqual(events.map(({ successCount }) => successCount), [1, 1]);
  assert.deepEqual(events.map(({ failureCount }) => failureCount), [0, 1]);
});

test("size limits: a warning above the soft threshold, a refusal above the hard one", () => {
  const values = Array.from({ length: PARAMETER_SCAN_LIMITS.warningCandidates + 1 }, (_, index) => index);
  const warned = runParameterScan({
    parameterSpace: {
      parameters: [{
        name: "psiMaxLog10PerHour",
        lower: 0,
        upper: values.length,
        rationale: "Limit test.",
      }],
    },
    values: { psiMaxLog10PerHour: values },
    evaluator: () => 1,
  });
  assert.equal(warned.warnings.length, 1);
  assert.equal(warned.warnings[0].code, "PARAMETER_SCAN_LARGE");
  assert.equal(warned.warnings[0].candidateCount, values.length);

  // The hard limit is checked before any candidate is evaluated, so this costs
  // one array allocation, not 50 000 evaluations.
  const tooMany = Array.from({ length: PARAMETER_SCAN_LIMITS.blockCandidates + 1 }, () => ({
    psiMaxLog10PerHour: 1,
  }));
  let calls = 0;
  refusal("PARAMETER_SCAN_BLOCK_LIMIT", {
    parameterSpace: ONE,
    method: "explicit",
    cases: tooMany,
    evaluator: () => {
      calls += 1;
      return 1;
    },
  });
  assert.equal(calls, 0, "the block limit must be enforced before evaluation");
});

test("the returned document is frozen at every level", () => {
  const result = runParameterScan({
    parameterSpace: ONE,
    values: { psiMaxLog10PerHour: [1] },
    evaluator: () => ({ a: 1 }),
  });
  assert.equal(Object.isFrozen(result), true);
  assert.equal(Object.isFrozen(result.results[0]), true);
  assert.equal(Object.isFrozen(result.results[0].output), true);
  assert.equal(Object.isFrozen(result.parameterSpace.parameters[0]), true);
});
