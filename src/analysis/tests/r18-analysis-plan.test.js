import test from "node:test";
import assert from "node:assert/strict";
import {
  AnalysisPlanError,
  fingerprintAnalysisPlan,
  lockAnalysisPlan,
  validateAnalysisPlan,
  validateLockedAnalysisPlan,
} from "../analysis-plan.js";

function plan(overrides = {}) {
  return {
    schemaVersion: "1.0.0",
    kind: "analysis-plan",
    id: "fit-plan-1",
    analysisKind: "parameter_fit_and_locked_validation",
    datasetFingerprint: "a".repeat(64),
    splitFingerprint: "b".repeat(64),
    modelRef: { id: "ecolab.single-population.regoes-logistic", version: "1.0.0" },
    baseParameterSetRef: { id: "base", version: "1.0.0" },
    parameterSpace: {
      parameters: [{
        name: "psiMaxLog10PerHour",
        lower: 0.1,
        upper: 0.8,
        rationale: "Covers the predeclared plausible growth-rate range.",
      }],
      initialStateSeriesIds: [],
    },
    randomAlgorithm: "xoshiro128ss-splitmix32-v1",
    seeds: { analysis: 42, optimizer: 314 },
    lockedValidation: false,
    parameters: { psiMaxLog10PerHour: 0.3 },
    errorModel: { kind: "fixed_gaussian", sigma: 0.2 },
    exclusions: [{ observationId: "bad-1", rationale: "Predeclared instrument failure." }],
    metrics: ["macro_rmse", "pooled_rmse", "mae"],
    validationIndependentUnitIds: ["validation-1"],
    ...overrides,
  };
}

test("AnalysisPlanError defaults path to null and keeps explicit details", () => {
  const bare = new AnalysisPlanError("BARE", "No details supplied.");
  assert.equal(bare.name, "AnalysisPlanError");
  assert.equal(bare.code, "BARE");
  assert.equal(bare.path, null);
  assert.equal(bare.actual, undefined);
  assert.equal(bare.expected, undefined);

  const detailed = new AnalysisPlanError("DETAILED", "Details supplied.", {
    path: "plan.id",
    actual: 7,
    expected: "text",
  });
  assert.equal(detailed.path, "plan.id");
  assert.equal(detailed.actual, 7);
  assert.equal(detailed.expected, "text");
});

test("analysis plan rejects non-plain top-level inputs and non-string fields", () => {
  for (const value of [null, undefined, [], new Date(), "plan"]) {
    assert.throws(() => validateAnalysisPlan(value), { code: "INVALID_OBJECT" });
  }
  const nullPrototype = Object.create(null);
  assert.throws(() => validateAnalysisPlan(nullPrototype), { code: "UNSUPPORTED_SCHEMA_VERSION" });
  assert.throws(() => validateAnalysisPlan(plan({ id: "" })), { code: "INVALID_STRING" });
  assert.throws(() => validateAnalysisPlan(plan({ id: 42 })), { code: "INVALID_STRING" });
  assert.throws(() => validateAnalysisPlan(plan({ analysisKind: "   " })), { code: "INVALID_STRING" });
});

test("analysis plan rejects non-JSON values, cycles, non-plain nested objects, and unsafe keys", () => {
  assert.throws(() => validateAnalysisPlan(plan({ notes: () => {} })), { code: "NON_JSON_VALUE" });
  const cyclic = { label: "loop" };
  cyclic.self = cyclic;
  assert.throws(() => validateAnalysisPlan(plan({ notes: cyclic })), { code: "CYCLIC_VALUE" });
  assert.throws(() => validateAnalysisPlan(plan({ notes: [new Date()] })), { code: "NON_JSON_VALUE" });
  const unsafe = JSON.parse('{"__proto__":{"polluted":true}}');
  assert.throws(() => validateAnalysisPlan(plan({ notes: unsafe })), { code: "UNSAFE_OBJECT_KEY" });
  const sparse = [];
  sparse[2] = "gap";
  assert.throws(() => validateAnalysisPlan(plan({ notes: sparse })), { code: "SPARSE_ARRAY" });
});

test("analysis plan rejects malformed fingerprints and reference versions", () => {
  assert.throws(() => validateAnalysisPlan(plan({ datasetFingerprint: "abc" })), { code: "INVALID_FINGERPRINT" });
  assert.throws(() => validateAnalysisPlan(plan({ splitFingerprint: "A".repeat(64) })), { code: "INVALID_FINGERPRINT" });
  assert.throws(
    () => validateAnalysisPlan(plan({ modelRef: { id: "model", version: "1.0" } })),
    { code: "INVALID_REFERENCE_VERSION" },
  );
  assert.throws(
    () => validateAnalysisPlan(plan({ baseParameterSetRef: { id: "base", version: "v1" } })),
    { code: "INVALID_REFERENCE_VERSION" },
  );
});

test("analysis plan normalizes alternative field names, drug IDs, and string exclusions", () => {
  const input = plan({
    parameterSpace: {
      parameters: [
        { name: "psiMaxLog10PerHour", lower: 0.1, upper: 0.8, rationale: "Growth-rate range." },
        { name: "drugs.ampicillin.zMicMgPerL", lower: 0.1, upper: 10, rationale: "Drug potency range." },
      ],
      initialStateSeriesIds: [],
      drugIds: ["ampicillin"],
    },
    errorModel: { type: "fixed_gaussian", sigma: 0.2 },
    exclusions: ["bad-1", { id: "bad-2", rationale: "Predeclared instrument failure." }],
  });
  delete input.id;
  input.planId = "fit-plan-2";
  delete input.baseParameterSetRef;
  input.baseParameterRef = { id: "base", version: "1.0.0" };
  delete input.parameters;
  input.lockedParameters = { psiMaxLog10PerHour: 0.3, "drugs.ampicillin.zMicMgPerL": 2 };
  delete input.lockedValidation;
  input.locked = true;
  delete input.randomAlgorithm;
  const validated = validateAnalysisPlan(input);
  assert.equal(validated.id, "fit-plan-2");
  assert.deepEqual(validated.baseParameterSetRef, { id: "base", version: "1.0.0" });
  assert.deepEqual(validated.parameters, { psiMaxLog10PerHour: 0.3, "drugs.ampicillin.zMicMgPerL": 2 });
  assert.equal(validated.lockedValidation, true);
  assert.equal(validated.randomAlgorithm, "xoshiro128ss-splitmix32-v1");
  assert.deepEqual(validated.errorModel, { sigma: 0.2, kind: "fixed_gaussian" });
  assert.deepEqual(validated.exclusions, [
    "bad-1",
    { rationale: "Predeclared instrument failure.", observationId: "bad-2" },
  ]);
  assert.deepEqual(validated.parameterSpace.drugIds, ["ampicillin"]);

  const unlockedInput = plan();
  delete unlockedInput.lockedValidation;
  unlockedInput.locked = false;
  assert.equal(validateAnalysisPlan(unlockedInput).lockedValidation, false);
});

test("analysis plan rejects empty seeds, unsafe seed names, and incomplete locked parameters", () => {
  assert.throws(() => validateAnalysisPlan(plan({ seeds: {} })), { code: "EMPTY_SEEDS" });
  const unsafeSeeds = JSON.parse('{"__proto__": 1}');
  assert.throws(() => validateAnalysisPlan(plan({ seeds: unsafeSeeds })), { code: "UNSAFE_OBJECT_KEY" });
  assert.throws(() => validateAnalysisPlan(plan({ seeds: { analysis: 1.5 } })), { code: "INVALID_SEED" });
  assert.throws(() => validateAnalysisPlan(plan({ seeds: { analysis: 0x1_0000_0000 } })), { code: "INVALID_SEED" });
  assert.throws(() => validateAnalysisPlan(plan({ parameters: {} })), { code: "EMPTY_LOCKED_PARAMETERS" });
  assert.throws(
    () => validateAnalysisPlan(plan({ parameters: { psiMaxLog10PerHour: 0.3, extra: 1 } })),
    { code: "PARAMETER_NOT_IN_SPACE" },
  );
  assert.throws(
    () => validateAnalysisPlan(plan({
      parameterSpace: {
        parameters: [
          { name: "psiMaxLog10PerHour", lower: 0.1, upper: 0.8, rationale: "Growth-rate range." },
          { name: "carryingCapacityLog10CfuPerMl", lower: 1, upper: 12, rationale: "Carrying-capacity range." },
        ],
        initialStateSeriesIds: [],
      },
      parameters: { psiMaxLog10PerHour: 0.3 },
    })),
    { code: "LOCKED_PARAMETER_REQUIRED" },
  );
});

test("analysis plan rejects malformed exclusions, metrics, and validation units", () => {
  assert.throws(() => validateAnalysisPlan(plan({ exclusions: "bad-1" })), { code: "INVALID_EXCLUSIONS" });
  assert.throws(
    () => validateAnalysisPlan(plan({ exclusions: ["bad-1", "bad-1"] })),
    { code: "DUPLICATE_EXCLUSION" },
  );
  assert.throws(
    () => validateAnalysisPlan(plan({ exclusions: [{ observationId: "bad-1" }, { observationId: "bad-1" }] })),
    { code: "DUPLICATE_EXCLUSION" },
  );
  assert.throws(() => validateAnalysisPlan(plan({ metrics: [] })), { code: "METRICS_REQUIRED" });
  assert.throws(() => validateAnalysisPlan(plan({ metrics: "mae" })), { code: "METRICS_REQUIRED" });
  assert.throws(() => validateAnalysisPlan(plan({ metrics: ["mae", "mae"] })), { code: "DUPLICATE_METRIC" });
  assert.throws(
    () => validateAnalysisPlan(plan({ validationIndependentUnitIds: [] })),
    { code: "VALIDATION_UNITS_REQUIRED" },
  );
  assert.throws(
    () => validateAnalysisPlan(plan({ validationIndependentUnitIds: "validation-1" })),
    { code: "VALIDATION_UNITS_REQUIRED" },
  );
  assert.throws(
    () => validateAnalysisPlan(plan({ validationIndependentUnitIds: ["u1", "u1"] })),
    { code: "DUPLICATE_VALIDATION_UNIT" },
  );
});

test("analysis plan rejects schema/kind mismatches and non-boolean lock settings", () => {
  assert.throws(() => validateAnalysisPlan(plan({ schemaVersion: "2.0.0" })), { code: "UNSUPPORTED_SCHEMA_VERSION" });
  assert.throws(() => validateAnalysisPlan(plan({ kind: "other-plan" })), { code: "INVALID_PLAN_KIND" });
  assert.throws(
    () => validateAnalysisPlan(plan({ lockedValidation: "yes" })),
    { code: "LOCKED_VALIDATION_SETTING_REQUIRED" },
  );
  const missingLock = plan();
  delete missingLock.lockedValidation;
  assert.throws(
    () => validateAnalysisPlan(missingLock),
    { code: "LOCKED_VALIDATION_SETTING_REQUIRED" },
  );
});

test("fingerprintAnalysisPlan enforces requireLocked/forceLocked and locked validation requires a fingerprint", async () => {
  await assert.rejects(
    () => fingerprintAnalysisPlan(plan({ lockedValidation: false }), { requireLocked: true }),
    { code: "PLAN_NOT_LOCKED" },
  );
  const forced = validateAnalysisPlan(plan({ lockedValidation: false }), { forceLocked: true });
  assert.equal(forced.lockedValidation, true);
  assert.match(
    await fingerprintAnalysisPlan(plan({ lockedValidation: false }), { forceLocked: true }),
    /^[0-9a-f]{64}$/,
  );

  const locked = await lockAnalysisPlan(plan());
  const { planFingerprint, ...withoutFingerprint } = locked;
  assert.equal(typeof planFingerprint, "string");
  await assert.rejects(
    () => validateLockedAnalysisPlan(withoutFingerprint),
    { code: "PLAN_FINGERPRINT_REQUIRED" },
  );
});
