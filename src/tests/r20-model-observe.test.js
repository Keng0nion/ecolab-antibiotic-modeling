// R20 model contract tests: observation normalization and strict
// detection-limit censoring.
import test from "node:test";
import assert from "node:assert/strict";
import { ScientificValidationError } from "../model/errors.js";
import {
  normalizeObservation,
  observePopulation,
} from "../model/observe.js";

const q = (value, unit) => ({ value, unit });

function assertValidationError(fn, expected) {
  assert.throws(fn, (error) => {
    assert.ok(error instanceof ScientificValidationError);
    assert.equal(error.name, "ScientificValidationError");
    for (const key of ["code", "path", "expected", "actual", "message"]) {
      if (Object.hasOwn(expected, key)) {
        assert.deepStrictEqual(error[key], expected[key], `error.${key}`);
      }
    }
    return true;
  });
}

test("observe: normalizeObservation defaults and valid detection limits", () => {
  assert.deepEqual(normalizeObservation(), { detectionLimitLog10: null });
  assert.deepEqual(normalizeObservation(undefined), { detectionLimitLog10: null });
  assert.deepEqual(normalizeObservation({}), { detectionLimitLog10: null });
  assert.deepEqual(normalizeObservation({ detectionLimit: null }), {
    detectionLimitLog10: null,
  });
  assert.deepEqual(normalizeObservation({ detectionLimit: undefined }), {
    detectionLimitLog10: null,
  });

  const cases = [
    [q(10, "CFU/mL"), 1],
    [q(1, "CFU/mL"), 0],
    [q(1e-300, "CFU/mL"), -300],
    [q(1e300, "CFU/mL"), 300],
    [q(1, "log10(CFU/mL)"), 1],
    [q(0, "log10(CFU/mL)"), 0],
    [q(-2, "log10(CFU/mL)"), -2],
  ];
  for (const [detectionLimit, expected] of cases) {
    assert.deepEqual(normalizeObservation({ detectionLimit }), {
      detectionLimitLog10: expected,
    });
  }
  assert.deepEqual(
    normalizeObservation({ detectionLimit: q(10, "CFU/mL"), extra: 1 }),
    { detectionLimitLog10: 1 },
  );
  assert.notEqual(normalizeObservation({}), normalizeObservation({}));
});

test("observe: normalizeObservation rejects invalid observation and detection limit", () => {
  for (const observation of [null, [], "x", 0, false]) {
    assertValidationError(() => normalizeObservation(observation), {
      code: "INVALID_OBJECT",
      path: "observation",
      expected: "plain object",
      actual: observation,
      message: "observation must be a plain object.",
    });
  }
  for (const detectionLimit of [[], "10", true, 5]) {
    assertValidationError(() => normalizeObservation({ detectionLimit }), {
      code: "INVALID_OBJECT",
      path: "observation.detectionLimit",
      expected: "plain object",
      actual: detectionLimit,
      message: "observation.detectionLimit must be a plain object.",
    });
  }
  for (const value of [0, -1]) {
    assertValidationError(
      () => normalizeObservation({ detectionLimit: q(value, "CFU/mL") }),
      {
        code: "NON_POSITIVE_POPULATION",
        path: "observation.detectionLimit.value",
        expected: "> 0",
        actual: value,
        message: "observation.detectionLimit.value must be greater than zero.",
      },
    );
  }
  assertValidationError(
    () => normalizeObservation({ detectionLimit: q(NaN, "CFU/mL") }),
    {
      code: "INVALID_NUMBER",
      path: "observation.detectionLimit.value",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: NaN,
      message:
        "observation.detectionLimit.value must be a finite number >= -Infinity and <= Infinity.",
    },
  );
  assertValidationError(
    () => normalizeObservation({ detectionLimit: q(1, "mg/L") }),
    {
      code: "UNIT_MISMATCH",
      path: "observation.detectionLimit.unit",
      expected: ["CFU/mL", "log10(CFU/mL)"],
      actual: "mg/L",
      message:
        "observation.detectionLimit.unit must represent population density.",
    },
  );
  assertValidationError(
    () => normalizeObservation({ detectionLimit: q(1, 5) }),
    {
      code: "INVALID_UNIT",
      path: "observation.detectionLimit.unit",
      expected: "unit string",
      actual: 5,
      message: "observation.detectionLimit.unit must be a unit string.",
    },
  );
  assertValidationError(
    () => normalizeObservation({ detectionLimit: { value: 1 } }),
    {
      code: "INVALID_UNIT",
      path: "observation.detectionLimit.unit",
      expected: "unit string",
      actual: undefined,
      message: "observation.detectionLimit.unit must be a unit string.",
    },
  );
});

test("observe: observePopulation applies strict detection limit comparison", () => {
  const observation = { detectionLimitLog10: 1 };
  const snapshot = { ...observation };
  const equal = observePopulation(1, observation);
  assert.deepEqual(equal, {
    latentLog10PopulationDensity: 1,
    belowDetectionLimit: false,
    detectionLimitLog10: 1,
  });
  assert.deepEqual(Object.keys(equal), [
    "latentLog10PopulationDensity",
    "belowDetectionLimit",
    "detectionLimitLog10",
  ]);
  assert.deepEqual(observation, snapshot);
  assert.notEqual(equal, observation);

  assert.equal(observePopulation(0.999999999999, observation).belowDetectionLimit, true);
  assert.equal(observePopulation(1.000000000001, observation).belowDetectionLimit, false);
  assert.equal(
    observePopulation(-1, { detectionLimitLog10: 0 }).belowDetectionLimit,
    true,
  );
  assert.equal(
    observePopulation(0, { detectionLimitLog10: 0 }).belowDetectionLimit,
    false,
  );
  assert.equal(
    observePopulation(-5, { detectionLimitLog10: null }).belowDetectionLimit,
    false,
  );
  assert.equal(
    observePopulation(1, { detectionLimitLog10: null }).belowDetectionLimit,
    false,
  );
});

test("observe: observePopulation rejects non-finite latent", () => {
  for (const value of [NaN, Infinity, -Infinity, "1", null, undefined, [], {}]) {
    assertValidationError(
      () => observePopulation(value, { detectionLimitLog10: null }),
      {
        code: "INVALID_NUMBER",
        path: "log10PopulationDensity",
        expected: "finite number >= -Infinity and <= Infinity",
        actual: value,
        message:
          "log10PopulationDensity must be a finite number >= -Infinity and <= Infinity.",
      },
    );
  }
});
