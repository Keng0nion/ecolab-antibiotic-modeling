// R20 model contract tests: ScientificValidationError shape/toJSON and the
// validate.js guards (plain objects, arrays, finite numbers, strings, enums,
// deepFreeze, cloneJson, getAtPath).
import test from "node:test";
import assert from "node:assert/strict";
import {
  ScientificValidationError,
  validationError,
} from "../model/errors.js";
import {
  assertArray,
  assertEnum,
  assertFiniteNumber,
  assertNonEmptyString,
  assertPlainObject,
  cloneJson,
  deepFreeze,
  getAtPath,
} from "../model/validate.js";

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

test("errors: constructor defaults and toJSON shape", () => {
  const error = new ScientificValidationError("E_CODE", "boom");
  assert.ok(error instanceof Error);
  assert.ok(error instanceof ScientificValidationError);
  assert.equal(error.name, "ScientificValidationError");
  assert.equal(error.code, "E_CODE");
  assert.equal(error.message, "boom");
  assert.equal(error.path, null);
  assert.equal(error.expected, undefined);
  assert.equal(error.actual, undefined);
  assert.equal(typeof error.stack, "string");
  assert.deepStrictEqual(error.toJSON(), {
    name: "ScientificValidationError",
    code: "E_CODE",
    message: "boom",
    path: null,
    expected: undefined,
    actual: undefined,
  });
  assert.deepEqual(Object.keys(error.toJSON()), [
    "name",
    "code",
    "message",
    "path",
    "expected",
    "actual",
  ]);
  assert.equal(
    JSON.stringify(error),
    '{"name":"ScientificValidationError","code":"E_CODE","message":"boom","path":null}',
  );
});

test("errors: details path nullish and falsy values", () => {
  const cases = [
    [{ path: null, expected: 1, actual: 2 }, null],
    [{ path: undefined, expected: 1, actual: 2 }, null],
    [{ path: 0, expected: 1, actual: 2 }, 0],
    [{ path: "", expected: 1, actual: 2 }, ""],
    [{ path: false, expected: 1, actual: 2 }, false],
  ];
  for (const [details, expectedPath] of cases) {
    const error = new ScientificValidationError("C", "m", details);
    assert.ok(Object.is(error.path, expectedPath));
    assert.equal(error.expected, 1);
    assert.equal(error.actual, 2);
    assert.ok(Object.is(error.toJSON().path, expectedPath));
    assert.equal(error.toJSON().expected, 1);
    assert.equal(error.toJSON().actual, 2);
  }
});

test("errors: validationError factory populates fields and handles empty/undefined path", () => {
  const emptyPath = validationError("CODE", "", "exp", 0, "msg");
  assert.ok(emptyPath instanceof ScientificValidationError);
  assert.equal(emptyPath.code, "CODE");
  assert.equal(emptyPath.path, "");
  assert.equal(emptyPath.expected, "exp");
  assert.equal(emptyPath.actual, 0);
  assert.equal(emptyPath.message, "msg");

  const undefinedPath = validationError("CODE", undefined, "exp", null, "msg");
  assert.ok(undefinedPath instanceof ScientificValidationError);
  assert.equal(undefinedPath.path, null);
  assert.equal(undefinedPath.expected, "exp");
  assert.equal(undefinedPath.actual, null);
  assert.equal(undefinedPath.message, "msg");
});

test("errors: toJSON returns a fresh top-level object", () => {
  const expected = { a: 1 };
  const actual = [2];
  const error = validationError("C", "p", expected, actual, "m");
  const json = error.toJSON();
  assert.notEqual(json, error);
  assert.equal(json.name, error.name);
  assert.equal(json.code, error.code);
  assert.equal(json.message, error.message);
  assert.equal(json.path, error.path);
  assert.equal(json.expected, error.expected);
  assert.equal(json.actual, error.actual);
  assert.equal(json.expected, expected);
  assert.equal(json.actual, actual);
});

test("validate: assertPlainObject accepts plain objects and returns identity", () => {
  const values = [
    {},
    { a: 1 },
    Object.create(Object.prototype),
    JSON.parse('{"__proto__":null}'),
  ];
  for (const value of values) {
    assert.equal(assertPlainObject(value, "p"), value);
  }
});

test("validate: assertPlainObject rejects null, primitives, arrays and non-plain objects", () => {
  const values = [
    null,
    undefined,
    0,
    "x",
    true,
    1n,
    Symbol("s"),
    [],
    [1],
    Object.create(null),
    Object.create({}),
    new Date(0),
    new Map(),
    new Set(),
    /x/,
    new Error("x"),
    new (class X {})(),
    new Number(1),
    () => {},
  ];
  for (const value of values) {
    assert.throws(
      () => assertPlainObject(value, "p"),
      (error) => {
        assert.ok(error instanceof ScientificValidationError);
        assert.equal(error.code, "INVALID_OBJECT");
        assert.equal(error.path, "p");
        assert.equal(error.expected, "plain object");
        assert.equal(error.message, "p must be a plain object.");
        assert.ok(Object.is(error.actual, value));
        return true;
      },
    );
  }
});

test("validate: assertArray enforces array type and minLength", () => {
  const empty = [];
  assert.equal(assertArray(empty, "p"), empty);
  const two = [1, 2];
  assert.equal(assertArray(two, "p", { minLength: 2 }), two);
  const sparse = new Array(2);
  assert.equal(assertArray(sparse, "p"), sparse);
  assert.equal(assertArray(empty, "p", { minLength: 0 }), empty);

  const invalid = [
    [null, 0],
    [undefined, 0],
    ["abc", 0],
    [{ length: 1, 0: "x" }, 0],
    [new Set([1]), 0],
    [1, 0],
    [[], 1],
    [[1], 2],
  ];
  for (const [value, minLength] of invalid) {
    assert.throws(
      () => assertArray(value, "p", { minLength }),
      (error) => {
        assert.ok(error instanceof ScientificValidationError);
        assert.equal(error.code, "INVALID_ARRAY");
        assert.equal(error.path, "p");
        assert.equal(error.expected, `array with at least ${minLength} item(s)`);
        assert.equal(
          error.message,
          `p must be an array with at least ${minLength} item(s).`,
        );
        assert.ok(Object.is(error.actual, value));
        return true;
      },
    );
  }
});

test("validate: assertFiniteNumber accepts boundaries and rejects non-finite/non-number", () => {
  for (const value of [
    0,
    -0,
    Number.MAX_VALUE,
    -Number.MAX_VALUE,
    Number.MIN_VALUE,
    -Number.MIN_VALUE,
  ]) {
    assert.ok(Object.is(assertFiniteNumber(value, "p"), value));
  }
  assert.equal(assertFiniteNumber(0, "p", { minimum: 0 }), 0);
  assert.ok(Object.is(assertFiniteNumber(-0, "p", { minimum: 0 }), -0));
  assert.equal(
    assertFiniteNumber(Number.MIN_VALUE, "p", {
      minimum: 0,
      exclusiveMinimum: true,
    }),
    Number.MIN_VALUE,
  );
  assert.equal(assertFiniteNumber(0, "p", { maximum: 0 }), 0);
  assert.ok(Object.is(assertFiniteNumber(-0, "p", { maximum: 0 }), -0));
  assert.equal(assertFiniteNumber(0, "p", { minimum: 0, maximum: 0 }), 0);
  assert.equal(assertFiniteNumber(-1, "p", { minimum: -1, maximum: 1 }), -1);
  assert.equal(assertFiniteNumber(1, "p", { minimum: -1, maximum: 1 }), 1);

  const defaultExpected = "finite number >= -Infinity and <= Infinity";
  const invalid = [
    [undefined, {}, defaultExpected, "p"],
    [null, {}, defaultExpected, "p"],
    [true, {}, defaultExpected, "p"],
    [false, {}, defaultExpected, "p"],
    ["1", {}, defaultExpected, "p"],
    ["", {}, defaultExpected, "p"],
    [[], {}, defaultExpected, "p"],
    [{}, {}, defaultExpected, "p"],
    [1n, {}, defaultExpected, "p"],
    [NaN, {}, defaultExpected, "p"],
    [Infinity, {}, defaultExpected, "p"],
    [-Infinity, {}, defaultExpected, "p"],
    [-1, { minimum: 0 }, "finite number >= 0 and <= Infinity", "p"],
    [0, { minimum: 0, exclusiveMinimum: true }, "finite number > 0 and <= Infinity", "p"],
    [-0, { minimum: 0, exclusiveMinimum: true }, "finite number > 0 and <= Infinity", "p"],
    [1, { maximum: 0 }, "finite number >= -Infinity and <= 0", "p"],
    [1e-300, { minimum: 0, maximum: 0 }, "finite number >= 0 and <= 0", "p"],
    [NaN, {}, defaultExpected, "x.y"],
  ];
  for (const [value, options, expected, path] of invalid) {
    assert.throws(
      () => assertFiniteNumber(value, path, options),
      (error) => {
        assert.ok(error instanceof ScientificValidationError);
        assert.equal(error.code, "INVALID_NUMBER");
        assert.equal(error.path, path);
        assert.equal(error.expected, expected);
        assert.equal(error.message, `${path} must be a ${expected}.`);
        assert.ok(Object.is(error.actual, value));
        return true;
      },
    );
  }
});

test("validate: assertNonEmptyString accepts non-blank strings and rejects blank/non-strings", () => {
  for (const value of ["x", "0", " ciprofloxacin ", "\u200B", "a b"]) {
    assert.equal(assertNonEmptyString(value, "p"), value);
  }
  const invalid = [
    "",
    " ",
    "\t\n",
    "\u00A0",
    "\u3000",
    null,
    undefined,
    0,
    false,
    [],
    {},
    new String("x"),
    Symbol("s"),
  ];
  for (const value of invalid) {
    assert.throws(
      () => assertNonEmptyString(value, "p"),
      (error) => {
        assert.ok(error instanceof ScientificValidationError);
        assert.equal(error.code, "INVALID_STRING");
        assert.equal(error.path, "p");
        assert.equal(error.expected, "non-empty string");
        assert.equal(error.message, "p must be a non-empty string.");
        assert.ok(Object.is(error.actual, value));
        return true;
      },
    );
  }
});

test("validate: assertEnum accepts allowed values and rejects others with exact message", () => {
  assert.equal(assertEnum("a", ["a", "b"], "p"), "a");
  assert.equal(assertEnum(1, [1, 2], "p"), 1);
  assert.ok(Number.isNaN(assertEnum(NaN, [NaN], "p")));
  assert.ok(Object.is(assertEnum(-0, [0], "p"), -0));

  const invalid = [
    ["c", ["a", "b"], "p must be one of: a, b."],
    ["a", [], "p must be one of: ."],
    ["1", [1, 2], "p must be one of: 1, 2."],
  ];
  for (const [value, allowed, message] of invalid) {
    assertValidationError(() => assertEnum(value, allowed, "p"), {
      code: "INVALID_ENUM",
      path: "p",
      expected: allowed,
      actual: value,
      message,
    });
  }
});

test("validate: deepFreeze freezes nested objects, arrays, handles cycles and primitives", () => {
  const nested = { a: { b: [1, { c: 2 }] } };
  assert.equal(deepFreeze(nested), nested);
  assert.ok(Object.isFrozen(nested));
  assert.ok(Object.isFrozen(nested.a));
  assert.ok(Object.isFrozen(nested.a.b));
  assert.ok(Object.isFrozen(nested.a.b[1]));
  assert.throws(() => {
    nested.a.b[1].c = 3;
  }, TypeError);

  const cyclic = {};
  cyclic.self = cyclic;
  assert.equal(deepFreeze(cyclic), cyclic);
  assert.ok(Object.isFrozen(cyclic));
  assert.equal(cyclic.self, cyclic);

  for (const primitive of [null, undefined, 0, "x", false]) {
    assert.equal(deepFreeze(primitive), primitive);
  }
  const frozen = Object.freeze({ a: 1 });
  assert.equal(deepFreeze(frozen), frozen);
  const fn = () => {};
  assert.equal(deepFreeze(fn), fn);
  assert.equal(Object.isFrozen(fn), false);
});

test("validate: cloneJson round-trips JSON values and documents JSON semantics", () => {
  const source = { a: [1, "x", null, true], b: { c: 2 } };
  const cloned = cloneJson(source);
  assert.deepEqual(cloned, source);
  assert.notEqual(cloned, source);
  assert.notEqual(cloned.a, source.a);
  cloned.a.push(3);
  assert.equal(source.a.length, 4);

  assert.equal(cloneJson(NaN), null);
  assert.equal(cloneJson(Infinity), null);
  assert.ok(Object.is(cloneJson(-0), 0));
  assert.deepEqual(cloneJson({ a: undefined, b: 1 }), { b: 1 });
  assert.equal(cloneJson(new Date(0)), "1970-01-01T00:00:00.000Z");
  assert.equal(cloneJson(null), null);
  assert.equal(cloneJson("x"), "x");

  assert.throws(() => cloneJson(undefined), SyntaxError);
  assert.throws(() => cloneJson(1n), TypeError);
  const cyclic = {};
  cyclic.self = cyclic;
  assert.throws(() => cloneJson(cyclic), TypeError);
});

test("validate: getAtPath reads nested paths and handles missing segments", () => {
  assert.equal(getAtPath({ a: { b: { c: 1 } } }, "a.b.c"), 1);
  assert.equal(getAtPath({ a: { b: 0 } }, "a.b"), 0);
  assert.equal(getAtPath({ a: { b: false } }, "a.b"), false);
  assert.equal(getAtPath({ a: { b: null } }, "a.b"), null);
  assert.equal(getAtPath({ a: {} }, "a.b.c"), undefined);
  assert.equal(getAtPath(null, "a.b"), undefined);
  assert.equal(getAtPath(undefined, "a"), undefined);
  assert.equal(getAtPath({ a: [10, 20] }, "a.1"), 20);
  assert.equal(getAtPath({ "": 5 }, ""), 5);
  assert.equal(getAtPath({ a: 1 }, "a."), undefined);
});
