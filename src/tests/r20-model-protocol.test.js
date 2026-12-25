// R20 model contract tests: piecewise protocol normalization, sample-time
// normalization and right-continuous segment lookup.
import test from "node:test";
import assert from "node:assert/strict";
import { ScientificValidationError } from "../model/errors.js";
import {
  normalizePiecewiseProtocol,
  normalizeSampleTimes,
  segmentAtTime,
} from "../model/protocol.js";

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

test("protocol: normalizePiecewiseProtocol normalizes units, contiguity, and freezes output", () => {
  const input = {
    kind: "piecewise_constant",
    drugId: "ciprofloxacin",
    extra: "dropped",
    segments: [
      { ...seg(0, 60, 0, "min", "min"), extra: 1 },
      seg(60, 120, 0.068, "min", "min", "ug/mL"),
      seg(120, 180, 0, "min", "min"),
    ],
  };
  const snapshot = JSON.parse(JSON.stringify(input));
  const result = normalizePiecewiseProtocol(input);

  assert.deepEqual(result, {
    kind: "piecewise_constant",
    drugId: "ciprofloxacin",
    boundaryConvention: "segments_are_[start,end);_final_endpoint_included",
    segments: [
      { startHours: 0, endHours: 1, concentrationMgPerL: 0 },
      { startHours: 1, endHours: 2, concentrationMgPerL: 0.068 },
      { startHours: 2, endHours: 3, concentrationMgPerL: 0 },
    ],
    endHours: 3,
  });
  assert.deepEqual(Object.keys(result), [
    "kind",
    "drugId",
    "boundaryConvention",
    "segments",
    "endHours",
  ]);
  assert.deepEqual(Object.keys(result.segments[0]), [
    "startHours",
    "endHours",
    "concentrationMgPerL",
  ]);
  assert.ok(Object.isFrozen(result));
  assert.ok(Object.isFrozen(result.segments));
  assert.ok(Object.isFrozen(result.segments[0]));
  assert.throws(() => {
    result.segments[0].startHours = 5;
  }, TypeError);
  assert.deepEqual(input, snapshot);
});

test("protocol: normalizePiecewiseProtocol rejects unsupported kind", () => {
  for (const kind of [undefined, null, 1, "piecewise", "PIECEWISE_CONSTANT", {}]) {
    assertValidationError(
      () =>
        normalizePiecewiseProtocol({
          kind,
          drugId: "ciprofloxacin",
          segments: [seg(0, 1)],
        }),
      {
        code: "UNSUPPORTED_PROTOCOL",
        path: "protocol.kind",
        expected: "piecewise_constant",
        actual: kind,
        message: "Only piecewise-constant protocols are supported.",
      },
    );
  }
  for (const value of [null, [], "x", new (class X {})()]) {
    assertValidationError(() => normalizePiecewiseProtocol(value), {
      code: "INVALID_OBJECT",
      path: "protocol",
      expected: "plain object",
      actual: value,
      message: "protocol must be a plain object.",
    });
  }
});

test("protocol: normalizePiecewiseProtocol validates drugId and segments container", () => {
  for (const drugId of [undefined, "", "   ", 5, null, []]) {
    assertValidationError(
      () => normalizePiecewiseProtocol({ kind: "piecewise_constant", drugId, segments: [seg(0, 1)] }),
      {
        code: "INVALID_STRING",
        path: "protocol.drugId",
        expected: "non-empty string",
        actual: drugId,
        message: "protocol.drugId must be a non-empty string.",
      },
    );
  }
  const spaced = normalizePiecewiseProtocol(
    protocol([seg(0, 1)], " ciprofloxacin "),
  );
  assert.equal(spaced.drugId, " ciprofloxacin ");

  for (const segments of [undefined, null, {}, "x", []]) {
    assertValidationError(
      () => normalizePiecewiseProtocol({ kind: "piecewise_constant", drugId: "ciprofloxacin", segments }),
      {
        code: "INVALID_ARRAY",
        path: "protocol.segments",
        expected: "array with at least 1 item(s)",
        actual: segments,
        message: "protocol.segments must be an array with at least 1 item(s).",
      },
    );
  }
  for (const segment of [null, [], "x"]) {
    assertValidationError(
      () => normalizePiecewiseProtocol(protocol([segment])),
      {
        code: "INVALID_OBJECT",
        path: "protocol.segments.0",
        expected: "plain object",
        actual: segment,
        message: "protocol.segments.0 must be a plain object.",
      },
    );
  }
});

test("protocol: normalizePiecewiseProtocol validates segment quantities and paths", () => {
  const full = () => seg(0, 1, 0.1);
  for (const field of ["start", "end", "concentration"]) {
    const segment = full();
    delete segment[field];
    assertValidationError(() => normalizePiecewiseProtocol(protocol([segment])), {
      code: "INVALID_OBJECT",
      path: `protocol.segments.0.${field}`,
      expected: "plain object",
      actual: undefined,
      message: `protocol.segments.0.${field} must be a plain object.`,
    });
  }
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([{ ...full(), start: q(0, "s") }])),
    {
      code: "UNIT_MISMATCH",
      path: "protocol.segments.0.start.unit",
      expected: ["min", "h"],
      actual: "s",
      message: "protocol.segments.0.start.unit is not compatible with h.",
    },
  );
  for (const value of [NaN, Infinity, "0"]) {
    assertValidationError(
      () => normalizePiecewiseProtocol(protocol([{ ...full(), start: q(value, "h") }])),
      {
        code: "INVALID_NUMBER",
        path: "protocol.segments.0.start.value",
        expected: "finite number >= -Infinity and <= Infinity",
        actual: value,
        message:
          "protocol.segments.0.start.value must be a finite number >= -Infinity and <= Infinity.",
      },
    );
  }
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([{ ...full(), concentration: q(-0.1, "mg/L") }])),
    {
      code: "NEGATIVE_CONCENTRATION",
      path: "protocol.segments.0.concentration.value",
      expected: ">= 0",
      actual: -0.1,
      message: "protocol.segments.0.concentration.value cannot be negative.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([{ ...full(), concentration: q(0.1, "s") }])),
    {
      code: "UNIT_MISMATCH",
      path: "protocol.segments.0.concentration.unit",
      expected: ["mg/L", "ug/mL", "µg/mL", "μg/mL"],
      actual: "s",
      message:
        "protocol.segments.0.concentration.unit is not compatible with mg/L.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([{ ...full(), concentration: q(0.1, 5) }])),
    {
      code: "INVALID_UNIT",
      path: "protocol.segments.0.concentration.unit",
      expected: "unit string",
      actual: 5,
      message: "protocol.segments.0.concentration.unit must be a unit string.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 1), seg(1, 2, -1)])),
    {
      code: "NEGATIVE_CONCENTRATION",
      path: "protocol.segments.1.concentration.value",
      expected: ">= 0",
      actual: -1,
      message: "protocol.segments.1.concentration.value cannot be negative.",
    },
  );
});

test("protocol: normalizePiecewiseProtocol rejects zero/negative duration with exact actual", () => {
  const cases = [
    { segments: [seg(0, 0)], path: "protocol.segments.0", actual: { startHours: 0, endHours: 0 } },
    { segments: [seg(1, 1)], path: "protocol.segments.0", actual: { startHours: 1, endHours: 1 } },
    {
      segments: [seg(60, 1, 0, "min", "h")],
      path: "protocol.segments.0",
      actual: { startHours: 1, endHours: 1 },
    },
    { segments: [seg(2, 1)], path: "protocol.segments.0", actual: { startHours: 2, endHours: 1 } },
    {
      segments: [seg(0, 1), seg(1, 1)],
      path: "protocol.segments.1",
      actual: { startHours: 1, endHours: 1 },
    },
  ];
  for (const { segments, path, actual } of cases) {
    assertValidationError(() => normalizePiecewiseProtocol(protocol(segments)), {
      code: "INVALID_SEGMENT_DURATION",
      path,
      expected: "end > start",
      actual,
      message: `${path} must have positive duration.`,
    });
  }
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 0, 1)], "none")),
    {
      code: "INVALID_SEGMENT_DURATION",
      path: "protocol.segments.0",
      expected: "end > start",
      actual: { startHours: 0, endHours: 0 },
      message: "protocol.segments.0 must have positive duration.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 0, -1)], "none")),
    {
      code: "NEGATIVE_CONCENTRATION",
      path: "protocol.segments.0.concentration.value",
      expected: ">= 0",
      actual: -1,
      message: "protocol.segments.0.concentration.value cannot be negative.",
    },
  );
  const tiny = normalizePiecewiseProtocol(protocol([seg(0, 5e-324)]));
  assert.equal(tiny.segments[0].endHours, 5e-324);
  assert.equal(tiny.endHours, 5e-324);
});

test("protocol: normalizePiecewiseProtocol enforces zero start and contiguity within tolerance", () => {
  for (const start of [1, -1]) {
    assertValidationError(
      () => normalizePiecewiseProtocol(protocol([seg(start, 2)])),
      {
        code: "PROTOCOL_MUST_START_AT_ZERO",
        path: "protocol.segments.0.start",
        expected: 0,
        actual: start,
        message: "The first protocol segment must start at time zero.",
      },
    );
  }
  const nearZero = normalizePiecewiseProtocol(protocol([seg(1e-12, 1)]));
  assert.ok(Math.abs(nearZero.segments[0].startHours) <= 1e-12);
  assert.equal(nearZero.endHours, 1);

  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(1e-12 + Number.EPSILON, 1)])),
    {
      code: "PROTOCOL_MUST_START_AT_ZERO",
      path: "protocol.segments.0.start",
      expected: 0,
      actual: 1.000222044604925e-12,
      message: "The first protocol segment must start at time zero.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(1, 2), seg(3, 4)])),
    {
      code: "PROTOCOL_MUST_START_AT_ZERO",
      path: "protocol.segments.0.start",
      expected: 0,
      actual: 1,
      message: "The first protocol segment must start at time zero.",
    },
  );

  const gapSnap = normalizePiecewiseProtocol(
    protocol([seg(0, 1), seg(1 + 5e-13, 2)]),
  );
  assert.equal(gapSnap.segments[1].startHours, 1);
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 1), seg(1 + 2e-12, 2)])),
    {
      code: "PROTOCOL_GAP",
      path: "protocol.segments.1.start",
      expected: 1,
      actual: 1.000000000002,
      message: "Protocol segments must be contiguous and non-overlapping.",
    },
  );

  const overlapSnap = normalizePiecewiseProtocol(
    protocol([seg(0, 1), seg(1 - 5e-13, 2)]),
  );
  assert.equal(overlapSnap.segments[1].startHours, 1);
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 1), seg(1 - 2e-12, 2)])),
    {
      code: "PROTOCOL_OVERLAP",
      path: "protocol.segments.1.start",
      expected: 1,
      actual: 0.999999999998,
      message: "Protocol segments must be contiguous and non-overlapping.",
    },
  );

  const three = normalizePiecewiseProtocol(
    protocol([seg(0, 1), seg(1, 2), seg(2, 3)]),
  );
  assert.deepEqual(
    three.segments.map((segment) => segment.startHours),
    [0, 1, 2],
  );
  assert.equal(three.endHours, 3);
});

test("protocol: normalizePiecewiseProtocol control drug requires exact zero concentration", () => {
  const zero = normalizePiecewiseProtocol(protocol([seg(0, 1, 0)], "none"));
  assert.equal(zero.segments[0].concentrationMgPerL, 0);
  const zeroUg = normalizePiecewiseProtocol(
    protocol([seg(0, 1, 0, "h", "h", "ug/mL")], "none"),
  );
  assert.equal(zeroUg.segments[0].concentrationMgPerL, 0);
  const negZero = normalizePiecewiseProtocol(protocol([seg(0, 1, -0)], "none"));
  assert.ok(Object.is(negZero.segments[0].concentrationMgPerL, -0));

  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 1, 1e-300)], "none")),
    {
      code: "CONTROL_WITH_NONZERO_CONCENTRATION",
      path: "protocol.segments.0.concentration",
      expected: 0,
      actual: 1e-300,
      message: "The no-antibiotic protocol must have zero concentration.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 1, 1, "h", "h", "ug/mL")], "none")),
    {
      code: "CONTROL_WITH_NONZERO_CONCENTRATION",
      path: "protocol.segments.0.concentration",
      expected: 0,
      actual: 1,
      message: "The no-antibiotic protocol must have zero concentration.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 1, -1)], "none")),
    {
      code: "NEGATIVE_CONCENTRATION",
      path: "protocol.segments.0.concentration.value",
      expected: ">= 0",
      actual: -1,
      message: "protocol.segments.0.concentration.value cannot be negative.",
    },
  );
  assertValidationError(
    () => normalizePiecewiseProtocol(protocol([seg(0, 1, 0), seg(1, 2, 0.5)], "none")),
    {
      code: "CONTROL_WITH_NONZERO_CONCENTRATION",
      path: "protocol.segments.1.concentration",
      expected: 0,
      actual: 0.5,
      message: "The no-antibiotic protocol must have zero concentration.",
    },
  );
});

test("protocol: normalizeSampleTimes validates array, range, and strict increase", () => {
  assert.deepEqual(normalizeSampleTimes([q(0, "h"), q(1, "h")], 1), [0, 1]);
  assert.deepEqual(normalizeSampleTimes([q(0.5, "h")], 1), [0, 0.5, 1]);
  assert.deepEqual(normalizeSampleTimes([q(1, "h")], 1), [0, 1]);
  assert.deepEqual(normalizeSampleTimes([q(0, "h")], 1), [0, 1]);
  assert.deepEqual(normalizeSampleTimes([q(0, "h"), q(1 - 1e-12, "h")], 1), [0, 1]);
  assert.deepEqual(
    normalizeSampleTimes([q(0, "h"), q(1 - 2e-12, "h")], 1),
    [0, 0.999999999998, 1],
  );
  assert.deepEqual(
    normalizeSampleTimes(
      [q(0, "h"), q(1, "h"), q(1 + Number.EPSILON, "h")],
      2,
    ),
    [0, 1, 1.0000000000000002, 2],
  );
  assert.deepEqual(
    normalizeSampleTimes([q(0, "min"), q(60, "min"), q(2, "h")], 2),
    [0, 1, 2],
  );
  const negZero = normalizeSampleTimes([q(-0, "h")], 1);
  assert.ok(Object.is(negZero[0], -0));
  assert.equal(negZero[1], 1);
  assert.deepEqual(normalizeSampleTimes([q(0, "h")], 0), [0]);

  const input = [q(0, "h"), q(0.5, "h")];
  const snapshot = JSON.parse(JSON.stringify(input));
  normalizeSampleTimes(input, 1);
  assert.deepEqual(input, snapshot);

  for (const value of [null, undefined, {}, "x", []]) {
    assertValidationError(() => normalizeSampleTimes(value, 1), {
      code: "INVALID_ARRAY",
      path: "sampleTimes",
      expected: "array with at least 1 item(s)",
      actual: value,
      message: "sampleTimes must be an array with at least 1 item(s).",
    });
  }
  for (const element of [null, 1]) {
    assertValidationError(() => normalizeSampleTimes([element], 1), {
      code: "INVALID_OBJECT",
      path: "sampleTimes.0",
      expected: "plain object",
      actual: element,
      message: "sampleTimes.0 must be a plain object.",
    });
  }
  assertValidationError(() => normalizeSampleTimes([q(0, "mg/L")], 1), {
    code: "UNIT_MISMATCH",
    path: "sampleTimes.0.unit",
    expected: ["min", "h"],
    actual: "mg/L",
    message: "sampleTimes.0.unit is not compatible with h.",
  });
  assertValidationError(() => normalizeSampleTimes([q(0, 5)], 1), {
    code: "INVALID_UNIT",
    path: "sampleTimes.0.unit",
    expected: "unit string",
    actual: 5,
    message: "sampleTimes.0.unit must be a unit string.",
  });
  for (const value of [NaN, Infinity, "1"]) {
    assertValidationError(() => normalizeSampleTimes([q(value, "h")], 1), {
      code: "INVALID_NUMBER",
      path: "sampleTimes.0.value",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: value,
      message:
        "sampleTimes.0.value must be a finite number >= -Infinity and <= Infinity.",
    });
  }
  assertValidationError(() => normalizeSampleTimes([q(-1, "h")], 1), {
    code: "INVALID_NUMBER",
    path: "sampleTimes.0",
    expected: "finite number >= 0 and <= 1",
    actual: -1,
    message: "sampleTimes.0 must be a finite number >= 0 and <= 1.",
  });
  assertValidationError(
    () => normalizeSampleTimes([q(0, "h"), q(1 + 1e-12, "h")], 1),
    {
      code: "INVALID_NUMBER",
      path: "sampleTimes.1",
      expected: "finite number >= 0 and <= 1",
      actual: 1.000000000001,
      message: "sampleTimes.1 must be a finite number >= 0 and <= 1.",
    },
  );
  assertValidationError(
    () => normalizeSampleTimes([q(0, "h"), q(1, "h"), q(1, "h")], 1),
    {
      code: "SAMPLE_TIMES_NOT_STRICTLY_INCREASING",
      path: "sampleTimes.2",
      expected: "> 1",
      actual: 1,
      message: "Sample times must be unique and strictly increasing.",
    },
  );
  assertValidationError(
    () => normalizeSampleTimes([q(0, "h"), q(2, "h"), q(1, "h")], 2),
    {
      code: "SAMPLE_TIMES_NOT_STRICTLY_INCREASING",
      path: "sampleTimes.2",
      expected: "> 2",
      actual: 1,
      message: "Sample times must be unique and strictly increasing.",
    },
  );
  assertValidationError(
    () => normalizeSampleTimes([q(2, "h"), q(1, "h")], 1),
    {
      code: "INVALID_NUMBER",
      path: "sampleTimes.0",
      expected: "finite number >= 0 and <= 1",
      actual: 2,
      message: "sampleTimes.0 must be a finite number >= 0 and <= 1.",
    },
  );
  assertValidationError(() => normalizeSampleTimes([q(0, "h")], -1), {
    code: "INVALID_NUMBER",
    path: "sampleTimes.0",
    expected: "finite number >= 0 and <= -1",
    actual: 0,
    message: "sampleTimes.0 must be a finite number >= 0 and <= -1.",
  });
});

test("protocol: segmentAtTime is right-continuous with 1e-12 tolerance", () => {
  const normalized = normalizePiecewiseProtocol(
    protocol([seg(0, 1, 0), seg(1, 2, 0.068), seg(2, 3, 0)]),
  );
  const cases = [
    [0, 0],
    [0.999999999999, 1],
    [1 - 5e-13, 1],
    [1 - 2e-12, 0],
    [1, 1],
    [2, 2],
    [3, 2],
    [5, 2],
    [-1, 0],
  ];
  for (const [time, expectedIndex] of cases) {
    const located = segmentAtTime(normalized, time);
    assert.equal(located.segmentIndex, expectedIndex);
    assert.equal(located.segment, normalized.segments[expectedIndex]);
  }
  const fromLater = segmentAtTime(normalized, 0, 2);
  assert.equal(fromLater.segmentIndex, 2);
  assert.equal(fromLater.segment, normalized.segments[2]);
});
