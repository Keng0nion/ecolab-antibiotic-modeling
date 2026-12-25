// R20 coverage tests for src/registry/resolve.js (R1-R14 in B2 design).
import test from "node:test";
import assert from "node:assert/strict";
import {
  findRegistryRecord,
  resolveModel,
  resolveModelFromRegistries,
} from "../registry/resolve.js";
import { IMPLEMENTATION_ID, MODEL_ID } from "../model/version.js";
import { canonicalizeJson } from "../experiment/run-manifest.js";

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

function minimalDefinition(overrides = {}) {
  return {
    id: MODEL_ID,
    version: "1.0.0",
    implementationId: IMPLEMENTATION_ID,
    ...overrides,
  };
}

function minimalParameterSet(overrides = {}) {
  return {
    id: "ps-test",
    version: "1.0.0",
    modelRef: { id: MODEL_ID, version: "1.0.0" },
    evidenceLevel: "E2",
    conditionMatch: "transferred_calibration",
    capabilityLevel: "L1",
    parameters: {
      growth: { doublingTime: { value: 42, unit: "min" } },
      population: { carryingCapacity: { value: 1e9, unit: "CFU/mL" } },
      drugs: {
        ampicillin: {
          zMic: { value: 3.4, unit: "mg/L" },
          hillKappa: { value: 0.75, unit: "dimensionless" },
          psiMin: { value: -4, unit: "log10-fold/h" },
          paperBrothDilutionMic: { value: 8, unit: "mg/L" },
        },
      },
    },
    ...overrides,
  };
}

function minimalSourceRegistry(ids = []) {
  return { records: ids.map((id) => ({ id })) };
}

function resolveMinimal(parameterSet = minimalParameterSet(), sourceRegistry = minimalSourceRegistry()) {
  return resolveModel({
    definition: minimalDefinition(),
    parameterSet,
    sourceRegistry,
  });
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

test("R1 recordsFromRegistry rejects non-object registries and non-array records", () => {
  assertValidationError(() => findRegistryRecord(null, "x"), {
    code: "INVALID_OBJECT",
    path: "registry",
    expected: "plain object",
    actual: null,
  });
  assertValidationError(() => findRegistryRecord({ records: {} }, "x"), {
    code: "INVALID_ARRAY",
    path: "registry.records",
    expected: "array with at least 0 item(s)",
    actual: {},
  });
  assertValidationError(() => findRegistryRecord({ records: "x" }, "x"), {
    code: "INVALID_ARRAY",
    path: "registry.records",
    expected: "array with at least 0 item(s)",
    actual: "x",
  });
  assertValidationError(() => findRegistryRecord([], "x"), {
    code: "INVALID_OBJECT",
    path: "registry",
    expected: "plain object",
    actual: [],
  });
});

test("R2 findRegistryRecord resolves exact versions and rejects missing or ambiguous records", () => {
  const registry = {
    records: [
      { id: "x", version: "1" },
      { id: "x", version: "2" },
    ],
  };
  assert.equal(findRegistryRecord(registry, "x", "2"), registry.records[1]);
  assertValidationError(() => findRegistryRecord(registry, "x"), {
    code: "AMBIGUOUS_REGISTRY_RECORD",
    path: "registry",
    expected: "x",
    actual: 2,
  });
  assertValidationError(() => findRegistryRecord(registry, "x", null), {
    code: "AMBIGUOUS_REGISTRY_RECORD",
    path: "registry",
    expected: "x",
    actual: 2,
  });
  assertValidationError(() => findRegistryRecord(registry, "x", "9"), {
    code: "REGISTRY_RECORD_NOT_FOUND",
    path: "registry",
    expected: "x@9",
    actual: 0,
  });
  assertValidationError(() => findRegistryRecord({ records: [] }, "x"), {
    code: "REGISTRY_RECORD_NOT_FOUND",
    path: "registry",
    expected: "x",
    actual: 0,
  });
});

test("R3 indexUnique rejects duplicate source IDs and malformed source records", () => {
  assertValidationError(
    () => resolveMinimal(minimalParameterSet(), { records: [{ id: "s1" }, { id: "s1" }] }),
    {
      code: "DUPLICATE_REGISTRY_ID",
      path: "sourceRegistry.records.1",
      expected: "unique registry key",
      actual: "s1",
    },
  );
  assertValidationError(
    () => resolveMinimal(minimalParameterSet(), { records: [null] }),
    {
      code: "INVALID_OBJECT",
      path: "sourceRegistry.records.0",
      expected: "plain object",
      actual: null,
    },
  );
  assertValidationError(
    () => resolveMinimal(minimalParameterSet(), { records: [{ id: " " }] }),
    {
      code: "INVALID_STRING",
      path: "source.id",
      expected: "non-empty string",
      actual: " ",
    },
  );
  assertValidationError(
    () => resolveMinimal(minimalParameterSet(), { records: [{ id: "" }] }),
    {
      code: "INVALID_STRING",
      path: "source.id",
      expected: "non-empty string",
      actual: "",
    },
  );
});

test("R4 resolveModel rejects unsupported model and implementation IDs", () => {
  assertValidationError(
    () =>
      resolveModel({
        definition: minimalDefinition({ id: "other.model" }),
        parameterSet: minimalParameterSet(),
        sourceRegistry: minimalSourceRegistry(),
      }),
    {
      code: "UNSUPPORTED_MODEL",
      path: "definition.id",
      expected: MODEL_ID,
      actual: "other.model",
    },
  );
  assertValidationError(
    () =>
      resolveModel({
        definition: minimalDefinition({ implementationId: "other-impl" }),
        parameterSet: minimalParameterSet(),
        sourceRegistry: minimalSourceRegistry(),
      }),
    {
      code: "UNSUPPORTED_IMPLEMENTATION",
      path: "definition.implementationId",
      expected: IMPLEMENTATION_ID,
      actual: "other-impl",
    },
  );
  assertValidationError(
    () =>
      resolveModel({
        definition: null,
        parameterSet: minimalParameterSet(),
        sourceRegistry: minimalSourceRegistry(),
      }),
    { code: "INVALID_OBJECT", path: "definition", actual: null },
  );
  assertValidationError(
    () =>
      resolveModel({
        definition: minimalDefinition(),
        parameterSet: [],
        sourceRegistry: minimalSourceRegistry(),
      }),
    { code: "INVALID_OBJECT", path: "parameterSet", actual: [] },
  );
  assertValidationError(
    () =>
      resolveModel({
        definition: minimalDefinition(),
        parameterSet: minimalParameterSet(),
        sourceRegistry: null,
      }),
    { code: "INVALID_OBJECT", path: "sourceRegistry", actual: null },
  );
});

test("R5 resolveModel rejects parameter sets targeting another model version", () => {
  const missingRef = minimalParameterSet();
  delete missingRef.modelRef;
  assertValidationError(() => resolveMinimal(missingRef), {
    code: "MODEL_VERSION_MISMATCH",
    path: "parameterSet.modelRef",
    expected: { id: MODEL_ID, version: "1.0.0" },
    actual: undefined,
  });

  const wrongId = minimalParameterSet();
  wrongId.modelRef.id = "other";
  assertValidationError(() => resolveMinimal(wrongId), {
    code: "MODEL_VERSION_MISMATCH",
    path: "parameterSet.modelRef",
    expected: { id: MODEL_ID, version: "1.0.0" },
    actual: { id: "other", version: "1.0.0" },
  });

  const wrongVersion = minimalParameterSet();
  wrongVersion.modelRef.version = "2.0.0";
  assertValidationError(() => resolveMinimal(wrongVersion), {
    code: "MODEL_VERSION_MISMATCH",
    path: "parameterSet.modelRef",
    expected: { id: MODEL_ID, version: "1.0.0" },
    actual: { id: MODEL_ID, version: "2.0.0" },
  });
});

test("R6 resolveModel rejects non-positive and malformed doubling times", () => {
  const withDoublingTime = (doublingTime) => {
    const parameterSet = minimalParameterSet();
    parameterSet.parameters.growth.doublingTime = doublingTime;
    return parameterSet;
  };

  for (const doublingTime of [
    { value: 0, unit: "min" },
    { value: 0, unit: "h" },
  ]) {
    assertValidationError(() => resolveMinimal(withDoublingTime(doublingTime)), {
      code: "INVALID_DOUBLING_TIME",
      path: "parameterSet.parameters.growth.doublingTime.value",
      expected: "> 0",
      actual: 0,
    });
  }
  assertValidationError(
    () => resolveMinimal(withDoublingTime({ value: -5, unit: "min" })),
    {
      code: "INVALID_DOUBLING_TIME",
      path: "parameterSet.parameters.growth.doublingTime.value",
      expected: "> 0",
      actual: -5 / 60,
    },
  );
  assertValidationError(
    () => resolveMinimal(withDoublingTime({ value: "42", unit: "min" })),
    {
      code: "INVALID_NUMBER",
      path: "parameterSet.parameters.growth.doublingTime.value",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: "42",
    },
  );
  assertValidationError(
    () => resolveMinimal(withDoublingTime({ value: Number.NaN, unit: "min" })),
    {
      code: "INVALID_NUMBER",
      path: "parameterSet.parameters.growth.doublingTime.value",
      expected: "finite number >= -Infinity and <= Infinity",
      actual: Number.NaN,
    },
  );
  assertValidationError(
    () => resolveMinimal(withDoublingTime({ value: 42, unit: "s" })),
    {
      code: "UNIT_MISMATCH",
      path: "parameterSet.parameters.growth.doublingTime.unit",
      expected: ["min", "h"],
      actual: "s",
    },
  );

  const hours = resolveMinimal(withDoublingTime({ value: 0.7, unit: "h" }));
  assert.equal(hours.parameters.psiMaxLog10PerHour, Math.log10(2) / 0.7);
  const minutes = resolveMinimal(withDoublingTime({ value: 42, unit: "min" }));
  assert.equal(minutes.parameters.psiMaxLog10PerHour, Math.log10(2) / (42 / 60));
});

test("R7 resolveModel enforces exact units for hillKappa and psiMin", () => {
  const withDrug = (mutate) => {
    const parameterSet = minimalParameterSet();
    mutate(parameterSet.parameters.drugs.ampicillin);
    return parameterSet;
  };

  assertValidationError(
    () => resolveMinimal(withDrug((drug) => { drug.hillKappa.unit = "log10-fold/h"; })),
    {
      code: "UNIT_MISMATCH",
      path: "parameterSet.parameters.drugs.ampicillin.hillKappa.unit",
      expected: "dimensionless",
      actual: "log10-fold/h",
    },
  );
  assertValidationError(
    () => resolveMinimal(withDrug((drug) => { drug.psiMin.unit = "dimensionless"; })),
    {
      code: "UNIT_MISMATCH",
      path: "parameterSet.parameters.drugs.ampicillin.psiMin.unit",
      expected: "log10-fold/h",
      actual: "dimensionless",
    },
  );
  assertValidationError(
    () => resolveMinimal(withDrug((drug) => { drug.hillKappa = 1; })),
    {
      code: "INVALID_OBJECT",
      path: "parameterSet.parameters.drugs.ampicillin.hillKappa",
      actual: 1,
    },
  );
  assertValidationError(
    () => resolveMinimal(withDrug((drug) => { drug.psiMin = null; })),
    {
      code: "INVALID_OBJECT",
      path: "parameterSet.parameters.drugs.ampicillin.psiMin",
      actual: null,
    },
  );
  assertValidationError(
    () =>
      resolveMinimal(
        withDrug((drug) => { drug.hillKappa = { value: Infinity, unit: "dimensionless" }; }),
      ),
    {
      code: "INVALID_NUMBER",
      path: "parameterSet.parameters.drugs.ampicillin.hillKappa.value",
      actual: Infinity,
    },
  );
  assertValidationError(
    () =>
      resolveMinimal(
        withDrug((drug) => { drug.psiMin = { value: "-4", unit: "log10-fold/h" }; }),
      ),
    {
      code: "INVALID_NUMBER",
      path: "parameterSet.parameters.drugs.ampicillin.psiMin.value",
      actual: "-4",
    },
  );
});

test("R8 resolveModel rejects provenance entries without a precise locator", () => {
  const withProvenance = (provenance) => {
    const parameterSet = minimalParameterSet();
    parameterSet.parameters.drugs.ampicillin.zMic.provenance = provenance;
    return parameterSet;
  };
  const sources = minimalSourceRegistry(["regoes-2004"]);
  const basePath = "parameterSet.parameters.drugs.ampicillin.zMic.provenance.0";

  assertValidationError(
    () => resolveMinimal(withProvenance([{ sourceId: "regoes-2004" }]), sources),
    {
      code: "MISSING_SOURCE_LOCATOR",
      path: `${basePath}.locator`,
      expected: "source locator",
      actual: undefined,
    },
  );
  assertValidationError(
    () => resolveMinimal(withProvenance([{ sourceId: "regoes-2004", locator: null }]), sources),
    {
      code: "MISSING_SOURCE_LOCATOR",
      path: `${basePath}.locator`,
      expected: "source locator",
      actual: null,
    },
  );
  assertValidationError(
    () =>
      resolveMinimal(
        withProvenance([
          { sourceId: "regoes-2004", locator: { kind: "table", value: 123 } },
        ]),
        sources,
      ),
    {
      code: "MISSING_SOURCE_LOCATOR",
      path: `${basePath}.locator`,
      expected: "source locator",
      actual: { kind: "table", value: 123 },
    },
  );
  assertValidationError(
    () => resolveMinimal(withProvenance(["x"]), sources),
    {
      code: "INVALID_OBJECT",
      path: basePath,
      expected: "plain object",
      actual: "x",
    },
  );
  assertValidationError(
    () =>
      resolveMinimal(
        withProvenance([{ sourceId: "", locator: { value: "x" } }]),
        sources,
      ),
    {
      code: "INVALID_STRING",
      path: `${basePath}.sourceId`,
      expected: "non-empty string",
      actual: "",
    },
  );
  assertValidationError(
    () =>
      resolveMinimal(
        withProvenance([{ sourceId: "missing", locator: { value: "x" } }]),
        sources,
      ),
    {
      code: "UNKNOWN_SOURCE_REFERENCE",
      path: `${basePath}.sourceId`,
      expected: "registered source ID",
      actual: "missing",
    },
  );
});

test("R9 source validation traverses nested arrays, skips non-objects, deduplicates and sorts", () => {
  const parameterSet = minimalParameterSet();
  parameterSet.parameters.growth.doublingTime.provenance = [
    { sourceId: "regoes-2004", locator: { value: "a" } },
    { sourceId: "foerster-2016", locator: { value: "b" } },
    { sourceId: "regoes-2004", locator: { value: "c" } },
  ];
  parameterSet.parameters.extra = [
    1,
    "x",
    null,
    undefined,
    false,
    [{ provenance: [{ sourceId: "bionumbers-111767", locator: { value: "d" } }] }],
  ];
  const resolved = resolveMinimal(
    parameterSet,
    minimalSourceRegistry(["regoes-2004", "foerster-2016", "bionumbers-111767"]),
  );
  assert.deepEqual(resolved.sourceIds, [
    "bionumbers-111767",
    "foerster-2016",
    "regoes-2004",
  ]);
  assert.ok(Object.isFrozen(resolved.sourceIds));
});

test("R10 resolveModel validates drug and population parameter ranges", () => {
  const withMutation = (mutate) => {
    const parameterSet = minimalParameterSet();
    mutate(parameterSet.parameters);
    return parameterSet;
  };

  assertValidationError(
    () => resolveMinimal(withMutation((p) => { p.drugs.ampicillin.zMic.value = 0; })),
    {
      code: "INVALID_NUMBER",
      path: "parameters.drugs.ampicillin.zMicMgPerL",
      expected: "finite number > 0 and <= Infinity",
      actual: 0,
    },
  );
  assertValidationError(
    () => resolveMinimal(withMutation((p) => { p.drugs.ampicillin.zMic.value = -1; })),
    {
      code: "NEGATIVE_CONCENTRATION",
      path: "parameterSet.parameters.drugs.ampicillin.zMic.value",
      expected: ">= 0",
      actual: -1,
    },
  );
  assertValidationError(
    () => resolveMinimal(withMutation((p) => { p.drugs.ampicillin.zMic.unit = "min"; })),
    {
      code: "UNIT_MISMATCH",
      path: "parameterSet.parameters.drugs.ampicillin.zMic.unit",
      expected: ["mg/L", "ug/mL", "µg/mL", "μg/mL"],
      actual: "min",
    },
  );
  assertValidationError(
    () =>
      resolveMinimal(
        withMutation((p) => { p.drugs.ampicillin.paperBrothDilutionMic.value = -1; }),
      ),
    {
      code: "NEGATIVE_CONCENTRATION",
      path: "parameterSet.parameters.drugs.ampicillin.paperBrothDilutionMic.value",
      expected: ">= 0",
      actual: -1,
    },
  );
  assertValidationError(
    () => resolveMinimal(withMutation((p) => { p.drugs.ampicillin.hillKappa.value = 0; })),
    {
      code: "INVALID_NUMBER",
      path: "parameters.drugs.ampicillin.hillKappa",
      expected: "finite number > 0 and <= Infinity",
      actual: 0,
    },
  );
  assertValidationError(
    () => resolveMinimal(withMutation((p) => { p.drugs.ampicillin.psiMin.value = 0; })),
    {
      code: "INVALID_PSI_MIN",
      path: "parameters.drugs.ampicillin.psiMinLog10PerHour",
      expected: "< 0",
      actual: 0,
    },
  );
  assertValidationError(
    () => resolveMinimal(withMutation((p) => { p.drugs.ampicillin.psiMin.value = 1; })),
    {
      code: "INVALID_NUMBER",
      path: "parameters.drugs.ampicillin.psiMinLog10PerHour",
      expected: "finite number >= -Infinity and <= 0",
      actual: 1,
    },
  );
  assertValidationError(
    () => resolveMinimal(withMutation((p) => { delete p.drugs; })),
    {
      code: "INVALID_OBJECT",
      path: "parameterSet.parameters.drugs",
      actual: undefined,
    },
  );
  assertValidationError(
    () => resolveMinimal(withMutation((p) => { p.drugs.ampicillin = null; })),
    {
      code: "INVALID_OBJECT",
      path: "parameterSet.parameters.drugs.ampicillin",
      actual: null,
    },
  );
  assertValidationError(
    () =>
      resolveMinimal(
        withMutation((p) => { p.population.carryingCapacity = { value: 0, unit: "CFU/mL" }; }),
      ),
    {
      code: "NON_POSITIVE_POPULATION",
      path: "parameterSet.parameters.population.carryingCapacity.value",
      expected: "> 0",
      actual: 0,
    },
  );

  const log10Capacity = resolveMinimal(
    withMutation((p) => {
      p.population.carryingCapacity = { value: 9, unit: "log10(CFU/mL)" };
    }),
  );
  assert.equal(log10Capacity.parameters.carryingCapacityLog10CfuPerMl, 9);
  const linearCapacity = resolveMinimal(
    withMutation((p) => {
      p.population.carryingCapacity = { value: 1e9, unit: "CFU/mL" };
    }),
  );
  assert.equal(linearCapacity.parameters.carryingCapacityLog10CfuPerMl, 9);

  for (const unit of ["ug/mL", "µg/mL", "μg/mL"]) {
    const resolved = resolveMinimal(
      withMutation((p) => { p.drugs.ampicillin.zMic.unit = unit; }),
    );
    assert.equal(resolved.parameters.drugs.ampicillin.zMicMgPerL, 3.4);
  }
});

test("R11 resolveModel normalizes warnings and applies optional metadata defaults", () => {
  const defaults = resolveMinimal();
  assert.deepEqual(defaults.warnings, []);
  assert.equal(defaults.intendedUse, "unspecified");
  assert.equal(defaults.researchFitEligible, null);
  assert.equal(defaults.intendedUseNote, null);

  for (const warnings of [null, "oops", {}, 42]) {
    const resolved = resolveMinimal(minimalParameterSet({ warnings }));
    assert.deepEqual(resolved.warnings, []);
  }

  const parameterSet = minimalParameterSet({
    warnings: [{ code: "A", message: { en: "m" } }],
    intendedUseNote: { en: "note" },
  });
  const resolved = resolveMinimal(parameterSet);
  assert.deepEqual(resolved.warnings, [{ code: "A", message: { en: "m" } }]);
  assert.notEqual(resolved.warnings, parameterSet.warnings);
  assert.ok(Object.isFrozen(resolved.warnings));
  assert.ok(Object.isFrozen(resolved.warnings[0]));
  parameterSet.warnings[0].code = "CHANGED";
  assert.equal(resolved.warnings[0].code, "A");

  for (const [input, expected] of [
    [null, "unspecified"],
    ["", ""],
    ["teaching", "teaching"],
  ]) {
    assert.equal(resolveMinimal(minimalParameterSet({ intendedUse: input })).intendedUse, expected);
  }
  for (const input of [null, false, true]) {
    assert.equal(
      resolveMinimal(minimalParameterSet({ researchFitEligible: input })).researchFitEligible,
      input,
    );
  }
  assert.equal(resolveMinimal(minimalParameterSet({ intendedUseNote: null })).intendedUseNote, null);
  assert.deepEqual(resolved.intendedUseNote, { en: "note" });
  assert.notEqual(resolved.intendedUseNote, parameterSet.intendedUseNote);
  assert.ok(Object.isFrozen(resolved.intendedUseNote));
});

test("R12 resolveModel returns a deeply frozen snapshot isolated from its inputs", () => {
  const definition = minimalDefinition();
  const parameterSet = minimalParameterSet({
    warnings: [{ code: "W" }],
    intendedUseNote: { en: "note" },
  });
  parameterSet.parameters.drugs.ampicillin.zMic.provenance = [
    { sourceId: "regoes-2004", locator: { value: "x" } },
  ];
  const sourceRegistry = minimalSourceRegistry(["regoes-2004"]);
  const definitionSnapshot = structuredClone(definition);
  const parameterSetSnapshot = structuredClone(parameterSet);

  const resolved = resolveModel({ definition, parameterSet, sourceRegistry });

  definition.title = { en: "changed" };
  parameterSet.parameters.growth.doublingTime.value = 999;
  parameterSet.parameters.drugs.ampicillin.zMic.value = 999;
  parameterSet.warnings[0].code = "CHANGED";
  parameterSet.intendedUseNote.en = "changed";
  sourceRegistry.records[0].id = "changed";

  assert.deepEqual(resolved.definition, definitionSnapshot);
  assert.deepEqual(resolved.parameterSet, parameterSetSnapshot);
  assert.equal(resolved.parameters.psiMaxLog10PerHour, Math.log10(2) / (42 / 60));
  assert.equal(resolved.parameters.drugs.ampicillin.zMicMgPerL, 3.4);
  assert.equal(resolved.warnings[0].code, "W");
  assert.equal(resolved.intendedUseNote.en, "note");
  assert.deepEqual(resolved.sourceIds, ["regoes-2004"]);

  assert.notEqual(resolved.definition, definition);
  assert.notEqual(resolved.parameterSet, parameterSet);
  assert.notEqual(resolved.parameters.drugs, parameterSet.parameters.drugs);
  assert.notEqual(resolved.warnings, parameterSet.warnings);
  assert.notEqual(resolved.intendedUseNote, parameterSet.intendedUseNote);

  for (const value of [
    resolved,
    resolved.ref,
    resolved.definition,
    resolved.parameterSet,
    resolved.parameters,
    resolved.parameters.drugs,
    resolved.parameters.drugs.ampicillin,
    resolved.sourceIds,
    resolved.warnings,
    resolved.warnings[0],
    resolved.intendedUseNote,
  ]) {
    assert.ok(Object.isFrozen(value));
  }
  assert.throws(() => { resolved.ref.id = "x"; }, TypeError);
  assert.throws(() => { resolved.sourceIds.push("x"); }, TypeError);
});

test("R13 resolveModelFromRegistries rejects duplicate, missing and ambiguous records", () => {
  const modelRegistry = { records: [minimalDefinition()] };
  const parameterRegistry = { records: [minimalParameterSet()] };
  const sourceRegistry = minimalSourceRegistry();
  const modelRef = { id: MODEL_ID, version: "1.0.0" };
  const parameterSetRef = { id: "ps-test", version: "1.0.0" };

  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry: { records: [minimalDefinition(), minimalDefinition()] },
        parameterRegistry,
        sourceRegistry,
        modelRef,
        parameterSetRef,
      }),
    {
      code: "DUPLICATE_REGISTRY_ID",
      path: "modelRegistry.records.1",
      expected: "unique registry key",
      actual: `${MODEL_ID}@1.0.0`,
    },
  );
  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry,
        parameterRegistry: { records: [minimalParameterSet(), minimalParameterSet()] },
        sourceRegistry,
        modelRef,
        parameterSetRef,
      }),
    {
      code: "DUPLICATE_REGISTRY_ID",
      path: "parameterRegistry.records.1",
      expected: "unique registry key",
      actual: "ps-test@1.0.0",
    },
  );
  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry,
        parameterRegistry,
        sourceRegistry,
        modelRef: { id: "nope", version: "1.0.0" },
        parameterSetRef,
      }),
    {
      code: "REGISTRY_RECORD_NOT_FOUND",
      path: "modelRegistry",
      expected: "nope@1.0.0",
      actual: 0,
    },
  );
  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry,
        parameterRegistry,
        sourceRegistry,
        modelRef,
        parameterSetRef: { id: "nope", version: "1.0.0" },
      }),
    {
      code: "REGISTRY_RECORD_NOT_FOUND",
      path: "parameterRegistry",
      expected: "nope@1.0.0",
      actual: 0,
    },
  );
  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry: {
          records: [
            minimalDefinition({ version: "1.0.0" }),
            minimalDefinition({ version: "2.0.0" }),
          ],
        },
        parameterRegistry,
        sourceRegistry,
        modelRef: { id: MODEL_ID },
        parameterSetRef,
      }),
    {
      code: "AMBIGUOUS_REGISTRY_RECORD",
      path: "modelRegistry",
      expected: MODEL_ID,
      actual: 2,
    },
  );
  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry: { records: [null] },
        parameterRegistry,
        sourceRegistry,
        modelRef,
        parameterSetRef,
      }),
    {
      code: "INVALID_OBJECT",
      path: "modelRegistry.records.0",
      expected: "plain object",
      actual: null,
    },
  );
  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry: null,
        parameterRegistry,
        sourceRegistry,
        modelRef,
        parameterSetRef,
      }),
    {
      code: "INVALID_OBJECT",
      path: "modelRegistry",
      expected: "plain object",
      actual: null,
    },
  );
  assertValidationError(
    () =>
      resolveModelFromRegistries({
        modelRegistry,
        parameterRegistry: { records: {} },
        sourceRegistry,
        modelRef,
        parameterSetRef,
      }),
    {
      code: "INVALID_ARRAY",
      path: "parameterRegistry.records",
      expected: "array with at least 0 item(s)",
      actual: {},
    },
  );

  const resolved = resolveModelFromRegistries({
    modelRegistry,
    parameterRegistry,
    sourceRegistry,
    modelRef,
    parameterSetRef,
  });
  assert.deepEqual(resolved.ref, {
    id: MODEL_ID,
    version: "1.0.0",
    implementationId: IMPLEMENTATION_ID,
    parameterSetId: "ps-test",
    parameterSetVersion: "1.0.0",
  });
  assert.deepEqual(resolved.sourceIds, []);
});

test("R14 resolveModel is deterministic and normalizes source IDs across shuffled provenance", () => {
  const rand = mulberry32(20261225);
  const drugPool = ["ampicillin", "ciprofloxacin", "tetracycline"];
  const sourcePool = ["regoes-2004", "foerster-2016", "bionumbers-111767"];

  for (let iteration = 0; iteration < 50; iteration++) {
    const drugCount = 1 + Math.floor(rand() * 3);
    const chosen = [];
    while (chosen.length < drugCount) {
      const candidate = drugPool[Math.floor(rand() * drugPool.length)];
      if (!chosen.includes(candidate)) chosen.push(candidate);
    }
    const provenanceIds = [];
    const makeProvenance = (count) => {
      const entries = [];
      for (let i = 0; i < count; i++) {
        const sourceId = sourcePool[Math.floor(rand() * sourcePool.length)];
        provenanceIds.push(sourceId);
        entries.push({ sourceId, locator: { kind: "table", value: `loc-${i}` } });
      }
      return entries;
    };

    const doublingTime = {
      value: 1 + rand() * 239,
      unit: rand() < 0.5 ? "min" : "h",
    };
    doublingTime.provenance = makeProvenance(1 + Math.floor(rand() * 3));
    const carryingCapacity = rand() < 0.5
      ? { value: 1e3 + rand() * (1e9 - 1e3), unit: "CFU/mL" }
      : { value: 3 + rand() * 6, unit: "log10(CFU/mL)" };
    const drugs = {};
    for (const drugId of chosen) {
      const zMic = { value: 0.01 + rand() * 10, unit: "mg/L" };
      zMic.provenance = makeProvenance(1 + Math.floor(rand() * 2));
      drugs[drugId] = {
        zMic,
        hillKappa: { value: 0.1 + rand() * 5, unit: "dimensionless" },
        psiMin: { value: -(0.1 + rand() * 5), unit: "log10-fold/h" },
        paperBrothDilutionMic: { value: rand() * 10, unit: "mg/L" },
      };
    }
    const warnings = rand() < 0.5
      ? [{ code: "W1", message: { en: "w" } }]
      : (rand() < 0.5 ? null : "oops");
    const parameterSet = {
      id: "ps-random",
      version: "1.0.0",
      modelRef: { id: MODEL_ID, version: "1.0.0" },
      evidenceLevel: "E2",
      conditionMatch: "transferred_calibration",
      capabilityLevel: "L1",
      parameters: {
        growth: { doublingTime },
        population: { carryingCapacity },
        drugs,
      },
      warnings,
    };
    const sourceRegistry = minimalSourceRegistry(sourcePool);
    const definition = minimalDefinition();

    const first = resolveModel({ definition, parameterSet, sourceRegistry });
    const shuffled = shuffleKeys(structuredClone(parameterSet), rand);
    const second = resolveModel({ definition, parameterSet: shuffled, sourceRegistry });
    assert.equal(canonicalizeJson(first), canonicalizeJson(second));

    const expectedSourceIds = [...new Set(provenanceIds)].sort();
    assert.deepEqual(first.sourceIds, expectedSourceIds);

    const doublingTimeHours = doublingTime.value * (doublingTime.unit === "min" ? 1 / 60 : 1);
    const expectedPsiMax = Math.log10(2) / doublingTimeHours;
    assert.ok(
      Math.abs(first.parameters.psiMaxLog10PerHour - expectedPsiMax) <=
        1e-15 * Math.max(1, Math.abs(expectedPsiMax)),
    );
    const expectedCarrying = carryingCapacity.unit === "CFU/mL"
      ? Math.log10(carryingCapacity.value)
      : carryingCapacity.value;
    assert.equal(first.parameters.carryingCapacityLog10CfuPerMl, expectedCarrying);

    for (const drugId of chosen) {
      const source = drugs[drugId];
      const resolvedDrug = first.parameters.drugs[drugId];
      assert.equal(resolvedDrug.zMicMgPerL, source.zMic.value);
      assert.equal(resolvedDrug.hillKappa, source.hillKappa.value);
      assert.equal(resolvedDrug.psiMinLog10PerHour, source.psiMin.value);
      assert.equal(resolvedDrug.paperBrothDilutionMicMgPerL, source.paperBrothDilutionMic.value);
    }
    assert.ok(Object.isFrozen(first));

    const reversed = structuredClone(parameterSet);
    reversed.parameters.growth.doublingTime.provenance.reverse();
    for (const drugId of chosen) reversed.parameters.drugs[drugId].zMic.provenance.reverse();
    const third = resolveModel({ definition, parameterSet: reversed, sourceRegistry });
    assert.deepEqual(third.sourceIds, first.sourceIds);
    assert.deepEqual(third.parameters, first.parameters);

    const targetDrug = chosen[0];
    const invalidCases = [
      {
        mutate: (ps) => { ps.parameters.drugs[targetDrug].psiMin.value = 0; },
        code: "INVALID_PSI_MIN",
      },
      {
        mutate: (ps) => { ps.parameters.drugs[targetDrug].psiMin.value = 0.5; },
        code: "INVALID_NUMBER",
      },
      {
        mutate: (ps) => { ps.parameters.drugs[targetDrug].hillKappa.value = 0; },
        code: "INVALID_NUMBER",
      },
      {
        mutate: (ps) => { ps.parameters.drugs[targetDrug].hillKappa.value = -1; },
        code: "INVALID_NUMBER",
      },
      {
        mutate: (ps) => { ps.parameters.drugs[targetDrug].zMic.value = -0.5; },
        code: "NEGATIVE_CONCENTRATION",
      },
      {
        mutate: (ps) => { ps.parameters.drugs[targetDrug].zMic.value = 0; },
        code: "INVALID_NUMBER",
      },
      {
        mutate: (ps) => { ps.parameters.growth.doublingTime.value = 0; },
        code: "INVALID_DOUBLING_TIME",
      },
      {
        mutate: (ps) => { ps.parameters.growth.doublingTime.value = -1; },
        code: "INVALID_DOUBLING_TIME",
      },
    ];
    for (const invalid of invalidCases) {
      const broken = structuredClone(parameterSet);
      invalid.mutate(broken);
      assertValidationError(
        () => resolveModel({ definition, parameterSet: broken, sourceRegistry }),
        { code: invalid.code },
      );
    }
  }
});
