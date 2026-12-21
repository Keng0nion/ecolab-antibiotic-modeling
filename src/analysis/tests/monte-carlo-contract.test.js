/**
 * Monte Carlo contract: the interval semantics, the per-sample bookkeeping, and
 * the refusals.
 *
 * Two properties matter more than the numbers. First, a draw must be a pure
 * function of (seed, sample index, parameter name) — otherwise chunking the
 * run changes the experiment. Second, a failed sample must stay in `results`
 * at its own index: a silently dropped sample would make the reported mean
 * describe a different set of parameter draws than the one that was declared.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { MONTE_CARLO_LIMITS, quantileR7, runMonteCarlo } from "../monte-carlo.js";

const DISTRIBUTIONS = {
  psiMaxLog10PerHour: { type: "uniform", minimum: 0, maximum: 1 },
};

function run(overrides = {}) {
  return runMonteCarlo({
    seed: 7,
    sampleCount: 20,
    distributions: DISTRIBUTIONS,
    evaluator: ({ psiMaxLog10PerHour }) => psiMaxLog10PerHour,
    ...overrides,
  });
}

function refusal(code, overrides) {
  assert.throws(() => run(overrides), { code }, `expected ${code}`);
}

test("R type-7 quantiles are interpolated, not snapped to order statistics", () => {
  assert.equal(quantileR7([1, 2, 3, 4], 0.5), 2.5);
  assert.equal(quantileR7([1, 2, 3, 4], 0.25), 1.75);
  assert.equal(quantileR7([1, 2, 3, 4], 0), 1);
  assert.equal(quantileR7([1, 2, 3, 4], 1), 4);
  assert.equal(quantileR7([5], 0.9), 5, "a single value has no spread to interpolate");
  assert.throws(() => quantileR7([], 0.5), { code: "INVALID_QUANTILE_SAMPLE" });
  assert.throws(() => quantileR7([1], 1.5), { code: "INVALID_QUANTILE_PROBABILITY" });
  assert.throws(() => quantileR7([1], Number.NaN), { code: "INVALID_QUANTILE_PROBABILITY" });
});

test("a run is reproducible from the seed alone, and different seeds draw differently", () => {
  const first = run();
  const second = run();
  assert.deepEqual(first.summaries, second.summaries);
  assert.deepEqual(
    first.results.map(({ value }) => value),
    second.results.map(({ value }) => value),
  );

  const other = run({ seed: 8 });
  assert.notDeepEqual(
    first.results.map(({ value }) => value),
    other.results.map(({ value }) => value),
  );
  assert.equal(other.seed, 8);
  assert.equal(other.randomAlgorithm, "xoshiro128ss-splitmix32-v1");
});

test("scalar output is also exposed at the top level, and the summary is internally consistent", () => {
  const result = run({ sampleCount: 200 });
  assert.deepEqual(result.outputNames, ["value"]);
  assert.equal(result.mean, result.summaries.value.mean);
  assert.equal(result.variance, result.summaries.value.variance);
  assert.equal(result.standardDeviation, Math.sqrt(result.variance));
  assert.deepEqual(Object.keys(result.quantiles).sort(), ["0.025", "0.5", "0.975"]);
  assert.ok(result.summaries.value.minimum <= result.quantiles["0.025"]);
  assert.ok(result.summaries.value.maximum >= result.quantiles["0.975"]);
  assert.equal(result.summaries.value.count, 200);
  assert.equal(result.successCount, 200);
  assert.equal(result.failureCount, 0);
  assert.equal(result.failureFraction, 0);
  // A uniform draw on [0, 1) has mean 1/2 and variance 1/12; 200 samples is
  // enough to catch a substream that is not uniform, and loose enough not to
  // flake on the seed.
  assert.ok(Math.abs(result.mean - 0.5) < 0.12, `mean ${result.mean}`);
  assert.ok(Math.abs(result.variance - 1 / 12) < 0.05, `variance ${result.variance}`);
});

test("array and object outputs are named, and a single sample has zero variance rather than NaN", () => {
  const array = run({ sampleCount: 1, evaluator: () => [1, 2] });
  assert.deepEqual(array.outputNames, ["0", "1"]);
  assert.equal(array.summaries["0"].variance, 0);
  assert.equal(array.summaries["0"].standardDeviation, 0);
  assert.equal(Object.hasOwn(array, "mean"), false, "a vector output has no single mean");

  const named = run({ sampleCount: 2, evaluator: () => ({ b: 2, a: 1 }) });
  assert.deepEqual(named.outputNames, ["a", "b"], "object keys are sorted so the name order is stable");

  const explicit = run({ sampleCount: 2, outputNames: ["only"], evaluator: () => ({ only: 1 }) });
  assert.deepEqual(explicit.outputNames, ["only"]);
});

test("a sample that throws stays in results at its own index, with a serialized error", () => {
  const result = run({
    sampleCount: 6,
    evaluator: ({ psiMaxLog10PerHour }) => {
      if (psiMaxLog10PerHour > 0.5) throw Object.assign(new Error("unstable"), { code: "UNSTABLE" });
      return psiMaxLog10PerHour;
    },
  });
  assert.equal(result.results.length, 6, "no sample may be dropped");
  assert.equal(result.successCount + result.failureCount, 6);
  assert.equal(result.summaries.value.count, result.successCount);
  const failed = result.results.filter(({ status }) => status === "failed");
  assert.ok(failed.length > 0);
  for (const entry of failed) {
    assert.equal(entry.error.code, "UNSTABLE");
    assert.equal(Object.hasOwn(entry, "value"), false);
    assert.equal(typeof entry.parameters.psiMaxLog10PerHour, "number");
  }
});

test("every sample failing is an error, not a document full of NaNs", () => {
  assert.throws(
    () => run({ evaluator: () => { throw new Error("always"); } }),
    { code: "ALL_MONTE_CARLO_SAMPLES_FAILED" },
  );
});

test("an evaluator whose output shape changes between samples is recorded as a failed sample", () => {
  // The shape check runs inside the per-sample try, so the run does not abort:
  // the first sample fixes the output names and the odd one out is marked
  // failed. A caller who only looked at the summary would otherwise never see it.
  //
  // Note on the code that fires: `INCONSISTENT_EVALUATOR_OUTPUT` is not the one
  // a shape change produces. `outputVector` always returns the already-fixed
  // `outputNames` when they are supplied, so the only way to disagree with them
  // is to miss a field, which the finiteness check catches first. The
  // consistency check is therefore unreachable from outside; it is recorded as
  // such in the coverage report's A4 appendix instead of being exercised by a
  // contrived evaluator.
  const result = run({
    sampleCount: 3,
    evaluator: (parameters, context) =>
      context.sampleIndex === 0 ? { a: 1, b: 2 } : { a: 1, c: 2 },
  });
  assert.deepEqual(result.outputNames, ["a", "b"]);
  assert.equal(result.successCount, 1);
  assert.equal(result.failureCount, 2);
  assert.equal(result.results[1].error.code, "INVALID_EVALUATOR_RESULT");
  assert.equal(result.results[2].error.code, "INVALID_EVALUATOR_RESULT");
});

test("output vector refusals: empty, non-finite, and mismatched names", () => {
  const badOutputs = [
    () => [],
    () => ({ a: 1, b: Number.NaN }),
    () => [1, Number.POSITIVE_INFINITY],
    () => "text",
    () => null,
  ];
  for (const bad of badOutputs) {
    // One good sample first, so the refusal is observable at its own index
    // instead of collapsing into ALL_MONTE_CARLO_SAMPLES_FAILED.
    const result = run({
      sampleCount: 2,
      evaluator: (parameters, context) => (context.sampleIndex === 0 ? 1 : bad()),
    });
    assert.equal(result.successCount, 1);
    assert.equal(result.results[1].error.code, "INVALID_EVALUATOR_RESULT");
  }

  const mismatched = run({
    sampleCount: 2,
    outputNames: ["a", "b"],
    evaluator: (parameters, context) => (context.sampleIndex === 0 ? { a: 1, b: 2 } : { a: 1 }),
  });
  assert.equal(mismatched.successCount, 1);
  assert.equal(mismatched.results[1].error.code, "INVALID_EVALUATOR_RESULT");
});

test("an output-name list that does not match the array is refused at its own index", () => {
  const result = run({
    sampleCount: 2,
    outputNames: ["only"],
    evaluator: (parameters, context) => (context.sampleIndex === 0 ? [1] : [1, 2]),
  });
  assert.equal(result.successCount, 1);
  assert.equal(result.results[1].error.code, "INVALID_OUTPUT_NAMES");
});

test("a non-Error rejection is serialized into a string message", () => {
  const result = run({
    sampleCount: 2,
    evaluator: (parameters, context) => {
      if (context.sampleIndex === 1) throw "plain string";
      return 1;
    },
  });
  assert.deepEqual(result.results[1].error, { name: "Error", message: "plain string" });
});

test("an asynchronous evaluator is recorded as a failed sample, not awaited", () => {
  const result = run({
    sampleCount: 2,
    evaluator: (parameters, context) => (context.sampleIndex === 0 ? 1 : Promise.resolve(1)),
  });
  assert.equal(result.successCount, 1);
  assert.equal(result.results[1].error.code, "ASYNC_EVALUATOR_NOT_SUPPORTED");
});

test("option refusals name the offending option", () => {
  assert.throws(() => runMonteCarlo(null), { code: "INVALID_MONTE_CARLO_OPTIONS" });
  refusal("EVALUATOR_REQUIRED", { evaluator: undefined });
  refusal("INVALID_SAMPLE_COUNT", { sampleCount: 0 });
  refusal("INVALID_SAMPLE_COUNT", { sampleCount: 2.5 });
  refusal("EMPTY_DISTRIBUTIONS", { distributions: {} });
  refusal("INVALID_PROGRESS_CALLBACK", { onProgress: "yes" });
  refusal("INVALID_QUANTILES", { quantiles: [] });
  refusal("INVALID_QUANTILES", { quantiles: "median" });
  refusal("INVALID_QUANTILE_PROBABILITY", { quantiles: [0.5, 2] });
  refusal("INVALID_MONTE_CARLO_OPTIONS", { distributions: [] });
  assert.throws(
    () => run({ sampleCount: MONTE_CARLO_LIMITS.blockSamples + 1 }),
    { code: "MONTE_CARLO_BLOCK_LIMIT" },
  );
});

test("the sample-count alias set is interchangeable", () => {
  for (const key of ["sampleCount", "samples", "n"]) {
    const result = run({ sampleCount: undefined, [key]: 4 });
    assert.equal(result.sampleCount, 4, key);
    assert.equal(result.results.length, 4);
  }
});

test("the interval name states what is being propagated, and observation error changes it", () => {
  assert.equal(run().intervalName, "parameter_uncertainty_simulation_interval");
  assert.equal(run().intervalType, run().intervalName);
  assert.equal(
    run({ propagateObservationError: true }).intervalName,
    "predictive_simulation_interval",
  );
  assert.equal(
    run({ observationErrorPropagation: true }).intervalName,
    "predictive_simulation_interval",
  );
});

test("large runs carry a warning, and progress reports the running counts", () => {
  const events = [];
  const result = run({
    sampleCount: 5,
    onProgress: (event) => events.push(event),
  });
  assert.deepEqual(events.map(({ completed }) => completed), [1, 2, 3, 4, 5]);
  assert.deepEqual(events.map(({ total }) => total), [5, 5, 5, 5, 5]);
  assert.equal(events.at(-1).fraction, 1);
  assert.deepEqual(result.warnings, []);

  const warned = run({ sampleCount: MONTE_CARLO_LIMITS.warningSamples + 1, evaluator: () => 0 });
  assert.equal(warned.warnings.length, 1);
  assert.equal(warned.warnings[0].code, "MONTE_CARLO_LARGE");
  assert.equal(warned.warnings[0].sampleCount, MONTE_CARLO_LIMITS.warningSamples + 1);
});

test("a resolved model is snapshotted per sample and the caller's model is untouched", () => {
  const resolvedModel = { parameters: { psiMaxLog10PerHour: 0.3, drugs: {} } };
  const result = run({
    sampleCount: 2,
    resolvedModel,
    evaluator: (parameters, context) => context.snapshot.parameters.psiMaxLog10PerHour,
  });
  assert.equal(result.results.length, 2);
  assert.equal(resolvedModel.parameters.psiMaxLog10PerHour, 0.3);
  assert.equal(Object.isFrozen(result.results[0].parameters), true);
});
