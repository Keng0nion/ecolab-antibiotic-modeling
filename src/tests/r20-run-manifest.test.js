// R20 coverage tests for src/experiment/run-manifest.js (M1-M3, M5-M8, M10-M11 in B2 design; M4/M9 omitted as defect characterizations).
import test from "node:test";
import assert from "node:assert/strict";
import {
  canonicalizeJson,
  createRunManifest,
} from "../experiment/run-manifest.js";
import { ENGINE_VERSION } from "../model/version.js";

function assertValidationError(fn, expected) {
  assert.throws(fn, (error) => {
    assert.equal(error.name, "ScientificValidationError");
    assert.equal(error.code, expected.code);
    if ("path" in expected) assert.equal(error.path, expected.path);
    if ("expected" in expected) assert.deepEqual(error.expected, expected.expected);
    if ("actual" in expected) {
      if (Number.isNaN(expected.actual)) assert.ok(Number.isNaN(error.actual));
      else assert.deepEqual(error.actual, expected.actual);
    }
    return true;
  });
}

function minimalResolvedModel() {
  return {
    ref: {
      id: "m",
      version: "1",
      implementationId: "impl",
      parameterSetId: "p",
      parameterSetVersion: "1",
    },
    evidenceLevel: "E2",
    conditionMatch: "transferred_calibration",
    capabilityLevel: "L1",
    parameters: {
      psiMaxLog10PerHour: 0.5,
      carryingCapacityLog10CfuPerMl: 9,
      drugs: {
        ampicillin: {
          zMicMgPerL: 3.4,
          hillKappa: 0.75,
          psiMinLog10PerHour: -4,
          paperBrothDilutionMicMgPerL: 8,
        },
      },
    },
    sourceIds: ["s2", "s1"],
    warnings: [{ code: "W", severity: "warning" }],
  };
}

function baseManifestArgs() {
  return {
    runId: "run-1",
    createdAt: "2026-08-20T12:00:00.000Z",
    applicationVersion: "6.2.1",
    resolvedModel: minimalResolvedModel(),
    request: { protocol: { drugId: "none" }, nested: { b: 2, a: 1 } },
    result: {
      model: { id: "m" },
      trajectory: [{ timeHours: 0 }],
      diagnostics: { warnings: [] },
    },
  };
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const STRING_CHARS = [
  "a", "b", "Z", "0", "9", " ", "\"", ",", "\n", "\\", "=", "+", "-", "@", "é", "中", "\t",
];
const KEY_POOL = ["a", "b", "10", "2", "a\"b", "c\nd", "键", "x,y", "=k", "z"];

function randomString(rand) {
  const length = Math.floor(rand() * 10);
  let out = "";
  for (let i = 0; i < length; i++) {
    out += STRING_CHARS[Math.floor(rand() * STRING_CHARS.length)];
  }
  return out;
}

function randomJson(rand, depth = 0) {
  const maxKind = depth >= 3 ? 4 : 6;
  const kind = Math.floor(rand() * maxKind);
  switch (kind) {
    case 0:
      return null;
    case 1:
      return rand() < 0.5;
    case 2:
      return randomString(rand);
    case 3: {
      const n = Math.round((rand() * 2000 - 1000) * 100) / 100;
      return n === 0 ? 0 : n;
    }
    case 4: {
      const length = Math.floor(rand() * 4);
      const out = [];
      for (let i = 0; i < length; i++) out.push(randomJson(rand, depth + 1));
      return out;
    }
    default: {
      const count = Math.floor(rand() * 4);
      const out = {};
      for (let i = 0; i < count; i++) {
        out[KEY_POOL[Math.floor(rand() * KEY_POOL.length)]] = randomJson(rand, depth + 1);
      }
      return out;
    }
  }
}

function randomJsonObject(rand) {
  const count = Math.floor(rand() * 4);
  const out = {};
  for (let i = 0; i < count; i++) {
    out[KEY_POOL[Math.floor(rand() * KEY_POOL.length)]] = randomJson(rand, 1);
  }
  return out;
}

function shuffleKeys(value, rand) {
  if (Array.isArray(value)) return value.map((item) => shuffleKeys(item, rand));
  if (value && typeof value === "object") {
    const keys = Object.keys(value);
    for (let i = keys.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1));
      [keys[i], keys[j]] = [keys[j], keys[i]];
    }
    const out = {};
    for (const key of keys) out[key] = shuffleKeys(value[key], rand);
    return out;
  }
  return value;
}

test("M1 canonicalizeJson serializes scalars, arrays and sorted object keys", () => {
  assert.equal(canonicalizeJson(null), "null");
  assert.equal(canonicalizeJson(true), "true");
  assert.equal(canonicalizeJson(false), "false");
  assert.equal(canonicalizeJson(0), "0");
  assert.equal(canonicalizeJson(-0), "0");
  assert.equal(canonicalizeJson(1.5), "1.5");
  assert.equal(canonicalizeJson("a\"b\n"), "\"a\\\"b\\n\"");
  assert.equal(canonicalizeJson([]), "[]");
  assert.equal(canonicalizeJson([3, { b: 1, a: 2 }, []]), "[3,{\"a\":2,\"b\":1},[]]");
  assert.equal(canonicalizeJson([[1, 2], [3]]), "[[1,2],[3]]");
  assert.equal(canonicalizeJson({}), "{}");
  assert.equal(
    canonicalizeJson({ b: 2, a: { d: 4, c: 3 } }),
    "{\"a\":{\"c\":3,\"d\":4},\"b\":2}",
  );
  assert.equal(
    canonicalizeJson({ 10: 1, 2: 2, b: 3, a: 4 }),
    "{\"10\":1,\"2\":2,\"a\":4,\"b\":3}",
  );
  assert.equal(
    canonicalizeJson({ "a\"b": 1, "c\nd": 2 }),
    "{\"a\\\"b\":1,\"c\\nd\":2}",
  );
});

test("M2 canonicalizeJson rejects non-finite numbers", () => {
  assertValidationError(() => canonicalizeJson(Number.NaN), {
    code: "NON_JSON_NUMBER",
    path: "value",
    expected: "finite JSON number",
    actual: Number.NaN,
  });
  assertValidationError(() => canonicalizeJson(Infinity), {
    code: "NON_JSON_NUMBER",
    path: "value",
    expected: "finite JSON number",
    actual: Infinity,
  });
  assertValidationError(() => canonicalizeJson(-Infinity), {
    code: "NON_JSON_NUMBER",
    path: "value",
    expected: "finite JSON number",
    actual: -Infinity,
  });
  assertValidationError(() => canonicalizeJson({ a: Number.NaN }), {
    code: "NON_JSON_NUMBER",
    path: "value.a",
    expected: "finite JSON number",
    actual: Number.NaN,
  });
  assertValidationError(() => canonicalizeJson([1, Infinity]), {
    code: "NON_JSON_NUMBER",
    path: "value.1",
    expected: "finite JSON number",
    actual: Infinity,
  });
  assertValidationError(() => canonicalizeJson({ a: { b: [1, Number.NaN] } }), {
    code: "NON_JSON_NUMBER",
    path: "value.a.b.1",
    expected: "finite JSON number",
    actual: Number.NaN,
  });
});

test("M3 canonicalizeJson rejects undefined, functions, symbols and bigints", () => {
  assertValidationError(() => canonicalizeJson(undefined), {
    code: "NON_JSON_VALUE",
    path: "value",
    expected: "JSON-compatible value",
    actual: "undefined",
  });
  assertValidationError(() => canonicalizeJson(() => {}), {
    code: "NON_JSON_VALUE",
    path: "value",
    expected: "JSON-compatible value",
    actual: "function",
  });
  assertValidationError(() => canonicalizeJson(Symbol("x")), {
    code: "NON_JSON_VALUE",
    path: "value",
    expected: "JSON-compatible value",
    actual: "symbol",
  });
  assertValidationError(() => canonicalizeJson(1n), {
    code: "NON_JSON_VALUE",
    path: "value",
    expected: "JSON-compatible value",
    actual: "bigint",
  });
  assertValidationError(() => canonicalizeJson({ a: undefined }), {
    code: "UNDEFINED_JSON_VALUE",
    path: "value.a",
    expected: "JSON-compatible value",
    actual: undefined,
  });
  assertValidationError(() => canonicalizeJson({ a: { b: undefined } }), {
    code: "UNDEFINED_JSON_VALUE",
    path: "value.a.b",
    expected: "JSON-compatible value",
    actual: undefined,
  });
  assertValidationError(() => canonicalizeJson({ a: () => {} }), {
    code: "NON_JSON_VALUE",
    path: "value.a",
    expected: "JSON-compatible value",
    actual: "function",
  });
  assertValidationError(() => canonicalizeJson({ a: Symbol("x") }), {
    code: "NON_JSON_VALUE",
    path: "value.a",
    expected: "JSON-compatible value",
    actual: "symbol",
  });
  assertValidationError(() => canonicalizeJson({ a: 1n }), {
    code: "NON_JSON_VALUE",
    path: "value.a",
    expected: "JSON-compatible value",
    actual: "bigint",
  });
  assertValidationError(() => canonicalizeJson([undefined]), {
    code: "NON_JSON_VALUE",
    path: "value.0",
    expected: "JSON-compatible value",
    actual: "undefined",
  });
  assertValidationError(() => canonicalizeJson([1, () => {}]), {
    code: "NON_JSON_VALUE",
    path: "value.1",
    expected: "JSON-compatible value",
    actual: "function",
  });
});

test("M5 createRunManifest validates required fields in order", () => {
  for (const runId of [undefined, "", "  ", 123]) {
    assertValidationError(
      () => createRunManifest({ ...baseManifestArgs(), runId }),
      {
        code: "INVALID_STRING",
        path: "runId",
        expected: "non-empty string",
        actual: runId,
      },
    );
  }
  for (const createdAt of [undefined, "", "  "]) {
    assertValidationError(
      () => createRunManifest({ ...baseManifestArgs(), createdAt }),
      {
        code: "INVALID_STRING",
        path: "createdAt",
        expected: "non-empty string",
        actual: createdAt,
      },
    );
  }
  for (const applicationVersion of [undefined, "", null]) {
    assertValidationError(
      () => createRunManifest({ ...baseManifestArgs(), applicationVersion }),
      {
        code: "INVALID_STRING",
        path: "applicationVersion",
        expected: "non-empty string",
        actual: applicationVersion,
      },
    );
  }
  for (const resolvedModel of [null, [], "x"]) {
    assertValidationError(
      () => createRunManifest({ ...baseManifestArgs(), resolvedModel }),
      {
        code: "INVALID_OBJECT",
        path: "resolvedModel",
        expected: "plain object",
        actual: resolvedModel,
      },
    );
  }
  for (const request of [null, [], "x"]) {
    assertValidationError(
      () => createRunManifest({ ...baseManifestArgs(), request }),
      {
        code: "INVALID_OBJECT",
        path: "request",
        expected: "plain object",
        actual: request,
      },
    );
  }
  for (const result of [null, [], "x"]) {
    assertValidationError(
      () => createRunManifest({ ...baseManifestArgs(), result }),
      {
        code: "INVALID_OBJECT",
        path: "result",
        expected: "plain object",
        actual: result,
      },
    );
  }

  assertValidationError(() => createRunManifest({}), {
    code: "INVALID_STRING",
    path: "runId",
  });
  assertValidationError(
    () => createRunManifest({ ...baseManifestArgs(), createdAt: "" }),
    { code: "INVALID_STRING", path: "createdAt" },
  );
  assertValidationError(
    () => createRunManifest({ ...baseManifestArgs(), applicationVersion: "" }),
    { code: "INVALID_STRING", path: "applicationVersion" },
  );
  assertValidationError(
    () => createRunManifest({ ...baseManifestArgs(), resolvedModel: null }),
    { code: "INVALID_OBJECT", path: "resolvedModel" },
  );
  assertValidationError(
    () => createRunManifest({ ...baseManifestArgs(), request: null }),
    { code: "INVALID_OBJECT", path: "request" },
  );
  assertValidationError(
    () => createRunManifest({ ...baseManifestArgs(), result: null }),
    { code: "INVALID_OBJECT", path: "result" },
  );
});

test("M6 createRunManifest rejects invalid createdAt timestamps", () => {
  for (const createdAt of ["not-a-date", "2026-13-01T00:00:00Z", "2026-08-20T25:00:00Z"]) {
    assertValidationError(
      () => createRunManifest({ ...baseManifestArgs(), createdAt }),
      {
        code: "INVALID_TIMESTAMP",
        path: "createdAt",
        expected: "ISO 8601 timestamp",
        actual: createdAt,
      },
    );
  }
  for (const createdAt of ["2026-08-20T12:00:00.000Z", "2026-08-20"]) {
    const manifest = createRunManifest({ ...baseManifestArgs(), createdAt });
    assert.equal(manifest.createdAt, createdAt);
  }
});

test("M7 createRunManifest builds the exact manifest and isolates cloned inputs", () => {
  const args = baseManifestArgs();
  const { resolvedModel, request, result } = args;
  const manifest = createRunManifest(args);

  assert.equal(manifest.schemaVersion, "1.0.0");
  assert.equal(manifest.kind, "ecolab.simulation-run");
  assert.equal(manifest.runId, "run-1");
  assert.equal(manifest.createdAt, "2026-08-20T12:00:00.000Z");
  assert.deepEqual(manifest.application, { version: "6.2.1" });
  assert.equal(ENGINE_VERSION, "2.0.0");
  assert.deepEqual(manifest.engine, {
    version: ENGINE_VERSION,
    implementationId: "impl",
  });
  assert.deepEqual(manifest.model, { id: "m", version: "1" });
  assert.equal(manifest.parameterSet.id, "p");
  assert.equal(manifest.parameterSet.version, "1");
  assert.equal(manifest.parameterSet.evidenceLevel, "E2");
  assert.equal(manifest.parameterSet.conditionMatch, "transferred_calibration");
  assert.equal(manifest.parameterSet.capabilityLevel, "L1");
  assert.deepEqual(manifest.parameterSet.resolvedParameters, resolvedModel.parameters);
  assert.deepEqual(manifest.parameterSet.sourceIds, ["s2", "s1"]);
  assert.deepEqual(manifest.request, request);
  assert.deepEqual(manifest.randomness, { used: false, seed: null });
  assert.deepEqual(manifest.warnings, resolvedModel.warnings);
  assert.deepEqual(manifest.result, result);

  assert.notEqual(manifest.request, request);
  assert.notEqual(manifest.result.trajectory, result.trajectory);
  assert.notEqual(manifest.parameterSet.resolvedParameters, resolvedModel.parameters);
  assert.notEqual(manifest.warnings, resolvedModel.warnings);
  assert.notEqual(manifest.parameterSet.sourceIds, resolvedModel.sourceIds);

  request.protocol.drugId = "changed";
  result.trajectory.push({ timeHours: 1 });
  resolvedModel.parameters.psiMaxLog10PerHour = 999;
  resolvedModel.warnings[0].code = "CHANGED";
  resolvedModel.sourceIds.push("s3");

  assert.equal(manifest.request.protocol.drugId, "none");
  assert.equal(manifest.result.trajectory.length, 1);
  assert.equal(manifest.parameterSet.resolvedParameters.psiMaxLog10PerHour, 0.5);
  assert.equal(manifest.warnings[0].code, "W");
  assert.deepEqual(manifest.parameterSet.sourceIds, ["s2", "s1"]);

  for (const value of [
    manifest,
    manifest.application,
    manifest.engine,
    manifest.model,
    manifest.parameterSet,
    manifest.parameterSet.resolvedParameters,
    manifest.parameterSet.sourceIds,
    manifest.request,
    manifest.request.protocol,
    manifest.request.nested,
    manifest.randomness,
    manifest.warnings,
    manifest.warnings[0],
    manifest.result,
    manifest.result.model,
    manifest.result.trajectory,
    manifest.result.trajectory[0],
    manifest.result.diagnostics,
    manifest.result.diagnostics.warnings,
  ]) {
    assert.ok(Object.isFrozen(value));
  }
  assert.throws(() => { manifest.runId = "x"; }, TypeError);
  assert.throws(() => { manifest.request.protocol.drugId = "x"; }, TypeError);
  assert.throws(() => { manifest.parameterSet.sourceIds.push("x"); }, TypeError);
  assert.deepEqual(JSON.parse(JSON.stringify(manifest)), manifest);
});

test("M8 createRunManifest rejects non-JSON values copied into the manifest", () => {
  const manifestWith = (mutate) => {
    const args = baseManifestArgs();
    mutate(args);
    return () => createRunManifest(args);
  };

  assertValidationError(
    manifestWith((args) => { args.resolvedModel.ref.implementationId = Number.NaN; }),
    {
      code: "NON_JSON_NUMBER",
      path: "manifest.engine.implementationId",
      actual: Number.NaN,
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.ref.id = Infinity; }),
    {
      code: "NON_JSON_NUMBER",
      path: "manifest.model.id",
      actual: Infinity,
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.ref.version = undefined; }),
    {
      code: "UNDEFINED_JSON_VALUE",
      path: "manifest.model.version",
      actual: undefined,
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.evidenceLevel = Number.NaN; }),
    {
      code: "NON_JSON_NUMBER",
      path: "manifest.parameterSet.evidenceLevel",
      actual: Number.NaN,
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.conditionMatch = undefined; }),
    {
      code: "UNDEFINED_JSON_VALUE",
      path: "manifest.parameterSet.conditionMatch",
      actual: undefined,
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.capabilityLevel = () => {}; }),
    {
      code: "NON_JSON_VALUE",
      path: "manifest.parameterSet.capabilityLevel",
      actual: "function",
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.sourceIds = [undefined]; }),
    {
      code: "NON_JSON_VALUE",
      path: "manifest.parameterSet.sourceIds.0",
      actual: "undefined",
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.sourceIds = [Number.NaN]; }),
    {
      code: "NON_JSON_NUMBER",
      path: "manifest.parameterSet.sourceIds.0",
      actual: Number.NaN,
    },
  );
  assertValidationError(
    manifestWith((args) => { args.resolvedModel.sourceIds = [1n]; }),
    {
      code: "NON_JSON_VALUE",
      path: "manifest.parameterSet.sourceIds.0",
      actual: "bigint",
    },
  );
});

test("M10 canonicalizeJson is key-order independent, round-trippable and idempotent", () => {
  const rand = mulberry32(20261225);
  for (let iteration = 0; iteration < 100; iteration++) {
    const value = randomJson(rand);
    const normalized = JSON.parse(JSON.stringify(value));
    const canonical = canonicalizeJson(value);
    assert.equal(canonical, canonicalizeJson(normalized));
    assert.deepStrictEqual(JSON.parse(canonical), normalized);
    assert.equal(canonicalizeJson(shuffleKeys(value, rand)), canonical);
    assert.equal(canonicalizeJson(JSON.parse(canonical)), canonical);
  }
});

test("M11 createRunManifest round-trips random JSON inputs and isolates them", () => {
  const rand = mulberry32(20261226);
  for (let iteration = 0; iteration < 50; iteration++) {
    const request = randomJsonObject(rand);
    const result = {
      model: randomJsonObject(rand),
      trajectory: Array.from(
        { length: Math.floor(rand() * 4) },
        () => randomJson(rand, 1),
      ),
      diagnostics: randomJsonObject(rand),
    };
    const resolvedModel = minimalResolvedModel();
    resolvedModel.parameters = randomJsonObject(rand);
    resolvedModel.warnings = Array.from(
      { length: Math.floor(rand() * 3) },
      () => randomJsonObject(rand),
    );
    resolvedModel.sourceIds = Array.from(
      { length: Math.floor(rand() * 4) },
      () => randomString(rand),
    );
    const manifest = createRunManifest({
      runId: `run-${iteration}`,
      createdAt: "2026-08-20T12:00:00.000Z",
      applicationVersion: "6.2.1",
      resolvedModel,
      request,
      result,
    });

    assert.deepStrictEqual(JSON.parse(JSON.stringify(manifest)), manifest);
    assert.ok(Object.isFrozen(manifest));
    assert.ok(Object.isFrozen(manifest.request));
    assert.ok(Object.isFrozen(manifest.result.trajectory));
    assert.ok(Object.isFrozen(manifest.warnings));
    assert.ok(Object.isFrozen(manifest.parameterSet.resolvedParameters));
    assert.notEqual(manifest.request, request);
    assert.notEqual(manifest.result.trajectory, result.trajectory);
    assert.notEqual(manifest.warnings, resolvedModel.warnings);
    assert.notEqual(manifest.parameterSet.resolvedParameters, resolvedModel.parameters);

    const snapshot = JSON.parse(JSON.stringify(manifest));
    request.__mutated = true;
    result.trajectory.push("mutated");
    resolvedModel.parameters.__mutated = true;
    resolvedModel.warnings.push({ code: "MUTATED" });
    resolvedModel.sourceIds.push("mutated");
    assert.deepStrictEqual(manifest, snapshot);
    assert.equal(canonicalizeJson(manifest), canonicalizeJson(snapshot));
  }
});
