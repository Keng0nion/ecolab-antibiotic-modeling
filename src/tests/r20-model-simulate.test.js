// R20 model contract tests: piecewise simulation trajectories, boundary
// tolerance, unit equivalence, diagnostics and request validation.
import test from "node:test";
import assert from "node:assert/strict";
import { ScientificValidationError } from "../model/errors.js";
import {
  normalizePiecewiseProtocol,
  segmentAtTime,
} from "../model/protocol.js";
import {
  advancePopulationAnalytically,
  evaluateRegoesNetGrowth,
} from "../model/regoes-logistic-v1.js";
import { simulatePiecewise } from "../model/simulate-piecewise.js";
import { loadResolvedModel } from "./helpers/fixtures.js";

const resolvedModel = await loadResolvedModel();
const parameters = resolvedModel.parameters;

const q = (value, unit) => ({ value, unit });
const seg = (
  start,
  end,
  concentration = 0,
  su = "h",
  eu = "h",
  cu = "mg/L",
) => ({
  start: q(start, su),
  end: q(end, eu),
  concentration: q(concentration, cu),
});
const protocol = (segments, drugId = "ciprofloxacin") => ({
  kind: "piecewise_constant",
  drugId,
  segments,
});
const request = (overrides = {}) => ({
  initialState: { populationDensity: q(1e6, "CFU/mL") },
  protocol: protocol([seg(0, 1, 0)]),
  sampleTimes: [q(0, "h"), q(1, "h")],
  observation: {},
  ...overrides,
});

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

test("simulate: multi-segment trajectory is right-continuous and latent-continuous", () => {
  const req = request({
    protocol: protocol([seg(0, 1, 0), seg(1, 2, 0.068), seg(2, 3, 0)]),
    sampleTimes: [0, 0.5, 1, 1.5, 2, 2.5, 3].map((t) => q(t, "h")),
    observation: { detectionLimit: q(10, "CFU/mL") },
  });
  const snapshot = JSON.parse(JSON.stringify(req));
  const result = simulatePiecewise(resolvedModel, req);
  const { trajectory } = result;

  assert.equal(trajectory.length, 7);
  assert.deepEqual(
    trajectory.map((row) => row.timeHours),
    [0, 0.5, 1, 1.5, 2, 2.5, 3],
  );
  assert.deepEqual(
    trajectory.map((row) => row.concentrationMgPerL),
    [0, 0, 0.068, 0.068, 0, 0, 0],
  );
  const expectedGrowth = [
    parameters.psiMaxLog10PerHour,
    parameters.psiMaxLog10PerHour,
    -1.1855236655894,
    -1.1855236655894,
    parameters.psiMaxLog10PerHour,
    parameters.psiMaxLog10PerHour,
    parameters.psiMaxLog10PerHour,
  ];
  const expectedLatent = [
    6,
    6.214743274811308,
    6.429308732192989,
    5.8365468993982885,
    5.243785066603588,
    5.458757719033793,
    5.673699135866592,
  ];
  for (let index = 0; index < trajectory.length; index += 1) {
    close(trajectory[index].netGrowthLog10PerHour, expectedGrowth[index], 1e-12);
    close(trajectory[index].latentLog10PopulationDensity, expectedLatent[index], 1e-12);
  }
  close(
    trajectory[2].latentLog10PopulationDensity,
    advancePopulationAnalytically(
      trajectory[0].latentLog10PopulationDensity,
      trajectory[0].netGrowthLog10PerHour,
      1,
      9,
    ),
    1e-12,
  );
  close(
    trajectory[4].latentLog10PopulationDensity,
    advancePopulationAnalytically(
      trajectory[2].latentLog10PopulationDensity,
      trajectory[2].netGrowthLog10PerHour,
      1,
      9,
    ),
    1e-12,
  );
  assert.deepEqual(Object.keys(trajectory[0]), [
    "timeHours",
    "drugId",
    "concentrationMgPerL",
    "netGrowthLog10PerHour",
    "latentLog10PopulationDensity",
    "belowDetectionLimit",
    "detectionLimitLog10",
  ]);
  assert.deepEqual(Object.keys(result), [
    "model",
    "protocol",
    "trajectory",
    "diagnostics",
  ]);
  assert.equal(result.model, resolvedModel.ref);
  assert.deepEqual(result.diagnostics, {
    integration: "piecewise analytic",
    latentStateIsCensoredByDetectionLimit: false,
    warnings: resolvedModel.warnings,
  });
  assert.notEqual(result.diagnostics.warnings, resolvedModel.warnings);
  assert.deepEqual(JSON.parse(JSON.stringify(result)), result);
  assert.deepEqual(req, snapshot);
  assert.ok(Object.isFrozen(result.protocol));
  assert.ok(Object.isFrozen(result.protocol.segments[0]));
});

test("simulate: sample times are normalized and end appended", () => {
  const cases = [
    { sampleTimes: [q(0.5, "h")], end: 3, expected: [0, 0.5, 3] },
    { sampleTimes: [q(3, "h")], end: 3, expected: [0, 3] },
    { sampleTimes: [q(0, "h")], end: 3, expected: [0, 3] },
    {
      sampleTimes: [q(0, "h"), q(1 - 1e-12, "h")],
      end: 1,
      expected: [0, 1],
    },
    {
      sampleTimes: [q(0, "h"), q(1 - 2e-12, "h")],
      end: 1,
      expected: [0, 0.999999999998, 1],
    },
    {
      sampleTimes: [q(0, "h"), q(1, "h"), q(1 + Number.EPSILON, "h")],
      end: 2,
      expected: [0, 1, 1.0000000000000002, 2],
    },
  ];
  for (const { sampleTimes, end, expected } of cases) {
    const result = simulatePiecewise(
      resolvedModel,
      request({ protocol: protocol([seg(0, end, 0)]), sampleTimes }),
    );
    assert.deepEqual(
      result.trajectory.map((row) => row.timeHours),
      expected,
    );
  }
  const mixed = simulatePiecewise(
    resolvedModel,
    request({
      protocol: protocol([seg(0, 2, 0)]),
      sampleTimes: [q(0, "min"), q(60, "min"), q(2, "h")],
    }),
  );
  assert.deepEqual(
    mixed.trajectory.map((row) => row.timeHours),
    [0, 1, 2],
  );
});

test("simulate: boundary tolerance selects right-continuous segment", () => {
  const protocol3 = protocol([seg(0, 1, 0), seg(1, 2, 0.068), seg(2, 3, 0)]);
  const cases = [
    [1 - 5e-13, 0.068],
    [1 - 1e-12, 0.068],
    [1 - 2e-12, 0],
    [1 - 1.1e-12, 0],
  ];
  for (const [time, expectedConcentration] of cases) {
    const result = simulatePiecewise(
      resolvedModel,
      request({
        protocol: protocol3,
        sampleTimes: [q(0, "h"), q(time, "h"), q(3, "h")],
      }),
    );
    assert.equal(result.trajectory[1].timeHours, time);
    assert.equal(result.trajectory[1].concentrationMgPerL, expectedConcentration);
  }
});

test("simulate: unit-equivalent requests produce identical trajectories", () => {
  const requestA = request({
    protocol: protocol([seg(0, 1, 0), seg(1, 2, 0.068), seg(2, 3, 0)]),
    sampleTimes: [0, 0.5, 1, 1.5, 2, 2.5, 3].map((t) => q(t, "h")),
    observation: { detectionLimit: q(10, "CFU/mL") },
  });
  const requestB = request({
    protocol: protocol([
      seg(0, 60, 0, "min", "min"),
      seg(60, 120, 0.068, "min", "min", "ug/mL"),
      seg(120, 180, 0, "min", "min"),
    ]),
    sampleTimes: [0, 30, 60, 90, 120, 150, 180].map((t) => q(t, "min")),
    observation: { detectionLimit: q(10, "CFU/mL") },
  });
  const resultA = simulatePiecewise(resolvedModel, requestA);
  const resultB = simulatePiecewise(resolvedModel, requestB);
  assert.deepEqual(resultB.trajectory, resultA.trajectory);
  assert.deepEqual(resultB.protocol, resultA.protocol);

  for (const unit of ["µg/mL", "μg/mL"]) {
    const variant = simulatePiecewise(
      resolvedModel,
      request({
        protocol: protocol([seg(0, 1, 0.068, "h", "h", unit)]),
        sampleTimes: [q(0, "h"), q(1, "h")],
      }),
    );
    const base = simulatePiecewise(
      resolvedModel,
      request({
        protocol: protocol([seg(0, 1, 0.068, "h", "h", "mg/L")]),
        sampleTimes: [q(0, "h"), q(1, "h")],
      }),
    );
    assert.deepEqual(variant.trajectory, base.trajectory);
  }
});

test("simulate: splitting a constant segment preserves trajectory", () => {
  const single = simulatePiecewise(
    resolvedModel,
    request({
      protocol: protocol([seg(0, 2, 0.068)]),
      sampleTimes: [q(0, "h"), q(1, "h"), q(2, "h")],
    }),
  );
  const split = simulatePiecewise(
    resolvedModel,
    request({
      protocol: protocol([seg(0, 1, 0.068), seg(1, 2, 0.068)]),
      sampleTimes: [q(0, "h"), q(1, "h"), q(2, "h")],
    }),
  );
  assert.deepEqual(split.trajectory, single.trajectory);

  const coarse = simulatePiecewise(
    resolvedModel,
    request({
      protocol: protocol([seg(0, 3, 0.068)]),
      sampleTimes: [q(0, "h"), q(3, "h")],
    }),
  );
  const fine = simulatePiecewise(
    resolvedModel,
    request({
      protocol: protocol([seg(0, 3, 0.068)]),
      sampleTimes: [0, 0.5, 1, 1.5, 2, 2.5, 3].map((t) => q(t, "h")),
    }),
  );
  close(
    coarse.trajectory.at(-1).latentLog10PopulationDensity,
    fine.trajectory.at(-1).latentLog10PopulationDensity,
    1e-12,
  );
});

test("simulate: rejects unknown drug with exact error", () => {
  const unknown = {
    code: "UNKNOWN_DRUG",
    path: "protocol.drugId",
    expected: Object.keys(parameters.drugs),
    actual: "nope",
    message: "Unknown drug ID: nope.",
  };
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([seg(0, 1, 0)], "nope") }),
      ),
    unknown,
  );
  const emptyDrugsModel = {
    ...resolvedModel,
    parameters: { ...parameters, drugs: {} },
  };
  assertValidationError(
    () =>
      simulatePiecewise(
        emptyDrugsModel,
        request({ protocol: protocol([seg(0, 1, 0)], "ciprofloxacin") }),
      ),
    {
      code: "UNKNOWN_DRUG",
      path: "protocol.drugId",
      expected: [],
      actual: "ciprofloxacin",
      message: "Unknown drug ID: ciprofloxacin.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([seg(0, 1, 0)], "nope"), sampleTimes: [] }),
      ),
    unknown,
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          protocol: protocol([seg(0, 1, 0)], "nope"),
          initialState: { populationDensity: q(1e10, "CFU/mL") },
        }),
      ),
    unknown,
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([seg(0, 1, 0)], "nope"), observation: [] }),
      ),
    unknown,
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          protocol: {
            kind: "piecewise",
            drugId: "nope",
            segments: [seg(0, 1, 0)],
          },
        }),
      ),
    {
      code: "UNSUPPORTED_PROTOCOL",
      path: "protocol.kind",
      expected: "piecewise_constant",
      actual: "piecewise",
      message: "Only piecewise-constant protocols are supported.",
    },
  );
});

test("simulate: rejects initial population above capacity", () => {
  const aboveCapacity = (actual) => ({
    code: "POPULATION_ABOVE_CAPACITY",
    path: "initialState.populationDensity",
    expected: "<= 9 log10(CFU/mL)",
    actual,
    message: "Initial population cannot exceed carrying capacity.",
  });
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ initialState: { populationDensity: q(1e10, "CFU/mL") } }),
      ),
    aboveCapacity(10),
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          initialState: {
            populationDensity: q(1e9 * (1 + 1e-12), "CFU/mL"),
          },
        }),
      ),
    aboveCapacity(9.000000000000433),
  );
  const atCapacity = simulatePiecewise(
    resolvedModel,
    request({ initialState: { populationDensity: q(1e9, "CFU/mL") } }),
  );
  assert.equal(atCapacity.trajectory[0].latentLog10PopulationDensity, 9);
  const belowCapacity = simulatePiecewise(
    resolvedModel,
    request({
      initialState: { populationDensity: q(1e9 * (1 - 1e-12), "CFU/mL") },
    }),
  );
  assert.ok(belowCapacity.trajectory[0].latentLog10PopulationDensity < 9);
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          initialState: { populationDensity: q(10, "log10(CFU/mL)") },
        }),
      ),
    aboveCapacity(10),
  );
  for (const value of [0, -1]) {
    assertValidationError(
      () =>
        simulatePiecewise(
          resolvedModel,
          request({
            initialState: { populationDensity: q(value, "CFU/mL") },
          }),
        ),
      {
        code: "NON_POSITIVE_POPULATION",
        path: "initialState.populationDensity.value",
        expected: "> 0",
        actual: value,
        message:
          "initialState.populationDensity.value must be greater than zero.",
      },
    );
  }
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          initialState: { populationDensity: q(1e6, "mg/L") },
        }),
      ),
    {
      code: "UNIT_MISMATCH",
      path: "initialState.populationDensity.unit",
      expected: ["CFU/mL", "log10(CFU/mL)"],
      actual: "mg/L",
      message:
        "initialState.populationDensity.unit must represent population density.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          initialState: { populationDensity: q(NaN, "CFU/mL") },
        }),
      ),
    {
      code: "INVALID_NUMBER",
      path: "initialState.populationDensity.value",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: NaN,
      message:
        "initialState.populationDensity.value must be a finite number >= -Infinity and <= Infinity.",
    },
  );
  for (const initialState of [{}, []]) {
    assertValidationError(
      () => simulatePiecewise(resolvedModel, request({ initialState })),
      {
        code: "INVALID_OBJECT",
        path: "initialState.populationDensity",
        expected: "plain object",
        actual: undefined,
        message: "initialState.populationDensity must be a plain object.",
      },
    );
  }
});

test("simulate: observation handling and detection limit boundary", () => {
  for (const observation of [undefined, null, {}]) {
    const req = request();
    if (observation === undefined) delete req.observation;
    else req.observation = observation;
    const result = simulatePiecewise(resolvedModel, req);
    assert.equal(result.trajectory[0].detectionLimitLog10, null);
    assert.equal(result.trajectory[0].belowDetectionLimit, false);
  }
  const atLimit = simulatePiecewise(
    resolvedModel,
    request({
      initialState: { populationDensity: q(10, "CFU/mL") },
      observation: { detectionLimit: q(10, "CFU/mL") },
    }),
  );
  assert.equal(atLimit.trajectory[0].latentLog10PopulationDensity, 1);
  assert.equal(atLimit.trajectory[0].detectionLimitLog10, 1);
  assert.equal(atLimit.trajectory[0].belowDetectionLimit, false);

  const belowLimit = simulatePiecewise(
    resolvedModel,
    request({
      initialState: { populationDensity: q(0.999999999999, "log10(CFU/mL)") },
      observation: { detectionLimit: q(10, "CFU/mL") },
    }),
  );
  assert.equal(belowLimit.trajectory[0].belowDetectionLimit, true);

  const zeroLimit = simulatePiecewise(
    resolvedModel,
    request({
      initialState: { populationDensity: q(-1, "log10(CFU/mL)") },
      observation: { detectionLimit: q(0, "log10(CFU/mL)") },
    }),
  );
  assert.equal(zeroLimit.trajectory[0].detectionLimitLog10, 0);
  assert.equal(zeroLimit.trajectory[0].belowDetectionLimit, true);

  const limitCases = [
    [q(1, "CFU/mL"), 0],
    [q(1e-300, "CFU/mL"), -300],
    [q(1e300, "CFU/mL"), 300],
    [q(-2, "log10(CFU/mL)"), -2],
  ];
  for (const [detectionLimit, expectedLog10] of limitCases) {
    const result = simulatePiecewise(
      resolvedModel,
      request({ observation: { detectionLimit } }),
    );
    assert.equal(result.trajectory[0].detectionLimitLog10, expectedLog10);
  }
  for (const value of [0, -1]) {
    assertValidationError(
      () =>
        simulatePiecewise(
          resolvedModel,
          request({ observation: { detectionLimit: q(value, "CFU/mL") } }),
        ),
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
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ observation: { detectionLimit: q(1, "mg/L") } }),
      ),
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
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ observation: { detectionLimit: q(NaN, "CFU/mL") } }),
      ),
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
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ observation: { detectionLimit: q(1, 5) } }),
      ),
    {
      code: "INVALID_UNIT",
      path: "observation.detectionLimit.unit",
      expected: "unit string",
      actual: 5,
      message: "observation.detectionLimit.unit must be a unit string.",
    },
  );
  for (const detectionLimit of [[], "10", true]) {
    assertValidationError(
      () =>
        simulatePiecewise(
          resolvedModel,
          request({ observation: { detectionLimit } }),
        ),
      {
        code: "INVALID_OBJECT",
        path: "observation.detectionLimit",
        expected: "plain object",
        actual: detectionLimit,
        message: "observation.detectionLimit must be a plain object.",
      },
    );
  }
  for (const observation of [[], "x", 0]) {
    assertValidationError(
      () => simulatePiecewise(resolvedModel, request({ observation })),
      {
        code: "INVALID_OBJECT",
        path: "observation",
        expected: "plain object",
        actual: observation,
        message: "observation must be a plain object.",
      },
    );
  }
});

test("simulate: validates request/protocol/sampleTimes/initialState containers", () => {
  for (const resolved of [null, [], "x"]) {
    assertValidationError(() => simulatePiecewise(resolved, request()), {
      code: "INVALID_OBJECT",
      path: "resolvedModel",
      expected: "plain object",
      actual: resolved,
      message: "resolvedModel must be a plain object.",
    });
  }
  for (const req of [null, [], "x"]) {
    assertValidationError(() => simulatePiecewise(resolvedModel, req), {
      code: "INVALID_OBJECT",
      path: "request",
      expected: "plain object",
      actual: req,
      message: "request must be a plain object.",
    });
  }
  assertValidationError(() => simulatePiecewise(null, null), {
    code: "INVALID_OBJECT",
    path: "resolvedModel",
    expected: "plain object",
    actual: null,
    message: "resolvedModel must be a plain object.",
  });
  assertValidationError(
    () => simulatePiecewise(resolvedModel, request({ protocol: undefined })),
    {
      code: "INVALID_OBJECT",
      path: "protocol",
      expected: "plain object",
      actual: undefined,
      message: "protocol must be a plain object.",
    },
  );
  assertValidationError(
    () => simulatePiecewise(resolvedModel, request({ sampleTimes: undefined })),
    {
      code: "INVALID_ARRAY",
      path: "sampleTimes",
      expected: "array with at least 1 item(s)",
      actual: undefined,
      message: "sampleTimes must be an array with at least 1 item(s).",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([]) }),
      ),
    {
      code: "INVALID_ARRAY",
      path: "protocol.segments",
      expected: "array with at least 1 item(s)",
      actual: [],
      message: "protocol.segments must be an array with at least 1 item(s).",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([seg(0, 0)]) }),
      ),
    {
      code: "INVALID_SEGMENT_DURATION",
      path: "protocol.segments.0",
      expected: "end > start",
      actual: { startHours: 0, endHours: 0 },
      message: "protocol.segments.0 must have positive duration.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([seg(1, 2)]) }),
      ),
    {
      code: "PROTOCOL_MUST_START_AT_ZERO",
      path: "protocol.segments.0.start",
      expected: 0,
      actual: 1,
      message: "The first protocol segment must start at time zero.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([seg(0, 1), seg(1 + 2e-12, 2)]) }),
      ),
    {
      code: "PROTOCOL_GAP",
      path: "protocol.segments.1.start",
      expected: 1,
      actual: 1.000000000002,
      message: "Protocol segments must be contiguous and non-overlapping.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ protocol: protocol([seg(0, 1), seg(1 - 2e-12, 2)]) }),
      ),
    {
      code: "PROTOCOL_OVERLAP",
      path: "protocol.segments.1.start",
      expected: 1,
      actual: 0.999999999998,
      message: "Protocol segments must be contiguous and non-overlapping.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          sampleTimes: [q(0, "h"), q(1, "h"), q(1, "h")],
        }),
      ),
    {
      code: "SAMPLE_TIMES_NOT_STRICTLY_INCREASING",
      path: "sampleTimes.2",
      expected: "> 1",
      actual: 1,
      message: "Sample times must be unique and strictly increasing.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          protocol: protocol([seg(0, 2, 0)]),
          sampleTimes: [q(0, "h"), q(2, "h"), q(1, "h")],
        }),
      ),
    {
      code: "SAMPLE_TIMES_NOT_STRICTLY_INCREASING",
      path: "sampleTimes.2",
      expected: "> 2",
      actual: 1,
      message: "Sample times must be unique and strictly increasing.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ sampleTimes: [q(-1, "h")] }),
      ),
    {
      code: "INVALID_NUMBER",
      path: "sampleTimes.0",
      expected: "finite number >= 0 and <= 1",
      actual: -1,
      message: "sampleTimes.0 must be a finite number >= 0 and <= 1.",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ sampleTimes: [q(0, "h"), q(1 + 1e-12, "h")] }),
      ),
    {
      code: "INVALID_NUMBER",
      path: "sampleTimes.1",
      expected: "finite number >= 0 and <= 1",
      actual: 1.000000000001,
      message: "sampleTimes.1 must be a finite number >= 0 and <= 1.",
    },
  );
  assertValidationError(
    () => simulatePiecewise(resolvedModel, request({ sampleTimes: [] })),
    {
      code: "INVALID_ARRAY",
      path: "sampleTimes",
      expected: "array with at least 1 item(s)",
      actual: [],
      message: "sampleTimes must be an array with at least 1 item(s).",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({ sampleTimes: [], observation: [] }),
      ),
    {
      code: "INVALID_ARRAY",
      path: "sampleTimes",
      expected: "array with at least 1 item(s)",
      actual: [],
      message: "sampleTimes must be an array with at least 1 item(s).",
    },
  );
  assertValidationError(
    () =>
      simulatePiecewise(
        resolvedModel,
        request({
          observation: [],
          initialState: { populationDensity: q(1e10, "CFU/mL") },
        }),
      ),
    {
      code: "INVALID_OBJECT",
      path: "observation",
      expected: "plain object",
      actual: [],
      message: "observation must be a plain object.",
    },
  );
});

test("simulate: diagnostics warnings are a copy", () => {
  const result = simulatePiecewise(resolvedModel, request());
  assert.deepEqual(result.diagnostics, {
    integration: "piecewise analytic",
    latentStateIsCensoredByDetectionLimit: false,
    warnings: resolvedModel.warnings,
  });
  assert.notEqual(result.diagnostics.warnings, resolvedModel.warnings);
  const originalCount = resolvedModel.warnings.length;
  result.diagnostics.warnings.push({ code: "MUTATED" });
  assert.equal(resolvedModel.warnings.length, originalCount);

  const noWarnings = simulatePiecewise(
    { ...resolvedModel, warnings: [] },
    request(),
  );
  assert.deepEqual(noWarnings.diagnostics.warnings, []);
});

test("simulate: request and protocol inputs are not mutated", () => {
  const req = request({
    protocol: protocol([seg(0, 1, 0), seg(1, 2, 0.068)]),
    sampleTimes: [q(0, "h"), q(1, "h"), q(2, "h")],
    observation: { detectionLimit: q(10, "CFU/mL") },
  });
  const snapshot = JSON.parse(JSON.stringify(req));
  const result = simulatePiecewise(resolvedModel, req);
  assert.deepEqual(req, snapshot);
  assert.ok(Object.isFrozen(result.protocol));
  assert.ok(Object.isFrozen(result.protocol.segments[0]));
});

test("simulate: object key insertion order does not affect normalization or trajectory", () => {
  const forward = request({
    protocol: protocol([seg(0, 1, 0), seg(1, 2, 0.068)]),
    sampleTimes: [q(0, "h"), q(1, "h"), q(2, "h")],
    observation: { detectionLimit: q(10, "CFU/mL") },
  });
  const reversed = {
    observation: { detectionLimit: q(10, "CFU/mL") },
    sampleTimes: [q(0, "h"), q(1, "h"), q(2, "h")],
    protocol: {
      segments: [
        { concentration: q(0, "mg/L"), end: q(1, "h"), start: q(0, "h") },
        { concentration: q(0.068, "mg/L"), end: q(2, "h"), start: q(1, "h") },
      ],
      drugId: "ciprofloxacin",
      kind: "piecewise_constant",
    },
    initialState: { populationDensity: q(1e6, "CFU/mL") },
  };
  assert.deepEqual(
    normalizePiecewiseProtocol(reversed.protocol),
    normalizePiecewiseProtocol(forward.protocol),
  );
  const forwardResult = simulatePiecewise(resolvedModel, forward);
  const reversedResult = simulatePiecewise(resolvedModel, reversed);
  assert.deepEqual(reversedResult, forwardResult);
  assert.deepEqual(Object.keys(reversedResult.protocol), [
    "kind",
    "drugId",
    "boundaryConvention",
    "segments",
    "endHours",
  ]);
  assert.deepEqual(Object.keys(reversedResult.protocol.segments[0]), [
    "startHours",
    "endHours",
    "concentrationMgPerL",
  ]);
  assert.deepEqual(Object.keys(reversedResult.trajectory[0]), [
    "timeHours",
    "drugId",
    "concentrationMgPerL",
    "netGrowthLog10PerHour",
    "latentLog10PopulationDensity",
    "belowDetectionLimit",
    "detectionLimitLog10",
  ]);
  const roundTripped = simulatePiecewise(
    resolvedModel,
    JSON.parse(JSON.stringify(forward)),
  );
  assert.deepEqual(roundTripped, forwardResult);
});
