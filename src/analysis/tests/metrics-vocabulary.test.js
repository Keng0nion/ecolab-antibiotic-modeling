/**
 * Characterisation of the input vocabulary metrics.js accepts.
 *
 * calculateMetrics reads observations and predictions through a chain of field
 * aliases (value / observed / observedValue / log10Value / observedLog10, and
 * five spellings for censoring) and refuses censored points instead of
 * inventing residuals for them. None of that vocabulary is exercised by the
 * existing tests, which pass objects carrying an explicit independentUnitId.
 * These tests pin it: every alias must produce byte-identical metrics, and
 * every refusal must keep its code.
 *
 * Every observation must resolve to an independent unit — from a function, a
 * field, an alias or an options array — or the call is refused, so each test
 * below supplies one. That requirement is itself part of the contract and is
 * pinned here rather than assumed.
 *
 * The numbers are chosen so the arithmetic can be written as an exact
 * expression rather than a decimal copied from a run: residuals [0, 1, 2] give
 * pooled RMSE sqrt(5/3), MAE 1 and median absolute error 1.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { calculateMetrics } from "../metrics.js";

/** One unit for all three observations, so macro and pooled coincide. */
const UNITS = Object.freeze(["a", "a", "a"]);

function codes(fn) {
  try {
    fn();
  } catch (error) {
    return { code: error.code, message: error.message };
  }
  assert.fail("expected the call to throw");
}

test("the residuals [0, 1, 2] give the metrics their definitions demand", () => {
  const metrics = calculateMetrics([1, 2, 3], [1, 1, 1], { independentUnitIds: UNITS });
  assert.equal(metrics.observationCount, 3);
  assert.equal(metrics.independentUnitCount, 1);
  assert.equal(metrics.pooledRmse, Math.sqrt(5 / 3));
  assert.equal(metrics.macroRmse, Math.sqrt(5 / 3));
  assert.equal(metrics.mae, 1);
  assert.equal(metrics.meanResidual, 1);
  assert.equal(metrics.medianAbsoluteError, 1);
  // Macro is the unweighted mean over units, so it must differ from pooled as
  // soon as the units have different sizes.
  const split = calculateMetrics(
    [{ value: 1, independentUnitId: "a" }, { value: 2, independentUnitId: "a" }, { value: 3, independentUnitId: "b" }],
    [1, 1, 1],
  );
  assert.equal(split.independentUnitCount, 2);
  assert.equal(split.pooledRmse, Math.sqrt(5 / 3));
  assert.equal(split.macroRmse, (Math.sqrt(1 / 2) + 2) / 2);
  assert.deepEqual(split.perUnit.map(({ independentUnitId, count }) => [independentUnitId, count]), [["a", 2], ["b", 1]]);
});

test("every documented spelling of an observation gives the same metrics", () => {
  const spellings = [
    { value: 2 },
    { observed: 2 },
    { observedValue: 2 },
    { log10Value: 2 },
    { observedLog10: 2 },
    { censoring: "exact", value: 2 },
    { censoring: { type: "exact", value: 2 } },
    { censoringType: "exact", value: 2 },
    { censorType: "exact", value: 2 },
    { censoring: "NONE", value: 2 },
    { censoring: "Uncensored", value: 2 },
    { censoring: "observed", value: 2 },
  ];
  const expected = calculateMetrics([1, 2, 3], [1, 1, 1], { independentUnitIds: UNITS });
  for (const spelling of spellings) {
    const actual = calculateMetrics(
      [{ value: 1 }, spelling, { value: 3 }],
      [1, 1, 1],
      { independentUnitIds: UNITS },
    );
    assert.deepEqual(actual, expected, JSON.stringify(spelling));
  }
});

test("every documented spelling of a prediction gives the same metrics", () => {
  const spellings = [{ predicted: 1 }, { value: 1 }, { mean: 1 }, { predictedValue: 1 }, { predictedLog10: 1 }];
  const expected = calculateMetrics([1, 2, 3], [1, 1, 1], { independentUnitIds: UNITS });
  for (const spelling of spellings) {
    assert.deepEqual(
      calculateMetrics([1, 2, 3], [spelling, 1, 1], { independentUnitIds: UNITS }),
      expected,
      JSON.stringify(spelling),
    );
  }
});

test("a censored observation is refused instead of being given a residual", () => {
  for (const censoring of ["left", "right", "interval"]) {
    const failure = codes(() => calculateMetrics([{ censoring, value: 2 }, 2, 3], [1, 1, 1]));
    assert.equal(failure.code, "CENSORED_METRIC_UNDEFINED", censoring);
    assert.match(failure.message, /inventing residuals/u);
  }
});

test("malformed inputs keep their specific error codes", () => {
  // Each index is checked observed -> predicted -> unit, so a case whose defect
  // is in a prediction or a value only reaches its own code once the unit
  // resolves. The two cases that need units carry them; the rest fail earlier
  // and must not be given units, or the assertion would prove less.
  const cases = [
    [[[1, 2], [1]], "LENGTH_MISMATCH"],
    [[[], []], "INVALID_OBSERVATIONS"],
    [[["one", 2], [1, 1]], "INVALID_OBSERVATION"],
    [[[1, 2], [1, "one"], { independentUnitIds: ["a", "a"] }], "INVALID_PREDICTION"],
    [[[1, Number.NaN], [1, 1], { independentUnitIds: ["a", "a"] }], "INVALID_NUMBER"],
    [[null, [1]], "INVALID_OPTIONS"],
  ];
  for (const [args, expected] of cases) {
    assert.equal(codes(() => calculateMetrics(...args)).code, expected, JSON.stringify(args));
  }
  // A unit that resolves to nothing is its own refusal, distinct from the
  // malformed-value codes above.
  assert.equal(codes(() => calculateMetrics([1, 2], [1, 1])).code, "INDEPENDENT_UNIT_REQUIRED");
});

test("units come from a function, a field, an alias or an array, and never from an empty string", () => {
  const fromFunction = calculateMetrics({
    observations: [1, 2, 3],
    predictions: [1, 1, 1],
    independentUnitId: (observation) => (observation > 2 ? "late" : "early"),
  });
  assert.deepEqual(fromFunction.perUnit.map(({ independentUnitId }) => independentUnitId), ["early", "late"]);

  const fromArray = calculateMetrics({
    observations: [1, 2, 3],
    predictions: [1, 1, 1],
    independentUnitIds: ["x", "x", "y"],
  });
  assert.deepEqual(fromArray.perUnit.map(({ independentUnitId }) => independentUnitId), ["x", "y"]);

  const fromAlias = calculateMetrics({
    observations: [{ value: 1, unitId: "u" }, { value: 2, unitId: "u" }],
    predictions: [1, 1],
  });
  assert.equal(fromAlias.independentUnitCount, 1);

  assert.equal(
    codes(() => calculateMetrics([{ value: 1, independentUnitId: "  " }, 2], [1, 1])).code,
    "INDEPENDENT_UNIT_REQUIRED",
  );
});

test("a baseline must be predeclared, named, and the right length", () => {
  const declared = calculateMetrics({
    observations: [1, 2, 3],
    predictions: [1, 1, 1],
    independentUnitIds: UNITS,
    predeclaredBaseline: { id: "mean", predictions: [2, 2, 2] },
  });
  assert.equal(declared.baselineComparison.baselineId, "mean");
  assert.equal(declared.baselineComparison.predeclared, true);
  // Residuals against 2 are [1, 0, -1]: RMSE sqrt(2/3), MAE 2/3.
  assert.equal(declared.baselineComparison.baselineMetrics.pooledRmse, Math.sqrt(2 / 3));
  assert.equal(declared.baselineComparison.delta.pooledRmse, Math.sqrt(5 / 3) - Math.sqrt(2 / 3));
  assert.equal(declared.baselineComparison.improvement.pooledRmse, -declared.baselineComparison.delta.pooledRmse);

  const options = (extra) => ({ independentUnitIds: UNITS, ...extra });
  assert.equal(
    codes(() => calculateMetrics([1, 2, 3], [1, 1, 1], options({ baseline: [2, 2, 2] }))).code,
    "BASELINE_DECLARATION_REQUIRED",
  );
  assert.equal(
    codes(() => calculateMetrics([1, 2, 3], [1, 1, 1], options({ baselinePredictions: [2, 2, 2] }))).code,
    "BASELINE_DECLARATION_REQUIRED",
  );
  assert.equal(
    codes(() => calculateMetrics([1, 2, 3], [1, 1, 1], options({ predeclaredBaseline: { predictions: [2, 2, 2] } }))).code,
    "BASELINE_DECLARATION_REQUIRED",
  );
  assert.equal(
    codes(() => calculateMetrics([1, 2, 3], [1, 1, 1], options({ predeclaredBaseline: { id: "m", predeclared: false, predictions: [2, 2, 2] } }))).code,
    "BASELINE_NOT_PREDECLARED",
  );
  assert.equal(
    codes(() => calculateMetrics([1, 2, 3], [1, 1, 1], options({ predeclaredBaseline: { id: "m", predictions: [2, 2] } }))).code,
    "BASELINE_LENGTH_MISMATCH",
  );
  // A named baseline with no predictions falls back to baselinePredictions.
  const fallback = calculateMetrics([1, 2, 3], [1, 1, 1], options({ baselineId: "named", baselinePredictions: [2, 2, 2] }));
  assert.equal(fallback.baselineComparison.baselineId, "named");
  assert.equal(fallback.baselineComparison.baselineMetrics.pooledRmse, Math.sqrt(2 / 3));
});

test("the options-object form and the positional form agree", () => {
  const positional = calculateMetrics([1, 2, 3], [1, 1, 1], { independentUnitIds: UNITS });
  const object = calculateMetrics({ observations: [1, 2, 3], predictions: [1, 1, 1], independentUnitIds: UNITS });
  assert.deepEqual(object, positional);
});
