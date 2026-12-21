/**
 * Local sensitivity: which difference scheme is chosen at each position in the
 * transformed box, and what each scheme's numerator actually is.
 *
 * The scheme choice is the scientific content here. A central difference at a
 * bound is not "slightly less accurate", it is a different quantity (a
 * one-sided slope), so the module refuses rather than silently downgrading.
 * These tests pin that refusal per scheme, and pin the three numerators so a
 * sign flip or a swapped pair is caught by arithmetic rather than by a
 * tolerance.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { localSensitivity } from "../sensitivity-local.js";

function space(overrides = {}) {
  return {
    parameters: [{
      name: "psiMaxLog10PerHour",
      lower: 0,
      upper: 10,
      rationale: "Sensitivity contract test.",
      ...overrides,
    }],
  };
}

function close(actual, expected, tolerance = 1e-9) {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not within ${tolerance} of ${expected}`);
}

function refusal(code, options) {
  assert.throws(() => localSensitivity(options), { code }, `expected ${code}`);
}

test("central differences use (right - left) / 2h", () => {
  const result = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "central",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => 3 * psiMaxLog10PerHour,
  });
  const entry = result.byParameter.psiMaxLog10PerHour;
  assert.equal(entry.scheme, "central");
  // The step is relative to the box width by default, so 1e-3 means 1e-3 * 10.
  assert.equal(entry.transformedStep, 0.01);
  close(entry.derivative, 3);
  assert.equal(result.evaluationCount, 3, "one baseline plus two perturbations");
});

test("forward differences use (right - baseline) / h", () => {
  const result = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "forward",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => 2 * psiMaxLog10PerHour + 7,
  });
  close(result.byParameter.psiMaxLog10PerHour.derivative, 2);
  assert.equal(result.evaluationCount, 2);
});

test("backward differences use (baseline - left) / h", () => {
  const result = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "backward",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => 2 * psiMaxLog10PerHour + 7,
  });
  close(result.byParameter.psiMaxLog10PerHour.derivative, 2);
  assert.equal(result.evaluationCount, 2);
});

test("auto picks central in the interior, forward at the lower bound, backward at the upper bound", () => {
  const interior = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.equal(interior.byParameter.psiMaxLog10PerHour.scheme, "central");

  const atLower = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 0 },
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.equal(atLower.byParameter.psiMaxLog10PerHour.scheme, "forward");

  const atUpper = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 10 },
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.equal(atUpper.byParameter.psiMaxLog10PerHour.scheme, "backward");
});

test("one-sided is an alias for auto, not a fourth scheme", () => {
  for (const alias of ["one_sided", "one-sided"]) {
    const result = localSensitivity({
      parameterSpace: space(),
      baseline: { psiMaxLog10PerHour: 5 },
      scheme: alias,
      step: 1e-3,
      evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
    });
    assert.equal(result.byParameter.psiMaxLog10PerHour.scheme, "central", alias);
  }
});

test("a requested scheme that does not fit the position is refused, not downgraded", () => {
  refusal("CENTRAL_DIFFERENCE_OUT_OF_BOUNDS", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 0 },
    scheme: "central",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  refusal("FORWARD_DIFFERENCE_OUT_OF_BOUNDS", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 10 },
    scheme: "forward",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  refusal("BACKWARD_DIFFERENCE_OUT_OF_BOUNDS", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 0 },
    scheme: "backward",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
});

test("a step as wide as the whole box leaves no usable direction", () => {
  refusal("NO_FINITE_DIFFERENCE_STEP", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "auto",
    step: 10,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
});

test("steps are relative to the span by default and absolute when asked", () => {
  const relative = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "central",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.equal(relative.byParameter.psiMaxLog10PerHour.transformedStep, 1e-3 * 10);

  const absolute = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "central",
    step: 1e-3,
    stepIsRelative: false,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.equal(absolute.byParameter.psiMaxLog10PerHour.transformedStep, 1e-3);

  const perParameter = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "central",
    steps: { psiMaxLog10PerHour: 0.5 },
    stepIsRelative: false,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.equal(perParameter.byParameter.psiMaxLog10PerHour.transformedStep, 0.5);
});

test("an unusable step value is refused, and the default is finite and positive", () => {
  for (const step of [0, -1, Number.NaN, "1e-3"]) {
    refusal("INVALID_DIFFERENCE_STEP", {
      parameterSpace: space(),
      baseline: { psiMaxLog10PerHour: 5 },
      scheme: "central",
      step,
      evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
    });
  }
  refusal("INVALID_DIFFERENCE_SCHEME", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "richardson",
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  const automatic = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.ok(automatic.byParameter.psiMaxLog10PerHour.transformedStep > 0);
  assert.ok(Number.isFinite(automatic.byParameter.psiMaxLog10PerHour.transformedStep));
});

test("vector outputs keep their names, and a single output also gets the scalar alias", () => {
  const vector = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "central",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => [psiMaxLog10PerHour, 2 * psiMaxLog10PerHour],
  });
  assert.deepEqual(vector.outputNames, ["0", "1"]);
  assert.deepEqual(Object.keys(vector.byParameter.psiMaxLog10PerHour.derivatives), ["0", "1"]);
  close(vector.byParameter.psiMaxLog10PerHour.derivatives["1"], 2);
  assert.equal(Object.hasOwn(vector.byParameter.psiMaxLog10PerHour, "derivative"), false);
  assert.deepEqual(vector.baselineOutput, { 0: 5, 1: 10 });

  const named = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    outputNames: ["growth", "yield"],
    evaluator: () => ({ yield: 2, growth: 1 }),
  });
  assert.deepEqual(named.outputNames, ["growth", "yield"]);

  const scalar = localSensitivity({
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    evaluator: () => 4,
  });
  assert.equal(scalar.byParameter.psiMaxLog10PerHour.derivative, 0);
  assert.deepEqual(scalar.baselineOutput, { value: 4 });
});

test("output refusals: empty, non-finite, and name length mismatch", () => {
  refusal("INVALID_EVALUATOR_RESULT", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    evaluator: () => ({}),
  });
  refusal("INVALID_EVALUATOR_RESULT", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    evaluator: () => [1, Number.NaN],
  });
  refusal("INVALID_EVALUATOR_RESULT", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    evaluator: () => ({ a: 1, b: "two" }),
  });
  refusal("INVALID_EVALUATOR_RESULT", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    evaluator: () => undefined,
  });
  refusal("INVALID_OUTPUT_NAMES", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    outputNames: ["only"],
    evaluator: () => [1, 2],
  });
});

test("option refusals", () => {
  refusal("INVALID_LOCAL_SENSITIVITY_OPTIONS", null);
  assert.throws(() => localSensitivity([]), { code: "INVALID_LOCAL_SENSITIVITY_OPTIONS" });
  refusal("EVALUATOR_REQUIRED", { parameterSpace: space(), baseline: { psiMaxLog10PerHour: 5 } });
  refusal("INVALID_BASELINE", { parameterSpace: space(), evaluator: () => 1 });
  refusal("BASELINE_OUT_OF_BOUNDS", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 99 },
    evaluator: () => 1,
  });
});

test("an asynchronous evaluator is refused outright, because there is no per-candidate record to hold it", () => {
  refusal("ASYNC_EVALUATOR_NOT_SUPPORTED", {
    parameterSpace: space(),
    baseline: { psiMaxLog10PerHour: 5 },
    evaluator: async () => 1,
  });
});

test("the parameter definitions may be passed directly instead of as a parameterSpace", () => {
  const result = localSensitivity({
    parameters: [{ name: "psiMaxLog10PerHour", lower: 0, upper: 10, rationale: "Shorthand form." }],
    baseline: { psiMaxLog10PerHour: 5 },
    scheme: "central",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
  });
  assert.deepEqual(result.parameterSpace.initialStateSeriesIds, []);
  close(result.byParameter.psiMaxLog10PerHour.derivative, 1);
});

test("the baseline can come from a resolved model, and each evaluation sees the override applied", () => {
  const resolvedModel = { parameters: { psiMaxLog10PerHour: 4, drugs: {} } };
  const seen = [];
  const result = localSensitivity({
    parameterSpace: space(),
    resolvedModel,
    scheme: "central",
    step: 1e-3,
    evaluator: (parameters, context) => {
      seen.push([context.evaluation, parameters.psiMaxLog10PerHour, context.snapshot.parameters.psiMaxLog10PerHour]);
      return parameters.psiMaxLog10PerHour;
    },
  });
  assert.equal(result.baseline.psiMaxLog10PerHour, 4);
  assert.equal(seen.length, 3);
  assert.deepEqual(seen.map(([kind]) => kind), ["baseline", "perturbation", "perturbation"]);
  // The snapshot is the override applied to the model, so the evaluator never
  // has to know how to poke the model itself.
  for (const [, parameters, snapshot] of seen) assert.equal(parameters, snapshot);
  close(result.byParameter.psiMaxLog10PerHour.derivative, 1);
  assert.equal(resolvedModel.parameters.psiMaxLog10PerHour, 4);
});

test("two parameters are differentiated independently and the document is frozen", () => {
  const result = localSensitivity({
    parameterSpace: {
      parameters: [
        { name: "psiMaxLog10PerHour", lower: 0, upper: 10, rationale: "Two parameter test." },
        { name: "carryingCapacityLog10CfuPerMl", lower: 6, upper: 10, rationale: "Two parameter test." },
      ],
    },
    baseline: { psiMaxLog10PerHour: 5, carryingCapacityLog10CfuPerMl: 8 },
    scheme: "central",
    step: 1e-3,
    evaluator: ({ psiMaxLog10PerHour, carryingCapacityLog10CfuPerMl }) =>
      psiMaxLog10PerHour * carryingCapacityLog10CfuPerMl,
  });
  close(result.byParameter.psiMaxLog10PerHour.derivative, 8, 1e-6);
  close(result.byParameter.carryingCapacityLog10CfuPerMl.derivative, 5, 1e-6);
  assert.equal(result.evaluationCount, 5);
  assert.equal(Object.isFrozen(result), true);
  assert.equal(Object.isFrozen(result.byParameter), true);
  assert.equal(Object.isFrozen(result.sensitivities[0].derivatives), true);
});
