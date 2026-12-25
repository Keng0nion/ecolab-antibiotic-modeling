// R20 model contract tests: units.js canonical units, conversion guards,
// overflow/underflow reporting and makeQuantity.
import test from "node:test";
import assert from "node:assert/strict";
import { ScientificValidationError } from "../model/errors.js";
import {
  CANONICAL_UNITS,
  assertQuantity,
  concentrationToMgPerL,
  log10PopulationToLinear,
  makeQuantity,
  populationToLog10,
  timeToHours,
} from "../model/units.js";

const q = (value, unit) => ({ value, unit });

function close(actual, expected, tolerance = 1e-12) {
  assert.ok(
    Math.abs(actual - expected) <= tolerance,
    `${actual} was not within ${tolerance} of ${expected}`,
  );
}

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

test("units: CANONICAL_UNITS is frozen and exact", () => {
  assert.ok(Object.isFrozen(CANONICAL_UNITS));
  assert.deepEqual(CANONICAL_UNITS, {
    time: "h",
    concentration: "mg/L",
    population: "log10(CFU/mL)",
    linearPopulation: "CFU/mL",
    rate: "log10-fold/h",
    dimensionless: "dimensionless",
  });
  assert.throws(() => {
    CANONICAL_UNITS.time = "min";
  }, TypeError);
});

test("units: timeToHours converts min/h and preserves negative/zero/extreme values", () => {
  assert.equal(timeToHours(q(30, "min")), 0.5);
  close(timeToHours(q(3, "min")), 0.05, 1e-15);
  close(timeToHours(q(7, "min")), 0.11666666666666667, 1e-15);
  assert.equal(timeToHours(q(0, "h")), 0);
  assert.equal(timeToHours(q(-1, "h")), -1);
  assert.ok(Object.is(timeToHours(q(-0, "h")), -0));
  close(timeToHours(q(1e300, "min")), 1e300 / 60, (1e300 / 60) * 1e-15);
  const maxMinutes = timeToHours(q(Number.MAX_VALUE, "min"));
  assert.ok(Number.isFinite(maxMinutes));
  close(maxMinutes, Number.MAX_VALUE / 60, (Number.MAX_VALUE / 60) * 1e-15);
  assert.equal(timeToHours(q(1e308, "h")), 1e308);
  assert.equal(timeToHours(q(60, "min"), "p"), 1);
});

test("units: timeToHours rejects incompatible and non-string units", () => {
  for (const unit of ["s", "MIN", "hr", "mg/L", ""]) {
    assertValidationError(() => timeToHours(q(1, unit)), {
      code: "UNIT_MISMATCH",
      path: "time.unit",
      expected: ["min", "h"],
      actual: unit,
      message: "time.unit is not compatible with h.",
    });
  }
  assertValidationError(
    () => timeToHours(q(1, "s"), "protocol.segments.0.start"),
    {
      code: "UNIT_MISMATCH",
      path: "protocol.segments.0.start.unit",
      expected: ["min", "h"],
      actual: "s",
      message: "protocol.segments.0.start.unit is not compatible with h.",
    },
  );
  for (const unit of [5, null, ["h"], {}]) {
    assertValidationError(() => timeToHours(q(1, unit)), {
      code: "INVALID_UNIT",
      path: "time.unit",
      expected: "unit string",
      actual: unit,
      message: "time.unit must be a unit string.",
    });
  }
});

test("units: concentrationToMgPerL converts all supported units and rejects negative values", () => {
  for (const unit of ["mg/L", "ug/mL", "µg/mL", "μg/mL"]) {
    assert.equal(concentrationToMgPerL(q(1, unit)), 1);
  }
  assert.equal(concentrationToMgPerL(q(0, "mg/L")), 0);
  assert.equal(concentrationToMgPerL(q(1e300, "mg/L")), 1e300);
  assert.ok(Object.is(concentrationToMgPerL(q(-0, "mg/L")), -0));

  assertValidationError(
    () => concentrationToMgPerL(q(-Number.MIN_VALUE, "mg/L")),
    {
      code: "NEGATIVE_CONCENTRATION",
      path: "concentration.value",
      expected: ">= 0",
      actual: -Number.MIN_VALUE,
      message: "concentration.value cannot be negative.",
    },
  );
  assertValidationError(() => concentrationToMgPerL(q(-1, "mg/L")), {
    code: "NEGATIVE_CONCENTRATION",
    path: "concentration.value",
    expected: ">= 0",
    actual: -1,
    message: "concentration.value cannot be negative.",
  });
  assertValidationError(() => concentrationToMgPerL(q(-0.5, "ug/mL")), {
    code: "NEGATIVE_CONCENTRATION",
    path: "concentration.value",
    expected: ">= 0",
    actual: -0.5,
    message: "concentration.value cannot be negative.",
  });
  assertValidationError(() => concentrationToMgPerL(q(-1, "mg/L"), "p"), {
    code: "NEGATIVE_CONCENTRATION",
    path: "p.value",
    expected: ">= 0",
    actual: -1,
    message: "p.value cannot be negative.",
  });
});

test("units: concentrationToMgPerL rejects incompatible and non-string units", () => {
  for (const unit of ["mcg/mL", "mg/ml", "MG/L", " mg/L", "s", ""]) {
    assertValidationError(() => concentrationToMgPerL(q(1, unit)), {
      code: "UNIT_MISMATCH",
      path: "concentration.unit",
      expected: ["mg/L", "ug/mL", "µg/mL", "μg/mL"],
      actual: unit,
      message: "concentration.unit is not compatible with mg/L.",
    });
  }
  for (const unit of [5, null]) {
    assertValidationError(() => concentrationToMgPerL(q(1, unit)), {
      code: "INVALID_UNIT",
      path: "concentration.unit",
      expected: "unit string",
      actual: unit,
      message: "concentration.unit must be a unit string.",
    });
  }
});

test("units: populationToLog10 handles canonical log10 and linear units", () => {
  assert.equal(populationToLog10(q(0, "log10(CFU/mL)")), 0);
  assert.ok(Object.is(populationToLog10(q(-0, "log10(CFU/mL)")), -0));
  assert.equal(populationToLog10(q(-1e300, "log10(CFU/mL)")), -1e300);
  assert.equal(populationToLog10(q(1e300, "log10(CFU/mL)")), 1e300);
  assert.equal(populationToLog10(q(1, "CFU/mL")), 0);
  assert.equal(populationToLog10(q(10, "CFU/mL")), 1);
  close(populationToLog10(q(1e-300, "CFU/mL")), -300, 1e-12);
  close(populationToLog10(q(1e300, "CFU/mL")), 300, 1e-12);
  close(
    populationToLog10(q(Number.MIN_VALUE, "CFU/mL")),
    -323.3062153431158,
    1e-12,
  );
  close(
    populationToLog10(q(Number.MAX_VALUE, "CFU/mL")),
    308.25471555991675,
    1e-12,
  );
});

test("units: populationToLog10 rejects unit mismatch and non-positive linear values", () => {
  for (const unit of ["mg/L", "cfu/mL", "log10(CFU/ml)", "", "toString"]) {
    assertValidationError(() => populationToLog10(q(1, unit)), {
      code: "UNIT_MISMATCH",
      path: "populationDensity.unit",
      expected: ["CFU/mL", "log10(CFU/mL)"],
      actual: unit,
      message: "populationDensity.unit must represent population density.",
    });
  }
  for (const value of [0, -1, -0]) {
    assertValidationError(() => populationToLog10(q(value, "CFU/mL")), {
      code: "NON_POSITIVE_POPULATION",
      path: "populationDensity.value",
      expected: "> 0",
      actual: value,
      message: "populationDensity.value must be greater than zero.",
    });
  }
  for (const value of [NaN, Infinity, "1"]) {
    assertValidationError(() => populationToLog10(q(value, "CFU/mL")), {
      code: "INVALID_NUMBER",
      path: "populationDensity.value",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: value,
      message:
        "populationDensity.value must be a finite number >= -Infinity and <= Infinity.",
    });
  }
});

test("units: log10PopulationToLinear converts normal range and reports underflow/overflow", () => {
  const linear = (value) => ({
    value,
    unit: "CFU/mL",
    underflowed: false,
    overflowed: false,
  });
  assert.deepEqual(log10PopulationToLinear(0), linear(1));
  assert.deepEqual(log10PopulationToLinear(-0), linear(1));
  close(log10PopulationToLinear(-1).value, 0.1, 1e-15);
  assert.deepEqual(log10PopulationToLinear(6), linear(1e6));
  assert.deepEqual(log10PopulationToLinear(308), linear(1e308));
  assert.deepEqual(log10PopulationToLinear(-323), linear(1e-323));
  assert.deepEqual(
    log10PopulationToLinear(-323.3062153431158),
    linear(5e-324),
  );
  assert.deepEqual(
    log10PopulationToLinear(308.2547155599167),
    linear(1.7976931348620926e308),
  );

  for (const y of [-324, -1e300, -Number.MAX_VALUE]) {
    assert.deepEqual(log10PopulationToLinear(y), {
      value: null,
      unit: "CFU/mL",
      underflowed: true,
      overflowed: false,
    });
  }
  for (const y of [309, 1e300, Number.MAX_VALUE, 308.25471555991675]) {
    assert.deepEqual(log10PopulationToLinear(y), {
      value: null,
      unit: "CFU/mL",
      underflowed: false,
      overflowed: true,
    });
  }
  for (const y of [NaN, Infinity, -Infinity, "1", null, undefined]) {
    assertValidationError(() => log10PopulationToLinear(y), {
      code: "INVALID_NUMBER",
      path: "log10PopulationDensity",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: y,
      message:
        "log10PopulationDensity must be a finite number >= -Infinity and <= Infinity.",
    });
  }
});

test("units: assertQuantity validates plain object, finite value, string unit in order", () => {
  const valid = { value: 1, unit: "h", extra: 2 };
  assert.equal(assertQuantity(valid, "p"), valid);

  for (const value of [null, [], "x", new (class X {})()]) {
    assertValidationError(() => assertQuantity(value, "p"), {
      code: "INVALID_OBJECT",
      path: "p",
      expected: "plain object",
      actual: value,
      message: "p must be a plain object.",
    });
  }
  assertValidationError(() => assertQuantity({ value: NaN, unit: "h" }, "p"), {
    code: "INVALID_NUMBER",
    path: "p.value",
    expected: "finite number >= -Infinity and <= Infinity",
    actual: NaN,
    message: "p.value must be a finite number >= -Infinity and <= Infinity.",
  });
  assertValidationError(() => assertQuantity({ value: "1", unit: 5 }, "p"), {
    code: "INVALID_NUMBER",
    path: "p.value",
    expected: "finite number >= -Infinity and <= Infinity",
    actual: "1",
    message: "p.value must be a finite number >= -Infinity and <= Infinity.",
  });
  for (const unit of [5, null, ["h"], {}]) {
    assertValidationError(() => assertQuantity({ value: 1, unit }, "p"), {
      code: "INVALID_UNIT",
      path: "p.unit",
      expected: "unit string",
      actual: unit,
      message: "p.unit must be a unit string.",
    });
  }
});

test("units: makeQuantity validates finite value and returns fresh quantity", () => {
  assert.deepEqual(makeQuantity(1, "h"), { value: 1, unit: "h" });
  assert.deepEqual(makeQuantity(0, "mg/L"), { value: 0, unit: "mg/L" });
  assert.ok(Object.is(makeQuantity(-0, "h").value, -0));
  assert.deepEqual(makeQuantity(1e300, "CFU/mL"), {
    value: 1e300,
    unit: "CFU/mL",
  });
  assert.deepEqual(makeQuantity(1, 5), { value: 1, unit: 5 });
  assert.deepEqual(makeQuantity(1), { value: 1, unit: undefined });
  assert.notEqual(makeQuantity(1, "h"), makeQuantity(1, "h"));

  for (const value of [
    NaN,
    Infinity,
    -Infinity,
    "1",
    null,
    undefined,
    true,
    [],
    {},
  ]) {
    assertValidationError(() => makeQuantity(value, "h"), {
      code: "INVALID_NUMBER",
      path: "quantity.value",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: value,
      message:
        "quantity.value must be a finite number >= -Infinity and <= Infinity.",
    });
  }
});
