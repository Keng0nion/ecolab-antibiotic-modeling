// R20 model contract tests: growth parameter validation, Regoes response
// boundaries, analytic logistic integration and constant-exposure composition.
import test from "node:test";
import assert from "node:assert/strict";
import { ScientificValidationError } from "../model/errors.js";
import {
  advanceConstantExposure,
  advancePopulationAnalytically,
  evaluateRegoesNetGrowth,
  validateGrowthParameters,
} from "../model/regoes-logistic-v1.js";
import { loadResolvedModel } from "./helpers/fixtures.js";

const resolvedModel = await loadResolvedModel();
const parameters = resolvedModel.parameters;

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

const validParameters = () => ({
  psiMaxLog10PerHour: 1,
  carryingCapacityLog10CfuPerMl: 9,
  drugs: {
    d: { zMicMgPerL: 1, hillKappa: 1, psiMinLog10PerHour: -1 },
  },
});

test("regoes: validateGrowthParameters accepts valid parameters and returns identity", () => {
  const params = validParameters();
  assert.equal(validateGrowthParameters(params), params);
  const negativeCapacity = { ...validParameters(), carryingCapacityLog10CfuPerMl: -5 };
  assert.equal(validateGrowthParameters(negativeCapacity), negativeCapacity);
  const noDrugs = { ...validParameters(), drugs: {} };
  assert.equal(validateGrowthParameters(noDrugs), noDrugs);
  const extreme = {
    psiMaxLog10PerHour: Number.MIN_VALUE,
    carryingCapacityLog10CfuPerMl: 9,
    drugs: {
      d: {
        zMicMgPerL: Number.MIN_VALUE,
        hillKappa: Number.MIN_VALUE,
        psiMinLog10PerHour: -1e-300,
      },
    },
  };
  assert.equal(validateGrowthParameters(extreme), extreme);
});

test("regoes: validateGrowthParameters rejects invalid psiMax, capacity, drugs container and drug fields", () => {
  for (const value of [null, [], "x", new (class X {})()]) {
    assertValidationError(() => validateGrowthParameters(value), {
      code: "INVALID_OBJECT",
      path: "parameters",
      expected: "plain object",
      actual: value,
      message: "parameters must be a plain object.",
    });
  }
  for (const value of [undefined, 0, -1, NaN, Infinity, "1"]) {
    assertValidationError(
      () => validateGrowthParameters({ ...validParameters(), psiMaxLog10PerHour: value }),
      {
        code: "INVALID_NUMBER",
        path: "parameters.psiMaxLog10PerHour",
        expected: "finite number > 0 and <= Infinity",
        actual: value,
        message:
          "parameters.psiMaxLog10PerHour must be a finite number > 0 and <= Infinity.",
      },
    );
  }
  for (const value of [undefined, NaN, Infinity, "9"]) {
    assertValidationError(
      () =>
        validateGrowthParameters({
          ...validParameters(),
          carryingCapacityLog10CfuPerMl: value,
        }),
      {
        code: "INVALID_NUMBER",
        path: "parameters.carryingCapacityLog10CfuPerMl",
        expected: "finite number >= -Infinity and <= Infinity",
        actual: value,
        message:
          "parameters.carryingCapacityLog10CfuPerMl must be a finite number >= -Infinity and <= Infinity.",
      },
    );
  }
  for (const value of [undefined, null, [], "x"]) {
    assertValidationError(
      () => validateGrowthParameters({ ...validParameters(), drugs: value }),
      {
        code: "INVALID_OBJECT",
        path: "parameters.drugs",
        expected: "plain object",
        actual: value,
        message: "parameters.drugs must be a plain object.",
      },
    );
  }
  for (const value of [null, [], "x"]) {
    assertValidationError(
      () => validateGrowthParameters({ ...validParameters(), drugs: { d: value } }),
      {
        code: "INVALID_OBJECT",
        path: "parameters.drugs.d",
        expected: "plain object",
        actual: value,
        message: "parameters.drugs.d must be a plain object.",
      },
    );
  }
  for (const value of [undefined, 0, -1, NaN, Infinity, "1"]) {
    assertValidationError(
      () =>
        validateGrowthParameters({
          ...validParameters(),
          drugs: { d: { ...validParameters().drugs.d, zMicMgPerL: value } },
        }),
      {
        code: "INVALID_NUMBER",
        path: "parameters.drugs.d.zMicMgPerL",
        expected: "finite number > 0 and <= Infinity",
        actual: value,
        message:
          "parameters.drugs.d.zMicMgPerL must be a finite number > 0 and <= Infinity.",
      },
    );
    assertValidationError(
      () =>
        validateGrowthParameters({
          ...validParameters(),
          drugs: { d: { ...validParameters().drugs.d, hillKappa: value } },
        }),
      {
        code: "INVALID_NUMBER",
        path: "parameters.drugs.d.hillKappa",
        expected: "finite number > 0 and <= Infinity",
        actual: value,
        message:
          "parameters.drugs.d.hillKappa must be a finite number > 0 and <= Infinity.",
      },
    );
  }
  for (const value of [undefined, NaN, Infinity, "-1"]) {
    assertValidationError(
      () =>
        validateGrowthParameters({
          ...validParameters(),
          drugs: { d: { ...validParameters().drugs.d, psiMinLog10PerHour: value } },
        }),
      {
        code: "INVALID_NUMBER",
        path: "parameters.drugs.d.psiMinLog10PerHour",
        expected: "finite number >= -Infinity and <= 0",
        actual: value,
        message:
          "parameters.drugs.d.psiMinLog10PerHour must be a finite number >= -Infinity and <= 0.",
      },
    );
  }
  for (const value of [0, -0]) {
    assertValidationError(
      () =>
        validateGrowthParameters({
          ...validParameters(),
          drugs: { d: { ...validParameters().drugs.d, psiMinLog10PerHour: value } },
        }),
      {
        code: "INVALID_PSI_MIN",
        path: "parameters.drugs.d.psiMinLog10PerHour",
        expected: "< 0",
        actual: value,
        message: "psiMin must be negative.",
      },
    );
  }
  assertValidationError(
    () =>
      validateGrowthParameters({
        ...validParameters(),
        drugs: { d: { ...validParameters().drugs.d, psiMinLog10PerHour: 0.1 } },
      }),
    {
      code: "INVALID_NUMBER",
      path: "parameters.drugs.d.psiMinLog10PerHour",
      expected: "finite number >= -Infinity and <= 0",
      actual: 0.1,
      message:
        "parameters.drugs.d.psiMinLog10PerHour must be a finite number >= -Infinity and <= 0.",
    },
  );
  assertValidationError(
    () =>
      validateGrowthParameters({
        ...validParameters(),
        drugs: {
          ...validParameters().drugs,
          second: { zMicMgPerL: 0, hillKappa: 1, psiMinLog10PerHour: -1 },
        },
      }),
    {
      code: "INVALID_NUMBER",
      path: "parameters.drugs.second.zMicMgPerL",
      expected: "finite number > 0 and <= Infinity",
      actual: 0,
      message:
        "parameters.drugs.second.zMicMgPerL must be a finite number > 0 and <= Infinity.",
    },
  );
});

test("regoes: evaluateRegoesNetGrowth handles control drug and zero concentration", () => {
  assert.equal(
    evaluateRegoesNetGrowth(parameters, "none", 0),
    parameters.psiMaxLog10PerHour,
  );
  assertValidationError(
    () => evaluateRegoesNetGrowth(parameters, "none", 1e-300),
    {
      code: "CONTROL_WITH_NONZERO_CONCENTRATION",
      path: "concentrationMgPerL",
      expected: 0,
      actual: 1e-300,
      message: "The no-antibiotic control must have zero concentration.",
    },
  );
  for (const value of [-1, NaN, Infinity, "0"]) {
    assertValidationError(
      () => evaluateRegoesNetGrowth(parameters, "none", value),
      {
        code: "INVALID_NUMBER",
        path: "concentrationMgPerL",
        expected: "finite number >= 0 and <= Infinity",
        actual: value,
        message:
          "concentrationMgPerL must be a finite number >= 0 and <= Infinity.",
      },
    );
  }
  assert.equal(
    evaluateRegoesNetGrowth(parameters, "none", -0),
    parameters.psiMaxLog10PerHour,
  );
  for (const [drugId, drug] of Object.entries(parameters.drugs)) {
    assert.equal(
      evaluateRegoesNetGrowth(parameters, drugId, -0),
      parameters.psiMaxLog10PerHour,
    );
    close(
      evaluateRegoesNetGrowth(parameters, drugId, 5e-324),
      parameters.psiMaxLog10PerHour,
      1e-15,
    );
    assert.ok(Number.isFinite(drug.zMicMgPerL));
  }
});

test("regoes: evaluateRegoesNetGrowth rejects unknown drugs and invalid concentrations", () => {
  for (const drugId of ["", undefined, null, 5]) {
    assertValidationError(
      () => evaluateRegoesNetGrowth(parameters, drugId, 0.1),
      {
        code: "UNKNOWN_DRUG",
        path: "drugId",
        expected: Object.keys(parameters.drugs),
        actual: drugId,
        message: `Unknown drug ID: ${drugId}.`,
      },
    );
  }
  const emptyDrugs = { ...parameters, drugs: {} };
  assertValidationError(
    () => evaluateRegoesNetGrowth(emptyDrugs, "ciprofloxacin", 0.1),
    {
      code: "UNKNOWN_DRUG",
      path: "drugId",
      expected: [],
      actual: "ciprofloxacin",
      message: "Unknown drug ID: ciprofloxacin.",
    },
  );
  for (const value of [null, undefined, [], {}]) {
    assertValidationError(
      () => evaluateRegoesNetGrowth(parameters, "ciprofloxacin", value),
      {
        code: "INVALID_NUMBER",
        path: "concentrationMgPerL",
        expected: "finite number >= 0 and <= Infinity",
        actual: value,
        message:
          "concentrationMgPerL must be a finite number >= 0 and <= Infinity.",
      },
    );
  }
  const badParameters = { ...parameters, psiMaxLog10PerHour: 0 };
  assertValidationError(
    () => evaluateRegoesNetGrowth(badParameters, "ciprofloxacin", -1),
    {
      code: "INVALID_NUMBER",
      path: "parameters.psiMaxLog10PerHour",
      expected: "finite number > 0 and <= Infinity",
      actual: 0,
      message:
        "parameters.psiMaxLog10PerHour must be a finite number > 0 and <= Infinity.",
    },
  );
});

test("regoes: evaluateRegoesNetGrowth snaps near-zero within ZERO_TOLERANCE", () => {
  const cipro = parameters.drugs.ciprofloxacin;
  assert.equal(
    evaluateRegoesNetGrowth(parameters, "ciprofloxacin", cipro.zMicMgPerL * (1 + 1e-15)),
    0,
  );
  assert.equal(
    evaluateRegoesNetGrowth(parameters, "ciprofloxacin", cipro.zMicMgPerL * (1 - 1e-15)),
    0,
  );
  close(
    evaluateRegoesNetGrowth(parameters, "ciprofloxacin", cipro.zMicMgPerL * (1 + 1e-12)),
    -4.437006317914438e-13,
    1e-15,
  );
  close(
    evaluateRegoesNetGrowth(parameters, "ciprofloxacin", cipro.zMicMgPerL * (1 - 1e-12)),
    4.4375614294267507e-13,
    1e-15,
  );
  close(
    evaluateRegoesNetGrowth(parameters, "ciprofloxacin", cipro.zMicMgPerL * 1e-12),
    parameters.psiMaxLog10PerHour,
    1e-12,
  );
  close(
    evaluateRegoesNetGrowth(parameters, "ciprofloxacin", cipro.zMicMgPerL * 1e12),
    cipro.psiMinLog10PerHour,
    1e-10,
  );
  const synthetic = {
    psiMaxLog10PerHour: 0.4300428509485446,
    carryingCapacityLog10CfuPerMl: 9,
    drugs: {
      syn: { zMicMgPerL: 1, hillKappa: 1, psiMinLog10PerHour: -1e-15 },
    },
  };
  assert.equal(evaluateRegoesNetGrowth(synthetic, "syn", 1e6), 0);
});

test("regoes: advancePopulationAnalytically validates inputs and capacity", () => {
  assertValidationError(() => advancePopulationAnalytically(10, 0.43, 1, 9), {
    code: "POPULATION_ABOVE_CAPACITY",
    path: "state.log10PopulationDensity",
    expected: "<= 9",
    actual: 10,
    message: "Population density cannot start above carrying capacity.",
  });
  assertValidationError(
    () => advancePopulationAnalytically(9 + 1e-12, 0.43, 1, 9),
    {
      code: "POPULATION_ABOVE_CAPACITY",
      path: "state.log10PopulationDensity",
      expected: "<= 9",
      actual: 9.000000000001,
      message: "Population density cannot start above carrying capacity.",
    },
  );
  assert.equal(advancePopulationAnalytically(9, 0.43, 1, 9), 9);
  assert.ok(Number.isFinite(advancePopulationAnalytically(9 - 1e-12, 0.43, 1, 9)));

  for (const value of [NaN, Infinity, "6"]) {
    assertValidationError(
      () => advancePopulationAnalytically(value, 0.43, 1, 9),
      {
        code: "INVALID_NUMBER",
        path: "state.log10PopulationDensity",
        expected: "finite number >= -Infinity and <= Infinity",
        actual: value,
        message:
          "state.log10PopulationDensity must be a finite number >= -Infinity and <= Infinity.",
      },
    );
  }
  for (const value of [NaN, Infinity, "0.4"]) {
    assertValidationError(
      () => advancePopulationAnalytically(6, value, 1, 9),
      {
        code: "INVALID_NUMBER",
        path: "netGrowthLog10PerHour",
        expected: "finite number >= -Infinity and <= Infinity",
        actual: value,
        message:
          "netGrowthLog10PerHour must be a finite number >= -Infinity and <= Infinity.",
      },
    );
  }
  for (const value of [-1, NaN, Infinity, "1"]) {
    assertValidationError(
      () => advancePopulationAnalytically(6, 0.43, value, 9),
      {
        code: "INVALID_NUMBER",
        path: "durationHours",
        expected: "finite number >= 0 and <= Infinity",
        actual: value,
        message: "durationHours must be a finite number >= 0 and <= Infinity.",
      },
    );
  }
  for (const value of [NaN, Infinity, "9"]) {
    assertValidationError(
      () => advancePopulationAnalytically(6, 0.43, 1, value),
      {
        code: "INVALID_NUMBER",
        path: "carryingCapacityLog10CfuPerMl",
        expected: "finite number >= -Infinity and <= Infinity",
        actual: value,
        message:
          "carryingCapacityLog10CfuPerMl must be a finite number >= -Infinity and <= Infinity.",
      },
    );
  }
  assertValidationError(() => advancePopulationAnalytically(10, 0, 0, 9), {
    code: "POPULATION_ABOVE_CAPACITY",
    path: "state.log10PopulationDensity",
    expected: "<= 9",
    actual: 10,
    message: "Population density cannot start above carrying capacity.",
  });
  assertValidationError(() => advancePopulationAnalytically(10, NaN, 0, 9), {
    code: "INVALID_NUMBER",
    path: "netGrowthLog10PerHour",
    expected: "finite number >= -Infinity and <= Infinity",
    actual: NaN,
    message:
      "netGrowthLog10PerHour must be a finite number >= -Infinity and <= Infinity.",
  });
});

test("regoes: advancePopulationAnalytically handles zero/negative growth and extreme regimes", () => {
  assert.equal(advancePopulationAnalytically(6, 0.43, 0, 9), 6);
  assert.equal(advancePopulationAnalytically(6, -0, 1, 9), 6);
  assert.equal(advancePopulationAnalytically(6, 0.43, -0, 9), 6);
  assert.equal(advancePopulationAnalytically(9, -1, 1, 9), 8);
  assert.equal(advancePopulationAnalytically(6, -2, 10, 9), -14);
  assert.equal(advancePopulationAnalytically(9, 1, 1, 9), 9);
  assert.equal(advancePopulationAnalytically(6, 0.43, 1e300, 9), 9);
  close(advancePopulationAnalytically(-10, 0.43, 1, 9), -9.57, 1e-12);
  close(advancePopulationAnalytically(-10, 0.43, 0.1, 9), -9.957, 1e-12);
  assert.equal(advancePopulationAnalytically(-10, 0.43, 100, 9), 9);

  const nearCapacity = advancePopulationAnalytically(9 - 1e-12, 0.43, 1, 9);
  assert.ok(Number.isFinite(nearCapacity));
  assert.ok(nearCapacity > 9 - 1e-12);
  assert.ok(nearCapacity <= 9);
  assert.equal(advancePopulationAnalytically(9 - 1e-300, 0.43, 1, 9), 9);
  assert.ok(Object.is(advancePopulationAnalytically(-0, 0.43, 1, 0), 0));
  assert.equal(advancePopulationAnalytically(-1e300, 0.43, 1, 9), -1e300);
  close(
    advancePopulationAnalytically(-1e300, 0.43, 1e300, 9),
    -5.700000000000001e299,
    1e299 * 1e-12,
  );
  assert.equal(advancePopulationAnalytically(-1e300, 0.43, 1e308, 9), 9);
});

test("regoes: advanceConstantExposure composes state and exposure", () => {
  const state = { timeHours: 0, log10PopulationDensity: 6 };
  const snapshot = { ...state };
  const result = advanceConstantExposure(resolvedModel, state, {
    drugId: "none",
    concentrationMgPerL: 0,
    durationHours: 1,
  });
  assert.deepEqual(Object.keys(result), [
    "timeHours",
    "log10PopulationDensity",
    "netGrowthLog10PerHour",
  ]);
  assert.equal(result.timeHours, 1);
  assert.equal(result.netGrowthLog10PerHour, parameters.psiMaxLog10PerHour);
  close(
    result.log10PopulationDensity,
    advancePopulationAnalytically(6, parameters.psiMaxLog10PerHour, 1, 9),
    1e-12,
  );
  assert.deepEqual(state, snapshot);

  const zero = advanceConstantExposure(resolvedModel, state, {
    drugId: "none",
    concentrationMgPerL: 0,
    durationHours: 0,
  });
  assert.equal(zero.timeHours, 0);
  assert.equal(zero.log10PopulationDensity, 6);
  assert.equal(zero.netGrowthLog10PerHour, parameters.psiMaxLog10PerHour);

  const cipro = advanceConstantExposure(resolvedModel, state, {
    drugId: "ciprofloxacin",
    concentrationMgPerL: 0.068,
    durationHours: 1,
  });
  assert.equal(
    cipro.netGrowthLog10PerHour,
    evaluateRegoesNetGrowth(parameters, "ciprofloxacin", 0.068),
  );

  const invalidContainers = [
    [null, state, { drugId: "none", concentrationMgPerL: 0, durationHours: 1 }, "resolvedModel"],
    [[], state, { drugId: "none", concentrationMgPerL: 0, durationHours: 1 }, "resolvedModel"],
    ["x", state, { drugId: "none", concentrationMgPerL: 0, durationHours: 1 }, "resolvedModel"],
    [resolvedModel, null, { drugId: "none", concentrationMgPerL: 0, durationHours: 1 }, "state"],
    [resolvedModel, [], { drugId: "none", concentrationMgPerL: 0, durationHours: 1 }, "state"],
    [resolvedModel, "x", { drugId: "none", concentrationMgPerL: 0, durationHours: 1 }, "state"],
    [resolvedModel, state, null, "exposure"],
    [resolvedModel, state, [], "exposure"],
    [resolvedModel, state, "x", "exposure"],
  ];
  for (const [modelArg, stateArg, exposureArg, path] of invalidContainers) {
    const actual = path === "resolvedModel" ? modelArg : path === "state" ? stateArg : exposureArg;
    assertValidationError(
      () => advanceConstantExposure(modelArg, stateArg, exposureArg),
      {
        code: "INVALID_OBJECT",
        path,
        expected: "plain object",
        actual,
        message: `${path} must be a plain object.`,
      },
    );
  }

  assertValidationError(
    () =>
      advanceConstantExposure(
        { ...resolvedModel, parameters: undefined },
        state,
        { drugId: "none", concentrationMgPerL: 0, durationHours: 1 },
      ),
    {
      code: "INVALID_OBJECT",
      path: "parameters",
      expected: "plain object",
      actual: undefined,
      message: "parameters must be a plain object.",
    },
  );
  assertValidationError(
    () =>
      advanceConstantExposure(resolvedModel, state, {
        drugId: "none",
        concentrationMgPerL: 0,
        durationHours: -1,
      }),
    {
      code: "INVALID_NUMBER",
      path: "durationHours",
      expected: "finite number >= 0 and <= Infinity",
      actual: -1,
      message: "durationHours must be a finite number >= 0 and <= Infinity.",
    },
  );
  assertValidationError(
    () =>
      advanceConstantExposure(resolvedModel, state, {
        concentrationMgPerL: 0,
        durationHours: 1,
      }),
    {
      code: "UNKNOWN_DRUG",
      path: "drugId",
      expected: Object.keys(parameters.drugs),
      actual: undefined,
      message: "Unknown drug ID: undefined.",
    },
  );
  assertValidationError(
    () =>
      advanceConstantExposure(resolvedModel, state, {
        drugId: "none",
        durationHours: 1,
      }),
    {
      code: "INVALID_NUMBER",
      path: "concentrationMgPerL",
      expected: "finite number >= 0 and <= Infinity",
      actual: undefined,
      message:
        "concentrationMgPerL must be a finite number >= 0 and <= Infinity.",
    },
  );
  assertValidationError(
    () =>
      advanceConstantExposure(
        resolvedModel,
        { timeHours: 0, log10PopulationDensity: 10 },
        { drugId: "none", concentrationMgPerL: 0, durationHours: 1 },
      ),
    {
      code: "POPULATION_ABOVE_CAPACITY",
      path: "state.log10PopulationDensity",
      expected: "<= 9",
      actual: 10,
      message: "Population density cannot start above carrying capacity.",
    },
  );
  assertValidationError(
    () =>
      advanceConstantExposure(
        resolvedModel,
        { timeHours: 0 },
        { drugId: "none", concentrationMgPerL: 0, durationHours: 1 },
      ),
    {
      code: "INVALID_NUMBER",
      path: "state.log10PopulationDensity",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: undefined,
      message:
        "state.log10PopulationDensity must be a finite number >= -Infinity and <= Infinity.",
    },
  );
});
